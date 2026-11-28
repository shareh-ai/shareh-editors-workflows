# The six finished videos

All six are lessons of one unit, G2-U4-L01, V01 to V06, presented by the same man in the same blue studio. G2-U4-L01-V02.mp4 in the reference folder is the team's first cut of V02 and was left out.

## How these numbers were made

- **Frames:** a contact sheet every 2.5 s for every video (about 860 frames), and strips at 0.04 s or 0.08 s at every board entrance (13) and exit (14), at 12 B-roll transitions with an effect, at banner and tag entrances and exits, at the opening and closing 3 s of every video.
- **Picture type** per frame (25 fps, 64x36): *board* when the outer ring of the frame matches the board plate (distance 4 against 40–70 for anything else), *presenter* when the frame is the saturated blue studio, otherwise *B-roll*. Checked against the sheets: the presenter/B-roll split is right to about ±3 % of running time (V06 counted by hand from the sheets: 38 % B-roll against 35 % measured).
- **Cuts:** a frame difference that spikes against its neighbours. Presenter cuts use a lower threshold so that punch-ins on the same camera count; this may count a few big gestures as cuts, so treat presenter cut rates as ±20 %. It does not see a jump cut on the same framing: set beside the team's first cuts, the finished videos keep many (`first-cuts.md`), so the presenter shot lengths below are times between changes of framing.
- **Text:** yellow pixels in three regions along the bottom of the frame at 10 fps. This finds banners and tags at the bottom only; tags on boards and anything above the bottom band are missed, so counts are lower bounds. Sizes and colours were measured on full 1920x1080 frames.
- **Sound:** ebur128 (integrated loudness, range, true peak); 100 ms RMS for levels and pauses (a pause is 0.3 s or more at least 14 dB under the video's speech median); 20 ms spectra in five bands averaged around every picture change and every text entrance, against 1,800 random moments; spectrograms of single moments.
- **Words:** a speech-to-text pass (faster-whisper small, Arabic) for the opening and closing words and a rough speaking rate. The small model misses words in places, so its silences are not used.

## Summary table

| | V01 | V02 | V03 | V04 | V05 | V06 |
|---|---|---|---|---|---|---|
| Length | 4:29 | 4:38 | 6:47 | 6:50 | 6:38 | 6:08 |
| Picture size | 1080p50 | 1080p50 | 1080p50 | **720p50** | 1080p50 | 1080p50 |
| Topic | continental drift hypothesis (Wegener) | layers of the earth, plates | plate boundaries | earthquakes | volcanoes | asteroid impact, extinction |
| Presenter / board / B-roll, % of time | 39 / 10 / 51 | 33 / **62** / 5 | 35 / 3 / 62 | 65 / 11 / 24 | 50 / 10 / 40 | 65 / **0** / 35 |
| Boards (count, lengths s) | 2 (21, 6) | 5 (101, 4, 12, 27, 29) | 1 (12) | 3 (11, 17, 16) | 3 (11, 18, 9) | 0 |
| B-roll stretches over 1 s (count, median, max s) | 3, 13, 118 | 2, 6, 9 | 7, 26, 104 | 7, 13, 27 | 13, 8, 32 | 13, 5, 28 |
| Picture changes per minute | 12.9 | 7.6 | 13.1 | 11.6 | 13.3 | 15.5 |
| Shot length median (p25–p75) s | 3.8 (1.8–5.8) | 3.3 (2.1–5.2) | 2.0 (0.7–3.7) | 3.3 (1.1–7.0) | 3.1 (1.4–5.8) | 3.9 (1.8–4.5) |
| Presenter shot median s, longest s | 2.1, 10 | 2.8, 10 | 2.3, 11 | 3.5, 35 | 2.4, 17 | 2.8, 14 |
| Opening wide shot | 2.3 s, title on set board | 1.4 s, title on set board | 2.9 s, set board blank | 2.4 s, blank | 1.3 s, blank | 3.9 s, blank |
| Closing fade to black | 0.4 s | 0.4 s | 0.4 s | ~0.75 s | 0.4 s | 0.4 s |
| Banners at the bottom (count, per min) | 8, 1.8 | 3, 0.6 | 7, 1.0 | 3, 0.4 | 11, 1.7 | 3, 0.5 |
| …of them over B-roll | 6 | 0 | 6 | 1 | 4 | 0 |
| Banner hold, median s | 4.3 | 4.3 | 4.2 | 4.3 | 4.3 | 4.3 |
| Tags at the bottom (count, per min) | 10, 2.2 | 2, 0.4 | 19, 2.8 | 17, 2.5 | 19, 2.9 | 22, 3.6 |
| Tag hold, median s | 3.7 / 2.1 | 5.2 / 3.6 | 3.7 | 3.7 | 3.6 | 3.6 |
| Integrated loudness | **−10.3 LUFS** | −18.8 | −18.1 | −14.2 | −16.4 | −18.7 |
| Loudness range | 1.7 LU | 2.8 | 3.3 | 2.2 | 2.3 | 3.0 |
| True peak | **+0.4 dBFS** | −1.8 | **+0.5** | −0.9 | **+0.1** | **+0.3** |
| Level in his breaths under speech median | −18 dB | −19 dB | −18 dB | −20 dB | −18 dB | −19 dB |
| Pauses ≥ 0.3 s per minute (longest inside the lesson) | 0.4 (0.6 s) | 1.5 (0.6 s) | 0.4 (0.3 s) | 3.1 (0.6 s) | 0.3 (0.3 s) | 1.0 (0.4 s) |
| Speaking rate (rough, words/min) | 149 | 151 | 138 | 143 | 141 | 147 |
| Presenter grade: mean luma, p2–p98 (0–255), chroma | 97, 43–199, 94 | 96, 43–200, 95 | 97, 44–197, 92 | 95, 42–198, 95 | 99, 41–206, 103 | 96, 38–200, 102 |

Tag holds for V01 and V02 are right slot / left slot; the left tag of a pair is the later one and leaves with the first, so it is up for less time.

## V01: فرضية الانجراف القاري (4:29)

- **0:00–0:02.3** wide shot of the whole set, the episode title chalked on the set board ("فرضية الانجراف القاري"); he greets ("أهلاً وسهلاً بيكو … أصدقائي … عاملين إيه"). Cut to the medium shot by the red window, then the centred medium shot.
- **0:05–0:17** recap of the earlier units, three tags in the three slots (الفيزياء, الكيمياء, الأحياء), then one (الجيولوجيا).
- **0:17–2:15** a 1 min 58 s **AI-illustrated story** of Wegener (Berlin 1912, maps on a desk, magnifying glass on Africa and South America, Pangaea on the wall, a lecture to doubtful scientists, fossils): 18 cuts inside it, shots 4–8 s. Enters by a **dip through black** (0.6 s down, 0.3 s up). Tags name the place and date ("عام 1912", "برلين", "العالم ألفريد فيجنر"); **banners caption the story** ("200 مليون سنة", "خرائط كوكب الأرض", questions such as "كيف تتحرك القارات الضخمة؟").
- **2:15–2:42** presenter, tags (ملاحظات قوية, أدلة مهمة, الفرضية, النظرية), a two-line banner.
- **2:42–3:03** **text board**: yellow heading "الفرضية" with a white hand-drawn underline, white definition with key words in green, then "النظرية العلمية ← أقوى" with a hand-drawn circle round "أقوى"; then a second definition board. Board exits by a hard cut.
- **3:03–3:28** presenter with an arrow-chain banner (الفرضية ← بداية قوية … النظرية ← مرحلة إثبات (أقوى)); AI clips of a funeral and of scientists over maps (13 s).
- **3:28–3:34** board: three globes under three dark teal date boxes (قبل 200 مليون سنة, قبل 135 مليون سنة, حالياً), added one by one.
- **3:34–4:15** presenter, wide and medium shots mixed in, tags; **4:15–4:20** AI magnifier clip with banner; **4:20–4:29** presenter, sign-off ("… العلوم عمرها ما تنتهي من حياتنا … استنوني في رحلة جديدة …"), fade to black 0.4 s.
- **Notable:** the loudest mix of the six by far (−10.3 LUFS, true peak +0.4 dBFS, range 1.7 LU): a different master from the others.

## V02: layers of the earth and the plates (4:38), the lesson the comments came from

- **0:00–0:01.4** wide shot, title on the set board ("حركة الصفائح التكتونية"); greeting; medium-window and centred shots.
- **0:22–2:04** one **board of 101 s**, the longest stretch of any picture in the six: globe, beam and wedge, labels with lines, the group box, the orange, the plate map in a white frame, headings with underlines. See `comments.md` for each state.
- **2:04–4:38** alternates presenter (8–30 s), the 3D plates animation (with the blue logo flag on a plate), the AI scientist clip, four more boards (4–29 s). Three bottom banners, a row of three tags (الزلازل, البراكين, تكون الجبال), green question-mark doodles round his head at 2:20.
- **End:** sign-off, 0.4 s fade. −18.8 LUFS, the only true peak under −1 dBFS.
- **Notable:** the only lesson where the board is the main picture (62 %) and the only one with white labels joined by coloured lines. Its board rules do not describe the other five.

## V03: plate boundaries (6:47)

- **0:00–0:02.9** wide shot, set board blank, a slow push-in; greeting; two short AI flashes (a tree, deer) at 0:10–0:14; tags (الأرض, صفائح تكتونية, الأسينوسفير, حدود الصفائح).
- **0:45–2:28** **3D animation** carries the lesson: world map, two plates colliding (arrows, blue logo flag), with tags ("صفيحتان قاريتان", "صفيحة محيطية", "أكبر كثافة") and banners ("تنزلق إحداهما تحت الأخرى", "تتكون سلاسل جبال"). Real places are shown as **photos in a camera viewfinder** (dark vignette, focus reticle) with a tag naming them: جبال الهيمالايا, جبال الأنديز, جزر اليابان. Into a photo: an iris shutter, 0.5 s; out of it: a light-leak flash, 0.3 s.
- **2:28–2:40** presenter, a two-line definition banner ("الحدود التقاربية / المناطق التي تتقارب عندها الصفائح") that stays across a cut to the wide shot.
- **2:40–5:02** more 3D: divergent boundary (convection arrows, the Red Sea, Arabia lit **green**), transform boundary (San Andreas photo, earthquake rings), tags and banners throughout.
- **5:17–5:29** one board: green heading "حركة الصفائح التكتونية", white arrows to three branches with a picture under each.
- **6:01–6:10** a **recap montage** of real photos full frame (Himalaya, ocean, islands, a cracked street), 2 s each, no tags.
- **End:** presenter, wide shot 6:30–6:40, back to the centred shot, sign-off, 0.4 s fade. −18.1 LUFS.

## V04: earthquakes (6:50, 720p)

- **0:00–0:02.4** wide shot, blank set board; the opening 1:17 is all presenter, demonstrating with a ruler that bends and snaps, tags (طاقة وضع مختزنة, طاقة حركة, الزلازل).
- **1:17–1:27** 3D globe with a glowing plate outline, tag "الأرض".
- **1:44–1:56** board: the same three-branch "حركة الصفائح التكتونية" board as V03 and V05, built up; exits by a hard cut to the wide shot.
- **2:05–2:58** 3D transform fault: arrows, rings of the earthquake, tags (تتكسر الصخور) and banners (اختزان قدر هائل من الطاقة).
- **3:00–3:53** presenter, the longest single shot of the six (35 s on one framing); banner "ضعيفة ← لا يشعر بها الإنسان".
- **3:54–4:11** board: gold heading "الزلازل القوية تغير سطح الأرض", three branches added one by one, each a lime term over a white line.
- **4:27–5:12** AI-illustrated earth cracking and a tsunami (5 shots), tag "تسونامي".
- **5:24–5:40** board "أنواع الزلازل": two branches, then two sub-branches.
- **5:45–5:48** 3D globe again; **5:50–6:00** a row of three tags (شق أرضي, ظهور جزيرة, تغير شكل ساحل); sign-off, fade ~0.75 s (the last 1.6 s are his last words and the fade).
- **Notable:** delivered at 1280x720 while the others are 1920x1080. 65 % presenter.

## V05: volcanoes (6:38)

- **0:00–0:01.3** wide shot, blank board; at 0:05 an AI beach (Hawaii) story, tag "جزر هاواي"; presenter with tag "قاع المحيط" and banner "حركة الصفائح التكتونية".
- **0:35–1:04** AI volcano and AI earthquake clips with tags; **1:22–1:30** a flat 2D plate map with bright yellow boundaries, tag "الصفائح التكتونية".
- **1:35–1:47** board: the same three-branch plate-movement board.
- **1:55–2:06** 3D subduction with a tag "الماجما".
- **2:15–2:32** board: a volcano cutaway (animated, magma rising) with **yellow tags on the board** as labels (الصهارة, الماجما, then الحمم البركانية, اللافا).
- **2:32–3:00** presenter: banners "الحمم البركانية ← شديدة السخونة", "تتجاوز 1000°C"; AI volcano with three tags (الرماد, الغازات, اللافا).
- **3:05–3:20** **live-action demo footage** (a chemistry "volcano": gloved hand pouring ammonium dichromate), tags "ثنائي كرومات الأمونيوم", "نموذج مبسط".
- **4:00–4:07** photo in the viewfinder, "جبال حرة رهط" (shutter in, light leak out).
- **4:35–6:10** a long AI sequence of consequences (tsunami, ash over a town, polluted fountain, acid rain, a new island, lava through a town) captioned by banners and tag rows.
- **6:10–6:19** board: green heading "دور البراكين في تغيير سطح الأرض:" and a five-line gold list, lines added one by one.
- **End:** presenter, wide shot, sign-off, 0.4 s fade. −16.4 LUFS.

## V06: the asteroid and the dinosaurs (6:08)

- **0:00–0:03.9** wide shot (the longest opening), blank board; a question to the viewer; AI story of a boy facing a dinosaur and a rock, tags "صخرة" then "ديناصور" (right slot, then left).
- **0:15–0:20** medium shot from the right with the set board behind; quick cuts.
- **0:55–1:12** AI dinosaurs, asteroid in space (tags الفضاء, كويكب); **1:30–2:00** AI impact on the Gulf of Mexico; banners with a blue arrow ("الكويكب ← ضخم جداً", "قطرها ← حوالي 180 كيلومتراً").
- **2:27–2:55** AI fires, dead forest, last dinosaurs; **3:05** a 3D domino clip; tags "انقراض جماعي", banner "انقراض معظم الديناصورات غير الطيرية".
- **4:02–4:08** photos in the viewfinder: "حفرة أريزونا", "حفرة جبل الكامل" (shutter in, light leak out).
- **4:12–4:40** AI observatory and scientists at screens; tags "ناسا", "Dart" (Latin text in the same tag); **4:50–5:00** AI DART probe hitting the asteroid.
- **5:20–6:08** presenter recap, tags returning in pairs (صخرة / ديناصور, الصخور / الفضاء, 66 مليون سنة, دراسة الفضاء, نحمي كوكبنا); sign-off, 0.4 s fade.
- **Notable:** **no board at all**; the most cuts per minute (15.5).

## What could not be told

- **Sound effects.** Averaged over 143 picture changes, the energy at 4–18 kHz in the 0.4 s around the change is within ±3 dB of random moments; the same holds at 124 text entrances and exits. Spectrograms show a broadband swell like a whoosh at some changes (V02 22.2 s board in, V05 95.7 s) and nothing at others (V03 366.6 s, V06 201.6 s, both in his breath). So whooshes and pops, if they are there, sit at or under the level of his voice and are not on every change. Their gain cannot be read from the mix.
- **Music.** Something runs under the voice everywhere: the mix is under −60 dBFS for 0–0.4 % of each video, only in the final fade. In his breaths it sits 18–20 dB under his speech median, with weak tonal peaks (4–7 dB above the noise) at different pitches in each video. That fits a quiet music bed that changes per episode, but room tone with a hum would look similar; it was not confirmed.
- **The teaser.** Every video closes with the same sign-off ("العلوم عمرها ما تنتهي من حياتنا … استنوني في رحلة جديدة وصفحة جديدة") and no picture of the next lesson. Whether he names the next topic was not checked word by word.
- **Fonts.** Not identified; the heading face is a slanted heavy display Arabic, the rest a rounded bold sans.
- **Cameras.** The angles were counted from the sheets, not measured: whether the medium and wide shots are separate cameras or crops of one camera cannot be told from the picture.
