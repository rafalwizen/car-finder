"""Telegram bot notifications."""

import html
import logging

import requests

logger = logging.getLogger(__name__)

_TIMEOUT = 30  # seconds


class TelegramError(RuntimeError):
    """Telegram Bot API returned an error response."""


def _api_url(bot_token: str, method: str) -> str:
    return f"https://api.telegram.org/bot{bot_token}/{method}"


def send_listing(
    bot_token: str,
    chat_id: str,
    listing,
    url: str,
    session=None,
) -> None:
    """Send one new-listing notification; raises TelegramError on API failure."""
    price = f"{listing.price:,}".replace(",", " ")
    text = (
        f"🚗 <b>{html.escape(listing.title)}</b>\n"
        f"💰 {price} PLN\n"
        f"🔎 {html.escape(listing.search)}\n"
        f"{html.escape(url)}"
    )
    sess = session if session is not None else requests
    response = sess.post(
        _api_url(bot_token, "sendMessage"),
        json={"chat_id": chat_id, "text": text, "parse_mode": "HTML"},
        timeout=_TIMEOUT,
    )
    if response.status_code != 200:
        raise TelegramError(
            f"sendMessage failed: HTTP {response.status_code}: {response.text[:200]}"
        )


def fetch_chat_id(bot_token: str, session=None) -> str | None:
    """Chat id of the newest conversation with the bot, or None.

    The user must message the bot (e.g. /start) before this can find anything.
    """
    sess = session if session is not None else requests
    response = sess.get(_api_url(bot_token, "getUpdates"), timeout=_TIMEOUT)
    if response.status_code != 200:
        raise TelegramError(
            f"getUpdates failed: HTTP {response.status_code}: {response.text[:200]}"
        )
    for update in reversed(response.json().get("result", [])):
        message = update.get("message") or update.get("channel_post")
        if message and "chat" in message:
            return str(message["chat"]["id"])
    return None
