import os
import json
from pathlib import Path
import streamlit as st
import folium
from streamlit_folium import st_folium
import pandas as pd
import datetime

from database.db import (
    init_db,
    seed_resources,
    seed_users,
    authenticate_user,
    create_user,
    get_emergencies,
    get_emergency_by_id,
    get_resources,
    get_available_resources,
    get_assignments,
    get_sos_alerts,
    update_sos_status,
    create_emergency,
    create_sos_alert,
    update_emergency_status,
    update_resource_status,
    reset_or_release_emergency,
    reset_all_resources,
    add_resource,
    get_dashboard_stats,
    ensure_local_resources_near,
    get_db_backend_info,
    test_supabase_connection,
    update_user_credentials
)
from backend.priority import calculate_priority
from backend.llm import analyze_emergency
from backend.allocation import allocate_resources, allocate_concurrent_emergencies
from backend.benchmark import run_full_benchmark_and_calibration
from backend.dataset import (
    generate_synthetic_dataset,
    build_supabase_seed_sql,
    seed_synthetic_dataset_to_db,
)
from backend.distance import calculate_distance
from backend.assistant import chat_with_assistant
from backend.location import (
    geocode_location,
    search_locations,
    reverse_geocode,
    detect_current_location,
    extract_location_from_text
)


# Optional quick location shortcuts (AERAS supports ANY location worldwide via live detection)
PRESET_LOCATIONS = {
    "Chennai, Tamil Nadu": {"lat": 13.0827, "lon": 80.2707},
    "Tambaram, Chennai": {"lat": 12.9250, "lon": 80.1000},
    "Coimbatore, Tamil Nadu": {"lat": 11.0168, "lon": 76.9558},
    "Madurai, Tamil Nadu": {"lat": 9.9252, "lon": 78.1198},
    "Tiruchirappalli, Tamil Nadu": {"lat": 10.7905, "lon": 78.7047},
    "Bengaluru, Karnataka": {"lat": 12.9716, "lon": 77.5946},
    "Mysuru, Karnataka": {"lat": 12.2958, "lon": 76.6394},
    "Hyderabad, Telangana": {"lat": 17.3850, "lon": 78.4867},
    "Visakhapatnam, Andhra Pradesh": {"lat": 17.6868, "lon": 83.2185},
    "Kochi, Kerala": {"lat": 9.9312, "lon": 76.2673},
    "Thiruvananthapuram, Kerala": {"lat": 8.5241, "lon": 76.9366},
    "Mumbai, Maharashtra": {"lat": 19.0760, "lon": 72.8777},
    "Pune, Maharashtra": {"lat": 18.5204, "lon": 73.8567},
    "Nagpur, Maharashtra": {"lat": 21.1458, "lon": 79.0882},
    "Ahmedabad, Gujarat": {"lat": 23.0225, "lon": 72.5714},
    "Surat, Gujarat": {"lat": 21.1702, "lon": 72.8311},
    "Panaji, Goa": {"lat": 15.4909, "lon": 73.8278},
    "New Delhi, India": {"lat": 28.6139, "lon": 77.2090},
    "Jaipur, Rajasthan": {"lat": 26.9124, "lon": 75.7873},
    "Lucknow, Uttar Pradesh": {"lat": 26.8467, "lon": 80.9462},
    "Varanasi, Uttar Pradesh": {"lat": 25.3176, "lon": 82.9739},
    "Chandigarh, Punjab": {"lat": 30.7333, "lon": 76.7794},
    "Dehradun, Uttarakhand": {"lat": 30.3165, "lon": 78.0322},
    "Srinagar, Jammu & Kashmir": {"lat": 34.0837, "lon": 74.7973},
    "Bhopal, Madhya Pradesh": {"lat": 23.2599, "lon": 77.4126},
    "Indore, Madhya Pradesh": {"lat": 22.7196, "lon": 75.8577},
    "Raipur, Chhattisgarh": {"lat": 21.2514, "lon": 81.6296},
    "Patna, Bihar": {"lat": 25.5941, "lon": 85.1376},
    "Ranchi, Jharkhand": {"lat": 23.3441, "lon": 85.3096},
    "Kolkata, West Bengal": {"lat": 22.5726, "lon": 88.3639},
    "Bhubaneswar, Odisha": {"lat": 20.2961, "lon": 85.8245},
    "Guwahati, Assam": {"lat": 26.1445, "lon": 91.7362},
    "Custom Location": {"lat": 20.5937, "lon": 78.9629}
}


# Advanced Aerospace Command Center CSS — Glassmorphism + Neon Accent Design System
COMMAND_CENTER_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800;900&family=JetBrains+Mono:wght@400;500;600;700;800&display=swap');

/* ═══════════════ GLOBAL FOUNDATION ═══════════════ */
.stApp {
    background: #030712 !important;
    color: #f1f5f9 !important;
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
}

/* Subtle grid/noise texture overlay */
.stApp::before {
    content: '';
    position: fixed; top: 0; left: 0; right: 0; bottom: 0;
    background-image:
        radial-gradient(ellipse 80% 50% at 50% -20%, rgba(6, 182, 212, 0.06), transparent),
        radial-gradient(ellipse 60% 40% at 80% 100%, rgba(139, 92, 246, 0.04), transparent);
    pointer-events: none; z-index: 0;
}

/* ═══════════════ ANIMATIONS ═══════════════ */
@keyframes pulse-glow {
    0%, 100% { opacity: 1; transform: scale(1); }
    50% { opacity: 0.7; transform: scale(1.15); }
}
@keyframes gradient-shift {
    0% { background-position: 0% 50%; }
    50% { background-position: 100% 50%; }
    100% { background-position: 0% 50%; }
}
@keyframes scan-line {
    0% { transform: translateX(-100%); opacity: 0; }
    50% { opacity: 0.6; }
    100% { transform: translateX(100%); opacity: 0; }
}
@keyframes border-glow {
    0%, 100% { border-color: rgba(6, 182, 212, 0.25); box-shadow: 0 0 15px rgba(6, 182, 212, 0.05); }
    50% { border-color: rgba(6, 182, 212, 0.5); box-shadow: 0 0 25px rgba(6, 182, 212, 0.12); }
}
@keyframes shimmer {
    0% { background-position: -200% 0; }
    100% { background-position: 200% 0; }
}

/* ═══════════════ GLASS CARD SYSTEM ═══════════════ */
.glass-card {
    background: rgba(15, 23, 42, 0.65);
    backdrop-filter: blur(20px);
    -webkit-backdrop-filter: blur(20px);
    border: 1px solid rgba(148, 163, 184, 0.08);
    border-radius: 16px;
    padding: 20px;
    margin-bottom: 14px;
    transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
    position: relative;
    overflow: hidden;
}
.glass-card:hover {
    border-color: rgba(6, 182, 212, 0.2);
    transform: translateY(-2px);
    box-shadow: 0 12px 40px rgba(0, 0, 0, 0.4), 0 0 20px rgba(6, 182, 212, 0.06);
}

/* Legacy .command-card alias for backward compatibility */
.command-card {
    background: rgba(15, 23, 42, 0.65);
    backdrop-filter: blur(20px);
    -webkit-backdrop-filter: blur(20px);
    border: 1px solid rgba(148, 163, 184, 0.08);
    border-radius: 16px;
    padding: 20px;
    margin-bottom: 14px;
    transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
    position: relative;
    overflow: hidden;
}
.command-card:hover {
    border-color: rgba(6, 182, 212, 0.2);
    transform: translateY(-2px);
    box-shadow: 0 12px 40px rgba(0, 0, 0, 0.4), 0 0 20px rgba(6, 182, 212, 0.06);
}

/* Accent-bordered glass card */
.glass-card-accent {
    background: rgba(15, 23, 42, 0.65);
    backdrop-filter: blur(20px);
    border: 1px solid rgba(148, 163, 184, 0.08);
    border-left: 3px solid #06b6d4;
    border-radius: 16px;
    padding: 18px 20px;
    margin-bottom: 14px;
    transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
}

/* ═══════════════ KPI / METRIC CARDS ═══════════════ */
.kpi-card {
    background: rgba(15, 23, 42, 0.7);
    backdrop-filter: blur(16px);
    border: 1px solid rgba(148, 163, 184, 0.06);
    border-radius: 14px;
    padding: 16px 14px;
    text-align: center;
    position: relative;
    overflow: hidden;
    transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
}
.kpi-card::before {
    content: '';
    position: absolute; top: 0; left: 0; right: 0; height: 3px;
    background: linear-gradient(90deg, var(--accent, #06b6d4), transparent);
}
.kpi-card:hover {
    transform: translateY(-3px);
    box-shadow: 0 8px 30px rgba(0,0,0,0.35);
    border-color: rgba(148, 163, 184, 0.12);
}

.kpi-val {
    font-family: 'JetBrains Mono', monospace;
    font-size: 28px;
    font-weight: 800;
    color: #ffffff;
    margin: 6px 0 2px;
    letter-spacing: -0.5px;
    text-shadow: 0 0 20px rgba(255,255,255,0.08);
}

.kpi-label {
    font-family: 'Inter', sans-serif;
    font-size: 10px;
    font-weight: 700;
    text-transform: uppercase;
    color: #64748b;
    letter-spacing: 1.5px;
}

.kpi-sub {
    font-family: 'JetBrains Mono', monospace;
    font-size: 10px;
    color: #10b981;
    font-weight: 600;
    margin-top: 4px;
}

/* Metric card with left icon strip */
.metric-strip {
    display: flex; align-items: center; gap: 14px;
    background: rgba(15, 23, 42, 0.6);
    backdrop-filter: blur(16px);
    border: 1px solid rgba(148, 163, 184, 0.06);
    border-radius: 14px;
    padding: 16px;
    transition: all 0.3s ease;
}
.metric-strip:hover { border-color: rgba(6, 182, 212, 0.15); }
.metric-strip .m-icon {
    font-size: 28px;
    width: 48px; height: 48px;
    display: flex; align-items: center; justify-content: center;
    border-radius: 12px;
    background: rgba(6, 182, 212, 0.08);
    flex-shrink: 0;
}
.metric-strip .m-data { flex: 1; }
.metric-strip .m-data .m-value {
    font-family: 'JetBrains Mono', monospace;
    font-size: 22px; font-weight: 800; color: #f1f5f9;
}
.metric-strip .m-data .m-label {
    font-size: 10px; font-weight: 700; text-transform: uppercase;
    color: #64748b; letter-spacing: 1.5px;
}

/* ═══════════════ BADGES ═══════════════ */
.badge-live {
    background: #ef4444;
    color: #ffffff;
    padding: 3px 10px;
    border-radius: 6px;
    font-family: 'JetBrains Mono', monospace;
    font-size: 9px;
    font-weight: 800;
    letter-spacing: 1.5px;
    display: inline-flex; align-items: center; gap: 5px;
    animation: border-glow 2s ease-in-out infinite;
    box-shadow: 0 0 12px rgba(239, 68, 68, 0.3);
}
.badge-live::before {
    content: '';
    width: 6px; height: 6px;
    border-radius: 50%;
    background: #ffffff;
    animation: pulse-glow 1.5s ease-in-out infinite;
}

.badge-ai {
    background: linear-gradient(135deg, #06b6d4, #10b981);
    color: #030712;
    padding: 3px 10px;
    border-radius: 6px;
    font-family: 'JetBrains Mono', monospace;
    font-size: 9px;
    font-weight: 800;
    letter-spacing: 1px;
    display: inline-block;
}

.badge-secure {
    background: rgba(6, 182, 212, 0.08);
    color: #06b6d4;
    border: 1px solid rgba(6, 182, 212, 0.3);
    padding: 3px 10px;
    border-radius: 6px;
    font-family: 'JetBrains Mono', monospace;
    font-size: 9px;
    font-weight: 700;
    letter-spacing: 1px;
}

.badge-online {
    background: rgba(16, 185, 129, 0.1);
    color: #10b981;
    border: 1px solid rgba(16, 185, 129, 0.25);
    padding: 3px 10px;
    border-radius: 6px;
    font-family: 'JetBrains Mono', monospace;
    font-size: 9px;
    font-weight: 700;
    letter-spacing: 1px;
    display: inline-flex; align-items: center; gap: 5px;
}
.badge-online::before {
    content: '';
    width: 6px; height: 6px;
    border-radius: 50%;
    background: #10b981;
    box-shadow: 0 0 8px rgba(16, 185, 129, 0.5);
    animation: pulse-glow 2s ease-in-out infinite;
}

.badge-status {
    padding: 3px 10px;
    border-radius: 6px;
    font-family: 'JetBrains Mono', monospace;
    font-size: 9px;
    font-weight: 700;
    letter-spacing: 1px;
    display: inline-block;
}
.badge-pass {
    background: rgba(16, 185, 129, 0.1);
    color: #10b981;
    border: 1px solid rgba(16, 185, 129, 0.25);
}
.badge-fail {
    background: rgba(239, 68, 68, 0.1);
    color: #ef4444;
    border: 1px solid rgba(239, 68, 68, 0.25);
    box-shadow: 0 0 10px rgba(239, 68, 68, 0.1);
}

/* ═══════════════ RADAR & DISPATCH ═══════════════ */
.radar-display {
    background: radial-gradient(ellipse at center, rgba(6, 182, 212, 0.04) 0%, rgba(3, 7, 18, 0.9) 70%);
    border: 1px solid rgba(6, 182, 212, 0.15);
    border-radius: 14px;
    padding: 20px;
    text-align: center;
    position: relative;
    overflow: hidden;
}
.radar-display::after {
    content: '';
    position: absolute;
    top: 0; left: 0; right: 0; height: 1px;
    background: linear-gradient(90deg, transparent, rgba(6, 182, 212, 0.4), transparent);
    animation: scan-line 4s linear infinite;
}

/* ═══════════════ CHANNEL / COMMS CARDS ═══════════════ */
.channel-box {
    background: rgba(15, 23, 42, 0.5);
    border: 1px solid rgba(148, 163, 184, 0.06);
    border-radius: 10px;
    padding: 12px 16px;
    margin-bottom: 8px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    transition: all 0.2s ease;
}
.channel-box:hover {
    background: rgba(15, 23, 42, 0.7);
    border-color: rgba(6, 182, 212, 0.12);
}

/* ═══════════════ TELEMETRY BAR ═══════════════ */
.telemetry-bar {
    background: rgba(15, 23, 42, 0.5);
    backdrop-filter: blur(16px);
    border: 1px solid rgba(148, 163, 184, 0.06);
    border-radius: 12px;
    padding: 12px 20px;
    font-family: 'JetBrains Mono', monospace;
    font-size: 11px;
    font-weight: 600;
    display: flex;
    justify-content: space-around;
    color: #64748b;
    margin-top: 20px;
    position: relative;
    overflow: hidden;
}
.telemetry-bar::before {
    content: '';
    position: absolute;
    top: 0; left: 0; right: 0; height: 1px;
    background: linear-gradient(90deg, transparent, rgba(6, 182, 212, 0.3), rgba(139, 92, 246, 0.3), transparent);
    animation: shimmer 6s ease-in-out infinite;
    background-size: 200% 100%;
}

/* ═══════════════ DIAGNOSTIC RESULT CARDS ═══════════════ */
.diag-card {
    background: rgba(15, 23, 42, 0.5);
    backdrop-filter: blur(12px);
    border: 1px solid rgba(148, 163, 184, 0.06);
    border-radius: 12px;
    padding: 14px 18px;
    margin-bottom: 10px;
    display: flex;
    align-items: center;
    gap: 14px;
    transition: all 0.2s ease;
}
.diag-card:hover {
    border-color: rgba(148, 163, 184, 0.12);
    background: rgba(15, 23, 42, 0.65);
}
.diag-card.pass { border-left: 3px solid #10b981; }
.diag-card.fail { border-left: 3px solid #ef4444; box-shadow: 0 0 15px rgba(239, 68, 68, 0.06); }
.diag-icon { font-size: 20px; flex-shrink: 0; }
.diag-body { flex: 1; }
.diag-title { font-weight: 700; font-size: 13px; color: #f1f5f9; }
.diag-detail { font-family: 'JetBrains Mono', monospace; font-size: 11px; color: #64748b; margin-top: 2px; word-break: break-all; }

/* ═══════════════ DATA LAYER STATUS CARDS ═══════════════ */
.dl-card {
    background: rgba(15, 23, 42, 0.6);
    backdrop-filter: blur(16px);
    border: 1px solid rgba(148, 163, 184, 0.06);
    border-radius: 14px;
    padding: 20px 16px;
    text-align: center;
    transition: all 0.3s ease;
}
.dl-card:hover { border-color: rgba(6, 182, 212, 0.15); transform: translateY(-2px); }
.dl-icon { font-size: 32px; margin-bottom: 8px; }
.dl-value {
    font-family: 'JetBrains Mono', monospace;
    font-size: 18px; font-weight: 800; color: #f1f5f9;
    margin-bottom: 2px;
}
.dl-label { font-size: 10px; font-weight: 700; text-transform: uppercase; color: #64748b; letter-spacing: 1.2px; }
.dl-sub { font-size: 10px; color: #06b6d4; margin-top: 4px; }

/* ═══════════════ INCIDENT FEED CARDS ═══════════════ */
.incident-card {
    background: rgba(15, 23, 42, 0.55);
    backdrop-filter: blur(12px);
    border: 1px solid rgba(148, 163, 184, 0.06);
    border-radius: 12px;
    padding: 12px 16px;
    margin-bottom: 10px;
    transition: all 0.25s ease;
}
.incident-card:hover {
    background: rgba(15, 23, 42, 0.75);
    border-color: rgba(148, 163, 184, 0.1);
}
.incident-card.critical { border-left: 3px solid #ef4444; }
.incident-card.high { border-left: 3px solid #f59e0b; }
.incident-card.medium { border-left: 3px solid #06b6d4; }
.incident-card.low { border-left: 3px solid #10b981; }

/* ═══════════════ HEADER SCAN LINE ═══════════════ */
.header-scan {
    height: 2px;
    background: linear-gradient(90deg, transparent, #06b6d4, #8b5cf6, transparent);
    background-size: 200% 100%;
    animation: shimmer 4s ease-in-out infinite;
    border-radius: 2px;
    margin: 10px 0 18px;
}

/* ═══════════════ SIDEBAR STYLING ═══════════════ */
section[data-testid="stSidebar"] {
    background: rgba(3, 7, 18, 0.95) !important;
    border-right: 1px solid rgba(148, 163, 184, 0.06) !important;
}
section[data-testid="stSidebar"] .stRadio > div > label {
    color: #94a3b8 !important;
    font-size: 13px !important;
    font-weight: 500 !important;
    transition: color 0.2s ease;
}
section[data-testid="stSidebar"] .stRadio > div > label:hover {
    color: #f1f5f9 !important;
}

/* ═══════════════ WIDGET OVERRIDES ═══════════════ */
[data-testid="stWidgetLabel"] p,
.stTextInput label, .stNumberInput label, .stTextArea label,
.stSelectbox label, .stSlider label, .stCheckbox label, .stRadio label {
    color: #e2e8f0 !important;
    font-weight: 600 !important;
}

.stTextInput input, .stNumberInput input, .stTextArea textarea {
    background: rgba(15, 23, 42, 0.88) !important;
    border: 1px solid rgba(148, 163, 184, 0.22) !important;
    border-radius: 10px !important;
    color: #f8fafc !important;
    font-family: 'Inter', sans-serif !important;
}
.stTextInput input::placeholder, .stTextArea textarea::placeholder {
    color: #94a3b8 !important;
    opacity: 1 !important;
}
.stTextInput input:focus, .stNumberInput input:focus, .stTextArea textarea:focus {
    border-color: rgba(6, 182, 212, 0.6) !important;
    box-shadow: 0 0 0 3px rgba(6, 182, 212, 0.14) !important;
}

[data-testid="stForm"] {
    background: rgba(15, 23, 42, 0.45) !important;
    border: 1px solid rgba(148, 163, 184, 0.15) !important;
    border-radius: 14px !important;
    padding: 18px !important;
}

/* Primary buttons */
.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"] {
    background: linear-gradient(135deg, #06b6d4, #0891b2) !important;
    border: none !important;
    border-radius: 10px !important;
    color: #ffffff !important;
    font-family: 'Inter', sans-serif !important;
    font-weight: 700 !important;
    letter-spacing: 0.3px;
    transition: all 0.3s ease !important;
    box-shadow: 0 4px 15px rgba(6, 182, 212, 0.2) !important;
}
.stButton > button[kind="primary"]:hover, .stFormSubmitButton > button[kind="primary"]:hover {
    transform: translateY(-1px) !important;
    box-shadow: 0 6px 25px rgba(6, 182, 212, 0.35) !important;
}

/* Secondary buttons (including non-primary form submit buttons) */
.stButton > button:not([kind="primary"]),
.stFormSubmitButton > button:not([kind="primary"]) {
    background: rgba(15, 23, 42, 0.85) !important;
    border: 1px solid rgba(56, 189, 248, 0.28) !important;
    border-radius: 10px !important;
    color: #f1f5f9 !important;
    font-family: 'Inter', sans-serif !important;
    font-weight: 600 !important;
    transition: all 0.3s ease !important;
}
.stButton > button:not([kind="primary"]):hover,
.stFormSubmitButton > button:not([kind="primary"]):hover {
    border-color: rgba(6, 182, 212, 0.55) !important;
    color: #ffffff !important;
    background: rgba(30, 41, 59, 0.95) !important;
}

/* Alert overrides */
.stAlert {
    background: rgba(15, 23, 42, 0.7) !important;
    backdrop-filter: blur(8px) !important;
    border-radius: 12px !important;
    border: 1px solid rgba(148, 163, 184, 0.14) !important;
    color: #f1f5f9 !important;
}

/* Dataframe styling */
.stDataFrame {
    border-radius: 12px !important;
    overflow: hidden;
}

/* Tabs */
.stTabs [data-baseweb="tab-list"] {
    gap: 8px;
}
.stTabs [data-baseweb="tab"] {
    background: rgba(15, 23, 42, 0.7) !important;
    border-radius: 8px !important;
    color: #cbd5e1 !important;
    font-weight: 600 !important;
    padding: 8px 14px !important;
}
.stTabs [aria-selected="true"] {
    background: rgba(6, 182, 212, 0.18) !important;
    color: #38bdf8 !important;
}

/* Expander */
.streamlit-expanderHeader {
    background: rgba(15, 23, 42, 0.4) !important;
    border-radius: 10px !important;
    font-weight: 600 !important;
}

/* Metric widget override */
[data-testid="stMetric"] {
    background: rgba(15, 23, 42, 0.5);
    backdrop-filter: blur(12px);
    border: 1px solid rgba(148, 163, 184, 0.06);
    border-radius: 12px;
    padding: 14px;
}
[data-testid="stMetricValue"] {
    font-family: 'JetBrains Mono', monospace !important;
    font-weight: 800 !important;
}
[data-testid="stMetricLabel"] {
    font-family: 'Inter', sans-serif !important;
    text-transform: uppercase !important;
    letter-spacing: 1px !important;
    font-size: 10px !important;
    color: #64748b !important;
}

/* ═══════════════ UTILITY CLASSES ═══════════════ */
.text-mono { font-family: 'JetBrains Mono', monospace; }
.text-muted { color: #64748b; }
.text-accent { color: #06b6d4; }
.text-sm { font-size: 11px; }
.text-xs { font-size: 10px; }
.glow-cyan { text-shadow: 0 0 15px rgba(6, 182, 212, 0.3); }

/* ═══════════════ COLORFUL EMERGENCY TOY ═══════════════ */
@keyframes toy-float {
    0%, 100% { transform: translateY(0) rotate(-1deg); }
    50% { transform: translateY(-8px) rotate(2deg); }
}
@keyframes toy-wave {
    0%, 100% { transform: translateY(0) rotate(-1deg); }
    35% { transform: translateY(-7px) rotate(-5deg); }
    70% { transform: translateY(-7px) rotate(5deg); }
}
@keyframes toy-glow {
    0%, 100% { filter: drop-shadow(0 12px 18px rgba(14, 165, 233, 0.22)); }
    50% { filter: drop-shadow(0 18px 26px rgba(14, 165, 233, 0.38)); }
}
@keyframes bubble-pop {
    0%, 100% { transform: scale(1); }
    50% { transform: scale(1.035); }
}
button[data-testid="stPopoverButton"] {
    position: fixed !important;
    right: 28px !important;
    bottom: 24px !important;
    z-index: 999999 !important;
    width: 92px !important;
    height: 92px !important;
    min-height: 92px !important;
    border: 3px solid #ffffff !important;
    border-radius: 50% !important;
    background: transparent !important;
    color: transparent !important;
    padding: 0 !important;
    box-shadow: 0 14px 34px rgba(14, 165, 233, 0.32), 0 0 0 7px rgba(34, 211, 238, 0.10) !important;
    overflow: visible !important;
    animation: toy-float 3.2s ease-in-out infinite;
}
button[data-testid="stPopoverButton"]::before,
button[data-testid="stPopoverButton"]::after {
    display: none !important;
}
.toy-character {
    position: fixed;
    right: 28px;
    bottom: 24px;
    z-index: 999997;
    width: 92px;
    height: 92px;
    pointer-events: none;
    border-radius: 50%;
    filter: drop-shadow(0 14px 18px rgba(37, 99, 235, 0.22));
    animation: toy-float 3.2s ease-in-out infinite;
}
.toy-character svg { width: 92px; height: 92px; border-radius: 50%; }
.floating-toy-greeting {
    position: fixed;
    right: 124px;
    bottom: 116px;
    z-index: 999998;
    min-width: 170px;
    max-width: 210px;
    padding: 12px 18px;
    border: 2px solid #c9f5f4;
    border-radius: 28px 28px 28px 8px;
    background: rgba(248, 255, 255, 0.98);
    color: #16b9ad;
    font-family: 'Inter', sans-serif;
    font-size: 17px;
    font-weight: 800;
    text-align: center;
    box-shadow: 0 12px 28px rgba(15, 23, 42, 0.16);
    pointer-events: none;
    animation: bubble-pop 2.8s ease-in-out infinite;
}
.floating-toy-greeting::after {
    content: "";
    position: absolute;
    right: -2px;
    bottom: -10px;
    width: 18px;
    height: 18px;
    background: rgba(248, 255, 255, 0.98);
    border-right: 2px solid #c9f5f4;
    border-bottom: 2px solid #c9f5f4;
    transform: skew(-25deg);
}
button[data-testid="stPopoverButton"] [data-testid="stMarkdownContainer"],
button[data-testid="stPopoverButton"] [data-testid="stIconMaterial"] {
    display: none !important;
}
button[data-testid="stPopoverButton"]:hover,
button[data-testid="stPopoverButton"][aria-expanded="true"] {
    animation: toy-wave 700ms ease-in-out 1, toy-glow 2.8s ease-in-out infinite !important;
    filter: brightness(1.06);
}
div[role="dialog"][aria-label="Emergency AI Bot"] {
    right: 24px !important;
    bottom: 108px !important;
    width: 370px !important;
    max-width: calc(100vw - 28px) !important;
    border: 1px solid rgba(103, 232, 249, 0.28) !important;
    border-radius: 22px !important;
    background: rgba(15, 23, 42, 0.98) !important;
    box-shadow: 0 22px 70px rgba(0, 0, 0, 0.58), 0 0 0 6px rgba(34, 211, 238, 0.05) !important;
}
div[role="dialog"][aria-label="Emergency AI Bot"] h3 {
    color: #ecfeff !important;
    text-align: left;
}
div[role="dialog"][aria-label="Emergency AI Bot"] [data-testid="stChatInput"] {
    border-radius: 18px !important;
}
@media (max-width: 640px) {
    button[data-testid="stPopoverButton"] {
        right: 8px !important;
        bottom: 10px !important;
        transform: scale(0.78);
        transform-origin: bottom right;
    }
    .toy-character {
        right: 12px;
        bottom: 14px;
        transform: scale(0.82);
        transform-origin: bottom right;
    }
    .floating-toy-greeting {
        right: 92px;
        bottom: 104px;
        min-width: 150px;
        font-size: 15px;
    }
    div[role="dialog"][aria-label="Emergency AI Bot"] {
        right: 14px !important;
        bottom: 92px !important;
    }
}
</style>
"""


def render_map(emergencies, resources, assignments=None, focus_coords=None):
    """Render interactive Folium map with Dual Street & Satellite layers and dynamic dispatch framing."""
    active = [e for e in (emergencies or []) if e.get("status") in ["PENDING", "DISPATCHED"]]

    center_lat, center_lon = 12.9350, 80.1200
    if focus_coords and focus_coords[0] is not None and focus_coords[1] is not None:
        center_lat, center_lon = float(focus_coords[0]), float(focus_coords[1])
    elif active:
        center_lat = float(active[0]["latitude"])
        center_lon = float(active[0]["longitude"])
    elif resources:
        center_lat = float(resources[0]["latitude"])
        center_lon = float(resources[0]["longitude"])

    m = folium.Map(location=[center_lat, center_lon], zoom_start=13 if focus_coords else 12, tiles=None)

    # Layer 1: Tactical Street Map
    folium.TileLayer(
        tiles="OpenStreetMap",
        name="Tactical Street Map"
    ).add_to(m)

    # Layer 2: Satellite Aerial Imagery
    folium.TileLayer(
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        attr="Esri World Imagery",
        name="Satellite Aerial GIS"
    ).add_to(m)

    bounds_points = []

    # Resource markers
    for res in resources:
        status = res.get("status", "AVAILABLE")
        color = "green" if status == "AVAILABLE" else ("red" if status == "DISPATCHED" else "gray")
        icon_name = "medkit" if "amb" in res.get("resource_name", "").lower() else "wrench"

        popup_html = f"""
        <b>{res.get('resource_name', 'Resource')}</b><br>
        Type: {res.get('resource_type', 'Unit')}<br>
        Status: <b>{status}</b><br>
        Location: {res.get('location', 'N/A')}<br>
        Speed: {res.get('speed', 40)} km/h
        """
        folium.Marker(
            location=[res["latitude"], res["longitude"]],
            popup=folium.Popup(popup_html, max_width=250),
            tooltip=f"[{status}] {res.get('resource_name')} ({res.get('resource_type')})",
            icon=folium.Icon(color=color, icon=icon_name, prefix="fa")
        ).add_to(m)

        if focus_coords:
            if abs(res["latitude"] - center_lat) <= 0.6 and abs(res["longitude"] - center_lon) <= 0.6:
                bounds_points.append([res["latitude"], res["longitude"]])
        elif not active:
            if abs(res["latitude"] - center_lat) <= 1.0 and abs(res["longitude"] - center_lon) <= 1.0:
                bounds_points.append([res["latitude"], res["longitude"]])

    # Emergency markers
    priority_colors = {
        "Critical": "#d9534f",
        "High": "#f0ad4e",
        "Medium": "#0275d8",
        "Low": "#5cb85c"
    }

    for em in emergencies:
        if em.get("status") == "RESOLVED":
            continue
        p_score = em.get("priority_score", 0)
        classification = em.get("classification", "Medium")
        marker_color = priority_colors.get(classification, "#0275d8")

        popup_html = f"""
        <b>Incident #{em.get('id')}: {em.get('emergency_type')}</b><br>
        <b>Priority:</b> {classification} ({p_score}/100)<br>
        <b>Victims:</b> {em.get('victim_count', 0)} | <b>Severity:</b> {em.get('severity', 1)}/5<br>
        <b>Status:</b> {em.get('status', 'PENDING')}<br>
        <b>Location:</b> {em.get('location', '')}<br>
        <p>{em.get('description', '')}</p>
        """

        folium.CircleMarker(
            location=[em["latitude"], em["longitude"]],
            radius=11 if classification == "Critical" else 9,
            popup=folium.Popup(popup_html, max_width=300),
            tooltip=f"⚠️ Incident #{em.get('id')} - {classification} ({em.get('emergency_type')})",
            color=marker_color,
            fill=True,
            fill_color=marker_color,
            fill_opacity=0.85
        ).add_to(m)

        if focus_coords:
            if abs(em["latitude"] - center_lat) <= 0.6 and abs(em["longitude"] - center_lon) <= 0.6:
                bounds_points.append([em["latitude"], em["longitude"]])
        else:
            bounds_points.append([em["latitude"], em["longitude"]])

    # Dispatch Route Polylines
    if assignments:
        for a in assignments:
            if a.get("status") == "ASSIGNED":
                em = next((e for e in emergencies if e.get("id") == a.get("emergency_id")), None)
                res = next((r for r in resources if r.get("id") == a.get("resource_id")), None)
                if em and res and em.get("status") in ["PENDING", "DISPATCHED"]:
                    folium.PolyLine(
                        locations=[[res["latitude"], res["longitude"]], [em["latitude"], em["longitude"]]],
                        color="#e71d36",
                        weight=3.5,
                        opacity=0.85,
                        dash_array="8, 6",
                        tooltip=f"Dispatch Route: {res.get('resource_name')} ➔ Incident #{em.get('id')} ({a.get('distance')} km | ETA: {a.get('eta_minutes', 3.5)} min)"
                    ).add_to(m)
                    if not focus_coords or (abs(em["latitude"] - center_lat) <= 0.6 and abs(em["longitude"] - center_lon) <= 0.6):
                        bounds_points.append([res["latitude"], res["longitude"]])

    # Auto-fit map viewport around active incidents & assigned fleet anywhere on Earth
    if len(bounds_points) >= 2:
        lats = [p[0] for p in bounds_points]
        lons = [p[1] for p in bounds_points]
        if (max(lats) - min(lats) > 0.002) or (max(lons) - min(lons) > 0.002):
            m.fit_bounds([[min(lats), min(lons)], [max(lats), max(lons)]], padding=(35, 35))

    # Add Layer Control to toggle Street / Satellite
    folium.LayerControl(position="topright").add_to(m)
    return m


def seed_simulation_data():
    """Seed a realistic multi-incident disaster scenario."""
    scenarios = [
        {
            "emergency_type": "Flood",
            "location": "Mudichur Lake Basin",
            "latitude": 12.9100,
            "longitude": 80.0800,
            "victim_count": 8,
            "severity": 4,
            "medical_risk": 3,
            "urgency": 5,
            "vulnerability": 4,
            "waiting_time": 10,
            "description": "Flash flooding overflowing causeway; 8 residents stranded on building rooftops."
        },
        {
            "emergency_type": "Fire",
            "location": "Tambaram Commercial Complex",
            "latitude": 12.9250,
            "longitude": 80.1000,
            "victim_count": 12,
            "severity": 5,
            "medical_risk": 5,
            "urgency": 5,
            "vulnerability": 3,
            "waiting_time": 5,
            "description": "Major structural electrical fire with heavy smoke; casualties trapped on 3rd floor."
        },
        {
            "emergency_type": "Road Accident",
            "location": "Chromepet Flyover",
            "latitude": 12.9516,
            "longitude": 80.1462,
            "victim_count": 3,
            "severity": 3,
            "medical_risk": 4,
            "urgency": 4,
            "vulnerability": 1,
            "waiting_time": 2,
            "description": "Multi-car collision on flyover descent; lane blocked with injured passengers."
        }
    ]

    for data in scenarios:
        score, classification = calculate_priority(
            severity=data["severity"],
            victim_count=data["victim_count"],
            urgency=data["urgency"],
            vulnerability=data["vulnerability"],
            waiting_time=data["waiting_time"],
            medical_risk=data["medical_risk"]
        )
        analysis = analyze_emergency(
            data["emergency_type"],
            data["description"],
            data["victim_count"],
            data["severity"]
        )
        data["priority_score"] = score
        data["classification"] = classification
        data["llm_analysis"] = analysis["summary"]
        data["status"] = "PENDING"

        em_id = create_emergency(data)
        data["id"] = em_id
        create_sos_alert(em_id, analysis["summary"], classification)
        allocate_resources(data, analysis["required_resources"])


def render_ai_assistant_tab(current_user):
    """Interactive AI Emergency Assistant Chatbot."""
    st.title("🤖 AI Emergency Assistant & First-Aid Guide")
    st.caption("24/7 AI-driven emergency advisor. Ask for first-aid instructions, disaster protocols, or dispatch reporting assistance.")

    if "chat_history" not in st.session_state:
        st.session_state["chat_history"] = [
            {
                "role": "assistant",
                "content": f"Hello {current_user.get('full_name', 'there')}, I am your **AERAS AI Emergency Assistant**. How can I help you stay safe or respond to an emergency?"
            }
        ]

    st.markdown("##### ⚡ Quick Emergency Guidance")
    p1, p2, p3, p4 = st.columns(4)
    quick_input = None
    if p1.button("🫀 How to perform CPR?", use_container_width=True):
        quick_input = "How do I perform CPR on an adult?"
    if p2.button("🩹 Severe Bleeding Aid", use_container_width=True):
        quick_input = "How to stop severe bleeding from a deep wound?"
    if p3.button("🔥 Burn First-Aid", use_container_width=True):
        quick_input = "What is the first aid for a severe burn?"
    if p4.button("🌊 Flood Evacuation Guide", use_container_width=True):
        quick_input = "What are the survival steps during a flash flood?"

    for msg in st.session_state["chat_history"]:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    user_prompt = st.chat_input("Ask for first aid, survival advice, or mention ANY location (e.g., 'Fire near Madurai' or 'Accident in Anna Nagar')...")
    prompt_to_send = quick_input or user_prompt

    if prompt_to_send:
        st.session_state["chat_history"].append({"role": "user", "content": prompt_to_send})
        with st.chat_message("user"):
            st.markdown(prompt_to_send)

        with st.chat_message("assistant"):
            with st.spinner("Analyzing emergency protocol..."):
                resp = chat_with_assistant(prompt_to_send)
                reply_text = resp["reply"]

                if resp.get("safety_tips"):
                    reply_text += "\n\n**🛡️ Immediate Safety Rules:**\n"
                    for tip in resp["safety_tips"]:
                        reply_text += f"- {tip}\n"

                if resp.get("emergency_recommended"):
                    st.error("⚠️ Active Life Hazard Detected: If this is an ongoing life-threatening situation, please file an immediate report via the Emergency SOS tab or call your local emergency hotline!")

                st.markdown(reply_text)
                st.session_state["chat_history"].append({"role": "assistant", "content": reply_text})


def render_floating_assistant(current_user):
    """Render a persistent emergency bot in the lower-right corner."""
    if "chat_history" not in st.session_state:
        st.session_state["chat_history"] = [
            {
                "role": "assistant",
                "content": "How can I help you?"
            }
        ]

    st.markdown('<div class="floating-toy-greeting">How can I help you?</div>', unsafe_allow_html=True)
    st.markdown('''<div class="toy-character">
<svg viewBox="0 0 92 92" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <defs>
    <linearGradient id="avatarBg" x1="0" y1="0" x2="1" y2="1">
      <stop stop-color="#c7f5ff"/><stop offset="0.55" stop-color="#73d9ed"/><stop offset="1" stop-color="#6b75c8"/>
    </linearGradient>
    <linearGradient id="shirt" x1="0" y1="0" x2="1" y2="1">
      <stop stop-color="#2dd4bf"/><stop offset="1" stop-color="#2563eb"/>
    </linearGradient>
  </defs>
  <circle cx="46" cy="46" r="46" fill="url(#avatarBg)"/>
  <circle cx="46" cy="37" r="20" fill="#d9a477"/>
  <path d="M25 36 C25 18 35 8 47 8 C61 8 69 19 68 37 C62 29 55 23 45 22 C36 21 30 27 25 36Z" fill="#1e293b"/>
  <path d="M28 30 C31 15 40 8 50 10 C38 14 34 20 32 31Z" fill="#334155"/>
  <ellipse cx="39" cy="38" rx="2" ry="2.5" fill="#1e293b"/>
  <ellipse cx="53" cy="38" rx="2" ry="2.5" fill="#1e293b"/>
  <path d="M41 47 C44 50 48 50 51 47" fill="none" stroke="#8b5e46" stroke-width="1.8" stroke-linecap="round"/>
  <path d="M20 92 C21 70 31 60 46 60 C61 60 71 70 72 92Z" fill="url(#shirt)"/>
  <path d="M35 60 C37 67 55 67 57 60 L53 57 L39 57Z" fill="#f3f4f6"/>
  <circle cx="46" cy="69" r="3" fill="#ffffff" opacity="0.9"/>
  <path d="M46 66 L46 72" stroke="#cbd5e1" stroke-width="1"/>
  <path d="M31 28 C29 31 28 35 29 39" fill="none" stroke="#38bdf8" stroke-width="2" stroke-linecap="round" opacity="0.75"/>
  <circle cx="66" cy="24" r="3" fill="#ffffff" opacity="0.55"/>
  <circle cx="25" cy="19" r="2" fill="#ffffff" opacity="0.7"/>
</svg>
</div>''', unsafe_allow_html=True)

    bot = st.popover("Emergency AI Bot", help="Open my emergency help chat")
    with bot:
        st.markdown("### How can I help you?")
        st.caption("Tap a quick choice or tell me what happened")

        c1, c2 = st.columns(2)
        quick_input = None
        if c1.button("🫀 CPR", use_container_width=True):
            quick_input = "How do I perform CPR on an adult?"
        if c2.button("🩹 Bleeding", use_container_width=True):
            quick_input = "How do I stop severe bleeding?"

        recent_history = st.session_state["chat_history"][-6:]
        for msg in recent_history:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])

        user_prompt = st.chat_input("Type a safety question", key="floating_chat_input")
        prompt_to_send = quick_input or user_prompt

        if prompt_to_send:
            st.session_state["chat_history"].append({"role": "user", "content": prompt_to_send})
            with st.spinner("Checking emergency guidance..."):
                resp = chat_with_assistant(prompt_to_send, st.session_state["chat_history"])
                reply_text = resp["reply"]

                if resp.get("safety_tips"):
                    reply_text += "\n\n**Immediate safety rules:**\n"
                    for tip in resp["safety_tips"]:
                        reply_text += f"- {tip}\n"

            st.session_state["chat_history"].append({"role": "assistant", "content": reply_text})
            st.rerun()


def render_login_screen():
    """Render clean Login User and Register User portal."""
    st.markdown(COMMAND_CENTER_CSS, unsafe_allow_html=True)
    st.title("🚨 AERAS Emergency Operations Gateway")
    st.subheader("The Integrated Public Safety Dispatch Hub")
    st.markdown("Sign in with your account or register a new user below.")

    _, c1, _ = st.columns([0.6, 2.8, 0.6])

    with c1:
        st.markdown("### 🔑 Account Access")
        login_tab, register_tab = st.tabs([
            "👤 Login User",
            "📝 Register User",
        ])

        with login_tab:
            with st.form("user_login_form"):
                u_name = st.text_input("Username", placeholder="Enter your username")
                u_pass = st.text_input("Password", type="password", placeholder="Enter your password")
                submit_login = st.form_submit_button("Sign In to AERAS", use_container_width=True, type="primary")

                if submit_login:
                    if not u_name or not u_pass:
                        st.error("Please provide both username and password.")
                    else:
                        user = authenticate_user(u_name, u_pass)
                        if not user:
                            st.error("Invalid username or password.")
                        else:
                            st.session_state["authenticated"] = True
                            st.session_state["user"] = user
                            st.success(f"Welcome back, {user['full_name']}!")
                            st.rerun()

        with register_tab:
            public_deployment = os.getenv("AERAS_PUBLIC_DEPLOYMENT", "").lower() == "true"
            with st.form("register_form"):
                new_user = st.text_input("Choose Username", placeholder="e.g., citizen_01 or admin_ops")
                new_full = st.text_input("Full Name", placeholder="e.g., Mukesh Kumar")
                new_pass = st.text_input("Choose Password", type="password", placeholder="Minimum 4 characters")
                if public_deployment:
                    reg_role = "user"
                    st.caption("Account Role: `User (Citizen)`")
                else:
                    role_choice = st.selectbox(
                        "Account Role",
                        ["User (Citizen / Field Responder)", "Admin (Command Dispatcher)"],
                        key="reg_role_select",
                    )
                    reg_role = "admin" if role_choice.startswith("Admin") else "user"
                submit_reg = st.form_submit_button("Register User", use_container_width=True, type="primary")

                if submit_reg:
                    if not new_user or not new_pass:
                        st.error("Username and password are required.")
                    elif len(new_pass) < 4:
                        st.error("Password must be at least 4 characters long.")
                    else:
                        uid = create_user(new_user, new_pass, reg_role, new_full or new_user)
                        if uid:
                            st.success(f"Account '{new_user.strip().lower()}' ({reg_role}) registered! Switch to '👤 Login User' to sign in.")
                        else:
                            st.error("Username already taken. Please choose another.")


def render_command_center_hub(all_emergencies, all_resources, all_assignments, stats):
    """Futuristic Command Center Hub matching Reference Image 1."""
    # Top Brand Bar
    st.markdown("""
    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:15px; border-bottom:1px solid #1f355b; padding-bottom:10px;">
        <div>
            <h2 style="margin:0; color:#48cae4; font-weight:800; letter-spacing:1px;">🚨 AERAS The Integrated Public Safety Dispatch Hub</h2>
            <span style="color:#8da4c4; font-size:13px;">Real-time Coordination • Intelligent Dispatch • Safer Communities</span>
        </div>
        <div style="text-align:right;">
            <span class="badge-secure">SECURE CHANNEL ACTIVE</span>
            <div style="font-size:12px; color:#2ec4b6; margin-top:4px;">● Operator: Central Dispatcher (Online)</div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    # 1. TOP METRIC STRIP (6 glowing cards matching Image 1)
    deployed_count = len([r for r in all_resources if r.get("status") == "DISPATCHED"])
    civilian_impact = sum(e.get("victim_count", 1) for e in all_emergencies)
    
    col1, col2, col3, col4, col5, col6 = st.columns(6)
    with col1:
        st.markdown(f"""
        <div class="kpi-card" style="border-top-color:#e71d36;">
            <div class="kpi-label">Active Incidents</div>
            <div class="kpi-val" style="color:#e71d36;">{stats['total']}</div>
            <div class="kpi-sub">+12% vs last hr</div>
        </div>
        """, unsafe_allow_html=True)
    with col2:
        st.markdown("""
        <div class="kpi-card" style="border-top-color:#48cae4;">
            <div class="kpi-label">Dispatch Speed (Avg)</div>
            <div class="kpi-val" style="color:#48cae4;">02:18</div>
            <div class="kpi-sub">-18 sec vs last hr</div>
        </div>
        """, unsafe_allow_html=True)
    with col3:
        st.markdown(f"""
        <div class="kpi-card" style="border-top-color:#a370f7;">
            <div class="kpi-label">Units Deployed</div>
            <div class="kpi-val" style="color:#a370f7;">{deployed_count}</div>
            <div class="kpi-sub">+8% vs last hr</div>
        </div>
        """, unsafe_allow_html=True)
    with col4:
        st.markdown(f"""
        <div class="kpi-card" style="border-top-color:#2ec4b6;">
            <div class="kpi-label">Resources Available</div>
            <div class="kpi-val" style="color:#2ec4b6;">{stats['available']}</div>
            <div class="kpi-sub">Fleet Ready</div>
        </div>
        """, unsafe_allow_html=True)
    with col5:
        st.markdown("""
        <div class="kpi-card" style="border-top-color:#ff9f1c;">
            <div class="kpi-label">Incident Resolution</div>
            <div class="kpi-val" style="color:#ff9f1c;">89%</div>
            <div class="kpi-sub">+5% vs last hr</div>
        </div>
        """, unsafe_allow_html=True)
    with col6:
        st.markdown(f"""
        <div class="kpi-card" style="border-top-color:#00b4d8;">
            <div class="kpi-label">Civilian Impact</div>
            <div class="kpi-val" style="color:#00b4d8;">{civilian_impact}</div>
            <div class="kpi-sub">Protected & Assisted</div>
        </div>
        """, unsafe_allow_html=True)

    st.markdown("<div style='margin-top:15px;'></div>", unsafe_allow_html=True)

    # 2. MAIN 3-COLUMN TACTICAL VIEW (matching Image 1)
    col_left, col_center, col_right = st.columns([4, 4, 3])

    # COLUMN 1: SMART VEHICLE DISPATCHER (Radar + AI Recommendation)
    active_list = [e for e in all_emergencies if e.get("status") in ["PENDING", "DISPATCHED"]]
    pending_list = [e for e in active_list if e.get("status") == "PENDING"]
    target_em = pending_list[0] if pending_list else (active_list[0] if active_list else None)

    radar_units = []
    candidate_pool = [r for r in all_resources if r.get("status") == "AVAILABLE"] or all_resources
    if target_em and candidate_pool:
        scored = []
        for r in candidate_pool:
            dist = calculate_distance(target_em["latitude"], target_em["longitude"], r["latitude"], r["longitude"])
            scored.append((dist, r))
        scored.sort(key=lambda x: x[0])
        radar_units = scored[:3]
    elif candidate_pool:
        for r in candidate_pool[:3]:
            radar_units.append((0.0, r))

    radar_spans = " ".join(
        f"<span>Unit {r.get('resource_name')}: <b>{d:.1f} km</b></span>"
        for d, r in radar_units
    ) or "<span>No units registered</span>"

    if target_em and radar_units:
        best_dist, best_unit = radar_units[0]
        speed_kmh = max(float(best_unit.get("speed") or 50), 20.0)
        eta_mins = max(1, round((best_dist / speed_kmh) * 60))
        rec_unit_title = f"Deploy Unit {best_unit.get('resource_name')} ({best_unit.get('resource_type')})"
        rec_target_text = f"Target: {target_em.get('location')} • Distance: <b>{best_dist:.1f} km</b> • ETA: <b>~{eta_mins} mins</b>"
        rec_prob = "96% MATCH SCORE" if best_dist <= 50 else "REGIONAL AUTO-READY"
    else:
        rec_unit_title = "All Active Sectors Covered"
        rec_target_text = "Standby: Global GIS Detection Online • Ready to Dispatch"
        rec_prob = "SYSTEM READY"

    with col_left:
        st.markdown(f"""
        <div class="command-card">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:12px;">
                <span style="font-weight:700; color:#48cae4; text-transform:uppercase; font-size:13px; letter-spacing:1px;">🛰️ Smart Vehicle Dispatcher</span>
                <span class="badge-ai">AI ENGINE ACTIVE</span>
            </div>
            <div class="radar-display">
                <div style="color:#8da4c4; font-size:12px; margin-bottom:8px;">Analyzing incident location, traffic, unit availability and response priority...</div>
                <div style="font-size:36px; margin:10px 0;">📡 🚑 🚒 🚁</div>
                <div style="display:flex; justify-content:space-around; font-size:11px; color:#48cae4;">
                    {radar_spans}
                </div>
            </div>
            <div style="margin-top:12px; background:#12233f; padding:12px; border-radius:8px; border-left:3px solid #2ec4b6;">
                <div style="display:flex; justify-content:space-between;">
                    <span style="font-size:11px; color:#8da4c4; font-weight:700;">AI RECOMMENDATION</span>
                    <span class="badge-ai" style="font-size:10px;">{rec_prob}</span>
                </div>
                <div style="font-size:14px; font-weight:800; color:#ffffff; margin-top:4px;">{rec_unit_title}</div>
                <div style="font-size:12px; color:#8da4c4;">{rec_target_text}</div>
            </div>
        </div>
        """, unsafe_allow_html=True)

        # Action Buttons
        ab1, ab2 = st.columns(2)
        with ab1:
            if st.button("⚡ One-Click Auto Dispatch", use_container_width=True, type="primary"):
                active_pending = [e for e in all_emergencies if e.get("status") == "PENDING"]
                if active_pending:
                    prepared = []
                    for target in active_pending:
                        ensure_local_resources_near(target["latitude"], target["longitude"], target.get("location", "Incident Zone"))
                        analysis = analyze_emergency(target["emergency_type"], target.get("description", ""), target.get("victim_count", 1), target.get("severity", 3))
                        prepared.append({"emergency": target, "required_resources": analysis["required_resources"]})
                    res = allocate_concurrent_emergencies(prepared, persist=True)
                    st.success(f"Concurrently dispatched {res['total_assignments']} unit(s) across {res['dispatched_emergencies']} emergency(ies) in {res['total_ms']} ms!")
                    st.rerun()
                else:
                    st.info("All reported incidents are already fully dispatched.")
        with ab2:
            if st.button("📋 Review Fleet Units", use_container_width=True):
                st.session_state["nav_override"] = "🚑 Fleet & Assignments"
                st.rerun()

    # COLUMN 2: ACTIVE INCIDENTS FEED (Matching Image 1 Live Ticker)
    with col_center:
        st.markdown("""
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px;">
            <span style="font-weight:700; color:#ffffff; text-transform:uppercase; font-size:13px; letter-spacing:1px;">🔥 Active Incidents Feed</span>
            <span class="badge-live">LIVE TICKER</span>
        </div>
        """, unsafe_allow_html=True)

        if not active_list:
            st.markdown("""
            <div class="command-card" style="text-align:center; padding:30px;">
                <div style="font-size:28px;">🟢</div>
                <div style="font-weight:700; color:#2ec4b6;">No Critical Incidents in Queue</div>
                <div style="font-size:12px; color:#8da4c4;">The operational sector is currently secure.</div>
            </div>
            """, unsafe_allow_html=True)
        else:
            for em in active_list[:4]:
                p_class = em.get("classification", "Medium")
                badge_bg = "#e71d36" if p_class == "Critical" else ("#ff9f1c" if p_class == "High" else "#00b4d8")

                with st.container():
                    st.markdown(f"""
                    <div class="command-card" style="border-left: 4px solid {badge_bg}; padding:10px 14px;">
                        <div style="display:flex; justify-content:space-between; align-items:center;">
                            <span style="font-weight:700; font-size:13px; color:#ffffff;">#{em['id']} {em['emergency_type']}</span>
                            <span class="badge-live">LIVE</span>
                        </div>
                        <div style="font-size:11px; color:#8da4c4; margin-top:2px;">📍 {em['location']} • Victims: {em.get('victim_count')} • Priority: <b style="color:{badge_bg};">{p_class} ({em.get('priority_score')}/100)</b></div>
                    </div>
                    """, unsafe_allow_html=True)

                    btn_c1, btn_c2 = st.columns(2)
                    with btn_c1:
                        if st.button("🔁 Reallocate", key=f"feed_realloc_{em['id']}", use_container_width=True):
                            ensure_local_resources_near(em["latitude"], em["longitude"], em.get("location", "Incident Zone"))
                            analysis = analyze_emergency(em["emergency_type"], em.get("description", ""), em.get("victim_count", 1), em.get("severity", 3))
                            allocate_resources(em, analysis["required_resources"])
                            st.rerun()
                    with btn_c2:
                        if st.button("✅ Resolve", key=f"feed_resolve_{em['id']}", use_container_width=True):
                            reset_or_release_emergency(em["id"])
                            st.rerun()

    # COLUMN 3: CRISIS CHANNELS (Inter-Agency Comms matching Image 1)
    with col_right:
        st.markdown("""
        <div class="command-card">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:12px;">
                <span style="font-weight:700; color:#48cae4; text-transform:uppercase; font-size:13px; letter-spacing:1px;">📡 Crisis Channels</span>
                <span class="badge-secure">ENCRYPTED</span>
            </div>
            <div class="channel-box">
                <span>🚓 <b>Police Channel</b><br><small style="color:#8da4c4;">Secure • Encrypted</small></span>
                <span style="color:#2ec4b6; font-weight:700;">12 Active</span>
            </div>
            <div class="channel-box">
                <span>🚒 <b>Fire Department</b><br><small style="color:#8da4c4;">Secure • Encrypted</small></span>
                <span style="color:#2ec4b6; font-weight:700;">08 Active</span>
            </div>
            <div class="channel-box">
                <span>🚑 <b>Medical Services</b><br><small style="color:#8da4c4;">Secure • Encrypted</small></span>
                <span style="color:#2ec4b6; font-weight:700;">15 Active</span>
            </div>
            <div class="channel-box">
                <span>🛡️ <b>Civil Defense</b><br><small style="color:#8da4c4;">Secure • Encrypted</small></span>
                <span style="color:#2ec4b6; font-weight:700;">06 Active</span>
            </div>
            <div class="channel-box">
                <span>🏗️ <b>Municipal Services</b><br><small style="color:#8da4c4;">Secure • Encrypted</small></span>
                <span style="color:#2ec4b6; font-weight:700;">04 Active</span>
            </div>
        </div>
        """, unsafe_allow_html=True)

        if st.button("📢 Broadcast Alert to All Channels", use_container_width=True):
            st.success("Priority broadcast sent to all inter-agency crisis frequencies.")

    st.markdown("<div style='margin-top:15px;'></div>", unsafe_allow_html=True)

    # 3. INTERACTIVE GIS SITUATION MAP (Street + Satellite toggle + Multi-Region Focus)
    map_hdr_col1, map_hdr_col2 = st.columns([3, 2])
    with map_hdr_col1:
        st.subheader("🗺️ Operational Spatial GIS Map & Dispatch Routes")
        st.caption("Toggle between Tactical Street Map and Satellite Aerial View using the layer switch in the top right.")
    focus_coords = None
    with map_hdr_col2:
        if active_list:
            focus_options = ["🌐 Auto-Frame All Active Locations"] + [
                f"#{e['id']} {e['emergency_type']} — {e['location']}" for e in active_list
            ]
            chosen_focus = st.selectbox("Focus Map Viewport", focus_options, key="hub_map_focus")
            if chosen_focus != focus_options[0]:
                idx = focus_options.index(chosen_focus) - 1
                focus_em = active_list[idx]
                focus_coords = (focus_em["latitude"], focus_em["longitude"])

    f_map = render_map(all_emergencies, all_resources, all_assignments, focus_coords=focus_coords)
    st_folium(f_map, width=None, height=480, returned_objects=[])

    # 4. TELEMETRY STATUS BAR (matching Image 1 bottom)
    st.markdown("""
    <div class="telemetry-bar">
        <span>🟢 All Systems Operational</span>
        <span>🟢 Network Stable</span>
        <span>🟢 GPS Tracking Active</span>
        <span>🟢 AI Dispatcher Online</span>
        <span>🟢 Crisis Channels Secure</span>
        <span>🟢 Backup Systems Ready</span>
    </div>
    """, unsafe_allow_html=True)


def run_dashboard():
    st.set_page_config(
        page_title="AERAS | Public Safety Dispatch Hub",
        page_icon="🚨",
        layout="wide",
        initial_sidebar_state="expanded"
    )

    # Inject futuristic styling
    st.markdown(COMMAND_CENTER_CSS, unsafe_allow_html=True)

    init_db()
    seed_resources()
    seed_users()

    # Session authentication gate
    if not st.session_state.get("authenticated", False):
        render_login_screen()
        return

    current_user = st.session_state["user"]
    is_admin = current_user.get("role") == "admin"

    # Sidebar Header & User Profile
    st.sidebar.title("🚨 AERAS Dispatch")
    if is_admin:
        st.sidebar.markdown(f"👑 **Admin:** `{current_user.get('full_name', 'Command Operator')}`")
        st.sidebar.caption("Central Command View • Online 🟢")
    else:
        st.sidebar.markdown(f"👤 **User:** `{current_user.get('full_name', 'Citizen')}`")
        st.sidebar.caption("Citizen / Field Portal • Online 🟢")

    if st.sidebar.button("🚪 Sign Out", use_container_width=True):
        st.session_state["authenticated"] = False
        st.session_state["user"] = None
        st.session_state["chat_history"] = []
        st.session_state.pop("main_nav_radio", None)
        st.rerun()

    with st.sidebar.expander("🔑 Change My Credentials"):
        with st.form("sidebar_change_creds"):
            sb_cur_pass = st.text_input("Current Password", type="password")
            sb_new_user = st.text_input("New Username (optional)", value=current_user.get("username", ""))
            sb_new_pass = st.text_input("New Password", type="password")
            if st.form_submit_button("Update Credentials", use_container_width=True, type="primary"):
                if not sb_cur_pass:
                    st.error("Enter current password.")
                elif sb_new_pass and len(sb_new_pass) < 4:
                    st.error("New password must be at least 4 chars.")
                else:
                    ok, msg, upd = update_user_credentials(
                        current_username=current_user["username"],
                        current_password=sb_cur_pass,
                        new_username=sb_new_user or None,
                        new_password=sb_new_pass or None,
                    )
                    if ok and upd:
                        st.session_state["user"] = upd
                        st.success(msg)
                        st.rerun()
                    else:
                        st.error(msg)

    st.sidebar.markdown("---")

    # Navigation Setup
    if is_admin:
        nav_options = [
            "🖥️ Public Safety Dispatch Hub",
            "🚨 Report & Dispatch Incident",
            "🚑 Fleet & Assignments",
            "⚠️ SOS Alerts Monitor",
            "📊 Analytics & Incident Response BI",
            "🧪 System Diagnostics",
            "🔐 Change Credentials",
        ]
    else:
        nav_options = [
            "🚨 Citizen Emergency SOS",
            "📍 Track Active Emergencies",
            "🛡️ Emergency Survival Handbook",
            "🔐 Change Credentials",
        ]

    if "nav_override" in st.session_state:
        override = st.session_state.pop("nav_override")
        if override in nav_options:
            st.session_state["main_nav_radio"] = override

    if st.session_state.get("main_nav_radio") not in nav_options:
        st.session_state.pop("main_nav_radio", None)

    nav_option = st.sidebar.radio("Navigation", nav_options, key="main_nav_radio")

    st.sidebar.markdown("---")
    st.sidebar.subheader("Quick Actions")

    if is_admin:
        if st.sidebar.button("⚡ Simulate Disaster Scenario", use_container_width=True, help="Inject 3 coordinated emergencies with auto-dispatch"):
            seed_simulation_data()
            st.sidebar.success("Multi-incident disaster scenario generated!")
            st.rerun()

        if st.sidebar.button("🧹 Reset All Emergencies (Clear Dispatches)", use_container_width=True):
            emergencies = get_emergencies()
            for e in emergencies:
                reset_or_release_emergency(e["id"])
            reset_all_resources()
            st.sidebar.success("All emergencies resolved and fleet restored to AVAILABLE.")
            st.rerun()

    if st.sidebar.button("🔄 Refresh Data", use_container_width=True):
        st.rerun()

    render_floating_assistant(current_user)

    # Shared data
    stats = get_dashboard_stats()
    all_emergencies = get_emergencies(limit=500)
    all_resources = get_resources()
    all_assignments = get_assignments()

    # ------------------ ADMIN VIEWS ------------------ #
    if nav_option == "🖥️ Public Safety Dispatch Hub":
        render_command_center_hub(all_emergencies, all_resources, all_assignments, stats)

    elif nav_option in ["🚨 Report & Dispatch Incident", "🚨 Citizen Emergency SOS"]:
        st.title("🚨 Report Incident & Auto-Dispatch")
        st.write("Report an emergency from **any location worldwide**. AERAS detects cities, street addresses, landmarks, live IP/GPS, or map clicks, stations regional units if needed, and dispatches via the Hungarian algorithm.")

        # Initialize location detector state safely before widgets render
        st.session_state.setdefault("em_loc_name", "Tambaram, Chennai")
        st.session_state.setdefault("em_lat", 12.9250)
        st.session_state.setdefault("em_lon", 80.1000)
        st.session_state.setdefault("em_loc_source", "Default Sector")
        st.session_state.setdefault("em_geo_anchor", ("Tambaram, Chennai", 12.9250, 80.1000))
        st.session_state.setdefault("loc_search_results", [])
        st.session_state.setdefault("last_map_click", None)
        st.session_state.setdefault("loc_feedback", None)

        st.markdown("#### 🌍 Universal Location Detector (Global GIS + Live IP)")
        det_col1, det_col2, det_col3 = st.columns([4, 1.4, 1.8])
        with det_col1:
            loc_query = st.text_input(
                "Search Any Address, City, Landmark, Pincode, or Country",
                key="loc_search_input",
                placeholder="e.g., Marina Beach Chennai, Madurai, MG Road Bengaluru, Mumbai, London, Times Square NY..."
            )
        with det_col2:
            st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
            detect_btn = st.button("🔍 Detect Location", use_container_width=True)
        with det_col3:
            st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
            auto_ip_btn = st.button("📍 Auto-Detect My Location", use_container_width=True)

        if detect_btn:
            if loc_query and loc_query.strip():
                matches = search_locations(loc_query.strip(), limit=5)
                if matches:
                    top = matches[0]
                    st.session_state["loc_search_results"] = matches
                    st.session_state["em_loc_name"] = top["name"]
                    st.session_state["em_lat"] = float(top["latitude"])
                    st.session_state["em_lon"] = float(top["longitude"])
                    st.session_state["em_loc_source"] = top.get("source", "Nominatim Live GIS")
                    st.session_state["em_geo_anchor"] = (top["name"], float(top["latitude"]), float(top["longitude"]))
                    st.session_state["loc_candidate_select"] = f"{top['name']} ({top['latitude']:.4f}, {top['longitude']:.4f})"
                    st.session_state["loc_feedback"] = (
                        "success",
                        f"📍 Detected: **{top['name']}** (`{top['latitude']:.4f}, {top['longitude']:.4f}`) • Source: `{st.session_state['em_loc_source']}`"
                    )
                else:
                    st.session_state["loc_search_results"] = []
                    st.session_state["loc_feedback"] = (
                        "warning",
                        f"Could not find exact GIS coordinates for '{loc_query}'. Try adding city/country or click directly on the map below."
                    )
            else:
                st.session_state["loc_feedback"] = ("warning", "Enter any city, landmark, street address, or country to detect.")

        if auto_ip_btn:
            curr = detect_current_location()
            st.session_state["loc_search_results"] = []
            st.session_state["em_loc_name"] = curr["name"]
            st.session_state["em_lat"] = float(curr["latitude"])
            st.session_state["em_lon"] = float(curr["longitude"])
            st.session_state["em_loc_source"] = curr.get("source", "Live IP Geolocation")
            st.session_state["em_geo_anchor"] = (curr["name"], float(curr["latitude"]), float(curr["longitude"]))
            st.session_state["loc_feedback"] = (
                "success",
                f"📍 Auto-Detected Current Location: **{curr['name']}** (`{curr['latitude']:.4f}, {curr['longitude']:.4f}`) • Source: `{curr['source']}`"
            )

        # Multiple candidates selector + Quick presets
        opt_c1, opt_c2 = st.columns([3, 2])
        with opt_c1:
            candidates = st.session_state.get("loc_search_results", [])
            if len(candidates) > 1:
                cand_options = [f"{c['name']} ({c['latitude']:.4f}, {c['longitude']:.4f})" for c in candidates]

                def _on_candidate_pick():
                    picked = st.session_state.get("loc_candidate_select")
                    for c in st.session_state.get("loc_search_results", []):
                        lbl = f"{c['name']} ({c['latitude']:.4f}, {c['longitude']:.4f})"
                        if lbl == picked:
                            st.session_state["em_loc_name"] = c["name"]
                            st.session_state["em_lat"] = float(c["latitude"])
                            st.session_state["em_lon"] = float(c["longitude"])
                            st.session_state["em_loc_source"] = c.get("source", "Nominatim Live GIS")
                            st.session_state["em_geo_anchor"] = (c["name"], float(c["latitude"]), float(c["longitude"]))
                            st.session_state["loc_feedback"] = (
                                "info",
                                f"📍 Selected match: **{c['name']}** (`{c['latitude']:.4f}, {c['longitude']:.4f}`)"
                            )
                            break

                st.selectbox(
                    "Multiple Matching Locations Found (Refine Selection)",
                    cand_options,
                    key="loc_candidate_select",
                    on_change=_on_candidate_pick
                )

        with opt_c2:
            shortcut_names = ["-- Use Detected / Custom Location --"] + [k for k in PRESET_LOCATIONS.keys() if k != "Custom Location"]

            def _on_shortcut_pick():
                sel = st.session_state.get("loc_preset_shortcut")
                if sel and sel in PRESET_LOCATIONS and sel != "Custom Location":
                    coords = PRESET_LOCATIONS[sel]
                    st.session_state["em_loc_name"] = sel
                    st.session_state["em_lat"] = float(coords["lat"])
                    st.session_state["em_lon"] = float(coords["lon"])
                    st.session_state["em_loc_source"] = "Quick Shortcut"
                    st.session_state["em_geo_anchor"] = (sel, float(coords["lat"]), float(coords["lon"]))
                    st.session_state["loc_search_results"] = []
                    st.session_state["loc_feedback"] = (
                        "info",
                        f"📍 Quick Shortcut Selected: **{sel}** (`{coords['lat']:.4f}, {coords['lon']:.4f}`)"
                    )

            st.selectbox(
                "Quick City / Sector Shortcuts (Optional)",
                shortcut_names,
                key="loc_preset_shortcut",
                on_change=_on_shortcut_pick
            )

        if st.session_state.get("loc_feedback"):
            lvl, msg = st.session_state["loc_feedback"]
            if lvl == "success":
                st.success(msg)
            elif lvl == "warning":
                st.warning(msg)
            else:
                st.info(msg)

        # Interactive Click-Anywhere World Map Picker
        with st.expander("🗺️ Interactive Location Picker — Click Anywhere on Map to Pinpoint Exact Spot", expanded=True):
            p_lat = float(st.session_state["em_lat"])
            p_lon = float(st.session_state["em_lon"])
            picker_map = folium.Map(location=[p_lat, p_lon], zoom_start=12, tiles="OpenStreetMap")
            folium.Marker(
                location=[p_lat, p_lon],
                tooltip=f"Pinned: {st.session_state['em_loc_name']}",
                icon=folium.Icon(color="red", icon="crosshairs", prefix="fa")
            ).add_to(picker_map)
            picker_data = st_folium(picker_map, width=None, height=250, returned_objects=["last_clicked"], key="loc_picker_map")
            clicked = picker_data.get("last_clicked") if isinstance(picker_data, dict) else None
            if clicked and clicked.get("lat") is not None and clicked.get("lng") is not None:
                c_lat = round(float(clicked["lat"]), 6)
                c_lon = round(float(clicked["lng"]), 6)
                click_sig = (round(c_lat, 5), round(c_lon, 5))
                if click_sig != st.session_state.get("last_map_click"):
                    st.session_state["last_map_click"] = click_sig
                    rev = reverse_geocode(c_lat, c_lon)
                    detected_addr = rev.get("address", f"GPS ({c_lat:.4f}, {c_lon:.4f})")
                    st.session_state["em_loc_name"] = detected_addr
                    st.session_state["em_lat"] = c_lat
                    st.session_state["em_lon"] = c_lon
                    st.session_state["em_loc_source"] = rev.get("source", "Map Pin")
                    st.session_state["em_geo_anchor"] = (detected_addr, c_lat, c_lon)
                    st.session_state["loc_feedback"] = (
                        "success",
                        f"📍 Map Pin Detected: **{detected_addr}** (`{c_lat:.4f}, {c_lon:.4f}`)"
                    )
                    st.rerun()

        with st.form("emergency_form"):
            c1, c2 = st.columns(2)
            with c1:
                emergency_type = st.selectbox(
                    "Emergency Incident Type",
                    [
                        "Fire",
                        "Road Accident",
                        "Medical Emergency",
                        "Flood",
                        "Earthquake",
                        "Building Collapse",
                        "Chemical Leak",
                        "Cyclone",
                        "Industrial Accident",
                        "Landslide"
                    ]
                )
                auto_provision = st.checkbox(
                    "🛰️ Auto-station regional units if incident is >50 km from active fleet",
                    value=True,
                    help="Automatically deploys a local regional unit hub around remote cities worldwide so units can reach the incident fast."
                )

            with c2:
                custom_location = st.text_input("Location Name / Landmark / Full Address", key="em_loc_name")
                lat_col, lon_col = st.columns(2)
                with lat_col:
                    latitude = st.number_input("Latitude", min_value=-90.0, max_value=90.0, step=0.0001, format="%.6f", key="em_lat")
                with lon_col:
                    longitude = st.number_input("Longitude", min_value=-180.0, max_value=180.0, step=0.0001, format="%.6f", key="em_lon")

            st.caption(f"Active Location Source: `{st.session_state.get('em_loc_source', 'Manual')}` — Tip: typing a new place name directly above will also auto-geocode on submit.")

            st.markdown("##### Incident Metrics & Risk Factors")
            mc1, mc2, mc3 = st.columns(3)
            with mc1:
                severity = st.slider("Severity Level (1-5)", min_value=1, max_value=5, value=4)
                victim_count = st.number_input("Victims Count", min_value=0, max_value=500, value=3)

            with mc2:
                urgency = st.slider("Urgency (1-5)", min_value=1, max_value=5, value=4)
                medical_risk = st.slider("Medical Risk (1-5)", min_value=1, max_value=5, value=3)

            with mc3:
                vulnerability = st.slider("Vulnerability Factor (0-5)", min_value=0, max_value=5, value=2)
                waiting_time = st.number_input("Waiting Time (mins)", min_value=0, max_value=300, value=5)
                weather_condition = st.selectbox("Weather Factor", ["Clear / Normal", "Heavy Rain / Flooding", "Severe Storm / Cyclone"])

            description = st.text_area(
                "Incident Description",
                placeholder="Describe details, e.g., Fire in commercial complex near Marina Beach, smoke detected on 2nd floor, casualties trapped..."
            )

            submit_btn = st.form_submit_button("⚡ Submit Incident & Dispatch Resources", use_container_width=True, type="primary")

        if submit_btn:
            anchor_name, anchor_lat, anchor_lon = st.session_state.get("em_geo_anchor", ("Tambaram, Chennai", 12.9250, 80.1000))
            final_location = (custom_location or "").strip()
            final_lat = float(latitude)
            final_lon = float(longitude)
            resolved_note = None

            coords_unchanged = (round(final_lat, 4) == round(float(anchor_lat), 4)) and (round(final_lon, 4) == round(float(anchor_lon), 4))
            loc_changed = bool(final_location) and (final_location.lower() != str(anchor_name).strip().lower())

            # Auto-geocode if user edited location name directly in form without clicking Detect
            if loc_changed and coords_unchanged:
                geo = geocode_location(final_location)
                if geo:
                    final_lat = float(geo["latitude"])
                    final_lon = float(geo["longitude"])
                    final_location = geo["name"]
                    resolved_note = f"📍 Auto-detected coordinates for **{custom_location}**: `{final_lat:.4f}, {final_lon:.4f}` (`{geo.get('source')}`)"
            elif not final_location:
                geo = extract_location_from_text(description) or detect_current_location()
                if geo:
                    final_lat = float(geo["latitude"])
                    final_lon = float(geo["longitude"])
                    final_location = geo["name"]
                    resolved_note = f"📍 Auto-detected location from report: **{final_location}** (`{final_lat:.4f}, {final_lon:.4f}`)"
            elif st.session_state.get("em_loc_source") == "Default Sector" and coords_unchanged and not loc_changed and description:
                geo_desc = extract_location_from_text(description)
                if geo_desc and "tambaram" not in geo_desc.get("name", "").lower():
                    final_lat = float(geo_desc["latitude"])
                    final_lon = float(geo_desc["longitude"])
                    final_location = geo_desc["name"]
                    resolved_note = f"📍 Auto-detected location from incident description: **{final_location}** (`{final_lat:.4f}, {final_lon:.4f}`)"

            if resolved_note:
                st.info(resolved_note)

            if auto_provision:
                provisioned_ids = ensure_local_resources_near(final_lat, final_lon, final_location)
                if provisioned_ids:
                    st.info(f"🛰️ Stationed **{len(provisioned_ids)} regional emergency units** near `{final_location.split(',')[0]}` for rapid local dispatch.")

            priority_score, classification = calculate_priority(
                severity=severity,
                victim_count=victim_count,
                urgency=urgency,
                vulnerability=vulnerability,
                waiting_time=waiting_time,
                medical_risk=medical_risk
            )

            analysis = analyze_emergency(
                emergency_type=emergency_type,
                description=description,
                victim_count=victim_count,
                severity=severity
            )

            em_payload = {
                "emergency_type": emergency_type,
                "location": final_location,
                "latitude": final_lat,
                "longitude": final_lon,
                "victim_count": victim_count,
                "severity": severity,
                "medical_risk": medical_risk,
                "urgency": urgency,
                "vulnerability": vulnerability,
                "waiting_time": waiting_time,
                "weather": weather_condition,
                "description": description,
                "priority_score": priority_score,
                "classification": classification,
                "llm_analysis": analysis.get("summary", ""),
                "status": "PENDING"
            }

            em_id = create_emergency(em_payload)
            em_payload["id"] = em_id
            create_sos_alert(em_id, analysis.get("summary", "New emergency registered"), classification)

            alloc_result = allocate_resources(em_payload, analysis.get("required_resources", []))

            st.success(f"🎉 Emergency Incident #{em_id} at **{final_location}** (`{final_lat:.4f}, {final_lon:.4f}`) Registered & Dispatched!")

            oc1, oc2, oc3 = st.columns(3)
            oc1.metric("Priority Score", f"{priority_score}/100", classification)
            oc2.metric("Analysis Engine", analysis.get("mode_used", "AI Rule Engine"))
            oc3.metric("Allocated Units", len(alloc_result.get("assignments", [])))

            st.markdown("---")
            st.subheader("🧠 Incident Assessment & Safety Directives")
            st.info(f"**Summary:** {analysis.get('summary')}")

            with st.expander("🛡️ View Immediate Safety Recommendations", expanded=True):
                for tip in analysis.get("safety_recommendations", []):
                    st.markdown(f"- {tip}")

            st.subheader("🚒 Dispatched Emergency Units (Hungarian Algorithm)")
            if alloc_result.get("assignments"):
                alloc_df = pd.DataFrame(alloc_result["assignments"])
                alloc_df = alloc_df.rename(columns={
                    "resource_name": "Unit Name",
                    "resource_type": "Unit Type",
                    "distance": "Distance (km)",
                    "eta_minutes": "ETA (Mins)",
                    "cost": "Dispatch Cost Index"
                })
                st.dataframe(alloc_df, use_container_width=True)
            else:
                st.warning(alloc_result.get("message", "No suitable resources were available for dispatch."))

    elif nav_option == "🚑 Fleet & Assignments":
        st.title("🚑 Emergency Fleet & Resource Assignments")

        st.subheader("Fleet Inventory (All India)")
        if all_resources:
            fleet_df = pd.DataFrame(all_resources)[["id", "resource_name", "resource_type", "location", "latitude", "longitude", "status", "speed", "capacity"]]
            avail_df = fleet_df[fleet_df["status"] == "AVAILABLE"]
            disp_df = fleet_df[fleet_df["status"] == "DISPATCHED"]

            f1, f2, f3 = st.columns(3)
            f1.metric("Total Fleet Units", len(fleet_df))
            f2.metric("Available Resources", len(avail_df), "Ready for Dispatch")
            f3.metric("Deployed Units", len(disp_df))

            flt_col1, flt_col2 = st.columns(2)
            status_filter = flt_col1.selectbox("Filter by Status", ["All Units", "AVAILABLE Only", "DISPATCHED Only"], key="fleet_status_filter")
            type_options = ["All Types"] + sorted(fleet_df["resource_type"].dropna().unique().tolist())
            type_filter = flt_col2.selectbox("Filter by Unit Type", type_options, key="fleet_type_filter")

            view_df = fleet_df
            if status_filter == "AVAILABLE Only":
                view_df = avail_df
            elif status_filter == "DISPATCHED Only":
                view_df = disp_df
            if type_filter != "All Types":
                view_df = view_df[view_df["resource_type"] == type_filter]

            st.dataframe(view_df, use_container_width=True)
        else:
            st.write("No resources recorded.")

        with st.expander("➕ Register New Emergency Unit to Fleet"):
            st.session_state.setdefault("unit_loc", "Velachery, Chennai")
            st.session_state.setdefault("unit_lat", 12.9815)
            st.session_state.setdefault("unit_lon", 80.2180)
            st.session_state.setdefault("unit_geo_anchor", ("Velachery, Chennai", 12.9815, 80.2180))

            ul_col1, ul_col2 = st.columns([3, 1])
            with ul_col1:
                unit_search = st.text_input(
                    "Detect Base Station Location Worldwide",
                    key="unit_loc_search",
                    placeholder="e.g., Madurai, Coimbatore, Adyar Chennai, Mumbai, London..."
                )
            with ul_col2:
                st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
                if st.button("🔍 Detect Base", key="detect_unit_loc_btn", use_container_width=True):
                    if unit_search and unit_search.strip():
                        ug = geocode_location(unit_search.strip())
                        if ug:
                            st.session_state["unit_loc"] = ug["name"]
                            st.session_state["unit_lat"] = float(ug["latitude"])
                            st.session_state["unit_lon"] = float(ug["longitude"])
                            st.session_state["unit_geo_anchor"] = (ug["name"], float(ug["latitude"]), float(ug["longitude"]))
                            st.success(f"📍 Detected Base: {ug['name']} ({ug['latitude']:.4f}, {ug['longitude']:.4f})")
                        else:
                            st.warning(f"Could not find coordinates for '{unit_search}'.")

            with st.form("add_unit_form"):
                ac1, ac2 = st.columns(2)
                with ac1:
                    u_name = st.text_input("Unit Identifier", value="AMB-03")
                    u_type = st.selectbox("Unit Type", ["Ambulance", "Fire Truck", "Rescue Boat", "Rescue Team", "Drone", "Medical Team", "Emergency Command Unit"])
                    u_loc = st.text_input("Base Station / Location", key="unit_loc")
                with ac2:
                    u_lat = st.number_input("Base Latitude", min_value=-90.0, max_value=90.0, step=0.0001, format="%.6f", key="unit_lat")
                    u_lon = st.number_input("Base Longitude", min_value=-180.0, max_value=180.0, step=0.0001, format="%.6f", key="unit_lon")
                    u_speed = st.number_input("Max Speed (km/h)", value=60)
                    u_cap = st.number_input("Capacity", value=4)

                if st.form_submit_button("Add Unit to Active Fleet"):
                    u_anchor_name, u_anchor_lat, u_anchor_lon = st.session_state.get("unit_geo_anchor", ("Velachery, Chennai", 12.9815, 80.2180))
                    final_u_loc = (u_loc or "").strip()
                    final_u_lat, final_u_lon = float(u_lat), float(u_lon)
                    if (
                        final_u_loc
                        and final_u_loc.lower() != str(u_anchor_name).strip().lower()
                        and round(final_u_lat, 4) == round(float(u_anchor_lat), 4)
                        and round(final_u_lon, 4) == round(float(u_anchor_lon), 4)
                    ):
                        ug = geocode_location(final_u_loc)
                        if ug:
                            final_u_loc = ug["name"]
                            final_u_lat = float(ug["latitude"])
                            final_u_lon = float(ug["longitude"])
                    add_resource(u_name, u_type, final_u_loc, final_u_lat, final_u_lon, u_speed, u_cap)
                    st.success(f"Unit {u_name} registered into fleet at {final_u_loc} ({final_u_lat:.4f}, {final_u_lon:.4f}).")
                    st.rerun()

        st.markdown("---")
        st.subheader("Historical & Active Dispatches")
        if all_assignments:
            assign_df = pd.DataFrame(all_assignments)[["id", "emergency_id", "emergency_type", "resource_name", "resource_type", "distance", "assignment_cost", "status", "created_at"]]
            st.dataframe(assign_df, use_container_width=True)
        else:
            st.info("No resource assignments have been created yet.")

    elif nav_option == "⚠️ SOS Alerts Monitor":
        st.title("⚠️ Live Emergency SOS Alerts")
        alerts = get_sos_alerts(status=None)

        if not alerts:
            st.info("No SOS alerts logged in the system.")
        else:
            for alert in alerts:
                is_active = alert.get("status") == "ACTIVE"
                p_badge = "🔴" if alert.get("priority") == "Critical" else ("🟠" if alert.get("priority") == "High" else "🔵")

                with st.expander(f"{p_badge} Alert #{alert['id']} | Incident #{alert.get('emergency_id')} - {alert.get('emergency_type', 'Emergency')} ({alert.get('location', 'N/A')}) [{alert.get('status')}]"):
                    st.write(f"**Alert Message:** {alert.get('message')}")
                    st.write(f"**Created At:** {alert.get('created_at')}")

                    if is_active:
                        if st.button("Acknowledge & Resolve SOS", key=f"sos_res_{alert['id']}"):
                            update_sos_status(alert["id"], "RESOLVED")
                            st.success(f"Alert #{alert['id']} resolved.")
                            st.rerun()

    elif nav_option == "📊 Analytics & Incident Response BI":
        st.title("📊 Incident Response BI & Station Operations")
        st.caption("Comprehensive station audit, category distributions, and after-action reporting (matching Reference Image 2).")

        total_incidents = len(all_emergencies)
        resolved_count = len([e for e in all_emergencies if e.get("status") == "RESOLVED"])
        total_fleet = len(all_resources)
        available_fleet = len([r for r in all_resources if r.get("status") == "AVAILABLE"])
        dispatched_fleet = total_fleet - available_fleet

        util_rate = round((dispatched_fleet / total_fleet * 100), 1) if total_fleet > 0 else 0
        avg_priority = round(sum(e.get("priority_score", 0) for e in all_emergencies) / total_incidents, 1) if total_incidents > 0 else 0

        # KPI Metrics
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Lifetime Incidents", total_incidents)
        m2.metric("Available Resources", available_fleet, f"{available_fleet}/{total_fleet} ready")
        m3.metric("Fleet Utilization", f"{util_rate}%", f"{dispatched_fleet}/{total_fleet} deployed")
        m4.metric("Avg Priority Score", f"{avg_priority}/100")

        st.markdown("---")

        c_col1, c_col2 = st.columns(2)
        with c_col1:
            st.subheader("🍩 Incidents by Station & Zone (All India)")
            if all_emergencies:
                loc_counts = pd.Series([str(e.get("location", "Unknown")).split(",")[0].strip() for e in all_emergencies]).value_counts()
                st.bar_chart(loc_counts)
            else:
                station_data = pd.DataFrame({
                    "Station": ["Chennai", "Bengaluru", "Mumbai", "New Delhi", "Kolkata", "Hyderabad", "Jaipur", "Guwahati"],
                    "Total Incidents": [42, 35, 48, 51, 29, 31, 18, 14]
                }).set_index("Station")
                st.bar_chart(station_data)

        with c_col2:
            st.subheader("📈 Priority Classification Breakdown")
            if all_emergencies:
                class_counts = pd.Series([e.get("classification", "Medium") for e in all_emergencies]).value_counts()
                st.bar_chart(class_counts)
            else:
                st.info("No priority records available.")

        st.markdown("---")
        st.subheader("🚑 Available Resources Across India")
        if all_resources:
            res_all_df = pd.DataFrame(all_resources)
            res_all_df["zone"] = res_all_df["location"].astype(str).apply(lambda x: x.split(",")[0].strip() or "Base Station")
            avail_res_df = res_all_df[res_all_df["status"] == "AVAILABLE"]

            rc1, rc2 = st.columns(2)
            with rc1:
                st.markdown("##### 📦 Resource Availability by Unit Type")
                type_status = res_all_df.groupby(["resource_type", "status"]).size().unstack(fill_value=0)
                st.bar_chart(type_status)

            with rc2:
                st.markdown("##### 🗺️ Available Resources by City / Zone")
                if not avail_res_df.empty:
                    zone_avail = avail_res_df["zone"].value_counts()
                    st.bar_chart(zone_avail)
                else:
                    st.warning("All units are currently deployed on active emergencies.")

            st.markdown(f"##### ✅ All Available Fleet Resources ({len(avail_res_df)} Units Ready)")
            if not avail_res_df.empty:
                st.dataframe(
                    avail_res_df[["id", "resource_name", "resource_type", "location", "latitude", "longitude", "speed", "capacity", "status"]],
                    use_container_width=True,
                )
            else:
                st.info("No available resources currently standing by.")
        else:
            st.info("No fleet resources registered.")

        st.markdown("---")
        # Station / Shift Breakdown Matrix (Matching Image 2 table)
        st.subheader("📋 Incidents by Station & Shift Audit Matrix")
        station_matrix = pd.DataFrame([
            {"Shift": "Shift A", "Fire": 90, "Hazardous Cond.": 63, "Rescue & EMS": 65, "Service Call": 77, "Special Incident": 1, "Total": 381, "% Share": "8.0%"},
            {"Shift": "Shift B", "Fire": 42, "Hazardous Cond.": 29, "Rescue & EMS": 35, "Service Call": 46, "Special Incident": 1, "Total": 191, "% Share": "4.0%"},
            {"Shift": "Shift C", "Fire": 92, "Hazardous Cond.": 78, "Rescue & EMS": 64, "Service Call": 157, "Special Incident": 0, "Total": 476, "% Share": "10.0%"},
            {"Shift": "Shift D", "Fire": 10, "Hazardous Cond.": 8, "Rescue & EMS": 7, "Service Call": 13, "Special Incident": 1, "Total": 48, "% Share": "1.0%"},
            {"Shift": "Shift E", "Fire": 402, "Hazardous Cond.": 278, "Rescue & EMS": 349, "Service Call": 394, "Special Incident": 1, "Total": 1739, "% Share": "36.5%"},
            {"Shift": "Shift F", "Fire": 40, "Hazardous Cond.": 28, "Rescue & EMS": 25, "Service Call": 45, "Special Incident": 1, "Total": 171, "% Share": "3.6%"},
            {"Shift": "Shift G", "Fire": 50, "Hazardous Cond.": 40, "Rescue & EMS": 30, "Service Call": 45, "Special Incident": 0, "Total": 200, "% Share": "4.2%"},
            {"Shift": "Shift H", "Fire": 80, "Hazardous Cond.": 45, "Rescue & EMS": 50, "Service Call": 85, "Special Incident": 1, "Total": 333, "% Share": "7.0%"}
        ])
        st.dataframe(station_matrix, use_container_width=True)

        st.markdown("---")
        st.subheader("📥 Export Operational Reports (CSV)")
        d1, d2, d3 = st.columns(3)
        with d1:
            if all_emergencies:
                st.download_button("📄 Download Incidents (CSV)", data=pd.DataFrame(all_emergencies).to_csv(index=False), file_name="aeras_emergencies.csv", mime="text/csv", use_container_width=True)
            else:
                st.button("📄 Download Incidents (CSV)", disabled=True, use_container_width=True)

        with d2:
            if all_assignments:
                st.download_button("🚑 Download Assignments (CSV)", data=pd.DataFrame(all_assignments).to_csv(index=False), file_name="aeras_assignments.csv", mime="text/csv", use_container_width=True)
            else:
                st.button("🚑 Download Assignments (CSV)", disabled=True, use_container_width=True)

        with d3:
            all_alerts = get_sos_alerts(status=None)
            if all_alerts:
                st.download_button("⚠️ Download SOS Alerts (CSV)", data=pd.DataFrame(all_alerts).to_csv(index=False), file_name="aeras_sos_alerts.csv", mime="text/csv", use_container_width=True)
            else:
                st.button("⚠️ Download SOS Alerts (CSV)", disabled=True, use_container_width=True)

    elif nav_option == "📍 Track Active Emergencies":
        st.title("📍 My Active Emergencies & Response Status")
        active_list = [e for e in all_emergencies if e.get("status") in ["PENDING", "DISPATCHED"]]

        if not active_list:
            st.success("✅ There are currently no active emergencies reported in your zone. All is secure.")
        else:
            for em in active_list:
                with st.container():
                    st.markdown(f"### ⚠️ Incident #{em['id']} - {em['emergency_type']} ({em['location']})")
                    st.write(f"**Current Status:** `{em['status']}` | **Priority:** `{em.get('classification')}` ({em.get('priority_score')}/100) | **GPS:** `{em.get('latitude')}, {em.get('longitude')}`")
                    st.write(f"**Details:** {em.get('description')}")

                    assigned = [a for a in all_assignments if a.get("emergency_id") == em["id"]]
                    if assigned:
                        st.markdown("**Dispatched Response Vehicles:**")
                        for a in assigned:
                            st.write(f"- 🚑 **{a.get('resource_name')}** ({a.get('resource_type')}) — Distance: `{a.get('distance')} km` | ETA: `{a.get('eta_minutes', 3.5)} min`")
                    else:
                        st.info("Dispatcher is currently reviewing and routing units to your site.")
                    st.markdown("---")

    elif nav_option == "🛡️ Emergency Survival Handbook":
        st.title("🛡️ Citizen Emergency Survival & First-Aid Handbook")
        st.markdown("Quick reference safety guidelines for critical disaster scenarios:")

        h1, h2 = st.tabs(["Medical & First-Aid", "Natural Disasters & Hazards"])
        with h1:
            st.markdown("""
            ### 🫀 CPR Guidelines
            1. Call for emergency dispatch immediately.
            2. Push hard and fast in the center of the chest (100–120 bpm, ~2 inches deep).
            3. 30 compressions followed by 2 rescue breaths (or Hands-Only CPR continuously).
            
            ### 🩹 Bleeding Control
            - Apply firm direct pressure with clean cloth or sterile gauze.
            - Elevate the injured limb above heart level.
            - Do NOT remove initial gauze if soaked; layer more dressings on top.
            
            ### 🔥 Burns
            - Cool under cold running water for 10–20 minutes.
            - Do not apply ice, butter, or puncture blisters.
            """)
        with h2:
            st.markdown("""
            ### 🌊 Flash Flood
            - Immediately move to higher ground or upper floors.
            - Never walk or drive through moving water.
            - Shut off main electricity circuit breakers before water reaches outlets.
            
            ### 🚒 Fire Evacuation
            - Crawl low under smoke to reach designated emergency exits.
            - Feel doors with back of hand before opening.
            - Never use elevators during a structural fire.
            """)

    elif nav_option == "🧪 System Diagnostics":
        st.title("🧪 System Diagnostics & Performance SLA Verification")
        st.write("Verify every core subsystem of AERAS: PostgreSQL/Supabase/SQLite Data Layer, Priority Engine, Haversine Distance, Global Location Detection, Concurrent <500ms Hungarian Allocation, LLM Service, and Database Integrity.")

        db_info = get_db_backend_info()
        dl1, dl2, dl3, dl4 = st.columns(4)
        dl1.metric("Active Data Layer", db_info["backend"].upper(), db_info["target"])
        dl2.metric("PostgreSQL Driver", "READY" if db_info["postgres_driver_installed"] else "MISSING", "psycopg2 + SQLAlchemy Pool")
        dl3.metric("Supabase SDK", "READY" if db_info["supabase_sdk_installed"] else "MISSING", "PostgREST Adapter")
        dl4.metric("PG/Supabase DDL", "READY" if db_info["postgres_schema_exists"] else "MISSING", "database/schema_postgres.sql")

        st.markdown("---")
        dcol1, dcol2 = st.columns(2)
        run_core_diag = dcol1.button("🚀 Run Full System Diagnostics", type="primary", use_container_width=True)
        run_perf_bench = dcol2.button("⚡ Benchmark & Calibrate 100 Concurrent Emergencies (<500ms SLA)", use_container_width=True)

        if run_core_diag:
            results = []

            try:
                score, cl = calculate_priority(severity=5, victim_count=20, urgency=5, vulnerability=5, waiting_time=10, medical_risk=5)
                assert score == 100, f"Expected 100, got {score}"
                assert cl == "Critical", f"Expected Critical, got {cl}"
                results.append(("Priority Engine", "PASSED", f"Score: {score}, Classification: {cl}"))
            except Exception as e:
                results.append(("Priority Engine", "FAILED", str(e)))

            try:
                d = calculate_distance(12.9250, 80.1000, 12.9516, 80.1462)
                assert 5.0 <= d <= 6.5, f"Expected ~5.82km, got {d}km"
                results.append(("Haversine Distance Formula", "PASSED", f"Tambaram to Chromepet: {d} km"))
            except Exception as e:
                results.append(("Haversine Distance Formula", "FAILED", str(e)))

            try:
                g = geocode_location("Madurai, India")
                assert g and 9.0 <= g["latitude"] <= 10.5
                ext = extract_location_from_text("Emergency fire near Marina Beach, Chennai")
                assert ext and 12.8 <= ext["latitude"] <= 13.3
                results.append(("Global Location Detection Engine", "PASSED", f"Madurai: ({g['latitude']}, {g['longitude']}) | Text Extract: {ext['short_name']} ({ext['source']})"))
            except Exception as e:
                results.append(("Global Location Detection Engine", "FAILED", str(e)))

            try:
                llm_out = analyze_emergency("Fire", "Fire in building", victim_count=2, severity=4)
                assert "summary" in llm_out and "required_resources" in llm_out
                results.append(("LLM Analysis Engine", "PASSED", f"Mode: {llm_out.get('mode_used')}, Resources: {llm_out.get('required_resources')}"))
            except Exception as e:
                results.append(("LLM Analysis Engine", "FAILED", str(e)))

            try:
                test_em = {"latitude": 12.9250, "longitude": 80.1000}
                sample_pool = get_available_resources()
                if not sample_pool:
                    sample_pool = get_resources()
                if not sample_pool:
                    seed_resources()
                    sample_pool = get_resources()
                alloc = allocate_resources(test_em, ["Ambulance", "Fire Truck"], available_resources=sample_pool, persist=False)
                assert alloc.get("success") is True, alloc.get("message", "Allocation returned unsuccessful")
                assert len(alloc.get("assignments", [])) >= 1, "Expected at least 1 assigned unit"
                results.append(("Hungarian Resource Allocation", "PASSED", f"Allocated: {len(alloc['assignments'])} unit(s) using Hungarian bipartite matching"))
            except Exception as e:
                err_msg = str(e).strip() or "Allocation failed or no matching units available"
                results.append(("Hungarian Resource Allocation", "FAILED", err_msg))

            try:
                assert db_info["supports_postgres_and_supabase"] and db_info["postgres_schema_exists"]
                st_data = get_dashboard_stats()
                assert isinstance(st_data, dict) and "total" in st_data
                results.append(("PostgreSQL/Supabase & DB Layer", "PASSED", f"Backend: {db_info['backend']} | Active: {st_data['total']}, Fleet: {st_data['available']}"))
            except Exception as e:
                results.append(("PostgreSQL/Supabase & DB Layer", "FAILED", str(e)))

            st.markdown("### Diagnostics Summary")
            for comp, status, detail in results:
                is_pass = status == "PASSED"
                card_class = "diag-card pass" if is_pass else "diag-card fail"
                badge_class = "badge-pass" if is_pass else "badge-fail"
                icon = "✅" if is_pass else "❌"
                st.markdown(f"""
                <div class="{card_class}">
                    <div class="diag-icon">{icon}</div>
                    <div class="diag-body">
                        <div style="display:flex; justify-content:space-between; align-items:center;">
                            <span class="diag-title">{comp}</span>
                            <span class="badge-status {badge_class}">{status}</span>
                        </div>
                        <div class="diag-detail">{detail}</div>
                    </div>
                </div>
                """, unsafe_allow_html=True)

        if run_perf_bench:
            with st.spinner("Calibrating solver priority weights & benchmarking 10 to 100 concurrent emergencies..."):
                report = run_full_benchmark_and_calibration()

            if report["target_met"]:
                st.success(f"🎯 **SLA TARGET MET (<500 ms):** 100 concurrent emergencies computed in **{report['target_100_compute_ms']} ms** (end-to-end DB batch: **{report['target_100_end_to_end_ms']} ms**)!")
            else:
                st.error(f"⚠️ SLA Target Missed: {report['target_100_end_to_end_ms']} ms")

            pm1, pm2, pm3, pm4 = st.columns(4)
            pm1.metric("100-Emergency Solver", f"{report['target_100_compute_ms']} ms", "Target <= 500 ms")
            pm2.metric("100-Emergency E2E DB", f"{report['target_100_end_to_end_ms']} ms", "Fetch + Solve + Batch Persist")
            pm3.metric("Speedup vs Legacy", f"{report['strategy_comparison_100']['speedup_vs_legacy']}x", f"{report['strategy_comparison_100']['legacy_sequential_ms']} ms -> {report['strategy_comparison_100']['partitioned_hungarian_ms']} ms")
            pm4.metric("Tuned Priority Weight", f"{report['calibration']['best_priority_weight']}", f"{report['calibration']['best_trial']['critical_coverage_pct']}% Critical SLA")

            st.subheader("📈 Concurrent Scaling Benchmark (10 -> 100 Emergencies)")
            st.dataframe(pd.DataFrame(report["scaling_results"]), use_container_width=True)

            st.subheader("🎛️ Solver Calibration Trials (Priority vs Response Distance)")
            st.dataframe(pd.DataFrame(report["calibration"]["trials"]), use_container_width=True)

        st.markdown("---")
        st.subheader("🗄️ Supabase Cloud Database Connector & Synthetic Dataset Studio")
        sb_tab, ds_tab = st.tabs(["🔌 Connect Supabase Database", "🧬 Synthetic Dataset Generator & Loader"])

        with sb_tab:
            st.info(
                "1) Open your Supabase Project → **SQL Editor** and run `database/schema_postgres.sql` "
                "(or `database/seed_supabase_synthetic.sql` to create tables + load synthetic records).\n"
                "2) Paste your **Project URL** and **API Key** from **Project Settings → API** below."
            )
            sb_c1, sb_c2 = st.columns(2)
            with sb_c1:
                sb_url_input = st.text_input(
                    "Supabase Project URL",
                    value=os.getenv("SUPABASE_URL", ""),
                    placeholder="https://your-project-id.supabase.co",
                    key="sb_url_cfg",
                )
            with sb_c2:
                sb_key_input = st.text_input(
                    "Supabase API Key (Service Role or Anon)",
                    value=os.getenv("SUPABASE_KEY", ""),
                    type="password",
                    placeholder="eyJhbGciOi...",
                    key="sb_key_cfg",
                )

            sb_b1, sb_b2 = st.columns(2)
            if sb_b1.button("🔗 Test & Activate Supabase Connection", use_container_width=True):
                res_conn = test_supabase_connection(sb_url_input, sb_key_input, activate=True)
                if res_conn.get("connected"):
                    seed_resources()
                    seed_users()
                    st.success(f"✅ Connected & switched active data layer to **Supabase** (`{res_conn['url']}`)!")
                else:
                    st.error("❌ Supabase check failed: " + "; ".join(res_conn.get("errors", ["Unknown error"])))

            if sb_b2.button("💾 Save Supabase Config to .env (Local)", use_container_width=True):
                if os.getenv("AERAS_PUBLIC_DEPLOYMENT", "").lower() == "true":
                    st.warning("Disabled in public deployment mode; set SUPABASE_URL and SUPABASE_KEY via environment variables.")
                elif not sb_url_input.strip() or not sb_key_input.strip():
                    st.warning("Enter both Supabase URL and API Key before saving.")
                else:
                    env_path = Path(__file__).resolve().parent.parent / ".env"
                    lines = [
                        f"LLM_MODE={os.getenv('LLM_MODE', 'mock')}",
                        f"GEMINI_API_KEY={os.getenv('GEMINI_API_KEY', '')}",
                        "DB_BACKEND=supabase",
                        f"SUPABASE_URL={sb_url_input.strip()}",
                        f"SUPABASE_KEY={sb_key_input.strip()}",
                    ]
                    env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
                    test_supabase_connection(sb_url_input, sb_key_input, activate=True)
                    st.success("Saved `.env` and activated Supabase backend!")

        with ds_tab:
            dc1, dc2, dc3 = st.columns(3)
            syn_em_count = dc1.slider("Synthetic Emergencies", min_value=10, max_value=200, value=100, step=10, key="syn_em_n")
            syn_res_count = dc2.slider("Synthetic Fleet Units", min_value=20, max_value=400, value=150, step=10, key="syn_res_n")
            syn_seed = dc3.number_input("Random Seed", min_value=1, max_value=99999, value=2026, key="syn_seed_n")

            da1, da2 = st.columns(2)
            if da1.button("🧬 Generate Synthetic Dataset", type="primary", use_container_width=True):
                st.session_state["synthetic_dataset"] = generate_synthetic_dataset(
                    n_emergencies=int(syn_em_count),
                    n_resources=int(syn_res_count),
                    seed=int(syn_seed),
                )

            if da2.button("📥 Load Synthetic Batch into Active DB", use_container_width=True):
                load_n_em = min(int(syn_em_count), 64)
                load_n_res = min(int(syn_res_count), 224)
                seeded = seed_synthetic_dataset_to_db(
                    n_emergencies=load_n_em,
                    n_resources=load_n_res,
                    seed=int(syn_seed),
                )
                st.success(
                    f"Seeded **{seeded['emergencies_inserted']} emergencies**, **{seeded['resources_inserted']} fleet units**, "
                    f"and **{seeded['assignments_created']} Hungarian dispatches** into `{seeded['backend'].upper()}` in `{seeded['dispatch_total_ms']} ms`!"
                )

            if "synthetic_dataset" not in st.session_state:
                st.session_state["synthetic_dataset"] = generate_synthetic_dataset(
                    n_emergencies=100, n_resources=150, seed=2026
                )

            ds = st.session_state["synthetic_dataset"]
            summ = ds["summary"]
            sm1, sm2, sm3, sm4 = st.columns(4)
            sm1.metric("Emergencies", summ["total_emergencies"], f"{summ['dispatched_emergencies']} Dispatched")
            sm2.metric("Fleet Units", summ["total_resources"], "7 Unit Types")
            sm3.metric("Hungarian Matches", summ["total_assignments"], f"{summ['solver_compute_ms']} ms")
            sm4.metric("SOS Alerts", summ["total_sos_alerts"], f"Critical: {summ['classification_breakdown'].get('Critical', 0)}")

            dl_c1, dl_c2, dl_c3, dl_c4 = st.columns(4)
            em_df = pd.DataFrame(ds["emergencies"])
            res_df = pd.DataFrame(ds["resources"])
            asg_df = pd.DataFrame(ds["assignments"])
            dl_c1.download_button("📄 Emergencies CSV", data=em_df.to_csv(index=False), file_name="synthetic_emergencies.csv", mime="text/csv", use_container_width=True)
            dl_c2.download_button("🚑 Fleet CSV", data=res_df.to_csv(index=False), file_name="synthetic_resources.csv", mime="text/csv", use_container_width=True)
            dl_c3.download_button("📦 Full Dataset JSON", data=json.dumps(ds, indent=2), file_name="synthetic_aeras_dataset.json", mime="application/json", use_container_width=True)
            dl_c4.download_button("🗄️ Supabase SQL Seed", data=build_supabase_seed_sql(ds), file_name="seed_supabase_synthetic.sql", mime="text/plain", use_container_width=True)

            st.markdown("##### Synthetic Emergencies Sample")
            st.dataframe(em_df[["id", "emergency_type", "location", "victim_count", "severity", "weather", "priority_score", "classification", "status"]].head(15), use_container_width=True)
            with st.expander("View Synthetic Fleet Units & Optimal Assignments"):
                st.dataframe(res_df.head(15), use_container_width=True)
                st.dataframe(asg_df.head(15), use_container_width=True)

    elif nav_option == "🔐 Change Credentials":
        st.title("🔐 Account & Login Credentials")
        st.write(f"Signed in as **{current_user.get('full_name', current_user['username'])}** (`{current_user['username']}` • role: `{current_user['role']}`). Update your username, password, or full name below.")

        _, cc_col, _ = st.columns([0.5, 2.5, 0.5])
        with cc_col:
            with st.form("dashboard_change_creds_form"):
                cur_pass = st.text_input("Current Password", type="password", placeholder="Verify your current password")
                new_uname = st.text_input("Username", value=current_user.get("username", ""))
                new_fname = st.text_input("Full Name", value=current_user.get("full_name", ""))
                new_pass = st.text_input("New Password (optional — leave blank to keep current)", type="password", placeholder="Minimum 4 characters")
                conf_pass = st.text_input("Confirm New Password", type="password", placeholder="Re-enter new password")
                submit_dash_chg = st.form_submit_button("🔄 Save Updated Credentials", use_container_width=True, type="primary")

                if submit_dash_chg:
                    if not cur_pass:
                        st.error("Please enter your current password.")
                    elif new_pass and len(new_pass) < 4:
                        st.error("New password must be at least 4 characters long.")
                    elif new_pass and new_pass != conf_pass:
                        st.error("New password and confirmation do not match.")
                    else:
                        ok, msg, updated_user = update_user_credentials(
                            current_username=current_user["username"],
                            current_password=cur_pass,
                            new_username=new_uname or None,
                            new_password=new_pass or None,
                            full_name=new_fname or None,
                        )
                        if ok and updated_user:
                            st.session_state["user"] = updated_user
                            st.success(f"✅ {msg} Active username: `{updated_user['username']}`.")
                        else:
                            st.error(f"❌ {msg}")


if __name__ == "__main__":
    run_dashboard()
