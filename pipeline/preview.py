"""A watchable MP4 of a timeline: the cameras, the graphics over them, the voice and the effects.

The round's real output is the timeline file for the editor. This preview lets them, and the
reviewer, see and hear it without opening the editing software. The camera's own sound (switched off
in the timeline) is left out; effects are mixed under the voice.

    python -m pipeline.preview <timeline.xml> <out.mp4> [--from S] [--to S] [--lut house-look.cube]

With --lut, the cameras (the first video track) are shown through a look, as the editor will see them
once it is applied in Premiere; graphics are not. --lut is one .cube for every camera, or a folder of
them named after each camera file (`C0421_1.cube` for `C0421_1.mp4`, as `pipeline.grade match` writes). A clip's own volume in the timeline (Audio
Levels) is played as set; a clip without one plays at full level on the voice track and quieter on
the others.
"""

import argparse
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from pipeline.job import utf8_stdout
from pipeline.xmeml import STILL_TYPES, _fps, _load, decode_pathurl

CHUNK_S = 30.0          # rendered in pieces, so ffmpeg never opens hundreds of files at once


def _level(item: ET.Element) -> float | None:
    """The clip's Audio Levels value, if the timeline sets one."""
    for effect in item.iter("effect"):
        if (effect.findtext("effectid") or "").lower() == "audiolevels":
            for parameter in effect.iter("parameter"):
                try:
                    return float(parameter.findtext("value"))
                except (TypeError, ValueError):
                    return None
    return None


def _clips(track: ET.Element, paths: dict, fps: float, t0: float, t1: float, with_level: bool = False):
    for item in track.findall("clipitem"):
        if (item.findtext("enabled") or "TRUE").upper() == "FALSE":
            continue
        file = item.find("file")
        path = paths.get(file.get("id")) if file is not None else None
        if not path:
            continue
        start, end, first = (int(float(item.findtext(k))) / fps for k in ("start", "end", "in"))
        if end > t0 and start < t1:
            yield (start, end, first, path, _level(item)) if with_level else (start, end, first, path)


def _filter_path(path: Path) -> str:
    return str(Path(path).resolve()).replace("\\", "/").replace(":", "\\:")


def render_chunk(xml_path: Path, t0: float, t1: float, out: Path, size=(1280, 720), lut: Path | None = None) -> Path:
    _tree, sequence = _load(Path(xml_path))
    fps = _fps(sequence)
    paths = {f.get("id"): decode_pathurl(f.findtext("pathurl")) for f in sequence.iter("file") if f.findtext("pathurl")}
    w, h = size
    inputs: list[str] = []
    graph = [f"color=c=black:s={w}x{h}:r={fps:g}:d={t1 - t0:.3f},format=yuva420p[b]"]
    last, n = "b", 0
    def look(path: str) -> str:
        if not lut:
            return ""
        cube = Path(lut) / f"{Path(path).stem}.cube" if Path(lut).is_dir() else Path(lut)
        return f"lut3d=file='{_filter_path(cube)}'," if cube.is_file() else ""

    for index, track in enumerate(sequence.find("media/video").findall("track")):
        for start, end, first, path in _clips(track, paths, fps, t0, t1):
            a, b = max(start, t0), min(end, t1)
            still = Path(path).suffix.lower() in STILL_TYPES
            if still:
                inputs += ["-loop", "1", "-t", f"{b - a:.3f}", "-i", path]
            else:
                inputs += ["-ss", f"{first + a - start:.3f}", "-t", f"{b - a:.3f}", "-i", path]
            graded = look(path) if (index == 0 and not still) else ""
            graph.append(f"[{n}:v]{graded}scale={w}:{h},format=yuva420p,setpts=PTS-STARTPTS+{a - t0:.3f}/TB[v{n}]")
            graph.append(f"[{last}][v{n}]overlay=eof_action=pass:enable='between(t,{a - t0:.3f},{b - t0 - 0.001:.3f})'[o{n}]")
            last, n = f"o{n}", n + 1
    sounds = []
    for k, track in enumerate(sequence.find("media/audio").findall("track")):
        items = list(_clips(track, paths, fps, t0, t1, with_level=True))
        if not items:
            continue
        # The first audio track is the voice; tracks whose clips are switched off are skipped by _clips.
        for start, end, first, path, level in items:
            a, b = max(start, t0), min(end, t1)
            inputs += ["-ss", f"{first + a - start:.3f}", "-t", f"{b - a:.3f}", "-i", path]
            volume = level if level is not None else (1.0 if k == 0 else 0.35)
            graph.append(f"[{n}:a]aresample=48000,aformat=channel_layouts=stereo,"
                         f"volume={volume:.4f},adelay={int((a - t0) * 1000)}:all=1[a{n}]")
            sounds.append(f"[a{n}]")
            n += 1
    if sounds:
        graph.append(f"{''.join(sounds)}amix=inputs={len(sounds)}:normalize=0:duration=longest[s]")
    else:
        graph.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{t1 - t0:.3f}[s]")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    done = subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(graph),
                           "-map", f"[{last}]", "-map", "[s]", "-t", f"{t1 - t0:.3f}", "-r", f"{fps:g}",
                           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-c:a", "aac", "-ar", "48000",
                           str(out)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise ValueError(done.stderr.strip()[-600:] or "the preview could not be rendered")
    return out


def render_preview(xml_path: Path, out: Path, t0: float = 0.0, t1: float | None = None, lut: Path | None = None) -> Path:
    _tree, sequence = _load(Path(xml_path))
    fps = _fps(sequence)
    total = int(float(sequence.findtext("duration") or 0)) / fps
    t1 = min(t1, total) if t1 else total
    if t1 <= t0:
        raise ValueError("nothing to preview in that range")
    with tempfile.TemporaryDirectory() as folder:
        parts, at = [], t0
        while at < t1 - 1e-3:
            end = min(at + CHUNK_S, t1)
            parts.append(render_chunk(xml_path, at, end, Path(folder) / f"part{len(parts):03}.mp4", lut=lut))
            at = end
        listing = Path(folder) / "parts.txt"
        listing.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
        done = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
                               "-c", "copy", str(out)], capture_output=True, text=True)
        if done.returncode != 0:
            raise ValueError(done.stderr.strip()[-600:] or "the preview parts could not be joined")
    return Path(out)


def main(argv: list[str]) -> int:
    utf8_stdout()
    parser = argparse.ArgumentParser(prog="python -m pipeline.preview")
    parser.add_argument("timeline", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--from", dest="t0", type=float, default=0.0)
    parser.add_argument("--to", dest="t1", type=float, default=None)
    parser.add_argument("--lut", type=Path, default=None, help="a .cube look, or a folder of one per camera")
    args = parser.parse_args(argv)
    if args.lut and not args.lut.exists():
        print(f"cannot render the preview: no LUT at {args.lut}")
        return 1
    try:
        out = render_preview(args.timeline, args.out, args.t0, args.t1, args.lut)
    except (FileNotFoundError, ValueError) as error:
        print(f"cannot render the preview: {error}")
        return 1
    print(f"preview written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
