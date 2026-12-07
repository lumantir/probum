import json
import threading

from probum import receipt_id, verify_chain
from probum._canon import canonical_bytes
from probum.keys import SigningKey
from probum.receipt import build_receipt



def _lines(store):
    return store.raw_lines()


def test_chain_links_and_verifies(seal_sample, store):
    rs = [seal_sample(store, i) for i in range(5)]
    assert [r["seq"] for r in rs] == list(range(5))
    assert rs[0]["prev"] is None
    for a, b in zip(rs, rs[1:]):
        assert b["prev"] == receipt_id(a)
    rep = verify_chain(_lines(store), expect_key=store.key.key_id)
    assert rep.ok, rep.to_json()
    assert rep.head == receipt_id(rs[-1])
    assert rep.count == 5
    assert store.head() == (4, receipt_id(rs[-1]))


def test_chain_file_uses_lf_and_canonical_lines(seal_sample, store):
    for i in range(3):
        seal_sample(store, i)
    raw = store.chain_path.read_bytes()
    assert b"\r\n" not in raw
    for line in raw.splitlines():
        assert canonical_bytes(json.loads(line)) == line


def _write(store, lines):
    store.chain_path.write_bytes(b"".join(ln + b"\n" for ln in lines))


def test_deleted_middle_entry_detected(seal_sample, store):
    for i in range(4):
        seal_sample(store, i)
    lines = _lines(store)
    del lines[1]
    _write(store, lines)
    rep = verify_chain(_lines(store))
    assert not rep.ok
    assert "removed" in rep.checks[-1].detail or "broken" in rep.checks[-1].detail


def test_reordered_entries_detected(seal_sample, store):
    for i in range(4):
        seal_sample(store, i)
    lines = _lines(store)
    lines[1], lines[2] = lines[2], lines[1]
    _write(store, lines)
    assert not verify_chain(_lines(store)).ok


def test_edited_entry_detected(seal_sample, store):
    for i in range(3):
        seal_sample(store, i)
    lines = _lines(store)
    r = json.loads(lines[1])
    r["approved_by"] = "mallory@example.org"
    lines[1] = canonical_bytes(r)
    _write(store, lines)
    rep = verify_chain(_lines(store))
    assert not rep.ok
    assert "signature" in rep.checks[-1].detail


def test_resigned_entry_by_other_key_detected(seal_sample, store):
    for i in range(3):
        seal_sample(store, i)
    lines = _lines(store)
    old = json.loads(lines[2])
    other = SigningKey.generate()
    forged, _ = build_receipt(key=other, seq=2, prev=old["prev"], model=old["model"], prompt=b"x", output=b"y")
    lines[2] = canonical_bytes(forged)
    _write(store, lines)
    rep = verify_chain(_lines(store))
    assert not rep.ok
    assert "different key" in rep.checks[-1].detail


def test_wrong_pinned_key_fails_whole_chain(seal_sample, store):
    seal_sample(store)
    rep = verify_chain(_lines(store), expect_key=SigningKey.generate().key_id)
    assert not rep.ok


def test_truncation_is_not_detectable_without_anchor_and_says_so(seal_sample, store):
    for i in range(3):
        seal_sample(store, i)
    lines = _lines(store)[:-1]
    rep = verify_chain(lines)
    assert rep.ok  # honest limit: cutting the tail leaves a valid shorter chain
    assert any("cut from its end" in w for w in rep.warnings)


def test_empty_chain_fails(seal_sample, store):
    assert not verify_chain([]).ok


def test_concurrent_seals_keep_chain_unbroken(seal_sample, store):
    errors = []

    def worker(k):
        try:
            for i in range(5):
                seal_sample(store, k * 100 + i)
        except Exception as exc:  # pragma: no cover
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(k,)) for k in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    rep = verify_chain(_lines(store))
    assert rep.ok, rep.to_json()
    assert rep.count == 20


def test_key_is_never_overwritten(seal_sample, store):
    kid = store.key.key_id
    store.init()
    from probum import Store

    assert Store(store.root).key.key_id == kid


def test_key_with_passphrase(seal_sample, tmp_path, monkeypatch):
    from probum import Store

    monkeypatch.setenv("PROBUM_KEY_PASSPHRASE", "correct horse")
    s = Store(tmp_path / "s")
    s.init()
    assert b"ENCRYPTED" in s.key_path.read_bytes()
    seal_sample(s)
    monkeypatch.delenv("PROBUM_KEY_PASSPHRASE")
    import pytest

    with pytest.raises(ValueError):
        Store(tmp_path / "s").key
