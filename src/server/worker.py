"""Keep models resident and exchange job messages over a private pipe."""

import subprocess
import sys
import traceback
from dataclasses import asdict
from multiprocessing.connection import Connection
from pathlib import Path
from typing import cast

import soundfile as sf
import torchaudio as ta
import whisper
from beartype import beartype

from src import artifacts
from src.logic.alignment import BUNDLE, align, emissions
from src.logic.transcription import WHISPER_MODEL, audio, recognize, separate

ALIGNMENT_PROGRESS = 84


class AudioEngine:
    def __init__(self) -> None:
        print("Loading Demucs...", flush=True)
        self.separator = cast(
            ta.models.HDemucs, ta.pipelines.HDEMUCS_HIGH_MUSDB_PLUS.get_model()
        ).eval()
        print("Loading Whisper...", flush=True)
        self.recognizer = whisper.load_model(WHISPER_MODEL, device="cpu").eval()
        print("Loading wav2vec...", flush=True)
        self.aligner = BUNDLE.get_model().eval()

    @beartype
    def run(self, folder: Path, channel: Connection) -> dict[str, object]:
        def report(progress: int | float, label: str) -> None:
            channel.send({"progress": int(progress), "label": label})

        separate(folder, report, self.separator)
        samples = audio(folder)
        raw = recognize(samples, report, self.recognizer)
        report(ALIGNMENT_PROGRESS, "Aligning words to vocals")
        words = align(raw, samples, emissions(samples, self.aligner))
        frames = sf.info(folder / artifacts.MIX).frames
        return {"words": [asdict(word) for word in words], "frames": frames}


def serve(channel: Connection) -> None:
    engine = AudioEngine()
    channel.send({"ready": True})
    while True:
        try:
            folder = channel.recv()
        except EOFError:
            return
        try:
            channel.send(engine.run(folder, channel))
        except ValueError as exc:
            channel.send({"error": str(exc)})
        except (subprocess.CalledProcessError, OSError, RuntimeError):
            traceback.print_exc()
            channel.send(
                {"error": "Could not process the audio. Check the format and vocal level."}
            )


if __name__ == "__main__":
    with Connection(int(sys.argv[1])) as channel:
        serve(channel)
