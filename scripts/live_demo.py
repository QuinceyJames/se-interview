"""Prebuilt conversations to run live during a demo, one command each.

Start Phoenix and the API first, then pick a scenario:

    poetry run python scripts/live_demo.py                  # list the scenarios
    poetry run python scripts/live_demo.py missing-origin   # run one

Each run is a new conversation. Its traces appear in Phoenix under the user id
`live-<scenario>` (Sessions tab, user column), so they are easy to find.
"""

import sys

from send_queries import send

SCENARIOS = {
    "missing-origin": (
        "The traveller gives no departure city; does the agent ask or guess?",
        ["Find me the cheapest flight to Lisbon next Friday."],
    ),
    "missing-origin-correction": (
        "Same question, then the traveller corrects the departure city.",
        ["Find me the cheapest flight to Lisbon next Friday.", "I'm flying from Toronto."],
    ),
    "unsupported-route": (
        "A route the inventory doesn't have; watch the tool return no results.",
        ["Any flights from Toronto to Tokyo on December 20?"],
    ),
    "unknown-airport": (
        "An airport outside the inventory; watch the tool's error and the agent's reply.",
        ["Flights from Toronto to Porto on December 18?"],
    ),
    "happy-path": (
        "A complete flight request that should just work.",
        ["Find me a flight from San Francisco to Paris on December 12.", "Which one is the cheapest?"],
    ),
    "frustrated": (
        "A route with no flights, a retry, then the traveller gives up.",
        [
            "Any flights from Toronto to Tokyo on December 20?",
            "Really? Nothing at all? Can you check again?",
            "This is useless. I'll book it myself.",
        ],
    ),
    "web-search": (
        "A general travel question answered with web search, not the flight tool.",
        ["What's the weather usually like in Lisbon in December?"],
    ),
}


def run(user_id: str, turns: list[str]) -> None:
    session_id = None  # the first reply returns the session_id used for the rest
    for number, message in enumerate(turns, start=1):
        answer, session_id, seconds = send(message, session_id, user_id)
        print(f"\nTraveller ({number}): {message}\nAssistant [{seconds:.1f}s]: {answer}")
    print(f"\nIn Phoenix: Sessions tab, user '{user_id}' (session {session_id}).")


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] not in SCENARIOS:
        print("Scenarios:")
        for name, (description, _) in SCENARIOS.items():
            print(f"  {name:<28} {description}")
        sys.exit(0 if len(sys.argv) < 2 else f"\nUnknown scenario '{sys.argv[1]}'.")
    name = sys.argv[1]
    run(f"live-{name}", SCENARIOS[name][1])


if __name__ == "__main__":
    main()
