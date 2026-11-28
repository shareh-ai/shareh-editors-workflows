"""One folder per video: what the editor fills, what Claude hands back, and where the work stands.

    <video name>/
      1-raw/        camera files
      2-assets/     things made for this video: board pictures, VFX and 3D shots
      3-notes.md    instructor name and title, course, special requests
      4-comments/   the lead's comments, one file per round
      5-final/      the finished render, added after sign-off
      out/          timelines and reports for the editor
      .work/        Claude's working files
"""

import re
import shutil
import sys
from pathlib import Path

from pipeline.assets import scan_library
from pipeline.job import read_json, utf8_stdout, write_json

FOLDERS = ("1-raw", "2-assets", "4-comments", "5-final", "out", ".work")
VIDEO_TYPES = {".mp4", ".mov", ".mxf", ".mkv", ".avi", ".m4v"}
SOUND_TYPES = {".wav", ".mp3", ".m4a", ".aif", ".aiff", ".flac"}   # a separate sound recorder
NOTES = """# Notes for this video

Fill these in before the first cut. Claude never invents a name or a title.

- Instructor name (as it should appear on screen):
- Title on screen:
- Course and lesson:
- Language spoken:
- Special requests:
"""


def create_video(videos_dir: Path, name: str) -> Path:
    root = Path(videos_dir) / name
    root.mkdir(parents=True, exist_ok=False)
    for folder in FOLDERS:
        (root / folder).mkdir()
    (root / "3-notes.md").write_text(NOTES, encoding="utf-8")
    return root


def open_video(root: Path) -> Path:
    root = Path(root)
    if not (root / "1-raw").is_dir() or not (root / "out").is_dir():
        raise FileNotFoundError(f"{root} is not a video folder (start one with /shareh-cut)")
    return root


def _videos_in(folder: Path) -> list[Path]:
    return sorted((p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_TYPES),
                  key=lambda p: p.name.lower())


def raw_files(video: Path) -> list[Path]:
    return _videos_in(Path(video) / "1-raw")


def sound_files(video: Path) -> list[Path]:
    """Recordings from a separate sound recorder in 1-raw/, such as a Zoom."""
    folder = Path(video) / "1-raw"
    return sorted((p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in SOUND_TYPES),
                  key=lambda p: p.name.lower()) if folder.is_dir() else []


def _rounds(video: Path) -> list[int]:
    found = []
    for path in (Path(video) / "out").glob("round-*.xml"):
        match = re.fullmatch(r"round-(\d+)\.xml", path.name)
        if match:
            found.append(int(match.group(1)))
    return sorted(found)


def latest_timeline(video: Path) -> Path | None:
    """The newest timeline Claude handed back: the highest round, else the first cut."""
    out = Path(video) / "out"
    rounds = _rounds(video)
    if rounds:
        return out / f"round-{rounds[-1]}.xml"
    first = out / "first-cut.xml"
    return first if first.is_file() else None


def status(video: Path) -> dict:
    video = Path(video)
    raw = [p.name for p in raw_files(video) + sound_files(video)]
    rounds = _rounds(video)
    final = [p.name for p in _videos_in(video / "5-final")]
    latest = latest_timeline(video)
    if final:
        stage = "final render in place"
    elif rounds:
        stage = f"round {rounds[-1]} done"
    elif latest is not None:
        stage = "first cut done, waiting for comments"
    elif raw:
        stage = "ready for the first cut"
    else:
        stage = "waiting for raw footage"
    return {"name": video.name, "stage": stage, "raw": raw, "rounds": len(rounds),
            "latest": latest.name if latest else None, "final": final}


def start_round(video: Path) -> Path:
    """Open the working folder for the next round of changes, based on the newest timeline."""
    video = Path(video)
    base = latest_timeline(video)
    if base is None:
        raise FileNotFoundError("there is no first cut yet: run /shareh-cut first")
    rounds = _rounds(video)
    number = (rounds[-1] if rounds else 0) + 1
    job = video / ".work" / f"round-{number}"
    if job.exists():
        raise FileExistsError(f"round {number} was started but not finished: continue it in {job}, "
                              f"or delete that folder to start it again")
    job.mkdir(parents=True)
    write_json(job / "round.json", {"round": number, "based_on": base.name})
    return job


def finish_round(video: Path, number: int) -> list[Path]:
    """Copy the round's timeline and report into out/, where the editor picks them up."""
    video = Path(video)
    job = video / ".work" / f"round-{number}"
    timeline = job / f"round-{number} - Claude.xml"
    if not timeline.is_file():
        raise FileNotFoundError(f"round {number} has not written its timeline yet")
    handed = [video / "out" / f"round-{number}.xml"]
    shutil.copyfile(timeline, handed[0])
    for name, out in (("report.md", f"round-{number}-report.md"),
                      ("reference-review.md", f"round-{number}-reference-review.md")):
        if (job / name).is_file():
            handed.append(video / "out" / out)
            shutil.copyfile(job / name, handed[-1])
    return handed


HOUSE_ASSETS = Path(__file__).resolve().parent.parent / ".claude" / "skills" / "shareh-house-style" / "assets"
HOUSE_NOTES = {
    "board/board-plate.png": "The house board: the empty slate in its gold frame, full screen. Every board state is "
                             "drawn on it (place_board does this). Taken from a finished video until the team's "
                             "original board file is in the library.",
    "sfx/whoosh.wav": "Whoosh (CC0, see assets/sfx/CREDITS.md) for a switch between the presenter, a full-screen "
                      "board and B-roll, about -18 dB. The editor's choice: the finished videos do not confirm effects.",
    "sfx/swoosh-short.wav": "A shorter, lighter swoosh (CC0) for the same switches when the whoosh feels too big.",
    "sfx/pop.wav": "Soft pop (CC0) when a banner or tag arrives, about -22 dB. The editor's choice; never on every "
                   "board element.",
    "sfx/pop-in.wav": "Tiny pop (CC0) for each element appearing on a board (arrow, label, picture, highlight), "
                      "about -28 dB, well under the voice. The editor asked for these on 2026-11-27.",
}


def scan_assets(library: Path, video: Path, previous: list[dict] | None = None) -> list[dict]:
    """The shared library, the house assets (ids start with house/, see the shareh-house-style skill),
    and this video's own assets (ids start with video/)."""
    catalog = scan_library(library, previous)
    if HOUSE_ASSETS.is_dir():
        for asset in scan_library(HOUSE_ASSETS):
            asset["use_when"] = HOUSE_NOTES.get(asset["id"], "house asset")
            asset["id"] = "house/" + asset["id"]
            catalog.append(asset)
    own_folder = Path(video) / "2-assets"
    notes = {row["id"]: row.get("use_when", "") for row in previous or []
             if isinstance(row, dict) and isinstance(row.get("id"), str)}
    for asset in scan_library(own_folder):
        asset["id"] = "video/" + asset["id"]
        asset["use_when"] = notes.get(asset["id"], "made for this video")
        catalog.append(asset)
    return catalog


def main(argv: list[str]) -> int:
    utf8_stdout()
    usage = ("usage: python -m pipeline.video new <videos_dir> <name>\n"
             "       python -m pipeline.video list <videos_dir>\n"
             "       python -m pipeline.video status <video>\n"
             "       python -m pipeline.video assets <video> <library> <master_catalog.json> <out.json>\n"
             "       python -m pipeline.video start-round <video>\n"
             "       python -m pipeline.video finish-round <video> <number>")
    try:
        if len(argv) == 3 and argv[0] == "new":
            root = create_video(Path(argv[1]), argv[2])
            print(f"created {root}\nfill these in, then say done:\n"
                  f"  1-raw/       the camera files\n"
                  f"  2-assets/    board pictures, VFX and 3D shots made for this video\n"
                  f"  3-notes.md   instructor name and title, course, special requests")
        elif len(argv) == 2 and argv[0] == "list":
            folder = Path(argv[1])
            videos = sorted(p for p in folder.iterdir() if (p / "1-raw").is_dir()) if folder.is_dir() else []
            if not videos:
                print("no videos yet")
            for path in videos:
                print(f"{path.name}: {status(path)['stage']}")
        elif len(argv) == 2 and argv[0] == "status":
            info = status(open_video(Path(argv[1])))
            print(f"{info['name']}: {info['stage']}\n"
                  f"  raw files: {', '.join(info['raw']) or 'none'}\n"
                  f"  newest timeline: {info['latest'] or 'none'}\n"
                  f"  final render: {', '.join(info['final']) or 'none'}")
        elif len(argv) == 5 and argv[0] == "assets":
            video, library, master, out = open_video(Path(argv[1])), Path(argv[2]), Path(argv[3]), Path(argv[4])
            previous = read_json(master) if master.is_file() else None
            shared = scan_library(library, previous)
            master.parent.mkdir(parents=True, exist_ok=True)
            write_json(master, shared)
            catalog = scan_assets(library, video, previous)
            write_json(out, catalog)
            print(f"{len(catalog)} assets: {len(shared)} shared, {len(catalog) - len(shared)} made for this video")
        elif len(argv) == 2 and argv[0] == "start-round":
            print(start_round(open_video(Path(argv[1]))))
        elif len(argv) == 3 and argv[0] == "finish-round":
            for path in finish_round(open_video(Path(argv[1])), int(argv[2])):
                print(path)
        else:
            print(usage)
            return 2
    except FileExistsError as error:
        text = str(error)
        print(text if "round" in text else f"{argv[2] if len(argv) > 2 else 'that video'} already exists")
        return 1
    except (FileNotFoundError, ValueError) as error:
        print(error)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
