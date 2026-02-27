"""
BatchRunner — Drive a SAP transaction with rows from a DataFrame.

The batch runner takes a DataFrame of input data, a recipe, and
processes each row through the SAP transaction. Supports:
- Sequential execution
- Parallel execution across multiple sessions
- Checkpoint/resume for crash recovery
- Error handling (skip, abort, retry, pause)

Usage:
    runner = BatchRunner(pool)
    results = runner.execute(
        recipe=FBL1NExtract(),
        data=vendor_df,
        on_error="skip_and_log",
        parallel=3,
        checkpoint_file="run_001.json",
    )
"""

from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Any, Callable, Optional, TYPE_CHECKING

import pandas as pd

from sap_pilot.engine.checkpoint import Checkpoint

if TYPE_CHECKING:
    from sap_pilot.core.session import SAPSession
    from sap_pilot.engine.session_pool import SessionPool
    from sap_pilot.recipes.base import Recipe

logger = logging.getLogger(__name__)


@dataclass
class BatchResult:
    """Summary result of a batch run."""

    total_rows: int = 0
    successful: int = 0
    failed: int = 0
    skipped: int = 0
    elapsed_seconds: float = 0
    row_results: list[dict] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)

    @property
    def success_rate(self) -> float:
        if self.total_rows == 0:
            return 0
        return (self.successful / self.total_rows) * 100

    def to_dataframe(self) -> pd.DataFrame:
        """Convert results to a DataFrame."""
        if not self.row_results:
            return pd.DataFrame()
        return pd.DataFrame(self.row_results)

    def print_summary(self):
        print(f"\n{'='*50}")
        print("Batch Run Summary")
        print(f"{'='*50}")
        print(f"  Total rows: {self.total_rows}")
        print(f"  Successful: {self.successful}")
        print(f"  Failed: {self.failed}")
        print(f"  Skipped: {self.skipped}")
        print(f"  Success rate: {self.success_rate:.1f}%")
        print(f"  Elapsed: {self.elapsed_seconds:.1f}s")

        if self.total_rows > 0 and self.elapsed_seconds > 0:
            rate = self.total_rows / self.elapsed_seconds
            print(f"  Speed: {rate:.1f} rows/sec")

        if self.errors:
            print(f"\n  Errors:")
            for err in self.errors[:10]:
                print(f"    Row {err['row']}: {err['error'][:80]}")
            if len(self.errors) > 10:
                print(f"    ... and {len(self.errors) - 10} more errors")

        print(f"{'='*50}\n")


class BatchRunner:
    """
    Runs a recipe against multiple rows of data.

    Handles sequential and parallel execution, checkpointing,
    and error recovery.
    """

    def __init__(self, pool: "SessionPool"):
        self._pool = pool

    def execute(
        self,
        recipe: "Recipe",
        data: pd.DataFrame,
        on_error: str = "skip_and_log",  # "skip_and_log", "abort", "pause"
        parallel: int = 1,
        checkpoint_file: Optional[str] = None,
        progress_callback: Optional[Callable] = None,
    ) -> BatchResult:
        """
        Execute a recipe for each row in the DataFrame.

        Args:
            recipe: Recipe instance to execute
            data: DataFrame with one row per SAP operation
            on_error: Error handling strategy
            parallel: Number of sessions to use concurrently (1=sequential)
            checkpoint_file: Path to save/resume checkpoint
            progress_callback: Called after each row with (row_index, total, status)

        Returns:
            BatchResult with summary and per-row results.
        """
        total = len(data)
        logger.info(
            "Batch run starting: recipe=%s, rows=%d, parallel=%d, on_error=%s",
            recipe.name, total, parallel, on_error,
        )

        # Set up checkpoint
        checkpoint = None
        if checkpoint_file:
            checkpoint = Checkpoint(checkpoint_file)
            # Check if resuming
            try:
                checkpoint = Checkpoint.load(checkpoint_file)
                logger.info("Resuming from checkpoint: row %d", checkpoint.resume_from)
            except FileNotFoundError:
                checkpoint = Checkpoint(checkpoint_file)
                checkpoint.start(total, recipe_name=recipe.name)

        start_time = time.monotonic()

        if parallel <= 1:
            result = self._run_sequential(
                recipe, data, on_error, checkpoint, progress_callback,
            )
        else:
            result = self._run_parallel(
                recipe, data, on_error, parallel, checkpoint, progress_callback,
            )

        result.elapsed_seconds = time.monotonic() - start_time

        if checkpoint:
            checkpoint.finish()

        logger.info(
            "Batch run complete: %d/%d successful in %.1fs",
            result.successful, result.total_rows, result.elapsed_seconds,
        )

        return result

    def resume(self, checkpoint_file: str, recipe: "Recipe", data: pd.DataFrame, **kwargs) -> BatchResult:
        """Resume a batch run from a checkpoint file."""
        kwargs["checkpoint_file"] = checkpoint_file
        return self.execute(recipe, data, **kwargs)

    def _run_sequential(
        self,
        recipe: "Recipe",
        data: pd.DataFrame,
        on_error: str,
        checkpoint: Optional[Checkpoint],
        progress_callback: Optional[Callable],
    ) -> BatchResult:
        """Execute recipe rows sequentially using a single session."""
        result = BatchResult(total_rows=len(data))

        with self._pool.session() as session:
            for idx, row in data.iterrows():
                row_index = int(idx)

                # Skip already completed rows
                if checkpoint and checkpoint.is_completed(row_index):
                    result.skipped += 1
                    continue

                if checkpoint:
                    checkpoint.mark_in_progress(row_index)

                # Execute recipe for this row
                row_result = self._execute_single_row(
                    recipe, session, row.to_dict(), row_index,
                )

                # Handle result
                if row_result["status"] == "ok":
                    result.successful += 1
                    if checkpoint:
                        checkpoint.mark_done(row_index, "ok", data=row_result.get("data"))
                else:
                    result.failed += 1
                    result.errors.append({"row": row_index, "error": row_result.get("message", "")})
                    if checkpoint:
                        checkpoint.mark_error(row_index, row_result.get("message", ""))

                    if on_error == "abort":
                        logger.error("Aborting at row %d: %s", row_index, row_result.get("message"))
                        break

                result.row_results.append(row_result)

                if progress_callback:
                    progress_callback(row_index, len(data), row_result["status"])

        return result

    def _run_parallel(
        self,
        recipe: "Recipe",
        data: pd.DataFrame,
        on_error: str,
        parallel: int,
        checkpoint: Optional[Checkpoint],
        progress_callback: Optional[Callable],
    ) -> BatchResult:
        """Execute recipe rows in parallel across multiple sessions."""
        result = BatchResult(total_rows=len(data))

        # Build work items
        work_items = []
        for idx, row in data.iterrows():
            row_index = int(idx)
            if checkpoint and checkpoint.is_completed(row_index):
                result.skipped += 1
                continue
            work_items.append((row_index, row.to_dict()))

        if not work_items:
            logger.info("All rows already completed")
            return result

        logger.info("Running %d rows across %d parallel sessions", len(work_items), parallel)

        def process_row(item):
            row_index, row_data = item
            with self._pool.session() as session:
                return self._execute_single_row(recipe, session, row_data, row_index)

        with ThreadPoolExecutor(max_workers=parallel) as executor:
            futures = {
                executor.submit(process_row, item): item[0]
                for item in work_items
            }

            for future in as_completed(futures):
                row_index = futures[future]

                try:
                    row_result = future.result()
                except Exception as exc:
                    row_result = {
                        "row_index": row_index,
                        "status": "error",
                        "message": str(exc),
                    }

                if row_result["status"] == "ok":
                    result.successful += 1
                    if checkpoint:
                        checkpoint.mark_done(row_index, "ok", data=row_result.get("data"))
                else:
                    result.failed += 1
                    result.errors.append({"row": row_index, "error": row_result.get("message", "")})
                    if checkpoint:
                        checkpoint.mark_error(row_index, row_result.get("message", ""))

                result.row_results.append(row_result)

                if progress_callback:
                    progress_callback(row_index, len(data), row_result["status"])

        # Sort results by row index
        result.row_results.sort(key=lambda r: r.get("row_index", 0))
        return result

    def _execute_single_row(
        self,
        recipe: "Recipe",
        session: "SAPSession",
        row_data: dict,
        row_index: int,
    ) -> dict:
        """Execute a recipe for a single row with error handling."""
        try:
            recipe_result = recipe.execute(session, row_data)
            return {
                "row_index": row_index,
                "status": recipe_result.status,
                "message": recipe_result.message,
                "data": recipe_result.data,
            }
        except Exception as exc:
            logger.error("Row %d failed: %s", row_index, exc)

            # Take screenshot on error
            try:
                session.screenshot(f"error_row_{row_index}.png")
            except Exception:
                pass

            return {
                "row_index": row_index,
                "status": "error",
                "message": str(exc),
            }
