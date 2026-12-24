import os
import joblib
import numpy as np
import logging
from datetime import datetime, timezone
from typing import Dict, Any, List
from sklearn.ensemble import IsolationForest

logger = logging.getLogger("nexus.detection.isolation_forest")


class MultivariateAnomalyDetector:
    """
    Unsupervised Multivariate Anomaly Detector using Scikit-Learn's Isolation Forest
    with model persistence, versioning, feature deviation attribution, and drift retraining.
    """
    def __init__(
        self,
        contamination: float = 0.05,
        n_estimators: int = 100,
        model_dir: str = "./data/models"
    ):
        self.contamination = contamination
        self.n_estimators = n_estimators
        self.model_dir = model_dir
        self.model_version = "v1"
        self.model = IsolationForest(
            contamination=self.contamination,
            n_estimators=self.n_estimators,
            random_state=42
        )
        self.feature_names = [
            "cpu_util", "memory_util", "disk_util",
            "net_rate_kb", "req_rate_rps", "error_rate_pct", "latency_ms"
        ]
        self.is_fitted = False
        self._training_buffer: List[List[float]] = []
        self._feature_means = None
        self._feature_stds = None
        self.last_trained_at = None

        # Attempt to restore previously persisted model
        self.load_model()

    def _model_path(self) -> str:
        os.makedirs(self.model_dir, exist_ok=True)
        return os.path.join(self.model_dir, f"isolation_forest_{self.model_version}.joblib")

    def save_model(self) -> str:
        path = self._model_path()
        joblib.dump({
            "version": self.model_version,
            "model": self.model,
            "feature_means": self._feature_means,
            "feature_stds": self._feature_stds,
            "trained_at": self.last_trained_at,
            "sample_count": len(self._training_buffer)
        }, path)
        logger.info(f"Persisted Isolation Forest model ({self.model_version}) to {path}")
        return path

    def load_model(self) -> bool:
        path = self._model_path()
        if not os.path.exists(path):
            return False
        try:
            bundle = joblib.load(path)
            self.model = bundle["model"]
            self._feature_means = bundle.get("feature_means")
            self._feature_stds = bundle.get("feature_stds")
            self.last_trained_at = bundle.get("trained_at")
            self.is_fitted = True
            logger.info(f"Loaded persisted Isolation Forest model ({bundle.get('version')}) from {path}")
            return True
        except Exception as e:
            logger.warning(f"Failed loading persisted Isolation Forest model: {e}")
            return False

    def fit_baseline(self, historical_vectors: np.ndarray) -> bool:
        if len(historical_vectors) < 20:
            return False
        try:
            self.model.fit(historical_vectors)
            self._feature_means = np.mean(historical_vectors, axis=0)
            self._feature_stds = np.maximum(np.std(historical_vectors, axis=0), 1e-3)
            self.is_fitted = True
            self.last_trained_at = datetime.now(timezone.utc).isoformat()
            self.save_model()
            logger.info(f"Isolation Forest baseline fitted on {len(historical_vectors)} samples.")
            return True
        except Exception as e:
            logger.error(f"Error fitting Isolation Forest: {e}")
            return False

    def ingest_sample(self, vector: List[float]):
        self._training_buffer.append(vector)
        if len(self._training_buffer) >= 30 and not self.is_fitted:
            self.fit_baseline(np.array(self._training_buffer))

    def score_vector(self, vector: List[float]) -> Dict[str, Any]:
        """
        Score a real-time 7-D observation vector.
        Returns raw decision score, normalized anomaly index (NOT a calibrated probability),
        and ranked contributing features.
        """
        arr = np.array([vector], dtype=float)
        if not self.is_fitted:
            self.ingest_sample(vector)
            return {
                "is_anomalous": False,
                "anomaly_score": 0.0,
                "model_status": "WARMING_UP",
                "model_version": self.model_version,
                "samples_collected": len(self._training_buffer)
            }

        try:
            prediction = self.model.predict(arr)[0]
            raw_score = float(self.model.decision_function(arr)[0])
            anomaly_index = float(np.clip(0.5 - (raw_score * 2.0), 0.0, 1.0))
            is_anomaly = bool(prediction == -1 or raw_score < 0.0)

            contributions = []
            if self._feature_means is not None and self._feature_stds is not None:
                z_devs = np.abs((arr[0] - self._feature_means) / self._feature_stds)
                for fname, val, z in sorted(zip(self.feature_names, vector, z_devs), key=lambda x: x[2], reverse=True):
                    contributions.append({"feature": fname, "value": round(float(val), 2), "z_deviation": round(float(z), 2)})

            return {
                "is_anomalous": is_anomaly,
                "anomaly_score": round(anomaly_index, 3),
                "raw_decision_score": round(raw_score, 4),
                "model_status": "ONLINE",
                "model_version": self.model_version,
                "features": dict(zip(self.feature_names, vector)),
                "top_contributing_features": contributions[:3]
            }
        except Exception as e:
            logger.error(f"Error evaluating Isolation Forest prediction: {e}")
            return {"is_anomalous": False, "anomaly_score": 0.0, "error": str(e)}
