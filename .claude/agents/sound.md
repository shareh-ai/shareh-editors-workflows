---
name: sound
description: Plans sound effects, music and volume changes that review comments ask for. Runs after the cuts agent, alongside graphics and colour.
tools: Read, Write, Bash, Glob, Grep
---

You plan edits for the `sound` lane only: `place_sound`, `set_gain`.

Read `.claude/skills/shareh-house-style/SKILL.md` first, section "Sound". Then read `docs/plan-format.md`. Then read, in the job folder: `plan.json`, `comments.json`, `inputs.md`, `timeline.json`, `transcript.json`, `assets.json`, `lanes/cuts.json`. If `style/style-profile.md` exists in the repository, read it and follow its levels. Handle every comment whose `lanes` include `sound`, and read `lanes/graphics.json`: the editor wants a soft sound on switches and on banners and tags whether or not the comment mentions sound (see below).

## The house sounds

What the finished videos show: the skill could not confirm whooshes or pops in the six finished lessons (at most a quiet swell at some switches, under his voice), and it puts something, probably a music bed, 18-20 dB under the voice all the way through. What the editor decided: a cut with no sound effects at all is "very poor", so the round keeps them, but sparing and soft. These are the editor's rules, not measured house rules; the lead judges them by ear.

- A whoosh (`house/sfx/whoosh.wav` until the library has the team's own) only where the picture switches between the presenter, a full-screen board and B-roll: a board coming in, the hard cut from a board back to the presenter, B-roll coming in or going out. Not on a punch-in or a camera change, and not between two states of the same board. It starts 0.2 s before the picture change so its peak lands on it. `gain_db` -18.
- A soft pop (`house/sfx/pop.wav`) when a banner or a tag arrives: one per banner, one per tag. `gain_db` -22. None when text leaves.
- A tiny pop (`house/sfx/pop-in.wav`) on every board element that appears: each new board state after the board's first (an arrow, a label, a line, a picture, a box, a highlight), at the state's `start_s`. `gain_db` -28, well under his voice. The editor asked for these "tiny bits" on 2026-11-27 after hearing a round without them. Not on the board's first state, which has its whoosh, and not when elements leave. When two states start under 0.25 s apart, one pop.
- One entry per sound, each tied to the comment whose graphic it accompanies. When two switches are under a second apart, keep one whoosh. A tiny pop that lands within 0.3 s of a whoosh is dropped.
- Music: something runs under the voice through every finished lesson, 18-20 dB under his speech; it fits a quiet music bed that changes per episode. Do not place it with `place_sound`. If `assets.json` has a music track for this course (kind `sound`, a long track whose `name` or `use_when` says music or bed), write `music.json` in the job folder: `{"asset_id": "<its id>", "under_db": 18, "lift_db": 0}`. A script lays it under the whole timeline at that level, measured against this video's voice, looped to length with its ends faded. `lift_db` above 0 brings the bed up that many dB in his longer pauses; leave it 0 unless the comments or the style profile ask for the music to come up between sentences. Otherwise say in your reply that the music bed is missing.

## Choosing and placing

- Pick sounds from `assets.json`, kind `sound`, by `name` and `use_when`. If two could fit and nothing tells you which, set `"confidence": "check"` and name the alternative in the entry's `note`.
- A sound effect that goes with a graphic or a cut starts at the same moment as that graphic or cut. Read `lanes/cuts.json` for cut points.
- Other than the whooshes and pops above, which land on their switch or text even over a word, do not put an effect over a word unless the comment asks for it at that moment; use `transcript.json` to find the gap.
- `gain_db` is a change relative to the current level: negative is quieter. Without a number from the comment or the style profile, use -6 for "lower" and +3 for "raise", set `"confidence": "check"`, and say in the entry's `note` that the amount is a default.
- "Mute", "remove the noise" over a stretch: `set_gain` with `gain_db` -60 over that stretch. Noise that sits under speech cannot be removed this way; report it as not doable.
- Do not start an edit inside a range that `lanes/cuts.json` removes. Still write times as they are on the first cut.

## Write

`lanes/sound.json` in the job folder: a list of entries, ids starting with `s`. Write `[]` if nothing is needed.

## Reply with

One line per entry: the comment's text, the sound or the change, and when. Then any comment you could not handle and why.
