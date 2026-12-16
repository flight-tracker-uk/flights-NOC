"""Configuration constants for the flight cache system."""
import os
from pathlib import Path

# Airport config — change this per repo
AIRPORT = os.environ.get("AIRPORT", "NOC")

# Paths
CACHE_DIR = Path.home() / ".flightcache"
DB_PATH = CACHE_DIR / "flights.db"
LOG_PATH = CACHE_DIR / "refresh.log"
LOCK_PATH = CACHE_DIR / "refresh.lock"

# Rate limiting — adaptive (see rate_limiter.py LEVELS)
MIN_DELAY = 0.5
MAX_DELAY = 1.0

# Backoff on errors. HTTP 429s come in storms tied to the runner's IP, and
# waiting longer doesn't end them: the old 60 -> 120 -> 240 -> 480 -> 600s
# ladder slept 40-60 min of the 60-min job limit in every timed-out job
# (37 of 38 bad jobs, nights of 13-15 Dec). So wait a minute, at most 90s,
# and let the deadline below end the scrape cleanly. Fizzy #795.
BACKOFF_INITIAL = 60
BACKOFF_MULTIPLIER = 1.5
BACKOFF_MAX = 90
# Other failures (mostly a request timing out) aren't Google pushing back,
# so a short pause is enough before the retry.
OTHER_ERROR_BACKOFF = (5, 10)
MAX_CONSECUTIVE_ERRORS = 5

# Seconds before a Google request is abandoned (primp's default is 30).
REQUEST_TIMEOUT = 20

# Unix time by which the scrape must stop starting new searches, so the job
# still has time to export and import what it scraped. The workflow sets it;
# unset means no deadline (local runs).
_deadline_env = os.environ.get("SCRAPE_DEADLINE", "").strip()
SCRAPE_DEADLINE = float(_deadline_env) if _deadline_env.isdigit() else None


def seconds_left():
    """Seconds until SCRAPE_DEADLINE, or None when there's no deadline."""
    if SCRAPE_DEADLINE is None:
        return None
    import time
    return SCRAPE_DEADLINE - time.time()

CHROME_VERSIONS = ["chrome_100", "chrome_104", "chrome_116", "chrome_120"]

CONSENT_COOKIES = [
    "CONSENT=YES+cb.20210328-17-p0.en+FX+987; SOCS=CAISHAgDEhJnd3NfMjAyNjAzMjEtMF9SQzIaAmVuIAEaBgiVg_rNBg",
    "CONSENT=YES+cb.20210420-09-p0.en+FX+112; SOCS=CAISHAgDEhJnd3NfMjAyNjAzMjAtMF9SQzIaAmVuIAEaBgiVg_rNBg",
    "CONSENT=YES+cb.20210515-14-p0.en+FX+555; SOCS=CAISHAgDEhJnd3NfMjAyNjAzMTktMF9SQzIaAmVuIAEaBgiVg_rNBg",
]
