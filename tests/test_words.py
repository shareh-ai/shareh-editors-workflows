"""What is said, placed on whatever timeline is being edited."""

from pipeline.words import map_to_timeline

SOURCE = {"language": "ar", "segments": [
    {"start_s": 10.0, "end_s": 12.0, "text": "مرحبا بكم", "words": [
        {"start_s": 10.0, "end_s": 10.8, "word": "مرحبا"}, {"start_s": 11.0, "end_s": 12.0, "word": "بكم"}]},
    {"start_s": 30.0, "end_s": 31.0, "text": "cut me", "words": [
        {"start_s": 30.0, "end_s": 30.4, "word": "cut"}, {"start_s": 30.5, "end_s": 31.0, "word": "me"}]},
    {"start_s": 50.0, "end_s": 52.0, "text": "the end", "words": [
        {"start_s": 50.0, "end_s": 50.5, "word": "the"}, {"start_s": 51.0, "end_s": 52.0, "word": "end"}]},
]}


def clip(start, end, source_in, path="D:/raw/cam A.mp4"):
    return {"name": "x", "start_s": start, "end_s": end, "source_path": path,
            "source_in_s": source_in, "source_out_s": source_in + (end - start)}


def timeline(*clips, video=()):
    return {"name": "t", "fps": 25.0, "duration_s": 100.0, "tracks": [
        {"id": "V1", "kind": "video", "clips": list(video)},
        {"id": "A1", "kind": "audio", "clips": list(clips)},
        {"id": "A2", "kind": "audio", "clips": list(clips)}]}


TRANSCRIPTS = {"D:/raw/cam A.mp4": SOURCE}


def test_words_move_to_where_their_clip_sits():
    result = map_to_timeline(timeline(clip(0.0, 20.0, 8.0)), TRANSCRIPTS)
    assert result["language"] == "ar"
    assert result["segments"] == [{"start_s": 2.0, "end_s": 4.0, "text": "مرحبا بكم", "words": [
        {"start_s": 2.0, "end_s": 2.8, "word": "مرحبا"}, {"start_s": 3.0, "end_s": 4.0, "word": "بكم"}]}]


def test_words_cut_out_of_the_timeline_disappear_and_later_ones_shift():
    # Source 8-20 then 45-60: the "cut me" sentence at 30s is not on the timeline.
    result = map_to_timeline(timeline(clip(0.0, 12.0, 8.0), clip(12.0, 27.0, 45.0)), TRANSCRIPTS)
    assert [s["text"] for s in result["segments"]] == ["مرحبا بكم", "the end"]
    assert result["segments"][1]["start_s"] == 17.0


def test_a_sentence_split_by_a_cut_keeps_only_the_words_that_remain():
    result = map_to_timeline(timeline(clip(0.0, 3.0, 8.0)), TRANSCRIPTS)      # ends at source 11.0
    assert result["segments"] == [{"start_s": 2.0, "end_s": 2.8, "text": "مرحبا", "words": [
        {"start_s": 2.0, "end_s": 2.8, "word": "مرحبا"}]}]


def test_the_two_channels_of_one_recording_are_not_counted_twice():
    result = map_to_timeline(timeline(clip(0.0, 20.0, 8.0)), TRANSCRIPTS)
    assert len(result["segments"]) == 1


def test_path_spelling_differences_do_not_matter():
    result = map_to_timeline(timeline(clip(0.0, 20.0, 8.0, path="d:\\RAW\\cam A.mp4")), TRANSCRIPTS)
    assert len(result["segments"]) == 1


def test_clips_from_files_with_no_transcript_are_listed():
    result = map_to_timeline(timeline(clip(0.0, 20.0, 8.0), clip(20.0, 25.0, 0.0, path="D:/lib/whoosh.wav")), TRANSCRIPTS)
    assert result["not_transcribed"] == ["D:/lib/whoosh.wav"]


def test_video_only_timeline_uses_the_video_track():
    made = timeline(video=[clip(0.0, 20.0, 8.0)])
    assert [s["text"] for s in map_to_timeline(made, TRANSCRIPTS)["segments"]] == ["مرحبا بكم"]


def test_segments_come_out_in_timeline_order():
    result = map_to_timeline(timeline(clip(0.0, 10.0, 45.0), clip(10.0, 22.0, 8.0)), TRANSCRIPTS)
    assert [s["text"] for s in result["segments"]] == ["the end", "مرحبا بكم"]
