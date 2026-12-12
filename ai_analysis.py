"""AI analysis (Path B) — LLM reading of the indicator snapshot.

Virtual/paper only. The bot computes a deterministic indicator snapshot
(price, 24h change, RSI, MACD, EMA trend, Bollinger position,
support/resistance, volume, rug-radar score for memecoins) and asks an
LLM for a concise, plain-language reading of *that data only*.

Providers (config.json -> "ai", no secrets in config):
  provider "gemini" (default, free tier): Google AI Studio key,
      model default "gemini-3.5-flash-lite",
      base_url default "https://generativelanguage.googleapis.com/v1beta"
  provider "openai": any OpenAI-compatible endpoint
      (base_url + "/chat/completions", model, key file).
  Optional "fallback": {provider, base_url, model, key_file} tried when
      the primary has no key or its API call fails.

The API key lives ONLY in a server-side file (default "ai_key.txt" next
to bot.py, chmod 600) — never in code, config, git, chat or logs. When
no key file exists the feature replies "coming soon" and nothing breaks.

Guard rails: 5 requests/day/user (state["ai_usage"]), 15-minute cache
per coin+language (cache hits do not consume quota), ~30s timeout,
graceful localized error, paper disclaimer appended by the bot itself.
Stdlib only.
"""

import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DEFAULTS = {
    "enabled": True,
    "provider": "gemini",
    "model": "gemini-3.5-flash-lite",
    "base_url": "https://generativelanguage.googleapis.com/v1beta",
    "key_file": "ai_key.txt",
    "daily_limit": 5,
    "cache_minutes": 15,
    "timeout_seconds": 30,
    "max_output_tokens": 700,
}

LANG_NAMES = {"fa": "Persian (Farsi)", "en": "English",
              "ru": "Russian", "zh": "Chinese (Simplified)"}

TEXT = {
    "fa": {
        "btn_ai": "🤖 تحلیل هوش مصنوعی",
        "ai_title": "🤖 تحلیل هوش مصنوعی {symbol}",
        "ai_choose": "🤖 تحلیل هوش مصنوعی — کدوم کوین؟\n"
                     "(روزانه {limit} تحلیل برای هر کاربر؛ نتیجه‌ی هر "
                     "کوین ۱۵ دقیقه کش می‌شه)",
        "ai_coming_soon": "🤖 تحلیل هوش مصنوعی به‌زودی فعال می‌شه ✨\n"
                          "هنوز کلید API روی سرور گذاشته نشده؛ به‌محض "
                          "فعال‌شدن همین دکمه کار می‌کنه. فعلاً از "
                          "🔍 تحلیل (قانون‌محور) استفاده کن.",
        "ai_rate_limit": "🤖 سقف تحلیل هوش مصنوعی امروزت تموم شد "
                         "({limit} تا در روز). فردا دوباره بیا 🙏",
        "ai_error": "🤖 تحلیل هوش مصنوعی الان نشد (سرویس جواب نداد). "
                    "کمی بعد دوباره امتحان کن؛ سهمیه‌ات کم نشد.",
        "ai_cached": "(از کش ۱۵ دقیقه‌ای)",
        "ai_remaining": "تحلیل باقی‌مونده‌ی امروز: {n} از {limit}",
        "ai_usage_hint": "/aianalysis <mint>",
        "ai_disclaimer": "⚠️ این تحلیل هوش مصنوعی فقط تمرینی و با پول "
                         "مجازیه؛ پیش‌بینی یا توصیه‌ی مالی نیست و ممکنه "
                         "اشتباه کنه. خودت تصمیم بگیر.",
    },
    "en": {
        "btn_ai": "🤖 AI analysis",
        "ai_title": "🤖 AI analysis {symbol}",
        "ai_choose": "🤖 AI analysis — which coin?\n"
                     "({limit} analyses/day per user; each coin is "
                     "cached for 15 minutes)",
        "ai_coming_soon": "🤖 AI analysis is coming soon ✨\n"
                          "No API key is installed on the server yet; "
                          "this button will work as soon as it is. "
                          "Meanwhile try 🔍 Analysis (rule-based).",
        "ai_rate_limit": "🤖 You've used today's AI analyses "
                         "({limit}/day). Come back tomorrow 🙏",
        "ai_error": "🤖 AI analysis failed just now (the service did "
                    "not answer). Try again in a bit; your quota was "
                    "not charged.",
        "ai_cached": "(from 15-minute cache)",
        "ai_remaining": "AI analyses left today: {n} of {limit}",
        "ai_usage_hint": "/aianalysis <mint>",
        "ai_disclaimer": "⚠️ This AI analysis is practice only, with "
                         "virtual money; it is not a prediction or "
                         "financial advice and can be wrong. Decide "
                         "for yourself.",
    },
    "ru": {
        "btn_ai": "🤖 ИИ-анализ",
        "ai_title": "🤖 ИИ-анализ {symbol}",
        "ai_choose": "🤖 ИИ-анализ — какая монета?\n"
                     "({limit} анализов в день на пользователя; "
                     "результат кэшируется на 15 минут)",
        "ai_coming_soon": "🤖 ИИ-анализ скоро появится ✨\n"
                          "API-ключ ещё не установлен на сервере; "
                          "кнопка заработает, как только его добавят. "
                          "Пока попробуйте 🔍 Анализ (по правилам).",
        "ai_rate_limit": "🤖 Дневной лимит ИИ-анализов исчерпан "
                         "({limit} в день). Возвращайтесь завтра 🙏",
        "ai_error": "🤖 ИИ-анализ сейчас не удался (сервис не ответил). "
                    "Попробуйте чуть позже; квота не списана.",
        "ai_cached": "(из 15-минутного кэша)",
        "ai_remaining": "Осталось ИИ-анализов сегодня: {n} из {limit}",
        "ai_usage_hint": "/aianalysis <mint>",
        "ai_disclaimer": "⚠️ Этот ИИ-анализ — только практика на "
                         "виртуальные деньги; это не прогноз и не "
                         "финансовый совет, он может ошибаться. "
                         "Решение за вами.",
    },
    "zh": {
        "btn_ai": "🤖 AI 分析",
        "ai_title": "🤖 AI 分析 {symbol}",
        "ai_choose": "🤖 AI 分析 — 选择币种？\n"
                     "（每人每天 {limit} 次；每个币缓存 15 分钟）",
        "ai_coming_soon": "🤖 AI 分析即将上线 ✨\n"
                          "服务器上还没有安装 API 密钥；安装后此按钮即可"
                          "使用。先试试 🔍 分析（规则版）。",
        "ai_rate_limit": "🤖 你今天的 AI 分析次数已用完"
                         "（每天 {limit} 次）。明天再来 🙏",
        "ai_error": "🤖 AI 分析暂时失败（服务未响应）。"
                    "请稍后再试；本次不扣次数。",
        "ai_cached": "（来自 15 分钟缓存）",
        "ai_remaining": "今天剩余 AI 分析次数：{n}/{limit}",
        "ai_usage_hint": "/aianalysis <mint>",
        "ai_disclaimer": "⚠️ 此 AI 分析仅为虚拟资金练习；不是预测或"
                         "投资建议，也可能出错。请自行判断。",
    },
}


def at(lang, key, **kw):
    text = TEXT.get(lang, TEXT["fa"]).get(key) or TEXT["fa"].get(key, key)
    return text.format(**kw) if kw else text


class AiError(Exception):
    """kind: 'missing_key' | 'api' — message never contains the key."""

    def __init__(self, kind, detail=""):
        super().__init__(kind)
        self.kind = kind
        self.detail = detail


# ------------------------------------------------------------------ config --
def ai_config(cfg):
    out = dict(DEFAULTS)
    raw = (cfg or {}).get("ai") or {}
    if isinstance(raw, dict):
        out.update({k: v for k, v in raw.items() if v is not None})
    return out


def _provider_cfg(cfg, fallback=False):
    """Effective provider dict (primary or the configured fallback)."""
    base = ai_config(cfg)
    if not fallback:
        return base
    fb = base.get("fallback")
    if not isinstance(fb, dict) or not fb:
        return None
    out = dict(base)
    out.update({k: v for k, v in fb.items() if v is not None})
    out.pop("fallback", None)
    return out


def key_path(cfg, base_dir=None, fallback=False):
    pcfg = _provider_cfg(cfg, fallback)
    if pcfg is None:
        return None
    name = str(pcfg.get("key_file") or "ai_key.txt")
    if os.path.isabs(name):
        return name
    return os.path.join(base_dir or BASE_DIR, name)


def read_key(cfg, base_dir=None, fallback=False):
    """Key string or None. Never logged/returned anywhere else."""
    path = key_path(cfg, base_dir, fallback)
    if not path:
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            key = f.read().strip().splitlines()[0].strip() \
                if os.path.getsize(path) else ""
    except Exception:
        return None
    if not key or key.startswith(("PASTE", "YOUR_", "<")):
        return None
    return key


def has_key(cfg, base_dir=None):
    if not ai_config(cfg).get("enabled", True):
        return False
    return bool(read_key(cfg, base_dir) or
                read_key(cfg, base_dir, fallback=True))


# ---------------------------------------------------------------- snapshot --
def _round(v, digits=6):
    return round(float(v), digits) if isinstance(v, (int, float)) else None


def build_snapshot(symbol, mint, mode, analysis, candles=None,
                   change24h_pct=None, volume_usd=None,
                   radar_score=None, liquidity_usd=None):
    """Language-neutral indicator snapshot dict for the prompt.

    `analysis` is indicators.analyze() output. 24h change falls back to
    the candle window when the caller has no ticker/pair figure.
    """
    a = analysis or {}
    if change24h_pct is None and candles and len(candles) >= 2:
        # 15m candles: 96 bars ≈ 24h (use whatever window we have)
        ref = candles[-97] if len(candles) > 96 else candles[0]
        ref_c = float(ref.get("c") or 0)
        if ref_c > 0:
            change24h_pct = (float(candles[-1]["c"]) / ref_c - 1) * 100
    snap = {
        "symbol": symbol or "?",
        "coin_id": mint or symbol or "?",
        "market": "major coin" if mode == "majors" else "memecoin",
        "timeframe": "15m candles",
        "price_usd": _round(a.get("price"), 10),
        "change_24h_pct": _round(change24h_pct, 2),
        "volume_24h_usd": _round(volume_usd, 0),
        "volume_vs_average_x": _round(a.get("volume_ratio"), 2),
        "trend_ema": a.get("trend"),
        "ema9": _round(a.get("ema9"), 10),
        "ema21": _round(a.get("ema21"), 10),
        "rsi_14": _round(a.get("rsi"), 1),
        "rsi_state": a.get("rsi_state"),
        "macd_direction": a.get("macd_dir"),
        "macd_histogram": _round(a.get("macd_hist"), 10),
        "macd_cross": a.get("macd_cross"),
        "bollinger_position_0_lower_1_upper": _round(a.get("bb_pos"), 2),
        "bollinger_state": a.get("bb_state"),
        "bollinger_upper": _round(a.get("bb_upper"), 10),
        "bollinger_lower": _round(a.get("bb_lower"), 10),
        "stochastic_k": _round(a.get("stoch_k"), 0),
        "vwap": _round(a.get("vwap"), 10),
        "support_levels": [_round(p, 10) for p in a.get("support") or []],
        "resistance_levels": [_round(p, 10)
                              for p in a.get("resistance") or []],
        "recent_candlestick_patterns": a.get("patterns") or [],
        "rsi_divergence": a.get("divergence"),
        "rule_based_bias": a.get("bias"),
        "rule_based_confidence_pct": a.get("confidence"),
    }
    if a.get("limited"):
        snap["candle_history"] = "limited - snapshot only, say so"
        meta = a.get("meta") or {}
        for src, dst in (("change_m5", "change_5m_pct"),
                         ("change_h1", "change_1h_pct"),
                         ("market_cap_usd", "market_cap_usd"),
                         ("buys_h24", "buys_24h"),
                         ("sells_h24", "sells_24h"),
                         ("pair_age_hours", "pair_age_hours"),
                         ("boosted", "paid_boost"),
                         ("has_profile", "dex_profile")):
            if meta.get(src) is not None:
                snap[dst] = meta[src]
    if mode != "majors":
        snap["rug_radar_score_0_100"] = radar_score
        snap["liquidity_usd"] = _round(liquidity_usd, 0)
    return {k: v for k, v in snap.items() if v is not None}


def build_prompt(snapshot, lang="fa"):
    """(system, user) prompt pair; answer in the user's language."""
    language = LANG_NAMES.get(lang, LANG_NAMES["fa"])
    system = (
        "You are a careful technical-analysis tutor inside a paper-"
        "trading (virtual money) practice bot. You only interpret the "
        "indicator snapshot you are given. You never predict prices, "
        "never promise profit, and never give financial advice or a "
        "buy/sell instruction. If indicators disagree, say so plainly. "
        "Do not invent data that is not in the snapshot."
    )
    meme_note = ""
    if snapshot.get("market") == "memecoin":
        meme_note = (" This is a memecoin: explicitly mention rug/"
                     "liquidity risk (use the rug-radar score and "
                     "liquidity if present); most memecoins go to zero.")
    user = (
        f"Write a concise analysis in {language} (about 120-180 words, "
        "short paragraphs or bullet lines, no markdown table) of this "
        "indicator snapshot.\n"
        "Structure: 1) overall bias (bullish / bearish / neutral) and "
        "why, citing the actual indicator values; 2) key levels to "
        "watch (support/resistance from the snapshot); 3) risks and "
        "what would invalidate the bias. End with one cautious "
        "practice-only sentence (no buy/sell recommendation)."
        + meme_note + "\n\nSnapshot (JSON):\n"
        + json.dumps(snapshot, ensure_ascii=False)
    )
    return system, user


# -------------------------------------------------------------------- LLM --
def _http_post_json(url, headers, payload, timeout):
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"),
        headers={**headers, "Content-Type": "application/json"},
        method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as exc:
        # Status only — response bodies/headers are never surfaced.
        raise AiError("api", f"http {exc.code}")
    except Exception as exc:
        raise AiError("api", type(exc).__name__)


def _call_provider(pcfg, key, system, user, http_post=None):
    provider = str(pcfg.get("provider") or "gemini").lower()
    model = str(pcfg.get("model") or DEFAULTS["model"])
    base = str(pcfg.get("base_url") or DEFAULTS["base_url"]).rstrip("/")
    timeout = float(pcfg.get("timeout_seconds") or 30)
    post = http_post or _http_post_json
    if provider == "openai":
        url = base + "/chat/completions"
        payload = {"model": model, "temperature": 0.4,
                   "max_tokens": int(pcfg.get("max_output_tokens") or 700),
                   "messages": [{"role": "system", "content": system},
                                {"role": "user", "content": user}]}
        data = post(url, {"Authorization": f"Bearer {key}"},
                    payload, timeout)
        try:
            text = data["choices"][0]["message"]["content"]
        except Exception:
            raise AiError("api", "bad openai response")
    else:  # gemini (default)
        url = f"{base}/models/{model}:generateContent"
        payload = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {
                "temperature": 0.4,
                "maxOutputTokens": int(
                    pcfg.get("max_output_tokens") or 700)}}
        data = post(url, {"x-goog-api-key": key}, payload, timeout)
        try:
            parts = data["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text") or "" for p in parts)
        except Exception:
            raise AiError("api", "bad gemini response")
    text = (text or "").strip()
    if not text:
        raise AiError("api", "empty response")
    return text


def call_llm(cfg, system, user, base_dir=None, http_post=None):
    """LLM text, trying the configured fallback provider on failure.

    Raises AiError('missing_key') when no provider has a key, or
    AiError('api') when every configured provider failed.
    """
    if not ai_config(cfg).get("enabled", True):
        raise AiError("missing_key", "disabled")
    last_error = None
    tried = False
    for fallback in (False, True):
        pcfg = _provider_cfg(cfg, fallback)
        if pcfg is None:
            continue
        key = read_key(cfg, base_dir, fallback=fallback)
        if not key:
            continue
        tried = True
        try:
            return _call_provider(pcfg, key, system, user, http_post)
        except AiError as exc:
            last_error = exc
        except Exception as exc:  # mocked/transport surprises
            last_error = AiError("api", type(exc).__name__)
    if not tried:
        raise AiError("missing_key")
    raise last_error or AiError("api")


# ------------------------------------------------------- rate limit/cache --
def _today(now=None):
    return datetime.fromtimestamp(
        now if now is not None else time.time(),
        tz=timezone.utc).strftime("%Y-%m-%d")


def usage_count(state, uid, now=None):
    entry = ((state or {}).get("ai_usage") or {}).get(str(uid)) or {}
    return int(entry.get("count") or 0) \
        if entry.get("date") == _today(now) else 0


def _set_usage(state, uid, count, now=None):
    state.setdefault("ai_usage", {})[str(uid)] = {
        "date": _today(now), "count": int(count)}


_cache = {}


def clear_cache():
    _cache.clear()


def cache_get(coin_id, lang, ttl_seconds, now=None):
    hit = _cache.get((str(coin_id).upper(), lang))
    if hit and (now if now is not None else time.time()) - hit[0] \
            < ttl_seconds:
        return hit[1]
    return None


def cache_put(coin_id, lang, text, now=None):
    _cache[(str(coin_id).upper(), lang)] = (
        now if now is not None else time.time(), text)


# -------------------------------------------------------------- main entry --
def analyze_with_ai(cfg, state, uid, snapshot, lang="fa", base_dir=None,
                    http_post=None, now=None):
    """(status, text) — status ok|cached|missing_key|rate_limit|error.

    Text is fully localized and ready to send (title + body + paper
    disclaimer). Quota is charged only on a real API call and refunded
    if that call fails; cache hits are free.
    """
    acfg = ai_config(cfg)
    limit = int(acfg.get("daily_limit") or 5)
    ttl = float(acfg.get("cache_minutes") or 15) * 60
    symbol = snapshot.get("symbol") or "?"
    coin_id = snapshot.get("coin_id") or symbol
    title = at(lang, "ai_title", symbol=symbol)
    disclaimer = at(lang, "ai_disclaimer")

    if not has_key(cfg, base_dir):
        return "missing_key", at(lang, "ai_coming_soon")

    cached = cache_get(coin_id, lang, ttl, now)
    if cached:
        return "cached", "\n\n".join(
            [title + " " + at(lang, "ai_cached"), cached, disclaimer])

    used = usage_count(state, uid, now)
    if used >= limit:
        return "rate_limit", at(lang, "ai_rate_limit", limit=limit)
    _set_usage(state, uid, used + 1, now)

    system, user = build_prompt(snapshot, lang)
    try:
        body = call_llm(cfg, system, user, base_dir=base_dir,
                        http_post=http_post)
    except AiError as exc:
        _set_usage(state, uid, used, now)  # refund: no answer, no charge
        if exc.kind == "missing_key":
            return "missing_key", at(lang, "ai_coming_soon")
        return "error", at(lang, "ai_error")

    body = body.strip()[:3500]
    cache_put(coin_id, lang, body, now)
    remaining = max(0, limit - (used + 1))
    footer = at(lang, "ai_remaining", n=remaining, limit=limit)
    return "ok", "\n\n".join([title, body, footer, disclaimer])
