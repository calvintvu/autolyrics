"""Local English lyric transcription. All timestamps are relative to the original mix."""

import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, TypedDict, cast

import numpy as np
import soundfile as sf
import torch
import torchaudio as ta
import whisper
from beartype import beartype
from beartype.vale import IsAttr, IsEqual
from numpy.typing import NDArray

from src import artifacts

Report = Callable[[int | float, str], None]
Waveform = Annotated[NDArray[np.float32], IsAttr["ndim", IsEqual[1]]]

CPU_THREADS = 6
CHANNELS = 2
MIX_RATE = 44_100
SPEECH_RATE = 16_000
SEPARATION_SECONDS = 6
CONTEXT_SECONDS = 1
MIN_MIX_STD = 1e-5
SEPARATION_START = 6
SEPARATION_WEIGHT = 40
TRANSCRIPTION_START = 48
TRANSCRIPTION_WEIGHT = 34

WHISPER_MODEL = "small.en"
FRAMES_PER_SECOND = 10
FRAME_SAMPLES = SPEECH_RATE // FRAMES_PER_SECOND
WINDOW_FRAMES = 30 * FRAMES_PER_SECOND
LOOKAHEAD_FRAMES = 25
INTRO_PADDING_FRAMES = 5
SMOOTHING_FRAMES = 5
CUT_SEARCH_START = 233
CUT_SEARCH_STOP = 286
ACTIVITY_FLOOR = 0.008
ACTIVITY_PERCENTILE = 95
ACTIVITY_RATIO = 0.16
TRANSCRIPTION_FLOOR = 0.009
WORD_TRIM = '.,!?–—"♪ '
RESULT_PRECISION = 3

torch.set_num_threads(CPU_THREADS)


@beartype
@dataclass(frozen=True, slots=True)
class RecognizedWord:
    text: str
    start: float
    end: float
    prob: float


def _decode(folder: Path) -> tuple[NDArray[np.float32], int]:
    mix_path = folder / artifacts.MIX
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-y",
            "-i",
            folder / artifacts.UPLOAD,
            "-vn",
            "-ac",
            str(CHANNELS),
            "-ar",
            str(MIX_RATE),
            "-c:a",
            "pcm_s16le",
            mix_path,
        ],
        check=True,
    )
    mix, rate = sf.read(mix_path, dtype="float32")
    if len(mix) < rate:
        raise ValueError("Please use at least one second of audio.")
    return np.asarray(mix, dtype=np.float32), rate


def _isolate_chunk(model: torch.nn.Module, chunk: torch.Tensor, vocal_index: int) -> torch.Tensor:
    mono = chunk.mean(0)
    center = mono.mean()
    scale = mono.std().clamp_min(MIN_MIX_STD)
    sources = model(((chunk - center) / scale)[None])
    return sources[0, vocal_index] * scale + center


@beartype
@torch.inference_mode()
def separate(folder: Path, report: Report) -> None:
    stem_path = folder / artifacts.VOCALS
    report(3, "Decoding audio")
    mix, rate = _decode(folder)
    report(SEPARATION_START, "Loading Demucs")
    model = cast(ta.models.HDemucs, ta.pipelines.HDEMUCS_HIGH_MUSDB_PLUS.get_model()).eval()
    vocal_index = model.sources.index("vocals")
    chunk_size = rate * SEPARATION_SECONDS
    context = rate * CONTEXT_SECONDS
    with sf.SoundFile(stem_path, "w", rate, CHANNELS, subtype="PCM_24") as dest:
        for start in range(0, len(mix), chunk_size):
            end = min(start + chunk_size, len(mix))
            left = max(start - context, 0)
            chunk = torch.tensor(mix[left : end + context].T.copy())
            vocals = _isolate_chunk(model, chunk, vocal_index)
            dest.write(vocals[:, start - left : end - left].T.numpy())
            report(SEPARATION_START + SEPARATION_WEIGHT * end / len(mix), "Isolating vocals")
    if sf.info(stem_path).frames != len(mix):
        raise ValueError("Vocal separation changed the audio duration.")


@beartype
def audio(folder: Path) -> Waveform:
    vocals, rate = sf.read(folder / artifacts.VOCALS, dtype="float32")
    return ta.functional.resample(torch.tensor(vocals.mean(1)), rate, SPEECH_RATE).numpy()


@beartype
def frame_energy(samples: Waveform, frame_size: int) -> Waveform:
    complete = len(samples) // frame_size * frame_size
    frames = samples[:complete].reshape(-1, frame_size)
    return np.sqrt(np.mean(frames**2, axis=1))


class WhisperWord(TypedDict):
    word: str
    start: float
    end: float
    probability: float


class WhisperSegment(TypedDict):
    words: list[WhisperWord]


def _first_vocal_frame(energy: Waveform) -> int:
    kernel = np.ones(SMOOTHING_FRAMES)
    threshold = max(ACTIVITY_FLOOR, np.percentile(energy, ACTIVITY_PERCENTILE) * ACTIVITY_RATIO)
    active = np.flatnonzero(np.convolve(energy, kernel / SMOOTHING_FRAMES, "same") > threshold)
    if not len(active):
        raise ValueError("No clear vocals detected.")
    return max(0, int(active[0]) - INTRO_PADDING_FRAMES)


def _window_end(energy: Waveform, start: int) -> int:
    if len(energy) - start <= WINDOW_FRAMES:
        return len(energy)
    # Cut at the center of the quietest window near the end of the chunk.
    search = energy[start + CUT_SEARCH_START : start + CUT_SEARCH_STOP]
    quietest = int(np.argmin(np.convolve(search, np.ones(SMOOTHING_FRAMES), "valid")))
    return start + CUT_SEARCH_START + SMOOTHING_FRAMES // 2 + quietest


def _normalize_word(word: WhisperWord, start: int, end: int) -> RecognizedWord | None:
    text = word["word"].strip().lower().strip(WORD_TRIM)
    # The next window owns words starting in the lookahead.
    if not text or word["end"] <= word["start"] or start + word["start"] * FRAMES_PER_SECOND >= end:
        return None
    offset = start / FRAMES_PER_SECOND
    return RecognizedWord(
        text=text,
        start=round(offset + word["start"], RESULT_PRECISION),
        end=round(offset + word["end"], RESULT_PRECISION),
        prob=round(float(word["probability"]), RESULT_PRECISION),
    )


def _transcribe_window(
    model: whisper.Whisper, samples: Waveform, start: int, end: int
) -> list[RecognizedWord]:
    context_end = min(start + WINDOW_FRAMES, end + LOOKAHEAD_FRAMES)
    result = model.transcribe(
        samples[start * FRAME_SAMPLES : context_end * FRAME_SAMPLES],
        language="en",
        word_timestamps=True,
        temperature=0,
        fp16=False,
        condition_on_previous_text=False,
        hallucination_silence_threshold=None,
    )
    # Whisper's return annotation does not describe nested word timestamps.
    segments = cast(list[WhisperSegment], result["segments"])
    words = []
    for segment in segments:
        for raw in segment["words"]:
            word = _normalize_word(raw, start, end)
            if word is not None:
                words.append(word)
    return words


@beartype
def recognize(samples: Waveform, report: Report) -> list[RecognizedWord]:
    energy = frame_energy(samples, FRAME_SAMPLES)
    start = _first_vocal_frame(energy)
    report(47, "Loading Whisper")
    model = whisper.load_model(WHISPER_MODEL, device="cpu")
    words = []
    while start < len(energy):
        end = _window_end(energy, start)
        if np.max(energy[start:end]) > TRANSCRIPTION_FLOOR:
            words.extend(_transcribe_window(model, samples, start, end))
        start = end
        report(
            TRANSCRIPTION_START + TRANSCRIPTION_WEIGHT * start / len(energy), "Transcribing vocals"
        )
    return words
