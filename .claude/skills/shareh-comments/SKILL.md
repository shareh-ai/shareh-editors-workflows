---
name: shareh-comments
description: Apply the lead's review comments to a video's newest timeline and hand back the next timeline file plus a short report. Use when an editor says "I got comments", "the comments are in", "apply the comments", pastes review comments, or runs /shareh-comments.
---

# Shareh comments: apply the lead's review

`PY` is `.venv/Scripts/python` on Windows, `.venv/bin/python` on macOS. Run from the repository root. Read `videos_dir` and `asset_library` from `config.json`.

## 1. Which video

`PY -m pipeline.video list "<videos_dir>"`

If exactly one video is waiting for comments or has a round done, use it and say which. Otherwise ask which video.

## 2. Get the comments into the video's folder

The comments must end up as one file in `<video>/4-comments/`, named `round-N` where N is the next round. Take them whichever way the editor offers:

- **Pasted into the chat:** save the text exactly as pasted to `4-comments/round-N.txt`. Do not tidy, translate or reorder it.
- **An exported file** (frame.io: Comments tab, three-dot menu, Export Comments, CSV): if it is already in `4-comments/`, use it; if they give a path elsewhere, copy it in.
- **From frame.io in the browser:** only if the editor asks for this. Open the review link they give you in the browser. If it asks for a sign-in, ask the editor to sign in themselves in the browser pane; never type a password. Read the comments with their timecodes and replies from the page and save them as text to `4-comments/round-N.txt`. Then tell the editor how many you read and ask them to confirm the count matches what they see, because a page can hide comments behind filters or scrolling.

If nothing was given yet, ask for the comments in one line and name the three ways.

## 3. Run the round

Follow `docs/round.md` from step 1 to the end, using that comments file.

## Things to remember

- The comments' times must be times in the video the lead watched. That video should be the export of the newest timeline in `out/`. If the editor changed the cut by hand before uploading, the times will be off: ask if you see comments landing in odd places, such as past the end.
- A second review is the same command again. It builds on `round-1.xml`, and so on.
