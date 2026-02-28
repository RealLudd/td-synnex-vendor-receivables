"""
Compatibility Checker — Detect SAP GUI version and available API features.

SAP 6.8 may not support all scripting API methods available in 7.x.
This module detects the version and flags what's available.

Usage:
    compat = check_compatibility(session)
    compat.print()

    if compat.has_feature("grid_view"):
        grid = session.find_alv_grid()
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from sap_pilot.core.session import SAPSession
    from sap_pilot.core.application import SAPApplication

logger = logging.getLogger(__name__)


@dataclass
class Feature:
    """A single API feature check result."""

    name: str
    available: bool
    notes: str = ""

    def summary(self) -> str:
        icon = "✓" if self.available else "✗"
        line = f"  {icon} {self.name}"
        if self.notes:
            line += f"  — {self.notes}"
        return line


@dataclass
class CompatibilityReport:
    """Result of checking SAP GUI scripting API compatibility."""

    gui_version: str = "unknown"
    scripting_api_version: str = "unknown"
    system_name: str = ""
    system_release: str = ""
    features: list[Feature] = field(default_factory=list)

    @property
    def available_features(self) -> list[str]:
        return [f.name for f in self.features if f.available]

    def has_feature(self, name: str) -> bool:
        for f in self.features:
            if f.name == name:
                return f.available
        return False

    def print(self):
        print(f"\n{'='*60}")
        print("SAP GUI Scripting Compatibility Report")
        print(f"{'='*60}")
        print(f"  GUI Version: {self.gui_version}")
        print(f"  Scripting API: {self.scripting_api_version}")
        print(f"  SAP System: {self.system_name}")
        print(f"  System Release: {self.system_release}")
        print(f"\n  Features:")

        for feature in self.features:
            print(feature.summary())

        available = len([f for f in self.features if f.available])
        total = len(self.features)
        print(f"\n  {available}/{total} features available")
        print(f"{'='*60}\n")

    def __repr__(self) -> str:
        available = len(self.available_features)
        return f"CompatibilityReport(gui={self.gui_version}, features={available}/{len(self.features)})"


def check_compatibility(session: "SAPSession") -> CompatibilityReport:
    """
    Check what SAP GUI scripting features are available.

    Tests each feature individually so partial availability is detected.
    """
    report = CompatibilityReport()
    raw = session.raw

    # GUI version
    try:
        app = raw.Parent.Parent  # session → connection → application
        report.gui_version = f"{app.MajorVersion}.{app.MinorVersion}.{app.Revision}"
        report.scripting_api_version = report.gui_version
    except Exception:
        report.gui_version = "unknown"

    # System info
    try:
        report.system_name = raw.Info.SystemName
    except Exception:
        pass

    try:
        report.system_release = raw.Info.SystemSessionId
    except Exception:
        pass

    # Test features
    report.features = [
        _check_find_by_id(raw),
        _check_find_by_name(raw),
        _check_find_by_name_numeric(raw),
        _check_status_bar(raw),
        _check_session_busy(raw),
        _check_session_info(raw),
        _check_children_count(raw),
        _check_send_vkey(raw),
        _check_active_window(raw),
        _check_create_session(raw),
        _check_record_capability(raw),
    ]

    logger.info("Compatibility check: %s", report)
    return report


def _check_find_by_id(raw) -> Feature:
    """Test if FindById works."""
    try:
        raw.FindById("wnd[0]")
        return Feature("find_by_id", True, "Direct element lookup — fastest method")
    except Exception:
        return Feature("find_by_id", False, "FindById not working — critical!")


def _check_find_by_name(raw) -> Feature:
    """Test if FindByName with string type works."""
    try:
        # Try to find any element by name
        raw.FindByName("", "")
        return Feature("find_by_name", True, "Name-based lookup available")
    except Exception as exc:
        # The method existing but failing to find is OK
        if "not found" in str(exc).lower() or "element" in str(exc).lower():
            return Feature("find_by_name", True, "Name-based lookup available")
        return Feature("find_by_name", False, "FindByName not available")


def _check_find_by_name_numeric(raw) -> Feature:
    """Test if FindByName accepts numeric type parameter (7.40+ feature)."""
    try:
        raw.FindByName("", 31)  # 31 = GuiTextField
        return Feature("find_by_name_numeric", True, "Numeric type param — faster lookups (7.40+)")
    except Exception as exc:
        error_msg = str(exc).lower()
        if "not found" in error_msg or "element" in error_msg:
            return Feature("find_by_name_numeric", True, "Numeric type param available")
        return Feature("find_by_name_numeric", False, "Numeric type not supported — use string type")


def _check_status_bar(raw) -> Feature:
    """Test if status bar is accessible."""
    try:
        sbar = raw.FindById("wnd[0]/sbar")
        _ = sbar.Text
        return Feature("status_bar", True, "Status bar messages readable")
    except Exception:
        return Feature("status_bar", False, "Status bar not accessible")


def _check_session_busy(raw) -> Feature:
    """Test if session.Busy property works."""
    try:
        _ = raw.Busy
        return Feature("session_busy", True, "Busy polling available — no need for sleep()")
    except Exception:
        return Feature("session_busy", False, "Busy property not available — may need waits")


def _check_session_info(raw) -> Feature:
    """Test if session info properties work."""
    try:
        _ = raw.Info.Transaction
        _ = raw.Info.User
        return Feature("session_info", True, "Transaction, user, system info available")
    except Exception:
        return Feature("session_info", False, "Session info not accessible")


def _check_children_count(raw) -> Feature:
    """Test if Children.Count works (needed for popup detection)."""
    try:
        count = raw.Children.Count
        return Feature("children_count", True, f"Window count detection works ({count} windows)")
    except Exception:
        return Feature("children_count", False, "Cannot count windows — popup detection limited")


def _check_send_vkey(raw) -> Feature:
    """Test if SendVKey is available."""
    try:
        wnd = raw.FindById("wnd[0]")
        # Don't actually send a key — just check the method exists
        if hasattr(wnd, "SendVKey"):
            return Feature("send_vkey", True, "Virtual key sending available")
        return Feature("send_vkey", False, "SendVKey not found")
    except Exception:
        return Feature("send_vkey", False, "SendVKey not accessible")


def _check_active_window(raw) -> Feature:
    """Test if ActiveWindow property works."""
    try:
        _ = raw.ActiveWindow
        return Feature("active_window", True, "Active window detection available")
    except Exception:
        return Feature("active_window", False, "ActiveWindow not accessible")


def _check_create_session(raw) -> Feature:
    """Test if CreateSession method exists (for parallel sessions)."""
    try:
        if hasattr(raw, "CreateSession"):
            return Feature("create_session", True, "Parallel sessions possible")
        return Feature("create_session", False, "CreateSession not available")
    except Exception:
        return Feature("create_session", False, "CreateSession check failed")


def _check_record_capability(raw) -> Feature:
    """Test if recording API is available."""
    try:
        if hasattr(raw, "Record"):
            return Feature("record", True, "Built-in recording available")
        return Feature("record", False, "Recording API not available (use our Recorder instead)")
    except Exception:
        return Feature("record", False, "Recording API not accessible")
