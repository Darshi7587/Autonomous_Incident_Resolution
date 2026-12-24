import numpy as np
from collections import deque
from typing import Dict, Any


class ChangePointAndTrendAnalyzer:
    """
    CUSUM Change-Point Detector, Linear Trend Forecaster, and Distribution Drift Monitor
    for continuous time-series infrastructure metrics.
    """
    def __init__(self, window_size: int = 40, cusum_threshold: float = 5.0):
        self.window_size = window_size
        self.cusum_threshold = cusum_threshold
        self.series: Dict[str, deque] = {}
        self.cusum_pos: Dict[str, float] = {}
        self.cusum_neg: Dict[str, float] = {}

    def evaluate(self, metric_key: str, value: float) -> Dict[str, Any]:
        if metric_key not in self.series:
            self.series[metric_key] = deque(maxlen=self.window_size)
            self.cusum_pos[metric_key] = 0.0
            self.cusum_neg[metric_key] = 0.0

        buf = self.series[metric_key]
        buf.append(float(value))

        if len(buf) < 12:
            return {
                "metric_key": metric_key,
                "change_point_detected": False,
                "trend_slope": 0.0,
                "drift_detected": False,
                "forecast_next": float(value)
            }

        arr = np.array(buf, dtype=float)
        ref = arr[:-1]
        ref_mean = float(np.mean(ref))
        ref_std = max(float(np.std(ref)), 1.0)

        # 1. Two-sided CUSUM shift detection
        z = (float(value) - ref_mean) / ref_std
        slack = 0.5
        s_pos = max(0.0, self.cusum_pos[metric_key] + z - slack)
        s_neg = max(0.0, self.cusum_neg[metric_key] - z - slack)
        self.cusum_pos[metric_key] = s_pos
        self.cusum_neg[metric_key] = s_neg

        change_point = bool(s_pos > self.cusum_threshold or s_neg > self.cusum_threshold)
        if change_point:
            # Reset accumulators after triggering shift event
            self.cusum_pos[metric_key] = 0.0
            self.cusum_neg[metric_key] = 0.0

        # 2. Rolling linear regression trend & 1-step forecast
        x = np.arange(len(arr), dtype=float)
        slope, intercept = np.polyfit(x, arr, 1)
        forecast_next = float(slope * len(arr) + intercept)

        # 3. Split-window mean drift monitor (first half vs second half)
        mid = len(arr) // 2
        first_half, second_half = arr[:mid], arr[mid:]
        half_std = max(float(np.std(first_half)), 1.0)
        drift_score = abs(float(np.mean(second_half)) - float(np.mean(first_half))) / half_std
        drift_detected = bool(drift_score > 2.0)

        return {
            "metric_key": metric_key,
            "change_point_detected": change_point,
            "cusum_pos": round(s_pos, 3),
            "cusum_neg": round(s_neg, 3),
            "trend_slope": round(float(slope), 4),
            "forecast_next": round(max(0.0, forecast_next), 2),
            "drift_score": round(drift_score, 3),
            "drift_detected": drift_detected
        }
