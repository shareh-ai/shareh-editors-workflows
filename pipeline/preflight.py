"""Checks that this machine has what a job needs. Reports only; installs nothing."""

import importlib.util
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from pipeline import housemedia
from pipeline.config import Config, load_config
from pipeline.job import utf8_stdout
from pipeline.video import VIDEO_TYPES

SET_PATH = "set the path in config.json"


@dataclass(frozen=True)
class CheckResult:
    name: str
    ok: bool
    detail: str
    fix: str


def _result(name: str, ok: bool, detail: str, fix: str) -> CheckResult:
    return CheckResult(name, ok, detail, "" if ok else fix)


def _ffmpeg_fix() -> str:
    return "brew install ffmpeg" if sys.platform == "darwin" else "winget install Gyan.FFmpeg"


def _check_python(config: Config) -> CheckResult:
    version = ".".join(str(n) for n in sys.version_info[:3])
    return _result("python", sys.version_info >= (3, 11), version, "install Python 3.11 or newer")


def _check_tool(name: str) -> CheckResult:
    found = shutil.which(name)
    return _result(name, found is not None, found or "not found on PATH", _ffmpeg_fix())


def _check_whisper(config: Config) -> CheckResult:
    ok = importlib.util.find_spec("faster_whisper") is not None
    return _result("whisper", ok, "faster-whisper installed" if ok else "faster-whisper not installed",
                   "pip install faster-whisper")


def _check_asset_library(config: Config) -> CheckResult:
    ok = config.asset_library.is_dir()
    return _result("asset_library", ok,
                   f"{config.asset_library}" if ok else f"cannot reach {config.asset_library}", SET_PATH)


def _check_disk_space(config: Config) -> CheckResult:
    # The jobs folder may not exist yet; measure the drive it will be created on.
    folder = config.videos_dir
    while not folder.exists() and folder != folder.parent:
        folder = folder.parent
    try:
        free_gb = shutil.disk_usage(folder).free / 2**30
    except OSError:
        return CheckResult("disk_space", False, f"cannot reach {config.videos_dir}", SET_PATH)
    detail = f"{free_gb:.1f} GB free, {config.min_free_gb:.1f} GB needed"
    return _result("disk_space", free_gb >= config.min_free_gb, detail, "free up space on the jobs drive")


def _check_house_media(config: Config) -> CheckResult:
    lacking = housemedia.missing()
    return _result("house_media", not lacking,
                   "house-style frames and sounds in place" if not lacking else "missing: " + ", ".join(lacking),
                   "python -m pipeline.housemedia install config.json")


def reference_videos(folder: Path | None) -> list[Path]:
    """The videos in a reference folder, not counting subfolders."""
    if folder is None or not Path(folder).is_dir():
        return []
    return sorted(p for p in Path(folder).iterdir() if p.is_file() and p.suffix.lower() in VIDEO_TYPES)


def _check_reference(name: str, folder: Path | None, what: str) -> CheckResult:
    key = f"{name}_dir"
    if folder is None:
        return CheckResult(name, False, f"no {what} folder is set",
                           f"set {key} in config.json to a folder holding at least one {what}")
    if not Path(folder).is_dir():
        return CheckResult(name, False, f"cannot reach {folder}", f"set {key} in config.json, or connect the drive")
    videos = reference_videos(folder)
    if not videos:
        return CheckResult(name, False, f"no video in {folder}", f"put at least one {what} in {folder}")
    return _result(name, True, f"{len(videos)} in {folder}: " + ", ".join(v.name for v in videos), "")


def run_checks(config: Config) -> list[CheckResult]:
    checks = [
        ("python", _check_python),
        ("ffmpeg", lambda c: _check_tool("ffmpeg")),
        ("ffprobe", lambda c: _check_tool("ffprobe")),
        ("whisper", _check_whisper),
        ("asset_library", _check_asset_library),
        ("disk_space", _check_disk_space),
        ("house_media", _check_house_media),
        ("first_cut_reference", lambda c: _check_reference("first_cut_reference", c.first_cut_reference_dir,
                                                           "first cut the team is happy with")),
        ("final_reference", lambda c: _check_reference("final_reference", c.final_reference_dir,
                                                       "finished video the team is happy with")),
    ]
    results = []
    for name, check in checks:
        try:
            results.append(check(config))
        except OSError as error:
            results.append(CheckResult(name, False, str(error), SET_PATH))
    return results


def main(argv: list[str]) -> int:
    utf8_stdout()
    if len(argv) != 1:
        print("usage: python -m pipeline.preflight config.json")
        return 2
    try:
        config = load_config(Path(argv[0]))
    except ValueError as error:
        print(error)
        return 2
    results = run_checks(config)
    for r in results:
        print(f"OK    {r.name}  {r.detail}" if r.ok else f"FAIL  {r.name}  {r.detail} -> {r.fix}")
    return 0 if all(r.ok for r in results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
