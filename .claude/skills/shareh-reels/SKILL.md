---
name: shareh-reels
description: Cut vertical reels from a finished, signed-off video. Picks the strongest moments, lets the editor choose, and hands back one finished 1080x1920 MP4 per reel, the presenter framed, boards and banners shown whole, captions burned in. Use when an editor asks for reels, shorts or TikToks from a finished video, or runs /shareh-reels.
---

# Shareh reels: finished vertical videos from the final render

Each reel is a finished 1080x1920 MP4 of one stretch of the final render, ready to post, with an `.srt` of its captions beside it. Nothing has to be framed or captioned by hand.

- **Picture.** Four times a second the reel looks at what is on screen. A house camera framing (the centred, side or wide shot) is cropped to 9:16 around the presenter, the crop centred where the picture moves. A board, B-roll, a transition, or the presenter under a yellow banner or tag is shown whole, across the width, over a blurred copy of itself, so no text on screen is cut off.
- **Captions.** Two or three words at a time, white with a black outline, in the lower part of the frame above where the like and share buttons sit, from the transcript of the final render, proofread first.

`PY` is `.venv/Scripts/python` on Windows, `.venv/bin/python` on macOS. Run from the repository root. Read `videos_dir` and `language` from `config.json`.

## Steps

1. **Which video.** `PY -m pipeline.video list "<videos_dir>"`. Use the one with a final render if there is only one; otherwise ask.
2. **The final render.** It must be in `<video>/5-final/`. If the folder is empty, ask the editor to put the finished render there and wait.
3. **Hear it.** `PY -m pipeline.words transcribe "<video>" "<the final render>" --language <language>`
   Slow on a long video; run it in the background and say so.
4. **Pick.** Ask the editor how many reels they want and how long (default: five, 30 to 60 seconds each). Dispatch the `reel-picker` agent with the video folder, the name of the final render, and those two answers. It writes `<video>/.work/reels/picks.json`.
5. **Let the editor choose.** Show the picks as a numbered list: title, from when to when, the opening line, and why. They may drop any, ask for a different start or end, or ask for more. Edit `picks.json` to match. Do not make reels for picks they dropped.
6. **Captions.** `PY -m pipeline.reels captions "<video>"`
   It moves each pick's edges onto the words, so no word is cut and each reel ends on a short breath (it prints any pick it moved), and writes `<video>/.work/reels/NN-captions.json` for each reel: its lines, each with a start, an end and the text.
7. **Proofread the captions yourself.** The speech model misspells words and splits or merges them. Read each `NN-captions.json` with the lesson in mind and correct the `text` of every line: the spelling of each word as the instructor said it, in their own Egyptian Arabic (do not turn it into formal Arabic, do not paraphrase, do not add or drop words that were said), and the subject's terms spelled right (for example القشرة الأرضية, الوشاح, الأستينوسفير, الصفائح التكتونية). Leave every `start_s` and `end_s` as it is. Keep each line to what fits on one line: if a correction makes a line longer than about four words, move a word to the next line.
8. **Render.** `PY -m pipeline.reels render "<video>"`
   About half a minute per reel. It writes `<video>/out/reels/NN <title>.mp4` and `.srt`, and `reels.md`.
9. **Check one yourself** before telling the editor: take a frame from a presenter moment and one from a board moment of the first reel (`ffmpeg -ss <s> -i "<reel>" -frames:v 1 "<scratch>.png"`) and look at them. The presenter should sit in the middle of the frame, the board should be whole, the captions readable. If the presenter is cut off, say where.
10. **Tell the editor.** The reels are in `<video>/out/reels/`, one MP4 per reel, ready to post, with an `.srt` for platforms that take captions separately. List each with its length and title.

## Say once

- The reels are rendered, not timelines: they need no software to open, and their size, framing and captions are already done. To change a caption, edit `.work/reels/NN-captions.json` and render again.
- The framing follows where the picture moves, so the presenter stays in the frame on every camera. Boards, B-roll and moments with a banner are shown whole instead of cropped.
- Music and reel-specific graphics are theirs to add.
- The picks come from what is said, not from what is seen.
- There is no review against the team's references here: a reel is a stretch of the signed-off render, and the references are whole lessons, not reels.
