import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1]))

from integration import IntegrationError, request_rate_history, run_ml_pipeline
from forecast_windows import aligned_windows


class ForecastTimingTests(unittest.TestCase):
    def test_history_uses_up_to_forty_ordered_fresh_samples(self):
        values = [[5 * index, str(index)] for index in range(40)]
        with patch("integration.time.time", return_value=200), \
             patch("integration._get_json", return_value={"data": {"result": [{"values": values}]}}), \
             patch("integration._query", return_value=196):
            result = request_rate_history()
        self.assertEqual(len(result), 40)
        self.assertEqual(result[-1]["timestamp"], "1970-01-01T00:03:15+00:00")
        self.assertEqual(result[-1]["value"], 39)

    def test_gapped_or_stale_history_is_rejected(self):
        values = [[5 * index, str(index)] for index in range(40)]
        values[4][0] += 1
        with patch("integration.time.time", return_value=200), \
             patch("integration._get_json", return_value={"data": {"result": [{"values": values}]}}), \
             patch("integration._query", return_value=196):
            with self.assertRaisesRegex(IntegrationError, "off the five-second grid"):
                request_rate_history()
        values[4][0] -= 1
        with patch("integration.time.time", return_value=200), \
             patch("integration._get_json", return_value={"data": {"result": [{"values": values}]}}), \
             patch("integration._query", return_value=180):
            with self.assertRaisesRegex(IntegrationError, "stale"):
                request_rate_history()

    def test_windows_start_at_first_valid_target_and_never_include_it_as_input(self):
        history = [{"timestamp": f"2026-01-01T00:{index // 12:02d}:{index % 12 * 5:02d}+00:00", "value": float(index)}
                   for index in range(16)]
        windows = aligned_windows(history)
        self.assertEqual(windows[0]["target_timestamp"], history[12]["timestamp"])
        self.assertEqual(windows[0]["history"], [float(index) for index in range(12)])
        self.assertEqual(windows[0]["actual"], 12)
        self.assertEqual(windows[-1]["target_timestamp"], "2026-01-01T00:01:20+00:00")
        self.assertEqual(windows[-1]["actual"], None)
        later = [{"timestamp": f"2026-01-01T00:{index // 12:02d}:{index % 12 * 5:02d}+00:00", "value": float(index)}
                 for index in range(20)]
        later.pop(5)
        self.assertEqual(aligned_windows(later)[0]["target_timestamp"], "2026-01-01T00:01:30+00:00")

    def test_forecast_target_is_five_seconds_after_last_input(self):
        history = [{"timestamp": f"2026-01-01T00:00:{index * 5:02d}+00:00", "value": float(index)}
                   for index in range(12)]
        metrics = {"request_rate": 11, "cpu": 2, "memory": 3, "network": 4,
                   "latency": 5, "timestamp": history[-1]["timestamp"]}
        calls = []

        def ml(path, body):
            calls.append((path, body))
            if path == "/predict/workload/batch":
                return {"predicted_request_rates": [12], "model": "lstm"}
            return {"predicted_cpu": 1, "predicted_memory": 1, "predicted_network": 1}

        with patch("integration.request_rate_history", return_value=history), \
             patch("integration.current_metrics", return_value=metrics) as current, \
             patch("integration.post_ml", side_effect=ml), \
             patch("integration.time.time", return_value=1767225656):
            result = run_ml_pipeline()
        current.assert_called_once_with(history[-1])
        self.assertEqual(result["current_metrics"]["timestamp"], result["predicted_workload"]["origin_timestamp"])
        self.assertEqual(result["predicted_workload"]["target_timestamp"], "2026-01-01T00:01:00+00:00")
        self.assertEqual(calls[0][1]["histories"], [[float(index) for index in range(12)]])
        self.assertEqual(result["request_history"], history)

    def test_lstm_is_always_used_for_workload_forecast(self):
        history = [{"timestamp": f"2026-01-01T00:00:{index * 5:02d}+00:00", "value": float(index)}
                   for index in range(12)]
        metrics = {"request_rate": 19.5, "cpu": 70, "memory": 65, "network": 300000,
                   "latency": 120, "timestamp": history[-1]["timestamp"]}
        with patch("integration.request_rate_history", return_value=history), \
             patch("integration.current_metrics", return_value=metrics), \
             patch("integration.post_ml", side_effect=lambda path, body: {"predicted_request_rates": [20], "model": "lstm"}
                   if path == "/predict/workload/batch" else {"predicted_cpu": 70, "predicted_memory": 65,
                                                                "predicted_network": 300000}) as ml, \
             patch("integration.time.time", return_value=1767225656):
            forecast = run_ml_pipeline()["predicted_workload"]
        self.assertEqual(forecast["target_timestamp"], "2026-01-01T00:01:00+00:00")
        self.assertEqual(forecast["predicted_request_rate"], 20)
        self.assertEqual(forecast["model"], "lstm")
        self.assertEqual(ml.call_args_list[0].args[0], "/predict/workload/batch")

    def test_latest_gap_keeps_historical_predictions_but_no_future(self):
        history = [{"timestamp": f"1970-01-01T00:{index // 12:02d}:{index % 12 * 5:02d}+00:00", "value": float(index)}
                   for index in range(13)]
        history.append({"timestamp": "1970-01-01T00:01:15+00:00", "value": 15.0})
        with patch("integration.request_rate_history", return_value=history), \
             patch("integration.current_metrics", return_value=None), \
             patch("integration.post_ml", return_value={"predicted_request_rates": [12.5]}), \
             patch("integration.time.time", return_value=76):
            result = run_ml_pipeline()
        self.assertIsNone(result["predicted_workload"])
        self.assertEqual(result["historical_predictions"][0]["timestamp"], history[12]["timestamp"])
        self.assertIn("future forecast unavailable", result["errors"][0])


if __name__ == "__main__":
    unittest.main()
