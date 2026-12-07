import pytest

from probum import Store


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "store")
    s.init()
    return s


def _seal_sample(store, n=0, **kw):
    params = dict(
        model={"provider": "test", "name": "m", "version": "m-1"},
        prompt=f"prompt {n}".encode(),
        output=f"answer {n}".encode(),
        documents=[("contract.txt", f"contract body {n}".encode())],
        approved_by="ana@example.org",
        policy_id="policy-v1",
    )
    params.update(kw)
    return store.seal(**params)


@pytest.fixture
def seal_sample():
    """seal_sample(store, n=0, **overrides) -> receipt"""
    return _seal_sample
