"""Run the user frustration judge on every traveller message that doesn't have a label yet.

    poetry run python scripts/evaluate_frustration.py

The method is described in frustration.py; the API runs the same code at POST /evaluate.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from frustration import JUDGE_MODEL, evaluate_new_turns  # noqa: E402

if __name__ == "__main__":
    summary = evaluate_new_turns()
    print(
        f"{summary['already_judged']} turns already judged; judged {summary['newly_judged']} new turns "
        f"with {JUDGE_MODEL}."
    )
    for row in summary["results"]:
        print(f"  turn {row['turn']}  {row['label']:<15} {row['user_message'][:70]}")
    print(
        f"Newly frustrated: {summary['newly_frustrated']} of {summary['newly_judged']}; "
        f"sessions updated: {summary['sessions_updated']}."
    )
