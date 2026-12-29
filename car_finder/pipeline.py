"""Pipeline: fetch mail texts, parse, resolve, dedupe, notify."""

import hashlib
import logging
import time
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta, timezone

from .parser import Listing, parse_mail
from .resolver import Resolved, resolve
from .store import Store

logger = logging.getLogger(__name__)

NotifyFn = Callable[[Listing, str], None]
ResolveFn = Callable[[str], Resolved | None]

CURSOR_KEY = "cursor"
_CURSOR_REWIND_SECONDS = 60  # overlap window; message-id dedupe makes re-fetch harmless


def fallback_listing_id(listing: Listing) -> str:
    """Stable id when the tracking link cannot be resolved to a canonical listing URL."""
    raw = f"{listing.title}|{listing.price}|{listing.search}"
    return "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _format_utc(moment: datetime) -> str:
    """RFC3339 UTC with milliseconds, matching the API's own timestamp format."""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    moment = moment.astimezone(timezone.utc)
    return f"{moment:%Y-%m-%dT%H:%M:%S}.{moment.microsecond // 1000:03d}Z"


def rewind_cursor(cursor: str | None) -> str | None:
    """Cursor minus a safety overlap, so nothing straddling a poll boundary is missed."""
    if cursor is None:
        return None
    try:
        moment = datetime.fromisoformat(cursor)
    except ValueError:
        logger.warning("Unparsable cursor %r; fetching strictly after it", cursor)
        return cursor
    return _format_utc(moment - timedelta(seconds=_CURSOR_REWIND_SECONDS))


def process_texts(
    texts: Iterable[tuple[str, str]],
    store: Store,
    notify: NotifyFn | None,
    resolve_fn: ResolveFn = resolve,
    pause: float = 0.5,
) -> int:
    """Process (message_id, body) pairs end to end; returns the count of new listings.

    A listing is new when its listing_id was never seen before. Notifications are
    sent BEFORE storing, so a failed Telegram send leaves the listing pending
    for the next cycle instead of losing it. When notify is None nothing is sent
    (backfill mode).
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
            if store.has_listing(listing_id):
                logger.debug("Duplicate listing skipped: %r", listing.title)
                continue
            if notify is not None:
                notify(listing, url)
            store.add_listing(listing_id, listing, url)
            new_count += 1
            logger.info("New listing: %r (%d PLN)", listing.title, listing.price)
        store.add_processed_message(message_id)
    return new_count


def run_poll_cycle(client, store: Store, notify: NotifyFn | None, resolve_fn: ResolveFn = resolve, pause: float = 0.5) -> int:
    """One AgentMail poll: list new otomoto mails, process them, advance the cursor."""
    cursor = store.get_meta(CURSOR_KEY)
    messages = client.list_otomoto_messages(after=rewind_cursor(cursor))
    logger.info("Fetched %d otomoto message(s)", len(messages))
    new_count = 0
    latest = cursor
    for message in messages:
        # Advance the cursor from every listed message, processed or not.
        latest = message.timestamp if latest is None else max(latest, message.timestamp)
        if store.is_message_processed(message.message_id):
            continue
        text = client.get_message_text(message.message_id)
        if text is None:
            logger.warning("Message %s has no text body; skipped", message.message_id)
            continue
        new_count += process_texts(
            [(message.message_id, text)], store, notify, resolve_fn, pause
        )
    if messages and latest != cursor:
        store.set_meta(CURSOR_KEY, latest)
    return new_count
