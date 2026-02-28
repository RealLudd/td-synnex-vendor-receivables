"""
Screen Diff — Compare two screen snapshots to see what changed.

After pressing a button, what actually changed on screen?
Did a popup appear? Did a field value change? Did the screen transition?

Usage:
    before = inspect_screen(session)
    session.press_f8()
    after = inspect_screen(session)

    diff = screen_diff(before, after)
    diff.print()
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Optional

from sap_pilot.discovery.inspector import ScreenTree
from sap_pilot.core.elements import ElementInfo

logger = logging.getLogger(__name__)


@dataclass
class ElementChange:
    """A single change between two screen states."""

    element_id: str
    change_type: str  # "added", "removed", "modified"
    element_type: str = ""
    old_value: str = ""
    new_value: str = ""
    field: str = ""  # which property changed (text, enabled, etc.)

    def summary(self) -> str:
        if self.change_type == "added":
            text = f'  text="{self.new_value}"' if self.new_value else ""
            return f"  + ADDED    {self.element_id:<50s} {self.element_type}{text}"
        elif self.change_type == "removed":
            text = f'  text="{self.old_value}"' if self.old_value else ""
            return f"  - REMOVED  {self.element_id:<50s} {self.element_type}{text}"
        elif self.change_type == "modified":
            return (
                f"  ~ CHANGED  {self.element_id:<50s} "
                f"{self.field}: {self.old_value!r} → {self.new_value!r}"
            )
        return f"  ? {self.change_type} {self.element_id}"


@dataclass
class ScreenDiff:
    """Result of comparing two screen snapshots."""

    before_window: str
    after_window: str
    changes: list[ElementChange] = field(default_factory=list)
    new_windows: list[str] = field(default_factory=list)
    closed_windows: list[str] = field(default_factory=list)

    @property
    def has_changes(self) -> bool:
        return bool(self.changes or self.new_windows or self.closed_windows)

    @property
    def added_elements(self) -> list[ElementChange]:
        return [c for c in self.changes if c.change_type == "added"]

    @property
    def removed_elements(self) -> list[ElementChange]:
        return [c for c in self.changes if c.change_type == "removed"]

    @property
    def modified_elements(self) -> list[ElementChange]:
        return [c for c in self.changes if c.change_type == "modified"]

    @property
    def has_popup(self) -> bool:
        """Did a new popup window appear?"""
        return bool(self.new_windows)

    def print(self):
        """Print the diff to console."""
        print(f"\n{'='*70}")
        print("Screen Diff")
        print(f"{'='*70}")

        if self.new_windows:
            print(f"\n  NEW WINDOWS: {', '.join(self.new_windows)}")

        if self.closed_windows:
            print(f"\n  CLOSED WINDOWS: {', '.join(self.closed_windows)}")

        if not self.changes:
            print("\n  No element changes detected.")
        else:
            # Group by change type
            if self.added_elements:
                print(f"\n  Added ({len(self.added_elements)}):")
                for c in self.added_elements:
                    print(c.summary())

            if self.removed_elements:
                print(f"\n  Removed ({len(self.removed_elements)}):")
                for c in self.removed_elements:
                    print(c.summary())

            if self.modified_elements:
                print(f"\n  Modified ({len(self.modified_elements)}):")
                for c in self.modified_elements:
                    print(c.summary())

        print(f"\n{'='*70}\n")

    def __repr__(self) -> str:
        return (
            f"ScreenDiff(added={len(self.added_elements)}, "
            f"removed={len(self.removed_elements)}, "
            f"modified={len(self.modified_elements)}, "
            f"new_windows={self.new_windows})"
        )


def screen_diff(
    before: ScreenTree,
    after: ScreenTree,
    ignore_containers: bool = True,
) -> ScreenDiff:
    """
    Compare two screen snapshots and return the differences.

    Args:
        before: Screen tree captured before an action
        after: Screen tree captured after an action
        ignore_containers: Skip structural container elements (default True)

    Returns:
        ScreenDiff with all detected changes.
    """
    container_types = {
        "GuiSimpleContainer", "GuiScrollContainer", "GuiUserArea",
        "GuiSplitterContainer", "GuiContainerShell", "GuiCustomControl",
        "GuiBox", "GuiContainer",
    }

    # Build lookup by element ID
    before_map = {}
    for elem in before.elements:
        if ignore_containers and elem.type in container_types:
            continue
        before_map[elem.id] = elem

    after_map = {}
    for elem in after.elements:
        if ignore_containers and elem.type in container_types:
            continue
        after_map[elem.id] = elem

    changes = []

    # Find added elements (in after but not before)
    for elem_id, elem in after_map.items():
        if elem_id not in before_map:
            changes.append(ElementChange(
                element_id=elem_id,
                change_type="added",
                element_type=elem.type,
                new_value=elem.text,
            ))

    # Find removed elements (in before but not after)
    for elem_id, elem in before_map.items():
        if elem_id not in after_map:
            changes.append(ElementChange(
                element_id=elem_id,
                change_type="removed",
                element_type=elem.type,
                old_value=elem.text,
            ))

    # Find modified elements (in both, but properties changed)
    for elem_id in before_map:
        if elem_id in after_map:
            b = before_map[elem_id]
            a = after_map[elem_id]

            if b.text != a.text:
                changes.append(ElementChange(
                    element_id=elem_id,
                    change_type="modified",
                    element_type=a.type,
                    field="text",
                    old_value=b.text,
                    new_value=a.text,
                ))

            if b.enabled != a.enabled:
                changes.append(ElementChange(
                    element_id=elem_id,
                    change_type="modified",
                    element_type=a.type,
                    field="enabled",
                    old_value=str(b.enabled),
                    new_value=str(a.enabled),
                ))

            if b.changeable != a.changeable:
                changes.append(ElementChange(
                    element_id=elem_id,
                    change_type="modified",
                    element_type=a.type,
                    field="changeable",
                    old_value=str(b.changeable),
                    new_value=str(a.changeable),
                ))

    # Detect new/closed popup windows by checking window IDs
    before_wnds = {e.id.split("/")[0] for e in before.elements if "/" in e.id}
    after_wnds = {e.id.split("/")[0] for e in after.elements if "/" in e.id}

    new_windows = sorted(after_wnds - before_wnds)
    closed_windows = sorted(before_wnds - after_wnds)

    diff = ScreenDiff(
        before_window=before.window_id,
        after_window=after.window_id,
        changes=changes,
        new_windows=new_windows,
        closed_windows=closed_windows,
    )

    logger.info(
        "Screen diff: %d added, %d removed, %d modified, %d new windows",
        len(diff.added_elements),
        len(diff.removed_elements),
        len(diff.modified_elements),
        len(new_windows),
    )

    return diff
