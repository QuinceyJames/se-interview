"""Lets the one-click demo files in this folder use the scripts one level up."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from evaluate_frustration import main as evaluate_frustration  # noqa: E402,F401
from live_demo import SCENARIOS, run  # noqa: E402
from send_queries import run_set  # noqa: E402,F401


def scenario(name: str) -> None:
    """Run one prebuilt scenario from live_demo.py as a new conversation."""
    description, turns = SCENARIOS[name]
    print(f"Scenario: {name}. {description}")
    run(f"live-{name}", turns)
