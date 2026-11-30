# Shareh editors' workflows

Claude Code commands for the Science Street (شارع العلوم) editors. You raw-cut, apply review comments and make reels by talking to Claude in the Claude desktop app. Claude hands back timeline files (XML) that you import into Adobe Premiere Pro, and for reels, finished vertical MP4s with captions. Premiere needs no plugin.

## 1. Before you start

Install these once:

- **The Claude desktop app** (claude.ai/download), signed in with your team account.
- **Python 3.11 or newer** from python.org. In the installer, tick **"Add python.exe to PATH"**.
- **Git** from git-scm.com. The default options are fine.
- **Adobe Premiere Pro.**

You also need:

- **Access to this repository.** Send the lead your GitHub username, accept the invite email, and sign in to GitHub when Git asks.
- **The shared drive, reachable from your laptop.** It holds four folders:
  - the asset library: fonts, MOGRTs, LUTs and sound effects.
  - the videos folder.
  - the reference first cuts.
  - the reference finished videos.

## 2. Set up your laptop (once, about ten minutes)

1. **Get the tools.** Open PowerShell in the folder where you keep your work, for example `D:\`, and run:

   ```powershell
   git clone https://github.com/shareh-ai/shareh-editors-workflows.git
   ```

2. **Open the folder in Claude.** In the Claude app, open the **Code** tab, start a new session, and choose the `shareh-editors-workflows` folder.
3. **Run setup.** Type `/shareh-setup` in the message box and press Enter. Setup does the following:
   - Installs what is missing. It asks before installing ffmpeg. If it asks you to close and reopen the Claude app, do so, then type `/shareh-setup` again.
   - Asks where the four shared folders are. Paste their paths.
   - Copies the house-style frames and sounds from the asset library.
   - Checks the machine. It is done when every line says `OK`.

The first video you transcribe downloads the speech model, about 3 GB, so keep 20 GB free on the drive that holds the videos.

## 3. Using Claude Code

- **One session per video.** Start a new session in the Code tab for each video, in the `shareh-editors-workflows` folder. Keep using that session for the video's later rounds.
- **Commands start with `/`.** Type `/shareh-` and the list appears.
- **Plain words work too:** "I got comments", "the cut at 2:06 is too tight", "move the board picture two seconds later".
- **Claude asks before it does things.** When it asks permission to run a command or edit a file inside the video's folder, allow it. Don't allow anything you don't understand: ask Claude what it is for, or ask the lead.
- **Long steps take minutes.** Transcribing, measuring and rendering reels run for a while. Leave the app open and the laptop awake.
- **Read what it hands back.** Each command ends with a short summary and a report in the video's `out/` folder.

## 4. Editing a video

| Step | Type | You give | You get |
|---|---|---|---|
| New raw video | `/shareh-cut` | A name; then you fill the folders it creates and say "done" | `out/first-cut.xml` |
| The lead's comments are in | `/shareh-comments` | The comments: pasted, exported, or read from frame.io | `out/round-1.xml` and a report |
| You want changes | `/shareh-polish` | A sentence, such as "the cut at 2:06 is too tight" | The next `out/round-N.xml` |
| After sign-off | `/shareh-reels` | The final render, put in `5-final/` | One finished vertical MP4 per reel, in `out/reels/` |
| Joining finished videos | `/shareh-youtube` | The videos, in order | One timeline with them back to back |

**In Premiere:** File > Import, and choose the `.xml` from `out/`. The sequence and its clips appear in the Project panel.

**Working order:** ask Claude for changes first, and do hand work in Premiere last. Each new timeline is built from the previous one Claude wrote, so changes you make by hand in Premiere are not carried into it.

### A video's folder

`/shareh-cut` creates it inside the videos folder:

```
physics-07/
  1-raw/        camera files and the sound recorder's .wav
  2-assets/     made for this video: board pictures, VFX and 3D shots
  3-notes.md    instructor name and title, course, special requests
  4-comments/   the lead's comments, one file per round
  5-final/      the finished render, added after sign-off
  out/          what Claude hands back: timelines, reels and reports
```

The shared library stays where it is and is not copied in.

### What ends up in a timeline, and what is a marker

| In the timeline for real | A marker at the right moment, saying what to do |
|---|---|
| Cuts, including inside a clip | Motion graphics templates (MOGRTs) and their text |
| Board pictures and other images, scaled to the frame | Looks (LUTs) |
| Finished VFX and 3D shots | Camera switches after the first cut |
| Sound effects and music, with a volume | Volume changes on existing clips |

The timeline format cannot describe a MOGRT or a look, which is why those are markers. Do the markers by hand in Premiere: place the MOGRT from the Essential Graphics panel and fill its text, and apply the look with Lumetri Color.

### Every result is compared with the references

Each command that changes a video ends with a review against the team's references. The first cut is compared with the reference first cuts, and each round with the reference finished videos. The review is in `out/<timeline>-reference-review.md`. It says where the cut differs in pauses, silence, picture changes, loudness and speaking pace. Reels and joined YouTube videos are not compared.

## 5. Check on your first video

On your first video, check the following and tell the lead about anything that is off, with the video's folder:

1. Each timeline imports into Premiere without an error dialog.
2. Cuts are where the report says, and picture and sound stay in sync after them.
3. The first cut uses every camera, each in sync with the sound.
4. Images, shots and sounds link to their files (no "media offline"), and images fill the frame.
5. Sounds play in both channels, at the volume asked for.
6. Markers appear on the timeline with their text, including Arabic.
7. Each reel plays as a 1080x1920 MP4, the presenter framed, boards whole, captions readable.

## 6. Getting the newest tools

When the lead says the tools were updated, run this in PowerShell in the `shareh-editors-workflows` folder:

```powershell
git pull
```

Then start a new Claude session. Your own settings (`config.json`) are not in the repository and are kept.

## Known limits

- The first cut takes its sound from the sound recorder's `.wav` in `1-raw/` when there is one, lined up to the cameras. A stretch the recorder did not cover keeps the camera's sound.
- The first cut uses every camera. The centred one is the main camera, the wide shot is on the greeting, and the other angles are cutaways. To keep one camera, ask Claude for a one-camera first cut. It does not know who is on screen.
- A cut through a transition stops the round, and nothing is written.
- A shot's own sound is not placed, only its picture.
- Footage recorded at a variable frame rate (screen and game captures) can drift by a frame or two.

## For the lead

- **Adding an editor:** on GitHub, open the repository's **Settings → Collaborators and teams** and add their account.
- **House-style frames and sounds:** these are kept out of the repository. Publish them to the shared library once, from the laptop that has them. Run again after they change:

  ```powershell
  .venv\Scripts\python -m pipeline.housemedia publish config.json
  ```

- **The house style:** `/shareh-style` learns it from five or six finished videos the team is happy with. Run it again when the style changes, then commit and push so the editors get it with `git pull`.
- **Media stays out of git.** Videos, audio, images and zips are ignored. Keep them on the shared drive.
