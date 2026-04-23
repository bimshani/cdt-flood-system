#!/usr/bin/env python3
"""
CDT Flood System - Setup and Verification Script
Run this first before launching the dashboard.
"""

import subprocess
import sys
import os

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(SCRIPT_DIR)

BANNER = """
+--------------------------------------------------------------+
|   Cognitive Digital Twin - Flood Management System           |
|   Setup and Verification Script                              |
|   General Sir John Kotelawala Defence University             |
+--------------------------------------------------------------+
"""

def run(cmd, desc):
    print(f"\n> {desc}...")
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if result.returncode == 0:
        print(f"   [OK] {desc}")
    else:
        print(f"   [FAIL] {desc}")
        print(f"      {result.stderr[:200]}")
    return result.returncode == 0


def check_python():
    v = sys.version_info
    ok = v.major == 3 and v.minor >= 9
    print(
        f"   {'[OK]' if ok else '[FAIL]'} Python {v.major}.{v.minor}.{v.micro} "
        f"({'OK - >= 3.9' if ok else 'Need Python 3.9+'})"
    )
    return ok


def install_deps():
    req = os.path.join(ROOT, "requirements.txt")
    return run(f"{sys.executable} -m pip install -r {req} -q", "Installing dependencies")


def verify_imports():
    packages = [
        ("streamlit",    "Streamlit dashboard"),
        ("pandas",       "Pandas data"),
        ("numpy",        "NumPy math"),
        ("networkx",     "NetworkX graph"),
        ("plotly",       "Plotly charts"),
        ("sklearn",      "Scikit-learn ML"),
        ("folium",       "Folium maps"),
    ]
    all_ok = True
    for pkg, name in packages:
        try:
            __import__(pkg)
            print(f"   [OK] {name}")
        except ImportError:
            print(f"   [FAIL] {name} - not installed")
            all_ok = False

    # TensorFlow is optional
    try:
        import tensorflow as tf
        print(f"   [OK] TensorFlow {tf.__version__} (LSTM enabled)")
    except ImportError:
        print("   [WARN] TensorFlow not found - using rule-based predictor.")
    return all_ok


def verify_city_config():
    try:
        sys.path.insert(0, ROOT)
        from data.city_config import ZONES, INFRASTRUCTURE, SCENARIOS
        print(f"   [OK] City config: {len(ZONES)} zones, "
              f"{len(INFRASTRUCTURE)} assets, {len(SCENARIOS)} scenarios")
        return True
    except Exception as e:
        print(f"   [FAIL] City config error: {e}")
        return False


def verify_simulator():
    try:
        from sensors.simulator import SensorSimulator
        sim  = SensorSimulator(scenario="moderate")
        snap = sim.tick()
        wl   = snap["zones"]["Zone_A"]["water_level"]
        print(f"   [OK] Sensor simulator: Zone_A water_level={wl:.3f}m at tick 1")
        return True
    except Exception as e:
        print(f"   [FAIL] Simulator error: {e}")
        return False


def verify_knowledge_graph():
    try:
        from knowledge_graph.city_graph import CityKnowledgeGraph
        kg = CityKnowledgeGraph()
        s  = kg.summary()
        print(f"   [OK] Knowledge graph: {s['total_nodes']} nodes, {s['total_edges']} edges")
        route = kg.find_safe_route("Zone_E", "Zone_C")
        print(f"   [OK] Routing: Zone_E->Zone_C path={route['path']}")
        return True
    except Exception as e:
        print(f"   [FAIL] Knowledge graph error: {e}")
        return False


def verify_engine():
    try:
        from engine import CDTEngine
        eng   = CDTEngine(scenario="moderate")
        state = eng.single_tick()
        kpi   = state["kpi"]
        print(f"   [OK] CDT Engine tick OK - overall risk={kpi['overall_risk']:.3f}")
        return True
    except Exception as e:
        print(f"   [FAIL] Engine error: {e}")
        return False


def print_launch_instructions():
    print("""
+--------------------------------------------------------------+
|   LAUNCH DASHBOARD                                           |
+--------------------------------------------------------------+
|                                                              |
|   cd cdt-flood-system                                        |
|   streamlit run dashboard/app.py                             |
|                                                              |
|   Then open: http://localhost:8501                           |
|                                                              |
+--------------------------------------------------------------+
""")


def main():
    print(BANNER)

    print("-- Step 1: Python Version ----------------------------------")
    py_ok = check_python()

    print("\n-- Step 2: Install Dependencies -----------------------------")
    dep_ok = install_deps()

    print("\n-- Step 3: Verify Imports -----------------------------------")
    imp_ok = verify_imports()

    print("\n-- Step 4: City Configuration -------------------------------")
    cfg_ok = verify_city_config()

    print("\n-- Step 5: Sensor Simulator ---------------------------------")
    sim_ok = verify_simulator()

    print("\n-- Step 6: Knowledge Graph ----------------------------------")
    kg_ok  = verify_knowledge_graph()

    print("\n-- Step 7: CDT Engine ---------------------------------------")
    eng_ok = verify_engine()

    print("\n==========================================================")
    all_ok = all([py_ok, dep_ok, imp_ok, cfg_ok, sim_ok, kg_ok, eng_ok])
    if all_ok:
        print("[OK] ALL CHECKS PASSED - system ready!")
        print_launch_instructions()
    else:
        print("[WARN] Some checks failed - review errors above and re-run.")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
