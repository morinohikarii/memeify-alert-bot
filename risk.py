"""Memeify — automatic risk management / position sizing (virtual only).

Pure decision logic: no network, no Telegram, no I/O. The coordinator
(bot.py) reads a user's settings, asks ``size_position`` how many
virtual USD a new paper buy may use, and then opens the position with
the existing paper engine. Nothing here ever touches real money.

Sizing model
------------
Base size (``base_usd``, default $10) is scaled by the rug-radar score:

    score >= 90      -> 1.5x base
    80 <= score < 90 -> 1.0x base
    70 <= score < 80 -> 0.5x base
    score < 70       -> 0 (skip), unless the user's ``radar_floor``
                        is lower than 70, in which case scores at or
                        above that floor still get the 0.5x tier.

The scaled size is then capped by BOTH:
  * ``max_pct_equity`` (default 5%) of current equity, per trade; and
  * the remaining room under ``max_total_exposure_pct`` (default 25%)
    of equity across all open positions.

A result below ``MIN_TRADE_USD`` ($1, matching paper.MANUAL_MIN_USD)
is reported as 0 = skip, never as a dust trade.

Per-user settings live additively under ``state["risk"][str(user_id)]``
so old state files need no migration. Everything is OFF by default:
``enabled`` False means ``size_position`` always returns (0, ...).
``apply_to_manual`` (default False) additionally gates whether the
coordinator should resize manual /buy orders; copy-trading consults
this module whenever ``enabled`` is True, regardless of that flag.
"""

import math

MIN_TRADE_USD = 1.0  # matches paper.MANUAL_MIN_USD

# (key, default, min, max) for numeric settings; booleans handled apart.
_NUMERIC = {
    "base_usd": (10.0, 1.0, 1000.0),
    "max_pct_equity": (5.0, 0.1, 100.0),
    "max_total_exposure_pct": (25.0, 0.1, 100.0),
    "radar_floor": (70.0, 0.0, 100.0),
}
_BOOLEANS = ("enabled", "apply_to_manual")


def default_settings():
    """Fresh risk settings for one user (everything off)."""
    settings = {key: spec[0] for key, spec in _NUMERIC.items()}
    settings.update({key: False for key in _BOOLEANS})
    return settings


def _clean(raw):
    """Normalise a stored settings dict in place; return it.

    Unknown keys are dropped, missing/invalid values fall back to the
    defaults, numeric values are clamped to their allowed range. This
    makes hand-edited or partially-written state safe to consume.
    """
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
        clean[key] = min(hi, max(lo, value))
    for key in _BOOLEANS:
        clean[key] = raw.get(key) is True
    raw.clear()
    raw.update(clean)
    return raw


def get_settings(state, user_id):
    """Live settings dict for ``user_id`` under state["risk"].

    Created with defaults on first access (so merely opening the
    settings screen registers the user, still disabled). Mutate via
    ``update_settings``; the caller saves state.
    """
    bucket = state.setdefault("risk", {})
    if not isinstance(bucket, dict):
        bucket = {}
        state["risk"] = bucket
    return _clean(bucket.setdefault(str(user_id), {}))


def peek_settings(state, user_id):
    """Settings for ``user_id`` WITHOUT creating an entry.

    Returns a normalised copy (defaults when the user never opted in).
    Use this on hot paths (every signal) so state is not polluted with
    an entry per passer-by.
    """
    bucket = (state or {}).get("risk") or {}
    raw = bucket.get(str(user_id)) if isinstance(bucket, dict) else None
    return _clean(dict(raw) if isinstance(raw, dict) else {})


def update_settings(state, user_id, **changes):
    """Validate and apply setting changes. Returns (settings, error).

    Unknown keys and out-of-range / non-finite values are rejected
    wholesale (nothing is applied) with a machine-readable error code
    the coordinator can localise: "unknown_setting:<key>",
    "invalid_value:<key>", "out_of_range:<key>".
    """
    settings = get_settings(state, user_id)
    staged = {}
    for key, value in changes.items():
        if key in _BOOLEANS:
            if not isinstance(value, bool):
                return settings, f"invalid_value:{key}"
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
            staged[key] = number
        else:
            return settings, f"unknown_setting:{key}"
    settings.update(staged)
    return settings, None


def score_multiplier(score, radar_floor=70.0):
    """Radar-score tier multiplier; 0.0 means do not trade.

    ``score`` None/invalid -> 0.0 (unknown risk is never sized up).
    Scores below 70 only trade when ``radar_floor`` is set below 70,
    and then only at the smallest (0.5x) tier.
    """
    try:
        score = float(score)
        floor = float(radar_floor)
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(score) or score < floor:
        return 0.0
    if score >= 90:
        return 1.5
    if score >= 80:
        return 1.0
    return 0.5  # 70-79, or floor..69 when the user lowered the floor


def size_position(equity, open_exposure_usd, score, settings):
    """Virtual USD for one new paper buy. Returns (usd, reason).

    ``usd`` 0.0 = skip; ``reason`` is a stable machine-readable code
    ("ok", "risk_disabled", "score_below_floor", "no_equity",
    "exposure_cap_reached", "below_minimum", plus "+capped_by_..."
    suffixes on success) for logging / localisation — never shown raw
    to users without an i18n mapping.
    """
    cfg = _clean(dict(settings) if isinstance(settings, dict) else {})
    if not cfg["enabled"]:
        return 0.0, "risk_disabled"
    try:
        equity = float(equity)
        exposure = float(open_exposure_usd or 0.0)
    except (TypeError, ValueError):
        return 0.0, "no_equity"
    if not math.isfinite(equity) or equity <= 0:
        return 0.0, "no_equity"
    if not math.isfinite(exposure) or exposure < 0:
        exposure = 0.0

    multiplier = score_multiplier(score, cfg["radar_floor"])
    if multiplier <= 0:
        return 0.0, "score_below_floor"

    usd = cfg["base_usd"] * multiplier
    notes = []
    per_trade_cap = equity * cfg["max_pct_equity"] / 100.0
    if usd > per_trade_cap:
        usd = per_trade_cap
        notes.append("capped_by_equity_pct")
    exposure_room = equity * cfg["max_total_exposure_pct"] / 100.0 - exposure
    if exposure_room <= 0:
        return 0.0, "exposure_cap_reached"
    if usd > exposure_room:
        usd = exposure_room
        notes.append("capped_by_total_exposure")

    usd = round(usd, 2)
    if usd < MIN_TRADE_USD:
        return 0.0, "below_minimum"
    return usd, "+".join(["ok"] + notes)


def should_apply_to_manual(settings):
    """True when risk sizing should also resize manual /buy orders."""
    cfg = _clean(dict(settings) if isinstance(settings, dict) else {})
    return cfg["enabled"] and cfg["apply_to_manual"]


# ------------------------------------------------------- portfolio math ----

def open_exposure_usd(portfolio):
    """Cost-basis USD currently tied up in open paper positions."""
    total = 0.0
    for pos in (portfolio or {}).get("positions", []) or []:
        try:
            total += float(pos.get("size_usd") or 0.0)
        except (TypeError, ValueError):
            continue
    return round(total, 2)


def portfolio_equity(portfolio, prices=None):
    """Cash + open-position value for one paper portfolio dict.

    ``prices`` maps mint -> current USD price; positions without a
    fresh price are valued at cost (size_usd), never guessed. This
    mirrors paper.PaperEngine.stats without importing the engine.
    """
    pf = portfolio or {}
    try:
        equity = float(pf.get("balance_usd") or 0.0)
    except (TypeError, ValueError):
        equity = 0.0
    prices = prices or {}
    for pos in pf.get("positions", []) or []:
        price = prices.get(pos.get("mint"))
        try:
            if price is not None and float(price) > 0:
                equity += float(pos.get("amount") or 0.0) * float(price)
            else:
                equity += float(pos.get("size_usd") or 0.0)
        except (TypeError, ValueError):
            continue
    return round(equity, 2)
