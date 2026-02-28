"""
FBL1N Recipe — Vendor Line Items.

Extracts open vendor line items for a given company code and vendor.
This is the most common starting point for vendor receivables automation.

Transaction: FBL1N (Vendor Line Items)

Required params:
    company_code: Company code (e.g., "1000")
    vendor: Vendor number (e.g., "0000100123")

Optional params:
    key_date: Key date for open items (default: today)
    item_type: "open" (default), "cleared", or "all"
    layout: ALV layout variant (default: "/DEFAULT")
"""

from __future__ import annotations

import logging
from datetime import date
from typing import Optional

from sap_pilot.recipes.base import Recipe, RecipeResult

logger = logging.getLogger(__name__)


class FBL1NExtract(Recipe):
    """Extract vendor line items from FBL1N."""

    name = "fbl1n_extract"
    transaction = "FBL1N"
    description = "Extract vendor line items (open/cleared/all)"
    required_params = ["company_code", "vendor"]

    def execute(self, session, params: dict) -> RecipeResult:
        company_code = str(params["company_code"])
        vendor = str(params["vendor"])
        key_date = str(params.get("key_date", date.today().strftime("%d.%m.%Y")))
        item_type = str(params.get("item_type", "open")).lower()
        layout = params.get("layout")

        # Start transaction (handled by pre_execute, but we do it here
        # to keep the recipe self-contained and easier to read)
        session.start_transaction("FBL1N")

        # Set company code
        session.set_text("wnd[0]/usr/ctxtDD_BUKRS-LOW", company_code)

        # Set vendor number
        session.set_text("wnd[0]/usr/ctxtKD_LIFNR-LOW", vendor)

        # Set item type (radio buttons)
        if item_type == "open":
            session.select_radio("wnd[0]/usr/radX_OPSEL")
        elif item_type == "cleared":
            session.select_radio("wnd[0]/usr/radX_CLSEL")
        elif item_type == "all":
            session.select_radio("wnd[0]/usr/radX_AISEL")
        else:
            session.select_radio("wnd[0]/usr/radX_OPSEL")

        # Set key date (for open items)
        if item_type in ("open", "all"):
            try:
                session.set_text("wnd[0]/usr/ctxtPA_STIDA", key_date)
            except Exception:
                logger.debug("Key date field not available or not editable")

        # Execute (F8)
        session.press_f8()

        # Check for "no data" in status bar
        sbar = session.status_bar
        if sbar.has_error():
            msg = sbar.text
            if "no item" in msg.lower() or "no data" in msg.lower():
                return RecipeResult(
                    status="no_data",
                    message=msg,
                    data={"vendor": vendor, "company_code": company_code},
                    rows=[],
                )
            return RecipeResult(status="error", message=msg)

        # Try to read ALV grid data
        try:
            grid = session.find_alv_grid()

            if layout:
                try:
                    grid.set_layout(layout)
                except Exception:
                    pass

            rows = grid.read_all_rows()

            return RecipeResult(
                status="ok",
                data={
                    "vendor": vendor,
                    "company_code": company_code,
                    "row_count": len(rows),
                },
                rows=rows,
            )

        except Exception as exc:
            # ALV grid not found — try table control (older SAP)
            logger.debug("ALV grid not found, trying table control: %s", exc)

            try:
                # In older SAP versions, FBL1N may use a list display
                # Try reading from the list
                return RecipeResult(
                    status="warning",
                    message="Data displayed in list format (not ALV grid). Manual extraction may be needed.",
                    data={"vendor": vendor, "company_code": company_code},
                )
            except Exception as exc2:
                return RecipeResult(
                    status="error",
                    message=f"Could not read results: {exc2}",
                )


class FBL1NBatchExtract(Recipe):
    """
    Batch extract vendor line items for multiple vendors.

    This is a convenience wrapper that runs FBL1NExtract for each vendor
    and aggregates all rows into a single result.

    Required params:
        company_code: Company code
        vendor: Vendor number (handled per-row by BatchRunner)
    """

    name = "fbl1n_batch_extract"
    transaction = "FBL1N"
    description = "Batch extract line items for multiple vendors"
    required_params = ["company_code", "vendor"]

    def __init__(self):
        self._single = FBL1NExtract()

    def execute(self, session, params: dict) -> RecipeResult:
        return self._single.execute(session, params)
