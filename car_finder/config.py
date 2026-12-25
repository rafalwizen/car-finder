"""Configuration loaded from environment variables and an optional .env file."""

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"


def _load_env_file(path: Path) -> None:
    """Load KEY=VALUE lines from path into os.environ; never overrides existing values."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass(frozen=True)
class Config:
    agentmail_api_key: str
    agentmail_inbox_id: str
    telegram_bot_token: str
    telegram_chat_id: str
    poll_interval: int  # seconds between inbox polls
    db_path: Path


def load_config() -> Config:
    """Build Config from the environment; raises ValueError on missing required vars."""
    _load_env_file(ENV_FILE)
    required = (
        "AGENTMAIL_API_KEY",
        "AGENTMAIL_INBOX_ID",
        "TELEGRAM_BOT_TOKEN",
        "TELEGRAM_CHAT_ID",
    )
    missing = [name for name in required if not os.environ.get(name)]
    if missing:
        raise ValueError(f"Missing required environment variables: {', '.join(missing)}")
    db_path = Path(os.environ.get("DB_PATH", str(PROJECT_ROOT / "data" / "car_finder.db")))
    return Config(
        agentmail_api_key=os.environ["AGENTMAIL_API_KEY"],
        agentmail_inbox_id=os.environ["AGENTMAIL_INBOX_ID"],
        telegram_bot_token=os.environ["TELEGRAM_BOT_TOKEN"],
        telegram_chat_id=os.environ["TELEGRAM_CHAT_ID"],
        poll_interval=int(os.environ.get("POLL_INTERVAL", "600")),
        db_path=db_path,
    )
