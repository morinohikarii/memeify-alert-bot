"""Memeify — virtual copy-trading of smart-money clusters (paper only).

Pure decision/state logic: no network, no Telegram, no I/O. When the
smart-money watcher sees >= N watched wallets buy the same token
(smart_money.find_clusters), the coordinator hands that cluster signal
to ``evaluate_signal`` here, gets back a list of intended paper orders
for opted-in users, opens each one through the existing paper engine
(manual_buy), tags it ``source="copy"`` via ``apply_copy_tag``, and
records it with ``record_copy_open``. When a copy position later
closes, ``record_copy_close`` feeds the realised P&L into the daily
loss cap. Virtual money only — nothing here can place a real trade.

Signal format (adapted to smart_money.py, tolerant of variants)
----------------------------------------------------------------
Primary: a cluster dict from ``find_clusters``::

    {"mint", "symbol", "name", "wallets": [addr, ...], "count": int,
     "buys": [enriched buy dicts]}   # buys carry radar_score/price_usd
                                     # after enrich_buy()

Also accepted: a single enriched buy dict ({"mint", "wallet", ...},
count = 1) or a bare list of buy dicts for one mint. Explicit
``radar_score`` / ``price`` arguments to ``evaluate_signal`` win over
values found inside the signal.

State (additive, no migration of old state files)
-------------------------------------------------
``state["copytrade"][str(user_id)]`` = {
    "settings": {enabled, max_usd_per_copy, max_open_copies,
                 daily_loss_cap_usd, radar_floor, min_wallets,
                 cooldown_hours},
    "open":      {mint: {usd, price, symbol, wallets, opened_at}},
    "last_copy": {mint: epoch_seconds_of_last_copy_buy},
    "daily":     {"date": "YYYY-MM-DD" (UTC), "realized_pnl_usd": x,
                  "loss_usd": y, "closed": n},
    "history":   [closed copy records, newest last, capped],
}

Everything is OFF by default (``enabled`` False): a user only ever
receives copy orders after explicitly opting in. ``evaluate_signal``
does not reserve anything — the coordinator must open + record each
order immediately, which is also what arms the dedupe cooldown; a
failed open therefore stays retryable on the next signal.
"""

import math
import time

import risk

HISTORY_CAP = 100
SOURCE = "copy"

# (key, default, min, max) for numeric settings; "enabled" is boolean.
_NUMERIC = {
    "max_usd_per_copy": (10.0, 1.0, 1000.0),
    "max_open_copies": (3, 1, 10),
    "daily_loss_cap_usd": (30.0, 0.0, 10000.0),
    "radar_floor": (75.0, 0.0, 100.0),
    "min_wallets": (3, 1, 20),
    "cooldown_hours": (24.0, 0.0, 168.0),
}
_INT_KEYS = ("max_open_copies", "min_wallets")


def default_settings():
    """Fresh copy-trading settings for one user (disabled)."""
    settings = {key: spec[0] for key, spec in _NUMERIC.items()}
    settings["enabled"] = False
    return settings


def _clean_settings(raw):
    if not isinstance(raw, dict):
        raw = {}
    clean = {}
    for key, (default, lo, hi) in _NUMERIC.items():
        try:
            value = float(raw.get(key, default))
        except (TypeError, ValueError):
            value = default
        if not math.isfinite(value):
            value = default
        value = min(hi, max(lo, value))
        clean[key] = int(value) if key in _INT_KEYS else value
    clean["enabled"] = raw.get("enabled") is True
    raw.clear()
    raw.update(clean)
    return raw


def _entry(state, user_id, create=True):
    bucket = state.setdefault("copytrade", {}) if create else \
        (state or {}).get("copytrade") or {}
    if not isinstance(bucket, dict):
        if not create:
            return None
        bucket = {}
        state["copytrade"] = bucket
    uid = str(user_id)
    if not create:
        entry = bucket.get(uid)
        return entry if isinstance(entry, dict) else None
    entry = bucket.setdefault(uid, {})
    if not isinstance(entry, dict):
        entry = {}
        bucket[uid] = entry
    entry["settings"] = _clean_settings(entry.setdefault("settings", {}))
    for key, fresh in (("open", {}), ("last_copy", {}), ("history", [])):
        if not isinstance(entry.get(key), type(fresh)):
            entry[key] = fresh
    if not isinstance(entry.get("daily"), dict):
        entry["daily"] = {"date": None, "realized_pnl_usd": 0.0,
                          "loss_usd": 0.0, "closed": 0}
    return entry


def get_settings(state, user_id):
    """Live settings dict for ``user_id`` (created disabled on demand)."""
    return _entry(state, user_id)["settings"]


def peek_settings(state, user_id):
    """Settings copy WITHOUT registering the user (defaults if absent)."""
    entry = _entry(state, user_id, create=False)
    raw = (entry or {}).get("settings")
    return _clean_settings(dict(raw) if isinstance(raw, dict) else {})


def update_settings(state, user_id, **changes):
    """Validate and apply setting changes. Returns (settings, error).

    Rejected wholesale on any bad key/value; error codes match
    risk.update_settings ("unknown_setting:<key>" etc.) so the
    coordinator localises both modules the same way.
    """
    settings = get_settings(state, user_id)
    staged = {}
    for key, value in changes.items():
        if key == "enabled":
            if not isinstance(value, bool):
                return settings, "invalid_value:enabled"
            staged[key] = value
        elif key in _NUMERIC:
            _default, lo, hi = _NUMERIC[key]
            try:
                number = float(value)
            except (TypeError, ValueError):
                return settings, f"invalid_value:{key}"
            if not math.isfinite(number):
                return settings, f"invalid_value:{key}"
            if number < lo or number > hi:
                return settings, f"out_of_range:{key}"
            staged[key] = int(number) if key in _INT_KEYS else number
        else:
            return settings, f"unknown_setting:{key}"
    settings.update(staged)
    return settings, None


# ------------------------------------------------------------ time utils ----

def _epoch_seconds(now):
    """Normalise ``now`` to epoch seconds.

    Accepts None (= wall clock), epoch seconds, or epoch milliseconds
    (the paper engine's opened_at_ms convention, > 1e11).
    """
    if now is None:
        return time.time()
    now = float(now)
    return now / 1000.0 if now > 1e11 else now


def _utc_date(epoch):
    return time.strftime("%Y-%m-%d", time.gmtime(epoch))


# --------------------------------------------------------- signal intake ----

def normalize_signal(signal, radar_score=None, price=None):
    """Normalise any accepted signal shape, or return None if unusable.

    Result: {mint, symbol, name, wallets, count, radar_score, price}.
    Explicit radar_score/price arguments override signal-carried ones.
    """
    buys = []
    if isinstance(signal, dict) and isinstance(signal.get("buys"), list):
        buys = [b for b in signal["buys"] if isinstance(b, dict)]
        head = signal
    elif isinstance(signal, dict):
        buys = [signal]
        head = signal
    elif isinstance(signal, (list, tuple)):
        buys = [b for b in signal if isinstance(b, dict)]
        head = buys[0] if buys else {}
    else:
        return None
    mint = head.get("mint") or next((b.get("mint") for b in buys
                                     if b.get("mint")), None)
    if not mint:
        return None
    wallets = []
    for wallet in list(head.get("wallets") or []) + \
            [b.get("wallet") for b in buys]:
        if wallet and wallet not in wallets:
            wallets.append(wallet)
    count = len(wallets)
    if not count:  # wallet-less signal: trust an explicit count if given
        try:
            count = int(head.get("count") or 0)
        except (TypeError, ValueError):
            count = 0
    if radar_score is None:
        radar_score = head.get("radar_score")
    if radar_score is None:
        radar_score = next((b.get("radar_score") for b in buys
                            if b.get("radar_score") is not None), None)
    if price is None:
        price = head.get("price_usd", head.get("price"))
    if price is None:
        price = next((b.get("price_usd", b.get("price")) for b in buys
                      if b.get("price_usd", b.get("price")) is not None),
                     None)
    try:
        radar_score = float(radar_score) if radar_score is not None else None
    except (TypeError, ValueError):
        radar_score = None
    try:
        price = float(price) if price is not None else None
    except (TypeError, ValueError):
        price = None
    if price is not None and (not math.isfinite(price) or price <= 0):
        price = None
    return {
        "mint": mint,
        "symbol": head.get("symbol") or next(
            (b.get("symbol") for b in buys if b.get("symbol")), "?"),
        "name": head.get("name") or next(
            (b.get("name") for b in buys if b.get("name")), "?"),
        "wallets": wallets,
        "count": count,
        "radar_score": radar_score,
        "price": price,
    }


# ------------------------------------------------------------- portfolio ----

def _portfolio(state, user_id):
    """Existing paper portfolio for a user, or None (never creates).

    Mirrors storage.get_user_portfolio's read side, including Mori's
    pre-migration top-level portfolio, without importing storage.
    """
    users = (state or {}).get("users") or {}
    pf = users.get(str(user_id)) if isinstance(users, dict) else None
    if pf is None and str(user_id) == "0" and \
            (state or {}).get("balance_usd") is not None:
        pf = state
    return pf if isinstance(pf, dict) else None


def open_copy_mints(state, user_id):
    """Mints with an open copy position (registry ∪ tagged positions)."""
    entry = _entry(state, user_id, create=False) or {}
    mints = set((entry.get("open") or {}).keys())
    pf = _portfolio(state, user_id) or {}
    for pos in pf.get("positions", []) or []:
        if pos.get("source") == SOURCE and pos.get("mint"):
            mints.add(pos["mint"])
    return mints


def daily_record(state, user_id, now=None):
    """Today's (UTC) copy-trading P&L record; zeros on a fresh day."""
    entry = _entry(state, user_id, create=False) or {}
    daily = entry.get("daily") or {}
    if daily.get("date") != _utc_date(_epoch_seconds(now)):
        return {"date": _utc_date(_epoch_seconds(now)),
                "realized_pnl_usd": 0.0, "loss_usd": 0.0, "closed": 0}
    return {
        "date": daily.get("date"),
        "realized_pnl_usd": float(daily.get("realized_pnl_usd") or 0.0),
        "loss_usd": float(daily.get("loss_usd") or 0.0),
        "closed": int(daily.get("closed") or 0),
    }


def daily_loss_usd(state, user_id, now=None):
    """Realised copy-trading losses so far today (UTC), in USD >= 0."""
    return daily_record(state, user_id, now)["loss_usd"]


# -------------------------------------------------------------- decision ----

def evaluate_signal(state, signal, radar_score=None, price=None, now=None):
    """Intended copy orders for one smart-money signal.

    Returns a list of {user_id, mint, symbol, name, usd, price,
    radar_score, wallets, wallet_count, source, reason} — one per
    opted-in user who passes EVERY gate:

      enabled, wallet count >= min_wallets, radar score known and
      >= radar_floor, live price present, not already holding the
      mint (any source), no copy of this mint inside the cooldown,
      open copies < max_open_copies, today's realised copy loss
      below daily_loss_cap_usd, and enough virtual cash.

    Size is max_usd_per_copy, or — when the user also enabled risk
    management (risk.py) — the risk-sized amount capped by
    max_usd_per_copy (risk returning 0 skips the user). Either way the
    size never exceeds the user's virtual cash balance when a
    portfolio exists. Pure decision: records nothing (see module
    docstring); call record_copy_open after each successful open.
    """
    sig = normalize_signal(signal, radar_score=radar_score, price=price)
    if sig is None or sig["price"] is None or sig["radar_score"] is None:
        return []
    epoch = _epoch_seconds(now)
    bucket = (state or {}).get("copytrade") or {}
    if not isinstance(bucket, dict):
        return []

    orders = []
    for user_id in sorted(bucket.keys()):
        entry = _entry(state, user_id, create=False)
        if entry is None:
            continue
        settings = _clean_settings(dict(entry.get("settings") or {}))
        if not settings["enabled"]:
            continue
        if sig["count"] < settings["min_wallets"]:
            continue
        if sig["radar_score"] < settings["radar_floor"]:
            continue
        if daily_loss_usd(state, user_id, epoch) >= \
                settings["daily_loss_cap_usd"]:
            continue
        open_mints = open_copy_mints(state, user_id)
        if sig["mint"] in open_mints:
            continue  # already copy-holding it
        if len(open_mints) >= settings["max_open_copies"]:
            continue
        last = (entry.get("last_copy") or {}).get(sig["mint"])
        if last is not None:
            try:
                if epoch - float(last) < settings["cooldown_hours"] * 3600:
                    continue  # dedupe: same token+user inside cooldown
            except (TypeError, ValueError):
                pass
        pf = _portfolio(state, user_id)
        cash = None
        if pf is not None:
            if any(p.get("mint") == sig["mint"]
                   for p in pf.get("positions", []) or []):
                continue  # already holding it (manual/auto/copy)
            try:
                cash = float(pf.get("balance_usd") or 0.0)
            except (TypeError, ValueError):
                cash = 0.0

        usd = settings["max_usd_per_copy"]
        sizing = "flat"
        risk_settings = risk.peek_settings(state, user_id)
        if risk_settings["enabled"]:
            equity = risk.portfolio_equity(pf) if pf is not None else 0.0
            exposure = risk.open_exposure_usd(pf) if pf is not None else 0.0
            sized, _reason = risk.size_position(
                equity, exposure, sig["radar_score"], risk_settings)
            if sized <= 0:
                continue
            usd = min(usd, sized)
            sizing = "risk"
        if cash is not None:
            usd = min(usd, cash)
        usd = round(usd, 2)
        if usd < risk.MIN_TRADE_USD:
            continue
        orders.append({
            "user_id": str(user_id),
            "mint": sig["mint"],
            "symbol": sig["symbol"],
            "name": sig["name"],
            "usd": usd,
            "price": sig["price"],
            "radar_score": sig["radar_score"],
            "wallets": list(sig["wallets"]),
            "wallet_count": sig["count"],
            "source": SOURCE,
            "reason": (f"cluster_{sig['count']}_wallets_"
                       f"score_{sig['radar_score']:g}_{sizing}"),
        })
    return orders


# ------------------------------------------------------------ bookkeeping ----

def apply_copy_tag(position, order):
    """Tag an opened paper position as a copy trade, in place.

    Call right after manual_buy succeeds. ``source="copy"`` is the
    canonical tag (manual positions carry "manual"); the extra fields
    let the panel/bot explain WHY the position exists. Note the paper
    engine must also copy ``source`` into the closed-trade record —
    see INTEGRATION_copytrade.md.
    """
    position["source"] = SOURCE
    position["manual"] = False
    position["copy_wallets"] = list((order or {}).get("wallets") or [])
    position["copy_wallet_count"] = (order or {}).get("wallet_count")
    position["copy_radar_score"] = (order or {}).get("radar_score")
    return position


def record_copy_open(state, user_id, mint, usd, price=None, now=None,
                     symbol=None, wallets=None):
    """Register an opened copy position; arms the dedupe cooldown."""
    entry = _entry(state, user_id)
    epoch = _epoch_seconds(now)
    record = {
        "usd": round(float(usd), 2),
        "price": price,
        "symbol": symbol or "?",
        "wallets": list(wallets or []),
        "opened_at": epoch,
    }
    entry["open"][mint] = record
    entry["last_copy"][mint] = epoch
    return record


def record_copy_close(state, user_id, mint, pnl_usd, now=None):
    """Register a closed copy position and its realised P&L.

    Updates today's (UTC) daily record — ``loss_usd`` accumulates only
    losing closes, which is what the daily loss cap gates on — drops
    the mint from the open registry, and appends to capped history.
    Returns the daily record. Safe to call for an unknown mint (the
    P&L still counts: a close the registry missed must not dodge the
    loss cap).
    """
    entry = _entry(state, user_id)
    epoch = _epoch_seconds(now)
    today = _utc_date(epoch)
    daily = entry["daily"]
    if daily.get("date") != today:
        daily.update({"date": today, "realized_pnl_usd": 0.0,
                      "loss_usd": 0.0, "closed": 0})
    try:
        pnl = float(pnl_usd or 0.0)
    except (TypeError, ValueError):
        pnl = 0.0
    if not math.isfinite(pnl):
        pnl = 0.0
    daily["realized_pnl_usd"] = round(
        float(daily.get("realized_pnl_usd") or 0.0) + pnl, 4)
    if pnl < 0:
        daily["loss_usd"] = round(
            float(daily.get("loss_usd") or 0.0) - pnl, 4)
    daily["closed"] = int(daily.get("closed") or 0) + 1
    opened = entry["open"].pop(mint, None)
    entry["history"].append({
        "mint": mint,
        "symbol": (opened or {}).get("symbol", "?"),
        "usd": (opened or {}).get("usd"),
        "pnl_usd": round(pnl, 4),
        "closed_at": epoch,
    })
    del entry["history"][:max(0, len(entry["history"]) - HISTORY_CAP)]
    return dict(daily)


def record_copy_close_trade(state, user_id, trade, now=None):
    """record_copy_close from a paper closed-trade dict, or None.

    Only acts when the trade is tagged source="copy" (the coordinator
    can pass EVERY closed trade through here unconditionally once the
    paper engine propagates ``source`` into trade records).
    """
    if not isinstance(trade, dict) or trade.get("source") != SOURCE:
        return None
    return record_copy_close(state, user_id, trade.get("mint"),
                             trade.get("pnl_usd"), now=now)
