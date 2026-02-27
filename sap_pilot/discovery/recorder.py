"""
Recorder — Watch user actions in SAP GUI and generate recipe Python code.

Better than SAP's built-in recorder because it generates:
- Clean Python recipe code (not VBScript)
- Parameterized fields
- Status bar checks
- Comments with field labels

Usage:
    rec = Recorder(session)
    rec.start()
    # ... do things manually in SAP GUI ...
    rec.stop()
    rec.save_recipe("recipes/my_transaction.py")
    rec.print_script()  # show generated code
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from sap_pilot.core.session import SAPSession

logger = logging.getLogger(__name__)


@dataclass
class RecordedAction:
    """A single user action captured during recording."""

    timestamp: float
    action_type: str  # "set_text", "press", "select", "send_vkey", etc.
    element_id: str
    element_type: str = ""
    value: str = ""
    label: str = ""  # field label for comments

    def to_python(self) -> str:
        """Convert this action to a Python code line."""
        comment = f"  # {self.label}" if self.label else ""

        if self.action_type == "set_text":
            return f'    session.set_text("{self.element_id}", params["{self._param_name()}"]){comment}'

        elif self.action_type == "press":
            btn_label = f"  # {self.value}" if self.value else comment
            return f'    session.press("{self.element_id}"){btn_label}'

        elif self.action_type == "press_enter":
            return f"    session.press_enter()"

        elif self.action_type == "send_vkey":
            return f'    session.send_vkey({self.value}){comment}'

        elif self.action_type == "select_radio":
            return f'    session.select_radio("{self.element_id}"){comment}'

        elif self.action_type == "set_checkbox":
            return f'    session.set_checkbox("{self.element_id}", {self.value}){comment}'

        elif self.action_type == "select_combo":
            return f'    session.select_combo("{self.element_id}", params["{self._param_name()}"]){comment}'

        elif self.action_type == "start_transaction":
            return f'    session.start_transaction("{self.value}")'

        else:
            return f'    # Unknown action: {self.action_type} on {self.element_id}'

    def _param_name(self) -> str:
        """Generate a parameter name from the element ID."""
        # Extract the field name from the ID
        # e.g., "wnd[0]/usr/ctxtDD_BUKRS-LOW" → "dd_bukrs_low"
        name = self.element_id.rsplit("/", 1)[-1]
        # Remove prefix (ctxt, txt, cmb, etc.)
        for prefix in ("ctxt", "txt", "pwd", "cmb", "chk", "rad", "btn"):
            if name.lower().startswith(prefix):
                name = name[len(prefix):]
                break
        return name.lower().replace("-", "_")


class Recorder:
    """
    Records user actions in SAP GUI and generates Python recipe code.

    Works by taking screen snapshots at intervals and detecting changes.
    This is a polling-based approach that works on SAP 6.8 without
    needing the SAP recording API.
    """

    def __init__(self, session: "SAPSession"):
        self._session = session
        self._actions: list[RecordedAction] = []
        self._recording = False
        self._start_time: float = 0
        self._last_snapshot: Optional[dict] = None

    @property
    def actions(self) -> list[RecordedAction]:
        return list(self._actions)

    @property
    def is_recording(self) -> bool:
        return self._recording

    def start(self):
        """Start recording user actions."""
        logger.info("Recording started — perform your actions in SAP GUI")
        self._recording = True
        self._start_time = time.time()
        self._actions.clear()
        self._last_snapshot = self._take_snapshot()

        print("=" * 50)
        print("RECORDING — Do your actions in SAP GUI now.")
        print("Call rec.stop() when done.")
        print("=" * 50)

    def capture(self):
        """
        Capture the current state and detect changes since last capture.

        Call this after each manual action in SAP GUI.
        This is the manual-step approach (more reliable than polling).
        """
        if not self._recording:
            logger.warning("Not recording — call start() first")
            return

        current = self._take_snapshot()
        if self._last_snapshot:
            actions = self._detect_changes(self._last_snapshot, current)
            self._actions.extend(actions)
            for a in actions:
                logger.info("Recorded: %s %s = %r", a.action_type, a.element_id, a.value)

        self._last_snapshot = current

    def stop(self) -> list[RecordedAction]:
        """Stop recording and return the list of captured actions."""
        self._recording = False
        elapsed = time.time() - self._start_time

        print(f"\nRecording stopped. {len(self._actions)} actions in {elapsed:.1f}s")

        return list(self._actions)

    def add_action(
        self,
        action_type: str,
        element_id: str,
        value: str = "",
        label: str = "",
    ):
        """Manually add an action to the recording."""
        self._actions.append(RecordedAction(
            timestamp=time.time(),
            action_type=action_type,
            element_id=element_id,
            value=value,
            label=label,
        ))

    def print_script(self):
        """Print the generated Python recipe code."""
        code = self.generate_recipe_code("recorded_recipe")
        print(code)

    def generate_recipe_code(self, function_name: str = "recipe") -> str:
        """Generate Python recipe code from recorded actions."""
        lines = [
            '"""',
            f"Auto-generated recipe from recording.",
            f"Actions: {len(self._actions)}",
            '"""',
            "",
            "from sap_pilot.recipes.base import Recipe, RecipeResult",
            "",
            "",
            f"class {_to_class_name(function_name)}(Recipe):",
            f'    """Recorded SAP transaction recipe."""',
            "",
            f"    name = {function_name!r}",
            "",
            "    def execute(self, session, params: dict) -> RecipeResult:",
        ]

        if not self._actions:
            lines.append("        return RecipeResult(status='ok')")
        else:
            for action in self._actions:
                lines.append(action.to_python())

            lines.append("")
            lines.append("        # Check result")
            lines.append("        sbar = session.status_bar")
            lines.append("        if sbar.has_error():")
            lines.append('            return RecipeResult(status="error", message=sbar.text)')
            lines.append("")
            lines.append('        return RecipeResult(status="ok")')

        return "\n".join(lines) + "\n"

    def save_recipe(self, filepath: str, function_name: Optional[str] = None):
        """Save the generated recipe code to a file."""
        path = Path(filepath)
        if function_name is None:
            function_name = path.stem

        code = self.generate_recipe_code(function_name)
        path.write_text(code, encoding="utf-8")
        logger.info("Recipe saved to: %s", filepath)
        print(f"Recipe saved to: {filepath}")

    def _take_snapshot(self) -> dict:
        """Take a snapshot of all editable fields on the current screen."""
        snapshot = {
            "transaction": self._session.transaction,
            "window_count": self._session.window_count,
            "fields": {},
        }

        try:
            from sap_pilot.discovery.inspector import inspect_screen
            tree = inspect_screen(self._session)

            for elem in tree.elements:
                if elem.type in ("GuiTextField", "GuiCTextField", "GuiComboBox",
                                 "GuiCheckBox", "GuiRadioButton"):
                    snapshot["fields"][elem.id] = {
                        "type": elem.type,
                        "text": elem.text,
                        "name": elem.name,
                    }
        except Exception as exc:
            logger.debug("Snapshot failed: %s", exc)

        return snapshot

    def _detect_changes(self, before: dict, after: dict) -> list[RecordedAction]:
        """Detect what changed between two snapshots."""
        actions = []

        # Transaction change
        if before["transaction"] != after["transaction"]:
            actions.append(RecordedAction(
                timestamp=time.time(),
                action_type="start_transaction",
                element_id="",
                value=after["transaction"],
            ))

        # Field value changes
        for elem_id, after_info in after["fields"].items():
            before_info = before["fields"].get(elem_id)
            if before_info and before_info["text"] != after_info["text"]:
                action_type = "set_text"
                if after_info["type"] == "GuiComboBox":
                    action_type = "select_combo"
                elif after_info["type"] == "GuiCheckBox":
                    action_type = "set_checkbox"
                elif after_info["type"] == "GuiRadioButton":
                    action_type = "select_radio"

                actions.append(RecordedAction(
                    timestamp=time.time(),
                    action_type=action_type,
                    element_id=elem_id,
                    element_type=after_info["type"],
                    value=after_info["text"],
                    label=after_info.get("name", ""),
                ))

        # New popup window
        if after["window_count"] > before["window_count"]:
            actions.append(RecordedAction(
                timestamp=time.time(),
                action_type="press_enter",
                element_id=f"wnd[{after['window_count'] - 1}]",
                value="popup appeared",
            ))

        return actions


def _to_class_name(name: str) -> str:
    """Convert a snake_case name to CamelCase class name."""
    return "".join(word.capitalize() for word in name.split("_"))
