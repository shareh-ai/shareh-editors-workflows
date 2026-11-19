import json
import subprocess
from types import SimpleNamespace

import numpy as np
import pytest

from pipeline import transcribe as module
from pipeline.job import create_job
from pipeline.transcribe import extract_audio, main, transcribe


def make_clip(path):
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                    "-f", "lavfi", "-i", "color=c=black:s=320x240:d=2", "-shortest", str(path)], check=True)


class FakeModel:
    """Returns one segment with one word, in faster-whisper's result shape."""

    def __init__(self):
        self.calls = []

    def transcribe(self, audio, language=None, word_timestamps=False):
        self.calls.append({"audio": audio, "language": language, "word_timestamps": word_timestamps})
        word = SimpleNamespace(start=0.0, end=1.5, word=" مرحبا")
        segment = SimpleNamespace(start=0.0, end=1.5, text=" مرحبا", words=[word])
        return iter([segment]), SimpleNamespace(language=language)


@pytest.fixture
def fake_model(monkeypatch):
    model = FakeModel()
    monkeypatch.setattr(module, "_load_model", lambda name, device="auto": model)
    return model


def test_extract_audio_makes_mono_16k_wav(tmp_path):
    src = tmp_path / "clip with space فيديو.mp4"
    make_clip(src)
    out = tmp_path / "a.wav"
    extract_audio(src, out)
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=channels,sample_rate",
                            "-of", "csv=p=0", str(out)], capture_output=True, text=True, check=True)
    assert probe.stdout.strip() == "16000,1"


def test_missing_media_raises_file_not_found(tmp_path):
    with pytest.raises(FileNotFoundError):
        extract_audio(tmp_path / "nope.mp4", tmp_path / "a.wav")


def test_media_without_sound_raises_plain_error(tmp_path):
    silent = tmp_path / "silent.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=320x240:d=1", str(silent)],
                   check=True)
    with pytest.raises(ValueError, match="no usable audio"):
        extract_audio(silent, tmp_path / "a.wav")


def test_transcribe_shapes_model_output(tmp_path, fake_model):
    wav = tmp_path / "x.mp4"
    make_clip(wav)
    result = transcribe(wav, "ar")
    assert result["language"] == "ar"
    assert result["segments"][0] == {"start_s": 0.0, "end_s": 1.5, "text": "مرحبا",
        "words": [{"start_s": 0.0, "end_s": 1.5, "word": "مرحبا"}]}


def test_model_gets_decoded_sound_not_a_file_path(tmp_path, fake_model):
    """The speech library's own file reader is broken with current PyAV, so we hand it samples."""
    src = tmp_path / "clip.mp4"
    make_clip(src)
    transcribe(src, "ar")
    call = fake_model.calls[0]
    assert call["language"] == "ar" and call["word_timestamps"] is True
    audio = call["audio"]
    assert isinstance(audio, np.ndarray) and audio.dtype == np.float32 and audio.ndim == 1
    assert 31000 <= len(audio) <= 33000          # 2 seconds at 16 kHz
    assert 0.05 < float(np.abs(audio).max()) <= 1.0


def test_wav_at_another_sample_rate_is_resampled(tmp_path, fake_model):
    src = tmp_path / "stereo 48k.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
                    "-ac", "2", "-ar", "48000", str(src)], check=True)
    transcribe(src, "ar")
    assert 15500 <= len(fake_model.calls[0]["audio"]) <= 16500


def test_no_audio_files_left_next_to_the_media(tmp_path, fake_model):
    src = tmp_path / "clip.mp4"
    make_clip(src)
    transcribe(src, "ar")
    assert list(tmp_path.glob("*.wav")) == []


def test_transcribe_missing_media_raises_file_not_found(tmp_path, fake_model):
    with pytest.raises(FileNotFoundError):
        transcribe(tmp_path / "nope.mp4", "ar")


def test_main_writes_transcript_into_the_job(tmp_path, fake_model, capsys):
    src = tmp_path / "clip.mp4"
    make_clip(src)
    job = create_job(tmp_path / "jobs", "فيزياء 07")
    assert main([str(src), str(job.root), "--language", "ar"]) == 0
    saved = json.loads(job.transcript.read_text(encoding="utf-8"))
    assert saved["segments"][0]["text"] == "مرحبا"
    assert "مرحبا" in job.transcript.read_text(encoding="utf-8")


def test_main_explains_missing_media_in_one_line(tmp_path, fake_model, capsys):
    job = create_job(tmp_path / "jobs", "v1")
    assert main([str(tmp_path / "nope.mp4"), str(job.root), "--language", "ar"]) == 1
    out = capsys.readouterr().out.strip().splitlines()
    assert len(out) == 1 and "nope.mp4" in out[0]
    assert not job.transcript.exists()


class BrokenGpuModel(FakeModel):
    def transcribe(self, audio, language=None, word_timestamps=False):
        def segments():
            raise RuntimeError("Library cublas64_12.dll is not found or cannot be loaded")
            yield
        return segments(), SimpleNamespace(language=language)


def test_falls_back_to_cpu_when_graphics_card_libraries_are_missing(tmp_path, monkeypatch):
    src = tmp_path / "clip.mp4"
    make_clip(src)
    devices = []

    def load(name, device="auto"):
        devices.append(device)
        return BrokenGpuModel() if device == "auto" else FakeModel()

    monkeypatch.setattr(module, "_load_model", load)
    result = transcribe(src, "ar")
    assert devices == ["auto", "cpu"]
    assert result["segments"][0]["text"] == "مرحبا"


def test_other_model_errors_are_not_swallowed(tmp_path, monkeypatch):
    src = tmp_path / "clip.mp4"
    make_clip(src)

    class Exploding(FakeModel):
        def transcribe(self, audio, language=None, word_timestamps=False):
            raise RuntimeError("out of memory")

    monkeypatch.setattr(module, "_load_model", lambda name, device="auto": Exploding())
    with pytest.raises(RuntimeError, match="out of memory"):
        transcribe(src, "ar")
