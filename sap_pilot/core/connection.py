"""
SAPConnection — Wrapper for a GuiConnection COM object.

Represents a connection to a specific SAP system.
Each connection can have multiple sessions (up to 6 typically).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from sap_pilot.core.application import SAPApplication

logger = logging.getLogger(__name__)


class SAPConnection:
    """
    Wrapper for GuiConnection.

    Usage:
        conn = app.open_connection("PRD", sync=True)
        session = conn.sessions[0]
        new_session = conn.create_session()
    """

    def __init__(self, gui_connection, app: SAPApplication):
        self._conn = gui_connection
        self._app = app
        logger.debug(
            "SAPConnection initialized: %s (sessions: %d)",
            self.description,
            self.session_count,
        )

    @property
    def description(self) -> str:
        """Connection description / system name."""
        try:
            return self._conn.Description
        except Exception:
            return "unknown"

    @property
    def session_count(self) -> int:
        """Number of active sessions on this connection."""
        return self._conn.Children.Count

    @property
    def sessions(self) -> list:
        """List of SAPSession objects on this connection."""
        from sap_pilot.core.session import SAPSession

        result = []
        for i in range(self._conn.Children.Count):
            result.append(SAPSession(self._conn.Children(i), self))
        return result

    def session(self, index: int = 0) -> "SAPSession":
        """Get a specific session by index."""
        from sap_pilot.core.session import SAPSession

        if index >= self._conn.Children.Count:
            raise IndexError(
                f"Session index {index} out of range. "
                f"Only {self._conn.Children.Count} sessions available."
            )
        return SAPSession(self._conn.Children(index), self)

    def create_session(self) -> "SAPSession":
        """
        Create a new session on this connection.

        SAP typically allows up to 6 sessions per connection.
        On SAP 6.8, the limit may be lower (often 3).

        Raises RuntimeError if no more sessions can be created.
        """
        from sap_pilot.core.session import SAPSession

        before_count = self._conn.Children.Count
        logger.info("Creating new session (current count: %d)", before_count)

        try:
            self._conn.Children(0).CreateSession()
        except Exception as exc:
            raise RuntimeError(
                f"Cannot create new session. Current count: {before_count}. "
                f"SAP may have reached the session limit."
            ) from exc

        # Wait for the new session to appear
        import time
        for _ in range(50):  # up to 5 seconds
            if self._conn.Children.Count > before_count:
                break
            time.sleep(0.1)
        else:
            raise RuntimeError("New session did not appear within 5 seconds.")

        new_idx = self._conn.Children.Count - 1
        new_session = SAPSession(self._conn.Children(new_idx), self)
        logger.info("New session created: index %d", new_idx)
        return new_session

    def close(self):
        """Close this connection (ends all sessions)."""
        logger.info("Closing connection: %s", self.description)
        try:
            self._conn.CloseConnection()
        except Exception as exc:
            logger.warning("Error closing connection: %s", exc)

    @property
    def raw(self):
        """Access the underlying COM object directly."""
        return self._conn

    def __repr__(self) -> str:
        return (
            f"SAPConnection(description={self.description!r}, "
            f"sessions={self.session_count})"
        )
