"""Split text into overlapping, searchable chunks.

Example: a 10-page admissions PDF becomes ~30 chunks of ~1000 characters. Each chunk
shares ~150 characters with the previous one so sentences cut at a boundary are not lost.
"""

import re
from dataclasses import dataclass

from app.services.extraction import Section

SEPARATORS = ["\n\n", "\n", ". ", "? ", "! ", "; ", ", ", " "]


@dataclass
class Chunk:
    text: str
    page_number: int | None


def normalize_text(text: str) -> str:
    text = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t\f\v]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _split(text: str, size: int, separators: list[str]) -> list[str]:
    if len(text) <= size:
        return [text]
    for i, sep in enumerate(separators):
        if sep in text:
            parts = text.split(sep)
            out: list[str] = []
            for j, part in enumerate(parts):
                piece = part + (sep if j < len(parts) - 1 else "")
                if not piece.strip():
                    continue
                if len(piece) > size:
                    out.extend(_split(piece, size, separators[i + 1:]))
                else:
                    out.append(piece)
            return out
    return [text[k:k + size] for k in range(0, len(text), size)]


def chunk_text(text: str, size: int, overlap: int) -> list[str]:
    pieces = _split(text, size, SEPARATORS)
    chunks: list[str] = []
    current: list[str] = []
    length = 0
    for piece in pieces:
        if current and length + len(piece) > size:
            chunks.append("".join(current).strip())
            keep: list[str] = []
            keep_len = 0
            for prev in reversed(current):
                if keep_len + len(prev) > overlap:
                    break
                keep.insert(0, prev)
                keep_len += len(prev)
            if keep_len + len(piece) > size:
                keep, keep_len = [], 0
            current, length = keep, keep_len
        current.append(piece)
        length += len(piece)
    if current:
        chunks.append("".join(current).strip())
    return [c for c in chunks if c]


def chunk_sections(sections: list[Section], size: int, overlap: int) -> list[Chunk]:
    """Chunks never cross PDF page boundaries, so each chunk can cite its page."""
    result: list[Chunk] = []
    for section in sections:
        text = normalize_text(section.text)
        if not text:
            continue
        result.extend(Chunk(c, section.page_number) for c in chunk_text(text, size, overlap))
    return result
