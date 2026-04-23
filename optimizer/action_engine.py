"""
Action Recommendation & Optimization Engine
Generates prioritized emergency response actions based on:
  - Flood predictions (risk scores per zone)
  - Cascading failure impact (from knowledge graph)
  - Available emergency resources (vehicles, depots)
  - Safe routing (from knowledge graph)
"""

import os
import sys
from dataclasses import dataclass, field
from typing import Optional

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from data.city_config import ZONES, INFRASTRUCTURE, VEHICLES


@dataclass
class Action:
    action_id: str
    action_type: str  # CLOSE_ROAD | REROUTE | DEPLOY_TEAM | ALERT | EVACUATE
    priority: int  # 1 (highest) – 5 (lowest)
    zone: str
    asset: Optional[str]
    description: str
    rationale: str
    route: list = field(default_factory=list)
    vehicle: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "id": self.action_id,
            "type": self.action_type,
            "priority": self.priority,
            "zone": self.zone,
            "asset": self.asset,
            "description": self.description,
            "rationale": self.rationale,
            "route": self.route,
            "vehicle": self.vehicle,
        }


class ActionOptimizer:
    """
    Rule-based + graph-informed optimizer.
    Produces a ranked list of actions for the emergency dashboard.
    """

    def __init__(self, knowledge_graph):
        self.kg = knowledge_graph
        self._counter = 0

    def _new_id(self) -> str:
        self._counter += 1
        return f"ACT-{self._counter:04d}"

    def generate_actions(
        self, flood_predictions: dict, impact_report: dict, sensor_snapshot: dict
    ) -> list[Action]:
        """Main entry point. Returns sorted list of Action objects."""
        self._counter = 0
        actions: list[Action] = []

        actions += self._road_closures(sensor_snapshot)
        actions += self._hospital_access(flood_predictions)
        actions += self._deploy_teams(flood_predictions)
        actions += self._evacuation_advisories(flood_predictions, sensor_snapshot)
        actions += self._infrastructure_alerts(impact_report)

        actions = self._deduplicate_actions(actions)
        actions.sort(
            key=lambda a: (
                a.priority,
                -self._zone_risk(a.zone, flood_predictions),
                a.zone,
            )
        )
        return actions

    def _road_closures(self, sensor_snapshot: dict) -> list[Action]:
        acts = []
        for asset_id, status in self.kg.road_statuses.items():
            if status != "flooded":
                continue
            cfg = INFRASTRUCTURE.get(asset_id, {})
            zone = cfg.get("zone", "Unknown")
            wl = sensor_snapshot["zones"].get(zone, {}).get("water_level", 0)
            acts.append(
                Action(
                    action_id=self._new_id(),
                    action_type="CLOSE_ROAD",
                    priority=1 if cfg.get("critical") else 2,
                    zone=zone,
                    asset=asset_id,
                    description=f"Close {asset_id} - water depth {wl:.2f}m",
                    rationale=(
                        f"{asset_id} is impassable (depth {wl:.2f}m > 0.8m threshold). "
                        "Closing prevents casualties."
                    ),
                )
            )
        return acts

    def _hospital_access(self, flood_predictions: dict) -> list[Action]:
        acts = []
        access = self.kg.get_hospital_access(flood_predictions)

        for depot_id, hospital_routes in access.items():
            for hosp_id, route_info in hospital_routes.items():
                hosp_zone = INFRASTRUCTURE[hosp_id]["zone"]
                if route_info["blocked"]:
                    acts.append(
                        Action(
                            action_id=self._new_id(),
                            action_type="ALERT",
                            priority=1,
                            zone=hosp_zone,
                            asset=hosp_id,
                            description=f"{hosp_id} is CUT OFF from {depot_id}",
                            rationale=(
                                "All routes are flooded or blocked. "
                                "Request air/boat support immediately."
                            ),
                            route=[],
                        )
                    )
                elif route_info["cost"] > 30:
                    acts.append(
                        Action(
                            action_id=self._new_id(),
                            action_type="REROUTE",
                            priority=2,
                            zone=hosp_zone,
                            asset=hosp_id,
                            description=(
                                f"Reroute {depot_id}->{hosp_id} via "
                                f"{' -> '.join(route_info['path'])}"
                            ),
                            rationale=(
                                "Standard route compromised. "
                                f"Safe path found (cost={route_info['cost']})."
                            ),
                            route=route_info["path"],
                        )
                    )
        return acts

    def _deploy_teams(self, flood_predictions: dict) -> list[Action]:
        acts = []
        sorted_zones = sorted(
            flood_predictions.items(), key=lambda x: x[1]["risk"], reverse=True
        )
        available_vehicles = [v for v, cfg in VEHICLES.items() if cfg["available"]]
        used_vehicles: set[str] = set()

        for zone_id, pred in sorted_zones:
            if not pred["flooded"]:
                continue
            risk = pred["risk"]
            zone_name = ZONES[zone_id]["name"]
            pop = ZONES[zone_id]["population"]

            vehicle, route = self._select_best_vehicle_route(
                zone_id=zone_id,
                available_vehicles=available_vehicles,
                used_vehicles=used_vehicles,
            )
            if vehicle:
                used_vehicles.add(vehicle)

            weighted_need = risk * (1.0 + min(pop / 25000, 1.0))
            if weighted_need >= 1.4:
                prio = 1
            elif weighted_need >= 1.0:
                prio = 2
            else:
                prio = 3

            route_note = (
                "Route clear."
                if route["safe"]
                else "Route blocked or high-risk. Escalate to boat/air support."
            )
            acts.append(
                Action(
                    action_id=self._new_id(),
                    action_type="DEPLOY_TEAM",
                    priority=prio,
                    zone=zone_id,
                    asset=None,
                    description=(
                        f"Deploy {vehicle or 'team'} to {zone_name} "
                        f"(risk={risk:.0%}, pop={pop:,})"
                    ),
                    rationale=(
                        f"Zone risk {risk:.2f} and population {pop:,} indicate elevated need. "
                        f"{route_note}"
                    ),
                    route=route["path"],
                    vehicle=vehicle,
                )
            )
        return acts

    def _evacuation_advisories(
        self, flood_predictions: dict, sensor_snapshot: dict
    ) -> list[Action]:
        acts = []
        for zone_id, pred in flood_predictions.items():
            wl = sensor_snapshot["zones"].get(zone_id, {}).get("water_level", 0)
            pop = ZONES[zone_id]["population"]
            name = ZONES[zone_id]["name"]
            if pred["risk"] > 0.80 and wl > 1.5:
                acts.append(
                    Action(
                        action_id=self._new_id(),
                        action_type="EVACUATE",
                        priority=1,
                        zone=zone_id,
                        asset=None,
                        description=f"MANDATORY EVACUATION - {name} ({pop:,} residents)",
                        rationale=(
                            f"Water level {wl:.2f}m and risk {pred['risk']:.0%} "
                            "are life-threatening. Immediate evacuation required."
                        ),
                    )
                )
            elif pred["risk"] > 0.60:
                acts.append(
                    Action(
                        action_id=self._new_id(),
                        action_type="ALERT",
                        priority=2 if wl > 1.0 else 3,
                        zone=zone_id,
                        asset=None,
                        description=f"Flood advisory issued - {name}",
                        rationale=f"Risk level {pred['risk']:.0%}. Residents should prepare.",
                    )
                )
        return acts

    def _infrastructure_alerts(self, impact_report: dict) -> list[Action]:
        acts = []
        for asset_id in impact_report.get("failed_assets", []):
            cfg = INFRASTRUCTURE.get(asset_id, {})
            atype = cfg.get("type", "")
            zone = cfg.get("zone", "")
            if atype == "substation":
                acts.append(
                    Action(
                        action_id=self._new_id(),
                        action_type="ALERT",
                        priority=1,
                        zone=zone,
                        asset=asset_id,
                        description=f"{asset_id} OFFLINE - cascading power failure imminent",
                        rationale=(
                            "Substation flooded. Pump stations, cell towers, and hospitals "
                            "may lose power. Dispatch repair crew."
                        ),
                    )
                )
            elif atype == "pump":
                acts.append(
                    Action(
                        action_id=self._new_id(),
                        action_type="ALERT",
                        priority=2,
                        zone=zone,
                        asset=asset_id,
                        description=f"{asset_id} OFFLINE - drainage capacity reduced",
                        rationale="Pump failure will accelerate flooding in dependent zones.",
                    )
                )
        return acts

    def summarize(self, actions: list[Action]) -> dict:
        by_type = {}
        for a in actions:
            by_type[a.action_type] = by_type.get(a.action_type, 0) + 1
        critical = [a.to_dict() for a in actions if a.priority == 1]
        return {
            "total": len(actions),
            "by_type": by_type,
            "critical": critical,
            "actions": [a.to_dict() for a in actions],
        }

    def _zone_risk(self, zone_id: str, flood_predictions: dict) -> float:
        return float(flood_predictions.get(zone_id, {}).get("risk", 0.0))

    def _deduplicate_actions(self, actions: list[Action]) -> list[Action]:
        """Keep highest-priority action for equivalent (type, zone, asset)."""
        dedup = {}
        for a in actions:
            key = (a.action_type, a.zone, a.asset)
            existing = dedup.get(key)
            if existing is None or a.priority < existing.priority:
                dedup[key] = a
        return list(dedup.values())

    def _select_best_vehicle_route(
        self,
        zone_id: str,
        available_vehicles: list[str],
        used_vehicles: set[str],
    ) -> tuple[Optional[str], dict]:
        """
        Select available vehicle with best route to target:
        safe routes preferred; otherwise lowest-cost blocked route.
        """
        best_vehicle = None
        best_route = {"path": [], "cost": 9999, "safe": False, "blocked": True}
        best_key = (1, 9999)  # (blocked_flag, cost)

        for vehicle in available_vehicles:
            if vehicle in used_vehicles:
                continue
            v_zone = VEHICLES.get(vehicle, {}).get("zone", "Zone_E")
            route = self.kg.find_safe_route(v_zone, zone_id)
            key = (1 if route["blocked"] else 0, route["cost"])
            if key < best_key:
                best_key = key
                best_vehicle = vehicle
                best_route = route

        return best_vehicle, best_route


if __name__ == "__main__":
    from sensors.simulator import SensorSimulator
    from ml_models.predictor import LSTMFloodPredictor
    from knowledge_graph.city_graph import CityKnowledgeGraph

    sim = SensorSimulator(scenario="severe")
    pred = LSTMFloodPredictor()
    kg = CityKnowledgeGraph()
    opt = ActionOptimizer(kg)

    for _ in range(25):
        snap = sim.tick()
        preds = pred.predict_all(snap)
        impact = kg.update_from_predictions(preds, snap)

    actions = opt.generate_actions(preds, impact, snap)
    summary = opt.summarize(actions)
    print("=" * 60)
    print(f"Total actions: {summary['total']}")
    print(f"By type: {summary['by_type']}")
    print(f"Critical actions ({len(summary['critical'])}):")
    for a in summary["critical"]:
        print(f"  [{a['priority']}] {a['description']}")
