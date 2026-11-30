"""The house look as a LUT: measure how the team's finished videos look, and bring a camera to it.

The finished videos are graded (deeper blue set, richer colour, more contrast); the raw camera files are
flat. This measures the presenter's frames in the finished videos, then solves a small colour transform
that moves a camera file's exposure, contrast, white balance and saturation into the same range, and
writes it as a .cube LUT, one per camera file, named after it (`C0421_1.mp4` gets `C0421_1.cube`).
The editor applies each LUT to that camera's clips in Premiere (Lumetri Color > Input LUT); the preview can show them too. Nothing is matched shot by shot: one transform per camera, changed as little as it needs to be.

    python -m pipeline.grade measure <out.json> <finished video> [...] [--like <raw camera file>]
    python -m pipeline.grade match <grade.json> <out folder> <camera file> [...] [--strength 1.0] [--white-balance]
    python -m pipeline.grade check <grade.json> <video> [--like <raw camera file>]

Which frames are the presenter's: the finished videos also hold boards and B-roll. With --like, the
frames whose colours are most like that camera's (by a hue histogram) are kept, about the closest 40%.

The statistics and the transform follow ghost-editor's grade_lib (github.com/kurbaitaev/ghost-editor,
MIT License, Copyright (c) 2026 kurbaitaev): median L*, the spread of L* for contrast, mean chroma for
saturation, and white balance read from the 40% least colourful pixels; the transform is an exposure
gamma, contrast around the median, a white-point shift and a chroma scale in CIE Lab, baked into a LUT.
Rewritten here in numpy alone.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

from pipeline.job import utf8_stdout

SAMPLE = (320, 180)
# How close is close enough: a stat inside this band around the house value is left where it is.
BAND = {"L": 5.0, "wb": 2.5, "sat": (0.92, 1.08), "contrast": (0.92, 1.08)}
CHECK = {"L": 8.0, "wb": 5.0, "sat": (0.85, 1.15), "contrast": (0.85, 1.15)}


# ------------------------------------------------------------------ colour maths (float RGB 0..1, sRGB / Rec.709)

_RGB2XYZ = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750],
                     [0.0193339, 0.1191920, 0.9503041]])
_XYZ2RGB = np.linalg.inv(_RGB2XYZ)
_WHITE = np.array([0.95047, 1.0, 1.08883])


def _to_linear(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _to_display(c):
    c = np.clip(c, 0, None)
    return np.where(c <= 0.0031308, 12.92 * c, 1.055 * np.power(c, 1 / 2.4) - 0.055)


def rgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    xyz = _to_linear(rgb) @ _RGB2XYZ.T / _WHITE
    f = np.where(xyz > 216 / 24389, np.cbrt(xyz), (24389 / 27 * xyz + 16) / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def lab_to_rgb(lab: np.ndarray) -> np.ndarray:
    fy = (lab[..., 0] + 16) / 116
    f = np.stack([fy + lab[..., 1] / 500, fy, fy - lab[..., 2] / 200], -1)
    xyz = np.where(f ** 3 > 216 / 24389, f ** 3, (116 * f - 16) / (24389 / 27)) * _WHITE
    return np.clip(_to_display(xyz @ _XYZ2RGB.T), 0, 1)


def frame_stats(rgb: np.ndarray) -> dict:
    """Exposure (median L*), contrast (spread of L*), saturation (mean chroma) and white balance."""
    lab = rgb_to_lab(rgb.reshape(-1, 3))
    L, a, b = lab[:, 0], lab[:, 1], lab[:, 2]
    chroma = np.hypot(a, b)
    usable = (L > 8) & (L < 97)
    neutral = usable & (chroma <= np.percentile(chroma[usable], 40)) if usable.sum() > 50 else np.ones_like(usable)
    return {"L": float(np.median(L)), "Lstd": float(L.std()), "C": float(chroma.mean()),
            "wb_a": float(np.median(a[neutral])), "wb_b": float(np.median(b[neutral]))}


def median_stats(rows: list[dict]) -> dict:
    return {k: float(np.median([r[k] for r in rows])) for k in rows[0]}


def hue_histogram(rgb: np.ndarray, bins: int = 24) -> np.ndarray:
    """Where the colour is: hue angles in Lab, weighted by chroma, normalised."""
    lab = rgb_to_lab(rgb.reshape(-1, 3))
    hue = np.arctan2(lab[:, 2], lab[:, 1])
    weight = np.hypot(lab[:, 1], lab[:, 2])
    hist, _ = np.histogram(hue, bins=bins, range=(-np.pi, np.pi), weights=weight)
    return hist / max(hist.sum(), 1e-9)


def like(frames: list[np.ndarray], reference: list[np.ndarray], keep: float = 0.4) -> list[np.ndarray]:
    """The frames whose colours are closest to the reference frames' (a camera's), about `keep` of them."""
    target = np.mean([hue_histogram(f) for f in reference], axis=0)
    distance = [np.abs(hue_histogram(f) - target).sum() for f in frames]
    order = np.argsort(distance)
    return [frames[i] for i in order[:max(1, round(len(frames) * keep))]]


# ------------------------------------------------------------------ the transform

IDENTITY = {"g": 1.0, "k": 1.0, "da": 0.0, "db": 0.0, "s": 1.0, "Lmed": 50.0, "na": 0.0, "nb": 0.0}


def apply(rgb: np.ndarray, p: dict) -> np.ndarray:
    lab = rgb_to_lab(rgb)
    L1 = 100 * np.power(np.clip(lab[..., 0], 0, 100) / 100, p["g"])          # exposure: black and white stay put
    centre = 100 * (max(p["Lmed"], 0.5) / 100) ** p["g"]
    L = (L1 - centre) * p["k"] + centre                                       # contrast around the new median
    a = p["na"] + (lab[..., 1] + p["da"] - p["na"]) * p["s"]
    b = p["nb"] + (lab[..., 2] + p["db"] - p["nb"]) * p["s"]
    return lab_to_rgb(np.stack([np.clip(L, 0, 100), a, b], -1))


def _toward(value: float, target: float, band: float) -> float:
    return min(max(value, target - band), target + band)


def solve(frames: list[np.ndarray], house: dict, strength: float = 1.0, rounds: int = 6,
          white_balance: bool = False) -> tuple[dict, dict, dict]:
    """Parameters that bring the frames' stats inside the bands around the house's. Returns (params, before, after).

    White balance is left as the camera has it unless asked: the set is blue, so the house's "least
    colourful" pixels are blue walls, not white light, and moving a camera onto them turns skin and
    the yellow shirt grey-blue (tried on C0421 against the finished videos)."""
    before = median_stats([frame_stats(f) for f in frames])
    want_L = _toward(before["L"], house["L"], BAND["L"])
    if white_balance:
        want_a = _toward(before["wb_a"], house["wb_a"], BAND["wb"])
        want_b = _toward(before["wb_b"], house["wb_b"], BAND["wb"])
    else:
        want_a, want_b = before["wb_a"], before["wb_b"]
    want_C = house["C"] * min(max(before["C"] / max(house["C"], 1e-6), BAND["sat"][0]), BAND["sat"][1])
    want_std = house["Lstd"] * min(max(before["Lstd"] / max(house["Lstd"], 1e-6), BAND["contrast"][0]),
                                   BAND["contrast"][1])
    p = dict(IDENTITY, Lmed=before["L"], na=want_a, nb=want_b)
    for _ in range(rounds):
        now = median_stats([frame_stats(apply(f, p)) for f in frames])
        if 1 < now["L"] < 99 and 1 < want_L < 99:
            p["g"] = float(np.clip(p["g"] * np.log(want_L / 100) / np.log(now["L"] / 100), 0.5, 2.0))
        p["k"] = float(np.clip(p["k"] * want_std / max(now["Lstd"], 1e-6), 0.7, 2.2))
        p["da"] = float(np.clip(p["da"] + want_a - now["wb_a"], -30, 30))
        p["db"] = float(np.clip(p["db"] + want_b - now["wb_b"], -30, 30))
        p["s"] = float(np.clip(p["s"] * want_C / max(now["C"], 1e-6), 0.5, 2.0))
    if strength != 1.0:
        for key in ("da", "db"):
            p[key] *= strength
        for key in ("g", "k", "s"):
            p[key] = 1 + (p[key] - 1) * strength
    after = median_stats([frame_stats(apply(f, p)) for f in frames])
    return p, before, after


def write_cube(path: Path, p: dict, size: int = 33, title: str = "house look") -> Path:
    """A 3D LUT in the .cube format Premiere's Lumetri reads: red changes fastest, then green, then blue."""
    grid = np.linspace(0, 1, size)
    b, g, r = np.meshgrid(grid, grid, grid, indexing="ij")
    out = apply(np.stack([r, g, b], -1).reshape(-1, 3), p)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="ascii", newline="\n") as f:
        f.write(f'TITLE "{title}"\nLUT_3D_SIZE {size}\nDOMAIN_MIN 0 0 0\nDOMAIN_MAX 1 1 1\n')
        np.savetxt(f, out, fmt="%.6f")
    return path


def differences(stats: dict, house: dict, limits: dict = CHECK, white_balance: bool = True) -> list[str]:
    """How a video's stats sit against the house's, as short lines; empty when inside."""
    out = []
    if not white_balance:
        limits = {**limits, "wb": float("inf")}
    if abs(stats["L"] - house["L"]) > limits["L"]:
        out.append(f"exposure {stats['L'] - house['L']:+.0f} L* ({'brighter' if stats['L'] > house['L'] else 'darker'})")
    if abs(stats["wb_b"] - house["wb_b"]) > limits["wb"]:
        out.append(f"white balance {stats['wb_b'] - house['wb_b']:+.0f} b* "
                   f"({'warmer' if stats['wb_b'] > house['wb_b'] else 'cooler'})")
    if abs(stats["wb_a"] - house["wb_a"]) > limits["wb"]:
        out.append(f"tint {stats['wb_a'] - house['wb_a']:+.0f} a* "
                   f"({'magenta' if stats['wb_a'] > house['wb_a'] else 'green'})")
    sat = stats["C"] / max(house["C"], 1e-6)
    if not limits["sat"][0] <= sat <= limits["sat"][1]:
        out.append(f"saturation x{sat:.2f}")
    contrast = stats["Lstd"] / max(house["Lstd"], 1e-6)
    if not limits["contrast"][0] <= contrast <= limits["contrast"][1]:
        out.append(f"contrast x{contrast:.2f}")
    return out


# ------------------------------------------------------------------ reading frames

def duration(path: Path) -> float:
    done = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                          capture_output=True, text=True)
    try:
        return float(done.stdout.strip())
    except ValueError:
        raise ValueError(f"cannot read {Path(path).name} as a video") from None


def sample_frames(path: Path, count: int = 24, size: tuple[int, int] = SAMPLE) -> list[np.ndarray]:
    """count frames spread over the video, skipping the first and last 5%, as float RGB."""
    length = duration(path)
    frames = []
    for i in range(count):
        t = length * (0.05 + 0.9 * (i + 0.5) / count)
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", str(path), "-frames:v", "1",
                              "-vf", f"scale={size[0]}:{size[1]}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                             capture_output=True).stdout
        if len(raw) == size[0] * size[1] * 3:
            frames.append(np.frombuffer(raw, np.uint8).reshape(size[1], size[0], 3).astype(np.float32) / 255)
    if not frames:
        raise ValueError(f"no frame could be read from {Path(path).name}")
    return frames


def measure(videos: list[Path], like_camera: Path | None = None, count: int = 24) -> dict:
    camera = sample_frames(like_camera, 12) if like_camera else None
    rows, used = [], []
    for video in videos:
        frames = sample_frames(video, count)
        if camera is not None:
            frames = like(frames, camera)
        rows.append(median_stats([frame_stats(f) for f in frames]))
        used.append({"video": Path(video).name, "frames": len(frames)})
    return {"grade": {k: round(v, 2) for k, v in median_stats(rows).items()}, "from": used,
            "like": Path(like_camera).name if like_camera else None}


# ------------------------------------------------------------------ the command

def _fmt(stats: dict) -> str:
    return (f"L* {stats['L']:.0f}, contrast {stats['Lstd']:.1f}, chroma {stats['C']:.1f}, "
            f"white balance a* {stats['wb_a']:+.1f} b* {stats['wb_b']:+.1f}")


def main(argv: list[str]) -> int:
    utf8_stdout()
    parser = argparse.ArgumentParser(prog="python -m pipeline.grade")
    sub = parser.add_subparsers(dest="command", required=True)
    m = sub.add_parser("measure")
    m.add_argument("out", type=Path)
    m.add_argument("videos", type=Path, nargs="+")
    m.add_argument("--like", type=Path)
    t = sub.add_parser("match")
    t.add_argument("grade", type=Path)
    t.add_argument("out", type=Path)
    t.add_argument("cameras", type=Path, nargs="+")
    t.add_argument("--strength", type=float, default=1.0)
    t.add_argument("--white-balance", action="store_true", help="also move the white balance toward the house's")
    c = sub.add_parser("check")
    c.add_argument("grade", type=Path)
    c.add_argument("video", type=Path)
    c.add_argument("--like", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "measure":
            result = measure(args.videos, args.like)
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"house look: {_fmt(result['grade'])}")
            print(f"written to {args.out}")
        elif args.command == "match":
            house = json.loads(args.grade.read_text(encoding="utf-8"))["grade"]
            if not 0 < args.strength <= 1.5:
                print("strength must be between 0 and 1.5")
                return 2
            print(f"house:  {_fmt(house)}")
            for camera in args.cameras:
                params, before, after = solve(sample_frames(camera, 16), house, args.strength,
                                              white_balance=args.white_balance)
                cube = write_cube(args.out / f"{camera.stem}.cube", params, title=f"house look for {camera.stem}")
                left = differences(after, house, white_balance=args.white_balance)
                print(f"{camera.name}")
                print(f"  before: {_fmt(before)}")
                print(f"  after:  {_fmt(after)}")
                print("  inside the house look" if not left else "  still off: " + "; ".join(left))
                print(f"  LUT: {cube}")
        else:
            house = json.loads(args.grade.read_text(encoding="utf-8"))["grade"]
            frames = sample_frames(args.video)
            if args.like:
                frames = like(frames, sample_frames(args.like, 12))
            stats = median_stats([frame_stats(f) for f in frames])
            off = differences(stats, house)
            print(_fmt(stats))
            print("inside the house look" if not off else "off: " + "; ".join(off))
            return 1 if off else 0
    except (FileNotFoundError, ValueError, KeyError) as error:
        print(f"cannot {args.command}: {error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
