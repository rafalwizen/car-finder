"""CLI entry point.

Phase 2 supports reading local .txt mails with --source (offline dry-run);
the AgentMail poller is wired in a later phase.
"""

import argparse
import logging
import sys
from pathlib import Path

from .config import PROJECT_ROOT
from .pipeline import process_texts
from .store import Store

logger = logging.getLogger(__name__)


def _read_text(path: Path) -> str | None:
    """Read a mail sample; utf-8 first, cp1250 as legacy fallback."""
    for encoding in ("utf-8-sig", "cp1250"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    logger.warning("Could not decode %s; skipped", path)
    return None


def _iter_local_texts(source: Path):
    """Yield (message_id, body) pairs from .txt files in a directory."""
    for path in sorted(source.glob("*.txt")):
        text = _read_text(path)
        if text is not None:
            yield path.name, text


def _print_notify(listing, url: str) -> None:
    print(f"[NEW] {listing.search}")
    print(f"      {listing.title} — {listing.price} PLN")
    print(f"      {url}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="car-finder")
    parser.add_argument("--source", type=Path, help="read local .txt mails instead of the AgentMail API (testing)")
    parser.add_argument("--dry-run", action="store_true", help="print notifications instead of sending Telegram")
    parser.add_argument("--db", type=Path, help="override the sqlite database path")
    parser.add_argument("--notify-backfill", action="store_true", help="send notifications on the very first run too")
    parser.add_argument("--pause", type=float, default=0.5, help="seconds to pause between link resolutions")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    if args.source is not None:
        db_path = args.db or PROJECT_ROOT / "data" / "dry_run.db"
        texts = _iter_local_texts(args.source)
    else:
        print("This build only supports --source <dir> (AgentMail poller arrives in a later phase).", file=sys.stderr)
        return 2

    store = Store(db_path)
    try:
        silent_backfill = store.is_fresh() and not args.notify_backfill
        if silent_backfill:
            logger.info("Fresh database: backfilling history without notifications")
        notify = _print_notify if not silent_backfill else None
        new_count = process_texts(texts, store, notify, pause=args.pause)
        logger.info("Cycle finished: %d new listing(s)", new_count)
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
