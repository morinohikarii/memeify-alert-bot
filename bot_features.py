"""Bot UI + cycle helpers for the 8 feature modules (copy-trading,
risk, whale, graduation, leaderboard, journal, signal channel, BSC).

Kept out of bot.py so the main loop stays readable. All user-facing
text goes through i18n.t (fa/en/ru/zh). Virtual money only.
"""

import copytrade
import graduation
import journal
import leaderboard as lb
import risk
import whale_alerts
from i18n import t


def _toggle(text, data, on):
    btn = {"text": text, "callback_data": data}
    if on:
        btn["style"] = "success"
    return btn


def _onoff(lang, on):
    return t(lang, "on" if on else "off")


# ---------------------------------------------------------- copy/risk UI

_CYCLES = {
    "copy:max_usd": ("copy", "max_usd_per_copy", [5, 10, 20, 50]),
    "copy:min_wallets": ("copy", "min_wallets", [2, 3, 4, 5]),
    "copy:radar_floor": ("copy", "radar_floor", [70, 75, 80, 85]),
    "copy:daily_cap": ("copy", "daily_loss_cap_usd", [10, 30, 50, 100]),
    "copy:max_open": ("copy", "max_open_copies", [1, 2, 3, 4, 5]),
    "risk:base": ("risk", "base_usd", [5, 10, 20, 50]),
    "whale:threshold": ("whale", "threshold_usd",
                        [1000, 2500, 5000, 10000, 25000]),
}


def copytrade_screen(cfg, state, uid, lang="fa"):
    """(text, keyboard) for copy-trading + risk + whale/grad toggles."""
    cs = copytrade.peek_settings(state, uid)
    rs = risk.peek_settings(state, uid)
    ws = whale_alerts.get_whale_settings(state, uid, cfg)
    grad_on = graduation.graduation_enabled(state, uid)
    lines = [
        t(lang, "copy_title"), "", t(lang, "copy_intro"), "",
        t(lang, "copy_line_enabled", state=_onoff(lang, cs["enabled"])),
        t(lang, "copy_line_max_usd", value=f"{cs['max_usd_per_copy']:g}"),
        t(lang, "copy_line_max_open", value=cs["max_open_copies"],
          open=len(copytrade.open_copy_mints(state, uid))),
        t(lang, "copy_line_daily_cap",
          value=f"{cs['daily_loss_cap_usd']:g}",
          loss=f"{copytrade.daily_loss_usd(state, uid):.2f}"),
        t(lang, "copy_line_radar_floor", value=f"{cs['radar_floor']:g}"),
        t(lang, "copy_line_min_wallets", value=cs["min_wallets"]), "",
        t(lang, "risk_line_enabled", state=_onoff(lang, rs["enabled"])),
        t(lang, "risk_line_base", value=f"{rs['base_usd']:g}"),
        t(lang, "risk_line_caps", per=f"{rs['max_pct_equity']:g}",
          total=f"{rs['max_total_exposure_pct']:g}"),
        t(lang, "risk_line_manual",
          state=_onoff(lang, rs["apply_to_manual"])), "",
        t(lang, "whale_status", state=_onoff(lang, ws["enabled"]),
          threshold=ws["threshold_usd"]),
        t(lang, "grad_status", state=_onoff(lang, grad_on)),
    ]
    rows = [
        [_toggle(t(lang, "btn_copy_on" if cs["enabled"]
                   else "btn_copy_off"), "copy:toggle", cs["enabled"])],
        [{"text": t(lang, "btn_copy_max_usd",
                    value=f"{cs['max_usd_per_copy']:g}"),
          "callback_data": "copy:max_usd"},
         {"text": t(lang, "btn_copy_min_wallets",
                    value=cs["min_wallets"]),
          "callback_data": "copy:min_wallets"}],
        [{"text": t(lang, "btn_copy_radar_floor",
                    value=f"{cs['radar_floor']:g}"),
          "callback_data": "copy:radar_floor"},
         {"text": t(lang, "btn_copy_daily_cap",
                    value=f"{cs['daily_loss_cap_usd']:g}"),
          "callback_data": "copy:daily_cap"}],
        [{"text": t(lang, "btn_copy_max_open",
                    value=cs["max_open_copies"]),
          "callback_data": "copy:max_open"}],
        [_toggle(t(lang, "btn_risk_on" if rs["enabled"]
                   else "btn_risk_off"), "risk:toggle", rs["enabled"])],
        [{"text": t(lang, "btn_risk_base", value=f"{rs['base_usd']:g}"),
          "callback_data": "risk:base"}],
        [_toggle(t(lang, "btn_risk_manual_on" if rs["apply_to_manual"]
                   else "btn_risk_manual_off"),
                 "risk:manual_toggle", rs["apply_to_manual"])],
        [_toggle(t(lang, "whale_enabled_msg" if ws["enabled"]
                   else "whale_disabled_msg"),
                 "whale:toggle", ws["enabled"]),
         {"text": f"🐋 ${ws['threshold_usd']:,.0f}",
          "callback_data": "whale:threshold"}],
        [_toggle(t(lang, "grad_enabled_msg" if grad_on
                   else "grad_disabled_msg"),
                 "grad:toggle", grad_on)],
        [{"text": t(lang, "btn_back") if _has(lang, "btn_back")
          else "⬅️", "callback_data": "start_menu"}],
    ]
    return "\n".join(lines), {"inline_keyboard": rows}


def _has(lang, key):
    from i18n import TEXT
    return key in TEXT.get(lang, {})


def handle_copytrade_callback(cfg, state, uid, data, lang="fa"):
    """Mutate settings for copy:/risk:/whale:/grad: callbacks.
    Returns True if handled. Caller saves state + re-renders."""
    if data == "copy:toggle":
        cur = copytrade.peek_settings(state, uid)["enabled"]
        copytrade.update_settings(state, uid, enabled=not cur)
    elif data == "risk:toggle":
        cur = risk.peek_settings(state, uid)["enabled"]
        risk.update_settings(state, uid, enabled=not cur)
    elif data == "risk:manual_toggle":
        cur = risk.peek_settings(state, uid)["apply_to_manual"]
        risk.update_settings(state, uid, apply_to_manual=not cur)
    elif data == "whale:toggle":
        cur = whale_alerts.get_whale_settings(state, uid, cfg)["enabled"]
        whale_alerts.set_whale_settings(state, uid, enabled=not cur,
                                        cfg=cfg)
    elif data == "grad:toggle":
        cur = graduation.graduation_enabled(state, uid)
        graduation.set_graduation_enabled(state, uid, not cur)
    elif data in _CYCLES:
        kind, key, presets = _CYCLES[data]
        if kind == "copy":
            cur = copytrade.peek_settings(state, uid)[key]
            nxt = _next(presets, cur)
            copytrade.update_settings(state, uid, **{key: nxt})
        elif kind == "risk":
            cur = risk.peek_settings(state, uid)[key]
            risk.update_settings(state, uid, **{key: _next(presets, cur)})
        else:
            cur = whale_alerts.get_whale_settings(
                state, uid, cfg)[key]
            whale_alerts.set_whale_settings(
                state, uid, threshold_usd=_next(presets, cur), cfg=cfg)
    else:
        return False
    return True


def _next(presets, cur):
    for p in presets:
        if p > cur:
            return p
    return presets[0]


# ------------------------------------------------------------- leaderboard

def leaderboard_screen(cfg, state, uid, lang="fa", period="weekly"):
    status = lb.contest_status(state)
    rows = lb.rankings(state, period, viewer_uid=uid, limit=20)
    entry = lb.get_entry(state, uid)
    opted = bool(entry and entry.get("opt_in"))
    lines = [t(lang, "lb_title"), "",
             t(lang, "contest_line",
               participants=status.get("participants", 0))]
    last = status.get("last_winner")
    if last:
        lines.append(t(lang, "contest_last_winner",
                       name=last.get("display_name", "?"),
                       pnl=float(last.get("pnl_pct") or 0)))
    lines.append("")
    lines.append("📅 " + t(lang, "lb_weekly" if period == "weekly"
                            else "lb_all_time"))
    if not rows:
        lines.append(t(lang, "lb_empty"))
    for r in rows:
        lines.append(t(
            lang, "lb_line", rank=r["rank"],
            badge=(r.get("badge") or "") + (" " if r.get("badge") else ""),
            name=r["display_name"], pnl=float(r["pnl_pct"]),
            trades=r["trades"],
            you=t(lang, "lb_you") if r.get("is_you") else ""))
    kb_rows = [
        [{"text": t(lang, "lb_weekly"),
          "callback_data": "lb_period:weekly"},
         {"text": t(lang, "lb_all_time"),
          "callback_data": "lb_period:all_time"}],
    ]
    if opted:
        kb_rows.append([
            {"text": t(lang, "lb_optout_btn"),
             "callback_data": "lb_optout", "style": "danger"},
            {"text": t(lang, "lb_hide_btn"),
             "callback_data": "lb_hide"}])
    else:
        kb_rows.append([{"text": t(lang, "lb_optin_btn"),
                         "callback_data": "lb_optin",
                         "style": "success"}])
    kb_rows.append([{"text": "⬅️", "callback_data": "start_menu"}])
    return "\n".join(lines), {"inline_keyboard": kb_rows}


# ----------------------------------------------------------------- journal

REASONS = ("momentum", "news", "smart_money", "fomo", "other")


def journal_prompt(symbol, mint, lang="fa"):
    rows = [
        [{"text": t(lang, "journal_reason_momentum"),
          "callback_data": f"jr:momentum:{mint}"},
         {"text": t(lang, "journal_reason_news"),
          "callback_data": f"jr:news:{mint}"}],
        [{"text": t(lang, "journal_reason_smart_money"),
          "callback_data": f"jr:smart_money:{mint}"},
         {"text": t(lang, "journal_reason_fomo"),
          "callback_data": f"jr:fomo:{mint}"}],
        [{"text": t(lang, "journal_reason_other"),
          "callback_data": f"jr:other:{mint}"},
         {"text": t(lang, "journal_skip"),
          "callback_data": f"jr:skip:{mint}"}],
    ]
    return (t(lang, "journal_prompt", symbol=symbol),
            {"inline_keyboard": rows})


def journal_screen(state, uid, lang="fa"):
    summary = journal.weekly_summary(state, uid)
    lines = [t(lang, "journal_title"), ""]
    if not summary["count"] and not summary["open_count"]:
        lines.append(t(lang, "journal_empty"))
    else:
        lines.append(t(lang, "journal_summary_line",
                       count=summary["count"],
                       win_rate=summary["win_rate_pct"] or 0,
                       avg=summary["avg_pnl_pct"] or 0))
        best = summary.get("best_reason")
        if best:
            lines.append(t(
                lang, "journal_best_reason",
                reason=t(lang, "journal_reason_" + best),
                avg=summary["by_reason"][best]["avg_pnl_pct"] or 0))
        for m in summary.get("biggest_mistakes", []):
            reason = m.get("reason")
            label = (t(lang, "journal_reason_" + reason)
                     if reason in REASONS else t(lang, "journal_skip"))
            lines.append(t(lang, "journal_mistake_line",
                           symbol=m.get("symbol", "?"),
                           pnl=float(m.get("pnl_pct") or 0),
                           reason=label))
        entries = journal.entries_for(state, uid, limit=5)
        if entries:
            lines.append("")
            for e in entries:
                reason = e.get("reason")
                label = (t(lang, "journal_reason_" + reason)
                         if reason in REASONS
                         else t(lang, "journal_skip"))
                pnl = e.get("pnl_pct")
                lines.append(
                    f"• {e.get('symbol', '?')} — {label}"
                    + (f" ({pnl:+.2f}%)" if pnl is not None else ""))
    kb = {"inline_keyboard": [[{"text": "⬅️",
                                "callback_data": "start_menu"}]]}
    return "\n".join(lines), kb


# ---------------------------------------------------------------- BSC text

def bsc_alert_text(cand, lang="fa"):
    lines = [t(lang, "bsc_alert_title"), "",
             f"🪙 {cand.get('name', '?')} (${cand.get('symbol', '?')})",
             t(lang, "chain_line", chain="BSC")]
    if cand.get("price_usd"):
        lines.append(f"💲 ${cand['price_usd']:.8g}")
    if cand.get("liquidity_usd"):
        lines.append(f"💧 ${cand['liquidity_usd']:,.0f}")
    if cand.get("radar_score") is not None:
        lines.append(f"📡 {cand['radar_score']}/100 — "
                     + t(lang, "band_unknown"))
    lines.append(t(lang, "bsc_unknown_safety"))
    lines.append(f"`{cand.get('mint', '')}`")
    if cand.get("dexscreener_url"):
        lines.append(cand["dexscreener_url"])
    return "\n".join(lines)
