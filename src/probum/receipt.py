"""Building, signing and checking a single receipt (format: docs/format.md)."""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

from . import FORMAT
from ._canon import canonical_bytes, sha256_hex
from .keys import SigningKey, key_id, unb64u, verify_signature

SALT_BYTES = 32


def digest(content: bytes, salt: Optional[bytes] = None) -> str:
    """Commitment to content: sha256(content), or sha256(salt || content) when salted."""
    h = hashlib.sha256()
    if salt is not None:
        h.update(salt)
    h.update(content)
    return h.hexdigest()


def new_salt() -> bytes:
    return secrets.token_bytes(SALT_BYTES)


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


def receipt_id(receipt: Dict[str, Any]) -> str:
    return sha256_hex(canonical_bytes(receipt))


def signing_payload(receipt: Dict[str, Any]) -> bytes:
    body = {k: v for k, v in receipt.items() if k != "sig"}
    return canonical_bytes(body)


@dataclass
class Openings:
    """Salts that open salted commitments. Kept with the original files, never inside the receipt."""

    prompt: Optional[str] = None
    output: Optional[str] = None
    documents: List[Optional[str]] = field(default_factory=list)
    policy: Optional[str] = None

    def to_json(self) -> Dict[str, Any]:
        return {"prompt": self.prompt, "output": self.output, "documents": self.documents, "policy": self.policy}

    @classmethod
    def from_json(cls, data: Dict[str, Any]) -> "Openings":
        return cls(
            prompt=data.get("prompt"),
            output=data.get("output"),
            documents=list(data.get("documents") or []),
            policy=data.get("policy"),
        )

    def is_empty(self) -> bool:
        return not (self.prompt or self.output or self.policy or any(self.documents))


def _commit(content: bytes, salted: bool) -> Tuple[Dict[str, Any], Optional[str]]:
    if salted:
        salt = new_salt()
        return {"sha256": digest(content, salt), "salted": True}, salt.hex()
    return {"sha256": digest(content)}, None


def build_receipt(
    *,
    key: SigningKey,
    seq: int,
    prev: Optional[str],
    model: Dict[str, Optional[str]],
    prompt: bytes,
    output: bytes,
    documents: Sequence[Tuple[Optional[str], bytes]] = (),
    approved_by: Optional[str] = None,
    policy_id: Optional[str] = None,
    policy_text: Optional[bytes] = None,
    salted: bool = False,
    issued_at: Optional[str] = None,
) -> Tuple[Dict[str, Any], Openings]:
    """Return a signed receipt and the salts needed to open it (empty unless salted)."""
    openings = Openings()
    prompt_c, openings.prompt = _commit(prompt, salted)
    output_c, openings.output = _commit(output, salted)
    docs: List[Dict[str, Any]] = []
    for label, content in documents:
        commit, salt = _commit(content, salted)
        if label:
            commit = {"label": label, **commit}
        docs.append(commit)
        openings.documents.append(salt)
    policy: Optional[Dict[str, Any]] = None
    if policy_id or policy_text is not None:
        policy = {"id": policy_id}
        if policy_text is not None:
            commit, openings.policy = _commit(policy_text, salted)
            policy.update(commit)

    receipt: Dict[str, Any] = {
        "format": FORMAT,
        "seq": seq,
        "prev": prev,
        "issued_at": issued_at or utc_now(),
        "model": {
            "provider": model.get("provider"),
            "name": model.get("name"),
            "version": model.get("version"),
        },
        "prompt": prompt_c,
        "documents": docs,
        "output": output_c,
        "approved_by": approved_by,
        "policy": policy,
        "signer": {"alg": "ed25519", "key": key.public_b64, "key_id": key.key_id},
    }
    receipt["sig"] = key.sign(signing_payload(receipt))
    return receipt, openings


@dataclass
class Check:
    name: str
    ok: bool
    detail: str = ""

    def to_json(self) -> Dict[str, Any]:
        return {"check": self.name, "ok": self.ok, "detail": self.detail}


REQUIRED = ("format", "seq", "prev", "issued_at", "model", "prompt", "documents", "output", "signer", "sig")


def check_signature(receipt: Dict[str, Any]) -> Check:
    missing = [k for k in REQUIRED if k not in receipt]
    if missing:
        return Check("signature", False, "missing fields: " + ", ".join(missing))
    if receipt.get("format") != FORMAT:
        return Check("signature", False, f"unknown format {receipt.get('format')!r}")
    signer = receipt.get("signer") or {}
    if signer.get("alg") != "ed25519":
        return Check("signature", False, f"unsupported algorithm {signer.get('alg')!r}")
    try:
        public_raw = unb64u(signer.get("key", ""))
    except Exception:
        return Check("signature", False, "public key is not valid base64url")
    if len(public_raw) != 32:
        return Check("signature", False, "public key has the wrong length")
    if signer.get("key_id") != key_id(public_raw):
        return Check("signature", False, "key_id does not match the public key")
    try:
        payload = signing_payload(receipt)
    except Exception as exc:  # floats or odd types inserted by hand
        return Check("signature", False, f"receipt is not in canonical form: {exc}")
    if not verify_signature(signer["key"], payload, receipt.get("sig", "")):
        return Check("signature", False, "signature does not match the receipt's contents")
    return Check("signature", True, f"signed by {signer['key_id']}")
