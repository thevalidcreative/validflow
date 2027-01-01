"""Read searchable text from a file, entirely on this computer and with hard limits."""

import logging
import re
import zipfile
from pathlib import Path

log = logging.getLogger(__name__)

MAX_TEXT = 1_000_000
MAX_PARSED_FILE = 50_000_000
MAX_PDF_PAGES = 50
_OFFICE = {
    "docx": re.compile(r"word/(document|header\d*|footer\d*)\.xml"),
    "xlsx": re.compile(r"xl/(sharedStrings|worksheets/sheet\d+)\.xml"),
    "pptx": re.compile(r"ppt/slides/slide\d+\.xml"),
    "odt": re.compile(r"content\.xml"),
    "ods": re.compile(r"content\.xml"),
    "odp": re.compile(r"content\.xml"),
}
_BLOCK_END = re.compile(r"</(?:w:p|a:p|si|row|text:p)>")
_TAG = re.compile(r"<[^>]+>")


def _pdf(path: Path) -> str:
    from pypdf import PdfReader

    reader = PdfReader(path)
    if reader.is_encrypted and not reader.decrypt(""):
        return ""
    parts: list[str] = []
    size = 0
    for page in reader.pages[:MAX_PDF_PAGES]:
        text = page.extract_text() or ""
        parts.append(text)
        size += len(text)
        if size >= MAX_TEXT:
            break
    return "\n".join(parts)[:MAX_TEXT]


def _office(path: Path, members: re.Pattern[str]) -> str:
    import html

    parts: list[str] = []
    left = MAX_TEXT * 4  # markup is mostly tags
    with zipfile.ZipFile(path) as archive:
        for name in archive.namelist():
            if left <= 0:
                break
            if members.fullmatch(name):
                with archive.open(name) as member:
                    raw = member.read(left)  # capped, so a zip bomb can't fill memory
                left -= len(raw)
                xml = _BLOCK_END.sub("\n", raw.decode("utf-8", "ignore"))
                parts.append(html.unescape(_TAG.sub("", xml)))
    return "\n".join(parts)[:MAX_TEXT]


def extract_text(path: Path) -> str:
    """Text of the file, or an empty string when there is none we can read."""
    ext = path.suffix.lower().lstrip(".")
    try:
        if ext == "pdf" or ext in _OFFICE:
            if path.stat().st_size > MAX_PARSED_FILE:
                return ""
            return _pdf(path) if ext == "pdf" else _office(path, _OFFICE[ext])
        with open(path, "rb") as f:
            raw = f.read(MAX_TEXT)
        if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            return raw.decode("utf-16", "ignore")
        return raw.decode("utf-8", "ignore")
    except Exception as e:  # a damaged document must not stop the queue
        log.info("No text from %s: %s", path, e)
        return ""
