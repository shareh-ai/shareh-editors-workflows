---
name: revise
description: Apply a lead's frame.io review comments to a first cut in Premiere, using the team's assets, and hand the editor a new project plus a report. Use when an editor says "revise", "apply the comments", or runs /revise.
---

# Revise: apply review comments to a first cut

You run a fixed pipeline. Scripts do the mechanical work, agents make the decisions, and you move files between them. Follow the steps in order. Do not skip a check, and do not do an agent's job yourself.

Commands below use `PY` for the project's Python: `.venv/Scripts/python` on Windows, `.venv/bin/python` on macOS. Run every command from the repository root. Quote every path: they contain spaces and Arabic.

## Rules

- Never edit the editor's Premiere project or footage. The Premiere step saves a new project next to the original.
- Never guess for the editor. When something is missing or unclear, ask, or leave it in the report.
- If any step fails, stop, show the editor the message the step printed, and say what they need to do. Do not work around a failed check.
- Keep the editor informed with one short line per step. No long explanations.

## Step 1: ask for everything up front

Ask the editor for all of this in one message, then wait:

1. A short name for this video, used as the job's folder name (for example `physics-07`).
2. The comments file exported from frame.io (Comments tab, the three-dot menu, Export Comments, CSV).
3. The first cut as a video file: the same file that was uploaded to frame.io.
4. Anything the comments assume: the instructor's name and title as they should appear on screen, the course name, special requests.
5. Confirmation that Premiere is open with the first cut's project, its sequence is the active one, and the Editing Pipeline panel is open and says "waiting".

If per-video VFX or 3D shots exist, they must already be in the asset library under `videos/<video name>/`. Say so.

## Step 2: check the machine

`PY -m pipeline.preflight config.json`

If it prints any `FAIL` line, show those lines and stop. If `config.json` does not exist, copy `config.example.json` to `config.json`, ask the editor for the three paths, fill them in, and run it again.

## Step 3: start the job

Read `jobs_dir`, `asset_library` and `language` from `config.json`. The job folder is `<jobs_dir>/<video name>`.

1. Create the job folder with `PY -c "from pipeline.job import create_job; from pathlib import Path; create_job(Path(r'<jobs_dir>'), '<video name>')"`. If it already exists, ask the editor whether this is a new review round (use a new name such as `physics-07-round2`) or a mistake.
2. Write the editor's answers from step 1, item 4, to `<job>/inputs.md`.
3. Refresh the asset catalog and copy it into the job:
   `PY -m pipeline.assets "<asset_library>" catalog/assets.json`
   then copy `catalog/assets.json` to `<job>/assets.json`.
4. Read the first cut from Premiere: `PY -m pipeline.bridge read "<job>"`
   If it says the panel did not connect, tell the editor what the message says to open, and run it again when they are ready.
5. Transcribe: `PY -m pipeline.transcribe "<first cut video>" "<job>" --language <language>`
   This can take a long time on a long video. Run it in the background and carry on with step 4 meanwhile; the triage agent needs it finished.

## Step 4: read the comments

Dispatch the `comment-intake` agent with: the job folder, the path of the comments file, and `fps` and `duration_s` from `<job>/timeline.json`.

If it reports that it could not read the file, show the editor its message and stop.

## Step 5: triage, then one pause

1. Wait for the transcript. Dispatch the `triage` agent with the job folder.
2. If it lists any `unclear` comments, show them to the editor in one message, as a numbered list with the time, the comment and the question. Tell them they can answer any, or skip any. Wait for the reply.
3. If the editor answered any, dispatch `triage` again with the job folder and the answers. Skipped ones stay `unclear`.

This is the only pause. After it, run to the end without asking.

## Step 6: plan the edits

1. Dispatch the `cuts` agent with the job folder. Wait for it: the other lanes need its result.
2. Dispatch `graphics`, `sound` and `colour` together, in one message, each with the job folder.
3. If an agent reports a comment it could not handle, edit that comment's record in `<job>/plan.json`: remove that lane from `lanes`; if no lane is left, set `status` to `human_only`, `unclear` or `asset_missing` as fits, with the agent's reason as `note`.
4. Merge and check: `PY -m pipeline.plan merge "<job>"`
5. If it prints errors, send each error to the agent whose lane it belongs to (entry ids start with `k` cuts, `g` graphics, `s` sound, `l` colour), have it rewrite its lane file, and merge again. Do this once. If errors remain, set the affected comments to `unclear` with the error as the note, delete their entries from the lane files, and merge again.

## Step 7: apply in Premiere

1. `PY -m pipeline.compile "<job>"`
2. Tell the editor: "Applying the edits in Premiere now. Please do not touch Premiere until I say it is done."
3. `PY -m pipeline.bridge apply "<job>"`
4. `PY -m pipeline.bridge preview "<job>"`
   If the preview fails, do not stop. Note that there is no preview and carry on.

## Step 8: review and report

1. Dispatch the `reviewer` agent with the job folder. Give it nothing else: not the other agents' replies, not your own opinion of the result.
2. `PY -m pipeline.report "<job>"`
3. Read `<job>/report.md` and tell the editor, in this order:
   - the summary line from the report
   - the name of the new Premiere project, from `saved_as` in `<job>/build-result.json`
   - where the report is
   - whether the reviewer had a preview to look at
   - the "Left for you" items, as a short list

Do not call the job finished or successful beyond what the report says.

## If the job is interrupted

Everything is in the job folder. To continue, look at which files exist and resume at the first step whose output is missing. Never run step 7.3 twice for the same job: it would apply the edits a second time. If `build-result.json` exists, the edits were applied.
