"""Join finished videos into one timeline, back to back, for a long YouTube video."""

import sys
from pathlib import Path

from pipeline.job import utf8_stdout
from pipeline.sequence import write_sequence
from pipeline.xmeml import probe_video


def build_joined(videos: list, xml_out: Path, name: str, probe=probe_video) -> dict:
    """The first video sets the frame size and rate. Returns a summary with anything worth checking."""
    if len(videos) < 2:
        raise ValueError("joining needs at least two videos")
    infos = [probe(path) for path in videos]
    fps, size = infos[0]["fps"], (infos[0]["width"], infos[0]["height"])
    video, audio, notes, joins = [], [], [], []
    at = 0.0
    for path, info in zip(videos, infos):
        short = Path(str(path).replace("\\", "/")).name
        own = (info["width"], info["height"])
        if own != size:
            notes.append(f"{short} is {own[0]}x{own[1]}, scaled to fit {size[0]}x{size[1]}")
        if abs(info["fps"] - fps) > 0.01:
            notes.append(f"{short} is {info['fps']:g} fps in a {fps:g} fps timeline: check its motion")
        end = at + info["duration_s"]
        video.append({"path": str(path), "start_s": at, "end_s": end, "source_in_s": 0.0, "media_s": info["duration_s"], "size": own})
        if info.get("audio_channels"):
            audio.append({"path": str(path), "start_s": at, "end_s": end, "source_in_s": 0.0, "media_s": info["duration_s"],
                          "channels": min(info["audio_channels"], 2)})
        else:
            notes.append(f"{short} has no sound")
        at = end
        joins.append(at)
    write_sequence(xml_out, name, fps, size[0], size[1], video, audio)
    return {"videos": len(videos), "duration_s": at, "joins_at_s": joins[:-1], "size": size, "notes": notes}


def main(argv: list[str]) -> int:
    utf8_stdout()
    if len(argv) < 4:
        print("usage: python -m pipeline.youtube <out.xml> <name> <video 1> <video 2> [...]")
        return 2
    try:
        summary = build_joined(argv[2:], Path(argv[0]), argv[1])
    except (ValueError, OSError, KeyError) as error:
        print(f"cannot join: {error}")
        return 1
    print(f"{summary['videos']} videos joined, {summary['duration_s']:.1f}s, written to {argv[0]}")
    print("joins at: " + ", ".join(f"{t:.2f}s" for t in summary["joins_at_s"]))
    for note in summary["notes"]:
        print("check: " + note)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
