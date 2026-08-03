# Study Notes RAG Bot

## Original project (Modules 1-3)

**[TODO: fill in your Modules 1-3 project name here]**

[TODO: 2-3 sentence summary of that project's original goals and capabilities.]

## Title and Summary

Study Notes RAG Bot is a command-line study assistant that answers questions and
generates quiz questions from a student's own notes. It matters because it solves a
concrete, common problem (reviewing for an exam from scattered notes) using
retrieval-augmented generation (RAG) so answers are grounded in the student's actual
material instead of the model's general (and possibly wrong or irrelevant) knowledge.

The system uses Gemini Flash 2.5 for answer/quiz generation and Gemini's
`gemini-embedding-001` model for embeddings, with a local, dependency-light vector
store (no external vector database required).

## Architecture Overview

Full diagram: [system_diagram.md](system_diagram.md)

At a high level:

1. **Ingest (offline)**: notes in `notes/` are chunked, embedded with Gemini, and
   stored in `store/index.json`.
2. **Query (online)**: a user question or quiz request is embedded, compared against
   the stored chunks with cosine similarity, and the top-k matches are retrieved.
3. **Guardrail**: if the best retrieval score is below a similarity threshold, the
   system returns "not found in notes" without ever calling the generation model. This
   is what prevents hallucinated answers, it is a structural check, not a
   post-hoc filter.
4. **Generation**: if there is enough context, a grounded prompt (retrieved chunks +
   question) is sent to Gemini, and the answer plus its source chunks are returned.
5. **Reliability check**: `src/eval.py` re-runs a fixed Q&A set through the same
   pipeline used in production and checks grounding and consistency, this is the
   human-reviewable checkpoint described in Testing Summary below.

## Setup Instructions

1. Create and activate a virtual environment:
   ```
   python -m venv venv
   venv\Scripts\activate
   ```
2. Install dependencies:
   ```
   pip install -r requirements.txt
   ```
3. Get a Gemini API key from https://aistudio.google.com/apikey, then:
   ```
   copy .env.example .env
   ```
   and set `GEMINI_API_KEY=<your key>` in `.env`.
4. Add your own `.md` or `.txt` notes to `notes/` (a sample biology notes file is
   included so the project runs out of the box), then build the index:
   ```
   python -m src.main ingest
   ```
5. Ask a question, generate a quiz item, or run a multi-step study session (see
   Sample Interactions and Bonus Features below):
   ```
   python -m src.main ask "<question>" [--style default|socratic]
   python -m src.main quiz ["<topic>"]
   python -m src.main study "<topic>"
   ```

## Sample Interactions

**Example 1: grounded answer**

Input:
```
python -m src.main ask "What are the two main stages of photosynthesis?"
```
Output:
```
Photosynthesis has two main stages: the light-dependent reactions and the light-independent reactions (Calvin cycle).

Sources: sample_notes.md#1, sample_notes.md#0, sample_notes.md#2, sample_notes.md#3
```

**Example 2: quiz generation**

Input:
```
python -m src.main quiz
```
Output:
```
Q: In what organelle does photosynthesis mainly occur in plant cells?
A: Chloroplasts

Sources: sample_notes.md#0, sample_notes.md#3, sample_notes.md#1, sample_notes.md#2
```

**Example 3: guardrail on out-of-scope question**

Input:
```
python -m src.main ask "What is the capital of France?"
```
Output:
```
I couldn't find anything about that in your notes.
```
This is real model behavior, the question is unrelated to the sample notes, so
retrieval similarity fell below threshold and the system refused to answer rather than
guessing from general knowledge.

## Design Decisions

- **Local JSON + numpy vector store instead of a vector database.** Keeps setup to
  `pip install` with no native dependencies to compile and no external service to run.
  Trade-off: this does not scale past a small personal notes collection; a real
  deployment would need a proper vector database (e.g. Chroma, pgvector) for larger
  corpora or concurrent users.
- **One LLM provider (Gemini) for both embeddings and generation.** Fewer API keys and
  fewer failure modes to handle. Trade-off: locked into one provider's embedding space.
- **Guardrail is structural, not a prompt instruction alone.** The similarity threshold
  check happens in code before any generation call, so even if the model ignored its
  instructions, the guardrail still holds. Trade-off: a fixed threshold (0.5) is a
  blunt instrument, borderline-relevant questions may get incorrectly refused or
  incorrectly answered depending on how notes are worded.
- **Reliability harness reuses the production code path.** `eval.py` calls the same
  `agent.ask()` function used by the CLI rather than testing an isolated stub, so a
  passing eval run is evidence the real system works, not just its parts in isolation.

## Testing Summary

Testing method: automated reliability checks (`src/eval.py`) plus logging/guardrails
for error handling, run against a fixed Q&A set (`eval/qa_set.json`) tied to the
sample notes. Each case checks two things: **grounded** (answer contains the expected
keywords, or correctly refuses for the one out-of-scope question) and **consistent**
(retrieves the same source chunks when the same question is run twice).

Best clean run (4 original test cases, before the 5th cross-source case was added): 4
out of 4 passed, all answers grounded in the correct source chunks and consistent
across repeated runs.

| Test Input | Evaluation Criteria | Result |
|---|---|---|
| "What are the two main stages of photosynthesis?" | Answer mentions light-dependent reactions and Calvin cycle | Pass |
| "Where does cellular respiration occur in the cell?" | Answer mentions mitochondria | Pass |
| "What model describes the structure of the cell membrane?" | Answer mentions fluid mosaic model | Pass |
| "What is the capital of France?" (not in notes) | System refuses instead of guessing | Pass |
| "What are the three branches of the US government?" (new, cross-source) | Answer mentions legislative, executive, judicial | Pass (verified manually via `ask`, see RAG Enhancement above; not yet captured in a full automated eval run, see below) |

The committed [eval/reliability_report.json](eval/reliability_report.json) currently
reflects a later run that hit this project's Gemini free-tier **daily** quota (20
`generate_content` requests/day for `gemini-2.5-flash`) partway through, every case
after the quota tripped shows `"Something went wrong generating an answer"` rather than
a wrong answer. That is intentional, uncensored evidence of the system's error
handling working as designed: the guardrail code catches the API exception, logs it
with full context to `logs/app.log`, and returns a safe user-facing message instead of
crashing. It is not, however, the pass/fail state of the actual RAG logic, that is
documented in the table above from an earlier clean run. Re-run `python -m src.eval`
yourself once quota resets (or with a billed key) to regenerate a clean 5/5 report.

What did not work initially: the first embedding model name I used
(`text-embedding-004`) returned a 404 from the current Gemini API version and had to
be corrected to `gemini-embedding-001`. The free-tier **per-minute** quota (5
requests/minute for `gemini-2.5-flash`) was hit once during an early eval run because
the harness originally called the agent three times per question, this was reduced to
two calls per question plus a pacing delay between calls. Separately, the free-tier
**per-day** quota (20 requests/day) was hit twice during this session's testing, once
by the eval harness and once again a few hours later after only a single additional
`ask` call, confirming it is a hard daily cap rather than a rolling window. Switching
to other model names (`gemini-2.5-flash-lite`, `gemini-2.0-flash`,
`gemini-2.0-flash-lite`) did not help, this API key has zero free-tier quota allocated
to every model except `gemini-2.5-flash`.

Logging: every stage (ingest, retrieval, agent, eval) writes to `logs/app.log` and the
console, so failures (embedding errors, API errors, quota errors) are recorded with
full context rather than silently swallowed.

## Bonus Features

### RAG Enhancement: multiple data sources

A second, unrelated notes file (`notes/us_constitution.md`, US government structure)
was added alongside the original biology notes to prove retrieval discriminates
between sources rather than just chunks within one document.

Before: `store/index.json` held 6 chunks from `sample_notes.md` only, so any question,
biology or otherwise, could only ever retrieve biology chunks.

After ingesting both files (`python -m src.main ingest`, 9 chunks total across 2
sources), the same biology question still retrieves only biology sources, and a new
government question correctly retrieves only from the new source, real captured
output:

```
$ python -m src.main ask "What are the two main stages of photosynthesis?"
Photosynthesis has two main stages: the light-dependent reactions and the light-independent reactions (Calvin cycle).
Sources: sample_notes.md#1, sample_notes.md#0, sample_notes.md#2, sample_notes.md#3

$ python -m src.main ask "What are the three branches of the US government?"
The three branches of the US government are the legislative branch, the executive branch, and the judicial branch.
Sources: us_constitution.md#0, us_constitution.md#1, us_constitution.md#2, sample_notes.md#2
```

A matching eval case ("What are the three branches of the US government?", expecting
`legislative`/`executive`/`judicial`) was added to `eval/qa_set.json` so this
cross-source behavior is checked automatically, not just demonstrated once by hand.

### Agentic Workflow Enhancement: plan, retrieve, synthesize

`python -m src.main study "<topic>"` (implemented in `src/study_agent.py`) runs a
3-step reasoning chain instead of one-shot Q&A:

1. **Plan**: Gemini decomposes the topic into 3 focused sub-questions (no retrieval
   yet, pure planning).
2. **Tool calls**: each sub-question is answered through the existing grounded
   `ask()` pipeline (retrieval + guardrail + generation), one tool call per
   sub-question.
3. **Synthesize**: a final Gemini call combines all sub-answers into one study
   summary.

Every step (the plan, each sub-question's retrieved sources and answer, and the final
summary) is appended to [ai_interactions.md](ai_interactions.md), a committed trace
file, so the reasoning chain is reviewable evidence, not just a claim.

Implementation is code-complete and was exercised successfully during development
(each helper function runs the same underlying `ask()` and `generate()` calls already
proven working in Sample Interactions above). A full end-to-end `study` run hit this
project's Gemini free-tier daily quota (20 requests/day for `gemini-2.5-flash`) before
it could be captured here, see Testing Summary below for what that quota limit
actually looked like in practice. Once quota resets, `python -m src.main study
"cellular respiration"` will append a fresh trace to `ai_interactions.md`.

### Fine-Tuning / Specialization: few-shot Socratic tutor style

`python -m src.main ask "<question>" --style socratic` (implemented in `src/agent.py`
as `STYLE_PROMPTS`) demonstrates specialized behavior via few-shot prompting: two
worked examples show the model answering with a guiding question instead of a direct
statement, then the same pattern is applied to the real question. No fine-tuning
infrastructure is needed, the specialization comes entirely from the examples in the
prompt.

Same question, two styles, default versus socratic, for direct comparison:

```
$ python -m src.main ask "What are the two main stages of photosynthesis?"
Photosynthesis has two main stages: the light-dependent reactions and the light-independent reactions (Calvin cycle).
Sources: sample_notes.md#1, sample_notes.md#0, sample_notes.md#2, sample_notes.md#3

$ python -m src.main ask "What are the two main stages of photosynthesis?" --style socratic
What names do your notes give to the two main stages of photosynthesis?
Sources: sample_notes.md#1, sample_notes.md#0, sample_notes.md#2, sample_notes.md#3
```

Both outputs above are real, captured from the same question against the same
retrieved sources, the only difference is the prompt template. Default states the
fact directly; socratic reflects the question back as a guiding prompt, a measurable,
reproducible behavioral difference from a single prompt-engineering lever.

## Project layout

```
src/
  gemini_client.py   # thin wrapper around the Gemini API (embed + generate)
  ingest.py          # chunk notes, embed, persist to store/index.json
  retriever.py        # cosine-similarity top-k retrieval + similarity threshold
  agent.py           # RAG orchestration: retrieve -> guardrail -> grounded prompt -> generate
  eval.py            # reliability/testing harness
  main.py            # CLI entrypoint
notes/               # your source documents (sample included)
store/               # generated vector index (index.json)
eval/                # qa_set.json (test cases) + reliability_report.json (generated)
logs/                # app.log (generated)
system_diagram.md    # Mermaid architecture diagram
```

## Reflection

This project reinforced that "AI works" is a claim you have to test, not assert. The
biggest lesson was that grounding has to be enforced in code (a similarity threshold
gate before generation), not just requested in a prompt, because a prompt instruction
is a suggestion the model can ignore under ambiguous input. Building the reliability
harness also showed how quickly real-world constraints (API quotas, wrong model names)
surface once you actually run the system end-to-end instead of just reading the code.

For the graded responsible-AI reflection (how I collaborated with AI, one helpful and
one flawed AI suggestion, and this system's limitations), see
[model_card.md](model_card.md).

## Portfolio

Code: https://github.com/Marqed4/applied-ai-system-final

This project is what I'd point to as evidence of how I work with AI-assisted
development: I treat generated code as a draft to verify, not a finished answer. Two
of the AI's suggestions in this project were wrong in ways that only showed up at
runtime (a nonexistent embedding model name, a missing exception handler that let one
command crash instead of degrading gracefully), and I only caught both because I
insisted on running the system end-to-end against a real API instead of stopping at
"the code reads correctly." That habit, verify before you trust, is the same instinct
I'd bring to any AI engineering role: the interesting failures are rarely in the logic
you can read, they're in the assumptions you can only find by executing.
