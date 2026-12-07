"""Canonical bytes: the one serialization that is signed and hashed.

Rules (see docs/format.md):

* JSON object keys sorted by Unicode code point (all keys in the format are ASCII);
* no whitespace: separators are ``,`` and ``:``;
* strings are UTF-8, not escaped to ASCII;
* allowed values: object, array, string, integer, true, false, null. No floats.

A receipt's id is ``sha256(canonical_bytes(receipt))`` written as lowercase hex.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any


class FormatError(ValueError):
    """A value cannot be written in the canonical form."""


def _check(value: Any, path: str = "$") -> None:
    if value is None or isinstance(value, (bool, str)):
        return
    if isinstance(value, int):
        return
    if isinstance(value, float):
        raise FormatError(f"floats are not allowed in a receipt ({path})")
    if isinstance(value, (list, tuple)):
        for i, item in enumerate(value):
            _check(item, f"{path}[{i}]")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise FormatError(f"object keys must be strings ({path})")
            _check(item, f"{path}.{key}")
        return
    raise FormatError(f"unsupported type {type(value).__name__} ({path})")


def canonical_bytes(value: Any) -> bytes:
    _check(value)
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return text.encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def stable_json_bytes(value: Any) -> bytes:
    """Deterministic bytes for evidence (request bodies may contain floats).

    Evidence is verified against the stored bytes, so this only has to be
    stable within one run; it is not part of the signed format.
    """
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return text.encode("utf-8")
