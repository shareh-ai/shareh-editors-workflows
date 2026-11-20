# Shareh editing tools

Claude Code commands for the Science Street editors. Every command hands back timeline files (XML) that open in Premiere with File > Import. Nothing renders video, and Premiere needs no plugin.

## Setting up a laptop (once, about ten minutes)

You need the Claude desktop app, Python 3.11 or newer (python.org, tick "Add python.exe to PATH"), this folder, and the team's asset library reachable from the laptop.

1. Open the Claude app, Code tab, and choose this folder.
2. Type `/shareh-setup`. It installs what is missing, asks where the asset library and the videos folder are, and checks the machine.

The first transcription downloads the speech model, about 3 GB.

## The commands

| Command | When | You give | You get |
|---|---|---|---|
| `/shareh-cut` | A new raw video | A name; then you fill the folders it creates and say "done" | `out/first-cut.xml` |
| `/shareh-comments` | The lead's comments are in | The comments: pasted, exported, or read from frame.io | `out/round-1.xml` and a report |
| `/shareh-polish` | You want changes | A sentence, such as "the cut at 2:06 is too tight" | The next `out/round-N.xml` |
| `/shareh-reels` | After sign-off | The final render in `5-final/` | One vertical timeline per reel in `out/reels/` |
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

## Working order

Ask Claude for changes first, do hand work in Premiere last. Each new timeline is built from the previous one Claude wrote, not from what was changed by hand.

## Not yet proven in Premiere

Everything is tested on timeline files and on a real recording, but no output has been imported into Premiere yet. On the first real video, check:

1. Each timeline imports without an error dialog.
2. Cuts are where the report says, and picture and sound stay in sync after them.
3. In a two-camera first cut, the cameras are in sync with each other and with the sound.
4. Placed images, shots and sounds link to their files (no "media offline") and images fill the frame.
5. Sounds play in both channels, at the volume asked for.
6. Markers appear on the sequence with their text, including Arabic.
7. A reel opens as a vertical 1080x1920 sequence with the picture filling the height.

Send back anything that is off, together with the video's folder.

## Known limits

- The first cut takes its sound from the first camera file. A separate sound recording is not used yet.
- Camera switching follows cuts and sentence starts. It does not know who is on screen.
- A cut through a transition stops the round, and nothing is written.
- A shot's own sound is not placed, only its picture.
- Footage recorded at a variable frame rate (screen and game captures) can drift by a frame or two.
