"""What is said, placed on whatever timeline is being edited.

Each raw recording is transcribed once, in its own time. Every timeline built from it
(the first cut, each round) gets its transcript by moving those words to where their
clip sits, so nothing is transcribed twice and no rendered video is needed.
"""

import argparse
import sys
from pathlib import Path

from pipeline.job import open_job, read_json, utf8_stdout, write_json


def _key(path: str) -> str:
    return str(path).replace("\\", "/").lower()


def map_to_timeline(timeline: dict, transcripts: dict[str, dict]) -> dict:
    """transcripts maps a source file's path to its transcript. Returns the timeline's transcript."""
    by_path = {_key(path): transcript for path, transcript in transcripts.items()}
    audio = [t for t in timeline["tracks"] if t["kind"] == "audio" and t["clips"]]
    video = [t for t in timeline["tracks"] if t["kind"] == "video" and t["clips"]]
    track = (audio or video or [{"clips": []}])[0]          # one channel is enough; the others repeat it

    segments, missing, language = [], [], ""
    for clip in track["clips"]:
        source = by_path.get(_key(clip["source_path"]))
        if source is None:
            if clip["source_path"] and clip["source_path"] not in missing:
                missing.append(clip["source_path"])
            continue
        language = language or source.get("language", "")
        first, last, shift = clip["source_in_s"], clip["source_out_s"], clip["start_s"] - clip["source_in_s"]
        for segment in source.get("segments", []):
            words = [w for w in segment.get("words", []) if first <= w["start_s"] < last]
            if not words and not segment.get("words") and first <= segment["start_s"] < last:
                words = [{"start_s": segment["start_s"], "end_s": segment["end_s"], "word": segment["text"]}]
            if not words:
                continue
            moved = [{"start_s": round(w["start_s"] + shift, 3),
                      "end_s": round(min(w["end_s"] + shift, clip["end_s"]), 3), "word": w["word"]} for w in words]
            segments.append({"start_s": moved[0]["start_s"], "end_s": moved[-1]["end_s"],
                             "text": " ".join(w["word"] for w in moved), "words": moved})
    segments.sort(key=lambda s: s["start_s"])
    return {"language": language, "segments": segments, "not_transcribed": missing}


def load_transcripts(video: Path) -> dict[str, dict]:
    found = {}
    folder = Path(video) / ".work" / "transcripts"
    for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        data = read_json(path)
        if isinstance(data, dict) and data.get("source"):
            found[data["source"]] = data
    return found


def main(argv: list[str]) -> int:
    """transcribe <video> <media>: transcribe one recording, once.
    map <video> <job>: write the job's transcript.json from the recordings' transcripts."""
    utf8_stdout()
    parser = argparse.ArgumentParser(prog="python -m pipeline.words")
    parser.add_argument("command", choices=["transcribe", "map"])
    parser.add_argument("video", type=Path)
    parser.add_argument("target", type=Path, help="the media file to transcribe, or the job folder to map into")
    parser.add_argument("--language", default=None)
    parser.add_argument("--model", default="large-v3")
    args = parser.parse_args(argv)
    try:
        if args.command == "transcribe":
            if not args.language:
                print("transcribe needs --language, for example --language ar")
                return 2
            out = args.video / ".work" / "transcripts" / f"{args.target.stem}.json"
            if out.is_file():
                print(f"already transcribed: {out}")
                return 0
            from pipeline.transcribe import transcribe
            result = transcribe(args.target, args.language, args.model)
            out.parent.mkdir(parents=True, exist_ok=True)
            write_json(out, {"source": str(args.target), **result})
            print(f"{len(result['segments'])} segments written to {out}")
            return 0
        job = open_job(args.target)
        result = map_to_timeline(read_json(job.timeline), load_transcripts(args.video))
        raw = (args.video / "1-raw").resolve()
        unheard = [p for p in result.pop("not_transcribed") if Path(p).resolve().parent == raw]
        if unheard:
            print("not transcribed yet: " + ", ".join(unheard))
            return 1
        write_json(job.transcript, result)
        print(f"{len(result['segments'])} segments placed on the timeline")
        return 0
    except (FileNotFoundError, ValueError) as error:
        print(error)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
