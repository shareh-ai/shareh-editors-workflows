# Foundations and Premiere Test Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the parts of the editing pipeline that do not depend on how Premiere is driven, and run the test that decides how it will be.

**Architecture:** A Python package, `pipeline`, owns the job folder and the file contracts every agent will use: comments, transcript, asset catalog and the edit plan. A preflight module checks the machine. A throwaway test in `spikes/premiere/` proves what a script can do in Premiere and records the answer. The agents, the build script and the reviewer are a second plan, written from that answer.

**Tech Stack:** Python 3.11+, pytest, ffmpeg and ffprobe, faster-whisper, git. Premiere scripting for the test only.

**Spec:** `docs/2026-11-20-revision-pipeline-design.md`

## Scope

The design says three things must be proved before the rest is built. This plan is plan 1 of 2:

1. **This plan:** job folder, preflight, edit plan contract, comment import, transcription, asset catalog, Premiere test.
2. **Next plan (after Task 7):** timeline reading, style study, the five agents, build script, reviewer, plugin packaging.

## Global Constraints

- Repository root is `F:\editing-pipeline`. Run every command from there.
- All paths go through `pathlib.Path`. Paths contain spaces and may contain Arabic; never build a shell string from a path, always pass argument lists to `subprocess.run`.
- All files are read and written as UTF-8, JSON with `ensure_ascii=False`.
- Times are seconds as floats, measured on the first cut's timeline, in every file.
- Nothing in this plan writes to an editor's Premiere project. The Premiere test works on a copy.
- Agents never edit the Premiere project; they only write to `plan.json`. The plan contract in Task 3 is the only way an edit is expressed.
- Lanes are exactly `cuts`, `graphics`, `sound`, `colour`.
- No network calls except the one-time Whisper model download.

## Review Focus

1. A path with spaces or Arabic characters (job folder, asset, footage): everything works as with a plain path. Tests in Tasks 1 and 6.
2. A comment whose time is past the end of the timeline, or a plan entry placed there: reported as an error naming the comment, not placed silently. Test in Task 3.
3. A comment that no plan entry answers and that has no status: `validate_plan` reports it. Test in Task 3.
4. An empty comment export, or one with only replies: `load_comments` returns an empty list and the job stops with a plain message, no traceback. Test in Task 4.
5. The asset library is unreachable (unplugged drive, network share down), or two assets share a file name in different folders: preflight fails with the path named; the catalog keeps both, distinguished by folder. Tests in Tasks 2 and 6.

---

### Task 1: Repository and job folder

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `pipeline/__init__.py`, `pipeline/job.py`
- Test: `tests/test_job.py`

**Interfaces:**
- Produces: `Job` (frozen dataclass) with `root: Path` and properties `comments`, `timeline`, `transcript`, `assets`, `plan`, `report` returning `root / "comments.json"`, `"timeline.json"`, `"transcript.json"`, `"assets.json"`, `"plan.json"`, `"report.md"`.
- Produces: `create_job(jobs_dir: Path, video_id: str) -> Job`, `open_job(root: Path) -> Job`, `write_json(path: Path, data: object) -> None`, `read_json(path: Path) -> object`.

- [ ] **Step 1: Set up the repository**

`git init`. `pyproject.toml`: project name `editing-pipeline`, `requires-python = ">=3.11"`, dependency `faster-whisper`, dev dependency `pytest`, `[tool.pytest.ini_options] testpaths = ["tests"]`. `.gitignore`: `jobs/`, `__pycache__/`, `.venv/`, `*.mp4`, `*.mov`, `*.wav`, `*.prproj`. Create `.venv` and `pip install -e .[dev]`.

- [ ] **Step 2: Write the failing tests**

```python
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
```

- [ ] **Step 3: Run** `python -m pytest tests/test_job.py -v`. Expected: FAIL, `pipeline.job` not found.
- [ ] **Step 4: Implement `pipeline/job.py`** to the interfaces above. `create_job` creates parent folders.
- [ ] **Step 5: Run the tests.** Expected: 3 passed.
- [ ] **Step 6: Commit** `feat: job folder and JSON helpers`.

### Task 2: Preflight

**Files:**
- Create: `pipeline/preflight.py`, `pipeline/config.py`, `config.example.json`
- Test: `tests/test_preflight.py`

**Interfaces:**
- Produces: `Config` dataclass: `premiere_exe: Path`, `asset_library: Path`, `jobs_dir: Path`, `language: str`, `min_free_gb: float = 20.0`; `load_config(path: Path) -> Config`.
- Produces: `CheckResult` dataclass: `name: str`, `ok: bool`, `detail: str`, `fix: str` (one-line instruction, empty when `ok`).
- Produces: `run_checks(config: Config) -> list[CheckResult]`, returning checks in this order with these names: `python`, `ffmpeg`, `ffprobe`, `whisper`, `premiere`, `asset_library`, `disk_space`.
- Produces: `python -m pipeline.preflight config.json` prints one line per check (`OK  name  detail` or `FAIL  name  detail -> fix`) and exits 1 if any failed.

- [ ] **Step 1: Write the failing tests**

```python
def test_all_checks_reported_in_order(good_config):
    names = [c.name for c in run_checks(good_config)]
    assert names == ["python", "ffmpeg", "ffprobe", "whisper", "premiere", "asset_library", "disk_space"]

def test_missing_ffmpeg_fails_with_install_instruction(good_config, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda name: None)
    result = {c.name: c for c in run_checks(good_config)}["ffmpeg"]
    assert not result.ok
    assert "winget install" in result.fix

def test_unreachable_asset_library_names_the_path(good_config):
    cfg = replace(good_config, asset_library=Path("Z:/not there/assets"))
    result = {c.name: c for c in run_checks(cfg)}["asset_library"]
    assert not result.ok
    assert "not there" in result.detail

def test_low_disk_space_fails(good_config, monkeypatch):
    monkeypatch.setattr("shutil.disk_usage",
        lambda p: SimpleNamespace(total=100 * 2**30, used=95 * 2**30, free=5 * 2**30))
    result = {c.name: c for c in run_checks(good_config)}["disk_space"]
    assert not result.ok
    assert "5.0 GB free, 20.0 GB needed" in result.detail

def test_one_failing_check_does_not_stop_the_others(good_config, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda name: None)
    assert len(run_checks(good_config)) == 7
```

`good_config` is a fixture pointing every path at `tmp_path` folders and a dummy `premiere_exe` file.

- [ ] **Step 2: Run.** Expected: FAIL, module not found.
- [ ] **Step 3: Implement.** `ffmpeg` and `ffprobe` via `shutil.which`; `whisper` via `importlib.util.find_spec("faster_whisper")`; `premiere` is `config.premiere_exe.is_file()`; `disk_space` measured on `config.jobs_dir`. Fix lines: ffmpeg and ffprobe `winget install Gyan.FFmpeg` on Windows (`brew install ffmpeg` on macOS; the tests run on Windows); whisper `pip install faster-whisper`; premiere and asset_library `set the path in config.json`. Preflight reports; it does not install. Installing after the editor confirms is the plugin's job in plan 2.
- [ ] **Step 4: Run.** Expected: 5 passed.
- [ ] **Step 5: Run it for real:** `python -m pipeline.preflight config.json` on this machine; confirm the output is readable and the exit code matches.
- [ ] **Step 6: Commit** `feat: preflight checks`.

### Task 3: Edit plan contract

**Files:**
- Create: `pipeline/plan.py`
- Test: `tests/test_plan.py`

**Interfaces:**
- Produces: `OPS: dict[str, set[str]]` with exactly:
  - `cuts`: `remove_range`, `trim`, `switch_camera`
  - `graphics`: `place_mogrt`, `place_image`, `place_shot`
  - `sound`: `place_sound`, `set_gain`
  - `colour`: `apply_lut`
- Produces: `plan.json` shape:

```json
{
  "entries": [
    {"id": "e1", "comment_id": "c3", "lane": "graphics", "op": "place_mogrt",
     "start_s": 134.0, "end_s": 139.0, "asset_id": "mogrt/lower-third.mogrt",
     "params": {"text": {"name": "Dr. Ahmed"}}, "confidence": "sure"}
  ],
  "comments": {
    "c3": {"status": "planned", "note": ""},
    "c4": {"status": "unclear", "note": "which board picture?"}
  }
}
```

  `confidence` is `sure` or `check`. Comment `status` is one of `planned`, `asset_missing`, `unclear`, `human_only`.
- Produces: `validate_plan(plan: dict, comment_ids: set[str], asset_ids: set[str], duration_s: float) -> list[str]`. Returns human-readable errors; empty list means valid.
- Produces: `merge_lane(plan: dict, lane: str, entries: list[dict]) -> dict`. Replaces all entries of that lane, leaves other lanes untouched. This is how parallel agents write without colliding.

- [ ] **Step 1: Write the failing tests**

```python
def test_valid_plan_has_no_errors(valid_plan):
    assert validate_plan(valid_plan, {"c3", "c4"}, {"mogrt/lower-third.mogrt"}, 600.0) == []

def test_comment_with_no_entry_and_no_status_is_reported(valid_plan):
    errors = validate_plan(valid_plan, {"c3", "c4", "c5"}, {"mogrt/lower-third.mogrt"}, 600.0)
    assert errors == ["comment c5: not accounted for"]

def test_planned_comment_without_entry_is_reported(valid_plan):
    valid_plan["entries"] = []
    assert "comment c3: status is planned but no entry answers it" in validate_plan(
        valid_plan, {"c3", "c4"}, {"mogrt/lower-third.mogrt"}, 600.0)

def test_entry_past_end_of_timeline_is_reported(valid_plan):
    valid_plan["entries"][0]["start_s"] = 700.0
    assert "entry e1 (comment c3): starts at 700.0s, timeline ends at 600.0s" in validate_plan(
        valid_plan, {"c3", "c4"}, {"mogrt/lower-third.mogrt"}, 600.0)

def test_op_from_wrong_lane_is_reported(valid_plan):
    valid_plan["entries"][0]["op"] = "apply_lut"
    assert "entry e1 (comment c3): op apply_lut is not allowed in lane graphics" in validate_plan(
        valid_plan, {"c3", "c4"}, {"mogrt/lower-third.mogrt"}, 600.0)

def test_unknown_asset_is_reported(valid_plan):
    assert "entry e1 (comment c3): asset mogrt/lower-third.mogrt is not in the catalog" in validate_plan(
        valid_plan, {"c3", "c4"}, set(), 600.0)

def test_end_before_start_and_duplicate_ids_are_reported(valid_plan):
    valid_plan["entries"].append(dict(valid_plan["entries"][0], end_s=100.0))
    errors = validate_plan(valid_plan, {"c3", "c4"}, {"mogrt/lower-third.mogrt"}, 600.0)
    assert "entry e1: id used more than once" in errors
    assert "entry e1 (comment c3): ends at 100.0s before it starts at 134.0s" in errors

def test_merge_lane_replaces_only_that_lane(valid_plan):
    sound = [{"id": "s1", "comment_id": "c3", "lane": "sound", "op": "place_sound",
              "start_s": 134.0, "end_s": None, "asset_id": "sfx/whoosh.wav",
              "params": {}, "confidence": "sure"}]
    merged = merge_lane(merge_lane(valid_plan, "sound", sound), "sound", sound)
    assert [e["id"] for e in merged["entries"]] == ["e1", "s1"]

def test_merge_lane_rejects_entry_for_another_lane(valid_plan):
    with pytest.raises(ValueError):
        merge_lane(valid_plan, "sound", [valid_plan["entries"][0]])
```

`valid_plan` is the JSON shown under Interfaces.

- [ ] **Step 2: Run.** Expected: FAIL, module not found.
- [ ] **Step 3: Implement `pipeline/plan.py`.** `validate_plan` collects every error and never raises on bad input; `asset_id` may be `None` for `remove_range`, `trim`, `switch_camera`, `set_gain`. Error order: entry errors in entry order, then comment errors sorted by id.
- [ ] **Step 4: Run.** Expected: 9 passed.
- [ ] **Step 5: Commit** `feat: edit plan contract and validation`.

### Task 4: Comment import

Needs one real frame.io comment export from the team. Do not start without it and do not invent the export's columns.

**Files:**
- Create: `pipeline/comments.py`, `tests/fixtures/frameio-export-sample.<ext>`, `docs/decisions/frameio-export.md`
- Test: `tests/test_comments.py`

**Interfaces:**
- Produces: `comments.json` as a list of `{"id": str, "time_s": float, "end_s": float | None, "text": str, "author": str, "replies": list[str], "has_drawing": bool, "done": bool}`, sorted by `time_s`. Replies are folded into their parent comment.
- Produces: `load_comments(export_path: Path) -> list[dict]`. Raises `ValueError` with a plain sentence when the file is not a frame.io export.

- [ ] **Step 1: Record the format.** Open the real export. In `docs/decisions/frameio-export.md` write: file type, each column or field, which one maps to each key above, how time is written (timecode, frames or seconds, and the frame rate if needed), how replies and range comments appear, and whether drawings are marked. If a key has no source, say so and give its fixed value (`has_drawing` false, `end_s` None).
- [ ] **Step 2: Make the fixture.** Copy five to ten rows from the real export, including one reply, one range comment if any exist, and one Arabic comment. Replace names with `Lead`.
- [ ] **Step 3: Write the failing tests** against that fixture: `test_loads_every_top_level_comment` (count and first comment's `time_s` and `text` as read by eye from the fixture), `test_replies_fold_into_parent`, `test_sorted_by_time`, `test_arabic_text_survives`, `test_empty_export_returns_empty_list` (header only), `test_wrong_file_raises_value_error` (pass `pyproject.toml`; message contains `not a frame.io comment export`).
- [ ] **Step 4: Run.** Expected: FAIL.
- [ ] **Step 5: Implement** using the mapping from Step 1.
- [ ] **Step 6: Run.** Expected: 6 passed.
- [ ] **Step 7: Commit** `feat: import frame.io comment export`.

### Task 5: Transcription

**Files:**
- Create: `pipeline/transcribe.py`
- Test: `tests/test_transcribe.py`

**Interfaces:**
- Consumes: `Config.language` from Task 2.
- Produces: `extract_audio(media: Path, out_wav: Path) -> None` (ffmpeg, mono, 16 kHz).
- Produces: `transcribe(media: Path, language: str, model_name: str = "large-v3") -> dict` returning `{"language": str, "segments": [{"start_s": float, "end_s": float, "text": str, "words": [{"start_s": float, "end_s": float, "word": str}]}]}`.
- Produces: `python -m pipeline.transcribe <media> <job_root> --language <code>` writes `transcript.json` in the job.

- [ ] **Step 1: Write the failing tests**

```python
def test_extract_audio_makes_mono_16k_wav(tmp_path):
    src = tmp_path / "clip with space.mp4"
    subprocess.run(["ffmpeg", "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                    "-f", "lavfi", "-i", "color=c=black:s=320x240:d=2", "-shortest", str(src)], check=True)
    out = tmp_path / "a.wav"
    extract_audio(src, out)
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=channels,sample_rate",
                            "-of", "csv=p=0", str(out)], capture_output=True, text=True, check=True)
    assert probe.stdout.strip() == "16000,1"

def test_transcribe_shapes_model_output(tmp_path, monkeypatch, fake_model):
    monkeypatch.setattr("pipeline.transcribe._load_model", lambda name: fake_model)
    result = transcribe(tmp_path / "x.wav", "ar")
    assert result["language"] == "ar"
    assert result["segments"][0] == {"start_s": 0.0, "end_s": 1.5, "text": "مرحبا",
        "words": [{"start_s": 0.0, "end_s": 1.5, "word": "مرحبا"}]}

def test_missing_media_raises_file_not_found(tmp_path):
    with pytest.raises(FileNotFoundError):
        extract_audio(tmp_path / "nope.mp4", tmp_path / "a.wav")
```

`fake_model` returns one segment with one word, in faster-whisper's result shape.

- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.** `_load_model(name)` wraps `faster_whisper.WhisperModel`; call `transcribe` with `word_timestamps=True`. For `.wav` input skip extraction.
- [ ] **Step 4: Run.** Expected: 3 passed.
- [ ] **Step 5: Try it on real footage.** Transcribe two minutes of a real course. Record in `docs/decisions/transcription.md`: model used, time taken, whether word timings line up with the picture, whether the language was right. If `large-v3` is too slow on the editors' hardware, record the model that is acceptable.
- [ ] **Step 6: Commit** `feat: transcription`.

### Task 6: Asset catalog

**Files:**
- Create: `pipeline/assets.py`
- Test: `tests/test_assets.py`

**Interfaces:**
- Produces: `assets.json` as a list of `{"id": str, "kind": str, "path": str, "name": str, "use_when": str}`. `id` is the path relative to the library root with forward slashes. `kind` by extension: `.mogrt` mogrt; `.cube` lut; `.wav .mp3 .aif` sound; `.png .jpg .jpeg .psd` image; `.mov .mp4 .mxf` shot; `.otf .ttf` font. Other files are skipped.
- Produces: `scan_library(root: Path, previous: list[dict] | None = None) -> list[dict]`, sorted by `id`. `use_when` is copied from `previous` for the same `id`, else empty.
- Produces: `python -m pipeline.assets <library_root> <out_json>` rescans, keeping notes from the existing file.

- [ ] **Step 1: Write the failing tests**

```python
def test_kinds_and_ids(library):
    cat = {a["id"]: a["kind"] for a in scan_library(library)}
    assert cat == {"mogrt/lower third.mogrt": "mogrt", "luts/course.cube": "lut",
                   "sfx/whoosh.wav": "sound", "boards/فيزياء/board 01.png": "image"}

def test_same_file_name_in_two_folders_kept_apart(library):
    (library / "sfx2").mkdir(); (library / "sfx2" / "whoosh.wav").write_bytes(b"")
    ids = [a["id"] for a in scan_library(library)]
    assert "sfx/whoosh.wav" in ids and "sfx2/whoosh.wav" in ids

def test_rescan_keeps_hand_written_notes(library):
    first = scan_library(library)
    first[0]["use_when"] = "main look for every course"
    again = scan_library(library, previous=first)
    assert again[0]["use_when"] == "main look for every course"

def test_unknown_files_are_skipped(library):
    (library / "readme.txt").write_text("x")
    assert all(a["path"].endswith(".txt") is False for a in scan_library(library))

def test_missing_library_raises_with_path(tmp_path):
    with pytest.raises(FileNotFoundError, match="no such library"):
        scan_library(tmp_path / "no such library")
```

`library` is a `tmp_path` fixture holding the four files in the first test, plus a `notes.docx`.

- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.** Extension matching is case-insensitive.
- [ ] **Step 4: Run.** Expected: 5 passed.
- [ ] **Step 5: Commit** `feat: asset catalog`.

### Task 7: Premiere test

Throwaway work. No tests, nothing here is kept as product code. Needs from the team: one first-cut Premiere project with its footage, about ten real comments on it, the asset library, and the Premiere version.

**Files:**
- Create: `spikes/premiere/` (scripts), `docs/decisions/premiere-automation.md`

- [ ] **Step 1: Check the current scripting options.** Read Adobe's current developer documentation for Premiere scripting on the team's version. Record which scripting route is supported there, how a script is launched from outside Premiere, and whether Premiere must already be open. Do not rely on memory for this; the options have changed between versions.
- [ ] **Step 2: Copy the project.** Work only on the copy.
- [ ] **Step 3: Try each capability on the copy and record the result.** One row per capability in `docs/decisions/premiere-automation.md`: works, works with a workaround (say which), or does not work.

| # | Capability | Proves |
|---|---|---|
| 1 | Read the sequence: every clip's track, source file, in, out, and timeline position | `timeline.json` can be produced |
| 2 | Tell which camera each clip is, and switch a range to another camera | `switch_camera` |
| 3 | Remove a range and close the gap; trim a clip edge | `remove_range`, `trim` |
| 4 | Place a MOGRT at a time on a chosen track and set its text, including Arabic | `place_mogrt` |
| 5 | Place a still image and a video shot at a time, with a duration | `place_image`, `place_shot` |
| 6 | Place an audio file at a time; change a clip's gain | `place_sound`, `set_gain` |
| 7 | Apply a `.cube` LUT to a clip or an adjustment layer | `apply_lut` |
| 8 | Save as a new project file without touching the original | build works on a copy |
| 9 | Export a low-resolution preview without the editor clicking anything | reviewer gets a preview |
| 10 | Run again on a project that was hand-edited in between, adding to it | review rounds |

- [ ] **Step 4: Apply the ten real comments by script,** using whatever worked in Step 3. Open the result in Premiere with an editor and ask: is every edit on its own track and editable, and would touching this up be faster than doing it by hand? Record their answer in their words.
- [ ] **Step 5: Write the decision.** In the same file: the scripting route chosen, each capability that failed and what replaces it (a different op, or the editor does that action, per the design's "ask the editor" rule), and any change needed to the plan contract in Task 3.
- [ ] **Step 6: Commit** `docs: Premiere automation decision`. Delete nothing in `spikes/`; it is reference for plan 2.

### Task 8: Write plan 2

- [ ] **Step 1:** If Task 7 changed the plan contract, update `pipeline/plan.py` and its tests first, and commit.
- [ ] **Step 2:** Using superpowers:writing-plans, write `docs/superpowers/plans/<date>-agents-build-review.md` covering timeline reading, the style study from the reference videos, triage, cuts, the three parallel lane agents, the build script, the reviewer, and the plugin with its one command and its start-of-job questions.
