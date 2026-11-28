"""Compare a timeline we wrote with the team's own reference videos, and say where we differ.

Two levels:

- Always, style and pace, which hold even when the reference is another lesson: how long the
  pauses are and how much of the time is silence (measured from the sound, each file against its own
  noise floor), how often the picture changes, how loud it is, and how fast the instructor speaks.
- When a reference was cut from the same recording: which stretches of the recording each cut kept,
  and what one says that the other does not.

No video is rendered. Our side is the timeline's dialogue track (A1) put together from its source
files, and its picture changes read from the timeline. The reference side is the video file itself.

    python -m pipeline.compare <video> <timeline.xml> <reference folder> --kind first-cut|final
"""

import argparse
import difflib
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

from pipeline.firstcut import envelope, model_name, quiet_level, quiet_runs
from pipeline.job import utf8_stdout, write_json
from pipeline.preflight import reference_videos
from pipeline.style import parse_loudness, parse_scene_times
from pipeline.xmeml import read_timeline

RATE = 16000
HOP_S = 0.01
PAUSE_MIN_S = 0.1        # a shorter quiet is the gap inside a word, not a pause
LONG_PAUSE_S = 0.4       # a pause the viewer notices
WINDOW = 200             # 2 s of loudness, the piece of the reference looked for in the recording
STEP = 50                # one piece every 0.5 s
SURE = 0.97              # a piece that matches this well is in the recording
LIKELY = 0.8             # a weaker match counts when the pieces beside it match at the same place
CONTENT_S = 1.0          # between two matched places, a difference in kept time this large is content


# ------------------------------------------------------------------ our side

def _read_wav(path: Path):
    import numpy as np

    with wave.open(str(path), "rb") as reader:
        frames = reader.readframes(reader.getnframes())
    return np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0


def file_samples(path: Path):
    """A media file's sound, mono 16 kHz."""
    from pipeline.transcribe import extract_audio

    with tempfile.TemporaryDirectory() as folder:
        wav = Path(folder) / "a.wav"
        extract_audio(Path(path), wav)
        return _read_wav(wav)


def dialogue_clips(timeline: dict) -> tuple[list[dict], str]:
    """A1's clips from its main file (the one most of it comes from), and that file's path."""
    tracks = [t for t in timeline["tracks"] if t["kind"] == "audio" and t["clips"]]
    if not tracks:
        raise ValueError("the timeline has no sound")
    clips = tracks[0]["clips"]
    use: dict[str, float] = {}
    for clip in clips:
        use[clip["source_path"]] = use.get(clip["source_path"], 0.0) + clip["end_s"] - clip["start_s"]
    main = max(use, key=use.get)
    return [c for c in clips if c["source_path"] == main], main


def timeline_sound(timeline: dict, read=None):
    """The timeline's dialogue as it plays: A1's clips placed at their times. Returns the samples."""
    import numpy as np

    read = read or file_samples
    tracks = [t for t in timeline["tracks"] if t["kind"] == "audio" and t["clips"]]
    if not tracks:
        raise ValueError("the timeline has no sound")
    out = np.zeros(int(round(timeline["duration_s"] * RATE)), dtype=np.float32)
    cache: dict[str, object] = {}
    for clip in tracks[0]["clips"]:
        path = clip["source_path"]
        if path not in cache:
            cache[path] = read(Path(path))
        source = cache[path]
        at, start = int(round(clip["start_s"] * RATE)), int(round(clip["source_in_s"] * RATE))
        count = min(int(round((clip["end_s"] - clip["start_s"]) * RATE)), len(out) - at, len(source) - start)
        if count > 0 and at >= 0 and start >= 0:
            out[at:at + count] = source[start:start + count]
    return out


def picture_changes(timeline: dict) -> list[float]:
    """Times the picture changes: V1 switching to another file, and anything placed above V1
    coming in or going. A cut inside the same camera's picture is not counted, as the scene
    detection on a finished video does not see it either."""
    video = [t for t in timeline["tracks"] if t["kind"] == "video"]
    times: set[float] = set()
    if video:
        clips = video[0]["clips"]
        for before, after in zip(clips, clips[1:]):
            if after["source_path"] != before["source_path"] or after["start_s"] - before["end_s"] > 0.05:
                times.add(round(after["start_s"], 2))
    for track in video[1:]:
        for clip in track["clips"]:
            times.update((round(clip["start_s"], 2), round(clip["end_s"], 2)))
    end = timeline["duration_s"]
    return sorted(t for t in times if 0 < t < end - 0.05)


# ------------------------------------------------------------------ style and pace

def sound_measures(samples) -> dict:
    """Pauses and silence, measured against this file's own noise floor."""
    import numpy as np

    db = 20 * np.log10(envelope(samples).astype(np.float64) + 1e-9)
    duration = len(db) * HOP_S
    level = quiet_level(db)
    heard = db[np.isfinite(db)]
    floor, voice = (float(np.percentile(heard, 10)), float(np.percentile(heard, 95))) if len(heard) else (0.0, 0.0)
    quiet = [(a, b) for a, b in quiet_runs(db, level) if b - a >= PAUSE_MIN_S]
    inner = [(a, b) for a, b in quiet if a > 0 and b < duration - 0.01]     # not the silence before or after
    pauses = sorted(b - a for a, b in inner)
    minutes = max(duration / 60, 1e-9)
    return {
        "duration_s": round(duration, 2),
        "quiet_level_db": round(level, 1),
        "floor_to_voice_db": round(voice - floor, 1),
        "silence_share": round(sum(b - a for a, b in quiet) / max(duration, 1e-9), 3),
        "pauses_per_minute": round(len(pauses) / minutes, 1),
        "median_pause_s": round(float(np.median(pauses)), 2) if pauses else None,
        "pause_90th_s": round(float(np.percentile(pauses, 90)), 2) if pauses else None,
        "long_pauses_per_minute": round(sum(p >= LONG_PAUSE_S for p in pauses) / minutes, 1),
        "longest_pause_s": round(pauses[-1], 2) if pauses else None,
        "speech_s": round(duration - sum(b - a for a, b in quiet), 1),
        "pauses": [[round(a, 2), round(b, 2)] for a, b in inner],
        # silence before the first sound and after the last: how the cut opens and ends
        "lead_in_s": round(quiet[0][1], 2) if quiet and quiet[0][0] <= 0 else 0.0,
        "tail_s": round(duration - quiet[-1][0], 2) if quiet and quiet[-1][1] >= duration - 0.01 else 0.0,
    }


def shot_measures(changes: list[float], duration_s: float) -> dict:
    import numpy as np

    edges = [0.0] + sorted(t for t in changes if 0 < t < duration_s) + [duration_s]
    lengths = [b - a for a, b in zip(edges, edges[1:]) if b > a]
    return {"picture_changes_per_minute": round((len(lengths) - 1) / max(duration_s / 60, 1e-9), 1),
            "median_shot_s": round(float(np.median(lengths)), 1) if lengths else None,
            "shortest_shot_s": round(min(lengths), 2) if lengths else None}


def loudness(samples) -> dict:
    """Integrated loudness (LUFS) and loudness range of the samples, from ffmpeg's ebur128."""
    import numpy as np

    with tempfile.TemporaryDirectory() as folder:
        wav = Path(folder) / "a.wav"
        with wave.open(str(wav), "wb") as writer:
            writer.setnchannels(1)
            writer.setsampwidth(2)
            writer.setframerate(RATE)
            writer.writeframes((np.clip(samples, -1, 1) * 32767).astype(np.int16).tobytes())
        done = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(wav), "-af", "ebur128", "-f", "null", "-"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
    return parse_loudness(done.stderr)


def timeline_joins(timeline: dict) -> int:
    """How many joins the cut has: places on V1 where the picture jumps to another moment or another file.
    On a one-camera first cut each is a jump cut."""
    video = [t for t in timeline["tracks"] if t["kind"] == "video"]
    if not video:
        return 0
    clips = video[0]["clips"]
    return sum(1 for before, after in zip(clips, clips[1:])
               if after["source_path"] != before["source_path"]
               or abs(after["source_in_s"] - (before["source_in_s"] + before["end_s"] - before["start_s"])) > 0.05)


def jump_cuts(differences, fps: float = 25.0, ratio: float = 2.5, floor: float = 1.2) -> list[float]:
    """Times of cuts inside one camera's picture, from the mean frame difference of small grey frames:
    a difference standing out `ratio` times from the six frames each side. A big gesture can pass too:
    on a team first cut whose joins were known this found 77 of 123 joins and 31 moments with none."""
    import numpy as np

    d = np.asarray(differences, dtype=np.float64)
    found: list[int] = []
    for i in range(len(d)):
        around = np.concatenate([d[max(0, i - 6):i], d[i + 1:i + 7]])
        if not len(around) or d[i] <= floor or d[i] <= ratio * float(np.median(around)) + 0.6:
            continue
        if found and i - found[-1] < 4:
            if d[i] > d[found[-1]]:
                found[-1] = i
            continue
        found.append(i)
    return [round((i + 1) / fps, 2) for i in found]


def file_jump_cuts(path: Path) -> list[float]:
    """The jump cuts in a video file, read from its picture at 64x36, 25 frames a second."""
    import numpy as np

    done = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-an", "-vf", "fps=25,scale=64:36:flags=area",
                           "-pix_fmt", "gray", "-f", "rawvideo", "-"], capture_output=True)
    frames = np.frombuffer(done.stdout, dtype=np.uint8)
    frames = frames[: len(frames) // (64 * 36) * 64 * 36].reshape(-1, 36, 64).astype(np.float32)
    if len(frames) < 2:
        return []
    return jump_cuts(np.abs(np.diff(frames, axis=0)).mean(axis=(1, 2)))


def file_picture_changes(path: Path) -> list[float]:
    done = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-an", "-vf",
                           "scale=320:-2,select='gt(scene,0.3)',showinfo", "-f", "null", "-"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    return parse_scene_times(done.stderr)


def pace(words: list[dict], speech_s: float) -> float | None:
    """Words per minute of speech, silences left out."""
    if not words or speech_s <= 0:
        return None
    return round(len(words) / (speech_s / 60), 0)


# ------------------------------------------------------------------ the same recording?

def _db(env):
    import numpy as np

    return np.asarray(env, dtype=np.float64) * 1000.0        # linear loudness, scaled for readable numbers


def match_pieces(ref_env, rec_env, window: int = WINDOW, step: int = STEP) -> list[tuple]:
    """For each 2 s piece of the reference, every 0.5 s: where it best matches in the recording,
    and how well (normalised correlation, 1 is perfect). Returns (ref_s, rec_s, score)."""
    import numpy as np

    rec, ref = _db(rec_env), _db(ref_env)
    n = len(rec)
    if n < window or len(ref) < window:
        return []
    sums = np.concatenate(([0.0], np.cumsum(rec)))
    squares = np.concatenate(([0.0], np.cumsum(rec * rec)))
    mean = (sums[window:] - sums[:-window]) / window
    spread = np.sqrt(np.maximum((squares[window:] - squares[:-window]) / window - mean * mean, 0.0))
    floor = max(float(np.percentile(spread, 20)) * 0.1, 1e-6)
    size = 1 << int(np.ceil(np.log2(n + window)))
    whole = np.fft.rfft(rec, size)
    found = []
    for start in range(0, len(ref) - window + 1, step):
        piece = ref[start:start + window] - ref[start:start + window].mean()
        piece_spread = piece.std()
        if piece_spread <= floor:
            continue                                          # silence: it matches anywhere
        score = np.fft.irfft(whole * np.conj(np.fft.rfft(piece, size)), size)[:n - window + 1]
        score = np.where(spread > floor, score / (window * np.maximum(spread, floor) * piece_spread), 0.0)
        best = int(np.argmax(score))
        found.append((round(start * HOP_S, 2), round(best * HOP_S, 2), float(score[best])))
    return found


def anchors(pieces: list[tuple], sure: float = SURE, likely: float = LIKELY) -> list[tuple]:
    """The pieces to trust: a near-perfect match, or a good one whose neighbours match at the same
    place, then only those that keep the recording's order. Music and processing spoil many pieces
    of a finished video, so a piece that does not match proves nothing."""
    kept = []
    for i, (ref_s, rec_s, score) in enumerate(pieces):
        if score < likely:
            continue
        agree = sum(1 for j in (i - 2, i - 1, i + 1, i + 2)
                    if 0 <= j < len(pieces) and pieces[j][2] >= likely
                    and abs((pieces[j][1] - pieces[j][0]) - (rec_s - ref_s)) < 0.06)
        if score >= sure or agree >= 2:
            kept.append((ref_s, rec_s, score))
    # the longest run that moves forward in the recording
    best_len, back = [1] * len(kept), [-1] * len(kept)
    for i in range(len(kept)):
        for j in range(max(0, i - 60), i):
            if kept[j][1] <= kept[i][1] + 0.05 and best_len[j] + 1 > best_len[i]:
                best_len[i], back[i] = best_len[j] + 1, j
    if not kept:
        return []
    i = max(range(len(kept)), key=best_len.__getitem__)
    chain = []
    while i >= 0:
        chain.append(kept[i])
        i = back[i]
    return chain[::-1]


def is_same_recording(pieces: list[tuple], chain: list[tuple]) -> bool:
    return len(chain) >= 20 and len(chain) >= 0.1 * max(len(pieces), 1)


def speed(ref_env, rec_env, chain: list[tuple]) -> float | None:
    """How much faster the reference plays than the recording, from a few clean 5 s stretches:
    each is stretched by x0.96 to x1.14 and matched again. 1.0 means not sped up."""
    import numpy as np

    rec, ref = _db(rec_env), _db(ref_env)
    length = 500
    picks = []
    for i in range(2, len(chain) - 2):
        a, b = chain[i - 2], chain[i + 2]
        if 0 < b[0] - a[0] <= 2.5 and 0.9 <= (b[1] - a[1]) / (b[0] - a[0]) <= 1.2:
            picks.append(chain[i])
    best_factors = []
    for ref_s, rec_s, _score in picks[:: max(1, len(picks) // 9)][:9]:
        start = int(round(ref_s / HOP_S))
        piece = ref[start:start + length]
        if len(piece) < length:
            continue
        results = []
        for factor in np.arange(0.96, 1.1401, 0.01):
            stretched = np.interp(np.arange(0, length * factor) / factor, np.arange(length), piece)
            w = len(stretched)
            centre = int(round(rec_s / HOP_S))
            best = 0.0
            for shift in range(-30, 31):
                at = centre + shift
                if at < 0 or at + w > len(rec):
                    continue
                seg = rec[at:at + w]
                if seg.std() > 0 and stretched.std() > 0:
                    best = max(best, float(np.corrcoef(seg, stretched)[0, 1]))
            results.append((best, round(float(factor), 2)))
        top = max(results)
        if top[0] >= 0.9:
            best_factors.append(top[1])
    return float(np.median(best_factors)) if best_factors else None


def coverage(ranges: list[tuple], a: float, b: float) -> float:
    """How much of the recording's stretch a..b our cut keeps."""
    return sum(max(0.0, min(b, hi) - max(a, lo)) for lo, hi, _at in ranges)


def on_our_timeline(ranges: list[tuple], rec_s: float) -> float:
    """Where a moment of the recording sits in our cut, or the nearest kept moment."""
    best, distance = 0.0, float("inf")
    for lo, hi, at in ranges:
        if lo <= rec_s <= hi:
            return at + rec_s - lo
        d = min(abs(rec_s - lo), abs(rec_s - hi))
        if d < distance:
            best, distance = (at if rec_s < lo else at + hi - lo), d
    return best


def kept_time(chain: list[tuple], ranges: list[tuple]) -> dict:
    """Between each two trusted matches: the reference's time against the time our cut keeps of the
    same stretch of the recording. Small differences add up to pacing; a large one is content that one
    cut kept and the other did not. Only the part of the recording our cut spans is compared."""
    if not ranges:
        return {"ours_s": 0.0, "theirs_s": 0.0, "differences": [], "ref_covers": None}
    first, last = ranges[0][0] - 1.0, ranges[-1][1] + 1.0
    pairs = []
    for (r1, c1, _), (r2, c2, _) in zip(chain, chain[1:]):
        if r2 <= r1 or c2 < c1 - 0.05 or c1 < first or c2 > last:
            continue
        theirs, ours = r2 - r1, coverage(ranges, c1, c2)
        gap = ours - theirs
        leans = abs(gap) >= 0.2 and abs(gap) >= 0.4 * theirs
        pairs.append({"ref": (r1, r2), "rec": (c1, c2), "ours": ours, "theirs": theirs, "leans": leans})
    # neighbouring stretches that lean the same way are one difference; it is content if it adds up
    groups: list[list[dict]] = []
    for p in pairs:
        if not p["leans"]:
            continue
        sign = p["ours"] > p["theirs"]
        last_group = groups[-1] if groups else None
        if (last_group and (last_group[-1]["ours"] > last_group[-1]["theirs"]) == sign
                and p["ref"][0] - last_group[-1]["ref"][1] <= 3.0):
            last_group.append(p)
        else:
            groups.append([p])
    # a match placed a little off makes one stretch lean one way and the next the other: they cancel
    def net(group):
        return sum(p["ours"] - p["theirs"] for p in group)

    joined: list[list[dict]] = []
    for group in groups:
        if joined and group[0]["ref"][0] - joined[-1][-1]["ref"][1] <= 0.5 and (net(group) > 0) != (net(joined[-1]) > 0):
            joined[-1] = joined[-1] + group
        else:
            joined.append(group)
    groups = [g for g in joined if abs(net(g)) >= CONTENT_S]
    content = {id(p) for g in groups for p in g}
    ours_total = sum(p["ours"] for p in pairs if id(p) not in content)
    theirs_total = sum(p["theirs"] for p in pairs if id(p) not in content)
    differences = []
    for group in groups:
        ours, theirs = sum(p["ours"] for p in group), sum(p["theirs"] for p in group)
        differences.append({"ref_from_s": group[0]["ref"][0], "ref_to_s": group[-1]["ref"][1],
                            "rec_from_s": group[0]["rec"][0], "rec_to_s": group[-1]["rec"][1],
                            "ours_s": round(ours, 2), "theirs_s": round(theirs, 2),
                            "our_at_s": round(on_our_timeline(ranges, group[0]["rec"][0]), 2)})
    return {"ours_s": round(ours_total, 1), "theirs_s": round(theirs_total, 1), "differences": differences,
            "ref_covers": [chain[0][1], chain[-1][1]] if chain else None}


# ------------------------------------------------------------------ what is said

_MARKS = re.compile(r"[ً-ْـٰ]")
_PUNCT = re.compile(r"[^\w]+")


def normalise(word: str) -> str:
    """A word as the speech model might write it either way: no vowel marks or punctuation,
    one form of alef, ya and ta marbuta."""
    word = _MARKS.sub("", word.lower())
    word = re.sub("[أإآٱ]", "ا", word).replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    return _PUNCT.sub("", word)


def word_differences(ours: list[dict], theirs: list[dict], min_words: int = 6) -> list[dict]:
    """Passages of at least min_words words that one cut says and the other does not."""
    a = [normalise(w["word"]) for w in ours]
    b = [normalise(w["word"]) for w in theirs]
    keep_a = [i for i, w in enumerate(a) if w]
    keep_b = [i for i, w in enumerate(b) if w]
    a2, b2 = [a[i] for i in keep_a], [b[i] for i in keep_b]
    found = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a2, b2, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        only_ours, only_theirs = i2 - i1, j2 - j1
        if only_ours >= min_words and only_theirs <= only_ours / 3:
            words = [ours[keep_a[i]] for i in range(i1, i2)]
            found.append({"only_in": "ours", "our_at_s": round(words[0]["start_s"], 1),
                          "our_to_s": round(words[-1]["end_s"], 1),
                          "ref_at_s": round(theirs[keep_b[j1]]["start_s"], 1) if j1 < len(keep_b) else None,
                          "words": len(words), "text": " ".join(w["word"] for w in words)})
        elif only_theirs >= min_words and only_ours <= only_theirs / 3:
            words = [theirs[keep_b[j]] for j in range(j1, j2)]
            found.append({"only_in": "reference", "ref_at_s": round(words[0]["start_s"], 1),
                          "ref_to_s": round(words[-1]["end_s"], 1),
                          "our_at_s": round(ours[keep_a[i1]]["start_s"], 1) if i1 < len(keep_a) else None,
                          "words": len(words), "text": " ".join(w["word"] for w in words)})
    return found


def to_recording(ranges: list[tuple], our_s: float) -> float | None:
    """The recording's time of a moment in our cut."""
    for lo, hi, at in ranges:
        if at <= our_s <= at + hi - lo:
            return lo + our_s - at
    return None


def confirmed_by_sound(found: list[dict], chain: list[tuple], ranges: list[tuple]) -> list[dict]:
    """Keep only the passages the sound does not contradict. The transcripts are rough and the two can
    be written differently, so a passage 'only ours' that the reference's sound was matched inside is
    in both, and one 'only in the reference' whose matched sound our cut keeps is in both."""
    kept = []
    for d in found:
        if d["only_in"] == "ours":
            a, b = to_recording(ranges, d["our_at_s"]), to_recording(ranges, d["our_to_s"])
            if a is not None and b is not None and sum(1 for _r, c, _s in chain if a <= c <= b) >= 3:
                continue
        else:
            inside = [c for r, c, _s in chain if d["ref_at_s"] <= r <= d["ref_to_s"]]
            if len(inside) >= 3 and sum(1 for c in inside if coverage(ranges, c, c + 0.5) > 0.25) >= len(inside) / 2:
                continue
        kept.append(d)
    return kept


def hear(samples, language: str, model: str | None = None) -> list[dict]:
    """Every word said in the samples, with its time."""
    from pipeline.transcribe import _gpu_libraries_missing, _load_model, _run_model

    name = model_name(model)
    try:
        result = _run_model(_load_model(name), samples, language)
    except RuntimeError as error:
        if not _gpu_libraries_missing(error):
            raise
        result = _run_model(_load_model(name, "cpu"), samples, language)
    return [w for s in result["segments"] for w in s["words"]]


# ------------------------------------------------------------------ putting it together

def _fingerprint(path: Path) -> str:
    stat = Path(path).stat()
    return hashlib.sha1(f"{Path(path).resolve()}|{stat.st_size}|{stat.st_mtime_ns}".encode()).hexdigest()[:12]


def measure_reference(path: Path, cache: Path, language: str, model: str | None, words: bool,
                      joins: bool = False) -> dict:
    """A reference video's measures and words, read from the cache when the file has not changed.
    joins: also count the jump cuts in its picture (for a first cut: one camera, so every join shows)."""
    cache.mkdir(parents=True, exist_ok=True)
    saved = cache / f"{Path(path).stem}-{_fingerprint(path)}.json"
    data = json.loads(saved.read_text(encoding="utf-8")) if saved.is_file() else {}
    changed = False
    if "sound" not in data:
        samples = file_samples(path)
        data["sound"] = sound_measures(samples)
        data["loudness"] = loudness(samples)
        data["shots"] = shot_measures(file_picture_changes(path), data["sound"]["duration_s"])
        if words:
            data["words"] = hear(samples, language, model)
        changed = True
    elif "tail_s" not in data["sound"]:                       # measured before the opening and ending were
        data["sound"] = sound_measures(file_samples(path))
        changed = True
    if words and "words" not in data:
        data["words"] = hear(file_samples(path), language, model)
        changed = True
    if joins and "jump_cuts" not in data:
        data["jump_cuts"] = file_jump_cuts(path)
        changed = True
    if changed:
        write_json(saved, data)
    data["path"] = str(path)
    return data


# (key, label, how to show it, how far from the median counts as a difference (None: judged against the
# references' range, see RANGED), what it means when ours is higher)
MEASURES = [
    ("silence_share", "Share of silence", lambda v: f"{v * 100:.0f}%", lambda o, r: abs(o - r) >= 0.04,
     "more of ours is silence: pauses are kept longer or more often"),
    ("median_pause_s", "Typical pause", lambda v: f"{v:.2f} s", lambda o, r: abs(o - r) >= 0.08,
     "our pauses are longer"),
    ("pause_90th_s", "Long end of the pauses (9 in 10 are shorter)", lambda v: f"{v:.2f} s",
     lambda o, r: abs(o - r) >= 0.15, "our longer pauses are longer"),
    ("long_pauses_per_minute", f"Pauses of {LONG_PAUSE_S} s or more, per minute", lambda v: f"{v:.1f}",
     lambda o, r: abs(o - r) >= 1.0, "we leave more noticeable pauses"),
    ("pauses_per_minute", "Pauses per minute", lambda v: f"{v:.0f}", None,
     "more pauses: the sentences are cut into more pieces with breaths between"),
    ("picture_changes_per_minute", "Picture changes per minute", lambda v: f"{v:.1f}",
     None, "the picture changes more often"),
    ("median_shot_s", "Typical shot", lambda v: f"{v:.1f} s", None,
     "our shots stay on screen longer"),
    ("integrated_lufs", "Loudness", lambda v: f"{v:.1f} LUFS", None, "ours is louder"),
    ("words_per_minute", "Speaking pace (words per minute of speech)", lambda v: f"{v:.0f}",
     lambda o, r: abs(o - r) >= 0.15 * max(r, 1), "the instructor sounds faster in ours"),
]

# Only for a first cut, which the team makes on one camera with every join a jump cut, opening on the first
# word and running on past the last (the shareh-house-style skill, "The first cut"; ten first cuts measured).
FIRST_CUT_MEASURES = [
    ("joins_per_minute", "Joins per minute (the reference's counted from its picture, about ±30 %)",
     lambda v: f"{v:.0f}", lambda o, r: abs(o - r) >= 0.3 * max(r, 1),
     "we cut more often: more takes or pauses taken out, or pieces cut finer"),
    ("lead_in_s", "Silence before the first word", lambda v: f"{v:.2f} s", lambda o, r: abs(o - r) >= 0.3,
     "ours waits longer before the first word"),
    ("tail_s", "Silence after the last word", lambda v: f"{v:.2f} s", lambda o, r: abs(o - r) >= 0.5,
     "ours runs on longer after the last word"),
]

# Measures that say nothing about a one-camera first cut: one shot runs the whole length.
NOT_FOR_FIRST_CUTS = {"median_shot_s"}


# Measures the team's own finished videos spread widely on (see the shareh-house-style skill, "Pacing" and
# "Sound"): ours differs only when it falls outside the references' whole range, by more than a small slack,
# never for being some way from their median. The six finished lessons change picture 7.6 to 15.5 times a
# minute and sit at -18.8 to -10.3 LUFS, so that range counts as within style even when fewer references
# are given. (key: slack beyond the range, as a function of the range's edge; the house range or None)
RANGED = {
    "picture_changes_per_minute": (lambda edge: 0.1 * max(edge, 1), (7.6, 15.5)),
    "median_shot_s": (lambda edge: 0.1 * max(edge, 1), (2.0, 3.9)),
    "pauses_per_minute": (lambda edge: 0.15 * max(edge, 1), None),
    "integrated_lufs": (lambda edge: 1.0, (-18.8, -10.3)),
}


def flat(m: dict) -> dict:
    out = {**m["sound"], **m["shots"], **(m.get("loudness") or {})}
    out["words_per_minute"] = pace(m.get("words") or [], m["sound"]["speech_s"])
    if m.get("joins") is not None:
        out["joins_per_minute"] = round(m["joins"] / max(m["sound"]["duration_s"] / 60, 1e-9), 1)
    elif m.get("jump_cuts") is not None:
        out["joins_per_minute"] = round(len(m["jump_cuts"]) / max(m["sound"]["duration_s"] / 60, 1e-9), 1)
    return out


def compare_measures(ours: dict, references: list[dict], kind: str = "final") -> list[dict]:
    """Ours against the references, measure by measure. For a first cut the finished videos' house ranges
    (picture changes, shot length, loudness) do not apply: the team's first cuts are one camera, unmixed."""
    import numpy as np

    first_cut = kind == "first-cut"
    measures = ([m for m in MEASURES if m[0] not in NOT_FOR_FIRST_CUTS] + FIRST_CUT_MEASURES) if first_cut else MEASURES
    rows = []
    for key, label, show, differs, higher in measures:
        values = [r[key] for r in references if r.get(key) is not None]
        mine = ours.get(key)
        if mine is None or not values:
            rows.append({"key": key, "label": label, "ours": show(mine) if mine is not None else "-",
                         "reference": "-", "differs": False, "note": ""})
            continue
        ref = float(np.median(values))
        shown = show(ref) if len(values) == 1 else f"{show(ref)} ({show(min(values))} to {show(max(values))})"
        if key in RANGED:
            slack, house = RANGED[key]
            lo, hi = min(values), max(values)
            if first_cut and key == "picture_changes_per_minute":
                # The team's first cuts stay on one camera; the editor asked for ours to use every camera,
                # as the finished videos do, so it is held to the finished videos' range instead.
                lo, hi = house
                shown = f"{show(house[0])} to {show(house[1])} in the team's finished videos (their first cuts: {shown})"
            house = None if first_cut else house
            if house:
                lo, hi = min(lo, house[0]), max(hi, house[1])
                shown += f"; the team's finished videos {show(house[0])} to {show(house[1])}"
            gap = mine < lo - slack(abs(lo)) or mine > hi + slack(abs(hi))
            above = mine > hi
        else:
            gap = bool(differs(mine, ref))
            above = mine > ref
        note = ""
        if gap:
            note = higher if above else "ours is lower: " + {
                "silence_share": "less of ours is silence, it may feel rushed",
                "median_pause_s": "our pauses are shorter, it may feel rushed",
                "pause_90th_s": "our longer pauses are shorter",
                "long_pauses_per_minute": "we leave fewer noticeable pauses",
                "pauses_per_minute": "fewer pauses",
                "picture_changes_per_minute": "the picture changes less often",
                "median_shot_s": "our shots are shorter",
                "integrated_lufs": "ours is quieter",
                "words_per_minute": "the instructor sounds slower in ours",
                "joins_per_minute": "we cut less often: a pause or a retake the team would take out may be left in",
                "lead_in_s": "ours starts sooner",
                "tail_s": "ours stops sooner after the last word",
            }[key]
        rows.append({"key": key, "label": label, "ours": show(mine), "reference": shown, "differs": gap, "note": note})
    return rows


def clock(seconds: float | None) -> str:
    if seconds is None:
        return "-"
    seconds = max(seconds, 0)
    return f"{int(seconds // 60):02d}:{seconds % 60:04.1f}"


def _quote(text: str, words: int = 14) -> str:
    parts = text.split()
    return " ".join(parts[:words]) + (" ..." if len(parts) > words else "")


def write_report(path: Path, kind: str, timeline_name: str, ours: dict, rows: list[dict], refs: list[dict],
                 same: dict | None, notes: list[str]) -> str:
    title = "first cut" if kind == "first-cut" else "finished video"
    lines = [f"# {timeline_name} against the reference {title}", ""]
    lines.append("Reference: " + ", ".join(Path(r["path"]).name for r in refs) + ".")
    lines.append(f"Ours: {clock(ours['duration_s'])} long. Reference: "
                 + ", ".join(clock(r["sound"]["duration_s"]) for r in refs) + ".")
    lines += [""] + [f"- {n}" for n in notes] + ([""] if notes else [])
    differ = [r for r in rows if r["differs"]]
    lines += ["## Where we differ in style and pace", ""]
    lines += [f"- **{r['label']}**: ours {r['ours']}, reference {r['reference']}. {r['note'][0].upper()}{r['note'][1:]}."
              for r in differ] or ["- Nothing: every measure below is within the reference's range."]
    lines += ["", "| Measure | Ours | Reference |", "|---|---|---|"]
    lines += [f"| {r['label']}{' (differs)' if r['differs'] else ''} | {r['ours']} | {r['reference']} |" for r in rows]
    if same is not None:
        lines += ["", f"## Same recording: {Path(same['path']).name}", ""]
        k = same["kept"]
        lines.append(f"- {same['anchors']} of its {same['pieces']} two-second pieces were found in our recording.")
        if same.get("speed") is not None:
            lines.append("- It plays at the recording's own speed." if abs(same["speed"] - 1) < 0.015
                         else f"- It plays at x{same['speed']:.2f} the recording's speed: part of any length "
                              f"difference is speed, not cutting.")
        if k["theirs_s"] > 0:
            diff = k["ours_s"] - k["theirs_s"]
            lines.append(f"- Over the stretches both cuts keep, ours runs {k['ours_s']:.0f} s and theirs {k['theirs_s']:.0f} s "
                         f"({'+' if diff >= 0 else ''}{diff:.1f} s, {diff / k['theirs_s'] * 100:+.0f}%): "
                         + ("the same pace." if abs(diff) < 0.02 * k["theirs_s"] else
                            "ours keeps more: longer pauses, or more left around a retake or a hesitation "
                            "(the pause measures above tell which)." if diff > 0 else
                            "ours is cut tighter: shorter pauses, or less left around a retake or a hesitation."))
        if k["differences"]:
            lines += ["", "Stretches of the recording where one cut keeps a lot more than the other:", ""]
            for d in k["differences"]:
                more = "they keep" if d["theirs_s"] > d["ours_s"] else "we keep"
                lines.append(f"- {more} {abs(d['theirs_s'] - d['ours_s']):.1f} s more: reference {clock(d['ref_from_s'])} to "
                             f"{clock(d['ref_to_s'])}, ours at {clock(d['our_at_s'])} (recording {clock(d['rec_from_s'])} "
                             f"to {clock(d['rec_to_s'])}).")
        if same.get("words") is not None:
            lines += ["", "What one says and the other does not (from both transcripts, which are rough: "
                      "listen before acting):", ""]
            for d in same["words"]:
                if d["only_in"] == "ours":
                    lines.append(f"- Only ours, {clock(d['our_at_s'])} to {clock(d['our_to_s'])} (reference near "
                                 f"{clock(d['ref_at_s'])}): \"{_quote(d['text'])}\"")
                else:
                    lines.append(f"- Only the reference, {clock(d['ref_at_s'])} to {clock(d['ref_to_s'])} (ours near "
                                 f"{clock(d['our_at_s'])}): \"{_quote(d['text'])}\"")
            if not same["words"]:
                lines.append("- Nothing: both say the same.")
    text = "\n".join(lines) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return text


def compare(video: Path, xml: Path, references: list[Path], kind: str, out: Path, language: str = "ar",
            model: str | None = None, words: bool = True) -> dict:
    video, xml = Path(video), Path(xml)
    cache = video / ".work" / "compare"
    timeline = read_timeline(xml)
    samples = timeline_sound(timeline)
    ours = {"sound": sound_measures(samples), "loudness": loudness(samples),
            "shots": shot_measures(picture_changes(timeline), timeline["duration_s"])}
    if kind == "first-cut":
        ours["joins"] = timeline_joins(timeline)
    if words:
        ours["words"] = hear(samples, language, model)
    refs = [measure_reference(p, cache, language, model, words, joins=kind == "first-cut") for p in references]
    rows = compare_measures(flat(ours), [flat(r) for r in refs], kind)
    if kind == "final":
        for row in rows:
            if row["differs"] and row["key"] in ("silence_share", "pauses_per_minute", "long_pauses_per_minute") \
                    and row["note"] and not row["note"].startswith("ours is lower"):
                row["note"] += (", though music under a finished video's voice also fills its short silences, "
                                "so compare with the reference first cuts too")

    notes = []
    if kind == "first-cut":
        notes.append("Loudness: our first cut keeps the recording's level. The team's first cuts are raised to peak "
                     "near 0 dBFS (about -11 to -15 LUFS) but not levelled; raise ours at export, it is not a "
                     "difference in the cut.")
        notes.append("The team's first cuts end with the picture fading to black over about 0.5 s; our timeline "
                     "has no fade (the editor adds it), so compare the silence after the last word, not the picture.")
    else:
        notes.append("Loudness and music: our timeline's sound is the dialogue only, before the mix, music and "
                     "sound effects. The team's finished videos have no shared loudness (-18.8 to -10.3 LUFS, "
                     "8.5 LU apart), so loudness is flagged only outside that whole range; the level is the "
                     "editor's call, and a true peak above 0 dBFS is a fault whatever the reference does.")
    for r in refs:
        if r["sound"]["floor_to_voice_db"] < 20:
            notes.append(f"{Path(r['path']).name} has music or noise under the voice, so its pauses and silence "
                         f"are measured less surely than ours.")

    clips, main = dialogue_clips(timeline)
    ranges = sorted((c["source_in_s"], c["source_in_s"] + c["end_s"] - c["start_s"], c["start_s"]) for c in clips)
    rec_env = envelope(file_samples(Path(main)))
    same = None
    for r in refs:
        ref_env = envelope(file_samples(Path(r["path"])))
        pieces = match_pieces(ref_env, rec_env)
        chain = anchors(pieces)
        if not is_same_recording(pieces, chain):
            continue
        same = {"path": r["path"], "pieces": len(pieces), "anchors": len(chain), "speed": speed(ref_env, rec_env, chain),
                "kept": kept_time(chain, ranges)}
        if words and r.get("words") is not None:
            same["words"] = confirmed_by_sound(word_differences(ours["words"], r["words"]), chain, ranges)
        covers = same["kept"]["ref_covers"]
        ours_from, ours_to = ranges[0][0], ranges[-1][1]
        if covers and covers[1] > ours_to + 5:
            notes.append(f"The reference goes on {covers[1] - ours_to:.0f} s further into the recording "
                         f"(to {clock(covers[1])}) than our cut, which stops at {clock(ours_to)}: is a camera "
                         f"file for the end missing from 1-raw/?")
        if covers and covers[0] < ours_from - 5:
            notes.append(f"The reference starts {ours_from - covers[0]:.0f} s earlier in the recording than our cut.")
        break
    if same is None:
        notes.append("No reference is cut from this recording, so only style and pace are compared.")

    text = write_report(out, kind, xml.stem, flat(ours), rows, refs, same, notes)
    result = {"kind": kind, "timeline": str(xml), "ours": {k: v for k, v in ours.items() if k != "words"},
              "references": [{k: v for k, v in r.items() if k != "words"} for r in refs],
              "rows": rows, "same_recording": same, "notes": notes}
    write_json(cache / f"{xml.stem}-vs-{kind}.json", result)
    return {"text": text, **result}


def main(argv: list[str]) -> int:
    utf8_stdout()
    parser = argparse.ArgumentParser(prog="python -m pipeline.compare")
    parser.add_argument("video")
    parser.add_argument("timeline", help="the timeline we wrote (.xml)")
    parser.add_argument("references", help="the reference folder from config.json")
    parser.add_argument("--kind", choices=["first-cut", "final"], required=True)
    parser.add_argument("--out", help="where to write the review (default: out/<timeline>-reference-review.md)")
    parser.add_argument("--language", default="ar")
    parser.add_argument("--model")
    parser.add_argument("--no-words", action="store_true", help="skip transcribing: no pace or content comparison")
    args = parser.parse_args(argv)
    video, xml = Path(args.video), Path(args.timeline)
    if not xml.is_file():
        print(f"cannot find the timeline {xml}")
        return 1
    references = reference_videos(Path(args.references))
    if not references:
        print(f"no reference video in {args.references}: run /shareh-setup")
        return 1
    out = Path(args.out) if args.out else video / "out" / f"{xml.stem}-reference-review.md"
    try:
        result = compare(video, xml, references, args.kind, out, args.language, args.model, not args.no_words)
    except (ValueError, OSError) as error:
        print(f"cannot compare: {error}")
        return 1
    print(result["text"])
    print(f"written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
