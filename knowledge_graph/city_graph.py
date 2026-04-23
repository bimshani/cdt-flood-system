"""
Knowledge Graph & Cascading Failure Reasoning Engine
Represents city infrastructure as a directed dependency graph.
When assets fail, propagates impact through the graph automatically.
"""

import networkx as nx
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from data.city_config import (INFRASTRUCTURE, DEPENDENCIES, ZONES,
                               ROAD_NETWORK, VEHICLES)


FLOOD_IMPASSABLE_DEPTH = 0.8   # metres — road becomes impassable above this


class CityKnowledgeGraph:
    """
    Directed graph where:
      - Nodes  = infrastructure assets + zones
      - Edges  = dependency relationships (power, access, drainage, comms)

    Cascading failure propagation:
      If node X fails → traverse outgoing edges → mark dependents as impacted
    """

    def __init__(self):
        self.G   = nx.DiGraph()    # dependency graph
        self.RG  = nx.Graph()      # road/routing graph (undirected, weighted)
        self._build()
        self.failed_assets: set   = set()
        self.impacted_assets: set = set()
        self.road_statuses: dict  = {}    # asset_id → "open" | "flooded" | "closed"
        self._init_road_statuses()

    # ── Build ─────────────────────────────────────────────────────────────────

    def _build(self):
        # Add zone nodes
        for zone_id, cfg in ZONES.items():
            self.G.add_node(zone_id, node_type="zone", **cfg)

        # Add infrastructure nodes
        for asset_id, cfg in INFRASTRUCTURE.items():
            self.G.add_node(asset_id, node_type=cfg["type"], **cfg)

        # Add dependency edges
        for dependent, dependency, rel_type in DEPENDENCIES:
            self.G.add_edge(dependency, dependent,
                            relation=rel_type, weight=1)

        # Build road network graph (bidirectional)
        for src, dst, attrs in ROAD_NETWORK:
            self.RG.add_edge(src, dst, **attrs)
            self.RG.add_edge(dst, src, **attrs)

        # Add depot/hospital nodes to road graph
        for zone_id in ZONES:
            if zone_id not in self.RG:
                self.RG.add_node(zone_id)

    def _init_road_statuses(self):
        for asset_id, cfg in INFRASTRUCTURE.items():
            if cfg["type"] in ("road", "bridge"):
                self.road_statuses[asset_id] = "open"

    # ── Failure propagation ───────────────────────────────────────────────────

    def update_from_predictions(self,
                                 flood_predictions: dict,
                                 sensor_snapshot: dict) -> dict:
        """
        Main entry point.
        flood_predictions: {zone_id: {"risk":float, "flooded":bool, ...}}
        Returns cascading impact report.
        """
        self.failed_assets.clear()
        self.impacted_assets.clear()

        # 1. Mark zones as flooded/clear
        flooded_zones = {z for z, p in flood_predictions.items() if p["flooded"]}

        # 2. Determine which infrastructure assets are directly affected
        for asset_id, cfg in INFRASTRUCTURE.items():
            zone = cfg["zone"]
            if zone not in flood_predictions:
                continue
            risk  = flood_predictions[zone]["risk"]
            wl    = sensor_snapshot["zones"].get(zone, {}).get("water_level", 0)

            if cfg["type"] in ("road", "bridge"):
                self.road_statuses[asset_id] = (
                    "flooded" if wl > FLOOD_IMPASSABLE_DEPTH else "open")
                if self.road_statuses[asset_id] == "flooded":
                    self.failed_assets.add(asset_id)

            elif cfg["type"] == "substation":
                if wl > 1.2:           # substations fail at higher depth
                    self.failed_assets.add(asset_id)

            elif cfg["type"] == "pump":
                if risk > 0.7:
                    self.failed_assets.add(asset_id)

        # 3. Propagate cascading failures through dependency graph
        cascade_chain = []
        visited = set(self.failed_assets)
        queue   = list(self.failed_assets)

        while queue:
            node = queue.pop(0)
            successors = list(self.G.successors(node))
            for s in successors:
                if s not in visited:
                    visited.add(s)
                    self.impacted_assets.add(s)
                    cascade_chain.append({
                        "from":     node,
                        "to":       s,
                        "relation": self.G[node][s].get("relation", "unknown"),
                        "critical": self.G.nodes[s].get("critical", False),
                    })
                    queue.append(s)

        # 4. Update road weights for routing
        self._update_road_weights(flood_predictions, sensor_snapshot)

        return {
            "flooded_zones":   sorted(flooded_zones),
            "failed_assets":   sorted(self.failed_assets),
            "impacted_assets": sorted(self.impacted_assets),
            "cascade_chain":   cascade_chain,
            "critical_alerts": [c for c in cascade_chain if c["critical"]],
        }

    def _update_road_weights(self, flood_predictions: dict,
                              sensor_snapshot: dict):
        """Adjust road graph edge weights based on flood depth."""
        for u, v, data in self.RG.edges(data=True):
            via = data.get("via", "")
            base = data.get("base_weight", 5)

            # check if road asset is flooded
            if via in self.road_statuses:
                status = self.road_statuses[via]
                if status == "flooded":
                    self.RG[u][v]["weight"] = 9999   # impassable
                    self.RG[v][u]["weight"] = 9999
                    continue

            # Increase weight if destination zone is high-risk
            zone_risk_u = flood_predictions.get(u, {}).get("risk", 0)
            zone_risk_v = flood_predictions.get(v, {}).get("risk", 0)
            avg_risk    = (zone_risk_u + zone_risk_v) / 2.0
            penalty     = int(avg_risk * 20)
            self.RG[u][v]["weight"] = base + penalty
            self.RG[v][u]["weight"] = base + penalty

    # ── Routing ───────────────────────────────────────────────────────────────

    def find_safe_route(self, origin_zone: str,
                        target_zone: str) -> dict:
        """
        Find safest route from origin to target avoiding flooded roads.
        Returns path, total cost, and safety assessment.
        """
        try:
            path  = nx.dijkstra_path(self.RG, origin_zone, target_zone,
                                     weight="weight")
            cost  = nx.dijkstra_path_length(self.RG, origin_zone, target_zone,
                                            weight="weight")
            safe  = cost < 9000
            return {"path": path, "cost": round(cost, 1),
                    "safe": safe, "blocked": not safe}
        except nx.NetworkXNoPath:
            return {"path": [], "cost": 9999, "safe": False, "blocked": True}

    def get_hospital_access(self, flood_predictions: dict) -> dict:
        """Check which hospitals are reachable from each depot."""
        results = {}
        depots    = {k: v for k, v in INFRASTRUCTURE.items()
                     if v["type"] == "depot"}
        hospitals = {k: v for k, v in INFRASTRUCTURE.items()
                     if v["type"] == "hospital"}

        for depot_id, depot_cfg in depots.items():
            depot_zone = depot_cfg["zone"]
            results[depot_id] = {}
            for hosp_id, hosp_cfg in hospitals.items():
                hosp_zone = hosp_cfg["zone"]
                route = self.find_safe_route(depot_zone, hosp_zone)
                results[depot_id][hosp_id] = route

        return results

    # ── Graph export for visualisation ───────────────────────────────────────

    def get_graph_data(self) -> dict:
        """Export graph as node/edge lists for front-end rendering."""
        nodes, edges = [], []
        for n, d in self.G.nodes(data=True):
            status = "failed"   if n in self.failed_assets   else \
                     "impacted" if n in self.impacted_assets  else "ok"
            nodes.append({"id": n, "type": d.get("node_type", "unknown"),
                           "status": status, **{k: v for k, v in d.items()
                                                if k not in ("node_type",)}})
        for u, v, d in self.G.edges(data=True):
            edges.append({"from": u, "to": v,
                          "relation": d.get("relation", ""),
                          "active": (u not in self.failed_assets)})
        return {"nodes": nodes, "edges": edges}

    def summary(self) -> dict:
        return {
            "total_nodes":     self.G.number_of_nodes(),
            "total_edges":     self.G.number_of_edges(),
            "failed_count":    len(self.failed_assets),
            "impacted_count":  len(self.impacted_assets),
        }

    # ── Week 1-2 utilities ────────────────────────────────────────────────────

    def inject_failures(self, failed_nodes: list[str]) -> dict:
        """
        Manually fail one or more assets and propagate cascading impact.
        Useful for Week 1-2 demos before ML integration is finalized.
        """
        self.failed_assets = {
            node for node in failed_nodes if node in self.G.nodes
        }
        self.impacted_assets.clear()

        cascade_chain = []
        visited = set(self.failed_assets)
        queue = list(self.failed_assets)

        while queue:
            node = queue.pop(0)
            for dependent in self.G.successors(node):
                if dependent in visited:
                    continue
                visited.add(dependent)
                self.impacted_assets.add(dependent)
                cascade_chain.append({
                    "from": node,
                    "to": dependent,
                    "relation": self.G[node][dependent].get("relation", "unknown"),
                    "critical": self.G.nodes[dependent].get("critical", False),
                })
                queue.append(dependent)

        return {
            "failed_assets": sorted(self.failed_assets),
            "impacted_assets": sorted(self.impacted_assets),
            "cascade_chain": cascade_chain,
            "critical_alerts": [c for c in cascade_chain if c["critical"]],
        }


# ── Quick test ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    from sensors.simulator import SensorSimulator
    from ml_models.predictor import LSTMFloodPredictor

    sim  = SensorSimulator(scenario="severe")
    pred = LSTMFloodPredictor()
    kg   = CityKnowledgeGraph()

    for i in range(20):
        snap  = sim.tick()
        preds = pred.predict_all(snap)
        impact = kg.update_from_predictions(preds, snap)

    print("Failed assets:", impact["failed_assets"])
    print("Impacted assets:", impact["impacted_assets"])
    print("Cascade chain:", len(impact["cascade_chain"]), "links")
    print("Critical alerts:", len(impact["critical_alerts"]))
    route = kg.find_safe_route("Zone_E", "Zone_C")
    print("Safe route E to C:", route)
    manual = kg.inject_failures(["Bridge_B1"])
    print("Manual cascade from Bridge_B1:", len(manual["cascade_chain"]), "links")
