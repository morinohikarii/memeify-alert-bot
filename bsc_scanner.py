"""Memeify — BSC (BNB Chain) meme-coin scanner (stdlib only).

Feature 8. Mirrors scanner.py's DexScreener discovery for chainId
"bsc" and normalises every candidate to the SAME dict shape
scanner.scan_once() produces, plus ``chain="bsc"`` (Solana candidates
get ``chain="solana"`` only after integration; absence still means
Solana everywhere else). Solana behaviour is untouched: this module
imports nothing from scanner.py/rug_radar.py and is only called when
the coordinator wires it into the scan cycle.

Endpoints (same patterns as scanner.py, chainId filter swapped):
  * GET /token-profiles/latest/v1        — discovery (mixed chains)
  * GET /token-profiles/recent-updates/v1 — discovery (mixed chains)
  * GET /token-boosts/latest/v1, /token-boosts/top/v1 — enrichment
    only; a paid boost never discovers a candidate (same rule as
    scanner.py: paid promotion is not a quality signal)
  * GET /latest/dex/tokens/{address}     — pairs for one token
  * GET /orders/v1/bsc/{address}         — helper only, not called
    per candidate (per-token cost, same reasoning as scanner.py)

``fetch_json(url, timeout)`` is injectable everywhere so tests run
with a mocked fetch and no network. Default fetch is plain urllib,
same User-Agent as scanner.py.

HONEST SAFETY LIMITS (read before wiring alerts):
DexScreener gives pair data only — price, liquidity, volume, txns,
age, market cap. There is NO verified free source wired here for BSC
honeypot / blacklist / mint-function / owner / LP-lock-or-burn /
holder distribution, and this module does not invent one. So:

  * run_bsc_filters() judges only what DexScreener proves (volume,
    buys, liquidity, market cap, age). ``passed`` means "passed the
    KNOWN filters", never "safe". Safety checks are reported as
    verdicts with enabled=False and detail "unknown — ...".
  * score_bsc_token() scores only the rug_radar components that have
    real BSC data (liquidity, activity, concentration IF holder data
    is supplied by the caller, DexScreener profile/boost). The rest
    are components with points=None / status="unknown". The numeric
    score is the sum of known points out of the same 100-point rubric,
    so it can reach at most ~38/100 today and will NOT pass the signal
    channel's default min_score=85. That is deliberate fail-closed
    behaviour, identical in spirit to rug_radar scoring missing data
    as 0 — BSC coins must not look as vetted as Solana coins until a
    real BSC safety source exists.
  * Paper trading BSC is NOT wired by this module: bot.py/paper.py
    price lookups are Solana-shaped. Until the coordinator makes
    pricing chain-aware, BSC candidates are alert/panel material only.

Config (additive; see INTEGRATION_signal_bsc.md)::

    "chains": {"solana": true, "bsc": true},
    "bsc": {"filters": { ...optional overrides... }}

Filter defaults mirror the Solana defaults in config.json
(min_liquidity_usd 5000, min_volume_5m_usd 1000, min_buys_5m 10,
max_market_cap_usd 500000, scanner max_age_minutes 120,
max_new_per_cycle 10) and can be overridden per-key under
cfg["bsc"]["filters"] without touching the Solana filters.

Chart: GeckoTerminal's network id for BSC is "bsc" (panel.py uses
"solana"): GET https://api.geckoterminal.com/api/v2/networks/bsc/
pools/{pool}/ohlcv/{unit}?aggregate={n}&limit=300&currency=usd
— see geckoterminal_ohlcv_url().

Virtual money only. No wallets, no keys, no signing, ever.
"""

import json
import re
import time
import urllib.request

USER_AGENT = "Memeify/1.0 (paper-trading alerts bot; +https://github.com/morinohikarii)"
CHAIN_ID = "bsc"
GECKOTERMINAL_BASE = "https://api.geckoterminal.com/api/v2"
GECKOTERMINAL_NETWORK = "bsc"  # panel.py: "solana" for Solana pools

BSC_ADDRESS_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")

# Same timeframe map as panel.py CHART_TFS.
CHART_TFS = {
    "1m": ("minute", 1),
    "5m": ("minute", 5),
    "15m": ("minute", 15),
    "1h": ("hour", 1),
    "4h": ("hour", 4),
    "1d": ("day", 1),
}

# Solana defaults from config.json, mirrored for BSC.
DEFAULT_FILTERS = {
    "min_liquidity_usd": 5000.0,
    "min_volume_5m_usd": 1000.0,
    "min_buys_5m": 10,
    "max_market_cap_usd": 500000.0,
    "max_age_minutes": 120,
    "max_new_per_cycle": 10,
}

DESCRIPTION_MAX_CHARS = 200  # same as scanner.py enrichment contract


# ---------------------------------------------------------------- config ----

def chains_enabled(cfg):
    """{"solana": bool, "bsc": bool} from cfg["chains"].

    Default (no "chains" key) is both True, matching the config
    addition in INTEGRATION_signal_bsc.md. Only an explicit false
    disables a chain; malformed values fail open to the default so a
    typo cannot silently kill the existing Solana scan.
    """
    raw = cfg.get("chains") if isinstance(cfg, dict) else None
    raw = raw if isinstance(raw, dict) else {}
    return {
        "solana": raw.get("solana", True) is not False,
        "bsc": raw.get("bsc", True) is not False,
    }


def bsc_filters(cfg):
    """Effective BSC filters: Solana defaults <- cfg["filters"] (the
    shared keys) <- cfg["bsc"]["filters"] overrides."""
    cfg = cfg if isinstance(cfg, dict) else {}
    out = dict(DEFAULT_FILTERS)
    shared = cfg.get("filters") if isinstance(cfg.get("filters"), dict) else {}
    for key in ("min_liquidity_usd", "min_volume_5m_usd", "min_buys_5m",
                "max_market_cap_usd"):
        if shared.get(key) is not None:
            out[key] = shared[key]
    scanner_cfg = cfg.get("scanner") if isinstance(cfg.get("scanner"), dict) \
        else {}
    for key in ("max_age_minutes", "max_new_per_cycle"):
        if scanner_cfg.get(key) is not None:
            out[key] = scanner_cfg[key]
    overrides = (cfg.get("bsc") or {}).get("filters") \
        if isinstance(cfg.get("bsc"), dict) else None
    if isinstance(overrides, dict):
        for key, value in overrides.items():
            if key in out and value is not None:
                out[key] = value
    return out


def _ds_base(cfg):
    scanner_cfg = (cfg or {}).get("scanner") if isinstance(cfg, dict) else None
    base = (scanner_cfg or {}).get("dexscreener_base",
                                   "https://api.dexscreener.com")
    return str(base).rstrip("/")


def _timeout(cfg):
    scanner_cfg = (cfg or {}).get("scanner") if isinstance(cfg, dict) else None
    return (scanner_cfg or {}).get("http_timeout_seconds", 20)


# ------------------------------------------------------------------ HTTP ----

def http_get_json(url, timeout=20):
    """GET a URL, return parsed JSON. Raises on HTTP/network/JSON errors
    (identical contract to scanner.http_get_json)."""
    req = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT,
                      "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def _fetch_list(fetch_json, url, timeout):
    """Fail-soft list fetch: [] on any error or malformed payload
    (same contract as scanner's DexScreener-extra feeds)."""
    try:
        data = fetch_json(url, timeout)
    except Exception:
        return []
    return data if isinstance(data, list) else []


def _bsc_entries(items):
    """Keep only well-formed BSC entries of a mixed-chain feed."""
    return [item for item in items or []
            if isinstance(item, dict)
            and item.get("chainId") == CHAIN_ID
            and isinstance(item.get("tokenAddress"), str)
            and BSC_ADDRESS_RE.match(item["tokenAddress"])]


def fetch_bsc_profiles(cfg, fetch_json=None):
    """BSC entries of token-profiles latest + recent-updates."""
    fetch_json = fetch_json or http_get_json
    base, timeout = _ds_base(cfg), _timeout(cfg)
    latest = _bsc_entries(_fetch_list(
        fetch_json, f"{base}/token-profiles/latest/v1", timeout))
    recent = _bsc_entries(_fetch_list(
        fetch_json, f"{base}/token-profiles/recent-updates/v1", timeout))
    return latest, recent


def fetch_bsc_boosts(cfg, fetch_json=None):
    """BSC entries of token-boosts latest + top (enrichment only)."""
    fetch_json = fetch_json or http_get_json
    base, timeout = _ds_base(cfg), _timeout(cfg)
    latest = _bsc_entries(_fetch_list(
        fetch_json, f"{base}/token-boosts/latest/v1", timeout))
    top = _bsc_entries(_fetch_list(
        fetch_json, f"{base}/token-boosts/top/v1", timeout))
    return latest + top


def fetch_bsc_pairs(cfg, address, fetch_json=None):
    """DexScreener pairs for one BSC token. Raises on fetch error
    (caller decides), returns [] when the payload has no pairs."""
    fetch_json = fetch_json or http_get_json
    data = fetch_json(f"{_ds_base(cfg)}/latest/dex/tokens/{address}",
                      _timeout(cfg))
    if not isinstance(data, dict):
        return []
    return data.get("pairs") or []


def token_orders_url(cfg, address):
    """GET /orders/v1/bsc/{address} — for panel/bot callers; NOT
    called per candidate (per-token request cost, as in scanner.py)."""
    return f"{_ds_base(cfg)}/orders/v1/bsc/{address}"


def geckoterminal_ohlcv_url(pool, tf="5m", limit=300):
    """GeckoTerminal OHLCV URL for a BSC pool (network id "bsc").

    Mirrors panel.fetch_candles' Solana URL shape exactly; only the
    network segment changes. Raises ValueError on an unknown tf.
    """
    if tf not in CHART_TFS:
        raise ValueError(f"unknown timeframe: {tf!r}")
    unit, aggregate = CHART_TFS[tf]
    return (f"{GECKOTERMINAL_BASE}/networks/{GECKOTERMINAL_NETWORK}"
            f"/pools/{pool}/ohlcv/{unit}?aggregate={aggregate}"
            f"&limit={limit}&currency=usd")


# ------------------------------------------------------------ enrichment ----
# Same contract as scanner.py: icon_url/header_url/description/links/
# has_profile/boosted/boost_total on every candidate.

def default_enrichment():
    return {"icon_url": None, "header_url": None, "description": None,
            "links": [], "has_profile": False, "boosted": False,
            "boost_total": None}


def _http_url(value):
    if isinstance(value, str) and value.startswith(("https://", "http://")):
        return value
    return None


def _clean_description(value):
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    if len(text) > DESCRIPTION_MAX_CHARS:
        text = text[:DESCRIPTION_MAX_CHARS - 1].rstrip() + "…"
    return text


def _clean_links(links):
    out = []
    for link in links or []:
        if not isinstance(link, dict):
            continue
        url = _http_url(link.get("url"))
        if not url:
            continue
        ltype = link.get("type")
        out.append({"type": ltype if isinstance(ltype, str) and ltype else None,
                    "url": url})
        if len(out) >= 10:
            break
    return out


def build_enrichment_index(profiles=(), boosts=()):
    """{address_lower: enrichment} from BSC profile/boost entries.

    BSC addresses are case-insensitive, so index keys are lowercased
    (unlike scanner.py's Solana index). Non-BSC/malformed entries are
    ignored. Profiles win for display fields; boosts fill gaps and set
    boosted/boost_total (max totalAmount), exactly as scanner.py.
    """
    index = {}

    def entry_for(item):
        if not isinstance(item, dict) or item.get("chainId") != CHAIN_ID:
            return None, None
        address = item.get("tokenAddress")
        if not isinstance(address, str) or not BSC_ADDRESS_RE.match(address):
            return None, None
        return address.lower(), index.setdefault(address.lower(),
                                                  default_enrichment())

    def merge(enr, item):
        if enr["icon_url"] is None:
            enr["icon_url"] = _http_url(item.get("icon"))
        if enr["header_url"] is None:
            enr["header_url"] = _http_url(item.get("header"))
        if enr["description"] is None:
            enr["description"] = _clean_description(item.get("description"))
        if not enr["links"]:
            enr["links"] = _clean_links(item.get("links"))

    for item in profiles or []:
        _, enr = entry_for(item)
        if enr is None:
            continue
        enr["has_profile"] = True
        merge(enr, item)
    for item in boosts or []:
        _, enr = entry_for(item)
        if enr is None:
            continue
        enr["boosted"] = True
        total = item.get("totalAmount")
        if isinstance(total, (int, float)) and not isinstance(total, bool):
            if enr["boost_total"] is None or total > enr["boost_total"]:
                enr["boost_total"] = total
        merge(enr, item)
    return index


# ----------------------------------------------------------------- pairs ----

def best_bsc_pair(pairs):
    """Most liquid BSC pair (prefer PancakeSwap, the main BSC DEX).

    Mirror of scanner.best_solana_pair's (dex preference, liquidity)
    ranking. Returns None when no BSC pair exists.
    """
    bsc = [p for p in (pairs or [])
           if isinstance(p, dict) and p.get("chainId") == CHAIN_ID]
    if not bsc:
        return None

    def rank(pair):
        liq = (pair.get("liquidity") or {}).get("usd") or 0
        dex = 1 if pair.get("dexId") in ("pancakeswap",) else 0
        return (dex, liq)

    return max(bsc, key=rank)


def _to_float(value):
    try:
        return float(value) if value is not None \
            and not isinstance(value, bool) else None
    except (TypeError, ValueError):
        return None


def normalize_candidate(address, pair, enrichment=None, source="dexscreener"):
    """DexScreener BSC pair -> scanner-shaped candidate dict.

    Same keys scanner.scan_once() emits (mint/source/enrichment/name/
    symbol/price_usd/liquidity_usd/market_cap_usd/volume_5m_usd/
    buys_5m/pair_created_at_ms/dexscreener_url/dex_id/rug_error) plus
    chain="bsc", address (alias of mint), pair_address (pool, for the
    GeckoTerminal chart) and quote_symbol. radar_*/passed/verdicts
    are added by scan_bsc_once(), exactly as scanner adds them after
    run_filters/score_token.
    """
    pair = pair or {}
    base = pair.get("baseToken") or {}
    quote = pair.get("quoteToken") or {}
    enr = default_enrichment()
    if isinstance(enrichment, dict):
        enr.update({k: enrichment[k] for k in enr if k in enrichment})
    return {
        "mint": address,
        "address": address,
        "chain": CHAIN_ID,
        "source": source,
        **enr,
        "name": base.get("name") or "?",
        "symbol": base.get("symbol") or "?",
        "price_usd": _to_float(pair.get("priceUsd")),
        "liquidity_usd": _to_float((pair.get("liquidity") or {}).get("usd")),
        "market_cap_usd": _to_float(pair.get("marketCap") or pair.get("fdv")),
        "volume_5m_usd": _to_float((pair.get("volume") or {}).get("m5")),
        "buys_5m": ((pair.get("txns") or {}).get("m5") or {}).get("buys"),
        "pair_created_at_ms": pair.get("pairCreatedAt") or 0,
        "dexscreener_url": pair.get("url"),
        "dex_id": pair.get("dexId"),
        "pair_address": pair.get("pairAddress"),
        "quote_symbol": quote.get("symbol"),
        # No RugCheck equivalent is wired for BSC — say so, never fake it.
        "rug_error": "no BSC safety source (honeypot/LP-lock/holders unknown)",
    }


# --------------------------------------------------------------- filters ----

def _verdict(name, passed, detail, enabled=True):
    return {"name": name, "passed": bool(passed), "detail": detail,
            "enabled": bool(enabled)}


# Safety checks with no verified BSC data source. Reported on every
# candidate as disabled/unknown so the panel/bot can show them honestly
# instead of implying they passed.
UNKNOWN_SAFETY_CHECKS = (
    ("honeypot", "unknown — no verified BSC honeypot source wired; "
                 "sellability NOT checked"),
    ("lp_safe", "unknown — LP lock/burn not available from DexScreener"),
    ("mint_authority", "unknown — contract mint/owner functions not checked"),
    ("concentration", "unknown — holder distribution not available "
                      "from DexScreener"),
)


def run_bsc_filters(cfg, pair):
    """Known-data filters for one BSC pair. Returns (passed, verdicts).

    Mirrors scanner.run_filters' volume_5m + size_guard verdicts with
    the same thresholds (bsc_filters). Missing DexScreener data fails
    closed. The four safety checks above are appended disabled —
    ``passed`` therefore means "passed every check we can actually
    run", and callers must surface the unknowns, not hide them.
    """
    f = bsc_filters(cfg)
    verdicts = []

    min_vol = f["min_volume_5m_usd"]
    min_buys = f["min_buys_5m"]
    if pair is None:
        verdicts.append(_verdict("volume_5m", False,
                                 "no DexScreener pair data"))
    else:
        vol = (pair.get("volume") or {}).get("m5")
        buys = ((pair.get("txns") or {}).get("m5") or {}).get("buys")
        if vol is None or buys is None:
            verdicts.append(_verdict("volume_5m", False,
                                     "no m5 volume/txn data"))
        else:
            ok = vol >= min_vol and buys >= min_buys
            verdicts.append(_verdict(
                "volume_5m", ok,
                f"m5 volume ${vol:,.0f} (min ${min_vol:,.0f}), "
                f"m5 buys {buys} (min {min_buys})"))

    min_liq = f["min_liquidity_usd"]
    max_mc = f["max_market_cap_usd"]
    if pair is None:
        verdicts.append(_verdict("size_guard", False,
                                 "no DexScreener pair data"))
    else:
        liq = (pair.get("liquidity") or {}).get("usd")
        mc = pair.get("marketCap") or pair.get("fdv")
        mc_ok = mc is None or mc <= max_mc
        mc_text = f"market cap ${mc:,.0f}" if mc is not None \
            else "market cap unknown"
        if liq is None:
            # No bonding-curve partial credit on BSC: missing liquidity
            # is unknown risk and fails closed (scanner.py rule).
            verdicts.append(_verdict("size_guard", False,
                                     "no liquidity data"))
        else:
            ok = liq >= min_liq and mc_ok
            verdicts.append(_verdict(
                "size_guard", ok,
                f"liquidity ${liq:,.0f} (min ${min_liq:,.0f}), {mc_text}"))

    for name, detail in UNKNOWN_SAFETY_CHECKS:
        verdicts.append(_verdict(name, False, detail, enabled=False))

    passed = all(v["passed"] for v in verdicts if v["enabled"])
    return passed, verdicts


# ----------------------------------------------------------------- radar ----
# rug_radar rubric (100 pts): mint_revoked 20, freeze_revoked 15,
# lp_safe 20, concentration 15, insiders 10, liquidity 10, activity 10,
# plus dex_profile +3 / dex_boost -3 adjustments.
# BSC applicability:
#   liquidity     YES  — DexScreener pair, same tiers as rug_radar
#   activity      YES  — DexScreener m5 volume/buys, same tiers
#   concentration ONLY if the caller supplies holder pcts (no source
#                 wired here); pool/pair addresses can be excluded
#   dex_profile / dex_boost YES — same +3 / -3 as rug_radar
#   mint_revoked, freeze_revoked (blacklist), lp_safe, insiders,
#   honeypot      UNKNOWN — no verified source; points=None

RADAR_COMPONENTS = [
    ("mint_revoked", 20),
    ("freeze_revoked", 15),
    ("lp_safe", 20),
    ("concentration", 15),
    ("insiders", 10),
    ("liquidity", 10),
    ("activity", 10),
]
MAX_SCORE = sum(max_pts for _, max_pts in RADAR_COMPONENTS)
PROFILE_BONUS = 3
BOOST_PENALTY = 3


def score_bsc_token(pair, holders=None, pool_addresses=(),
                    has_profile=False, boosted=False, boost_total=None):
    """BSC adaptation of rug_radar.score_token. Never raises.

    holders: optional caller-supplied holder data — list of dicts with
      "pct" (and optionally "address") or plain pct numbers. When
      omitted, concentration is unknown. pool_addresses are excluded
      from holders (case-insensitive) like rug_radar excludes the pool.
    Returns the rug_radar-shaped dict {score, max_score, band, band_fa,
    emoji, reasons, components, ...} plus chain, known_max,
    coverage_pct and unknown_checks. Unknown components carry
    points=None and status="unknown"; score sums KNOWN points only
    (fail-closed: max ~38/100 with today's data). band is "unknown"
    whenever coverage < 50% — a BSC coin is neither "safe" nor
    "danger" on this evidence, it is unvetted.
    """
    components = []
    reasons = []

    def add(name, max_pts, points, detail, status="known"):
        components.append({"name": name, "max": max_pts, "points": points,
                           "detail": detail, "status": status})

    unknown = {
        "mint_revoked": "unknown — BSC contract mint/owner not checked "
                        "(no verified source)",
        "freeze_revoked": "unknown — BSC blacklist/freeze function not "
                          "checked (no verified source)",
        "lp_safe": "unknown — LP lock/burn not available from DexScreener",
        "insiders": "unknown — no BSC insider-graph source",
    }
    for name, max_pts in RADAR_COMPONENTS[:3]:
        add(name, max_pts, None, unknown[name], status="unknown")

    # --- concentration (15): only with caller-supplied holder data ----
    if holders is None:
        add("concentration", 15, None,
            "unknown — holder distribution not available from DexScreener",
            status="unknown")
    else:
        pool = {str(a).lower() for a in pool_addresses or []}
        pcts = []
        for holder in holders or []:
            if isinstance(holder, dict):
                if str(holder.get("address") or "").lower() in pool:
                    continue
                pct = _to_float(holder.get("pct"))
            else:
                pct = _to_float(holder)
            if pct is not None:
                pcts.append(pct)
        if not pcts:
            add("concentration", 15, None,
                "unknown — holder data supplied but empty/unusable",
                status="unknown")
        else:
            top_pct = max(pcts)
            if top_pct <= 5:
                pts = 15
            elif top_pct <= 10:
                pts = 12
            elif top_pct <= 20:
                pts = 8
            elif top_pct <= 35:
                pts = 3
            else:
                pts = 0
            add("concentration", 15, pts,
                f"largest non-pool holder {top_pct:.2f}% (caller-supplied)")
            if pts <= 3:
                reasons.append(
                    f"⚠️ بزرگ‌ترین هولدر {top_pct:.1f}٪ دارد — تمرکز بالا")

    add("insiders", 10, None, unknown["insiders"], status="unknown")

    # --- liquidity (10): same tiers as rug_radar -----------------------
    if pair is None:
        add("liquidity", 10, 0, "no DexScreener pair data")
        reasons.append("بدون داده‌ی DexScreener — نقدینگی نامشخص است")
    else:
        liq = (pair.get("liquidity") or {}).get("usd")
        if liq is None:
            add("liquidity", 10, 0, "no liquidity data")
            reasons.append("بدون داده‌ی نقدینگی — نقدینگی نامشخص است")
        elif liq >= 50000:
            add("liquidity", 10, 10, f"liquidity ${liq:,.0f}")
        elif liq >= 20000:
            add("liquidity", 10, 8, f"liquidity ${liq:,.0f}")
        elif liq >= 5000:
            add("liquidity", 10, 5, f"liquidity ${liq:,.0f}")
        elif liq > 0:
            add("liquidity", 10, 2, f"liquidity ${liq:,.0f}")
            reasons.append(f"⚠️ نقدینگی کم: ${liq:,.0f}")
        else:
            add("liquidity", 10, 0, "liquidity $0")
            reasons.append("⚠️ نقدینگی صفر است")

    # --- activity (10): same tiers as rug_radar ------------------------
    if pair is None:
        add("activity", 10, 0, "no DexScreener pair data")
    else:
        vol = (pair.get("volume") or {}).get("m5")
        buys = ((pair.get("txns") or {}).get("m5") or {}).get("buys")
        if vol is None or buys is None:
            add("activity", 10, 0, "no m5 volume/txn data")
            reasons.append("بدون داده‌ی حجم ۵ دقیقه")
        elif vol >= 10000 and buys >= 50:
            add("activity", 10, 10, f"m5 volume ${vol:,.0f}, {buys} buys")
        elif vol >= 1000 and buys >= 10:
            add("activity", 10, 6, f"m5 volume ${vol:,.0f}, {buys} buys")
        elif vol > 0:
            add("activity", 10, 3, f"m5 volume ${vol:,.0f}, {buys} buys")
            reasons.append("فعالیت معاملاتی کم است")
        else:
            add("activity", 10, 0, "no m5 volume")
            reasons.append("⚠️ هیچ معامله‌ای در ۵ دقیقه‌ی اخیر نیست")

    # --- DexScreener presence adjustments (same as rug_radar) ----------
    profile_bonus = 0
    boost_penalty = 0
    if has_profile:
        profile_bonus = PROFILE_BONUS
        add("dex_profile", PROFILE_BONUS, PROFILE_BONUS,
            "DexScreener profile present (mild legitimacy signal)")
    if boosted:
        boost_penalty = -BOOST_PENALTY
        total_text = f", totalAmount {boost_total:g}" \
            if isinstance(boost_total, (int, float)) \
            and not isinstance(boost_total, bool) else ""
        add("dex_boost", 0, -BOOST_PENALTY,
            f"paid DexScreener boost{total_text} (promotion, not quality)")
        reasons.append("⚠️ بوست پولی دارد — تبلیغ ≠ کیفیت")

    known = [c for c in components if c["points"] is not None]
    known_max = sum(c["max"] for c in known)
    score = max(0, min(MAX_SCORE, sum(c["points"] for c in known)))
    coverage = round(100.0 * known_max / MAX_SCORE, 1) if MAX_SCORE else 0.0
    unknown_checks = [c["name"] for c in components
                      if c["status"] == "unknown"] + ["honeypot"]
    reasons.append(
        "⚠️ بررسی هانی‌پات/قفل نقدینگی BSC انجام نشده — داده‌ی مطمئنی "
        "برای آن وصل نیست (unknown، نه امن)")
    if coverage < 50:
        band, band_fa, emoji = "unknown", "نامشخص — داده‌ی ایمنی ناقص", "⚪"
    elif score >= 80:
        band, band_fa, emoji = "safe", "نسبتاً امن", "🟢"
    elif score >= 50:
        band, band_fa, emoji = "caution", "احتیاط", "🟡"
    else:
        band, band_fa, emoji = "danger", "خطرناک", "🔴"
    return {
        "score": score,
        "max_score": MAX_SCORE,
        "known_max": known_max,
        "coverage_pct": coverage,
        "band": band,
        "band_fa": band_fa,
        "emoji": emoji,
        "reasons": reasons,
        "components": components,
        "unknown_checks": unknown_checks,
        "chain": CHAIN_ID,
        "profile_bonus": profile_bonus,
        "boost_penalty": boost_penalty,
        "has_profile": bool(has_profile),
        "boosted": bool(boosted),
        "boost_total": boost_total if boosted else None,
    }


# ------------------------------------------------------------- discovery ----

def scan_bsc_once(cfg, state, fetch_json=None, now_ms=None):
    """One BSC discovery + filter cycle (mirror of scanner.scan_once).

    Returns candidate dicts (new BSC tokens only) in scanner shape +
    chain="bsc", each with passed/verdicts and radar_* fields.
    Updates state["seen_bsc_tokens"] ({address_lower: iso}) for every
    token examined — deliberately separate from state["seen_mints"] so
    Solana state is untouched. Returns [] immediately when BSC is
    disabled in cfg["chains"]. Feed failures are fail-soft ([] from
    that feed); a per-token pairs failure becomes an {"error": ...}
    candidate, exactly like scanner.py. ``fetch_json``/``now_ms`` are
    injectable for tests (no network).
    """
    if not chains_enabled(cfg)["bsc"]:
        return []
    fetch_json = fetch_json or http_get_json
    f = bsc_filters(cfg)
    max_age_ms = f["max_age_minutes"] * 60 * 1000
    now_ms = int(time.time() * 1000) if now_ms is None else int(now_ms)
    seen = state.setdefault("seen_bsc_tokens", {}) \
        if isinstance(state, dict) else {}

    profiles_latest, profiles_recent = fetch_bsc_profiles(cfg, fetch_json)
    boosts = fetch_bsc_boosts(cfg, fetch_json)
    enrichment_index = build_enrichment_index(
        profiles_latest + profiles_recent, boosts)

    addresses = []
    for item in profiles_latest + profiles_recent:
        address = item["tokenAddress"]
        if address.lower() in seen or \
                address.lower() in {a.lower() for a in addresses}:
            continue
        addresses.append(address)
        if len(addresses) >= f["max_new_per_cycle"]:
            break

    candidates = []
    for address in addresses:
        seen[address.lower()] = time.strftime(
            "%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ms / 1000))
        enr = enrichment_index.get(address.lower()) or default_enrichment()
        try:
            pairs = fetch_bsc_pairs(cfg, address, fetch_json)
        except Exception as exc:
            candidates.append({"mint": address, "address": address,
                               "chain": CHAIN_ID, "source": "dexscreener",
                               **enr,
                               "error": f"DexScreener pairs fetch failed: {exc}"})
            continue
        pair = best_bsc_pair(pairs)
        if pair is None:
            candidates.append({"mint": address, "address": address,
                               "chain": CHAIN_ID, "source": "dexscreener",
                               **enr,
                               "error": "no BSC pair on DexScreener yet"})
            continue
        created = pair.get("pairCreatedAt") or 0
        if created and (now_ms - created) > max_age_ms:
            candidates.append({"mint": address, "address": address,
                               "chain": CHAIN_ID, "source": "dexscreener",
                               **enr, "error": "pair too old, skipped"})
            continue
        passed, verdicts = run_bsc_filters(cfg, pair)
        radar = score_bsc_token(pair, has_profile=enr["has_profile"],
                                boosted=enr["boosted"],
                                boost_total=enr["boost_total"])
        candidate = normalize_candidate(address, pair, enr)
        candidate.update({
            "radar_score": radar["score"],
            "radar_band": radar["band"],
            "radar_band_fa": radar["band_fa"],
            "radar_components": radar["components"],
            "radar_reasons": radar["reasons"],
            "radar_known_max": radar["known_max"],
            "radar_coverage_pct": radar["coverage_pct"],
            "radar_unknown_checks": radar["unknown_checks"],
            "passed": passed,
            "verdicts": verdicts,
        })
        candidates.append(candidate)
    return candidates
