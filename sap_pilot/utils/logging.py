"""
Structured logging for SAP GUI automation.

Every action is logged with timestamps for audit trails.
Finance teams often need to prove what was done and when.

Usage:
    setup_logging()  # Call once at start
    setup_logging(log_dir="logs", level="DEBUG")

Log format:
    2026-02-27 10:23:01.123 | INFO  | session.py:45 | SET wnd[0]/usr/ctxtDD_BUKRS-LOW = "1000"
"""

from __future__ import annotations

import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional


def setup_logging(
    level: str = "INFO",
    log_dir: Optional[str] = None,
    log_file: Optional[str] = None,
    console: bool = True,
    format_style: str = "detailed",
) -> logging.Logger:
    """
    Configure logging for sap_pilot.

    Args:
        level: Log level (DEBUG, INFO, WARNING, ERROR)
        log_dir: Directory for log files (creates timestamped files)
        log_file: Specific log file path (overrides log_dir)
        console: Also log to console
        format_style: "detailed" or "simple"

    Returns:
        The root sap_pilot logger.
    """
    logger = logging.getLogger("sap_pilot")
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))

    # Clear existing handlers
    logger.handlers.clear()

    # Choose format
    if format_style == "detailed":
        fmt = "%(asctime)s.%(msecs)03d | %(levelname)-5s | %(module)s:%(lineno)d | %(message)s"
        datefmt = "%Y-%m-%d %H:%M:%S"
    else:
        fmt = "%(asctime)s | %(levelname)s | %(message)s"
        datefmt = "%H:%M:%S"

    formatter = logging.Formatter(fmt, datefmt=datefmt)

    # Console handler
    if console:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)

    # File handler
    filepath = None
    if log_file:
        filepath = Path(log_file)
    elif log_dir:
        dirpath = Path(log_dir)
        dirpath.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        filepath = dirpath / f"sap_pilot_{timestamp}.log"

    if filepath:
        filepath.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(filepath, encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
        logger.info("Log file: %s", filepath)

    return logger


class ActionLogger:
    """
    Specialized logger that records every SAP GUI action.

    Writes a structured log that can be used as an audit trail.
    """

    def __init__(self, filepath: Optional[str] = None):
        self._entries: list[dict] = []
        self._filepath = filepath

    def log(self, action: str, element_id: str = "", value: str = "", **extra):
        """Log a single action."""
        entry = {
            "timestamp": datetime.now().isoformat(timespec="milliseconds"),
            "action": action,
            "element_id": element_id,
            "value": value,
            **extra,
        }
        self._entries.append(entry)

        # Append to file immediately if configured
        if self._filepath:
            self._write_entry(entry)

    def _write_entry(self, entry: dict):
        """Append a single entry to the log file."""
        parts = [entry["timestamp"], entry["action"]]
        if entry.get("element_id"):
            parts.append(entry["element_id"])
        if entry.get("value"):
            parts.append(f'= "{entry["value"]}"')

        line = " | ".join(parts) + "\n"

        with open(self._filepath, "a", encoding="utf-8") as f:
            f.write(line)

    @property
    def entries(self) -> list[dict]:
        return list(self._entries)

    def save(self, filepath: str):
        """Save all entries to a JSON file."""
        import json
        from pathlib import Path

        path = Path(filepath)
        path.parent.mkdir(parents=True, exist_ok=True)

        with open(path, "w", encoding="utf-8") as f:
            json.dump(self._entries, f, indent=2, ensure_ascii=False)
