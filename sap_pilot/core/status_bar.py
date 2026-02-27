"""
StatusBar — Read SAP GUI status bar messages after actions.

SAP communicates results through the status bar at the bottom of the window.
Message types:
    S = Success
    W = Warning
    E = Error
    A = Abort
    I = Information
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class StatusMessage:
    """Parsed status bar message."""

    message_type: str  # S, W, E, A, I
    text: str
    message_id: str  # e.g., "F5" (message class)
    message_number: str  # e.g., "312"

    @property
    def is_error(self) -> bool:
        return self.message_type in ("E", "A")

    @property
    def is_warning(self) -> bool:
        return self.message_type == "W"

    @property
    def is_success(self) -> bool:
        return self.message_type == "S"

    @property
    def is_info(self) -> bool:
        return self.message_type == "I"

    def __str__(self) -> str:
        return f"[{self.message_type}] {self.text} ({self.message_id}-{self.message_number})"

    def __bool__(self) -> bool:
        """True if there is a message, False if empty."""
        return bool(self.text)


class StatusBar:
    """
    Wrapper for the SAP GUI status bar (GuiStatusbar).

    Usage:
        sbar = session.status_bar
        if sbar.message_type == "E":
            print(f"Error: {sbar.text}")

        msg = sbar.message
        if msg.is_error:
            handle_error(msg)
    """

    def __init__(self, com_obj):
        self._sbar = com_obj

    @property
    def text(self) -> str:
        """Status bar message text."""
        if self._sbar is None:
            return ""
        try:
            return str(self._sbar.Text)
        except Exception:
            return ""

    @property
    def message_type(self) -> str:
        """Message type: S (success), W (warning), E (error), A (abort), I (info)."""
        if self._sbar is None:
            return ""
        try:
            return str(self._sbar.MessageType)
        except Exception:
            return ""

    @property
    def message_id(self) -> str:
        """Message class/ID (e.g., 'F5')."""
        if self._sbar is None:
            return ""
        try:
            return str(self._sbar.MessageId) if hasattr(self._sbar, "MessageId") else ""
        except Exception:
            return ""

    @property
    def message_number(self) -> str:
        """Message number within the class."""
        if self._sbar is None:
            return ""
        try:
            return str(self._sbar.MessageNumber) if hasattr(self._sbar, "MessageNumber") else ""
        except Exception:
            return ""

    @property
    def message(self) -> StatusMessage:
        """Get a parsed StatusMessage object."""
        return StatusMessage(
            message_type=self.message_type,
            text=self.text,
            message_id=self.message_id,
            message_number=self.message_number,
        )

    def has_error(self) -> bool:
        """Quick check if status bar shows an error."""
        return self.message_type in ("E", "A")

    def has_warning(self) -> bool:
        """Quick check if status bar shows a warning."""
        return self.message_type == "W"

    def raise_on_error(self):
        """Raise an exception if the status bar contains an error message."""
        if self.has_error():
            raise SAPStatusError(self.message)

    def __repr__(self) -> str:
        return f"StatusBar(type={self.message_type!r}, text={self.text!r})"


class SAPStatusError(Exception):
    """Raised when an SAP status bar error is detected."""

    def __init__(self, message: StatusMessage):
        super().__init__(str(message))
        self.status_message = message
