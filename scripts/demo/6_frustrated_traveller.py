"""Live scenario: No flights, a retry, then the traveller gives up.

    Traveller: "Any flights from Toronto to Tokyo on December 20?"
    Traveller: "Really? Nothing at all? Can you check again?"
    Traveller: "This is useless. I'll book it myself."

Runs as a new conversation; find it in Phoenix under the user "live-frustrated".
"""

from _shared import scenario

if __name__ == "__main__":
    scenario("frustrated")
