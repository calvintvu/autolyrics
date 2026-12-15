from fractions import Fraction
from pathlib import Path
from typing import TypedDict
from xml.etree import ElementTree as ET

import soundfile as sf
from beartype import beartype

import artifacts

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
    rate: str | int | float
    name: str
    mix: bool
    size: int | float | str
    cues: list[Cue]


@beartype
def make(folder: Path, data: ExportData) -> bytes:
    return _render(folder, data["rate"], data["name"], data["mix"], data["size"], data["cues"])


@beartype
def _render(
    folder: Path,
    frame_rate: str | int | float,
    song: str,
    include_mix: bool,
    size: int | float | str,
    cues: list[Cue],
) -> bytes:
    rate = Fraction(frame_rate)
    if rate not in SUPPORTED_RATES:
        raise ValueError(f"Unsupported frame rate: {rate}")
    info = sf.info(folder / artifacts.MIX)
    total = round(info.duration * rate)

    def time(n: int) -> str:
        return f"{n * rate.denominator}/{rate.numerator}s"

    def add(parent: ET.Element, tag: str, **args: str) -> ET.Element:
        return ET.SubElement(parent, tag, args)

    name = song + " • Lyrics"
    root = ET.Element("fcpxml", version="1.9")
    res = add(root, "resources")
    add(
        res,
        "format",
        id=FORMAT_ID,
        frameDuration=time(1),
        width="1080",
        height="1920",
        colorSpace="1-1-1 (Rec. 709)",
    )
    add(
        res,
        "effect",
        id=TITLE_ID,
        name="Basic Title",
        uid=".../Titles.localized/Bumper:Opener.localized/Basic Title.localized/Basic Title.moti",
    )
    event = add(add(root, "library"), "event", name=name)
    project = add(event, "project", name=name)
    seq = add(
        project,
        "sequence",
        format=FORMAT_ID,
        duration=time(total),
        tcStart="0s",
        tcFormat="NDF",
        audioLayout="stereo",
        audioRate="48k",
    )
    gap = add(add(seq, "spine"), "gap", name="Gap", start="0s", offset="0s", duration=time(total))
    if include_mix:
        asset = add(
            res,
            "asset",
            id=AUDIO_ID,
            name=song,
            start="0s",
            duration=f"{info.frames}/{info.samplerate}s",
            hasAudio="1",
            audioSources="1",
            audioChannels="2",
            audioRate=str(info.samplerate),
        )
        add(
            asset,
            "media-rep",
            kind="original-media",
            src=(folder / artifacts.MIX).resolve().as_uri(),
        )
        add(
            gap,
            "asset-clip",
            ref=AUDIO_ID,
            name=song,
            lane="-1",
            offset="0s",
            start="0s",
            duration=time(min(total, int(info.duration * rate))),
            audioRole="music",
        )
    previous_end = 0
    for i, cue in enumerate(cues):
        start = round(cue["start"] * rate)
        end = min(total, round(cue["end"] * rate))
        if start < previous_end or end <= start:
            raise ValueError(
                f"Check the timing around {cue['start']:.2f}s. Each word needs at least one frame."
            )
        previous_end = end
        t = add(
            gap,
            "title",
            ref=TITLE_ID,
            lane="1",
            offset=time(start),
            start="0s",
            duration=time(end - start),
            name=cue["show"].split()[-1] + " • Reveal",
        )
        add(t, "param", name="Flatten", key=FLATTEN_KEY, value="1")
        add(t, "param", name="Alignment", key=ALIGNMENT_KEY, value="1 (Center)")
        txt = add(t, "text")
        for j, part in enumerate([cue["show"], cue["hide"]]):
            if not part:
                continue
            ref = f"ts{i}_{j}"
            add(txt, "text-style", ref=ref).text = part
            add(
                add(t, "text-style-def", id=ref),
                "text-style",
                font="Helvetica Neue",
                fontFace="Bold",
                fontSize=str(size),
                fontColor="1 1 1 " + str(1 - j),
                alignment="center",
                shadowColor="0 0 0 0" if j else "0 0 0 0.65",
                shadowOffset="5 315",
                shadowBlurRadius="6",
            )
        add(t, "adjust-transform", position="0 0")
    return b'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n' + ET.tostring(
        root, encoding="utf-8"
    )
