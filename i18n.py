"""Memeify bot translations (fa/en/ru/zh).

Persian is the default and the fallback for any missing key.  This module
only contains presentation text and per-user language preferences; it has
no trading logic and never changes prices, symbols, mint addresses, or
callback/command names.
"""

import re

SUPPORTED_LANGUAGES = ("fa", "en", "ru", "zh")
DEFAULT_LANGUAGE = "fa"
LANGUAGE_NAMES = {
    "fa": "فارسی",
    "en": "English",
    "ru": "Русский",
    "zh": "中文",
}


def normalize_language(value):
    """Return a supported language code, defaulting to Persian."""
    if not value:
        return DEFAULT_LANGUAGE
    code = str(value).strip().lower().replace("_", "-").split("-")[0]
    return code if code in SUPPORTED_LANGUAGES else DEFAULT_LANGUAGE


def detect_language(language_code):
    """Detect fa/en/ru/zh from a Telegram ``language_code`` prefix."""
    return normalize_language(language_code)


def get_user_language(state, user_id, language_code=None):
    """Return and persist a user's language.

    Preferences live in the additive top-level ``user_lang`` map.  This is
    deliberately separate from ``users`` so choosing a language can never
    create, move, or overwrite a paper portfolio.  On first contact the
    Telegram language is detected; an existing explicit choice always
    wins over later Telegram language codes.
    """
    prefs = state.setdefault("user_lang", {})
    if not isinstance(prefs, dict):
        prefs = {}
        state["user_lang"] = prefs
    uid = str(user_id)
    current = prefs.get(uid)
    if current in SUPPORTED_LANGUAGES:
        return current
    detected = detect_language(language_code)
    prefs[uid] = detected
    return detected


def set_user_language(state, user_id, language):
    """Persist an explicit language choice and return its code."""
    lang = normalize_language(language)
    prefs = state.setdefault("user_lang", {})
    if not isinstance(prefs, dict):
        prefs = {}
        state["user_lang"] = prefs
    prefs[str(user_id)] = lang
    return lang


TEXT = {
    "fa": {
        "btn_panel": "📱 پنل و مینی‌اپ", "btn_portfolio": "📊 سبد مجازی",
        "btn_trades": "📜 تریدها", "btn_filters": "🧪 فیلترها",
        "btn_watch": "🐋 واچ‌لیست", "btn_league": "🏆 لیگ پیپرتریدینگ",
        "btn_manual": "💸 ترید دستی", "btn_language": "🌐 زبان / Language",
        "btn_alerts_on": "🔔 هشدار: روشن", "btn_alerts_off": "🔕 هشدار: خاموش",
        "rk_panel": "📱 پنل و مینی‌اپ", "rk_chart": "📈 نمودار",
        "rk_portfolio": "💸 سبد من", "rk_league": "🏆 لیگ",
        "rk_report": "🗞️ گزارش", "rk_pnlcard": "🖼️ کارت سود",
        "rk_alerts": "🔔 هشدارها", "rk_language": "🌐 زبان",
        "rk_hint": "⌨️ دکمه‌های پایین صفحه همیشه اینجان — حتی وقتی هشدارها بیان، منو گم نمی‌شه.",
        "rk_unavailable": "📱 پنل هنوز تنظیم نشده — panel_url را در config.json بگذار.",
        "language_prompt": "🌐 زبان ربات را انتخاب کن:",
        "language_set": "✅ زبان روی فارسی تنظیم شد.",
        "start": ("سلام! 👋 من Memeify هستم — ربات هشدار و تمرین ترید میم‌کوین سولانا.\n\n"
                  "🔍 کوین‌های تازه‌ی pump.fun رو اسکن می‌کنم، از فیلترهای امنیتی رد می‌کنم "
                  "و اگه همه رو پاس کنه، هم بهت هشدار می‌دم هم یه خرید تمرینی (پیپرتریدینگ) ثبت می‌کنم.\n\n"
                  "🛡️ با /radar <mint> امتیاز امنیت هر کوینی رو بگیر؛ "
                  "با /league جدول لیگ پیپرتریدینگ رو ببین.\n\n"
                  "💸 ترید دستی با پول مجازی: /buy <mint> [مبلغ $] برای خرید، "
                  "/sell <mint> [مبلغ | all] برای فروش، /topup برای شارژ مجازی.\n\n"
                  "🌐 تغییر زبان: /language\n"
                  "📱 پنل و مینی‌اپ: {panel_url}\n\n"
                  "💸 هیچ پول واقعی‌ای در کار نیست — موجودی مجازی ۱۱۰ دلاره و هیچ کیف‌پول یا کلید خصوصی‌ای ندارم.\n\n"
                  "⚠️ اینا فقط تمرینه؛ هیچ سودی تضمین نمی‌شه."),
        "portfolio_title": "📊 سبد مجازی (پیپرتریدینگ — پول واقعی نیست)",
        "cash": "💰 موجودی نقد: ${value:,.2f}",
        "open_value": "📈 ارزش پوزیشن‌های باز: ${value:,.2f}",
        "equity": "🏦 ارزش کل: ${value:,.2f} (شروع: ${start:,.2f})",
        "total_return": "📉 بازده کل: {value:+.2f}%",
        "trades_line": "🎯 تریدها: {trades} (برد {wins} / باخت {losses}) — وین‌ریت {rate}%",
        "best_worst": "🏆 بهترین: ${best:+,.2f} | 📉 بدترین: ${worst:+,.2f}",
        "open_positions": "📌 پوزیشن‌های باز:", "manual_tag": " 🖐 دستی",
        "no_open": "📌 پوزیشن بازی نداری.",
        "practice_warning": "⚠️ تمرینیه؛ سود تضمین‌شده نیست.",
        "practice_only": "⚠️ فقط تمرینه — پول واقعی در کار نیست.",
        "no_trades": "📜 هنوز هیچ ترید تمرینی بسته نشده.",
        "recent_trades": "📜 آخرین تریدهای تمرینی:",
        "trade_line": "• {symbol} — {reason} — سود/زیان ${pnl:+,.2f} ({pct:+.1f}%) — {closed}",
        "reason_stop_loss": "حد ضرر", "reason_take_profit": "حد سود",
        "reason_max_hold": "پایان زمان", "reason_manual": "فروش دستی",
        "reason_manual_partial": "فروش جزئی دستی",
        "manual_help": ("💸 ترید دستی (پول مجازی — تمرین)\n\n"
                        "هر کاربر سبد مجازی خودش رو داره (شروع ۱۱۰ دلار).\n"
                        "با /buy خودت می‌خری، با /sell می‌فروشی؛ پوزیشن‌های دستی هم مثل "
                        "پوزیشن‌های خودکار با حد ضرر ۸٪، حد سود ۵۰٪ و حداکثر ۶۰ دقیقه "
                        "خودکار بسته می‌شن.\n\n"
                        "• /buy <mint> [مبلغ $] — خرید تمرینی (پیش‌فرض ۱۰ دلار، حداقل ۱، حداکثر ۱٬۰۰۰)\n"
                        "• /sell <mint یا نماد> [مبلغ $ | all] — فروش کامل یا جزئی\n"
                        "• /topup [مبلغ $] — شارژ پول مجازی (پیش‌فرض ۱۰۰ دلار)\n"
                        "• /mytrades — تریدهای خودت\n\n"
                        "💰 شارژ مجازی: حداکثر ۱۰۰ دلار در هر بار، ۱۰۰ دلار در روز، "
                        "و سقف موجودی ۱٬۰۰۰ دلار.\n"
                        "⚠️ هیچ پول واقعی‌ای در کار نیست — همه‌چیز تمرینه."),
        "rate_limit": "⏳ خیلی سریع ترید می‌کنی — یه دقیقه صبر کن و دوباره بزن.",
        "buy_usage": "🛒 برای خرید دستی، آدرس mint رو بده:\n/buy <mint> [مبلغ $]\nمثال: /buy 3mMr65oM... 10",
        "buy_amount_number": "❌ مبلغ باید عدد باشد. مثال: /buy <mint> 10",
        "buy_success": "✅ خرید تمرینی ثبت شد!",
        "sl_tp": "🛑 حد ضرر: {sl} | 🎯 حد سود: {tp}",
        "cash_balance": "💰 موجودی نقد: ${value:,.2f}",
        "sell_usage": "📤 برای فروش، mint یا نماد کوین رو بده:\n/sell <mint یا نماد> [مبلغ $ | all]\nمثال: /sell QWOJAK all یا /sell QWOJAK 5",
        "sell_amount_number": "❌ مبلغ باید عدد یا all باشد. مثال: /sell <mint> all",
        "not_owned": "❌ این کوین رو نداری (پوزیشن بازی برایش نیست).",
        "sell_success": "✅ {reason} ثبت شد!",
        "sell_pnl": "🪙 {symbol} — سود/زیان ${pnl:+,.2f} ({pct:+.1f}٪)",
        "entry_exit": "💵 ورود {entry} ← خروج {exit}",
        "topup_amount_number": "❌ مبلغ باید عدد باشد. مثال: /topup 100",
        "topup_status": "💰 موجودی: ${balance:,.2f} · امروز شارژ کردی: ${used:,.0f} · مانده‌ی امروز: ${remaining:,.0f}",
        "topup_success": "✅ {credited:,.0f}$ پول مجازی شارژ شد!",
        "topup_today": "📅 امروز شارژ کردی: ${used:,.0f} · مانده‌ی امروز: ${remaining:,.0f}",
        "on": "روشن", "off": "خاموش",
        "filters_title": "🧪 فیلترهای فعال (کوین باید همه‌ی فیلترهای روشن رو پاس کنه):",
        "filter_mint": "• لغو mint authority: {state}",
        "filter_freeze": "• لغو freeze authority: {state}",
        "filter_lp": "• امنیت LP: {state}",
        "filter_holder": "• سقف سهم بزرگ‌ترین هولدر: {value}٪",
        "filter_insiders": "• حداکثر اینسایدر شناسایی‌شده: {value}",
        "filter_volume": "• حداقل حجم ۵ دقیقه: ${volume:,.0f} و حداقل {buys} خرید",
        "filter_liquidity": "• حداقل نقدینگی: ${liquidity:,.0f} | سقف مارکت‌کپ: ${cap:,.0f}",
        "filter_smart": "• حداقل کیف اسمارت‌مانی خریده‌باشه: {value} (۰ = خاموش)",
        "paper_rules": "💰 قوانین پیپرتریدینگ:",
        "paper_start_size": "• موجودی شروع: ${start:,.0f} | هر ترید: ${size:,.0f}",
        "paper_risk": "• حد ضرر: {sl}% | حد سود: +{tp}% | حداکثر نگهداری: {minutes} دقیقه",
        "paper_max_open": "• حداکثر پوزیشن باز هم‌زمان: {value}",
        "filters_change": "تغییر تنظیمات: فایل config.json رو ویرایش کن و ربات رو ری‌استارت کن.",
        "watch_empty": ("🐋 واچ‌لیست اسمارت‌مانی خالیه.\n\n"
                        "برای فعال‌کردنش، آدرس کیف‌پول‌ها رو توی config.json "
                        "بخش smart_money_watchlist بذار و min_smart_wallets رو "
                        "روی ۳ بذار. تا وقتی خالیه، این فیلتر خاموشه و بقیه‌ی "
                        "بات کامل کار می‌کنه."),
        "watch_title": "🐋 واچ‌لیست اسمارت‌مانی:",
        "watch_min": "حداقل خرید لازم: {value} کیف.",
        "alert_title": "🚨 هشدار: کوین جدید از همه‌ی فیلترها رد شد!",
        "price": "💵 قیمت: {value}", "liquidity": "💧 نقدینگی: ${value:,.0f}",
        "volume5": "📊 حجم ۵ دقیقه: ${volume:,.0f} ({buys} خرید)",
        "market_cap": "🏦 مارکت‌کپ: ${value:,.0f}",
        "radar_line": "🛡️ رادار راگ: {score}/100 — {band}",
        "paper_buy": "💰 خرید تمرینی: {size:.0f}$ @ {price}",
        "alerts_enabled": "🔔 هشدارها روشن شد.", "alerts_disabled": "🔕 هشدارها خاموش شد.",
        "alerts_status": "هشدارها الان {state} هستن.\nبرای تغییر: /alerts on یا /alerts off",
        "radar_usage": "🛡️ برای امتیاز امنیت یه کوین، آدرس mint رو بده:\n/radar <mint>",
        "data_error": "❌ خطا در گرفتن داده: {error}",
        "league_reset": "🏆 لیگ ریست شد — استراتژی‌ها از اول شروع می‌کنن. سبد خودت دست نخورده.",
        "unknown_command": "دستور رو نمی‌شناسم. /start رو بزن.",
        "closed_notice": "📤 فروش تمرینی {symbol} ({reason}) — سود/زیان ${pnl:+,.2f} ({pct:+.1f}%)",
        "league_title": "🏆 لیگ پیپرتریدینگ (پول مجازی — تمرین)",
        "league_subtitle": "همه با همون سیگنال‌ها ترید می‌کنن؛ فقط سبک ریسک فرق داره:",
        "league_line": "{medal} {name} — ارزش: ${equity:,.2f} ({ret:+.2f}٪) | ترید: {trades} وین‌ریت: {rate}% | باز: {open}",
        "league_reset_hint": "ریست هفتگی: /league reset",
        "strategy_admin": "👤 ادمین (تو)", "strategy_conservative": "🛡️ محافظه‌کار",
        "strategy_balanced": "⚖️ متعادل", "strategy_aggressive": "🔥 پرریسک",
        "band_safe": "نسبتاً امن", "band_caution": "احتیاط", "band_danger": "خطرناک",
        "score_title": "{emoji} رادار راگ — {name} (${symbol})",
        "score_line": "امتیاز امنیت: {score}/{max_score} — {band}",
        "warnings": "هشدارها:",
        "score_warning": "⚠️ این امتیاز فقط یک هیوریستیکه — امن بودن یعنی «مشکلی پیدا نشد»، نه «سود می‌کنه».",
        "smart_title": "🐋 هشدار اسمارت‌مانی!",
        "smart_new": "خرید تازه", "smart_topup": "خرید اضافه (افزایش پوزیشن)",
        "smart_wallet": "کیف {wallet}… {kind}:",
        "token_amount": "💰 مقدار توکن: {value}", "unknown_value": "؟",
        "smart_radar": "{emoji} رادار راگ: {score}/100 — {band}",
        "smart_warning": "⚠️ فقط هشداره — خرید خودکار انجام نمی‌شه. اول خودت چک کن.",
    },
    "en": {
        "btn_panel": "📱 Panel & Mini App", "btn_portfolio": "📊 Paper portfolio",
        "btn_trades": "📜 Trades", "btn_filters": "🧪 Filters",
        "btn_watch": "🐋 Watchlist", "btn_league": "🏆 Paper-trading league",
        "btn_manual": "💸 Manual trading", "btn_language": "🌐 Language / زبان",
        "btn_alerts_on": "🔔 Alerts: on", "btn_alerts_off": "🔕 Alerts: off",
        "rk_panel": "📱 Panel & Mini App", "rk_chart": "📈 Chart",
        "rk_portfolio": "💸 My portfolio", "rk_league": "🏆 League",
        "rk_report": "🗞️ Report", "rk_pnlcard": "🖼️ PnL card",
        "rk_alerts": "🔔 Alerts", "rk_language": "🌐 Language",
        "rk_hint": "⌨️ The buttons at the bottom are always here — the menu won't get buried under alerts.",
        "rk_unavailable": "📱 The panel is not configured yet — set panel_url in config.json.",
        "language_prompt": "🌐 Choose the bot language:",
        "language_set": "✅ Language set to English.",
        "start": ("Hello! 👋 I'm Memeify — a Solana meme-coin alert and paper-trading practice bot.\n\n"
                  "🔍 I scan new pump.fun coins and run them through safety filters. If a coin passes them all, "
                  "I alert you and record a practice (paper) buy.\n\n"
                  "🛡️ Use /radar <mint> for any coin's safety score and /league for the paper-trading league.\n\n"
                  "💸 Manual trading with virtual money: /buy <mint> [amount $] to buy, "
                  "/sell <mint> [amount | all] to sell, and /topup for virtual funds.\n\n"
                  "🌐 Change language: /language\n"
                  "📱 Panel & Mini App: {panel_url}\n\n"
                  "💸 No real money is involved — the virtual balance starts at $110, and I have no wallet or private key.\n\n"
                  "⚠️ This is only practice; no profit is guaranteed."),
        "portfolio_title": "📊 Paper portfolio (virtual money only)",
        "cash": "💰 Cash balance: ${value:,.2f}",
        "open_value": "📈 Open-position value: ${value:,.2f}",
        "equity": "🏦 Total value: ${value:,.2f} (start: ${start:,.2f})",
        "total_return": "📉 Total return: {value:+.2f}%",
        "trades_line": "🎯 Trades: {trades} (wins {wins} / losses {losses}) — win rate {rate}%",
        "best_worst": "🏆 Best: ${best:+,.2f} | 📉 Worst: ${worst:+,.2f}",
        "open_positions": "📌 Open positions:", "manual_tag": " 🖐 manual",
        "no_open": "📌 You have no open positions.",
        "practice_warning": "⚠️ This is practice; profit is not guaranteed.",
        "practice_only": "⚠️ Practice only — no real money is involved.",
        "no_trades": "📜 No practice trades have closed yet.",
        "recent_trades": "📜 Recent practice trades:",
        "trade_line": "• {symbol} — {reason} — P&L ${pnl:+,.2f} ({pct:+.1f}%) — {closed}",
        "reason_stop_loss": "stop loss", "reason_take_profit": "take profit",
        "reason_max_hold": "max hold reached", "reason_manual": "manual sell",
        "reason_manual_partial": "manual partial sell",
        "manual_help": ("💸 Manual trading (virtual money — practice)\n\n"
                        "Every user has their own virtual portfolio (starting at $110).\n"
                        "Buy with /buy and sell with /sell. Manual positions also auto-close with an 8% stop loss, "
                        "50% take profit, and a 60-minute maximum hold, just like automatic positions.\n\n"
                        "• /buy <mint> [amount $] — practice buy (default $10, minimum $1, maximum $1,000)\n"
                        "• /sell <mint or symbol> [amount $ | all] — full or partial sell\n"
                        "• /topup [amount $] — add virtual money (default $100)\n"
                        "• /mytrades — your trades\n\n"
                        "💰 Virtual top-ups: at most $100 per use, $100 per day, and a $1,000 balance cap.\n"
                        "⚠️ No real money is involved — everything is practice."),
        "rate_limit": "⏳ You're trading too fast — wait a minute and try again.",
        "buy_usage": "🛒 To buy manually, provide the mint address:\n/buy <mint> [amount $]\nExample: /buy 3mMr65oM... 10",
        "buy_amount_number": "❌ The amount must be a number. Example: /buy <mint> 10",
        "buy_success": "✅ Practice buy recorded!",
        "sl_tp": "🛑 Stop loss: {sl} | 🎯 Take profit: {tp}",
        "cash_balance": "💰 Cash balance: ${value:,.2f}",
        "sell_usage": "📤 To sell, provide the coin mint or symbol:\n/sell <mint or symbol> [amount $ | all]\nExample: /sell QWOJAK all or /sell QWOJAK 5",
        "sell_amount_number": "❌ The amount must be a number or all. Example: /sell <mint> all",
        "not_owned": "❌ You don't own this coin (there is no open position for it).",
        "sell_success": "✅ {reason} recorded!",
        "sell_pnl": "🪙 {symbol} — P&L ${pnl:+,.2f} ({pct:+.1f}%)",
        "entry_exit": "💵 Entry {entry} ← Exit {exit}",
        "topup_amount_number": "❌ The amount must be a number. Example: /topup 100",
        "topup_status": "💰 Balance: ${balance:,.2f} · Topped up today: ${used:,.0f} · Remaining today: ${remaining:,.0f}",
        "topup_success": "✅ ${credited:,.0f} in virtual money added!",
        "topup_today": "📅 Topped up today: ${used:,.0f} · Remaining today: ${remaining:,.0f}",
        "on": "on", "off": "off",
        "filters_title": "🧪 Active filters (a coin must pass every enabled filter):",
        "filter_mint": "• Mint authority revoked: {state}",
        "filter_freeze": "• Freeze authority revoked: {state}",
        "filter_lp": "• LP safety: {state}",
        "filter_holder": "• Maximum largest-holder share: {value}%",
        "filter_insiders": "• Maximum detected insiders: {value}",
        "filter_volume": "• Minimum 5-minute volume: ${volume:,.0f} and at least {buys} buys",
        "filter_liquidity": "• Minimum liquidity: ${liquidity:,.0f} | Market-cap ceiling: ${cap:,.0f}",
        "filter_smart": "• Minimum smart-money wallets that bought: {value} (0 = off)",
        "paper_rules": "💰 Paper-trading rules:",
        "paper_start_size": "• Starting balance: ${start:,.0f} | Each trade: ${size:,.0f}",
        "paper_risk": "• Stop loss: {sl}% | Take profit: +{tp}% | Maximum hold: {minutes} minutes",
        "paper_max_open": "• Maximum simultaneous open positions: {value}",
        "filters_change": "To change settings, edit config.json and restart the bot.",
        "watch_empty": ("🐋 The smart-money watchlist is empty.\n\n"
                        "To enable it, put wallet addresses in the smart_money_watchlist section of config.json "
                        "and set min_smart_wallets to 3. While it is empty, this filter is off and the rest of the bot works normally."),
        "watch_title": "🐋 Smart-money watchlist:",
        "watch_min": "Minimum buys required: {value} wallets.",
        "alert_title": "🚨 Alert: a new coin passed every filter!",
        "price": "💵 Price: {value}", "liquidity": "💧 Liquidity: ${value:,.0f}",
        "volume5": "📊 5-minute volume: ${volume:,.0f} ({buys} buys)",
        "market_cap": "🏦 Market cap: ${value:,.0f}",
        "radar_line": "🛡️ Rug radar: {score}/100 — {band}",
        "paper_buy": "💰 Practice buy: ${size:.0f} @ {price}",
        "alerts_enabled": "🔔 Alerts turned on.", "alerts_disabled": "🔕 Alerts turned off.",
        "alerts_status": "Alerts are currently {state}.\nTo change: /alerts on or /alerts off",
        "radar_usage": "🛡️ To get a coin's safety score, provide its mint address:\n/radar <mint>",
        "data_error": "❌ Error fetching data: {error}",
        "league_reset": "🏆 League reset — the strategies start again. Your own portfolio is untouched.",
        "unknown_command": "I don't recognize that command. Send /start.",
        "closed_notice": "📤 Practice sell {symbol} ({reason}) — P&L ${pnl:+,.2f} ({pct:+.1f}%)",
        "league_title": "🏆 Paper-trading league (virtual money — practice)",
        "league_subtitle": "Everyone trades the same signals; only the risk style differs:",
        "league_line": "{medal} {name} — value: ${equity:,.2f} ({ret:+.2f}%) | trades: {trades} win rate: {rate}% | open: {open}",
        "league_reset_hint": "Weekly reset: /league reset",
        "strategy_admin": "👤 Admin (you)", "strategy_conservative": "🛡️ Conservative",
        "strategy_balanced": "⚖️ Balanced", "strategy_aggressive": "🔥 Aggressive",
        "band_safe": "relatively safe", "band_caution": "caution", "band_danger": "dangerous",
        "score_title": "{emoji} Rug radar — {name} (${symbol})",
        "score_line": "Safety score: {score}/{max_score} — {band}",
        "warnings": "Warnings:",
        "score_warning": "⚠️ This score is only a heuristic — safe means “no problem was found”, not “it will make money”.",
        "smart_title": "🐋 Smart-money alert!",
        "smart_new": "made a new buy", "smart_topup": "added to its position",
        "smart_wallet": "Wallet {wallet}… {kind}:",
        "token_amount": "💰 Token amount: {value}", "unknown_value": "?",
        "smart_radar": "{emoji} Rug radar: {score}/100 — {band}",
        "smart_warning": "⚠️ This is only an alert — no automatic buy was made. Check it yourself first.",
    },
    "ru": {
        "btn_panel": "📱 Панель и Mini App", "btn_portfolio": "📊 Бумажный портфель",
        "btn_trades": "📜 Сделки", "btn_filters": "🧪 Фильтры",
        "btn_watch": "🐋 Список наблюдения", "btn_league": "🏆 Лига бумажной торговли",
        "btn_manual": "💸 Ручная торговля", "btn_language": "🌐 Язык / Language",
        "btn_alerts_on": "🔔 Оповещения: вкл.", "btn_alerts_off": "🔕 Оповещения: выкл.",
        "rk_panel": "📱 Панель и Mini App", "rk_chart": "📈 График",
        "rk_portfolio": "💸 Мой портфель", "rk_league": "🏆 Лига",
        "rk_report": "🗞️ Отчёт", "rk_pnlcard": "🖼️ Карточка PnL",
        "rk_alerts": "🔔 Оповещения", "rk_language": "🌐 Язык",
        "rk_hint": "⌨️ Кнопки внизу всегда на месте — меню не потеряется под оповещениями.",
        "rk_unavailable": "📱 Панель ещё не настроена — укажите panel_url в config.json.",
        "language_prompt": "🌐 Выберите язык бота:",
        "language_set": "✅ Язык изменён на русский.",
        "start": ("Привет! 👋 Я Memeify — бот оповещений и тренировочной торговли мем-коинами Solana.\n\n"
                  "🔍 Я сканирую новые монеты pump.fun и проверяю их фильтрами безопасности. Если монета проходит все фильтры, "
                  "я отправляю оповещение и записываю тренировочную (бумажную) покупку.\n\n"
                  "🛡️ Команда /radar <mint> показывает оценку безопасности монеты, а /league — таблицу лиги бумажной торговли.\n\n"
                  "💸 Ручная торговля на виртуальные деньги: /buy <mint> [сумма $] — купить, "
                  "/sell <mint> [сумма | all] — продать, /topup — пополнить виртуальный баланс.\n\n"
                  "🌐 Сменить язык: /language\n"
                  "📱 Панель и Mini App: {panel_url}\n\n"
                  "💸 Реальных денег здесь нет — виртуальный баланс начинается со $110, а кошелька и приватного ключа у меня нет.\n\n"
                  "⚠️ Это только тренировка; прибыль не гарантируется."),
        "portfolio_title": "📊 Бумажный портфель (только виртуальные деньги)",
        "cash": "💰 Денежный баланс: ${value:,.2f}",
        "open_value": "📈 Стоимость открытых позиций: ${value:,.2f}",
        "equity": "🏦 Общая стоимость: ${value:,.2f} (старт: ${start:,.2f})",
        "total_return": "📉 Общая доходность: {value:+.2f}%",
        "trades_line": "🎯 Сделки: {trades} (побед {wins} / поражений {losses}) — винрейт {rate}%",
        "best_worst": "🏆 Лучшая: ${best:+,.2f} | 📉 Худшая: ${worst:+,.2f}",
        "open_positions": "📌 Открытые позиции:", "manual_tag": " 🖐 вручную",
        "no_open": "📌 Открытых позиций нет.",
        "practice_warning": "⚠️ Это тренировка; прибыль не гарантируется.",
        "practice_only": "⚠️ Только тренировка — реальных денег нет.",
        "no_trades": "📜 Закрытых тренировочных сделок пока нет.",
        "recent_trades": "📜 Последние тренировочные сделки:",
        "trade_line": "• {symbol} — {reason} — прибыль/убыток ${pnl:+,.2f} ({pct:+.1f}%) — {closed}",
        "reason_stop_loss": "стоп-лосс", "reason_take_profit": "тейк-профит",
        "reason_max_hold": "истекло время удержания", "reason_manual": "ручная продажа",
        "reason_manual_partial": "частичная ручная продажа",
        "manual_help": ("💸 Ручная торговля (виртуальные деньги — тренировка)\n\n"
                        "У каждого пользователя свой виртуальный портфель (старт — $110).\n"
                        "Покупайте через /buy и продавайте через /sell. Ручные позиции также автоматически закрываются "
                        "при стоп-лоссе 8%, тейк-профите 50% и максимальном удержании 60 минут, как и автоматические.\n\n"
                        "• /buy <mint> [сумма $] — тренировочная покупка (по умолчанию $10, минимум $1, максимум $1,000)\n"
                        "• /sell <mint или символ> [сумма $ | all] — полная или частичная продажа\n"
                        "• /topup [сумма $] — пополнить виртуальные деньги (по умолчанию $100)\n"
                        "• /mytrades — ваши сделки\n\n"
                        "💰 Виртуальные пополнения: не более $100 за раз, $100 в день и лимит баланса $1,000.\n"
                        "⚠️ Реальных денег нет — всё это тренировка."),
        "rate_limit": "⏳ Вы торгуете слишком быстро — подождите минуту и попробуйте снова.",
        "buy_usage": "🛒 Для ручной покупки укажите адрес mint:\n/buy <mint> [сумма $]\nПример: /buy 3mMr65oM... 10",
        "buy_amount_number": "❌ Сумма должна быть числом. Пример: /buy <mint> 10",
        "buy_success": "✅ Тренировочная покупка записана!",
        "sl_tp": "🛑 Стоп-лосс: {sl} | 🎯 Тейк-профит: {tp}",
        "cash_balance": "💰 Денежный баланс: ${value:,.2f}",
        "sell_usage": "📤 Для продажи укажите mint или символ монеты:\n/sell <mint или символ> [сумма $ | all]\nПример: /sell QWOJAK all или /sell QWOJAK 5",
        "sell_amount_number": "❌ Сумма должна быть числом или all. Пример: /sell <mint> all",
        "not_owned": "❌ У вас нет этой монеты (открытой позиции по ней нет).",
        "sell_success": "✅ {reason} записана!",
        "sell_pnl": "🪙 {symbol} — прибыль/убыток ${pnl:+,.2f} ({pct:+.1f}%)",
        "entry_exit": "💵 Вход {entry} ← Выход {exit}",
        "topup_amount_number": "❌ Сумма должна быть числом. Пример: /topup 100",
        "topup_status": "💰 Баланс: ${balance:,.2f} · Пополнено сегодня: ${used:,.0f} · Осталось сегодня: ${remaining:,.0f}",
        "topup_success": "✅ Добавлено ${credited:,.0f} виртуальных денег!",
        "topup_today": "📅 Пополнено сегодня: ${used:,.0f} · Осталось сегодня: ${remaining:,.0f}",
        "on": "включены", "off": "выключены",
        "filters_title": "🧪 Активные фильтры (монета должна пройти каждый включённый фильтр):",
        "filter_mint": "• Mint authority отозвана: {state}",
        "filter_freeze": "• Freeze authority отозвана: {state}",
        "filter_lp": "• Безопасность LP: {state}",
        "filter_holder": "• Максимальная доля крупнейшего держателя: {value}%",
        "filter_insiders": "• Максимум обнаруженных инсайдеров: {value}",
        "filter_volume": "• Минимальный объём за 5 минут: ${volume:,.0f} и не менее {buys} покупок",
        "filter_liquidity": "• Минимальная ликвидность: ${liquidity:,.0f} | Потолок рыночной капитализации: ${cap:,.0f}",
        "filter_smart": "• Минимум кошельков smart money, купивших монету: {value} (0 = выкл.)",
        "paper_rules": "💰 Правила бумажной торговли:",
        "paper_start_size": "• Стартовый баланс: ${start:,.0f} | Каждая сделка: ${size:,.0f}",
        "paper_risk": "• Стоп-лосс: {sl}% | Тейк-профит: +{tp}% | Максимальное удержание: {minutes} минут",
        "paper_max_open": "• Максимум открытых позиций одновременно: {value}",
        "filters_change": "Чтобы изменить настройки, отредактируйте config.json и перезапустите бота.",
        "watch_empty": ("🐋 Список наблюдения smart money пуст.\n\n"
                        "Чтобы включить его, укажите адреса кошельков в разделе smart_money_watchlist файла config.json "
                        "и установите min_smart_wallets равным 3. Пока список пуст, этот фильтр выключен, а остальная часть бота работает нормально."),
        "watch_title": "🐋 Список наблюдения smart money:",
        "watch_min": "Минимум необходимых покупок: {value} кошельков.",
        "alert_title": "🚨 Оповещение: новая монета прошла все фильтры!",
        "price": "💵 Цена: {value}", "liquidity": "💧 Ликвидность: ${value:,.0f}",
        "volume5": "📊 Объём за 5 минут: ${volume:,.0f} ({buys} покупок)",
        "market_cap": "🏦 Рыночная капитализация: ${value:,.0f}",
        "radar_line": "🛡️ Радар rug: {score}/100 — {band}",
        "paper_buy": "💰 Тренировочная покупка: ${size:.0f} @ {price}",
        "alerts_enabled": "🔔 Оповещения включены.", "alerts_disabled": "🔕 Оповещения выключены.",
        "alerts_status": "Сейчас оповещения {state}.\nЧтобы изменить: /alerts on или /alerts off",
        "radar_usage": "🛡️ Чтобы получить оценку безопасности монеты, укажите адрес mint:\n/radar <mint>",
        "data_error": "❌ Ошибка получения данных: {error}",
        "league_reset": "🏆 Лига сброшена — стратегии начинают заново. Ваш портфель не затронут.",
        "unknown_command": "Я не знаю эту команду. Отправьте /start.",
        "closed_notice": "📤 Тренировочная продажа {symbol} ({reason}) — прибыль/убыток ${pnl:+,.2f} ({pct:+.1f}%)",
        "league_title": "🏆 Лига бумажной торговли (виртуальные деньги — тренировка)",
        "league_subtitle": "Все торгуют по одинаковым сигналам; отличается только стиль риска:",
        "league_line": "{medal} {name} — стоимость: ${equity:,.2f} ({ret:+.2f}%) | сделки: {trades} винрейт: {rate}% | открыто: {open}",
        "league_reset_hint": "Еженедельный сброс: /league reset",
        "strategy_admin": "👤 Админ (вы)", "strategy_conservative": "🛡️ Консервативная",
        "strategy_balanced": "⚖️ Сбалансированная", "strategy_aggressive": "🔥 Агрессивная",
        "band_safe": "относительно безопасно", "band_caution": "осторожно", "band_danger": "опасно",
        "score_title": "{emoji} Радар rug — {name} (${symbol})",
        "score_line": "Оценка безопасности: {score}/{max_score} — {band}",
        "warnings": "Предупреждения:",
        "score_warning": "⚠️ Эта оценка — только эвристика: «безопасно» означает «проблем не найдено», а не «монета принесёт прибыль».",
        "smart_title": "🐋 Оповещение smart money!",
        "smart_new": "совершил новую покупку", "smart_topup": "увеличил позицию",
        "smart_wallet": "Кошелёк {wallet}… {kind}:",
        "token_amount": "💰 Количество токенов: {value}", "unknown_value": "?",
        "smart_radar": "{emoji} Радар rug: {score}/100 — {band}",
        "smart_warning": "⚠️ Это только оповещение — автоматической покупки не было. Сначала проверьте сами.",
    },
    "zh": {
        "btn_panel": "📱 面板与小程序", "btn_portfolio": "📊 虚拟组合",
        "btn_trades": "📜 交易记录", "btn_filters": "🧪 筛选器",
        "btn_watch": "🐋 观察名单", "btn_league": "🏆 模拟交易联赛",
        "btn_manual": "💸 手动交易", "btn_language": "🌐 语言 / Language",
        "btn_alerts_on": "🔔 提醒：开", "btn_alerts_off": "🔕 提醒：关",
        "rk_panel": "📱 面板与小程序", "rk_chart": "📈 图表",
        "rk_portfolio": "💸 我的组合", "rk_league": "🏆 联赛",
        "rk_report": "🗞️ 报告", "rk_pnlcard": "🖼️ 盈亏卡片",
        "rk_alerts": "🔔 提醒", "rk_language": "🌐 语言",
        "rk_hint": "⌨️ 底部按钮始终在这里——菜单不会被提醒淹没。",
        "rk_unavailable": "📱 面板尚未配置——请在 config.json 中设置 panel_url。",
        "language_prompt": "🌐 请选择机器人语言：",
        "language_set": "✅ 语言已设置为中文。",
        "start": ("你好！👋 我是 Memeify——一个 Solana 迷因币提醒与模拟交易练习机器人。\n\n"
                  "🔍 我会扫描 pump.fun 的新币，并用安全筛选器检查它们。如果某个币通过全部筛选，"
                  "我会提醒你，并记录一笔练习（模拟）买入。\n\n"
                  "🛡️ 使用 /radar <mint> 查看任意币的安全评分，使用 /league 查看模拟交易联赛。\n\n"
                  "💸 使用虚拟资金手动交易：/buy <mint> [金额 $] 买入，"
                  "/sell <mint> [金额 | all] 卖出，/topup 补充虚拟资金。\n\n"
                  "🌐 更改语言：/language\n"
                  "📱 面板与小程序：{panel_url}\n\n"
                  "💸 这里不涉及真实资金——虚拟余额从 $110 开始，我也没有钱包或私钥。\n\n"
                  "⚠️ 这只是练习；不保证盈利。"),
        "portfolio_title": "📊 虚拟组合（仅虚拟资金）",
        "cash": "💰 现金余额：${value:,.2f}",
        "open_value": "📈 持仓价值：${value:,.2f}",
        "equity": "🏦 总价值：${value:,.2f}（起始：${start:,.2f}）",
        "total_return": "📉 总收益率：{value:+.2f}%",
        "trades_line": "🎯 交易：{trades}（胜 {wins} / 负 {losses}）— 胜率 {rate}%",
        "best_worst": "🏆 最佳：${best:+,.2f} | 📉 最差：${worst:+,.2f}",
        "open_positions": "📌 当前持仓：", "manual_tag": " 🖐 手动",
        "no_open": "📌 你没有持仓。",
        "practice_warning": "⚠️ 这是练习；不保证盈利。",
        "practice_only": "⚠️ 仅供练习——不涉及真实资金。",
        "no_trades": "📜 还没有已平仓的练习交易。",
        "recent_trades": "📜 最近的练习交易：",
        "trade_line": "• {symbol} — {reason} — 盈亏 ${pnl:+,.2f} ({pct:+.1f}%) — {closed}",
        "reason_stop_loss": "止损", "reason_take_profit": "止盈",
        "reason_max_hold": "达到最长持有时间", "reason_manual": "手动卖出",
        "reason_manual_partial": "手动部分卖出",
        "manual_help": ("💸 手动交易（虚拟资金——练习）\n\n"
                        "每位用户都有自己的虚拟组合（起始 $110）。\n"
                        "使用 /buy 买入、/sell 卖出。手动持仓与自动持仓一样，也会按 8% 止损、"
                        "50% 止盈和最长 60 分钟持有自动平仓。\n\n"
                        "• /buy <mint> [金额 $] — 练习买入（默认 $10，最低 $1，最高 $1,000）\n"
                        "• /sell <mint 或符号> [金额 $ | all] — 全部或部分卖出\n"
                        "• /topup [金额 $] — 补充虚拟资金（默认 $100）\n"
                        "• /mytrades — 你的交易记录\n\n"
                        "💰 虚拟补充：每次最多 $100、每天最多 $100，余额上限 $1,000。\n"
                        "⚠️ 不涉及真实资金——一切都是练习。"),
        "rate_limit": "⏳ 交易太频繁了——请等一分钟再试。",
        "buy_usage": "🛒 手动买入需要提供 mint 地址：\n/buy <mint> [金额 $]\n例如：/buy 3mMr65oM... 10",
        "buy_amount_number": "❌ 金额必须是数字。例如：/buy <mint> 10",
        "buy_success": "✅ 练习买入已记录！",
        "sl_tp": "🛑 止损：{sl} | 🎯 止盈：{tp}",
        "cash_balance": "💰 现金余额：${value:,.2f}",
        "sell_usage": "📤 卖出需要提供币的 mint 或符号：\n/sell <mint 或符号> [金额 $ | all]\n例如：/sell QWOJAK all 或 /sell QWOJAK 5",
        "sell_amount_number": "❌ 金额必须是数字或 all。例如：/sell <mint> all",
        "not_owned": "❌ 你没有这个币（没有对应持仓）。",
        "sell_success": "✅ {reason}已记录！",
        "sell_pnl": "🪙 {symbol} — 盈亏 ${pnl:+,.2f} ({pct:+.1f}%)",
        "entry_exit": "💵 买入 {entry} ← 卖出 {exit}",
        "topup_amount_number": "❌ 金额必须是数字。例如：/topup 100",
        "topup_status": "💰 余额：${balance:,.2f} · 今日已补充：${used:,.0f} · 今日剩余：${remaining:,.0f}",
        "topup_success": "✅ 已补充 ${credited:,.0f} 虚拟资金！",
        "topup_today": "📅 今日已补充：${used:,.0f} · 今日剩余：${remaining:,.0f}",
        "on": "开启", "off": "关闭",
        "filters_title": "🧪 已启用筛选器（币必须通过每个已启用筛选器）：",
        "filter_mint": "• 已撤销 mint authority：{state}",
        "filter_freeze": "• 已撤销 freeze authority：{state}",
        "filter_lp": "• LP 安全性：{state}",
        "filter_holder": "• 最大持有者份额上限：{value}%",
        "filter_insiders": "• 检测到的内部人上限：{value}",
        "filter_volume": "• 5 分钟最低成交量：${volume:,.0f}，且至少 {buys} 笔买入",
        "filter_liquidity": "• 最低流动性：${liquidity:,.0f} | 市值上限：${cap:,.0f}",
        "filter_smart": "• 已买入的聪明钱钱包最低数量：{value}（0 = 关闭）",
        "paper_rules": "💰 模拟交易规则：",
        "paper_start_size": "• 起始余额：${start:,.0f} | 每笔交易：${size:,.0f}",
        "paper_risk": "• 止损：{sl}% | 止盈：+{tp}% | 最长持有：{minutes} 分钟",
        "paper_max_open": "• 同时持仓上限：{value}",
        "filters_change": "如需更改设置，请编辑 config.json 并重启机器人。",
        "watch_empty": ("🐋 聪明钱观察名单为空。\n\n"
                        "如需启用，请将钱包地址放入 config.json 的 smart_money_watchlist 部分，"
                        "并将 min_smart_wallets 设为 3。名单为空时，此筛选器关闭，机器人其他功能正常工作。"),
        "watch_title": "🐋 聪明钱观察名单：",
        "watch_min": "所需最低买入数量：{value} 个钱包。",
        "alert_title": "🚨 提醒：一个新币通过了全部筛选器！",
        "price": "💵 价格：{value}", "liquidity": "💧 流动性：${value:,.0f}",
        "volume5": "📊 5 分钟成交量：${volume:,.0f}（{buys} 笔买入）",
        "market_cap": "🏦 市值：${value:,.0f}",
        "radar_line": "🛡️ Rug 雷达：{score}/100 — {band}",
        "paper_buy": "💰 练习买入：${size:.0f} @ {price}",
        "alerts_enabled": "🔔 提醒已开启。", "alerts_disabled": "🔕 提醒已关闭。",
        "alerts_status": "提醒目前{state}。\n更改方式：/alerts on 或 /alerts off",
        "radar_usage": "🛡️ 查看币的安全评分需要提供 mint 地址：\n/radar <mint>",
        "data_error": "❌ 获取数据出错：{error}",
        "league_reset": "🏆 联赛已重置——策略将重新开始。你的组合不受影响。",
        "unknown_command": "我不认识这个命令。请发送 /start。",
        "closed_notice": "📤 练习卖出 {symbol}（{reason}）— 盈亏 ${pnl:+,.2f} ({pct:+.1f}%)",
        "league_title": "🏆 模拟交易联赛（虚拟资金——练习）",
        "league_subtitle": "所有人都使用相同信号交易；只有风险风格不同：",
        "league_line": "{medal} {name} — 价值：${equity:,.2f} ({ret:+.2f}%) | 交易：{trades} 胜率：{rate}% | 持仓：{open}",
        "league_reset_hint": "每周重置：/league reset",
        "strategy_admin": "👤 管理员（你）", "strategy_conservative": "🛡️ 保守型",
        "strategy_balanced": "⚖️ 平衡型", "strategy_aggressive": "🔥 激进型",
        "band_safe": "相对安全", "band_caution": "谨慎", "band_danger": "危险",
        "score_title": "{emoji} Rug 雷达 — {name} (${symbol})",
        "score_line": "安全评分：{score}/{max_score} — {band}",
        "warnings": "警告：",
        "score_warning": "⚠️ 此评分只是启发式判断——安全表示“未发现问题”，并不表示“会盈利”。",
        "smart_title": "🐋 聪明钱提醒！",
        "smart_new": "新买入", "smart_topup": "加仓",
        "smart_wallet": "钱包 {wallet}… {kind}：",
        "token_amount": "💰 代币数量：{value}", "unknown_value": "？",
        "smart_radar": "{emoji} Rug 雷达：{score}/100 — {band}",
        "smart_warning": "⚠️ 这只是提醒——没有自动买入。请先自行检查。",
    },
}


def t(lang, key, **kwargs):
    """Translate ``key``; Persian is the fallback for missing entries."""
    lang = normalize_language(lang)
    template = TEXT.get(lang, {}).get(key) or TEXT[DEFAULT_LANGUAGE].get(key) or key
    return template.format(**kwargs) if kwargs else template


def reason_label(reason, lang=DEFAULT_LANGUAGE):
    return t(lang, "reason_" + str(reason)) if "reason_" + str(reason) in TEXT["fa"] else str(reason)


def band_label(band, lang=DEFAULT_LANGUAGE):
    return t(lang, "band_" + str(band)) if "band_" + str(band) in TEXT["fa"] else str(band)


def strategy_label(key, lang=DEFAULT_LANGUAGE, fallback=None):
    text_key = "strategy_" + str(key)
    return t(lang, text_key) if text_key in TEXT["fa"] else (fallback or str(key))


# Known Persian errors returned by the trading/data helpers.  Translating
# at the presentation boundary keeps trading logic and panel behaviour
# unchanged while ensuring every bot reply follows the user's language.
_ERROR_PATTERNS = [
    (r"^آدرس mint معتبر نیست \(باید base58 با ۳۲ تا ۴۴ کاراکتر باشد\)$", {
        "en": "The mint address is invalid (it must be base58, 32–44 characters).",
        "ru": "Недействительный адрес mint (нужен base58 длиной 32–44 символа).",
        "zh": "mint 地址无效（必须是 32–44 个字符的 base58）。"}),
    (r"^خطا در گرفتن قیمت زنده: (.*)$", {
        "en": "Error fetching the live price: {0}",
        "ru": "Ошибка получения живой цены: {0}",
        "zh": "获取实时价格出错：{0}"}),
    (r"^برای این mint قیمت زنده‌ای پیدا نشد \(شاید هنوز جفت معاملاتی ندارد\)$", {
        "en": "No live price was found for this mint (it may not have a trading pair yet).",
        "ru": "Живая цена для этого mint не найдена (возможно, торговой пары ещё нет).",
        "zh": "未找到此 mint 的实时价格（可能尚无交易对）。"}),
    (r"^قیمت زنده نامعتبر است$", {
        "en": "The live price is invalid.", "ru": "Живая цена недействительна.",
        "zh": "实时价格无效。"}),
    (r"^مبلغ باید عدد باشد$", {
        "en": "The amount must be a number.", "ru": "Сумма должна быть числом.",
        "zh": "金额必须是数字。"}),
    (r"^مبلغ باید بزرگ‌تر از صفر باشد$", {
        "en": "The amount must be greater than zero.",
        "ru": "Сумма должна быть больше нуля.", "zh": "金额必须大于零。"}),
    (r"^آدرس mint معتبر نیست$", {
        "en": "The mint address is invalid.", "ru": "Недействительный адрес mint.",
        "zh": "mint 地址无效。"}),
    (r"^قیمت زنده ندارد$", {
        "en": "There is no live price.", "ru": "Живой цены нет.", "zh": "没有实时价格。"}),
    (r"^حداقل مبلغ هر ترید دستی \$(.+?) است$", {
        "en": "The minimum manual trade is ${0}.",
        "ru": "Минимальная ручная сделка — ${0}.", "zh": "手动交易最低金额为 ${0}。"}),
    (r"^حداکثر مبلغ هر ترید دستی \$(.+?) است$", {
        "en": "The maximum manual trade is ${0}.",
        "ru": "Максимальная ручная сделка — ${0}.", "zh": "手动交易最高金额为 ${0}。"}),
    (r"^این کوین رو همین الان داری \(اول بفروشش\)$", {
        "en": "You already own this coin (sell it first).",
        "ru": "У вас уже есть эта монета (сначала продайте её).",
        "zh": "你已经持有这个币（请先卖出）。"}),
    (r"^حداکثر (.+?) پوزیشن باز هم‌زمان$", {
        "en": "Maximum of {0} simultaneous open positions.",
        "ru": "Максимум открытых позиций одновременно: {0}.",
        "zh": "同时持仓上限为 {0}。"}),
    (r"^موجودی مجازی کافی نیست \(\$([0-9,.]+) داری\)$", {
        "en": "Not enough virtual balance (you have ${0}).",
        "ru": "Недостаточно виртуального баланса (у вас ${0}).",
        "zh": "虚拟余额不足（你有 ${0}）。"}),
    (r"^اول mint یا نماد کوین رو بده$", {
        "en": "First provide the coin mint or symbol.",
        "ru": "Сначала укажите mint или символ монеты.",
        "zh": "请先提供币的 mint 或符号。"}),
    (r"^این کوین رو نداری \(پوزیشن بازی برایش نیست\)$", {
        "en": "You don't own this coin (there is no open position for it).",
        "ru": "У вас нет этой монеты (открытой позиции по ней нет).",
        "zh": "你没有这个币（没有对应持仓）。"}),
    (r"^حداقل مبلغ فروش \$(.+?) است$", {
        "en": "The minimum sell amount is ${0}.",
        "ru": "Минимальная сумма продажи — ${0}.", "zh": "最低卖出金额为 ${0}。"}),
    (r"^حداکثر شارژ در هر بار \$(.+?) است$", {
        "en": "The maximum top-up per use is ${0}.",
        "ru": "Максимальное пополнение за раз — ${0}.",
        "zh": "每次补充上限为 ${0}。"}),
    (r"^سقف شارژ روزانه‌ات امروز پر شده \(۱۰۰ دلار\) — فردا دوباره می‌تونی شارژ کنی$", {
        "en": "Your daily top-up limit for today is full ($100) — you can top up again tomorrow.",
        "ru": "Дневной лимит пополнения на сегодня исчерпан ($100) — завтра можно снова.",
        "zh": "今天的补充上限已满（$100）——明天可以再次补充。"}),
    (r"^موجودیت به سقف ۱٬۰۰۰ دلار رسیده — دیگه نمی‌تونی شارژ کنی$", {
        "en": "Your balance has reached the $1,000 cap — you cannot top up further.",
        "ru": "Баланс достиг лимита $1,000 — пополнить больше нельзя.",
        "zh": "余额已达到 $1,000 上限——不能再补充。"}),
    (r"^DexScreener pairs fetch failed: (.*)$", {
        "en": "DexScreener pairs fetch failed: {0}",
        "ru": "Не удалось получить пары DexScreener: {0}",
        "zh": "获取 DexScreener 交易对失败：{0}"}),
    (r"^no Solana pair on DexScreener yet$", {
        "en": "No Solana pair on DexScreener yet.",
        "ru": "Пары Solana на DexScreener пока нет.",
        "zh": "DexScreener 上尚无 Solana 交易对。"}),
]


def translate_error(message, lang=DEFAULT_LANGUAGE):
    """Localize a known helper error; unknown details pass through."""
    lang = normalize_language(lang)
    text = "" if message is None else str(message)
    if lang == "fa":
        return text
    for pattern, translations in _ERROR_PATTERNS:
        match = re.match(pattern, text)
        if match:
            return translations[lang].format(*match.groups())
    return text


_REASON_PATTERNS = [
    (r"^بدون داده‌ی RugCheck — نمی‌توان mint authority را چک کرد$", {
        "en": "No RugCheck data — mint authority cannot be checked",
        "ru": "Нет данных RugCheck — mint authority проверить нельзя",
        "zh": "没有 RugCheck 数据——无法检查 mint authority"}),
    (r"^⚠️ mint authority هنوز فعال است — سازنده می‌تواند کوین جدید بسازد$", {
        "en": "⚠️ Mint authority is still active — the creator can mint new coins",
        "ru": "⚠️ Mint authority всё ещё активна — создатель может выпускать новые монеты",
        "zh": "⚠️ mint authority 仍有效——创建者可以增发新币"}),
    (r"^⚠️ freeze authority هنوز فعال است — حساب‌ها می‌توانند فریز شوند$", {
        "en": "⚠️ Freeze authority is still active — accounts can be frozen",
        "ru": "⚠️ Freeze authority всё ещё активна — счета могут быть заморожены",
        "zh": "⚠️ freeze authority 仍有效——账户可能被冻结"}),
    (r"^⚠️ نقدینگی قفل نشده — سازنده می‌تواند LP را بردارد$", {
        "en": "⚠️ Liquidity is not locked — the creator can remove the LP",
        "ru": "⚠️ Ликвидность не заблокирована — создатель может вывести LP",
        "zh": "⚠️ 流动性未锁定——创建者可以撤走 LP"}),
    (r"^⚠️ هیچ قفل نقدینگی و مارکتی پیدا نشد$", {
        "en": "⚠️ No liquidity lock or market was found",
        "ru": "⚠️ Блокировка ликвидности и рынок не найдены",
        "zh": "⚠️ 未找到流动性锁定或市场"}),
    (r"^بدون داده‌ی هولدرها — تمرکز مالکیت نامشخص است$", {
        "en": "No holder data — ownership concentration is unknown",
        "ru": "Нет данных о держателях — концентрация владения неизвестна",
        "zh": "没有持有者数据——所有权集中度未知"}),
    (r"^سهم بزرگ‌ترین هولدر نامشخص است$", {
        "en": "The largest holder's share is unknown",
        "ru": "Доля крупнейшего держателя неизвестна",
        "zh": "最大持有者的份额未知"}),
    (r"^⚠️ بزرگ‌ترین هولدر \(غیر از استخر\) (.+?)٪ دارد — تمرکز بالا$", {
        "en": "⚠️ The largest holder (excluding the pool) holds {0}% — high concentration",
        "ru": "⚠️ Крупнейший держатель (без пула) владеет {0}% — высокая концентрация",
        "zh": "⚠️ 最大持有者（不含池子）持有 {0}%——集中度过高"}),
    (r"^داده‌ی اینسایدر در دسترس نیست$", {
        "en": "Insider data is unavailable", "ru": "Данные об инсайдерах недоступны",
        "zh": "内部人数据不可用"}),
    (r"^۱ اینسایدر شناسایی شده$", {
        "en": "1 insider detected", "ru": "Обнаружен 1 инсайдер",
        "zh": "检测到 1 名内部人"}),
    (r"^⚠️ ۲ اینسایدر شناسایی شده$", {
        "en": "⚠️ 2 insiders detected", "ru": "⚠️ Обнаружено 2 инсайдера",
        "zh": "⚠️ 检测到 2 名内部人"}),
    (r"^⚠️ ([0-9]+) اینسایدر شناسایی شده$", {
        "en": "⚠️ {0} insiders detected", "ru": "⚠️ Обнаружено инсайдеров: {0}",
        "zh": "⚠️ 检测到 {0} 名内部人"}),
    (r"^بدون داده‌ی DexScreener — نقدینگی نامشخص است$", {
        "en": "No DexScreener data — liquidity is unknown",
        "ru": "Нет данных DexScreener — ликвидность неизвестна",
        "zh": "没有 DexScreener 数据——流动性未知"}),
    (r"^⚠️ نقدینگی کم: \$([0-9,]+)$", {
        "en": "⚠️ Low liquidity: ${0}", "ru": "⚠️ Низкая ликвидность: ${0}",
        "zh": "⚠️ 流动性低：${0}"}),
    (r"^⚠️ نقدینگی صفر است$", {
        "en": "⚠️ Liquidity is zero", "ru": "⚠️ Ликвидность равна нулю",
        "zh": "⚠️ 流动性为零"}),
    (r"^بدون داده‌ی حجم ۵ دقیقه$", {
        "en": "No 5-minute volume data", "ru": "Нет данных об объёме за 5 минут",
        "zh": "没有 5 分钟成交量数据"}),
    (r"^فعالیت معاملاتی کم است$", {
        "en": "Trading activity is low", "ru": "Торговая активность низкая",
        "zh": "交易活跃度低"}),
    (r"^⚠️ هیچ معامله‌ای در ۵ دقیقه‌ی اخیر نیست$", {
        "en": "⚠️ No trades in the last 5 minutes",
        "ru": "⚠️ За последние 5 минут сделок не было",
        "zh": "⚠️ 最近 5 分钟没有交易"}),
    (r"^⛔️ RugCheck این توکن را rugged علامت زده است$", {
        "en": "⛔️ RugCheck has flagged this token as rugged",
        "ru": "⛔️ RugCheck отметил этот токен как rugged",
        "zh": "⛔️ RugCheck 已将此代币标记为 rugged"}),
]


def translate_reason(reason, lang=DEFAULT_LANGUAGE):
    lang = normalize_language(lang)
    text = "" if reason is None else str(reason)
    if lang == "fa":
        return text
    for pattern, translations in _REASON_PATTERNS:
        match = re.match(pattern, text)
        if match:
            return translations[lang].format(*match.groups())
    return text


_COMPONENT_LABELS = {
    "mint_revoked": {"fa": "لغو mint authority", "en": "Mint authority revoked",
                     "ru": "Mint authority отозвана", "zh": "已撤销 mint authority"},
    "freeze_revoked": {"fa": "لغو freeze authority", "en": "Freeze authority revoked",
                       "ru": "Freeze authority отозвана", "zh": "已撤销 freeze authority"},
    "lp_safe": {"fa": "امنیت LP", "en": "LP safety", "ru": "Безопасность LP", "zh": "LP 安全性"},
    "concentration": {"fa": "تمرکز هولدرها", "en": "Holder concentration",
                      "ru": "Концентрация держателей", "zh": "持有者集中度"},
    "insiders": {"fa": "اینسایدرها", "en": "Insiders", "ru": "Инсайдеры", "zh": "内部人"},
    "liquidity": {"fa": "نقدینگی", "en": "Liquidity", "ru": "Ликвидность", "zh": "流动性"},
    "activity": {"fa": "فعالیت معاملاتی", "en": "Trading activity",
                 "ru": "Торговая активность", "zh": "交易活跃度"},
}


def component_label(name, lang=DEFAULT_LANGUAGE):
    lang = normalize_language(lang)
    labels = _COMPONENT_LABELS.get(str(name), {})
    return labels.get(lang) or labels.get("fa") or str(name)


_DETAIL_PATTERNS = [
    (r"^no RugCheck data$", {"fa": "بدون داده‌ی RugCheck", "en": "no RugCheck data",
                             "ru": "нет данных RugCheck", "zh": "没有 RugCheck 数据"}),
    (r"^mint authority revoked$", {"fa": "mint authority لغو شده", "en": "mint authority revoked",
                                   "ru": "mint authority отозвана", "zh": "mint authority 已撤销"}),
    (r"^mint authority live: (.*)$", {"fa": "mint authority فعال است: {0}", "en": "mint authority live: {0}",
                                      "ru": "mint authority активна: {0}", "zh": "mint authority 有效：{0}"}),
    (r"^freeze authority revoked$", {"fa": "freeze authority لغو شده", "en": "freeze authority revoked",
                                     "ru": "freeze authority отозвана", "zh": "freeze authority 已撤销"}),
    (r"^freeze authority live: (.*)$", {"fa": "freeze authority فعال است: {0}", "en": "freeze authority live: {0}",
                                        "ru": "freeze authority активна: {0}", "zh": "freeze authority 有效：{0}"}),
    (r"^LP locked in ([0-9]+) locker\(s\)$", {"fa": "LP در {0} قفل‌کننده قفل شده", "en": "LP locked in {0} locker(s)",
                                              "ru": "LP заблокирована в {0} локере(ах)", "zh": "LP 已锁定在 {0} 个锁定器中"}),
    (r"^pump\.fun bonding curve / AMM — no removable LP \(pre-migration\)$", {
        "fa": "bonding curve / AMM پامپ‌فان — LP قابل‌برداشت ندارد (قبل از مهاجرت)",
        "en": "pump.fun bonding curve / AMM — no removable LP (pre-migration)",
        "ru": "bonding curve / AMM pump.fun — выводимой LP нет (до миграции)",
        "zh": "pump.fun bonding curve / AMM——没有可撤走的 LP（迁移前）"}),
    (r"^AMM market exists but no LP lock found$", {
        "fa": "بازار AMM هست ولی قفل LP پیدا نشد", "en": "AMM market exists but no LP lock found",
        "ru": "Рынок AMM есть, но блокировка LP не найдена", "zh": "存在 AMM 市场，但未找到 LP 锁定"}),
    (r"^no LP lockers and no AMM market found$", {
        "fa": "نه قفل LP و نه بازار AMM پیدا شد", "en": "no LP lockers and no AMM market found",
        "ru": "Локеры LP и рынок AMM не найдены", "zh": "未找到 LP 锁定器或 AMM 市场"}),
    (r"^no \(non-pool\) top-holder data$", {
        "fa": "داده‌ی بزرگ‌ترین هولدر (غیر از استخر) نیست", "en": "no (non-pool) top-holder data",
        "ru": "нет данных о крупнейших держателях (без пула)", "zh": "没有最大持有者（不含池子）数据"}),
    (r"^top holder pct unknown$", {"fa": "سهم بزرگ‌ترین هولدر نامشخص است", "en": "top holder pct unknown",
                                   "ru": "доля крупнейшего держателя неизвестна", "zh": "最大持有者份额未知"}),
    (r"^largest non-pool holder ([0-9.]+)%(?: \(excluded ([0-9]+) pool account\(s\)\))?$", {
        "fa": "بزرگ‌ترین هولدر غیراستخری {0}٪", "en": "largest non-pool holder {0}%",
        "ru": "крупнейший держатель без пула: {0}%", "zh": "最大非池子持有者 {0}%"}),
    (r"^insider data unavailable$", {"fa": "داده‌ی اینسایدر در دسترس نیست", "en": "insider data unavailable",
                                     "ru": "данные об инсайдерах недоступны", "zh": "内部人数据不可用"}),
    (r"^([0-9]+) insiders? detected$", {"fa": "{0} اینسایدر شناسایی شده", "en": "{0} insider(s) detected",
                                        "ru": "обнаружено инсайдеров: {0}", "zh": "检测到 {0} 名内部人"}),
    (r"^no DexScreener pair data$", {"fa": "بدون داده‌ی جفت DexScreener", "en": "no DexScreener pair data",
                                     "ru": "нет данных о паре DexScreener", "zh": "没有 DexScreener 交易对数据"}),
    (r"^bonding curve — no USD liquidity figure \(normal pre-migration\)$", {
        "fa": "bonding curve — عدد نقدینگی دلاری ندارد (قبل از مهاجرت طبیعی است)",
        "en": "bonding curve — no USD liquidity figure (normal pre-migration)",
        "ru": "bonding curve — суммы ликвидности в USD нет (нормально до миграции)",
        "zh": "bonding curve——没有美元流动性数字（迁移前正常）"}),
    (r"^liquidity \$([0-9,]+)$", {"fa": "نقدینگی ${0}", "en": "liquidity ${0}",
                                  "ru": "ликвидность ${0}", "zh": "流动性 ${0}"}),
    (r"^liquidity \$0$", {"fa": "نقدینگی $0", "en": "liquidity $0",
                          "ru": "ликвидность $0", "zh": "流动性 $0"}),
    (r"^no m5 volume/txn data$", {"fa": "بدون داده‌ی حجم/معامله‌ی ۵ دقیقه", "en": "no m5 volume/txn data",
                                  "ru": "нет данных об объёме/сделках за 5 минут", "zh": "没有 5 分钟成交量/交易数据"}),
    (r"^m5 volume \$([0-9,]+), ([0-9]+) buys$", {
        "fa": "حجم ۵ دقیقه ${0}، {1} خرید", "en": "m5 volume ${0}, {1} buys",
        "ru": "объём за 5 минут ${0}, покупок: {1}", "zh": "5 分钟成交量 ${0}，{1} 笔买入"}),
    (r"^no m5 volume$", {"fa": "حجم ۵ دقیقه ندارد", "en": "no m5 volume",
                         "ru": "нет объёма за 5 минут", "zh": "没有 5 分钟成交量"}),
]


def translate_detail(detail, lang=DEFAULT_LANGUAGE):
    lang = normalize_language(lang)
    text = "" if detail is None else str(detail)
    for pattern, translations in _DETAIL_PATTERNS:
        match = re.match(pattern, text)
        if match:
            groups = tuple(g or "" for g in match.groups())
            # The concentration detail may include an excluded-pool note;
            # keep that factual suffix visible in every language.
            suffix = ""
            if pattern.startswith("^largest non-pool") and len(groups) > 1 and groups[1]:
                suffix = {
                    "fa": f" ({groups[1]} حساب استخر حذف شد)",
                    "en": f" (excluded {groups[1]} pool account(s))",
                    "ru": f" (исключено аккаунтов пула: {groups[1]})",
                    "zh": f"（已排除 {groups[1]} 个池子账户）",
                }[lang]
            return translations[lang].format(*groups) + suffix
    return text


# ------------------------------------------------------- feature pack ----
# Extra strings for position rules / limit orders / price alerts / rug
# guard / daily+weekly reports / PnL card / smart-money admin commands.
# Kept as a merged block so the four languages stay in lock-step; every
# key exists in fa/en/ru/zh with identical placeholders (test_i18n.py
# checks key parity, test_bot_features.py checks placeholder parity).
_EXTRA_TEXT = {
    "fa": {
        "btn_report": "🗞️ گزارش امروز", "btn_pnlcard": "🖼️ کارت سود",
        "btn_limits": "⏳ سفارش‌های محدود", "btn_palerts": "🎯 هشدار قیمت",
        "btn_rug_on": "🛡️ نگهبان راگ: روشن (خروج خودکار)",
        "btn_rug_off": "🛡️ نگهبان راگ: خاموش (فقط هشدار)",
        "btn_daily_on": "🗞️ گزارش روزانه: روشن",
        "btn_daily_off": "🗞️ گزارش روزانه: خاموش",
        "btn_rules": "🎯 حدها", "btn_cancel_order": "❌ لغو",
        "btn_delete_alert": "🗑 حذف", "btn_trailing_off": "تریلینگ: خاموش",
        "btn_back_portfolio": "⬅️ سبد",
        "reason_trailing_stop": "تریلینگ‌استاپ",
        "reason_rug_guard": "نگهبان راگ (سقوط نقدینگی)",
        "reason_limit_order": "سفارش محدود",
        "start_new": ("🎯 حدها: /rules <mint یا نماد> [حدضرر٪] [حدسود٪] [تریلینگ٪]\n"
                      "⏳ سفارش محدود: /limit buy|sell … و /limits\n"
                      "🎯 هشدار قیمت: /palert <mint> <قیمت> و /palerts\n"
                      "🗞️ گزارش روزانه: /report · 🖼️ کارت سود: /pnlcard"),
        "help_new": ("🎯 حدهای هر پوزیشن:\n"
                     "• /rules <mint یا نماد> [حدضرر٪] [حدسود٪] [تریلینگ٪] — مثال: /rules ABC -5 30 10 (تریلینگ ۰ = خاموش)\n"
                     "⏳ سفارش محدود (مجازی):\n"
                     "• /limit buy <mint> <مبلغ $> <قیمت تریگر>\n"
                     "• /limit sell <mint یا نماد> <مبلغ $ | all> <قیمت تریگر>\n"
                     "• /limits — سفارش‌های باز + لغو\n"
                     "🎯 هشدار قیمت:\n"
                     "• /palert <mint> <قیمت هدف> — جهت خودکار (بالاتر/پایین‌تر از قیمت الان)\n"
                     "• /palerts — هشدارهای فعال + حذف\n"
                     "🛡️ نگهبان راگ: دکمه‌اش توی منوی اصلیه؛ روشن = خروج خودکار وقتی نقدینگی سقوط کنه، خاموش = فقط هشدار.\n"
                     "🗞️ /report گزارش امروز · 🖼️ /pnlcard کارت سود آخرین ترید\n"
                     "🐋 اسمارت‌مانی (فقط ادمین): /smartadd <آدرس> · /smartdel <آدرس> · /smartlist"),
        "rules_usage": "🎯 حدهای پوزیشن:\n/rules <mint یا نماد> [حدضرر٪] [حدسود٪] [تریلینگ٪]\nمثال: /rules ABC -5 30 10\nتریلینگ ۰ یعنی خاموش. بدون عدد، حدهای فعلی رو نشون می‌دم.",
        "rules_number": "❌ حدها باید عدد باشن. مثال: /rules ABC -5 30 10",
        "rules_set": "✅ حدهای {symbol} تنظیم شد:\n{line}",
        "rules_current": "🎯 حدهای فعلی {symbol}:\n{line}",
        "rules_choose": "🎯 حدهای {symbol} رو انتخاب کن:\n{line}",
        "rules_line": "🛑 حد ضرر {sl}٪ | 🎯 حد سود {tp}٪ | 📈 تریلینگ {trailing}",
        "trailing_off_word": "خاموش",
        "limit_usage": "⏳ سفارش محدود (پول مجازی):\n/limit buy <mint> <مبلغ $> <قیمت تریگر>\n/limit sell <mint یا نماد> <مبلغ $ | all> <قیمت تریگر>\nمثال: /limit buy <mint> 10 0.0001",
        "limit_number": "❌ مبلغ و قیمت تریگر باید عدد باشن. مثال: /limit buy <mint> 10 0.0001",
        "limit_set": "✅ سفارش محدود {side} ثبت شد: {symbol} — {usd} @ تریگر {trigger}\nوقتی قیمت برسه، خودکار اجرا می‌شه (تمرینی). لیست: /limits",
        "side_buy": "خرید", "side_sell": "فروش",
        "limits_title": "⏳ سفارش‌های محدود باز (مجازی):",
        "limits_empty": "⏳ سفارش محدود بازی نداری.\nساخت: /limit buy <mint> <مبلغ $> <قیمت تریگر>",
        "limit_line": "• {side} {symbol} — {usd} @ تریگر {trigger} (انقضا: {expires})",
        "limit_cancelled": "✅ سفارش محدود لغو شد.",
        "limit_cancel_fail": "❌ این سفارش پیدا نشد (شاید قبلاً اجرا یا لغو شده).",
        "limit_filled": "✅ سفارش محدود {side} اجرا شد: {symbol} — {usd} @ {price} (تمرینی)",
        "limit_failed": "❌ سفارش محدود {symbol} اجرا نشد: {error}",
        "limit_expired": "⌛ سفارش محدود {side} {symbol} منقضی شد (تریگر {trigger} نرسید).",
        "palert_usage": "🎯 هشدار قیمت:\n/palert <mint> <قیمت هدف>\nمثال: /palert <mint> 0.001\nجهت خودکاره: هدف بالاتر از قیمت الان = هشدار صعود، پایین‌تر = هشدار سقوط.",
        "palert_number": "❌ قیمت هدف باید عدد باشد. مثال: /palert <mint> 0.001",
        "palert_set": "✅ هشدار قیمت ثبت شد: {symbol} — وقتی قیمت {direction} {target} برسه خبرت می‌کنم. (الان: {current})",
        "direction_above": "به بالای", "direction_below": "به زیر",
        "palerts_title": "🎯 هشدارهای قیمت فعال:",
        "palerts_empty": "🎯 هشدار قیمت فعالی نداری.\nساخت: /palert <mint> <قیمت هدف>",
        "palert_line": "• {symbol} — هشدار وقتی قیمت {direction} {target} برسه",
        "palert_deleted": "✅ هشدار قیمت حذف شد.",
        "palert_delete_fail": "❌ این هشدار پیدا نشد (شاید قبلاً فعال یا حذف شده).",
        "price_alert_hit": "🎯 هشدار قیمت {symbol}: قیمت {direction} {target} رسید — الان {price}",
        "rug_on_msg": "🛡️ نگهبان راگ روشن شد: اگه نقدینگی پوزیشنت سقوط کنه، خودکار خارج می‌شم و خبرت می‌کنم. (تمرینی)",
        "rug_off_msg": "🛡️ نگهبان راگ خاموش شد: اگه نقدینگی سقوط کنه فقط هشدار می‌دم، خروج خودکار نداریم.",
        "daily_on_msg": "🗞️ گزارش روزانه روشن شد: هر شب حدود ۲۱:۰۰ تهران گزارش سبدت رو می‌فرستم.",
        "daily_off_msg": "🗞️ گزارش روزانه خاموش شد.",
        "rug_alert": "🚨🚨 هشدار راگ {symbol}! نقدینگی از ${entry_liquidity:,.0f} به ${liquidity:,.0f} سقوط کرده ({drop:.0f}٪ افت). نگهبان راگ خاموشه، پس خودکار خارج نشدم — خودت تصمیم بگیر!",
        "rug_exit": "🛡️ نگهبان راگ: {symbol} رو خودکار بستم چون نقدینگی به ${liquidity:,.0f} سقوط کرد. سود/زیان ${pnl:+,.2f} ({pct:+.1f}٪) — تمرینی.",
        "feature_unavailable": "❌ این قابلیت هنوز آماده نیست — بعد از آپدیت بعدی دوباره امتحان کن.",
        "report_title": "🗞️ گزارش روزانه Memeify — {date} (تهران)",
        "report_equity": "🏦 ارزش کل: ${equity:,.2f} (نقد ${cash:,.2f} + پوزیشن‌ها ${open_value:,.2f})",
        "report_day_pnl": "📅 سود/زیان امروز (بسته‌شده): ${pnl:+,.2f} — {count} ترید (برد {wins} / باخت {losses})",
        "report_unrealised": "📈 سود/زیان تحقق‌نیافته‌ی پوزیشن‌های باز: ${value:+,.2f}",
        "report_open_title": "📌 پوزیشن‌های باز:",
        "report_open_line": "• {symbol} — {size:.0f}$ @ ورود {entry}",
        "report_no_open": "📌 پوزیشن بازی نداری.",
        "report_league_title": "🏆 جدول لیگ:",
        "report_itachi_title": "🦊 ایتاچی (بات تمرینی Grok):",
        "report_itachi_line": "• {name}: ${balance:,.2f} (شروع ${start:,.2f}، {ret:+.1f}٪) — {trades} ترید بسته",
        "report_itachi_none": "• داده‌ی ایتاچی در دسترس نیست.",
        "weekly_title": "🏆 لیگ هفتگی Memeify — {date} (تهران)",
        "report_virtual": "⚠️ همه‌چیز پول مجازیه — تمرین، نه ترید واقعی.",
        "pnlcard_caption": "🖼️ {symbol} — سود/زیان ${pnl:+,.2f} ({pct:+.1f}٪) · Memeify · مجازی/تمرینی",
        "pnlcard_portfolio_caption": "🖼️ سبد مجازی Memeify — ارزش ${equity:,.2f} ({ret:+.2f}٪) · مجازی/تمرینی",
        "pnlcard_none": "🖼️ هنوز ترید بسته‌ای نداری که کارت سودش رو بسازم. اول یه خرید تمرینی با /buy بزن!",
        "smart_admin_only": "🐋 این دستور فقط برای ادمینه.",
        "smart_invalid": "❌ آدرس کیف معتبر نیست (باید base58 با ۳۲ تا ۴۴ کاراکتر باشد).",
        "smart_added": "✅ کیف به واچ‌لیست اسمارت‌مانی اضافه شد ({count} کیف):\n{address}",
        "smart_exists": "ℹ️ این کیف از قبل توی واچ‌لیسته.",
        "smart_removed": "✅ کیف از واچ‌لیست حذف شد ({count} کیف مونده):\n{address}",
        "smart_not_found": "❌ این کیف توی واچ‌لیست نیست.",
        "smart_list_title": "🐋 واچ‌لیست اسمارت‌مانی ({count} کیف):",
        "smart_list_empty": "🐋 واچ‌لیست اسمارت‌مانی خالیه — هیچ کال RPC زده نمی‌شه.\nادمین با /smartadd <آدرس> کیف اضافه می‌کنه.",
        "smart_add_usage": "🐋 افزودن کیف اسمارت‌مانی (فقط ادمین):\n/smartadd <آدرس کیف سولانا>",
        "smart_del_usage": "🐋 حذف کیف اسمارت‌مانی (فقط ادمین):\n/smartdel <آدرس کیف سولانا>",
        "smart_cluster": "🐋🐋🐋 هشدار اسمارت‌مانی گروهی! {count} کیف تحت نظر هم‌زمان {symbol} خریدن:\n{wallets}",
        "smart_cluster_hint": "⚠️ فقط هشداره — خرید خودکار انجام نمی‌شه. اول خودت با /radar چک کن.",
        "smart_hint": "ادمین می‌تونه با /smartadd <آدرس> کیف اضافه کنه؛ وقتی ۳+ کیف هم‌زمان یه کوین بخرن هشدار گروهی می‌دم.",
        "event_unknown": "ℹ️ رویداد {kind} برای {symbol}",
    },
    "en": {
        "btn_report": "🗞️ Today's report", "btn_pnlcard": "🖼️ PnL card",
        "btn_limits": "⏳ Limit orders", "btn_palerts": "🎯 Price alerts",
        "btn_rug_on": "🛡️ Rug guard: on (auto-exit)",
        "btn_rug_off": "🛡️ Rug guard: off (alert only)",
        "btn_daily_on": "🗞️ Daily report: on",
        "btn_daily_off": "🗞️ Daily report: off",
        "btn_rules": "🎯 Limits", "btn_cancel_order": "❌ Cancel",
        "btn_delete_alert": "🗑 Delete", "btn_trailing_off": "Trailing: off",
        "btn_back_portfolio": "⬅️ Portfolio",
        "reason_trailing_stop": "trailing stop",
        "reason_rug_guard": "rug guard (liquidity crash)",
        "reason_limit_order": "limit order",
        "start_new": ("🎯 Position limits: /rules <mint or symbol> [SL%] [TP%] [trailing%]\n"
                      "⏳ Limit orders: /limit buy|sell … and /limits\n"
                      "🎯 Price alerts: /palert <mint> <price> and /palerts\n"
                      "🗞️ Daily report: /report · 🖼️ PnL card: /pnlcard"),
        "help_new": ("🎯 Per-position limits:\n"
                     "• /rules <mint or symbol> [SL%] [TP%] [trailing%] — e.g. /rules ABC -5 30 10 (trailing 0 = off)\n"
                     "⏳ Limit orders (virtual):\n"
                     "• /limit buy <mint> <amount $> <trigger price>\n"
                     "• /limit sell <mint or symbol> <amount $ | all> <trigger price>\n"
                     "• /limits — open orders + cancel\n"
                     "🎯 Price alerts:\n"
                     "• /palert <mint> <target price> — direction is automatic (above/below current price)\n"
                     "• /palerts — active alerts + delete\n"
                     "🛡️ Rug guard: the button is in the main menu; on = auto-exit if liquidity crashes, off = alert only.\n"
                     "🗞️ /report today's report · 🖼️ /pnlcard last-trade PnL card\n"
                     "🐋 Smart money (admin only): /smartadd <address> · /smartdel <address> · /smartlist"),
        "rules_usage": "🎯 Position limits:\n/rules <mint or symbol> [SL%] [TP%] [trailing%]\nExample: /rules ABC -5 30 10\nTrailing 0 means off. With no numbers I show the current limits.",
        "rules_number": "❌ Limits must be numbers. Example: /rules ABC -5 30 10",
        "rules_set": "✅ Limits set for {symbol}:\n{line}",
        "rules_current": "🎯 Current limits for {symbol}:\n{line}",
        "rules_choose": "🎯 Choose limits for {symbol}:\n{line}",
        "rules_line": "🛑 SL {sl}% | 🎯 TP {tp}% | 📈 Trailing {trailing}",
        "trailing_off_word": "off",
        "limit_usage": "⏳ Limit order (virtual money):\n/limit buy <mint> <amount $> <trigger price>\n/limit sell <mint or symbol> <amount $ | all> <trigger price>\nExample: /limit buy <mint> 10 0.0001",
        "limit_number": "❌ Amount and trigger price must be numbers. Example: /limit buy <mint> 10 0.0001",
        "limit_set": "✅ Limit {side} placed: {symbol} — {usd} @ trigger {trigger}\nIt executes automatically when the price gets there (practice). List: /limits",
        "side_buy": "buy", "side_sell": "sell",
        "limits_title": "⏳ Open limit orders (virtual):",
        "limits_empty": "⏳ You have no open limit orders.\nCreate one: /limit buy <mint> <amount $> <trigger price>",
        "limit_line": "• {side} {symbol} — {usd} @ trigger {trigger} (expires: {expires})",
        "limit_cancelled": "✅ Limit order cancelled.",
        "limit_cancel_fail": "❌ That order was not found (it may already have filled or been cancelled).",
        "limit_filled": "✅ Limit {side} filled: {symbol} — {usd} @ {price} (practice)",
        "limit_failed": "❌ Limit order for {symbol} could not fill: {error}",
        "limit_expired": "⌛ Limit {side} for {symbol} expired (trigger {trigger} never reached).",
        "palert_usage": "🎯 Price alert:\n/palert <mint> <target price>\nExample: /palert <mint> 0.001\nDirection is automatic: target above the current price = rise alert, below = drop alert.",
        "palert_number": "❌ The target price must be a number. Example: /palert <mint> 0.001",
        "palert_set": "✅ Price alert set: {symbol} — I'll tell you when the price goes {direction} {target}. (Now: {current})",
        "direction_above": "above", "direction_below": "below",
        "palerts_title": "🎯 Active price alerts:",
        "palerts_empty": "🎯 You have no active price alerts.\nCreate one: /palert <mint> <target price>",
        "palert_line": "• {symbol} — alert when price goes {direction} {target}",
        "palert_deleted": "✅ Price alert deleted.",
        "palert_delete_fail": "❌ That alert was not found (it may already have fired or been deleted).",
        "price_alert_hit": "🎯 Price alert {symbol}: price went {direction} {target} — now {price}",
        "rug_on_msg": "🛡️ Rug guard on: if your position's liquidity crashes, I'll exit automatically and tell you. (Practice)",
        "rug_off_msg": "🛡️ Rug guard off: if liquidity crashes I'll only alert you, no auto-exit.",
        "daily_on_msg": "🗞️ Daily report on: I'll send your portfolio report every night around 21:00 Tehran time.",
        "daily_off_msg": "🗞️ Daily report off.",
        "rug_alert": "🚨🚨 Rug alert {symbol}! Liquidity crashed from ${entry_liquidity:,.0f} to ${liquidity:,.0f} ({drop:.0f}% drop). Rug guard is off, so I did NOT exit automatically — your call!",
        "rug_exit": "🛡️ Rug guard: I auto-closed {symbol} because liquidity crashed to ${liquidity:,.0f}. P&L ${pnl:+,.2f} ({pct:+.1f}%) — practice.",
        "feature_unavailable": "❌ This feature is not ready yet — try again after the next update.",
        "report_title": "🗞️ Memeify daily report — {date} (Tehran)",
        "report_equity": "🏦 Total value: ${equity:,.2f} (cash ${cash:,.2f} + positions ${open_value:,.2f})",
        "report_day_pnl": "📅 Today's closed P&L: ${pnl:+,.2f} — {count} trades (wins {wins} / losses {losses})",
        "report_unrealised": "📈 Unrealised P&L on open positions: ${value:+,.2f}",
        "report_open_title": "📌 Open positions:",
        "report_open_line": "• {symbol} — ${size:.0f} @ entry {entry}",
        "report_no_open": "📌 You have no open positions.",
        "report_league_title": "🏆 League table:",
        "report_itachi_title": "🦊 Itachi (Grok practice bot):",
        "report_itachi_line": "• {name}: ${balance:,.2f} (start ${start:,.2f}, {ret:+.1f}%) — {trades} closed trades",
        "report_itachi_none": "• Itachi data is not available.",
        "weekly_title": "🏆 Memeify weekly league — {date} (Tehran)",
        "report_virtual": "⚠️ Everything is virtual money — practice, not real trading.",
        "pnlcard_caption": "🖼️ {symbol} — P&L ${pnl:+,.2f} ({pct:+.1f}%) · Memeify · Virtual/Paper",
        "pnlcard_portfolio_caption": "🖼️ Memeify paper portfolio — value ${equity:,.2f} ({ret:+.2f}%) · Virtual/Paper",
        "pnlcard_none": "🖼️ You have no closed trades yet to make a PnL card from. Place a practice buy with /buy first!",
        "smart_admin_only": "🐋 This command is admin-only.",
        "smart_invalid": "❌ That wallet address is invalid (it must be base58, 32–44 characters).",
        "smart_added": "✅ Wallet added to the smart-money watchlist ({count} wallets):\n{address}",
        "smart_exists": "ℹ️ That wallet is already on the watchlist.",
        "smart_removed": "✅ Wallet removed from the watchlist ({count} left):\n{address}",
        "smart_not_found": "❌ That wallet is not on the watchlist.",
        "smart_list_title": "🐋 Smart-money watchlist ({count} wallets):",
        "smart_list_empty": "🐋 The smart-money watchlist is empty — zero RPC calls are made.\nThe admin adds wallets with /smartadd <address>.",
        "smart_add_usage": "🐋 Add a smart-money wallet (admin only):\n/smartadd <Solana wallet address>",
        "smart_del_usage": "🐋 Remove a smart-money wallet (admin only):\n/smartdel <Solana wallet address>",
        "smart_cluster": "🐋🐋🐋 Smart-money cluster alert! {count} watched wallets bought {symbol} at the same time:\n{wallets}",
        "smart_cluster_hint": "⚠️ Alert only — no automatic buy. Check it yourself with /radar first.",
        "smart_hint": "The admin can add wallets with /smartadd <address>; when 3+ watched wallets buy the same coin, I send a cluster alert.",
        "event_unknown": "ℹ️ Event {kind} for {symbol}",
    },
    "ru": {
        "btn_report": "🗞️ Отчёт за сегодня", "btn_pnlcard": "🖼️ Карточка PnL",
        "btn_limits": "⏳ Лимитные ордера", "btn_palerts": "🎯 Ценовые оповещения",
        "btn_rug_on": "🛡️ Rug guard: вкл. (автовыход)",
        "btn_rug_off": "🛡️ Rug guard: выкл. (только оповещение)",
        "btn_daily_on": "🗞️ Ежедневный отчёт: вкл.",
        "btn_daily_off": "🗞️ Ежедневный отчёт: выкл.",
        "btn_rules": "🎯 Лимиты", "btn_cancel_order": "❌ Отменить",
        "btn_delete_alert": "🗑 Удалить", "btn_trailing_off": "Трейлинг: выкл.",
        "btn_back_portfolio": "⬅️ Портфель",
        "reason_trailing_stop": "трейлинг-стоп",
        "reason_rug_guard": "rug guard (обвал ликвидности)",
        "reason_limit_order": "лимитный ордер",
        "start_new": ("🎯 Лимиты позиции: /rules <mint или символ> [SL%] [TP%] [трейлинг%]\n"
                      "⏳ Лимитные ордера: /limit buy|sell … и /limits\n"
                      "🎯 Ценовые оповещения: /palert <mint> <цена> и /palerts\n"
                      "🗞️ Ежедневный отчёт: /report · 🖼️ Карточка PnL: /pnlcard"),
        "help_new": ("🎯 Лимиты каждой позиции:\n"
                     "• /rules <mint или символ> [SL%] [TP%] [трейлинг%] — напр. /rules ABC -5 30 10 (трейлинг 0 = выкл.)\n"
                     "⏳ Лимитные ордера (виртуальные):\n"
                     "• /limit buy <mint> <сумма $> <триггерная цена>\n"
                     "• /limit sell <mint или символ> <сумма $ | all> <триггерная цена>\n"
                     "• /limits — открытые ордера + отмена\n"
                     "🎯 Ценовые оповещения:\n"
                     "• /palert <mint> <целевая цена> — направление автоматическое (выше/ниже текущей цены)\n"
                     "• /palerts — активные оповещения + удаление\n"
                     "🛡️ Rug guard: кнопка в главном меню; вкл. = автовыход при обвале ликвидности, выкл. = только оповещение.\n"
                     "🗞️ /report отчёт за сегодня · 🖼️ /pnlcard карточка PnL последней сделки\n"
                     "🐋 Smart money (только админ): /smartadd <адрес> · /smartdel <адрес> · /smartlist"),
        "rules_usage": "🎯 Лимиты позиции:\n/rules <mint или символ> [SL%] [TP%] [трейлинг%]\nПример: /rules ABC -5 30 10\nТрейлинг 0 означает выкл. Без чисел покажу текущие лимиты.",
        "rules_number": "❌ Лимиты должны быть числами. Пример: /rules ABC -5 30 10",
        "rules_set": "✅ Лимиты для {symbol} установлены:\n{line}",
        "rules_current": "🎯 Текущие лимиты {symbol}:\n{line}",
        "rules_choose": "🎯 Выберите лимиты для {symbol}:\n{line}",
        "rules_line": "🛑 SL {sl}% | 🎯 TP {tp}% | 📈 Трейлинг {trailing}",
        "trailing_off_word": "выкл.",
        "limit_usage": "⏳ Лимитный ордер (виртуальные деньги):\n/limit buy <mint> <сумма $> <триггерная цена>\n/limit sell <mint или символ> <сумма $ | all> <триггерная цена>\nПример: /limit buy <mint> 10 0.0001",
        "limit_number": "❌ Сумма и триггерная цена должны быть числами. Пример: /limit buy <mint> 10 0.0001",
        "limit_set": "✅ Лимитная {side} размещена: {symbol} — {usd} @ триггер {trigger}\nИсполнится автоматически, когда цена дойдёт (тренировка). Список: /limits",
        "side_buy": "покупка", "side_sell": "продажа",
        "limits_title": "⏳ Открытые лимитные ордера (виртуальные):",
        "limits_empty": "⏳ Открытых лимитных ордеров нет.\nСоздать: /limit buy <mint> <сумма $> <триггерная цена>",
        "limit_line": "• {side} {symbol} — {usd} @ триггер {trigger} (истекает: {expires})",
        "limit_cancelled": "✅ Лимитный ордер отменён.",
        "limit_cancel_fail": "❌ Ордер не найден (возможно, уже исполнен или отменён).",
        "limit_filled": "✅ Лимитная {side} исполнена: {symbol} — {usd} @ {price} (тренировка)",
        "limit_failed": "❌ Лимитный ордер {symbol} не исполнился: {error}",
        "limit_expired": "⌛ Лимитная {side} {symbol} истекла (триггер {trigger} не достигнут).",
        "palert_usage": "🎯 Ценовое оповещение:\n/palert <mint> <целевая цена>\nПример: /palert <mint> 0.001\nНаправление автоматическое: цель выше текущей цены = оповещение о росте, ниже = о падении.",
        "palert_number": "❌ Целевая цена должна быть числом. Пример: /palert <mint> 0.001",
        "palert_set": "✅ Ценовое оповещение установлено: {symbol} — сообщу, когда цена уйдёт {direction} {target}. (Сейчас: {current})",
        "direction_above": "выше", "direction_below": "ниже",
        "palerts_title": "🎯 Активные ценовые оповещения:",
        "palerts_empty": "🎯 Активных ценовых оповещений нет.\nСоздать: /palert <mint> <целевая цена>",
        "palert_line": "• {symbol} — оповещение, когда цена уйдёт {direction} {target}",
        "palert_deleted": "✅ Ценовое оповещение удалено.",
        "palert_delete_fail": "❌ Оповещение не найдено (возможно, уже сработало или удалено).",
        "price_alert_hit": "🎯 Ценовое оповещение {symbol}: цена ушла {direction} {target} — сейчас {price}",
        "rug_on_msg": "🛡️ Rug guard включён: если ликвидность вашей позиции обвалится, я выйду автоматически и сообщу. (Тренировка)",
        "rug_off_msg": "🛡️ Rug guard выключен: при обвале ликвидности я только оповещу, без автовыхода.",
        "daily_on_msg": "🗞️ Ежедневный отчёт включён: буду присылать отчёт по портфелю каждый вечер около 21:00 по Тегерану.",
        "daily_off_msg": "🗞️ Ежедневный отчёт выключен.",
        "rug_alert": "🚨🚨 Rug-оповещение {symbol}! Ликвидность обвалилась с ${entry_liquidity:,.0f} до ${liquidity:,.0f} (падение {drop:.0f}%). Rug guard выключен, поэтому я НЕ вышел автоматически — решайте сами!",
        "rug_exit": "🛡️ Rug guard: я автоматически закрыл {symbol}, потому что ликвидность обвалилась до ${liquidity:,.0f}. Прибыль/убыток ${pnl:+,.2f} ({pct:+.1f}%) — тренировка.",
        "feature_unavailable": "❌ Эта функция ещё не готова — попробуйте после следующего обновления.",
        "report_title": "🗞️ Ежедневный отчёт Memeify — {date} (Тегеран)",
        "report_equity": "🏦 Общая стоимость: ${equity:,.2f} (наличные ${cash:,.2f} + позиции ${open_value:,.2f})",
        "report_day_pnl": "📅 Прибыль/убыток сегодня (закрытые): ${pnl:+,.2f} — сделок: {count} (побед {wins} / поражений {losses})",
        "report_unrealised": "📈 Нереализованная прибыль/убыток открытых позиций: ${value:+,.2f}",
        "report_open_title": "📌 Открытые позиции:",
        "report_open_line": "• {symbol} — ${size:.0f} @ вход {entry}",
        "report_no_open": "📌 Открытых позиций нет.",
        "report_league_title": "🏆 Таблица лиги:",
        "report_itachi_title": "🦊 Итачи (тренировочный бот Grok):",
        "report_itachi_line": "• {name}: ${balance:,.2f} (старт ${start:,.2f}, {ret:+.1f}%) — закрытых сделок: {trades}",
        "report_itachi_none": "• Данные Итачи недоступны.",
        "weekly_title": "🏆 Еженедельная лига Memeify — {date} (Тегеран)",
        "report_virtual": "⚠️ Всё это виртуальные деньги — тренировка, а не реальная торговля.",
        "pnlcard_caption": "🖼️ {symbol} — прибыль/убыток ${pnl:+,.2f} ({pct:+.1f}%) · Memeify · виртуально/бумажно",
        "pnlcard_portfolio_caption": "🖼️ Бумажный портфель Memeify — стоимость ${equity:,.2f} ({ret:+.2f}%) · виртуально/бумажно",
        "pnlcard_none": "🖼️ У вас ещё нет закрытых сделок для карточки PnL. Сначала сделайте тренировочную покупку через /buy!",
        "smart_admin_only": "🐋 Эта команда только для админа.",
        "smart_invalid": "❌ Недействительный адрес кошелька (нужен base58 длиной 32–44 символа).",
        "smart_added": "✅ Кошелёк добавлен в список smart money ({count} кошельков):\n{address}",
        "smart_exists": "ℹ️ Этот кошелёк уже в списке.",
        "smart_removed": "✅ Кошелёк удалён из списка (осталось: {count}):\n{address}",
        "smart_not_found": "❌ Этого кошелька нет в списке.",
        "smart_list_title": "🐋 Список smart money ({count} кошельков):",
        "smart_list_empty": "🐋 Список smart money пуст — RPC-вызовы не делаются.\nАдмин добавляет кошельки через /smartadd <адрес>.",
        "smart_add_usage": "🐋 Добавить кошелёк smart money (только админ):\n/smartadd <адрес кошелька Solana>",
        "smart_del_usage": "🐋 Удалить кошелёк smart money (только админ):\n/smartdel <адрес кошелька Solana>",
        "smart_cluster": "🐋🐋🐋 Кластерное оповещение smart money! {count} наблюдаемых кошельков одновременно купили {symbol}:\n{wallets}",
        "smart_cluster_hint": "⚠️ Только оповещение — автоматической покупки нет. Сначала проверьте через /radar.",
        "smart_hint": "Админ может добавлять кошельки через /smartadd <адрес>; когда 3+ наблюдаемых кошельков купят одну монету, я пришлю кластерное оповещение.",
        "event_unknown": "ℹ️ Событие {kind} для {symbol}",
    },
    "zh": {
        "btn_report": "🗞️ 今日报告", "btn_pnlcard": "🖼️ 盈亏卡片",
        "btn_limits": "⏳ 限价单", "btn_palerts": "🎯 价格提醒",
        "btn_rug_on": "🛡️ Rug 守卫：开（自动退出）",
        "btn_rug_off": "🛡️ Rug 守卫：关（仅提醒）",
        "btn_daily_on": "🗞️ 每日报告：开",
        "btn_daily_off": "🗞️ 每日报告：关",
        "btn_rules": "🎯 限价", "btn_cancel_order": "❌ 取消",
        "btn_delete_alert": "🗑 删除", "btn_trailing_off": "移动止损：关",
        "btn_back_portfolio": "⬅️ 组合",
        "reason_trailing_stop": "移动止损",
        "reason_rug_guard": "Rug 守卫（流动性崩盘）",
        "reason_limit_order": "限价单",
        "start_new": ("🎯 持仓限价：/rules <mint 或符号> [止损%] [止盈%] [移动止损%]\n"
                      "⏳ 限价单：/limit buy|sell … 与 /limits\n"
                      "🎯 价格提醒：/palert <mint> <价格> 与 /palerts\n"
                      "🗞️ 每日报告：/report · 🖼️ 盈亏卡片：/pnlcard"),
        "help_new": ("🎯 每个持仓的限价：\n"
                     "• /rules <mint 或符号> [止损%] [止盈%] [移动止损%] — 例如 /rules ABC -5 30 10（移动止损 0 = 关）\n"
                     "⏳ 限价单（虚拟）：\n"
                     "• /limit buy <mint> <金额 $> <触发价>\n"
                     "• /limit sell <mint 或符号> <金额 $ | all> <触发价>\n"
                     "• /limits — 未成交订单 + 取消\n"
                     "🎯 价格提醒：\n"
                     "• /palert <mint> <目标价> — 方向自动判断（高于/低于当前价）\n"
                     "• /palerts — 活跃提醒 + 删除\n"
                     "🛡️ Rug 守卫：按钮在主菜单中；开 = 流动性崩盘时自动退出，关 = 仅提醒。\n"
                     "🗞️ /report 今日报告 · 🖼️ /pnlcard 最近交易的盈亏卡片\n"
                     "🐋 聪明钱（仅管理员）：/smartadd <地址> · /smartdel <地址> · /smartlist"),
        "rules_usage": "🎯 持仓限价：\n/rules <mint 或符号> [止损%] [止盈%] [移动止损%]\n例如：/rules ABC -5 30 10\n移动止损 0 表示关闭。不带数字时我会显示当前限价。",
        "rules_number": "❌ 限价必须是数字。例如：/rules ABC -5 30 10",
        "rules_set": "✅ 已设置 {symbol} 的限价：\n{line}",
        "rules_current": "🎯 {symbol} 当前限价：\n{line}",
        "rules_choose": "🎯 为 {symbol} 选择限价：\n{line}",
        "rules_line": "🛑 止损 {sl}% | 🎯 止盈 {tp}% | 📈 移动止损 {trailing}",
        "trailing_off_word": "关",
        "limit_usage": "⏳ 限价单（虚拟资金）：\n/limit buy <mint> <金额 $> <触发价>\n/limit sell <mint 或符号> <金额 $ | all> <触发价>\n例如：/limit buy <mint> 10 0.0001",
        "limit_number": "❌ 金额和触发价必须是数字。例如：/limit buy <mint> 10 0.0001",
        "limit_set": "✅ 限价{side}已下单：{symbol} — {usd} @ 触发价 {trigger}\n价格到达时自动执行（练习）。列表：/limits",
        "side_buy": "买入", "side_sell": "卖出",
        "limits_title": "⏳ 未成交限价单（虚拟）：",
        "limits_empty": "⏳ 你没有未成交的限价单。\n创建：/limit buy <mint> <金额 $> <触发价>",
        "limit_line": "• {side} {symbol} — {usd} @ 触发价 {trigger}（到期：{expires}）",
        "limit_cancelled": "✅ 限价单已取消。",
        "limit_cancel_fail": "❌ 未找到该订单（可能已成交或已取消）。",
        "limit_filled": "✅ 限价{side}已成交：{symbol} — {usd} @ {price}（练习）",
        "limit_failed": "❌ {symbol} 的限价单无法成交：{error}",
        "limit_expired": "⌛ {symbol} 的限价{side}已到期（未达到触发价 {trigger}）。",
        "palert_usage": "🎯 价格提醒：\n/palert <mint> <目标价>\n例如：/palert <mint> 0.001\n方向自动判断：目标高于当前价 = 上涨提醒，低于 = 下跌提醒。",
        "palert_number": "❌ 目标价必须是数字。例如：/palert <mint> 0.001",
        "palert_set": "✅ 价格提醒已设置：{symbol} — 价格{direction} {target} 时我会通知你。（当前：{current}）",
        "direction_above": "涨到上方", "direction_below": "跌到下方",
        "palerts_title": "🎯 活跃价格提醒：",
        "palerts_empty": "🎯 你没有活跃的价格提醒。\n创建：/palert <mint> <目标价>",
        "palert_line": "• {symbol} — 价格{direction} {target} 时提醒",
        "palert_deleted": "✅ 价格提醒已删除。",
        "palert_delete_fail": "❌ 未找到该提醒（可能已触发或已删除）。",
        "price_alert_hit": "🎯 价格提醒 {symbol}：价格已{direction} {target} — 当前 {price}",
        "rug_on_msg": "🛡️ Rug 守卫已开启：如果你的持仓流动性崩盘，我会自动退出并通知你。（练习）",
        "rug_off_msg": "🛡️ Rug 守卫已关闭：流动性崩盘时我只会提醒，不自动退出。",
        "daily_on_msg": "🗞️ 每日报告已开启：我会在每晚德黑兰时间约 21:00 发送你的组合报告。",
        "daily_off_msg": "🗞️ 每日报告已关闭。",
        "rug_alert": "🚨🚨 Rug 提醒 {symbol}！流动性从 ${entry_liquidity:,.0f} 崩盘到 ${liquidity:,.0f}（下跌 {drop:.0f}%）。Rug 守卫已关闭，所以我没有自动退出——请你自己决定！",
        "rug_exit": "🛡️ Rug 守卫：由于流动性崩盘到 ${liquidity:,.0f}，我已自动平仓 {symbol}。盈亏 ${pnl:+,.2f} ({pct:+.1f}%) — 练习。",
        "feature_unavailable": "❌ 此功能尚未准备好——请在下次更新后再试。",
        "report_title": "🗞️ Memeify 每日报告 — {date}（德黑兰）",
        "report_equity": "🏦 总价值：${equity:,.2f}（现金 ${cash:,.2f} + 持仓 ${open_value:,.2f}）",
        "report_day_pnl": "📅 今日已平仓盈亏：${pnl:+,.2f} — {count} 笔交易（胜 {wins} / 负 {losses}）",
        "report_unrealised": "📈 持仓未实现盈亏：${value:+,.2f}",
        "report_open_title": "📌 当前持仓：",
        "report_open_line": "• {symbol} — ${size:.0f} @ 买入价 {entry}",
        "report_no_open": "📌 你没有持仓。",
        "report_league_title": "🏆 联赛表：",
        "report_itachi_title": "🦊 Itachi（Grok 练习机器人）：",
        "report_itachi_line": "• {name}：${balance:,.2f}（起始 ${start:,.2f}，{ret:+.1f}%）— 已平仓 {trades} 笔",
        "report_itachi_none": "• Itachi 数据不可用。",
        "weekly_title": "🏆 Memeify 每周联赛 — {date}（德黑兰）",
        "report_virtual": "⚠️ 一切都是虚拟资金——练习，不是真实交易。",
        "pnlcard_caption": "🖼️ {symbol} — 盈亏 ${pnl:+,.2f} ({pct:+.1f}%) · Memeify · 虚拟/模拟",
        "pnlcard_portfolio_caption": "🖼️ Memeify 虚拟组合 — 价值 ${equity:,.2f} ({ret:+.2f}%) · 虚拟/模拟",
        "pnlcard_none": "🖼️ 你还没有已平仓交易可制作盈亏卡片。先用 /buy 进行一笔练习买入！",
        "smart_admin_only": "🐋 此命令仅限管理员。",
        "smart_invalid": "❌ 钱包地址无效（必须是 32–44 个字符的 base58）。",
        "smart_added": "✅ 钱包已加入聪明钱观察名单（共 {count} 个）：\n{address}",
        "smart_exists": "ℹ️ 该钱包已在观察名单中。",
        "smart_removed": "✅ 钱包已从观察名单移除（剩余 {count} 个）：\n{address}",
        "smart_not_found": "❌ 该钱包不在观察名单中。",
        "smart_list_title": "🐋 聪明钱观察名单（{count} 个钱包）：",
        "smart_list_empty": "🐋 聪明钱观察名单为空——不会发出任何 RPC 调用。\n管理员可用 /smartadd <地址> 添加钱包。",
        "smart_add_usage": "🐋 添加聪明钱钱包（仅管理员）：\n/smartadd <Solana 钱包地址>",
        "smart_del_usage": "🐋 移除聪明钱钱包（仅管理员）：\n/smartdel <Solana 钱包地址>",
        "smart_cluster": "🐋🐋🐋 聪明钱集群提醒！{count} 个被观察钱包同时买入了 {symbol}：\n{wallets}",
        "smart_cluster_hint": "⚠️ 仅提醒——不会自动买入。请先用 /radar 自行检查。",
        "smart_hint": "管理员可用 /smartadd <地址> 添加钱包；当 3+ 个被观察钱包买入同一币时，我会发送集群提醒。",
        "event_unknown": "ℹ️ {symbol} 的事件 {kind}",
    },
}

for _lang, _entries in _EXTRA_TEXT.items():
    TEXT[_lang].update(_entries)

# Errors from paper.set_position_rules / orders.py (short Persian strings,
# same convention as the rest of _ERROR_PATTERNS).
_ERROR_PATTERNS.extend([
    (r"^حد ضرر باید بین .* باشد$", {
        "en": "Stop loss must be between -90% and -0.1%.",
        "ru": "Стоп-лосс должен быть от -90% до -0.1%.",
        "zh": "止损必须在 -90% 到 -0.1% 之间。"}),
    (r"^حد سود باید بین .* باشد$", {
        "en": "Take profit must be between +0.1% and +1000%.",
        "ru": "Тейк-профит должен быть от +0.1% до +1000%.",
        "zh": "止盈必须在 +0.1% 到 +1000% 之间。"}),
    (r"^تریلینگ باید بین .* باشد.*$", {
        "en": "Trailing stop must be between 0.1% and 50% (0 = off).",
        "ru": "Трейлинг должен быть от 0.1% до 50% (0 = выкл.).",
        "zh": "移动止损必须在 0.1% 到 50% 之间（0 = 关）。"}),
    (r"^سمت سفارش باید buy یا sell باشد$", {
        "en": "Order side must be buy or sell.",
        "ru": "Сторона ордера должна быть buy или sell.",
        "zh": "订单方向必须是 buy 或 sell。"}),
    (r"^قیمت تریگر باید بزرگ‌تر از صفر باشد$", {
        "en": "The trigger price must be greater than zero.",
        "ru": "Триггерная цена должна быть больше нуля.",
        "zh": "触发价必须大于零。"}),
    (r"^قیمت هدف باید بزرگ‌تر از صفر باشد$", {
        "en": "The target price must be greater than zero.",
        "ru": "Целевая цена должна быть больше нуля.",
        "zh": "目标价必须大于零。"}),
    (r"^جهت هشدار باید above یا below باشد$", {
        "en": "Alert direction must be above or below.",
        "ru": "Направление оповещения должно быть above или below.",
        "zh": "提醒方向必须是 above 或 below。"}),
    (r"^مدت اعتبار سفارش باید بزرگ‌تر از صفر باشد$", {
        "en": "Order lifetime must be greater than zero.",
        "ru": "Срок действия ордера должен быть больше нуля.",
        "zh": "订单有效期必须大于零。"}),
    (r"^حداکثر (.+?) سفارش محدود باز هم‌زمان می‌تونی داشته باشی$", {
        "en": "You can have at most {0} open limit orders at once.",
        "ru": "Одновременно может быть не более {0} открытых лимитных ордеров.",
        "zh": "同时最多只能有 {0} 个未成交限价单。"}),
    (r"^حداکثر (.+?) هشدار قیمت هم‌زمان می‌تونی داشته باشی$", {
        "en": "You can have at most {0} price alerts at once.",
        "ru": "Одновременно может быть не более {0} ценовых оповещений.",
        "zh": "同时最多只能有 {0} 个价格提醒。"}),
    (r"^این تنظیم وجود ندارد$", {
        "en": "That setting does not exist.",
        "ru": "Такой настройки нет.", "zh": "该设置不存在。"}),
    (r"^مقدار تنظیم باید true یا false باشد$", {
        "en": "Setting value must be true or false.",
        "ru": "Значение настройки должно быть true или false.",
        "zh": "设置值必须是 true 或 false。"}),
])

for _lang, _word in (("fa", "همه"), ("en", "all"), ("ru", "всё"), ("zh", "全部")):
    TEXT[_lang]["all_word"] = _word

# Smart-money auto-discovery strings (admin review UI; admin sees fa).
_DISCOVERY_TEXT = {
    "fa": {
        "disc_done": "🔎 کشف اسمارت‌مانی انجام شد: {pools} استخر بررسی شد، {new} کاندیدای تازه، {pending} در انتظار تأیید، {auto} تأیید خودکار.\nبررسی: /smartcandidates",
        "disc_skipped": "🔎 کشف اسمارت‌مانی فعلاً رد شد ({reason}) — نتیجه‌های قبلی سر جاشونن. بررسی: /smartcandidates",
        "disc_candidates_title": "🐋 کاندیداهای اسمارت‌مانی ({count} در انتظار تأیید):",
        "disc_candidates_empty": "🐋 کاندیدای در انتظاری نیست. با /smartdiscover کشف رو اجرا کن.",
        "disc_candidate_line": "• امتیاز {score}/100 — {address}\n  شواهد: {evidence}",
        "disc_evidence": "{symbol} (${volume:,.0f})",
        "disc_approve_btn": "✅ تأیید", "disc_reject_btn": "❌ رد",
        "disc_approved": "✅ کیف تأیید و به واچ‌لیست اضافه شد ({count} کیف):\n{address}",
        "disc_rejected": "❌ کاندیدا رد شد و دیگه پیشنهاد نمی‌شه:\n{address}",
        "disc_not_found": "❌ این کاندیدا پیدا نشد (شاید قبلاً بررسی شده).",
        "disc_new_notify": "🐋 {count} کاندیدای تازه‌ی اسمارت‌مانی پیدا شد — با /smartcandidates بررسی و تأیید/رد کن.",
        "disc_limits": "⚠️ محدودیت صادقانه: تریدهای GeckoTerminal نمونه‌ای و اخیرن، سود واقعی کیف بدون API کلیددار معلوم نیست؛ امتیاز فقط هیوریستیکه (خرید زودهنگامِ تکرارشونده روی کوین‌های برنده)، نه سود اثبات‌شده.",
        "disc_help": "🔎 کشف خودکار کیف (فقط ادمین): /smartdiscover اجرا · /smartcandidates بررسی کاندیداها",
    },
    "en": {
        "disc_done": "🔎 Smart-money discovery done: {pools} pools checked, {new} new candidates, {pending} pending approval, {auto} auto-approved.\nReview: /smartcandidates",
        "disc_skipped": "🔎 Smart-money discovery skipped for now ({reason}) — previous results are kept. Review: /smartcandidates",
        "disc_candidates_title": "🐋 Smart-money candidates ({count} pending approval):",
        "disc_candidates_empty": "🐋 No pending candidates. Run discovery with /smartdiscover.",
        "disc_candidate_line": "• Score {score}/100 — {address}\n  Evidence: {evidence}",
        "disc_evidence": "{symbol} (${volume:,.0f})",
        "disc_approve_btn": "✅ Approve", "disc_reject_btn": "❌ Reject",
        "disc_approved": "✅ Wallet approved and added to the watchlist ({count} wallets):\n{address}",
        "disc_rejected": "❌ Candidate rejected; it will not be suggested again:\n{address}",
        "disc_not_found": "❌ That candidate was not found (it may already have been reviewed).",
        "disc_new_notify": "🐋 {count} new smart-money candidate(s) found — review with /smartcandidates to approve/reject.",
        "disc_limits": "⚠️ Honest limits: GeckoTerminal trades are sampled/recent only, true wallet PnL is unknown without a keyed API; the score is a heuristic (repeat early buys on winner tokens), not proven profit.",
        "disc_help": "🔎 Auto wallet discovery (admin only): /smartdiscover run · /smartcandidates review candidates",
    },
    "ru": {
        "disc_done": "🔎 Поиск smart money завершён: проверено пулов: {pools}, новых кандидатов: {new}, ожидают одобрения: {pending}, автоодобрено: {auto}.\nПроверка: /smartcandidates",
        "disc_skipped": "🔎 Поиск smart money пока пропущен ({reason}) — прежние результаты сохранены. Проверка: /smartcandidates",
        "disc_candidates_title": "🐋 Кандидаты smart money ({count} ожидают одобрения):",
        "disc_candidates_empty": "🐋 Ожидающих кандидатов нет. Запустите поиск через /smartdiscover.",
        "disc_candidate_line": "• Оценка {score}/100 — {address}\n  Доказательства: {evidence}",
        "disc_evidence": "{symbol} (${volume:,.0f})",
        "disc_approve_btn": "✅ Одобрить", "disc_reject_btn": "❌ Отклонить",
        "disc_approved": "✅ Кошелёк одобрен и добавлен в список ({count} кошельков):\n{address}",
        "disc_rejected": "❌ Кандидат отклонён и больше предлагаться не будет:\n{address}",
        "disc_not_found": "❌ Кандидат не найден (возможно, уже рассмотрен).",
        "disc_new_notify": "🐋 Найдено новых кандидатов smart money: {count} — проверьте через /smartcandidates.",
        "disc_limits": "⚠️ Честные ограничения: сделки GeckoTerminal — только выборка недавних, истинная прибыль кошелька без API с ключом неизвестна; оценка — эвристика (повторные ранние покупки токенов-победителей), а не доказанная прибыль.",
        "disc_help": "🔎 Автопоиск кошельков (только админ): /smartdiscover запуск · /smartcandidates проверка кандидатов",
    },
    "zh": {
        "disc_done": "🔎 聪明钱发现完成：检查了 {pools} 个池子，{new} 个新候选，{pending} 个待批准，{auto} 个自动批准。\n查看：/smartcandidates",
        "disc_skipped": "🔎 聪明钱发现暂时跳过（{reason}）——之前的结果保留。查看：/smartcandidates",
        "disc_candidates_title": "🐋 聪明钱候选（{count} 个待批准）：",
        "disc_candidates_empty": "🐋 没有待批准的候选。用 /smartdiscover 运行发现。",
        "disc_candidate_line": "• 评分 {score}/100 — {address}\n  证据：{evidence}",
        "disc_evidence": "{symbol} (${volume:,.0f})",
        "disc_approve_btn": "✅ 批准", "disc_reject_btn": "❌ 拒绝",
        "disc_approved": "✅ 钱包已批准并加入观察名单（共 {count} 个）：\n{address}",
        "disc_rejected": "❌ 候选已拒绝，不会再被推荐：\n{address}",
        "disc_not_found": "❌ 未找到该候选（可能已被审核）。",
        "disc_new_notify": "🐋 发现 {count} 个新的聪明钱候选——用 /smartcandidates 审核批准/拒绝。",
        "disc_limits": "⚠️ 诚实说明：GeckoTerminal 交易只是抽样/近期数据，没有带密钥的 API 就无法知道钱包真实盈亏；评分只是启发式（在赢家代币上重复早期买入），不是已证明的利润。",
        "disc_help": "🔎 自动发现钱包（仅管理员）：/smartdiscover 运行 · /smartcandidates 审核候选",
    },
}
for _lang, _entries in _DISCOVERY_TEXT.items():
    TEXT[_lang].update(_entries)

# DexScreener enrichment in alerts (profile links / paid boost caution).
_ENRICH_TEXT = {
    "fa": {"alert_links": "🔗 لینک‌ها: {links}",
           "alert_boosted": "🚀 بوست پولی دارد (تبلیغ ≠ کیفیت)"},
    "en": {"alert_links": "🔗 Links: {links}",
           "alert_boosted": "🚀 Has a paid boost (advertising ≠ quality)"},
    "ru": {"alert_links": "🔗 Ссылки: {links}",
           "alert_boosted": "🚀 Есть платный буст (реклама ≠ качество)"},
    "zh": {"alert_links": "🔗 链接：{links}",
           "alert_boosted": "🚀 有付费推广（广告 ≠ 质量）"},
}
for _lang, _entries in _ENRICH_TEXT.items():
    TEXT[_lang].update(_entries)
