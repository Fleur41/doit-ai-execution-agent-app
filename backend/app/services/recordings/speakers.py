"""Who speaks in a transcript, and giving them their real name."""

import re
from textwrap import shorten
from typing import NamedTuple

LABEL = re.compile(r"([^:\n]{1,100}): (.*)")
NUMBERED = re.compile(r"Speaker \d+")


class Speaker(NamedTuple):
    name: str
    said: str  # their longest line, to recognise them by


def speakers(transcript: str) -> list[Speaker]:
    lines = transcript.strip().split("\n")
    found = [LABEL.fullmatch(line) for line in lines]
    # A text without speakers can have a colon too. A very long one is cut, so its last line may have lost its colon.
    labelled = len(lines) > 1 and all(found[:-1])
    longest: dict[str, str] = {}
    for m in found:
        if m and (labelled or NUMBERED.fullmatch(m[1])):
            longest[m[1]] = max(longest.get(m[1], ""), m[2], key=len)
    return [Speaker(name, shorten(said, 160, placeholder="…")) for name, said in longest.items()]


def rename(transcript: str, old: str, new: str) -> str:
    """What people say about each other stays as it was said: only the start of a line tells who is speaking."""
    return re.sub(rf"(?m)^{re.escape(old)}(?=: )", lambda _: new, transcript)


def rename_everywhere(minutes: str, old: str, new: str) -> str:
    return re.sub(rf"(?<!\w){re.escape(old)}(?!\w)", lambda _: new, minutes)
