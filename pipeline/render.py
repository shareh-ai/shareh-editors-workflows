"""Pictures the round builds itself, in the house style: board states and on-screen text.

A timeline file cannot carry a filled-in motion graphics template, and the team's board is a picture
built up element by element. So the round draws each board state, and each banner or tag, as a
finished 1920x1080 picture: a board state is opaque and replaces the presenter; a banner or tag is
transparent everywhere but the text, and goes over the presenter or over full-screen B-roll. See the
shareh-house-style skill for every size, colour and place used here.

Positions are fractions of the frame: x 0 is the left edge, y 0 the top. A picture's `w` is its
width as a fraction of the frame width. Text sizes are font sizes in pixels on the 1920x1080 frame;
everything is drawn at that size and scaled to the timeline's own size afterwards (a 720p timeline
gets the same layout, two thirds the size).
"""

import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np

W, H = 1920, 1080
HOUSE = Path(__file__).resolve().parent.parent / ".claude" / "skills" / "shareh-house-style" / "assets"
BOARD_PLATE = HOUSE / "board" / "board-plate.png"
FONT = Path("C:/Windows/Fonts/segoeuib.ttf")          # until the team's font is in the library

# Measured on the six finished lessons (the skill's "On-screen text" and "The board").
BANNER_YELLOW = (0xFE, 0xDB, 0x2B)
TAG_YELLOW = (0xFA, 0xD4, 0x1A)
YELLOW = BANNER_YELLOW
INK = (0x12, 0x12, 0x18)                # text on yellow
EDGE = (0x1E, 0x22, 0x36)               # the dark outline and lower edge of a banner, the lower edge of a tag
TAG_BACK = (0x23, 0x9E, 0x86)           # the teal back of a tag, seen while it unfurls
CLIP_RING = (0xD8, 0xEC, 0xF4)          # the two-ring clip at a tag's top-left corner
ARROW_BLUE = (0x2A, 0x44, 0xD6)         # the hand-drawn arrow of a relation in a banner
WHITE = (0xF9, 0xF9, 0xFB)              # board body text, arrows and underlines
GOLD = (0xD9, 0xA0, 0x5A)               # V02's group label and callout
HEADING_GOLD = (0xFA, 0xCC, 0x6A)
HEADING_GREEN = (0x6A, 0xFB, 0x03)
HEADING_LIME = (0xE7, 0xFC, 0x01)
TERM = (0xFA, 0xB4, 0x52)               # branch terms and list lines: orange-gold
LIME = (0xE2, 0xF7, 0x0B)               # accent
GREEN = (0x18, 0xF1, 0x18)              # accent, key words, and the highlight ("ننور")
ORANGE = (0xF0, 0x8A, 0x24)             # V02's lines to the layers
BLUE = (0x4A, 0x6C, 0xE0)
RED = (0xE0, 0x2A, 0x2A)
BLACK = (0x10, 0x10, 0x10)
COLOURS = {"yellow": YELLOW, "white": WHITE, "gold": GOLD, "orange": ORANGE, "blue": BLUE, "green": GREEN,
           "red": RED, "black": BLACK, "lime": LIME, "term": TERM}
HEADING_COLOURS = {"green": HEADING_GREEN, "lime": HEADING_LIME, "gold": HEADING_GOLD}

BANNER_SIZE, BANNER_SIZE_TWO_LINES = 58, 50
BANNER_H = 150                          # one line; two lines up to 180 (the finals: 140-180 px)
BANNER_MIN_W, BANNER_MAX_W = 0.45, 0.57  # of the frame width, depending on the text
BANNER_BOTTOM = 0.905                   # bottom edge at 88-93 % of the frame height
BANNER_OUTLINE, BANNER_SHADOW = 3.0, 6

TAG_W, TAG_H = 484, 120                 # fixed, whatever the text (25.2 % x 11 % of the frame)
TAG_SIZE = 56
TAG_TOP = 0.778                         # all three slots at y 77.8-88.9 %
TAG_SLOTS = {"right": 0.688, "middle": 0.377, "left": 0.060}   # left edges; each slot 25.2 % wide
TAG_ORDER = ("right", "left", "middle")  # the first tag always right; the second left (V01, V06) or middle (V04)
TAG_MX, TAG_MY = 10, 14                 # margin round a tag's body in its picture: the clip, the lower edge

HEADING_SIZE, TERM_SIZE, BODY_SIZE = 64, 52, 44


# ------------------------------------------------------------------ reading and writing pictures

def _ffmpeg(args: list[str], data: bytes | None = None) -> bytes:
    done = subprocess.run(["ffmpeg", "-v", "error", "-y", *args], input=data, capture_output=True)
    if done.returncode != 0:
        raise ValueError(done.stderr.decode("utf-8", "replace").strip() or "ffmpeg failed")
    return done.stdout


def read_picture(path: Path, width: int | None = None) -> np.ndarray:
    """A picture as float RGBA (0..1), optionally scaled to a width in pixels."""
    path = Path(path)
    if not path.is_file():
        raise ValueError(f"no picture at {path}")
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=width,height", "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    try:
        w0, h0 = (int(v) for v in probe.stdout.strip().split(",")[:2])
    except ValueError:
        raise ValueError(f"cannot read {path.name} as a picture") from None
    if width:
        w, h = int(width), max(1, round(h0 * width / w0))
    else:
        w, h = w0, h0
    raw = _ffmpeg(["-i", str(path), "-frames:v", "1", "-vf", f"scale={w}:{h}:flags=lanczos", "-f", "rawvideo",
                   "-pix_fmt", "rgba", "-"])
    return np.frombuffer(raw, np.uint8).reshape(h, w, 4).astype(np.float32) / 255


def write_picture(canvas: np.ndarray, path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (np.clip(canvas, 0, 1) * 255 + 0.5).astype(np.uint8).tobytes()
    _ffmpeg(["-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{canvas.shape[1]}x{canvas.shape[0]}", "-i", "-",
             "-frames:v", "1", str(path)], data)
    return path


_cache: dict = {}


def picture_at_width(path, width: int) -> np.ndarray:
    key = ("pic", str(path), width)
    if key not in _cache:
        _cache[key] = read_picture(Path(path), width)
    return _cache[key]


def plate() -> np.ndarray:
    """The empty house board, opaque, at 1920x1080."""
    if "plate" not in _cache:
        picture = read_picture(BOARD_PLATE, W)[:H]
        if picture.shape[0] < H:
            picture = np.vstack([picture, np.zeros((H - picture.shape[0], W, 4), np.float32)])
        picture[..., 3] = 1.0
        _cache["plate"] = picture
    return _cache["plate"]


# ------------------------------------------------------------------ drawing

def blank() -> np.ndarray:
    return np.zeros((H, W, 4), np.float32)


def paste(canvas: np.ndarray, picture: np.ndarray, left: int, top: int) -> None:
    """Lay a picture over the canvas, respecting both alphas."""
    h, w = picture.shape[:2]
    ch, cw = canvas.shape[:2]
    x0, y0, x1, y1 = max(left, 0), max(top, 0), min(left + w, cw), min(top + h, ch)
    if x1 <= x0 or y1 <= y0:
        return
    src = picture[y0 - top:y1 - top, x0 - left:x1 - left]
    dst = canvas[y0:y1, x0:x1]
    a = src[..., 3:4]
    out_a = a + dst[..., 3:4] * (1 - a)
    rgb = (src[..., :3] * a + dst[..., :3] * dst[..., 3:4] * (1 - a)) / np.maximum(out_a, 1e-6)
    dst[..., :3], dst[..., 3:4] = rgb, out_a


def _over(out: np.ndarray, colour, alpha: np.ndarray) -> None:
    """Paint a flat colour (0-255 triple, or an HxWx3 array 0..1) over `out` with this alpha."""
    rgb = np.array(colour, np.float32) / 255 if not isinstance(colour, np.ndarray) else colour
    a = alpha[..., None]
    out_a = a + out[..., 3:4] * (1 - a)
    out[..., :3] = (rgb * a + out[..., :3] * out[..., 3:4] * (1 - a)) / np.maximum(out_a, 1e-6)
    out[..., 3:4] = out_a


def _text_canvas(text: str, size: int, colour, font: Path = FONT) -> np.ndarray:
    """Text on a transparent canvas, placed by the font's line metrics: two pieces drawn at one size
    share a baseline, so a line can be put together from pieces of different colours."""
    if not text.strip():
        raise ValueError("empty text")
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "t.txt"
        # Arabic text is a right-to-left paragraph: marks at both ends keep trailing punctuation
        # (a colon, a question mark) at the left end, where it belongs.
        if any("؀" <= ch <= "ۿ" for ch in text):
            text = "‏" + text + "‏"
        source.write_text(text, encoding="utf-8")
        width = max(200, int(size * (len(text) + 4) * 0.75))
        height = int(size * 2.2)
        fontfile = str(font).replace("\\", "/").replace(":", "\\:")
        textfile = str(source).replace("\\", "/").replace(":", "\\:")
        r, g, b = colour
        raw = _ffmpeg(["-f", "lavfi", "-i", f"color=c=black@0.0:s={width}x{height},format=rgba",
                       "-vf", f"drawtext=fontfile='{fontfile}':textfile='{textfile}':fontsize={size}:"
                              f"fontcolor=0x{r:02X}{g:02X}{b:02X}:x=(w-tw)/2:y={int(size * 0.45)}:y_align=font:"
                              f"text_shaping=1",
                       "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgba", "-"])
    return np.frombuffer(raw, np.uint8).reshape(height, width, 4).astype(np.float32) / 255


def _crop(picture: np.ndarray, pad: int, x: bool = True, y: bool = True) -> np.ndarray:
    ys, xs = np.nonzero(picture[..., 3] > 0.02)
    if not len(xs):
        raise ValueError("the font drew nothing")
    top, bottom = (max(ys.min() - pad, 0), ys.max() + pad + 1) if y else (0, picture.shape[0])
    left, right = (max(xs.min() - pad, 0), xs.max() + pad + 1) if x else (0, picture.shape[1])
    return picture[top:bottom, left:right].copy()


def text_picture(text: str, size: int, colour=WHITE, font: Path = FONT) -> np.ndarray:
    """Text alone on a transparent background, cropped to its ink. Arabic is shaped and runs right to left."""
    key = ("text", text, size, tuple(colour), str(font))
    if key not in _cache:
        try:
            _cache[key] = _crop(_text_canvas(text, size, colour, font), max(2, size // 12))
        except ValueError as error:
            if "drew nothing" in str(error):
                raise ValueError(f"the font drew nothing for {text!r}") from None
            raise
    return _cache[key]


def _split_keys(line: str, keys: list[str]) -> list[tuple[str, bool]]:
    """A line cut into pieces, each marked True where it is one of the key words."""
    keys = sorted((k for k in keys if k and k.strip()), key=len, reverse=True)
    pieces, rest = [], line
    while rest:
        found = min(((rest.find(k), -len(k), k) for k in keys if rest.find(k) >= 0), default=None)
        if found is None:
            pieces.append((rest, False))
            break
        at, _, k = found
        if at:
            pieces.append((rest[:at], False))
        pieces.append((k, True))
        rest = rest[at + len(k):]
    return [(p.strip(), is_key) for p, is_key in pieces if p.strip()]


def _hconcat_rtl(pictures: list[np.ndarray], gap: int) -> np.ndarray:
    """Pictures side by side, the first at the right (a right-to-left line), centred on one line."""
    height = max(p.shape[0] for p in pictures)
    width = sum(p.shape[1] for p in pictures) + gap * (len(pictures) - 1)
    out = np.zeros((height, width, 4), np.float32)
    right = width
    for p in pictures:
        paste(out, p, right - p.shape[1], (height - p.shape[0]) // 2)
        right -= p.shape[1] + gap
    return out


def _vstack(pictures: list[np.ndarray], gap: int, align: str = "center") -> np.ndarray:
    width = max(p.shape[1] for p in pictures)
    out = np.zeros((sum(p.shape[0] for p in pictures) + gap * (len(pictures) - 1), width, 4), np.float32)
    top = 0
    for p in pictures:
        left = {"center": (width - p.shape[1]) // 2, "right": width - p.shape[1], "left": 0}[align]
        paste(out, p, left, top)
        top += p.shape[0] + gap
    return out


def rich_line(pieces: list[tuple[str, tuple]], size: int) -> np.ndarray:
    """One line of text whose pieces have their own colours (key words in green), on one baseline."""
    if len(pieces) == 1:
        return text_picture(pieces[0][0], size, pieces[0][1])
    parts = [_crop(_text_canvas(text, size, colour), 0, y=False) for text, colour in pieces]
    return _crop(_hconcat_rtl(parts, round(size * 0.28)), max(2, size // 12))


def rounded_box(w: int, h: int, radius: int, fill=None, outline=None, thickness: int = 4) -> np.ndarray:
    """A rounded rectangle, filled and/or outlined, antialiased."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32) + 0.5
    r = min(radius, w / 2, h / 2)
    dx = np.maximum(np.maximum(r - xx, xx - (w - r)), 0)
    dy = np.maximum(np.maximum(r - yy, yy - (h - r)), 0)
    dist = np.sqrt(dx * dx + dy * dy) - r                  # < 0 inside, measured from the edge
    inside = np.clip(0.5 - dist, 0, 1)
    out = np.zeros((h, w, 4), np.float32)
    if fill is not None:
        _over(out, fill, inside)
    if outline is not None:
        _over(out, outline, np.clip(0.5 - np.abs(dist + thickness / 2) + thickness / 2, 0, 1) * inside)
    return out


def _segment(canvas: np.ndarray, x0: float, y0: float, x1: float, y1: float, colour, thickness: float,
             dashed: bool = False) -> None:
    """A straight line between two pixel positions on any canvas, antialiased."""
    ch, cw = canvas.shape[:2]
    left, right = int(min(x0, x1) - thickness - 2), int(max(x0, x1) + thickness + 3)
    top, bottom = int(min(y0, y1) - thickness - 2), int(max(y0, y1) + thickness + 3)
    left, top, right, bottom = max(left, 0), max(top, 0), min(right, cw), min(bottom, ch)
    if right <= left or bottom <= top:
        return
    yy, xx = np.mgrid[top:bottom, left:right].astype(np.float32) + 0.5
    vx, vy = x1 - x0, y1 - y0
    length2 = max(vx * vx + vy * vy, 1e-6)
    t = np.clip(((xx - x0) * vx + (yy - y0) * vy) / length2, 0, 1)
    dist = np.hypot(xx - (x0 + t * vx), yy - (y0 + t * vy))
    alpha = np.clip(thickness / 2 + 0.5 - dist, 0, 1)
    if dashed:
        alpha *= ((t * np.sqrt(length2)) // 14 % 2 == 0)
    _over(canvas[top:bottom, left:right], colour, alpha)


def draw_line(canvas: np.ndarray, start: tuple[float, float], end: tuple[float, float], colour, thickness: int = 3,
              dashed: bool = False) -> None:
    """A straight line between two frame positions (fractions), antialiased."""
    _segment(canvas, start[0] * W, start[1] * H, end[0] * W, end[1] * H, colour, thickness, dashed)


def _curve(points: list, n: int = 48) -> np.ndarray:
    """A smooth curve through 2-4 pixel points (a Bezier curve; the inner points pull it)."""
    p = np.array(points, np.float64)
    t = np.linspace(0, 1, n)[:, None]
    if len(p) == 2:
        return p[0] + (p[1] - p[0]) * t
    if len(p) == 3:
        return (1 - t) ** 2 * p[0] + 2 * (1 - t) * t * p[1] + t ** 2 * p[2]
    return (1 - t) ** 3 * p[0] + 3 * (1 - t) ** 2 * t * p[1] + 3 * (1 - t) * t ** 2 * p[2] + t ** 3 * p[3]


def _polyline(canvas: np.ndarray, pts: np.ndarray, colour, thickness: float, taper: bool = True) -> None:
    n = len(pts)
    for i in range(n - 1):
        f = (i + 0.5) / (n - 1)
        width = thickness * (0.45 + 0.55 * np.sin(np.pi * f)) if taper else thickness
        _segment(canvas, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], colour, max(width, 1.2))


def _arrow_head(canvas: np.ndarray, pts: np.ndarray, colour, thickness: float, length: float = 22) -> None:
    tip = pts[-1]
    back = pts[max(0, len(pts) - 6)]
    d = tip - back
    d = d / max(np.hypot(*d), 1e-6)
    for turn in (0.5, -0.5):                                   # two strokes about 29 degrees off the line
        c, s = np.cos(turn), np.sin(turn)
        wing = tip - length * np.array([d[0] * c - d[1] * s, d[0] * s + d[1] * c])
        _segment(canvas, tip[0], tip[1], wing[0], wing[1], colour, thickness * 0.9)


def stroke_points(stroke: dict) -> np.ndarray:
    """The pixel path of a hand-drawn stroke (an underline, an arrow, a circle round a word)."""
    if stroke.get("kind") == "circle":
        cx, cy = stroke["centre"][0] * W, stroke["centre"][1] * H
        rx, ry = stroke.get("rx", 0.06) * W, stroke.get("ry", 0.05) * H
        around = stroke.get("around")
        if isinstance(around, dict) and around.get("text"):
            ink = text_picture(around["text"], around.get("size", TERM_SIZE))
            rx, ry = ink.shape[1] / 2 + 26, ink.shape[0] / 2 + 14
        a = np.radians(np.linspace(200, 515, 72))              # not quite closed, as a hand draws it
        grow = np.linspace(0.94, 1.07, len(a))
        return np.stack([cx + rx * grow * np.cos(a), cy - ry * grow * np.sin(a)], axis=1)
    return _curve([(x * W, y * H) for x, y in stroke["points"]])


def draw_stroke(canvas: np.ndarray, stroke: dict) -> None:
    """A white hand-drawn stroke: thin, tapering at its ends, doubled for an underline, with an arrow head."""
    colour = COLOURS.get(stroke.get("colour", "white"), WHITE)
    thickness = stroke.get("thickness", 3.5)
    pts = stroke_points(stroke)
    _polyline(canvas, pts, colour, thickness)
    if stroke.get("double"):                                    # a second, shorter pass just under the first
        n = len(pts)
        second = pts[n // 10: n - n // 14] + np.array([0.0, thickness + 3.5])
        _polyline(canvas, second, colour, thickness * 0.8)
    if stroke.get("head"):
        _arrow_head(canvas, pts, colour, thickness)


def place_at(canvas: np.ndarray, picture: np.ndarray, x: float, y: float, anchor: str = "center") -> tuple[int, int, int, int]:
    """Put a picture with its anchor at frame position (x, y). Returns its box in pixels."""
    left, top = anchored(picture, x, y, anchor)
    h, w = picture.shape[:2]
    paste(canvas, picture, round(left), round(top))
    return round(left), round(top), round(left) + w, round(top) + h


def anchored(picture: np.ndarray, x: float, y: float, anchor: str = "center") -> tuple[float, float]:
    h, w = picture.shape[:2]
    cx, cy = x * W, y * H
    left = {"center": cx - w / 2, "left": cx, "right": cx - w}[anchor]
    return left, cy - h / 2


# ------------------------------------------------------------------ shapes for banners and tags

def stadium_dist(xx, yy, cx, cy, w, h):
    """Signed distance to a pill (negative inside)."""
    r = min(w, h) / 2
    dx = np.maximum(np.abs(xx - cx) - (w / 2 - r), 0)
    dy = np.maximum(np.abs(yy - cy) - (h / 2 - r), 0)
    return np.hypot(dx, dy) - r


def ellipse_dist(xx, yy, cx, cy, a, b):
    k = np.sqrt(((xx - cx) / a) ** 2 + ((yy - cy) / b) ** 2)
    return (k - 1) * min(a, b)


def leaf_dist(xx, yy, cx, cy, length, width, angle):
    """A leaf (a lens, pointed at both ends) of this length and width, turned by angle (radians)."""
    c, s = np.cos(angle), np.sin(angle)
    u = (xx - cx) * c + (yy - cy) * s
    v = -(xx - cx) * s + (yy - cy) * c
    half = width / 2 * np.clip(1 - (2 * u / length) ** 2, 0, 1)
    return np.maximum(np.abs(v) - half, np.abs(u) - length / 2)


def styled_shape(dist: np.ndarray, dist_lower: np.ndarray, fill=BANNER_YELLOW,
                 outline: float = BANNER_OUTLINE) -> np.ndarray:
    """A yellow shape the house way: a dark lower edge under it, the fill, a thin dark outline."""
    out = np.zeros(dist.shape + (4,), np.float32)
    _over(out, EDGE, np.clip(0.5 - dist_lower, 0, 1) * 0.92)
    inside = np.clip(0.5 - dist, 0, 1)
    _over(out, fill, inside)
    if outline:
        _over(out, EDGE, np.clip(0.5 - np.abs(dist + outline / 2) + outline / 2, 0, 1) * inside)
    return out


def hand_arrow(length: int, left: bool, colour=ARROW_BLUE, thickness: float = 4.0) -> np.ndarray:
    """The thin hand-drawn arrow between the two parts of a relation in a banner."""
    h = 44
    out = np.zeros((h, length + 8, 4), np.float32)
    x0, x1 = (length + 4, 4) if left else (4, length + 4)
    pts = _curve([(x0, h / 2 + 2), ((x0 + x1) / 2, h / 2 - 3), (x1, h / 2)])
    _polyline(out, pts, colour, thickness, taper=False)
    _arrow_head(out, pts, colour, thickness, length=18)
    return out


# ------------------------------------------------------------------ the banner

def banner_content(text: str, size: int | None = None) -> np.ndarray:
    """The banner's text: black bold Arabic, one or two lines, a blue hand-drawn arrow for each ← or →."""
    lines = [line.strip() for line in str(text).split("\n") if line.strip()]
    if not lines:
        raise ValueError("empty text")
    size = size or (BANNER_SIZE if len(lines) == 1 else BANNER_SIZE_TWO_LINES)
    rows = []
    for line in lines:
        parts = [p.strip() for p in re.split(r"([←→])", line) if p.strip()]
        pictures = []
        for part in parts:
            if part in "←→":
                pictures.append(hand_arrow(round(size * 3.4), part == "←"))
            else:
                pictures.append(text_picture(part, size, INK))
        rows.append(_hconcat_rtl(pictures, round(size * 0.35)) if len(pictures) > 1 else pictures[0])
    return _vstack(rows, round(size * 0.12))


def banner_layout(text: str, size: int | None = None) -> tuple[np.ndarray, int, int]:
    """The banner's text and its pill's size: 45-57 % of the frame wide, 150-180 px tall. A text too
    long for the widest pill is drawn smaller."""
    two = "\n" in str(text).strip()
    size = size or (BANNER_SIZE_TWO_LINES if two else BANNER_SIZE)
    while True:
        content = banner_content(text, size)
        h = BANNER_H if not two else int(min(max(content.shape[0] + 40, BANNER_H), 180))
        if content.shape[1] + h * 0.8 <= BANNER_MAX_W * W or size <= 30:
            break
        size -= 4
    w = int(min(max(content.shape[1] + h * 0.8, BANNER_MIN_W * W), BANNER_MAX_W * W))
    return content, w, h


BANNER_M = 4      # margin round the pill in the banner's picture


def banner_box(w: int, h: int) -> np.ndarray:
    """The yellow pill alone, with its outline and dark lower edge, in a picture BANNER_M px larger."""
    pw, ph = w + 2 * BANNER_M, h + 2 * BANNER_M + BANNER_SHADOW
    yy, xx = np.mgrid[0:ph, 0:pw].astype(np.float32) + 0.5
    cx, cy = BANNER_M + w / 2, BANNER_M + h / 2
    return styled_shape(stadium_dist(xx, yy, cx, cy, w, h), stadium_dist(xx, yy - BANNER_SHADOW, cx, cy, w, h))


def banner(text: str, size: int | None = None) -> np.ndarray:
    """The yellow banner (a pill, fill #FEDB2B) with black bold text."""
    content, w, h = banner_layout(text, size)
    box = banner_box(w, h)
    paste(box, content, BANNER_M + (w - content.shape[1]) // 2, BANNER_M + (h - content.shape[0]) // 2)
    return box


# ------------------------------------------------------------------ the tag

def _quad_dist(xx, yy, corners) -> np.ndarray:
    """Signed distance to a convex four-sided shape given clockwise (on screen) corners."""
    d = np.full(xx.shape, -1e9, np.float32)
    for (ax, ay), (bx, by) in zip(corners, corners[1:] + corners[:1]):
        ex, ey = bx - ax, by - ay
        n = np.hypot(ex, ey)
        nx, ny = ey / n, -ex / n                            # outward for clockwise corners, y down
        d = np.maximum(d, (xx - ax) * nx + (yy - ay) * ny)
    return d


def tag(text: str, size: int | None = None) -> np.ndarray:
    """The yellow tag: always 484x120 px on the 1080 frame, fill #FAD41A, a slight hand-cut edge, black
    bold text, a two-ring clip at its top-left corner and a darker lower right edge. No outline.
    The body sits TAG_MX, TAG_MY px inside the returned picture."""
    size = size or TAG_SIZE
    ink = text_picture(text, size, INK)
    while ink.shape[1] > TAG_W - 56 and size > 28:
        size -= 4
        ink = text_picture(text, size, INK)
    pw, ph = TAG_W + 2 * TAG_MX, TAG_H + 2 * TAG_MY
    yy, xx = np.mgrid[0:ph, 0:pw].astype(np.float32) + 0.5
    x0, y0, x1, y1 = TAG_MX, TAG_MY, TAG_MX + TAG_W, TAG_MY + TAG_H
    corners = [(x0 + 3, y0), (x1, y0 + 2), (x1 - 1, y1), (x0, y1 - 3)]       # cut by hand, not quite square
    out = np.zeros((ph, pw, 4), np.float32)
    lower = [(x + 4, y + 5) for x, y in corners]
    _over(out, EDGE, np.clip(0.5 - _quad_dist(xx, yy, lower), 0, 1) * 0.85)
    shade = 1.05 - 0.09 * np.clip((yy - y0) / TAG_H, 0, 1)                  # a touch lighter at the top
    fill = np.clip(np.array(TAG_YELLOW, np.float32) / 255 * shade[..., None], 0, 1)
    _over(out, fill, np.clip(0.5 - _quad_dist(xx, yy, corners), 0, 1))
    for cx in (x0 + 12, x0 + 30):                                            # the clip's two rings
        ring = np.hypot(xx - cx, yy - (y0 + 1)) - 8
        _over(out, CLIP_RING, np.clip(0.5 - ring, 0, 1))
        _over(out, EDGE, np.clip(1.25 + 0.5 - np.abs(ring + 1.25), 0, 1))
    paste(out, ink, x0 + (TAG_W - ink.shape[1]) // 2, y0 + (TAG_H - ink.shape[0]) // 2 + 2)
    return out


def tag_slot(index: int, order=None) -> tuple[int, int]:
    """The left and top, in pixels, of the body of the index-th tag of a run (0: the right slot)."""
    order = list(order or TAG_ORDER)
    if index >= len(order):
        raise ValueError("a run holds at most three tags, one per slot")
    return round(TAG_SLOTS[order[index]] * W), round(TAG_TOP * H)


# ------------------------------------------------------------------ board text

def heading(text: str, size: int = HEADING_SIZE, colour=HEADING_GOLD, underline: bool = True) -> np.ndarray:
    """A heading, gold by default, with a white hand-drawn underline under it unless told not to."""
    ink = text_picture(text, size, colour)
    if not underline:
        return ink
    w, h = ink.shape[1] + size, ink.shape[0] + size // 2 + 12
    out = np.zeros((h, w, 4), np.float32)
    paste(out, ink, (w - ink.shape[1]) // 2, 0)
    y = ink.shape[0] + 6
    stroke = _curve([(w * 0.08, y + 2), (w * 0.5, y + 9), (w * 0.92, y - 1)])
    _polyline(out, stroke, WHITE, 3.5)
    _polyline(out, stroke[5:-4] + np.array([0.0, 7.0]), WHITE, 2.8)
    return out


def gold_box(lines: list[str], size: int = 48) -> np.ndarray:
    """Gold text in a rounded gold outline: a group label or a callout."""
    inks = [text_picture(line, size, GOLD) for line in lines]
    w = max(i.shape[1] for i in inks) + size
    gap = size // 4
    h = sum(i.shape[0] for i in inks) + gap * (len(inks) - 1) + size // 2 + 8
    box = rounded_box(w, h, size // 2, outline=GOLD, thickness=4)
    top = (h - (sum(i.shape[0] for i in inks) + gap * (len(inks) - 1))) // 2
    for ink in inks:
        paste(box, ink, (w - ink.shape[1]) // 2, top)
        top += ink.shape[0] + gap
    return box


def _colour(name, default):
    if isinstance(name, (list, tuple)) and len(name) == 3:
        return tuple(name)
    return COLOURS.get(name, default)


def rich_text(spec: dict) -> np.ndarray:
    """Board text in one or more lines: each line in its colour, key words in their own (green by default)."""
    text = spec.get("text", "")
    lines = text.split("\n") if isinstance(text, str) else list(text)
    size = spec.get("size") or BODY_SIZE
    base = _colour(spec.get("colour"), WHITE)
    key_colour = _colour(spec.get("key_colour"), GREEN)
    line_colours = spec.get("line_colours") or []
    keys = spec.get("keys") or []
    rows = []
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        colour = _colour(line_colours[i], base) if i < len(line_colours) else base
        rows.append(rich_line([(t, key_colour if k else colour) for t, k in _split_keys(line, keys)], size))
    if not rows:
        raise ValueError("empty text")
    return rows[0] if len(rows) == 1 else _vstack(rows, round(size * 0.3), spec.get("align", "center"))


def text_element(spec: dict) -> np.ndarray:
    """One text element from its spec: {"style": ..., "text": ..., "size"?}."""
    style, text = spec.get("style", "label"), spec.get("text", "")
    lines = text.split("\n") if isinstance(text, str) else list(text)
    size = spec.get("size")
    if style == "banner":
        return banner(text, size)
    if style == "tag":
        return tag(text, size)
    if style == "box":
        return gold_box(lines, size or 60)
    if style == "heading":
        return heading(text, size or HEADING_SIZE, HEADING_COLOURS.get(spec.get("colour", "gold"), HEADING_GOLD),
                       spec.get("underline", True))
    if style == "rich":
        return rich_text(spec)
    colour = COLOURS.get(spec.get("colour", "gold" if style == "gold" else "white"), WHITE)
    if len(lines) == 1:
        return text_picture(lines[0], size or 56, colour)
    inks = [text_picture(line, size or 52, COLOURS.get(c, WHITE))
            for line, c in zip(lines, spec.get("colours", ["gold"] + ["white"] * (len(lines) - 1)))]
    return _vstack(inks, (size or 52) // 4)


# ------------------------------------------------------------------ board layouts

TREE_XS = {2: (0.70, 0.31), 3: (0.755, 0.505, 0.255)}     # the first branch at the right
LAYOUTS = ("tree", "definition", "list")


def expand_layout(spec: dict) -> dict:
    """A board described as a layout (a tree, a definition, a list: see the skill's "Text boards") turned
    into the plain pictures, texts and strokes it is drawn from. A state lists what is up so far; the
    places do not depend on what comes later (a tree's places come from its "slots"), so the elements
    stay put from one state to the next."""
    layout = spec.get("layout")
    if not layout:
        return spec
    out = {k: v for k, v in spec.items() if k not in ("layout", "heading", "heading_colour", "branches", "slots",
                                                       "lines", "keys", "key_colour", "relation", "items")}
    pictures, texts, strokes = list(out.get("pictures", [])), list(out.get("texts", [])), list(out.get("strokes", []))
    colour = spec.get("heading_colour", "green" if layout != "definition" else "lime")
    title = spec.get("heading")
    if layout == "list":
        if title:
            texts.append({"style": "heading", "text": title, "colour": colour, "underline": False,
                          "x": 0.86, "y": 0.215, "anchor": "right"})
            strokes.append({"kind": "line", "points": [[0.865, 0.300], [0.60, 0.312], [0.34, 0.297]], "double": True})
        for i, item in enumerate(spec.get("items", [])):
            texts.append({"style": "rich", "text": item, "colour": "term", "keys": spec.get("keys", []),
                          "key_colour": spec.get("key_colour", "lime"), "size": BODY_SIZE,
                          "x": 0.855, "y": 0.385 + i * 0.088, "anchor": "right"})
    else:
        if title:
            texts.append({"style": "heading", "text": title, "colour": colour, "underline": False,
                          "x": 0.5, "y": 0.215})
            span = (0.345, 0.655) if layout == "tree" else (0.37, 0.63)
            strokes.append({"kind": "line", "points": [[span[0], 0.303], [0.5, 0.318], [span[1], 0.298]],
                            "double": True})
    if layout == "tree":
        branches = spec.get("branches", [])
        slots = int(spec.get("slots") or max(2, min(3, len(branches))))
        for i, branch in enumerate(branches[:slots]):
            x = TREE_XS[slots][i]
            if abs(x - 0.5) < 0.02:
                points = [[x, 0.322], [x, 0.43]]
            else:
                side = 1 if x > 0.5 else -1
                start = 0.5 + side * (0.15 if slots == 3 else 0.13)
                points = [[start, 0.305], [x - side * 0.005, 0.31], [x, 0.43]]
            strokes.append({"kind": "arrow", "points": points, "head": True, "thickness": 3})
            lines = [line for line in str(branch.get("text", "")).split("\n") if line.strip()]
            term = branch.get("colour", "term")
            if branch.get("keys"):
                text = {"style": "rich", "colour": "white", "keys": branch["keys"], "key_colour": term}
            else:                                               # the term in colour, the line under it white
                text = {"style": "rich", "colour": "white",
                        "line_colours": branch.get("line_colours") or [term] + ["white"] * (len(lines) - 1)}
            texts.append({**text, "text": "\n".join(lines), "size": TERM_SIZE if len(lines) == 1 else BODY_SIZE + 2,
                          "x": x, "y": 0.47 + 0.036 * len(lines)})
            if branch.get("picture"):
                pictures.append({"asset_id": branch["picture"], "path": branch.get("path"),
                                 "x": x, "y": 0.70, "w": branch.get("picture_w", 0.17)})
    if layout == "definition":
        lines = spec.get("lines", [])
        for i, line in enumerate(lines):
            texts.append({"style": "rich", "text": line, "colour": "white", "keys": spec.get("keys", []),
                          "key_colour": spec.get("key_colour", "green"), "size": BODY_SIZE,
                          "x": 0.5, "y": 0.42 + i * 0.105})
        relation = spec.get("relation")
        if isinstance(relation, dict):
            y = 0.42 + max(len(lines), 2) * 0.105 + 0.05
            if relation.get("from"):
                texts.append({"style": "rich", "text": relation["from"], "colour": "term", "size": 60,
                              "x": 0.67, "y": y})
            if relation.get("to"):
                strokes.append({"kind": "arrow", "points": [[0.50, y + 0.004], [0.42, y + 0.012], [0.34, y + 0.002]],
                                "head": True, "thickness": 3})
                texts.append({"style": "rich", "text": relation["to"], "colour": "lime", "size": 60,
                              "x": 0.245, "y": y})
                if relation.get("circle"):
                    strokes.append({"kind": "circle", "centre": [0.245, y], "around": {"text": relation["to"], "size": 60},
                                    "thickness": 3})
    out["pictures"], out["texts"], out["strokes"] = pictures, texts, strokes
    return out


# ------------------------------------------------------------------ a board state and a title as layers

def _cropped(layer: np.ndarray) -> tuple[np.ndarray, int, int]:
    ys, xs = np.nonzero(layer[..., 3] > 0.003)
    if not len(xs):
        return layer[:1, :1] * 0, 0, 0
    return layer[ys.min():ys.max() + 1, xs.min():xs.max() + 1].copy(), int(xs.min()), int(ys.min())


def board_layers(spec: dict, find_asset=lambda asset_id: asset_id) -> list[dict]:
    """Every element of a board state as its own layer: {key, rgba, left, top, meta}. Keys follow an
    element from one state to the next; meta says how a new one arrives (see pipeline.motion)."""
    spec = expand_layout(spec)
    layers: list[dict] = []

    def add(key, rgba, left, top, **meta):
        layers.append({"key": key, "rgba": rgba, "left": left, "top": top, "meta": meta})

    beam = spec.get("beam")
    if beam:                                                    # a soft pale beam from the globe to the section
        layer = blank()
        for k in range(18):
            draw_line(layer, beam["from"], beam["to"], (235, 235, 245), thickness=6 + k * 5)
        layer[..., 3] *= 0.4
        rgba, left, top = _cropped(layer)
        add(("beam",), rgba, left, top, fade=True)
    seen: dict = {}
    for item in spec.get("pictures", []):
        path = item.get("path") or find_asset(item["asset_id"])
        picture = picture_at_width(path, max(8, round(item.get("w", 0.15) * W))).copy()
        if item.get("tint") in COLOURS:                         # a highlight: the part glows in that colour
            colour = np.array(COLOURS[item["tint"]], np.float32) / 255
            picture[..., :3] = picture[..., :3] * 0.35 + colour * 0.65
        if item.get("dim"):
            picture[..., 3] *= 1 - float(item["dim"])
        if item.get("frame") in COLOURS:                        # frame what shows, not the transparent margin
            ys, xs = np.nonzero(picture[..., 3] > 0.05)
            if len(xs):
                picture = picture[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        base = (item["asset_id"], item.get("tint") or "")
        seen[base] = seen.get(base, 0) + 1
        left, top = anchored(picture, item.get("x", 0.5), item.get("y", 0.5))
        add(("pic", *base, seen[base]), picture, left, top, grow=True)
        if item.get("frame") in COLOURS:                        # a rounded frame around the picture (the map)
            h, w = picture.shape[:2]
            pad = 14
            ring = rounded_box(w + 2 * pad, h + 2 * pad, 36, outline=COLOURS[item["frame"]], thickness=6)
            add(("frame",) + base + (seen[base],), ring, left - pad, top - pad, grow=True)
    for box in spec.get("boxes", []):                           # a rounded outline grouping labels
        x0, y0, x1, y1 = (round(box[k] * (W if k[0] == "x" else H)) for k in ("x0", "y0", "x1", "y1"))
        if x1 > x0 and y1 > y0:
            ring = rounded_box(x1 - x0, y1 - y0, box.get("radius", 24),
                               outline=COLOURS.get(box.get("colour", "gold"), GOLD), thickness=box.get("thickness", 5))
            add(("box", x0, y0, x1, y1), ring, x0, y0, grow=True)
    for line in spec.get("lines", []):
        layer = blank()
        draw_line(layer, tuple(line["from"]), tuple(line["to"]), COLOURS.get(line.get("colour", "orange"), ORANGE),
                  thickness=line.get("thickness", 3), dashed=line.get("dashed", False))
        rgba, left, top = _cropped(layer)
        key = ("line", *(round(v, 3) for v in (*line["from"], *line["to"])), line.get("colour", "orange"))
        add(key, rgba, left, top, draw=((line["from"][0] * W, line["from"][1] * H), (line["to"][0] * W, line["to"][1] * H)))
    for stroke in spec.get("strokes", []):
        layer = blank()
        draw_stroke(layer, stroke)
        rgba, left, top = _cropped(layer)
        pts = stroke_points(stroke)
        key = ("stroke", stroke.get("kind", "line"), *(round(float(v)) for v in (*pts[0], *pts[-1])))
        if stroke.get("kind") == "circle":
            add(key, rgba, left, top, fade=True)
        else:
            add(key, rgba, left, top, draw=(tuple(pts[0]), tuple(pts[-1])))
    for text in spec.get("texts", []):
        style = {k: v for k, v in text.items() if k not in ("x", "y", "anchor")}
        rgba = text_element(style)
        left, top = anchored(rgba, text.get("x", 0.5), text.get("y", 0.5), text.get("anchor", "center"))
        add(("text", text.get("style", "label"), str(text.get("text"))), rgba, left, top, fade=True)
    return layers


def title_layers(spec: dict) -> list[dict]:
    """Text over the presenter or B-roll as layers: one banner, or one tag per term in its slot."""
    if spec.get("style") == "tags":
        layers = []
        for i, item in enumerate(spec.get("items", [])):
            rgba = tag(item, spec.get("size"))
            left, top = tag_slot(i, spec.get("slots"))
            layers.append({"key": ("tag", item), "rgba": rgba, "left": left - TAG_MX, "top": top - TAG_MY,
                           "meta": {"unfurl": True, "body": (left, top, TAG_W, TAG_H)}})
        return layers
    style = spec.get("style", "banner")
    if style == "banner":
        content, w, h = banner_layout(spec.get("text", ""), spec.get("size"))
        cx = spec.get("x", 0.5) * W
        cy = spec["y"] * H if isinstance(spec.get("y"), (int, float)) else spec.get("bottom", BANNER_BOTTOM) * H - h / 2
        rgba = banner_box(w, h)
        paste(rgba, content, BANNER_M + (w - content.shape[1]) // 2, BANNER_M + (h - content.shape[0]) // 2)
        return [{"key": ("banner", str(spec.get("text"))), "rgba": rgba, "left": cx - w / 2 - BANNER_M,
                 "top": cy - h / 2 - BANNER_M, "meta": {"morph": True, "w": w, "h": h, "cx": cx, "cy": cy,
                                                        "content": content}}]
    rgba = text_element({**spec, "style": style})
    left, top = anchored(rgba, spec.get("x", 0.5), spec.get("y", 0.86))
    return [{"key": ("text", str(spec.get("text"))), "rgba": rgba, "left": left, "top": top, "meta": {"fade": True}}]


# ------------------------------------------------------------------ what a round renders

def render_title(spec: dict, out: Path) -> Path:
    """Text over the presenter or B-roll: a transparent full frame with the text in place.

    spec: {"style": "banner", "text": "..."}: a yellow pill centred, its bottom edge at 90.5 % of the frame
          ("x" moves it sideways; "y" sets its centre instead);
       or {"style": "tags", "items": ["الزلازل", "البراكين", ...], "slots"?: ["right", "left", "middle"]}:
          one fixed-size tag per term, the first in the right slot."""
    canvas = blank()
    for layer in title_layers(spec):
        paste(canvas, layer["rgba"], round(layer["left"]), round(layer["top"]))
    return write_picture(canvas, out)


def render_board(spec: dict, out: Path, find_asset=lambda asset_id: asset_id) -> Path:
    """A board state: the plate, then pictures, lines, strokes and text, in that order.

    spec: {"pictures": [{"asset_id": ..., "x": .., "y": .., "w": .., "tint"?: "green", "dim"?: 0.0..1}],
           "lines": [{"from": [x, y], "to": [x, y], "colour"?: "orange", "dashed"?: false}],
           "strokes"?: [{"kind": "line|arrow", "points": [[x, y], ...], "head"?: true, "double"?: false}],
           "texts": [{"style": "label|box|heading|gold|lines|rich", "text": ..., "x": .., "y": .., "anchor"?}],
           "boxes"?: [{"x0", "y0", "x1", "y1", "colour"?: "gold", "radius"?: 24}],  rounded outlines grouping labels
           "beam"?: {"from": [x, y], "to": [x, y]}}
    or a text board: {"layout": "tree|definition|list", ...} (see expand_layout and docs/plan-format.md).
    A picture may carry "frame": "white" for a rounded frame around it (the map board).
    `find_asset` turns an asset id into a file path."""
    canvas = plate().copy()
    for layer in board_layers(spec, find_asset):
        paste(canvas, layer["rgba"], round(layer["left"]), round(layer["top"]))
    canvas[..., 3] = 1.0
    return write_picture(canvas, out)
