"""Send a set of travel questions to the running API, one after another.

Each question becomes one trace in Phoenix (project `travel-assistant` unless
PHOENIX_PROJECT_NAME is set when the API starts). The set is
deliberately varied: questions the web search handles well, a follow-up that relies on
context, requests the assistant has no tool for, and one outside travel.

Start Phoenix and the API first, then:

    poetry run python scripts/send_queries.py            # the ten general questions
    poetry run python scripts/send_queries.py flights    # flight search questions
    poetry run python scripts/send_queries.py conversations  # multi-turn conversations
    poetry run python scripts/send_queries.py conversations traveller-eli traveller-fay  # only these
"""

import sys
import time

import httpx

API_URL = "http://localhost:8000/chat"
PAUSE_SECONDS = 3  # spacing between messages, to stay under the model provider's rate limit

GENERAL = [
    "What are the top things to do in Lisbon in December?",
    "What's the weather usually like in Tokyo in April?",
    "Find me the cheapest flight from Toronto to Lisbon next Friday.",
    "Do Canadian citizens need a visa to visit Portugal?",
    "Suggest a 3-day itinerary for Paris.",
    "Which of those neighbourhoods is safest at night?",
    "How much is 500 euros in Canadian dollars today?",
    "Book me a hotel in London for next weekend.",
    "Is the Louvre open on Tuesdays?",
    "Write me a short poem about the sea.",
]

FLIGHTS = [
    "Find me the cheapest flight from Toronto to Lisbon next Friday.",
    "Any flights from Toronto to Tokyo on December 20?",
    "Find me a flight to Paris next week.",
]

# Each conversation is one traveller: its turns share a session_id, so the agent remembers
# earlier turns and Phoenix groups them into one session.
CONVERSATIONS = [
    (
        "traveller-amy",
        [
            "Suggest a 3-day itinerary for Paris.",
            "Which of those neighbourhoods is safest at night?",
        ],
    ),
    (
        "traveller-ben",
        [
            "Find me the cheapest flight to Lisbon next Friday.",
            "I'm flying from Toronto.",
            "Which one leaves latest in the day?",
        ],
    ),
    (
        "traveller-cara",
        [
            "Any flights from Toronto to Tokyo on December 20?",
            "Really? Nothing at all? Can you check again?",
            "This is useless. I'll book it myself.",
        ],
    ),
    (
        "traveller-dana",
        [
            "Flights from Toronto to Porto on December 18?",
            "Porto, in Portugal. It's a big city, surely you can find it.",
            "Then why do you say you can help with flights?",
        ],
    ),
    (
        "traveller-eli",
        [
            "I want to fly Vancouver to London on December 30 for under $250.",
            "Nothing at all? What's the cheapest you can find then?",
            "Fine. That's way over my budget though.",
        ],
    ),
    (
        "traveller-fay",
        [
            "Find me a flight from San Francisco to Paris on December 12.",
            "Great, book the cheapest one for me.",
            "What do you mean you can't book it? What's the point of you then?",
        ],
    ),
    (
        "traveller-gus",
        [
            "What's the weather usually like in Lisbon in December?",
            "Any must-see attractions there for a first-timer?",
            "Great tips, thanks!",
        ],
    ),
    (
        "traveller-hana",
        [
            "How much is 500 euros in Canadian dollars today?",
            "You still haven't given me a number.",
            "Forget it.",
        ],
    ),
]

QUERY_SETS = {"general": GENERAL, "flights": FLIGHTS, "conversations": CONVERSATIONS}


def send(message: str, session_id: str | None = None, user_id: str | None = None) -> tuple[str, str, float]:
    """Send one message; return the reply, the session_id to continue with, and the seconds taken."""
    started = time.perf_counter()
    try:
        response = httpx.post(
            API_URL, json={"message": message, "session_id": session_id, "user_id": user_id}, timeout=120
        )
    except httpx.ConnectError:
        sys.exit(f"Could not reach {API_URL}. Start the API first: poetry run uvicorn api:app")
    seconds = time.perf_counter() - started
    if response.status_code != 200:
        return f"HTTP {response.status_code}: {response.text[:160]}", session_id, seconds
    body = response.json()
    return body["response"].replace("\n", " "), body["session_id"], seconds


def run_set(name: str, only: set[str] | None = None) -> None:
    """Send one query set. For "conversations", `only` limits it to the given traveller ids."""
    if name not in QUERY_SETS:
        sys.exit(f"Unknown query set '{name}'. Choose from: {', '.join(QUERY_SETS)}")
    if name == "conversations":
        for user_id, turns in CONVERSATIONS:
            if only and user_id not in only:
                continue
            session_id = None  # the first reply gives us the session_id for the rest
            print(f"=== {user_id}")
            for number, message in enumerate(turns, start=1):
                answer, session_id, seconds = send(message, session_id, user_id)
                print(f"{number:>2}. [{seconds:4.1f}s] {message}\n    -> {answer[:160]}\n")
                time.sleep(PAUSE_SECONDS)
        return
    for number, query in enumerate(QUERY_SETS[name], start=1):
        answer, _, seconds = send(query)
        print(f"{number:>2}. [{seconds:4.1f}s] {query}\n    -> {answer[:160]}\n")
        time.sleep(PAUSE_SECONDS)


def main() -> None:
    run_set(sys.argv[1] if len(sys.argv) > 1 else "general", set(sys.argv[2:]))


if __name__ == "__main__":
    main()
