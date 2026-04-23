"""
CDT Engine — Central Orchestrator
Coordinates: Sensor Simulator → ML Predictor → Knowledge Graph → Action Optimizer
Holds live simulation state accessible by the dashboard.
"""

import threading
import time
import sys, os
sys.path.insert(0, os.path.dirname(__file__))

from sensors.simulator          import SensorSimulator
from ml_models.predictor        import LSTMFloodPredictor
from knowledge_graph.city_graph import CityKnowledgeGraph
from optimizer.action_engine    import ActionOptimizer
from data.city_config           import ZONES, SCENARIOS


class CDTEngine:
    """
    Singleton-style engine that runs the full CDT pipeline.
    Thread-safe: the dashboard reads `state` while the engine ticks.
    """

    TICK_INTERVAL = 2.0      # seconds between simulation ticks

    def __init__(self, scenario: str = "normal"):
        self.scenario = scenario
        self._lock    = threading.Lock()
        self._running = False
        self._thread  = None

        # Sub-systems
        self.simulator  = SensorSimulator(scenario=scenario)
        self.predictor  = LSTMFloodPredictor()
        self.kg         = CityKnowledgeGraph()
        self.optimizer  = ActionOptimizer(self.kg)

        # Live state (read by dashboard)
        self.state = self._empty_state()
        self.history: list[dict] = []     # rolling history of states
        self.MAX_HISTORY = 60

    # ── State schema ──────────────────────────────────────────────────────────

    @staticmethod
    def _empty_state() -> dict:
        return {
            "tick":              0,
            "timestamp":         "",
            "scenario":          "normal",
            "sensor_snapshot":   {},
            "flood_predictions": {},
            "impact_report":     {"flooded_zones": [], "failed_assets": [],
                                  "impacted_assets": [], "cascade_chain": [],
                                  "critical_alerts": []},
            "actions":           [],
            "action_summary":    {},
            "graph_data":        {"nodes": [], "edges": []},
            "pipeline_status":   {},
            "kpi": {
                "flooded_zone_count": 0,
                "failed_asset_count": 0,
                "critical_action_count": 0,
                "max_risk_zone": ("—", 0.0),
                "overall_risk": 0.0,
            },
        }

    # ── Tick ──────────────────────────────────────────────────────────────────

    def _tick(self):
        snap    = self.simulator.tick()
        preds   = self.predictor.predict_all(snap)
        impact  = self.kg.update_from_predictions(preds, snap)
        actions = self.optimizer.generate_actions(preds, impact, snap)
        summary = self.optimizer.summarize(actions)
        graph   = self.kg.get_graph_data()

        # KPIs
        risks = [p["risk"] for p in preds.values()]
        max_z = max(preds, key=lambda z: preds[z]["risk"]) if preds else "—"
        method_counts = {}
        for p in preds.values():
            m = p.get("method", "unknown")
            method_counts[m] = method_counts.get(m, 0) + 1

        graph_nodes = graph.get("nodes", [])
        graph_edges = graph.get("edges", [])
        graph_failed = sum(1 for n in graph_nodes if n.get("status") == "failed")
        graph_impacted = sum(1 for n in graph_nodes if n.get("status") == "impacted")

        pipeline_status = {
            "sensor_zones": len(snap.get("zones", {})),
            "prediction_methods": method_counts,
            "graph_nodes": len(graph_nodes),
            "graph_edges": len(graph_edges),
            "graph_failed_nodes": graph_failed,
            "graph_impacted_nodes": graph_impacted,
            "actions_generated": len(summary.get("actions", [])),
        }
        kpi = {
            "flooded_zone_count":   len(impact["flooded_zones"]),
            "failed_asset_count":   len(impact["failed_assets"]),
            "critical_action_count":len(summary["critical"]),
            "max_risk_zone":        (ZONES.get(max_z, {}).get("name", max_z),
                                     preds.get(max_z, {}).get("risk", 0.0)),
            "overall_risk":         round(sum(risks) / len(risks), 3) if risks else 0.0,
        }

        new_state = {
            "tick":              snap["tick"],
            "timestamp":         snap["timestamp"],
            "scenario":          self.scenario,
            "sensor_snapshot":   snap,
            "flood_predictions": preds,
            "impact_report":     impact,
            "actions":           summary["actions"],
            "action_summary":    summary,
            "graph_data":        graph,
            "pipeline_status":   pipeline_status,
            "kpi":               kpi,
        }

        with self._lock:
            self.state = new_state
            self.history.append(new_state)
            if len(self.history) > self.MAX_HISTORY:
                self.history = self.history[-self.MAX_HISTORY:]

    # ── Control ───────────────────────────────────────────────────────────────

    def _run_loop(self):
        while self._running:
            try:
                self._tick()
            except Exception as e:
                print(f"[CDTEngine] tick error: {e}")
            time.sleep(self.TICK_INTERVAL)

    def start(self):
        if self._running:
            return
        self._running = True
        self._thread  = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False

    def set_scenario(self, scenario: str):
        with self._lock:
            self.scenario = scenario
            self.simulator.set_scenario(scenario)
            self.history.clear()

    def get_state(self) -> dict:
        with self._lock:
            return dict(self.state)

    def get_history_series(self, zone_id: str, metric: str) -> list:
        """Return time-series list for plotting."""
        with self._lock:
            return [
                h["sensor_snapshot"]["zones"].get(zone_id, {}).get(metric, 0)
                for h in self.history
            ]

    def get_risk_series(self, zone_id: str) -> list:
        with self._lock:
            return [
                h["flood_predictions"].get(zone_id, {}).get("risk", 0)
                for h in self.history
            ]

    def single_tick(self):
        """Run one tick synchronously (for testing)."""
        self._tick()
        return self.state


# ── Quick test ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    engine = CDTEngine(scenario="severe")
    print("Running 5 ticks...")
    for i in range(5):
        state = engine.single_tick()
        kpi   = state["kpi"]
        print(f"Tick {state['tick']:3d} | "
              f"Flooded zones: {kpi['flooded_zone_count']} | "
              f"Failed assets: {kpi['failed_asset_count']} | "
              f"Critical actions: {kpi['critical_action_count']} | "
              f"Overall risk: {kpi['overall_risk']:.3f}")
