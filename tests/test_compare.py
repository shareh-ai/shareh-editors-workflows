import json
from pathlib import Path

import numpy as np
import pytest

from pipeline import compare
from pipeline.compare import (anchors, compare_measures, coverage, is_same_recording, kept_time, match_pieces,
                              normalise, picture_changes, sound_measures, speed, timeline_sound, word_differences)
from pipeline.firstcut import envelope

RATE = 16000


def speech(seconds: float, seed: int) -> np.ndarray:
    """Something with the rhythm of speech: bursts of noise of varying loudness with gaps between."""
    rng = np.random.default_rng(seed)
    out = rng.normal(0, 0.001, int(seconds * RATE)).astype(np.float32)
    at = 0.2
    while at < seconds - 0.5:
        length = rng.uniform(0.1, 0.35)
        n = int(length * RATE)
        i = int(at * RATE)
        out[i:i + n] += rng.normal(0, rng.uniform(0.05, 0.4), n).astype(np.float32)
        at += length + (rng.uniform(0.4, 0.8) if rng.random() < 0.15 else rng.uniform(0.03, 0.12))
    return out


def piece(samples, a, b):
    return samples[int(a * RATE):int(b * RATE)]


# ------------------------------------------------------------------ measures

def test_pauses_are_measured_from_the_sound_and_the_silence_at_the_ends_is_not_a_pause():
    burst = np.random.default_rng(1).normal(0, 0.3, RATE).astype(np.float32)
    hush = np.zeros(int(0.3 * RATE), np.float32) + 0.0005
    long = np.zeros(int(0.6 * RATE), np.float32) + 0.0005
    lead = np.zeros(2 * RATE, np.float32) + 0.0005
    samples = np.concatenate([lead, burst, hush, burst, long, burst, hush, burst, lead])
    m = sound_measures(samples)
    assert len(m["pauses"]) == 3
    assert m["longest_pause_s"] == pytest.approx(0.6, abs=0.02)
    assert m["median_pause_s"] == pytest.approx(0.3, abs=0.02)
    assert m["long_pauses_per_minute"] == pytest.approx(60 / m["duration_s"], abs=0.1)
    assert m["silence_share"] == pytest.approx((4 + 1.2) / m["duration_s"], abs=0.01)


def test_each_file_is_measured_against_its_own_noise_floor():
    samples = speech(30, 3)
    quiet = sound_measures(samples)
    noisy = sound_measures(samples * 0.5 + np.random.default_rng(9).normal(0, 0.004, len(samples)).astype(np.float32))
    assert noisy["silence_share"] == pytest.approx(quiet["silence_share"], abs=0.05)
    assert noisy["median_pause_s"] == pytest.approx(quiet["median_pause_s"], abs=0.03)


def test_picture_changes_count_camera_switches_and_placed_pictures_but_not_a_cut_inside_one_camera():
    timeline = {"duration_s": 20.0, "tracks": [
        {"id": "V1", "kind": "video", "clips": [
            {"start_s": 0, "end_s": 4, "source_path": "a"}, {"start_s": 4, "end_s": 8, "source_path": "a"},
            {"start_s": 8, "end_s": 15, "source_path": "b"}, {"start_s": 15, "end_s": 20, "source_path": "a"}]},
        {"id": "V2", "kind": "video", "clips": [{"start_s": 10, "end_s": 12, "source_path": "board.png"}]},
        {"id": "A1", "kind": "audio", "clips": []}]}
    assert picture_changes(timeline) == [8, 10, 12, 15]


def test_the_dialogue_is_put_together_from_the_first_sound_track():
    sources = {"rec.wav": np.arange(10 * RATE, dtype=np.float32), "cam.mp4": np.full(10 * RATE, -1, np.float32)}
    timeline = {"duration_s": 3.0, "tracks": [
        {"id": "A1", "kind": "audio", "clips": [
            {"start_s": 0.0, "end_s": 1.0, "source_path": "rec.wav", "source_in_s": 5.0},
            {"start_s": 1.0, "end_s": 3.0, "source_path": "rec.wav", "source_in_s": 2.0}]},
        {"id": "A2", "kind": "audio", "clips": [
            {"start_s": 0.0, "end_s": 3.0, "source_path": "cam.mp4", "source_in_s": 0.0}]}]}
    out = timeline_sound(timeline, read=lambda p: sources[p.name])
    assert len(out) == 3 * RATE
    assert out[0] == 5 * RATE and out[RATE] == 2 * RATE and out[-1] == 4 * RATE - 1


def test_a_measure_far_from_the_reference_is_flagged_and_explained():
    ours = {"silence_share": 0.30, "median_pause_s": 0.15, "pause_90th_s": 0.3, "long_pauses_per_minute": 4.0,
            "pauses_per_minute": 50, "picture_changes_per_minute": 6.0, "median_shot_s": 8.0,
            "integrated_lufs": -16.0, "words_per_minute": None}
    refs = [dict(ours, silence_share=0.15, long_pauses_per_minute=0.5, words_per_minute=150),
            dict(ours, silence_share=0.17, long_pauses_per_minute=0.7, words_per_minute=160)]
    rows = {r["key"]: r for r in compare_measures(ours, refs)}
    assert rows["silence_share"]["differs"] and "more of ours is silence" in rows["silence_share"]["note"]
    assert rows["silence_share"]["reference"] == "16% (15% to 17%)"
    assert rows["long_pauses_per_minute"]["differs"]
    assert not rows["median_pause_s"]["differs"] and not rows["integrated_lufs"]["differs"]
    assert rows["words_per_minute"]["ours"] == "-" and not rows["words_per_minute"]["differs"]


# ------------------------------------------------------------------ the same recording

@pytest.fixture(scope="module")
def recording():
    return speech(120, 7)


def test_a_cut_of_the_same_recording_is_found_and_another_recording_is_not(recording):
    cut = np.concatenate([piece(recording, 5, 40), piece(recording, 52, 90), piece(recording, 100, 118)])
    rec_env = envelope(recording)
    pieces = match_pieces(envelope(cut), rec_env)
    chain = anchors(pieces)
    assert is_same_recording(pieces, chain)
    for ref_s, rec_s, _ in chain:
        expected = ref_s + 5 if ref_s < 33 else ref_s + 17 if 37 < ref_s < 69 else ref_s + 27 if ref_s > 75 else None
        if expected is not None:
            assert rec_s == pytest.approx(expected, abs=0.05)

    other = speech(90, 8)
    pieces = match_pieces(envelope(other), rec_env)
    assert not is_same_recording(pieces, anchors(pieces))


def test_kept_time_tells_pacing_from_content(recording):
    # ours keeps 5..40 and 52..90 of the recording; the reference keeps 5..40, then 45..50 we cut, then 52..90
    ranges = [(5.0, 40.0, 0.0), (52.0, 90.0, 35.0)]
    chain = ([(t - 5.0, t, 1.0) for t in np.arange(5.0, 40.01, 0.5)]
             + [(35.0 + t - 45.0, t, 1.0) for t in np.arange(45.0, 50.01, 0.5)]
             + [(40.0 + t - 52.0, t, 1.0) for t in np.arange(52.0, 90.01, 0.5)])
    kept = kept_time(chain, ranges)
    assert kept["ours_s"] == pytest.approx(kept["theirs_s"], abs=0.01)
    assert len(kept["differences"]) == 1
    d = kept["differences"][0]
    assert d["theirs_s"] > d["ours_s"] + 4
    assert d["ref_from_s"] == pytest.approx(35.0) and d["our_at_s"] == pytest.approx(35.0)
    assert coverage(ranges, 30, 60) == pytest.approx(18.0)


def test_the_speed_of_a_reference_is_measured(recording):
    rec_env = envelope(recording)
    same = envelope(piece(recording, 10, 60))
    assert speed(same, rec_env, anchors(match_pieces(same, rec_env))) == pytest.approx(1.0, abs=0.011)
    fast = piece(recording, 10, 60)
    idx = np.arange(0, len(fast), 1.06).astype(int)
    faster = envelope(fast[idx])
    chain = [(round(t / 1.06, 2), t + 10, 1.0) for t in np.arange(1, 45, 0.5)]
    assert speed(faster, rec_env, chain) == pytest.approx(1.06, abs=0.011)


# ------------------------------------------------------------------ what is said

def test_arabic_words_written_two_ways_count_as_the_same():
    assert normalise("الأرضِيَّة،") == normalise("الارضيه")
    assert normalise("إلى") == normalise("الي")


def words(text: str, start: float) -> list[dict]:
    return [{"word": w, "start_s": start + i * 0.5, "end_s": start + i * 0.5 + 0.4} for i, w in enumerate(text.split())]


def test_a_passage_only_one_cut_says_is_reported_with_its_time():
    common_a = "الأرض مكونة من طبقات كثيرة جدا"
    extra = "دي بقى اللي شايلة المحيطات يعني تحت المياه"
    common_b = "والصفائح بتتحرك فوق طبقة لينة"
    ours = words(common_a, 0) + words(extra, 10) + words(common_b, 20)
    theirs = words(common_a, 0) + words(common_b, 8)
    found = word_differences(ours, theirs)
    assert len(found) == 1
    assert found[0]["only_in"] == "ours" and found[0]["our_at_s"] == 10.0 and found[0]["ref_at_s"] == 8.0
    assert found[0]["text"].startswith("دي بقى")
    assert word_differences(theirs, ours)[0]["only_in"] == "reference"
    assert word_differences(ours, ours) == []


# ------------------------------------------------------------------ the whole review

def test_the_review_of_a_first_cut_against_a_reference_from_the_same_recording(tmp_path, monkeypatch, recording):
    video = tmp_path / "v"
    (video / "out").mkdir(parents=True)
    xml = video / "out" / "first-cut.xml"
    xml.write_text("<xmeml/>", encoding="utf-8")
    timeline = {"duration_s": 73.0, "tracks": [
        {"id": "V1", "kind": "video", "clips": [
            {"start_s": 0.0, "end_s": 35.0, "source_path": "cam a", "source_in_s": 5.0},
            {"start_s": 35.0, "end_s": 73.0, "source_path": "cam b", "source_in_s": 52.0}]},
        {"id": "A1", "kind": "audio", "clips": [
            {"start_s": 0.0, "end_s": 35.0, "source_path": "rec.wav", "source_in_s": 5.0},
            {"start_s": 35.0, "end_s": 73.0, "source_path": "rec.wav", "source_in_s": 52.0}]}]}
    monkeypatch.setattr(compare, "read_timeline", lambda path: timeline)
    reference = tmp_path / "refs" / "team cut.mp4"
    reference.parent.mkdir()
    reference.write_bytes(b"x")
    team = np.concatenate([piece(recording, 5, 40), piece(recording, 45, 50), piece(recording, 52, 90)])
    sounds = {"rec.wav": recording, "team cut.mp4": team}
    monkeypatch.setattr(compare, "file_samples", lambda p: sounds[Path(p).name])
    monkeypatch.setattr(compare, "loudness", lambda s: {"integrated_lufs": -20.0, "range_lu": 5.0})
    monkeypatch.setattr(compare, "file_picture_changes", lambda p: [30.0, 60.0])
    monkeypatch.setattr(compare, "file_jump_cuts", lambda p: [float(t) for t in range(3, 80, 3)])
    monkeypatch.setattr(compare, "hear", lambda samples, language, model=None: [])

    out = tmp_path / "review.md"
    result = compare.compare(video, xml, [reference], "first-cut", out, words=True)
    text = out.read_text(encoding="utf-8")
    assert "## Where we differ in style and pace" in text
    assert "## Same recording: team cut.mp4" in text
    assert "| Joins per minute" in text and "Silence after the last word" in text
    assert "they keep" in text and "reference 00:3" in text
    assert result["same_recording"]["kept"]["differences"]
    saved = json.loads((video / ".work" / "compare" / "first-cut-vs-first-cut.json").read_text(encoding="utf-8"))
    assert saved["kind"] == "first-cut"
    # measured once: the second review reads the reference from the cache
    monkeypatch.setattr(compare, "file_picture_changes", lambda p: pytest.fail("measured again"))
    monkeypatch.setattr(compare, "file_jump_cuts", lambda p: pytest.fail("measured again"))
    compare.compare(video, xml, [reference], "first-cut", out, words=False)


def test_the_command_refuses_an_empty_reference_folder(tmp_path, capsys):
    xml = tmp_path / "t.xml"
    xml.write_text("<xmeml/>", encoding="utf-8")
    (tmp_path / "refs").mkdir()
    assert compare.main([str(tmp_path), str(xml), str(tmp_path / "refs"), "--kind", "final"]) == 1
    assert "no reference video" in capsys.readouterr().out


def test_a_transcript_difference_the_sound_contradicts_is_dropped():
    from pipeline.compare import confirmed_by_sound

    ranges = [(10.0, 40.0, 0.0)]                                   # ours keeps 10..40 of the recording
    chain = [(t - 10.0, t, 1.0) for t in np.arange(10.0, 30.01, 0.5)] + [(25.0, 60.0, 1.0), (25.5, 60.5, 1.0),
                                                                          (26.0, 61.0, 1.0), (26.5, 61.5, 1.0)]
    found = [
        {"only_in": "ours", "our_at_s": 5.0, "our_to_s": 9.0},       # the reference's sound is there: both have it
        {"only_in": "ours", "our_at_s": 22.0, "our_to_s": 28.0},     # nothing of the reference matched: only ours
        {"only_in": "reference", "ref_at_s": 2.0, "ref_to_s": 6.0},  # we keep that sound: both have it
        {"only_in": "reference", "ref_at_s": 25.0, "ref_to_s": 26.5},  # recording 60..61.5, which we cut
    ]
    kept = confirmed_by_sound(found, chain, ranges)
    assert [(d["only_in"], d.get("our_at_s", d.get("ref_at_s"))) for d in kept] == [("ours", 22.0), ("reference", 25.0)]


def test_loudness_and_pace_are_judged_against_the_references_range_not_one_of_them():
    # The six finished lessons sit 8.5 LU apart (-18.8 to -10.3 LUFS) and change picture 7.6 to 15.5 times
    # a minute: anywhere in that range is within style, even when only one reference is given.
    base = {"silence_share": 0.15, "median_pause_s": 0.15, "pause_90th_s": 0.3, "long_pauses_per_minute": 0.5,
            "pauses_per_minute": 20, "picture_changes_per_minute": 13.0, "median_shot_s": 3.0,
            "integrated_lufs": -18.7, "words_per_minute": None}
    one_ref = [dict(base)]
    rows = {r["key"]: r for r in compare_measures(dict(base, integrated_lufs=-11.0, picture_changes_per_minute=8.0,
                                                       median_shot_s=3.8), one_ref)}
    assert not rows["integrated_lufs"]["differs"]                     # 7.7 LU from the one reference, inside the house range
    assert not rows["picture_changes_per_minute"]["differs"]           # 8/min: as slow as V02
    assert not rows["median_shot_s"]["differs"]
    assert "-18.8 LUFS to -10.3 LUFS" in rows["integrated_lufs"]["reference"]
    rows = {r["key"]: r for r in compare_measures(dict(base, integrated_lufs=-24.0, picture_changes_per_minute=20.0), one_ref)}
    assert rows["integrated_lufs"]["differs"] and rows["integrated_lufs"]["note"].startswith("ours is lower")
    assert rows["picture_changes_per_minute"]["differs"] and "more often" in rows["picture_changes_per_minute"]["note"]
    refs = [dict(base, pauses_per_minute=12), dict(base, pauses_per_minute=30)]
    rows = {r["key"]: r for r in compare_measures(dict(base, pauses_per_minute=28), refs)}
    assert not rows["pauses_per_minute"]["differs"]                    # inside the references' range, far from neither
    rows = {r["key"]: r for r in compare_measures(dict(base, pauses_per_minute=40), refs)}
    assert rows["pauses_per_minute"]["differs"]


# ------------------------------------------------------------------ a first cut

def test_the_joins_of_a_one_camera_cut_are_counted_from_the_timeline():
    timeline = {"duration_s": 9.0, "tracks": [{"id": "V1", "kind": "video", "clips": [
        {"start_s": 0.0, "end_s": 3.0, "source_path": "a", "source_in_s": 10.0},
        {"start_s": 3.0, "end_s": 5.0, "source_path": "a", "source_in_s": 13.0},     # continues: no join
        {"start_s": 5.0, "end_s": 7.0, "source_path": "a", "source_in_s": 20.0},     # a jump
        {"start_s": 7.0, "end_s": 9.0, "source_path": "b", "source_in_s": 22.0}]}]}  # another camera
    assert compare.timeline_joins(timeline) == 2


def test_a_jump_cut_stands_out_from_the_frames_around_it_but_steady_motion_does_not():
    differences = np.full(200, 0.5)
    differences[60] = 4.0                                    # a jump cut between frames 60 and 61
    differences[120:140] = 3.0                               # a long gesture: every frame differs as much
    assert compare.jump_cuts(differences) == [61 / 25]


def test_a_first_cut_is_judged_against_the_team_first_cuts_not_the_finished_videos():
    base = {"silence_share": 0.24, "median_pause_s": 0.14, "pause_90th_s": 0.25, "long_pauses_per_minute": 1.0,
            "pauses_per_minute": 55, "picture_changes_per_minute": 0.0, "median_shot_s": 300.0,
            "integrated_lufs": -12.0, "words_per_minute": 190, "joins_per_minute": 21.0, "lead_in_s": 0.03,
            "tail_s": 0.7}
    refs = [dict(base), dict(base, joins_per_minute=24.0, tail_s=1.0)]
    # Four cameras alternating, 18 changes a minute: within the finished videos' 7.6-15.5 range is not
    # the question for a first cut; the team's first cuts never change camera.
    rows = {r["key"]: r for r in compare_measures(dict(base, picture_changes_per_minute=18.0, median_shot_s=2.9),
                                                  refs, "first-cut")}
    assert rows["picture_changes_per_minute"]["differs"]
    # The editor asked for every camera in the first cut, so it is held to the finished videos' 7.6-15.5.
    assert "finished videos" in rows["picture_changes_per_minute"]["reference"]
    rows_in = {r["key"]: r for r in compare_measures(dict(base, picture_changes_per_minute=9.0), refs, "first-cut")}
    assert not rows_in["picture_changes_per_minute"]["differs"]
    assert "median_shot_s" not in rows
    rows = {r["key"]: r for r in compare_measures(dict(base, joins_per_minute=10.0, tail_s=0.05), refs, "first-cut")}
    assert rows["joins_per_minute"]["differs"] and "cut less often" in rows["joins_per_minute"]["note"]
    assert rows["tail_s"]["differs"] and "stops sooner" in rows["tail_s"]["note"]
    assert not rows["lead_in_s"]["differs"]
    assert "joins_per_minute" not in {r["key"] for r in compare_measures(base, refs)}     # not for a final


def test_the_silence_before_the_first_word_and_after_the_last_is_measured():
    samples = np.concatenate([np.zeros(int(0.5 * RATE), np.float32), speech(10, 3)[int(0.3 * RATE):int(9 * RATE)],
                              np.zeros(int(1.2 * RATE), np.float32)])
    m = sound_measures(samples)
    assert m["lead_in_s"] == pytest.approx(0.5, abs=0.12)
    assert m["tail_s"] == pytest.approx(1.2, abs=0.25)
