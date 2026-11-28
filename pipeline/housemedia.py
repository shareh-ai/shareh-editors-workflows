"""The house-style frames and sounds, kept on the shared asset library instead of in git.

The shareh-house-style skill's `examples/` (frames from the team's finished videos) and `assets/` (the board
plate and the sound effects) are too large for the repository. The lead puts them on the shared library once
(`publish`); setup copies them onto each laptop (`install`). Neither ever overwrites a file already there.

    python -m pipeline.housemedia install config.json
    python -m pipeline.housemedia publish config.json
"""

import shutil
import sys
from pathlib import Path

from pipeline.config import load_config
from pipeline.job import utf8_stdout

HOUSE_SKILL = Path(__file__).resolve().parent.parent / ".claude" / "skills" / "shareh-house-style"
LIBRARY_FOLDER = "shareh-house-style"
PARTS = ("examples", "assets")
# What the tools cannot work without: the board, the sounds, and the framings the first cut recognises.
REQUIRED = (
    "assets/board/board-plate.png",
    "assets/sfx/whoosh.wav",
    "assets/sfx/swoosh-short.wav",
    "assets/sfx/pop.wav",
    "assets/sfx/pop-in.wav",
    "examples/presenter-plain.jpg",
)


def library_copy(asset_library: Path) -> Path:
    return Path(asset_library) / LIBRARY_FOLDER


def missing(house: Path = HOUSE_SKILL) -> list[str]:
    """The required files not yet on this laptop."""
    return [name for name in REQUIRED if not (Path(house) / name).is_file()]


def copy_new(source: Path, target: Path) -> int:
    """Copies the files of `source`'s parts that `target` lacks. Returns how many were copied."""
    copied = 0
    for part in PARTS:
        root = Path(source) / part
        if not root.is_dir():
            continue
        for file in sorted(p for p in root.rglob("*") if p.is_file()):
            dest = Path(target) / part / file.relative_to(root)
            if dest.exists():
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(file, dest)
            copied += 1
    return copied


def install(asset_library: Path, house: Path = HOUSE_SKILL) -> str:
    source = library_copy(asset_library)
    if not source.is_dir():
        raise FileNotFoundError(f"{source} does not exist. Ask the lead to run "
                                f"`python -m pipeline.housemedia publish config.json` on their laptop.")
    copied = copy_new(source, house)
    still = missing(house)
    if still:
        raise FileNotFoundError(f"{source} lacks: " + ", ".join(still))
    return f"house-style frames and sounds ready ({copied} copied from {source})"


def publish(asset_library: Path, house: Path = HOUSE_SKILL) -> str:
    still = missing(house)
    if still:
        raise FileNotFoundError(f"this laptop lacks: " + ", ".join(still))
    target = library_copy(asset_library)
    copied = copy_new(house, target)
    return f"{copied} files copied to {target}"


def main(argv: list[str]) -> int:
    utf8_stdout()
    if len(argv) != 2 or argv[0] not in ("install", "publish"):
        print("usage: python -m pipeline.housemedia install|publish config.json")
        return 2
    try:
        config = load_config(Path(argv[1]))
        action = install if argv[0] == "install" else publish
        print(action(config.asset_library))
    except (ValueError, OSError) as error:
        print(error)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
