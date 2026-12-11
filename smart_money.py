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

    def __init__(self, cfg, client, state):
        self.cfg = cfg
        self.client = client
        self.state = state
        sm = cfg.get("smart_money", {})
        self.enabled = bool(sm.get("enabled", True))
        self.poll_seconds = int(sm.get("poll_seconds", 60))
        self.max_signatures = int(sm.get("max_signatures", 10))
        self.max_tx_per_poll = int(sm.get("max_tx_per_poll", 10))
        self.watchlist = list(cfg.get("smart_money_watchlist") or [])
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
