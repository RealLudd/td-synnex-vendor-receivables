"""
SAPApplication — Top-level wrapper for the SAP GUI Scripting COM object.

Connects to a running SAP GUI instance or launches a new one.
There should be exactly one SAPApplication per process.
"""

from __future__ import annotations

import logging
from typing import Optional

logger = logging.getLogger(__name__)

# COM type constants for SAP GUI elements (used by findByName with numeric type)
# These are faster than string-based lookups per SAP docs.
SAP_GUI_TYPES = {
    "GuiApplication": 10,
    "GuiConnection": 11,
    "GuiSession": 12,
    "GuiFrameWindow": 20,
    "GuiMainWindow": 21,
    "GuiModalWindow": 22,
    "GuiMessageWindow": 23,
    "GuiLabel": 30,
    "GuiTextField": 31,
    "GuiCTextField": 32,
    "GuiPasswordField": 33,
    "GuiComboBox": 34,
    "GuiOkCodeField": 35,
    "GuiButton": 40,
    "GuiRadioButton": 41,
    "GuiCheckBox": 42,
    "GuiStatusPane": 43,
    "GuiCustomControl": 50,
    "GuiContainerShell": 51,
    "GuiBox": 62,
    "GuiContainer": 70,
    "GuiSimpleContainer": 71,
    "GuiScrollContainer": 72,
    "GuiListContainer": 73,
    "GuiUserArea": 74,
    "GuiSplitterContainer": 75,
    "GuiTableControl": 80,
    "GuiTableColumn": 81,
    "GuiTableRow": 82,
    "GuiTabStrip": 90,
    "GuiTab": 91,
    "GuiScrollbar": 100,
    "GuiToolbar": 101,
    "GuiTitlebar": 102,
    "GuiStatusbar": 103,
    "GuiMenu": 110,
    "GuiMenubar": 111,
    "GuiShell": 122,
    "GuiGOSShell": 123,
    "GuiSapChart": 124,
    "GuiMap": 125,
    "GuiStage": 126,
    "GuiGraphAdapt": 127,
    "GuiEAIViewer2D": 128,
    "GuiEAIViewer3D": 129,
    "GuiNetChart": 130,
    "GuiAbalGrid": 131,
    "GuiAbapEditor": 132,
    "GuiTextedit": 133,
    "GuiToolbarControl": 134,
    "GuiPicture": 135,
    "GuiChart": 136,
    "GuiColorSelector": 137,
    "GuiHTMLViewer": 138,
    "GuiCalendar": 139,
    "GuiBarChart": 140,
    "GuiGridView": 141,
}


class SAPApplication:
    """
    Wrapper for the GuiApplication COM object.

    Usage:
        app = SAPApplication.connect()              # attach to running SAP GUI
        conn = app.open_connection("PRD", sync=True) # open a new connection
        session = conn.sessions[0]                    # get first session
    """

    def __init__(self, gui_app):
        """
        Initialize with a raw GuiApplication COM object.
        Use SAPApplication.connect() instead of calling this directly.
        """
        self._app = gui_app
        logger.info("SAPApplication initialized (version: %s)", self.version)

    @classmethod
    def connect(cls) -> SAPApplication:
        """
        Connect to an already-running SAP GUI instance.

        Raises RuntimeError if SAP GUI is not running.
        """
        try:
            import win32com.client
            sap_gui_auto = win32com.client.GetObject("SAPGUI")
            gui_app = sap_gui_auto.GetScriptingEngine
        except Exception as exc:
            raise RuntimeError(
                "Cannot connect to SAP GUI. Ensure SAP GUI is running and "
                "scripting is enabled in SAP GUI Options → Accessibility & Scripting."
            ) from exc

        if gui_app is None:
            raise RuntimeError(
                "SAP GUI Scripting Engine returned None. "
                "Check that scripting is enabled on both client and server side "
                "(RZ11 parameter sapgui/user_scripting = TRUE)."
            )

        return cls(gui_app)

    @property
    def version(self) -> str:
        """SAP GUI version string."""
        try:
            major = self._app.MajorVersion
            minor = self._app.MinorVersion
            patch = self._app.Revision
            return f"{major}.{minor}.{patch}"
        except Exception:
            return "unknown"

    @property
    def connections(self) -> list:
        """List of active SAPConnection objects."""
        from sap_pilot.core.connection import SAPConnection

        result = []
        for i in range(self._app.Children.Count):
            result.append(SAPConnection(self._app.Children(i), self))
        return result

    def open_connection(
        self,
        description: str,
        sync: bool = True,
        raise_on_error: bool = True,
    ) -> "SAPConnection":
        """
        Open a new connection to an SAP system.

        Args:
            description: Connection name as it appears in SAP Logon
                         (e.g., "PRD [Production]")
            sync: If True, waits until connection is fully established.
                  Prevents race conditions — always recommended.
            raise_on_error: If True, raises on connection failure.

        Returns:
            SAPConnection wrapper for the new connection.
        """
        from sap_pilot.core.connection import SAPConnection

        logger.info("Opening connection: %s (sync=%s)", description, sync)

        try:
            raw_conn = self._app.OpenConnection(description, sync)
        except Exception as exc:
            if raise_on_error:
                raise RuntimeError(
                    f"Failed to open connection '{description}'. "
                    f"Verify the connection name matches SAP Logon exactly."
                ) from exc
            return None

        conn = SAPConnection(raw_conn, self)
        logger.info("Connection opened: %s", description)
        return conn

    @property
    def raw(self):
        """Access the underlying COM object directly (escape hatch)."""
        return self._app

    def __repr__(self) -> str:
        return f"SAPApplication(version={self.version}, connections={len(self.connections)})"
