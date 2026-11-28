import numpy as np
import pytest

from pipeline.firstcut import (envelope, find_offset, find_pauses, find_silences, first_cut_clips, hold_end,
                               keep_ranges, loudness_on_camera_clock, main_camera, name_angle, plan_angles,
                               plan_cameras, quiet_level, quiet_runs, sound_clips, tighten, unheard_sound,
                               words_on_camera)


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


def test_the_first_cut_shows_one_camera_throughout_as_the_teams_do():
    # Ten of ten team first cuts: the centred medium shot from the first frame to the last.
    assert plan_cameras([(5.0, 40.0), (60.0, 95.0), (96.0, 97.0)], main=2) == [
        (5.0, 40.0, 2), (60.0, 95.0, 2), (96.0, 97.0, 2)]


def test_the_main_camera_is_the_one_named_else_the_best_centred_shot_else_the_first():
    sources = [{"path": "D:/raw/C0421.mp4", "angle": "window", "angle_score": 0.85},
               {"path": "D:/raw/C0421_1.mp4", "angle": "wide", "angle_score": 0.87},
               {"path": "D:/raw/C0421_2.mp4", "angle": "centre", "angle_score": 0.94},
               {"path": "D:/raw/C0421_3.mp4", "angle": "centre", "angle_score": 0.6}]
    assert main_camera(sources) == 2
    assert main_camera(sources, "c0421_3.mp4") == 3 and main_camera(sources, "C0421") == 0
    assert main_camera([{"path": "a.mp4"}, {"path": "b.mp4", "angle": "wide"}]) == 0
    with pytest.raises(ValueError):
        main_camera(sources, "C0999")


def test_a_camera_is_named_by_the_house_frame_it_looks_like_even_when_it_is_flat():
    rng = np.random.default_rng(5)
    references = {"centre": rng.random((36, 64)), "wide": rng.random((36, 64))}
    flat_camera = 100 + 0.3 * references["centre"] + rng.normal(0, 0.02, (36, 64))   # ungraded: low contrast
    assert name_angle(flat_camera, references)[0] == "centre"
    angle, score = name_angle(rng.random((36, 64)), references)
    assert angle is None and score < 0.45
    assert name_angle(flat_camera, {}) == (None, 0.0)


def test_the_cut_runs_on_past_the_last_word_inside_the_silence_after_it():
    quiet = [(10.0, 10.4), (30.05, 45.0)]
    assert hold_end([(0.0, 10.05), (20.0, 30.1)], quiet) == [(0.0, 10.05), (20.0, 30.75)]
    assert hold_end([(20.0, 30.1)], [(30.05, 30.3)]) == [(20.0, 30.3)]         # never into the next sound
    assert hold_end([(20.0, 30.1)], []) == [(20.0, 30.1)]                       # ends in speech: unchanged


def test_with_angles_the_wide_shot_opens_and_other_cameras_cut_in_at_joins():
    # Eleven 4 s pieces with a gap between each in the recording: joins every 4 s of the cut.
    keeps = [(10.0 * i, 10.0 * i + 4.0) for i in range(11)]
    plan = plan_angles(keeps, main=0, wide=3, others=(1, 2))
    by_cut, at = [], 0.0
    for start, end, camera in plan:
        by_cut.append((round(at, 2), round(at + end - start, 2), camera))
        at += end - start
    # the wide shot over the greeting: no join between 1.3 and 4.0 s but the one at 4.0
    assert by_cut[0] == (0.0, 4.0, 3)
    # a cutaway at the first join once the main camera has run 12 s (16 s), 2-4 s long, ending at a join
    assert (16.0, 20.0, 1) in by_cut
    # the next one 12 s later, to the next camera; none in the last 8 s (the cut is 44 s)
    assert (32.0, 36.0, 2) in by_cut
    assert all(camera == 0 for a, b, camera in by_cut if a >= 36.0)
    assert [c for a, b, c in by_cut].count(0) == 8
    # every piece is still in recording order with nothing lost
    assert sum(e - s for s, e, _ in plan) == pytest.approx(44.0)


def test_with_angles_a_cutaway_may_end_inside_a_piece():
    plan = plan_angles([(0.0, 30.0), (40.0, 60.0)], main=1, wide=None, others=(0,))
    assert plan == [(0.0, 30.0, 1), (40.0, 43.0, 0), (43.0, 60.0, 1)]       # no join 2-4 s after 30: 3 s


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


RECORDER = {"path": "D:/raw/zoom.wav", "offset_s": -3.0, "duration_s": 40.0, "channels": 1}


def test_sound_comes_from_the_recorder_at_its_own_time():
    _, camera_sound, _ = first_cut_clips(SOURCES, [(10.0, 20.0, 0), (30.0, 35.0, 0)])
    clips, notes = sound_clips(camera_sound, RECORDER)       # the recorder started 3 s after camera A
    assert [(c["path"], c["start_s"], c["end_s"], c["source_in_s"], c["channels"]) for c in clips] == [
        ("D:/raw/zoom.wav", 0.0, 10.0, 7.0, 1), ("D:/raw/zoom.wav", 10.0, 15.0, 27.0, 1)]
    assert all(c["picture"] is False for c in clips) and notes == []


def test_where_the_recorder_was_not_running_the_camera_sound_stays():
    _, camera_sound, _ = first_cut_clips(SOURCES, [(1.0, 5.0, 0), (40.0, 50.0, 0)])
    clips, notes = sound_clips(camera_sound, RECORDER)       # before it started, and after it stopped (43 s)
    assert [c["path"] for c in clips] == ["D:/raw/cam A.mp4", "D:/raw/cam A.mp4"]
    assert notes == ["zoom.wav was not recording from 00:01 to 00:05; used the camera's sound there",
                     "zoom.wav was not recording from 00:40 to 00:50; used the camera's sound there"]


def test_recorder_words_move_to_the_camera_clock_and_stop_where_the_camera_stops():
    heard = {"source": "D:/raw/zoom.wav", "language": "ar", "segments": [
        {"start_s": 1.0, "end_s": 2.0, "text": "a b", "words": words((1.0, 1.5), (1.6, 2.0))},
        {"start_s": 9.0, "end_s": 12.0, "text": "c d", "words": words((9.0, 9.5), (11.0, 12.0))}]}
    placed = words_on_camera(heard, offset_s=-1.0, duration_s=12.5, camera_path="D:/raw/cam A.mp4")
    assert placed["source"] == "D:/raw/cam A.mp4" and placed["words_from"] == "D:/raw/zoom.wav"
    assert [[(w["start_s"], w["end_s"]) for w in s["words"]] for s in placed["segments"]] == [
        [(2.0, 2.5), (2.6, 3.0)], [(10.0, 10.5), (12.0, 12.5)]]   # the last word is cut where the camera stops
    assert words_on_camera(heard, offset_s=-1.0, duration_s=11.0, camera_path="x")["segments"][1]["text"] == "w"


# ------------------------------------------------------------------ silence, from the sound itself

def loudness(*pieces):
    """A loudness track in dB, 100 values a second, from (seconds, dB) pieces."""
    return np.concatenate([np.full(int(round(seconds * 100)), level, dtype=np.float32) for seconds, level in pieces])


def test_loudness_moves_to_the_camera_clock_and_is_unknown_where_the_recorder_did_not_record():
    env = np.full(500, 0.1, dtype=np.float32)                 # 5 s of a recorder that started 1 s after the camera
    db = loudness_on_camera_clock(env, offset_s=-1.0, duration_s=7.0)
    assert len(db) == 700
    assert np.isnan(db[:100]).all() and np.isnan(db[600:]).all()
    assert db[100:600] == pytest.approx(-20.0, abs=0.01)


def test_the_quiet_level_sits_between_the_room_and_the_voice():
    db = loudness((6, -60.0), (4, -20.0))
    assert quiet_level(db) == pytest.approx(-50.0)
    assert quiet_level(np.full(10, np.nan)) == float("-inf")


def test_quiet_runs_ignore_a_click_but_not_a_short_word_and_never_count_a_gap_in_the_recording():
    db = loudness((1, -60), (0.03, -20), (1, -60), (0.1, -20), (1, -60))
    assert quiet_runs(db, -50) == [(0.0, 2.03), (2.13, 3.13)]
    unrecorded = loudness((1, -60), (1, -60))
    unrecorded[50:150] = np.nan
    assert quiet_runs(unrecorded, -50) == [(0.0, 0.5), (1.5, 2.0)]


def test_silences_are_cut_to_a_breath_and_the_start_and_end_go_whole():
    quiet = [(0.0, 2.0), (5.0, 5.3), (8.0, 9.5), (12.0, 15.0)]
    assert find_silences(quiet, 15.0, min_gap_s=0.4, pad_s=0.1) == [(0.0, 1.9), (8.1, 9.4), (12.1, 15.0)]
    assert find_silences(quiet, 15.0, min_gap_s=0.2, pad_s=0.05)[1] == (5.05, 5.25)


def test_by_default_even_a_short_pause_is_cut_to_a_breath_as_the_team_does():
    # The team's own first cuts shorten nearly every pause to about 0.1 s. A 0.3 s pause left whole,
    # dozens of times, made our cut 8% longer than theirs.
    quiet = [(5.0, 5.3), (8.0, 8.15)]
    assert find_silences(quiet, 15.0) == [(5.05, 5.25)]               # 0.15 s is a breath already: kept


def test_kept_edges_move_in_to_the_sound_where_a_take_or_pause_left_silence():
    # A take removed from word times ends at 41.29, but the voice starts at 42.77.
    quiet = [(35.74, 42.77), (47.25, 47.73), (50.0, 51.0)]
    assert tighten([(41.29, 47.5), (48.0, 50.6)], quiet, pad_s=0.1) == [(42.67, 47.35), (48.0, 50.1)]
    assert tighten([(46.0, 47.0)], quiet) == [(46.0, 47.0)]            # in the middle of speech: unchanged


def test_a_voice_with_no_words_is_found_where_the_model_skipped_a_retake():
    db = loudness((1, -60), (2, -25), (1, -60), (1.5, -25), (0.2, -60), (1.0, -25), (1, -60))
    quiet = quiet_runs(db, -50)
    words = [{"start_s": 1.2, "end_s": 2.8, "word": "a"}]
    assert unheard_sound(quiet, words, db) == [(4.0, 6.7)]            # two sounds 0.2 s apart are one stretch
    assert unheard_sound(quiet, words + [{"start_s": 5.0, "end_s": 5.5, "word": "b"}], db) == []
