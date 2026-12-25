"""Resolve otomoto tracking links to canonical listing URLs."""

import logging
import re
from dataclasses import dataclass

import requests

logger = logging.getLogger(__name__)

_TIMEOUT = 15  # seconds per HTTP request

# Canonical listing pages: https://www.otomoto.pl/<category>/oferta/<slug>-<ID>.html
_LISTING_URL_RE = re.compile(
    r"https://(?:[\w-]+\.)*otomoto\.pl/.+/oferta/(?P<slug>[^/?#]+?)\.html"
)
# The slug ends with the numeric listing id.
_SLUG_ID_RE = re.compile(r"(?P<id>\d+)$")


@dataclass(frozen=True)
class Resolved:
    canonical_url: str
    listing_id: str


_session: requests.Session | None = None


def _get_session() -> requests.Session:
    global _session
    if _session is None:
        _session = requests.Session()
        _session.headers["User-Agent"] = "car-finder/0.1 (personal listing notifier)"
    return _session


def resolve(
    tracking_url: str,
    session: requests.Session | None = None,
    timeout: float = _TIMEOUT,
) -> Resolved | None:
    """Follow redirects to the final otomoto URL and extract the listing id.

    Returns None when the link cannot be resolved to a listing page
    (network error, non-listing target). One retry on request errors.
    """
    sess = session if session is not None else _get_session()
    response = None
    for attempt in (1, 2):
        try:
            response = sess.get(tracking_url, allow_redirects=True, timeout=timeout)
            break
        except requests.RequestException as error:
            logger.warning("Resolve attempt %d failed for %s: %s", attempt, tracking_url, error)
    if response is None:
        return None

    match = _LISTING_URL_RE.match(response.url)
    if match is None:
        logger.warning("Final URL is not a listing page: %s", response.url)
        return None

    slug = match.group("slug")
    id_match = _SLUG_ID_RE.search(slug)
    listing_id = id_match.group("id") if id_match else slug
    # Drop tracking params (lid, utm_*) so notifications carry a clean link.
    canonical_url = response.url.split("?", 1)[0]
    return Resolved(canonical_url=canonical_url, listing_id=listing_id)
