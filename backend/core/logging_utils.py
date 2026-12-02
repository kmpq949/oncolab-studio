"""Structured local application logging with in-memory ring buffer for workstation diagnostics."""

from __future__ import annotations

import logging
from collections import deque
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any


class RingBufferHandler(logging.Handler):
    """Keeps the most recent structured log entries in memory for local UI inspection."""

    def __init__(self, capacity: int = 500) -> None:
        super().__init__()
        self._entries: deque[dict[str, Any]] = deque(maxlen=capacity)

    def emit(self, record: logging.LogRecord) -> None:
        self._entries.append(
            {
                "timestamp": datetime.now(UTC).isoformat(),
                "level": record.levelname,
                "logger": record.name,
                "message": self.format(record),
            }
        )

    def list_entries(self, limit: int = 200) -> list[dict[str, Any]]:
        items = list(self._entries)
        return items[-max(1, min(limit, len(items) or 1)) :]


_RING_HANDLER = RingBufferHandler(capacity=500)


def configure_logging(logs_dir: Path) -> logging.Logger:
    """Configure rotating local file logger plus memory ring buffer."""
    logs_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("oncolab")
    logger.setLevel(logging.INFO)

    if not logger.handlers:
        fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
        file_handler = RotatingFileHandler(
            logs_dir / "oncolab.log",
            maxBytes=5 * 1024 * 1024,
            backupCount=5,
            encoding="utf-8",
        )
        file_handler.setFormatter(fmt)
        _RING_HANDLER.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(file_handler)
        logger.addHandler(_RING_HANDLER)
    return logger


def get_recent_logs(limit: int = 200) -> list[dict[str, Any]]:
    return _RING_HANDLER.list_entries(limit=limit)
