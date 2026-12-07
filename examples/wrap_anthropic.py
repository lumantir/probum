"""Seal every answer from an Anthropic client. Run: python wrap_anthropic.py (needs ANTHROPIC_API_KEY)."""

import probum
from anthropic import Anthropic

client = probum.wrap(Anthropic(), approved_by="analyst@example.org", policy="ai-use-v1")

reply = client.messages.create(
    model="claude-sonnet-5-5",
    max_tokens=400,
    messages=[{"role": "user", "content": "Summarise clause 7 of the attached contract in one sentence."}],
    probum={"documents": ["contract.txt"]},
)
print(reply.content[0].text)
print("receipt", client.probum_last_receipt["seq"], "signed by", client.probum_last_receipt["signer"]["key_id"])
