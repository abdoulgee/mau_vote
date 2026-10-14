"""Authenticated encryption for small secrets stored in the database."""

import base64
import hashlib
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import get_settings


def _key() -> bytes:
    s = get_settings()
    material = s.data_encryption_key or f"dev-derived:{s.csrf_secret}"
    return hashlib.sha256(material.encode()).digest()


def encrypt(plaintext: str, *, context: str) -> bytes:
    """AES-256-GCM; `context` (e.g. the user id) is bound as associated data,
    so a ciphertext copied onto another row will not decrypt."""
    nonce = os.urandom(12)
    return nonce + AESGCM(_key()).encrypt(nonce, plaintext.encode(), context.encode())


def decrypt(blob: bytes, *, context: str) -> str:
    return AESGCM(_key()).decrypt(blob[:12], blob[12:], context.encode()).decode()


def b32(data: bytes) -> str:
    return base64.b32encode(data).decode().rstrip("=")
