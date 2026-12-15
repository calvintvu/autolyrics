# autolyrics

Transcribe English songs locally, edit word timings, and export synced titles for Final Cut Pro.

## Run locally

Install Python 3.12 and FFmpeg, then run these commands from the repository root.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m src.server.main --open
```

The app opens at [127.0.0.1:8765](http://127.0.0.1:8765). Keep the server private. It processes one song at a time, up to 512 MB.

## Edit and export

- Press **Space** to play or pause. Click a word to edit its text or timing.
- Match the frame rate to your Final Cut timeline and export FCPXML. To include audio, select **Include mix** and enter the file’s absolute path on the editing Mac.
- **Export before refreshing, replacing, or deleting a song.** Edits live only in the current tab.

## Development

`src/server/main.py` starts the app. HTTP handling and the worker live in `src/server/`, transcription, alignment, and export in `src/logic/`, and the browser editor in `src/web/`. Both Python packages use `src/artifacts.py` for temporary filenames.

With the virtual environment active, check linting and formatting with Ruff and types with Pyright.

```sh
python -m pip install ruff pyright
ruff check .
ruff format --check .
pyright
```
