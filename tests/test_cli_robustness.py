"""The command-line entry points are run by a plugin that captures their output."""

import io
import json
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from pipeline import assets, preflight
from pipeline.config import Config
from pipeline.preflight import run_checks


def capture_as_cp1252(monkeypatch):
    """Stand in for a Windows pipe. Called inside the test, after pytest has set up its own capture."""
    raw = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(raw, encoding="cp1252"))
    return raw


def write_config(tmp_path, **overrides):
    library = tmp_path / "مكتبة"
    library.mkdir(exist_ok=True)
    data = {"premiere_exe": str(tmp_path / "p.exe"), "asset_library": str(library),
            "jobs_dir": str(tmp_path), "language": "ar", **overrides}
    path = tmp_path / "config.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def test_preflight_prints_arabic_path_when_output_is_captured(tmp_path, monkeypatch):
    cp1252_stdout = capture_as_cp1252(monkeypatch)
    preflight.main([str(write_config(tmp_path))])
    sys.stdout.flush()
    assert "مكتبة" in cp1252_stdout.getvalue().decode("utf-8")


def test_assets_cli_prints_arabic_path_when_output_is_captured(tmp_path, monkeypatch):
    cp1252_stdout = capture_as_cp1252(monkeypatch)
    library = tmp_path / "مكتبة"
    library.mkdir()
    assert assets.main([str(library), str(tmp_path / "مخرجات.json")]) == 0
    assert assets.main([str(tmp_path / "غير موجود"), str(tmp_path / "x.json")]) == 1
    sys.stdout.flush()
    assert "غير موجود" in cp1252_stdout.getvalue().decode("utf-8")


@pytest.mark.parametrize("content", [
    None,
    "{not json",
    '["a list"]',
    '{"premiere_exe": "x"}',
    '{"premiere_exe": null, "asset_library": "a", "jobs_dir": "b", "language": "ar"}',
    '{"premiere_exe": "x", "asset_library": "", "jobs_dir": "b", "language": "ar"}',
    '{"premiere_exe": "x", "asset_library": "a", "jobs_dir": "b", "language": "ar", "min_free_gb": "lots"}',
])
def test_preflight_explains_a_bad_config_in_one_line(tmp_path, capsys, content):
    path = tmp_path / "config.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    assert preflight.main([str(path)]) == 2
    out = capsys.readouterr().out.strip().splitlines()
    assert len(out) == 1 and "config.json" in out[0]


def test_disk_space_is_measured_when_jobs_folder_does_not_exist_yet(tmp_path):
    cfg = Config(premiere_exe=tmp_path / "p.exe", asset_library=tmp_path,
                 jobs_dir=tmp_path / "new" / "jobs", language="ar", min_free_gb=0.0)
    result = {c.name: c for c in run_checks(cfg)}["disk_space"]
    assert result.ok
    assert "GB free" in result.detail


def test_disk_space_on_unreachable_drive_names_the_path(tmp_path, monkeypatch):
    def unreachable(path):
        raise OSError("drive gone")
    monkeypatch.setattr("shutil.disk_usage", unreachable)
    cfg = Config(premiere_exe=tmp_path / "p.exe", asset_library=tmp_path,
                 jobs_dir=tmp_path / "jobs here", language="ar")
    result = {c.name: c for c in run_checks(cfg)}["disk_space"]
    assert not result.ok
    assert "jobs here" in result.detail


@pytest.mark.parametrize("existing", ["{broken", '{"a": 1}', '["row"]'])
def test_assets_cli_refuses_to_overwrite_a_file_that_is_not_a_catalog(tmp_path, capsys, existing):
    library = tmp_path / "lib"
    library.mkdir()
    out = tmp_path / "assets.json"
    out.write_text(existing, encoding="utf-8")
    assert assets.main([str(library), str(out)]) == 1
    assert "is not an asset catalog" in capsys.readouterr().out
    assert out.read_text(encoding="utf-8") == existing


def test_assets_cli_creates_the_output_folder(tmp_path):
    library = tmp_path / "lib"
    library.mkdir()
    out = tmp_path / "new folder" / "assets.json"
    assert assets.main([str(library), str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8")) == []
