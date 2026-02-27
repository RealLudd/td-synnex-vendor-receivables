"""
DataFrame helpers — Convert between recipe results and DataFrames.

Handles the conversion of batch run results, ALV grid data,
and recipe outputs into pandas DataFrames for analysis.
"""

from __future__ import annotations

import logging
from typing import Optional

import pandas as pd

logger = logging.getLogger(__name__)


def results_to_dataframe(
    row_results: list[dict],
    include_status: bool = True,
    flatten_data: bool = True,
) -> pd.DataFrame:
    """
    Convert batch runner results to a DataFrame.

    Args:
        row_results: List of result dicts from BatchRunner
        include_status: Include status and message columns
        flatten_data: Flatten nested 'data' dict into columns

    Returns:
        DataFrame with one row per processed item.
    """
    if not row_results:
        return pd.DataFrame()

    records = []
    for r in row_results:
        record = {}

        if include_status:
            record["_row_index"] = r.get("row_index", "")
            record["_status"] = r.get("status", "")
            record["_message"] = r.get("message", "")

        if flatten_data and isinstance(r.get("data"), dict):
            for k, v in r["data"].items():
                if not isinstance(v, (list, dict)):  # skip nested structures
                    record[k] = v

        records.append(record)

    return pd.DataFrame(records)


def merge_results_with_input(
    input_df: pd.DataFrame,
    results_df: pd.DataFrame,
    on: str = "_row_index",
) -> pd.DataFrame:
    """
    Merge batch results back with the original input DataFrame.

    This creates a combined view of input data + processing status.
    """
    if on not in results_df.columns:
        # If no row_index, just concat side by side
        return pd.concat([input_df.reset_index(drop=True), results_df.reset_index(drop=True)], axis=1)

    # Merge on row index
    input_with_idx = input_df.copy()
    input_with_idx["_row_index"] = input_with_idx.index

    merged = input_with_idx.merge(results_df, on="_row_index", how="left")
    return merged


def aggregate_extracted_rows(
    batch_results: list[dict],
) -> pd.DataFrame:
    """
    Aggregate all extracted rows from multiple recipe runs.

    When running an extraction recipe (like FBL1N) for multiple vendors,
    each run may return multiple rows. This function combines all of them
    into a single DataFrame.
    """
    all_rows = []

    for result in batch_results:
        rows = result.get("rows") or []
        data = result.get("data", {})

        for row in rows:
            # Add parent context (vendor, company_code, etc.) to each row
            combined = {}
            for k, v in data.items():
                if k != "rows" and not isinstance(v, (list, dict)):
                    combined[f"_source_{k}"] = v
            combined.update(row)
            all_rows.append(combined)

    if not all_rows:
        return pd.DataFrame()

    df = pd.DataFrame(all_rows)
    logger.info("Aggregated %d rows from %d results", len(df), len(batch_results))
    return df
