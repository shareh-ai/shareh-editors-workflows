"""Transcription: what is said in a video, word by word, with times."""

import argparse
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

from pipeline.job import open_job, utf8_stdout, write_json


def extract_audio(media: Path, out_wav: Path) -> None:
    """Write the media's sound as a mono 16 kHz wav, the form the speech model expects."""
    media = Path(media)
    if not media.is_file():
        raise FileNotFoundError(f"no media file at {media}")
    done = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(media), "-vn", "-ac", "1", "-ar", "16000",
         "-c:a", "pcm_s16le", str(out_wav)],
        capture_output=True,
    )
    if done.returncode != 0:
        raise ValueError(f"{media}: no usable audio could be read from this file")


def _add_cuda_libraries() -> None:
    """On Windows, let the speech model find the CUDA libraries pip installed
    (nvidia-cublas-cu12, nvidia-cudnn-cu12). They sit in site-packages/nvidia/*/bin,
    which Windows does not search on its own."""
    if sys.platform != "win32":
        return
    import os
    import site

    for root in site.getsitepackages():
        for folder in sorted((Path(root) / "nvidia").glob("*/bin")):
            os.add_dll_directory(str(folder))
            os.environ["PATH"] = f"{folder}{os.pathsep}{os.environ.get('PATH', '')}"


def _load_model(name: str, device: str = "auto"):
    from faster_whisper import WhisperModel

    if device != "cpu":
        _add_cuda_libraries()
    if device == "cpu":
        return WhisperModel(name, device="cpu", compute_type="int8")
    return WhisperModel(name, device=device)


def _gpu_libraries_missing(error: RuntimeError) -> bool:
    text = str(error).lower()
    return "is not found or cannot be loaded" in text or "cuda" in text or "cudnn" in text


def _read_samples(wav: Path):
    """Read a 16-bit mono wav as floats between -1 and 1.

    We decode the sound ourselves because faster-whisper's own file reader fails with
    current PyAV (it passes an argument PyAV no longer accepts).
    """
    import numpy as np

    with wave.open(str(wav), "rb") as reader:
        frames = reader.readframes(reader.getnframes())
    return np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0


def _run_model(model, samples, language: str) -> dict:
    segments, _info = model.transcribe(samples, language=language, word_timestamps=True)
    return {
        "language": language,
        "segments": [
            {
                "start_s": float(segment.start),
                "end_s": float(segment.end),
                "text": segment.text.strip(),
                "words": [
                    {"start_s": float(word.start), "end_s": float(word.end), "word": word.word.strip()}
                    for word in (segment.words or [])
                ],
            }
            for segment in segments
        ],
    }


def transcribe(media: Path, language: str, model_name: str = "large-v3") -> dict:
    media = Path(media)
    if not media.is_file():
        raise FileNotFoundError(f"no media file at {media}")
    with tempfile.TemporaryDirectory() as folder:
        audio = Path(folder) / "audio.wav"
        extract_audio(media, audio)
        samples = _read_samples(audio)
    try:
        return _run_model(_load_model(model_name), samples, language)
    except RuntimeError as error:
        # A machine with an NVIDIA card but without the CUDA libraries fails only once
        # the model starts working. The CPU is slower but always there.
        if not _gpu_libraries_missing(error):
            raise
        print(f"the graphics card could not be used ({error}); transcribing on the CPU, which is slower")
        return _run_model(_load_model(model_name, "cpu"), samples, language)


def main(argv: list[str]) -> int:
    utf8_stdout()
    parser = argparse.ArgumentParser(prog="python -m pipeline.transcribe")
    parser.add_argument("media", type=Path)
    parser.add_argument("job_root", type=Path)
    parser.add_argument("--language", required=True)
    parser.add_argument("--model", default="large-v3")
    args = parser.parse_args(argv)
    try:
        job = open_job(args.job_root)
        result = transcribe(args.media, args.language, args.model)
    except (FileNotFoundError, ValueError) as error:
        print(error)
        return 1
    write_json(job.transcript, result)
    print(f"{len(result['segments'])} segments written to {job.transcript}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
