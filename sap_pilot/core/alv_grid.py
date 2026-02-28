"""
ALVGrid — Wrapper for reading data from SAP ALV Grid Controls.

ALV (ABAP List Viewer) grids are the modern table display in SAP.
They expose a rich COM interface via GuiGridView (type 141).
"""

from __future__ import annotations

import logging
from typing import Optional

logger = logging.getLogger(__name__)


class ALVGrid:
    """
    Wrapper for GuiGridView — reads data from ALV grids.

    Usage:
        grid = session.find_alv_grid()
        print(grid.row_count, grid.column_count)
        print(grid.column_names)
        data = grid.read_all_rows()  # list[dict]
    """

    def __init__(self, com_obj, element_id: str):
        self._grid = com_obj
        self.id = element_id

    @property
    def row_count(self) -> int:
        """Total number of rows in the grid."""
        try:
            return int(self._grid.RowCount)
        except Exception:
            return 0

    @property
    def column_count(self) -> int:
        """Number of columns in the grid."""
        try:
            return int(self._grid.ColumnCount)
        except Exception:
            return 0

    @property
    def column_names(self) -> list[str]:
        """List of column technical names (field names)."""
        try:
            cols = self._grid.ColumnOrder
            return [str(cols(i)) for i in range(cols.Count)]
        except Exception:
            return self._get_columns_fallback()

    @property
    def column_titles(self) -> dict[str, str]:
        """Map of column technical name → display title."""
        result = {}
        for col_name in self.column_names:
            try:
                title = self._grid.GetColumnTitles(col_name)
                if title and title.Count > 0:
                    result[col_name] = str(title(0))
                else:
                    result[col_name] = col_name
            except Exception:
                result[col_name] = col_name
        return result

    def get_cell_value(self, row: int, column: str) -> str:
        """
        Get the value of a specific cell.

        Args:
            row: Row index (0-based)
            column: Column technical name
        """
        try:
            return str(self._grid.GetCellValue(row, column))
        except Exception:
            return ""

    def read_row(self, row: int) -> dict[str, str]:
        """Read all column values for a specific row."""
        result = {}
        for col in self.column_names:
            result[col] = self.get_cell_value(row, col)
        return result

    def read_all_rows(self) -> list[dict[str, str]]:
        """
        Read all rows from the grid as a list of dicts.

        This is optimized to minimize COM round-trips by:
        1. Getting column names once
        2. Reading row-by-row without re-querying columns
        """
        columns = self.column_names
        total = self.row_count

        if total == 0:
            logger.debug("ALV grid is empty")
            return []

        logger.info("Reading ALV grid: %d rows × %d columns", total, len(columns))

        rows = []
        for r in range(total):
            row_data = {}
            for col in columns:
                row_data[col] = self.get_cell_value(r, col)
            rows.append(row_data)

            # Log progress every 100 rows
            if (r + 1) % 100 == 0:
                logger.debug("Read %d / %d rows", r + 1, total)

        logger.info("Finished reading %d rows from ALV grid", total)
        return rows

    def read_rows_range(self, start: int, end: int) -> list[dict[str, str]]:
        """Read a range of rows [start, end)."""
        columns = self.column_names
        rows = []
        for r in range(start, min(end, self.row_count)):
            row_data = {}
            for col in columns:
                row_data[col] = self.get_cell_value(r, col)
            rows.append(row_data)
        return rows

    def to_dataframe(self):
        """
        Read all rows and return as a pandas DataFrame.

        Requires pandas to be installed.
        """
        import pandas as pd

        data = self.read_all_rows()
        if not data:
            return pd.DataFrame()

        df = pd.DataFrame(data)

        # Use display titles as column names if available
        titles = self.column_titles
        rename_map = {k: v for k, v in titles.items() if k != v and v}
        if rename_map:
            df = df.rename(columns=rename_map)

        return df

    def select_row(self, row: int):
        """Select a specific row in the grid."""
        self._grid.SetCurrentCell(row, self.column_names[0])
        self._grid.SelectedRows = str(row)

    def select_rows(self, rows: list[int]):
        """Select multiple rows."""
        self._grid.SelectedRows = ",".join(str(r) for r in rows)

    def double_click_cell(self, row: int, column: str):
        """Double-click on a specific cell (opens detail view in many transactions)."""
        self._grid.SetCurrentCell(row, column)
        self._grid.DoubleClickCurrentCell()

    def click_cell(self, row: int, column: str):
        """Click on a specific cell."""
        self._grid.SetCurrentCell(row, column)
        self._grid.ClickCurrentCell()

    def press_toolbar_button(self, button_id: str):
        """Press a button on the ALV grid toolbar."""
        self._grid.PressToolbarButton(button_id)

    def set_layout(self, layout: str):
        """
        Set the ALV grid layout/variant.

        Use "/DEFAULT" to reset to default layout (ensures consistent IDs).
        """
        try:
            self._grid.PressToolbarButton("&LAYOUT")
            # This typically opens a popup — handled by popup_handler
        except Exception as exc:
            logger.warning("Could not set ALV layout: %s", exc)

    def _get_columns_fallback(self) -> list[str]:
        """Fallback column detection for older SAP versions."""
        columns = []
        try:
            for i in range(self.column_count):
                col = self._grid.GetColumnOrder(i)
                columns.append(str(col))
        except Exception:
            logger.warning("Could not get column names from ALV grid")
        return columns

    @property
    def raw(self):
        """Access the underlying GuiGridView COM object."""
        return self._grid

    def __repr__(self) -> str:
        return f"ALVGrid(id={self.id!r}, rows={self.row_count}, cols={self.column_count})"
