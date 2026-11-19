"""Per-machine settings, read from config.json."""

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Config:
    premiere_exe: Path
    asset_library: Path
    jobs_dir: Path
    language: str
    min_free_gb: float = 20.0


def load_config(path: Path) -> Config:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    for key in ("premiere_exe", "asset_library", "jobs_dir", "language"):
        if key not in data:
            raise ValueError(f"{path}: setting {key} is missing")
    return Config(
        premiere_exe=Path(data["premiere_exe"]),
        asset_library=Path(data["asset_library"]),
        jobs_dir=Path(data["jobs_dir"]),
        language=data["language"],
        min_free_gb=float(data.get("min_free_gb", 20.0)),
    )
