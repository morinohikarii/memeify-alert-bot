"""Memeify — pump.fun graduation (migration) alerts (stdlib only).

Detects tracked pump.fun tokens leaving the bonding curve for an AMM
pool ("graduation") and returns alert dicts; it sends nothing to
Telegram and never trades (virtual money only — the caller delivers
the alerts and saves state).

Tracked mints, collected from state each run:
  * state["mint_watchlist"]        — the global panel watchlist
                                     (attributed to the admin user)
  * state["users"][uid]["watchlist"] / ["mint_watchlist"]
                                     (per-user watchlist, if present)
  * state["recent_alerts"]         — recently alerted fresh coins
                                     (broadcast alerts: every chat
                                     that got the original alert is a
                                     candidate recipient)
  * open paper positions           — state["users"][uid]["positions"],
                                     plus admin top-level / league
                                     positions (a held coin migrating
                                     is exactly when the holder cares)

Detection (DexScreener pairs, scanner.LiveClient.token_pairs_multi,
batched <=30 mints per call — the same endpoint the scanner uses):
  * a Solana pair for the mint whose dexId is a post-migration AMM:
    "raydium" (the classic pump.fun migration target) or "pumpswap"
    (PumpSwap — where pump.fun migrations land today; scanner.py
    documents migrated coins showing dexId "pumpswap" and curve coins
    showing "pumpfun"). Configurable via
    cfg graduation.graduated_dex_ids.
  * OR a pair carrying an explicit bonding-curve-complete flag
    ("bondingCurveComplete" / "bonding_curve_complete") if a data
    source ever provides one. Honest note: NO current source in this
    bot provides such a flag — DexScreener pairs have no complete
    field, the pump.fun frontend API is blocked from the bot's VM
    (scanner.py), and RugCheck only implies migration via its market
    type changing pump_fun -> pump_fun_amm. The flag check is
    opportunistic tolerance, not a data source we rely on.

No-repeat / no-false-alarm rules, persisted in state["graduation"]:
  {"seen":    {mint: {"first_seen_ms", "last_seen_ms", "dex_ids",
                      "symbol"}},
   "alerted": {mint: alerted_ms},
   "users":   {uid: {"enabled": True}},   # per-user toggle, default ON
   "last_run_ms": ..., "mint_cursor": ...}
  * A mint alerts at most ONCE ever (alerted map), however many
    polls re-observe the graduated pair.
  * First sighting of an already-graduated mint only records a
    baseline — NO alert. Adding an old, long-migrated coin to the
    watchlist must not fire a fake "just graduated!" alert.
  * Exception: a mint in state["recent_alerts"] was alerted as a
    FRESH bonding-curve coin, so if its first graduation check
    already finds an AMM pair it really did migrate after the alert
    (e.g. the bot was down during migration) — that alerts.
  * A mint previously seen ONLY on the curve (dexId "pumpfun", or no
    pair at all yet) that now has a graduated pair alerts — the
    normal pumpfun -> raydium/pumpswap transition.

Honest limits:
  * Polling delay: graduation is seen at the next poll (default
    guard 120s), plus DexScreener indexing lag — a new AMM pool can
    take minutes to appear in DexScreener after migration, and the
    curve pair may linger alongside it. This is a "it migrated"
    notification, not a sniper feed; by the time it fires the first
    post-migration pump/dump may already be over.
  * DexScreener-only evidence: if DexScreener never indexes the new
    pool (or indexes a fake/scam pool for the same mint first), the
    alert is missed or early. The alert carries the pool's liquidity
    and price so a dust-liquidity fake pool is visible as such, and
    pairs below cfg graduation.min_liquidity_usd (default $1,000,
    when liquidity is reported) do not count as graduation.
  * Only tracked mints are checked (watchlist / recent alerts /
    positions), capped per run with a rotating cursor — this is not
    a firehose of every pump.fun graduation.
  * Graduation is not a quality signal: most migrated coins still
    die. The alert text says so.
"""

import math
import time

# ------------------------------------------------------------- defaults ----

DEFAULT_POLL_SECONDS = 120
DEFAULT_MAX_MINTS_PER_RUN = 60      # two DexScreener batch calls
DEFAULT_MIN_LIQUIDITY_USD = 1000.0
GRADUATED_DEX_IDS = ("raydium", "pumpswap")
CURVE_DEX_ID = "pumpfun"
MAX_TRACKED_STATE = 1000            # cap for seen / alerted maps


def _num(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def _cfg_section(cfg):
    section = (cfg or {}).get("graduation")
    return section if isinstance(section, dict) else {}


def _cfg_num(cfg, key, default):
    value = _num(_cfg_section(cfg).get(key, default))
    return float(default) if value is None else value


def _admin_id(cfg):
    grad = _cfg_section(cfg)
    uid = grad.get("global_watchlist_user_id") \
        or (cfg or {}).get("admin_user_id")
    if uid:
        return str(uid)
    try:
        from storage import ADMIN_USER_ID
        return ADMIN_USER_ID
    except Exception:
        return "0"


def _graduated_dex_ids(cfg):
    configured = _cfg_section(cfg).get("graduated_dex_ids")
    if isinstance(configured, (list, tuple)) and configured:
        return {str(d).lower() for d in configured}
    return set(GRADUATED_DEX_IDS)


# ---------------------------------------------------------------- state ----

def _grad_state(state):
    grad = state.setdefault("graduation", {})
    if not isinstance(grad, dict):
        grad = {}
        state["graduation"] = grad
    for key in ("seen", "alerted", "users"):
        if not isinstance(grad.get(key), dict):
            grad[key] = {}
    return grad


def graduation_enabled(state, user_id):
    """Per-user toggle, default ON (only tracked tokens, once each)."""
    settings = _grad_state(state)["users"].get(str(user_id))
    if isinstance(settings, dict) and isinstance(settings.get("enabled"),
                                                 bool):
        return settings["enabled"]
    return True


def set_graduation_enabled(state, user_id, enabled):
    """Set the per-user toggle. Returns (enabled, error)."""
    if not isinstance(enabled, bool):
        return None, "graduation enabled must be true or false"
    grad = _grad_state(state)
    grad["users"].setdefault(str(user_id), {})["enabled"] = enabled
    return enabled, None


# --------------------------------------------------------- token sources ----

def collect_tracked_mints(cfg, state):
    """{mint: {"mint", "symbol", "sources", "user_ids", "broadcast"}}

    Pure. "broadcast" is True when the mint came from recent_alerts
    (the original alert went to every subscriber chat, so the
    graduation alert should too — minus users who toggled it off;
    the caller filters with graduation_enabled)."""
    admin = _admin_id(cfg)
    out = {}

    def add(mint, symbol, source, uid=None, broadcast=False):
        if not mint or not isinstance(mint, str):
            return
        entry = out.setdefault(mint, {"mint": mint, "symbol": symbol or "?",
                                      "sources": [], "user_ids": [],
                                      "broadcast": False})
        if symbol and entry["symbol"] == "?":
            entry["symbol"] = symbol
        if source not in entry["sources"]:
            entry["sources"].append(source)
        if uid is not None and str(uid) not in entry["user_ids"]:
            entry["user_ids"].append(str(uid))
        entry["broadcast"] = entry["broadcast"] or broadcast

    def add_watchlist(watchlist, uid):
        for item in watchlist or []:
            if isinstance(item, str):
                add(item, None, "watchlist", uid)
            elif isinstance(item, dict):
                add(item.get("mint"), item.get("symbol"), "watchlist", uid)

    def add_positions(positions, uid, source="position"):
        for pos in positions or []:
            if isinstance(pos, dict):
                add(pos.get("mint"), pos.get("symbol"), source, uid)

    state = state or {}
    add_watchlist(state.get("mint_watchlist"), admin)
    for uid, pf in (state.get("users") or {}).items():
        if not isinstance(pf, dict):
            continue
        add_watchlist(pf.get("watchlist"), uid)
        add_watchlist(pf.get("mint_watchlist"), uid)
        add_positions(pf.get("positions"), uid)
    add_positions(state.get("positions"), admin)
    league = (state.get("league") or {}).get("portfolios") or {}
    for pf in league.values():
        if isinstance(pf, dict):
            add_positions(pf.get("positions"), admin, source="league")
    for alert in state.get("recent_alerts") or []:
        if isinstance(alert, dict):
            add(alert.get("mint"), alert.get("symbol"), "recent_alert",
                broadcast=True)
    return out


# ------------------------------------------------------------ detection ----

def _pair_liquidity(pair):
    return _num((pair.get("liquidity") or {}).get("usd"))


def _is_graduated_pair(pair, graduated_ids, min_liquidity):
    dex = str(pair.get("dexId") or "").lower()
    complete = bool(pair.get("bondingCurveComplete")
                    or pair.get("bonding_curve_complete"))
    if dex not in graduated_ids and not complete:
        return False
    liquidity = _pair_liquidity(pair)
    # Unknown liquidity does not block (DexScreener sometimes omits it
    # for a brand-new pool); known dust liquidity does — that is a
    # fake/scam pool, not a migration.
    if liquidity is not None and liquidity < min_liquidity:
        return False
    return True


def _default_fetch_pairs(cfg):
    """DexScreener pairs for a list of mints (batched <=30 per call)."""
    from scanner import LiveClient
    client = LiveClient(cfg or {})

    def fetch(mints):
        pairs = []
        for i in range(0, len(mints), 30):
            pairs.extend(client.token_pairs_multi(mints[i:i + 30]) or [])
        return pairs

    return fetch


def _prune(grad, tracked):
    """Cap seen/alerted maps; never drop a currently tracked mint."""
    for key, stamp in (("seen", "last_seen_ms"), ("alerted", None)):
        rows = grad[key]
        while len(rows) > MAX_TRACKED_STATE:
            candidates = [m for m in rows if m not in tracked]
            if not candidates:
                break
            if stamp:
                victim = min(candidates,
                             key=lambda m: (rows[m] or {}).get(stamp) or 0)
            else:
                victim = min(candidates, key=lambda m: rows[m] or 0)
            del rows[victim]


def check_graduations(cfg, state, fetch_pairs=None, now_ms=None,
                      force=False):
    if (cfg or {}).get("mode") == "majors":
        return {"alerts": [], "errors": [], "pools_checked": 0, "mints_checked": 0}
    """One graduation poll. Returns a summary dict; never raises.

    fetch_pairs(mints) -> DexScreener pair dicts (injectable for
    tests; default scanner.LiveClient.token_pairs_multi, batched).

    Summary: {"alerts": [alert...], "errors": [...],
              "mints_checked": int, "mints_tracked": int,
              "skipped_reason": None | "disabled" | "interval" |
                                "no tracked mints"}
    Alert: {"kind": "graduation", "mint", "symbol", "name", "dex_id",
            "prev_dex_ids", "pair_address", "price_usd",
            "liquidity_usd", "market_cap_usd", "dexscreener_url",
            "sources", "user_ids" (toggle-enabled interested users),
            "broadcast" (also send to alert subscribers, skipping
            graduation_enabled()==False users), "time_ms"}
    The caller delivers alerts and saves state."""
    summary = {"alerts": [], "errors": [], "mints_checked": 0,
               "mints_tracked": 0, "skipped_reason": None}
    if _cfg_section(cfg).get("enabled", True) is False:
        summary["skipped_reason"] = "disabled"
        return summary
    now = int(now_ms if now_ms is not None else time.time() * 1000)
    grad = _grad_state(state)
    poll_ms = int(_cfg_num(cfg, "poll_seconds",
                           DEFAULT_POLL_SECONDS)) * 1000
    if not force and grad.get("last_run_ms") and \
            now - grad["last_run_ms"] < poll_ms:
        summary["skipped_reason"] = "interval"
        return summary

    tracked = collect_tracked_mints(cfg, state)
    summary["mints_tracked"] = len(tracked)
    if not tracked:
        grad["last_run_ms"] = now
        summary["skipped_reason"] = "no tracked mints"
        return summary

    # Stagger across cycles when tracking more than one run's cap.
    mints = sorted(tracked)
    max_mints = max(1, int(_cfg_num(cfg, "max_mints_per_run",
                                    DEFAULT_MAX_MINTS_PER_RUN)))
    if len(mints) > max_mints:
        cursor = int(grad.get("mint_cursor") or 0) % len(mints)
        rotated = mints[cursor:] + mints[:cursor]
        mints = rotated[:max_mints]
        grad["mint_cursor"] = (cursor + max_mints) % len(tracked)

    if fetch_pairs is None:
        fetch_pairs = _default_fetch_pairs(cfg)
    pairs_by_mint = {}
    try:
        for pair in fetch_pairs(mints) or []:
            if not isinstance(pair, dict) or pair.get("chainId") != "solana":
                continue
            base = (pair.get("baseToken") or {}).get("address")
            if base in tracked:
                pairs_by_mint.setdefault(base, []).append(pair)
    except Exception as exc:
        summary["errors"].append(f"dexscreener: {exc}")
        grad["last_run_ms"] = now
        return summary

    graduated_ids = _graduated_dex_ids(cfg)
    min_liquidity = _cfg_num(cfg, "min_liquidity_usd",
                             DEFAULT_MIN_LIQUIDITY_USD)

    for mint in mints:
        summary["mints_checked"] += 1
        info = tracked[mint]
        pairs = pairs_by_mint.get(mint) or []
        dex_ids = sorted({str(p.get("dexId")).lower()
                          for p in pairs if p.get("dexId")})
        graduated_pairs = [p for p in pairs if _is_graduated_pair(
            p, graduated_ids, min_liquidity)]
        # Most liquid graduated pair is the migration pool to report.
        best = max(graduated_pairs,
                   key=lambda p: _pair_liquidity(p) or 0, default=None)

        prev = grad["seen"].get(mint)
        prev_dex_ids = list((prev or {}).get("dex_ids") or [])
        # Curve-only is judged on pairs that QUALIFIED as graduation
        # (dex + liquidity), so a dust-liquidity fake Raydium pool seen
        # earlier does not block the real migration alert later.
        prev_graduated = list((prev or {}).get("graduated_dex_ids")
                              if (prev or {}).get("graduated_dex_ids")
                              is not None else prev_dex_ids)
        was_curve_only = prev is not None and \
            not (set(prev_graduated) & graduated_ids)
        fresh_alert_origin = "recent_alert" in info["sources"]

        base = (best or {}).get("baseToken") or {}
        symbol = base.get("symbol") or info["symbol"]
        grad["seen"][mint] = {
            "first_seen_ms": (prev or {}).get("first_seen_ms") or now,
            "last_seen_ms": now,
            "dex_ids": dex_ids,
            "graduated_dex_ids": sorted(
                {str(p.get("dexId")).lower() for p in graduated_pairs
                 if p.get("dexId")}),
            "symbol": symbol,
        }

        if best is None or mint in grad["alerted"]:
            continue
        if not (was_curve_only or (prev is None and fresh_alert_origin)):
            # First sighting already graduated (watchlist/position of
            # an old coin): baseline only, never a fake alert.
            continue
        grad["alerted"][mint] = now
        summary["alerts"].append({
            "kind": "graduation",
            "mint": mint,
            "symbol": symbol,
            "name": base.get("name") or "?",
            "dex_id": str(best.get("dexId") or "").lower() or None,
            "prev_dex_ids": prev_dex_ids,
            "pair_address": best.get("pairAddress"),
            "price_usd": _num(best.get("priceUsd")),
            "liquidity_usd": _pair_liquidity(best),
            "market_cap_usd": _num(best.get("marketCap")
                                   or best.get("fdv")),
            "dexscreener_url": best.get("url"),
            "sources": list(info["sources"]),
            "user_ids": [uid for uid in info["user_ids"]
                         if graduation_enabled(state, uid)],
            "broadcast": info["broadcast"],
            "time_ms": now,
        })

    _prune(grad, tracked)
    grad["last_run_ms"] = now
    return summary


# ------------------------------------------------------------ formatting ----

def format_graduation_alert(alert, lang="fa"):
    """Localized alert text. Keys grad_* are added to i18n.py by the
    coordinator (see INTEGRATION_whale_grad.md); until then i18n.t
    falls back to the key name, so do not ship the hook before the
    keys land."""
    from i18n import t
    dex = {"raydium": "Raydium", "pumpswap": "PumpSwap"}.get(
        alert.get("dex_id"), alert.get("dex_id") or "?")
    lines = [
        t(lang, "grad_title", symbol=alert.get("symbol") or "?"),
        t(lang, "grad_migrated", dex=dex),
    ]
    if alert.get("price_usd") is not None:
        price = float(alert["price_usd"])
        lines.append(t(lang, "grad_price",
                       price=(f"${price:.8f}" if price < 0.01
                              else f"${price:,.4f}")))
    if alert.get("liquidity_usd") is not None:
        lines.append(t(lang, "grad_liquidity",
                       liquidity=float(alert["liquidity_usd"])))
    if alert.get("market_cap_usd") is not None:
        lines.append(t(lang, "grad_mcap",
                       mcap=float(alert["market_cap_usd"])))
    if alert.get("dexscreener_url"):
        lines.append(f"🔗 {alert['dexscreener_url']}")
    lines.append(t(lang, "grad_warning"))
    return "\n".join(lines)
