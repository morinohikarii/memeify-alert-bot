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
