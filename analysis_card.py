"""Memeify analysis card PNG (Morify style, like the PnL card).

Pure stdlib rendering reusing pnl_card.Canvas. Text inside the image is
ASCII (tiny bitmap font, same as the PnL card); the localized analysis
text travels as the Telegram caption / panel text next to the image.
Clearly labelled VIRTUAL / PAPER — practice analysis, not advice.
"""

import pnl_card
from pnl_card import AMBER, CARD, CREAM, INK, MUTED, RED, TEAL, WHITE, Canvas

WIDTH, HEIGHT = 800, 560
GREY = (150, 150, 145)


def _price(p):
    if p is None:
        return "-"
    p = float(p)
    if abs(p) >= 1:
        return f"${p:,.2f}"
    if abs(p) >= 0.01:
        return "$" + f"{p:.5f}".rstrip("0").rstrip(".")
    return "$" + f"{p:.8f}".rstrip("0").rstrip(".")


def render_analysis_card(analysis, candles=None, tf="15m"):
    """PNG bytes for one analysis dict (indicators.analyze output)."""
    a = analysis or {}
    symbol = pnl_card._ascii(a.get("symbol"), "COIN")[:12]
    bias = a.get("bias") or "neutral"
    conf = int(a.get("confidence") or 0)
    bias_color = TEAL if bias == "bullish" else RED if bias == "bearish" \
        else (196, 128, 32)
    c = Canvas(WIDTH, HEIGHT, CREAM)
    c.rect(28, 28, WIDTH - 56, HEIGHT - 56, CARD)
    c.rect(28, 28, WIDTH - 56, 6, TEAL)
    # coin medallion with symbol initials (real logos live in the panel;
    # the PNG renderer is stdlib-only, same as the PnL card)
    cx, cy, r = 104, 116, 52
    c.ring_arc(cx, cy, r + 13, 9, bias_color, start_deg=-200, end_deg=55)
    c.circle(cx, cy, r, AMBER)
    c.circle(cx, cy, r - 10, (240, 183, 84))
    initials = "".join(ch for ch in symbol if ch.isalpha())[:3] or "?"
    c.text_centered(cx, cy - 14, initials, scale=4, color=WHITE)
    c.text(188, 62, "$" + symbol, scale=6, color=INK)
    c.text(188, 116, _price(a.get("price")), scale=5, color=INK)
    c.text(188, 158, f"TF {tf}  ANALYSIS", scale=3, color=MUTED)
    # bias badge
    badge = f"{bias.upper()} {conf}%"
    bw = c.text_width(badge, 4) + 36
    c.rect(WIDTH - 56 - bw, 62, bw, 52, bias_color)
    c.text(WIDTH - 56 - bw + 18, 76, badge, scale=4, color=WHITE)

    # sparkline candles (last 48)
    candles = (candles or [])[-48:]
    sx, sy, sw, sh = 56, 216, WIDTH - 112, 120
    c.rect(sx, sy, sw, sh, (244, 240, 230))
    if len(candles) >= 2:
        lo = min(float(x["l"]) for x in candles)
        hi = max(float(x["h"]) for x in candles)
        if hi == lo:
            hi = lo * 1.01 + 1e-12
        slot = sw / len(candles)
        body_w = max(2, int(slot * 0.6))
        def y(p):
            return sy + int((hi - p) / (hi - lo) * (sh - 16)) + 8
        for lvl, color in ((a.get("support") or [None])[0:1], TEAL), \
                          ((a.get("resistance") or [None])[0:1], RED):
            for p in lvl:
                if p and lo <= p <= hi:
                    for xx in range(sx, sx + sw, 8):
                        c.rect(xx, y(p), 5, 2, color)
        for i, cd in enumerate(candles):
            x = sx + int(i * slot + slot / 2)
            up = float(cd["c"]) >= float(cd["o"])
            color = TEAL if up else RED
            c.rect(x, y(float(cd["h"])), 2,
                   max(1, y(float(cd["l"])) - y(float(cd["h"]))), color)
            top = y(max(float(cd["o"]), float(cd["c"])))
            hgt = max(2, abs(y(float(cd["o"])) - y(float(cd["c"]))))
            c.rect(x - body_w // 2, top, body_w, hgt, color)

    rows = []
    trend = (a.get("trend") or "").replace("_", " ").upper()
    rows.append(("TREND", trend or "-"))
    if a.get("rsi") is not None:
        rows.append(("RSI", f"{a['rsi']:.1f} "
                            f"{(a.get('rsi_state') or '').upper()}"))
    rows.append(("MACD", (a.get("macd_dir") or "-").upper()))
    rows.append(("BOLLINGER",
                 (a.get("bb_state") or "-").replace("_", " ").upper()))
    sup = (a.get("support") or [None])[0]
    res = (a.get("resistance") or [None])[0]
    rows.append(("SUPPORT", _price(sup)))
    rows.append(("RESISTANCE", _price(res)))
    if a.get("patterns"):
        rows.append(("PATTERN", ", ".join(
            p.replace("_", " ").upper() for p in a["patterns"])[:34]))
    y0 = 356
    for i, (label, value) in enumerate(rows[:6]):
        col_x = 56 if i % 2 == 0 else 420
        row_y = y0 + (i // 2) * 44
        c.text(col_x, row_y, label, scale=2, color=MUTED)
        c.text(col_x, row_y + 18, value[:26], scale=3, color=INK)
    c.text(56, HEIGHT - 66, "MEMEIFY / COINIFY", scale=3, color=INK)
    c.text(56, HEIGHT - 38,
           "VIRTUAL / PAPER - PRACTICE ANALYSIS, NOT ADVICE",
           scale=2, color=MUTED)
    return c.to_png()
