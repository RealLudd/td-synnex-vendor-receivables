"""
Excel I/O — Read input data from and write results to Excel files.

Finance teams work with Excel. This module handles the conversion
between Excel files and the DataFrames that recipes consume/produce.

Usage:
    # Read vendor list from Excel
    vendors_df = read_excel("input/vendors.xlsx", sheet="Vendors")

    # Write results to Excel with formatting
    write_excel(results_df, "output/results.xlsx", sheet="Results")
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import pandas as pd

logger = logging.getLogger(__name__)


def read_excel(
    filepath: str,
    sheet: Optional[str] = None,
    header_row: int = 0,
    columns: Optional[list[str]] = None,
    dtype: Optional[dict] = None,
) -> pd.DataFrame:
    """
    Read data from an Excel file.

    Args:
        filepath: Path to .xlsx file
        sheet: Sheet name (default: first sheet)
        header_row: Row index for column headers (0-based)
        columns: Only read these columns (None = all)
        dtype: Column dtypes (e.g., {"vendor": str} to preserve leading zeros)

    Returns:
        pandas DataFrame.
    """
    path = Path(filepath)
    if not path.exists():
        raise FileNotFoundError(f"Excel file not found: {filepath}")

    # Default: read all numeric-looking columns as strings
    # (preserves leading zeros in vendor numbers, etc.)
    if dtype is None:
        dtype = str

    df = pd.read_excel(
        filepath,
        sheet_name=sheet or 0,
        header=header_row,
        usecols=columns,
        dtype=dtype,
        engine="openpyxl",
    )

    # Strip whitespace from string columns
    for col in df.select_dtypes(include=["object"]).columns:
        df[col] = df[col].str.strip()

    # Drop fully empty rows
    df = df.dropna(how="all").reset_index(drop=True)

    logger.info("Read %d rows from %s (sheet=%s)", len(df), filepath, sheet or "first")
    return df


def write_excel(
    df: pd.DataFrame,
    filepath: str,
    sheet: str = "Results",
    index: bool = False,
    auto_column_width: bool = True,
) -> str:
    """
    Write a DataFrame to an Excel file with optional formatting.

    Args:
        df: DataFrame to write
        filepath: Output .xlsx file path
        sheet: Sheet name
        index: Include DataFrame index as a column
        auto_column_width: Adjust column widths to fit content

    Returns:
        The filepath written to.
    """
    path = Path(filepath)
    path.parent.mkdir(parents=True, exist_ok=True)

    with pd.ExcelWriter(filepath, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=sheet, index=index)

        if auto_column_width:
            _auto_adjust_columns(writer, sheet, df)

    logger.info("Wrote %d rows to %s (sheet=%s)", len(df), filepath, sheet)
    return filepath


def append_to_excel(
    df: pd.DataFrame,
    filepath: str,
    sheet: str = "Results",
):
    """
    Append rows to an existing Excel file.

    If the file doesn't exist, creates it.
    """
    path = Path(filepath)

    if path.exists():
        existing = pd.read_excel(filepath, sheet_name=sheet, engine="openpyxl")
        combined = pd.concat([existing, df], ignore_index=True)
    else:
        combined = df

    write_excel(combined, filepath, sheet=sheet)
    logger.info("Appended %d rows to %s", len(df), filepath)


def _auto_adjust_columns(writer, sheet_name: str, df: pd.DataFrame):
    """Adjust Excel column widths to fit content."""
    try:
        worksheet = writer.sheets[sheet_name]

        for idx, col in enumerate(df.columns):
            # Calculate max width from header and data
            header_len = len(str(col))
            max_data_len = df[col].astype(str).str.len().max()
            width = max(header_len, max_data_len if pd.notna(max_data_len) else 0)
            width = min(width + 2, 50)  # Cap at 50 chars

            # openpyxl column width
            col_letter = _column_letter(idx + 1)
            worksheet.column_dimensions[col_letter].width = width
    except Exception as exc:
        logger.debug("Could not auto-adjust columns: %s", exc)


def _column_letter(col_num: int) -> str:
    """Convert 1-based column number to Excel letter (1=A, 27=AA, etc.)."""
    result = ""
    while col_num > 0:
        col_num, remainder = divmod(col_num - 1, 26)
        result = chr(65 + remainder) + result
    return result
