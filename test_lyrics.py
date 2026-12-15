"""Offline checks for the transcription and export boundaries."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

import numpy as np
import soundfile as sf
import torch
from beartype.roar import BeartypeCallHintParamViolation

import artifacts
import engine
import export
import predict
import worker


class LyricsTests(unittest.TestCase):
    def test_runtime_checks(self) -> None:
        with self.assertRaises(BeartypeCallHintParamViolation):
            engine.frame_energy(np.zeros((100, 2), dtype=np.float32), 10)
        with self.assertRaises(BeartypeCallHintParamViolation):
            engine.frame_energy(np.zeros(100, dtype=np.float64), 10)
        with self.assertRaises(BeartypeCallHintParamViolation):
            engine.RecognizedWord("hello", 0.0, 1.0, "low")

    def test_worker(self) -> None:
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(engine.ta.pipelines.HDEMUCS_HIGH_MUSDB_PLUS, "get_model") as demucs,
            patch.object(engine.whisper, "load_model") as whisper,
            patch.object(predict.BUNDLE, "get_model") as wav2vec,
            redirect_stdout(io.StringIO()) as events,
        ):
            folder = Path(directory)
            # Span a Demucs chunk boundary and preserve the exact source length.
            samples = np.sin(np.arange(engine.MIX_RATE * 7) * 0.1)
            sf.write(folder / artifacts.UPLOAD, samples, engine.MIX_RATE, format="WAV")
            separator = demucs.return_value.eval.return_value
            separator.sources = ["vocals"]
            separator.side_effect = lambda chunk: chunk[:, None]
            whisper.return_value.transcribe.return_value = {
                "segments": [
                    {"words": [{"word": " Hello!", "start": 0.1, "end": 0.5, "probability": 0.55}]}
                ]
            }
            logits = torch.zeros(1, 350, len(predict.BUNDLE.get_labels()))
            logits[:, :, 0] = 10
            wav2vec.return_value.eval.return_value.return_value = (logits, None)
            worker.run(folder)
            result = json.loads((folder / artifacts.RESULT).read_text())
            self.assertEqual(result["frames"], len(samples))
            self.assertEqual(sf.info(folder / artifacts.VOCALS).frames, len(samples))
            self.assertEqual(
                result["words"], [{"text": "hello", "start": 0.1, "end": 0.5, "review": True}]
            )
            progress = [json.loads(line)["progress"] for line in events.getvalue().splitlines()]
            self.assertEqual(progress, sorted(progress))

    def test_export(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            sf.write(folder / artifacts.MIX, np.zeros(44100), 44100)
            data: export.ExportData = {
                "rate": "30000/1001",
                "name": "Song",
                "mix": True,
                "size": 64,
                "cues": [{"start": 0, "end": 0.5, "show": "Hello", "hide": " world"}],
            }
            root = ET.fromstring(export.make(folder, data))
            self.assertEqual(root.find(".//title").get("duration"), "15015/30000s")
            self.assertIsNotNone(root.find(".//asset-clip"))
            data["rate"] = 27
            with self.assertRaises(ValueError):
                export.make(folder, data)
