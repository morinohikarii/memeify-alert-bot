"""Memeify — public leaderboard + weekly contest (VIRTUAL money only).

Opt-in only: nobody appears anywhere unless they explicitly opted in
via set_opt_in(). Public outputs (rankings / contest_status) NEVER
contain Telegram user ids — only the sanitised display name the user
chose, their PnL % and trade count. User ids exist only inside the
private state dict (state["leaderboard"] / state["contest"]), exactly
like state["users"] already does.

State shape (additive; every function setdefault()s, so old state
files work unchanged):

  state["leaderboard"] = {
      "<uid>": {"opt_in": bool, "display_name": str, "hide": bool},
  }
  state["contest"] = {
      "week_start": "2026-12-14",          # Monday, Asia/Tehran date
      "snapshots": {"<uid>": equity_usd},  # equity at week start
      "winners": [                          # newest last, capped
          {"week_start": ..., "uid": ..., "display_name": ...,
           "pnl_pct": ..., "badge": "🏆", "title": "weekly_champion"},
      ],
  }

Rules:
  * Weekly PnL % = (equity_now - snapshot) / snapshot. Equity is
    cash + open positions valued at live ``prices`` when given, else
    at entry price (same convention as report.py).
  * All-time PnL % = (equity_now - starting_balance) / starting.
    NOTE: virtual top-ups inflate equity, so both numbers include
    top-ups as "profit". There is no cumulative top-up record in the
    portfolio to subtract (pf["topup"] is per-day only); if that ever
    matters, record cumulative top-ups and subtract them here.
  * ``hide=True`` removes a user from public rankings AND from winner
    eligibility, but keeps their snapshot, so unhiding mid-week is
    still measured from Monday.
  * Opting in mid-week snapshots equity at opt-in time (fair baseline
    for a late joiner). Opting out and back in does NOT reset the
    snapshot — no baseline gaming.
  * Contest winner = highest weekly PnL % among opted-in, visible
    users with >= 1 trade closed during the contest week (an idle
    0% must not beat active traders). Prize is a virtual badge/title
    only — no real money, ever.
  * Weeks start Monday 00:00 Asia/Tehran (fixed UTC+03:30, same
    convention as report.py — Iran currently has no DST).

Pure functions over the state dict; the caller saves state. No I/O,
no network.
"""

import re
from datetime import datetime, timedelta, timezone

try:  # Mori's pre-migration portfolio is the top-level state dict.
    from storage import ADMIN_USER_ID
except Exception:  # standalone use / tests without the package layout
    ADMIN_USER_ID = "0"

TEHRAN_TZ = timezone(timedelta(hours=3, minutes=30), name="Asia/Tehran")
STARTING_BALANCE_DEFAULT = 110.0
DISPLAY_NAME_MAX = 24
WINNERS_HISTORY_CAP = 52
CHAMPION_BADGE = "🏆"
CHAMPION_TITLE = "weekly_champion"  # i18n key suffix, see INTEGRATION doc

_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f<>`]")
_WS_RE = re.compile(r"\s+")


# ------------------------------------------------------------------ utils --

def sanitize_display_name(name):
    """Clean a user-chosen display name: no control chars / angle
    brackets / backticks, whitespace collapsed, max 24 chars.
    Empty result falls back to "Trader"."""
    text = _CONTROL_RE.sub("", str(name or ""))
    text = _WS_RE.sub(" ", text).strip()
    text = text[:DISPLAY_NAME_MAX].strip()
    return text or "Trader"


def _tehran(now):
    """Aware datetime in Tehran. ``now``: None, aware/naive datetime
    (naive = UTC), or epoch seconds."""
    if now is None:
        return datetime.now(TEHRAN_TZ)
    if isinstance(now, (int, float)):
        return datetime.fromtimestamp(now, TEHRAN_TZ)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return now.astimezone(TEHRAN_TZ)


def week_start_date(now=None):
    """Monday (Tehran) of the current week, as a date."""
    today = _tehran(now).date()
    return today - timedelta(days=today.weekday())


def _parse_iso(value):
    if not value:
        return None
    try:
        text = str(value).strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def _portfolio_for(state, uid):
    """Live portfolio dict for uid, or None. Handles Mori's
    pre-migration top-level portfolio (see storage.py)."""
    users = state.get("users") or {}
    pf = users.get(str(uid))
    if pf is not None:
        return pf
    if str(uid) == ADMIN_USER_ID and state.get("balance_usd") is not None:
        return state
    return None


def portfolio_equity(pf, prices=None):
    """Cash + open-position value (live prices, else entry price),
    minus cumulative virtual top-ups so top-ups never count as profit."""
    prices = prices or {}
    equity = float((pf or {}).get("balance_usd") or 0.0)
    equity -= float((pf or {}).get("total_topup_usd") or 0.0)
    for pos in (pf or {}).get("positions", []) or []:
        price = prices.get(pos.get("mint"), pos.get("entry_price") or 0)
        equity += float(pos.get("amount") or 0) * float(price or 0)
    return equity


def _closed_trades(pf, since_date=None):
    """Closed trades, optionally only those closed on/after a Tehran
    date (the contest week start)."""
    trades = (pf or {}).get("trades", []) or []
    if since_date is None:
        return list(trades)
    out = []
    for trade in trades:
        closed = _parse_iso(trade.get("closed_at"))
        if closed is not None and closed.astimezone(TEHRAN_TZ).date() >= since_date:
            out.append(trade)
    return out


def _visible_entries(state):
    """{uid: entry} for opted-in, non-hidden users."""
    board = state.get("leaderboard") or {}
    return {str(uid): entry for uid, entry in board.items()
            if isinstance(entry, dict) and entry.get("opt_in")
            and not entry.get("hide")}


def _champion_uid(state):
    winners = (state.get("contest") or {}).get("winners") or []
    return str(winners[-1]["uid"]) if winners and winners[-1].get("uid") else None


# --------------------------------------------------------------- opt-in ----

def set_opt_in(state, uid, opt_in=True, display_name=None, hide=None,
               now=None, prices=None):
    """Opt a user in/out of the public leaderboard.

    display_name=None keeps the previous name (or "Trader" first
    time); hide=None keeps the previous hide flag. Opting in during a
    running contest snapshots current equity as the weekly baseline
    if the user has none yet. Returns a copy of the stored entry
    {opt_in, display_name, hide}. Caller saves state."""
    board = state.setdefault("leaderboard", {})
    uid = str(uid)
    entry = board.setdefault(uid, {"opt_in": False,
                                   "display_name": "Trader", "hide": False})
    entry["opt_in"] = bool(opt_in)
    if display_name is not None:
        entry["display_name"] = sanitize_display_name(display_name)
    entry["display_name"] = sanitize_display_name(entry.get("display_name"))
    if hide is not None:
        entry["hide"] = bool(hide)
    if entry["opt_in"]:
        contest = state.get("contest") or {}
        snapshots = contest.get("snapshots")
        if isinstance(snapshots, dict) and uid not in snapshots:
            pf = _portfolio_for(state, uid)
            if pf is not None:
                snapshots[uid] = round(portfolio_equity(pf, prices), 2)
    return dict(entry)


def get_entry(state, uid):
    """Copy of one user's leaderboard entry, or None if never set."""
    entry = (state.get("leaderboard") or {}).get(str(uid))
    return dict(entry) if isinstance(entry, dict) else None


def badge_for(state, uid):
    """{"badge", "title", "wins"} if uid is the reigning weekly
    champion, else None. For showing the badge on the user's OWN
    profile/portfolio — never needed in public rows (rankings carry
    the badge next to the display name already)."""
    winners = (state.get("contest") or {}).get("winners") or []
    wins = [w for w in winners if str(w.get("uid")) == str(uid)]
    if not wins or str(winners[-1].get("uid")) != str(uid):
        return None
    return {"badge": CHAMPION_BADGE, "title": CHAMPION_TITLE,
            "wins": len(wins), "week_start": wins[-1].get("week_start")}


# -------------------------------------------------------------- rankings ---

def rankings(state, period="weekly", prices=None,
             starting_balance=STARTING_BALANCE_DEFAULT, limit=None,
             viewer_uid=None):
    """Public ranking rows, best first. NEVER contains user ids.

    period: "weekly" (vs Monday snapshot; users without a snapshot
    yet — e.g. opted in before the contest was initialised — are
    measured from starting_balance) or "all_time".
    Row: {rank, display_name, pnl_pct, trades, badge, is_you}.
    ``is_you`` is only True for viewer_uid's own row.
    Ties: more trades first, then display name (deterministic)."""
    if period not in ("weekly", "all_time"):
        raise ValueError(f"unknown period: {period!r}")
    contest = state.get("contest") or {}
    snapshots = contest.get("snapshots") or {}
    since = None
    if period == "weekly" and contest.get("week_start"):
        try:
            since = datetime.strptime(contest["week_start"], "%Y-%m-%d").date()
        except ValueError:
            since = None
    champion = _champion_uid(state)
    rows = []
    for uid, entry in _visible_entries(state).items():
        pf = _portfolio_for(state, uid)
        if pf is None:
            continue
        equity = portfolio_equity(pf, prices)
        if period == "weekly":
            base = float(snapshots.get(uid) or starting_balance)
        else:
            base = float(starting_balance)
        pnl_pct = ((equity - base) / base * 100.0) if base else 0.0
        rows.append({
            "display_name": sanitize_display_name(entry.get("display_name")),
            "pnl_pct": round(pnl_pct, 2),
            "trades": len(_closed_trades(pf, since if period == "weekly" else None)),
            "badge": CHAMPION_BADGE if uid == champion else None,
            "is_you": viewer_uid is not None and uid == str(viewer_uid),
            "_sort_name": sanitize_display_name(entry.get("display_name")).lower(),
        })
    rows.sort(key=lambda r: (-r["pnl_pct"], -r["trades"], r["_sort_name"]))
    if limit is not None:
        rows = rows[:max(0, int(limit))]
    for i, row in enumerate(rows, 1):
        row["rank"] = i
        del row["_sort_name"]
    return rows


# --------------------------------------------------------------- contest ---

def _snapshot_all(state, prices=None):
    """Equity snapshot for every opted-in user (hidden included, so
    unhiding mid-week stays fair)."""
    board = state.get("leaderboard") or {}
    snapshots = {}
    for uid, entry in board.items():
        if not (isinstance(entry, dict) and entry.get("opt_in")):
            continue
        pf = _portfolio_for(state, uid)
        if pf is not None:
            snapshots[str(uid)] = round(portfolio_equity(pf, prices), 2)
    return snapshots


def _determine_winner(state, contest, prices=None):
    """Winner record for the contest week that just ended, or None.
    Eligible: opted-in, visible, snapshot > 0, >= 1 trade closed
    during that week. Highest weekly PnL % wins."""
    try:
        since = datetime.strptime(contest["week_start"], "%Y-%m-%d").date()
    except (KeyError, ValueError):
        since = None
    best = None
    for uid, entry in _visible_entries(state).items():
        base = float((contest.get("snapshots") or {}).get(uid) or 0)
        pf = _portfolio_for(state, uid)
        if pf is None or base <= 0:
            continue
        trades = _closed_trades(pf, since)
        if not trades:
            continue  # idle 0% must not win
        pnl_pct = (portfolio_equity(pf, prices) - base) / base * 100.0
        candidate = (round(pnl_pct, 2), len(trades), uid, entry)
        if best is None or candidate[:2] > best[:2]:
            best = candidate
    if best is None:
        return None
    pnl_pct, _trades, uid, entry = best
    return {
        "week_start": contest.get("week_start"),
        "uid": uid,  # private state only; stripped in public outputs
        "display_name": sanitize_display_name(entry.get("display_name")),
        "pnl_pct": pnl_pct,
        "badge": CHAMPION_BADGE,
        "title": CHAMPION_TITLE,
    }


def maybe_rollover(state, now=None, prices=None):
    """Initialise / roll over the weekly contest. Call from the bot
    cycle (cheap; no-op inside the same week). Caller saves state.

    Returns {"rolled": bool, "initialized": bool, "week_start": str,
    "winner": {display_name, pnl_pct, badge, title, week_start}|None}
    — the public winner dict has NO user id; the coordinator can find
    the uid to DM in state["contest"]["winners"][-1]["uid"].
    Skipped weeks collapse into one rollover for the stored week."""
    current = week_start_date(now)
    contest = state.setdefault("contest", {})
    stored = contest.get("week_start")
    if stored == current.isoformat():
        return {"rolled": False, "initialized": False,
                "week_start": stored, "winner": None}
    if stored and stored > current.isoformat():
        # clock skew / future week: never roll backwards
        return {"rolled": False, "initialized": False,
                "week_start": stored, "winner": None}
    if not stored:
        contest["week_start"] = current.isoformat()
        contest["snapshots"] = _snapshot_all(state, prices)
        contest.setdefault("winners", [])
        return {"rolled": False, "initialized": True,
                "week_start": contest["week_start"], "winner": None}
    winner = _determine_winner(state, contest, prices)
    winners = contest.setdefault("winners", [])
    if winner is not None:
        winners.append(winner)
        del winners[:-WINNERS_HISTORY_CAP]
    contest["week_start"] = current.isoformat()
    contest["snapshots"] = _snapshot_all(state, prices)
    public_winner = None
    if winner is not None:
        public_winner = {k: winner[k] for k in
                         ("week_start", "display_name", "pnl_pct",
                          "badge", "title")}
    return {"rolled": True, "initialized": False,
            "week_start": contest["week_start"], "winner": public_winner}


def contest_status(state, now=None, prices=None):
    """Public contest summary. No user ids anywhere.

    {week_start, ends_at (ISO, next Monday 00:00 Tehran),
     participants, leader (top weekly row or None),
     last_winner {week_start, display_name, pnl_pct, badge, title}|None}
    week_start falls back to the current Monday before the first
    maybe_rollover() call."""
    contest = state.get("contest") or {}
    week_start = contest.get("week_start") or week_start_date(now).isoformat()
    try:
        start_date = datetime.strptime(week_start, "%Y-%m-%d").date()
    except ValueError:
        start_date = week_start_date(now)
        week_start = start_date.isoformat()
    ends = datetime(start_date.year, start_date.month, start_date.day,
                    tzinfo=TEHRAN_TZ) + timedelta(days=7)
    rows = rankings(state, "weekly", prices=prices, limit=1)
    winners = contest.get("winners") or []
    last = winners[-1] if winners else None
    return {
        "week_start": week_start,
        "ends_at": ends.isoformat(),
        "participants": len(_visible_entries(state)),
        "leader": rows[0] if rows else None,
        "last_winner": ({k: last.get(k) for k in
                         ("week_start", "display_name", "pnl_pct",
                          "badge", "title")} if last else None),
    }
