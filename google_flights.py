"""Google Flights search via fast-flights with consent cookie bypass."""
from __future__ import annotations

import logging
import random
import time
from typing import Optional

from config import CONSENT_COOKIES, CHROME_VERSIONS, REQUEST_TIMEOUT

logger = logging.getLogger(__name__)

_default_cookie = CONSENT_COOKIES[0]
_default_chrome = CHROME_VERSIONS[0]

# A page with no flights only means "no flights" if Google actually answered
# the search. It often doesn't, and fast-flights can't tell, so these were
# recorded as no_results (Fizzy #795):
#   - a ~80KB "Verifying your request..." bot-check page (HTTP 200) with no
#     "Search results" section at all
#   - a normal-looking results page whose search data (the ds:1 block) is a
#     travel.frontend.flights.ErrorResponse. From GitHub runners this is
#     common: up to ~75% of requests at busy times, far fewer overnight.
# A genuine empty day is a normal page with a real search response.
RESULTS_PAGE_MARKER = "Search results"
ERROR_RESPONSE_MARKER = "flights.ErrorResponse"
# One quick retry, with a fresh fingerprint and cookie. On the nightly runs of
# 4-6 Dec it rescued 53% of refused searches (1,656 of 3,109 sampled), so it's
# worth keeping; more attempts just slow the job toward its time limit.
UNAVAILABLE_ATTEMPTS = 2
# Pause before that retry: the same spacing as any other request. It used to be
# 2-3s, and at 100-270 refusals per job that roughly doubled job times (median
# 5 -> 9 min), which pushed the whole night's queue past the next morning.
# Longer waits didn't help in earlier CI tests (retries 3-10s later rescued
# only ~15-25%), so the rescue looks to come from the new fingerprint. Fizzy #795.
UNAVAILABLE_RETRY_PAUSE = (0.5, 1.0)
# Counts of refused searches this process, for the run report.
verification_pages_seen = 0
error_responses_seen = 0


class GoogleUnavailableError(Exception):
    """Google didn't answer the search (bot-check page or ErrorResponse)."""


# Old name, kept so nothing importing it breaks.
GoogleVerificationError = GoogleUnavailableError


def _refusal_kind(html: str) -> Optional[str]:
    """Why a page with no flights isn't a real answer, or None if it is one."""
    if RESULTS_PAGE_MARKER not in html:
        return "verification page"
    if ERROR_RESPONSE_MARKER in html:
        return "error response"
    return None


def _get_patched_fetch(cookie_str: str, chrome_version: str, last: dict = None):
    """Create a fetch function with cookies, TLS fingerprint, and forced UK locale."""
    from primp import Client

    def _fetch(params):
        # Force EUR currency and UK English locale
        params["curr"] = "EUR"
        params["hl"] = "en-GB"
        params["gl"] = "uk"

        client = Client(impersonate=chrome_version, verify=False, timeout=REQUEST_TIMEOUT)
        res = client.get(
            "https://www.google.com/travel/flights",
            params=params,
            headers={
                "Cookie": cookie_str,
                "Accept-Language": "en-GB,en;q=0.9",
            },
        )
        if last is not None:
            last["html"] = res.text
        assert res.status_code == 200, f"{res.status_code}"
        return res

    return _fetch


def search_flights(
    from_airport: str,
    to_airport: str,
    date: str,
    adults: int = 1,
    seat: str = "economy",
    max_stops: int = None,
    cookie_str: str = None,
    chrome_version: str = None,
) -> Optional[object]:
    """
    Search Google Flights for one-way flights.

    Returns a fast_flights Result object, or None when Google answered the
    search and there are genuinely no flights. Raises GoogleUnavailableError if
    Google refused the search (bot-check page or ErrorResponse) on every
    attempt, so the caller records an error, which keeps the existing data,
    rather than "no flights" (Fizzy #795).
    """
    global verification_pages_seen, error_responses_seen
    import fast_flights.core as _core
    from fast_flights import FlightData, Passengers, get_flights

    cookie = cookie_str or _default_cookie
    chrome = chrome_version or _default_chrome
    original_fetch = _core.fetch

    try:
        kind = None
        for attempt in range(UNAVAILABLE_ATTEMPTS):
            last = {}
            _core.fetch = _get_patched_fetch(cookie, chrome, last)
            try:
                return get_flights(
                    flight_data=[FlightData(date=date, from_airport=from_airport, to_airport=to_airport)],
                    trip="one-way",
                    seat=seat,
                    passengers=Passengers(adults=adults),
                    max_stops=max_stops,
                )
            except RuntimeError as e:
                if "No flights found" not in str(e):
                    raise
                kind = _refusal_kind(last.get("html", ""))
                if kind is None:
                    return None  # Google answered: genuinely no flights
            # Google refused the search: wait briefly, switch fingerprint and cookie, retry.
            if kind == "verification page":
                verification_pages_seen += 1
            else:
                error_responses_seen += 1
            logger.warning(
                f"Google {kind} for {from_airport}->{to_airport} {date} "
                f"(attempt {attempt + 1}/{UNAVAILABLE_ATTEMPTS})"
            )
            if attempt + 1 < UNAVAILABLE_ATTEMPTS:
                time.sleep(random.uniform(*UNAVAILABLE_RETRY_PAUSE))
                cookie = random.choice(CONSENT_COOKIES)
                chrome = random.choice(CHROME_VERSIONS)
        raise GoogleUnavailableError(
            f"Google refused the search ({kind}) {UNAVAILABLE_ATTEMPTS} times in a row"
        )
    finally:
        _core.fetch = original_fetch
