"""Memeify indicator pack + rule-based technical analysis (stdlib only).

Pure functions over OHLCV candles [{t,o,h,l,c,v}] oldest-first.
Everything here is educational/paper: the analysis is a deterministic
reading of computed indicators, never a prediction or financial advice.
The chart page mirrors these formulas client-side (panel/static/chart.js).
"""

import math

LANGS = ("fa", "en", "ru", "zh")


def _closes(candles):
    return [float(c["c"]) for c in candles or []]


def sma_series(values, period):
    out, total = [], 0.0
    for i, v in enumerate(values):
        total += v
        if i >= period:
            total -= values[i - period]
        out.append(total / period if i >= period - 1 else None)
    return out


def ema_series(values, period):
    if not values:
        return []
    k = 2.0 / (period + 1)
    out = [None] * len(values)
    seed = values[0]
    ema = seed
    for i, v in enumerate(values):
        ema = v if i == 0 else v * k + ema * (1 - k)
        if i >= period - 1:
            out[i] = ema
    return out


def rsi_series(candles, period=14):
    closes = _closes(candles)
    out = [None] * len(closes)
    if len(closes) <= period:
        return out
    gain = loss = 0.0
    for i in range(1, period + 1):
        d = closes[i] - closes[i - 1]
        gain += max(d, 0.0)
        loss += max(-d, 0.0)
    gain /= period
    loss /= period
    out[period] = 100.0 if loss == 0 else 100 - 100 / (1 + gain / loss)
    for i in range(period + 1, len(closes)):
        d = closes[i] - closes[i - 1]
        gain = (gain * (period - 1) + max(d, 0.0)) / period
        loss = (loss * (period - 1) + max(-d, 0.0)) / period
        out[i] = 100.0 if loss == 0 else 100 - 100 / (1 + gain / loss)
    return out


def macd_series(candles, fast=12, slow=26, signal=9):
    closes = _closes(candles)
    ef, es = ema_series(closes, fast), ema_series(closes, slow)
    macd = [(a - b) if (a is not None and b is not None) else None
            for a, b in zip(ef, es)]
    # signal = EMA of macd over its non-None tail
    sig = [None] * len(closes)
    hist = [None] * len(closes)
    vals = [v for v in macd if v is not None]
    if vals:
        svals = ema_series(vals, signal)
        j = 0
        for i, v in enumerate(macd):
            if v is None:
                continue
            sig[i] = svals[j]
            if sig[i] is not None:
                hist[i] = v - sig[i]
            j += 1
    return {"macd": macd, "signal": sig, "hist": hist}


def bollinger_series(candles, period=20, mult=2.0):
    closes = _closes(candles)
    mid = sma_series(closes, period)
    upper, lower = [None] * len(closes), [None] * len(closes)
    for i in range(period - 1, len(closes)):
        window = closes[i - period + 1:i + 1]
        mean = mid[i]
        var = sum((x - mean) ** 2 for x in window) / period
        sd = math.sqrt(var)
        upper[i] = mean + mult * sd
        lower[i] = mean - mult * sd
    return {"upper": upper, "mid": mid, "lower": lower}


def stochastic_series(candles, k_period=14, smooth=3, d_period=3):
    n = len(candles or [])
    raw = [None] * n
    for i in range(k_period - 1, n):
        window = candles[i - k_period + 1:i + 1]
        hi = max(float(c["h"]) for c in window)
        lo = min(float(c["l"]) for c in window)
        raw[i] = 50.0 if hi == lo else \
            100.0 * (float(candles[i]["c"]) - lo) / (hi - lo)
    def _smooth(series, p):
        out = [None] * n
        vals = [(i, v) for i, v in enumerate(series) if v is not None]
        for idx in range(len(vals)):
            if idx >= p - 1:
                out[vals[idx][0]] = sum(v for _, v in
                                         vals[idx - p + 1:idx + 1]) / p
        return out
    k = _smooth(raw, smooth)
    d = _smooth(k, d_period)
    return {"k": k, "d": d}


def vwap_series(candles):
    """Visible-range VWAP over the whole candle window."""
    out, pv, vol = [], 0.0, 0.0
    for c in candles or []:
        typical = (float(c["h"]) + float(c["l"]) + float(c["c"])) / 3.0
        v = float(c.get("v") or 0)
        pv += typical * v
        vol += v
        out.append(pv / vol if vol > 0 else None)
    return out


def swing_points(candles, left=3, right=3):
    """[(index, price, 'high'|'low')] local swing extremes."""
    pts = []
    n = len(candles or [])
    for i in range(left, n - right):
        h = float(candles[i]["h"])
        if all(h >= float(candles[j]["h"])
               for j in range(i - left, i + right + 1) if j != i):
            pts.append((i, h, "high"))
        lo = float(candles[i]["l"])
        if all(lo <= float(candles[j]["l"])
               for j in range(i - left, i + right + 1) if j != i):
            pts.append((i, lo, "low"))
    return pts


def support_resistance(candles, max_levels=3, tolerance_pct=0.6):
    """Cluster swing highs/lows into S/R levels nearest to last price.

    Returns {"support": [prices desc], "resistance": [prices asc]}.
    """
    if not candles:
        return {"support": [], "resistance": []}
    price = float(candles[-1]["c"])
    clusters = []  # [level_price, touches]
    for _i, p, _kind in swing_points(candles):
        placed = False
        for cl in clusters:
            if cl[0] and abs(p - cl[0]) / cl[0] * 100 <= tolerance_pct:
                cl[0] = (cl[0] * cl[1] + p) / (cl[1] + 1)
                cl[1] += 1
                placed = True
                break
        if not placed:
            clusters.append([p, 1])
    support = sorted([c[0] for c in clusters if c[0] < price],
                     reverse=True)[:max_levels]
    resistance = sorted([c[0] for c in clusters if c[0] > price]
                        )[:max_levels]
    return {"support": support, "resistance": resistance}


def detect_patterns(candles):
    """Candlestick patterns on the last ~60 candles.

    Returns [{index, kind, direction}] kind in hammer, shooting_star,
    bullish_engulfing, bearish_engulfing, doji.
    """
    out = []
    n = len(candles or [])
    for i in range(max(1, n - 60), n):
        c, prev = candles[i], candles[i - 1]
        o, h, lo, cl = (float(c["o"]), float(c["h"]),
                        float(c["l"]), float(c["c"]))
        rng = h - lo
        if rng <= 0:
            continue
        body = abs(cl - o)
        upper = h - max(o, cl)
        lower = min(o, cl) - lo
        if lower >= 2 * body and upper <= 0.5 * body and body > 0.02 * rng:
            out.append({"index": i, "kind": "hammer", "direction": 1})
        elif upper >= 2 * body and lower <= 0.5 * body:
            out.append({"index": i, "kind": "shooting_star",
                        "direction": -1})
        elif body <= 0.1 * rng:
            out.append({"index": i, "kind": "doji", "direction": 0})
        po, pc = float(prev["o"]), float(prev["c"])
        if pc < po and cl > o and cl >= po and o <= pc:
            out.append({"index": i, "kind": "bullish_engulfing",
                        "direction": 1})
        elif pc > po and cl < o and cl <= po and o >= pc:
            out.append({"index": i, "kind": "bearish_engulfing",
                        "direction": -1})
    return out


def rsi_divergence(candles):
    """Latest RSI divergence: 'bullish'|'bearish'|None.

    Bullish: price lower low while RSI higher low (last two swing lows).
    Bearish: price higher high while RSI lower high.
    """
    rsi = rsi_series(candles)
    lows = [(i, p) for i, p, k in swing_points(candles)
            if k == "low" and rsi[i] is not None]
    highs = [(i, p) for i, p, k in swing_points(candles)
             if k == "high" and rsi[i] is not None]
    if len(lows) >= 2:
        (i1, p1), (i2, p2) = lows[-2], lows[-1]
        if p2 < p1 and rsi[i2] > rsi[i1]:
            return "bullish"
    if len(highs) >= 2:
        (i1, p1), (i2, p2) = highs[-2], highs[-1]
        if p2 > p1 and rsi[i2] < rsi[i1]:
            return "bearish"
    return None


def _last(series):
    for v in reversed(series or []):
        if v is not None:
            return v
    return None


def combo_signal(candles):
    """Preset combo: direction + confidence from indicator agreement."""
    if not candles or len(candles) < 30:
        return {"direction": "neutral", "confidence": 0, "reasons": []}
    closes = _closes(candles)
    price = closes[-1]
    rsi = _last(rsi_series(candles))
    macd = macd_series(candles)
    hist = _last(macd["hist"])
    ema21 = _last(ema_series(closes, 21))
    bb = bollinger_series(candles)
    patterns = detect_patterns(candles)
    recent = [p for p in patterns if p["index"] >= len(candles) - 3]
    score, reasons = 0, []
    if rsi is not None:
        if rsi < 30:
            score += 2; reasons.append("rsi_oversold")
        elif rsi > 70:
            score -= 2; reasons.append("rsi_overbought")
        elif rsi > 55:
            score += 1; reasons.append("rsi_bullish")
        elif rsi < 45:
            score -= 1; reasons.append("rsi_bearish")
    if hist is not None:
        if hist > 0:
            score += 1; reasons.append("macd_bullish")
        elif hist < 0:
            score -= 1; reasons.append("macd_bearish")
    if ema21 is not None:
        if price > ema21:
            score += 1; reasons.append("above_ema21")
        else:
            score -= 1; reasons.append("below_ema21")
    lower, upper = _last(bb["lower"]), _last(bb["upper"])
    if lower and price <= lower * 1.01:
        score += 1; reasons.append("bb_lower")
    if upper and price >= upper * 0.99:
        score -= 1; reasons.append("bb_upper")
    for p in recent:
        if p["direction"]:
            score += p["direction"]
            reasons.append("pattern_" + p["kind"])
    direction = ("bullish" if score >= 2 else
                 "bearish" if score <= -2 else "neutral")
    confidence = min(95, 35 + abs(score) * 12) if direction != "neutral" \
        else max(20, 55 - abs(score) * 10)
    return {"direction": direction, "confidence": int(confidence),
            "score": score, "reasons": reasons}


def analyze(candles, symbol="?"):
    """Full rule-based TA summary dict (language-neutral codes)."""
    candles = candles or []
    if len(candles) < 30:
        return {"ok": False, "error": "not_enough_data",
                "candles": len(candles)}
    closes = _closes(candles)
    price = closes[-1]
    ema9 = _last(ema_series(closes, 9))
    ema21 = _last(ema_series(closes, 21))
    ma7 = _last(sma_series(closes, 7))
    ma25 = _last(sma_series(closes, 25))
    if ema9 and ema21 and price > ema9 > ema21:
        trend = "up_strong"
    elif ema21 and price > ema21:
        trend = "up"
    elif ema9 and ema21 and price < ema9 < ema21:
        trend = "down_strong"
    elif ema21 and price < ema21:
        trend = "down"
    else:
        trend = "sideways"
    rsi = _last(rsi_series(candles))
    rsi_state = ("oversold" if rsi is not None and rsi < 30 else
                 "overbought" if rsi is not None and rsi > 70 else
                 "bullish" if rsi is not None and rsi >= 55 else
                 "bearish" if rsi is not None and rsi <= 45 else
                 "neutral")
    macd = macd_series(candles)
    hist, hist_prev = _last(macd["hist"]), None
    hist_vals = [v for v in macd["hist"] if v is not None]
    if len(hist_vals) >= 2:
        hist_prev = hist_vals[-2]
    macd_dir = ("bullish" if hist is not None and hist > 0 else
                "bearish" if hist is not None and hist < 0 else "neutral")
    macd_cross = None
    if hist is not None and hist_prev is not None:
        if hist_prev <= 0 < hist:
            macd_cross = "up"
        elif hist_prev >= 0 > hist:
            macd_cross = "down"
    bb = bollinger_series(candles)
    upper, mid, lower = _last(bb["upper"]), _last(bb["mid"]), _last(bb["lower"])
    bb_pos = None
    if upper and lower and upper > lower:
        bb_pos = (price - lower) / (upper - lower)  # 0=lower band 1=upper
    bb_state = ("near_lower" if bb_pos is not None and bb_pos <= 0.1 else
                "near_upper" if bb_pos is not None and bb_pos >= 0.9 else
                "upper_half" if bb_pos is not None and bb_pos > 0.5 else
                "lower_half" if bb_pos is not None else "unknown")
    stoch = stochastic_series(candles)
    sr = support_resistance(candles)
    patterns = detect_patterns(candles)
    recent_patterns = [p for p in patterns
                       if p["index"] >= len(candles) - 3]
    vols = [float(c.get("v") or 0) for c in candles]
    vol_avg = sum(vols[-20:]) / max(1, len(vols[-20:]))
    vol_ratio = (vols[-1] / vol_avg) if vol_avg > 0 else None
    combo = combo_signal(candles)
    return {
        "ok": True, "symbol": symbol, "price": price,
        "candles": len(candles),
        "trend": trend, "ema9": ema9, "ema21": ema21,
        "ma7": ma7, "ma25": ma25,
        "rsi": rsi, "rsi_state": rsi_state,
        "macd_hist": hist, "macd_dir": macd_dir, "macd_cross": macd_cross,
        "bb_upper": upper, "bb_mid": mid, "bb_lower": lower,
        "bb_pos": bb_pos, "bb_state": bb_state,
        "stoch_k": _last(stoch["k"]), "stoch_d": _last(stoch["d"]),
        "vwap": _last(vwap_series(candles)),
        "support": sr["support"], "resistance": sr["resistance"],
        "patterns": [p["kind"] for p in recent_patterns],
        "divergence": rsi_divergence(candles),
        "volume_ratio": vol_ratio,
        "bias": combo["direction"], "confidence": combo["confidence"],
        "score": combo["score"], "reasons": combo["reasons"],
    }


# ------------------------------------------------------------ conditions --
CONDITION_TYPES = (
    "rsi_below", "rsi_above", "price_above_ema", "price_below_ema",
    "ema_cross_up", "ema_cross_down", "macd_cross_up", "macd_cross_down",
    "bb_lower_touch", "bb_upper_touch", "bb_break_up", "bb_break_down",
    "price_move_pct", "volume_spike",
)


def _crossed_up(a, b, i):
    return (i > 0 and a[i] is not None and b[i] is not None
            and a[i - 1] is not None and b[i - 1] is not None
            and a[i - 1] <= b[i - 1] and a[i] > b[i])


def _crossed_down(a, b, i):
    return (i > 0 and a[i] is not None and b[i] is not None
            and a[i - 1] is not None and b[i - 1] is not None
            and a[i - 1] >= b[i - 1] and a[i] < b[i])


def condition_at(candles, cond, i=None):
    """True/False/None(unknown) for one condition at candle index i."""
    if not candles:
        return None
    i = len(candles) - 1 if i is None else i
    if i < 0 or i >= len(candles):
        return None
    kind = (cond or {}).get("type")
    value = (cond or {}).get("value")
    closes = _closes(candles)
    price = closes[i]
    if kind in ("rsi_below", "rsi_above"):
        r = rsi_series(candles)[i]
        if r is None or value is None:
            return None
        return r < float(value) if kind == "rsi_below" else r > float(value)
    if kind in ("price_above_ema", "price_below_ema"):
        period = int(value or 21)
        e = ema_series(closes, period)[i]
        if e is None:
            return None
        return price > e if kind == "price_above_ema" else price < e
    if kind in ("ema_cross_up", "ema_cross_down"):
        fast = ema_series(closes, 9)
        slow = ema_series(closes, 21)
        return (_crossed_up(fast, slow, i) if kind == "ema_cross_up"
                else _crossed_down(fast, slow, i))
    if kind in ("macd_cross_up", "macd_cross_down"):
        m = macd_series(candles)
        return (_crossed_up(m["macd"], m["signal"], i)
                if kind == "macd_cross_up"
                else _crossed_down(m["macd"], m["signal"], i))
    if kind in ("bb_lower_touch", "bb_upper_touch",
                "bb_break_up", "bb_break_down"):
        bb = bollinger_series(candles)
        upper, lower = bb["upper"][i], bb["lower"][i]
        if upper is None or lower is None:
            return None
        if kind == "bb_lower_touch":
            return price <= lower * 1.01
        if kind == "bb_upper_touch":
            return price >= upper * 0.99
        if kind == "bb_break_up":
            return price > upper
        return price < lower
    if kind == "price_move_pct":
        bars = int((cond or {}).get("bars") or 4)
        if value is None or i - bars < 0 or closes[i - bars] <= 0:
            return None
        move = (price / closes[i - bars] - 1) * 100
        return move >= float(value) if float(value) >= 0 \
            else move <= float(value)
    if kind == "volume_spike":
        vols = [float(c.get("v") or 0) for c in candles]
        window = vols[max(0, i - 20):i]
        if not window:
            return None
        avg = sum(window) / len(window)
        if avg <= 0:
            return None
        return vols[i] >= avg * float(value or 2.0)
    return None


def evaluate_conditions(candles, conditions, logic="and", i=None):
    results = [condition_at(candles, c, i) for c in conditions or []]
    if not results or any(r is None for r in results):
        return None
    return all(results) if logic != "or" else any(results)


# -------------------------------------------------------------- backtest --
def backtest(candles, conditions, logic="and", sl_pct=-8.0, tp_pct=50.0,
             max_hold_bars=60, fee_pct=0.0):
    """Long-only paper backtest of a condition set over candles.

    Enter at close when conditions become true (edge), exit on TP/SL/
    max-hold at candle close. Returns stats + equity curve (start 100).
    """
    candles = candles or []
    trades, equity = [], [100.0]
    bal, pos, prev = 100.0, None, False
    peak, max_dd = 100.0, 0.0
    for i, c in enumerate(candles):
        price = float(c["c"])
        if pos is not None:
            pnl_pct = (price / pos["entry"] - 1) * 100
            reason = None
            if tp_pct and pnl_pct >= tp_pct:
                reason = "tp"
            elif sl_pct and pnl_pct <= sl_pct:
                reason = "sl"
            elif i - pos["i"] >= max_hold_bars:
                reason = "max_hold"
            if reason:
                net = pnl_pct - fee_pct
                bal *= (1 + net / 100)
                trades.append({"entry_i": pos["i"], "exit_i": i,
                               "entry": pos["entry"], "exit": price,
                               "pnl_pct": net, "reason": reason})
                pos = None
                equity.append(bal)
                peak = max(peak, bal)
                max_dd = max(max_dd, (peak - bal) / peak * 100 if peak else 0)
        now = evaluate_conditions(candles, conditions, logic, i)
        if pos is None and now and not prev and i >= 30:
            pos = {"i": i, "entry": price}
        if now is not None:
            prev = bool(now)
    if pos is not None and candles:
        price = float(candles[-1]["c"])
        net = (price / pos["entry"] - 1) * 100 - fee_pct
        bal *= (1 + net / 100)
        trades.append({"entry_i": pos["i"], "exit_i": len(candles) - 1,
                       "entry": pos["entry"], "exit": price,
                       "pnl_pct": net, "reason": "end"})
        equity.append(bal)
        peak = max(peak, bal)
        max_dd = max(max_dd, (peak - bal) / peak * 100 if peak else 0)
    wins = sum(1 for t in trades if t["pnl_pct"] > 0)
    return {
        "trades": len(trades), "wins": wins,
        "win_rate_pct": (wins / len(trades) * 100) if trades else None,
        "pnl_pct": bal - 100.0, "max_drawdown_pct": max_dd,
        "equity": equity, "trade_list": trades[-50:],
        "candles": len(candles),
    }


PRESETS = {
    "rsi_oversold_buy": {
        "conditions": [{"type": "rsi_below", "value": 30}],
        "logic": "and", "action": "buy"},
    "rsi_overbought_sell": {
        "conditions": [{"type": "rsi_above", "value": 70}],
        "logic": "and", "action": "sell"},
    "macd_cross_up": {
        "conditions": [{"type": "macd_cross_up"}],
        "logic": "and", "action": "buy"},
    "ema_cross_up": {
        "conditions": [{"type": "ema_cross_up"}],
        "logic": "and", "action": "buy"},
    "bb_lower_bounce": {
        "conditions": [{"type": "bb_lower_touch"},
                       {"type": "rsi_below", "value": 40}],
        "logic": "and", "action": "buy"},
    "combo_bullish": {
        "conditions": [{"type": "rsi_below", "value": 35},
                       {"type": "price_above_ema", "value": 21}],
        "logic": "and", "action": "buy"},
    "volume_spike": {
        "conditions": [{"type": "volume_spike", "value": 2.0}],
        "logic": "and", "action": "alert"},
}


# ------------------------------------------------------------------ text --
TEXT = {
 "fa": {
  "btn_analysis": "🔍 تحلیل", "btn_signals": "🧠 سیگنال‌ساز",
  "analysis_title": "🔍 تحلیل تکنیکال {symbol} ({tf})",
  "price": "قیمت: ${price}", "trend": "روند: {v}",
  "trend_up_strong": "صعودی قوی (قیمت بالای EMA9 و EMA21)",
  "trend_up": "صعودی (قیمت بالای EMA21)",
  "trend_down_strong": "نزولی قوی (قیمت زیر EMA9 و EMA21)",
  "trend_down": "نزولی (قیمت زیر EMA21)",
  "trend_sideways": "خنثی/رنج",
  "rsi": "RSI: {v} — {state}",
  "rsi_oversold": "اشباع فروش", "rsi_overbought": "اشباع خرید",
  "rsi_bullish": "متمایل به صعود", "rsi_bearish": "متمایل به نزول",
  "rsi_neutral": "خنثی",
  "macd": "MACD: {dir}", "macd_bullish": "صعودی (هیستوگرام مثبت)",
  "macd_bearish": "نزولی (هیستوگرام منفی)", "macd_neutral": "خنثی",
  "macd_cross_up": "کراس صعودی تازه", "macd_cross_down": "کراس نزولی تازه",
  "bb": "بولینگر: {state}",
  "bb_near_lower": "نزدیک باند پایین (احتمال برگشت)",
  "bb_near_upper": "نزدیک باند بالا (احتمال اصلاح)",
  "bb_upper_half": "نیمه‌ی بالای باند", "bb_lower_half": "نیمه‌ی پایین باند",
  "bb_unknown": "نامشخص",
  "stoch": "استوکاستیک: K={k} D={d}",
  "volume": "حجم نسبت به میانگین: {v} برابر",
  "support": "حمایت نزدیک: {v}", "resistance": "مقاومت نزدیک: {v}",
  "none_level": "—",
  "pattern": "الگوی کندلی: {v}",
  "pattern_hammer": "چکش", "pattern_shooting_star": "ستاره‌ی دنباله‌دار",
  "pattern_bullish_engulfing": "پوشای صعودی",
  "pattern_bearish_engulfing": "پوشای نزولی", "pattern_doji": "دوجی",
  "divergence_bullish": "واگرایی مثبت RSI (نشانه‌ی برگشت صعودی)",
  "divergence_bearish": "واگرایی منفی RSI (نشانه‌ی برگشت نزولی)",
  "bias": "جمع‌بندی: {bias} با اطمینان {conf}٪",
  "bias_bullish": "🟢 صعودی", "bias_bearish": "🔴 نزولی",
  "bias_neutral": "🟡 خنثی",
  "watch_levels": "سطح‌های مهم: حمایت {sup} | مقاومت {res}",
  "disclaimer": "⚠️ تحلیل تکنیکال تمرینی با پول مجازی است؛ پیش‌بینی یا توصیه‌ی مالی نیست.",
  "not_enough": "داده‌ی کندلی کافی برای تحلیل نیست، کمی بعد دوباره امتحان کن.",
  "limited_note": "داده‌ی کندلی محدود است؛ این تحلیل بر اساس اسنپ‌شات بازار است، نه اندیکاتور کامل.",
  "snap_change": "تغییر ۵د/۱س/۲۴س: {v}", "snap_liq": "نقدینگی: ${v}",
  "snap_mcap": "مارکت‌کپ: ${v}", "snap_vol": "حجم ۲۴س: ${v}",
  "snap_txns": "خرید/فروش ۲۴س: {v}", "snap_radar": "امتیاز رادار: {v}/۱۰۰",
  "signals_title": "🧠 سیگنال‌ساز — قانون‌های تو ({count}/{max})",
  "signals_empty": "هنوز قانونی نداری. از قالب‌های آماده شروع کن یا توی پنل قانون دلخواه بساز (تا ۳ شرط).",
  "signals_how": "قانون وقتی شرط‌ها برقرار بشن هشدار می‌ده یا خرید/فروش مجازی می‌زنه. برای ساخت کامل: پنل ← نمودار ← بخش سیگنال‌ساز.",
  "btn_new_rule": "➕ قانون تازه (قالب آماده)",
  "btn_backtest": "🧪 بک‌تست",
  "rule_created": "✅ قانون ساخته شد: {desc}",
  "rule_deleted": "🗑 قانون حذف شد.",
  "rule_toggled": "قانون {state} شد.",
  "on": "روشن", "off": "خاموش",
  "choose_coin": "کدوم کوین؟",
  "choose_template": "کدوم قالب؟",
  "choose_action": "وقتی شرط برقرار شد چی کار کنه؟",
  "action_alert": "🔔 فقط هشدار", "action_buy": "🟢 خرید مجازی",
  "action_sell": "🔴 فروش مجازی",
  "choose_amount": "مبلغ خرید مجازی؟",
  "fired": "🧠 سیگنال قانون تو فعال شد: {desc}\nقیمت: ${price}",
  "fired_buy": "✅ خرید مجازی انجام شد: ${usd} از {symbol}",
  "fired_sell": "✅ فروش مجازی انجام شد: {symbol}",
  "fired_fail": "⚠️ اجرای قانون نشد: {err}",
  "backtest_title": "🧪 بک‌تست {symbol} ({tf}) — {preset}",
  "backtest_line": "تریدها: {trades} | برد: {win}٪ | سود/ضرر: {pnl:+.1f}٪ | بیشترین افت: {dd:.1f}٪",
  "backtest_note": "⚠️ نتیجه‌ی گذشته آینده رو تضمین نمی‌کنه؛ فقط تمرینه.",
  "preset_rsi_oversold_buy": "RSI زیر ۳۰ ← خرید",
  "preset_rsi_overbought_sell": "RSI بالای ۷۰ ← فروش",
  "preset_macd_cross_up": "کراس صعودی MACD ← خرید",
  "preset_ema_cross_up": "کراس EMA9/21 ← خرید",
  "preset_bb_lower_bounce": "لمس باند پایین بولینگر + RSI زیر ۴۰ ← خرید",
  "preset_combo_bullish": "RSI زیر ۳۵ + بالای EMA21 ← خرید",
  "preset_volume_spike": "جهش حجم ۲ برابری ← هشدار",
  "analysis_usage": "استفاده: /analysis BTC یا روی دکمه‌ی 🔍 تحلیل بزن.",
  "max_rules": "به سقف قانون‌ها رسیدی ({max}). اول یکی رو حذف کن.",
 },
 "en": {
  "btn_analysis": "🔍 Analysis", "btn_signals": "🧠 Signal builder",
  "analysis_title": "🔍 Technical analysis {symbol} ({tf})",
  "price": "Price: ${price}", "trend": "Trend: {v}",
  "trend_up_strong": "strong up (price above EMA9 & EMA21)",
  "trend_up": "up (price above EMA21)",
  "trend_down_strong": "strong down (price below EMA9 & EMA21)",
  "trend_down": "down (price below EMA21)",
  "trend_sideways": "sideways/range",
  "rsi": "RSI: {v} — {state}",
  "rsi_oversold": "oversold", "rsi_overbought": "overbought",
  "rsi_bullish": "bullish-leaning", "rsi_bearish": "bearish-leaning",
  "rsi_neutral": "neutral",
  "macd": "MACD: {dir}", "macd_bullish": "bullish (histogram +)",
  "macd_bearish": "bearish (histogram −)", "macd_neutral": "neutral",
  "macd_cross_up": "fresh bullish cross",
  "macd_cross_down": "fresh bearish cross",
  "bb": "Bollinger: {state}",
  "bb_near_lower": "near lower band (bounce possible)",
  "bb_near_upper": "near upper band (pullback possible)",
  "bb_upper_half": "upper half of band",
  "bb_lower_half": "lower half of band", "bb_unknown": "unknown",
  "stoch": "Stochastic: K={k} D={d}",
  "volume": "Volume vs average: {v}x",
  "support": "Nearest support: {v}",
  "resistance": "Nearest resistance: {v}", "none_level": "—",
  "pattern": "Candlestick pattern: {v}",
  "pattern_hammer": "hammer", "pattern_shooting_star": "shooting star",
  "pattern_bullish_engulfing": "bullish engulfing",
  "pattern_bearish_engulfing": "bearish engulfing",
  "pattern_doji": "doji",
  "divergence_bullish": "bullish RSI divergence",
  "divergence_bearish": "bearish RSI divergence",
  "bias": "Bias: {bias} with {conf}% confidence",
  "bias_bullish": "🟢 bullish", "bias_bearish": "🔴 bearish",
  "bias_neutral": "🟡 neutral",
  "watch_levels": "Key levels: support {sup} | resistance {res}",
  "disclaimer": "⚠️ Practice technical analysis with virtual money; not a prediction or financial advice.",
  "not_enough": "Not enough candle data for analysis yet, try again later.",
  "limited_note": "Candle history is limited; this analysis uses a market snapshot, not full indicators.",
  "snap_change": "Change 5m/1h/24h: {v}", "snap_liq": "Liquidity: ${v}",
  "snap_mcap": "Market cap: ${v}", "snap_vol": "24h volume: ${v}",
  "snap_txns": "Buys/sells 24h: {v}", "snap_radar": "Radar score: {v}/100",
  "signals_title": "🧠 Signal builder — your rules ({count}/{max})",
  "signals_empty": "No rules yet. Start from a preset or build a custom rule in the panel (up to 3 conditions).",
  "signals_how": "A rule alerts or paper-buys/sells when its conditions hit. Full builder: panel → chart → signal builder section.",
  "btn_new_rule": "➕ New rule (preset)",
  "btn_backtest": "🧪 Backtest",
  "rule_created": "✅ Rule created: {desc}",
  "rule_deleted": "🗑 Rule deleted.",
  "rule_toggled": "Rule turned {state}.",
  "on": "on", "off": "off",
  "choose_coin": "Which coin?", "choose_template": "Which template?",
  "choose_action": "When conditions hit, do what?",
  "action_alert": "🔔 Alert only", "action_buy": "🟢 Paper buy",
  "action_sell": "🔴 Paper sell",
  "choose_amount": "Paper buy amount?",
  "fired": "🧠 Your signal rule fired: {desc}\nPrice: ${price}",
  "fired_buy": "✅ Paper buy done: ${usd} of {symbol}",
  "fired_sell": "✅ Paper sell done: {symbol}",
  "fired_fail": "⚠️ Rule execution failed: {err}",
  "backtest_title": "🧪 Backtest {symbol} ({tf}) — {preset}",
  "backtest_line": "Trades: {trades} | win rate: {win}% | PnL: {pnl:+.1f}% | max drawdown: {dd:.1f}%",
  "backtest_note": "⚠️ Past results do not guarantee the future; practice only.",
  "preset_rsi_oversold_buy": "RSI < 30 → buy",
  "preset_rsi_overbought_sell": "RSI > 70 → sell",
  "preset_macd_cross_up": "MACD cross up → buy",
  "preset_ema_cross_up": "EMA9/21 cross up → buy",
  "preset_bb_lower_bounce": "BB lower touch + RSI < 40 → buy",
  "preset_combo_bullish": "RSI < 35 + above EMA21 → buy",
  "preset_volume_spike": "Volume spike 2x → alert",
  "analysis_usage": "Usage: /analysis BTC or tap 🔍 Analysis.",
  "max_rules": "Rule limit reached ({max}). Delete one first.",
 },
 "ru": {
  "btn_analysis": "🔍 Анализ", "btn_signals": "🧠 Конструктор сигналов",
  "analysis_title": "🔍 Тех. анализ {symbol} ({tf})",
  "price": "Цена: ${price}", "trend": "Тренд: {v}",
  "trend_up_strong": "сильный рост (цена выше EMA9 и EMA21)",
  "trend_up": "рост (цена выше EMA21)",
  "trend_down_strong": "сильное падение (цена ниже EMA9 и EMA21)",
  "trend_down": "падение (цена ниже EMA21)",
  "trend_sideways": "боковик/диапазон",
  "rsi": "RSI: {v} — {state}",
  "rsi_oversold": "перепродан", "rsi_overbought": "перекуплен",
  "rsi_bullish": "склонность к росту",
  "rsi_bearish": "склонность к падению", "rsi_neutral": "нейтрально",
  "macd": "MACD: {dir}", "macd_bullish": "бычий (гистограмма +)",
  "macd_bearish": "медвежий (гистограмма −)",
  "macd_neutral": "нейтрально",
  "macd_cross_up": "свежий бычий кросс",
  "macd_cross_down": "свежий медвежий кросс",
  "bb": "Боллинджер: {state}",
  "bb_near_lower": "у нижней полосы (возможен отскок)",
  "bb_near_upper": "у верхней полосы (возможна коррекция)",
  "bb_upper_half": "верхняя половина полосы",
  "bb_lower_half": "нижняя половина полосы",
  "bb_unknown": "неизвестно",
  "stoch": "Стохастик: K={k} D={d}",
  "volume": "Объём к среднему: {v}x",
  "support": "Ближайшая поддержка: {v}",
  "resistance": "Ближайшее сопротивление: {v}", "none_level": "—",
  "pattern": "Свечной паттерн: {v}",
  "pattern_hammer": "молот", "pattern_shooting_star": "падающая звезда",
  "pattern_bullish_engulfing": "бычье поглощение",
  "pattern_bearish_engulfing": "медвежье поглощение",
  "pattern_doji": "доджи",
  "divergence_bullish": "бычья дивергенция RSI",
  "divergence_bearish": "медвежья дивергенция RSI",
  "bias": "Итог: {bias}, уверенность {conf}%",
  "bias_bullish": "🟢 бычий", "bias_bearish": "🔴 медвежий",
  "bias_neutral": "🟡 нейтральный",
  "watch_levels": "Ключевые уровни: поддержка {sup} | сопротивление {res}",
  "disclaimer": "⚠️ Учебный тех. анализ на виртуальные деньги; не прогноз и не финансовый совет.",
  "not_enough": "Пока недостаточно свечных данных, попробуйте позже.",
  "limited_note": "История свечей ограничена; анализ по снимку рынка, без полных индикаторов.",
  "snap_change": "Изм. 5м/1ч/24ч: {v}", "snap_liq": "Ликвидность: ${v}",
  "snap_mcap": "Капитализация: ${v}", "snap_vol": "Объём 24ч: ${v}",
  "snap_txns": "Покупки/продажи 24ч: {v}", "snap_radar": "Радар: {v}/100",
  "signals_title": "🧠 Конструктор сигналов — ваши правила ({count}/{max})",
  "signals_empty": "Правил пока нет. Начните с шаблона или соберите своё в панели (до 3 условий).",
  "signals_how": "Правило оповещает или делает бумажную покупку/продажу при срабатывании. Полный конструктор: панель → график → сигналы.",
  "btn_new_rule": "➕ Новое правило (шаблон)",
  "btn_backtest": "🧪 Бэктест",
  "rule_created": "✅ Правило создано: {desc}",
  "rule_deleted": "🗑 Правило удалено.",
  "rule_toggled": "Правило {state}.",
  "on": "включено", "off": "выключено",
  "choose_coin": "Какая монета?", "choose_template": "Какой шаблон?",
  "choose_action": "Что делать при срабатывании?",
  "action_alert": "🔔 Только оповещение",
  "action_buy": "🟢 Бумажная покупка",
  "action_sell": "🔴 Бумажная продажа",
  "choose_amount": "Сумма бумажной покупки?",
  "fired": "🧠 Ваше правило сработало: {desc}\nЦена: ${price}",
  "fired_buy": "✅ Бумажная покупка: ${usd} {symbol}",
  "fired_sell": "✅ Бумажная продажа: {symbol}",
  "fired_fail": "⚠️ Не удалось выполнить правило: {err}",
  "backtest_title": "🧪 Бэктест {symbol} ({tf}) — {preset}",
  "backtest_line": "Сделок: {trades} | винрейт: {win}% | PnL: {pnl:+.1f}% | макс. просадка: {dd:.1f}%",
  "backtest_note": "⚠️ Прошлое не гарантирует будущее; только практика.",
  "preset_rsi_oversold_buy": "RSI < 30 → покупка",
  "preset_rsi_overbought_sell": "RSI > 70 → продажа",
  "preset_macd_cross_up": "Кросс MACD вверх → покупка",
  "preset_ema_cross_up": "Кросс EMA9/21 вверх → покупка",
  "preset_bb_lower_bounce": "Нижняя полоса BB + RSI < 40 → покупка",
  "preset_combo_bullish": "RSI < 35 + выше EMA21 → покупка",
  "preset_volume_spike": "Всплеск объёма 2x → оповещение",
  "analysis_usage": "Использование: /analysis BTC или кнопка 🔍 Анализ.",
  "max_rules": "Лимит правил достигнут ({max}). Сначала удалите одно.",
 },
 "zh": {
  "btn_analysis": "🔍 分析", "btn_signals": "🧠 信号构建器",
  "analysis_title": "🔍 技术分析 {symbol} ({tf})",
  "price": "价格：${price}", "trend": "趋势：{v}",
  "trend_up_strong": "强势上涨（价格在 EMA9 和 EMA21 上方）",
  "trend_up": "上涨（价格在 EMA21 上方）",
  "trend_down_strong": "强势下跌（价格在 EMA9 和 EMA21 下方）",
  "trend_down": "下跌（价格在 EMA21 下方）",
  "trend_sideways": "横盘/区间",
  "rsi": "RSI：{v} — {state}",
  "rsi_oversold": "超卖", "rsi_overbought": "超买",
  "rsi_bullish": "偏多", "rsi_bearish": "偏空", "rsi_neutral": "中性",
  "macd": "MACD：{dir}", "macd_bullish": "多头（柱状图为正）",
  "macd_bearish": "空头（柱状图为负）", "macd_neutral": "中性",
  "macd_cross_up": "刚出现金叉", "macd_cross_down": "刚出现死叉",
  "bb": "布林带：{state}",
  "bb_near_lower": "接近下轨（可能反弹）",
  "bb_near_upper": "接近上轨（可能回调）",
  "bb_upper_half": "布林带上半部", "bb_lower_half": "布林带下半部",
  "bb_unknown": "未知",
  "stoch": "随机指标：K={k} D={d}",
  "volume": "成交量/均量：{v} 倍",
  "support": "最近支撑：{v}", "resistance": "最近阻力：{v}",
  "none_level": "—",
  "pattern": "K线形态：{v}",
  "pattern_hammer": "锤子线", "pattern_shooting_star": "射击之星",
  "pattern_bullish_engulfing": "看涨吞没",
  "pattern_bearish_engulfing": "看跌吞没", "pattern_doji": "十字星",
  "divergence_bullish": "RSI 底背离", "divergence_bearish": "RSI 顶背离",
  "bias": "综合判断：{bias}，置信度 {conf}%",
  "bias_bullish": "🟢 看涨", "bias_bearish": "🔴 看跌",
  "bias_neutral": "🟡 中性",
  "watch_levels": "关键价位：支撑 {sup} | 阻力 {res}",
  "disclaimer": "⚠️ 虚拟资金练习技术分析；不是预测或投资建议。",
  "not_enough": "K线数据不足，请稍后再试。",
  "limited_note": "K线历史有限；此分析基于市场快照，而非完整指标。",
  "snap_change": "5分/1时/24时变化: {v}", "snap_liq": "流动性: ${v}",
  "snap_mcap": "市值: ${v}", "snap_vol": "24时成交量: ${v}",
  "snap_txns": "24时买/卖: {v}", "snap_radar": "雷达评分: {v}/100",
  "signals_title": "🧠 信号构建器 — 你的规则 ({count}/{max})",
  "signals_empty": "还没有规则。从预设开始，或在面板中创建自定义规则（最多3个条件）。",
  "signals_how": "条件触发时规则会提醒或模拟买卖。完整构建器：面板 → 图表 → 信号构建器。",
  "btn_new_rule": "➕ 新规则（预设）",
  "btn_backtest": "🧪 回测",
  "rule_created": "✅ 规则已创建：{desc}",
  "rule_deleted": "🗑 规则已删除。",
  "rule_toggled": "规则已{state}。",
  "on": "开启", "off": "关闭",
  "choose_coin": "选择币种？", "choose_template": "选择模板？",
  "choose_action": "条件触发时做什么？",
  "action_alert": "🔔 仅提醒", "action_buy": "🟢 模拟买入",
  "action_sell": "🔴 模拟卖出",
  "choose_amount": "模拟买入金额？",
  "fired": "🧠 你的信号规则触发了：{desc}\n价格：${price}",
  "fired_buy": "✅ 模拟买入完成：${usd} {symbol}",
  "fired_sell": "✅ 模拟卖出完成：{symbol}",
  "fired_fail": "⚠️ 规则执行失败：{err}",
  "backtest_title": "🧪 回测 {symbol} ({tf}) — {preset}",
  "backtest_line": "交易：{trades} | 胜率：{win}% | 盈亏：{pnl:+.1f}% | 最大回撤：{dd:.1f}%",
  "backtest_note": "⚠️ 历史结果不保证未来；仅供练习。",
  "preset_rsi_oversold_buy": "RSI < 30 → 买入",
  "preset_rsi_overbought_sell": "RSI > 70 → 卖出",
  "preset_macd_cross_up": "MACD 金叉 → 买入",
  "preset_ema_cross_up": "EMA9/21 金叉 → 买入",
  "preset_bb_lower_bounce": "触及布林下轨 + RSI < 40 → 买入",
  "preset_combo_bullish": "RSI < 35 + 在 EMA21 上方 → 买入",
  "preset_volume_spike": "成交量放大2倍 → 提醒",
  "analysis_usage": "用法：/analysis BTC 或点 🔍 分析。",
  "max_rules": "已达规则上限 ({max})。请先删除一条。",
 },
}


def it(lang, key, **kw):
    text = TEXT.get(lang, TEXT["fa"]).get(key) or TEXT["fa"].get(key, key)
    return text.format(**kw) if kw else text


def _fmt_price(p):
    if p is None:
        return "—"
    p = float(p)
    if abs(p) >= 1:
        return f"{p:,.2f}"
    if abs(p) >= 0.01:
        return f"{p:.5f}".rstrip("0").rstrip(".")
    return f"{p:.8f}".rstrip("0").rstrip(".")


def analyze_snapshot(symbol, meta):
    """Snapshot-only analysis for fresh tokens with few/no candles.

    meta keys (any subset): price_usd, change_m5, change_h1,
    change_h24, liquidity_usd, market_cap_usd, volume_h24_usd,
    buys_h24, sells_h24, radar_score, pair_age_hours, boosted,
    has_profile. Always ok when a price exists; honest limited flag.
    """
    m = meta or {}
    price = m.get("price_usd")
    if not price:
        return {"ok": False, "error": "no_price"}
    score = 0
    for key, weight in (("change_m5", 1), ("change_h1", 2),
                        ("change_h24", 1)):
        v = m.get(key)
        if v is not None:
            score += weight if v > 2 else -weight if v < -2 else 0
    buys, sells = m.get("buys_h24"), m.get("sells_h24")
    if buys is not None and sells:
        ratio = buys / max(1, sells)
        score += 1 if ratio > 1.2 else -1 if ratio < 0.8 else 0
    radar = m.get("radar_score")
    if radar is not None:
        score += 1 if radar >= 80 else -2 if radar < 50 else 0
    liq = m.get("liquidity_usd") or 0
    if liq and liq < 5000:
        score -= 1
    bias = "bullish" if score >= 2 else "bearish" if score <= -2 \
        else "neutral"
    return {"ok": True, "limited": True, "symbol": symbol or "?",
            "price": float(price), "bias": bias,
            "confidence": min(60, 35 + abs(score) * 6),
            "trend": "sideways", "meta": m, "candles": m.get("candles", 0)}


def format_analysis(a, lang="fa", tf="15m"):
    if not a or not a.get("ok"):
        return it(lang, "not_enough")
    if a.get("limited"):
        m = a.get("meta") or {}
        lines = [it(lang, "analysis_title", symbol=a["symbol"], tf=tf),
                 "⚠️ " + it(lang, "limited_note"),
                 it(lang, "price", price=_fmt_price(a["price"]))]
        chg = [m.get(k) for k in ("change_m5", "change_h1", "change_h24")]
        if any(v is not None for v in chg):
            lines.append(it(lang, "snap_change", v=" / ".join(
                f"{v:+.1f}%" if v is not None else "—" for v in chg)))
        for key, label in (("liquidity_usd", "snap_liq"),
                           ("market_cap_usd", "snap_mcap"),
                           ("volume_h24_usd", "snap_vol")):
            if m.get(key):
                lines.append(it(lang, label,
                                v=f"{float(m[key]):,.0f}"))
        if m.get("buys_h24") is not None:
            lines.append(it(lang, "snap_txns",
                            v=f"{m['buys_h24']}/{m.get('sells_h24', '—')}"))
        if m.get("radar_score") is not None:
            lines.append(it(lang, "snap_radar", v=m["radar_score"]))
        lines.append(it(lang, "bias", bias=it(lang, "bias_" + a["bias"]),
                        conf=a["confidence"]))
        lines.append(it(lang, "disclaimer"))
        return "\n".join(lines)
    lines = [it(lang, "analysis_title", symbol=a["symbol"], tf=tf),
             it(lang, "price", price=_fmt_price(a["price"])),
             it(lang, "trend", v=it(lang, "trend_" + a["trend"]))]
    if a.get("rsi") is not None:
        lines.append(it(lang, "rsi", v=f"{a['rsi']:.1f}",
                        state=it(lang, "rsi_" + a["rsi_state"])))
    macd_line = it(lang, "macd", dir=it(lang, "macd_" + a["macd_dir"]))
    if a.get("macd_cross"):
        macd_line += " (" + it(lang, "macd_cross_" + a["macd_cross"]) + ")"
    lines.append(macd_line)
    lines.append(it(lang, "bb", state=it(lang, "bb_" + a["bb_state"])))
    if a.get("stoch_k") is not None:
        lines.append(it(lang, "stoch", k=f"{a['stoch_k']:.0f}",
                        d=f"{a['stoch_d']:.0f}" if a.get("stoch_d")
                        is not None else "—"))
    if a.get("volume_ratio") is not None:
        lines.append(it(lang, "volume", v=f"{a['volume_ratio']:.1f}"))
    for kind in a.get("patterns") or []:
        lines.append(it(lang, "pattern",
                        v=it(lang, "pattern_" + kind)))
    if a.get("divergence"):
        lines.append(it(lang, "divergence_" + a["divergence"]))
    sup = _fmt_price(a["support"][0]) if a.get("support") else "—"
    res = _fmt_price(a["resistance"][0]) if a.get("resistance") else "—"
    lines.append(it(lang, "watch_levels", sup="$" + sup, res="$" + res))
    lines.append(it(lang, "bias",
                    bias=it(lang, "bias_" + a["bias"]),
                    conf=a["confidence"]))
    lines.append(it(lang, "disclaimer"))
    return "\n".join(lines)


def format_backtest(result, symbol, preset, lang="fa", tf="1h"):
    win = result.get("win_rate_pct")
    return "\n".join([
        it(lang, "backtest_title", symbol=symbol, tf=tf,
           preset=it(lang, "preset_" + preset) if preset in PRESETS
           else preset),
        it(lang, "backtest_line", trades=result["trades"],
           win=f"{win:.0f}" if win is not None else "—",
           pnl=result["pnl_pct"], dd=result["max_drawdown_pct"]),
        it(lang, "backtest_note"),
    ])
