# =============================================================================
# Dashboard Electro Ucayali S.A. — v2 Light
# Interfaz: light mode + navegación por tabs superiores
# =============================================================================

import io
import os
import math
import datetime

import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from supabase import create_client, Client

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT, TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    HRFlowable, Image as RLImage, PageBreak,
    Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

st.set_page_config(
    page_title="Electro Ucayali — Panel Energético",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="collapsed",
    menu_items={},
)

# ── Credenciales ──────────────────────────────────────────────────────────────
def _get_secret(nombre: str, defecto: str = "") -> str:
    try:
        if nombre in st.secrets:
            return st.secrets[nombre]
    except Exception:
        pass
    return os.environ.get(nombre, defecto)

SUPABASE_URL = _get_secret("SUPABASE_URL")
SUPABASE_KEY = _get_secret("SUPABASE_KEY")
TABLE = "eluc_resumen"
MODO_DEMO = not SUPABASE_URL or not SUPABASE_KEY

COLS_ANTIGUEDAD = [
    "n_titulares", "titulares_mas_10", "titulares_5_10", "titulares_menos_5",
    "titulares_con_corte", "altas_antes_2000", "altas_2000s", "altas_2010s", "altas_2020s",
]

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_RESUMEN  = os.path.join(BASE_DIR, "Cargar Datos", "eluc_resumen.csv")
CSV_ALTAS    = os.path.join(BASE_DIR, "Cargar Datos", "eluc_altas_por_anio.csv")
CSV_TOTALES  = os.path.join(BASE_DIR, "Cargar Datos", "eluc_totales.csv")

@st.cache_resource
def get_supabase():
    return create_client(SUPABASE_URL, SUPABASE_KEY)

def _normalizar_df(df: pd.DataFrame) -> pd.DataFrame:
    df["consumo_kwh"] = pd.to_numeric(df["consumo_kwh"], errors="coerce").fillna(0)
    df["facturacion"]  = pd.to_numeric(df["facturacion"],  errors="coerce").fillna(0)
    df["periodo"]      = df["periodo"].astype(str)
    df["anio"]         = df["periodo"].str[:4].astype(int)
    df["mes"]          = df["periodo"].str[4:6].astype(int)
    for c in ["n_titulares","titulares_mas_10","titulares_5_10","titulares_menos_5",
              "titulares_con_corte","altas_antes_2000","altas_2000s","altas_2010s","altas_2020s"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0).astype(int)
    df["status_cliente"] = df["status_cliente"].fillna("DESCONOCIDO").str.upper()
    df["tarifa"]         = df["tarifa"].fillna("SIN TARIFA").str.upper()
    for col in ["departamento", "provincia", "distrito"]:
        if col in df.columns:
            df[col] = df[col].str.upper()
    df["precio_kwh"] = df.apply(
        lambda r: round(r["facturacion"] / r["consumo_kwh"], 4) if r["consumo_kwh"] > 0 else 0, axis=1)
    return df

@st.cache_data(ttl=3600)
def load_data() -> pd.DataFrame | None:
    if MODO_DEMO:
        try:
            df = pd.read_csv(CSV_RESUMEN, dtype=str)
            return _normalizar_df(df)
        except Exception as e:
            st.error(f"No se encontró el CSV de datos: {e}")
            return None
    try:
        sb = get_supabase()
        all_rows = []
        page_size = 1000
        offset = 0
        select_cols = (
            "departamento,provincia,distrito,tarifa,periodo,"
            "consumo_kwh,facturacion,status_cliente,"
            + ",".join(COLS_ANTIGUEDAD)
        )
        while True:
            resp = sb.table(TABLE).select(select_cols).range(offset, offset + page_size - 1).execute()
            rows = resp.data
            if not rows:
                break
            all_rows.extend(rows)
            if len(rows) < page_size:
                break
            offset += page_size
        if not all_rows:
            return None
        return _normalizar_df(pd.DataFrame(all_rows))
    except Exception as e:
        st.error(f"Error al conectar con Supabase: {e}")
        return None

MESES_CORTO = ["Ene","Feb","Mar","Abr","May","Jun","Jul","Ago","Sep","Oct","Nov","Dic"]

MODULOS = [
    {"key": "CONSUMO",    "label": "⚡ Consumo",    "color": "#2563eb"},
    {"key": "GEOGRAFIA",  "label": "🗺️ Geografía",   "color": "#16a34a"},
    {"key": "TARIFAS",    "label": "💰 Tarifas",     "color": "#d97706"},
    {"key": "CLIENTES",   "label": "👥 Clientes",    "color": "#7c3aed"},
    {"key": "EFICIENCIA", "label": "📈 Eficiencia",  "color": "#db2777"},
    {"key": "PROYECCION", "label": "🔮 Proyección",  "color": "#0891b2"},
]
MOD_ACCENT  = {m["key"]: m["color"] for m in MODULOS}
MOD_LABELS  = {
    "CONSUMO":    "Análisis de Consumo Energético",
    "GEOGRAFIA":  "Geografía y Territorio",
    "TARIFAS":    "Estructura Tarifaria",
    "CLIENTES":   "Cartera de Clientes",
    "EFICIENCIA": "Eficiencia Operacional",
    "PROYECCION": "Proyección y Regresión Lineal",
}
MOD_NUMBER   = {m["key"]: i+1 for i, m in enumerate(MODULOS)}
LINE_PALETTE = ["#3b5bdb","#16a34a","#f59e0b","#e03131","#9c36b5","#0891b2",
                "#ec4899","#14b8a6","#f97316","#8b5cf6"]

@st.cache_data(ttl=3600)
def load_altas() -> dict:
    if MODO_DEMO:
        try:
            df = pd.read_csv(CSV_ALTAS)
            return {int(row["anio"]): int(row["n_altas"]) for _, row in df.iterrows()}
        except Exception:
            return {}
    try:
        sb = get_supabase()
        resp = sb.table("eluc_altas_por_anio").select("anio,n_altas").execute()
        return {row["anio"]: row["n_altas"] for row in resp.data}
    except Exception:
        return {}

@st.cache_data(ttl=3600)
def load_totales() -> dict:
    if MODO_DEMO:
        try:
            df = pd.read_csv(CSV_TOTALES)
            return {row["clave"]: int(row["valor"]) for _, row in df.iterrows()}
        except Exception:
            return {}
    try:
        sb = get_supabase()
        resp = sb.table("eluc_totales").select("clave,valor").execute()
        return {row["clave"]: row["valor"] for row in resp.data}
    except Exception:
        return {}

ALTAS_HISTORICAS = load_altas()
TOTALES = load_totales()

# ── Helpers ───────────────────────────────────────────────────────────────────
def fmt(v: float) -> str:
    if v >= 1_000_000: return f"{v/1e6:.1f}M"
    if v >= 1_000:     return f"{v/1e3:.0f}K"
    return f"{int(v):,}"

def fmt_soles(v: float) -> str:
    if v >= 1_000_000: return f"S/ {v/1e6:.2f}M"
    if v >= 1_000:     return f"S/ {v/1e3:.1f}K"
    return f"S/ {v:,.2f}"

def periodo_a_label(periodo_str: str) -> str:
    try:
        anio = int(str(periodo_str)[:4])
        mes  = int(str(periodo_str)[4:6])
        return f"{MESES_CORTO[mes-1]} {str(anio)[2:]}"
    except Exception:
        return str(periodo_str)

TXT       = "#1e293b"
FONT_DICT = dict(family="Inter, system-ui, sans-serif", color="#1e293b", size=11)
AXIS_STD  = dict(
    gridcolor="#e2e8f0", linecolor="#cbd5e1", zeroline=False,
    tickfont=dict(color="#334155", size=10),
    title_font=dict(color="#334155", size=11),
)

def base_layout(height: int = 300) -> dict:
    return dict(
        plot_bgcolor="#ffffff", paper_bgcolor="#ffffff",
        font=FONT_DICT,
        margin=dict(l=55, r=20, t=35, b=60),
        height=height,
        xaxis=dict(**AXIS_STD),
        yaxis=dict(**AXIS_STD),
    )

def axis_x_mensual(n: int) -> dict:
    return dict(
        type="category",
        gridcolor="#e2e8f0", linecolor="#e2e8f0", zeroline=False,
        tickangle=-45,
        tickfont=dict(color=TXT, size=10),
        title_font=dict(color=TXT, size=11),
        nticks=min(n, 18),
        automargin=True,
    )

def fig_to_image(fig, width=800, height=360):
    try:
        fig.update_layout(paper_bgcolor="white", plot_bgcolor="white")
        return fig.to_image(format="png", width=width, height=height, scale=2)
    except Exception:
        return None

# ── CSS Light Mode ────────────────────────────────────────────────────────────
CSS = """
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

    html, body, .stApp {
        background-color: #f8fafc !important;
        font-family: 'Inter', system-ui, sans-serif !important;
    }

    /* Header */
    header[data-testid="stHeader"] {
        height: 0 !important; min-height: 0 !important;
        padding: 0 !important; background: transparent !important;
        display: none !important;
    }
    [data-testid="stDecoration"]               { display: none !important; }
    [data-testid="stToolbar"]                  { display: none !important; }
    [data-testid="stToolbar"] > div:last-child { display: none !important; }
    .block-container { padding-top: 1rem !important; padding-bottom: 1.5rem !important; }

    /* Main area */
    section[data-testid="stMain"] { background-color: #f8fafc !important; }
    section[data-testid="stMain"] * { color: #1e293b !important; }

    /* Sidebar oculto */
    [data-testid="stSidebar"] { display: none !important; }
    [data-testid="collapsedControl"] { display: none !important; }

    /* Métricas */
    [data-testid="metric-container"] {
        background: #ffffff !important;
        border: 1px solid #e2e8f0 !important;
        border-radius: 10px !important;
        padding: 16px 18px !important;
        box-shadow: 0 1px 3px rgba(0,0,0,0.05) !important;
    }
    [data-testid="stMetricLabel"] p {
        font-size: 11px !important; color: #64748b !important;
        text-transform: uppercase !important; letter-spacing: 0.5px !important;
        font-weight: 600 !important;
    }
    [data-testid="stMetricValue"] {
        font-size: 24px !important; font-weight: 700 !important; color: #0f172a !important;
    }
    [data-testid="stMetricDelta"] { font-size: 12px !important; }

    /* Tipografía */
    h1 { font-size: 22px !important; font-weight: 700 !important; color: #0f172a !important; }
    h2 { font-size: 18px !important; font-weight: 700 !important; color: #1e293b !important; }
    h3 { font-size: 14px !important; font-weight: 600 !important; color: #334155 !important; }

    /* Tabs */
    [data-testid="stTabs"] [data-baseweb="tab-list"] {
        background: #ffffff !important;
        border-bottom: 2px solid #e2e8f0 !important;
        border-radius: 0 !important;
        gap: 0 !important;
        padding: 0 !important;
    }
    [data-testid="stTabs"] [data-baseweb="tab"] {
        font-size: 13px !important;
        font-weight: 600 !important;
        color: #64748b !important;
        padding: 10px 20px !important;
        border-radius: 0 !important;
        background: transparent !important;
        border-bottom: 2px solid transparent !important;
    }
    [data-testid="stTabs"] [aria-selected="true"] {
        color: #2563eb !important;
        border-bottom: 2px solid #2563eb !important;
        background: transparent !important;
    }
    [data-testid="stTabs"] [data-baseweb="tab-panel"] {
        padding-top: 1.2rem !important;
        background: transparent !important;
    }

    /* Tablas */
    [data-testid="stDataFrame"] {
        border-radius: 10px !important; overflow: hidden !important;
        border: 1px solid #e2e8f0 !important;
    }
    [data-testid="stDataFrame"] thead th {
        background-color: #1e3a5f !important; color: #ffffff !important;
        font-weight: 700 !important; font-size: 12px !important;
    }

    /* Selectboxes */
    [data-baseweb="select"] * { color: #1e293b !important; }
    [data-baseweb="menu"]   * { color: #1e293b !important; background-color: #ffffff !important; }

    /* Botón PDF */
    div.pdf-btn button { background-color: #2563eb !important; color: #ffffff !important; font-weight: 700 !important; border-radius: 8px !important; }
    div.pdf-btn button * { color: #ffffff !important; -webkit-text-fill-color: #ffffff !important; }

    hr { border-color: #e2e8f0; }
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

# ── Carga de datos ────────────────────────────────────────────────────────────
df_full = load_data()
if df_full is None:
    st.error("⚠️ No se pudo cargar datos desde Supabase.")
    st.stop()

periodos_sorted = sorted(df_full["periodo"].unique().tolist())
per_min_label   = periodo_a_label(periodos_sorted[0])
per_max_label   = periodo_a_label(periodos_sorted[-1])

# ── Header superior ───────────────────────────────────────────────────────────
col_logo, col_title, col_info = st.columns([0.4, 5, 2])
with col_logo:
    st.markdown(
        "<div style='width:48px;height:48px;background:#2563eb;border-radius:12px;"
        "display:flex;align-items:center;justify-content:center;"
        "font-size:24px;margin-top:4px'>⚡</div>",
        unsafe_allow_html=True,
    )
with col_title:
    st.markdown(
        "<h1 style='margin:0;padding:0'>Electro Ucayali S.A.</h1>"
        "<p style='margin:0;font-size:13px;color:#64748b'>Panel de Control — Análisis Energético</p>",
        unsafe_allow_html=True,
    )
with col_info:
    n_per = df_full["periodo"].nunique()
    st.markdown(
        f"<div style='text-align:right;padding-top:4px'>"
        f"<p style='margin:0;font-size:11px;color:#94a3b8'>{per_min_label} – {per_max_label}</p>"
        f"<p style='margin:0;font-size:11px;color:#94a3b8'>{n_per} períodos · {len(df_full):,} registros</p>"
        f"</div>",
        unsafe_allow_html=True,
    )

if MODO_DEMO:
    st.info("⚠️ **Modo demo** — datos cargados desde archivos locales (CSV). Configura las credenciales de Supabase en `.streamlit/secrets.toml` para conectar a la base de datos en vivo.")

st.markdown("<hr style='margin:10px 0 16px 0'>", unsafe_allow_html=True)

# ── Filtros globales (fila horizontal) ───────────────────────────────────────
fc1, fc2, fc3, fc4 = st.columns(4)
with fc1:
    per_opts = ["Todos"] + periodos_sorted
    sel_per  = st.selectbox("Período", per_opts,
        format_func=lambda x: f"Todos ({per_min_label}–{per_max_label})" if x == "Todos" else periodo_a_label(x))
with fc2:
    prov_opts = ["Todas"] + sorted(df_full["provincia"].dropna().unique().tolist())
    sel_prov  = st.selectbox("Provincia", prov_opts)
with fc3:
    if sel_prov != "Todas":
        dist_disp = sorted(df_full[df_full["provincia"] == sel_prov]["distrito"].dropna().unique().tolist())
    else:
        dist_disp = sorted(df_full["distrito"].dropna().unique().tolist())
    sel_dist = st.selectbox("Distrito", ["Todos"] + dist_disp)
with fc4:
    df_para_tarifa = df_full.copy()
    if sel_prov != "Todas":
        df_para_tarifa = df_para_tarifa[df_para_tarifa["provincia"] == sel_prov]
    if sel_dist != "Todos":
        df_para_tarifa = df_para_tarifa[df_para_tarifa["distrito"] == sel_dist]
    tar_opts   = ["Todas"] + sorted(df_para_tarifa["tarifa"].dropna().unique().tolist())
    sel_tarifa = st.selectbox("Tarifa", tar_opts)

# ── Filtrado ─────────────────────────────────────────────────────────────────
df = df_full.copy()
if sel_per    != "Todos": df = df[df["periodo"]  == sel_per]
if sel_prov   != "Todas": df = df[df["provincia"] == sel_prov]
if sel_dist   != "Todos": df = df[df["distrito"]  == sel_dist]
if sel_tarifa != "Todas": df = df[df["tarifa"]    == sel_tarifa]

# ── Tabs de navegación ───────────────────────────────────────────────────────
tab_labels = [m["label"] for m in MODULOS]
tabs = st.tabs(tab_labels)

# =============================================================================
# TAB 1 — CONSUMO
# =============================================================================
with tabs[0]:
    mod = "CONSUMO"
    accent = MOD_ACCENT[mod]

    st.markdown("### ⚡ Análisis de Consumo Energético")
    st.caption("Evolución mensual de kWh consumidos, estacionalidad y relación con facturación")

    total_kwh  = df["consumo_kwh"].sum()
    total_fact = df["facturacion"].sum()
    precio_imp = (total_fact / total_kwh) if total_kwh > 0 else 0
    by_per = (df.groupby("periodo").agg(kwh=("consumo_kwh","sum"), fact=("facturacion","sum"))
              .reset_index().sort_values("periodo"))
    by_per["label"] = by_per["periodo"].apply(periodo_a_label)
    kwh_prom = by_per["kwh"].mean() if len(by_per) > 0 else 0

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Consumo total acumulado", f"{total_kwh/1e6:.2f}M kWh", f"{len(by_per)} períodos")
    k2.metric("Facturación total", fmt_soles(total_fact), "período filtrado")
    k3.metric("Consumo mensual promedio", f"{kwh_prom/1e3:.1f}K kWh", "por período")
    k4.metric("Precio implícito", f"S/ {precio_imp:.4f}/kWh", "facturación / consumo")

    st.markdown("")
    n_per_c = len(by_per)
    st.markdown("**Evolución mensual del consumo (kWh)**")
    max_kwh    = by_per["kwh"].max() if n_per_c > 0 else 0
    bar_colors = ["#16a34a" if v == max_kwh else "#93c5fd" for v in by_per["kwh"]]
    fig_c = go.Figure()
    fig_c.add_trace(go.Bar(
        x=by_per["label"], y=by_per["kwh"] / 1e3,
        marker_color=bar_colors, marker_cornerradius=4,
        text=[f"{v/1e3:.1f}K" for v in by_per["kwh"]],
        textposition="outside", textfont=dict(size=9, color=TXT),
        hovertemplate="<b>%{x}</b>: %{y:.1f}K kWh<extra></extra>",
    ))
    if n_per_c >= 4:
        x_idx  = np.arange(n_per_c)
        coeffs = np.polyfit(x_idx, by_per["kwh"].values / 1e3, 1)
        fig_c.add_trace(go.Scatter(
            x=by_per["label"], y=np.polyval(coeffs, x_idx),
            mode="lines", name="Tendencia",
            line=dict(color="#f59e0b", width=2, dash="dash"),
        ))
    layout_c = base_layout(300)
    layout_c["margin"] = dict(l=55, r=20, t=35, b=80)
    fig_c.update_layout(**layout_c, showlegend=n_per_c >= 4)
    fig_c.update_xaxes(**axis_x_mensual(n_per_c))
    fig_c.update_yaxes(title="Consumo (K kWh)", ticksuffix="K", gridcolor="#e2e8f0", zeroline=False, rangemode="tozero")
    st.plotly_chart(fig_c, use_container_width=True)

    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown("**Consumo promedio por mes del año (estacionalidad)**")
        st.caption("Solo clientes con status NORMAL")
        df_norm = df[df["status_cliente"] == "NORMAL"]
        by_mes  = df_norm.groupby("mes")["consumo_kwh"].mean().reindex(range(1,13), fill_value=0)
        mes_v   = [by_mes[i] for i in range(1,13)]
        max_m   = max(mes_v) if any(v>0 for v in mes_v) else 1
        min_m   = min(v for v in mes_v if v > 0) if any(v>0 for v in mes_v) else 0
        bar_cm  = ["#16a34a" if v==max_m else ("#e03131" if v==min_m else "#93c5fd") for v in mes_v]
        fig_mes = go.Figure(go.Bar(
            x=MESES_CORTO, y=mes_v, marker_color=bar_cm, marker_cornerradius=4,
            text=[f"{v/1e3:.1f}K" for v in mes_v], textposition="outside",
            textfont=dict(size=9, color=TXT),
        ))
        fig_mes.update_layout(**base_layout(280), showlegend=False)
        fig_mes.update_xaxes(tickfont=dict(color=TXT, size=10))
        fig_mes.update_yaxes(title="kWh promedio", ticksuffix="K", gridcolor="#e2e8f0", zeroline=False, rangemode="tozero")
        st.plotly_chart(fig_mes, use_container_width=True)

    with col_b:
        st.markdown("**Evolución mensual de facturación (S/)**")
        max_f  = by_per["fact"].max() if len(by_per) > 0 else 0
        bar_cf = ["#f59e0b" if v == max_f else "#fde68a" for v in by_per["fact"]]
        fig_fact = go.Figure(go.Bar(
            x=by_per["label"], y=by_per["fact"] / 1e3,
            marker_color=bar_cf, marker_cornerradius=4,
            text=[f"S/{v/1e3:.1f}K" for v in by_per["fact"]],
            textposition="outside", textfont=dict(size=9, color="#92400e"),
        ))
        layout_f = base_layout(280)
        layout_f["margin"] = dict(l=55, r=20, t=35, b=80)
        fig_fact.update_layout(**layout_f, showlegend=False)
        fig_fact.update_xaxes(**axis_x_mensual(n_per_c))
        fig_fact.update_yaxes(title="Facturación (K S/)", ticksuffix="K", gridcolor="#e2e8f0", zeroline=False, rangemode="tozero")
        st.plotly_chart(fig_fact, use_container_width=True)

    st.markdown("**Precio implícito mensual (S/ por kWh)**")
    by_per["precio"] = (by_per["fact"] / by_per["kwh"].replace(0, np.nan)).fillna(0).round(4)
    fig_prec = go.Figure(go.Scatter(
        x=by_per["label"], y=by_per["precio"],
        mode="lines+markers", line=dict(color="#8b5cf6", width=2.5),
        marker=dict(size=7, color="#8b5cf6"),
        fill="tozeroy", fillcolor="rgba(139,92,246,0.08)",
    ))
    layout_p = base_layout(220)
    layout_p["margin"] = dict(l=65, r=20, t=30, b=80)
    fig_prec.update_layout(**layout_p, showlegend=False)
    fig_prec.update_xaxes(**axis_x_mensual(n_per_c))
    fig_prec.update_yaxes(title="S/ por kWh", gridcolor="#e2e8f0", zeroline=False)
    st.plotly_chart(fig_prec, use_container_width=True)

    st.markdown("**Detalle mensual**")
    tbl_show = pd.DataFrame({
        "periodo": by_per["periodo"], "Período": by_per["label"],
        "Consumo (kWh)": by_per["kwh"].apply(fmt),
        "Facturación": by_per["fact"].apply(fmt_soles),
        "Precio impl. (S/·kWh)": by_per["precio"].apply(lambda x: f"{x:.4f}"),
    })
    st.dataframe(tbl_show.sort_values("periodo", ascending=False).drop(columns="periodo"),
                 use_container_width=True, hide_index=True)

    st.session_state["figuras_CONSUMO"] = {
        "Evolución mensual del consumo": fig_c,
        "Estacionalidad mensual": fig_mes,
        "Precio implícito mensual": fig_prec,
    }

# =============================================================================
# TAB 2 — GEOGRAFÍA
# =============================================================================
with tabs[1]:
    mod = "GEOGRAFIA"
    st.markdown("### 🗺️ Geografía y Análisis Territorial")
    st.caption(f"Distribución del consumo y facturación por distrito — {df['distrito'].nunique()} distritos activos")

    by_dist = (df.groupby(["provincia","distrito"])
               .agg(kwh=("consumo_kwh","sum"), fact=("facturacion","sum"), registros=("n_titulares","sum"))
               .reset_index().sort_values("kwh", ascending=False))
    by_dist["precio"] = (by_dist["fact"] / by_dist["kwh"].replace(0,1)).round(4)
    by_dist["pct"]    = (by_dist["kwh"] / by_dist["kwh"].sum() * 100).round(1)

    hay_filtro_geo = (sel_prov != "Todas" or sel_dist != "Todos" or sel_tarifa != "Todas" or sel_per != "Todos")
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Distritos activos", df["distrito"].nunique(), f"{df['provincia'].nunique()} provincias")
    top_d = by_dist.iloc[0]
    k2.metric("Mayor consumo", top_d["distrito"], fmt(top_d["kwh"])+" kWh")
    k3.metric("Mayor facturación", by_dist.loc[by_dist["fact"].idxmax(),"distrito"], fmt_soles(by_dist["fact"].max()))
    total_reg_mostrar = int(df["n_titulares"].sum()) if hay_filtro_geo else TOTALES.get("total_registros", 1132087)
    k4.metric("Registros facturados", f"{total_reg_mostrar:,}", "período filtrado")

    st.markdown("")
    st.markdown("**Consumo total por distrito (kWh)**")
    dist_s  = by_dist.sort_values("kwh", ascending=True)
    pal_ext = LINE_PALETTE * 3
    fig_dist = go.Figure(go.Bar(
        x=dist_s["kwh"] / 1e3, y=dist_s["distrito"], orientation="h",
        marker_color=[pal_ext[i % len(pal_ext)] for i in range(len(dist_s))],
        marker_cornerradius=3,
        text=[f"{v/1e3:.0f}K" for v in dist_s["kwh"]], textposition="outside",
        textfont=dict(color=TXT, size=10),
        customdata=dist_s["provincia"],
        hovertemplate="<b>%{y}</b> (%{customdata})<br>%{x:.1f}K kWh<extra></extra>",
    ))
    n_dist = len(dist_s)
    fig_dist.update_layout(
        plot_bgcolor="white", paper_bgcolor="white", font=FONT_DICT,
        margin=dict(l=130, r=90, t=15, b=15),
        height=max(340, n_dist * 28), showlegend=False,
        xaxis=dict(gridcolor="#e2e8f0", ticksuffix="K", zeroline=False, tickfont=dict(color=TXT), title="Consumo (K kWh)"),
        yaxis=dict(gridcolor="#e2e8f0", tickfont=dict(color=TXT, size=11), automargin=True),
    )
    st.plotly_chart(fig_dist, use_container_width=True)

    col_g1, col_g2 = st.columns(2)
    with col_g1:
        st.markdown("**Facturación por distrito (S/)**")
        dist_fs = by_dist.sort_values("fact", ascending=True)
        fig_df2 = go.Figure(go.Bar(
            x=dist_fs["fact"] / 1e3, y=dist_fs["distrito"], orientation="h",
            marker_color=[pal_ext[i % len(pal_ext)] for i in range(len(dist_fs))],
            marker_cornerradius=3,
            text=[f"S/{v/1e3:.0f}K" for v in dist_fs["fact"]], textposition="outside",
            textfont=dict(color=TXT, size=9),
        ))
        fig_df2.update_layout(plot_bgcolor="white", paper_bgcolor="white", font=FONT_DICT,
            margin=dict(l=130, r=80, t=15, b=15), height=max(320, n_dist*26), showlegend=False,
            xaxis=dict(gridcolor="#e2e8f0", ticksuffix="K", zeroline=False, tickfont=dict(color=TXT), title="Facturación (K S/)"),
            yaxis=dict(tickfont=dict(color=TXT, size=10), automargin=True))
        st.plotly_chart(fig_df2, use_container_width=True)

    with col_g2:
        st.markdown("**Precio implícito por distrito (S/·kWh)**")
        dist_ps  = by_dist[by_dist["kwh"]>0].sort_values("precio", ascending=True)
        median_p = dist_ps["precio"].median()
        fig_prec_g = go.Figure(go.Bar(
            x=dist_ps["precio"], y=dist_ps["distrito"], orientation="h",
            marker_color=["#e03131" if v > median_p*1.15 else "#3b5bdb" for v in dist_ps["precio"]],
            marker_cornerradius=3,
            text=[f"S/{v:.4f}" for v in dist_ps["precio"]], textposition="outside",
            textfont=dict(color=TXT, size=9),
        ))
        fig_prec_g.update_layout(plot_bgcolor="white", paper_bgcolor="white", font=FONT_DICT,
            margin=dict(l=130, r=90, t=15, b=15), height=max(320, n_dist*26), showlegend=False,
            xaxis=dict(gridcolor="#e2e8f0", zeroline=False, tickfont=dict(color=TXT), title="S/ por kWh"),
            yaxis=dict(tickfont=dict(color=TXT, size=10), automargin=True))
        st.plotly_chart(fig_prec_g, use_container_width=True)

    st.markdown("**Evolución mensual — Top 6 distritos**")
    top6_dist = by_dist.head(6)["distrito"].tolist()
    by_dm = (df[df["distrito"].isin(top6_dist)]
             .groupby(["periodo","distrito"])["consumo_kwh"].sum().reset_index().sort_values("periodo"))
    by_dm["label"] = by_dm["periodo"].apply(periodo_a_label)
    fig_dm = go.Figure()
    for i, dist in enumerate(top6_dist):
        sub = by_dm[by_dm["distrito"]==dist]
        fig_dm.add_trace(go.Scatter(x=sub["label"], y=sub["consumo_kwh"]/1e3,
            name=dist, mode="lines+markers",
            line=dict(color=pal_ext[i], width=2.2), marker=dict(size=6)))
    layout_dm = base_layout(300)
    layout_dm["margin"] = dict(l=55, r=20, t=40, b=80)
    fig_dm.update_layout(**layout_dm, legend=dict(orientation="h", y=1.12, font=dict(size=10, color=TXT)))
    fig_dm.update_xaxes(**axis_x_mensual(by_dm["periodo"].nunique()))
    fig_dm.update_yaxes(title="Consumo (K kWh)", ticksuffix="K", gridcolor="#e2e8f0", zeroline=False, rangemode="tozero")
    st.plotly_chart(fig_dm, use_container_width=True)

    st.markdown("**Ranking completo de distritos**")
    rank = by_dist.reset_index(drop=True).copy()
    rank.insert(0, "#", range(1, len(rank)+1))
    st.dataframe(pd.DataFrame({
        "#": rank["#"], "Distrito": rank["distrito"], "Provincia": rank["provincia"],
        "Consumo (kWh)": rank["kwh"].apply(fmt),
        "% del total": rank["pct"].apply(lambda x: f"{x:.1f}%"),
        "Facturación": rank["fact"].apply(fmt_soles),
        "Precio S/·kWh": rank["precio"].apply(lambda x: f"{x:.4f}"),
        "N° registros": rank["registros"].apply(lambda x: f"{x:,}"),
    }), use_container_width=True, hide_index=True)

    st.session_state["figuras_GEOGRAFIA"] = {
        "Consumo por distrito": fig_dist,
        "Evolución mensual Top 6": fig_dm,
        "Precio implícito por distrito": fig_prec_g,
    }

# =============================================================================
# TAB 3 — TARIFAS
# =============================================================================
with tabs[2]:
    mod = "TARIFAS"
    st.markdown("### 💰 Estructura Tarifaria")
    _tarifas_txt = " · ".join(sorted(df["tarifa"].dropna().unique().tolist())) or "sin tarifas"
    st.caption(f"Distribución de registros, consumo y precio por tipo de tarifa ({_tarifas_txt})")

    by_tar = df.groupby("tarifa").agg(kwh=("consumo_kwh","sum"), fact=("facturacion","sum"),
        registros=("n_titulares","sum")).reset_index().sort_values("kwh", ascending=False)
    by_tar["precio"]   = (by_tar["fact"] / by_tar["kwh"].replace(0,1)).round(4)
    by_tar["pct_kwh"]  = (by_tar["kwh"] / by_tar["kwh"].sum() * 100).round(1)
    by_tar["pct_fact"] = (by_tar["fact"] / by_tar["fact"].sum() * 100).round(1)
    by_tar["pct_reg"]  = (by_tar["registros"] / by_tar["registros"].sum() * 100).round(1)

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Tipos de tarifa", len(by_tar))
    top_tar = by_tar.iloc[0] if len(by_tar) > 0 else None
    if top_tar is not None:
        k2.metric("Tarifa dominante", top_tar["tarifa"], f"{top_tar['pct_kwh']:.1f}% del consumo")
        k3.metric("Mayor precio impl.", by_tar.loc[by_tar["precio"].idxmax(),"tarifa"],
                  f"S/ {by_tar['precio'].max():.4f}/kWh")
    k4.metric("Consumo total", fmt(df["consumo_kwh"].sum())+" kWh")

    TAR_PAL = {"BT5B": "#3b5bdb", "BT5D": "#16a34a", "BT8": "#f59e0b"}
    tar_col = [TAR_PAL.get(t, "#94a3b8") for t in by_tar["tarifa"]]

    col_t1, col_t2, col_t3 = st.columns(3)
    for col_tx, vals, lbl in [(col_t1, by_tar["kwh"], "% Consumo"), (col_t2, by_tar["fact"], "% Facturación"), (col_t3, by_tar["registros"], "% Registros")]:
        with col_tx:
            st.markdown(f"**{lbl} por tarifa**")
            fig_pie = go.Figure(go.Pie(
                labels=by_tar["tarifa"], values=vals, marker_colors=tar_col, hole=0.52,
                textinfo="percent+label", textfont=dict(color=TXT, size=11),
            ))
            fig_pie.update_layout(paper_bgcolor="white", plot_bgcolor="white", font=FONT_DICT,
                margin=dict(l=10,r=10,t=10,b=10), height=250, showlegend=False)
            st.plotly_chart(fig_pie, use_container_width=True)

    st.markdown("**Precio implícito por tarifa (S/·kWh)**")
    fig_tp = go.Figure(go.Bar(
        x=by_tar["tarifa"], y=by_tar["precio"], marker_color=tar_col, marker_cornerradius=6,
        text=[f"S/ {v:.4f}" for v in by_tar["precio"]], textposition="outside",
        textfont=dict(color=TXT, size=12), width=0.4,
    ))
    fig_tp.update_layout(**base_layout(240), showlegend=False)
    fig_tp.update_xaxes(tickfont=dict(color=TXT, size=12))
    fig_tp.update_yaxes(title="S/ por kWh", gridcolor="#e2e8f0", zeroline=False, rangemode="tozero")
    st.plotly_chart(fig_tp, use_container_width=True)

    st.markdown("**Evolución mensual del consumo por tarifa (kWh)**")
    by_tm = df.groupby(["periodo","tarifa"])["consumo_kwh"].sum().reset_index().sort_values("periodo")
    by_tm["label"] = by_tm["periodo"].apply(periodo_a_label)
    fig_tm = go.Figure()
    for tar in by_tar["tarifa"]:
        sub = by_tm[by_tm["tarifa"]==tar]
        fig_tm.add_trace(go.Scatter(x=sub["label"], y=sub["consumo_kwh"]/1e3, name=tar,
            mode="lines+markers", line=dict(color=TAR_PAL.get(tar,"#94a3b8"), width=2.5),
            marker=dict(size=7)))
    layout_tm = base_layout(300)
    layout_tm["margin"] = dict(l=55, r=20, t=40, b=80)
    fig_tm.update_layout(**layout_tm, legend=dict(orientation="h", y=1.12, font=dict(size=11, color=TXT)))
    fig_tm.update_xaxes(**axis_x_mensual(by_tm["periodo"].nunique()))
    fig_tm.update_yaxes(title="Consumo (K kWh)", ticksuffix="K", gridcolor="#e2e8f0", zeroline=False, rangemode="tozero")
    st.plotly_chart(fig_tm, use_container_width=True)

    st.markdown("**Detalle por tarifa**")
    st.dataframe(pd.DataFrame({
        "Tarifa": by_tar["tarifa"],
        "Consumo (kWh)": by_tar["kwh"].apply(fmt),
        "% consumo": by_tar["pct_kwh"].apply(lambda x: f"{x:.1f}%"),
        "Facturación": by_tar["fact"].apply(fmt_soles),
        "% facturación": by_tar["pct_fact"].apply(lambda x: f"{x:.1f}%"),
        "Precio S/·kWh": by_tar["precio"].apply(lambda x: f"{x:.4f}"),
        "N° registros": by_tar["registros"].apply(lambda x: f"{x:,}"),
        "% registros": by_tar["pct_reg"].apply(lambda x: f"{x:.1f}%"),
    }), use_container_width=True, hide_index=True)

    st.session_state["figuras_TARIFAS"] = {
        "Evolución mensual por tarifa": fig_tm,
        "Precio implícito por tarifa": fig_tp,
    }

# =============================================================================
# TAB 4 — CLIENTES
# =============================================================================
with tabs[3]:
    mod = "CLIENTES"
    st.markdown("### 👥 Cartera de Clientes")
    st.caption("Análisis por status, antigüedad de titulares y evolución mensual")

    by_status = df.groupby("status_cliente").agg(kwh=("consumo_kwh","sum"),
        fact=("facturacion","sum"), registros=("n_titulares","sum")
    ).reset_index().sort_values("registros", ascending=False)
    by_status["kwh_prom"]  = (by_status["kwh"] / by_status["registros"].replace(0,1)).round(2)
    by_status["fact_prom"] = (by_status["fact"] / by_status["registros"].replace(0,1)).round(2)
    by_status["pct"]       = (by_status["registros"] / by_status["registros"].sum() * 100).round(1)

    hay_filtro_cl = (sel_prov != "Todas" or sel_dist != "Todos" or sel_tarifa != "Todas" or sel_per != "Todos")
    if hay_filtro_cl:
        ultimo_per      = df["periodo"].max()
        df_ult          = df[df["periodo"] == ultimo_per]
        total_titulares = int(df_ult["n_titulares"].sum())
        tit_mas10       = int(df_ult["titulares_mas_10"].sum()) if "titulares_mas_10" in df.columns else 0
        tit_5_10        = int(df_ult["titulares_5_10"].sum())   if "titulares_5_10"   in df.columns else 0
        tit_menos5      = int(df_ult["titulares_menos_5"].sum())if "titulares_menos_5" in df.columns else 0
    else:
        ult_per_full = df_full["periodo"].max()
        df_ult_full  = df_full[df_full["periodo"] == ult_per_full]
        total_titulares = TOTALES.get("total_titulares",   int(df_ult_full["n_titulares"].sum()))
        tit_mas10       = TOTALES.get("titulares_mas_10",  int(df_ult_full["titulares_mas_10"].sum()))
        tit_5_10        = TOTALES.get("titulares_5_10",    int(df_ult_full["titulares_5_10"].sum()))
        tit_menos5      = TOTALES.get("titulares_menos_5", int(df_ult_full["titulares_menos_5"].sum()))

    pct_mas10  = tit_mas10  / total_titulares * 100 if total_titulares > 0 else 0
    pct_5_10   = tit_5_10   / total_titulares * 100 if total_titulares > 0 else 0
    pct_menos5 = tit_menos5 / total_titulares * 100 if total_titulares > 0 else 0

    altas_para_grafico = ALTAS_HISTORICAS
    altas_sorted_f = sorted(altas_para_grafico.items(), key=lambda x: x[1], reverse=True)
    anio_pico  = altas_sorted_f[0][0] if altas_sorted_f else 2021
    altas_pico = altas_sorted_f[0][1] if altas_sorted_f else 0
    anio_pico2  = altas_sorted_f[1][0] if len(altas_sorted_f) > 1 else anio_pico
    altas_pico2 = altas_sorted_f[1][1] if len(altas_sorted_f) > 1 else altas_pico

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Total titulares", f"{total_titulares:,}", "cartera activa")
    k2.metric("Base consolidada +10 años", f"{pct_mas10:.1f}%", f"{tit_mas10:,} titulares")
    k3.metric("Año pico de altas", str(anio_pico), f"{altas_pico:,} nuevas conexiones")
    k4.metric("Períodos en análisis", str(df["periodo"].nunique()), f"{per_min_label} – {per_max_label}")

    st.markdown("#### Antigüedad de la cartera")
    col_ant1, col_ant2 = st.columns([1, 1.6])
    with col_ant1:
        st.markdown("**Segmentación por antigüedad**")
        seg_labels = ["Nuevos · < 5 años", "Intermedios · 5-10 años", "Consolidados · +10 años"]
        seg_valores = [tit_menos5, tit_5_10, tit_mas10]
        seg_pcts    = [pct_menos5, pct_5_10, pct_mas10]
        seg_cols    = ["#06b6d4", "#f59e0b", "#a855f7"]
        fig_seg = go.Figure()
        for i, (lbl, val, pct_v, col_v) in enumerate(zip(seg_labels, seg_valores, seg_pcts, seg_cols)):
            fig_seg.add_trace(go.Bar(x=[val], y=[lbl], orientation="h",
                marker_color=col_v, marker_cornerradius=5,
                text=[f"{val:,}  ({pct_v:.1f}%)"], textposition="inside",
                textfont=dict(size=11, color="white"), showlegend=False))
        fig_seg.update_layout(plot_bgcolor="white", paper_bgcolor="white", font=FONT_DICT,
            margin=dict(l=170, r=30, t=10, b=40), height=230, showlegend=False,
            xaxis=dict(gridcolor="#e2e8f0", zeroline=False, tickfont=dict(color=TXT), title="Titulares"),
            yaxis=dict(tickfont=dict(color=TXT, size=10)))
        st.plotly_chart(fig_seg, use_container_width=True)

    with col_ant2:
        st.markdown("**Altas históricas por año**")
        anios   = sorted(altas_para_grafico.keys())
        valores = [altas_para_grafico[a] for a in anios]
        bar_col_h = []
        for a in anios:
            v = altas_para_grafico[a]
            if a == anio_pico2: bar_col_h.append("#16a34a")
            elif a == anio_pico: bar_col_h.append("#3b5bdb")
            elif v >= 4000: bar_col_h.append("#60a5fa")
            else: bar_col_h.append("#cbd5e1")
        fig_altas = go.Figure(go.Bar(x=[str(a) for a in anios], y=valores,
            marker_color=bar_col_h, marker_cornerradius=2,
            hovertemplate="<b>%{x}</b>: %{y:,} altas<extra></extra>"))
        layout_altas = base_layout(280)
        layout_altas["margin"] = dict(l=45, r=20, t=40, b=50)
        fig_altas.update_layout(**layout_altas, showlegend=False)
        fig_altas.update_xaxes(tickangle=-55, tickfont=dict(color=TXT, size=9), dtick=5)
        fig_altas.update_yaxes(title="N° altas", gridcolor="#e2e8f0", zeroline=False, rangemode="tozero")
        st.plotly_chart(fig_altas, use_container_width=True)

    st.markdown("#### Status de la cartera")
    STATUS_COL = {"NORMAL": "#16a34a", "ANULADO": "#e03131",
                  "ANULADO A SOLICITUD": "#f97316", "DEPURADO": "#f59e0b", "DESCONOCIDO": "#94a3b8"}

    col_c1, col_c2 = st.columns(2)
    with col_c1:
        st.markdown("**Distribución por status**")
        sc = [STATUS_COL.get(s,"#3b5bdb") for s in by_status["status_cliente"]]
        fig_st = go.Figure(go.Pie(labels=by_status["status_cliente"], values=by_status["registros"],
            marker_colors=sc, hole=0.52, textinfo="percent+label", textfont=dict(color=TXT, size=10)))
        fig_st.update_layout(paper_bgcolor="white", plot_bgcolor="white", font=FONT_DICT,
            margin=dict(l=10,r=10,t=10,b=10), height=270, showlegend=False)
        st.plotly_chart(fig_st, use_container_width=True)

    with col_c2:
        st.markdown("**Consumo promedio por status (kWh/registro)**")
        sts    = by_status.sort_values("kwh_prom", ascending=True)
        fig_skwh = go.Figure(go.Bar(
            x=sts["kwh_prom"], y=sts["status_cliente"], orientation="h",
            marker_color=[STATUS_COL.get(s,"#3b5bdb") for s in sts["status_cliente"]],
            marker_cornerradius=4,
            text=[f"{v:.1f} kWh" for v in sts["kwh_prom"]], textposition="outside",
            textfont=dict(color=TXT, size=10)))
        fig_skwh.update_layout(plot_bgcolor="white", paper_bgcolor="white", font=FONT_DICT,
            margin=dict(l=160, r=100, t=10, b=10), height=270, showlegend=False,
            xaxis=dict(gridcolor="#e2e8f0", zeroline=False, tickfont=dict(color=TXT)),
            yaxis=dict(tickfont=dict(color=TXT, size=10), automargin=True))
        st.plotly_chart(fig_skwh, use_container_width=True)

    st.markdown("**Resumen por status**")
    st.dataframe(pd.DataFrame({
        "Status": by_status["status_cliente"],
        "Registros": by_status["registros"].apply(lambda x: f"{x:,}"),
        "% total": by_status["pct"].apply(lambda x: f"{x:.1f}%"),
        "kWh total": by_status["kwh"].apply(fmt),
        "kWh promedio": by_status["kwh_prom"].apply(lambda x: f"{x:.1f}"),
        "Facturación": by_status["fact"].apply(fmt_soles),
        "Fact. promedio": by_status["fact_prom"].apply(lambda x: f"S/ {x:.2f}"),
    }), use_container_width=True, hide_index=True)

    st.session_state["figuras_CLIENTES"] = {
        "Altas históricas": fig_altas,
        "Segmentación antigüedad": fig_seg,
        "Distribución por status": fig_st,
    }

# =============================================================================
# TAB 5 — EFICIENCIA
# =============================================================================
with tabs[4]:
    mod = "EFICIENCIA"
    st.markdown("### 📈 Eficiencia Operacional")
    st.caption("KPIs de rendimiento, ticket promedio por distrito, heatmap estacional")

    by_per_ef = (df.groupby("periodo").agg(kwh=("consumo_kwh","sum"), fact=("facturacion","sum"))
                 .reset_index().sort_values("periodo"))
    by_per_ef["label"] = by_per_ef["periodo"].apply(periodo_a_label)
    periodos_s = sorted(by_per_ef["periodo"].tolist())
    var_m = None
    if len(periodos_s) >= 2:
        v_ant = by_per_ef[by_per_ef["periodo"]==periodos_s[-2]]["kwh"].values[0]
        v_ult = by_per_ef[by_per_ef["periodo"]==periodos_s[-1]]["kwh"].values[0]
        var_m = ((v_ult - v_ant) / v_ant * 100) if v_ant > 0 else 0
    tot_tit     = df["n_titulares"].sum()
    ticket_prom = (df["facturacion"].sum() / tot_tit) if tot_tit > 0 else 0
    kwh_prom_r  = (df["consumo_kwh"].sum() / tot_tit) if tot_tit > 0 else 0

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Ticket promedio", fmt_soles(ticket_prom), "por registro")
    k2.metric("kWh promedio/registro", f"{kwh_prom_r:.1f}")
    if var_m is not None:
        k3.metric("Var. consumo último mes", f"{'+' if var_m>=0 else ''}{var_m:.1f}%",
                  f"{periodo_a_label(periodos_s[-2])} → {periodo_a_label(periodos_s[-1])}")
    k4.metric("Períodos disponibles", df["periodo"].nunique())

    st.markdown("**Tendencia histórica del consumo mensual**")
    fig_tend = go.Figure(go.Scatter(x=by_per_ef["label"], y=by_per_ef["kwh"]/1e3,
        mode="lines+markers", line=dict(color="#3b5bdb", width=2.5),
        marker=dict(size=6, color="#3b5bdb"),
        fill="tozeroy", fillcolor="rgba(59,91,219,0.07)"))
    layout_t = base_layout(240)
    layout_t["margin"] = dict(l=55, r=20, t=30, b=80)
    fig_tend.update_layout(**layout_t, showlegend=False)
    fig_tend.update_xaxes(**axis_x_mensual(len(by_per_ef)))
    fig_tend.update_yaxes(title="Consumo (K kWh)", ticksuffix="K", gridcolor="#e2e8f0", zeroline=False, rangemode="tozero")
    st.plotly_chart(fig_tend, use_container_width=True)

    col_e1, col_e2 = st.columns(2)
    with col_e1:
        st.markdown("**Variación mensual del consumo (%)**")
        if len(by_per_ef) >= 2:
            crec_data = [{"label": by_per_ef["label"].iloc[i],
                          "crec": round((by_per_ef["kwh"].iloc[i]-by_per_ef["kwh"].iloc[i-1])/by_per_ef["kwh"].iloc[i-1]*100,1)
                          if by_per_ef["kwh"].iloc[i-1]>0 else 0}
                         for i in range(1, len(by_per_ef))]
            crec_df  = pd.DataFrame(crec_data)
            fig_crec = go.Figure(go.Bar(x=crec_df["label"], y=crec_df["crec"],
                marker_color=["#16a34a" if v>=0 else "#e03131" for v in crec_df["crec"]],
                marker_cornerradius=4,
                text=[f"{v:+.1f}%" for v in crec_df["crec"]], textposition="outside",
                textfont=dict(size=9, color=TXT)))
            layout_cr = base_layout(260)
            layout_cr["margin"] = dict(l=45, r=20, t=30, b=80)
            fig_crec.update_layout(**layout_cr, showlegend=False)
            fig_crec.update_xaxes(**axis_x_mensual(len(crec_df)))
            fig_crec.update_yaxes(title="Variación (%)", ticksuffix="%", gridcolor="#e2e8f0", zeroline=True)
            st.plotly_chart(fig_crec, use_container_width=True)
        else:
            st.info("Se necesitan al menos 2 períodos.")
            fig_crec = go.Figure()

    with col_e2:
        st.markdown("**Heatmap estacional — consumo relativo al promedio**")
        pivot = df.pivot_table(index="distrito", columns="mes", values="consumo_kwh", aggfunc="sum").fillna(0)
        pivot.columns = [MESES_CORTO[c-1] for c in pivot.columns]
        pivot_pct = pivot.div(pivot.mean(axis=1).replace(0, np.nan), axis=0).multiply(100).round(1)
        fig_heat = go.Figure(go.Heatmap(
            z=pivot_pct.values, x=pivot_pct.columns.tolist(), y=pivot_pct.index.tolist(),
            text=[[f"{v:.0f}%" if not np.isnan(v) else "" for v in row] for row in pivot_pct.values],
            texttemplate="%{text}", textfont=dict(size=8, color=TXT),
            colorscale=[[0,"#fff7ed"],[0.4,"#fed7aa"],[0.5,"#f0f9ff"],[0.6,"#bfdbfe"],[1,"#1d4ed8"]],
            zmid=100, zmin=60, zmax=140, showscale=True))
        fig_heat.update_layout(paper_bgcolor="white", plot_bgcolor="white",
            margin=dict(l=130, r=70, t=10, b=15), height=max(300, len(pivot_pct)*22+60), font=FONT_DICT,
            xaxis=dict(tickfont=dict(color=TXT, size=10)), yaxis=dict(tickfont=dict(color=TXT, size=10)))
        st.plotly_chart(fig_heat, use_container_width=True)

    st.markdown("**Ticket promedio (S/·registro) por distrito**")
    tick_d = df.groupby("distrito").agg(fact=("facturacion","sum"), n=("n_titulares","sum")).reset_index()
    tick_d["ticket"] = (tick_d["fact"] / tick_d["n"].replace(0,1)).round(2)
    tick_d = tick_d.sort_values("ticket", ascending=True)
    med_t  = tick_d["ticket"].median()
    fig_tick = go.Figure(go.Bar(
        x=tick_d["ticket"], y=tick_d["distrito"], orientation="h",
        marker_color=["#f59e0b" if v > med_t*1.1 else "#3b5bdb" for v in tick_d["ticket"]],
        marker_cornerradius=3,
        text=[f"S/{v:.2f}" for v in tick_d["ticket"]], textposition="outside",
        textfont=dict(color=TXT, size=10)))
    fig_tick.update_layout(plot_bgcolor="white", paper_bgcolor="white", font=FONT_DICT,
        margin=dict(l=160, r=90, t=15, b=15), height=max(300, len(tick_d)*28), showlegend=False,
        xaxis=dict(gridcolor="#e2e8f0", zeroline=False, tickfont=dict(color=TXT), title="S/ promedio"),
        yaxis=dict(tickfont=dict(color=TXT, size=11), automargin=True))
    st.plotly_chart(fig_tick, use_container_width=True)

    st.session_state["figuras_EFICIENCIA"] = {
        "Tendencia histórica mensual": fig_tend,
        "Variación mensual (%)": fig_crec,
        "Heatmap estacional": fig_heat,
        "Ticket promedio por distrito": fig_tick,
    }

# =============================================================================
# TAB 6 — PROYECCIÓN
# =============================================================================
with tabs[5]:
    mod = "PROYECCION"
    st.markdown("### 🔮 Proyección y Tendencia")
    st.caption("Proyección mensual basada en tendencia histórica · Escenarios central, optimista y pesimista")

    col_cfg1, col_cfg2, col_cfg3 = st.columns(3)
    with col_cfg1:
        variable = st.selectbox("Variable a proyectar", ["Consumo (kWh)", "Facturación (S/)", "Registros activos"], key="proj_var")
    with col_cfg2:
        distritos_disp = ["Nacional"] + sorted(df_full["distrito"].dropna().unique().tolist())
        dist_proj = st.selectbox("Cobertura", distritos_disp, key="proj_dist")
    with col_cfg3:
        horizonte = st.selectbox("Meses a proyectar", [3, 6, 12], index=1, format_func=lambda x: f"{x} meses", key="proj_hor")

    dproj = df_full.copy()
    if dist_proj != "Nacional": dproj = dproj[dproj["distrito"] == dist_proj]
    if variable == "Registros activos": dproj = dproj[dproj["status_cliente"] == "NORMAL"]
    col_map = {"Consumo (kWh)": "consumo_kwh", "Facturación (S/)": "facturacion", "Registros activos": "n_titulares"}
    col_use = col_map[variable]
    unidad  = "kWh" if variable == "Consumo (kWh)" else ("S/" if variable == "Facturación (S/)" else "reg.")

    by_per_proj = dproj.groupby("periodo")[col_use].sum().reset_index().sort_values("periodo")
    by_per_proj.columns = ["periodo", "valor"]
    by_per_proj["label"] = by_per_proj["periodo"].apply(periodo_a_label)
    n_puntos = len(by_per_proj)

    if n_puntos < 4:
        st.warning("⚠️ Se necesitan al menos 4 períodos de datos.")
        st.stop()

    x_idx    = np.arange(n_puntos)
    y_vals   = by_per_proj["valor"].values.astype(float)
    coeffs   = np.polyfit(x_idx, y_vals, 1)
    y_fit    = np.polyval(coeffs, x_idx)
    residuos = y_vals - y_fit
    sigma    = np.std(residuos)
    ss_res   = np.sum(residuos**2)
    ss_tot   = np.sum((y_vals - np.mean(y_vals))**2)
    r2       = 1 - ss_res / ss_tot if ss_tot > 0 else 0
    mae      = np.mean(np.abs(residuos))
    cv_rmse  = (np.sqrt(np.mean(residuos**2)) / np.mean(y_vals) * 100) if np.mean(y_vals) > 0 else 0

    x_fut  = np.arange(n_puntos, n_puntos + horizonte)
    y_fut  = np.maximum(0, np.polyval(coeffs, x_fut))
    y_opt  = np.maximum(0, y_fut + sigma)
    y_pes  = np.maximum(0, y_fut - sigma)

    last_per = int(by_per_proj["periodo"].iloc[-1])
    fut_labels = []
    anio_f, mes_f = last_per // 100, last_per % 100
    for _ in range(horizonte):
        mes_f += 1
        if mes_f > 12: mes_f = 1; anio_f += 1
        fut_labels.append(f"{MESES_CORTO[mes_f-1]} {str(anio_f)[2:]}")

    if r2 >= 0.85:   cal_icon, cal_texto, cal_color, cal_bg = "🟢", "Excelente ajuste", "#15803d", "#f0fdf4"
    elif r2 >= 0.60: cal_icon, cal_texto, cal_color, cal_bg = "🟡", "Ajuste aceptable", "#b45309", "#fffbeb"
    else:            cal_icon, cal_texto, cal_color, cal_bg = "🔴", "Ajuste moderado",  "#b91c1c", "#fef2f2"

    crecimiento_pct = ((y_fut[-1] - y_vals[-1]) / y_vals[-1] * 100) if y_vals[-1] > 0 else 0
    tendencia_txt   = "📈 Crecimiento" if coeffs[0] > 0 else "📉 A la baja"

    def _fv(v):
        if variable == "Facturación (S/)": return fmt_soles(v)
        return fmt(v) + f" {unidad}"

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Calidad del modelo (R²)", f"{r2:.2f}", f"{cal_icon} {cal_texto}")
    k2.metric("Tendencia mensual", _fv(abs(coeffs[0])), tendencia_txt)
    k3.metric(f"Proyectado · {fut_labels[-1]}", _fv(y_fut[-1]), f"{crecimiento_pct:+.1f}% vs último mes real")
    k4.metric("Margen de error típico", _fv(mae), f"±{cv_rmse:.1f}%")

    st.markdown(f"<div style='background:{cal_bg};border-left:4px solid {cal_color};"
        f"border-radius:0 8px 8px 0;padding:10px 16px;margin:6px 0 18px 0'>"
        f"<span style='font-size:13px;color:{cal_color};font-weight:600'>{cal_icon} {cal_texto}</span></div>",
        unsafe_allow_html=True)

    labels_all = by_per_proj["label"].tolist() + fut_labels
    n_all      = len(labels_all)
    x_all      = np.arange(n_all)
    banda_sup  = np.maximum(0, np.polyval(coeffs, x_all) + sigma)
    banda_inf  = np.maximum(0, np.polyval(coeffs, x_all) - sigma)

    fig_reg = go.Figure()
    fig_reg.add_trace(go.Scatter(x=labels_all, y=banda_sup, mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip"))
    fig_reg.add_trace(go.Scatter(x=labels_all, y=banda_inf, mode="lines", fill="tonexty",
        fillcolor="rgba(59,91,219,0.10)", line=dict(width=0), name="Rango probable", hoverinfo="skip"))
    fig_reg.add_trace(go.Scatter(x=by_per_proj["label"], y=by_per_proj["valor"],
        mode="lines+markers", name="Histórico", line=dict(color="#1e3a5f", width=2.8),
        marker=dict(size=8, color="#1e3a5f", line=dict(color="white", width=1.5))))
    fig_reg.add_trace(go.Scatter(x=fut_labels, y=y_fut, mode="lines+markers", name="Proyección central",
        line=dict(color="#16a34a", width=2.8, dash="dash"),
        marker=dict(size=10, symbol="diamond", color="#16a34a", line=dict(color="white", width=1.5))))
    fig_reg.add_trace(go.Scatter(x=fut_labels, y=y_opt, mode="lines+markers", name="Optimista",
        line=dict(color="#22c55e", width=1.6, dash="dot"), marker=dict(size=6, color="#22c55e")))
    fig_reg.add_trace(go.Scatter(x=fut_labels, y=y_pes, mode="lines+markers", name="Pesimista",
        line=dict(color="#e03131", width=1.6, dash="dot"), marker=dict(size=6, color="#e03131")))

    sep_x = (n_puntos - 0.5) / (n_all - 1) if n_all > 1 else 0.5
    fig_reg.add_shape(type="line", xref="paper", yref="paper", x0=sep_x, x1=sep_x, y0=0, y1=1,
        line=dict(color="#94a3b8", width=1.5, dash="dot"))

    layout_reg = base_layout(400)
    layout_reg["margin"] = dict(l=65, r=20, t=55, b=80)
    fig_reg.update_layout(**layout_reg, legend=dict(orientation="h", y=1.14, font=dict(size=11, color=TXT)))
    fig_reg.update_xaxes(**axis_x_mensual(n_all))
    fig_reg.update_yaxes(gridcolor="#e2e8f0", zeroline=False, rangemode="tozero")
    st.plotly_chart(fig_reg, use_container_width=True)

    st.markdown("**Proyección mes a mes**")
    st.dataframe(pd.DataFrame({
        "Período": fut_labels,
        "📊 Central": [_fv(v) for v in y_fut],
        "🟢 Optimista": [_fv(v) for v in y_opt],
        "🔴 Pesimista": [_fv(v) for v in y_pes],
        "Var. vs último real": [f"{((v-y_vals[-1])/y_vals[-1]*100):+.1f}%" if y_vals[-1]>0 else "—" for v in y_fut],
    }), use_container_width=True, hide_index=True)

    st.session_state["figuras_PROYECCION"] = {f"Proyección — {variable}": fig_reg}

# =============================================================================
# EXPORTACIÓN PDF — se genera para el tab activo (usa session_state)
# =============================================================================
# ── Generador de PDF (idéntico al original) ───────────────────────────────────
def construir_conclusiones(mod, df, df_full, sel_per, sel_prov, sel_dist, sel_tarifa):
    vacio = {"sintesis": "", "hallazgos": [], "recomendaciones": [], "nota": ""}
    if df is None or len(df) == 0:
        vacio["sintesis"] = "No hay datos para el filtro seleccionado."
        return vacio
    sintesis = ""; hallazgos = []; recs = []
    def rec(area, prio, texto): recs.append({"area": area, "prio": prio, "texto": texto})
    if sel_per != "Todos": alcance_per = f"el periodo {periodo_a_label(sel_per)}"
    else: alcance_per = f"el rango {per_min_label}-{per_max_label}"
    if sel_dist != "Todos": alcance_geo = f"el distrito de {sel_dist.title()}"
    elif sel_prov != "Todas": alcance_geo = f"la provincia de {sel_prov.title()}"
    else: alcance_geo = "el conjunto de la concesion de Electro Ucayali"
    alcance_tar = "" if sel_tarifa == "Todas" else f", tarifa {sel_tarifa}"
    if mod == "CONSUMO":
        total_kwh  = df["consumo_kwh"].sum(); total_fact = df["facturacion"].sum()
        precio = total_fact / total_kwh if total_kwh > 0 else 0
        sintesis = (f"Durante {alcance_per}, {alcance_geo}{alcance_tar} registro un consumo de "
                    f"{fmt(total_kwh)} kWh y facturacion de {fmt_soles(total_fact)}, "
                    f"precio medio S/ {precio:.4f}/kWh.")
        hallazgos.append(f"<b>Magnitud.</b> Consumo total {fmt(total_kwh)} kWh ({fmt_soles(total_fact)}).")
        rec("Operaciones", "Media", "<b>Monitorear tendencia mensual</b> para anticipar necesidades de capacidad.")
    elif mod in ("GEOGRAFIA","TARIFAS","CLIENTES","EFICIENCIA","PROYECCION"):
        sintesis = f"Análisis de {MOD_LABELS[mod]} para {alcance_geo} durante {alcance_per}{alcance_tar}."
        hallazgos.append("<b>Ver visualizaciones adjuntas</b> para el detalle completo.")
    nota = "Conclusiones generadas automaticamente a partir de los datos filtrados."
    return {"sintesis": sintesis, "hallazgos": hallazgos, "recomendaciones": recs, "nota": nota}


def generar_pdf(df, df_full, mod, sel_per, sel_prov, sel_dist, sel_tarifa, figuras) -> bytes:
    from reportlab.pdfgen import canvas as rl_canvas
    from pypdf import PdfWriter, PdfReader

    AZUL_OSC  = colors.HexColor("#0a1428"); AZUL_MED = colors.HexColor("#1d4ed8")
    GRIS_OSC  = colors.HexColor("#374151"); GRIS_MED = colors.HexColor("#64748b")
    GRIS_CLAR = colors.HexColor("#f8fafc"); BORDE    = colors.HexColor("#e2e8f0")
    BLANCO    = colors.white; PAGE_W, PAGE_H = A4
    accent_hex = MOD_ACCENT.get(mod, "#2563eb")
    now = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")
    per = periodo_a_label(sel_per) if sel_per != "Todos" else f"{per_min_label}-{per_max_label}"
    cobertura = sel_dist.title() if sel_dist != "Todos" else (sel_prov.title() if sel_prov != "Todas" else "Nacional")

    styles = getSampleStyleSheet()
    s_sec    = ParagraphStyle("Se", parent=styles["Normal"], fontSize=13, fontName="Helvetica-Bold",
                               textColor=AZUL_MED, spaceBefore=14, spaceAfter=6, leading=17)
    s_subsec = ParagraphStyle("Ss", parent=styles["Normal"], fontSize=10, fontName="Helvetica-Bold",
                               textColor=GRIS_OSC, spaceBefore=8, spaceAfter=4, leading=13)
    s_nota   = ParagraphStyle("N",  parent=styles["Normal"], fontSize=7.5, fontName="Helvetica-Oblique",
                               textColor=GRIS_MED, spaceAfter=4)
    s_footer = ParagraphStyle("F",  parent=styles["Normal"], fontSize=7, fontName="Helvetica-Oblique",
                               textColor=GRIS_MED, leading=10)
    s_footer_r = ParagraphStyle("FR", parent=styles["Normal"], fontSize=7, fontName="Helvetica",
                                 textColor=GRIS_MED, leading=10, alignment=TA_RIGHT)

    buf_cover = io.BytesIO()
    c = rl_canvas.Canvas(buf_cover, pagesize=A4)
    W, H = PAGE_W, PAGE_H
    accent = colors.HexColor(accent_hex)
    c.setFillColor(colors.HexColor("#0a1428")); c.roundRect(0.5*cm, 0.5*cm, W-1*cm, H-1*cm, 10, fill=1, stroke=0)
    c.setFillColor(colors.HexColor("#1d4ed8")); c.roundRect(0.5*cm, H-3.1*cm, W-1*cm, 2.6*cm, 10, fill=1, stroke=0)
    c.setFillColor(colors.HexColor("#0a1428")); c.rect(0.5*cm, H-3.1*cm, W-1*cm, 1.0*cm, fill=1, stroke=0)
    c.setStrokeColor(accent); c.setLineWidth(3); c.line(2.0*cm, H-1.05*cm, W-2.0*cm, H-1.05*cm)
    cx, cy = W/2, H-5.7*cm
    c.setFillColor(BLANCO); c.setFont("Helvetica-Bold", 13)
    c.drawCentredString(cx, H-7.8*cm, "ELECTRO UCAYALI S.A.")
    c.setFillColor(colors.HexColor("#94a3b8")); c.setFont("Helvetica", 9)
    c.drawCentredString(cx, H-8.5*cm, "Sistema de Gestion Energetica")
    titulo = MOD_LABELS.get(mod, mod); words = titulo.split(); mid = len(words)//2
    linea1 = " ".join(words[:mid]) if len(titulo) > 26 else titulo
    linea2 = " ".join(words[mid:]) if len(titulo) > 26 else ""
    c.setFillColor(BLANCO); c.setFont("Helvetica-Bold", 22)
    if linea2:
        c.drawCentredString(cx, H-11.9*cm, linea1); c.drawCentredString(cx, H-12.9*cm, linea2); base_y = H-13.9*cm
    else:
        c.drawCentredString(cx, H-12.4*cm, linea1); base_y = H-13.4*cm
    meta = [("Periodo", per), ("Cobertura", cobertura)]
    for i, (lbl, val) in enumerate(meta):
        y = base_y - 1.2*cm - i*1.0*cm
        c.setFillColor(colors.HexColor("#0d1f3c")); c.roundRect(2.0*cm, y-0.32*cm, W-4.0*cm, 0.76*cm, 4, fill=1, stroke=0)
        c.setFillColor(colors.HexColor("#94a3b8")); c.setFont("Helvetica", 8); c.drawString(2.5*cm, y+0.06*cm, lbl)
        c.setFillColor(BLANCO); c.setFont("Helvetica-Bold", 9); c.drawRightString(W-2.5*cm, y+0.06*cm, val)
    c.setFillColor(colors.HexColor("#94a3b8")); c.setFont("Helvetica-Oblique", 7.5)
    c.drawString(2.3*cm, 1.05*cm, f"Generado el {now}")
    c.save(); buf_cover.seek(0)

    buf_content = io.BytesIO()
    doc = SimpleDocTemplate(buf_content, pagesize=A4, leftMargin=1.8*cm, rightMargin=1.8*cm,
                            topMargin=1.2*cm, bottomMargin=1.8*cm)
    story = []
    story.append(Paragraph(f"{MOD_LABELS.get(mod, mod)}", s_sec))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor(accent_hex), spaceAfter=8))
    try:
        concl = construir_conclusiones(mod, df, df_full, sel_per, sel_prov, sel_dist, sel_tarifa)
    except Exception:
        concl = {"sintesis": "", "hallazgos": [], "recomendaciones": [], "nota": ""}
    s_sint = ParagraphStyle("Sint", parent=styles["Normal"], fontSize=9.5, fontName="Helvetica",
                             textColor=GRIS_OSC, leading=14, alignment=TA_JUSTIFY)
    s_bul  = ParagraphStyle("Bul",  parent=styles["Normal"], fontSize=9.5, fontName="Helvetica",
                             textColor=GRIS_OSC, leading=13.5, leftIndent=12, bulletIndent=2, spaceAfter=6)
    if concl.get("sintesis"):
        story.append(Paragraph("Sintesis ejecutiva", s_subsec))
        story.append(Paragraph(concl["sintesis"], s_sint))
        story.append(Spacer(1, 8))
    if concl.get("hallazgos"):
        story.append(Paragraph("Hallazgos", s_subsec))
        for txt in concl["hallazgos"]:
            story.append(Paragraph(txt, s_bul, bulletText="•"))
        story.append(Spacer(1, 8))
    if figuras:
        story.append(Paragraph("Visualizaciones", s_sec))
        story.append(HRFlowable(width="100%", thickness=1, color=BORDE, spaceAfter=8))
        for tit, fig in figuras.items():
            story.append(Paragraph(tit, s_subsec))
            img_b = fig_to_image(fig, width=900, height=370)
            if img_b:
                img_h = (PAGE_W - 3.6*cm) * 370 / 900
                story.append(RLImage(io.BytesIO(img_b), width=PAGE_W-3.6*cm, height=img_h))
            else:
                story.append(Paragraph("Grafico no disponible.", s_nota))
            story.append(Spacer(1, 10))
    story.append(Spacer(1, 20))
    story.append(HRFlowable(width="100%", thickness=0.5, color=BORDE, spaceAfter=6))
    ftbl = Table([[
        Paragraph("Electro Ucayali S.A. — Informe generado automaticamente.", s_footer),
        Paragraph(f"{now}", s_footer_r),
    ]], colWidths=[PAGE_W-3.6*cm-3.5*cm, 3.5*cm])
    ftbl.setStyle(TableStyle([("VALIGN",(0,0),(-1,-1),"TOP"),("TOPPADDING",(0,0),(-1,-1),0)]))
    story.append(ftbl)
    doc.build(story); buf_content.seek(0)

    writer = PdfWriter()
    for reader in [PdfReader(buf_cover), PdfReader(buf_content)]:
        for page in reader.pages: writer.add_page(page)
    buf_final = io.BytesIO(); writer.write(buf_final); buf_final.seek(0)
    return buf_final.read()


st.markdown("---")

# Detectar qué tab está activo por query param (fallback: CONSUMO)
params = st.query_params
mod_activo = params.get("mod", "CONSUMO")
if mod_activo not in [m["key"] for m in MODULOS]:
    mod_activo = "CONSUMO"

figuras_pdf = st.session_state.get(f"figuras_{mod_activo}", {})
try:
    pdf_bytes = generar_pdf(df, df_full, mod_activo, sel_per, sel_prov, sel_dist, sel_tarifa, figuras_pdf)
except Exception as e:
    st.warning(f"⚠️ Error generando PDF: {e}")
    pdf_bytes = b""

ts = datetime.datetime.now().strftime("%Y%m%d_%H%M")
st.markdown('<div class="pdf-btn">', unsafe_allow_html=True)
st.download_button(
    label=f"📄 Exportar PDF — {MOD_LABELS.get(mod_activo, mod_activo)}",
    data=pdf_bytes,
    file_name=f"informe_ELUC_{mod_activo}_{ts}.pdf",
    mime="application/pdf",
    key="pdf_download_v2",
    type="primary",
    disabled=(len(pdf_bytes) == 0),
)
st.markdown('</div>', unsafe_allow_html=True)
