"""Memeify — daily report + weekly league card (VIRTUAL money only).

Tehran time: Iran currently has no DST, so Asia/Tehran is a fixed
UTC+03:30 offset; we use datetime.timezone(timedelta(hours=3,
minutes=30)) instead of zoneinfo so this works on any stdlib-only
host without tzdata. If Iran reintroduces DST this offset must be
revisited.

Itachi (the Grok practice bot) numbers are read READ-ONLY from its
state files when they exist on this host (by default:
 /root/grok-paper-bot/state/ledger.json and
 /root/grok-paper-bot-v2/state/ledger.json). Usually they do
not exist — every read is try/except and the section is skipped
gracefully. Paths are module constants so tests/deploy can override.
"""

import glob
import json
import os
from datetime import datetime, timedelta, timezone

from i18n import t
from storage import ADMIN_USER_ID, get_user_portfolio

TEHRAN_TZ = timezone(timedelta(hours=3, minutes=30), name="Asia/Tehran")
DAILY_HOUR = 21        # ~21:00 Tehran
WEEKLY_HOUR = 20       # Fridays ~20:00 Tehran
WEEKLY_WEEKDAY = 4     # Monday=0 ... Friday=4

# (label, candidate paths in priority order) — read-only, graceful skip.
ITACHI_SOURCES = (
    ("Itachi v1", ("/root/grok-paper-bot/state/ledger.json",
                   "/root/grok-paper-bot/state.json",
                   "/root/grok-paper-bot/ledger.json")),
    ("Itachi v2", ("/root/grok-paper-bot-v2/state/ledger.json",
                   "/root/grok-paper-bot-v2/state.json",
                   "/root/grok-paper-bot-v2/ledger.json")),
)


def tehran_now(now=None):
    """Current time in Tehran (fixed UTC+03:30, see module docstring)."""
    if now is None:
        return datetime.now(TEHRAN_TZ)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return now.astimezone(TEHRAN_TZ)


def should_send_daily(state, now_tehran):
    """Pure scheduler guard: once per Tehran day, at/after 21:00.

    state["last_daily_report_date"] (YYYY-MM-DD, Tehran) is the guard,
    so restarts never re-send the same day's report."""
    if now_tehran.hour < DAILY_HOUR:
        return False
    return (state or {}).get("last_daily_report_date") != \
        now_tehran.strftime("%Y-%m-%d")


def should_send_weekly(state, now_tehran):
    """Pure scheduler guard: Fridays at/after 20:00 Tehran, once."""
    if now_tehran.weekday() != WEEKLY_WEEKDAY or now_tehran.hour < WEEKLY_HOUR:
        return False
    return (state or {}).get("last_weekly_league_date") != \
        now_tehran.strftime("%Y-%m-%d")


def _parse_iso(value):
    """Parse an ISO timestamp ('...Z' or with offset) -> aware datetime."""
    if not value:
        return None
    try:
        text = str(value).strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _fmt_price(p):
    if p is None:
        return "?"
    try:
        p = float(p)
    except (TypeError, ValueError):
        return "?"
    return f"${p:.8f}" if p < 0.01 else f"${p:,.4f}"


def read_itachi(sources=None):
    """Read-only Itachi summaries: [{name, balance, start, ret, trades}].

    Missing/unreadable/malformed files are skipped silently — this is
    a nice-to-have section, never a reason to fail a report."""
    out = []
    for name, paths in (sources or ITACHI_SOURCES):
        data = None
        for path in paths:
            try:
                candidates = sorted(glob.glob(path)) if "*" in path else [path]
                for candidate in candidates:
                    if os.path.isfile(candidate):
                        with open(candidate, "r", encoding="utf-8") as f:
                            data = json.load(f)
                        break
            except Exception:
                data = None
            if isinstance(data, dict):
                break
        if not isinstance(data, dict):
            continue
        try:
            balance = float(data.get("balance_usd"))
        except (TypeError, ValueError):
            continue
        try:
            start = float(data.get("starting_balance_usd") or 0)
        except (TypeError, ValueError):
            start = 0.0
        trades = data.get("closed_trades")
        if not isinstance(trades, list):
            trades = data.get("trades") if isinstance(data.get("trades"), list) else []
        out.append({
            "name": name, "balance": balance, "start": start,
            "ret": ((balance - start) / start * 100.0) if start else 0.0,
            "trades": len(trades),
        })
    return out


def _itachi_lines(lang, sources=None):
    rows = read_itachi(sources)
    lines = [t(lang, "report_itachi_title")]
    if not rows:
        lines.append(t(lang, "report_itachi_none"))
    for row in rows:
        lines.append(t(lang, "report_itachi_line", name=row["name"],
                       balance=row["balance"], start=row["start"],
                       ret=row["ret"], trades=row["trades"]))
    return lines


def _league_lines(cfg, state, prices, lang):
    """League standings via paper.League (admin + strategy profiles)."""
    try:
        from paper import League, format_leaderboard
        entries = League(cfg).leaderboard(state, prices)
        body = format_leaderboard(entries, lang).splitlines()
        # drop the leaderboard's own title/subtitle/reset hint: the
        # report supplies its own heading.
        body = [ln for ln in body if ln.strip()]
        return [t(lang, "report_league_title")] + body[2:-1]
    except Exception:
        return [t(lang, "report_league_title")]


def build_daily_report(cfg, state, user_id, prices=None, lang="fa",
                       admin=False, now=None, itachi_sources=None):
    """One user's daily report text (virtual money only).

    Equity = cash + open-position value (live ``prices`` when given,
    entry price otherwise). Day PnL = trades closed today (Tehran
    date); unrealised PnL of open positions is noted separately.
    Admin version adds league standings + Itachi section."""
    prices = prices or {}
    today = tehran_now(now)
    today_str = today.strftime("%Y-%m-%d")
    pf = get_user_portfolio(state, user_id, cfg)
    cash = float(pf.get("balance_usd") or 0)
    open_value = 0.0
    unrealised = 0.0
    for pos in pf.get("positions", []) or []:
        price = prices.get(pos.get("mint"), pos.get("entry_price") or 0)
        value = float(pos.get("amount") or 0) * float(price or 0)
        open_value += value
        unrealised += value - float(pos.get("size_usd") or 0)
    day_trades = []
    for trade in pf.get("trades", []) or []:
        closed = _parse_iso(trade.get("closed_at"))
        if closed is not None and \
                closed.astimezone(TEHRAN_TZ).strftime("%Y-%m-%d") == today_str:
            day_trades.append(trade)
    day_pnl = sum(float(tr.get("pnl_usd") or 0) for tr in day_trades)
    wins = len([tr for tr in day_trades if float(tr.get("pnl_usd") or 0) > 0])
    lines = [
        t(lang, "report_title", date=today_str),
        "",
        t(lang, "report_equity", equity=cash + open_value, cash=cash,
          open_value=open_value),
        t(lang, "report_day_pnl", pnl=day_pnl, count=len(day_trades),
          wins=wins, losses=len(day_trades) - wins),
        t(lang, "report_unrealised", value=unrealised),
        "",
    ]
    positions = pf.get("positions", []) or []
    if positions:
        lines.append(t(lang, "report_open_title"))
        for pos in positions:
            lines.append(t(lang, "report_open_line",
                           symbol=pos.get("symbol") or "?",
                           size=float(pos.get("size_usd") or 0),
                           entry=_fmt_price(pos.get("entry_price"))))
    else:
        lines.append(t(lang, "report_no_open"))
    if admin:
        lines.append("")
        lines.extend(_league_lines(cfg, state, prices, lang))
        lines.append("")
        lines.extend(_itachi_lines(lang, itachi_sources))
    lines.append("")
    lines.append(t(lang, "report_virtual"))
    return "\n".join(lines)


def build_weekly_league(cfg, state, lang="fa", prices=None, now=None,
                        itachi_sources=None):
    """Friday league comparison for the admin: Memeify manual
    portfolio + strategy profiles (paper.League leaderboard, the admin
    first-class) + Itachi v1/v2 when readable."""
    today = tehran_now(now).strftime("%Y-%m-%d")
    lines = [t(lang, "weekly_title", date=today), ""]
    lines.extend(_league_lines(cfg, state, prices or {}, lang))
    lines.append("")
    lines.extend(_itachi_lines(lang, itachi_sources))
    lines.append("")
    lines.append(t(lang, "report_virtual"))
    return "\n".join(lines)


def is_admin(cfg, user_id):
    """Admin = config admin_user_id when set, else ADMIN_USER_ID (storage)."""
    admin_id = (cfg or {}).get("admin_user_id") or ADMIN_USER_ID
    return str(user_id) == str(admin_id)
