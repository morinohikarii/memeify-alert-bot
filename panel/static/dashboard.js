/* Memeify panel dashboard JS — Itachi-style light design.
   Shared by index.html (dashboard) and app.html (Telegram Mini App).
   Stdlib panel serves this file; no external assets.
   Auto-refreshes every 30s. Paper trading only — no real money anywhere.
   i18n: fa (default, RTL) / en / ru / zh (LTR). Static HTML text is
   translated in place via a Persian-source reverse map; JS-rendered
   content uses t(). API endpoints and payloads are unchanged — known
   Persian labels coming from the API (rules, league names, radar band,
   activity tags) are mapped client-side. */
(function () {
  "use strict";
  var COMPACT = !!window.MEMEIFY_COMPACT;
  var tg = (window.Telegram && window.Telegram.WebApp) ? window.Telegram.WebApp : null;
  var initData = tg ? (tg.initData || "") : "";

  /* ---------- i18n ---------- */
  var LANGS = ["fa", "en", "ru", "zh"];
  var LOCALES = { fa: "fa-IR", en: "en-GB", ru: "ru-RU", zh: "zh-CN" };
  /* key: [fa, en, ru, zh] */
  var STR = {
    title_dash: ["میمیفای — پنل پیپرتریدینگ", "Memeify — Paper Trading Panel", "Memeify — панель бумажной торговли", "Memeify — 模拟交易面板"],
    title_app: ["میمیفای — مینی‌اپ", "Memeify — Mini App", "Memeify — мини-приложение", "Memeify — 小程序"],
    brand: ["میمیفای", "Memeify", "Memeify", "Memeify"],
    brand_coin: ["کوینفای", "Coinify", "Coinify", "Coinify"],
    tagline_coin: ["کوین‌های اصلی بازار · پول کاملاً مجازی، بدون کیف پول واقعی", "Major market coins · fully virtual money, no real wallet", "Основные монеты рынка · полностью виртуальные деньги, без реального кошелька", "主流市场币种 · 完全虚拟资金，无真实钱包"],
    tagline: ["میم‌کوین‌های سولانا · پول کاملاً مجازی، بدون کیف پول واقعی", "Solana meme coins · fully virtual money, no real wallet", "Мемкоины Solana · полностью виртуальные деньги, без реального кошелька", "Solana 迷因币 · 完全虚拟资金，无真实钱包"],
    refresh: ["به‌روزرسانی", "Refresh", "Обновить", "刷新"],
    chart_link: ["📈 نمودار", "📈 Chart", "📈 График", "📈 图表"],
    refreshing: ["در حال خواندن…", "Loading…", "Загрузка…", "加载中…"],
    synced_init: ["همگام شد · …", "Synced · …", "Синхронизировано · …", "已同步 · …"],
    synced: ["همگام شد · {time}", "Synced · {time}", "Синхронизировано · {time}", "已同步 · {time}"],
    last_update: ["آخرین به‌روزرسانی: {time}", "Last update: {time}", "Последнее обновление: {time}", "最后更新：{time}"],
    hero_lbl: ["موجودی مجازی بات", "Bot virtual balance", "Виртуальный баланс бота", "机器人虚拟余额"],
    hero_foot: ["شروع با {start} · آخرین همگام‌سازی: {time}", "Started with {start} · Last sync: {time}", "Старт с {start} · Последняя синхронизация: {time}", "起始 {start} · 最后同步：{time}"],
    hero_foot_init: ["شروع با …", "Started with …", "Старт с …", "起始 …"],
    equity_trend: ["روند موجودی", "Balance trend", "Динамика баланса", "余额走势"],
    equity_trend_sub: ["موجودی مجازی بعد از هر معامله‌ی بسته‌شده (شروع: ۱۱۰ دلار)", "Virtual balance after each closed trade (start: $110)", "Виртуальный баланс после каждой закрытой сделки (старт: $110)", "每笔平仓后的虚拟余额（起始：110 美元）"],
    stat_trades: ["معامله بسته", "Closed trades", "Закрытых сделок", "已平仓交易"],
    stat_winrate: ["نرخ برد", "Win rate", "Процент побед", "胜率"],
    stat_best: ["بهترین معامله", "Best trade", "Лучшая сделка", "最佳交易"],
    stat_worst: ["بدترین معامله", "Worst trade", "Худшая сделка", "最差交易"],
    closed_trades: ["معاملات بسته‌شده", "Closed trades", "Закрытые сделки", "已平仓交易"],
    loading: ["در حال بارگذاری…", "Loading…", "Загрузка…", "加载中…"],
    scores_h: ["آخرین امتیازدهی‌های بات", "Latest bot scorings", "Последние оценки бота", "机器人最新评分"],
    scores_sub: ["فقط کوین‌هایی که از همه‌ی فیلترها بگذرند شانس خرید دارند؛ بقیه رد می‌شوند.", "Only coins that pass every filter can be bought; the rest are rejected.", "Купить можно только монеты, прошедшие все фильтры; остальные отклоняются.", "只有通过全部筛选的代币才可能被买入，其余都会被拒绝。"],
    activity_h: ["فعالیت اخیر بات", "Recent bot activity", "Недавняя активность бота", "机器人近期活动"],
    rules_h: ["قوانین فعلی بات", "Current bot rules", "Текущие правила бота", "机器人当前规则"],
    lab_h: ["آزمایشگاه ارتقا — نسخه بهتر بات", "Upgrade lab — a better bot", "Лаборатория улучшений — лучший бот", "升级实验室 — 更好的机器人"],
    lab_sub: ["ایده‌های ارتقا برای نسخه‌ی بهتر؛ هیچ‌کدام روی بات اعمال نشده‌اند و تا وقتی خودت تأیید نکنی، بات با همین قوانین فعلی کار می‌کند.", "Upgrade ideas for a better version; none are applied, and until you approve them the bot keeps running with the current rules.", "Идеи улучшений для новой версии; ни одна не применена, и пока вы не одобрите, бот работает по текущим правилам.", "升级改进想法；均未应用，在你批准之前，机器人将继续按当前规则运行。"],
    up1_t: ["فیکس فیلتر bonding-curve", "Fix the bonding-curve filter", "Исправить фильтр bonding-curve", "修复 bonding-curve 筛选"],
    up1_p: ["فیلترها کوین‌های تازه‌ی bonding-curve را رد می‌کنند چون بزرگ‌ترین هولدر (خود منحنی) بالای سقف ۲۰٪ است و نقدینگی دلاری ندارند؛ فیکس: پذیرش pump_fun، حذف حساب استخر از تمرکز، و امتیاز جزئی برای منحنی.", "The filters reject fresh bonding-curve coins because the largest holder (the curve itself) is above the 20% cap and they have no USD liquidity; the fix: accept pump_fun, exclude the pool account from concentration, and give partial credit for the curve.", "Фильтры отклоняют новые монеты bonding-curve, потому что крупнейший держатель (сама кривая) выше лимита 20%, а ликвидности в USD нет; исправление: принимать pump_fun, исключать счёт пула из концентрации и давать частичный балл за кривую.", "筛选会拒绝新的 bonding-curve 代币，因为最大持有者（曲线本身）超过 20% 上限且没有美元流动性；修复方法：接受 pump_fun、将池账户排除在集中度之外，并为曲线给予部分分数。"],
    up1_status: ["اعمال نشده — منتظر تأیید موری", "Not applied — waiting for Mori's approval", "Не применено — ждёт одобрения Мори", "未应用 — 等待 Mori 批准"],
    up2_t: ["حد سود پلکانی + حد ضرر متحرک", "Laddered take-profit + trailing stop", "Лестничный тейк-профит + трейлинг-стоп", "阶梯止盈 + 移动止损"],
    up2_p: ["به‌جای حد سود ثابت ۵۰٪، با رشد قیمت حد ضرر بالا کشیده می‌شود تا سود حفظ شود و روندهای بزرگ جا نمانند.", "Instead of a fixed 50% take-profit, the stop-loss trails up as the price grows, locking in profit without missing big runs.", "Вместо фиксированного тейк-профита 50% стоп-лосс подтягивается вверх с ростом цены, сохраняя прибыль и не упуская большие движения.", "不再使用固定的 50% 止盈，而是随着价格上涨上移止损，锁定利润且不错过大的行情。"],
    up3_t: ["امتیاز هولدر واقعی به‌جای پروکسی", "Real holder score instead of a proxy", "Настоящий балл держателей вместо прокси", "用真实持有者评分代替代理指标"],
    up3_p: ["الان تمرکز هولدرها از داده‌ی RugCheck می‌آید؛ با یک RPC پایدار سولانا می‌شود سن کیف پول سازنده و هولدر واقعی را حساب کرد.", "Holder concentration currently comes from RugCheck data; with a stable Solana RPC we could compute creator-wallet age and real holders.", "Концентрация держателей сейчас берётся из данных RugCheck; со стабильным RPC Solana можно считать возраст кошелька создателя и реальных держателей.", "目前持有者集中度来自 RugCheck 数据；有了稳定的 Solana RPC，就可以计算创建者钱包年龄和真实持有者。"],
    up4_t: ["کپی‌ترید اسمارت‌مانی", "Smart-money copy trading", "Копитрейдинг смарт-мани", "聪明钱跟单"],
    up4_p: ["خریدهای کیف‌پول‌های منتخب ردیابی و هشدار داده می‌شوند؛ برای روشن‌شدن نیاز به آدرس کیف‌پول‌های موری دارد.", "Buys by selected wallets are tracked and alerted; turning it on needs Mori's wallet addresses.", "Покупки выбранных кошельков отслеживаются с оповещениями; для включения нужны адреса кошельков Мори.", "跟踪所选钱包的买入并发出提醒；启用需要 Mori 的钱包地址。"],
    league_h: ["🏆 لیگ پیپرتریدینگ", "🏆 Paper-trading league", "🏆 Лига бумажной торговли", "🏆 模拟交易联赛"],
    league_sub: ["همه با همون سیگنال‌ها ترید می‌کنن؛ فقط سبک ریسک فرق داره.", "Everyone trades the same signals; only the risk style differs.", "Все торгуют по одним сигналам; отличается только стиль риска.", "大家用相同的信号交易，只是风险风格不同。"],
    th_strategy: ["استراتژی", "Strategy", "Стратегия", "策略"],
    th_value: ["ارزش", "Value", "Стоимость", "价值"],
    th_return: ["بازده", "Return", "Доходность", "收益"],
    th_trades: ["ترید", "Trades", "Сделки", "交易"],
    th_winrate: ["وین‌ریت", "Win rate", "Процент побед", "胜率"],
    th_open: ["باز", "Open", "Открыто", "持仓"],
    alerts_h: ["🚨 هشدارهای اخیر", "🚨 Recent alerts", "🚨 Недавние оповещения", "🚨 近期提醒"],
    movers_h: ["📈 تاپ موورها", "📈 Top movers", "📈 Топ движений", "📈 涨幅榜"],
    th_coin: ["کوین", "Coin", "Монета", "代币"],
    th_price: ["قیمت", "Price", "Цена", "价格"],
    th_ch24: ["تغییر ۲۴ساعته", "24h change", "Изменение за 24ч", "24小时涨跌"],
    th_ch1: ["تغییر ۱ساعته", "1h change", "Изменение за 1ч", "1小时涨跌"],
    th_vol24: ["حجم ۲۴ساعته", "24h volume", "Объём за 24ч", "24小时成交量"],
    th_liq: ["نقدینگی", "Liquidity", "Ликвидность", "流动性"],
    ch24_short: ["۲۴ساعته", "24h", "24ч", "24小时"],
    radar_h_dash: ["🛡️ رادار راگ — بررسی یه کوین", "🛡️ Rug radar — check a coin", "🛡️ Радар рага — проверить монету", "🛡️ Rug 雷达 — 检查代币"],
    radar_h_app: ["🛡️ رادار راگ", "🛡️ Rug radar", "🛡️ Радар рага", "🛡️ Rug 雷达"],
    check_btn: ["بررسی کن", "Check", "Проверить", "检查"],
    check_btn_short: ["بررسی", "Check", "Проверить", "检查"],
    watch_mint_h: ["👀 واچ‌لیست mint", "👀 Mint watchlist", "👀 Список наблюдения mint", "👀 Mint 关注列表"],
    add_btn: ["➕ اضافه", "➕ Add", "➕ Добавить", "➕ 添加"],
    watch_wallet_h: ["🐋 واچ‌لیست اسمارت‌مانی", "🐋 Smart-money watchlist", "🐋 Список наблюдения смарт-мани", "🐋 聪明钱关注列表"],
    smart_off_note: ["تا وقتی خالیه، فیلتر اسمارت‌مانی خاموشه و واچر هیچ RPCای نمی‌زنه.", "While it's empty, the smart-money filter is off and the watcher makes no RPC calls.", "Пока список пуст, фильтр смарт-мани выключен и наблюдатель не делает RPC-запросов.", "列表为空时，聪明钱筛选关闭，监控不会发出任何 RPC 请求。"],
    summary_daily_h: ["📅 خلاصه‌ی روزانه", "📅 Daily summary", "📅 Ежедневная сводка", "📅 每日汇总"],
    summary_today_h: ["📅 خلاصه‌ی امروز", "📅 Today's summary", "📅 Сводка за сегодня", "📅 今日汇总"],
    th_scanned_today: ["اسکن‌شده امروز", "Scanned today", "Просканировано сегодня", "今日扫描"],
    th_passed_today: ["پاس‌کرده امروز", "Passed today", "Прошло сегодня", "今日通过"],
    th_buys_today: ["خرید امروز", "Buys today", "Покупок сегодня", "今日买入"],
    th_closed_today: ["بسته‌شده امروز", "Closed today", "Закрыто сегодня", "今日平仓"],
    th_scanned_all: ["اسکن کل", "Total scanned", "Всего просканировано", "总扫描"],
    th_alerts_all: ["هشدار کل", "Total alerts", "Всего оповещений", "总提醒"],
    th_trades_all: ["ترید کل", "Total trades", "Всего сделок", "总交易"],
    th_winrate_all: ["وین‌ریت کل", "Overall win rate", "Общий процент побед", "总胜率"],
    sum_scanned: ["اسکن:", "Scanned:", "Просканировано:", "扫描："],
    sum_passed: ["· پاس:", "· Passed:", "· Прошло:", "· 通过："],
    sum_buys: ["· خرید:", "· Buys:", "· Покупок:", "· 买入："],
    sum_closes: ["· بسته:", "· Closed:", "· Закрыто:", "· 平仓："],
    sum_total_scanned: ["کل اسکن:", "Total scanned:", "Всего просканировано:", "总扫描："],
    sum_total_alerts: ["· کل هشدار:", "· Total alerts:", "· Всего оповещений:", "· 总提醒："],
    sum_total_trades: ["· کل ترید:", "· Total trades:", "· Всего сделок:", "· 总交易："],
    sum_winrate: ["· وین‌ریت:", "· Win rate:", "· Процент побед:", "· 胜率："],
    footer_dash: ["⚠️ تمرینیه؛ سود تضمین‌شده نیست. امتیاز رادار فقط یک هیوریستیکه — امن بودن یعنی «مشکلی پیدا نشد»، نه «سود می‌کنه». هیچ کیف‌پول یا کلید خصوصی‌ای به این پنل وصل نیست.", "⚠️ Practice only; profit is not guaranteed. The radar score is just a heuristic — “safe” means “no problem found”, not “it will profit”. No wallet or private key is connected to this panel.", "⚠️ Только практика; прибыль не гарантирована. Балл радара — лишь эвристика: «безопасно» значит «проблем не найдено», а не «принесёт прибыль». К панели не подключён ни кошелёк, ни приватный ключ.", "⚠️ 仅供练习；不保证盈利。雷达评分只是一个启发式指标——“安全”意味着“未发现问题”，而不是“会盈利”。此面板未连接任何钱包或私钥。"],
    footer_app: ["⚠️ فقط تمرین — سود تضمین‌شده نیست. هیچ کیف‌پول یا کلید خصوصی‌ای وصل نیست.", "⚠️ Practice only — profit is not guaranteed. No wallet or private key is connected.", "⚠️ Только практика — прибыль не гарантирована. Ни кошелёк, ни приватный ключ не подключены.", "⚠️ 仅供练习——不保证盈利。未连接任何钱包或私钥。"],
    ph_radar_mint: ["آدرس mint سولانا رو اینجا بذار…", "Paste a Solana mint address here…", "Вставьте адрес mint Solana сюда…", "在此粘贴 Solana mint 地址…"],
    ph_mint: ["آدرس mint…", "Mint address…", "Адрес mint…", "Mint 地址…"],
    ph_wallet: ["آدرس کیف‌پول…", "Wallet address…", "Адрес кошелька…", "钱包地址…"],
    me_h: ["💸 سبد من — ترید دستی", "💸 My portfolio — manual trading", "💸 Мой портфель — ручная торговля", "💸 我的组合 — 手动交易"],
    me_sub_coin: ["پول مجازی خودت — جدا از سبد اصلی بات. هر ترید حداکثر ۱۰٬۰۰۰ دلار و حداکثر ۵ پوزیشن باز. پوزیشن‌های دستی با حد ضرر ۱۵٪، حد سود ۳۰٪ و حداکثر ۶۰ دقیقه خودکار بسته می‌شوند.", "Your own virtual money — separate from the bot's main portfolio. Max $10,000 per trade, up to 5 open positions. Manual positions auto-close at −15% stop-loss, +30% take-profit, or after 60 minutes.", "Ваши виртуальные деньги — отдельно от основного портфеля бота. Максимум $10,000 за сделку, до 5 открытых позиций. Ручные позиции закрываются при стоп-лоссе −15%, тейк-профите +30% или через 60 минут.", "你自己的虚拟资金——与机器人主组合分开。每笔最高 10,000 美元，最多 5 个持仓。手动仓位会在 -15% 止损、+30% 止盈或 60 分钟后自动平仓。"],
    me_sub: ["پول مجازی خودت — جدا از سبد اصلی بات. شارژ روزانه حداکثر ۱۰۰ دلار، سقف موجودی ۱٬۰۰۰ دلار. پوزیشن‌های دستی هم با حد ضرر ۸٪، حد سود ۵۰٪ و حداکثر ۶۰ دقیقه خودکار بسته می‌شوند.", "Your own virtual money — separate from the bot's main portfolio. Top up at most $100 per day, balance cap $1,000. Manual positions also auto-close at −8% stop-loss, +50% take-profit, or after 60 minutes.", "Ваши виртуальные деньги — отдельно от основного портфеля бота. Пополнение максимум $100 в день, лимит баланса $1,000. Ручные позиции также закрываются автоматически при стоп-лоссе −8%, тейк-профите +50% или через 60 минут.", "你自己的虚拟资金——与机器人主组合分开。每日最多充值 100 美元，余额上限 1,000 美元。手动仓位也会在 -8% 止损、+50% 止盈或 60 分钟后自动平仓。"],
    me_equity_lbl: ["ارزش کل سبد من", "My total portfolio value", "Общая стоимость моего портфеля", "我的组合总价值"],
    buy_practice: ["🛒 خرید تمرینی", "🛒 Practice buy", "🛒 Учебная покупка", "🛒 模拟买入"],
    topup_btn: ["➕ شارژ ۱۰۰$ مجازی", "➕ Top up $100 virtual", "➕ Пополнить на $100 виртуальных", "➕ 充值 100 美元虚拟资金"],
    ph_buy_mint: ["آدرس mint برای خرید…", "Mint address to buy…", "Адрес mint для покупки…", "要买入的 mint 地址…"],
    ph_amount: ["مبلغ $ (پیش‌فرض ۱۰)", "Amount $ (default 10)", "Сумма $ (по умолчанию 10)", "金额 $（默认 10）"],
    /* dynamic */
    alerts_on: ["🔔 هشدارها روشن", "🔔 Alerts on", "🔔 Оповещения включены", "🔔 提醒已开启"],
    alerts_off: ["🔕 هشدارها خاموش", "🔕 Alerts off", "🔕 Оповещения выключены", "🔕 提醒已关闭"],
    no_open_pos: ["الان پوزیشن بازی ندارد", "No open position right now", "Сейчас нет открытых позиций", "当前没有持仓"],
    no_open_pos_p: ["بات هر ۶۰ ثانیه بازار را اسکن می‌کند؛ فقط کوین‌هایی که از همه‌ی فیلترها بگذرند شانس خرید تمرینی دارند.", "The bot scans the market every 60 seconds; only coins that pass every filter can get a practice buy.", "Бот сканирует рынок каждые 60 секунд; учебную покупку могут получить только монеты, прошедшие все фильтры.", "机器人每 60 秒扫描一次市场；只有通过全部筛选的代币才可能被模拟买入。"],
    open_positions: ["پوزیشن‌های باز", "Open positions", "Открытые позиции", "持仓"],
    entry_score: ["امتیاز ورود", "Entry score", "Балл входа", "入场评分"],
    size_lbl: ["حجم خرید", "Buy size", "Размер покупки", "买入金额"],
    entry_price: ["قیمت ورود", "Entry price", "Цена входа", "入场价格"],
    live_price: ["قیمت زنده", "Live price", "Текущая цена", "实时价格"],
    float_pnl: ["سود-ضرر شناور", "Floating P&L", "Плавающая прибыль/убыток", "浮动盈亏"],
    no_closed: ["هنوز هیچ ترید تمرینی بسته نشده.", "No practice trade has closed yet.", "Пока ни одна учебная сделка не закрылась.", "尚无模拟交易平仓。"],
    reason_sl: ["حد ضرر", "Stop-loss", "Стоп-лосс", "止损"],
    reason_tp: ["حد سود", "Take-profit", "Тейк-профит", "止盈"],
    reason_mh: ["پایان زمان", "Time limit", "Лимит времени", "时间到期"],
    reason_manual: ["فروش دستی", "Manual sell", "Ручная продажа", "手动卖出"],
    reason_manual_partial: ["فروش جزئی دستی", "Manual partial sell", "Ручная частичная продажа", "手动部分卖出"],
    volume_lbl: ["حجم", "Size", "Размер", "金额"],
    entry_word: ["ورود", "Entry", "Вход", "入场"],
    exit_word: ["خروج", "Exit", "Выход", "出场"],
    chart_empty: ["هنوز معامله‌ای بسته نشده — نمودار بعد از اولین ترید بسته‌شده رسم می‌شود.", "No trade has closed yet — the chart will be drawn after the first closed trade.", "Пока ни одна сделка не закрылась — график появится после первой закрытой сделки.", "尚无交易平仓——图表将在第一笔平仓后绘制。"],
    chart_aria: ["نمودار روند موجودی", "Balance trend chart", "График динамики баланса", "余额走势图"],
    comp_mint_revoked: ["اختیار مینت", "Mint authority", "Право минта", "铸币权限"],
    comp_freeze_revoked: ["اختیار فریز", "Freeze authority", "Право заморозки", "冻结权限"],
    comp_lp_safe: ["امنیت LP", "LP safety", "Безопасность LP", "LP 安全"],
    comp_concentration: ["تمرکز هولدرها", "Holder concentration", "Концентрация держателей", "持有者集中度"],
    comp_insiders: ["اینسایدرها", "Insiders", "Инсайдеры", "内部人士"],
    comp_liquidity: ["نقدینگی", "Liquidity", "Ликвидность", "流动性"],
    comp_activity: ["فعالیت معاملاتی", "Trading activity", "Торговая активность", "交易活跃度"],
    no_scores: ["هنوز امتیازدهی‌ای ثبت نشده — با اسکن بعدی اینجا میاد.", "No scoring recorded yet — it will appear with the next scan.", "Оценок пока нет — они появятся при следующем сканировании.", "尚无评分记录——下次扫描时会出现。"],
    badge_buy: ["خرید", "Buy", "Покупка", "买入"],
    badge_rejected: ["رد شد", "Rejected", "Отклонено", "已拒绝"],
    no_activity: ["هنوز فعالیتی ثبت نشده.", "No activity recorded yet.", "Активности пока не зафиксировано.", "尚无活动记录。"],
    tag_scan: ["اسکن", "Scan", "Скан", "扫描"],
    tag_score: ["امتیاز", "Score", "Оценка", "评分"],
    tag_buy: ["خرید", "Buy", "Покупка", "买入"],
    tag_sell: ["فروش", "Sell", "Продажа", "卖出"],
    tag_log: ["لاگ", "Log", "Лог", "日志"],
    me_foot: ["نقد: {cash} · ترید: {n} · وین‌ریت: {wr}", "Cash: {cash} · Trades: {n} · Win rate: {wr}", "Наличные: {cash} · Сделок: {n} · Процент побед: {wr}", "现金：{cash} · 交易：{n} · 胜率：{wr}"],
    topup_info: ["امروز شارژ کردی: ${used} · مانده‌ی امروز: ${rem}", "Topped up today: ${used} · Remaining today: ${rem}", "Пополнено сегодня: ${used} · Осталось сегодня: ${rem}", "今日已充值：${used} · 今日剩余：${rem}"],
    no_manual_pos: ["پوزیشن دستی بازی نداری — از هشدارها یا با آدرس mint بخر.", "You have no open manual position — buy from the alerts or with a mint address.", "У вас нет открытых ручных позиций — купите из оповещений или по адресу mint.", "你没有手动持仓——可以从提醒中买入，或输入 mint 地址买入。"],
    sell_ph: ["مبلغ $ (خالی = همه)", "Amount $ (empty = all)", "Сумма $ (пусто = всё)", "金额 $（空 = 全部）"],
    sell_btn: ["📤 فروش", "📤 Sell", "📤 Продать", "📤 卖出"],
    no_manual_trades: ["هنوز ترید دستی‌ای نداری.", "You have no manual trades yet.", "У вас пока нет ручных сделок.", "你还没有手动交易。"],
    my_trades: ["تریدهای من", "My trades", "Мои сделки", "我的交易"],
    err_prefix: ["خطا: {e}", "Error: {e}", "Ошибка: {e}", "错误：{e}"],
    manual_only_alert: ["ترید دستی فقط از داخل مینی‌اپ تلگرام ممکنه.", "Manual trading is only possible inside the Telegram mini-app.", "Ручная торговля возможна только внутри мини-приложения Telegram.", "手动交易只能在 Telegram 小程序内进行。"],
    enter_mint_first: ["اول آدرس mint رو بده.", "Enter a mint address first.", "Сначала введите адрес mint.", "请先输入 mint 地址。"],
    done: ["✅ انجام شد.", "✅ Done.", "✅ Готово.", "✅ 完成。"],
    buy10: ["🛒 خرید $10", "🛒 Buy $10", "🛒 Купить на $10", "🛒 买入 $10"],
    alert_5m: ["۵دقیقه", "5m", "5м", "5分钟"],
    radar_word: ["رادار", "Radar", "Радар", "雷达"],
    source_word: ["منبع", "Source", "Источник", "来源"],
    no_alerts: ["هنوز هشداری ثبت نشده — با اولین خرید تمرینی اینجا میاد.", "No alert recorded yet — it will appear with the first practice buy.", "Оповещений пока нет — они появятся при первой учебной покупке.", "尚无提醒记录——第一次模拟买入时会出现。"],
    league_mori: ["👤 موری (تو)", "👤 Mori (you)", "👤 Мори (вы)", "👤 Mori（你）"],
    league_conservative: ["🛡️ محافظه‌کار", "🛡️ Conservative", "🛡️ Консервативная", "🛡️ 保守型"],
    league_balanced: ["⚖️ متعادل", "⚖️ Balanced", "⚖️ Сбалансированная", "⚖️ 平衡型"],
    league_aggressive: ["🔥 پرریسک", "🔥 Aggressive", "🔥 Агрессивная", "🔥 激进型"],
    movers_empty: ["داده‌ای نیست — اول یه mint به واچ‌لیست اضافه کن.", "No data — add a mint to the watchlist first.", "Нет данных — сначала добавьте mint в список наблюдения.", "暂无数据——请先将 mint 添加到关注列表。"],
    sum_today: ["📅 امروز: {date}", "📅 Today: {date}", "📅 Сегодня: {date}", "📅 今天：{date}"],
    sum_today_none: ["📅 امروز: هنوز اسکن امروز ثبت نشده", "📅 Today: no scan recorded today yet", "📅 Сегодня: сканирование за сегодня ещё не зафиксировано", "📅 今天：今日尚无扫描记录"],
    delete_btn: ["حذف ✕", "Delete ✕", "Удалить ✕", "删除 ✕"],
    mint_watch_empty: ["واچ‌لیست mint خالیه.", "The mint watchlist is empty.", "Список наблюдения mint пуст.", "Mint 关注列表为空。"],
    wallet_watch_empty: ["واچ‌لیست اسمارت‌مانی خالیه — تا وقتی خالیه، این قابلیت خاموشه.", "The smart-money watchlist is empty — while it's empty, this feature is off.", "Список наблюдения смарт-мани пуст — пока он пуст, функция выключена.", "聪明钱关注列表为空——为空时此功能关闭。"],
    watchlist_hint: ["⚠️ تغییر واچ‌لیست فقط از داخل مینی‌اپ تلگرام ممکنه (نیاز به احراز هویت تلگرام داره) — این صفحه فقط نمایش می‌ده.", "⚠️ The watchlist can only be changed inside the Telegram mini-app (it needs Telegram authentication) — this page is view-only.", "⚠️ Список наблюдения можно менять только внутри мини-приложения Telegram (нужна аутентификация Telegram) — эта страница только для просмотра.", "⚠️ 关注列表只能在 Telegram 小程序内修改（需要 Telegram 身份验证）——此页面仅供查看。"],
    watchlist_only_alert: ["تغییر واچ‌لیست فقط از داخل مینی‌اپ تلگرام ممکنه.", "The watchlist can only be changed inside the Telegram mini-app.", "Список наблюдения можно менять только внутри мини-приложения Telegram.", "关注列表只能在 Telegram 小程序内修改。"],
    radar_enter_mint: ["اول آدرس mint رو بده.", "Enter a mint address first.", "Сначала введите адрес mint.", "请先输入 mint 地址。"],
    radar_checking: ["⏳ در حال بررسی…", "⏳ Checking…", "⏳ Проверка…", "⏳ 检查中…"],
    radar_score_word: ["امتیاز", "Score", "Балл", "评分"],
    radar_disclaimer: ["⚠️ این امتیاز فقط یک هیوریستیکه — امن بودن یعنی «مشکلی پیدا نشد»، نه «سود می‌کنه».", "⚠️ This score is just a heuristic — “safe” means “no problem found”, not “it will profit”.", "⚠️ Этот балл — лишь эвристика: «безопасно» значит «проблем не найдено», а не «принесёт прибыль».", "⚠️ 此评分只是一个启发式指标——“安全”意味着“未发现问题”，而不是“会盈利”。"],
    band_safe: ["نسبتاً امن", "Relatively safe", "Относительно безопасно", "相对安全"],
    band_caution: ["احتیاط", "Caution", "Осторожно", "谨慎"],
    band_danger: ["خطرناک", "Dangerous", "Опасно", "危险"],
    rule_buy_cond: ["شرط خرید", "Buy condition", "Условие покупки", "买入条件"],
    rule_buy_cond_val: ["گذشتن از همه‌ی فیلترها", "Passing every filter", "Прохождение всех фильтров", "通过全部筛选"],
    rule_sl: ["حد ضرر", "Stop-loss", "Стоп-лосс", "止损"],
    rule_tp: ["حد سود", "Take-profit", "Тейк-профит", "止盈"],
    rule_size: ["حجم هر معامله", "Trade size", "Размер сделки", "每笔交易金额"],
    rule_max_hold: ["حداکثر زمان نگهداری", "Max hold time", "Макс. время удержания", "最长持有时间"],
    rule_min_liq: ["حداقل نقدینگی توکن", "Min token liquidity", "Мин. ликвидность токена", "代币最低流动性"],
    rule_scan_interval: ["فاصله اسکن بازار", "Market scan interval", "Интервал сканирования рынка", "市场扫描间隔"],
    token_link: ["صفحه‌ی توکن ↗", "Token page ↗", "Страница токена ↗", "代币页面 ↗"],
    my_orders_h: ["📋 سفارش‌های لیمیت من", "📋 My limit orders", "📋 Мои лимитные ордера", "📋 我的限价单"],
    my_alerts_h: ["🔔 هشدارهای قیمت من", "🔔 My price alerts", "🔔 Мои оповещения о цене", "🔔 我的价格提醒"],
    no_my_orders: ["سفارش لیمیت بازی نداری.", "No open limit orders.", "Нет открытых лимитных ордеров.", "没有未完成的限价单。"],
    no_my_alerts: ["هشدار قیمتی نداری.", "No price alerts.", "Нет оповещений о цене.", "没有价格提醒。"],
    cancel_btn: ["لغو ✕", "Cancel ✕", "Отменить ✕", "取消 ✕"],
    buy_side: ["خرید", "Buy", "Покупка", "买入"],
    sell_side: ["فروش", "Sell", "Продажа", "卖出"],
    at_price: ["در قیمت", "at", "по цене", "价格"],
    above_word: ["بالاتر از", "above", "выше", "高于"],
    below_word: ["پایین‌تر از", "below", "ниже", "低于"],
    rules_summary: ["حد ضرر {sl} · حد سود {tp} · تریلینگ {tr}", "SL {sl} · TP {tp} · Trailing {tr}", "СЛ {sl} · ТП {tp} · Трейлинг {tr}", "止损 {sl} · 止盈 {tp} · 移动 {tr}"],
    off_word: ["خاموش", "off", "выкл", "关"],
    metas_h: ["🔥 متاهای ترند", "🔥 Trending metas", "🔥 Трендовые меты", "🔥 热门叙事"],
    metas_sub: ["روایت‌های داغ بازار میم‌کوین‌ها در DexScreener — فقط برای دیدن حال‌وهوای بازار، نه سیگنال خرید.", "Hot meme-coin narratives on DexScreener — market mood only, not a buy signal.", "Горячие нарративы мемкоинов на DexScreener — только настроение рынка, не сигнал к покупке.", "DexScreener 上的热门迷因叙事——仅供了解市场情绪，不是买入信号。"],
    meta_mcap: ["مارکت‌کپ", "Market cap", "Капитализация", "市值"],
    meta_tokens: ["{n} توکن", "{n} tokens", "{n} токенов", "{n} 个代币"],
    meta_volume: ["حجم", "Volume", "Объём", "成交量"],
    boosted_title: ["🚀 بوست پولی — برای دیده‌شدن این کوین پول پرداخت شده؛ احتیاط کن", "🚀 Paid boost — someone paid to promote this coin; be careful", "🚀 Платный буст — за продвижение этой монеты заплатили; будьте осторожны", "🚀 付费推广——有人付费推广该代币；请谨慎"],
    minutes_word: ["دقیقه", "minutes", "минут", "分钟"],
    seconds_word: ["ثانیه", "seconds", "секунд", "秒"]
  };
  var lang = "fa";
  function t(key) {
    var e = STR[key];
    if (!e) return key;
    return e[LANGS.indexOf(lang)] || e[0];
  }
  function tf(key, vars) {
    var s = t(key);
    for (var k in vars) s = s.split("{" + k + "}").join(String(vars[k]));
    return s;
  }
  /* Persian source -> key (for static HTML text + API labels) */
  var FA2KEY = {};
  Object.keys(STR).forEach(function (k) {
    var fa = STR[k][0];
    if (!(fa in FA2KEY)) FA2KEY[fa] = k;
  });
  function trFa(s) {
    if (lang === "fa" || s == null) return s;
    var k = FA2KEY[String(s).trim()];
    return k ? t(k) : s;
  }
  function detectLang() {
    try {
      var saved = window.localStorage.getItem("memeify-lang");
      if (LANGS.indexOf(saved) >= 0) return saved;
    } catch (e) {}
    var cand = "";
    try {
      if (tg && tg.initDataUnsafe && tg.initDataUnsafe.user)
        cand = tg.initDataUnsafe.user.language_code || "";
    } catch (e) {}
    if (!cand) cand = navigator.language || "";
    cand = String(cand).toLowerCase();
    for (var i = 0; i < LANGS.length; i++)
      if (cand.indexOf(LANGS[i]) === 0) return LANGS[i];
    return "fa";
  }
  lang = detectLang();

  var origText = new WeakMap();
  function applyStatic() {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "fa" ? "rtl" : "ltr";
    document.title = window.__majorsMode
      ? t("brand_coin") + " — " + (COMPACT ? "Mini App" : "Panel")
      : t(COMPACT ? "title_app" : "title_dash");
    var walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    var nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    nodes.forEach(function (n) {
      if (!origText.has(n)) origText.set(n, n.nodeValue);
      var orig = origText.get(n);
      var trimmed = orig.trim();
      if (!trimmed) return;
      var key = FA2KEY[trimmed];
      if (key) {
        var lead = orig.slice(0, orig.indexOf(trimmed));
        var tail = orig.slice(orig.indexOf(trimmed) + trimmed.length);
        n.nodeValue = lead + t(key) + tail;
      }
    });
    if (window.__majorsMode) {
      var bn = document.getElementById("brand-name");
      if (bn) bn.textContent = t("brand_coin");
      var bt = document.getElementById("brand-tagline");
      if (bt) bt.textContent = t("tagline_coin");
      var ms = document.getElementById("me-sub");
      if (ms) ms.textContent = t("me_sub_coin");
    }
    document.querySelectorAll("input[placeholder]").forEach(function (inp) {
      if (!inp.dataset.origPh) inp.dataset.origPh = inp.placeholder;
      inp.placeholder = trFa(inp.dataset.origPh);
    });
    document.querySelectorAll(".lang-switch button").forEach(function (b) {
      var active = b.getAttribute("data-lang") === lang;
      b.classList.toggle("active", active);
      b.setAttribute("aria-pressed", active ? "true" : "false");
    });
  }
  function setLang(next) {
    if (LANGS.indexOf(next) < 0 || next === lang) { applyStatic(); return; }
    lang = next;
    try { window.localStorage.setItem("memeify-lang", lang); } catch (e) {}
    applyStatic();
    loadAll();
  }

  function $(id) { return document.getElementById(id); }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function unknown() { return lang === "fa" ? "؟" : "?"; }
  function fmtPrice(p) {
    if (p == null || p === "" || isNaN(Number(p))) return unknown();
    var v = Number(p);
    return v < 0.01 ? "$" + v.toFixed(8) : "$" + v.toLocaleString("en-US", { maximumFractionDigits: 4 });
  }
  function fmtUsd(v, digits) {
    if (v == null || isNaN(Number(v))) return unknown();
    return "$" + Number(v).toLocaleString("en-US", {
      minimumFractionDigits: digits == null ? 2 : digits,
      maximumFractionDigits: digits == null ? 2 : digits
    });
  }
  function fmtSigned(v, digits) {
    if (v == null || isNaN(Number(v))) return unknown();
    var n = Number(v);
    var sign = n > 0 ? "+" : (n < 0 ? "−" : "");
    return sign + "$" + Math.abs(n).toLocaleString("en-US", {
      minimumFractionDigits: digits == null ? 2 : digits,
      maximumFractionDigits: digits == null ? 2 : digits
    });
  }
  function fmtPct(v, signed) {
    if (v == null || isNaN(Number(v))) return unknown();
    var n = Number(v);
    return (signed && n > 0 ? "+" : (signed && n < 0 ? "−" : "")) + Math.abs(n).toFixed(1) + (lang === "fa" ? "٪" : "%");
  }
  function fmtDateTime(iso, withYear) {
    if (!iso) return unknown();
    var d = new Date(iso);
    if (isNaN(d.getTime())) return esc(String(iso));
    var opts = { timeZone: "Asia/Tehran", day: "numeric", month: "long",
                 hour: "2-digit", minute: "2-digit" };
    if (withYear) opts.year = "numeric";
    return d.toLocaleString(LOCALES[lang], opts);
  }
  function fmtDate(iso) {
    if (!iso) return "";
    var d = new Date(iso);
    if (isNaN(d.getTime())) return "";
    return d.toLocaleString(LOCALES[lang], { timeZone: "Asia/Tehran", day: "numeric", month: "long" });
  }
  function shortAddr(a) {
    a = String(a || "");
    return a.length > 14 ? a.slice(0, 6) + "…" + a.slice(-4) : a;
  }
  function tokenLink(mint, labelHtml) {
    if (!mint) return labelHtml;
    return "<a class='token-link' href='/token?mint=" + encodeURIComponent(mint) + "'>"
      + labelHtml + "</a>";
  }
  /* Whole-card navigation to the token page (closed trades + open
     positions, like movers/alerts/watchlist). Inner links/buttons/
     inputs keep their own behaviour. */
  function cardAttrs(mint) {
    if (!mint) return "";
    return " data-token-mint='" + esc(mint) + "' role='link' tabindex='0'";
  }
  function bindCardNav() {
    if (bindCardNav.done) return;
    bindCardNav.done = true;
    document.addEventListener("click", function (ev) {
      if (ev.target.closest("a,button,input,select,textarea,label")) return;
      var card = ev.target.closest("[data-token-mint]");
      if (card) location.href = "/token?mint="
        + encodeURIComponent(card.getAttribute("data-token-mint"));
    });
    document.addEventListener("keydown", function (ev) {
      if (ev.key !== "Enter" && ev.key !== " ") return;
      var card = ev.target.closest && ev.target.closest("[data-token-mint]");
      if (card && ev.target === card) {
        ev.preventDefault();
        location.href = "/token?mint="
          + encodeURIComponent(card.getAttribute("data-token-mint"));
      }
    });
  }
  /* enrichment decoration (icon_url / boosted may be absent on old
     records — then rows render exactly as before) */
  var MAJOR_SYMBOLS = {BTC:1,ETH:1,SOL:1,BNB:1,XRP:1,DOGE:1,ADA:1,TRX:1,
    LINK:1,AVAX:1,SUI:1,DOT:1,LTC:1,BCH:1,NEAR:1,UNI:1,ATOM:1,ETC:1,
    XLM:1,FIL:1};
  function coinIconUrl(rec) {
    var mint = rec && rec.mint ? String(rec.mint) : "";
    if (mint.indexOf("MAJOR:") === 0) {
      var sym = mint.slice(6).toUpperCase();
      if (MAJOR_SYMBOLS[sym]) return "/static/coins/" + sym.toLowerCase() + ".png";
    }
    if (rec && rec.chain === "majors" && rec.symbol
        && MAJOR_SYMBOLS[String(rec.symbol).toUpperCase()]) {
      return "/static/coins/" + String(rec.symbol).toLowerCase() + ".png";
    }
    if (rec && rec.icon_url && /^https:\/\//.test(rec.icon_url)) {
      return rec.icon_url;
    }
    return "/static/coins/generic.png";
  }
  function tokenIcon(rec) {
    return "<img class='tok-icon' src='" + esc(coinIconUrl(rec))
      + "' alt='' loading='lazy' referrerpolicy='no-referrer' "
      + "onerror=\"this.onerror=null;this.src='/static/coins/generic.png'\">";
  }
  function boostBadge(rec) {
    if (!rec || !rec.boosted) return "";
    return " <span class='boost-badge' title='" + esc(t("boosted_title")) + "'>🚀</span>";
  }
  function fmtCompactUsd(v) {
    if (v == null || isNaN(Number(v))) return unknown();
    var n = Number(v), a = Math.abs(n);
    if (a >= 1e9) return "$" + (n / 1e9).toFixed(2) + "B";
    if (a >= 1e6) return "$" + (n / 1e6).toFixed(2) + "M";
    if (a >= 1e3) return "$" + (n / 1e3).toFixed(1) + "K";
    return fmtUsd(n, 0);
  }
  function rulesSummary(pos) {
    if (!pos || (pos.sl_pct == null && pos.tp_pct == null && !pos.trailing_pct)) return "";
    return tf("rules_summary", {
      sl: pos.sl_pct == null ? "—" : fmtPct(pos.sl_pct, true),
      tp: pos.tp_pct == null ? "—" : fmtPct(pos.tp_pct, true),
      tr: pos.trailing_pct ? fmtPct(pos.trailing_pct) : t("off_word")
    });
  }
  function radarClass(score) {
    if (score == null) return "";
    return score >= 80 ? "radar-safe" : score >= 50 ? "radar-caution" : "radar-danger";
  }
  function reasonText(r) {
    var m = { stop_loss: "reason_sl", take_profit: "reason_tp", max_hold: "reason_mh",
              manual: "reason_manual", manual_partial: "reason_manual_partial" };
    return m[r] ? t(m[r]) : (r || "");
  }

  function api(path, opts) {
    opts = opts || {};
    opts.headers = opts.headers || {};
    if (initData) opts.headers["X-Telegram-Init-Data"] = initData;
    return fetch(path, opts).then(function (r) { return r.json(); });
  }

  function setStatus(msg, ok) {
    var el = $("refresh-note");
    if (el) { el.textContent = msg; el.className = ok === false ? "note err" : "note"; }
  }

  /* ---------- status: hero + positions + stats + trades ---------- */
  function renderStatus(d) {
    var s = d.stats || {};
    var set = function (id, v) { var el = $(id); if (el) el.textContent = v; };
    var equity = Number(s.equity_usd || 0);
    var start = Number(s.starting_balance_usd || 110);
    var pnl = equity - start;
    set("hero-equity", fmtUsd(equity));
    var pnlEl = $("hero-pnl");
    if (pnlEl) {
      pnlEl.textContent = fmtSigned(pnl) + " (" + fmtPct(s.total_return_pct, true) + ")";
      pnlEl.className = "pnl tnum " + (pnl >= 0 ? "gain" : "loss");
    }
    set("hero-foot", tf("hero_foot", { start: fmtUsd(start),
      time: fmtDateTime(new Date().toISOString(), true) }));
    set("stat-trades", String(s.trades || 0));
    set("stat-winrate", fmtPct(s.win_rate_pct));
    set("stat-best", fmtSigned(s.best_trade_usd));
    set("stat-worst", fmtSigned(s.worst_trade_usd));
    var al = $("alerts-state");
    if (al) al.textContent = d.alerts_on ? t("alerts_on") : t("alerts_off");

    var box = $("positions-box");
    if (box) {
      if (!d.positions || !d.positions.length) {
        box.innerHTML = '<div class="empty"><b>' + esc(t("no_open_pos")) + '</b>'
          + '<p>' + esc(t("no_open_pos_p")) + '</p></div>';
      } else {
        box.innerHTML = '<section class="card"><h2>' + esc(t("open_positions")) + '</h2>' + d.positions.map(function (p) {
          var cls = (p.pnl_usd || 0) >= 0 ? "gain" : "loss";
          var score = (p.radar_score == null) ? "—" : p.radar_score;
          return "<div class='poscard clickable'" + cardAttrs(p.mint) + "><div class='row1'><span class='sym tnum'>" + tokenIcon(p) + tokenLink(p.mint, esc(p.symbol || "?")) + (p.source === 'copy' ? ' 🐋' : '') + (p.chain === 'bsc' ? ' 🟡BSC' : '') + boostBadge(p) + "</span>"
            + "<span class='badge'>" + esc(t("entry_score")) + " <span class='tnum'>" + score + "</span></span></div>"
            + "<div class='posgrid'>"
            + "<div><div class='lbl'>" + esc(t("size_lbl")) + "</div><div class='val tnum'>" + fmtUsd(p.size_usd) + "</div></div>"
            + "<div><div class='lbl'>" + esc(t("entry_price")) + "</div><div class='val tnum'>" + fmtPrice(p.entry_price) + "</div></div>"
            + "<div><div class='lbl'>" + esc(t("live_price")) + "</div><div class='val tnum'>" + fmtPrice(p.current_price_usd) + "</div></div>"
            + "<div><div class='lbl'>" + esc(t("float_pnl")) + "</div><div class='val tnum " + cls + "'>" + fmtSigned(p.pnl_usd) + " (" + fmtPct(p.pnl_pct, true) + ")</div></div>"
            + "</div></div>";
        }).join("") + "</section>";
      }
    }

    var trEl = $("trades-list");
    if (trEl) {
      if (!d.trades || !d.trades.length) {
        trEl.innerHTML = '<p class="sub">' + esc(t("no_closed")) + '</p>';
      } else {
        trEl.innerHTML = d.trades.map(function (tr) {
          var cls = (tr.pnl_usd || 0) > 0 ? "gain" : "loss";
          var score = (tr.radar_score == null) ? "—" : tr.radar_score;
          return "<div class='trade clickable'" + cardAttrs(tr.mint) + "><div class='row1'><span class='sym tnum'>" + tokenIcon(tr) + tokenLink(tr.mint, esc(tr.symbol || "?")) + (tr.source === 'copy' ? ' 🐋' : '') + (tr.chain === 'bsc' ? ' 🟡BSC' : '') + boostBadge(tr) + "</span>"
            + "<span class='pnlv " + cls + " tnum'>" + fmtSigned(tr.pnl_usd) + " (" + fmtPct(tr.pnl_pct, true) + ")</span></div>"
            + "<div class='meta'>" + esc(reasonText(tr.reason)) + " · " + esc(t("entry_score")) + " <span class='tnum'>" + score + "</span> · " + esc(t("volume_lbl")) + " <span class='tnum'>" + fmtUsd(tr.size_usd) + "</span></div>"
            + "<div class='prices'>" + esc(t("entry_word")) + " <span class='tnum'>" + fmtPrice(tr.entry_price) + "</span> ← " + esc(t("exit_word")) + " <span class='tnum'>" + fmtPrice(tr.exit_price) + "</span> · " + fmtDateTime(tr.closed_at) + "</div>"
            + (tr.mint ? "<a href='https://dexscreener.com/solana/" + esc(tr.mint) + "' target='_blank' rel='noopener'>DexScreener</a>" : "") + "</div>";
        }).join("");
      }
    }
  }

  /* ---------- equity chart (SVG, replica style) ---------- */
  function renderChart(d) {
    var box = $("equity-chart");
    if (!box) return;
    var pts = d.points || [];
    if (pts.length < 2) {
      box.innerHTML = '<p class="sub">' + esc(t("chart_empty")) + '</p>';
      return;
    }
    var W = 700, H = 176, PAD_TOP = 8, PAD_BOT = 22;
    var vals = pts.map(function (p) { return Number(p.equity); });
    var lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals);
    if (hi - lo < 1) { hi = lo + 1; }
    var span = hi - lo;
    lo -= span * 0.15; hi += span * 0.15;
    function y(v) { return PAD_TOP + (hi - v) / (hi - lo) * (H - PAD_TOP - PAD_BOT); }
    function x(i) { return pts.length === 1 ? W / 2 : i / (pts.length - 1) * W; }
    var ticks = [];
    for (var k = 0; k < 4; k++) {
      var tv = lo + (hi - lo) * (3 - k) / 3;
      ticks.push(tv);
    }
    var svg = '<svg class="chart" viewBox="0 0 700 176" preserveAspectRatio="none" dir="ltr" role="img" aria-label="' + esc(t("chart_aria")) + '">';
    ticks.forEach(function (tv) {
      var yy = y(tv).toFixed(1);
      svg += '<line x1="0" y1="' + yy + '" x2="700" y2="' + yy + '" stroke="var(--border)" stroke-dasharray="3 3"/>';
      svg += '<text x="694" y="' + (Number(yy) - 3).toFixed(1) + '" font-size="11" fill="var(--dim)" text-anchor="end">$' + Math.round(tv) + '</text>';
    });
    var firstD = fmtDate(pts[0].t), lastD = fmtDate(pts[pts.length - 1].t);
    svg += '<text x="30" y="172" font-size="11" fill="var(--dim)" text-anchor="middle">' + esc(firstD) + '</text>';
    svg += '<text x="670" y="172" font-size="11" fill="var(--dim)" text-anchor="middle">' + esc(lastD) + '</text>';
    var line = pts.map(function (p, i) { return x(i).toFixed(1) + "," + y(Number(p.equity)).toFixed(1); }).join(" ");
    svg += '<polyline fill="none" stroke="var(--accent)" stroke-width="2.5" points="' + line + '"/>';
    svg += '<g fill="var(--accent)">';
    pts.forEach(function (p, i) {
      svg += '<circle cx="' + x(i).toFixed(1) + '" cy="' + y(Number(p.equity)).toFixed(1) + '" r="3"/>';
    });
    svg += '</g></svg>';
    box.innerHTML = svg;
  }

  /* ---------- scorings ---------- */
  var COMP_KEYS = {
    mint_revoked: "comp_mint_revoked", freeze_revoked: "comp_freeze_revoked",
    lp_safe: "comp_lp_safe", concentration: "comp_concentration",
    insiders: "comp_insiders", liquidity: "comp_liquidity", activity: "comp_activity"
  };
  function compLabel(name) { return COMP_KEYS[name] ? t(COMP_KEYS[name]) : name; }
  function renderScores(d) {
    var el = $("scores-list");
    if (!el) return;
    var list = d.scores || [];
    if (!list.length) {
      el.innerHTML = '<p class="sub">' + esc(t("no_scores")) + '</p>';
      return;
    }
    el.innerHTML = list.map(function (s) {
      var badge = s.passed ? '<span class="badge buy">' + esc(t("badge_buy")) + '</span>'
                           : '<span class="badge">' + esc(t("badge_rejected")) + '</span>';
      var bars = (s.components || []).map(function (c) {
        var pct = c.max ? Math.max(0, Math.min(100, c.points / c.max * 100)) : 0;
        return "<div class='bar-row'><span class='bl'>" + esc(compLabel(c.name)) + "</span>"
          + "<div class='bar-track'><div class='bar-fill' style='width:" + pct.toFixed(0) + "%'></div></div>"
          + "<span class='bar-val tnum'>" + c.points + "/" + c.max + "</span></div>";
      }).join("");
      return "<div class='cand'><div class='head'><span class='sym tnum' style='font-weight:700'>"
        + tokenIcon(s) + tokenLink(s.mint, esc(s.symbol || "?")) + boostBadge(s) + "</span><span><span class='tot tnum'>" + (s.score == null ? unknown() : s.score)
        + "</span> " + badge + "</span></div>" + bars + "</div>";
    }).join("");
  }

  /* ---------- activity ---------- */
  function activityText(s) {
    s = String(s || "");
    if (lang === "fa") return s;
    /* known Persian fragments embedded by the API in otherwise-Latin lines */
    return s.split("رد شد").join(t("badge_rejected"))
            .split("حد ضرر").join(t("reason_sl"))
            .split("حد سود").join(t("reason_tp"))
            .split("پایان زمان").join(t("reason_mh"));
  }
  function renderActivity(d) {
    var el = $("activity-list");
    if (!el) return;
    var list = d.events || [];
    if (!list.length) { el.innerHTML = '<p class="sub">' + esc(t("no_activity")) + '</p>'; return; }
    el.innerHTML = list.map(function (e) {
      return "<div class='act'><span class='kind'>" + esc(trFa(e.tag || "")) + "</span>"
        + "<span class='msg tnum'>" + esc(activityText(e.text)) + "</span>"
        + "<span class='dt'>" + (e.time ? fmtDateTime(e.time) : "—") + "</span></div>";
    }).join("");
  }

  /* ---------- rules (labels/values arrive in Persian from the API) ---------- */
  function ruleValue(v) {
    v = String(v == null ? "" : v);
    if (lang === "fa") return v;
    var whole = trFa(v);
    if (whole !== v) return whole;
    return v.replace(/٪/g, "%")
            .split("دقیقه").join(t("minutes_word"))
            .split("ثانیه").join(t("seconds_word"));
  }
  function renderRules(d) {
    var el = $("rules-list");
    if (!el) return;
    var rows = d.rules || [];
    el.innerHTML = rows.map(function (r) {
      return "<div class='rule'><dt>" + esc(trFa(r.label)) + "</dt><dd class='tnum'>" + esc(ruleValue(r.value)) + "</dd></div>";
    }).join("");
  }

  /* ---------- my portfolio (Mini App only, initData auth) ---------- */
  function renderMe(d) {
    var sec = $("me-section");
    if (!sec) return;
    sec.style.display = "";
    var s = d.stats || {};
    var set = function (id, v) { var el = $(id); if (el) el.textContent = v; };
    var equity = Number(s.equity_usd || 0);
    var start = Number(s.starting_balance_usd || 110);
    var pnl = equity - start;
    set("me-equity", fmtUsd(equity));
    var pnlEl = $("me-pnl");
    if (pnlEl) {
      pnlEl.textContent = fmtSigned(pnl) + " (" + fmtPct(s.total_return_pct, true) + ")";
      pnlEl.className = "pnl tnum " + (pnl >= 0 ? "gain" : "loss");
    }
    set("me-foot", tf("me_foot", { cash: fmtUsd(s.cash_usd), n: (s.trades || 0),
      wr: fmtPct(s.win_rate_pct) }));
    var tp = d.topup || {};
    var ti = $("topup-info");
    if (ti) ti.textContent = tf("topup_info", { used: (tp.today_used_usd || 0),
      rem: (tp.today_remaining_usd == null ? unknown() : tp.today_remaining_usd) });
    var tb = $("topup-btn");
    if (tb) tb.disabled = !(tp.today_remaining_usd > 0);

    var posEl = $("me-positions");
    if (posEl) {
      if (!d.positions || !d.positions.length) {
        posEl.innerHTML = "<p class='sub'>" + esc(t("no_manual_pos")) + "</p>";
      } else {
        posEl.innerHTML = d.positions.map(function (p) {
          var cls = (p.pnl_usd || 0) >= 0 ? "gain" : "loss";
          var summary = rulesSummary(p);
          return "<div class='poscard clickable'" + cardAttrs(p.mint) + "><div class='row1'><span class='sym tnum'>"
            + tokenIcon(p) + tokenLink(p.mint, esc(p.symbol || "?")) + (p.source === 'copy' ? ' 🐋' : '') + (p.chain === 'bsc' ? ' 🟡BSC' : '') + boostBadge(p) + "</span><span class='tnum " + cls + "'>"
            + fmtSigned(p.pnl_usd) + " (" + fmtPct(p.pnl_pct, true) + ")</span></div>"
            + "<div class='posgrid'><div><div class='lbl'>" + esc(t("size_lbl")) + "</div><div class='val tnum'>"
            + fmtUsd(p.size_usd) + "</div></div><div><div class='lbl'>" + esc(t("live_price")) + "</div><div class='val tnum'>"
            + fmtPrice(p.current_price_usd) + "</div></div></div>"
            + (summary ? "<div class='meta dim small' style='margin-top:6px'>" + esc(summary) + "</div>" : "")
            + "<div class='row' style='margin-top:8px'><input type='text' class='sell-amount' "
            + "placeholder='" + esc(t("sell_ph")) + "' dir='ltr' style='max-width:140px'>"
            + "<button class='action sell-btn' data-mint='" + esc(p.mint || "") + "'>" + esc(t("sell_btn")) + "</button></div></div>";
        }).join("");
      }
    }
    var ordEl = $("me-orders");
    if (ordEl) {
      var orders = d.limit_orders || [];
      ordEl.innerHTML = orders.length ? orders.map(function (o) {
        return "<div class='mini-row'><span><b>" + esc(t(o.side === "sell" ? "sell_side" : "buy_side"))
          + "</b> " + tokenLink(o.mint, esc(o.symbol || shortAddr(o.mint)))
          + " <span class='tnum'>" + fmtUsd(o.usd) + "</span> " + esc(t("at_price"))
          + " <span class='tnum'>" + fmtPrice(o.trigger_price) + "</span></span>"
          + "<button class='mini-btn cancel-order-btn' data-id='" + esc(String(o.id)) + "'>"
          + esc(t("cancel_btn")) + "</button></div>";
      }).join("") : "<p class='sub'>" + esc(t("no_my_orders")) + "</p>";
    }
    var alEl = $("me-alerts");
    if (alEl) {
      var alerts = d.price_alerts || [];
      alEl.innerHTML = alerts.length ? alerts.map(function (a) {
        return "<div class='mini-row'><span>🔔 " + tokenLink(a.mint, esc(a.symbol || shortAddr(a.mint)))
          + " " + esc(t(a.direction === "below" ? "below_word" : "above_word"))
          + " <span class='tnum'>" + fmtPrice(a.target_price) + "</span></span>"
          + "<button class='mini-btn delete-alert-btn' data-id='" + esc(String(a.id)) + "'>"
          + esc(t("delete_btn")) + "</button></div>";
      }).join("") : "<p class='sub'>" + esc(t("no_my_alerts")) + "</p>";
    }
    var trEl = $("me-trades");
    if (trEl) {
      if (!d.trades || !d.trades.length) {
        trEl.innerHTML = "<p class='sub'>" + esc(t("no_manual_trades")) + "</p>";
      } else {
        trEl.innerHTML = "<h2 style='font-size:14px;margin:10px 0 4px'>" + esc(t("my_trades")) + "</h2>" + d.trades.slice(0, 5).map(function (tr) {
          var cls = (tr.pnl_usd || 0) > 0 ? "gain" : "loss";
          return "<div class='trade clickable'" + cardAttrs(tr.mint) + "><div class='row1'><span class='sym tnum'>" + tokenIcon(tr) + tokenLink(tr.mint, esc(tr.symbol || "?")) + (tr.source === 'copy' ? ' 🐋' : '') + (tr.chain === 'bsc' ? ' 🟡BSC' : '') + boostBadge(tr) + "</span>"
            + "<span class='pnlv " + cls + " tnum'>" + fmtSigned(tr.pnl_usd) + " (" + fmtPct(tr.pnl_pct, true) + ")</span></div>"
            + "<div class='meta'>" + esc(reasonText(tr.reason)) + " · " + esc(t("volume_lbl")) + " <span class='tnum'>"
            + fmtUsd(tr.size_usd) + "</span> · " + fmtDateTime(tr.closed_at) + "</div></div>";
        }).join("");
      }
    }
  }

  function renderMajors(d) {
    var sec = $("majors-section"), list = $("majors-list");
    if (!sec || !list || d.mode !== "majors" || !d.majors) return;
    if (!window.__majorsMode) { window.__majorsMode = true; applyStatic(); }
    sec.style.display = "";
    var names = {BTC:"Bitcoin",ETH:"Ethereum",SOL:"Solana",BNB:"BNB",XRP:"XRP",DOGE:"Dogecoin",ADA:"Cardano",TRX:"TRON",LINK:"Chainlink",AVAX:"Avalanche",SUI:"Sui",DOT:"Polkadot",LTC:"Litecoin",BCH:"Bitcoin Cash",NEAR:"NEAR",UNI:"Uniswap",ATOM:"Cosmos",ETC:"Ethereum Classic",XLM:"Stellar",FIL:"Filecoin"};
    list.innerHTML = Object.keys(names).filter(function (s) { return d.majors[s]; }).map(function (s) {
      var m = d.majors[s], up = m.change24h_pct >= 0;
      return "<div class='row' style='justify-content:space-between;padding:6px 0;border-bottom:1px solid var(--border,#eee)'>" +
        "<a href='/chart?symbol=" + s + "' style='font-weight:600'>"
        + "<img class='tok-icon' src='/static/coins/" + s.toLowerCase() + ".png' alt='' loading='lazy' "
        + "onerror=\"this.onerror=null;this.src='/static/coins/generic.png'\"> "
        + names[s] + " ($" + s + ")</a>" +
        " <a href='/chart?symbol=" + s + "#analysis-card' title='Analysis'>🔍</a>" +
        "<span class='tnum'>$" + Number(m.price).toLocaleString(undefined,{maximumFractionDigits:2}) +
        " <b style='color:" + (up ? "#0a7d55" : "#d43a2f") + "'>" + (up ? "▲ +" : "▼ ") + Number(m.change24h_pct).toFixed(2) + "%</b></span></div>";
    }).join("");
    var inp = $("buy-mint-input");
    if (inp) inp.placeholder = "BTC / ETH / SOL …";
  }

  function loadMe() {
    if (!COMPACT || !initData) return Promise.resolve(null);
    return api("/api/me").then(function (d) {
      if (d.ok) { renderMe(d); renderMajors(d); }
      else { var n = $("me-note"); if (n) n.innerHTML = "<span class='note err'>" + esc(tf("err_prefix", { e: d.error || "?" })) + "</span>"; }
      return d;
    }).catch(function () { return null; });
  }

  function postTrade(path, body, noteEl) {
    if (!initData) { alert(t("manual_only_alert")); return Promise.resolve(null); }
    return api(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    }).then(function (d) {
      var note = noteEl || $("me-note");
      if (d.ok) {
        renderMe(d);
        if (note) note.innerHTML = "<span class='note'>" + esc(t("done")) + "</span>";
        loadAll();
      } else {
        if (note) note.innerHTML = "<span class='note err'>❌ " + esc(d.error || "?") + "</span>";
        else alert(tf("err_prefix", { e: d.error || "?" }));
      }
      return d;
    }).catch(function (e) {
      var note2 = noteEl || $("me-note");
      if (note2) note2.innerHTML = "<span class='note err'>" + esc(tf("err_prefix", { e: String(e) })) + "</span>";
      return null;
    });
  }

  function bindManualTrade() {
    var buyBtn = $("buy-btn");
    if (buyBtn) buyBtn.addEventListener("click", function () {
      var mint = (($("buy-mint-input") || {}).value || "").trim();
      var amt = (($("buy-amount-input") || {}).value || "").trim();
      if (!mint) { var n = $("me-note"); if (n) n.innerHTML = "<span class='note err'>" + esc(t("enter_mint_first")) + "</span>"; return; }
      var body = { mint: mint };
      if (amt) body.usd = Number(amt);
      postTrade("/api/buy", body).then(function (d) {
        if (d && d.ok) { $("buy-mint-input").value = ""; $("buy-amount-input").value = ""; }
      });
    });
    var topBtn = $("topup-btn");
    if (topBtn) topBtn.addEventListener("click", function () {
      postTrade("/api/topup", { usd: 100 });
    });
    document.addEventListener("click", function (ev) {
      var btn = ev.target.closest ? ev.target.closest(".buy-btn,.sell-btn,.cancel-order-btn,.delete-alert-btn") : null;
      if (!btn) return;
      if (!initData) { alert(t("manual_only_alert")); return; }
      if (btn.classList.contains("cancel-order-btn") || btn.classList.contains("delete-alert-btn")) {
        var rawId = btn.getAttribute("data-id");
        var id = /^\d+$/.test(rawId) ? Number(rawId) : rawId;
        var path = btn.classList.contains("cancel-order-btn")
          ? "/api/limit-orders/cancel" : "/api/price-alerts/delete";
        api(path, { method: "POST", headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ id: id }) })
          .then(function (d) {
            if (d.ok) loadMe();
            else alert(tf("err_prefix", { e: d.error || "?" }));
          }).catch(function (e) { alert(tf("err_prefix", { e: String(e) })); });
      } else if (btn.classList.contains("buy-btn")) {
        postTrade("/api/buy", { mint: btn.getAttribute("data-mint"), usd: 10 });
      } else if (btn.classList.contains("sell-btn")) {
        var card = btn.closest ? btn.closest(".poscard") : null;
        var inp = card ? card.querySelector(".sell-amount") : null;
        var amt = inp ? (inp.value || "").trim() : "";
        var body = { mint: btn.getAttribute("data-mint") };
        body.usd = amt ? Number(amt) : "all";
        postTrade("/api/sell", body);
      }
    });
  }

  /* ---------- alerts ---------- */
  function renderAlerts(d) {
    var el = $("alerts-list");
    if (!el) return;
    var list = d.alerts || [];
    if (!list.length) { el.innerHTML = '<p class="sub">' + esc(t("no_alerts")) + '</p>'; return; }
    el.innerHTML = list.slice(0, COMPACT ? 8 : 15).map(function (a) {
      var buyBtn = (COMPACT && initData && a.mint)
        ? " <button class='action buy-btn' data-mint='" + esc(a.mint) + "' style='padding:4px 10px;font-size:12px'>" + esc(t("buy10")) + "</button>" : "";
      var scoreTxt = (a.radar_score == null) ? unknown()
        : a.radar_score + "/" + (lang === "fa" ? "۱۰۰" : "100") + " — " + esc(trFa(a.radar_band_fa || ""));
      return "<div class='alert-card " + radarClass(a.radar_score) + "'>"
        + "<div class='alert-head'><b>" + tokenIcon(a) + tokenLink(a.mint, esc(a.name || "?") + " ($" + esc(a.symbol || "?") + ")") + boostBadge(a) + "</b>"
        + "<span class='dim small'>" + esc(a.time || "") + "</span></div>"
        + "<div class='small'>💵 " + fmtPrice(a.price_usd) + " &nbsp; 💧 " + fmtUsd(a.liquidity_usd, 0)
        + " &nbsp; 📊 " + esc(t("alert_5m")) + ": " + fmtUsd(a.volume_5m_usd, 0) + " &nbsp; 🏦 " + fmtUsd(a.market_cap_usd, 0) + "</div>"
        + "<div class='small'>🛡️ " + esc(t("radar_word")) + ": " + scoreTxt
        + " &nbsp; <span class='dim'>" + esc(t("source_word")) + ": " + esc(a.source || "") + " · " + shortAddr(a.mint) + "</span>" + buyBtn + "</div></div>";
    }).join("");
  }

  /* ---------- league ---------- */
  function renderLeague(d) {
    var el = $("league-body");
    if (!el) return;
    var rows = d.leaderboard || [];
    var medals = { 1: "🥇", 2: "🥈", 3: "🥉" };
    el.innerHTML = rows.map(function (e) {
      var cls = (e.total_return_pct || 0) >= 0 ? "gain" : "loss";
      var nameKey = "league_" + e.key;
      var name = STR[nameKey] ? t(nameKey) : (e.name_fa || e.key);
      var row = "<tr" + (e.key === "mori" ? " class='me'" : "") + "><td>" + (medals[e.rank] || e.rank + ".") + "</td>"
        + "<td><b>" + esc(name) + "</b></td>"
        + "<td class='tnum'>" + fmtUsd(e.equity_usd) + "</td>"
        + "<td class='tnum " + cls + "'>" + fmtPct(e.total_return_pct, true) + "</td>";
      if (!COMPACT) row += "<td class='tnum col-trades'>" + (e.trades || 0) + "</td>";
      row += "<td class='tnum'>" + fmtPct(e.win_rate_pct) + "</td>";
      if (!COMPACT) row += "<td class='tnum col-open'>" + (e.open_positions || 0) + "</td>";
      return row + "</tr>";
    }).join("");
  }

  /* ---------- movers ---------- */
  function renderMovers(d) {
    var el = $("movers-body");
    if (!el) return;
    var rows = d.movers || [];
    if (!rows.length) { el.innerHTML = '<tr><td colspan="' + (COMPACT ? 4 : 6) + '" class="dim">' + esc(t("movers_empty")) + '</td></tr>'; return; }
    el.innerHTML = rows.map(function (m) {
      var h24 = m.price_change_h24;
      var cls = (h24 == null) ? "" : (Number(h24) >= 0 ? "gain" : "loss");
      var row = "<tr><td class='col-coin'><b>" + tokenIcon(m) + tokenLink(m.mint, esc(m.symbol || "?")) + boostBadge(m) + "</b><br><span class='dim small'>" + esc(m.name || "") + "</span></td>"
        + "<td class='tnum'>" + fmtPrice(m.price_usd) + "</td>"
        + "<td class='tnum " + cls + "'>" + fmtPct(h24, true) + "</td>";
      if (!COMPACT) row += "<td class='tnum col-h1'>" + fmtPct(m.price_change_h1, true) + "</td>";
      row += "<td class='tnum col-vol'>" + fmtUsd(m.volume_h24_usd, 0) + "</td>";
      if (!COMPACT) row += "<td class='tnum col-liq'>" + fmtUsd(m.liquidity_usd, 0) + "</td>";
      return row + "</tr>";
    }).join("");
  }

  /* ---------- trending metas (DexScreener, fail-soft) ---------- */
  function renderMetas(d) {
    var sec = $("metas-section"), el = $("metas-list");
    if (!sec || !el) return;
    var rows = (d && d.metas) || [];
    if (!rows.length) { sec.style.display = "none"; el.innerHTML = ""; return; }
    sec.style.display = "";
    el.innerHTML = rows.map(function (m) {
      var chg = m.market_cap_change_h24_pct;
      var cls = (chg == null) ? "" : (Number(chg) >= 0 ? "gain" : "loss");
      var parts = [];
      if (m.market_cap != null)
        parts.push(esc(t("meta_mcap")) + " <span class='tnum'>" + fmtCompactUsd(m.market_cap) + "</span>");
      if (m.token_count != null)
        parts.push(esc(tf("meta_tokens", { n: m.token_count })));
      if (m.volume != null)
        parts.push(esc(t("meta_volume")) + " <span class='tnum'>" + fmtCompactUsd(m.volume) + "</span>");
      return "<div class='meta-row'><span class='meta-name'>"
        + (m.emoji ? "<span class='meta-emoji'>" + esc(m.emoji) + "</span> " : "")
        + "<b>" + esc(m.name || "?") + "</b></span>"
        + "<span class='meta-nums'><span class='tnum " + cls + "'>"
        + fmtPct(chg, true) + "</span>"
        + (parts.length ? "<span class='dim small'>" + parts.join(" · ") + "</span>" : "")
        + "</span></div>";
    }).join("");
  }

  /* ---------- summary ---------- */
  function renderSummary(d) {
    var daily = d.daily || {}, tt = d.totals || {};
    var set = function (id, v) { var el = $(id); if (el) el.textContent = v; };
    set("sum-date", daily.date ? tf("sum_today", { date: daily.date }) : t("sum_today_none"));
    set("sum-scanned", String(daily.scanned || 0));
    set("sum-passed", String(daily.passed || 0));
    set("sum-buys", String(daily.buys || 0));
    set("sum-closes", String(daily.closes || 0));
    set("sum-total-scanned", String(tt.scanned_all_time || 0));
    set("sum-total-alerts", String(tt.total_alerts || 0));
    set("sum-total-trades", String(tt.trades || 0));
    set("sum-winrate", fmtPct(tt.win_rate_pct));
  }

  /* ---------- watchlist ---------- */
  function renderWatchlist(d) {
    var mints = d.mints || [], wallets = d.wallets || [];
    var mEl = $("mint-watchlist");
    if (mEl) {
      var meta = d.mint_meta || {};
      mEl.innerHTML = mints.length ? mints.map(function (m) {
        var buyBtn = (COMPACT && initData)
          ? " <button class='action buy-btn' data-mint='" + esc(m) + "' style='padding:2px 8px;font-size:11px'>" + esc(t("buy10")) + "</button>" : "";
        return "<li>" + tokenIcon(meta[m]) + tokenLink(m, "<code>" + shortAddr(m) + "</code>") + boostBadge(meta[m]) + " <button class='mini-btn' data-type='mint' data-value='" + esc(m) + "'>" + esc(t("delete_btn")) + "</button>" + buyBtn + "</li>";
      }).join("") : "<li class='dim'>" + esc(t("mint_watch_empty")) + "</li>";
    }
    var wEl = $("wallet-watchlist");
    if (wEl) {
      wEl.innerHTML = wallets.length ? wallets.map(function (w) {
        return "<li><code>" + shortAddr(w) + "</code> <button class='mini-btn' data-type='wallet' data-value='" + esc(w) + "'>" + esc(t("delete_btn")) + "</button></li>";
      }).join("") : "<li class='dim'>" + esc(t("wallet_watch_empty")) + "</li>";
    }
    var hint = $("watchlist-hint");
    if (hint) hint.textContent = initData ? "" : t("watchlist_hint");
  }

  function postWatchlist(type, value, action) {
    return api("/api/watchlist", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ type: type, value: value, action: action || "add" })
    });
  }

  function bindWatchlist() {
    document.addEventListener("click", function (ev) {
      var btn = ev.target.closest ? ev.target.closest("[data-type][data-value]") : null;
      if (!btn || !btn.classList.contains("mini-btn")) return;
      if (!initData) { alert(t("watchlist_only_alert")); return; }
      postWatchlist(btn.getAttribute("data-type"), btn.getAttribute("data-value"), "remove")
        .then(function (d) {
          if (d.ok) { renderWatchlist(d); loadMovers(); }
          else alert(tf("err_prefix", { e: d.error || "?" }));
        });
    });
    var addMint = $("add-mint-btn");
    if (addMint) addMint.addEventListener("click", function () {
      var v = ($("add-mint-input") || {}).value || "";
      if (!v.trim()) return;
      if (!initData) { alert(t("watchlist_only_alert")); return; }
      postWatchlist("mint", v.trim()).then(function (d) {
        if (d.ok) { renderWatchlist(d); loadMovers(); $("add-mint-input").value = ""; }
        else alert(tf("err_prefix", { e: d.error || "?" }));
      });
    });
    var addWallet = $("add-wallet-btn");
    if (addWallet) addWallet.addEventListener("click", function () {
      var v = ($("add-wallet-input") || {}).value || "";
      if (!v.trim()) return;
      if (!initData) { alert(t("watchlist_only_alert")); return; }
      postWatchlist("wallet", v.trim()).then(function (d) {
        if (d.ok) { renderWatchlist(d); $("add-wallet-input").value = ""; }
        else alert(tf("err_prefix", { e: d.error || "?" }));
      });
    });
  }

  /* ---------- radar ---------- */
  function bindRadar() {
    var btn = $("radar-btn");
    if (!btn) return;
    btn.addEventListener("click", function () {
      var mint = (($("radar-input") || {}).value || "").trim();
      var out = $("radar-result");
      if (!mint) { if (out) out.textContent = t("radar_enter_mint"); return; }
      if (out) out.textContent = t("radar_checking");
      api("/api/radar?mint=" + encodeURIComponent(mint)).then(function (d) {
        if (!out) return;
        if (d.error) { out.innerHTML = "<span class='loss'>❌ " + esc(d.error) + "</span>"; return; }
        var comps = (d.components || []).map(function (c) {
          return "<li>" + esc(compLabel(c.name)) + ": " + c.points + "/" + c.max + " — <span class='dim'>" + esc(c.detail || "") + "</span></li>";
        }).join("");
        out.innerHTML = "<div class='alert-card " + radarClass(d.score) + "'><b>" + esc(d.name || "?") + " ($" + esc(d.symbol || "?") + ")</b>"
          + "<br>🛡️ " + esc(t("radar_score_word")) + ": <b>" + d.score + "/" + d.max_score + "</b> — " + esc(trFa(d.band_fa || ""))
          + "<br>💵 " + fmtPrice(d.price_usd) + " &nbsp; 💧 " + fmtUsd(d.liquidity_usd, 0)
          + "<ul>" + comps + "</ul>"
          + ((d.reasons || []).length ? "<div class='small'>" + d.reasons.map(esc).join("<br>") + "</div>" : "")
          + "<div class='small dim'>" + esc(t("radar_disclaimer")) + "</div></div>";
      }).catch(function (e) { if (out) out.textContent = tf("err_prefix", { e: String(e) }); });
    });
  }

  /* ---------- load all ---------- */
  function loadMovers() { return api("/api/movers").then(renderMovers).catch(function () {}); }
  var loading = false, pendingReload = false;
  function loadAll() {
    if (loading) { pendingReload = true; return; }
    loading = true;
    var btn = $("refresh-btn");
    if (btn) { btn.disabled = true; btn.textContent = t("refreshing"); }
    var jobs = [
      api("/api/status").then(renderStatus),
      api("/api/equity").then(renderChart),
      api("/api/scores").then(renderScores),
      api("/api/activity").then(renderActivity),
      api("/api/rules").then(renderRules),
      api("/api/alerts").then(renderAlerts),
      api("/api/league").then(renderLeague),
      api("/api/movers").then(renderMovers),
      api("/api/metas").then(renderMetas),
      api("/api/summary").then(renderSummary),
      api("/api/watchlist").then(renderWatchlist),
      loadMe()
    ];
    Promise.all(jobs.map(function (p) { return p.catch(function () {}); })).then(function () {
      loading = false;
      if (btn) { btn.disabled = false; btn.textContent = t("refresh"); }
      var sync = $("sync-line");
      if (sync) sync.textContent = tf("synced", { time: fmtDateTime(new Date().toISOString(), true) });
      setStatus(tf("last_update", { time: new Date().toLocaleTimeString(LOCALES[lang], { timeZone: "Asia/Tehran" }) }));
      if (pendingReload) { pendingReload = false; loadAll(); }
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    if (tg) {
      try { tg.ready(); tg.expand(); } catch (e) {}
      var tp = tg.themeParams || {};
      if (tp.bg_color) document.documentElement.style.setProperty("--tg-bg", tp.bg_color);
      if (tp.text_color) document.documentElement.style.setProperty("--tg-text", tp.text_color);
      if (tp.secondary_bg_color) document.documentElement.style.setProperty("--tg-surface", tp.secondary_bg_color);
      if (tp.button_color) document.documentElement.style.setProperty("--tg-accent", tp.button_color);
      if (tp.hint_color) document.documentElement.style.setProperty("--tg-muted", tp.hint_color);
    }
    applyStatic();
    document.querySelectorAll(".lang-switch button").forEach(function (b) {
      b.addEventListener("click", function () { setLang(b.getAttribute("data-lang")); });
    });
    var btn = $("refresh-btn");
    if (btn) btn.addEventListener("click", loadAll);
    bindWatchlist();
    bindRadar();
    bindManualTrade();
    bindCardNav();
    loadAll();
    setInterval(loadAll, 30000);
  });
})();
