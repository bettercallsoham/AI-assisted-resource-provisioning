"""Past-only resource forecasting and explicit, unit-consistent capacity math."""
import numpy as np
import torch
from torch import nn

RESOURCES = ["cpu_mhz", "memory_kb", "network_kb_s"]
WINDOW = 12
HORIZONS = [1, 3, 6]
FEATURES = [*RESOURCES, "hour_sin", "hour_cos", "week_sin", "week_cos"]


class ResourceLSTM(nn.Module):
    def __init__(self, hidden=32):
        super().__init__()
        self.lstm = nn.LSTM(len(FEATURES), hidden, batch_first=True)
        self.output = nn.Linear(hidden, len(RESOURCES)*len(HORIZONS))

    def forward(self, x):
        sequence, _ = self.lstm(x)
        # Residual forecasts make persistence the initial reference, without
        # copying any target: last resource values are strictly historical.
        return x[:, -1, :3].repeat(1, len(HORIZONS)) + self.output(sequence[:, -1])


def features(values, timestamps):
    timestamps = np.asarray(timestamps)
    daily = timestamps % 86400 / 86400 * 2*np.pi
    weekly = timestamps % (7*86400) / (7*86400) * 2*np.pi
    return np.column_stack([values, np.sin(daily), np.cos(daily), np.sin(weekly), np.cos(weekly)])


def rf_features(windows):
    resources = windows[:, :, :3]
    return np.column_stack([resources[:, -1], resources[:, -2], resources[:, -3],
                            resources.mean(axis=1), resources.std(axis=1),
                            resources[:, -1]-resources[:, -2],
                            resources[:, -1]-resources[:, -4], windows[:, -1, 3:]])


RF_FEATURES = [f"{stat}_{r}" for stat in ["last", "lag2", "lag3", "mean12", "std12", "change1", "change3"]
               for r in RESOURCES] + ["hour_sin", "hour_cos", "week_sin", "week_cos"]


from .planning import capacity_decision
