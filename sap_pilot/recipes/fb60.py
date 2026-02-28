"""
FB60 Recipe — Enter Incoming Invoices.

Posts vendor invoices with line item details.

Transaction: FB60 (Enter Incoming Invoices)

Required params:
    vendor: Vendor number
    invoice_date: Invoice date (DD.MM.YYYY)
    posting_date: Posting date (DD.MM.YYYY)
    amount: Invoice amount
    company_code: Company code

Optional params:
    reference: Reference/invoice number
    text: Header text
    tax_code: Tax code
    gl_account: G/L account for expense line
    cost_center: Cost center
"""

from __future__ import annotations

import logging

from sap_pilot.recipes.base import Recipe, RecipeResult

logger = logging.getLogger(__name__)


class FB60Post(Recipe):
    """Post incoming vendor invoices via FB60."""

    name = "fb60_post"
    transaction = "FB60"
    description = "Post incoming vendor invoices"
    required_params = ["vendor", "invoice_date", "posting_date", "amount", "company_code"]

    def execute(self, session, params: dict) -> RecipeResult:
        vendor = str(params["vendor"])
        invoice_date = str(params["invoice_date"])
        posting_date = str(params["posting_date"])
        amount = str(params["amount"])
        company_code = str(params["company_code"])
        reference = str(params.get("reference", ""))
        text = str(params.get("text", ""))
        tax_code = str(params.get("tax_code", ""))
        gl_account = str(params.get("gl_account", ""))
        cost_center = str(params.get("cost_center", ""))

        session.start_transaction("FB60")

        # Header fields
        session.set_text("wnd[0]/usr/ctxtBKPF-BUKRS", company_code)
        session.set_text("wnd[0]/usr/ctxtBKPF-LIFNR", vendor)
        session.set_text("wnd[0]/usr/ctxtBKPF-BLDAT", invoice_date)
        session.set_text("wnd[0]/usr/ctxtBKPF-BUDAT", posting_date)
        session.set_text("wnd[0]/usr/txtBKPF-WRBTR", amount)

        if reference:
            session.set_text("wnd[0]/usr/txtBKPF-XBLNR", reference)

        if text:
            try:
                session.set_text("wnd[0]/usr/txtBKPF-BKTXT", text)
            except Exception:
                pass

        # Line item fields (first line in the table)
        if gl_account:
            try:
                session.set_text("wnd[0]/usr/tblSAPMF05ATCL01/ctxtBSEG-HKONT[0,0]", gl_account)
            except Exception:
                # Try alternative path for different FB60 variants
                try:
                    session.set_text("wnd[0]/usr/txtBSEG-HKONT", gl_account)
                except Exception:
                    logger.warning("Could not set G/L account field")

        if tax_code:
            try:
                session.set_text("wnd[0]/usr/tblSAPMF05ATCL01/ctxtBSEG-MWSKZ[1,0]", tax_code)
            except Exception:
                pass

        if cost_center:
            try:
                session.set_text("wnd[0]/usr/tblSAPMF05ATCL01/ctxtBSEG-KOSTL[3,0]", cost_center)
            except Exception:
                pass

        # Set line item amount
        try:
            session.set_text("wnd[0]/usr/tblSAPMF05ATCL01/txtBSEG-WRBTR[0,0]", amount)
        except Exception:
            pass

        # Post the document (Ctrl+S or toolbar Save button)
        session.send_vkey(11)  # F11 = Save/Post

        # Check result
        sbar = session.status_bar
        if sbar.has_error():
            return RecipeResult(
                status="error",
                message=sbar.text,
                data={"vendor": vendor, "amount": amount},
            )

        # Extract document number from success message
        doc_number = ""
        if sbar.message.is_success:
            msg_text = sbar.text
            # SAP typically says "Document XXXXXXXXXX was posted in company code XXXX"
            parts = msg_text.split()
            for i, part in enumerate(parts):
                if part.lower() == "document" and i + 1 < len(parts):
                    doc_number = parts[i + 1]
                    break

        return RecipeResult(
            status="ok",
            message=sbar.text,
            data={
                "vendor": vendor,
                "amount": amount,
                "document_number": doc_number,
                "company_code": company_code,
            },
        )
