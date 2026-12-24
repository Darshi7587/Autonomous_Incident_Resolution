import numpy as np
import logging
from typing import Dict, Any
from collections import deque

logger = logging.getLogger("nexus.detection.baseline")


class DynamicBaselineEstimator:
    """
    Contamination-resistant statistical baseline estimator for streaming time-series metrics.
    Applies Median Absolute Deviation (MAD) and Interquartile Range (IQR) on healthy
    historical windows without polluting the baseline with active anomaly spikes.
    """
    def __init__(self, window_size: int = 60, k_factor: float = 2.5):
        self.window_size = window_size
        self.k_factor = k_factor
        self.history: Dict[str, deque] = {}

    def update_and_evaluate(self, metric_key: str, value: float, allow_update: bool = True) -> Dict[str, Any]:
        """
        Evaluate a metric observation against its existing dynamic baseline.
        Only records the observation into the baseline window if it is within normal bounds
        (preventing sustained failures from contaminating the learned baseline).
        """
        if metric_key not in self.history:
            self.history[metric_key] = deque(maxlen=self.window_size)

        buffer = self.history[metric_key]

        # Warm-up window before flagging anomalies
        if len(buffer) < 10:
            if allow_update:
                buffer.append(float(value))
            return {
                "metric_key": metric_key,
                "current_value": value,
                "is_anomalous": False,
                "reason": "BASELINE_WARMUP",
                "sample_count": len(buffer),
                "z_score": 0.0,
                "median": round(float(np.median(buffer)), 2) if buffer else value,
                "upper_bound": None,
                "lower_bound": None
            }

        arr = np.array(buffer, dtype=float)
        median = float(np.median(arr))
        q25, q75 = np.percentile(arr, [25, 75])
        iqr = float(q75 - q25)
        mean = float(np.mean(arr))
        std = float(np.std(arr))

        # Adaptive IQR floor avoids division/zero-spread sensitivity on flat metrics (e.g. 0% errors)
        effective_iqr = max(iqr, 0.12 * (abs(median) if median != 0 else 1.0), 1.0)
        upper_bound = median + (self.k_factor * effective_iqr)
        lower_bound = max(0.0, median - (self.k_factor * effective_iqr))

        mad = float(np.median(np.abs(arr - median)))
        if mad > 1e-6:
            modified_z_score = float(0.6745 * (value - median) / mad)
        elif std > 1e-6:
            modified_z_score = float((value - mean) / std)
        else:
            modified_z_score = float((value - median) / effective_iqr)

        is_anomalous = bool(
            (value > upper_bound) or
            (value < lower_bound) or
            (abs(modified_z_score) > self.k_factor * 1.5 and abs(value - median) > effective_iqr)
        )

        # Contamination guard: only fold healthy samples back into the baseline
        if allow_update and not is_anomalous:
            buffer.append(float(value))

        severity = "INFO"
        if is_anomalous:
            if abs(modified_z_score) > self.k_factor * 2.5 or value > upper_bound * 1.35:
                severity = "CRITICAL"
            elif value > upper_bound * 1.15:
                severity = "HIGH"
            else:
                severity = "WARNING"

        return {
            "metric_key": metric_key,
            "current_value": round(float(value), 2),
            "is_anomalous": is_anomalous,
            "severity": severity,
            "median": round(median, 2),
            "mean": round(mean, 2),
            "std": round(std, 2),
            "iqr": round(effective_iqr, 2),
            "upper_bound": round(upper_bound, 2),
            "lower_bound": round(lower_bound, 2),
            "z_score": round(modified_z_score, 2),
            "sample_count": len(buffer)
        }
