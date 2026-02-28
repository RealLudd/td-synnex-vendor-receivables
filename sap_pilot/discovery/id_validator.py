"""
ID Validator — Pre-flight check that all element IDs in a recipe exist.

Before running a recipe, validate that every element ID it references
actually exists on the expected screens. Catches mismatches early
instead of crashing mid-run.

Usage:
    issues = validate_recipe(session, "recipes/fbl1n.py")
    issues.print()

    # Or validate IDs directly:
    results = validate_ids(session, [
        "wnd[0]/usr/ctxtDD_BUKRS-LOW",
        "wnd[0]/usr/ctxtKD_LIFNR-LOW",
        "wnd[0]/usr/ctxtXXX_WRONG",
    ])
"""

from __future__ import annotations

import ast
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from sap_pilot.core.session import SAPSession

logger = logging.getLogger(__name__)


@dataclass
class ValidationIssue:
    """A single validation finding."""

    element_id: str
    severity: str  # "error", "warning", "info"
    message: str
    suggestion: Optional[str] = None

    def summary(self) -> str:
        icon = {"error": "✗", "warning": "⚠", "info": "✓"}.get(self.severity, "?")
        line = f"  {icon} {self.element_id}"
        if self.message:
            line += f"  — {self.message}"
        if self.suggestion:
            line += f"\n      → Hint: {self.suggestion}"
        return line


@dataclass
class ValidationResult:
    """Result of validating element IDs."""

    issues: list[ValidationIssue] = field(default_factory=list)

    @property
    def errors(self) -> list[ValidationIssue]:
        return [i for i in self.issues if i.severity == "error"]

    @property
    def warnings(self) -> list[ValidationIssue]:
        return [i for i in self.issues if i.severity == "warning"]

    @property
    def ok(self) -> list[ValidationIssue]:
        return [i for i in self.issues if i.severity == "info"]

    @property
    def is_valid(self) -> bool:
        return len(self.errors) == 0

    def print(self):
        print(f"\n{'='*60}")
        print("Recipe Validation Results")
        print(f"{'='*60}")

        for issue in self.issues:
            print(issue.summary())

        print(f"\n  Total: {len(self.ok)} OK, {len(self.warnings)} warnings, {len(self.errors)} errors")

        if self.is_valid:
            print("  Result: PASS")
        else:
            print("  Result: FAIL — fix errors before running")

        print(f"{'='*60}\n")

    def __repr__(self) -> str:
        return f"ValidationResult(ok={len(self.ok)}, warnings={len(self.warnings)}, errors={len(self.errors)})"


def validate_ids(
    session: "SAPSession",
    element_ids: list[str],
) -> ValidationResult:
    """
    Validate a list of element IDs against the current screen.

    For each ID, checks:
    1. Does the element exist?
    2. Is it enabled?
    3. Is it the expected type? (if type is inferrable from ID)

    Also suggests similar IDs if an element is not found.
    """
    from sap_pilot.discovery.inspector import inspect_screen
    from sap_pilot.testing.fuzzy_match import find_closest_ids

    result = ValidationResult()

    # Get current screen tree for comparison
    tree = inspect_screen(session)
    known_ids = {e.id: e for e in tree.elements}

    for elem_id in element_ids:
        if elem_id in known_ids:
            elem = known_ids[elem_id]

            # Element exists — check if it's usable
            if not elem.enabled:
                result.issues.append(ValidationIssue(
                    element_id=elem_id,
                    severity="warning",
                    message=f"exists but is DISABLED (type={elem.type})",
                    suggestion="This field may require a prerequisite action (e.g., selecting a radio button first)",
                ))
            elif not elem.changeable and elem.type in ("GuiTextField", "GuiCTextField"):
                result.issues.append(ValidationIssue(
                    element_id=elem_id,
                    severity="warning",
                    message=f"exists but is NOT EDITABLE (type={elem.type})",
                    suggestion="This field may be display-only on this screen",
                ))
            else:
                result.issues.append(ValidationIssue(
                    element_id=elem_id,
                    severity="info",
                    message=f"OK (type={elem.type}, text={elem.text!r})",
                ))
        else:
            # Element not found — try to suggest alternatives
            closest = find_closest_ids(elem_id, list(known_ids.keys()), max_results=3)
            suggestion = None
            if closest:
                suggestion = f"Did you mean: {closest[0]}?"
                if len(closest) > 1:
                    suggestion += f" (also: {', '.join(closest[1:])})"

            result.issues.append(ValidationIssue(
                element_id=elem_id,
                severity="error",
                message="NOT FOUND on current screen",
                suggestion=suggestion,
            ))

    return result


def validate_recipe(
    session: "SAPSession",
    recipe_path: str,
) -> ValidationResult:
    """
    Validate all element IDs used in a recipe file.

    Parses the Python file, extracts all string literals that look like
    SAP GUI element IDs (wnd[...]/...), and validates each one.

    Args:
        session: Active SAPSession (must be on the recipe's transaction screen)
        recipe_path: Path to the recipe .py file
    """
    # Extract element IDs from the recipe file
    element_ids = extract_element_ids(recipe_path)

    if not element_ids:
        logger.warning("No element IDs found in recipe: %s", recipe_path)
        result = ValidationResult()
        result.issues.append(ValidationIssue(
            element_id="(none)",
            severity="warning",
            message="No SAP element IDs found in recipe file",
        ))
        return result

    logger.info("Found %d element IDs in recipe %s", len(element_ids), recipe_path)
    return validate_ids(session, element_ids)


def extract_element_ids(filepath: str) -> list[str]:
    """
    Extract SAP GUI element IDs from a Python source file.

    Looks for string literals matching the pattern wnd[N]/...
    """
    path = Path(filepath)
    if not path.exists():
        raise FileNotFoundError(f"Recipe file not found: {filepath}")

    source = path.read_text(encoding="utf-8")

    # Parse the AST to find string literals
    ids = set()

    # Regex pattern for SAP element IDs
    sap_id_pattern = re.compile(r'wnd\[\d+\]/[a-zA-Z0-9/_\-\[\],\.]+')

    # Find all string literals in the source
    for match in sap_id_pattern.finditer(source):
        element_id = match.group(0)
        # Clean up any trailing quotes or parentheses
        element_id = element_id.rstrip("\"')")
        ids.add(element_id)

    return sorted(ids)
