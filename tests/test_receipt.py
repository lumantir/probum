import copy
import json

import pytest

from probum import FORMAT, build_receipt, digest, receipt_id, verify_receipt
from probum._canon import FormatError, canonical_bytes
from probum.keys import SigningKey



def test_canonical_bytes_fixed_vector():
    value = {"b": 1, "a": [True, None, "é"], "c": {"z": "x", "y": -2}}
    assert canonical_bytes(value) == '{"a":[true,null,"é"],"b":1,"c":{"y":-2,"z":"x"}}'.encode("utf-8")


def test_canonical_rejects_floats():
    with pytest.raises(FormatError):
        canonical_bytes({"t": 0.5})


def test_digest_known_value():
    assert digest(b"abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_receipt_holds_hashes_not_content(seal_sample, store):
    r = seal_sample(store, prompt=b"SECRET PROMPT", output=b"SECRET ANSWER",
                    documents=[("x.txt", b"SECRET DOCUMENT")])
    text = canonical_bytes(r).decode("utf-8")
    assert "SECRET" not in text
    assert r["format"] == FORMAT
    assert r["prompt"]["sha256"] == digest(b"SECRET PROMPT")
    assert r["model"] == {"provider": "test", "name": "m", "version": "m-1"}
    assert r["approved_by"] == "ana@example.org"
    assert r["policy"] == {"id": "policy-v1"}
    assert r["issued_at"].endswith("Z")


def test_verify_ok_with_originals(seal_sample, store):
    r = seal_sample(store)
    rep = verify_receipt(r, prompt=b"prompt 0", output=b"answer 0", documents=[b"contract body 0"],
                         expect_key=store.key.key_id)
    assert rep.ok, rep.to_json()
    assert rep.pinned


@pytest.mark.parametrize("field", ["prompt", "output", "documents"])
def test_one_byte_change_fails(seal_sample, store, field):
    r = seal_sample(store)
    originals = {"prompt": b"prompt 0", "output": b"answer 0", "documents": [b"contract body 0"]}
    if field == "documents":
        originals["documents"] = [b"contract body 1"]
    else:
        originals[field] = originals[field][:-1] + b"9"
    rep = verify_receipt(r, **originals)
    assert not rep.ok
    assert [c.name for c in rep.checks if not c.ok]


@pytest.mark.parametrize("path,value", [
    (("approved_by",), "someone.else@example.org"),
    (("model", "version"), "m-2"),
    (("policy", "id"), "policy-v0"),
    (("issued_at",), "2020-01-01T00:00:00Z"),
    (("output", "sha256"), "0" * 64),
])
def test_edited_receipt_field_breaks_signature(seal_sample, store, path, value):
    r = copy.deepcopy(seal_sample(store))
    target = r
    for p in path[:-1]:
        target = target[p]
    target[path[-1]] = value
    rep = verify_receipt(r)
    assert not rep.ok
    assert rep.checks[0].name == "signature" and not rep.checks[0].ok


def test_swapped_public_key_fails(seal_sample, store):
    r = copy.deepcopy(seal_sample(store))
    other = SigningKey.generate()
    r["signer"]["key"] = other.public_b64
    r["signer"]["key_id"] = other.key_id
    assert not verify_receipt(r).ok


def test_forged_receipt_with_new_key_is_caught_only_by_pinning(seal_sample, store):
    real = seal_sample(store)
    forger = SigningKey.generate()
    fake, _ = build_receipt(
        key=forger, seq=0, prev=None, model=real["model"], prompt=b"prompt 0", output=b"a different answer",
        approved_by=real["approved_by"], policy_id="policy-v1",
    )
    # internally consistent: signature checks out
    assert verify_receipt(fake, output=b"a different answer").ok
    assert verify_receipt(fake).warnings  # but it warns that the issuer is not pinned
    # pinned to the real issuer's published key id: rejected
    rep = verify_receipt(fake, expect_key=store.key.key_id)
    assert not rep.ok
    assert any(c.name == "issuer" and not c.ok for c in rep.checks)


def test_expect_key_accepts_bare_hex(seal_sample, store):
    r = seal_sample(store)
    bare = store.key.key_id.split(":", 1)[1].upper()
    assert verify_receipt(r, expect_key=bare).ok


def test_salted_receipt_needs_openings(seal_sample, store):
    r = seal_sample(store, output=b"yes", salted=True)
    assert r["output"]["salted"] is True
    assert r["output"]["sha256"] != digest(b"yes")  # not guessable from the receipt
    ev = store.load_evidence(r["seq"])
    assert verify_receipt(r, output=b"yes", openings=ev["openings"]).ok
    assert not verify_receipt(r, output=b"yes").ok
    assert not verify_receipt(r, output=b"no", openings=ev["openings"]).ok
    assert verify_receipt(r, documents=[b"contract body 0"], openings=ev["openings"]).ok


def test_policy_text_sealed(seal_sample, store):
    r = seal_sample(store, policy_text=b"Use AI only with human approval.")
    assert verify_receipt(r, policy=b"Use AI only with human approval.").ok
    assert not verify_receipt(r, policy=b"Use AI without limits.").ok


def test_receipt_id_is_hash_of_exported_file(seal_sample, store, tmp_path):
    r = seal_sample(store)
    out = store.export(0, tmp_path / "r.json")
    import hashlib
    assert hashlib.sha256(out.read_bytes()).hexdigest() == receipt_id(r)
    assert json.loads(out.read_bytes()) == r


def test_unknown_document_reported(seal_sample, store):
    r = seal_sample(store)
    rep = verify_receipt(r, documents=[b"contract body 0", b"something never used"])
    assert not rep.ok
    assert [c.ok for c in rep.checks if c.name.startswith("document")] == [True, False]


def test_missing_documents_are_a_warning_not_a_pass(seal_sample, store):
    r = seal_sample(store, documents=[("a", b"A"), ("b", b"B")])
    rep = verify_receipt(r, documents=[b"A"])
    assert rep.ok
    assert any("not provided" in w for w in rep.warnings)


def test_verdict_distinguishes_pinned_from_consistent(seal_sample, store):
    r = seal_sample(store)
    assert verify_receipt(r, prompt=b"prompt 0", expect_key=store.key.key_id).verdict == "VERIFIED"
    unpinned = verify_receipt(r, prompt=b"prompt 0")
    assert unpinned.ok and unpinned.verdict.startswith("CONSISTENT")
    assert any("not checked" in w and "answer" in w for w in unpinned.warnings)
    assert verify_receipt(r, prompt=b"other").verdict == "FAILED"
