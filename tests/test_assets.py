import json

import pytest

from pipeline.assets import main, scan_library


@pytest.fixture
def library(tmp_path):
    root = tmp_path / "asset library"
    for rel in ("mogrt/lower third.mogrt", "luts/course.cube", "sfx/whoosh.wav",
                "boards/فيزياء/board 01.png", "notes.docx"):
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"")
    return root


def test_kinds_and_ids(library):
    cat = {a["id"]: a["kind"] for a in scan_library(library)}
    assert cat == {"mogrt/lower third.mogrt": "mogrt", "luts/course.cube": "lut",
                   "sfx/whoosh.wav": "sound", "boards/فيزياء/board 01.png": "image"}


def test_entry_has_path_name_and_empty_note(library):
    lut = next(a for a in scan_library(library) if a["kind"] == "lut")
    assert lut == {"id": "luts/course.cube", "kind": "lut", "path": str(library / "luts" / "course.cube"),
                   "name": "course", "use_when": ""}


def test_sorted_by_id(library):
    ids = [a["id"] for a in scan_library(library)]
    assert ids == sorted(ids)


def test_same_file_name_in_two_folders_kept_apart(library):
    (library / "sfx2").mkdir()
    (library / "sfx2" / "whoosh.wav").write_bytes(b"")
    ids = [a["id"] for a in scan_library(library)]
    assert "sfx/whoosh.wav" in ids and "sfx2/whoosh.wav" in ids


def test_rescan_keeps_hand_written_notes(library):
    first = scan_library(library)
    first[0]["use_when"] = "main look for every course"
    again = scan_library(library, previous=first)
    assert again[0]["use_when"] == "main look for every course"
    assert again[1]["use_when"] == ""


def test_unknown_files_are_skipped(library):
    (library / "readme.txt").write_text("x")
    assert all(not a["path"].endswith((".txt", ".docx")) for a in scan_library(library))


def test_extension_case_does_not_matter(library):
    (library / "luts" / "NIGHT.CUBE").write_bytes(b"")
    assert {"luts/NIGHT.CUBE": "lut"}.items() <= {a["id"]: a["kind"] for a in scan_library(library)}.items()


def test_video_and_font_kinds(library):
    (library / "shots").mkdir()
    (library / "shots" / "atom.mov").write_bytes(b"")
    (library / "fonts").mkdir()
    (library / "fonts" / "Cairo.ttf").write_bytes(b"")
    cat = {a["id"]: a["kind"] for a in scan_library(library)}
    assert cat["shots/atom.mov"] == "shot"
    assert cat["fonts/Cairo.ttf"] == "font"


def test_missing_library_raises_with_path(tmp_path):
    with pytest.raises(FileNotFoundError, match="no such library"):
        scan_library(tmp_path / "no such library")


def test_main_rescans_and_keeps_notes_in_existing_file(library, tmp_path):
    out = tmp_path / "out dir" / "assets.json"
    out.parent.mkdir()
    assert main([str(library), str(out)]) == 0
    catalog = json.loads(out.read_text(encoding="utf-8"))
    catalog[0]["use_when"] = "physics boards"
    out.write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")
    (library / "sfx" / "pop.wav").write_bytes(b"")
    assert main([str(library), str(out)]) == 0
    again = json.loads(out.read_text(encoding="utf-8"))
    assert again[0]["use_when"] == "physics boards"
    assert "sfx/pop.wav" in [a["id"] for a in again]
    assert "فيزياء" in out.read_text(encoding="utf-8")
