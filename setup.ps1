# Sets up the editing pipeline on a Windows laptop.
# Run from the repository folder:   powershell -ExecutionPolicy Bypass -File setup.ps1
# Safe to run again: it skips what is already done.

$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

function Say($text) { Write-Host ""; Write-Host "== $text" }

Say "Python"
$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) {
    Write-Host "Python is not installed. Install Python 3.11 or newer from https://www.python.org/downloads/"
    Write-Host "(tick 'Add python.exe to PATH' in the installer), then run this script again."
    exit 1
}
$version = & python -c "import sys; print('%d.%d' % sys.version_info[:2])"
if ([version]$version -lt [version]"3.11") {
    Write-Host "Python $version is too old. Install Python 3.11 or newer, then run this script again."
    exit 1
}
Write-Host "Python $version found."

Say "Project environment"
if (-not (Test-Path -LiteralPath ".venv\Scripts\python.exe")) {
    & python -m venv .venv
}
& .\.venv\Scripts\python.exe -m pip install --quiet --disable-pip-version-check -e .
if ($LASTEXITCODE -ne 0) { Write-Host "Installing the Python packages failed. See the messages above."; exit 1 }
Write-Host "Python packages installed."

Say "ffmpeg"
if (Get-Command ffmpeg -ErrorAction SilentlyContinue) {
    Write-Host "ffmpeg found."
} else {
    $answer = Read-Host "ffmpeg is not installed. Install it now with winget? (y/n)"
    if ($answer -eq "y") {
        winget install --id Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements
        Write-Host "ffmpeg installed. CLOSE this window and the Claude app, open them again, and run this script once more"
        Write-Host "so that ffmpeg is found."
        exit 0
    }
    Write-Host "Skipped. The pipeline cannot transcribe without ffmpeg."
}

Say "Settings"
if (-not (Test-Path -LiteralPath "config.json")) {
    Copy-Item -LiteralPath "config.example.json" -Destination "config.json"
    Write-Host "Created config.json. Open it and set the three paths:"
    Write-Host "  premiere_exe   where Adobe Premiere Pro.exe is"
    Write-Host "  asset_library  the team's assets folder"
    Write-Host "  jobs_dir       an empty folder where each video's working files will go"
    Write-Host "Then run this script again."
    exit 0
}

Say "Checking this machine"
& .\.venv\Scripts\python.exe -m pipeline.preflight config.json
if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "Fix the FAIL lines above, then run this script again."
    exit 1
}

Say "Ready"
Write-Host "Next: install the Premiere panel (see SETUP.md, step 3)."
