#!/usr/bin/env python3
"""Gemini intraday auto-posts to the signal channels (every ~3 hours).

One shared script, run per instance on the server:

  ai_autopost.py --instance-dir /root/coinify-bot \
      --channel @ExampleChannel --bot-url https://t.me/ExampleBot
  ai_autopost.py --instance-dir /root/meme-alert-bot-2 \
      --channel @ExampleMemeChannel --bot-url https://t.me/ExampleMemeBot

Mode comes from the instance config.json ("majors" or "meme"):
  majors — Binance tickers: BTC/ETH/SOL + biggest 24h mover + RSI(1h).
  meme   — panel API: latest radar scores/alerts + summary counters.

The snapshot goes to the configured LLM (ai_analysis.call_llm; Gemini
free tier by default, key only in ai_key.txt in the instance dir) which
writes a short fa+en intraday update. Posted via the instance bot token
(token.txt, never printed) with glass buttons. Paper/virtual disclaimer
on every post; the LLM is told: data only, no buy/sell recommendation.

Dedupe: data/ai_autopost_state.json in the instance dir stores the last
posted fingerprint. If the market barely moved since the last post
(majors: every tracked price within 0.3%; meme: same top symbols and
scores within 3 points) the run SKIPS posting instead of spamming a
near-identical update. The 08:30-09:30 Tehran slot is skipped so it
never duplicates the 09:00 daily analysis (--force overrides both).

Failure behaviour: log one line, exit non-zero, never crash-loop, never
post a half-written update. Stdlib only.
"""
import argparse
import hashlib
import html
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ai_analysis
import analysis_card
import indicators
import majors

TEHRAN = timezone(timedelta(hours=3, minutes=30))
DISCLAIMER = ("⚠️ تحلیل تمرینی با پول مجازی است؛ پیش‌بینی یا توصیه‌ی "
              "مالی نیست.\n⚠️ Paper-trading analysis only — not a "
              "prediction or financial advice.")


# --------------------------------------------------------------- snapshot --
def majors_snapshot(tickers, closes_by_symbol=None):
    """Pure: compact majors snapshot from Binance ticker dict."""
    rows = []
    for sym in ("BTC", "ETH", "SOL"):
        t = (tickers or {}).get(sym)
        if t:
            row = {"symbol": sym, "price": t["price"],
                   "change24h_pct": round(t["change24h_pct"], 2)}
            closes = (closes_by_symbol or {}).get(sym) or []
            r = majors.rsi(closes)
            if r is not None:
                row["rsi_1h"] = round(r, 1)
            rows.append(row)
    mover = None
    for sym, t in (tickers or {}).items():
        if mover is None or abs(t["change24h_pct"]) > abs(mover[1]):
            mover = (sym, t["change24h_pct"], t["price"])
    snap = {"market": "major coins", "coins": rows}
    if mover:
        snap["biggest_mover_24h"] = {
            "symbol": mover[0], "change24h_pct": round(mover[1], 2),
            "price": mover[2]}
    positives = sum(1 for t in (tickers or {}).values()
                    if t["change24h_pct"] > 0)
    snap["breadth"] = {"positive_24h": positives,
                       "tracked": len(tickers or {})}
    return snap


def meme_snapshot(scores, alerts, summary):
    """Pure: compact memecoin snapshot from panel API payloads."""
    top_scores = [{"symbol": s.get("symbol"), "score": s.get("score"),
                   "passed": bool(s.get("passed"))}
                  for s in (scores or [])[:5]]
    top_alerts = [{"symbol": a.get("symbol"),
                   "radar_score": a.get("radar_score"),
                   "liquidity_usd": a.get("liquidity_usd"),
                   "market_cap_usd": a.get("market_cap_usd")}
                  for a in (alerts or [])[:5]]
    return {"market": "memecoins (Solana/BSC, very high risk)",
            "latest_radar_scores": top_scores,
            "latest_alerts": top_alerts,
            "daily": (summary or {}).get("daily") or {}}


def fingerprint(snapshot):
    """Stable hash of the rounded snapshot (dedupe state)."""
    blob = json.dumps(snapshot, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def barely_moved(mode, prev, snap):
    """True when a new post would be near-identical to the last one."""
    if not prev:
        return False
    if mode == "majors":
        old = {c["symbol"]: c["price"] for c in prev.get("coins") or []}
        new = {c["symbol"]: c["price"] for c in snap.get("coins") or []}
        if not old or set(old) != set(new):
            return False
        return all(old[s] and abs(new[s] / old[s] - 1) < 0.003
                   for s in old)
    old_top = [(s.get("symbol"), s.get("score") or 0)
               for s in prev.get("latest_radar_scores") or []]
    new_top = [(s.get("symbol"), s.get("score") or 0)
               for s in snap.get("latest_radar_scores") or []]
    if not old_top or [s for s, _ in old_top] != [s for s, _ in new_top]:
        return False
    return all(abs(a - b) <= 3 for (_, a), (_, b) in zip(old_top, new_top))


def near_daily_slot(now=None):
    """08:30-09:30 Tehran — the daily 09:00 analysis owns that slot."""
    t = datetime.fromtimestamp(now if now is not None else time.time(),
                               tz=TEHRAN)
    minutes = t.hour * 60 + t.minute
    return 8 * 60 + 30 <= minutes <= 9 * 60 + 30


# ------------------------------------------------------------------ post --
def build_prompt(snapshot):
    system = ("You write very short intraday crypto market updates for a "
              "Telegram channel. Use ONLY the JSON data given; never "
              "invent prices or news. No buy/sell recommendation, no "
              "profit promises, no prediction stated as fact. Mention "
              "risk where relevant (memecoins are extremely risky).")
    user = ("Write the update in exactly this shape:\n"
            "Persian part: 2-3 short sentences.\n"
            "Then a line with only: —\n"
            "English part: 2-3 short sentences, same content.\n"
            "Plain text, no markdown, no hashtags, at most 2 emojis.\n\n"
            "Data:\n" + json.dumps(snapshot, ensure_ascii=False))
    return system, user


def format_post(mode, llm_text):
    title = ("🪙 <b>آپدیت بازار کوین‌های اصلی</b>" if mode == "majors"
             else "🐸 <b>آپدیت بازار میم‌کوین‌ها</b>")
    body = html.escape((llm_text or "").strip())
    return f"{title}\n\n{body}\n\n{DISCLAIMER}"


def fit_caption(text, limit=1024):
    """Telegram photo caption limit; keep disclaimer tail."""
    if len(text) <= limit:
        return text
    tail = "\n\n" + DISCLAIMER
    keep = limit - len(tail) - 1
    return text[:keep].rstrip() + "…" + tail


def make_photo(mode, snapshot):
    """Chart/analysis card PNG; None on any failure (text fallback)."""
    try:
        if mode == "majors":
            candles = majors.fetch_candles("BTC", "1h", 120) or []
            result = indicators.analyze(candles, "BTC")
            if not result.get("ok", True) and not candles:
                return None
            return analysis_card.render_analysis_card(result, candles, "1h")
        top = ((snapshot or {}).get("latest_radar_scores") or [{}])[0]
        alert = ((snapshot or {}).get("latest_alerts") or [{}])[0]
        symbol = top.get("symbol") or alert.get("symbol") or "MEME"
        score = top.get("score") or alert.get("radar_score") or 0
        result = {"symbol": symbol, "bias": "bullish" if score >= 70
                  else "neutral", "confidence": int(score or 0),
                  "price": alert.get("price_usd"),
                  "trend": "radar " + str(score)}
        return analysis_card.render_analysis_card(result, [], "radar")
    except Exception:
        return None


def _send_photo(token, channel, photo, caption, rows):
    boundary = "----memeifyphoto"
    parts = []
    for name, value in (("chat_id", channel), ("caption", caption),
                        ("parse_mode", "HTML"),
                        ("reply_markup",
                         json.dumps({"inline_keyboard": rows}))):
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; "
                     f'name="{name}"\r\n\r\n{value}\r\n'.encode())
    parts.append(f"--{boundary}\r\nContent-Disposition: form-data; "
                 'name="photo"; filename="analysis.png"\r\n'
                 "Content-Type: image/png\r\n\r\n".encode()
                 + photo + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendPhoto",
        data=b"".join(parts),
        headers={"Content-Type":
                 f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        resp = json.load(r)
    if not resp.get("ok"):
        raise RuntimeError(f"telegram: {resp.get('description')}")
    return resp["result"]["message_id"]


def post_to_channel(token, channel, text, bot_url, panel_url=None,
                    photo=None):
    # panel_url (website) is ignored: channel buttons deep-link into
    # the bot mini-app (Telegram rejects web_app in channel posts).
    import signal_channel
    rows = [[{"text": "🤖 ربات / Bot", "url": bot_url, "style": "primary"}]]
    deep = signal_channel.miniapp_deep_link(bot_url)
    if deep:
        rows.append([{"text": "📊 پنل / Panel", "url": deep,
                      "style": "primary"}])
    if photo:
        return _send_photo(token, channel, photo, fit_caption(text), rows)
    payload = {"chat_id": channel, "text": text, "parse_mode": "HTML",
               "disable_web_page_preview": True,
               "reply_markup": {"inline_keyboard": rows}}
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        resp = json.load(r)
    if not resp.get("ok"):
        raise RuntimeError(f"telegram: {resp.get('description')}")
    return resp["result"]["message_id"]


def _get_json(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": "memeify/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def fetch_snapshot(mode, panel_base="http://127.0.0.1:8098"):
    if mode == "majors":
        tickers = majors.fetch_tickers()
        if not tickers:
            raise RuntimeError("no Binance tickers")
        closes = {s: majors.fetch_closes(s, "1h", 60)
                  for s in ("BTC", "ETH", "SOL")}
        return majors_snapshot(tickers, closes)
    scores = (_get_json(f"{panel_base}/api/scores") or {}).get("scores")
    alerts = (_get_json(f"{panel_base}/api/alerts") or {}).get("alerts")
    summary = _get_json(f"{panel_base}/api/summary") or {}
    if not scores and not alerts:
        raise RuntimeError("panel returned no scores/alerts")
    return meme_snapshot(scores, alerts, summary)


def run(instance_dir, channel, bot_url, panel_url, force=False,
        dry_run=False, now=None, llm=None, snapshot=None, poster=None):
    """Returns (status, detail): posted/skipped/dry-run + link or reason."""
    with open(os.path.join(instance_dir, "config.json"),
              encoding="utf-8") as f:
        cfg = json.load(f)
    mode = majors.mode_of(cfg)
    if not force and near_daily_slot(now):
        return "skipped", "near 09:00 Tehran daily-analysis slot"
    snap = snapshot if snapshot is not None else fetch_snapshot(mode)
    state_path = os.path.join(instance_dir, "data", "ai_autopost_state.json")
    prev = {}
    try:
        with open(state_path, encoding="utf-8") as f:
            prev = json.load(f)
    except Exception:
        prev = {}
    if not force and barely_moved(mode, prev.get("snapshot"), snap):
        return "skipped", "market barely moved since last post"
    system, user = build_prompt(snap)
    text = (llm or (lambda s, u: ai_analysis.call_llm(
        cfg, s, u, base_dir=instance_dir)))(system, user)
    post = format_post(mode, text)
    if dry_run:
        return "dry-run", post
    with open(os.path.join(instance_dir, "token.txt"), encoding="utf-8") as f:
        token = f.read().strip()
    photo = make_photo(mode, snap)
    try:
        mid = (poster or post_to_channel)(token, channel, post, bot_url,
                                          panel_url, photo=photo)
    except TypeError:
        mid = (poster or post_to_channel)(token, channel, post, bot_url,
                                          panel_url)
    os.makedirs(os.path.dirname(state_path), exist_ok=True)
    with open(state_path, "w", encoding="utf-8") as f:
        json.dump({"snapshot": snap, "fingerprint": fingerprint(snap),
                   "posted_at": int(now if now is not None else time.time()),
                   "message_id": mid}, f, ensure_ascii=False)
    return "posted", f"https://t.me/{channel.lstrip('@')}/{mid}"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--instance-dir", required=True)
    ap.add_argument("--channel", required=True)
    ap.add_argument("--bot-url", required=True)
    ap.add_argument("--panel-url",
                    default=None, help="deprecated: panel button deep-links "
                    "into the bot mini-app")
    ap.add_argument("--force", action="store_true",
                    help="ignore dedupe + 09:00-slot skip")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    try:
        status, detail = run(args.instance_dir, args.channel, args.bot_url,
                             args.panel_url, force=args.force,
                             dry_run=args.dry_run)
    except Exception as exc:  # log + fail, never post half an update
        print(f"ERROR {args.channel}: {type(exc).__name__}: {exc}",
              file=sys.stderr)
        return 1
    print(f"{status.upper()} {args.channel} {detail}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
