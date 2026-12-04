"""Construct causal, timestamp-aligned windows for one-step LSTM inference."""

import math
from datetime import datetime, timedelta


def aligned_windows(points: list[dict], window: int = 12, step_seconds: int = 5):
    """Return (target time, inputs, observed target or None) in chronological order.

    Each historical target uses only the `window` observations before it. The
    final entry targets one step beyond the latest observed point. Gaps break
    eligibility; no missing observation is imputed.
    """
    if window < 1 or step_seconds < 1:
        raise ValueError("window and step must be positive")
    parsed = []
    for point in points:
        instant = datetime.fromisoformat(point["timestamp"].replace("Z", "+00:00"))
        value = float(point["value"])
        if not math.isfinite(value) or value < 0 or (parsed and instant <= parsed[-1][0]):
            raise ValueError("observations must be ordered, finite, and non-negative")
        parsed.append((instant, value))
    result = []
    for target_index in range(window, len(parsed) + 1):
        inputs = parsed[target_index - window:target_index]
        if any((right[0] - left[0]).total_seconds() != step_seconds
               for left, right in zip(inputs, inputs[1:])):
            continue
        target = (parsed[target_index][0] if target_index < len(parsed)
                  else inputs[-1][0] + timedelta(seconds=step_seconds))
        if (target - inputs[-1][0]).total_seconds() != step_seconds:
            continue
        result.append({"origin_timestamp": inputs[-1][0].isoformat(),
                       "target_timestamp": target.isoformat(),
                       "history": [value for _, value in inputs],
                       "actual": parsed[target_index][1] if target_index < len(parsed) else None,
                       "baseline": sum(value for _, value in inputs) / window})
    return result
