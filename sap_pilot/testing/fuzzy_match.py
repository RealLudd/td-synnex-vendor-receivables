"""
Fuzzy Match — "Did you mean?" suggestions for wrong element IDs.

When a script references an element ID that doesn't exist on the screen,
this module finds the most similar IDs that do exist.

Uses edit distance (Levenshtein) and structural similarity to rank matches.
"""

from __future__ import annotations

import logging
from typing import Optional

logger = logging.getLogger(__name__)


def find_closest_ids(
    target: str,
    candidates: list[str],
    max_results: int = 5,
    max_distance: int = 20,
) -> list[str]:
    """
    Find element IDs most similar to the target.

    Uses a combination of:
    1. Suffix matching (the field name part after the last /)
    2. Levenshtein edit distance
    3. Common substring matching

    Args:
        target: The incorrect element ID
        candidates: List of valid element IDs on the current screen
        max_results: Maximum number of suggestions to return
        max_distance: Maximum edit distance to consider

    Returns:
        List of similar IDs, ranked by similarity (best first).
    """
    if not candidates:
        return []

    scored = []

    target_lower = target.lower()
    target_suffix = target.rsplit("/", 1)[-1].lower()
    target_parts = set(target.lower().replace("/", " ").replace("[", " ").replace("]", " ").split())

    for cand in candidates:
        cand_lower = cand.lower()
        cand_suffix = cand.rsplit("/", 1)[-1].lower()
        cand_parts = set(cand.lower().replace("/", " ").replace("[", " ").replace("]", " ").split())

        # Score components (lower is better)
        score = 0

        # 1. Suffix similarity (most important — the field name)
        suffix_dist = _levenshtein(target_suffix, cand_suffix)
        score += suffix_dist * 2  # Weight suffix heavily

        # 2. Full path distance
        full_dist = _levenshtein(target_lower, cand_lower)
        score += full_dist

        # 3. Bonus for shared path parts
        common_parts = target_parts & cand_parts
        score -= len(common_parts) * 3  # Bonus for shared parts

        # 4. Bonus for same window and area
        if target_lower.startswith("wnd[0]/usr/") and cand_lower.startswith("wnd[0]/usr/"):
            score -= 5
        if target_lower.startswith("wnd[0]/tbar") and cand_lower.startswith("wnd[0]/tbar"):
            score -= 5

        # 5. Bonus for same element type prefix (ctxt, txt, btn, etc.)
        target_prefix = _get_type_prefix(target_suffix)
        cand_prefix = _get_type_prefix(cand_suffix)
        if target_prefix and cand_prefix and target_prefix == cand_prefix:
            score -= 5

        # 6. Substring containment
        if target_suffix in cand_lower or cand_suffix in target_lower:
            score -= 10

        if full_dist <= max_distance:
            scored.append((score, cand))

    # Sort by score (lower is better)
    scored.sort(key=lambda x: x[0])

    return [cand for _, cand in scored[:max_results]]


def suggest_correction(
    wrong_id: str,
    candidates: list[str],
) -> Optional[str]:
    """
    Get the single best suggestion for a wrong element ID.

    Returns None if no reasonable match is found.
    """
    matches = find_closest_ids(wrong_id, candidates, max_results=1, max_distance=15)
    return matches[0] if matches else None


def _get_type_prefix(field_name: str) -> str:
    """Extract the type prefix from a field name."""
    prefixes = ["ctxt", "txt", "pwd", "cmb", "chk", "rad", "btn", "lbl", "tbl", "sub", "ssub"]
    for prefix in prefixes:
        if field_name.lower().startswith(prefix):
            return prefix
    return ""


def _levenshtein(s1: str, s2: str) -> int:
    """
    Compute the Levenshtein edit distance between two strings.

    Implemented without external dependencies for portability.
    """
    if len(s1) < len(s2):
        return _levenshtein(s2, s1)

    if len(s2) == 0:
        return len(s1)

    previous_row = range(len(s2) + 1)
    for i, c1 in enumerate(s1):
        current_row = [i + 1]
        for j, c2 in enumerate(s2):
            insertions = previous_row[j + 1] + 1
            deletions = current_row[j] + 1
            substitutions = previous_row[j] + (c1 != c2)
            current_row.append(min(insertions, deletions, substitutions))
        previous_row = current_row

    return previous_row[-1]
