import hashlib
import json
import os
import subprocess
import sys
import urllib.error
from pathlib import Path

from probum import receipt_id
from probum.anchor import (
    OTS_MAGIC,
    TAG_PENDING,
    anchor_head,
    build_ots,
    check_ots_for,
    read_ots,
)


SRC = str(Path(__file__).resolve().parents[1] / "src")


def _env(tmp_path):
    env = dict(os.environ)
    env["PYTHONPATH"] = SRC + os.pathsep + env.get("PYTHONPATH", "")
    env["PROBUM_HOME"] = str(tmp_path / "home")
    env.pop("PROBUM_KEY_PASSPHRASE", None)
    return env


def run_cli(tmp_path, *args, input_bytes=None):
    return subprocess.run(
        [sys.executable, "-m", "probum", *args],
        cwd=tmp_path,
        env=_env(tmp_path),
        capture_output=True,
        input=input_bytes,
    )


# -- anchoring (network mocked) ---------------------------------------------------
def _fake_calendar_answer(digest32):
    # a minimal timestamp: append 4 bytes, sha256, pending attestation for a URL
    url = b"https://calendar.example"
    return b"\xf0\x04abcd" + b"\x08" + b"\x00" + TAG_PENDING + bytes([len(url) + 1, len(url)]) + url


def test_build_and_read_ots_roundtrip():
    d = hashlib.sha256(b"x").digest()
    proof = build_ots(d, [_fake_calendar_answer(d), _fake_calendar_answer(d)])
    assert proof.startswith(OTS_MAGIC)
    info = read_ots(proof)
    assert info.digest == d.hex() and info.pending and not info.bitcoin


def test_anchor_head_writes_sidecars_and_never_touches_chain(seal_sample, store):
    seal_sample(store, 0)
    last = seal_sample(store, 1)
    before = store.chain_path.read_bytes()
    sent = []

    def post(url, body, timeout):
        sent.append((url, body))
        if "down" in url:
            raise urllib.error.URLError("offline")
        return _fake_calendar_answer(body)

    res = anchor_head(store, calendars=["https://up.example", "https://down.example"], post=post)
    assert store.chain_path.read_bytes() == before
    assert res.head == receipt_id(last)
    assert all(len(body) == 32 and body.hex() == res.head for _, body in sent)  # only the hash leaves
    assert res.calendars_ok == ["https://up.example"] and "https://down.example" in res.errors
    ok, detail = check_ots_for(res.proof_file.read_bytes(), res.receipt_file.read_bytes())
    assert ok and "pending" in detail
    ok, _ = check_ots_for(res.proof_file.read_bytes(), b"another receipt")
    assert not ok


def test_anchor_offline_reports_and_keeps_going(seal_sample, store):
    seal_sample(store)

    def post(url, body, timeout):
        raise OSError("no network")

    res = anchor_head(store, calendars=["https://a.example"], post=post)
    assert res.proof_file is None and res.errors
    seal_sample(store, 1)  # sealing still works


# -- MCP over a real stdio subprocess -----------------------------------------------
def test_mcp_stdio_session(tmp_path):
    msgs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "seal_answer", "arguments": {
            "prompt": "Can prices rise twice a year?", "answer": "No. Clause 7.", "model": "m",
            "provider": "test", "approved_by": "ana@example.org", "policy": "p-1",
            "documents": [{"label": "contract", "text": "Clause 7. Once every 12 months."}]}}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "verify_receipt", "arguments": {"seq": 0}}},
        {"jsonrpc": "2.0", "id": 5, "method": "tools/call",
         "params": {"name": "verify_receipt", "arguments": {"seq": 0, "answer": "Yes."}}},
        {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "chain_status", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "nope", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 8, "method": "unknown/method"},
    ]
    payload = b"".join(json.dumps(m).encode() + b"\n" for m in msgs)
    proc = run_cli(tmp_path, "mcp", input_bytes=payload)
    assert proc.returncode == 0, proc.stderr.decode()
    lines = [json.loads(ln) for ln in proc.stdout.splitlines() if ln.strip()]  # stdout is only JSON-RPC
    by_id = {m["id"]: m for m in lines}
    assert set(by_id) == {1, 2, 3, 4, 5, 6, 7, 8}  # no reply to the notification
    assert by_id[1]["result"]["protocolVersion"] == "2025-06-18"
    assert by_id[1]["result"]["serverInfo"]["name"] == "probum"
    names = {t["name"] for t in by_id[2]["result"]["tools"]}
    assert {"seal_answer", "verify_receipt", "chain_status", "anchor_chain"} <= names
    sealed = by_id[3]["result"]["structuredContent"]
    assert sealed["sealed"] and sealed["seq"] == 0
    assert "Clause 7" not in json.dumps(sealed["receipt"])
    assert by_id[4]["result"]["structuredContent"]["ok"] is True
    assert by_id[5]["result"]["structuredContent"]["ok"] is False
    assert by_id[6]["result"]["structuredContent"]["ok"] is True
    assert "error" in by_id[7]
    assert by_id[8]["error"]["code"] == -32601


# -- CLI end to end -------------------------------------------------------------------
def test_cli_seal_verify_and_one_byte_flip(tmp_path):
    (tmp_path / "prompt.txt").write_bytes(b"Summarise the contract.")
    (tmp_path / "answer.txt").write_bytes(b"Prices may rise once a year.")
    (tmp_path / "contract.txt").write_bytes(b"Clause 7. Once every 12 months.")
    init = run_cli(tmp_path, "init")
    assert init.returncode == 0, init.stderr.decode()
    key_id = [ln.split()[-1] for ln in init.stdout.decode().splitlines() if ln.startswith("key id")][0]

    seal = run_cli(tmp_path, "seal", "--model", "m", "--model-version", "m-1", "--prompt", "prompt.txt",
                   "--output", "answer.txt", "--doc", "contract.txt", "--approved-by", "ana@example.org",
                   "--policy", "p-1", "--out", "receipt.json")
    assert seal.returncode == 0, seal.stderr.decode()
    args = ["verify", "receipt.json", "--prompt", "prompt.txt", "--output", "answer.txt",
            "--doc", "contract.txt", "--expect-key", key_id]
    ok = run_cli(tmp_path, *args)
    assert ok.returncode == 0, ok.stdout.decode()
    assert b"VERIFIED" in ok.stdout

    data = bytearray((tmp_path / "contract.txt").read_bytes())
    data[-3] ^= 0x01
    (tmp_path / "contract.txt").write_bytes(bytes(data))
    bad = run_cli(tmp_path, *args)
    assert bad.returncode == 1
    assert b"FAIL  document 1" in bad.stdout

    chain = run_cli(tmp_path, "verify-chain", "--expect-key", key_id)
    assert chain.returncode == 0 and b"VERIFIED" in chain.stdout
    head = run_cli(tmp_path, "head")
    assert head.returncode == 0 and b"sha256=" in head.stdout
    log = run_cli(tmp_path, "log")
    assert b"approved_by=ana@example.org" in log.stdout
    # the exported receipt is byte-identical to the one written by seal
    exp = run_cli(tmp_path, "export", "0")
    assert exp.stdout == (tmp_path / "receipt.json").read_bytes()
    wrong = run_cli(tmp_path, "verify", "receipt.json", "--expect-key", "ed25519:" + "0" * 32)
    assert wrong.returncode == 1


def test_cli_verify_with_evidence_and_json(tmp_path):
    (tmp_path / "p").write_bytes(b"p")
    (tmp_path / "o").write_bytes(b"o")
    assert run_cli(tmp_path, "seal", "--model", "m", "--prompt", "p", "--output", "o").returncode == 2  # no key yet
    run_cli(tmp_path, "init")
    assert run_cli(tmp_path, "seal", "--model", "m", "--prompt", "p", "--output", "o", "--salted").returncode == 0
    res = run_cli(tmp_path, "verify", "--seq", "0", "--evidence", "--json")
    assert res.returncode == 0, res.stdout.decode()
    rep = json.loads(res.stdout)
    assert rep["ok"] and not rep["issuer_pinned"] and rep["warnings"]


def test_demo_command(tmp_path):
    res = run_cli(tmp_path, "demo", "--dir", str(tmp_path / "demo"))
    assert res.returncode == 0, res.stdout.decode() + res.stderr.decode()
    out = res.stdout.decode()
    assert "VERIFIED" in out and "FAILED" in out and "worked as expected" in out
