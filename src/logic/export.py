from fractions import Fraction
from pathlib import Path
from typing import NotRequired, TypedDict
from xml.etree import ElementTree as ET

import soundfile as sf
from beartype import beartype

from src import artifacts

SUPPORTED_RATES = frozenset(
    map(Fraction, ["24", "25", "30", "60", "24000/1001", "30000/1001", "60000/1001"])
)
FORMAT_ID = "r1"
TITLE_ID = "r2"
AUDIO_ID = "r3"
TITLE_KEY = "9999/999166631/999166633/2/"
FLATTEN_KEY = TITLE_KEY + "351"
ALIGNMENT_KEY = TITLE_KEY + "354/999169573/401"


class Cue(TypedDict):
    start: float | int
    end: float | int
    show: str
    hide: str


class ExportData(TypedDict):
    ratio: NotRequired[str]
    rate: str | int | float
    name: str
    mix: bool
    size: int | float | str
    cues: list[Cue]


@beartype
def make(folder: Path, data: ExportData) -> bytes:
    return _render(
        folder,
        data["rate"],
        data["name"],
        data["mix"],
        data["size"],
        data["cues"],
        data.get("ratio", "9:16"),
    )


@beartype
def _render(
    folder: Path,
    frame_rate: str | int | float,
    song: str,
    include_mix: bool,
    size: int | float | str,
    cues: list[Cue],
    ratio: str = "9:16",
) -> bytes:
    if ratio not in ("9:16", "16:9"):
        raise ValueError(f"Unsupported aspect ratio: {ratio}")
    rate = Fraction(frame_rate)
    if rate not in SUPPORTED_RATES:
        raise ValueError(f"Unsupported frame rate: {rate}")
    mix_path = folder / artifacts.MIX
    info = sf.info(mix_path)
    total = round(info.duration * rate)
    root = ET.Element("fcpxml", version="1.9")
    resources = _resources(root, _time(1, rate), ratio)
    gap = _timeline(root, song, _time(total, rate))
    if include_mix:
        clip_frames = min(total, int(info.duration * rate))
        _add_mix(
            resources, gap, mix_path, song, info.frames, info.samplerate, _time(clip_frames, rate)
        )
    _add_cues(gap, cues, rate, total, str(size))
    return b'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n' + ET.tostring(
        root, encoding="utf-8"
    )


def _time(frames: int, rate: Fraction) -> str:
    return f"{frames * rate.denominator}/{rate.numerator}s"


def _resources(root: ET.Element, frame_duration: str, ratio: str) -> ET.Element:
    width, height = ("1920", "1080") if ratio == "16:9" else ("1080", "1920")
    res = ET.SubElement(root, "resources")
    ET.SubElement(
        res,
        "format",
        id=FORMAT_ID,
        frameDuration=frame_duration,
        width=width,
        height=height,
        colorSpace="1-1-1 (Rec. 709)",
    )
    ET.SubElement(
        res,
        "effect",
        id=TITLE_ID,
        name="Basic Title",
        uid=".../Titles.localized/Bumper:Opener.localized/Basic Title.localized/Basic Title.moti",
    )
    return res


def _timeline(root: ET.Element, song: str, duration: str) -> ET.Element:
    name = song + " • Lyrics"
    event = ET.SubElement(ET.SubElement(root, "library"), "event", name=name)
    project = ET.SubElement(event, "project", name=name)
    seq = ET.SubElement(
        project,
        "sequence",
        format=FORMAT_ID,
        duration=duration,
        tcStart="0s",
        tcFormat="NDF",
        audioLayout="stereo",
        audioRate="48k",
    )
    return ET.SubElement(
        ET.SubElement(seq, "spine"), "gap", name="Gap", start="0s", offset="0s", duration=duration
    )


def _add_mix(
    res: ET.Element,
    gap: ET.Element,
    mix_path: Path,
    song: str,
    frames: int,
    sample_rate: int,
    duration: str,
) -> None:
    asset = ET.SubElement(
        res,
        "asset",
        id=AUDIO_ID,
        name=song,
        start="0s",
        duration=f"{frames}/{sample_rate}s",
        hasAudio="1",
        audioSources="1",
        audioChannels="2",
        audioRate=str(sample_rate),
    )
    ET.SubElement(
        asset,
        "media-rep",
        kind="original-media",
        src=mix_path.resolve().as_uri(),
    )
    ET.SubElement(
        gap,
        "asset-clip",
        ref=AUDIO_ID,
        name=song,
        lane="-1",
        offset="0s",
        start="0s",
        duration=duration,
        audioRole="music",
    )


def _add_cues(gap: ET.Element, cues: list[Cue], rate: Fraction, total: int, size: str) -> None:
    previous_end = 0
    for i, cue in enumerate(cues):
        start = round(cue["start"] * rate)
        end = min(total, round(cue["end"] * rate))
        if start < previous_end or end <= start:
            raise ValueError(
                f"Check the timing around {cue['start']:.2f}s. Each word needs at least one frame."
            )
        previous_end = end
        _add_title(gap, i, cue, size, _time(start, rate), _time(end - start, rate))


def _add_title(gap: ET.Element, i: int, cue: Cue, size: str, offset: str, duration: str) -> None:
    title = ET.SubElement(
        gap,
        "title",
        ref=TITLE_ID,
        lane="1",
        offset=offset,
        start="0s",
        duration=duration,
        name=cue["show"].split()[-1] + " • Reveal",
    )
    ET.SubElement(title, "param", name="Flatten", key=FLATTEN_KEY, value="1")
    ET.SubElement(title, "param", name="Alignment", key=ALIGNMENT_KEY, value="1 (Center)")
    text = ET.SubElement(title, "text")
    for j, part in enumerate([cue["show"], cue["hide"]]):
        if not part:
            continue
        ref = f"ts{i}_{j}"
        ET.SubElement(text, "text-style", ref=ref).text = part
        ET.SubElement(
            ET.SubElement(title, "text-style-def", id=ref),
            "text-style",
            font="Helvetica Neue",
            fontFace="Bold",
            fontSize=size,
            fontColor="1 1 1 " + str(1 - j),
            alignment="center",
            shadowColor="0 0 0 0" if j else "0 0 0 0.65",
            shadowOffset="5 315",
            shadowBlurRadius="6",
        )
    ET.SubElement(title, "adjust-transform", position="0 0")
