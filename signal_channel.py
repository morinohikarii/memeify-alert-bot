"""Memeify — auto signal channel: pure post / no-post logic (stdlib only).

Feature 5. This module NEVER talks to Telegram and never touches the
network, wallets or keys. It only answers one question for the caller
(bot.py, after integration): "given this alert/token candidate and its
radar score, should a post go to the public signal channel, and if so
what exactly should it say?"

Config (all optional; ships DISABLED)::

    "signal_channel": {
      "enabled": false,            # master switch, default False
      "channel_id": "",            # "@channelname" or numeric -100... id
      "min_score": 85,             # radar score threshold (0-100)
      "max_posts_per_hour": 4      # rolling-hour cap
    }

Decision rules, in order (first failure wins, see evaluate_signal):
  1. disabled, or no channel_id configured        -> no post
  2. candidate has no mint/address                -> no post
  3. score missing / not a number / < min_score   -> no post
  4. same (chain, mint) already posted < 24h ago  -> no post (dedupe)
  5. max_posts_per_hour posts in the last hour    -> no post (cap)

State lives in ``state["signal_channel"]`` (additive, JSON-safe)::

    {"posted": {"solana:<mint>": <epoch>, "bsc:0x...": <epoch>},
     "post_times": [<epoch>, ...]}

IMPORTANT transaction rule: decide_signal()/evaluate_signal() do NOT
mutate state. The caller sends the post through its own Telegram
helper first and only then calls mark_posted(state, candidate). That
way a failed Telegram send does not burn the 24h dedupe slot or the
hourly cap. See INTEGRATION_signal_bsc.md for the exact hook.

Virtual money only: every post carries a fa+en paper-trading
disclaimer. A high radar score means "nothing obviously wrong was
found", never "this coin will go up" — the text says so.
"""

import time

# --------------------------------------------------------------- config ----

DEFAULTS = {
    "enabled": False,
    "channel_id": "",
    "min_score": 85,
    "max_posts_per_hour": 4,
}

DEDUPE_WINDOW_SECONDS = 24 * 60 * 60
CAP_WINDOW_SECONDS = 60 * 60

# Chain display names for the post text. Unknown chains pass through
# as-is (title-cased) rather than being guessed at.
CHAIN_LABELS = {
    "solana": "Solana",
    "bsc": "BSC (BNB Chain)",
}


def signal_config(cfg):
    """Normalised signal_channel config from the full bot config.

    Accepts the whole config dict (reads cfg["signal_channel"]) or the
    signal_channel sub-dict itself. Missing/malformed values fall back
    to DEFAULTS — in particular a missing section means DISABLED.
    """
    raw = {}
    if isinstance(cfg, dict):
        if isinstance(cfg.get("signal_channel"), dict):
            raw = cfg["signal_channel"]
        elif any(key in cfg for key in DEFAULTS):
            raw = cfg
    out = dict(DEFAULTS)
    out["enabled"] = bool(raw.get("enabled", DEFAULTS["enabled"]))
    channel_id = raw.get("channel_id", DEFAULTS["channel_id"])
    # Telegram accepts "@name" (str) or a numeric -100... id (int).
    # Keep ints as ints; normalise everything else to a stripped str.
    if isinstance(channel_id, int) and not isinstance(channel_id, bool):
        out["channel_id"] = channel_id
    elif channel_id is None:
        out["channel_id"] = ""
    else:
        out["channel_id"] = str(channel_id).strip()
    out["min_score"] = _to_float(raw.get("min_score"), DEFAULTS["min_score"])
    cap = _to_float(raw.get("max_posts_per_hour"),
                    DEFAULTS["max_posts_per_hour"])
    out["max_posts_per_hour"] = max(0, int(cap))
    return out


def _to_float(value, fallback):
    try:
        if value is None or isinstance(value, bool):
            return float(fallback)
        return float(value)
    except (TypeError, ValueError):
        return float(fallback)


# ------------------------------------------------------------ candidate ----

def candidate_mint(candidate):
    """Token address from a scanner candidate (or alert) dict, or None.

    Scanner candidates carry "mint" (Solana base58 or, for BSC, the
    0x contract address). "address"/"tokenAddress" are accepted so
    panel/alert-shaped dicts work too.
    """
    if not isinstance(candidate, dict):
        return None
    for key in ("mint", "address", "tokenAddress"):
        value = candidate.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def candidate_chain(candidate):
    """Chain id of a candidate; existing Solana candidates have no
    "chain" field, so the default is "solana" (unchanged behaviour)."""
    chain = (candidate or {}).get("chain") if isinstance(candidate, dict) \
        else None
    if isinstance(chain, str) and chain.strip():
        return chain.strip().lower()
    return "solana"


def dedupe_key(candidate):
    """State key for the 24h dedupe: "<chain>:<mint>".

    BSC/EVM addresses are case-insensitive, so they are lowercased;
    Solana base58 mints are case-SENSITIVE and kept verbatim.
    """
    mint = candidate_mint(candidate)
    if mint is None:
        return None
    chain = candidate_chain(candidate)
    if chain == "bsc":
        mint = mint.lower()
    return f"{chain}:{mint}"


def candidate_score(candidate, score=None):
    """Radar score: explicit ``score`` wins, else the candidate's own
    radar_score/score field. None when unknown (fail closed)."""
    if score is not None:
        value = _to_float(score, None) if not isinstance(score, bool) else None
        return value
    if isinstance(candidate, dict):
        for key in ("radar_score", "score"):
            if candidate.get(key) is not None:
                return _to_float(candidate[key], None) \
                    if not isinstance(candidate[key], bool) else None
    return None


# ---------------------------------------------------------------- state ----

def _signal_state(state, create=False):
    """state["signal_channel"] dict, defensively normalised.

    With create=False (decision path) a missing/malformed section is
    read as empty WITHOUT mutating state. mark_posted uses create=True.
    """
    if not isinstance(state, dict):
        return {"posted": {}, "post_times": []}
    section = state.get("signal_channel")
    if not isinstance(section, dict):
        section = {"posted": {}, "post_times": []}
        if create:
            state["signal_channel"] = section
        return section
    if not isinstance(section.get("posted"), dict):
        if create:
            section["posted"] = {}
        else:
            section = {**section, "posted": {}}
    if not isinstance(section.get("post_times"), list):
        if create:
            section["post_times"] = []
        else:
            section = {**section, "post_times": []}
    return section


def _epoch(value):
    """Stored timestamp -> float epoch, or None if unusable."""
    if isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def mark_posted(state, candidate, now=None):
    """Record a SUCCESSFULLY sent post (dedupe + hourly cap).

    Call this only after the Telegram send returned ok. Prunes dedupe
    entries older than 24h and post_times older than 1h so state stays
    small. Returns the dedupe key recorded, or None for a candidate
    without a mint (nothing recorded).
    """
    key = dedupe_key(candidate)
    if key is None or not isinstance(state, dict):
        return None
    now = time.time() if now is None else float(now)
    section = _signal_state(state, create=True)
    posted = section["posted"]
    for old_key in list(posted):
        ts = _epoch(posted[old_key])
        if ts is None or now - ts >= DEDUPE_WINDOW_SECONDS:
            del posted[old_key]
    posted[key] = now
    section["post_times"] = [
        ts for ts in (_epoch(t) for t in section["post_times"])
        if ts is not None and now - ts < CAP_WINDOW_SECONDS
    ] + [now]
    return key


# -------------------------------------------------------------- decision ----

def evaluate_signal(cfg, state, candidate, score=None, now=None,
                    bot_url=None, token_url=None):
    """Full decision: {"post": <post dict|None>, "reason": <str>}.

    reason is one of: "ok", "disabled", "no_channel", "no_mint",
    "no_score", "below_threshold", "duplicate_24h", "hourly_cap".
    Pure: never mutates state, never does I/O. ``now`` is epoch seconds
    (injectable for tests). bot_url/token_url are passed in by the
    caller and become the inline buttons (either may be omitted).
    """
    conf = signal_config(cfg)
    if not conf["enabled"]:
        return {"post": None, "reason": "disabled"}
    if conf["channel_id"] in ("", None, 0):
        return {"post": None, "reason": "no_channel"}
    key = dedupe_key(candidate)
    if key is None:
        return {"post": None, "reason": "no_mint"}
    value = candidate_score(candidate, score)
    if value is None:
        return {"post": None, "reason": "no_score"}
    if value < conf["min_score"]:
        return {"post": None, "reason": "below_threshold"}

    now = time.time() if now is None else float(now)
    section = _signal_state(state)
    last = _epoch(section["posted"].get(key))
    if last is not None and now - last < DEDUPE_WINDOW_SECONDS:
        return {"post": None, "reason": "duplicate_24h"}
    recent = [ts for ts in (_epoch(t) for t in section["post_times"])
              if ts is not None and now - ts < CAP_WINDOW_SECONDS]
    if len(recent) >= conf["max_posts_per_hour"]:
        return {"post": None, "reason": "hourly_cap"}

    post = format_signal_post(candidate, value, bot_url=bot_url,
                              token_url=token_url)
    post["channel_id"] = conf["channel_id"]
    post["mint"] = candidate_mint(candidate)
    post["chain"] = candidate_chain(candidate)
    post["score"] = value
    return {"post": post, "reason": "ok"}


def decide_signal(cfg, state, candidate, score=None, now=None,
                  bot_url=None, token_url=None):
    """Post dict {"text", "buttons", "reply_markup", "channel_id",
    "mint", "chain", "score"} or None when no post should be sent.

    Thin wrapper over evaluate_signal() for callers that do not need
    the reason. Does not mutate state — call mark_posted() after a
    successful send.
    """
    return evaluate_signal(cfg, state, candidate, score=score, now=now,
                           bot_url=bot_url, token_url=token_url)["post"]


# ------------------------------------------------------------- formatting ----

def _fmt_price(price):
    """Same shape as bot.fmt_price, but unknown stays unknown."""
    value = _to_float(price, None) if not isinstance(price, bool) else None
    if value is None:
        return None
    return f"${value:.8f}" if value < 0.01 else f"${value:,.4f}"


def _fmt_usd(value):
    number = _to_float(value, None) if not isinstance(value, bool) else None
    if number is None:
        return None
    return f"${number:,.0f}"


def miniapp_deep_link(bot_url):
    """Channel posts cannot use web_app buttons; deep-link into the
    bot's main mini-app instead: t.me/<bot>?startapp=panel."""
    link = _clean_url(bot_url)
    if not link:
        return None
    user = link.rstrip("/").split("/")[-1].split("?")[0].lstrip("@")
    if not user:
        return None
    return f"https://t.me/{user}?startapp=panel"


def _clean_url(url):
    """Only http(s) URLs become buttons (Telegram rejects the rest)."""
    if isinstance(url, str) and url.strip().startswith(
            ("https://", "http://")):
        return url.strip()
    return None


def format_signal_post(candidate, score, bot_url=None, token_url=None):
    """Build {"text", "buttons", "reply_markup"} for one candidate.

    Text is bilingual fa+en (channel audience is mixed; the bot UI
    itself stays per-user fa/en/ru/zh). Buttons is a Telegram
    inline_keyboard rows list; reply_markup wraps it ready for
    tg.send(channel_id, text, reply_markup). Buttons only appear for
    URLs the caller passed in — nothing is invented here. When
    token_url is omitted, the candidate's own dexscreener_url is used
    as the chart link if present.
    """
    candidate = candidate if isinstance(candidate, dict) else {}
    name = candidate.get("name") or "?"
    symbol = candidate.get("symbol") or "?"
    chain = candidate_chain(candidate)
    chain_label = CHAIN_LABELS.get(chain, chain.title())
    score_text = f"{score:g}" if isinstance(score, (int, float)) \
        and not isinstance(score, bool) else "?"
    price = _fmt_price(candidate.get("price_usd"))
    liquidity = _fmt_usd(candidate.get("liquidity_usd"))
    mint = candidate_mint(candidate) or "?"

    lines = [
        "🚨 سیگنال تمرینی Memeify | Memeify paper signal",
        "",
        f"🪙 {name} (${symbol})",
        f"⛓️ شبکه | Chain: {chain_label}",
        f"🛡️ امتیاز رادار راگ | Rug radar score: {score_text}/100",
    ]
    if price is not None:
        lines.append(f"💵 قیمت | Price: {price}")
    if liquidity is not None:
        lines.append(f"💧 نقدینگی | Liquidity: {liquidity}")
    lines += [
        f"📍 آدرس | Address: {mint}",
        "",
        "⚠️ فقط تمرین با پول مجازی (پیپرتریدینگ) — پول واقعی در کار "
        "نیست، توصیه‌ی مالی نیست و هیچ سودی تضمین نمی‌شود. امتیاز بالا "
        "یعنی «مشکلی پیدا نشد»، نه «حتماً سود می‌کند».",
        "⚠️ Paper trading with virtual money only — no real money, not "
        "financial advice, no profit is guaranteed. A high score means "
        "“no problem was found”, not “it will go up”.",
    ]

    buttons = []
    bot_link = _clean_url(bot_url)
    token_link = _clean_url(token_url) or _clean_url(
        candidate.get("dexscreener_url"))
    if token_link:
        buttons.append({"text": "📈 نمودار توکن | Token chart",
                        "url": token_link})
    if bot_link:
        buttons.append({"text": "🤖 ربات Memeify | Open bot",
                        "url": bot_link})
    rows = [buttons] if buttons else []
    return {
        "text": "\n".join(lines),
        "buttons": rows,
        "reply_markup": {"inline_keyboard": rows} if rows else None,
    }
