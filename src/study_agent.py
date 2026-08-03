import re
from dataclasses import dataclass
from pathlib import Path

from src.agent import ask
from src.gemini_client import generate
from src.logging_config import get_logger

logger = get_logger("study_agent")

TRACE_FILE = Path(__file__).resolve().parent.parent / "ai_interactions.md"

PLAN_PROMPT = """You are a study planning assistant. Break the topic below into exactly 3
focused sub-questions that would help a student review it thoroughly. Output ONLY the
3 questions, one per line, numbered 1-3. No other text.

Topic: {topic}"""

SYNTHESIS_PROMPT = """You are a study assistant. Using the sub-question answers below,
write a short (3-5 sentence) study summary of the topic that ties them together.

Topic: {topic}

{qa_pairs}

Summary:"""


@dataclass
class SubAnswer:
    question: str
    answer: str
    sources: list[str]


@dataclass
class StudySession:
    topic: str
    plan: list[str]
    sub_answers: list[SubAnswer]
    summary: str


GENERATION_ERROR_MESSAGE = "Something went wrong generating this. Check logs/app.log for details."


def plan_subquestions(topic: str) -> list[str]:
    """Planning step: ask the model to decompose the topic, no retrieval involved yet."""
    try:
        raw = generate(PLAN_PROMPT.format(topic=topic))
    except Exception:
        logger.exception("Planning failed for topic %r", topic)
        return []

    questions = []
    for line in raw.splitlines():
        cleaned = re.sub(r"^\s*\d+[\.\)]\s*", "", line).strip()
        if cleaned:
            questions.append(cleaned)
    logger.info("Planned %d sub-questions for topic %r: %s", len(questions), topic, questions)
    return questions[:3]


def synthesize(topic: str, sub_answers: list[SubAnswer]) -> str:
    """Synthesis step: combine sub-answers into one study summary."""
    qa_pairs = "\n\n".join(f"Q: {sa.question}\nA: {sa.answer}" for sa in sub_answers)
    prompt = SYNTHESIS_PROMPT.format(topic=topic, qa_pairs=qa_pairs)
    try:
        summary = generate(prompt).strip()
    except Exception:
        logger.exception("Synthesis failed for topic %r", topic)
        return GENERATION_ERROR_MESSAGE
    logger.info("Synthesized summary for topic %r", topic)
    return summary


def _append_trace(session: StudySession) -> None:
    lines = [f"\n## Study session: {session.topic}\n"]
    lines.append("**Plan (sub-questions):**")
    for i, q in enumerate(session.plan, 1):
        lines.append(f"{i}. {q}")
    lines.append("")
    for sa in session.sub_answers:
        lines.append(f"**Sub-question:** {sa.question}")
        lines.append(f"**Retrieved sources:** {', '.join(sa.sources) if sa.sources else '(none, guardrail triggered)'}")
        lines.append(f"**Answer:** {sa.answer}")
        lines.append("")
    lines.append(f"**Synthesized summary:** {session.summary}\n")

    with TRACE_FILE.open("a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    logger.info("Appended study session trace to %s", TRACE_FILE)


def run_study_session(topic: str) -> StudySession:
    """Agentic workflow: plan sub-questions, retrieve+answer each (tool call), synthesize."""
    plan = plan_subquestions(topic)

    sub_answers = []
    for question in plan:
        response = ask(question)
        sub_answers.append(SubAnswer(question=question, answer=response.text, sources=response.sources))

    summary = synthesize(topic, sub_answers)

    session = StudySession(topic=topic, plan=plan, sub_answers=sub_answers, summary=summary)
    _append_trace(session)
    return session
