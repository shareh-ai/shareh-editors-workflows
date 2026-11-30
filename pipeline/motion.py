"""Motion for the pictures a round draws: boards and on-screen text that move in and out.

Measured frame by frame on the team's six finished lessons (the shareh-house-style skill, "Motion"):

- A board comes in from the presenter behind a painted blue brush stroke that sweeps in from the
  right (about 0.25 s), while the board slides in from the right behind it and settles: about 0.48 s
  from the first brush to the board at rest.
- A board leaves on a hard cut (14 of 14): its last state simply ends. No wipe, no fade.
- Between two states of one board, elements that stay glide to their new place (about 0.35 s); new
  text fades in, new arrows and lines draw on, new pictures grow from 85 % (V02); old ones fade out.
- A banner arrives by a leaf morph, about 0.75 s: two yellow leaves fly in from both sides, meet at
  the centre, fold into one upright leaf, open sideways into an oval and stretch into the pill; its
  text fades in over the last 0.15 s. It leaves by the same morph backwards, about 0.7 s.
- A tag unfurls leftwards from its right edge, showing its teal back as it unrolls, about 0.33 s; it
  rolls back up into its right end, about 0.4 s. A run of tags leaves together.

Each graphic step becomes up to three pieces on the timeline: a short clip for its entrance, a still
for the time it holds, and a short clip for its exit (none for a board). Clips are ProRes 4444 with
transparency, so the presenter or B-roll shows through where nothing is drawn. Everything is drawn at
1920x1080 and scaled to the timeline's own size, so it fills the frame exactly.
"""

import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from pipeline import render

CHANGE_S = 0.36                    # one board state to the next
BOARD_IN_S, STROKE_S = 0.48, 0.25  # the board at rest 0.48 s after the first brush; the stroke takes 0.25 s
BOARD_SLIDE = 0.6                  # how far right (of the frame width) the board is when it first shows
MORPH_IN_S, MORPH_OUT_S = 0.75, 0.7
UNFURL_IN_S, ROLL_UP_S = 0.33, 0.4


@dataclass
class Sprite:
    key: tuple
    rgba: np.ndarray
    left: float
    top: float
    meta: dict = field(default_factory=dict)

    @property
    def centre(self) -> tuple[float, float]:
        h, w = self.rgba.shape[:2]
        return self.left + w / 2, self.top + h / 2


def _sprites(layers: list[dict]) -> list[Sprite]:
    return [Sprite(layer["key"], layer["rgba"], layer["left"], layer["top"], layer["meta"]) for layer in layers]


def board_sprites(spec: dict, find_asset) -> list[Sprite]:
    """Every element of a board state as its own layer, keyed so the same element can be followed
    from one state to the next."""
    return _sprites(render.board_layers(spec, find_asset))


def title_sprites(spec: dict) -> list[Sprite]:
    """Text over the presenter or B-roll as layers: one banner, or one tag per term in its slot."""
    return _sprites(render.title_layers(spec))


# ------------------------------------------------------------------ easing

def sweep(t: float) -> float:
    """Even, with soft ends: the brush stroke takes its whole length."""
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def ease(t: float) -> float:
    t = min(max(t, 0.0), 1.0)
    return 1 - (1 - t) ** 3                                   # fast out, gentle settle


def ease_in(t: float) -> float:
    t = min(max(t, 0.0), 1.0)
    return t * t


# ------------------------------------------------------------------ drawing a frame

def _scaled(rgba: np.ndarray, factor: float) -> np.ndarray:
    if abs(factor - 1) < 1e-3:
        return rgba
    h, w = rgba.shape[:2]
    nh, nw = max(1, round(h * factor)), max(1, round(w * factor))
    ys = np.clip(((np.arange(nh) + 0.5) / factor - 0.5).astype(int), 0, h - 1)
    xs = np.clip(((np.arange(nw) + 0.5) / factor - 0.5).astype(int), 0, w - 1)
    return rgba[ys][:, xs]


def _draw(canvas: np.ndarray, sprite: Sprite, alpha: float = 1.0, scale: float = 1.0,
          dx: float = 0.0, dy: float = 0.0, centre: tuple[float, float] | None = None,
          rgba: np.ndarray | None = None) -> None:
    if alpha <= 0.002:
        return
    rgba = _scaled(sprite.rgba if rgba is None else rgba, scale)
    cx, cy = centre if centre else sprite.centre
    h, w = rgba.shape[:2]
    if alpha < 0.999:
        rgba = rgba.copy()
        rgba[..., 3] *= alpha
    render.paste(canvas, rgba, round(cx - w / 2 + dx), round(cy - h / 2 + dy))


def _drawn_on(sprite: Sprite, p: float) -> np.ndarray:
    """A line or arrow drawn on from its start: the part of it up to p of the way along."""
    (x0, y0), (x1, y1) = sprite.meta["draw"]
    h, w = sprite.rgba.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    vx, vy = x1 - x0, y1 - y0
    length = max(np.hypot(vx, vy), 1e-6)
    along = ((xx + sprite.left - x0) * vx + (yy + sprite.top - y0) * vy) / length
    reach = p * (length + 30) - 15
    rgba = sprite.rgba.copy()
    rgba[..., 3] *= np.clip((reach - along) / 6 + 0.5, 0, 1)
    return rgba


def board_frame(sprites: list[Sprite]) -> np.ndarray:
    canvas = render.plate().copy()
    for sprite in sprites:
        _draw(canvas, sprite)
    return canvas


def change_frame(before: list[Sprite], after: list[Sprite], t: float) -> np.ndarray:
    """One frame between two board states: what stays glides, what is new comes in, what goes fades."""
    e = ease(t)
    canvas = render.plate().copy()
    old = {s.key: s for s in before}
    new_keys = {s.key for s in after}
    for sprite in before:
        if sprite.key not in new_keys:
            _draw(canvas, sprite, alpha=max(0.0, 1 - t * 1.8))    # gone in about 0.2 s
    for sprite in after:
        was = old.get(sprite.key)
        if was is not None:
            (x0, y0), (x1, y1) = was.centre, sprite.centre
            w0, w1 = was.rgba.shape[1], sprite.rgba.shape[1]
            factor = (w0 + (w1 - w0) * e) / w1
            _draw(canvas, sprite, scale=factor, centre=(x0 + (x1 - x0) * e, y0 + (y1 - y0) * e))
        elif sprite.meta.get("draw"):
            _draw(canvas, sprite, rgba=_drawn_on(sprite, sweep(t)))
        elif sprite.meta.get("grow"):
            _draw(canvas, sprite, alpha=e, scale=0.85 + 0.15 * e)
        else:
            _draw(canvas, sprite, alpha=sweep(t))
    return canvas


def _brush_edge(p: float) -> np.ndarray:
    yy = np.arange(render.H, dtype=np.float32)[:, None]
    rag = 38 * np.sin(yy / 23.0) + 22 * np.sin(yy / 7.3 + 1.7)
    return render.W * (1.30 - 1.40 * p) - 0.35 * (render.H - yy) + rag


def wipe_mask(p: float) -> np.ndarray:
    """The painted brush stroke's reach: a slanted, ragged edge sweeping from right to left. 1 where
    the stroke has passed (the board shows), 0 where the presenter still shows."""
    xx = np.arange(render.W, dtype=np.float32)[None, :]
    return np.clip((xx - _brush_edge(p)) / 30.0, 0, 1)


def _backdrop() -> np.ndarray:
    """The blue painted backdrop round the board (the plate's own left edge), as a flat colour."""
    if "backdrop" not in render._cache:
        render._cache["backdrop"] = render.plate()[:, :24, :3].reshape(-1, 3).mean(axis=0)
    return render._cache["backdrop"]


def board_in_frame(board: np.ndarray, t: float) -> np.ndarray:
    """The board coming in from the presenter: the brush stroke sweeps in from the right and covers him
    in the first 0.25 s; behind it the board slides in from the right and settles by the end."""
    p = sweep(t * BOARD_IN_S / STROKE_S)
    # Measured: the board shows first about 0.17 s in, 60 % of the frame to the right, and its distance
    # to rest roughly halves every 0.04 s from there.
    offset = 0 if t >= 1 else int(round(min(1.0, BOARD_SLIDE * np.exp(-(t - 0.35) / 0.13)) * render.W))
    frame = np.empty_like(board)
    frame[..., :3] = _backdrop()
    frame[..., 3] = 1.0
    if offset < render.W:
        frame[:, offset:] = board[:, :render.W - offset]
    edge = _brush_edge(p)
    xx = np.arange(render.W, dtype=np.float32)[None, :]
    stroke = np.clip(1 - np.abs(xx - edge - 90) / 90, 0, 1)    # the painted band riding the edge
    colour = _backdrop() * 0.82
    frame[..., :3] = frame[..., :3] * (1 - stroke[..., None]) + colour * stroke[..., None]
    frame[..., 3] = np.maximum(wipe_mask(p), stroke)
    return frame


# ------------------------------------------------------------------ banners: the leaf morph

def _morph_dist(q: float, xx, yy, cx, cy, w, h):
    """The banner's shape at q (0..1) of its leaf morph in."""
    leaf_l, leaf_w = 0.16 * render.W, 0.5 * h
    up_l, up_w = 1.25 * h, 0.42 * h                          # the upright leaf, a little taller than the pill
    if q < 0.22:                                              # two leaves fly in from the sides
        a = ease(q / 0.22)
        off = 0.40 * render.W * (1 - a) + leaf_l / 2
        tilt, lift = 0.22 * (1 - a), -0.2 * h * (1 - a)
        return np.minimum(render.leaf_dist(xx, yy, cx - off, cy + lift, leaf_l, leaf_w, -tilt),
                          render.leaf_dist(xx, yy, cx + off, cy + lift, leaf_l, leaf_w, tilt))
    if q < 0.42:                                              # they meet and fold up into one upright leaf
        b = ease((q - 0.22) / 0.20)
        length = leaf_l + (up_l - leaf_l) * b
        width = leaf_w + (up_w - leaf_w) * b
        off = length / 2 * (1 - b)
        turn = b * np.pi / 2
        return np.minimum(render.leaf_dist(xx, yy, cx - off, cy, length, width, turn),
                          render.leaf_dist(xx, yy, cx + off, cy, length, width, -turn))
    if q < 0.52:                                              # one narrow upright leaf
        return render.leaf_dist(xx, yy, cx, cy, up_l, up_w, np.pi / 2)
    if q < 0.66:                                              # it opens sideways into an oval
        d = ease((q - 0.52) / 0.14)
        return render.ellipse_dist(xx, yy, cx, cy, (0.22 + 0.98 * d) * h, (0.6 - 0.02 * d) * h)
    e = ease((q - 0.66) / 0.14)                               # and stretches into the pill
    return render.stadium_dist(xx, yy, cx, cy, 2.4 * h + (w - 2.4 * h) * e, (1.16 - 0.16 * e) * h)


def morph(canvas: np.ndarray, sprite: Sprite, q: float) -> None:
    """Draw a banner q (0..1) of the way through its leaf morph in. The way out is the same, backwards."""
    if q >= 0.999:
        _draw(canvas, sprite)
        return
    if q <= 0.0:
        return
    m = sprite.meta
    cx, cy, w, h = m["cx"], m["cy"], m["w"], m["h"]
    top = max(0, int(cy - 0.7 * h) - 6)
    bottom = min(render.H, int(cy + 0.7 * h) + render.BANNER_SHADOW + 6)
    yy, xx = np.mgrid[top:bottom, 0:render.W].astype(np.float32) + 0.5
    if q >= 0.8:
        shape = render.banner_box(w, h)
        render.paste(canvas, shape, round(cx - w / 2 - render.BANNER_M), round(cy - h / 2 - render.BANNER_M))
        content = m["content"].copy()
        content[..., 3] *= (q - 0.8) / 0.2                    # the text fades in over the last 0.15 s
        render.paste(canvas, content, round(cx - content.shape[1] / 2), round(cy - content.shape[0] / 2))
        return
    layer = render.styled_shape(_morph_dist(q, xx, yy, cx, cy, w, h), _morph_dist(q, xx, yy - render.BANNER_SHADOW, cx, cy, w, h))
    render.paste(canvas, layer, 0, top)


# ------------------------------------------------------------------ tags: unfurl and roll up

def unfurl(canvas: np.ndarray, sprite: Sprite, p: float) -> None:
    """Draw a tag p (0..1) unrolled from its right edge, its teal back showing at the rolling edge."""
    if p >= 0.999:
        _draw(canvas, sprite)
        return
    left, top, w, h = sprite.meta["body"]
    edge = left + w - p * w                                   # the rolling edge, moving left
    sh, sw = sprite.rgba.shape[:2]
    xx = np.arange(sw, dtype=np.float32)[None, :] + sprite.left
    rgba = sprite.rgba.copy()
    rgba[..., 3] *= np.clip(xx - edge + 0.5, 0, 1)
    render.paste(canvas, rgba, round(sprite.left), round(sprite.top))
    fold = 10 + 30 * (1 - p)                                  # the rolled-up part: small at first, then thinner
    fx0 = int(round(edge - fold))
    fw = max(2, int(round(fold)) + 1)
    fh = h - 6
    s = (np.arange(fw, dtype=np.float32) + 0.5) / fw
    shade = 0.62 + 0.5 * np.sin(np.pi * np.clip(s, 0, 1))
    roll = np.zeros((fh, fw, 4), np.float32)
    roll[..., :3] = np.clip(np.array(render.TAG_BACK, np.float32) / 255 * shade[None, :, None], 0, 1)
    yy = np.arange(fh, dtype=np.float32)[:, None]
    round_end = np.clip(np.minimum(yy, fh - 1 - yy) / 3 + 0.4, 0, 1)
    roll[..., 3] = round_end * np.ones((1, fw), np.float32)
    render.paste(canvas, roll, fx0, top + 3)


# ------------------------------------------------------------------ text over the picture

def _arrive(canvas: np.ndarray, sprite: Sprite, t: float) -> None:
    if sprite.meta.get("morph"):
        morph(canvas, sprite, t)
    elif sprite.meta.get("unfurl"):
        unfurl(canvas, sprite, ease(t))
    else:
        _draw(canvas, sprite, alpha=sweep(t))


def _leave(canvas: np.ndarray, sprite: Sprite, t: float) -> None:
    if sprite.meta.get("morph"):
        morph(canvas, sprite, 1 - t)
    elif sprite.meta.get("unfurl"):
        unfurl(canvas, sprite, 1 - ease_in(t))
    else:
        _draw(canvas, sprite, alpha=1 - sweep(t))


def title_frame(sprites: list[Sprite], new: set, t: float, leaving: bool = False) -> np.ndarray:
    """Text over the presenter or B-roll: new items arrive (or everything leaves together)."""
    canvas = render.blank()
    for sprite in sprites:
        if leaving:
            _leave(canvas, sprite, t)
        elif sprite.key in new:
            _arrive(canvas, sprite, t)
        else:
            _draw(canvas, sprite)
    return canvas


# ------------------------------------------------------------------ writing pieces

def write_clip(frames, out: Path, size: tuple[int, int], fps: float) -> Path:
    """Frames (float RGBA at 1920x1080) to a ProRes 4444 clip with transparency, at the timeline's size."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba",
                             "-s", f"{render.W}x{render.H}", "-r", f"{fps:g}", "-i", "-",
                             "-vf", f"scale={size[0]}:{size[1]}:flags=lanczos", "-c:v", "prores_ks",
                             "-profile:v", "4444", "-pix_fmt", "yuva444p10le", "-vendor", "apl0", str(out)],
                            stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    for frame in frames:
        proc.stdin.write((np.clip(frame, 0, 1) * 255 + 0.5).astype(np.uint8).tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise ValueError(proc.stderr.read().decode("utf-8", "replace").strip() or "could not write the clip")
    return out


def write_still(frame: np.ndarray, out: Path, size: tuple[int, int]) -> Path:
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    data = (np.clip(frame, 0, 1) * 255 + 0.5).astype(np.uint8).tobytes()
    render._ffmpeg(["-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{render.W}x{render.H}", "-i", "-",
                    "-vf", f"scale={size[0]}:{size[1]}:flags=lanczos", "-frames:v", "1", str(out)], data)
    return out


def timings(kind: str, spec: dict, before: dict | None, continues: bool) -> tuple[float, float]:
    """Seconds for a step's entrance and exit."""
    if kind == "board":
        return (CHANGE_S if before else BOARD_IN_S), 0.0      # a board leaves on a cut
    if spec.get("style") == "tags":
        return UNFURL_IN_S, (0.0 if continues else ROLL_UP_S)
    return MORPH_IN_S, (0.0 if continues else MORPH_OUT_S)


def pieces(kind: str, spec: dict, find_asset, frames: int, fps: float, size: tuple[int, int], folder: Path,
           name: str, before: dict | None, continues: bool) -> list[tuple[Path, int, int]]:
    """The pieces for one drawn step: [(file, first frame, length in frames)], relative to the step's start.

    before: the previous step's spec when this one continues it (same board or the same run of tags).
    continues: the next step continues this one, so this one does not leave."""
    folder = Path(folder)
    if kind == "board":
        now = board_sprites(spec, find_asset)
        still = board_frame(now)
    else:
        now = title_sprites(spec)
        still = title_frame(now, set(), 1.0)
    in_s, out_s = timings(kind, spec, before, continues)
    n_in = max(2, round(in_s * fps))
    n_out = max(2, round(out_s * fps)) if out_s else 0
    if n_in + n_out + 1 > frames:                             # a short step: shorter moves
        spare = max(frames - 1, 2)
        n_in = max(1, spare * n_in // (n_in + n_out))
        n_out = max(1, spare - n_in) if n_out else 0
        if n_in + n_out >= frames:
            n_out = max(0, frames - n_in - 1) if n_out else 0

    previous = board_sprites(before, find_asset) if (kind == "board" and before is not None) else None
    previous_keys = {s.key for s in title_sprites(before)} if (kind != "board" and before) else set()

    def entrance():
        for k in range(n_in):
            t = (k + 1) / n_in
            if kind == "board":
                yield change_frame(previous, now, t) if previous is not None else board_in_frame(still, t)
            else:
                yield title_frame(now, {s.key for s in now} - previous_keys, t)

    def leaving():
        for k in range(n_out):
            yield title_frame(now, set(), (k + 1) / n_out, leaving=True)

    out = [(write_clip(entrance(), folder / f"{name} in.mov", size, fps), 0, n_in)]
    hold = frames - n_in - n_out
    if hold > 0:
        out.append((write_still(still, folder / f"{name}.png", size), n_in, hold))
    if n_out:
        out.append((write_clip(leaving(), folder / f"{name} out.mov", size, fps), frames - n_out, n_out))
    return out
