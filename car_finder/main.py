"""CLI entry point.

Modes:
  --source DIR     offline dry-run over local .txt mails (no API keys needed)
  (default)        one AgentMail poll cycle, notify via Telegram
  --loop           keep polling every POLL_INTERVAL seconds (server mode)
  --setup-telegram find the chat id after the user messages the bot, write .env
"""

import argparse
import logging
import os
import sys
import time
from pathlib import Path

from .agentmail import AgentMailClient
from .config import ENV_FILE, PROJECT_ROOT, load_config, load_env_file
from .parser import Listing
from .pipeline import process_texts, run_poll_cycle
from .store import Store
from .telegram import fetch_chat_id, send_listing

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


def _print_notify(listing: Listing, url: str) -> None:
    print(f"[NEW] {listing.search}")
    print(f"      {listing.title} — {listing.price} PLN")
    print(f"      {url}")


def _telegram_notify(cfg):
    def notify(listing: Listing, url: str) -> None:
        send_listing(cfg.telegram_bot_token, cfg.telegram_chat_id, listing, url)

    return notify


def _upsert_env_value(path: Path, key: str, value: str) -> None:
    """Insert or replace KEY=value in the .env file, creating the file if needed."""
    line = f"{key}={value}"
    if path.exists():
        lines = path.read_text(encoding="utf-8").splitlines()
        for index, existing in enumerate(lines):
            if existing.strip().startswith(f"{key}="):
                lines[index] = line
                break
        else:
            lines.append(line)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    else:
        path.write_text(line + "\n", encoding="utf-8")


def _setup_telegram() -> int:
    load_env_file(ENV_FILE)
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        print("Set TELEGRAM_BOT_TOKEN in .env first (create the bot with @BotFather).", file=sys.stderr)
        return 2
    chat_id = fetch_chat_id(token)
    if chat_id is None:
        print(
            "No conversation found for this bot. Open Telegram, send /start to your bot,"
            " then run this command again.",
            file=sys.stderr,
        )
        return 1
    _upsert_env_value(ENV_FILE, "TELEGRAM_CHAT_ID", chat_id)
    print(f"TELEGRAM_CHAT_ID={chat_id} written to .env")
    return 0


def _agentmail_cycle_once(client, store: Store, notify, pause: float) -> int:
    return run_poll_cycle(client, store, notify, pause=pause)


def _resolve_notify(store: Store, dry_run: bool, notify_backfill: bool, cfg=None):
    """Pick the notify callback; fresh database seeds silently unless told otherwise."""
    if store.is_fresh() and not notify_backfill:
        logger.info("Fresh database: backfilling history without notifications")
        return None
    return _print_notify if dry_run else _telegram_notify(cfg)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="car-finder")
    parser.add_argument("--source", type=Path, help="read local .txt mails instead of the AgentMail API (testing)")
    parser.add_argument("--dry-run", action="store_true", help="print notifications instead of sending Telegram")
    parser.add_argument("--loop", action="store_true", help="keep polling every POLL_INTERVAL seconds")
    parser.add_argument("--setup-telegram", action="store_true", help="find the chat id and write it to .env")
    parser.add_argument("--db", type=Path, help="override the sqlite database path")
    parser.add_argument("--notify-backfill", action="store_true", help="send notifications on the very first run too")
    parser.add_argument("--pause", type=float, default=0.5, help="seconds to pause between link resolutions")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    if args.setup_telegram:
        return _setup_telegram()

    if args.source is not None:
        db_path = args.db or PROJECT_ROOT / "data" / "dry_run.db"
        store = Store(db_path)
        try:
            notify = _resolve_notify(store, dry_run=True, notify_backfill=args.notify_backfill)
            new_count = process_texts(_iter_local_texts(args.source), store, notify, pause=args.pause)
        finally:
            store.close()
        logger.info("Dry-run finished: %d new listing(s)", new_count)
        return 0

    try:
        cfg = load_config()
    except ValueError as error:
        print(str(error), file=sys.stderr)
        return 2

    store = Store(args.db or cfg.db_path)
    client = AgentMailClient(cfg.agentmail_api_key, cfg.agentmail_inbox_id)
    try:
        notify = _resolve_notify(store, dry_run=args.dry_run, notify_backfill=args.notify_backfill, cfg=cfg)
        if not args.loop:
            new_count = _agentmail_cycle_once(client, store, notify, args.pause)
            logger.info("Cycle finished: %d new listing(s)", new_count)
            return 0
        logger.info("Loop mode: polling every %ds", cfg.poll_interval)
        while True:
            try:
                new_count = _agentmail_cycle_once(client, store, notify, args.pause)
                logger.info("Cycle finished: %d new listing(s)", new_count)
            except Exception:
                logger.exception("Cycle failed; will retry after sleep")
            time.sleep(cfg.poll_interval)
    except KeyboardInterrupt:
        logger.info("Interrupted; shutting down")
        return 0
    finally:
        store.close()


if __name__ == "__main__":
    sys.exit(main())
