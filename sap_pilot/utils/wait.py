"""
Smart wait utilities — Never use time.sleep() in SAP automation.

Instead of blind waits, poll for specific conditions:
- Session no longer busy
- Element appears on screen
- Transaction changes
- Status bar has a message

This is critical for SAP 6.8 on slower servers where response
times are unpredictable.
"""

from __future__ import annotations

import logging
import time
from typing import Callable, Optional

logger = logging.getLogger(__name__)


def wait_for_ready(
    session,
    timeout: float = 30.0,
    poll_interval: float = 0.05,
) -> bool:
    """
    Wait until the SAP session is no longer busy.

    Args:
        session: Raw GuiSession COM object
        timeout: Maximum wait time in seconds
        poll_interval: Time between checks

    Returns:
        True if session became ready, False if timeout.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if not session.Busy:
                return True
        except Exception:
            pass
        time.sleep(poll_interval)

    logger.warning("wait_for_ready: timeout after %.1fs", timeout)
    return False


def wait_for_element(
    session,
    element_id: str,
    timeout: float = 15.0,
    poll_interval: float = 0.1,
) -> bool:
    """
    Wait for a specific element to appear on the screen.

    Useful after screen transitions where elements load asynchronously.

    Args:
        session: Raw GuiSession COM object
        element_id: Full element ID to wait for
        timeout: Maximum wait time in seconds
        poll_interval: Time between checks

    Returns:
        True if element appeared, False if timeout.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            session.FindById(element_id)
            return True
        except Exception:
            pass
        time.sleep(poll_interval)

    logger.warning("wait_for_element(%s): timeout after %.1fs", element_id, timeout)
    return False


def wait_for_element_gone(
    session,
    element_id: str,
    timeout: float = 15.0,
    poll_interval: float = 0.1,
) -> bool:
    """
    Wait for a specific element to disappear from the screen.

    Useful when waiting for a popup to close or a loading indicator to vanish.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            session.FindById(element_id)
            # Still there — keep waiting
        except Exception:
            return True  # Element gone
        time.sleep(poll_interval)

    logger.warning("wait_for_element_gone(%s): timeout after %.1fs", element_id, timeout)
    return False


def wait_for_transaction(
    session,
    tcode: str,
    timeout: float = 15.0,
    poll_interval: float = 0.2,
) -> bool:
    """
    Wait until the current transaction matches the expected one.

    Args:
        session: Raw GuiSession COM object
        tcode: Expected transaction code
        timeout: Maximum wait time

    Returns:
        True if transaction matched, False if timeout.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            current = session.Info.Transaction
            if current == tcode:
                return True
        except Exception:
            pass
        time.sleep(poll_interval)

    logger.warning("wait_for_transaction(%s): timeout after %.1fs", tcode, timeout)
    return False


def wait_for_status_bar(
    session,
    message_type: Optional[str] = None,
    timeout: float = 10.0,
    poll_interval: float = 0.1,
) -> Optional[dict]:
    """
    Wait for a status bar message to appear.

    Args:
        session: Raw GuiSession COM object
        message_type: Expected message type (S, E, W, A, I) or None for any
        timeout: Maximum wait time

    Returns:
        Dict with message info, or None if timeout.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            sbar = session.FindById("wnd[0]/sbar")
            msg_type = sbar.MessageType
            msg_text = sbar.Text

            if msg_text:
                if message_type is None or msg_type == message_type:
                    return {
                        "type": msg_type,
                        "text": msg_text,
                    }
        except Exception:
            pass
        time.sleep(poll_interval)

    return None


def wait_for_window_count(
    session,
    expected_count: int,
    timeout: float = 10.0,
    poll_interval: float = 0.1,
) -> bool:
    """
    Wait until the number of windows matches expected count.

    Useful for waiting for popups to appear (count > 1)
    or close (count == 1).
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            count = session.Children.Count
            if count == expected_count:
                return True
        except Exception:
            pass
        time.sleep(poll_interval)

    logger.warning(
        "wait_for_window_count(%d): timeout after %.1fs", expected_count, timeout,
    )
    return False


def wait_for_condition(
    check_fn: Callable[[], bool],
    timeout: float = 15.0,
    poll_interval: float = 0.1,
    description: str = "condition",
) -> bool:
    """
    Generic wait for any condition to become True.

    Args:
        check_fn: Function that returns True when condition is met
        timeout: Maximum wait time
        poll_interval: Time between checks
        description: Description for logging

    Returns:
        True if condition met, False if timeout.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if check_fn():
                return True
        except Exception:
            pass
        time.sleep(poll_interval)

    logger.warning("wait_for_condition(%s): timeout after %.1fs", description, timeout)
    return False
