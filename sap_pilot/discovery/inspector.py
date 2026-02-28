"""
Screen Inspector — Dump the entire SAP GUI screen element tree.

This is the core development tool. Instead of recording scripts and
guessing IDs, dump the screen and pick the IDs you need.

Usage:
    tree = inspect_screen(session)
    tree.print()                     # print all elements
    tree.find(type="GuiTextField")   # find all text fields
    tree.find(text="*Company*")      # fuzzy search by text
    tree.save("screen_dump.json")    # save for offline reference
"""

from __future__ import annotations

import json
import logging
from typing import Optional, TYPE_CHECKING

from sap_pilot.core.elements import ElementInfo

if TYPE_CHECKING:
    from sap_pilot.core.session import SAPSession

logger = logging.getLogger(__name__)


class ScreenTree:
    """
    A snapshot of all elements on a SAP GUI screen.

    Built by recursively walking the COM object tree and capturing
    every element's ID, type, text, and state.
    """

    def __init__(self, elements: list[ElementInfo], window_id: str = "wnd[0]"):
        self.elements = elements
        self.window_id = window_id

    def find(
        self,
        type: Optional[str] = None,
        text: Optional[str] = None,
        id_contains: Optional[str] = None,
        enabled_only: bool = False,
        changeable_only: bool = False,
    ) -> list[ElementInfo]:
        """
        Search elements by criteria.

        Args:
            type: Match element type exactly (e.g., "GuiTextField")
            text: Match text with wildcards (e.g., "*Company*")
            id_contains: Match elements whose ID contains this string
            enabled_only: Only return enabled elements
            changeable_only: Only return editable elements
        """
        results = []
        for elem in self.elements:
            if type and elem.type != type:
                continue
            if text and not elem.matches_text(text):
                continue
            if id_contains and id_contains.lower() not in elem.id.lower():
                continue
            if enabled_only and not elem.enabled:
                continue
            if changeable_only and not elem.changeable:
                continue
            results.append(elem)
        return results

    def find_text_fields(self) -> list[ElementInfo]:
        """Find all text input fields."""
        return [
            e for e in self.elements
            if e.type in ("GuiTextField", "GuiCTextField", "GuiPasswordField")
        ]

    def find_buttons(self) -> list[ElementInfo]:
        """Find all buttons."""
        return [e for e in self.elements if e.type == "GuiButton"]

    def find_checkboxes(self) -> list[ElementInfo]:
        """Find all checkboxes."""
        return [e for e in self.elements if e.type == "GuiCheckBox"]

    def find_radios(self) -> list[ElementInfo]:
        """Find all radio buttons."""
        return [e for e in self.elements if e.type == "GuiRadioButton"]

    def find_combos(self) -> list[ElementInfo]:
        """Find all combo boxes / dropdowns."""
        return [e for e in self.elements if e.type == "GuiComboBox"]

    def find_tables(self) -> list[ElementInfo]:
        """Find all table controls and ALV grids."""
        return [
            e for e in self.elements
            if e.type in ("GuiTableControl", "GuiShell") and e.sub_type in ("", "GridView")
        ]

    def print(self, show_all: bool = False):
        """
        Print the screen tree to console.

        Args:
            show_all: If False (default), skip container/structural elements
                      and only show interactive elements.
        """
        skip_types = {
            "GuiSimpleContainer", "GuiScrollContainer", "GuiUserArea",
            "GuiSplitterContainer", "GuiContainerShell", "GuiCustomControl",
            "GuiBox", "GuiContainer",
        }

        print(f"\n{'='*80}")
        print(f"Screen Tree: {self.window_id}")
        print(f"Total elements: {len(self.elements)}")
        print(f"{'='*80}")

        for elem in self.elements:
            if not show_all and elem.type in skip_types:
                continue
            print(elem.summary())

        print(f"{'='*80}\n")

    def save(self, filepath: str):
        """Save the screen tree to a JSON file."""
        data = {
            "window_id": self.window_id,
            "element_count": len(self.elements),
            "elements": [e.to_dict() for e in self.elements],
        }
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        logger.info("Screen tree saved to: %s (%d elements)", filepath, len(self.elements))

    @classmethod
    def load(cls, filepath: str) -> ScreenTree:
        """Load a screen tree from a JSON file."""
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)

        elements = []
        for item in data["elements"]:
            elements.append(ElementInfo(
                id=item["id"],
                type=item["type"],
                name=item.get("name", ""),
                text=item.get("text", ""),
                enabled=item.get("enabled", True),
                visible=item.get("visible", True),
                changeable=item.get("changeable", False),
                tooltip=item.get("tooltip", ""),
                sub_type=item.get("sub_type", ""),
            ))

        return cls(elements, data.get("window_id", "wnd[0]"))

    def __len__(self) -> int:
        return len(self.elements)

    def __repr__(self) -> str:
        return f"ScreenTree(window={self.window_id!r}, elements={len(self.elements)})"


def inspect_screen(session: SAPSession, window: str = "wnd[0]") -> ScreenTree:
    """
    Dump all elements on the current SAP screen.

    This is the primary development tool. Call it on any screen to get
    a complete map of element IDs, types, and values.

    Args:
        session: Active SAPSession
        window: Window to inspect (default: main window "wnd[0]")

    Returns:
        ScreenTree with all discovered elements.
    """
    logger.info("Inspecting screen: %s", window)
    elements = []

    try:
        wnd = session.find_by_id(window)
        _walk_tree(wnd, elements)
    except Exception as exc:
        logger.error("Failed to inspect screen %s: %s", window, exc)
        raise

    tree = ScreenTree(elements, window)
    logger.info("Inspection complete: %d elements found", len(elements))
    return tree


def inspect_window(session: SAPSession, window: str = "wnd[1]") -> list[ElementInfo]:
    """
    Inspect a specific window (typically a popup).

    Returns a flat list of ElementInfo objects.
    """
    tree = inspect_screen(session, window)
    return tree.elements


def inspect_all_windows(session: SAPSession) -> dict[str, ScreenTree]:
    """Inspect all open windows (main + any popups)."""
    result = {}
    try:
        wnd_count = session.raw.Children.Count
        for i in range(wnd_count):
            wnd_id = f"wnd[{i}]"
            result[wnd_id] = inspect_screen(session, wnd_id)
    except Exception as exc:
        logger.error("Failed to inspect all windows: %s", exc)
    return result


def _walk_tree(com_obj, elements: list[ElementInfo], depth: int = 0):
    """
    Recursively walk the COM object tree and collect ElementInfo for each node.

    Handles SAP 6.8 quirks where some properties may not exist.
    """
    # Capture this element
    try:
        elem_id = com_obj.Id
    except Exception:
        elem_id = ""

    try:
        info = ElementInfo.from_com(com_obj, elem_id)
        elements.append(info)
    except Exception as exc:
        logger.debug("Could not read element at depth %d: %s", depth, exc)

    # Recurse into children
    try:
        children = com_obj.Children
        if children is not None:
            for i in range(children.Count):
                try:
                    child = children(i)
                    _walk_tree(child, elements, depth + 1)
                except Exception:
                    continue
    except Exception:
        # No children or Children property not available
        pass
