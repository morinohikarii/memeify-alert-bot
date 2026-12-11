/* Memeify chart page — TradingView-style meme candles + paper order panel.
   Self-contained: canvas chart, no external assets except the optional
   TradingView widget (lazy-loaded only when its tab is opened).
   Paper trading ONLY — virtual money, no wallet, no real trades.
   i18n: fa (default, RTL) / en / ru / zh (LTR), shared localStorage key
   "memeify-lang" with the dashboard and mini-app. */
(function () {
  "use strict";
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
    err_already: ["این کوین را همین حالا داری (اول بفروشش).", "You already hold this coin (sell it first).", "Эта монета у вас уже есть (сначала продайте).", "你已经持有该代币（请先卖出）。"],
    err_max_pos: ["حداکثر ۳ پوزیشن باز هم‌زمان داری.", "You already have the maximum 3 open positions.", "У вас уже максимум — 3 открытые позиции.", "你已有最多 3 个持仓。"],
    err_balance: ["موجودی مجازی کافی نیست.", "Not enough virtual balance.", "Недостаточно виртуального баланса.", "虚拟余额不足。"],
    err_no_pos: ["این کوین را نداری (پوزیشن بازی برایش نیست).", "You don't hold this coin (no open position).", "Этой монеты у вас нет (нет открытой позиции).", "你没有该代币（无持仓）。"],
    err_generic: ["انجام نشد — دوباره تلاش کن.", "It didn't go through — try again.", "Не получилось — попробуйте ещё раз.", "未成功——请重试。"],
    tv_note: ["نمودار TradingView برای نمادهای اصلی است (میم‌کوین‌ها آنجا نیستند — برای میم‌ها تب «میم‌ها» را ببین). اگر این بخش خالی ماند، TradingView از شبکه‌ات باز نمی‌شود و به VPN نیاز دارد.", "The TradingView chart is for major symbols (meme coins aren't listed there — see the Memes tab for those). If this stays blank, TradingView is unreachable from your network and needs a VPN.", "График TradingView — для основных символов (мемкоинов там нет — для них вкладка «Мемкоины»). Если здесь пусто, TradingView недоступен из вашей сети и нужен VPN.", "TradingView 图表用于主流交易对（迷因币不在其中——迷因币请看「迷因币」标签）。如果此处空白，说明你的网络无法访问 TradingView，需要 VPN。"],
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
    chartLoading: false
  };

  /* ---------- static labels ---------- */
  function applyLabels() {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "fa" ? "rtl" : "ltr";
    document.title = t("title");
    $("page-title").textContent = t("page_title");
    $("page-sub").textContent = t("page_sub");
    $("back-link").textContent = t("back_panel");
    $("back-link").href = initData ? "/app" : "/";
    $("tab-memes").textContent = t("tab_memes");
    $("picker-title").textContent = t("picker_title");
    $("picker-sub").textContent = t("picker_sub");
    $("mint-input").placeholder = t("ph_mint");
    $("mint-go").textContent = t("show_chart");
    $("order-title").textContent = t("order_title");
    $("paper-tag").textContent = t("paper_tag");
    $("side-buy").textContent = t("buy");
    $("side-sell").textContent = t("sell");
    $("pos-title").textContent = t("pos_title");
    $("close-pos-btn").textContent = t("close_pos");
    $("auth-note").textContent = t("auth_note");
    $("tv-note").textContent = t("tv_note");
    $("page-footer").textContent = t("footer");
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
    renderStats(); renderPicker(); renderOrder(); draw();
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
    $("tok-symbol").textContent = m.symbol || "?";
    $("tok-name").textContent = (m.name || "") + " · " + shortAddr(m.mint);
    $("tok-price").textContent = fmtPrice(m.price_usd);
    $("tok-price").className = "tok-price tnum " +
      ((m.change_h24 || 0) >= 0 ? "gain" : "loss");
    $("tok-chips").innerHTML =
      chip("5m", m.change_m5) + chip("1h", m.change_h1) + chip("24h", m.change_h24);
    var bs = (m.buys_h24 == null && m.sells_h24 == null) ? unknown()
      : '<span class="gain">' + (m.buys_h24 || 0) + '</span> / <span class="loss">' +
        (m.sells_h24 || 0) + "</span>";
    var rows = [
      [t("liquidity"), fmtCompact(m.liquidity_usd)],
      [t("mcap"), fmtCompact(m.market_cap_usd != null ? m.market_cap_usd : m.fdv_usd)],
      [t("volume24"), fmtCompact(m.volume_h24_usd)],
      [t("buys_sells"), bs],
      [t("radar"), m.radar_score == null ? unknown() : String(m.radar_score) + " / 100"]
    ];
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
  function draw() {
    var candles = state.candles;
    var wrap = canvas.parentElement;
    var W = wrap.clientWidth, H = 340;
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
    var volH = Math.round(plotH * 0.16);
    var priceH = plotH - volH - 6;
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
        ctx.fillRect(x(i) - bodyW / 2, plotH - vh, bodyW, vh);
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
    renderOhlc(candles[ci]);
  }
  function renderOhlc(c) {
    if (!c) { $("ohlc-line").textContent = ""; return; }
    var pct = c.o ? (c.c - c.o) / c.o * 100 : 0;
    var cls = pct >= 0 ? "gain" : "loss";
    $("ohlc-line").innerHTML =
      esc(fmtTime(c.t, true) + " " + fmtTime(c.t, false)) +
      " &nbsp;O <b>" + fmtAxisPrice(c.o) + "</b> H <b>" + fmtAxisPrice(c.h) +
      "</b> L <b>" + fmtAxisPrice(c.l) + "</b> C <b>" + fmtAxisPrice(c.c) +
      '</b> <span class="' + cls + '">' + fmtPct(pct) + "</span>" +
      " &nbsp;Vol <b>" + fmtCompact(c.v).replace("$", "") + "</b>";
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
        "&tf=" + encodeURIComponent(state.tf))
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
      })
      .catch(function () {
        state.chartLoading = false;
        chartMsg(t("err_upstream"));
      });
  }
  function selectToken(mint) {
    if (!mint) return;
    state.mint = mint;
    state.candles = [];
    try {
      var url = new URL(window.location.href);
      url.searchParams.set("mint", mint);
      window.history.replaceState(null, "", url.toString());
    } catch (e) {}
    renderPicker();
    loadChart();
  }

  /* ---------- token picker ---------- */
  function renderPicker() {
    var box = $("tok-list");
    box.innerHTML = state.picker.map(function (it) {
      var badge = it.score != null
        ? '<span class="badge">' + esc(tf("score_badge", { score: it.score })) + "</span>"
        : "";
      return '<button type="button" class="tok-row' +
        (it.mint === state.mint ? " active" : "") + '" data-mint="' + esc(it.mint) + '">' +
        '<span><span class="sym">' + esc(it.symbol || "?") + '</span> ' +
        '<span class="meta">' + esc(it.name || "") + " · " + esc(shortAddr(it.mint)) +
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
    return Promise.all([
      api("/api/scores").catch(function () { return {}; }),
      api("/api/alerts").catch(function () { return {}; }),
      api("/api/watchlist").catch(function () { return {}; })
    ]).then(function (res) {
      var seen = {}, items = [];
      function add(mint, symbol, name, score) {
        if (!mint || seen[mint]) return;
        seen[mint] = true;
        items.push({ mint: mint, symbol: symbol, name: name, score: score });
      }
      (res[0].scores || []).forEach(function (s) {
        add(s.mint, s.symbol, s.name, s.score);
      });
      (res[1].alerts || []).forEach(function (a) {
        add(a.mint, a.symbol, a.name, a.radar_score);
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
      ["حداقل مبلغ", "err_min"], ["حداکثر مبلغ", "err_max"],
      ["همین الان داری", "err_already"], ["پوزیشن باز هم‌زمان", "err_max_pos"],
      ["موجودی مجازی کافی نیست", "err_balance"],
      ["این کوین رو نداری", "err_no_pos"], ["پوزیشن بازی برایش نیست", "err_no_pos"],
      ["mint معتبر نیست", "err_invalid_mint"], ["آدرس mint", "err_invalid_mint"]
    ];
    for (var i = 0; i < map.length; i++)
      if (s.indexOf(map[i][0]) >= 0) return t(map[i][1]);
    return s || t("err_generic");
  }
  function renderOrder() {
    var authed = !!initData;
    $("order-body").style.display = authed ? "" : "none";
    $("auth-note").style.display = authed ? "none" : "";
    if (!authed) return;
    var sym = state.meta ? state.meta.symbol : "…";
    $("side-buy").className = "buy" + (state.side === "buy" ? " active" : "");
    $("side-sell").className = "sell" + (state.side === "sell" ? " active" : "");
    $("avail-lbl").textContent = t(state.side === "buy" ? "avail_buy" : "avail_sell");
    var avail = availUsd();
    $("avail-val").textContent = avail == null ? "…" : fmtUsd(avail);
    $("est-lbl").textContent = t(state.side === "buy" ? "est_buy" : "est_sell");
    var btn = $("trade-btn");
    btn.className = "big-trade " + state.side;
    btn.textContent = tf(state.side === "buy" ? "market_buy" : "market_sell", { sym: sym });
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
    } else if (state.side === "sell" && !pos) {
      note.textContent = t("no_position");
      note.className = "note err";
    } else {
      note.textContent = t("order_rules");
      note.className = "note";
    }
    btn.disabled = !state.mint ||
      (state.side === "sell" && !pos);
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
    var btn = $("trade-btn");
    btn.disabled = true;
    btn.textContent = t("trading");
    var sym = state.meta ? state.meta.symbol : "";
    var req;
    if (state.side === "buy") {
      req = api("/api/buy", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mint: state.mint, usd: amt })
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
        state.me = d;
        toast(state.side === "buy"
          ? tf("bought_ok", { usd: fmtUsd(amt), sym: sym })
          : tf("sold_ok", { sym: sym }));
        $("amt-input").value = "";
        document.querySelectorAll("#pct-row button").forEach(function (b) {
          b.classList.remove("active");
        });
      } else {
        toast(localizeError(d.error), true);
      }
      renderOrder(); loadChart();
    }).catch(function () {
      toast(t("err_generic"), true);
      renderOrder();
    });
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
      renderOrder(); loadChart();
    }).catch(function () {
      btn.disabled = false;
      toast(t("err_generic"), true);
    });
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
    state.tab = tab;
    $("tab-memes").classList.toggle("active", tab === "memes");
    $("tab-tv").classList.toggle("active", tab === "tv");
    $("pane-memes").style.display = tab === "memes" ? "" : "none";
    $("pane-tv").style.display = tab === "tv" ? "" : "none";
    if (tab === "tv") loadTradingView();
    if (tab === "memes") draw();
  }

  /* ---------- wiring ---------- */
  document.querySelectorAll(".lang-switch button").forEach(function (b) {
    b.addEventListener("click", function () { setLang(b.getAttribute("data-lang")); });
  });
  $("tab-memes").addEventListener("click", function () { switchTab("memes"); });
  $("tab-tv").addEventListener("click", function () { switchTab("tv"); });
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
  $("mint-go").addEventListener("click", function () {
    var v = $("mint-input").value.trim();
    if (v) selectToken(v);
  });
  $("mint-input").addEventListener("keydown", function (ev) {
    if (ev.key === "Enter") $("mint-go").click();
  });
  $("side-buy").addEventListener("click", function () {
    state.side = "buy"; renderOrder();
  });
  $("side-sell").addEventListener("click", function () {
    state.side = "sell"; renderOrder();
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
  $("amt-input").addEventListener("input", function () {
    document.querySelectorAll("#pct-row button").forEach(function (b) {
      b.classList.remove("active");
    });
    updateEstimate();
  });
  $("trade-btn").addEventListener("click", doTrade);
  $("close-pos-btn").addEventListener("click", closePosition);

  /* ---------- init + auto-refresh ---------- */
  applyLabels();
  renderOrder();
  var params = new URLSearchParams(window.location.search);
  var startMint = params.get("mint");
  if (startMint) state.mint = startMint;
  loadPicker().then(function () {
    if (state.mint && !state.candles.length) loadChart();
  });
  loadMe();
  setInterval(function () {
    if (document.hidden || state.tab !== "memes") return;
    loadChart();
    loadMe();
  }, 30000);
})();
