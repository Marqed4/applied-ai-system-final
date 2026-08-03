# Model Card / Responsible AI Reflection

Study Notes RAG Bot. See [README.md](README.md) for setup, architecture, and testing
details. This document covers the responsible AI reflection only.

## Limitations and Biases

- **Small, single-user corpus.** The vector store is a flat JSON file compared with
  brute-force cosine similarity. It works fine for one person's notes but was never
  tested at a scale where this would matter, and it is not built to.
- **Fixed similarity threshold (0.5).** The guardrail that decides "answer" versus
  "not found in notes" is a single hardcoded number tuned by eye against six sample
  chunks. It has not been validated against a broader set of phrasings, so it will
  likely misfire (both false refusals and false confident answers) on notes written in
  a different style or vocabulary than the sample biology notes.
- **Naive chunking.** Notes are split by paragraph with a simple character-length
  fallback. Nothing prevents a chunk boundary from cutting a fact in half, which would
  make it retrievable but incomplete.
- **Single provider, single embedding space.** Everything depends on Gemini's
  embedding and generation models. Bias or blind spots in that model's training data
  become blind spots in this system, and there is no fallback if Gemini's API changes
  or is unavailable.
- **Grounding is enforced by a similarity threshold, not by verifying the generated
  answer against the source text.** The prompt instructs the model to answer only from
  context, and the guardrail blocks generation when retrieval is weak, but nothing
  checks the generated answer itself for hallucinated details beyond what the
  retrieved chunks actually say.
- **English-only testing.** Chunking, prompts, and the sample notes are all English.
  Behavior on other languages is untested.

## Potential for Misuse

- **Academic dishonesty.** If a student pastes exam questions or an answer key into
  `notes/`, the bot will happily answer test questions verbatim instead of helping the
  student learn the material. The tool cannot distinguish "study notes" from "the
  exam itself."
  - *Mitigation:* this is a local CLI tool with no built-in content classifier, so
    prevention is mostly a documentation/scope responsibility: the README should
    (and now does, via this card) state it is intended for a student's own review
    notes, not for ingesting restricted assessment material. A more robust
    mitigation would be an explicit disclaimer and, in a classroom deployment,
    a review step before use rather than treating it as a control the code enforces.
- **Sensitive data exposure.** Every chunk of every note is sent to Google's Gemini
  API for embedding, and every question is sent for generation. Anyone using this
  with private or sensitive notes (medical, legal, personal) is sending that data to
  a third party.
  - *Mitigation:* documented here and in the README; a privacy-conscious deployment
    would need a local embedding/generation model instead of a hosted API.

## What Surprised Me While Testing Reliability

- The first concrete failure was not a reasoning error, it was an infrastructure one:
  the embedding model name I used (`text-embedding-004`) does not exist for the
  current Gemini API version and returned a 404 on every single chunk. The SDK gave no
  earlier validation that the model name was wrong, it only surfaced at the first live
  API call, which is exactly the kind of thing a "looks right, runs correctly" plan
  can miss until you actually execute it.
- The reliability harness itself hit a **free-tier rate limit** (5 requests/minute for
  `gemini-2.5-flash`) mid-run and one test case failed with a 429 error rather than a
  wrong answer, on the very run where every other case passed. That was a good reminder
  that "the test failed" does not always mean "the AI is wrong", it can mean the test
  harness itself is a resource consumer that needs to be designed within the
  constraints of whatever it's testing. I reduced the harness from three API calls per
  question down to two (reusing the first response instead of re-fetching it) so
  routine reruns stay comfortably under quota.
- Once both of those were fixed, the system was consistent: repeated runs of the same
  question retrieved the same source chunks every time, and the one deliberately
  out-of-scope test question ("What is the capital of France?") reliably triggered the
  guardrail instead of getting an improvised answer.

## Specialization: Baseline vs Socratic Output

Stretch feature (Fine-Tuning/Specialization): `--style socratic` on the `ask` command
uses a few-shot prompt (two worked examples showing guiding-question phrasing) instead
of the default direct-answer prompt. No training or fine-tuning infrastructure is
involved, the behavior change comes entirely from the examples in the prompt template
(`STYLE_PROMPTS` in `src/agent.py`).

Same question, same retrieved context, real captured output, only the prompt template
differs:

| Style | Command | Output |
|---|---|---|
| Baseline (default) | `python -m src.main ask "What are the two main stages of photosynthesis?"` | "Photosynthesis has two main stages: the light-dependent reactions and the light-independent reactions (Calvin cycle)." |
| Specialized (socratic) | `python -m src.main ask "What are the two main stages of photosynthesis?" --style socratic` | "What names do your notes give to the two main stages of photosynthesis?" |

The measurable difference: baseline states the fact as a declarative sentence,
specialized reflects it back as a guiding question and withholds the direct answer,
exactly the behavior the few-shot examples demonstrate. Both pulled from the same
`Sources: sample_notes.md#1, sample_notes.md#0, sample_notes.md#2, sample_notes.md#3`,
so the difference is isolated to phrasing, not to what was retrieved.

## AI Collaboration

This project was built working with Claude in an agentic coding session: I described
the assignment requirements and the desired stack (Python, Gemini), Claude proposed
an architecture, and I approved or redirected it before code was written.

**Helpful suggestion:** Claude recommended a plain JSON file plus numpy cosine
similarity for the vector store instead of a dependency like Chroma or FAISS. This
turned out to matter in practice, not just in theory: `pip install` initially failed
entirely when it tried to build `numpy` from source under Python 3.14 (no prebuilt
wheel, and no `ninja`/`cmake` toolchain available to compile it). Because the vector
store had no native-dependency requirement of its own, the fix was simply switching to
a Python 3.13 interpreter and reinstalling, rather than debugging a C++ build toolchain
for a vector database dependency on top of that.

**Flawed suggestion:** Claude's first implementation used `text-embedding-004` as the
embedding model name. That model name does not exist for the Gemini API version in use
here, every single ingest call failed with a 404 until I ran the code, saw the error,
and had Claude correct it to `gemini-embedding-001`. It was a plausible-sounding model
name that was simply wrong, a reminder that generated code referencing specific
third-party API identifiers (model names, endpoint paths, parameter names) needs to be
verified by actually running it, not just read for logical correctness.
