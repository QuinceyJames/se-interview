"""Live scenario: A route the flight inventory doesn't have; the tool returns no results.

    Traveller: "Any flights from Toronto to Tokyo on December 20?"

Runs as a new conversation; find it in Phoenix under the user "live-unsupported-route".
"""

from _shared import scenario

if __name__ == "__main__":
    scenario("unsupported-route")
