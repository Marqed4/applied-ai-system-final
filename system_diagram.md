# System Diagram

```mermaid
flowchart TD
    subgraph Offline["Ingest (offline, run once / on note changes)"]
        Notes[("notes/*.md, *.txt")] --> Chunker["ingest.py: chunk_text()"]
        Chunker --> Embedder["Gemini embed_content()"]
        Embedder --> Store[("store/index.json\nvector store")]
    end

    subgraph Online["Online query (per user request)"]
        User(["User"]) -->|question or 'quiz'| Main["main.py CLI"]
        Main --> Agent["agent.py"]
        Agent -->|embed query| Embedder
        Agent --> Retriever["retriever.py\ncosine similarity top-k"]
        Store --> Retriever
        Retriever -->|chunks + scores| Agent
        Agent -->|"score < threshold"| Guardrail{"Guardrail:\nenough context?"}
        Guardrail -->|no| NotFound["Return 'not found in notes'\n(no LLM call, no hallucination)"]
        Guardrail -->|yes| Generator["Gemini generate_content()\ngrounded prompt: context + question"]
        Generator --> Answer["Answer / quiz item + sources"]
        NotFound --> User
        Answer --> User
    end

    subgraph Reliability["Reliability & Testing (human-in-the-loop checkpoint)"]
        QASet[("eval/qa_set.json\nfixed Q&A pairs")] --> Evaluator["eval.py"]
        Evaluator -->|runs each question twice via Agent| Agent
        Evaluator --> Checks["check_grounding()\ncheck_consistency()"]
        Checks --> Report[("eval/reliability_report.json")]
        Report --> Human(["Developer reviews\npass/fail before shipping changes"])
    end

    Logger[("logs/app.log")]
    Agent -.-> Logger
    Retriever -.-> Logger
    Chunker -.-> Logger
    Evaluator -.-> Logger
```

## Notes on the diagram

- **Input -> process -> output**: user notes flow through ingest (chunk -> embed -> store) once offline; each question flows through embed -> retrieve -> guardrail -> generate -> answer at request time.
- **Guardrail checkpoint**: if retrieval similarity is below threshold, the system short-circuits before calling the generator at all — this is the structural anti-hallucination control, not a post-hoc filter.
- **Human/testing checkpoint**: `eval.py` re-runs a fixed Q&A set through the same `agent.py` path used in production, checks both correctness (grounded keyword match) and consistency (same sources on repeated runs), and writes a report a developer reviews before trusting changes to prompts or retrieval.
- **Logging**: every stage (ingest, retrieve, agent, eval) writes to `logs/app.log` for traceability and debugging.
