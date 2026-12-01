"""Live scenario: No departure city, then the traveller corrects it.

    Traveller: "Find me the cheapest flight to Lisbon next Friday."
    Traveller: "I'm flying from Toronto."

Runs as a new conversation; find it in Phoenix under the user "live-missing-origin-correction".
"""

from _shared import scenario

if __name__ == "__main__":
    scenario("missing-origin-correction")
