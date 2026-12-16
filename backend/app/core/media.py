"""Photo storage (candidates and university officers).

Uploads are never stored as received: they are decoded with Pillow, size-capped
and re-encoded to WebP. That strips EXIF (which can contain GPS location) and
neutralises polyglot or malformed files. Filenames are random.
"""

import io
import secrets
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import get_settings
from app.core.errors import AppError

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_DIMENSION = 800
# Refuse "decompression bombs": tiny files that expand to huge bitmaps.
Image.MAX_IMAGE_PIXELS = 25_000_000

MEDIA_URL_PREFIX = "/media"


def _root() -> Path:
    return get_settings().media_root


def media_url(relative_path: str | None) -> str | None:
    return f"{MEDIA_URL_PREFIX}/{relative_path}" if relative_path else None


def save_candidate_photo(data: bytes) -> str:
    return save_photo(data, "candidates")


def save_photo(data: bytes, folder: str) -> str:
    if len(data) > get_settings().max_photo_bytes:
        raise AppError(413, "PHOTO_TOO_LARGE", "Photos must be 2 MB or smaller.")
    try:
        with Image.open(io.BytesIO(data)) as probe:
            if probe.format not in ALLOWED_FORMATS:
                raise AppError(422, "UNSUPPORTED_IMAGE", "Upload a JPEG, PNG or WebP photo.")
            probe.verify()
        with Image.open(io.BytesIO(data)) as image:
            clean = ImageOps.exif_transpose(image).convert("RGB")
            clean.thumbnail((MAX_DIMENSION, MAX_DIMENSION))
            buffer = io.BytesIO()
            clean.save(buffer, format="WEBP", quality=82, method=4)
    except AppError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError) as exc:
        raise AppError(422, "UNSUPPORTED_IMAGE", "This file is not a valid image.") from exc

    relative = f"{folder}/{secrets.token_hex(16)}.webp"
    target = _root() / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(buffer.getvalue())
    return relative


def delete_media(relative_path: str | None) -> None:
    if not relative_path:
        return
    root = _root().resolve()
    target = (root / relative_path).resolve()
    # Only ever delete inside the media root.
    if root in target.parents:
        target.unlink(missing_ok=True)
