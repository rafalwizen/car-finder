"""Pipeline: fetch mail texts, parse, resolve, dedupe, notify."""

import hashlib
import logging
import time
from collections.abc import Callable, Iterable

from .parser import Listing, parse_mail
from .resolver import Resolved, resolve
from .store import Store

logger = logging.getLogger(__name__)

NotifyFn = Callable[[Listing, str], None]
ResolveFn = Callable[[str], Resolved | None]


def fallback_listing_id(listing: Listing) -> str:
    """Stable id when the tracking link cannot be resolved to a canonical listing URL."""
    raw = f"{listing.title}|{listing.price}|{listing.search}"
    return "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


def process_texts(
    texts: Iterable[tuple[str, str]],
    store: Store,
    notify: NotifyFn | None,
    resolve_fn: ResolveFn = resolve,
    pause: float = 0.5,
) -> int:
    """Process (message_id, body) pairs end to end; returns the count of new listings.

    A new listing is one whose listing_id was never seen before; duplicates are
    silently skipped. When notify is None nothing is sent (backfill mode).
    """
    new_count = 0
    for message_id, body in texts:
        if store.is_message_processed(message_id):
            logger.debug("Message %s already processed, skipping", message_id)
            continue
        for listing in parse_mail(body):
            resolved = None
            try:
                resolved = resolve_fn(listing.tracking_url)
            except Exception:
                logger.exception("Resolving tracking link failed: %s", listing.tracking_url)
            if pause > 0:
                time.sleep(pause)  # be polite; only a few links arrive per day
            if resolved is not None:
                listing_id = resolved.listing_id
                url = resolved.canonical_url
            else:
                listing_id = fallback_listing_id(listing)
                url = listing.tracking_url
                logger.warning(
                    "Unresolved tracking link for %r; fallback id %s", listing.title, listing_id
                )
            if store.add_listing(listing_id, listing, url):
                new_count += 1
                logger.info("New listing: %r (%d PLN)", listing.title, listing.price)
                if notify is not None:
                    notify(listing, url)
            else:
                logger.debug("Duplicate listing skipped: %r", listing.title)
        store.add_processed_message(message_id)
    return new_count
