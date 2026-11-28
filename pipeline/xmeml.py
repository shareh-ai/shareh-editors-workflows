"""The timeline file: Final Cut Pro XML, which Premiere imports and exports.

The pipeline never operates Premiere. It reads the first cut from an XML timeline and
writes a new XML timeline with the edits made. The editor imports that file in Premiere.

Cuts, and placing images, shots and sounds, are written into the timeline itself.
What this format cannot carry (motion graphics templates, looks) becomes a marker at
the right time, saying exactly what to drop there.
"""

import copy
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import quote, unquote

from pipeline.job import open_job, read_json, utf8_stdout, write_json

HEADER = '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n'
NOT_A_TIMELINE = "not a Final Cut Pro XML timeline (in Premiere: File > Export > Final Cut Pro XML)"


# ------------------------------------------------------------------ paths

def encode_pathurl(path: str) -> str:
    text = str(path).replace("\\", "/")
    if text.startswith("//"):                               # a network share: //server/share/file
        return "file:" + quote(text, safe="/")
    if re.match(r"^[A-Za-z]:", text):
        return "file://localhost/" + quote(text, safe="/")
    if text.startswith("/"):
        return "file://localhost" + quote(text, safe="/")
    return encode_pathurl(str(Path(text).resolve()))        # relative: Premiere needs the whole path


def decode_pathurl(url: str) -> str:
    text = unquote(url)
    if text.startswith("file://localhost"):
        text = text[len("file://localhost"):]
    elif text.startswith("file:///"):
        text = text[len("file://"):]
    elif text.startswith("file://"):                        # file://server/share/file
        return "//" + text[len("file://"):]
    return text[1:] if re.match(r"^/[A-Za-z]:", text) else text


def declared_rate(fps: float) -> tuple[int, bool, float]:
    """How a frame rate is written in the timeline: (timebase, ntsc, the exact rate that pair means).

    A timeline can only state a whole timebase, optionally NTSC (x 1000/1001). Frames must be
    counted at that stated rate, or every time read back from the file drifts.
    """
    timebase = max(round(fps), 1)
    ntsc = abs(fps - timebase * 1000 / 1001) < 0.02
    return timebase, ntsc, timebase * 1000 / 1001 if ntsc else float(timebase)


# ------------------------------------------------------------------ reading

def _load(xml_path: Path) -> tuple[ET.ElementTree, ET.Element]:
    try:
        tree = ET.parse(xml_path)
    except ET.ParseError:
        raise ValueError(f"{xml_path} is {NOT_A_TIMELINE}") from None
    sequence = tree.getroot().find("sequence") if tree.getroot().tag == "xmeml" else None
    if sequence is None or sequence.find("media") is None:
        raise ValueError(f"{xml_path} is {NOT_A_TIMELINE}")
    return tree, sequence


def _fps(sequence: ET.Element) -> float:
    try:
        timebase = float(sequence.findtext("rate/timebase"))
    except (TypeError, ValueError):
        raise ValueError("the timeline does not say its frame rate") from None
    ntsc = (sequence.findtext("rate/ntsc") or "FALSE").strip().upper() == "TRUE"
    return timebase * 1000 / 1001 if ntsc else timebase


def _tracks(sequence: ET.Element, kind: str) -> list[ET.Element]:
    section = sequence.find(f"media/{kind}")
    return [] if section is None else section.findall("track")


def _int(item: ET.Element, tag: str) -> int:
    try:
        return int(float(item.findtext(tag)))
    except (TypeError, ValueError):
        return -1


def _set(item: ET.Element, tag: str, value: int) -> None:
    node = item.find(tag)
    if node is None:
        node = ET.SubElement(item, tag)
    node.text = str(int(value))


def _edges(item: ET.Element) -> tuple[int, int]:
    """A clip's start and end in frames. Beside a transition one of them is written as -1;
    it is worked out from the other and the clip's length."""
    start, end = _int(item, "start"), _int(item, "end")
    length = max(_int(item, "out") - _int(item, "in"), 0)
    if start < 0 <= end:
        start = end - length
    elif end < 0 <= start:
        end = start + length
    return start, end


def read_timeline(xml_path: Path) -> dict:
    """The first cut as timeline.json: tracks, clips, source files, times in seconds."""
    _tree, sequence = _load(Path(xml_path))
    fps = _fps(sequence)
    paths = {f.get("id"): decode_pathurl(f.findtext("pathurl"))
             for f in sequence.iter("file") if f.get("id") and f.findtext("pathurl")}

    tracks = []
    for kind, letter in (("video", "V"), ("audio", "A")):
        for number, track in enumerate(_tracks(sequence, kind), start=1):
            clips = []
            previous_end = 0
            for item in track.findall("clipitem"):
                in_, out = _int(item, "in"), _int(item, "out")
                start, end = _edges(item)
                if start < 0:                     # neither edge is written: it follows the clip before it
                    start, end = previous_end, previous_end + max(out - in_, 0)
                previous_end = end
                file = item.find("file")
                source = paths.get(file.get("id"), "") if file is not None else ""
                clips.append({"name": item.findtext("name") or "", "start_s": start / fps, "end_s": end / fps,
                              "source_path": source, "source_in_s": in_ / fps, "source_out_s": out / fps})
            tracks.append({"id": f"{letter}{number}", "kind": kind, "clips": clips})

    duration = _int(sequence, "duration")
    if duration < 0:
        duration = max((round(c["end_s"] * fps) for t in tracks for c in t["clips"]), default=0)
    return {"name": sequence.findtext("name") or "", "fps": fps, "duration_s": duration / fps, "tracks": tracks}


# ------------------------------------------------------------------ cutting

def _unique_id(base: str, used: set[str]) -> str:
    n = 2
    while f"{base}-part{n}" in used:
        n += 1
    used.add(f"{base}-part{n}")
    return f"{base}-part{n}"


def _rehome_file(sequence: ET.Element, removed: ET.Element) -> None:
    """If the clip being removed is the one that describes its file, hand the description to another
    clip that uses the same file. Otherwise that file's path would vanish from the timeline."""
    file = removed.find("file")
    if file is None or not file.get("id") or not len(file):
        return
    for other in sequence.iter("clipitem"):
        other_file = other.find("file")
        if other is not removed and other_file is not None and other_file.get("id") == file.get("id") \
                and not len(other_file):
            for child in list(file):
                other_file.append(child)
            return


def _remove_range(sequence: ET.Element, a: int, b: int, used_ids: set[str]) -> None:
    """Cut frames a..b out of every track and close the gap."""
    removed = b - a
    second_half: dict[str, str] = {}
    new_pieces: list[ET.Element] = []
    through = f"the cut at frame {a} goes through a transition; remove the transition first"

    for kind in ("video", "audio"):
        for track in _tracks(sequence, kind):
            for transition in track.findall("transitionitem"):
                if _int(transition, "start") < b and _int(transition, "end") > a:
                    raise ValueError(through)
            for item in list(track.findall("clipitem")):
                start, end = _edges(item)
                in_ = _int(item, "in")
                if start < 0 or end < 0:
                    raise ValueError(f"a clip on this timeline has no readable position; {through}")
                if end <= a or start >= b:
                    continue
                if start >= a and end <= b:                       # wholly inside: gone
                    track.remove(item)
                    _rehome_file(sequence, item)
                elif start < a and end > b:                       # cut from the middle: two pieces
                    piece = copy.deepcopy(item)
                    new_id = _unique_id(item.get("id") or "clipitem", used_ids)
                    second_half[item.get("id")] = new_id
                    piece.set("id", new_id)
                    file = piece.find("file")
                    if file is not None and file.get("id"):       # the first piece already describes the file
                        for child in list(file):
                            file.remove(child)
                    _set(piece, "start", b)                       # its end stays as written, -1 included
                    _set(piece, "in", in_ + (b - start))
                    _set(item, "end", a)                          # its start stays as written
                    _set(item, "out", in_ + (a - start))
                    track.insert(list(track).index(item) + 1, piece)
                    new_pieces.append(piece)
                elif start < a:                                   # loses its tail
                    _set(item, "end", a)
                    _set(item, "out", in_ + (a - start))
                else:                                             # loses its head
                    _set(item, "start", b)
                    _set(item, "in", in_ + (b - start))

    for piece in new_pieces:                                      # second pieces link to second pieces
        for ref in piece.iter("linkclipref"):
            if ref.text in second_half:
                ref.text = second_half[ref.text]

    for kind in ("video", "audio"):
        for track in _tracks(sequence, kind):
            for item in track.findall("clipitem"):
                if _edges(item)[0] >= b:
                    for tag in ("start", "end"):                  # an edge written as -1 stays -1
                        if _int(item, tag) >= 0:
                            _set(item, tag, _int(item, tag) - removed)
            for transition in track.findall("transitionitem"):
                if _int(transition, "start") >= b:
                    _set(transition, "start", _int(transition, "start") - removed)
                    _set(transition, "end", _int(transition, "end") - removed)
    for marker in sequence.findall("marker"):
        for tag in ("in", "out"):
            value = _int(marker, tag)
            if value >= b:
                _set(marker, tag, value - removed)
            elif value > a:
                _set(marker, tag, a)
    if _int(sequence, "duration") >= 0:
        _set(sequence, "duration", _int(sequence, "duration") - removed)


# ------------------------------------------------------------------ placing

class _NewTracks:
    """New tracks above the editor's own, one more whenever two placements would overlap."""

    def __init__(self, sequence: ET.Element, kind: str):
        section = sequence.find(f"media/{kind}")
        if section is None:
            section = ET.SubElement(sequence.find("media"), kind)
        self.section = section
        self.lanes: list[tuple[ET.Element, list[tuple[int, int]]]] = []

    def track_for(self, start: int, end: int) -> ET.Element:
        for track, spans in self.lanes:
            if all(end <= s or start >= e for s, e in spans):
                spans.append((start, end))
                return track
        track = ET.SubElement(self.section, "track")
        self.lanes.append((track, [(start, end)]))
        return track


def _path_key(path: str) -> str:
    return str(path).replace("\\", "/").lower()


def _file_element(clipitem: ET.Element, path: str, kind: str, frames: int, files: dict[str, str],
                  sequence: ET.Element, size: tuple[int, int] | None = None) -> None:
    key = _path_key(path)
    if key in files:
        ET.SubElement(clipitem, "file", {"id": files[key]})
        return
    taken = {f.get("id") for f in sequence.iter("file")}
    number = 1
    while f"pipeline-file-{number}" in taken:
        number += 1
    file_id = f"pipeline-file-{number}"
    files[key] = file_id
    file = ET.SubElement(clipitem, "file", {"id": file_id})
    ET.SubElement(file, "name").text = Path(path.replace("\\", "/")).name
    ET.SubElement(file, "pathurl").text = encode_pathurl(path)
    rate = sequence.find("rate")
    if rate is not None:
        file.append(copy.deepcopy(rate))
    ET.SubElement(file, "duration").text = str(frames)
    media = ET.SubElement(file, "media")
    section = ET.SubElement(media, kind)
    if size:
        characteristics = ET.SubElement(section, "samplecharacteristics")
        ET.SubElement(characteristics, "width").text = str(size[0])
        ET.SubElement(characteristics, "height").text = str(size[1])


def _frame_size(sequence: ET.Element) -> tuple[int, int] | None:
    try:
        base = "media/video/format/samplecharacteristics/"
        width, height = int(sequence.findtext(base + "width")), int(sequence.findtext(base + "height"))
    except (TypeError, ValueError):
        return None
    return (width, height) if width > 0 and height > 0 else None


def scale_percent(size: tuple[int, int], frame: tuple[int, int]) -> float:
    """The scale at which the whole picture is visible and touches the frame on at least two sides."""
    return round(min(frame[0] / size[0], frame[1] / size[1]) * 100, 2)


def add_scale(item: ET.Element, percent: float) -> None:
    if abs(percent - 100) < 0.5:
        return
    effect = ET.SubElement(ET.SubElement(item, "filter"), "effect")
    for tag, text in (("name", "Basic Motion"), ("effectid", "basic"), ("effectcategory", "motion"),
                      ("effecttype", "motion"), ("mediatype", "video")):
        ET.SubElement(effect, tag).text = text
    parameter = ET.SubElement(effect, "parameter")
    ET.SubElement(parameter, "parameterid").text = "scale"
    ET.SubElement(parameter, "name").text = "Scale"
    ET.SubElement(parameter, "valuemin").text = "0"
    ET.SubElement(parameter, "valuemax").text = "1000"
    ET.SubElement(parameter, "value").text = f"{percent:g}"


def _scale_to_fit(item: ET.Element, size: tuple[int, int], frame: tuple[int, int]) -> None:
    """Fit a picture to the frame. One with the frame's own shape gets no scale at all: DaVinci Resolve
    already fits every clip to the timeline, and a scale written here would shrink it a second time
    (a 1920x1080 board in a 1280x720 timeline showed at two thirds of the screen)."""
    if size[0] * frame[1] and abs(size[0] / size[1] - frame[0] / frame[1]) < 0.01:
        return
    add_scale(item, scale_percent(size, frame))


STILL_TYPES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".psd", ".bmp", ".tga", ".exr", ".dpx"}
DIGIT_WORDS = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")


def still_name(name: str) -> str:
    """A still's file name with no digits in it.

    DaVinci Resolve reads a still whose name holds a number as one frame of a numbered image
    sequence ("plate_2K.png" as frame 2 of "plate_#K.png"), asks for frames that do not exist,
    and shows the picture as missing. A short number becomes words ("2" -> "two", "12" -> "one-two");
    a longer one (a date) or a word mixing letters and digits ("7f06b119", "2K") is a tag and is dropped."""
    stem, suffix = Path(name).stem, Path(name).suffix
    words = []
    dated = any(len(run) > 2 for run in re.findall(r"\d+", stem))      # "2026-11-05": a date, not a label
    for word in re.split(r"([ _\-]+)", stem.replace("…", "-")):
        if re.fullmatch(r"[ _\-]+", word):
            words.append(word)
        elif word.isdigit() and len(word) <= 2 and not dated:
            words.append("-".join(DIGIT_WORDS[int(d)] for d in word))
        elif re.search(r"\d", word):
            continue
        else:
            words.append(word)
    clean = re.sub(r"[ _\-]{2,}", lambda m: m.group(0)[0], "".join(words)).strip(" _-")
    return (clean or "still") + suffix


def _spelled(text: str) -> str:
    """Digits as words, so a drawn picture's name never looks like a frame of an image sequence."""
    return "-".join(DIGIT_WORDS[int(c)] if c.isdigit() else c for c in text).replace("--", "-")


def _drawn_links(steps: list[dict], fps: float) -> dict:
    """For each drawn step: the spec of the step it continues (the same board, or the same run of tags),
    and whether the next one continues it. A board that continues glides into its next state instead
    of leaving and coming back."""
    drawn = sorted((s for s in steps if s.get("action") == "place_drawn" and s.get("end_s") is not None),
                   key=lambda s: s["start_s"])
    links = {}
    for i, step in enumerate(drawn):
        key = (step.get("entry_ids") or [""])[0]
        def joins(a, b):
            if a.get("kind") != b.get("kind") or abs(a["end_s"] - b["start_s"]) > 1.5 / fps:
                return False
            if a.get("kind") == "title":                         # only a run of tags builds on itself
                return (a.get("params") or {}).get("style") == "tags" == (b.get("params") or {}).get("style")
            return True
        before = next((d for d in drawn if d is not step and joins(d, step)), None)
        after = next((d for d in drawn if d is not step and joins(step, d)), None)
        links[key] = ((before.get("params") if before else None), after is not None)
    return links


def _titles_on_top(titles: "_NewTracks") -> None:
    """Banners and tags go over the presenter and over full-screen B-roll placed in the same round (a
    caption, a tag naming what is shown): their tracks go above every other video track, whatever order
    the steps came in, so B-roll never hides them."""
    for track, _spans in titles.lanes:
        titles.section.remove(track)
        titles.section.append(track)


def _place_drawn(sequence, video, step, links, fps, probe, files, counter, probe_size, folder) -> str:
    """Draw one board state or title, with its motion (see pipeline.motion), and place its pieces: an
    entrance clip, a still, and for a banner or tag an exit clip (a board leaves on a cut)."""
    from pipeline import motion

    if step.get("end_s") is None:
        raise ValueError("a drawn picture needs an end time")
    from pipeline import render

    entry = (step.get("entry_ids") or ["drawn"])[0]
    before, continues = links.get(entry, (None, False))
    params = step.get("params") or {}
    paths = {p.get("asset_id"): p.get("path") for p in render.expand_layout(params).get("pictures", [])}
    def resolve(asset_id):
        if not paths.get(asset_id):
            raise ValueError(f"board picture {asset_id} has no file")
        return paths[asset_id]
    if before:
        paths.update({p.get("asset_id"): p.get("path") for p in render.expand_layout(before).get("pictures", [])
                      if p.get("path")})
    frame = _frame_size(sequence) or (1920, 1080)
    first, last = round(step["start_s"] * fps), round(step["end_s"] * fps)
    made = motion.pieces(step.get("kind", "board"), params, resolve, last - first, fps, frame, folder,
                         f"{step.get('kind', 'drawn')} {_spelled(entry)}", before, continues)
    notes = []
    for path, offset, length in made:
        piece = {**step, "path": str(path), "params": {},
                 "start_s": (first + offset) / fps, "end_s": (first + offset + length) / fps}
        note = _place(sequence, video, "video", piece, fps, probe, files, counter, probe_size)
        if note:
            notes.append(note)
    return "; ".join(sorted(set(notes)))


def draw_step(step: dict, folder: Path) -> Path:
    """Draw a board state or a title for one step (see pipeline.render) and return the picture."""
    from pipeline import render

    entry = (step.get("entry_ids") or ["drawn"])[0]
    out = Path(folder) / f"{step.get('kind', 'drawn')} {_spelled(entry)}.png"
    params = step.get("params") or {}
    if step.get("kind") == "board":
        paths = {p.get("asset_id"): p.get("path") for p in render.expand_layout(params).get("pictures", [])}
        def resolve(asset_id):
            path = paths.get(asset_id)
            if not path:
                raise ValueError(f"board picture {asset_id} has no file")
            return path
        return render.render_board(params, out, resolve)
    return render.render_title(params, out)


def _same_picture(a: Path, b: Path) -> bool:
    try:
        return os.path.samefile(a, b) or (a.stat().st_size == b.stat().st_size and a.read_bytes() == b.read_bytes())
    except OSError:
        return False


def safe_still(path: str, folder: Path) -> str:
    """The path to place for a still: itself when its name is safe, otherwise a linked copy
    (a hard link on the same drive, a copy elsewhere) under a digit-free name in `folder`."""
    source = Path(path)
    if source.suffix.lower() not in STILL_TYPES or not re.search(r"\d", source.name) or not source.is_file():
        return path                                          # a missing file is reported by the placement
    folder.mkdir(parents=True, exist_ok=True)
    stem, suffix = Path(still_name(source.name)).stem, source.suffix
    for tag in ("", " b", " c", " d", " e", " f", " g", " h", " i", " j", " k"):
        target = folder / f"{stem}{tag}{suffix}"
        if target.exists():
            if _same_picture(source, target):
                return str(target)
            continue                                         # another picture already took this name
        try:
            os.link(source, target)
        except OSError:
            shutil.copyfile(source, target)
        return str(target)
    raise ValueError(f"too many different pictures are named like {source.name}")


FLASH_S = 0.5     # a stretch of the presenter shorter than this between a camera cut and a full-screen graphic


def _cover_flashes(sequence: ET.Element, fps: float, probe) -> None:
    """Stretch a full-screen graphic (a board state or a B-roll shot this round placed) over a sliver of
    the presenter left between it and a camera cut: half a second of him flashing on screen looks like
    a mistake. A banner or tag is not full-screen and is left alone, whether it sits over the presenter or
    over B-roll: it keeps its own times."""
    tracks = sequence.find("media/video").findall("track") if sequence.find("media/video") is not None else []
    if len(tracks) < 2:
        return
    cuts = sorted({_int(item, edge) for item in tracks[0].findall("clipitem") for edge in ("start", "end")} - {-1})
    limit = round(FLASH_S * fps)
    moves: list[tuple[int, int]] = []                       # (old edge, new edge) of each stretched graphic
    for track in tracks[1:]:
        items = [i for i in track.findall("clipitem") if str(i.get("id", "")).startswith("pipeline-clip-")
                 and not (i.findtext("name") or "").startswith("title ")]
        taken = sorted((_int(i, "start"), _int(i, "end")) for i in track.findall("clipitem"))
        for item in items:
            start, end, first, last = (_int(item, t) for t in ("start", "end", "in", "out"))
            file = item.find("file")
            path = next((decode_pathurl(f.findtext("pathurl")) for f in sequence.iter("file")
                         if f.get("id") == (file.get("id") if file is not None else None) and f.findtext("pathurl")), "")
            still = Path(path).suffix.lower() in STILL_TYPES
            # Only the outer edges of a graphic touch the presenter: a piece that follows or leads
            # another piece on its track has nothing of him showing at that edge.
            joined_before = any(_int(i, "end") == start for i in track.findall("clipitem") if i is not item)
            joined_after = any(_int(i, "start") == end for i in track.findall("clipitem") if i is not item)
            before = [] if joined_before else [c for c in cuts if 0 < start - c < limit]
            if before:
                gap = start - max(before)
                free = all(not (s < start and e > start - gap) for s, e in taken if (s, e) != (start, end))
                drawn_in = (item.findtext("name") or "").endswith(" in")
                if free and drawn_in:
                    # A drawn entrance has no frames before its first: move it whole, and let the
                    # still after it start that much sooner.
                    follower = next((i for i in track.findall("clipitem") if _int(i, "start") == end), None)
                    moves.append((start, start - gap))
                    _set(item, "start", start - gap)
                    _set(item, "end", end - gap)
                    if follower is not None:
                        _set(follower, "start", end - gap)
                        _set(follower, "out", _int(follower, "out") + gap)
                    start, end = start - gap, end - gap
                elif free and (still or first >= gap):
                    moves.append((start, start - gap))
                    _set(item, "start", start - gap)
                    if still:
                        _set(item, "out", last + gap)
                    else:
                        _set(item, "in", first - gap)
                    start = start - gap
            after = [] if joined_after else [c for c in cuts if 0 < c - end < limit]
            if after:
                gap = min(after) - end
                free = all(not (s < end + gap and e > end) for s, e in taken if (s, e) != (start, end))
                length = None
                if not still:
                    file = item.find("file")
                    path = next((decode_pathurl(f.findtext("pathurl")) for f in sequence.iter("file")
                                 if f.get("id") == (file.get("id") if file is not None else None) and f.findtext("pathurl")), None)
                    seconds = probe(path) if path else None
                    length = round(seconds * fps) if seconds else None
                drawn_out = (item.findtext("name") or "").endswith(" out")
                if free and drawn_out:
                    # A drawn exit has no frames after its last: move it whole, and let the still
                    # before it hold that much longer.
                    leader = next((i for i in track.findall("clipitem") if _int(i, "end") == start), None)
                    moves.append((end, end + gap))
                    _set(item, "start", start + gap)
                    _set(item, "end", end + gap)
                    if leader is not None:
                        _set(leader, "end", start + gap)
                        _set(leader, "out", _int(leader, "out") + gap)
                elif free and (still or (length is not None and _int(item, "out") + gap <= length)):
                    moves.append((end, end + gap))
                    _set(item, "end", end + gap)
                    _set(item, "out", _int(item, "out") + gap)


    # A sound placed for a picture change (a whoosh just before it) moves with the change.
    audio = sequence.find("media/audio")
    for track in audio.findall("track") if audio is not None else []:
        for item in track.findall("clipitem"):
            if not str(item.get("id", "")).startswith("pipeline-clip-"):
                continue
            start, end = _int(item, "start"), _int(item, "end")
            for old, new in moves:
                if 0 <= old - start <= limit:
                    _set(item, "start", start + new - old)
                    _set(item, "end", end + new - old)
                    break


def _settle_lengths(sequence: ET.Element) -> None:
    """Make every file's stated length cover every clip that uses it. Resolve takes a file's length
    from the timeline: a file placed twice, the second time further in, would otherwise freeze there."""
    described = {f.get("id"): f for f in sequence.iter("file") if f.find("pathurl") is not None}
    longest: dict[str, int] = {}
    users: dict[str, list[ET.Element]] = {}
    for item in sequence.iter("clipitem"):
        file = item.find("file")
        if file is None or file.get("id") not in described:
            continue
        try:
            out = int(float(item.findtext("out")))
        except (TypeError, ValueError):
            continue
        longest[file.get("id")] = max(longest.get(file.get("id"), 0), out)
        users.setdefault(file.get("id"), []).append(item)
    for file_id, out in longest.items():
        node = described[file_id].find("duration")
        stated = int(float(node.text)) if node is not None and node.text else 0
        length = max(stated, out)
        if node is None:
            node = ET.SubElement(described[file_id], "duration")
        node.text = str(length)
        for item in users[file_id]:
            _set(item, "duration", length)


def _place(sequence: ET.Element, tracks: _NewTracks, kind: str, step: dict, fps: float, probe,
           files: dict[str, str], counter: list[int], probe_size=None) -> str:
    """Add one clip on a new track. Returns a note; raises ValueError if it cannot be placed."""
    path = step["path"]
    start = round(step["start_s"] * fps)
    if step["end_s"] is not None:
        frames = round(step["end_s"] * fps) - start
    else:
        seconds = probe(path)
        if not seconds:
            raise ValueError(f"cannot read the length of {path}")
        frames = round(seconds * fps)
    if frames <= 0:
        raise ValueError(f"{path} would have no length on the timeline")
    # A shot may start partway into its file, for one moment of a long animation.
    source_in_s = (step.get("params") or {}).get("source_in_s", 0)
    if not isinstance(source_in_s, (int, float)) or isinstance(source_in_s, bool) or source_in_s < 0:
        raise ValueError(f"source_in_s must be a number of seconds from the start of {path}")
    first = round(source_in_s * fps) if kind == "video" else 0
    if step["end_s"] is None:
        frames -= first                                        # play from there to the shot's end
        if frames <= 0:
            raise ValueError(f"{path} ends before {source_in_s:g}s")
    whole = first + frames
    if first or step["end_s"] is not None:
        seconds = probe(path)
        if seconds and seconds * fps > whole + 1:      # a still reads as a frame or two: its length is its use
            whole = round(seconds * fps)
        elif seconds and first and first + frames > round(seconds * fps) + 1:
            raise ValueError(f"{path} is {seconds:.1f}s long: it cannot play from {source_in_s:g}s for "
                             f"{frames / fps:.1f}s")

    taken = {clip.get("id") for clip in sequence.iter("clipitem")}
    counter[0] += 1
    while f"pipeline-clip-{counter[0]}" in taken:
        counter[0] += 1
    item = ET.SubElement(tracks.track_for(start, start + frames), "clipitem", {"id": f"pipeline-clip-{counter[0]}"})
    ET.SubElement(item, "name").text = Path(path.replace("\\", "/")).stem
    ET.SubElement(item, "enabled").text = "TRUE"
    ET.SubElement(item, "duration").text = str(whole)              # the whole file, as Premiere writes it
    rate = sequence.find("rate")
    if rate is not None:
        item.append(copy.deepcopy(rate))
    for tag, value in (("start", start), ("end", start + frames), ("in", first), ("out", first + frames)):
        ET.SubElement(item, tag).text = str(value)
    note = ""
    size = None
    if kind == "video":
        size = probe_size(path) if probe_size else None
        frame = _frame_size(sequence)
        if size and frame:
            _scale_to_fit(item, size, frame)
        else:
            note = "could not work out how big it is against the frame: check its size on screen"
    _file_element(item, path, kind, whole, files, sequence, size)

    if kind == "audio":
        source = ET.SubElement(item, "sourcetrack")
        ET.SubElement(source, "mediatype").text = "audio"
        ET.SubElement(source, "trackindex").text = "1"
        gain_db = (step.get("params") or {}).get("gain_db")
        if isinstance(gain_db, (int, float)) and not isinstance(gain_db, bool):
            effect = ET.SubElement(ET.SubElement(item, "filter"), "effect")
            for tag, text in (("name", "Audio Levels"), ("effectid", "audiolevels"),
                              ("effectcategory", "audiolevels"), ("effecttype", "audiolevels"),
                              ("mediatype", "audio")):
                ET.SubElement(effect, tag).text = text
            parameter = ET.SubElement(effect, "parameter")
            ET.SubElement(parameter, "parameterid").text = "level"
            ET.SubElement(parameter, "name").text = "Level"
            ET.SubElement(parameter, "value").text = f"{10 ** (gain_db / 20):.6f}"
    return note


def _add_markers(sequence: ET.Element, manual: list[dict], fps: float) -> None:
    for item in manual:
        if not isinstance(item.get("start_s"), (int, float)):
            continue
        marker = ET.SubElement(sequence, "marker")
        ET.SubElement(marker, "name").text = item.get("label") or "For the editor"
        ET.SubElement(marker, "comment").text = item.get("reason") or ""
        ET.SubElement(marker, "in").text = str(round(item["start_s"] * fps))
        end = item.get("end_s")
        ET.SubElement(marker, "out").text = str(round(end * fps)) if isinstance(end, (int, float)) else "-1"


# ------------------------------------------------------------------ applying a build

def probe_duration(path: str) -> float | None:
    """A media file's length in seconds, by ffprobe. None if it cannot be read."""
    if not shutil.which("ffprobe") or not Path(path).is_file():
        return None
    done = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                           "-of", "csv=p=0", str(path)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    try:
        return float(done.stdout.strip())
    except ValueError:
        return None


def probe_size(path: str) -> tuple[int, int] | None:
    """A picture's or video's width and height, by ffprobe. None if it cannot be read."""
    if not shutil.which("ffprobe") or not Path(path).is_file():
        return None
    done = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                           "stream=width,height", "-of", "csv=p=0", str(path)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    try:
        width, height = (int(part) for part in done.stdout.strip().split(",")[:2])
    except ValueError:
        return None
    return (width, height) if width > 0 and height > 0 else None


def apply_build(xml_in: Path, build: dict, xml_out: Path, probe=probe_duration, probe_size=probe_size) -> dict:
    """Write a new timeline with the build's steps made and its manual items as markers.

    Cuts are all or nothing: every later time assumes them, so a cut that cannot be made
    raises ValueError and nothing is written. A placement that fails is reported and skipped.
    """
    tree, sequence = _load(Path(xml_in))
    fps = _fps(sequence)
    used_ids = {item.get("id") for item in sequence.iter("clipitem") if item.get("id")}
    video, audio = _NewTracks(sequence, "video"), _NewTracks(sequence, "audio")
    titles = _NewTracks(sequence, "video")          # banners and tags: moved above every picture at the end
    files = {_path_key(decode_pathurl(f.findtext("pathurl"))): f.get("id")
             for f in sequence.iter("file") if f.get("id") and f.findtext("pathurl")}
    counter = [0]

    links = _drawn_links(build.get("steps", []), fps)
    results = []
    for step in build.get("steps", []):
        action = step.get("action")
        try:
            if action == "remove_range":
                first, last = round(step["start_s"] * fps), round(step["end_s"] * fps)
                if last <= first:
                    results.append({"n": step.get("n"), "ok": False, "note": "shorter than one frame: nothing to cut"})
                    continue
                _remove_range(sequence, first, last, used_ids)
                note = ""
            elif action == "place_clip":
                # Stills go in under digit-free names, next to the timeline: see still_name.
                safe = safe_still(step["path"], Path(xml_out).parent / "stills")
                if safe != step["path"]:
                    step = {**step, "path": safe}
                note = _place(sequence, video, "video", step, fps, probe, files, counter, probe_size)
            elif action == "place_audio":
                note = _place(sequence, audio, "audio", step, fps, probe, files, counter)
            elif action == "place_drawn":
                note = _place_drawn(sequence, titles if step.get("kind") == "title" else video, step, links, fps,
                                    probe, files, counter, probe_size, Path(xml_out).parent / "drawn")
            else:
                results.append({"n": step.get("n"), "ok": False, "note": f"unknown action {action}"})
                continue
            results.append({"n": step.get("n"), "ok": True, "note": note})
        except ValueError as error:
            if action == "remove_range":
                raise
            results.append({"n": step.get("n"), "ok": False, "note": str(error)})

    _titles_on_top(titles)
    _cover_flashes(sequence, fps, probe)
    _settle_lengths(sequence)
    _add_markers(sequence, build.get("manual", []) + build.get("notes", []), fps)
    name = sequence.find("name")
    if name is None:
        name = ET.SubElement(sequence, "name")
    base = (name.text or "Sequence").removesuffix(" - Claude")
    name.text = f"{base} - Claude"

    xml_out = Path(xml_out)
    xml_out.parent.mkdir(parents=True, exist_ok=True)
    xml_out.write_text(HEADER + ET.tostring(tree.getroot(), encoding="unicode") + "\n", encoding="utf-8")
    return {"saved_as": str(xml_out), "steps": results}


# ------------------------------------------------------------------ a starting timeline

def new_timeline(video: str, xml_out: Path, name: str, fps: float, duration_s: float,
                 width: int, height: int, audio_channels: int = 2) -> None:
    """A timeline holding one whole video, uncut. For trying the pipeline without a first cut."""
    timebase, ntsc, exact = declared_rate(fps)
    frames = round(duration_s * exact)
    root = ET.Element("xmeml", {"version": "4"})
    sequence = ET.SubElement(root, "sequence", {"id": "sequence-1"})
    ET.SubElement(sequence, "name").text = name
    ET.SubElement(sequence, "duration").text = str(frames)

    def rate(parent: ET.Element) -> None:
        node = ET.SubElement(parent, "rate")
        ET.SubElement(node, "timebase").text = str(timebase)
        ET.SubElement(node, "ntsc").text = "TRUE" if ntsc else "FALSE"

    rate(sequence)
    media = ET.SubElement(sequence, "media")
    video_section = ET.SubElement(media, "video")
    characteristics = ET.SubElement(ET.SubElement(video_section, "format"), "samplecharacteristics")
    rate(characteristics)
    ET.SubElement(characteristics, "width").text = str(width)
    ET.SubElement(characteristics, "height").text = str(height)
    audio_section = ET.SubElement(media, "audio")

    ids = ["clipitem-1"] + [f"clipitem-{n + 2}" for n in range(audio_channels)]

    def clip(track: ET.Element, clip_id: str, channel: int | None) -> None:
        item = ET.SubElement(track, "clipitem", {"id": clip_id})
        ET.SubElement(item, "name").text = Path(str(video).replace("\\", "/")).name
        ET.SubElement(item, "enabled").text = "TRUE"
        ET.SubElement(item, "duration").text = str(frames)
        rate(item)
        for tag, value in (("start", 0), ("end", frames), ("in", 0), ("out", frames)):
            ET.SubElement(item, tag).text = str(value)
        if channel is None:
            file = ET.SubElement(item, "file", {"id": "file-1"})
            ET.SubElement(file, "name").text = Path(str(video).replace("\\", "/")).name
            ET.SubElement(file, "pathurl").text = encode_pathurl(video)
            rate(file)
            ET.SubElement(file, "duration").text = str(frames)
            file_media = ET.SubElement(file, "media")
            file_characteristics = ET.SubElement(ET.SubElement(file_media, "video"), "samplecharacteristics")
            ET.SubElement(file_characteristics, "width").text = str(width)
            ET.SubElement(file_characteristics, "height").text = str(height)
            if audio_channels:
                ET.SubElement(ET.SubElement(file_media, "audio"), "channelcount").text = str(audio_channels)
        else:
            ET.SubElement(item, "file", {"id": "file-1"})
            source = ET.SubElement(item, "sourcetrack")
            ET.SubElement(source, "mediatype").text = "audio"
            ET.SubElement(source, "trackindex").text = str(channel)
        for index, linked in enumerate(ids):
            link = ET.SubElement(item, "link")
            ET.SubElement(link, "linkclipref").text = linked
            ET.SubElement(link, "mediatype").text = "video" if index == 0 else "audio"
            ET.SubElement(link, "trackindex").text = str(1 if index == 0 else index)

    clip(ET.SubElement(video_section, "track"), ids[0], None)
    for channel in range(1, audio_channels + 1):
        clip(ET.SubElement(audio_section, "track"), ids[channel], channel)

    xml_out = Path(xml_out)
    xml_out.parent.mkdir(parents=True, exist_ok=True)
    xml_out.write_text(HEADER + ET.tostring(root, encoding="unicode") + "\n", encoding="utf-8")


def probe_video(path: str) -> dict:
    """Frame rate, size, length and audio channels of a video, by ffprobe."""
    done = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                           "format=duration:stream=codec_type,width,height,avg_frame_rate,channels",
                           "-of", "json", str(path)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise ValueError(f"cannot read {path} as a video")
    import json
    info = json.loads(done.stdout)
    video = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), None)
    audio = next((s for s in info.get("streams", []) if s.get("codec_type") == "audio"), None)
    if video is None:
        raise ValueError(f"{path} has no picture")
    top, _, bottom = video["avg_frame_rate"].partition("/")
    if not float(top or 0) or not float(bottom or 1):
        raise ValueError(f"cannot read the frame rate of {path}")
    return {"fps": float(top) / float(bottom or 1), "width": int(video["width"]), "height": int(video["height"]),
            "duration_s": float(info["format"]["duration"]), "audio_channels": int(audio["channels"]) if audio else 0}


# ------------------------------------------------------------------ command line

def main(argv: list[str]) -> int:
    """read <job> <first cut xml>: keep a copy in the job and write timeline.json.
    apply <job>: write '<job name> - Claude.xml' from build.json."""
    utf8_stdout()
    if len(argv) == 3 and argv[0] == "new":
        try:
            info = probe_video(argv[1])
            new_timeline(argv[1], Path(argv[2]), Path(argv[1]).stem, **info)
        except (ValueError, OSError, KeyError) as error:
            print(f"cannot make a timeline: {error}")
            return 1
        print(f"timeline of the whole video written to {argv[2]} ({info['duration_s']:.1f}s at {info['fps']:g} fps)")
        return 0
    if not ((len(argv) == 3 and argv[0] == "read") or (len(argv) == 2 and argv[0] == "apply")):
        print("usage: python -m pipeline.xmeml read <job_root> <first_cut.xml>\n"
              "       python -m pipeline.xmeml apply <job_root>\n"
              "       python -m pipeline.xmeml new <video> <out.xml>")
        return 2
    try:
        job = open_job(Path(argv[1]))
        kept = job.root / "first-cut.xml"
        if argv[0] == "read":
            timeline = read_timeline(Path(argv[2]))
            shutil.copyfile(argv[2], kept)
            write_json(job.timeline, timeline)
            clips = sum(len(track["clips"]) for track in timeline["tracks"])
            print(f"first cut read: {len(timeline['tracks'])} tracks, {clips} clips, {timeline['duration_s']:.1f}s")
            return 0
        out = job.root / f"{job.root.name} - Claude.xml"
        for stale in (out, job.root / "build-result.json", job.root / "result-timeline.json"):
            stale.unlink(missing_ok=True)
        result = apply_build(kept, read_json(job.root / "build.json"), out)
    except FileNotFoundError as error:
        print(f"cannot find {error.filename or error}")
        return 1
    except (ValueError, KeyError, TypeError) as error:
        print(f"cannot {argv[0]} the timeline: {error}")
        return 1
    write_json(job.root / "build-result.json", result)
    write_json(job.root / "result-timeline.json", read_timeline(out))
    done = sum(1 for step in result["steps"] if step["ok"])
    print(f"{done} of {len(result['steps'])} edits written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
