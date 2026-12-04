import sys
import tempfile
import unittest
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from prediction.resource_predictor import FEATURE_NAMES, ResourcePredictor


class ResourceExplanationTests(unittest.TestCase):
    def test_contributions_reconstruct_the_same_scaled_model_row(self):
        rows = np.array([[1, 2, 3, 4, 5, 6], [3, 4, 5, 6, 7, 8],
                         [5, 6, 7, 8, 9, 10], [7, 8, 9, 10, 11, 12]], dtype=float)
        scaler = StandardScaler().fit(rows)
        model = RandomForestRegressor(n_estimators=5, random_state=1).fit(
            scaler.transform(rows), np.array([2, 4, 6, 8], dtype=float))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            joblib.dump(scaler, root / "rf_scaler.joblib")
            for resource in ("cpu", "memory", "network"):
                joblib.dump(model, root / f"rf_{resource}.joblib")
            predictor = ResourcePredictor(root)
            row = rows[1:2]
            result = predictor.explain("cpu", row)
            self.assertIn("TreeSHAP", result["method"])
            self.assertAlmostEqual(result["base_value"] + sum(
                feature["contribution"] for feature in result["features"]),
                result["prediction"], places=6)
            self.assertAlmostEqual(result["prediction"], predictor.predict(*row[0])["predicted_cpu"], places=6)
            self.assertEqual([feature["value"] for feature in result["features"]], row[0].tolist())
            self.assertEqual([feature["name"] for feature in result["features"]], FEATURE_NAMES)
            self.assertEqual(FEATURE_NAMES, ["predicted_request_rate", "current_request_rate",
                                            "cpu_utilization", "memory_utilization",
                                            "network_throughput", "response_latency"])


if __name__ == "__main__":
    unittest.main()
