---
name: shareh-cut
description: Start a new video and make its first cut. Creates the video's folders, waits for the editor to fill them, then removes pauses and abandoned takes, uses every camera angle (the centred shot as the main one, the wide shot and the side angles in turn), and hands back a timeline file for DaVinci Resolve or Premiere. Use when an editor has raw footage, says "new video" or "first cut", or runs /shareh-cut.
---

# Shareh cut: a new video and its first cut

The result is `out/first-cut.xml`, a timeline the editor imports in DaVinci Resolve or Premiere. No video is rendered.

It is made like the team's own first cuts (the `shareh-house-style` skill, "The first cut", measured on ten of them): the talk cut tight from the first word of the greeting to the end of the sign-off, every pause cut to a breath of about 0.1 s, every repeated or broken-off take out. One difference, by the editor's choice (2026-11-28): the team's first cuts stay on one camera, but ours uses every camera, the way the finished videos do. No graphics, music or grade: those come with the review. Read that section before the first cut of a session.

`PY` is `.venv/Scripts/python` on Windows, `.venv/bin/python` on macOS. Run from the repository root. Quote every path. Read `videos_dir`, `asset_library`, `language` and `first_cut_reference_dir` from `config.json`; if it does not exist or has no `first_cut_reference_dir`, run the `shareh-setup` skill first.

## Rules

- Scripts do the mechanical work; the `takes` agent makes the one judgement. Do not skip a check.
- If a step fails, stop, show the editor what it printed, and say what they need to do.
- One short line to the editor per step.

## 1. The folder

Ask for a short name for the video (for example `physics-07`), then:

`PY -m pipeline.video new "<videos_dir>" "<name>"`

Tell the editor where the folder is and what to put in it, then wait for them to say it is filled:

- `1-raw/`: all camera files of this recording, and the sound recorder's file (a Zoom `.wav`) if there is one
- `2-assets/`: anything made for this video, such as board pictures and finished VFX or 3D shots
- `3-notes.md`: the instructor's name and title as they should appear on screen, the course, special requests

If the name already exists, run `PY -m pipeline.video status "<video>"` and continue from where that video stands.

## 2. Check what was filled

`PY -m pipeline.video status "<video>"`

- No raw files: say so and wait.
- Read `3-notes.md`. If the instructor's name is empty, ask for it once and write it in. It is needed later for titles.

## 3. Line the cameras up

`PY -m pipeline.firstcut sync "<video>"`

It lists each file, how the cameras sit against the first one, and which framing each shows (the centred medium shot, the medium shots from the left or the right, the wide shot), then the sound recorder's file if there is one. Its last line names the camera the cut will show: the centred medium shot. If it says a file could not be lined up by its sound, show the editor that line and ask whether the file belongs to this recording. A file that cannot be lined up is left out of the cut. If it found no centred shot, or the editor says the camera named is not the centred one, the build step takes `--camera "<file name>"`.

## 4. Hear what is said

If `sync` listed a sound recorder file, transcribe that; it is cleaner than any camera's sound, and its words are placed on the first camera's clock for you. Otherwise transcribe the first raw file (the one `sync` listed first):

`PY -m pipeline.words transcribe "<video>" "<sound file or first raw file>" --language <language>`

Pass `--model small` if the machine already has that model and not `large-v3`; large-v3 is more accurate but is a 3 GB download.

This is the slow step. Run it in the background and tell the editor it is running and roughly how long the recording is.

## 5. Silences

`PY -m pipeline.firstcut pauses "<video>"`

It finds every silence from the sound itself (the recorder's, or the first camera's when there is none), not from word times, which the speech model stretches by a second or more. Each silence of 0.2 s or more is cut down to a 0.1 s breath, so one sentence follows the next with no gap. That matches the team's own first cuts: the silence they leave at a join is 0.11 s at the median, and none of their ten first cuts keeps a pause longer than 0.67 s. It also finds stretches with a voice but no words in the transcript, where the model skipped something, usually a retake, and transcribes each again on its own into `.work/first-cut/unheard.json`.

If it says the sound could not be read, the silences come from word times only and short ones stay in: tell the editor.

## 6. Repeated and abandoned takes

Dispatch the `takes` agent with the video folder and the `PY` command. It writes `.work/first-cut/takes.json`. It keeps only the last complete attempt of every sentence the instructor said again, and hears unclear stretches again with `PY -m pipeline.firstcut listen`.

Pass on to the editor any removal or repeat the agent says it was unsure of.

## 7. Build

`PY -m pipeline.firstcut build "<video>"`

It uses every camera that `sync` lined up, as the finished videos do (6/6): the centred medium shot is the main camera, the wide shot opens over the greeting (about 1.3 to 4 s, to the first join), then a cutaway to another camera about every 12 s of the main one, 2 to 4 s long, ending at a join, the side angles and the wide shot in turn, none in the last 8 s so the sign-off is on the main camera. The report's "Picture:" line names each camera. The cut runs on 0.7 s past the last word, so the editor can fade the picture to black on the sign-off, as the team's first cuts do (0.5 s).

The editor asked for this (2026-11-28) after a cut on one camera; the team's own first cuts stay on one camera. Only if an editor asks for a single camera, add `--one-camera`.

Colour is not part of this workflow: the team grades in one click in their editor (the editor said so on 2026-11-27). Do not make LUTs. (The old step, kept only for reference: if `style/grade.json` exists, `pipeline.grade` could make one look per camera:)
`PY -m pipeline.grade match style/grade.json "<video>/out/looks" "<camera 1>" "<camera 2>" ...`
It writes one LUT per camera to `out/looks/`, named after the camera file, bringing its exposure, contrast and saturation to the team's finished videos and leaving its white balance alone. Pass on any "still off" line.

Then, in the background, a watchable preview of the cut for the editor:
`PY -m pipeline.preview "<video>/out/first-cut.xml" "<video>/out/first-cut-preview.mp4"`.

## 8. Compare with the reference first cut

`PY -m pipeline.compare "<video>" "<video>/out/first-cut.xml" "<first_cut_reference_dir>" --kind first-cut --language <language>`

It transcribes our cut and, the first time, each reference, so run it in the background. It writes `<video>/out/first-cut-reference-review.md`:

- **Style and pace**, always: pauses, share of silence, picture changes, loudness and speaking pace, ours against the references'.
- **Same recording**, when a reference was cut from this recording: how long each cut runs over the stretches both keep, the stretches one keeps and the other does not, passages only one of them says, and whether the reference goes further into the recording than our cut.

Read it. Where it says we differ, look for the cause before telling the editor: a difference in pauses points at step 5, a passage only ours says is usually a retake step 6 left in, a passage only the reference says is something we cut, and a reference that goes further into the recording usually means a camera file is missing from `1-raw/`. A difference in loudness is expected (we do not raise the level); picture changes are held to the finished videos' range, since our first cut uses every camera. When the reference cut a long passage that ours keeps, check whether the instructor redid all of it or only its end: the team once dropped a whole passage whose last sentence alone was redone, and the lead asked for it back. Fix what is plainly our mistake (for example, a retake left in: add it to `takes.json`, build again, compare again) and tell the editor the rest. Do not change the cut only to look like the reference: when it is another lesson, a difference in pace may be the lesson's own.

## 9. Tell the editor

Read `<video>/out/first-cut-report.md` and say, briefly:

1. The length before and after, how many pieces, and the report's "Picture:" line: which camera the cut shows and which file is which of the other framings.
2. The file: `<video>/out/first-cut.xml`, and the report's "Sound:" line saying which tracks carry what. In Premiere: File > Import. In DaVinci Resolve: set the project's frame rate and resolution to the footage first, then File > Import > Timeline, with "Automatically import source clips into media pool" ticked. The camera is on V1. With a sound recorder its sound is on A1 and the camera's own sound below it, switched off; otherwise the first camera's sound is on A1 and A2. Before exporting for review: fade the picture to black over the last half second, and raise the dialogue so it peaks near 0 dBFS, as the team's first cuts do (they sit at -11 to -15 LUFS; ours keeps the recorder's level).
3. The takes that were removed, as a short list, so they can check none was wanted, and the ones the agent was unsure of.
4. Anything under "Worth a look", including any voice the transcript missed that was kept.
5. The review against the reference first cut, `<video>/out/first-cut-reference-review.md`: every line under "Where we differ", and for the same recording, the stretches and passages one cut kept and the other did not, each with its time in our cut. Say what you already fixed.
6. Next: export it, upload it for review, and say "I got comments" when they arrive.

## What this cut does and does not do

Say this the first time an editor uses it:

- Sound comes from the sound recorder's file when `1-raw/` has one, lined up by its sound; otherwise from the first camera file. Where the recorder was not running, the camera's sound fills in and the report says so.
- Silences are cut to a short breath, measured from the sound. Every cut, including where a take was removed, starts and ends on the sound with 0.05 s to spare, so two sentences meet about 0.1 s apart, as in the team's cuts.
- Every file in the timeline states its whole length, so Resolve does not freeze the picture of a file used more than once.
- Every camera is used: the centred medium shot as the main camera, the wide shot on the greeting, then a cutaway to another angle about every 12 s. It does not know who is on screen or what looks best; the editor can move any switch. `--one-camera` keeps the centred shot throughout.
- Nothing is titled or scored; that comes with the comments. Nothing is graded either: the team grades in one click in their editor.
- The end runs 0.7 s past the last word; the fade to black and the level of the dialogue are the editor's, at export.
