"""Conservative text cleanup shared by document parsers."""

import re
import unicodedata


def comparison_key(text: str) -> str:
    """Compare canonical skill names without losing distinctions like C++/C#."""
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def clean_text(text: str) -> str:
    """Normalize typography and spacing while retaining lines and skill syntax."""
    if not isinstance(text, str):
        raise TypeError("document text must be a string")
    text = unicodedata.normalize("NFKC", text).replace("\x00", "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [" ".join(line.split()) for line in text.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
