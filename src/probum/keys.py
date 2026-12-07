"""Ed25519 signing keys kept on the issuer's own machine."""

from __future__ import annotations

import base64
import hashlib
import os
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from . import ENV_PASSPHRASE


def b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def unb64u(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)


def key_id(public_raw: bytes) -> str:
    """Short, quotable fingerprint of a public key: 'ed25519:' + 16 bytes of its SHA-256, in hex."""
    return "ed25519:" + hashlib.sha256(public_raw).hexdigest()[:32]


def normalize_key_id(text: str) -> str:
    text = text.strip().lower()
    return text if text.startswith("ed25519:") else "ed25519:" + text


class SigningKey:
    def __init__(self, private: Ed25519PrivateKey):
        self._private = private
        self.public_raw = private.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )

    @classmethod
    def generate(cls) -> "SigningKey":
        return cls(Ed25519PrivateKey.generate())

    @property
    def public_b64(self) -> str:
        return b64u(self.public_raw)

    @property
    def key_id(self) -> str:
        return key_id(self.public_raw)

    def sign(self, message: bytes) -> str:
        return b64u(self._private.sign(message))

    def save(self, path: Path) -> None:
        passphrase = os.environ.get(ENV_PASSPHRASE)
        encryption = (
            serialization.BestAvailableEncryption(passphrase.encode("utf-8"))
            if passphrase
            else serialization.NoEncryption()
        )
        pem = self._private.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, encryption
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(pem)

    @classmethod
    def load(cls, path: Path) -> "SigningKey":
        passphrase = os.environ.get(ENV_PASSPHRASE)
        data = Path(path).read_bytes()
        try:
            private = serialization.load_pem_private_key(
                data, password=passphrase.encode("utf-8") if passphrase else None
            )
        except TypeError as exc:
            raise ValueError(f"cannot open {path}: set {ENV_PASSPHRASE} ({exc})") from None
        if not isinstance(private, Ed25519PrivateKey):
            raise ValueError(f"{path} is not an Ed25519 key")
        return cls(private)


def verify_signature(public_b64: str, message: bytes, signature_b64: str) -> bool:
    try:
        Ed25519PublicKey.from_public_bytes(unb64u(public_b64)).verify(unb64u(signature_b64), message)
        return True
    except (InvalidSignature, ValueError):
        return False
