# Shareh editing tools

Claude Code commands for the Science Street editors. The commands hand back timeline files (XML) that open in DaVinci Resolve or Premiere, except `/shareh-reels`, which hands back finished vertical MP4s with captions. The editing software needs no plugin.

## Setting up a laptop (once, about ten minutes)

You need:

- The Claude desktop app, signed in.
- Python 3.11 or newer (python.org, tick "Add python.exe to PATH").
- Git (git-scm.com) and access to this repository on GitHub. Ask the lead to add your GitHub account.
- DaVinci Resolve.
- The team's shared drive reachable from the laptop: the asset library, the videos folder, and two folders of reference videos the team is happy with (one of first cuts, one of finished videos).

1. Get the tools. In PowerShell, in the folder where you keep your work:

   ```powershell
   git clone <repository link> editing-pipeline
   ```

2. Open the Claude app, Code tab, and choose the `editing-pipeline` folder.
3. Type `/shareh-setup`. It installs what is missing, asks where the asset library, the videos folder and the two reference folders are, and checks the machine. Setup does not finish until each reference folder holds at least one video.

Setup also copies the house-style frames and sounds (about 5 MB) from the `shareh-house-style` folder of the asset library. They are not in the repository. The first transcription downloads the speech model, about 3 GB.

**For the lead, once:** put the house-style frames and sounds on the shared library, from the laptop that has them:

```powershell
.venv\Scripts\python -m pipeline.housemedia publish config.json
```

## The commands

| Command | When | You give | You get |
|---|---|---|---|
| `/shareh-cut` | A new raw video | A name; then you fill the folders it creates and say "done" | `out/first-cut.xml` |
| `/shareh-comments` | The lead's comments are in | The comments: pasted, exported, or read from frame.io | `out/round-1.xml` and a report |
| `/shareh-polish` | You want changes | A sentence, such as "the cut at 2:06 is too tight" | The next `out/round-N.xml` |
| `/shareh-reels` | After sign-off | The final render in `5-final/` | One finished vertical MP4 per reel, with captions, in `out/reels/` |
| `/shareh-youtube` | Joining finished videos | The videos, in order | One timeline with them back to back |
| `/shareh-style` | Once for the team | Five or six finished videos you are happy with | `style/style-profile.md` |

In the same conversation, plain words work too: "I got comments", "move the board picture two seconds later".

## A video's folder

```
physics-07/
  1-raw/        camera files
  2-assets/     made for this video: board pictures, VFX and 3D shots
  3-notes.md    instructor name and title, course, special requests
  4-comments/   the lead's comments, one file per round
  5-final/      the finished render, added after sign-off
  out/          what Claude hands back: timelines and reports
```

The shared library (fonts, MOGRTs, LUTs, sound effects) stays where it is and is not copied in.

## What ends up in a timeline, and what is a marker

| In the timeline for real | A marker at the right moment, saying what to do |
|---|---|
| Cuts, including inside a clip | Motion graphics templates (MOGRTs) and their text |
| Board pictures and other images, scaled to the frame | Looks (LUTs) |
| Finished VFX and 3D shots | Camera switches after the first cut |
| Sound effects and music, with a volume | Volume changes on existing clips |

The timeline format cannot describe a MOGRT or a look, which is why those are markers.

## Every result is compared with the references

Each command that changes a video ends with a review against the team's references: the first cut against the reference first cuts, each round of comments or polish against the reference finished videos. It writes `out/<timeline>-reference-review.md`, saying where ours differs in pauses, silence, picture changes, loudness and speaking pace. When a reference was cut from the same recording, it also lists the stretches and passages one cut kept and the other did not.

Reels and the joined YouTube video are not compared: they are stretches of signed-off videos, unchanged.

## Getting the newest tools

When the lead says the tools were updated, in PowerShell in the `editing-pipeline` folder:

```powershell
git pull
```

Your own settings (`config.json`) are not in the repository and are kept.

## Working order

Ask Claude for changes first, do hand work in Resolve last. Each new timeline is built from the previous one Claude wrote, not from what was changed by hand.

## Check on your first video

Everything is tested on timeline files and on a real recording, but the lead checks the first imports by hand. On your first video, check:

1. Each timeline imports into Resolve (File > Import > Timeline) without an error.
2. Cuts are where the report says, and picture and sound stay in sync after them.
3. The first cut uses every camera, each in sync with the sound.
4. Placed images, shots and sounds link to their files (no "media offline") and images fill the frame.
5. Sounds play in both channels, at the volume asked for.
6. Markers appear on the timeline with their text, including Arabic.
7. Each reel plays as a 1080x1920 MP4, the presenter framed, boards whole, captions readable.

Send back anything that is off, together with the video's folder.

## Known limits

- The first cut takes its sound from the separate recorder (a `.wav` in `1-raw/`) when there is one, lined up to the cameras. A stretch the recorder did not cover keeps the camera's sound.
- The first cut uses every camera: the centred one as the main camera, recognised by its framing against the house example frames (`build --camera` overrides it), the wide shot on the greeting and the other angles as cutaways at joins (`build --one-camera` keeps one camera). It does not know who is on screen.
- A cut through a transition stops the round, and nothing is written.
- A shot's own sound is not placed, only its picture.
- Footage recorded at a variable frame rate (screen and game captures) can drift by a frame or two.
