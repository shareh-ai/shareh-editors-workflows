"""The music bed: a track from the library laid under the whole timeline, at the house level under the voice.

In the team's six finished lessons something runs under the voice all the way through, 18-20 dB under his
speech (measured in his breaths; see the shareh-house-style skill, "Sound"). It fits a quiet music bed that
changes per episode, though it was not confirmed as music. So the default here is a bed 18 dB under the
voice: well under it, never competing with it. Laying it by hand
means looping or trimming the track to the video's length, fading its ends, and finding the level by ear.
This does that once, by measurement: it renders the timeline's voice track, finds where he speaks and how
loud, and writes a bed the length of the timeline whose level sits `--under` dB below the voice while he
speaks. With `--lift`, it comes up that many dB in his longer pauses and goes back down when he speaks
again (a duck, eased so it never pumps between words). The bed goes into the timeline on its own audio
track, as one plain clip, so the editor can still change its level or move it.

    python -m pipeline.music <timeline.xml> <music file> [--under 18] [--lift 0] [--out other.xml]

The bed file is written next to the timeline, in `music/`. Without --out, the timeline is updated in place.

Ducking a bed under the speech and measuring the voice before mixing follow the sound passes in
kajisho5/ffmpeg-skill (audio.py, MIT) and Barty-Bart/motion-graphics (sound-effects, MIT): voice over
effects over music. Their 8 to 12 dB is louder than this team's finished videos; the default follows the
team. Written here in numpy, with the level read from this timeline's own voice.
"""

import argparse
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

from pipeline.job import utf8_stdout
from pipeline.preview import _clips
from pipeline.xmeml import HEADER, _fps, _load, _NewTracks, _place, decode_pathurl, probe_duration

RATE = 48000
HOP_S = 0.02
FADE_IN_S, FADE_OUT_S = 1.5, 3.0
UNDER_DB = 18.0      # the house level: 18-20 dB under his speech in all six finished lessons


# ------------------------------------------------------------------ measuring the voice

def rms_db(samples: np.ndarray, rate: int = RATE, hop_s: float = HOP_S) -> np.ndarray:
    """Short-term level in dB, one value per hop."""
    hop = max(1, int(rate * hop_s))
    n = len(samples) // hop
    if n == 0:
        return np.full(1, -120.0)
    frames = samples[:n * hop].reshape(n, hop)
    return 10 * np.log10((frames ** 2).mean(axis=1) + 1e-12)


def speech_mask(db: np.ndarray, hop_s: float = HOP_S, gap_s: float = 0.35, shortest_s: float = 0.1) -> np.ndarray:
    """True where he speaks: well above the quiet between sentences, with gaps between words closed."""
    floor = np.percentile(db, 10)
    loud = db > max(floor + 12.0, -55.0)
    out = loud.copy()
    gap, shortest = round(gap_s / hop_s), round(shortest_s / hop_s)
    start = None
    for i, on in enumerate(np.append(loud, True)):         # close short gaps between words
        if not on and start is None:
            start = i
        elif on and start is not None:
            if 0 < start and i - start <= gap and i < len(loud):
                out[start:i] = True
            start = None
    start = None
    for i, on in enumerate(np.append(out, False)):          # drop clicks too short to be speech
        if on and start is None:
            start = i
        elif not on and start is not None:
            if i - start < shortest:
                out[start:i] = False
            start = None
    return out


def voice_level_db(db: np.ndarray, mask: np.ndarray) -> float:
    """The voice's level while he speaks: the power mean of the speech hops."""
    if not mask.any():
        raise ValueError("no speech found on the voice track")
    return float(10 * np.log10(np.mean(10 ** (db[mask] / 10))))


def bed_gain(mask: np.ndarray, under_db: float, lift_db: float = 0.0, hop_s: float = HOP_S,
             down_s: float = 0.15, up_s: float = 0.6, pause_s: float = 0.8) -> np.ndarray:
    """The bed's level per hop, in dB relative to the voice: -under while he speaks; -under + lift in
    pauses longer than pause_s. Goes down quickly before he speaks again and comes up slowly."""
    target = np.full(len(mask), -under_db, np.float64)
    if lift_db:
        quiet = ~mask
        start = None
        for i, q in enumerate(np.append(quiet, False)):
            if q and start is None:
                start = i
            elif not q and start is not None:
                if (i - start) * hop_s >= pause_s:
                    target[start:i] += lift_db
                start = None
        lead = round(down_s / hop_s)                        # be down by the time he starts
        down = target.copy()
        for k in range(1, lead + 1):
            down[:-k] = np.minimum(down[:-k], target[k:])
        target = down
    out = np.empty_like(target)
    level = target[0]
    up = 1 - np.exp(-hop_s / max(up_s / 3, 1e-6))
    fall = 1 - np.exp(-hop_s / max(down_s / 3, 1e-6))
    for i, want in enumerate(target):
        level += (want - level) * (up if want > level else fall)
        out[i] = level
    return out


# ------------------------------------------------------------------ reading and writing sound

def _decode(path: str, start: float | None = None, length: float | None = None, channels: int = 1,
            loop: bool = False) -> np.ndarray:
    args = ["ffmpeg", "-v", "error"]
    if loop:
        args += ["-stream_loop", "-1"]
    if start is not None:
        args += ["-ss", f"{start:.3f}"]
    args += ["-i", str(path)]
    if length is not None:
        args += ["-t", f"{length:.3f}"]
    args += ["-vn", "-ac", str(channels), "-ar", str(RATE), "-f", "f32le", "-"]
    done = subprocess.run(args, capture_output=True)
    if done.returncode != 0:
        raise ValueError(done.stderr.decode("utf-8", "replace").strip()[-300:] or f"cannot read {path}")
    data = np.frombuffer(done.stdout, np.float32)
    return data.reshape(-1, channels) if channels > 1 else data


def timeline_voice(xml_path: Path) -> tuple[np.ndarray, float]:
    """The timeline's voice track (its first audio track) as mono samples, and the timeline's length."""
    _tree, sequence = _load(Path(xml_path))
    fps = _fps(sequence)
    total = int(float(sequence.findtext("duration") or 0)) / fps
    paths = {f.get("id"): decode_pathurl(f.findtext("pathurl")) for f in sequence.iter("file") if f.findtext("pathurl")}
    tracks = sequence.find("media/audio")
    if tracks is None or total <= 0:
        raise ValueError("the timeline has no sound")
    voice = None
    for track in tracks.findall("track"):
        clips = list(_clips(track, paths, fps, 0.0, total))
        if clips:
            voice = clips
            break
    if not voice:
        raise ValueError("the timeline has no voice track")
    out = np.zeros(int(total * RATE) + 1, np.float32)
    for start, end, first, path in voice:
        piece = _decode(path, first, end - start)
        at = int(start * RATE)
        piece = piece[:max(0, len(out) - at)]
        out[at:at + len(piece)] += piece
    return out, total


def write_wav(path: Path, stereo: np.ndarray) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    done = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", "-",
                           "-c:a", "pcm_s16le", str(path)],
                          input=np.clip(stereo, -1, 1).astype(np.float32).tobytes(), capture_output=True)
    if done.returncode != 0:
        raise ValueError(done.stderr.decode("utf-8", "replace").strip()[-300:] or "cannot write the bed")
    return path


def make_bed(voice: np.ndarray, music: np.ndarray, under_db: float = UNDER_DB, lift_db: float = 0.0) -> tuple[np.ndarray, dict]:
    """The bed: music (stereo, already the timeline's length) at its level under this voice, ends faded."""
    db = rms_db(voice)
    mask = speech_mask(db)
    voice_db = voice_level_db(db, mask)
    music_db = float(10 * np.log10(np.mean(music.astype(np.float64) ** 2) + 1e-12))
    curve = bed_gain(mask, under_db, lift_db)                     # dB relative to the voice
    hop = int(RATE * HOP_S)
    per_sample = np.repeat(curve, hop)
    if len(per_sample) < len(music):
        per_sample = np.append(per_sample, np.full(len(music) - len(per_sample), per_sample[-1] if len(per_sample) else -under_db))
    gain = 10 ** ((voice_db - music_db + per_sample[:len(music)]) / 20)
    fade = np.ones(len(music))
    n_in, n_out = min(len(music), int(FADE_IN_S * RATE)), min(len(music), int(FADE_OUT_S * RATE))
    fade[:n_in] = np.linspace(0, 1, n_in)
    fade[len(music) - n_out:] = np.minimum(fade[len(music) - n_out:], np.linspace(1, 0, n_out))
    bed = music * (gain * fade)[:, None]
    peak = float(np.abs(bed).max()) if len(bed) else 0.0
    if peak > 0.89:                                               # keep it under -1 dBFS
        bed *= 0.89 / peak
    return bed, {"voice_db": round(voice_db, 1), "bed_db": round(voice_db - under_db, 1),
                 "speech_share": round(float(mask.mean()), 2)}


def add_to_timeline(xml_in: Path, bed: Path, xml_out: Path, length_s: float) -> None:
    """The bed as one clip from the start, on a new audio track at the bottom, level as written."""
    tree, sequence = _load(Path(xml_in))
    fps = _fps(sequence)
    files = {}
    for f in sequence.iter("file"):
        if f.get("id") and f.findtext("pathurl"):
            files[decode_pathurl(f.findtext("pathurl")).replace("\\", "/").lower()] = f.get("id")
    step = {"path": str(bed), "start_s": 0.0, "end_s": length_s, "params": {"gain_db": 0}}
    _place(sequence, _NewTracks(sequence, "audio"), "audio", step, fps, probe_duration, files, [0])
    Path(xml_out).write_text(HEADER + ET.tostring(tree.getroot(), encoding="unicode") + "\n", encoding="utf-8")


def lay_bed(xml_path: Path, music_path: Path, xml_out: Path, under_db: float = UNDER_DB, lift_db: float = 0.0) -> dict:
    voice, length = timeline_voice(xml_path)
    music = _decode(str(music_path), length=length, channels=2, loop=True)
    if len(music) < int(length * RATE):
        music = np.vstack([music, np.zeros((int(length * RATE) - len(music), 2), np.float32)])
    bed, info = make_bed(voice, music[:int(length * RATE)], under_db, lift_db)
    target = Path(xml_out).parent / "music" / f"{Path(xml_out).stem} - bed - {Path(music_path).stem}.wav"
    write_wav(target, bed)
    add_to_timeline(xml_path, target, xml_out, length)
    return {**info, "bed": str(target), "length_s": round(length, 2)}


def main(argv: list[str]) -> int:
    utf8_stdout()
    parser = argparse.ArgumentParser(prog="python -m pipeline.music")
    parser.add_argument("timeline", type=Path)
    parser.add_argument("music", type=Path)
    parser.add_argument("--under", type=float, default=UNDER_DB, help="dB below the voice while he speaks (default 18, the house level)")
    parser.add_argument("--lift", type=float, default=0.0, help="dB the bed comes up in his longer pauses (default 0)")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    if not 0 <= args.under <= 40 or not 0 <= args.lift <= args.under:
        print("--under must be 0 to 40 dB, and --lift no more than --under")
        return 2
    if not args.music.is_file():
        print(f"no music file at {args.music}")
        return 1
    try:
        result = lay_bed(args.timeline, args.music, args.out or args.timeline, args.under, args.lift)
    except (FileNotFoundError, ValueError) as error:
        print(f"cannot lay the music bed: {error}")
        return 1
    print(f"voice at {result['voice_db']} dB while he speaks ({result['speech_share']:.0%} of the time); "
          f"bed at {result['bed_db']} dB, {args.under:g} dB under it" + (f", up {args.lift:g} dB in his pauses" if args.lift else ""))
    print(f"bed written to {result['bed']}, {result['length_s']:.0f}s, on its own audio track in {args.out or args.timeline}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
