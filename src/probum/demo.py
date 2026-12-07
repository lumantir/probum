"""probum demo: seal an answer, change one byte of a document, watch verification fail."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Optional

from . import NAME
from .receipt import receipt_id
from .store import Store
from .verify import Report, verify_chain, verify_receipt

CONTRACT = """SUPPLY AGREEMENT No. 2026/118
Clause 7. Price adjustment: at most once every 12 months, capped at the official inflation index.
Clause 9. Penalty for late delivery: 0.5% of the order value per day, up to 10%.
Clause 12. Either party may end this agreement with 90 days' written notice.
"""

PROMPT = """You are reviewing a supply agreement for the procurement office.
Question: can the supplier raise prices twice in the same year? Answer yes or no and cite the clause.
"""

ANSWER = """No. Clause 7 allows a price adjustment at most once every 12 months, capped at the official
inflation index. A second increase in the same year would breach the agreement.
"""


def _show(title: str, report: Report) -> None:
    print(f"\n{title}")
    for c in report.checks:
        print(f"  {'OK  ' if c.ok else 'FAIL'}  {c.name:<11} {c.detail}")
    print("  => " + report.verdict)


def run(folder: Optional[str] = None) -> int:
    tmp = None
    if folder:
        base = Path(folder)
        base.mkdir(parents=True, exist_ok=True)
    else:
        tmp = tempfile.TemporaryDirectory(prefix=f"{NAME}-demo-")
        base = Path(tmp.name)
    try:
        contract = base / "contract.txt"
        prompt = base / "prompt.txt"
        answer = base / "answer.txt"
        for path, text in ((contract, CONTRACT), (prompt, PROMPT), (answer, ANSWER)):
            path.write_bytes(text.encode("utf-8"))

        store = Store(base / f".{NAME}")
        key = store.init()
        print(f"1. A key was created on this machine: {key.key_id}")

        receipt = store.seal(
            model={"provider": "example", "name": "example-model", "version": "example-model-2026-11"},
            prompt=prompt.read_bytes(),
            output=answer.read_bytes(),
            documents=[(contract.name, contract.read_bytes())],
            approved_by="procurement.lead@example.org",
            policy_id="procurement-ai-use-v2",
            keep_evidence=False,
        )
        print(f"2. The answer was sealed. Receipt {receipt['seq']}, id {receipt_id(receipt)[:16]}...")
        print("   The receipt holds hashes only:")
        print(f"     prompt   {receipt['prompt']['sha256'][:32]}...")
        print(f"     document {receipt['documents'][0]['sha256'][:32]}...  ({contract.name})")
        print(f"     answer   {receipt['output']['sha256'][:32]}...")

        def check() -> Report:
            return verify_receipt(
                receipt,
                prompt=prompt.read_bytes(),
                output=answer.read_bytes(),
                documents=[contract.read_bytes()],
                expect_key=key.key_id,
            )

        before = check()
        _show("3. Anyone checks the receipt against the original files:", before)

        data = bytearray(contract.read_bytes())
        pos = data.index(b"12 months")
        data[pos + 1] = ord("4")  # "12 months" -> "14 months": one byte
        contract.write_bytes(bytes(data))
        print('\n4. Someone changes ONE byte of the contract: "12 months" becomes "14 months".')

        after = check()
        _show("5. The same check, now:", after)

        chain = verify_chain(store.raw_lines(), expect_key=key.key_id)
        print(f"\n6. The chain itself is intact ({chain.count} receipt): {'OK' if chain.ok else 'FAILED'}")
        print("   The receipt did not change. The document did, and the receipt proves it.")

        expected = before.ok and not after.ok and chain.ok
        print("\nDemo " + ("worked as expected." if expected else "did NOT behave as expected."))
        if folder:
            print(f"Files kept in {base}")
        return 0 if expected else 1
    finally:
        if tmp is not None:
            tmp.cleanup()
