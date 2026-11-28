"""Drawing board states and on-screen text in the house style, and placing them in a round."""

import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest

from pipeline import render
from pipeline.compile import compile_plan
from pipeline.plan import validate_plan
from pipeline.xmeml import apply_build, decode_pathurl
from tests.test_xmeml import FIRST_CUT, build, durations, step

LABEL = "القشرة الأرضية"


def picture(path):
    return render.read_picture(path)


def test_a_banner_is_yellow_with_dark_text_low_in_a_transparent_frame(tmp_path):
    out = render.render_title({"style": "banner", "text": "كثافة الصفائح المحيطية > كثافة الصفائح القارية"},
                              tmp_path / "banner.png")
    p = picture(out)
    assert p.shape == (1080, 1920, 4)
    assert p[100, 100, 3] == 0                                    # transparent away from the banner
    band = p[900:960, 700:1220]
    assert band[..., 3].mean() > 0.9                              # the banner sits low, across the middle
    yellow = (band[..., 0] > 0.9) & (band[..., 1] > 0.8) & (band[..., 2] < 0.3)
    dark = band[..., :3].max(axis=-1) < 0.2
    assert yellow.mean() > 0.3 and dark.mean() > 0.02             # yellow fill with black text on it


def test_tags_run_right_to_left_along_the_bottom(tmp_path):
    out = render.render_title({"style": "tags", "items": ["الزلازل", "البراكين", "تكون الجبال"]}, tmp_path / "tags.png")
    alpha = picture(out)[..., 3]
    columns = np.nonzero(alpha[960:1040].max(axis=0) > 0.5)[0]
    assert columns.max() > 1700 and columns.min() < 1300          # three tags reach from the right edge leftwards
    assert alpha[:800].max() == 0


def test_a_board_state_is_the_house_board_with_its_picture_and_text(tmp_path):
    shape = tmp_path / "wedge.png"
    render.write_picture(np.ones((200, 100, 4), np.float32) * np.array([1.0, 0.0, 0.0, 1.0], np.float32), shape)
    out = render.render_board({"pictures": [{"asset_id": "wedge", "x": 0.5, "y": 0.45, "w": 0.1}],
                               "lines": [{"from": [0.55, 0.3], "to": [0.65, 0.3]}],
                               "texts": [{"style": "label", "text": LABEL, "x": 0.66, "y": 0.3, "anchor": "left"}]},
                              tmp_path / "board.png", resolve=lambda asset_id: shape)
    p = picture(out)
    assert p[..., 3].min() == 1                                   # a board is opaque: it replaces the presenter
    assert p[486, 960, 0] > 0.9 and p[486, 960, 1] < 0.1          # the picture at its place
    frame = p[90, 960, :3]
    assert frame[0] > frame[2]                                    # the gold frame of the house board
    text = p[300:340, 1270:1500, :3].max(axis=-1)
    assert text.max() > 0.95                                      # white label text right of the line


PLAN_COMMENTS = {"c1": {"status": "planned", "note": "", "lanes": ["graphics"]}}


def entry(eid, op, start, end, params, asset=None):
    return {"id": eid, "comment_id": "c1", "lane": "graphics", "op": op, "start_s": start, "end_s": end,
            "asset_id": asset, "params": params, "confidence": "sure"}


def test_drawn_edits_are_checked_before_anything_is_drawn():
    plan = {"comments": PLAN_COMMENTS, "entries": [
        entry("g1", "place_title", 1.0, 3.0, {"style": "banner", "text": ""}),
        entry("g2", "place_board", 4.0, None, {"pictures": [{"asset_id": "nope.png"}]}),
        entry("g3", "place_title", 5.0, 6.0, {"style": "tags", "items": []})]}
    errors = validate_plan(plan, {"c1"}, {"icons/2.png"}, 60.0)
    assert any("g1" in e and "text" in e for e in errors)
    assert any("g2" in e and "end time" in e for e in errors) and any("nope.png" in e for e in errors)
    assert any("g3" in e and "items" in e for e in errors)


def test_a_round_draws_its_boards_and_titles_and_places_them(tmp_path):
    first_cut = tmp_path / "first-cut.xml"
    first_cut.write_text(FIRST_CUT, encoding="utf-8")
    shape = tmp_path / "lib" / "wedge 2K.png"
    render.write_picture(np.ones((50, 50, 4), np.float32), shape)
    assets = [{"id": "icons/wedge 2K.png", "kind": "image", "path": str(shape), "name": "wedge 2K"}]
    plan = {"comments": PLAN_COMMENTS, "entries": [
        entry("g12", "place_board", 10.0, 14.0, {"pictures": [{"asset_id": "icons/wedge 2K.png", "x": 0.5, "y": 0.5, "w": 0.2}]}),
        entry("g13", "place_title", 20.0, 23.0, {"style": "banner", "text": LABEL})]}
    built = compile_plan(plan, assets, True, 25.0)
    assert [s["action"] for s in built["steps"]] == ["place_drawn", "place_drawn"]
    out = tmp_path / "round" / "round-1 - Claude.xml"
    result = apply_build(first_cut, built, out, durations, probe_size=lambda path: (1920, 1080))
    assert all(s["ok"] for s in result["steps"]), result
    placed = [decode_pathurl(f.findtext("pathurl")) for f in ET.parse(out).getroot().iter("file")
              if "drawn" in (f.findtext("pathurl") or "")]
    names = sorted(p.replace("\\", "/").split("/")[-1] for p in placed)
    # A board moves in and holds, then leaves on a cut; a banner moves in, holds and moves out. No name has
    # a digit, so Resolve reads stills as stills.
    assert names == ["board g-one-two in.mov", "board g-one-two.png",
                     "title g-one-three in.mov", "title g-one-three out.mov", "title g-one-three.png"]
    assert (tmp_path / "round" / "drawn" / "board g-one-two.png").is_file()


def test_drawn_motion_clips_have_transparency_and_the_timeline_size(tmp_path):
    from pipeline import motion
    shape = tmp_path / "wedge.png"
    render.write_picture(np.ones((40, 40, 4), np.float32), shape)
    made = motion.pieces("board", {"pictures": [{"asset_id": "w", "x": 0.5, "y": 0.5, "w": 0.2}]}, lambda i: shape,
                         50, 25.0, (1280, 720), tmp_path, "board g-one", None, False)
    # In behind the brush stroke for 0.48 s, then the still to the end: a board leaves on a hard cut.
    assert [(p.name, off, n) for p, off, n in made] == [("board g-one in.mov", 0, 12), ("board g-one.png", 12, 38)]
    import subprocess
    info = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                           "stream=width,height,pix_fmt,nb_frames", "-of", "csv=p=0", str(made[0][0])],
                          capture_output=True, text=True).stdout.strip()
    assert info.startswith("1280,720,yuva444p") and info.endswith(",12")
    first = render.read_picture(made[0][0])                    # the stroke has only begun: mostly see-through
    assert first[..., 3].mean() < 0.6
    still = render.read_picture(made[1][0])
    assert still.shape[:2] == (720, 1280) and still[..., 3].min() > 0.99


def test_a_board_state_that_continues_glides_in_without_a_wipe(tmp_path):
    from pipeline import motion
    shape = tmp_path / "wedge.png"
    render.write_picture(np.ones((40, 40, 4), np.float32), shape)
    one = {"pictures": [{"asset_id": "w", "x": 0.5, "y": 0.5, "w": 0.2}]}
    two = {"pictures": [{"asset_id": "w", "x": 0.3, "y": 0.5, "w": 0.3}], "texts": [{"text": LABEL, "x": 0.6, "y": 0.5}]}
    made = motion.pieces("board", two, lambda i: shape, 40, 25.0, (1280, 720), tmp_path, "board g-two", one, True)
    assert [p.name for p, _, _ in made] == ["board g-two in.mov", "board g-two.png"]   # continues: no exit
    first = render.read_picture(made[0][0])
    assert first[..., 3].min() > 0.99                          # a change between states is opaque throughout


def test_a_full_screen_graphic_is_stretched_over_a_sliver_of_the_presenter(tmp_path):
    # The first cut's camera cut is at 40 s (frame 1000). A board placed from 40.3 s would leave the
    # presenter on screen for 0.3 s first: the board starts at the cut instead.
    first_cut = tmp_path / "first-cut.xml"
    first_cut.write_text(FIRST_CUT, encoding="utf-8")
    shape = tmp_path / "lib" / "wedge.png"
    render.write_picture(np.ones((50, 50, 4), np.float32), shape)
    assets = [{"id": "icons/wedge.png", "kind": "image", "path": str(shape), "name": "wedge"}]
    plan = {"comments": PLAN_COMMENTS, "entries": [
        entry("g1", "place_board", 40.3, 45.0, {"pictures": [{"asset_id": "icons/wedge.png", "x": 0.5, "y": 0.5, "w": 0.2}]}),
        entry("g2", "place_title", 20.3, 23.0, {"style": "banner", "text": LABEL})]}
    out = tmp_path / "round" / "round.xml"
    apply_build(first_cut, compile_plan(plan, assets, True, 25.0), out, durations, probe_size=lambda path: (1920, 1080))
    placed = {i.findtext("name"): (int(i.findtext("start")), int(i.findtext("end")))
              for i in ET.parse(out).getroot().iter("clipitem") if str(i.get("id")).startswith("pipeline-clip-")}
    assert placed["board g-one in"][0] == 1000                # pulled back to the cut at frame 1000
    assert placed["board g-one"][1] == 1125                   # the still holds to the end: out on a cut
    assert placed["title g-two in"][0] == 508                 # text over the presenter is left where it was


def test_arabic_text_keeps_its_end_punctuation_at_the_left():
    # A colon typed at the end of an Arabic heading belongs at the left end of the line: the words
    # without it match the right-hand part of the line with it.
    plain = render.text_picture("الصفائح التكتونية", 60, render.GOLD)[..., 3]
    marked = render.text_picture("الصفائح التكتونية:", 60, render.GOLD)[..., 3]
    h = min(plain.shape[0], marked.shape[0]); w = plain.shape[1]
    assert marked.shape[1] > w
    right = np.abs(marked[:h, -w:] - plain[:h]).mean()
    left = np.abs(marked[:h, :w] - plain[:h]).mean()
    assert right < left


def test_the_whoosh_for_a_board_moves_with_the_board_when_it_is_stretched(tmp_path):
    first_cut = tmp_path / "first-cut.xml"
    first_cut.write_text(FIRST_CUT, encoding="utf-8")
    shape = tmp_path / "lib" / "wedge.png"
    render.write_picture(np.ones((50, 50, 4), np.float32), shape)
    whoosh = tmp_path / "lib" / "whoosh.wav"
    whoosh.write_bytes(b"")
    assets = [{"id": "icons/wedge.png", "kind": "image", "path": str(shape), "name": "wedge"},
              {"id": "sfx/whoosh.wav", "kind": "sound", "path": str(whoosh), "name": "whoosh"}]
    plan = {"comments": PLAN_COMMENTS, "entries": [
        entry("g1", "place_board", 40.3, 45.0, {"pictures": [{"asset_id": "icons/wedge.png", "x": 0.5, "y": 0.5, "w": 0.2}]}),
        {**entry("s1", "place_sound", 40.1, None, {"gain_db": -12}, "sfx/whoosh.wav"), "lane": "sound"}]}
    out = tmp_path / "round" / "round.xml"
    apply_build(first_cut, compile_plan(plan, assets, True, 25.0), out, lambda p: 0.8 if p.endswith(".wav") else None,
                probe_size=lambda path: (1920, 1080))
    starts = {i.findtext("name"): int(i.findtext("start")) for i in ET.parse(out).getroot().iter("clipitem")
              if str(i.get("id")).startswith("pipeline-clip-")}
    assert starts["board g-one in"] == 1000 and starts["whoosh"] == 995   # 0.2 s before the board, as planned


def test_a_preview_shows_the_timeline_with_its_graphics_and_sound(tmp_path):
    import subprocess
    from pipeline.preview import render_preview
    from pipeline.sequence import write_sequence
    cam = tmp_path / "cam.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=320x180:r=25:d=3",
                    "-f", "lavfi", "-i", "sine=f=440:d=3", "-shortest", "-pix_fmt", "yuv420p", str(cam)], check=True)
    board = tmp_path / "board.png"
    render.write_picture(np.ones((90, 160, 4), np.float32) * np.array([0, 0, 1, 1], np.float32), board)
    xml = tmp_path / "t.xml"
    write_sequence(xml, "T", 25.0, 320, 180,
                   video=[{"path": str(cam), "start_s": 0.0, "end_s": 3.0, "source_in_s": 0.0, "media_s": 3.0}],
                   audio=[{"path": str(cam), "start_s": 0.0, "end_s": 3.0, "source_in_s": 0.0, "channels": 2, "media_s": 3.0}])
    # put the board over the second second, as a round would
    from pipeline.xmeml import apply_build
    from tests.test_xmeml import build, step
    with_board = tmp_path / "r.xml"
    apply_build(xml, build(step(1, "place_clip", 1.0, 2.0, str(board))), with_board, lambda p: None,
                probe_size=lambda p: (160, 90))
    out = render_preview(with_board, tmp_path / "p.mp4")
    frame = lambda t: render.read_picture(Path(_grab(out, t, tmp_path)))
    assert frame(0.5)[90, 160, 0] > 0.8 and frame(1.5)[90, 160, 2] > 0.8     # red camera, then the blue board
    info = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(out)],
                          capture_output=True, text=True).stdout.split()
    assert info == ["video", "audio"]


def _grab(video, t, folder):
    import subprocess
    out = folder / f"f{t}.png"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", str(video), "-frames:v", "1", str(out)], check=True)
    return out


def test_a_banner_arrives_by_the_leaf_morph_and_leaves_by_it_backwards():
    # The skill: two leaves fly in from both sides, fold into one upright leaf, open into an oval and
    # stretch into the pill, the text fading in last; out is the same backwards.
    from pipeline import motion
    sprites = motion.title_sprites({"style": "banner", "text": LABEL})
    m = sprites[0].meta

    def spans(frame):
        alpha = frame[..., 3] > 0.5
        xs, ys = np.nonzero(alpha.max(axis=0))[0], np.nonzero(alpha.max(axis=1))[0]
        return xs, ((ys.max() - ys.min()) if len(ys) else 0)

    xs, _ = spans(motion.title_frame(sprites, {sprites[0].key}, 0.05))
    assert xs.min() < m["cx"] - 0.3 * 1920 and xs.max() > m["cx"] + 0.3 * 1920     # two leaves, far out at the sides
    assert not ((xs > m["cx"] - 50) & (xs < m["cx"] + 50)).any()                     # nothing yet at the centre
    xs, tall = spans(motion.title_frame(sprites, {sprites[0].key}, 0.47))
    assert xs.max() - xs.min() < 0.6 * m["h"] and tall > m["h"]                      # one narrow upright leaf
    xs, _ = spans(motion.title_frame(sprites, {sprites[0].key}, 0.6))
    assert m["h"] * 0.6 < xs.max() - xs.min() < m["w"] * 0.6                         # an oval opening sideways
    settled = motion.title_frame(sprites, {sprites[0].key}, 1.0)
    assert np.allclose(settled, motion.title_frame(sprites, set(), 1.0))             # the pill, text in
    assert np.allclose(motion.title_frame(sprites, set(), 0.4, leaving=True),
                       motion.title_frame(sprites, {sprites[0].key}, 0.6))           # out is in, backwards
    assert motion.title_frame(sprites, set(), 1.0, leaving=True)[..., 3].max() == 0


def test_text_on_the_picture_moves_for_its_measured_time(tmp_path):
    from pipeline import motion
    made = motion.pieces("title", {"style": "banner", "text": LABEL}, None, 100, 25.0, (640, 360), tmp_path,
                         "title g-one", None, False)
    assert [(p.name, off, n) for p, off, n in made] == [("title g-one in.mov", 0, 19), ("title g-one.png", 19, 63),
                                                        ("title g-one out.mov", 82, 18)]          # 0.75 s in, 0.7 s out
    made = motion.pieces("title", {"style": "tags", "items": [LABEL]}, None, 100, 25.0, (640, 360), tmp_path,
                         "title g-two", None, False)
    assert [(p.name, off, n) for p, off, n in made] == [("title g-two in.mov", 0, 8), ("title g-two.png", 8, 82),
                                                        ("title g-two out.mov", 90, 10)]          # 0.33 s in, 0.4 s out


def test_a_tag_unfurls_from_its_right_edge_showing_its_teal_back():
    from pipeline import motion
    sprites = motion.title_sprites({"style": "tags", "items": [LABEL]})
    left, top, w, h = sprites[0].meta["body"]
    half = motion.title_frame(sprites, {sprites[0].key}, 0.35)
    shown = np.nonzero(half[top + h // 2, :, 3] > 0.5)[0]
    assert shown.max() >= left + w - 3 and shown.min() > left + w * 0.2              # unrolled from the right only
    edge = half[top + 10:top + h - 10, shown.min():shown.min() + 8, :3].reshape(-1, 3).mean(axis=0)
    assert edge[1] > edge[0] + 0.2 and edge[2] > edge[0] + 0.1                       # the teal back at the rolling edge
    full = motion.title_frame(sprites, {sprites[0].key}, 1.0)
    assert np.allclose(full, motion.title_frame(sprites, set(), 1.0))


def test_a_run_of_tags_leaves_together():
    from pipeline import motion
    sprites = motion.title_sprites({"style": "tags", "items": ["الزلازل", "البراكين", "تكون الجبال"]})
    leaving = motion.title_frame(sprites, set(), 0.5, leaving=True)
    still = motion.title_frame(sprites, set(), 1.0)
    for s in sprites:                                                                # each one is rolling up at once
        left, top, w, h = s.meta["body"]
        assert leaving[top + h // 2, left + 20, 3] < 0.1 and still[top + h // 2, left + 20, 3] > 0.9
        assert leaving[top + h // 2, left + w - 20, 3] > 0.9


def test_tags_are_one_fixed_size_in_the_three_fixed_slots_the_first_at_the_right(tmp_path):
    short = render.title_layers({"style": "tags", "items": ["الأرض"]})
    long_ = render.title_layers({"style": "tags", "items": ["ثنائي كرومات الأمونيوم في المختبر"]})
    assert short[0]["meta"]["body"] == long_[0]["meta"]["body"] == (1321, 840, 484, 120)  # x 68.8 %, y 77.8 %
    run = render.title_layers({"style": "tags", "items": ["أ", "ب", "ج"]})
    assert [l["meta"]["body"][0] for l in run] == [1321, 115, 724]                   # right, then left, then middle
    v04 = render.title_layers({"style": "tags", "items": ["أ", "ب"], "slots": ["right", "middle", "left"]})
    assert [l["meta"]["body"][0] for l in v04] == [1321, 724]
    p = picture(render.render_title({"style": "tags", "items": ["الأرض"]}, tmp_path / "tag.png"))
    body = p[848:952, 1330:1797]
    yellow = (np.abs(body[..., 0] - 0xFA / 255) < 0.08) & (np.abs(body[..., 1] - 0xD4 / 255) < 0.1) & (body[..., 2] < 0.25)
    assert yellow.mean() > 0.6                                                        # fill about #FAD41A
    assert (p[900, 1321 - 12:1321 - 2, 3] < 0.05).all()                              # no outline round its left side
    with pytest.raises(ValueError):
        render.title_layers({"style": "tags", "items": ["أ", "ب", "ج", "د"]})


def test_a_banner_is_45_to_57_percent_wide_with_its_bottom_low_and_a_blue_arrow_for_a_relation(tmp_path):
    short = render.title_layers({"style": "banner", "text": "الأرض"})[0]["meta"]
    assert abs(short["w"] - 0.45 * 1920) <= 1
    assert 140 <= short["h"] <= 180 and 0.88 <= (short["cy"] + short["h"] / 2) / 1080 <= 0.93
    long_ = render.title_layers({"style": "banner", "text": "انقراض معظم الديناصورات غير الطيرية " * 3})[0]["meta"]
    assert long_["w"] <= 0.57 * 1920 + 1
    p = picture(render.render_title({"style": "banner", "text": "الكويكب ← ضخم جداً"}, tmp_path / "b.png"))
    band = p[860:960, 600:1320, :3]
    blue = (band[..., 2] > 0.6) & (band[..., 0] < 0.35) & (band[..., 1] < 0.45)
    assert blue.sum() > 150                                                           # the hand-drawn blue arrow


def test_board_text_uses_the_measured_colours():
    green = render.text_element({"style": "heading", "text": LABEL, "colour": "green", "underline": False})
    assert np.allclose(green[green[..., 3] > 0.9][:, :3].mean(axis=0) * 255, (0x6A, 0xFB, 0x03), atol=12)
    gold = render.text_element({"style": "heading", "text": LABEL, "underline": False})
    assert np.allclose(gold[gold[..., 3] > 0.9][:, :3].mean(axis=0) * 255, (0xFA, 0xCC, 0x6A), atol=12)
    rich = render.text_element({"style": "rich", "text": "تفسير أو فكرة مبدئية مبنية", "keys": ["فكرة مبدئية"]})
    solid = rich[rich[..., 3] > 0.9][:, :3]
    is_green = (solid[:, 1] > 0.8) & (solid[:, 0] < 0.3)
    assert 0.2 < is_green.mean() < 0.7                                                # key words green, the rest white


def _strokes_present(spec):
    return [layer["key"][1] for layer in render.board_layers(spec) if layer["key"][0] == "stroke"]


def test_a_tree_board_has_a_heading_an_underline_and_one_arrow_per_branch_in_fixed_places(tmp_path):
    shape = tmp_path / "plates.png"
    render.write_picture(np.ones((60, 100, 4), np.float32) * np.array([1.0, 0.0, 0.0, 1.0], np.float32), shape)
    one = {"layout": "tree", "heading": "حركة الصفائح التكتونية", "slots": 3,
           "branches": [{"text": "حركة تقاربية", "picture": "plates", "path": str(shape)}]}
    three = {**one, "branches": one["branches"] + [{"text": "حركة تباعدية"}, {"text": "حركة تطاحنية\n(انزلاقية)"}]}
    assert _strokes_present(one) == ["line", "arrow"]
    assert _strokes_present(three) == ["line", "arrow", "arrow", "arrow"]
    first = {l["key"]: (l["left"], l["top"]) for l in render.board_layers(one)}
    later = {l["key"]: (l["left"], l["top"]) for l in render.board_layers(three)}
    assert all(later[k] == v for k, v in first.items())                               # nothing moves as branches come
    p = picture(render.render_board(three, tmp_path / "tree.png"))
    heading = p[200:265, 700:1220, :3].reshape(-1, 3)
    assert ((heading[:, 1] > 0.85) & (heading[:, 0] < 0.6) & (heading[:, 2] < 0.3)).sum() > 500   # green heading
    term = p[510:580, 1300:1600, :3].reshape(-1, 3)
    assert ((np.abs(term[:, 0] - 0xFA / 255) < 0.06) & (np.abs(term[:, 1] - 0xB4 / 255) < 0.08)).sum() > 300  # orange-gold
    assert p[756, 1450, 0] > 0.9 and p[756, 1450, 1] < 0.1                            # the first branch's picture, right


def test_a_definition_board_and_a_list_board(tmp_path):
    definition = {"layout": "definition", "heading": "الفرضية", "lines": ["تفسير أو فكرة مبدئية"],
                  "keys": ["فكرة مبدئية"], "relation": {"from": "النظرية العلمية", "to": "أقوى", "circle": True}}
    assert sorted(_strokes_present(definition)) == ["arrow", "circle", "line"]
    texts = [l["key"][2] for l in render.board_layers(definition) if l["key"][0] == "text"]
    assert texts == ["الفرضية", "تفسير أو فكرة مبدئية", "النظرية العلمية", "أقوى"]
    listed = {"layout": "list", "heading": "دور البراكين:", "items": ["تكوين سهول", "تكوين جزر"]}
    layers = [l for l in render.board_layers(listed) if l["key"][0] == "text"]
    rights = [l["left"] + l["rgba"].shape[1] for l in layers]
    assert max(rights) - min(rights) < 12                                             # right-aligned
    assert layers[2]["top"] > layers[1]["top"]                                        # one under the other
    p = picture(render.render_board(listed, tmp_path / "list.png"))
    line = p[380:450, 1300:1650, :3].reshape(-1, 3)
    assert ((np.abs(line[:, 0] - 0xFA / 255) < 0.06) & (np.abs(line[:, 1] - 0xB4 / 255) < 0.08)).sum() > 200


def test_new_arrows_draw_on_and_new_text_fades_in_between_board_states():
    from pipeline import motion
    one = {"layout": "tree", "heading": "حركة الصفائح", "slots": 2, "branches": []}
    two = {**one, "branches": [{"text": "حركة تقاربية"}]}
    b = motion.board_sprites(two, None)
    arrow = next(s for s in b if s.key[1] == "arrow")
    half = motion._drawn_on(arrow, 0.5)[..., 3]
    (x0, y0), _ = arrow.meta["draw"]
    assert 0 < half.sum() < arrow.rgba[..., 3].sum() * 0.75                          # part of it drawn
    r, c = round(y0 - arrow.top), round(x0 - arrow.left)
    assert half[max(r - 4, 0):r + 5, max(c - 4, 0):c + 5].max() > 0.5                # from its start
    a = motion.board_sprites(one, None)
    term = next(s for s in b if s.key[0] == "text" and s.key[2] == "حركة تقاربية")
    frame = motion.change_frame(a, b, 0.5)
    left, top = round(term.left), round(term.top)
    region = frame[top:top + term.rgba.shape[0], left:left + term.rgba.shape[1], :3]
    settled = motion.board_frame(b)[top:top + term.rgba.shape[0], left:left + term.rgba.shape[1], :3]
    plate = motion.board_frame(a)[top:top + term.rgba.shape[0], left:left + term.rgba.shape[1], :3]
    assert np.abs(region - plate).sum() < np.abs(settled - plate).sum()               # half faded in, in its place


def test_banners_and_tags_go_above_b_roll_placed_in_the_same_round(tmp_path):
    first_cut = tmp_path / "first-cut.xml"
    first_cut.write_text(FIRST_CUT, encoding="utf-8")
    clip = tmp_path / "lib" / "atom.mov"
    clip.parent.mkdir(parents=True)
    clip.write_bytes(b"")
    assets = [{"id": "vfx/atom.mov", "kind": "shot", "path": str(clip), "name": "atom"}]
    # the title comes first in the plan, the B-roll it captions second
    plan = {"comments": PLAN_COMMENTS, "entries": [
        entry("g1", "place_title", 20.0, 24.0, {"style": "tags", "items": ["برلين"]}),
        entry("g2", "place_shot", 19.0, 25.0, {}, "vfx/atom.mov")]}
    out = tmp_path / "round" / "round.xml"
    result = apply_build(first_cut, compile_plan(plan, assets, True, 25.0), out, lambda p: 6.0,
                         probe_size=lambda path: (1920, 1080))
    assert all(s["ok"] for s in result["steps"]), result
    tracks = ET.parse(out).getroot().find("sequence/media/video").findall("track")
    where = {i.findtext("name"): n for n, t in enumerate(tracks) for i in t.findall("clipitem")}
    assert where["title g-one in"] > where["atom"] and where["title g-one"] > where["atom"]


def test_a_preview_can_show_the_cameras_through_their_look(tmp_path):
    import subprocess
    from pipeline import grade
    from pipeline.preview import render_preview
    from pipeline.sequence import write_sequence
    cam = tmp_path / "cam.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x808080:s=320x180:r=25:d=1",
                    "-pix_fmt", "yuv420p", str(cam)], check=True)
    looks = tmp_path / "looks"
    grade.write_cube(looks / "cam.cube", dict(grade.IDENTITY, db=40.0), size=9)    # pushes grey to yellow
    xml = tmp_path / "t.xml"
    write_sequence(xml, "T", 25.0, 320, 180,
                   video=[{"path": str(cam), "start_s": 0.0, "end_s": 1.0, "source_in_s": 0.0, "media_s": 1.0}], audio=[])
    plain = render.read_picture(Path(_grab(render_preview(xml, tmp_path / "a.mp4"), 0.5, tmp_path)))
    graded = render.read_picture(Path(_grab(render_preview(xml, tmp_path / "b.mp4", lut=looks), 0.5, tmp_path)))
    assert abs(plain[90, 160, 0] - plain[90, 160, 2]) < 0.05
    assert graded[90, 160, 0] - graded[90, 160, 2] > 0.2


def test_text_boards_and_tag_runs_are_checked_before_anything_is_drawn():
    good = [
        entry("g1", "place_board", 1.0, 2.0, {"layout": "tree", "heading": "حركة الصفائح", "slots": 3,
                                               "branches": [{"text": "حركة تقاربية", "picture": "icons/2.png"}]}),
        entry("g2", "place_board", 2.0, 3.0, {"layout": "definition", "heading": "الفرضية", "lines": ["تفسير"],
                                               "keys": ["تفسير"], "relation": {"from": "النظرية", "to": "أقوى", "circle": True}}),
        entry("g3", "place_board", 3.0, 4.0, {"layout": "list", "heading": "دور البراكين:", "items": ["تكوين سهول"]}),
        entry("g4", "place_title", 4.0, 5.0, {"style": "tags", "items": ["أ", "ب"], "slots": ["right", "middle"]})]
    assert validate_plan({"comments": PLAN_COMMENTS, "entries": good}, {"c1"}, {"icons/2.png"}, 60.0) == []
    bad = [
        entry("g1", "place_board", 1.0, 2.0, {"layout": "spiral", "heading": "x"}),
        entry("g2", "place_board", 2.0, 3.0, {"layout": "tree", "heading": "x", "slots": 2,
                                               "branches": [{"text": "a"}, {"text": "b"}, {"text": "c"}]}),
        entry("g3", "place_board", 3.0, 4.0, {"layout": "tree", "branches": [{"text": "a", "picture": "nope.png"}]}),
        entry("g4", "place_board", 4.0, 5.0, {"layout": "list", "heading": "x", "items": ["a"] * 7}),
        entry("g5", "place_board", 5.0, 6.0, {"layout": "definition", "heading": "x", "heading_colour": "pink"}),
        entry("g6", "place_title", 6.0, 7.0, {"style": "tags", "items": ["a", "b", "c", "d"]}),
        entry("g7", "place_title", 7.0, 8.0, {"style": "tags", "items": ["a", "b"], "slots": ["left", "right"]}),
        entry("g8", "place_board", 8.0, 9.0, {"layout": "list"})]
    errors = validate_plan({"comments": PLAN_COMMENTS, "entries": bad}, {"c1"}, {"icons/2.png"}, 60.0)
    for eid, words in (("g1", "layout spiral"), ("g2", "at most 2"), ("g3", "nope.png"), ("g4", "at most 6"),
                       ("g5", "heading_colour"), ("g6", "at most three"), ("g7", "right slot"),
                       ("g8", "at least one")):
        assert any(eid in e and words in e for e in errors), (eid, errors)


def test_a_tree_branch_picture_gets_its_file_from_the_catalog(tmp_path):
    shape = tmp_path / "lib" / "plates.png"
    render.write_picture(np.ones((20, 20, 4), np.float32), shape)
    assets = [{"id": "icons/plates.png", "kind": "image", "path": str(shape), "name": "plates"}]
    plan = {"comments": PLAN_COMMENTS, "entries": [entry("g1", "place_board", 1.0, 2.0, {
        "layout": "tree", "heading": "حركة", "branches": [{"text": "تقاربية", "picture": "icons/plates.png"}]})]}
    step = compile_plan(plan, assets, True, 25.0)["steps"][0]
    assert step["params"]["branches"][0]["path"] == str(shape)
    pictures = render.expand_layout(step["params"])["pictures"]
    assert pictures[0]["asset_id"] == "icons/plates.png" and pictures[0]["path"] == str(shape)


def test_a_banner_and_tags_cannot_be_up_at_once_they_share_the_bottom_of_the_frame():
    plan = {"comments": PLAN_COMMENTS, "entries": [
        entry("g1", "place_title", 10.0, 14.0, {"style": "tags", "items": ["برلين"]}),
        entry("g2", "place_title", 14.0, 16.0, {"style": "tags", "items": ["برلين", "عام 1912"]}),   # the run goes on
        entry("g3", "place_title", 15.0, 19.0, {"style": "banner", "text": "كيف تتحرك القارات؟"})]}
    errors = validate_plan(plan, {"c1"}, set(), 60.0)
    assert len(errors) == 1 and "g3" in errors[0] and "bottom of the frame" in errors[0]
