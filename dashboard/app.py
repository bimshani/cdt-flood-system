"""
Cognitive Digital Twin — Flood Management Dashboard
NovaCrest City Emergency Command Center
"""

import streamlit as st
import plotly.graph_objects as go
import plotly.express as px
import pandas as pd
import numpy as np
import time
import sys, os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from engine import CDTEngine
from data.city_config import ZONES, INFRASTRUCTURE, SCENARIOS, VEHICLES

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="CDT Flood Command — NovaCrest",
    page_icon="🌊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Custom CSS ────────────────────────────────────────────────────────────────
st.markdown("""
<style>
  @import url('https://fonts.googleapis.com/css2?family=Space+Mono:wght@400;700&family=Rajdhani:wght@400;600;700&display=swap');

  html, body, [class*="css"] {
    font-family: 'Rajdhani', sans-serif;
    background-color: #050d1a;
    color: #c8d8f0;
  }
  .block-container { padding: 1rem 2rem; }

  /* KPI cards */
  .kpi-card {
    background: linear-gradient(135deg, #0a1628 0%, #0d2040 100%);
    border: 1px solid #1e3a5f;
    border-radius: 8px;
    padding: 1rem 1.2rem;
    text-align: center;
    position: relative;
    overflow: hidden;
  }
  .kpi-card::before {
    content: '';
    position: absolute;
    top: 0; left: 0; right: 0; height: 2px;
    background: linear-gradient(90deg, #00d4ff, #0066ff);
  }
  .kpi-value {
    font-family: 'Space Mono', monospace;
    font-size: 2.2rem;
    font-weight: 700;
    color: #00d4ff;
    line-height: 1;
  }
  .kpi-label {
    font-size: 0.75rem;
    color: #5a7a9f;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    margin-top: 0.3rem;
  }
  .kpi-card.danger .kpi-value { color: #ff4757; }
  .kpi-card.danger::before { background: linear-gradient(90deg, #ff4757, #ff6b35); }
  .kpi-card.warning .kpi-value { color: #ffa502; }
  .kpi-card.warning::before { background: linear-gradient(90deg, #ffa502, #ff6348); }
  .kpi-card.ok .kpi-value { color: #2ed573; }
  .kpi-card.ok::before { background: linear-gradient(90deg, #2ed573, #00d4ff); }

  /* Section headers */
  .section-header {
    font-family: 'Space Mono', monospace;
    font-size: 0.7rem;
    letter-spacing: 0.2em;
    text-transform: uppercase;
    color: #00d4ff;
    border-bottom: 1px solid #1e3a5f;
    padding-bottom: 0.4rem;
    margin-bottom: 1rem;
    margin-top: 0.5rem;
  }

  /* Action cards */
  .action-card {
    background: #080f1e;
    border-left: 3px solid #1e3a5f;
    border-radius: 0 6px 6px 0;
    padding: 0.7rem 1rem;
    margin-bottom: 0.5rem;
    font-size: 0.9rem;
  }
  .action-card.p1 { border-left-color: #ff4757; }
  .action-card.p2 { border-left-color: #ffa502; }
  .action-card.p3 { border-left-color: #00d4ff; }
  .action-card.p4 { border-left-color: #2ed573; }
  .action-card-title { font-weight: 700; color: #e8f0ff; margin-bottom: 0.2rem; }
  .action-card-rationale { font-size: 0.78rem; color: #5a7a9f; }

  /* Status badges */
  .badge {
    display: inline-block;
    padding: 0.15rem 0.6rem;
    border-radius: 12px;
    font-size: 0.72rem;
    font-weight: 700;
    letter-spacing: 0.05em;
  }
  .badge-critical { background: #ff475720; color: #ff4757; border: 1px solid #ff4757; }
  .badge-high     { background: #ffa50220; color: #ffa502; border: 1px solid #ffa502; }
  .badge-moderate { background: #00d4ff20; color: #00d4ff; border: 1px solid #00d4ff; }
  .badge-low      { background: #2ed57320; color: #2ed573; border: 1px solid #2ed573; }

  /* Sidebar */
  .css-1d391kg, section[data-testid="stSidebar"] {
    background: #030a14;
    border-right: 1px solid #1e3a5f;
  }

  /* Ticker */
  .ticker {
    font-family: 'Space Mono', monospace;
    font-size: 0.75rem;
    color: #00d4ff;
    background: #040c18;
    border: 1px solid #1e3a5f;
    border-radius: 4px;
    padding: 0.4rem 0.8rem;
    margin-bottom: 1rem;
  }

  /* Hide streamlit branding */
  #MainMenu, footer, header { visibility: hidden; }
</style>
""", unsafe_allow_html=True)


# ── Engine init (cached) ──────────────────────────────────────────────────────
@st.cache_resource
def get_engine():
    eng = CDTEngine(scenario="normal")
    eng.start()
    return eng


engine = get_engine()

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("### 🌊 CDT Control Panel")
    st.markdown("**NovaCrest Emergency Command**")
    st.divider()

    scenario = st.selectbox(
        "Flood Scenario",
        options=list(SCENARIOS.keys()),
        format_func=lambda k: SCENARIOS[k]["label"],
        key="scenario_select",
    )
    if st.session_state.get("last_scenario") != scenario:
        engine.set_scenario(scenario)
        st.session_state["last_scenario"] = scenario

    refresh_rate = st.slider("Refresh Rate (s)", 1, 10, 3)

    st.divider()
    st.markdown("**Simulation Controls**")
    if st.button("⏭️ Force Tick"):
        engine.single_tick()

    st.divider()
    st.markdown("**Zone Filter**")
    selected_zones = st.multiselect(
        "Show zones",
        options=list(ZONES.keys()),
        default=list(ZONES.keys()),
        format_func=lambda z: ZONES[z]["name"],
    )

    st.divider()
    st.markdown("**About**")
    st.caption("Cognitive Digital Twin for Urban Flood Management\n"
               "CS4062 — General Sir John Kotelawala Defence University\n"
               "Group 04")

# ── Auto-refresh loop ─────────────────────────────────────────────────────────
state = engine.get_state()
kpi   = state["kpi"]
preds = state["flood_predictions"]
snap  = state["sensor_snapshot"]
impact= state["impact_report"]
actions = state["actions"]
pipeline = state.get("pipeline_status", {})

# ── Header ────────────────────────────────────────────────────────────────────
col_logo, col_title, col_time = st.columns([1, 6, 2])
with col_logo:
    st.markdown("## 🌊")
with col_title:
    st.markdown("##  NOVACREST FLOOD CONTROL CENTER ")
    st.caption(f"Tick #{state['tick']} | Scenario: {SCENARIOS.get(scenario, {}).get('label', '—')}")
with col_time:
    st.markdown(f"""<div class="ticker">🕐 {state.get('timestamp','—')[:19]}</div>""",
                unsafe_allow_html=True)

st.divider()

# ── KPI Row ───────────────────────────────────────────────────────────────────
k1, k2, k3, k4, k5 = st.columns(5)

overall_risk = kpi["overall_risk"]
risk_cls = "danger" if overall_risk > 0.7 else "warning" if overall_risk > 0.4 else "ok"

with k1:
    st.markdown(f"""<div class="kpi-card {risk_cls}">
        <div class="kpi-value">{overall_risk:.0%}</div>
        <div class="kpi-label">Overall City Risk</div></div>""", unsafe_allow_html=True)
with k2:
    fz = kpi["flooded_zone_count"]
    cls2 = "danger" if fz >= 4 else "warning" if fz >= 2 else "ok"
    st.markdown(f"""<div class="kpi-card {cls2}">
        <div class="kpi-value">{fz}</div>
        <div class="kpi-label">Flooded Zones</div></div>""", unsafe_allow_html=True)
with k3:
    fa = kpi["failed_asset_count"]
    cls3 = "danger" if fa >= 3 else "warning" if fa >= 1 else "ok"
    st.markdown(f"""<div class="kpi-card {cls3}">
        <div class="kpi-value">{fa}</div>
        <div class="kpi-label">Failed Assets</div></div>""", unsafe_allow_html=True)
with k4:
    ca = kpi["critical_action_count"]
    cls4 = "danger" if ca >= 3 else "warning" if ca >= 1 else "ok"
    st.markdown(f"""<div class="kpi-card {cls4}">
        <div class="kpi-value">{ca}</div>
        <div class="kpi-label">Critical Actions</div></div>""", unsafe_allow_html=True)
with k5:
    mz_name, mz_risk = kpi["max_risk_zone"]
    cls5 = "danger" if mz_risk > 0.7 else "warning" if mz_risk > 0.4 else "ok"
    st.markdown(f"""<div class="kpi-card {cls5}">
        <div class="kpi-value">{mz_risk:.0%}</div>
        <div class="kpi-label">Highest Risk: {mz_name[:18]}</div></div>""",
        unsafe_allow_html=True)

st.markdown("<br>", unsafe_allow_html=True)

# ── Main layout: Map | Risk Grid | Actions ────────────────────────────────────
col_map, col_right = st.columns([3, 2])

# ── Left: City Map + Sensor Charts ───────────────────────────────────────────
with col_map:
    st.markdown('<div class="section-header">📍 City Risk Map</div>', unsafe_allow_html=True)

    # Build bubble map using plotly
    map_data = []
    for zone_id in selected_zones:
        if zone_id not in preds:
            continue
        cfg  = ZONES[zone_id]
        risk = preds[zone_id]["risk"]
        wl   = snap.get("zones", {}).get(zone_id, {}).get("water_level", 0)
        map_data.append({
            "zone": zone_id,
            "name": cfg["name"],
            "lat":  cfg["lat"],
            "lon":  cfg["lon"],
            "risk": risk,
            "water_level": wl,
            "population": cfg["population"],
            "level": preds[zone_id]["level"],
        })

    df_map = pd.DataFrame(map_data)

    if not df_map.empty:
        fig_map = go.Figure()
        color_map = {"LOW": "#2ed573", "MODERATE": "#00d4ff",
                     "HIGH": "#ffa502", "CRITICAL": "#ff4757"}

        for _, row in df_map.iterrows():
            color = color_map.get(row["level"], "#888")
            fig_map.add_trace(go.Scattermapbox(
                lat=[row["lat"]], lon=[row["lon"]],
                mode="markers+text",
                marker=dict(
                    size=max(20, row["risk"] * 60),
                    color=color,
                    opacity=0.75,
                ),
                text=[f"{row['name']}<br>Risk: {row['risk']:.0%}<br>WL: {row['water_level']:.2f}m"],
                textposition="top center",
                name=row["name"],
                hovertemplate=(
                    f"<b>{row['name']}</b><br>"
                    f"Risk: {row['risk']:.1%}<br>"
                    f"Water Level: {row['water_level']:.2f}m<br>"
                    f"Population: {row['population']:,}<br>"
                    f"Status: {row['level']}<extra></extra>"
                ),
            ))

        fig_map.update_layout(
            mapbox=dict(
                style="carto-darkmatter",
                center=dict(lat=6.930, lon=79.860),
                zoom=13,
            ),
            paper_bgcolor="#050d1a",
            plot_bgcolor="#050d1a",
            margin=dict(l=0, r=0, t=0, b=0),
            height=380,
            showlegend=False,
        )
        st.plotly_chart(fig_map, use_container_width=True)

    # ── Risk heatmap grid ────────────────────────────────────────────────────
    st.markdown('<div class="section-header">📊 Zone Risk Matrix</div>', unsafe_allow_html=True)

    grid_cols = st.columns(4)
    for i, zone_id in enumerate(selected_zones[:8]):
        if zone_id not in preds:
            continue
        p    = preds[zone_id]
        cfg  = ZONES[zone_id]
        wl   = snap.get("zones", {}).get(zone_id, {}).get("water_level", 0)
        dr   = snap.get("zones", {}).get(zone_id, {}).get("drain_fill", 0)
        lvl  = p["level"]
        badge_cls = f"badge-{lvl.lower()}"
        with grid_cols[i % 4]:
            st.markdown(f"""
            <div style="background:#080f1e;border:1px solid #1e3a5f;border-radius:6px;
                        padding:0.6rem;margin-bottom:0.5rem;">
              <div style="font-size:0.8rem;font-weight:700;color:#c8d8f0">{cfg['name']}</div>
              <div style="font-family:'Space Mono',monospace;font-size:1.4rem;
                          color:{'#ff4757' if lvl=='CRITICAL' else '#ffa502' if lvl=='HIGH'
                                 else '#00d4ff' if lvl=='MODERATE' else '#2ed573'}">
                {p['risk']:.0%}
              </div>
              <span class="badge {badge_cls}">{lvl}</span>
              <div style="font-size:0.72rem;color:#5a7a9f;margin-top:0.3rem">
                💧 {wl:.2f}m &nbsp; 🕳️ drain {dr:.0%}
              </div>
            </div>""", unsafe_allow_html=True)

    # ── Time-series chart ─────────────────────────────────────────────────────
    st.markdown('<div class="section-header">📈 Water Level History</div>',
                unsafe_allow_html=True)

    history_zones = selected_zones[:4]
    fig_ts = go.Figure()
    colors_ts = ["#ff4757", "#ffa502", "#00d4ff", "#2ed573"]

    for idx, zone_id in enumerate(history_zones):
        series = engine.get_history_series(zone_id, "water_level")
        if series:
            fig_ts.add_trace(go.Scatter(
                y=series, mode="lines",
                name=ZONES[zone_id]["name"],
                line=dict(color=colors_ts[idx % 4], width=2),
            ))

    fig_ts.add_hline(y=0.8, line=dict(color="#ffa502", dash="dash", width=1),
                     annotation_text="Impassable threshold (0.8m)",
                     annotation_font_color="#ffa502")
    fig_ts.update_layout(
        paper_bgcolor="#050d1a", plot_bgcolor="#080f1e",
        margin=dict(l=40, r=10, t=10, b=30),
        height=200,
        legend=dict(font=dict(color="#5a7a9f", size=10),
                    bgcolor="#050d1a", bordercolor="#1e3a5f"),
        xaxis=dict(showgrid=False, color="#1e3a5f", title="Ticks"),
        yaxis=dict(showgrid=True, gridcolor="#0d2040",
                   color="#5a7a9f", title="Water Level (m)"),
        font=dict(family="Rajdhani"),
    )
    st.plotly_chart(fig_ts, use_container_width=True)

# ── Right: Cascade Analysis + Actions ────────────────────────────────────────
with col_right:
    # ── Pipeline status (Collect -> Predict -> Understand -> Suggest) ─────────
    st.markdown('<div class="section-header">🧠 Pipeline Status</div>', unsafe_allow_html=True)
    p1, p2, p3 = st.columns(3)
    with p1:
        st.metric("Collect", pipeline.get("sensor_zones", 0), help="Zones reporting sensor data")
    with p2:
        st.metric("Understand", pipeline.get("graph_nodes", 0), help="Knowledge graph nodes")
    with p3:
        st.metric("Suggest", pipeline.get("actions_generated", 0), help="Actions generated this tick")

    method_counts = pipeline.get("prediction_methods", {})
    if method_counts:
        method_text = ", ".join(f"{k}: {v}" for k, v in method_counts.items())
        st.caption(f"Predict methods: {method_text}")

    st.caption(
        f"Graph edges: {pipeline.get('graph_edges', 0)} | "
        f"Failed nodes: {pipeline.get('graph_failed_nodes', 0)} | "
        f"Impacted nodes: {pipeline.get('graph_impacted_nodes', 0)}"
    )

    # ── Cascade chain ─────────────────────────────────────────────────────────
    st.markdown('<div class="section-header">🔗 Cascading Failure Chain</div>',
                unsafe_allow_html=True)

    chain = impact.get("cascade_chain", [])
    if chain:
        rows = []
        seen = set()
        for link in chain[:12]:
            key = (link["from"], link["to"])
            if key in seen:
                continue
            seen.add(key)
            rows.append({
                "Trigger": link["from"],
                "→ Impacted": link["to"],
                "Relation": link["relation"],
                "⚠️": "🔴" if link["critical"] else "🟡",
            })
        df_chain = pd.DataFrame(rows)
        st.dataframe(df_chain, hide_index=True, use_container_width=True,
                     height=180)
    else:
        st.info("No cascading failures detected.")

    # ── Failed/impacted assets ────────────────────────────────────────────────
    fa_list = impact.get("failed_assets", [])
    ia_list = impact.get("impacted_assets", [])
    if fa_list or ia_list:
        st.markdown(f"""
        <div style="display:flex;gap:1rem;margin-bottom:0.8rem">
          <div style="flex:1;background:#0d0f0f;border:1px solid #ff475740;
                      border-radius:6px;padding:0.5rem">
            <div style="font-size:0.7rem;color:#ff4757;letter-spacing:0.1em">FAILED</div>
            {"".join(f'<div style="font-size:0.8rem;color:#ff4757">⚡ {a}</div>' for a in fa_list)}
          </div>
          <div style="flex:1;background:#0d0f0f;border:1px solid #ffa50240;
                      border-radius:6px;padding:0.5rem">
            <div style="font-size:0.7rem;color:#ffa502;letter-spacing:0.1em">IMPACTED</div>
            {"".join(f'<div style="font-size:0.8rem;color:#ffa502">⚠️ {a}</div>' for a in ia_list[:6])}
          </div>
        </div>""", unsafe_allow_html=True)

    # ── Actions panel ─────────────────────────────────────────────────────────
    st.markdown('<div class="section-header">⚡ Action Recommendations</div>',
                unsafe_allow_html=True)

    if not actions:
        st.success("✅ No actions required — city conditions nominal.")
    else:
        # Filter tabs
        tab_all, tab_crit, tab_deploy, tab_route = st.tabs(
            [f"All ({len(actions)})", "🔴 Critical",
             "🚨 Deploy", "🔄 Routes"])

        def render_actions(action_list):
            for a in action_list[:15]:
                p    = a["priority"]
                cls  = f"p{min(p, 4)}"
                icon = {"CLOSE_ROAD":"🚧","REROUTE":"🔄","DEPLOY_TEAM":"🚨",
                        "ALERT":"📢","EVACUATE":"🏃"}.get(a["type"], "•")
                route_str = ""
                if a.get("route"):
                    route_str = f'<div style="font-size:0.72rem;color:#00d4ff;margin-top:0.2rem">→ {" → ".join(a["route"])}</div>'
                st.markdown(f"""
                <div class="action-card {cls}">
                  <div class="action-card-title">{icon} {a['description']}</div>
                  <div class="action-card-rationale">{a['rationale']}</div>
                  {route_str}
                </div>""", unsafe_allow_html=True)

        with tab_all:
            render_actions(actions)
        with tab_crit:
            crit = [a for a in actions if a["priority"] == 1]
            render_actions(crit) if crit else st.success("No critical actions.")
        with tab_deploy:
            dep = [a for a in actions if a["type"] == "DEPLOY_TEAM"]
            render_actions(dep) if dep else st.info("No deployments required.")
        with tab_route:
            rt = [a for a in actions if a["type"] in ("REROUTE", "CLOSE_ROAD")]
            render_actions(rt) if rt else st.info("All routes clear.")

# ── Bottom: Risk radar + Action type breakdown ────────────────────────────────
st.divider()
col_radar, col_bar, col_vehicles = st.columns([2, 2, 1])

with col_radar:
    st.markdown('<div class="section-header">🎯 Zone Risk Radar</div>', unsafe_allow_html=True)
    zone_names = [ZONES[z]["name"] for z in selected_zones if z in preds]
    risk_vals  = [preds[z]["risk"]  for z in selected_zones if z in preds]

    if zone_names:
        fig_radar = go.Figure(go.Scatterpolar(
            r=risk_vals + [risk_vals[0]],
            theta=zone_names + [zone_names[0]],
            fill="toself",
            fillcolor="rgba(0,212,255,0.1)",
            line=dict(color="#00d4ff", width=2),
        ))
        fig_radar.update_layout(
            polar=dict(
                bgcolor="#080f1e",
                radialaxis=dict(range=[0, 1], color="#5a7a9f",
                                gridcolor="#1e3a5f"),
                angularaxis=dict(color="#5a7a9f", gridcolor="#1e3a5f"),
            ),
            paper_bgcolor="#050d1a",
            font=dict(color="#c8d8f0", family="Rajdhani"),
            margin=dict(l=40, r=40, t=20, b=20),
            height=250,
            showlegend=False,
        )
        st.plotly_chart(fig_radar, use_container_width=True)

with col_bar:
    st.markdown('<div class="section-header">📋 Action Breakdown</div>', unsafe_allow_html=True)
    summary = state.get("action_summary", {}).get("by_type", {})
    if summary:
        fig_bar = go.Figure(go.Bar(
            x=list(summary.values()),
            y=list(summary.keys()),
            orientation="h",
            marker=dict(
                color=["#ff4757","#ffa502","#00d4ff","#2ed573","#a29bfe"],
            ),
            text=list(summary.values()),
            textposition="outside",
            textfont=dict(color="#c8d8f0"),
        ))
        fig_bar.update_layout(
            paper_bgcolor="#050d1a", plot_bgcolor="#080f1e",
            margin=dict(l=10, r=40, t=10, b=10),
            height=250,
            xaxis=dict(showgrid=False, color="#1e3a5f"),
            yaxis=dict(color="#5a7a9f"),
            font=dict(family="Rajdhani", color="#c8d8f0"),
        )
        st.plotly_chart(fig_bar, use_container_width=True)
    else:
        st.info("No actions yet.")

with col_vehicles:
    st.markdown('<div class="section-header">🚨 Fleet</div>', unsafe_allow_html=True)
    for v_id, v_cfg in VEHICLES.items():
        icon = {"ambulance":"🚑","rescue_boat":"🚤","fire_truck":"🚒"}.get(v_cfg["type"],"🚗")
        st.markdown(f"""
        <div style="background:#080f1e;border:1px solid #1e3a5f;border-radius:5px;
                    padding:0.4rem 0.6rem;margin-bottom:0.4rem;font-size:0.8rem;">
          {icon} <b>{v_id}</b><br>
          <span style="color:#5a7a9f">{v_cfg['type'].replace('_',' ').title()}</span><br>
          <span style="color:#2ed573">● Available</span>
        </div>""", unsafe_allow_html=True)

# ── Auto-refresh ──────────────────────────────────────────────────────────────
time.sleep(refresh_rate)
st.rerun()
