# Cognitive Digital Twin Flood Management System

An end-to-end flood-response simulator for the fictional city of NovaCrest. The system combines simulated sensor readings, flood-risk prediction, a dependency-aware knowledge graph, safe-route analysis, and prioritized emergency actions in a Streamlit dashboard.

## Features

- Live, tick-based flood simulation across eight city zones.
- Four rainfall scenarios: normal, moderate, severe, and extreme.
- Rule-based flood-risk prediction by default, with optional TensorFlow LSTM inference.
- Infrastructure dependency and cascading-failure analysis.
- Safe-route selection for emergency vehicles and hospital access.
- Action recommendations for road closures, rerouting, team deployment, alerts, and evacuation.
- Interactive Streamlit dashboard with risk charts, maps, infrastructure status, vehicles, and action filters.

## Requirements

- Python 3.9 or later
- Windows, macOS, or Linux
- Internet access during dependency installation

TensorFlow is listed in `requirements.txt`, but it is optional at runtime. If TensorFlow or a saved model is unavailable, the predictor automatically uses its physics-informed rule-based fallback.

## Installation

From the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If PowerShell blocks activation, run this once for the current user or activate the environment using another shell:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

## Setup Verification

The setup script installs dependencies and checks the imports, city configuration, simulator, knowledge graph, and engine:

```powershell
python scripts/setup.py
```

The script reports whether the project is ready to run. TensorFlow warnings are non-fatal because the rule-based predictor is supported.

## Run the Dashboard

```powershell
streamlit run dashboard/app.py
```

Open `http://localhost:8501` in a browser. Use the sidebar to select a flood scenario and control the simulation. The dashboard starts with normal conditions and advances the engine every two seconds.

## Run Command-Line Demos

Run a short end-to-end engine check:

```powershell
python engine.py
```

Run the knowledge-graph cascade demo:

```powershell
python scripts/week1_2_demo.py
python scripts/week1_2_demo.py --fail Bridge_B1 Substation_1
```

Run the sensor simulator directly:

```powershell
python sensors/simulator.py --scenario severe --ticks 15
```

Run the predictor directly:

```powershell
python ml_models/predictor.py --scenario severe --ticks 15
```

## System Flow

Each engine tick follows this sequence:

```text
SensorSimulator
	|
	v
LSTMFloodPredictor (or rule-based fallback)
	|
	v
CityKnowledgeGraph
	|
	v
ActionOptimizer
	|
	v
Streamlit dashboard state
```

The engine keeps the latest state and up to 60 historical ticks for dashboard charts. City zones, infrastructure, vehicles, roads, dependencies, and scenario presets are defined in `data/city_config.py`.

## Flood-Risk Calculation

The simulator calculates a composite sensor risk between 0 and 1:

```text
sensor_risk = 0.4 * water_level_factor
		+ 0.3 * drain_fill
		+ 0.2 * soil_saturation
		+ 0.1 * rainfall_factor
```

The water-level factor is `min(water_level / 2.0, 1.0)` and the rainfall factor is `min(rainfall_rate / 100.0, 1.0)`. The result is clipped to `[0, 1]`.

At runtime, the predictor blends its prediction with the sensor risk:

```text
blended_risk = 0.6 * predicted_risk + 0.4 * sensor_risk
```

A zone is considered flooded when `blended_risk >= 0.55`.

## Action Priority

Priority values are urgency ranks: **1 is highest** and **5 is lowest**. The current rules use priorities 1, 2, and 3.

For team deployment:

```text
weighted_need = risk * (1 + min(population / 25000, 1))
```

- `weighted_need >= 1.4` -> priority 1
- `weighted_need >= 1.0` -> priority 2
- Otherwise -> priority 3

Other action types use fixed thresholds. For example, a mandatory evacuation requires risk above `0.80` and water level above `1.5 m`; a hospital with all routes blocked is priority 1; and a failed substation is priority 1.

Actions are sorted by priority, then by descending zone risk, then by zone name. Duplicate actions with the same type, zone, and asset keep the highest urgency.

## Project Structure

```text
engine.py                    Central simulation orchestrator
data/city_config.py          Zones, assets, vehicles, roads, scenarios
sensors/simulator.py         Synthetic rainfall and sensor readings
ml_models/predictor.py       LSTM wrapper and rule-based fallback
knowledge_graph/city_graph.py Dependency and route analysis
optimizer/action_engine.py  Emergency action generation and ranking
dashboard/app.py             Streamlit command-center dashboard
scripts/setup.py             Installation and verification helper
scripts/week1_2_demo.py      Knowledge-graph cascade demo
```

## Optional LSTM Mode

By default, the application runs in safe rule-based mode. To allow TensorFlow inference:

```powershell
$env:CDT_ENABLE_TF = "1"
python ml_models/predictor.py --scenario severe --ticks 15
```

If no saved model exists, create one with:

```powershell
python ml_models/predictor.py --train --epochs 20
```

The generated model and scaler are stored under `ml_models/` and are loaded automatically on later runs when TensorFlow is enabled.

## License and Data

This is a simulation and demonstration system. NovaCrest, its infrastructure network, sensor values, and scenarios are fictional; the outputs should not be used as real emergency guidance.
