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
- In **Preview**, choose 9:16 (1080 × 1920, default) or 16:9 (1920 × 1080). Lyrics reflow to fit the selected width.
- Match the frame rate to your Final Cut timeline and export FCPXML. To include audio, select **Include mix** and enter the file’s absolute path on the editing Mac.
- After upload, refresh the same tab to resume processing or restore confirmed edits and layout settings. The server keeps one temporary song until cleared, replaced, or stopped. Export before closing the tab or discarding the song.

## Development

`src/server/main.py` starts the app. HTTP handling and the worker live in `src/server/`, transcription, alignment, and export in `src/logic/`, and the browser editor in `src/web/`. Both Python packages use `src/artifacts.py` for temporary filenames.

Restart the server after changing Python files or adding JavaScript modules. Refresh the browser to pick up edits to existing frontend files.

```sh
uv run ruff check .
uv run ruff format --check .
uv run pyright
```

## License

The code is released under the [MIT License](LICENSE).

The app downloads three pretrained models on first run. They aren't part of this repository, and their own terms apply:

- **Whisper** (transcription), from [openai/whisper](https://github.com/openai/whisper), under the MIT License.
- **wav2vec 2.0** (`WAV2VEC2_ASR_BASE_960H`, word alignment), from [torchaudio](https://pytorch.org/audio/stable/pipelines.html), trained on LibriSpeech.
- **Hybrid Demucs** (`HDEMUCS_HIGH_MUSDB_PLUS`, vocal separation), from [torchaudio](https://pytorch.org/audio/stable/pipelines.html), trained on MUSDB-HQ and 150 songs from an internal Meta dataset. MUSDB18 is licensed for non-commercial research only, so check that model's terms before any commercial use.

torchaudio notes that its pretrained weights may carry the licenses of the datasets they were trained on.
