# autolyrics

Transcribe English songs locally, edit word timings, and export synced titles for Final Cut Pro.

## Run locally

Install Python 3.12 and FFmpeg, then run these commands from the repository root.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python server.py --open
```

The app opens at [127.0.0.1:8765](http://127.0.0.1:8765). Keep the server private. It processes one song at a time, up to 512 MB.

## Edit and export

- Press **Space** to play or pause. Click a word to edit its text or timing.
- Match the frame rate to your Final Cut timeline and export FCPXML. To include audio, select **Include mix** and enter the file’s absolute path on the editing Mac.
- **Export before refreshing, replacing, or deleting a song.** Edits live only in the current tab.

## Development

With the virtual environment active, run the linter, formatting check, and offline tests.

```sh
python -m pip install ruff==0.17.7
ruff check .
ruff format --check .
python -m unittest -v
```
