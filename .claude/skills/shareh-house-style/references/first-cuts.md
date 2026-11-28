# The team's first cuts, and what the review turns them into

Ten first cuts made by the team: the six of G2-U4-L01 (V01 to V06), whose finished videos are measured in `finals.md`, and four of another lesson with no finished video yet (G2-U4-L02-V02, V03, V04 and G2-U4-L2-V01). For the six, the first cut is set beside the finished video. For L01-V02, whose raw recording is `F:\shareh-videos\C0421` (four cameras and a Zoom recorder), the first cut is also set beside the recording, so every cut the team made is known.

## How these numbers were made

- **Extracts:** each file's sound as 16 kHz mono, and its picture at 25 frames a second scaled to 64x36, kept in `F:\shareh-scratch\firstcuts\`. Contact sheets every 2 s at 192 px wide.
- **Which camera:** each frame correlated (grey, mean and spread removed) with the median frame of each of C0421's four cameras: centred medium (C0421_2), medium from the left with the window (C0421), medium from the right with the set board (C0421_3), wide (C0421_1). A frame matching one at 0.6 or more is that angle. The cameras stood in the same places for every lesson: the finished videos' presenter frames match these at 0.65–0.95.
- **Boards:** the frame's outer ring against `assets/board/board-plate.png`, as in `finals.md`.
- **Jump cuts:** a frame difference that stands out 2.5 times from the six frames each side. On L01-V02, where the real joins are known, this found 77 of the 123 joins and 31 moments with no join (a big gesture): treat these counts as ±30 %.
- **Pauses:** the 10 ms loudness against each file's own floor (`pipeline.firstcut.quiet_level`, a quarter of the way from the floor to the voice); a gap is a quiet run inside the video. These are measured the same way as `pipeline.compare` measures them, not the way `finals.md` counted pauses (0.3 s, 14 dB under the speech), so the two files' pause counts do not compare.
- **First cut against final:** every 1 s piece of the final's loudness, each 0.1 s, matched in the first cut's (`pipeline.compare.match_pieces` and `anchors`); runs with one offset are the same stretch; a step in the offset is sound taken out or put in. 58–90 % of the pieces matched (the music under the final spoils the rest), always in order.
- **The team's cut against the recording (L01-V02 only):** the same matching between the first cut and the Zoom recording, giving every join: where it is, how much of the recording it skips, and the silence left at it.
- **Words:** faster-whisper small, Arabic, on the GPU. Rough: use it for openings, endings and rates, not single words.
- **Loudness:** ffmpeg ebur128 on the file's own stereo sound.

## Summary table

| | L01-V01 | L01-V02 | L01-V03 | L01-V04 | L01-V05 | L01-V06 | L2-V01 | L02-V02 | L02-V03 | L02-V04 |
|---|---|---|---|---|---|---|---|---|---|---|
| Length | 4:29.2 | 4:41.5 | 6:54.0 | 6:55.5 | 6:51.4 | 6:09.1 | 7:21.4 | 6:24.5 | 5:19.6 | 6:41.7 |
| Camera | centre 100 % | centre 100 % | centre 100 % | centre 100 % | centre 100 % | centre 100 % | centre 100 % | centre 100 % | centre 100 % | centre 100 % |
| Boards, banners, tags, B-roll | none | none | none | none | none | none | none | none | none | none |
| Jump cuts per minute (from the picture) | 24 | 23 (26 real joins) | 24 | 17 | 22 | 18 | 17 | 23 | 20 | 20 |
| Gaps of 0.1 s or more per minute | 58 | 55 | 57 | 50 | 55 | 52 | 54 | 52 | 55 | 52 |
| Typical gap / 9 in 10 are shorter than | 0.14 / 0.23 s | 0.15 / 0.27 s | 0.14 / 0.27 s | 0.15 / 0.31 s | 0.14 / 0.23 s | 0.14 / 0.25 s | 0.14 / 0.26 s | 0.14 / 0.23 s | 0.14 / 0.23 s | 0.13 / 0.23 s |
| Pauses of 0.3 s or more per minute | 2.2 | 3.4 | 3.6 | 5.6 | 2.0 | 2.8 | 2.2 | 2.5 | 1.3 | 0.7 |
| Longest pause | 0.52 s | 0.57 s | 0.47 s | 0.67 s | 0.49 s | 0.39 s | 0.43 s | 0.53 s | 0.49 s | 0.48 s |
| Silence before the first word / after the last | 0.02 / 0.65 s | 0.02 / 0.69 s | 0.05 / 1.01 s | 0.03 / 1.70 s | 0.03 / 0.71 s | 0.03 / 0.46 s | 0.02 / 0.17 s | 0.03 / 0.73 s | 0.02 / 0.54 s | 0.06 / 0.77 s |
| Picture at the end | fade to black over the last 0.48 s, all ten | | | | | | | | | |
| Words per minute, running / of speech | 151 / 200 | 150 / 197 | 141 / 188 | 138 / 181 | 148 / 194 | 147 / 194 | 153 / 197 | 144 / 187 | 142 / 188 | 143 / 186 |
| Loudness, range, true peak | −11.4 LUFS, 7.5 LU, +0.5 | −11.0, 7.4, +0.8 | −15.4, 7.7, +0.3 | −10.9, 8.8, +0.5 | −10.7, 6.8, +0.5 | −11.9, 7.6, +0.4 | −13.6, 7.6, +0.3 | −11.8, 8.6, +0.3 | −11.2, 6.9, +0.3 | −14.2, 7.0, +0.3 |
| Picture: luma mean, p2–p98 (0–255); chroma | 95, 53–179; 69 | 93, 52–178; 74 | 94, 53–177; 69 | 95, 53–178; 69 | 97, 52–179; 77 | 96, 51–179; 76 | 97, 52–180; 77 | 98, 52–181; 77 | 97, 51–181; 77 | 97, 52–182; 77 |

All ten are 1920x1080 at 50 fps, one video and one stereo sound stream.

## What a team first cut is (10/10 unless said)

- **One camera, the centred medium shot, full frame, from the first frame to the last.** No other angle, no wide shot, no punch-in, no camera switch at all. Every frame sampled once a second matches the centred camera. On L01-V02, at five moments checked against the four raw cameras, the picture is C0421_2 at its own size (correlation 0.94–0.99 against 0.37 or less for the others).
- **Cuts only.** No board, banner, tag, B-roll, title, music or sound effect. The picture is never anything but the presenter.
- **Every join is a jump cut** on that one camera: 17–24 a minute measured from the picture; on L01-V02, 123 joins in 4:41, 26 a minute. Nothing hides them in the first cut.
- **The sound is the recorder's** (L01-V02: matches the Zoom file at 0.98 against 0.76 for the camera's own sound), raised so that it peaks just over full scale: −10.7 to −15.4 LUFS, true peak +0.3 to +0.8 dBFS, loudness range 6.8–8.8 LU. It is made louder, not levelled: the finals' range is 1.7–3.3 LU.
- **The picture already has a light correction**: luma p2–p98 about 52–180, chroma 69–77, against the raw camera's flat 73–154 and chroma 26, and the final's 40–199 and chroma 95–105 (measured the same way on the same moments). The finished look comes later. (Colour is outside our workflow: the team grades in one click.)
- **Opening:** the first frame is the centred shot, at full brightness, and the first word starts 0.02–0.06 s in. It opens on his greeting, "أهلاً وسهلاً بيكو (مرة تانية) أصدقائي … الطلبة والطالبات، عاملين إيه" (10/10; L01-V04's transcript starts at "أصدقائي الطلبة"). On L01-V02 the 38.8 s of recording before it (the slate "J2 U4 lesson 1 v2", crew talk) is gone.
- **Ending:** the sign-off, "العلوم عمرها ما تنتهي من حياتنا أبداً … استنوني في رحلة جديدة وصفحة جديدة" (10/10; the last lessons of the term say "آخر رحلة … آخر صفحة … في المنهج" and "مستنيكو في الترم التاني"), then 0.17–1.70 s more (median 0.70 s), the picture fading to black over the last 0.48 s while the room sound runs on (10/10). No end card.
- **Pace:** 138–153 words per running minute (186–200 per minute of speech).

## Pauses and breaths

- **Nearly every pause is shortened to a breath.** On L01-V02, of the 123 joins, 79 only shorten a pause (they skip under 1 s of recording; median source pause 0.23 s), 44 take out a retake or a long pause (1 s or more skipped, 22 of them 3 s or more).
- **The breath left at a join: median 0.11 s** (1 in 10 under 0.05 s, 9 in 10 under 0.26 s) on L01-V02.
- **Some short pauses are left alone.** Inside the stretches the team kept whole on L01-V02 there are still 22 pauses of 0.2 s or more, 9 of 0.3 s or more, 4 of 0.4 s or more: about one pause in five of 0.2–0.4 s is not touched.
- **Across all ten**, the gaps that remain: 50–58 a minute of 0.1 s or more, typical 0.13–0.15 s, 9 in 10 under 0.23–0.31 s; 0.7–5.6 a minute of 0.3 s or more (median 2.4); the longest 0.39–0.67 s. Nothing longer than two thirds of a second, anywhere in ten videos.
- **Pieces between joins** (L01-V02): median 1.9 s, 1 in 10 under 0.95 s, shortest 0.47 s.

## Retakes and restarts

- **The team keeps the last complete take** and cuts a restart down to the word it restarts from; on L01-V02 the slate, crew talk and every broken-off sentence before a complete one are out.
- **A first cut is not perfectly clean (4/6 of the pairs):** the review later took out a restart (L01-V02 47 s, "الوشاح أول جزء العلوي منه", 2.6 s), a sentence said twice (L01-V03 26 s, 3.2 s; L01-V04 144 s, "الحركة عايزة تحصل", 3.5 s; L01-V05 395 s, 1.9 s), a remark to the crew (L01-V05 190 s, "ممكن ما تستخدم الفيديوز القديمة …", 3.5 s), a 7.2 s aside (L01-V05 264 s), single words ("طيب", "ساعتها", two items of a list in L01-V02) and two stretches of 3.4–3.5 s in L01-V03 and V04.
- **The team can also cut too much.** On L01-V02 the first cut jumps from recording 5:19 to 7:45 (Zoom clock), leaving out 2 min 27 s: the convection explanation (the boiling pot, the paper on water) and the instructor's stumble on "الأسينوسفير", keeping only the end he said again after the crew asked "نعيدها تاني". The lead then asked for that part back (comment 40, "في جزء مقصوص من السكريبت"). A passage redone only in part is not a retake of the whole passage.
- **The recorder ran past the cameras** on L01-V02: the team's cut uses Zoom 7:45 to 11:12, after C0421's camera files end at 7:35. Those cameras are not in `F:\shareh-videos\C0421\1-raw`.

## First cut against final (the six pairs)

| | V01 | V02 | V03 | V04 | V05 | V06 |
|---|---|---|---|---|---|---|
| First cut → final | 4:29.2 → 4:29.0 | 4:41.5 → 4:37.9 | 6:54.0 → 6:46.9 | 6:55.5 → 6:49.9 | 6:51.4 → 6:38.2 | 6:09.1 → 6:08.5 |
| Change | −0.3 s (−0.1 %) | −3.6 s (−1.3 %) | −7.1 s (−1.7 %) | −5.6 s (−1.3 %) | −13.3 s (−3.2 %) | −0.6 s (−0.2 %) |
| Sound taken out (pieces of 0.3 s or more) | none | 3: 2.6, 0.6, 0.4 s | 2: 3.2, 3.4 s | 5: 3.5 s and four of 0.3–0.4 s | 4: 7.2, 3.5, 1.9, 0.4 s | 1: 0.5 s |
| Sound put in | none | none | none | none | none | none |
| Presenter / board / B-roll in the final, % | 39 / 10 / 51 | 32 / 62 / 5 | 32 / 3 / 65 | 65 / 11 / 24 | 45 / 10 / 45 | 63 / 0 / 37 |
| Of the presenter time: the first cut's own picture / punch-in / wide / left / right, % | 64 / 21 / 10 / 4 / 2 | 81 / 3 / 2 / 11 / 3 | 51 / 28 / 14 / 3 / 3 | 84 / 8 / 3 / 3 / 2 | 74 / 18 / 3 / 3 / 2 | 81 / 13 / 3 / 0 / 4 |
| Cutaways from it per minute, median length | 2.9, 2–4 s | 1.3, 1.5–5 s | 3.2, 2–4 s | 2.0, 1.4–5 s | 2.9, 1.4–4 s | 1.6, 3–8 s |
| First shot | wide 2.4 s | wide 1.4 s | wide 3.0 s | wide 2.4 s | wide 1.4 s | wide 4.0 s |
| The first cut's jump cuts in the final: under a board or B-roll / at a change of picture / left as they are | 64 / 18 / 25 | 72 / 17 / 18 | 104 / 31 / 23 | 39 / 21 / 60 | 75 / 37 / 34 | 37 / 26 / 50 |

(Presenter shares here come from a different classifier than `finals.md`'s and agree with it to a few points.)

What the review round does to a first cut, by these six:

1. **Keeps the sound and its timing (6/6).** The final's voice is the first cut's voice, the same joins in the same places. Nothing is put back or added (6/6), even where the lead asked for a cut passage back (L01-V02 comment 40). The final is 0.1–3.2 % shorter: the lead's cut comments take out what the first cut left in (above).
2. **Lays the pictures over it (6/6):** boards, B-roll, banners and tags, which cover 35–68 % of the running time.
3. **Adds the other cameras sparingly (6/6):** the wide shot for the first 1.4–4.0 s over the greeting (6/6), then 1.3–3.2 cutaways a minute from the centred shot to a punch-in (most often, 6/6), the wide shot, or a side angle, each about 2–4 s, back to the centred shot. The centred shot still carries 51–84 % of the presenter time at the first cut's own framing.
4. **Leaves many jump cuts (6/6).** Of the first cut's jump cuts, a third to two thirds end up under a board or B-roll; of those that fall while the presenter is on screen, 43–74 % stay as plain jump cuts on the centred shot (checked by eye on V01 and V02; `examples/firstcut-jump-cut-kept.jpg`). On L01-V02, of the 123 real joins, 84 are under a board or B-roll and 25 stay as jump cuts on the centred shot, 6 more on the left angle.
5. **Levels the sound (6/6), and in 4/6 lifts what is under the voice:** the loudness range falls from 6.8–8.8 LU to 1.7–3.3 LU; the breaths sit 17–21 dB under the speech in the first cut and 12–15 dB under it in V01, V03, V05 and V06 (a music bed, or the levelling lifting the room; not told apart), not higher in V02 and V04.
6. **Grades the picture** further: contrast and colour up (luma p2 52 → 41, p98 178 → 198, chroma about +30 %, bluer).
7. **Keeps the ending's fade**, 0.4 s, on the sign-off.

## Per video

- **L01-V01:** one camera, 4:29.2. Opens "أهلاً وسهلاً بيكو أصدقائي …"; ends "استنوني في رحلة جديدة وصفحة جديدة", fade. The final keeps every second of its sound (0.26 s of breath trimmed) and lays a 2-minute AI story, two boards and 18 text items over it.
- **L01-V02:** one camera (C0421_2), 4:41.5, from the Zoom recorder. 123 joins: 79 shorten a pause, 44 take out a retake or a long pause, among them the slate (38.8 s) and a 2:27 passage (see above). The final takes out a restart (2.6 s) and two continent names; 62 % of it is boards.
- **L01-V03:** 6:54.0. The final takes out a repeated sentence at 26 s ("الصفائح … مش بتتحرك في نفس الاتجاه", 3.2 s) and 3.4 s at 4:21.
- **L01-V04:** 6:55.5, the most pauses of 0.3 s or more (5.6 a minute; the ruler demonstration) and the longest (0.67 s). The final takes out a repeated phrase at 2:24 (3.5 s) and four single words; keeps the most jump cuts on screen (60 found).
- **L01-V05:** 6:51.4. The final takes out the most: 13 s, a remark to the crew, a 7.2 s aside, a repeated phrase in the summary.
- **L01-V06:** 6:09.1. The final takes out 0.5 s ("بالنسبة ليه تمام طيب").
- **L2-V01, L02-V02, L02-V03, L02-V04** (no final): the same in every measure: one camera, centred, pauses typical 0.13–0.14 s and longest 0.43–0.53 s, the greeting first, the sign-off last, the fade.

## Our first cut of the same recording (C0421), set beside the team's L01-V02

Measured with `pipeline.compare --kind first-cut` against all ten first cuts, before and after the first-cut tools were changed to follow this file (2026-11-28; `takes.json` unchanged).

| | Ours before | Ours after | Team's ten first cuts |
|---|---|---|---|
| Camera | four, alternating, 18.3 changes a minute | C0421_2, the centred shot, only: 0 changes | one, 0 changes |
| Joins a minute | (camera changes hid them) | 25 | 22 (18–25), counted from the picture |
| Typical pause / 9 in 10 under | 0.16 / 0.24 s | 0.16 / 0.24 s | 0.14 (0.13–0.15) / 0.24 (0.23–0.31) s |
| Pauses of 0.4 s or more a minute | 0.3 | 0.0 | 0.4 (0.0–2.3) |
| After the last word | 0.05 s | 0.84 s | 0.70 (0.17–1.70) s |
| Loudness | −28.6 LUFS | −28.6 LUFS | −13.6 to −18.4 LUFS (mono measure); ours is not raised |

Over the 4:38 of recording both cuts work on (Zoom 0:40 to 5:18), ours keeps 162.5 s and the team's 156.0 s (+4 %). The pauses are not the cause: in the 151 pauses both cuts keep with speech on both sides, ours leaves 10.7 s of silence and the team's 10.3 s. The rest is where the joins at retakes fall: ours keeps 18 s of recording the team's does not, and the team's 12 s that ours does not, in pieces of 0.5–1 s round restarts and hesitations ("أبتدي معاكم بسؤال", "السؤال بقى هنا … السؤال بقى هنا"). Beyond 5:18 the team cut the convection passage ours keeps, and went on into camera files that are not in `1-raw/`.
