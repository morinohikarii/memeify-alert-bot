"""Memeify majors mode — top real coins (BTC/ETH/…) paper market.

One codebase, two instances: config "mode": "meme" (default, pump.fun/
BSC memecoins) or "majors" (this module: top ~20 coins by market cap).
Data: Binance public API (no key; verified reachable from SG), cached
60s, fail-soft. Virtual money only — signals are educational/paper,
never a promise. Positions use mint "MAJOR:BTC" so the existing paper
engine, orders, journal and leaderboard work unchanged.
"""

import json
import time
import urllib.parse
import urllib.request

MAJORS = [
    ("BTC", "Bitcoin"), ("ETH", "Ethereum"), ("SOL", "Solana"),
    ("BNB", "BNB"), ("XRP", "XRP"), ("DOGE", "Dogecoin"),
    ("ADA", "Cardano"), ("TRX", "TRON"), ("LINK", "Chainlink"),
    ("AVAX", "Avalanche"), ("SUI", "Sui"), ("DOT", "Polkadot"),
    ("LTC", "Litecoin"), ("BCH", "Bitcoin Cash"), ("NEAR", "NEAR"),
    ("UNI", "Uniswap"), ("ATOM", "Cosmos"), ("ETC", "Ethereum Classic"),
    ("XLM", "Stellar"), ("FIL", "Filecoin"),
]
SYMBOLS = [s for s, _ in MAJORS]
NAMES = dict(MAJORS)
PREFIX = "MAJOR:"

BINANCE = "https://api.binance.com/api/v3"
_cache = {}


def mode_of(cfg):
    return "majors" if (cfg or {}).get("mode") == "majors" else "meme"


def is_major_symbol(text):
    return (text or "").strip().upper() in NAMES


def mint_of(symbol):
    return PREFIX + symbol.strip().upper()


def symbol_of_mint(mint):
    m = (mint or "").strip()
    return m[len(PREFIX):].upper() if m.upper().startswith(PREFIX) else None


def _get_json(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": "memeify/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def _cached(key, ttl, fn):
    now = time.time()
    hit = _cache.get(key)
    if hit and now - hit[0] < ttl:
        return hit[1]
    try:
        value = fn()
    except Exception:
        return hit[1] if hit else None
    _cache[key] = (now, value)
    return value


def fetch_tickers(fetch=None):
    """{symbol: {price, change24h_pct, volume_usd}} or {} on failure."""
    def _fetch():
        syms = json.dumps([s + "USDT" for s in SYMBOLS], separators=(",", ":"))
        rows = (fetch or _get_json)(
            f"{BINANCE}/ticker/24hr?symbols={urllib.parse.quote(syms)}")
        out = {}
        for row in rows or []:
            sym = (row.get("symbol") or "").replace("USDT", "")
            if sym in NAMES:
                out[sym] = {
                    "price": float(row["lastPrice"]),
                    "change24h_pct": float(row["priceChangePercent"]),
                    "volume_usd": float(row.get("quoteVolume") or 0),
                    "high24h": float(row["highPrice"]) if row.get("highPrice") else None,
                    "low24h": float(row["lowPrice"]) if row.get("lowPrice") else None,
                }
        return out
    return _cached("tickers", 60, _fetch) or {}


def fetch_closes(symbol, interval="1h", limit=100, fetch=None):
    def _fetch():
        rows = (fetch or _get_json)(
            f"{BINANCE}/klines?symbol={symbol}USDT&interval={interval}"
            f"&limit={limit}")
        return [float(r[4]) for r in rows or []]
    return _cached(f"klines:{symbol}:{interval}", 300, _fetch) or []


def rsi(closes, period=14):
    if len(closes) <= period:
        return None
    gains, losses = [], []
    for i in range(1, len(closes)):
        d = closes[i] - closes[i - 1]
        gains.append(max(d, 0.0))
        losses.append(max(-d, 0.0))
    avg_g = sum(gains[-period:]) / period
    avg_l = sum(losses[-period:]) / period
    if avg_l == 0:
        return 100.0
    return 100.0 - 100.0 / (1.0 + avg_g / avg_l)


def sma(closes, n):
    return sum(closes[-n:]) / n if len(closes) >= n else None


def detect_signals(tickers, closes_by_symbol, cfg=None):
    """Pure: big 24h moves, RSI extremes, MA7/MA25 cross (1h)."""
    mcfg = (cfg or {}).get("majors") or {}
    move_pct = float(mcfg.get("big_move_pct", 5.0))
    rsi_hi = float(mcfg.get("rsi_overbought", 70))
    rsi_lo = float(mcfg.get("rsi_oversold", 30))
    events = []
    for sym in SYMBOLS:
        tick = (tickers or {}).get(sym)
        if not tick:
            continue
        base = {"symbol": sym, "name": NAMES[sym], "price": tick["price"],
                "change24h_pct": tick["change24h_pct"]}
        if abs(tick["change24h_pct"]) >= move_pct:
            events.append({**base, "kind": "big_move"})
        closes = (closes_by_symbol or {}).get(sym) or []
        r = rsi(closes)
        if r is not None:
            base = {**base, "rsi": round(r, 1)}
            if r >= rsi_hi:
                events.append({**base, "kind": "rsi_overbought"})
            elif r <= rsi_lo:
                events.append({**base, "kind": "rsi_oversold"})
        if len(closes) >= 26:
            fast_now, slow_now = sma(closes, 7), sma(closes, 25)
            fast_prev = sum(closes[-8:-1]) / 7
            slow_prev = sum(closes[-26:-1]) / 25
            if fast_prev <= slow_prev and fast_now > slow_now:
                events.append({**base, "kind": "ma_cross_up"})
            elif fast_prev >= slow_prev and fast_now < slow_now:
                events.append({**base, "kind": "ma_cross_down"})
    return events


def quote_for_symbol(symbol, tickers=None):
    sym = (symbol or "").strip().upper()
    if sym not in NAMES:
        return None, "کوین اصلی شناخته نشد (مثل BTC یا ETH بفرست)"
    tick = (tickers if tickers is not None else fetch_tickers()).get(sym)
    if not tick or tick["price"] <= 0:
        return None, "قیمت زنده‌ی این کوین گرفته نشد، کمی بعد دوباره امتحان کن"
    return ({"mint": mint_of(sym), "price_usd": tick["price"],
             "name": NAMES[sym], "symbol": sym, "chain": "majors",
             "url": f"https://www.binance.com/en/trade/{sym}_USDT",
             "liquidity_usd": None, "change24h_pct": tick["change24h_pct"]},
            None)


def prices_for_mints(mints, tickers=None):
    """{mint: price} for MAJOR: mints only."""
    wanted = {symbol_of_mint(m): m for m in mints or []
              if symbol_of_mint(m) in NAMES}
    if not wanted:
        return {}
    tickers = tickers if tickers is not None else fetch_tickers()
    return {mint: tickers[sym]["price"] for sym, mint in wanted.items()
            if sym in tickers}


def dedupe_signals(state, events, cooldown_hours=6, now=None):
    """Filter events already signalled recently; records the rest.
    State: state["majors_signals"] = {"BTC:big_move": epoch}."""
    now = now or time.time()
    seen = state.setdefault("majors_signals", {})
    fresh = []
    for ev in events:
        key = f"{ev['symbol']}:{ev['kind']}"
        if key in seen and now - float(seen[key]) < cooldown_hours * 3600:
            continue
        seen[key] = now
        fresh.append(ev)
    return fresh


# ------------------------------------------------------------------ text ----
TEXT = {
    "fa": {
        "title": "🏦 بازار کوین‌های اصلی (پول مجازی)",
        "start": "🏦 به Memeify Trade خوش اومدی!\nاینجا بازار کوین‌های اصلیه: BTC، ETH، SOL و بقیه‌ی تاپ ۲۰ — قیمت زنده، نمودار، هشدار قیمت و خرید/فروش تمرینی با پول مجازی. بدون پول واقعی.",
        "btn_market": "🏦 بازار کوین‌ها",
        "signal_big_move": "📈 حرکت بزرگ",
        "signal_rsi_overbought": "🔴 RSI اشباع خرید",
        "signal_rsi_oversold": "🟢 RSI اشباع فروش",
        "signal_ma_cross_up": "⬆️ کراس صعودی MA7/MA25",
        "signal_ma_cross_down": "⬇️ کراس نزولی MA7/MA25",
        "signal_line": "{kind}: {name} (${symbol}) — ${price:,.2f} | ۲۴ساعت: {change:+.2f}٪{rsi}",
        "rsi_part": " | RSI: {rsi}",
        "disclaimer": "⚠️ سیگنال آموزشی/تمرینی با پول مجازی است، توصیه‌ی مالی نیست.",
        "summary_title": "🏦 خلاصه‌ی بازار امروز (کوین‌های اصلی):",
        "buy_usage": "استفاده: /buy BTC 50 — نماد کوین اصلی و مبلغ مجازی",
        "manual_help": "💸 ترید دستی کوین‌های اصلی:\n/buy BTC 50 — خرید مجازی بیت‌کوین\n/sell BTC all — فروش\nحداکثر هر ترید ۱۰٬۰۰۰ دلار.\nنمادها: " + "، ".join(SYMBOLS),
    },
    "en": {
        "title": "🏦 Major coins market (virtual money)",
        "start": "🏦 Welcome to Memeify Trade!\nThis is the major-coins market: BTC, ETH, SOL and the rest of the top 20 — live prices, chart, price alerts and paper buy/sell with virtual money. No real money.",
        "btn_market": "🏦 Coins market",
        "signal_big_move": "📈 Big move",
        "signal_rsi_overbought": "🔴 RSI overbought",
        "signal_rsi_oversold": "🟢 RSI oversold",
        "signal_ma_cross_up": "⬆️ MA7/MA25 cross up",
        "signal_ma_cross_down": "⬇️ MA7/MA25 cross down",
        "signal_line": "{kind}: {name} (${symbol}) — ${price:,.2f} | 24h: {change:+.2f}%{rsi}",
        "rsi_part": " | RSI: {rsi}",
        "disclaimer": "⚠️ Educational/paper signal with virtual money, not financial advice.",
        "summary_title": "🏦 Today's market summary (major coins):",
        "buy_usage": "Usage: /buy BTC 50 — major coin symbol and virtual amount",
        "manual_help": "💸 Manual major-coin trading:\n/buy BTC 50 — paper-buy Bitcoin\n/sell BTC all — sell\nMax $10,000 per trade.\nSymbols: " + ", ".join(SYMBOLS),
    },
    "ru": {
        "title": "🏦 Рынок основных монет (виртуальные деньги)",
        "start": "🏦 Добро пожаловать в Memeify Trade!\nЗдесь рынок основных монет: BTC, ETH, SOL и остальные из топ-20 — живые цены, график, оповещения о цене и бумажная покупка/продажа на виртуальные деньги. Настоящих денег нет.",
        "btn_market": "🏦 Рынок монет",
        "signal_big_move": "📈 Крупное движение",
        "signal_rsi_overbought": "🔴 RSI перекуплен",
        "signal_rsi_oversold": "🟢 RSI перепродан",
        "signal_ma_cross_up": "⬆️ Кросс MA7/MA25 вверх",
        "signal_ma_cross_down": "⬇️ Кросс MA7/MA25 вниз",
        "signal_line": "{kind}: {name} (${symbol}) — ${price:,.2f} | 24ч: {change:+.2f}%{rsi}",
        "rsi_part": " | RSI: {rsi}",
        "disclaimer": "⚠️ Учебный/бумажный сигнал на виртуальные деньги, не финансовый совет.",
        "summary_title": "🏦 Сводка рынка за сегодня (основные монеты):",
        "buy_usage": "Использование: /buy BTC 50 — символ основной монеты и виртуальная сумма",
        "manual_help": "💸 Ручная торговля основными монетами:\n/buy BTC 50 — бумажная покупка Bitcoin\n/sell BTC all — продажа\nМаксимум $10,000 за сделку.\nСимволы: " + ", ".join(SYMBOLS),
    },
    "zh": {
        "title": "🏦 主流币市场（虚拟资金）",
        "start": "🏦 欢迎来到 Memeify Trade！\n这里是主流币市场：BTC、ETH、SOL 等前 20 名 — 实时价格、图表、价格提醒和虚拟资金模拟买卖。不涉及真钱。",
        "btn_market": "🏦 币种市场",
        "signal_big_move": "📈 大幅波动",
        "signal_rsi_overbought": "🔴 RSI 超买",
        "signal_rsi_oversold": "🟢 RSI 超卖",
        "signal_ma_cross_up": "⬆️ MA7/MA25 金叉",
        "signal_ma_cross_down": "⬇️ MA7/MA25 死叉",
        "signal_line": "{kind}：{name} (${symbol}) — ${price:,.2f} | 24小时：{change:+.2f}%{rsi}",
        "rsi_part": " | RSI：{rsi}",
        "disclaimer": "⚠️ 教育/模拟信号，使用虚拟资金，不是投资建议。",
        "summary_title": "🏦 今日市场摘要（主流币）：",
        "buy_usage": "用法：/buy BTC 50 — 主流币代码和虚拟金额",
        "manual_help": "💸 主流币手动交易：\n/buy BTC 50 — 模拟买入比特币\n/sell BTC all — 卖出\n每笔最高 10,000 美元。\n代码：" + "、".join(SYMBOLS),
    },
}


def mt(lang, key, **kw):
    text = TEXT.get(lang, TEXT["fa"]).get(key) or TEXT["fa"].get(key, key)
    return text.format(**kw) if kw else text


def signal_text(event, lang="fa"):
    rsi_part = (mt(lang, "rsi_part", rsi=event["rsi"])
                if event.get("rsi") is not None else "")
    return mt(lang, "signal_line",
              kind=mt(lang, "signal_" + event["kind"]),
              name=event["name"], symbol=event["symbol"],
              price=event["price"], change=event["change24h_pct"],
              rsi=rsi_part)


def market_text(tickers, lang="fa"):
    lines = [mt(lang, "title"), ""]
    for sym in SYMBOLS:
        tick = (tickers or {}).get(sym)
        if not tick:
            continue
        arrow = "🟢" if tick["change24h_pct"] >= 0 else "🔴"
        lines.append(f"{arrow} {NAMES[sym]} (${sym}) — "
                     f"${tick['price']:,.2f} | {tick['change24h_pct']:+.2f}%")
    lines += ["", mt(lang, "disclaimer")]
    return "\n".join(lines)


def summary_text(tickers, lang="fa"):
    rows = [(s, tickers[s]) for s in SYMBOLS if s in (tickers or {})]
    if not rows:
        return ""
    gainers = sorted(rows, key=lambda x: -x[1]["change24h_pct"])[:3]
    losers = sorted(rows, key=lambda x: x[1]["change24h_pct"])[:3]
    lines = [mt(lang, "summary_title")]
    for sym, tick in gainers + losers:
        lines.append(f"• ${sym} ${tick['price']:,.2f} "
                     f"({tick['change24h_pct']:+.2f}%)")
    return "\n".join(lines)


TF_INTERVALS = {"1m": "1m", "5m": "5m", "15m": "15m", "1h": "1h",
                "4h": "4h", "1d": "1d"}


def fetch_candles(symbol, tf="15m", limit=200, fetch=None):
    """Binance klines -> [{t,o,h,l,c,v}] oldest first (panel format)."""
    sym = (symbol or "").strip().upper()
    if sym not in NAMES or tf not in TF_INTERVALS:
        return None
    def _fetch():
        rows = (fetch or _get_json)(
            f"{BINANCE}/klines?symbol={sym}USDT"
            f"&interval={TF_INTERVALS[tf]}&limit={limit}")
        return [{"t": int(r[0]) // 1000, "o": float(r[1]),
                 "h": float(r[2]), "l": float(r[3]), "c": float(r[4]),
                 "v": float(r[5])} for r in rows or []]
    return _cached(f"candles:{sym}:{tf}", 30, _fetch)
