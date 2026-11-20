---
name: shareh-polish
description: Change something in a video's newest timeline from the editor's own words, such as "the cut at 2:06 is too tight" or "move the board picture two seconds later", and hand back the next timeline file. Use when an editor asks for a change to a result they have looked at, or runs /shareh-polish.
---

# Shareh polish: changes in the editor's words

`PY` is `.venv/Scripts/python` on Windows, `.venv/bin/python` on macOS. Run from the repository root. Read `videos_dir` from `config.json`.

## 1. Which video

`PY -m pipeline.video list "<videos_dir>"`. Use the one video that has a timeline if there is only one; otherwise ask.

## 2. Say this once, before the first polish of a video

The next timeline is built from the newest one in `out/`, not from what was changed by hand in Premiere. If they have already placed titles or looks by hand, those will not be in the new timeline. Ask whether to go ahead.

## 3. Write the request down as comments

Save the editor's request to `<video>/4-comments/round-N.txt`, where N is the next round, as one line per change:

```
<time> | <what they asked, in their words>
```

- The time is where the change applies on the newest timeline, as `MM:SS` or `H:MM:SS`. Take it from what they said. A range is `<start>-<end>`.
- If a request gives no time and you cannot tell where it applies, ask. Do not guess a time.
- A request about the whole video uses `00:00`.
- Keep their words. Do not turn "too tight" into a number; the agents decide that and mark it for checking.

A change that undoes an earlier edit cannot simply be reversed in a timeline that already has it: say what can be done instead. For example, footage that was cut out cannot be brought back from the newest timeline; offer to redo the round it was cut in without that cut.

## 4. Run the round

Follow `docs/round.md` from step 1 to the end, using that file.
