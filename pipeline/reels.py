"""Vertical timelines cut from the finished video, one per reel."""

import re
import sys
from pathlib import Path

from pipeline.job import read_json, utf8_stdout
from pipeline.sequence import write_sequence
from pipeline.video import _videos_in, open_video
from pipeline.xmeml import probe_video

REEL_SIZE = (1080, 1920)


def build_reel(video: str, start_s: float, end_s: float, xml_out: Path, title: str,
               probe=probe_video, max_s: float = 180.0) -> None:
    """A 1080x1920 timeline of one stretch of the video, scaled so the picture fills the height.

    The sides are cropped; the editor moves the picture left or right to keep the subject in frame.
    """
    info = probe(video)
    if start_s < 0 or end_s <= start_s:
        raise ValueError(f"'{title}': the end must come after the start")
    if end_s > info["duration_s"] + 0.05:
        raise ValueError(f"'{title}' ends at {end_s:.1f}s but the video is {info['duration_s']:.1f}s long")
    if end_s - start_s > max_s:
        raise ValueError(f"'{title}' is {end_s - start_s:.0f}s, longer than the {max_s:.0f}s a reel may be")
    length = end_s - start_s
    fill_height = round(REEL_SIZE[1] / info["height"] * 100, 2)
    picture = [{"path": str(video), "start_s": 0.0, "end_s": length, "source_in_s": start_s,
                "size": (info["width"], info["height"]), "scale": fill_height}]
    sound = [{"path": str(video), "start_s": 0.0, "end_s": length, "source_in_s": start_s,
              "channels": min(info["audio_channels"], 2)}] if info.get("audio_channels") else []
    write_sequence(xml_out, title, info["fps"], REEL_SIZE[0], REEL_SIZE[1], picture, sound)


def _file_name(number: int, title: str) -> str:
    safe = re.sub(r'[\\/:*?"<>|]+', " ", title).strip() or "reel"
    return f"{number:02d} {safe[:60]}.xml"


def main(argv: list[str]) -> int:
    """Write one timeline per pick in <video>/.work/reels/picks.json, from the render in 5-final/."""
    utf8_stdout()
    if len(argv) != 1:
        print("usage: python -m pipeline.reels <video folder>")
        return 2
    try:
        root = open_video(Path(argv[0]))
        finals = _videos_in(root / "5-final")
        if not finals:
            print("put the finished render in 5-final/ first")
            return 1
        picks = read_json(root / ".work" / "reels" / "picks.json")
        if not isinstance(picks, list) or not picks:
            print("picks.json holds no reels")
            return 1
        out = root / "out" / "reels"
        lines = [f"# Reels from {finals[0].name}\n"]
        for number, pick in enumerate(picks, start=1):
            target = out / _file_name(number, str(pick["title"]))
            build_reel(str(finals[0]), float(pick["start_s"]), float(pick["end_s"]), target, str(pick["title"]))
            lines.append(f"- **{target.name}**: {pick['start_s']:.1f}s to {pick['end_s']:.1f}s "
                         f"({pick['end_s'] - pick['start_s']:.0f}s). {pick.get('reason', '')}".rstrip())
        (out / "reels.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    except FileNotFoundError as error:
        print(f"cannot find {error.filename or error}")
        return 1
    except (ValueError, KeyError, TypeError) as error:
        print(f"cannot write the reels: {error}")
        return 1
    print(f"{len(picks)} reels written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
