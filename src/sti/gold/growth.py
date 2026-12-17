"""STI-207: Growth score (velocity, acceleration, consistency) and versioned lifecycle classification."""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from src.sti.gold.scoring import compute_percentile_scores

_SCORE_QUANT = Decimal("0.0001")
_GROWTH_WEIGHTS = {"velocity": 0.40, "acceleration": 0.35, "consistency": 0.25}


@dataclass(frozen=True)
class LifecycleThresholds:
    threshold_version: str = "1.0.0"
    epsilon: float = 1.0
    rolling_windows: int = 7
    persistence_windows: int = 2
    growing_min_velocity: float = 0.15
    declining_max_velocity: float = -0.10
    evergreen_min_windows: int = 5


def _extract_x(snap: dict[str, Any]) -> float | None:
    if snap.get("content_count") is not None:
        return float(snap["content_count"])
    if snap.get("observation_count") is not None:
        return float(snap["observation_count"])
    return None


def _classify_lifecycle(
    velocities: list[float | None],
    contiguous_count: int,
    thresholds: LifecycleThresholds,
) -> str | None:
    if contiguous_count < 2:
        return "EMERGING" if contiguous_count == 1 else None
    recent = [v for v in velocities[-thresholds.persistence_windows :] if v is not None]
    if len(recent) < thresholds.persistence_windows:
        return "EMERGING"
    if all(v >= thresholds.growing_min_velocity for v in recent):
        return "GROWING"
    if all(v <= thresholds.declining_max_velocity for v in recent):
        return "DECLINING"
    if contiguous_count >= thresholds.evergreen_min_windows:
        return "EVERGREEN"
    return "PEAK"


def score_growth_and_lifecycle(
    snapshots: list[dict[str, Any]],
    *,
    thresholds: LifecycleThresholds = LifecycleThresholds(),
    formula_version: str = "1.0.0",
) -> list[dict[str, Any]]:
    """Compute growth_score and lifecycle_stage on contiguous series, merging into score_components."""
    scored = [dict(s) for s in snapshots]
    series: dict[tuple[str, str, str, str, float], list[int]] = defaultdict(list)
    for idx, snap in enumerate(scored):
        dur = (snap["window_end"] - snap["window_start"]).total_seconds()
        key = (
            snap["trend_id"],
            snap["source_id"],
            snap["platform"],
            snap["market_scope"],
            dur,
        )
        series[key].append(idx)

    raw_metrics: dict[int, dict[str, Any]] = {}
    cohort_indices: dict[tuple[str, str, str, float], list[int]] = defaultdict(list)

    for (_, _, platform, market_scope, dur), indices in series.items():
        indices.sort(key=lambda i: scored[i]["window_end"])
        velocities: list[float | None] = []
        contiguous_run = 0

        for pos, idx in enumerate(indices):
            snap = scored[idx]
            x_curr = _extract_x(snap)
            if snap.get("is_truncated") or x_curr is None:
                velocities.append(None)
                contiguous_run = 0
                raw_metrics[idx] = {
                    "status": "UNAVAILABLE",
                    "reason": "TRUNCATED_OR_MISSING",
                }
                continue

            if pos == 0:
                contiguous_run = 1
                velocities.append(None)
                raw_metrics[idx] = {
                    "status": "UNAVAILABLE",
                    "reason": "INSUFFICIENT_HISTORY",
                    "stage": "EMERGING",
                }
                continue

            prev = scored[indices[pos - 1]]
            x_prev = _extract_x(prev)
            is_contiguous = (
                not prev.get("is_truncated")
                and x_prev is not None
                and snap["window_start"] == prev["window_end"]
            )
            if not is_contiguous:
                contiguous_run = 1
                velocities.append(None)
                raw_metrics[idx] = {
                    "status": "UNAVAILABLE",
                    "reason": "GAP_OR_TRUNCATED_PREV",
                    "stage": "EMERGING",
                }
                continue

            contiguous_run += 1
            vel = (x_curr - x_prev) / max(x_prev, thresholds.epsilon)
            velocities.append(vel)
            stage = _classify_lifecycle(velocities, contiguous_run, thresholds)

            prev_vel = velocities[pos - 1]
            if contiguous_run < 3 or prev_vel is None:
                raw_metrics[idx] = {
                    "status": "UNAVAILABLE",
                    "reason": "INSUFFICIENT_HISTORY",
                    "stage": stage,
                }
                continue

            acc = vel - prev_vel
            window_vels = [
                v
                for v in velocities[
                    max(0, pos - thresholds.rolling_windows + 1) : pos + 1
                ]
                if v is not None
            ]
            consistency = (
                sum(1 for v in window_vels if v > 0) / len(window_vels)
                if window_vels
                else 0.0
            )

            raw_metrics[idx] = {
                "status": "AVAILABLE",
                "velocity": vel,
                "acceleration": acc,
                "consistency": consistency,
                "stage": stage,
            }
            cohort_indices[(platform, market_scope, snap["source_type"], dur)].append(
                idx
            )

    for c_indices in cohort_indices.values():
        v_norm = compute_percentile_scores(
            [raw_metrics[i]["velocity"] for i in c_indices], higher_is_better=True
        )
        a_norm = compute_percentile_scores(
            [raw_metrics[i]["acceleration"] for i in c_indices], higher_is_better=True
        )
        c_norm = compute_percentile_scores(
            [raw_metrics[i]["consistency"] for i in c_indices], higher_is_better=True
        )
        for pos, idx in enumerate(c_indices):
            raw_metrics[idx]["v_norm"] = v_norm[pos]
            raw_metrics[idx]["a_norm"] = a_norm[pos]
            raw_metrics[idx]["c_norm"] = c_norm[pos]

    for idx, snap in enumerate(scored):
        info = raw_metrics.get(idx, {"status": "UNAVAILABLE", "reason": "UNPROCESSED"})
        existing_comp = (
            json.loads(snap["score_components"]) if snap.get("score_components") else {}
        )
        if info["status"] == "AVAILABLE":
            g_raw = (
                _GROWTH_WEIGHTS["velocity"] * info["v_norm"]
                + _GROWTH_WEIGHTS["acceleration"] * info["a_norm"]
                + _GROWTH_WEIGHTS["consistency"] * info["c_norm"]
            )
            snap["growth_score"] = Decimal(str(g_raw)).quantize(
                _SCORE_QUANT, rounding=ROUND_HALF_UP
            )
        else:
            snap["growth_score"] = None

        snap["lifecycle_stage"] = info.get("stage")
        existing_comp.update(
            {
                "growth_formula_version": formula_version,
                "lifecycle_threshold_version": thresholds.threshold_version,
                "growth_status": info["status"],
                "growth_reason": info.get("reason"),
            }
        )
        snap["score_components"] = json.dumps(existing_comp)

    return scored
