"""Bounded, read-only text extraction. Never run macros or request linked content."""

from pathlib import Path
import re
import zipfile

DOCUMENTS = {".pdf", ".docx", ".pptx", ".xlsx"}
MAX_TEXT = 32000
MAX_BYTES = 32 * 1024**2
MAX_XML = 24 * 1024**2


class DocumentError(ValueError):
    pass


def document_text(path: Path):
    if path.stat().st_size > MAX_BYTES:
        raise DocumentError("Documents must be under 32 MB.")
    try:
        blocks = pdf_pages(path) if path.suffix.lower() == ".pdf" else office_parts(path)
        body = ""
        for text in blocks:
            if not text.strip():
                continue
            body += text.strip() + "\n"
            if len(body) > MAX_TEXT:
                body = body[:MAX_TEXT] + "\n[Text truncated]"
                break
    except DocumentError:
        raise
    except Exception as exc:
        raise DocumentError(
            "Cannot read this document. Check the file format or remove its password."
        ) from exc
    if not body.strip():
        raise DocumentError("No readable text. For a scanned page, attach its screenshot as an image.")
    return body.strip()


def pdf_pages(path):
    from pypdf import PdfReader

    reader = PdfReader(path)
    if reader.is_encrypted and not reader.decrypt(""):
        raise DocumentError("Unlock this PDF before importing it.")
    for index, page in enumerate(reader.pages):
        if index >= 100:
            yield "[Pages after page 100 omitted]"
            break
        text = page.extract_text() or ""
        if text.strip():
            yield f"[Page {index + 1}]\n{text}"


def office_parts(path):
    from defusedxml import ElementTree

    def tag(node):
        return node.tag.rsplit("}", 1)[-1]

    def strings(node):
        return "".join(n.text or "" for n in node.iter() if tag(n) == "t")

    with zipfile.ZipFile(path) as z:
        if len(z.infolist()) > 2500:
            raise DocumentError("Too many parts in the document.")
        remaining = MAX_XML

        def parse(name):
            nonlocal remaining
            info = z.getinfo(name)
            if info.file_size > remaining:
                raise DocumentError("This document expands beyond the local preview limit.")
            remaining -= info.file_size
            return ElementTree.fromstring(z.read(info))

        suffix = path.suffix.lower()
        if suffix == ".docx":
            for node in parse("word/document.xml").iter():
                if tag(node) == "p":
                    yield strings(node)
            return

        def ordered(pattern):
            matches = [(int(m[1]), n) for n in z.namelist() if (m := re.fullmatch(pattern, n))]
            return [name for _, name in sorted(matches)]

        if suffix == ".pptx":
            for i, name in enumerate(ordered(r"ppt/slides/slide(\d+)\.xml"), 1):
                words = [strings(n) for n in parse(name).iter() if tag(n) == "p"]
                if any(words):
                    yield f"[Slide {i}]\n" + "\n".join(words)
            return
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            shared = [strings(node) for node in parse("xl/sharedStrings.xml") if tag(node) == "si"]
        for i, name in enumerate(ordered(r"xl/worksheets/sheet(\d+)\.xml"), 1):
            first = True
            for row in parse(name).iter():
                if tag(row) != "row":
                    continue
                cells = []
                for cell in row:
                    if tag(cell) != "c":
                        continue
                    v = next((n.text or "" for n in cell if tag(n) == "v"), "")
                    if cell.get("t") == "s" and v.isdigit() and int(v) < len(shared):
                        v = shared[int(v)]
                    if cell.get("t") == "inlineStr":
                        v = strings(cell)
                    if v:
                        cells.append((cell.get("r") or "") + "=" + v)
                if cells:
                    if first:
                        yield f"[Sheet {i}]"
                        first = False
                    yield "\t".join(cells)
