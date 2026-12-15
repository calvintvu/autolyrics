"""One process per upload. stdout is a stream of progress events."""

import json
import sys
from dataclasses import asdict
from pathlib import Path

from beartype import beartype

from src import artifacts

ALIGNMENT_PROGRESS = 84


@beartype
def report(progress: int | float, label: str) -> None:
    print(json.dumps({"progress": int(progress), "label": label}), flush=True)


@beartype
def run(folder: Path) -> None:
    import soundfile as sf

    from src.logic.alignment import align, emissions
    from src.logic.transcription import audio, recognize, separate

    separate(folder, report)
    samples = audio(folder)
    raw = recognize(samples, report)
    report(ALIGNMENT_PROGRESS, "Aligning words to vocals")
    words = align(raw, samples, emissions(samples))
    info = sf.info(folder / artifacts.MIX)
    result = {"words": [asdict(word) for word in words], "frames": info.frames}
    (folder / artifacts.RESULT).write_text(json.dumps(result))


if __name__ == "__main__":
    try:
        run(Path(sys.argv[1]))
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}), flush=True)
        sys.exit(1)
