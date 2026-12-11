"""Memeify — Smart-money copy-trade ALERTS (stdlib only).

Watches a list of Solana wallet addresses (config.json
``smart_money_watchlist``) and alerts when one of them BUYS a token
it did not hold before (or tops up an existing holding).

Mechanism (public Solana RPC only, no paid API, no website):
  1. Poll getSignaturesForAddress per wallet (newest first).
  2. For each NEW signature, fetch the transaction with encoding
     "base64" — the response is small, and its ``meta`` still carries
     preTokenBalances / postTokenBalances.
  3. Diff the balances owned by the wallet: a mint whose post amount
     is > 0 while its pre amount was 0 is a NEW buy; post > pre > 0
     is a TOP-UP. (Sells are not alerted — this is a buy radar.)

Honest limits (also in README):
  * Polling, not websocket: a buy is seen at the next poll, and fast
    in-and-out trades inside one poll interval can be missed entirely.
  * The RPC only shows WHAT happened, never intent: a "buy" can be a
    creator adding liquidity, a bot, or a dust airdrop. The alert
    includes the RugCheck / radar score so a bad coin is flagged.
  * This is ALERTS only — it never buys anything, holds no keys, and
    never copies a trade automatically.
  * Public RPC is flaky (dropped connections seen live 2026-12-10):
    every call retries transient errors with backoff, and a failed
    wallet is skipped, never killing the scan.
  * The watchlist is EMPTY by default. Until the admin supplies wallet
    addresses, this feature is OFF and makes zero RPC calls.
"""

import time

from i18n import band_label, t, translate_error, translate_reason

# Backoff between retries of a transient RPC failure (seconds).
RETRY_DELAYS = (1, 2, 4)

_TRANSIENT_NAMES = {
    "IncompleteRead", "RemoteDisconnected", "ConnectionResetError",
    "TimeoutError", "URLError", "HTTPError", "BadStatusLine",
}


def _is_transient(exc):
    """True for network / rate-limit errors worth retrying."""
    if exc.__class__.__name__ in _TRANSIENT_NAMES:
        # urllib HTTPError carries a code: only 429/5xx are transient.
        code = getattr(exc, "code", None)
        if code is not None and code not in (429, 500, 502, 503, 504):
            return False
        return True
    return False


def _call_with_retry(fn, delays=RETRY_DELAYS, sleep=time.sleep):
    """Call fn(); retry transient errors with backoff. Returns fn() result."""
    last = None
    for attempt, delay in enumerate(list(delays) + [None]):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 - retried selectively below
            last = exc
            if not _is_transient(exc) or delay is None:
                raise
            sleep(delay)
    raise last  # pragma: no cover - loop always raises or returns


# ------------------------------------------------------------ detection ----

def detect_buys_in_tx(tx, wallet):
    """Pure detection: which tokens did ``wallet`` acquire in this tx?

    Compares meta.preTokenBalances / postTokenBalances for token
    accounts owned by the wallet. Returns a list of dicts:
      {"mint", "kind": "new" | "topup", "amount", "prev_amount"}
    Empty list when nothing was acquired (or the tx has no balances).
    Never raises.
    """
    try:
        meta = (tx or {}).get("meta") or {}
        pre = meta.get("preTokenBalances") or []
        post = meta.get("postTokenBalances") or []
        pre_map = {}
        for entry in pre:
            if entry.get("owner") == wallet:
                amount = (entry.get("uiTokenAmount") or {}).get("uiAmount") or 0
                pre_map[entry.get("mint")] = amount
        buys = []
        for entry in post:
            if entry.get("owner") != wallet:
                continue
            mint = entry.get("mint")
            if not mint:
                continue
            amount = (entry.get("uiTokenAmount") or {}).get("uiAmount") or 0
            prev = pre_map.get(mint, 0)
            if amount > 0 and prev == 0:
                buys.append({"mint": mint, "kind": "new", "amount": amount, "prev_amount": 0})
            elif prev > 0 and amount >= prev * 1.10:
                # Top-up only when the balance grew by >= 10%: tiny
                # changes (e.g. +0.08% USDC dust from a swap) are noise,
                # not a buy. Seen live 2026-12-10.
                buys.append({"mint": mint, "kind": "topup", "amount": amount, "prev_amount": prev})
        return buys
    except Exception:
        return []


# -------------------------------------------------------------- watcher ----

MAX_SEEN_PER_WALLET = 200


class SmartMoneyWatcher:
    """Poll watched wallets for new token buys. Fail-soft by design."""

    def __init__(self, cfg, client, state, watchlist=None):
        self.cfg = cfg
        self.client = client
        self.state = state
        sm = cfg.get("smart_money", {})
        self.enabled = bool(sm.get("enabled", True))
        self.poll_seconds = int(sm.get("poll_seconds", 60))
        self.max_signatures = int(sm.get("max_signatures", 10))
        self.max_tx_per_poll = int(sm.get("max_tx_per_poll", 10))
        # watchlist override: the bot passes config list merged with
        # state["smart_watchlist"] (admin /smartadd). Default = config
        # only, preserving the old behaviour (empty -> zero RPC calls).
        if watchlist is None:
            watchlist = cfg.get("smart_money_watchlist") or []
        seen = set()
        self.watchlist = []
        for wallet in watchlist:
            if wallet and wallet not in seen:
                seen.add(wallet)
                self.watchlist.append(wallet)
        self.state.setdefault("smart_money", {})
        self.state["smart_money"].setdefault("seen_signatures", {})

    @property
    def active(self):
        """True only when the feature is enabled AND has wallets to watch."""
        return self.enabled and bool(self.watchlist)

    def _seen(self, wallet):
        seen = self.state["smart_money"]["seen_signatures"]
        return set(seen.get(wallet, []))

    def _remember(self, wallet, signature):
        seen = self.state["smart_money"]["seen_signatures"]
        lst = seen.setdefault(wallet, [])
        if signature not in lst:
            lst.append(signature)
        del lst[:max(0, len(lst) - MAX_SEEN_PER_WALLET)]

    def poll_once(self):
        """One poll over all watched wallets.

        Returns {"enabled", "wallets_checked", "buys", "errors"}.
        With an empty watchlist (or disabled) this makes NO RPC calls.
        """
        result = {"enabled": self.active, "wallets_checked": 0, "buys": [], "errors": []}
        if not self.active:
            return result
        for wallet in self.watchlist:
            try:
                sigs = _call_with_retry(
                    lambda w=wallet: self.client.wallet_signatures(w, limit=self.max_signatures))
            except Exception as exc:
                result["errors"].append(f"{wallet[:12]}… signatures failed: {exc}")
                continue
            result["wallets_checked"] += 1
            seen = self._seen(wallet)
            fresh = [s for s in (sigs or []) if s.get("signature") and s["signature"] not in seen]
            # newest first (as returned); cap the tx fetches per poll so a
            # very active wallet cannot stall the whole bot cycle.
            for entry in fresh[:self.max_tx_per_poll]:
                sig = entry["signature"]
                try:
                    tx = _call_with_retry(lambda s=sig: self.client.transaction_meta(s))
                except Exception as exc:
                    result["errors"].append(f"{sig[:12]}… tx fetch failed: {exc}")
                    # Do NOT remember a failed fetch: the signature stays
                    # unseen and is retried on the next poll (a buy inside
                    # it must not be silently lost). It sits at the end
                    # of the newest-first list, so it never crowds out
                    # newer signatures.
                    continue
                if tx:
                    for buy in detect_buys_in_tx(tx, wallet):
                        buy.update({
                            "wallet": wallet,
                            "signature": sig,
                            "slot": entry.get("slot"),
                            "block_time": entry.get("blockTime"),
                        })
                        result["buys"].append(buy)
                self._remember(wallet, sig)
            # signatures beyond the per-poll cap stay unseen: they are
            # picked up on the next poll (cursor only advances past what
            # was actually examined).
            for entry in fresh[self.max_tx_per_poll:]:
                pass
        return result


# ------------------------------------------------------------ enrichment ----

def enrich_buy(client, buy):
    """Add name/symbol/price/liquidity + radar score to a detected buy.

    Returns the buy dict with extra keys, or with "error" when the
    enrichment fetch fails. Never raises.
    """
    from scanner import best_solana_pair
    from rug_radar import score_token

    mint = buy["mint"]
    try:
        pairs = client.token_pairs(mint)
    except Exception as exc:
        buy["error"] = f"DexScreener pairs fetch failed: {exc}"
        return buy
    pair = best_solana_pair(pairs)
    if pair is None:
        buy["error"] = "no Solana pair on DexScreener yet"
        return buy
    try:
        rug = client.rugcheck(mint)
    except Exception:
        rug = None
    radar = score_token(pair, rug)
    base = pair.get("baseToken") or {}
    buy.update({
        "name": base.get("name") or (rug or {}).get("tokenMeta", {}).get("name") or "?",
        "symbol": base.get("symbol") or (rug or {}).get("tokenMeta", {}).get("symbol") or "?",
        "price_usd": pair.get("priceUsd"),
        "liquidity_usd": (pair.get("liquidity") or {}).get("usd"),
        "dexscreener_url": pair.get("url"),
        "radar_score": radar["score"],
        "radar_band": radar["band"],
        "radar_band_fa": radar["band_fa"],
        "radar_emoji": radar["emoji"],
        "radar_reasons": radar["reasons"],
    })
    return buy


def format_buy_alert(buy, lang="fa"):
    """Localized alert text for one enriched buy."""
    kind = t(lang, "smart_new" if buy.get("kind") == "new" else "smart_topup")
    amount = (f"{buy.get('amount'):,.0f}"
              if isinstance(buy.get("amount"), (int, float))
              else t(lang, "unknown_value"))
    lines = [
        t(lang, "smart_title"),
        "",
        t(lang, "smart_wallet", wallet=buy.get("wallet", "")[:8], kind=kind),
        f"🪙 {buy.get('name')} (${buy.get('symbol')})",
        t(lang, "token_amount", value=amount),
    ]
    if buy.get("price_usd") is not None:
        try:
            price = (f"${float(buy['price_usd']):.8f}" if float(buy["price_usd"]) < 0.01
                     else f"${float(buy['price_usd']):,.4f}")
            lines.append(t(lang, "price", value=price))
        except (TypeError, ValueError):
            pass
    if buy.get("liquidity_usd") is not None:
        lines.append(t(lang, "liquidity", value=buy["liquidity_usd"]))
    if buy.get("radar_score") is not None:
        lines.append(t(lang, "smart_radar", emoji=buy.get("radar_emoji", ""),
                       score=buy["radar_score"],
                       band=band_label(buy.get("radar_band"), lang)))
        for reason in (buy.get("radar_reasons") or [])[:3]:
            lines.append(f"  {translate_reason(reason, lang)}")
    if buy.get("dexscreener_url"):
        lines.append(f"🔗 {buy['dexscreener_url']}")
    if buy.get("error"):
        lines.append(f"⚠️ {translate_error(buy['error'], lang)}")
    lines.append("")
    lines.append(t(lang, "smart_warning"))
    return "\n".join(lines)


# ------------------------------------------------------------- clusters ----

# Alert threshold: this many DISTINCT watched wallets buying the same
# token inside one check window = cluster alert (config override:
# smart_money.cluster_min_wallets).
CLUSTER_MIN_WALLETS = 3


def find_clusters(buys, threshold=CLUSTER_MIN_WALLETS):
    """Group one poll's buys by mint; return clusters where at least
    ``threshold`` distinct watched wallets bought the same token.

    Each cluster: {mint, symbol, name, wallets, count, buys}. Pure."""
    by_mint = {}
    for buy in buys or []:
        mint = buy.get("mint")
        if not mint:
            continue
        by_mint.setdefault(mint, []).append(buy)
    clusters = []
    for mint, group in by_mint.items():
        wallets = []
        for buy in group:
            wallet = buy.get("wallet")
            if wallet and wallet not in wallets:
                wallets.append(wallet)
        if len(wallets) >= threshold:
            first = group[0]
            clusters.append({
                "mint": mint,
                "symbol": first.get("symbol") or "?",
                "name": first.get("name") or "?",
                "wallets": wallets,
                "count": len(wallets),
                "buys": group,
            })
    clusters.sort(key=lambda c: -c["count"])
    return clusters


def format_cluster_alert(cluster, lang="fa"):
    """Localized cluster alert (>=3 watched wallets, same token)."""
    wallets = "\n".join(f"• {w[:8]}…" for w in cluster.get("wallets", []))
    lines = [
        t(lang, "smart_cluster", count=cluster.get("count", 0),
          symbol=cluster.get("symbol") or "?", wallets=wallets),
    ]
    first = (cluster.get("buys") or [{}])[0]
    if first.get("radar_score") is not None:
        lines.append(t(lang, "smart_radar", emoji=first.get("radar_emoji", ""),
                       score=first["radar_score"],
                       band=band_label(first.get("radar_band"), lang)))
    if first.get("dexscreener_url"):
        lines.append(f"🔗 {first['dexscreener_url']}")
    lines.append("")
    lines.append(t(lang, "smart_cluster_hint"))
    return "\n".join(lines)


# ----------------------------------------------------------- discovery ----
"""Auto-discovery of smart-money wallet CANDIDATES (admin-approved).

Free APIs only: DexScreener (pool address via pairAddress) +
GeckoTerminal public API (pool trades). No signups, no keyed APIs.

Honest limits: GeckoTerminal pool trades are SAMPLED and RECENT only
(the endpoint returns the latest trades, not a token's full history),
so "early buyer" means early within the available window / lowest
price quartile, not necessarily a launch sniper. There is no true
wallet PnL without a keyed API (Birdeye/Helius/...), so the score is
a heuristic: repeat early appearances across multiple distinct
winner tokens. It is NOT proven profit. Candidates therefore wait
for admin approval (/smartcandidates) unless
cfg smart_money.auto_approve_top_n > 0.
"""

import json as _json
import time as _time
import urllib.error as _urlerr
import urllib.request as _urlreq

GT_BASE = "https://api.geckoterminal.com/api/v2"
DISCOVERY_INTERVAL_MINUTES = 30     # cycle-based, rate-limit aware
DISCOVERY_MAX_POOLS = 5             # pools checked per run (cap)
DISCOVERY_CACHE_TTL_MS = 6 * 3600 * 1000
DISCOVERY_RECHECK_MS = 24 * 3600 * 1000  # don't recheck a mint sooner
CANDIDATES_CAP = 50
MIN_BUY_USD = 10.0                  # ignore dust
MAX_BUY_USD = 50000.0               # ignore whale outliers
AUTO_APPROVE_MIN_SCORE = 70         # only used when auto_approve_top_n > 0


class DiscoveryRateLimited(Exception):
    """GeckoTerminal answered 429: back off, serve stale cache."""


class GeckoTerminalClient:
    """Minimal public-API client; injectable http_get for tests."""

    def __init__(self, cfg=None, http_get=None, timeout=8):
        sm = (cfg or {}).get("smart_money", {})
        self.base = str(sm.get("geckoterminal_base") or GT_BASE).rstrip("/")
        self.timeout = timeout
        self._http_get = http_get

    def pool_trades(self, pool):
        """Raw payload of GET /networks/solana/pools/{pool}/trades."""
        url = f"{self.base}/networks/solana/pools/{pool}/trades"
        if self._http_get is not None:
            return self._http_get(url)
        req = _urlreq.Request(url, headers={
            "Accept": "application/json", "User-Agent": "Memeify/1.0"})
        try:
            with _urlreq.urlopen(req, timeout=self.timeout) as resp:
                return _json.load(resp)
        except _urlerr.HTTPError as exc:
            if exc.code == 429:
                raise DiscoveryRateLimited("GeckoTerminal 429") from exc
            raise


def _num(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if value == value else None  # NaN guard


def parse_gt_trades(payload):
    """Tolerant GeckoTerminal trades parser -> normalized list:
    {wallet, kind, volume_usd, price, bought_at, tx}. Never raises on
    shape changes; unknown shapes yield []."""
    items = []
    if isinstance(payload, dict):
        data = payload.get("data")
        if isinstance(data, list):
            items = data
        elif isinstance(payload.get("trades"), list):
            items = payload["trades"]
    elif isinstance(payload, list):
        items = payload
    out = []
    for item in items:
        if not isinstance(item, dict):
            continue
        attrs = item.get("attributes") if isinstance(
            item.get("attributes"), dict) else item
        wallet = (attrs.get("tx_from_address") or attrs.get("from_address")
                  or attrs.get("wallet") or attrs.get("buyer")
                  or attrs.get("address"))
        if not wallet:
            continue
        kind = str(attrs.get("kind") or attrs.get("type")
                   or attrs.get("side") or "").lower()
        if kind not in ("buy", "sell"):
            continue
        volume = _num(attrs.get("volume_in_usd")
                      if attrs.get("volume_in_usd") is not None
                      else attrs.get("volume_usd", attrs.get("usd")))
        price = _num(attrs.get("price_from_in_usd")
                     if attrs.get("price_from_in_usd") is not None
                     else attrs.get("price_usd", attrs.get("price")))
        out.append({
            "wallet": str(wallet), "kind": kind, "volume_usd": volume,
            "price": price,
            "bought_at": attrs.get("block_timestamp")
                         or attrs.get("timestamp") or attrs.get("time"),
            "tx": attrs.get("tx_hash") or attrs.get("tx") or attrs.get("hash"),
        })
    return out


def early_buyers(trades):
    """Early-buyer wallets from normalized trades.

    Buys only; dust (<$10) and whale outliers (>$50k) ignored when a
    USD volume is known. "Early" = earliest quartile by time OR
    lowest price quartile (sampled data — see module note). Returns
    {wallet: best_trade} keeping each wallet's earliest early buy."""
    buys = []
    for trade in trades or []:
        if trade.get("kind") != "buy" or not trade.get("wallet"):
            continue
        volume = trade.get("volume_usd")
        if volume is not None and not (MIN_BUY_USD <= volume <= MAX_BUY_USD):
            continue
        buys.append(trade)
    if not buys:
        return {}
    by_time = sorted(buys, key=lambda x: str(x.get("bought_at") or ""))
    cut = max(1, (len(by_time) + 3) // 4)
    early = {id(x) for x in by_time[:cut]}
    priced = sorted((x for x in buys if x.get("price")),
                    key=lambda x: x["price"])
    if priced:
        pcut = max(1, (len(priced) + 3) // 4)
        early |= {id(x) for x in priced[:pcut]}
    out = {}
    for trade in by_time:  # earliest first: keep first sighting
        if id(trade) in early and trade["wallet"] not in out:
            out[trade["wallet"]] = trade
    return out


def score_candidate(evidence):
    """Heuristic 0-100 from evidence [{mint, symbol, volume_usd,...}].

    Main signal: distinct winner tokens with an early buy
    (1->25, 2->55, 3->75, 4->88, 5+->95). Small bonus when the
    typical buy size is sane ($50-$5k). Not proven profit."""
    mints = {e.get("mint") for e in evidence or [] if e.get("mint")}
    base = {0: 0, 1: 25, 2: 55, 3: 75, 4: 88}.get(len(mints), 95)
    volumes = sorted(v for v in (_num(e.get("volume_usd"))
                                 for e in evidence or []) if v)
    bonus = 0
    if volumes:
        median = volumes[len(volumes) // 2]
        if 50 <= median <= 5000:
            bonus = 5
    return min(100, base + bonus)


def winner_tokens(state, limit=DISCOVERY_MAX_POOLS):
    """Recent successful tokens: closed trades with positive PnL
    first, then recent alerts, then passed radar scorings.
    Returns [{mint, symbol}] deduped, newest-ish first."""
    seen, out = set(), []

    def add(mint, symbol):
        if mint and mint not in seen:
            seen.add(mint)
            out.append({"mint": mint, "symbol": symbol or "?"})

    users = (state or {}).get("users") or {}
    for pf in users.values():
        if isinstance(pf, dict):
            for trade in reversed(pf.get("trades") or []):
                if _num(trade.get("pnl_usd")) and trade["pnl_usd"] > 0:
                    add(trade.get("mint"), trade.get("symbol"))
    for alert in reversed((state or {}).get("recent_alerts") or []):
        add(alert.get("mint"), alert.get("symbol"))
    for score in reversed((state or {}).get("recent_scores") or []):
        if score.get("passed"):
            add(score.get("mint"), score.get("symbol"))
    return out[:limit] if limit else out


def pending_candidates(state):
    rows = [c for c in (state or {}).get("smart_candidates") or []
            if isinstance(c, dict) and c.get("status") == "pending"]
    return sorted(rows, key=lambda c: -(_num(c.get("score")) or 0))


def _prune_candidates(state):
    rows = state.get("smart_candidates") or []
    while len(rows) > CANDIDATES_CAP:
        pending = [c for c in rows if c.get("status") == "pending"]
        if pending:
            victim = min(pending, key=lambda c: _num(c.get("score")) or 0)
        else:  # keep rejected memory as long as possible
            victim = min(rows, key=lambda c: c.get("last_seen_ms") or 0)
        rows.remove(victim)
    state["smart_candidates"] = rows


def approve_candidate(cfg, state, address):
    """Approve -> status approved + state smart_watchlist. (ok, count)"""
    for cand in state.get("smart_candidates") or []:
        if cand.get("address") == address and cand.get("status") == "pending":
            cand["status"] = "approved"
            watchlist = state.setdefault("smart_watchlist", [])
            if address not in watchlist:
                watchlist.append(address)
            return True, len(watchlist)
    return False, len(state.get("smart_watchlist") or [])


def reject_candidate(state, address):
    for cand in state.get("smart_candidates") or []:
        if cand.get("address") == address and cand.get("status") == "pending":
            cand["status"] = "rejected"
            return True
    return False


def run_discovery(cfg, state, dex_client=None, gt_client=None,
                  now_ms=None, force=False):
    """One discovery run. Returns a summary dict; never raises.

    Rate-limit aware: at most DISCOVERY_MAX_POOLS pools per run,
    per-pool trade cache (6h), mints not rechecked within 24h
    (unless force), GeckoTerminal 429 -> exponential backoff and
    stale-cache serving. Interval guard (~30 min) unless force."""
    summary = {"ran": False, "pools_checked": 0, "candidates_new": 0,
               "pending": len(pending_candidates(state)),
               "auto_approved": 0, "skipped_reason": None, "errors": []}
    sm = (cfg or {}).get("smart_money", {})
    if sm.get("discovery_enabled", True) is False:
        summary["skipped_reason"] = "disabled"
        return summary
    now = int(now_ms if now_ms is not None else _time.time() * 1000)
    disc = state.setdefault("smart_discovery", {})
    cache = disc.setdefault("cache", {})
    checked = disc.setdefault("checked_mints", {})
    interval_ms = int(sm.get("discovery_interval_minutes",
                             DISCOVERY_INTERVAL_MINUTES)) * 60 * 1000
    if not force and disc.get("last_run_ms") and \
            now - disc["last_run_ms"] < interval_ms:
        summary["skipped_reason"] = "interval"
        return summary
    if disc.get("backoff_until_ms") and now < disc["backoff_until_ms"]:
        summary["skipped_reason"] = "rate-limit backoff"
        return summary
    max_pools = int(sm.get("discovery_max_pools", DISCOVERY_MAX_POOLS))
    tokens = [tok for tok in winner_tokens(state, limit=0)
              if force or now - (checked.get(tok["mint"]) or 0)
              >= DISCOVERY_RECHECK_MS][:max_pools]
    if not tokens:
        disc["last_run_ms"] = now
        summary["ran"] = True
        summary["skipped_reason"] = "no winner tokens"
        return summary
    # Resolve pool addresses in ONE DexScreener batch call.
    pools = {}
    try:
        if dex_client is None:
            from scanner import LiveClient
            dex_client = LiveClient(cfg)
        from scanner import best_solana_pair
        pairs = dex_client.token_pairs_multi(
            [tok["mint"] for tok in tokens]) or []
        by_mint = {}
        for pair in pairs:
            base = (pair.get("baseToken") or {}).get("address")
            if base:
                by_mint.setdefault(base, []).append(pair)
        for tok in tokens:
            best = best_solana_pair(by_mint.get(tok["mint"]) or [])
            if best and best.get("pairAddress"):
                pools[tok["mint"]] = best["pairAddress"]
                if best.get("baseToken", {}).get("symbol"):
                    tok["symbol"] = best["baseToken"]["symbol"]
    except Exception as exc:
        summary["errors"].append(f"dexscreener: {exc}")
    if gt_client is None:
        gt_client = GeckoTerminalClient(cfg)
    watched = set((cfg or {}).get("smart_money_watchlist") or [])
    watched |= set(state.get("smart_watchlist") or [])
    candidates = state.setdefault("smart_candidates", [])
    by_address = {c.get("address"): c for c in candidates
                  if isinstance(c, dict)}
    rate_limited = False
    for tok in tokens:
        pool = pools.get(tok["mint"])
        if not pool:
            continue
        cached = cache.get(pool) or {}
        trades = None
        if cached.get("trades") is not None and not force and \
                now - (cached.get("fetched_ms") or 0) < DISCOVERY_CACHE_TTL_MS:
            trades = cached["trades"]
        elif rate_limited:
            trades = cached.get("trades")  # stale serving
        else:
            try:
                trades = parse_gt_trades(gt_client.pool_trades(pool))
                cache[pool] = {"fetched_ms": now, "trades": trades}
                disc["consecutive_429"] = 0
            except DiscoveryRateLimited:
                rate_limited = True
                strikes = int(disc.get("consecutive_429") or 0) + 1
                disc["consecutive_429"] = strikes
                backoff_min = min(360, 30 * (2 ** (strikes - 1)))
                disc["backoff_until_ms"] = now + backoff_min * 60 * 1000
                summary["errors"].append(
                    f"geckoterminal 429: backoff {backoff_min}m")
                trades = cached.get("trades")  # stale serving
            except Exception as exc:
                summary["errors"].append(f"geckoterminal {pool[:8]}: {exc}")
                trades = cached.get("trades")
        if trades is None:
            continue
        summary["pools_checked"] += 1
        checked[tok["mint"]] = now
        for wallet, trade in early_buyers(trades).items():
            if wallet in watched:
                continue
            evidence = {"mint": tok["mint"], "symbol": tok["symbol"],
                        "bought_at": trade.get("bought_at"),
                        "volume_usd": trade.get("volume_usd")}
            cand = by_address.get(wallet)
            if cand is None:
                cand = {"address": wallet, "score": 0, "evidence": [],
                        "first_seen_ms": now, "last_seen_ms": now,
                        "status": "pending"}
                candidates.append(cand)
                by_address[wallet] = cand
                summary["candidates_new"] += 1
            if cand.get("status") != "pending":
                cand["last_seen_ms"] = now
                continue  # never re-suggest approved/rejected
            if not any(e.get("mint") == tok["mint"]
                       for e in cand.get("evidence") or []):
                cand.setdefault("evidence", []).append(evidence)
            cand["last_seen_ms"] = now
            cand["score"] = score_candidate(cand["evidence"])
    disc["last_run_ms"] = now
    _prune_candidates(state)
    # Optional auto-approve: cfg smart_money.auto_approve_top_n
    # (default 0 = fully manual admin review).
    top_n = int(sm.get("auto_approve_top_n") or 0)
    if top_n > 0:
        min_score = _num(sm.get("auto_approve_min_score")) \
            or AUTO_APPROVE_MIN_SCORE
        for cand in pending_candidates(state)[:top_n]:
            if (_num(cand.get("score")) or 0) >= min_score:
                ok, _count = approve_candidate(cfg, state, cand["address"])
                if ok:
                    summary["auto_approved"] += 1
    summary["ran"] = True
    summary["pending"] = len(pending_candidates(state))
    return summary
