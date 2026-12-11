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

Everything lives in `config.json`: filters, paper rules (starting balance, trade size, stop-loss / take-profit / max hold), scanner intervals, pump.fun listener, smart-money watchlist. No secrets in that file — the token stays in `token.txt`.

## Tests

```bash
python3 test_memeify.py
python3 test_pump_listener.py
python3 test_inventions.py
python3 test_manual.py
python3 test_chart.py
python3 test_i18n.py
```

## Honest disclaimer

This is a practice and alerting tool, not financial advice and not a money printer. Meme coins are extremely risky; most go to zero. Paper results do not prove real-world profitability (no slippage, no MEV, no failed transactions). The viral posts that inspired this design made unverified profit claims — this bot exists so you can check such claims with play money instead of believing them.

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
- **۴ زبانه** — فارسی / English / Русский / 中文، تشخیص خودکار از تلگرام، تغییر با `/language`.
- **فقط پایتون استاندارد** — بدون نصب پکیج، ذخیره‌سازی JSON، روی هر جایی که پایتون ۳٫۱۰+ دارد اجرا می‌شود.

## شروع سریع

۱. با [@BotFather](https://t.me/BotFather) یک بات بساز و توکن را کپی کن.
۲. توکن را در فایل `token.txt` کنار `bot.py` بگذار (نمونه: `token.txt.example`) و `chmod 600 token.txt` بزن. **این فایل را هرگز کامیت یا به اشتراک نگذار.**
۳. آیدی عددی تلگرامت را در `config.json` به‌عنوان `admin_user_id` بگذار.
۴. اجرا کن: `python3 bot.py` — پنل اختیاری: `python3 panel/panel.py` (برای نمایش دکمه‌ی پنل داخل بات، آدرس عمومی HTTPS پنل را در `panel_url` در `config.json` بگذار؛ خالی = دکمه مخفی است).

## سلب مسئولیت صادقانه

این ابزار تمرین و هشدار است، نه مشاوره‌ی مالی و نه ماشین چاپ پول. میم‌کوین‌ها به‌شدت پرریسک‌اند و بیشترشان صفر می‌شوند. نتیجه‌ی تمرینی سوددهی واقعی را ثابت نمی‌کند. پست‌های وایرالی که الهام‌بخش این طراحی بودند ادعاهای سود تأییدنشده داشتند — این بات برای این است که چنین ادعاهایی را با پول بازی چک کنی، نه اینکه باورشان کنی.

## دونیت

- ترون (USDT-TRC20 / TRX): ‏`TFpP1DWfTKLVjNRLkz8hQGaNUp7XRPuk9g`
- تون: ‏`UQAvj384oQ59SNXKJcS204zKLzqle-n4W5sWbmZ7Ujsm1XC1`

## لایسنس

MIT — استفاده، کپی و تغییر آزاد است.
