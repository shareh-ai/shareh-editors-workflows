import pytest

from pipeline.job import create_job, open_job, read_json, write_json


def test_create_job_makes_folder_named_after_video(tmp_path):
    job = create_job(tmp_path, "physics-07")
    assert job.root == tmp_path / "physics-07"
    assert job.root.is_dir()
    assert job.plan == job.root / "plan.json"


def test_create_job_refuses_existing_folder(tmp_path):
    create_job(tmp_path, "physics-07")
    with pytest.raises(FileExistsError):
        create_job(tmp_path, "physics-07")


def test_json_round_trip_keeps_arabic_under_path_with_spaces(tmp_path):
    job = create_job(tmp_path / "my jobs", "فيزياء 07")
    write_json(job.comments, [{"text": "قص هنا"}])
    assert read_json(job.comments) == [{"text": "قص هنا"}]
    assert "قص" in job.comments.read_text(encoding="utf-8")


def test_open_job_names_every_file(tmp_path):
    root = create_job(tmp_path, "v1").root
    job = open_job(root)
    names = [p.name for p in (job.comments, job.timeline, job.transcript, job.assets, job.plan, job.report)]
    assert names == ["comments.json", "timeline.json", "transcript.json", "assets.json", "plan.json", "report.md"]


def test_open_job_refuses_missing_folder(tmp_path):
    with pytest.raises(FileNotFoundError):
        open_job(tmp_path / "nope")
