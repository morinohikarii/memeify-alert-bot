#!/usr/bin/env python3
"""Memeify Panel — Persian RTL dashboard + Telegram Mini App (stdlib only).

Read-only web view over the Memeify paper-trading bot's JSON state,
plus live DexScreener / RugCheck lookups. Paper trading ONLY: no
wallet, no private key, no real-trade code path anywhere in this file.

Runs from <bot-dir>/panel/ (on SG: /root/meme-alert-bot/panel/).
The bot dir is resolved as this file's parent directory, and bot
modules (scanner, paper, rug_radar, storage) are imported from there.

  python3 panel.py [--host 127.0.0.1] [--port 8098]

Endpoints (JSON unless noted, {"ok": true, ...} on success):
  GET  /                  dashboard HTML (Persian RTL, dark glass)
  GET  /app               Telegram Mini App page (compact mobile layout)
  GET  /chart             TradingView-style meme chart + paper order panel
  GET  /token             single-token page (chart, radar, my position/trades)
  GET  /static/dashboard.js
  GET  /static/chart.js
  GET  /health            {"ok": true}
  GET  /api/chart?mint=…&tf=1m|5m|15m|1h|4h|1d
                          OHLCV candles (GeckoTerminal) + token meta
                          (DexScreener); upstream cached ~30s
  GET  /api/status        portfolio stats + open positions w/ live prices
  GET  /api/alerts        recent alert records, newest first
  GET  /api/league        paper-trading league leaderboard
  GET  /api/radar?mint=…  Rug Radar score for one mint
  GET  /api/watchlist     {"mints": [...], "wallets": [...]}
  POST /api/watchlist     add/remove a mint or wallet (initData auth)
  GET  /api/movers        watched + held + recently alerted movers
  GET  /api/summary       daily counters + all-time totals
  GET  /api/equity        equity history (start + after each closed trade)
  GET  /api/rules         current bot rules (live config.json values)
  GET  /api/scores        latest radar scorings (newest first)
  GET  /api/activity      recent activity: scans, scores, buys, sells, log
  GET  /api/me            CALLER's own portfolio (initData auth, 401 without)
  POST /api/buy           manual paper buy {mint, usd, sl_pct?, tp_pct?,
                          trailing_pct?} (initData auth)
  GET  /api/token?mint=…  token meta + radar; my_position/my_trades/
                          my_limit_orders/my_price_alerts are included only
                          with valid initData, else null (public chart data
                          stays available without Telegram). Also carries
                          "profile" (icon/header/description/links/boost —
                          from enriched state records when present, else
                          DexScreener token-profiles + token-boosts, cached
                          ~120s) and "orders" (paid DexScreener orders/boosts
                          counts, cached per mint ~300s, null on failure)
  GET  /api/metas         trending DexScreener metas (top ~8, cached
                          ~120s, fail-soft {"metas": []})
  POST /api/position-rules {mint, sl_pct?, tp_pct?, trailing_pct?} (auth)
  GET  /api/limit-orders  caller's limit orders (auth)
  POST /api/limit-orders  {mint, side, usd, trigger_price, ttl_hours?} (auth)
  POST /api/limit-orders/cancel {id} (auth)
  GET  /api/price-alerts  caller's price alerts (auth)
  POST /api/price-alerts  {mint, target_price, direction?} (auth;
                          direction auto-derived from live price if omitted)
  POST /api/price-alerts/delete {id} (auth)
  POST /api/sell          manual paper sell {mint, usd|"all"} (initData auth)
  POST /api/topup         add virtual money {usd} (initData auth, capped)

State/config are re-read fresh on every request (the bot rewrites
state.json atomically). state.json is written ONLY by the watchlist
POST, via storage.save_state (atomic replace). config.json is written
ONLY by the watchlist POST for wallets, via an atomic replace here.

Auth: POST /api/watchlist and the manual-trade endpoints (/api/buy,
/api/sell, /api/topup) plus GET /api/me require a valid Telegram
WebApp initData (X-Telegram-Init-Data header), validated against the
bot token in ../token.txt (HMAC_SHA256, Telegram's documented scheme).
Other GETs stay public — they expose read-only paper data, no secrets.

Dual instance: config "extra_instances": [{"name": ..., "dir": ...}]
lists sibling bot deployments (same code, own token.txt/config.json/
data/state.json). initData is validated against EVERY instance token;
authenticated endpoints then read/write THAT instance's state, so a
mini-app opened from the second bot trades on the second bot's
portfolios — never silently on the primary's. Public GETs always
show the primary instance. Tokens are read from each instance's
token.txt at request time, never hardcoded.
"""

import argparse
import hashlib
import math
import hmac
import http.server
import json
import os
import re
import socketserver
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

PANEL_DIR = os.path.dirname(os.path.abspath(__file__))
BOT_DIR = os.path.dirname(PANEL_DIR)
sys.path.insert(0, BOT_DIR)

import paper as paper_mod  # noqa: E402
from paper import (League, PaperEngine, RateLimiter, best_pair_for_chain,
                   chain_of_address, fetch_live_quote,
                   get_user_portfolio, manual_buy, manual_sell,
                   topup_portfolio)  # noqa: E402
try:  # orders engine (limit orders / price alerts / settings)
    import orders as orders_mod  # noqa: E402
except Exception:  # not deployed yet — endpoints answer 501, panel stays up
    orders_mod = None
import pnl_card  # noqa: E402
import bsc_scanner  # noqa: E402
import copytrade  # noqa: E402
import journal  # noqa: E402
import majors  # noqa: E402
import indicators  # noqa: E402
import signal_rules  # noqa: E402
import analysis_card  # noqa: E402
import leaderboard as lb  # noqa: E402
try:
    from i18n import get_user_language, t as _t  # noqa: E402
except Exception:  # pragma: no cover
    get_user_language = None
    _t = None
from rug_radar import score_mint  # noqa: E402
from scanner import LiveClient, best_solana_pair  # noqa: E402
from storage import (MORI_USER_ID, load_config, load_state,
                     migrate_main_to_users, save_state)  # noqa: E402

VERSION = "1.0.0"
CONFIG_PATH = os.path.join(BOT_DIR, "config.json")
TOKEN_PATH = os.path.join(BOT_DIR, "token.txt")
BOT_LOG_PATH = os.path.join(BOT_DIR, "bot.log")
STATIC_DIR = os.path.join(PANEL_DIR, "static")

BASE58_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
MAX_WATCHLIST_MINTS = 50

# Manual-trade abuse protection: at most 10 buy/sell calls per user/min.
TRADE_LIMITER = RateLimiter(10, 60)


# ---------------------------------------------------------------- helpers ----

def _fmt_price(p):
    if p is None:
        return "؟"
    try:
        p = float(p)
    except (TypeError, ValueError):
        return "؟"
    return f"${p:.8f}" if p < 0.01 else f"${p:,.4f}"


def load_token(path=TOKEN_PATH):
    try:
        with open(path, "r", encoding="utf-8") as f:
            token = f.read().strip()
    except (FileNotFoundError, OSError):
        return None
    return token or None


def save_config_atomic(cfg, path=CONFIG_PATH):
    """Save config.json atomically (same pattern as storage.save_state)."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


# ------------------------------------------------------- instances ----
# One panel serves every bot instance. The primary instance is this
# panel's own bot dir; "extra_instances" in its config.json adds
# siblings: [{"name": "secondary", "dir": "../meme-alert-bot-2"}]
# (dir absolute or relative to the primary bot dir). Each instance
# has its own token.txt, config.json and data/state.json.

def _instance(name, directory):
    directory = os.path.normpath(directory)
    return {
        "name": name,
        "dir": directory,
        "token_path": os.path.join(directory, "token.txt"),
        "config_path": os.path.join(directory, "config.json"),
        "state_path": os.path.join(directory, "data", "state.json"),
    }


def instances(cfg=None):
    """[primary, *extras] instance dicts (see _instance)."""
    result = [_instance("primary", BOT_DIR)]
    if cfg is None:
        try:
            cfg = load_config(CONFIG_PATH)
        except Exception:
            cfg = {}
    for extra in cfg.get("extra_instances") or []:
        if not isinstance(extra, dict) or not extra.get("dir"):
            continue
        directory = str(extra["dir"])
        if not os.path.isabs(directory):
            directory = os.path.join(BOT_DIR, directory)
        result.append(_instance(str(extra.get("name") or "extra"),
                                directory))
    return result


def fresh_for(instance):
    """Fresh (config, state) for one instance."""
    return (load_config(instance["config_path"]),
            load_state(instance["state_path"]))


def send_pnl_card_photo(instance, cfg, state, uid, trade):
    """Auto-send the PnL card after a full close via the mini-app.

    Uses the matched instance's own bot token, so the card arrives
    from the bot whose portfolio just closed. Partial sells get no
    card; on a notify_admin=false instance the admin gets none.
    Best-effort: any failure returns False, never breaks the sell.
    """
    try:
        if not trade or trade.get("reason") == "manual_partial":
            return False
        pf = get_user_portfolio(state, uid, cfg)
        if any(p.get("mint") == trade.get("mint")
               for p in pf.get("positions", []) or []):
            return False  # position still open -> partial
        admin_id = str(cfg.get("admin_user_id") or MORI_USER_ID)
        if str(uid) == admin_id and not cfg.get("notify_admin", True):
            return False
        token = load_token(instance["token_path"])
        if not token:
            return False
        lang = "fa"
        if get_user_language is not None:
            lang = ("fa" if str(uid) == admin_id
                    else get_user_language(state, uid))
        if _t is not None:
            caption = _t(lang, "pnlcard_caption",
                         symbol=trade.get("symbol"),
                         pnl=float(trade.get("pnl_usd") or 0),
                         pct=float(trade.get("pnl_pct") or 0))
        else:
            caption = f"{trade.get('symbol')} Memeify · virtual/paper"
        png = pnl_card.render_pnl_card(trade)
        boundary = "----memeify-pnl-card"
        body = b""
        for name, value in (("chat_id", str(uid)),
                            ("caption", caption)):
            body += (f"--{boundary}\r\n"
                     f'Content-Disposition: form-data; name="{name}"'
                     f"\r\n\r\n{value}\r\n").encode("utf-8")
        body += (f"--{boundary}\r\n"
                 'Content-Disposition: form-data; name="photo"; '
                 'filename="pnl-card.png"\r\n'
                 "Content-Type: image/png\r\n\r\n").encode("utf-8")
        body += png + f"\r\n--{boundary}--\r\n".encode("utf-8")
        req = urllib.request.Request(
            f"https://api.telegram.org/bot{token}/sendPhoto", data=body,
            headers={"Content-Type":
                     f"multipart/form-data; boundary={boundary}"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            return bool(json.load(resp).get("ok"))
    except Exception:
        return False


def auth_instance(init_data, cfg=None):
    """(user_id, instance) for initData valid under ANY instance
    token, else (None, None). The matched instance decides whose
    state authenticated endpoints read/write."""
    for instance in instances(cfg):
        uid = init_data_user_id(init_data,
                                load_token(instance["token_path"]))
        if uid is not None:
            return uid, instance
    return None, None


def live_prices(cfg, mints):
    """One batched DexScreener call per 30 mints -> {mint: price_usd}.

    Same best-pair logic as paper.run_cycle (best Solana pair per mint).
    Never raises: on failure returns {} and the caller uses entry prices.
    """
    mints = list(dict.fromkeys(m for m in mints if m))
    major_prices = majors.prices_for_mints(mints)
    mints = [m for m in mints if not majors.symbol_of_mint(m)]
    if not mints:
        return major_prices
    try:
        client = LiveClient(cfg)
        prices = {}
        for i in range(0, len(mints), 30):
            grouped = {}
            for pair in client.token_pairs_multi(mints[i:i + 30]):
                base = (pair.get("baseToken") or {}).get("address")
                if base:
                    grouped.setdefault(base, []).append(pair)
            for mint, pairs in grouped.items():
                chain = chain_of_address(mint) or "solana"
                best = (best_solana_pair(pairs) if chain == "solana"
                        else best_pair_for_chain(pairs, "bsc"))
                if best and best.get("priceUsd"):
                    try:
                        prices[mint] = float(best["priceUsd"])
                    except (TypeError, ValueError):
                        pass
        prices.update(major_prices)
        return prices
    except Exception:
        return major_prices


def live_pairs(cfg, mints):
    """One batched DexScreener call per 30 mints -> {mint: best pair}.

    Used by /api/movers (needs price changes / volume / liquidity).
    Never raises: on failure returns {}.
    """
    mints = [m for m in dict.fromkeys(m for m in mints if m)
             if not majors.symbol_of_mint(m)]
    if not mints:
        return {}
    try:
        client = LiveClient(cfg)
        out = {}
        for i in range(0, len(mints), 30):
            grouped = {}
            for pair in client.token_pairs_multi(mints[i:i + 30]):
                base = (pair.get("baseToken") or {}).get("address")
                if base:
                    grouped.setdefault(base, []).append(pair)
            for mint, pairs in grouped.items():
                chain = chain_of_address(mint) or "solana"
                best = (best_solana_pair(pairs) if chain == "solana"
                        else best_pair_for_chain(pairs, "bsc"))
                if best:
                    out[mint] = best
        return out
    except Exception:
        return {}


# ------------------------------------------------- Itachi-style helpers ----

def equity_points(cfg, state, prices=None):
    """Equity history for the chart: start + one point per closed trade.

    Points are {"t": ISO time, "equity": float}. The first point is the
    starting balance at the first trade's open time (or now when there
    are no trades yet); each close adds that trade's P&L. The last
    point is the CURRENT equity (live prices for open positions).
    Pure function — unit-tested, no I/O.
    """
    prices = prices or {}
    trades = sorted(state.get("trades", []), key=lambda t: t.get("closed_at") or "")
    start = float(cfg.get("paper", {}).get("starting_balance_usd", 110.0))
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    if not trades:
        engine = PaperEngine(cfg, state)
        return [{"t": now_iso, "equity": round(engine.stats(prices)["equity_usd"], 2)}]
    first_open = trades[0].get("opened_at") or trades[0].get("closed_at") or now_iso
    points = [{"t": first_open, "equity": round(start, 2)}]
    equity = start
    for t in trades:
        equity += float(t.get("pnl_usd", 0) or 0)
        points.append({"t": t.get("closed_at") or now_iso, "equity": round(equity, 2)})
    engine = PaperEngine(cfg, state)
    current = engine.stats(prices)["equity_usd"]
    if points[-1]["t"] != now_iso:
        points.append({"t": now_iso, "equity": round(current, 2)})
    else:
        points[-1]["equity"] = round(current, 2)
    return points


def rules_list(cfg):
    """Current bot rules, straight from config.json (no invented values).

    Memeify has no single score threshold — a buy needs ALL enabled
    filters to pass — so the first row says that honestly.
    Returns [{"label": ..., "value": ...}] in display order.
    """
    f = cfg.get("filters", {})
    p = cfg.get("paper", {})
    sc = cfg.get("scanner", {})
    return [
        {"label": "شرط خرید", "value": "گذشتن از همه‌ی فیلترها"},
        {"label": "حد ضرر", "value": f"{float(p.get('stop_loss_pct', -8.0)):.0f}٪"},
        {"label": "حد سود", "value": f"+{float(p.get('take_profit_pct', 50.0)):.0f}٪"},
        {"label": "حجم هر معامله", "value": f"${float(p.get('trade_size_usd', 10.0)):,.2f}"},
        {"label": "حداکثر زمان نگهداری", "value": f"{int(p.get('max_hold_minutes', 60))} دقیقه"},
        {"label": "حداقل نقدینگی توکن", "value": f"${float(f.get('min_liquidity_usd', 5000.0)):,.0f}"},
        {"label": "فاصله اسکن بازار", "value": f"{int(sc.get('poll_seconds', 60))} ثانیه"},
    ]


def activity_events(state, log_lines=None):
    """Merge the activity feed, newest first (pure function).

    Sources: per-cycle SCAN events (state["recent_activity"]), radar
    scorings (state["recent_scores"] -> SCORE ... lines), paper buys
    (state["recent_alerts"]) and sells (state["trades"]), plus raw
    bot.log tail lines (no timestamp -> listed last).
    Each event: {"time": ISO or None, "tag": ..., "text": ...}.
    """
    events = []
    for ev in state.get("recent_activity", []):
        events.append({"time": ev.get("time"), "tag": ev.get("tag", "اسکن"),
                       "text": ev.get("text", "")})
    for s in state.get("recent_scores", []):
        verdict = "خرید" if s.get("passed") else "رد شد"
        events.append({"time": s.get("time"), "tag": "امتیاز",
                       "text": f"SCORE {s.get('symbol') or '?'} total {s.get('score')} -> {verdict}"})
    for a in state.get("recent_alerts", []):
        events.append({"time": a.get("time"), "tag": "خرید",
                       "text": f"BUY {a.get('symbol') or '?'} — radar {a.get('radar_score')}/100 @ {a.get('price_usd')}"})
    reason_fa = {"stop_loss": "حد ضرر", "take_profit": "حد سود", "max_hold": "پایان زمان"}
    for t in state.get("trades", []):
        pnl = float(t.get("pnl_usd", 0))
        sign = "+" if pnl >= 0 else "−"
        events.append({"time": t.get("closed_at"), "tag": "فروش",
                       "text": f"SELL {t.get('symbol') or '?'} {sign}${abs(pnl):.2f} "
                               f"({float(t.get('pnl_pct', 0)):+.1f}%) — {reason_fa.get(t.get('reason'), t.get('reason', ''))}"})
    for line in (log_lines or [])[-5:]:
        line = (line or "").strip()
        if line:
            events.append({"time": None, "tag": "لاگ", "text": line})
    dated = [e for e in events if e.get("time")]
    undated = [e for e in events if not e.get("time")]
    dated.sort(key=lambda e: e["time"], reverse=True)
    return (dated + undated)[:25]


def read_bot_log_tail(path=BOT_LOG_PATH, limit=200):
    """Last ``limit`` lines of the bot log (read-only, never raises)."""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
        return lines[-limit:]
    except (FileNotFoundError, OSError):
        return []


def validate_init_data(init_data, token):
    """Validate Telegram WebApp initData (Telegram's documented scheme).

    secret = HMAC_SHA256(key=b"WebAppData", msg=bot token)
    data_check_string = "\\n".join(sorted "k=v" pairs except "hash")
    hash = hex HMAC_SHA256(key=secret, msg=data_check_string)
    Returns True only on an exact constant-time match.
    """
    if not init_data or not token:
        return False
    try:
        pairs = urllib.parse.parse_qsl(init_data, keep_blank_values=True)
    except Exception:
        return False
    data = dict(pairs)
    received = data.pop("hash", None)
    if not received:
        return False
    check_string = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
    secret = hmac.new(b"WebAppData", token.encode("utf-8"), hashlib.sha256).digest()
    expected = hmac.new(secret, check_string.encode("utf-8"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, received)


def init_data_user_id(init_data, token):
    """Telegram user id from validated initData, or None.

    Returns None when the hash is invalid OR the payload has no user
    id — callers treat None as "unauthenticated" (401). Never raises.
    """
    if not validate_init_data(init_data, token):
        return None
    try:
        pairs = urllib.parse.parse_qsl(init_data, keep_blank_values=True)
        user = json.loads(dict(pairs).get("user", "") or "{}")
        uid = int(user.get("id"))
    except (ValueError, TypeError, AttributeError):
        return None
    return uid if uid > 0 else None


def portfolio_view(cfg, pf, prices=None, enrichment=None):
    """One user's portfolio as the /api/me + /api/status payload pieces.

    Pure function: {"stats", "positions" (enriched with live price and
    floating P&L), "trades" (newest first)}.
    """
    prices = prices or {}
    enrichment = enrichment or {}
    engine = PaperEngine(cfg, pf)
    stats = engine.stats(prices)
    positions = []
    for pos in pf.get("positions", []):
        cur = prices.get(pos["mint"], pos["entry_price"])
        pnl = pos["amount"] * cur - pos["size_usd"]
        pnl_pct = (pnl / pos["size_usd"] * 100.0) if pos["size_usd"] else 0.0
        positions.append({
            **pos,
            "sl_pct": pos.get("sl_pct"),
            "tp_pct": pos.get("tp_pct"),
            "trailing_pct": pos.get("trailing_pct"),
            "icon_url": pos.get("icon_url") or (enrichment.get(pos.get("mint")) or {}).get("icon_url"),
            "boosted": bool(pos.get("boosted") or (enrichment.get(pos.get("mint")) or {}).get("boosted")),
            "current_price_usd": cur,
            "current_price": _fmt_price(cur),
            "pnl_usd": round(pnl, 4),
            "pnl_pct": round(pnl_pct, 2),
        })
    trades = []
    for tr in reversed(pf.get("trades", [])):
        rec = dict(tr)  # copy: never mutate stored state
        enr = enrichment.get(rec.get("mint")) or {}
        if not rec.get("icon_url") and enr.get("icon_url"):
            rec["icon_url"] = enr["icon_url"]
        if enr.get("boosted"):
            rec["boosted"] = True
        trades.append(rec)
    return {"stats": stats, "positions": positions, "trades": trades}


def topup_info(pf):
    """Top-up caps state for one user's portfolio (pure function)."""
    today = time.strftime("%Y-%m-%d", time.gmtime())
    rec = pf.get("topup") or {"date": None, "amount_usd": 0.0}
    used = float(rec.get("amount_usd") or 0.0) if rec.get("date") == today else 0.0
    balance = float(pf.get("balance_usd") or 0.0)
    return {
        "balance_usd": round(balance, 2),
        "today_used_usd": round(used, 2),
        "today_remaining_usd": round(max(0.0, 100.0 - used), 2),
        "max_per_use_usd": 100.0,
        "max_per_day_usd": 100.0,
        "max_balance_usd": 1000.0,
    }


# ------------------------------------------- orders / rules / token ----
# Limit orders, price alerts and per-user settings live in orders.py
# (another workstream); per-position SL/TP/trailing in paper.py. Both are
# reached through module attributes so tests can inject fakes and so the
# panel still boots if orders.py has not landed yet (mutating endpoints
# then answer 501 instead of crashing).

def _orders_fn(name):
    return getattr(orders_mod, name, None) if orders_mod is not None else None


def list_limit_orders(pf):
    fn = _orders_fn("list_limit_orders")
    if fn is None:
        return list((pf or {}).get("limit_orders") or [])
    try:
        return list(fn(pf) or [])
    except Exception:
        return []


def list_price_alerts(pf):
    fn = _orders_fn("list_price_alerts")
    if fn is None:
        return list((pf or {}).get("price_alerts") or [])
    try:
        return list(fn(pf) or [])
    except Exception:
        return []


def user_settings(pf):
    fn = _orders_fn("get_settings")
    if fn is None:
        return dict((pf or {}).get("settings") or {})
    try:
        return dict(fn(pf) or {})
    except Exception:
        return {}


def _num(value):
    """Finite float from a JSON value, or None (bools/strings rejected
    only when non-numeric; numeric strings are accepted)."""
    if isinstance(value, bool) or value is None:
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def _rule_kwargs(body):
    """(kwargs, error) for optional sl_pct/tp_pct/trailing_pct in a body.

    Only keys actually present (and not null/"") are forwarded, so
    paper.set_position_rules / manual_buy keep their "None = unchanged /
    default" semantics. Range validation is the engine's job.
    """
    kwargs = {}
    for key in ("sl_pct", "tp_pct", "trailing_pct"):
        if key not in (body or {}):
            continue
        raw = body.get(key)
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            continue
        value = _num(raw)
        if value is None:
            return None, f"{key} باید عدد باشد"
        kwargs[key] = value
    return kwargs, None


def resolve_symbol(state, pf, mint):
    """Best-known symbol for a mint from local state, else None."""
    pools = []
    if pf:
        pools += [pf.get("positions") or [], pf.get("trades") or []]
    pools += [(state or {}).get("recent_scores") or [],
              (state or {}).get("recent_alerts") or []]
    for pool in pools:
        for item in reversed(list(pool)):
            if item.get("mint") == mint and item.get("symbol"):
                return item["symbol"]
    return None


def _symbol_and_price(cfg, state, pf, mint, quote_fn=None):
    """(symbol, live_price_or_None, error_or_None).

    Symbol comes from local state when known; the live quote is fetched
    only when the symbol is unknown or the caller needs the price (the
    caller passes quote_fn=None + needs_price via _quote below)."""
    symbol = resolve_symbol(state, pf, mint)
    if symbol:
        return symbol, None, None
    quote_fn = quote_fn or fetch_live_quote
    quote, err = quote_fn(cfg, mint)
    if err or not quote:
        return "?", None, err
    return quote.get("symbol") or "?", _num(quote.get("price_usd")), None


def stored_radar(state, mint):
    """Latest stored radar scoring for a mint as a dict, or None."""
    for item in reversed((state or {}).get("recent_scores") or []):
        if item.get("mint") == mint and item.get("score") is not None:
            return {"score": item.get("score"),
                    "max_score": item.get("max_score", 100),
                    "components": item.get("components") or [],
                    "passed": item.get("passed"),
                    "band_fa": item.get("band_fa"),
                    "source": "stored"}
    score = lookup_radar(state, mint)
    if score is not None:
        return {"score": score, "max_score": 100, "components": [],
                "source": "stored"}
    return None


def _valid_trade_mint(mint):
    mint = (mint or "").strip()
    if BASE58_RE.match(mint):
        return mint
    sym = majors.symbol_of_mint(mint) or (
        mint.upper() if majors.is_major_symbol(mint) else None)
    return majors.mint_of(sym) if sym else None


def majors_meta(symbol, tick=None):
    """Chart/token header meta for a major coin (Binance ticker)."""
    tick = tick or {}
    return {"mint": majors.mint_of(symbol), "name": majors.NAMES[symbol],
            "symbol": symbol, "chain": "majors", "is_major": True,
            "price_usd": tick.get("price"),
            "change_h24": tick.get("change24h_pct"),
            "change24h_pct": tick.get("change24h_pct"),
            "volume_h24_usd": tick.get("volume_usd"),
            "high_h24": tick.get("high24h"), "low_h24": tick.get("low24h"),
            "icon_url": "/static/coins/%s.png" % symbol.lower(),
            "radar_score": None}


def token_payload(cfg, state, mint, uid=None, client=None, radar=None,
                  dex_fetch=None, now=None, chain=None):
    """(http_status, payload) for GET /api/token. Testable with fakes.

    Public without auth: meta + radar, with every my_* field null.
    With a valid uid the caller's own position/trades/orders/alerts for
    this mint are included. ``radar`` may be a fresh score_mint() dict;
    an error dict (or None) falls back to the latest stored scoring.
    "profile"/"orders" enrichment: state records first; DexScreener is
    only fetched when ``dex_fetch`` is supplied (the handler passes the
    real fetcher), so direct callers/tests never hit the network.
    """
    mint = (mint or "").strip()
    _sym = majors.symbol_of_mint(mint) or (
        mint.upper() if majors.is_major_symbol(mint) else None)
    if _sym:
        mint = majors.mint_of(_sym)
        tick = majors.fetch_tickers().get(_sym) or {}
        meta = majors_meta(_sym, tick)
        payload = {"ok": True, "meta": meta, "radar": None,
                   "profile": {}, "orders": None,
                   "authenticated": uid is not None,
                   "my_position": None, "my_trades": None,
                   "my_limit_orders": None, "my_price_alerts": None}
        if uid is not None:
            pf = get_user_portfolio(state, uid, cfg)
            prices = {mint: meta["price_usd"]} if meta.get("price_usd") else {}
            view = portfolio_view(cfg, pf, prices, enrichment_by_mint(state))
            for pos in view["positions"]:
                if pos.get("mint") == mint:
                    payload["my_position"] = pos
                    break
            payload["my_trades"] = [t for t in view["trades"]
                                    if t.get("mint") == mint]
            payload["my_limit_orders"] = [o for o in list_limit_orders(pf)
                                          if o.get("mint") == mint]
            payload["my_price_alerts"] = [a for a in list_price_alerts(pf)
                                          if a.get("mint") == mint]
        return 200, payload
    chain = chain or chain_of_address(mint)
    if chain not in ("solana", "bsc") or chain_of_address(mint) != chain:
        return 400, {"ok": False, "error": "invalid_mint"}
    client = client or LiveClient(cfg)
    try:
        pairs = client.token_pairs(mint)
    except Exception:
        return 502, {"ok": False, "error": "upstream"}
    pair = (best_solana_pair(pairs) if chain == "solana"
            else best_pair_for_chain(pairs, "bsc"))
    if not pair or not pair.get("pairAddress"):
        return 404, {"ok": False, "error": "no_pair"}
    meta = chart_meta(pair, mint)
    meta["chain"] = chain
    if chain == "bsc" and (not radar or radar.get("error")):
        radar = bsc_scanner.score_bsc_token(pair)
    if not radar or radar.get("error"):
        radar = stored_radar(state, mint)
    meta["radar_score"] = (radar or {}).get("score")
    payload = {"ok": True, "meta": meta, "radar": radar,
               "profile": token_profile(state, mint, fetch_json=dex_fetch,
                                        now=now),
               "orders": token_orders(mint, fetch_json=dex_fetch, now=now),
               "authenticated": uid is not None,
               "my_position": None, "my_trades": None,
               "my_limit_orders": None, "my_price_alerts": None}
    if uid is not None:
        pf = get_user_portfolio(state, uid, cfg)
        prices = {}
        if meta.get("price_usd"):
            prices[mint] = meta["price_usd"]
        view = portfolio_view(cfg, pf, prices, enrichment_by_mint(state))
        for pos in view["positions"]:
            if pos.get("mint") == mint:
                payload["my_position"] = pos
                break
        payload["my_trades"] = [t for t in view["trades"]
                                if t.get("mint") == mint]
        payload["my_limit_orders"] = [o for o in list_limit_orders(pf)
                                      if o.get("mint") == mint]
        payload["my_price_alerts"] = [a for a in list_price_alerts(pf)
                                      if a.get("mint") == mint]
    return 200, payload


def position_rules_payload(cfg, state, uid, body, set_rules_fn=None):
    """(status, payload) for POST /api/position-rules (mutates pf)."""
    body = body or {}
    mint = _valid_trade_mint(body.get("mint"))
    if not mint:
        return 400, {"ok": False, "error": "آدرس mint معتبر نیست"}
    kwargs, err = _rule_kwargs(body)
    if err:
        return 400, {"ok": False, "error": err}
    if not kwargs:
        return 400, {"ok": False,
                     "error": "حداقل یکی از sl_pct/tp_pct/trailing_pct را بده"}
    fn = set_rules_fn or getattr(paper_mod, "set_position_rules", None)
    if fn is None:
        return 501, {"ok": False, "error": "position rules engine unavailable"}
    pf = get_user_portfolio(state, uid, cfg)
    pos, err = fn(cfg, pf, mint, **kwargs)
    if err:
        return 400, {"ok": False, "error": err}
    return 200, {"ok": True, "position": pos}


def limit_order_create_payload(cfg, state, uid, body, add_fn=None,
                               quote_fn=None):
    """(status, payload) for POST /api/limit-orders (mutates pf)."""
    body = body or {}
    mint = _valid_trade_mint(body.get("mint"))
    if not mint:
        return 400, {"ok": False, "error": "آدرس mint معتبر نیست"}
    side = (body.get("side") or "").strip().lower()
    if side not in ("buy", "sell"):
        return 400, {"ok": False, "error": 'side must be "buy" or "sell"'}
    usd = _num(body.get("usd"))
    trigger = _num(body.get("trigger_price"))
    if usd is None or usd <= 0:
        return 400, {"ok": False, "error": "مبلغ (usd) باید عدد بزرگ‌تر از صفر باشد"}
    if trigger is None or trigger <= 0:
        return 400, {"ok": False, "error": "قیمت تریگر باید عدد بزرگ‌تر از صفر باشد"}
    ttl = body.get("ttl_hours")
    if ttl is not None:
        ttl = _num(ttl)
        if ttl is None or ttl <= 0:
            return 400, {"ok": False, "error": "ttl_hours باید عدد بزرگ‌تر از صفر باشد"}
    fn = add_fn or _orders_fn("add_limit_order")
    if fn is None:
        return 501, {"ok": False, "error": "limit orders engine unavailable"}
    pf = get_user_portfolio(state, uid, cfg)
    symbol, _price, _err = _symbol_and_price(cfg, state, pf, mint, quote_fn)
    kwargs = {"ttl_hours": ttl} if ttl is not None else {}
    order, err = fn(cfg, pf, mint, symbol, side, usd, trigger, **kwargs)
    if err:
        return 400, {"ok": False, "error": err}
    return 200, {"ok": True, "order": order,
                 "orders": list_limit_orders(pf)}


def limit_order_cancel_payload(cfg, state, uid, body, cancel_fn=None):
    body = body or {}
    oid = body.get("id")
    if oid is None or (isinstance(oid, str) and not oid.strip()):
        return 400, {"ok": False, "error": "id سفارش را بده"}
    fn = cancel_fn or _orders_fn("cancel_limit_order")
    if fn is None:
        return 501, {"ok": False, "error": "limit orders engine unavailable"}
    pf = get_user_portfolio(state, uid, cfg)
    if not fn(pf, oid):
        return 404, {"ok": False, "error": "سفارش پیدا نشد"}
    return 200, {"ok": True, "orders": list_limit_orders(pf)}


_DIRECTION_ALIASES = {"above": "above", "up": "above", ">=": "above",
                      "below": "below", "down": "below", "<=": "below"}


def price_alert_create_payload(cfg, state, uid, body, add_fn=None,
                               quote_fn=None):
    """(status, payload) for POST /api/price-alerts (mutates pf).

    direction may be omitted: it is derived from the live price
    (target above current -> "above", otherwise "below")."""
    body = body or {}
    mint = _valid_trade_mint(body.get("mint"))
    if not mint:
        return 400, {"ok": False, "error": "آدرس mint معتبر نیست"}
    target = _num(body.get("target_price"))
    if target is None or target <= 0:
        return 400, {"ok": False, "error": "قیمت هدف باید عدد بزرگ‌تر از صفر باشد"}
    raw_dir = (body.get("direction") or "").strip().lower() \
        if isinstance(body.get("direction"), str) else body.get("direction")
    direction = _DIRECTION_ALIASES.get(raw_dir) if raw_dir else None
    if raw_dir and direction is None:
        return 400, {"ok": False,
                     "error": 'direction must be "above" or "below"'}
    fn = add_fn or _orders_fn("add_price_alert")
    if fn is None:
        return 501, {"ok": False, "error": "price alerts engine unavailable"}
    pf = get_user_portfolio(state, uid, cfg)
    symbol = resolve_symbol(state, pf, mint)
    if direction is None or not symbol:
        quote_fn = quote_fn or fetch_live_quote
        quote, qerr = quote_fn(cfg, mint)
        if qerr or not quote:
            if direction is None:
                return 502, {"ok": False,
                             "error": qerr or "قیمت زنده برای این کوین نیست"}
        else:
            symbol = symbol or quote.get("symbol") or "?"
            if direction is None:
                current = _num(quote.get("price_usd"))
                if current is None or current <= 0:
                    return 502, {"ok": False,
                                 "error": "قیمت زنده برای این کوین نیست"}
                direction = "above" if target > current else "below"
    alert, err = fn(cfg, pf, mint, symbol or "?", target, direction)
    if err:
        return 400, {"ok": False, "error": err}
    return 200, {"ok": True, "alert": alert,
                 "alerts": list_price_alerts(pf)}


def price_alert_delete_payload(cfg, state, uid, body, delete_fn=None):
    body = body or {}
    aid = body.get("id")
    if aid is None or (isinstance(aid, str) and not aid.strip()):
        return 400, {"ok": False, "error": "id هشدار را بده"}
    fn = delete_fn or _orders_fn("delete_price_alert")
    if fn is None:
        return 501, {"ok": False, "error": "price alerts engine unavailable"}
    pf = get_user_portfolio(state, uid, cfg)
    if not fn(pf, aid):
        return 404, {"ok": False, "error": "هشدار پیدا نشد"}
    return 200, {"ok": True, "alerts": list_price_alerts(pf)}


# ------------------------------------------- DexScreener enrichment ----
# Trending metas, token profiles/boosts and paid orders come from
# DexScreener's public API (60 req/min), so every upstream response is
# cached server-side and every failure is soft (empty metas / empty
# profile / orders=None) — enrichment must never break the panel.
# Candidate/alert records in state may already carry enrichment fields
# (icon_url, header_url, description, links, has_profile, boosted,
# boost_total) written by the scanner; those are read defensively with
# .get and win over a network fetch. Old records simply lack them.

DEX_BASE = "https://api.dexscreener.com"
METAS_TTL = 120.0
PROFILES_TTL = 120.0
BOOSTS_TTL = 120.0
ORDERS_TTL = 300.0
METAS_TOP = 8
_dex_cache = {}  # key -> (fetched_at_epoch, payload)
_dex_lock = threading.Lock()

ENRICHMENT_KEYS = ("icon_url", "header_url", "description", "links",
                   "has_profile", "boosted", "boost_total")


def _dex_fetch_json(url, timeout=10):
    req = urllib.request.Request(url, headers={
        "User-Agent": "memeify-panel/1.0",
        "Accept": "application/json",
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def _dex_cached(key, url, ttl, fetch_json=None, now=None):
    """Cached DexScreener GET. Returns the payload, a stale cached copy
    on upstream failure, or None when there is nothing to serve."""
    fetch_json = fetch_json or _dex_fetch_json
    now = time.time() if now is None else now
    with _dex_lock:
        cached = _dex_cache.get(key)
    if cached and now - cached[0] < ttl:
        return cached[1]
    try:
        payload = fetch_json(url, 10)
    except Exception:
        return cached[1] if cached else None
    with _dex_lock:
        _dex_cache[key] = (now, payload)
    return payload


def parse_metas(payload, top=METAS_TOP):
    """DexScreener trending-metas payload -> compact rows (pure).

    marketCapChange values are fractions (0.098 = +9.8%) and are
    converted to percent here. Malformed rows are dropped.
    """
    rows = []
    if not isinstance(payload, list):
        return rows
    for item in payload:
        if not isinstance(item, dict) or not item.get("name"):
            continue
        icon = item.get("icon") if isinstance(item.get("icon"), dict) else {}
        emoji = icon.get("value") if icon.get("type") == "emoji" else None
        change = item.get("marketCapChange")
        frac = _num(change.get("h24")) if isinstance(change, dict) else None
        volume = item.get("volume")
        if isinstance(volume, dict):
            volume = volume.get("h24")
        count = _num(item.get("tokenCount"))
        rows.append({
            "name": str(item["name"]),
            "emoji": str(emoji) if emoji else "",
            "market_cap": _num(item.get("marketCap")),
            "market_cap_change_h24_pct": (round(frac * 100.0, 2)
                                          if frac is not None else None),
            "token_count": int(count) if count is not None else None,
            "volume": _num(volume),
        })
        if len(rows) >= top:
            break
    return rows


def metas_payload(fetch_json=None, now=None):
    """{"ok": True, "metas": [...]} for GET /api/metas (fail-soft)."""
    payload = _dex_cached("metas", f"{DEX_BASE}/metas/trending/v1",
                          METAS_TTL, fetch_json=fetch_json, now=now)
    return {"ok": True, "metas": parse_metas(payload)}


def _safe_url(value):
    """Only http(s) URLs are ever handed to the browser as img/href."""
    if isinstance(value, str) and value.startswith(("https://", "http://")):
        return value
    return None


def _clean_links(links):
    out = []
    for link in links or []:
        if not isinstance(link, dict):
            continue
        url = _safe_url(link.get("url"))
        if not url:
            continue
        out.append({"type": str(link.get("type") or link.get("label") or ""),
                    "url": url})
        if len(out) >= 8:
            break
    return out


def empty_profile():
    return {"icon_url": None, "header_url": None, "description": None,
            "links": [], "has_profile": False, "boosted": False,
            "boost_total": None}


def _profile_from_fields(icon, header, description, links,
                         has_profile, boosted, boost_total):
    links = _clean_links(links)
    icon, header = _safe_url(icon), _safe_url(header)
    description = description.strip() if isinstance(description, str) \
        and description.strip() else None
    if has_profile is None:
        has_profile = bool(icon or header or description or links)
    total = _num(boost_total)
    return {"icon_url": icon, "header_url": header,
            "description": description, "links": links,
            "has_profile": bool(has_profile), "boosted": bool(boosted),
            "boost_total": total}


def state_profile(state, mint):
    """Enrichment profile from state records for a mint, or None when
    no record carries any enrichment field (old records). Newest
    records win per-field."""
    pools = [(state or {}).get("recent_scores") or [],
             (state or {}).get("recent_alerts") or [],
             (state or {}).get("candidates") or []]
    merged, found = {}, False
    for pool in pools:
        for rec in reversed(list(pool)):
            if not isinstance(rec, dict) or rec.get("mint") != mint:
                continue
            for key in ENRICHMENT_KEYS:
                if key in rec and key not in merged \
                        and rec.get(key) not in (None, "", []):
                    merged[key] = rec[key]
                    found = True
    if not found:
        return None
    return _profile_from_fields(
        merged.get("icon_url"), merged.get("header_url"),
        merged.get("description"), merged.get("links"),
        merged.get("has_profile"), merged.get("boosted"),
        merged.get("boost_total"))


def enrichment_by_mint(state):
    """{mint: {"icon_url", "boosted", "boost_total"}} from state
    records — used to decorate mover/watchlist rows."""
    out = {}
    pools = [(state or {}).get("recent_scores") or [],
             (state or {}).get("recent_alerts") or [],
             (state or {}).get("candidates") or []]
    for pool in pools:
        for rec in pool:  # oldest first so newest overwrites
            if not isinstance(rec, dict) or not rec.get("mint"):
                continue
            if not any(k in rec for k in ENRICHMENT_KEYS):
                continue
            entry = out.setdefault(rec["mint"], {"icon_url": None,
                                                 "boosted": False,
                                                 "boost_total": None})
            if _safe_url(rec.get("icon_url")):
                entry["icon_url"] = rec["icon_url"]
            if rec.get("boosted"):
                entry["boosted"] = True
            if _num(rec.get("boost_total")) is not None:
                entry["boost_total"] = _num(rec.get("boost_total"))
    return out


def _match_dex_record(payload, mint):
    """First Solana record for mint in a DexScreener list payload."""
    if not isinstance(payload, list):
        return None
    for rec in payload:
        if not isinstance(rec, dict):
            continue
        if rec.get("tokenAddress") != mint:
            continue
        if rec.get("chainId") not in (None, "solana"):
            continue
        return rec
    return None


def fetch_profile(mint, fetch_json=None, now=None):
    """Profile from DexScreener token-profiles/latest + token-boosts/top
    (both cached ~120s). Always returns the full profile shape."""
    profiles = _dex_cached("profiles",
                           f"{DEX_BASE}/token-profiles/latest/v1",
                           PROFILES_TTL, fetch_json=fetch_json, now=now)
    boosts = _dex_cached("boosts", f"{DEX_BASE}/token-boosts/top/v1",
                         BOOSTS_TTL, fetch_json=fetch_json, now=now)
    prof = _match_dex_record(profiles, mint)
    boost = _match_dex_record(boosts, mint)
    base = prof or boost or {}
    total = None
    if boost:
        total = boost.get("totalAmount", boost.get("amount"))
    return _profile_from_fields(
        base.get("icon"), base.get("header"), base.get("description"),
        base.get("links"), True if prof else None,
        boost is not None, total)


def token_profile(state, mint, fetch_json=None, now=None):
    """State enrichment when present; else a DexScreener fetch when a
    fetcher is supplied; else the empty profile (no network)."""
    from_state = state_profile(state, mint)
    if from_state is not None:
        return from_state
    if fetch_json is None:
        return empty_profile()
    return fetch_profile(mint, fetch_json=fetch_json, now=now)


def parse_orders(payload):
    """DexScreener orders payload -> counts, or None when malformed."""
    if not isinstance(payload, dict):
        return None
    orders = payload.get("orders")
    boosts = payload.get("boosts")
    return {"orders_count": len(orders) if isinstance(orders, list) else 0,
            "boosts_count": len(boosts) if isinstance(boosts, list) else 0}


def token_orders(mint, fetch_json=None, now=None):
    """Paid orders/boosts counts for a mint (cached per mint ~300s).
    None when no fetcher is supplied or the upstream fails."""
    if fetch_json is None:
        return None
    payload = _dex_cached(f"orders:{mint}",
                          f"{DEX_BASE}/orders/v1/solana/{mint}",
                          ORDERS_TTL, fetch_json=fetch_json, now=now)
    return parse_orders(payload)


# ------------------------------------------------------- chart (OHLCV) ----
# Candles come from GeckoTerminal's free public API (no key; verified
# from SG 2026-12-11 for minute/hour/day aggregates on both liquid and
# pump.fun pools). The pool address is resolved per mint through
# DexScreener (best_solana_pair). GeckoTerminal rate-limits hard
# (HTTP 429 after a handful of rapid calls), so upstream responses are
# cached ~30s per (pool, timeframe) and a stale cache is served rather
# than an error when the limit is hit.

CHART_TFS = {
    "1m": ("minute", 1),
    "5m": ("minute", 5),
    "15m": ("minute", 15),
    "1h": ("hour", 1),
    "4h": ("hour", 4),
    "1d": ("day", 1),
}
CHART_CANDLE_LIMIT = 300
CHART_CACHE_TTL = 30.0
GECKOTERMINAL_BASE = "https://api.geckoterminal.com/api/v2"
_chart_cache = {}  # (pool, tf) -> (fetched_at_epoch, candles)
_chart_lock = threading.Lock()


def parse_ohlcv(payload):
    """GeckoTerminal OHLCV payload -> [{t,o,h,l,c,v}] oldest first.

    Pure function. Malformed rows are dropped, never raised on.
    """
    rows = (((payload or {}).get("data") or {}).get("attributes") or {}).get(
        "ohlcv_list") or []
    candles = []
    for row in rows:
        try:
            t, o, h, l, c, v = row[:6]
            candle = {"t": int(t), "o": float(o), "h": float(h),
                      "l": float(l), "c": float(c), "v": float(v)}
        except (TypeError, ValueError, IndexError):
            continue
        if candle["t"] <= 0 or candle["c"] <= 0:
            continue
        candles.append(candle)
    candles.sort(key=lambda x: x["t"])
    # De-dupe by timestamp (keep the last row for a bucket).
    deduped = {}
    for candle in candles:
        deduped[candle["t"]] = candle
    return [deduped[t] for t in sorted(deduped)]


def _gt_fetch_json(url, timeout):
    req = urllib.request.Request(url, headers={
        "User-Agent": "memeify-panel/1.0",
        "Accept": "application/json",
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def fetch_candles(pool, tf, timeout=15, fetch_json=None, now=None,
                  network="solana"):
    """Candles for (pool, tf) with a ~30s cache.

    Returns (candles, error_code). error_code is None on success,
    "rate_limited" on GeckoTerminal 429 with no cache to fall back on,
    "upstream" on other failures. ``fetch_json`` is injectable for tests.
    """
    fetch_json = fetch_json or _gt_fetch_json
    now = time.time() if now is None else now
    key = (network, pool, tf)
    with _chart_lock:
        cached = _chart_cache.get(key)
    if cached and now - cached[0] < CHART_CACHE_TTL:
        return cached[1], None
    unit, aggregate = CHART_TFS[tf]
    url = (f"{GECKOTERMINAL_BASE}/networks/{network}/pools/{pool}"
           f"/ohlcv/{unit}?aggregate={aggregate}"
           f"&limit={CHART_CANDLE_LIMIT}&currency=usd")
    try:
        payload = fetch_json(url, timeout)
    except urllib.error.HTTPError as exc:
        if cached:
            return cached[1], None  # stale beats an error page
        return None, "rate_limited" if exc.code == 429 else "upstream"
    except Exception:
        if cached:
            return cached[1], None
        return None, "upstream"
    candles = parse_ohlcv(payload)
    with _chart_lock:
        _chart_cache[key] = (now, candles)
    return candles, None


def chart_meta(pair, mint):
    """Token meta for the chart header from a DexScreener pair (pure)."""
    pair = pair or {}
    base = pair.get("baseToken") or {}
    chg = pair.get("priceChange") or {}
    vol = pair.get("volume") or {}
    txns = (pair.get("txns") or {}).get("h24") or {}

    def _f(value):
        try:
            return float(value) if value is not None else None
        except (TypeError, ValueError):
            return None

    return {
        "mint": mint,
        "symbol": base.get("symbol") or "?",
        "name": base.get("name") or "?",
        "pool": pair.get("pairAddress"),
        "dex": pair.get("dexId"),
        "price_usd": _f(pair.get("priceUsd")),
        "change_m5": _f(chg.get("m5")),
        "change_h1": _f(chg.get("h1")),
        "change_h6": _f(chg.get("h6")),
        "change_h24": _f(chg.get("h24")),
        "liquidity_usd": _f((pair.get("liquidity") or {}).get("usd")),
        "market_cap_usd": _f(pair.get("marketCap")),
        "fdv_usd": _f(pair.get("fdv")),
        "volume_h24_usd": _f(vol.get("h24")),
        "buys_h24": txns.get("buys"),
        "sells_h24": txns.get("sells"),
        "dexscreener_url": pair.get("url"),
    }


def lookup_radar(state, mint):
    """Latest stored radar score for a mint, or None (no network)."""
    for key in ("recent_scores", "recent_alerts"):
        for item in reversed((state or {}).get(key) or []):
            if item.get("mint") == mint:
                score = item.get("score", item.get("radar_score"))
                if score is not None:
                    return score
    return None


def chart_payload(cfg, state, mint, tf, client=None, fetch_json=None,
                  chain=None):
    """(http_status, payload) for GET /api/chart. Testable with fakes."""
    mint = (mint or "").strip()
    _sym = majors.symbol_of_mint(mint) or (
        mint.upper() if majors.is_major_symbol(mint) else None)
    if _sym:
        if tf not in CHART_TFS:
            return 400, {"ok": False, "error": "invalid_tf"}
        candles = majors.fetch_candles(_sym, tf)
        if not candles:
            return 502, {"ok": False, "error": "upstream"}
        tick = majors.fetch_tickers().get(_sym) or {}
        meta = majors_meta(_sym, tick)
        return 200, {"ok": True, "tf": tf, "meta": meta,
                     "candles": candles}
    chain = chain or chain_of_address(mint)
    if chain not in ("solana", "bsc") or chain_of_address(mint) != chain:
        return 400, {"ok": False, "error": "invalid_mint"}
    if tf not in CHART_TFS:
        return 400, {"ok": False, "error": "invalid_tf"}
    client = client or LiveClient(cfg)
    try:
        pairs = client.token_pairs(mint)
    except Exception:
        return 502, {"ok": False, "error": "upstream"}
    pair = (best_solana_pair(pairs) if chain == "solana"
            else best_pair_for_chain(pairs, "bsc"))
    if not pair or not pair.get("pairAddress"):
        return 404, {"ok": False, "error": "no_pair"}
    candles, err = fetch_candles(pair["pairAddress"], tf,
                                 fetch_json=fetch_json, network=chain)
    if err:
        return (429 if err == "rate_limited" else 502), \
            {"ok": False, "error": err}
    meta = chart_meta(pair, mint)
    meta["chain"] = chain
    meta["radar_score"] = lookup_radar(state, mint)
    return 200, {"ok": True, "tf": tf, "meta": meta, "candles": candles}


def analysis_payload(cfg, state, mint, tf="15m", lang="fa", chain=None):
    """(status, payload) for GET /api/analysis — rule-based TA summary."""
    code, chart = chart_payload(cfg, state, mint, tf, chain=chain)
    if code != 200:
        return code, chart
    meta = chart.get("meta") or {}
    candles = chart.get("candles") or []
    result = indicators.analyze(candles, meta.get("symbol") or "?")
    if not result.get("ok"):
        snap_meta = dict(meta)
        snap_meta["candles"] = len(candles)
        if meta.get("radar_score") is not None:
            snap_meta["radar_score"] = meta["radar_score"]
        result = indicators.analyze_snapshot(
            meta.get("symbol") or "?", snap_meta)
    if not result.get("ok"):
        return 200, {"ok": False, "error": "not_enough_data",
                     "text": indicators.it(lang, "not_enough")}
    return 200, {"ok": True, "tf": tf, "meta": meta,
                 "analysis": result,
                 "text": indicators.format_analysis(result, lang, tf),
                 "card_url": "/api/analysis-card.png?mint="
                             + urllib.parse.quote(str(mint))
                             + "&tf=" + tf}


def backtest_payload(cfg, state, body):
    """(status, payload) for POST /api/backtest (preset or custom)."""
    body = body or {}
    mint = str(body.get("mint") or "BTC").strip()
    tf = body.get("tf") or "1h"
    if tf not in CHART_TFS:
        return 400, {"ok": False, "error": "invalid_tf"}
    preset_name = body.get("preset")
    if preset_name:
        preset = indicators.PRESETS.get(preset_name)
        if preset is None:
            return 400, {"ok": False, "error": "invalid_preset"}
        conditions, logic = preset["conditions"], preset["logic"]
    else:
        conditions = body.get("conditions") or []
        logic = body.get("logic") or "and"
        _clean, err = signal_rules.validate_rule({
            "mint": mint, "tf": tf, "conditions": conditions,
            "logic": logic, "action": "alert"})
        if err:
            return 400, {"ok": False, "error": err}
    code, chart = chart_payload(cfg, state, mint, tf,
                                chain=body.get("chain"))
    if code != 200:
        return code, chart
    candles = chart.get("candles") or []
    result = indicators.backtest(
        candles, conditions, logic,
        sl_pct=float(body.get("sl_pct") or -8.0),
        tp_pct=float(body.get("tp_pct") or 50.0))
    lang = body.get("lang") or "fa"
    symbol = (chart.get("meta") or {}).get("symbol") or mint
    return 200, {"ok": True, "tf": tf, "symbol": symbol,
                 "result": result,
                 "text": indicators.format_backtest(
                     result, symbol, preset_name or "custom", lang, tf)}


def signal_rules_payload(cfg, state, uid, body):
    """POST /api/signal-rules — create one rule for the caller."""
    pf = get_user_portfolio(state, uid, cfg)
    rule, err = signal_rules.add_rule(pf, body or {})
    if err:
        return 400, {"ok": False, "error": err}
    return 200, {"ok": True, "rule": rule,
                 "rules": signal_rules.list_rules(pf)}


def signal_rules_delete_payload(cfg, state, uid, body):
    pf = get_user_portfolio(state, uid, cfg)
    ok = signal_rules.delete_rule(pf, (body or {}).get("id"))
    return 200, {"ok": True, "deleted": ok,
                 "rules": signal_rules.list_rules(pf)}


def signal_rules_toggle_payload(cfg, state, uid, body):
    pf = get_user_portfolio(state, uid, cfg)
    enabled = signal_rules.toggle_rule(pf, (body or {}).get("id"))
    if enabled is None:
        return 404, {"ok": False, "error": "not_found"}
    return 200, {"ok": True, "enabled": enabled,
                 "rules": signal_rules.list_rules(pf)}



# ---------------------------------------------------------------- handler ----

class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    # -- plumbing ------------------------------------------------------
    def log_message(self, fmt, *args):  # keep stdout quiet
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _send_json(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, path, content_type):
        try:
            with open(path, "rb") as f:
                body = f.read()
        except (FileNotFoundError, OSError):
            self._send_json(404, {"ok": False, "error": "not found"})
            return
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _fresh(self, instance=None):
        """Fresh config + state on every request (bot rewrites state).

        instance=None -> primary (public GETs). Authenticated
        endpoints pass the instance their initData validated against.
        """
        if instance is None:
            return load_config(), load_state()
        return fresh_for(instance)

    def _save(self, state, instance=None):
        if instance is None:
            save_state(state)
        else:
            save_state(state, instance["state_path"])

    # -- GET -----------------------------------------------------------
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)
        try:
            if path == "/":
                self._send_file(os.path.join(PANEL_DIR, "index.html"),
                                "text/html; charset=utf-8")
            elif path == "/app":
                self._send_file(os.path.join(PANEL_DIR, "app.html"),
                                "text/html; charset=utf-8")
            elif path == "/chart":
                self._send_file(os.path.join(PANEL_DIR, "chart.html"),
                                "text/html; charset=utf-8")
            elif path == "/token":
                self._send_file(os.path.join(PANEL_DIR, "token.html"),
                                "text/html; charset=utf-8")
            elif path == "/static/dashboard.js":
                self._send_file(os.path.join(STATIC_DIR, "dashboard.js"),
                                "text/javascript; charset=utf-8")
            elif path == "/static/chart.js":
                self._send_file(os.path.join(STATIC_DIR, "chart.js"),
                                "text/javascript; charset=utf-8")
            elif path.startswith("/static/coins/") \
                    and path.endswith(".png") \
                    and "/" not in path[len("/static/coins/"):-4] \
                    and all(c.islower() or c.isdigit()
                            for c in path[len("/static/coins/"):-4]):
                self._send_file(
                    os.path.join(STATIC_DIR, "coins",
                                 path[len("/static/coins/"):]),
                    "image/png")
            elif path == "/logo.webp":
                self._send_file(os.path.join(STATIC_DIR, "logo.webp"),
                                "image/webp")
            elif path == "/health":
                self._send_json(200, {"ok": True, "version": VERSION})
            elif path == "/api/status":
                self._api_status()
            elif path == "/api/alerts":
                self._api_alerts()
            elif path == "/api/league":
                self._api_league()
            elif path == "/api/radar":
                self._api_radar(query.get("mint", [""])[0])
            elif path == "/api/watchlist":
                self._api_watchlist_get()
            elif path == "/api/movers":
                self._api_movers()
            elif path == "/api/summary":
                self._api_summary()
            elif path == "/api/equity":
                self._api_equity()
            elif path == "/api/rules":
                self._api_rules()
            elif path == "/api/scores":
                self._api_scores()
            elif path == "/api/activity":
                self._api_activity()
            elif path == "/api/me":
                self._api_me()
            elif path == "/api/chart":
                self._api_chart(query.get("mint", [""])[0],
                                query.get("tf", ["15m"])[0],
                                query.get("chain", [None])[0])
            elif path == "/api/token":
                self._api_token(query.get("mint", [""])[0],
                                query.get("chain", [None])[0])
            elif path == "/api/leaderboard":
                self._api_leaderboard(query.get("period",
                                                ["weekly"])[0])
            elif path == "/api/journal":
                self._api_journal_get(query.get("limit", ["50"])[0])
            elif path == "/api/journal/summary":
                self._api_journal_summary()
            elif path == "/api/metas":
                self._send_json(200, metas_payload())
            elif path == "/api/limit-orders":
                self._api_limit_orders_get()
            elif path == "/api/price-alerts":
                self._api_price_alerts_get()
            elif path == "/api/analysis":
                self._api_analysis(query.get("mint", [""])[0],
                                   query.get("tf", ["15m"])[0],
                                   query.get("lang", ["fa"])[0],
                                   query.get("chain", [None])[0])
            elif path == "/api/analysis-card.png":
                self._api_analysis_card(query.get("mint", [""])[0],
                                        query.get("tf", ["15m"])[0],
                                        query.get("chain", [None])[0])
            elif path == "/api/signal-rules":
                self._api_signal_rules_get()
            else:
                self._send_json(404, {"ok": False, "error": "not found"})
        except Exception as exc:  # never leak a stack trace to the client
            self._send_json(500, {"ok": False, "error": str(exc)})

    def _mori_pf(self, state, cfg):
        """Mori's own portfolio (the public dashboard's portfolio)."""
        return get_user_portfolio(state, MORI_USER_ID, cfg)

    def _api_status(self):
        # Public dashboard: Mori's main portfolio, exactly as before.
        cfg, state = self._fresh()
        pf = self._mori_pf(state, cfg)
        mints = [p["mint"] for p in pf.get("positions", [])]
        prices = live_prices(cfg, mints)
        view = portfolio_view(cfg, pf, prices, enrichment_by_mint(state))
        self._send_json(200, {
            "ok": True,
            "mode": majors.mode_of(cfg),
            "majors": (majors.fetch_tickers()
                       if majors.mode_of(cfg) == "majors" else None),
            "stats": view["stats"],
            "positions": view["positions"],
            "trades": view["trades"],
            "alerts_on": state.get("alerts_on", True),
            "total_alerts": state.get("total_alerts", 0),
        })

    def _api_alerts(self):
        _cfg, state = self._fresh()
        alerts = list(state.get("recent_alerts", []))
        alerts.reverse()  # newest first (stored newest last)
        self._send_json(200, {"ok": True, "alerts": alerts})

    def _api_league(self):
        cfg, state = self._fresh()
        pf = self._mori_pf(state, cfg)
        mints = [p["mint"] for p in pf.get("positions", [])]
        for sub in (state.get("league", {}).get("portfolios") or {}).values():
            for p in sub.get("positions", []):
                if p["mint"] not in mints:
                    mints.append(p["mint"])
        prices = live_prices(cfg, mints)
        entries = League(cfg).leaderboard(state, prices)
        self._send_json(200, {"ok": True, "leaderboard": entries})

    def _api_radar(self, mint):
        mint = (mint or "").strip()
        if not mint:
            self._send_json(400, {"ok": False, "error": "mint query param required"})
            return
        cfg, _state = self._fresh()
        result = score_mint(LiveClient(cfg), mint)  # never raises
        self._send_json(200, {"ok": True, **result})

    def _api_watchlist_get(self):
        cfg, state = self._fresh()
        mints = list(state.get("mint_watchlist") or [])
        enrich = enrichment_by_mint(state)
        self._send_json(200, {
            "ok": True,
            "mints": mints,
            "wallets": list(cfg.get("smart_money_watchlist") or []),
            # additive: icon/boost decoration for watched mints that
            # have an enriched state record (absent otherwise)
            "mint_meta": {m: enrich[m] for m in mints if m in enrich},
        })

    def _api_movers(self):
        cfg, state = self._fresh()
        pf = self._mori_pf(state, cfg)
        mints = list(state.get("mint_watchlist") or [])
        for p in pf.get("positions", []):
            if p["mint"] not in mints:
                mints.append(p["mint"])
        for a in (state.get("recent_alerts", []) or [])[-10:]:
            if a.get("mint") and a["mint"] not in mints:
                mints.append(a["mint"])
        pairs = live_pairs(cfg, mints[:30])
        enrich = enrichment_by_mint(state)
        movers = []
        for mint, pair in pairs.items():
            base = pair.get("baseToken") or {}
            chg = pair.get("priceChange") or {}
            vol = pair.get("volume") or {}
            liq = (pair.get("liquidity") or {}).get("usd")
            rec = enrich.get(mint) or {}
            info = pair.get("info") if isinstance(pair.get("info"), dict) else {}
            pair_boosts = pair.get("boosts") \
                if isinstance(pair.get("boosts"), dict) else {}
            active_boosts = _num(pair_boosts.get("active"))
            try:
                h24 = float(chg.get("h24")) if chg.get("h24") is not None else 0.0
            except (TypeError, ValueError):
                h24 = 0.0
            movers.append({
                "mint": mint,
                "name": base.get("name") or "?",
                "symbol": base.get("symbol") or "?",
                "price_usd": pair.get("priceUsd"),
                "price_change_h5": chg.get("h5"),
                "price_change_h1": chg.get("h1"),
                "price_change_h24": chg.get("h24"),
                "volume_h24_usd": vol.get("h24"),
                "liquidity_usd": liq,
                "market_cap_usd": pair.get("marketCap") or pair.get("fdv"),
                "dexscreener_url": pair.get("url"),
                "icon_url": rec.get("icon_url")
                            or _safe_url(info.get("imageUrl")),
                "boosted": bool(rec.get("boosted"))
                           or bool(active_boosts),
                "boost_total": rec.get("boost_total")
                               if rec.get("boost_total") is not None
                               else active_boosts,
                "_abs_h24": abs(h24),
            })
        movers.sort(key=lambda m: m["_abs_h24"], reverse=True)
        for m in movers:
            del m["_abs_h24"]
        self._send_json(200, {"ok": True, "movers": movers})

    def _api_summary(self):
        cfg, state = self._fresh()
        pf = self._mori_pf(state, cfg)
        trades = pf.get("trades", [])
        wins = len([t for t in trades if t.get("pnl_usd", 0) > 0])
        daily = state.get("daily") or {}
        self._send_json(200, {
            "ok": True,
            "daily": daily,
            "totals": {
                "scanned_all_time": len(state.get("seen_mints", {})),
                "total_alerts": state.get("total_alerts", 0),
                "trades": len(trades),
                "win_rate_pct": round(wins / len(trades) * 100.0, 1) if trades else 0.0,
                "open_positions": len(pf.get("positions", [])),
            },
        })

    def _api_equity(self):
        cfg, state = self._fresh()
        pf = self._mori_pf(state, cfg)
        mints = [p["mint"] for p in pf.get("positions", [])]
        prices = live_prices(cfg, mints)
        points = equity_points(cfg, pf, prices)
        self._send_json(200, {
            "ok": True,
            "points": points,
            "start_usd": float(cfg.get("paper", {}).get("starting_balance_usd", 110.0)),
        })

    def _api_rules(self):
        cfg, _state = self._fresh()
        self._send_json(200, {"ok": True, "rules": rules_list(cfg)})

    def _api_scores(self):
        _cfg, state = self._fresh()
        scores = list(state.get("recent_scores", []))
        scores.reverse()  # newest first (stored newest last)
        self._send_json(200, {"ok": True, "scores": scores})

    def _api_activity(self):
        cfg, state = self._fresh()
        # activity_events reads state["trades"] for the sell lines — hand
        # it Mori's trades (the public activity feed is his portfolio).
        pf = self._mori_pf(state, cfg)
        merged = dict(state)
        merged["trades"] = pf.get("trades", [])
        events = activity_events(merged, read_bot_log_tail())
        self._send_json(200, {"ok": True, "events": events})

    def _api_chart(self, mint, tf, chain=None):
        cfg, state = self._fresh()
        code, payload = chart_payload(cfg, state, mint,
                                      (tf or "15m").strip(), chain=chain)
        self._send_json(code, payload)

    def _api_leaderboard(self, period):
        # Public: rows contain display names only, never user ids.
        if period not in ("weekly", "all_time"):
            period = "weekly"
        uid, instance = self._optional_uid()
        cfg, state = self._fresh(instance)
        self._send_json(200, {
            "ok": True, "period": period,
            "contest": lb.contest_status(state),
            "rows": lb.rankings(state, period, viewer_uid=uid,
                                limit=50)})

    def _api_journal_get(self, limit):
        uid = self._auth_user()
        if uid is None:
            return
        try:
            limit = max(1, min(200, int(limit)))
        except (TypeError, ValueError):
            limit = 50
        _cfg, state = self._fresh(self._inst)
        self._send_json(200, {
            "ok": True,
            "entries": journal.entries_for(state, uid, limit=limit),
            "summary": journal.weekly_summary(state, uid)})

    def _api_journal_summary(self):
        uid = self._auth_user()
        if uid is None:
            return
        _cfg, state = self._fresh(self._inst)
        self._send_json(200, {"ok": True,
                              "summary": journal.weekly_summary(
                                  state, uid)})

    def _api_leaderboard_optin(self):
        uid = self._auth_user()
        if uid is None:
            return
        body = self._read_json_body()
        if body is None:
            return
        _cfg, state = self._fresh(self._inst)
        entry = lb.set_opt_in(
            state, uid, opt_in=bool(body.get("opt_in", True)),
            display_name=body.get("display_name"),
            hide=body.get("hide"))
        self._save(state, self._inst)
        self._send_json(200, {"ok": True, "entry": entry})

    def _api_journal_post(self):
        uid = self._auth_user()
        if uid is None:
            return
        body = self._read_json_body()
        if body is None:
            return
        _cfg, state = self._fresh(self._inst)
        entry, err = journal.add_entry(
            state, uid, body.get("mint", ""), body.get("symbol", "?"),
            body.get("side", "buy"), reason=body.get("reason"),
            note=body.get("note"))
        if err:
            self._send_json(400, {"ok": False, "error": err})
            return
        self._save(state, self._inst)
        self._send_json(200, {"ok": True, "entry": entry})

    # -- manual trading (initData auth, per-user) ----------------------
    def _auth_user(self):
        """Telegram user id from a valid initData header, else 401 + None.

        Accepts initData signed by ANY configured instance token and
        remembers the matched instance on self._inst — authenticated
        endpoints must read/write that instance's state.
        """
        init_data = self.headers.get("X-Telegram-Init-Data", "")
        uid, instance = auth_instance(init_data)
        if uid is None:
            self._send_json(401, {"ok": False, "error": "unauthorized"})
            return None
        self._inst = instance
        return uid

    def _read_json_body(self):
        length = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._send_json(400, {"ok": False, "error": "invalid JSON body"})
            return None
        if not isinstance(body, dict):
            self._send_json(400, {"ok": False, "error": "body must be a JSON object"})
            return None
        return body

    def _me_payload(self, cfg, pf, state=None):
        mints = [p["mint"] for p in pf.get("positions", [])]
        prices = live_prices(cfg, mints)
        view = portfolio_view(cfg, pf, prices, enrichment_by_mint(state or {}))
        return {
            "ok": True,
            "mode": majors.mode_of(cfg),
            "majors": (majors.fetch_tickers()
                       if majors.mode_of(cfg) == "majors" else None),
            "stats": view["stats"],
            "positions": view["positions"],
            "trades": view["trades"][:10],
            "topup": topup_info(pf),
            "limit_orders": list_limit_orders(pf),
            "price_alerts": list_price_alerts(pf),
            "settings": user_settings(pf),
        }

    def _api_me(self):
        uid = self._auth_user()
        if uid is None:
            return
        cfg, state = self._fresh(self._inst)
        pf = get_user_portfolio(state, uid, cfg)
        self._send_json(200, self._me_payload(cfg, pf, state))

    def _api_buy(self):
        uid = self._auth_user()
        if uid is None:
            return
        if not TRADE_LIMITER.allow(f"buy:{self._inst['name']}:{uid}"):
            self._send_json(429, {"ok": False,
                                  "error": "خیلی سریع ترید می‌کنی — یه دقیقه صبر کن"})
            return
        body = self._read_json_body()
        if body is None:
            return
        mint = (body.get("mint") or "").strip()
        usd = body.get("usd", 10.0)
        cfg, state = self._fresh(self._inst)
        if chain_of_address(mint) is None and not (
                majors.mode_of(cfg) == "majors"
                and majors.is_major_symbol(mint)):
            self._send_json(400, {"ok": False,
                                  "error": "آدرس معتبر نیست (mint سولانا یا 0x شبکه‌ی BSC)"})
            return
        rule_kwargs, err = _rule_kwargs(body)
        if err:
            self._send_json(400, {"ok": False, "error": err})
            return
        quote, err = fetch_live_quote(cfg, mint)
        if err:
            self._send_json(502, {"ok": False, "error": err})
            return
        pf = get_user_portfolio(state, uid, cfg)
        try:
            pos, err = manual_buy(cfg, pf, quote, usd, **rule_kwargs)
        except TypeError:
            if rule_kwargs:
                raise
            pos, err = manual_buy(cfg, pf, quote, usd)
        if err:
            self._send_json(400, {"ok": False, "error": err})
            return
        self._save(state, self._inst)
        payload = self._me_payload(cfg, pf, state)
        payload["position"] = pos
        self._send_json(200, payload)

    def _api_sell(self):
        uid = self._auth_user()
        if uid is None:
            return
        if not TRADE_LIMITER.allow(f"sell:{self._inst['name']}:{uid}"):
            self._send_json(429, {"ok": False,
                                  "error": "خیلی سریع ترید می‌کنی — یه دقیقه صبر کن"})
            return
        body = self._read_json_body()
        if body is None:
            return
        key = (body.get("mint") or "").strip()
        amount = body.get("usd", "all")
        if not key:
            self._send_json(400, {"ok": False, "error": "mint یا نماد کوین را بده"})
            return
        cfg, state = self._fresh(self._inst)
        pf = get_user_portfolio(state, uid, cfg)
        pos = None
        for p in pf.get("positions", []):
            if p.get("mint") == key or (p.get("symbol") or "").lower() == key.lower():
                pos = p
                break
        if pos is None:
            self._send_json(400, {"ok": False,
                                  "error": "این کوین را نداری (پوزیشن بازی برایش نیست)"})
            return
        quote, err = fetch_live_quote(cfg, pos["mint"])
        if err:
            self._send_json(502, {"ok": False, "error": err})
            return
        trade, err = manual_sell(cfg, pf, key, amount, quote["price_usd"])
        if err:
            self._send_json(400, {"ok": False, "error": err})
            return
        copytrade.record_copy_close_trade(state, uid, trade)
        journal.attach_close_pnl(state, uid, trade["mint"],
                                 trade["pnl_pct"])
        self._save(state, self._inst)
        # PnL card auto-send on full close (best-effort, own bot)
        send_pnl_card_photo(self._inst, cfg, state, uid, trade)
        payload = self._me_payload(cfg, pf, state)
        payload["trade"] = trade
        self._send_json(200, payload)

    # -- token page + orders/alerts/rules (initData auth) ---------------
    def _optional_uid(self):
        """(uid, instance) when initData is valid, else (None, None)."""
        init_data = self.headers.get("X-Telegram-Init-Data", "")
        return auth_instance(init_data)

    def _api_token(self, mint, chain=None):
        uid, instance = self._optional_uid()
        cfg, state = self._fresh(instance)
        radar = None
        mint_clean = (mint or "").strip()
        if BASE58_RE.match(mint_clean):
            try:
                fresh = score_mint(LiveClient(cfg), mint_clean)
                if fresh and not fresh.get("error"):
                    radar = fresh
            except Exception:
                radar = None  # stored scoring fallback in token_payload
        code, payload = token_payload(cfg, state, mint, uid=uid, radar=radar,
                                      dex_fetch=_dex_fetch_json,
                                      chain=chain)
        self._send_json(code, payload)

    def _mutating(self, payload_fn):
        """Shared auth + rate-limit + body + save flow for new POSTs."""
        uid = self._auth_user()
        if uid is None:
            return
        if not TRADE_LIMITER.allow(f"trade:{self._inst['name']}:{uid}"):
            self._send_json(429, {"ok": False,
                                  "error": "خیلی سریع ترید می‌کنی — یه دقیقه صبر کن"})
            return
        body = self._read_json_body()
        if body is None:
            return
        cfg, state = self._fresh(self._inst)
        code, payload = payload_fn(cfg, state, uid, body)
        if code == 200:
            self._save(state, self._inst)
        self._send_json(code, payload)

    def _api_position_rules(self):
        self._mutating(position_rules_payload)

    def _api_limit_orders_get(self):
        uid = self._auth_user()
        if uid is None:
            return
        cfg, state = self._fresh(self._inst)
        pf = get_user_portfolio(state, uid, cfg)
        self._send_json(200, {"ok": True, "orders": list_limit_orders(pf)})

    def _api_limit_orders_post(self):
        self._mutating(limit_order_create_payload)

    def _api_limit_orders_cancel(self):
        self._mutating(limit_order_cancel_payload)

    def _api_price_alerts_get(self):
        uid = self._auth_user()
        if uid is None:
            return
        cfg, state = self._fresh(self._inst)
        pf = get_user_portfolio(state, uid, cfg)
        self._send_json(200, {"ok": True, "alerts": list_price_alerts(pf)})

    def _api_price_alerts_post(self):
        self._mutating(price_alert_create_payload)

    def _api_price_alerts_delete(self):
        self._mutating(price_alert_delete_payload)

    def _api_analysis(self, mint, tf, lang, chain=None):
        _uid, instance = self._optional_uid()
        cfg, state = self._fresh(instance)
        code, payload = analysis_payload(cfg, state, mint, tf,
                                         lang if lang in indicators.LANGS
                                         else "fa", chain)
        self._send_json(code, payload)

    def _api_analysis_card(self, mint, tf, chain=None):
        _uid, instance = self._optional_uid()
        cfg, state = self._fresh(instance)
        code, chart = chart_payload(cfg, state, mint, tf, chain=chain)
        if code != 200:
            self._send_json(code, chart)
            return
        meta = chart.get("meta") or {}
        candles = chart.get("candles") or []
        result = indicators.analyze(candles, meta.get("symbol") or "?")
        if not result.get("ok"):
            snap_meta = dict(meta)
            snap_meta["candles"] = len(candles)
            result = indicators.analyze_snapshot(
                meta.get("symbol") or "?", snap_meta)
        png = analysis_card.render_analysis_card(result, candles, tf)
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(png)))
        self.send_header("Content-Disposition",
                         'attachment; filename="analysis.png"')
        self.end_headers()
        self.wfile.write(png)

    def _api_signal_rules_get(self):
        uid = self._auth_user()
        if uid is None:
            return
        cfg, state = self._fresh(self._inst)
        pf = get_user_portfolio(state, uid, cfg)
        self._send_json(200, {"ok": True,
                              "rules": signal_rules.list_rules(pf),
                              "max": signal_rules.MAX_RULES,
                              "presets": list(indicators.PRESETS)})

    def _api_backtest(self):
        body = self._read_json_body()
        if body is None:
            return
        _uid, instance = self._optional_uid()
        cfg, state = self._fresh(instance)
        code, payload = backtest_payload(cfg, state, body)
        self._send_json(code, payload)

    def _api_topup(self):
        uid = self._auth_user()
        if uid is None:
            return
        body = self._read_json_body()
        if body is None:
            return
        cfg, state = self._fresh(self._inst)
        pf = get_user_portfolio(state, uid, cfg)
        credited, err, info = topup_portfolio(pf, body.get("usd", 100.0))
        if err:
            self._send_json(400, {"ok": False, "error": err, "topup": info})
            return
        self._save(state, self._inst)
        payload = self._me_payload(cfg, pf, state)
        payload["credited_usd"] = credited
        self._send_json(200, payload)

    # -- POST ----------------------------------------------------------
    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        try:
            if parsed.path == "/api/watchlist":
                self._api_watchlist_post()
            elif parsed.path == "/api/buy":
                self._api_buy()
            elif parsed.path == "/api/sell":
                self._api_sell()
            elif parsed.path == "/api/topup":
                self._api_topup()
            elif parsed.path == "/api/position-rules":
                self._api_position_rules()
            elif parsed.path == "/api/limit-orders":
                self._api_limit_orders_post()
            elif parsed.path == "/api/limit-orders/cancel":
                self._api_limit_orders_cancel()
            elif parsed.path == "/api/price-alerts":
                self._api_price_alerts_post()
            elif parsed.path == "/api/price-alerts/delete":
                self._api_price_alerts_delete()
            elif parsed.path == "/api/leaderboard/opt-in":
                self._api_leaderboard_optin()
            elif parsed.path == "/api/journal":
                self._api_journal_post()
            elif parsed.path == "/api/signal-rules":
                self._mutating(signal_rules_payload)
            elif parsed.path == "/api/signal-rules/delete":
                self._mutating(signal_rules_delete_payload)
            elif parsed.path == "/api/signal-rules/toggle":
                self._mutating(signal_rules_toggle_payload)
            elif parsed.path == "/api/backtest":
                self._api_backtest()
            else:
                self._send_json(404, {"ok": False, "error": "not found"})
        except Exception as exc:
            self._send_json(500, {"ok": False, "error": str(exc)})

    def _api_watchlist_post(self):
        # Auth first: valid Telegram WebApp initData (any instance).
        init_data = self.headers.get("X-Telegram-Init-Data", "")
        uid, instance = auth_instance(init_data)
        if uid is None:
            self._send_json(401, {"ok": False, "error": "unauthorized"})
            return
        self._inst = instance
        length = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._send_json(400, {"ok": False, "error": "invalid JSON body"})
            return
        if not isinstance(body, dict):
            self._send_json(400, {"ok": False, "error": "body must be a JSON object"})
            return
        kind = body.get("type")
        value = (body.get("value") or "").strip()
        action = (body.get("action") or "add").strip().lower()
        if kind not in ("mint", "wallet"):
            self._send_json(400, {"ok": False, "error": 'type must be "mint" or "wallet"'})
            return
        if action not in ("add", "remove"):
            self._send_json(400, {"ok": False, "error": 'action must be "add" or "remove"'})
            return
        if not BASE58_RE.match(value):
            self._send_json(400, {"ok": False,
                                  "error": "invalid address: must be base58, 32-44 chars"})
            return
        cfg, state = self._fresh(self._inst)
        if kind == "mint":
            lst = list(state.get("mint_watchlist") or [])
            if action == "add":
                if value in lst:
                    self._send_json(200, {"ok": True, "mints": lst,
                                          "wallets": list(cfg.get("smart_money_watchlist") or []),
                                          "note": "already in watchlist"})
                    return
                if len(lst) >= MAX_WATCHLIST_MINTS:
                    self._send_json(400, {"ok": False,
                                          "error": f"mint watchlist is full (max {MAX_WATCHLIST_MINTS})"})
                    return
                lst.append(value)
            else:
                lst = [m for m in lst if m != value]
            state["mint_watchlist"] = lst
            # atomic replace; that instance's bot re-reads each cycle
            self._save(state, self._inst)
            self._send_json(200, {"ok": True, "mints": lst,
                                  "wallets": list(cfg.get("smart_money_watchlist") or [])})
        else:  # wallet -> config smart_money_watchlist (bot reads it each cycle)
            lst = list(cfg.get("smart_money_watchlist") or [])
            if action == "add":
                if value in lst:
                    self._send_json(200, {"ok": True,
                                          "mints": list(state.get("mint_watchlist") or []),
                                          "wallets": lst, "note": "already in watchlist"})
                    return
                lst.append(value)
            else:
                lst = [w for w in lst if w != value]
            cfg["smart_money_watchlist"] = lst
            save_config_atomic(cfg, self._inst["config_path"])
            self._send_json(200, {"ok": True,
                                  "mints": list(state.get("mint_watchlist") or []),
                                  "wallets": lst})


# ------------------------------------------------------------------- main ----

def main(argv=None):
    ap = argparse.ArgumentParser(description="Memeify panel (paper trading only)")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8098)
    args = ap.parse_args(argv)
    # One-time migration: the original global portfolio becomes Mori's
    # own user portfolio (users/<admin_id>). Idempotent; no-op after.
    try:
        _state = load_state()
        if migrate_main_to_users(_state):
            save_state(_state)
            print("ℹ️ migrated global portfolio -> Mori's user portfolio")
    except Exception as exc:
        print(f"migration skipped: {exc}")
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    server = socketserver.ThreadingTCPServer((args.host, args.port), Handler)
    server.daemon_threads = True
    print(f"Memeify panel v{VERSION} — http://{args.host}:{args.port}/ "
          f"(dashboard) and /app (Telegram Mini App) — paper trading only")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nMemeify panel stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
