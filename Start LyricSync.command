#!/bin/bash
set -e
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if ! command -v ffmpeg >/dev/null; then echo 'Install FFmpeg first with brew install ffmpeg'; exit 1; fi
if [ ! -x .venv/bin/python ]; then python3.12 -m venv .venv; fi
if ! .venv/bin/python -c 'import torch,torchaudio,soundfile,whisper,beartype' 2>/dev/null; then
  .venv/bin/python -m pip install -r requirements.txt
fi
exec .venv/bin/python server.py --open
