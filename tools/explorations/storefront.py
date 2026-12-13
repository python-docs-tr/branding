# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "fonttools==4.69.1",
#     "pillow==13.0.0",
#     "resvg-py==0.5.0",
# ]
# ///
"""Render every logo exploration so far into one storefront image.

Run from the repository root:

    uv run tools/explorations/storefront.py

Writes one sheet per round and ``storefront.png`` (all rounds stacked) to
``assets/explorations/``. None of these is the chosen logo: this is a record
of what was tried, so the discussion can continue later.

Rounds 3 to 7 use the official Python logo. The script downloads it from
python.org at build time and checks its SHA-256, so the shape is the PSF's own
artwork, unchanged. The Python logo is a trademark of the Python Software
Foundation and is not covered by this repository's license. These are
unapproved explorations, not for use.
"""

from __future__ import annotations

import hashlib
import io
import math
import sys
import tempfile
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

from fontTools.pens.basePen import BasePen
from fontTools.pens.boundsPen import BoundsPen
from fontTools.svgLib.path import parse_path
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import build as b

OUT = b.ROOT / "assets" / "explorations"
INK, RED, PAPER, STONE, MIST = b.INK, b.RED, b.PAPER, b.STONE, b.MIST

# --------------------------------------------------------------------------
# The official Python logo
# --------------------------------------------------------------------------

LOGO_URL = "https://www.python.org/static/community_logos/python-logo-generic.svg"
LOGO_SHA256 = "0305d6b2bb2e2761502d072e8e2db1248dbd1a99f51fb4b4bcb9e43c486ef6b2"
# Bounding box of the two snakes in the source file's units.
X0, Y0, X1, Y1 = 5.0, 6.3, 117.4, 119.1
LW, LH = X1 - X0, Y1 - Y0


def load_logo() -> tuple[str, str]:
    """Path data of the top and bottom snake, exactly as python.org serves them."""
    cache = Path(tempfile.gettempdir()) / "python-docs-tr-branding" / "python-logo-generic.svg"
    if not cache.exists():
        cache.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(LOGO_URL, timeout=30) as resp:
            cache.write_bytes(resp.read())
    data = cache.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != LOGO_SHA256:
        cache.unlink()
        raise SystemExit(f"{LOGO_URL} changed: sha256 {digest}, expected {LOGO_SHA256}")
    ns = {"s": "http://www.w3.org/2000/svg"}
    paths = {p.get("id"): p.get("d") for p in ET.fromstring(data).iterfind(".//s:path", ns)}
    return paths["path1948"], paths["path1950"]


TOP, BOTTOM = load_logo()


def fit_logo(body: str, pad: float = 12) -> str:
    """Place content drawn in the logo's own units into the 256 x 256 box."""
    s = (256 - 2 * pad) / max(LW, LH)
    x = pad + (256 - 2 * pad - LW * s) / 2 - X0 * s
    return f'<g transform="translate({x:.3f} {pad - Y0 * s:.3f}) scale({s:.4f})">{body}</g>'


def logo_at(top: str, bottom: str, cx: float, cy: float, size: float) -> str:
    """The logo, recoloured only, centred at (cx, cy) and ``size`` across."""
    s = size / max(LW, LH)
    return (
        f'<g transform="translate({cx - (X0 + LW / 2) * s:.3f} {cy - (Y0 + LH / 2) * s:.3f}) '
        f'scale({s:.4f})"><path d="{TOP}" fill="{top}"/><path d="{BOTTOM}" fill="{bottom}"/></g>'
    )


# Point-in-shape test on flattened outlines (non-zero winding, so the eyes are holes).


class _FlattenPen(BasePen):
    def __init__(self) -> None:
        super().__init__(None)
        self.contours: list[list[tuple[float, float]]] = []

    def _moveTo(self, pt):
        self.contours.append([pt])

    def _lineTo(self, pt):
        self.contours[-1].append(pt)

    def _curveToOne(self, p1, p2, p3):
        p0 = self.contours[-1][-1]
        for i in range(1, 13):
            t = i / 12
            u = 1 - t
            self.contours[-1].append(
                (
                    u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1],
                )
            )

    def _closePath(self):
        pass


_flat: dict[str, list[list[tuple[float, float]]]] = {}


def inside(d: str, x: float, y: float) -> bool:
    if d not in _flat:
        pen = _FlattenPen()
        parse_path(d, pen)
        _flat[d] = pen.contours
    winding = 0
    for c in _flat[d]:
        for (ax, ay), (bx, by) in zip(c, c[1:] + c[:1]):
            if ay <= y < by and (bx - ax) * (y - ay) - (x - ax) * (by - ay) > 0:
                winding += 1
            elif by <= y < ay and (bx - ax) * (y - ay) - (x - ax) * (by - ay) < 0:
                winding -= 1
    return winding != 0


def box_inside(d, left, top, right, bottom, margin) -> bool:
    pts = [
        (left + (right - left) * fx, top + (bottom - top) * fy) for fx in (0, 0.5, 1) for fy in (0, 0.5, 1)
    ]
    return all(
        inside(d, px + mx, py + my)
        for px, py in pts
        for mx, my in ((-margin, 0), (margin, 0), (0, -margin), (0, margin))
    )


def glyph_bounds(font: b.Font, name: str):
    pen = BoundsPen(font.glyphs)
    font.glyphs[name].draw(pen)
    return pen.bounds


def cedilla(cx: float, top: float, size: float, color: str) -> str:
    x0, _, x1, y1 = glyph_bounds(b.BOLD, "cedilla")
    k = size / b.BOLD.upm
    return f'<path d="{b.BOLD.path(chr(0xB8), cx - (x0 + x1) / 2 * k, top + y1 * k, size)}" fill="{color}"/>'


# --------------------------------------------------------------------------
# Shared drawing helpers
# --------------------------------------------------------------------------

PAGE, FOLD, CHEVRON = b.PAGE, b.FOLD, b.CHEVRON
CHEV = (
    f'<path d="{CHEVRON}" fill="none" stroke="{PAPER}" stroke-width="{b.STROKE}" '
    'stroke-linecap="round" stroke-linejoin="round"/>'
)
IBAR = f'<rect x="132" y="96" width="20" height="60" rx="4" fill="{PAPER}"/>'
IDOT = f'<circle cx="142" cy="72" r="12" fill="{RED}"/>'


def text_lines(l1: float = 124, l2: float = 80) -> str:
    return "".join(
        f'<path d="M70 {y}h{ln}" stroke="{STONE}" stroke-width="12" stroke-linecap="round"/>'
        for y, ln in ((188, l1), (212, l2))
    )


def tapered_snake(points, w_tail, w_body, color, eye, tongue=RED, head_r=None) -> str:
    """A body tapering from the tail (first point) to the head (last point)."""
    n = len(points)
    left, right = [], []
    for i, (x, y) in enumerate(points):
        x0, y0 = points[max(i - 1, 0)]
        x1, y1 = points[min(i + 1, n - 1)]
        length = math.hypot(x1 - x0, y1 - y0) or 1
        nx, ny = -(y1 - y0) / length, (x1 - x0) / length
        w = (w_tail + (w_body - w_tail) * min(1, (i / (n - 1)) / 0.45)) / 2
        left.append((x + nx * w, y + ny * w))
        right.append((x - nx * w, y - ny * w))
    d = "M" + "L".join(f"{x:.2f} {y:.2f}" for x, y in left + right[::-1]) + "Z"
    hx, hy = points[-1]
    px, py = points[-3]
    a = math.atan2(hy - py, hx - px)
    hr = head_r or w_body * 0.78
    ux, uy = math.cos(a), math.sin(a)
    cx, cy = hx + ux * hr * 0.5, hy + uy * hr * 0.5
    out = ""
    if tongue:
        tx, ty = cx + ux * hr * 1.3, cy + uy * hr * 1.3
        fork = hr * 0.9
        ex, ey = tx + ux * fork, ty + uy * fork
        f1 = (math.cos(a + 0.6), math.sin(a + 0.6))
        f2 = (math.cos(a - 0.6), math.sin(a - 0.6))
        out += (
            f'<path d="M{tx:.2f} {ty:.2f}L{ex:.2f} {ey:.2f}l{f1[0] * 5:.2f} {f1[1] * 5:.2f}'
            f'M{ex:.2f} {ey:.2f}l{f2[0] * 5:.2f} {f2[1] * 5:.2f}" stroke="{tongue}" '
            'stroke-width="3" stroke-linecap="round" stroke-linejoin="round" fill="none"/>'
        )
    nx, ny = -uy, ux
    if ny > 0:
        nx, ny = -nx, -ny
    ex, ey = cx + ux * hr * 0.35 + nx * hr * 0.42, cy + uy * hr * 0.35 + ny * hr * 0.42
    return (
        out
        + f'<path d="{d}" fill="{color}"/>'
        + f'<ellipse cx="{cx:.2f}" cy="{cy:.2f}" rx="{hr * 1.3:.2f}" ry="{hr:.2f}" '
        f'transform="rotate({math.degrees(a):.2f} {cx:.2f} {cy:.2f})" fill="{color}"/>'
        + f'<circle cx="{ex:.2f}" cy="{ey:.2f}" r="{hr * 0.22:.2f}" fill="{eye}"/>'
    )


def wave(x0, y0, x1, y1, amp, cycles, steps=80):
    length = math.hypot(x1 - x0, y1 - y0)
    ux, uy = (x1 - x0) / length, (y1 - y0) / length
    nx, ny = -uy, ux
    pts = []
    for i in range(steps + 1):
        t = i / steps
        s = math.sin(t * cycles * 2 * math.pi) * amp * (0.6 + 0.4 * t)
        pts.append((x0 + ux * length * t + nx * s, y0 + uy * length * t + ny * s))
    return pts


def lockup(mark_body: str, ink: str, muted: str, bg: str, tm: bool = False) -> str:
    """Mark (256 box) + wordmark + tagline, the same layout for every round."""
    mh, pad, gap = 200, 28, 36
    size, tag = 72, 30
    tx = pad + mh + gap
    width = tx + max(b.BOLD.width(b.NAME, size), b.REGULAR.width(b.TAGLINE, tag)) + pad
    height = mh + 2 * pad
    cap = b.BOLD.cap_height * size / b.BOLD.upm
    top = (height - (cap + 26 + tag)) / 2
    word, _ = b.wordmark(tx, top + cap, size, ink)
    tagline = f'<path d="{b.REGULAR.path(b.TAGLINE, tx, top + cap + 26 + tag * 0.8, tag)}" fill="{muted}"/>'
    tms = f'<path d="{b.REGULAR.path("™", pad + mh - 6, pad + 16, 18)}" fill="{ink}"/>' if tm else ""
    return b.svg_doc(
        width, height, b.mark_group(mark_body, pad, pad, mh) + tms + word + tagline, b.NAME, bg=bg
    )


# --------------------------------------------------------------------------
# Round 1: the page mark (the current build)
# --------------------------------------------------------------------------


def round_page_mark():
    v = b.MARK_VARIANTS
    items = [
        ("Page mark", b.mark_body(v["mark"]), b.mark_body(v["mark-inverse"])),
        ("Small-size cut", b.mark_body(v["mark"], simple=True), None),
        ("One colour", b.mark_mono_body(b.BLACK, "m1"), b.mark_mono_body(b.WHITE, "m2")),
    ]
    lockups = [
        lockup(b.mark_body(v["mark"]), INK, STONE, PAPER),
        lockup(b.mark_body(v["mark-inverse"]), PAPER, MIST, INK),
    ]
    return items, lockups


# --------------------------------------------------------------------------
# Round 2: the page mark with a snake
# --------------------------------------------------------------------------


def round_page_snakes():
    base = f'<path d="{PAGE}" fill="{INK}"/><path d="{FOLD}" fill="{RED}"/>'
    v1 = base + CHEV + IBAR + IDOT + tapered_snake(wave(66, 200, 166, 200, 9, 1.5), 3, 15, PAPER, INK)
    v2 = (
        base
        + CHEV
        + IDOT
        + tapered_snake(wave(140, 160, 142, 108, 6, 1.0), 4, 20, PAPER, INK, tongue=None, head_r=11)
        + text_lines()
    )
    v3 = (
        f'<path d="{PAGE}" fill="{INK}"/>'
        + CHEV
        + IBAR
        + IDOT
        + text_lines(84, 56)
        + tapered_snake(wave(190, 76, 190, 218, 7, 1.5), 6, 18, RED, INK, head_r=10)
        + f'<path d="{FOLD}" fill="{RED}"/>'
    )
    return [
        ("Snake as the text line", v1, None),
        ("Snake forms the İ", v2, None),
        ("Snake bookmark", v3, None),
    ], []


# --------------------------------------------------------------------------
# Rounds 3 and 4: the Python logo with a patterned interior
# --------------------------------------------------------------------------


def patterned_snake(uid, d, fill, motif, outline, interior, line_w=2.4):
    """Exact outline as an inset line, the interior motif clipped to the shape."""
    return (
        f'<defs><clipPath id="c{uid}"><path d="{d}"/></clipPath></defs>'
        f'<g clip-path="url(#c{uid})"><path d="{d}" fill="{fill}"/>'
        + (interior(d, motif) if interior else "")
        + f'<path d="{d}" fill="none" stroke="{outline}" stroke-width="{2 * line_w}"/></g>'
    )


def patterned_logo(interior):
    color = patterned_snake("t", TOP, RED, PAPER, INK, interior) + patterned_snake(
        "b", BOTTOM, PAPER, RED, INK, interior
    )
    dark = patterned_snake("t", TOP, RED, PAPER, PAPER, interior) + patterned_snake(
        "b", BOTTOM, INK, RED, PAPER, interior
    )
    proof = color + "".join(
        f'<path d="{d}" fill="none" stroke="#00B4FF" stroke-width="0.5"/>' for d in (TOP, BOTTOM)
    )
    items = [
        ("Light", fit_logo(color), fit_logo(dark)),
        ("Flood fill: the shape is untouched", fit_logo(logo_flat("#000000")), None),
        ("Official outline overlaid (cyan)", fit_logo(proof), None),
    ]
    lockups = [
        lockup(fit_logo(color), INK, STONE, PAPER, tm=True),
        lockup(fit_logo(dark), PAPER, MIST, INK, tm=True),
    ]
    return items, lockups


def logo_flat(color):
    return f'<path d="{TOP}" fill="{color}"/><path d="{BOTTOM}" fill="{color}"/>'


TULIP = (
    "M10 0.5C14 4 15 10.5 10 16.5C5 10.5 6 4 10 0.5Z"
    "M10 17C4 17 1 12 1.5 4.5C4.5 7.5 7.5 11 10 17Z"
    "M10 17C16 17 19 12 18.5 4.5C15.5 7.5 12.5 11 10 17Z"
)


def tulips(d, color, cell=15.0, s=0.56, margin=2.8, steps=6):
    """Whole tulips only, on the grid offset that fits the most."""
    w, h = 20 * s, 23 * s
    best: list[tuple[float, float]] = []
    for i in range(steps):
        for j in range(steps):
            found, row = [], 0
            y = Y0 - cell * 1.2 + cell * 1.2 * j / steps
            while y < Y1:
                x = X0 - cell + cell * i / steps + (cell / 2 if row % 2 else 0)
                while x < X1:
                    if box_inside(d, x, y, x + w, y + h, margin):
                        found.append((round(x, 2), round(y, 2)))
                    x += cell
                y += cell * 1.2
                row += 1
            if len(found) > len(best):
                best = found
    return "".join(
        f'<g transform="translate({x} {y}) scale({s})"><path d="{TULIP}" fill="{color}"/>'
        f'<path d="M10 17V23" stroke="{color}" stroke-width="2.2" stroke-linecap="round"/></g>'
        for x, y in best
    )


LETTERS = "çğıİöşü"  # the Turkish letters the English alphabet does not have


def letter_line(d, color, margin=2.6, steps=10):
    """One line per snake spelling çğıİöşü, at the largest size where all seven fit."""
    bounds = [glyph_bounds(b.BOLD, b.BOLD.cmap[ord(c)]) for c in LETTERS]
    gx0, gy0 = min(x[0] for x in bounds), min(x[1] for x in bounds)
    gx1, gy1 = max(x[2] for x in bounds), max(x[3] for x in bounds)
    n = len(LETTERS)
    size = 18.0
    while size > 6:
        k = size / b.BOLD.upm
        pitch_x = b.BOLD.width("ç", size) + size * 0.12
        pitch_y = size * 1.15
        best = None
        for j in range(steps):
            base = Y0 + pitch_y * j / steps
            while base < Y1 + pitch_y:
                for i in range(steps):
                    run: list[float] = []
                    x = X0 + pitch_x * i / steps
                    while x < X1 + pitch_x:
                        ok = x < X1 and box_inside(
                            d, x + gx0 * k, base - gy1 * k, x + gx1 * k, base - gy0 * k, margin
                        )
                        if ok:
                            run.append(x)
                        else:
                            if len(run) >= n and (best is None or len(run) > len(best[1])):
                                best = (base, run)
                            run = []
                        x += pitch_x
                base += pitch_y
        if best:
            base, xs = best
            x0 = xs[0] + (xs[-1] + pitch_x - xs[0] - n * pitch_x) / 2
            return "".join(
                f'<path d="{b.BOLD.path(ch, round(x0 + i * pitch_x, 2), round(base, 2), size)}" fill="{color}"/>'
                for i, ch in enumerate(LETTERS)
            )
        size -= 0.5
    return ""


# --------------------------------------------------------------------------
# Round 5: fresh concepts
# --------------------------------------------------------------------------

S_BODY = "M180 76C156 46 80 48 80 98C80 146 176 116 176 164C176 212 98 214 74 182"


def rough_s_snake(body=INK, eye=PAPER):
    return (
        f'<path d="M196 64l14 -12M210 52l2 -9M210 52l9 2" stroke="{RED}" stroke-width="5" '
        'stroke-linecap="round" fill="none"/>'
        f'<path d="{S_BODY}" fill="none" stroke="{body}" stroke-width="34" stroke-linecap="round"/>'
        f'<ellipse cx="184" cy="74" rx="26" ry="21" transform="rotate(-38 184 74)" fill="{body}"/>'
        f'<circle cx="188" cy="64" r="5.5" fill="{eye}"/>'
        f'<path d="M126 214v12c16 0 22 20 -2 24" stroke="{RED}" stroke-width="12" '
        'stroke-linecap="round" stroke-linejoin="round" fill="none"/>'
    )


def bubbles(back=INK, front=RED, glyph=PAPER):
    return (
        '<path d="M40 60a24 24 0 0 1 24 -24h96a24 24 0 0 1 24 24v60a24 24 0 0 1 -24 24h-60l-32 26v-26h-4'
        f'a24 24 0 0 1 -24 -24Z" fill="{back}"/>'
        f'<path d="M70 70l26 20l-26 20" stroke="{glyph}" stroke-width="14" stroke-linecap="round" '
        'stroke-linejoin="round" fill="none"/>'
        f'<path d="M110 112h34" stroke="{glyph}" stroke-width="14" stroke-linecap="round"/>'
        '<path d="M216 132a24 24 0 0 0 -24 -24h-72a24 24 0 0 0 -24 24v52a24 24 0 0 0 24 24h40l30 26v-26h2'
        f'a24 24 0 0 0 24 -24Z" fill="{front}" stroke="{PAPER}" stroke-width="8"/>'
        f'<rect x="148" y="146" width="16" height="44" rx="3" fill="{glyph}"/>'
        f'<circle cx="156" cy="130" r="9" fill="{glyph}"/>'
    )


def book(page=INK, dot=RED):
    lines = "".join(
        f'<path d="M{x0} {y}q{dx / 2} -6 {dx} -4" stroke="{STONE}" stroke-width="7" '
        'stroke-linecap="round" fill="none"/>'
        for x0, dx, y in (
            (52, 52, 116),
            (52, 52, 140),
            (52, 38, 164),
            (152, 52, 112),
            (152, 52, 136),
            (152, 38, 160),
        )
    )
    return (
        f'<path d="M122 92C98 78 66 74 34 82V200C66 192 98 194 122 210Z" fill="{page}"/>'
        f'<path d="M134 92C158 78 190 74 222 82V200C190 192 158 194 134 210Z" fill="{page}"/>'
        f'<circle cx="128" cy="56" r="16" fill="{dot}"/>' + lines
    )


def round_fresh():
    items = [
        (
            "A  Python logo, recoloured",
            fit_logo(logo_flat_two(RED, INK), pad=16),
            fit_logo(logo_flat_two(RED, PAPER), pad=16),
        ),
        ("B  ş-snake", rough_s_snake(), rough_s_snake(PAPER, INK)),
        ("C  Speech bubbles", bubbles(), bubbles(PAPER, RED, INK)),
        ("D  Open book İ", book(), book(PAPER)),
    ]
    return items, []


def logo_flat_two(top, bottom):
    return f'<path d="{TOP}" fill="{top}"/><path d="{BOTTOM}" fill="{bottom}"/>'


# --------------------------------------------------------------------------
# Round 6: A and B refined
# --------------------------------------------------------------------------

S_SEGMENTS = [
    ((70, 184), (96, 216), (178, 214), (178, 164)),
    ((178, 164), (178, 116), (78, 144), (78, 98)),
    ((78, 98), (78, 50), (150, 42), (180, 72)),
]
S_WIDTH = 36.0


def s_snake(body=INK, accent=RED, eye=PAPER):
    """ş drawn as one snake: tapered tail, steady body, oval head; the font's cedilla in red."""
    pts = []
    for k, (p0, p1, p2, p3) in enumerate(S_SEGMENTS):
        for i in range(60 + (k == len(S_SEGMENTS) - 1)):
            t = i / 60
            u = 1 - t
            pts.append(
                (
                    u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1],
                )
            )
    n = len(pts)

    def width(t):
        if t < 0.4:
            return 4 + (S_WIDTH - 4) * math.sin(t / 0.4 * math.pi / 2)
        if t > 0.9:
            return S_WIDTH - (t - 0.9) / 0.1 * 6
        return S_WIDTH

    left, right = [], []
    for i, (x, y) in enumerate(pts):
        (ax, ay), (bx, by) = pts[max(i - 1, 0)], pts[min(i + 1, n - 1)]
        length = math.hypot(bx - ax, by - ay) or 1
        nx, ny = -(by - ay) / length, (bx - ax) / length
        w = width(i / (n - 1)) / 2
        left.append((x + nx * w, y + ny * w))
        right.append((x - nx * w, y - ny * w))
    d = "M" + "L".join(f"{x:.2f} {y:.2f}" for x, y in left + right[::-1]) + "Z"
    (px, py), (hx, hy) = pts[-4], pts[-1]
    a = math.atan2(hy - py, hx - px)
    ux, uy = math.cos(a), math.sin(a)
    cx, cy = hx + ux * 8, hy + uy * 8
    head = (
        f'<ellipse cx="{cx:.2f}" cy="{cy:.2f}" rx="26" ry="20.5" '
        f'transform="rotate({math.degrees(a):.2f} {cx:.2f} {cy:.2f})" fill="{body}"/>'
    )
    ex, ey = cx + ux * 6 + uy * 8, cy + uy * 6 - ux * 8
    gx0, gy0, gx1, gy1 = glyph_bounds(b.BOLD, "cedilla")
    size = 150.0
    k = size / b.BOLD.upm
    bowl_bottom = max(y for _, y in pts[:60]) + S_WIDTH / 2
    base = bowl_bottom + 6 + gy1 * k
    content_bottom = base - gy0 * k
    ced = f'<path d="{b.BOLD.path(chr(0xB8), 128 - (gx1 - gx0) * k / 2 - gx0 * k, base, size)}" fill="{accent}"/>'
    inner = (
        f'<path d="{d}" fill="{body}"/>'
        + head
        + f'<circle cx="{ex:.2f}" cy="{ey:.2f}" r="5.5" fill="{eye}"/>'
        + ced
    )
    top_y = min(y for _, y in left + right) - 2
    sc = min(1.0, 224 / (content_bottom - top_y))
    cy_all = (top_y + content_bottom) / 2
    return f'<g transform="translate(128 128) scale({sc:.4f}) translate(-128 {-cy_all:.2f})">{inner}</g>'


def round_refined():
    a_light, a_dark = fit_logo(logo_flat_two(RED, INK)), fit_logo(logo_flat_two(RED, PAPER))
    items = [
        ("A  Python logo, recoloured", a_light, a_dark),
        ("B  ş-snake", s_snake(), s_snake(PAPER, RED, INK)),
    ]
    lockups = [
        lockup(a_light, INK, STONE, PAPER, tm=True),
        lockup(s_snake(), INK, STONE, PAPER),
        lockup(a_dark, PAPER, MIST, INK, tm=True),
        lockup(s_snake(PAPER, RED, INK), PAPER, MIST, INK),
    ]
    return items, lockups


# --------------------------------------------------------------------------
# Round 7: the recoloured Python logo with a touch
# --------------------------------------------------------------------------

BUBBLE = (
    "M56 24H200A32 32 0 0 1 232 56V168A32 32 0 0 1 200 200H120L72 240V200H56"
    "A32 32 0 0 1 24 168V56A32 32 0 0 1 56 24Z"
)


def round_touches():
    items = [
        (
            "Red disc",
            f'<circle cx="128" cy="128" r="120" fill="{RED}"/>' + logo_at(PAPER, PAPER, 128, 128, 150),
            None,
        ),
        (
            "Red tile, two-tone",
            f'<rect x="8" y="8" width="240" height="240" rx="56" fill="{RED}"/>'
            + logo_at(PAPER, INK, 128, 128, 168),
            None,
        ),
        (
            "Cedilla (Ç)",
            logo_at(RED, INK, 128, 112, 196) + cedilla(144, 214, 120, RED),
            logo_at(RED, PAPER, 128, 112, 196) + cedilla(144, 214, 120, RED),
        ),
        (
            "İ dot",
            f'<circle cx="128" cy="30" r="20" fill="{RED}"/>' + logo_at(INK, INK, 128, 148, 178),
            f'<circle cx="128" cy="30" r="20" fill="{RED}"/>' + logo_at(PAPER, PAPER, 128, 148, 178),
        ),
        (
            "On a page",
            f'<path d="{PAGE}" fill="{INK}"/><path d="{FOLD}" fill="{RED}"/>'
            + logo_at(PAPER, RED, 128, 142, 126),
            None,
        ),
        ("Speech bubble", f'<path d="{BUBBLE}" fill="{RED}"/>' + logo_at(PAPER, INK, 128, 112, 140), None),
    ]
    return items, []


# --------------------------------------------------------------------------
# Sheets and the storefront
# --------------------------------------------------------------------------

ROUNDS = [
    (
        "01-page-mark",
        "1. Page mark",
        "A document page, the > prompt and the dotted İ. Original artwork.",
        round_page_mark,
    ),
    (
        "02-page-snakes",
        "2. Page mark with a snake",
        "Three ways to add a single snake to the page.",
        round_page_snakes,
    ),
    (
        "03-python-logo-tulips",
        "3. Python logo, tulip interior",
        "Official shape, inset outline, whole tulips only.",
        lambda: patterned_logo(tulips),
    ),
    (
        "04-python-logo-letters",
        "4. Python logo, Turkish letters",
        "One line of çğıİöşü in each snake.",
        lambda: patterned_logo(letter_line),
    ),
    (
        "05-fresh-concepts",
        "5. Fresh concepts",
        "Recoloured logo, ş-snake, speech bubbles, open book.",
        round_fresh,
    ),
    ("06-refined-a-b", "6. Recoloured logo and ş-snake, refined", "With lockups.", round_refined),
    (
        "07-python-logo-touches",
        "7. Recoloured Python logo with a touch",
        "One extra element each; the shape is untouched.",
        round_touches,
    ),
]

BG = (255, 248, 236, 255)
INK_RGB = (31, 27, 46, 255)
STONE_RGB = (110, 106, 124, 255)
WIDTH = 1600


def png(svg: str, width: int) -> Image.Image:
    return Image.open(io.BytesIO(b.render_png(svg, width))).convert("RGBA")


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    name = "JetBrainsMono-Bold.ttf" if bold else "JetBrainsMono-Regular.ttf"
    return ImageFont.truetype(str(b.FONTS / name), size)


def sheet(title: str, note: str, items, lockups) -> Image.Image:
    tile, cols = 260, 4
    cell_w = (WIDTH - 40) // cols
    rows = (len(items) + cols - 1) // cols
    cell_h = 40 + tile + 130
    lock_imgs = [png(svg, (WIDTH - 60) // 2) for svg in lockups]
    lock_h = sum(im.height + 16 for im in lock_imgs[::2]) if lock_imgs else 0
    img = Image.new("RGBA", (WIDTH, 100 + rows * cell_h + lock_h + 20), BG)
    dr = ImageDraw.Draw(img)
    dr.text((20, 16), title, font=font(34, bold=True), fill=INK_RGB)
    dr.text((20, 62), note, font=font(20), fill=STONE_RGB)
    for i, (label, light, dark) in enumerate(items):
        x = 20 + (i % cols) * cell_w
        y = 100 + (i // cols) * cell_h
        dr.text((x, y), label, font=font(18, bold=True), fill=INK_RGB)
        doc = b.svg_doc(256, 256, light, label)
        img.alpha_composite(png(doc, tile), (x, y + 32))
        sx = x
        for s in (48, 32, 16):
            img.alpha_composite(png(doc, s), (sx, y + 32 + tile + 20 + 48 - s))
            sx += s + 16
        dark_doc = b.svg_doc(256, 256, dark if dark is not None else light, label, bg=INK)
        img.alpha_composite(png(dark_doc, 110), (x + tile - 110, y + 32 + tile + 10))
    y = 100 + rows * cell_h
    for i, im in enumerate(lock_imgs):
        img.alpha_composite(im, (20 + (i % 2) * ((WIDTH - 60) // 2 + 20), y))
        if i % 2 == 1 or i == len(lock_imgs) - 1:
            y += im.height + 16
    return img


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.png"):
        old.unlink()
    sheets = []
    for slug, title, note, build_round in ROUNDS:
        print(f"  {title}")
        items, lockups = build_round()
        img = sheet(title, note, items, lockups)
        img.convert("RGB").save(OUT / f"{slug}.png", optimize=True)
        sheets.append(img)

    header_h = 170
    total = header_h + sum(s.height + 24 for s in sheets) + 70
    store = Image.new("RGBA", (WIDTH, total), (255, 255, 255, 255))
    dr = ImageDraw.Draw(store)
    dr.text((20, 24), "python-docs-tr: logo explorations", font=font(48, bold=True), fill=INK_RGB)
    dr.text(
        (20, 94),
        "Everything tried so far. None of these is chosen yet.",
        font=font(24),
        fill=STONE_RGB,
    )
    y = header_h
    for s in sheets:
        store.alpha_composite(s, (0, y))
        y += s.height + 24
    dr.text(
        (20, y + 12),
        "The Python logo is a trademark of the Python Software Foundation. Rounds 3-7 are unapproved explorations.",
        font=font(18),
        fill=STONE_RGB,
    )
    store.convert("RGB").save(OUT / "storefront.png", optimize=True)
    print(f"  {(OUT / 'storefront.png').relative_to(b.ROOT)}")


if __name__ == "__main__":
    main()
