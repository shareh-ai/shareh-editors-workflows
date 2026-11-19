"""The asset catalog: every usable file in the team's library, with a note on when to use it."""

import sys
from pathlib import Path

from pipeline.job import read_json, write_json

KINDS = {
    ".mogrt": "mogrt",
    ".cube": "lut",
    ".wav": "sound", ".mp3": "sound", ".aif": "sound",
    ".png": "image", ".jpg": "image", ".jpeg": "image", ".psd": "image",
    ".mov": "shot", ".mp4": "shot", ".mxf": "shot",
    ".otf": "font", ".ttf": "font",
}


def scan_library(root: Path, previous: list[dict] | None = None) -> list[dict]:
    root = Path(root)
    if not root.is_dir():
        raise FileNotFoundError(f"cannot reach the asset library at {root}")
    notes = {asset["id"]: asset.get("use_when", "") for asset in previous or []}
    catalog = []
    for path in root.rglob("*"):
        kind = KINDS.get(path.suffix.lower())
        if kind is None or not path.is_file():
            continue
        asset_id = path.relative_to(root).as_posix()
        catalog.append({"id": asset_id, "kind": kind, "path": str(path), "name": path.stem,
                        "use_when": notes.get(asset_id, "")})
    return sorted(catalog, key=lambda asset: asset["id"])


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: python -m pipeline.assets <library_root> <out_json>")
        return 2
    root, out = Path(argv[0]), Path(argv[1])
    previous = read_json(out) if out.is_file() else None
    try:
        catalog = scan_library(root, previous)
    except FileNotFoundError as error:
        print(error)
        return 1
    write_json(out, catalog)
    print(f"{len(catalog)} assets written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
