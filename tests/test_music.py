"""The music bed: where he speaks, how loud, and a bed laid under the timeline at the house level."""

import subprocess
import xml.etree.ElementTree as ET

import numpy as np
import pytest

from pipeline import music
from pipeline.sequence import write_sequence

HOP = music.HOP_S


def speech_and_pauses():
    """2 s of speech, 1.5 s quiet, 2 s of speech with short gaps between words."""
    rate = music.RATE
    rng = np.random.default_rng(0)
    out = rng.normal(0, 0.001, int(5.5 * rate)).astype(np.float32)
    t = np.arange(int(2 * rate)) / rate
    out[:len(t)] += 0.2 * np.sin(2 * np.pi * 180 * t)
    words = 0.2 * np.sin(2 * np.pi * 180 * t)
    words[(t % 0.5) > 0.4] = 0                                     # 0.1 s gaps between words
    out[int(3.5 * rate):int(3.5 * rate) + len(words)] += words
    return out


def test_speech_is_found_with_the_gaps_between_words_closed():
    mask = music.speech_mask(music.rms_db(speech_and_pauses()))
    at = lambda s: mask[int(s / HOP)]
    assert at(1.0) and not at(2.7) and at(4.45)                    # 4.45 s sits in a gap between words


def test_the_bed_sits_under_the_voice_and_comes_up_only_in_long_pauses():
    mask = music.speech_mask(music.rms_db(speech_and_pauses()))
    flat = music.bed_gain(mask, 12.0)
    assert np.allclose(flat, -12.0)
    lifted = music.bed_gain(mask, 12.0, lift_db=6.0)
    at = lambda s: lifted[int(s / HOP)]
    assert abs(at(1.0) + 12) < 0.1                                 # under the voice while he speaks
    assert at(3.2) > -7.5                                          # up in the 1.5 s pause
    assert abs(at(3.6) + 12) < 0.6                                 # already down when he starts again


def test_a_bed_is_laid_under_the_timeline_at_its_level(tmp_path):
    voice = tmp_path / "cam.wav"
    music.write_wav(voice, np.repeat(speech_and_pauses()[:, None], 2, axis=1))
    tune = tmp_path / "tune.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=330:d=2", "-ac", "2", str(tune)],
                   check=True)                                       # shorter than the timeline: it loops
    xml = tmp_path / "round.xml"
    write_sequence(xml, "R", 25.0, 320, 180, video=[],
                   audio=[{"path": str(voice), "start_s": 0.0, "end_s": 5.5, "source_in_s": 0.0, "channels": 1,
                           "media_s": 5.5}])
    result = music.lay_bed(xml, tune, xml, under_db=12.0)
    assert abs(result["bed_db"] - (result["voice_db"] - 12)) < 0.01
    bed = music._decode(result["bed"], channels=2)
    assert abs(len(bed) / music.RATE - 5.5) < 0.05
    middle = 10 * np.log10(np.mean(bed[int(1.6 * music.RATE):int(2.4 * music.RATE)] ** 2))   # between the fades
    assert abs(middle - result["bed_db"]) < 1.5                    # looped, at the level asked for
    assert np.abs(bed[:100]).max() < 0.01                          # faded in
    clips = [c for c in ET.parse(xml).getroot().iter("clipitem") if "bed" in (c.findtext("name") or "")]
    assert len(clips) == 1 and (clips[0].findtext("start"), clips[0].findtext("end")) == ("0", "138")


def test_the_bed_defaults_to_18_db_under_the_voice_as_in_the_finished_lessons():
    # In all six finished lessons the level in his breaths sits 18-20 dB under his speech.
    import inspect
    assert music.UNDER_DB == 18.0
    assert inspect.signature(music.make_bed).parameters["under_db"].default == 18.0
    assert inspect.signature(music.lay_bed).parameters["under_db"].default == 18.0
    rate = music.RATE
    t = np.arange(10 * rate) / rate
    voice = np.random.default_rng(1).normal(0, 0.001, len(t)).astype(np.float32)
    voice[rate:9 * rate] += (0.2 * np.sin(2 * np.pi * 180 * t[rate:9 * rate])).astype(np.float32)
    tune = np.repeat((0.5 * np.sin(2 * np.pi * 330 * t))[:, None], 2, axis=1).astype(np.float32)
    bed, info = music.make_bed(voice, tune)
    middle = slice(2 * rate, 6 * rate)                                         # he speaks; the bed's ends are faded
    level = lambda x: 10 * np.log10(np.mean(x.astype(np.float64) ** 2))
    assert abs(level(voice[middle]) - level(bed[middle, 0]) - 18.0) < 0.5
    assert info["voice_db"] - info["bed_db"] == pytest.approx(18.0, abs=0.11)
