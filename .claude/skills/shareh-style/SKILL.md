---
name: shareh-style
description: Learn the team's house style from a few finished videos they are happy with, and write it down so every later edit and review follows it. Run once for the team, and again when the style changes. Use when someone runs /shareh-style or asks to teach the tools the team's style.
---

# Shareh style: learn the house style from reference videos

The result is `style/style-profile.md`. The graphics, sound and colour agents read it before deciding anything, and the reviewer checks results against it.

`PY` is `.venv/Scripts/python` on Windows, `.venv/bin/python` on macOS. Run from the repository root.

## Steps

1. **Ask** for five or six finished videos the team is happy with: file paths. Fewer works; say that the profile is weaker with one or two.
2. **Measure.** `PY -m pipeline.style measure "<video 1>" "<video 2>" ...`
   This reads each video fully, so it takes a few minutes. It writes numbers to `style/measurements/` and frames to `style/frames/`.
3. **The house look: skip.** The team grades in one click in their editor (said 2026-11-27), so this step is not run. For reference only: `PY -m pipeline.grade measure style/grade.json "<video 1>" "<video 2>" ... --like "<one raw camera file of the team's studio>"`
   It measures the presenter's frames (those most like the camera's colours, so boards and B-roll are left out): exposure, contrast, saturation, white balance. Later first cuts bring each camera to it with a LUT. Ask the editor for the raw camera file; without one, leave `--like` out and say the measure includes board and B-roll frames.
4. **Study.** Dispatch the `style-study` agent with the repository root. It writes `style/style-profile.md`.
5. **Show the editor** the profile's rules as a short list, and ask them to correct anything that is wrong or was a one-off. Apply their corrections to the file. Their word outranks the measurements.

## Say once

The profile covers what can be measured or seen in still frames: how fast the cutting is, how loud the result is, where titles and board pictures sit and how they look. It cannot hear a music choice or see an animation move.
