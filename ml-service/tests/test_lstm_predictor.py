import sys
import unittest
from pathlib import Path

import numpy as np
from sklearn.preprocessing import MinMaxScaler

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from prediction.lstm_predictor import LSTMPredictor


class ConstantScaledModel:
    input_shape = (None, 12, 1)

    def predict(self, values, verbose=0):
        assert values.shape[1:] == (12, 1)
        return np.full((len(values), 1), 0.25)


class LSTMScalingTests(unittest.TestCase):
    def test_batch_and_single_prediction_inverse_transform_to_request_rate(self):
        predictor = LSTMPredictor.__new__(LSTMPredictor)
        predictor.model = ConstantScaledModel()
        predictor.scaler = MinMaxScaler().fit(np.array([[10.0], [50.0]]))
        predictor.window = 12
        history = np.arange(12, dtype=float) + 10
        self.assertEqual(predictor.predict(history.tolist()), 20.0)
        self.assertEqual(predictor.predict_many(np.stack([history, history + 1])).tolist(), [20.0, 20.0])
        with self.assertRaises(ValueError):
            predictor.predict_many(np.full((1, 12), np.nan))


if __name__ == "__main__":
    unittest.main()
