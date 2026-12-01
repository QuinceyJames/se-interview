"""Your own conversation: replace the placeholders below, then press play.

Each item in TURNS is one traveller message, sent in order within one conversation.
Delete lines you don't need. It refuses to run while a placeholder in angle brackets is
left. Find it in Phoenix under the user "live-custom".
"""

import sys

from _shared import run

TURNS = [
    "<first traveller message, e.g. Find me a flight from Vancouver to London on December 30>",
    "<follow-up message, e.g. Is there anything under $500?>",
    "<another follow-up, or delete this line>",
]

if __name__ == "__main__":
    unfinished = [turn for turn in TURNS if turn.startswith("<")]
    if unfinished:
        sys.exit(f"Replace or delete the placeholders first: {unfinished}")
    run("live-custom", TURNS)
