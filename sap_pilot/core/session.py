"""
SAPSession — The main workhorse for interacting with SAP GUI.

Wraps GuiSession and provides methods for navigating transactions,
interacting with screen elements, and handling popups.
"""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING, Any, Optional

if TYPE_CHECKING:
    from sap_pilot.core.connection import SAPConnection
    from sap_pilot.core.popup_handler import PopupHandler

logger = logging.getLogger(__name__)


class SAPSession:
    """
    Wrapper for GuiSession — the primary interface for SAP GUI automation.

    Usage:
        session.start_transaction("FBL1N")
        session.set_text("wnd[0]/usr/ctxtDD_BUKRS-LOW", "1000")
        session.press("wnd[0]/tbar[1]/btn[8]")
        data = session.find_alv_grid().read_all_rows()
    """

    def __init__(self, gui_session, connection: SAPConnection):
        self._session = gui_session
        self._connection = connection
        self._popup_handler: Optional[PopupHandler] = None
        self._action_log: list[dict] = []

    @property
    def popup_handler(self) -> Optional[PopupHandler]:
        return self._popup_handler

    @popup_handler.setter
    def popup_handler(self, handler: PopupHandler):
        self._popup_handler = handler

    @property
    def info(self) -> dict:
        """Session info: system, client, user, language, transaction."""
        try:
            return {
                "system_name": self._session.Info.SystemName,
                "client": self._session.Info.Client,
                "user": self._session.Info.User,
                "language": self._session.Info.Language,
                "transaction": self._session.Info.Transaction,
                "screen_number": self._session.Info.ScreenNumber,
                "program": self._session.Info.Program,
            }
        except Exception:
            return {}

    @property
    def transaction(self) -> str:
        """Currently active transaction code."""
        try:
            return self._session.Info.Transaction
        except Exception:
            return ""

    @property
    def is_busy(self) -> bool:
        """Whether the session is currently processing a request."""
        try:
            return self._session.Busy
        except Exception:
            return False

    @property
    def window_count(self) -> int:
        """Number of open windows (1 = normal, >1 = popup present)."""
        try:
            return self._session.Children.Count
        except Exception:
            return 0

    @property
    def active_window(self):
        """The currently active window COM object."""
        return self._session.ActiveWindow

    @property
    def status_bar(self) -> "StatusBar":
        """Access the status bar of the main window."""
        from sap_pilot.core.status_bar import StatusBar
        try:
            sbar = self._session.FindById("wnd[0]/sbar")
            return StatusBar(sbar)
        except Exception:
            return StatusBar(None)

    # ── Navigation ──────────────────────────────────────────────────

    def start_transaction(self, tcode: str):
        """
        Navigate to a transaction code.

        Uses /n prefix to end current transaction and start new one.
        """
        logger.info("Starting transaction: %s", tcode)
        self._log_action("start_transaction", tcode=tcode)

        self._session.FindById("wnd[0]/tbar[0]/okcd").Text = f"/n{tcode}"
        self._session.FindById("wnd[0]").SendVKey(0)  # Enter

        self.wait_for_ready()
        self._check_popups()

    def send_command(self, command: str):
        """
        Send a command to the OK Code field (command bar).

        Examples: "/nFBL1N", "/o" (new session), "/nend" (logoff)
        """
        logger.debug("Sending command: %s", command)
        self._log_action("send_command", command=command)

        self._session.FindById("wnd[0]/tbar[0]/okcd").Text = command
        self._session.FindById("wnd[0]").SendVKey(0)

        self.wait_for_ready()
        self._check_popups()

    def login(
        self,
        client: str,
        user: str,
        password: str,
        language: str = "EN",
    ):
        """
        Log in to SAP on the login screen (transaction code is empty or S000).

        Args:
            client: SAP client number (e.g., "100")
            user: SAP username
            password: SAP password
            language: Logon language (default: "EN")
        """
        logger.info("Logging in as user: %s, client: %s", user, client)
        self._log_action("login", user=user, client=client)

        try:
            self.set_text("wnd[0]/usr/txtRSYST-MESSION", client)
            self.set_text("wnd[0]/usr/txtRSYST-BNAME", user)
            self.set_text("wnd[0]/usr/pwdRSYST-BCODE", password)
            self.set_text("wnd[0]/usr/txtRSYST-LANGU", language)
        except Exception:
            # Some SAP versions use different field IDs for login
            self.set_text("wnd[0]/usr/txtRSYST-MANDT", client)
            self.set_text("wnd[0]/usr/txtRSYST-BNAME", user)
            self.set_text("wnd[0]/usr/pwdRSYST-BCODE", password)
            self.set_text("wnd[0]/usr/txtRSYST-LANGU", language)

        self.press_enter()
        self.wait_for_ready()

        # Handle "multiple logon" popup if it appears
        self._check_popups()

    # ── Element Interaction ─────────────────────────────────────────

    def find_by_id(self, element_id: str):
        """
        Find an element by its full ID path.

        This is the FASTEST lookup method — O(1) direct access.
        Always prefer this over find_by_name.

        Returns the raw COM element or raises if not found.
        """
        try:
            return self._session.FindById(element_id)
        except Exception as exc:
            raise ElementNotFoundError(
                f"Element not found: '{element_id}'. "
                f"Use inspect_screen() to dump all available element IDs.",
                element_id=element_id,
                session=self,
            ) from exc

    def find_by_name(self, name: str, type_num: Optional[int] = None):
        """
        Find an element by name, optionally with numeric type for performance.

        Slower than find_by_id — use only when ID is not known.

        Args:
            name: Element name
            type_num: Numeric type constant (see application.SAP_GUI_TYPES).
                      Using this is faster than string-based type matching.
        """
        try:
            if type_num is not None:
                return self._session.FindByName(name, type_num)
            else:
                return self._session.FindByName(name, "")
        except Exception as exc:
            raise ElementNotFoundError(
                f"Element not found by name: '{name}' (type={type_num})",
                element_id=name,
                session=self,
            ) from exc

    def element_exists(self, element_id: str) -> bool:
        """Check if an element exists on the current screen without raising."""
        try:
            self._session.FindById(element_id)
            return True
        except Exception:
            return False

    def set_text(self, element_id: str, value: str):
        """Set the text of a text field, combo box, or date field."""
        logger.debug("SET %s = %r", element_id, value)
        self._log_action("set_text", element_id=element_id, value=value)

        elem = self.find_by_id(element_id)
        elem.Text = str(value)
        self._check_popups()

    def get_text(self, element_id: str) -> str:
        """Get the current text value of an element."""
        return str(self.find_by_id(element_id).Text)

    def press(self, element_id: str):
        """Press a button identified by its full ID."""
        logger.debug("PRESS %s", element_id)
        self._log_action("press", element_id=element_id)

        self.find_by_id(element_id).Press()
        self.wait_for_ready()
        self._check_popups()

    def press_enter(self):
        """Press Enter on the main window (SendVKey 0)."""
        logger.debug("PRESS Enter")
        self._log_action("press_enter")

        self._session.FindById("wnd[0]").SendVKey(0)
        self.wait_for_ready()
        self._check_popups()

    def press_f8(self):
        """Press F8 (Execute) — equivalent to the Execute button."""
        logger.debug("PRESS F8 (Execute)")
        self._log_action("press_f8")

        self._session.FindById("wnd[0]").SendVKey(8)
        self.wait_for_ready()
        self._check_popups()

    def send_vkey(self, vkey: int, window: str = "wnd[0]"):
        """
        Send a virtual key to a window.

        Common VKeys:
            0  = Enter
            2  = F2
            3  = F3 (Back)
            8  = F8 (Execute)
            11 = F11 (Save)
            12 = F12 (Cancel)
            71 = Ctrl+Shift+F12
        """
        logger.debug("VKEY %d on %s", vkey, window)
        self._log_action("send_vkey", vkey=vkey, window=window)

        self._session.FindById(window).SendVKey(vkey)
        self.wait_for_ready()
        self._check_popups()

    def select_radio(self, element_id: str):
        """Select a radio button."""
        logger.debug("SELECT radio %s", element_id)
        self._log_action("select_radio", element_id=element_id)

        self.find_by_id(element_id).Select()
        self._check_popups()

    def set_checkbox(self, element_id: str, checked: bool = True):
        """Set a checkbox to checked or unchecked."""
        logger.debug("CHECKBOX %s = %s", element_id, checked)
        self._log_action("set_checkbox", element_id=element_id, checked=checked)

        self.find_by_id(element_id).Selected = checked
        self._check_popups()

    def select_combo(self, element_id: str, key: str):
        """Select a value in a combo box / dropdown by its key."""
        logger.debug("COMBO %s = %r", element_id, key)
        self._log_action("select_combo", element_id=element_id, key=key)

        self.find_by_id(element_id).Key = key
        self._check_popups()

    def set_focus(self, element_id: str):
        """Set focus to an element."""
        self.find_by_id(element_id).SetFocus()

    # ── ALV Grid & Table Reading ────────────────────────────────────

    def find_alv_grid(self, window: str = "wnd[0]") -> "ALVGrid":
        """
        Find the ALV grid control on the current screen.

        Searches common paths for GuiGridView (type 141).
        Returns an ALVGrid wrapper for reading data.
        """
        from sap_pilot.core.alv_grid import ALVGrid

        # Common ALV grid paths — try them in order
        grid_paths = [
            f"{window}/usr/cntlGRID1/shellcont/shell",
            f"{window}/usr/cntlGRID1/shellcont/shell/shellcont[1]/shell",
            f"{window}/usr/cntlCONTAINER/shellcont/shell",
            f"{window}/usr/cntlALV_CONTAINER/shellcont/shell",
            f"{window}/usr/cntlCC_ALV/shellcont/shell",
        ]

        for path in grid_paths:
            try:
                grid = self._session.FindById(path)
                logger.debug("ALV grid found at: %s", path)
                return ALVGrid(grid, path)
            except Exception:
                continue

        # If common paths fail, do a deep search
        grid = self._find_shell_by_type(window, "GridView")
        if grid:
            return ALVGrid(grid[0], grid[1])

        raise ElementNotFoundError(
            "No ALV grid found on current screen. "
            "Use inspect_screen() to find the correct element path.",
            element_id="ALVGrid",
            session=self,
        )

    def find_table_control(self, element_id: str) -> "TableControl":
        """
        Get a TableControl wrapper for an old-style SAP table.

        Args:
            element_id: Full ID of the table control
                        (e.g., "wnd[0]/usr/tblSAPMF05A")
        """
        from sap_pilot.core.table_control import TableControl

        raw = self.find_by_id(element_id)
        return TableControl(raw, element_id, self)

    def _find_shell_by_type(
        self, window: str, shell_type: str
    ) -> Optional[tuple]:
        """Recursively search for a GuiShell of a specific type."""
        try:
            usr = self._session.FindById(f"{window}/usr")
            return self._search_children(usr, shell_type, f"{window}/usr")
        except Exception:
            return None

    def _search_children(self, parent, shell_type: str, parent_path: str):
        """Recursive child search for shells."""
        try:
            for i in range(parent.Children.Count):
                child = parent.Children(i)
                child_id = child.Id
                try:
                    if hasattr(child, "SubType") and child.SubType == shell_type:
                        return (child, child_id)
                except Exception:
                    pass
                # Recurse into containers
                if hasattr(child, "Children"):
                    result = self._search_children(child, shell_type, child_id)
                    if result:
                        return result
        except Exception:
            pass
        return None

    # ── Popup Handling ──────────────────────────────────────────────

    def _check_popups(self):
        """
        Check for unexpected popups after every action.

        If a popup_handler is set, delegate to it.
        Otherwise, just log the popup presence.
        """
        try:
            wnd_count = self._session.Children.Count
        except Exception:
            return

        if wnd_count <= 1:
            return

        # There are popup windows (wnd[1], wnd[2], ...)
        for i in range(wnd_count - 1, 0, -1):
            try:
                popup_wnd = self._session.FindById(f"wnd[{i}]")
            except Exception:
                continue

            popup_info = self._get_popup_info(popup_wnd, i)
            logger.warning("POPUP detected: wnd[%d] — %s", i, popup_info.get("title", ""))

            if self._popup_handler:
                self._popup_handler.handle(self, popup_wnd, popup_info)
            else:
                logger.warning(
                    "No popup handler set. Popup wnd[%d] is open. "
                    "Set session.popup_handler to auto-handle popups.",
                    i,
                )

    def _get_popup_info(self, window, index: int) -> dict:
        """Extract information about a popup window."""
        info = {"window_index": index, "window_id": f"wnd[{index}]"}

        try:
            info["title"] = window.Text
        except Exception:
            info["title"] = ""

        # Try to read text content from the popup
        texts = []
        try:
            usr = window.FindById(f"wnd[{index}]/usr")
            for i in range(usr.Children.Count):
                child = usr.Children(i)
                try:
                    if hasattr(child, "Text") and child.Text:
                        texts.append(child.Text)
                except Exception:
                    pass
        except Exception:
            pass

        info["texts"] = texts
        info["full_text"] = " | ".join(texts)

        # Determine window type
        try:
            info["type"] = window.Type
        except Exception:
            info["type"] = "unknown"

        return info

    # ── Wait / Synchronization ──────────────────────────────────────

    def wait_for_ready(self, timeout: float = 30.0):
        """
        Wait until the session is no longer busy.

        Polls session.Busy instead of using time.sleep().
        This is critical for SAP 6.8 on slower servers.
        """
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                if not self._session.Busy:
                    return
            except Exception:
                pass
            time.sleep(0.05)

        logger.warning("Session still busy after %.1fs timeout", timeout)

    def wait_for_element(self, element_id: str, timeout: float = 15.0) -> bool:
        """
        Wait for a specific element to appear on screen.

        Useful after screen transitions where elements load asynchronously.
        Returns True if element appeared, False if timeout.
        """
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.element_exists(element_id):
                return True
            time.sleep(0.1)
        return False

    def wait_for_transaction(self, tcode: str, timeout: float = 15.0) -> bool:
        """Wait until the current transaction matches the expected one."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.transaction == tcode:
                return True
            time.sleep(0.1)
        return False

    # ── Screenshot ──────────────────────────────────────────────────

    def screenshot(self, filepath: str):
        """
        Take a screenshot of the SAP GUI window.

        Uses SAP GUI's built-in HardCopy method.
        """
        from sap_pilot.utils.screenshot import take_screenshot
        take_screenshot(self._session, filepath)

    # ── Logging ─────────────────────────────────────────────────────

    def _log_action(self, action: str, **kwargs):
        """Record an action for the audit trail."""
        entry = {
            "timestamp": time.time(),
            "action": action,
            **kwargs,
        }
        self._action_log.append(entry)

    @property
    def action_log(self) -> list[dict]:
        """The list of all actions performed in this session."""
        return list(self._action_log)

    def clear_action_log(self):
        """Clear the action log."""
        self._action_log.clear()

    # ── Misc ────────────────────────────────────────────────────────

    def create_session(self) -> SAPSession:
        """Create a new session from this session's connection."""
        return self._connection.create_session()

    def close(self):
        """Close this session."""
        logger.info("Closing session")
        try:
            self._session.FindById("wnd[0]").Close()
        except Exception:
            pass

    @property
    def raw(self):
        """Access the underlying GuiSession COM object directly."""
        return self._session

    def __repr__(self) -> str:
        info = self.info
        return (
            f"SAPSession(transaction={info.get('transaction', '?')}, "
            f"user={info.get('user', '?')}, "
            f"system={info.get('system_name', '?')})"
        )


class ElementNotFoundError(Exception):
    """Raised when a GUI element cannot be found by ID or name."""

    def __init__(self, message: str, element_id: str, session: SAPSession):
        super().__init__(message)
        self.element_id = element_id
        self.session = session
