#!/usr/bin/env python3
"""news-image-20261128: draw one image summing up the world news of
Saturday 28 November 2026. Pure standard library, no network, fully
deterministic: two runs write byte-identical PNGs.

Layout (1024x1024, newsprint front page):
  masthead with the date, one hero story (Ukraine: Kyiv struck, Kerch
  Bridge hit), six panels across regions and fields (Gaza, Kenya, Peru,
  Taiwan, Myanmar, markets), an "also" ticker strip, and a sources footer.
All drawing is done here with a hand-made 5x7 bitmap font and a tiny
PNG encoder (zlib + struct); nothing is copied in from elsewhere.
"""

import os
import struct
import zlib

W, H = 1024, 1024

PAPER = (247, 242, 231)   # warm newsprint
INK = (26, 26, 26)        # near-black ink
RED = (178, 38, 30)       # hero red
BLUE = (29, 78, 137)      # section blue
TEAL = (14, 110, 105)     # markets teal
OCHRE = (176, 124, 22)    # warm ochre
SLATE = (84, 92, 104)     # muted grey-blue
LIGHT = (232, 224, 208)   # panel tint
RULE = (120, 110, 94)     # hairline rule


# ---------------------------------------------------------------- PNG out

def _chunk(kind, data):
    body = kind + data
    return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)


def write_png(path, px):
    """px: bytes of W*H*3 RGB rows. Deterministic: fixed zlib level."""
    raw = bytearray()
    for y in range(H):
        raw.append(0)  # filter: none
        raw += px[y * W * 3:(y + 1) * W * 3]
    blob = zlib.compress(bytes(raw), 9)
    out = bytearray(b"\x89PNG\r\n\x1a\n")
    out += _chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    out += _chunk(b"IDAT", blob)
    out += _chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(bytes(out))


# ---------------------------------------------------------------- canvas

class Canvas:
    def __init__(self):
        self.px = bytearray(PAPER) * (W * H)

    def set(self, x, y, color):
        if 0 <= x < W and 0 <= y < H:
            i = (y * W + x) * 3
            self.px[i:i + 3] = bytes(color)

    def rect(self, x, y, w, h, color):
        x0, y0 = max(x, 0), max(y, 0)
        x1, y1 = min(x + w, W), min(y + h, H)
        row = bytes(color) * (x1 - x0)
        for yy in range(y0, y1):
            i = (yy * W + x0) * 3
            self.px[i:i + len(row)] = row

    def hline(self, x, y, w, color, t=1):
        self.rect(x, y, w, t, color)

    def vline(self, x, y, h, color, t=1):
        self.rect(x, y, t, h, color)

    def line(self, x0, y0, x1, y1, color, t=1):
        """Bresenham line, thickness t."""
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        x, y = x0, y0
        while True:
            self.rect(x - t // 2, y - t // 2, t, t, color)
            if x == x1 and y == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x += sx
            if e2 <= dx:
                err += dx
                y += sy

    def circle(self, cx, cy, r, color, fill=True):
        for yy in range(cy - r, cy + r + 1):
            for xx in range(cx - r, cx + r + 1):
                d = (xx - cx) ** 2 + (yy - cy) ** 2
                if fill:
                    if d <= r * r:
                        self.set(xx, yy, color)
                else:
                    if abs(d - r * r) <= r:
                        self.set(xx, yy, color)

    def ring(self, cx, cy, r, color, t=3):
        for yy in range(cy - r - t, cy + r + t + 1):
            for xx in range(cx - r - t, cx + r + t + 1):
                d2 = (xx - cx) ** 2 + (yy - cy) ** 2
                if (r - t) ** 2 <= d2 <= (r + t) ** 2:
                    self.set(xx, yy, color)

    def burst(self, cx, cy, r, color):
        """Starburst: 12 spikes from the centre."""
        import math
        for k in range(12):
            a = math.pi * k / 6.0
            x1 = cx + int(r * math.cos(a))
            y1 = cy + int(r * math.sin(a))
            self.line(cx, cy, x1, y1, color, 3)
        self.circle(cx, cy, max(3, r // 4), color)

    def text(self, x, y, s, scale, color):
        """Draw string s at (x, y); returns pixel width used."""
        cx = x
        for ch in s:
            g = FONT.get(ch)
            if g is None:
                cx += 6 * scale
                continue
            for row, bits in enumerate(g):
                for col, bit in enumerate(bits):
                    if bit == "#":
                        self.rect(cx + col * scale, y + row * scale, scale, scale, color)
            cx += 6 * scale
        return cx - x

    def text_width(self, s, scale):
        return len(s) * 6 * scale - scale

    def wrap(self, x, y, s, scale, color, max_w, leading):
        """Word-wrap s into lines of at most max_w px; returns lines drawn."""
        words = s.split(" ")
        lines, cur = [], ""
        for word in words:
            trial = (cur + " " + word).strip()
            if self.text_width(trial, scale) <= max_w or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = word
        if cur:
            lines.append(cur)
        for i, ln in enumerate(lines):
            self.text(x, y + i * leading, ln, scale, color)
        return len(lines)

    def centred(self, y, s, scale, color):
        w = self.text_width(s, scale)
        self.text((W - w) // 2, y, s, scale, color)

# ---------------------------------------------------------------- font
# Hand-drawn 5x7 bitmap font, one glyph per character: 7 rows of 5 cells,
# '#' = ink, '.' = empty. Only capitals are needed: the whole page is set
# in uppercase, newspaper style.

FONT = {
    "A": ("..#..", ".#.#.", "#...#", "#...#", "#####", "#...#", "#...#"),
    "B": ("####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."),
    "C": (".####", "#....", "#....", "#....", "#....", "#....", ".####"),
    "D": ("####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."),
    "E": ("#####", "#....", "#....", "####.", "#....", "#....", "#####"),
    "F": ("#####", "#....", "#....", "####.", "#....", "#....", "#...."),
    "G": (".####", "#....", "#....", "#.###", "#...#", "#...#", ".###."),
    "H": ("#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "I": (".###.", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."),
    "J": ("..###", "...#.", "...#.", "...#.", "...#.", "#..#.", ".##.."),
    "K": ("#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"),
    "L": ("#....", "#....", "#....", "#....", "#....", "#....", "#####"),
    "M": ("#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"),
    "N": ("#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"),
    "O": (".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "P": ("####.", "#...#", "#...#", "####.", "#....", "#....", "#...."),
    "Q": (".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"),
    "R": ("####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"),
    "S": (".####", "#....", "#....", ".###.", "....#", "....#", "####."),
    "T": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."),
    "U": ("#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "V": ("#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."),
    "W": ("#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"),
    "X": ("#...#", "#...#", ".#.#.", "..#..", ".#.#.", "#...#", "#...#"),
    "Y": ("#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."),
    "Z": ("#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"),
    "0": (".###.", "#...#", "#..##", "#.#.#", "##..#", "#...#", ".###."),
    "1": ("..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."),
    "2": (".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"),
    "3": ("####.", "....#", "....#", ".###.", "....#", "....#", "####."),
    "4": ("...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."),
    "5": ("#####", "#....", "####.", "....#", "....#", "#...#", ".###."),
    "6": (".###.", "#....", "#....", "####.", "#...#", "#...#", ".###."),
    "7": ("#####", "....#", "...#.", "...#.", "..#..", "..#..", "..#.."),
    "8": (".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."),
    "9": (".###.", "#...#", "#...#", ".####", "....#", "....#", ".###."),
    " ": (".....", ".....", ".....", ".....", ".....", ".....", "....."),
    ".": (".....", ".....", ".....", ".....", ".....", ".....", "..#.."),
    ",": (".....", ".....", ".....", ".....", ".....", "..#..", ".#..."),
    ":": (".....", "..#..", ".....", ".....", ".....", "..#..", "....."),
    ";": (".....", "..#..", ".....", ".....", ".....", "..#..", ".#..."),
    "!": ("..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."),
    "?": (".###.", "#...#", "....#", "...#.", "..#..", ".....", "..#.."),
    "-": (".....", ".....", ".....", "#####", ".....", ".....", "....."),
    "/": ("....#", "...#.", "...#.", "..#..", ".#...", ".#...", "#...."),
    "(": ("...#.", "..#..", ".#...", ".#...", ".#...", "..#..", "...#."),
    ")": (".#...", "..#..", "...#.", "...#.", "...#.", "..#..", ".#..."),
    "&": (".##..", "#..#.", "#.#..", ".#...", "#.#.#", "#..#.", ".##.#"),
    "%": ("##..#", "##.#.", "...#.", "..#..", ".#...", "#.##.", "#..##"),
    "+": (".....", "..#..", "..#..", "#####", "..#..", "..#..", "....."),
    "$": ("..#..", ".####", "#.#..", ".###.", "..#.#", "####.", "..#.."),
    "=": (".....", ".....", "#####", ".....", "#####", ".....", "....."),
    '"': (".#.#.", ".#.#.", ".....", ".....", ".....", ".....", "....."),
    "'": ("..#..", "..#..", ".....", ".....", ".....", ".....", "....."),
    "·": (".....", ".....", "..#..", ".....", ".....", ".....", "....."),
}

# ---------------------------------------------------------------- icons

def icon_cross(c, x, y, s, color):
    """Medical cross in a ring (Gaza / MSF)."""
    c.ring(x + s // 2, y + s // 2, s // 2 - 4, color, 3)
    c.rect(x + s // 2 - 4, y + 10, 8, s - 20, color)
    c.rect(x + 10, y + s // 2 - 4, s - 20, 8, color)


def icon_book(c, x, y, s, color):
    """Law book (Kenya / court verdict)."""
    c.rect(x + 8, y + 10, 32, 3, color)
    c.rect(x + 8, y + 38, 32, 3, color)
    c.rect(x + 8, y + 10, 3, 31, color)
    c.rect(x + 37, y + 10, 3, 31, color)
    c.rect(x + 20, y + 10, 2, 31, color)
    for yy in (y + 16, y + 22, y + 28):
        c.rect(x + 24, yy, 10, 2, color)


def icon_waves(c, x, y, s, color):
    """Rain over waves (Peru / floods)."""
    for xx in (x + 12, x + 24, x + 36):
        c.line(xx, y + 6, xx, y + 16, color, 3)
    for yy in (y + 28, y + 38):
        for xx in range(x + 6, x + s - 8, 12):
            c.line(xx, yy, xx + 6, yy - 5, color, 3)
            c.line(xx + 6, yy - 5, xx + 12, yy, color, 3)


def icon_ballot(c, x, y, s, color):
    """Ballot box with a tick (Taiwan / vote)."""
    c.rect(x + 10, y + 22, 8, 3, color)
    c.rect(x + 30, y + 22, 8, 3, color)
    c.rect(x + 10, y + 40, 28, 3, color)
    c.rect(x + 10, y + 22, 3, 21, color)
    c.rect(x + 35, y + 22, 3, 21, color)
    c.line(x + 12, y + 10, x + 22, y + 20, color, 4)
    c.line(x + 22, y + 20, x + 40, y + 2, color, 4)


def icon_rings(c, x, y, s, color):
    """Two overlapping rings (Myanmar / wedding)."""
    c.ring(x + 17, y + 26, 12, color, 3)
    c.ring(x + 31, y + 26, 12, color, 3)


def icon_chart(c, x, y, s, color):
    """Rising chart with bars (markets)."""
    c.rect(x + 6, y + 42, 38, 3, color)
    c.rect(x + 6, y + 8, 3, 37, color)
    for i, h in enumerate((10, 16, 12, 22)):
        c.rect(x + 11 + i * 8, y + 42 - h, 5, h, color)
    c.line(x + 9, y + 24, x + 19, y + 18, color, 3)
    c.line(x + 19, y + 18, x + 29, y + 21, color, 3)
    c.line(x + 29, y + 21, x + 41, y + 8, color, 3)


def icon_bridge(c, x, y, w, h, color, accent):
    """Suspension bridge under a blast star (hero illustration)."""
    deck_y = y + h - 58
    c.hline(x + 8, deck_y, w - 16, color, 6)
    for tx in (x + 52, x + w - 68):
        c.rect(tx, y + 56, 10, deck_y - y - 56, color)
        c.rect(tx - 6, y + 48, 22, 8, color)
    for tx in (x + 57, x + w - 63):
        for dx, dy in ((-38, deck_y), (-20, deck_y), (20, deck_y), (38, deck_y)):
            c.line(tx, y + 56, tx + dx, dy, color, 2)
    for i in range(2):
        yy = deck_y + 16 + i * 9
        for xx in range(x + 10, x + w - 12, 14):
            c.line(xx, yy, xx + 7, yy - 4, SLATE, 2)
            c.line(xx + 7, yy - 4, xx + 14, yy, SLATE, 2)
    c.burst(x + 84, y + 34, 26, accent)


# ---------------------------------------------------------------- layout

def panel(c, x, y, w, h, kicker, color, icon, headline, body):
    c.rect(x, y, w, h, LIGHT)
    c.rect(x, y, w, 8, color)
    c.rect(x, y, w, h, RULE)  # placeholder, redrawn below as border only
    c.rect(x + 1, y + 1, w - 2, h - 2, LIGHT)
    c.rect(x, y, w, 8, color)
    c.text(x + 16, y + 22, kicker, 2, color)
    icon(c, x + w - 64, y + 12, 48, color)
    c.wrap(x + 16, y + 64, headline, 3, INK, w - 32, 26)
    c.wrap(x + 16, y + 152, body, 2, INK, w - 32, 19)


def build():
    c = Canvas()

    # ---- masthead
    c.rect(28, 10, 968, 4, RED)
    c.centred(24, "THE WORLD IN ONE PICTURE", 5, INK)
    c.centred(66, "SATURDAY · 28 NOVEMBER 2026", 3, RED)
    c.hline(28, 96, 968, INK, 2)
    c.hline(28, 101, 968, INK, 1)

    # ---- hero: Ukraine
    c.text(28, 122, "UKRAINE - THE WAR", 2, RED)
    c.text(28, 152, "KYIV STRUCK,", 5, INK)
    c.text(28, 192, "UKRAINE HITS", 5, INK)
    c.text(28, 232, "KERCH BRIDGE", 5, INK)
    c.wrap(28, 286,
           "RUSSIAN MISSILES HIT A GOVERNMENT BUILDING IN KYIV, KILLING ONE "
           "AND WOUNDING FIVE. KYIV SAYS ITS DRONES STRUCK THE KERCH BRIDGE "
           "AND A TOP RUSSIAN DRONE UNIT.",
           2, INK, 640, 19)
    c.rect(700, 118, 296, 254, LIGHT)
    c.rect(700, 118, 296, 254, RULE)
    c.rect(701, 119, 294, 252, LIGHT)
    icon_bridge(c, 700, 118, 296, 254, BLUE, RED)
    c.text(710, 352, "KERCH BRIDGE, HIT AGAIN", 2, SLATE)

    # ---- divider
    c.hline(28, 388, 968, INK, 2)

    # ---- six panels, two rows of three
    rows = [
        (396, [
            ("GAZA", RED, icon_cross,
             "ISRAELI STRIKE KILLS TWO MSF AID WORKERS",
             "DOCTORS WITHOUT BORDERS CONDEMNS THE ATTACK IN GAZA."),
            ("KENYA", OCHRE, icon_book,
             "CULT PASTOR GUILTY OF 123 MORE DEATHS",
             "PAUL MACKENZIE CONVICTED OVER THE SHAKAHOLA DEATHS."),
            ("PERU", BLUE, icon_waves,
             "EL NINO FLOODS SWAMP CITIES",
             "RAINS FLOOD PERU AND ECUADOR; ARMY HELICOPTER CRASH KILLS EIGHT."),
        ]),
        (664, [
            ("TAIWAN", SLATE, icon_ballot,
             "TAIPEI MAYOR RE-ELECTED",
             "VOTERS ALSO DECIDE WHETHER TO RESTART NUCLEAR POWER."),
            ("MYANMAR", RED, icon_rings,
             "AIRSTRIKE ON WEDDING KILLS ABOUT 20",
             "WITNESSES SAY THE MILITARY HIT A WEDDING VENUE."),
            ("MARKETS", TEAL, icon_chart,
             "STOCKS RALLY, OIL SLIDES",
             "S&P 500 +1.6%, NASDAQ +2.3%; BRENT $90.84, DOWN 4%; GOLD $3,668."),
        ]),
    ]
    for y, cells in rows:
        for i, (kicker, color, icon, headline, body) in enumerate(cells):
            panel(c, 28 + i * 328, y, 312, 252, kicker, color, icon, headline, body)

    # ---- ticker: the rest of the day
    c.rect(28, 924, 968, 44, INK)
    c.centred(932, "ALSO: EU DEFERS 45BN EURO UKRAINE AID · NORTH KOREA VOWS MORE NUCLEAR ARMS", 2, PAPER)
    c.centred(950, "PIRATES SEIZE UAE SHIP · 400+ RESCUED OFF GREECE · 10 KILLED IN AFGHAN BLAST", 2, PAPER)

    # ---- footer
    c.centred(986, "SOURCES: BBC · REUTERS · AP · AFP · THE GUARDIAN - 28 NOVEMBER 2026", 2, SLATE)
    return c


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    write_png(path, build().px)
    size = os.path.getsize(path)
    print(f"wrote {path} ({size} bytes, {W}x{H})")


if __name__ == "__main__":
    main()
