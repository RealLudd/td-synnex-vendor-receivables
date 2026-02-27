"""
Base Recipe class — The template for all SAP transaction recipes.

A recipe is a parameterized script for a specific SAP transaction.
It defines:
- What transaction to run
- What fields to fill
- How to read results
- How to handle expected errors

Usage:
    class MyRecipe(Recipe):
        name = "my_recipe"
        transaction = "FBL1N"

        def execute(self, session, params):
            session.start_transaction(self.transaction)
            session.set_text("wnd[0]/usr/ctxtDD_BUKRS-LOW", params["company_code"])
            session.press_f8()
            grid = session.find_alv_grid()
            return RecipeResult(status="ok", data={"rows": grid.read_all_rows()})
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from sap_pilot.core.session import SAPSession

logger = logging.getLogger(__name__)


@dataclass
class RecipeResult:
    """Result of executing a recipe."""

    status: str  # "ok", "error", "no_data", "warning"
    message: str = ""
    data: Optional[dict] = None
    rows: Optional[list[dict]] = None

    @property
    def is_ok(self) -> bool:
        return self.status == "ok"

    @property
    def is_error(self) -> bool:
        return self.status == "error"

    @property
    def row_count(self) -> int:
        if self.rows:
            return len(self.rows)
        if self.data and "rows" in self.data:
            return len(self.data["rows"])
        return 0

    def __repr__(self) -> str:
        return f"RecipeResult(status={self.status!r}, rows={self.row_count}, message={self.message!r})"


class Recipe(ABC):
    """
    Abstract base class for SAP transaction recipes.

    Subclass this to create a recipe for a specific transaction.
    The recipe handles field mapping, execution, and result extraction.
    """

    name: str = "base"
    transaction: str = ""
    description: str = ""

    # Fields required in the params dict
    required_params: list[str] = []

    # Optional: force a specific ALV layout for consistent field IDs
    alv_layout: Optional[str] = None

    @abstractmethod
    def execute(self, session: "SAPSession", params: dict) -> RecipeResult:
        """
        Execute the recipe with the given parameters.

        Args:
            session: Active SAPSession (already logged in)
            params: Dictionary of input parameters (from DataFrame row)

        Returns:
            RecipeResult with status and any extracted data.
        """
        ...

    def validate_params(self, params: dict) -> list[str]:
        """
        Validate that all required parameters are present.

        Returns list of missing parameter names (empty if all OK).
        """
        missing = []
        for key in self.required_params:
            if key not in params or params[key] is None or str(params[key]).strip() == "":
                missing.append(key)
        return missing

    def pre_execute(self, session: "SAPSession", params: dict):
        """
        Called before execute(). Override for setup logic.

        Default: validates params and starts the transaction.
        """
        # Validate params
        missing = self.validate_params(params)
        if missing:
            raise ValueError(f"Missing required parameters: {missing}")

        # Start transaction
        if self.transaction:
            session.start_transaction(self.transaction)

    def post_execute(self, session: "SAPSession", result: RecipeResult):
        """
        Called after execute(). Override for cleanup logic.

        Default: checks status bar for errors.
        """
        sbar = session.status_bar
        if sbar.has_error() and result.is_ok:
            result.status = "error"
            result.message = sbar.text

    def run(self, session: "SAPSession", params: dict) -> RecipeResult:
        """
        Full execution cycle: validate → pre → execute → post.

        Use this instead of calling execute() directly for the
        complete recipe lifecycle.
        """
        logger.info("Running recipe %s with params: %s", self.name, _safe_params(params))

        try:
            self.pre_execute(session, params)
            result = self.execute(session, params)
            self.post_execute(session, result)
        except Exception as exc:
            logger.error("Recipe %s failed: %s", self.name, exc)
            result = RecipeResult(status="error", message=str(exc))

        logger.info("Recipe %s result: %s", self.name, result)
        return result

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(name={self.name!r}, transaction={self.transaction!r})"


def _safe_params(params: dict) -> dict:
    """Redact sensitive fields for logging."""
    safe = {}
    sensitive_keys = {"password", "pwd", "secret", "token"}
    for k, v in params.items():
        if any(s in k.lower() for s in sensitive_keys):
            safe[k] = "***"
        else:
            safe[k] = v
    return safe
