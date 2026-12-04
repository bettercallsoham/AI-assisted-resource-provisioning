from pathlib import Path

import joblib
import numpy as np
from tensorflow import keras


ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT / "models" / "lstm_model.keras"
SCALER_PATH = ROOT / "models" / "lstm_scaler.joblib"


class LSTMPredictor:
    def __init__(self, model_path: str | Path = MODEL_PATH, scaler_path: str | Path = SCALER_PATH):
        self.model = keras.models.load_model(model_path)
        self.scaler = joblib.load(scaler_path)
        self.window = int(self.model.input_shape[1])

    def predict(self, history: list[float]) -> float:
        values = np.asarray(history, dtype=float)
        if values.ndim != 1 or len(values) < self.window:
            raise ValueError(f"history must contain at least {self.window} request-rate values")
        return float(self.predict_many(values[-self.window:].reshape(1, self.window))[0])

    def predict_many(self, histories: np.ndarray) -> np.ndarray:
        if histories.ndim != 2 or histories.shape[1] != self.window:
            raise ValueError(f"histories must have shape (n, {self.window})")
        if not np.isfinite(histories).all() or (histories < 0).any():
            raise ValueError("histories must contain finite, non-negative request rates")
        scaled = self.scaler.transform(histories.reshape(-1, 1)).reshape(histories.shape)
        predicted_scaled = self.model.predict(scaled[..., None], verbose=0)
        predictions = self.scaler.inverse_transform(predicted_scaled).ravel()
        if not np.isfinite(predictions).all() or (predictions < 0).any():
            raise ValueError("LSTM returned an invalid request-rate prediction")
        return predictions


def predict_request_rate(history: list[float]) -> float:
    return LSTMPredictor().predict(history)
