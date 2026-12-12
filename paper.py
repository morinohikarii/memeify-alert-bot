"""Memeify — paper-trading engine (virtual money ONLY).

No real money, no real wallets, no private keys, no on-chain transactions.
All trades are simulated against live DexScreener prices and recorded in
data/state.json. Starting balance defaults to $110 (config paper.*).

Rules (configurable in config.json):
  * Buy  : a coin that passed ALL enabled filters, fixed virtual size.
  * Sell : stop-loss (default -8%), take-profit (default +50%),
           or max hold time (default 60 minutes).
  * At most max_open_positions open at once; never spend more than the
    virtual cash balance.

CLI:
  python3 paper.py --dry-run   one live scan cycle, print alerts + trades
  python3 paper.py --stats     print virtual portfolio + stats from state
  python3 paper.py --reset     wipe paper state (positions/trades/balance)
"""

import argparse
import math
import re
import sys
import time

from i18n import strategy_label, t
from scanner import LiveClient, best_solana_pair, scan_once
from storage import (ADMIN_USER_ID, get_user_portfolio, load_config,
                     load_state, migrate_main_to_users, save_state)

MS = 1000

# --- manual paper trading (v2): per-user portfolios, virtual money only ---
BASE58_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
BSC_ADDRESS_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")


def chain_of_address(address):
    """'bsc' for 0x, 'solana' for base58 mints, 'majors' for MAJOR:BTC."""
    a = (address or "").strip()
    if a.upper().startswith("MAJOR:"):
        return "majors"
    if BSC_ADDRESS_RE.match(a):
        return "bsc"
    if BASE58_RE.match(a):
        return "solana"
    return None


def best_pair_for_chain(pairs, chain):
    """Highest-liquidity pair on one chain (DexScreener pair dicts)."""
    best, best_liq = None, -1.0
    for pair in pairs or []:
        if (pair.get("chainId") or "").lower() != chain:
            continue
        try:
            liq = float((pair.get("liquidity") or {}).get("usd") or 0)
        except (TypeError, ValueError):
            liq = 0.0
        if liq > best_liq:
            best, best_liq = pair, liq
    return best
MANUAL_MIN_USD = 1.0       # smallest manual trade
MANUAL_MAX_USD = 1000.0    # largest single manual trade (meme mode)
MANUAL_MAX_USD_MAJORS = 10000.0  # majors/Coinify: full $10k balance


def manual_max_usd(cfg):
    """Per-trade manual cap: config paper.manual_max_usd wins, else
    $10,000 in majors mode (Coinify balance), $1,000 for memes."""
    try:
        v = float(((cfg or {}).get("paper") or {}).get("manual_max_usd"))
        if v > 0:
            return v
    except (TypeError, ValueError):
        pass
    return (MANUAL_MAX_USD_MAJORS if (cfg or {}).get("mode") == "majors"
            else MANUAL_MAX_USD)
TOPUP_MAX_PER_USE = 100.0  # most virtual $ per /topup call
TOPUP_MAX_PER_DAY = 100.0  # most virtual $ per user per UTC day
TOPUP_MAX_BALANCE = 1000.0  # top-ups stop at this cash balance
MANUAL_MAX_TRADES_PER_MIN = 10  # per-user rate limit on buy/sell


def fetch_live_quote(cfg, mint, client=None):
    """Live DexScreener quote for one mint: (quote, error).

    quote = {"mint", "price_usd", "name", "symbol", "url"}.
    Never raises; on failure returns (None, reason). The caller (bot /
    panel) decides how to report the error. Paper only — no real trade.
    """
    # Majors mode: bare symbol (BTC) or MAJOR:BTC -> Binance quote.
    import majors as _majors
    sym = _majors.symbol_of_mint(mint) or (
        mint.strip().upper() if _majors.is_major_symbol(mint) else None)
    if sym:
        if _majors.mode_of(cfg) != "majors":
            return None, "این بات بازار میم‌کوینه؛ کوین اصلی (BTC) توی بات ترید معامله می‌شه"
        return _majors.quote_for_symbol(sym)
    chain = chain_of_address(mint or "")
    if chain is None:
        return None, "آدرس معتبر نیست (mint سولانا یا آدرس 0x شبکه‌ی BSC)"
    if client is None:
        client = LiveClient(cfg)
    try:
        pairs = client.token_pairs_multi([mint])
    except Exception as exc:
        return None, f"خطا در گرفتن قیمت زنده: {exc}"
    best = (best_solana_pair(pairs or []) if chain == "solana"
            else best_pair_for_chain(pairs or [], "bsc"))
    if best is None or not best.get("priceUsd"):
        return None, "برای این mint قیمت زنده‌ای پیدا نشد (شاید هنوز جفت معاملاتی ندارد)"
    try:
        price = float(best["priceUsd"])
    except (TypeError, ValueError):
        return None, "قیمت زنده نامعتبر است"
    if price <= 0:
        return None, "قیمت زنده نامعتبر است"
    base = best.get("baseToken") or {}
    try:
        liquidity_usd = float((best.get("liquidity") or {}).get("usd"))
    except (TypeError, ValueError):
        liquidity_usd = None
    return ({
        "mint": mint,
        "price_usd": price,
        "name": base.get("name") or "?",
        "symbol": base.get("symbol") or "?",
        "url": best.get("url"),
        "liquidity_usd": liquidity_usd,
        "chain": chain,
        "pair_address": best.get("pairAddress"),
    }, None)


def _valid_amount(usd):
    """Parse a USD amount; returns (float, error)."""
    try:
        value = float(usd)
    except (TypeError, ValueError):
        return None, "مبلغ باید عدد باشد"
    if not math.isfinite(value) or value <= 0:
        return None, "مبلغ باید بزرگ‌تر از صفر باشد"
    return value, None


def _validate_rule_pct(value, lo, hi, error):
    """Parse one rule percent; returns (float, error)."""
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None, error
    if not math.isfinite(value) or value < lo or value > hi:
        return None, error
    return value, None


SL_PCT_ERROR = "حد ضرر باید بین ‎-۹۰٪ تا ‎-۰٫۱٪ باشد"
TP_PCT_ERROR = "حد سود باید بین ‎+۰٫۱٪ تا ‎+۱۰۰۰٪ باشد"
TRAILING_PCT_ERROR = "تریلینگ باید بین ‎۰٫۱٪ تا ‎۵۰٪ باشد (۰ یعنی خاموش)"


def _validate_rules(sl_pct, tp_pct, trailing_pct):
    """Validate provided (non-None) rule pcts.

    Returns (sl, tp, trailing, error); trailing 0 normalises to None
    (off). Values that were None stay None (= not provided / default).
    """
    sl = tp = trailing = None
    if sl_pct is not None:
        sl, err = _validate_rule_pct(sl_pct, -90.0, -0.1, SL_PCT_ERROR)
        if err:
            return None, None, None, err
    if tp_pct is not None:
        tp, err = _validate_rule_pct(tp_pct, 0.1, 1000.0, TP_PCT_ERROR)
        if err:
            return None, None, None, err
    if trailing_pct is not None:
        try:
            raw = float(trailing_pct)
        except (TypeError, ValueError):
            return None, None, None, TRAILING_PCT_ERROR
        if raw == 0:
            trailing = None
        else:
            trailing, err = _validate_rule_pct(raw, 0.1, 50.0, TRAILING_PCT_ERROR)
            if err:
                return None, None, None, err
    return sl, tp, trailing, None


def set_position_rules(cfg, pf, mint, sl_pct=None, tp_pct=None, trailing_pct=None):
    """Update per-position SL/TP/trailing rules. Returns (pos, error).

    Only provided (non-None) args change; trailing_pct=0 disables the
    trailing stop. stop_loss_price / take_profit_price are recomputed
    from entry_price and the effective pcts. Pure; caller saves.
    """
    pos = None
    for p in (pf or {}).get("positions", []) or []:
        if p.get("mint") == mint:
            pos = p
            break
    if pos is None:
        return None, "این کوین رو نداری (پوزیشن بازی برایش نیست)"
    sl, tp, trailing, err = _validate_rules(sl_pct, tp_pct, trailing_pct)
    if err:
        return None, err
    engine = PaperEngine(cfg or {}, pf)
    entry = pos.get("entry_price") or 0
    if sl_pct is not None:
        pos["sl_pct"] = sl
    elif pos.get("sl_pct") is None:
        pos["sl_pct"] = engine.stop_loss_pct
    if tp_pct is not None:
        pos["tp_pct"] = tp
    elif pos.get("tp_pct") is None:
        pos["tp_pct"] = engine.take_profit_pct
    if trailing_pct is not None:
        newly_enabled = trailing is not None and not pos.get("trailing_pct")
        pos["trailing_pct"] = trailing
        if newly_enabled:
            pos["peak_price"] = max(pos.get("peak_price") or entry, entry)
    pos.setdefault("trailing_pct", None)
    pos.setdefault("peak_price", entry)
    pos.setdefault("entry_liquidity_usd", None)
    pos.setdefault("last_rug_alert_ms", None)
    if entry:
        pos["stop_loss_price"] = entry * (1 + pos["sl_pct"] / 100.0)
        pos["take_profit_price"] = entry * (1 + pos["tp_pct"] / 100.0)
    return pos, None


def manual_buy(cfg, pf, quote, usd, sl_pct=None, tp_pct=None, trailing_pct=None):
    """Open a MANUAL paper position in ``pf`` at the quoted live price.

    Same auto-close rules as the auto engine (SL/TP/max hold) apply to
    manual positions — the bot's cycle closes them the same way.
    Optional per-position sl_pct/tp_pct/trailing_pct override the
    config paper.* defaults (trailing_pct None/0 = off).
    Returns (position, error). Pure function (no I/O); caller saves.
    """
    mint = (quote or {}).get("mint", "")
    price = (quote or {}).get("price_usd")
    if chain_of_address(mint) is None:
        return None, "آدرس معتبر نیست"
    if price is None or price <= 0:
        return None, "قیمت زنده ندارد"
    amount_usd, err = _valid_amount(usd)
    if err:
        return None, err
    if amount_usd < MANUAL_MIN_USD:
        return None, f"حداقل مبلغ هر ترید دستی ${MANUAL_MIN_USD:,.0f} است"
    cap = manual_max_usd(cfg)
    if amount_usd > cap:
        return None, f"حداکثر مبلغ هر ترید دستی ${cap:,.0f} است"
    sl, tp, trailing, err = _validate_rules(sl_pct, tp_pct, trailing_pct)
    if err:
        return None, err
    engine = PaperEngine(cfg, pf)
    eff_sl = engine.stop_loss_pct if sl is None else sl
    eff_tp = engine.take_profit_pct if tp is None else tp
    if any(p["mint"] == mint for p in pf.get("positions", [])):
        return None, "این کوین رو همین الان داری (اول بفروشش)"
    if len(pf.get("positions", [])) >= engine.max_open:
        return None, f"حداکثر {engine.max_open} پوزیشن باز هم‌زمان"
    if engine.balance < amount_usd:
        return None, f"موجودی مجازی کافی نیست (${engine.balance:,.2f} داری)"
    opened = now_ms()
    pos = {
        "mint": mint,
        "name": quote.get("name", "?"),
        "symbol": quote.get("symbol", "?"),
        "entry_price": price,
        "size_usd": round(amount_usd, 2),
        "amount": amount_usd / price,
        "opened_at_ms": opened,
        "opened_at": iso_now(),
        "radar_score": quote.get("radar_score"),
        "stop_loss_price": price * (1 + eff_sl / 100.0),
        "take_profit_price": price * (1 + eff_tp / 100.0),
        "sl_pct": eff_sl,
        "tp_pct": eff_tp,
        "trailing_pct": trailing,
        "peak_price": price,
        "entry_liquidity_usd": quote.get("liquidity_usd"),
        "last_rug_alert_ms": None,
        "max_hold_until_ms": opened + engine.max_hold_ms,
        "manual": True,
        "source": "manual",
        "chain": (quote or {}).get("chain") or chain_of_address(mint),
    }
    pf.setdefault("positions", []).append(pos)
    pf["balance_usd"] = engine.balance - amount_usd
    return pos, None


def manual_sell(cfg, pf, mint_or_symbol, usd_or_all, price):
    """Close a MANUAL (or any) position, fully or partially.

    ``usd_or_all``: "all"/None/empty = sell everything; a number =
    sell that many USD worth at ``price``. Returns (trade, error).
    Pure function (no I/O); caller saves.
    """
    key = (mint_or_symbol or "").strip()
    if not key:
        return None, "اول mint یا نماد کوین رو بده"
    pos = None
    for p in pf.get("positions", []):
        if p.get("mint") == key or (p.get("symbol") or "").lower() == key.lower():
            pos = p
            break
    if pos is None:
        return None, "این کوین رو نداری (پوزیشن بازی برایش نیست)"
    if price is None or price <= 0:
        return None, "قیمت زنده ندارد"
    engine = PaperEngine(cfg, pf)
    current_value = pos["amount"] * price
    if usd_or_all is None or (isinstance(usd_or_all, str) and usd_or_all.strip().lower() in ("all", "همه", "")):
        return engine.close_position(pos, price, "manual"), None
    sell_usd, err = _valid_amount(usd_or_all)
    if err:
        return None, err
    if sell_usd < MANUAL_MIN_USD:
        return None, f"حداقل مبلغ فروش ${MANUAL_MIN_USD:,.0f} است"
    if sell_usd >= current_value:
        return engine.close_position(pos, price, "manual"), None
    # partial sell: shrink the position proportionally
    fraction = sell_usd / current_value
    sold_amount = pos["amount"] * fraction
    exit_value = sold_amount * price
    portion_size = pos["size_usd"] * fraction
    pnl = exit_value - portion_size
    trade = {
        "mint": pos["mint"],
        "name": pos.get("name", "?"),
        "symbol": pos.get("symbol", "?"),
        "entry_price": pos["entry_price"],
        "exit_price": price,
        "size_usd": round(portion_size, 4),
        "pnl_usd": round(pnl, 4),
        "pnl_pct": round((pnl / portion_size * 100.0) if portion_size else 0.0, 2),
        "reason": "manual_partial",
        "radar_score": pos.get("radar_score"),
        "sl_pct": pos.get("sl_pct"),
        "tp_pct": pos.get("tp_pct"),
        "trailing_pct": pos.get("trailing_pct"),
        "peak_price": pos.get("peak_price"),
        "entry_liquidity_usd": pos.get("entry_liquidity_usd"),
        "opened_at": pos.get("opened_at"),
        "closed_at": iso_now(),
        "hold_minutes": round((now_ms() - pos["opened_at_ms"]) / 60000.0, 1),
        "source": pos.get("source"),
        "chain": pos.get("chain") or chain_of_address(pos["mint"]),
        "copy_wallets": pos.get("copy_wallets"),
        "copy_wallet_count": pos.get("copy_wallet_count"),
    }
    pos["amount"] = pos["amount"] - sold_amount
    pos["size_usd"] = round(pos["size_usd"] - portion_size, 4)
    pf.setdefault("trades", []).append(trade)
    pf["balance_usd"] = engine.balance + exit_value
    return trade, None


def topup_portfolio(pf, amount_usd, today=None):
    """Add VIRTUAL money to one user's cash balance.

    Caps (honest game, no infinite money): at most $100 per call, at
    most $100 per UTC day, and the cash balance never exceeds $1,000.
    If the request is bigger than what the caps allow, only the allowed
    remainder is credited and reported. Returns
    (credited_usd, error, info) where info has balance_usd,
    today_used_usd, today_remaining_usd, max_balance_usd.
    Pure function (no I/O); caller saves.
    """
    if today is None:
        today = time.strftime("%Y-%m-%d", time.gmtime())
    rec = pf.setdefault("topup", {"date": None, "amount_usd": 0.0})
    if rec.get("date") != today:
        rec["date"] = today
        rec["amount_usd"] = 0.0
    balance = float(pf.get("balance_usd") or 0.0)
    used = float(rec.get("amount_usd") or 0.0)
    remaining_day = max(0.0, TOPUP_MAX_PER_DAY - used)
    room_balance = max(0.0, TOPUP_MAX_BALANCE - balance)
    info = {"balance_usd": round(balance, 2), "today_used_usd": round(used, 2),
            "today_remaining_usd": round(remaining_day, 2),
            "max_balance_usd": TOPUP_MAX_BALANCE,
            "max_per_use_usd": TOPUP_MAX_PER_USE,
            "max_per_day_usd": TOPUP_MAX_PER_DAY}
    if amount_usd is None:
        amount_usd = TOPUP_MAX_PER_USE
    wanted, err = _valid_amount(amount_usd)
    if err:
        return 0.0, err, info
    if wanted > TOPUP_MAX_PER_USE:
        return 0.0, f"حداکثر شارژ در هر بار ${TOPUP_MAX_PER_USE:,.0f} است", info
    allowed = min(wanted, remaining_day, room_balance)
    if allowed <= 0:
        if remaining_day <= 0:
            return 0.0, "سقف شارژ روزانه‌ات امروز پر شده (۱۰۰ دلار) — فردا دوباره می‌تونی شارژ کنی", info
        return 0.0, "موجودیت به سقف ۱٬۰۰۰ دلار رسیده — دیگه نمی‌تونی شارژ کنی", info
    pf["balance_usd"] = round(balance + allowed, 2)
    rec["amount_usd"] = round(used + allowed, 2)
    # cumulative virtual top-ups (leaderboard fairness: not profit)
    pf["total_topup_usd"] = round(
        float(pf.get("total_topup_usd") or 0.0) + allowed, 2)
    info["balance_usd"] = pf["balance_usd"]
    info["today_used_usd"] = rec["amount_usd"]
    info["today_remaining_usd"] = round(max(0.0, TOPUP_MAX_PER_DAY - rec["amount_usd"]), 2)
    info["credited_usd"] = round(allowed, 2)
    return allowed, None, info


class RateLimiter:
    """Per-key rate limit: at most ``max_calls`` per ``window_seconds``.

    In-memory only (a restart resets it — fine for abuse protection,
    not for accounting). ``allow(key, now=None)`` returns True/False.
    """

    def __init__(self, max_calls, window_seconds):
        self.max_calls = max_calls
        self.window_seconds = window_seconds
        self._hits = {}

    def allow(self, key, now=None):
        now = time.time() if now is None else now
        hits = [t for t in self._hits.get(key, []) if now - t < self.window_seconds]
        if len(hits) >= self.max_calls:
            self._hits[key] = hits
            return False
        hits.append(now)
        self._hits[key] = hits
        return True


def update_user_portfolios(cfg, state, client=None):
    """Auto-close check for OTHER users' manual positions.

    Mori's own portfolio is handled by run_cycle(); this pass covers
    every other user in state["users"]: fresh prices for their open
    mints, then the same SL/TP/max-hold rules. Returns
    {user_id: [closed trades]}. Never raises (a bad price feed just
    skips that portfolio this cycle).
    """
    out = {}
    users = state.get("users") or {}
    if not users:
        return out
    open_mints = []
    for uid, pf in users.items():
        if uid == ADMIN_USER_ID:
            continue
        for p in pf.get("positions", []):
            if p["mint"] not in open_mints:
                open_mints.append(p["mint"])
    prices = {}
    if open_mints:
        import majors as _majors
        prices.update(_majors.prices_for_mints(open_mints))
        open_mints = [m for m in open_mints
                      if chain_of_address(m) != "majors"]
    if open_mints:
        try:
            if client is None:
                client = LiveClient(cfg)
            grouped = {}
            for pair in client.token_pairs_multi(open_mints):
                base = (pair.get("baseToken") or {}).get("address")
                if base:
                    grouped.setdefault(base, []).append(pair)
            for mint, pairs in grouped.items():
                chain = chain_of_address(mint) or "solana"
                best = (best_solana_pair(pairs) if chain == "solana"
                        else best_pair_for_chain(pairs, "bsc"))
                if best and best.get("priceUsd"):
                    prices[mint] = float(best["priceUsd"])
        except Exception:
            prices = {}
    for uid, pf in users.items():
        if uid == ADMIN_USER_ID:
            continue
        if not pf.get("positions"):
            continue
        engine = PaperEngine(cfg, pf)
        closed = engine.update_positions(prices)
        if closed:
            out[uid] = closed
    return out

MS = 1000


def now_ms():
    return int(time.time() * MS)


def iso_now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class PaperEngine:
    """One virtual portfolio.

    ``state`` is the dict holding this portfolio's balance_usd /
    positions / trades — the bot's main state for Mori's own portfolio,
    or a league strategy's sub-dict. ``params`` overrides the
    config paper.* rules (used by league strategies); None means
    "use config.json paper.*".
    """

    def __init__(self, cfg, state, params=None):
        self.cfg = cfg
        self.state = state
        p = params if params is not None else cfg.get("paper", {})
        self.starting_balance = float(p.get("starting_balance_usd", 110.0))
        self.trade_size = float(p.get("trade_size_usd", 10.0))
        self.max_open = int(p.get("max_open_positions",
                                  5 if (cfg or {}).get("mode") == "majors"
                                  else 3))
        self.stop_loss_pct = float(p.get("stop_loss_pct", -8.0))
        self.take_profit_pct = float(p.get("take_profit_pct", 50.0))
        self.max_hold_ms = int(p.get("max_hold_minutes", 60)) * 60 * MS
        if state.get("balance_usd") is None:
            state["balance_usd"] = self.starting_balance
        state.setdefault("positions", [])
        state.setdefault("trades", [])

    # -- balance ----------------------------------------------------------
    @property
    def balance(self):
        return float(self.state.get("balance_usd") or 0.0)

    # -- open -------------------------------------------------------------
    def open_position(self, candidate):
        """Simulate a buy. Returns (position, error)."""
        mint = candidate["mint"]
        price = candidate.get("price_usd")
        if price is None or price <= 0:
            return None, "no live price"
        if any(p["mint"] == mint for p in self.state["positions"]):
            return None, "already holding"
        if len(self.state["positions"]) >= self.max_open:
            return None, f"max open positions reached ({self.max_open})"
        if self.balance < self.trade_size:
            return None, f"insufficient virtual balance (${self.balance:,.2f})"
        amount = self.trade_size / price
        opened = now_ms()
        pos = {
            "mint": mint,
            "name": candidate.get("name", "?"),
            "symbol": candidate.get("symbol", "?"),
            "entry_price": price,
            "size_usd": self.trade_size,
            "amount": amount,
            "opened_at_ms": opened,
            "opened_at": iso_now(),
            "radar_score": candidate.get("radar_score"),
            "stop_loss_price": price * (1 + self.stop_loss_pct / 100.0),
            "take_profit_price": price * (1 + self.take_profit_pct / 100.0),
            "sl_pct": self.stop_loss_pct,
            "tp_pct": self.take_profit_pct,
            "trailing_pct": None,
            "peak_price": price,
            "entry_liquidity_usd": candidate.get("liquidity_usd"),
            "last_rug_alert_ms": None,
            "max_hold_until_ms": opened + self.max_hold_ms,
            "source": candidate.get("source") or "auto",
            "chain": candidate.get("chain") or chain_of_address(mint),
        }
        self.state["positions"].append(pos)
        self.state["balance_usd"] = self.balance - self.trade_size
        return pos, None

    # -- close ------------------------------------------------------------
    def close_position(self, pos, exit_price, reason):
        """Simulate a sell. Returns the closed-trade record."""
        exit_value = pos["amount"] * exit_price
        pnl = exit_value - pos["size_usd"]
        pnl_pct = (pnl / pos["size_usd"] * 100.0) if pos["size_usd"] else 0.0
        closed = now_ms()
        trade = {
            "mint": pos["mint"],
            "name": pos.get("name", "?"),
            "symbol": pos.get("symbol", "?"),
            "entry_price": pos["entry_price"],
            "exit_price": exit_price,
            "size_usd": pos["size_usd"],
            "pnl_usd": round(pnl, 4),
            "pnl_pct": round(pnl_pct, 2),
            "reason": reason,
            "radar_score": pos.get("radar_score"),
            "sl_pct": pos.get("sl_pct", self.stop_loss_pct),
            "tp_pct": pos.get("tp_pct", self.take_profit_pct),
            "trailing_pct": pos.get("trailing_pct"),
            "peak_price": pos.get("peak_price"),
            "entry_liquidity_usd": pos.get("entry_liquidity_usd"),
            "opened_at": pos.get("opened_at"),
            "closed_at": iso_now(),
            "hold_minutes": round((closed - pos["opened_at_ms"]) / 60000.0, 1),
            "source": pos.get("source"),
            "chain": pos.get("chain") or chain_of_address(pos["mint"]),
            "copy_wallets": pos.get("copy_wallets"),
            "copy_wallet_count": pos.get("copy_wallet_count"),
        }
        self.state["positions"] = [p for p in self.state["positions"] if p is not pos]
        self.state["trades"].append(trade)
        self.state["balance_usd"] = self.balance + exit_value
        return trade

    # -- update -----------------------------------------------------------
    def update_positions(self, prices):
        """Check open positions against fresh prices. Returns closed trades.

        Per-position sl_pct/tp_pct/trailing_pct (when present) override
        the engine defaults; old positions without those fields fall
        back to the engine defaults. Check order: max-hold, SL, TP,
        trailing. Peak price ratchets up before the trailing check.
        """
        closed = []
        for pos in list(self.state["positions"]):
            price = prices.get(pos["mint"])
            if price is None or price <= 0:
                continue  # no fresh price: keep holding, never guess
            peak = pos.get("peak_price")
            pos["peak_price"] = price if peak is None else max(peak, price)
            change = (price - pos["entry_price"]) / pos["entry_price"] * 100.0
            sl_pct = pos.get("sl_pct")
            sl_pct = self.stop_loss_pct if sl_pct is None else sl_pct
            tp_pct = pos.get("tp_pct")
            tp_pct = self.take_profit_pct if tp_pct is None else tp_pct
            trailing_pct = pos.get("trailing_pct")
            if now_ms() >= pos["max_hold_until_ms"]:
                closed.append(self.close_position(pos, price, "max_hold"))
            elif change <= sl_pct:
                closed.append(self.close_position(pos, price, "stop_loss"))
            elif change >= tp_pct:
                closed.append(self.close_position(pos, price, "take_profit"))
            elif trailing_pct and price <= pos["peak_price"] * (1 - trailing_pct / 100.0):
                closed.append(self.close_position(pos, price, "trailing_stop"))
        return closed

    # -- stats ------------------------------------------------------------
    def stats(self, prices=None):
        prices = prices or {}
        trades = self.state.get("trades", [])
        positions = self.state.get("positions", [])
        wins = [t for t in trades if t.get("pnl_usd", 0) > 0]
        losses = [t for t in trades if t.get("pnl_usd", 0) <= 0]
        open_value = 0.0
        for pos in positions:
            cur = prices.get(pos["mint"], pos["entry_price"])
            open_value += pos["amount"] * cur
        equity = self.balance + open_value
        total_return = ((equity - self.starting_balance) / self.starting_balance * 100.0) if self.starting_balance else 0.0
        pnls = [t.get("pnl_usd", 0) for t in trades]
        return {
            "starting_balance_usd": self.starting_balance,
            "cash_usd": round(self.balance, 2),
            "open_value_usd": round(open_value, 2),
            "equity_usd": round(equity, 2),
            "total_return_pct": round(total_return, 2),
            "trades": len(trades),
            "wins": len(wins),
            "losses": len(losses),
            "win_rate_pct": round(len(wins) / len(trades) * 100.0, 1) if trades else 0.0,
            "open_positions": len(positions),
            "best_trade_usd": round(max(pnls), 4) if pnls else 0.0,
            "worst_trade_usd": round(min(pnls), 4) if pnls else 0.0,
            "total_pnl_usd": round(sum(pnls), 4),
        }


# ---------------------------------------------------------------- league ----

# Built-in strategy profiles. Each one paper-trades the SAME scanner
# signals as Mori's own portfolio, but with different rules — so the
# leaderboard compares RISK STYLES, not different coins. Deterministic:
# no randomness anywhere; every strategy sees the same candidates and
# the same prices. Mori's own portfolio is NOT a strategy: it trades
# by the config paper.* rules and is listed first on the board.
STRATEGY_PROFILES = {
    "conservative": {
        "name_fa": "🛡️ محافظه‌کار",
        "trade_size_usd": 5.0, "stop_loss_pct": -5.0, "take_profit_pct": 25.0,
        "max_hold_minutes": 30, "max_open_positions": 2, "starting_balance_usd": 110.0,
    },
    "balanced": {
        "name_fa": "⚖️ متعادل",
        "trade_size_usd": 10.0, "stop_loss_pct": -8.0, "take_profit_pct": 50.0,
        "max_hold_minutes": 60, "max_open_positions": 3, "starting_balance_usd": 110.0,
    },
    "aggressive": {
        "name_fa": "🔥 پرریسک",
        "trade_size_usd": 20.0, "stop_loss_pct": -15.0, "take_profit_pct": 100.0,
        "max_hold_minutes": 120, "max_open_positions": 4, "starting_balance_usd": 110.0,
    },
}


class League:
    """Paper-trading league: Mori + built-in strategy profiles.

    State lives under state["league"]["portfolios"][name], each a
    {"balance_usd", "positions", "trades"} dict owned by one
    PaperEngine. /league reset wipes the STRATEGIES only — Mori's own
    portfolio is untouched (it resets with paper.py --reset).
    """

    def __init__(self, cfg):
        self.cfg = cfg
        league_cfg = cfg.get("league", {})
        self.enabled = bool(league_cfg.get("enabled", True))
        self.profiles = {}
        for name, defaults in STRATEGY_PROFILES.items():
            override = (league_cfg.get("strategies") or {}).get(name) or {}
            merged = dict(defaults)
            merged.update(override)
            self.profiles[name] = merged

    def ensure(self, state):
        """Create missing strategy portfolios. Returns the league dict."""
        league = state.setdefault("league", {})
        portfolios = league.setdefault("portfolios", {})
        for name, profile in self.profiles.items():
            sub = portfolios.setdefault(name, {})
            if sub.get("balance_usd") is None:
                sub["balance_usd"] = float(profile["starting_balance_usd"])
            sub.setdefault("positions", [])
            sub.setdefault("trades", [])
        return league

    def open_all(self, state, passed_candidates):
        """Open positions for every strategy on the same signals."""
        if not self.enabled:
            return {}
        league = self.ensure(state)
        opened = {}
        for name, profile in self.profiles.items():
            engine = PaperEngine(self.cfg, league["portfolios"][name], params=profile)
            opened[name] = []
            for cand in passed_candidates:
                pos, _err = engine.open_position(cand)
                if pos:
                    opened[name].append(pos)
        return opened

    def update_all(self, state, prices):
        """Check every strategy's open positions. Returns {name: stats}."""
        if not self.enabled:
            return {}
        league = self.ensure(state)
        out = {}
        for name, profile in self.profiles.items():
            engine = PaperEngine(self.cfg, league["portfolios"][name], params=profile)
            engine.update_positions(prices)
            out[name] = engine.stats(prices)
        return out

    def run_cycle(self, state, passed_candidates, prices):
        """Trade the same signals for every strategy. Returns {name: stats}."""
        self.open_all(state, passed_candidates)
        return self.update_all(state, prices)

    def leaderboard(self, state, prices=None):
        """All portfolios incl. Mori's own, sorted by return desc."""
        prices = prices or {}
        entries = []
        main = PaperEngine(self.cfg, get_user_portfolio(state, ADMIN_USER_ID, self.cfg))
        s = main.stats(prices)
        s["key"] = "mori"
        s["name_fa"] = "👤 موری (تو)"
        entries.append(s)
        if self.enabled:
            league = self.ensure(state)
            for name, profile in self.profiles.items():
                engine = PaperEngine(self.cfg, league["portfolios"][name], params=profile)
                s = engine.stats(prices)
                s["key"] = name
                s["name_fa"] = profile.get("name_fa", name)
                entries.append(s)
        entries.sort(key=lambda e: e["total_return_pct"], reverse=True)
        for i, entry in enumerate(entries, 1):
            entry["rank"] = i
        return entries

    def reset(self, state):
        """Wipe strategy portfolios only (Mori's own portfolio untouched)."""
        league = state.setdefault("league", {})
        league["portfolios"] = {}
        self.ensure(state)
        return league


def format_leaderboard(entries, lang="fa"):
    """Localized leaderboard text for /league and the CLI."""
    medals = {1: "🥇", 2: "🥈", 3: "🥉"}
    lines = [t(lang, "league_title"), t(lang, "league_subtitle"), ""]
    for e in entries:
        medal = medals.get(e["rank"], f"{e['rank']}.")
        name = strategy_label(e.get("key"), lang, fallback=e.get("name_fa"))
        lines.append(t(
            lang, "league_line", medal=medal, name=name,
            equity=e["equity_usd"], ret=e["total_return_pct"],
            trades=e["trades"], rate=e["win_rate_pct"],
            open=e["open_positions"]))
    lines.append("")
    lines.append(t(lang, "league_reset_hint"))
    return "\n".join(lines)


# -------------------------------------------------------------- one cycle ----

def run_cycle(cfg, state, client=None, save=True):
    """One scan + paper-trade cycle. Returns a report dict.

    save: persist the (mutated) state to disk. The live bot and the CLI
    always save; tests MUST pass save=False, otherwise a test's synthetic
    state would overwrite the real data/state.json (this wiped the live
    paper history once, on 11 Dec 2026 — never again).
    """
    if client is None:
        client = LiveClient(cfg)
    # Mori's own portfolio (auto engine) — the top level IS his portfolio
    # before migration, users["<admin-id>"] after it.
    mori_pf = get_user_portfolio(state, ADMIN_USER_ID, cfg)
    engine = PaperEngine(cfg, mori_pf)
    import majors as _majors
    if _majors.mode_of(cfg) == "majors":
        # Majors instance: no meme scan/auto-buy. Refresh prices for
        # open positions (MAJOR:* via Binance; legacy meme mints via
        # DexScreener so pre-split history/positions still close by
        # their rules), apply SL/TP/max-hold, done.
        open_mints = [p["mint"] for p in mori_pf.get("positions", [])]
        prices = _majors.prices_for_mints(open_mints)
        legacy = [m for m in open_mints if chain_of_address(m) != "majors"]
        if legacy:
            try:
                grouped = {}
                for pair in client.token_pairs_multi(legacy):
                    base = (pair.get("baseToken") or {}).get("address")
                    if base:
                        grouped.setdefault(base, []).append(pair)
                for mint, pairs in grouped.items():
                    chain = chain_of_address(mint) or "solana"
                    best = (best_solana_pair(pairs) if chain == "solana"
                            else best_pair_for_chain(pairs, "bsc"))
                    if best and best.get("priceUsd"):
                        prices[mint] = float(best["priceUsd"])
            except Exception:
                pass
        report = {"candidates": [], "opened": [],
                  "closed": engine.update_positions(prices),
                  "errors": [], "prices": prices,
                  "stats": engine.stats(prices)}
        if save:
            save_state(state)
        return report
    candidates = scan_once(cfg, state, client)
    report = {"candidates": candidates, "opened": [], "closed": [], "errors": []}

    passed = [c for c in candidates if c.get("passed")]
    for cand in passed:
        pos, err = engine.open_position(cand)
        if pos:
            report["opened"].append(pos)
            state["total_alerts"] = state.get("total_alerts", 0) + 1
        elif err:
            report["errors"].append(f"{cand.get('symbol')} ({cand['mint'][:8]}…): {err}")

    # league opens FIRST (same signals), so the price refresh below
    # also covers mints only a strategy holds.
    league = League(cfg)
    league.open_all(state, passed)

    # refresh open positions with one batched price call
    # (same best-pair selection as the scan, per mint — not last-pair-wins)
    # Include league strategy holdings: a strategy may hold a mint Mori
    # does not (different max_open), so its price must be fetched too.
    open_mints = [p["mint"] for p in mori_pf.get("positions", [])]
    for sub in (state.get("league", {}).get("portfolios") or {}).values():
        for p in sub.get("positions", []):
            if p["mint"] not in open_mints:
                open_mints.append(p["mint"])
    prices = {}
    if open_mints:
        try:
            from scanner import best_solana_pair
            grouped = {}
            for pair in client.token_pairs_multi(open_mints):
                base = (pair.get("baseToken") or {}).get("address")
                if base:
                    grouped.setdefault(base, []).append(pair)
            for mint, pairs in grouped.items():
                chain = chain_of_address(mint) or "solana"
                best = (best_solana_pair(pairs) if chain == "solana"
                        else best_pair_for_chain(pairs, "bsc"))
                if best and best.get("priceUsd"):
                    prices[mint] = float(best["priceUsd"])
        except Exception as exc:
            report["errors"].append(f"price refresh failed: {exc}")
    report["closed"] = engine.update_positions(prices)
    report["prices"] = prices
    report["stats"] = engine.stats(prices)
    # league: same signals, same prices, different risk styles
    report["league"] = league.update_all(state, prices)
    report["leaderboard"] = league.leaderboard(state, prices)
    if save:
        save_state(state)
    return report


# ------------------------------------------------------------------- CLI ----

def _fmt_price(p):
    if p is None:
        return "?"
    return f"${p:.8f}" if p < 0.01 else f"${p:,.4f}"


def cmd_dry_run(cfg, state):
    print("🔍 Memeify — one live scan cycle (paper trading, no real money)\n")
    report = run_cycle(cfg, state)
    cands = report["candidates"]
    if cands and "error" in cands[0] and len(cands) == 1 and not cands[0].get("mint"):
        print(f"❌ {cands[0]['error']}")
        return 1
    if not cands:
        print("No new Solana tokens in this cycle.")
    for c in cands:
        if c.get("error"):
            print(f"• {c['mint'][:12]}… — {c['error']}")
            continue
        mark = "✅ PASS" if c["passed"] else "❌ FAIL"
        print(f"• {c.get('name')} (${c.get('symbol')}) — {mark} — {_fmt_price(c.get('price_usd'))} "
              f"liq ${c.get('liquidity_usd') or 0:,.0f} m5vol ${c.get('volume_5m_usd') or 0:,.0f}")
        for v in c["verdicts"]:
            if not v["enabled"]:
                continue
            print(f"    {'✅' if v['passed'] else '❌'} {v['name']}: {v['detail']}")
    for pos in report["opened"]:
        print(f"\n💰 PAPER BUY {pos['symbol']} {pos['size_usd']:.0f}$ @ {_fmt_price(pos['entry_price'])} "
              f"(SL {_fmt_price(pos['stop_loss_price'])} / TP {_fmt_price(pos['take_profit_price'])})")
    for t in report["closed"]:
        print(f"📤 PAPER SELL {t['symbol']} ({t['reason']}) P&L ${t['pnl_usd']:+,.2f} ({t['pnl_pct']:+.1f}%)")
    s = report["stats"]
    print(f"\n📊 equity ${s['equity_usd']:,.2f} (cash ${s['cash_usd']:,.2f}) | return {s['total_return_pct']:+.2f}% | "
          f"trades {s['trades']} win {s['win_rate_pct']}% | open {s['open_positions']}")
    if report.get("leaderboard"):
        print()
        print(format_leaderboard(report["leaderboard"]))
    for e in report["errors"]:
        print(f"⚠️ {e}")
    return 0


def cmd_stats(cfg, state):
    engine = PaperEngine(cfg, state)
    s = engine.stats()
    print("📊 Memeify — virtual portfolio (paper trading only)")
    print(f"equity ${s['equity_usd']:,.2f} | cash ${s['cash_usd']:,.2f} | open ${s['open_value_usd']:,.2f}")
    print(f"return {s['total_return_pct']:+.2f}% | trades {s['trades']} (W {s['wins']} / L {s['losses']}) win {s['win_rate_pct']}%")
    print(f"best ${s['best_trade_usd']:+,.2f} | worst ${s['worst_trade_usd']:+,.2f} | total P&L ${s['total_pnl_usd']:+,.2f}")
    for pos in state.get("positions", []):
        print(f"• OPEN {pos['symbol']} {pos['size_usd']:.0f}$ @ {_fmt_price(pos['entry_price'])} "
              f"SL {_fmt_price(pos['stop_loss_price'])} TP {_fmt_price(pos['take_profit_price'])}")
    return 0


def cmd_league(cfg, state):
    league = League(cfg)
    entries = league.leaderboard(state)
    print(format_leaderboard(entries))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Memeify paper-trading engine (virtual money only)")
    ap.add_argument("--dry-run", action="store_true", help="one live scan cycle, print alerts + trades")
    ap.add_argument("--stats", action="store_true", help="print virtual portfolio stats")
    ap.add_argument("--reset", action="store_true", help="wipe paper state (positions/trades/balance)")
    ap.add_argument("--league", action="store_true", help="print the paper-trading league leaderboard")
    ap.add_argument("--league-reset", action="store_true",
                    help="reset league strategy portfolios (Mori's own portfolio untouched)")
    ap.add_argument("--migrate-users", action="store_true",
                    help="move the original global portfolio into Mori's user portfolio and save")
    args = ap.parse_args(argv)
    cfg = load_config()
    state = load_state()
    if args.migrate_users:
        if migrate_main_to_users(state):
            save_state(state)
            print("Migrated: the global portfolio is now Mori's user portfolio "
                  "(users/<admin-id>).")
        else:
            print("Nothing to migrate (already migrated or empty).")
        return 0
    if args.reset:
        # Wipe the paper portfolio only. Keep the dedup cursors (pump
        # listener + smart-money seen signatures) so a reset does not
        # re-alert old coins.
        keep = {k: state.get(k) for k in ("pump", "smart_money") if state.get(k) is not None}
        state = {"seen_mints": {}, "positions": [], "trades": [],
                 "balance_usd": float(cfg["paper"]["starting_balance_usd"]), "alerts_on": True, "total_alerts": 0}
        state.update(keep)
        save_state(state)
        print("Paper state reset. Virtual balance back to "
              f"${cfg['paper']['starting_balance_usd']:,.2f}.")
        return 0
    if args.league_reset:
        League(cfg).reset(state)
        save_state(state)
        print("League reset: strategy portfolios back to "
              f"${cfg['paper']['starting_balance_usd']:,.2f} each. Mori's own portfolio untouched.")
        return 0
    if args.league:
        return cmd_league(cfg, state)
    if args.dry_run:
        return cmd_dry_run(cfg, state)
    if args.stats:
        return cmd_stats(cfg, state)
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
