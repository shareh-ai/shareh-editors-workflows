"""Writing a timeline from scratch: the first cut, a YouTube join, a reel.

One video track and the audio channels of one recording. Clips are given in seconds;
each names its file and where in that file it starts.
"""

import xml.etree.ElementTree as ET
from pathlib import Path

from pipeline.xmeml import HEADER, add_scale, declared_rate, encode_pathurl, scale_percent


def _check_no_overlap(clips: list[dict], what: str) -> list[dict]:
    ordered = sorted(clips, key=lambda c: c["start_s"])
    for before, after in zip(ordered, ordered[1:]):
        if after["start_s"] < before["end_s"] - 1e-6:
            raise ValueError(f"two {what} clips overlap at {after['start_s']:.2f}s")
    return ordered


def write_sequence(xml_out: Path, name: str, fps: float, width: int, height: int,
                   video: list[dict], audio: list[dict], spare_audio: list[dict] | None = None) -> None:
    """video: [{path, start_s, end_s, source_in_s, media_s?, size?: (w, h), scale?: percent}]
    audio: [{path, start_s, end_s, source_in_s, media_s?, channels}]
    media_s is the whole file's length. Give it, so the editing software knows the whole file.
    spare_audio: more sound in the same form, on its own tracks below, switched off. The editor
    can turn it on, for example the camera's sound kept under a separate recorder's.

    A picture whose size is given and differs from the frame is scaled to fit, unless the clip
    carries its own scale.
    """
    video = _check_no_overlap(video, "video")
    audio = _check_no_overlap(audio, "audio")
    spare_audio = _check_no_overlap(spare_audio or [], "spare audio")
    timebase, ntsc, exact = declared_rate(fps)

    def frames(seconds: float) -> int:
        return round(seconds * exact)                      # at the rate the file states, not the measured one

    def rate(parent: ET.Element) -> None:
        node = ET.SubElement(parent, "rate")
        ET.SubElement(node, "timebase").text = str(timebase)
        ET.SubElement(node, "ntsc").text = "TRUE" if ntsc else "FALSE"

    root = ET.Element("xmeml", {"version": "4"})
    sequence = ET.SubElement(root, "sequence", {"id": "sequence-1"})
    ET.SubElement(sequence, "name").text = name
    total = max([frames(c["end_s"]) for c in video + audio + spare_audio], default=0)
    ET.SubElement(sequence, "duration").text = str(total)
    rate(sequence)
    media = ET.SubElement(sequence, "media")
    video_section = ET.SubElement(media, "video")
    characteristics = ET.SubElement(ET.SubElement(video_section, "format"), "samplecharacteristics")
    rate(characteristics)
    ET.SubElement(characteristics, "width").text = str(width)
    ET.SubElement(characteristics, "height").text = str(height)
    # As Premiere writes them: square pixels, no fields, 48 kHz sound. Without them it may guess.
    ET.SubElement(characteristics, "anamorphic").text = "FALSE"
    ET.SubElement(characteristics, "pixelaspectratio").text = "square"
    ET.SubElement(characteristics, "fielddominance").text = "none"
    audio_section = ET.SubElement(media, "audio")
    sound = ET.SubElement(ET.SubElement(audio_section, "format"), "samplecharacteristics")
    ET.SubElement(sound, "depth").text = "16"
    ET.SubElement(sound, "samplerate").text = "48000"

    channels_of = {c["path"]: c.get("channels", 2) for c in audio + spare_audio}
    # How long each file is. An editor may take a file's length from the timeline, so without it a file
    # seems to end where its first clip ends, and every later clip from it shows a frozen frame.
    length_of: dict[str, int] = {}
    for spec in video + audio + spare_audio:
        out = frames(spec["source_in_s"]) + frames(spec["end_s"]) - frames(spec["start_s"])
        given = frames(spec["media_s"]) if spec.get("media_s") else 0
        length_of[spec["path"]] = max(length_of.get(spec["path"], 0), out, given)
    sizes = {c["path"]: c["size"] for c in video if c.get("size")}
    pictured = {c["path"] for c in video} | {c["path"] for c in audio + spare_audio if c.get("picture", True)}
    files: dict[str, str] = {}
    counter = [0]

    def file_element(item: ET.Element, path: str) -> None:
        if path in files:
            ET.SubElement(item, "file", {"id": files[path]})
            return
        files[path] = f"file-{len(files) + 1}"
        file = ET.SubElement(item, "file", {"id": files[path]})
        ET.SubElement(file, "name").text = Path(str(path).replace("\\", "/")).name
        ET.SubElement(file, "pathurl").text = encode_pathurl(path)
        rate(file)
        ET.SubElement(file, "duration").text = str(length_of[path])
        file_media = ET.SubElement(file, "media")
        if path not in pictured:                           # a sound recording: no picture to describe
            ET.SubElement(ET.SubElement(file_media, "audio"), "channelcount").text = str(channels_of.get(path, 1))
            return
        picture = ET.SubElement(file_media, "video")
        if path in sizes:
            sample = ET.SubElement(picture, "samplecharacteristics")
            ET.SubElement(sample, "width").text = str(sizes[path][0])
            ET.SubElement(sample, "height").text = str(sizes[path][1])
        if path in channels_of:
            ET.SubElement(ET.SubElement(file_media, "audio"), "channelcount").text = str(channels_of[path])

    def clip(track: ET.Element, spec: dict, enabled: bool = True) -> ET.Element:
        counter[0] += 1
        item = ET.SubElement(track, "clipitem", {"id": f"clipitem-{counter[0]}"})
        start, end, first = frames(spec["start_s"]), frames(spec["end_s"]), frames(spec["source_in_s"])
        ET.SubElement(item, "name").text = Path(str(spec["path"]).replace("\\", "/")).name
        ET.SubElement(item, "enabled").text = "TRUE" if enabled else "FALSE"
        ET.SubElement(item, "duration").text = str(length_of[spec["path"]])     # the whole file, as Premiere writes it
        rate(item)
        for tag, value in (("start", start), ("end", end), ("in", first), ("out", first + (end - start))):
            ET.SubElement(item, tag).text = str(value)
        file_element(item, spec["path"])
        return item

    video_track = ET.SubElement(video_section, "track")
    for spec in video:
        item = clip(video_track, spec)
        if spec.get("scale") is not None:
            add_scale(item, spec["scale"])
        elif spec.get("size"):
            add_scale(item, scale_percent(spec["size"], (width, height)))

    for clips, enabled in ((audio, True), (spare_audio, False)):
        for channel in range(1, max([c.get("channels", 2) for c in clips], default=0) + 1):
            track = ET.SubElement(audio_section, "track")
            for spec in clips:
                if channel > spec.get("channels", 2):
                    continue
                item = clip(track, spec, enabled)
                source = ET.SubElement(item, "sourcetrack")
                ET.SubElement(source, "mediatype").text = "audio"
                ET.SubElement(source, "trackindex").text = str(channel)

    xml_out = Path(xml_out)
    xml_out.parent.mkdir(parents=True, exist_ok=True)
    xml_out.write_text(HEADER + ET.tostring(root, encoding="unicode") + "\n", encoding="utf-8")
