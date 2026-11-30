---
name: shareh-update
description: Get the newest version of the Shareh editing tools from GitHub. Use when an editor runs /shareh-update, says "update the tools", or the lead says the tools were updated.
---

# Shareh update

Bring this laptop's tools up to date. The editor never opens a terminal: you run everything. Run from the repository root. `PY` is `.venv/Scripts/python` on Windows, `.venv/bin/python` on macOS.

0. **Git.** If `git --version` fails, try `C:/Program Files/Git/cmd/git.exe`; if that is missing too, install it with `winget install -e --id Git.Git --accept-source-agreements --accept-package-agreements` and use that path.
1. **Local changes.** `git status --porcelain`. If tracked files were changed on this laptop, list them and ask the editor whether to drop them. An editor's laptop should have none; `config.json`, `.venv` and the house-style media are not tracked and are never touched.
2. **Pull.** `git pull --ff-only`. If GitHub asks to sign in, a browser window opens: tell the editor to sign in there. If the pull cannot fast-forward, stop and tell the editor to ask the lead.
3. **Packages.** If `pyproject.toml` changed in the pull, run `PY -m pip install --quiet --disable-pip-version-check -e .`.
4. **Check.** `PY -m pipeline.preflight config.json`. If `house_media` fails, run `PY -m pipeline.housemedia install config.json`. For anything else, follow `/shareh-setup`.
5. **Done.** In two or three lines: what changed (`git log --oneline` for the new commits, in plain words), and that commands and skills that changed take effect in a **new session**: tell the editor to start one.
