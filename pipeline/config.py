"""Per-machine settings, read from config.json."""

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Config:
    asset_library: Path
    videos_dir: Path
    language: str
    min_free_gb: float = 20.0


def load_config(path: Path) -> Config:
    """Read config.json. Raises ValueError with one plain sentence for anything wrong with it."""
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError:
        raise ValueError(f"{path}: cannot read the settings file") from None
    except ValueError:
        raise ValueError(f"{path}: the settings file is not valid JSON") from None
    if not isinstance(data, dict):
        raise ValueError(f"{path}: the settings file must be an object of settings")
    if "videos_dir" not in data and "jobs_dir" in data:      # the setting's earlier name
        data["videos_dir"] = data["jobs_dir"]
    for key in ("asset_library", "videos_dir", "language"):
        if key not in data:
            raise ValueError(f"{path}: setting {key} is missing")
        if not isinstance(data[key], str) or not data[key].strip():
            raise ValueError(f"{path}: setting {key} must be filled in")
    min_free_gb = data.get("min_free_gb", 20.0)
    if isinstance(min_free_gb, bool) or not isinstance(min_free_gb, (int, float)):
        raise ValueError(f"{path}: setting min_free_gb must be a number")
    return Config(
        asset_library=Path(data["asset_library"]),
        videos_dir=Path(data["videos_dir"]),
        language=data["language"],
        min_free_gb=float(min_free_gb),
    )
