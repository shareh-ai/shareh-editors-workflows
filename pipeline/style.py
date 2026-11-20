"""Measure a finished video the team is happy with: pacing, loudness, and frames to look at.

The style agent reads these numbers and frames from several reference videos and writes
style/style-profile.md, which the other agents and the reviewer follow.
"""

import re
import subprocess
import sys
from pathlib import Path

from pipeline.job import utf8_stdout, write_json
from pipeline.xmeml import probe_video


def parse_scene_times(ffmpeg_output: str) -> list[float]:
    """Times where the picture changes, from ffmpeg's showinfo lines."""
    return [float(value) for value in re.findall(r"showinfo.*?pts_time:([0-9.]+)", ffmpeg_output)]


def parse_loudness(ffmpeg_output: str) -> dict:
    """Overall loudness from the summary ffmpeg's ebur128 prints at the end."""
    summary = ffmpeg_output.split("Summary:")[-1] if "Summary:" in ffmpeg_output else ""
    loud = re.search(r"I:\s*(-?[0-9.]+)\s*LUFS", summary)
    spread = re.search(r"LRA:\s*(-?[0-9.]+)\s*LU", summary)
    return {"integrated_lufs": float(loud.group(1)) if loud else None,
            "range_lu": float(spread.group(1)) if spread else None}


def shot_stats(change_times: list[float], duration_s: float) -> dict:
    edges = [0.0] + sorted(t for t in change_times if 0 < t < duration_s) + [duration_s]
    lengths = [b - a for a, b in zip(edges, edges[1:])]
    return {"shots": len(lengths), "average_shot_s": round(sum(lengths) / len(lengths), 2),
            "shortest_shot_s": round(min(lengths), 2), "longest_shot_s": round(max(lengths), 2),
            "changes_per_minute": round((len(lengths) - 1) / duration_s * 60, 2)}


def _ffmpeg(args: list[str]) -> str:
    done = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    return done.stderr


def measure(video: Path, frames_dir: Path, frames: int = 8) -> dict:
    info = probe_video(str(video))
    changes = parse_scene_times(_ffmpeg(["-i", str(video), "-an", "-vf", "select='gt(scene,0.3)',showinfo",
                                         "-f", "null", "-"]))
    loud = parse_loudness(_ffmpeg(["-i", str(video), "-vn", "-af", "ebur128", "-f", "null", "-"]))
    frames_dir.mkdir(parents=True, exist_ok=True)
    saved = []
    for index in range(frames):
        at = info["duration_s"] * (index + 0.5) / frames
        target = frames_dir / f"{index + 1:02d} at {int(at)}s.jpg"
        _ffmpeg(["-y", "-ss", f"{at:.2f}", "-i", str(video), "-frames:v", "1", "-vf", "scale=960:-2", str(target)])
        if target.is_file():
            saved.append(str(target))
    return {"video": str(video), "duration_s": round(info["duration_s"], 2), "fps": info["fps"],
            "size": [info["width"], info["height"]], **shot_stats(changes, info["duration_s"]), **loud,
            "frames": saved}


def main(argv: list[str]) -> int:
    """measure <video> [...]: write style/measurements/<name>.json and style/frames/<name>/ for each."""
    utf8_stdout()
    if len(argv) < 2 or argv[0] != "measure":
        print("usage: python -m pipeline.style measure <reference video> [<another> ...]")
        return 2
    for name in argv[1:]:
        video = Path(name)
        if not video.is_file():
            print(f"cannot find {video}")
            return 1
        try:
            result = measure(video, Path("style") / "frames" / video.stem)
        except (ValueError, OSError) as error:
            print(f"cannot measure {video.name}: {error}")
            return 1
        target = Path("style") / "measurements" / f"{video.stem}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        write_json(target, result)
        print(f"{video.name}: {result['shots']} shots, average {result['average_shot_s']}s, "
              f"loudness {result['integrated_lufs']} LUFS, {len(result['frames'])} frames saved")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
