# Receipt format `probum/0.1`

This document is enough to write an independent verifier in any language. [Português](formato.md)

## 1. The receipt

A receipt is a JSON object with these fields. All are required; values may be `null` where noted.

| Field | Type | Meaning |
|---|---|---|
| `format` | string | Always `"probum/0.1"` for this version. |
| `seq` | integer | Position in the chain, starting at `0`. |
| `prev` | string or null | Receipt id of the previous receipt (lowercase hex SHA-256); `null` for `seq` 0. |
| `issued_at` | string | UTC time, `YYYY-MM-DDTHH:MM:SSZ`, from the issuer's clock. |
| `model` | object | `provider`, `name` (as requested), `version` (as reported by the provider). Each string or null. |
| `prompt` | commitment | Commitment to the exact prompt bytes. |
| `documents` | array of commitments | One per document given to the model. May include `label` (a file name). May be empty. |
| `output` | commitment | Commitment to the exact answer bytes. |
| `approved_by` | string or null | Who approved using the answer. A statement signed by the issuer. |
| `policy` | object or null | `id` (string or null), and optionally the commitment fields for the policy text. |
| `signer` | object | `alg` = `"ed25519"`, `key` = raw 32-byte public key in base64url without padding, `key_id`. |
| `sig` | string | Ed25519 signature, base64url without padding. |

A **commitment** is an object with:

- `sha256`: lowercase hex SHA-256 of the content; or, when `"salted": true` is present, SHA-256 of
  `salt || content`, where `salt` is 32 random bytes that are **not** in the receipt. Salts are kept with the
  originals (in an "openings" file) and given only to whoever must verify.

`key_id` is `"ed25519:"` followed by the first 32 hex characters of SHA-256 of the raw public key. It is what the
issuer publishes so verifiers can pin it.

## 2. Canonical bytes

Signatures and ids are computed over the **canonical bytes** of a JSON value:

1. object keys sorted by code point (all keys in this format are ASCII);
2. no whitespace; separators `,` and `:`;
3. strings encoded as UTF-8, with no `\u` escaping beyond what JSON requires (`"`, `\`, control characters);
4. only objects, arrays, strings, integers, `true`, `false` and `null`. **No floating-point numbers.**

This matches RFC 8785 (JCS) for every value the format allows.

## 3. Signature and id

- **Signing payload** = canonical bytes of the receipt **without** the `sig` field.
- `sig` = Ed25519 signature of the signing payload.
- **Receipt id** = lowercase hex SHA-256 of the canonical bytes of the **complete** receipt, `sig` included.

An exported receipt file (`probum export N`) contains exactly the canonical bytes, with no trailing newline, so
`sha256sum receipt.json` prints the receipt id. That is also the file that gets timestamped.

## 4. The chain

`chain.jsonl` holds one receipt per line, canonical bytes followed by `\n` (LF, never CRLF), oldest first. A chain is
valid when, for every line *n* (from 0):

- the receipt's signature is valid;
- `seq == n`;
- `prev` is `null` for *n* = 0 and the receipt id of line *n − 1* otherwise;
- every receipt has the same `key_id` (and, if pinned, the expected one).

`issued_at` should not go backwards; a verifier reports it as a warning, since it comes from the issuer's clock.

The chain cannot show on its own that receipts were removed **from its end**. Compare the head (the id of the last
receipt) with an anchor or with a copy received earlier.

## 5. Anchors

An anchor is an OpenTimestamps proof (`.ots`) of the exported head receipt file. Probum stores it next to the
chain, in `anchors/`, as `<seq>-<id prefix>.json` (the receipt) and `<seq>-<id prefix>.json.ots` (the proof). Anchors
never modify a receipt. Only the 32-byte receipt id is sent to the calendars.

To check one independently with the OpenTimestamps client: `ots upgrade file.json.ots`, then
`ots verify file.json.ots`. Because every receipt points to the one before it, anchoring the head timestamps the whole
chain up to it.

## 6. Verifying a receipt, step by step

1. Parse the receipt. Recompute the signing payload and check `sig` with `signer.key`.
2. Check that `signer.key_id` matches `signer.key`, and that it equals the issuer's published key id.
3. For each original you hold (prompt, answer, documents, policy text), compute SHA-256 (with the salt if the
   commitment is salted) and compare.
4. Optionally check that the receipt id appears in the issuer's chain, and that an anchor covers it.

## 7. Test vector

Private key seed (hex): `000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f`

| Input | Bytes (UTF-8) |
|---|---|
| prompt | `Can the supplier raise prices twice in the same year?` |
| document `contract.txt` | `Clause 7. Price adjustment at most once every 12 months.` |
| answer | `No. Clause 7 allows one adjustment every 12 months.` |

Other fields: `seq` 0, `prev` null, `issued_at` `2026-12-07T12:00:00Z`, model `example` / `example-model` /
`example-model-2026-11`, `approved_by` `procurement.lead@example.org`, policy id `procurement-ai-use-v2`.

Expected:

```
key_id      ed25519:56475aa75463474c0285df5dbf2bcab7
public key  A6EHv_POEL4dcN0Y50vAmWfk1jCbpQ1fHdyGZBJVMbg
prompt      5c30477783e1969d130299c663c46defa798afbda1ed08c308d2a17f3c3b7155
document    dfeefcfece5bda23bf8f0b55aa745b3869114ca56492746e02b36f3014915b84
answer      a17f5e9bad12b60b99da32ccb70d99c295e521f9179ccea550fb55240b0931a8
sig         CpY5y21H0E2b9Eb40DX3U-fE_MW453jJpjgYK5MyxE6FzTeybCiS7osO0LVj5WigtJXsmyQqpY4xo21SMkbyBg
receipt id  679a2078f7dd4635a162e80f517d1939552a1656b1552bfb331bdd47f00e57a6
```

The full receipt and its canonical bytes are in [`tests/vectors/v0.1.json`](../tests/vectors/v0.1.json).

## 8. Room to grow

Verifiers must reject a `format` they do not know. Planned for later versions, as new optional fields: a signature
from the model provider over its response, individual approver signatures, and key rotation records.
