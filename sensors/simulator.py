"""
IoT Sensor Simulator
Simulates real-time sensor readings from drainage pipes, river gauges,
rainfall meters, and infrastructure health monitors.
"""

import argparse
import json
import threading
import time
from datetime import datetime
import sys, os
import numpy as np
import pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from data.city_config import ZONES, SCENARIOS

try:
    import paho.mqtt.client as mqtt
except ImportError:  # optional dependency at runtime
    mqtt = None


class SensorSimulator:
    """
    Simulates a city-wide IoT sensor network.
    Produces realistic time-series sensor data for each zone.
    """

    def __init__(self, scenario: str = "normal", seed: int = 42):
        np.random.seed(seed)
        self.scenario = scenario
        self.scenario_cfg = SCENARIOS[scenario]
        self.t = 0                          # simulation tick (minutes)
        self.zone_states = self._init_states()
        self._lock = threading.Lock()

    # ── Initialisation ────────────────────────────────────────────────────────

    def _init_states(self) -> dict:
        states = {}
        for zone_id, cfg in ZONES.items():
            base_wl = max(0.0, 0.3 - cfg["elevation"] * 0.05 + np.random.uniform(-0.05, 0.05))
            states[zone_id] = {
                "water_level":      base_wl,          # metres
                "drain_fill":       np.random.uniform(0.1, 0.3),  # 0-1
                "rainfall_rate":    0.0,               # mm/hr
                "soil_saturation":  np.random.uniform(0.2, 0.5),  # 0-1
                "surface_runoff":   0.0,               # m³/s
                "flood_risk":       0.0,               # 0-1
                "infrastructure_health": 1.0,          # 0-1
            }
        return states

    # ── Core physics ──────────────────────────────────────────────────────────

    def _rainfall_intensity(self) -> float:
        """Return rainfall mm/hr based on scenario and time tick."""
        mm   = self.scenario_cfg["rainfall_mm"]
        hrs  = self.scenario_cfg["duration_h"]
        if mm == 0:
            return np.random.uniform(0, 1)
        # Bell-curve shaped rain event
        peak = hrs / 2.0 * 60          # peak at mid-event (minutes)
        sigma = hrs * 60 / 4.0
        intensity = mm * np.exp(-0.5 * ((self.t - peak) / sigma) ** 2)
        noise = np.random.uniform(-2, 2)
        return max(0.0, intensity + noise)

    def _update_zone(self, zone_id: str, rainfall: float):
        cfg   = ZONES[zone_id]
        state = self.zone_states[zone_id]

        drain_cap  = cfg["drain"] * (1 - state["drain_fill"] * 0.5)
        elevation  = cfg["elevation"]

        # Soil saturation increases with rain
        state["soil_saturation"] = min(1.0,
            state["soil_saturation"] + rainfall * 0.001 - 0.002)

        # Runoff increases when soil is saturated
        runoff_coeff = state["soil_saturation"] ** 2
        state["surface_runoff"] = max(0.0, rainfall * runoff_coeff * 0.01)

        # Drainage fill increases with heavy rain
        inflow = rainfall * 0.008
        outflow = drain_cap * 0.05
        state["drain_fill"] = np.clip(
            state["drain_fill"] + inflow - outflow + np.random.uniform(-0.005, 0.005),
            0.0, 1.0)

        # Water level rises based on runoff vs drainage, modulated by elevation
        elev_factor = max(0.1, 1.0 / (elevation + 0.5))
        delta_wl = (state["surface_runoff"] - drain_cap * 0.02) * elev_factor
        state["water_level"] = max(0.0,
            state["water_level"] + delta_wl + np.random.uniform(-0.002, 0.002))
        state["rainfall_rate"] = rainfall

        # Flood risk: composite score
        state["flood_risk"] = np.clip(
            0.4 * min(state["water_level"] / 2.0, 1.0) +
            0.3 * state["drain_fill"] +
            0.2 * state["soil_saturation"] +
            0.1 * min(rainfall / 100.0, 1.0),
            0.0, 1.0)

        # Infrastructure degrades when flooded
        if state["water_level"] > 1.0:
            state["infrastructure_health"] = max(0.0,
                state["infrastructure_health"] - 0.01)
        else:
            state["infrastructure_health"] = min(1.0,
                state["infrastructure_health"] + 0.002)

    # ── Public API ────────────────────────────────────────────────────────────

    def tick(self) -> dict:
        """Advance simulation by 1 minute and return sensor snapshot."""
        with self._lock:
            rainfall = self._rainfall_intensity()
            for zone_id in ZONES:
                self._update_zone(zone_id, rainfall)
            self.t += 1
            return self.get_readings()

    def get_readings(self) -> dict:
        """Return current sensor readings for all zones."""
        ts = datetime.now().isoformat()
        readings = {"timestamp": ts, "tick": self.t, "zones": {}}
        for zone_id, state in self.zone_states.items():
            readings["zones"][zone_id] = {k: round(v, 4) for k, v in state.items()}
        return readings

    def set_scenario(self, scenario: str):
        with self._lock:
            self.scenario = scenario
            self.scenario_cfg = SCENARIOS[scenario]
            self.t = 0          # reset time

    def generate_history(self, n_ticks: int = 120) -> pd.DataFrame:
        """Generate n_ticks of historical data (for ML training)."""
        rows = []
        for _ in range(n_ticks):
            snap = self.tick()
            for zone_id, metrics in snap["zones"].items():
                row = {"timestamp": snap["timestamp"], "tick": snap["tick"],
                       "zone": zone_id, **metrics}
                rows.append(row)
        return pd.DataFrame(rows)

    # ── IoT feed (MQTT) ────────────────────────────────────────────────────────

    def build_messages(self, snapshot: dict) -> list[tuple[str, str]]:
        """
        Build MQTT messages from a snapshot.
        Returns list of (topic, payload_json) tuples.
        """
        messages = [
            (
                "cdt/sensors/city/summary",
                json.dumps(
                    {
                        "timestamp": snapshot["timestamp"],
                        "tick": snapshot["tick"],
                        "scenario": self.scenario,
                        "zone_count": len(snapshot["zones"]),
                    }
                ),
            )
        ]
        for zone_id, zone_metrics in snapshot["zones"].items():
            topic = f"cdt/sensors/zones/{zone_id}"
            payload = json.dumps(
                {
                    "timestamp": snapshot["timestamp"],
                    "tick": snapshot["tick"],
                    "scenario": self.scenario,
                    "zone": zone_id,
                    **zone_metrics,
                }
            )
            messages.append((topic, payload))
        return messages

    def publish_snapshot(self, client, snapshot: dict) -> int:
        """Publish one snapshot to MQTT topics; returns count of messages sent."""
        sent = 0
        for topic, payload in self.build_messages(snapshot):
            info = client.publish(topic, payload)
            if info.rc == 0:
                sent += 1
        return sent

    def run_mqtt_feed(
        self,
        broker_host: str = "localhost",
        broker_port: int = 1883,
        interval_s: float = 1.0,
        ticks: int = 60,
    ):
        """
        Run simulator and publish readings via MQTT.
        Non-invasive: this does not alter default engine workflow.
        """
        if mqtt is None:
            raise RuntimeError(
                "paho-mqtt is not installed. Install dependencies from requirements.txt."
            )

        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1, client_id="cdt-simulator")
        client.connect(broker_host, broker_port, keepalive=60)
        client.loop_start()
        try:
            for _ in range(ticks):
                snapshot = self.tick()
                sent_count = self.publish_snapshot(client, snapshot)
                z0 = snapshot["zones"]["Zone_A"]
                print(
                    f"[MQTT] tick={snapshot['tick']:03d} "
                    f"messages={sent_count} "
                    f"Zone_A(wl={z0['water_level']:.3f}, risk={z0['flood_risk']:.3f})"
                )
                time.sleep(interval_s)
        finally:
            client.loop_stop()
            client.disconnect()


# ── Quick test ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="IoT sensor simulator for CDT flood system")
    parser.add_argument("--scenario", default="severe", choices=list(SCENARIOS.keys()))
    parser.add_argument("--ticks", type=int, default=5, help="Number of ticks to generate")
    parser.add_argument("--interval", type=float, default=0.1, help="Seconds between ticks")
    parser.add_argument(
        "--mqtt",
        action="store_true",
        help="Publish each tick to MQTT topics (cdt/sensors/...)",
    )
    parser.add_argument("--broker-host", default="localhost")
    parser.add_argument("--broker-port", type=int, default=1883)
    args = parser.parse_args()

    sim = SensorSimulator(scenario=args.scenario)

    if args.mqtt:
        sim.run_mqtt_feed(
            broker_host=args.broker_host,
            broker_port=args.broker_port,
            interval_s=args.interval,
            ticks=args.ticks,
        )
    else:
        for _ in range(args.ticks):
            data = sim.tick()
            print(
                f"Tick {data['tick']:03d}: Zone_A water_level="
                f"{data['zones']['Zone_A']['water_level']:.3f}m "
                f"flood_risk={data['zones']['Zone_A']['flood_risk']:.3f}"
            )
            time.sleep(args.interval)
