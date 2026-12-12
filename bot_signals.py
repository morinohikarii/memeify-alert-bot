"""Bot UI + engine glue for indicator analysis & signal builder.

Glass-button flows (edit-in-place via bot.py's show()):
  analysis -> coin picker -> analysis:<mint> (photo card + text)
  signals  -> rules list / new-rule preset flow / backtest
Virtual money only; analysis is rule-based, never a prediction.
"""

import json
import os
import time
import urllib.request

import ai_analysis
import analysis_card
import indicators
import majors
import signal_rules
from i18n import t
from paper import get_user_portfolio, manual_buy, manual_sell
from scanner import LiveClient, best_solana_pair

GT_BASE = "https://api.geckoterminal.com/api/v2"
GT_TFS = {"1m": ("minute", 1), "5m": ("minute", 5), "15m": ("minute", 15),
          "1h": ("hour", 1), "4h": ("hour", 4), "1d": ("day", 1)}
_cache = {}
BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def fetch_candles_for(cfg, mint, tf="15m", client=None, fetch_json=None):
    """Candles for a major symbol/mint or a meme mint (cached 60s)."""
    sym = majors.symbol_of_mint(mint) or (
        mint.strip().upper() if majors.is_major_symbol(mint or "") else None)
    if sym:
        return majors.fetch_candles(sym, tf, limit=300)
    key = (mint, tf)
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < 60:
        return hit[1]
    candles = None
    try:
        client = client or LiveClient(cfg)
        pair = best_solana_pair(client.token_pairs(mint) or [])
        if pair and pair.get("pairAddress"):
            unit, agg = GT_TFS.get(tf, GT_TFS["15m"])
            url = (f"{GT_BASE}/networks/solana/pools/"
                   f"{pair['pairAddress']}/ohlcv/{unit}"
                   f"?aggregate={agg}&limit=300&currency=usd")
            if fetch_json:
                payload = fetch_json(url)
            else:
                req = urllib.request.Request(
                    url, headers={"User-Agent": "memeify/1.0",
                                  "Accept": "application/json"})
                with urllib.request.urlopen(req, timeout=15) as resp:
                    payload = json.load(resp)
            rows = (((payload or {}).get("data") or {})
                    .get("attributes") or {}).get("ohlcv_list") or []
            candles = [{"t": int(r[0]), "o": float(r[1]),
                        "h": float(r[2]), "l": float(r[3]),
                        "c": float(r[4]), "v": float(r[5])}
                       for r in rows if len(r) >= 6]
            candles.sort(key=lambda x: x["t"])
    except Exception:
        candles = None
    _cache[key] = (time.time(), candles)
    return candles


def symbol_for(cfg, state, mint):
    sym = majors.symbol_of_mint(mint)
    if sym:
        return sym
    for item in reversed((state or {}).get("recent_alerts") or []):
        if item.get("mint") == mint and item.get("symbol"):
            return item["symbol"]
    return (mint or "?")[:8]


def coin_choices(cfg, state, uid):
    """[(mint, symbol)] for pickers: majors list or meme positions/alerts."""
    if majors.mode_of(cfg) == "majors":
        return [(majors.mint_of(s), s) for s in majors.SYMBOLS]
    seen, out = set(), []
    pf = ((state or {}).get("users") or {}).get(str(uid)) or {}
    for pos in pf.get("positions") or []:
        if pos.get("mint") and pos["mint"] not in seen:
            seen.add(pos["mint"])
            out.append((pos["mint"], pos.get("symbol") or "?"))
    for item in reversed((state or {}).get("recent_alerts") or []):
        mint = item.get("mint")
        if mint and mint not in seen and not mint.startswith("0x"):
            seen.add(mint)
            out.append((mint, item.get("symbol") or "?"))
        if len(out) >= 12:
            break
    return out[:12]


def _grid(buttons, per_row=4):
    return [buttons[i:i + per_row]
            for i in range(0, len(buttons), per_row)]


def fetch_candles_best(cfg, mint, tf="15m", candle_fn=None):
    """Try requested tf, then finer tfs, until >=30 candles (fresh
    memecoins often only have 1m/5m history)."""
    fn = candle_fn or fetch_candles_for
    candles = fn(cfg, mint, tf)
    if candles and len(candles) >= 30:
        return candles
    for alt in ("5m", "1m", "1h"):
        if alt == tf:
            continue
        try:
            got = fn(cfg, mint, alt)
        except Exception:
            got = None
        if got and len(got) > len(candles or []):
            candles = got
        if candles and len(candles) >= 30:
            break
    return candles


def meta_for(cfg, state, mint):
    """DexScreener snapshot meta for fresh-token fallback analysis."""
    meta = {}
    for item in reversed((state or {}).get("recent_alerts") or []):
        if item.get("mint") == mint:
            if item.get("radar_score") is not None:
                meta["radar_score"] = item["radar_score"]
            if item.get("price_usd"):
                meta["price_usd"] = item["price_usd"]
            break
    try:
        client = LiveClient(cfg)
        pair = best_solana_pair(client.token_pairs(mint) or [])
        if pair:
            chg = pair.get("priceChange") or {}
            vol = pair.get("volume") or {}
            txns = (pair.get("txns") or {}).get("h24") or {}
            meta.update({
                "price_usd": float(pair["priceUsd"])
                if pair.get("priceUsd") else meta.get("price_usd"),
                "change_m5": chg.get("m5"), "change_h1": chg.get("h1"),
                "change_h24": chg.get("h24"),
                "liquidity_usd": (pair.get("liquidity") or {}).get("usd"),
                "market_cap_usd": pair.get("marketCap") or pair.get("fdv"),
                "volume_h24_usd": vol.get("h24"),
                "buys_h24": txns.get("buys"),
                "sells_h24": txns.get("sells"),
            })
            created = pair.get("pairCreatedAt")
            if created:
                meta["pair_age_hours"] = round(
                    (time.time() * 1000 - created) / 3600000, 1)
            if meta.get("radar_score") is None:
                from rug_radar import score_mint
                scored = score_mint(client, mint, has_profile=False,
                                    boosted=False)
                if scored and not scored.get("error"):
                    meta["radar_score"] = scored.get("score")
    except Exception:
        pass
    return meta


def analysis_picker(cfg, state, uid, lang="fa"):
    choices = coin_choices(cfg, state, uid)
    buttons = [{"text": f"🔍 {sym}", "callback_data": f"ana:{mint}"}
               for mint, sym in choices]
    rows = _grid(buttons, 4 if majors.mode_of(cfg) == "majors" else 3)
    rows.append([{"text": ai_analysis.at(lang, "btn_ai"),
                  "callback_data": "aianalysis", "style": "primary"}])
    rows.append([{"text": t(lang, "btn_back_menu"),
                  "callback_data": "start_menu"}])
    text = indicators.it(lang, "choose_coin")
    if majors.mode_of(cfg) != "majors":
        text += "\n/analysis <mint>"
    return text, {"inline_keyboard": rows}


def analysis_payload(cfg, state, mint, lang="fa", tf="15m",
                     candle_fn=None):
    """(png_bytes|None, text) for one coin/token analysis."""
    candles = fetch_candles_best(cfg, mint, tf, candle_fn)
    symbol = symbol_for(cfg, state, mint)
    result = indicators.analyze(candles or [], symbol)
    if not result.get("ok"):
        meta = meta_for(cfg, state, mint)
        meta["candles"] = len(candles or [])
        result = indicators.analyze_snapshot(symbol, meta)
    text = indicators.format_analysis(result, lang, tf)
    png = None
    if result.get("ok"):
        try:
            png = analysis_card.render_analysis_card(result, candles, tf)
        except Exception:
            png = None
    return png, text


# --------------------------------------------------------- AI analysis --
def resolve_coin_arg(cfg, state, arg):
    """Command arg -> mint: major symbol, known meme symbol, or mint."""
    arg = (arg or "").strip()
    if not arg:
        return ""
    if majors.is_major_symbol(arg) or majors.symbol_of_mint(arg):
        return majors.mint_of(majors.symbol_of_mint(arg) or arg)
    for mint, sym in coin_choices(cfg, state, 0):
        if sym.upper() == arg.upper():
            return mint
    for item in reversed((state or {}).get("recent_alerts") or []):
        if (item.get("symbol") or "").upper() == arg.upper() \
                and item.get("mint"):
            return item["mint"]
    return arg


def ai_picker(cfg, state, uid, lang="fa", base_dir=None):
    """Coin picker for AI analysis, or the friendly coming-soon text
    when no API key is installed on the server yet."""
    back = [{"text": t(lang, "btn_back_menu"),
             "callback_data": "start_menu"}]
    if not ai_analysis.has_key(cfg, base_dir or BASE_DIR):
        return ai_analysis.at(lang, "ai_coming_soon"), \
            {"inline_keyboard": [[
                {"text": indicators.it(lang, "btn_analysis"),
                 "callback_data": "analysis", "style": "primary"}],
                back]}
    choices = coin_choices(cfg, state, uid)
    buttons = [{"text": f"🤖 {sym}", "callback_data": f"aiana:{mint}"}
               for mint, sym in choices]
    rows = _grid(buttons, 4 if majors.mode_of(cfg) == "majors" else 3)
    rows.append(back)
    limit = int(ai_analysis.ai_config(cfg).get("daily_limit") or 5)
    text = ai_analysis.at(lang, "ai_choose", limit=limit)
    if majors.mode_of(cfg) != "majors":
        text += "\n" + ai_analysis.at(lang, "ai_usage_hint")
    return text, {"inline_keyboard": rows}


def _ai_extras(cfg, state, mint):
    """(change24h_pct, volume_usd, radar_score, liquidity_usd).

    Majors: Binance ticker. Memes: DexScreener pair + rug-radar score
    (recent-alert score when known, else a fresh score_mint). All
    fail-soft: missing pieces are simply left out of the snapshot.
    """
    sym = majors.symbol_of_mint(mint)
    if sym:
        tick = (majors.fetch_tickers() or {}).get(sym) or {}
        return (tick.get("change24h_pct"), tick.get("volume_usd"),
                None, None)
    change = volume = liquidity = radar = None
    for item in reversed((state or {}).get("recent_alerts") or []):
        if item.get("mint") == mint and item.get("radar_score") is not None:
            radar = item["radar_score"]
            break
    try:
        client = LiveClient(cfg)
        pair = best_solana_pair(client.token_pairs(mint) or [])
        if pair:
            change = (pair.get("priceChange") or {}).get("h24")
            volume = (pair.get("volume") or {}).get("h24")
            liquidity = (pair.get("liquidity") or {}).get("usd")
        if radar is None:
            from rug_radar import score_mint
            scored = score_mint(client, mint, has_profile=False,
                                boosted=False)
            if scored and not scored.get("error"):
                radar = scored.get("score")
                if liquidity is None:
                    liquidity = scored.get("liquidity_usd")
    except Exception:
        pass
    return change, volume, radar, liquidity


def ai_payload(cfg, state, uid, mint, lang="fa", tf="15m",
               candle_fn=None, extras_fn=None, llm_post=None,
               base_dir=None, now=None):
    """Localized AI-analysis text for one coin/token (never raises)."""
    mint = resolve_coin_arg(cfg, state, mint)
    if not ai_analysis.has_key(cfg, base_dir or BASE_DIR):
        return ai_analysis.at(lang, "ai_coming_soon")
    candles = fetch_candles_best(cfg, mint, tf, candle_fn)
    symbol = symbol_for(cfg, state, mint)
    result = indicators.analyze(candles or [], symbol)
    if not result.get("ok"):
        meta = meta_for(cfg, state, mint)
        meta["candles"] = len(candles or [])
        result = indicators.analyze_snapshot(symbol, meta)
        if not result.get("ok"):
            return indicators.it(lang, "not_enough")
    change, volume, radar, liquidity = (extras_fn or _ai_extras)(
        cfg, state, mint)
    snapshot = ai_analysis.build_snapshot(
        symbol, mint, majors.mode_of(cfg), result, candles,
        change24h_pct=change, volume_usd=volume, radar_score=radar,
        liquidity_usd=liquidity)
    _status, text = ai_analysis.analyze_with_ai(
        cfg, state, uid, snapshot, lang,
        base_dir=base_dir or BASE_DIR, http_post=llm_post, now=now)
    return text


def signals_screen(cfg, state, uid, lang="fa"):
    pf = get_user_portfolio(state, uid, cfg)
    rules = signal_rules.list_rules(pf)
    lines = [indicators.it(lang, "signals_title",
                           count=len(rules),
                           max=signal_rules.MAX_RULES), ""]
    if not rules:
        lines.append(indicators.it(lang, "signals_empty"))
    rows = []
    for rule in rules:
        state_icon = "🟢" if rule.get("enabled", True) else "⚪"
        lines.append(f"{state_icon} {signal_rules.describe_rule(rule, lang)}")
        rows.append([
            {"text": ("⏸ " if rule.get("enabled", True) else "▶️ ")
                     + (rule.get("symbol") or "?"),
             "callback_data": f"sig:toggle:{rule['id']}"},
            {"text": "🗑", "callback_data": f"sig:del:{rule['id']}",
             "style": "danger"},
            {"text": indicators.it(lang, "btn_backtest"),
             "callback_data": f"sig:bt:{rule['id']}"},
        ])
    lines += ["", indicators.it(lang, "signals_how")]
    rows.append([{"text": indicators.it(lang, "btn_new_rule"),
                  "callback_data": "sig:new", "style": "primary"}])
    rows.append([{"text": t(lang, "btn_back_menu"),
                  "callback_data": "start_menu"}])
    return "\n".join(lines), {"inline_keyboard": rows}


def _pending(state, uid):
    return state.setdefault("pending_signal", {}).setdefault(str(uid), {})


def handle_callback(cfg, state, uid, data, lang="fa"):
    """Returns (text, markup) or ('photo', png, caption, markup) or None
    when data is not ours. Caller shows/sends + saves state."""
    pf = get_user_portfolio(state, uid, cfg)
    if data == "analysis":
        return analysis_picker(cfg, state, uid, lang)
    if data == "aianalysis":
        return ai_picker(cfg, state, uid, lang)
    if data.startswith("aiana:"):
        mint = data[len("aiana:"):]
        text = ai_payload(cfg, state, uid, mint, lang)
        markup = {"inline_keyboard": [[
            {"text": indicators.it(lang, "btn_analysis"),
             "callback_data": f"ana:{mint}"},
            {"text": t(lang, "btn_back_menu"),
             "callback_data": "start_menu"}]]}
        return text, markup
    if data.startswith("ana:"):
        mint = data[4:]
        png, text = analysis_payload(cfg, state, mint, lang)
        markup = {"inline_keyboard": [[
            {"text": ai_analysis.at(lang, "btn_ai"),
             "callback_data": f"aiana:{mint}", "style": "primary"}],
            [{"text": indicators.it(lang, "btn_signals"),
              "callback_data": "signals"},
             {"text": t(lang, "btn_back_menu"),
              "callback_data": "start_menu"}]]}
        if png:
            return ("photo", png, text, markup)
        return text, markup
    if data == "signals":
        return signals_screen(cfg, state, uid, lang)
    if data == "sig:new":
        _pending(state, uid).clear()
        choices = coin_choices(cfg, state, uid)
        buttons = [{"text": sym, "callback_data": f"sig:coin:{mint}"}
                   for mint, sym in choices]
        rows = _grid(buttons, 4 if majors.mode_of(cfg) == "majors" else 3)
        rows.append([{"text": t(lang, "btn_back_menu"),
                      "callback_data": "signals"}])
        return indicators.it(lang, "choose_coin"), \
            {"inline_keyboard": rows}
    if data.startswith("sig:coin:"):
        mint = data[len("sig:coin:"):]
        pend = _pending(state, uid)
        pend.clear()
        pend.update({"mint": mint, "symbol": symbol_for(cfg, state, mint)})
        rows = [[{"text": indicators.it(lang, "preset_" + name),
                  "callback_data": f"sig:preset:{name}"}]
                for name in indicators.PRESETS]
        rows.append([{"text": t(lang, "btn_back_menu"),
                      "callback_data": "signals"}])
        return indicators.it(lang, "choose_template"), \
            {"inline_keyboard": rows}
    if data.startswith("sig:preset:"):
        preset = data[len("sig:preset:"):]
        pend = _pending(state, uid)
        if preset not in indicators.PRESETS or not pend.get("mint"):
            return signals_screen(cfg, state, uid, lang)
        pend["preset"] = preset
        rows = [[
            {"text": indicators.it(lang, "action_alert"),
             "callback_data": "sig:action:alert"},
            {"text": indicators.it(lang, "action_buy"),
             "callback_data": "sig:action:buy", "style": "success"},
            {"text": indicators.it(lang, "action_sell"),
             "callback_data": "sig:action:sell", "style": "danger"},
        ], [{"text": t(lang, "btn_back_menu"),
             "callback_data": "signals"}]]
        return indicators.it(lang, "choose_action"), \
            {"inline_keyboard": rows}
    if data.startswith("sig:action:"):
        action = data[len("sig:action:"):]
        pend = _pending(state, uid)
        if action == "buy":
            pend["action"] = action
            amounts = [10, 25, 50, 100] if majors.mode_of(cfg) != "majors" \
                else [50, 100, 500, 1000]
            rows = [[{"text": f"${a}", "callback_data": f"sig:usd:{a}"}
                     for a in amounts],
                    [{"text": t(lang, "btn_back_menu"),
                      "callback_data": "signals"}]]
            return indicators.it(lang, "choose_amount"), \
                {"inline_keyboard": rows}
        return _create_from_pending(cfg, state, uid, lang, action)
    if data.startswith("sig:usd:"):
        try:
            usd = float(data[len("sig:usd:"):])
        except ValueError:
            usd = 50.0
        return _create_from_pending(cfg, state, uid, lang, "buy", usd)
    if data.startswith("sig:toggle:"):
        enabled = signal_rules.toggle_rule(pf, data[len("sig:toggle:"):])
        text, markup = signals_screen(cfg, state, uid, lang)
        if enabled is not None:
            text = indicators.it(
                lang, "rule_toggled",
                state=indicators.it(lang, "on" if enabled else "off")) \
                + "\n\n" + text
        return text, markup
    if data.startswith("sig:del:"):
        signal_rules.delete_rule(pf, data[len("sig:del:"):])
        text, markup = signals_screen(cfg, state, uid, lang)
        return indicators.it(lang, "rule_deleted") + "\n\n" + text, markup
    if data.startswith("sig:bt:"):
        rule_id = data[len("sig:bt:"):]
        rule = next((r for r in signal_rules.list_rules(pf)
                     if r.get("id") == rule_id), None)
        if rule is None:
            return signals_screen(cfg, state, uid, lang)
        candles = fetch_candles_for(cfg, rule["mint"],
                                    rule.get("tf") or "15m")
        result = indicators.backtest(
            candles or [], rule.get("conditions"), rule.get("logic"),
            sl_pct=rule.get("sl_pct") or -8.0,
            tp_pct=rule.get("tp_pct") or 50.0)
        text = indicators.format_backtest(
            result, rule.get("symbol") or "?",
            rule.get("preset") or "custom", lang,
            rule.get("tf") or "15m")
        _t, markup = signals_screen(cfg, state, uid, lang)
        return text, markup
    return None


def _create_from_pending(cfg, state, uid, lang, action, usd=None):
    pend = _pending(state, uid)
    preset = indicators.PRESETS.get(pend.get("preset") or "")
    if not preset or not pend.get("mint"):
        return signals_screen(cfg, state, uid, lang)
    pf = get_user_portfolio(state, uid, cfg)
    rule, err = signal_rules.add_rule(pf, {
        "mint": pend["mint"], "symbol": pend.get("symbol"),
        "tf": "15m", "conditions": preset["conditions"],
        "logic": preset["logic"], "action": action, "usd": usd,
        "preset": pend["preset"],
    })
    pend.clear()
    text, markup = signals_screen(cfg, state, uid, lang)
    if err == "max_rules":
        head = indicators.it(lang, "max_rules",
                             max=signal_rules.MAX_RULES)
    elif err:
        head = indicators.it(lang, "fired_fail", err=err)
    else:
        head = indicators.it(
            lang, "rule_created",
            desc=signal_rules.describe_rule(rule, lang))
    return head + "\n\n" + text, markup


def run_signal_cycle(cfg, state, tg, lang_of, now=None):
    """Evaluate rules, execute alert/buy/sell, notify. Returns events."""
    def provider(mint, tf):
        return fetch_candles_for(cfg, mint, tf)
    events = signal_rules.check_rules(state, provider, now=now)
    for event in events:
        uid, rule, price = event["user_id"], event["rule"], event["price"]
        lang = lang_of(uid)
        desc = signal_rules.describe_rule(rule, lang)
        lines = [indicators.it(lang, "fired", desc=desc,
                               price=f"{price:,.6g}")]
        pf = get_user_portfolio(state, uid, cfg)
        action = rule.get("action") or "alert"
        try:
            if action == "buy":
                quote = {"mint": rule["mint"], "price_usd": price,
                         "name": rule.get("symbol"),
                         "symbol": rule.get("symbol"),
                         "chain": "majors" if majors.symbol_of_mint(
                             rule["mint"]) else "solana"}
                pos, err = manual_buy(
                    cfg, pf, quote, rule.get("usd") or 10,
                    sl_pct=rule.get("sl_pct"), tp_pct=rule.get("tp_pct"))
                lines.append(indicators.it(
                    lang, "fired_buy", usd=f"{float(rule.get('usd') or 0):,.0f}",
                    symbol=rule.get("symbol")) if not err else
                    indicators.it(lang, "fired_fail", err=err))
            elif action == "sell":
                trade, err = manual_sell(cfg, pf, rule["mint"], "all",
                                         price)
                lines.append(indicators.it(
                    lang, "fired_sell", symbol=rule.get("symbol"))
                    if not err else
                    indicators.it(lang, "fired_fail", err=err))
        except Exception as exc:
            lines.append(indicators.it(lang, "fired_fail", err=str(exc)))
        lines.append(indicators.it(lang, "disclaimer"))
        try:
            tg.send(int(uid), "\n".join(lines))
        except Exception:
            pass
    return events
