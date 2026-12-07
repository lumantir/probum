"""Independent verification. Needs only the receipt (or chain), the originals and the issuer's key id.

Nothing here trusts the issuer: every hash is recomputed and every signature checked.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Union

from ._canon import canonical_bytes
from .keys import normalize_key_id
from .receipt import Check, Openings, check_signature, digest, receipt_id


@dataclass
class Report:
    checks: List[Check] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    key_id: Optional[str] = None
    pinned: bool = False
    head: Optional[str] = None
    count: int = 0

    @property
    def ok(self) -> bool:
        return bool(self.checks) and all(c.ok for c in self.checks)

    @property
    def verdict(self) -> str:
        """VERIFIED only when every check passed and the issuer's key was pinned."""
        if not self.ok:
            return "FAILED"
        return "VERIFIED" if self.pinned else "CONSISTENT (issuer not pinned)"

    def add(self, name: str, ok: bool, detail: str = "") -> None:
        self.checks.append(Check(name, ok, detail))

    def to_json(self) -> Dict[str, Any]:
        return {
            "ok": self.ok,
            "verdict": self.verdict,
            "key_id": self.key_id,
            "issuer_pinned": self.pinned,
            "head": self.head,
            "count": self.count,
            "checks": [c.to_json() for c in self.checks],
            "warnings": self.warnings,
        }


def _salt(openings: Optional[Openings], name: str, index: Optional[int] = None) -> Optional[bytes]:
    if openings is None:
        return None
    value = getattr(openings, name)
    if index is not None:
        value = value[index] if index < len(value) else None
    return bytes.fromhex(value) if value else None


def _match(commit: Dict[str, Any], content: bytes, salt: Optional[bytes]) -> bool:
    if commit.get("salted"):
        return salt is not None and digest(content, salt) == commit.get("sha256")
    return digest(content) == commit.get("sha256")


def _pin(report: Report, receipt_key_id: Optional[str], expect_key: Optional[str]) -> None:
    report.key_id = receipt_key_id
    if expect_key:
        expected = normalize_key_id(expect_key)
        report.pinned = True
        report.add(
            "issuer",
            receipt_key_id == expected,
            f"expected {expected}, receipt signed by {receipt_key_id}" if receipt_key_id != expected else expected,
        )
    else:
        report.warnings.append(
            "issuer not pinned: the receipt is internally consistent, but anyone can sign with a new key. "
            "Pass the issuer's published key id (--expect-key) to know who signed it."
        )


def verify_receipt(
    receipt: Dict[str, Any],
    *,
    prompt: Optional[bytes] = None,
    output: Optional[bytes] = None,
    documents: Optional[Sequence[bytes]] = None,
    policy: Optional[bytes] = None,
    openings: Optional[Openings] = None,
    expect_key: Optional[str] = None,
) -> Report:
    report = Report(count=1)
    sig = check_signature(receipt)
    report.checks.append(sig)
    signer = receipt.get("signer") or {}
    _pin(report, signer.get("key_id"), expect_key)
    if sig.ok:
        report.head = receipt_id(receipt)

    skipped = [name for name, value in (("prompt", prompt), ("answer", output), ("documents", documents))
               if value is None]
    if skipped:
        report.warnings.append("not checked (no original given): " + ", ".join(skipped))
    if prompt is not None:
        ok = _match(receipt.get("prompt") or {}, prompt, _salt(openings, "prompt"))
        report.add("prompt", ok, "matches" if ok else "the prompt file differs from what was sealed")
    if output is not None:
        ok = _match(receipt.get("output") or {}, output, _salt(openings, "output"))
        report.add("output", ok, "matches" if ok else "the answer file differs from what was sealed")
    if documents is not None:
        commits = list(receipt.get("documents") or [])
        used = set()
        for i, content in enumerate(documents):
            found = None
            for j, commit in enumerate(commits):
                if j in used:
                    continue
                if _match(commit, content, _salt(openings, "documents", j)):
                    found = j
                    break
            name = f"document {i + 1}"
            if found is None:
                report.add(name, False, "not among the documents sealed in this receipt (changed or never used)")
            else:
                used.add(found)
                label = commits[found].get("label")
                report.add(name, True, f"matches sealed document {found + 1}" + (f" ({label})" if label else ""))
        unchecked = len(commits) - len(used)
        if unchecked:
            report.warnings.append(f"{unchecked} sealed document(s) were not provided and were not checked")
    if policy is not None:
        commit = receipt.get("policy") or {}
        if "sha256" not in commit:
            report.add("policy", False, "this receipt names a policy but did not seal its text")
        else:
            ok = _match(commit, policy, _salt(openings, "policy"))
            report.add("policy", ok, "matches" if ok else "the policy text differs from what was sealed")
    return report


ChainInput = Union[Sequence[bytes], Sequence[Dict[str, Any]]]


def verify_chain(entries: ChainInput, *, expect_key: Optional[str] = None) -> Report:
    """Check order, links, signatures and a single issuer across a whole chain."""
    report = Report()
    receipts: List[Dict[str, Any]] = []
    for n, entry in enumerate(entries):
        if isinstance(entry, (bytes, bytearray)):
            try:
                parsed = json.loads(bytes(entry).decode("utf-8"))
            except Exception:
                report.add(f"line {n + 1}", False, "not valid JSON")
                return report
            if canonical_bytes(parsed) != bytes(entry):
                report.warnings.append(f"line {n + 1} is not stored in canonical form (whitespace or key order)")
            receipts.append(parsed)
        else:
            receipts.append(entry)

    report.count = len(receipts)
    if not receipts:
        report.add("chain", False, "the chain is empty")
        return report

    first_key = (receipts[0].get("signer") or {}).get("key_id")
    _pin(report, first_key, expect_key)
    prev_id: Optional[str] = None
    prev_time = ""
    problems: List[str] = []
    for n, receipt in enumerate(receipts):
        where = f"receipt {receipt.get('seq', '?')} (line {n + 1})"
        sig = check_signature(receipt)
        if not sig.ok:
            problems.append(f"{where}: {sig.detail}")
        if receipt.get("seq") != n:
            problems.append(f"{where}: expected seq {n}; a receipt was removed, added or moved")
        if receipt.get("prev") != prev_id:
            problems.append(f"{where}: does not point to the receipt before it; the chain was broken here")
        if (receipt.get("signer") or {}).get("key_id") != first_key:
            problems.append(f"{where}: signed by a different key than the rest of the chain")
        issued = str(receipt.get("issued_at", ""))
        if issued < prev_time:
            report.warnings.append(f"{where}: issued_at goes back in time (issuer's clock)")
        prev_time = max(prev_time, issued)
        prev_id = receipt_id(receipt)
    report.add("chain", not problems, "; ".join(problems) if problems else f"{len(receipts)} receipts, unbroken")
    report.head = prev_id
    report.warnings.append(
        "a chain alone cannot show that newer receipts were cut from its end; "
        "compare the head with an anchor or with a copy you received earlier"
    )
    return report
