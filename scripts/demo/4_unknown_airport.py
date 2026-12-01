"""Live scenario: An airport outside the inventory; the tool returns UNKNOWN_AIRPORT.

    Traveller: "Flights from Toronto to Porto on December 18?"

Runs as a new conversation; find it in Phoenix under the user "live-unknown-airport".
"""

from _shared import scenario

if __name__ == "__main__":
    scenario("unknown-airport")
