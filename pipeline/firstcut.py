"""The first cut: line the cameras up, drop the pauses and abandoned takes, alternate the cameras.

Everything is measured in the first camera's own time. The other cameras are placed
against it by matching their sound.

Steps, each a command so a failure is easy to see and repeat:
  sync    <video>   measure every raw file and line the cameras up
  pauses  <video>   find the long pauses from the transcript
  build   <video>   write out/first-cut.xml and a short report
The takes agent adds .work/first-cut/takes.json between pauses and build.
"""

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from pipeline.job import read_json, utf8_stdout, write_json
from pipeline.report import format_time
from pipeline.sequence import write_sequence
from pipeline.video import open_video, raw_files, sound_files

HOP = 160            # samples per envelope value at 16 kHz: one hundredth of a second
SURE = 8.0           # below this the sound of two files does not clearly match


def envelope(samples, hop: int = HOP):
    """Loudness over time: one value per hundredth of a second."""
    import numpy as np

    usable = len(samples) // hop * hop
    return np.sqrt((samples[:usable].reshape(-1, hop).astype(np.float64) ** 2).mean(axis=1)).astype(np.float32)


def find_offset(reference, other, hop_s: float = 0.01) -> tuple[float, float]:
    """Where the same moment sits in `other`: other time = reference time + offset.

    Returns (offset in seconds, confidence). Confidence is how far the best match stands
    out from the rest; under about 8 the two do not clearly share their sound.
    """
    import numpy as np

    size = 1 << int(np.ceil(np.log2(len(reference) + len(other))))
    a = np.fft.rfft(reference - reference.mean(), size)
    b = np.fft.rfft(other - other.mean(), size)
    match = np.fft.irfft(b * np.conj(a), size)
    best = int(np.argmax(match))
    lag = best if best < size // 2 else best - size
    spread = float(match.std()) or 1.0
    return lag * hop_s, float((match[best] - match.mean()) / spread)


def find_pauses(words: list[dict], duration_s: float, min_gap_s: float = 1.5, pad_s: float = 0.25) -> list[tuple]:
    """Stretches with no speech for min_gap_s or more, leaving pad_s of breath on each side."""
    if not words:
        return []
    ordered = sorted(words, key=lambda w: w["start_s"])
    pauses = []
    if ordered[0]["start_s"] >= min_gap_s:
        pauses.append((0.0, round(ordered[0]["start_s"] - pad_s, 3)))
    for before, after in zip(ordered, ordered[1:]):
        if after["start_s"] - before["end_s"] >= min_gap_s:
            pauses.append((round(before["end_s"] + pad_s, 3), round(after["start_s"] - pad_s, 3)))
    if duration_s - ordered[-1]["end_s"] >= min_gap_s:
        pauses.append((round(ordered[-1]["end_s"] + pad_s, 3), duration_s))
    return [(a, b) for a, b in pauses if b > a]


def spoken_spans(transcript: dict) -> list[dict]:
    """Every stretch of speech. A sentence that came back without word times counts as one stretch,
    so it is never mistaken for a pause."""
    spans = []
    for segment in transcript.get("segments", []):
        if segment.get("words"):
            spans.extend(segment["words"])
        else:
            spans.append({"start_s": segment["start_s"], "end_s": segment["end_s"], "word": segment.get("text", "")})
    return spans


def source_notes(sources: list[dict]) -> list[str]:
    """What the editor should know about cameras that differ from the first one."""
    notes = []
    first = sources[0]
    for source in sources[1:]:
        name = Path(source["path"]).name
        if abs(source["fps"] - first["fps"]) > 0.01:
            notes.append(f"{name} is {source['fps']:g} fps and the cut is {first['fps']:g} fps: "
                         f"check its motion and that it stays in sync")
        if list(source["size"]) != list(first["size"]):
            notes.append(f"{name} is {source['size'][0]}x{source['size'][1]}, "
                         f"scaled to fit {first['size'][0]}x{first['size'][1]}")
    return notes


def keep_ranges(duration_s: float, removes: list[tuple], min_keep_s: float = 0.5) -> list[tuple]:
    """What is left once the removals are taken out. Slivers too short to be a shot go too."""
    keeps, at = [], 0.0
    for start, end in sorted(removes):
        if start > at:
            keeps.append((at, min(start, duration_s)))
        at = max(at, end)
    if at < duration_s:
        keeps.append((at, duration_s))
    return [(a, b) for a, b in keeps if b - a >= min_keep_s]


def plan_cameras(keeps: list[tuple], sentence_starts: list[float], cameras: int,
                 min_shot_s: float = 6.0, max_shot_s: float = 20.0, min_tail_s: float = 2.0) -> list[tuple]:
    """Which camera shows each stretch: [(start, end, camera index)], in the first camera's time.

    The camera changes at every cut (so a removed pause is not seen as a jump), and inside a
    long stretch at the start of a sentence once the shot has run min_shot_s, or at max_shot_s
    if no sentence starts in time. It never changes for a last piece shorter than min_tail_s.
    """
    plan, camera = [], 0
    for index, (start, end) in enumerate(keeps):
        if index and cameras > 1:
            camera = (camera + 1) % cameras
        shot_start = start
        while cameras > 1:
            limit = shot_start + max_shot_s
            at_sentence = next((s for s in sorted(sentence_starts)
                                if shot_start < s < end and s - shot_start >= min_shot_s), None)
            cut = at_sentence if at_sentence is not None and at_sentence <= limit else limit
            if cut >= end or end - cut < min_tail_s:
                break
            plan.append((shot_start, cut, camera))
            camera = (camera + 1) % cameras
            shot_start = cut
        plan.append((shot_start, end, camera))
    return plan


def sound_clips(camera_audio: list[dict], sound: dict) -> tuple[list[dict], list[str]]:
    """The first camera's sound clips, taken instead from a separate sound recording.

    sound: {path, offset_s, duration_s, channels}, where sound time = first camera time + offset_s.
    A stretch the recorder did not cover keeps the camera's sound, with a note.
    """
    clips, notes = [], []
    for clip in camera_audio:
        own_in = clip["source_in_s"] + sound["offset_s"]
        length = clip["end_s"] - clip["start_s"]
        if own_in < 0 or own_in + length > sound["duration_s"] + 0.05:
            clips.append(clip)
            notes.append(f"{Path(sound['path']).name} was not recording from {format_time(clip['source_in_s'])} to "
                         f"{format_time(clip['source_in_s'] + length)}; used the camera's sound there")
            continue
        clips.append({"path": sound["path"], "start_s": clip["start_s"], "end_s": clip["end_s"],
                      "source_in_s": round(own_in, 3), "channels": min(sound.get("channels", 1), 2),
                      "picture": False})
    return clips, notes


def words_on_camera(sound_transcript: dict, offset_s: float, duration_s: float, camera_path: str) -> dict:
    """A sound recording's transcript moved to the first camera's clock: camera time = sound time - offset.
    Words the camera did not record are left out."""
    segments = []
    for segment in sound_transcript.get("segments", []):
        words = [{"start_s": round(w["start_s"] - offset_s, 3),
                  "end_s": round(min(w["end_s"] - offset_s, duration_s), 3), "word": w["word"]}
                 for w in segment.get("words", []) if 0 <= w["start_s"] - offset_s < duration_s]
        if words:
            segments.append({"start_s": words[0]["start_s"], "end_s": words[-1]["end_s"],
                             "text": " ".join(w["word"] for w in words), "words": words})
    return {"source": camera_path, "words_from": sound_transcript.get("source", ""), "offset_s": offset_s,
            "language": sound_transcript.get("language", ""), "segments": segments}


def first_cut_clips(sources: list[dict], plan: list[tuple]) -> tuple[list[dict], list[dict], list[str]]:
    """Clips for the timeline writer. sources[0] is the first camera; its sound is the cut's sound."""
    video, audio, notes = [], [], []
    at = 0.0
    previous_end = None
    for start, end, camera in plan:
        source = sources[camera]
        own_start = start + source["offset_s"]
        if camera and (own_start < 0 or end + source["offset_s"] > source["duration_s"]):
            notes.append(f"{Path(source['path']).name} was not recording from {format_time(start)} to "
                         f"{format_time(end)}; used {Path(sources[0]['path']).name}")
            source, own_start = sources[0], start
        length = end - start
        video.append({"path": source["path"], "start_s": round(at, 3), "end_s": round(at + length, 3),
                      "source_in_s": round(own_start, 3), "size": tuple(source["size"])})
        if audio and previous_end is not None and abs(start - previous_end) < 1e-6:
            audio[-1]["end_s"] = round(at + length, 3)
        else:
            audio.append({"path": sources[0]["path"], "start_s": round(at, 3), "end_s": round(at + length, 3),
                          "source_in_s": round(start, 3), "channels": min(sources[0].get("channels", 2), 2)})
        previous_end = end
        at += length
    return video, audio, notes


# ------------------------------------------------------------------ commands

def _work(video: Path) -> Path:
    folder = video / ".work" / "first-cut"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _loudness(path: Path):
    from pipeline.transcribe import _read_samples, extract_audio

    with tempfile.TemporaryDirectory() as folder:
        wav = Path(folder) / "a.wav"
        extract_audio(path, wav)
        return envelope(_read_samples(wav))


def sync(video: Path) -> int:
    from pipeline.xmeml import probe_video

    files = raw_files(video)
    if not files:
        print("1-raw/ holds no video files")
        return 1
    sources, unsure = [], []
    reference = _loudness(files[0]) if len(files) > 1 else None
    for index, path in enumerate(files):
        info = probe_video(str(path))
        offset, confidence = (0.0, None) if index == 0 else find_offset(reference, _loudness(path))
        if confidence is not None and confidence < SURE:
            unsure.append(path.name)
        sources.append({"path": str(path), "offset_s": round(offset, 3), "confidence": confidence,
                        "duration_s": info["duration_s"], "fps": info["fps"],
                        "size": [info["width"], info["height"]], "channels": info["audio_channels"]})
        print(f"{path.name}: {info['duration_s']:.1f}s, {info['width']}x{info['height']}, {info['fps']:g} fps"
              + ("" if index == 0 else f", starts {-offset:+.2f}s against {files[0].name}"))
    write_json(_work(video) / "sources.json", sources)

    sounds = sound_files(video)
    sound_json = _work(video) / "sound.json"
    sound_json.unlink(missing_ok=True)
    if sounds:
        if len(sounds) > 1:
            print("1-raw/ holds more than one sound file; only " + sounds[0].name + " is used")
        offset, confidence = find_offset(reference if reference is not None else _loudness(files[0]),
                                         _loudness(sounds[0]))
        info = _probe_sound(sounds[0])
        print(f"{sounds[0].name}: {info['duration_s']:.1f}s sound, {info['channels']} channel(s), "
              f"starts {-offset:+.2f}s against {files[0].name}")
        if confidence < SURE:
            unsure.append(sounds[0].name)
        else:
            write_json(sound_json, {"path": str(sounds[0]), "offset_s": round(offset, 3),
                                    "confidence": confidence, **info})
    if unsure:
        print("could not line up by sound: " + ", ".join(unsure) + ". They will not be used unless the "
              "editor confirms they belong to this recording.")
        return 1
    return 0


def _probe_sound(path: Path) -> dict:
    done = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
                           "stream=channels:format=duration", "-of", "json", str(path)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise ValueError(f"cannot read {path.name} as sound")
    info = json.loads(done.stdout)
    streams = info.get("streams") or [{}]
    return {"duration_s": float(info["format"]["duration"]), "channels": int(streams[0].get("channels", 1))}


def _sound(video: Path) -> dict | None:
    path = _work(video) / "sound.json"
    return read_json(path) if path.is_file() else None


def _transcript(video: Path, sources: list[dict]) -> dict:
    path = video / ".work" / "transcripts" / f"{Path(sources[0]['path']).stem}.json"
    sound = _sound(video)
    if sound is not None:
        # A separate recorder sounds cleaner: its words, on the first camera's clock, stand
        # for the camera's own transcript, which the takes agent and build read.
        heard = video / ".work" / "transcripts" / f"{Path(sound['path']).stem}.json"
        if not heard.is_file():
            raise FileNotFoundError(f"{Path(sound['path']).name} is not transcribed yet")
        placed = words_on_camera(read_json(heard), sound["offset_s"], sources[0]["duration_s"],
                                 sources[0]["path"])
        write_json(path, placed)
        return placed
    if not path.is_file():
        raise FileNotFoundError(f"{Path(sources[0]['path']).name} is not transcribed yet")
    return read_json(path)


def pauses(video: Path, min_gap_s: float, pad_s: float) -> int:
    sources = read_json(_work(video) / "sources.json")
    transcript = _transcript(video, sources)
    words = spoken_spans(transcript)
    found = find_pauses(words, sources[0]["duration_s"], min_gap_s, pad_s)
    write_json(_work(video) / "pauses.json", [{"start_s": a, "end_s": b, "reason": "pause"} for a, b in found])
    print(f"{len(found)} pauses of {min_gap_s:g}s or more, {sum(b - a for a, b in found):.1f}s in all")
    if not words:
        print("no speech was found, so nothing can be judged as a pause")
    return 0


def _removals(path: Path, duration_s: float) -> list[dict]:
    if not path.is_file():
        return []
    rows = read_json(path)
    if not isinstance(rows, list):
        raise ValueError(f"{path.name} must be a list")
    for row in rows:
        ok = (isinstance(row, dict) and all(isinstance(row.get(k), (int, float)) and not isinstance(row.get(k), bool)
                                            for k in ("start_s", "end_s"))
              and 0 <= row["start_s"] < row["end_s"] <= duration_s + 0.05)
        if not ok:
            raise ValueError(f"{path.name}: {row!r} is not a stretch inside the recording")
    return rows


def _sound_line(recorder: dict | None, first: dict, sound: list[dict]) -> str:
    camera = Path(first["path"]).name
    if recorder is None:
        return f"Sound: {camera}'s own, on A1 and A2.\n"
    tracks = max((c.get("channels", 2) for c in sound), default=1)
    spare_from = tracks + 1
    spare_to = tracks + min(first.get("channels", 2), 2)
    return (f"Sound: {Path(recorder['path']).name} on A1{'' if tracks == 1 else f' to A{tracks}'}. "
            f"{camera}'s own sound is kept on A{spare_from}{'' if spare_to == spare_from else f' and A{spare_to}'}, "
            f"switched off.\n")


def build(video: Path) -> int:
    work = _work(video)
    sources = [s for s in read_json(work / "sources.json")
               if s["confidence"] is None or s["confidence"] >= SURE]
    transcript = _transcript(video, sources)
    duration = sources[0]["duration_s"]
    paused = _removals(work / "pauses.json", duration)
    takes = _removals(work / "takes.json", duration)
    keeps = keep_ranges(duration, [(r["start_s"], r["end_s"]) for r in paused + takes])
    if not keeps:
        print("nothing would be left after the removals")
        return 1
    plan = plan_cameras(keeps, [segment["start_s"] for segment in transcript["segments"]], len(sources))
    picture, sound, notes = first_cut_clips(sources, plan)
    notes = source_notes(sources) + notes
    recorder, spare = _sound(video), []
    if recorder is not None:
        spare = sound
        sound, missed = sound_clips(spare, recorder)
        notes += missed
    out = video / "out" / "first-cut.xml"
    write_sequence(out, f"{video.name} first cut", sources[0]["fps"], sources[0]["size"][0], sources[0]["size"][1],
                   picture, sound, spare)

    kept = sum(b - a for a, b in keeps)
    lines = [f"# First cut: {video.name}\n",
             f"{format_time(duration)} of footage, {format_time(kept)} after the cut "
             f"({len(sources)} camera{'s' if len(sources) != 1 else ''}, {len(plan)} shots).\n",
             _sound_line(recorder, sources[0], sound),
             f"## Pauses removed\n\n{len(paused)} pauses, {sum(r['end_s'] - r['start_s'] for r in paused):.0f}s in all.\n",
             "## Repeated or abandoned takes removed\n"]
    lines.append("\n".join(f"- {format_time(r['start_s'])} to {format_time(r['end_s'])}: {r.get('reason', '')}"
                           for r in takes) or "None.")
    lines.append("\nTimes above are in the first camera's footage, before the cut.\n")
    if notes:
        lines.append("## Worth a look\n\n" + "\n".join(f"- {note}" for note in notes) + "\n")
    (video / "out" / "first-cut-report.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"first cut written to {out}: {format_time(duration)} -> {format_time(kept)}, {len(plan)} shots")
    return 0


def main(argv: list[str]) -> int:
    utf8_stdout()
    parser = argparse.ArgumentParser(prog="python -m pipeline.firstcut")
    parser.add_argument("command", choices=["sync", "pauses", "build"])
    parser.add_argument("video", type=Path)
    parser.add_argument("--min-gap", type=float, default=1.5, help="shortest pause to remove, in seconds")
    parser.add_argument("--pad", type=float, default=0.25, help="breath left on each side of a removed pause")
    args = parser.parse_args(argv)
    try:
        video = open_video(args.video)
        if args.command == "sync":
            return sync(video)
        if args.command == "pauses":
            return pauses(video, args.min_gap, args.pad)
        return build(video)
    except FileNotFoundError as error:
        print(error if error.filename is None else f"cannot find {error.filename}")
        return 1
    except (ValueError, KeyError, TypeError) as error:
        print(f"cannot {args.command}: {error}")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
