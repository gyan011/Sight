"""Parse one finalized English utterance into a restricted desktop action."""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Command:
    kind: str
    value: str


def parse(text):
    if not text:
        return None
    text = " ".join(text.split())
    text = re.sub(r"^please ", "", text, flags=re.I)
    if text.lower().startswith("type "):
        value = text[5:]
        if value.isprintable() and len(value) <= 120:
            return Command("type", value)
        return None
    text = text.casefold().rstrip(".!?")
    # Never dispatch the first half of a correction.
    text = re.split(r"(?:,? (?:actually|instead|wait|no|cancel),? )", text)[-1]
    match = re.fullmatch(r"(double click|click)(?: on)? (?:the )?(.+)", text)
    if match:
        value = match[2]
        if re.search(r"\b(cancel|wait|then|click)\b", value):
            return None
        return Command(match[1], value)
    if text in ("scroll up", "scroll down"):
        return Command("scroll", text.split()[1])
    if text in ("press tab", "press space", "press backspace"):
        return Command("press", text.split()[1])
    return None
