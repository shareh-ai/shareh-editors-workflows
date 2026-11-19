# Transcription: what was tried and what is still open

Date: 2026-11-20.

## What was run

A real end-to-end run on the development machine (Windows 11, NVIDIA card present, CUDA libraries not installed):

- Input: an 8-second generated clip with synthetic English speech, in a folder whose name has a space.
- Command: `python -m pipeline.transcribe "<clip>" "<job folder>" --language en --model tiny`
- Result: one segment, 15 words, every word correct, each with start and end times.

This proves the chain works: ffmpeg extracts the sound, the model transcribes it, `transcript.json` lands in the job folder.

## Two problems the real run found, both fixed

1. **faster-whisper 1.2.1 cannot open files with PyAV 19.** Its file reader passes an argument PyAV no longer accepts. The pipeline now decodes the sound itself with ffmpeg and hands the model the samples, so that reader is never used.
2. **A machine with an NVIDIA card but no CUDA libraries crashed.** The model picked the graphics card and failed once it started working. The pipeline now falls back to the CPU in that case.

## Not yet checked

- **Real course footage.** No recording was available. Still to check on two minutes of a real course: whether the language is right, whether word times line up with the picture, and how long it takes.
- **The `large-v3` model.** Only `tiny` was run. `large-v3` is the default for accuracy but is about 3 GB and slow on a CPU.
- **Speed on the editors' machines.** On the CPU fallback a full course with `large-v3` may take longer than the video itself. If the editors have NVIDIA cards, installing the CUDA libraries is worth it; preflight does not yet report whether the graphics card is usable.
- **Arabic.** The tests use Arabic text through a stand-in model. A real Arabic recording has not been transcribed.
