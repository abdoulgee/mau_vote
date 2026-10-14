import hashlib
import hmac
import secrets
from functools import lru_cache
from uuid import UUID

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import get_settings
from app.core.errors import AppError

# ---------------------------------------------------------------------------
# Passwords (human-chosen secrets) — Argon2id
# ---------------------------------------------------------------------------


@lru_cache
def _hasher() -> PasswordHasher:
    s = get_settings()
    return PasswordHasher(
        time_cost=s.argon2_time_cost,
        memory_cost=s.argon2_memory_kib,
        parallelism=s.argon2_parallelism,
    )


@lru_cache
def _dummy_hash() -> str:
    # Verified against when the username does not exist, so a login attempt
    # costs the same time whether or not the account is real.
    return _hasher().hash(secrets.token_urlsafe(16))


def hash_password(password: str) -> str:
    return _hasher().hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    try:
        return _hasher().verify(password_hash or _dummy_hash(), password) and bool(password_hash)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    return _hasher().check_needs_rehash(password_hash)


MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128

# A short list of the most common choices. Length >= 12 already removes most of
# the classic lists; this catches the predictable long ones.
_COMMON_PASSWORDS = frozenset(
    {
        "password1234",
        "password12345",
        "password123456",
        "123456789012",
        "1234567890123",
        "qwertyuiop12",
        "qwerty123456",
        "iloveyou1234",
        "administrator",
        "admin1234567",
        "welcome12345",
        "changeme1234",
        "letmein12345",
        "passw0rd1234",
        "p@ssw0rd1234",
        "abcdefghijkl",
        "111111111111",
        "000000000000",
        "aaaaaaaaaaaa",
        "football1234",
        "monkey123456",
        "dragon123456",
        "sunshine1234",
        "princess1234",
        "trustno11234",
        "election2026",
        "election2025",
        "election2027",
        "mauvote12345",
        "naits1234567",
    }
)


def validate_new_password(password: str, *, username: str) -> None:
    problems = []
    if len(password) < MIN_PASSWORD_LENGTH:
        problems.append(f"Use at least {MIN_PASSWORD_LENGTH} characters.")
    if len(password) > MAX_PASSWORD_LENGTH:
        problems.append(f"Use at most {MAX_PASSWORD_LENGTH} characters.")
    lowered = password.lower()
    if username and username.lower() in lowered:
        problems.append("Do not include the username.")
    if lowered in _COMMON_PASSWORDS or len(set(password)) < 4:
        problems.append("This password is too easy to guess.")
    if problems:
        raise AppError(422, "PASSWORD_POLICY", " ".join(problems), {"problems": problems})


# ---------------------------------------------------------------------------
# High-entropy tokens (session cookies, reset links)
#
# These are 256-bit random values, so a fast hash is enough: there is nothing
# to brute-force. Only the SHA-256 digest is stored; a database leak does not
# reveal usable tokens.
# ---------------------------------------------------------------------------


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


# ---------------------------------------------------------------------------
# CSRF (double-submit, bound to the session)
# ---------------------------------------------------------------------------


def csrf_token_for(session_id: UUID) -> str:
    key = get_settings().csrf_secret.encode()
    return hmac.new(key, f"csrf:{session_id}".encode(), hashlib.sha256).hexdigest()


def csrf_token_valid(session_id: UUID, presented: str | None) -> bool:
    if not presented:
        return False
    return hmac.compare_digest(csrf_token_for(session_id), presented)


# ---------------------------------------------------------------------------
# Voting codes (D1)
#
# 12 random Crockford-base32 characters = 60 bits, shown once at registration.
# High entropy plus per-matric rate limits make brute force infeasible, so a
# keyed HMAC is enough; Argon2 here would cost ~64 MiB per check-in at peak.
# ---------------------------------------------------------------------------

_CODE_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_CODE_LOOKALIKES = str.maketrans({"O": "0", "I": "1", "L": "1"})


def new_voting_code() -> str:
    raw = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(12))
    return f"{raw[:4]}-{raw[4:8]}-{raw[8:]}"


def normalize_voting_code(code: str) -> str:
    cleaned = "".join(ch for ch in code.upper() if ch.isalnum())
    return cleaned.translate(_CODE_LOOKALIKES)


def _pepper() -> bytes:
    s = get_settings()
    if s.voting_code_pepper:
        return s.voting_code_pepper.encode()
    return hmac.new(s.csrf_secret.encode(), b"voting-code-pepper", hashlib.sha256).digest()


def voting_code_hmac(election_id: UUID, code: str) -> bytes:
    message = f"{election_id}:{normalize_voting_code(code)}".encode()
    return hmac.new(_pepper(), message, hashlib.sha256).digest()


def voting_code_matches(election_id: UUID, code: str, stored: bytes | None) -> bool:
    if stored is None:
        return False
    return hmac.compare_digest(voting_code_hmac(election_id, code), stored)
