"""
connectors/telegram_connector.py — Telegram Bot API long-polling listener.
Filters messages by chat ID and dispatches signal text to callback.
"""
import time
from typing import Callable, Optional

import requests

from config.settings import TELEGRAM_TOKEN, TELEGRAM_CHAT_ID, RECONNECT_DELAY
from core.logger import logger


class TelegramConnector:
    """Polls Telegram Bot API for new messages from the configured chat."""

    BASE_URL = "https://api.telegram.org/bot{token}"

    def __init__(self) -> None:
        self._offset: Optional[int] = None
        self._base = self.BASE_URL.format(token=TELEGRAM_TOKEN)
        self._running = False

    # ── Fetch updates ─────────────────────────────────────
    def _get_updates(self, timeout: int = 30) -> list:
        params = {"timeout": timeout, "allowed_updates": ["message"]}
        if self._offset is not None:
            params["offset"] = self._offset

        resp = requests.get(
            f"{self._base}/getUpdates", params=params, timeout=timeout + 5
        )
        resp.raise_for_status()
        return resp.json().get("result", [])

    # ── Blocking listener ─────────────────────────────────
    def listen(self, callback: Callable[[str], None]) -> None:
        """
        Blocking loop: polls Telegram, filters by CHAT_ID,
        forwards signal text (messages starting with '#') to *callback*.
        """
        self._running = True
        logger.info("TelegramConnector: listener started (long-poll)")

        while self._running:
            try:
                updates = self._get_updates()

                for update in updates:
                    self._offset = update["update_id"] + 1

                    msg = update.get("message")
                    if msg is None:
                        continue

                    chat_id = msg.get("chat", {}).get("id")
                    if chat_id != TELEGRAM_CHAT_ID:
                        continue

                    text: str = msg.get("text", "")
                    if not text:
                        continue

                    logger.info(f"TelegramConnector: received message from {chat_id}")

                    # Forward any signal-like message
                    if text.startswith("#"):
                        logger.info(f"TelegramConnector: signal detected → {text[:80]}")
                        try:
                            callback(text)
                        except Exception as exc:
                            logger.error(f"TelegramConnector: callback error → {exc}")

            except requests.exceptions.RequestException as exc:
                logger.warning(f"TelegramConnector: network error → {exc}")
                time.sleep(RECONNECT_DELAY)
            except Exception as exc:
                logger.error(f"TelegramConnector: unexpected error → {exc}")
                time.sleep(RECONNECT_DELAY)

    def stop(self) -> None:
        self._running = False
        logger.info("TelegramConnector: stopping listener")
