"""The local store: signing key, append-only chain and the evidence kept for verification.

Layout of the store directory (default ``./.probum``, or ``$PROBUM_HOME``)::

    key.pem               Ed25519 private key (PKCS#8, optional passphrase)
    chain.jsonl           one canonical receipt per line, oldest first
    evidence/000042/      exact bytes that receipt 42 commits to (optional)
    anchors/              public timestamp proofs of chain heads (optional)

Everything stays on the machine that runs it.
"""

from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple, Union

from . import DEFAULT_DIR, ENV_HOME
from ._canon import canonical_bytes
from .keys import SigningKey
from .receipt import Openings, build_receipt, receipt_id

PathLike = Union[str, os.PathLike]


class StoreError(RuntimeError):
    pass


def default_home() -> Path:
    env = os.environ.get(ENV_HOME)
    return Path(env) if env else Path.cwd() / DEFAULT_DIR


def _safe_label(label: str) -> str:
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", label).strip("._") or "document"
    return name[:80]


class _Lock:
    def __init__(self, path: Path, timeout: float = 15.0, stale: float = 120.0):
        self.path, self.timeout, self.stale = path, timeout, stale

    def __enter__(self) -> "_Lock":
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                fd = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                return self
            except FileExistsError:
                try:
                    if time.time() - self.path.stat().st_mtime > self.stale:
                        self.path.unlink()
                        continue
                except FileNotFoundError:
                    continue
                if time.monotonic() > deadline:
                    raise StoreError(f"chain is locked by another process ({self.path})")
                time.sleep(0.05)

    def __exit__(self, *exc: Any) -> None:
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass


class Store:
    def __init__(self, root: Optional[PathLike] = None):
        self.root = Path(root) if root else default_home()
        self.key_path = self.root / "key.pem"
        self.chain_path = self.root / "chain.jsonl"
        self.evidence_dir = self.root / "evidence"
        self.anchor_dir = self.root / "anchors"
        self._key: Optional[SigningKey] = None

    # -- setup -----------------------------------------------------------------
    def init(self) -> SigningKey:
        """Create the store and its key if they do not exist yet. Never overwrites a key."""
        self.root.mkdir(parents=True, exist_ok=True)
        if not self.key_path.exists():
            SigningKey.generate().save(self.key_path)
        self.chain_path.touch(exist_ok=True)
        return self.key

    @property
    def key(self) -> SigningKey:
        if self._key is None:
            if not self.key_path.exists():
                raise StoreError(f"no key at {self.key_path}: run 'probum init' first")
            self._key = SigningKey.load(self.key_path)
        return self._key

    # -- reading ---------------------------------------------------------------
    def receipts(self) -> Iterator[Dict[str, Any]]:
        if not self.chain_path.exists():
            return
        with open(self.chain_path, "rb") as fh:
            for line in fh:
                line = line.rstrip(b"\n")
                if line:
                    yield json.loads(line.decode("utf-8"))

    def raw_lines(self) -> List[bytes]:
        if not self.chain_path.exists():
            return []
        with open(self.chain_path, "rb") as fh:
            return [ln.rstrip(b"\n") for ln in fh if ln.strip()]

    def last(self) -> Optional[Dict[str, Any]]:
        if not self.chain_path.exists():
            return None
        with open(self.chain_path, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            end = fh.tell()
            pos, buf = end, b""
            while pos > 0:
                step = min(65536, pos)
                pos -= step
                fh.seek(pos)
                buf = fh.read(step) + buf
                stripped = buf.rstrip(b"\n")
                if b"\n" in stripped:
                    return json.loads(stripped.rsplit(b"\n", 1)[1].decode("utf-8"))
            stripped = buf.strip()
            return json.loads(stripped.decode("utf-8")) if stripped else None

    def get(self, seq: int) -> Dict[str, Any]:
        for receipt in self.receipts():
            if receipt.get("seq") == seq:
                return receipt
        raise StoreError(f"receipt {seq} is not in {self.chain_path}")

    def head(self) -> Optional[Tuple[int, str]]:
        last = self.last()
        return (last["seq"], receipt_id(last)) if last else None

    def evidence_path(self, seq: int) -> Path:
        return self.evidence_dir / f"{seq:06d}"

    # -- writing ---------------------------------------------------------------
    def seal(
        self,
        *,
        model: Dict[str, Optional[str]],
        prompt: bytes,
        output: bytes,
        documents: Sequence[Tuple[Optional[str], bytes]] = (),
        approved_by: Optional[str] = None,
        policy_id: Optional[str] = None,
        policy_text: Optional[bytes] = None,
        salted: bool = False,
        keep_evidence: bool = True,
    ) -> Dict[str, Any]:
        """Sign a receipt for one answer and append it to the chain."""
        key = self.key
        self.root.mkdir(parents=True, exist_ok=True)
        with _Lock(self.root / "chain.lock"):
            last = self.last()
            seq = 0 if last is None else int(last["seq"]) + 1
            prev = None if last is None else receipt_id(last)
            receipt, openings = build_receipt(
                key=key,
                seq=seq,
                prev=prev,
                model=model,
                prompt=prompt,
                output=output,
                documents=documents,
                approved_by=approved_by,
                policy_id=policy_id,
                policy_text=policy_text,
                salted=salted,
            )
            if keep_evidence or salted:
                self._write_evidence(seq, prompt, output, documents, policy_text, openings, keep_evidence)
            with open(self.chain_path, "ab") as fh:
                fh.write(canonical_bytes(receipt) + b"\n")
                fh.flush()
                os.fsync(fh.fileno())
        return receipt

    def _write_evidence(
        self,
        seq: int,
        prompt: bytes,
        output: bytes,
        documents: Sequence[Tuple[Optional[str], bytes]],
        policy_text: Optional[bytes],
        openings: Openings,
        keep_content: bool,
    ) -> None:
        folder = self.evidence_path(seq)
        folder.mkdir(parents=True, exist_ok=True)
        if keep_content:
            (folder / "prompt.bin").write_bytes(prompt)
            (folder / "output.bin").write_bytes(output)
            for i, (label, content) in enumerate(documents):
                (folder / f"doc-{i:02d}-{_safe_label(label or 'document')}").write_bytes(content)
            if policy_text is not None:
                (folder / "policy.bin").write_bytes(policy_text)
        if not openings.is_empty():
            (folder / "openings.json").write_bytes(canonical_bytes(openings.to_json()))

    def load_evidence(self, seq: int) -> Dict[str, Any]:
        """Return the stored originals for a receipt, in the shape verify_receipt expects."""
        folder = self.evidence_path(seq)
        if not folder.exists():
            raise StoreError(f"no evidence kept for receipt {seq}")
        out: Dict[str, Any] = {}
        if (folder / "prompt.bin").exists():
            out["prompt"] = (folder / "prompt.bin").read_bytes()
        if (folder / "output.bin").exists():
            out["output"] = (folder / "output.bin").read_bytes()
        docs = sorted(folder.glob("doc-*"))
        if docs:
            out["documents"] = [p.read_bytes() for p in docs]
        if (folder / "policy.bin").exists():
            out["policy"] = (folder / "policy.bin").read_bytes()
        if (folder / "openings.json").exists():
            out["openings"] = Openings.from_json(json.loads((folder / "openings.json").read_bytes()))
        return out

    def export(self, seq: int, path: PathLike) -> Path:
        """Write one receipt as its exact canonical bytes (sha256 of the file == receipt id)."""
        target = Path(path)
        target.write_bytes(canonical_bytes(self.get(seq)))
        return target


def open_store(root: Optional[PathLike] = None, create: bool = True) -> Store:
    store = Store(root)
    if create:
        store.init()
    return store
