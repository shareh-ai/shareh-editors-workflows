"""The job folder: one per video, holding every file the pipeline's steps share."""

import json
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Job:
    root: Path

    @property
    def comments(self) -> Path:
        return self.root / "comments.json"

    @property
    def timeline(self) -> Path:
        return self.root / "timeline.json"

    @property
    def transcript(self) -> Path:
        return self.root / "transcript.json"

    @property
    def assets(self) -> Path:
        return self.root / "assets.json"

    @property
    def plan(self) -> Path:
        return self.root / "plan.json"

    @property
    def report(self) -> Path:
        return self.root / "report.md"


def create_job(jobs_dir: Path, video_id: str) -> Job:
    root = Path(jobs_dir) / video_id
    root.mkdir(parents=True, exist_ok=False)
    return Job(root)


def open_job(root: Path) -> Job:
    root = Path(root)
    if not root.is_dir():
        raise FileNotFoundError(f"no job folder at {root}")
    return Job(root)


def write_json(path: Path, data: object) -> None:
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def read_json(path: Path) -> object:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def utf8_stdout() -> None:
    """Make printing Arabic paths safe when another program captures the output on Windows."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
