# One round of changes

Used by `/shareh-comments` and `/shareh-polish`. A round takes the newest timeline in the video's `out/` folder, applies a set of comments to it, and hands back the next timeline. It never renders video and never changes the editor's files.

`PY` is the project's Python: `.venv/Scripts/python` on Windows, `.venv/bin/python` on macOS. Run every command from the repository root. Quote every path.

`<video>` is the video's folder. `<library>` is `asset_library` from `config.json`.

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
14. **Review.** Dispatch the `reviewer` agent with the job folder only.
15. **Report.** `PY -m pipeline.report "<job>"`
16. **Hand over.** `PY -m pipeline.video finish-round "<video>" N`

## Tell the editor

In this order, briefly:

1. The summary line from `<video>/out/round-N-report.md`.
2. The new timeline, `<video>/out/round-N.xml`, and how to open it: in Premiere, File > Import. It arrives as a new sequence.
3. What is real and what is a marker: cuts, pictures, shots and sounds are in the timeline; motion graphics, looks, camera switches and volume changes are markers at the right moment saying what to do.
4. The "Left for you" items as a short list.
5. That they can ask for changes in plain words. Remind them once: ask for changes before doing hand work in Premiere, because the next timeline is built from this one, not from what they change by hand.

Do not call the round finished or successful beyond what the report says.
