"""Private temporary copies made by an explicit Finder drop or clipboard paste."""

from pathlib import Path
import io
import os
import re
import time
import shutil

from fastapi import HTTPException
from PIL import Image, ImageOps, UnidentifiedImageError
from media import IMAGES, VIDEOS, AUDIO, NOTES
from documents import DOCUMENTS
from models import RUNTIME

LIMIT = 1024**3
TYPES = IMAGES | VIDEOS | AUDIO | NOTES | DOCUMENTS
STAGE = RUNTIME / "intake"
ID = re.compile(r"[0-9a-f]{32}")


def extension(name):
    filename = Path(name or "").name
    if re.search(r"(?:^\.|credentials|password|api[_-]?key|token|secret|auth\.json)", filename, re.I):
        raise HTTPException(400, "Sensitive files cannot be imported.")
    ext = Path(filename).suffix.lower()
    if ext not in TYPES:
        raise HTTPException(400, "Unsupported file. Try an image, audio, video, document or text file.")
    return ext


def staged(token):
    if not isinstance(token, str) or not ID.fullmatch(token):
        raise HTTPException(400, "Invalid attachment ID.")
    d = STAGE / token
    if STAGE.is_symlink() or d.is_symlink() or not d.is_dir():
        raise HTTPException(404, "Temporary attachment unavailable. Paste or drop it again.")
    paths = list(d.glob("file.*"))
    if len(paths) != 1 or paths[0].is_symlink() or not paths[0].is_file():
        raise HTTPException(404, "Attachment has expired. Paste or drop it again.")
    extension(paths[0].name)
    return paths[0]


def discard(token):
    if isinstance(token, str) and ID.fullmatch(token) and not STAGE.is_symlink():
        d = STAGE / token
        if not d.is_symlink():
            shutil.rmtree(d, ignore_errors=True)


def expire():
    if not STAGE.is_dir() or STAGE.is_symlink():
        return
    now = time.time()
    for d in STAGE.iterdir():
        try:
            if now - d.lstat().st_mtime > 86400:
                discard(d.name)
        except OSError:
            continue


def link(src, dest):
    if src.is_symlink() or not src.is_file() or src.stat().st_size > LIMIT:
        raise HTTPException(400, "Attachment is unavailable or too large.")
    os.link(src, dest, follow_symlinks=False)


def thumbnail(token):
    src = staged(token)
    if src.suffix.lower() not in IMAGES:
        raise HTTPException(400, "Image required.")
    try:
        with Image.open(src) as img:
            if img.width * img.height > 38000000:
                raise ValueError()
            img.thumbnail((480, 480))
            tmp = io.BytesIO()
            ImageOps.exif_transpose(img).convert("RGBA").save(tmp, format="PNG")
            return tmp.getvalue()
    except (ValueError, UnidentifiedImageError, Image.DecompressionBombError, OSError):
        raise HTTPException(400, "Unable to preview this image.")
