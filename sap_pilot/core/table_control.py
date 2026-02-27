"""
TableControl — Wrapper for old-style SAP Table Controls (GuiTableControl).

Table Controls are the legacy table display in SAP (pre-ALV).
Very common in SAP 6.8 / 4.6 transactions.

Key difference from ALV Grid:
- Only visible rows are accessible via COM at any time
- Must scroll to read all rows
- Cell IDs include row/column indices like tblNAME/ctxtFIELD[col,row]
"""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from sap_pilot.core.session import SAPSession

logger = logging.getLogger(__name__)


class TableControl:
    """
    Wrapper for GuiTableControl — reads/writes old-style SAP tables.

    These tables only expose visible rows at a time. To read all data,
    we must scroll down and read each "page" of visible rows.

    Usage:
        table = session.find_table_control("wnd[0]/usr/tblSAPMF05A")
        all_data = table.read_all()
        table.set_cell(0, "RF05A-NEWBS", "31")
    """

    def __init__(self, com_obj, element_id: str, session: SAPSession):
        self._table = com_obj
        self.id = element_id
        self._session = session

    @property
    def row_count(self) -> int:
        """Total number of rows (including non-visible)."""
        try:
            return int(self._table.RowCount)
        except Exception:
            return 0

    @property
    def visible_row_count(self) -> int:
        """Number of rows currently visible on screen."""
        try:
            return int(self._table.VisibleRowCount)
        except Exception:
            return 0

    @property
    def column_count(self) -> int:
        """Number of columns."""
        try:
            return int(self._table.Columns.Count)
        except Exception:
            return 0

    @property
    def columns(self) -> list[str]:
        """List of column names (field names)."""
        result = []
        try:
            for i in range(self._table.Columns.Count):
                col = self._table.Columns(i)
                result.append(str(col.Name))
        except Exception:
            pass
        return result

    @property
    def current_row(self) -> int:
        """Currently selected row index."""
        try:
            return int(self._table.CurrentRow)
        except Exception:
            return 0

    @property
    def vertical_scrollbar(self):
        """Access the vertical scrollbar (for manual scroll control)."""
        try:
            return self._table.VerticalScrollbar
        except Exception:
            return None

    def get_cell_value(self, visible_row: int, column_name: str) -> str:
        """
        Get the value of a cell in the visible area.

        Args:
            visible_row: Row index within currently visible rows (0-based)
            column_name: Column/field name
        """
        try:
            cell = self._table.GetCell(visible_row, column_name)
            return str(cell.Text)
        except Exception:
            return ""

    def set_cell_value(self, visible_row: int, column_name: str, value: str):
        """
        Set the value of a cell in the visible area.

        Args:
            visible_row: Row index within currently visible rows (0-based)
            column_name: Column/field name
            value: New value
        """
        try:
            cell = self._table.GetCell(visible_row, column_name)
            cell.Text = str(value)
        except Exception as exc:
            logger.error(
                "Failed to set cell [%d, %s] = %r: %s",
                visible_row, column_name, value, exc,
            )
            raise

    def read_visible_rows(self) -> list[dict[str, str]]:
        """Read all currently visible rows."""
        cols = self.columns
        rows = []
        for r in range(self.visible_row_count):
            row_data = {}
            for col in cols:
                row_data[col] = self.get_cell_value(r, col)
            rows.append(row_data)
        return rows

    def read_all(self) -> list[dict[str, str]]:
        """
        Read ALL rows by scrolling through the entire table.

        This is the key method for Table Controls — handles the scrolling
        that's required because only visible rows are accessible.
        """
        total = self.row_count
        visible = self.visible_row_count
        cols = self.columns

        if total == 0 or visible == 0:
            return []

        logger.info(
            "Reading table control: %d total rows, %d visible at a time, %d columns",
            total, visible, len(cols),
        )

        all_rows = []
        scroll_pos = 0

        # Scroll to top first
        self._scroll_to(0)

        while scroll_pos < total:
            # Read visible rows
            rows_to_read = min(visible, total - scroll_pos)
            for r in range(rows_to_read):
                row_data = {}
                for col in cols:
                    row_data[col] = self.get_cell_value(r, col)
                all_rows.append(row_data)

            scroll_pos += rows_to_read

            # Scroll down if there are more rows
            if scroll_pos < total:
                self._scroll_to(scroll_pos)
                time.sleep(0.05)  # Small pause for scroll to take effect

            # Log progress
            if scroll_pos % 100 == 0 or scroll_pos >= total:
                logger.debug("Read %d / %d rows", min(scroll_pos, total), total)

        logger.info("Finished reading %d rows from table control", len(all_rows))
        return all_rows

    def _scroll_to(self, position: int):
        """Scroll the table to a specific row position."""
        scrollbar = self.vertical_scrollbar
        if scrollbar:
            try:
                scrollbar.Position = position
            except Exception as exc:
                logger.warning("Could not scroll to position %d: %s", position, exc)

    def select_row(self, visible_row: int):
        """Select a row in the visible area."""
        try:
            self._table.GetAbsoluteRow(visible_row).Selected = True
        except Exception:
            # Fallback for older SAP versions
            try:
                row = self._table.Rows(visible_row)
                row.Selected = True
            except Exception as exc:
                logger.warning("Could not select row %d: %s", visible_row, exc)

    def press_button_in_row(self, visible_row: int, column_name: str):
        """Press a button located in a table cell."""
        try:
            cell = self._table.GetCell(visible_row, column_name)
            cell.Press()
        except Exception as exc:
            logger.error("Failed to press button at [%d, %s]: %s", visible_row, column_name, exc)
            raise

    def add_row(self):
        """Add a new row to the table (presses the insert/add button)."""
        try:
            # Try standard new-row approach
            self._table.InsertRow()
        except Exception:
            logger.debug("InsertRow not available — try pressing Ins key or toolbar button")

    def to_dataframe(self):
        """Read all rows and return as a pandas DataFrame."""
        import pandas as pd

        data = self.read_all()
        return pd.DataFrame(data) if data else pd.DataFrame()

    @property
    def raw(self):
        """Access the underlying GuiTableControl COM object."""
        return self._table

    def __repr__(self) -> str:
        return (
            f"TableControl(id={self.id!r}, "
            f"rows={self.row_count}, visible={self.visible_row_count}, "
            f"cols={self.column_count})"
        )
