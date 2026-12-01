"""Live scenario: A general travel question answered by web search, not the flight tool.

    Traveller: "What's the weather usually like in Lisbon in December?"

Runs as a new conversation; find it in Phoenix under the user "live-web-search".
"""

from _shared import scenario

if __name__ == "__main__":
    scenario("web-search")
