"""Memeify — PnL share card (pure stdlib PNG, VIRTUAL money only).

Renders an 800x450 PNG with zlib+struct only: cream the adminfy background,
amber coin circle, teal arc, symbol, PnL $ and %, entry -> exit, and a
"MEMEIFY - VIRTUAL / PAPER" label so the card can never be mistaken
for real-money results. Text inside the image is ASCII/Latin + numbers
only (tiny built-in 5x7 bitmap font); the localized (e.g. Persian)
caption travels as the Telegram photo caption, not inside the PNG.
"""

import struct
import zlib

WIDTH, HEIGHT = 800, 450

CREAM = (247, 242, 231)      # #f7f2e7-ish the adminfy cream
INK = (38, 42, 38)
MUTED = (110, 112, 104)
AMBER = (232, 163, 61)       # coin
AMBER_DARK = (196, 128, 32)
TEAL = (10, 125, 85)         # the adminfy teal/green accent
RED = (190, 60, 50)
WHITE = (255, 255, 255)
CARD = (255, 253, 248)

# 5x7 bitmap font, rows top->bottom, '#' = pixel. Lowercase renders as
# small caps (mapped to uppercase) to keep the table tiny.
_FONT = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "B": ["####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."],
    "C": [".####", "#....", "#....", "#....", "#....", "#....", ".####"],
    "D": ["###..", "#..#.", "#...#", "#...#", "#...#", "#..#.", "###.."],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "F": ["#####", "#....", "#....", "####.", "#....", "#....", "#...."],
    "G": [".####", "#....", "#....", "#.###", "#...#", "#...#", ".###."],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "I": [".###.", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."],
    "J": ["..###", "...#.", "...#.", "...#.", "...#.", "#..#.", ".##.."],
    "K": ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
    "L": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    "M": ["#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"],
    "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "P": ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
    "Q": [".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "U": ["#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "V": ["#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."],
    "W": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"],
    "X": ["#...#", ".#.#.", "..#..", "..#..", "..#..", ".#.#.", "#...#"],
    "Y": ["#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."],
    "Z": ["#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"],
    "0": [".###.", "#..##", "#.#.#", "##..#", "#...#", "#...#", ".###."],
    "1": ["..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."],
    "2": [".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"],
    "3": ["#####", "...#.", "..#..", "...#.", "....#", "#...#", ".###."],
    "4": ["...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."],
    "5": ["#####", "#....", "####.", "....#", "....#", "#...#", ".###."],
    "6": [".###.", "#....", "#....", "####.", "#...#", "#...#", ".###."],
    "7": ["#####", "....#", "...#.", "..#..", "..#..", "..#..", "..#.."],
    "8": [".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."],
    "9": [".###.", "#...#", "#...#", ".####", "....#", "....#", ".###."],
    "$": ["..#..", ".####", "#.#..", ".###.", "..#.#", "####.", "..#.."],
    "%": ["##..#", "##.#.", "....#", "...#.", "..#..", ".#...", "#..##"],
    "+": [".....", "..#..", "..#..", "#####", "..#..", "..#..", "....."],
    "-": [".....", ".....", ".....", "#####", ".....", ".....", "....."],
    ".": [".....", ".....", ".....", ".....", ".....", ".##..", ".##.."],
    ",": [".....", ".....", ".....", ".....", ".##..", ".##..", ".#..."],
    ":": [".....", ".##..", ".##..", ".....", ".##..", ".##..", "....."],
    "/": ["....#", "....#", "...#.", "..#..", ".#...", "#....", "#...."],
    "(": ["...#.", "..#..", ".#...", ".#...", ".#...", "..#..", "...#."],
    ")": [".#...", "..#..", "...#.", "...#.", "...#.", "..#..", ".#..."],
    "!": ["..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."],
    "?": [".###.", "#...#", "....#", "...#.", "..#..", ".....", "..#.."],
    "'": ["..#..", "..#..", ".#...", ".....", ".....", ".....", "....."],
    ">": ["#....", ".#...", "..#..", "...#.", "..#..", ".#...", "#...."],
    "<": ["....#", "...#.", "..#..", ".#...", "..#..", "...#.", "....#"],
    "=": [".....", ".....", "#####", ".....", "#####", ".....", "....."],
    "*": [".....", "#.#.#", ".###.", "#####", ".###.", "#.#.#", "....."],
    "_": [".....", ".....", ".....", ".....", ".....", ".....", "#####"],
    " ": ["....."] * 7,
}


class Canvas:
    """Tiny RGB raster with rect/circle/arc/text primitives."""

    def __init__(self, width=WIDTH, height=HEIGHT, bg=CREAM):
        self.w, self.h = width, height
        self.px = bytearray(bytes(bg) * (width * height))

    def set(self, x, y, color):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.px[i:i + 3] = bytes(color)

    def rect(self, x, y, w, h, color):
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(self.w, x + w), min(self.h, y + h)
        row = bytes(color) * max(0, x1 - x0)
        for yy in range(y0, y1):
            i = (yy * self.w + x0) * 3
            self.px[i:i + len(row)] = row

    def circle(self, cx, cy, r, color):
        for yy in range(cy - r, cy + r + 1):
            dy = yy - cy
            dx = int((max(0, r * r - dy * dy)) ** 0.5)
            self.rect(cx - dx, yy, 2 * dx + 1, 1, color)

    def ring_arc(self, cx, cy, r, thickness, color, start_deg=-210, end_deg=30):
        """Thick arc (degrees, 0 = east, counter-clockwise positive in
        screen space with y down this sweeps visually clockwise)."""
        import math
        steps = max(60, int(abs(end_deg - start_deg) * 2))
        for i in range(steps + 1):
            ang = math.radians(start_deg + (end_deg - start_deg) * i / steps)
            for rr in range(r - thickness // 2, r + thickness // 2 + 1):
                self.set(int(cx + rr * math.cos(ang)),
                         int(cy - rr * math.sin(ang)), color)

    def text(self, x, y, s, scale=3, color=INK):
        """Draw ASCII text; returns the x just past the last glyph."""
        cx = x
        for ch in str(s):
            glyph = _FONT.get(ch.upper(), _FONT["?"])
            for gy, row in enumerate(glyph):
                for gx, cell in enumerate(row):
                    if cell == "#":
                        self.rect(cx + gx * scale, y + gy * scale,
                                  scale, scale, color)
            cx += 6 * scale
        return cx

    def text_width(self, s, scale=3):
        return len(str(s)) * 6 * scale - scale

    def text_centered(self, cx, y, s, scale=3, color=INK):
        self.text(cx - self.text_width(s, scale) // 2, y, s, scale, color)

    def to_png(self):
        raw = bytearray()
        stride = self.w * 3
        for yy in range(self.h):
            raw.append(0)  # filter: none
            raw += self.px[yy * stride:(yy + 1) * stride]

        def chunk(kind, data):
            body = kind + data
            return (struct.pack(">I", len(data)) + body
                    + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

        ihdr = struct.pack(">IIBBBBB", self.w, self.h, 8, 2, 0, 0, 0)
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
                + chunk(b"IEND", b""))


def _fmt_price(p):
    try:
        p = float(p)
    except (TypeError, ValueError):
        return "?"
    if p == 0:
        return "$0"
    if abs(p) < 0.01:
        return "$" + f"{p:.8f}".rstrip("0").rstrip(".")
    return f"${p:,.4f}"


def _ascii(s, fallback="?"):
    text = "".join(c if 32 <= ord(c) < 127 else "?" for c in str(s or ""))
    return text.strip() or fallback


def _base_canvas():
    c = Canvas()
    c.rect(28, 28, WIDTH - 56, HEIGHT - 56, CARD)
    c.rect(28, 28, WIDTH - 56, 6, TEAL)
    # amber coin + teal arc (the adminfy mark)
    cx, cy, r = 128, 140, 62
    c.ring_arc(cx, cy, r + 16, 10, TEAL, start_deg=-200, end_deg=55)
    c.circle(cx, cy, r, AMBER)
    c.circle(cx, cy, r - 12, (240, 183, 84))
    c.text_centered(cx, cy - 24, "M", scale=7, color=WHITE)
    c.text(56, HEIGHT - 78, "MEMEIFY", scale=4, color=INK)
    c.text(56, HEIGHT - 44, "VIRTUAL / PAPER - PRACTICE ONLY",
           scale=2, color=MUTED)
    return c


def render_pnl_card(trade_or_stats):
    """PNG bytes for one closed trade (or a portfolio stats dict).

    Trade dict: {symbol, pnl_usd, pnl_pct, entry_price, exit_price,
    reason?}. Stats dict (no pnl_usd): {equity_usd, total_return_pct,
    trades?, wins?, losses?} -> portfolio variant.
    """
    data = trade_or_stats or {}
    if data.get("pnl_usd") is None and data.get("equity_usd") is not None:
        return render_portfolio_card(data)
    symbol = _ascii(data.get("symbol"), "MEME")[:14]
    pnl = float(data.get("pnl_usd") or 0)
    pct = float(data.get("pnl_pct") or 0)
    color = TEAL if pnl >= 0 else RED
    c = _base_canvas()
    c.text(240, 78, "$" + symbol, scale=6, color=INK)
    c.text(240, 140, f"{pnl:+,.2f}$", scale=9, color=color)
    c.text(240, 222, f"{pct:+.1f}%", scale=7, color=color)
    entry = _fmt_price(data.get("entry_price"))
    exit_ = _fmt_price(data.get("exit_price"))
    c.text(240, 292, f"ENTRY {entry}", scale=3, color=MUTED)
    c.text(240, 322, f"EXIT  {exit_}", scale=3, color=MUTED)
    reason = _ascii(data.get("reason"), "").replace("_", " ").upper()
    if reason:
        c.text(240, 352, reason[:30], scale=2, color=MUTED)
    return c.to_png()


def render_portfolio_card(stats):
    """PNG bytes for a portfolio summary (equity + total return)."""
    stats = stats or {}
    equity = float(stats.get("equity_usd") or 0)
    ret = float(stats.get("total_return_pct") or 0)
    color = TEAL if ret >= 0 else RED
    c = _base_canvas()
    c.text(240, 78, "PORTFOLIO", scale=6, color=INK)
    c.text(240, 140, f"${equity:,.2f}", scale=9, color=INK)
    c.text(240, 222, f"{ret:+.2f}%", scale=7, color=color)
    trades = stats.get("trades")
    if trades is not None:
        wins, losses = stats.get("wins", 0), stats.get("losses", 0)
        c.text(240, 292, f"TRADES {trades}  W {wins} / L {losses}",
               scale=3, color=MUTED)
    cash = stats.get("cash_usd")
    if cash is not None:
        c.text(240, 322, f"CASH ${float(cash):,.2f}", scale=3, color=MUTED)
    return c.to_png()
