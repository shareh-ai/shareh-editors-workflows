# Shareh editors' workflows

Claude Code commands for the Science Street (شارع العلوم) editors. You raw-cut, apply review comments and make reels by talking to Claude in the Claude desktop app. Claude hands back timeline files (XML) that you import into Adobe Premiere Pro, and for reels, finished vertical MP4s with captions. Premiere needs no plugin.

Everything happens inside the Claude app. You never open PowerShell or a command prompt: Claude runs every command itself and asks your permission first.

## 1. Before you start

Install these three apps once, with their normal installers:

- **The Claude desktop app** (claude.ai/download), signed in with your team account.
- **Git** (git-scm.com). Click Next through the installer; the defaults are fine. The Claude app needs it.
- **Adobe Premiere Pro.**

Claude installs everything else for you during setup: Python, ffmpeg and the speech model.

You also need:

- **Access to this repository.** Send the lead your GitHub username, and accept the invite email.
- **The shared drive, reachable from your laptop.** It holds four folders:
  - the asset library: fonts, MOGRTs, LUTs and sound effects.
  - the videos folder.
  - the reference first cuts.
  - the reference finished videos.

## 2. Set up your laptop (once, about fifteen minutes)

1. **Choose where the tools go.** In the Claude app, open the **Code** tab and start a new session. When it asks for a folder, choose the folder where you keep your work, for example `D:\Shareh`.
2. **Ask Claude to get the tools.** Type:

   > Clone https://github.com/shareh-ai/shareh-editors-workflows.git into this folder

   Allow it when it asks. If a browser window opens asking you to sign in to GitHub, sign in there.
3. **Open the tools' folder.** Start a **new session** in the Code tab and choose the new `shareh-editors-workflows` folder. Always use this folder from now on.
4. **Run setup.** Type `/shareh-setup` and press Enter. Setup does the following:
   - Installs Python and ffmpeg if they are missing. Allow each install when Claude asks.
   - Asks where the four shared folders are. Paste their paths.
   - Copies the house-style frames and sounds from the asset library.
   - Checks the laptop. It is done when every line says `OK`.

   If setup asks you to restart the Claude app (after it installs ffmpeg), quit the app fully and open it again. Then start a new session in `shareh-editors-workflows` and type `/shareh-setup` once more. It continues where it left off.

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

When the lead says the tools were updated, start a session in `shareh-editors-workflows` and type `/shareh-update`. Claude downloads the new version and checks the laptop. Then start a **new session**, so the updated commands are used. Your settings and the house-style media are kept.

## Known limits

- The first cut takes its sound from the sound recorder's `.wav` in `1-raw/` when there is one, lined up to the cameras. A stretch the recorder did not cover keeps the camera's sound.
- The first cut uses every camera. The centred one is the main camera, the wide shot is on the greeting, and the other angles are cutaways. To keep one camera, ask Claude for a one-camera first cut. It does not know who is on screen.
- A cut through a transition stops the round, and nothing is written.
- A shot's own sound is not placed, only its picture.
- Footage recorded at a variable frame rate (screen and game captures) can drift by a frame or two.

## For the lead

The lead's work also happens in the Claude app, in the `shareh-editors-workflows` folder.

- **Adding an editor:** on GitHub, open the repository's **Settings → Collaborators and teams** and add their account.
- **House-style frames and sounds:** these are kept out of the repository. From the laptop that has them, ask Claude: *"Publish the house-style media to the shared library"*. It runs `pipeline.housemedia publish`. Do it again after they change.
- **The house style:** `/shareh-style` learns it from five or six finished videos the team is happy with. Run it again when the style changes. Then ask Claude to commit and push, and tell the editors to run `/shareh-update`.
- **Media stays out of git.** Videos, audio, images and zips are ignored. Keep them on the shared drive.
