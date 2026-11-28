import pytest

from pipeline import housemedia


def make_house(root):
    for name in housemedia.REQUIRED + ("examples/board-empty.jpg",):
        f = root / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(name.encode())


def test_publish_then_install_brings_every_file(tmp_path):
    lead, editor, library = tmp_path / "lead", tmp_path / "editor", tmp_path / "library"
    make_house(lead)
    library.mkdir()
    housemedia.publish(library, house=lead)
    assert housemedia.missing(editor) == list(housemedia.REQUIRED)
    housemedia.install(library, house=editor)
    assert housemedia.missing(editor) == []
    assert (editor / "examples/board-empty.jpg").read_bytes() == b"examples/board-empty.jpg"


def test_install_never_overwrites_a_file_already_there(tmp_path):
    lead, editor, library = tmp_path / "lead", tmp_path / "editor", tmp_path / "library"
    make_house(lead)
    housemedia.publish(library, house=lead)
    mine = editor / "assets/sfx/pop.wav"
    mine.parent.mkdir(parents=True)
    mine.write_bytes(b"mine")
    housemedia.install(library, house=editor)
    assert mine.read_bytes() == b"mine"


def test_install_without_the_library_folder_says_to_ask_the_lead(tmp_path):
    with pytest.raises(FileNotFoundError, match="publish"):
        housemedia.install(tmp_path, house=tmp_path / "editor")
