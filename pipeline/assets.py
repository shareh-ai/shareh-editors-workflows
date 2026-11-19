"""The asset catalog: every usable file in the team's library, with a note on when to use it."""

import sys
from pathlib import Path

from pipeline.job import read_json, utf8_stdout, write_json

KINDS = {
    ".mogrt": "mogrt",
    ".cube": "lut",
    ".wav": "sound", ".mp3": "sound", ".aif": "sound",
    ".png": "image", ".jpg": "image", ".jpeg": "image", ".psd": "image",
    ".mov": "shot", ".mp4": "shot", ".mxf": "shot",
    ".otf": "font", ".ttf": "font",
}


def _is_catalog_row(row: object) -> bool:
    return isinstance(row, dict) and isinstance(row.get("id"), str)


def scan_library(root: Path, previous: list[dict] | None = None) -> list[dict]:
    root = Path(root)
    if not root.is_dir():
        raise FileNotFoundError(f"cannot reach the asset library at {root}")
    notes = {row["id"]: row.get("use_when", "") for row in previous or [] if _is_catalog_row(row)}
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
    utf8_stdout()
    if len(argv) != 2:
        print("usage: python -m pipeline.assets <library_root> <out_json>")
        return 2
    root, out = Path(argv[0]), Path(argv[1])
    previous = None
    if out.is_file():
        # The existing file may hold hand-written notes; never overwrite one we cannot read.
        try:
            previous = read_json(out)
        except ValueError:
            previous = None
        if not isinstance(previous, list) or not all(_is_catalog_row(row) for row in previous):
            print(f"{out} is not an asset catalog; move it away or pick another output file")
            return 1
    try:
        catalog = scan_library(root, previous)
    except FileNotFoundError as error:
        print(error)
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    write_json(out, catalog)
    print(f"{len(catalog)} assets written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
