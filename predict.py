"""Refine Whisper word starts using wav2vec emissions and vocal energy."""

from dataclasses import dataclass

import numpy as np
import torch
import torchaudio as ta
from beartype import beartype

from engine import SPEECH_RATE, RecognizedWord, Waveform, frame_energy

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
        left = round(word.start * FRAMES_PER_SECOND)
        right = min(len(log_probs), round(word.end * FRAMES_PER_SECOND))
        duration = right - left
        if duration <= 0:
            continue
        segment = energy[left:right]
        if max(segment) < SILENCE_FLOOR:
            continue
        start = left
        threshold = max(ONSET_FLOOR, np.percentile(segment, ONSET_PERCENTILE) * ONSET_RATIO)
        strong = np.flatnonzero(segment >= threshold)
        if len(strong):
            start += max(0, int(strong[0]) - 1)
        # Stay inside the Whisper window so a sung vowel cannot drift into the next word.
        target = [character_ids[c] for c in word.text.upper() if c in character_ids]
        if target and duration > 2 * len(target):
            path, score = ta.functional.forced_align(
                log_probs[None, left:right], torch.tensor([target])
            )
            ids = torch.where(path[0] > 0)[0]
            first = left + int(ids[0])
            strength = float(score[0, ids].exp().mean())
            if strength > MIN_CTC_CONFIDENCE:
                latest = (
                    left + MAX_DELAY_FRAMES
                    if duration < LONG_WORD_FRAMES
                    else right - MIN_TAIL_FRAMES
                )
                start = max(start, min(first - CTC_LEAD_FRAMES, latest))
        if duration > LONG_WORD_FRAMES and len(strong):
            # Look for the last quiet-to-loud transition after a held note.
            quiet = np.flatnonzero(segment[:-SKIP_TAIL_FRAMES] < threshold * QUIET_RATIO)
            if len(quiet) and quiet[-1] > MIN_HOLD_FRAMES and max(segment[quiet[-1] :]) > threshold:
                start = max(start, left + int(quiet[-1]) - 1)
        start = min(max(start, left), right - 1)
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
