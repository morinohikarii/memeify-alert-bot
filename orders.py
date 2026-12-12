"""Memeify — limit orders, price alerts, rug guard (VIRTUAL money only).

Per-user portfolio fields, created lazily (backward compatible with
existing state that lacks them):

  pf["limit_orders"]  [{id, mint, symbol, side, usd, trigger_price,
                        created_at_ms, expires_at_ms, status:"open"}]
  pf["price_alerts"]  [{id, mint, symbol, target_price, direction,
                        created_at_ms}]
  pf["settings"]      {rug_auto_exit: bool, daily_report: bool}

Limit orders do NOT reserve balance: funds / holdings are checked at
fill time via paper.manual_buy / manual_sell, so a fill can fail
(event "limit_failed") if the balance was spent meanwhile.

All functions are pure (no I/O); the caller saves state and delivers
the events returned by check_orders_and_alerts(). Error strings are
short Persian, like paper.py's.
"""

import math
import uuid

import paper as papermod
from paper import BASE58_RE, MANUAL_MIN_USD, manual_max_usd
import re as _re
MAJOR_MINT_RE = _re.compile(r"^MAJOR:[A-Z]{2,10}$")


def _valid_mint(mint):
    return bool(mint) and bool(BASE58_RE.match(str(mint))
                               or MAJOR_MINT_RE.match(str(mint)))

SETTING_KEYS = ("rug_auto_exit", "daily_report")
DEFAULT_SETTINGS = {"rug_auto_exit": False, "daily_report": False}

# Stable Persian error strings (callers may localise known ones).
ERR_MINT = "آدرس mint معتبر نیست"
ERR_SIDE = "سمت سفارش باید buy یا sell باشد"
ERR_USD_NUMBER = "مبلغ باید عدد باشد"
ERR_USD_POSITIVE = "مبلغ باید بزرگ‌تر از صفر باشد"
ERR_BUY_MIN = f"حداقل مبلغ هر ترید دستی ${MANUAL_MIN_USD:,.0f} است"
ERR_BUY_MAX = "حداکثر مبلغ هر ترید دستی $1,000 است"  # legacy; live cap via manual_max_usd(cfg)
ERR_SELL_MIN = f"حداقل مبلغ فروش ${MANUAL_MIN_USD:,.0f} است"
ERR_TRIGGER = "قیمت تریگر باید بزرگ‌تر از صفر باشد"
ERR_TARGET = "قیمت هدف باید بزرگ‌تر از صفر باشد"
ERR_DIRECTION = "جهت هشدار باید above یا below باشد"
ERR_TTL = "مدت اعتبار سفارش باید بزرگ‌تر از صفر باشد"
ERR_SETTING_KEY = "این تنظیم وجود ندارد"
ERR_SETTING_BOOL = "مقدار تنظیم باید true یا false باشد"


def _cfg_section(cfg, name):
    section = (cfg or {}).get(name)
    return section if isinstance(section, dict) else {}


def _cfg_num(cfg, section, key, default):
    try:
        value = float(_cfg_section(cfg, section).get(key, default))
    except (TypeError, ValueError):
        return float(default)
    return value if math.isfinite(value) else float(default)


def _new_id(pf):
    taken = {o.get("id") for o in pf.get("limit_orders", []) or []}
    taken |= {a.get("id") for a in pf.get("price_alerts", []) or []}
    while True:
        oid = uuid.uuid4().hex[:8]
        if oid not in taken:
            return oid


def _positive_float(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(value) or value <= 0:
        return None
    return value


# ------------------------------------------------------------ settings ----

def get_settings(pf):
    """User settings with defaults filled (created lazily on ``pf``)."""
    settings = pf.setdefault("settings", {})
    if not isinstance(settings, dict):
        settings = {}
        pf["settings"] = settings
    for key, default in DEFAULT_SETTINGS.items():
        if not isinstance(settings.get(key), bool):
            settings[key] = default
    return settings


def set_setting(pf, key, value):
    """Set one boolean setting. Returns (settings, error)."""
    if key not in SETTING_KEYS:
        return None, ERR_SETTING_KEY
    if not isinstance(value, bool):
        return None, ERR_SETTING_BOOL
    settings = get_settings(pf)
    settings[key] = value
    return settings, None


# --------------------------------------------------------- limit orders ----

def list_limit_orders(pf):
    """Open limit orders for this portfolio (list copy)."""
    return [o for o in (pf.get("limit_orders") or [])
            if isinstance(o, dict) and o.get("status", "open") == "open"]


def add_limit_order(cfg, pf, mint, symbol, side, usd, trigger_price,
                    ttl_hours=None):
    """Add a limit order. Returns (order, error). No balance reserved."""
    if not _valid_mint(mint):
        return None, ERR_MINT
    side = str(side or "").strip().lower()
    if side not in ("buy", "sell"):
        return None, ERR_SIDE
    trigger = _positive_float(trigger_price)
    if trigger is None:
        return None, ERR_TRIGGER
    if side == "sell" and (usd is None or
                           (isinstance(usd, str) and usd.strip().lower() in ("all", "همه", ""))):
        amount = "all"
    else:
        try:
            amount = float(usd)
        except (TypeError, ValueError):
            return None, ERR_USD_NUMBER
        if not math.isfinite(amount) or amount <= 0:
            return None, ERR_USD_POSITIVE
        if side == "buy":
            if amount < MANUAL_MIN_USD:
                return None, ERR_BUY_MIN
            cap = manual_max_usd(cfg)
            if amount > cap:
                return None, f"حداکثر مبلغ هر ترید دستی ${cap:,.0f} است"
        elif amount < MANUAL_MIN_USD:
            return None, ERR_SELL_MIN
        amount = round(amount, 2)
    max_open = int(_cfg_num(cfg, "limit_orders", "max_open", 10))
    if len(list_limit_orders(pf)) >= max_open:
        return None, f"حداکثر {max_open} سفارش محدود باز هم‌زمان می‌تونی داشته باشی"
    if ttl_hours is None:
        ttl = _cfg_num(cfg, "limit_orders", "ttl_hours", 24)
    else:
        ttl = _positive_float(ttl_hours)
        if ttl is None:
            return None, ERR_TTL
    created = papermod.now_ms()
    order = {
        "id": _new_id(pf),
        "mint": mint,
        "symbol": symbol or "?",
        "side": side,
        "usd": amount,
        "trigger_price": trigger,
        "created_at_ms": created,
        "expires_at_ms": created + int(ttl * 3600 * 1000),
        "status": "open",
    }
    pf.setdefault("limit_orders", []).append(order)
    return order, None


def cancel_limit_order(pf, order_id):
    """Remove a limit order by id. Returns True if one was removed."""
    orders = pf.get("limit_orders") or []
    kept = [o for o in orders if not (isinstance(o, dict) and o.get("id") == order_id)]
    if len(kept) == len(orders):
        return False
    pf["limit_orders"] = kept
    return True


# --------------------------------------------------------- price alerts ----

def list_price_alerts(pf):
    """Price alerts for this portfolio (list copy)."""
    return [a for a in (pf.get("price_alerts") or []) if isinstance(a, dict)]


def add_price_alert(cfg, pf, mint, symbol, target_price, direction):
    """Add a one-shot price alert. Returns (alert, error)."""
    if not _valid_mint(mint):
        return None, ERR_MINT
    direction = str(direction or "").strip().lower()
    if direction not in ("above", "below"):
        return None, ERR_DIRECTION
    target = _positive_float(target_price)
    if target is None:
        return None, ERR_TARGET
    max_alerts = int(_cfg_num(cfg, "price_alerts", "max", 20))
    if len(list_price_alerts(pf)) >= max_alerts:
        return None, f"حداکثر {max_alerts} هشدار قیمت هم‌زمان می‌تونی داشته باشی"
    alert = {
        "id": _new_id(pf),
        "mint": mint,
        "symbol": symbol or "?",
        "target_price": target,
        "direction": direction,
        "created_at_ms": papermod.now_ms(),
    }
    pf.setdefault("price_alerts", []).append(alert)
    return alert, None


def delete_price_alert(pf, alert_id):
    """Remove a price alert by id. Returns True if one was removed."""
    alerts = pf.get("price_alerts") or []
    kept = [a for a in alerts if not (isinstance(a, dict) and a.get("id") == alert_id)]
    if len(kept) == len(alerts):
        return False
    pf["price_alerts"] = kept
    return True


# ------------------------------------------------------------- checking ----

def relevant_mints(state):
    """Mints needing fresh prices: open limit orders + price alerts +
    open positions of ALL users (ordered, de-duplicated)."""
    mints = []

    def add(mint):
        if mint and mint not in mints:
            mints.append(mint)

    try:
        users = (state or {}).get("users") or {}
        for pf in users.values():
            if not isinstance(pf, dict):
                continue
            for order in list_limit_orders(pf):
                add(order.get("mint"))
            for alert in list_price_alerts(pf):
                add(alert.get("mint"))
            for pos in pf.get("positions") or []:
                if isinstance(pos, dict):
                    add(pos.get("mint"))
    except Exception:
        pass
    return mints


def _price_of(prices, mint):
    try:
        price = float((prices or {}).get(mint))
    except (TypeError, ValueError):
        return None
    return price if math.isfinite(price) and price > 0 else None


def _liquidity_of(liquidities, mint):
    try:
        value = float((liquidities or {}).get(mint))
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) and value >= 0 else None


def check_orders_and_alerts(cfg, state, prices, liquidities=None, now_ms=None):
    """One pass over ALL user portfolios. Returns a list of events.

    Event kinds: limit_expired, limit_filled, limit_failed,
    price_alert, rug_alert, rug_exit. Every event has user_id (str),
    kind, mint, symbol, plus kind-specific order/alert/position/
    trade/error/price/liquidity_usd/entry_liquidity_usd.
    Never raises on bad data.
    """
    events = []
    now = papermod.now_ms() if now_ms is None else now_ms
    rug_cfg = _cfg_section(cfg, "rug_guard")
    rug_enabled = rug_cfg.get("enabled", True) is not False
    drop_pct = _cfg_num(cfg, "rug_guard", "drop_pct", 50)
    floor_usd = _cfg_num(cfg, "rug_guard", "floor_usd", 1000)
    cooldown_ms = int(_cfg_num(cfg, "rug_guard", "cooldown_minutes", 30) * 60 * 1000)
    try:
        users = (state or {}).get("users") or {}
        items = list(users.items()) if isinstance(users, dict) else []
    except Exception:
        return events
    for uid, pf in items:
        if not isinstance(pf, dict):
            continue
        user_id = str(uid)
        try:
            _check_user(cfg, pf, user_id, prices, liquidities, now,
                        rug_enabled, drop_pct, floor_usd, cooldown_ms, events)
        except Exception:
            continue  # one bad portfolio never blocks the others
    return events


def _check_user(cfg, pf, user_id, prices, liquidities, now,
                rug_enabled, drop_pct, floor_usd, cooldown_ms, events):
    # --- limit orders: expiry first, then fills ---
    for order in list(list_limit_orders(pf)):
        try:
            mint = order.get("mint")
            symbol = order.get("symbol") or "?"
            price = _price_of(prices, mint)
            base = {"user_id": user_id, "mint": mint, "symbol": symbol,
                    "order": order, "price": price}
            expires = order.get("expires_at_ms")
            if expires is not None and now >= expires:
                cancel_limit_order(pf, order.get("id"))
                events.append({**base, "kind": "limit_expired"})
                continue
            if price is None:
                continue  # no fresh price: keep waiting, never guess
            trigger = _positive_float(order.get("trigger_price"))
            if trigger is None:
                continue
            side = order.get("side")
            if side == "buy" and price <= trigger:
                quote = {"mint": mint, "price_usd": price, "name": symbol,
                         "symbol": symbol, "url": None,
                         "liquidity_usd": _liquidity_of(liquidities, mint)}
                pos, err = papermod.manual_buy(cfg, pf, quote, order.get("usd"))
                cancel_limit_order(pf, order.get("id"))
                if err:
                    events.append({**base, "kind": "limit_failed", "error": err,
                                   "position": None, "trade": None})
                else:
                    events.append({**base, "kind": "limit_filled",
                                   "position": pos, "trade": None})
            elif side == "sell" and price >= trigger:
                trade, err = papermod.manual_sell(cfg, pf, mint, order.get("usd"), price)
                cancel_limit_order(pf, order.get("id"))
                if err:
                    events.append({**base, "kind": "limit_failed", "error": err,
                                   "position": None, "trade": None})
                else:
                    events.append({**base, "kind": "limit_filled",
                                   "position": None, "trade": trade})
        except Exception:
            continue

    # --- price alerts: one-shot ---
    for alert in list(list_price_alerts(pf)):
        try:
            mint = alert.get("mint")
            price = _price_of(prices, mint)
            if price is None:
                continue
            target = _positive_float(alert.get("target_price"))
            if target is None:
                continue
            direction = alert.get("direction")
            hit = (direction == "above" and price >= target) or \
                  (direction == "below" and price <= target)
            if hit:
                delete_price_alert(pf, alert.get("id"))
                events.append({"user_id": user_id, "kind": "price_alert",
                               "mint": mint, "symbol": alert.get("symbol") or "?",
                               "alert": alert, "price": price})
        except Exception:
            continue

    # --- rug guard on open positions ---
    if not rug_enabled:
        return
    settings = get_settings(pf)
    for pos in list(pf.get("positions") or []):
        try:
            if not isinstance(pos, dict):
                continue
            mint = pos.get("mint")
            entry_liq = _liquidity_of({"x": pos.get("entry_liquidity_usd")}, "x")
            liquidity = _liquidity_of(liquidities, mint)
            if not entry_liq or liquidity is None:
                continue
            if not (liquidity <= entry_liq * (1 - drop_pct / 100.0)
                    or liquidity < floor_usd):
                continue
            price = _price_of(prices, mint)
            base = {"user_id": user_id, "mint": mint,
                    "symbol": pos.get("symbol") or "?", "position": pos,
                    "price": price, "liquidity_usd": liquidity,
                    "entry_liquidity_usd": entry_liq}
            if settings.get("rug_auto_exit") and price is not None:
                trade = papermod.PaperEngine(cfg, pf).close_position(pos, price, "rug_guard")
                events.append({**base, "kind": "rug_exit", "trade": trade})
            else:
                last = pos.get("last_rug_alert_ms")
                if last is not None and now - last < cooldown_ms:
                    continue
                pos["last_rug_alert_ms"] = now
                events.append({**base, "kind": "rug_alert", "trade": None})
        except Exception:
            continue
