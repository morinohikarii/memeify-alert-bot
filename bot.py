"""Memeify — Telegram bot (stdlib only, long polling).

Multilingual UI (fa/en/ru/zh). Commands:
  /start       welcome + glass buttons
  /portfolio   virtual balance, open positions, stats
  /trades      recent paper trades
  /alerts on|off  enable/disable alerts (or tap the button)
  /filters     current filter settings
  /watch       smart-money watchlist
  /language    choose fa/en/ru/zh
  /rules <mint|symbol> [sl%] [tp%] [trailing%]  per-position limits
  /limit buy|sell ...   limit orders (virtual)   /limits  list+cancel
  /palert <mint> <price>  price alert            /palerts list+delete
  /report      today's report (admin: +league+Itachi)
  /pnlcard     PnL share card photo of the last closed trade
  /smartadd|/smartdel|/smartlist  smart-money wallets (admin only)
  /smartdiscover|/smartcandidates  auto wallet discovery + review
                                  (admin only, GeckoTerminal heuristic)

Rug-guard + daily-report toggles live in the main glass keyboard.
Daily report ~21:00 and Friday league card ~20:00 Asia/Tehran are
sent from the main loop (guarded once per day in state).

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
import re
import sys
import time
from datetime import datetime, timezone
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
from scanner import LiveClient, best_solana_pair  # noqa: E402
from smart_money import (CLUSTER_MIN_WALLETS, SmartMoneyWatcher,  # noqa: E402
                         approve_candidate, enrich_buy, find_clusters,
                         format_buy_alert, format_cluster_alert,
                         pending_candidates, reject_candidate,
                         run_discovery)

try:  # orders.py (limit orders / price alerts / rug guard engine)
    import orders
except Exception:  # pragma: no cover - engine not deployed yet
    orders = None
try:  # per-position rules in paper.py (newer engine)
    from paper import set_position_rules
except Exception:  # pragma: no cover
    set_position_rules = None
import pnl_card  # noqa: E402
import ai_analysis  # noqa: E402
import bot_features  # noqa: E402
import bot_signals  # noqa: E402
import analysis_card  # noqa: E402
import indicators  # noqa: E402
import bsc_scanner  # noqa: E402
import copytrade  # noqa: E402
import graduation  # noqa: E402
import journal  # noqa: E402
import leaderboard as lb  # noqa: E402
import risk  # noqa: E402
import signal_channel  # noqa: E402
import whale_alerts  # noqa: E402
import majors  # noqa: E402
import report as reportmod  # noqa: E402
from storage import (MORI_USER_ID, load_config, load_state,
                     migrate_main_to_users, save_state)  # noqa: E402

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TOKEN_PATH = os.path.join(BASE_DIR, "token.txt")


def _load_panel_url():
    """Public HTTPS URL of the panel Mini App ("panel_url" in config).

    Empty/unset = panel/chart buttons fall back to plain text buttons.
    """
    try:
        return str(load_config().get("panel_url") or "").strip()
    except Exception:
        return ""


PANEL_URL = _load_panel_url()


def chart_url(panel_url=None):
    """Chart page URL derived from the panel Mini App URL (.../app)."""
    url = (PANEL_URL if panel_url is None else panel_url or "").rstrip("/")
    if not url:
        return ""
    if url.endswith("/app"):
        url = url[:-len("/app")]
    return url + "/chart"


def load_token():
    try:
        with open(TOKEN_PATH, "r", encoding="utf-8") as f:
            token = f.read().strip()
    except FileNotFoundError:
        return None
    return token or None


# ------------------------------------------------- button styles ----
# Bot API 9.4+ button "style": "primary" (blue), "success" (green),
# "danger" (red) on inline AND reply-keyboard buttons, no Premium
# needed. If an older API server ever rejects a request that carries
# a style, the style fields are stripped and the request is retried
# once (see Telegram.call), so a style can never break delivery.

def _has_style(obj):
    if isinstance(obj, dict):
        return "style" in obj or any(_has_style(v) for v in obj.values())
    if isinstance(obj, (list, tuple)):
        return any(_has_style(v) for v in obj)
    return False


def _strip_styles(obj):
    """Deep copy of a payload/markup with every button style removed."""
    if isinstance(obj, dict):
        return {k: _strip_styles(v) for k, v in obj.items()
                if k != "style"}
    if isinstance(obj, (list, tuple)):
        return [_strip_styles(v) for v in obj]
    return obj


# Rejections that have nothing to do with button style: retrying
# without style would only repeat the same failure (and for
# "not modified" would be pure noise), so they never trigger it.
_STYLE_KEEP_ERRORS = (
    "message is not modified", "message to edit not found",
    "message can't be edited", "message to delete not found",
    "message_id_invalid", "message identifier is not specified",
    "chat not found", "bot was blocked", "user is deactivated",
    "bot can't initiate conversation",
)


def _style_rejected(description):
    desc = str(description or "").lower()
    if any(keep in desc for keep in _STYLE_KEEP_ERRORS):
        return False
    return any(word in desc for word in (
        "style", "can't parse", "cannot parse", "parse reply markup",
        "unknown field", "unsupported", "bad request"))


class Telegram:
    def __init__(self, token):
        self.base = f"https://api.telegram.org/bot{token}"

    def _raw_call(self, method, payload=None):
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

    def call(self, method, payload=None):
        result = self._raw_call(method, payload)
        if payload and not result.get("ok") and _has_style(payload) \
                and _style_rejected(result.get("description")):
            print(f"style fallback: {method} rejected "
                  f"({result.get('description')}); "
                  "retrying once without button style")
            result = self._raw_call(method, _strip_styles(payload))
        return result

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

    # ------------------------------------------- edit-in-place nav ----
    def edit_text(self, chat_id, message_id, text, reply_markup=None):
        payload = {"chat_id": chat_id, "message_id": message_id,
                   "text": text}
        if reply_markup:
            payload["reply_markup"] = reply_markup
        return self.call("editMessageText", payload)

    def edit_caption(self, chat_id, message_id, caption,
                     reply_markup=None):
        payload = {"chat_id": chat_id, "message_id": message_id,
                   "caption": caption[:1024]}
        if reply_markup:
            payload["reply_markup"] = reply_markup
        return self.call("editMessageCaption", payload)

    def edit_markup(self, chat_id, message_id, reply_markup):
        return self.call("editMessageReplyMarkup", {
            "chat_id": chat_id, "message_id": message_id,
            "reply_markup": reply_markup})

    def delete(self, chat_id, message_id):
        return self.call("deleteMessage", {"chat_id": chat_id,
                                           "message_id": message_id})

    def try_delete(self, chat_id, message_id):
        """Best-effort delete (e.g. the user's bottom-menu press);
        any failure is ignored, never raised."""
        try:
            return self.delete(chat_id, message_id)
        except Exception:
            return {"ok": False, "description": "delete failed"}

    def show(self, chat_id, text, reply_markup=None, edit_message=None):
        """Menu navigation: edit the tapped message in place when
        possible, else send a fresh one. ``edit_message`` is the
        callback query's message dict (or None for a plain send).

        Photo/caption messages are caption-edited (only when the new
        text fits a caption); a reply keyboard can never ride an
        edit, so that always sends. "message is not modified" counts
        as success (no duplicate); any other edit failure (too old,
        deleted, can't edit) falls back to sending new. Never raises.
        """
        if isinstance(edit_message, dict) \
                and edit_message.get("message_id") \
                and not (reply_markup and "keyboard" in reply_markup):
            message_id = edit_message["message_id"]
            result = None
            try:
                if any(edit_message.get(k) for k in
                       ("photo", "document", "animation", "video")):
                    if len(text) <= 1024:
                        result = self.edit_caption(
                            chat_id, message_id, text, reply_markup)
                elif reply_markup and text == edit_message.get("text"):
                    result = self.edit_markup(chat_id, message_id,
                                              reply_markup)
                else:
                    result = self.edit_text(chat_id, message_id, text,
                                            reply_markup)
            except Exception:
                result = None
            if result and result.get("ok"):
                return result
            desc = str((result or {}).get("description") or "").lower()
            if "message is not modified" in desc:
                return result
        return self.send(chat_id, text, reply_markup)

    def send_photo_url(self, chat_id, photo_url, caption=None,
                       reply_markup=None):
        """sendPhoto by URL (Telegram fetches it)."""
        payload = {"chat_id": chat_id, "photo": photo_url}
        if caption:
            payload["caption"] = caption[:1024]
        if reply_markup:
            payload["reply_markup"] = reply_markup
        return self.call("sendPhoto", payload)

    def send_photo(self, chat_id, png_bytes, caption=None, reply_markup=None):
        """sendPhoto with a stdlib multipart/form-data body. Same
        style fallback as call(): a style rejection retries once
        with the styles stripped."""
        def attempt(markup):
            boundary = "----memeify" + str(int(time.time() * 1000))
            parts = []

            def field(name, value):
                parts.append(
                    f"--{boundary}\r\nContent-Disposition: form-data; "
                    f'name="{name}"\r\n\r\n{value}\r\n'.encode("utf-8"))

            field("chat_id", str(chat_id))
            if caption:
                field("caption", caption[:1024])
            if markup:
                field("reply_markup", json.dumps(markup))
            parts.append(
                f"--{boundary}\r\nContent-Disposition: form-data; "
                'name="photo"; filename="pnl-card.png"\r\n'
                "Content-Type: image/png\r\n\r\n".encode("utf-8"))
            parts.append(png_bytes)
            parts.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))
            req = urllib.request.Request(
                self.base + "/sendPhoto", data=b"".join(parts),
                headers={"Content-Type":
                         f"multipart/form-data; boundary={boundary}"})
            try:
                with urllib.request.urlopen(req, timeout=35) as resp:
                    return json.load(resp)
            except urllib.error.HTTPError as exc:
                try:
                    return json.load(exc)
                except Exception:
                    return {"ok": False,
                            "description": f"HTTP {exc.code}"}
            except Exception as exc:
                return {"ok": False, "description": str(exc)}

        result = attempt(reply_markup)
        if reply_markup and not result.get("ok") \
                and _has_style(reply_markup) \
                and _style_rejected(result.get("description")):
            print(f"style fallback: sendPhoto rejected "
                  f"({result.get('description')}); "
                  "retrying once without button style")
            result = attempt(_strip_styles(reply_markup))
        return result


# ------------------------------------------------------------ keyboards ----

def _toggle_btn(text, callback_data, on, danger_when_off=True):
    """State-coloured toggle: green while on; red while off only
    where off means unprotected/unalerted (alerts, rug guard) —
    the daily report stays neutral when off."""
    btn = {"text": text, "callback_data": callback_data}
    if on:
        btn["style"] = "success"
    elif danger_when_off:
        btn["style"] = "danger"
    return btn


def main_keyboard(alerts_on, lang="fa", rug_on=False, daily_on=False,
                  mode="meme"):
    # Colour scheme (Bot API 9.4 styles, tasteful, not everything):
    # primary = main CTA (panel/mini-app, portfolio); toggles carry
    # their state colour; plain navigation stays uncoloured.
    toggle = t(lang, "btn_alerts_on" if alerts_on else "btn_alerts_off")
    rows = []
    if PANEL_URL:
        rows.append([{"text": t(lang, "btn_panel"),
                      "web_app": {"url": PANEL_URL}, "style": "primary"}])
    if mode == "majors":
        rows += [
            [{"text": majors.mt(lang, "btn_market"),
              "callback_data": "market", "style": "primary"}],
            [{"text": t(lang, "btn_portfolio"),
              "callback_data": "portfolio", "style": "primary"},
             {"text": t(lang, "btn_trades"), "callback_data": "trades"}],
            [{"text": t(lang, "btn_leaderboard"),
              "callback_data": "leaderboard"},
             {"text": t(lang, "btn_journal"), "callback_data": "journal"}],
            [{"text": t(lang, "btn_manual"), "callback_data": "manual"}],
            [{"text": indicators.it(lang, "btn_analysis"),
              "callback_data": "analysis", "style": "primary"},
             {"text": indicators.it(lang, "btn_signals"),
              "callback_data": "signals"}],
            [{"text": ai_analysis.at(lang, "btn_ai"),
              "callback_data": "aianalysis", "style": "primary"}],
            [{"text": t(lang, "btn_report"), "callback_data": "report"},
             {"text": t(lang, "btn_pnlcard"),
              "callback_data": "pnlcard"}],
            [{"text": t(lang, "btn_limits"), "callback_data": "limits"},
             {"text": t(lang, "btn_palerts"),
              "callback_data": "palerts"}],
            [_toggle_btn(t(lang, "btn_daily_on" if daily_on
                           else "btn_daily_off"),
                         "daily_toggle", daily_on, danger_when_off=False)],
            [_toggle_btn(toggle, "alerts_toggle", alerts_on)],
            [{"text": t(lang, "btn_language"),
              "callback_data": "language"}],
        ]
        return {"inline_keyboard": rows}
    return {"inline_keyboard": rows + [
        [{"text": t(lang, "btn_portfolio"), "callback_data": "portfolio",
          "style": "primary"},
         {"text": t(lang, "btn_trades"), "callback_data": "trades"}],
        [{"text": t(lang, "btn_filters"), "callback_data": "filters"},
         {"text": t(lang, "btn_watch"), "callback_data": "watch"}],
        [{"text": t(lang, "btn_league"), "callback_data": "league"},
         {"text": t(lang, "btn_leaderboard"),
          "callback_data": "leaderboard"}],
        [{"text": t(lang, "btn_copytrade"),
          "callback_data": "copytrade"},
         {"text": t(lang, "btn_journal"), "callback_data": "journal"}],
        [{"text": t(lang, "btn_manual"), "callback_data": "manual"}],
        [{"text": indicators.it(lang, "btn_analysis"),
          "callback_data": "analysis", "style": "primary"},
         {"text": indicators.it(lang, "btn_signals"),
          "callback_data": "signals"}],
        [{"text": ai_analysis.at(lang, "btn_ai"),
          "callback_data": "aianalysis", "style": "primary"}],
        [{"text": t(lang, "btn_report"), "callback_data": "report"},
         {"text": t(lang, "btn_pnlcard"), "callback_data": "pnlcard"}],
        [{"text": t(lang, "btn_limits"), "callback_data": "limits"},
         {"text": t(lang, "btn_palerts"), "callback_data": "palerts"}],
        [_toggle_btn(t(lang, "btn_rug_on" if rug_on else "btn_rug_off"),
                     "rug_toggle", rug_on)],
        [_toggle_btn(t(lang, "btn_daily_on" if daily_on
                       else "btn_daily_off"),
                     "daily_toggle", daily_on, danger_when_off=False)],
        [_toggle_btn(toggle, "alerts_toggle", alerts_on)],
        [{"text": t(lang, "btn_language"), "callback_data": "language"}],
    ]}


def _peek_portfolio(state, user_id):
    """Existing portfolio dict or None — never creates one."""
    users = (state or {}).get("users") or {}
    pf = users.get(str(user_id))
    if pf is None and str(user_id) == MORI_USER_ID and \
            (state or {}).get("balance_usd") is not None:
        return state  # pre-migration: top level is Mori's portfolio
    return pf if isinstance(pf, dict) else None


def get_setting(pf, key, default=False):
    """orders.get_settings wrapper (defensive if orders.py missing)."""
    if not isinstance(pf, dict):
        return default
    if orders is not None:
        try:
            return bool(orders.get_settings(pf).get(key, default))
        except Exception:
            pass
    settings = pf.get("settings") or {}
    return bool(settings.get(key, default))


def set_setting(pf, key, value):
    if orders is not None:
        _settings, err = orders.set_setting(pf, key, bool(value))
        return err
    pf.setdefault("settings", {})[key] = bool(value)
    return None


def kb_for(cfg, state, user_id, lang):
    """Main keyboard reflecting this user's rug/daily toggles."""
    pf = _peek_portfolio(state, user_id)
    return main_keyboard(state.get("alerts_on", True), lang,
                         rug_on=get_setting(pf, "rug_auto_exit"),
                         daily_on=get_setting(pf, "daily_report"),
                         mode=majors.mode_of(cfg))


def portfolio_keyboard(pf, lang="fa"):
    """Per-position «🎯 حدها» buttons + PnL card + back to menu."""
    rows = []
    for pos in (pf or {}).get("positions", []) or []:
        rows.append([{"text": f"{t(lang, 'btn_rules')} {pos.get('symbol') or '?'}",
                      "callback_data": f"rules:{pos.get('mint')}"}])
    rows.append([{"text": t(lang, "btn_pnlcard"), "callback_data": "pnlcard",
                  "style": "primary"},
                 {"text": t(lang, "btn_back_menu"),
                  "callback_data": "start_menu"}])
    return {"inline_keyboard": rows}


def rules_keyboard(mint, lang="fa"):
    """Preset SL / TP / trailing choices for one position."""
    def btn(label, kind, value, style=None):
        button = {"text": label,
                  "callback_data": f"rule:{mint}:{kind}:{value}"}
        if style:
            button["style"] = style
        return button
    return {"inline_keyboard": [
        [btn("SL -5%", "sl", -5, "danger"), btn("SL -8%", "sl", -8, "danger"),
         btn("SL -15%", "sl", -15, "danger")],
        [btn("TP +25%", "tp", 25, "success"),
         btn("TP +50%", "tp", 50, "success"),
         btn("TP +100%", "tp", 100, "success")],
        [btn(t(lang, "btn_trailing_off"), "trailing", 0),
         btn("Trailing 5%", "trailing", 5),
         btn("Trailing 10%", "trailing", 10)],
        [{"text": t(lang, "btn_back_portfolio"), "callback_data": "portfolio"}],
    ]}


def limits_keyboard(order_list, lang="fa"):
    rows = [[{"text": f"{t(lang, 'btn_cancel_order')} "
                      f"{o.get('symbol') or '?'} ({o.get('id')})",
              "callback_data": f"limit_cancel:{o.get('id')}",
              "style": "danger"}]
            for o in order_list or []]
    rows.append([{"text": t(lang, "btn_back_menu"),
                  "callback_data": "start_menu"}])
    return {"inline_keyboard": rows}


def palerts_keyboard(alert_list, lang="fa"):
    rows = [[{"text": f"{t(lang, 'btn_delete_alert')} "
                      f"{a.get('symbol') or '?'} ({a.get('id')})",
              "callback_data": f"palert_del:{a.get('id')}",
              "style": "danger"}]
            for a in alert_list or []]
    rows.append([{"text": t(lang, "btn_back_menu"),
                  "callback_data": "start_menu"}])
    return {"inline_keyboard": rows}


def language_keyboard(lang="fa"):
    """Glass-button language picker (callback data is language-only)
    plus a back-to-menu row, since navigation now edits in place."""
    return {"inline_keyboard": [
        [{"text": LANGUAGE_NAMES["fa"], "callback_data": "lang:fa"},
         {"text": LANGUAGE_NAMES["en"], "callback_data": "lang:en"}],
        [{"text": LANGUAGE_NAMES["ru"], "callback_data": "lang:ru"},
         {"text": LANGUAGE_NAMES["zh"], "callback_data": "lang:zh"}],
        [{"text": t(lang, "btn_back_menu"), "callback_data": "start_menu"}],
    ]}


# Persistent bottom-of-screen reply keyboard: ONE big full-width
# plain-text «🚩 منوی اصلی» button (Mori's correction, 12 Dec 2026 —
# alert messages bury the inline menu, and an 8-button grid was
# not what he wanted). It must NOT open the mini-app: pressing it
# sends the label as a message and runs exactly the /start handler,
# bringing the inline glass menu back up. The mini-app stays on the
# inline «📱 پنل و مینی‌اپ» button in main_keyboard().
REPLY_ACTIONS = ("menu",)


def reply_keyboard(lang="fa"):
    """ReplyKeyboardMarkup with a single plain-text «🚩 منوی اصلی»
    button. Never a web_app button — its press is handled as /start."""
    return {"keyboard": [[{"text": t(lang, "rk_menu"),
                            "style": "primary"}]],
            "resize_keyboard": True, "is_persistent": True}


def reply_action(text):
    """Map a pressed reply-keyboard label (any of the 4 languages)
    to its action name, or None."""
    text = (text or "").strip()
    for lang in ("fa", "en", "ru", "zh"):
        for action in REPLY_ACTIONS:
            if text == t(lang, "rk_" + action):
                return action
    return None


# -------------------------------------------------------------- messages ----

def fmt_price(p):
    if p is None:
        return "؟"
    return f"${p:.8f}" if p < 0.01 else f"${p:,.4f}"


CFG = {}


def start_text(lang="fa"):
    if majors.mode_of(CFG) == "majors":
        return majors.mt(lang, "start")
    text = t(lang, "start") + "\n\n" + t(lang, "start_new")
    if PANEL_URL:
        text = text.replace("{panel_url}", PANEL_URL)
    else:
        text = "\n".join(ln for ln in text.split("\n")
                         if "{panel_url}" not in ln)
    return text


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
            lines.append("   " + rules_line(pos, cfg, lang))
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
    if majors.mode_of(CFG) == "majors":
        return majors.mt(lang, "manual_help")
    return (t(lang, "manual_help") + "\n\n" + t(lang, "help_new")
            + "\n" + t(lang, "disc_help") + "\n" + t(lang, "disc_limits"))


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
    resized = None
    rsettings = risk.peek_settings(state, user_id)
    if risk.should_apply_to_manual(rsettings):
        score = quote.get("radar_score")
        if score is None and (quote.get("chain") or "solana") == "solana":
            try:
                score = (score_mint(client or LiveClient(cfg), mint)
                         or {}).get("score")
            except Exception:
                score = None
        sized, _reason = risk.size_position(
            risk.portfolio_equity(pf), risk.open_exposure_usd(pf),
            score, rsettings)
        if sized <= 0:
            return t(lang, "risk_skip", score=score)
        usd = sized
        resized = sized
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
        *([t(lang, "risk_resized", usd=resized)] if resized else []),
        *([t(lang, "chain_line", chain="BSC")]
          if pos.get("chain") == "bsc" else []),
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
    copytrade.record_copy_close_trade(state, user_id, trade)
    journal.attach_close_pnl(state, user_id, trade["mint"],
                             trade["pnl_pct"])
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


def merged_watchlist(cfg, state=None):
    """Config watchlist + admin-added state["smart_watchlist"], deduped."""
    wallets = list((cfg or {}).get("smart_money_watchlist") or [])
    wallets += list((state or {}).get("smart_watchlist") or [])
    seen, out = set(), []
    for wallet in wallets:
        if wallet and wallet not in seen:
            seen.add(wallet)
            out.append(wallet)
    return out


def watch_text(cfg, lang="fa", state=None):
    wallets = merged_watchlist(cfg, state)
    if not wallets:
        return t(lang, "watch_empty") + "\n\n" + t(lang, "smart_hint")
    lines = [t(lang, "watch_title")]
    for wallet in wallets:
        lines.append(f"• {wallet}")
    lines.append("")
    lines.append(t(lang, "smart_hint"))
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
    # DexScreener enrichment (defensive .get — fields may be absent):
    # profile socials/website (max 3) + paid-boost caution.
    if candidate.get("has_profile"):
        links = []
        for link in (candidate.get("links") or [])[:3]:
            if isinstance(link, dict) and link.get("url"):
                label = link.get("type") or "link"
                links.append(f"{label}: {link['url']}")
        if links:
            lines.append(t(lang, "alert_links", links=" · ".join(links)))
    if candidate.get("boosted"):
        lines.append(t(lang, "alert_boosted"))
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


def send_alert(tg, chat_id, pos, candidate, lang="fa"):
    """Send a new-coin alert; photo (icon/header) when available and
    the text fits a caption, else plain text. Photo failure NEVER
    breaks delivery: any non-ok photo result falls back to text."""
    text = alert_text(pos, candidate, lang)
    photo = candidate.get("header_url") or candidate.get("icon_url")
    if photo and str(photo).startswith("https://") and len(text) <= 1024:
        try:
            result = tg.send_photo_url(chat_id, photo, text)
        except Exception:
            result = None
        if result and result.get("ok"):
            return result
    return tg.send(chat_id, text)


def closed_text(trade, lang="fa"):
    return t(lang, "closed_notice", symbol=trade["symbol"],
             reason=reason_label(trade.get("reason"), lang),
             pnl=trade["pnl_usd"], pct=trade["pnl_pct"])


# ------------------------------------------- rules / orders / alerts ----

BASE58_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")


def is_admin(cfg, user_id):
    return reportmod.is_admin(cfg, user_id)


def admin_id_of(cfg):
    return str(cfg.get("admin_user_id") or MORI_USER_ID)


def notify_admin(cfg):
    """Config flag "notify_admin" (default True).

    Dual-instance deployments run the same code under two bot handles
    with fully separate state. The secondary instance sets
    "notify_admin": false so the admin's broadcast alerts, daily
    report and weekly league card come only from the primary bot,
    while the secondary's own users still get their alerts (and the
    admin still gets events for his own secondary portfolio)."""
    return bool(cfg.get("notify_admin", True))


def broadcast_chats(cfg, state):
    """Chat ids that receive broadcast alerts on this instance."""
    chats = list(state.get("chats", []) or [])
    if not notify_admin(cfg):
        admin = admin_id_of(cfg)
        chats = [c for c in chats if str(c) != admin]
    return chats


def push_lang(cfg, state, user_id):
    """Language for push notifications; admin Mori always Persian."""
    if is_admin(cfg, user_id):
        return "fa"
    return get_user_language(state, user_id)


def _find_position(pf, key):
    key = (key or "").strip()
    for pos in (pf or {}).get("positions", []) or []:
        if pos.get("mint") == key or \
                (pos.get("symbol") or "").lower() == key.lower():
            return pos
    return None


def _pct_of(price, entry):
    if not price or not entry:
        return None
    return (float(price) / float(entry) - 1.0) * 100.0


def rules_line(pos, cfg=None, lang="fa"):
    """Current sl/tp/trailing of a position as one localized line."""
    entry = pos.get("entry_price")
    sl = pos.get("sl_pct")
    if sl is None:
        sl = _pct_of(pos.get("stop_loss_price"), entry)
    tp = pos.get("tp_pct")
    if tp is None:
        tp = _pct_of(pos.get("take_profit_price"), entry)
    trailing = pos.get("trailing_pct")
    return t(lang, "rules_line",
             sl=f"{sl:+.1f}" if sl is not None else "?",
             tp=f"{tp:+.1f}" if tp is not None else "?",
             trailing=(f"{float(trailing):.1f}%"
                       if trailing else t(lang, "trailing_off_word")))


def _apply_rules(cfg, pf, mint, sl=None, tp=None, trailing=None):
    """paper.set_position_rules, with a local fallback for old engines."""
    if set_position_rules is not None:
        return set_position_rules(cfg, pf, mint, sl_pct=sl, tp_pct=tp,
                                  trailing_pct=trailing)
    pos = _find_position(pf, mint)  # pragma: no cover - old engine only
    if pos is None:
        return None, "این کوین رو نداری (پوزیشن بازی برایش نیست)"
    if sl is not None:
        pos["sl_pct"] = sl
    if tp is not None:
        pos["tp_pct"] = tp
    if trailing is not None:
        pos["trailing_pct"] = trailing or None
    entry = pos.get("entry_price") or 0
    if entry and pos.get("sl_pct") is not None:
        pos["stop_loss_price"] = entry * (1 + pos["sl_pct"] / 100.0)
    if entry and pos.get("tp_pct") is not None:
        pos["take_profit_price"] = entry * (1 + pos["tp_pct"] / 100.0)
    return pos, None


def cmd_rules(cfg, state, user_id, parts, lang="fa"):
    """Handle /rules <mint|symbol> [sl%] [tp%] [trailing%].
    '-' keeps a value unchanged; trailing 0 = off; a positive SL is
    read as its negative ( /rules ABC 5 == -5 )."""
    if len(parts) < 2:
        return t(lang, "rules_usage")
    pf = get_user_portfolio(state, user_id, cfg)
    pos = _find_position(pf, parts[1])
    if pos is None:
        return t(lang, "not_owned")
    values = []
    for raw in parts[2:5]:
        if raw == "-":
            values.append(None)
            continue
        try:
            values.append(float(raw.rstrip("%")))
        except ValueError:
            return t(lang, "rules_number")
    if not values or all(v is None for v in values):
        return t(lang, "rules_current", symbol=pos.get("symbol"),
                 line=rules_line(pos, cfg, lang))
    sl, tp, trailing = (values + [None, None, None])[:3]
    if sl is not None and sl > 0:
        sl = -sl
    pos, err = _apply_rules(cfg, pf, pos["mint"], sl, tp, trailing)
    if err:
        return f"❌ {translate_error(err, lang)}"
    return t(lang, "rules_set", symbol=pos.get("symbol"),
             line=rules_line(pos, cfg, lang))


def apply_rule_preset(cfg, state, user_id, mint, kind, value, lang="fa"):
    """Glass-button preset: kind sl|tp|trailing, numeric value."""
    pf = get_user_portfolio(state, user_id, cfg)
    pos = _find_position(pf, mint)
    if pos is None:
        return t(lang, "not_owned")
    kwargs = {"sl": None, "tp": None, "trailing": None}
    if kind not in kwargs:
        return t(lang, "rules_usage")
    kwargs[kind] = float(value)
    pos, err = _apply_rules(cfg, pf, mint, **kwargs)
    if err:
        return f"❌ {translate_error(err, lang)}"
    return t(lang, "rules_set", symbol=pos.get("symbol"),
             line=rules_line(pos, cfg, lang))


def _usd_label(usd, lang="fa"):
    if isinstance(usd, (int, float)):
        return f"${float(usd):,.2f}"
    return t(lang, "all_word")


def cmd_limit(cfg, state, user_id, parts, client=None, lang="fa"):
    """Handle /limit buy <mint> <usd> <trigger> [ttl_hours] and
    /limit sell <mint|symbol> <usd|all> <trigger> [ttl_hours]."""
    if orders is None:
        return t(lang, "feature_unavailable")
    if len(parts) < 5 or parts[1].lower() not in ("buy", "sell"):
        return t(lang, "limit_usage")
    side = parts[1].lower()
    pf = get_user_portfolio(state, user_id, cfg)
    if side == "buy":
        mint = parts[2].strip()
        quote, err = fetch_live_quote(cfg, mint, client)
        if err:
            return f"❌ {translate_error(err, lang)}"
        symbol = quote.get("symbol") or "?"
        mint = quote.get("mint") or mint
        try:
            usd = float(parts[3])
        except ValueError:
            return t(lang, "limit_number")
    else:
        pos = _find_position(pf, parts[2])
        if pos is None:
            return t(lang, "not_owned")
        mint, symbol = pos["mint"], pos.get("symbol") or "?"
        if parts[3].lower() in ("all", "همه"):
            usd = "all"
        else:
            try:
                usd = float(parts[3])
            except ValueError:
                return t(lang, "limit_number")
    try:
        trigger = float(parts[4])
        ttl = float(parts[5]) if len(parts) > 5 else None
    except ValueError:
        return t(lang, "limit_number")
    order, err = orders.add_limit_order(cfg, pf, mint, symbol, side, usd,
                                        trigger, ttl_hours=ttl)
    if err:
        return f"❌ {translate_error(err, lang)}"
    return t(lang, "limit_set", side=t(lang, "side_" + side),
             symbol=symbol, usd=_usd_label(order.get("usd"), lang),
             trigger=fmt_price(order.get("trigger_price")))


def _fmt_expiry(ms):
    if not ms:
        return "—"
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime(
        "%Y-%m-%d %H:%M UTC")


def limits_text(cfg, state, user_id, lang="fa"):
    if orders is None:
        return t(lang, "feature_unavailable"), []
    pf = get_user_portfolio(state, user_id, cfg)
    order_list = orders.list_limit_orders(pf)
    if not order_list:
        return t(lang, "limits_empty"), []
    lines = [t(lang, "limits_title")]
    for o in order_list:
        lines.append(t(lang, "limit_line",
                       side=t(lang, "side_" + str(o.get("side"))),
                       symbol=o.get("symbol") or "?",
                       usd=_usd_label(o.get("usd"), lang),
                       trigger=fmt_price(o.get("trigger_price")),
                       expires=_fmt_expiry(o.get("expires_at_ms"))))
    return "\n".join(lines), order_list


def cmd_palert(cfg, state, user_id, parts, client=None, lang="fa"):
    """Handle /palert <mint> <target_price>; direction is automatic."""
    if orders is None:
        return t(lang, "feature_unavailable")
    if len(parts) < 3:
        return t(lang, "palert_usage")
    try:
        target = float(parts[2])
    except ValueError:
        return t(lang, "palert_number")
    mint = parts[1].strip()
    quote, err = fetch_live_quote(cfg, mint, client)
    if err:
        return f"❌ {translate_error(err, lang)}"
    direction = "above" if target > quote["price_usd"] else "below"
    pf = get_user_portfolio(state, user_id, cfg)
    alert, err = orders.add_price_alert(cfg, pf, quote.get("mint") or mint,
                                        quote.get("symbol") or "?",
                                        target, direction)
    if err:
        return f"❌ {translate_error(err, lang)}"
    return t(lang, "palert_set", symbol=alert.get("symbol"),
             direction=t(lang, "direction_" + direction),
             target=fmt_price(target),
             current=fmt_price(quote["price_usd"]))


def palerts_text(cfg, state, user_id, lang="fa"):
    if orders is None:
        return t(lang, "feature_unavailable"), []
    pf = get_user_portfolio(state, user_id, cfg)
    alert_list = orders.list_price_alerts(pf)
    if not alert_list:
        return t(lang, "palerts_empty"), []
    lines = [t(lang, "palerts_title")]
    for a in alert_list:
        lines.append(t(lang, "palert_line", symbol=a.get("symbol") or "?",
                       direction=t(lang, "direction_"
                                   + str(a.get("direction"))),
                       target=fmt_price(a.get("target_price"))))
    return "\n".join(lines), alert_list


def toggle_setting(cfg, state, user_id, key, lang="fa"):
    """Flip rug_auto_exit / daily_report; returns (new_value, text)."""
    pf = get_user_portfolio(state, user_id, cfg)
    new_value = not get_setting(pf, key)
    err = set_setting(pf, key, new_value)
    if err:
        return get_setting(pf, key), f"❌ {translate_error(err, lang)}"
    msg_key = {"rug_auto_exit": ("rug_on_msg", "rug_off_msg"),
               "daily_report": ("daily_on_msg", "daily_off_msg")}[key]
    return new_value, t(lang, msg_key[0] if new_value else msg_key[1])


def event_text(event, lang="fa"):
    """Localized notification for one orders.check_orders_and_alerts
    event (limit_*, price_alert, rug_alert, rug_exit)."""
    kind = event.get("kind")
    symbol = event.get("symbol") or "?"
    order = event.get("order") or {}
    if kind == "limit_filled":
        trade = event.get("trade") or {}
        usd = order.get("usd")
        if not isinstance(usd, (int, float)) and trade.get("size_usd"):
            usd = trade["size_usd"]
        return t(lang, "limit_filled",
                 side=t(lang, "side_" + str(order.get("side", "buy"))),
                 symbol=symbol, usd=_usd_label(usd, lang),
                 price=fmt_price(event.get("price")))
    if kind == "limit_failed":
        return t(lang, "limit_failed", symbol=symbol,
                 error=translate_error(event.get("error") or "", lang))
    if kind == "limit_expired":
        return t(lang, "limit_expired",
                 side=t(lang, "side_" + str(order.get("side", "buy"))),
                 symbol=symbol,
                 trigger=fmt_price(order.get("trigger_price")))
    if kind == "price_alert":
        alert = event.get("alert") or {}
        return t(lang, "price_alert_hit", symbol=symbol,
                 direction=t(lang, "direction_"
                             + str(alert.get("direction", "above"))),
                 target=fmt_price(alert.get("target_price")),
                 price=fmt_price(event.get("price")))
    if kind == "rug_alert":
        entry = float(event.get("entry_liquidity_usd") or 0)
        liq = float(event.get("liquidity_usd") or 0)
        drop = (1 - liq / entry) * 100 if entry else 0
        return t(lang, "rug_alert", symbol=symbol, liquidity=liq,
                 entry_liquidity=entry, drop=drop)
    if kind == "rug_exit":
        trade = event.get("trade") or {}
        return t(lang, "rug_exit", symbol=symbol,
                 liquidity=float(event.get("liquidity_usd") or 0),
                 pnl=float(trade.get("pnl_usd") or 0),
                 pct=float(trade.get("pnl_pct") or 0))
    return t(lang, "event_unknown", kind=kind, symbol=symbol)


def _fetch_prices(cfg, mints, client=None):
    """Batched DexScreener prices+liquidities: (prices, liquidities).
    One call per <=30 mints (DexScreener limit); no mints -> no call.
    Fail-soft: a failed chunk just yields missing prices."""
    prices, liquidities = {}, {}
    mints = [m for m in dict.fromkeys(mints or []) if m]
    prices.update(majors.prices_for_mints(mints))
    mints = [m for m in mints if not majors.symbol_of_mint(m)]
    if not mints:
        return prices, liquidities
    if client is None:
        client = LiveClient(cfg)
    for i in range(0, len(mints), 30):
        chunk = mints[i:i + 30]
        try:
            pairs = client.token_pairs_multi(chunk) or []
        except Exception:
            continue
        by_mint = {}
        for pair in pairs:
            base = (pair.get("baseToken") or {}).get("address")
            if base in chunk:
                by_mint.setdefault(base, []).append(pair)
        for mint in chunk:
            best = best_solana_pair(by_mint.get(mint) or [])
            if best is None:
                continue
            try:
                prices[mint] = float(best.get("priceUsd"))
            except (TypeError, ValueError):
                pass
            liq = (best.get("liquidity") or {}).get("usd")
            if liq is not None:
                try:
                    liquidities[mint] = float(liq)
                except (TypeError, ValueError):
                    pass
    return prices, liquidities


def process_orders_cycle(cfg, state, client=None):
    """Batch-fetch prices+liquidity for orders.relevant_mints(state)
    (skipped entirely when no mints are relevant), run the
    orders/rug-guard check, return the events. Caller notifies users
    and saves state when events exist."""
    if orders is None:
        return []
    mints = orders.relevant_mints(state)
    if not mints:
        return []
    prices, liquidities = _fetch_prices(cfg, mints, client)
    return orders.check_orders_and_alerts(cfg, state, prices, liquidities)


# ------------------------------------------------- report / pnl card ----

def _open_mints(state):
    mints = []
    for pf in (state.get("users") or {}).values():
        if isinstance(pf, dict):
            mints += [p.get("mint") for p in pf.get("positions") or []]
    league = (state.get("league") or {}).get("portfolios") or {}
    for pf in league.values():
        if isinstance(pf, dict):
            mints += [p.get("mint") for p in pf.get("positions") or []]
    return mints


def cmd_report(cfg, state, user_id, sender_id=None, lang="fa",
               client=None, fetch_prices=True):
    admin = is_admin(cfg, sender_id if sender_id is not None else user_id)
    if admin:
        lang = "fa"  # admin Mori always gets Persian
    prices = {}
    if fetch_prices:
        prices, _liq = _fetch_prices(cfg, _open_mints(state), client)
    return reportmod.build_daily_report(cfg, state, user_id, prices=prices,
                                        lang=lang, admin=admin)


def pnlcard_payload(cfg, state, user_id, lang="fa"):
    """(png_bytes, caption) or (None, friendly_message)."""
    pf = get_user_portfolio(state, user_id, cfg)
    trades = pf.get("trades", []) or []
    if trades:
        trade = trades[-1]
        caption = t(lang, "pnlcard_caption", symbol=trade.get("symbol"),
                    pnl=float(trade.get("pnl_usd") or 0),
                    pct=float(trade.get("pnl_pct") or 0))
        return pnl_card.render_pnl_card(trade), caption
    if pf.get("positions"):
        stats = PaperEngine(cfg, pf).stats()
        caption = t(lang, "pnlcard_portfolio_caption",
                    equity=stats["equity_usd"], ret=stats["total_return_pct"])
        return pnl_card.render_portfolio_card(stats), caption
    return None, t(lang, "pnlcard_none")


def is_full_close(pf, trade):
    """True when `trade` closed the whole position (not a partial).

    Partial manual sells carry reason "manual_partial" and leave the
    position open; everything else (TP/SL/trailing/max-hold/manual
    full/rug-guard/limit-sell fill) removes it. The position check
    guards the limit-sell-partial case (reason "manual" but the
    position shrank instead of closing)."""
    if not trade or trade.get("reason") == "manual_partial":
        return False
    mint = trade.get("mint")
    return not any(p.get("mint") == mint
                   for p in (pf or {}).get("positions", []) or [])


def send_pnl_card(tg, cfg, state, user_id, trade, lang=None):
    """Auto-send the PnL card for one closed trade. Best-effort.

    Called whenever a position fully closes (auto TP/SL/trailing,
    manual full sell, rug-guard exit, limit-sell fill). Partial
    sells get no card. On a notify_admin=false instance the admin
    gets no card either (his cards come from the primary bot).
    Any failure is swallowed — closing must never break on a card.
    Returns True when a card was sent."""
    try:
        if not trade:
            return False
        if is_admin(cfg, user_id) and not notify_admin(cfg):
            return False
        lang = lang or push_lang(cfg, state, user_id)
        caption = t(lang, "pnlcard_caption", symbol=trade.get("symbol"),
                    pnl=float(trade.get("pnl_usd") or 0),
                    pct=float(trade.get("pnl_pct") or 0))
        tg.send_photo(int(user_id), pnl_card.render_pnl_card(trade),
                      caption)
        return True
    except Exception as exc:
        print(f"pnl card send error: {exc}")
        return False


def maybe_send_scheduled(cfg, state, tg, now=None):
    """Daily (~21:00 Tehran) + Friday weekly (~20:00) sends.

    Guards live in state (last_daily_report_date /
    last_weekly_league_date) and are set BEFORE sending, so a restart
    can never spam duplicates. Returns list of (chat_id, kind) sent.
    Daily: admin always (fa, league+Itachi version) + users whose
    daily_report setting is on. Weekly: admin only."""
    sent = []
    now_tehran = reportmod.tehran_now(now)
    prices = None  # fetched lazily once, only if a send is due

    def live_prices():
        nonlocal prices
        if prices is None:
            prices, _liq = _fetch_prices(cfg, _open_mints(state))
        return prices

    if reportmod.should_send_daily(state, now_tehran):
        state["last_daily_report_date"] = now_tehran.strftime("%Y-%m-%d")
        admin_id = admin_id_of(cfg)
        if notify_admin(cfg):
            _daily = reportmod.build_daily_report(
                cfg, state, admin_id, prices=live_prices(), lang="fa",
                admin=True, now=now)
            if majors.mode_of(cfg) == "majors":
                _daily += "\n\n" + majors.summary_text(
                    majors.fetch_tickers(), "fa")
            tg.send(int(admin_id), _daily)
            sent.append((int(admin_id), "daily"))
        for uid, pf in list((state.get("users") or {}).items()):
            if str(uid) == admin_id or not isinstance(pf, dict):
                continue
            if get_setting(pf, "daily_report"):
                tg.send(int(uid), reportmod.build_daily_report(
                    cfg, state, uid, prices=live_prices(),
                    lang=push_lang(cfg, state, uid), now=now))
                sent.append((int(uid), "daily"))
        save_state(state)
    if reportmod.should_send_weekly(state, now_tehran):
        state["last_weekly_league_date"] = now_tehran.strftime("%Y-%m-%d")
        admin_id = admin_id_of(cfg)
        if notify_admin(cfg):
            weekly = reportmod.build_weekly_league(
                cfg, state, lang="fa", prices=live_prices(), now=now)
            # + contest standings so far + admin journal summary
            try:
                rows = lb.rankings(state, "weekly",
                                   viewer_uid=admin_id, limit=5)
                if rows:
                    weekly += "\n\n🏅 لیدربورد این هفته (تا اینجا):\n" + \
                        "\n".join(
                            f"{r['rank']}. {r['display_name']} "
                            f"{r['pnl_pct']:+.2f}%" for r in rows)
                js = journal.weekly_summary(state, admin_id)
                if js["count"]:
                    weekly += ("\n\n📓 ژورنال تو: "
                               f"{js['count']} ترید، برد "
                               f"{js['win_rate_pct'] or 0:.0f}٪، میانگین "
                               f"{js['avg_pnl_pct'] or 0:+.2f}٪")
                    if js.get("best_reason"):
                        weekly += ("\n✅ بهترین دلیل: "
                                   + t("fa", "journal_reason_"
                                       + js["best_reason"]))
            except Exception:
                pass
            tg.send(int(admin_id), weekly)
            sent.append((int(admin_id), "weekly"))
        save_state(state)
    return sent


# ------------------------------------------------------- smart money ----

def _smart_admin_guard(cfg, sender_id, lang):
    return None if is_admin(cfg, sender_id) else t(lang, "smart_admin_only")


def cmd_smartadd(cfg, state, sender_id, parts, lang="fa"):
    guard = _smart_admin_guard(cfg, sender_id, lang)
    if guard:
        return guard
    if len(parts) < 2:
        return t(lang, "smart_add_usage")
    address = parts[1].strip()
    if not BASE58_RE.match(address):
        return t(lang, "smart_invalid")
    if address in merged_watchlist(cfg, state):
        return t(lang, "smart_exists")
    state.setdefault("smart_watchlist", []).append(address)
    return t(lang, "smart_added", address=address,
             count=len(merged_watchlist(cfg, state)))


def cmd_smartdel(cfg, state, sender_id, parts, lang="fa"):
    guard = _smart_admin_guard(cfg, sender_id, lang)
    if guard:
        return guard
    if len(parts) < 2:
        return t(lang, "smart_del_usage")
    address = parts[1].strip()
    if not BASE58_RE.match(address):
        return t(lang, "smart_invalid")
    watchlist = state.get("smart_watchlist") or []
    if address not in watchlist:
        return t(lang, "smart_not_found")
    state["smart_watchlist"] = [w for w in watchlist if w != address]
    return t(lang, "smart_removed", address=address,
             count=len(merged_watchlist(cfg, state)))


def cmd_smartlist(cfg, state, sender_id, lang="fa"):
    guard = _smart_admin_guard(cfg, sender_id, lang)
    if guard:
        return guard
    wallets = merged_watchlist(cfg, state)
    if not wallets:
        return t(lang, "smart_list_empty") + "\n\n" + t(lang, "disc_help")
    lines = [t(lang, "smart_list_title", count=len(wallets))]
    lines += [f"• {w}" for w in wallets]
    lines.append("")
    lines.append(t(lang, "smart_hint"))
    lines.append(t(lang, "disc_help"))
    return "\n".join(lines)


def cmd_smartdiscover(cfg, state, sender_id, lang="fa",
                      dex_client=None, gt_client=None):
    """Admin: run wallet discovery now (force; backoff still respected)."""
    guard = _smart_admin_guard(cfg, sender_id, lang)
    if guard:
        return guard
    summary = run_discovery(cfg, state, dex_client=dex_client,
                            gt_client=gt_client, force=True)
    if summary.get("skipped_reason") and not summary.get("ran"):
        return t(lang, "disc_skipped",
                 reason=summary["skipped_reason"]) + "\n\n" \
            + t(lang, "disc_limits")
    return t(lang, "disc_done", pools=summary["pools_checked"],
             new=summary["candidates_new"], pending=summary["pending"],
             auto=summary["auto_approved"]) + "\n\n" \
        + t(lang, "disc_limits")


def smartcandidates_text(cfg, state, sender_id, lang="fa", limit=10):
    """(text, pending_list) for admin review."""
    guard = _smart_admin_guard(cfg, sender_id, lang)
    if guard:
        return guard, []
    pending = pending_candidates(state)[:limit]
    if not pending:
        return t(lang, "disc_candidates_empty"), []
    lines = [t(lang, "disc_candidates_title",
               count=len(pending_candidates(state)))]
    for cand in pending:
        evidence = " · ".join(
            t(lang, "disc_evidence", symbol=e.get("symbol") or "?",
              volume=float(e.get("volume_usd") or 0))
            for e in cand.get("evidence") or [])
        lines.append(t(lang, "disc_candidate_line",
                       score=int(cand.get("score") or 0),
                       address=cand.get("address"), evidence=evidence))
    lines.append("")
    lines.append(t(lang, "disc_limits"))
    return "\n".join(lines), pending


def smartcandidates_keyboard(pending, lang="fa"):
    rows = []
    for cand in pending or []:
        short = (cand.get("address") or "")[:6]
        rows.append([
            {"text": f"{t(lang, 'disc_approve_btn')} {short}… "
                     f"({int(cand.get('score') or 0)})",
             "callback_data": f"disc_ok:{cand.get('address')}",
             "style": "success"},
            {"text": f"{t(lang, 'disc_reject_btn')} {short}…",
             "callback_data": f"disc_no:{cand.get('address')}",
             "style": "danger"},
        ])
    rows.append([{"text": t(lang, "btn_back_menu"),
                  "callback_data": "start_menu"}])
    return {"inline_keyboard": rows}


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


def _record_close(state, uid, trade):
    """Copy-trading daily-loss + journal PnL for any closed trade."""
    try:
        copytrade.record_copy_close_trade(state, uid, trade)
    except Exception:
        pass
    try:
        journal.attach_close_pnl(state, uid, trade.get("mint"),
                                 trade.get("pnl_pct"))
    except Exception:
        pass


def main():
    token = load_token()
    if not token:
        print("❌ token.txt پیدا نشد!", file=sys.stderr)
        print("   اول با @BotFather یه ربات بساز، توکن رو بگیر و توی فایل", file=sys.stderr)
        print(f"   {TOKEN_PATH} بذار (فقط یک خط، بدون چیز اضافه).", file=sys.stderr)
        print("   بعد دوباره اجراش کن: python3 bot.py", file=sys.stderr)
        return 2

    cfg = load_config()
    CFG.update(cfg)
    state = load_state()
    # Mori is an existing Persian-speaking user, not a first contact:
    # seed his preference once so Telegram language detection cannot
    # unexpectedly switch his bot UI. He can still change it any time.
    state.setdefault("user_lang", {}).setdefault(MORI_USER_ID, "fa")
    # One-time migration: the original global portfolio becomes Mori's
    # own user portfolio (users/<admin_id>). Idempotent; no-op after.
    if migrate_main_to_users(state):
        save_state(state)
        print("ℹ️ migrated global portfolio -> Mori's user portfolio")
    trade_limiter = RateLimiter(MANUAL_MAX_TRADES_PER_MIN, 60)
    tg = Telegram(token)
    me = tg.call("getMe")
    if not me.get("ok"):
        print(f"❌ توکن قبول نشد: {me.get('description')}", file=sys.stderr)
        return 2
    print(f"✅ Memeify bot started as @{me['result']['username']} — paper trading only, no real money.")
    # Pidfile next to the code: each instance (primary/secondary)
    # identifies itself for safe restarts (kill $(cat bot.pid)).
    try:
        with open(os.path.join(BASE_DIR, "bot.pid"), "w",
                  encoding="utf-8") as f:
            f.write(str(os.getpid()) + "\n")
    except OSError:
        pass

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
                cb_msg = cb.get("message") or {}
                chat_id = cb_msg.get("chat", {}).get("id")
                sender = cb.get("from") or {}
                user_id = sender.get("id") or chat_id
                data = cb.get("data", "")
                tg.answer_callback(cb.get("id", ""))
                if not chat_id:
                    continue
                _register_chat(state, chat_id)
                lang = get_user_language(state, user_id,
                                         sender.get("language_code"))
                kb = kb_for(cfg, state, chat_id, lang)

                def show(text, markup=None):
                    # Menu navigation edits the tapped message in
                    # place (fallback: fresh send). Alerts, trade
                    # receipts and the PnL photo stay new messages.
                    return tg.show(chat_id, text, markup,
                                   edit_message=cb_msg)
                if data == "language":
                    show(t(lang, "language_prompt"),
                            language_keyboard(lang))
                elif data.startswith("lang:"):
                    lang = set_user_language(state, user_id,
                                             data.split(":", 1)[1])
                    save_state(state)
                    show(t(lang, "language_set") + "\n\n"
                         + start_text(lang),
                         kb_for(cfg, state, chat_id, lang))
                    tg.send(chat_id, t(lang, "rk_hint"),
                            reply_keyboard(lang))
                elif data == "start_menu":
                    show(start_text(lang), kb)
                elif data == "portfolio":
                    pf = get_user_portfolio(state, chat_id, cfg)
                    show(portfolio_text(cfg, pf, lang),
                            portfolio_keyboard(pf, lang)
                            if pf.get("positions") else kb)
                elif data.startswith("rules:"):
                    mint = data.split(":", 1)[1]
                    pf = get_user_portfolio(state, chat_id, cfg)
                    pos = _find_position(pf, mint)
                    if pos is None:
                        show(t(lang, "not_owned"), kb)
                    else:
                        show(t(
                            lang, "rules_choose", symbol=pos.get("symbol"),
                            line=rules_line(pos, cfg, lang)),
                            rules_keyboard(mint, lang))
                elif data.startswith("rule:"):
                    _p, mint, kind, value = data.split(":")
                    show(apply_rule_preset(
                        cfg, state, chat_id, mint, kind, value, lang),
                        rules_keyboard(mint, lang))
                    save_state(state)
                elif data == "limits":
                    text, order_list = limits_text(cfg, state, chat_id, lang)
                    show(text,
                            limits_keyboard(order_list, lang)
                            if order_list else kb)
                elif data.startswith("limit_cancel:"):
                    pf = get_user_portfolio(state, chat_id, cfg)
                    ok = orders is not None and orders.cancel_limit_order(
                        pf, data.split(":", 1)[1])
                    save_state(state)
                    text, order_list = limits_text(cfg, state, chat_id, lang)
                    show(t(lang, "limit_cancelled" if ok
                                       else "limit_cancel_fail")
                            + "\n\n" + text,
                            limits_keyboard(order_list, lang)
                            if order_list else kb)
                elif data == "palerts":
                    text, alert_list = palerts_text(cfg, state, chat_id, lang)
                    show(text,
                            palerts_keyboard(alert_list, lang)
                            if alert_list else kb)
                elif data.startswith("palert_del:"):
                    pf = get_user_portfolio(state, chat_id, cfg)
                    ok = orders is not None and orders.delete_price_alert(
                        pf, data.split(":", 1)[1])
                    save_state(state)
                    text, alert_list = palerts_text(cfg, state, chat_id, lang)
                    show(t(lang, "palert_deleted" if ok
                                       else "palert_delete_fail")
                            + "\n\n" + text,
                            palerts_keyboard(alert_list, lang)
                            if alert_list else kb)
                elif data == "report":
                    show(cmd_report(cfg, state, chat_id,
                                                user_id, lang), kb)
                elif data == "pnlcard":
                    png, caption = pnlcard_payload(cfg, state, chat_id, lang)
                    if png is None:
                        show(caption, kb)
                    else:
                        tg.send_photo(chat_id, png, caption, kb)
                elif data.startswith(("disc_ok:", "disc_no:")):
                    if not is_admin(cfg, user_id):
                        show(t(lang, "smart_admin_only"), kb)
                    else:
                        address = data.split(":", 1)[1]
                        if data.startswith("disc_ok:"):
                            ok, count = approve_candidate(cfg, state,
                                                          address)
                            text = t(lang, "disc_approved",
                                     address=address,
                                     count=len(merged_watchlist(cfg, state))) \
                                if ok else t(lang, "disc_not_found")
                        else:
                            ok = reject_candidate(state, address)
                            text = t(lang, "disc_rejected",
                                     address=address) if ok \
                                else t(lang, "disc_not_found")
                        save_state(state)
                        rest, pending = smartcandidates_text(
                            cfg, state, user_id, lang=lang)
                        show(text + "\n\n" + rest,
                                smartcandidates_keyboard(pending, lang)
                                if pending else kb)
                elif data in ("analysis", "signals", "aianalysis") \
                        or data.startswith(("ana:", "sig:", "aiana:")):
                    _res = bot_signals.handle_callback(
                        cfg, state, chat_id, data, lang)
                    save_state(state)
                    if _res and _res[0] == "photo":
                        tg.send_photo(chat_id, _res[1], _res[2], _res[3])
                    elif _res:
                        show(_res[0], _res[1])
                elif data == "copytrade" or data.startswith(
                        ("copy:", "risk:", "whale:", "grad:")):
                    if data != "copytrade":
                        bot_features.handle_copytrade_callback(
                            cfg, state, chat_id, data, lang)
                        save_state(state)
                    text, markup = bot_features.copytrade_screen(
                        cfg, state, chat_id, lang)
                    show(text, markup)
                elif data == "leaderboard" or data.startswith(
                        "lb_period:"):
                    period = (data.split(":", 1)[1]
                              if data.startswith("lb_period:")
                              else "weekly")
                    text, markup = bot_features.leaderboard_screen(
                        cfg, state, chat_id, lang, period)
                    show(text, markup)
                elif data == "lb_optin":
                    state.setdefault("pending_lb_name", {})[
                        str(chat_id)] = True
                    save_state(state)
                    show(t(lang, "lb_name_prompt"), kb)
                elif data == "lb_optout":
                    lb.set_opt_in(state, chat_id, opt_in=False)
                    save_state(state)
                    text, markup = bot_features.leaderboard_screen(
                        cfg, state, chat_id, lang)
                    show(t(lang, "lb_left") + "\n\n" + text, markup)
                elif data == "lb_hide":
                    entry = lb.get_entry(state, chat_id) or {}
                    lb.set_opt_in(state, chat_id, opt_in=True,
                                  hide=not entry.get("hide"))
                    save_state(state)
                    text, markup = bot_features.leaderboard_screen(
                        cfg, state, chat_id, lang)
                    show(text, markup)
                elif data == "journal":
                    text, markup = bot_features.journal_screen(
                        state, chat_id, lang)
                    show(text, markup)
                elif data.startswith("jr:"):
                    _p, reason, mint = data.split(":", 2)
                    pf = get_user_portfolio(state, chat_id, cfg)
                    pos = _find_position(pf, mint)
                    symbol = (pos or {}).get("symbol", "?")
                    journal.add_entry(
                        state, chat_id, mint, symbol, "buy",
                        reason=None if reason == "skip" else reason)
                    save_state(state)
                    show(t(lang, "journal_skipped" if reason == "skip"
                           else "journal_saved"), kb)
                elif data in ("rug_toggle", "daily_toggle"):
                    key = ("rug_auto_exit" if data == "rug_toggle"
                           else "daily_report")
                    _value, text = toggle_setting(cfg, state, chat_id,
                                                  key, lang)
                    save_state(state)
                    show(text, kb_for(cfg, state, chat_id, lang))
                elif data == "trades":
                    pf = get_user_portfolio(state, chat_id, cfg)
                    show(trades_text(pf, lang=lang), kb)
                elif data == "manual":
                    show(manual_help_text(lang), kb)
                elif data == "market":
                    show(majors.market_text(majors.fetch_tickers(), lang),
                         kb)
                elif data == "filters":
                    show(filters_text(cfg, lang), kb)
                elif data == "watch":
                    show(watch_text(cfg, lang, state), kb)
                elif data == "league":
                    entries = League(cfg).leaderboard(state)
                    show(format_leaderboard(entries, lang), kb)
                elif data == "alerts_toggle":
                    state["alerts_on"] = not state.get("alerts_on", True)
                    save_state(state)
                    show(t(lang, "alerts_enabled" if state["alerts_on"]
                           else "alerts_disabled"),
                         kb_for(cfg, state, chat_id, lang))
                continue
            if not msg:
                continue
            chat_id = msg.get("chat", {}).get("id")
            sender = msg.get("from") or {}
            user_id = sender.get("id") or chat_id
            text = (msg.get("text") or "").strip()
            action = reply_action(text)
            if chat_id and text and not text.startswith("/") and \
                    (state.get("pending_lb_name") or {}).get(
                        str(chat_id)):
                _register_chat(state, chat_id)
                lang = get_user_language(state, user_id,
                                         sender.get("language_code"))
                state["pending_lb_name"].pop(str(chat_id), None)
                entry = lb.set_opt_in(state, chat_id, opt_in=True,
                                      display_name=text)
                save_state(state)
                text2, markup = bot_features.leaderboard_screen(
                    cfg, state, chat_id, lang)
                tg.send(chat_id,
                        t(lang, "lb_joined",
                          name=entry.get("display_name", "?"))
                        + "\n\n" + text2, markup)
                continue
            if not chat_id or not (text.startswith("/") or action):
                continue
            _register_chat(state, chat_id)
            lang = get_user_language(state, user_id,
                                     sender.get("language_code"))
            parts = text.split()
            cmd = parts[0].split("@")[0]
            arg = parts[1].lower() if len(parts) > 1 else ""
            kb = kb_for(cfg, state, chat_id, lang)
            rk = reply_keyboard(lang)
            if action == "menu" or cmd in ("/start", "/help"):
                # Bottom «🚩 منوی اصلی» button == /start menu, minus
                # the clutter: the user's own press message is
                # deleted (private chat, best-effort) and the hint
                # is not repeated — the persistent bottom button is
                # already on screen. /start still sends the hint so
                # the bottom button first appears.
                if action == "menu":
                    if msg.get("chat", {}).get("type") in (None, "private") \
                            and msg.get("message_id"):
                        tg.try_delete(chat_id, msg["message_id"])
                    tg.send(chat_id, start_text(lang), kb)
                else:
                    tg.send(chat_id, start_text(lang), kb)
                    tg.send(chat_id, t(lang, "rk_hint"), rk)
            elif cmd == "/language":
                tg.send(chat_id, t(lang, "language_prompt"),
                        language_keyboard(lang))
            elif cmd == "/portfolio":
                pf = get_user_portfolio(state, chat_id, cfg)
                tg.send(chat_id, portfolio_text(cfg, pf, lang),
                        portfolio_keyboard(pf, lang)
                        if pf.get("positions") else kb)
            elif cmd == "/rules":
                tg.send(chat_id, cmd_rules(cfg, state, chat_id, parts,
                                           lang=lang), kb)
                save_state(state)
            elif cmd == "/limit":
                tg.send(chat_id, cmd_limit(cfg, state, chat_id, parts,
                                           lang=lang), kb)
                save_state(state)
            elif cmd == "/limits":
                text, order_list = limits_text(cfg, state, chat_id, lang)
                tg.send(chat_id, text, limits_keyboard(order_list, lang)
                        if order_list else kb)
            elif cmd == "/palert":
                tg.send(chat_id, cmd_palert(cfg, state, chat_id, parts,
                                            lang=lang), kb)
                save_state(state)
            elif cmd == "/palerts":
                text, alert_list = palerts_text(cfg, state, chat_id, lang)
                tg.send(chat_id, text, palerts_keyboard(alert_list, lang)
                        if alert_list else kb)
            elif cmd == "/report":
                tg.send(chat_id, cmd_report(cfg, state, chat_id, user_id,
                                            lang), kb)
            elif cmd == "/pnlcard":
                png, caption = pnlcard_payload(cfg, state, chat_id, lang)
                if png is None:
                    tg.send(chat_id, caption, kb)
                else:
                    tg.send_photo(chat_id, png, caption, kb)
            elif cmd == "/smartadd":
                tg.send(chat_id, cmd_smartadd(cfg, state, user_id, parts,
                                              lang=lang), kb)
                save_state(state)
            elif cmd == "/smartdel":
                tg.send(chat_id, cmd_smartdel(cfg, state, user_id, parts,
                                              lang=lang), kb)
                save_state(state)
            elif cmd == "/smartlist":
                tg.send(chat_id, cmd_smartlist(cfg, state, user_id,
                                               lang=lang), kb)
            elif cmd == "/smartdiscover":
                tg.send(chat_id, cmd_smartdiscover(cfg, state, user_id,
                                                   lang=lang), kb)
                save_state(state)
            elif cmd == "/smartcandidates":
                text, pending = smartcandidates_text(cfg, state, user_id,
                                                     lang=lang)
                tg.send(chat_id, text,
                        smartcandidates_keyboard(pending, lang)
                        if pending else kb)
            elif cmd in ("/trades", "/mytrades"):
                pf = get_user_portfolio(state, chat_id, cfg)
                tg.send(chat_id, trades_text(pf, lang=lang), kb)
            elif cmd == "/buy":
                _pf_b = get_user_portfolio(state, chat_id, cfg)
                _pos_before = {p["mint"]
                               for p in _pf_b.get("positions", [])}
                tg.send(chat_id, cmd_buy(cfg, state, chat_id, parts,
                                         limiter=trade_limiter, lang=lang), kb)
                _pf_a = get_user_portfolio(state, chat_id, cfg)
                for _pos in _pf_a.get("positions", []):
                    if _pos["mint"] not in _pos_before:
                        _txt, _markup = bot_features.journal_prompt(
                            _pos.get("symbol", "?"), _pos["mint"], lang)
                        tg.send(chat_id, _txt, _markup)
                save_state(state)
            elif cmd == "/sell":
                _pf_before = get_user_portfolio(state, chat_id, cfg)
                _trades_before = len(_pf_before.get("trades") or [])
                tg.send(chat_id, cmd_sell(cfg, state, chat_id, parts,
                                          limiter=trade_limiter, lang=lang), kb)
                _pf_after = get_user_portfolio(state, chat_id, cfg)
                _trades_after = _pf_after.get("trades") or []
                if len(_trades_after) > _trades_before:
                    _trade = _trades_after[-1]
                    if is_full_close(_pf_after, _trade):
                        send_pnl_card(tg, cfg, state, chat_id, _trade,
                                      lang=lang)
                save_state(state)
            elif cmd == "/topup":
                tg.send(chat_id, cmd_topup(cfg, state, chat_id, parts,
                                           lang=lang), kb)
            elif cmd == "/filters":
                tg.send(chat_id, filters_text(cfg, lang), kb)
            elif cmd == "/watch":
                tg.send(chat_id, watch_text(cfg, lang, state), kb)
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
                            kb_for(cfg, state, chat_id, lang))
                elif arg in ("off", "خاموش"):
                    state["alerts_on"] = False
                    save_state(state)
                    tg.send(chat_id, t(lang, "alerts_disabled"),
                            kb_for(cfg, state, chat_id, lang))
                else:
                    tg.send(chat_id, t(
                        lang, "alerts_status",
                        state=t(lang, "on" if state.get("alerts_on", True)
                                else "off")), kb)
            elif cmd == "/analysis":
                _mint = parts[1] if len(parts) > 1 else ""
                if not _mint:
                    _txt, _markup = bot_signals.analysis_picker(
                        cfg, state, chat_id, lang)
                    tg.send(chat_id, _txt, _markup)
                else:
                    _png, _txt = bot_signals.analysis_payload(
                        cfg, state, _mint, lang)
                    if _png:
                        tg.send_photo(chat_id, _png, _txt, kb)
                    else:
                        tg.send(chat_id, _txt, kb)
            elif cmd == "/aianalysis":
                _mint = parts[1] if len(parts) > 1 else ""
                if not _mint:
                    _txt, _markup = bot_signals.ai_picker(
                        cfg, state, chat_id, lang)
                    tg.send(chat_id, _txt, _markup)
                else:
                    _txt = bot_signals.ai_payload(
                        cfg, state, chat_id, _mint, lang)
                    save_state(state)  # persist daily AI usage counter
                    tg.send(chat_id, _txt, kb)
            elif cmd == "/signals":
                _txt, _markup = bot_signals.signals_screen(
                    cfg, state, chat_id, lang)
                tg.send(chat_id, _txt, _markup)
            elif cmd == "/backtest":
                _sym = (parts[1] if len(parts) > 1 else "BTC")
                _preset = (parts[2] if len(parts) > 2
                           else "rsi_oversold_buy")
                _p = indicators.PRESETS.get(_preset)
                if _p is None:
                    tg.send(chat_id, "/backtest BTC rsi_oversold_buy\n"
                            + "\n".join(indicators.PRESETS), kb)
                else:
                    _candles = bot_signals.fetch_candles_for(
                        cfg, _sym, "1h")
                    _result = indicators.backtest(
                        _candles or [], _p["conditions"], _p["logic"])
                    tg.send(chat_id, indicators.format_backtest(
                        _result, _sym.upper(), _preset, lang, "1h"), kb)
            elif cmd in ("/copytrade", "/risk"):
                text, markup = bot_features.copytrade_screen(
                    cfg, state, chat_id, lang)
                tg.send(chat_id, text, markup)
            elif cmd == "/leaderboard":
                text, markup = bot_features.leaderboard_screen(
                    cfg, state, chat_id, lang)
                tg.send(chat_id, text, markup)
            elif cmd == "/journal":
                text, markup = bot_features.journal_screen(
                    state, chat_id, lang)
                tg.send(chat_id, text, markup)
            elif cmd == "/whale":
                if arg in ("on", "off"):
                    whale_alerts.set_whale_settings(
                        state, chat_id, enabled=(arg == "on"), cfg=cfg)
                    save_state(state)
                    tg.send(chat_id, t(lang, "whale_enabled_msg"
                                       if arg == "on"
                                       else "whale_disabled_msg"), kb)
                elif arg:
                    try:
                        thr = float(arg)
                    except ValueError:
                        tg.send(chat_id, t(lang, "whale_usage"), kb)
                    else:
                        _s, err = whale_alerts.set_whale_settings(
                            state, chat_id, threshold_usd=thr, cfg=cfg)
                        save_state(state)
                        tg.send(chat_id, t(lang, "whale_threshold_set",
                                           threshold=thr)
                                if not err else t(lang, "whale_usage"),
                                kb)
                else:
                    ws = whale_alerts.get_whale_settings(
                        state, chat_id, cfg)
                    tg.send(chat_id, t(
                        lang, "whale_status",
                        state=t(lang, "on" if ws["enabled"] else "off"),
                        threshold=ws["threshold_usd"]), kb)
            elif cmd == "/grad":
                if arg in ("on", "off"):
                    graduation.set_graduation_enabled(
                        state, chat_id, arg == "on")
                    save_state(state)
                    tg.send(chat_id, t(lang, "grad_enabled_msg"
                                       if arg == "on"
                                       else "grad_disabled_msg"), kb)
                else:
                    tg.send(chat_id, t(
                        lang, "grad_status",
                        state=t(lang, "on" if graduation
                                .graduation_enabled(state, chat_id)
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
                    # (minus admin on a notify_admin=false instance)
                    for chat_id in broadcast_chats(cfg, state):
                        send_alert(tg, chat_id, pos, cand,
                                   push_lang(cfg, state, chat_id))
            # auto signal channel (disabled until Mori configures a
            # channel; primary instance only via config) + BSC scan
            # (alert/panel only — BSC paper buys are manual /buy 0x…,
            # auto engine stays Solana until safety data exists).
            try:
                _panel_base = PANEL_URL[:-len("/app")] \
                    if PANEL_URL.endswith("/app") else PANEL_URL
                _bot_user = (me.get("result") or {}).get("username", "")
                for cand in report.get("candidates", []):
                    if cand.get("error") or not cand.get("passed"):
                        continue
                    post = signal_channel.decide_signal(
                        cfg, state, cand,
                        bot_url=(f"https://t.me/{_bot_user}"
                                 if _bot_user else None),
                        token_url=signal_channel.miniapp_deep_link(
                            f"https://t.me/{_bot_user}"
                            if _bot_user else None))
                    if post is None:
                        continue
                    _png = None
                    try:
                        _png = analysis_card.render_analysis_card(
                            {"symbol": cand.get("symbol"),
                             "bias": "bullish", "confidence": int(
                                 cand.get("radar_score")
                                 or cand.get("score") or 0),
                             "price": cand.get("price_usd"),
                             "trend": "radar"}, [], "radar")
                    except Exception:
                        _png = None
                    result = (tg.send_photo(post["channel_id"], _png,
                                            post["text"][:1024],
                                            post["reply_markup"])
                              if _png else
                              tg.send(post["channel_id"], post["text"],
                                      post["reply_markup"]))
                    if result and result.get("ok"):
                        signal_channel.mark_posted(state, cand)
                        save_state(state)
            except Exception as exc:
                print(f"signal channel error: {exc}")
            try:
                if (majors.mode_of(cfg) == "meme"
                        and bsc_scanner.chains_enabled(cfg).get("bsc")):
                    for cand in bsc_scanner.scan_bsc_once(cfg, state):
                        if cand.get("error") or not cand.get("passed"):
                            continue
                        state.setdefault("recent_alerts", []).append({
                            "name": cand.get("name"),
                            "symbol": cand.get("symbol"),
                            "mint": cand.get("mint"), "chain": "bsc",
                            "price_usd": cand.get("price_usd"),
                            "liquidity_usd": cand.get("liquidity_usd"),
                            "volume_5m_usd": cand.get("volume_5m_usd"),
                            "market_cap_usd": cand.get("market_cap_usd"),
                            "radar_score": cand.get("radar_score"),
                            "radar_band_fa": cand.get("radar_band_fa"),
                            "source": cand.get("source"),
                            "time": time.strftime(
                                "%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                        })
                        if state.get("alerts_on", True):
                            for chat_id in broadcast_chats(cfg, state):
                                tg.send(chat_id,
                                        bot_features.bsc_alert_text(
                                            cand, push_lang(
                                                cfg, state, chat_id)))
                    save_state(state)
            except Exception as exc:
                print(f"bsc scan error: {exc}")
            # closed trades incl. trailing_stop / rug_guard reasons:
            # closed_text localizes the reason via i18n reason labels.
            for trade in report.get("closed", []):
                _record_close(state, admin_id_of(cfg), trade)
                for chat_id in broadcast_chats(cfg, state):
                    tg.send(chat_id, closed_text(
                        trade, push_lang(cfg, state, chat_id)))
                # PnL card auto-send to the position owner (admin)
                send_pnl_card(tg, cfg, state, admin_id_of(cfg), trade)
            # manual positions of OTHER users: same SL/TP/max-hold rules,
            # closed here (Mori's own are handled by run_cycle above).
            try:
                closed_by_user = update_user_portfolios(cfg, state)
                for uid, closed in closed_by_user.items():
                    for trade in closed:
                        _record_close(state, uid, trade)
                        try:
                            tg.send(int(uid), closed_text(
                                trade, push_lang(cfg, state, uid)))
                        except Exception:
                            pass
                        send_pnl_card(tg, cfg, state, uid, trade)
                if closed_by_user:
                    save_state(state)
            except Exception as exc:
                print(f"user portfolios update error: {exc}")
            # limit orders / price alerts / rug guard: one batched
            # price+liquidity fetch for every relevant mint, then the
            # orders engine decides fills/alerts/exits per user.
            try:
                events = process_orders_cycle(cfg, state)
                for event in events:
                    try:
                        tg.send(int(event["user_id"]), event_text(
                            event, push_lang(cfg, state,
                                             event["user_id"])))
                    except Exception:
                        pass
                    trade = event.get("trade")
                    if trade:
                        _record_close(state, event["user_id"], trade)
                    if trade and event.get("kind") in (
                            "limit_filled", "rug_exit"):
                        pf = get_user_portfolio(
                            state, event["user_id"], cfg)
                        if is_full_close(pf, trade):
                            send_pnl_card(tg, cfg, state,
                                          event["user_id"], trade)
                if events:
                    save_state(state)
            except Exception as exc:
                print(f"orders cycle error: {exc}")
            # majors signals (big move / RSI / MA cross) -> users +
            # signal channel, deduped 6h per symbol+kind
            if majors.mode_of(cfg) == "majors":
                try:
                    tickers = majors.fetch_tickers()
                    closes = {sym: majors.fetch_closes(sym)
                              for sym in majors.SYMBOLS}
                    events = majors.dedupe_signals(
                        state, majors.detect_signals(tickers, closes, cfg))
                    chan = (cfg.get("signal_channel") or {})
                    for ev in events:
                        if state.get("alerts_on", True):
                            for chat_id in broadcast_chats(cfg, state):
                                _l = push_lang(cfg, state, chat_id)
                                tg.send(chat_id, majors.signal_text(ev, _l)
                                        + "\n" + majors.mt(_l, "disclaimer"))
                        if chan.get("enabled") and chan.get("channel_id"):
                            _sym = ev.get("symbol") or "BTC"
                            _png = None
                            try:
                                _candles = majors.fetch_candles(
                                    _sym, "1h", 120) or []
                                _png = analysis_card.render_analysis_card(
                                    indicators.analyze(_candles, _sym),
                                    _candles, "1h")
                            except Exception:
                                _png = None
                            (tg.send_photo if _png else tg.send)(
                                chan["channel_id"],
                                *([_png] if _png else []),
                                    majors.signal_text(ev, "fa") + "\n"
                                    + majors.signal_text(ev, "en") + "\n"
                                    + majors.mt("fa", "disclaimer"),
                                    {"inline_keyboard": [
                                        [{"text": "🤖 Coinify Bot",
                                          "url": "https://t.me/"
                                          + (me.get("result") or {}).get(
                                              "username", ""),
                                          "style": "primary"}],
                                        [{"text": "📊 پنل / Panel",
                                          "url": signal_channel.miniapp_deep_link(
                                              "https://t.me/"
                                              + (me.get("result") or {}).get(
                                                  "username", "")),
                                          "style": "primary"}]]})
                    if events:
                        save_state(state)
                except Exception as exc:
                    print(f"majors signal error: {exc}")
            # smart-money copy-trade alerts (only when a watchlist
            # exists — config + admin /smartadd list; with an empty
            # watchlist the watcher makes zero RPC calls). Individual
            # buys go to alert subscribers; a >=3-wallet cluster on
            # the same token always alerts the admin too.
            try:
                sm_client = LiveClient(cfg)
                watcher = SmartMoneyWatcher(
                    cfg, LiveClient(cfg), state, watchlist=[]) \
                    if majors.mode_of(cfg) == "majors" else SmartMoneyWatcher(
                    cfg, sm_client, state,
                    watchlist=merged_watchlist(cfg, state))
                if watcher.active:
                    sm = watcher.poll_once()
                    for err in sm.get("errors", []):
                        print(f"smart-money: {err}")
                    for buy in sm.get("buys", []):
                        enrich_buy(sm_client, buy)
                        if state.get("alerts_on", True):
                            for chat_id in broadcast_chats(cfg, state):
                                tg.send(chat_id, format_buy_alert(
                                    buy, push_lang(cfg, state, chat_id)))
                    threshold = int(cfg.get("smart_money", {}).get(
                        "cluster_min_wallets", CLUSTER_MIN_WALLETS))
                    admin_id = int(admin_id_of(cfg))
                    for cluster in find_clusters(sm.get("buys", []),
                                                 threshold):
                        recipients = {admin_id} if notify_admin(cfg) else set()
                        if state.get("alerts_on", True):
                            recipients.update(
                                int(c) for c in broadcast_chats(cfg, state))
                        for chat_id in recipients:
                            tg.send(chat_id, format_cluster_alert(
                                cluster, push_lang(cfg, state, chat_id)))
                        # virtual copy-trading (opt-in per user,
                        # default off; risk caps inside copytrade)
                        if cfg.get("copytrade", {}).get("enabled", True):
                            for order in copytrade.evaluate_signal(
                                    state, cluster):
                                uid = order["user_id"]
                                pf = get_user_portfolio(state, uid, cfg)
                                quote = {
                                    "mint": order["mint"],
                                    "price_usd": order["price"],
                                    "name": order["name"],
                                    "symbol": order["symbol"],
                                    "radar_score": order["radar_score"],
                                    "liquidity_usd": (
                                        cluster["buys"][0].get(
                                            "liquidity_usd")
                                        if cluster.get("buys") else None),
                                    "chain": "solana"}
                                pos, err = manual_buy(
                                    cfg, pf, quote, order["usd"])
                                if err:
                                    print(f"copy-trade skip {uid} "
                                          f"{order['symbol']}: {err}")
                                    continue
                                copytrade.apply_copy_tag(pos, order)
                                copytrade.record_copy_open(
                                    state, uid, order["mint"],
                                    pos["size_usd"], price=order["price"],
                                    symbol=order["symbol"],
                                    wallets=order["wallets"])
                                try:
                                    tg.send(int(uid), t(
                                        push_lang(cfg, state, uid),
                                        "copy_opened",
                                        symbol=order["symbol"],
                                        usd=pos["size_usd"],
                                        count=order["wallet_count"],
                                        score=order["radar_score"]))
                                except Exception:
                                    pass
                            save_state(state)
                    if sm.get("buys"):
                        save_state(state)
            except Exception as exc:
                print(f"smart-money poll error: {exc}")
            # smart-money wallet discovery (~every 30 min, guarded
            # inside run_discovery; <=5 pools, cached, 429 backoff).
            # New pending candidates notify the admin (fa) for review.
            try:
                summary = ({"ran": False} if majors.mode_of(cfg) == "majors"
                           else run_discovery(cfg, state))
                if summary.get("candidates_new") and notify_admin(cfg):
                    admin_id = int(admin_id_of(cfg))
                    tg.send(admin_id, t(
                        "fa", "disc_new_notify",
                        count=summary["candidates_new"]))
                if summary.get("ran"):
                    save_state(state)
            except Exception as exc:
                print(f"smart discovery error: {exc}")
        # signal-builder rules (edge-triggered + cooldown inside)
        try:
            _sig_events = bot_signals.run_signal_cycle(
                cfg, state, tg,
                lambda _uid: push_lang(cfg, state, _uid))
            if _sig_events:
                save_state(state)
        except Exception as exc:
            print(f"signal rules error: {exc}")
        # whale-buy + graduation alerts (meme mode only)
        try:

            whale = whale_alerts.check_whale_alerts(cfg, state)
            for err in whale.get("errors", []):
                print(f"whale: {err}")
            for alert in whale.get("alerts", []):
                if (str(alert["user_id"]) == str(admin_id_of(cfg))
                        and not notify_admin(cfg)):
                    continue
                try:
                    tg.send(int(alert["user_id"]),
                            whale_alerts.format_whale_alert(
                                alert, push_lang(cfg, state,
                                                 alert["user_id"])))
                except Exception:
                    pass
            if whale.get("alerts") or whale.get("pools_checked"):
                save_state(state)
        except Exception as exc:
            print(f"whale poll error: {exc}")
        try:
            grad = graduation.check_graduations(cfg, state)
            for err in grad.get("errors", []):
                print(f"graduation: {err}")
            for alert in grad.get("alerts", []):
                recipients = {int(u) for u in alert["user_ids"]}
                if alert["broadcast"] and state.get("alerts_on", True):
                    recipients.update(
                        int(c) for c in broadcast_chats(cfg, state)
                        if graduation.graduation_enabled(state, c))
                for chat_id in recipients:
                    try:
                        tg.send(chat_id,
                                graduation.format_graduation_alert(
                                    alert, push_lang(cfg, state,
                                                     chat_id)))
                    except Exception:
                        pass
            if grad.get("alerts") or grad.get("mints_checked"):
                save_state(state)
        except Exception as exc:
            print(f"graduation poll error: {exc}")
        # weekly contest rollover (Mondays 00:00 Tehran, cheap no-op)
        try:
            res = lb.maybe_rollover(state)
            if res.get("rolled") or res.get("initialized"):
                save_state(state)
            winner = res.get("winner")
            if winner:
                winners = (state.get("contest") or {}).get(
                    "winners") or []
                if winners and winners[-1].get("uid"):
                    wuid = winners[-1]["uid"]
                    try:
                        tg.send(int(wuid), t(
                            push_lang(cfg, state, wuid), "contest_won",
                            pnl=float(winner.get("pnl_pct") or 0)))
                    except Exception:
                        pass
        except Exception as exc:
            print(f"contest rollover error: {exc}")
        # scheduled daily report / Friday league card (guarded in state)
        try:
            maybe_send_scheduled(cfg, state, tg)
        except Exception as exc:
            print(f"scheduled report error: {exc}")
        save_state(state)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nMemeify stopped.")
        sys.exit(0)
