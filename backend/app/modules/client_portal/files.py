"""Uploads of the customer portal: signed proformas, order documents, ticket attachments, avatars.

Same rules as modules/logistics/files.py: random on-disk name, original name kept in the DB, allow-list
of types (extension AND magic bytes), size limit, always served as an attachment with nosniff.
"""
import os
import re
import uuid

from flask import current_app, send_file
from werkzeug.datastructures import FileStorage
from werkzeug.exceptions import BadRequest, RequestEntityTooLarge

from app.utils.exceptions import NotFoundError

DOCS = {".pdf"}
IMAGES = {".png", ".jpg", ".jpeg", ".webp"}
TICKET_TYPES = DOCS | IMAGES | {".docx", ".xlsx"}
_MAGIC = {
    ".pdf": (b"%PDF",), ".png": (b"\x89PNG",), ".jpg": (b"\xff\xd8\xff",), ".jpeg": (b"\xff\xd8\xff",),
    ".webp": (b"RIFF",), ".docx": (b"PK\x03\x04",), ".xlsx": (b"PK\x03\x04",),
}


def clean_name(raw: str) -> str:
    name = (raw or "").replace("\\", "/").rsplit("/", 1)[-1]
    return re.sub(r"[\x00-\x1f\x7f]", "", name).strip()[:255]


def _dir() -> str:
    path = os.path.join(current_app.config["UPLOAD_DIR"], "portal")
    os.makedirs(path, exist_ok=True)
    return path


def save_upload(file: FileStorage | None, allowed: set[str], max_mb: int | None = None) -> tuple[str, str, int]:
    """Validate and store one upload. Returns (stored_name, original_name, size)."""
    if file is None or not file.filename:
        raise BadRequest("No file was sent. Use the form field named 'file'.")
    name = clean_name(file.filename)
    ext = os.path.splitext(name)[1].lower()
    if not name or ext not in allowed:
        raise BadRequest("This file type is not allowed. Allowed types: " + ", ".join(sorted(e[1:] for e in allowed)) + ".")
    limit = int(max_mb or current_app.config.get("MAX_UPLOAD_MB", 10)) * 1024 * 1024
    data = file.stream.read(limit + 1)
    if len(data) > limit:
        raise RequestEntityTooLarge(f"File is too large (max {limit // (1024 * 1024)} MB).")
    if not data:
        raise BadRequest("The file is empty.")
    if not any(data.startswith(m) for m in _MAGIC.get(ext, ())):
        raise BadRequest("The file content does not match its extension.")
    stored = f"{uuid.uuid4()}{ext}"
    with open(os.path.join(_dir(), stored), "wb") as fh:
        fh.write(data)
    return stored, name, len(data)


def delete_stored(stored_name: str | None) -> None:
    if not stored_name:
        return
    try:
        os.remove(os.path.join(_dir(), os.path.basename(stored_name)))
    except OSError:
        pass


def send_stored(stored_name: str, download_name: str):
    path = os.path.join(_dir(), os.path.basename(stored_name))
    if not os.path.isfile(path):
        raise NotFoundError("The file is no longer available on the server.")
    response = send_file(path, as_attachment=True, download_name=download_name)
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def send_image(stored_name: str):
    """Avatar: inline image, but only the image types above, with nosniff."""
    path = os.path.join(_dir(), os.path.basename(stored_name))
    if not os.path.isfile(path) or os.path.splitext(path)[1].lower() not in IMAGES:
        raise NotFoundError("Image not found.")
    response = send_file(path)
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response
