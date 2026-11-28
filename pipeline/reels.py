"""Vertical reels cut from the finished video: finished 1080x1920 MP4s with captions.

A scaled timeline left the framing to the editor, and an editor's software can bring it in at the
wrong size. So each reel is rendered here, ready to post:

- the picture is 1080x1920. Each moment is sorted by what it shows, four times a second: one of the
  house camera framings is cropped to the presenter, the crop centred where the picture moves; a
  board, B-roll, a transition, or the presenter under a yellow banner is shown whole, across the
  width, over a blurred copy of itself, so no text is cut.
- the captions are burned in, two or three words at a time, from the transcript of the final render.
  The speech model misspells words, so the captions are first written to a file the skill proofreads
  (`python -m pipeline.reels captions`), then rendered (`python -m pipeline.reels render`). An .srt
  beside each reel carries the same captions, for platforms that take them separately.

    python -m pipeline.reels captions <video>    write .work/reels/NN-captions.json from picks.json
    python -m pipeline.reels render <video>      write out/reels/NN <title>.mp4 and .srt
"""

import re
import subprocess
import sys
import tempfile
from pathlib import Path

from pipeline.job import read_json, utf8_stdout, write_json
from pipeline.video import _videos_in, open_video
from pipeline.xmeml import probe_video

REEL_SIZE = (1080, 1920)
LEAD_S, BREATH_S = 0.15, 0.3
MAX_S = 180.0
SAMPLE_FPS = 4                     # frames a second looked at to find the presenter
GREY = (192, 108)                  # the size those frames are looked at
CAPTION_FONT = "Arial"             # carries Arabic; libass shapes and orders it
CAPTION_SIZE = 92                  # px on the 1080x1920 frame
CAPTION_BOTTOM = 560               # px from the bottom: above the like and share buttons
CAPTION_WORDS, CAPTION_MAX_S, CAPTION_GAP_S = 3, 1.6, 0.35


# ------------------------------------------------------------------ the stretch

def snap(words: list[dict], start_s: float, end_s: float) -> tuple[float, float]:
    """A pick's edges moved onto the words, so no word is cut: the start goes to the beginning of the
    word it falls in (or the next one), with a short lead that stops at the word before; the end goes
    to the end of the word it falls in (or the one before), with a breath that stops at the next word.

    Boundary snapping as in agricidaniel/claude-shorts (snap_boundaries.py, MIT), on our transcripts."""
    words = sorted((w for w in words if w["end_s"] > w["start_s"]), key=lambda w: w["start_s"])
    if not words:
        return start_s, end_s
    after = [i for i, w in enumerate(words) if w["end_s"] > start_s]
    before = [i for i, w in enumerate(words) if w["start_s"] < end_s]
    if not after or not before or after[0] > before[-1]:
        return start_s, end_s
    first, last = after[0], before[-1]
    lead_stop = words[first - 1]["end_s"] if first > 0 else 0.0
    new_start = max(lead_stop, words[first]["start_s"] - LEAD_S, 0.0)
    breath_stop = words[last + 1]["start_s"] if last + 1 < len(words) else words[last]["end_s"] + BREATH_S
    new_end = min(breath_stop, words[last]["end_s"] + BREATH_S)
    return round(new_start, 3), round(max(new_end, words[last]["end_s"]), 3)


def _transcript_words(root: Path, final: Path) -> list[dict]:
    path = root / ".work" / "transcripts" / f"{final.stem}.json"
    if not path.is_file():
        return []
    data = read_json(path)
    return [w for seg in data.get("segments", []) for w in seg.get("words", [])
            if isinstance(w.get("start_s"), (int, float)) and isinstance(w.get("end_s"), (int, float))]


def check_pick(start_s: float, end_s: float, duration_s: float, title: str, max_s: float = MAX_S) -> None:
    if start_s < 0 or end_s <= start_s:
        raise ValueError(f"'{title}': the end must come after the start")
    if end_s > duration_s + 0.05:
        raise ValueError(f"'{title}' ends at {end_s:.1f}s but the video is {duration_s:.1f}s long")
    if end_s - start_s > max_s:
        raise ValueError(f"'{title}' is {end_s - start_s:.0f}s, longer than the {max_s:.0f}s a reel may be")


# ------------------------------------------------------------------ the picture

def _frames(video: Path, start_s: float, length_s: float):
    """The stretch as small colour frames, SAMPLE_FPS a second: an array (frames, height, width, 3)."""
    import numpy as np

    w, h = GREY
    done = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{start_s:.3f}", "-t", f"{length_s:.3f}", "-i", str(video),
                           "-an", "-vf", f"fps={SAMPLE_FPS},scale={w}:{h}:flags=area", "-pix_fmt", "rgb24",
                           "-f", "rawvideo", "-"], capture_output=True)
    if done.returncode != 0:
        raise ValueError(f"cannot read the picture of {Path(video).name}")
    count = len(done.stdout) // (w * h * 3)
    return np.frombuffer(done.stdout[:count * w * h * 3], dtype=np.uint8).reshape(count, h, w, 3).astype(np.float32)


def has_banner(frame) -> bool:
    """A yellow house banner or tag across the lower part of the frame (rgb, any size). The presenter's
    shirt is a paler yellow and the set's sign is at the top, so neither counts."""
    h = frame.shape[0]
    low = frame[int(h * 0.72):]
    yellow = (low[..., 0] > 200) & (low[..., 1] > 165) & (low[..., 2] < 90) & (low[..., 0] - low[..., 2] > 130)
    return bool(yellow.any(axis=0).mean() >= 0.1)


def frame_kinds(frames, references: dict) -> list[str | None]:
    """For each frame: the house camera framing it shows ('centre', 'wide', ...), or None for a board,
    B-roll, a transition, or the presenter with a banner over them, which must be shown whole."""
    from pipeline.firstcut import name_angle

    kinds = []
    for frame in frames:
        if has_banner(frame) or not references:
            kinds.append(None)
            continue
        angle, _score = name_angle(_shrink(frame.mean(axis=2), (64, 36)), references)
        kinds.append(angle)
    return kinds


def segments(kinds: list, min_frames: int = 2) -> list[tuple]:
    """Runs of the same kind, [(first frame, end frame, kind)], with runs shorter than min_frames
    taken into the run before (a flash of a transition is not its own shot)."""
    runs: list[list] = []
    for i, kind in enumerate(kinds):
        if runs and runs[-1][2] == kind:
            runs[-1][1] = i + 1
        else:
            runs.append([i, i + 1, kind])
    merged: list[list] = []
    for run in runs:
        if merged and (run[1] - run[0] < min_frames or merged[-1][2] == run[2]):
            merged[-1][1] = run[1]
        else:
            merged.append(run)
    if len(merged) > 1 and merged[0][1] - merged[0][0] < min_frames:
        merged[1][0] = 0
        merged.pop(0)
    return [tuple(r) for r in merged]


def subject_x(frames) -> float | None:
    """Where across the frame the presenter is, 0 the left edge and 1 the right: the middle of where the
    picture moves. The set does not move; the presenter talks with their hands. None if nothing moves."""
    import numpy as np

    if len(frames) < 2:
        return None
    motion = np.abs(np.diff(frames, axis=0)).mean(axis=0)          # (h, w)
    motion[motion < 4.0] = 0.0                                       # camera noise
    column = motion.sum(axis=0)
    if column.max() <= 0:
        return None
    column = np.convolve(column, np.ones(9) / 9, mode="same")
    strong = column >= 0.5 * column.max()
    xs = np.arange(len(column))
    return float((xs[strong] * column[strong]).sum() / column[strong].sum() / (len(column) - 1))


def plan_picture(frames, references: dict, length_s: float) -> list[dict]:
    """For each stretch of the reel: the presenter cropped to 9:16 ('crop', with where they are across
    the frame), or the whole picture across the width over a blur ('fit') for boards, B-roll and
    banners. Times are in the reel's own time."""
    plan = []
    for i, j, kind in segments(frame_kinds(frames, references)):
        start = round(i / SAMPLE_FPS, 3)
        end = round(min(j / SAMPLE_FPS, length_s), 3) if j < len(frames) else round(length_s, 3)
        if kind is None:
            plan.append({"start_s": start, "end_s": end, "kind": "fit", "x": None, "angle": None})
        else:
            x = subject_x(frames[i:j].mean(axis=3))
            plan.append({"start_s": start, "end_s": end, "kind": "crop", "x": 0.5 if x is None else round(x, 3),
                         "angle": kind})
    return plan


def _shrink(frame, size: tuple):
    """A grey frame scaled down by averaging blocks (sizes that divide evenly)."""
    import numpy as np

    w, h = size
    fh, fw = frame.shape
    return frame[:fh // h * h, :fw // w * w].reshape(h, fh // h, w, fw // w).mean(axis=(1, 3)).astype(np.float32)


def crop_left(x: float, width: int, height: int) -> int:
    """The left edge of the 9:16 crop that centres x (a fraction of the width), kept inside the frame."""
    crop_w = int(round(height * REEL_SIZE[0] / REEL_SIZE[1]))
    left = int(round(x * width - crop_w / 2))
    return max(0, min(left, width - crop_w))


# ------------------------------------------------------------------ the captions

def caption_lines(words: list[dict], start_s: float, end_s: float) -> list[dict]:
    """The words inside the stretch in short groups, in the reel's own time: a new group after
    CAPTION_WORDS words, after CAPTION_MAX_S, or at a pause."""
    inside = sorted((w for w in words if w["start_s"] >= start_s - 0.05 and w["end_s"] <= end_s + 0.3
                     and str(w.get("word", "")).strip()), key=lambda w: w["start_s"])
    groups: list[list[dict]] = []
    for w in inside:
        if (groups and len(groups[-1]) < CAPTION_WORDS and w["start_s"] - groups[-1][-1]["end_s"] < CAPTION_GAP_S
                and w["end_s"] - groups[-1][0]["start_s"] <= CAPTION_MAX_S):
            groups[-1].append(w)
        else:
            groups.append([w])
    length = end_s - start_s
    lines = []
    for n, group in enumerate(groups):
        a = max(group[0]["start_s"] - start_s, 0.0)
        b = min(group[-1]["end_s"] - start_s + 0.15, length)
        if n + 1 < len(groups):
            b = min(b, groups[n + 1][0]["start_s"] - start_s)          # never two at once
        if b > a:
            lines.append({"start_s": round(a, 2), "end_s": round(b, 2),
                          "text": " ".join(str(w["word"]).strip() for w in group)})
    return lines


def _clock(seconds: float, sep: str) -> str:
    centis = int(round(seconds * 100))
    h, rest = divmod(centis, 360000)
    m, rest = divmod(rest, 6000)
    s, c = divmod(rest, 100)
    return f"{h}:{m:02d}:{s:02d}.{c:02d}" if sep == "." else f"{h:02d}:{m:02d}:{s:02d},{c * 10:03d}"


def srt(lines: list[dict]) -> str:
    return "".join(f"{n}\n{_clock(l['start_s'], ',')} --> {_clock(l['end_s'], ',')}\n{l['text']}\n\n"
                   for n, l in enumerate(lines, start=1))


def ass(lines: list[dict]) -> str:
    w, h = REEL_SIZE
    head = ("[Script Info]\nScriptType: v4.00+\nWrapStyle: 0\nScaledBorderAndShadow: yes\n"
            f"PlayResX: {w}\nPlayResY: {h}\n\n[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
            "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
            "MarginR, MarginV, Encoding\n"
            f"Style: Reel,{CAPTION_FONT},{CAPTION_SIZE},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,"
            f"1,7,3,2,80,80,{CAPTION_BOTTOM},178\n\n[Events]\n"
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    body = "".join(f"Dialogue: 0,{_clock(l['start_s'], '.')},{_clock(l['end_s'], '.')},Reel,,0,0,0,,"
                   f"{l['text'].replace(chr(10), ' ').replace('{', '(').replace('}', ')')}\n" for l in lines)
    return head + body


# ------------------------------------------------------------------ rendering

def _filter_path(path: Path) -> str:
    return str(Path(path).resolve()).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def filter_graph(plan: list[dict], width: int, height: int, captions: Path | None) -> str:
    """One ffmpeg filter graph: the presenter crop, switching left edge from shot to shot; the whole
    picture over a blur for the other shots; the captions on top."""
    w, h = REEL_SIZE
    crop_w = int(round(height * w / h)) // 2 * 2
    crops = [p for p in plan if p["kind"] == "crop"]
    x = str(crop_left(0.5, width, height))
    for p in reversed(crops):
        x = f"if(lt(t,{p['end_s']:.3f})*gte(t,{p['start_s']:.3f}),{crop_left(p['x'], width, height)},{x})"
    fits = [p for p in plan if p["kind"] == "fit"]
    parts = [f"[0:v]split=3[a][b][c]",
             f"[a]crop={crop_w}:{height}:x='{x}':y=0,scale={w}:{h}:flags=lanczos,setsar=1[crop]",
             f"[b]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},gblur=sigma=40,eq=brightness=-0.08[bg]",
             f"[c]scale={w}:-2:flags=lanczos[fg]",
             "[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1[fit]"]
    if fits:
        enable = "+".join(f"between(t,{p['start_s']:.3f},{p['end_s'] - 0.001:.3f})" for p in fits)
        parts.append(f"[crop][fit]overlay=0:0:enable='{enable}'[pic]")
    else:
        parts.append("[fit]nullsink")
        parts.append("[crop]null[pic]")
    parts.append(f"[pic]ass='{_filter_path(captions)}',format=yuv420p[v]" if captions else "[pic]format=yuv420p[v]")
    return ";\n".join(parts)


def render_reel(video: Path, start_s: float, end_s: float, plan: list[dict], captions: list[dict], out: Path,
                info: dict) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        subs = Path(folder) / "captions.ass"
        subs.write_text(ass(captions), encoding="utf-8")
        script = Path(folder) / "graph.txt"
        script.write_text(filter_graph(plan, info["width"], info["height"], subs if captions else None), encoding="utf-8")
        args = ["ffmpeg", "-y", "-v", "error", "-ss", f"{start_s:.3f}", "-t", f"{end_s - start_s:.3f}", "-i", str(video),
                "-/filter_complex", str(script), "-map", "[v]"]
        if info.get("audio_channels"):
            args += ["-map", "0:a:0", "-c:a", "aac", "-b:a", "192k", "-ac", "2"]
        args += ["-c:v", "libx264", "-preset", "medium", "-crf", "18", "-r", f"{info['fps']:g}",
                 "-movflags", "+faststart", str(out)]
        done = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise ValueError(f"ffmpeg could not render {out.name}: {done.stderr.strip()[-400:]}")
    return out


# ------------------------------------------------------------------ the command

def _file_stem(number: int, title: str) -> str:
    safe = re.sub(r'[\\/:*?"<>|]+', " ", title).strip() or "reel"
    return f"{number:02d} {safe[:60]}"


def _picks(root: Path) -> list[dict]:
    picks = read_json(root / ".work" / "reels" / "picks.json")
    if not isinstance(picks, list) or not picks:
        raise ValueError("picks.json holds no reels")
    return picks


def _final(root: Path) -> Path:
    finals = _videos_in(root / "5-final")
    if not finals:
        raise FileNotFoundError("put the finished render in 5-final/ first")
    return finals[0]


def write_captions(root: Path) -> list[Path]:
    """Snap each pick onto the words and write its captions for proofreading; the snapped times go
    back into picks.json."""
    final = _final(root)
    info = probe_video(str(final))
    words = _transcript_words(root, final)
    if not words:
        raise FileNotFoundError(f"transcribe {final.name} first: there are no words to caption")
    picks, written = _picks(root), []
    for number, pick in enumerate(picks, start=1):
        start, end = snap(words, float(pick["start_s"]), float(pick["end_s"]))
        check_pick(start, end, info["duration_s"], str(pick["title"]))
        if (start, end) != (float(pick["start_s"]), float(pick["end_s"])):
            print(f"{pick['title']}: moved onto the words, {pick['start_s']}-{pick['end_s']} -> {start}-{end}")
        pick["start_s"], pick["end_s"] = start, end
        path = root / ".work" / "reels" / f"{number:02d}-captions.json"
        write_json(path, {"title": pick["title"], "start_s": start, "end_s": end,
                          "lines": caption_lines(words, start, end)})
        written.append(path)
    write_json(root / ".work" / "reels" / "picks.json", picks)
    return written


def render_all(root: Path) -> list[Path]:
    from pipeline.firstcut import house_angles

    final = _final(root)
    info = probe_video(str(final))
    references = house_angles()
    out_dir = root / "out" / "reels"
    out_dir.mkdir(parents=True, exist_ok=True)
    picks, made = _picks(root), []
    notes = [f"# Reels from {final.name}\n",
             f"Each is a finished {REEL_SIZE[0]}x{REEL_SIZE[1]} MP4 with the captions burned in; the .srt beside it "
             "has the same captions.\n"]
    for number, pick in enumerate(picks, start=1):
        start, end = float(pick["start_s"]), float(pick["end_s"])
        check_pick(start, end, info["duration_s"], str(pick["title"]))
        caps_file = root / ".work" / "reels" / f"{number:02d}-captions.json"
        lines = read_json(caps_file)["lines"] if caps_file.is_file() else []
        plan = plan_picture(_frames(final, start, end - start), references, end - start)
        stem = _file_stem(number, str(pick["title"]))
        made.append(render_reel(final, start, end, plan, lines, out_dir / f"{stem}.mp4", info))
        (out_dir / f"{stem}.srt").write_text(srt(lines), encoding="utf-8")
        cropped = sum(p["end_s"] - p["start_s"] for p in plan if p["kind"] == "crop")
        notes.append(f"- **{stem}.mp4**: {start:.1f}s to {end:.1f}s ({end - start:.0f}s), {len(plan)} shots, "
                     f"{cropped:.0f}s framed on the presenter, the rest shown whole. "
                     + ("Captions: " + str(len(lines)) + " lines." if lines else "No captions: none were written.")
                     + (f" {pick.get('reason', '')}" if pick.get("reason") else ""))
    (out_dir / "reels.md").write_text("\n".join(notes) + "\n", encoding="utf-8")
    return made


def main(argv: list[str]) -> int:
    utf8_stdout()
    if len(argv) != 2 or argv[0] not in ("captions", "render"):
        print("usage: python -m pipeline.reels captions <video folder>\n"
              "       python -m pipeline.reels render <video folder>")
        return 2
    try:
        root = open_video(Path(argv[1]))
        if argv[0] == "captions":
            written = write_captions(root)
            print(f"captions for {len(written)} reels written to {written[0].parent}: proofread them, then render")
        else:
            made = render_all(root)
            print(f"{len(made)} reels written to {made[0].parent}")
    except FileNotFoundError as error:
        print(error if error.filename is None else f"cannot find {error.filename}")
        return 1
    except (ValueError, KeyError, TypeError) as error:
        print(f"cannot make the reels: {error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
