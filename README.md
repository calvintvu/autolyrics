# LyricSync

Double-click **Start LyricSync.command** on the Mac or run `python server.py` with Python 3.12, FFmpeg and the packages in requirements.txt. The default address is http://127.0.0.1:8765. This is a single-user app. Keep it private. For remote use, a private SSH tunnel to this loopback address works without opening the service to the public.

## One song per tab

Import an English song up to 512 MB. Each request runs Demucs, Whisper and wav2vec 2.0 in a disposable process. The server accepts one request at a time and rejects concurrent uploads. No database, project library or queue is used.

The server uses a temporary directory for the input, decoded mix, vocal stem and results. It removes the directory after sending the response, on cancellation, on a detected disconnect or on processing errors. Model weights stay cached. Hard crashes or power loss can leave temporary files behind. For containers, mount a suitably sized tmpfs at /tmp if you want those files only in memory. If using a reverse proxy, disable upload and response buffering and allow long requests.

The browser keeps the source file, isolated vocals, waveform, lyrics and undo history in the current tab. Delete song, replacing the file and refreshing clear that session. Export first to keep edits. Delete and Replace also abort active requests. Previously downloaded files, original music and older versions' jobs directories are outside the current session and remain untouched.

## Editing and export

Space toggles playback. Click a word to edit its text or timing. Use the frame buttons for small changes, or seek on the waveform and choose Set at playhead. Click the review count to jump to uncertain words.

Choose the frame rate of your Final Cut timeline. Export generates titles-only FCPXML in the browser by default. Align the project start to the beginning of the song, including its intro. To reference the original mix, enable Include mix and supply the absolute path on the editing Mac. The browser cannot discover this path automatically. Preview wrapping may vary slightly in Final Cut.

## Python development

With the Python 3.12 virtual environment activated and the app dependencies installed, run these checks from the repository root.

```sh
python -m pip install ruff==0.17.7
ruff check .
ruff format --check .
python -m unittest -v
```

Run `ruff format .` to apply formatting. The offline tests use FFmpeg and synthetic audio with mocked model outputs. They do not download model weights.
