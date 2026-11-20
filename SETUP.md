# Setting up on an editor's laptop

For Windows. About ten minutes, once per laptop.

## What you need first

- The Claude desktop app, signed in.
- Python 3.11 or newer (https://www.python.org/downloads/, tick "Add python.exe to PATH").
- This folder (`editing-pipeline`) copied to the laptop.
- The team's asset library reachable from the laptop.

Premiere needs no plugin and no setup. The pipeline only reads and writes timeline files.

## Steps

1. Open PowerShell in the `editing-pipeline` folder and run:

   ```
   powershell -ExecutionPolicy Bypass -File setup.ps1
   ```

   It installs the Python packages, offers to install ffmpeg, and creates `config.json`.

2. Open `config.json` and set:
   - `asset_library`: the team's assets folder
   - `jobs_dir`: an empty folder for each video's working files
   - `language`: the language spoken in the courses (`ar` for Arabic)

3. Run `setup.ps1` again. It finishes with "Ready" when everything checks out.

4. In the Claude app, open the Code tab, choose the `editing-pipeline` folder, and type `/revise`.

The first job downloads the speech model (about 3 GB), once.

## What an editor needs for each video

- the first cut's XML timeline (from the first-cut step, or File > Export > Final Cut Pro XML in Premiere)
- the comments exported from frame.io as CSV
- the first cut as a video file
- the instructor's name and title as they should appear on screen

## What they get back

In the job folder:

- `<video name> - Claude.xml`: import it in Premiere with File > Import. It arrives as a new sequence.
- `report.md`: every comment, sorted into done, please check, and left for you.

## First run: what to look at

This has been tested on timeline files, not yet inside Premiere. On the first real video, check the six points listed in `docs/decisions/premiere-automation.md` under "Not yet checked in Premiere", and send back anything that is off together with the job folder.
