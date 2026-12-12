"""Measured-resource regression metrics and batched LSTM inference."""
import math
import numpy as np
import torch

def score(actual, prediction):
    actual, prediction = np.asarray(actual, dtype=float), np.asarray(prediction, dtype=float)
    error = prediction-actual
    mse = float(np.mean(error**2))
    denominator = float(np.sum((actual-actual.mean())**2))
    return dict(mae=float(np.mean(np.abs(error))), mse=mse, rmse=math.sqrt(mse),
                r2=float(1-np.sum(error**2)/denominator) if denominator else None)


def predict(model, x):
    model.eval()
    with torch.no_grad():
        return np.concatenate([model(torch.from_numpy(x[i:i+512])).numpy() for i in range(0, len(x), 512)])

