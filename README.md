<p align="center"><img src="https://raw.githubusercontent.com/lumantir/.github/main/assets/olho.gif" width="88" alt="Lumantir"></p>

<h1 align="center">Probum</h1>
<p align="center"><b>A verifiable receipt for every AI answer used in a decision.</b><br>Signed on your machine, chained, checkable by anyone. By Lumantir.</p>

<p align="center"><a href="README.pt.md">Português</a> · <a href="MANIFESTO.md">Manifesto</a> · <a href="docs/thesis.md">Thesis</a> · <a href="docs/format.md">Format</a></p>

---

> A decision made with AI and no receipt is a decision nobody can defend.

When an AI answer feeds a decision (a contract cancelled, a claim denied, a patient referred), someone will later ask
what the model was asked, what it read, what it answered, which version it was, and who signed off. Probum records that
at the moment of use, as a small signed **receipt**. The receipt never contains the content; exact copies of what was
hashed stay in a local folder on your machine, unless you turn that off.

## What a receipt holds

```json
{
  "format": "probum/0.1",
  "seq": 4812,
  "prev": "3be1…",
  "issued_at": "2026-12-07T18:42:10Z",
  "model": {"provider": "anthropic", "name": "claude-…", "version": "claude-…-20261101"},
  "prompt":    {"sha256": "5c30…"},
  "documents": [{"label": "contract.pdf", "sha256": "dfee…"}],
  "output":    {"sha256": "a17f…"},
  "approved_by": "procurement.lead@city.example",
  "policy": {"id": "procurement-ai-use-v2"},
  "signer": {"alg": "ed25519", "key": "A6EH…", "key_id": "ed25519:5647…"},
  "sig": "CpY5…"
}
```

- **Hashes, never content.** The receipt can go to an auditor or a court without revealing a word.
- **Signed with Ed25519** using a key created and kept on your machine.
- **Append-only chain.** Each receipt carries the hash of the previous one; removing, inserting or reordering breaks it.
- **Optional public anchor.** One command timestamps the chain head on public OpenTimestamps calendars (only 32
  bytes leave). Works offline without it.
- **Open format** with a test vector: [docs/format.md](docs/format.md).

## Install

```
pip install probum
```

Python 3.9+. One dependency (`cryptography`). Nothing runs on our servers; there is no account.

## Use it

**Around an API client (one line):**

```python
import probum
from anthropic import Anthropic          # or: from openai import OpenAI

client = probum.wrap(Anthropic(), approved_by="ana@city.example", policy="procurement-ai-use-v2")

answer = client.messages.create(
    model="claude-…",
    max_tokens=800,
    messages=[{"role": "user", "content": "Can the supplier raise prices twice a year?"}],
    probum={"documents": ["contract.pdf"]},   # optional, removed before the request is sent
)
print(client.probum_last_receipt["seq"])
```

Sealed, sync or async: `messages.create` (Anthropic), `chat.completions.create` and `responses.create` (OpenAI), also
through `with_options(...)`. Streaming, `.parse`, `.stream` and the raw-response helpers still work but warn that no
receipt is made. The exact request and response bytes are kept in `.probum/evidence/` so the receipt can be checked
later (`keep_evidence=False` to turn that off). Documents are read before the request is sent; if sealing fails after
the answer arrives, `probum.SealError` is raised with the answer in `err.response`.

With the wrapper, `approved_by` names who is accountable for that use under the policy. It is set before each answer
exists, so it is not a review of each answer; for that, seal with the CLI or MCP at the moment someone approves.

**From the command line:**

```
probum init                                   # creates .probum/ and your signing key; prints your key id
probum seal --model claude-… --prompt prompt.txt --doc contract.pdf --output answer.txt \
            --approved-by ana@city.example --policy procurement-ai-use-v2 --out receipt.json
probum verify receipt.json --prompt prompt.txt --doc contract.pdf --output answer.txt \
            --expect-key ed25519:5647…
probum verify-chain --expect-key ed25519:5647…
probum anchor                                 # optional, needs network
probum head                                   # offline: a line to publish anywhere
```

`verify` exits `0` when everything matches and `1` when anything does not. It prints `VERIFIED` only when the issuer's
key was pinned with `--expect-key`; otherwise `CONSISTENT (issuer not pinned)`. It also lists any original that was
not given and so not checked.

**From an AI assistant (MCP):**

```json
{"mcpServers": {"probum": {"command": "probum", "args": ["--store", "/path/to/.probum", "mcp"]}}}
```

Tools: `seal_answer` ("seal this answer"), `verify_receipt`, `chain_status`, `anchor_chain`.

## See it fail

```
probum demo
```

It seals an answer about a contract, checks it (`VERIFIED`), changes **one byte** of the contract ("12 months" becomes
"14 months") and checks again (`FAILED`, pointing at the document).

## Checking without trusting the issuer

Anyone can verify a receipt with the receipt, the original files and the issuer's **key id**. Institutions publish
their key id once, somewhere public (website, annual report, contract annex). Without `--expect-key`, Probum still
checks consistency but warns that it cannot tell who signed.

## What it does not prove

It proves **integrity and time, not truth**. A receipt shows which answer was used, on what basis and when; it does not
show the answer was right, nor that the model really produced it (providers do not sign their responses yet). Before a
chain is anchored, its times come from the issuer's clock, and cutting receipts from its end is invisible. Short
answers can be guessed from their hash unless you use `--salted`. `approved_by` is signed by the institution, not by
the approver personally. The full list is in the [thesis](docs/thesis.md#7-what-a-receipt-does-not-prove).

## The family

Probum is one of five open projects by Lumantir on who controls an institution's AI: **VelumOS** (what leaves),
**Dominium** (the diagnosis), **Capistrum** (what the agent does), **Probum** (what can be proved) and **Archivum**
(what stays).

## Support

Probum is MIT-licensed and runs entirely on your machine. If it is useful to you, you can support the work at
[lumantir.com/en/donate](https://lumantir.com/en/donate/).

## Development

```
pip install -e ".[test]"
pytest
```

---

<p align="center">
<a href="https://lumantir.com">lumantir.com</a> · <a href="https://lumantir.com/en/privacy">Privacy</a> · <a href="mailto:contact@lumantir.com">contact@lumantir.com</a> · MIT License
</p>
