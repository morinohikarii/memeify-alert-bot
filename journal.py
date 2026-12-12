"""Memeify — trade journal (VIRTUAL money only).

After a manual buy/sell the bot asks *why* with glass buttons:
momentum / news / smart_money / fomo / other (+ optional free text
<= 140 chars, skipping is always allowed). Entries live in
state["journal"] as a list, newest last:

  {"id": str, "uid": str, "mint": str, "symbol": str,
   "side": "buy"|"sell", "reason": <enum>|None (None = skipped),
   "note": str|None, "ts": ISO-UTC, "trade_id": str|None,
   "pnl_pct": float|None,   # filled on close via attach_close_pnl
   "closed_ts": ISO-UTC|None}

Note: a closed trade record's own "reason" field in paper.py is the
CLOSE reason (manual/stop_loss/...). The journal reason is the user's
ENTRY motivation — a different thing, kept here, never mixed.

weekly_summary() looks at the rolling last 7 days and answers: which
reasons actually make money for this user, and what were the biggest
mistakes? Only entries with pnl_pct attached (closed) count toward
win-rate / average math; open entries are reported separately.

Pure functions over the state dict; the caller saves state. No I/O,
no network. Journal entries are private: weekly_summary is per-user
and must only ever be shown to that user.
"""

import uuid
from datetime import datetime, timedelta, timezone

REASONS = ("momentum", "news", "smart_money", "fomo", "other")
SIDES = ("buy", "sell")
NOTE_MAX = 140
SYMBOL_MAX = 16
JOURNAL_CAP = 5000          # oldest entries dropped beyond this
SUMMARY_WINDOW_DAYS = 7     # rolling window for weekly_summary
SKIPPED = "skipped"         # summary bucket for reason=None entries


def _iso(ts):
    """Normalise ts (None / epoch / datetime / ISO str) to ISO-UTC str."""
    if ts is None:
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if isinstance(ts, (int, float)):
        dt = datetime.fromtimestamp(ts, timezone.utc)
    elif isinstance(ts, datetime):
        dt = ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)
        dt = dt.astimezone(timezone.utc)
    else:
        return str(ts)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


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


def _clean_note(note):
    if note is None:
        return None
    text = " ".join(str(note).split()).strip()
    return text[:NOTE_MAX] or None


def add_entry(state, uid, mint, symbol, side, reason=None, note=None,
              ts=None, trade_id=None):
    """Append one journal entry. Returns (entry, error).

    reason=None means the user skipped the prompt (always allowed);
    an unknown reason is an error. note is whitespace-collapsed and
    truncated to 140 chars. Caller saves state."""
    if side not in SIDES:
        return None, f"side must be one of {SIDES}"
    if reason is not None and reason not in REASONS:
        return None, f"reason must be one of {REASONS} or None (skip)"
    if not mint:
        return None, "mint is required"
    entry = {
        "id": uuid.uuid4().hex[:16],
        "uid": str(uid),
        "mint": str(mint),
        "symbol": (str(symbol or "?").strip() or "?")[:SYMBOL_MAX],
        "side": side,
        "reason": reason,
        "note": _clean_note(note),
        "ts": _iso(ts),
        "trade_id": str(trade_id) if trade_id else None,
        "pnl_pct": None,
        "closed_ts": None,
    }
    journal = state.setdefault("journal", [])
    journal.append(entry)
    if len(journal) > JOURNAL_CAP:
        del journal[:-JOURNAL_CAP]
    return entry, None


def attach_close_pnl(state, uid, mint, pnl_pct, trade_id=None, ts=None):
    """Attach the realised PnL % of a closed trade to its journal
    entry: the newest still-open BUY entry for (uid, mint), or the
    exact entry when trade_id/entry id is given. Returns the updated
    entry, or None when there is nothing to attach to (user never
    journaled the buy — not an error). Caller saves state."""
    try:
        pnl = round(float(pnl_pct), 2)
    except (TypeError, ValueError):
        return None
    journal = state.get("journal") or []
    target = None
    if trade_id:
        for entry in journal:
            if entry.get("uid") == str(uid) and trade_id in (
                    entry.get("id"), entry.get("trade_id")):
                target = entry
                break
    if target is None:
        for entry in reversed(journal):
            if (entry.get("uid") == str(uid)
                    and entry.get("mint") == str(mint)
                    and entry.get("side") == "buy"
                    and entry.get("pnl_pct") is None):
                target = entry
                break
    if target is None:
        return None
    target["pnl_pct"] = pnl
    target["closed_ts"] = _iso(ts)
    return target


def entries_for(state, uid, limit=None):
    """One user's entries, newest first (copies). Private data —
    only ever show to that user."""
    mine = [dict(e) for e in (state.get("journal") or [])
            if e.get("uid") == str(uid)]
    mine.reverse()
    return mine[:limit] if limit is not None else mine


def weekly_summary(state, uid, now=None, window_days=SUMMARY_WINDOW_DAYS):
    """Rolling-window journal summary for ONE user.

    Window: entries with ts within the last ``window_days`` days
    (default 7) up to ``now``. Win/average math uses only CLOSED
    entries (pnl_pct attached); win = pnl_pct > 0.

    Returns {
      "window_days": int, "count": closed entries in window,
      "open_count": still-open entries in window,
      "win_rate_pct": float, "avg_pnl_pct": float,
      "by_reason": {reason|"skipped": {"count", "wins",
                     "win_rate_pct", "avg_pnl_pct"}},
      "biggest_mistakes": [worst <=3 closed entries:
                     {"symbol", "mint", "reason", "note",
                      "pnl_pct", "ts"}],
      "best_reason": reason str | None,   # highest avg pnl;
                     # ties -> more trades; "skipped" never wins
    }"""
    if now is None:
        now_dt = datetime.now(timezone.utc)
    elif isinstance(now, (int, float)):
        now_dt = datetime.fromtimestamp(now, timezone.utc)
    elif isinstance(now, datetime):
        now_dt = now if now.tzinfo else now.replace(tzinfo=timezone.utc)
    else:
        now_dt = _parse_iso(now) or datetime.now(timezone.utc)
    since = now_dt - timedelta(days=window_days)

    closed, open_count = [], 0
    for entry in state.get("journal") or []:
        if entry.get("uid") != str(uid):
            continue
        ts = _parse_iso(entry.get("ts"))
        if ts is None or ts < since or ts > now_dt:
            continue
        if entry.get("pnl_pct") is None:
            open_count += 1
        else:
            closed.append(entry)

    def stats(rows):
        wins = sum(1 for e in rows if float(e["pnl_pct"]) > 0)
        return {
            "count": len(rows),
            "wins": wins,
            "win_rate_pct": round(wins / len(rows) * 100.0, 1) if rows else 0.0,
            "avg_pnl_pct": round(
                sum(float(e["pnl_pct"]) for e in rows) / len(rows), 2)
            if rows else 0.0,
        }

    by_reason = {}
    for entry in closed:
        by_reason.setdefault(entry.get("reason") or SKIPPED, []).append(entry)
    by_reason = {reason: stats(rows) for reason, rows in by_reason.items()}

    best_reason = None
    for reason, s in by_reason.items():
        if reason == SKIPPED:
            continue
        key = (s["avg_pnl_pct"], s["count"])
        if best_reason is None or key > (
                by_reason[best_reason]["avg_pnl_pct"],
                by_reason[best_reason]["count"]):
            best_reason = reason

    worst = sorted(closed, key=lambda e: float(e["pnl_pct"]))[:3]
    overall = stats(closed)
    return {
        "window_days": window_days,
        "count": overall["count"],
        "open_count": open_count,
        "win_rate_pct": overall["win_rate_pct"],
        "avg_pnl_pct": overall["avg_pnl_pct"],
        "by_reason": by_reason,
        "biggest_mistakes": [{
            "symbol": e.get("symbol"), "mint": e.get("mint"),
            "reason": e.get("reason"), "note": e.get("note"),
            "pnl_pct": e.get("pnl_pct"), "ts": e.get("ts"),
        } for e in worst if float(e["pnl_pct"]) < 0],
        "best_reason": best_reason,
    }
