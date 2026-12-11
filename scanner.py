"""Memeify — Solana meme-coin scanner (stdlib only).

Data sources VERIFIED working from this VM on 2026-12-10 (see README):
  * DexScreener public API  — latest token profiles + pair data
    (price, liquidity, volume m5/h1/h24, txns m5, pair age, market cap).
  * RugCheck public API    — token safety report
    (mint/freeze authority, risks, top holders, markets, lockers, insiders).
  * Solana RPC (solana-rpc.publicnode.com) — getSignaturesForAddress /
    getTransaction, used only for the optional smart-money watchlist.

BLOCKED from this VM (do not rely on them here):
  * pump.fun frontend API — HTTP 530 / Cloudflare error 1016.
  * GMGN public API      — HTTP 403 / Cloudflare.
  * api.mainnet-beta.solana.com — connection fails.
Set scanner.use_pumpfun_api / use_gmgn_api in config.json only if you
verified them reachable from your own network; the code paths stay off
by default and nothing in v1 depends on them.

Never fake data: every field the filters use comes from a live response.
When a source fails, the affected check reports "unknown" and the filter
fails closed (no alert, no paper trade).

Bonding-curve note (2026-12-12): a fresh pump.fun coin is NOT an AMM coin
yet. RugCheck reports its market as ``pump_fun`` (not ``pump_fun_amm``),
the bonding-curve account itself holds most of the unsold supply (the
live MDAQ fixture: 83.94%), and DexScreener reports no USD liquidity for
the curve pair. Treating those three facts as red flags rejected every
fresh curve coin, so run_filters() now: accepts ``pump_fun`` as a safe
LP market, excludes identifiable bonding-curve accounts from the
top-holder cap, and judges curve liquidity by RugCheck's
``totalMarketLiquidity`` proxy instead of hard-failing on ``None``.
Freeze/mint authority, insiders, a real whale, explicit tiny AMM
liquidity and RugCheck's ``rugged`` flag still fail. rug_radar.py shares
the helpers below so score and filters agree.

DexScreener extras (2026-12-12, shapes verified live): token profiles
(latest + recent-updates), token boosts (latest + top) and per-token
orders. Profiles are a discovery source alongside the pump.fun listener
and enrich every candidate (icon/header/description/links/has_profile/
boosted/boost_total — see default_enrichment); boosts only enrich, they
never discover (paid promotion is not a quality signal). These endpoints
share DexScreener's 60 req/min budget, so responses are cached
module-level for 120s and every extra-endpoint failure is soft (empty
result, scan continues). token_orders() is provided for callers but is
deliberately NOT called per candidate in scan_once (one request per mint
would burn the budget for no filter value).
"""

import copy
import json
import time
import urllib.error
import urllib.request

from pump_listener import PumpListener

USER_AGENT = "Memeify/1.0 (paper-trading alerts bot; +https://github.com/morinohikarii)"


# ---------------------------------------------------------------- HTTP ----

def http_get_json(url, timeout=20):
    """GET a URL, return parsed JSON. Raises on HTTP/network/JSON errors."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def http_post_json(url, payload, timeout=20):
    """POST JSON, return parsed JSON. Raises on HTTP/network/JSON errors."""
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url, data=data,
        headers={"User-Agent": USER_AGENT, "Content-Type": "application/json", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


# ------------------------------------------- DexScreener extras cache ----
# Profiles/boosts/orders share the 60 req/min DexScreener budget; a 60s
# scan cycle must not re-fetch them every cycle. Module-level so the
# bot, panel and radar (separate LiveClient instances, one process)
# share entries. Failures are NOT cached — the next cycle retries, at
# most once per cycle, which stays well inside the budget.

DEX_CACHE_TTL_SECONDS = 120.0
_dex_cache = {}  # key -> (expires_at_monotonic, payload)


def clear_dex_cache():
    """Drop all cached DexScreener-extra responses (tests / manual refresh)."""
    _dex_cache.clear()


# ------------------------------------------------------------ live client ----

class LiveClient:
    """Real HTTP client for the verified-free sources."""

    def __init__(self, cfg, clock=None):
        sc = cfg.get("scanner", {})
        self.timeout = sc.get("http_timeout_seconds", 20)
        self.ds_base = sc.get("dexscreener_base", "https://api.dexscreener.com").rstrip("/")
        self.rc_base = sc.get("rugcheck_base", "https://api.rugcheck.xyz/v1").rstrip("/")
        self.rpc_url = sc.get("solana_rpc_url", "https://solana-rpc.publicnode.com")
        # Injectable clock (monotonic seconds) so cache TTL is testable.
        self._clock = clock or time.monotonic
        self.dex_cache_ttl = float(sc.get("dex_cache_ttl_seconds",
                                          DEX_CACHE_TTL_SECONDS))

    def latest_profiles(self):
        """Newest token profiles from DexScreener (30 items, mixed chains).

        Legacy raw/raising variant kept for old callers; new code should
        use token_profiles_latest() (cached, Solana-filtered, fail-soft).
        """
        return http_get_json(f"{self.ds_base}/token-profiles/latest/v1", self.timeout)

    # --- DexScreener extras: cached, Solana-filtered, fail-soft --------
    # Verified live shapes (2026-12-12):
    #   profiles: [{url, chainId, tokenAddress, icon (full URL), header
    #     (URL), openGraph, links:[{type?, url}], cto, description?}]
    #   boosts:   [{url, chainId, tokenAddress, description, icon (BARE
    #     ID string, NOT a URL), header (URL), links, totalAmount}]
    #   orders:   {orders: [...], boosts: [...]}
    # None of these ever raise into a scan cycle: [] / {} on any error
    # or malformed payload.

    def _dex_cached(self, key, fetch, fallback):
        now = self._clock()
        hit = _dex_cache.get(key)
        if hit is not None and now < hit[0]:
            return copy.deepcopy(hit[1])
        try:
            payload = fetch()
        except Exception:
            return copy.deepcopy(fallback)
        if payload is None:
            return copy.deepcopy(fallback)
        _dex_cache[key] = (now + self.dex_cache_ttl, copy.deepcopy(payload))
        return payload

    def _dex_solana_list(self, path):
        def fetch():
            data = http_get_json(f"{self.ds_base}{path}", self.timeout)
            if not isinstance(data, list):
                return None  # malformed -> fallback, not cached
            return [item for item in data
                    if isinstance(item, dict)
                    and item.get("chainId") == "solana"
                    and isinstance(item.get("tokenAddress"), str)
                    and item["tokenAddress"]]
        return self._dex_cached(f"{self.ds_base}{path}", fetch, [])

    def token_profiles_latest(self):
        """Solana entries of GET /token-profiles/latest/v1 ([] on error)."""
        return self._dex_solana_list("/token-profiles/latest/v1")

    def token_profiles_recent(self):
        """Solana entries of GET /token-profiles/recent-updates/v1."""
        return self._dex_solana_list("/token-profiles/recent-updates/v1")

    def token_boosts_latest(self):
        """Solana entries of GET /token-boosts/latest/v1 ([] on error)."""
        return self._dex_solana_list("/token-boosts/latest/v1")

    def token_boosts_top(self):
        """Solana entries of GET /token-boosts/top/v1 ([] on error)."""
        return self._dex_solana_list("/token-boosts/top/v1")

    def token_orders(self, mint):
        """GET /orders/v1/solana/{mint} -> {orders, boosts} ({} on error).

        Not called by scan_once (per-mint cost); for panel/bot callers.
        """
        path = f"/orders/v1/solana/{mint}"

        def fetch():
            data = http_get_json(f"{self.ds_base}{path}", self.timeout)
            return data if isinstance(data, dict) else None
        return self._dex_cached(f"{self.ds_base}{path}", fetch, {})

    def token_pairs(self, mint):
        """DexScreener pairs for one mint. Returns list (may be empty)."""
        data = http_get_json(f"{self.ds_base}/latest/dex/tokens/{mint}", self.timeout)
        return data.get("pairs") or []

    def token_pairs_multi(self, mints):
        """DexScreener pairs for up to 30 mints in one call."""
        joined = ",".join(mints[:30])
        data = http_get_json(f"{self.ds_base}/latest/dex/tokens/{joined}", self.timeout)
        return data.get("pairs") or []

    def rugcheck(self, mint):
        """RugCheck safety report for one mint."""
        return http_get_json(f"{self.rc_base}/tokens/{mint}/report", self.timeout)

    def wallet_signatures(self, wallet, limit=10):
        """Recent signatures for a wallet via public Solana RPC."""
        res = http_post_json(self.rpc_url, {
            "jsonrpc": "2.0", "id": 1, "method": "getSignaturesForAddress",
            "params": [wallet, {"limit": limit}],
        }, self.timeout)
        if res.get("error"):
            raise RuntimeError(f"RPC error: {res['error']}")
        return res.get("result") or []

    def transaction(self, signature):
        """Parsed transaction (jsonParsed) for one signature."""
        res = http_post_json(self.rpc_url, {
            "jsonrpc": "2.0", "id": 1, "method": "getTransaction",
            "params": [signature, {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 1}],
        }, self.timeout)
        if res.get("error"):
            raise RuntimeError(f"RPC error: {res['error']}")
        return res.get("result")

    def program_signatures(self, program, limit=100, before=None):
        """Recent signatures for a program account via public Solana RPC.

        Newest-first, as returned by getSignaturesForAddress. ``before``
        paginates backwards (exclusive). Used by the pump.fun listener.
        """
        params = [program, {"limit": limit}]
        if before:
            params[1]["before"] = before
        res = http_post_json(self.rpc_url, {
            "jsonrpc": "2.0", "id": 1, "method": "getSignaturesForAddress",
            "params": params,
        }, self.timeout)
        if res.get("error"):
            raise RuntimeError(f"RPC error: {res['error']}")
        return res.get("result") or []

    def transaction_raw(self, signature):
        """Raw transaction (base64) for one signature, or None.

        Uses maxSupportedTransactionVersion 1: many pump.fun
        transactions are versioned (v1) and the node rejects them with
        error -32015 when asked for version 0.
        """
        res = http_post_json(self.rpc_url, {
            "jsonrpc": "2.0", "id": 1, "method": "getTransaction",
            "params": [signature, {"encoding": "base64", "maxSupportedTransactionVersion": 1}],
        }, self.timeout)
        if res.get("error"):
            raise RuntimeError(f"RPC error: {res['error']}")
        result = res.get("result")
        if not result:
            return None
        tx = result.get("transaction") or []
        return tx[0] if tx else None

    def transaction_meta(self, signature):
        """Full getTransaction result (base64) for one signature, or None.

        Same call as transaction_raw, but returns the whole result
        dict INCLUDING ``meta`` (pre/post token balances). The smart-
        money watcher needs only the meta, and base64 keeps the
        response small: jsonParsed responses are large and the public
        RPC drops those connections (seen live 2026-12-10).
        """
        res = http_post_json(self.rpc_url, {
            "jsonrpc": "2.0", "id": 1, "method": "getTransaction",
            "params": [signature, {"encoding": "base64", "maxSupportedTransactionVersion": 1}],
        }, self.timeout)
        if res.get("error"):
            raise RuntimeError(f"RPC error: {res['error']}")
        return res.get("result")


# -------------------------------------------------------------- helpers ----

def best_solana_pair(pairs):
    """Pick the most liquid Solana pair (prefer pump.fun / PumpSwap)."""
    sol = [p for p in (pairs or []) if p.get("chainId") == "solana"]
    if not sol:
        return None
    def rank(p):
        liq = (p.get("liquidity") or {}).get("usd") or 0
        dex = 1 if p.get("dexId") in ("pumpswap", "pumpfun", "raydium") else 0
        return (dex, liq)
    return max(sol, key=rank)


def wallet_bought_token(client, wallet, mint, limit=10):
    """True if the wallet's recent transactions touched the mint.

    Returns None when the check could not be performed (RPC error, no
    signatures, unparseable tx) — callers must treat None as UNKNOWN,
    never as a pass.
    """
    try:
        sigs = client.wallet_signatures(wallet, limit=limit)
    except Exception:
        return None
    if not sigs:
        return None
    for entry in sigs:
        sig = entry.get("signature")
        if not sig:
            continue
        try:
            tx = client.transaction(sig)
        except Exception:
            continue
        if not tx:
            continue
        blob = json.dumps(tx)
        if mint in blob:
            return True
    return False


# ------------------------------------------- pool / bonding-curve ids ----
# Shared with rug_radar.py (imported there) so the radar score and the
# filters identify the pool / bonding curve in exactly the same way.

# RugCheck market types with no removable LP: the pre-migration bonding
# curve ("pump_fun") and the post-migration PumpSwap AMM ("pump_fun_amm").
PUMP_MARKET_TYPES = ("pump_fun", "pump_fun_amm")
BONDING_CURVE_MARKET_TYPE = "pump_fun"


def market_types(rug):
    """Set of RugCheck marketType values in a report (empty if none)."""
    return {m.get("marketType") for m in (rug or {}).get("markets") or []
            if isinstance(m, dict) and m.get("marketType")}


def is_bonding_curve(rug, pair=None):
    """True when the token still trades on the pump.fun bonding curve.

    Evidence: a RugCheck market of type ``pump_fun``, or a DexScreener
    pair whose dexId is ``pumpfun`` (the curve pair; migrated coins show
    ``pumpswap``). Either source alone is enough — they update at
    different speeds around migration.
    """
    if BONDING_CURVE_MARKET_TYPE in market_types(rug):
        return True
    return (pair or {}).get("dexId") == "pumpfun"


def pool_accounts(rug, types=None, include_known=False):
    """Identifiers of pool / bonding-curve accounts in a RugCheck report.

    Live evidence 2026-12-10 (fixtures/): on the curve coin the largest
    holder's OWNER matched the market's ``pubkey``/``liquidityB``; on the
    migrated coin the holder's token-account ADDRESS matched
    ``liquidityA`` and its owner matched ``pubkey``. So every identifier
    a market exposes is collected: ``pubkey``, ``liquidityA``,
    ``liquidityB`` and the owners inside ``liquidityAAccount`` /
    ``liquidityBAccount``.

    types: only markets whose marketType is in this collection count
      (None = all markets). The scanner passes ("pump_fun",) — see
      run_filters for why AMM pool share still counts there — while the
      radar passes None.
    include_known: also collect ``knownAccounts`` entries RugCheck
      labels type "AMM" (they carry no market type, so the scanner's
      bonding-only exclusion leaves them out; the radar includes them).
    """
    pool = set()
    for market in (rug or {}).get("markets") or []:
        if not isinstance(market, dict):
            continue
        if types is not None and market.get("marketType") not in types:
            continue
        for key in ("pubkey", "liquidityA", "liquidityB"):
            if market.get(key):
                pool.add(market[key])
        for key in ("liquidityAAccount", "liquidityBAccount"):
            owner = (market.get(key) or {}).get("owner")
            if owner:
                pool.add(owner)
    if include_known:
        for addr, info in ((rug or {}).get("knownAccounts") or {}).items():
            if isinstance(info, dict) and info.get("type") == "AMM":
                pool.add(addr)
    return pool


# Holder-entry flags that would mark the pool/curve directly. None of the
# captured RugCheck payloads carry one (only "insider"), but if a future
# payload does, honour it instead of guessing from addresses.
_POOL_HOLDER_FLAGS = ("isPool", "is_pool", "pool", "isBondingCurve",
                      "bondingCurve", "bonding_curve")


def is_pool_holder(holder, pool):
    """True when a top-holder entry is the pool / bonding curve."""
    if not isinstance(holder, dict):
        return False
    if holder.get("address") in pool or holder.get("owner") in pool:
        return True
    return any(holder.get(flag) for flag in _POOL_HOLDER_FLAGS)


# ------------------------------------------- candidate enrichment ----
# CONTRACT (bot.py and panel/ code against these exact names/types):
# every candidate dict carries
#   icon_url    str|None   only when it looks like an http(s) URL
#   header_url  str|None   same rule
#   description str|None   stripped, truncated to ~200 chars
#   links       [{"type": str|None, "url": str}]  http(s) urls only
#   has_profile bool       mint appears in a DexScreener profiles feed
#   boosted     bool       mint appears in a DexScreener boosts feed
#   boost_total number|None  max totalAmount seen across boost feeds
# Defaults are None/[]/False when the mint is in neither feed (or the
# client does not implement the extra endpoints at all).

ENRICHMENT_KEYS = ("icon_url", "header_url", "description", "links",
                   "has_profile", "boosted", "boost_total")
DESCRIPTION_MAX_CHARS = 200


def default_enrichment():
    """Fresh enrichment dict with contract defaults."""
    return {"icon_url": None, "header_url": None, "description": None,
            "links": [], "has_profile": False, "boosted": False,
            "boost_total": None}


def _http_url(value):
    """value if it is an http(s) URL string, else None.

    This is what rejects the boosts feed's bare icon ID
    (e.g. "H2J1CFaPwdQIhO4j") — it must never reach icon_url.
    """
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


def _merge_enrichment_entry(enr, item):
    """Fill still-empty display fields from one profile/boost entry."""
    if enr["icon_url"] is None:
        enr["icon_url"] = _http_url(item.get("icon"))
    if enr["header_url"] is None:
        enr["header_url"] = _http_url(item.get("header"))
    if enr["description"] is None:
        enr["description"] = _clean_description(item.get("description"))
    if not enr["links"]:
        enr["links"] = _clean_links(item.get("links"))


def build_enrichment_index(profiles=(), boosts=()):
    """{mint: enrichment} from raw profiles + boosts feed entries.

    Pure and defensive: non-Solana / malformed entries are ignored
    (feeds are mixed-chain upstream; LiveClient already filters, fake
    clients in tests may not). Profile entries win for display fields;
    boost entries only fill gaps. boost_total is the max totalAmount
    across feeds (latest/top overlap; the figure is cumulative).
    """
    index = {}

    def entry_for(item):
        if not isinstance(item, dict) or item.get("chainId") != "solana":
            return None, None
        mint = item.get("tokenAddress")
        if not isinstance(mint, str) or not mint:
            return None, None
        return mint, index.setdefault(mint, default_enrichment())

    for item in profiles or []:
        mint, enr = entry_for(item)
        if enr is None:
            continue
        enr["has_profile"] = True
        _merge_enrichment_entry(enr, item)
    for item in boosts or []:
        mint, enr = entry_for(item)
        if enr is None:
            continue
        enr["boosted"] = True
        total = item.get("totalAmount")
        if isinstance(total, (int, float)) and not isinstance(total, bool):
            if enr["boost_total"] is None or total > enr["boost_total"]:
                enr["boost_total"] = total
        _merge_enrichment_entry(enr, item)
    return index


def _soft_feed(client, method_name):
    """Call a DexScreener-extra feed method fail-soft.

    Returns None when the client does not implement the method at all
    (legacy fake clients), [] when it errors or returns non-list data.
    """
    method = getattr(client, method_name, None)
    if method is None:
        return None
    try:
        data = method()
    except Exception:
        return []
    return data if isinstance(data, list) else []


def fetch_enrichment_index(client):
    """Enrichment index from all four feeds ({} for legacy clients)."""
    profiles = (_soft_feed(client, "token_profiles_latest") or []) \
        + (_soft_feed(client, "token_profiles_recent") or [])
    boosts = (_soft_feed(client, "token_boosts_latest") or []) \
        + (_soft_feed(client, "token_boosts_top") or [])
    return build_enrichment_index(profiles, boosts)


# --------------------------------------------------------------- filters ----

def _verdict(name, passed, detail, enabled=True):
    return {"name": name, "passed": bool(passed), "detail": detail, "enabled": bool(enabled)}


def run_filters(cfg, pair, rug, smart_buys=None):
    """Run all configured filters on one candidate.

    pair: best Solana pair dict from DexScreener (or None).
    rug:  RugCheck report dict (or None).
    smart_buys: number of watchlist wallets that bought the mint, or None
      when the smart-money check was not performed.
    Returns (passed, verdicts). A candidate passes only if every ENABLED
    filter passes; missing data fails closed.
    """
    f = cfg.get("filters", {})
    verdicts = []

    # --- 1. mint authority revoked -------------------------------------
    if f.get("mint_revoked", True):
        if rug is None:
            verdicts.append(_verdict("mint_revoked", False, "no RugCheck data"))
        else:
            ok = rug.get("mintAuthority") is None
            verdicts.append(_verdict("mint_revoked", ok,
                                      "mint authority revoked" if ok else f"mint authority live: {rug.get('mintAuthority')}"))
    else:
        verdicts.append(_verdict("mint_revoked", True, "disabled", enabled=False))

    # --- 2. freeze authority revoked -----------------------------------
    if f.get("freeze_revoked", True):
        if rug is None:
            verdicts.append(_verdict("freeze_revoked", False, "no RugCheck data"))
        else:
            ok = rug.get("freezeAuthority") is None
            verdicts.append(_verdict("freeze_revoked", ok,
                                      "freeze authority revoked" if ok else f"freeze authority live: {rug.get('freezeAuthority')}"))
    else:
        verdicts.append(_verdict("freeze_revoked", True, "disabled", enabled=False))

    # --- 3. LP safe ------------------------------------------------------
    # Both pump.fun market types have no removable LP: "pump_fun" is the
    # pre-migration bonding curve, "pump_fun_amm" the post-migration
    # PumpSwap pool. (v1 accepted only the AMM type, which rejected
    # every fresh curve coin.) An explicit RugCheck "rugged" flag fails
    # here regardless of locks/markets.
    if f.get("lp_safe", True):
        if rug is None:
            verdicts.append(_verdict("lp_safe", False, "no RugCheck data"))
        elif rug.get("rugged"):
            verdicts.append(_verdict("lp_safe", False,
                                      "RugCheck flags this token as rugged"))
        else:
            lockers = rug.get("lockers") or {}
            pump = bool(market_types(rug) & set(PUMP_MARKET_TYPES))
            locked = bool(lockers)
            ok = locked or pump
            if locked:
                detail = f"LP locked in {len(lockers)} locker(s)"
            elif pump:
                detail = "pump.fun bonding curve / AMM — no removable LP (pre-migration)"
            else:
                detail = "no LP lockers and no pump.fun market found"
            verdicts.append(_verdict("lp_safe", ok, detail))
    else:
        verdicts.append(_verdict("lp_safe", True, "disabled", enabled=False))

    # --- 4. concentration (proxy for the viral "bundle / sniper < 20%") --
    # No free source exposes a true sniper ratio. We use what IS verifiable:
    # largest holder share + RugCheck insider graph. Labelled honestly.
    #
    # Bonding-curve exclusion: pre-migration the curve account itself
    # holds the unsold supply (83.94% on the live MDAQ fixture) — that is
    # not a whale, so holders identified as the curve (pool_accounts
    # restricted to "pump_fun" markets, plus explicit pool flags) are
    # excluded and the largest remaining PERSON is judged. Deliberately
    # NOT excluded here: the post-migration AMM pool — its share still
    # counts toward the cap (conservative, unchanged v1 behaviour; the
    # radar excludes it for scoring). A real whale next to the curve
    # still fails, as do insiders.
    #
    # Partial credit, narrowly: if a "pump_fun" market exists but the
    # payload carries NO pool identifier at all, exclusion is impossible
    # and the top holder cannot be told apart from the curve. Then the
    # top holder is presumed to be the curve and the next holder is
    # judged, with the detail saying "presumed … (unverified)". If
    # identifiers DO exist and the top holder matches none of them, it
    # is a real whale and fails — no presumption.
    max_top = f.get("max_top_holder_pct", 20.0)
    max_ins = f.get("max_insiders", 0)
    if rug is None:
        verdicts.append(_verdict("concentration", False, "no RugCheck data"))
    else:
        holders = rug.get("topHolders") or []
        insiders = rug.get("graphInsidersDetected")
        if not holders:
            verdicts.append(_verdict("concentration", False, "no top-holder data"))
        else:
            curve_ids = pool_accounts(rug, types=(BONDING_CURVE_MARKET_TYPE,))
            people = [h for h in holders if not is_pool_holder(h, curve_ids)]
            excluded = len(holders) - len(people)
            presumed = False
            raw_pcts = [h.get("pct") for h in holders if h.get("pct") is not None]
            if (not excluded and not curve_ids
                    and BONDING_CURVE_MARKET_TYPE in market_types(rug)
                    and len(holders) > 1 and raw_pcts and max(raw_pcts) > max_top):
                biggest = max(holders, key=lambda h: h.get("pct") or 0)
                people = [h for h in holders if h is not biggest]
                excluded = 1
                presumed = True
            ins_ok = (insiders is None) or (insiders <= max_ins)
            if not people:
                verdicts.append(_verdict(
                    "concentration", False,
                    "no (non-pool) top-holder data — only the bonding curve is reported"))
            else:
                pcts = [h.get("pct") for h in people if h.get("pct") is not None]
                top_pct = max(pcts) if pcts else None
                pct_ok = (top_pct is not None) and (top_pct <= max_top)
                ok = pct_ok and ins_ok
                if top_pct is None:
                    detail = "top holder pct unknown"
                elif presumed:
                    detail = (f"top holder {top_pct:.2f}% (max {max_top}%) after presuming "
                              f"the largest holder is the bonding curve (unverified — no pool "
                              f"identifier in RugCheck data), insiders detected: {insiders} (max {max_ins})")
                elif excluded:
                    detail = (f"top holder {top_pct:.2f}% excl. bonding curve "
                              f"({excluded} pool account(s) excluded, max {max_top}%), "
                              f"insiders detected: {insiders} (max {max_ins})")
                else:
                    detail = (f"top holder {top_pct:.2f}% (max {max_top}%), "
                              f"insiders detected: {insiders} (max {max_ins})")
                verdicts.append(_verdict("concentration", ok, detail))

    # --- 5. real volume in the last 5 minutes ---------------------------
    min_vol = f.get("min_volume_5m_usd", 1000.0)
    min_buys = f.get("min_buys_5m", 10)
    if pair is None:
        verdicts.append(_verdict("volume_5m", False, "no DexScreener pair data"))
    else:
        vol = (pair.get("volume") or {}).get("m5")
        buys = ((pair.get("txns") or {}).get("m5") or {}).get("buys")
        if vol is None or buys is None:
            verdicts.append(_verdict("volume_5m", False, "no m5 volume/txn data"))
        else:
            ok = vol >= min_vol and buys >= min_buys
            verdicts.append(_verdict("volume_5m", ok,
                                      f"m5 volume ${vol:,.0f} (min ${min_vol:,.0f}), m5 buys {buys} (min {min_buys})"))

    # --- 6. smart-money watchlist ---------------------------------------
    min_smart = f.get("min_smart_wallets", 0)
    if not min_smart:
        verdicts.append(_verdict("smart_money", True, "disabled (min_smart_wallets = 0)", enabled=False))
    elif smart_buys is None:
        verdicts.append(_verdict("smart_money", False, "smart-money check not performed / unknown"))
    else:
        verdicts.append(_verdict("smart_money", smart_buys >= min_smart,
                                  f"{smart_buys} watchlist wallet(s) bought (min {min_smart})"))

    # --- 7. liquidity + market-cap guard --------------------------------
    # Explicit USD liquidity is judged as before — a tiny figure on a
    # real AMM still fails. Only a MISSING figure (None) on a confirmed
    # bonding curve gets partial credit: DexScreener publishes no USD
    # liquidity for curve pairs, so RugCheck's totalMarketLiquidity is
    # used as the proxy against the same minimum (the live MDAQ fixture
    # proxies $1,773 and still fails — genuinely tiny, not just
    # unreported). With no proxy figure at all, a confirmed curve coin
    # passes this check with the detail saying liquidity is n/a; the
    # volume/insider/authority filters still gate it. Missing liquidity
    # anywhere else fails closed.
    min_liq = f.get("min_liquidity_usd", 5000.0)
    max_mc = f.get("max_market_cap_usd", 500000.0)
    if pair is None:
        verdicts.append(_verdict("size_guard", False, "no DexScreener pair data"))
    else:
        liq = (pair.get("liquidity") or {}).get("usd")
        mc = pair.get("marketCap") or pair.get("fdv")
        mc_ok = mc is None or mc <= max_mc
        mc_text = f"market cap ${mc:,.0f}" if mc is not None else "market cap unknown"
        if liq is not None:
            ok = liq >= min_liq and mc_ok
            verdicts.append(_verdict(
                "size_guard", ok,
                f"liquidity ${liq:,.0f} (min ${min_liq:,.0f}), {mc_text}"))
        elif is_bonding_curve(rug, pair):
            proxy = _to_float((rug or {}).get("totalMarketLiquidity"))
            if proxy is not None:
                ok = proxy >= min_liq and mc_ok
                detail = (f"bonding curve — USD liquidity n/a, RugCheck market "
                          f"liquidity ${proxy:,.0f} (min ${min_liq:,.0f}), {mc_text}")
            else:
                ok = mc_ok
                detail = (f"bonding curve — liquidity n/a (no proxy data), {mc_text}")
            verdicts.append(_verdict("size_guard", ok, detail))
        else:
            verdicts.append(_verdict("size_guard", False, "no liquidity data"))

    passed = all(v["passed"] for v in verdicts if v["enabled"])
    return passed, verdicts


# ------------------------------------------------------------- discovery ----

def scan_once(cfg, state, client=None):
    """One discovery + filter cycle.

    Returns a list of candidate dicts (new Solana mints only), each with
    pair data, RugCheck summary and filter verdicts. Updates
    state['seen_mints'] for every mint examined.
    """
    if client is None:
        client = LiveClient(cfg)
    sc = cfg.get("scanner", {})
    max_age_ms = sc.get("max_age_minutes", 120) * 60 * 1000
    now_ms = int(time.time() * 1000)
    watchlist = cfg.get("smart_money_watchlist") or []
    need_smart = bool(cfg.get("filters", {}).get("min_smart_wallets", 0)) and bool(watchlist)

    # --- DexScreener profiles/boosts (extras) ---------------------------
    # Discovery: Solana mints from token-profiles/latest, then
    # recent-updates (cheap: both cached 120s), deduped against seen
    # state and each other below. Boosts feeds enrich only — a paid
    # boost never discovers a candidate. Source tag stays the existing
    # "dexscreener" for both profile feeds (vs "pump_onchain").
    # Legacy clients without the extra methods fall back to the raw
    # latest_profiles() feed for discovery and get contract-default
    # enrichment (no profile/boost data was fetched for them).
    profiles_latest = _soft_feed(client, "token_profiles_latest")
    if profiles_latest is None:
        try:
            profiles = client.latest_profiles()
        except Exception as exc:
            return [{"error": f"DexScreener profiles fetch failed: {exc}"}]
        profiles_recent = []
        enrichment_index = {}
    else:
        profiles = profiles_latest
        profiles_recent = _soft_feed(client, "token_profiles_recent") or []
        boosts = (_soft_feed(client, "token_boosts_latest") or []) \
            + (_soft_feed(client, "token_boosts_top") or [])
        enrichment_index = build_enrichment_index(
            list(profiles) + list(profiles_recent), boosts)

    # --- on-chain pump.fun creates (v2, additional source) ---------------
    # Polled first: these are brand-new creates, seconds old. Any
    # failure here must NOT break the DexScreener feed below — the
    # listener fails soft and the scan continues with DexScreener only.
    pump_mints = []
    pump_info = None
    if cfg.get("pump_listener", {}).get("enabled", True):
        try:
            listener = PumpListener(cfg, client, state)
            pump_info = listener.poll_once()
            for create in pump_info.get("mints", []):
                mint = create.get("mint")
                if mint and mint not in state.get("seen_mints", {}):
                    pump_mints.append(mint)
        except Exception as exc:  # never let the listener kill the scan
            pump_info = {"mints": [], "errors": [f"pump listener failed: {exc}"]}

    mints = []
    for mint in pump_mints:
        mints.append(mint)
        if len(mints) >= sc.get("max_new_per_cycle", 10):
            break
    for item in list(profiles or []) + list(profiles_recent or []):
        if not isinstance(item, dict) or item.get("chainId") != "solana":
            continue
        mint = item.get("tokenAddress")
        if not mint or mint in state.get("seen_mints", {}) or mint in mints:
            continue
        mints.append(mint)
        if len(mints) >= sc.get("max_new_per_cycle", 10):
            break

    candidates = []
    pump_set = set(pump_mints)
    for mint in mints:
        state.setdefault("seen_mints", {})[mint] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        # Contract enrichment on EVERY candidate, error ones included.
        enr = enrichment_index.get(mint) or default_enrichment()
        source = "pump_onchain" if mint in pump_set else "dexscreener"
        try:
            pairs = client.token_pairs(mint)
        except Exception as exc:
            candidates.append({"mint": mint, "source": source, **enr,
                               "error": f"DexScreener pairs fetch failed: {exc}"})
            continue
        pair = best_solana_pair(pairs)
        if pair is None:
            candidates.append({"mint": mint, "source": source, **enr,
                               "error": "no Solana pair on DexScreener yet"})
            continue
        created = pair.get("pairCreatedAt") or 0
        if created and (now_ms - created) > max_age_ms:
            candidates.append({"mint": mint, "source": source, **enr,
                               "error": "pair too old, skipped"})
            continue
        try:
            rug = client.rugcheck(mint)
        except Exception as exc:
            rug = None
            rug_error = str(exc)
        else:
            rug_error = None

        smart_buys = None
        if need_smart:
            smart_buys = 0
            for wallet in watchlist:
                try:
                    if wallet_bought_token(client, wallet, mint):
                        smart_buys += 1
                except Exception:
                    pass

        passed, verdicts = run_filters(cfg, pair, rug, smart_buys)
        from rug_radar import score_token  # local import: avoids cycles
        radar = score_token(pair, rug, has_profile=enr["has_profile"],
                            boosted=enr["boosted"],
                            boost_total=enr["boost_total"])
        base = pair.get("baseToken") or {}
        candidates.append({
            "mint": mint,
            "source": source,
            **enr,
            "name": base.get("name") or (rug or {}).get("tokenMeta", {}).get("name") or "?",
            "symbol": base.get("symbol") or (rug or {}).get("tokenMeta", {}).get("symbol") or "?",
            "price_usd": _to_float(pair.get("priceUsd")),
            "liquidity_usd": _to_float((pair.get("liquidity") or {}).get("usd")),
            "market_cap_usd": _to_float(pair.get("marketCap") or pair.get("fdv")),
            "volume_5m_usd": _to_float((pair.get("volume") or {}).get("m5")),
            "buys_5m": ((pair.get("txns") or {}).get("m5") or {}).get("buys"),
            "pair_created_at_ms": created,
            "dexscreener_url": pair.get("url"),
            "dex_id": pair.get("dexId"),
            "rug_error": rug_error,
            "radar_score": radar["score"],
            "radar_band": radar["band"],
            "radar_band_fa": radar["band_fa"],
            "radar_components": radar["components"],
            "radar_reasons": radar["reasons"],
            "passed": passed,
            "verdicts": verdicts,
        })
    return candidates


def _to_float(value):
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None
