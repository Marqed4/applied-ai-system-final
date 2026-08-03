import json
import time
from pathlib import Path

from src.agent import NOT_FOUND_MESSAGE, ask
from src.logging_config import get_logger

logger = get_logger("eval")

QA_SET_FILE = Path(__file__).resolve().parent.parent / "eval" / "qa_set.json"
REPORT_FILE = Path(__file__).resolve().parent.parent / "eval" / "reliability_report.json"

# Free-tier Gemini quota is 5 generate_content calls/minute; each case makes up to
# 2 calls (initial answer + consistency re-run), so pace requests to stay under that.
REQUEST_DELAY_SECONDS = 13


def check_grounding(answer: str, expect_keywords: list[str], expect_not_found: bool) -> bool:
    if expect_not_found:
        return NOT_FOUND_MESSAGE in answer
    lowered = answer.lower()
    return all(kw.lower() in lowered for kw in expect_keywords)


def check_consistency(first_sources: list[str], question: str) -> bool:
    """Re-run the same question once more; pass if both runs retrieve the same sources."""
    time.sleep(REQUEST_DELAY_SECONDS)
    second = ask(question)
    return set(first_sources) == set(second.sources)


def run_eval() -> dict:
    cases = json.loads(QA_SET_FILE.read_text(encoding="utf-8"))
    results = []
    passed = 0

    for i, case in enumerate(cases):
        if i > 0:
            time.sleep(REQUEST_DELAY_SECONDS)

        question = case["question"]
        expect_keywords = case.get("expect_keywords", [])
        expect_not_found = case.get("expect_not_found", False)

        response = ask(question)
        grounded_ok = check_grounding(response.text, expect_keywords, expect_not_found)
        consistent_ok = check_consistency(response.sources, question)
        ok = grounded_ok and consistent_ok

        results.append(
            {
                "question": question,
                "answer": response.text,
                "grounded_ok": grounded_ok,
                "consistent_ok": consistent_ok,
                "passed": ok,
            }
        )
        passed += int(ok)
        logger.info("Eval case %r -> passed=%s", question, ok)

    report = {
        "total": len(cases),
        "passed": passed,
        "failed": len(cases) - passed,
        "results": results,
    }
    REPORT_FILE.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    report = run_eval()
    print(f"Passed {report['passed']}/{report['total']}")
    for r in report["results"]:
        status = "PASS" if r["passed"] else "FAIL"
        print(f"[{status}] {r['question']}")
    print(f"\nFull report written to {REPORT_FILE}")
