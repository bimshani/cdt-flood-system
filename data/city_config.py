"""
City Configuration for CDT Flood Management System
Defines a simulated city: NovaCrest (fictional mid-sized city)
"""

CITY_NAME = "NovaCrest"

# ── Zones (name, lat, lon, elevation_m, base_drain_capacity) ──────────────────
ZONES = {
    "Zone_A": {"name": "Riverside District",   "lat": 6.927,  "lon": 79.861, "elevation": 1.2, "drain": 0.6, "population": 12000},
    "Zone_B": {"name": "Central Market",       "lat": 6.932,  "lon": 79.856, "elevation": 2.5, "drain": 0.8, "population": 25000},
    "Zone_C": {"name": "Hospital Quarter",     "lat": 6.937,  "lon": 79.863, "elevation": 3.1, "drain": 0.9, "population": 8000},
    "Zone_D": {"name": "Industrial East",      "lat": 6.922,  "lon": 79.870, "elevation": 0.8, "drain": 0.5, "population": 6000},
    "Zone_E": {"name": "Northern Suburbs",     "lat": 6.942,  "lon": 79.858, "elevation": 4.2, "drain": 0.95,"population": 18000},
    "Zone_F": {"name": "Old Town",             "lat": 6.929,  "lon": 79.850, "elevation": 1.8, "drain": 0.4, "population": 15000},
    "Zone_G": {"name": "Tech Park",            "lat": 6.934,  "lon": 79.875, "elevation": 3.5, "drain": 0.85,"population": 5000},
    "Zone_H": {"name": "Southern Lowlands",    "lat": 6.918,  "lon": 79.855, "elevation": 0.5, "drain": 0.3, "population": 9000},
}

# ── Infrastructure Assets ──────────────────────────────────────────────────────
INFRASTRUCTURE = {
    # Roads / Bridges
    "Road_A1":      {"type": "road",        "zone": "Zone_A", "lat": 6.927, "lon": 79.861, "critical": False},
    "Bridge_B1":    {"type": "bridge",      "zone": "Zone_A", "lat": 6.925, "lon": 79.864, "critical": True},
    "Road_B2":      {"type": "road",        "zone": "Zone_B", "lat": 6.932, "lon": 79.856, "critical": False},
    "Road_H1":      {"type": "road",        "zone": "Zone_H", "lat": 6.918, "lon": 79.855, "critical": False},
    "Bridge_H2":    {"type": "bridge",      "zone": "Zone_H", "lat": 6.920, "lon": 79.857, "critical": True},
    "Road_F1":      {"type": "road",        "zone": "Zone_F", "lat": 6.929, "lon": 79.850, "critical": False},
    # Power
    "Substation_1": {"type": "substation",  "zone": "Zone_D", "lat": 6.922, "lon": 79.870, "critical": True},
    "Substation_2": {"type": "substation",  "zone": "Zone_B", "lat": 6.933, "lon": 79.854, "critical": True},
    # Water
    "Pump_Station_1":{"type": "pump",       "zone": "Zone_A", "lat": 6.926, "lon": 79.862, "critical": True},
    "Pump_Station_2":{"type": "pump",       "zone": "Zone_H", "lat": 6.917, "lon": 79.856, "critical": True},
    # Critical facilities
    "Hospital_1":   {"type": "hospital",    "zone": "Zone_C", "lat": 6.937, "lon": 79.863, "critical": True},
    "Hospital_2":   {"type": "hospital",    "zone": "Zone_E", "lat": 6.942, "lon": 79.858, "critical": True},
    "CellTower_1":  {"type": "cell_tower",  "zone": "Zone_D", "lat": 6.923, "lon": 79.871, "critical": False},
    "CellTower_2":  {"type": "cell_tower",  "zone": "Zone_B", "lat": 6.931, "lon": 79.855, "critical": False},
    # Emergency depots
    "Depot_1":      {"type": "depot",       "zone": "Zone_E", "lat": 6.943, "lon": 79.859, "critical": True},
    "Depot_2":      {"type": "depot",       "zone": "Zone_G", "lat": 6.935, "lon": 79.874, "critical": True},
}

# ── Dependency edges (asset → depends_on → asset) ─────────────────────────────
DEPENDENCIES = [
    # Access routes to hospital
    ("Hospital_1",    "Bridge_B1",     "access_route"),
    ("Hospital_1",    "Road_B2",       "access_route"),
    ("Hospital_2",    "Road_A1",       "access_route"),
    # Power dependencies
    ("Pump_Station_1","Substation_1",  "power"),
    ("Pump_Station_2","Substation_1",  "power"),
    ("CellTower_1",   "Substation_1",  "power"),
    ("CellTower_2",   "Substation_2",  "power"),
    ("Hospital_1",    "Substation_2",  "power"),
    # Drainage dependencies
    ("Zone_A",        "Pump_Station_1","drainage"),
    ("Zone_H",        "Pump_Station_2","drainage"),
    # Communication
    ("Depot_1",       "CellTower_2",   "communication"),
    ("Depot_2",       "CellTower_1",   "communication"),
    # Road network
    ("Zone_C",        "Bridge_B1",     "road_access"),
    ("Zone_H",        "Bridge_H2",     "road_access"),
    ("Zone_F",        "Road_F1",       "road_access"),
]

# ── Emergency vehicles ─────────────────────────────────────────────────────────
VEHICLES = {
    "AMB_01": {"type": "ambulance",     "base": "Depot_1", "zone": "Zone_E", "available": True},
    "AMB_02": {"type": "ambulance",     "base": "Depot_1", "zone": "Zone_E", "available": True},
    "RES_01": {"type": "rescue_boat",   "base": "Depot_2", "zone": "Zone_G", "available": True},
    "RES_02": {"type": "rescue_boat",   "base": "Depot_2", "zone": "Zone_G", "available": True},
    "FTR_01": {"type": "fire_truck",    "base": "Depot_1", "zone": "Zone_E", "available": True},
}

# ── Road network graph edges (zone-to-zone travel) ────────────────────────────
ROAD_NETWORK = [
    ("Zone_E", "Zone_B", {"base_weight": 5,  "via": "Road_B2"}),
    ("Zone_E", "Zone_C", {"base_weight": 7,  "via": "Road_B2"}),
    ("Zone_B", "Zone_C", {"base_weight": 4,  "via": "Bridge_B1"}),
    ("Zone_B", "Zone_A", {"base_weight": 6,  "via": "Road_A1"}),
    ("Zone_A", "Zone_D", {"base_weight": 5,  "via": "Road_A1"}),
    ("Zone_A", "Zone_H", {"base_weight": 8,  "via": "Bridge_B1"}),
    ("Zone_H", "Zone_F", {"base_weight": 6,  "via": "Road_H1"}),
    ("Zone_F", "Zone_B", {"base_weight": 5,  "via": "Road_F1"}),
    ("Zone_D", "Zone_G", {"base_weight": 4,  "via": "Road_A1"}),
    ("Zone_G", "Zone_C", {"base_weight": 6,  "via": "Road_B2"}),
    ("Zone_C", "Zone_E", {"base_weight": 5,  "via": "Road_B2"}),
]

# ── Flood scenario presets ────────────────────────────────────────────────────
SCENARIOS = {
    "normal":    {"label": "☀️ Normal Conditions",   "rainfall_mm": 2,   "duration_h": 0},
    "moderate":  {"label": "🌧️ Moderate Rain",        "rainfall_mm": 35,  "duration_h": 2},
    "severe":    {"label": "⛈️ Severe Flood Event",   "rainfall_mm": 90,  "duration_h": 4},
    "extreme":   {"label": "🌊 Extreme Catastrophe",  "rainfall_mm": 150, "duration_h": 6},
}
