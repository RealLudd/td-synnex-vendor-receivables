"""
Checkpoint — Save and resume batch processing progress.

When processing 200 invoices, if it crashes at row 87, don't start over.
The checkpoint saves progress after each row so you can resume.

Usage:
    cp = Checkpoint("run_001.json")
    cp.start(total_rows=200)

    for i, row in enumerate(data):
        if cp.is_completed(i):
            continue  # skip already-done rows

        cp.mark_in_progress(i)
        result = process_row(row)
        cp.mark_done(i, result)

    cp.finish()

    # If crashed, later:
    cp = Checkpoint.load("run_001.json")
    next_row = cp.resume_from  # → 87
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)


@dataclass
class RowResult:
    """Result of processing a single row."""

    row_index: int
    status: str  # "ok", "error", "skipped"
    message: str = ""
    data: Optional[dict] = None
    timestamp: float = 0

    def to_dict(self) -> dict:
        return {
            "row_index": self.row_index,
            "status": self.status,
            "message": self.message,
            "data": self.data,
            "timestamp": self.timestamp,
        }

    @classmethod
    def from_dict(cls, d: dict) -> RowResult:
        return cls(
            row_index=d["row_index"],
            status=d["status"],
            message=d.get("message", ""),
            data=d.get("data"),
            timestamp=d.get("timestamp", 0),
        )


class Checkpoint:
    """
    Persistent checkpoint for batch processing.

    Saves progress to a JSON file after each row so processing
    can be resumed from the last successful row.
    """

    def __init__(self, filepath: str):
        self._filepath = Path(filepath)
        self._total_rows = 0
        self._results: dict[int, RowResult] = {}
        self._start_time: float = 0
        self._current_row: int = -1
        self._recipe_name: str = ""
        self._metadata: dict = {}

    @property
    def filepath(self) -> str:
        return str(self._filepath)

    @property
    def total_rows(self) -> int:
        return self._total_rows

    @property
    def completed_count(self) -> int:
        return sum(1 for r in self._results.values() if r.status in ("ok", "skipped"))

    @property
    def error_count(self) -> int:
        return sum(1 for r in self._results.values() if r.status == "error")

    @property
    def progress_pct(self) -> float:
        if self._total_rows == 0:
            return 0
        return (self.completed_count / self._total_rows) * 100

    @property
    def resume_from(self) -> int:
        """The row index to resume from (first non-completed row)."""
        for i in range(self._total_rows):
            if i not in self._results or self._results[i].status == "error":
                return i
        return self._total_rows  # all done

    @property
    def failed_rows(self) -> list[int]:
        """List of row indices that failed."""
        return [i for i, r in self._results.items() if r.status == "error"]

    @property
    def results(self) -> dict[int, RowResult]:
        return dict(self._results)

    def start(
        self,
        total_rows: int,
        recipe_name: str = "",
        metadata: Optional[dict] = None,
    ):
        """Start a new checkpoint session."""
        self._total_rows = total_rows
        self._start_time = time.time()
        self._recipe_name = recipe_name
        self._metadata = metadata or {}
        self._results.clear()

        logger.info("Checkpoint started: %d rows, file=%s", total_rows, self._filepath)
        self._save()

    def is_completed(self, row_index: int) -> bool:
        """Check if a row has already been successfully processed."""
        result = self._results.get(row_index)
        return result is not None and result.status in ("ok", "skipped")

    def mark_in_progress(self, row_index: int):
        """Mark a row as currently being processed."""
        self._current_row = row_index

    def mark_done(
        self,
        row_index: int,
        status: str = "ok",
        message: str = "",
        data: Optional[dict] = None,
    ):
        """Mark a row as completed (success or error)."""
        self._results[row_index] = RowResult(
            row_index=row_index,
            status=status,
            message=message,
            data=data,
            timestamp=time.time(),
        )

        # Save after every row
        self._save()

        # Log progress periodically
        done = self.completed_count
        if done % 10 == 0 or done == self._total_rows:
            logger.info("Progress: %d/%d (%.1f%%)", done, self._total_rows, self.progress_pct)

    def mark_error(self, row_index: int, error: str, data: Optional[dict] = None):
        """Mark a row as failed."""
        self.mark_done(row_index, status="error", message=error, data=data)

    def mark_skipped(self, row_index: int, reason: str = ""):
        """Mark a row as skipped."""
        self.mark_done(row_index, status="skipped", message=reason)

    def finish(self):
        """Finalize the checkpoint — saves final state."""
        self._save()
        elapsed = time.time() - self._start_time
        logger.info(
            "Checkpoint finished: %d/%d completed, %d errors, %.1fs elapsed",
            self.completed_count, self._total_rows, self.error_count, elapsed,
        )

    def _save(self):
        """Save checkpoint state to disk."""
        data = {
            "version": 1,
            "recipe_name": self._recipe_name,
            "total_rows": self._total_rows,
            "start_time": self._start_time,
            "last_update": time.time(),
            "current_row": self._current_row,
            "completed_count": self.completed_count,
            "error_count": self.error_count,
            "metadata": self._metadata,
            "results": {
                str(k): v.to_dict() for k, v in self._results.items()
            },
        }

        # Write atomically (write to temp, then rename)
        tmp_path = self._filepath.with_suffix(".tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        tmp_path.rename(self._filepath)

    @classmethod
    def load(cls, filepath: str) -> Checkpoint:
        """Load a checkpoint from a previously saved file."""
        path = Path(filepath)
        if not path.exists():
            raise FileNotFoundError(f"Checkpoint file not found: {filepath}")

        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)

        cp = cls(filepath)
        cp._total_rows = data["total_rows"]
        cp._start_time = data.get("start_time", 0)
        cp._recipe_name = data.get("recipe_name", "")
        cp._metadata = data.get("metadata", {})
        cp._current_row = data.get("current_row", -1)

        for key, result_data in data.get("results", {}).items():
            cp._results[int(key)] = RowResult.from_dict(result_data)

        logger.info(
            "Checkpoint loaded: %d/%d completed, resume from row %d",
            cp.completed_count, cp._total_rows, cp.resume_from,
        )

        return cp

    def print_summary(self):
        """Print a summary of the checkpoint state."""
        elapsed = time.time() - self._start_time if self._start_time else 0

        print(f"\n{'='*50}")
        print(f"Checkpoint: {self._filepath}")
        print(f"{'='*50}")
        print(f"  Recipe: {self._recipe_name}")
        print(f"  Total rows: {self._total_rows}")
        print(f"  Completed: {self.completed_count}")
        print(f"  Errors: {self.error_count}")
        print(f"  Progress: {self.progress_pct:.1f}%")
        print(f"  Elapsed: {elapsed:.1f}s")
        print(f"  Resume from: row {self.resume_from}")

        if self.failed_rows:
            print(f"\n  Failed rows: {self.failed_rows[:20]}")
            if len(self.failed_rows) > 20:
                print(f"  ... and {len(self.failed_rows) - 20} more")

        print(f"{'='*50}\n")

    def __repr__(self) -> str:
        return (
            f"Checkpoint(completed={self.completed_count}/{self._total_rows}, "
            f"errors={self.error_count}, resume_from={self.resume_from})"
        )
