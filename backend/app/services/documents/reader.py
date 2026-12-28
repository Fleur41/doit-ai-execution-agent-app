"""Takes the text out of a document: PDF, Word, or plain text. The file itself is read once and not kept."""

import io
import logging
import re
import zipfile
from time import monotonic
from xml.etree import ElementTree

from pypdf import PdfReader

from app.core.errors import AppError

log = logging.getLogger("doit.documents")

MAX_BYTES = 20 * 1024 * 1024
MAX_UNPACKED = 30 * 1024 * 1024  # a small Word file can unpack to a huge one
MAX_TEXT = 200_000
PATIENCE = 25  # seconds
WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
DAMAGED = "That document could not be opened. It may be damaged or protected with a password."


def read_document(data: bytes) -> str:
    if len(data) > MAX_BYTES:
        raise AppError("That document is too large. The limit is 20 MB.", code="document_too_large")
    if b"%PDF-" in data[:1024]:
        text = _pdf(data)
        nothing = "I found no text in that PDF. If it is a scan, take a photo of the page instead."
    elif data.startswith(b"PK"):
        text, nothing = _word(data), "There is no text in that document."
    else:
        text, nothing = _plain(data), "There is no text in that document."
    text = _tidy(text)
    if sum(c.isalnum() for c in text[:5000]) < 10:
        raise AppError(nothing, code="no_text")
    return text


def _pdf(data: bytes) -> str:
    end, pages, length = monotonic() + PATIENCE, [], 0
    try:
        for page in PdfReader(io.BytesIO(data)).pages:
            pages.append(page.extract_text())
            length += len(pages[-1])
            if length > MAX_TEXT or monotonic() > end:
                break
    except Exception as exc:  # pypdf raises many kinds of errors for files that are not quite right
        log.info("pdf not read: %s", type(exc).__name__)
        if not pages:
            raise AppError(DAMAGED, code="bad_document") from exc
    return "\n\n".join(pages)


def _word(data: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive, archive.open("word/document.xml") as file:
            xml = file.read(MAX_UNPACKED + 1)
        if len(xml) > MAX_UNPACKED:
            raise AppError("That document is too large.", code="document_too_large")
        if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:  # Word never writes these, and they can blow up in memory
            raise AppError(DAMAGED, code="bad_document")
        root = ElementTree.fromstring(xml)
    except (KeyError, zipfile.BadZipFile, ElementTree.ParseError, RuntimeError, NotImplementedError, OSError) as exc:
        raise AppError("Choose a PDF, a Word document (.docx) or a text file.", code="bad_document") from exc
    lines = []
    for paragraph in root.iter(f"{WORD}p"):
        parts = {f"{WORD}t": lambda e: e.text or "", f"{WORD}tab": lambda e: " ", f"{WORD}br": lambda e: "\n"}
        lines.append("".join(parts[e.tag](e) for e in paragraph.iter() if e.tag in parts))
    return "\n".join(lines)


def _plain(data: bytes) -> str:
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", "replace")
    if b"\0" in data[:4096]:
        raise AppError("Choose a PDF, a Word document (.docx) or a text file.", code="bad_document")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace")


def _tidy(text: str) -> str:
    text = text.replace("\0", "").encode("utf-8", "ignore").decode()  # a PDF can hold halves of characters
    lines = (re.sub(r"[ \t\u00a0]+", " ", line).strip() for line in text[: MAX_TEXT * 2].splitlines())
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()[:MAX_TEXT]


def passages(text: str, words: str, limit: int = 7000) -> str:
    """The parts of a long text that have the most of these words, in their order."""
    pieces: list[str] = []
    for line in text.splitlines():
        if pieces and len(pieces[-1]) + len(line) < 700:
            pieces[-1] += f"\n{line}"
        else:
            pieces += [line[i : i + 1500] for i in range(0, len(line), 1500)]
    wanted = {w.lower() for w in re.findall(r"\w+", words) if len(w) > 2 or w.isdigit()}
    score = {i: sum(w in piece.lower() for w in wanted) for i, piece in enumerate(pieces)}
    best, length = [], 0
    for i in sorted(score, key=lambda i: (-score[i], i)):
        if not score[i] or length + len(pieces[i]) > limit:
            break
        best.append(i)
        length += len(pieces[i])
    return "\n…\n".join(pieces[i] for i in sorted(best))
