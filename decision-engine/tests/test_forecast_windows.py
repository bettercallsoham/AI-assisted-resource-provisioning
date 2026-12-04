import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from forecast_windows import aligned_windows


def points(count=20):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    return [{"timestamp": (start + timedelta(seconds=index * 5)).isoformat(), "value": float(index)}
            for index in range(count)]


class WindowTests(unittest.TestCase):
    def test_first_historical_target_uses_only_twelve_past_samples(self):
        windows = aligned_windows(points(13))
        self.assertEqual(windows[0]["target_timestamp"], points(13)[12]["timestamp"])
        self.assertEqual(windows[0]["history"], list(map(float, range(12))))
        self.assertEqual(windows[0]["actual"], 12)
        self.assertEqual(windows[-1]["target_timestamp"], "2026-01-01T00:01:05+00:00")
        self.assertIsNone(windows[-1]["actual"])

    def test_gap_blocks_predictions_until_twelve_new_inputs_exist(self):
        series = points(20)
        series.pop(5)
        windows = aligned_windows(series)
        self.assertEqual(windows[0]["target_timestamp"], "2026-01-01T00:01:30+00:00")

    def test_nonfinite_negative_or_out_of_order_samples_are_rejected(self):
        for bad in (float("nan"), float("inf"), -1):
            series = points(13)
            series[3]["value"] = bad
            with self.assertRaises(ValueError):
                aligned_windows(series)
        series = points(13)
        series[3]["timestamp"] = series[2]["timestamp"]
        with self.assertRaises(ValueError):
            aligned_windows(series)


if __name__ == "__main__":
    unittest.main()
