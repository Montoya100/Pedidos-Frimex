import streamlit as st
import requests
import json
import os
import time
import base64
import threading
from datetime import datetime, timezone, timedelta

# 1. CONFIGURACIÓN DE PÁGINA
st.set_page_config(
    page_title="Tablero de Producción - Mostacho Botanas",
    page_icon="https://raw.githubusercontent.com/mostachobotanas-sys/Mostacho-Botanas-Web/main/Mostacho%20Logo.png",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# 2. CONFIGURACIÓN DE API, ZONA HORARIA Y ALMACENAMIENTO PERSISTENTE
ACCESS_TOKEN = "4f8786d575374a87a9830106024cb308"
HEADERS = {"Authorization": f"Bearer {ACCESS_TOKEN}"}
TZ_MEXICO = timezone(timedelta(hours=-6))
LOGO_URL = "https://raw.githubusercontent.com/mostachobotanas-sys/Mostacho-Botanas-Web/main/Mostacho%20Logo.png"
LOGO_URL_FALLBACK = "https://cdn.jsdelivr.net/gh/mostachobotanas-sys/Mostacho-Botanas-Web@main/Mostacho%20Logo.png"

ARCHIVO_CONFIG = "config_tablero_mostacho.json"
ARCHIVO_ESTADO_VIVO = "estado_vivo_tablero_mostacho.json"

COLABORADORES_DEFAULT = [
    "XÓCHITL",
    "FÁTIMA",
    "MELISSA",
    "WENDY",
    "MÓNICA",
    "SOCORRO",
    "LUPE",
    "MARÍA",
]

TODOS_LOS_DIAS_SEMANA = [
    "LUNES",
    "MARTES",
    "MIÉRCOLES",
    "JUEVES",
    "VIERNES",
    "SÁBADO",
    "DOMINGO",
]

ESTILOS_DIAS = {
    "LUNES": ("#6d28d9", "#a78bfa"),
    "MARTES": ("#0369a1", "#38bdf8"),
    "MIÉRCOLES": ("#0f766e", "#2dd4bf"),
    "JUEVES": ("#b45309", "#fbbf24"),
    "VIERNES": ("#be185d", "#f472b6"),
    "SÁBADO": ("#4338ca", "#818cf8"),
    "DOMINGO": ("#be123c", "#fb7185"),
}

ABREV_DIAS = {
    "LUNES": "LUN",
    "MARTES": "MAR",
    "MIÉRCOLES": "MIÉ",
    "JUEVES": "JUE",
    "VIERNES": "VIE",
    "SÁBADO": "SÁB",
    "DOMINGO": "DOM",
}


@st.cache_data(ttl=3600, show_spinner=False)
def obtener_logo_base64():
    for url_try in (LOGO_URL, LOGO_URL_FALLBACK):
        try:
            resp = requests.get(url_try, timeout=6)
            if resp.status_code == 200 and resp.content:
                b64 = base64.b64encode(resp.content).decode("utf-8")
                return f"data:image/png;base64,{b64}"
        except Exception:
            continue
    svg_fallback = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
        '<rect width="64" height="64" rx="14" fill="#f97316"/>'
        '<text x="32" y="42" font-family="Arial,sans-serif" font-weight="900" '
        'font-size="30" fill="#ffffff" text-anchor="middle">M</text>'
        "</svg>"
    )
    return "data:image/svg+xml;base64," + base64.b64encode(
        svg_fallback.encode("utf-8")
    ).decode("utf-8")


LOGO_DATA_URI = obtener_logo_base64()


def cargar_configuracion_sistema():
    default_cfg = {
        "colaboradores": list(COLABORADORES_DEFAULT),
        "num_columnas": 3,
        "dias_entrega_activos": ["MIÉRCOLES", "JUEVES", "VIERNES"],
        "sonido_nuevo_ticket": True,
        "pin_admin_pagos": "7031",
        "clientes_base": [],
    }
    if os.path.exists(ARCHIVO_CONFIG):
        try:
            with open(ARCHIVO_CONFIG, "r", encoding="utf-8") as f:
                data = json.load(f)
                colabs_disk = data.get("colaboradores")
                if (
                    not isinstance(colabs_disk, list)
                    or not colabs_disk
                    or colabs_disk == ["ANA", "CARLOS", "LUIS", "MARÍA"]
                ):
                    data["colaboradores"] = list(COLABORADORES_DEFAULT)
                if not isinstance(data.get("num_columnas"), int):
                    data["num_columnas"] = default_cfg["num_columnas"]
                if (
                    not isinstance(data.get("dias_entrega_activos"), list)
                    or not data["dias_entrega_activos"]
                ):
                    data["dias_entrega_activos"] = default_cfg[
                        "dias_entrega_activos"
                    ]
                if "sonido_nuevo_ticket" not in data:
                    data["sonido_nuevo_ticket"] = True
                if not str(data.get("pin_admin_pagos", "")).strip():
                    data["pin_admin_pagos"] = "7031"
                if not isinstance(data.get("clientes_base"), list):
                    data["clientes_base"] = []
                return data
        except Exception:
            pass
    return default_cfg


def guardar_configuracion_sistema(cfg):
    try:
        with open(ARCHIVO_CONFIG, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def cargar_estado_vivo_disco():
    if os.path.exists(ARCHIVO_ESTADO_VIVO):
        try:
            with open(ARCHIVO_ESTADO_VIVO, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def guardar_estado_vivo_disco(estado_ref):
    try:
        datos_serializables = {
            "version_sync": int(estado_ref.get("version_sync", 0)),
            "hora_corte_utc": estado_ref["hora_corte_utc"].isoformat(),
            "candado_corte_activo": bool(
                estado_ref.get("candado_corte_activo", False)
            ),
            "completados": list(estado_ref["completados"]),
            "cantidades_al_completar": dict(
                estado_ref["cantidades_al_completar"]
            ),
            "asignaciones_productos": dict(
                estado_ref["asignaciones_productos"]
            ),
            "productos_manuales_global": dict(
                estado_ref["productos_manuales_global"]
            ),
            "urgentes_activos": list(estado_ref["urgentes_activos"]),
            "notas_tablero": list(estado_ref["notas_tablero"]),
            "tickets_completados_items": list(
                estado_ref["tickets_completados_items"]
            ),
            "dias_entrega_tickets": dict(estado_ref["dias_entrega_tickets"]),
            "tipos_entrega_tickets": dict(estado_ref["tipos_entrega_tickets"]),
            "titulos_personalizados_tickets": dict(
                estado_ref["titulos_personalizados_tickets"]
            ),
            "notas_personalizadas_tickets": dict(
                estado_ref["notas_personalizadas_tickets"]
            ),
            "codigos_clientes_tickets": dict(
                estado_ref["codigos_clientes_tickets"]
            ),
            "tickets_fijados": list(estado_ref["tickets_fijados"]),
            "paquetes_tickets": dict(estado_ref["paquetes_tickets"]),
            "paquetes_cargados_tickets": dict(
                estado_ref["paquetes_cargados_tickets"]
            ),
            "paquetes_entregados_tickets": dict(
                estado_ref["paquetes_entregados_tickets"]
            ),
            "entregas_ruta_tickets": list(estado_ref["entregas_ruta_tickets"]),
            "pagos_ruta_tickets": list(estado_ref["pagos_ruta_tickets"]),
            "abonos_ruta_tickets": dict(estado_ref["abonos_ruta_tickets"]),
            "montos_manuales_tickets": dict(
                estado_ref["montos_manuales_tickets"]
            ),
            "adeudos_permanentes": dict(estado_ref["adeudos_permanentes"]),
            "orden_ruta_tickets": list(estado_ref["orden_ruta_tickets"]),
            "tickets_manuales": list(estado_ref["tickets_manuales"]),
            "descartar_celebracion": bool(
                estado_ref.get("descartar_celebracion", False)
            ),
            "descartar_celebracion_tickets": bool(
                estado_ref.get("descartar_celebracion_tickets", False)
            ),
        }
        tmp_file = ARCHIVO_ESTADO_VIVO + ".tmp"
        with open(tmp_file, "w", encoding="utf-8") as f:
            json.dump(datos_serializables, f, ensure_ascii=False, indent=2)
        os.replace(tmp_file, ARCHIVO_ESTADO_VIVO)
        if os.path.exists(ARCHIVO_ESTADO_VIVO):
            estado_ref["ultimo_mtime_disco"] = os.path.getmtime(
                ARCHIVO_ESTADO_VIVO
            )
    except Exception:
        pass


config_guardada = cargar_configuracion_sistema()
estado_disco_inicial = cargar_estado_vivo_disco()

# 3. ESTILOS CSS
st.markdown(
    """
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@500;600;700;800;900&family=JetBrains+Mono:wght@600;700;800&display=swap');

    header, [data-testid="stHeader"], .stAppDeployButton, [data-testid="stToolbar"], [data-testid="stDecoration"], #MainMenu {
        display: none !important;
        visibility: hidden !important;
        height: 0px !important;
    }

    html, body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {
        background-color: #0b0f19 !important;
        color: #f8fafc !important;
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
    }

    .block-container {
        padding-top: 0.7rem !important;
        padding-bottom: 1.8rem !important;
        padding-left: 1.1rem !important;
        padding-right: 1.1rem !important;
        max-width: 100% !important;
    }

    div[data-testid="stVerticalBlock"] {
        gap: 0.5rem !important;
    }

    /* ENCABEZADO */
    .header-logo-container {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 12px;
        flex-wrap: nowrap;
        margin-bottom: 2px;
    }

    .header-left-group {
        display: flex;
        align-items: center;
        gap: 12px;
    }

    .header-logo-img {
        height: 48px;
        width: 48px;
        min-width: 48px;
        border-radius: 11px;
        object-fit: contain;
        background: rgba(255, 255, 255, 0.06);
        padding: 3px;
        display: block;
    }

    .header-title {
        font-size: 22px !important;
        font-weight: 800 !important;
        color: #ffffff !important;
        letter-spacing: -0.4px;
        margin: 0 !important;
        padding: 0 !important;
        line-height: 1.08 !important;
    }

    .sub-brand-line {
        display: flex;
        align-items: center;
        gap: 8px;
        flex-wrap: wrap;
        font-size: 11px;
        font-weight: 800;
        color: #fb923c;
        letter-spacing: 0.8px;
        margin-top: 3px;
        text-transform: uppercase;
    }

    .sync-text-inline {
        color: #34d399;
        font-family: 'JetBrains Mono', monospace;
        font-weight: 800;
    }

    .candado-badge-inline {
        background: rgba(255, 255, 255, 0.08);
        border: 1px solid rgba(255, 255, 255, 0.14);
        color: #e2e8f0;
        padding: 1px 7px;
        border-radius: 999px;
        font-family: 'JetBrains Mono', monospace;
        font-size: 9.5px;
        font-weight: 800;
        display: inline-flex;
        align-items: center;
        gap: 4px;
    }

    .header-clock-large {
        font-family: 'JetBrains Mono', monospace;
        font-size: 18px;
        font-weight: 800;
        color: #38bdf8;
        letter-spacing: -0.3px;
        line-height: 1;
        text-align: center;
        background: #121827;
        padding: 9px 12px;
        border-radius: 12px;
        border: 1px solid rgba(255, 255, 255, 0.08);
        white-space: nowrap;
        display: inline-flex;
        align-items: center;
        justify-content: center;
    }

    /* BANNER DE NOTAS */
    @keyframes fadeSlideNota {
        0% { opacity: 0; transform: translateY(-4px); }
        12% { opacity: 1; transform: translateY(0); }
        88% { opacity: 1; transform: translateY(0); }
        100% { opacity: 0.96; transform: translateY(0); }
    }

    .banner-notas-container {
        background: #121827;
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 12px;
        padding: 8px 14px;
        margin-bottom: 6px;
        display: flex;
        align-items: center;
        gap: 12px;
        box-shadow: 0 4px 12px rgba(0, 0, 0, 0.35);
    }

    .banner-notas-tag {
        background: #0284c7;
        color: #ffffff;
        font-weight: 900;
        font-size: 11px;
        padding: 4px 10px;
        border-radius: 7px;
        letter-spacing: 0.6px;
        text-transform: uppercase;
        white-space: nowrap;
        flex-shrink: 0;
    }

    .banner-nota-texto {
        font-size: 15px;
        font-weight: 800;
        color: #ffffff;
        letter-spacing: 0.2px;
        line-height: 1.25;
        text-transform: uppercase;
        animation: fadeSlideNota 0.6s ease-out;
        word-break: break-word;
    }

    /* MÉTRICAS */
    .metrics-row {
        display: flex;
        align-items: center;
        gap: 14px;
        background: #121827;
        padding: 9px 16px;
        border-radius: 12px;
        border: 1px solid rgba(255, 255, 255, 0.08);
        margin-bottom: 8px;
        flex-wrap: wrap;
    }

    .metric-inline {
        display: flex;
        align-items: baseline;
        gap: 6px;
        font-size: 12px;
        font-weight: 700;
        color: #9ca3af;
        text-transform: uppercase;
        white-space: nowrap;
    }

    .metric-inline span.val {
        font-size: 20px;
        font-weight: 900;
        line-height: 1;
    }

    .progress-bar-bg {
        flex-grow: 1;
        min-width: 120px;
        height: 10px;
        background-color: #1f2937;
        border-radius: 999px;
        overflow: hidden;
    }

    .progress-bar-fill {
        height: 100%;
        background: linear-gradient(90deg, #f97316, #22c55e);
        border-radius: 999px;
        transition: width 0.4s ease;
    }

    .pct-avance {
        font-size: 13px;
        font-weight: 800;
        color: #f8fafc;
        white-space: nowrap;
    }

    /* TARJETAS DE PRODUCTO EN TABLERO (NOMBRE Y CANTIDAD AL MÁXIMO TAMAÑO + URGENTE CON MARCO AMARILLO) */
    .card-master-container {
        width: 100%;
        height: 176px;
        border-radius: 18px;
        padding: 14px 16px;
        margin-bottom: 6px;
        box-sizing: border-box;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
        position: relative;
        overflow: hidden;
        border: 1px solid rgba(255, 255, 255, 0.1);
        box-shadow: 0 6px 18px rgba(0, 0, 0, 0.38);
    }

    .card-master-nuevo-azul {
        background: linear-gradient(145deg, #1d4ed8, #2563eb);
    }

    .card-master-pendiente {
        background: linear-gradient(145deg, #b91c1c, #dc2626);
    }

    .card-master-urgente {
        background: linear-gradient(145deg, #991b1b, #dc2626);
        border: 3px solid #facc15 !important;
        box-shadow: 0 0 0 1px rgba(250, 204, 21, 0.4), 0 8px 20px rgba(0, 0, 0, 0.45);
    }

    .card-master-asignado {
        background: linear-gradient(145deg, #c2410c, #ea580c);
    }

    .card-master-asignado-urgente {
        background: linear-gradient(145deg, #c2410c, #ea580c);
        border: 3px solid #facc15 !important;
        box-shadow: 0 0 0 1px rgba(250, 204, 21, 0.4), 0 8px 20px rgba(0, 0, 0, 0.45);
    }

    .card-master-completado {
        background: linear-gradient(145deg, #065f46, #047857);
        opacity: 0.9;
    }

    .card-content-top {
        display: flex;
        justify-content: space-between;
        align-items: flex-start;
        gap: 10px;
        width: 100%;
        flex: 1;
        overflow: hidden;
    }

    .card-master-title {
        font-size: 22px;
        font-weight: 900;
        color: #ffffff;
        line-height: 1.16;
        letter-spacing: -0.2px;
        text-transform: uppercase;
        display: -webkit-box;
        -webkit-line-clamp: 3;
        -webkit-box-orient: vertical;
        overflow: hidden;
        word-break: break-word;
        flex: 1;
        padding-top: 1px;
        text-shadow: 0 1px 4px rgba(0, 0, 0, 0.35);
    }

    .card-master-num {
        font-size: 56px;
        font-weight: 900;
        color: #ffffff;
        line-height: 0.9;
        letter-spacing: -2px;
        flex-shrink: 0;
        text-align: right;
        text-shadow: 0 3px 8px rgba(0, 0, 0, 0.4);
    }

    .colab-asignado-txt {
        font-size: 14.5px;
        font-weight: 900;
        color: #fef08a;
        letter-spacing: 0.6px;
        text-transform: uppercase;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
        text-shadow: 0 1px 3px rgba(0, 0, 0, 0.45);
        margin-top: 4px;
    }

    /* BOTONES GENERALES */
    .stButton > button {
        background-color: #1f2937 !important;
        color: #f8fafc !important;
        border-radius: 11px !important;
        font-weight: 800 !important;
        font-size: 12.5px !important;
        padding: 4px 8px !important;
        border: 1px solid rgba(255, 255, 255, 0.1) !important;
        height: 40px !important;
        min-height: 40px !important;
        width: 100% !important;
        text-transform: uppercase !important;
        white-space: nowrap !important;
        overflow: hidden !important;
        text-overflow: ellipsis !important;
        transition: transform 0.1s ease, background-color 0.12s ease !important;
    }

    .stButton > button p {
        font-size: 12.5px !important;
        font-weight: 800 !important;
        white-space: nowrap !important;
        margin: 0 !important;
    }

    .stButton > button:hover {
        background-color: #374151 !important;
        border-color: rgba(255, 255, 255, 0.16) !important;
    }

    .stButton > button:active {
        transform: scale(0.98) !important;
    }

    .stButton > button[kind="primary"] {
        background-color: #f97316 !important;
        border: 1px solid rgba(255, 255, 255, 0.14) !important;
        color: #ffffff !important;
    }

    /* BOTONES DE ESCÁNER EN AZUL */
    div.element-container:has(.btn-escaner-azul-anchor) {
        display: none !important;
        height: 0px !important;
        margin: 0px !important;
        padding: 0px !important;
    }

    div.element-container:has(.btn-escaner-azul-anchor) + div.element-container button {
        background: linear-gradient(135deg, #0284c7 0%, #0369a1 100%) !important;
        background-color: #0284c7 !important;
        border: 1px solid rgba(255, 255, 255, 0.15) !important;
        color: #ffffff !important;
        height: 40px !important;
        min-height: 40px !important;
        border-radius: 12px !important;
    }

    div[data-testid="stPopover"] > button {
        background-color: #e2e8f0 !important;
        color: #0f172a !important;
        border: 1px solid #cbd5e1 !important;
        border-radius: 12px !important;
        font-weight: 900 !important;
        font-size: 11px !important;
        height: 40px !important;
        min-height: 40px !important;
        padding: 0 8px !important;
    }

    div[data-testid="stPopover"] > button p {
        color: #0f172a !important;
        font-weight: 900 !important;
    }

    /* CONTENEDORES GENERALES Y DE TICKET CON BORDES REDONDEADOS Y CÁPSULA AL 100% DEL ANCHO */
    div[data-testid="stVerticalBlockBorderWrapper"] {
        border: 1px solid rgba(255, 255, 255, 0.08) !important;
        border-radius: 18px !important;
    }

    div[data-testid="stVerticalBlockBorderWrapper"]:has(.ticket-card-full-anchor),
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.ticket-card-full-anchor) > div,
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.ticket-card-full-anchor) [data-testid="stVerticalBlock"] {
        background-color: #ffffff !important;
        background: #ffffff !important;
        border: none !important;
        border-radius: 26px !important;
        overflow: hidden !important;
    }

    div[data-testid="stVerticalBlockBorderWrapper"]:has(.ticket-card-full-anchor) {
        padding: 0px 0px 14px 0px !important;
        margin-bottom: 16px !important;
        box-shadow: 0 12px 28px rgba(0, 0, 0, 0.4) !important;
    }

    div[data-testid="stVerticalBlockBorderWrapper"]:has(.ticket-card-full-anchor) [data-testid="stHorizontalBlock"] {
        padding-left: 14px !important;
        padding-right: 14px !important;
    }

    div[data-testid="stVerticalBlockBorderWrapper"]:has(.ticket-card-full-anchor) .stMarkdown {
        padding-left: 14px !important;
        padding-right: 14px !important;
    }

    div[data-testid="stVerticalBlockBorderWrapper"]:has(.ticket-card-full-anchor) .stMarkdown:has(.ticket-proto-wrapper) {
        padding-left: 0px !important;
        padding-right: 0px !important;
        width: 100% !important;
    }

    div[data-testid="stVerticalBlockBorderWrapper"]:has(.ticket-card-full-anchor) [data-testid="stHorizontalBlock"] .stMarkdown {
        padding-left: 0px !important;
        padding-right: 0px !important;
    }

    .ticket-proto-wrapper {
        width: 100% !important;
        border-top-left-radius: 26px !important;
        border-top-right-radius: 26px !important;
        overflow: visible !important;
    }

    .ticket-proto-header-blue {
        background: linear-gradient(135deg, #0077ed 0%, #005bb5 100%);
        padding: 16px 18px 22px 18px;
        color: #ffffff;
        position: relative;
        width: 100%;
        box-sizing: border-box;
        border-top-left-radius: 26px !important;
        border-top-right-radius: 26px !important;
    }

    .ticket-proto-header-completed {
        background: linear-gradient(135deg, #059669 0%, #047857 100%);
        padding: 16px 18px 22px 18px;
        color: #ffffff;
        position: relative;
        width: 100%;
        box-sizing: border-box;
        border-top-left-radius: 26px !important;
        border-top-right-radius: 26px !important;
    }

    .ticket-capsula-dias-pill {
        background: #ffffff;
        border-radius: 999px;
        padding: 6px 8px;
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 4px;
        width: 100%;
        box-sizing: border-box;
        margin: -15px 0px 6px 0px;
        position: relative;
        z-index: 5;
        box-shadow: 0 5px 14px rgba(0, 0, 0, 0.14);
        border: 1px solid #cbd5e1;
    }

    .dia-chip-base {
        font-size: 10.5px;
        font-weight: 800;
        color: #64748b;
        padding: 5px 8px;
        border-radius: 999px;
        text-transform: uppercase;
        letter-spacing: 0.4px;
        text-align: center;
        flex: 1;
    }

    .dia-chip-activo {
        font-size: 11px;
        font-weight: 900;
        color: #ffffff;
        padding: 5px 10px;
        border-radius: 999px;
        text-transform: uppercase;
        letter-spacing: 0.5px;
        text-align: center;
        flex: 1;
        box-shadow: 0 2px 6px rgba(0, 0, 0, 0.22);
    }

    div.element-container:has(.espejo-anchor-hidden) {
        display: none !important;
        height: 0px !important;
        margin: 0px !important;
        padding: 0px !important;
    }

    div.element-container:has(.pin-btn-anchor),
    div.element-container:has(.paq-btn-anchor),
    div.element-container:has(.scan-btn-anchor) {
        display: none !important;
        height: 0px !important;
        margin: 0px !important;
        padding: 0px !important;
    }

    div.element-container:has(.espejo-anchor-hidden) + div.element-container button {
        border-radius: 16px !important;
        padding: 13px 15px !important;
        min-height: 64px !important;
        height: 100% !important;
        text-align: left !important;
        display: flex !important;
        align-items: center !important;
        justify-content: flex-start !important;
        box-shadow: 0 3px 10px rgba(0, 0, 0, 0.15) !important;
        transition: transform 0.08s ease, box-shadow 0.15s ease !important;
    }

    div.element-container:has(.espejo-anchor-hidden) + div.element-container button p {
        font-size: 16.5px !important;
        font-weight: 900 !important;
        line-height: 1.28 !important;
        letter-spacing: 0.25px !important;
        color: #ffffff !important;
        text-align: left !important;
        white-space: normal !important;
        word-break: break-word !important;
        margin: 0 !important;
    }

    /* BOTÓN FLOTANTE INFERIOR */
    .fab-pendientes-floating {
        position: fixed;
        bottom: 18px;
        right: 18px;
        z-index: 999999;
        background: linear-gradient(135deg, #0077ed 0%, #005bb5 100%);
        color: #ffffff !important;
        text-decoration: none !important;
        font-family: 'Inter', sans-serif;
        font-weight: 900;
        font-size: 12.5px;
        letter-spacing: 0.5px;
        padding: 11px 16px;
        border-radius: 999px;
        border: 1px solid rgba(255, 255, 255, 0.18);
        box-shadow: 0 8px 24px rgba(0, 0, 0, 0.5);
        display: inline-flex;
        align-items: center;
        gap: 8px;
        text-transform: uppercase;
        transition: transform 0.15s ease, box-shadow 0.15s ease;
        cursor: pointer;
    }

    .fab-pendientes-floating:hover {
        transform: translateY(-2px) scale(1.02);
        box-shadow: 0 12px 28px rgba(0, 0, 0, 0.65);
        color: #ffffff !important;
    }

    .fab-badge-count {
        background: #ffffff;
        color: #0077ed;
        font-weight: 900;
        font-size: 12.5px;
        padding: 2px 8px;
        border-radius: 999px;
        line-height: 1.2;
    }

    .fab-net-pill {
        display: inline-flex;
        align-items: center;
        gap: 5px;
        background: rgba(15, 23, 42, 0.45);
        border: 1px solid rgba(255, 255, 255, 0.15);
        padding: 2px 8px;
        border-radius: 999px;
        font-size: 10px;
        font-weight: 900;
        letter-spacing: 0.4px;
        color: #e2e8f0;
    }

    .fab-net-dot {
        width: 8px;
        height: 8px;
        border-radius: 50%;
        background-color: #22c55e;
        display: inline-block;
    }

    .fab-net-dot.offline {
        background-color: #f59e0b;
    }

    /* RUTA Y PAGOS */
    .pro-section-banner {
        background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%);
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 16px;
        padding: 14px 18px;
        margin-bottom: 12px;
        display: flex;
        align-items: center;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 10px;
    }

    .pro-kpi-card {
        background: #121827;
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 14px;
        padding: 12px 14px;
        text-align: center;
    }

    .pro-kpi-value {
        font-size: 22px;
        font-weight: 900;
        line-height: 1.1;
        font-family: 'JetBrains Mono', monospace;
    }

    .pro-kpi-label {
        font-size: 10.5px;
        font-weight: 800;
        color: #94a3b8;
        letter-spacing: 0.6px;
        text-transform: uppercase;
        margin-top: 4px;
    }

    .pro-stop-card {
        background: linear-gradient(135deg, #0c4a6e 0%, #0369a1 100%);
        border: 1px solid rgba(255, 255, 255, 0.1);
        border-radius: 16px;
        padding: 13px 15px;
        margin-bottom: 5px;
        box-shadow: 0 4px 12px rgba(0, 0, 0, 0.25);
    }

    .pro-stop-card.focused {
        background: linear-gradient(135deg, #c2410c 0%, #ea580c 100%);
        border: 2px solid #facc15;
        box-shadow: 0 8px 20px rgba(0, 0, 0, 0.35);
    }

    .pro-stop-card.done {
        background: linear-gradient(135deg, #064e3b 0%, #047857 100%);
        border: 1px solid rgba(255, 255, 255, 0.08);
        opacity: 0.92;
    }

    .pro-truck-icon-box {
        width: 38px;
        height: 38px;
        border-radius: 11px;
        background: rgba(255, 255, 255, 0.16);
        border: 1px solid rgba(255, 255, 255, 0.14);
        display: flex;
        align-items: center;
        justify-content: center;
        color: #ffffff;
        flex-shrink: 0;
    }

    .pro-truck-icon-box.done {
        background: rgba(16, 185, 129, 0.22);
        border-color: rgba(255, 255, 255, 0.14);
    }

    .pro-stop-num {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        background: #ffffff;
        color: #0369a1;
        font-family: 'JetBrains Mono', monospace;
        font-weight: 900;
        font-size: 12px;
        padding: 2px 8px;
        border-radius: 6px;
        margin-right: 8px;
    }

    .pro-stop-num.focused {
        background: #ffffff;
        color: #c2410c;
    }

    .pro-stop-num.done {
        background: #a7f3d0;
        color: #064e3b;
    }

    .pro-pill-dia {
        background: rgba(15, 23, 42, 0.45);
        border: 1px solid rgba(255, 255, 255, 0.12);
        color: #f8fafc;
        font-size: 10px;
        font-weight: 900;
        padding: 3px 8px;
        border-radius: 6px;
        letter-spacing: 0.4px;
    }

    .pro-pill-code {
        background: rgba(15, 23, 42, 0.55);
        border: 1px solid rgba(255, 255, 255, 0.14);
        color: #fef08a;
        font-family: 'JetBrains Mono', monospace;
        font-size: 10px;
        font-weight: 900;
        padding: 3px 8px;
        border-radius: 6px;
        letter-spacing: 0.4px;
    }

    .pro-pill-paq {
        background: rgba(255, 255, 255, 0.18);
        border: 1px solid rgba(255, 255, 255, 0.14);
        color: #ffffff;
        font-size: 10px;
        font-weight: 900;
        padding: 3px 8px;
        border-radius: 6px;
    }

    .pro-pill-paq.done {
        background: rgba(255, 255, 255, 0.2);
        border-color: rgba(255, 255, 255, 0.14);
        color: #ffffff;
    }

    .pro-pill-debe {
        background: #dc2626;
        border: none;
        color: #ffffff;
        font-size: 10px;
        font-weight: 900;
        padding: 3px 9px;
        border-radius: 6px;
    }

    .pro-pill-abono {
        background: #d97706;
        border: none;
        color: #ffffff;
        font-size: 10px;
        font-weight: 900;
        padding: 3px 9px;
        border-radius: 6px;
    }

    .pro-pill-pagado {
        background: #047857;
        border: none;
        color: #ffffff;
        font-size: 10px;
        font-weight: 900;
        padding: 3px 9px;
        border-radius: 6px;
    }

    .pro-pill-scanned {
        background: #ffffff;
        color: #c2410c;
        font-size: 10px;
        font-weight: 900;
        padding: 3px 9px;
        border-radius: 6px;
        letter-spacing: 0.4px;
    }

    .pro-debt-card {
        background: #131b2e;
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 16px;
        padding: 12px 14px;
        margin-bottom: 6px;
    }

    .pro-debt-card.paid {
        border: 1px solid rgba(255, 255, 255, 0.06);
        opacity: 0.78;
    }

    .admin-lock-box {
        background: linear-gradient(145deg, #111827 0%, #0f172a 100%);
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 18px;
        padding: 24px 20px;
        text-align: center;
        max-width: 420px;
        margin: 18px auto;
        box-shadow: 0 12px 28px rgba(0, 0, 0, 0.45);
    }

    .order-focus-card {
        background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%);
        border: 1px solid rgba(255, 255, 255, 0.12);
        border-radius: 18px;
        padding: 14px 16px;
        margin-bottom: 10px;
        box-shadow: 0 8px 20px rgba(0, 0, 0, 0.35);
    }

    div.element-container:has(.ruta-btn-anchor) {
        display: none !important;
        height: 0px !important;
        margin: 0px !important;
        padding: 0px !important;
    }

    div.element-container:has(.ruta-btn-anchor) + div.element-container button {
        height: 38px !important;
        min-height: 38px !important;
        font-size: 11.5px !important;
        border-radius: 10px !important;
    }

    /* SELECTBOXES */
    div[data-baseweb="select"] > div {
        background-color: #1f2937 !important;
        border-color: rgba(255, 255, 255, 0.12) !important;
        border-radius: 11px !important;
        color: #f8fafc !important;
        min-height: 40px !important;
        height: 40px !important;
        font-size: 12.5px !important;
        font-weight: 800 !important;
        text-transform: uppercase !important;
        padding-left: 8px !important;
        padding-right: 6px !important;
    }

    div[data-baseweb="select"] span {
        color: #f8fafc !important;
    }

    ul[role="listbox"] {
        background-color: #1f2937 !important;
        border: 1px solid rgba(255, 255, 255, 0.12) !important;
    }

    li[role="option"] {
        color: #f8fafc !important;
        font-size: 13.5px !important;
        font-weight: 800 !important;
        text-transform: uppercase !important;
    }

    li[role="option"]:hover {
        background-color: #374151 !important;
    }

    /* PANTALLAS DE CELEBRACIÓN */
    .full-screen-celebracion {
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        text-align: center;
        background: radial-gradient(circle at center, #1f2937 0%, #0b0f19 100%);
        border: 1px solid rgba(255, 255, 255, 0.1);
        border-radius: 20px;
        padding: 28px 20px;
        margin: 8px 0 12px 0;
        box-shadow: 0 10px 30px rgba(0, 0, 0, 0.35);
    }

    .celebracion-tickets-melissa {
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        text-align: center;
        background: radial-gradient(circle at top, #172033 0%, #0b0f19 100%);
        border: 1px solid rgba(255, 255, 255, 0.1);
        border-radius: 22px;
        padding: 32px 22px;
        margin: 12px 0 16px 0;
        box-shadow: 0 12px 32px rgba(0, 0, 0, 0.35);
    }

    .footer-sutil {
        text-align: center;
        font-size: 11px;
        font-weight: 700;
        color: #6b7280;
        letter-spacing: 1px;
        margin-top: 24px;
        padding-top: 8px;
        border-top: 1px solid rgba(255, 255, 255, 0.05);
        text-transform: uppercase;
    }

    .footer-sutil span {
        color: #10b981;
    }

    @media (max-width: 768px) {
        .ocultar-en-movil {
            display: none !important;
        }
        .header-title {
            font-size: 19px !important;
        }
        .header-logo-img {
            height: 40px;
            width: 40px;
            min-width: 40px;
        }
        .card-master-container {
            height: 152px;
            padding: 12px 14px;
        }
        .card-master-num {
            font-size: 46px;
        }
        .card-master-title {
            font-size: 19px;
        }
        div.element-container:has(.espejo-anchor-hidden) + div.element-container button {
            padding: 12px 14px !important;
            min-height: 60px !important;
            border-radius: 14px !important;
        }
        div.element-container:has(.espejo-anchor-hidden) + div.element-container button p {
            font-size: 16px !important;
            line-height: 1.25 !important;
        }
        .fab-pendientes-floating {
            bottom: 14px;
            right: 14px;
            padding: 10px 14px;
            font-size: 12px;
        }
    }
</style>
""",
    unsafe_allow_html=True,
)


# 4. ESTADO GLOBAL COMPARTIDO ENTRE DISPOSITIVOS + PERSISTENCIA EN DISCO EN TIEMPO REAL
@st.cache_resource
def obtener_estado_global():
    ahora_mx = datetime.now(TZ_MEXICO)
    inicio_dia_mx = ahora_mx.replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    inicio_dia_utc = inicio_dia_mx.astimezone(timezone.utc)

    corte_guardado = inicio_dia_utc
    candado_guardado = False
    if estado_disco_inicial.get("hora_corte_utc") and estado_disco_inicial.get(
        "candado_corte_activo", False
    ):
        try:
            dt_disk = datetime.fromisoformat(
                estado_disco_inicial["hora_corte_utc"]
            )
            if dt_disk.tzinfo is None:
                dt_disk = dt_disk.replace(tzinfo=timezone.utc)
            if dt_disk.astimezone(TZ_MEXICO).date() == inicio_dia_mx.date():
                corte_guardado = dt_disk
                candado_guardado = True
        except Exception:
            pass

    mtime_ini = (
        os.path.getmtime(ARCHIVO_ESTADO_VIVO)
        if os.path.exists(ARCHIVO_ESTADO_VIVO)
        else 0.0
    )

    return {
        "hora_corte_utc": corte_guardado,
        "candado_corte_activo": candado_guardado,
        "completados": set(estado_disco_inicial.get("completados", [])),
        "cantidades_al_completar": dict(
            estado_disco_inicial.get("cantidades_al_completar", {})
        ),
        "asignaciones_productos": dict(
            estado_disco_inicial.get("asignaciones_productos", {})
        ),
        "colaboradores": list(config_guardada["colaboradores"]),
        "num_columnas": int(config_guardada["num_columnas"]),
        "dias_entrega_activos": list(config_guardada["dias_entrega_activos"]),
        "sonido_nuevo_ticket": bool(
            config_guardada.get("sonido_nuevo_ticket", True)
        ),
        "pin_admin_pagos": str(
            config_guardada.get("pin_admin_pagos", "7031")
        ),
        "clientes_base": list(config_guardada.get("clientes_base", [])),
        "productos_manuales_global": dict(
            estado_disco_inicial.get("productos_manuales_global", {})
        ),
        "urgentes_activos": set(
            estado_disco_inicial.get("urgentes_activos", [])
        ),
        "tiempos_creacion_manual": {},
        "cantidades_previas_productos": {},
        "notas_tablero": list(estado_disco_inicial.get("notas_tablero", [])),
        "tickets_completados_items": set(
            estado_disco_inicial.get("tickets_completados_items", [])
        ),
        "dias_entrega_tickets": dict(
            estado_disco_inicial.get("dias_entrega_tickets", {})
        ),
        "tipos_entrega_tickets": dict(
            estado_disco_inicial.get("tipos_entrega_tickets", {})
        ),
        "titulos_personalizados_tickets": dict(
            estado_disco_inicial.get("titulos_personalizados_tickets", {})
        ),
        "notas_personalizadas_tickets": dict(
            estado_disco_inicial.get("notas_personalizadas_tickets", {})
        ),
        "codigos_clientes_tickets": dict(
            estado_disco_inicial.get("codigos_clientes_tickets", {})
        ),
        "tickets_fijados": set(
            estado_disco_inicial.get("tickets_fijados", [])
        ),
        "paquetes_tickets": dict(
            estado_disco_inicial.get("paquetes_tickets", {})
        ),
        "paquetes_cargados_tickets": dict(
            estado_disco_inicial.get("paquetes_cargados_tickets", {})
        ),
        "paquetes_entregados_tickets": dict(
            estado_disco_inicial.get("paquetes_entregados_tickets", {})
        ),
        "entregas_ruta_tickets": set(
            estado_disco_inicial.get("entregas_ruta_tickets", [])
        ),
        "pagos_ruta_tickets": set(
            estado_disco_inicial.get("pagos_ruta_tickets", [])
        ),
        "abonos_ruta_tickets": dict(
            estado_disco_inicial.get("abonos_ruta_tickets", {})
        ),
        "montos_manuales_tickets": dict(
            estado_disco_inicial.get("montos_manuales_tickets", {})
        ),
        "adeudos_permanentes": dict(
            estado_disco_inicial.get("adeudos_permanentes", {})
        ),
        "orden_ruta_tickets": list(
            estado_disco_inicial.get("orden_ruta_tickets", [])
        ),
        "tickets_manuales": list(
            estado_disco_inicial.get("tickets_manuales", [])
        ),
        "ids_recibos_conocidos": None,
        "ultimo_ping_sonido_id": 0,
        "respaldo": None,
        "descartar_celebracion": bool(
            estado_disco_inicial.get("descartar_celebracion", False)
        ),
        "descartar_celebracion_tickets": bool(
            estado_disco_inicial.get("descartar_celebracion_tickets", False)
        ),
        "version_sync": int(estado_disco_inicial.get("version_sync", 0)),
        "ultimo_mtime_disco": mtime_ini,
        "lock_sync": threading.Lock(),
    }


estado_global = obtener_estado_global()


def sincronizar_desde_disco_si_externo():
    if not os.path.exists(ARCHIVO_ESTADO_VIVO):
        return
    try:
        mtime_actual = os.path.getmtime(ARCHIVO_ESTADO_VIVO)
        if mtime_actual <= estado_global.get("ultimo_mtime_disco", 0.0):
            return
        with open(ARCHIVO_ESTADO_VIVO, "r", encoding="utf-8") as f:
            data = json.load(f)
        with estado_global["lock_sync"]:
            estado_global["ultimo_mtime_disco"] = mtime_actual
            if data.get("hora_corte_utc"):
                dt_c = datetime.fromisoformat(data["hora_corte_utc"])
                if dt_c.tzinfo is None:
                    dt_c = dt_c.replace(tzinfo=timezone.utc)
                estado_global["hora_corte_utc"] = dt_c
            estado_global["candado_corte_activo"] = bool(
                data.get("candado_corte_activo", False)
            )
            estado_global["completados"] = set(data.get("completados", []))
            estado_global["cantidades_al_completar"] = dict(
                data.get("cantidades_al_completar", {})
            )
            estado_global["asignaciones_productos"] = dict(
                data.get("asignaciones_productos", {})
            )
            estado_global["productos_manuales_global"] = dict(
                data.get("productos_manuales_global", {})
            )
            estado_global["urgentes_activos"] = set(
                data.get("urgentes_activos", [])
            )
            estado_global["notas_tablero"] = list(
                data.get("notas_tablero", [])
            )
            estado_global["tickets_completados_items"] = set(
                data.get("tickets_completados_items", [])
            )
            estado_global["dias_entrega_tickets"] = dict(
                data.get("dias_entrega_tickets", {})
            )
            estado_global["tipos_entrega_tickets"] = dict(
                data.get("tipos_entrega_tickets", {})
            )
            estado_global["titulos_personalizados_tickets"] = dict(
                data.get("titulos_personalizados_tickets", {})
            )
            estado_global["notas_personalizadas_tickets"] = dict(
                data.get("notas_personalizadas_tickets", {})
            )
            estado_global["codigos_clientes_tickets"] = dict(
                data.get("codigos_clientes_tickets", {})
            )
            estado_global["tickets_fijados"] = set(
                data.get("tickets_fijados", [])
            )
            estado_global["paquetes_tickets"] = dict(
                data.get("paquetes_tickets", {})
            )
            estado_global["paquetes_cargados_tickets"] = dict(
                data.get("paquetes_cargados_tickets", {})
            )
            estado_global["paquetes_entregados_tickets"] = dict(
                data.get("paquetes_entregados_tickets", {})
            )
            estado_global["entregas_ruta_tickets"] = set(
                data.get("entregas_ruta_tickets", [])
            )
            estado_global["pagos_ruta_tickets"] = set(
                data.get("pagos_ruta_tickets", [])
            )
            estado_global["abonos_ruta_tickets"] = dict(
                data.get("abonos_ruta_tickets", {})
            )
            estado_global["montos_manuales_tickets"] = dict(
                data.get("montos_manuales_tickets", {})
            )
            estado_global["adeudos_permanentes"] = dict(
                data.get("adeudos_permanentes", {})
            )
            estado_global["orden_ruta_tickets"] = list(
                data.get("orden_ruta_tickets", [])
            )
            estado_global["tickets_manuales"] = list(
                data.get("tickets_manuales", [])
            )
            estado_global["descartar_celebracion"] = bool(
                data.get("descartar_celebracion", False)
            )
            estado_global["descartar_celebracion_tickets"] = bool(
                data.get("descartar_celebracion_tickets", False)
            )
            estado_global["version_sync"] = max(
                estado_global["version_sync"],
                int(data.get("version_sync", 0)),
            )
    except Exception:
        pass


# Estado local de vista por dispositivo
if "vista_local" not in st.session_state:
    st.session_state.vista_local = "TABLERO"
if "subtab_tickets_local" not in st.session_state:
    st.session_state.subtab_tickets_local = "GESTION"
if "ultimo_sonido_reproducido_local" not in st.session_state:
    st.session_state.ultimo_sonido_reproducido_local = estado_global.get(
        "ultimo_ping_sonido_id", 0
    )
if "pagos_admin_desbloqueado" not in st.session_state:
    st.session_state.pagos_admin_desbloqueado = False
if "pedido_enfocado_escaner" not in st.session_state:
    st.session_state.pedido_enfocado_escaner = None
if "scanner_modal_open_pending" not in st.session_state:
    st.session_state.scanner_modal_open_pending = False
if "scanner_modal_config" not in st.session_state:
    st.session_state.scanner_modal_config = None
if "cliente_editando_codigo" not in st.session_state:
    st.session_state.cliente_editando_codigo = None


def abrir_modal_escaner(mode, ticket_id="", titulo=""):
    st.session_state.scanner_modal_config = {
        "mode": mode,
        "ticket_id": ticket_id,
        "titulo": titulo,
    }
    st.session_state.scanner_modal_open_pending = True


def cerrar_modal_escaner():
    st.session_state.scanner_modal_open_pending = False
    st.session_state.scanner_modal_config = None


def cambiar_vista_principal(nueva_vista):
    cerrar_modal_escaner()
    st.session_state.vista_local = nueva_vista
    if nueva_vista != "TICKETS":
        st.session_state.pagos_admin_desbloqueado = False


def cambiar_subtab_tickets(nueva_subtab):
    cerrar_modal_escaner()
    st.session_state.subtab_tickets_local = nueva_subtab
    if nueva_subtab != "PAGOS":
        st.session_state.pagos_admin_desbloqueado = False


def disparar_sync(guardar_disco=True):
    estado_global["version_sync"] += 1
    if guardar_disco:
        guardar_estado_vivo_disco(estado_global)


def normalizar_texto_orden(texto):
    reemplazos = (
        ("Á", "A"),
        ("É", "E"),
        ("Í", "I"),
        ("Ó", "O"),
        ("Ú", "U"),
        ("Ü", "U"),
        ("Ñ", "N"),
    )
    t = str(texto).strip().upper()
    for orig, dest in reemplazos:
        t = t.replace(orig, dest)
    return t


def parsear_fecha_recibo_utc(recibo):
    fecha_str = recibo.get("receipt_date") or recibo.get("created_at")
    if not fecha_str:
        return None
    try:
        dt = datetime.fromisoformat(str(fecha_str).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def obtener_clave_unica_ticket(recibo, idx_fallback=0):
    raw_id = recibo.get("id") or recibo.get("receipt_number")
    if raw_id:
        return str(raw_id)
    fecha_s = recibo.get("receipt_date") or recibo.get("created_at") or ""
    return f"rec_{idx_fallback}_{fecha_s}"


def obtener_nombre_item_completo(item):
    nombre = item.get("item_name", "Producto")
    variante = item.get("variant_name")
    if not variante or variante == "Default":
        variante = (
            item.get("option_values")
            or item.get("variant")
            or item.get("options")
            or ""
        )
    if isinstance(variante, list):
        variante = " / ".join([str(v.get("name") or v) for v in variante if v])
    elif isinstance(variante, dict):
        variante = str(variante.get("name", ""))
    if variante and variante != "Default" and str(variante).strip():
        return f"{nombre} ({variante})"
    return nombre


# BASE DE CLIENTES CON CÓDIGO EXCLUSIVO
def buscar_cliente_en_base(codigo="", nombre=""):
    cod_u = str(codigo or "").strip().upper()
    nom_u = str(nombre or "").strip().upper()
    for c in estado_global.get("clientes_base", []):
        if cod_u and str(c.get("codigo", "")).strip().upper() == cod_u:
            return c
    if nom_u:
        for c in estado_global.get("clientes_base", []):
            if str(c.get("nombre", "")).strip().upper() == nom_u:
                return c
    return None


def guardar_cliente_en_base(
    codigo,
    nombre,
    dia_habitual="",
    modalidad_habitual="PEDIDO EN RUTA",
    codigo_anterior=None,
):
    cod_u = str(codigo or "").strip().upper()
    nom_u = str(nombre or "").strip().upper()
    cod_ant_u = (
        str(codigo_anterior or "").strip().upper() if codigo_anterior else None
    )
    if not cod_u or not nom_u:
        return False, "Ingresa código y nombre del cliente."

    lista = estado_global.get("clientes_base", [])
    for c in lista:
        c_cod = str(c.get("codigo", "")).strip().upper()
        c_nom = str(c.get("nombre", "")).strip().upper()
        if c_cod == cod_u and c_cod != cod_ant_u:
            return (
                False,
                f"El código {cod_u} ya está asignado exclusivamente a {c_nom}.",
            )

    nueva_lista = []
    actualizado = False
    for c in lista:
        c_cod = str(c.get("codigo", "")).strip().upper()
        if cod_ant_u and c_cod == cod_ant_u:
            nueva_lista.append({
                "codigo": cod_u,
                "nombre": nom_u,
                "dia_habitual": dia_habitual,
                "modalidad_habitual": modalidad_habitual,
            })
            actualizado = True
        elif not cod_ant_u and c_cod == cod_u:
            nueva_lista.append({
                "codigo": cod_u,
                "nombre": nom_u,
                "dia_habitual": dia_habitual,
                "modalidad_habitual": modalidad_habitual,
            })
            actualizado = True
        else:
            nueva_lista.append(c)

    if not actualizado:
        nueva_lista.append({
            "codigo": cod_u,
            "nombre": nom_u,
            "dia_habitual": dia_habitual,
            "modalidad_habitual": modalidad_habitual,
        })

    if cod_ant_u and cod_ant_u != cod_u:
        for tid_k, cod_val in list(
            estado_global["codigos_clientes_tickets"].items()
        ):
            if str(cod_val).strip().upper() == cod_ant_u:
                estado_global["codigos_clientes_tickets"][tid_k] = cod_u

    for tid_k, cod_val in list(
        estado_global["codigos_clientes_tickets"].items()
    ):
        if str(cod_val).strip().upper() == cod_u:
            estado_global["titulos_personalizados_tickets"][tid_k] = nom_u

    estado_global["clientes_base"] = nueva_lista
    config_guardada["clientes_base"] = nueva_lista
    guardar_configuracion_sistema(config_guardada)
    disparar_sync()
    return True, f"Cliente {nom_u} ({cod_u}) guardado."


def eliminar_cliente_de_base(codigo):
    cod_u = str(codigo or "").strip().upper()
    nueva_lista = [
        c
        for c in estado_global.get("clientes_base", [])
        if str(c.get("codigo", "")).strip().upper() != cod_u
    ]
    estado_global["clientes_base"] = nueva_lista
    config_guardada["clientes_base"] = nueva_lista
    guardar_configuracion_sistema(config_guardada)


def sincronizar_adeudos_blindados(pedidos_configurados):
    adeudos = estado_global.setdefault("adeudos_permanentes", {})
    cambio = False
    ahora_str = datetime.now(TZ_MEXICO).strftime("%d/%m/%Y")

    for ped in pedidos_configurados:
        tid = ped["ticket_id"]
        if ped["pagado"]:
            if tid in adeudos and not adeudos[tid].get("pagado", False):
                adeudos[tid]["pagado"] = True
                adeudos[tid]["abonado"] = ped["abonado"]
                adeudos[tid]["saldo_restante"] = 0.0
                cambio = True
        else:
            prev = adeudos.get(tid, {})
            nuevo_reg = {
                "ticket_id": tid,
                "folio": ped["folio"],
                "cliente": ped["cliente"],
                "codigo_cliente": ped.get("codigo_cliente", ""),
                "dia": ped["dia"],
                "modalidad": ped["modalidad"],
                "paquetes": ped["paquetes"],
                "monto": ped["monto"],
                "abonado": ped["abonado"],
                "saldo_restante": ped["saldo_restante"],
                "nota": ped.get("nota", ""),
                "entregado": ped["entregado"],
                "pagado": False,
                "fecha_registro": prev.get("fecha_registro") or ahora_str,
            }
            if prev != nuevo_reg:
                adeudos[tid] = nuevo_reg
                cambio = True

    if cambio:
        guardar_estado_vivo_disco(estado_global)


def eliminar_adeudo_blindado(ticket_id):
    estado_global["adeudos_permanentes"].pop(ticket_id, None)
    estado_global["pagos_ruta_tickets"].add(ticket_id)
    disparar_sync()


def reproducir_alerta_nuevo_pedido():
    st.components.v1.html(
        """
        <script>
        (function() {
            try {
                const AudioCtx = window.parent.AudioContext || window.parent.webkitAudioContext || window.AudioContext || window.webkitAudioContext;
                if (!AudioCtx) return;
                const ctx = new AudioCtx();
                if (ctx.state === 'suspended') {
                    ctx.resume();
                }
                const now = ctx.currentTime;
                const notas = [
                    { freq: 587.33, start: 0.00, dur: 0.16 },
                    { freq: 880.00, start: 0.14, dur: 0.28 }
                ];
                notas.forEach(n => {
                    const osc = ctx.createOscillator();
                    const gain = ctx.createGain();
                    osc.type = 'triangle';
                    osc.frequency.setValueAtTime(n.freq, now + n.start);
                    gain.gain.setValueAtTime(0.001, now + n.start);
                    gain.gain.exponentialRampToValueAtTime(0.28, now + n.start + 0.02);
                    gain.gain.exponentialRampToValueAtTime(0.0001, now + n.start + n.dur);
                    osc.connect(gain);
                    gain.connect(ctx.destination);
                    osc.start(now + n.start);
                    osc.stop(now + n.start + n.dur + 0.02);
                });
            } catch (e) {}
        })();
        </script>
        """,
        height=0,
        width=0,
    )


def inyectar_soporte_offline_pwa():
    estado_snapshot = {
        "completados": list(estado_global["completados"]),
        "tickets_completados_items": list(
            estado_global["tickets_completados_items"]
        ),
        "tickets_fijados": list(estado_global["tickets_fijados"]),
        "paquetes_tickets": dict(estado_global["paquetes_tickets"]),
        "entregas_ruta_tickets": list(estado_global["entregas_ruta_tickets"]),
        "pagos_ruta_tickets": list(estado_global["pagos_ruta_tickets"]),
        "version_sync": int(estado_global["version_sync"]),
    }
    estado_json_str = json.dumps(estado_snapshot, ensure_ascii=False)

    st.components.v1.html(
        f"""
        <script>
        (function() {{
            const parentWin = window.parent;
            const parentDoc = parentWin.document;
            const SERVER_STATE = {estado_json_str};
            const STORAGE_KEY = 'mostacho_kds_offline_v1';

            function loadLocal() {{
                try {{
                    const raw = parentWin.localStorage.getItem(STORAGE_KEY);
                    return raw ? JSON.parse(raw) : null;
                }} catch (e) {{
                    return null;
                }}
            }}

            function saveLocal(data) {{
                try {{
                    parentWin.localStorage.setItem(STORAGE_KEY, JSON.stringify(data));
                }} catch (e) {{}}
            }}

            let localState = loadLocal();
            if (!localState || !Array.isArray(localState.queue) || localState.queue.length === 0) {{
                localState = {{
                    baseVersion: SERVER_STATE.version_sync,
                    completados: SERVER_STATE.completados,
                    tickets_completados_items: SERVER_STATE.tickets_completados_items,
                    tickets_fijados: SERVER_STATE.tickets_fijados,
                    paquetes_tickets: SERVER_STATE.paquetes_tickets,
                    entregas_ruta_tickets: SERVER_STATE.entregas_ruta_tickets,
                    pagos_ruta_tickets: SERVER_STATE.pagos_ruta_tickets,
                    queue: []
                }};
                saveLocal(localState);
            }}

            function updateNetworkBadge() {{
                const isOnline = parentWin.navigator.onLine;
                const dot = parentDoc.getElementById('kds-fab-net-dot');
                const txt = parentDoc.getElementById('kds-fab-net-txt');
                if (dot && txt) {{
                    const qLen = (localState && localState.queue) ? localState.queue.length : 0;
                    if (isOnline) {{
                        dot.classList.remove('offline');
                        txt.textContent = qLen > 0 ? ('SYNC ' + qLen) : 'ONLINE';
                    }} else {{
                        dot.classList.add('offline');
                        txt.textContent = qLen > 0 ? ('OFFLINE · ' + qLen) : 'OFFLINE';
                    }}
                }}
            }}

            function applyOfflineVisuals() {{
                if (!localState) return;
                const doneItems = new Set(localState.tickets_completados_items || []);
                parentDoc.querySelectorAll('.espejo-anchor-hidden[data-kds-offline-target]').forEach(anchor => {{
                    const targetId = anchor.getAttribute('data-kds-offline-target');
                    const container = anchor.closest('.element-container');
                    if (!container || !container.nextElementSibling) return;
                    const btn = container.nextElementSibling.querySelector('button');
                    if (!btn) return;
                    const p = btn.querySelector('p');
                    if (doneItems.has(targetId)) {{
                        btn.style.setProperty('background', '#047857', 'important');
                        btn.style.setProperty('background-color', '#047857', 'important');
                        btn.style.setProperty('border', '1px solid rgba(255,255,255,0.12)', 'important');
                        if (p) {{
                            p.style.setProperty('text-decoration', 'line-through', 'important');
                            p.style.setProperty('text-decoration-thickness', '2.5px', 'important');
                            p.style.setProperty('opacity', '0.85', 'important');
                        }}
                    }}
                }});
            }}

            function handleOfflineClick(action, target) {{
                if (!localState) return;
                if (action === 'toggle_ticket_item') {{
                    const setItems = new Set(localState.tickets_completados_items || []);
                    if (setItems.has(target)) setItems.delete(target);
                    else setItems.add(target);
                    localState.tickets_completados_items = Array.from(setItems);
                }} else if (action === 'toggle_pin_ticket') {{
                    const setPins = new Set(localState.tickets_fijados || []);
                    if (setPins.has(target)) setPins.delete(target);
                    else setPins.add(target);
                    localState.tickets_fijados = Array.from(setPins);
                }} else if (action === 'cycle_paquetes_ticket') {{
                    const cur = Number((localState.paquetes_tickets || {{}})[target] || 1);
                    localState.paquetes_tickets[target] = cur >= 10 ? 1 : (cur + 1);
                }} else if (action === 'toggle_entrega_ruta') {{
                    const setEnt = new Set(localState.entregas_ruta_tickets || []);
                    if (setEnt.has(target)) setEnt.delete(target);
                    else setEnt.add(target);
                    localState.entregas_ruta_tickets = Array.from(setEnt);
                }} else if (action === 'toggle_pago_ruta') {{
                    const setPag = new Set(localState.pagos_ruta_tickets || []);
                    if (setPag.has(target)) setPag.delete(target);
                    else setPag.add(target);
                    localState.pagos_ruta_tickets = Array.from(setPag);
                }}
                localState.queue.push({{ action: action, target: target, ts: Date.now() }});
                saveLocal(localState);
                applyOfflineVisuals();
                updateNetworkBadge();
            }}

            function flushOfflineQueue() {{
                if (!parentWin.navigator.onLine) return;
                localState = loadLocal();
                if (!localState || !Array.isArray(localState.queue) || localState.queue.length === 0) {{
                    updateNetworkBadge();
                    return;
                }}
                const url = new parentWin.URL(parentWin.location.href);
                if (url.searchParams.has('kds_offline_sync')) return;
                const payload = JSON.stringify(localState.queue);
                localState.queue = [];
                saveLocal(localState);
                url.searchParams.set('kds_offline_sync', payload);
                parentWin.location.replace(url.toString());
            }}

            if (!parentWin.__kdsOfflineInstalled) {{
                parentWin.__kdsOfflineInstalled = true;
                parentWin.addEventListener('online', () => {{
                    updateNetworkBadge();
                    flushOfflineQueue();
                }});
                parentWin.addEventListener('offline', () => {{
                    updateNetworkBadge();
                }});
                parentDoc.addEventListener('click', (ev) => {{
                    if (parentWin.navigator.onLine) return;
                    const btn = ev.target.closest('button');
                    if (!btn) return;
                    const btnContainer = btn.closest('.element-container');
                    if (!btnContainer || !btnContainer.previousElementSibling) return;
                    const anchor = btnContainer.previousElementSibling.querySelector('[data-kds-offline-action]');
                    if (!anchor) return;
                    ev.preventDefault();
                    ev.stopPropagation();
                    const action = anchor.getAttribute('data-kds-offline-action');
                    const target = anchor.getAttribute('data-kds-offline-target');
                    handleOfflineClick(action, target);
                }}, true);
            }}

            updateNetworkBadge();
            if (!parentWin.navigator.onLine) {{
                applyOfflineVisuals();
            }} else if (localState && localState.queue && localState.queue.length > 0) {{
                flushOfflineQueue();
            }}
        }})();
        </script>
        """,
        height=0,
        width=0,
    )


def procesar_cola_offline_si_existe():
    if "kds_offline_sync" not in st.query_params:
        return
    raw_payload = st.query_params.get("kds_offline_sync", "")
    try:
        eventos = json.loads(raw_payload)
        if isinstance(eventos, list):
            for ev in eventos:
                act = ev.get("action")
                tgt = str(ev.get("target", ""))
                if not tgt:
                    continue
                if act == "toggle_ticket_item":
                    if tgt in estado_global["tickets_completados_items"]:
                        estado_global["tickets_completados_items"].discard(tgt)
                    else:
                        estado_global["tickets_completados_items"].add(tgt)
                elif act == "toggle_pin_ticket":
                    if tgt in estado_global["tickets_fijados"]:
                        estado_global["tickets_fijados"].discard(tgt)
                    else:
                        estado_global["tickets_fijados"].add(tgt)
                elif act == "cycle_paquetes_ticket":
                    actual_p = int(
                        estado_global["paquetes_tickets"].get(tgt, 1)
                    )
                    estado_global["paquetes_tickets"][tgt] = (
                        1 if actual_p >= 10 else actual_p + 1
                    )
                elif act == "toggle_entrega_ruta":
                    if tgt in estado_global["entregas_ruta_tickets"]:
                        estado_global["entregas_ruta_tickets"].discard(tgt)
                    else:
                        estado_global["entregas_ruta_tickets"].add(tgt)
                elif act == "toggle_pago_ruta":
                    if tgt in estado_global["pagos_ruta_tickets"]:
                        estado_global["pagos_ruta_tickets"].discard(tgt)
                    else:
                        estado_global["pagos_ruta_tickets"].add(tgt)
            disparar_sync()
            st.toast("Cambios offline sincronizados")
    except Exception:
        pass
    finally:
        del st.query_params["kds_offline_sync"]
        st.rerun()


procesar_cola_offline_si_existe()
inyectar_soporte_offline_pwa()


# FUNCIONES DE CONTROL DE ESTADO (CON SINCRONIZACIÓN ENTRE TABLERO Y TICKETS)
def sincronizar_estado_producto_en_tickets(producto, marcar_completado):
    recibos_sync = obtener_recibos_hoy()
    for idx_r, rec in enumerate(recibos_sync):
        t_id = obtener_clave_unica_ticket(rec, idx_r)
        for idx_i, item in enumerate(rec.get("line_items", [])):
            nom_comp = obtener_nombre_item_completo(item)
            if nom_comp == producto:
                uid = f"{t_id}_{idx_i}_{nom_comp}"
                if marcar_completado:
                    estado_global["tickets_completados_items"].add(uid)
                else:
                    estado_global["tickets_completados_items"].discard(uid)


def sincronizar_producto_desde_tickets(producto):
    recibos_sync = obtener_recibos_hoy()
    total_ocurrencias = 0
    ocurrencias_listas = 0
    total_piezas_prod = 0

    for idx_r, rec in enumerate(recibos_sync):
        t_id = obtener_clave_unica_ticket(rec, idx_r)
        for idx_i, item in enumerate(rec.get("line_items", [])):
            nom_comp = obtener_nombre_item_completo(item)
            if nom_comp == producto:
                total_ocurrencias += 1
                q_val = item.get("quantity", 0)
                total_piezas_prod += (
                    int(q_val) if float(q_val).is_integer() else q_val
                )
                uid = f"{t_id}_{idx_i}_{nom_comp}"
                if uid in estado_global["tickets_completados_items"]:
                    ocurrencias_listas += 1

    if total_ocurrencias > 0:
        if ocurrencias_listas == total_ocurrencias:
            estado_global["completados"].add(producto)
            estado_global["cantidades_al_completar"][
                producto
            ] = total_piezas_prod
        else:
            estado_global["completados"].discard(producto)
            estado_global["cantidades_al_completar"].pop(producto, None)


def alternar_estado(producto, cantidad_actual):
    if producto in estado_global["completados"]:
        estado_global["completados"].remove(producto)
        estado_global["cantidades_al_completar"].pop(producto, None)
        sincronizar_estado_producto_en_tickets(producto, False)
    else:
        estado_global["completados"].add(producto)
        estado_global["cantidades_al_completar"][producto] = cantidad_actual
        sincronizar_estado_producto_en_tickets(producto, True)
    disparar_sync()


def alternar_urgente(producto):
    if producto in estado_global["urgentes_activos"]:
        estado_global["urgentes_activos"].remove(producto)
        if producto in estado_global["productos_manuales_global"] and isinstance(
            estado_global["productos_manuales_global"][producto], dict
        ):
            estado_global["productos_manuales_global"][producto]["urgente"] = False
    else:
        estado_global["urgentes_activos"].add(producto)
        if producto in estado_global["productos_manuales_global"] and isinstance(
            estado_global["productos_manuales_global"][producto], dict
        ):
            estado_global["productos_manuales_global"][producto]["urgente"] = True
    disparar_sync()


def alternar_fijar_ticket(ticket_id):
    if ticket_id in estado_global["tickets_fijados"]:
        estado_global["tickets_fijados"].remove(ticket_id)
    else:
        estado_global["tickets_fijados"].add(ticket_id)
    disparar_sync()


def ciclar_paquetes_ticket(ticket_id):
    actual = int(estado_global["paquetes_tickets"].get(ticket_id, 1))
    siguiente = 1 if actual >= 10 else actual + 1
    estado_global["paquetes_tickets"][ticket_id] = siguiente
    disparar_sync()


def alternar_entrega_ruta(ticket_id):
    total_paq = int(estado_global["paquetes_tickets"].get(ticket_id, 1))
    if ticket_id in estado_global["entregas_ruta_tickets"]:
        estado_global["entregas_ruta_tickets"].remove(ticket_id)
        estado_global["paquetes_entregados_tickets"][ticket_id] = 0
    else:
        estado_global["entregas_ruta_tickets"].add(ticket_id)
        estado_global["paquetes_entregados_tickets"][ticket_id] = total_paq
    disparar_sync()


def alternar_pago_ruta(ticket_id):
    if ticket_id in estado_global["pagos_ruta_tickets"]:
        estado_global["pagos_ruta_tickets"].remove(ticket_id)
        if ticket_id in estado_global["adeudos_permanentes"]:
            estado_global["adeudos_permanentes"][ticket_id]["pagado"] = False
    else:
        estado_global["pagos_ruta_tickets"].add(ticket_id)
        if ticket_id in estado_global["adeudos_permanentes"]:
            estado_global["adeudos_permanentes"][ticket_id]["pagado"] = True
            estado_global["adeudos_permanentes"][ticket_id][
                "saldo_restante"
            ] = 0.0
    disparar_sync()


def registrar_abono_ticket(ticket_id, monto_abono, monto_total):
    abono_val = float(monto_abono or 0.0)
    if abono_val <= 0:
        return
    abonado_previo = float(
        estado_global["abonos_ruta_tickets"].get(ticket_id, 0.0) or 0.0
    )
    nuevo_acumulado = round(abonado_previo + abono_val, 2)
    estado_global["abonos_ruta_tickets"][ticket_id] = nuevo_acumulado

    if ticket_id in estado_global["adeudos_permanentes"]:
        estado_global["adeudos_permanentes"][ticket_id][
            "abonado"
        ] = nuevo_acumulado
        if monto_total > 0:
            estado_global["adeudos_permanentes"][ticket_id][
                "saldo_restante"
            ] = max(0.0, monto_total - nuevo_acumulado)

    if monto_total > 0 and nuevo_acumulado >= (monto_total - 0.01):
        estado_global["pagos_ruta_tickets"].add(ticket_id)
        if ticket_id in estado_global["adeudos_permanentes"]:
            estado_global["adeudos_permanentes"][ticket_id]["pagado"] = True
            estado_global["adeudos_permanentes"][ticket_id][
                "saldo_restante"
            ] = 0.0
        st.toast("¡Saldo liquidado al 100%!")
    else:
        estado_global["pagos_ruta_tickets"].discard(ticket_id)
        if ticket_id in estado_global["adeudos_permanentes"]:
            estado_global["adeudos_permanentes"][ticket_id]["pagado"] = False
        st.toast(f"Abono de ${abono_val:,.2f} registrado")
    disparar_sync()


def limpiar_abonos_ticket(ticket_id):
    estado_global["abonos_ruta_tickets"].pop(ticket_id, None)
    estado_global["pagos_ruta_tickets"].discard(ticket_id)
    if ticket_id in estado_global["adeudos_permanentes"]:
        monto_h = float(
            estado_global["adeudos_permanentes"][ticket_id].get("monto", 0.0)
        )
        estado_global["adeudos_permanentes"][ticket_id]["abonado"] = 0.0
        estado_global["adeudos_permanentes"][ticket_id][
            "saldo_restante"
        ] = monto_h
        estado_global["adeudos_permanentes"][ticket_id]["pagado"] = False
    disparar_sync()
    st.toast("Abonos reiniciados")


def mover_parada_ruta(ticket_id, direccion, lista_ids_visibles):
    orden_actual = list(estado_global.get("orden_ruta_tickets", []))
    for tid in lista_ids_visibles:
        if tid not in orden_actual:
            orden_actual.append(tid)
    if ticket_id not in lista_ids_visibles:
        return
    idx_vis = lista_ids_visibles.index(ticket_id)
    nuevo_idx_vis = idx_vis + direccion
    if nuevo_idx_vis < 0 or nuevo_idx_vis >= len(lista_ids_visibles):
        return
    tid_vecino = lista_ids_visibles[nuevo_idx_vis]
    pos_a = orden_actual.index(ticket_id)
    pos_b = orden_actual.index(tid_vecino)
    orden_actual[pos_a], orden_actual[pos_b] = (
        orden_actual[pos_b],
        orden_actual[pos_a],
    )
    estado_global["orden_ruta_tickets"] = orden_actual
    disparar_sync()


def subir_pedido_primero_ruta(ticket_id):
    orden_actual = [
        tid
        for tid in estado_global.get("orden_ruta_tickets", [])
        if tid != ticket_id
    ]
    estado_global["orden_ruta_tickets"] = [ticket_id] + orden_actual
    disparar_sync()


def asignar_colaborador_callback(producto):
    seleccion = st.session_state.get(f"select_asignar_{producto}")
    if seleccion == "NINGUNO":
        estado_global["asignaciones_productos"].pop(producto, None)
    elif seleccion:
        estado_global["asignaciones_productos"][producto] = seleccion
    disparar_sync()


def asignar_dia_ticket_callback(ticket_id):
    seleccion = st.session_state.get(f"select_dia_ticket_{ticket_id}")
    if seleccion == "SIN ASIGNAR":
        estado_global["dias_entrega_tickets"].pop(ticket_id, None)
    elif seleccion:
        estado_global["dias_entrega_tickets"][ticket_id] = seleccion
    disparar_sync()


def asignar_tipo_entrega_callback(ticket_id):
    seleccion = st.session_state.get(f"select_tipo_entrega_{ticket_id}")
    if seleccion:
        estado_global["tipos_entrega_tickets"][ticket_id] = seleccion
    disparar_sync()


def aplicar_cliente_frecuente_ticket_callback(ticket_id):
    seleccion = st.session_state.get(f"select_cli_base_{ticket_id}")
    if not seleccion or seleccion == "MANUAL / SIN SELECCIONAR":
        return
    codigo_sel = seleccion.split(" · ")[0].strip().upper()
    cli_obj = buscar_cliente_en_base(codigo=codigo_sel)
    if not cli_obj:
        return
    estado_global["codigos_clientes_tickets"][ticket_id] = cli_obj["codigo"]
    estado_global["titulos_personalizados_tickets"][ticket_id] = cli_obj[
        "nombre"
    ]
    if cli_obj.get("dia_habitual"):
        estado_global["dias_entrega_tickets"][ticket_id] = cli_obj[
            "dia_habitual"
        ]
    if cli_obj.get("modalidad_habitual"):
        estado_global["tipos_entrega_tickets"][ticket_id] = cli_obj[
            "modalidad_habitual"
        ]
    disparar_sync()


def aplicar_cliente_frecuente_manual_form_callback():
    seleccion = st.session_state.get("sel_cli_manual_form")
    if not seleccion or seleccion == "MANUAL / NUEVO":
        return
    codigo_sel = seleccion.split(" · ")[0].strip().upper()
    cli_obj = buscar_cliente_en_base(codigo=codigo_sel)
    if not cli_obj:
        return
    st.session_state["inp_cod_manual_t"] = cli_obj["codigo"]
    st.session_state["inp_cli_manual_t"] = cli_obj["nombre"]
    if cli_obj.get("dia_habitual") in estado_global.get(
        "dias_entrega_activos", []
    ):
        st.session_state["sel_dia_manual_t"] = cli_obj["dia_habitual"]
    if cli_obj.get("modalidad_habitual") in (
        "PEDIDO EN RUTA",
        "PASAR A RECOGER",
    ):
        st.session_state["sel_mod_manual_t"] = cli_obj["modalidad_habitual"]


def toggle_dia_activo_callback(dia):
    activo = st.session_state.get(f"chk_dia_activo_{dia}", False)
    lista_actual = list(estado_global["dias_entrega_activos"])
    if activo and dia not in lista_actual:
        lista_actual.append(dia)
    elif not activo and dia in lista_actual:
        if len(lista_actual) > 1:
            lista_actual.remove(dia)
        else:
            st.session_state[f"chk_dia_activo_{dia}"] = True
            return
    lista_ordenada = [d for d in TODOS_LOS_DIAS_SEMANA if d in lista_actual]
    estado_global["dias_entrega_activos"] = lista_ordenada
    config_guardada["dias_entrega_activos"] = lista_ordenada
    guardar_configuracion_sistema(config_guardada)
    disparar_sync(guardar_disco=False)


def toggle_sonido_callback():
    nuevo_val = st.session_state.get("chk_sonido_nuevo_ticket", True)
    estado_global["sonido_nuevo_ticket"] = nuevo_val
    config_guardada["sonido_nuevo_ticket"] = nuevo_val
    guardar_configuracion_sistema(config_guardada)
    disparar_sync(guardar_disco=False)


def aplicar_corte_hermetico(nuevo_corte_utc, limpiar_contenido=True):
    with estado_global["lock_sync"]:
        estado_global["hora_corte_utc"] = nuevo_corte_utc
        estado_global["candado_corte_activo"] = True
        estado_global["ids_recibos_conocidos"] = None
        if limpiar_contenido:
            estado_global["completados"].clear()
            estado_global["cantidades_al_completar"].clear()
            estado_global["asignaciones_productos"].clear()
            estado_global["productos_manuales_global"].clear()
            estado_global["urgentes_activos"].clear()
            estado_global["tiempos_creacion_manual"].clear()
            estado_global["cantidades_previas_productos"].clear()
            estado_global["notas_tablero"].clear()
            estado_global["tickets_completados_items"].clear()
            estado_global["dias_entrega_tickets"].clear()
            estado_global["tipos_entrega_tickets"].clear()
            estado_global["titulos_personalizados_tickets"].clear()
            estado_global["notas_personalizadas_tickets"].clear()
            estado_global["codigos_clientes_tickets"].clear()
            estado_global["tickets_fijados"].clear()
            estado_global["paquetes_tickets"].clear()
            estado_global["paquetes_cargados_tickets"].clear()
            estado_global["paquetes_entregados_tickets"].clear()
            estado_global["entregas_ruta_tickets"].clear()
            estado_global["pagos_ruta_tickets"].clear()
            estado_global["abonos_ruta_tickets"].clear()
            estado_global["montos_manuales_tickets"].clear()
            estado_global["orden_ruta_tickets"].clear()
            estado_global["tickets_manuales"].clear()
            estado_global["descartar_celebracion"] = False
            estado_global["descartar_celebracion_tickets"] = False
        obtener_recibos_hoy_cached.clear()
        disparar_sync()


def borrar_todo():
    estado_global["respaldo"] = {
        "hora_corte_utc": estado_global["hora_corte_utc"],
        "candado_corte_activo": estado_global["candado_corte_activo"],
        "completados": estado_global["completados"].copy(),
        "cantidades_al_completar": estado_global[
            "cantidades_al_completar"
        ].copy(),
        "asignaciones_productos": estado_global[
            "asignaciones_productos"
        ].copy(),
        "productos_manuales_global": estado_global[
            "productos_manuales_global"
        ].copy(),
        "urgentes_activos": estado_global["urgentes_activos"].copy(),
        "tiempos_creacion_manual": estado_global[
            "tiempos_creacion_manual"
        ].copy(),
        "cantidades_previas_productos": estado_global[
            "cantidades_previas_productos"
        ].copy(),
        "notas_tablero": list(estado_global["notas_tablero"]),
        "tickets_completados_items": estado_global[
            "tickets_completados_items"
        ].copy(),
        "dias_entrega_tickets": estado_global["dias_entrega_tickets"].copy(),
        "tipos_entrega_tickets": estado_global[
            "tipos_entrega_tickets"
        ].copy(),
        "titulos_personalizados_tickets": estado_global[
            "titulos_personalizados_tickets"
        ].copy(),
        "notas_personalizadas_tickets": estado_global[
            "notas_personalizadas_tickets"
        ].copy(),
        "codigos_clientes_tickets": estado_global[
            "codigos_clientes_tickets"
        ].copy(),
        "tickets_fijados": estado_global["tickets_fijados"].copy(),
        "paquetes_tickets": estado_global["paquetes_tickets"].copy(),
        "paquetes_cargados_tickets": estado_global[
            "paquetes_cargados_tickets"
        ].copy(),
        "paquetes_entregados_tickets": estado_global[
            "paquetes_entregados_tickets"
        ].copy(),
        "entregas_ruta_tickets": estado_global[
            "entregas_ruta_tickets"
        ].copy(),
        "pagos_ruta_tickets": estado_global["pagos_ruta_tickets"].copy(),
        "abonos_ruta_tickets": estado_global["abonos_ruta_tickets"].copy(),
        "montos_manuales_tickets": estado_global[
            "montos_manuales_tickets"
        ].copy(),
        "orden_ruta_tickets": list(estado_global["orden_ruta_tickets"]),
        "tickets_manuales": list(estado_global["tickets_manuales"]),
    }

    recibos_actuales = obtener_recibos_hoy()
    max_fecha_loyverse = None
    for r in recibos_actuales:
        if not r.get("es_manual"):
            dt_r = parsear_fecha_recibo_utc(r)
            if dt_r and (
                max_fecha_loyverse is None or dt_r > max_fecha_loyverse
            ):
                max_fecha_loyverse = dt_r

    ahora_utc = datetime.now(timezone.utc)
    if max_fecha_loyverse and max_fecha_loyverse > ahora_utc:
        corte_sellado = max_fecha_loyverse + timedelta(seconds=1)
    else:
        corte_sellado = ahora_utc

    aplicar_corte_hermetico(corte_sellado, limpiar_contenido=True)
    st.session_state.pedido_enfocado_escaner = None
    cerrar_modal_escaner()
    st.toast("Tablero reiniciado en cero")


def restaurar_estado():
    if estado_global["respaldo"] is not None:
        resp = estado_global["respaldo"]
        estado_global["hora_corte_utc"] = resp["hora_corte_utc"]
        estado_global["candado_corte_activo"] = resp.get(
            "candado_corte_activo", False
        )
        estado_global["completados"] = resp["completados"]
        estado_global["cantidades_al_completar"] = resp[
            "cantidades_al_completar"
        ]
        estado_global["asignaciones_productos"] = resp[
            "asignaciones_productos"
        ]
        estado_global["productos_manuales_global"] = resp[
            "productos_manuales_global"
        ]
        estado_global["urgentes_activos"] = resp["urgentes_activos"]
        estado_global["tiempos_creacion_manual"] = resp[
            "tiempos_creacion_manual"
        ]
        estado_global["cantidades_previas_productos"] = resp[
            "cantidades_previas_productos"
        ]
        estado_global["notas_tablero"] = resp.get("notas_tablero", [])
        estado_global["tickets_completados_items"] = resp.get(
            "tickets_completados_items", set()
        )
        estado_global["dias_entrega_tickets"] = resp.get(
            "dias_entrega_tickets", {}
        )
        estado_global["tipos_entrega_tickets"] = resp.get(
            "tipos_entrega_tickets", {}
        )
        estado_global["titulos_personalizados_tickets"] = resp.get(
            "titulos_personalizados_tickets", {}
        )
        estado_global["notas_personalizadas_tickets"] = resp.get(
            "notas_personalizadas_tickets", {}
        )
        estado_global["codigos_clientes_tickets"] = resp.get(
            "codigos_clientes_tickets", {}
        )
        estado_global["tickets_fijados"] = resp.get("tickets_fijados", set())
        estado_global["paquetes_tickets"] = resp.get("paquetes_tickets", {})
        estado_global["paquetes_cargados_tickets"] = resp.get(
            "paquetes_cargados_tickets", {}
        )
        estado_global["paquetes_entregados_tickets"] = resp.get(
            "paquetes_entregados_tickets", {}
        )
        estado_global["entregas_ruta_tickets"] = resp.get(
            "entregas_ruta_tickets", set()
        )
        estado_global["pagos_ruta_tickets"] = resp.get(
            "pagos_ruta_tickets", set()
        )
        estado_global["abonos_ruta_tickets"] = resp.get(
            "abonos_ruta_tickets", {}
        )
        estado_global["montos_manuales_tickets"] = resp.get(
            "montos_manuales_tickets", {}
        )
        estado_global["orden_ruta_tickets"] = resp.get(
            "orden_ruta_tickets", []
        )
        estado_global["tickets_manuales"] = resp.get("tickets_manuales", [])
        estado_global["ids_recibos_conocidos"] = None
        estado_global["respaldo"] = None
        estado_global["descartar_celebracion"] = False
        estado_global["descartar_celebracion_tickets"] = False
        obtener_recibos_hoy_cached.clear()
        disparar_sync()
        st.toast("Estado anterior restaurado")


def parsear_lineas_productos_manuales(texto_lineas):
    items_resultado = []
    for linea in texto_lineas.splitlines():
        l_clean = linea.strip()
        if not l_clean:
            continue
        partes = l_clean.split(" ", 1)
        if len(partes) == 2 and partes[0].replace(".", "", 1).isdigit():
            cant = float(partes[0])
            cant_final = int(cant) if cant.is_integer() else cant
            nombre_prod = partes[1].strip().upper()
        else:
            cant_final = 1
            nombre_prod = l_clean.upper()
        if nombre_prod:
            items_resultado.append({
                "item_name": nombre_prod,
                "quantity": cant_final,
                "variant_name": "",
            })
    return items_resultado


@st.cache_data(ttl=2, show_spinner=False)
def obtener_recibos_hoy_cached(corte_iso_str, filtrar_por_corte):
    url = "https://api.loyverse.com/v1.0/receipts"
    corte_dt = datetime.fromisoformat(corte_iso_str)
    if corte_dt.tzinfo is None:
        corte_dt = corte_dt.replace(tzinfo=timezone.utc)

    params = {
        "created_at_min": corte_dt.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
        "limit": 250,
    }
    try:
        response = requests.get(
            url, headers=HEADERS, params=params, timeout=10
        )
        if response.status_code == 200:
            recibos = response.json().get("receipts", [])
            recibos_filtrados = []
            for r in recibos:
                if r.get("cancelled_at") is not None:
                    continue
                if r.get("receipt_type") == "REFUND":
                    continue
                if filtrar_por_corte:
                    dt_recibo = parsear_fecha_recibo_utc(r)
                    if dt_recibo is not None and dt_recibo < corte_dt:
                        continue
                recibos_filtrados.append(r)
            return recibos_filtrados
        return []
    except Exception:
        return []


def obtener_recibos_hoy():
    ahora_mx = datetime.now(TZ_MEXICO)
    inicio_dia_mx_utc = ahora_mx.replace(
        hour=0, minute=0, second=0, microsecond=0
    ).astimezone(timezone.utc)

    if estado_global.get("candado_corte_activo", False):
        corte_utc = estado_global["hora_corte_utc"]
        filtrar_estricto = True
    else:
        corte_utc = inicio_dia_mx_utc
        estado_global["hora_corte_utc"] = inicio_dia_mx_utc
        filtrar_estricto = False

    recibos_api = obtener_recibos_hoy_cached(
        corte_utc.isoformat(), filtrar_estricto
    )
    recibos_manuales = list(estado_global.get("tickets_manuales", []))
    todos = recibos_manuales + recibos_api
    todos.sort(
        key=lambda r: parsear_fecha_recibo_utc(r)
        or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    return todos


# LÓGICA DE ESCÁNER DE CÓDIGOS DE CLIENTE / PAQUETES
def construir_ficha_pedido(
    tid,
    cliente,
    codigo,
    folio,
    dia,
    modalidad,
    cargados,
    entregados,
    total_paq,
):
    return {
        "ticket_id": tid,
        "cliente": cliente,
        "codigo": codigo,
        "folio": folio,
        "dia": dia,
        "modalidad": modalidad,
        "cargados": cargados,
        "entregados": entregados,
        "total_paq": total_paq,
        "ts": time.time(),
    }


def resolver_dueno_por_codigo(codigo_raw, pedidos_configurados, recibos_todos):
    cod = str(codigo_raw or "").strip().upper()
    if not cod:
        return None, None, None

    if "|" in cod:
        cod_cliente_parte = cod.split("|")[0].strip()
    elif "/" in cod and not cod.startswith("HTTP"):
        cod_cliente_parte = cod.split("/")[0].strip()
    elif "#" in cod:
        cod_cliente_parte = cod.split("#")[0].strip()
    else:
        cod_cliente_parte = cod

    for ped in pedidos_configurados:
        if (
            ped.get("codigo_cliente")
            and ped["codigo_cliente"].upper() == cod_cliente_parte
        ):
            return ped["ticket_id"], ped, None

    for idx_r, rec in enumerate(recibos_todos):
        tid = obtener_clave_unica_ticket(rec, idx_r)
        cod_t = (
            estado_global["codigos_clientes_tickets"].get(tid, "").upper()
        )
        folio_t = str(rec.get("receipt_number", "")).strip().upper()
        if (cod_t and cod_t == cod_cliente_parte) or (
            folio_t and folio_t == cod_cliente_parte
        ):
            ped_match = next(
                (p for p in pedidos_configurados if p["ticket_id"] == tid),
                None,
            )
            return tid, ped_match, rec

    cli_base = buscar_cliente_en_base(codigo=cod_cliente_parte)
    if cli_base:
        nom_base = cli_base["nombre"].upper()
        for idx_r, rec in enumerate(recibos_todos):
            tid = obtener_clave_unica_ticket(rec, idx_r)
            cust_api = rec.get("customer_name") or (
                rec.get("customer", {}).get("name")
                if isinstance(rec.get("customer"), dict)
                else ""
            )
            alias = estado_global["titulos_personalizados_tickets"].get(
                tid, ""
            )
            nom_rec = (alias if alias else cust_api).strip().upper()
            if nom_rec == nom_base:
                estado_global["codigos_clientes_tickets"][tid] = cli_base[
                    "codigo"
                ]
                cli_obj_dia = cli_base.get("dia_habitual")
                if (
                    not estado_global["dias_entrega_tickets"].get(tid)
                    and cli_obj_dia
                ):
                    estado_global["dias_entrega_tickets"][tid] = cli_obj_dia
                ped_match = next(
                    (p for p in pedidos_configurados if p["ticket_id"] == tid),
                    None,
                )
                return tid, ped_match, rec
        return None, None, {"cliente_base_sin_pedido": cli_base}

    return None, None, None


def procesar_escaneo_paquete(
    codigo_raw,
    modo,
    pedidos_configurados,
    recibos_todos=None,
    ticket_id_objetivo="",
):
    cod = str(codigo_raw or "").strip().upper()
    if not cod:
        return "err", "Código vacío.", None

    recibos_lista = (
        recibos_todos if recibos_todos is not None else obtener_recibos_hoy()
    )

    if ticket_id_objetivo:
        tid_encontrado = ticket_id_objetivo
        ped_encontrado = next(
            (
                p
                for p in pedidos_configurados
                if p["ticket_id"] == tid_encontrado
            ),
            None,
        )
        rec_encontrado = next(
            (
                r
                for i, r in enumerate(recibos_lista)
                if obtener_clave_unica_ticket(r, i) == tid_encontrado
            ),
            None,
        )
    else:
        tid_encontrado, ped_encontrado, rec_encontrado = (
            resolver_dueno_por_codigo(
                cod, pedidos_configurados, recibos_lista
            )
        )

    if (
        isinstance(rec_encontrado, dict)
        and "cliente_base_sin_pedido" in rec_encontrado
    ):
        cli_b = rec_encontrado["cliente_base_sin_pedido"]
        return (
            "warn",
            f"Código {cli_b['codigo']} pertenece a {cli_b['nombre']}, pero hoy no tiene ticket activo.",
            None,
        )

    if not tid_encontrado:
        return (
            "err",
            f"Código '{cod}' no coincide con ningún cliente ni ticket activo.",
            None,
        )

    if ped_encontrado:
        cliente_nom = ped_encontrado["cliente"]
        codigo_cli = ped_encontrado.get("codigo_cliente", "")
        folio_num = ped_encontrado["folio"]
        dia_ent = ped_encontrado["dia"]
        mod_ent = ped_encontrado["modalidad"]
    else:
        cust_api = (
            rec_encontrado.get("customer_name")
            or (
                rec_encontrado.get("customer", {}).get("name")
                if isinstance(rec_encontrado.get("customer"), dict)
                else ""
            )
            if rec_encontrado
            else ""
        )
        cliente_nom = (
            estado_global["titulos_personalizados_tickets"].get(
                tid_encontrado
            )
            or (cust_api.upper() if cust_api else "CLIENTE")
        )
        codigo_cli = estado_global["codigos_clientes_tickets"].get(
            tid_encontrado, ""
        )
        folio_num = (
            rec_encontrado.get("receipt_number", "S/N")
            if rec_encontrado
            else "S/N"
        )
        dia_ent = estado_global["dias_entrega_tickets"].get(
            tid_encontrado, "SIN DÍA"
        )
        mod_ent = estado_global["tipos_entrega_tickets"].get(
            tid_encontrado, "PEDIDO EN RUTA"
        )

    total_paq = int(estado_global["paquetes_tickets"].get(tid_encontrado, 1))
    cargados_actual = int(
        estado_global["paquetes_cargados_tickets"].get(tid_encontrado, 0)
    )
    entregados_actual = int(
        estado_global["paquetes_entregados_tickets"].get(tid_encontrado, 0)
    )

    if modo == "CARGAR_A_RUTA":
        if not estado_global["dias_entrega_tickets"].get(tid_encontrado):
            dias_act = estado_global.get("dias_entrega_activos", ["MIÉRCOLES"])
            dia_ent = dias_act[0]
            estado_global["dias_entrega_tickets"][tid_encontrado] = dia_ent
        estado_global["tipos_entrega_tickets"][
            tid_encontrado
        ] = "PEDIDO EN RUTA"
        mod_ent = "PEDIDO EN RUTA"

        nuevo_cargado = min(total_paq, cargados_actual + 1)
        estado_global["paquetes_cargados_tickets"][
            tid_encontrado
        ] = nuevo_cargado
        subir_pedido_primero_ruta(tid_encontrado)

        ficha = construir_ficha_pedido(
            tid_encontrado,
            cliente_nom,
            codigo_cli,
            folio_num,
            dia_ent,
            mod_ent,
            nuevo_cargado,
            entregados_actual,
            total_paq,
        )
        if cargados_actual >= total_paq:
            return (
                "warn",
                f"PEDIDO: {cliente_nom} · Ya tenía {total_paq}/{total_paq} paquetes cargados.",
                ficha,
            )
        return (
            "ok",
            f"PEDIDO: {cliente_nom} · Subido a ruta ({nuevo_cargado}/{total_paq} paquetes).",
            ficha,
        )
    else:
        subir_pedido_primero_ruta(tid_encontrado)
        if tid_encontrado in estado_global["entregas_ruta_tickets"]:
            ficha = construir_ficha_pedido(
                tid_encontrado,
                cliente_nom,
                codigo_cli,
                folio_num,
                dia_ent,
                mod_ent,
                cargados_actual,
                total_paq,
                total_paq,
            )
            return (
                "warn",
                f"PEDIDO: {cliente_nom} · Ubicado en #1 (ya entregado {total_paq}/{total_paq}).",
                ficha,
            )
        nuevo_entregado = min(total_paq, entregados_actual + 1)
        estado_global["paquetes_entregados_tickets"][
            tid_encontrado
        ] = nuevo_entregado
        if nuevo_entregado >= total_paq:
            estado_global["entregas_ruta_tickets"].add(tid_encontrado)
            disparar_sync()
            ficha = construir_ficha_pedido(
                tid_encontrado,
                cliente_nom,
                codigo_cli,
                folio_num,
                dia_ent,
                mod_ent,
                cargados_actual,
                total_paq,
                total_paq,
            )
            return (
                "ok",
                f"PEDIDO: {cliente_nom} · Ubicado en #1 y entregado ({total_paq}/{total_paq}).",
                ficha,
            )
        faltan = total_paq - nuevo_entregado
        disparar_sync()
        ficha = construir_ficha_pedido(
            tid_encontrado,
            cliente_nom,
            codigo_cli,
            folio_num,
            dia_ent,
            mod_ent,
            cargados_actual,
            nuevo_entregado,
            total_paq,
        )
        return (
            "ok",
            f"PEDIDO: {cliente_nom} · Ubicado en #1 · Paquete {nuevo_entregado}/{total_paq} (faltan {faltan}).",
            ficha,
        )


def renderizar_ficha_pedido_abierto(ficha, recibos):
    if not ficha:
        return
    tid_f = ficha.get("ticket_id", "")
    rec_f = next(
        (
            r
            for i, r in enumerate(recibos)
            if obtener_clave_unica_ticket(r, i) == tid_f
        ),
        None,
    )
    total_paq = int(
        estado_global["paquetes_tickets"].get(tid_f, ficha.get("total_paq", 1))
    )
    cargados_act = int(
        estado_global["paquetes_cargados_tickets"].get(
            tid_f, ficha.get("cargados", 0)
        )
    )
    entregados_act = int(
        estado_global["paquetes_entregados_tickets"].get(
            tid_f, ficha.get("entregados", 0)
        )
    )
    cod_f = ficha.get("codigo", "")
    cod_badge = (
        f'<span class="pro-pill-code">COD: {cod_f}</span>' if cod_f else ""
    )

    items_html_list = []
    if rec_f:
        for it in rec_f.get("line_items", []):
            q = it.get("quantity", 1)
            q_num = int(q) if float(q).is_integer() else q
            nom_full = obtener_nombre_item_completo(it).upper()
            items_html_list.append(
                f"<span style='background:rgba(255,255,255,0.08); border:1px solid rgba(255,255,255,0.12); color:#f8fafc; padding:3px 9px; border-radius:7px; font-size:11.5px; font-weight:800;'>{q_num}X {nom_full}</span>"
            )

    productos_bloque = (
        f"<div style='display:flex; flex-wrap:wrap; gap:6px; margin-top:10px; padding-top:10px; border-top:1px solid rgba(255,255,255,0.1);'>{''.join(items_html_list)}</div>"
        if items_html_list
        else ""
    )

    st.markdown(
        f'<div class="order-focus-card">'
        f'<div style="display:flex; justify-content:space-between; align-items:flex-start; gap:10px; flex-wrap:wrap;">'
        f'<div>'
        f'<div style="font-size:10px; font-weight:900; color:#38bdf8; letter-spacing:0.6px; text-transform:uppercase;">PEDIDO · TICKET #{ficha.get("folio", "S/N")}</div>'
        f'<div style="font-size:21px; font-weight:900; color:#ffffff; margin-top:2px; line-height:1.15;">{ficha.get("cliente", "")}</div>'
        f'</div>'
        f'<div style="display:flex; gap:6px; flex-wrap:wrap; align-items:center;">'
        f'{cod_badge}'
        f'<span class="pro-pill-dia">{ficha.get("dia", "")}</span>'
        f'<span class="pro-pill-paq">CARGADOS {cargados_act}/{total_paq}</span>'
        f'<span class="pro-pill-paq">ENTREGADOS {entregados_act}/{total_paq}</span>'
        f'</div>'
        f'</div>'
        f'{productos_bloque}'
        f'</div>',
        unsafe_allow_html=True,
    )

    if st.button(
        "CERRAR FICHA DE PEDIDO",
        key=f"btn_cerrar_ficha_{tid_f}",
        use_container_width=True,
    ):
        st.session_state.pedido_enfocado_escaner = None
        st.rerun()


def renderizar_lector_camara_html(
    modo_escaner="CARGAR_A_RUTA",
    ticket_id_objetivo="",
    altura_visor=390,
):
    modo_safe = json.dumps(modo_escaner)
    tid_safe = json.dumps(ticket_id_objetivo)
    st.components.v1.html(
        f"""
        <style>
            * {{ box-sizing: border-box; }}
            body {{ margin: 0; padding: 0; background: transparent; }}
            #kds-reader {{
                width: 100% !important;
                max-width: 100% !important;
                min-height: 230px;
                border-radius: 12px;
                overflow: hidden;
                background: #020617;
                position: relative;
                display: flex;
                align-items: center;
                justify-content: center;
            }}
            #kds-reader video {{
                width: 100% !important;
                height: auto !important;
                max-height: 250px !important;
                object-fit: cover !important;
                display: block !important;
                margin: 0 auto !important;
                border-radius: 12px !important;
            }}
            #kds-reader img {{
                display: none !important;
            }}
            #kds-qr-shaded-region {{
                border-color: rgba(2, 6, 23, 0.55) !important;
            }}
        </style>
        <div id="kds-cam-box" style="background:#0f172a; border:1px solid rgba(255,255,255,0.12); border-radius:14px; padding:12px; font-family:Inter, sans-serif; color:#f8fafc;">
            <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap; margin-bottom:8px;">
                <span style="font-size:12px; font-weight:900; color:#38bdf8; letter-spacing:0.5px;">CÁMARA ACTIVA · QR Y CÓDIGO DE BARRAS</span>
                <span id="kds-cam-status" style="font-size:11px; font-weight:800; color:#fde047;">Iniciando cámara...</span>
            </div>
            <div id="kds-reader"></div>
            <div style="display:flex; gap:8px; margin-top:10px; flex-wrap:wrap;">
                <input id="kds-manual-code" type="text" placeholder="O escribe código del cliente / ticket..." style="flex:1; min-width:165px; background:#1e293b; border:1px solid rgba(255,255,255,0.14); color:#ffffff; padding:9px 11px; border-radius:9px; font-size:13px; font-weight:800; text-transform:uppercase;">
                <button id="kds-manual-send" type="button" style="background:#0284c7; border:none; color:#ffffff; padding:9px 15px; border-radius:9px; font-size:12px; font-weight:900; cursor:pointer;">VALIDAR</button>
            </div>
        </div>
        <script src="https://unpkg.com/html5-qrcode@2.3.8/html5-qrcode.min.js"></script>
        <script>
        (function() {{
            const MODO = {modo_safe};
            const TICKET_ID = {tid_safe};
            const parentWin = window.parent;
            const statusEl = document.getElementById('kds-cam-status');
            let yaEnviado = false;
            let html5QrCode = null;

            function detenerCamaraSilencioso() {{
                try {{
                    if (html5QrCode) {{
                        html5QrCode.stop().catch(() => {{}});
                    }}
                }} catch (e) {{}}
            }}

            function enviarCodigo(codigoTexto) {{
                const limpio = String(codigoTexto || '').trim().toUpperCase();
                if (!limpio || yaEnviado) return;
                yaEnviado = true;
                statusEl.textContent = 'Leído: ' + limpio;
                statusEl.style.color = '#34d399';
                detenerCamaraSilencioso();
                try {{
                    const url = new parentWin.URL(parentWin.location.href);
                    url.searchParams.delete('kds_scan_close');
                    url.searchParams.set('kds_scan_event', JSON.stringify({{
                        code: limpio,
                        mode: MODO,
                        ticket_id: TICKET_ID,
                        ts: Date.now()
                    }}));
                    parentWin.location.replace(url.toString());
                }} catch (e) {{}}
            }}

            document.getElementById('kds-manual-send').addEventListener('click', () => {{
                enviarCodigo(document.getElementById('kds-manual-code').value);
            }});
            document.getElementById('kds-manual-code').addEventListener('keydown', (e) => {{
                if (e.key === 'Enter') enviarCodigo(e.target.value);
            }});
            window.addEventListener('beforeunload', detenerCamaraSilencioso);

            function iniciarCamara() {{
                if (typeof Html5Qrcode === 'undefined') {{
                    statusEl.textContent = 'Usa el campo manual o recarga.';
                    return;
                }}
                html5QrCode = new Html5Qrcode("kds-reader");
                const cfg = {{
                    fps: 12,
                    qrbox: function(viewfinderWidth, viewfinderHeight) {{
                        const minEdge = Math.min(viewfinderWidth, viewfinderHeight);
                        const boxW = Math.max(180, Math.floor(viewfinderWidth * 0.72));
                        const boxH = Math.max(130, Math.floor(minEdge * 0.62));
                        return {{ width: boxW, height: boxH }};
                    }}
                }};
                html5QrCode.start(
                    {{ facingMode: "environment" }},
                    cfg,
                    (decodedText) => {{ enviarCodigo(decodedText); }},
                    () => {{}}
                ).then(() => {{
                    statusEl.textContent = 'Apunta al código QR o de barras';
                    statusEl.style.color = '#38bdf8';
                }}).catch(() => {{
                    statusEl.textContent = 'Permite cámara o escribe el código abajo';
                    statusEl.style.color = '#fca5a5';
                }});
            }}

            setTimeout(iniciarCamara, 150);
        }})();
        </script>
        """,
        height=altura_visor,
    )


@st.dialog("ESCÁNER DE PEDIDO")
def mostrar_popup_camara_escaner(
    modo_escaner="CARGAR_A_RUTA",
    ticket_id_fijo="",
    titulo_ctx="",
):
    if titulo_ctx:
        st.markdown(
            f"<div style='font-size:13px; font-weight:900; color:#38bdf8; margin-bottom:6px; text-transform:uppercase;'>{titulo_ctx}</div>",
            unsafe_allow_html=True,
        )
    renderizar_lector_camara_html(
        modo_escaner=modo_escaner,
        ticket_id_objetivo=ticket_id_fijo,
        altura_visor=385,
    )
    if st.button(
        "CERRAR ESCÁNER",
        key="btn_cerrar_popup_camara_modal",
        use_container_width=True,
    ):
        cerrar_modal_escaner()
        st.rerun()


@st.dialog("PEDIDO")
def mostrar_popup_dueno_pedido_ruta(ficha, recibos):
    tid_p = ficha.get("ticket_id", "")
    rec_p = next(
        (
            r
            for i, r in enumerate(recibos)
            if obtener_clave_unica_ticket(r, i) == tid_p
        ),
        None,
    )
    total_paq = int(
        estado_global["paquetes_tickets"].get(tid_p, ficha.get("total_paq", 1))
    )
    cargados_act = int(
        estado_global["paquetes_cargados_tickets"].get(
            tid_p, ficha.get("cargados", 0)
        )
    )
    entregados_act = int(
        estado_global["paquetes_entregados_tickets"].get(
            tid_p, ficha.get("entregados", 0)
        )
    )
    ya_entregado = tid_p in estado_global["entregas_ruta_tickets"]
    ya_pagado = tid_p in estado_global["pagos_ruta_tickets"]
    restantes_ent = max(0, total_paq - entregados_act)

    monto_api = float(rec_p.get("total_money", 0) or 0.0) if rec_p else 0.0
    monto_man = float(
        estado_global["montos_manuales_tickets"].get(tid_p, 0.0) or 0.0
    )
    monto_tot = monto_api if monto_api > 0 else monto_man
    abonado_act = float(
        estado_global["abonos_ruta_tickets"].get(tid_p, 0.0) or 0.0
    )
    saldo_rest = max(0.0, monto_tot - abonado_act)

    nota_p = estado_global["notas_personalizadas_tickets"].get(tid_p) or (
        (rec_p.get("note") or rec_p.get("comment") or "").strip().upper()
        if rec_p
        else ""
    )

    monto_html = ""
    if monto_tot > 0:
        if ya_pagado:
            monto_html = f'<span class="pro-pill-pagado">PAGADO · ${monto_tot:,.2f}</span>'
        elif abonado_act > 0:
            monto_html = f'<span class="pro-pill-abono">RESTAN ${saldo_rest:,.2f} / ${monto_tot:,.2f}</span>'
        else:
            monto_html = (
                f'<span class="pro-pill-debe">COBRAR ${monto_tot:,.2f}</span>'
            )
    else:
        monto_html = (
            '<span class="pro-pill-pagado">✓ PAGADO</span>'
            if ya_pagado
            else '<span class="pro-pill-debe">DEBE</span>'
        )

    nota_html = (
        f"<div style='margin-top:8px; background:rgba(15,23,42,0.45); color:#fef08a; padding:5px 10px; border-radius:8px; font-size:11.5px; font-weight:900;'>NOTA: {nota_p}</div>"
        if nota_p
        else ""
    )

    cod_badge_pop = (
        f'<span class="pro-pill-code">COD: {ficha.get("codigo", "")}</span>'
        if ficha.get("codigo")
        else ""
    )

    st.markdown(
        f'<div style="background:linear-gradient(135deg,#0c4a6e 0%,#0369a1 100%); border:1px solid rgba(255,255,255,0.1); border-radius:14px; padding:14px 16px; margin-bottom:10px;">'
        f'<div style="font-size:10.5px; font-weight:900; color:#bae6fd; letter-spacing:0.6px; text-transform:uppercase;">PEDIDO · TICKET #{ficha.get("folio", "S/N")}</div>'
        f'<div style="font-size:24px; font-weight:900; color:#ffffff; margin:4px 0 8px 0; line-height:1.15;">{ficha.get("cliente", "")}</div>'
        f'<div style="display:flex; gap:6px; flex-wrap:wrap; align-items:center;">'
        f'{cod_badge_pop}'
        f'<span class="pro-pill-dia">{ficha.get("dia", "")}</span>'
        f'<span class="pro-pill-paq">CARGADOS {cargados_act}/{total_paq}</span>'
        f'<span class="pro-pill-paq">ENTREGADOS {entregados_act}/{total_paq}</span>'
        f'{monto_html}'
        f'</div>'
        f'{nota_html}'
        f'</div>',
        unsafe_allow_html=True,
    )

    if rec_p and rec_p.get("line_items"):
        st.markdown(
            "<div style='font-size:11px; font-weight:900; color:#94a3b8; letter-spacing:0.5px; margin-bottom:6px;'>ARTÍCULOS DEL PEDIDO:</div>",
            unsafe_allow_html=True,
        )
        for it in rec_p.get("line_items", []):
            q = it.get("quantity", 1)
            q_num = int(q) if float(q).is_integer() else q
            nom_full = obtener_nombre_item_completo(it).upper()
            st.markdown(
                f"<div style='background:#121827; border:1px solid rgba(255,255,255,0.08); border-radius:9px; padding:7px 11px; margin-bottom:5px; font-size:13px; font-weight:900; color:#f8fafc;'>"
                f"<span style='color:#38bdf8; font-family:JetBrains Mono, monospace;'>{q_num}X</span> {nom_full}"
                f"</div>",
                unsafe_allow_html=True,
            )

    st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)

    c_pop1, c_pop2 = st.columns(2)
    with c_pop1:
        if total_paq > 1 and not ya_entregado:
            if st.button(
                f"+1 PAQUETE ({entregados_act}/{total_paq})",
                key=f"pop_ent_uno_{tid_p}",
                type="primary",
                use_container_width=True,
            ):
                nuevo_e = min(total_paq, entregados_act + 1)
                estado_global["paquetes_entregados_tickets"][tid_p] = nuevo_e
                if nuevo_e >= total_paq:
                    estado_global["entregas_ruta_tickets"].add(tid_p)
                disparar_sync()
                st.toast(
                    f"Entregados {nuevo_e}/{total_paq} paquetes (faltan {max(0, total_paq - nuevo_e)})"
                )
                st.rerun()
        else:
            lbl_ent_pop = (
                "✓ ENTREGADO"
                if ya_entregado
                else "MARCAR ENTREGADO"
            )
            if st.button(
                lbl_ent_pop,
                key=f"pop_ent_todo_{tid_p}",
                type="primary" if not ya_entregado else "secondary",
                use_container_width=True,
            ):
                alternar_entrega_ruta(tid_p)
                st.rerun()

    with c_pop2:
        lbl_pag_pop = "✓ PAGADO" if ya_pagado else "MARCAR PAGADO"
        if st.button(
            lbl_pag_pop,
            key=f"pop_pag_{tid_p}",
            type="secondary" if ya_pagado else "primary",
            use_container_width=True,
        ):
            alternar_pago_ruta(tid_p)
            st.rerun()

    if total_paq > 1 and not ya_entregado and restantes_ent > 0:
        if st.button(
            f"ENTREGAR TODOS ({total_paq} PAQS)",
            key=f"pop_ent_full_multi_{tid_p}",
            use_container_width=True,
        ):
            estado_global["paquetes_entregados_tickets"][tid_p] = total_paq
            estado_global["entregas_ruta_tickets"].add(tid_p)
            disparar_sync()
            st.toast("Pedido entregado al 100%")
            st.rerun()


# 5. RENDERIZADO PRINCIPAL CON SINCRONIZACIÓN EN TIEMPO REAL CADA 2 SEGUNDOS
@st.fragment(run_every=2)
def renderizar_aplicacion():
    # 1) Sincronizar primero cualquier cambio hecho desde otro dispositivo en tiempo real
    sincronizar_desde_disco_si_externo()
    _ = estado_global["version_sync"]

    recibos = obtener_recibos_hoy()
    conteo_productos = {}
    infinitos_activos = set()
    urgentes_activos = estado_global["urgentes_activos"]
    ultima_hora_loyverse_utc = None

    ids_actuales = {
        obtener_clave_unica_ticket(r, i) for i, r in enumerate(recibos)
    }
    if estado_global["ids_recibos_conocidos"] is None:
        estado_global["ids_recibos_conocidos"] = ids_actuales
    else:
        nuevos_ids = ids_actuales - estado_global["ids_recibos_conocidos"]
        if nuevos_ids:
            estado_global["ids_recibos_conocidos"].update(nuevos_ids)
            estado_global["ultimo_ping_sonido_id"] += 1
            estado_global["descartar_celebracion_tickets"] = False
        else:
            estado_global["ids_recibos_conocidos"] = ids_actuales

    if estado_global.get("sonido_nuevo_ticket", True):
        ping_actual = estado_global.get("ultimo_ping_sonido_id", 0)
        if ping_actual > st.session_state.get(
            "ultimo_sonido_reproducido_local", 0
        ):
            st.session_state.ultimo_sonido_reproducido_local = ping_actual
            reproducir_alerta_nuevo_pedido()
            st.toast("Nuevo pedido recibido")

    ahora_epoch = time.time()
    primer_ts_por_producto = {}

    if recibos:
        for recibo in recibos:
            dt_recibo = parsear_fecha_recibo_utc(recibo)
            if not recibo.get("es_manual") and dt_recibo:
                if (
                    ultima_hora_loyverse_utc is None
                    or dt_recibo > ultima_hora_loyverse_utc
                ):
                    ultima_hora_loyverse_utc = dt_recibo

            ts_recibo_epoch = (
                dt_recibo.timestamp() if dt_recibo else ahora_epoch
            )

            for item in recibo.get("line_items", []):
                cantidad = item.get("quantity", 0)
                nombre_completo = obtener_nombre_item_completo(item)

                cant_num = (
                    int(cantidad) if float(cantidad).is_integer() else cantidad
                )
                conteo_productos[nombre_completo] = (
                    conteo_productos.get(nombre_completo, 0) + cant_num
                )
                if (
                    nombre_completo not in primer_ts_por_producto
                    or ts_recibo_epoch > primer_ts_por_producto[nombre_completo]
                ):
                    primer_ts_por_producto[nombre_completo] = ts_recibo_epoch

    for prod_manual, datos in estado_global[
        "productos_manuales_global"
    ].items():
        if isinstance(datos, dict):
            cant_manual = datos.get("cantidad", 1)
            es_infinito = datos.get("infinito", False)
            es_urgente = datos.get("urgente", False)
        else:
            cant_manual = datos
            es_infinito = False
            es_urgente = False

        if prod_manual not in estado_global["tiempos_creacion_manual"]:
            estado_global["tiempos_creacion_manual"][prod_manual] = ahora_epoch

        if es_infinito:
            conteo_productos[prod_manual] = 1
            infinitos_activos.add(prod_manual)
        else:
            conteo_productos[prod_manual] = (
                conteo_productos.get(prod_manual, 0) + cant_manual
            )

        if es_urgente:
            urgentes_activos.add(prod_manual)

    for prod, cant_actual in conteo_productos.items():
        cantidad_anterior = estado_global["cantidades_previas_productos"].get(
            prod, None
        )
        ts_ref = primer_ts_por_producto.get(prod, ahora_epoch)
        if cantidad_anterior is None:
            if prod not in estado_global["tiempos_creacion_manual"]:
                estado_global["tiempos_creacion_manual"][prod] = ts_ref
            estado_global["cantidades_previas_productos"][prod] = cant_actual
        elif cant_actual > cantidad_anterior:
            estado_global["tiempos_creacion_manual"][prod] = max(
                ts_ref, ahora_epoch
            )
            estado_global["cantidades_previas_productos"][prod] = cant_actual
        elif cant_actual < cantidad_anterior:
            estado_global["cantidades_previas_productos"][prod] = cant_actual

    if ultima_hora_loyverse_utc:
        hora_sync_loyverse = ultima_hora_loyverse_utc.astimezone(
            TZ_MEXICO
        ).strftime("%H:%M:%S")
    else:
        hora_sync_loyverse = "EN LÍNEA"

    candado_html = ""
    if estado_global.get("candado_corte_activo"):
        hora_corte_mx = (
            estado_global["hora_corte_utc"]
            .astimezone(TZ_MEXICO)
            .strftime("%d/%m %I:%M %p")
        )
        candado_html = f'<span class="candado-badge-inline"><svg width="9" height="9" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"></rect><path d="M7 11V7a5 5 0 0 1 10 0v4"></path></svg> DESDE {hora_corte_mx}</span>'

    for prod, cant_total in conteo_productos.items():
        if (
            prod in estado_global["completados"]
            and prod not in infinitos_activos
        ):
            cant_marcada = estado_global["cantidades_al_completar"].get(
                prod, cant_total
            )
            if cant_total > cant_marcada:
                estado_global["completados"].remove(prod)
                estado_global["cantidades_al_completar"].pop(prod, None)

    if "num_campos_colab" not in st.session_state:
        st.session_state.num_campos_colab = max(
            8, len(estado_global["colaboradores"])
        )

    ahora_mexico = datetime.now(TZ_MEXICO)
    hora_mexico_12h = ahora_mexico.strftime("%I:%M:%S %p")

    piezas_totales = sum(
        [1 if p in infinitos_activos else c for p, c in conteo_productos.items()]
    )
    piezas_pendientes = 0

    for prod, cant_total in conteo_productos.items():
        if prod in infinitos_activos:
            if prod not in estado_global["completados"]:
                piezas_pendientes += 1
        else:
            if prod in estado_global["completados"]:
                cant_marcada = estado_global["cantidades_al_completar"].get(
                    prod, cant_total
                )
                piezas_pendientes += max(0, cant_total - cant_marcada)
            else:
                cant_marcada = estado_global["cantidades_al_completar"].get(
                    prod, 0
                )
                piezas_pendientes += cant_total - cant_marcada

    # ENCABEZADO CON LOGO EN BASE64 GARANTIZADO Y BOTONES ANCHOS
    col_hdr_left, col_hdr_mid, col_hdr_right = st.columns([0.38, 0.16, 0.46])

    with col_hdr_left:
        st.markdown(
            f'<div class="header-logo-container"><div class="header-left-group"><img src="{LOGO_DATA_URI}" class="header-logo-img" alt="Mostacho"><div><h1 class="header-title">Tablero de Producción</h1><div class="sub-brand-line"><span>MOSTACHO BOTANAS</span><span class="sync-text-inline">| SYNC: {hora_sync_loyverse}</span>{candado_html}</div></div></div></div>',
            unsafe_allow_html=True,
        )

    with col_hdr_mid:
        st.markdown(
            f'<div class="ocultar-en-movil" style="display: flex; align-items: center; justify-content: center; height: 100%;"><div class="header-clock-large"><span>{hora_mexico_12h}</span></div></div>',
            unsafe_allow_html=True,
        )

    with col_hdr_right:
        c_nav1, c_nav2, c_nav3 = st.columns([0.35, 0.33, 0.32])
        with c_nav1:
            if st.button(
                "TABLERO",
                key="nav_main_tablero",
                use_container_width=True,
                type="primary"
                if st.session_state.vista_local == "TABLERO"
                else "secondary",
            ):
                cambiar_vista_principal("TABLERO")
                st.rerun()
        with c_nav2:
            if st.button(
                "TICKETS",
                key="nav_main_tickets",
                use_container_width=True,
                type="primary"
                if st.session_state.vista_local == "TICKETS"
                else "secondary",
            ):
                cambiar_vista_principal("TICKETS")
                st.rerun()
        with c_nav3:
            if st.button(
                "AJUSTES",
                key="nav_main_ajustes",
                use_container_width=True,
                type="primary"
                if st.session_state.vista_local == "AJUSTES"
                else "secondary",
            ):
                cambiar_vista_principal("AJUSTES")
                st.rerun()

    # NOTAS
    notas_filtradas = [
        txt for txt in estado_global["notas_tablero"] if txt.strip()
    ]
    if notas_filtradas:
        total_notas = len(notas_filtradas)
        indice_nota_actual = int(time.time() // 10) % total_notas
        texto_nota_actual = notas_filtradas[indice_nota_actual].upper()
        etiqueta_azul = f"NOTA {indice_nota_actual + 1} DE {total_notas}"

        st.markdown(
            f"""
            <div class="banner-notas-container">
                <div class="banner-notas-tag">{etiqueta_azul}</div>
                <div class="banner-nota-texto">{texto_nota_actual}</div>
            </div>
        """,
            unsafe_allow_html=True,
        )

    piezas_completadas = max(0, piezas_totales - piezas_pendientes)
    pct_progreso = (
        int((piezas_completadas / piezas_totales * 100))
        if piezas_totales > 0
        else 100
    )

    # MÉTRICAS
    st.markdown(
        f"""
        <div class="metrics-row">
            <div class="metric-inline">
                <span>Tickets:</span>
                <span class="val" style="color: #38bdf8;">{len(recibos)}</span>
            </div>
            <div class="metric-inline">
                <span>Pendientes:</span>
                <span class="val" style="color: {'#34c759' if piezas_pendientes == 0 else '#f87171'};">{piezas_pendientes}</span>
            </div>
            <div class="pct-avance">{pct_progreso}% COMPLETADO</div>
            <div class="progress-bar-bg">
                <div class="progress-bar-fill" style="width: {pct_progreso}%;"></div>
            </div>
        </div>
    """,
        unsafe_allow_html=True,
    )

    # SECCIÓN 1: TICKETS, RUTA Y PAGOS
    if st.session_state.vista_local == "TICKETS":
        st.markdown('<div id="ancla-tickets-top"></div>', unsafe_allow_html=True)

        pedidos_configurados = []
        for idx_p, rec_p in enumerate(recibos):
            tid_p = obtener_clave_unica_ticket(rec_p, idx_p)
            cust_api = rec_p.get("customer_name") or (
                rec_p.get("customer", {}).get("name")
                if isinstance(rec_p.get("customer"), dict)
                else ""
            )
            alias_custom = estado_global[
                "titulos_personalizados_tickets"
            ].get(tid_p, "")
            nombre_efectivo = (
                alias_custom if alias_custom else (cust_api or "").strip().upper()
            )
            cli_base_match = buscar_cliente_en_base(
                codigo=estado_global["codigos_clientes_tickets"].get(tid_p, ""),
                nombre=nombre_efectivo,
            )
            codigo_cli_efectivo = (
                estado_global["codigos_clientes_tickets"].get(tid_p, "")
                or (cli_base_match["codigo"] if cli_base_match else "")
            )
            dia_efectivo = estado_global["dias_entrega_tickets"].get(tid_p, "")
            tipo_raw_p = estado_global["tipos_entrega_tickets"].get(
                tid_p, "PEDIDO EN RUTA"
            )
            modalidad_efectiva = (
                "PASAR A RECOGER"
                if tipo_raw_p in ("ENTREGA LOCAL", "PASAR A RECOGER")
                else "PEDIDO EN RUTA"
            )

            if nombre_efectivo and dia_efectivo:
                rec_num_p = rec_p.get("receipt_number", "S/N")
                nota_p = (
                    estado_global["notas_personalizadas_tickets"].get(tid_p)
                    or (rec_p.get("note") or rec_p.get("comment") or "")
                    .strip()
                    .upper()
                )
                paquetes_p = int(
                    estado_global["paquetes_tickets"].get(tid_p, 1)
                )
                paq_cargados_p = min(
                    paquetes_p,
                    int(
                        estado_global["paquetes_cargados_tickets"].get(
                            tid_p, 0
                        )
                    ),
                )
                entregado_flag = tid_p in estado_global["entregas_ruta_tickets"]
                paq_entregados_p = (
                    paquetes_p
                    if entregado_flag
                    else min(
                        paquetes_p,
                        int(
                            estado_global["paquetes_entregados_tickets"].get(
                                tid_p, 0
                            )
                        ),
                    )
                )
                monto_api_p = float(rec_p.get("total_money", 0) or 0.0)
                monto_manual_p = float(
                    estado_global["montos_manuales_tickets"].get(tid_p, 0.0)
                    or 0.0
                )
                monto_total_p = (
                    monto_api_p if monto_api_p > 0 else monto_manual_p
                )
                abonado_p = float(
                    estado_global["abonos_ruta_tickets"].get(tid_p, 0.0) or 0.0
                )
                pagado_flag = tid_p in estado_global["pagos_ruta_tickets"]
                if pagado_flag and monto_total_p > 0 and abonado_p < monto_total_p:
                    abonado_efectivo = monto_total_p
                else:
                    abonado_efectivo = abonado_p
                saldo_restante_p = max(0.0, monto_total_p - abonado_efectivo)

                pedidos_configurados.append({
                    "idx_original": idx_p,
                    "ticket_id": tid_p,
                    "folio": rec_num_p,
                    "cliente": nombre_efectivo,
                    "codigo_cliente": codigo_cli_efectivo,
                    "dia": dia_efectivo,
                    "modalidad": modalidad_efectiva,
                    "paquetes": paquetes_p,
                    "paquetes_cargados": paq_cargados_p,
                    "paquetes_entregados": paq_entregados_p,
                    "monto": monto_total_p,
                    "abonado": abonado_efectivo,
                    "saldo_restante": saldo_restante_p,
                    "nota": nota_p,
                    "entregado": entregado_flag,
                    "pagado": pagado_flag,
                })

        sincronizar_adeudos_blindados(pedidos_configurados)

        ids_pedidos_activos_set = {p["ticket_id"] for p in pedidos_configurados}
        adeudos_guardados_dict = estado_global.get("adeudos_permanentes", {})
        pendientes_cobro_combinados = [
            p for p in pedidos_configurados if not p["pagado"]
        ]
        for tid_hist, reg_hist in adeudos_guardados_dict.items():
            if tid_hist not in ids_pedidos_activos_set and not reg_hist.get(
                "pagado", False
            ):
                monto_h = float(
                    estado_global["montos_manuales_tickets"].get(
                        tid_hist, reg_hist.get("monto", 0.0)
                    )
                    or 0.0
                )
                abonado_h = float(
                    estado_global["abonos_ruta_tickets"].get(
                        tid_hist, reg_hist.get("abonado", 0.0)
                    )
                    or 0.0
                )
                saldo_h = max(0.0, monto_h - abonado_h)
                pendientes_cobro_combinados.append({
                    "idx_original": 999999,
                    "ticket_id": tid_hist,
                    "folio": reg_hist.get("folio", "S/N"),
                    "cliente": reg_hist.get("cliente", "CLIENTE"),
                    "codigo_cliente": reg_hist.get("codigo_cliente", ""),
                    "dia": reg_hist.get("dia", ""),
                    "modalidad": reg_hist.get("modalidad", "PEDIDO EN RUTA"),
                    "paquetes": int(reg_hist.get("paquetes", 1)),
                    "paquetes_cargados": int(reg_hist.get("paquetes", 1)),
                    "paquetes_entregados": int(reg_hist.get("paquetes", 1)),
                    "monto": monto_h,
                    "abonado": abonado_h,
                    "saldo_restante": saldo_h,
                    "nota": reg_hist.get("nota", ""),
                    "entregado": bool(reg_hist.get("entregado", True)),
                    "pagado": False,
                    "es_historico": True,
                    "fecha_registro": reg_hist.get("fecha_registro", ""),
                })

        if "kds_scan_close" in st.query_params:
            del st.query_params["kds_scan_close"]
            cerrar_modal_escaner()
            st.rerun()

        if "kds_scan_event" in st.query_params:
            try:
                scan_data = json.loads(st.query_params["kds_scan_event"])
                cod_scan = scan_data.get("code", "")
                mode_scan = scan_data.get("mode", "ENTREGAR")
                tid_scan = scan_data.get("ticket_id", "")
                tipo_res, msg_res, ficha_res = procesar_escaneo_paquete(
                    cod_scan,
                    mode_scan,
                    pedidos_configurados,
                    recibos_todos=recibos,
                    ticket_id_objetivo=tid_scan,
                )
                if ficha_res:
                    st.session_state.pedido_enfocado_escaner = ficha_res
                if mode_scan == "CARGAR_A_RUTA":
                    st.session_state["ultimo_msg_escaner_ticket"] = (
                        tipo_res,
                        msg_res,
                    )
                else:
                    st.session_state["ultimo_msg_escaner"] = (
                        tipo_res,
                        msg_res,
                    )
                if tipo_res in ("ok", "warn"):
                    reproducir_alerta_nuevo_pedido()
            except Exception as e:
                st.toast(f"Error al procesar lectura: {e}")
            finally:
                del st.query_params["kds_scan_event"]
                cerrar_modal_escaner()
                st.rerun()

        if st.session_state.get("scanner_modal_open_pending", False):
            st.session_state.scanner_modal_open_pending = False
            scan_cfg_modal = st.session_state.get("scanner_modal_config")
            st.session_state.scanner_modal_config = None
            if scan_cfg_modal:
                mostrar_popup_camara_escaner(
                    scan_cfg_modal.get("mode", "CARGAR_A_RUTA"),
                    ticket_id_fijo=scan_cfg_modal.get("ticket_id", ""),
                    titulo_ctx=scan_cfg_modal.get("titulo", ""),
                )

        total_pagos_pend_badge = len(pendientes_cobro_combinados)
        subtab_activa = st.session_state.get("subtab_tickets_local", "GESTION")

        c_sub1, c_sub2, c_sub3 = st.columns(3)
        with c_sub1:
            if st.button(
                "TICKETS",
                key="subtab_btn_gestion",
                use_container_width=True,
                type="primary" if subtab_activa == "GESTION" else "secondary",
            ):
                cambiar_subtab_tickets("GESTION")
                st.rerun()
        with c_sub2:
            if st.button(
                "EN RUTA",
                key="subtab_btn_ruta",
                use_container_width=True,
                type="primary" if subtab_activa == "RUTA" else "secondary",
            ):
                cambiar_subtab_tickets("RUTA")
                st.rerun()
        with c_sub3:
            lbl_pagos_tab = (
                f"PAGOS ({total_pagos_pend_badge})"
                if total_pagos_pend_badge > 0
                else "PAGOS"
            )
            if st.button(
                lbl_pagos_tab,
                key="subtab_btn_pagos",
                use_container_width=True,
                type="primary" if subtab_activa == "PAGOS" else "secondary",
            ):
                cambiar_subtab_tickets("PAGOS")
                st.rerun()

        st.markdown("<div style='height:6px;'></div>", unsafe_allow_html=True)

        # SUBPESTAÑA 1A: GESTIÓN DE TICKETS
        if subtab_activa == "GESTION":
            col_gt_hdr, col_gt_scan = st.columns([0.62, 0.38])
            with col_gt_hdr:
                st.markdown("### TICKETS")
            with col_gt_scan:
                st.markdown(
                    '<div class="btn-escaner-azul-anchor"></div>',
                    unsafe_allow_html=True,
                )
                if st.button(
                    "ESCÁNER",
                    key="btn_escaner_global_tickets",
                    use_container_width=True,
                ):
                    abrir_modal_escaner(
                        "CARGAR_A_RUTA",
                        ticket_id="",
                        titulo="SUBIR A RUTA",
                    )
                    st.rerun()

            if st.session_state.get("ultimo_msg_escaner_ticket"):
                t_msg_t, txt_msg_t = st.session_state["ultimo_msg_escaner_ticket"]
                if t_msg_t == "ok":
                    st.success(txt_msg_t)
                elif t_msg_t == "warn":
                    st.warning(txt_msg_t)
                else:
                    st.error(txt_msg_t)

            ficha_activa_gt = st.session_state.get("pedido_enfocado_escaner")
            if ficha_activa_gt:
                renderizar_ficha_pedido_abierto(ficha_activa_gt, recibos)

            if recibos:
                total_tickets_con_items = 0
                total_tickets_pendientes_global = 0
                for idx_r_chk, rec_chk in enumerate(recibos):
                    t_id_chk = obtener_clave_unica_ticket(rec_chk, idx_r_chk)
                    items_chk = rec_chk.get("line_items", [])
                    if items_chk:
                        total_tickets_con_items += 1
                        listo_chk = True
                        for idx_i_chk, it_chk in enumerate(items_chk):
                            nom_full_chk = obtener_nombre_item_completo(it_chk)
                            uid_chk = f"{t_id_chk}_{idx_i_chk}_{nom_full_chk}"
                            if (
                                uid_chk
                                not in estado_global[
                                    "tickets_completados_items"
                                ]
                            ):
                                listo_chk = False
                                break
                        if not listo_chk:
                            total_tickets_pendientes_global += 1

                if total_tickets_pendientes_global > 0 and estado_global.get(
                    "descartar_celebracion_tickets", False
                ):
                    estado_global["descartar_celebracion_tickets"] = False

                todos_tickets_terminados = (
                    total_tickets_con_items > 0
                    and total_tickets_pendientes_global == 0
                )

                if todos_tickets_terminados and not estado_global.get(
                    "descartar_celebracion_tickets", False
                ):
                    st.markdown(
                        """
                        <div class="celebracion-tickets-melissa">
                            <div style="width: 58px; height: 58px; border-radius: 16px; background: rgba(52, 211, 153, 0.16); display: flex; align-items: center; justify-content: center; margin-bottom: 12px;">
                                <svg width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="#34d399" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                                    <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"></path>
                                    <polyline points="22 4 12 14.01 9 11.01"></polyline>
                                </svg>
                            </div>
                            <h2 style="color: #34d399; font-weight: 900; font-size: 22px; letter-spacing: 0.6px; text-transform: uppercase; margin: 0 0 8px 0;">¡MUCHAS FELICIDADES, MELISSA!</h2>
                            <p style="color: #f1f5f9; font-weight: 800; font-size: 15px; line-height: 1.45; max-width: 540px; margin: 0 0 8px 0;">
                                Los pedidos de hoy han quedado completados al 100%.
                            </p>
                            <p style="color: #94a3b8; font-weight: 700; font-size: 12.5px; line-height: 1.4; max-width: 500px; margin: 0;">
                                Gracias por tu dedicación, orden y gran trabajo para sacar cada pedido a tiempo. ¡Excelente jornada!
                            </p>
                        </div>
                    """,
                        unsafe_allow_html=True,
                    )

                    if st.button(
                        "VER TICKETS",
                        use_container_width=True,
                        type="primary",
                        key="btn_cerrar_celebracion_melissa",
                    ):
                        estado_global["descartar_celebracion_tickets"] = True
                        disparar_sync()
                        st.rerun()

                else:
                    dias_activos = estado_global.get(
                        "dias_entrega_activos",
                        ["MIÉRCOLES", "JUEVES", "VIERNES"],
                    )
                    dias_asignados = estado_global["dias_entrega_tickets"]

                    badges_conteo_dias = []
                    for d_act in dias_activos:
                        total_d = sum(
                            1 for d in dias_asignados.values() if d == d_act
                        )
                        bg_d, _ = ESTILOS_DIAS.get(
                            d_act, ("#0284c7", "#38bdf8")
                        )
                        badges_conteo_dias.append(
                            f'<span style="background: {bg_d}; color: #ffffff; padding: 3px 9px; border-radius: 6px; font-size: 10.5px; font-weight: 900;">{d_act}: {total_d}</span>'
                        )

                    st.markdown(
                        f'<div style="background: #121827; border: 1px solid rgba(255,255,255,0.08); border-radius: 12px; padding: 8px 12px; margin-bottom: 10px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px;"><span style="font-size: 11px; font-weight: 900; color: #ffffff; letter-spacing: 0.5px;">ENTREGAS:</span><div style="display: flex; gap: 6px; flex-wrap: wrap;">{"".join(badges_conteo_dias)}</div></div>',
                        unsafe_allow_html=True,
                    )

                    col_filt1, col_filt2 = st.columns(2)
                    with col_filt1:
                        opciones_filtro = (
                            ["TODOS LOS DÍAS"] + dias_activos + ["SIN ASIGNAR"]
                        )
                        filtro_dia_vista = st.selectbox(
                            "Día de entrega:",
                            options=opciones_filtro,
                            key="filtro_vista_dias_tickets",
                        )
                    with col_filt2:
                        opciones_filtro_mod = [
                            "TODAS LAS MODALIDADES",
                            "PEDIDO EN RUTA",
                            "PASAR A RECOGER",
                        ]
                        filtro_mod_vista = st.selectbox(
                            "Modalidad:",
                            options=opciones_filtro_mod,
                            key="filtro_vista_modalidad_tickets",
                        )

                    tickets_pendientes_lista = []
                    tickets_completados_lista = []
                    resumen_ruta_lineas = []

                    for idx_recibo, recibo in enumerate(recibos):
                        ticket_id = obtener_clave_unica_ticket(
                            recibo, idx_recibo
                        )
                        dia_ticket_actual = estado_global[
                            "dias_entrega_tickets"
                        ].get(ticket_id, "SIN ASIGNAR")

                        tipo_raw = estado_global[
                            "tipos_entrega_tickets"
                        ].get(ticket_id, "PEDIDO EN RUTA")
                        modalidad_actual = (
                            "PASAR A RECOGER"
                            if tipo_raw in ("ENTREGA LOCAL", "PASAR A RECOGER")
                            else "PEDIDO EN RUTA"
                        )

                        if modalidad_actual == "PEDIDO EN RUTA" and (
                            filtro_dia_vista == "TODOS LOS DÍAS"
                            or dia_ticket_actual == filtro_dia_vista
                        ):
                            rec_num_r = recibo.get("receipt_number", "S/N")
                            cust_r = recibo.get("customer_name") or (
                                recibo.get("customer", {}).get("name")
                                if isinstance(recibo.get("customer"), dict)
                                else ""
                            )
                            tit_r = estado_global[
                                "titulos_personalizados_tickets"
                            ].get(ticket_id) or (
                                cust_r.upper()
                                if cust_r
                                else f"TICKET #{rec_num_r}"
                            )
                            cod_r = estado_global[
                                "codigos_clientes_tickets"
                            ].get(ticket_id, "")
                            cod_tag_r = f"[{cod_r}] " if cod_r else ""
                            nota_r = (
                                estado_global[
                                    "notas_personalizadas_tickets"
                                ].get(ticket_id)
                                or (
                                    recibo.get("note")
                                    or recibo.get("comment")
                                    or ""
                                )
                                .strip()
                                .upper()
                            )
                            items_r = recibo.get("line_items", [])
                            pzas_r = sum(
                                int(it.get("quantity", 0))
                                if float(it.get("quantity", 0)).is_integer()
                                else it.get("quantity", 0)
                                for it in items_r
                            )
                            paq_r = int(
                                estado_global["paquetes_tickets"].get(
                                    ticket_id, 1
                                )
                            )
                            etiqueta_paq_r = (
                                "1 paquete"
                                if paq_r == 1
                                else f"{paq_r} paquetes"
                            )
                            dia_tag_r = (
                                f"[{dia_ticket_actual}] "
                                if dia_ticket_actual != "SIN ASIGNAR"
                                else ""
                            )
                            nota_tag_r = f" ({nota_r})" if nota_r else ""
                            resumen_ruta_lineas.append(
                                f"{len(resumen_ruta_lineas) + 1}. {dia_tag_r}{cod_tag_r}{tit_r} · {pzas_r} pzas · {etiqueta_paq_r}{nota_tag_r}"
                            )

                        if (
                            filtro_dia_vista != "TODOS LOS DÍAS"
                            and dia_ticket_actual != filtro_dia_vista
                        ):
                            continue
                        if (
                            filtro_mod_vista != "TODAS LAS MODALIDADES"
                            and modalidad_actual != filtro_mod_vista
                        ):
                            continue

                        line_items = recibo.get("line_items", [])

                        todos_listos = True
                        if line_items:
                            for idx_item, item in enumerate(line_items):
                                nom_full_item = obtener_nombre_item_completo(
                                    item
                                )
                                item_key_uid = (
                                    f"{ticket_id}_{idx_item}_{nom_full_item}"
                                )
                                if (
                                    item_key_uid
                                    not in estado_global[
                                        "tickets_completados_items"
                                    ]
                                ):
                                    todos_listos = False
                                    break
                        else:
                            todos_listos = False

                        if todos_listos and len(line_items) > 0:
                            tickets_completados_lista.append(
                                (recibo, ticket_id)
                            )
                        else:
                            tickets_pendientes_lista.append(
                                (recibo, ticket_id)
                            )

                    tickets_fijados_set = estado_global.get(
                        "tickets_fijados", set()
                    )
                    tid_foco_gt = (
                        ficha_activa_gt.get("ticket_id", "")
                        if ficha_activa_gt
                        else ""
                    )

                    tickets_pendientes_lista.sort(
                        key=lambda pair: (
                            0 if pair[1] == tid_foco_gt else 1,
                            0 if pair[1] in tickets_fijados_set else 1,
                        )
                    )
                    tickets_completados_lista.sort(
                        key=lambda pair: (
                            0 if pair[1] == tid_foco_gt else 1,
                            0 if pair[1] in tickets_fijados_set else 1,
                        )
                    )

                    with st.expander(
                        f"LISTA DE REPARTO ({len(resumen_ruta_lineas)})"
                    ):
                        if resumen_ruta_lineas:
                            encabezado_ruta = f"RUTA ({filtro_dia_vista}) - {len(resumen_ruta_lineas)} PEDIDOS:\n"
                            texto_copiar_ruta = encabezado_ruta + "\n".join(
                                resumen_ruta_lineas
                            )
                            st.code(texto_copiar_ruta, language=None)
                        else:
                            st.caption("Sin pedidos en ruta para este día.")

                    st.markdown(
                        "<div style='margin-bottom: 8px;'></div>",
                        unsafe_allow_html=True,
                    )

                    def renderizar_bloque_ticket(
                        recibo, ticket_id, completado=False
                    ):
                        receipt_number = recibo.get("receipt_number", "S/N")
                        created_at_str = recibo.get(
                            "receipt_date"
                        ) or recibo.get("created_at", "")
                        es_ticket_manual = bool(recibo.get("es_manual", False))
                        es_fijado = ticket_id in estado_global.get(
                            "tickets_fijados", set()
                        )
                        es_enfocado_scan = (
                            bool(tid_foco_gt) and ticket_id == tid_foco_gt
                        )
                        num_paquetes = int(
                            estado_global["paquetes_tickets"].get(ticket_id, 1)
                        )
                        num_paquetes_cargados = min(
                            num_paquetes,
                            int(
                                estado_global["paquetes_cargados_tickets"].get(
                                    ticket_id, 0
                                )
                            ),
                        )

                        customer_name = None
                        if recibo.get("customer_name"):
                            customer_name = recibo.get("customer_name")
                        elif recibo.get("customer") and isinstance(
                            recibo.get("customer"), dict
                        ):
                            customer_name = recibo.get("customer").get("name")

                        note_recibo_api = (
                            recibo.get("note") or recibo.get("comment") or ""
                        )
                        nota_cliente_custom = estado_global[
                            "notas_personalizadas_tickets"
                        ].get(ticket_id, "")

                        notas_combinadas = []
                        if nota_cliente_custom:
                            notas_combinadas.append(nota_cliente_custom)
                        if (
                            note_recibo_api
                            and note_recibo_api.strip().upper()
                            != nota_cliente_custom
                        ):
                            notas_combinadas.append(
                                note_recibo_api.strip().upper()
                            )
                        texto_nota_banner = " · ".join(notas_combinadas)

                        nota_banner_html = ""
                        if texto_nota_banner:
                            nota_banner_html = f'<div style="margin-top: 7px; display: inline-flex; align-items: center; gap: 6px; background: rgba(15, 23, 42, 0.25); color: #fef08a; padding: 3px 10px; border-radius: 8px; font-size: 11px; font-weight: 900; letter-spacing: 0.4px; text-transform: uppercase;"><svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline><line x1="16" y1="13" x2="8" y2="13"></line><line x1="16" y1="17" x2="8" y2="17"></line></svg><span>{texto_nota_banner}</span></div>'

                        titulo_custom = estado_global[
                            "titulos_personalizados_tickets"
                        ].get(ticket_id)
                        titulo_principal = (
                            titulo_custom
                            if titulo_custom
                            else (
                                customer_name.upper()
                                if customer_name
                                else f"TICKET {receipt_number}"
                            )
                        )
                        cli_match_hdr = buscar_cliente_en_base(
                            codigo=estado_global[
                                "codigos_clientes_tickets"
                            ].get(ticket_id, ""),
                            nombre=titulo_principal,
                        )
                        codigo_cli_hdr = (
                            estado_global["codigos_clientes_tickets"].get(
                                ticket_id, ""
                            )
                            or (
                                cli_match_hdr["codigo"]
                                if cli_match_hdr
                                else ""
                            )
                        )

                        etiqueta_origen = (
                            " · MANUAL" if es_ticket_manual else ""
                        )
                        sub_detalle = f"TICKET #{receipt_number} {f'· {customer_name.upper()}' if customer_name else '· VENTA GENERAL'}{etiqueta_origen}"

                        dia_asignado = estado_global[
                            "dias_entrega_tickets"
                        ].get(ticket_id)
                        badge_codigo_html = (
                            f'<span style="background: rgba(15, 23, 42, 0.35); color: #fef08a; padding: 3px 8px; border-radius: 999px; font-size: 10px; font-weight: 900; font-family: JetBrains Mono, monospace;">COD: {codigo_cli_hdr}</span>'
                            if codigo_cli_hdr
                            else ""
                        )
                        badge_manual_html = (
                            '<span style="background: rgba(255,255,255,0.2); color: #ffffff; padding: 3px 8px; border-radius: 999px; font-size: 10px; font-weight: 900;">MANUAL</span>'
                            if es_ticket_manual
                            else ""
                        )
                        badge_fijado_html = (
                            '<span style="background: #fbbf24; color: #0f172a; padding: 3px 8px; border-radius: 999px; font-size: 10px; font-weight: 900; letter-spacing: 0.4px;">FIJADO</span>'
                            if es_fijado
                            else ""
                        )
                        texto_badge_paq = (
                            f"EN CAMIONETA {num_paquetes_cargados}/{num_paquetes}"
                            if num_paquetes_cargados > 0
                            else (
                                "1 PAQUETE"
                                if num_paquetes == 1
                                else f"{num_paquetes} PAQUETES"
                            )
                        )
                        badge_paquetes_html = f'<span style="background: rgba(15, 23, 42, 0.32); color: #ffffff; padding: 3px 9px; border-radius: 999px; font-size: 10px; font-weight: 900; letter-spacing: 0.4px;">{texto_badge_paq}</span>'

                        tipo_entrega_raw = estado_global[
                            "tipos_entrega_tickets"
                        ].get(ticket_id, "PEDIDO EN RUTA")
                        if tipo_entrega_raw in (
                            "ENTREGA LOCAL",
                            "PASAR A RECOGER",
                        ):
                            tipo_entrega = "PASAR A RECOGER"
                            icono_svg_pedido = '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"></path><polyline points="9 22 9 12 15 12 15 22"></polyline></svg>'
                            badge_modalidad_html = '<span style="background: rgba(255, 255, 255, 0.18); color: #ffffff; padding: 3px 9px; border-radius: 999px; font-size: 10px; font-weight: 900;">PASAR A RECOGER</span>'
                        else:
                            tipo_entrega = "PEDIDO EN RUTA"
                            icono_svg_pedido = '<svg width="23" height="23" viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><rect x="1" y="3" width="15" height="13" rx="1"></rect><polygon points="16 8 20 8 23 11 23 16 16 16 16 8"></polygon><circle cx="5.5" cy="18.5" r="2.5"></circle><circle cx="18.5" cy="18.5" r="2.5"></circle></svg>'
                            badge_modalidad_html = '<span style="background: rgba(255, 255, 255, 0.18); color: #ffffff; padding: 3px 9px; border-radius: 999px; font-size: 10px; font-weight: 900;">PEDIDO EN RUTA</span>'

                        try:
                            dt_ticket = datetime.fromisoformat(
                                created_at_str.replace("Z", "+00:00")
                            )
                            hora_ticket = dt_ticket.astimezone(
                                TZ_MEXICO
                            ).strftime("%I:%M %p")
                        except Exception:
                            hora_ticket = "---"

                        line_items = recibo.get("line_items", [])
                        total_items_ticket = len(line_items)
                        listos_items_ticket = 0
                        for idx_c, it_c in enumerate(line_items):
                            nom_full_c = obtener_nombre_item_completo(it_c)
                            if (
                                f"{ticket_id}_{idx_c}_{nom_full_c}"
                                in estado_global["tickets_completados_items"]
                            ):
                                listos_items_ticket += 1

                        badge_progreso_html = f'<span style="background: #ffffff; color: {"#047857" if completado else "#0077ed"}; padding: 3px 10px; border-radius: 999px; font-size: 10.5px; font-weight: 900; letter-spacing: 0.4px;">{listos_items_ticket} / {total_items_ticket} LISTOS</span>'
                        clase_hdr_proto = (
                            "ticket-proto-header-completed"
                            if completado
                            else "ticket-proto-header-blue"
                        )

                        dias_capsula_chips = []
                        for d_cap in dias_activos:
                            etiqueta_cap = ABREV_DIAS.get(d_cap, d_cap[:3])
                            if d_cap == dia_asignado:
                                bg_d_chip, _ = ESTILOS_DIAS.get(
                                    d_cap, ("#0077ed", "#60a5fa")
                                )
                                dias_capsula_chips.append(
                                    f'<span class="dia-chip-activo" style="background: {bg_d_chip};">{etiqueta_cap}</span>'
                                )
                            else:
                                dias_capsula_chips.append(
                                    f'<span class="dia-chip-base">{etiqueta_cap}</span>'
                                )

                        if not dia_asignado:
                            dias_capsula_chips.append(
                                '<span class="dia-chip-activo" style="background: #475569;">SIN DÍA</span>'
                            )
                        else:
                            dias_capsula_chips.append(
                                '<span class="dia-chip-base">SIN DÍA</span>'
                            )

                        capsula_html = f'<div class="ticket-capsula-dias-pill">{"".join(dias_capsula_chips)}</div>'

                        clase_pinned_anchor = (
                            " ticket-card-pinned-anchor" if es_fijado else ""
                        )
                        clase_focused_anchor = (
                            " ticket-card-focused-anchor"
                            if es_enfocado_scan
                            else ""
                        )
                        tarjeta_cliente_html = (
                            f'<div class="ticket-card-full-anchor{clase_pinned_anchor}{clase_focused_anchor}" style="display:none;"></div>'
                            f'<div class="ticket-proto-wrapper">'
                            f'<div class="{clase_hdr_proto}">'
                            f'<div style="display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; flex-wrap: wrap;">'
                            f'<div style="display: flex; align-items: center; gap: 12px;">'
                            f'<div style="width: 44px; height: 44px; border-radius: 14px; background: rgba(255, 255, 255, 0.18); display: flex; align-items: center; justify-content: center; flex-shrink: 0;">{icono_svg_pedido}</div>'
                            f"<div>"
                            f'<div style="font-weight: 900; color: #ffffff; font-size: 18px; letter-spacing: 0.4px; line-height: 1.15; text-transform: uppercase;">{titulo_principal}</div>'
                            f'<div style="font-weight: 700; color: rgba(255, 255, 255, 0.88); font-size: 11px; margin-top: 3px;">{sub_detalle} · {hora_ticket}</div>'
                            f"{nota_banner_html}"
                            f"</div>"
                            f"</div>"
                            f'<div style="display: flex; align-items: center; gap: 6px; flex-wrap: wrap;">'
                            f"{badge_fijado_html}{badge_codigo_html}{badge_manual_html}{badge_paquetes_html}{badge_progreso_html}{badge_modalidad_html}"
                            f"</div>"
                            f"</div>"
                            f"</div>"
                            f"{capsula_html}"
                            f"</div>"
                        )

                        with st.container(border=True):
                            st.markdown(
                                tarjeta_cliente_html, unsafe_allow_html=True
                            )

                            col_act1, col_act2, col_act3, col_act4 = st.columns(
                                [0.22, 0.25, 0.25, 0.28]
                            )
                            with col_act1:
                                pin_cls = f"pin-btn-{ticket_id}"
                                bg_pin = "#f59e0b" if es_fijado else "#f1f5f9"
                                txt_pin = "#ffffff" if es_fijado else "#0f172a"
                                st.markdown(
                                    f"<style>"
                                    f"div.element-container:has(.{pin_cls}) + div.element-container button {{ background-color: {bg_pin} !important; background: {bg_pin} !important; color: {txt_pin} !important; border: none !important; height: 38px !important; min-height: 38px !important; border-radius: 12px !important; }}"
                                    f"div.element-container:has(.{pin_cls}) + div.element-container button p {{ color: {txt_pin} !important; font-size: 11px !important; }}"
                                    f"</style>"
                                    f'<div class="pin-btn-anchor {pin_cls}" data-kds-offline-action="toggle_pin_ticket" data-kds-offline-target="{ticket_id}"></div>',
                                    unsafe_allow_html=True,
                                )
                                lbl_pin = "FIJADO" if es_fijado else "FIJAR"
                                if st.button(
                                    lbl_pin,
                                    key=f"btn_pin_{ticket_id}",
                                    use_container_width=True,
                                ):
                                    alternar_fijar_ticket(ticket_id)
                                    st.rerun()

                            with col_act2:
                                paq_cls = f"paq-btn-{ticket_id}"
                                bg_paq = (
                                    "#0077ed" if num_paquetes > 1 else "#e0f2fe"
                                )
                                txt_paq = (
                                    "#ffffff" if num_paquetes > 1 else "#0369a1"
                                )
                                st.markdown(
                                    f"<style>"
                                    f"div.element-container:has(.{paq_cls}) + div.element-container button {{ background-color: {bg_paq} !important; background: {bg_paq} !important; color: {txt_paq} !important; border: none !important; height: 38px !important; min-height: 38px !important; border-radius: 12px !important; }}"
                                    f"div.element-container:has(.{paq_cls}) + div.element-container button p {{ color: {txt_paq} !important; font-size: 11px !important; }}"
                                    f"</style>"
                                    f'<div class="paq-btn-anchor {paq_cls}" data-kds-offline-action="cycle_paquetes_ticket" data-kds-offline-target="{ticket_id}"></div>',
                                    unsafe_allow_html=True,
                                )
                                lbl_paq = (
                                    "1 PAQ."
                                    if num_paquetes == 1
                                    else f"{num_paquetes} PAQS."
                                )
                                if st.button(
                                    lbl_paq,
                                    key=f"btn_paq_{ticket_id}",
                                    use_container_width=True,
                                ):
                                    ciclar_paquetes_ticket(ticket_id)
                                    st.rerun()

                            with col_act3:
                                scan_cls = f"scan-btn-{ticket_id}"
                                st.markdown(
                                    f"<style>"
                                    f"div.element-container:has(.{scan_cls}) + div.element-container button {{ background-color: #0284c7 !important; background: #0284c7 !important; color: #ffffff !important; border: none !important; height: 38px !important; min-height: 38px !important; border-radius: 12px !important; }}"
                                    f"div.element-container:has(.{scan_cls}) + div.element-container button p {{ color: #ffffff !important; font-size: 11px !important; }}"
                                    f"</style>"
                                    f'<div class="scan-btn-anchor {scan_cls}"></div>',
                                    unsafe_allow_html=True,
                                )
                                if st.button(
                                    "ESCÁNER",
                                    key=f"btn_scan_ticket_{ticket_id}",
                                    use_container_width=True,
                                ):
                                    abrir_modal_escaner(
                                        "CARGAR_A_RUTA",
                                        ticket_id=ticket_id,
                                        titulo=titulo_principal,
                                    )
                                    st.rerun()

                            with col_act4:
                                opciones_dias = ["SIN ASIGNAR"] + dias_activos
                                if (
                                    dia_asignado
                                    and dia_asignado not in opciones_dias
                                ):
                                    opciones_dias.append(dia_asignado)
                                idx_dia = (
                                    opciones_dias.index(dia_asignado)
                                    if dia_asignado in opciones_dias
                                    else 0
                                )

                                opciones_modalidad = [
                                    "PEDIDO EN RUTA",
                                    "PASAR A RECOGER",
                                ]
                                idx_mod = (
                                    opciones_modalidad.index(tipo_entrega)
                                    if tipo_entrega in opciones_modalidad
                                    else 0
                                )

                                contenedor_opc = (
                                    st.popover(
                                        "CONFIG.",
                                        use_container_width=True,
                                    )
                                    if hasattr(st, "popover")
                                    else st.expander("CONFIG.")
                                )
                                with contenedor_opc:
                                    clientes_base_lista = estado_global.get(
                                        "clientes_base", []
                                    )
                                    if clientes_base_lista:
                                        st.markdown(
                                            "<div style='font-size: 11px; font-weight: 800; color: #38bdf8; margin-bottom: 3px;'>CLIENTE GUARDADO:</div>",
                                            unsafe_allow_html=True,
                                        )
                                        opciones_cli_base = [
                                            "MANUAL / SIN SELECCIONAR"
                                        ] + [
                                            f"{c['codigo']} · {c['nombre']}"
                                            for c in clientes_base_lista
                                        ]
                                        idx_cli_b = 0
                                        if codigo_cli_hdr:
                                            for i_cb, opt_cb in enumerate(
                                                opciones_cli_base
                                            ):
                                                if opt_cb.startswith(
                                                    f"{codigo_cli_hdr} · "
                                                ):
                                                    idx_cli_b = i_cb
                                                    break
                                        st.selectbox(
                                            f"Cliente guardado {ticket_id}",
                                            options=opciones_cli_base,
                                            index=idx_cli_b,
                                            key=f"select_cli_base_{ticket_id}",
                                            label_visibility="collapsed",
                                            on_change=aplicar_cliente_frecuente_ticket_callback,
                                            args=(ticket_id,),
                                        )

                                    st.markdown(
                                        "<div style='font-size: 11px; font-weight: 800; color: #9ca3af; margin-top: 8px; margin-bottom: 3px;'>DÍA DE ENTREGA:</div>",
                                        unsafe_allow_html=True,
                                    )
                                    st.selectbox(
                                        f"Día entrega {ticket_id}",
                                        options=opciones_dias,
                                        index=idx_dia,
                                        key=f"select_dia_ticket_{ticket_id}",
                                        label_visibility="collapsed",
                                        on_change=asignar_dia_ticket_callback,
                                        args=(ticket_id,),
                                    )

                                    st.markdown(
                                        "<div style='font-size: 11px; font-weight: 800; color: #9ca3af; margin-top: 10px; margin-bottom: 3px;'>MODALIDAD:</div>",
                                        unsafe_allow_html=True,
                                    )
                                    st.selectbox(
                                        f"Modalidad entrega {ticket_id}",
                                        options=opciones_modalidad,
                                        index=idx_mod,
                                        key=f"select_tipo_entrega_{ticket_id}",
                                        label_visibility="collapsed",
                                        on_change=asignar_tipo_entrega_callback,
                                        args=(ticket_id,),
                                    )

                                    st.markdown(
                                        "<div style='font-size: 11px; font-weight: 800; color: #9ca3af; margin-top: 10px; margin-bottom: 3px;'>DATOS DEL PEDIDO:</div>",
                                        unsafe_allow_html=True,
                                    )
                                    with st.form(
                                        key=f"form_title_{ticket_id}"
                                    ):
                                        nuevo_num_paquetes = st.number_input(
                                            "Paquetes:",
                                            min_value=1,
                                            max_value=50,
                                            value=num_paquetes,
                                            step=1,
                                            key=f"input_paquetes_{ticket_id}",
                                        )
                                        nuevo_codigo_cli = st.text_input(
                                            "Código:",
                                            value=codigo_cli_hdr,
                                            key=f"input_cod_cli_{ticket_id}",
                                        )
                                        nuevo_nombre_ticket = st.text_input(
                                            "Cliente:",
                                            value=titulo_custom
                                            if titulo_custom
                                            else (
                                                customer_name
                                                if customer_name
                                                else ""
                                            ),
                                            key=f"input_alias_{ticket_id}",
                                        )
                                        nueva_nota_cliente = st.text_input(
                                            "Nota:",
                                            value=nota_cliente_custom,
                                            key=f"input_nota_cliente_{ticket_id}",
                                        )
                                        btn_guardar_datos_cliente = (
                                            st.form_submit_button(
                                                "GUARDAR",
                                                use_container_width=True,
                                            )
                                        )

                                        if btn_guardar_datos_cliente:
                                            cod_limpio = (
                                                nuevo_codigo_cli.strip().upper()
                                            )
                                            nom_limpio = (
                                                nuevo_nombre_ticket.strip().upper()
                                            )
                                            if cod_limpio and nom_limpio:
                                                dueno_cod = (
                                                    buscar_cliente_en_base(
                                                        codigo=cod_limpio
                                                    )
                                                )
                                                if (
                                                    dueno_cod
                                                    and dueno_cod["nombre"]
                                                    != nom_limpio
                                                ):
                                                    st.error(
                                                        f"El código {cod_limpio} ya pertenece exclusivamente a {dueno_cod['nombre']}."
                                                    )
                                                    st.stop()
                                                guardar_cliente_en_base(
                                                    cod_limpio,
                                                    nom_limpio,
                                                    dia_habitual=estado_global[
                                                        "dias_entrega_tickets"
                                                    ].get(ticket_id, ""),
                                                    modalidad_habitual=estado_global[
                                                        "tipos_entrega_tickets"
                                                    ].get(
                                                        ticket_id,
                                                        "PEDIDO EN RUTA",
                                                    ),
                                                )

                                            estado_global["paquetes_tickets"][
                                                ticket_id
                                            ] = int(nuevo_num_paquetes)

                                            if cod_limpio:
                                                estado_global[
                                                    "codigos_clientes_tickets"
                                                ][ticket_id] = cod_limpio
                                            else:
                                                estado_global[
                                                    "codigos_clientes_tickets"
                                                ].pop(ticket_id, None)

                                            if nom_limpio:
                                                estado_global[
                                                    "titulos_personalizados_tickets"
                                                ][ticket_id] = nom_limpio
                                            else:
                                                estado_global[
                                                    "titulos_personalizados_tickets"
                                                ].pop(ticket_id, None)

                                            if nueva_nota_cliente.strip():
                                                estado_global[
                                                    "notas_personalizadas_tickets"
                                                ][ticket_id] = (
                                                    nueva_nota_cliente.strip().upper()
                                                )
                                            else:
                                                estado_global[
                                                    "notas_personalizadas_tickets"
                                                ].pop(ticket_id, None)

                                            disparar_sync()
                                            st.toast(
                                                "Datos del pedido guardados"
                                            )
                                            st.rerun()

                            st.markdown(
                                '<div style="display: flex; justify-content: space-between; align-items: center; margin: 4px 2px 6px 2px;"><span style="font-size: 10.5px; font-weight: 900; color: #0077ed; letter-spacing: 0.6px; text-transform: uppercase;">ARTÍCULOS DEL PEDIDO</span></div>',
                                unsafe_allow_html=True,
                            )

                            items_pendientes_ticket = []
                            items_terminados_ticket = []

                            for idx_item, item in enumerate(line_items):
                                cantidad = item.get("quantity", 0)
                                nombre_completo = obtener_nombre_item_completo(
                                    item
                                )
                                cant_num = (
                                    int(cantidad)
                                    if float(cantidad).is_integer()
                                    else cantidad
                                )
                                item_key_uid = f"{ticket_id}_{idx_item}_{nombre_completo}"
                                esta_listo = (
                                    item_key_uid
                                    in estado_global[
                                        "tickets_completados_items"
                                    ]
                                )

                                dato_item = (
                                    idx_item,
                                    nombre_completo,
                                    cant_num,
                                    item_key_uid,
                                    esta_listo,
                                )
                                if esta_listo:
                                    items_terminados_ticket.append(dato_item)
                                else:
                                    items_pendientes_ticket.append(dato_item)

                            items_ordenados_carrusel = (
                                items_pendientes_ticket
                                + items_terminados_ticket
                            )
                            mostro_separador_carrusel = False

                            for (
                                idx_item,
                                nombre_completo,
                                cant_num,
                                item_key_uid,
                                esta_listo,
                            ) in items_ordenados_carrusel:
                                if (
                                    esta_listo
                                    and items_pendientes_ticket
                                    and not mostro_separador_carrusel
                                ):
                                    mostro_separador_carrusel = True
                                    st.markdown(
                                        '<div style="display: flex; align-items: center; gap: 8px; margin: 6px 0 8px 0;"><div style="flex: 1; height: 1px; background: rgba(5, 150, 105, 0.25);"></div><span style="font-size: 9.5px; font-weight: 900; color: #059669; letter-spacing: 0.6px; text-transform: uppercase;">LISTOS EN ESTE TICKET</span><div style="flex: 1; height: 1px; background: rgba(5, 150, 105, 0.25);"></div></div>',
                                        unsafe_allow_html=True,
                                    )

                                es_urgente_prod = (
                                    nombre_completo
                                    in estado_global["urgentes_activos"]
                                )
                                colab_asignado_tablero = estado_global[
                                    "asignaciones_productos"
                                ].get(nombre_completo)
                                tiempo_creacion = estado_global[
                                    "tiempos_creacion_manual"
                                ].get(nombre_completo, 0)
                                es_nuevo_azul = (
                                    ahora_epoch - tiempo_creacion < 180
                                ) and not esta_listo

                                sufijo_colab = (
                                    f" · {colab_asignado_tablero}"
                                    if colab_asignado_tablero
                                    else ""
                                )
                                btn_text = f"{cant_num}X {nombre_completo}{sufijo_colab}"

                                borde_urg_css = "border: none !important;"
                                if esta_listo:
                                    bg_btn = "#047857"
                                    estilo_tachado_css = "text-decoration: line-through !important; text-decoration-thickness: 2.5px !important; text-decoration-color: rgba(255, 255, 255, 0.9) !important; opacity: 0.85 !important;"
                                elif es_urgente_prod:
                                    bg_btn = (
                                        "#ea580c"
                                        if colab_asignado_tablero
                                        else "#b91c1c"
                                    )
                                    borde_urg_css = (
                                        "border: 2.5px solid #facc15 !important;"
                                    )
                                    estilo_tachado_css = ""
                                elif colab_asignado_tablero:
                                    bg_btn = "#ea580c"
                                    estilo_tachado_css = ""
                                elif es_nuevo_azul:
                                    bg_btn = "#1d4ed8"
                                    estilo_tachado_css = ""
                                else:
                                    bg_btn = "#dc2626"
                                    estilo_tachado_css = ""

                                bg_urg_btn = (
                                    "#b45309" if es_urgente_prod else "#1e293b"
                                )

                                col_t1, col_t2 = st.columns(
                                    [0.73, 0.27], vertical_alignment="center"
                                )

                                with col_t1:
                                    anchor_cls = (
                                        f"espejo-btn-{ticket_id}-{idx_item}"
                                    )
                                    st.markdown(
                                        f'<style>div.element-container:has(.{anchor_cls}) + div.element-container button {{ background-color: {bg_btn} !important; background: {bg_btn} !important; {borde_urg_css} color: #ffffff !important; min-height: 64px !important; height: 100% !important; padding: 13px 15px !important; }} div.element-container:has(.{anchor_cls}) + div.element-container button p {{ font-size: 16.5px !important; line-height: 1.28 !important; {estilo_tachado_css} }}</style><div class="espejo-anchor-hidden {anchor_cls}" data-kds-offline-action="toggle_ticket_item" data-kds-offline-target="{item_key_uid}"></div>',
                                        unsafe_allow_html=True,
                                    )

                                    if st.button(
                                        btn_text,
                                        key=f"btn_toggle_item_{item_key_uid}",
                                        use_container_width=True,
                                    ):
                                        if esta_listo:
                                            estado_global[
                                                "tickets_completados_items"
                                            ].discard(item_key_uid)
                                        else:
                                            estado_global[
                                                "tickets_completados_items"
                                            ].add(item_key_uid)
                                        sincronizar_producto_desde_tickets(
                                            nombre_completo
                                        )
                                        estado_global[
                                            "descartar_celebracion_tickets"
                                        ] = False
                                        disparar_sync()
                                        st.rerun()

                                with col_t2:
                                    anchor_urg_cls = (
                                        f"espejo-urg-{ticket_id}-{idx_item}"
                                    )
                                    st.markdown(
                                        f'<style>div.element-container:has(.{anchor_urg_cls}) + div.element-container button {{ background-color: {bg_urg_btn} !important; background: {bg_urg_btn} !important; border: none !important; color: #ffffff !important; min-height: 64px !important; height: 100% !important; padding: 13px 8px !important; }} div.element-container:has(.{anchor_urg_cls}) + div.element-container button p {{ font-size: 13px !important; }}</style><div class="espejo-anchor-hidden {anchor_urg_cls}"></div>',
                                        unsafe_allow_html=True,
                                    )

                                    urg_label = (
                                        "🔥 URGENTE"
                                        if es_urgente_prod
                                        else "NORMAL"
                                    )
                                    if st.button(
                                        urg_label,
                                        key=f"btn_urg_{item_key_uid}",
                                        use_container_width=True,
                                    ):
                                        alternar_urgente(nombre_completo)
                                        st.rerun()

                    if tickets_pendientes_lista:
                        st.markdown(
                            '<div id="seccion-pendientes-tickets"></div>',
                            unsafe_allow_html=True,
                        )
                        st.markdown("#### Pendientes")
                        for recibo, ticket_id in tickets_pendientes_lista:
                            renderizar_bloque_ticket(
                                recibo, ticket_id, completado=False
                            )
                    elif (
                        filtro_dia_vista != "TODOS LOS DÍAS"
                        or filtro_mod_vista != "TODAS LAS MODALIDADES"
                    ) and not tickets_completados_lista:
                        st.info(
                            "No hay tickets que coincidan con el filtro seleccionado."
                        )

                    st.markdown("#### Agregar Nota")
                    with st.form(
                        "form_nota_rapida_tickets", clear_on_submit=True
                    ):
                        nueva_nota_txt = st.text_input("Nota:")
                        btn_enviar_nota_ticket = st.form_submit_button(
                            "PUBLICAR", use_container_width=True
                        )

                        if btn_enviar_nota_ticket and nueva_nota_txt.strip():
                            estado_global["notas_tablero"].append(
                                nueva_nota_txt.strip().upper()
                            )
                            disparar_sync()
                            st.toast("Publicado")
                            st.rerun()

                    if tickets_completados_lista:
                        st.markdown(
                            "<div style='margin-top: 24px;'></div>",
                            unsafe_allow_html=True,
                        )
                        st.markdown("#### COMPLETADOS")
                        for recibo, ticket_id in tickets_completados_lista:
                            renderizar_bloque_ticket(
                                recibo, ticket_id, completado=True
                            )

                    st.markdown(
                        f'<a href="#ancla-tickets-top" class="fab-pendientes-floating">'
                        f'<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M9 5H7a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-2"></path><rect x="9" y="3" width="6" height="4" rx="1"></rect></svg>'
                        f'<span>PENDIENTES</span>'
                        f'<span class="fab-badge-count">{total_tickets_pendientes_global}</span>'
                        f'<span class="fab-net-pill"><span id="kds-fab-net-dot" class="fab-net-dot"></span><span id="kds-fab-net-txt">ONLINE</span></span>'
                        f'</a>',
                        unsafe_allow_html=True,
                    )

            else:
                st.info("Sin tickets en este periodo.")

        # SUBPESTAÑA 1B: RUTA Y ESCÁNER
        elif subtab_activa == "RUTA":
            fecha_hoy_rep = ahora_mexico.strftime("%d/%m/%Y")
            st.markdown(
                f'<div class="pro-section-banner">'
                f'<div style="display: flex; align-items: center; gap: 12px;">'
                f'<img src="{LOGO_DATA_URI}" style="height: 42px; width: 42px; object-fit: contain; border-radius: 10px;" alt="Mostacho">'
                f'<div>'
                f'<div style="display:flex; align-items:center; gap:8px;">'
                f'<h3 style="margin: 0; font-size: 18px; font-weight: 900; color: #f8fafc; letter-spacing: 0.5px;">RUTA DE ENTREGA</h3>'
                f'<span style="background: rgba(255,255,255,0.08); color:#bae6fd; font-size:10px; font-weight:900; padding:2px 8px; border-radius:999px;">{fecha_hoy_rep}</span>'
                f'</div>'
                f'</div>'
                f'</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

            col_sc_info, col_sc_cam = st.columns([0.60, 0.40])
            with col_sc_info:
                st.markdown(
                    "<div style='background:#121827; border:1px solid rgba(255,255,255,0.08); border-radius:10px; padding:9px 12px; font-size:12px; font-weight:800; color:#cbd5e1;'>"
                    "Escanea el código para entregar el pedido."
                    "</div>",
                    unsafe_allow_html=True,
                )
            with col_sc_cam:
                st.markdown(
                    '<div class="btn-escaner-azul-anchor"></div>',
                    unsafe_allow_html=True,
                )
                if st.button(
                    "ESCÁNER",
                    key="btn_abrir_camara_ruta",
                    use_container_width=True,
                ):
                    abrir_modal_escaner(
                        "ENTREGAR",
                        ticket_id="",
                        titulo="ESCANEAR PARA ENTREGAR",
                    )
                    st.rerun()

            if st.session_state.get("ultimo_msg_escaner"):
                t_msg, txt_msg = st.session_state["ultimo_msg_escaner"]
                if t_msg == "ok":
                    st.success(txt_msg)
                elif t_msg == "warn":
                    st.warning(txt_msg)
                else:
                    st.error(txt_msg)

            ficha_activa_ruta = st.session_state.get("pedido_enfocado_escaner")

            dias_activos_rep = estado_global.get(
                "dias_entrega_activos", ["MIÉRCOLES", "JUEVES", "VIERNES"]
            )
            col_rf1, col_rf2, col_rf3 = st.columns([0.36, 0.36, 0.28])
            with col_rf1:
                filtro_dia_ruta = st.selectbox(
                    "Día:",
                    options=["TODOS LOS DÍAS"] + dias_activos_rep,
                    key="filtro_dia_ruta_tab",
                )
            with col_rf2:
                filtro_mod_ruta = st.selectbox(
                    "Modalidad:",
                    options=[
                        "PEDIDO EN RUTA",
                        "PASAR A RECOGER",
                        "AMBOS (RUTA Y LOCAL)",
                    ],
                    key="filtro_mod_ruta_tab",
                )
            with col_rf3:
                solo_pend_ruta = st.checkbox(
                    "Solo pendientes",
                    value=False,
                    key="chk_solo_pend_ruta",
                )

            pedidos_filtrados_ruta = []
            for p in pedidos_configurados:
                if (
                    filtro_dia_ruta != "TODOS LOS DÍAS"
                    and p["dia"] != filtro_dia_ruta
                ):
                    continue
                if (
                    filtro_mod_ruta == "PEDIDO EN RUTA"
                    and p["modalidad"] != "PEDIDO EN RUTA"
                ):
                    continue
                if (
                    filtro_mod_ruta == "PASAR A RECOGER"
                    and p["modalidad"] != "PASAR A RECOGER"
                ):
                    continue
                pedidos_filtrados_ruta.append(p)

            if pedidos_filtrados_ruta:
                total_paradas = len(pedidos_filtrados_ruta)
                entregadas_paradas = sum(
                    1 for p in pedidos_filtrados_ruta if p["entregado"]
                )
                paquetes_totales_ruta = sum(
                    p["paquetes"] for p in pedidos_filtrados_ruta
                )
                paquetes_cargados_ruta = sum(
                    p["paquetes_cargados"] for p in pedidos_filtrados_ruta
                )
                paquetes_por_bajar = sum(
                    max(0, p["paquetes"] - p["paquetes_entregados"])
                    for p in pedidos_filtrados_ruta
                    if not p["entregado"]
                )
                pagos_pend_en_ruta = sum(
                    1 for p in pedidos_filtrados_ruta if not p["pagado"]
                )

                rk1, rk2, rk3, rk4 = st.columns(4)
                with rk1:
                    st.markdown(
                        f'<div class="pro-kpi-card"><div class="pro-kpi-value" style="color:#38bdf8;">{entregadas_paradas} / {total_paradas}</div><div class="pro-kpi-label">Entregas Listas</div></div>',
                        unsafe_allow_html=True,
                    )
                with rk2:
                    st.markdown(
                        f'<div class="pro-kpi-card"><div class="pro-kpi-value" style="color:#a78bfa;">{paquetes_cargados_ruta} / {paquetes_totales_ruta}</div><div class="pro-kpi-label">En Camioneta</div></div>',
                        unsafe_allow_html=True,
                    )
                with rk3:
                    st.markdown(
                        f'<div class="pro-kpi-card"><div class="pro-kpi-value" style="color:#7dd3fc;">{paquetes_por_bajar}</div><div class="pro-kpi-label">Por Entregar</div></div>',
                        unsafe_allow_html=True,
                    )
                with rk4:
                    st.markdown(
                        f'<div class="pro-kpi-card"><div class="pro-kpi-value" style="color:#f87171;">{pagos_pend_en_ruta}</div><div class="pro-kpi-label">Pagos Pendientes</div></div>',
                        unsafe_allow_html=True,
                    )

                st.progress(
                    entregadas_paradas / total_paradas
                    if total_paradas > 0
                    else 0
                )

                orden_manual_lista = estado_global.get(
                    "orden_ruta_tickets", []
                )
                mapa_pos_manual = {
                    tid: idx for idx, tid in enumerate(orden_manual_lista)
                }
                tid_foco_ruta = (
                    ficha_activa_ruta.get("ticket_id", "")
                    if ficha_activa_ruta
                    else ""
                )

                def clave_orden_recorrido(item):
                    es_foco = 0 if item["ticket_id"] == tid_foco_ruta else 1
                    grupo_ent = 1 if item["entregado"] else 0
                    pos_m = mapa_pos_manual.get(
                        item["ticket_id"], 10000 + item["idx_original"]
                    )
                    return (es_foco, grupo_ent, pos_m)

                paradas_ordenadas = sorted(
                    pedidos_filtrados_ruta, key=clave_orden_recorrido
                )

                if solo_pend_ruta:
                    paradas_visibles = [
                        p for p in paradas_ordenadas if not p["entregado"]
                    ]
                else:
                    paradas_visibles = paradas_ordenadas

                ids_visibles_ruta = [p["ticket_id"] for p in paradas_visibles]
                mostro_div_entregados = False

                st.markdown("<div style='height:6px;'></div>", unsafe_allow_html=True)

                for idx_vis, ped in enumerate(paradas_visibles):
                    tid_r = ped["ticket_id"]
                    es_ent = ped["entregado"]
                    es_pag = ped["pagado"]
                    es_foco_stop = bool(tid_foco_ruta) and tid_r == tid_foco_ruta

                    if (
                        es_ent
                        and not mostro_div_entregados
                        and not solo_pend_ruta
                    ):
                        mostro_div_entregados = True
                        st.markdown(
                            '<div style="display: flex; align-items: center; gap: 8px; margin: 14px 0 8px 0;"><div style="flex: 1; height: 1px; background: rgba(255, 255, 255, 0.12);"></div><span style="font-size: 10px; font-weight: 800; color: #34d399; letter-spacing: 0.6px; text-transform: uppercase;">PARADAS ENTREGADAS</span><div style="flex: 1; height: 1px; background: rgba(255, 255, 255, 0.12);"></div></div>',
                            unsafe_allow_html=True,
                        )

                    clase_card = (
                        "pro-stop-card focused"
                        if es_foco_stop
                        else (
                            "pro-stop-card done"
                            if es_ent
                            else "pro-stop-card"
                        )
                    )
                    clase_icon_box = (
                        "pro-truck-icon-box done"
                        if es_ent
                        else "pro-truck-icon-box"
                    )
                    clase_num = (
                        "pro-stop-num focused"
                        if es_foco_stop
                        else (
                            "pro-stop-num done" if es_ent else "pro-stop-num"
                        )
                    )
                    clase_paq = (
                        "pro-pill-paq done" if es_ent else "pro-pill-paq"
                    )
                    restantes_ped = max(
                        0, ped["paquetes"] - ped["paquetes_entregados"]
                    )
                    txt_paq = (
                        "ENTREGADO"
                        if es_ent
                        else (
                            "1 PAQ."
                            if ped["paquetes"] == 1
                            else f"{restantes_ped}/{ped['paquetes']} PAQS"
                        )
                    )
                    txt_carga_esc = (
                        f"CARGA {ped['paquetes_cargados']}/{ped['paquetes']} · "
                        f"ENT {ped['paquetes_entregados']}/{ped['paquetes']}"
                    )
                    badge_cod_ruta = (
                        f'<span class="pro-pill-code">COD: {ped["codigo_cliente"]}</span>'
                        if ped["codigo_cliente"]
                        else ""
                    )
                    badge_esc_ahora = (
                        '<span class="pro-pill-scanned">ESCANEADO · ENTREGAR PEDIDO</span>'
                        if es_foco_stop
                        else ""
                    )
                    estilo_cli = (
                        "text-decoration: line-through; color: #94a3b8;"
                        if es_ent
                        else "color: #ffffff;"
                    )

                    if ped["modalidad"] == "PASAR A RECOGER":
                        icono_entrega_svg = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"></path><polyline points="9 22 9 12 15 12 15 22"></polyline></svg>'
                    else:
                        icono_entrega_svg = '<svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="1" y="3" width="15" height="13" rx="1"></rect><polygon points="16 8 20 8 23 11 23 16 16 16 16 8"></polygon><circle cx="5.5" cy="18.5" r="2.5"></circle><circle cx="18.5" cy="18.5" r="2.5"></circle></svg>'

                    if es_pag:
                        badge_pago_ruta = (
                            '<span class="pro-pill-pagado">✓ PAGADO</span>'
                        )
                    elif ped["abonado"] > 0 and ped["monto"] > 0:
                        badge_pago_ruta = f'<span class="pro-pill-abono">RESTAN ${ped["saldo_restante"]:,.2f}</span>'
                    else:
                        badge_pago_ruta = (
                            '<span class="pro-pill-debe">DEBE</span>'
                        )

                    meta_items = [
                        f"TICKET #{ped['folio']}",
                        ped["modalidad"],
                        txt_carga_esc,
                    ]
                    if ped["monto"] > 0:
                        if ped["abonado"] > 0 and not es_pag:
                            meta_items.append(
                                f"TOTAL ${ped['monto']:,.2f} (ABONO ${ped['abonado']:,.2f})"
                            )
                        else:
                            meta_items.append(f"${ped['monto']:,.2f}")
                    if ped["nota"]:
                        meta_items.append(ped["nota"])
                    txt_meta = " · ".join(meta_items)

                    tarjeta_stop_html = (
                        f'<div class="{clase_card}">'
                        f'<div style="display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap;">'
                        f'<div style="display:flex; align-items:center; gap:10px;">'
                        f'<div class="{clase_icon_box}">{icono_entrega_svg}</div>'
                        f'<div>'
                        f'<div style="font-size:15.5px; font-weight:900; {estilo_cli}">'
                        f'<span class="{clase_num}">#{idx_vis + 1}</span>{ped["cliente"]}'
                        f'</div>'
                        f'<div style="font-size:11px; font-weight:700; color:#f8fafc; opacity:0.9; margin-top:3px;">{txt_meta}</div>'
                        f'</div>'
                        f'</div>'
                        f'<div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">'
                        f'{badge_esc_ahora}'
                        f'{badge_cod_ruta}'
                        f'<span class="pro-pill-dia">{ped["dia"]}</span>'
                        f'<span class="{clase_paq}">{txt_paq}</span>'
                        f'{badge_pago_ruta}'
                        f'</div>'
                        f'</div>'
                        f'</div>'
                    )
                    st.markdown(tarjeta_stop_html, unsafe_allow_html=True)

                    c_up, c_down, c_ver, c_check, c_pay = st.columns(
                        [0.10, 0.10, 0.18, 0.31, 0.31]
                    )
                    with c_up:
                        if st.button(
                            "▲",
                            key=f"btn_up_ruta_{tid_r}",
                            disabled=(idx_vis == 0),
                            use_container_width=True,
                        ):
                            mover_parada_ruta(tid_r, -1, ids_visibles_ruta)
                            st.rerun()
                    with c_down:
                        if st.button(
                            "▼",
                            key=f"btn_down_ruta_{tid_r}",
                            disabled=(idx_vis == len(paradas_visibles) - 1),
                            use_container_width=True,
                        ):
                            mover_parada_ruta(tid_r, 1, ids_visibles_ruta)
                            st.rerun()
                    with c_ver:
                        if st.button(
                            "VER",
                            key=f"btn_ver_pop_ruta_{tid_r}",
                            use_container_width=True,
                        ):
                            mostrar_popup_dueno_pedido_ruta(
                                {
                                    "ticket_id": tid_r,
                                    "cliente": ped["cliente"],
                                    "codigo": ped["codigo_cliente"],
                                    "folio": ped["folio"],
                                    "dia": ped["dia"],
                                    "modalidad": ped["modalidad"],
                                    "cargados": ped["paquetes_cargados"],
                                    "entregados": ped["paquetes_entregados"],
                                    "total_paq": ped["paquetes"],
                                },
                                recibos,
                            )
                    with c_check:
                        cls_ent = f"ruta-ent-{tid_r}"
                        bg_e = "#059669" if es_ent else "#0284c7"
                        st.markdown(
                            f'<style>div.element-container:has(.{cls_ent}) + div.element-container button {{ background-color: {bg_e} !important; background: {bg_e} !important; border: none !important; height: 38px !important; min-height: 38px !important; }}</style>'
                            f'<div class="ruta-btn-anchor {cls_ent}" data-kds-offline-action="toggle_entrega_ruta" data-kds-offline-target="{tid_r}"></div>',
                            unsafe_allow_html=True,
                        )
                        lbl_ent = "✓ LISTO" if es_ent else "ENTREGAR"
                        if st.button(
                            lbl_ent,
                            key=f"btn_ruta_ent_{tid_r}",
                            use_container_width=True,
                        ):
                            alternar_entrega_ruta(tid_r)
                            st.rerun()
                    with c_pay:
                        cls_pag = f"ruta-pag-{tid_r}"
                        bg_p = "#047857" if es_pag else "#dc2626"
                        st.markdown(
                            f'<style>div.element-container:has(.{cls_pag}) + div.element-container button {{ background-color: {bg_p} !important; background: {bg_p} !important; border: none !important; color: #ffffff !important; height: 38px !important; min-height: 38px !important; }}</style>'
                            f'<div class="ruta-btn-anchor {cls_pag}" data-kds-offline-action="toggle_pago_ruta" data-kds-offline-target="{tid_r}"></div>',
                            unsafe_allow_html=True,
                        )
                        lbl_pag = (
                            "✓ PAGADO" if es_pag else "COBRAR"
                        )
                        if st.button(
                            lbl_pag,
                            key=f"btn_ruta_pag_{tid_r}",
                            use_container_width=True,
                        ):
                            alternar_pago_ruta(tid_r)
                            st.rerun()

                    st.markdown(
                        "<div style='height:4px;'></div>",
                        unsafe_allow_html=True,
                    )

                if not paradas_visibles:
                    st.success(
                        "Todas las paradas filtradas ya fueron entregadas."
                    )
            else:
                st.info("Sin pedidos configurados para esta vista.")

        # SUBPESTAÑA 1C: PAGOS PENDIENTES
        elif subtab_activa == "PAGOS":
            if not st.session_state.get("pagos_admin_desbloqueado", False):
                st.markdown(
                    '<div class="admin-lock-box">'
                    '<div style="width:48px; height:48px; border-radius:14px; background:rgba(220,38,38,0.2); display:flex; align-items:center; justify-content:center; color:#fca5a5; margin:0 auto 12px auto;">'
                    '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"></rect><path d="M7 11V7a5 5 0 0 1 10 0v4"></path></svg>'
                    '</div>'
                    '<h3 style="margin:0 0 6px 0; font-size:17px; font-weight:900; color:#f8fafc; letter-spacing:0.5px;">ACCESO RESTRINGIDO</h3>'
                    '</div>',
                    unsafe_allow_html=True,
                )

                _, col_pin_mid, _ = st.columns([0.22, 0.56, 0.22])
                with col_pin_mid:
                    with st.form("form_pin_admin_pagos", clear_on_submit=True):
                        pin_ingresado = st.text_input(
                            "Contraseña:",
                            value="",
                            type="password",
                            placeholder="••••",
                        )
                        btn_validar_pin = st.form_submit_button(
                            "ENTRAR",
                            use_container_width=True,
                        )
                        if btn_validar_pin:
                            pin_correcto = str(
                                estado_global.get("pin_admin_pagos", "7031")
                            ).strip()
                            if str(pin_ingresado).strip() == pin_correcto:
                                st.session_state.pagos_admin_desbloqueado = True
                                st.toast("Acceso concedido")
                                st.rerun()
                            else:
                                st.error("Contraseña incorrecta.")
            else:
                col_hdr_p1, col_hdr_p2 = st.columns([0.74, 0.26])
                with col_hdr_p1:
                    st.markdown(
                        '<div class="pro-section-banner" style="margin-bottom:8px;">'
                        '<div style="display: flex; align-items: center; gap: 12px;">'
                        '<div style="width:40px; height:40px; border-radius:12px; background:rgba(220,38,38,0.22); display:flex; align-items:center; justify-content:center; color:#fca5a5;">'
                        '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="1" x2="12" y2="23"></line><path d="M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"></path></svg>'
                        '</div>'
                        '<div>'
                        '<h3 style="margin: 0; font-size: 18px; font-weight: 900; color: #f8fafc; letter-spacing: 0.5px;">PAGOS Y ABONOS</h3>'
                        '</div>'
                        '</div>'
                        '</div>',
                        unsafe_allow_html=True,
                    )
                with col_hdr_p2:
                    if st.button(
                        "BLOQUEAR",
                        key="btn_bloquear_pagos_admin",
                        use_container_width=True,
                    ):
                        st.session_state.pagos_admin_desbloqueado = False
                        st.toast("Sección bloqueada")
                        st.rerun()

                pendientes_cobro = pendientes_cobro_combinados
                ya_cobrados = [
                    p for p in pedidos_configurados if p["pagado"]
                ]

                if pendientes_cobro or ya_cobrados:
                    saldo_total_pend = sum(
                        p["saldo_restante"] for p in pendientes_cobro
                    )
                    saldo_total_cobrado = sum(
                        p["abonado"] for p in pedidos_configurados
                    ) + sum(
                        p["abonado"]
                        for p in pendientes_cobro
                        if p.get("es_historico")
                    )

                    pk1, pk2, pk3 = st.columns(3)
                    with pk1:
                        st.markdown(
                            f'<div class="pro-kpi-card"><div class="pro-kpi-value" style="color:#fca5a5;">{len(pendientes_cobro)}</div><div class="pro-kpi-label">Por Cobrar</div></div>',
                            unsafe_allow_html=True,
                        )
                    with pk2:
                        st.markdown(
                            f'<div class="pro-kpi-card"><div class="pro-kpi-value" style="color:#f87171;">${saldo_total_pend:,.2f}</div><div class="pro-kpi-label">Saldo Restante</div></div>',
                            unsafe_allow_html=True,
                        )
                    with pk3:
                        st.markdown(
                            f'<div class="pro-kpi-card"><div class="pro-kpi-value" style="color:#34d399;">${saldo_total_cobrado:,.2f}</div><div class="pro-kpi-label">Cobrado</div></div>',
                            unsafe_allow_html=True,
                        )

                    st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)

                    if pendientes_cobro:
                        st.markdown("#### POR COBRAR")
                        for ped_c in pendientes_cobro:
                            tid_c = ped_c["ticket_id"]
                            txt_paq_c = (
                                "1 PAQUETE"
                                if ped_c["paquetes"] == 1
                                else f"{ped_c['paquetes']} PAQUETES"
                            )
                            estado_ent_txt = (
                                "ENTREGADO"
                                if ped_c["entregado"]
                                else "PENDIENTE ENTREGA"
                            )
                            monto_tot_c = ped_c["monto"]
                            abonado_c = ped_c["abonado"]
                            restante_c = ped_c["saldo_restante"]

                            badge_hist_html = (
                                f'<span style="background:rgba(255,255,255,0.08); color:#fde68a; font-size:10px; font-weight:900; padding:3px 8px; border-radius:6px;">{ped_c.get("fecha_registro", "")}</span>'
                                if ped_c.get("es_historico") and ped_c.get("fecha_registro")
                                else ""
                            )

                            if monto_tot_c > 0:
                                badge_saldo_html = f'<span class="pro-pill-debe">RESTAN ${restante_c:,.2f}</span>'
                                detalle_financiero_html = (
                                    f'<div style="display:flex; gap:10px; flex-wrap:wrap; margin-top:6px; padding-top:6px; border-top:1px solid rgba(255,255,255,0.08); font-size:11.5px; font-weight:800;">'
                                    f'<span style="color:#cbd5e1;">TOTAL: <strong style="color:#ffffff;">${monto_tot_c:,.2f}</strong></span>'
                                    f'<span style="color:#34d399;">ABONADO: <strong>${abonado_c:,.2f}</strong></span>'
                                    f'<span style="color:#fca5a5;">PENDIENTE: <strong>${restante_c:,.2f}</strong></span>'
                                    f"</div>"
                                )
                            else:
                                badge_saldo_html = (
                                    f'<span class="pro-pill-abono">ABONADO ${abonado_c:,.2f}</span>'
                                    if abonado_c > 0
                                    else '<span class="pro-pill-debe">PAGO PENDIENTE</span>'
                                )
                                detalle_financiero_html = (
                                    f'<div style="margin-top:6px; padding-top:6px; border-top:1px solid rgba(255,255,255,0.08); font-size:11px; font-weight:800; color:#fde68a;">ABONOS: ${abonado_c:,.2f}</div>'
                                    if abonado_c > 0
                                    else ""
                                )

                            tarjeta_deuda_html = (
                                f'<div class="pro-debt-card">'
                                f'<div style="display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap;">'
                                f'<div>'
                                f'<div style="font-size:15px; font-weight:900; color:#ffffff;">{ped_c["cliente"]}</div>'
                                f'<div style="font-size:11px; font-weight:700; color:#94a3b8; margin-top:2px;">TICKET #{ped_c["folio"]} · {ped_c["dia"]} · {txt_paq_c} · {estado_ent_txt}</div>'
                                f'</div>'
                                f'<div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">'
                                f'{badge_hist_html}'
                                f'<span class="pro-pill-dia">{ped_c["modalidad"]}</span>'
                                f'{badge_saldo_html}'
                                f'</div>'
                                f'</div>'
                                f'{detalle_financiero_html}'
                                f'</div>'
                            )
                            st.markdown(
                                tarjeta_deuda_html, unsafe_allow_html=True
                            )

                            c_ab1, c_ab2, c_ab3 = st.columns(
                                [0.36, 0.34, 0.30]
                            )
                            with c_ab1:
                                monto_ab_input = st.number_input(
                                    "Monto abono",
                                    min_value=0.0,
                                    step=50.0,
                                    value=0.0,
                                    key=f"num_abono_{tid_c}",
                                    label_visibility="collapsed",
                                )
                            with c_ab2:
                                if st.button(
                                    "+ ABONAR",
                                    key=f"btn_abonar_{tid_c}",
                                    use_container_width=True,
                                ):
                                    registrar_abono_ticket(
                                        tid_c, monto_ab_input, monto_tot_c
                                    )
                                    st.rerun()
                            with c_ab3:
                                cls_cob = f"cobrar-btn-{tid_c}"
                                st.markdown(
                                    f'<style>div.element-container:has(.{cls_cob}) + div.element-container button {{ background-color: #059669 !important; background: #059669 !important; border: none !important; color: #ffffff !important; height: 38px !important; min-height: 38px !important; }}</style>'
                                    f'<div class="ruta-btn-anchor {cls_cob}" data-kds-offline-action="toggle_pago_ruta" data-kds-offline-target="{tid_c}"></div>',
                                    unsafe_allow_html=True,
                                )
                                if st.button(
                                    "LIQUIDAR",
                                    key=f"btn_cobrar_pend_{tid_c}",
                                    use_container_width=True,
                                ):
                                    if monto_tot_c > 0:
                                        estado_global["abonos_ruta_tickets"][
                                            tid_c
                                        ] = monto_tot_c
                                    alternar_pago_ruta(tid_c)
                                    st.rerun()

                            pop_aj_pago = (
                                st.popover(
                                    "EDITAR MONTO / ABONO",
                                    use_container_width=True,
                                )
                                if hasattr(st, "popover")
                                else st.expander("EDITAR MONTO / ABONO")
                            )
                            with pop_aj_pago:
                                nuevo_tot_manual = st.number_input(
                                    "Total ($):",
                                    min_value=0.0,
                                    step=50.0,
                                    value=float(monto_tot_c),
                                    key=f"inp_tot_man_{tid_c}",
                                )
                                c_aj1, c_aj2, c_aj3 = st.columns(3)
                                with c_aj1:
                                    if st.button(
                                        "GUARDAR TOTAL",
                                        key=f"btn_save_tot_{tid_c}",
                                        use_container_width=True,
                                    ):
                                        if nuevo_tot_manual > 0:
                                            estado_global[
                                                "montos_manuales_tickets"
                                            ][tid_c] = float(nuevo_tot_manual)
                                        else:
                                            estado_global[
                                                "montos_manuales_tickets"
                                            ].pop(tid_c, None)
                                        sincronizar_adeudos_blindados(
                                            pedidos_configurados
                                        )
                                        disparar_sync()
                                        st.toast("Total actualizado")
                                        st.rerun()
                                with c_aj2:
                                    if st.button(
                                        "REINICIAR ABONOS",
                                        key=f"btn_rst_abono_{tid_c}",
                                        use_container_width=True,
                                    ):
                                        limpiar_abonos_ticket(tid_c)
                                        st.rerun()
                                with c_aj3:
                                    if st.button(
                                        "ELIMINAR ADEUDO",
                                        key=f"btn_del_adeudo_{tid_c}",
                                        use_container_width=True,
                                    ):
                                        eliminar_adeudo_blindado(tid_c)
                                        st.toast("Adeudo eliminado")
                                        st.rerun()

                            st.markdown(
                                "<div style='height:8px;'></div>",
                                unsafe_allow_html=True,
                            )
                    else:
                        st.success(
                            "¡Sin pagos pendientes! Todos los pedidos configurados están liquidados."
                        )

                    if ya_cobrados:
                        st.markdown(
                            "<div style='height:10px;'></div>",
                            unsafe_allow_html=True,
                        )
                        st.markdown("#### PAGADOS")
                        for ped_ok in ya_cobrados:
                            tid_ok = ped_ok["ticket_id"]
                            txt_paq_ok = (
                                "1 PAQUETE"
                                if ped_ok["paquetes"] == 1
                                else f"{ped_ok['paquetes']} PAQUETES"
                            )
                            monto_ok_str = (
                                f" · ${ped_ok['monto']:,.2f}"
                                if ped_ok["monto"] > 0
                                else ""
                            )
                            st.markdown(
                                f'<div class="pro-debt-card paid">'
                                f'<div style="display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap;">'
                                f'<div>'
                                f'<div style="font-size:14px; font-weight:900; color:#cbd5e1;">{ped_ok["cliente"]}</div>'
                                f'<div style="font-size:10.5px; font-weight:700; color:#64748b; margin-top:2px;">TICKET #{ped_ok["folio"]} · {ped_ok["dia"]} · {txt_paq_ok}{monto_ok_str}</div>'
                                f'</div>'
                                f'<span class="pro-pill-pagado">✓ PAGADO</span>'
                                f'</div>'
                                f'</div>',
                                unsafe_allow_html=True,
                            )
                            if st.button(
                                "REABRIR SALDO PENDIENTE",
                                key=f"btn_reabrir_pago_{tid_ok}",
                                use_container_width=True,
                            ):
                                estado_global["abonos_ruta_tickets"].pop(
                                    tid_ok, None
                                )
                                alternar_pago_ruta(tid_ok)
                                st.rerun()
                else:
                    st.info(
                        "Sin adeudos pendientes ni pedidos configurados."
                    )

    # SECCIÓN 2: AJUSTES DEL TABLERO
    elif st.session_state.vista_local == "AJUSTES":
        st.markdown("### AJUSTES")

        with st.container(border=True):
            st.markdown("#### Clientes")
            st.caption(
                "Cada cliente tiene un código único guardado permanentemente."
            )

            cod_edit_actual = st.session_state.get("cliente_editando_codigo")
            cli_edit_obj = (
                buscar_cliente_en_base(codigo=cod_edit_actual)
                if cod_edit_actual
                else None
            )

            if cli_edit_obj:
                st.info(
                    f"Editando cliente: {cli_edit_obj['nombre']} (Código actual: {cli_edit_obj['codigo']})"
                )

            with st.form(
                "form_agregar_cliente_frecuente", clear_on_submit=True
            ):
                c_cf1, c_cf2 = st.columns([0.36, 0.64])
                with c_cf1:
                    cod_cli_base_in = st.text_input(
                        "Código exclusivo:",
                        value=cli_edit_obj["codigo"] if cli_edit_obj else "",
                        placeholder="Ej. CLI-001",
                    )
                with c_cf2:
                    nom_cli_base_in = st.text_input(
                        "Nombre del cliente:",
                        value=cli_edit_obj["nombre"] if cli_edit_obj else "",
                        placeholder="Ej. ABARROTES DON PEPE",
                    )

                c_cf3, c_cf4 = st.columns(2)
                with c_cf3:
                    opciones_dia_cli = ["SIN DÍA FIJO"] + TODOS_LOS_DIAS_SEMANA
                    dia_edit_val = (
                        cli_edit_obj.get("dia_habitual", "")
                        if cli_edit_obj
                        else ""
                    )
                    idx_dia_edit = (
                        opciones_dia_cli.index(dia_edit_val)
                        if dia_edit_val in opciones_dia_cli
                        else 0
                    )
                    dia_cli_base_in = st.selectbox(
                        "Día habitual:",
                        options=opciones_dia_cli,
                        index=idx_dia_edit,
                    )
                with c_cf4:
                    opciones_mod_cli = [
                        "PEDIDO EN RUTA",
                        "PASAR A RECOGER",
                    ]
                    mod_edit_val = (
                        cli_edit_obj.get(
                            "modalidad_habitual", "PEDIDO EN RUTA"
                        )
                        if cli_edit_obj
                        else "PEDIDO EN RUTA"
                    )
                    idx_mod_edit = (
                        opciones_mod_cli.index(mod_edit_val)
                        if mod_edit_val in opciones_mod_cli
                        else 0
                    )
                    mod_cli_base_in = st.selectbox(
                        "Modalidad habitual:",
                        options=opciones_mod_cli,
                        index=idx_mod_edit,
                    )

                btn_guardar_cli_base = st.form_submit_button(
                    "ACTUALIZAR CLIENTE"
                    if cli_edit_obj
                    else "GUARDAR CLIENTE",
                    use_container_width=True,
                )

                if btn_guardar_cli_base:
                    dia_hab_val = (
                        ""
                        if dia_cli_base_in == "SIN DÍA FIJO"
                        else dia_cli_base_in
                    )
                    ok_cli, msg_cli = guardar_cliente_en_base(
                        cod_cli_base_in,
                        nom_cli_base_in,
                        dia_habitual=dia_hab_val,
                        modalidad_habitual=mod_cli_base_in,
                        codigo_anterior=cod_edit_actual,
                    )
                    if ok_cli:
                        st.session_state.cliente_editando_codigo = None
                        st.toast(msg_cli)
                        st.rerun()
                    else:
                        st.error(msg_cli)

            if cli_edit_obj:
                if st.button(
                    "CANCELAR EDICIÓN DE CLIENTE",
                    key="btn_cancelar_edit_cli",
                    use_container_width=True,
                ):
                    st.session_state.cliente_editando_codigo = None
                    st.rerun()

            clientes_guardados_act = estado_global.get("clientes_base", [])
            if clientes_guardados_act:
                for idx_cb, cli_item in enumerate(clientes_guardados_act):
                    c_cb1, c_cb2, c_cb3 = st.columns(
                        [0.64, 0.18, 0.18], vertical_alignment="center"
                    )
                    with c_cb1:
                        dia_lbl = (
                            f" · {cli_item['dia_habitual']}"
                            if cli_item.get("dia_habitual")
                            else ""
                        )
                        st.markdown(
                            f"<div style='background:#121827; border:1px solid rgba(255,255,255,0.08); border-radius:9px; padding:7px 10px; font-size:12px; font-weight:800; color:#f8fafc;'>"
                            f"<span style='color:#fde047; font-family:JetBrains Mono, monospace;'>[{cli_item['codigo']}]</span> {cli_item['nombre']}{dia_lbl}"
                            f"</div>",
                            unsafe_allow_html=True,
                        )
                    with c_cb2:
                        if st.button(
                            "EDITAR",
                            key=f"btn_edit_cli_base_{idx_cb}_{cli_item['codigo']}",
                            use_container_width=True,
                        ):
                            st.session_state.cliente_editando_codigo = (
                                cli_item["codigo"]
                            )
                            st.rerun()
                    with c_cb3:
                        if st.button(
                            "QUITAR",
                            key=f"btn_del_cli_base_{idx_cb}_{cli_item['codigo']}",
                            use_container_width=True,
                        ):
                            if (
                                st.session_state.get("cliente_editando_codigo")
                                == cli_item["codigo"]
                            ):
                                st.session_state.cliente_editando_codigo = None
                            eliminar_cliente_de_base(cli_item["codigo"])
                            st.toast("Cliente eliminado")
                            st.rerun()

        with st.container(border=True):
            st.markdown("#### Nuevo Pedido Manual")
            clientes_base_form = estado_global.get("clientes_base", [])
            if clientes_base_form:
                opciones_form_cli = ["MANUAL / NUEVO"] + [
                    f"{c['codigo']} · {c['nombre']}"
                    for c in clientes_base_form
                ]
                st.selectbox(
                    "Autocompletar cliente guardado:",
                    options=opciones_form_cli,
                    key="sel_cli_manual_form",
                    on_change=aplicar_cliente_frecuente_manual_form_callback,
                )

            with st.form("form_nuevo_ticket_manual", clear_on_submit=True):
                c_tm1, c_tm2, c_tm3 = st.columns([0.45, 0.25, 0.30])
                with c_tm1:
                    cliente_manual_t = st.text_input(
                        "Cliente o negocio:",
                        placeholder="Ej. Abarrotes Don Pepe",
                        key="inp_cli_manual_t",
                    )
                with c_tm2:
                    codigo_manual_t = st.text_input(
                        "Código cliente:",
                        placeholder="Ej. CLI-001",
                        key="inp_cod_manual_t",
                    )
                with c_tm3:
                    paquetes_manual_t = st.number_input(
                        "Paquetes:",
                        min_value=1,
                        max_value=50,
                        value=1,
                        step=1,
                    )

                c_tm4, c_tm5, c_tm6 = st.columns([0.34, 0.34, 0.32])
                with c_tm4:
                    dias_activos_form = estado_global.get(
                        "dias_entrega_activos",
                        ["MIÉRCOLES", "JUEVES", "VIERNES"],
                    )
                    dia_manual_t = st.selectbox(
                        "Día:",
                        options=dias_activos_form,
                        key="sel_dia_manual_t",
                    )
                with c_tm5:
                    modalidad_manual_t = st.selectbox(
                        "Modalidad:",
                        options=["PEDIDO EN RUTA", "PASAR A RECOGER"],
                        key="sel_mod_manual_t",
                    )
                with c_tm6:
                    monto_manual_t = st.number_input(
                        "Monto total ($):",
                        min_value=0.0,
                        step=50.0,
                        value=0.0,
                    )

                nota_manual_t = st.text_input(
                    "Nota de ruta / referencia (opcional):",
                    placeholder="Ej. Entregar antes de las 2 PM",
                )
                productos_manual_t = st.text_area(
                    "Productos (uno por línea, ej: 10 Cacahuate Enchilado):",
                    height=110,
                    placeholder="10 Cacahuate Enchilado\n5 Papas Adobadas\n2 Pistache",
                )
                btn_crear_ticket_manual = st.form_submit_button(
                    "CREAR TICKET MANUAL",
                    use_container_width=True,
                    type="primary",
                )

                if btn_crear_ticket_manual:
                    items_parsed = parsear_lineas_productos_manuales(
                        productos_manual_t
                    )
                    if not cliente_manual_t.strip() or not items_parsed:
                        st.warning(
                            "Escribe el nombre del cliente y al menos un producto."
                        )
                    else:
                        cod_m_limpio = codigo_manual_t.strip().upper()
                        nom_m_limpio = cliente_manual_t.strip().upper()
                        if cod_m_limpio:
                            dueno_cod_m = buscar_cliente_en_base(
                                codigo=cod_m_limpio
                            )
                            if (
                                dueno_cod_m
                                and dueno_cod_m["nombre"] != nom_m_limpio
                            ):
                                st.error(
                                    f"El código {cod_m_limpio} ya pertenece exclusivamente a {dueno_cod_m['nombre']}."
                                )
                                st.stop()
                            guardar_cliente_en_base(
                                cod_m_limpio,
                                nom_m_limpio,
                                dia_habitual=dia_manual_t,
                                modalidad_habitual=modalidad_manual_t,
                            )

                        ts_id = int(time.time() * 1000)
                        nuevo_tid = f"manual_{ts_id}"
                        folio_manual = f"M-{str(ts_id)[-4:]}"
                        ahora_iso = datetime.now(timezone.utc).isoformat()
                        nuevo_recibo = {
                            "id": nuevo_tid,
                            "receipt_number": folio_manual,
                            "receipt_date": ahora_iso,
                            "created_at": ahora_iso,
                            "customer_name": nom_m_limpio,
                            "note": nota_manual_t.strip().upper(),
                            "total_money": float(monto_manual_t),
                            "line_items": items_parsed,
                            "es_manual": True,
                        }
                        estado_global["tickets_manuales"].insert(
                            0, nuevo_recibo
                        )
                        estado_global["titulos_personalizados_tickets"][
                            nuevo_tid
                        ] = nom_m_limpio
                        if cod_m_limpio:
                            estado_global["codigos_clientes_tickets"][
                                nuevo_tid
                            ] = cod_m_limpio
                        estado_global["dias_entrega_tickets"][
                            nuevo_tid
                        ] = dia_manual_t
                        estado_global["tipos_entrega_tickets"][
                            nuevo_tid
                        ] = modalidad_manual_t
                        estado_global["paquetes_tickets"][nuevo_tid] = int(
                            paquetes_manual_t
                        )
                        if float(monto_manual_t) > 0:
                            estado_global["montos_manuales_tickets"][
                                nuevo_tid
                            ] = float(monto_manual_t)
                        if nota_manual_t.strip():
                            estado_global["notas_personalizadas_tickets"][
                                nuevo_tid
                            ] = nota_manual_t.strip().upper()
                        estado_global["ultimo_ping_sonido_id"] += 1
                        estado_global["descartar_celebracion_tickets"] = False
                        disparar_sync()
                        st.toast(f"Ticket {folio_manual} creado")
                        st.rerun()

        with st.container(border=True):
            st.markdown("#### Agregar Producto al Tablero")
            with st.form("form_agregar_rapido", clear_on_submit=True):
                col_f1, col_f2, col_f3, col_f4 = st.columns(
                    [0.45, 0.2, 0.17, 0.18], vertical_alignment="bottom"
                )
                with col_f1:
                    nuevo_nombre = st.text_input("Producto:")
                with col_f2:
                    nueva_cant = st.number_input(
                        "Cantidad:", min_value=1, value=1, step=1
                    )
                with col_f3:
                    es_urgente_nuevo = st.checkbox("Urgente", value=False)
                with col_f4:
                    es_infinito_nuevo = st.checkbox("Fijo", value=False)

                submitted = st.form_submit_button(
                    "AGREGAR", use_container_width=True
                )

                if submitted and nuevo_nombre.strip():
                    nombre_clean = nuevo_nombre.strip().upper()
                    previo = estado_global["productos_manuales_global"].get(
                        nombre_clean
                    )
                    if isinstance(previo, dict):
                        cant_acumulada = previo.get("cantidad", 0) + nueva_cant
                        inf_final = (
                            es_infinito_nuevo or previo.get("infinito", False)
                        )
                        urg_final = (
                            es_urgente_nuevo or previo.get("urgente", False)
                        )
                    elif isinstance(previo, (int, float)):
                        cant_acumulada = previo + nueva_cant
                        inf_final = es_infinito_nuevo
                        urg_final = es_urgente_nuevo
                    else:
                        cant_acumulada = nueva_cant
                        inf_final = es_infinito_nuevo
                        urg_final = es_urgente_nuevo

                    estado_global["productos_manuales_global"][
                        nombre_clean
                    ] = {
                        "cantidad": cant_acumulada,
                        "infinito": inf_final,
                        "urgente": urg_final,
                    }
                    if urg_final:
                        estado_global["urgentes_activos"].add(nombre_clean)
                    estado_global["tiempos_creacion_manual"][
                        nombre_clean
                    ] = time.time()
                    estado_global["completados"].discard(nombre_clean)
                    estado_global["cantidades_al_completar"].pop(
                        nombre_clean, None
                    )
                    estado_global["descartar_celebracion"] = False
                    disparar_sync()
                    st.toast("Agregado")
                    st.rerun()

        with st.container(border=True):
            st.markdown("#### Alertas y Días de Entrega")
            st.checkbox(
                "Sonido al recibir nuevo pedido",
                value=estado_global.get("sonido_nuevo_ticket", True),
                key="chk_sonido_nuevo_ticket",
                on_change=toggle_sonido_callback,
            )

            st.markdown(
                "<div style='font-size: 11px; font-weight: 800; color: #9ca3af; margin-top: 6px; margin-bottom: 4px;'>DÍAS DE ENTREGA:</div>",
                unsafe_allow_html=True,
            )
            cols_dias_chk = st.columns(len(TODOS_LOS_DIAS_SEMANA))
            for idx_d, dia_sem in enumerate(TODOS_LOS_DIAS_SEMANA):
                with cols_dias_chk[idx_d]:
                    esta_activo_dia = (
                        dia_sem in estado_global["dias_entrega_activos"]
                    )
                    st.checkbox(
                        dia_sem[:3],
                        value=esta_activo_dia,
                        key=f"chk_dia_activo_{dia_sem}",
                        on_change=toggle_dia_activo_callback,
                        args=(dia_sem,),
                    )

        with st.container(border=True):
            st.markdown("#### Seguridad de Pagos")
            with st.form("form_cambiar_pin_admin", clear_on_submit=True):
                c_pin1, c_pin2 = st.columns(2)
                with c_pin1:
                    pin_actual_in = st.text_input(
                        "Contraseña actual:", type="password"
                    )
                with c_pin2:
                    pin_nuevo_in = st.text_input(
                        "Nueva contraseña:", type="password"
                    )
                btn_cambiar_pin = st.form_submit_button(
                    "ACTUALIZAR CONTRASEÑA", use_container_width=True
                )
                if btn_cambiar_pin:
                    pin_guardado = str(
                        estado_global.get("pin_admin_pagos", "7031")
                    ).strip()
                    if str(pin_actual_in).strip() != pin_guardado:
                        st.error("La contraseña actual no coincide.")
                    elif len(str(pin_nuevo_in).strip()) < 4:
                        st.warning("Usa al menos 4 caracteres.")
                    else:
                        nuevo_p = str(pin_nuevo_in).strip()
                        estado_global["pin_admin_pagos"] = nuevo_p
                        config_guardada["pin_admin_pagos"] = nuevo_p
                        guardar_configuracion_sistema(config_guardada)
                        st.toast("Contraseña actualizada")
                        st.rerun()

        with st.container(border=True):
            st.markdown("#### Notas")
            with st.form("form_agregar_nota", clear_on_submit=True):
                nueva_nota = st.text_input("Nota:")
                btn_add_nota = st.form_submit_button(
                    "PUBLICAR", use_container_width=True
                )

                if btn_add_nota and nueva_nota.strip():
                    estado_global["notas_tablero"].append(
                        nueva_nota.strip().upper()
                    )
                    disparar_sync()
                    st.toast("Publicado")
                    st.rerun()

            if estado_global["notas_tablero"]:
                for idx_nota, texto_nota in enumerate(
                    estado_global["notas_tablero"]
                ):
                    c_n1, c_n2 = st.columns(
                        [0.82, 0.18], vertical_alignment="center"
                    )
                    with c_n1:
                        st.markdown(
                            f"<div style='background:#1f2937; padding:8px 12px; border-radius:8px; font-weight:800; font-size:12.5px; color:#f8fafc;'>NOTA {idx_nota + 1}: {texto_nota}</div>",
                            unsafe_allow_html=True,
                        )
                    with c_n2:
                        if st.button(
                            "QUITAR",
                            key=f"del_nota_{idx_nota}",
                            use_container_width=True,
                        ):
                            estado_global["notas_tablero"].pop(idx_nota)
                            disparar_sync()
                            st.rerun()

        with st.container(border=True):
            st.markdown("#### Columnas")
            col_c1, col_c2 = st.columns(2)
            with col_c1:
                if st.button(
                    "3 COLUMNAS",
                    use_container_width=True,
                    type="primary"
                    if estado_global["num_columnas"] == 3
                    else "secondary",
                ):
                    estado_global["num_columnas"] = 3
                    config_guardada["num_columnas"] = 3
                    guardar_configuracion_sistema(config_guardada)
                    disparar_sync(guardar_disco=False)
                    st.rerun()
            with col_c2:
                if st.button(
                    "4 COLUMNAS",
                    use_container_width=True,
                    type="primary"
                    if estado_global["num_columnas"] == 4
                    else "secondary",
                ):
                    estado_global["num_columnas"] = 4
                    config_guardada["num_columnas"] = 4
                    guardar_configuracion_sistema(config_guardada)
                    disparar_sync(guardar_disco=False)
                    st.rerun()

        with st.container(border=True):
            st.markdown("#### Colaboradores")
            with st.form("form_colaboradores"):
                nuevos_colabs = []
                cols_inputs = st.columns(2)
                for i in range(st.session_state.num_campos_colab):
                    val_actual = (
                        estado_global["colaboradores"][i]
                        if i < len(estado_global["colaboradores"])
                        else ""
                    )
                    with cols_inputs[i % 2]:
                        nombre_c = st.text_input(
                            f"Colaborador {i + 1}",
                            value=val_actual,
                            key=f"colab_in_{i}",
                        )
                        if nombre_c.strip():
                            nuevos_colabs.append(nombre_c.strip().upper())

                btn_guardar_colabs = st.form_submit_button(
                    "GUARDAR", use_container_width=True
                )

                if btn_guardar_colabs:
                    estado_global["colaboradores"] = nuevos_colabs
                    config_guardada["colaboradores"] = nuevos_colabs
                    guardar_configuracion_sistema(config_guardada)
                    disparar_sync(guardar_disco=False)
                    st.toast("Guardado")
                    st.rerun()

            if st.button("MÁS ESPACIOS", use_container_width=True):
                st.session_state.num_campos_colab += 2
                st.rerun()

        with st.container(border=True):
            st.markdown("#### Reinicio")
            col_r1, col_r2 = st.columns(2)
            with col_r1:
                if st.button("REINICIAR TODO", use_container_width=True):
                    borrar_todo()
                    st.rerun()
            with col_r2:
                if st.button(
                    "DESHACER",
                    disabled=(estado_global["respaldo"] is None),
                    use_container_width=True,
                ):
                    restaurar_estado()
                    st.rerun()

    # SECCIÓN 3: TABLERO PRINCIPAL
    else:
        if piezas_totales > 0 and piezas_pendientes == 0:
            if not estado_global.get("descartar_celebracion", False):
                st.markdown(
                    """
                    <div class="full-screen-celebracion">
                        <div style="width: 56px; height: 56px; border-radius: 16px; background: rgba(52, 211, 153, 0.16); display: flex; align-items: center; justify-content: center; margin-bottom: 12px;">
                            <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="#34d399" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                                <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"></path>
                                <polyline points="22 4 12 14.01 9 11.01"></polyline>
                            </svg>
                        </div>
                        <h2 style="color: #34d399; font-weight: 900; font-size: 22px; letter-spacing: 0.8px; text-transform: uppercase; margin: 0 0 8px 0;">¡PEDIDOS TERMINADOS!</h2>
                        <p style="color: #e2e8f0; font-weight: 700; font-size: 14px; line-height: 1.4; max-width: 500px; margin: 0;">
                            Excelente trabajo en equipo, han terminado todos los pedidos de hoy.
                        </p>
                    </div>
                """,
                    unsafe_allow_html=True,
                )

                if st.button(
                    "VER TABLERO",
                    use_container_width=True,
                    type="primary",
                ):
                    estado_global["descartar_celebracion"] = True
                    disparar_sync()
                    st.rerun()

        if (
            piezas_totales == 0
            or piezas_pendientes > 0
            or estado_global.get("descartar_celebracion", False)
        ):
            if not conteo_productos:
                st.markdown(
                    """
                    <div style="text-align:center; padding:45px; background:#121827; border-radius:16px; border: 1px solid rgba(255,255,255,0.08); margin-top:8px;">
                        <h2 style="color:#9ca3af; font-weight:700; font-size: 18px;">Sin pedidos pendientes</h2>
                    </div>
                """,
                    unsafe_allow_html=True,
                )
            else:
                pendientes = []
                terminados = []

                for prod, cant_total in conteo_productos.items():
                    es_infinito = prod in infinitos_activos
                    es_urgente = prod in urgentes_activos
                    if prod in estado_global["completados"]:
                        if es_infinito:
                            terminados.append((prod, "∞", True, es_urgente))
                        else:
                            cant_marcada = estado_global[
                                "cantidades_al_completar"
                            ].get(prod, cant_total)
                            faltantes = cant_total - cant_marcada
                            if faltantes > 0:
                                pendientes.append(
                                    (prod, faltantes, False, es_urgente)
                                )
                            else:
                                terminados.append(
                                    (prod, cant_total, True, es_urgente)
                                )
                    else:
                        if es_infinito:
                            pendientes.append((prod, "∞", False, es_urgente))
                        else:
                            cant_marcada = estado_global[
                                "cantidades_al_completar"
                            ].get(prod, 0)
                            pendientes.append(
                                (
                                    prod,
                                    cant_total - cant_marcada,
                                    False,
                                    es_urgente,
                                )
                            )

                pendientes.sort(
                    key=lambda x: (
                        0 if x[3] else 1,
                        normalizar_texto_orden(x[0]),
                    )
                )
                terminados.sort(key=lambda x: normalizar_texto_orden(x[0]))
                lista_ordenada = pendientes + terminados

                num_cols = estado_global["num_columnas"]
                columnas = st.columns(num_cols)

                for idx, (
                    producto,
                    cantidad_mostrar,
                    esta_completado,
                    es_urgente,
                ) in enumerate(lista_ordenada):
                    col_actual = columnas[idx % num_cols]
                    colab_asignado = estado_global[
                        "asignaciones_productos"
                    ].get(producto, None)

                    with col_actual:
                        tiempo_creacion = estado_global[
                            "tiempos_creacion_manual"
                        ].get(producto, 0)
                        es_nuevo_azul = (
                            ahora_epoch - tiempo_creacion < 180
                        ) and not esta_completado

                        if esta_completado:
                            clase_css = "card-master-completado"
                        elif colab_asignado:
                            clase_css = (
                                "card-master-asignado-urgente"
                                if es_urgente
                                else "card-master-asignado"
                            )
                        elif es_urgente:
                            clase_css = "card-master-urgente"
                        elif es_nuevo_azul:
                            clase_css = "card-master-nuevo-azul"
                        else:
                            clase_css = "card-master-pendiente"

                        prefijo_urg = "🔥 " if (es_urgente and not esta_completado) else ""
                        colab_html = (
                            f'<div class="colab-asignado-txt">{colab_asignado}</div>'
                            if colab_asignado
                            else ""
                        )

                        st.markdown(
                            f"""
                            <div class="card-master-container {clase_css}">
                                <div class="card-content-top">
                                    <div class="card-master-title">{prefijo_urg}{producto}</div>
                                    <div class="card-master-num">{cantidad_mostrar}</div>
                                </div>
                                {colab_html}
                            </div>
                        """,
                            unsafe_allow_html=True,
                        )

                        btn_col1, btn_col2 = st.columns([0.52, 0.48])

                        with btn_col1:
                            opciones_colab = ["NINGUNO"] + estado_global[
                                "colaboradores"
                            ]
                            if (
                                colab_asignado
                                and colab_asignado not in opciones_colab
                            ):
                                opciones_colab.append(colab_asignado)
                            idx_actual = (
                                opciones_colab.index(colab_asignado)
                                if colab_asignado in opciones_colab
                                else 0
                            )

                            st.selectbox(
                                f"Asignar {producto}",
                                options=opciones_colab,
                                index=idx_actual,
                                key=f"select_asignar_{producto}",
                                label_visibility="collapsed",
                                on_change=asignar_colaborador_callback,
                                args=(producto,),
                            )

                        with btn_col2:
                            if esta_completado:
                                if st.button(
                                    "REGRESAR",
                                    key=f"btn_prod_{idx}_{producto}",
                                    use_container_width=True,
                                ):
                                    alternar_estado(
                                        producto, conteo_productos[producto]
                                    )
                                    st.rerun()
                            else:
                                if st.button(
                                    "TERMINAR",
                                    key=f"btn_prod_{idx}_{producto}",
                                    type="primary",
                                    use_container_width=True,
                                ):
                                    alternar_estado(
                                        producto, conteo_productos[producto]
                                    )
                                    st.rerun()

                        st.markdown(
                            "<div style='margin-bottom: 10px;'></div>",
                            unsafe_allow_html=True,
                        )

    st.markdown(
        '<div class="footer-sutil">MOSTACHO BOTANAS · <span>EN LÍNEA</span></div>',
        unsafe_allow_html=True,
    )


renderizar_aplicacion()