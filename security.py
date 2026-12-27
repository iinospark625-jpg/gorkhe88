"""Security helpers for password hashing and safe file uploads."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status

from .config import MAX_UPLOAD_BYTES

# scrypt parameters (memory-hard, stdlib, no external C-extension issues)
_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32


def hash_password(password: str) -> str:
    """Return a salted scrypt hash string suitable for SQLite storage."""
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Constant-time verification of a password against a stored scrypt hash."""
    try:
        scheme, n_str, r_str, p_str, salt_hex, expected_hex = stored_hash.split("$")
        if scheme != "scrypt":
            return False
        derived = hashlib.scrypt(
            password.encode("utf-8"),
            salt=bytes.fromhex(salt_hex),
            n=int(n_str),
            r=int(r_str),
            p=int(p_str),
            dklen=len(bytes.fromhex(expected_hex)),
        )
        return hmac.compare_digest(derived.hex(), expected_hex)
    except (ValueError, TypeError):
        return False


def _matches_magic_bytes(ext: str, header: bytes) -> bool:
    """Basic file signature check to reject disguised executables or mismatched types."""
    if ext == ".png":
        return header.startswith(b"\x89PNG\r\n\x1a\n")
    if ext in {".jpg", ".jpeg"}:
        return header.startswith(b"\xff\xd8\xff")
    if ext == ".gif":
        return header.startswith((b"GIF87a", b"GIF89a"))
    if ext == ".webp":
        return len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP"
    if ext == ".pdf":
        return header.startswith(b"%PDF-")
    if ext == ".txt":
        return b"\x00" not in header
    return False


async def save_validated_upload(
    upload: UploadFile,
    target_dir: Path,
    allowed_extensions: set[str],
    max_bytes: int = MAX_UPLOAD_BYTES,
) -> tuple[str, str, int]:
    """Validate extension, size, and signature, then store under a random UUID name.

    Returns (stored_filename, original_filename, size_bytes).
    """
    original_name = Path(upload.filename or "upload").name.strip() or "upload"
    ext = Path(original_name).suffix.lower()

    if ext not in allowed_extensions:
        allowed_list = ", ".join(sorted(allowed_extensions))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{ext or 'none'}'. Allowed: {allowed_list}",
        )

    chunks: list[bytes] = []
    total_size = 0
    chunk_size = 64 * 1024

    while True:
        chunk = await upload.read(chunk_size)
        if not chunk:
            break
        total_size += len(chunk)
        if total_size > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="File exceeds the 5MB limit.",
            )
        chunks.append(chunk)

    if total_size == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    data = b"".join(chunks)
    if not _matches_magic_bytes(ext, data[:32]):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File content does not match the '{ext}' format.",
        )

    target_dir.mkdir(parents=True, exist_ok=True)
    stored_filename = f"{uuid.uuid4().hex}{ext}"
    destination = (target_dir / stored_filename).resolve()
    if not destination.is_relative_to(target_dir.resolve()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid upload destination.",
        )

    destination.write_bytes(data)
    return stored_filename, original_name, total_size


def resolve_safe_path(base_dir: Path, filename: str) -> Path:
    """Resolve a filename strictly inside base_dir, preventing path traversal."""
    clean_name = Path(filename).name
    if not clean_name or clean_name != filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid filename.")
    resolved = (base_dir / clean_name).resolve()
    if not resolved.is_relative_to(base_dir.resolve()) or not resolved.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found.")
    return resolved
