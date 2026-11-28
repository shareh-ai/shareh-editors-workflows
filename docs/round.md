# One round of changes

Used by `/shareh-comments` and `/shareh-polish`. A round takes the newest timeline in the video's `out/` folder, applies a set of comments to it, and hands back the next timeline. It never renders video and never changes the editor's files.

`PY` is the project's Python: `.venv/Scripts/python` on Windows, `.venv/bin/python` on macOS. Run every command from the repository root. Quote every path.

`<video>` is the video's folder. `<library>` is `asset_library` from `config.json`. `<final references>` is `final_reference_dir` from `config.json`; if it is not set, run the `shareh-setup` skill first.

## Rules

- Scripts do the mechanical work and agents make the decisions. Do not do an agent's job yourself, and do not skip a check.
- If a step fails, stop, show the editor what the step printed, and say what they need to do.
- One short line to the editor per step. No long explanations.
- Give each agent only what its step lists. The reviewer in particular gets nothing but the job folder.

## Steps

1. **Open the round.** `PY -m pipeline.video start-round "<video>"` prints the round's working folder, called `<job>` below. Its name ends in the round number `N`.
   If it says a round was started but not finished, ask the editor whether to continue it or start it again (deleting that folder).
2. **Assets.** `PY -m pipeline.video assets "<video>" "<library>" catalog/assets.json "<job>/assets.json"`
3. **Notes.** Copy `<video>/3-notes.md` to `<job>/inputs.md`.
4. **The timeline.** Read `based_on` from `<job>/round.json`, then:
   `PY -m pipeline.xmeml read "<job>" "<video>/out/<based_on>"`
5. **What is said.** `PY -m pipeline.words map "<video>" "<job>"`
   If it says a recording is not transcribed, transcribe it with
   `PY -m pipeline.words transcribe "<video>" "<that file>" --language <language>` and run the map again.
6. **Comments.** Dispatch the `comment-intake` agent with: the job folder, the path of this round's comments file in `<video>/4-comments/`, and `fps` and `duration_s` from `<job>/timeline.json`. If it cannot read the file, show its message and stop.
7. **Triage.** Dispatch the `triage` agent with the job folder.
8. **The one pause.** If triage lists `unclear` comments, show them to the editor in one numbered list (time, comment, question). They may answer any and skip any. If they answered any, dispatch `triage` again with the job folder and the answers. After this, run to the end without asking.
9. **Cuts.** Dispatch the `cuts` agent with the job folder and wait for it.
10. **Graphics, sound, colour.** Dispatch all three in one message, each with the job folder.
11. **Leftovers.** If an agent reports a comment it could not handle, edit that comment in `<job>/plan.json`: remove that lane from `lanes`; if no lane is left, set `status` to `human_only`, `unclear` or `asset_missing` as fits, with the agent's reason as `note`.
12. **Merge.** `PY -m pipeline.plan merge "<job>"`
    If it prints errors, send each to the agent whose lane it belongs to (ids start with `k` cuts, `g` graphics, `s` sound, `l` colour), have it rewrite its file, and merge again. Once. If errors remain, set those comments to `unclear` with the error as the note, remove their entries from the lane files, and merge again.
13. **Write the timeline.** `PY -m pipeline.compile "<job>"` then `PY -m pipeline.xmeml apply "<job>"`
    If a cut goes through a transition, tell the editor which and stop: nothing was written.
    **Music bed.** If the sound agent wrote `<job>/music.json`, find its `asset_id` in `<job>/assets.json` and run:
    `PY -m pipeline.music "<job>/round-N - Claude.xml" "<that asset's path>" --under <under_db> --lift <lift_db>`
    It lays the bed under the whole timeline on its own audio track, at its level under this video's voice. If it fails, tell the editor the music bed is missing and why, and carry on.
14. **Compare with the reference finished videos.**
    `PY -m pipeline.compare "<video>" "<job>/round-N - Claude.xml" "<final references>" --kind final --language <language> --out "<job>/reference-review.md"`
    It transcribes the new timeline's dialogue (and each reference, the first time), so run it in the background. Our side is the dialogue before the mix and music: read its loudness and silence with that in mind. Loudness and picture changes are flagged only outside the whole range of the finished videos (they differ from each other by 8.5 LU and 7.6-15.5 changes a minute).
15. **Preview.** `PY -m pipeline.preview "<job>/round-N - Claude.xml" "<video>/out/round-N-preview.mp4"`.
    An MP4 of the whole new timeline, graphics, motion, music and sound included, the cameras through their house look, so the editor can watch the round before opening it. It takes a few minutes: run it in the background, alongside the review.
16. **Review.** Dispatch the `reviewer` agent with the job folder only.
17. **Report.** `PY -m pipeline.report "<job>"`
18. **Hand over.** `PY -m pipeline.video finish-round "<video>" N`. It also hands over `out/round-N-reference-review.md`.

## Tell the editor

In this order, briefly:

1. The summary line from `<video>/out/round-N-report.md`.
2. The preview, `<video>/out/round-N-preview.mp4`, to watch first. The new timeline, `<video>/out/round-N.xml`, and how to open it: in DaVinci Resolve, a new project (or the old clips deleted from the Media Pool), File > Import > Timeline with "Automatically import source clips into media pool" ticked; in Premiere, File > Import.
3. What is in the timeline: the cuts, the board states and on-screen text drawn in the house style (the shareh-house-style skill) with their motion as short clips with transparency (a board comes in behind the brush stroke and leaves on a cut; banners morph in and out; tags unfurl and roll up), B-roll, and the soft whooshes and pops on their own audio tracks (the editor's choice: the finished videos could not confirm them, so they are kept quiet and few). Looks and volume changes are markers. The music bed, if one was laid, on the bottom audio track at its level under the voice (the file is in `<job>/music/`). Say which house assets are still placeholders (the board plate, the sound effects, the font) and what is missing (music, shots that do not exist).
4. The "Left for you" items as a short list.
5. The review against the reference finished videos, `<video>/out/round-N-reference-review.md`: every line under "Where we differ", and the reviewer's "Against the reference" lines.
6. That they can ask for changes in plain words. Remind them once: ask for changes before doing hand work in Premiere, because the next timeline is built from this one, not from what they change by hand.

Do not call the round finished or successful beyond what the report says.
