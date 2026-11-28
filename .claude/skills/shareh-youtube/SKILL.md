---
name: shareh-youtube
description: Join finished videos into one timeline, back to back, for a long YouTube video. Use when an editor wants to merge two or more finished videos for YouTube, or runs /shareh-youtube.
---

# Shareh YouTube: finished videos in one timeline

`PY` is `.venv/Scripts/python` on Windows, `.venv/bin/python` on macOS. Run from the repository root. Read `videos_dir` from `config.json`.

## Steps

1. **Ask, in one message:** which finished videos to join and in what order, and a name for the long video. They can name videos from `videos_dir` (their render in `5-final/` is used) or give file paths.
2. **Check each file exists.** If a named video has no render in `5-final/`, say which and stop.
3. **Join.**
   `PY -m pipeline.youtube "<videos_dir>/youtube/<name>.xml" "<name>" "<video 1>" "<video 2>" ...`
4. **Tell the editor:**
   - the file, and that it opens in Premiere with File > Import as one sequence
   - where each join falls, from the "joins at" line
   - every "check:" line it printed: a video of a different size was scaled to fit, or a video has a different frame rate

## Say once

There is no review against the team's references here: each joined video is a signed-off render, unchanged, that was compared with them when it was made.

The first video sets the frame size and frame rate. The videos are placed back to back with nothing between them: an intro, an outro or a title card at the join is the editor's to add.
