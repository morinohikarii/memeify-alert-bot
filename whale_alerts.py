"""Memeify — Whale-buy alerts for watched / held tokens (stdlib only).

Watches the tokens each user cares about — their watchlist mints and
their open PAPER positions (virtual money only; this module never
trades, holds no keys and sends nothing to Telegram — it returns
alert dicts and the caller delivers them).

Mechanism (free public APIs only, same sources as the rest of the bot):
  1. Collect {user_id: {mint: {symbol, sources}}} from state:
       * state["users"][uid]["positions"]      (open paper positions)
       * state["users"][uid]["watchlist"] / ["mint_watchlist"]
         (per-user watchlist, if a future UI adds one; entries may be
         mint strings or {"mint", "symbol"} dicts)
       * state["mint_watchlist"]  — the panel watchlist. It is a single
         global list (Mori's panel), so it is attributed to the admin
         user id (cfg "admin_user_id", default storage.ADMIN_USER_ID;
         override with cfg whale.global_watchlist_user_id).
       * state["positions"] / state["league"] portfolios — pre-migration
         / league positions, also attributed to the admin.
  2. Resolve each mint's main pool in ONE batched DexScreener call
     (<=30 mints per call, scanner.LiveClient.token_pairs_multi +
     scanner.best_solana_pair) — that also yields symbol, price and
     USD liquidity for the alert payload.
  3. Fetch recent pool trades from GeckoTerminal
     (GET /networks/solana/pools/{pool}/trades, the exact endpoint and
     parser smart_money.GeckoTerminalClient / parse_gt_trades use) and
     flag BUYS at or above the user's threshold (default $5,000).

Per-user settings live in state["whale"]["users"][uid]:
  {"enabled": True,            # default ON (watchlist + positions)
   "threshold_usd": 5000.0,    # per-user configurable
   "seen_tx": [...],           # dedupe, capped (see below)
   "last_alert_by_mint": {},   # per-token cooldown clock
   "alert_times_ms": [...]}    # rolling hour for the hourly cap

Rate limiting (all three, in this order per candidate trade):
  * dedupe by tx hash (per user — one user's alert never consumes
    another user's; a trade with no tx hash falls back to a
    pool+wallet+amount+timestamp key, and is skipped if it has
    neither, because it could not be deduped);
  * per-token cooldown (default 10 min per user+mint);
  * max alerts per hour per user (default 6).
A trade suppressed by cooldown / hourly cap is still marked seen:
a whale alert is only useful while it is fresh, so it must not pop
up stale once the cooldown expires. Within one poll the biggest buy
of a token wins the cooldown slot (trades are evaluated largest
first).

Honest limits:
  * Polling, not websocket: a whale buy is seen at the next poll
    (default guard 60s), never instantly.
  * GeckoTerminal pool trades are SAMPLED and RECENT only (same limit
    smart_money discovery documents): on a very hot pool a big buy can
    scroll out of the sample between polls and be missed. Only the
    token's main (most liquid) pool is watched — a whale buying on a
    secondary pool is invisible here.
  * "Whale buy" is just a large USD volume on one trade. It can be a
    creator adding liquidity, a bot, wash trading or an MEV bundle;
    the alert says what happened, not why. It is not a buy signal.
  * First-enable flood guard: trades older than
    whale.max_trade_age_minutes (default 30) are ignored when
    GeckoTerminal gives a parseable timestamp, so enabling the
    feature does not replay the pool's recent history as alerts.
  * GeckoTerminal's free tier rate-limits (~30 req/min): pool trades
    are cached in-process (default 30s TTL), at most
    whale.max_pools_per_run pools (default 10) are fetched per run
    with a rotating cursor so a long watchlist is staggered across
    cycles, and a 429 triggers exponential backoff persisted in
    state["whale"]["backoff_until_ms"] (same pattern as discovery).
"""

import math
import time
from datetime import datetime, timezone

# ------------------------------------------------------------- defaults ----

DEFAULT_THRESHOLD_USD = 5000.0
MIN_THRESHOLD_USD = 100.0
MAX_THRESHOLD_USD = 1_000_000.0
DEFAULT_COOLDOWN_MINUTES = 10
DEFAULT_MAX_ALERTS_PER_HOUR = 6
DEFAULT_POLL_SECONDS = 60
DEFAULT_CACHE_TTL_SECONDS = 30
DEFAULT_MAX_POOLS_PER_RUN = 10
DEFAULT_MAX_TRADE_AGE_MINUTES = 30
MAX_SEEN_TX_PER_USER = 500
_HOUR_MS = 3600 * 1000

# In-process pool-trades cache: pool -> (fetched_ms, normalized trades).
# Deliberately NOT in state.json (trade samples would bloat it); the
# persisted seen_tx dedupe is what survives a restart.
_POOL_CACHE = {}


def clear_cache():
    """Drop the in-process pool-trades cache (tests / manual refresh)."""
    _POOL_CACHE.clear()


def _num(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def _cfg_section(cfg):
    section = (cfg or {}).get("whale")
    return section if isinstance(section, dict) else {}


def _cfg_num(cfg, key, default):
    value = _num(_cfg_section(cfg).get(key, default))
    return float(default) if value is None else value


def _admin_id(cfg):
    whale = _cfg_section(cfg)
    uid = whale.get("global_watchlist_user_id") \
        or (cfg or {}).get("admin_user_id")
    if uid:
        return str(uid)
    try:
        from storage import ADMIN_USER_ID
        return ADMIN_USER_ID
    except Exception:
        return "0"


# ------------------------------------------------------------- settings ----

def _whale_state(state):
    whale = state.setdefault("whale", {})
    if not isinstance(whale, dict):
        whale = {}
        state["whale"] = whale
    if not isinstance(whale.get("users"), dict):
        whale["users"] = {}
    return whale


def get_whale_settings(state, user_id, cfg=None):
    """Per-user whale settings with defaults filled (created lazily).

    Default ON with the cfg whale.default_threshold_usd threshold
    ($5,000 unless configured): alerts only ever fire for the user's
    own watchlist + open positions and are rate-limited, so opting
    everyone in cannot spam a user about tokens they do not follow.
    Returns the LIVE dict inside state (mutate, then save_state)."""
    whale = _whale_state(state)
    uid = str(user_id)
    settings = whale["users"].setdefault(uid, {})
    if not isinstance(settings, dict):
        settings = {}
        whale["users"][uid] = settings
    if not isinstance(settings.get("enabled"), bool):
        settings["enabled"] = True
    threshold = _num(settings.get("threshold_usd"))
    if threshold is None or threshold <= 0:
        threshold = _cfg_num(cfg, "default_threshold_usd",
                             DEFAULT_THRESHOLD_USD)
        settings["threshold_usd"] = threshold
    if not isinstance(settings.get("seen_tx"), list):
        settings["seen_tx"] = []
    if not isinstance(settings.get("last_alert_by_mint"), dict):
        settings["last_alert_by_mint"] = {}
    if not isinstance(settings.get("alert_times_ms"), list):
        settings["alert_times_ms"] = []
    return settings


def set_whale_settings(state, user_id, enabled=None, threshold_usd=None,
                       cfg=None):
    """Update toggle / threshold. Returns (settings, error).

    Threshold must be a number within [MIN_THRESHOLD_USD,
    MAX_THRESHOLD_USD] — a $1 threshold would alert on every trade
    and defeat the rate limits' purpose."""
    settings = get_whale_settings(state, user_id, cfg)
    if enabled is not None:
        if not isinstance(enabled, bool):
            return None, "whale enabled must be true or false"
        settings["enabled"] = enabled
    if threshold_usd is not None:
        value = _num(threshold_usd)
        if value is None:
            return None, "whale threshold must be a number"
        if not (MIN_THRESHOLD_USD <= value <= MAX_THRESHOLD_USD):
            return None, (f"whale threshold must be between "
                          f"${MIN_THRESHOLD_USD:,.0f} and "
                          f"${MAX_THRESHOLD_USD:,.0f}")
        settings["threshold_usd"] = value
    return settings, None


# --------------------------------------------------------- token sources ----

def _add_token(bucket, mint, symbol, source):
    if not mint or not isinstance(mint, str):
        return
    entry = bucket.setdefault(mint, {"mint": mint, "symbol": symbol or "?",
                                     "sources": []})
    if symbol and entry["symbol"] == "?":
        entry["symbol"] = symbol
    if source not in entry["sources"]:
        entry["sources"].append(source)


def _add_watchlist(bucket, watchlist, source="watchlist"):
    for item in watchlist or []:
        if isinstance(item, str):
            _add_token(bucket, item, None, source)
        elif isinstance(item, dict):
            _add_token(bucket, item.get("mint"), item.get("symbol"), source)


def _add_positions(bucket, positions, source="position"):
    for pos in positions or []:
        if isinstance(pos, dict):
            _add_token(bucket, pos.get("mint"), pos.get("symbol"), source)


def collect_user_tokens(cfg, state):
    """{user_id: {mint: {"mint", "symbol", "sources"}}} — pure.

    Sources: "position" (open paper position), "watchlist" (per-user
    or the global panel watchlist for the admin), "league" (admin's
    league portfolios). Users with no tokens are omitted."""
    admin = _admin_id(cfg)
    out = {}

    def bucket(uid):
        return out.setdefault(str(uid), {})

    for uid, pf in ((state or {}).get("users") or {}).items():
        if not isinstance(pf, dict):
            continue
        _add_positions(bucket(uid), pf.get("positions"))
        _add_watchlist(bucket(uid), pf.get("watchlist"))
        _add_watchlist(bucket(uid), pf.get("mint_watchlist"))
    # Global panel watchlist + pre-migration / league positions: admin's.
    _add_watchlist(bucket(admin), (state or {}).get("mint_watchlist"))
    _add_positions(bucket(admin), (state or {}).get("positions"))
    league = ((state or {}).get("league") or {}).get("portfolios") or {}
    for pf in league.values():
        if isinstance(pf, dict):
            _add_positions(bucket(admin), pf.get("positions"),
                           source="league")
    return {uid: tokens for uid, tokens in out.items() if tokens}


# ------------------------------------------------------------ fetchers ----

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


def _default_fetch_trades(cfg):
    """GeckoTerminal pool trades (raw payload), smart_money's client."""
    from smart_money import GeckoTerminalClient
    client = GeckoTerminalClient(cfg or {})
    return client.pool_trades


def _normalize_trades(payload):
    """Raw GeckoTerminal payload OR pre-normalized trade dicts ->
    [{wallet, kind, volume_usd, price, bought_at, tx}]. Never raises."""
    if isinstance(payload, list) and payload and all(
            isinstance(t, dict) and "volume_usd" in t and "kind" in t
            for t in payload):
        return [{
            "wallet": t.get("wallet"), "kind": str(t.get("kind")).lower(),
            "volume_usd": _num(t.get("volume_usd")),
            "price": _num(t.get("price", t.get("price_usd"))),
            "bought_at": t.get("bought_at") or t.get("timestamp"),
            "tx": t.get("tx") or t.get("tx_hash"),
        } for t in payload]
    try:
        from smart_money import parse_gt_trades
        return parse_gt_trades(payload)
    except Exception:
        return []


def _best_pair(pairs):
    try:
        from scanner import best_solana_pair
        return best_solana_pair(pairs)
    except Exception:
        sol = [p for p in (pairs or []) if p.get("chainId") == "solana"]
        if not sol:
            return None
        return max(sol, key=lambda p: (p.get("liquidity") or {}).get("usd")
                   or 0)


def _trade_time_ms(value):
    """Parse a GeckoTerminal block_timestamp (ISO-8601) to epoch ms."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        # epoch seconds or ms, whichever is plausible
        return int(value * 1000) if value < 10_000_000_000 else int(value)
    try:
        text = str(value).strip().replace("Z", "+00:00")
        moment = datetime.fromisoformat(text)
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        return int(moment.timestamp() * 1000)
    except (TypeError, ValueError):
        return None


# --------------------------------------------------------------- engine ----

def check_whale_alerts(cfg, state, fetch_trades=None, fetch_pairs=None,
                       now_ms=None, force=False):
    if (cfg or {}).get("mode") == "majors":
        return {"alerts": [], "errors": [], "pools_checked": 0, "mints_checked": 0}
    """One whale-alert poll. Returns a summary dict; never raises.

    fetch_trades(pool_address) -> raw GeckoTerminal payload (or
    pre-normalized trade dicts); fetch_pairs(mints) -> DexScreener
    pair dicts. Both injectable for tests; defaults reuse
    smart_money.GeckoTerminalClient and scanner.LiveClient.

    Summary: {"alerts": [alert...], "errors": [...],
              "pools_checked": int, "mints_watched": int,
              "skipped_reason": None | "disabled" | "interval" |
                                "rate-limit backoff" | "no watched tokens"}
    Alert: {"kind": "whale_buy", "user_id", "mint", "symbol", "name",
            "amount_usd", "price_usd", "liquidity_usd", "wallet",
            "tx_hash", "pool_address", "dex_id", "dexscreener_url",
            "sources", "threshold_usd", "time_ms"}
    The caller delivers alerts (per user_id, in the user's language)
    and saves state. Virtual money only — alerts, never trades."""
    summary = {"alerts": [], "errors": [], "pools_checked": 0,
               "mints_watched": 0, "skipped_reason": None}
    whale_cfg = _cfg_section(cfg)
    if whale_cfg.get("enabled", True) is False:
        summary["skipped_reason"] = "disabled"
        return summary
    now = int(now_ms if now_ms is not None else time.time() * 1000)
    whale = _whale_state(state)
    poll_ms = int(_cfg_num(cfg, "poll_seconds", DEFAULT_POLL_SECONDS)) * 1000
    if not force and whale.get("last_run_ms") and \
            now - whale["last_run_ms"] < poll_ms:
        summary["skipped_reason"] = "interval"
        return summary
    if whale.get("backoff_until_ms") and now < whale["backoff_until_ms"]:
        summary["skipped_reason"] = "rate-limit backoff"
        return summary

    # Enabled users and their tokens; disabled users cost no fetches
    # unless another enabled user watches the same mint.
    user_tokens = {}
    for uid, tokens in collect_user_tokens(cfg, state).items():
        if get_whale_settings(state, uid, cfg)["enabled"]:
            user_tokens[uid] = tokens
    mint_users = {}
    for uid, tokens in user_tokens.items():
        for mint in tokens:
            mint_users.setdefault(mint, []).append(uid)
    summary["mints_watched"] = len(mint_users)
    if not mint_users:
        whale["last_run_ms"] = now
        summary["skipped_reason"] = "no watched tokens"
        return summary

    # Stagger: at most max_pools_per_run mints per run, rotating cursor
    # over the sorted mint list so nobody starves on a long watchlist.
    mints = sorted(mint_users)
    max_pools = max(1, int(_cfg_num(cfg, "max_pools_per_run",
                                    DEFAULT_MAX_POOLS_PER_RUN)))
    if len(mints) > max_pools:
        cursor = int(whale.get("pool_cursor") or 0) % len(mints)
        rotated = mints[cursor:] + mints[:cursor]
        mints = rotated[:max_pools]
        whale["pool_cursor"] = (cursor + max_pools) % len(mint_users)

    # Resolve pools + symbol/price/liquidity in batched DexScreener calls.
    if fetch_pairs is None:
        fetch_pairs = _default_fetch_pairs(cfg)
    pairs_by_mint = {}
    try:
        for pair in fetch_pairs(mints) or []:
            if not isinstance(pair, dict):
                continue
            base = (pair.get("baseToken") or {}).get("address")
            if base in mint_users:
                pairs_by_mint.setdefault(base, []).append(pair)
    except Exception as exc:
        summary["errors"].append(f"dexscreener: {exc}")
        whale["last_run_ms"] = now
        return summary

    if fetch_trades is None:
        fetch_trades = _default_fetch_trades(cfg)
    try:
        from smart_money import DiscoveryRateLimited
    except Exception:  # pragma: no cover - smart_money ships with the bot
        class DiscoveryRateLimited(Exception):
            pass

    cooldown_ms = int(_cfg_num(cfg, "cooldown_minutes",
                               DEFAULT_COOLDOWN_MINUTES)) * 60 * 1000
    max_per_hour = max(1, int(_cfg_num(cfg, "max_alerts_per_hour",
                                       DEFAULT_MAX_ALERTS_PER_HOUR)))
    cache_ttl_ms = int(_cfg_num(cfg, "cache_ttl_seconds",
                                DEFAULT_CACHE_TTL_SECONDS)) * 1000
    max_age_ms = int(_cfg_num(cfg, "max_trade_age_minutes",
                              DEFAULT_MAX_TRADE_AGE_MINUTES)) * 60 * 1000

    for mint in mints:
        pair = _best_pair(pairs_by_mint.get(mint) or [])
        pool = (pair or {}).get("pairAddress")
        if not pool:
            continue  # no DexScreener pair yet: nothing to watch
        cached = _POOL_CACHE.get(pool)
        if cached and cache_ttl_ms > 0 and now - cached[0] < cache_ttl_ms:
            trades = cached[1]
        else:
            try:
                trades = _normalize_trades(fetch_trades(pool))
            except DiscoveryRateLimited:
                strikes = int(whale.get("consecutive_429") or 0) + 1
                whale["consecutive_429"] = strikes
                backoff_min = min(360, 5 * (2 ** (strikes - 1)))
                whale["backoff_until_ms"] = now + backoff_min * 60 * 1000
                summary["errors"].append(
                    f"geckoterminal 429: backoff {backoff_min}m")
                break  # stop fetching; remaining pools wait for next run
            except Exception as exc:
                summary["errors"].append(f"geckoterminal {pool[:8]}: {exc}")
                continue
            _POOL_CACHE[pool] = (now, trades)
            whale["consecutive_429"] = 0
        summary["pools_checked"] += 1

        base = (pair.get("baseToken") or {})
        buys = []
        for trade in trades:
            if trade.get("kind") != "buy":
                continue
            volume = _num(trade.get("volume_usd"))
            if volume is None or volume <= 0:
                continue
            trade_ms = _trade_time_ms(trade.get("bought_at"))
            if trade_ms is not None and max_age_ms > 0 and \
                    now - trade_ms > max_age_ms:
                continue  # stale sample entry, not a fresh whale
            key = trade.get("tx") or (
                f"{pool}:{trade.get('wallet')}:{volume}:"
                f"{trade.get('bought_at')}"
                if trade.get("wallet") and trade.get("bought_at") else None)
            if not key:
                continue  # cannot dedupe -> never alert on it
            buys.append((volume, key, trade))
        buys.sort(key=lambda item: -item[0])  # biggest wins the slot

        for uid in mint_users[mint]:
            settings = get_whale_settings(state, uid, cfg)
            threshold = settings["threshold_usd"]
            seen = set(settings["seen_tx"])
            # Rolling-hour window, pruned in place.
            settings["alert_times_ms"] = [
                ts for ts in settings["alert_times_ms"]
                if isinstance(ts, (int, float)) and now - ts < _HOUR_MS]
            for volume, key, trade in buys:
                if volume < threshold or key in seen:
                    continue
                # Mark seen even when suppressed below: no stale replay.
                seen.add(key)
                settings["seen_tx"].append(key)
                last = settings["last_alert_by_mint"].get(mint)
                if isinstance(last, (int, float)) and \
                        now - last < cooldown_ms:
                    continue
                if len(settings["alert_times_ms"]) >= max_per_hour:
                    continue
                settings["last_alert_by_mint"][mint] = now
                settings["alert_times_ms"].append(now)
                token = user_tokens[uid][mint]
                summary["alerts"].append({
                    "kind": "whale_buy",
                    "user_id": uid,
                    "mint": mint,
                    "symbol": base.get("symbol") or token["symbol"],
                    "name": base.get("name") or "?",
                    "amount_usd": volume,
                    "price_usd": _num(trade.get("price"))
                                 or _num(pair.get("priceUsd")),
                    "liquidity_usd": _num(
                        (pair.get("liquidity") or {}).get("usd")),
                    "wallet": trade.get("wallet"),
                    "tx_hash": trade.get("tx"),
                    "pool_address": pool,
                    "dex_id": pair.get("dexId"),
                    "dexscreener_url": pair.get("url"),
                    "sources": list(token["sources"]),
                    "threshold_usd": threshold,
                    "time_ms": now,
                })
            del settings["seen_tx"][:max(
                0, len(settings["seen_tx"]) - MAX_SEEN_TX_PER_USER)]

    whale["last_run_ms"] = now
    return summary


# ------------------------------------------------------------ formatting ----

def format_whale_alert(alert, lang="fa"):
    """Localized alert text. Keys whale_* are added to i18n.py by the
    coordinator (see INTEGRATION_whale_grad.md); until then i18n.t
    falls back to the key name, so do not ship the hook before the
    keys land."""
    from i18n import t
    lines = [
        t(lang, "whale_title", symbol=alert.get("symbol") or "?"),
        t(lang, "whale_amount", amount=float(alert.get("amount_usd") or 0)),
    ]
    if alert.get("price_usd") is not None:
        price = float(alert["price_usd"])
        lines.append(t(lang, "whale_price",
                       price=(f"${price:.8f}" if price < 0.01
                              else f"${price:,.4f}")))
    if alert.get("liquidity_usd") is not None:
        lines.append(t(lang, "whale_liquidity",
                       liquidity=float(alert["liquidity_usd"])))
    if alert.get("wallet"):
        lines.append(t(lang, "whale_wallet",
                       wallet=str(alert["wallet"])[:8]))
    if alert.get("dexscreener_url"):
        lines.append(f"🔗 {alert['dexscreener_url']}")
    lines.append(t(lang, "whale_warning"))
    return "\n".join(lines)
