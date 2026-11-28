"""Reading a first cut from a Final Cut Pro XML timeline, and writing the edited one back."""

import xml.etree.ElementTree as ET

import pytest

from pipeline.xmeml import apply_build, decode_pathurl, encode_pathurl, read_timeline

# A 60-second first cut at 25 fps: one camera clip with its audio, then a second clip from 40s.
FIRST_CUT = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE xmeml>
<xmeml version="4">
  <sequence id="sequence-1">
    <name>Physics 07 first cut</name>
    <duration>1500</duration>
    <rate><timebase>25</timebase><ntsc>FALSE</ntsc></rate>
    <media>
      <video>
        <track>
          <clipitem id="clipitem-1">
            <name>cam A.mp4</name>
            <duration>20000</duration>
            <rate><timebase>25</timebase><ntsc>FALSE</ntsc></rate>
            <start>0</start><end>1000</end><in>300</in><out>1300</out>
            <file id="file-1">
              <name>cam A.mp4</name>
              <pathurl>file://localhost/D%3a/my%20footage/cam%20A.mp4</pathurl>
              <duration>20000</duration>
            </file>
            <link><linkclipref>clipitem-1</linkclipref><mediatype>video</mediatype></link>
            <link><linkclipref>clipitem-3</linkclipref><mediatype>audio</mediatype></link>
          </clipitem>
          <clipitem id="clipitem-2">
            <name>cam B.mp4</name>
            <duration>9000</duration>
            <start>1000</start><end>1500</end><in>0</in><out>500</out>
            <file id="file-2">
              <name>cam B.mp4</name>
              <pathurl>file://localhost/D%3a/my%20footage/cam%20B.mp4</pathurl>
            </file>
          </clipitem>
        </track>
      </video>
      <audio>
        <track>
          <clipitem id="clipitem-3">
            <name>cam A.mp4</name>
            <duration>20000</duration>
            <start>0</start><end>1000</end><in>300</in><out>1300</out>
            <file id="file-1"/>
            <sourcetrack><mediatype>audio</mediatype><trackindex>1</trackindex></sourcetrack>
            <link><linkclipref>clipitem-1</linkclipref><mediatype>video</mediatype></link>
            <link><linkclipref>clipitem-3</linkclipref><mediatype>audio</mediatype></link>
          </clipitem>
        </track>
      </audio>
    </media>
  </sequence>
</xmeml>
"""


@pytest.fixture
def first_cut(tmp_path):
    path = tmp_path / "my jobs" / "فيزياء first cut.xml"
    path.parent.mkdir()
    path.write_text(FIRST_CUT, encoding="utf-8")
    return path


def durations(path_text):
    return {"whoosh.wav": 1.5, "atom.mov": 4.0}.get(path_text.replace("\\", "/").split("/")[-1])


def clips(xml_path, kind="video"):
    """[(track number, clip id, start, end, in, out)] in frames, for one kind of track."""
    root = ET.parse(xml_path).getroot()
    rows = []
    for number, track in enumerate(root.find("sequence/media").find(kind).findall("track"), start=1):
        for item in track.findall("clipitem"):
            rows.append((number, item.get("id"), *(int(item.findtext(tag)) for tag in ("start", "end", "in", "out"))))
    return rows


def step(n, action, start, end=None, path=None, **params):
    return {"n": n, "action": action, "entry_ids": [f"e{n}"], "start_s": start, "end_s": end,
            "path": path, "track": "x", "params": params}


def build(*steps, manual=()):
    return {"steps": list(steps), "manual": list(manual), "removed_s": 0.0}


@pytest.mark.parametrize("path, url", [
    ("D:/my footage/cam A.mp4", "file://localhost/D%3A/my%20footage/cam%20A.mp4"),
    ("/Users/editor/فيديو/a b.mov", "file://localhost/Users/editor/%D9%81%D9%8A%D8%AF%D9%8A%D9%88/a%20b.mov"),
])
def test_pathurl_round_trip(path, url):
    assert encode_pathurl(path) == url
    assert decode_pathurl(url) == path


def test_decode_accepts_what_premiere_writes():
    assert decode_pathurl("file://localhost/D%3a/my%20footage/cam%20A.mp4") == "D:/my footage/cam A.mp4"
    assert decode_pathurl("file:///D:/x/y.mp4") == "D:/x/y.mp4"


def test_read_timeline_in_seconds_with_source_files(first_cut):
    timeline = read_timeline(first_cut)
    assert timeline["name"] == "Physics 07 first cut"
    assert timeline["fps"] == 25.0 and timeline["duration_s"] == 60.0
    assert [t["id"] for t in timeline["tracks"]] == ["V1", "A1"]
    assert timeline["tracks"][0]["clips"][0] == {
        "name": "cam A.mp4", "start_s": 0.0, "end_s": 40.0, "source_path": "D:/my footage/cam A.mp4",
        "source_in_s": 12.0, "source_out_s": 52.0}
    # The audio clip points at the same file by id only; the path is still resolved.
    assert timeline["tracks"][1]["clips"][0]["source_path"] == "D:/my footage/cam A.mp4"


def test_read_timeline_rejects_a_file_that_is_not_a_timeline(tmp_path):
    bad = tmp_path / "notes.xml"
    bad.write_text("<notes/>", encoding="utf-8")
    with pytest.raises(ValueError, match="not a Final Cut Pro XML timeline"):
        read_timeline(bad)
    bad.write_text("not xml at all", encoding="utf-8")
    with pytest.raises(ValueError, match="not a Final Cut Pro XML timeline"):
        read_timeline(bad)


def test_cut_inside_a_clip_splits_it_and_closes_the_gap(first_cut, tmp_path):
    out = tmp_path / "out.xml"
    result = apply_build(first_cut, build(step(1, "remove_range", 10.0, 14.0)), out, durations)
    assert result["steps"] == [{"n": 1, "ok": True, "note": ""}]
    video = clips(out)
    # First piece keeps frames 0-250; second piece starts where the first ends, 100 frames further into the source.
    assert video[0][2:] == (0, 250, 300, 550)
    assert video[1][2:] == (250, 900, 650, 1300)
    # The following clip moved 100 frames earlier, untouched otherwise.
    assert video[2][1:] == ("clipitem-2", 900, 1400, 0, 500)
    assert [row[2:] for row in clips(out, "audio")] == [(0, 250, 300, 550), (250, 900, 650, 1300)]
    assert read_timeline(out)["duration_s"] == 56.0


def test_split_pieces_stay_linked_to_each_other(first_cut, tmp_path):
    out = tmp_path / "out.xml"
    apply_build(first_cut, build(step(1, "remove_range", 10.0, 14.0)), out, durations)
    root = ET.parse(out).getroot()
    items = {item.get("id"): item for item in root.iter("clipitem")}
    assert len(items) == len(list(root.iter("clipitem")))          # ids are unique
    second_video = clips(out)[1][1]
    second_audio = clips(out, "audio")[1][1]
    refs = [ref.text for ref in items[second_video].iter("linkclipref")]
    assert refs == [second_video, second_audio]


def test_cut_over_a_clip_boundary_trims_both_neighbours(first_cut, tmp_path):
    out = tmp_path / "out.xml"
    apply_build(first_cut, build(step(1, "remove_range", 38.0, 42.0)), out, durations)
    assert [row[1:] for row in clips(out)] == [("clipitem-1", 0, 950, 300, 1250), ("clipitem-2", 950, 1400, 50, 500)]


def test_cut_that_swallows_a_whole_clip_removes_it(first_cut, tmp_path):
    out = tmp_path / "out.xml"
    apply_build(first_cut, build(step(1, "remove_range", 40.0, 60.0)), out, durations)
    assert [row[1] for row in clips(out)] == ["clipitem-1"]
    assert read_timeline(out)["duration_s"] == 40.0


def test_several_cuts_given_from_the_end_backwards(first_cut, tmp_path):
    out = tmp_path / "out.xml"
    apply_build(first_cut, build(step(1, "remove_range", 50.0, 52.0), step(2, "remove_range", 10.0, 14.0)), out, durations)
    assert read_timeline(out)["duration_s"] == 54.0
    assert [row[2:4] for row in clips(out)] == [(0, 250), (250, 900), (900, 1150), (1150, 1350)]


def test_image_goes_on_a_new_track_above_everything(first_cut, tmp_path):
    out = tmp_path / "out.xml"
    result = apply_build(first_cut, build(step(1, "place_clip", 20.0, 25.0, "D:/lib/boards/فيزياء/board 01.png")), out, durations)
    assert result["steps"][0]["ok"]
    video = clips(out)
    assert video[-1][0] == 2 and video[-1][2:4] == (500, 625)
    placed = read_timeline(out)["tracks"][1]["clips"][0]
    assert placed["source_path"] == "D:/lib/boards/فيزياء/board 01.png" and placed["name"] == "board 01"
    assert clips(out)[:2] == clips(first_cut)                       # the editor's own track is untouched


def test_overlapping_placements_get_separate_tracks_and_others_share(first_cut, tmp_path):
    out = tmp_path / "out.xml"
    apply_build(first_cut, build(step(1, "place_clip", 20.0, 25.0, "D:/lib/a.png"),
                                 step(2, "place_clip", 22.0, 27.0, "D:/lib/b.png"),
                                 step(3, "place_clip", 30.0, 32.0, "D:/lib/a.png")), out, durations)
    assert [(row[0], row[2]) for row in clips(out)[2:]] == [(2, 500), (2, 750), (3, 550)]
    files = [f for f in ET.parse(out).getroot().iter("file") if f.findtext("pathurl", "").endswith("a.png")]
    assert len(files) == 1                                          # the second use refers to the first by id


def test_sound_plays_whole_on_a_new_audio_track_with_its_volume(first_cut, tmp_path):
    out = tmp_path / "out.xml"
    result = apply_build(first_cut, build(step(1, "place_audio", 20.0, None, "D:/lib/sfx/whoosh.wav", gain_db=-6)), out, durations)
    assert result["steps"][0] == {"n": 1, "ok": True, "note": ""}
    audio = clips(out, "audio")
    assert audio[-1][0] == 2 and audio[-1][2:] == (500, 538, 0, 38)   # 1.5 s at 25 fps, rounded
    level = ET.parse(out).getroot().find(".//audio/track[2]/clipitem/filter/effect/parameter/value").text
    assert float(level) == pytest.approx(10 ** (-6 / 20), rel=1e-3)


def test_shot_without_an_end_uses_its_own_length(first_cut, tmp_path):
    out = tmp_path / "out.xml"
    apply_build(first_cut, build(step(1, "place_clip", 20.0, None, "D:/lib/shots/atom.mov")), out, durations)
    assert clips(out)[-1][2:] == (500, 600, 0, 100)


def test_media_whose_length_cannot_be_read_fails_that_step_only(first_cut, tmp_path):
    out = tmp_path / "out.xml"
    result = apply_build(first_cut, build(step(1, "place_audio", 20.0, None, "D:/lib/sfx/missing.wav"),
                                          step(2, "place_clip", 20.0, 25.0, "D:/lib/a.png")), out, durations)
    assert [s["ok"] for s in result["steps"]] == [False, True]
    assert "missing.wav" in result["steps"][0]["note"]


def test_manual_items_become_markers_at_their_time(first_cut, tmp_path):
    out = tmp_path / "out.xml"
    manual = [{"entry_id": "g1", "start_s": 20.0, "end_s": 25.0, "label": "MOGRT: lower third",
               "reason": "place D:/lib/mogrt/lower third.mogrt, text: د. أحمد"},
              {"entry_id": "l1", "reason": "no time on this one"}]
    apply_build(first_cut, build(manual=manual), out, durations)
    markers = ET.parse(out).getroot().findall("sequence/marker")
    assert len(markers) == 1
    assert markers[0].findtext("name") == "MOGRT: lower third"
    assert "د. أحمد" in markers[0].findtext("comment")
    assert (markers[0].findtext("in"), markers[0].findtext("out")) == ("500", "625")


def test_a_cut_through_a_transition_stops_everything_and_writes_nothing(first_cut, tmp_path):
    with_transition = first_cut.read_text(encoding="utf-8").replace(
        '<clipitem id="clipitem-2">',
        '<transitionitem><start>975</start><end>1025</end></transitionitem><clipitem id="clipitem-2">')
    first_cut.write_text(with_transition, encoding="utf-8")
    out = tmp_path / "out.xml"
    with pytest.raises(ValueError, match="transition"):
        apply_build(first_cut, build(step(1, "remove_range", 38.0, 42.0)), out, durations)
    assert not out.exists()


def test_unknown_action_fails_that_step(first_cut, tmp_path):
    result = apply_build(first_cut, build(step(1, "teleport", 1.0)), tmp_path / "out.xml", durations)
    assert result["steps"] == [{"n": 1, "ok": False, "note": "unknown action teleport"}]


def test_output_is_a_timeline_premiere_can_be_given(first_cut, tmp_path):
    out = tmp_path / "out.xml"
    apply_build(first_cut, build(step(1, "remove_range", 10.0, 14.0)), out, durations)
    text = out.read_text(encoding="utf-8")
    assert text.startswith('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>')
    assert read_timeline(out)["name"] == "Physics 07 first cut - Claude"
    assert first_cut.read_text(encoding="utf-8") == FIRST_CUT           # the input file is never changed


def test_new_timeline_from_one_video_reads_back_and_can_be_cut(tmp_path):
    from pipeline.xmeml import new_timeline
    out = tmp_path / "new cut.xml"
    new_timeline("D:/my footage/درس 01.mp4", out, name="Lesson 01", fps=60.0, duration_s=295.0,
                 width=1920, height=1200, audio_channels=2)
    timeline = read_timeline(out)
    assert timeline["name"] == "Lesson 01" and timeline["fps"] == 60.0 and timeline["duration_s"] == 295.0
    assert [(t["id"], len(t["clips"])) for t in timeline["tracks"]] == [("V1", 1), ("A1", 1), ("A2", 1)]
    assert all(t["clips"][0]["source_path"] == "D:/my footage/درس 01.mp4" for t in timeline["tracks"])
    root = ET.parse(out).getroot()
    assert root.findtext("sequence/media/video/format/samplecharacteristics/width") == "1920"
    assert [i.findtext("sourcetrack/trackindex") for i in root.iter("clipitem") if i.find("sourcetrack") is not None] == ["1", "2"]

    cut = tmp_path / "cut.xml"
    apply_build(out, build(step(1, "remove_range", 10.0, 20.0)), cut, durations)
    assert read_timeline(cut)["duration_s"] == 285.0
    assert [len(t["clips"]) for t in read_timeline(cut)["tracks"]] == [2, 2, 2]


def sized_timeline(tmp_path):
    from pipeline.xmeml import new_timeline
    path = tmp_path / "sized.xml"
    new_timeline("D:/footage/a.mp4", path, name="Sized", fps=25.0, duration_s=60.0, width=1920, height=1200)
    return path


def scale_of(xml_path):
    root = ET.parse(xml_path).getroot()
    item = root.findall("sequence/media/video/track")[-1].find("clipitem")
    for parameter in item.iter("parameter"):
        if parameter.findtext("parameterid") == "scale":
            return float(parameter.findtext("value"))
    return None


def test_image_smaller_than_the_frame_is_scaled_up_to_fit_without_cropping(tmp_path):
    out = tmp_path / "out.xml"
    result = apply_build(sized_timeline(tmp_path), build(step(1, "place_clip", 5.0, 9.0, "D:/lib/board.png")), out,
                         durations, probe_size=lambda path: (1280, 720))
    assert result["steps"][0] == {"n": 1, "ok": True, "note": ""}
    assert scale_of(out) == 150.0            # 1920/1280 = 1.5 fits; 1200/720 = 1.67 would crop the sides


def test_image_larger_than_the_frame_but_the_same_shape_gets_no_scale(tmp_path):
    # Resolve fits every clip to the timeline itself; a scale here would shrink it twice.
    out = tmp_path / "out.xml"
    apply_build(sized_timeline(tmp_path), build(step(1, "place_clip", 5.0, 9.0, "D:/lib/big.png")), out,
                durations, probe_size=lambda path: (3840, 2400))
    assert scale_of(out) is None


def test_image_of_another_shape_is_scaled_to_fit(tmp_path):
    out = tmp_path / "out.xml"
    apply_build(sized_timeline(tmp_path), build(step(1, "place_clip", 5.0, 9.0, "D:/lib/tall.png")), out,
                durations, probe_size=lambda path: (1000, 2400))
    assert scale_of(out) == 50.0


def test_image_already_the_frame_size_gets_no_scale(tmp_path):
    out = tmp_path / "out.xml"
    apply_build(sized_timeline(tmp_path), build(step(1, "place_clip", 5.0, 9.0, "D:/lib/exact.png")), out,
                durations, probe_size=lambda path: (1920, 1200))
    assert scale_of(out) is None


def test_image_whose_size_cannot_be_read_is_placed_unscaled_with_a_note(tmp_path):
    out = tmp_path / "out.xml"
    result = apply_build(sized_timeline(tmp_path), build(step(1, "place_clip", 5.0, 9.0, "D:/lib/odd.png")), out,
                         durations, probe_size=lambda path: None)
    assert result["steps"][0]["ok"] is True
    assert "check its size on screen" in result["steps"][0]["note"]
    assert scale_of(out) is None


def test_timeline_that_does_not_say_its_frame_size_places_unscaled_with_a_note(first_cut, tmp_path):
    out = tmp_path / "out.xml"
    result = apply_build(first_cut, build(step(1, "place_clip", 5.0, 9.0, "D:/lib/board.png")), out,
                         durations, probe_size=lambda path: (1280, 720))
    assert "check its size on screen" in result["steps"][0]["note"]


def test_placed_file_records_its_own_size(tmp_path):
    out = tmp_path / "out.xml"
    apply_build(sized_timeline(tmp_path), build(step(1, "place_clip", 5.0, 9.0, "D:/lib/board.png")), out,
                durations, probe_size=lambda path: (1280, 720))
    file = [f for f in ET.parse(out).getroot().iter("file") if f.findtext("pathurl", "").endswith("board.png")][0]
    assert file.findtext("media/video/samplecharacteristics/width") == "1280"
    assert file.findtext("media/video/samplecharacteristics/height") == "720"


def test_a_shot_can_start_partway_into_its_file_and_states_the_whole_file(first_cut, tmp_path):
    # One moment of a long animation: from 2.0 s into atom.mov (4.0 s long), for 1.5 s.
    out = tmp_path / "out.xml"
    apply_build(first_cut, build(step(1, "place_clip", 20.0, 21.5, "D:/lib/shots/atom.mov", source_in_s=2.0)), out, durations)
    assert clips(out)[-1][2:] == (500, 538, 50, 88)
    item = [i for i in ET.parse(out).getroot().iter("clipitem") if i.findtext("name") == "atom"][0]
    assert item.findtext("duration") == "100" and item.find("file").findtext("duration") == "100"


def test_a_shot_from_partway_with_no_end_plays_to_the_end_of_its_file(first_cut, tmp_path):
    out = tmp_path / "out.xml"
    apply_build(first_cut, build(step(1, "place_clip", 20.0, None, "D:/lib/shots/atom.mov", source_in_s=3.0)), out, durations)
    assert clips(out)[-1][2:] == (500, 525, 75, 100)


def test_a_shot_cannot_play_past_the_end_of_its_file(first_cut, tmp_path):
    out = tmp_path / "out.xml"
    result = apply_build(first_cut, build(step(1, "place_clip", 20.0, 23.0, "D:/lib/shots/atom.mov", source_in_s=3.0)), out, durations)
    assert result["steps"][0]["ok"] is False and "4.0s long" in result["steps"][0]["note"]


def test_a_file_used_twice_states_a_length_that_covers_both_uses(first_cut, tmp_path):
    # The second use runs further into the file than the first. Resolve would freeze it otherwise.
    out = tmp_path / "out.xml"
    apply_build(first_cut, build(step(1, "place_clip", 20.0, 22.0, "D:/lib/board.png"),
                                 step(2, "place_clip", 30.0, 35.0, "D:/lib/board.png")), out, durations)
    items = [i for i in ET.parse(out).getroot().iter("clipitem") if i.findtext("name") == "board"]
    lengths = {i.findtext("duration") for i in items}
    assert lengths == {"125"}
    assert [f.findtext("duration") for f in ET.parse(out).getroot().iter("file") if f.findtext("name") == "board.png"] == ["125"]


from pipeline.xmeml import safe_still, still_name


@pytest.mark.parametrize("name, safe", [
    ("2.png", "two.png"),
    ("Painted_world_map_with_plate_7f06b119_2K.png", "Painted_world_map_with_plate.png"),
    ("Hand-painted_globe_with_cutaway_…_784a38f2_2K.png", "Hand-painted_globe_with_cutaway.png"),
    ("Screenshot 2026-11-05 164157.png", "Screenshot.png"),
    ("لب الارض.png", "لب الارض.png"),
])
def test_a_still_gets_a_name_resolve_will_not_read_as_an_image_sequence(name, safe):
    assert still_name(name) == safe
    assert not any(c.isdigit() for c in still_name(name))


def test_a_still_with_digits_is_linked_under_a_safe_name_and_reused(tmp_path):
    library = tmp_path / "library"; library.mkdir()
    (library / "2.png").write_bytes(b"layer two")
    (library / "other").mkdir(); (library / "other" / "2.png").write_bytes(b"a different picture")
    stills = tmp_path / "out" / "stills"
    first = safe_still(str(library / "2.png"), stills)
    assert first == str(stills / "two.png") and (stills / "two.png").read_bytes() == b"layer two"
    assert safe_still(str(library / "2.png"), stills) == first                     # the same picture: reused
    assert safe_still(str(library / "other" / "2.png"), stills) == str(stills / "two b.png")
    assert safe_still(str(library / "orange.png"), stills) == str(library / "orange.png")   # safe name: as is
    assert safe_still(str(library / "clip 2.mp4"), stills) == str(library / "clip 2.mp4")   # not a still


def test_a_placed_still_points_at_its_safe_copy_next_to_the_timeline(first_cut, tmp_path):
    library = tmp_path / "lib"; library.mkdir()
    (library / "plate_2K.png").write_bytes(b"png")
    out = tmp_path / "out" / "round-1.xml"
    apply_build(first_cut, build(step(1, "place_clip", 20.0, 22.0, str(library / "plate_2K.png"))), out, durations)
    urls = [f.findtext("pathurl") for f in ET.parse(out).getroot().iter("file") if f.findtext("pathurl")]
    assert any(u.endswith("/out/stills/plate.png") for u in urls)
    assert (tmp_path / "out" / "stills" / "plate.png").read_bytes() == b"png"
