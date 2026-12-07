"""Command line: probum init | seal | verify | verify-chain | log | export | head | anchor | mcp | demo."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

from . import NAME, __version__
from ._canon import canonical_bytes
from .anchor import AnchorError, anchor_head, check_ots_for, head_statement
from .receipt import Openings, receipt_id
from .store import Store, StoreError
from .verify import Report, verify_chain, verify_receipt

OK, FAILED, ERROR = 0, 1, 2


def _store(args: argparse.Namespace) -> Store:
    return Store(args.store)


def _print_report(report: Report, as_json: bool, title: str) -> int:
    if as_json:
        print(json.dumps(report.to_json(), indent=2, ensure_ascii=False))
        return OK if report.ok else FAILED
    print(title)
    for c in report.checks:
        print(f"  {'OK  ' if c.ok else 'FAIL'}  {c.name:<11} {c.detail}")
    for w in report.warnings:
        print(f"  note  {w}")
    if report.head:
        print(f"  id    {report.head}")
    print(report.verdict)
    return OK if report.ok else FAILED


# -- commands -------------------------------------------------------------------
def cmd_init(args: argparse.Namespace) -> int:
    store = _store(args)
    existed = store.key_path.exists()
    key = store.init()
    print(f"store     {store.root}")
    print(f"key       {'kept existing key' if existed else 'new Ed25519 key created'} ({store.key_path})")
    print(f"key id    {key.key_id}")
    print(f"public    {key.public_b64}")
    print("Publish the key id where others can see it (website, annual report, contract annex).")
    print("Verifiers pin it with --expect-key. Keep key.pem private and backed up.")
    return OK


def cmd_key(args: argparse.Namespace) -> int:
    key = _store(args).key
    if args.json:
        print(json.dumps({"key_id": key.key_id, "alg": "ed25519", "public_key": key.public_b64}))
    else:
        print(f"key id    {key.key_id}\npublic    {key.public_b64}")
    return OK


def cmd_seal(args: argparse.Namespace) -> int:
    store = _store(args)
    receipt = store.seal(
        model={"provider": args.provider, "name": args.model, "version": args.model_version},
        prompt=Path(args.prompt).read_bytes(),
        output=Path(args.output).read_bytes(),
        documents=[(None if args.no_labels else Path(d).name, Path(d).read_bytes()) for d in args.doc],
        approved_by=args.approved_by,
        policy_id=args.policy,
        policy_text=Path(args.policy_file).read_bytes() if args.policy_file else None,
        salted=args.salted,
        keep_evidence=not args.no_evidence,
    )
    rid = receipt_id(receipt)
    if args.out:
        Path(args.out).write_bytes(canonical_bytes(receipt))
    if args.json:
        print(json.dumps({"seq": receipt["seq"], "id": rid, "receipt": receipt}, indent=2, ensure_ascii=False))
    else:
        print(f"sealed    receipt {receipt['seq']}")
        print(f"id        {rid}")
        print(f"key id    {receipt['signer']['key_id']}")
        if args.out:
            print(f"written   {args.out}")
        if args.salted:
            print(f"salts     {store.evidence_path(receipt['seq']) / 'openings.json'} (needed to verify)")
    return OK


def cmd_verify(args: argparse.Namespace) -> int:
    store = _store(args)
    if args.receipt:
        raw = Path(args.receipt).read_bytes()
        receipt = json.loads(raw.decode("utf-8"))
        source = args.receipt
    elif args.seq is not None:
        receipt = store.get(args.seq)
        raw = canonical_bytes(receipt)
        source = f"receipt {args.seq} in {store.chain_path}"
    else:
        print("give a receipt file or --seq N", file=sys.stderr)
        return ERROR

    prompt = Path(args.prompt).read_bytes() if args.prompt else None
    output = Path(args.output).read_bytes() if args.output else None
    docs = [Path(d).read_bytes() for d in args.doc] if args.doc else None
    policy = Path(args.policy_file).read_bytes() if args.policy_file else None
    openings = Openings.from_json(json.loads(Path(args.openings).read_bytes())) if args.openings else None
    if args.evidence:
        ev = store.load_evidence(int(receipt["seq"]))
        prompt = prompt if prompt is not None else ev.get("prompt")
        output = output if output is not None else ev.get("output")
        docs = docs if docs is not None else ev.get("documents")
        policy = policy if policy is not None else ev.get("policy")
        openings = openings or ev.get("openings")

    report = verify_receipt(
        receipt,
        prompt=prompt,
        output=output,
        documents=docs,
        policy=policy,
        openings=openings,
        expect_key=args.expect_key,
    )
    if args.chain:
        chain_ids = set()
        with open(args.chain, "rb") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    chain_ids.add(receipt_id(json.loads(line.decode("utf-8"))))
        inside = receipt_id(receipt) in chain_ids
        report.add("in chain", inside, args.chain if inside else f"not found in {args.chain}")
    if args.ots:
        ok, detail = check_ots_for(Path(args.ots).read_bytes(), raw if args.receipt else canonical_bytes(receipt))
        report.add("anchor", ok, detail)
    return _print_report(report, args.json, f"{NAME} verify: {source}")


def cmd_verify_chain(args: argparse.Namespace) -> int:
    path = Path(args.chain) if args.chain else _store(args).chain_path
    if not path.exists():
        print(f"no chain at {path}", file=sys.stderr)
        return ERROR
    with open(path, "rb") as fh:
        lines = [ln.rstrip(b"\n") for ln in fh if ln.strip()]
    report = verify_chain(lines, expect_key=args.expect_key)
    return _print_report(report, args.json, f"{NAME} verify-chain: {path}")


def cmd_log(args: argparse.Namespace) -> int:
    for r in _store(args).receipts():
        model = r.get("model") or {}
        name = model.get("version") or model.get("name") or "?"
        who = r.get("approved_by") or "-"
        pol = (r.get("policy") or {}).get("id") or "-"
        print(f"{r['seq']:>6}  {r['issued_at']}  {receipt_id(r)[:12]}  {name}  approved_by={who}  policy={pol}")
    return OK


def cmd_export(args: argparse.Namespace) -> int:
    store = _store(args)
    if args.out:
        store.export(args.seq, args.out)
        print(f"written   {args.out}")
    else:
        sys.stdout.buffer.write(canonical_bytes(store.get(args.seq)))
        sys.stdout.flush()
    return OK


def cmd_head(args: argparse.Namespace) -> int:
    head = _store(args).head()
    if head is None:
        print("the chain is empty", file=sys.stderr)
        return ERROR
    print(head_statement(*head))
    return OK


def cmd_anchor(args: argparse.Namespace) -> int:
    store = _store(args)
    kwargs = {"timeout": args.timeout}
    if args.calendar:
        kwargs["calendars"] = args.calendar
    try:
        res = anchor_head(store, **kwargs)
    except AnchorError as exc:
        print(str(exc), file=sys.stderr)
        return ERROR
    print(f"head      receipt {res.seq}  {res.head}")
    for url in res.calendars_ok:
        print(f"  sent    {url}")
    for url, err in res.errors.items():
        print(f"  failed  {url}: {err}")
    if res.proof_file:
        print(f"proof     {res.proof_file}")
        print("In a few hours: 'ots upgrade' on the proof, then 'ots verify' (OpenTimestamps client).")
        return OK
    print("No calendar answered (offline?). Nothing changed in the chain. Publish this line instead,")
    print("or run 'anchor' again later:")
    print("  " + head_statement(res.seq, res.head))
    return FAILED


def cmd_mcp(args: argparse.Namespace) -> int:
    from .mcp_server import serve

    store = _store(args)
    store.init()
    serve(store)
    return OK


def cmd_demo(args: argparse.Namespace) -> int:
    from .demo import run

    return run(args.dir)


# -- parser -----------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog=NAME,
        description="A verifiable receipt for every AI answer used in a decision. Runs on this machine only.",
    )
    p.add_argument("--version", action="version", version=f"{NAME} {__version__}")
    p.add_argument("--store", help=f"store folder (default: ./.{NAME} or ${NAME.upper()}_HOME)")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("init", help="create the store and a signing key")
    s.set_defaults(fn=cmd_init)

    s = sub.add_parser("key", help="show this store's key id and public key")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_key)

    s = sub.add_parser("seal", help="seal one answer into a signed receipt")
    s.add_argument("--model", required=True, help="model name as requested")
    s.add_argument("--model-version", help="exact version or snapshot reported by the provider")
    s.add_argument("--provider", help="who served the model")
    s.add_argument("--prompt", required=True, help="file with the exact prompt")
    s.add_argument("--output", required=True, help="file with the exact answer")
    s.add_argument("--doc", action="append", default=[], help="document given to the model (repeatable)")
    s.add_argument("--approved-by", help="who approved using this answer")
    s.add_argument("--policy", help="policy identifier")
    s.add_argument("--policy-file", help="policy text, to seal its hash too")
    s.add_argument("--salted", action="store_true", help="salt hashes (short or guessable content)")
    s.add_argument("--no-labels", action="store_true", help="do not record document file names")
    s.add_argument("--no-evidence", action="store_true", help="do not keep copies of the originals")
    s.add_argument("--out", help="also write the receipt to this file")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_seal)

    s = sub.add_parser("verify", help="verify a receipt against the original files")
    s.add_argument("receipt", nargs="?", help="receipt file (or use --seq)")
    s.add_argument("--seq", type=int, help="receipt number in the local chain")
    s.add_argument("--prompt", help="original prompt file")
    s.add_argument("--output", help="original answer file")
    s.add_argument("--doc", action="append", default=[], help="original document (repeatable)")
    s.add_argument("--policy-file", help="original policy text")
    s.add_argument("--openings", help="salts file for salted receipts")
    s.add_argument("--evidence", action="store_true", help="use the originals kept in the local store")
    s.add_argument("--expect-key", help="the issuer's published key id")
    s.add_argument("--chain", help="also check that the receipt is in this chain file")
    s.add_argument("--ots", help="also check that this OpenTimestamps proof is about this receipt")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_verify)

    s = sub.add_parser("verify-chain", help="verify every receipt and link of a chain")
    s.add_argument("chain", nargs="?", help="chain file (default: the store's chain.jsonl)")
    s.add_argument("--expect-key", help="the issuer's published key id")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_verify_chain)

    s = sub.add_parser("log", help="list receipts")
    s.set_defaults(fn=cmd_log)

    s = sub.add_parser("export", help="write one receipt as its exact signed bytes")
    s.add_argument("seq", type=int)
    s.add_argument("-o", "--out")
    s.set_defaults(fn=cmd_export)

    s = sub.add_parser("head", help="print the chain head, to publish anywhere")
    s.set_defaults(fn=cmd_head)

    s = sub.add_parser("anchor", help="timestamp the chain head on public OpenTimestamps calendars")
    s.add_argument("--calendar", action="append", help="calendar URL (repeatable)")
    s.add_argument("--timeout", type=float, default=10.0)
    s.set_defaults(fn=cmd_anchor)

    s = sub.add_parser("mcp", help="run the MCP server on stdio")
    s.set_defaults(fn=cmd_mcp)

    s = sub.add_parser("demo", help="seal, change one byte of a document, watch verification fail")
    s.add_argument("--dir", help="folder for the demo files (default: a temporary folder)")
    s.set_defaults(fn=cmd_demo)
    return p


def main(argv: Optional[List[str]] = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:
            pass
    args = build_parser().parse_args(argv)
    try:
        return int(args.fn(args) or 0)
    except (StoreError, FileNotFoundError, ValueError) as exc:
        print(f"{NAME}: {exc}", file=sys.stderr)
        return ERROR


if __name__ == "__main__":
    sys.exit(main())
