import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from pipeline.config import Config, load_config
from pipeline.preflight import main, run_checks


@pytest.fixture
def good_config(tmp_path):
    library = tmp_path / "asset library"
    library.mkdir()
    jobs = tmp_path / "jobs"
    jobs.mkdir()
    refs = {}
    for key, name in (("first_cut_reference_dir", "first cut"), ("final_reference_dir", "final")):
        folder = tmp_path / "references" / name
        folder.mkdir(parents=True)
        (folder / f"{name}.mp4").write_bytes(b"x")
        refs[key] = folder
    return Config(asset_library=library, videos_dir=jobs, language="ar", **refs)


def by_name(results):
    return {c.name: c for c in results}


def test_all_checks_reported_in_order(good_config):
    names = [c.name for c in run_checks(good_config)]
    assert names == ["python", "ffmpeg", "ffprobe", "whisper", "asset_library", "disk_space",
                     "house_media", "first_cut_reference", "final_reference"]


def test_the_reference_folders_pass_with_a_video_in_each(good_config):
    results = by_name(run_checks(good_config))
    assert results["first_cut_reference"].ok and "first cut.mp4" in results["first_cut_reference"].detail
    assert results["final_reference"].ok


@pytest.mark.parametrize("problem", ["not set", "missing", "empty", "only other files"])
def test_a_reference_folder_that_is_not_set_missing_or_without_a_video_fails(good_config, tmp_path, problem):
    folder = tmp_path / "refs"
    if problem in ("empty", "only other files"):
        folder.mkdir()
    if problem == "only other files":
        (folder / "notes.txt").write_text("x", encoding="utf-8")
        (folder / "sub").mkdir()
        (folder / "sub" / "deep.mp4").write_bytes(b"x")
    cfg = replace(good_config, final_reference_dir=None if problem == "not set" else folder)
    result = by_name(run_checks(cfg))["final_reference"]
    assert not result.ok
    assert "final_reference_dir" in result.fix or "put at least one" in result.fix
    assert by_name(run_checks(cfg))["first_cut_reference"].ok


def test_load_config_reads_the_reference_folders_and_an_old_file_still_loads(tmp_path):
    path = tmp_path / "config.json"
    base = {"asset_library": "D:/a", "videos_dir": "D:/v", "language": "ar"}
    path.write_text(json.dumps(base), encoding="utf-8")
    assert load_config(path).final_reference_dir is None
    path.write_text(json.dumps({**base, "first_cut_reference_dir": "D:/refs/first",
                                "final_reference_dir": "D:/refs/final"}), encoding="utf-8")
    cfg = load_config(path)
    assert cfg.first_cut_reference_dir == Path("D:/refs/first") and cfg.final_reference_dir == Path("D:/refs/final")
    path.write_text(json.dumps({**base, "final_reference_dir": " "}), encoding="utf-8")
    with pytest.raises(ValueError, match="final_reference_dir"):
        load_config(path)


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


def test_low_disk_space_fails(good_config, monkeypatch):
    monkeypatch.setattr("shutil.disk_usage",
        lambda p: SimpleNamespace(total=100 * 2**30, used=95 * 2**30, free=5 * 2**30))
    result = by_name(run_checks(good_config))["disk_space"]
    assert not result.ok
    assert "5.0 GB free, 20.0 GB needed" in result.detail


def test_one_failing_check_does_not_stop_the_others(good_config, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda name: None)
    assert len(run_checks(good_config)) == 9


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
    path.write_text(json.dumps({"asset_library": str(good_config.asset_library),
                                "jobs_dir": str(good_config.videos_dir), "language": "ar"}), encoding="utf-8")
    code = main([str(path)])
    out = capsys.readouterr().out.splitlines()
    assert code == 1
    assert len(out) == 9
    assert out[-1].startswith("FAIL  final_reference")
    assert out[0].startswith("OK    python")
    assert out[1].startswith("FAIL  ffmpeg") and "-> winget install" in out[1]
