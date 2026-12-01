"""Live scenario: A complete flight request that should just work.

    Traveller: "Find me a flight from San Francisco to Paris on December 12."
    Traveller: "Which one is the cheapest?"

Runs as a new conversation; find it in Phoenix under the user "live-happy-path".
"""

from _shared import scenario

if __name__ == "__main__":
    scenario("happy-path")
