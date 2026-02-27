"""
Parallel execution utilities for SAP GUI scripting.

Provides helpers for splitting work across multiple SAP sessions
and collecting results. Built on top of SessionPool.

Note: SAP GUI COM objects are STA (Single-Threaded Apartment).
Each thread must interact with its own session — you cannot share
a session across threads.

Usage:
    results = parallel_execute(
        pool=pool,
        func=my_extract_function,
        items=vendor_list,
        max_workers=3,
    )
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Callable, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from sap_pilot.core.session import SAPSession
    from sap_pilot.engine.session_pool import SessionPool

logger = logging.getLogger(__name__)


def parallel_execute(
    pool: "SessionPool",
    func: Callable[["SAPSession", Any], Any],
    items: list[Any],
    max_workers: int = 3,
    on_error: str = "skip",  # "skip", "abort", "collect"
) -> list[dict]:
    """
    Execute a function in parallel across multiple SAP sessions.

    Args:
        pool: SessionPool with available sessions
        func: Function taking (session, item) and returning a result
        items: List of items to process
        max_workers: Number of parallel workers (capped by pool size)
        on_error: How to handle errors per item

    Returns:
        List of {index, item, result, status, error} dicts.
    """
    actual_workers = min(max_workers, pool.available_count + 1)
    logger.info(
        "Parallel execute: %d items, %d workers", len(items), actual_workers,
    )

    results = []
    abort_flag = False

    def process_item(index_and_item):
        idx, item = index_and_item
        with pool.session() as session:
            result = func(session, item)
            return {"index": idx, "item": item, "result": result, "status": "ok"}

    with ThreadPoolExecutor(max_workers=actual_workers) as executor:
        futures = {}
        for idx, item in enumerate(items):
            if abort_flag:
                results.append({
                    "index": idx, "item": item, "result": None,
                    "status": "skipped", "error": "Aborted",
                })
                continue

            future = executor.submit(process_item, (idx, item))
            futures[future] = idx

        for future in as_completed(futures):
            idx = futures[future]
            try:
                result = future.result()
                results.append(result)
            except Exception as exc:
                error_entry = {
                    "index": idx,
                    "item": items[idx],
                    "result": None,
                    "status": "error",
                    "error": str(exc),
                }
                results.append(error_entry)
                logger.error("Item %d failed: %s", idx, exc)

                if on_error == "abort":
                    abort_flag = True

    # Sort by original index
    results.sort(key=lambda r: r["index"])

    ok_count = sum(1 for r in results if r["status"] == "ok")
    err_count = sum(1 for r in results if r["status"] == "error")
    logger.info("Parallel execute complete: %d ok, %d errors", ok_count, err_count)

    return results


def split_work(items: list, num_chunks: int) -> list[list]:
    """Split a list into roughly equal chunks for parallel processing."""
    if num_chunks <= 0:
        return [items]

    chunk_size = max(1, len(items) // num_chunks)
    chunks = []
    for i in range(0, len(items), chunk_size):
        chunks.append(items[i : i + chunk_size])

    # If we got more chunks than requested, merge the last ones
    while len(chunks) > num_chunks:
        last = chunks.pop()
        chunks[-1].extend(last)

    return chunks
