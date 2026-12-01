"""A conversation of your own to run live: replace the placeholders, then run it.

    poetry run python scripts/live_custom.py

Each item in TURNS is one traveller message, sent in order within one conversation.
Delete lines you don't need; add more as needed. The script refuses to run while any
placeholder in angle brackets is left.
"""

import sys

from live_demo import run

USER_ID = "live-custom"

TURNS = [
    "<first traveller message, e.g. Find me a flight from Vancouver to London on December 30>",
    "<follow-up message, e.g. Is there anything under $500?>",
    "<another follow-up, or delete this line>",
]


if __name__ == "__main__":
    unfinished = [turn for turn in TURNS if turn.startswith("<")]
    if unfinished:
        sys.exit(f"Replace or delete the placeholders first: {unfinished}")
    run(USER_ID, TURNS)
