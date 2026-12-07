"""Seal every answer from an OpenAI client. Run: python wrap_openai.py (needs OPENAI_API_KEY)."""

import probum
from openai import OpenAI

client = probum.wrap(OpenAI(), approved_by="analyst@example.org", policy="ai-use-v1")

reply = client.chat.completions.create(
    model="gpt-5",
    messages=[{"role": "user", "content": "Is a second price increase in one year allowed under clause 7?"}],
)
print(reply.choices[0].message.content)
print("receipt", client.probum_last_receipt["seq"])
