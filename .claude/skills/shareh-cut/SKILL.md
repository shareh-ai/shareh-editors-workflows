---
name: shareh-cut
description: Start a new video and make its first cut. Creates the video's folders, waits for the editor to fill them, then removes pauses and abandoned takes, alternates the cameras, and hands back a timeline file for Premiere. Use when an editor has raw footage, says "new video" or "first cut", or runs /shareh-cut.
---

# Shareh cut: a new video and its first cut

The result is `out/first-cut.xml`, a timeline the editor imports in Premiere. No video is rendered.

`PY` is `.venv/Scripts/python` on Windows, `.venv/bin/python` on macOS. Run from the repository root. Quote every path. Read `videos_dir`, `asset_library` and `language` from `config.json`; if it does not exist, run the `shareh-setup` skill first.

## Rules

- Scripts do the mechanical work; the `takes` agent makes the one judgement. Do not skip a check.
- If a step fails, stop, show the editor what it printed, and say what they need to do.
- One short line to the editor per step.

## 1. The folder

Ask for a short name for the video (for example `physics-07`), then:

`PY -m pipeline.video new "<videos_dir>" "<name>"`

Tell the editor where the folder is and what to put in it, then wait for them to say it is filled:

- `1-raw/`: all camera files of this recording
- `2-assets/`: anything made for this video, such as board pictures and finished VFX or 3D shots
- `3-notes.md`: the instructor's name and title as they should appear on screen, the course, special requests

If the name already exists, run `PY -m pipeline.video status "<video>"` and continue from where that video stands.

## 2. Check what was filled

`PY -m pipeline.video status "<video>"`

- No raw files: say so and wait.
- Read `3-notes.md`. If the instructor's name is empty, ask for it once and write it in. It is needed later for titles.

## 3. Line the cameras up

`PY -m pipeline.firstcut sync "<video>"`

It lists each file and how the cameras sit against the first one. If it says a file could not be lined up by its sound, show the editor that line and ask whether the file belongs to this recording. A file that cannot be lined up is left out of the cut.

## 4. Hear what is said

Transcribe the first raw file (the one `sync` listed first):

`PY -m pipeline.words transcribe "<video>" "<first raw file>" --language <language>`

This is the slow step. Run it in the background and tell the editor it is running and roughly how long the recording is.

## 5. Pauses

`PY -m pipeline.firstcut pauses "<video>"`

## 6. Repeated and abandoned takes

Dispatch the `takes` agent with the video folder. It writes `.work/first-cut/takes.json`.

## 7. Build

`PY -m pipeline.firstcut build "<video>"`

## 8. Tell the editor

Read `<video>/out/first-cut-report.md` and say, briefly:

1. The length before and after, and how many shots.
2. The file: `<video>/out/first-cut.xml`. In Premiere: File > Import. It arrives as a sequence with the cameras on V1 and the first camera's sound on A1 and A2.
3. The takes that were removed, as a short list, so they can check none was wanted.
4. Anything under "Worth a look".
5. Next: export it, upload it for review, and say "I got comments" when they arrive.

## What this cut does and does not do

Say this the first time an editor uses it:

- Sound comes from the first camera file. A separate sound recording is not used yet.
- Cameras alternate at cuts and at the start of sentences. It does not know who is on screen or what looks best; that is the editor's eye.
- Nothing is graded, titled or scored. That comes with the comments.
