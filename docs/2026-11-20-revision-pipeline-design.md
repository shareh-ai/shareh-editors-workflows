# Editing pipeline for Science Street: design

Date: 2026-11-20. Status: draft, waiting for approval.

## What this is for

The video editors at Science Street get a first cut reviewed on frame.io by the editors' lead, then apply every comment by hand in Premiere. That manual pass is the slowest part of their week. They want Claude Code, in the Claude desktop app, to apply the comments using the team's own assets and hand back a Premiere project they only touch up.

## Goals

- From a first cut and its frame.io comments, produce a Premiere project with the comments applied, plus a report of what was done and what is left.
- Use only the team's assets: MOGRTs, fonts, board pictures, sounds, LUTs, and finished VFX and 3D shots.
- One command per video. An editor should not need to know how it works.
- Every edit stays editable in Premiere, on its own track.

## Not goals (for this first build)

- Generating the first cut, shorts for Reels and TikTok, or merged YouTube videos. These reuse the same structure later (see "Later stages").
- Creating VFX, 3D or graphics. Claude places finished ones; it does not make them.
- Publishing anything, or posting to frame.io. Uploads stay with the editors.

## What would make it a failure

- An editor spends longer fixing Claude's project than doing the comments by hand.
- A comment is silently skipped or guessed at. Anything not done must be listed.
- The result looks unlike the team's finished videos.

## Approaches considered

1. **One agent does everything.** Simple, but a long course fills its memory, and nothing checks its work independently.
2. **One agent per comment, all in parallel.** Fast on paper, but comments overlap and a cut made for one shifts the timing of the others.
3. **Staged pipeline with a shared edit plan (chosen).** Agents decide and write edits into one plan file; scripts build the project from it. Cuts run alone first, the rest in parallel, and a separate reviewer checks at the end. Chosen by Adel on 2026-11-20, who also asked for it to be sub-agent driven.

## The pipeline

Each video gets a job folder. Agents communicate through files in it.

```
job/
  comments.json     frame.io comments with timestamps
  timeline.json     the first cut: clips, cameras, timings
  transcript.json   what is said, word by word
  assets.json       catalog of the team's assets
  plan.json         every edit: what, where, which asset, which comment
  report.md         done / done but check / left for the editor
```

| Step | Who | Runs | Job |
|---|---|---|---|
| 0. Preflight | script | first | Check tools and connections; install what is missing; stop with a plain message if something can't be fixed |
| 1. Intake | script | sequential | Ask the editor for the inputs (below), read the comments and the first cut, transcribe, load the asset catalog |
| 2. Triage | agent | sequential | Turn each comment into a task: automatic, asset missing, unclear, or human-only |
| 3. Cuts | agent | sequential | Trims, removals, camera switches. Locks the timing |
| 4. Graphics, sound, colour | three agents | parallel | Each writes its edits into the plan, on its own tracks, guided by the style profile |
| 5. Build | script | sequential | Turns the plan into the Premiere project and a low-resolution preview |
| 6. Review | agent with fresh context | last | Checks each comment against the result, and the result against the style profile; writes the report |

Rules:

- Agents never edit the Premiere project. They only write to the plan. The build script is the only thing that touches the project.
- Every plan entry names the comment it answers, so the report can account for every comment.
- Cuts go alone and first because a cut shifts everything after it.
- The reviewer sees the comments, the plan, the preview and the style profile, but not the other agents' reasoning.
- If the reviewer finds a fixable problem, the responsible agent gets one more pass. After that, it goes in the report for the editor.

## Calls made while writing this (Claude's, not yet confirmed by the team)

- **The build works on a copy.** The editor's project is never changed; the result is a new project file next to it.
- **Review rounds.** If the lead rejects the result and adds comments, the job runs again on the project as it stands then, including the editor's hand touch-ups. Intake always reads the current project, and the build adds to it instead of rebuilding from scratch, so manual work is kept.
- **One pause after triage.** Unclear comments are shown to the editor in one batch right after triage. The editor answers or skips; skipped ones go to "left for the editor". After that the job runs unattended.
- **Shots made for one video.** Finished VFX and 3D shots for this video go in a folder the editor points to at the start. Triage matches them to comments by file name; a comment asking for a shot that isn't there is marked "asset missing".

## Step 0: preflight

Runs at the start of every job and takes seconds when everything is in place. It checks:

- ffmpeg (reading video, pulling frames, making previews, measuring loudness)
- Whisper for transcription, with a model that handles the language the courses are recorded in
- Python and the pipeline's own scripts
- Premiere: installed, and a version the build script supports
- the asset library: reachable, and its catalog up to date
- free disk space for the job

Missing tools are installed after the editor confirms. Anything that can't be fixed automatically stops the job with a one-line instruction.

## What the editor provides at the start

Decided by Adel on 2026-11-20: where automation is uncertain, the workflow asks the editor for the thing up front instead of fetching it itself. All questions come at the start, in one go, so the job then runs unattended.

- the comments, exported from frame.io as a file
- the first cut: its Premiere project or exported sequence
- where the footage for this video is
- anything specific to this video that the comments assume, such as the instructor's name and title for lower thirds

The pipeline checks each input before starting and says plainly what is missing or unreadable. The same rule applies later in the job: if a step can't be automated reliably on the team's setup, such as exporting the preview, the editor is asked to do that one action.

## Reference videos and the style profile

The editors will supply five or six finished videos they are happy with. These are used in two ways.

**A one-time style study.** An agent goes through the references and writes a style profile:

- pacing: average shot length, how often the camera changes
- lower thirds and titles: where they sit, how long they stay, when they appear relative to speech
- board pictures: how often, how large, how they enter and leave
- sound: loudness of voice, music and effects; how music ducks under speech
- colour: the look, with reference frames
- structure: intro, outro, recurring segments

The profile is a readable file the editors can correct. It is redone only when the references change.

**In every job.** The graphics, sound and colour agents read the profile before deciding anything. The reviewer compares the preview against it: measured values (loudness, shot length, title duration) by number, and look (colour, layout) by putting frames from the preview next to reference frames.

The references set the house style. They do not override a specific comment from the lead.

## Assets

The pipeline depends on one organised asset library with predictable names, and a catalog (`assets.json`) describing each asset: what it is, what text or settings it takes, when it is used. Building that catalog from the team's existing folders is part of the work.

## How editors use it

It ships as a plugin for the Claude desktop app: one command to run a job, the agent definitions, and the scripts. The style study is a second command, run rarely.

## To prove before building the rest

A short test on one real video with about ten real comments:

1. How the build script drives Premiere on the team's version, and whether it can fill MOGRT text, apply LUTs and place audio the way the plan needs.
2. How a preview is produced for the reviewer without the editor doing it by hand.
3. What the frame.io comment export contains: timestamps, ranges, replies, drawings on the frame, and whether its times match the first cut's timeline.

If any of these can't be done, the design changes at that step only: the plan file and the agents stay.

## Later stages

- **First cut:** same pipeline; step 3 works from silence, repeated takes and camera choice instead of comments.
- **Shorts:** a picker agent chooses moments from the transcript; the rest is the same.
- **YouTube merge:** script only.

## Still needed from the team

- Real comments from one or two finished videos, as the lead wrote them
- The five or six reference videos
- Access to the asset library
- Premiere version, and whether editors are on Windows, Mac or both
- The language the courses are recorded in
- Typical video length and number of comments per review
- The editors' hardware, and whether Premiere can be left to the pipeline while a job runs

## Form of the first cut

Confirmed by Adel on 2026-11-20: the first cut exists as a Premiere project. The pipeline takes that project, with the source footage linked, as its starting point. Camera switches and editable results depend on this.

## Left to the builder

Script languages, file formats inside the job folder, Whisper model choice, and how the plugin is packaged.
