# A receipt for every answer

### Why a decision made with AI needs proof that can be checked by someone who does not trust you

*Lumantir · design paper · draft of 7 December 2026*

---

## 1. The meeting two years later

A city cancels a supply contract. The decision rests on a legal review, and part of that review was written by a
language model: an analyst pasted the contract into a chat window, asked whether the supplier had breached the price
clause, read the answer, agreed with it and forwarded it to the director. The director signed.

Two years later the supplier sues. The city's lawyer is asked a simple set of questions. Which model gave that
analysis? Which version? What exactly was it asked? Which version of the contract did it read, the signed one or the
draft with the old clause? Who decided the answer was good enough to act on, and under which internal rule?

Nobody knows. The chat history belongs to a personal account that no longer exists. The analyst has left. The model
has been replaced twice. The director remembers "an AI report". The city can still argue that the decision was right,
but it can no longer show how it was made.

This is not an exotic case. It is what happens by default today in hospitals, banks, courts, newsrooms and public
offices. AI answers are moving into decisions faster than anyone is keeping records of them. When the decision is
challenged, and important decisions always are, the institution finds that the most important input left no trace it
can stand behind.

## 2. The thesis

> **A decision made with AI and no receipt is a decision nobody can defend.**

Defending a decision does not require showing that the AI was right. It requires showing what was asked, what came
back, what it was based on, when, and who took responsibility for using it. These are facts about the process, not
opinions about the answer. They can be recorded at the moment the answer is used, cheaply, in a way that anyone can
check later without having to trust the institution that recorded them.

Probum is an open tool that does exactly that. For every AI answer used in a decision it writes a receipt: a small,
signed record that commits to the prompt, the documents, the answer, the model, the time, the approver and the policy.
It does this on the institution's own machine. It needs no account, no server of ours and no network.

## 3. What a receipt is

A receipt is a short JSON document. It contains:

- **the model**: who served it, the name that was requested and the exact version the provider reported back;
- **a hash of the prompt**, of **each document** given to the model, and of **the answer**;
- **the time** it was issued;
- **who approved** using the answer;
- **which policy** the use falls under, optionally with a hash of the policy's text;
- **the hash of the previous receipt**;
- **a digital signature** over all of the above, made with a key that never leaves the institution.

It never contains the content itself. A hash is a fingerprint: a 64-character string computed from a file. The same
file always gives the same fingerprint, and changing a single byte gives a completely different one. You cannot
rebuild the file from the fingerprint. A receipt can therefore travel to an auditor, a court or the press without
revealing a single word of the patient record, the contract or the answer.

The originals stay where they already are, under the institution's own retention rules. Probum can keep exact copies
of what it hashed in a local folder, because a receipt is only useful if someone can later present the originals and
show that they match.

## 4. Three properties

**Integrity.** Anyone holding the receipt and the original files can recompute the fingerprints. If the contract
presented in court differs from the contract the model read, even by one character, the check fails. If someone edits
the receipt to change the approver or the model version, the signature no longer matches.

**Order.** Each receipt carries the fingerprint of the one before it, so receipts form a chain. Removing a receipt from
the middle, inserting one later or swapping two of them breaks the chain at that point, and verification says where.

**Time, when anchored.** The time written in a receipt comes from the issuer's own clock, so on its own it is a claim.
To turn it into proof, Probum can send the fingerprint of the newest receipt, 32 bytes and nothing else, to public
OpenTimestamps calendars. They fold it into a Bitcoin transaction within hours. From then on, anyone can prove that the
whole chain up to that receipt existed no later than that block, using open software and no trust in us or in the
institution. This step is optional and runs only when someone asks for it. Without a network, Probum prints a line
with the chain's fingerprint that can be published anywhere the institution does not control: a public repository, a
notice to the auditor, a registered letter.

## 5. Checking without trusting

The point of a receipt is that the person checking it does not have to believe the person who issued it. Probum
separates two questions that are often confused.

The first is whether the receipt is internally consistent: do the signature, the fingerprints and the links all hold?
Anyone can answer this with the receipt alone.

The second is who signed it. A forger can create a new key and a perfect-looking chain in seconds. That is why each
institution publishes a short key identifier once, somewhere public and hard to change quietly: its website, its
annual report, a contract annex. A verifier passes that identifier to `probum verify --expect-key`, and a receipt
signed by any other key is rejected. Without the identifier, Probum still checks the receipt but says plainly that it
cannot tell who issued it.

Verification is a command, a library call or a tool call from an AI assistant. It runs on the verifier's own machine,
needs only the receipt, the originals and the key identifier, and gives a clear pass or fail for each part.

## 6. Where it fits

Probum is meant to disappear into existing work.

- **One line around an API client.** `client = probum.wrap(Anthropic(), approved_by=..., policy=...)` keeps the
  client's usual behaviour and leaves a receipt for every completion. The same works for OpenAI clients, sync or
  async.
- **One command after the fact.** `probum seal --prompt ... --doc ... --output ...` seals files an analyst already has.
- **One tool inside an assistant.** As an MCP server, Probum offers "seal this answer" to any compatible assistant, so
  the person using the answer can seal it at the moment they decide to rely on it.

It is light enough for any laptop. Its only dependency is a standard cryptography library. Keys, chains and copies
stay in a folder the institution controls.

## 7. What a receipt does not prove

A receipt is valuable only if it is honest about its limits. These are Probum's.

**It does not prove the answer was right.** A receipt proves which answer was used, on what basis and when. A wrong
answer with a perfect receipt is still wrong. What changes is that the error can be traced, discussed and corrected
on the basis of facts, instead of memories.

**It does not prove the model really said it.** Providers do not sign their outputs today. A receipt records what the
institution states it received, fixed at a point in time. If an employee typed the "AI answer" themselves and sealed
it, the receipt would faithfully seal a lie. The wrapper narrows this gap by sealing the exact request and response at
the moment of the call. Closing it would need providers to sign responses, and Probum's format leaves room for that
signature when they do.

**The clock is the issuer's until an anchor exists.** Before anchoring, the institution could in principle rebuild its
whole chain with different times. After anchoring, it cannot rewrite anything before the anchored point without the
mismatch being visible. Institutions that need strong proof of time should anchor on a schedule, for example daily.

**Cutting the end of a chain is invisible on its own.** If the newest receipts are deleted, what remains is still a
valid, shorter chain. Anchors, and copies of the chain fingerprint held by others, are what make truncation
detectable.

**"Approved by" is a statement, not a second signature.** In this version the approver's name is part of what the
institution signs, not a signature by the approver personally. With the one-line wrapper it is set before each answer exists, so it names who is accountable for that use
under the policy rather than recording a review of each answer. Individual approver keys are planned.

**Short answers can be guessed.** If the answer is "yes", anyone can compute the fingerprint of "yes" and compare. For
short or predictable content, Probum offers salted fingerprints: a random value mixed into each hash, kept with the
originals and shown only to whoever must verify.

**A stolen key signs anything.** The key file should be protected with a passphrase, backed up, and replaced if
exposed. Publishing a new key identifier means receipts from the old key need to be read in the light of when it was
retired.

**It is not legal advice or certification.** A receipt is evidence. Whether it satisfies a particular law, audit
standard or court depends on rules Probum does not decide.

## 8. What an institution must do

The tool can only support practices that the institution adopts. Four of them matter most:

1. **Seal at the point of use.** The receipt is made when a person decides to rely on an answer, not reconstructed
   later.
2. **Publish the key identifier** in a place the institution cannot quietly edit, and keep a record of key changes.
3. **Keep the originals** for as long as the decision can be challenged, under the institution's own retention rules.
4. **Anchor regularly**, or publish the chain fingerprint somewhere outside the institution's control.

## 9. Why this should be open

A receipt that only its issuer's software can read is not evidence; it is another promise. The format is a short,
documented JSON structure with a fixed rule for turning it into bytes, so any developer can write an independent
verifier in an afternoon. The code is MIT-licensed. The anchoring uses a public, open timestamping system that charges
the user nothing. Nothing in the process runs on a Lumantir server, and nothing about the institution's work reaches
us.

This is the same principle we apply across our work on institutional AI: the institution should be able to prove, to
anyone, what its AI did, without depending on the goodwill of any provider, including us.

## 10. Back to the meeting

Replay the lawsuit with receipts in place. The lawyer opens the chain and finds receipt 4,812. It shows the model and
the exact version reported by the provider, the fingerprint of the contract the model read, the fingerprint of the
answer, the analyst who approved it and the policy in force. The lawyer presents the signed contract; the fingerprint
matches. The supplier's lawyer presents the draft with the old clause; it does not. The chain was anchored the same
evening, so the date is not a matter of opinion.

The decision may still be argued on its merits. That is how it should be. What can no longer be argued is what
happened.

---

*Probum is open source under the MIT licence. Code, format and issues: github.com/lumantir/probum.*

*Support this work: [lumantir.com/en/donate](https://lumantir.com/en/donate/)*
