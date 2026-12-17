"""STI-503: Walk-forward forecast backtesting with minimum history guard (no future leakage)."""

from __future__ import annotations

from typing import Any

MODEL_VERSION = "moving_avg_v1"


def backtest_moving_average(
    values: list[float],
    *,
    min_history: int = 7,
    horizon: int = 1,
    window_size: int = 3,
) -> dict[str, Any]:
    """Run walk-forward moving-average backtest; returns insufficient_history if below threshold."""
    if len(values) < min_history + horizon:
        return {
            "status": "insufficient_history",
            "model_version": MODEL_VERSION,
            "horizon": horizon,
            "history_count": len(values),
            "min_history_required": min_history + horizon,
            "mae": None,
        }

    errors: list[float] = []
    for t in range(min_history, len(values) - horizon + 1):
        # Only use past observations up to index t - 1 (no future data)
        history_slice = values[max(0, t - window_size) : t]
        pred = sum(history_slice) / len(history_slice)
        actual = values[t + horizon - 1]
        errors.append(abs(actual - pred))

    mae = round(sum(errors) / len(errors), 4)
    return {
        "status": "evaluated",
        "model_version": MODEL_VERSION,
        "horizon": horizon,
        "history_count": len(values),
        "evaluated_points": len(errors),
        "mae": mae,
    }
