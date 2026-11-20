---
name: shareh-reels
description: Cut vertical reels from a finished, signed-off video. Picks the strongest moments, lets the editor choose, and hands back one vertical timeline file per reel. Use when an editor asks for reels, shorts or TikToks from a finished video, or runs /shareh-reels.
---

# Shareh reels: vertical timelines from the finished video

Each reel is a 1080x1920 timeline of one stretch of the final render, scaled so the picture fills the height. No video is rendered.

`PY` is `.venv/Scripts/python` on Windows, `.venv/bin/python` on macOS. Run from the repository root. Read `videos_dir` and `language` from `config.json`.

## Steps

1. **Which video.** `PY -m pipeline.video list "<videos_dir>"`. Use the one with a final render if there is only one; otherwise ask.
2. **The final render.** It must be in `<video>/5-final/`. If the folder is empty, ask the editor to put the finished render there and wait.
3. **Hear it.** `PY -m pipeline.words transcribe "<video>" "<the final render>" --language <language>`
   Slow on a long video; run it in the background and say so.
4. **Pick.** Ask the editor how many reels they want and how long (default: five, 30 to 60 seconds each). Dispatch the `reel-picker` agent with the video folder, the name of the final render, and those two answers. It writes `<video>/.work/reels/picks.json`.
5. **Let the editor choose.** Show the picks as a numbered list: title, from when to when, the opening line, and why. They may drop any, ask for a different start or end, or ask for more. Edit `picks.json` to match. Do not write timelines for picks they dropped.
6. **Write.** `PY -m pipeline.reels "<video>"`
7. **Tell the editor.** The files are in `<video>/out/reels/`, one per reel, plus `reels.md`. In Premiere: File > Import; each arrives as a vertical sequence.

## Say once

- The picture is scaled to fill the height, so the sides are cropped and it is centred. Where the speaker or the board sits off-centre, the editor moves the picture left or right.
- Captions, music and any reel-specific graphics are theirs to add.
- The picks come from what is said, not from what is seen.
