"""One-line wrapper for Anthropic and OpenAI Python clients.

    client = probum.wrap(Anthropic(), approved_by="ana@example.org", policy="credit-v3")

Sealed, sync or async: ``messages.create`` and ``beta.messages.create`` (Anthropic),
``chat.completions.create`` and ``responses.create`` (OpenAI). ``with_options(...)``
keeps the wrapper. Everything else goes straight to the client; the helpers that
would bypass sealing (``messages.stream``, ``.parse``, ``with_raw_response``,
``with_streaming_response``) work as usual but warn that no receipt is made.

Documents and the policy file are read before the request is sent, so a bad
path fails early. If sealing fails after the provider answered, ``SealError`` is
raised with the response attached (``err.response``), so nothing is lost.

Per call you may add ``probum={"documents": [...], "approved_by": ..., "policy": ...}``;
that argument is removed before the request is sent.

What gets hashed:
  prompt  = the request arguments as stable JSON (model, system, messages, tools, ...)
  output  = the response as JSON (``model_dump()`` when available)
The exact bytes are kept in the store's evidence folder so the receipt can be
checked later. Streaming calls (``stream=True``) are passed through without a
receipt, with a warning: seal the final text yourself with ``Store.seal``.
"""

from __future__ import annotations

import inspect
import warnings
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple, Union

from . import NAME
from ._canon import stable_json_bytes
from .store import Store, open_store

_TARGETS = {
    ("messages", "create"): "anthropic",
    ("beta", "messages", "create"): "anthropic",
    ("chat", "completions", "create"): "openai",
    ("responses", "create"): "openai",
}
_PREFIXES = {path[:i] for path in _TARGETS for i in range(1, len(path))}
_UNSEALED = {"stream", "parse", "with_raw_response", "with_streaming_response"}


class SealError(RuntimeError):
    """The provider answered but the receipt could not be written. The answer is in ``.response``."""

    def __init__(self, message: str, response: Any):
        super().__init__(message)
        self.response = response

DocInput = Union[str, Path, bytes, Tuple[str, bytes]]


def _to_jsonable(obj: Any) -> Any:
    for attr in ("model_dump", "to_dict", "dict"):
        fn = getattr(obj, attr, None)
        if callable(fn):
            try:
                return fn()
            except TypeError:
                continue
    return obj


def _read_docs(docs: Optional[Iterable[DocInput]]) -> List[Tuple[Optional[str], bytes]]:
    out: List[Tuple[Optional[str], bytes]] = []
    for doc in docs or []:
        if isinstance(doc, tuple):
            out.append((doc[0], doc[1]))
        elif isinstance(doc, (bytes, bytearray)):
            out.append((None, bytes(doc)))
        else:
            path = Path(doc)
            out.append((path.name, path.read_bytes()))
    return out


def _detect_provider(client: Any) -> str:
    module = type(client).__module__.split(".")[0]
    return module if module in ("anthropic", "openai") else "unknown"


class _Sealer:
    def __init__(self, store: Store, defaults: Dict[str, Any]):
        self.store = store
        self.defaults = defaults
        self.last_receipt: Optional[Dict[str, Any]] = None

    def prepare(self, extra: Dict[str, Any]) -> Dict[str, Any]:
        """Resolve options and read files before the request is sent."""
        opts = {**self.defaults, **(extra or {})}
        policy_text = opts.get("policy_text")
        if isinstance(policy_text, Path) or (isinstance(policy_text, str) and Path(policy_text).is_file()):
            policy_text = Path(policy_text).read_bytes()
        elif isinstance(policy_text, str):
            policy_text = policy_text.encode("utf-8")
        opts["policy_text"] = policy_text
        opts["documents"] = _read_docs(opts.get("documents"))
        return opts

    def seal(self, provider: str, kwargs: Dict[str, Any], opts: Dict[str, Any], response: Any) -> Dict[str, Any]:
        try:
            body = _to_jsonable(response)
            version = body.get("model") if isinstance(body, dict) else getattr(response, "model", None)
            receipt = self.store.seal(
                model={"provider": provider, "name": kwargs.get("model"), "version": version},
                prompt=stable_json_bytes(kwargs),
                output=stable_json_bytes(body),
                documents=opts["documents"],
                approved_by=opts.get("approved_by"),
                policy_id=opts.get("policy"),
                policy_text=opts["policy_text"],
                salted=bool(opts.get("salted", False)),
                keep_evidence=bool(opts.get("keep_evidence", True)),
            )
        except Exception as exc:
            raise SealError(f"{NAME}: the answer arrived but could not be sealed: {exc}", response) from exc
        self.last_receipt = receipt
        return receipt


class _Proxy:
    def __init__(self, target: Any, path: Tuple[str, ...], sealer: _Sealer, provider: str):
        object.__setattr__(self, "_target", target)
        object.__setattr__(self, "_path", path)
        object.__setattr__(self, "_sealer", sealer)
        object.__setattr__(self, "_provider", provider)

    @property
    def probum_last_receipt(self) -> Optional[Dict[str, Any]]:
        return self._sealer.last_receipt

    @property
    def probum_store(self) -> Store:
        return self._sealer.store

    def __getattr__(self, name: str) -> Any:
        value = getattr(self._target, name)
        path = self._path + (name,)
        if path in _TARGETS and callable(value):
            return self._wrap_call(value, _TARGETS[path] if self._provider == "unknown" else self._provider)
        if path in _PREFIXES:
            return _Proxy(value, path, self._sealer, self._provider)
        if name == "with_options" and not self._path and callable(value):
            sealer, provider = self._sealer, self._provider

            def with_options(*args: Any, **kwargs: Any) -> "_Proxy":
                return _Proxy(value(*args, **kwargs), (), sealer, provider)

            return with_options
        if name in _UNSEALED and (self._path in _PREFIXES or not self._path):
            warnings.warn(f"{NAME}: '{'.'.join(path)}' is not sealed; no receipt will be made", stacklevel=2)
        return value

    def __setattr__(self, name: str, value: Any) -> None:
        setattr(self._target, name, value)

    def _wrap_call(self, fn: Any, provider: str) -> Any:
        sealer = self._sealer

        def call(*args: Any, **kwargs: Any) -> Any:
            extra = kwargs.pop(NAME, None) or {}
            if args:
                raise TypeError(f"{NAME}.wrap supports keyword arguments only")
            if kwargs.get("stream"):
                warnings.warn(
                    f"{NAME}: streaming responses are not sealed; seal the final text with Store.seal",
                    stacklevel=2,
                )
                return fn(**kwargs)
            opts = sealer.prepare(extra)  # read files before anything is sent
            result = fn(**kwargs)
            if inspect.isawaitable(result):

                async def finish() -> Any:
                    response = await result
                    sealer.seal(provider, kwargs, opts, response)
                    return response

                return finish()
            sealer.seal(provider, kwargs, opts, result)
            return result

        return call

    def __repr__(self) -> str:
        return f"<{NAME} wrapper around {self._target!r}>"


def wrap(
    client: Any,
    *,
    approved_by: Optional[str] = None,
    policy: Optional[str] = None,
    policy_text: Union[str, bytes, Path, None] = None,
    documents: Optional[Iterable[DocInput]] = None,
    store: Union[Store, str, Path, None] = None,
    salted: bool = False,
    keep_evidence: bool = True,
) -> Any:
    """Return ``client`` with every completion sealed into a local receipt chain."""
    if not isinstance(store, Store):
        store = open_store(store)
    defaults = {
        "approved_by": approved_by,
        "policy": policy,
        "policy_text": policy_text,
        "documents": list(documents) if documents else None,
        "salted": salted,
        "keep_evidence": keep_evidence,
    }
    return _Proxy(client, (), _Sealer(store, defaults), _detect_provider(client))
