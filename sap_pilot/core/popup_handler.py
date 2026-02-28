"""
PopupHandler — Automatic detection and handling of SAP GUI popups.

SAP creates modal windows (wnd[1], wnd[2], etc.) for confirmations,
error messages, information popups, and system messages.

The PopupHandler intercepts these after every action and either:
1. Auto-handles them (press Enter, click Yes/No, etc.)
2. Pauses for user inspection (unknown popups)
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Callable, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from sap_pilot.core.session import SAPSession

logger = logging.getLogger(__name__)


@dataclass
class PopupRule:
    """
    A rule for matching and handling a specific popup pattern.

    Rules are checked in order of priority (lower = checked first).
    The first matching rule handles the popup.
    """

    name: str
    priority: int = 100

    # Match criteria (all specified conditions must match)
    text_contains: Optional[str] = None
    text_exact: Optional[str] = None
    title_contains: Optional[str] = None
    window_type: Optional[str] = None

    # Action to take
    action: str = "press_enter"  # press_enter, press_button, press_yes, press_no, dismiss, pause, custom
    button_id: Optional[str] = None  # for action="press_button"
    custom_handler: Optional[Callable] = None  # for action="custom"

    # Result tag (returned to caller)
    result: str = "handled"

    def matches(self, popup_info: dict) -> bool:
        """Check if this rule matches a popup."""
        full_text = popup_info.get("full_text", "").lower()
        title = popup_info.get("title", "").lower()
        wtype = popup_info.get("type", "")

        if self.text_contains and self.text_contains.lower() not in full_text:
            return False
        if self.text_exact and self.text_exact.lower() != full_text:
            return False
        if self.title_contains and self.title_contains.lower() not in title:
            return False
        if self.window_type and self.window_type != wtype:
            return False

        return True


class PopupHandler:
    """
    Handles popups that appear during SAP GUI automation.

    Usage:
        handler = PopupHandler()

        # Register rules for known popups
        handler.register(
            name="no_data",
            text_contains="No data",
            action="press_enter",
            result="no_data",
        )

        handler.register(
            name="save_confirm",
            text_contains="save",
            action="press_no",
            result="save_declined",
        )

        # Attach to session
        session.popup_handler = handler
    """

    def __init__(self):
        self._rules: list[PopupRule] = []
        self._history: list[dict] = []
        self._on_unknown: str = "log"  # "log", "pause", "raise"

    def register(self, **kwargs) -> PopupHandler:
        """
        Register a popup handling rule.

        Returns self for chaining.
        """
        rule = PopupRule(**kwargs)
        self._rules.append(rule)
        self._rules.sort(key=lambda r: r.priority)
        logger.debug("Popup rule registered: %s (priority=%d)", rule.name, rule.priority)
        return self

    def register_rule(self, rule: PopupRule) -> PopupHandler:
        """Register a pre-built PopupRule object."""
        self._rules.append(rule)
        self._rules.sort(key=lambda r: r.priority)
        return self

    def on_unknown(self, behavior: str) -> PopupHandler:
        """
        Set behavior for unknown (unmatched) popups.

        Args:
            behavior: "log" (default), "pause", or "raise"
        """
        self._on_unknown = behavior
        return self

    def handle(
        self,
        session: SAPSession,
        popup_window,
        popup_info: dict,
    ) -> str:
        """
        Handle a popup window.

        Finds the first matching rule and executes its action.
        Returns the result tag from the matching rule.
        """
        wnd_id = popup_info.get("window_id", "wnd[1]")
        logger.info(
            "Handling popup %s: title=%r text=%r",
            wnd_id,
            popup_info.get("title", ""),
            popup_info.get("full_text", "")[:80],
        )

        # Find matching rule
        for rule in self._rules:
            if rule.matches(popup_info):
                logger.info("Popup matched rule: %s → action=%s", rule.name, rule.action)
                self._execute_action(session, popup_window, popup_info, rule)
                self._record_history(popup_info, rule.name, rule.result)
                return rule.result

        # No rule matched — unknown popup
        return self._handle_unknown(session, popup_window, popup_info)

    def _execute_action(
        self,
        session: SAPSession,
        popup_window,
        popup_info: dict,
        rule: PopupRule,
    ):
        """Execute the action specified by a rule."""
        wnd_id = popup_info.get("window_id", "wnd[1]")

        if rule.action == "press_enter":
            popup_window.SendVKey(0)

        elif rule.action == "press_yes":
            # Try common Yes button IDs
            for btn_id in [f"{wnd_id}/usr/btnBUTTON_1", f"{wnd_id}/usr/btnSPOP-OPTION1"]:
                try:
                    session.find_by_id(btn_id).Press()
                    return
                except Exception:
                    continue
            # Fallback: press Enter (usually selects default/Yes)
            popup_window.SendVKey(0)

        elif rule.action == "press_no":
            # Try common No button IDs
            for btn_id in [f"{wnd_id}/usr/btnBUTTON_2", f"{wnd_id}/usr/btnSPOP-OPTION2"]:
                try:
                    session.find_by_id(btn_id).Press()
                    return
                except Exception:
                    continue
            # Fallback: press F12 (Cancel)
            popup_window.SendVKey(12)

        elif rule.action == "dismiss":
            # Try closing the window
            try:
                popup_window.Close()
            except Exception:
                popup_window.SendVKey(0)

        elif rule.action == "press_button":
            if rule.button_id:
                session.find_by_id(rule.button_id).Press()
            else:
                logger.warning("press_button action with no button_id — pressing Enter")
                popup_window.SendVKey(0)

        elif rule.action == "custom":
            if rule.custom_handler:
                rule.custom_handler(session, popup_window, popup_info)
            else:
                logger.warning("custom action with no handler — pressing Enter")
                popup_window.SendVKey(0)

        elif rule.action == "pause":
            self._pause_for_inspection(session, popup_window, popup_info)

        else:
            logger.warning("Unknown action %r — pressing Enter", rule.action)
            popup_window.SendVKey(0)

    def _handle_unknown(
        self,
        session: SAPSession,
        popup_window,
        popup_info: dict,
    ) -> str:
        """Handle a popup that didn't match any rule."""
        msg = (
            f"Unknown popup: title={popup_info.get('title', '')!r}, "
            f"text={popup_info.get('full_text', '')!r}"
        )

        self._record_history(popup_info, "UNKNOWN", "unknown")

        if self._on_unknown == "raise":
            raise UnexpectedPopupError(msg, popup_info)
        elif self._on_unknown == "pause":
            self._pause_for_inspection(session, popup_window, popup_info)
        else:
            logger.warning("UNKNOWN POPUP (not handled): %s", msg)

        return "unknown"

    def _pause_for_inspection(self, session, popup_window, popup_info):
        """Pause and dump popup details for manual inspection."""
        from sap_pilot.discovery.inspector import inspect_window

        logger.warning("=" * 60)
        logger.warning("PAUSED — Unknown popup detected!")
        logger.warning("Window: %s", popup_info.get("window_id"))
        logger.warning("Title: %s", popup_info.get("title"))
        logger.warning("Text: %s", popup_info.get("full_text"))
        logger.warning("Type: %s", popup_info.get("type"))
        logger.warning("-" * 60)

        # Dump the popup's element tree
        try:
            tree = inspect_window(session, popup_info.get("window_id", "wnd[1]"))
            for item in tree:
                logger.warning("  %s", item.summary())
        except Exception as exc:
            logger.warning("Could not inspect popup: %s", exc)

        logger.warning("=" * 60)

    def _record_history(self, popup_info: dict, rule_name: str, result: str):
        """Record popup event in history."""
        self._history.append({
            "window_id": popup_info.get("window_id"),
            "title": popup_info.get("title"),
            "text": popup_info.get("full_text", "")[:200],
            "rule": rule_name,
            "result": result,
        })

    @property
    def history(self) -> list[dict]:
        """History of all popups handled."""
        return list(self._history)

    def clear_history(self):
        """Clear popup history."""
        self._history.clear()

    @classmethod
    def default(cls) -> PopupHandler:
        """
        Create a PopupHandler with common default rules.

        Covers the most frequent SAP popups.
        """
        handler = cls()

        # Information/system messages — just dismiss
        handler.register(
            name="information_popup",
            title_contains="information",
            action="press_enter",
            result="info_dismissed",
            priority=50,
        )

        # "No data found" variants
        handler.register(
            name="no_data",
            text_contains="no data",
            action="press_enter",
            result="no_data",
            priority=40,
        )

        handler.register(
            name="no_items",
            text_contains="no items",
            action="press_enter",
            result="no_data",
            priority=40,
        )

        handler.register(
            name="list_empty",
            text_contains="list contains no data",
            action="press_enter",
            result="no_data",
            priority=40,
        )

        # Session timeout warning
        handler.register(
            name="timeout_warning",
            text_contains="timeout",
            action="press_enter",
            result="timeout_dismissed",
            priority=30,
        )

        # Multiple logon popup
        handler.register(
            name="multiple_logon",
            text_contains="multiple logon",
            action="press_enter",
            result="multiple_logon_accepted",
            priority=30,
        )

        # Catch-all: log unknown popups
        handler.on_unknown("log")

        return handler


class UnexpectedPopupError(Exception):
    """Raised when an unhandled popup is encountered in strict mode."""

    def __init__(self, message: str, popup_info: dict):
        super().__init__(message)
        self.popup_info = popup_info
