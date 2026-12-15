"""Refine Whisper word starts using wav2vec emissions and vocal energy."""

from dataclasses import dataclass

import numpy as np
import torch
import torchaudio as ta
from beartype import beartype

from src.logic.transcription import SPEECH_RATE, RecognizedWord, Waveform, frame_energy

BUNDLE = ta.pipelines.WAV2VEC2_ASR_BASE_960H
FRAMES_PER_SECOND = 50
FRAME_SAMPLES = SPEECH_RATE // FRAMES_PER_SECOND
CHUNK_SECONDS = 20
CONTEXT_SECONDS = 2
MIN_STD = 1e-6

SILENCE_FLOOR = 0.004
ONSET_FLOOR = 0.007
ONSET_PERCENTILE = 90
ONSET_RATIO = 0.23
MIN_CTC_CONFIDENCE = 0.14
CTC_LEAD_FRAMES = 3
MAX_DELAY_FRAMES = 10
LONG_WORD_FRAMES = 45
MIN_TAIL_FRAMES = 8
QUIET_RATIO = 0.6
SKIP_TAIL_FRAMES = 12
MIN_HOLD_FRAMES = 6
MIN_WORD_FRAMES = 3
MIN_CROWDED_PROBABILITY = 0.3
REVIEW_PROBABILITY = 0.6


@beartype
@dataclass(frozen=True, slots=True)
class AlignedWord:
    text: str
    start: float
    end: float
    review: bool


@beartype
@torch.inference_mode()
def emissions(samples: Waveform) -> torch.Tensor:
    model = BUNDLE.get_model().eval()
    data = torch.tensor(samples)
    chunk_size = CHUNK_SECONDS * SPEECH_RATE
    context = CONTEXT_SECONDS * SPEECH_RATE
    parts = []
    for start in range(0, len(samples), chunk_size):
        left = max(0, start - context)
        chunk = data[left : start + chunk_size + context]
        normalized = (chunk - chunk.mean()) / chunk.std().clamp_min(MIN_STD)
        logits, _ = model(normalized[None])
        offset = (start - left) // FRAME_SAMPLES
        parts.append(logits[0].log_softmax(1)[offset : offset + chunk_size // FRAME_SAMPLES])
    return torch.cat(parts)


def _energy_onset(segment: Waveform) -> int:
    threshold = max(ONSET_FLOOR, np.percentile(segment, ONSET_PERCENTILE) * ONSET_RATIO)
    strong = np.flatnonzero(segment >= threshold)
    if not len(strong):
        return 0
    onset = max(0, int(strong[0]) - 1)
    if len(segment) > LONG_WORD_FRAMES:
        # Look for the last quiet-to-loud transition after a held note.
        quiet = np.flatnonzero(segment[:-SKIP_TAIL_FRAMES] < threshold * QUIET_RATIO)
        if len(quiet) and quiet[-1] > MIN_HOLD_FRAMES and max(segment[quiet[-1] :]) > threshold:
            onset = max(onset, int(quiet[-1]) - 1)
    return onset


def _ctc_onset(log_probs: torch.Tensor, target: list[int]) -> int:
    """Return a frame offset within this word's Whisper window."""
    duration = len(log_probs)
    if not target or duration <= 2 * len(target):
        return 0
    path, score = ta.functional.forced_align(log_probs[None], torch.tensor([target]))
    ids = torch.where(path[0] > 0)[0]
    strength = float(score[0, ids].exp().mean())
    if strength <= MIN_CTC_CONFIDENCE:
        return 0
    latest = MAX_DELAY_FRAMES if duration < LONG_WORD_FRAMES else duration - MIN_TAIL_FRAMES
    return max(0, min(int(ids[0]) - CTC_LEAD_FRAMES, latest))


def _word_bounds(
    word: RecognizedWord, energy: Waveform, log_probs: torch.Tensor, character_ids: dict[str, int]
) -> tuple[int, int] | None:
    left = round(word.start * FRAMES_PER_SECOND)
    right = min(len(log_probs), round(word.end * FRAMES_PER_SECOND))
    segment = energy[left:right]
    if not len(segment) or max(segment) < SILENCE_FLOOR:
        return None

    # Stay inside the Whisper window so a sung vowel cannot drift into the next word.
    target = [character_ids[c] for c in word.text.upper() if c in character_ids]
    onset = max(_energy_onset(segment), _ctc_onset(log_probs[left:right], target))
    return min(left + onset, right - 1), right


@beartype
def align(
    words: list[RecognizedWord], samples: Waveform, log_probs: torch.Tensor
) -> list[AlignedWord]:
    labels = BUNDLE.get_labels()
    # Skip the CTC blank and word separator.
    character_ids = {char: index for index, char in enumerate(labels) if index >= 2}
    energy = frame_energy(samples, FRAME_SAMPLES)
    output = []
    previous_start = None
    for word in words:
        bounds = _word_bounds(word, energy, log_probs, character_ids)
        if bounds is None:
            continue
        start, right = bounds
        if previous_start is not None and start - previous_start < MIN_WORD_FRAMES:
            if word.prob < MIN_CROWDED_PROBABILITY:
                continue
            start = previous_start + MIN_WORD_FRAMES
        if start >= len(log_probs) - MIN_WORD_FRAMES:
            continue
        output.append(
            AlignedWord(
                text=word.text,
                start=start / FRAMES_PER_SECOND,
                end=max(start + MIN_WORD_FRAMES, right) / FRAMES_PER_SECOND,
                review=word.prob < REVIEW_PROBABILITY,
            )
        )
        previous_start = start
    if not output:
        raise ValueError("No lyrics recognized. Try a vocal stem or a clearer mix.")
    return output
