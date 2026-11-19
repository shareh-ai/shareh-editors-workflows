import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from pipeline.config import Config, load_config
from pipeline.preflight import main, run_checks


@pytest.fixture
def good_config(tmp_path):
    exe = tmp_path / "Adobe Premiere Pro.exe"
    exe.write_bytes(b"")
    library = tmp_path / "asset library"
    library.mkdir()
    jobs = tmp_path / "jobs"
    jobs.mkdir()
    return Config(premiere_exe=exe, asset_library=library, jobs_dir=jobs, language="ar")


def by_name(results):
    return {c.name: c for c in results}


def test_all_checks_reported_in_order(good_config):
    names = [c.name for c in run_checks(good_config)]
    assert names == ["python", "ffmpeg", "ffprobe", "whisper", "premiere", "asset_library", "disk_space"]


def test_missing_ffmpeg_fails_with_install_instruction(good_config, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda name: None)
    result = by_name(run_checks(good_config))["ffmpeg"]
    assert not result.ok
    assert "winget install" in result.fix


def test_found_ffmpeg_passes_with_empty_fix(good_config, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda name: f"C:/tools/{name}.exe")
    result = by_name(run_checks(good_config))["ffmpeg"]
    assert result.ok
    assert result.fix == ""


def test_unreachable_asset_library_names_the_path(good_config):
    cfg = replace(good_config, asset_library=Path("Z:/not there/assets"))
    result = by_name(run_checks(cfg))["asset_library"]
    assert not result.ok
    assert "not there" in result.detail


def test_missing_premiere_fails(good_config, tmp_path):
    cfg = replace(good_config, premiere_exe=tmp_path / "missing.exe")
    assert not by_name(run_checks(cfg))["premiere"].ok


def test_low_disk_space_fails(good_config, monkeypatch):
    monkeypatch.setattr("shutil.disk_usage",
        lambda p: SimpleNamespace(total=100 * 2**30, used=95 * 2**30, free=5 * 2**30))
    result = by_name(run_checks(good_config))["disk_space"]
    assert not result.ok
    assert "5.0 GB free, 20.0 GB needed" in result.detail


def test_one_failing_check_does_not_stop_the_others(good_config, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda name: None)
    assert len(run_checks(good_config)) == 7


def test_load_config_reads_paths_and_defaults(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"premiere_exe": "C:/P/Premiere.exe", "asset_library": "D:/مكتبة",
                                "jobs_dir": "D:/jobs", "language": "ar"}, ensure_ascii=False), encoding="utf-8")
    cfg = load_config(path)
    assert cfg.asset_library == Path("D:/مكتبة")
    assert cfg.language == "ar"
    assert cfg.min_free_gb == 20.0


def test_load_config_names_the_missing_setting(tmp_path):
    path = tmp_path / "config.json"
    path.write_text('{"premiere_exe": "x"}', encoding="utf-8")
    with pytest.raises(ValueError, match="asset_library"):
        load_config(path)


def test_main_prints_each_check_and_exits_1_on_failure(good_config, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("shutil.which", lambda name: None)
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"premiere_exe": str(good_config.premiere_exe),
                                "asset_library": str(good_config.asset_library),
                                "jobs_dir": str(good_config.jobs_dir), "language": "ar"}), encoding="utf-8")
    code = main([str(path)])
    out = capsys.readouterr().out.splitlines()
    assert code == 1
    assert len(out) == 7
    assert out[0].startswith("OK    python")
    assert out[1].startswith("FAIL  ffmpeg") and "-> winget install" in out[1]
