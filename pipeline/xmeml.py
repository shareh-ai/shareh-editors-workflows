"""The timeline file: Final Cut Pro XML, which Premiere imports and exports.

The pipeline never operates Premiere. It reads the first cut from an XML timeline and
writes a new XML timeline with the edits made. The editor imports that file in Premiere.

Cuts, and placing images, shots and sounds, are written into the timeline itself.
What this format cannot carry (motion graphics templates, looks) becomes a marker at
the right time, saying exactly what to drop there.
"""

import copy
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
    lead = "/" if re.match(r"^[A-Za-z]:", text) else ""
    return "file://localhost" + lead + quote(text, safe="/")


def decode_pathurl(url: str) -> str:
    text = unquote(url)
    for prefix in ("file://localhost", "file://"):
        if text.startswith(prefix):
            text = text[len(prefix):]
            break
    return text[1:] if re.match(r"^/[A-Za-z]:", text) else text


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
                start, end, in_, out = (_int(item, tag) for tag in ("start", "end", "in", "out"))
                if start < 0:                     # the clip begins under a transition
                    start = previous_end
                if end < 0:
                    end = start + max(out - in_, 0)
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


def _remove_range(sequence: ET.Element, a: int, b: int, used_ids: set[str]) -> None:
    """Cut frames a..b out of every track and close the gap."""
    removed = b - a
    second_half: dict[str, str] = {}
    new_pieces: list[ET.Element] = []

    for kind in ("video", "audio"):
        for track in _tracks(sequence, kind):
            for transition in track.findall("transitionitem"):
                if _int(transition, "start") < b and _int(transition, "end") > a:
                    raise ValueError(f"the cut at frame {a} goes through a transition; remove the transition first")
            for item in list(track.findall("clipitem")):
                start, end, in_ = _int(item, "start"), _int(item, "end"), _int(item, "in")
                if start < 0 or end < 0:
                    if not (start >= 0 and start >= b) and not (end >= 0 and end <= a):
                        raise ValueError(f"the cut at frame {a} touches a clip joined by a transition")
                    continue
                if end <= a or start >= b:
                    continue
                if start >= a and end <= b:                       # wholly inside: gone
                    track.remove(item)
                elif start < a and end > b:                       # cut from the middle: two pieces
                    piece = copy.deepcopy(item)
                    new_id = _unique_id(item.get("id") or "clipitem", used_ids)
                    second_half[item.get("id")] = new_id
                    piece.set("id", new_id)
                    file = piece.find("file")
                    if file is not None and file.get("id"):       # the first piece already describes the file
                        for child in list(file):
                            file.remove(child)
                    _set(piece, "start", b)
                    _set(piece, "in", in_ + (b - start))
                    _set(item, "end", a)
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
            for item in list(track.findall("clipitem")) + list(track.findall("transitionitem")):
                if _int(item, "start") >= b:
                    _set(item, "start", _int(item, "start") - removed)
                    if _int(item, "end") >= 0:
                        _set(item, "end", _int(item, "end") - removed)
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


def _file_element(clipitem: ET.Element, path: str, kind: str, frames: int, files: dict[str, str],
                  sequence: ET.Element, size: tuple[int, int] | None = None) -> None:
    if path in files:
        ET.SubElement(clipitem, "file", {"id": files[path]})
        return
    file_id = f"pipeline-file-{len(files) + 1}"
    files[path] = file_id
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
    add_scale(item, scale_percent(size, frame))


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

    counter[0] += 1
    item = ET.SubElement(tracks.track_for(start, start + frames), "clipitem", {"id": f"pipeline-clip-{counter[0]}"})
    ET.SubElement(item, "name").text = Path(path.replace("\\", "/")).stem
    ET.SubElement(item, "enabled").text = "TRUE"
    ET.SubElement(item, "duration").text = str(frames)
    rate = sequence.find("rate")
    if rate is not None:
        item.append(copy.deepcopy(rate))
    for tag, value in (("start", start), ("end", start + frames), ("in", 0), ("out", frames)):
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
    _file_element(item, path, kind, frames, files, sequence, size)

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
    files: dict[str, str] = {}
    counter = [0]

    results = []
    for step in build.get("steps", []):
        action = step.get("action")
        try:
            if action == "remove_range":
                _remove_range(sequence, round(step["start_s"] * fps), round(step["end_s"] * fps), used_ids)
                note = ""
            elif action == "place_clip":
                note = _place(sequence, video, "video", step, fps, probe, files, counter, probe_size)
            elif action == "place_audio":
                note = _place(sequence, audio, "audio", step, fps, probe, files, counter)
            else:
                results.append({"n": step.get("n"), "ok": False, "note": f"unknown action {action}"})
                continue
            results.append({"n": step.get("n"), "ok": True, "note": note})
        except ValueError as error:
            if action == "remove_range":
                raise
            results.append({"n": step.get("n"), "ok": False, "note": str(error)})

    _add_markers(sequence, build.get("manual", []), fps)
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
    frames = round(duration_s * fps)
    root = ET.Element("xmeml", {"version": "4"})
    sequence = ET.SubElement(root, "sequence", {"id": "sequence-1"})
    ET.SubElement(sequence, "name").text = name
    ET.SubElement(sequence, "duration").text = str(frames)

    def rate(parent: ET.Element) -> None:
        node = ET.SubElement(parent, "rate")
        ET.SubElement(node, "timebase").text = str(round(fps))
        ET.SubElement(node, "ntsc").text = "FALSE"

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
