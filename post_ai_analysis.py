#!/usr/bin/env python3
"""Post a daily AI analysis to a Telegram channel (Memeify/Coinify).

Usage:
  post_ai_analysis.py --channel @ExampleChannel \
      --token-file /root/coinify-bot/token.txt \
      --button-text "🤖 Coinify Bot" --button-url https://t.me/ExampleBot \
      [--panel-url ignored: panel button deep-links to mini-app] \
      [--text-file /tmp/post.txt]          # default: read text from stdin

The bot token is read from --token-file on this machine only; it is never
taken from argv, printed, or logged. On success prints only:
  OK <message_id> https://t.me/<channel>/<message_id>
On failure prints "ERROR <description>" to stderr and exits 1.
Text is sent as HTML parse_mode; keep markup to <b>/<i> and escape & < >.
"""
import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel", required=True, help="e.g. @ExampleChannel")
    ap.add_argument("--token-file", required=True)
    ap.add_argument("--button-text", required=True)
    ap.add_argument("--button-url", required=True)
    ap.add_argument("--panel-url", default=None,
                    help="deprecated, ignored")
    ap.add_argument("--text-file", default=None, help="default: stdin")
    ap.add_argument("--photo-mint", default=None,
                    help="e.g. BTC or a mint: attach analysis card PNG "
                         "from the local panel as photo, text=caption")
    ap.add_argument("--photo-tf", default="1h")
    args = ap.parse_args()

    if args.text_file:
        with open(args.text_file, encoding="utf-8") as f:
            text = f.read().strip()
    else:
        text = sys.stdin.read().strip()
    if not text:
        print("ERROR empty text", file=sys.stderr)
        return 1
    if len(text) > 4096 and not args.photo_mint:
        print(f"ERROR text too long ({len(text)} > 4096)", file=sys.stderr)
        return 1

    with open(args.token_file, encoding="utf-8") as f:
        token = f.read().strip()
    if not token:
        print("ERROR empty token file", file=sys.stderr)
        return 1

    rows = [[{"text": args.button_text, "url": args.button_url,
              "style": "primary"}]]
    # Channel posts cannot use web_app buttons: deep-link the panel
    # button into the bot's main mini-app instead of the website.
    user = args.button_url.rstrip("/").split("/")[-1].split("?")[0]
    user = user.lstrip("@")
    if user:
        rows.append([{"text": "📊 پنل / Panel",
                      "url": f"https://t.me/{user}?startapp=panel",
                      "style": "primary"}])
    payload = {
        "chat_id": args.channel,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
        "reply_markup": {"inline_keyboard": rows},
    }

    photo = None
    if args.photo_mint:
        try:
            url = ("http://127.0.0.1:8098/api/analysis-card.png?mint="
                   + urllib.parse.quote(args.photo_mint)
                   + "&tf=" + urllib.parse.quote(args.photo_tf))
            with urllib.request.urlopen(url, timeout=60) as r:
                photo = r.read()
            if not photo.startswith(b"\x89PNG"):
                photo = None
        except Exception:
            photo = None
    if photo:
        caption = text
        if len(caption) > 1024:
            tail = ("\n⚠️ تحلیل تمرینی، توصیه‌ی مالی نیست / "
                    "Paper analysis, not financial advice")
            caption = caption[:1024 - len(tail) - 1].rstrip() + "…" + tail
        boundary = "----memeifyphoto"
        parts = []
        for name, value in (("chat_id", args.channel),
                            ("caption", caption),
                            ("parse_mode", "HTML"),
                            ("reply_markup", json.dumps(
                                {"inline_keyboard": rows}))):
            parts.append(f"--{boundary}\r\nContent-Disposition: "
                         f'form-data; name="{name}"\r\n\r\n'
                         f"{value}\r\n".encode())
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
    else:
        req = urllib.request.Request(
            f"https://api.telegram.org/bot{token}/sendMessage",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            resp = json.load(r)
    except urllib.error.HTTPError as e:
        try:
            desc = json.load(e).get("description", e.reason)
        except Exception:
            desc = e.reason
        print(f"ERROR telegram http {e.code}: {desc}", file=sys.stderr)
        return 1
    except Exception as e:  # network etc. — never include the URL (has token)
        print(f"ERROR {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    if not resp.get("ok"):
        print(f"ERROR telegram: {resp.get('description')}", file=sys.stderr)
        return 1
    mid = resp["result"]["message_id"]
    name = args.channel.lstrip("@")
    print(f"OK {mid} https://t.me/{name}/{mid}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
