"""
Element wrappers for common SAP GUI control types.

These provide typed access to element properties and simplify
common operations on specific control types.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional


@dataclass
class ElementInfo:
    """Snapshot of an element's properties — used by inspector and diffs."""

    id: str
    type: str
    name: str
    text: str
    enabled: bool
    visible: bool
    changeable: bool
    left: int = 0
    top: int = 0
    width: int = 0
    height: int = 0
    tooltip: str = ""
    sub_type: str = ""
    children_count: int = 0

    @classmethod
    def from_com(cls, com_obj, element_id: str = "") -> ElementInfo:
        """Build an ElementInfo from a raw COM element."""

        def _safe(attr: str, default: Any = ""):
            try:
                return getattr(com_obj, attr)
            except Exception:
                return default

        return cls(
            id=element_id or _safe("Id", ""),
            type=_safe("Type", "unknown"),
            name=_safe("Name", ""),
            text=str(_safe("Text", "")),
            enabled=bool(_safe("Enabled", True)),
            visible=bool(_safe("Visible", True)),
            changeable=bool(_safe("Changeable", False)),
            left=int(_safe("Left", 0)),
            top=int(_safe("Top", 0)),
            width=int(_safe("Width", 0)),
            height=int(_safe("Height", 0)),
            tooltip=str(_safe("Tooltip", "")),
            sub_type=str(_safe("SubType", "")),
            children_count=int(_safe("Children.Count", 0) if not isinstance(_safe("Children", None), type(None)) else 0),
        )

    def matches_text(self, pattern: str) -> bool:
        """Check if text matches a pattern (supports * wildcards)."""
        import fnmatch
        return fnmatch.fnmatch(self.text.lower(), pattern.lower())

    def to_dict(self) -> dict:
        """Convert to plain dict for JSON serialization."""
        return {
            "id": self.id,
            "type": self.type,
            "name": self.name,
            "text": self.text,
            "enabled": self.enabled,
            "visible": self.visible,
            "changeable": self.changeable,
            "tooltip": self.tooltip,
            "sub_type": self.sub_type,
        }

    def summary(self) -> str:
        """One-line summary for display in inspector output."""
        flags = []
        if not self.enabled:
            flags.append("DISABLED")
        if not self.visible:
            flags.append("HIDDEN")
        if self.changeable:
            flags.append("editable")

        flag_str = f"  [{', '.join(flags)}]" if flags else ""
        text_str = f'  text="{self.text}"' if self.text else ""

        return f"{self.id:<60s} {self.type:<20s}{text_str}{flag_str}"


class GuiTextField:
    """Wrapper for text input fields (GuiTextField, GuiCTextField)."""

    def __init__(self, com_obj, element_id: str):
        self._elem = com_obj
        self.id = element_id

    @property
    def text(self) -> str:
        return str(self._elem.Text)

    @text.setter
    def text(self, value: str):
        self._elem.Text = str(value)

    @property
    def enabled(self) -> bool:
        return bool(self._elem.Changeable)

    @property
    def max_length(self) -> int:
        try:
            return int(self._elem.MaxLength)
        except Exception:
            return 0

    def clear(self):
        self._elem.Text = ""

    def __repr__(self):
        return f"GuiTextField(id={self.id!r}, text={self.text!r})"


class GuiButton:
    """Wrapper for buttons."""

    def __init__(self, com_obj, element_id: str):
        self._elem = com_obj
        self.id = element_id

    @property
    def text(self) -> str:
        return str(self._elem.Text)

    @property
    def enabled(self) -> bool:
        try:
            return bool(self._elem.Enabled)
        except Exception:
            return True

    def press(self):
        self._elem.Press()

    def __repr__(self):
        return f"GuiButton(id={self.id!r}, text={self.text!r})"


class GuiCheckBox:
    """Wrapper for checkboxes."""

    def __init__(self, com_obj, element_id: str):
        self._elem = com_obj
        self.id = element_id

    @property
    def selected(self) -> bool:
        return bool(self._elem.Selected)

    @selected.setter
    def selected(self, value: bool):
        self._elem.Selected = value

    @property
    def text(self) -> str:
        return str(self._elem.Text)

    def __repr__(self):
        return f"GuiCheckBox(id={self.id!r}, selected={self.selected})"


class GuiComboBox:
    """Wrapper for dropdown/combo boxes."""

    def __init__(self, com_obj, element_id: str):
        self._elem = com_obj
        self.id = element_id

    @property
    def key(self) -> str:
        return str(self._elem.Key)

    @key.setter
    def key(self, value: str):
        self._elem.Key = value

    @property
    def value(self) -> str:
        return str(self._elem.Value)

    @property
    def entries(self) -> list[dict]:
        """All available entries in the combo box."""
        result = []
        try:
            entries = self._elem.Entries
            for i in range(entries.Count):
                entry = entries(i)
                result.append({
                    "key": str(entry.Key),
                    "value": str(entry.Value),
                })
        except Exception:
            pass
        return result

    def __repr__(self):
        return f"GuiComboBox(id={self.id!r}, key={self.key!r})"


class GuiRadioButton:
    """Wrapper for radio buttons."""

    def __init__(self, com_obj, element_id: str):
        self._elem = com_obj
        self.id = element_id

    @property
    def selected(self) -> bool:
        return bool(self._elem.Selected)

    def select(self):
        self._elem.Select()

    @property
    def text(self) -> str:
        return str(self._elem.Text)

    def __repr__(self):
        return f"GuiRadioButton(id={self.id!r}, selected={self.selected})"
