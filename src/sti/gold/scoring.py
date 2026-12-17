"""STI-206: Cohort-based Popularity Score (0-100) with missing-input weight re-normalization."""

from __future__ import annotations

import json
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

DEFAULT_FORMULA_VERSION = "1.0.0"
_SCORE_QUANT = Decimal("0.0001")
_WEIGHTS = {
    "V": 0.40,
    "E": 0.30,
    "R": 0.20,
    "C": 0.10,
}


def compute_percentile_scores(
    values: list[float | None],
    *,
    higher_is_better: bool = True,
) -> list[float | None]:
    """Compute 0-100 percentile scores for non-None values; None stays None."""
    indexed = [(i, float(v)) for i, v in enumerate(values) if v is not None]
    out: list[float | None] = [None] * len(values)
    n = len(indexed)
    if n == 0:
        return out
    if n == 1:
        out[indexed[0][0]] = 50.0
        return out

    indexed.sort(key=lambda pair: pair[1], reverse=not higher_is_better)
    for rank_idx, (orig_idx, _) in enumerate(indexed):
        out[orig_idx] = (100.0 * rank_idx) / (n - 1)
    return out


def score_popularity_cohort(
    snapshots: list[dict[str, Any]],
    *,
    formula_version: str = DEFAULT_FORMULA_VERSION,
) -> list[dict[str, Any]]:
    """Compute popularity_score (0-100) and score_components within each (platform, market_scope, source_type) cohort."""
    cohorts: dict[tuple[str, str, str], list[int]] = defaultdict(list)
    for idx, snap in enumerate(snapshots):
        key = (snap["platform"], snap["market_scope"], snap["source_type"])
        cohorts[key].append(idx)

    scored = [dict(s) for s in snapshots]
    for indices in cohorts.values():
        v_raw = [
            float(scored[i]["content_count"])
            if scored[i].get("content_count") is not None
            else (
                float(scored[i]["observation_count"])
                if scored[i].get("observation_count") is not None
                else None
            )
            for i in indices
        ]
        e_raw = [
            float(scored[i]["engagement_proxy"])
            if scored[i].get("engagement_proxy") is not None
            else None
            for i in indices
        ]
        r_raw = [
            float(scored[i]["source_rank"])
            if scored[i].get("source_rank") is not None
            else None
            for i in indices
        ]
        c_raw = [
            float(scored[i]["creator_count"])
            if (
                scored[i].get("creator_count") is not None
                and scored[i]["creator_count"] > 0
            )
            else None
            for i in indices
        ]

        v_scores = compute_percentile_scores(v_raw, higher_is_better=True)
        e_scores = compute_percentile_scores(e_raw, higher_is_better=True)
        r_scores = compute_percentile_scores(r_raw, higher_is_better=False)
        c_scores = compute_percentile_scores(c_raw, higher_is_better=True)

        cohort_size = len(indices)
        for pos, snap_idx in enumerate(indices):
            comps = {
                "V": v_scores[pos],
                "E": e_scores[pos],
                "R": r_scores[pos],
                "C": c_scores[pos],
            }
            available_weight = sum(
                _WEIGHTS[k] for k, val in comps.items() if val is not None
            )
            if available_weight > 0:
                raw_p = sum(
                    (_WEIGHTS[k] / available_weight) * val
                    for k, val in comps.items()
                    if val is not None
                )
                pop_score: Decimal | None = Decimal(str(raw_p)).quantize(
                    _SCORE_QUANT, rounding=ROUND_HALF_UP
                )
            else:
                pop_score = None

            scored[snap_idx]["popularity_score"] = pop_score
            scored[snap_idx]["score_components"] = json.dumps(
                {
                    "formula_version": formula_version,
                    **comps,
                    "weights": _WEIGHTS,
                    "cohort_size": cohort_size,
                }
            )

    return scored
