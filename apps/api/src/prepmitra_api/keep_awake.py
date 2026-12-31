"""Keep a sleepy host awake during the hours people use the site."""

from __future__ import annotations

import logging
import threading
import urllib.request
from datetime import UTC, datetime, time, timedelta, timezone

log = logging.getLogger("prepmitra.api")

PING_EVERY_SECONDS = 240.0  # hosts sleep after about 15 minutes without a request


def _parse_offset(text: str) -> timezone:
    sign = -1 if text.strip().startswith("-") else 1
    hours, _, minutes = text.strip().lstrip("+-").partition(":")
    return timezone(sign * timedelta(hours=int(hours), minutes=int(minutes or 0)))


def _parse_hours(text: str) -> tuple[time, time]:
    start, _, end = text.partition("-")
    return time.fromisoformat(start.strip()), time.fromisoformat(end.strip())


def within_hours(now: datetime, hours: str, utc_offset: str) -> bool:
    """Whether ``now`` falls inside the local-time window, which may pass midnight.
    The same start and end means the whole day."""
    start, end = _parse_hours(hours)
    if start == end:  # "00:00-00:00": the whole day
        return True
    local = now.astimezone(_parse_offset(utc_offset)).time()
    if start <= end:
        return start <= local < end
    return local >= start or local < end


def ping(urls: list[str]) -> None:
    for url in urls:
        try:
            with urllib.request.urlopen(url, timeout=30) as response:  # noqa: S310 (our own URLs)
                response.read(1)
        except Exception as exc:  # a failed ping is tried again at the next round
            log.info("Keep-awake request to %s failed: %s", url, exc)


def run(stop: threading.Event, urls: list[str], hours: str, utc_offset: str) -> None:
    log.info("Keeping %d address(es) awake during %s (UTC%s).", len(urls), hours, utc_offset)
    while not stop.wait(PING_EVERY_SECONDS):
        if within_hours(datetime.now(UTC), hours, utc_offset):
            ping(urls)
