# autolyrics

[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![Managed with uv](https://img.shields.io/badge/managed%20with-uv-DE5FE9)](https://docs.astral.sh/uv/)
[![MIT license](https://img.shields.io/badge/license-MIT-36BDA7)](LICENSE)

Turn English songs into synced, editable titles for **Final Cut Pro**. autolyrics isolates the vocals and times each word locally. Fine-tune the lyrics in your browser, preview the titles, and export FCPXML.

![The autolyrics editor with “light” selected in the timed lyrics, a widescreen title preview, and the vocal waveform below](docs/editor.png)

## Quick start on macOS

Install [uv](https://docs.astral.sh/uv/) and FFmpeg once with Homebrew.

```sh
brew install uv ffmpeg
```

From the repository root, start the app with Python 3.12 via uv.

```sh
uv run -m src.server.main --open
```

The first launch downloads any missing models. The server loads them once at startup and keeps them in memory between songs.

Open [127.0.0.1:8765](http://127.0.0.1:8765) if the browser doesn’t open automatically. Keep the server private.

## From song to timeline

1. **Import audio.** Drop a song into the browser or click **Choose audio file**. The app processes one song at a time, up to 512 MB.
2. **Check the timing.** Press **Space** to play or pause. Switch between the original mix and isolated vocals. Click a word to correct its text or nudge its start time one frame at a time.
3. **Preview the titles.** Choose portrait (9:16, 1080 × 1920, default) or landscape (16:9, 1920 × 1080). Lyrics reflow as you adjust the type size and margins.
4. **Export FCPXML.** Match the frame rate to your Final Cut timeline. To include audio, select **Include mix in XML** and enter the audio file’s absolute path on the editing Mac. Import the exported XML into Final Cut Pro.

> **Export before closing the tab.** After upload, refresh the same tab to resume processing or restore confirmed edits and layout settings. Clearing the song, replacing it, or stopping the server removes the temporary song.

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
