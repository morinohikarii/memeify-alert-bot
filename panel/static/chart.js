/* Memeify chart page — TradingView-style meme candles + paper order panel.
   Self-contained: canvas chart, no external assets except the optional
   TradingView widget (lazy-loaded only when its tab is opened).
   Paper trading ONLY — virtual money, no wallet, no real trades.
   i18n: fa (default, RTL) / en / ru / zh (LTR), shared localStorage key
   "memeify-lang" with the dashboard and mini-app. */
(function () {
  "use strict";
  var TOKEN_MODE = !!window.MEMEIFY_TOKEN_PAGE;
  var tg = (window.Telegram && window.Telegram.WebApp) ? window.Telegram.WebApp : null;
  var initData = tg ? (tg.initData || "") : "";
  if (tg) { try { tg.ready(); tg.expand(); } catch (e) {} }

  /* ---------- i18n ---------- */
  var LANGS = ["fa", "en", "ru", "zh"];
  var LOCALES = { fa: "fa-IR", en: "en-GB", ru: "ru-RU", zh: "zh-CN" };
  /* key: [fa, en, ru, zh] */
  var STR = {
    title: ["میمیفای — نمودار میم‌ها", "Memeify — Meme Chart", "Memeify — график мемкоинов", "Memeify — 迷因币图表"],
    page_title: ["نمودار میم‌ها", "Meme Chart", "График мемкоинов", "迷因币图表"],
    page_sub: ["کندل زنده‌ی میم‌کوین‌های سولانا · خرید و فروش فقط با پول مجازی", "Live Solana meme-coin candles · buy & sell with virtual money only", "Живые свечи мемкоинов Solana · покупка и продажа только на виртуальные деньги", "Solana 迷因币实时K线 · 仅用虚拟资金买卖"],
    back_panel: ["← پنل", "← Panel", "← Панель", "← 面板"],
    tab_memes: ["📈 میم‌ها", "📈 Memes", "📈 Мемкоины", "📈 迷因币"],
    title_coin: ["کوینفای — نمودار کوین‌ها", "Coinify — Coin Chart", "Coinify — график монет", "Coinify — 币种图表"],
    page_title_coin: ["نمودار کوین‌ها", "Coin Chart", "График монет", "币种图表"],
    page_sub_coin: ["کندل زنده‌ی کوین‌های اصلی بازار · خرید و فروش فقط با پول مجازی", "Live major-coin candles · buy & sell with virtual money only", "Живые свечи основных монет · покупка и продажа только на виртуальные деньги", "主流币种实时K线 · 仅用虚拟资金买卖"],
    tab_coins: ["📈 کوین‌ها", "📈 Coins", "📈 Монеты", "📈 币种"],
    change24: ["تغییر ۲۴ساعته", "24h change", "Изменение за 24ч", "24小时涨跌"],
    high24: ["بیشترین ۲۴ساعته", "24h high", "Максимум 24ч", "24小时最高"],
    low24: ["کمترین ۲۴ساعته", "24h low", "Минимум 24ч", "24小时最低"],
    picker_sub_coin: ["از کوین‌های اصلی بازار انتخاب کن، یا نماد کوین را خودت بگذار (مثل BTC).", "Pick from the major coins, or type a symbol yourself (e.g. BTC).", "Выберите из основных монет или введите символ сами (например, BTC).", "从主流币种中选择，或自行输入符号（例如 BTC）。"],
    ph_symbol: ["نماد کوین… مثل BTC", "Coin symbol… e.g. BTC", "Символ монеты… например BTC", "币种符号… 例如 BTC"],
    tv_note_coin: ["نمودار TradingView برای همین کوین‌های اصلی است. اگر این بخش خالی ماند، TradingView از شبکه‌ات باز نمی‌شود و به VPN نیاز دارد؛ تب «کوین‌ها» همیشه کار می‌کند.", "The TradingView chart covers these same major coins. If this stays blank, TradingView is unreachable from your network and needs a VPN; the Coins tab always works.", "График TradingView — для тех же основных монет. Если здесь пусто, TradingView недоступен из вашей сети и нужен VPN; вкладка «Монеты» работает всегда.", "TradingView 图表涵盖同样的主流币种。如果此处空白，说明你的网络无法访问 TradingView，需要 VPN；「币种」标签始终可用。"],
    liquidity: ["نقدینگی", "Liquidity", "Ликвидность", "流动性"],
    mcap: ["مارکت‌کپ", "Market cap", "Капитализация", "市值"],
    volume24: ["حجم ۲۴ساعته", "24h volume", "Объём за 24ч", "24小时成交量"],
    buys_sells: ["خرید/فروش ۲۴ساعته", "Buys/Sells 24h", "Покупки/продажи 24ч", "24小时买卖"],
    radar: ["امتیاز رادار راگ", "Rug radar score", "Балл радара рага", "Rug 雷达评分"],
    dex_link: ["مشاهده در DexScreener ↗", "View on DexScreener ↗", "Открыть в DexScreener ↗", "在 DexScreener 查看 ↗"],
    loading: ["در حال بارگذاری نمودار…", "Loading chart…", "Загрузка графика…", "正在加载图表…"],
    no_data: ["برای این کوین هنوز داده‌ی کندلی نیست.", "No candle data for this coin yet.", "Для этой монеты пока нет данных свечей.", "该代币暂无K线数据。"],
    err_invalid_mint: ["آدرس mint معتبر نیست.", "Invalid mint address.", "Неверный адрес mint.", "Mint 地址无效。"],
    err_no_pair: ["برای این mint جفت معاملاتی روی سولانا پیدا نشد.", "No Solana trading pair found for this mint.", "Торговая пара Solana для этого mint не найдена.", "未找到该 mint 的 Solana 交易对。"],
    err_rate_limited: ["منبع داده موقتاً محدود شده — چند ثانیه دیگر خودکار دوباره تلاش می‌شود.", "Data source temporarily rate-limited — retrying automatically in a few seconds.", "Источник данных временно ограничил запросы — повтор через несколько секунд.", "数据源暂时限流——几秒后自动重试。"],
    err_upstream: ["دریافت داده از منبع ناموفق بود — دوباره تلاش می‌شود.", "Could not fetch data from the source — retrying.", "Не удалось получить данные — повторная попытка.", "无法从数据源获取数据——正在重试。"],
    picker_title: ["انتخاب کوین", "Pick a coin", "Выбор монеты", "选择代币"],
    picker_sub: ["از هشدارها و امتیازدهی‌های اخیر بات، یا آدرس mint را خودت بگذار.", "From the bot's recent alerts and scorings, or paste a mint address yourself.", "Из недавних оповещений и оценок бота, или вставьте адрес mint сами.", "来自机器人近期的提醒和评分，或自行粘贴 mint 地址。"],
    ph_mint: ["آدرس mint سولانا…", "Solana mint address…", "Адрес mint Solana…", "Solana mint 地址…"],
    show_chart: ["نمایش نمودار", "Show chart", "Показать график", "显示图表"],
    score_badge: ["امتیاز {score}", "Score {score}", "Балл {score}", "评分 {score}"],
    order_title: ["خرید و فروش تمرینی", "Practice buy & sell", "Учебная покупка и продажа", "模拟买卖"],
    paper_tag: ["پول مجازی — تمرین، نه پول واقعی", "Virtual money — practice, not real money", "Виртуальные деньги — практика, не реальные", "虚拟资金——练习，不是真钱"],
    buy: ["خرید", "Buy", "Купить", "买入"],
    sell: ["فروش", "Sell", "Продать", "卖出"],
    avail_buy: ["موجودی مجازی قابل استفاده", "Available virtual balance", "Доступный виртуальный баланс", "可用虚拟余额"],
    avail_sell: ["ارزش پوزیشن این کوین", "This coin's position value", "Стоимость позиции по этой монете", "该代币持仓价值"],
    est_buy: ["مقدار تقریبی دریافتی", "Estimated amount received", "Примерно получите", "预计获得数量"],
    est_sell: ["مقدار تقریبی فروش", "Estimated amount sold", "Примерно продадите", "预计卖出数量"],
    market_buy: ["خرید مارکت · {sym}", "Market Buy · {sym}", "Купить по рынку · {sym}", "市价买入 · {sym}"],
    market_sell: ["فروش مارکت · {sym}", "Market Sell · {sym}", "Продать по рынку · {sym}", "市价卖出 · {sym}"],
    pos_title: ["پوزیشن باز تو", "Your open position", "Ваша открытая позиция", "你的持仓"],
    close_pos: ["بستن پوزیشن", "Close position", "Закрыть позицию", "平仓"],
    pos_qty: ["مقدار", "Quantity", "Количество", "数量"],
    pos_entry: ["قیمت ورود", "Entry price", "Цена входа", "入场价格"],
    pos_value: ["ارزش فعلی", "Current value", "Текущая стоимость", "当前价值"],
    pos_pnl: ["سود/ضرر", "PnL", "Прибыль/убыток", "盈亏"],
    auth_note: ["برای خرید و فروش تمرینی، این صفحه را از داخل مینی‌اپ تلگرام باز کن (دکمه‌ی «📱 پنل و مینی‌اپ» در بات). نمودار برای همه آزاد است.", "To practice buy & sell, open this page inside the Telegram mini-app (the “📱 Panel & Mini App” button in the bot). The chart itself is open to everyone.", "Чтобы торговать в учебном режиме, откройте эту страницу внутри мини-приложения Telegram (кнопка «📱 Панель и мини-приложение» в боте). Сам график доступен всем.", "如需模拟买卖，请在 Telegram 小程序内打开此页面（机器人中的「📱 面板与小程序」按钮）。图表本身对所有人开放。"],
    order_rules: ["قوانین تمرینی: هر ترید ۱ تا ۱٬۰۰۰ دلار، حداکثر ۳ پوزیشن باز، از هر کوین فقط یک پوزیشن. پوزیشن‌ها با حد ضرر ۸٪، حد سود ۵۰٪ یا بعد از ۶۰ دقیقه خودکار بسته می‌شوند.", "Practice rules: $1–$1,000 per trade, max 3 open positions, one position per coin. Positions auto-close at −8% stop-loss, +50% take-profit, or after 60 minutes.", "Правила практики: $1–$1,000 за сделку, максимум 3 открытые позиции, одна позиция на монету. Позиции закрываются автоматически при стоп-лоссе −8%, тейк-профите +50% или через 60 минут.", "练习规则：每笔 1–1,000 美元，最多 3 个持仓，每种代币一个仓位。仓位会在 -8% 止损、+50% 止盈或 60 分钟后自动平仓。"],
    already_holding: ["این کوین را همین حالا داری — قانون بات یک پوزیشن برای هر کوین است؛ اول بفروش یا پوزیشن را ببند.", "You already hold this coin — the bot allows one position per coin; sell or close it first.", "Эта монета у вас уже есть — бот разрешает одну позицию на монету; сначала продайте или закройте её.", "你已经持有该代币——机器人每种代币只允许一个仓位；请先卖出或平仓。"],
    no_position: ["برای این کوین پوزیشن بازی نداری.", "You have no open position in this coin.", "У вас нет открытой позиции по этой монете.", "你没有该代币的持仓。"],
    enter_amount: ["مبلغ را وارد کن.", "Enter an amount.", "Введите сумму.", "请输入金额。"],
    trading: ["در حال انجام…", "Working…", "Выполняется…", "处理中…"],
    bought_ok: ["✅ خرید تمرینی انجام شد: {usd} از {sym}", "✅ Practice buy done: {usd} of {sym}", "✅ Учебная покупка выполнена: {usd} {sym}", "✅ 模拟买入完成：{usd} 的 {sym}"],
    sold_ok: ["✅ فروش تمرینی انجام شد: {sym}", "✅ Practice sell done: {sym}", "✅ Учебная продажа выполнена: {sym}", "✅ 模拟卖出完成：{sym}"],
    closed_ok: ["✅ پوزیشن {sym} بسته شد", "✅ Position {sym} closed", "✅ Позиция {sym} закрыта", "✅ {sym} 仓位已平仓"],
    err_rate: ["خیلی سریع ترید می‌کنی — یک دقیقه صبر کن.", "Trading too fast — wait a minute.", "Слишком быстрые сделки — подождите минуту.", "交易太快——请等一分钟。"],
    err_no_price: ["قیمت زنده برای این کوین نیست.", "No live price for this coin.", "Нет живой цены для этой монеты.", "该代币没有实时价格。"],
    err_min: ["حداقل مبلغ هر ترید دستی ۱ دلار است.", "Minimum manual trade is $1.", "Минимальная ручная сделка — $1.", "手动交易最低 1 美元。"],
    err_max: ["حداکثر مبلغ هر ترید دستی ۱٬۰۰۰ دلار است.", "Maximum manual trade is $1,000.", "Максимальная ручная сделка — $1,000.", "手动交易最高 1,000 美元。"],
    order_rules_coin: ["قوانین تمرینی: هر ترید ۱ تا ۱۰٬۰۰۰ دلار، حداکثر ۵ پوزیشن باز، از هر کوین فقط یک پوزیشن. پوزیشن‌ها با حد ضرر ۱۵٪، حد سود ۳۰٪ یا بعد از ۶۰ دقیقه خودکار بسته می‌شوند.", "Practice rules: $1–$10,000 per trade, max 5 open positions, one position per coin. Positions auto-close at −15% stop-loss, +30% take-profit, or after 60 minutes.", "Правила практики: $1–$10,000 за сделку, максимум 5 открытых позиций, одна позиция на монету. Позиции закрываются автоматически при стоп-лоссе −15%, тейк-профите +30% или через 60 минут.", "练习规则：每笔 1–10,000 美元，最多 5 个持仓，每种代币一个仓位。仓位会在 -15% 止损、+30% 止盈或 60 分钟后自动平仓。"],
    err_max_coin: ["حداکثر مبلغ هر ترید دستی ۱۰٬۰۰۰ دلار است.", "Maximum manual trade is $10,000.", "Максимальная ручная сделка — $10,000.", "手动交易最高 10,000 美元。"],
    err_max_pos_coin: ["حداکثر ۵ پوزیشن باز هم‌زمان داری.", "You already have the maximum 5 open positions.", "У вас уже максимум — 5 открытых позиций.", "你已有最多 5 个持仓。"],
    err_already: ["این کوین را همین حالا داری (اول بفروشش).", "You already hold this coin (sell it first).", "Эта монета у вас уже есть (сначала продайте).", "你已经持有该代币（请先卖出）。"],
    err_max_pos: ["حداکثر ۳ پوزیشن باز هم‌زمان داری.", "You already have the maximum 3 open positions.", "У вас уже максимум — 3 открытые позиции.", "你已有最多 3 个持仓。"],
    err_balance: ["موجودی مجازی کافی نیست.", "Not enough virtual balance.", "Недостаточно виртуального баланса.", "虚拟余额不足。"],
    err_no_pos: ["این کوین را نداری (پوزیشن بازی برایش نیست).", "You don't hold this coin (no open position).", "Этой монеты у вас нет (нет открытой позиции).", "你没有该代币（无持仓）。"],
    err_generic: ["انجام نشد — دوباره تلاش کن.", "It didn't go through — try again.", "Не получилось — попробуйте ещё раз.", "未成功——请重试。"],
    tv_note: ["نمودار TradingView برای نمادهای اصلی است (میم‌کوین‌ها آنجا نیستند — برای میم‌ها تب «میم‌ها» را ببین). اگر این بخش خالی ماند، TradingView از شبکه‌ات باز نمی‌شود و به VPN نیاز دارد.", "The TradingView chart is for major symbols (meme coins aren't listed there — see the Memes tab for those). If this stays blank, TradingView is unreachable from your network and needs a VPN.", "График TradingView — для основных символов (мемкоинов там нет — для них вкладка «Мемкоины»). Если здесь пусто, TradingView недоступен из вашей сети и нужен VPN.", "TradingView 图表用于主流交易对（迷因币不在其中——迷因币请看「迷因币」标签）。如果此处空白，说明你的网络无法访问 TradingView，需要 VPN。"],
    ind_ma7: ["MA7 میانگین ۷", "MA7", "MA7", "MA7"],
    ind_ma25: ["MA25 میانگین ۲۵", "MA25", "MA25", "MA25"],
    ind_rsi: ["RSI شاخص قدرت نسبی", "RSI", "RSI", "RSI"],
    ind_ema: ["EMA 9/21", "EMA 9/21", "EMA 9/21", "EMA 9/21"],
    ind_bb: ["بولینگر", "Bollinger", "Боллинджер", "布林带"],
    ind_macd: ["MACD", "MACD", "MACD", "MACD"],
    ind_stoch: ["استوکاستیک", "Stochastic", "Стохастик", "随机指标"],
    ind_vwap: ["VWAP", "VWAP", "VWAP", "VWAP"],
    ind_sr: ["حمایت/مقاومت", "Support/Resistance", "Поддержка/Сопротивление", "支撑/阻力"],
    ind_patterns: ["الگوها", "Patterns", "Паттерны", "形态"],
    analysis_title: ["🔍 تحلیل تکنیکال", "🔍 Technical analysis", "🔍 Тех. анализ", "🔍 技术分析"],
    analysis_card_btn: ["🖼️ کارت تحلیل (عکس)", "🖼️ Analysis card (image)", "🖼️ Карточка анализа (картинка)", "🖼️ 分析卡片（图片）"],
    signals_title: ["🧠 سیگنال‌ساز", "🧠 Signal builder", "🧠 Конструктор сигналов", "🧠 信号构建器"],
    signals_sub: ["قانون بساز: شرط‌ها + هشدار یا خرید/فروش مجازی. حداکثر ۳ شرط و ۱۰ قانون.", "Build a rule: conditions + alert or paper buy/sell. Max 3 conditions, 10 rules.", "Создайте правило: условия + оповещение или бумажная сделка. До 3 условий, 10 правил.", "创建规则：条件 + 提醒或模拟买卖。最多3个条件、10条规则。"],
    cond_type: ["نوع شرط", "Condition", "Условие", "条件"],
    cond_value: ["مقدار", "Value", "Значение", "数值"],
    logic_and: ["همه‌ی شرط‌ها (AND)", "All conditions (AND)", "Все условия (AND)", "全部条件 (AND)"],
    logic_or: ["هر کدام (OR)", "Any condition (OR)", "Любое условие (OR)", "任一条件 (OR)"],
    action_alert: ["🔔 فقط هشدار", "🔔 Alert only", "🔔 Только оповещение", "🔔 仅提醒"],
    action_buy: ["🟢 خرید مجازی", "🟢 Paper buy", "🟢 Бумажная покупка", "🟢 模拟买入"],
    action_sell: ["🔴 فروش مجازی", "🔴 Paper sell", "🔴 Бумажная продажа", "🔴 模拟卖出"],
    rule_amount: ["مبلغ خرید ($)", "Buy amount ($)", "Сумма покупки ($)", "买入金额 ($)"],
    rule_create: ["ساخت قانون", "Create rule", "Создать правило", "创建规则"],
    rule_created: ["✅ قانون ساخته شد", "✅ Rule created", "✅ Правило создано", "✅ 规则已创建"],
    rules_none: ["هنوز قانونی نداری.", "No rules yet.", "Правил пока нет.", "还没有规则。"],
    rules_auth: ["برای قانون‌ها این صفحه را از مینی‌اپ تلگرام باز کن.", "Open this page in the Telegram mini-app to manage rules.", "Откройте страницу в мини-приложении Telegram для правил.", "请在 Telegram 小程序中打开此页面管理规则。"],
    backtest_btn: ["🧪 بک‌تست این قانون/قالب", "🧪 Backtest", "🧪 Бэктест", "🧪 回测"],
    preset_lbl: ["قالب آماده", "Preset", "Шаблон", "预设"],
    bias_bullish: ["🟢 صعودی", "🟢 Bullish", "🟢 Бычий", "🟢 看涨"],
    bias_bearish: ["🔴 نزولی", "🔴 Bearish", "🔴 Медвежий", "🔴 看跌"],
    bias_neutral: ["🟡 خنثی", "🟡 Neutral", "🟡 Нейтральный", "🟡 中性"],
    support_lbl: ["حمایت", "Support", "Поддержка", "支撑"],
    resistance_lbl: ["مقاومت", "Resistance", "Сопротивление", "阻力"],
    mode_market: ["مارکت", "Market", "По рынку", "市价"],
    mode_limit: ["لیمیت", "Limit", "Лимитная", "限价"],
    trigger_price: ["قیمت تریگر ($)", "Trigger price ($)", "Цена срабатывания ($)", "触发价格 ($)"],
    adv_rules: ["⚙️ پیشرفته: حد ضرر / حد سود / تریلینگ (اختیاری)", "⚙️ Advanced: stop-loss / take-profit / trailing (optional)", "⚙️ Дополнительно: стоп-лосс / тейк-профит / трейлинг (необязательно)", "⚙️ 高级：止损 / 止盈 / 移动止损（可选）"],
    sl_lbl: ["حد ضرر ٪", "Stop-loss %", "Стоп-лосс %", "止损 %"],
    tp_lbl: ["حد سود ٪", "Take-profit %", "Тейк-профит %", "止盈 %"],
    trail_lbl: ["تریلینگ ٪ (۰=خاموش)", "Trailing % (0=off)", "Трейлинг % (0=выкл)", "移动止损 %（0=关）"],
    alert_title: ["🔔 هشدار قیمت", "🔔 Price alert", "🔔 Оповещение о цене", "🔔 价格提醒"],
    alert_ph: ["قیمت هدف ($)", "Target price ($)", "Целевая цена ($)", "目标价格 ($)"],
    alert_btn: ["ثبت هشدار", "Set alert", "Установить", "设置提醒"],
    alert_ok: ["✅ هشدار قیمت ثبت شد", "✅ Price alert set", "✅ Оповещение о цене установлено", "✅ 价格提醒已设置"],
    limit_buy: ["خرید لیمیت · {sym}", "Limit Buy · {sym}", "Лимитная покупка · {sym}", "限价买入 · {sym}"],
    limit_sell: ["فروش لیمیت · {sym}", "Limit Sell · {sym}", "Лимитная продажа · {sym}", "限价卖出 · {sym}"],
    limit_ok: ["✅ سفارش لیمیت ثبت شد", "✅ Limit order placed", "✅ Лимитный ордер размещён", "✅ 限价单已提交"],
    enter_trigger: ["قیمت تریگر را وارد کن.", "Enter a trigger price.", "Введите цену срабатывания.", "请输入触发价格。"],
    enter_target: ["قیمت هدف را وارد کن.", "Enter a target price.", "Введите целевую цену.", "请输入目标价格。"],
    rules_title: ["قوانین این پوزیشن", "This position's rules", "Правила этой позиции", "该仓位规则"],
    rules_save: ["ذخیره قوانین", "Save rules", "Сохранить правила", "保存规则"],
    rules_ok: ["✅ قوانین پوزیشن به‌روز شد", "✅ Position rules updated", "✅ Правила позиции обновлены", "✅ 仓位规则已更新"],
    rules_summary: ["حد ضرر {sl} · حد سود {tp} · تریلینگ {tr}", "SL {sl} · TP {tp} · Trailing {tr}", "СЛ {sl} · ТП {tp} · Трейлинг {tr}", "止损 {sl} · 止盈 {tp} · 移动 {tr}"],
    off_word: ["خاموش", "off", "выкл", "关"],
    radar_breakdown: ["🛡️ امتیاز رادار راگ و جزئیاتش", "🛡️ Rug radar score & breakdown", "🛡️ Балл радара рага и детали", "🛡️ Rug 雷达评分与明细"],
    radar_none: ["برای این کوین هنوز امتیاز راداری نیست.", "No radar score for this coin yet.", "Для этой монеты пока нет балла радара.", "该代币暂无雷达评分。"],
    my_trades_title: ["تریدهای من روی این کوین", "My trades on this coin", "Мои сделки по этой монете", "我在此代币上的交易"],
    my_orders_title: ["سفارش‌های لیمیت من", "My limit orders", "Мои лимитные ордера", "我的限价单"],
    my_alerts_title: ["هشدارهای قیمت من", "My price alerts", "Мои оповещения о цене", "我的价格提醒"],
    no_my_trades: ["هنوز روی این کوین تریدی نکرده‌ای.", "No trades on this coin yet.", "Сделок по этой монете пока нет.", "尚未在此代币上交易。"],
    no_my_orders: ["سفارش لیمیت بازی نداری.", "No open limit orders.", "Нет открытых лимитных ордеров.", "没有未完成的限价单。"],
    no_my_alerts: ["هشدار قیمتی نداری.", "No price alerts.", "Нет оповещений о цене.", "没有价格提醒。"],
    cancel_btn: ["لغو ✕", "Cancel ✕", "Отменить ✕", "取消 ✕"],
    delete_btn: ["حذف ✕", "Delete ✕", "Удалить ✕", "删除 ✕"],
    cancelled_ok: ["✅ لغو شد", "✅ Cancelled", "✅ Отменено", "✅ 已取消"],
    deleted_ok: ["✅ حذف شد", "✅ Deleted", "✅ Удалено", "✅ 已删除"],
    at_price: ["در قیمت", "at", "по цене", "价格"],
    above_word: ["بالاتر از", "above", "выше", "高于"],
    below_word: ["پایین‌تر از", "below", "ниже", "低于"],
    token_title: ["صفحه‌ی توکن", "Token page", "Страница токена", "代币页面"],
    token_auth_note: ["نمودار و آمار عمومی‌اند؛ برای دیدن پوزیشن، تریدها، سفارش‌ها و هشدارهای خودت این صفحه را از داخل مینی‌اپ تلگرام باز کن.", "The chart and stats are public; to see your own position, trades, orders and alerts, open this page inside the Telegram mini-app.", "График и статистика публичны; чтобы видеть свою позицию, сделки, ордера и оповещения, откройте страницу внутри мини-приложения Telegram.", "图表和统计是公开的；如需查看你的持仓、交易、订单和提醒，请在 Telegram 小程序内打开此页面。"],
    comp_mint_revoked: ["اختیار مینت", "Mint authority", "Право минта", "铸币权限"],
    comp_freeze_revoked: ["اختیار فریز", "Freeze authority", "Право заморозки", "冻结权限"],
    comp_lp_safe: ["امنیت LP", "LP safety", "Безопасность LP", "LP 安全"],
    comp_concentration: ["تمرکز هولدرها", "Holder concentration", "Концентрация держателей", "持有者集中度"],
    comp_insiders: ["اینسایدرها", "Insiders", "Инсайдеры", "内部人士"],
    comp_liquidity: ["نقدینگی", "Liquidity", "Ликвидность", "流动性"],
    comp_activity: ["فعالیت معاملاتی", "Trading activity", "Торговая активность", "交易活跃度"],
    comp_dex_profile: ["پروفایل DexScreener", "DexScreener profile", "Профиль DexScreener", "DexScreener 资料"],
    comp_dex_boost: ["بوست پولی", "Paid boost", "Платный буст", "付费推广"],
    err_sl_range: ["حد ضرر باید بین ‎-۹۰٪ تا ‎-۰٫۱٪ باشد.", "Stop-loss must be between −90% and −0.1%.", "Стоп-лосс должен быть от −90% до −0.1%.", "止损须在 -90% 到 -0.1% 之间。"],
    err_tp_range: ["حد سود باید بین ‎+۰٫۱٪ تا ‎+۱۰۰۰٪ باشد.", "Take-profit must be between +0.1% and +1000%.", "Тейк-профит должен быть от +0.1% до +1000%.", "止盈须在 +0.1% 到 +1000% 之间。"],
    err_trail_range: ["تریلینگ باید بین ۰٫۱٪ تا ۵۰٪ باشد (۰ یعنی خاموش).", "Trailing must be between 0.1% and 50% (0 = off).", "Трейлинг должен быть от 0.1% до 50% (0 = выкл).", "移动止损须在 0.1% 到 50% 之间（0 = 关）。"],
    boosted_badge: ["🚀 بوست پولی", "🚀 Paid boost", "🚀 Платный буст", "🚀 付费推广"],
    boosted_note: ["برای دیده‌شدن این کوین روی DexScreener پول پرداخت شده — بوست نشانه‌ی خوب‌بودن نیست؛ احتیاط کن.", "Someone paid to promote this coin on DexScreener — a boost is not a sign of quality; be careful.", "За продвижение этой монеты на DexScreener заплатили — буст не признак качества; будьте осторожны.", "有人付费在 DexScreener 上推广该代币——推广不代表质量好；请谨慎。"],
    paid_orders: ["🧾 سفارش‌های پولی DexScreener: {orders} سفارش · {boosts} بوست", "🧾 Paid DexScreener orders: {orders} orders · {boosts} boosts", "🧾 Платные заказы DexScreener: {orders} заказов · {boosts} бустов", "🧾 DexScreener 付费订单：{orders} 个订单 · {boosts} 次推广"],
    link_website: ["🌐 وب‌سایت", "🌐 Website", "🌐 Сайт", "🌐 网站"],
    link_twitter: ["🐦 توییتر (X)", "🐦 Twitter (X)", "🐦 Twitter (X)", "🐦 Twitter (X)"],
    link_telegram: ["✈️ تلگرام", "✈️ Telegram", "✈️ Telegram", "✈️ Telegram"],
    link_discord: ["💬 دیسکورد", "💬 Discord", "💬 Discord", "💬 Discord"],
    link_link: ["🔗 لینک", "🔗 Link", "🔗 Ссылка", "🔗 链接"],
    footer: ["⚠️ فقط تمرین با پول مجازی — سود تضمین‌شده نیست. هیچ کیف‌پول یا کلید خصوصی‌ای وصل نیست.", "⚠️ Practice with virtual money only — profit is not guaranteed. No wallet or private key is connected.", "⚠️ Только практика на виртуальные деньги — прибыль не гарантирована. Ни кошелёк, ни приватный ключ не подключены.", "⚠️ 仅用虚拟资金练习——不保证盈利。未连接任何钱包或私钥。"]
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

  function $(id) { return document.getElementById(id); }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c];
    });
  }
  function unknown() { return lang === "fa" ? "؟" : "?"; }
  function fmtPrice(p) {
    if (p == null || isNaN(Number(p))) return unknown();
    var v = Number(p);
    if (v >= 1) return "$" + v.toLocaleString("en-US", { maximumFractionDigits: 4 });
    if (v >= 0.01) return "$" + v.toFixed(6);
    return "$" + v.toFixed(10).replace(/0+$/, "").replace(/\.$/, ".0");
  }
  function fmtUsd(v, digits) {
    if (v == null || isNaN(Number(v))) return unknown();
    return "$" + Number(v).toLocaleString("en-US", {
      minimumFractionDigits: digits == null ? 2 : digits,
      maximumFractionDigits: digits == null ? 2 : digits
    });
  }
  function fmtCompact(v) {
    if (v == null || isNaN(Number(v))) return unknown();
    var n = Number(v), a = Math.abs(n);
    if (a >= 1e9) return "$" + (n / 1e9).toFixed(2) + "B";
    if (a >= 1e6) return "$" + (n / 1e6).toFixed(2) + "M";
    if (a >= 1e3) return "$" + (n / 1e3).toFixed(1) + "K";
    return fmtUsd(n);
  }
  function fmtPct(v) {
    if (v == null || isNaN(Number(v))) return unknown();
    var n = Number(v);
    return (n > 0 ? "+" : (n < 0 ? "−" : "")) + Math.abs(n).toFixed(1) + (lang === "fa" ? "٪" : "%");
  }
  function fmtQty(v) {
    if (v == null || isNaN(Number(v))) return unknown();
    var n = Number(v);
    if (n >= 1000) return n.toLocaleString("en-US", { maximumFractionDigits: 0 });
    if (n >= 1) return n.toLocaleString("en-US", { maximumFractionDigits: 2 });
    return n.toFixed(6);
  }
  function shortAddr(a) {
    a = String(a || "");
    return a.length > 14 ? a.slice(0, 6) + "…" + a.slice(-4) : a;
  }

  function api(path, opts) {
    opts = opts || {};
    opts.headers = opts.headers || {};
    if (initData) opts.headers["X-Telegram-Init-Data"] = initData;
    return fetch(path, opts).then(function (r) {
      return r.json().catch(function () { return { ok: false, error: "upstream" }; });
    });
  }

  var toastTimer = null;
  function toast(msg, isErr) {
    var el = $("toast");
    el.textContent = msg;
    el.className = "show" + (isErr ? " err" : "");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.className = ""; }, 4200);
  }

  /* ---------- state ---------- */
  var state = {
    mint: "", tf: "15m", candles: [], meta: null,
    side: "buy", me: null, picker: [], cross: -1,
    tab: "memes", tvLoaded: false, tvSymbol: "BINANCE:SOLUSDT",
    chartLoading: false, orderMode: "market", tokenData: null,
    ind: loadIndicators()
  };
  var MAJOR_NAMES = {BTC:"Bitcoin",ETH:"Ethereum",SOL:"Solana",BNB:"BNB",
    XRP:"XRP",DOGE:"Dogecoin",ADA:"Cardano",TRX:"TRON",LINK:"Chainlink",
    AVAX:"Avalanche",SUI:"Sui",DOT:"Polkadot",LTC:"Litecoin",
    BCH:"Bitcoin Cash",NEAR:"NEAR",UNI:"Uniswap",ATOM:"Cosmos",
    ETC:"Ethereum Classic",XLM:"Stellar",FIL:"Filecoin"};
  function isMajor() {
    if (state.meta && (state.meta.is_major || state.meta.chain === "majors"))
      return true;
    return String(state.mint || "").toUpperCase().indexOf("MAJOR:") === 0;
  }
  function loadIndicators() {
    var d = { ma7: true, ma25: true, rsi: false, ema: true, bb: false, macd: false, stoch: false, vwap: false, sr: true, patterns: true };
    try {
      var saved = JSON.parse(window.localStorage.getItem("memeify-indicators") || "null");
      if (saved) for (var k in d) if (typeof saved[k] === "boolean") d[k] = saved[k];
    } catch (e) {}
    return d;
  }
  function saveIndicators() {
    try { window.localStorage.setItem("memeify-indicators", JSON.stringify(state.ind)); } catch (e) {}
  }

  /* ---------- static labels ---------- */
  function setText(id, txt) { var e = $(id); if (e) e.textContent = txt; }
  function applyLabels() {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "fa" ? "rtl" : "ltr";
    var major = isMajor();
    document.title = TOKEN_MODE
      ? ((major ? "Coinify — " : "Memeify — ") + t("token_title"))
      : t(major ? "title_coin" : "title");
    setText("page-title", TOKEN_MODE ? t("token_title")
      : t(major ? "page_title_coin" : "page_title"));
    setText("page-sub", t(major ? "page_sub_coin" : "page_sub"));
    setText("back-link", t("back_panel"));
    if ($("back-link")) $("back-link").href = initData ? "/app" : "/";
    setText("tab-memes", t(isMajor() ? "tab_coins" : "tab_memes"));
    setText("picker-title", t("picker_title"));
    setText("picker-sub", t(isMajor() ? "picker_sub_coin" : "picker_sub"));
    if ($("mint-input")) $("mint-input").placeholder = t(isMajor() ? "ph_symbol" : "ph_mint");
    setText("mint-go", t("show_chart"));
    setText("order-title", t("order_title"));
    setText("paper-tag", t("paper_tag"));
    setText("side-buy", t("buy"));
    setText("side-sell", t("sell"));
    setText("pos-title", t("pos_title"));
    setText("close-pos-btn", t("close_pos"));
    setText("auth-note", t("auth_note"));
    setText("tv-note", t(isMajor() ? "tv_note_coin" : "tv_note"));
    setText("page-footer", t("footer"));
    setText("mode-market", t("mode_market"));
    setText("mode-limit", t("mode_limit"));
    setText("trigger-lbl", t("trigger_price"));
    setText("adv-summary", t("adv_rules"));
    setText("sl-lbl", t("sl_lbl"));
    setText("tp-lbl", t("tp_lbl"));
    setText("trail-lbl", t("trail_lbl"));
    setText("alert-title", t("alert_title"));
    if ($("alert-input")) $("alert-input").placeholder = t("alert_ph");
    setText("alert-btn", t("alert_btn"));
    setText("rules-title", t("rules_title"));
    setText("rules-btn", t("rules_save"));
    setText("rule-sl-lbl", t("sl_lbl"));
    setText("rule-tp-lbl", t("tp_lbl"));
    setText("rule-trail-lbl", t("trail_lbl"));
    setText("radar-title", t("radar_breakdown"));
    setText("analysis-title", t("analysis_title"));
    setText("my-trades-title", t("my_trades_title"));
    setText("my-orders-title", t("my_orders_title"));
    setText("my-alerts-title", t("my_alerts_title"));
    document.querySelectorAll("#ind-row button").forEach(function (b) {
      var k = b.getAttribute("data-ind");
      b.textContent = t("ind_" + k);
      b.classList.toggle("active", !!state.ind[k]);
      b.setAttribute("aria-pressed", state.ind[k] ? "true" : "false");
    });
    document.querySelectorAll(".lang-switch button").forEach(function (b) {
      var active = b.getAttribute("data-lang") === lang;
      b.classList.toggle("active", active);
      b.setAttribute("aria-pressed", active ? "true" : "false");
    });
  }
  function setLang(next) {
    if (LANGS.indexOf(next) < 0 || next === lang) { applyLabels(); return; }
    lang = next;
    try { window.localStorage.setItem("memeify-lang", lang); } catch (e) {}
    applyLabels();
    renderStats(); renderPicker(); renderOrder(); renderTokenExtra(); draw();
    loadAnalysis(); renderSignalBuilder();
  }

  /* ---------- stats header ---------- */
  function chip(label, pct) {
    if (pct == null) return "";
    var cls = pct >= 0 ? "gain" : "loss";
    return '<span class="chip tnum ' + cls + '">' + label + " " + fmtPct(pct) + "</span>";
  }
  function renderStats() {
    var m = state.meta;
    if (!m) return;
    applyLabels();
    var major = isMajor();
    $("tok-symbol").textContent = m.symbol || "?";
    $("tok-name").textContent = major
      ? (m.name || "") + " · " + (m.symbol || "") + "/USDT"
      : (m.name || "") + " · " + shortAddr(m.mint);
    var icon = $("tok-icon");
    if (icon) {
      var src = major && m.symbol
        ? "/static/coins/" + String(m.symbol).toLowerCase() + ".png"
        : (m.icon_url && /^https:\/\//.test(m.icon_url) ? m.icon_url
           : "/static/coins/generic.png");
      if (icon.getAttribute("src") !== src) icon.src = src;
      icon.style.display = "";
      icon.onerror = function () {
        icon.onerror = null; icon.src = "/static/coins/generic.png";
      };
    }
    $("tok-price").textContent = fmtPrice(m.price_usd);
    $("tok-price").className = "tok-price tnum " +
      ((m.change_h24 || 0) >= 0 ? "gain" : "loss");
    $("tok-chips").innerHTML = major
      ? chip("24h", m.change_h24)
      : chip("5m", m.change_m5) + chip("1h", m.change_h1) + chip("24h", m.change_h24);
    var rows;
    if (major) {
      rows = [];
      if (m.change_h24 != null)
        rows.push([t("change24"),
          '<span class="' + (m.change_h24 >= 0 ? "gain" : "loss") + '">' +
          fmtPct(m.change_h24) + "</span>"]);
      if (m.volume_h24_usd != null)
        rows.push([t("volume24"), fmtCompact(m.volume_h24_usd)]);
      if (m.high_h24 != null) rows.push([t("high24"), fmtPrice(m.high_h24)]);
      if (m.low_h24 != null) rows.push([t("low24"), fmtPrice(m.low_h24)]);
      if (m.market_cap_usd != null)
        rows.push([t("mcap"), fmtCompact(m.market_cap_usd)]);
    } else {
      var bs = (m.buys_h24 == null && m.sells_h24 == null) ? unknown()
        : '<span class="gain">' + (m.buys_h24 || 0) + '</span> / <span class="loss">' +
          (m.sells_h24 || 0) + "</span>";
      rows = [
        [t("liquidity"), fmtCompact(m.liquidity_usd)],
        [t("mcap"), fmtCompact(m.market_cap_usd != null ? m.market_cap_usd : m.fdv_usd)],
        [t("volume24"), fmtCompact(m.volume_h24_usd)],
        [t("buys_sells"), bs],
        [t("radar"), m.radar_score == null ? unknown() : String(m.radar_score) + " / 100"]
      ];
    }
    $("tok-stats").innerHTML = rows.map(function (r) {
      return '<div><div class="lbl">' + esc(r[0]) + '</div><div class="val tnum">' +
        r[1] + "</div></div>";
    }).join("");
    var link = $("dex-link");
    if (m.dexscreener_url) {
      link.href = m.dexscreener_url;
      link.textContent = t("dex_link");
      link.style.display = "";
    } else {
      link.style.display = "none";
    }
  }

  /* ---------- canvas chart ---------- */
  var canvas = $("chart-canvas");
  var ctx = canvas.getContext("2d");
  function cssVar(name) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  }
  function fmtAxisPrice(v) {
    if (v >= 100) return v.toFixed(1);
    if (v >= 1) return v.toFixed(3);
    if (v >= 0.01) return v.toFixed(5);
    return v.toPrecision(3);
  }
  function fmtTime(ts, withDate) {
    var d = new Date(ts * 1000);
    var opts = withDate
      ? { timeZone: "Asia/Tehran", day: "numeric", month: "short" }
      : { timeZone: "Asia/Tehran", hour: "2-digit", minute: "2-digit" };
    return d.toLocaleString(LOCALES[lang], opts);
  }
  /* indicators: computed client-side from closes; short series -> nulls */
  function smaSeries(candles, period) {
    var out = [], sum = 0;
    for (var i = 0; i < candles.length; i++) {
      sum += candles[i].c;
      if (i >= period) sum -= candles[i - period].c;
      out.push(i >= period - 1 ? sum / period : null);
    }
    return out;
  }
  function rsiSeries(candles, period) {
    period = period || 14;
    var out = candles.map(function () { return null; });
    if (candles.length <= period) return out;
    var gain = 0, loss = 0, i, d;
    for (i = 1; i <= period; i++) {
      d = candles[i].c - candles[i - 1].c;
      if (d > 0) gain += d; else loss -= d;
    }
    gain /= period; loss /= period;
    out[period] = loss === 0 ? 100 : 100 - 100 / (1 + gain / loss);
    for (i = period + 1; i < candles.length; i++) {
      d = candles[i].c - candles[i - 1].c;
      gain = (gain * (period - 1) + Math.max(d, 0)) / period;
      loss = (loss * (period - 1) + Math.max(-d, 0)) / period;
      out[i] = loss === 0 ? 100 : 100 - 100 / (1 + gain / loss);
    }
    return out;
  }

  function emaSeries(candles, period) {
    var k = 2 / (period + 1), ema = null, out = [];
    candles.forEach(function (c, i) {
      ema = ema === null ? c.c : c.c * k + ema * (1 - k);
      out.push(i >= period - 1 ? ema : null);
    });
    return out;
  }
  function macdSeries(candles) {
    var ef = emaSeries(candles, 12), es = emaSeries(candles, 26);
    var macd = candles.map(function (c, i) {
      return (ef[i] != null && es[i] != null) ? ef[i] - es[i] : null;
    });
    var vals = macd.filter(function (v) { return v != null; });
    var k = 2 / 10, ema = null, sigVals = [];
    vals.forEach(function (v, i) {
      ema = ema === null ? v : v * k + ema * (1 - k);
      sigVals.push(i >= 8 ? ema : null);
    });
    var signal = [], hist = [], j = 0;
    macd.forEach(function (v) {
      if (v == null) { signal.push(null); hist.push(null); return; }
      signal.push(sigVals[j]);
      hist.push(sigVals[j] == null ? null : v - sigVals[j]);
      j++;
    });
    return { macd: macd, signal: signal, hist: hist };
  }
  function bbSeries(candles, period, mult) {
    period = period || 20; mult = mult || 2;
    var mid = smaSeries(candles, period);
    var upper = [], lower = [];
    candles.forEach(function (c, i) {
      if (i < period - 1) { upper.push(null); lower.push(null); return; }
      var mean = mid[i], varSum = 0;
      for (var j = i - period + 1; j <= i; j++)
        varSum += Math.pow(candles[j].c - mean, 2);
      var sd = Math.sqrt(varSum / period);
      upper.push(mean + mult * sd); lower.push(mean - mult * sd);
    });
    return { upper: upper, mid: mid, lower: lower };
  }
  function stochSeries(candles) {
    var raw = candles.map(function (c, i) {
      if (i < 13) return null;
      var hi = -Infinity, lo = Infinity;
      for (var j = i - 13; j <= i; j++) {
        hi = Math.max(hi, candles[j].h); lo = Math.min(lo, candles[j].l);
      }
      return hi === lo ? 50 : 100 * (c.c - lo) / (hi - lo);
    });
    function smooth(series, p) {
      var vals = [];
      series.forEach(function (v, i) { if (v != null) vals.push([i, v]); });
      var out = candles.map(function () { return null; });
      vals.forEach(function (pair, idx) {
        if (idx >= p - 1) {
          var s = 0;
          for (var j = idx - p + 1; j <= idx; j++) s += vals[j][1];
          out[pair[0]] = s / p;
        }
      });
      return out;
    }
    var k = smooth(raw, 3);
    return { k: k, d: smooth(k, 3) };
  }
  function vwapSeries(candles) {
    var pv = 0, vol = 0;
    return candles.map(function (c) {
      pv += (c.h + c.l + c.c) / 3 * (c.v || 0);
      vol += c.v || 0;
      return vol > 0 ? pv / vol : null;
    });
  }
  function swingPoints(candles) {
    var pts = [];
    for (var i = 3; i < candles.length - 3; i++) {
      var isHigh = true, isLow = true;
      for (var j = i - 3; j <= i + 3; j++) {
        if (j === i) continue;
        if (candles[j].h > candles[i].h) isHigh = false;
        if (candles[j].l < candles[i].l) isLow = false;
      }
      if (isHigh) pts.push({ i: i, p: candles[i].h, kind: "high" });
      if (isLow) pts.push({ i: i, p: candles[i].l, kind: "low" });
    }
    return pts;
  }
  function srLevels(candles) {
    if (!candles.length) return { support: [], resistance: [] };
    var price = candles[candles.length - 1].c, clusters = [];
    swingPoints(candles).forEach(function (pt) {
      var placed = false;
      clusters.forEach(function (cl) {
        if (!placed && Math.abs(pt.p - cl.p) / cl.p * 100 <= 0.6) {
          cl.p = (cl.p * cl.n + pt.p) / (cl.n + 1); cl.n++; placed = true;
        }
      });
      if (!placed) clusters.push({ p: pt.p, n: 1 });
    });
    return {
      support: clusters.map(function (c) { return c.p; })
        .filter(function (p) { return p < price; })
        .sort(function (a, b) { return b - a; }).slice(0, 3),
      resistance: clusters.map(function (c) { return c.p; })
        .filter(function (p) { return p > price; })
        .sort(function (a, b) { return a - b; }).slice(0, 3)
    };
  }
  function patternMarks(candles) {
    var out = [];
    for (var i = Math.max(1, candles.length - 60); i < candles.length; i++) {
      var c = candles[i], prev = candles[i - 1];
      var rng = c.h - c.l;
      if (rng <= 0) continue;
      var body = Math.abs(c.c - c.o);
      var upper = c.h - Math.max(c.o, c.c);
      var lower = Math.min(c.o, c.c) - c.l;
      if (lower >= 2 * body && upper <= 0.5 * body && body > 0.02 * rng)
        out.push({ i: i, kind: "hammer", dir: 1 });
      else if (upper >= 2 * body && lower <= 0.5 * body)
        out.push({ i: i, kind: "shooting_star", dir: -1 });
      else if (body <= 0.1 * rng) out.push({ i: i, kind: "doji", dir: 0 });
      if (prev.c < prev.o && c.c > c.o && c.c >= prev.o && c.o <= prev.c)
        out.push({ i: i, kind: "bullish_engulfing", dir: 1 });
      else if (prev.c > prev.o && c.c < c.o && c.c <= prev.o && c.o >= prev.c)
        out.push({ i: i, kind: "bearish_engulfing", dir: -1 });
    }
    return out;
  }
  function divergenceLine(candles) {
    var rsi = rsiSeries(candles, 14);
    var lows = swingPoints(candles).filter(function (p) {
      return p.kind === "low" && rsi[p.i] != null;
    });
    var highs = swingPoints(candles).filter(function (p) {
      return p.kind === "high" && rsi[p.i] != null;
    });
    if (lows.length >= 2) {
      var a = lows[lows.length - 2], b = lows[lows.length - 1];
      if (b.p < a.p && rsi[b.i] > rsi[a.i])
        return { kind: "bullish", i1: a.i, p1: a.p, i2: b.i, p2: b.p };
    }
    if (highs.length >= 2) {
      var c = highs[highs.length - 2], d = highs[highs.length - 1];
      if (d.p > c.p && rsi[d.i] < rsi[c.i])
        return { kind: "bearish", i1: c.i, p1: c.p, i2: d.i, p2: d.p };
    }
    return null;
  }
  var IND_COLORS = { ma7: "#f59e0b", ma25: "#7c3aed", rsi: "#2563eb", ema9: "#0891b2", ema21: "#db2777", bb: "#64748b", macd: "#2563eb", macdSig: "#f59e0b", stochK: "#2563eb", stochD: "#db2777", vwap: "#9333ea" };
  function draw() {
    var candles = state.candles;
    var wrap = canvas.parentElement;
    var subCount = (state.ind.rsi ? 1 : 0) + (state.ind.macd ? 1 : 0)
      + (state.ind.stoch ? 1 : 0);
    var W = wrap.clientWidth, H = 340 + subCount * 90;
    canvas.style.height = H + "px";
    var dpr = window.devicePixelRatio || 1;
    if (canvas.width !== Math.round(W * dpr) || canvas.height !== Math.round(H * dpr)) {
      canvas.width = Math.round(W * dpr);
      canvas.height = Math.round(H * dpr);
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);
    if (!candles.length) { $("ohlc-line").textContent = ""; return; }

    var axisW = 66, timeH = 22;
    var plotW = W - axisW, plotH = H - timeH;
    var subH = subCount ? subCount * 76 : 0;
    var volH = Math.round((plotH - subH) * 0.16);
    var priceH = plotH - volH - subH - (subH ? 12 : 6);
    var volBottom = priceH + 6 + volH;
    var subTop = volBottom + 6;
    var lo = Infinity, hi = -Infinity, vmax = 0;
    candles.forEach(function (c) {
      lo = Math.min(lo, c.l); hi = Math.max(hi, c.h);
      vmax = Math.max(vmax, c.v || 0);
    });
    if (hi === lo) { hi = lo * 1.01 + 1e-12; lo = lo * 0.99; }
    var pad = (hi - lo) * 0.06;
    hi += pad; lo -= pad;
    var y = function (p) { return (hi - p) / (hi - lo) * priceH; };
    var slot = plotW / candles.length;
    var bodyW = Math.max(1, Math.min(14, slot * 0.65));
    var x = function (i) { return slot * i + slot / 2; };
    var gain = cssVar("--gain") || "#0a7d55";
    var loss = cssVar("--loss") || "#d43a2f";
    var dim = cssVar("--dim") || "#5d7268";
    var border = cssVar("--border") || "#d3ddd6";
    var surface = cssVar("--surface") || "#ffffff";

    ctx.font = "11px Vazirmatn, system-ui, sans-serif";
    /* grid + price labels */
    ctx.strokeStyle = border; ctx.fillStyle = dim; ctx.lineWidth = 1;
    for (var g = 0; g <= 4; g++) {
      var p = lo + (hi - lo) * g / 4, gy = Math.round(y(p)) + 0.5;
      ctx.beginPath(); ctx.moveTo(0, gy); ctx.lineTo(plotW, gy); ctx.stroke();
      ctx.textAlign = "left"; ctx.textBaseline = "middle";
      ctx.fillText(fmtAxisPrice(p), plotW + 6, gy);
    }
    /* time labels */
    ctx.textAlign = "center"; ctx.textBaseline = "top";
    var withDate = state.tf === "4h" || state.tf === "1d";
    var step = Math.max(1, Math.floor(candles.length / 5));
    for (var i = 0; i < candles.length; i += step) {
      ctx.fillText(fmtTime(candles[i].t, withDate), x(i), plotH + 5);
    }
    /* volume */
    if (vmax > 0) {
      candles.forEach(function (c, i) {
        var vh = (c.v || 0) / vmax * volH;
        ctx.globalAlpha = 0.35;
        ctx.fillStyle = c.c >= c.o ? gain : loss;
        ctx.fillRect(x(i) - bodyW / 2, volBottom - vh, bodyW, vh);
      });
      ctx.globalAlpha = 1;
    }
    /* candles */
    candles.forEach(function (c, i) {
      var up = c.c >= c.o;
      ctx.strokeStyle = up ? gain : loss;
      ctx.fillStyle = up ? gain : loss;
      ctx.beginPath();
      ctx.moveTo(x(i), y(c.h)); ctx.lineTo(x(i), y(c.l)); ctx.stroke();
      var top = y(Math.max(c.o, c.c));
      var hgt = Math.max(1, Math.abs(y(c.o) - y(c.c)));
      ctx.fillRect(x(i) - bodyW / 2, top, bodyW, hgt);
    });
    /* MA overlays */
    [["ma7", 7], ["ma25", 25]].forEach(function (cfg) {
      if (!state.ind[cfg[0]]) return;
      var series = smaSeries(candles, cfg[1]);
      ctx.strokeStyle = IND_COLORS[cfg[0]];
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      var started = false;
      series.forEach(function (v, i) {
        if (v == null) return;
        if (!started) { ctx.moveTo(x(i), y(v)); started = true; }
        else ctx.lineTo(x(i), y(v));
      });
      if (started) ctx.stroke();
      ctx.lineWidth = 1;
    });
    function drawLine(series, color, width, dash) {
      ctx.strokeStyle = color; ctx.lineWidth = width || 1.4;
      if (dash) ctx.setLineDash(dash);
      ctx.beginPath();
      var started = false;
      series.forEach(function (v, i) {
        if (v == null) return;
        if (!started) { ctx.moveTo(x(i), y(v)); started = true; }
        else ctx.lineTo(x(i), y(v));
      });
      if (started) ctx.stroke();
      ctx.setLineDash([]); ctx.lineWidth = 1;
    }
    if (state.ind.ema) {
      drawLine(emaSeries(candles, 9), IND_COLORS.ema9);
      drawLine(emaSeries(candles, 21), IND_COLORS.ema21);
    }
    if (state.ind.bb) {
      var bb = bbSeries(candles);
      drawLine(bb.upper, IND_COLORS.bb, 1.2, [5, 4]);
      drawLine(bb.mid, IND_COLORS.bb, 1);
      drawLine(bb.lower, IND_COLORS.bb, 1.2, [5, 4]);
    }
    if (state.ind.vwap) drawLine(vwapSeries(candles), IND_COLORS.vwap, 1.6);
    if (state.ind.sr) {
      var sr = srLevels(candles);
      ctx.font = "10px Vazirmatn, system-ui, sans-serif";
      sr.support.forEach(function (p) {
        if (p < lo || p > hi) return;
        ctx.strokeStyle = gain; ctx.setLineDash([6, 4]);
        ctx.beginPath(); ctx.moveTo(0, y(p)); ctx.lineTo(plotW, y(p));
        ctx.stroke(); ctx.setLineDash([]);
        ctx.fillStyle = gain; ctx.textAlign = "left";
        ctx.fillText(t("support_lbl") + " " + fmtAxisPrice(p), 4, y(p) - 6);
      });
      sr.resistance.forEach(function (p) {
        if (p < lo || p > hi) return;
        ctx.strokeStyle = loss; ctx.setLineDash([6, 4]);
        ctx.beginPath(); ctx.moveTo(0, y(p)); ctx.lineTo(plotW, y(p));
        ctx.stroke(); ctx.setLineDash([]);
        ctx.fillStyle = loss; ctx.textAlign = "left";
        ctx.fillText(t("resistance_lbl") + " " + fmtAxisPrice(p), 4, y(p) - 6);
      });
      ctx.font = "11px Vazirmatn, system-ui, sans-serif";
    }
    if (state.ind.patterns) {
      patternMarks(candles).forEach(function (m) {
        var cnd = candles[m.i];
        var col = m.dir > 0 ? gain : m.dir < 0 ? loss : dim;
        var my = m.dir >= 0 ? y(cnd.l) + 12 : y(cnd.h) - 12;
        ctx.fillStyle = col;
        ctx.beginPath();
        if (m.dir >= 0) {
          ctx.moveTo(x(m.i), my - 6); ctx.lineTo(x(m.i) - 5, my + 4);
          ctx.lineTo(x(m.i) + 5, my + 4);
        } else {
          ctx.moveTo(x(m.i), my + 6); ctx.lineTo(x(m.i) - 5, my - 4);
          ctx.lineTo(x(m.i) + 5, my - 4);
        }
        ctx.closePath(); ctx.fill();
        if (m.i >= candles.length - 3) {
          ctx.textAlign = "center"; ctx.textBaseline = "middle";
          ctx.fillText(m.kind.replace(/_/g, " "), x(m.i),
                       my + (m.dir >= 0 ? 14 : -14));
        }
      });
      var div = divergenceLine(candles);
      if (div) {
        ctx.strokeStyle = div.kind === "bullish" ? gain : loss;
        ctx.lineWidth = 1.6; ctx.setLineDash([3, 3]);
        ctx.beginPath();
        ctx.moveTo(x(div.i1), y(div.p1));
        ctx.lineTo(x(div.i2), y(div.p2));
        ctx.stroke(); ctx.setLineDash([]); ctx.lineWidth = 1;
      }
    }
    /* RSI sub-panel below volume */
    if (state.ind.rsi) {
      var rsi = rsiSeries(candles, 14);
      var rsiH = 64, rsiTop = subTop;
      var ry = function (v) { return rsiTop + (100 - v) / 100 * rsiH; };
      ctx.strokeStyle = border;
      ctx.beginPath(); ctx.moveTo(0, rsiTop + 0.5); ctx.lineTo(plotW, rsiTop + 0.5); ctx.stroke();
      ctx.setLineDash([3, 3]);
      [30, 70].forEach(function (lvl) {
        ctx.beginPath(); ctx.moveTo(0, ry(lvl)); ctx.lineTo(plotW, ry(lvl)); ctx.stroke();
        ctx.fillStyle = dim; ctx.textAlign = "left"; ctx.textBaseline = "middle";
        ctx.fillText(String(lvl), plotW + 6, ry(lvl));
      });
      ctx.setLineDash([]);
      ctx.fillStyle = IND_COLORS.rsi; ctx.textAlign = "left"; ctx.textBaseline = "top";
      ctx.fillText("RSI 14", 4, rsiTop + 3);
      ctx.strokeStyle = IND_COLORS.rsi; ctx.lineWidth = 1.6;
      ctx.beginPath();
      var rStarted = false;
      rsi.forEach(function (v, i) {
        if (v == null) return;
        if (!rStarted) { ctx.moveTo(x(i), ry(v)); rStarted = true; }
        else ctx.lineTo(x(i), ry(v));
      });
      if (rStarted) ctx.stroke();
      ctx.lineWidth = 1;
    }
    var nextSubTop = subTop + (state.ind.rsi ? 76 : 0);
    if (state.ind.macd) {
      var m = macdSeries(candles), mTop = nextSubTop, mH = 64;
      var mVals = m.macd.concat(m.signal).concat(m.hist)
        .filter(function (v) { return v != null; });
      var mMax = Math.max.apply(null, mVals.map(Math.abs).concat([1e-12]));
      var my2 = function (v) { return mTop + mH / 2 - v / mMax * (mH / 2 - 4); };
      ctx.strokeStyle = border;
      ctx.beginPath(); ctx.moveTo(0, mTop + 0.5); ctx.lineTo(plotW, mTop + 0.5); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(0, my2(0)); ctx.lineTo(plotW, my2(0)); ctx.stroke();
      m.hist.forEach(function (v, i) {
        if (v == null) return;
        ctx.globalAlpha = 0.5;
        ctx.fillStyle = v >= 0 ? gain : loss;
        ctx.fillRect(x(i) - bodyW / 2, Math.min(my2(0), my2(v)),
                     bodyW, Math.max(1, Math.abs(my2(v) - my2(0))));
      });
      ctx.globalAlpha = 1;
      [["macd", IND_COLORS.macd], ["signal", IND_COLORS.macdSig]]
        .forEach(function (pair) {
          ctx.strokeStyle = pair[1]; ctx.lineWidth = 1.4;
          ctx.beginPath();
          var started = false;
          m[pair[0]].forEach(function (v, i) {
            if (v == null) return;
            if (!started) { ctx.moveTo(x(i), my2(v)); started = true; }
            else ctx.lineTo(x(i), my2(v));
          });
          if (started) ctx.stroke();
          ctx.lineWidth = 1;
        });
      ctx.fillStyle = IND_COLORS.macd; ctx.textAlign = "left";
      ctx.textBaseline = "top"; ctx.fillText("MACD", 4, mTop + 3);
      nextSubTop += 76;
    }
    if (state.ind.stoch) {
      var st = stochSeries(candles), sTop = nextSubTop, sH = 64;
      var sy2 = function (v) { return sTop + (100 - v) / 100 * sH; };
      ctx.strokeStyle = border;
      ctx.beginPath(); ctx.moveTo(0, sTop + 0.5); ctx.lineTo(plotW, sTop + 0.5); ctx.stroke();
      ctx.setLineDash([3, 3]);
      [20, 80].forEach(function (lvl) {
        ctx.beginPath(); ctx.moveTo(0, sy2(lvl)); ctx.lineTo(plotW, sy2(lvl)); ctx.stroke();
        ctx.fillStyle = dim; ctx.textAlign = "left"; ctx.textBaseline = "middle";
        ctx.fillText(String(lvl), plotW + 6, sy2(lvl));
      });
      ctx.setLineDash([]);
      [["k", IND_COLORS.stochK], ["d", IND_COLORS.stochD]]
        .forEach(function (pair) {
          ctx.strokeStyle = pair[1]; ctx.lineWidth = 1.4;
          ctx.beginPath();
          var started = false;
          st[pair[0]].forEach(function (v, i) {
            if (v == null) return;
            if (!started) { ctx.moveTo(x(i), sy2(v)); started = true; }
            else ctx.lineTo(x(i), sy2(v));
          });
          if (started) ctx.stroke();
          ctx.lineWidth = 1;
        });
      ctx.fillStyle = IND_COLORS.stochK; ctx.textAlign = "left";
      ctx.textBaseline = "top"; ctx.fillText("STOCH", 4, sTop + 3);
    }
    /* last price line + tag */
    var last = candles[candles.length - 1];
    var ly = y(last.c);
    var lastUp = last.c >= last.o;
    ctx.strokeStyle = lastUp ? gain : loss;
    ctx.setLineDash([4, 4]);
    ctx.beginPath(); ctx.moveTo(0, ly); ctx.lineTo(plotW, ly); ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = lastUp ? gain : loss;
    ctx.fillRect(plotW + 2, ly - 9, axisW - 4, 18);
    ctx.fillStyle = surface;
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.fillText(fmtAxisPrice(last.c), plotW + axisW / 2, ly);
    /* crosshair */
    var ci = state.cross >= 0 && state.cross < candles.length
      ? state.cross : candles.length - 1;
    if (state.cross >= 0) {
      var cc = candles[ci];
      ctx.strokeStyle = dim; ctx.setLineDash([3, 3]);
      ctx.beginPath(); ctx.moveTo(x(ci), 0); ctx.lineTo(x(ci), plotH); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(0, y(cc.c)); ctx.lineTo(plotW, y(cc.c)); ctx.stroke();
      ctx.setLineDash([]);
    }
    renderOhlc(candles[ci], ci);
  }
  function renderOhlc(c, idx) {
    if (!c) { $("ohlc-line").textContent = ""; return; }
    var pct = c.o ? (c.c - c.o) / c.o * 100 : 0;
    var cls = pct >= 0 ? "gain" : "loss";
    $("ohlc-line").innerHTML =
      esc(fmtTime(c.t, true) + " " + fmtTime(c.t, false)) +
      " &nbsp;O <b>" + fmtAxisPrice(c.o) + "</b> H <b>" + fmtAxisPrice(c.h) +
      "</b> L <b>" + fmtAxisPrice(c.l) + "</b> C <b>" + fmtAxisPrice(c.c) +
      '</b> <span class="' + cls + '">' + fmtPct(pct) + "</span>" +
      " &nbsp;Vol <b>" + fmtCompact(c.v).replace("$", "") + "</b>";
    var legend = $("ind-legend");
    if (legend) {
      var parts = [];
      [["ma7", 7], ["ma25", 25]].forEach(function (cfg) {
        if (!state.ind[cfg[0]]) return;
        var v = smaSeries(state.candles, cfg[1])[idx];
        parts.push('<span style="color:' + IND_COLORS[cfg[0]] + '">● ' +
          cfg[0].toUpperCase() + " <b>" + (v == null ? "—" : fmtAxisPrice(v)) + "</b></span>");
      });
      if (state.ind.ema) {
        var ev = emaSeries(state.candles, 21)[idx];
        parts.push('<span style="color:' + IND_COLORS.ema21 + '">● EMA21 <b>'
          + (ev == null ? "—" : fmtAxisPrice(ev)) + "</b></span>");
      }
      if (state.ind.macd) {
        var mv = macdSeries(state.candles).hist[idx];
        parts.push('<span style="color:' + IND_COLORS.macd + '">● MACD <b>'
          + (mv == null ? "—" : mv.toPrecision(3)) + "</b></span>");
      }
      if (state.ind.stoch) {
        var sv = stochSeries(state.candles).k[idx];
        parts.push('<span style="color:' + IND_COLORS.stochK + '">● STOCH <b>'
          + (sv == null ? "—" : sv.toFixed(0)) + "</b></span>");
      }
      if (state.ind.rsi) {
        var rv = rsiSeries(state.candles, 14)[idx];
        parts.push('<span style="color:' + IND_COLORS.rsi + '">● RSI <b>' +
          (rv == null ? "—" : rv.toFixed(1)) + "</b></span>");
      }
      legend.innerHTML = parts.join(" &nbsp; ");
      legend.style.display = parts.length ? "" : "none";
    }
  }
  function pointerIndex(ev) {
    var rect = canvas.getBoundingClientRect();
    var px = (ev.touches ? ev.touches[0].clientX : ev.clientX) - rect.left;
    var plotW = rect.width - 66;
    var slot = plotW / Math.max(1, state.candles.length);
    var idx = Math.floor(px / slot);
    return Math.max(0, Math.min(state.candles.length - 1, idx));
  }
  canvas.addEventListener("mousemove", function (ev) {
    if (!state.candles.length) return;
    state.cross = pointerIndex(ev); draw();
  });
  canvas.addEventListener("mouseleave", function () { state.cross = -1; draw(); });
  canvas.addEventListener("touchstart", function (ev) {
    if (!state.candles.length) return;
    state.cross = pointerIndex(ev); draw();
  }, { passive: true });
  canvas.addEventListener("touchmove", function (ev) {
    if (!state.candles.length) return;
    state.cross = pointerIndex(ev); draw();
  }, { passive: true });
  window.addEventListener("resize", draw);

  /* ---------- chart data ---------- */
  function chartMsg(text) {
    var el = $("chart-msg");
    if (text) { el.textContent = text; el.style.display = "flex"; }
    else el.style.display = "none";
  }
  function loadChart() {
    if (!state.mint || state.chartLoading) return;
    state.chartLoading = true;
    if (!state.candles.length) chartMsg(t("loading"));
    api("/api/chart?mint=" + encodeURIComponent(state.mint) +
        "&tf=" + encodeURIComponent(state.tf) +
        (state.chain ? "&chain=" + encodeURIComponent(state.chain) : ""))
      .then(function (d) {
        state.chartLoading = false;
        if (!d.ok) {
          var key = { invalid_mint: "err_invalid_mint", no_pair: "err_no_pair",
                      rate_limited: "err_rate_limited" }[d.error] || "err_upstream";
          chartMsg(t(key));
          return;
        }
        state.meta = d.meta;
        state.candles = d.candles || [];
        state.cross = -1;
        chartMsg(state.candles.length ? "" : t("no_data"));
        renderStats(); renderPicker(); renderOrder(); draw();
        loadAnalysis();
      })
      .catch(function () {
        state.chartLoading = false;
        chartMsg(t("err_upstream"));
      });
  }
  function selectToken(mint) {
    if (!mint) return;
    state.mint = mint;
    state.meta = null;
    state.candles = [];
    if (String(mint).toUpperCase().indexOf("MAJOR:") === 0)
      state.tvSymbol = "BINANCE:" + String(mint).slice(6).toUpperCase() + "USDT";
    applyLabels();
    try {
      var url = new URL(window.location.href);
      url.searchParams.set("mint", mint);
      window.history.replaceState(null, "", url.toString());
    } catch (e) {}
    renderPicker();
    loadChart();
    loadToken();
  }

  /* ---------- token picker ---------- */
  function renderPicker() {
    var box = $("tok-list");
    if (!box) return;
    var items = isMajor()
      ? Object.keys(MAJOR_NAMES).map(function (sym) {
          return { mint: "MAJOR:" + sym, symbol: sym, name: MAJOR_NAMES[sym] };
        })
      : state.picker;
    box.innerHTML = items.map(function (it) {
      var badge = it.score != null
        ? '<span class="badge">' + esc(tf("score_badge", { score: it.score })) + "</span>"
        : "";
      var MAJ = {BTC:1,ETH:1,SOL:1,BNB:1,XRP:1,DOGE:1,ADA:1,TRX:1,LINK:1,
        AVAX:1,SUI:1,DOT:1,LTC:1,BCH:1,NEAR:1,UNI:1,ATOM:1,ETC:1,XLM:1,FIL:1};
      var iconSrc = "/static/coins/generic.png";
      if (it.mint && String(it.mint).indexOf("MAJOR:") === 0
          && MAJ[String(it.mint).slice(6).toUpperCase()]) {
        iconSrc = "/static/coins/"
          + String(it.mint).slice(6).toLowerCase() + ".png";
      } else if (it.icon_url && /^https:\/\//.test(it.icon_url)) {
        iconSrc = it.icon_url;
      }
      var icon = '<img class="tok-icon" src="' + esc(iconSrc)
        + '" alt="" loading="lazy" referrerpolicy="no-referrer" '
        + 'onerror="this.onerror=null;this.src=\'/static/coins/generic.png\'">';
      var boost = it.boosted
        ? ' <span class="boost-badge" title="' + esc(t("boosted_note")) + '">🚀</span>'
        : "";
      return '<button type="button" class="tok-row' +
        (it.mint === state.mint ? " active" : "") + '" data-mint="' + esc(it.mint) + '">' +
        '<span>' + icon + '<span class="sym">' + esc(it.symbol || "?") + '</span>' + boost + ' ' +
        '<span class="meta">' + esc(it.name || "") +
        (String(it.mint).indexOf("MAJOR:") === 0 ? "" : " · " + esc(shortAddr(it.mint))) +
        "</span></span>" + badge + "</button>";
    }).join("");
    box.querySelectorAll(".tok-row").forEach(function (b) {
      b.addEventListener("click", function () {
        selectToken(b.getAttribute("data-mint"));
        window.scrollTo({ top: 0, behavior: "smooth" });
      });
    });
  }
  function loadPicker() {
    if (TOKEN_MODE) return Promise.resolve();
    return Promise.all([
      api("/api/scores").catch(function () { return {}; }),
      api("/api/alerts").catch(function () { return {}; }),
      api("/api/watchlist").catch(function () { return {}; })
    ]).then(function (res) {
      var seen = {}, items = [];
      function add(mint, symbol, name, score, rec) {
        if (!mint || seen[mint]) return;
        seen[mint] = true;
        items.push({ mint: mint, symbol: symbol, name: name, score: score,
                     icon_url: rec && rec.icon_url,
                     boosted: !!(rec && rec.boosted) });
      }
      (res[0].scores || []).forEach(function (s) {
        add(s.mint, s.symbol, s.name, s.score, s);
      });
      (res[1].alerts || []).forEach(function (a) {
        add(a.mint, a.symbol, a.name, a.radar_score, a);
      });
      (res[2].mints || []).forEach(function (m) { add(m, shortAddr(m), "", null); });
      state.picker = items.slice(0, 20);
      renderPicker();
      if (!state.mint && state.picker.length) selectToken(state.picker[0].mint);
    });
  }

  /* ---------- order panel ---------- */
  function myPosition() {
    if (!state.me || !state.mint) return null;
    var found = null;
    (state.me.positions || []).forEach(function (p) {
      if (p.mint === state.mint) found = p;
    });
    return found;
  }
  function livePrice() {
    if (state.meta && state.meta.price_usd) return Number(state.meta.price_usd);
    if (state.candles.length) return state.candles[state.candles.length - 1].c;
    return null;
  }
  function availUsd() {
    if (!state.me) return null;
    if (state.side === "buy") return Number((state.me.stats || {}).cash_usd || 0);
    var pos = myPosition(), price = livePrice();
    if (!pos || !price) return 0;
    return pos.amount * price;
  }
  function localizeError(msg) {
    var s = String(msg || "");
    var map = [
      ["خیلی سریع", "err_rate"], ["قیمت زنده ندارد", "err_no_price"],
      ["حداقل مبلغ", "err_min"],
      ["حداکثر مبلغ هر ترید دستی $10,000", "err_max_coin"],
      ["حداکثر مبلغ", "err_max"],
      ["همین الان داری", "err_already"],
      ["حداکثر 5 پوزیشن", "err_max_pos_coin"],
      ["پوزیشن باز هم‌زمان", "err_max_pos"],
      ["موجودی مجازی کافی نیست", "err_balance"],
      ["این کوین رو نداری", "err_no_pos"], ["پوزیشن بازی برایش نیست", "err_no_pos"],
      ["mint معتبر نیست", "err_invalid_mint"], ["آدرس mint", "err_invalid_mint"],
      ["حد ضرر باید", "err_sl_range"], ["حد سود باید", "err_tp_range"],
      ["تریلینگ باید", "err_trail_range"]
    ];
    for (var i = 0; i < map.length; i++)
      if (s.indexOf(map[i][0]) >= 0) return t(map[i][1]);
    return s || t("err_generic");
  }
  function numInput(id) {
    var e = $(id);
    if (!e || !String(e.value).trim()) return null;
    var v = parseFloat(e.value);
    return isNaN(v) ? null : v;
  }
  /* SL/TP/trailing from a set of inputs; SL normalised to negative. */
  function ruleInputs(slId, tpId, trailId) {
    var out = {}, sl = numInput(slId), tp = numInput(tpId), tr = numInput(trailId);
    if (sl != null) out.sl_pct = -Math.abs(sl);
    if (tp != null) out.tp_pct = Math.abs(tp);
    if (tr != null) out.trailing_pct = Math.abs(tr);
    return out;
  }
  function rulesSummary(pos) {
    if (!pos || (pos.sl_pct == null && pos.tp_pct == null && !pos.trailing_pct)) return "";
    return tf("rules_summary", {
      sl: pos.sl_pct == null ? "—" : fmtPct(pos.sl_pct),
      tp: pos.tp_pct == null ? "—" : fmtPct(pos.tp_pct),
      tr: pos.trailing_pct ? fmtPct(pos.trailing_pct) : t("off_word")
    });
  }
  function renderOrder() {
    var authed = !!initData;
    $("order-body").style.display = authed ? "" : "none";
    $("auth-note").style.display = authed ? "none" : "";
    if (!authed) return;
    var sym = state.meta ? state.meta.symbol : "…";
    $("side-buy").className = "buy" + (state.side === "buy" ? " active" : "");
    $("side-sell").className = "sell" + (state.side === "sell" ? " active" : "");
    if ($("mode-market")) {
      $("mode-market").className = state.orderMode === "market" ? "active" : "";
      $("mode-limit").className = state.orderMode === "limit" ? "active" : "";
      $("limit-row").style.display = state.orderMode === "limit" ? "" : "none";
      $("adv-rules").style.display =
        (state.orderMode === "market" && state.side === "buy") ? "" : "none";
    }
    $("avail-lbl").textContent = t(state.side === "buy" ? "avail_buy" : "avail_sell");
    var avail = availUsd();
    $("avail-val").textContent = avail == null ? "…" : fmtUsd(avail);
    $("est-lbl").textContent = t(state.side === "buy" ? "est_buy" : "est_sell");
    var btn = $("trade-btn");
    btn.className = "big-trade " + state.side;
    btn.textContent = tf(state.orderMode === "limit"
      ? (state.side === "buy" ? "limit_buy" : "limit_sell")
      : (state.side === "buy" ? "market_buy" : "market_sell"), { sym: sym });
    updateEstimate();
    /* position box */
    var pos = myPosition(), price = livePrice();
    var box = $("pos-box");
    if (pos) {
      box.style.display = "";
      var value = price ? pos.amount * price : pos.amount * pos.entry_price;
      var pnl = value - pos.size_usd;
      var pnlPct = pos.size_usd ? pnl / pos.size_usd * 100 : 0;
      var rows = [
        [t("pos_qty"), fmtQty(pos.amount) + " " + esc(sym)],
        [t("pos_entry"), fmtPrice(pos.entry_price)],
        [t("pos_value"), fmtUsd(value)],
        [t("pos_pnl"), '<span class="' + (pnl >= 0 ? "gain" : "loss") + '">' +
          (pnl >= 0 ? "+" : "−") + fmtUsd(Math.abs(pnl)).slice(0) +
          " (" + fmtPct(pnlPct) + ")</span>"]
      ];
      var summary = rulesSummary(pos);
      if (summary) rows.push([t("rules_title"), esc(summary)]);
      [["rule-sl", pos.sl_pct], ["rule-tp", pos.tp_pct],
       ["rule-trail", pos.trailing_pct]].forEach(function (pair) {
        var inp = $(pair[0]);
        if (inp && document.activeElement !== inp)
          inp.value = pair[1] == null ? "" : String(pair[1]);
      });
      $("pos-stats").innerHTML = rows.map(function (r) {
        return '<div><div class="lbl">' + esc(r[0]) + '</div><div class="val tnum">' +
          r[1] + "</div></div>";
      }).join("");
    } else {
      box.style.display = "none";
    }
    /* contextual note */
    var note = $("order-note");
    if (state.side === "buy" && pos) {
      note.textContent = t("already_holding");
      note.className = "note err";
    } else if (state.orderMode === "market" && state.side === "sell" && !pos) {
      note.textContent = t("no_position");
      note.className = "note err";
    } else {
      note.textContent = t(isMajor() ? "order_rules_coin" : "order_rules");
      note.className = "note";
    }
    btn.disabled = !state.mint ||
      (state.orderMode === "market" && state.side === "sell" && !pos);
  }
  function updateEstimate() {
    var amt = parseFloat($("amt-input").value);
    var price = livePrice();
    var sym = state.meta ? state.meta.symbol : "";
    if (!amt || amt <= 0 || !price) { $("est-val").textContent = "—"; return; }
    $("est-val").textContent = "≈ " + fmtQty(amt / price) + " " + sym;
  }
  function loadMe() {
    if (!initData) { renderOrder(); return Promise.resolve(); }
    return api("/api/me").then(function (d) {
      if (d.ok) state.me = d;
      renderOrder();
    }).catch(function () { renderOrder(); });
  }
  function doTrade() {
    var amt = parseFloat($("amt-input").value);
    var avail = availUsd();
    if (!amt || amt <= 0) { toast(t("enter_amount"), true); return; }
    var trigger = null;
    if (state.orderMode === "limit") {
      trigger = numInput("trigger-input");
      if (!trigger || trigger <= 0) { toast(t("enter_trigger"), true); return; }
    }
    var btn = $("trade-btn");
    btn.disabled = true;
    btn.textContent = t("trading");
    var sym = state.meta ? state.meta.symbol : "";
    var req;
    if (state.orderMode === "limit") {
      req = api("/api/limit-orders", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mint: state.mint, side: state.side,
                               usd: amt, trigger_price: trigger })
      });
    } else if (state.side === "buy") {
      var body = { mint: state.mint, usd: amt };
      var rules = ruleInputs("sl-input", "tp-input", "trail-input");
      for (var k in rules) body[k] = rules[k];
      req = api("/api/buy", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body)
      });
    } else {
      var sellAll = avail && amt >= avail * 0.999;
      req = api("/api/sell", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mint: state.mint, usd: sellAll ? "all" : amt })
      });
    }
    req.then(function (d) {
      if (d.ok) {
        if (d.stats) state.me = d;  /* limit-order reply has no portfolio */
        toast(state.orderMode === "limit" ? t("limit_ok")
          : state.side === "buy"
            ? tf("bought_ok", { usd: fmtUsd(amt), sym: sym })
            : tf("sold_ok", { sym: sym }));
        $("amt-input").value = "";
        document.querySelectorAll("#pct-row button").forEach(function (b) {
          b.classList.remove("active");
        });
        if (state.orderMode === "limit") loadMe();
      } else {
        toast(localizeError(d.error), true);
      }
      renderOrder(); loadChart(); loadToken();
    }).catch(function () {
      toast(t("err_generic"), true);
      renderOrder();
    });
  }
  function doPriceAlert() {
    var target = numInput("alert-input");
    if (!target || target <= 0) { toast(t("enter_target"), true); return; }
    var btn = $("alert-btn");
    btn.disabled = true;
    api("/api/price-alerts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mint: state.mint, target_price: target })
    }).then(function (d) {
      btn.disabled = false;
      if (d.ok) { toast(t("alert_ok")); $("alert-input").value = ""; loadToken(); loadMe(); }
      else toast(localizeError(d.error), true);
    }).catch(function () { btn.disabled = false; toast(t("err_generic"), true); });
  }
  function doSaveRules() {
    var rules = ruleInputs("rule-sl", "rule-tp", "rule-trail");
    if (!Object.keys(rules).length) { toast(t("enter_amount"), true); return; }
    rules.mint = state.mint;
    var btn = $("rules-btn");
    btn.disabled = true;
    api("/api/position-rules", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(rules)
    }).then(function (d) {
      btn.disabled = false;
      if (d.ok) { toast(t("rules_ok")); loadMe(); loadToken(); }
      else toast(localizeError(d.error), true);
    }).catch(function () { btn.disabled = false; toast(t("err_generic"), true); });
  }
  function closePosition() {
    var sym = state.meta ? state.meta.symbol : "";
    var btn = $("close-pos-btn");
    btn.disabled = true;
    api("/api/sell", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mint: state.mint, usd: "all" })
    }).then(function (d) {
      btn.disabled = false;
      if (d.ok) {
        state.me = d;
        toast(tf("closed_ok", { sym: sym }));
      } else {
        toast(localizeError(d.error), true);
      }
      renderOrder(); loadChart(); loadToken();
    }).catch(function () {
      btn.disabled = false;
      toast(t("err_generic"), true);
    });
  }

  /* ---------- token page extras (TOKEN_MODE only) ---------- */
  function compLabel(name) {
    return STR["comp_" + name] ? t("comp_" + name) : name;
  }
  /* token profile enrichment: icon/header/description/links/boost.
     Every field is optional — missing profile renders nothing extra. */
  function linkLabel(link) {
    var type = String((link && link.type) || "").toLowerCase();
    if (type === "website" || type === "web") return t("link_website");
    if (type === "twitter" || type === "x") return t("link_twitter");
    if (type === "telegram") return t("link_telegram");
    if (type === "discord") return t("link_discord");
    if (type) return "🔗 " + type;
    try { return "🔗 " + new URL(link.url).hostname.replace(/^www\./, ""); }
    catch (e) { return t("link_link"); }
  }
  function renderProfile() {
    var box = $("tok-profile");
    var d = state.tokenData;
    var p = (d && d.profile) || {};
    var icon = $("tok-icon");
    if (icon) {
      var MAJ2 = {BTC:1,ETH:1,SOL:1,BNB:1,XRP:1,DOGE:1,ADA:1,TRX:1,
        LINK:1,AVAX:1,SUI:1,DOT:1,LTC:1,BCH:1,NEAR:1,UNI:1,ATOM:1,
        ETC:1,XLM:1,FIL:1};
      var sym2 = String((d && (d.symbol || (d.token && d.token.symbol)))
        || "").toUpperCase();
      var mint2 = String(state.mint || "");
      if (mint2.indexOf("MAJOR:") === 0
          && MAJ2[mint2.slice(6).toUpperCase()]) {
        icon.src = "/static/coins/" + mint2.slice(6).toLowerCase() + ".png";
        icon.style.display = "";
      } else if (p.icon_url && /^https:\/\//.test(p.icon_url)) {
        icon.src = p.icon_url;
        icon.style.display = "";
      } else if (MAJ2[sym2]) {
        icon.src = "/static/coins/" + sym2.toLowerCase() + ".png";
        icon.style.display = "";
      } else {
        icon.src = "/static/coins/generic.png";
        icon.style.display = "";
      }
      icon.onerror = function () {
        icon.onerror = null; icon.src = "/static/coins/generic.png";
      };
    }
    var header = $("tok-header");
    if (header) {
      if (p.header_url && /^https:\/\//.test(p.header_url)) {
        header.src = p.header_url;
        header.style.display = "";
      } else { header.removeAttribute("src"); header.style.display = "none"; }
    }
    if (!box) return;
    var html = "";
    if (p.boosted) {
      html += '<p style="margin:10px 0 0"><span class="boost-caution">'
        + esc(t("boosted_badge")) + "</span> "
        + '<span class="note">' + esc(t("boosted_note")) + "</span></p>";
    }
    if (p.description) {
      html += '<p class="tok-desc">' + esc(p.description) + "</p>";
    }
    var links = (p.links || []).filter(function (l) {
      return l && /^https?:\/\//.test(l.url || "");
    });
    if (links.length) {
      html += '<div class="chips">' + links.map(function (l) {
        return '<a class="chip link-chip" href="' + esc(l.url)
          + '" target="_blank" rel="noopener noreferrer">'
          + esc(linkLabel(l)) + "</a>";
      }).join("") + "</div>";
    }
    var orders = d && d.orders;
    if (orders && (orders.orders_count > 0 || orders.boosts_count > 0)) {
      html += '<p class="note" style="margin:10px 0 0">'
        + esc(tf("paid_orders", { orders: orders.orders_count || 0,
                                  boosts: orders.boosts_count || 0 }))
        + "</p>";
    }
    box.innerHTML = html;
    box.style.display = html ? "" : "none";
  }
  function renderTokenExtra() {
    if (!TOKEN_MODE) return;
    renderProfile();
    var d = state.tokenData;
    var note = $("token-auth-note");
    if (note) {
      note.textContent = t("token_auth_note");
      note.style.display = (d && !d.authenticated) ? "" : "none";
    }
    var radarBox = $("radar-box");
    var radarSection = radarBox && radarBox.closest
      ? radarBox.closest("section") : null;
    if (radarSection) radarSection.style.display = isMajor() ? "none" : "";
    if (radarBox && !isMajor()) {
      var r = d ? d.radar : null;
      if (!r || r.score == null) {
        radarBox.innerHTML = '<p class="sub">' + esc(t("radar_none")) + "</p>";
      } else {
        var bars = (r.components || []).map(function (c) {
          var pct = c.max ? Math.max(0, Math.min(100, c.points / c.max * 100)) : 0;
          return '<div class="bar-row"><span class="bl">' + esc(compLabel(c.name)) +
            '</span><div class="bar-track"><div class="bar-fill" style="width:' +
            pct.toFixed(0) + '%"></div></div><span class="bar-val tnum">' +
            c.points + "/" + c.max + "</span></div>";
        }).join("");
        radarBox.innerHTML = '<div class="radar-head"><span class="radar-score tnum">' +
          esc(String(r.score)) + '</span><span class="dim">/ ' +
          esc(String(r.max_score || 100)) + "</span></div>" + bars;
      }
    }
    var tradesBox = $("my-trades");
    if (tradesBox) {
      var trades = d ? d.my_trades : null;
      if (!trades || !trades.length) {
        tradesBox.innerHTML = '<p class="sub">' + esc(t("no_my_trades")) + "</p>";
      } else {
        tradesBox.innerHTML = '<div class="scroll"><table><tbody>' + trades.map(function (tr) {
          var cls = (tr.pnl_usd || 0) >= 0 ? "gain" : "loss";
          return "<tr><td class='tnum'>" + fmtUsd(tr.size_usd) + "</td>" +
            "<td class='tnum'>" + fmtPrice(tr.entry_price) + " ← " + fmtPrice(tr.exit_price) + "</td>" +
            "<td class='tnum " + cls + "'>" + fmtPct(tr.pnl_pct) + "</td>" +
            "<td>" + esc(tr.reason || "") + "</td></tr>";
        }).join("") + "</tbody></table></div>";
      }
    }
    var ordersBox = $("my-orders");
    if (ordersBox) {
      var orders = d ? d.my_limit_orders : null;
      if (!orders || !orders.length) {
        ordersBox.innerHTML = '<p class="sub">' + esc(t("no_my_orders")) + "</p>";
      } else {
        ordersBox.innerHTML = orders.map(function (o) {
          return '<div class="mini-row"><span><b>' +
            esc(t(o.side === "sell" ? "sell" : "buy")) + "</b> " +
            '<span class="tnum">' + fmtUsd(o.usd) + "</span> " + esc(t("at_price")) +
            ' <span class="tnum">' + fmtPrice(o.trigger_price) + "</span></span>" +
            '<button type="button" class="mini-btn" data-cancel-order="' +
            esc(String(o.id)) + '">' + esc(t("cancel_btn")) + "</button></div>";
        }).join("");
      }
    }
    var alertsBox = $("my-alerts");
    if (alertsBox) {
      var alerts = d ? d.my_price_alerts : null;
      if (!alerts || !alerts.length) {
        alertsBox.innerHTML = '<p class="sub">' + esc(t("no_my_alerts")) + "</p>";
      } else {
        alertsBox.innerHTML = alerts.map(function (a) {
          return '<div class="mini-row"><span>🔔 ' +
            esc(t(a.direction === "below" ? "below_word" : "above_word")) +
            ' <span class="tnum">' + fmtPrice(a.target_price) + "</span></span>" +
            '<button type="button" class="mini-btn" data-delete-alert="' +
            esc(String(a.id)) + '">' + esc(t("delete_btn")) + "</button></div>";
        }).join("");
      }
    }
  }
  function loadToken() {
    if (!TOKEN_MODE || !state.mint) return Promise.resolve();
    return api("/api/token?mint=" + encodeURIComponent(state.mint) +
        (state.chain ? "&chain=" + encodeURIComponent(state.chain) : ""))
      .then(function (d) {
        if (d.ok) {
          state.tokenData = d;
          if (d.meta && !state.meta) { state.meta = d.meta; renderStats(); }
        }
        renderTokenExtra();
      }).catch(function () { renderTokenExtra(); });
  }
  function tokenAction(path, id, okKey) {
    if (/^\d+$/.test(String(id))) id = Number(id);
    api(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id: id })
    }).then(function (d) {
      if (d.ok) { toast(t(okKey)); loadToken(); loadMe(); }
      else toast(localizeError(d.error), true);
    }).catch(function () { toast(t("err_generic"), true); });
  }

  /* ---------- TradingView tab (lazy) ---------- */
  function loadTradingView() {
    var container = $("tv-container");
    function build() {
      container.innerHTML = "";
      var holder = document.createElement("div");
      holder.id = "tv-widget-holder";
      holder.style.height = "100%";
      container.appendChild(holder);
      try {
        new window.TradingView.widget({
          container_id: "tv-widget-holder",
          symbol: state.tvSymbol,
          interval: "15",
          timezone: "Asia/Tehran",
          theme: window.matchMedia("(prefers-color-scheme: dark)").matches
            ? "dark" : "light",
          style: "1",
          locale: { fa: "fa", en: "en", ru: "ru", zh: "zh_CN" }[lang] || "en",
          autosize: true,
          allow_symbol_change: true,
          hide_side_toolbar: false
        });
      } catch (e) { /* note under the widget explains the VPN case */ }
    }
    if (state.tvLoaded && window.TradingView) { build(); return; }
    var script = document.createElement("script");
    script.src = "https://s3.tradingview.com/tv.js";
    script.onload = function () { state.tvLoaded = true; build(); };
    script.onerror = function () { /* VPN note stays visible */ };
    document.head.appendChild(script);
  }
  function switchTab(tab) {
    if (!$("tab-memes")) return;
    state.tab = tab;
    $("tab-memes").classList.toggle("active", tab === "memes");
    $("tab-tv").classList.toggle("active", tab === "tv");
    $("pane-memes").style.display = tab === "memes" ? "" : "none";
    $("pane-tv").style.display = tab === "tv" ? "" : "none";
    if (tab === "tv") loadTradingView();
    if (tab === "memes") draw();
  }


  /* ---------- analysis + signal builder ---------- */
  var COND_TYPES = ["rsi_below", "rsi_above", "price_above_ema",
    "price_below_ema", "ema_cross_up", "ema_cross_down",
    "macd_cross_up", "macd_cross_down", "bb_lower_touch",
    "bb_upper_touch", "bb_break_up", "bb_break_down",
    "price_move_pct", "volume_spike"];
  var PRESETS = ["rsi_oversold_buy", "rsi_overbought_sell",
    "macd_cross_up", "ema_cross_up", "bb_lower_bounce",
    "combo_bullish", "volume_spike"];
  function loadAnalysis() {
    var box = $("analysis-box"), badge = $("bias-badge");
    if (!box || !state.mint) return;
    api("/api/analysis?mint=" + encodeURIComponent(state.mint) +
        "&tf=" + encodeURIComponent(state.tf) + "&lang=" + lang +
        (state.chain ? "&chain=" + encodeURIComponent(state.chain) : ""))
      .then(function (d) {
        if (!d.ok) { box.textContent = d.text || t("no_data"); return; }
        box.innerText = d.text;
        if (badge && d.analysis) {
          badge.textContent = t("bias_" + d.analysis.bias) + " "
            + d.analysis.confidence + (lang === "fa" ? "٪" : "%");
          badge.className = "bias-badge " + d.analysis.bias;
          badge.style.display = "";
        }
        var card = $("analysis-card-link");
        if (card && d.card_url) {
          card.href = d.card_url;
          card.textContent = t("analysis_card_btn");
          card.style.display = "";
        }
      }).catch(function () {});
  }
  function condRowHtml(n) {
    var opts = COND_TYPES.map(function (c) {
      return '<option value="' + c + '">' + c.replace(/_/g, " ")
        + "</option>";
    }).join("");
    return '<div class="sig-cond"><select id="sig-cond-' + n + '">' + opts
      + '</select><input type="number" step="any" id="sig-val-' + n
      + '" placeholder="' + t("cond_value") + '" dir="ltr"></div>';
  }
  function renderSignalBuilder() {
    var box = $("signals-box");
    if (!box) return;
    setText("signals-title", t("signals_title"));
    setText("signals-sub", t("signals_sub"));
    var presetOpts = PRESETS.map(function (p) {
      return '<option value="' + p + '">' + p.replace(/_/g, " ")
        + "</option>";
    }).join("");
    box.innerHTML =
      condRowHtml(0) + condRowHtml(1) + condRowHtml(2)
      + '<div class="sig-cond"><select id="sig-logic">'
      + '<option value="and">' + t("logic_and") + "</option>"
      + '<option value="or">' + t("logic_or") + "</option></select>"
      + '<select id="sig-action">'
      + '<option value="alert">' + t("action_alert") + "</option>"
      + '<option value="buy">' + t("action_buy") + "</option>"
      + '<option value="sell">' + t("action_sell") + "</option></select>"
      + '<input type="number" step="any" id="sig-usd" placeholder="'
      + t("rule_amount") + '" dir="ltr"></div>'
      + '<div class="sig-cond"><label>' + t("preset_lbl")
      + '</label><select id="sig-preset">' + presetOpts + "</select></div>"
      + '<div class="row" style="margin-top:10px">'
      + '<button class="action" type="button" id="sig-create">'
      + t("rule_create") + "</button>"
      + '<button class="action" type="button" id="sig-backtest">'
      + t("backtest_btn") + "</button></div>"
      + '<div id="sig-rules" style="margin-top:12px"></div>'
      + '<div id="sig-bt-result" class="sub" style="margin-top:10px;white-space:pre-line"></div>';
    on("sig-create", "click", createRule);
    on("sig-backtest", "click", runBacktest);
    loadRules();
  }
  function collectConditions() {
    var conds = [];
    for (var n = 0; n < 3; n++) {
      var sel = $("sig-cond-" + n), val = $("sig-val-" + n);
      if (!sel) continue;
      if (n > 0 && (!val || val.value === "")
          && ["rsi_below", "rsi_above", "price_move_pct",
              "volume_spike"].indexOf(sel.value) >= 0) continue;
      var cond = { type: sel.value };
      if (val && val.value !== "") cond.value = Number(val.value);
      conds.push(cond);
      if (n === 0 && conds.length && !$("sig-val-1").value
          && ["ema_cross_up", "ema_cross_down", "macd_cross_up",
              "macd_cross_down", "bb_lower_touch", "bb_upper_touch",
              "bb_break_up", "bb_break_down"].indexOf(sel.value) >= 0) {
        /* single no-value condition is fine; extra rows optional */
      }
    }
    /* drop duplicate default rows beyond the first when untouched */
    return conds.slice(0, 1).concat(conds.slice(1).filter(function (c, i) {
      var v = $("sig-val-" + (i + 1));
      return v && v.value !== "";
    }));
  }
  function createRule() {
    if (!initData) { toast(t("rules_auth"), true); return; }
    var body = {
      mint: state.mint,
      symbol: state.meta ? state.meta.symbol : state.mint,
      tf: state.tf, conditions: collectConditions(),
      logic: $("sig-logic").value, action: $("sig-action").value,
      usd: $("sig-usd").value ? Number($("sig-usd").value) : null
    };
    api("/api/signal-rules", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    }).then(function (d) {
      if (d.ok) { toast(t("rule_created")); loadRules(); }
      else toast(localizeError(d.error), true);
    }).catch(function () { toast(t("err_generic"), true); });
  }
  function loadRules() {
    var box = $("sig-rules");
    if (!box) return;
    if (!initData) { box.innerHTML = '<p class="sub">'
      + t("rules_auth") + "</p>"; return; }
    api("/api/signal-rules").then(function (d) {
      if (!d.ok || !d.rules || !d.rules.length) {
        box.innerHTML = '<p class="sub">' + t("rules_none") + "</p>";
        return;
      }
      box.innerHTML = d.rules.map(function (r) {
        var conds = (r.conditions || []).map(function (c) {
          return c.type.replace(/_/g, " ")
            + (c.value != null ? " " + c.value : "");
        }).join(r.logic === "or" ? " / " : " + ");
        return '<div class="tok-row"><span>'
          + (r.enabled ? "🟢 " : "⚪ ") + esc(r.symbol) + " (" + esc(r.tf)
          + ") — " + esc(conds) + " → " + esc(r.action)
          + (r.usd ? " $" + r.usd : "") + '</span><span>'
          + '<button type="button" data-rule-toggle="' + esc(r.id)
          + '">⏯</button> <button type="button" data-rule-del="'
          + esc(r.id) + '">' + t("delete_btn") + "</button></span></div>";
      }).join("");
      box.querySelectorAll("[data-rule-del]").forEach(function (b) {
        b.addEventListener("click", function () {
          api("/api/signal-rules/delete", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ id: b.getAttribute("data-rule-del") })
          }).then(function () { loadRules(); });
        });
      });
      box.querySelectorAll("[data-rule-toggle]").forEach(function (b) {
        b.addEventListener("click", function () {
          api("/api/signal-rules/toggle", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(
              { id: b.getAttribute("data-rule-toggle") })
          }).then(function () { loadRules(); });
        });
      });
    }).catch(function () {});
  }
  function runBacktest() {
    var out = $("sig-bt-result");
    var body = { mint: state.mint, tf: state.tf, lang: lang,
                 preset: $("sig-preset").value,
                 chain: state.chain || undefined };
    api("/api/backtest", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    }).then(function (d) {
      if (!d.ok) { toast(localizeError(d.error), true); return; }
      var eq = (d.result && d.result.equity) || [];
      var spark = eq.map(function (v) {
        return v >= 100 ? "▂" : "▁";
      }).join("");
      out.innerText = d.text + (spark ? "\n" + spark : "");
    }).catch(function () { toast(t("err_generic"), true); });
  }

  /* ---------- wiring ---------- */
  function on(id, ev, fn) { var e = $(id); if (e) e.addEventListener(ev, fn); }
  document.querySelectorAll(".lang-switch button").forEach(function (b) {
    b.addEventListener("click", function () { setLang(b.getAttribute("data-lang")); });
  });
  on("tab-memes", "click", function () { switchTab("memes"); });
  on("tab-tv", "click", function () { switchTab("tv"); });
  document.querySelectorAll("#tv-symbols button").forEach(function (b) {
    b.addEventListener("click", function () {
      state.tvSymbol = b.getAttribute("data-sym");
      document.querySelectorAll("#tv-symbols button").forEach(function (x) {
        x.classList.toggle("active", x === b);
      });
      loadTradingView();
    });
  });
  document.querySelectorAll("#tf-row button").forEach(function (b) {
    b.addEventListener("click", function () {
      state.tf = b.getAttribute("data-tf");
      document.querySelectorAll("#tf-row button").forEach(function (x) {
        x.classList.toggle("active", x === b);
      });
      state.candles = [];
      loadChart();
    });
  });
  document.querySelectorAll("#ind-row button").forEach(function (b) {
    b.addEventListener("click", function () {
      var k = b.getAttribute("data-ind");
      state.ind[k] = !state.ind[k];
      saveIndicators();
      applyLabels();
      draw();
    });
  });
  on("mint-go", "click", function () {
    var v = $("mint-input").value.trim();
    if (!v) return;
    if (MAJOR_NAMES[v.toUpperCase()]) v = "MAJOR:" + v.toUpperCase();
    selectToken(v);
  });
  on("mint-input", "keydown", function (ev) {
    if (ev.key === "Enter") $("mint-go").click();
  });
  on("side-buy", "click", function () { state.side = "buy"; renderOrder(); });
  on("side-sell", "click", function () { state.side = "sell"; renderOrder(); });
  on("mode-market", "click", function () { state.orderMode = "market"; renderOrder(); });
  on("mode-limit", "click", function () {
    state.orderMode = "limit";
    var price = livePrice();
    if (price && $("trigger-input") && !$("trigger-input").value)
      $("trigger-input").value = String(price);
    renderOrder();
  });
  document.querySelectorAll("#pct-row button").forEach(function (b) {
    b.addEventListener("click", function () {
      var avail = availUsd();
      if (avail == null) return;
      var pct = Number(b.getAttribute("data-pct"));
      var amt = avail * pct / 100;
      $("amt-input").value = amt > 0 ? String(Math.round(amt * 100) / 100) : "";
      document.querySelectorAll("#pct-row button").forEach(function (x) {
        x.classList.toggle("active", x === b);
      });
      updateEstimate();
    });
  });
  on("amt-input", "input", function () {
    document.querySelectorAll("#pct-row button").forEach(function (b) {
      b.classList.remove("active");
    });
    updateEstimate();
  });
  on("trade-btn", "click", doTrade);
  on("close-pos-btn", "click", closePosition);
  on("alert-btn", "click", doPriceAlert);
  on("rules-btn", "click", doSaveRules);
  document.addEventListener("click", function (ev) {
    var c = ev.target.closest ? ev.target.closest("[data-cancel-order]") : null;
    if (c) { tokenAction("/api/limit-orders/cancel",
                         c.getAttribute("data-cancel-order"), "cancelled_ok"); return; }
    var d = ev.target.closest ? ev.target.closest("[data-delete-alert]") : null;
    if (d) tokenAction("/api/price-alerts/delete",
                       d.getAttribute("data-delete-alert"), "deleted_ok");
  });

  /* ---------- init + auto-refresh ---------- */
  applyLabels();
  renderOrder();
  renderSignalBuilder();
  var params = new URLSearchParams(window.location.search);
  var startMint = params.get("mint");
  var startSymbol = params.get("symbol");
  if (startSymbol) {
    state.mint = "MAJOR:" + startSymbol.toUpperCase();
    state.tvSymbol = "BINANCE:" + startSymbol.toUpperCase() + "USDT";
  } else if (startMint) state.mint = startMint;
  state.chain = params.get("chain") ||
    (state.mint && /^0x[0-9a-fA-F]{40}$/.test(state.mint) ? "bsc" : null);
  applyLabels();
  loadPicker().then(function () {
    if (state.mint && !state.candles.length) loadChart();
  });
  loadToken();
  loadMe();
  setInterval(function () {
    if (document.hidden || state.tab !== "memes") return;
    loadChart();
    loadMe();
    loadToken();
  }, 30000);
})();
