"""The wrapper, tested with fake clients shaped like the Anthropic and OpenAI SDKs."""

import asyncio
import json

import pytest

import probum
from probum import verify_chain, verify_receipt


class FakeResponse:
    def __init__(self, model, text):
        self.model = model
        self.text = text

    def model_dump(self):
        return {"id": "resp_1", "model": self.model, "content": [{"type": "text", "text": self.text}]}


class _Messages:
    def __init__(self):
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if kwargs.get("stream"):
            return iter(["chunk"])
        return FakeResponse("fake-model-2026-10-01", "No. Clause 7.")


class FakeAnthropic:
    def __init__(self):
        self.messages = _Messages()
        self.api_key = "not-a-real-key"


class _Completions:
    def create(self, **kwargs):
        return FakeResponse("gpt-fake-2026-09", "Yes.")


class _Chat:
    completions = _Completions()


class _Responses:
    def create(self, **kwargs):
        return FakeResponse("gpt-fake-2026-09", "Maybe.")


class FakeOpenAI:
    chat = _Chat()
    responses = _Responses()


class _AsyncMessages:
    async def create(self, **kwargs):
        await asyncio.sleep(0)
        return FakeResponse("fake-model-async", "Async answer.")


class FakeAsyncAnthropic:
    messages = _AsyncMessages()


def test_anthropic_shape_one_line(store, tmp_path):
    doc = tmp_path / "contract.txt"
    doc.write_bytes(b"Clause 7. Once every 12 months.")
    client = probum.wrap(FakeAnthropic(), store=store, approved_by="ana@example.org", policy="p-1")
    resp = client.messages.create(
        model="fake-model",
        max_tokens=100,
        temperature=0.2,
        messages=[{"role": "user", "content": "Can prices rise twice a year?"}],
        probum={"documents": [doc]},
    )
    assert resp.text == "No. Clause 7."
    r = client.probum_last_receipt
    assert r["model"]["provider"] == "anthropic"
    assert r["model"]["name"] == "fake-model"
    assert r["model"]["version"] == "fake-model-2026-10-01"  # what the API reports, not only what was asked
    assert r["approved_by"] == "ana@example.org"
    assert r["policy"]["id"] == "p-1"
    assert r["documents"][0]["label"] == "contract.txt"
    # the probum argument never reaches the provider
    assert "probum" not in client._target.messages.calls[0]
    # evidence lets anyone re-check later
    ev = store.load_evidence(r["seq"])
    assert verify_receipt(r, prompt=ev["prompt"], output=ev["output"], documents=ev["documents"]).ok
    assert json.loads(ev["prompt"])["messages"][0]["content"] == "Can prices rise twice a year?"
    # other attributes pass straight through
    assert client.api_key == "not-a-real-key"


def test_openai_shapes(store):
    client = probum.wrap(FakeOpenAI(), store=store)
    client.chat.completions.create(model="gpt-fake", messages=[{"role": "user", "content": "hi"}])
    assert client.probum_last_receipt["model"]["provider"] == "openai"
    client.responses.create(model="gpt-fake", input="hi")
    assert client.probum_last_receipt["seq"] == 1
    assert verify_chain(store.raw_lines()).ok


def test_async_client(store):
    client = probum.wrap(FakeAsyncAnthropic(), store=store, approved_by="bo@example.org")

    async def go():
        return await client.messages.create(model="fake", max_tokens=5, messages=[])

    resp = asyncio.run(go())
    assert resp.text == "Async answer."
    assert client.probum_last_receipt["model"]["version"] == "fake-model-async"


def test_stream_passes_through_with_warning(store):
    client = probum.wrap(FakeAnthropic(), store=store)
    with pytest.warns(UserWarning, match="streaming"):
        out = client.messages.create(model="fake", max_tokens=5, messages=[], stream=True)
    assert list(out) == ["chunk"]
    assert store.last() is None


def test_no_evidence_option(store):
    client = probum.wrap(FakeAnthropic(), store=store, keep_evidence=False)
    client.messages.create(model="fake", max_tokens=5, messages=[])
    assert not store.evidence_path(0).exists()


def test_documents_read_before_the_request(store, tmp_path):
    fake = FakeAnthropic()
    client = probum.wrap(fake, store=store)
    with pytest.raises(FileNotFoundError):
        client.messages.create(model="fake", max_tokens=5, messages=[],
                               probum={"documents": [tmp_path / "missing.pdf"]})
    assert fake.messages.calls == []  # nothing was sent


def test_seal_failure_keeps_the_answer(store, monkeypatch):
    client = probum.wrap(FakeAnthropic(), store=store)

    def broken(**kw):
        raise OSError("disk full")

    monkeypatch.setattr(store, "seal", broken)
    with pytest.raises(probum.SealError) as info:
        client.messages.create(model="fake", max_tokens=5, messages=[])
    assert info.value.response.text == "No. Clause 7."


def test_with_options_keeps_sealing(store):
    class WithOptions(FakeAnthropic):
        def with_options(self, **kw):
            return WithOptions()

    client = probum.wrap(WithOptions(), store=store)
    client.with_options(timeout=5).messages.create(model="fake", max_tokens=5, messages=[])
    assert store.last()["seq"] == 0


def test_unsealed_helpers_warn(store):
    class Helpers(_Messages):
        def stream(self, **kw):
            return "streamed"

    class C:
        messages = Helpers()
        with_raw_response = "raw"

    client = probum.wrap(C(), store=store)
    with pytest.warns(UserWarning, match="not sealed"):
        assert client.messages.stream(model="x") == "streamed"
    with pytest.warns(UserWarning, match="not sealed"):
        assert client.with_raw_response == "raw"
    assert store.last() is None
