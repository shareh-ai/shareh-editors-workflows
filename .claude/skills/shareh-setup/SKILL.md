---
name: shareh-setup
description: One-time setup of the Shareh editing tools on an editor's laptop. Checks and installs what is needed and records where the shared asset library, the videos folder and the team's reference videos are. Use when an editor runs /shareh-setup, or when another shareh command finds the machine is not ready.
---

# Shareh setup

Get this laptop ready, once. Be brief: one line per step, and ask only what you cannot find out.

`PY` is `.venv/Scripts/python` on Windows, `.venv/bin/python` on macOS. Run from the repository root.

## Steps

1. **Python environment.** If `.venv` does not exist: on Windows run `powershell -ExecutionPolicy Bypass -File setup.ps1`; it creates it and installs the packages. If Python itself is missing, tell the editor to install Python 3.11 or newer from python.org with "Add python.exe to PATH" ticked, and stop.
2. **Settings.** If `config.json` does not exist, ask the editor, in one message:
   - where the team's shared asset library is (fonts, MOGRTs, LUTs, sound effects)
   - which folder should hold the videos (each video gets its own folder inside it)
   - the language spoken in the courses (`ar` for Arabic)
   - the folder holding the **reference first cuts**: one or more first cuts the team is happy with
   - the folder holding the **reference finished videos**: one or more finished videos the team is happy with
   Write `config.json` with `asset_library`, `videos_dir`, `language`, `first_cut_reference_dir` and `final_reference_dir`.
   If `config.json` exists but lacks either reference folder, ask for just those and add them.

   The references are required. Every command that changes a video ends by comparing its result with them and telling the editor where it differs, so without them nothing can be checked. They can be other lessons than the one being edited; a reference cut from the same recording is compared more closely.
3. **Check.** `PY -m pipeline.preflight config.json`
4. **Fix what failed.**
   - ffmpeg or ffprobe missing: ask the editor's permission, then install with `winget install --id Gyan.FFmpeg -e` on Windows or `brew install ffmpeg` on macOS. Tell them to close and reopen the Claude app afterwards so it is found, then run the check again.
   - asset library not reachable: ask for the right path, or for the drive to be connected.
   - house_media missing: run `PY -m pipeline.housemedia install config.json`. It copies the house-style frames and sounds from the `shareh-house-style` folder of the asset library onto this laptop; they are not in the repository. If it says that folder does not exist, tell the editor to ask the lead to publish it, and stop.
   - not enough disk space: say how much is free and how much is needed.
   - a reference folder not set, not reachable, or with no video in it: ask for the right folder, or for the editor to put at least one video in it. Setup is not done without both.
5. **Done.** When every line says `OK`, tell the editor the laptop is ready and that `/shareh-cut` starts a new video.

## Say once

- The first transcription downloads the speech model, about 3 GB.
- Transcription is much faster on a laptop with an NVIDIA graphics card and its CUDA libraries installed. Without them it still works, slowly.
- Resolve and Premiere need nothing installed. These tools only read and write timeline files, and render the reels themselves.
