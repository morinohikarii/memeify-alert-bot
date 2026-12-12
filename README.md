# Memeify Alert Bot 🤖

**Meme-coin alerts + paper trading for Telegram. Virtual money only — no wallet, no private keys, no real trades.**

Memeify watches Solana meme coins, scores them for rug risk, sends alerts, and lets every user practise trading with a virtual portfolio. It was built to test viral "AI trading bot" claims honestly: run the same design on play money first and see what actually happens before risking a single dollar.

![Memeify logo](assets/memeify-logo.png)

## Features

- **Scanner** — discovers new tokens via DexScreener profiles plus an on-chain pump.fun listener (public Solana RPC, no API keys).
- **Rug radar** — 0–100 safety score (mint/freeze authority, LP safety, holder concentration, insiders, liquidity, activity) with reasons, via RugCheck + on-chain data.
- **Filters** — liquidity, volume, market cap, top-holder %, insider count, mint/freeze revoked, LP safety. Passing filters means *safer*, not profitable.
- **Paper trading** — every Telegram user gets their own virtual portfolio (starts at $110). Manual `/buy` / `/sell`, virtual `/topup` with daily caps, automatic stop-loss −8%, take-profit +50%, max hold 60 minutes.
- **Smart-money alerts** — watch wallets you choose; get alerted when several of them buy the same token (off until you add wallets).
- **Paper league** — conservative / balanced / aggressive strategy profiles trade the same signals side by side.
- **Panel + Mini App** — a web dashboard and Telegram Mini App (live alerts, league, rug radar, watchlist, your portfolio) in `panel/`.
- **Chart page** — TradingView-style candlestick chart for meme coins (1m–1d, GeckoTerminal OHLCV + DexScreener meta) with an exchange-style paper order panel (buy/sell tabs, % buttons, position + PnL), plus a TradingView tab for major symbols (SOL/BTC/ETH/BNB).
- **Per-position rules + orders (v3)** — custom stop-loss / take-profit / trailing stop per position (`/rules`), virtual limit orders (`/limit`, `/limits`), one-shot price alerts (`/palert`, `/palerts`), and a rug guard that warns when an open position's liquidity collapses (auto-exit is opt-in).
- **Token page (v3)** — `/token?mint=...` with chart (MA7/MA25 + RSI), rug-radar breakdown, your position/trades, and market/limit order + price-alert forms.
- **Reports (v3)** — daily PnL report (`/report`, ~21:00 Tehran), Friday league card, and a PnL share-card photo (`/pnlcard`, pure-stdlib PNG, labelled virtual) — auto-sent to the user after every full position close (TP/SL/trailing/manual full sell/rug-guard exit/limit-sell fill); partial sells get no card.
- **Smart-money discovery (v3)** — admin-managed watchlist (`/smartadd` / `/smartdel` / `/smartlist`, cluster alert at ≥3 watched wallets) plus API auto-discovery of early buyers via GeckoTerminal (`/smartdiscover`, `/smartcandidates`; heuristic scores, manual approval by default).
- **DexScreener enrichment (v3)** — profile feeds as an extra discovery source; icon/description/socials in alerts and panel; profile = +3 radar, paid boost = −3 with a caution flag; trending-metas dashboard section.
- **4 languages** — فارسی / English / Русский / 中文, auto-detected from Telegram, switchable with `/language`.
- **Pure Python stdlib** — no pip installs, JSON storage, runs anywhere Python 3.10+ runs.

## Quick start

1. Create a bot with [@BotFather](https://t.me/BotFather) and copy the token.
2. Put the token in `token.txt` next to `bot.py` (see `token.txt.example`), `chmod 600 token.txt`. **Never commit or share this file.**
3. Set your Telegram user id as `admin_user_id` in `config.json`.
4. Run it:

```bash
python3 bot.py
```

Optional panel:

```bash
python3 panel/panel.py   # serves the dashboard + mini-app
```

To show the Panel & Mini App button inside the bot, put the panel's public
HTTPS URL in `panel_url` in `config.json` (empty = button hidden).

## Configuration

Everything lives in `config.json`: filters, paper rules (starting balance, trade size, stop-loss / take-profit / max hold), scanner intervals, pump.fun listener, smart-money watchlist, limit orders / price alerts / rug guard. No secrets in that file — the token stays in `token.txt`.

## Tests

```bash
python3 test_memeify.py
python3 test_pump_listener.py
python3 test_inventions.py
python3 test_manual.py
python3 test_chart.py
python3 test_i18n.py
python3 test_bonding.py
python3 test_orders.py
python3 test_bot_features.py
python3 test_panel_features.py
python3 test_dexextras.py
python3 test_dexpanel.py
```

Or all at once: `python3 -m unittest discover -p 'test_*.py'`

## Honest disclaimer

This is a practice and alerting tool, not financial advice and not a money printer. Meme coins are extremely risky; most go to zero. Paper results do not prove real-world profitability (no slippage, no MEV, no failed transactions). The viral posts that inspired this design made unverified profit claims — this bot exists so you can check such claims with play money instead of believing them.

## v3 — big update (12 December 2026)

Everything remains virtual/paper money; no real trades, wallet keys or signing.

- **Bonding-curve filter fix**: `pump_fun` market accepted, pool/bonding-curve accounts excluded from top-holder math, partial credit for unknown bonding-curve liquidity via the `totalMarketLiquidity` proxy (same $5,000 floor). Real whales, tiny explicit liquidity, live freeze/mint authority and `rugged` flags still fail.
- **Per-position SL/TP + trailing stop** (`/rules`, 🎯 button; defaults −8%/+50%), **virtual limit orders** (`/limit`, `/limits`; 24h TTL, max 10, balance checked at fill), **price alerts** (`/palert`, `/palerts`; one-shot, max 20), **rug guard** on open positions (liquidity −50% from entry or under $1,000 → urgent alert; auto-exit opt-in toggle, default alert-only).
- **Chart indicators** MA7/MA25 + RSI(14); **token page** `/token?mint=...` with radar breakdown, own position/trades, order panel, limit/alert forms and rules editor; mini-app lists open orders/alerts with cancel/delete.
- **Daily PnL report** (`/report`; ~21:00 Tehran to admin + opt-in users), **weekly league card** (Fridays ~20:00, admin), **PnL share card** (`/pnlcard`, pure-stdlib PNG, labelled virtual).
- **Smart-money**: manual admin watchlist (`/smartadd|smartdel|smartlist`, cluster alert at ≥3 watched wallets) plus **API auto-discovery** (`/smartdiscover`, `/smartcandidates`): early buyers of winner tokens from GeckoTerminal pool trades, scored by repeat early appearances, approve/reject by button; auto-approve only if `smart_money.auto_approve_top_n > 0` (default 0 = manual). Honest limit: GeckoTerminal trades are sampled/recent and true wallet PnL needs a keyed API — scores are heuristic, not proof of profit.
- **DexScreener enrichment**: profile feeds as an extra discovery source; icon/description/socials in alerts and panel; profile = +3 radar, paid boost = −3 plus a caution flag (promotion ≠ quality); trending-metas dashboard section; paid orders on the token page. All feeds cached 120s, fail-soft (60 req/min limit).

## Donate

If Memeify is useful to you:

- TRON (USDT-TRC20 / TRX): `TFpP1DWfTKLVjNRLkz8hQGaNUp7XRPuk9g`
- TON: `UQAvj384oQ59SNXKJcS204zKLzqle-n4W5sWbmZ7Ujsm1XC1`

## License

MIT — free to use, copy and modify.

---

# میمی‌فای آلرت 🤖

**هشدار میم‌کوین + ترید تمرینی در تلگرام. فقط پول مجازی — بدون کیف پول، بدون کلید خصوصی، بدون ترید واقعی.**

میمی‌فای میم‌کوین‌های سولانا را زیر نظر می‌گیرد، ریسک راگ بودنشان را امتیاز می‌دهد، هشدار می‌فرستد و به هر کاربر یک سبد مجازی برای تمرین ترید می‌دهد. برای تست صادقانه‌ی ادعاهای وایرال «بات ترید هوش مصنوعی» ساخته شد: همان طراحی را اول با پول بازی اجرا کن و ببین واقعاً چه می‌شود، قبل از اینکه یک دلار ریسک کنی.

## امکانات

- **اسکنر** — کشف توکن‌های تازه از DexScreener + شنونده‌ی آن‌چین pump.fun (RPC عمومی سولانا، بدون کلید API).
- **رادار راگ** — امتیاز امنیت ۰ تا ۱۰۰ (اختیار مینت/فریز، امنیت LP، تمرکز هولدرها، اینسایدرها، نقدینگی، فعالیت) همراه دلیل.
- **فیلترها** — نقدینگی، حجم، مارکت‌کپ، درصد هولدر بزرگ، اینسایدر، لغو مینت/فریز، امنیت LP. گذشتن از فیلتر یعنی *امن‌تر*، نه سودده.
- **ترید تمرینی** — هر کاربر سبد مجازی خودش را دارد (شروع ۱۱۰ دلار). خرید/فروش دستی با `/buy` و `/sell`، شارژ مجازی با سقف روزانه، حد ضرر ‎-۸٪، حد سود ‎+۵۰٪، حداکثر نگهداری ۶۰ دقیقه.
- **هشدار اسمارت‌مانی** — کیف‌پول‌هایی که خودت انتخاب می‌کنی زیر نظر گرفته می‌شوند؛ وقتی چندتایشان یک توکن را خریدند هشدار می‌گیری (تا وقتی کیف‌پول اضافه نکنی خاموش است).
- **لیگ تمرینی** — سه پروفایل محافظه‌کار / متعادل / تهاجمی با همان سیگنال‌ها کنار هم ترید می‌کنند.
- **پنل + مینی‌اپ** — داشبورد وب و مینی‌اپ تلگرام (هشدار زنده، لیگ، رادار راگ، واچ‌لیست، سبد تو) در پوشه‌ی `panel/`.
- **صفحه‌ی نمودار** — نمودار کندلی به سبک TradingView برای میم‌کوین‌ها (۱ دقیقه تا ۱ روز، داده‌ی GeckoTerminal + DexScreener) با پنل سفارش صرافی‌طور تمرینی (تب خرید/فروش، دکمه‌های درصدی، پوزیشن و سود/ضرر) و تب TradingView برای نمادهای اصلی (SOL/BTC/ETH/BNB).
- **حدها و سفارش‌ها (نسخه ۳)** — حد ضرر/حد سود/تریلینگ دلخواه هر پوزیشن (`/rules`)، سفارش محدود مجازی (`/limit`، `/limits`)، هشدار قیمت یک‌بارمصرف (`/palert`، `/palerts`) و نگهبان راگ روی پوزیشن باز (خروج خودکار فقط با فعال‌کردن دستی).
- **صفحه‌ی توکن (نسخه ۳)** — `/token?mint=...` با نمودار (MA7/MA25 + RSI)، جزئیات رادار راگ، پوزیشن و تریدهای خودت و فرم سفارش مارکت/لیمیت + هشدار قیمت.
- **گزارش‌ها (نسخه ۳)** — گزارش روزانه‌ی سود/زیان (`/report`، حدود ۲۱:۰۰ تهران)، کارت لیگ جمعه‌ها و کارت تصویری سود (`/pnlcard`).
- **کشف اسمارت‌مانی (نسخه ۳)** — واچ‌لیست دستی ادمین (`/smartadd` / `/smartdel` / `/smartlist`) + کشف خودکار خریداران زودهنگام از GeckoTerminal (`/smartdiscover`، `/smartcandidates`؛ امتیاز هیوریستیک، تأیید دستی پیش‌فرض).
- **غنی‌سازی DexScreener (نسخه ۳)** — فید پروفایل‌ها به‌عنوان منبع کشف اضافه؛ آیکون/توضیحات/لینک‌های اجتماعی در هشدار و پنل؛ پروفایل ‎+۳ رادار، بوست پولی ‎−۳ با پرچم احتیاط؛ بخش متاهای ترند در داشبورد.
- **۴ زبانه** — فارسی / English / Русский / 中文، تشخیص خودکار از تلگرام، تغییر با `/language`.
- **فقط پایتون استاندارد** — بدون نصب پکیج، ذخیره‌سازی JSON، روی هر جایی که پایتون ۳٫۱۰+ دارد اجرا می‌شود.

## شروع سریع

۱. با [@BotFather](https://t.me/BotFather) یک بات بساز و توکن را کپی کن.
۲. توکن را در فایل `token.txt` کنار `bot.py` بگذار (نمونه: `token.txt.example`) و `chmod 600 token.txt` بزن. **این فایل را هرگز کامیت یا به اشتراک نگذار.**
۳. آیدی عددی تلگرامت را در `config.json` به‌عنوان `admin_user_id` بگذار.
۴. اجرا کن: `python3 bot.py` — پنل اختیاری: `python3 panel/panel.py` (برای نمایش دکمه‌ی پنل داخل بات، آدرس عمومی HTTPS پنل را در `panel_url` در `config.json` بگذار؛ خالی = دکمه مخفی است).

## سلب مسئولیت صادقانه

این ابزار تمرین و هشدار است، نه مشاوره‌ی مالی و نه ماشین چاپ پول. میم‌کوین‌ها به‌شدت پرریسک‌اند و بیشترشان صفر می‌شوند. نتیجه‌ی تمرینی سوددهی واقعی را ثابت نمی‌کند. پست‌های وایرالی که الهام‌بخش این طراحی بودند ادعاهای سود تأییدنشده داشتند — این بات برای این است که چنین ادعاهایی را با پول بازی چک کنی، نه اینکه باورشان کنی.

## نسخه ۳ — آپدیت بزرگ (۱۲ دسامبر ۲۰۲۶)

همه‌چیز همچنان پول مجازی/تمرینی است؛ هیچ ترید واقعی، کلید کیف‌پول یا امضایی در کار نیست.

### فیکس فیلتر کوین‌های تازه‌ی pump.fun
مشکل فیلتر کوین‌های تازه‌ی bonding-curve رفع شد: بازار `pump_fun` پذیرفته می‌شود، حساب‌های استخر/باندینگ‌کر‌او از محاسبه‌ی بزرگ‌ترین هولدر کنار گذاشته می‌شوند، و برای نقدینگی نامشخص روی باندینگ‌کر‌او اعتبار جزئی با پروکسی `totalMarketLiquidity` داده می‌شود (همان حداقل ۵٬۰۰۰ دلار). کوین با نقدینگی واقعاً کم، نهنگ واقعی، اختیار فریز/مینت زنده یا پرچم `rugged` همچنان رد می‌شود.

### حدها، سفارش محدود، هشدار قیمت، نگهبان راگ (`orders.py`)
- حد ضرر/حد سود دلخواه هر پوزیشن + تریلینگ استاپ: `/rules <mint|نماد> [sl%] [tp%] [trailing%]` و دکمه‌ی «🎯 حدها» در سبد؛ پیش‌فرض ‎-۸٪/‎+۵۰٪.
- سفارش محدود مجازی: `/limit buy <mint> <usd> <قیمت>` و `/limit sell <mint|نماد> <usd|all> <قیمت>`؛ `/limits` برای دیدن/لغو. اعتبار پیش‌فرض ۲۴ ساعت، حداکثر ۱۰ سفارش باز. موجودی رزرو نمی‌شود و هنگام اجرا چک می‌شود.
- هشدار قیمت: `/palert <mint> <قیمت>` (جهت خودکار)، `/palerts` برای حذف؛ یک‌بارمصرف، حداکثر ۲۰.
- نگهبان راگ روی پوزیشن‌های باز: افت نقدینگی ≥۵۰٪ از لحظه‌ی ورود یا زیر ۱٬۰۰۰ دلار → هشدار فوری؛ خروج خودکار فقط با دکمه‌ی «🛡️ نگهبان راگ» (پیش‌فرض خاموش = فقط هشدار). تنظیمات در `config.json → rug_guard`.

### نمودار و صفحه‌ی توکن (پنل)
- اندیکاتور MA7/MA25 و RSI(14) روی نمودار میم‌ها (قابل روشن/خاموش).
- صفحه‌ی `/token?mint=...`: نمودار + امتیاز رادار با جزئیات + پوزیشن و تریدهای خودت + خرید/فروش + سفارش محدود + هشدار قیمت + ویرایش حدها.
- پنل سفارش چارت/توکن: حالت مارکت/لیمیت، حدهای پیشرفته، فرم هشدار قیمت. مینی‌اپ سفارش‌ها و هشدارهای باز را با دکمه‌ی لغو/حذف نشان می‌دهد.

### گزارش، لیگ هفتگی، کارت سود
- `/report` گزارش سود و زیان (ادمین: + لیگ و ایتاچی اگر فایل‌هایش خوانا باشند)؛ گزارش روزانه ساعت ~۲۱:۰۰ تهران برای ادمین و کاربرانِ opt-in؛ کارت لیگ جمعه‌ها ~۲۰:۰۰ برای ادمین.
- `/pnlcard` و دکمه‌ی «🖼️ کارت سود»: تصویر PNG آخرین ترید/سبد به سبک میمی‌فای، با برچسب مجازی.

### اسمارت‌مانی: دستی + کشف خودکار با API
- دستی (ادمین): `/smartadd <آدرس>`، `/smartdel`، `/smartlist`؛ هشدار وقتی ≥۳ کیف‌پول تحت نظر یک کوین را بخرند. واچ‌لیست خالی = صفر کال RPC.
- کشف خودکار: `/smartdiscover` و `/smartcandidates` (ادمین). از تریدهای استخر در GeckoTerminal خریداران زودهنگام توکن‌های برنده استخراج و بر اساس تکرار حضور زودهنگام در چند برنده امتیازدهی می‌شوند؛ تأیید/رد با دکمه. تأیید خودکار فقط اگر `smart_money.auto_approve_top_n` در کانفیگ > ۰ شود (پیش‌فرض ۰ = دستی).
- ⚠️ محدودیت صادقانه: تریدهای GeckoTerminal نمونه‌ای و اخیرند و بدون API کلیددار (Birdeye/Helius) سود واقعی کیف‌پول قابل محاسبه نیست؛ امتیازها هیوریستیک‌اند، نه مدرک سوددهی.

### غنی‌سازی DexScreener
- کشف اضافه از `token-profiles/latest` و `recent-updates` (فقط سولانا)؛ آیکون/توضیحات/لینک‌های اجتماعی در هشدار و پنل.
- داشتن پروفایل DexScreener ‏+۳ امتیاز رادار؛ بوست پولی ‏−۳ و پرچم احتیاط «🚀 بوست پولی دارد — تبلیغ ≠ کیفیت» (تبلیغ نشانه‌ی کیفیت نیست).
- بخش «🔥 متاهای ترند» در داشبورد و سفارش‌های پولی توکن در صفحه‌ی توکن. همه‌ی فیدها کش ۱۲۰ ثانیه‌ای و fail-soft دارند (محدودیت ۶۰ درخواست/دقیقه).

## دونیت

- ترون (USDT-TRC20 / TRX): ‏`TFpP1DWfTKLVjNRLkz8hQGaNUp7XRPuk9g`
- تون: ‏`UQAvj384oQ59SNXKJcS204zKLzqle-n4W5sWbmZ7Ujsm1XC1`

## لایسنس

MIT — استفاده، کپی و تغییر آزاد است.

## Dual instance (12 December 2026)

The same code can run under two bot handles (primary + secondary), each in its own directory with its own `token.txt`, `config.json` and `data/state.json` — state is never shared. One panel serves both: set `"extra_instances": [{"name": "secondary", "dir": "../meme-alert-bot-2"}]` in the primary config; mini-app initData is validated against every instance token and trades/portfolios route to the matched instance's state. The secondary sets `"notify_admin": false` so admin broadcast alerts, the daily report and the weekly league card come only from the primary, while secondary users still get their own alerts.
