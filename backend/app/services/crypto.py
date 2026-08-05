"""At-rest encryption for sensitive columns — a linked GitHub access token
is a live credential, not a one-way hash like the password column, so a
plain column would hand it to anyone with DB read access.

Uses Fernet (AES-128-CBC + HMAC) from the `cryptography` package. Raises if
ENCRYPTION_KEY isn't set — callers must treat that as "this deployment
can't store tokens," never fall back to storing plaintext.
"""

from cryptography.fernet import Fernet

from app.config import get_settings


def _fernet() -> Fernet:
    settings = get_settings()
    if not settings.encryption_key:
        raise RuntimeError("ENCRYPTION_KEY is not configured on this deployment")
    return Fernet(settings.encryption_key.encode())


def encrypt(plaintext: str) -> str:
    return _fernet().encrypt(plaintext.encode()).decode()


def decrypt(ciphertext: str) -> str:
    return _fernet().decrypt(ciphertext.encode()).decode()
