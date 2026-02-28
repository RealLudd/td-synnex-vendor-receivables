"""
FBL5N Recipe — Customer Line Items.

Extracts customer line items for a given company code and customer.

Transaction: FBL5N (Customer Line Items)

Required params:
    company_code: Company code (e.g., "1000")
    customer: Customer number (e.g., "0000200456")

Optional params:
    key_date: Key date for open items (default: today)
    item_type: "open" (default), "cleared", or "all"
"""

from __future__ import annotations

import logging
from datetime import date

from sap_pilot.recipes.base import Recipe, RecipeResult

logger = logging.getLogger(__name__)


class FBL5NExtract(Recipe):
    """Extract customer line items from FBL5N."""

    name = "fbl5n_extract"
    transaction = "FBL5N"
    description = "Extract customer line items (open/cleared/all)"
    required_params = ["company_code", "customer"]

    def execute(self, session, params: dict) -> RecipeResult:
        company_code = str(params["company_code"])
        customer = str(params["customer"])
        key_date = str(params.get("key_date", date.today().strftime("%d.%m.%Y")))
        item_type = str(params.get("item_type", "open")).lower()

        session.start_transaction("FBL5N")

        # Set company code
        session.set_text("wnd[0]/usr/ctxtDD_BUKRS-LOW", company_code)

        # Set customer number
        session.set_text("wnd[0]/usr/ctxtDD_KUNNR-LOW", customer)

        # Set item type
        if item_type == "open":
            session.select_radio("wnd[0]/usr/radX_OPSEL")
        elif item_type == "cleared":
            session.select_radio("wnd[0]/usr/radX_CLSEL")
        elif item_type == "all":
            session.select_radio("wnd[0]/usr/radX_AISEL")
        else:
            session.select_radio("wnd[0]/usr/radX_OPSEL")

        # Set key date
        if item_type in ("open", "all"):
            try:
                session.set_text("wnd[0]/usr/ctxtPA_STIDA", key_date)
            except Exception:
                pass

        # Execute
        session.press_f8()

        # Check status bar
        sbar = session.status_bar
        if sbar.has_error():
            msg = sbar.text
            if "no item" in msg.lower() or "no data" in msg.lower():
                return RecipeResult(
                    status="no_data",
                    message=msg,
                    data={"customer": customer, "company_code": company_code},
                    rows=[],
                )
            return RecipeResult(status="error", message=msg)

        # Read ALV grid
        try:
            grid = session.find_alv_grid()
            rows = grid.read_all_rows()

            return RecipeResult(
                status="ok",
                data={
                    "customer": customer,
                    "company_code": company_code,
                    "row_count": len(rows),
                },
                rows=rows,
            )
        except Exception as exc:
            return RecipeResult(
                status="error",
                message=f"Could not read results: {exc}",
            )
