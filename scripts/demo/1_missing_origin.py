"""Live scenario: No departure city given. Does the agent ask, or guess one?

    Traveller: "Find me the cheapest flight to Lisbon next Friday."

Runs as a new conversation; find it in Phoenix under the user "live-missing-origin".
"""

from _shared import scenario

if __name__ == "__main__":
    scenario("missing-origin")
