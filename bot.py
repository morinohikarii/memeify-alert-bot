"""Memeify — Telegram bot (stdlib only, long polling).

Multilingual UI (fa/en/ru/zh). Commands:
  /start       welcome + glass buttons
  /portfolio   virtual balance, open positions, stats
  /trades      recent paper trades
  /alerts on|off  enable/disable alerts (or tap the button)
  /filters     current filter settings
  /watch       smart-money watchlist
  /language    choose fa/en/ru/zh

The bot token lives in token.txt next to this file (one line, chmod 600).
The file does NOT exist yet — create it after making the bot with
@BotFather. If it is missing, this script refuses to start with a clear
message. Never put the token in code, config.json, or git.

Every poll_seconds (config) the bot runs one scan + paper-trade cycle
and sends an alert for every new paper buy. No real money is ever
touched: all trades are simulated (see paper.py).
"""

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from i18n import (LANGUAGE_NAMES, band_label, get_user_language, reason_label,
                  set_user_language, t, translate_error)
from paper import (MANUAL_MAX_TRADES_PER_MIN, League, PaperEngine,
                   RateLimiter, fetch_live_quote, format_leaderboard,
                   get_user_portfolio, manual_buy, manual_sell, run_cycle,
                   topup_portfolio, update_user_portfolios)  # noqa: E402
from rug_radar import format_score, score_mint  # noqa: E402
from scanner import LiveClient  # noqa: E402
from smart_money import SmartMoneyWatcher, enrich_buy, format_buy_alert  # noqa: E402
from storage import (ADMIN_USER_ID, load_config, load_state,
                     migrate_main_to_users, save_state)  # noqa: E402

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TOKEN_PATH = os.path.join(BASE_DIR, "token.txt")


def _load_panel_url():
    """Public HTTPS URL of the panel Mini App ("panel_url" in config).

    Empty/unset = no panel button and no panel line in /start. Set it
    to your own panel URL (see panel/README.md) to enable both.
    """
    try:
        return str(load_config().get("panel_url") or "").strip()
    except Exception:
        return ""


PANEL_URL = _load_panel_url()


def load_token():
    try:
        with open(TOKEN_PATH, "r", encoding="utf-8") as f:
            token = f.read().strip()
    except FileNotFoundError:
        return None
    return token or None


class Telegram:
    def __init__(self, token):
        self.base = f"https://api.telegram.org/bot{token}"

    def call(self, method, payload=None):
        data = None
        headers = {"Content-Type": "application/json"}
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(self.base + "/" + method, data=data, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=35) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as exc:
            try:
                return json.load(exc)
            except Exception:
                return {"ok": False, "description": f"HTTP {exc.code}"}
        except Exception as exc:  # network down etc.
            return {"ok": False, "description": str(exc)}

    def get_updates(self, offset=None, timeout=30):
        payload = {"timeout": timeout}
        if offset is not None:
            payload["offset"] = offset
        return self.call("getUpdates", payload)

    def send(self, chat_id, text, reply_markup=None):
        payload = {"chat_id": chat_id, "text": text}
        if reply_markup:
            payload["reply_markup"] = reply_markup
        return self.call("sendMessage", payload)

    def answer_callback(self, callback_id, text=""):
        return self.call("answerCallbackQuery", {"callback_query_id": callback_id, "text": text})


# ------------------------------------------------------------ keyboards ----

def main_keyboard(alerts_on, lang="fa"):
    toggle = t(lang, "btn_alerts_on" if alerts_on else "btn_alerts_off")
    rows = []
    if PANEL_URL:
        rows.append([{"text": t(lang, "btn_panel"),
                      "web_app": {"url": PANEL_URL}}])
    rows += [
        [{"text": t(lang, "btn_portfolio"), "callback_data": "portfolio"},
         {"text": t(lang, "btn_trades"), "callback_data": "trades"}],
        [{"text": t(lang, "btn_filters"), "callback_data": "filters"},
         {"text": t(lang, "btn_watch"), "callback_data": "watch"}],
        [{"text": t(lang, "btn_league"), "callback_data": "league"}],
        [{"text": t(lang, "btn_manual"), "callback_data": "manual"}],
        [{"text": toggle, "callback_data": "alerts_toggle"}],
        [{"text": t(lang, "btn_language"), "callback_data": "language"}],
    ]
    return {"inline_keyboard": rows}


def language_keyboard():
    """Glass-button language picker (callback data is language-only)."""
    return {"inline_keyboard": [
        [{"text": LANGUAGE_NAMES["fa"], "callback_data": "lang:fa"},
         {"text": LANGUAGE_NAMES["en"], "callback_data": "lang:en"}],
        [{"text": LANGUAGE_NAMES["ru"], "callback_data": "lang:ru"},
         {"text": LANGUAGE_NAMES["zh"], "callback_data": "lang:zh"}],
    ]}


# -------------------------------------------------------------- messages ----

def fmt_price(p):
    if p is None:
        return "؟"
    return f"${p:.8f}" if p < 0.01 else f"${p:,.4f}"


def start_text(lang="fa"):
    text = t(lang, "start")
    if PANEL_URL:
        return text.replace("{panel_url}", PANEL_URL)
    # No panel configured: drop the panel line entirely.
    lines = [ln for ln in text.split("\n") if "{panel_url}" not in ln]
    return "\n".join(lines)


def portfolio_text(cfg, pf, lang="fa"):
    """One user's virtual portfolio (paper only). ``pf`` is the user's
    portfolio dict from storage.get_user_portfolio()."""
    eng = PaperEngine(cfg, pf)
    s = eng.stats()
    lines = [
        t(lang, "portfolio_title"),
        t(lang, "cash", value=s["cash_usd"]),
        t(lang, "open_value", value=s["open_value_usd"]),
        t(lang, "equity", value=s["equity_usd"], start=s["starting_balance_usd"]),
        t(lang, "total_return", value=s["total_return_pct"]),
        t(lang, "trades_line", trades=s["trades"], wins=s["wins"],
          losses=s["losses"], rate=s["win_rate_pct"]),
        t(lang, "best_worst", best=s["best_trade_usd"], worst=s["worst_trade_usd"]),
        "",
    ]
    if pf.get("positions"):
        lines.append(t(lang, "open_positions"))
        for pos in pf["positions"]:
            tag = t(lang, "manual_tag") if pos.get("manual") else ""
            lines.append(
                f"• {pos.get('symbol')} — {pos['size_usd']:.0f}$ @ {fmt_price(pos['entry_price'])} "
                f"| SL {fmt_price(pos['stop_loss_price'])} | TP {fmt_price(pos['take_profit_price'])}{tag}")
    else:
        lines.append(t(lang, "no_open"))
    lines.append("")
    lines.append(t(lang, "practice_warning"))
    return "\n".join(lines)


def trades_text(pf, limit=5, lang="fa"):
    trades = pf.get("trades", [])[-limit:]
    if not trades:
        return t(lang, "no_trades")
    lines = [t(lang, "recent_trades")]
    for trade in reversed(trades):
        lines.append(t(
            lang, "trade_line", symbol=trade.get("symbol"),
            reason=reason_label(trade.get("reason"), lang),
            pnl=trade.get("pnl_usd", 0), pct=trade.get("pnl_pct", 0),
            closed=trade.get("closed_at", "")))
    return "\n".join(lines)


def manual_help_text(lang="fa"):
    return t(lang, "manual_help")


def cmd_buy(cfg, state, user_id, parts, client=None, limiter=None, lang="fa"):
    """Handle /buy. Returns localized reply text. Pure except for the
    live price fetch; the caller saves state."""
    if limiter is not None and not limiter.allow(f"buy:{user_id}"):
        return t(lang, "rate_limit")
    if len(parts) < 2:
        return t(lang, "buy_usage")
    mint = parts[1].strip()
    usd = 10.0
    if len(parts) > 2:
        try:
            usd = float(parts[2])
        except ValueError:
            return t(lang, "buy_amount_number")
    quote, err = fetch_live_quote(cfg, mint, client)
    if err:
        return f"❌ {translate_error(err, lang)}"
    pf = get_user_portfolio(state, user_id, cfg)
    pos, err = manual_buy(cfg, pf, quote, usd)
    if err:
        return f"❌ {translate_error(err, lang)}"
    return "\n".join([
        t(lang, "buy_success"), "",
        f"🪙 {pos['name']} (${pos['symbol']})",
        f"💵 {pos['size_usd']:.2f}$ @ {fmt_price(pos['entry_price'])}",
        t(lang, "sl_tp", sl=fmt_price(pos["stop_loss_price"]),
          tp=fmt_price(pos["take_profit_price"])),
        t(lang, "cash_balance", value=float(pf.get("balance_usd") or 0)),
        "", t(lang, "practice_only"),
    ])


def cmd_sell(cfg, state, user_id, parts, client=None, limiter=None, lang="fa"):
    """Handle /sell. Returns localized reply text."""
    if limiter is not None and not limiter.allow(f"sell:{user_id}"):
        return t(lang, "rate_limit")
    if len(parts) < 2:
        return t(lang, "sell_usage")
    key = parts[1].strip()
    amount = "all"
    if len(parts) > 2:
        amount = parts[2].strip()
        if amount.lower() not in ("all", "همه"):
            try:
                amount = float(amount)
            except ValueError:
                return t(lang, "sell_amount_number")
    pf = get_user_portfolio(state, user_id, cfg)
    pos = None
    for p in pf.get("positions", []):
        if p.get("mint") == key or (p.get("symbol") or "").lower() == key.lower():
            pos = p
            break
    if pos is None:
        return t(lang, "not_owned")
    quote, err = fetch_live_quote(cfg, pos["mint"], client)
    if err:
        return f"❌ {translate_error(err, lang)}"
    trade, err = manual_sell(cfg, pf, key, amount, quote["price_usd"])
    if err:
        return f"❌ {translate_error(err, lang)}"
    return "\n".join([
        t(lang, "sell_success", reason=reason_label(trade.get("reason"), lang)), "",
        t(lang, "sell_pnl", symbol=trade["symbol"], pnl=trade["pnl_usd"],
          pct=trade["pnl_pct"]),
        t(lang, "entry_exit", entry=fmt_price(trade["entry_price"]),
          exit=fmt_price(trade["exit_price"])),
        t(lang, "cash_balance", value=float(pf.get("balance_usd") or 0)),
        "", t(lang, "practice_only"),
    ])


def cmd_topup(cfg, state, user_id, parts, lang="fa"):
    """Handle /topup. Returns localized reply text. Pure; caller saves."""
    amount = 100.0
    if len(parts) > 1:
        try:
            amount = float(parts[1])
        except ValueError:
            return t(lang, "topup_amount_number")
    pf = get_user_portfolio(state, user_id, cfg)
    credited, err, info = topup_portfolio(pf, amount)
    if err:
        return (f"❌ {translate_error(err, lang)}\n\n" + t(
            lang, "topup_status", balance=info["balance_usd"],
            used=info["today_used_usd"], remaining=info["today_remaining_usd"]))
    return "\n".join([
        t(lang, "topup_success", credited=credited), "",
        t(lang, "cash_balance", value=info["balance_usd"]),
        t(lang, "topup_today", used=info["today_used_usd"],
          remaining=info["today_remaining_usd"]),
        "", t(lang, "practice_only"),
    ])


def filters_text(cfg, lang="fa"):
    f = cfg.get("filters", {})
    p = cfg.get("paper", {})

    def state_label(enabled):
        return t(lang, "on" if enabled else "off")

    lines = [
        t(lang, "filters_title"),
        t(lang, "filter_mint", state=state_label(f.get("mint_revoked"))),
        t(lang, "filter_freeze", state=state_label(f.get("freeze_revoked"))),
        t(lang, "filter_lp", state=state_label(f.get("lp_safe"))),
        t(lang, "filter_holder", value=f.get("max_top_holder_pct")),
        t(lang, "filter_insiders", value=f.get("max_insiders")),
        t(lang, "filter_volume", volume=f.get("min_volume_5m_usd") or 0,
          buys=f.get("min_buys_5m")),
        t(lang, "filter_liquidity", liquidity=f.get("min_liquidity_usd") or 0,
          cap=f.get("max_market_cap_usd") or 0),
        t(lang, "filter_smart", value=f.get("min_smart_wallets")),
        "",
        t(lang, "paper_rules"),
        t(lang, "paper_start_size", start=p.get("starting_balance_usd") or 0,
          size=p.get("trade_size_usd") or 0),
        t(lang, "paper_risk", sl=p.get("stop_loss_pct"),
          tp=p.get("take_profit_pct"), minutes=p.get("max_hold_minutes")),
        t(lang, "paper_max_open", value=p.get("max_open_positions")),
        "",
        t(lang, "filters_change"),
    ]
    return "\n".join(lines)


def watch_text(cfg, lang="fa"):
    wallets = cfg.get("smart_money_watchlist") or []
    if not wallets:
        return t(lang, "watch_empty")
    lines = [t(lang, "watch_title")]
    for wallet in wallets:
        lines.append(f"• {wallet}")
    lines.append("")
    lines.append(t(lang, "watch_min",
                   value=cfg.get("filters", {}).get("min_smart_wallets")))
    return "\n".join(lines)


def alert_text(pos, candidate, lang="fa"):
    lines = [
        t(lang, "alert_title"),
        "",
        f"🪙 {candidate.get('name')} (${candidate.get('symbol')})",
        t(lang, "price", value=fmt_price(candidate.get("price_usd"))),
        t(lang, "liquidity", value=candidate.get("liquidity_usd") or 0),
        t(lang, "volume5", volume=candidate.get("volume_5m_usd") or 0,
          buys=candidate.get("buys_5m")),
        t(lang, "market_cap", value=candidate.get("market_cap_usd") or 0),
    ]
    if candidate.get("dexscreener_url"):
        lines.append(f"🔗 {candidate['dexscreener_url']}")
    if candidate.get("radar_score") is not None:
        lines.append(t(lang, "radar_line", score=candidate["radar_score"],
                       band=band_label(candidate.get("radar_band"), lang)))
    lines.append("")
    lines.append(t(lang, "paper_buy", size=pos["size_usd"],
                   price=fmt_price(pos["entry_price"])))
    lines.append(t(lang, "sl_tp", sl=fmt_price(pos["stop_loss_price"]),
                   tp=fmt_price(pos["take_profit_price"])))
    lines.append("")
    lines.append(t(lang, "practice_only"))
    return "\n".join(lines)


def closed_text(trade, lang="fa"):
    return t(lang, "closed_notice", symbol=trade["symbol"],
             reason=reason_label(trade.get("reason"), lang),
             pnl=trade["pnl_usd"], pct=trade["pnl_pct"])


# ------------------------------------------------------------------- bot ----

def _register_chat(state, chat_id):
    """Remember a chat so alerts can be pushed to it later."""
    chats = state.setdefault("chats", [])
    if chat_id not in chats:
        chats.append(chat_id)


def _record_cycle_hook(state, report):
    """Panel hook (tiny, no logic change): record alert records for
    newly opened positions and update the daily counters in state.
    Called once per scan cycle, right after run_cycle() returns."""
    # (a) alert records, newest last, capped at 50
    alerts = state.setdefault("recent_alerts", [])
    for pos in report.get("opened", []):
        cand = next((c for c in report.get("candidates", [])
                     if c.get("mint") == pos["mint"]), None)
        if cand is None:
            continue
        alerts.append({
            "name": cand.get("name"), "symbol": cand.get("symbol"),
            "mint": cand.get("mint"), "price_usd": cand.get("price_usd"),
            "liquidity_usd": cand.get("liquidity_usd"),
            "volume_5m_usd": cand.get("volume_5m_usd"),
            "market_cap_usd": cand.get("market_cap_usd"),
            "radar_score": cand.get("radar_score"),
            "radar_band_fa": cand.get("radar_band_fa"),
            "source": cand.get("source"),
            "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        })
    del alerts[:max(0, len(alerts) - 50)]
    # (c) recent scorings (Itachi-style panel): last ~8 scored candidates
    # with their radar sub-scores, newest last. Only candidates that
    # were actually scored (have a radar_score, no fetch error).
    scores = state.setdefault("recent_scores", [])
    for cand in report.get("candidates", []):
        if cand.get("error") or cand.get("radar_score") is None:
            continue
        scores.append({
            "name": cand.get("name"), "symbol": cand.get("symbol"),
            "mint": cand.get("mint"), "score": cand.get("radar_score"),
            "passed": bool(cand.get("passed")),
            "components": cand.get("radar_components") or [],
            "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        })
    del scores[:max(0, len(scores) - 8)]
    # (d) per-cycle activity event for the panel's activity log.
    activity = state.setdefault("recent_activity", [])
    n_passed = len([c for c in report.get("candidates", []) if c.get("passed")])
    activity.append({
        "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "tag": "اسکن",
        "text": f"SCAN found {len(report.get('candidates', []))} new candidate(s), {n_passed} passed",
    })
    del activity[:max(0, len(activity) - 30)]
    # (b) daily counters (UTC date; reset when the date changes)
    today = time.strftime("%Y-%m-%d", time.gmtime())
    daily = state.setdefault("daily", {})
    if daily.get("date") != today:
        daily.clear()
        daily.update({"date": today, "scanned": 0, "passed": 0, "buys": 0, "closes": 0})
    cands = report.get("candidates", [])
    daily["scanned"] = daily.get("scanned", 0) + len(cands)
    daily["passed"] = daily.get("passed", 0) + len([c for c in cands if c.get("passed")])
    daily["buys"] = daily.get("buys", 0) + len(report.get("opened", []))
    daily["closes"] = daily.get("closes", 0) + len(report.get("closed", []))


def main():
    token = load_token()
    if not token:
        print("❌ token.txt پیدا نشد!", file=sys.stderr)
        print("   اول با @BotFather یه ربات بساز، توکن رو بگیر و توی فایل", file=sys.stderr)
        print(f"   {TOKEN_PATH} بذار (فقط یک خط، بدون چیز اضافه).", file=sys.stderr)
        print("   بعد دوباره اجراش کن: python3 bot.py", file=sys.stderr)
        return 2

    cfg = load_config()
    state = load_state()
    # The admin is an existing user, not a first contact: seed their
    # language preference once (config "language", default fa) so
    # Telegram language detection cannot unexpectedly switch their
    # bot UI. They can still change it any time with /language.
    if ADMIN_USER_ID != "0":
        state.setdefault("user_lang", {}).setdefault(
            ADMIN_USER_ID, cfg.get("language") or "fa")
    # One-time migration: the original global portfolio becomes the
    # admin's own user portfolio (users/<admin_user_id>). Idempotent.
    if migrate_main_to_users(state):
        save_state(state)
        print("ℹ️ migrated global portfolio -> admin user portfolio")
    trade_limiter = RateLimiter(MANUAL_MAX_TRADES_PER_MIN, 60)
    tg = Telegram(token)
    me = tg.call("getMe")
    if not me.get("ok"):
        print(f"❌ توکن قبول نشد: {me.get('description')}", file=sys.stderr)
        return 2
    print(f"✅ Memeify bot started as @{me['result']['username']} — paper trading only, no real money.")

    offset = state.get("update_offset")
    last_scan = 0.0
    poll_seconds = cfg.get("scanner", {}).get("poll_seconds", 60)

    while True:
        try:
            updates = tg.get_updates(offset=offset, timeout=30)
        except KeyboardInterrupt:
            raise
        except Exception as exc:
            print(f"getUpdates error: {exc}")
            time.sleep(5)
            continue
        if not updates.get("ok"):
            print(f"getUpdates failed: {updates.get('description')}")
            time.sleep(5)
            continue
        for upd in updates.get("result", []):
            offset = upd["update_id"] + 1
            state["update_offset"] = offset
            save_state(state)
            msg = upd.get("message") or {}
            cb = upd.get("callback_query") or {}
            if cb:
                chat_id = (cb.get("message") or {}).get("chat", {}).get("id")
                sender = cb.get("from") or {}
                user_id = sender.get("id") or chat_id
                data = cb.get("data", "")
                tg.answer_callback(cb.get("id", ""))
                if not chat_id:
                    continue
                _register_chat(state, chat_id)
                lang = get_user_language(state, user_id,
                                         sender.get("language_code"))
                kb = main_keyboard(state.get("alerts_on", True), lang)
                if data == "language":
                    tg.send(chat_id, t(lang, "language_prompt"),
                            language_keyboard())
                elif data.startswith("lang:"):
                    lang = set_user_language(state, user_id,
                                             data.split(":", 1)[1])
                    save_state(state)
                    tg.send(chat_id, t(lang, "language_set"),
                            main_keyboard(state.get("alerts_on", True), lang))
                elif data == "portfolio":
                    pf = get_user_portfolio(state, chat_id, cfg)
                    tg.send(chat_id, portfolio_text(cfg, pf, lang), kb)
                elif data == "trades":
                    pf = get_user_portfolio(state, chat_id, cfg)
                    tg.send(chat_id, trades_text(pf, lang=lang), kb)
                elif data == "manual":
                    tg.send(chat_id, manual_help_text(lang), kb)
                elif data == "filters":
                    tg.send(chat_id, filters_text(cfg, lang), kb)
                elif data == "watch":
                    tg.send(chat_id, watch_text(cfg, lang), kb)
                elif data == "league":
                    entries = League(cfg).leaderboard(state)
                    tg.send(chat_id, format_leaderboard(entries, lang), kb)
                elif data == "alerts_toggle":
                    state["alerts_on"] = not state.get("alerts_on", True)
                    save_state(state)
                    tg.send(chat_id,
                            t(lang, "alerts_enabled" if state["alerts_on"]
                              else "alerts_disabled"),
                            main_keyboard(state["alerts_on"], lang))
                continue
            if not msg:
                continue
            chat_id = msg.get("chat", {}).get("id")
            sender = msg.get("from") or {}
            user_id = sender.get("id") or chat_id
            text = (msg.get("text") or "").strip()
            if not chat_id or not text.startswith("/"):
                continue
            _register_chat(state, chat_id)
            lang = get_user_language(state, user_id,
                                     sender.get("language_code"))
            parts = text.split()
            cmd = parts[0].split("@")[0]
            arg = parts[1].lower() if len(parts) > 1 else ""
            kb = main_keyboard(state.get("alerts_on", True), lang)
            if cmd in ("/start", "/help"):
                tg.send(chat_id, start_text(lang), kb)
            elif cmd == "/language":
                tg.send(chat_id, t(lang, "language_prompt"),
                        language_keyboard())
            elif cmd == "/portfolio":
                pf = get_user_portfolio(state, chat_id, cfg)
                tg.send(chat_id, portfolio_text(cfg, pf, lang), kb)
            elif cmd in ("/trades", "/mytrades"):
                pf = get_user_portfolio(state, chat_id, cfg)
                tg.send(chat_id, trades_text(pf, lang=lang), kb)
            elif cmd == "/buy":
                tg.send(chat_id, cmd_buy(cfg, state, chat_id, parts,
                                         limiter=trade_limiter, lang=lang), kb)
            elif cmd == "/sell":
                tg.send(chat_id, cmd_sell(cfg, state, chat_id, parts,
                                          limiter=trade_limiter, lang=lang), kb)
            elif cmd == "/topup":
                tg.send(chat_id, cmd_topup(cfg, state, chat_id, parts,
                                           lang=lang), kb)
            elif cmd == "/filters":
                tg.send(chat_id, filters_text(cfg, lang), kb)
            elif cmd == "/watch":
                tg.send(chat_id, watch_text(cfg, lang), kb)
            elif cmd == "/radar":
                mint = parts[1] if len(parts) > 1 else ""
                if not mint:
                    tg.send(chat_id, t(lang, "radar_usage"), kb)
                else:
                    try:
                        result = score_mint(LiveClient(cfg), mint)
                    except Exception as exc:
                        tg.send(chat_id, t(lang, "data_error", error=exc), kb)
                    else:
                        tg.send(chat_id, format_score(result, lang), kb)
            elif cmd == "/league":
                if arg == "reset":
                    League(cfg).reset(state)
                    save_state(state)
                    tg.send(chat_id, t(lang, "league_reset"), kb)
                else:
                    entries = League(cfg).leaderboard(state)
                    tg.send(chat_id, format_leaderboard(entries, lang), kb)
            elif cmd == "/alerts":
                if arg in ("on", "on✅", "روشن"):
                    state["alerts_on"] = True
                    save_state(state)
                    tg.send(chat_id, t(lang, "alerts_enabled"),
                            main_keyboard(True, lang))
                elif arg in ("off", "خاموش"):
                    state["alerts_on"] = False
                    save_state(state)
                    tg.send(chat_id, t(lang, "alerts_disabled"),
                            main_keyboard(False, lang))
                else:
                    tg.send(chat_id, t(
                        lang, "alerts_status",
                        state=t(lang, "on" if state.get("alerts_on", True)
                                else "off")), kb)
            else:
                tg.send(chat_id, t(lang, "unknown_command"), kb)

        # periodic scan cycle
        if time.time() - last_scan >= poll_seconds:
            last_scan = time.time()
            try:
                report = run_cycle(cfg, state)
            except Exception as exc:
                print(f"scan cycle error: {exc}")
                continue
            _record_cycle_hook(state, report)
            save_state(state)
            if state.get("alerts_on", True):
                for pos in report.get("opened", []):
                    cand = next((c for c in report["candidates"] if c.get("mint") == pos["mint"]), None)
                    if cand is None:
                        continue
                    # send to every chat that ever talked to the bot
                    for chat_id in state.get("chats", []):
                        tg.send(chat_id, alert_text(
                            pos, cand, get_user_language(state, chat_id)))
            for trade in report.get("closed", []):
                for chat_id in state.get("chats", []):
                    tg.send(chat_id, closed_text(
                        trade, get_user_language(state, chat_id)))
            # manual positions of OTHER users: same SL/TP/max-hold rules,
            # closed here (the admin's own are handled by run_cycle above).
            try:
                closed_by_user = update_user_portfolios(cfg, state)
                for uid, closed in closed_by_user.items():
                    for trade in closed:
                        try:
                            tg.send(int(uid), closed_text(
                                trade, get_user_language(state, uid)))
                        except Exception:
                            pass
                if closed_by_user:
                    save_state(state)
            except Exception as exc:
                print(f"user portfolios update error: {exc}")
            # smart-money copy-trade alerts (only when a watchlist exists;
            # with an empty watchlist the watcher makes zero RPC calls)
            try:
                sm_client = LiveClient(cfg)
                watcher = SmartMoneyWatcher(cfg, sm_client, state)
                if watcher.active and state.get("alerts_on", True):
                    sm = watcher.poll_once()
                    for err in sm.get("errors", []):
                        print(f"smart-money: {err}")
                    for buy in sm.get("buys", []):
                        enrich_buy(sm_client, buy)
                        for chat_id in state.get("chats", []):
                            tg.send(chat_id, format_buy_alert(
                                buy, get_user_language(state, chat_id)))
            except Exception as exc:
                print(f"smart-money poll error: {exc}")
        save_state(state)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nMemeify stopped.")
        sys.exit(0)
