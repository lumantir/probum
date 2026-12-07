"""The published test vector (docs/format.md) must keep reproducing byte for byte."""

import json
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from probum import build_receipt, receipt_id, verify_receipt
from probum._canon import canonical_bytes
from probum.keys import SigningKey

VEC = json.loads((Path(__file__).parent / "vectors" / "v0.1.json").read_text(encoding="utf-8"))


def test_vector_reproduces():
    key = SigningKey(Ed25519PrivateKey.from_private_bytes(bytes.fromhex(VEC["seed_hex"])))
    r = VEC["receipt"]
    rebuilt, _ = build_receipt(
        key=key, seq=0, prev=None, model=r["model"],
        prompt=VEC["prompt"].encode(), output=VEC["output"].encode(),
        documents=[("contract.txt", VEC["document"].encode())],
        approved_by=r["approved_by"], policy_id=r["policy"]["id"], issued_at=r["issued_at"],
    )
    assert rebuilt == r
    assert canonical_bytes(rebuilt).decode() == VEC["canonical"]
    assert receipt_id(rebuilt) == VEC["receipt_id"]


def test_vector_verifies():
    rep = verify_receipt(
        VEC["receipt"], prompt=VEC["prompt"].encode(), output=VEC["output"].encode(),
        documents=[VEC["document"].encode()], expect_key=VEC["receipt"]["signer"]["key_id"],
    )
    assert rep.ok
