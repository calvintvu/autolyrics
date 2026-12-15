# autolyrics

Transcribe English songs locally, edit word timings, and export synced titles for Final Cut Pro.

## Run locally

Install uv and FFmpeg once with Homebrew, then start the app from the repository root.

```sh
brew install uv ffmpeg
uv run -m src.server.main --open
```

The server downloads any missing models and loads Demucs, Whisper, and wav2vec once at startup. It keeps them in memory between songs. The app opens at [127.0.0.1:8765](http://127.0.0.1:8765). Keep the server private. It processes one song at a time, up to 512 MB.

## Edit and export

- Press **Space** to play or pause. Click a word to edit its text or timing.
- Match the frame rate to your Final Cut timeline and export FCPXML. To include audio, select **Include mix** and enter the file’s absolute path on the editing Mac.
- **Export before refreshing, replacing, or clearing a song.** Edits live only in the current tab.

## Development

`src/server/main.py` starts the app. HTTP handling and the worker live in `src/server/`, transcription, alignment, and export in `src/logic/`, and the browser editor in `src/web/`. Both Python packages use `src/artifacts.py` for temporary filenames.

Restart the server after changing Python files or adding JavaScript modules. Refresh the browser to pick up edits to existing frontend files.

```sh
uv run ruff check .
uv run ruff format --check .
uv run pyright
```
