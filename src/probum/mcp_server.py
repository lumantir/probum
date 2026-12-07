"""A small MCP server over stdio ("seal this answer"), with no extra dependencies.

Run it with ``probum mcp``. Register it in an MCP client, for example::

    {"mcpServers": {"probum": {"command": "probum", "args": ["--store", "/path/.probum", "mcp"]}}}

Tools: seal_answer, verify_receipt, chain_status, anchor_chain.
Everything is written to the local store; the only network use is anchor_chain,
which sends one hash to public timestamp calendars when asked.
"""

from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path
from typing import Any, BinaryIO, Dict, List, Optional

from . import NAME, __version__
from .anchor import anchor_head
from .receipt import receipt_id
from .store import Store, open_store
from .verify import verify_chain, verify_receipt

PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "seal_answer",
        "title": "Seal this answer",
        "description": (
            "Create a signed receipt for an AI answer used in a decision. The receipt stores only hashes of the "
            "prompt, the documents and the answer, plus the model, time, approver and policy. It is appended to a "
            "local chain. Returns the receipt id and sequence number."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string", "description": "The exact prompt or question sent to the model."},
                "answer": {"type": "string", "description": "The exact answer that will be used."},
                "model": {"type": "string", "description": "Model name, e.g. the id reported by the API."},
                "provider": {"type": "string", "description": "Who served the model (e.g. anthropic, openai, local)."},
                "model_version": {"type": "string", "description": "Exact version or snapshot, if known."},
                "approved_by": {"type": "string", "description": "Person who approved using this answer."},
                "policy": {"type": "string", "description": "Identifier of the policy this use follows."},
                "documents": {
                    "type": "array",
                    "description": "Documents given to the model, as text.",
                    "items": {
                        "type": "object",
                        "properties": {"label": {"type": "string"}, "text": {"type": "string"}},
                        "required": ["text"],
                    },
                },
                "document_paths": {
                    "type": "array",
                    "description": "Paths of document files on this machine that were given to the model.",
                    "items": {"type": "string"},
                },
                "salted": {"type": "boolean", "description": "Salt the hashes (for short, guessable answers)."},
            },
            "required": ["prompt", "answer", "model"],
        },
    },
    {
        "name": "verify_receipt",
        "title": "Verify a receipt",
        "description": (
            "Check one receipt: its signature, and that the prompt, answer and documents match. If no text is "
            "given, the originals kept in the local evidence folder are used."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "seq": {"type": "integer", "description": "Receipt number in the chain."},
                "prompt": {"type": "string"},
                "answer": {"type": "string"},
                "expect_key": {"type": "string", "description": "The issuer's published key id, to pin who signed."},
            },
            "required": ["seq"],
        },
    },
    {
        "name": "chain_status",
        "title": "Check the whole chain",
        "description": "Verify every receipt and link in the local chain and return its head hash and size.",
        "inputSchema": {"type": "object", "properties": {"expect_key": {"type": "string"}}},
    },
    {
        "name": "anchor_chain",
        "title": "Anchor the chain head publicly",
        "description": (
            "Send the chain head hash (32 bytes, nothing else) to public OpenTimestamps calendars and save the "
            "proof next to the chain. Needs network; sealing never depends on it."
        ),
        "inputSchema": {"type": "object", "properties": {}},
    },
]


class Server:
    def __init__(self, store: Store):
        self.store = store

    # -- tools -----------------------------------------------------------------
    def tool_seal_answer(self, args: Dict[str, Any]) -> Dict[str, Any]:
        docs = [(d.get("label"), str(d["text"]).encode("utf-8")) for d in args.get("documents") or []]
        for p in args.get("document_paths") or []:
            path = Path(p)
            docs.append((path.name, path.read_bytes()))
        receipt = self.store.seal(
            model={
                "provider": args.get("provider"),
                "name": args["model"],
                "version": args.get("model_version"),
            },
            prompt=str(args["prompt"]).encode("utf-8"),
            output=str(args["answer"]).encode("utf-8"),
            documents=docs,
            approved_by=args.get("approved_by"),
            policy_id=args.get("policy"),
            salted=bool(args.get("salted", False)),
        )
        return {
            "sealed": True,
            "seq": receipt["seq"],
            "receipt_id": receipt_id(receipt),
            "key_id": receipt["signer"]["key_id"],
            "issued_at": receipt["issued_at"],
            "receipt": receipt,
        }

    def tool_verify_receipt(self, args: Dict[str, Any]) -> Dict[str, Any]:
        seq = int(args["seq"])
        receipt = self.store.get(seq)
        given = {k: args[k] for k in ("prompt", "answer") if args.get(k) is not None}
        try:
            evidence = self.store.load_evidence(seq)
        except Exception:
            evidence = {}
        report = verify_receipt(
            receipt,
            prompt=given["prompt"].encode("utf-8") if "prompt" in given else evidence.get("prompt"),
            output=given["answer"].encode("utf-8") if "answer" in given else evidence.get("output"),
            documents=None if given else evidence.get("documents"),
            openings=evidence.get("openings"),
            expect_key=args.get("expect_key"),
        )
        return report.to_json()

    def tool_chain_status(self, args: Dict[str, Any]) -> Dict[str, Any]:
        return verify_chain(self.store.raw_lines(), expect_key=args.get("expect_key")).to_json()

    def tool_anchor_chain(self, args: Dict[str, Any]) -> Dict[str, Any]:
        res = anchor_head(self.store)
        return {
            "seq": res.seq,
            "head": res.head,
            "proof": str(res.proof_file) if res.proof_file else None,
            "calendars": res.calendars_ok,
            "errors": res.errors,
        }

    # -- protocol ----------------------------------------------------------------
    def handle(self, msg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        method = msg.get("method")
        mid = msg.get("id")
        if mid is None:  # notification
            return None
        try:
            if method == "initialize":
                asked = (msg.get("params") or {}).get("protocolVersion")
                version = asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0]
                result: Dict[str, Any] = {
                    "protocolVersion": version,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": NAME, "version": __version__},
                    "instructions": (
                        "Use seal_answer whenever an AI answer is about to be used in a decision. "
                        "The receipt holds hashes only and is signed with a key on this machine; exact copies of "
                        "the prompt, answer and documents are kept in the local store's evidence folder."
                    ),
                }
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                params = msg.get("params") or {}
                name = params.get("name")
                fn = getattr(self, f"tool_{name}", None)
                if name not in {t["name"] for t in TOOLS} or fn is None:
                    return _error(mid, -32602, f"unknown tool {name!r}")
                try:
                    data = fn(params.get("arguments") or {})
                    result = {
                        "content": [{"type": "text", "text": json.dumps(data, indent=2, ensure_ascii=False)}],
                        "structuredContent": data,
                        "isError": False,
                    }
                except Exception as exc:  # tool errors are results, not protocol errors
                    result = {"content": [{"type": "text", "text": f"{type(exc).__name__}: {exc}"}], "isError": True}
            else:
                return _error(mid, -32601, f"method not found: {method}")
        except Exception as exc:
            traceback.print_exc(file=sys.stderr)
            return _error(mid, -32603, str(exc))
        return {"jsonrpc": "2.0", "id": mid, "result": result}


def _error(mid: Any, code: int, message: str) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}


def serve(store: Optional[Store] = None, stdin: Optional[BinaryIO] = None, stdout: Optional[BinaryIO] = None) -> None:
    server = Server(store or open_store())
    rd = stdin or sys.stdin.buffer
    wr = stdout or sys.stdout.buffer
    for raw in rd:
        raw = raw.strip()
        if not raw:
            continue
        try:
            msg = json.loads(raw.decode("utf-8"))
        except Exception:
            reply: Optional[Dict[str, Any]] = _error(None, -32700, "parse error")
        else:
            if isinstance(msg, list):
                replies = [r for r in (server.handle(m) for m in msg) if r]
                if replies:
                    wr.write(json.dumps(replies, ensure_ascii=False).encode("utf-8") + b"\n")
                    wr.flush()
                continue
            reply = server.handle(msg)
        if reply is not None:
            wr.write(json.dumps(reply, ensure_ascii=False).encode("utf-8") + b"\n")
            wr.flush()
