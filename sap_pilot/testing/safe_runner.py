"""
SafeRunner — Step-by-step execution with pause on error.

Instead of running the full script and crashing at step 37,
run one action at a time. When an error occurs:
- Session stays alive (no restart needed)
- Shows what went wrong
- Suggests the correct ID (fuzzy matching)
- Lets you fix in place and continue

Usage:
    safe = SafeRunner(session, pause="on_error")

    safe.start_transaction("FBL1N")                    # ✓ OK
    safe.set_text("wnd[0]/usr/ctxtDD_BUKRS-LOW", "1000")  # ✓ OK
    safe.set_text("wnd[0]/usr/ctxtXXX_WRONG", "test")     # ✗ PAUSED

    # Fix and continue:
    safe.fix_and_continue("wnd[0]/usr/ctxtKD_LIFNR-LOW", "0000100123")
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from sap_pilot.core.session import SAPSession

logger = logging.getLogger(__name__)


@dataclass
class StepResult:
    """Result of a single safe-run step."""

    step_number: int
    action: str
    element_id: str
    status: str  # "ok", "error", "skipped"
    error_message: str = ""
    suggestions: list[str] = field(default_factory=list)
    duration_ms: float = 0

    def __str__(self) -> str:
        icon = {"ok": "✓", "error": "✗", "skipped": "⊘"}.get(self.status, "?")
        line = f"  {icon} Step {self.step_number}: {self.action}"
        if self.element_id:
            line += f" ({self.element_id})"
        if self.error_message:
            line += f"\n      ERROR: {self.error_message}"
        if self.suggestions:
            line += f"\n      Did you mean: {self.suggestions[0]}?"
        return line


class SafeRunner:
    """
    Safe step-by-step execution wrapper for SAPSession.

    Provides the same interface as SAPSession but catches errors,
    keeps the session alive, and helps you fix issues in place.
    """

    def __init__(
        self,
        session: "SAPSession",
        pause: str = "on_error",  # "on_error", "every_step", "never"
    ):
        self._session = session
        self._pause_mode = pause
        self._steps: list[StepResult] = []
        self._step_counter = 0
        self._paused = False
        self._last_error: Optional[StepResult] = None

    @property
    def session(self) -> "SAPSession":
        return self._session

    @property
    def steps(self) -> list[StepResult]:
        return list(self._steps)

    @property
    def is_paused(self) -> bool:
        return self._paused

    @property
    def last_error(self) -> Optional[StepResult]:
        return self._last_error

    def _run_step(self, action: str, element_id: str, func, *args, **kwargs) -> StepResult:
        """Execute a single step with error handling."""
        self._step_counter += 1
        step_num = self._step_counter

        if self._paused:
            logger.warning("Runner is PAUSED. Call fix_and_continue() or skip() to proceed.")
            return StepResult(
                step_number=step_num,
                action=action,
                element_id=element_id,
                status="skipped",
                error_message="Runner is paused from previous error",
            )

        start = time.monotonic()

        try:
            func(*args, **kwargs)
            duration = (time.monotonic() - start) * 1000

            result = StepResult(
                step_number=step_num,
                action=action,
                element_id=element_id,
                status="ok",
                duration_ms=duration,
            )
            self._steps.append(result)
            logger.info(str(result))

            if self._pause_mode == "every_step":
                self._pause_interactive(result)

            return result

        except Exception as exc:
            duration = (time.monotonic() - start) * 1000

            # Get suggestions for the correct ID
            suggestions = []
            if element_id:
                suggestions = self._get_suggestions(element_id)

            result = StepResult(
                step_number=step_num,
                action=action,
                element_id=element_id,
                status="error",
                error_message=str(exc),
                suggestions=suggestions,
                duration_ms=duration,
            )
            self._steps.append(result)
            self._last_error = result

            # Print error details
            self._print_error(result)

            if self._pause_mode in ("on_error", "every_step"):
                self._paused = True
                logger.warning("Runner PAUSED at step %d. Session is alive.", step_num)

            return result

    def _print_error(self, result: StepResult):
        """Print detailed error info."""
        print(f"\n{'='*60}")
        print(f"ERROR at step {result.step_number}: {result.action}")
        print(f"  Element: {result.element_id}")
        print(f"  Error: {result.error_message}")

        if result.suggestions:
            print(f"\n  Did you mean:")
            for s in result.suggestions[:5]:
                print(f"    → {s}")

        # Show current screen fields
        print(f"\n  Available fields on current screen:")
        try:
            from sap_pilot.discovery.inspector import inspect_screen
            tree = inspect_screen(self._session)
            interactive = [
                e for e in tree.elements
                if e.type in ("GuiTextField", "GuiCTextField", "GuiButton",
                              "GuiCheckBox", "GuiRadioButton", "GuiComboBox")
            ]
            for elem in interactive[:20]:
                print(f"    {elem.summary()}")
            if len(interactive) > 20:
                print(f"    ... and {len(interactive) - 20} more")
        except Exception:
            print("    (could not inspect screen)")

        print(f"\n  Session is ALIVE. You can:")
        print(f"    safe.fix_and_continue(correct_id, value)")
        print(f"    safe.inspect()    # dump current screen")
        print(f"    safe.skip()       # skip this step")
        print(f"    safe.abort()      # give up")
        print(f"{'='*60}\n")

    def _get_suggestions(self, element_id: str) -> list[str]:
        """Get similar element IDs from the current screen."""
        try:
            from sap_pilot.testing.fuzzy_match import find_closest_ids
            from sap_pilot.discovery.inspector import inspect_screen

            tree = inspect_screen(self._session)
            all_ids = [e.id for e in tree.elements]
            return find_closest_ids(element_id, all_ids, max_results=5)
        except Exception:
            return []

    def _pause_interactive(self, result: StepResult):
        """Pause for interactive inspection."""
        logger.info("Step %d complete. Pausing for inspection.", result.step_number)

    # ── Session Action Methods ──────────────────────────────────────
    # These mirror SAPSession's interface but with safe execution.

    def start_transaction(self, tcode: str) -> StepResult:
        return self._run_step(
            "start_transaction", tcode,
            self._session.start_transaction, tcode,
        )

    def set_text(self, element_id: str, value: str) -> StepResult:
        return self._run_step(
            "set_text", element_id,
            self._session.set_text, element_id, value,
        )

    def get_text(self, element_id: str) -> str:
        """Get text — returns empty string on error."""
        try:
            return self._session.get_text(element_id)
        except Exception as exc:
            logger.warning("get_text(%s) failed: %s", element_id, exc)
            return ""

    def press(self, element_id: str) -> StepResult:
        return self._run_step(
            "press", element_id,
            self._session.press, element_id,
        )

    def press_enter(self) -> StepResult:
        return self._run_step(
            "press_enter", "wnd[0]",
            self._session.press_enter,
        )

    def press_f8(self) -> StepResult:
        return self._run_step(
            "press_f8", "wnd[0]",
            self._session.press_f8,
        )

    def send_vkey(self, vkey: int, window: str = "wnd[0]") -> StepResult:
        return self._run_step(
            f"send_vkey({vkey})", window,
            self._session.send_vkey, vkey, window,
        )

    def select_radio(self, element_id: str) -> StepResult:
        return self._run_step(
            "select_radio", element_id,
            self._session.select_radio, element_id,
        )

    def set_checkbox(self, element_id: str, checked: bool = True) -> StepResult:
        return self._run_step(
            "set_checkbox", element_id,
            self._session.set_checkbox, element_id, checked,
        )

    def select_combo(self, element_id: str, key: str) -> StepResult:
        return self._run_step(
            "select_combo", element_id,
            self._session.select_combo, element_id, key,
        )

    # ── Recovery Methods ────────────────────────────────────────────

    def fix_and_continue(self, correct_id: str, value: str = "") -> StepResult:
        """
        Fix the last failed step with the correct element ID and continue.

        The session is still alive on the same screen — this applies
        the correction without starting over.
        """
        if not self._paused:
            logger.warning("Not paused — nothing to fix")
            return StepResult(0, "fix", correct_id, "skipped")

        self._paused = False

        if self._last_error:
            action = self._last_error.action
            logger.info("Fixing step %d: %s → %s", self._last_error.step_number, action, correct_id)
        else:
            action = "set_text"

        if action == "set_text" and value:
            return self.set_text(correct_id, value)
        elif action == "press":
            return self.press(correct_id)
        elif action == "select_radio":
            return self.select_radio(correct_id)
        elif action == "set_checkbox":
            return self.set_checkbox(correct_id, bool(value))
        elif action == "select_combo" and value:
            return self.select_combo(correct_id, value)
        else:
            return self.set_text(correct_id, value)

    def skip(self) -> StepResult:
        """Skip the failed step and unpause."""
        self._paused = False
        logger.info("Skipped failed step — continuing")
        return StepResult(self._step_counter, "skip", "", "skipped")

    def abort(self):
        """Abort the safe runner."""
        self._paused = False
        logger.info("Safe runner aborted at step %d", self._step_counter)
        self.print_summary()

    def inspect(self):
        """Dump the current screen (convenience method)."""
        from sap_pilot.discovery.inspector import inspect_screen
        tree = inspect_screen(self._session)
        tree.print()
        return tree

    def print_summary(self):
        """Print a summary of all steps executed."""
        print(f"\n{'='*60}")
        print(f"SafeRunner Summary — {len(self._steps)} steps")
        print(f"{'='*60}")

        for step in self._steps:
            print(str(step))

        ok = sum(1 for s in self._steps if s.status == "ok")
        errors = sum(1 for s in self._steps if s.status == "error")
        skipped = sum(1 for s in self._steps if s.status == "skipped")

        print(f"\n  OK: {ok}, Errors: {errors}, Skipped: {skipped}")
        print(f"{'='*60}\n")

    def __repr__(self) -> str:
        return (
            f"SafeRunner(steps={len(self._steps)}, "
            f"paused={self._paused}, mode={self._pause_mode!r})"
        )
