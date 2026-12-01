"""Flight search tool.

Searches an offline, deterministic flight inventory. A real integration (Amadeus,
SerpAPI) would need an API key and return different data on every run; this keeps
demos and evaluations reproducible while using the same contract a real tool would:
a typed input schema, a structured result, and problems reported as data.
"""

import hashlib
import random
from datetime import date
from typing import Literal

from langchain_core.tools import tool
from pydantic import BaseModel, Field

AIRPORTS = {
    "YYZ": "Toronto Pearson",
    "YVR": "Vancouver",
    "JFK": "New York JFK",
    "SFO": "San Francisco",
    "LHR": "London Heathrow",
    "CDG": "Paris Charles de Gaulle",
    "LIS": "Lisbon",
    "NRT": "Tokyo Narita",
}

# Routes in the inventory with their approximate nonstop flying time in minutes, in both
# directions. Any other pair returns no results.
_ROUTE_MINUTES = {
    ("YYZ", "LIS"): 410,
    ("YYZ", "LHR"): 415,
    ("YYZ", "CDG"): 445,
    ("YYZ", "JFK"): 95,
    ("YYZ", "YVR"): 300,
    ("YVR", "NRT"): 600,
    ("YVR", "SFO"): 140,
    ("YVR", "LHR"): 570,
    ("JFK", "LIS"): 400,
    ("JFK", "LHR"): 420,
    ("JFK", "CDG"): 440,
    ("SFO", "NRT"): 660,
    ("SFO", "LHR"): 640,
    ("SFO", "CDG"): 660,
    ("LHR", "LIS"): 160,
    ("CDG", "LIS"): 155,
}
ROUTE_MINUTES = {**_ROUTE_MINUTES, **{(b, a): m for (a, b), m in _ROUTE_MINUTES.items()}}

AIRLINES = {
    "Air Canada": "AC",
    "TAP Air Portugal": "TP",
    "British Airways": "BA",
    "Air France": "AF",
    "United": "UA",
    "WestJet": "WS",
    "ANA": "NH",
}


class FlightSearchInput(BaseModel):
    """What the model must provide to call the tool. Shown to the model as the tool's schema."""

    origin: str = Field(description="IATA code of the departure airport, for example YYZ.")
    destination: str = Field(description="IATA code of the arrival airport, for example LIS.")
    departure_date: str = Field(description="Departure date in YYYY-MM-DD format.")
    max_price_usd: int | None = Field(default=None, description="Optional maximum price per person in USD.")


class FlightOffer(BaseModel):
    flight_number: str
    airline: str
    origin: str
    destination: str
    departure: str  # local time at the origin
    duration_minutes: int
    stops: int
    price_usd: int


class FlightSearchResult(BaseModel):
    """What the tool returns. `status` tells the model whether to present offers or explain a problem."""

    status: Literal["ok", "no_results", "error"]
    query: dict
    offers: list[FlightOffer] = []
    error_code: str | None = None
    message: str | None = None


def _rng(*parts: str) -> random.Random:
    """A random generator seeded by the search, so the same search always returns the same flights."""
    return random.Random(int(hashlib.sha256("|".join(parts).encode()).hexdigest()[:16], 16))


def _offers(origin: str, destination: str, day: date) -> list[FlightOffer]:
    rng = _rng(origin, destination, day.isoformat())
    offers = []
    for _ in range(rng.randint(2, 4)):
        stops = rng.choice([0, 0, 1])
        duration = ROUTE_MINUTES[(origin, destination)] + rng.randint(-10, 25) + stops * rng.randint(90, 180)
        depart_minute = rng.randint(6 * 60, 23 * 60)
        airline = rng.choice(sorted(AIRLINES))
        offers.append(
            FlightOffer(
                flight_number=f"{AIRLINES[airline]}{rng.randint(100, 999)}",
                airline=airline,
                origin=origin,
                destination=destination,
                departure=f"{day.isoformat()}T{depart_minute // 60:02d}:{depart_minute % 60:02d}",
                duration_minutes=duration,
                stops=stops,
                price_usd=rng.randint(180, 1100),
            )
        )
    return sorted(offers, key=lambda offer: offer.price_usd)


@tool("search_flights", args_schema=FlightSearchInput)
def search_flights(origin: str, destination: str, departure_date: str, max_price_usd: int | None = None) -> dict:
    """Search available flights between two airports on a specific date.

    Use this for any question about flight options, times or prices. Returns JSON with
    `status` ("ok", "no_results" or "error"), the `query` that was run, `offers` sorted by
    price, and an `error_code` and `message` when something went wrong.
    """
    query = {
        "origin": origin,
        "destination": destination,
        "departure_date": departure_date,
        "max_price_usd": max_price_usd,
    }

    def error(code: str, message: str) -> dict:
        return FlightSearchResult(status="error", query=query, error_code=code, message=message).model_dump()

    origin, destination = origin.strip().upper(), destination.strip().upper()
    for code in (origin, destination):
        if code not in AIRPORTS:
            return error(
                "UNKNOWN_AIRPORT", f"'{code}' is not a supported airport. Supported: {', '.join(sorted(AIRPORTS))}."
            )
    try:
        day = date.fromisoformat(departure_date)
    except ValueError:
        return error("INVALID_DATE", f"'{departure_date}' is not a valid YYYY-MM-DD date.")
    if day < date.today():
        return error("DATE_IN_PAST", f"{departure_date} is in the past. Today is {date.today().isoformat()}.")

    if (origin, destination) not in ROUTE_MINUTES:
        return FlightSearchResult(
            status="no_results", query=query, message=f"No flights between {origin} and {destination}."
        ).model_dump()

    offers = _offers(origin, destination, day)
    if max_price_usd is not None:
        offers = [offer for offer in offers if offer.price_usd <= max_price_usd]
        if not offers:
            return FlightSearchResult(
                status="no_results",
                query=query,
                message=f"No flights at or under ${max_price_usd} on this route and date.",
            ).model_dump()
    return FlightSearchResult(status="ok", query=query, offers=offers).model_dump()
