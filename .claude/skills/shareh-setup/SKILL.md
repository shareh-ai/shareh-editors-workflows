---
name: shareh-setup
description: One-time setup of the Shareh editing tools on an editor's laptop. Checks and installs what is needed and records where the shared asset library, the videos folder and the team's reference videos are. Use when an editor runs /shareh-setup, or when another shareh command finds the machine is not ready.
---

# Shareh setup

Get this laptop ready, once. The editor never opens a terminal: you run every command yourself, and they only answer your questions and approve your permission prompts. Be brief: one line per step, and ask only what you cannot find out.

`PY` is `.venv/Scripts/python` on Windows, `.venv/bin/python` on macOS. Run from the repository root.

## Steps

1. **Python environment.** If `.venv/Scripts/python` (or `.venv/bin/python`) works, skip this step.
   - Find a Python 3.11 or newer: `py -3 --version`, then `python --version`. Ignore the Microsoft Store stub that only opens the Store.
   - None found: say you will install Python 3.12, then run `winget install -e --id Python.Python.3.12 --scope user --accept-source-agreements --accept-package-agreements` (on macOS, `brew install python@3.12`). The new Python is not on this session's PATH yet: use `$LOCALAPPDATA/Programs/Python/Python312/python.exe` directly.
   - Create the environment with that Python, `<python> -m venv .venv`, then `PY -m pip install --quiet --disable-pip-version-check -e .`.
   - If winget itself is missing or an install fails, show the editor the one-line error, and tell them to ask the lead. Never ask them to run anything.
   - **Git**, which `/shareh-update` needs: `git --version`. Missing: run `winget install -e --id Git.Git --accept-source-agreements --accept-package-agreements` (on macOS, `xcode-select --install`). Until the app restarts, use `C:/Program Files/Git/cmd/git.exe` directly.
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
   - ffmpeg or ffprobe missing: say you will install it, then run `winget install -e --id Gyan.FFmpeg --accept-source-agreements --accept-package-agreements` on Windows or `brew install ffmpeg` on macOS. It is not on this session's PATH until the Claude app restarts: tell the editor to quit the Claude app fully, open it again, open this folder in a new session, and type `/shareh-setup` once more. Setup continues where it left off.
   - asset library not reachable: ask for the right path, or for the drive to be connected.
   - house_media missing: run `PY -m pipeline.housemedia install config.json`. It copies the house-style frames and sounds from the `shareh-house-style` folder of the asset library onto this laptop; they are not in the repository. If it says that folder does not exist, tell the editor to ask the lead to publish it, and stop.
   - not enough disk space: say how much is free and how much is needed.
   - a reference folder not set, not reachable, or with no video in it: ask for the right folder, or for the editor to put at least one video in it. Setup is not done without both.
5. **Done.** When every line says `OK`, tell the editor the laptop is ready and that `/shareh-cut` starts a new video.

## Say once

- The first transcription downloads the speech model, about 3 GB.
- Transcription is much faster on a laptop with an NVIDIA graphics card and its CUDA libraries installed. Without them it still works, slowly.
- Later updates: type `/shareh-update`.
- Premiere needs no plugin. These tools only read and write timeline files, and render the reels themselves.
