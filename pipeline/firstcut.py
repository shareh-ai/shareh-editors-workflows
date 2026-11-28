"""The first cut: line the cameras up, drop the pauses and abandoned takes, show the centred camera.

Everything is measured in the first camera's own time. The other cameras are placed
against it by matching their sound, and each is named by its framing (centred, left, right, wide)
against the house example frames. As in the team's own first cuts (the shareh-house-style skill,
"The first cut"), the cut shows the centred medium shot only, every join a jump cut on it; build
--angles also brings in the other cameras the way the finished videos do.

Steps, each a command so a failure is easy to see and repeat:
  sync    <video>   measure every raw file and line the cameras up
  pauses  <video>   find every silence from the sound, and the voices the transcript missed
  listen  <video> --from S --to S   transcribe one short stretch again, for the takes agent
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
MIN_WORD_S = 0.25    # the shortest stretch kept when the sound is measured: a short word and its breath

# Measured on the team's ten first cuts and six finished videos (the shareh-house-style skill, "The first cut").
END_HOLD_S = 0.7           # the cut runs on this long past the sign-off's last word (team: 0.17-1.70 s, median 0.70)
END_FADE_S = 0.5           # and the picture fades to black over this much of it (team: 0.48 s, 10 of 10)
ANGLE_SURE = 0.45          # a camera matching a house framing less well than this is not named
OPEN_WIDE_S = (1.3, 2.4, 4.0)    # with --angles: the opening wide shot, shortest, usual, longest (finals 1.3-4.0 s)
CUTAWAY_EVERY_S = 12.0     # with --angles: a cutaway once the main camera has run this long (finals: about 5 a minute of presenter)
CUTAWAY_S = (2.0, 4.0)     # with --angles: how long a cutaway lasts (finals: about 2-4 s)
HOUSE_EXAMPLES = Path(__file__).resolve().parent.parent / ".claude" / "skills" / "shareh-house-style" / "examples"
ANGLES = {"centre": ("presenter-plain.jpg", "the centred medium shot"),
          "window": ("presenter-medium-window.jpg", "the medium shot from the left, by the window"),
          "set board": ("presenter-medium-set-board.jpg", "the medium shot from the right, by the set board"),
          "wide": ("open-wide-title-on-set-board.jpg", "the wide shot of the whole set")}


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


def loudness_on_camera_clock(env, offset_s: float, duration_s: float, hop_s: float = 0.01):
    """A recording's loudness in decibels, one value per hop of the first camera's time.
    own time = camera time + offset_s. Where it was not recording the value is NaN."""
    import numpy as np

    count = int(round(duration_s / hop_s))
    own = np.round(np.arange(count) + offset_s / hop_s).astype(np.int64)
    out = np.full(count, np.nan, dtype=np.float32)
    inside = (own >= 0) & (own < len(env))
    out[inside] = 20 * np.log10(np.asarray(env, dtype=np.float64)[own[inside]] + 1e-9)
    return out


def quiet_level(db) -> float:
    """The loudness below which a stretch counts as silence: a quarter of the way from the room's
    hum up to the voice. Measured on each recording, so a noisy camera and a clean recorder both work."""
    import numpy as np

    heard = np.asarray(db)[np.isfinite(db)]
    if not len(heard):
        return float("-inf")
    floor, voice = np.percentile(heard, 10), np.percentile(heard, 95)
    return float(floor + 0.25 * (voice - floor))


def _runs(mask, hop_s: float) -> list[tuple]:
    import numpy as np

    edges = np.diff(np.concatenate(([0], np.asarray(mask, dtype=np.int8), [0])))
    starts, ends = np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)
    return [(round(a * hop_s, 3), round(b * hop_s, 3)) for a, b in zip(starts, ends)]


def quiet_runs(db, level: float, hop_s: float = 0.01, min_sound_s: float = 0.05) -> list[tuple]:
    """Every silent stretch, in seconds. A click shorter than min_sound_s does not break a silence;
    a stretch with no recording (NaN) is never silent."""
    import numpy as np

    db = np.asarray(db)
    quiet = np.zeros(len(db), dtype=bool)
    finite = np.isfinite(db)
    quiet[finite] = db[finite] < level
    for a, b in _runs(finite & ~quiet, hop_s):            # sounds: fill the clicks in
        i, j = int(round(a / hop_s)), int(round(b / hop_s))
        if b - a < min_sound_s and i > 0 and j < len(db) and quiet[i - 1] and quiet[j]:
            quiet[i:j] = True
    return _runs(quiet, hop_s)


def find_silences(quiet: list[tuple], duration_s: float, min_gap_s: float = 0.2, pad_s: float = 0.05) -> list[tuple]:
    """The silences to remove: each one of min_gap_s or more, leaving pad_s of breath on each side,
    so two sentences meet with about 2 x pad_s between them. Silence at the very start or end goes whole."""
    found = []
    for start, end in quiet:
        if end - start < min_gap_s:
            continue
        a = 0.0 if start <= 0 else start + pad_s
        b = duration_s if end >= duration_s - 0.01 else end - pad_s
        if b > a:
            found.append((round(a, 3), round(min(b, duration_s), 3)))
    return found


def tighten(keeps: list[tuple], quiet: list[tuple], pad_s: float = 0.05) -> list[tuple]:
    """Move each kept stretch's edges in to the sound. A removal placed from word times often ends
    in the silence before the next word, because the speech model stretches words; this keeps only
    pad_s of that silence, wherever a pause, a take or a camera switch meets the cut."""
    out = []
    for start, end in keeps:
        for q_start, q_end in quiet:
            if q_start <= start < q_end:
                start = max(start, round(q_end - pad_s, 3))
            if q_start < end <= q_end:
                end = min(end, round(q_start + pad_s, 3))
        out.append((start, end))
    return out


def unheard_sound(quiet: list[tuple], words: list[dict], db, hop_s: float = 0.01,
                  min_s: float = 0.4, join_s: float = 0.3) -> list[tuple]:
    """Stretches with a voice in them but no word in the transcript. The speech model skips whole
    retakes, so these are where a repeated sentence hides."""
    import numpy as np

    sounding = np.isfinite(db)
    for a, b in quiet:
        sounding[int(round(a / hop_s)):int(round(b / hop_s))] = False
    merged: list[list[float]] = []
    for a, b in _runs(sounding, hop_s):
        if merged and a - merged[-1][1] < join_s:
            merged[-1][1] = b
        else:
            merged.append([a, b])
    spans = sorted((w["start_s"], w["end_s"]) for w in words)
    return [(a, b) for a, b in merged
            if b - a >= min_s and not any(s < b and e > a for s, e in spans)]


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


def hold_end(keeps: list[tuple], quiet: list[tuple], hold_s: float = END_HOLD_S) -> list[tuple]:
    """Let the last kept stretch run on hold_s past the last word, inside the silence that follows it,
    as the team's first cuts do (0.17-1.70 s, median 0.70 s, in 10 of 10), so the picture can fade
    to black on the sign-off. It never runs into the next sound."""
    if not keeps:
        return keeps
    start, end = keeps[-1]
    for q_start, q_end in quiet:
        if q_start <= end <= q_end:
            end = max(end, round(min(q_end, q_start + hold_s), 3))
            break
    return keeps[:-1] + [(start, end)]


def name_angle(picture, references: dict) -> tuple[str | None, float]:
    """Which of the house framings a camera's picture is: (angle, score), the angle None when nothing
    matches well. picture and references are small grey frames of one size; the score is their
    correlation with mean and spread removed, so a flat camera matches a graded reference."""
    import numpy as np

    def flat(frame):
        frame = np.asarray(frame, dtype=np.float64)
        frame = frame - frame.mean()
        return frame / (frame.std() or 1.0)

    mine = flat(picture)
    scores = {angle: float((mine * flat(ref)).mean()) for angle, ref in references.items()}
    if not scores:
        return None, 0.0
    best = max(scores, key=scores.get)
    return (best if scores[best] >= ANGLE_SURE else None), round(scores[best], 2)


def main_camera(sources: list[dict], asked: str | None = None) -> int:
    """The camera the first cut shows: the one the editor named, else the centred medium shot that
    matches the house frame best, else the first camera."""
    if asked:
        for index, source in enumerate(sources):
            if asked.lower() in (Path(source["path"]).name.lower(), Path(source["path"]).stem.lower()):
                return index
        raise ValueError(f"no camera named {asked} in 1-raw/")
    centred = [(s.get("angle_score") or 0.0, -i) for i, s in enumerate(sources) if s.get("angle") == "centre"]
    return -max(centred)[1] if centred else 0


def plan_cameras(keeps: list[tuple], main: int = 0) -> list[tuple]:
    """Which camera shows each stretch: [(start, end, camera index)], in the first camera's time.

    The team's first cut (10 of 10) is one camera, the centred medium shot, from the first frame
    to the last: every join is a jump cut on it, and the other cameras come in only with the review."""
    return [(start, end, main) for start, end in keeps]


def plan_angles(keeps: list[tuple], main: int, wide: int | None = None, others: tuple = (),
                open_s: tuple = OPEN_WIDE_S, every_s: float = CUTAWAY_EVERY_S, away_s: tuple = CUTAWAY_S,
                last_s: float = 8.0) -> list[tuple]:
    """What the finished videos do with the cameras (6 of 6), for an editor who wants it in the first cut.

    The wide shot over the greeting, from the start to the first join between open_s[0] and open_s[2]
    seconds (open_s[1] if no join falls there). Then a cutaway from the main camera at a join once it
    has been on screen every_s, to the other cameras in turn (the side angles, then the wide shot), for
    away_s[0] to away_s[1] seconds, ending at a join if one falls there; none in the last last_s, so the
    sign-off is on the main camera. Returns [(start, end, camera)] in the first camera's time."""
    starts, at = [], 0.0
    for start, end in keeps:
        starts.append(at)
        at += end - start
    total, joins = at, starts[1:]
    away: list[tuple] = []                                    # (from, to, camera), in the cut's own time
    if wide is not None and total > open_s[2] + away_s[1]:
        end = next((j for j in joins if open_s[0] <= j <= open_s[2]), open_s[1])
        away.append((0.0, end, wide))
    pool = [c for c in list(others) + ([wide] if wide is not None else []) if c != main]
    turn, free_from = 0, (away[-1][1] if away else 0.0)
    for j in joins if pool else []:
        if j - free_from < every_s or j > total - last_s:
            continue
        end = next((k for k in joins if away_s[0] <= k - j <= away_s[1]), j + (away_s[0] + away_s[1]) / 2)
        away.append((j, min(end, total), pool[turn % len(pool)]))
        turn, free_from = turn + 1, end
    plan = []
    for (start, end), cut_at in zip(keeps, starts):
        length = end - start
        edges = sorted({0.0, length} | {round(x - cut_at, 6) for a, b, _c in away for x in (a, b)
                                        if 0.0 < x - cut_at < length})
        for a, b in zip(edges, edges[1:]):
            camera = next((c for x, y, c in away if x - 1e-6 <= cut_at + a < y - 1e-6), main)
            plan.append((round(start + a, 3), round(start + b, 3), camera))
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
                      "source_in_s": round(own_in, 3), "media_s": sound["duration_s"], "channels": min(sound.get("channels", 1), 2),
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
                      "source_in_s": round(own_start, 3), "media_s": source["duration_s"], "size": tuple(source["size"])})
        if audio and previous_end is not None and abs(start - previous_end) < 1e-6:
            audio[-1]["end_s"] = round(at + length, 3)
        else:
            audio.append({"path": sources[0]["path"], "start_s": round(at, 3), "end_s": round(at + length, 3),
                          "source_in_s": round(start, 3), "media_s": sources[0]["duration_s"],
                          "channels": min(sources[0].get("channels", 2), 2)})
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


def _small_grey(path: Path, at_s: float | None = None):
    """One frame as a 64x36 grey picture, or None if it cannot be read."""
    import numpy as np

    seek = [] if at_s is None else ["-ss", f"{at_s:.2f}"]
    done = subprocess.run(["ffmpeg", "-v", "error", *seek, "-i", str(path), "-frames:v", "1", "-vf",
                           "scale=64:36:flags=area", "-pix_fmt", "gray", "-f", "rawvideo", "-"], capture_output=True)
    if done.returncode != 0 or len(done.stdout) != 64 * 36:
        return None
    return np.frombuffer(done.stdout, dtype=np.uint8).reshape(36, 64).astype(np.float32)


def house_angles() -> dict:
    """The house framings, from the example frames of the shareh-house-style skill."""
    found = {}
    for angle, (name, _said) in ANGLES.items():
        picture = _small_grey(HOUSE_EXAMPLES / name) if (HOUSE_EXAMPLES / name).is_file() else None
        if picture is not None:
            found[angle] = picture
    return found


def camera_angle(path: Path, duration_s: float, references: dict) -> tuple[str | None, float]:
    """Which house framing a camera file shows, from five frames across it (the presenter moves; the set does not)."""
    import numpy as np

    frames = [f for f in (_small_grey(path, duration_s * k) for k in (0.2, 0.35, 0.5, 0.65, 0.8)) if f is not None]
    if not frames or not references:
        return None, 0.0
    return name_angle(np.median(np.stack(frames), axis=0), references)


def sync(video: Path) -> int:
    from pipeline.xmeml import probe_video

    files = raw_files(video)
    if not files:
        print("1-raw/ holds no video files")
        return 1
    sources, unsure = [], []
    reference = _loudness(files[0]) if len(files) > 1 else None
    references = house_angles()
    for index, path in enumerate(files):
        info = probe_video(str(path))
        offset, confidence = (0.0, None) if index == 0 else find_offset(reference, _loudness(path))
        if confidence is not None and confidence < SURE:
            unsure.append(path.name)
        angle, score = camera_angle(path, info["duration_s"], references)
        sources.append({"path": str(path), "offset_s": round(offset, 3), "confidence": confidence,
                        "duration_s": info["duration_s"], "fps": info["fps"],
                        "size": [info["width"], info["height"]], "channels": info["audio_channels"],
                        "angle": angle, "angle_score": score})
        print(f"{path.name}: {info['duration_s']:.1f}s, {info['width']}x{info['height']}, {info['fps']:g} fps"
              + ("" if index == 0 else f", starts {-offset:+.2f}s against {files[0].name}")
              + (f", {ANGLES[angle][1]}" if angle else ", framing not recognised"))
    main = main_camera(sources)
    print(f"the first cut will show {Path(sources[main]['path']).name}"
          + (f", {ANGLES['centre'][1]}" if sources[main].get("angle") == "centre"
             else ": no camera looks like the centred medium shot; check, and name it with build --camera"))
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


def _heard_from(video: Path, sources: list[dict]) -> tuple[Path, float]:
    """The file whose sound the cut uses, and its offset: own time = camera time + offset."""
    sound = _sound(video)
    if sound is not None:
        return Path(sound["path"]), sound["offset_s"]
    return Path(sources[0]["path"]), 0.0


def _camera_loudness(video: Path, sources: list[dict]):
    """The cut's sound, as loudness on the first camera's clock, or None if it cannot be read."""
    path, offset = _heard_from(video, sources)
    try:
        return loudness_on_camera_clock(_loudness(path), offset, sources[0]["duration_s"])
    except (ValueError, FileNotFoundError):
        return None


def model_name(asked: str | None = None) -> str:
    """The speech model to use: the one asked for, else the best one already on this machine."""
    if asked:
        return asked
    try:
        from huggingface_hub import try_to_load_from_cache
    except ImportError:
        return "large-v3"
    for name in ("large-v3", "medium", "small"):
        if isinstance(try_to_load_from_cache(f"Systran/faster-whisper-{name}", "model.bin"), str):
            return name
    return "large-v3"


def _window_samples(path: Path, start_s: float, length_s: float):
    from pipeline.transcribe import _read_samples

    with tempfile.TemporaryDirectory() as folder:
        wav = Path(folder) / "a.wav"
        done = subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{max(start_s, 0):.3f}", "-t", f"{length_s:.3f}",
                               "-i", str(path), "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav)],
                              capture_output=True)
        if done.returncode != 0:
            raise ValueError(f"cannot read the sound of {path.name}")
        return _read_samples(wav)


def listen_words(video: Path, windows: list[tuple], language: str, model: str | None = None) -> list[list[dict]]:
    """Transcribe short stretches again, each on its own, in the first camera's time.

    On a short stretch the speech model hears what it skipped or garbled in the whole recording,
    such as a retake said just before the kept one."""
    from pipeline.transcribe import _load_model

    sources = read_json(_work(video) / "sources.json")
    path, offset = _heard_from(video, sources)
    speech = _load_model(model_name(model))
    heard = []
    for start, end in windows:
        own = max(start + offset, 0.0)
        samples = _window_samples(path, own, end - start)
        segments, _info = speech.transcribe(samples, language=language or None, word_timestamps=True,
                                            condition_on_previous_text=False)
        heard.append([{"start_s": round(w.start + own - offset, 2), "end_s": round(w.end + own - offset, 2),
                       "word": w.word.strip()} for s in segments for w in (s.words or [])])
    return heard


def listen(video: Path, start_s: float, end_s: float, model: str | None) -> int:
    sources = read_json(_work(video) / "sources.json")
    language = _transcript(video, sources).get("language", "")
    words = listen_words(video, [(start_s, end_s)], language, model)[0]
    print(" ".join(f"{w['word']}[{w['start_s']:.2f}-{w['end_s']:.2f}]" for w in words) or "no words heard")
    return 0


def pauses(video: Path, min_gap_s: float, pad_s: float, model: str | None = None, hear: bool = True) -> int:
    work = _work(video)
    sources = read_json(work / "sources.json")
    transcript = _transcript(video, sources)
    duration = sources[0]["duration_s"]
    words = spoken_spans(transcript)
    db = _camera_loudness(video, sources)
    (work / "silence.json").unlink(missing_ok=True)
    (work / "unheard.json").unlink(missing_ok=True)
    if db is None:
        # Word times alone: the speech model stretches words, so only long gaps are trusted.
        found = find_pauses(words, duration)
        print(f"could not read the sound of {_heard_from(video, sources)[0].name}; pauses found from word times only, "
              f"which leaves short silences in")
        if not words:
            print("no speech was found, so nothing can be judged as a pause")
    else:
        level = quiet_level(db)
        quiet = quiet_runs(db, level)
        found = find_silences(quiet, duration, min_gap_s, pad_s)
        write_json(work / "silence.json", {"level_db": round(level, 1), "pad_s": pad_s,
                                           "quiet": [[a, b] for a, b in quiet if b - a >= pad_s]})
        missed = unheard_sound(quiet, words, db)
        heard: list[list[dict]] = [[] for _ in missed]
        if missed and hear:
            try:
                heard = listen_words(video, [(max(a - 0.3, 0), min(b + 0.3, duration)) for a, b in missed],
                                     transcript.get("language", ""), model)
            except (ImportError, RuntimeError, ValueError, OSError) as error:
                print(f"could not transcribe the stretches the speech model skipped ({error})")
        write_json(work / "unheard.json", [{"start_s": a, "end_s": b, "words": " ".join(w["word"] for w in h),
                                            "word_times": h} for (a, b), h in zip(missed, heard)])
        print(f"{len(found)} silences of {min_gap_s:g}s or more, {sum(b - a for a, b in found):.1f}s in all, "
              f"cut to {2 * pad_s:g}s (silence is below {level:.0f} dB)")
        if missed:
            print(f"{len(missed)} stretches have a voice but no words in the transcript; see unheard.json")
    write_json(work / "pauses.json", [{"start_s": a, "end_s": b, "reason": "pause"} for a, b in found])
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


def _camera_line(sources: list[dict], main: int, angles: bool) -> str:
    def named(source):
        angle = source.get("angle")
        return Path(source["path"]).name + (f" ({ANGLES[angle][1]})" if angle in ANGLES else "")

    others = [named(s) for i, s in enumerate(sources) if i != main]
    if angles:
        wide = any(s.get("angle") == "wide" for i, s in enumerate(sources) if i != main)
        line = (f"Picture: {named(sources[main])} as the main camera"
                + (", the wide shot over the greeting" if wide else "")
                + (f", and a cutaway to another camera about every {CUTAWAY_EVERY_S:g} s, every camera used in turn."
                   if len(sources) > 1 else "; there is no other camera."))
    else:
        line = (f"Picture: {named(sources[main])} only, from start to end (--one-camera). "
                "Every join is a jump cut on it.")
    if others:
        line += (" The other cameras: " if angles else " Other cameras, lined up in sources.json: ") + "; ".join(others) + "."
    return line + "\n"


def build(video: Path, camera: str | None = None, angles: bool = True) -> int:
    work = _work(video)
    sources = [s for s in read_json(work / "sources.json")
               if s["confidence"] is None or s["confidence"] >= SURE]
    transcript = _transcript(video, sources)
    duration = sources[0]["duration_s"]
    paused = _removals(work / "pauses.json", duration)
    takes = _removals(work / "takes.json", duration)
    removes = [(r["start_s"], r["end_s"]) for r in paused + takes]
    silence = read_json(work / "silence.json") if (work / "silence.json").is_file() else None
    if silence is None:
        keeps = keep_ranges(duration, removes)
    else:
        # With the sound measured, a short word between two silences is kept, and a sliver of
        # silence left between two removals shrinks to nothing when its edges move in to the sound.
        quiet = [tuple(q) for q in silence["quiet"]]
        keeps = hold_end([(a, b) for a, b in tighten(keep_ranges(duration, removes, MIN_WORD_S), quiet, silence["pad_s"])
                          if b - a >= MIN_WORD_S], quiet)
    if not keeps:
        print("nothing would be left after the removals")
        return 1
    main = main_camera(sources, camera)
    if angles:
        wide = next((i for i, s in enumerate(sources) if s.get("angle") == "wide" and i != main), None)
        others = tuple(i for i, s in enumerate(sources) if i not in (main, wide))
        plan = plan_angles(keeps, main, wide, others)
    else:
        plan = plan_cameras(keeps, main)
    picture, sound, notes = first_cut_clips(sources, plan)
    notes = source_notes(sources) + notes
    if (work / "unheard.json").is_file():
        for row in read_json(work / "unheard.json"):
            if any(a < row["end_s"] and b > row["start_s"] for a, b in keeps):
                said = f": '{row['words']}'" if row.get("words") else ""
                notes.append(f"{format_time(row['start_s'])} to {format_time(row['end_s'])} has a voice the transcript "
                             f"missed{said}. It is kept; check it is not a retake")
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
             + (f"({len(sources)} cameras lined up, {len(plan)} shots).\n" if angles else
                f"(one camera shown, {len(keeps)} pieces; {len(sources)} camera{'s' if len(sources) != 1 else ''} lined up).\n"),
             _sound_line(recorder, sources[0], sound),
             _camera_line(sources, main, angles),
             f"End: the cut runs on up to {END_HOLD_S:g} s past the last word. The team's first cuts fade the "
             f"picture to black over the last {END_FADE_S:g} s, the sound running on: add that fade when you export.\n",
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
    parser.add_argument("command", choices=["sync", "pauses", "listen", "build"])
    parser.add_argument("video", type=Path)
    parser.add_argument("--min-gap", type=float, default=0.2,
                        help="shortest silence to shorten, in seconds. The team's own cuts shorten nearly every pause "
                             "and leave none over about 0.7 s")
    parser.add_argument("--pad", type=float, default=0.05,
                        help="breath left on each side of a shortened silence: two sentences meet about 0.1 s apart, "
                             "as at the team's joins (median 0.11 s)")
    parser.add_argument("--model", default=None, help="speech model; the best one on this machine if not given")
    parser.add_argument("--no-listen", action="store_true", help="do not transcribe the stretches the model skipped")
    parser.add_argument("--from", dest="from_s", type=float, help="listen: start, in the first camera's seconds")
    parser.add_argument("--to", dest="to_s", type=float, help="listen: end, in the first camera's seconds")
    parser.add_argument("--camera", help="build: the camera file to show, if not the centred medium shot sync found")
    parser.add_argument("--one-camera", action="store_true",
                        help="build: show the centred camera only, from start to end. By default the cut uses every "
                             "camera: the wide shot over the greeting, then cutaways to the other cameras")
    parser.add_argument("--angles", action="store_true", help=argparse.SUPPRESS)   # the default now; kept for old notes
    args = parser.parse_args(argv)
    try:
        video = open_video(args.video)
        if args.command == "sync":
            return sync(video)
        if args.command == "pauses":
            return pauses(video, args.min_gap, args.pad, args.model, not args.no_listen)
        if args.command == "listen":
            if args.from_s is None or args.to_s is None or args.to_s <= args.from_s:
                print("listen needs --from and --to, in seconds, with --to after --from")
                return 1
            return listen(video, args.from_s, args.to_s, args.model)
        return build(video, args.camera, not args.one_camera)
    except FileNotFoundError as error:
        print(error if error.filename is None else f"cannot find {error.filename}")
        return 1
    except (ValueError, KeyError, TypeError) as error:
        print(f"cannot {args.command}: {error}")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
