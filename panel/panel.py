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
  POST /api/buy           manual paper buy {mint, usd} (initData auth)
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
"""

import argparse
import hashlib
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

from paper import (League, PaperEngine, RateLimiter, fetch_live_quote,
                   get_user_portfolio, manual_buy, manual_sell,
                   topup_portfolio)  # noqa: E402
from rug_radar import score_mint  # noqa: E402
from scanner import LiveClient, best_solana_pair  # noqa: E402
from storage import (ADMIN_USER_ID, load_config, load_state,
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


def load_token():
    try:
        with open(TOKEN_PATH, "r", encoding="utf-8") as f:
            token = f.read().strip()
    except (FileNotFoundError, OSError):
        return None
    return token or None


def save_config_atomic(cfg):
    """Save config.json atomically (same pattern as storage.save_state)."""
    tmp = CONFIG_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.replace(tmp, CONFIG_PATH)


def live_prices(cfg, mints):
    """One batched DexScreener call per 30 mints -> {mint: price_usd}.

    Same best-pair logic as paper.run_cycle (best Solana pair per mint).
    Never raises: on failure returns {} and the caller uses entry prices.
    """
    mints = list(dict.fromkeys(m for m in mints if m))
    if not mints:
        return {}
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
                best = best_solana_pair(pairs)
                if best and best.get("priceUsd"):
                    try:
                        prices[mint] = float(best["priceUsd"])
                    except (TypeError, ValueError):
                        pass
        return prices
    except Exception:
        return {}


def live_pairs(cfg, mints):
    """One batched DexScreener call per 30 mints -> {mint: best pair}.

    Used by /api/movers (needs price changes / volume / liquidity).
    Never raises: on failure returns {}.
    """
    mints = list(dict.fromkeys(m for m in mints if m))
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
                best = best_solana_pair(pairs)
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


def portfolio_view(cfg, pf, prices=None):
    """One user's portfolio as the /api/me + /api/status payload pieces.

    Pure function: {"stats", "positions" (enriched with live price and
    floating P&L), "trades" (newest first)}.
    """
    prices = prices or {}
    engine = PaperEngine(cfg, pf)
    stats = engine.stats(prices)
    positions = []
    for pos in pf.get("positions", []):
        cur = prices.get(pos["mint"], pos["entry_price"])
        pnl = pos["amount"] * cur - pos["size_usd"]
        pnl_pct = (pnl / pos["size_usd"] * 100.0) if pos["size_usd"] else 0.0
        positions.append({
            **pos,
            "current_price_usd": cur,
            "current_price": _fmt_price(cur),
            "pnl_usd": round(pnl, 4),
            "pnl_pct": round(pnl_pct, 2),
        })
    trades = list(reversed(pf.get("trades", [])))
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


def fetch_candles(pool, tf, timeout=15, fetch_json=None, now=None):
    """Candles for (pool, tf) with a ~30s cache.

    Returns (candles, error_code). error_code is None on success,
    "rate_limited" on GeckoTerminal 429 with no cache to fall back on,
    "upstream" on other failures. ``fetch_json`` is injectable for tests.
    """
    fetch_json = fetch_json or _gt_fetch_json
    now = time.time() if now is None else now
    key = (pool, tf)
    with _chart_lock:
        cached = _chart_cache.get(key)
    if cached and now - cached[0] < CHART_CACHE_TTL:
        return cached[1], None
    unit, aggregate = CHART_TFS[tf]
    url = (f"{GECKOTERMINAL_BASE}/networks/solana/pools/{pool}"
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


def chart_payload(cfg, state, mint, tf, client=None, fetch_json=None):
    """(http_status, payload) for GET /api/chart. Testable with fakes."""
    mint = (mint or "").strip()
    if not BASE58_RE.match(mint):
        return 400, {"ok": False, "error": "invalid_mint"}
    if tf not in CHART_TFS:
        return 400, {"ok": False, "error": "invalid_tf"}
    client = client or LiveClient(cfg)
    try:
        pairs = client.token_pairs(mint)
    except Exception:
        return 502, {"ok": False, "error": "upstream"}
    pair = best_solana_pair(pairs)
    if not pair or not pair.get("pairAddress"):
        return 404, {"ok": False, "error": "no_pair"}
    candles, err = fetch_candles(pair["pairAddress"], tf,
                                 fetch_json=fetch_json)
    if err:
        return (429 if err == "rate_limited" else 502), \
            {"ok": False, "error": err}
    meta = chart_meta(pair, mint)
    meta["radar_score"] = lookup_radar(state, mint)
    return 200, {"ok": True, "tf": tf, "meta": meta, "candles": candles}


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

    def _fresh(self):
        """Fresh config + state on every request (bot rewrites state)."""
        return load_config(), load_state()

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
            elif path == "/static/dashboard.js":
                self._send_file(os.path.join(STATIC_DIR, "dashboard.js"),
                                "text/javascript; charset=utf-8")
            elif path == "/static/chart.js":
                self._send_file(os.path.join(STATIC_DIR, "chart.js"),
                                "text/javascript; charset=utf-8")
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
                                query.get("tf", ["15m"])[0])
            else:
                self._send_json(404, {"ok": False, "error": "not found"})
        except Exception as exc:  # never leak a stack trace to the client
            self._send_json(500, {"ok": False, "error": str(exc)})

    def _admin_pf(self, state, cfg):
        """the admin's own portfolio (the public dashboard's portfolio)."""
        return get_user_portfolio(state, ADMIN_USER_ID, cfg)

    def _api_status(self):
        # Public dashboard: the admin's main portfolio, exactly as before.
        cfg, state = self._fresh()
        pf = self._admin_pf(state, cfg)
        mints = [p["mint"] for p in pf.get("positions", [])]
        prices = live_prices(cfg, mints)
        view = portfolio_view(cfg, pf, prices)
        self._send_json(200, {
            "ok": True,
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
        pf = self._admin_pf(state, cfg)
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
        self._send_json(200, {
            "ok": True,
            "mints": list(state.get("mint_watchlist") or []),
            "wallets": list(cfg.get("smart_money_watchlist") or []),
        })

    def _api_movers(self):
        cfg, state = self._fresh()
        pf = self._admin_pf(state, cfg)
        mints = list(state.get("mint_watchlist") or [])
        for p in pf.get("positions", []):
            if p["mint"] not in mints:
                mints.append(p["mint"])
        for a in (state.get("recent_alerts", []) or [])[-10:]:
            if a.get("mint") and a["mint"] not in mints:
                mints.append(a["mint"])
        pairs = live_pairs(cfg, mints[:30])
        movers = []
        for mint, pair in pairs.items():
            base = pair.get("baseToken") or {}
            chg = pair.get("priceChange") or {}
            vol = pair.get("volume") or {}
            liq = (pair.get("liquidity") or {}).get("usd")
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
                "_abs_h24": abs(h24),
            })
        movers.sort(key=lambda m: m["_abs_h24"], reverse=True)
        for m in movers:
            del m["_abs_h24"]
        self._send_json(200, {"ok": True, "movers": movers})

    def _api_summary(self):
        cfg, state = self._fresh()
        pf = self._admin_pf(state, cfg)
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
        pf = self._admin_pf(state, cfg)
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
        # it the admin's trades (the public activity feed is his portfolio).
        pf = self._admin_pf(state, cfg)
        merged = dict(state)
        merged["trades"] = pf.get("trades", [])
        events = activity_events(merged, read_bot_log_tail())
        self._send_json(200, {"ok": True, "events": events})

    def _api_chart(self, mint, tf):
        cfg, state = self._fresh()
        code, payload = chart_payload(cfg, state, mint, (tf or "15m").strip())
        self._send_json(code, payload)

    # -- manual trading (initData auth, per-user) ----------------------
    def _auth_user(self):
        """Telegram user id from a valid initData header, else 401 + None."""
        init_data = self.headers.get("X-Telegram-Init-Data", "")
        uid = init_data_user_id(init_data, load_token())
        if uid is None:
            self._send_json(401, {"ok": False, "error": "unauthorized"})
            return None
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

    def _me_payload(self, cfg, pf):
        mints = [p["mint"] for p in pf.get("positions", [])]
        prices = live_prices(cfg, mints)
        view = portfolio_view(cfg, pf, prices)
        return {
            "ok": True,
            "stats": view["stats"],
            "positions": view["positions"],
            "trades": view["trades"][:10],
            "topup": topup_info(pf),
        }

    def _api_me(self):
        uid = self._auth_user()
        if uid is None:
            return
        cfg, state = self._fresh()
        pf = get_user_portfolio(state, uid, cfg)
        self._send_json(200, self._me_payload(cfg, pf))

    def _api_buy(self):
        uid = self._auth_user()
        if uid is None:
            return
        if not TRADE_LIMITER.allow(f"buy:{uid}"):
            self._send_json(429, {"ok": False,
                                  "error": "خیلی سریع ترید می‌کنی — یه دقیقه صبر کن"})
            return
        body = self._read_json_body()
        if body is None:
            return
        mint = (body.get("mint") or "").strip()
        usd = body.get("usd", 10.0)
        if not mint or not BASE58_RE.match(mint):
            self._send_json(400, {"ok": False,
                                  "error": "آدرس mint معتبر نیست (base58 با ۳۲ تا ۴۴ کاراکتر)"})
            return
        cfg, state = self._fresh()
        quote, err = fetch_live_quote(cfg, mint)
        if err:
            self._send_json(502, {"ok": False, "error": err})
            return
        pf = get_user_portfolio(state, uid, cfg)
        pos, err = manual_buy(cfg, pf, quote, usd)
        if err:
            self._send_json(400, {"ok": False, "error": err})
            return
        save_state(state)
        payload = self._me_payload(cfg, pf)
        payload["position"] = pos
        self._send_json(200, payload)

    def _api_sell(self):
        uid = self._auth_user()
        if uid is None:
            return
        if not TRADE_LIMITER.allow(f"sell:{uid}"):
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
        cfg, state = self._fresh()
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
        save_state(state)
        payload = self._me_payload(cfg, pf)
        payload["trade"] = trade
        self._send_json(200, payload)

    def _api_topup(self):
        uid = self._auth_user()
        if uid is None:
            return
        body = self._read_json_body()
        if body is None:
            return
        cfg, state = self._fresh()
        pf = get_user_portfolio(state, uid, cfg)
        credited, err, info = topup_portfolio(pf, body.get("usd", 100.0))
        if err:
            self._send_json(400, {"ok": False, "error": err, "topup": info})
            return
        save_state(state)
        payload = self._me_payload(cfg, pf)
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
            else:
                self._send_json(404, {"ok": False, "error": "not found"})
        except Exception as exc:
            self._send_json(500, {"ok": False, "error": str(exc)})

    def _api_watchlist_post(self):
        # Auth first: valid Telegram WebApp initData or 401.
        init_data = self.headers.get("X-Telegram-Init-Data", "")
        if not validate_init_data(init_data, load_token()):
            self._send_json(401, {"ok": False, "error": "unauthorized"})
            return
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
        cfg, state = self._fresh()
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
            save_state(state)  # atomic replace; bot re-reads fresh each cycle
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
            save_config_atomic(cfg)
            self._send_json(200, {"ok": True,
                                  "mints": list(state.get("mint_watchlist") or []),
                                  "wallets": lst})


# ------------------------------------------------------------------- main ----

def main(argv=None):
    ap = argparse.ArgumentParser(description="Memeify panel (paper trading only)")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8098)
    args = ap.parse_args(argv)
    # One-time migration: the original global portfolio becomes the
    # admin's own user portfolio. Idempotent; no-op after.
    try:
        _state = load_state()
        if migrate_main_to_users(_state):
            save_state(_state)
            print("ℹ️ migrated global portfolio -> admin user portfolio")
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
