import sys

from src.agent import ask, quiz
from src.ingest import build_index
from src.logging_config import get_logger
from src.study_agent import run_study_session

logger = get_logger("main")


def print_usage():
    print("Usage:")
    print('  python -m src.main ingest')
    print('  python -m src.main ask "<question>" [--style default|socratic]')
    print('  python -m src.main quiz ["<topic>"]')
    print('  python -m src.main study "<topic>"')


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print_usage()
        return 1

    command = argv[1]

    if command == "ingest":
        count = build_index()
        print(f"Indexed {count} chunks.")
        return 0

    if command == "ask":
        if len(argv) < 3:
            print_usage()
            return 1
        rest = argv[2:]
        style = "default"
        if "--style" in rest:
            idx = rest.index("--style")
            style = rest[idx + 1]
            rest = rest[:idx] + rest[idx + 2:]
        question = " ".join(rest)
        response = ask(question, style=style)
        print(response.text)
        if response.sources:
            print(f"\nSources: {', '.join(response.sources)}")
        return 0

    if command == "quiz":
        topic = " ".join(argv[2:]) if len(argv) > 2 else ""
        response = quiz(topic)
        print(response.text)
        if response.sources:
            print(f"\nSources: {', '.join(response.sources)}")
        return 0

    if command == "study":
        if len(argv) < 3:
            print_usage()
            return 1
        topic = " ".join(argv[2:])
        session = run_study_session(topic)
        print("Plan:")
        for i, q in enumerate(session.plan, 1):
            print(f"  {i}. {q}")
        print()
        for sa in session.sub_answers:
            print(f"Q: {sa.question}")
            print(f"A: {sa.answer}")
            if sa.sources:
                print(f"Sources: {', '.join(sa.sources)}")
            print()
        print("Summary:")
        print(session.summary)
        return 0

    print_usage()
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
