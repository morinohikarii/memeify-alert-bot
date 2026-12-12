# Memeify — ربات هشدار و تمرین ترید میم‌کوین (سولانا)

**نسخه ۱ — فقط هشدار و پیپرتریدینگ (تمرینی). هیچ پول واقعی‌ای در کار نیست.**

> ⚠️ **هشدار صادقانه:** پست‌های وایرال X ادعا می‌کنند «Grok Bot» با ۵ ریپوی رایگان، ۱۱۰ دلار را در ۱۲ ساعت به ۳٬۴۹۷ دلار رسانده است. این ادعاها **تأیید نشده‌اند** — در همان پست‌ها اعداد ویدیو با متن نمی‌خواند و نویسنده خودش می‌گوید «می‌خواهم امتحانش کنم». این ربات چیزی را تضمین نمی‌کند. هدفش این است که **بدون ریسک پول واقعی** ببینی چنین سیستمی در عمل چه می‌کند. بیشتر میم‌کوین‌ها به صفر می‌رسند.

## این ربات چه می‌کند

1. **اسکنر:** کوین‌های تازه‌ی سولانا را پیدا می‌کند (از DexScreener **و** از آن‌چین pump.fun — نسخه ۲).
2. **فیلتر امنیتی:** فقط کوین‌هایی که همه‌ی فیلترها را پاس کنند هشدار می‌گیرند.
3. **پیپرتریدینگ:** با موجودی مجازی ۱۱۰ دلار، خرید تمرینی ثبت می‌کند؛ فروش با حد ضرر ‎−۸٪، حد سود ‎+۵۰٪ یا حداکثر ۶۰ دقیقه نگهداری.
4. **ربات تلگرام:** هشدارها، سبد مجازی، تریدها و آمار — همه به فارسی.

## نسخه ۲ — شنونده‌ی آن‌چین pump.fun

علاوه بر DexScreener، ربات حالا مستقیم از Solana RPC گوش می‌دهد: هر چند ثانیه
امضاهای تازه‌ی برنامه‌ی pump.fun (`6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P`)
را می‌گیرد، تراکنش را می‌خواند و دنبال دستور ساخت توکن (`create` یا
`create_v2`) می‌گردد. مینت جدید از همان دستور درمی‌آید و بعد دقیقاً همان
مسیر همیشگی را می‌رود: قیمت و نقدینگی از DexScreener، گزارش امنیتی از
RugCheck، هر ۷ فیلتر، بعد هشدار و خرید تمرینی. اگر RPC خراب شود، اسکنر
بدون وقفه فقط با DexScreener ادامه می‌دهد (فالبک).

**تأیید زنده (۱۰ دسامبر ۲۰۲۶، سرور SG):** شنونده در تست زنده دو ساخت واقعی
پیدا کرد — MIRA (`ChEdY5HPAxp3aGZtP8593mou5h9JoPZXueSNGUeKpump`، دستور
`create_v2`) و BYOR (`JBvZe8FNTr4xpvP6zHdEmDzKBzRFjiSi3HZsDSb2pump`). میرا
از فیلترها رد شد (بزرگ‌ترین هولدر ۷۴٪، بالای سقف ۲۰٪) و خرید تمرینی برایش
ثبت نشد — یعنی فیلتر دارد کارش را می‌کند. میرا همان دقایق بعد ‎~۹۸٪
ریخت (مارکت‌کپ ۱۸۸ دلار → ۳ دلار).

**محدودیت‌های صادقانه:**
- برنامه‌ی pump.fun حدود ۲۵ تراکنش در ثانیه دارد و ساخت توکن فقط حدود
  ‎۰٫۵–۱٪ آن‌هاست. شنونده در هر چرخه حداکثر ۳۰ تراکنش می‌خواند (قابل‌تنظیم)،
  پس فقط **بخشی** از ساخت‌ها را می‌بیند — نه همه را. DexScreener هنوز
  منبع اصلی کشف است؛ شنونده یک منبع اضافه برای زودتر دیدن است.
- پولینگ است، نه وب‌سوکت: کوین حداکثر یک چرخه‌ی اسکن بعد از ساختش
  دیده می‌شود (پیش‌فرض ۶۰ ثانیه در ربات؛ در حالت مستقل هر ۱۵ ثانیه).
- تراکنش‌های pump.fun در دو قالب باینری می‌آیند (استاندارد و «v1» ستونی
  با بایت اول `0x81`)؛ هر دو را می‌خوانیم. دستور ساخت به‌صورت CPI
  (دستور داخلی) دیده نمی‌شود — فقط دستور سطح بالا.
- ساخت ناموفق هم ممکن است مینت را گزارش کند؛ چون آن توکن روی
  DexScreener جفت ندارد، فیلتر ردش می‌کند.

تنظیمات (`config.json` → `pump_listener`): `enabled` (روشن/خاموش)،
`poll_seconds` (فاصله‌ی پول در حالت مستقل، پیش‌فرض ۱۵)،
`max_signatures_per_poll` (حداکثر امضا در هر پول، پیش‌فرض ۱۰۰)،
`max_tx_per_poll` (حداکثر تراکنش خوانده‌شده در هر پول، پیش‌فرض ۳۰).

اجرا به‌صورت مستقل (فقط شنیدن و چاپ، بدون ترید):

```bash
python3 pump_listener.py --once        # یک پول
python3 pump_listener.py --watch 15    # هر ۱۵ ثانیه، تا Ctrl+C
```

## راه‌اندازی

```bash
cd ~/workspace/meme-alert-bot
python3 test_memeify.py        # تست‌ها (بدون اینترنت هم پاس می‌شوند)
python3 paper.py --dry-run     # یک چرخه‌ی زنده: اسکن + فیلتر + ترید تمرینی
python3 paper.py --stats       # سبد مجازی و آمار
python3 paper.py --reset       # پاک‌کردن وضعیت تمرینی
```

### ربات تلگرام

1. در تلگرام به **@BotFather** برو و `/newbot` را بزن؛ یک ربات بساز.
2. توکن را بگیر و توی فایل `token.txt` (کنار `bot.py`) بذار — فقط یک خط:
   ```bash
   printf '123456:ABC...' > token.txt
   chmod 600 token.txt
   ```
   ⚠️ توکن را **هرگز** در چت، گیت یا `config.json` نذار.
3. اجرا:
   ```bash
   python3 bot.py
   ```
   اگر `token.txt` نباشد، ربات با پیام واضح اجرا نمی‌شود (عمداً).

### دستورهای تلگرام

| دستور | کار |
|---|---|
| `/start` | خوش‌آمد + دکمه‌های شیشه‌ای |
| `/portfolio` | موجودی مجازی خودت، پوزیشن‌های باز، آمار |
| `/trades` / `/mytrades` | آخرین تریدهای تمرینی خودت |
| `/buy <mint> [مبلغ $]` | خرید دستی تمرینی (پیش‌فرض ۱۰ دلار، حداقل ۱، حداکثر ۱٬۰۰۰) |
| `/sell <mint یا نماد> [مبلغ $ \| all]` | فروش دستی کامل یا جزئی |
| `/topup [مبلغ $]` | شارژ پول مجازی (پیش‌فرض ۱۰۰ دلار) |
| `/alerts on` / `/alerts off` | روشن/خاموش‌کردن هشدارها |
| `/filters` | تنظیمات فعلی فیلترها |
| `/watch` | واچ‌لیست اسمارت‌مانی |

## ترید دستی و شارژ مجازی (۱۱ دسامبر ۲۰۲۶)

هر کاربر تلگرام سبد مجازی **جدا**ی خودش را دارد (شروع ۱۱۰ دلار).
سبد قبلیِ سراسری به موری منتقل شد (`users/0`) و تاریخچه‌اش
(موجودی، تریدها) حفظ شده؛ لیگ استراتژی‌ها دست نخورده و ترید دستی
روی آن‌ها اثری ندارد. خرید دستی با قیمت زنده‌ی DexScreener انجام
می‌شود و پوزیشن‌های دستی دقیقاً با همان قوانین خودکار بسته می‌شوند
(حد ضرر ۸٪، حد سود ۵۰٪، حداکثر ۶۰ دقیقه) و هر وقت بخواهی می‌توانی
دستی بفروشی. شارژ مجازی: حداکثر ۱۰۰ دلار در هر بار، ۱۰۰ دلار در روز،
سقف موجودی ۱٬۰۰۰ دلار. در مینی‌اپ (`/app`) بخش «سبد من» همین کارها
را با دکمه می‌کند (خرید از روی هشدارها و واچ‌لیست، فروش، شارژ).
اندپوینت‌ها: `GET /api/me` و `POST /api/buy|sell|topup` — همه فقط با
initData معتبر تلگرام (بدون آن ۴۰۱). همه‌چیز پول مجازی است؛ هیچ مسیر
پول واقعی، کیف‌پول یا کلیدی در کار نیست.

## فیلترها (config.json → filters)

برگرفته از ۴ فیلتر پست وایرال، با این تفاوت که هر چیزی که منبع رایگان ندارد صادقانه برچسب خورده:

| فیلتر | پیش‌فرض | منبع واقعی |
|---|---|---|
| لغو mint authority | روشن | RugCheck: `mintAuthority == null` |
| لغو freeze authority | روشن | RugCheck: `freezeAuthority == null` |
| امنیت LP | روشن | RugCheck: قفل LP یا بازار pump.fun AMM (منحنی پیوندی — LP قابل‌برداشت ندارد) |
| تمرکز / جایگزین «باندل و اسنایپر < ۲۰٪» | سهم بزرگ‌ترین هولدر ≤ ۲۰٪، اینسایدر ۰ | RugCheck: `topHolders[0].pct` و `graphInsidersDetected`. ⚠️ **نسبت واقعی اسنایپر را هیچ منبع رایگانی نمی‌دهد**؛ این نزدیک‌ترین جایگزین قابل‌راستی‌آزمایی است. |
| حجم واقعی ۵ دقیقه | ≥ ۱٬۰۰۰ دلار و ≥ ۱۰ خرید | DexScreener: `volume.m5` و `txns.m5.buys` |
| نگهبان اندازه | نقدینگی ≥ ۵٬۰۰۰ دلار، مارکت‌کپ ≤ ۵۰۰٬۰۰۰ دلار | DexScreener |
| اسمارت‌مانی | **خاموش** (`min_smart_wallets = 0`) | Solana RPC (publicnode): بررسی تراکنش‌های اخیر کیف‌های واچ‌لیست. وقتی واچ‌لیست خالی است این فیلتر خاموش می‌ماند. |

کوین فقط وقتی هشدار می‌گیرد که **همه‌ی** فیلترهای روشن را پاس کند. اگر داده‌ای نرسد، فیلتر **fail-closed** است: یعنی رد می‌شود، نه قبول. هیچ داده‌ای ساخته نمی‌شود.

## واچ‌لیست اسمارت‌مانی

`config.json` → `smart_money_watchlist`: لیست آدرس کیف‌پول‌ها (مثلاً کیف‌هایی که از GMGN پیدا می‌کنی). بعد `filters.min_smart_wallets` را روی ۳ بگذار. ربات با Solana RPC بررسی می‌کند آیا این کیف‌ها اخیراً آن توکن را خریده‌اند یا نه. تا وقتی لیست خالی است، این فیلتر خاموش است و بقیه‌ی ربات کامل کار می‌کند.

## قوانین پیپرتریدینگ (config.json → paper)

| تنظیم | پیش‌فرض |
|---|---|
| موجودی شروع مجازی | ۱۱۰ دلار |
| اندازه‌ی هر ترید | ۱۰ دلار |
| حداکثر پوزیشن باز | ۳ |
| حد ضرر | ‎−۸٪ |
| حد سود | ‎+۵۰٪ |
| حداکثر نگهداری | ۶۰ دقیقه |

هر ترید با قیمت ورود/خروج، سود/زیان و دلیل فروش در `data/state.json` ثبت می‌شود. آمار: بازده کل، وین‌ریت، تعداد ترید، بهترین/بدترین ترید.

## منابع داده — چه چیزی واقعاً کار می‌کند (تست‌شده ۱۰ دسامبر ۲۰۲۶ از این ماشین)

| منبع | وضعیت | برای چه کاری |
|---|---|---|
| DexScreener API (`api.dexscreener.com`) | ✅ 200 | کشف کوین‌های جدید + قیمت، نقدینگی، حجم و تراکنش m5، مارکت‌کپ |
| RugCheck API (`api.rugcheck.xyz/v1`) | ✅ 200 | گزارش امنیتی توکن |
| Solana RPC (`solana-rpc.publicnode.com`) | ✅ 200 | `getSlot` و `getSignaturesForAddress` (واچ‌لیست) |
| pump.fun frontend API | ❌ 530 / Cloudflare 1016 | از این ماشین مسدود است — استفاده نمی‌شود |
| GMGN API | ❌ 403 / Cloudflare | از این ماشین مسدود است — استفاده نمی‌شود |
| `api.mainnet-beta.solana.com` | ❌ اتصال برقرار نمی‌شود | به‌جایش publicnode استفاده می‌شود |

نکته: فید کشف کوین‌ها «آخرین پروفایل‌های توکن» DexScreener است — یعنی کوین‌هایی که پروفایل خریده‌اند (زیرمجموعه‌ای از همه‌ی کوین‌های تازه). اگر روزی API مستقیم pump.fun از شبکه‌ی تو در دسترس شد، می‌توان آن را به‌عنوان منبع کشف اضافه کرد.

## نتیجه‌ی تست زنده (۱۰ دسامبر ۲۰۲۶، اولین `--dry-run`)

- ۱۰ کوین تازه بررسی شد؛ ۳ تا همه‌ی فیلترها را پاس کردند (BASKO، FREEMAP، Caesar).
- هر ۳ خرید تمرینی ۱۰ دلاری ثبت شد؛ **۲ تا همان چند ثانیه‌ی بعد با حد ضرر فروخته شدند** (BASKO ‎−۵۸٫۷٪، Caesar ‎−۳۲٫۶٪ — قیمت از حد ضرر هم پایین‌تر پرید، مثل بازار واقعی میم‌کوین‌ها).
- موجودی مجازی: ۱۱۰ → ۱۰۰٫۸۷ دلار (‎−۸٫۳٪ در یک چرخه). **فیلتر پاس‌کردن یعنی «امن‌تر»، نه یعنی «سودده».**

## فایل‌ها

```
config.json        تنظیمات (فیلترها، پیپرتریدینگ، واچ‌لیست، شنونده‌ی pump)
scanner.py         منابع داده + موتور فیلتر
pump_listener.py   شنونده‌ی آن‌چین pump.fun — نسخه ۲ (پول getSignaturesForAddress + خواندن تراکنش base64، دو قالب استاندارد و v1)
rug_radar.py       رادار راگ — امتیاز امنیت ۰ تا ۱۰۰ برای هر مینت (نسخه ۲)
smart_money.py     هشدار کپی‌ترید اسمارت‌مانی — واچ‌لیست کیف‌پول‌ها (نسخه ۲)
paper.py           موتور پیپرتریدینگ + لیگ استراتژی‌ها + CLI (--dry-run / --stats / --reset / --league)
bot.py             ربات تلگرام (long polling، فارسی)
storage.py         ذخیره‌ی JSON (data/state.json)
test_memeify.py    تست‌های نسخه ۱ (۲۱ تست — بدون اینترنت پاس می‌شوند)
test_pump_listener.py  تست‌های نسخه ۲ (۲۵ تست — بدون اینترنت پاس می‌شوند)
test_inventions.py تست‌های سه اختراع تازه (۲۵ تست — بدون اینترنت پاس می‌شوند)
fixtures/          پاسخ‌های واقعی API + تراکنش‌های واقعی Solana که تست‌ها با آن‌ها کار می‌کنند
token.txt.example  جای توکن (فایل واقعی token.txt را خودت بساز)
```

## نسخه ۲ — سه اختراع تازه (۱۰ دسامبر ۲۰۲۶)

### ۱. هشدار کپی‌ترید اسمارت‌مانی (`smart_money.py`)

واچ‌لیست کیف‌پول‌ها را با RPC سولانا دنبال می‌کند: برای هر کیف، امضاهای
تازه را می‌گیرد و از `meta` تراکنش (pre/post token balances) می‌فهمد
کدام توکن را خریده است — خرید تازه (قبلاً نداشته) یا افزایش پوزیشن
(رشد حداقل ۱۰٪؛ تغییرهای کوچک مثل ‎+۰٫۰۸٪ USDC نویز حساب می‌شوند و
نادیده گرفته می‌شوند). هشدار شامل اسم، قیمت، نقدینگی و امتیاز رادار
راگ است. **فقط هشدار است — هیچ خرید خودکاری انجام نمی‌شود.**

- واچ‌لیست **به‌صورت پیش‌فرض خالی است** (`smart_money_watchlist: []`) و تا وقتی موری آدرس کیف‌پول ندهد، این قابلیت **کاملاً خاموش است و هیچ تماسی با RPC نمی‌گیرد**.
- فعال‌کردن: آدرس‌ها را در `smart_money_watchlist` بگذار (در `config.json` بخش `smart_money` هم `poll_seconds` و `max_signatures` و `max_tx_per_poll` قابل‌تنظیم‌اند).
- **محدودیت‌های صادقانه:** پولینگ است، نه وب‌سوکت — تریدهای سریعی که بین دو نظرسنجی باز و بسته شوند دیده نمی‌شوند؛ RPC فقط «چه اتفاقی افتاد» را نشان می‌دهد، نه نیت را (خرید می‌تواند لیکوئیدیتی، ربات یا ایردراپ غبار باشد)؛ RPC عمومی گاهی قطع می‌شود (در تست زنده چند بار `RemoteDisconnected` دیدیم) — ربات با retry و backoff ادامه می‌دهد و کیف خراب را رد می‌کند، نه اینکه کل چرخه را بکشد.
- **تأیید زنده:** کیف تستی (سازنده‌ی MDAQ) در تراکنش واقعی `2J1uNTtD…` مقدار ‎۹۷٬۵۴۵٬۴۵۴ توکن MDAQ خریده بود — تشخیص درست کار کرد. در نظرسنجی زنده‌ی همان کیف، ۱۰ امضای اخیر خرید تازه‌ای نداشت (۰ هشدار) و یک خطای گذرای RPC بدون کرش ثبت شد.

### ۲. رادار راگ (`rug_radar.py`)

برای هر مینت، از همان داده‌هایی که ربات قبلاً می‌گرفت (RugCheck +
DexScreener) امتیاز امنیت ۰ تا ۱۰۰ می‌سازد:

| مؤلفه | امتیاز | توضیح |
|---|---|---|
| لغو mint authority | ۲۰ | فعال = ۰ |
| لغو freeze authority | ۱۵ | فعال = ۰ |
| امنیت LP | ۲۰ | قفل‌شده ۲۰، باندینگ‌کرو pump.fun ‏۱۲، بدون قفل ۰ |
| تمرکز مالکیت | ۱۵ | بزرگ‌ترین هولدر **غیر از استخر**؛ ≤۵٪ ‏۱۵ تا >۳۵٪ ‏۰ |
| اینسایدرها | ۱۰ | ۰ اینسایدر ۱۰، بیشتر = کمتر |
| نقدینگی | ۱۰ | ≥۵۰هزار دلار ۱۰؛ باندینگ‌کرو (بدون عدد USD) ‏۵ |
| فعالیت ۵ دقیقه | ۱۰ | حجم و خریدهای ۵ دقیقه‌ای |

باندها: **۸۰+ نسبتاً امن 🟢 | ۵۰–۷۹ احتیاط 🟡 | زیر ۵۰ خطرناک 🔴**.
نکته‌ی مهم: در pump.fun خودِ باندینگ‌کرو بیشتر عرضه را دارد، پس
بزرگ‌ترین هولدر معمولاً استخر است، نه آدم — هولدرهایی که آدرس یا
مالکشان با `liquidityA/B` مارکت یکی است از محاسبه‌ی تمرکز حذف
می‌شوند (در خروجی گفته می‌شود چند حساب حذف شده).

- دستور تلگرام: `/radar <mint>` — امتیاز هر کوینی را در لحظه می‌دهد.
- در هشدارهای اسکنر هم امتیاز رادار نوشته می‌شود.
- CLI: `python3 rug_radar.py <mint> [mint ...]`
- **تأیید زنده (۱۰ دسامبر ۲۰۲۶):** ‏FREEMAP ‏۸۷، ‏MDAQ ‏۸۴ (چند دقیقه بعد با افت حجم ۵ دقیقه‌ای ۸۰)، ‏NOVA ‏۸۷، ‏TAILWATCH ‏۸۳. امتیاز بالا یعنی «مشکلی پیدا نشد»، نه «سود می‌کنه».

### ۳. لیگ پیپرتریدینگ (`paper.py` — کلاس `League`)

سبد دستی خود موری **به‌علاوه‌ی سه استراتژی داخلی** که همان سیگنال‌های
اسکنر را با قوانین متفاوت ترید می‌کنند — پس جدول، سبک‌های ریسک را با
هم مقایسه می‌کند، نه کوین‌های متفاوت را:

| شرکت‌کننده | هر ترید | حد ضرر | حد سود | حداکثر نگهداری | هم‌زمان |
|---|---|---|---|---|---|
| 👤 موری (تو) | ۱۰ دلار | ‎−۸٪ | ‎+۵۰٪ | ۶۰ دقیقه | ۳ |
| 🛡️ محافظه‌کار | ۵ دلار | ‎−۵٪ | ‎+۲۵٪ | ۳۰ دقیقه | ۲ |
| ⚖️ متعادل | ۱۰ دلار | ‎−۸٪ | ‎+۵۰٪ | ۶۰ دقیقه | ۳ |
| 🔥 پرریسک | ۲۰ دلار | ‎−۱۵٪ | ‎+۱۰۰٪ | ۱۲۰ دقیقه | ۴ |

- دستور تلگرام: `/league` جدول را نشان می‌دهد؛ `/league reset` استراتژی‌ها را برای هفته‌ی تازه ریست می‌کند (**سبد خود موری دست نمی‌خورد**؛ آن با `paper.py --reset` ریست می‌شود).
- CLI: `python3 paper.py --league` و `python3 paper.py --league-reset`.
- کاملاً قطعی است (هیچ تصادفی نیست)؛ همه دقیقاً همان سیگنال‌ها و همان قیمت‌ها را می‌بینند.
- **شبیه‌سازی یک هفته (سیگنال‌های واقعی اسکن زنده، قیمت‌ها شبیه‌سازی‌شده با seed ثابت):** در هفته‌ی شبیه‌سازی‌شده همه کمی ضرر کردند (محافظه‌کار ‎−۰٫۰۸٪، موری ‎−۰٫۱۷٪، پرریسک ‎−۰٫۴۰٪) — چون حداکثر نگهداری کوتاه است، پوزیشن‌ها معمولاً قبل از پامپ‌های بزرگ بسته می‌شوند. این نتیجه‌ی شبیه‌سازی است، نه پیش‌بینی.

### ⚠️ یافته‌ی مهم درباره‌ی فیلترهای نسخه ۱ (رفع نشده)

توکن زنده‌ی MDAQ در اسکن واقعی **فیلترهای نسخه ۱ را رد نمی‌کند**، با اینکه
رادار به آن ۸۴ می‌دهد — سه دلیل:

1. RugCheck مارکتش را `pump_fun` گزارش می‌کند، نه `pump_fun_amm` — و فیلتر `lp_safe` فقط دومی را می‌شناسد.
2. بزرگ‌ترین هولدر ۸۳٫۹٪ است (خودِ باندینگ‌کرو) — فیلتر تمرکز نسخه ۱ حساب استخر را حذف نمی‌کند (رادار می‌کند).
3. نقدینگی USD برای جفت‌های pump.fun مقدار `None` دارد — فیلتر `size_guard` روی داده‌ی خالی رد می‌کند.

یعنی اسکنر نسخه ۱ عملاً کوین‌های تازه‌ی باندینگ‌کرو — دقیقاً همان‌هایی که
برایش ساخته شده — را رد می‌کند. رفع آن (پذیرش `pump_fun`، حذف حساب
استخر، امتیاز جزئی برای باندینگ‌کرو) **عمداً انجام نشده** چون هم‌زمان
روی `scanner.py` کار دیگری در جریان بود؛ تصمیمش با موری/ایجنت اصلی است.


## نسخه ۳ — هشت قابلیت تازه (۱۲ دسامبر ۲۰۲۶)

همه با پول مجازی؛ هیچ‌کدام ترید واقعی نیست:

۱. **کپی‌ترید مجازی از اسمارت‌مانی** (`copytrade.py`) — وقتی چند کیف تحت‌نظر هم‌زمان یک کوین بخرند، برای کاربرِ opt-in خرید تمرینی ثبت می‌شود (سقف هر کپی، حداکثر کپی باز، سقف ضرر روزانه، کف امتیاز رادار). پیش‌فرض خاموش؛ دکمه‌ی «🐋 کپی‌ترید و ریسک».
۲. **هشدار نهنگ** (`whale_alerts.py`) — خرید بزرگ (پیش‌فرض ۵٬۰۰۰ دلار) روی واچ‌لیست/پوزیشن‌های باز؛ `/whale on|off|<مبلغ>`. داده‌ی GeckoTerminal نمونه‌ای است و ممکن است خریدی بین دو پولینگ رد شود.
۳. **هشدار گرجوئیشن** (`graduation.py`) — مهاجرت pump.fun به Raydium/PumpSwap برای کوین‌های تحت‌نظر؛ `/grad on|off`. تأخیر پولینگ + ایندکس DexScreener دارد.
۴. **لیدربورد عمومی + مسابقه‌ی هفتگی** (`leaderboard.py`) — فقط opt-in، فقط اسم نمایشی، جایزه نشان مجازی 🏆، ریست دوشنبه ۰۰:۰۰ تهران. شارژ مجازی سود حساب نمی‌شود.
۵. **کانال سیگنال خودکار** (`signal_channel.py`) — پیش‌فرض خاموش. فعال‌سازی: کانال بساز، ربات را ادمین با اجازه‌ی پست کن، `signal_channel.channel_id` و `enabled:true` را در config بگذار و ری‌استارت کن. فقط امتیاز رادار ≥۸۵، حداکثر ۴ پست/ساعت.
۶. **ژورنال ترید** (`journal.py`) — بعد از خرید دستی دلیل را می‌پرسد (مومنتوم/خبر/اسمارت‌مانی/فومو/دیگر)؛ خلاصه‌ی هفتگی: نرخ برد به‌تفکیک دلیل و بزرگ‌ترین اشتباه‌ها.
۷. **مدیریت ریسک خودکار** (`risk.py`) — حجم بر اساس امتیاز رادار (۹۰+ ‏۱٫۵×، ۸۰–۸۹ ‏۱×، ۷۰–۷۹ ‏۰٫۵×) با سقف درصدی دارایی؛ پیش‌فرض خاموش.
۸. **میم‌کوین‌های BSC** (`bsc_scanner.py`) — اسکن و هشدار کوین‌های تازه‌ی BSC با برچسب شبکه؛ خرید تمرینی دستی با `/buy 0x…` و چارت BSC در پنل. ⚠️ بررسی هانی‌پات/قفل نقدینگی BSC انجام نمی‌شود (نامشخص است، نه امن)؛ به همین دلیل خرید خودکار BSC وجود ندارد و امتیاز رادار BSC سقف پایینی دارد.

## امنیت

- هیچ کلید خصوصی، سید فریز، یا کیف‌پول واقعی‌ای در کار نیست.
- ربات هیچ تراکنش آن‌چینی نمی‌فرستد و به هیچ صرافی وصل نمی‌شود.
- توکن تلگرام فقط در `token.txt` (chmod 600) و فقط روی ماشینی که ربات را اجرا می‌کند.

---

# Memeify — Meme-coin alert + paper-trading bot (Solana)

**v1 — alerts + paper trading ONLY. No real money.**

> ⚠️ **Honest warning:** Viral X posts claim a "Grok Bot" turned $110 into $3,497 in 12 hours. Those claims are **unverified** — in the very same posts, the video numbers don't match the text, and the author says he "plans to try it". This bot guarantees nothing. Its purpose is to show, **with zero real money at risk**, what such a system actually does in practice. Most meme coins go to zero.

## What it does

1. **Scanner:** finds newly launched Solana coins (via DexScreener **and** the on-chain pump.fun listener — v2).
2. **Safety filter:** alerts only for coins passing ALL enabled filters.
3. **Paper trading:** virtual $110 balance; simulated buys; sells on −8% stop-loss, +50% take-profit, or 60-minute max hold.
4. **Telegram bot:** alerts, virtual portfolio, trades, stats — in Persian (UI language is `fa`).

## v2 — on-chain pump.fun listener

In addition to DexScreener, the bot now listens directly to Solana RPC: every
few seconds it fetches fresh signatures for the pump.fun program
(`6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P`), reads each transaction,
and looks for a token-creation instruction (`create` or `create_v2`). The
new mint comes straight out of that instruction and then follows the exact
same path as always: price/liquidity from DexScreener, safety report from
RugCheck, all 7 filters, then alert + paper trade. If the RPC fails, the
scanner keeps going on DexScreener alone (fallback).

**Verified live (10 December 2026, SG server):** the listener caught two real
creations in live testing — MIRA (`ChEdY5HPAxp3aGZtP8593mou5h9JoPZXueSNGUeKpump`,
`create_v2`) and BYOR (`JBvZe8FNTr4xpvP6zHdEmDzKBzRFjiSi3HZsDSb2pump`). MIRA
was rejected by the filters (top holder 74%, over the 20% cap), so no paper
buy was recorded — the filter doing its job. MIRA crashed ~98% minutes later
(market cap $188 → $3).

**Honest limits:**
- The pump.fun program does ~25 tx/second and creations are only ~0.5–1% of
  them. The listener reads at most 30 transactions per poll (configurable),
  so it sees only a **fraction** of creations — not all of them. DexScreener
  is still the primary discovery source; the listener is an extra source for
  earlier sightings.
- Polling, not websocket: a coin is seen at most one scan cycle after its
  creation (default 60s in the bot; 15s in standalone mode).
- Pump.fun transactions arrive in two binary encodings (standard wire format
  and the "v1" columnar format with first byte `0x81`); both are parsed. A
  create issued as a CPI (inner instruction) is not seen — top-level only.
- A failed creation can still report its mint; it has no DexScreener pair,
  so the filter rejects it downstream.

Settings (`config.json` → `pump_listener`): `enabled`, `poll_seconds`
(standalone poll interval, default 15), `max_signatures_per_poll` (default
100), `max_tx_per_poll` (default 30).

Standalone (listen + print only, no trading):

```bash
python3 pump_listener.py --once        # a single poll
python3 pump_listener.py --watch 15    # every 15s until Ctrl+C
```

## Setup

```bash
cd ~/workspace/meme-alert-bot
python3 test_memeify.py        # tests (pass without internet)
python3 paper.py --dry-run     # one live cycle: scan + filter + paper trades
python3 paper.py --stats       # virtual portfolio + stats
python3 paper.py --reset       # wipe paper state
```

### Telegram bot

1. Talk to **@BotFather**, `/newbot`, create a bot.
2. Put the token in `token.txt` next to `bot.py` (one line), `chmod 600 token.txt`.
   ⚠️ Never put the token in chat, git, or `config.json`.
3. Run: `python3 bot.py`. Without `token.txt` it refuses to start with a clear message (by design).

Commands: `/start`, `/portfolio`, `/trades`, `/alerts on|off`, `/filters`, `/watch`, `/radar <mint>`, `/league [reset]`.

## Filters (config.json → filters)

From the viral post's 4 filters, with honest labelling where no free source exists:

- mint authority revoked (RugCheck), freeze authority revoked (RugCheck)
- LP safe: RugCheck lockers, or pump.fun AMM / bonding curve (no removable LP)
- Concentration (proxy for "bundle/sniper < 20%"): top holder ≤ 20%, insiders 0 — **no free source exposes a true sniper ratio**; this is the closest verifiable proxy.
- Real 5-min volume ≥ $1,000 and ≥ 10 buys (DexScreener m5)
- Size guard: liquidity ≥ $5,000, market cap ≤ $500,000
- Smart money: **OFF by default** (`min_smart_wallets = 0`); uses Solana RPC (publicnode) to check whether watchlist wallets recently bought the token. Add wallet addresses to `smart_money_watchlist` and set `min_smart_wallets` to 3 to enable.

A coin alerts only if it passes **every** enabled filter. Missing data fails closed. No data is ever faked.

## Paper-trading rules (config.json → paper)

Start $110 virtual · $10 per trade · max 3 open · stop-loss −8% · take-profit +50% · max hold 60 min. Every trade is logged to `data/state.json` with entry/exit, P&L and reason.

## Verified data sources (tested 2026-12-10 from this VM)

| Source | Status | Used for |
|---|---|---|
| DexScreener API | ✅ 200 | discovery + price, liquidity, m5 volume/txns, market cap |
| RugCheck API | ✅ 200 | token safety report |
| Solana RPC (solana-rpc.publicnode.com) | ✅ 200 | `getSlot`, `getSignaturesForAddress` (watchlist) + `getTransaction` base64 for the v2 pump.fun listener (creates) |
| pump.fun frontend API | ❌ 530 / Cloudflare 1016 | blocked from this VM — not used; v2 reads creations on-chain instead |
| GMGN API | ❌ 403 / Cloudflare | blocked from this VM — not used |
| `api.mainnet-beta.solana.com` | ❌ connection fails | publicnode used instead |

Discovery uses DexScreener's "latest token profiles" feed (tokens that bought a profile — a subset of all new coins) **plus** the on-chain pump.fun listener (v2), which sees creations directly but only samples them (max 30 txs/poll).

## Live dry-run result (2026-12-10, first run)

10 new coins checked; 3 passed all filters (BASKO, FREEMAP, Caesar). All 3 paper-bought at $10; **2 stopped out seconds later** (BASKO −58.7%, Caesar −32.6% — price gapped below the stop, as real meme markets do). Virtual balance: $110 → $100.87 (−8.3% in one cycle). **Passing filters means "safer", not "profitable".**

## v2 — three new inventions (10 December 2026)

### 1. Smart-money copy-trade alerts (`smart_money.py`)

Watches a wallet list via Solana RPC: for each wallet it polls recent
signatures and diffs `meta.preTokenBalances` / `postTokenBalances` to
learn which token the wallet bought — a NEW buy (held 0 before) or a
TOP-UP (balance grew ≥ 10%; tiny changes like +0.08% USDC dust are
treated as noise and ignored). The alert carries name, price,
liquidity and the rug-radar score. **Alerts only — nothing is ever
bought automatically.**

- The watchlist is **empty by default** (`smart_money_watchlist: []`).
  Until Mori supplies wallet addresses, the feature is **fully off
  and makes zero RPC calls**.
- To enable: put addresses in `smart_money_watchlist` (`config.json` →
  `smart_money`: `poll_seconds`, `max_signatures`, `max_tx_per_poll`).
- **Honest limits:** polling, not websocket — fast in-and-out trades
  inside one poll interval are missed; the RPC shows WHAT happened,
  never intent (a "buy" can be liquidity, a bot, or a dust airdrop);
  the public RPC drops connections sometimes (several
  `RemoteDisconnected` seen live) — the watcher retries with backoff
  and skips a broken wallet instead of killing the cycle. A failed tx
  fetch is retried on the next poll, never silently dropped.
- **Verified live:** a test wallet (the MDAQ creator) bought
  97,545,454 MDAQ in real tx `2J1uNTtD…` — detection works. A live
  poll of the same wallet's latest 10 signatures found 0 new buys
  (correct) and recorded one transient RPC failure without crashing.

### 2. Rug radar (`rug_radar.py`)

A 0–100 safety score for any mint, built only from data the bot
already fetches (RugCheck + DexScreener):

| Component | Points | Notes |
|---|---|---|
| Mint authority revoked | 20 | live = 0 |
| Freeze authority revoked | 15 | live = 0 |
| LP safety | 20 | locked 20, pump.fun bonding curve 12, unlocked 0 |
| Concentration | 15 | largest NON-pool holder; ≤5% = 15 down to >35% = 0 |
| Insiders | 10 | 0 insiders = 10, more = less |
| Liquidity | 10 | ≥$50k = 10; bonding curve (no USD figure) = 5 |
| 5-min activity | 10 | m5 volume + buys |

Bands: **80+ relatively safe 🟢 | 50–79 caution 🟡 | <50 danger 🔴**.
Key adjustment: on pump.fun the bonding curve itself holds most of the
supply at launch, so the largest holder is usually the pool, not a
person — holders whose address or owner matches a market's
`liquidityA/B` are excluded from concentration (the output says how
many were excluded).

- Telegram: `/radar <mint>` scores any coin on demand. Scanner alerts
  also carry the radar score.
- CLI: `python3 rug_radar.py <mint> [mint ...]`
- **Verified live (10 Dec 2026):** FREEMAP 87, MDAQ 84 (80 minutes
  later as m5 volume decayed), NOVA 87, TAILWATCH 83. A high score
  means "nothing obviously wrong found", never "this will go up".

### 3. Paper-trading league (`paper.py` — class `League`)

Mori's own manual portfolio **plus three built-in strategy profiles**
trading the SAME scanner signals with different rules — so the board
compares risk styles, not different coins:

| Entrant | Size | Stop-loss | Take-profit | Max hold | Max open |
|---|---|---|---|---|---|
| 👤 Mori (you) | $10 | −8% | +50% | 60 min | 3 |
| 🛡️ Conservative | $5 | −5% | +25% | 30 min | 2 |
| ⚖️ Balanced | $10 | −8% | +50% | 60 min | 3 |
| 🔥 Aggressive | $20 | −15% | +100% | 120 min | 4 |

- Telegram: `/league` shows the board; `/league reset` resets the
  strategies for a new week (**Mori's own portfolio is untouched**;
  that resets with `paper.py --reset`).
- CLI: `python3 paper.py --league`, `python3 paper.py --league-reset`.
- Fully deterministic (no randomness); everyone sees the same signals
  and the same prices.
- **One-week simulation (real live-scan signals, simulated prices,
  fixed seed):** everyone ended slightly down (conservative −0.08%,
  Mori −0.17%, aggressive −0.40%) — short max-hold means positions
  usually close before big pumps. A simulation result, not a forecast.

### ⚠️ Important finding about the v1 filters (NOT fixed)

Live token MDAQ **fails the v1 filters** even though the radar scores
it 84 — three reasons:

1. RugCheck reports its market as `pump_fun`, not `pump_fun_amm` —
   the `lp_safe` filter only recognises the latter.
2. Top holder is 83.9% (the bonding curve itself) — the v1
   concentration filter has no pool exclusion (the radar does).
3. USD liquidity is `None` for pump.fun pairs — the `size_guard`
   fails closed on missing data.

So the v1 scanner effectively rejects fresh bonding-curve coins — the
very coins it was built for. The fix (accept `pump_fun`, exclude pool
accounts, partial credit for bonding curves) was **deliberately not
applied** because other work on `scanner.py` was in progress;
the decision belongs to Mori / the main agent.

Note: `api.mainnet-beta.solana.com` answered a JSON-RPC error on
2026-12-10 (i.e. reachable), contrary to the v1 table above —
publicnode remains the default.

## Security

No private keys, no seed phrases, no real wallets. The bot sends no on-chain transactions and connects to no exchange. The Telegram token lives only in `token.txt` (chmod 600) on the machine that runs the bot.

---

## نسخه ۳ — آپدیت بزرگ (۱۲ دسامبر ۲۰۲۶)

همه‌چیز همچنان پول مجازی/تمرینی است؛ هیچ ترید واقعی، کلید کیف‌پول یا امضایی در کار نیست.

### فیکس فیلتر کوین‌های تازه‌ی pump.fun
مشکل «یافته‌ی مهم» بالا رفع شد: بازار `pump_fun` پذیرفته می‌شود، حساب‌های استخر/باندینگ‌کر‌او از محاسبه‌ی بزرگ‌ترین هولدر کنار گذاشته می‌شوند، و برای نقدینگی نامشخص روی باندینگ‌کر‌او اعتبار جزئی با پروکسی `totalMarketLiquidity` داده می‌شود (همان حداقل ۵٬۰۰۰ دلار). کوین با نقدینگی واقعاً کم، نهنگ واقعی، اختیار فریز/مینت زنده یا پرچم `rugged` همچنان رد می‌شود.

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
- `/pnlcard` و دکمه‌ی «🖼️ کارت سود»: تصویر PNG آخرین ترید/سبد به سبک موریفای، با برچسب مجازی.

### اسمارت‌مانی: دستی + کشف خودکار با API
- دستی (ادمین): `/smartadd <آدرس>`، `/smartdel`، `/smartlist`؛ هشدار وقتی ≥۳ کیف‌پول تحت نظر یک کوین را بخرند. واچ‌لیست خالی = صفر کال RPC.
- کشف خودکار: `/smartdiscover` و `/smartcandidates` (ادمین). از تریدهای استخر در GeckoTerminal خریداران زودهنگام توکن‌های برنده استخراج و بر اساس تکرار حضور زودهنگام در چند برنده امتیازدهی می‌شوند؛ تأیید/رد با دکمه. تأیید خودکار فقط اگر `smart_money.auto_approve_top_n` در کانفیگ > ۰ شود (پیش‌فرض ۰ = دستی).
- ⚠️ محدودیت صادقانه: تریدهای GeckoTerminal نمونه‌ای و اخیرند و بدون API کلیددار (Birdeye/Helius) سود واقعی کیف‌پول قابل محاسبه نیست؛ امتیازها هیوریستیک‌اند، نه مدرک سوددهی.

### غنی‌سازی DexScreener
- کشف اضافه از `token-profiles/latest` و `recent-updates` (فقط سولانا)؛ آیکون/توضیحات/لینک‌های اجتماعی در هشدار و پنل.
- داشتن پروفایل DexScreener ‏+۳ امتیاز رادار؛ بوست پولی ‏−۳ و پرچم احتیاط «🚀 بوست پولی دارد — تبلیغ ≠ کیفیت» (تبلیغ نشانه‌ی کیفیت نیست).
- بخش «🔥 متاهای ترند» در داشبورد و سفارش‌های پولی توکن در صفحه‌ی توکن. همه‌ی فیدها کش ۱۲۰ ثانیه‌ای و fail-soft دارند (محدودیت ۶۰ درخواست/دقیقه).

## v3 — big update (12 December 2026)

Everything remains virtual/paper money; no real trades, wallet keys or signing.

- **Bonding-curve filter fix**: `pump_fun` market accepted, pool/bonding-curve accounts excluded from top-holder math, partial credit for unknown bonding-curve liquidity via the `totalMarketLiquidity` proxy (same $5,000 floor). Real whales, tiny explicit liquidity, live freeze/mint authority and `rugged` flags still fail.
- **Per-position SL/TP + trailing stop** (`/rules`, 🎯 button; defaults −8%/+50%), **virtual limit orders** (`/limit`, `/limits`; 24h TTL, max 10, balance checked at fill), **price alerts** (`/palert`, `/palerts`; one-shot, max 20), **rug guard** on open positions (liquidity −50% from entry or under $1,000 → urgent alert; auto-exit opt-in toggle, default alert-only).
- **Chart indicators** MA7/MA25 + RSI(14); **token page** `/token?mint=...` with radar breakdown, own position/trades, order panel, limit/alert forms and rules editor; mini-app lists open orders/alerts with cancel/delete.
- **Daily PnL report** (`/report`; ~21:00 Tehran to admin + opt-in users), **weekly league card** (Fridays ~20:00, admin), **PnL share card** (`/pnlcard`, pure-stdlib PNG, labelled virtual) — auto-sent to the user after every full position close (TP/SL/trailing/manual full sell/rug-guard exit/limit-sell fill); partial sells get no card.
- **Smart-money**: manual admin watchlist (`/smartadd|smartdel|smartlist`, cluster alert at ≥3 watched wallets) plus **API auto-discovery** (`/smartdiscover`, `/smartcandidates`): early buyers of winner tokens from GeckoTerminal pool trades, scored by repeat early appearances, approve/reject by button; auto-approve only if `smart_money.auto_approve_top_n > 0` (default 0 = manual). Honest limit: GeckoTerminal trades are sampled/recent and true wallet PnL needs a keyed API — scores are heuristic, not proof of profit.
- **DexScreener enrichment**: profile feeds as an extra discovery source; icon/description/socials in alerts and panel; profile = +3 radar, paid boost = −3 plus a caution flag (promotion ≠ quality); trending-metas dashboard section; paid orders on the token page. All feeds cached 120s, fail-soft (60 req/min limit).

### دو نمونه همزمان (۱۲ دسامبر ۲۰۲۶)
همان کد می‌تواند زیر دو آیدی بات اجرا شود (نمونه‌ی اصلی + نمونه‌ی دوم)، هر کدام با پوشه‌ی خودش (`token.txt`، `config.json` و `data/state.json` جدا — state هرگز مشترک نیست). پنل واحد هر دو را سرو می‌کند: در کانفیگ نمونه‌ی اصلی `"extra_instances": [{"name": "secondary", "dir": "../meme-alert-bot-2"}]` بگذارید؛ initData مینی‌اپ با توکن هر نمونه اعتبارسنجی می‌شود و ترید/سبد به state همان نمونه می‌رود. نمونه‌ی دوم `"notify_admin": false` دارد تا هشدارها و گزارش روزانه/لیگ ادمین فقط از بات اصلی بیاید؛ کاربران نمونه‌ی دوم هشدارهای خودشان را می‌گیرند.

### Dual instance (12 December 2026)
The same code can run under two bot handles (primary + secondary), each in its own directory with its own `token.txt`, `config.json` and `data/state.json` — state is never shared. One panel serves both: set `"extra_instances": [{"name": "secondary", "dir": "../meme-alert-bot-2"}]` in the primary config; mini-app initData is validated against every instance token and trades/portfolios route to the matched instance's state. The secondary sets `"notify_admin": false` so admin broadcast alerts, the daily report and the weekly league card come only from the primary, while secondary users still get their own alerts.

## v3 — eight new features (12 Dec 2026)

All virtual money; none of this is real trading:

1. **Virtual smart-money copy-trading** (`copytrade.py`) — opt-in paper copy-buys when several watched wallets buy the same coin (per-copy cap, max open copies, daily loss cap, radar floor). Off by default.
2. **Whale alerts** (`whale_alerts.py`) — large buys (default $5,000) on watchlist/open positions; `/whale`. GeckoTerminal data is sampled; a buy can scroll past between polls.
3. **Graduation alerts** (`graduation.py`) — pump.fun → Raydium/PumpSwap migration for tracked coins; `/grad`. Polling + DexScreener indexing lag applies.
4. **Public leaderboard + weekly contest** (`leaderboard.py`) — opt-in only, display name only, virtual 🏆 badge, Monday 00:00 Tehran reset. Top-ups never count as profit.
5. **Auto signal channel** (`signal_channel.py`) — ships disabled. Enable: create a channel, make the bot admin with post permission, set `signal_channel.channel_id` + `enabled:true`, restart. Radar ≥85 only, max 4 posts/hour.
6. **Trade journal** (`journal.py`) — asks your reason after manual buys; weekly win-rate-by-reason + biggest mistakes.
7. **Auto risk management** (`risk.py`) — radar-score position sizing (90+ 1.5x, 80-89 1x, 70-79 0.5x) with equity caps. Off by default.
8. **BSC memecoins** (`bsc_scanner.py`) — BSC discovery/alerts with chain label; manual paper buys via `/buy 0x…`, BSC charts in panel. ⚠️ No BSC honeypot/LP-lock checks (unknown, not safe), so there is no BSC auto-buy and BSC radar scores cap low.



## Two markets, one codebase

Config `"mode": "meme"` (default) = memecoins/shitcoins (pump.fun + BSC, rug radar, whale/graduation, smart money). `"mode": "majors"` = top-20 real coins (BTC/ETH/SOL/…) via Binance public API: live market screen, big-move/RSI/MA-cross paper signals, paper buy/sell by symbol (`/buy BTC 50`), wider SL/TP defaults. Each instance has its own config, state and signal channel.

## پک اندیکاتور، تحلیل و سیگنال‌ساز

- **اندیکاتورهای چارت**: MA7/25، EMA9/21، RSI، MACD، بولینگر، استوکاستیک، VWAP، حمایت/مقاومت خودکار، الگوهای کندلی و واگرایی RSI — روی جدول چارت با دکمه‌ی روشن/خاموش.
- **🔍 تحلیل**: جمع‌بندی تکنیکال قانون‌محور (روند، RSI، MACD، بولینگر، حجم، حمایت/مقاومت، سوگیری صعودی/نزولی/خنثی با اطمینان) + کارت تصویری تحلیل؛ در بات، صفحه‌ی چارت/توکن و مینی‌اپ. پیش‌بینی یا توصیه‌ی مالی نیست.
- **🧠 سیگنال‌ساز**: قانون دلخواه تا ۳ شرط (RSI، کراس EMA/MACD، بولینگر، حرکت قیمت، جهش حجم) با AND/OR و اکشن هشدار یا خرید/فروش مجازی؛ قالب آماده در بات، ساخت کامل در پنل. حداکثر ۱۰ قانون.
- **🧪 بک‌تست**: اجرای قانون/قالب روی کندل‌های گذشته با تعداد ترید، نرخ برد، سود/ضرر و بیشترین افت. گذشته آینده را تضمین نمی‌کند.

## Indicator pack, analysis & signal builder

- **Chart indicators**: MA7/25, EMA9/21, RSI, MACD, Bollinger Bands, Stochastic, VWAP, auto support/resistance, candlestick patterns and RSI divergence — toggleable overlays/sub-panels on the chart itself.
- **🔍 Analysis**: rule-based technical summary (trend, RSI, MACD, Bollinger, volume, support/resistance, bullish/bearish/neutral bias with confidence) plus an analysis image card; in the bot, chart/token page and mini-app. Not a prediction or financial advice.
- **🧠 Signal builder**: custom rules up to 3 conditions (RSI, EMA/MACD cross, Bollinger, price move, volume spike) with AND/OR and alert or paper buy/sell actions; presets in the bot, full builder in the panel. Max 10 rules.
- **🧪 Backtest**: run a rule/preset over historical candles — trades, win rate, PnL, max drawdown. Past results do not guarantee the future.

## 🤖 تحلیل هوش مصنوعی (AI analysis)

دکمه‌ی **«🤖 تحلیل هوش مصنوعی»** در منوی اصلی + دستور `/aianalysis [نماد|mint]`
(بدون آرگومان: انتخاب کوین؛ در حالت کوین‌های اصلی مثل `/aianalysis BTC`، در
حالت میم‌کوین با mint یا نماد کوین‌های اخیر). بات اول اسنپ‌شات اندیکاتورها را
خودش حساب می‌کند (قیمت، تغییر ۲۴ساعته، RSI، MACD، روند EMA، موقعیت بولینگر،
حمایت/مقاومت، حجم و برای میم‌کوین امتیاز رادار راگ و نقدینگی) و همان داده را
به یک مدل زبانی می‌دهد تا به زبان کاربر (فارسی/انگلیسی/روسی/چینی) جمع‌بندی
کوتاه بدهد: سوگیری، سطح‌های مهم، ریسک‌ها. سقف **۵ تحلیل در روز برای هر
کاربر**، کش **۱۵ دقیقه‌ای** برای هر کوین+زبان (کش سهمیه کم نمی‌کند)، تایم‌اوت
~۳۰ ثانیه و خطای محلی‌شده اگر سرویس جواب ندهد (سهمیه برگردانده می‌شود).
هشدار «تمرینی/پول مجازی، توصیه‌ی مالی نیست» را خود بات به انتها اضافه می‌کند.

**راه‌اندازی کلید (رایگان، Gemini):**
1. به [aistudio.google.com](https://aistudio.google.com) برو و با حساب گوگل وارد شو.
2. **Get API key** ← **Create API key** (پروژه‌ی تازه یا موجود) و کلید را کپی کن.
3. کلید را فقط در فایل `ai_key.txt` کنار `bot.py` روی سرور بگذار (هر نمونه
   فایل خودش را دارد) و `chmod 600 ai_key.txt` بزن. کلید هرگز در چت، گیت یا
   `config.json` نمی‌آید. تا وقتی فایل نباشد دکمه پیام «به‌زودی فعال می‌شه»
   می‌دهد و هیچ‌چیز خراب نمی‌شود.

تنظیمات `config.json → ai`: `provider` (`gemini` پیش‌فرض با مدل رایگان
`gemini-3.5-flash-lite`، یا `openai` برای هر اندپوینت سازگار با OpenAI)، `model`،
`base_url`، `key_file`، `daily_limit`، `cache_minutes`، `timeout_seconds` و
`fallback` اختیاری (`{provider, base_url, model, key_file}`) که اگر ارائه‌دهنده‌ی
اصلی کلید نداشت یا خطا داد امتحان می‌شود.

## 🤖 AI analysis

**«🤖 AI analysis»** glass button in the main menu + `/aianalysis [symbol|mint]`
command (no argument = coin picker; majors mode e.g. `/aianalysis BTC`, meme
mode by mint or a recent coin's symbol). The bot first computes an indicator
snapshot itself (price, 24h change, RSI, MACD, EMA trend, Bollinger position,
support/resistance, volume, plus rug-radar score and liquidity for memecoins)
and sends only that data to an LLM for a concise reading in the user's
language (fa/en/ru/zh): bias, key levels, risks. **5 analyses/day/user**,
**15-minute cache** per coin+language (cache hits are free), ~30s timeout,
localized error if the service fails (quota refunded). The bot itself appends
the practice/virtual-money, not-financial-advice disclaimer.

**Key setup (free, Gemini):**
1. Go to [aistudio.google.com](https://aistudio.google.com) and sign in with Google.
2. **Get API key** → **Create API key** (new or existing project), copy the key.
3. Put it only in `ai_key.txt` next to `bot.py` on the server (one per
   instance) with `chmod 600 ai_key.txt`. Never in chat, git or `config.json`.
   Until the file exists the button replies "coming soon" and nothing breaks.

Config `config.json → ai`: `provider` (`gemini` default with the free
`gemini-3.5-flash-lite` model, or `openai` for any OpenAI-compatible endpoint),
`model`, `base_url`, `key_file`, `daily_limit`, `cache_minutes`,
`timeout_seconds`, and an optional `fallback`
(`{provider, base_url, model, key_file}`) tried when the primary has no key
or its call fails.

## 📣 پست خودکار AI در کانال (هر ~۳ ساعت)

`ai_autopost.py` برای هر نمونه جدا اجرا می‌شود (مثلاً با کرون هر ۳ ساعت):
داده‌ی زنده را می‌گیرد (کوین‌های اصلی: تیکر بایننس BTC/ETH/SOL + بزرگ‌ترین
حرکت ۲۴ساعته + RSI؛ میم‌کوین: آخرین امتیازهای رادار/هشدارهای پنل)، با همان
کلید `ai_key.txt` از مدل زبانی یک آپدیت کوتاه فارسی+انگلیسی می‌گیرد و با
دکمه‌ی شیشه‌ای در کانال سیگنال همان نمونه پست می‌کند. اگر بازار از پست قبلی
تقریباً تکان نخورده باشد پست رد می‌شود (ضد اسپم) و اسلات نزدیک تحلیل روزانه‌ی
ساعت ۹ صبح تهران هم رد می‌شود. کانال و لینک بات از آرگومان خط فرمان می‌آیند،
نه از کد؛ توکن و کلید فقط از فایل روی سرور خوانده می‌شوند.

## 📣 AI channel auto-posts (every ~3 hours)

`ai_autopost.py` runs per instance (e.g. from a 3-hourly cron): it fetches
live data (majors: Binance BTC/ETH/SOL tickers + biggest 24h mover + RSI;
memecoins: latest panel radar scores/alerts), asks the configured LLM
(same `ai_key.txt`) for a short fa+en update, and posts it to that
instance's signal channel with glass buttons. If the market barely moved
since the last post the run is skipped (anti-spam), as is the slot near
the 09:00 Tehran daily analysis. Channel and bot URL come from CLI
arguments, never from code; token and key are read only from server files.
