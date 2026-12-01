"""Send a set of travel questions to the running API, one after another.

Each question becomes one trace in Phoenix (project `travel-assistant`). The set is
deliberately varied: questions the web search handles well, a follow-up that relies on
context, requests the assistant has no tool for, and one outside travel.

Start Phoenix and the API first, then:

    poetry run python scripts/send_queries.py            # the ten general questions
    poetry run python scripts/send_queries.py flights    # flight search questions
"""

import sys
import time

import httpx

API_URL = "http://localhost:8000/chat"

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

QUERY_SETS = {"general": GENERAL, "flights": FLIGHTS}


def main() -> None:
    name = sys.argv[1] if len(sys.argv) > 1 else "general"
    if name not in QUERY_SETS:
        sys.exit(f"Unknown query set '{name}'. Choose from: {', '.join(QUERY_SETS)}")
    for number, query in enumerate(QUERY_SETS[name], start=1):
        started = time.perf_counter()
        try:
            response = httpx.post(API_URL, json={"message": query}, timeout=120)
        except httpx.ConnectError:
            sys.exit(f"Could not reach {API_URL}. Start the API first: poetry run uvicorn api:app")
        seconds = time.perf_counter() - started
        if response.status_code == 200:
            answer = response.json()["response"].replace("\n", " ")
            print(f"{number:>2}. [{seconds:4.1f}s] {query}\n    -> {answer[:160]}\n")
        else:
            print(f"{number:>2}. [{seconds:4.1f}s] {query}\n    -> HTTP {response.status_code}: {response.text[:160]}\n")


if __name__ == "__main__":
    main()
