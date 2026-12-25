"""Parser for Otomoto saved-search notification emails (plain text body)."""

import logging
import re
from dataclasses import dataclass

logger = logging.getLogger(__name__)

# A saved-search block starts with the new-listings count, then the search name.
_BLOCK_RE = re.compile(
    r"Liczba nowych ogłoszeń:\s*\n\s*(?P<count>\d+)\s*\n\s*(?P<search>[^\n]+)"
)

# Listing entry, spread over lines:
#   "<Title> (\n<tracking url>[ footnote]\n) <price>\nPLN"
# Links without a price ("Zobacz ogłoszenie", "Zobacz wszystkie", unsubscribe)
# never match, so no explicit blocklist is needed.
_LISTING_RE = re.compile(
    r"^[ \t]*(?P<title>[^\n(]+?)\s*\(\s*\n\s*"
    r"(?P<url>https://clicks\.updates\.otomoto\.pl/[A-Za-z0-9_/~=\-]+)"
    r"(?:\s+\d+)?\s*\n\s*\)\s*"
    r"(?P<price>\d[\d\u00a0\s]*?)\s*\n\s*PLN",
    re.MULTILINE,
)


@dataclass(frozen=True)
class Listing:
    """One car listing extracted from a notification email."""

    search: str        # saved-search name, e.g. "Osobowe, Toyota, Yaris, II (2005-2011)"
    title: str         # listing title, e.g. "Toyota Yaris 1.0 VVT-i Cool"
    price: int         # price in PLN
    tracking_url: str  # otomoto tracking link; resolves to the canonical listing URL


def parse_mail(text: str) -> list[Listing]:
    """Extract all car listings from the plain text body of an Otomoto email."""
    listings: list[Listing] = []
    markers = list(_BLOCK_RE.finditer(text))
    if not markers:
        return listings

    for index, marker in enumerate(markers):
        block_start = marker.end()
        block_end = markers[index + 1].start() if index + 1 < len(markers) else len(text)
        block = text[block_start:block_end]
        search = marker.group("search").strip()
        declared = int(marker.group("count"))

        block_listings = [
            Listing(
                search=search,
                title=match.group("title").strip(),
                price=int(re.sub(r"[\s\u00a0]", "", match.group("price"))),
                tracking_url=match.group("url"),
            )
            for match in _LISTING_RE.finditer(block)
        ]
        if len(block_listings) != declared:
            logger.warning(
                "Saved search %r: email declared %d listing(s), parsed %d",
                search,
                declared,
                len(block_listings),
            )
        listings.extend(block_listings)

    return listings
