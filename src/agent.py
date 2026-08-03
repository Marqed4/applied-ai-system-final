from dataclasses import dataclass

from src.gemini_client import generate
from src.logging_config import get_logger
from src.retriever import retrieve_above_threshold

logger = get_logger("agent")

NOT_FOUND_MESSAGE = "I couldn't find anything about that in your notes."

ANSWER_PROMPT = """You are a study assistant. Answer the question using ONLY the context below.
If the context does not contain enough information to answer, respond exactly with: {not_found}

Context:
{context}

Question: {question}

Answer:"""

# Few-shot specialization: same task (grounded Q&A) but a constrained Socratic-tutor
# style, demonstrated via examples rather than a one-line instruction, so the model's
# phrasing pattern is shown, not just told.
SOCRATIC_ANSWER_PROMPT = """You are a Socratic study tutor. Never state the answer directly.
Instead, respond with a guiding question that leads the student to figure out the answer
themselves from the context below. If the context does not contain enough information,
respond exactly with: {not_found}

Example 1:
Context: [notes.md#0] Mitochondria are the site of cellular respiration and produce ATP through oxidative phosphorylation.
Question: What is the powerhouse of the cell?
Answer: Which organelle do your notes say is responsible for producing ATP through oxidative phosphorylation?

Example 2:
Context: [notes.md#1] Water boils at 100 degrees Celsius at sea level atmospheric pressure.
Question: At what temperature does water boil?
Answer: Your notes mention a specific atmospheric condition, sea level, what temperature do they pair with that condition for boiling water?

Now continue the pattern:

Context:
{context}

Question: {question}

Answer:"""

STYLE_PROMPTS = {
    "default": ANSWER_PROMPT,
    "socratic": SOCRATIC_ANSWER_PROMPT,
}

QUIZ_PROMPT = """You are a study assistant. Using ONLY the context below, write one quiz question
and its correct answer to help a student review this material. Format as:
Q: <question>
A: <answer>

Context:
{context}"""


@dataclass
class AgentResponse:
    text: str
    sources: list[str]
    grounded: bool


def _format_context(chunks: list[dict]) -> str:
    return "\n\n".join(f"[{c['source']}#{c['chunk_id']}] {c['text']}" for c in chunks)


def ask(question: str, k: int = 4, style: str = "default") -> AgentResponse:
    chunks = retrieve_above_threshold(question, k=k)
    if not chunks:
        logger.info("No chunks above threshold for question %r; guardrail triggered", question)
        return AgentResponse(text=NOT_FOUND_MESSAGE, sources=[], grounded=False)

    context = _format_context(chunks)
    template = STYLE_PROMPTS.get(style, ANSWER_PROMPT)
    prompt = template.format(context=context, question=question, not_found=NOT_FOUND_MESSAGE)

    try:
        answer = generate(prompt).strip()
    except Exception:
        logger.exception("Generation failed for question %r", question)
        return AgentResponse(
            text="Something went wrong generating an answer. Check logs/app.log for details.",
            sources=[],
            grounded=False,
        )

    sources = [f"{c['source']}#{c['chunk_id']}" for c in chunks]
    grounded = NOT_FOUND_MESSAGE not in answer
    logger.info("Answered question %r using sources %s", question, sources)
    return AgentResponse(text=answer, sources=sources if grounded else [], grounded=grounded)


def quiz(topic: str = "", k: int = 4) -> AgentResponse:
    query = topic or "key concepts"
    chunks = retrieve_above_threshold(query, k=k) if topic else retrieve_above_threshold(query, k=k, threshold=0.0)
    if not chunks:
        return AgentResponse(text=NOT_FOUND_MESSAGE, sources=[], grounded=False)

    context = _format_context(chunks)
    prompt = QUIZ_PROMPT.format(context=context)

    try:
        result = generate(prompt).strip()
    except Exception:
        logger.exception("Quiz generation failed for topic %r", topic)
        return AgentResponse(
            text="Something went wrong generating a quiz question. Check logs/app.log for details.",
            sources=[],
            grounded=False,
        )

    sources = [f"{c['source']}#{c['chunk_id']}" for c in chunks]
    logger.info("Generated quiz item using sources %s", sources)
    return AgentResponse(text=result, sources=sources, grounded=True)
