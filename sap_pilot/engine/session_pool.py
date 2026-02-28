"""
SessionPool — Manage multiple SAP sessions for reuse and parallel execution.

Instead of creating/destroying sessions for each operation, the pool
maintains a set of ready sessions that can be checked out and returned.

SAP typically allows up to 6 sessions per connection.
SAP 6.8 may limit this to 3.

Usage:
    pool = SessionPool(app, connection_name="PRD", max_sessions=3)
    pool.initialize()

    session = pool.acquire()   # get a session
    # ... do work ...
    pool.release(session)      # return it

    # Or use context manager:
    with pool.session() as session:
        session.start_transaction("FBL1N")
        # ...
"""

from __future__ import annotations

import logging
import threading
import time
from contextlib import contextmanager
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from sap_pilot.core.application import SAPApplication
    from sap_pilot.core.connection import SAPConnection
    from sap_pilot.core.session import SAPSession

logger = logging.getLogger(__name__)


class SessionPool:
    """
    Pool of SAP GUI sessions for efficient reuse and parallel execution.

    Thread-safe — multiple threads can acquire/release sessions concurrently.
    """

    def __init__(
        self,
        app: "SAPApplication",
        connection_name: Optional[str] = None,
        max_sessions: int = 3,
    ):
        """
        Args:
            app: SAPApplication instance
            connection_name: Name of SAP connection. If None, uses first existing connection.
            max_sessions: Maximum number of sessions to create (default 3 for SAP 6.8 safety)
        """
        self._app = app
        self._connection_name = connection_name
        self._max_sessions = max_sessions
        self._connection: Optional["SAPConnection"] = None

        self._available: list["SAPSession"] = []
        self._in_use: set[int] = set()  # session indices
        self._lock = threading.Lock()
        self._initialized = False

    @property
    def size(self) -> int:
        """Total number of sessions in the pool."""
        with self._lock:
            return len(self._available) + len(self._in_use)

    @property
    def available_count(self) -> int:
        """Number of sessions available for checkout."""
        with self._lock:
            return len(self._available)

    @property
    def in_use_count(self) -> int:
        """Number of sessions currently checked out."""
        with self._lock:
            return len(self._in_use)

    def initialize(self, pre_create: int = 1):
        """
        Initialize the pool with session(s).

        Args:
            pre_create: Number of sessions to create upfront.
                        Others are created on demand.
        """
        logger.info("Initializing session pool (max=%d, pre_create=%d)",
                     self._max_sessions, pre_create)

        # Get or create connection
        if self._connection_name:
            self._connection = self._app.open_connection(
                self._connection_name, sync=True,
            )
        else:
            connections = self._app.connections
            if connections:
                self._connection = connections[0]
            else:
                raise RuntimeError(
                    "No SAP connection available. "
                    "Provide a connection_name or ensure SAP GUI has an active connection."
                )

        # Pre-create sessions
        initial_sessions = self._connection.sessions
        for sess in initial_sessions[:pre_create]:
            self._available.append(sess)

        # Create additional sessions if needed
        while len(self._available) < pre_create and self.size < self._max_sessions:
            try:
                new_session = self._connection.create_session()
                self._available.append(new_session)
            except Exception as exc:
                logger.warning("Could not create additional session: %s", exc)
                break

        self._initialized = True
        logger.info("Session pool initialized: %d sessions ready", len(self._available))

    def acquire(self, timeout: float = 30.0) -> "SAPSession":
        """
        Acquire a session from the pool.

        If no sessions are available, waits up to timeout seconds.
        Creates a new session if pool hasn't reached max_sessions.

        Raises TimeoutError if no session becomes available.
        """
        deadline = time.monotonic() + timeout

        while time.monotonic() < deadline:
            with self._lock:
                # Try to get an available session
                if self._available:
                    session = self._available.pop(0)
                    self._in_use.add(id(session))
                    logger.debug("Session acquired (available=%d, in_use=%d)",
                                 len(self._available), len(self._in_use))
                    return session

                # Try to create a new session
                if self.size < self._max_sessions and self._connection:
                    try:
                        session = self._connection.create_session()
                        self._in_use.add(id(session))
                        logger.info("New session created for pool (total=%d)", self.size)
                        return session
                    except Exception as exc:
                        logger.debug("Could not create new session: %s", exc)

            # Wait and retry
            time.sleep(0.5)

        raise TimeoutError(
            f"Could not acquire session within {timeout}s. "
            f"Pool: {self.available_count} available, {self.in_use_count} in use, "
            f"max={self._max_sessions}"
        )

    def release(self, session: "SAPSession"):
        """
        Return a session to the pool for reuse.

        Resets the session to the SAP Easy Access screen.
        """
        with self._lock:
            self._in_use.discard(id(session))

            # Reset session to clean state
            try:
                session.send_command("/n")  # Go to Easy Access
                session.wait_for_ready(timeout=5)
            except Exception as exc:
                logger.warning("Could not reset session: %s", exc)

            self._available.append(session)
            logger.debug("Session released (available=%d, in_use=%d)",
                         len(self._available), len(self._in_use))

    @contextmanager
    def session(self, timeout: float = 30.0):
        """
        Context manager for acquiring and releasing a session.

        Usage:
            with pool.session() as sess:
                sess.start_transaction("FBL1N")
                ...
        """
        sess = self.acquire(timeout)
        try:
            yield sess
        finally:
            self.release(sess)

    def close_all(self):
        """Close all sessions in the pool."""
        with self._lock:
            for session in self._available:
                try:
                    session.close()
                except Exception:
                    pass
            self._available.clear()
            self._in_use.clear()

        logger.info("All sessions closed")

    def __repr__(self) -> str:
        return (
            f"SessionPool(available={self.available_count}, "
            f"in_use={self.in_use_count}, max={self._max_sessions})"
        )
