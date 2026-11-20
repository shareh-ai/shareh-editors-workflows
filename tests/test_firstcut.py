import numpy as np
import pytest

from pipeline.firstcut import (envelope, find_offset, find_pauses, first_cut_clips, keep_ranges,
                               plan_cameras)


def noise(seconds, seed):
    return np.random.default_rng(seed).random(int(seconds * 100)).astype(np.float32)   # an envelope: 100 per second


def test_envelope_is_one_value_per_hundredth_of_a_second():
    samples = np.concatenate([np.zeros(16000, dtype=np.float32), np.ones(16000, dtype=np.float32)])
    env = envelope(samples)
    assert len(env) == 200
    assert env[:100].max() == 0.0 and env[100:].min() == pytest.approx(1.0)


def test_find_offset_when_the_second_camera_started_earlier():
    sound = noise(120, seed=1)
    reference = sound[700:]            # camera A started 7.00 s after the sound began
    other = sound[200:]                # camera B started 2.00 s after: the same moment is 5 s later in B
    offset, confidence = find_offset(reference, other)
    assert offset == pytest.approx(5.0, abs=0.011)
    assert confidence > 20


def test_find_offset_when_the_second_camera_started_later():
    sound = noise(120, seed=2)
    offset, _ = find_offset(sound[200:], sound[900:])
    assert offset == pytest.approx(-7.0, abs=0.011)


def test_find_offset_of_unrelated_sound_has_low_confidence():
    _, related = find_offset(noise(60, 3), noise(60, 3)[150:])
    _, unrelated = find_offset(noise(60, 3), noise(60, 4))
    assert unrelated < 8 < related


def words(*spans):
    return [{"start_s": a, "end_s": b, "word": "w"} for a, b in spans]


def test_pauses_longer_than_the_limit_are_removed_keeping_a_breath_each_side():
    found = find_pauses(words((2.0, 2.5), (2.6, 3.0), (6.0, 6.5), (7.0, 7.4)), duration_s=7.6)
    assert found == [(0.0, 1.75), (3.25, 5.75)]        # the dead start, and the 3 s gap; 0.5 s gaps stay


def test_a_long_silent_ending_is_removed_too():
    assert find_pauses(words((0.2, 1.0)), duration_s=10.0) == [(1.25, 10.0)]


def test_limits_can_be_changed():
    spans = words((0.0, 1.0), (2.0, 3.0))
    assert find_pauses(spans, 3.0) == []
    assert find_pauses(spans, 3.0, min_gap_s=0.8, pad_s=0.1) == [(1.1, 1.9)]


def test_no_words_means_nothing_is_judged():
    assert find_pauses([], duration_s=50.0) == []


def test_keep_ranges_are_what_is_left_after_merging_the_removals():
    assert keep_ranges(100.0, [(40.0, 50.0), (0.0, 5.0), (45.0, 60.0), (95.0, 100.0)]) == [
        (5.0, 40.0), (60.0, 95.0)]
    assert keep_ranges(10.0, []) == [(0.0, 10.0)]


def test_tiny_leftovers_between_two_removals_are_dropped():
    assert keep_ranges(100.0, [(10.0, 20.0), (20.2, 30.0)]) == [(0.0, 10.0), (30.0, 100.0)]


def test_one_camera_gives_one_shot_per_kept_range():
    assert plan_cameras([(5.0, 40.0), (60.0, 95.0)], [10.0, 20.0, 70.0], cameras=1) == [
        (5.0, 40.0, 0), (60.0, 95.0, 0)]


def test_cameras_switch_at_sentence_starts_once_a_shot_is_long_enough():
    plan = plan_cameras([(0.0, 30.0)], [5.0, 8.0, 14.0, 29.0], cameras=2)
    assert plan == [(0.0, 8.0, 0), (8.0, 14.0, 1), (14.0, 30.0, 0)]      # no switch for a last second


def test_cameras_switch_at_every_cut_to_hide_the_jump():
    plan = plan_cameras([(0.0, 3.0), (10.0, 13.0), (20.0, 23.0)], [], cameras=2)
    assert [camera for _, _, camera in plan] == [0, 1, 0]


def test_a_shot_with_no_sentence_start_is_switched_at_the_limit():
    plan = plan_cameras([(0.0, 50.0)], [], cameras=3)
    assert plan == [(0.0, 20.0, 0), (20.0, 40.0, 1), (40.0, 50.0, 2)]


SOURCES = [
    {"path": "D:/raw/cam A.mp4", "offset_s": 0.0, "duration_s": 100.0, "size": (1920, 1080), "channels": 2},
    {"path": "D:/raw/cam B.mp4", "offset_s": 5.0, "duration_s": 60.0, "size": (1920, 1080), "channels": 2},
]


def test_clips_follow_the_plan_with_each_camera_at_its_own_time():
    video, audio, notes = first_cut_clips(SOURCES, [(10.0, 20.0, 0), (20.0, 30.0, 1), (40.0, 45.0, 0)])
    assert [(c["path"][-9:], c["start_s"], c["end_s"], c["source_in_s"]) for c in video] == [
        ("cam A.mp4", 0.0, 10.0, 10.0), ("cam B.mp4", 10.0, 20.0, 25.0), ("cam A.mp4", 20.0, 25.0, 40.0)]
    # Sound always comes from the first camera, one clip per uninterrupted stretch.
    assert [(c["path"][-9:], c["start_s"], c["end_s"], c["source_in_s"]) for c in audio] == [
        ("cam A.mp4", 0.0, 20.0, 10.0), ("cam A.mp4", 20.0, 25.0, 40.0)]
    assert notes == []


def test_a_camera_that_was_not_recording_then_falls_back_to_the_first_camera():
    video, _, notes = first_cut_clips(SOURCES, [(50.0, 70.0, 1)])        # cam B ends at its own 60 s = 55 s
    assert video[0]["path"].endswith("cam A.mp4") and video[0]["source_in_s"] == 50.0
    assert notes == ["cam B.mp4 was not recording from 00:50 to 01:10; used cam A.mp4"]
