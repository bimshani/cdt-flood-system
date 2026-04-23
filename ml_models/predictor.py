"""
ML Flood Prediction Module
Week 3-4 implementation:
- Offline LSTM training on simulated time-series data
- Saved model/scaler loading for runtime inference
- Rule-based fallback when model or TensorFlow is unavailable
"""

import argparse
import os
import pickle
import sys
import warnings
import numpy as np
warnings.filterwarnings("ignore")

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from data.city_config import ZONES

# ── Feature engineering ───────────────────────────────────────────────────────

FEATURES = ["water_level", "drain_fill", "rainfall_rate",
            "soil_saturation", "surface_runoff"]
SEQ_LEN   = 10      # look-back window (ticks)
THRESHOLD  = 0.55   # flood risk threshold


def build_sequences(history: list[dict], zone_id: str) -> tuple:
    """
    Convert a list of sensor snapshots into LSTM-ready (X, y) sequences.
    history: list of tick dicts from SensorSimulator.get_readings()
    """
    zone_rows = [snap["zones"][zone_id] for snap in history if zone_id in snap["zones"]]
    if len(zone_rows) < SEQ_LEN + 1:
        return np.array([]), np.array([])

    X, y = [], []
    for i in range(SEQ_LEN, len(zone_rows)):
        seq = [[row[f] for f in FEATURES] for row in zone_rows[i-SEQ_LEN:i]]
        X.append(seq)
        y.append(zone_rows[i]["flood_risk"])
    return np.array(X, dtype=np.float32), np.array(y, dtype=np.float32)


# ── LSTM model ────────────────────────────────────────────────────────────────

class LSTMFloodPredictor:
    """
    Thin wrapper around a Keras LSTM for per-zone flood-risk prediction.
    Auto-trains on synthetic data if no saved model is found.
    """

    MODEL_PATH = os.path.join(os.path.dirname(__file__), "lstm_model.keras")
    SCALER_PATH = os.path.join(os.path.dirname(__file__), "lstm_scaler.pkl")

    def __init__(self, auto_train: bool = False):
        self.model = None
        self._use_keras = False
        self._scaler_params = {}   # min/max per feature for normalisation
        self._history_buffer: dict[str, list] = {z: [] for z in ZONES}
        self._init_model(auto_train=auto_train)

    # ── Setup ──────────────────────────────────────────────────────────────

    def _init_model(self, auto_train: bool = False):
        # TensorFlow can be unstable on some Windows setups.
        # Default to safe mode unless user explicitly enables TF.
        if os.getenv("CDT_ENABLE_TF", "0") != "1":
            self._use_keras = False
            return
        try:
            import tensorflow as tf
            tf.get_logger().setLevel("ERROR")
            if self._load_saved_model():
                return
            if auto_train:
                self.train_and_save()
        except Exception:
            # Fallback: physics-based rule predictor
            self._use_keras = False

    def _build_keras_model(self):
        import tensorflow as tf
        m = tf.keras.Sequential([
            tf.keras.layers.Input(shape=(SEQ_LEN, len(FEATURES))),
            tf.keras.layers.LSTM(32, return_sequences=False),
            tf.keras.layers.Dropout(0.2),
            tf.keras.layers.Dense(16, activation="relu"),
            tf.keras.layers.Dense(1, activation="sigmoid"),
        ])
        m.compile(optimizer="adam", loss="mse", metrics=["mae"])
        return m

    def _generate_training_data(self, ticks_per_scenario: int = 180):
        """Synthesize training data across all scenarios."""
        import importlib
        sim_mod = importlib.import_module("sensors.simulator")
        SensorSimulator = sim_mod.SensorSimulator

        all_history = []
        for scenario in ["normal", "moderate", "severe", "extreme"]:
            sim = SensorSimulator(scenario=scenario, seed=42)
            for _ in range(ticks_per_scenario):
                all_history.append(sim.tick())
        return all_history

    def _load_saved_model(self) -> bool:
        """Load previously trained model + scaler if both exist."""
        try:
            import tensorflow as tf
            if not (os.path.exists(self.MODEL_PATH) and os.path.exists(self.SCALER_PATH)):
                return False
            self.model = tf.keras.models.load_model(self.MODEL_PATH)
            with open(self.SCALER_PATH, "rb") as f:
                self._scaler_params = pickle.load(f)
            self._use_keras = True
            return True
        except Exception:
            self._use_keras = False
            return False

    def train_and_save(
        self,
        ticks_per_scenario: int = 180,
        epochs: int = 20,
        batch_size: int = 32,
        validation_split: float = 0.1,
    ) -> dict:
        """
        Train LSTM and persist model files for runtime loading.
        Returns a compact metrics dict.
        """
        try:
            import tensorflow as tf
            tf.get_logger().setLevel("ERROR")
            history = self._generate_training_data(ticks_per_scenario=ticks_per_scenario)

            all_X, all_y = [], []
            for zone_id in ZONES:
                X, y = build_sequences(history, zone_id)
                if len(X):
                    all_X.append(X)
                    all_y.append(y)

            X = np.concatenate(all_X)
            y = np.concatenate(all_y)

            # Normalise features
            self._scaler_params = {
                "min": X.min(axis=(0, 1)),
                "max": X.max(axis=(0, 1)) + 1e-9,
            }
            X = (X - self._scaler_params["min"]) / (
                self._scaler_params["max"] - self._scaler_params["min"])

            self.model = self._build_keras_model()
            hist = self.model.fit(
                X,
                y,
                epochs=epochs,
                batch_size=batch_size,
                validation_split=validation_split,
                verbose=0,
            )
            self._use_keras = True

            # Save
            os.makedirs(os.path.dirname(self.MODEL_PATH), exist_ok=True)
            self.model.save(self.MODEL_PATH)
            with open(self.SCALER_PATH, "wb") as f:
                pickle.dump(self._scaler_params, f)
            return {
                "ok": True,
                "samples": int(X.shape[0]),
                "epochs": epochs,
                "train_loss": float(hist.history["loss"][-1]),
                "val_loss": float(hist.history["val_loss"][-1]),
                "model_path": self.MODEL_PATH,
            }
        except Exception as e:
            print(f"[LSTM] Training failed ({e}), using rule-based predictor.")
            self._use_keras = False
            return {"ok": False, "error": str(e)}

    # ── Inference ──────────────────────────────────────────────────────────

    def _rule_based_risk(self, zone_id: str, reading: dict) -> float:
        """Physics-informed fallback when LSTM is unavailable."""
        r = reading
        elev = ZONES[zone_id]["elevation"]
        risk = (0.4 * min(r["water_level"] / 2.0, 1.0) +
                0.25 * r["drain_fill"] +
                0.2  * r["soil_saturation"] +
                0.1  * min(r["rainfall_rate"] / 100.0, 1.0) +
                0.05 * (1 / (elev + 0.5)))
        return float(np.clip(risk, 0.0, 1.0))

    def push_reading(self, zone_id: str, reading: dict):
        """Add latest sensor reading to rolling buffer."""
        self._history_buffer[zone_id].append(reading)
        if len(self._history_buffer[zone_id]) > SEQ_LEN * 3:
            self._history_buffer[zone_id] = self._history_buffer[zone_id][-SEQ_LEN * 3:]

    def predict(self, zone_id: str, reading: dict) -> dict:
        """
        Predict flood risk for a zone.
        Returns: {"risk": float, "flooded": bool, "method": str}
        """
        self.push_reading(zone_id, reading)
        buf = self._history_buffer[zone_id]

        if self._use_keras and len(buf) >= SEQ_LEN:
            seq = np.array([[r[f] for f in FEATURES]
                            for r in buf[-SEQ_LEN:]], dtype=np.float32)
            seq = (seq - self._scaler_params["min"]) / (
                self._scaler_params["max"] - self._scaler_params["min"])
            risk = float(self.model.predict(seq[np.newaxis], verbose=0)[0][0])
            method = "LSTM"
        else:
            risk = self._rule_based_risk(zone_id, reading)
            method = "rule-based"

        # Blend with sensor's own composite risk for stability
        blended = 0.6 * risk + 0.4 * reading["flood_risk"]
        return {
            "risk":    round(blended, 4),
            "flooded": blended >= THRESHOLD,
            "level":   _risk_label(blended),
            "method":  method,
        }

    def predict_all(self, sensor_snapshot: dict) -> dict:
        """Run predict() for every zone in a sensor snapshot."""
        results = {}
        for zone_id, reading in sensor_snapshot["zones"].items():
            results[zone_id] = self.predict(zone_id, reading)
        return results


def _risk_label(risk: float) -> str:
    if risk < 0.25: return "LOW"
    if risk < 0.50: return "MODERATE"
    if risk < 0.75: return "HIGH"
    return "CRITICAL"


def _parse_args():
    parser = argparse.ArgumentParser(description="LSTM flood predictor training/inference")
    parser.add_argument("--train", action="store_true", help="Train and save LSTM model")
    parser.add_argument("--epochs", type=int, default=20)
    parser.add_argument("--ticks-per-scenario", type=int, default=180)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--scenario", default="severe", help="Scenario for quick inference test")
    parser.add_argument("--ticks", type=int, default=15, help="Ticks for quick inference test")
    return parser.parse_args()


# ── Quick test ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    args = _parse_args()
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
    from sensors.simulator import SensorSimulator
    predictor = LSTMFloodPredictor(auto_train=False)

    if args.train:
        print("Training LSTM model...")
        metrics = predictor.train_and_save(
            ticks_per_scenario=args.ticks_per_scenario,
            epochs=args.epochs,
            batch_size=args.batch_size,
        )
        if metrics.get("ok"):
            print(
                f"Training complete | samples={metrics['samples']} "
                f"| train_loss={metrics['train_loss']:.4f} "
                f"| val_loss={metrics['val_loss']:.4f}"
            )
            print(f"Saved model: {metrics['model_path']}")
        else:
            print(f"Training failed: {metrics.get('error', 'unknown error')}")
        # Recreate predictor to validate saved model can be loaded.
        predictor = LSTMFloodPredictor(auto_train=False)

    sim = SensorSimulator(scenario=args.scenario)

    for _ in range(args.ticks):
        snap = sim.tick()
        preds = predictor.predict_all(snap)
        print(f"Tick {snap['tick']:3d}  |  "
              + "  ".join(f"{z}: {p['risk']:.2f}({p['level'][:3]})"
                          for z, p in list(preds.items())[:4]))
