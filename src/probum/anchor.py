"""Optional public anchoring of the chain head.

Anchoring sends one 32-byte hash (the id of the newest receipt) to public
OpenTimestamps calendars. Nothing else leaves the machine. The calendars
aggregate it into a Bitcoin transaction within a few hours; after that, anyone
can prove the chain head existed no later than that block, with the standard
OpenTimestamps client (``ots upgrade`` then ``ots verify``).

Anchors are sidecar files: they never change a receipt or the chain.

Offline, ``head_statement`` gives a line you can publish anywhere you do not
control (a public repository, a registered letter, a notice to your auditor).
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from ._canon import canonical_bytes
from .receipt import receipt_id, utc_now

CALENDARS: Tuple[str, ...] = (
    "https://a.pool.opentimestamps.org",
    "https://b.pool.opentimestamps.org",
    "https://a.pool.eternitywall.com",
    "https://ots.btc.catallaxy.com",
)

OTS_MAGIC = b"\x00OpenTimestamps\x00\x00Proof\x00\xbf\x89\xe2\xe8\x84\xe8\x92\x94"
OTS_VERSION = b"\x01"
OP_SHA256 = b"\x08"
FORK = b"\xff"
TAG_PENDING = b"\x83\xdf\xe3\x0d\x2e\xf9\x0c\x8e"
TAG_BITCOIN = b"\x05\x88\x96\x0d\x73\xd7\x19\x01"

Poster = Callable[[str, bytes, float], bytes]


class AnchorError(RuntimeError):
    pass


def _http_post(url: str, body: bytes, timeout: float) -> bytes:
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={"Accept": "application/vnd.opentimestamps.v1", "User-Agent": "receipt-anchor/0.1"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (fixed https URLs)
        return resp.read()


def build_ots(digest32: bytes, calendar_responses: Sequence[bytes]) -> bytes:
    """A detached .ots proof for a file whose SHA-256 is ``digest32``.

    Each calendar answers with a timestamp for that digest; several answers are
    joined as branches of a fork, as the reference client does.
    """
    if len(digest32) != 32:
        raise ValueError("digest must be 32 bytes")
    if not calendar_responses:
        raise ValueError("no calendar responses")
    body = b"".join(FORK + r for r in calendar_responses[:-1]) + calendar_responses[-1]
    return OTS_MAGIC + OTS_VERSION + OP_SHA256 + digest32 + body


@dataclass
class OtsInfo:
    digest: str
    pending: bool
    bitcoin: bool


def read_ots(data: bytes) -> OtsInfo:
    """Read the header of a .ots proof: which SHA-256 it is about, and its state."""
    if not data.startswith(OTS_MAGIC):
        raise AnchorError("not an OpenTimestamps proof")
    rest = data[len(OTS_MAGIC):]
    if rest[:1] != OTS_VERSION:
        raise AnchorError("unsupported OpenTimestamps proof version")
    if rest[1:2] != OP_SHA256:
        raise AnchorError("proof does not use SHA-256 for the file hash")
    digest = rest[2:34]
    tail = rest[34:]
    return OtsInfo(digest=digest.hex(), pending=TAG_PENDING in tail, bitcoin=TAG_BITCOIN in tail)


@dataclass
class AnchorResult:
    seq: int
    head: str
    receipt_file: Path
    proof_file: Optional[Path]
    calendars_ok: List[str] = field(default_factory=list)
    errors: Dict[str, str] = field(default_factory=dict)


def anchor_head(
    store,  # Store; not imported to keep this module light
    *,
    calendars: Sequence[str] = CALENDARS,
    timeout: float = 10.0,
    post: Poster = _http_post,
) -> AnchorResult:
    """Anchor the newest receipt. Never raises on network failure: errors are reported."""
    last = store.last()
    if last is None:
        raise AnchorError("the chain is empty: nothing to anchor")
    seq, head = int(last["seq"]), receipt_id(last)
    store.anchor_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{seq:06d}-{head[:12]}"
    receipt_file = store.anchor_dir / f"{stem}.json"
    receipt_file.write_bytes(canonical_bytes(last))  # sha256(file) == head

    digest32 = bytes.fromhex(head)
    responses: List[bytes] = []
    result = AnchorResult(seq=seq, head=head, receipt_file=receipt_file, proof_file=None)
    for url in calendars:
        try:
            resp = post(url.rstrip("/") + "/digest", digest32, timeout)
            if not resp:
                raise AnchorError("empty answer")
            responses.append(resp)
            result.calendars_ok.append(url)
        except (urllib.error.URLError, OSError, AnchorError, ValueError) as exc:
            result.errors[url] = str(getattr(exc, "reason", exc))
    if responses:
        proof = receipt_file.with_name(receipt_file.name + ".ots")
        proof.write_bytes(build_ots(digest32, responses))
        result.proof_file = proof
    log = {
        "seq": seq,
        "head": head,
        "at": utc_now(),
        "calendars": result.calendars_ok,
        "errors": result.errors,
        "proof": result.proof_file.name if result.proof_file else None,
    }
    with open(store.anchor_dir / "anchors.jsonl", "ab") as fh:
        fh.write(json.dumps(log, sort_keys=True).encode("utf-8") + b"\n")
    return result


def head_statement(seq: int, head: str, at: Optional[str] = None) -> str:
    """A line to publish by hand when there is no network."""
    return f"chain head seq={seq} sha256={head} stated_at={at or utc_now()}"


def check_ots_for(proof: bytes, receipt_bytes: bytes) -> Tuple[bool, str]:
    """Does this .ots proof commit to exactly this receipt file?"""
    from ._canon import sha256_hex

    try:
        info = read_ots(proof)
    except AnchorError as exc:
        return False, str(exc)
    want = sha256_hex(receipt_bytes)
    if info.digest != want:
        return False, f"proof is about {info.digest[:16]}..., receipt is {want[:16]}..."
    if info.bitcoin:
        state = "contains a Bitcoin attestation; confirm the block with 'ots verify'"
    elif info.pending:
        state = "pending at the calendars; run 'ots upgrade' in a few hours, then 'ots verify'"
    else:
        state = "no attestation found"
    return True, state
