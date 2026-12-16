import base64
import json
import os
import re
import threading
import time
import unicodedata
import zoneinfo
from datetime import datetime, timezone
import requests
import streamlit as st
import streamlit.components.v1 as components

# 0. PERSISTENCIA Y CONFIGURACIÓN
CONFIG_FILE = "config_sistema.json"
ESTADO_OPERATIVO_FILE = "estado_operativo.json"
CLIENTES_DB_FILE = "clientes_permanentes.json"

TODOS_LOS_DIAS_SEMANA = [
    "LUNES",
    "MARTES",
    "MIÉRCOLES",
    "JUEVES",
    "VIERNES",
    "SÁBADO",
    "DOMINGO",
]
TZ_MEXICO = zoneinfo.ZoneInfo("America/Mexico_City")

ABREV_DIAS = {
    "LUNES": "LUN",
    "MARTES": "MAR",
    "MIÉRCOLES": "MIÉ",
    "JUEVES": "JUE",
    "VIERNES": "VIE",
    "SÁBADO": "SÁB",
    "DOMINGO": "DOM",
}

ESTILOS_DIAS = {
    "LUNES": ("#2563eb", "#60a5fa"),
    "MARTES": ("#0d9488", "#2dd4bf"),
    "MIÉRCOLES": ("#0284c7", "#38bdf8"),
    "JUEVES": ("#7c3aed", "#c084fc"),
    "VIERNES": ("#d97706", "#fbbf24"),
    "SÁBADO": ("#db2777", "#f472b6"),
    "DOMINGO": ("#4f46e5", "#818cf8"),
}


def obtener_dia_semana_actual_mx():
    idx = datetime.now(TZ_MEXICO).weekday()
    return TODOS_LOS_DIAS_SEMANA[idx]


def cargar_clientes_permanentes_disco(clientes_fallback=None):
    lista_raw = []
    if os.path.exists(CLIENTES_DB_FILE):
        try:
            with open(CLIENTES_DB_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    lista_raw = data
        except Exception:
            pass
    if not lista_raw and isinstance(clientes_fallback, list) and clientes_fallback:
        lista_raw = clientes_fallback

    unicos_por_codigo = {}
    for c in lista_raw:
        if not isinstance(c, dict):
            continue
        cod = str(c.get("codigo", "")).strip().upper()
        nom = str(c.get("nombre", "")).strip().upper()
        if not cod or not nom:
            continue
        dia_h = str(c.get("dia_habitual", "")).strip().upper()
        mod_h = str(c.get("modalidad_habitual", "PEDIDO EN RUTA")).strip().upper()
        unicos_por_codigo[cod] = {
            "codigo": cod,
            "nombre": nom,
            "dia_habitual": dia_h if dia_h in TODOS_LOS_DIAS_SEMANA else "",
            "modalidad_habitual": (
                "PASAR A RECOGER"
                if mod_h in ("ENTREGA LOCAL", "PASAR A RECOGER")
                else "PEDIDO EN RUTA"
            ),
        }

    resultado = sorted(unicos_por_codigo.values(), key=lambda x: x["nombre"])
    if resultado and not os.path.exists(CLIENTES_DB_FILE):
        guardar_clientes_permanentes_disco(resultado)
    return resultado


def guardar_clientes_permanentes_disco(lista_clientes):
    try:
        tmp_file = f"{CLIENTES_DB_FILE}.tmp"
        with open(tmp_file, "w", encoding="utf-8") as f:
            json.dump(lista_clientes, f, ensure_ascii=False, indent=2)
        os.replace(tmp_file, CLIENTES_DB_FILE)
    except Exception:
        pass


def cargar_configuracion_sistema():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if (
                    "dias_entrega_activos" not in data
                    or not data["dias_entrega_activos"]
                ):
                    data["dias_entrega_activos"] = [
                        "MIÉRCOLES",
                        "JUEVES",
                        "VIERNES",
                    ]
                if "sonido_nuevo_ticket" not in data:
                    data["sonido_nuevo_ticket"] = True
                data["clientes_base"] = cargar_clientes_permanentes_disco(
                    data.get("clientes_base", [])
                )
                if "pin_admin_pagos" not in data or not str(
                    data["pin_admin_pagos"]
                ).strip():
                    data["pin_admin_pagos"] = "7031"
                return data
        except Exception:
            pass
    return {
        "colaboradores": [
            "XOCHITL",
            "WENDY",
            "MONICA",
            "SOCORRO",
            "MARIA",
            "FATIMA",
            "MELISSA",
        ],
        "num_columnas": 5,
        "dias_entrega_activos": ["MIÉRCOLES", "JUEVES", "VIERNES"],
        "sonido_nuevo_ticket": True,
        "clientes_base": cargar_clientes_permanentes_disco([]),
        "pin_admin_pagos": "7031",
    }


def guardar_configuracion_sistema(data):
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=4)
    except Exception:
        pass


def cargar_estado_operativo_disco():
    if os.path.exists(ESTADO_OPERATIVO_FILE):
        try:
            with open(ESTADO_OPERATIVO_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def guardar_estado_operativo_disco(estado):
    lock = estado.get("_lock")
    if lock:
        lock.acquire()
    try:
        corte_utc = estado.get("hora_corte_utc")
        corte_iso = (
            corte_utc.isoformat() if isinstance(corte_utc, datetime) else None
        )
        payload = {
            "completados": list(estado.get("completados", set())),
            "cantidades_al_completar": estado.get(
                "cantidades_al_completar", {}
            ),
            "notas_tablero": estado.get("notas_tablero", []),
            "productos_manuales_global": estado.get(
                "productos_manuales_global", {}
            ),
            "tickets_manuales": estado.get("tickets_manuales", []),
            "tickets_archivados_pagos": estado.get(
                "tickets_archivados_pagos", []
            ),
            "tickets_fijados": list(estado.get("tickets_fijados", set())),
            "paquetes_tickets": estado.get("paquetes_tickets", {}),
            "paquetes_cargados_tickets": estado.get(
                "paquetes_cargados_tickets", {}
            ),
            "paquetes_entregados_tickets": estado.get(
                "paquetes_entregados_tickets", {}
            ),
            "codigos_clientes_tickets": estado.get(
                "codigos_clientes_tickets", {}
            ),
            "entregas_ruta_tickets": list(
                estado.get("entregas_ruta_tickets", set())
            ),
            "pagos_ruta_tickets": list(estado.get("pagos_ruta_tickets", set())),
            "abonos_ruta_tickets": estado.get("abonos_ruta_tickets", {}),
            "montos_manuales_tickets": estado.get(
                "montos_manuales_tickets", {}
            ),
            "orden_ruta_tickets": estado.get("orden_ruta_tickets", []),
            "tickets_escaneados_ruta": list(
                estado.get("tickets_escaneados_ruta", set())
            ),
            "asignaciones_productos": estado.get("asignaciones_productos", {}),
            "ranking_colaboradores": estado.get("ranking_colaboradores", {}),
            "urgentes_activos": list(estado.get("urgentes_activos", set())),
            "tickets_completados_items": list(
                estado.get("tickets_completados_items", set())
            ),
            "titulos_personalizados_tickets": estado.get(
                "titulos_personalizados_tickets", {}
            ),
            "notas_personalizadas_tickets": estado.get(
                "notas_personalizadas_tickets", {}
            ),
            "dias_entrega_tickets": estado.get("dias_entrega_tickets", {}),
            "tipos_entrega_tickets": estado.get("tipos_entrega_tickets", {}),
            "hora_corte_utc_iso": corte_iso,
            "candado_corte_activo": estado.get("candado_corte_activo", False),
            "descartar_celebracion": estado.get("descartar_celebracion", False),
            "descartar_celebracion_tickets": estado.get(
                "descartar_celebracion_tickets", False
            ),
            "tiempos_creacion_manual": estado.get(
                "tiempos_creacion_manual", {}
            ),
            "cantidades_previas_productos": estado.get(
                "cantidades_previas_productos", {}
            ),
        }
        tmp_file = f"{ESTADO_OPERATIVO_FILE}.tmp"
        with open(tmp_file, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        os.replace(tmp_file, ESTADO_OPERATIVO_FILE)
    except Exception:
        pass
    finally:
        if lock:
            lock.release()


config_guardada = cargar_configuracion_sistema()

# 1. CONFIGURACIÓN DE PÁGINA
st.set_page_config(
    page_title="Tablero Mostacho",
    page_icon="logo.png" if os.path.exists("logo.png") else "⚡",
    layout="wide",
    initial_sidebar_state="collapsed",
)

LOYVERSE_TOKEN = st.secrets.get(
    "LOYVERSE_TOKEN", "13d9288fbc264fb88a8112094407486a"
)
HEADERS_LOYVERSE = {
    "Authorization": f"Bearer {LOYVERSE_TOKEN}",
    "Content-Type": "application/json",
}


def obtener_base64_imagen(ruta_imagen):
    if os.path.exists(ruta_imagen):
        with open(ruta_imagen, "rb") as image_file:
            encoded_string = base64.b64encode(image_file.read()).decode()
            return f"data:image/png;base64,{encoded_string}"
    return "https://via.placeholder.com/150/ff4b4b/ffffff?text=LOGO"


LOGO_URL = obtener_base64_imagen("logo.png")


# 2. ESTADO GLOBAL
@st.cache_resource
def obtener_estado_global():
    op = cargar_estado_operativo_disco()
    ahora_mx_init = datetime.now(TZ_MEXICO)
    corte_default = ahora_mx_init.replace(
        hour=0, minute=0, second=0, microsecond=0
    ).astimezone(timezone.utc)
    corte_iso = op.get("hora_corte_utc_iso")
    if corte_iso:
        try:
            dt_loaded = datetime.fromisoformat(corte_iso)
            if dt_loaded.tzinfo is None:
                dt_loaded = dt_loaded.replace(tzinfo=timezone.utc)
            corte_default = dt_loaded.astimezone(timezone.utc)
        except Exception:
            pass

    clientes_persistentes = cargar_clientes_permanentes_disco(
        config_guardada.get("clientes_base", [])
    )

    cols_saved = int(config_guardada.get("num_columnas", 5))
    cols_saved = max(1, min(6, cols_saved))

    return {
        "_lock": threading.Lock(),
        "completados": set(op.get("completados", [])),
        "cantidades_al_completar": op.get("cantidades_al_completar", {}),
        "notas_tablero": op.get("notas_tablero", []),
        "productos_manuales_global": op.get("productos_manuales_global", {}),
        "tickets_manuales": op.get("tickets_manuales", []),
        "tickets_archivados_pagos": op.get("tickets_archivados_pagos", []),
        "tickets_fijados": set(op.get("tickets_fijados", [])),
        "paquetes_tickets": op.get("paquetes_tickets", {}),
        "paquetes_cargados_tickets": op.get("paquetes_cargados_tickets", {}),
        "paquetes_entregados_tickets": op.get(
            "paquetes_entregados_tickets", {}
        ),
        "codigos_clientes_tickets": op.get("codigos_clientes_tickets", {}),
        "entregas_ruta_tickets": set(op.get("entregas_ruta_tickets", [])),
        "pagos_ruta_tickets": set(op.get("pagos_ruta_tickets", [])),
        "abonos_ruta_tickets": op.get("abonos_ruta_tickets", {}),
        "montos_manuales_tickets": op.get("montos_manuales_tickets", {}),
        "orden_ruta_tickets": op.get("orden_ruta_tickets", []),
        "tickets_escaneados_ruta": set(op.get("tickets_escaneados_ruta", [])),
        "colaboradores": config_guardada.get(
            "colaboradores",
            [
                "COLABORADOR 1",
                "COLABORADOR 2",
                "COLABORADOR 3",
                "COLABORADOR 4",
                "COLABORADOR 5",
                "COLABORADOR 6",
            ],
        ),
        "clientes_base": clientes_persistentes,
        "pin_admin_pagos": str(
            config_guardada.get("pin_admin_pagos", "7031")
        ).strip()
        or "7031",
        "num_columnas": cols_saved,
        "dias_entrega_activos": config_guardada.get(
            "dias_entrega_activos", ["MIÉRCOLES", "JUEVES", "VIERNES"]
        ),
        "sonido_nuevo_ticket": config_guardada.get("sonido_nuevo_ticket", True),
        "asignaciones_productos": op.get("asignaciones_productos", {}),
        "ranking_colaboradores": op.get("ranking_colaboradores", {}),
        "urgentes_activos": set(op.get("urgentes_activos", [])),
        "tickets_completados_items": set(
            op.get("tickets_completados_items", [])
        ),
        "titulos_personalizados_tickets": op.get(
            "titulos_personalizados_tickets", {}
        ),
        "notas_personalizadas_tickets": op.get(
            "notas_personalizadas_tickets", {}
        ),
        "dias_entrega_tickets": op.get("dias_entrega_tickets", {}),
        "tipos_entrega_tickets": op.get("tipos_entrega_tickets", {}),
        "hora_corte_utc": corte_default,
        "candado_corte_activo": op.get("candado_corte_activo", False),
        "respaldo": None,
        "descartar_celebracion": op.get("descartar_celebracion", False),
        "descartar_celebracion_tickets": op.get(
            "descartar_celebracion_tickets", False
        ),
        "tiempos_creacion_manual": op.get("tiempos_creacion_manual", {}),
        "cantidades_previas_productos": op.get(
            "cantidades_previas_productos", {}
        ),
        "ids_recibos_conocidos": None,
        "ultimo_ping_sonido_id": 0,
        "version_sync": 0,
    }


estado_global = obtener_estado_global()
for k_def, v_def in [
    ("_lock", threading.Lock()),
    ("tickets_manuales", []),
    ("tickets_archivados_pagos", []),
    ("tickets_fijados", set()),
    ("paquetes_tickets", {}),
    ("paquetes_cargados_tickets", {}),
    ("paquetes_entregados_tickets", {}),
    ("codigos_clientes_tickets", {}),
    (
        "clientes_base",
        cargar_clientes_permanentes_disco(
            config_guardada.get("clientes_base", [])
        ),
    ),
    (
        "pin_admin_pagos",
        str(config_guardada.get("pin_admin_pagos", "7031")).strip() or "7031",
    ),
    ("entregas_ruta_tickets", set()),
    ("pagos_ruta_tickets", set()),
    ("abonos_ruta_tickets", {}),
    ("montos_manuales_tickets", {}),
    ("orden_ruta_tickets", []),
    ("tickets_escaneados_ruta", set()),
    ("ranking_colaboradores", {}),
    ("tipos_entrega_tickets", {}),
    ("notas_personalizadas_tickets", {}),
    ("descartar_celebracion_tickets", False),
    ("sonido_nuevo_ticket", config_guardada.get("sonido_nuevo_ticket", True)),
    ("ids_recibos_conocidos", None),
    ("ultimo_ping_sonido_id", 0),
]:
    if k_def not in estado_global:
        estado_global[k_def] = v_def

# 2A. NAVEGACIÓN Y QUERY PARAMS
VISTAS_VALIDAS = {"TABLERO", "TICKETS", "AJUSTES"}
SUBTABS_TICKETS_VALIDAS = {"GESTION", "RUTA", "PAGOS"}

vista_url = str(st.query_params.get("vista", "")).upper()
if vista_url in VISTAS_VALIDAS:
    st.session_state.vista_local = vista_url
elif "vista_local" not in st.session_state:
    st.session_state.vista_local = "TABLERO"

subtab_url = str(st.query_params.get("subtab", "")).upper()
if subtab_url in SUBTABS_TICKETS_VALIDAS:
    st.session_state.subtab_tickets_local = subtab_url
elif "subtab_tickets_local" not in st.session_state:
    st.session_state.subtab_tickets_local = "GESTION"

if "pagos_admin_desbloqueado" not in st.session_state:
    st.session_state.pagos_admin_desbloqueado = False

if "scanner_modal_config" not in st.session_state:
    st.session_state.scanner_modal_config = None

if "pedido_enfocado_escaner" not in st.session_state:
    st.session_state.pedido_enfocado_escaner = None

if "cliente_editando_codigo" not in st.session_state:
    st.session_state.cliente_editando_codigo = None

if "ultimo_ts_scan_procesado" not in st.session_state:
    st.session_state.ultimo_ts_scan_procesado = 0


def cambiar_vista_principal(nueva_vista):
    if nueva_vista in VISTAS_VALIDAS:
        st.session_state.scanner_modal_config = None
        st.session_state.vista_local = nueva_vista
        st.query_params["vista"] = nueva_vista
        if nueva_vista == "TICKETS":
            st.query_params["subtab"] = st.session_state.get(
                "subtab_tickets_local", "GESTION"
            )


def cambiar_subtab_tickets(nueva_subtab):
    if nueva_subtab in SUBTABS_TICKETS_VALIDAS:
        st.session_state.scanner_modal_config = None
        st.session_state.vista_local = "TICKETS"
        st.session_state.subtab_tickets_local = nueva_subtab
        st.query_params["vista"] = "TICKETS"
        st.query_params["subtab"] = nueva_subtab


if "ultimo_sonido_reproducido_local" not in st.session_state:
    st.session_state.ultimo_sonido_reproducido_local = estado_global.get(
        "ultimo_ping_sonido_id", 0
    )


def disparar_sync(guardar_disco=True):
    estado_global["version_sync"] += 1
    if guardar_disco:
        guardar_estado_operativo_disco(estado_global)


# 2B. SOPORTE OFFLINE Y CÁMARA DE CÓDIGO DE BARRAS
def inyectar_soporte_offline_y_camara():
    script_core = """
    <script>
    (function() {
        const parentDoc = window.parent.document;
        const parentWin = window.parent;
        const STORAGE_KEY = 'mostacho_kds_offline_queue_v1';

        const oldBanner = parentDoc.getElementById('kds-offline-banner');
        if (oldBanner) oldBanner.remove();

        parentWin.kdsGetQueue = function() {
            try {
                return JSON.parse(parentWin.localStorage.getItem(STORAGE_KEY) || '[]');
            } catch (e) {
                return [];
            }
        };

        parentWin.kdsSaveAction = function(accion) {
            const queue = parentWin.kdsGetQueue();
            queue.push({
                ...accion,
                ts: new Date().toISOString()
            });
            parentWin.localStorage.setItem(STORAGE_KEY, JSON.stringify(queue));
            parentWin.kdsUpdateUI();
        };

        parentWin.kdsSyncQueue = function() {
            if (parentWin._kdsSyncingInProgress) return;
            const queue = parentWin.kdsGetQueue();
            if (queue.length === 0 || !parentWin.navigator.onLine) return;

            parentWin._kdsSyncingInProgress = true;
            const payload = encodeURIComponent(JSON.stringify(queue));
            parentWin.localStorage.removeItem(STORAGE_KEY);

            const url = new URL(parentWin.location.href);
            url.searchParams.set('kds_offline_sync', payload);
            parentWin.location.href = url.toString();
        };

        parentWin.kdsUpdateUI = function() {
            const queue = parentWin.kdsGetQueue();
            const isOnline = parentWin.navigator.onLine;
            const fabDot = parentDoc.getElementById('kds-fab-net-dot');
            const fabTxt = parentDoc.getElementById('kds-fab-net-txt');

            if (isOnline && queue.length > 0) {
                if (fabDot) {
                    fabDot.style.backgroundColor = '#fbbf24';
                }
                if (fabTxt) {
                    fabTxt.innerText = 'SYNC (' + queue.length + ')';
                    fabTxt.style.color = '#fde68a';
                }
                parentWin.kdsSyncQueue();
                return;
            }

            if (fabDot && fabTxt) {
                if (isOnline) {
                    fabDot.style.backgroundColor = '#22c55e';
                    fabTxt.innerText = 'ONLINE';
                    fabTxt.style.color = '#bbf7d0';
                } else {
                    fabDot.style.backgroundColor = '#ef4444';
                    fabTxt.innerText = queue.length > 0 ? ('OFFLINE (' + queue.length + ')') : 'OFFLINE';
                    fabTxt.style.color = '#fecaca';
                }
            }
        };

        if (!parentWin._kdsOfflineClickAttached) {
            parentDoc.addEventListener('click', function(e) {
                if (!parentWin.navigator.onLine) {
                    const btn = e.target.closest('button');
                    if (!btn) return;

                    const elemContainer = btn.closest('div.element-container');
                    const prevContainer = elemContainer ? elemContainer.previousElementSibling : null;
                    const marker = prevContainer ? prevContainer.querySelector('[data-kds-offline-action]') : null;

                    if (marker) {
                        e.preventDefault();
                        e.stopPropagation();

                        const actionType = marker.getAttribute('data-kds-offline-action');
                        const actionTarget = marker.getAttribute('data-kds-offline-target');

                        if (actionType === 'toggle_ticket_item') {
                            const yaTachado = btn.dataset.offlineToggled === '1';
                            if (!yaTachado) {
                                btn.dataset.offlineToggled = '1';
                                btn.style.setProperty('background-color', '#10b981', 'important');
                                btn.style.setProperty('background', '#10b981', 'important');
                                btn.style.setProperty('opacity', '0.88', 'important');
                                const pTag = btn.querySelector('p');
                                if (pTag) {
                                    pTag.style.setProperty('text-decoration', 'line-through', 'important');
                                    pTag.style.setProperty('text-decoration-thickness', '2.5px', 'important');
                                }
                            } else {
                                btn.dataset.offlineToggled = '0';
                                btn.style.setProperty('background-color', '#dc2626', 'important');
                                btn.style.setProperty('background', '#dc2626', 'important');
                                btn.style.setProperty('opacity', '1', 'important');
                                const pTag = btn.querySelector('p');
                                if (pTag) {
                                    pTag.style.setProperty('text-decoration', 'none', 'important');
                                }
                            }
                        }

                        parentWin.kdsSaveAction({
                            action: actionType,
                            target: actionTarget
                        });
                    }
                }
            }, true);
            parentWin._kdsOfflineClickAttached = true;
        }

        if (!parentWin._kdsNetListenersAttached) {
            parentWin.addEventListener('online', parentWin.kdsUpdateUI);
            parentWin.addEventListener('offline', parentWin.kdsUpdateUI);
            parentWin._kdsNetListenersAttached = true;
        }

        parentWin.kdsUpdateUI();
        setTimeout(parentWin.kdsUpdateUI, 250);
    })();
    </script>
    """
    components.html(script_core, height=0, width=0)


def renderizar_visor_camara_barcode(modo_scan, ticket_id_fijo="", titulo_ctx=""):
    etiqueta_modo = {
        "CARGAR_A_RUTA": (
            f"SUBIR A RUTA · {titulo_ctx}"
            if titulo_ctx
            else "ESCANEAR A RUTA"
        ),
        "ENTREGAR": "ESCANEAR EN RUTA",
    }.get(modo_scan, "ESCÁNER")

    html_cam = f"""
    <!DOCTYPE html>
    <html>
    <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <script src="https://unpkg.com/html5-qrcode@2.3.8/html5-qrcode.min.js"></script>
    <style>
        * {{ box-sizing: border-box; font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; }}
        html, body {{
            margin: 0; padding: 0; width: 100%; background: transparent;
        }}
        .cam-shell {{
            width: 100%; padding: 12px; background: #091326; color: #f8fafc;
            border-radius: 16px;
        }}
        .top-bar {{
            display: flex; justify-content: space-between; align-items: center;
            margin-bottom: 10px; gap: 8px; flex-wrap: wrap;
        }}
        .badge-mode {{
            background: #0077ed; color: #ffffff; font-weight: 900; font-size: 11px;
            padding: 4px 10px; border-radius: 999px; letter-spacing: 0.4px;
            text-transform: uppercase;
        }}
        .status-txt {{
            font-size: 12px; font-weight: 800; color: #bae6fd;
        }}
        #reader {{
            width: 100% !important;
            max-width: 100% !important;
            margin: 0 auto;
            border-radius: 12px;
            overflow: hidden;
            background: #000000;
            min-height: 290px;
        }}
        #reader video {{
            width: 100% !important;
            height: 290px !important;
            object-fit: cover !important;
            border-radius: 10px !important;
            display: block !important;
        }}
        #reader__scan_region {{
            width: 100% !important;
            min-height: 290px !important;
        }}
        #reader__dashboard {{
            display: none !important;
        }}
        .manual-row {{
            display: flex; gap: 8px; margin-top: 10px; width: 100%;
        }}
        .manual-row input {{
            flex: 1; padding: 10px 12px; border-radius: 10px; border: none;
            background: #0f172a; color: #ffffff; font-weight: 800; font-size: 14px;
            text-transform: uppercase; outline: none;
        }}
        .btn-ok {{
            background: #0077ed; color: #ffffff; border: none;
            padding: 10px 18px; border-radius: 10px; font-weight: 900; font-size: 13px; cursor: pointer;
        }}
        .btn-close {{
            background: #dc2626; color: #ffffff; border: none;
            padding: 6px 16px; border-radius: 9px; font-weight: 900; font-size: 11px; cursor: pointer;
        }}
    </style>
    </head>
    <body>
        <div class="cam-shell">
            <div class="top-bar">
                <span class="badge-mode">{etiqueta_modo}</span>
                <span id="cam-status" class="status-txt">Iniciando cámara...</span>
                <button type="button" class="btn-close" onclick="cerrarEscaner()">CERRAR</button>
            </div>
            <div id="reader"></div>
            <div class="manual-row">
                <input type="text" id="inp-manual-code" placeholder="Escribir código manualmente" autocomplete="off" />
                <button type="button" class="btn-ok" onclick="enviarCodigoManual()">OK</button>
            </div>
        </div>

        <script>
        const MODO_SCAN = {json.dumps(modo_scan)};
        const TICKET_ID_FIJO = {json.dumps(ticket_id_fijo)};
        let yaDetectado = false;
        let html5QrObj = null;

        function beepConfirmacionScan() {{
            try {{
                const AudioCtx = window.AudioContext || window.webkitAudioContext;
                if (!AudioCtx) return;
                const ctx = new AudioCtx();
                if (ctx.state === 'suspended') {{ ctx.resume(); }}
                const now = ctx.currentTime;
                const tonos = [987.77, 1318.51];
                tonos.forEach((freq, i) => {{
                    const osc = ctx.createOscillator();
                    const gain = ctx.createGain();
                    osc.type = 'triangle';
                    osc.frequency.setValueAtTime(freq, now + i * 0.11);
                    gain.gain.setValueAtTime(0.001, now + i * 0.11);
                    gain.gain.exponentialRampToValueAtTime(0.45, now + i * 0.11 + 0.02);
                    gain.gain.exponentialRampToValueAtTime(0.001, now + i * 0.11 + 0.18);
                    osc.connect(gain);
                    gain.connect(ctx.destination);
                    osc.start(now + i * 0.11);
                    osc.stop(now + i * 0.11 + 0.2);
                }});
            }} catch (e) {{}}
        }}

        function detenerCamara() {{
            try {{
                if (html5QrObj && html5QrObj.isScanning) {{
                    html5QrObj.stop().catch(() => {{}});
                }}
            }} catch (e) {{}}
        }}

        function enviarResultado(codigo) {{
            const limpio = String(codigo || '').trim().toUpperCase();
            if (!limpio || yaDetectado) return;
            yaDetectado = true;
            beepConfirmacionScan();
            document.getElementById('cam-status').innerText = '✓ ESCANEADO: ' + limpio;
            document.getElementById('cam-status').style.color = '#34d399';
            detenerCamara();

            setTimeout(() => {{
                const payload = JSON.stringify({{
                    code: limpio,
                    mode: MODO_SCAN,
                    ticket_id: TICKET_ID_FIJO,
                    ts: Date.now()
                }});
                const parentWin = window.parent;
                const url = new URL(parentWin.location.href);
                url.searchParams.set('kds_scan_event', payload);
                parentWin.location.href = url.toString();
            }}, 200);
        }}

        function cerrarEscaner() {{
            detenerCamara();
            const parentWin = window.parent;
            const url = new URL(parentWin.location.href);
            url.searchParams.set('kds_scan_close', '1');
            parentWin.location.href = url.toString();
        }}

        function enviarCodigoManual() {{
            const val = document.getElementById('inp-manual-code').value;
            enviarResultado(val);
        }}

        document.getElementById('inp-manual-code').addEventListener('keydown', function(e) {{
            if (e.key === 'Enter') {{
                e.preventDefault();
                enviarCodigoManual();
            }}
        }});

        function iniciarCamara() {{
            const statusEl = document.getElementById('cam-status');
            if (typeof Html5Qrcode === 'undefined') {{
                statusEl.innerText = 'Usa el campo manual o pistolea el código';
                return;
            }}
            html5QrObj = new Html5Qrcode("reader", {{
                experimentalFeatures: {{ useBarCodeDetectorIfSupported: true }}
            }});
            const config = {{
                fps: 15,
                qrbox: function(viewfinderWidth, viewfinderHeight) {{
                    const w = Math.max(200, Math.floor(viewfinderWidth * 0.84));
                    const h = Math.max(120, Math.floor(viewfinderHeight * 0.56));
                    return {{ width: w, height: h }};
                }}
            }};
            html5QrObj.start(
                {{ facingMode: "environment" }},
                config,
                (decodedText) => {{ enviarResultado(decodedText); }},
                () => {{}}
            ).then(() => {{
                statusEl.innerText = 'Apunta al código de barras o QR';
            }}).catch((err) => {{
                statusEl.innerText = 'Cámara no disponible · Usa lectura manual';
            }});
        }}

        setTimeout(iniciarCamara, 120);
        </script>
    </body>
    </html>
    """
    components.html(html_cam, height=430, scrolling=False)


@st.dialog("ESCÁNER DE CÓDIGO", width="large")
def mostrar_popup_camara_escaner(modo_scan, ticket_id_fijo="", titulo_ctx=""):
    renderizar_visor_camara_barcode(
        modo_scan,
        ticket_id_fijo=ticket_id_fijo,
        titulo_ctx=titulo_ctx,
    )
    st.markdown(
        """
        <style>
        div.element-container:has(.btn-modal-ok-verde-anchor) {
            display: none !important;
            height: 0 !important;
            margin: 0 !important;
        }
        div.element-container:has(.btn-modal-ok-verde-anchor) + div.element-container button {
            background: #10b981 !important;
            background-color: #10b981 !important;
            color: #ffffff !important;
            border: none !important;
            border-radius: 12px !important;
            height: 46px !important;
            min-height: 46px !important;
            font-size: 16px !important;
            font-weight: 900 !important;
            box-shadow: none !important;
        }
        div.element-container:has(.btn-modal-ok-verde-anchor) + div.element-container button p {
            color: #ffffff !important;
            font-size: 16px !important;
            font-weight: 900 !important;
        }
        </style>
        <div class="btn-modal-ok-verde-anchor"></div>
        """,
        unsafe_allow_html=True,
    )
    if st.button(
        "LISTO",
        key=f"btn_cerrar_modal_cam_{modo_scan}_{ticket_id_fijo}",
        use_container_width=True,
    ):
        st.session_state.scanner_modal_config = None
        st.rerun()


def procesar_sincronizacion_offline():
    if "kds_offline_sync" in st.query_params:
        try:
            raw_payload = st.query_params["kds_offline_sync"]
            acciones = json.loads(raw_payload)
            if isinstance(acciones, list) and acciones:
                for act in acciones:
                    tipo = act.get("action")
                    target = act.get("target")
                    if not target:
                        continue
                    if tipo == "toggle_ticket_item":
                        if (
                            target
                            in estado_global["tickets_completados_items"]
                        ):
                            estado_global["tickets_completados_items"].discard(
                                target
                            )
                        else:
                            estado_global["tickets_completados_items"].add(
                                target
                            )
                        estado_global["descartar_celebracion_tickets"] = False
                    elif tipo == "toggle_pin_ticket":
                        if target in estado_global["tickets_fijados"]:
                            estado_global["tickets_fijados"].discard(target)
                        else:
                            estado_global["tickets_fijados"].add(target)
                    elif tipo == "cycle_paquetes_ticket":
                        actual = int(
                            estado_global["paquetes_tickets"].get(target, 1)
                        )
                        estado_global["paquetes_tickets"][target] = (
                            1 if actual >= 6 else actual + 1
                        )
                    elif tipo == "toggle_entrega_ruta":
                        if target in estado_global["entregas_ruta_tickets"]:
                            estado_global["entregas_ruta_tickets"].discard(
                                target
                            )
                        else:
                            estado_global["entregas_ruta_tickets"].add(target)
                    elif tipo == "toggle_pago_ruta":
                        if target in estado_global["pagos_ruta_tickets"]:
                            estado_global["pagos_ruta_tickets"].discard(target)
                        else:
                            estado_global["pagos_ruta_tickets"].add(target)

                disparar_sync()
                st.toast(f"Sincronizados {len(acciones)} cambios offline")
        except Exception as e:
            st.toast(f"Error sincronizando cola offline: {e}")
        finally:
            del st.query_params["kds_offline_sync"]
            st.rerun()


procesar_sincronizacion_offline()
inyectar_soporte_offline_y_camara()


def obtener_clave_unica_ticket(recibo, idx_fallback):
    if recibo.get("id"):
        return str(recibo["id"])
    if recibo.get("receipt_number"):
        return f"num_{recibo['receipt_number']}"
    return f"idx_{idx_fallback}"


def parsear_fecha_recibo_utc(recibo):
    for campo in ("created_at", "receipt_date"):
        fecha_str = recibo.get(campo)
        if not fecha_str:
            continue
        try:
            dt = datetime.fromisoformat(str(fecha_str).replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except Exception:
            continue
    return None


def parsear_lineas_productos_manuales(texto_lineas):
    items = []
    for raw_line in texto_lineas.splitlines():
        linea = raw_line.strip()
        if not linea:
            continue
        m = re.match(r"^(\d+(?:\.\d+)?)\s*[xX*]?\s+(.+)$", linea)
        if m:
            cant = float(m.group(1))
            cant = int(cant) if cant.is_integer() else cant
            nombre = m.group(2).strip().upper()
        else:
            cant = 1
            nombre = linea.upper()
        if nombre and cant > 0:
            items.append(
                {"item_name": nombre, "quantity": cant, "variant_name": ""}
            )
    return items


# 2C. CLIENTES FRECUENTES (CÓDIGO EXCLUSIVO Y PERMANENTE) Y ESCÁNER
def buscar_cliente_en_base(codigo=None, nombre=None):
    clientes = estado_global.get("clientes_base", [])
    cod_clean = str(codigo or "").strip().upper()
    nom_clean = str(nombre or "").strip().upper()
    if cod_clean:
        for c in clientes:
            if str(c.get("codigo", "")).strip().upper() == cod_clean:
                return c
    if nom_clean:
        for c in clientes:
            if str(c.get("nombre", "")).strip().upper() == nom_clean:
                return c
    return None


def guardar_cliente_en_base(
    codigo,
    nombre,
    dia_habitual="",
    modalidad_habitual="PEDIDO EN RUTA",
    codigo_anterior=None,
    permitir_reasignar_codigo=False,
):
    cod_u = str(codigo or "").strip().upper()
    nom_u = str(nombre or "").strip().upper()
    cod_prev_u = str(codigo_anterior or "").strip().upper()

    if not cod_u or not nom_u:
        return False, "Ingresa código y nombre del cliente."

    clientes = [dict(c) for c in estado_global.get("clientes_base", [])]

    for c in clientes:
        c_cod = str(c.get("codigo", "")).strip().upper()
        c_nom = str(c.get("nombre", "")).strip().upper()
        if c_cod == cod_u and c_cod != cod_prev_u and c_nom != nom_u:
            if not permitir_reasignar_codigo:
                return (
                    False,
                    f"El código {cod_u} ya es exclusivo de {c_nom}.",
                )

    clientes_filtrados = []
    for c in clientes:
        c_cod = str(c.get("codigo", "")).strip().upper()
        if cod_prev_u and c_cod == cod_prev_u:
            continue
        if c_cod == cod_u:
            continue
        clientes_filtrados.append(c)

    dia_ok = dia_habitual if dia_habitual in TODOS_LOS_DIAS_SEMANA else ""
    mod_ok = (
        "PASAR A RECOGER"
        if modalidad_habitual in ("ENTREGA LOCAL", "PASAR A RECOGER")
        else "PEDIDO EN RUTA"
    )

    clientes_filtrados.append({
        "codigo": cod_u,
        "nombre": nom_u,
        "dia_habitual": dia_ok,
        "modalidad_habitual": mod_ok,
    })
    clientes_filtrados.sort(key=lambda x: x.get("nombre", ""))

    for tid_k, nom_t in list(
        estado_global["titulos_personalizados_tickets"].items()
    ):
        cod_t = estado_global["codigos_clientes_tickets"].get(tid_k, "")
        if (
            (cod_prev_u and cod_t == cod_prev_u)
            or cod_t == cod_u
            or nom_t == nom_u
        ):
            estado_global["titulos_personalizados_tickets"][tid_k] = nom_u
            estado_global["codigos_clientes_tickets"][tid_k] = cod_u

    estado_global["clientes_base"] = clientes_filtrados
    guardar_clientes_permanentes_disco(clientes_filtrados)
    config_guardada["clientes_base"] = clientes_filtrados
    guardar_configuracion_sistema(config_guardada)
    disparar_sync(guardar_disco=True)
    return True, f"Cliente {nom_u} vinculado al código {cod_u}."


def eliminar_cliente_de_base(codigo):
    cod_u = str(codigo or "").strip().upper()
    clientes = [
        c
        for c in estado_global.get("clientes_base", [])
        if str(c.get("codigo", "")).strip().upper() != cod_u
    ]
    estado_global["clientes_base"] = clientes
    guardar_clientes_permanentes_disco(clientes)
    config_guardada["clientes_base"] = clientes
    guardar_configuracion_sistema(config_guardada)
    disparar_sync(guardar_disco=False)


def aplicar_cliente_frecuente_ticket_callback(ticket_id):
    sel_val = st.session_state.get(
        f"select_cli_base_{ticket_id}", "MANUAL / SIN SELECCIONAR"
    )
    if not sel_val or sel_val == "MANUAL / SIN SELECCIONAR":
        return
    codigo_sel = sel_val.split(" · ")[0].strip().upper()
    cli_obj = buscar_cliente_en_base(codigo=codigo_sel)
    if cli_obj:
        nom_cli = cli_obj.get("nombre", "").strip().upper()
        cod_cli = cli_obj.get("codigo", "").strip().upper()
        dia_cli = cli_obj.get("dia_habitual", "")
        mod_cli = cli_obj.get("modalidad_habitual", "PEDIDO EN RUTA")

        estado_global["titulos_personalizados_tickets"][ticket_id] = nom_cli
        estado_global["codigos_clientes_tickets"][ticket_id] = cod_cli
        st.session_state[f"input_alias_{ticket_id}"] = nom_cli
        st.session_state[f"input_cod_cli_{ticket_id}"] = cod_cli

        if dia_cli:
            estado_global["dias_entrega_tickets"][ticket_id] = dia_cli
            st.session_state[f"select_dia_ticket_{ticket_id}"] = dia_cli
        if mod_cli:
            estado_global["tipos_entrega_tickets"][ticket_id] = mod_cli
            st.session_state[f"select_tipo_entrega_{ticket_id}"] = mod_cli

        disparar_sync()
        st.toast(f"Cliente {nom_cli} ({cod_cli}) cargado")


def aplicar_cliente_frecuente_manual_form_callback():
    sel_val = st.session_state.get(
        "sel_cli_manual_form", "MANUAL / NUEVO"
    )
    if not sel_val or sel_val == "MANUAL / NUEVO":
        return
    codigo_sel = sel_val.split(" · ")[0].strip().upper()
    cli_obj = buscar_cliente_en_base(codigo=codigo_sel)
    if cli_obj:
        st.session_state["inp_cod_manual_t"] = cli_obj.get("codigo", "")
        st.session_state["inp_cli_manual_t"] = cli_obj.get("nombre", "")
        dia_hab = cli_obj.get("dia_habitual", "")
        dias_act = estado_global.get(
            "dias_entrega_activos", ["MIÉRCOLES", "JUEVES", "VIERNES"]
        )
        if dia_hab and dia_hab in dias_act:
            st.session_state["sel_dia_manual_t"] = dia_hab
        mod_hab = cli_obj.get("modalidad_habitual", "")
        if mod_hab in ("PEDIDO EN RUTA", "PASAR A RECOGER"):
            st.session_state["sel_mod_manual_t"] = mod_hab


def aplicar_corte_hermetico(momento_corte_utc, limpiar_contenido=True):
    if momento_corte_utc.tzinfo is None:
        momento_corte_utc = momento_corte_utc.replace(tzinfo=timezone.utc)
    else:
        momento_corte_utc = momento_corte_utc.astimezone(timezone.utc)

    if limpiar_contenido:
        estado_global["respaldo"] = {
            "completados": estado_global["completados"].copy(),
            "cantidades_al_completar": estado_global[
                "cantidades_al_completar"
            ].copy(),
            "productos_manuales_global": {
                k: v.copy()
                for k, v in estado_global["productos_manuales_global"].items()
            },
            "tickets_manuales": [
                dict(t) for t in estado_global["tickets_manuales"]
            ],
            "tickets_archivados_pagos": [
                dict(t) for t in estado_global.get("tickets_archivados_pagos", [])
            ],
            "tickets_fijados": estado_global["tickets_fijados"].copy(),
            "paquetes_tickets": estado_global["paquetes_tickets"].copy(),
            "paquetes_cargados_tickets": estado_global[
                "paquetes_cargados_tickets"
            ].copy(),
            "paquetes_entregados_tickets": estado_global[
                "paquetes_entregados_tickets"
            ].copy(),
            "codigos_clientes_tickets": estado_global[
                "codigos_clientes_tickets"
            ].copy(),
            "entregas_ruta_tickets": estado_global[
                "entregas_ruta_tickets"
            ].copy(),
            "pagos_ruta_tickets": estado_global["pagos_ruta_tickets"].copy(),
            "abonos_ruta_tickets": estado_global["abonos_ruta_tickets"].copy(),
            "montos_manuales_tickets": estado_global[
                "montos_manuales_tickets"
            ].copy(),
            "orden_ruta_tickets": list(
                estado_global.get("orden_ruta_tickets", [])
            ),
            "tickets_escaneados_ruta": estado_global.get(
                "tickets_escaneados_ruta", set()
            ).copy(),
            "notas_tablero": estado_global["notas_tablero"].copy(),
            "colaboradores": estado_global["colaboradores"].copy(),
            "num_columnas": estado_global["num_columnas"],
            "dias_entrega_activos": estado_global[
                "dias_entrega_activos"
            ].copy(),
            "asignaciones_productos": estado_global[
                "asignaciones_productos"
            ].copy(),
            "ranking_colaboradores": estado_global.get(
                "ranking_colaboradores", {}
            ).copy(),
            "urgentes_activos": estado_global["urgentes_activos"].copy(),
            "tickets_completados_items": estado_global[
                "tickets_completados_items"
            ].copy(),
            "titulos_personalizados_tickets": estado_global[
                "titulos_personalizados_tickets"
            ].copy(),
            "notas_personalizadas_tickets": estado_global[
                "notas_personalizadas_tickets"
            ].copy(),
            "dias_entrega_tickets": estado_global[
                "dias_entrega_tickets"
            ].copy(),
            "tipos_entrega_tickets": estado_global[
                "tipos_entrega_tickets"
            ].copy(),
            "hora_corte_utc": estado_global["hora_corte_utc"],
            "candado_corte_activo": estado_global.get(
                "candado_corte_activo", False
            ),
            "tiempos_creacion_manual": estado_global[
                "tiempos_creacion_manual"
            ].copy(),
            "cantidades_previas_productos": estado_global[
                "cantidades_previas_productos"
            ].copy(),
        }

        recibos_activos_ahora = obtener_recibos_hoy()
        ids_ya_archivados = {
            obtener_clave_unica_ticket(t, idx)
            for idx, t in enumerate(
                estado_global.get("tickets_archivados_pagos", [])
            )
        }
        ids_tickets_protegidos_pagos = set(ids_ya_archivados)

        for idx_r, rec_r in enumerate(recibos_activos_ahora):
            tid_r = obtener_clave_unica_ticket(rec_r, idx_r)
            cust_api = rec_r.get("customer_name") or (
                rec_r.get("customer", {}).get("name")
                if isinstance(rec_r.get("customer"), dict)
                else ""
            )
            nom_ef = estado_global["titulos_personalizados_tickets"].get(
                tid_r, ""
            ) or (cust_api or "").strip().upper()
            dia_ef = estado_global["dias_entrega_tickets"].get(tid_r, "")
            ya_pag = tid_r in estado_global["pagos_ruta_tickets"]

            if nom_ef and dia_ef and not ya_pag:
                ids_tickets_protegidos_pagos.add(tid_r)
                if tid_r not in ids_ya_archivados:
                    rec_copia = dict(rec_r)
                    rec_copia["id"] = tid_r
                    estado_global["tickets_archivados_pagos"].append(rec_copia)
                    ids_ya_archivados.add(tid_r)

        estado_global["completados"].clear()
        estado_global["cantidades_al_completar"].clear()
        estado_global["productos_manuales_global"].clear()
        estado_global["tickets_manuales"].clear()
        estado_global["tickets_fijados"].clear()
        estado_global["paquetes_cargados_tickets"].clear()
        estado_global["paquetes_entregados_tickets"].clear()
        estado_global["entregas_ruta_tickets"].clear()
        estado_global["orden_ruta_tickets"].clear()
        estado_global["tickets_escaneados_ruta"].clear()
        estado_global["asignaciones_productos"].clear()
        estado_global["ranking_colaboradores"].clear()
        estado_global["urgentes_activos"].clear()
        estado_global["tickets_completados_items"].clear()
        estado_global["notas_tablero"].clear()
        estado_global["tiempos_creacion_manual"].clear()
        estado_global["cantidades_previas_productos"].clear()
        estado_global["descartar_celebracion"] = False
        estado_global["descartar_celebracion_tickets"] = False

        for mapa_clave in (
            "paquetes_tickets",
            "codigos_clientes_tickets",
            "titulos_personalizados_tickets",
            "notas_personalizadas_tickets",
            "dias_entrega_tickets",
            "tipos_entrega_tickets",
        ):
            estado_global[mapa_clave] = {
                k: v
                for k, v in estado_global[mapa_clave].items()
                if k in ids_tickets_protegidos_pagos
            }

        estado_global["pagos_ruta_tickets"] = set(
            estado_global["pagos_ruta_tickets"]
        )
        estado_global["abonos_ruta_tickets"] = dict(
            estado_global["abonos_ruta_tickets"]
        )
        estado_global["montos_manuales_tickets"] = dict(
            estado_global["montos_manuales_tickets"]
        )

    estado_global["hora_corte_utc"] = momento_corte_utc
    estado_global["candado_corte_activo"] = True
    estado_global["ids_recibos_conocidos"] = set()
    obtener_recibos_hoy_cached.clear()
    disparar_sync()


def borrar_todo():
    momento_corte = datetime.now(timezone.utc)
    aplicar_corte_hermetico(momento_corte, limpiar_contenido=True)
    hora_mx_str = momento_corte.astimezone(TZ_MEXICO).strftime(
        "%d/%m %I:%M:%S %p"
    )
    st.toast(
        f"Tablero limpio (Pagos blindados) · Desde {hora_mx_str}"
    )


def restaurar_estado():
    if estado_global["respaldo"]:
        estado_global["completados"] = estado_global["respaldo"][
            "completados"
        ].copy()
        estado_global["cantidades_al_completar"] = estado_global["respaldo"][
            "cantidades_al_completar"
        ].copy()
        estado_global["productos_manuales_global"] = {
            k: v.copy()
            for k, v in estado_global["respaldo"][
                "productos_manuales_global"
            ].items()
        }
        estado_global["tickets_manuales"] = [
            dict(t) for t in estado_global["respaldo"].get("tickets_manuales", [])
        ]
        estado_global["tickets_archivados_pagos"] = [
            dict(t)
            for t in estado_global["respaldo"].get(
                "tickets_archivados_pagos", []
            )
        ]
        estado_global["tickets_fijados"] = (
            estado_global["respaldo"].get("tickets_fijados", set()).copy()
        )
        estado_global["paquetes_tickets"] = (
            estado_global["respaldo"].get("paquetes_tickets", {}).copy()
        )
        estado_global["paquetes_cargados_tickets"] = (
            estado_global["respaldo"]
            .get("paquetes_cargados_tickets", {})
            .copy()
        )
        estado_global["paquetes_entregados_tickets"] = (
            estado_global["respaldo"]
            .get("paquetes_entregados_tickets", {})
            .copy()
        )
        estado_global["codigos_clientes_tickets"] = (
            estado_global["respaldo"]
            .get("codigos_clientes_tickets", {})
            .copy()
        )
        estado_global["entregas_ruta_tickets"] = (
            estado_global["respaldo"].get("entregas_ruta_tickets", set()).copy()
        )
        estado_global["pagos_ruta_tickets"] = (
            estado_global["respaldo"].get("pagos_ruta_tickets", set()).copy()
        )
        estado_global["abonos_ruta_tickets"] = (
            estado_global["respaldo"].get("abonos_ruta_tickets", {}).copy()
        )
        estado_global["montos_manuales_tickets"] = (
            estado_global["respaldo"].get("montos_manuales_tickets", {}).copy()
        )
        estado_global["orden_ruta_tickets"] = list(
            estado_global["respaldo"].get("orden_ruta_tickets", [])
        )
        estado_global["tickets_escaneados_ruta"] = (
            estado_global["respaldo"]
            .get("tickets_escaneados_ruta", set())
            .copy()
        )
        estado_global["notas_tablero"] = estado_global["respaldo"][
            "notas_tablero"
        ].copy()
        estado_global["colaboradores"] = estado_global["respaldo"][
            "colaboradores"
        ].copy()
        estado_global["num_columnas"] = estado_global["respaldo"][
            "num_columnas"
        ]
        estado_global["dias_entrega_activos"] = (
            estado_global["respaldo"]
            .get("dias_entrega_activos", ["MIÉRCOLES", "JUEVES", "VIERNES"])
            .copy()
        )
        estado_global["asignaciones_productos"] = estado_global["respaldo"][
            "asignaciones_productos"
        ].copy()
        estado_global["ranking_colaboradores"] = (
            estado_global["respaldo"].get("ranking_colaboradores", {}).copy()
        )
        estado_global["urgentes_activos"] = estado_global["respaldo"][
            "urgentes_activos"
        ].copy()
        estado_global["tickets_completados_items"] = estado_global["respaldo"][
            "tickets_completados_items"
        ].copy()
        estado_global["titulos_personalizados_tickets"] = estado_global[
            "respaldo"
        ]["titulos_personalizados_tickets"].copy()
        estado_global["notas_personalizadas_tickets"] = (
            estado_global["respaldo"]
            .get("notas_personalizadas_tickets", {})
            .copy()
        )
        estado_global["dias_entrega_tickets"] = (
            estado_global["respaldo"].get("dias_entrega_tickets", {}).copy()
        )
        estado_global["tipos_entrega_tickets"] = (
            estado_global["respaldo"].get("tipos_entrega_tickets", {}).copy()
        )
        estado_global["hora_corte_utc"] = estado_global["respaldo"][
            "hora_corte_utc"
        ]
        estado_global["candado_corte_activo"] = estado_global["respaldo"].get(
            "candado_corte_activo", False
        )
        estado_global["tiempos_creacion_manual"] = estado_global["respaldo"][
            "tiempos_creacion_manual"
        ].copy()
        estado_global["cantidades_previas_productos"] = estado_global[
            "respaldo"
        ]["cantidades_previas_productos"].copy()
        estado_global["respaldo"] = None
        estado_global["descartar_celebracion"] = False
        estado_global["descartar_celebracion_tickets"] = False
        estado_global["ids_recibos_conocidos"] = None
        obtener_recibos_hoy_cached.clear()
        disparar_sync()
        st.toast("Tablero restaurado correctamente")
    else:
        st.toast("Sin respaldo previo disponible")


def alternar_estado(producto, cantidad_actual):
    colab = estado_global["asignaciones_productos"].get(producto)
    try:
        cant_num = float(cantidad_actual)
        cant_sumar = int(cant_num) if cant_num.is_integer() else cant_num
    except Exception:
        cant_sumar = 1

    if producto in estado_global["completados"]:
        cant_previa_reg = estado_global["cantidades_al_completar"].get(
            producto, cant_sumar
        )
        if colab:
            act_rk = estado_global["ranking_colaboradores"].get(colab, 0)
            nuevo_rk = max(0, act_rk - cant_previa_reg)
            if nuevo_rk > 0:
                estado_global["ranking_colaboradores"][colab] = nuevo_rk
            else:
                estado_global["ranking_colaboradores"].pop(colab, None)
        estado_global["completados"].remove(producto)
        estado_global["cantidades_al_completar"].pop(producto, None)
    else:
        if colab:
            act_rk = estado_global["ranking_colaboradores"].get(colab, 0)
            estado_global["ranking_colaboradores"][colab] = act_rk + cant_sumar
        estado_global["completados"].add(producto)
        estado_global["cantidades_al_completar"][producto] = cant_sumar
    estado_global["descartar_celebracion"] = False
    disparar_sync()


def alternar_fijar_ticket(ticket_id):
    if ticket_id in estado_global["tickets_fijados"]:
        estado_global["tickets_fijados"].discard(ticket_id)
        st.toast("Ticket desfijado")
    else:
        estado_global["tickets_fijados"].add(ticket_id)
        st.toast("Ticket fijado arriba")
    disparar_sync()


def ciclar_paquetes_ticket(ticket_id):
    actual = int(estado_global["paquetes_tickets"].get(ticket_id, 1))
    siguiente = 1 if actual >= 6 else actual + 1
    estado_global["paquetes_tickets"][ticket_id] = siguiente
    if int(estado_global["paquetes_cargados_tickets"].get(ticket_id, 0)) > siguiente:
        estado_global["paquetes_cargados_tickets"][ticket_id] = siguiente
    if int(estado_global["paquetes_entregados_tickets"].get(ticket_id, 0)) > siguiente:
        estado_global["paquetes_entregados_tickets"][ticket_id] = siguiente
    disparar_sync()
    etiqueta_paq = "1 paquete" if siguiente == 1 else f"{siguiente} paquetes"
    st.toast(f"Pedido marcado en {etiqueta_paq}")


def alternar_entrega_ruta(ticket_id):
    total_paq = int(estado_global["paquetes_tickets"].get(ticket_id, 1))
    if ticket_id in estado_global["entregas_ruta_tickets"]:
        estado_global["entregas_ruta_tickets"].discard(ticket_id)
        estado_global["paquetes_entregados_tickets"][ticket_id] = 0
        st.toast("Entrega marcada como pendiente")
    else:
        estado_global["entregas_ruta_tickets"].add(ticket_id)
        estado_global["paquetes_entregados_tickets"][ticket_id] = total_paq
        st.toast("Parada marcada como entregada")
    disparar_sync()


def asegurar_ticket_en_ruta(tid_target, rec_target, cli_base=None):
    cust_api = rec_target.get("customer_name") or (
        rec_target.get("customer", {}).get("name")
        if isinstance(rec_target.get("customer"), dict)
        else ""
    )
    nom_actual = estado_global["titulos_personalizados_tickets"].get(tid_target, "")
    if not nom_actual:
        if cli_base and cli_base.get("nombre"):
            nom_actual = cli_base["nombre"]
        elif str(cust_api or "").strip():
            nom_actual = str(cust_api).strip().upper()
        else:
            nom_actual = f"TICKET #{rec_target.get('receipt_number', 'S/N')}"
        estado_global["titulos_personalizados_tickets"][tid_target] = nom_actual

    if not estado_global["dias_entrega_tickets"].get(tid_target):
        dias_act = estado_global.get(
            "dias_entrega_activos", ["MIÉRCOLES", "JUEVES", "VIERNES"]
        )
        dia_hoy = obtener_dia_semana_actual_mx()
        dia_auto = (
            (cli_base.get("dia_habitual") if cli_base else "")
            or (dia_hoy if dia_hoy in dias_act else "")
            or (dias_act[0] if dias_act else dia_hoy)
        )
        estado_global["dias_entrega_tickets"][tid_target] = dia_auto

    estado_global["tipos_entrega_tickets"][tid_target] = "PEDIDO EN RUTA"


def promover_ticket_primera_posicion_ruta(ticket_id):
    orden = list(estado_global.get("orden_ruta_tickets", []))
    if ticket_id in orden:
        orden.remove(ticket_id)
    orden.insert(0, ticket_id)
    estado_global["orden_ruta_tickets"] = orden
    estado_global["tickets_escaneados_ruta"].add(ticket_id)


def procesar_escaneo_paquete(
    codigo_escaneado,
    modo_escaner,
    pedidos_configurados,
    recibos_todos=None,
    ticket_id_objetivo="",
):
    cod = str(codigo_escaneado or "").strip().upper()
    if not cod:
        return None, "Ingresa o escanea un código de barras.", None

    cli_base = buscar_cliente_en_base(codigo=cod)
    nombre_base = cli_base["nombre"] if cli_base else ""

    rec_target = None
    tid_target = ""
    if recibos_todos:
        if ticket_id_objetivo:
            for idx_r, rec_r in enumerate(recibos_todos):
                tid_cur = obtener_clave_unica_ticket(rec_r, idx_r)
                if tid_cur == ticket_id_objetivo:
                    rec_target = rec_r
                    tid_target = tid_cur
                    break

        if rec_target is None:
            for idx_r, rec_r in enumerate(recibos_todos):
                tid_cur = obtener_clave_unica_ticket(rec_r, idx_r)
                cod_cur = str(
                    estado_global["codigos_clientes_tickets"].get(tid_cur, "")
                ).strip().upper()
                cust_api = rec_r.get("customer_name") or (
                    rec_r.get("customer", {}).get("name")
                    if isinstance(rec_r.get("customer"), dict)
                    else ""
                )
                nom_cur = (
                    estado_global["titulos_personalizados_tickets"].get(tid_cur, "")
                    or str(cust_api or "").strip().upper()
                )
                folio_cur = str(rec_r.get("receipt_number", "")).strip().upper()
                if (
                    (cod_cur and cod_cur == cod)
                    or (nombre_base and nom_cur == nombre_base)
                    or (nom_cur == cod)
                    or (folio_cur and folio_cur == cod)
                ):
                    rec_target = rec_r
                    tid_target = tid_cur
                    break

    if modo_escaner == "CARGAR_A_RUTA":
        if rec_target is None:
            etiq_c = f" ({nombre_base})" if nombre_base else ""
            return (
                "error",
                f"No se encontró pedido activo para el código {cod}{etiq_c}.",
                None,
            )

        estado_global["codigos_clientes_tickets"][tid_target] = cod
        if cli_base:
            estado_global["titulos_personalizados_tickets"][tid_target] = cli_base["nombre"]
        asegurar_ticket_en_ruta(tid_target, rec_target, cli_base=cli_base)

        nom_actual_t = estado_global["titulos_personalizados_tickets"].get(
            tid_target, ""
        )
        if not cli_base and nom_actual_t and not nom_actual_t.startswith("TICKET #"):
            guardar_cliente_en_base(
                cod,
                nom_actual_t,
                dia_habitual=estado_global["dias_entrega_tickets"].get(tid_target, ""),
                modalidad_habitual="PEDIDO EN RUTA",
            )

        cliente_lbl = nom_actual_t or f"TICKET #{rec_target.get('receipt_number', 'S/N')}"
        total_paq = int(estado_global["paquetes_tickets"].get(tid_target, 1))
        estado_global["paquetes_cargados_tickets"][tid_target] = total_paq
        promover_ticket_primera_posicion_ruta(tid_target)

        disparar_sync()
        ficha_enfocada = {
            "ticket_id": tid_target,
            "cliente": cliente_lbl,
            "codigo": cod,
            "folio": rec_target.get("receipt_number", "S/N"),
            "dia": estado_global["dias_entrega_tickets"].get(tid_target, ""),
            "modalidad": "PEDIDO EN RUTA",
            "cargados": total_paq,
            "entregados": int(
                estado_global["paquetes_entregados_tickets"].get(tid_target, 0)
            ),
            "total_paq": total_paq,
        }
        return (
            "ok",
            f"¡EN CAMIONETA Y EN RUTA! {cliente_lbl} [{cod}] ({total_paq}/{total_paq} paqs) pasó directo a Ruta.",
            ficha_enfocada,
        )

    coincidencias = []
    for p in pedidos_configurados:
        cod_p = str(p.get("codigo_cliente", "")).strip().upper()
        nom_p = str(p.get("cliente", "")).strip().upper()
        fol_p = str(p.get("folio", "")).strip().upper()
        if (
            (cod_p and cod_p == cod)
            or (nombre_base and nom_p == nombre_base)
            or (nom_p == cod)
            or (fol_p and fol_p == cod)
        ):
            coincidencias.append(p)

    if not coincidencias and rec_target is not None:
        estado_global["codigos_clientes_tickets"][tid_target] = cod
        asegurar_ticket_en_ruta(tid_target, rec_target, cli_base=cli_base)
        total_paq_new = int(estado_global["paquetes_tickets"].get(tid_target, 1))
        coincidencias.append({
            "ticket_id": tid_target,
            "folio": rec_target.get("receipt_number", "S/N"),
            "cliente": estado_global["titulos_personalizados_tickets"].get(
                tid_target, f"TICKET #{rec_target.get('receipt_number', 'S/N')}"
            ),
            "codigo_cliente": cod,
            "dia": estado_global["dias_entrega_tickets"].get(tid_target, ""),
            "modalidad": "PEDIDO EN RUTA",
            "paquetes": total_paq_new,
            "paquetes_cargados": int(
                estado_global["paquetes_cargados_tickets"].get(tid_target, 0)
            ),
            "paquetes_entregados": int(
                estado_global["paquetes_entregados_tickets"].get(tid_target, 0)
            ),
            "entregado": tid_target in estado_global["entregas_ruta_tickets"],
            "pagado": tid_target in estado_global["pagos_ruta_tickets"],
            "monto": float(rec_target.get("total_money", 0) or 0.0),
        })

    if not coincidencias:
        etiq_cli = f" ({nombre_base})" if nombre_base else ""
        return (
            "error",
            f"Sin pedido activo para el código {cod}{etiq_cli}.",
            None,
        )

    pendientes_match = [p for p in coincidencias if not p["entregado"]]
    objetivo = pendientes_match[0] if pendientes_match else coincidencias[0]
    tid = objetivo["ticket_id"]
    total_paq = int(objetivo["paquetes"])
    cliente_lbl = objetivo["cliente"]

    if not objetivo.get("codigo_cliente"):
        estado_global["codigos_clientes_tickets"][tid] = cod

    promover_ticket_primera_posicion_ruta(tid)
    disparar_sync()
    ficha_enfocada = {
        "ticket_id": tid,
        "cliente": cliente_lbl,
        "codigo": cod,
        "folio": objetivo.get("folio", "S/N"),
        "dia": objetivo.get("dia", ""),
        "modalidad": objetivo.get("modalidad", "PEDIDO EN RUTA"),
        "cargados": int(
            estado_global["paquetes_cargados_tickets"].get(tid, 0)
        ),
        "entregados": int(
            estado_global["paquetes_entregados_tickets"].get(tid, 0)
        ),
        "total_paq": total_paq,
    }
    return (
        "ok",
        f"Pedido identificado en #1: {cliente_lbl} [{cod}]",
        ficha_enfocada,
    )


def alternar_pago_ruta(ticket_id):
    if ticket_id in estado_global["pagos_ruta_tickets"]:
        estado_global["pagos_ruta_tickets"].discard(ticket_id)
        st.toast("Marcado como PAGO PENDIENTE")
    else:
        estado_global["pagos_ruta_tickets"].add(ticket_id)
        st.toast("Pedido marcado como PAGADO")
    disparar_sync()


def registrar_abono_ticket(ticket_id, monto_abono, monto_total_pedido):
    if monto_abono <= 0:
        st.toast("Ingresa un abono mayor a $0")
        return
    abono_previo = float(
        estado_global["abonos_ruta_tickets"].get(ticket_id, 0.0)
    )
    nuevo_abono_acumulado = round(abono_previo + float(monto_abono), 2)
    estado_global["abonos_ruta_tickets"][ticket_id] = nuevo_abono_acumulado

    if monto_total_pedido > 0 and nuevo_abono_acumulado >= monto_total_pedido:
        estado_global["pagos_ruta_tickets"].add(ticket_id)
        st.toast("¡Liquidado! Pedido marcado como PAGADO")
    else:
        estado_global["pagos_ruta_tickets"].discard(ticket_id)
        if monto_total_pedido > 0:
            restante = max(0.0, monto_total_pedido - nuevo_abono_acumulado)
            st.toast(
                f"Abono registrado · Quedan ${restante:,.2f} pendientes"
            )
        else:
            st.toast(
                f"Abono acumulado de ${nuevo_abono_acumulado:,.2f} registrado"
            )
    disparar_sync()


def limpiar_abonos_ticket(ticket_id):
    estado_global["abonos_ruta_tickets"].pop(ticket_id, None)
    estado_global["pagos_ruta_tickets"].discard(ticket_id)
    disparar_sync()
    st.toast("Abonos reiniciados a $0.00")


def mover_parada_ruta(ticket_id, direccion, ids_visibles_actuales):
    orden = list(estado_global.get("orden_ruta_tickets", []))
    for tid in ids_visibles_actuales:
        if tid not in orden:
            orden.append(tid)

    if ticket_id not in ids_visibles_actuales:
        return

    pos_vis = ids_visibles_actuales.index(ticket_id)
    nueva_pos_vis = pos_vis + direccion
    if nueva_pos_vis < 0 or nueva_pos_vis >= len(ids_visibles_actuales):
        return

    vecino_id = ids_visibles_actuales[nueva_pos_vis]
    idx_a = orden.index(ticket_id)
    idx_b = orden.index(vecino_id)
    orden[idx_a], orden[idx_b] = orden[idx_b], orden[idx_a]

    estado_global["orden_ruta_tickets"] = orden
    disparar_sync()


def asignar_colaborador_callback(producto):
    colab_elegido = st.session_state.get(
        f"select_asignar_{producto}", "NINGUNO"
    )
    if colab_elegido and colab_elegido != "NINGUNO":
        estado_global["asignaciones_productos"][producto] = colab_elegido
    else:
        estado_global["asignaciones_productos"].pop(producto, None)
    disparar_sync()


def asignar_dia_ticket_callback(ticket_id):
    dia_elegido = st.session_state.get(
        f"select_dia_ticket_{ticket_id}", "SIN ASIGNAR"
    )
    if dia_elegido and dia_elegido != "SIN ASIGNAR":
        estado_global["dias_entrega_tickets"][ticket_id] = dia_elegido
    else:
        estado_global["dias_entrega_tickets"].pop(ticket_id, None)
    disparar_sync()


def asignar_tipo_entrega_callback(ticket_id):
    tipo_elegido = st.session_state.get(
        f"select_tipo_entrega_{ticket_id}", "PEDIDO EN RUTA"
    )
    estado_global["tipos_entrega_tickets"][ticket_id] = tipo_elegido
    disparar_sync()


def toggle_dia_activo_callback(dia_nombre):
    marcado = st.session_state.get(f"chk_dia_activo_{dia_nombre}", False)
    actuales = list(
        estado_global.get(
            "dias_entrega_activos", ["MIÉRCOLES", "JUEVES", "VIERNES"]
        )
    )
    if marcado:
        if dia_nombre not in actuales:
            actuales.append(dia_nombre)
    else:
        if len(actuales) <= 1 and dia_nombre in actuales:
            st.session_state[f"chk_dia_activo_{dia_nombre}"] = True
            st.toast("Debes mantener al menos un día activo")
            return
        if dia_nombre in actuales:
            actuales.remove(dia_nombre)
    ordenados = [d for d in TODOS_LOS_DIAS_SEMANA if d in actuales]
    estado_global["dias_entrega_activos"] = ordenados
    config_guardada["dias_entrega_activos"] = ordenados
    guardar_configuracion_sistema(config_guardada)
    disparar_sync(guardar_disco=False)


def toggle_sonido_callback():
    activo = st.session_state.get("chk_sonido_nuevo_ticket", True)
    estado_global["sonido_nuevo_ticket"] = bool(activo)
    config_guardada["sonido_nuevo_ticket"] = bool(activo)
    guardar_configuracion_sistema(config_guardada)
    disparar_sync(guardar_disco=False)


def alternar_urgente(producto):
    if producto in estado_global["urgentes_activos"]:
        estado_global["urgentes_activos"].remove(producto)
        st.toast(f"Urgente retirado de {producto}")
    else:
        estado_global["urgentes_activos"].add(producto)
        st.toast(f"¡{producto} marcado como URGENTE!", icon="🔥")
    disparar_sync()


def normalizar_texto_orden(texto):
    nfkd_form = unicodedata.normalize("NFKD", texto)
    return "".join(
        [c for c in nfkd_form if not unicodedata.combining(c)]
    ).upper()


def reproducir_alerta_nuevo_pedido():
    components.html(
        """
        <script>
        (function() {
            try {
                const AudioCtx = window.AudioContext || window.webkitAudioContext;
                if (!AudioCtx) return;
                const ctx = new AudioCtx();
                if (ctx.state === 'suspended') { ctx.resume(); }
                const now = ctx.currentTime;
                const notas = [880, 1174.66];
                notas.forEach((freq, idx) => {
                    const osc = ctx.createOscillator();
                    const gain = ctx.createGain();
                    osc.type = 'sine';
                    osc.frequency.setValueAtTime(freq, now + idx * 0.16);
                    gain.gain.setValueAtTime(0.001, now + idx * 0.16);
                    gain.gain.exponentialRampToValueAtTime(0.32, now + idx * 0.16 + 0.03);
                    gain.gain.exponentialRampToValueAtTime(0.001, now + idx * 0.16 + 0.28);
                    osc.connect(gain);
                    gain.connect(ctx.destination);
                    osc.start(now + idx * 0.16);
                    osc.stop(now + idx * 0.16 + 0.3);
                });
            } catch (e) {}
        })();
        </script>
    """,
        height=0,
        width=0,
    )


# 3. ESTILOS CSS (COLORES SÓLIDOS, SIN RESPLANDORES NI BORDES)
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@700;800;900&family=JetBrains+Mono:wght@800;900&display=swap');

    .stApp { background-color: #0b0f19 !important; font-family: 'Plus Jakarta Sans', sans-serif !important; color-scheme: dark !important; }
    
    #MainMenu, footer, header, 
    div[data-testid="stToolbar"], 
    div[data-testid="stDecoration"], 
    div[data-testid="stStatusWidget"],
    .stAppDeployButton {
        visibility: hidden !important;
        display: none !important;
        opacity: 0 !important;
        pointer-events: none !important;
    }
    
    .block-container {
        padding-top: 0.2rem !important; 
        padding-bottom: 5.5rem !important;
        padding-left: 0.45rem !important; 
        padding-right: 0.45rem !important;
        max-width: 100% !important;
    }

    div[data-testid="stHorizontalBlock"] {
        gap: 0.35rem !important;
    }
    div[data-testid="column"] div[data-testid="stHorizontalBlock"] {
        gap: 0.25rem !important;
        align-items: center !important;
    }

    /* SELECTORES OSCUROS */
    div[data-testid="stSelectbox"] {
        margin: 0 !important;
        padding: 0 !important;
    }
    div[data-baseweb="select"] > div {
        background-color: #121827 !important;
        color: #ffffff !important;
        border: none !important;
        border-radius: 10px !important;
        min-height: 38px !important;
        height: 38px !important;
        padding-left: 10px !important;
        padding-right: 6px !important;
        box-shadow: none !important;
        display: flex !important;
        align-items: center !important;
    }
    div[data-baseweb="select"] > div > div:first-child {
        padding: 0 !important;
        overflow: hidden !important;
    }
    div[data-baseweb="select"] span,
    div[data-baseweb="select"] div[value] {
        color: #ffffff !important;
        font-size: 12px !important;
        font-weight: 800 !important;
        letter-spacing: 0.2px !important;
        white-space: nowrap !important;
        overflow: hidden !important;
        text-overflow: ellipsis !important;
    }
    div[data-baseweb="select"] svg {
        color: #38bdf8 !important;
        fill: #38bdf8 !important;
        width: 15px !important;
        height: 15px !important;
        margin-left: 2px !important;
        flex-shrink: 0 !important;
    }
    div[data-baseweb="popover"], div[data-baseweb="menu"] {
        background-color: #121827 !important;
        color: #ffffff !important;
    }
    li[role="option"] {
        background-color: #121827 !important;
        color: #ffffff !important;
        font-size: 12px !important;
        font-weight: 700 !important;
    }
    li[role="option"]:hover {
        background-color: #1e293b !important;
        color: #60a5fa !important;
    }

    /* BANNER DE NOTAS */
    .banner-notas-container {
        background: #121827 !important;
        border: none !important;
        border-radius: 12px;
        padding: 8px 12px;
        box-shadow: none !important;
        display: flex;
        align-items: center;
        width: 100% !important;
        box-sizing: border-box;
        gap: 10px;
        min-height: 42px;
        margin-bottom: 6px;
    }

    .banner-notas-tag {
        background: #0077ed !important;
        color: #ffffff !important;
        font-weight: 900;
        font-size: 10px !important;
        letter-spacing: 1px;
        padding: 4px 10px;
        border-radius: 8px;
        text-transform: uppercase;
        white-space: nowrap;
        flex-shrink: 0;
        border: none !important;
    }

    .banner-nota-texto {
        color: #ffffff;
        font-size: 15.5px !important;
        font-weight: 900 !important;
        line-height: 1.2;
        letter-spacing: 0.5px;
        text-transform: uppercase !important;
        flex: 1 !important;
        word-break: break-word;
    }

    /* CELEBRACIONES */
    .full-screen-celebracion {
        background: #18181b;
        border: none !important;
        border-radius: 18px;
        box-shadow: none !important;
        padding: 22px 14px 16px 14px;
        text-align: center;
        margin: 6px 0 10px 0;
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
    }

    .celebracion-tickets-melissa {
        background: #0f2922;
        border: none !important;
        border-radius: 18px;
        box-shadow: none !important;
        padding: 26px 18px 22px 18px;
        text-align: center;
        margin: 8px 0 14px 0;
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
    }

    /* ENCABEZADO Y LOGO */
    .header-logo-container {
        display: flex; justify-content: space-between; align-items: center;
        margin-bottom: 4px; width: 100%; padding: 0 2px; flex-wrap: nowrap; gap: 6px;
    }
    
    .header-left-group { display: flex; align-items: center; gap: 10px; flex-wrap: nowrap; }
    .header-logo-img { height: 38px !important; width: auto; object-fit: contain; display: block !important; }

    .header-title {
        color: #ffffff !important; 
        font-weight: 900 !important; 
        font-size: 18px !important;
        line-height: 1.1; 
        letter-spacing: 0.6px; 
        margin: 0; 
        padding: 0; 
        white-space: nowrap;
        text-transform: uppercase;
    }

    .sub-brand-line { display: flex; align-items: center; gap: 6px; font-size: 9px; color: #9ca3af; font-weight: 800; letter-spacing: 0.6px; flex-wrap: wrap; }
    .sync-text-inline { color: #38bdf8; font-weight: 800; }
    .candado-badge-inline {
        display: inline-flex;
        align-items: center;
        gap: 3px;
        background: #292111;
        border: none !important;
        color: #fbbf24;
        padding: 1px 5px;
        border-radius: 5px;
        font-size: 8px;
        font-weight: 800;
    }

    .header-clock-large {
        background: #121827; border: none !important; border-radius: 12px; padding: 6px 14px;
        color: #ffffff !important; font-family: 'JetBrains Mono', monospace !important; font-size: 13.5px !important; font-weight: 900 !important;
        letter-spacing: 0.8px; display: flex; align-items: center; gap: 6px;
        box-shadow: none !important; white-space: nowrap;
    }

    @keyframes pulseBlueSolid {
        0% { background-color: #0077ed; }
        50% { background-color: #0284c7; }
        100% { background-color: #0077ed; }
    }

    .anim-azul-nuevo { animation: pulseBlueSolid 1.2s infinite ease-in-out !important; }

    /* BARRA DE MÉTRICAS Y PROGRESO */
    .metrics-row {
        display: flex; justify-content: space-around; align-items: center;
        background: #121827; border-radius: 12px; padding: 7px 10px 9px 10px;
        margin-bottom: 6px; border: none !important; position: relative; overflow: hidden;
        box-shadow: none !important;
    }

    .progress-bar-bg { position: absolute; bottom: 0; left: 0; right: 0; height: 3px; background: #1f2937; }
    .progress-bar-fill {
        height: 100%; background: #0077ed;
        box-shadow: none !important; transition: width 0.5s ease-in-out;
        border-radius: 0 2px 2px 0;
    }

    .metric-inline {
        display: flex; align-items: center; gap: 5px; font-size: 10.5px !important;
        font-weight: 800 !important; color: #9ca3af; letter-spacing: 0.3px; text-transform: uppercase;
    }

    .metric-inline .val { font-family: 'JetBrains Mono', monospace !important; font-size: 14px !important; font-weight: 900 !important; color: #f87171; }
    .pct-avance { font-size: 10px !important; font-weight: 900 !important; color: #38bdf8 !important; letter-spacing: 0.5px; text-transform: uppercase; }

    /* BARRA INFERIOR DE PIEZAS PROCESADAS */
    .footer-piezas-bar {
        position: fixed; bottom: 0; left: 0; right: 0;
        background: #121827;
        border-top: none !important;
        padding: 7px 14px;
        display: flex;
        justify-content: space-between;
        align-items: center;
        flex-wrap: wrap;
        gap: 8px;
        font-size: 11px !important;
        font-weight: 900 !important;
        color: #e2e8f0 !important;
        z-index: 999;
    }
    .footer-piezas-bar .brand-tag { color: #38bdf8 !important; }
    .footer-piezas-bar .num-tag {
        font-family: 'JetBrains Mono', monospace !important;
        color: #34d399 !important;
        font-size: 12.5px !important;
    }

    /* TARJETAS GIGANTES DE PRODUCCIÓN (COLORES SÓLIDOS SIN RESPLANDOR NI BORDES) */
    .card-master-container {
        border-radius: 12px;
        padding: 10px 12px;
        margin-bottom: 4px;
        box-shadow: none !important;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
        min-height: 64px;
        border: none !important;
    }

    .card-content-top {
        display: flex;
        align-items: center;
        justify-content: space-between;
        width: 100%;
        gap: 6px;
    }

    .card-master-pendiente { background: #dc2626 !important; border: none !important; color: #ffffff !important; box-shadow: none !important; }
    .card-master-asignado { background: #ea580c !important; border: none !important; color: #ffffff !important; box-shadow: none !important; }
    .card-master-urgente { background: #b91c1c !important; border: none !important; color: #ffffff !important; box-shadow: none !important; }
    .card-master-nuevo-azul { background: #0077ed !important; border: none !important; color: #ffffff !important; box-shadow: none !important; }
    
    .card-master-completado { background: #10b981 !important; border: none !important; color: #ffffff !important; opacity: 0.85; box-shadow: none !important; }
    .card-master-completado .card-master-title,
    .card-master-completado .card-master-num {
        text-decoration: line-through !important;
        text-decoration-thickness: 2px !important;
        text-decoration-color: rgba(255, 255, 255, 0.9) !important;
    }

    .card-master-title {
        font-size: 13px !important;
        font-weight: 900 !important;
        text-transform: uppercase !important;
        line-height: 1.15 !important;
        flex: 1;
        overflow: hidden;
        text-overflow: ellipsis;
        display: -webkit-box;
        -webkit-line-clamp: 2;
        -webkit-box-orient: vertical;
    }

    .card-master-num {
        font-family: 'JetBrains Mono', monospace !important;
        font-size: 30px !important;
        font-weight: 900 !important;
        line-height: 1 !important;
        text-align: right;
        min-width: 42px;
    }

    .colab-asignado-txt {
        font-size: 10px !important;
        font-weight: 900 !important;
        color: #ffffff !important;
        margin-top: 3px;
        letter-spacing: 0.5px;
        text-transform: uppercase;
        border-top: none !important;
        padding-top: 2px;
    }

    /* BOTONES DE FORMULARIO EN AZUL SÓLIDO */
    div.stFormSubmitButton > button {
        background: #0077ed !important;
        background-color: #0077ed !important;
        color: #ffffff !important;
        font-weight: 900 !important;
        border: none !important;
        border-radius: 10px !important;
        box-shadow: none !important;
    }
    div.stFormSubmitButton > button p {
        color: #ffffff !important;
        font-weight: 900 !important;
    }
    div.stFormSubmitButton > button:hover {
        background: #1d4ed8 !important;
    }

    button:focus, button:active, button:focus-visible {
        outline: none !important;
        box-shadow: none !important;
    }

    /* BOTONES GENERALES Y NAVEGACIÓN */
    div[data-testid="stButton"] {
        margin: 0 !important;
        padding: 0 !important;
    }
    div[data-testid="stButton"] button {
        background-color: #121827 !important;
        background: #121827 !important;
        color: #ffffff !important;
        border: none !important;
        border-radius: 10px !important;
        font-weight: 900 !important;
        font-size: 12px !important;
        letter-spacing: 0.4px !important;
        text-transform: uppercase !important;
        box-shadow: none !important;
        height: 36px !important;
        min-height: 36px !important;
        padding: 0px 8px !important;
        width: 100% !important;
        white-space: nowrap !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
        transition: background-color 0.15s ease !important;
    }
    div[data-testid="stButton"] button p {
        font-size: 12px !important;
        font-weight: 900 !important;
        color: #ffffff !important;
        margin: 0 !important;
        padding: 0 !important;
        line-height: 1 !important;
        white-space: nowrap !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
    }

    div[data-testid="stButton"] button:hover {
        background-color: #1e293b !important;
        background: #1e293b !important;
        color: #ffffff !important;
    }

    div[data-testid="stButton"] button[kind="primary"] {
        background: #0077ed !important;
        background-color: #0077ed !important;
        border: none !important;
        color: #ffffff !important;
        box-shadow: none !important;
    }

    /* BOTÓN PENDIENTE DEL TABLERO EN AZUL OSCURO DEL FONDO */
    div.element-container:has(.btn-tablero-pendiente-anchor) {
        display: none !important;
        height: 0 !important;
        margin: 0 !important;
    }
    div.element-container:has(.btn-tablero-pendiente-anchor) + div.element-container button {
        background: #0b0f19 !important;
        background-color: #0b0f19 !important;
        color: #ffffff !important;
        border: none !important;
        box-shadow: none !important;
    }
    div.element-container:has(.btn-tablero-pendiente-anchor) + div.element-container button:hover {
        background: #162033 !important;
        background-color: #162033 !important;
        color: #ffffff !important;
    }
    div.element-container:has(.btn-tablero-pendiente-anchor) + div.element-container button p {
        color: #ffffff !important;
        font-weight: 900 !important;
    }

    /* CÁPSULA DE SUBTABS EN TICKETS (TABLETA Y WEB) */
    div.element-container:has(.capsula-subtabs-anchor) {
        display: none !important;
        height: 0 !important;
        margin: 0 !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.capsula-subtabs-anchor) {
        background: #121827 !important;
        border: none !important;
        border-radius: 16px !important;
        padding: 5px !important;
        margin-bottom: 10px !important;
        box-shadow: none !important;
        display: flex !important;
        flex-direction: row !important;
        flex-wrap: nowrap !important;
        gap: 6px !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.capsula-subtabs-anchor) > div[data-testid="column"] {
        width: 33.33% !important;
        flex: 1 1 33.33% !important;
        margin-bottom: 0 !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.capsula-subtabs-anchor) button {
        border-radius: 12px !important;
        height: 40px !important;
        min-height: 40px !important;
        border: none !important;
        box-shadow: none !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.capsula-subtabs-anchor) button[kind="secondary"] {
        background: transparent !important;
        color: #94a3b8 !important;
        box-shadow: none !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.capsula-subtabs-anchor) button[kind="secondary"] p {
        color: #94a3b8 !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.capsula-subtabs-anchor) button[kind="secondary"]:hover {
        background: #1e293b !important;
        color: #ffffff !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.capsula-subtabs-anchor) button[kind="secondary"]:hover p {
        color: #ffffff !important;
    }

    .pro-section-banner {
        background: #172554;
        border: none !important;
        border-radius: 16px;
        padding: 14px 16px;
        margin-bottom: 12px;
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 12px;
        flex-wrap: wrap;
        box-shadow: none !important;
    }
    .ficha-scan-activa {
        background: #ea580c;
        border: none !important;
        border-radius: 14px;
        padding: 12px 14px;
        margin-bottom: 10px;
        box-shadow: none !important;
    }
    .admin-lock-box {
        background: #111827;
        border: none !important;
        border-radius: 16px;
        padding: 24px 18px;
        text-align: center;
        max-width: 460px;
        margin: 16px auto;
        box-shadow: none !important;
    }
    .pro-kpi-card {
        background: #121827;
        border: none !important;
        border-radius: 12px;
        padding: 10px 12px;
        text-align: center;
        box-shadow: none !important;
    }
    .pro-kpi-value {
        font-family: 'JetBrains Mono', monospace;
        font-size: 20px;
        font-weight: 900;
        color: #f8fafc;
        line-height: 1.15;
    }
    .pro-kpi-label {
        font-size: 10px;
        font-weight: 800;
        color: #94a3b8;
        margin-top: 4px;
        text-transform: uppercase;
        letter-spacing: 0.5px;
    }

    /* TARJETAS DE RUTA EN COLOR SÓLIDO SIN RESPLANDORES NI BORDES */
    .pro-stop-card {
        background: #172554 !important;
        border: none !important;
        border-radius: 14px;
        padding: 14px 16px;
        margin-bottom: 6px;
        box-shadow: none !important;
    }
    .pro-stop-card.scanned {
        background: #ea580c !important;
        border: none !important;
        box-shadow: none !important;
    }
    .pro-stop-card.done {
        background: #0d1320 !important;
        border: none !important;
        box-shadow: none !important;
        opacity: 0.65;
    }
    .pro-truck-icon-box {
        width: 42px;
        height: 42px;
        border-radius: 12px;
        background: #1e3a8a;
        border: none !important;
        color: #38bdf8;
        display: flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
    }
    .pro-truck-icon-box.scanned {
        background: #c2410c;
        border: none !important;
        color: #ffffff;
    }
    .pro-truck-icon-box.done {
        background: #064e3b;
        border: none !important;
        color: #34d399;
    }
    .pro-stop-num {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        min-width: 26px;
        height: 24px;
        padding: 0 7px;
        border-radius: 7px;
        background: #0077ed;
        border: none !important;
        color: #ffffff;
        font-family: 'JetBrains Mono', monospace;
        font-size: 12px;
        font-weight: 900;
        margin-right: 6px;
    }
    .pro-stop-num.scanned {
        background: #c2410c;
        color: #ffffff;
    }
    .pro-stop-num.done {
        background: #064e3b;
        border: none !important;
        color: #34d399;
    }
    .pro-pill-code {
        background: #581c87;
        border: none !important;
        color: #f3e8ff;
        font-family: 'JetBrains Mono', monospace;
        font-size: 10.5px;
        font-weight: 900;
        padding: 3px 8px;
        border-radius: 6px;
        white-space: nowrap;
    }
    .pro-pill-paq {
        background: #0077ed;
        border: none !important;
        color: #ffffff;
        font-size: 11px;
        font-weight: 900;
        padding: 3px 10px;
        border-radius: 999px;
        white-space: nowrap;
        box-shadow: none !important;
    }
    .pro-pill-paq.done {
        background: #064e3b;
        border: none !important;
        color: #6ee7b7;
        box-shadow: none !important;
    }
    .pro-pill-dia {
        background: #1e293b;
        border: none !important;
        color: #e2e8f0;
        font-size: 10px;
        font-weight: 800;
        padding: 3px 8px;
        border-radius: 6px;
        white-space: nowrap;
    }
    .pro-pill-debe {
        background: #dc2626;
        border: none !important;
        color: #ffffff;
        font-size: 10.5px;
        font-weight: 900;
        padding: 3px 9px;
        border-radius: 6px;
        letter-spacing: 0.4px;
        white-space: nowrap;
    }
    .pro-pill-abono {
        background: #d97706;
        border: none !important;
        color: #ffffff;
        font-size: 10.5px;
        font-weight: 900;
        padding: 3px 9px;
        border-radius: 6px;
        letter-spacing: 0.4px;
        white-space: nowrap;
    }
    .pro-pill-pagado {
        background: #10b981;
        border: none !important;
        color: #ffffff;
        font-size: 10.5px;
        font-weight: 900;
        padding: 3px 9px;
        border-radius: 6px;
        letter-spacing: 0.4px;
        white-space: nowrap;
    }

    .pro-debt-card {
        background: #121827;
        border: none !important;
        border-radius: 13px;
        padding: 12px 14px;
        margin-bottom: 6px;
        box-shadow: none !important;
    }
    .pro-debt-card.paid {
        border: none !important;
        background: #0d1320;
        opacity: 0.58;
    }

    div.element-container:has(.ruta-btn-anchor) {
        display: none !important;
        height: 0 !important;
        margin: 0 !important;
    }

    /* TARJETAS DE TICKETS AMPLIAS Y COLORES SÓLIDOS */
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.ticket-card-full-anchor) {
        background: #ffffff !important;
        border-radius: 26px !important;
        border: none !important;
        box-shadow: none !important;
        padding: 0 18px 18px 18px !important;
        margin-bottom: 22px !important;
        overflow: hidden !important;
    }
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.ticket-card-pinned-anchor),
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.ticket-card-focused-anchor) {
        border: none !important;
        box-shadow: none !important;
    }

    .ticket-proto-wrapper {
        margin: 0 -18px 12px -18px;
    }
    .ticket-proto-header-blue {
        background: #0077ed !important;
        border-radius: 24px 24px 16px 16px;
        padding: 22px 22px 32px 22px;
        color: #ffffff;
        position: relative;
        border: none !important;
    }
    .ticket-proto-header-recoger {
        background: #ea580c !important;
        border-radius: 24px 24px 16px 16px;
        padding: 22px 22px 32px 22px;
        color: #ffffff;
        position: relative;
        border: none !important;
    }
    .ticket-proto-header-completed {
        background: #10b981 !important;
        border-radius: 24px 24px 16px 16px;
        padding: 22px 22px 32px 22px;
        color: #ffffff;
        position: relative;
        border: none !important;
    }
    .ticket-icon-box-ruta {
        width: 50px;
        height: 50px;
        border-radius: 15px;
        background: #005bb5 !important;
        border: none !important;
        display: flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
    }
    .ticket-icon-box-recoger {
        width: 50px;
        height: 50px;
        border-radius: 15px;
        background: #c2410c !important;
        border: none !important;
        display: flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
    }
    .ticket-icon-box-completed {
        width: 50px;
        height: 50px;
        border-radius: 15px;
        background: #059669 !important;
        border: none !important;
        display: flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
    }

    .ticket-capsula-dias-pill {
        background: #f8fafc;
        border-radius: 18px;
        padding: 8px 14px;
        margin: -22px 18px 0 18px;
        box-shadow: none !important;
        border: none !important;
        position: relative;
        z-index: 10;
        display: flex;
        align-items: center;
        justify-content: space-around;
        gap: 8px;
        flex-wrap: nowrap;
    }
    .dia-chip-base {
        flex: 1;
        text-align: center;
        padding: 6px 8px;
        border-radius: 11px;
        font-size: 11.5px;
        font-weight: 900;
        letter-spacing: 0.4px;
        background: #e2e8f0;
        color: #475569;
        border: none !important;
        white-space: nowrap;
    }
    .dia-chip-activo {
        flex: 1;
        text-align: center;
        padding: 6px 8px;
        border-radius: 11px;
        font-size: 11.5px;
        font-weight: 900;
        letter-spacing: 0.4px;
        color: #ffffff;
        box-shadow: none !important;
        border: none !important;
        white-space: nowrap;
    }

    div[data-testid="stVerticalBlockBorderWrapper"]:has(.ticket-card-full-anchor) div[data-testid="stPopover"] {
        margin-bottom: 8px !important;
    }
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.ticket-card-full-anchor) div[data-testid="stPopover"] > button {
        background: #f1f5f9 !important;
        color: #0f172a !important;
        border: none !important;
        border-radius: 12px !important;
        min-height: 40px !important;
        height: 40px !important;
        font-weight: 900 !important;
        font-size: 11px !important;
        letter-spacing: 0.3px !important;
        width: 100% !important;
        box-shadow: none !important;
    }
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.ticket-card-full-anchor) div[data-testid="stPopover"] > button p {
        color: #0f172a !important;
    }
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.ticket-card-full-anchor) div[data-testid="stPopover"] > button:hover {
        background: #e2e8f0 !important;
        color: #0077ed !important;
    }

    div.element-container:has(.pin-btn-anchor),
    div.element-container:has(.paq-btn-anchor),
    div.element-container:has(.scan-btn-anchor) {
        display: none !important;
        height: 0 !important;
    }
    div.element-container:has(.pin-btn-anchor) + div.element-container button,
    div.element-container:has(.paq-btn-anchor) + div.element-container button,
    div.element-container:has(.scan-btn-anchor) + div.element-container button {
        border-radius: 12px !important;
        height: 40px !important;
        min-height: 40px !important;
        font-size: 11px !important;
        font-weight: 900 !important;
        border: none !important;
        box-shadow: none !important;
    }

    @keyframes slideItemCarrusel {
        from { opacity: 0.35; transform: translateY(-6px); }
        to { opacity: 1; transform: translateY(0); }
    }

    div.element-container:has(.espejo-anchor-hidden) {
        display: none !important;
        margin: 0 !important;
        padding: 0 !important;
        height: 0 !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.espejo-anchor-hidden) {
        display: flex !important;
        flex-direction: row !important;
        flex-wrap: nowrap !important;
        align-items: stretch !important;
        margin-bottom: 8px !important;
        gap: 0.45rem !important;
        animation: slideItemCarrusel 0.28s ease-out;
    }
    div[data-testid="stHorizontalBlock"]:has(.espejo-anchor-hidden) > div[data-testid="column"]:first-child {
        width: 73% !important;
        flex: 1 1 73% !important;
        margin-bottom: 0 !important;
        display: flex !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.espejo-anchor-hidden) > div[data-testid="column"]:last-child {
        width: 27% !important;
        flex: 0 0 27% !important;
        margin-bottom: 0 !important;
        display: flex !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.espejo-anchor-hidden) > div[data-testid="column"] > div[data-testid="stVerticalBlock"],
    div[data-testid="stHorizontalBlock"]:has(.espejo-anchor-hidden) div.element-container,
    div[data-testid="stHorizontalBlock"]:has(.espejo-anchor-hidden) div[data-testid="stButton"] {
        width: 100% !important;
        height: 100% !important;
        display: flex !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.espejo-anchor-hidden) > div[data-testid="column"]:first-child button {
        height: 100% !important;
        min-height: 64px !important;
        padding: 13px 15px !important;
        border-radius: 14px !important;
        border: none !important;
        justify-content: flex-start !important;
        text-align: left !important;
        white-space: normal !important;
        box-shadow: none !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.espejo-anchor-hidden) > div[data-testid="column"]:first-child button p {
        font-size: 16.5px !important;
        font-weight: 900 !important;
        line-height: 1.28 !important;
        letter-spacing: 0.3px !important;
        white-space: normal !important;
        justify-content: flex-start !important;
        text-align: left !important;
        width: 100% !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.espejo-anchor-hidden) > div[data-testid="column"]:last-child button {
        height: 100% !important;
        min-height: 64px !important;
        padding: 13px 8px !important;
        border-radius: 14px !important;
        border: none !important;
        box-shadow: none !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.espejo-anchor-hidden) > div[data-testid="column"]:last-child button p {
        font-size: 13px !important;
        font-weight: 900 !important;
        letter-spacing: 0.4px !important;
    }

    /* BOTÓN FLOTANTE PENDIENTES + ESTADO RED */
    .fab-pendientes-floating {
        position: fixed;
        bottom: 52px;
        right: 16px;
        z-index: 1000;
        background: #0f172a;
        color: #ffffff !important;
        text-decoration: none !important;
        padding: 10px 15px;
        border-radius: 999px;
        font-weight: 900;
        font-size: 11.5px;
        letter-spacing: 0.5px;
        display: inline-flex;
        align-items: center;
        gap: 8px;
        box-shadow: none !important;
        border: none !important;
    }
    .fab-badge-count {
        background: #0077ed;
        color: #ffffff;
        font-family: 'JetBrains Mono', monospace;
        font-weight: 900;
        font-size: 12.5px;
        padding: 1px 8px;
        border-radius: 999px;
    }
    .fab-net-pill {
        display: inline-flex;
        align-items: center;
        gap: 5px;
        padding-left: 7px;
        border-left: 1px solid #334155;
        font-size: 9.5px;
        font-weight: 900;
        letter-spacing: 0.5px;
        color: #bbf7d0;
    }
    .fab-net-dot {
        width: 8px;
        height: 8px;
        border-radius: 50%;
        background-color: #22c55e;
        display: inline-block;
    }

    /* PRODUCCIÓN DE HOY EN AJUSTES */
    .ranking-card-top {
        background: #121827;
        border-radius: 14px;
        padding: 12px 14px;
        text-align: center;
        margin-bottom: 8px;
    }
    .ranking-medal-badge {
        display: inline-block;
        padding: 3px 11px;
        border-radius: 999px;
        font-size: 11px;
        font-weight: 900;
        letter-spacing: 0.5px;
        margin-bottom: 4px;
    }

    @media (max-width: 768px) {
        .ocultar-en-movil { display: none !important; }
        .block-container { padding-left: 2px !important; padding-right: 2px !important; }
        div[data-testid="column"] { width: 100% !important; flex: 1 1 100% !important; margin-bottom: 2px !important; }
        .header-logo-container { flex-direction: row !important; justify-content: space-between !important; align-items: center !important; padding: 0 2px !important; }
        .header-logo-img { height: 32px !important; display: block !important; }
        .header-title { font-size: 13.5px !important; }
        
        .card-master-title { font-size: 14px !important; }
        .card-master-num { font-size: 32px !important; }
        .card-master-container { min-height: 60px !important; padding: 8px 10px !important; border-radius: 10px !important; }

        div[data-testid="stVerticalBlockBorderWrapper"]:has(.ticket-card-full-anchor) {
            padding: 0 12px 14px 12px !important;
            border-radius: 22px !important;
        }
        .ticket-proto-wrapper {
            margin: 0 -12px 10px -12px;
        }
        .ticket-proto-header-blue,
        .ticket-proto-header-recoger,
        .ticket-proto-header-completed {
            padding: 18px 16px 28px 16px;
        }

        div[data-testid="stHorizontalBlock"]:has(.espejo-anchor-hidden) > div[data-testid="column"]:first-child button {
            min-height: 68px !important;
            padding: 14px 13px !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.espejo-anchor-hidden) > div[data-testid="column"]:first-child button p {
            font-size: 17px !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.espejo-anchor-hidden) > div[data-testid="column"]:last-child button {
            min-height: 68px !important;
            padding: 14px 8px !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.espejo-anchor-hidden) > div[data-testid="column"]:last-child button p {
            font-size: 12.5px !important;
        }

        .fab-pendientes-floating {
            bottom: 58px;
            right: 10px;
            padding: 9px 12px;
            font-size: 11px;
        }
    }
    </style>
""",
    unsafe_allow_html=True,
)


# 4. API DE LOYVERSE
@st.cache_data(ttl=5, show_spinner=False)
def obtener_recibos_hoy_cached(created_at_min_str):
    url = "https://api.loyverse.com/v1.0/receipts"
    params = {"created_at_min": created_at_min_str, "limit": 250}
    todos_los_recibos = []

    try:
        while True:
            response = requests.get(
                url, headers=HEADERS_LOYVERSE, params=params, timeout=4
            )
            if response.status_code != 200:
                break

            data = response.json()
            recibos = data.get("receipts", [])
            todos_los_recibos.extend(recibos)

            cursor = data.get("cursor")
            if not cursor:
                break
            params["cursor"] = cursor
    except Exception:
        pass

    return todos_los_recibos


def obtener_recibos_hoy():
    corte_utc = estado_global["hora_corte_utc"]
    if corte_utc.tzinfo is None:
        corte_utc = corte_utc.replace(tzinfo=timezone.utc)
    else:
        corte_utc = corte_utc.astimezone(timezone.utc)

    candado_activo = estado_global.get("candado_corte_activo", False)
    created_at_min = corte_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    recibos_crudos = obtener_recibos_hoy_cached(created_at_min)

    recibos_filtrados = []
    for recibo in recibos_crudos:
        if recibo.get("cancelled_at"):
            continue
        dt_recibo = parsear_fecha_recibo_utc(recibo)
        if candado_activo:
            if dt_recibo is not None and dt_recibo > corte_utc:
                recibos_filtrados.append(recibo)
        else:
            if dt_recibo is not None:
                if dt_recibo >= corte_utc:
                    recibos_filtrados.append(recibo)
            else:
                recibos_filtrados.append(recibo)

    tickets_manuales_filtrados = []
    for t_man in estado_global.get("tickets_manuales", []):
        dt_man = parsear_fecha_recibo_utc(t_man)
        if candado_activo and dt_man is not None and dt_man <= corte_utc:
            continue
        tickets_manuales_filtrados.append(t_man)

    return recibos_filtrados + tickets_manuales_filtrados


def renderizar_ficha_pedido_abierto(ficha, recibos_todos):
    if not ficha:
        return
    tid_f = ficha.get("ticket_id", "")
    rec_f = None
    for idx_r, r_item in enumerate(recibos_todos):
        if obtener_clave_unica_ticket(r_item, idx_r) == tid_f:
            rec_f = r_item
            break

    items_html = []
    if rec_f:
        for it in rec_f.get("line_items", []):
            q = it.get("quantity", 1)
            q_num = int(q) if float(q).is_integer() else q
            nom = str(it.get("item_name", "Producto")).upper()
            var = it.get("variant_name")
            if not var or var == "Default":
                var = it.get("option_values") or ""
            if isinstance(var, list):
                var = " / ".join([str(v.get("name") or v) for v in var if v])
            v_str = (
                f" ({var})"
                if var and var != "Default" and str(var).strip()
                else ""
            )
            items_html.append(
                f'<span style="background:#c2410c; border:none; color:#ffffff; padding:3px 9px; border-radius:8px; font-size:11.5px; font-weight:800;">{q_num}x {nom}{v_str}</span>'
            )

    productos_bloque = (
        f'<div style="display:flex; gap:6px; flex-wrap:wrap; margin-top:8px;">{"".join(items_html)}</div>'
        if items_html
        else ""
    )
    total_paq_f = int(ficha.get("total_paq", 1))
    cargados_f = int(
        estado_global["paquetes_cargados_tickets"].get(
            tid_f, ficha.get("cargados", total_paq_f)
        )
    )
    entregados_f = int(
        estado_global["paquetes_entregados_tickets"].get(
            tid_f, ficha.get("entregados", 0)
        )
    )

    st.markdown(
        f'<div class="ficha-scan-activa">'
        f'<div style="display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap;">'
        f'<div>'
        f'<div style="font-size:10px; font-weight:900; color:#fed7aa; letter-spacing:0.6px; text-transform:uppercase;">EN CAMIONETA · TICKET #{ficha.get("folio", "S/N")}</div>'
        f'<div style="font-size:18px; font-weight:900; color:#ffffff; margin-top:2px;">{ficha.get("cliente", "")}</div>'
        f'</div>'
        f'<div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">'
        f'<span class="pro-pill-code">COD: {ficha.get("codigo", "")}</span>'
        f'<span class="pro-pill-dia">{ficha.get("dia", "")}</span>'
        f'<span style="background:#c2410c; border:none; color:#ffffff; font-size:11px; font-weight:900; padding:3px 10px; border-radius:999px;">CARGADOS {cargados_f}/{total_paq_f} · ENTREGADOS {entregados_f}/{total_paq_f}</span>'
        f'</div>'
        f'</div>'
        f'{productos_bloque}'
        f'</div>',
        unsafe_allow_html=True,
    )


@st.dialog("PEDIDO DEL CLIENTE", width="large")
def mostrar_popup_dueno_pedido_ruta(ficha, recibos_todos):
    tid_p = ficha.get("ticket_id", "")
    rec_p = None
    for idx_r, r_item in enumerate(recibos_todos):
        if obtener_clave_unica_ticket(r_item, idx_r) == tid_p:
            rec_p = r_item
            break

    total_paq = int(
        estado_global["paquetes_tickets"].get(
            tid_p, ficha.get("total_paq", 1)
        )
    )
    cargados_act = min(
        total_paq,
        int(
            estado_global["paquetes_cargados_tickets"].get(
                tid_p, ficha.get("cargados", 0)
            )
        ),
    )
    ya_entregado = tid_p in estado_global["entregas_ruta_tickets"]
    entregados_act = (
        total_paq
        if ya_entregado
        else min(
            total_paq,
            int(
                estado_global["paquetes_entregados_tickets"].get(
                    tid_p, ficha.get("entregados", 0)
                )
            ),
        )
    )
    restantes_ent = max(0, total_paq - entregados_act)
    ya_pagado = tid_p in estado_global["pagos_ruta_tickets"]

    nota_cli = estado_global["notas_personalizadas_tickets"].get(tid_p, "")
    if not nota_cli and rec_p:
        nota_cli = (
            (rec_p.get("note") or rec_p.get("comment") or "").strip().upper()
        )

    monto_api = float(rec_p.get("total_money", 0) or 0.0) if rec_p else 0.0
    monto_man = float(
        estado_global["montos_manuales_tickets"].get(tid_p, 0.0) or 0.0
    )
    monto_tot = monto_api if monto_api > 0 else monto_man
    abonado_act = float(
        estado_global["abonos_ruta_tickets"].get(tid_p, 0.0) or 0.0
    )
    saldo_pend = 0.0 if ya_pagado else max(0.0, monto_tot - abonado_act)

    nota_html = (
        f'<div style="margin-top:8px; background:#78350f; border:none; color:#fef08a; padding:6px 10px; border-radius:8px; font-size:12px; font-weight:900;">NOTA: {nota_cli}</div>'
        if nota_cli
        else ""
    )

    if monto_tot > 0:
        if ya_pagado:
            monto_html = f'<span class="pro-pill-pagado">✓ PAGADO (${monto_tot:,.2f})</span>'
        else:
            monto_html = f'<span class="pro-pill-debe">POR COBRAR: ${saldo_pend:,.2f}</span>'
    else:
        monto_html = (
            '<span class="pro-pill-pagado">✓ PAGADO</span>'
            if ya_pagado
            else '<span class="pro-pill-debe">PAGO PENDIENTE</span>'
        )

    st.markdown(
        f'<div style="background:#1e3a8a; border:none; border-radius:16px; padding:16px; margin-bottom:12px;">'
        f'<div style="font-size:11px; font-weight:900; color:#7dd3fc; letter-spacing:0.6px; text-transform:uppercase;">DUEÑO DEL PEDIDO · TICKET #{ficha.get("folio", "S/N")}</div>'
        f'<div style="font-size:24px; font-weight:900; color:#ffffff; margin:4px 0 8px 0; line-height:1.15;">{ficha.get("cliente", "")}</div>'
        f'<div style="display:flex; gap:6px; flex-wrap:wrap; align-items:center;">'
        f'<span class="pro-pill-code">COD: {ficha.get("codigo", "")}</span>'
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
            "<div style='font-size:11px; font-weight:900; color:#38bdf8; letter-spacing:0.5px; margin-bottom:6px;'>ARTÍCULOS DEL PEDIDO:</div>",
            unsafe_allow_html=True,
        )
        for it in rec_p.get("line_items", []):
            q = it.get("quantity", 1)
            q_num = int(q) if float(q).is_integer() else q
            nom = str(it.get("item_name", "Producto")).upper()
            var = it.get("variant_name")
            if not var or var == "Default":
                var = it.get("option_values") or ""
            if isinstance(var, list):
                var = " / ".join([str(v.get("name") or v) for v in var if v])
            v_str = (
                f" ({var})"
                if var and var != "Default" and str(var).strip()
                else ""
            )
            st.markdown(
                f"<div style='background:#121827; border:none; border-radius:9px; padding:7px 11px; margin-bottom:5px; font-size:13px; font-weight:900; color:#f8fafc;'>"
                f"<span style='color:#38bdf8; font-family:JetBrains Mono, monospace;'>{q_num}X</span> {nom}{v_str}"
                f"</div>",
                unsafe_allow_html=True,
            )

    st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)

    c_pop1, c_pop2 = st.columns(2)
    with c_pop1:
        st.markdown(
            """
            <style>
            div.element-container:has(.btn-pop-ent-verde-anchor) {
                display: none !important;
                height: 0 !important;
                margin: 0 !important;
            }
            div.element-container:has(.btn-pop-ent-verde-anchor) + div.element-container button {
                background-color: #10b981 !important;
                background: #10b981 !important;
                color: #ffffff !important;
                border: none !important;
                box-shadow: none !important;
            }
            div.element-container:has(.btn-pop-ent-verde-anchor) + div.element-container button p {
                color: #ffffff !important;
                font-weight: 900 !important;
            }
            </style>
            <div class="btn-pop-ent-verde-anchor"></div>
            """,
            unsafe_allow_html=True,
        )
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


# 5. RENDERIZADO PRINCIPAL
@st.fragment(run_every=3)
def renderizar_aplicacion():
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

    if recibos:
        for recibo in recibos:
            if not recibo.get("es_manual"):
                dt_recibo = parsear_fecha_recibo_utc(recibo)
                if dt_recibo and (
                    ultima_hora_loyverse_utc is None
                    or dt_recibo > ultima_hora_loyverse_utc
                ):
                    ultima_hora_loyverse_utc = dt_recibo

            for item in recibo.get("line_items", []):
                nombre = item.get("item_name", "Producto")
                cantidad = item.get("quantity", 0)

                variante = item.get("variant_name")
                if not variante or variante == "Default":
                    variante = (
                        item.get("option_values")
                        or item.get("variant")
                        or item.get("options")
                        or ""
                    )

                if isinstance(variante, list):
                    variante = " / ".join(
                        [str(v.get("name") or v) for v in variante if v]
                    )
                elif isinstance(variante, dict):
                    variante = str(variante.get("name", ""))

                if variante and variante != "Default" and str(variante).strip():
                    nombre_completo = f"{nombre} ({variante})"
                else:
                    nombre_completo = nombre

                cant_num = (
                    int(cantidad) if float(cantidad).is_integer() else cantidad
                )
                conteo_productos[nombre_completo] = (
                    conteo_productos.get(nombre_completo, 0) + cant_num
                )

    ahora_epoch = time.time()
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
        if cantidad_anterior is None:
            if prod not in estado_global["tiempos_creacion_manual"]:
                estado_global["tiempos_creacion_manual"][prod] = ahora_epoch
            estado_global["cantidades_previas_productos"][prod] = cant_actual
        elif cant_actual > cantidad_anterior:
            estado_global["tiempos_creacion_manual"][prod] = ahora_epoch
            estado_global["cantidades_previas_productos"][prod] = cant_actual
        elif cant_actual < cantidad_anterior:
            estado_global["cantidades_previas_productos"][prod] = cant_actual

    if ultima_hora_loyverse_utc:
        hora_sync_loyverse = ultima_hora_loyverse_utc.astimezone(
            TZ_MEXICO
        ).strftime("%H:%M:%S")
    else:
        hora_sync_loyverse = "SIN RECIBOS"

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
            6, len(estado_global["colaboradores"])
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

    # ENCABEZADO
    col_hdr_left, col_hdr_mid, col_hdr_right = st.columns([0.45, 0.20, 0.35])

    with col_hdr_left:
        st.markdown(
            f'<div class="header-logo-container"><div class="header-left-group"><img src="{LOGO_URL}" class="header-logo-img" alt="Logo Mostacho"><div><h1 class="header-title">Tablero de Producción</h1><div class="sub-brand-line"><span>MOSTACHO BOTANAS</span><span class="sync-text-inline">| SYNC: {hora_sync_loyverse}</span>{candado_html}</div></div></div></div>',
            unsafe_allow_html=True,
        )

    with col_hdr_mid:
        st.markdown(
            f'<div class="ocultar-en-movil" style="display: flex; align-items: center; justify-content: center; height: 100%;"><div class="header-clock-large"><span>{hora_mexico_12h}</span></div></div>',
            unsafe_allow_html=True,
        )

    with col_hdr_right:
        c_nav1, c_nav2, c_nav3 = st.columns(3)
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

        def extraer_pedido_configurado(rec_p, idx_p):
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

            if not (nombre_efectivo and dia_efectivo):
                return None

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

            return {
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
            }

        pedidos_configurados = []
        ids_pedidos_activos = set()
        for idx_p, rec_p in enumerate(recibos):
            ped_obj = extraer_pedido_configurado(rec_p, idx_p)
            if ped_obj:
                pedidos_configurados.append(ped_obj)
                ids_pedidos_activos.add(ped_obj["ticket_id"])

        pedidos_para_pagos = list(pedidos_configurados)
        for idx_arch, rec_arch in enumerate(
            estado_global.get("tickets_archivados_pagos", [])
        ):
            tid_arch = obtener_clave_unica_ticket(
                rec_arch, 100000 + idx_arch
            )
            if tid_arch in ids_pedidos_activos:
                continue
            ped_arch = extraer_pedido_configurado(
                rec_arch, 100000 + idx_arch
            )
            if ped_arch:
                pedidos_para_pagos.append(ped_arch)

        # PROCESAR EVENTO DE CÁMARA / ESCÁNER (EVITANDO REAPERTURA POR RECARGA)
        if "kds_scan_close" in st.query_params:
            del st.query_params["kds_scan_close"]
            st.session_state.scanner_modal_config = None
            st.rerun()

        if "kds_scan_event" in st.query_params:
            raw_ev = st.query_params["kds_scan_event"]
            del st.query_params["kds_scan_event"]
            st.session_state.scanner_modal_config = None
            try:
                scan_data = json.loads(raw_ev)
                ts_ev = int(scan_data.get("ts", 0))
                if ts_ev != st.session_state.get("ultimo_ts_scan_procesado", 0):
                    st.session_state.ultimo_ts_scan_procesado = ts_ev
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
            st.rerun()

        subtab_activa = st.session_state.get("subtab_tickets_local", "GESTION")

        scan_cfg_modal = st.session_state.get("scanner_modal_config")
        if scan_cfg_modal:
            if subtab_activa in ("GESTION", "RUTA"):
                mostrar_popup_camara_escaner(
                    scan_cfg_modal.get("mode", "CARGAR_A_RUTA"),
                    ticket_id_fijo=scan_cfg_modal.get("ticket_id", ""),
                    titulo_ctx=scan_cfg_modal.get("titulo", ""),
                )
            else:
                st.session_state.scanner_modal_config = None

        total_pagos_pend_badge = sum(
            1 for p in pedidos_para_pagos if not p["pagado"]
        )

        # CÁPSULA DE NAVEGACIÓN (TABLETA Y WEB)
        st.markdown(
            '<div class="capsula-subtabs-anchor"></div>',
            unsafe_allow_html=True,
        )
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

        # SUBPESTAÑA 1A: GESTIÓN DE TICKETS
        if subtab_activa == "GESTION":
            col_gt_hdr, col_gt_scan = st.columns([0.62, 0.38])
            with col_gt_hdr:
                st.markdown("### TICKETS")
            with col_gt_scan:
                if st.button(
                    "ESCÁNER",
                    key="btn_escaner_global_tickets",
                    type="primary",
                    use_container_width=True,
                ):
                    st.session_state.scanner_modal_config = {
                        "mode": "CARGAR_A_RUTA",
                        "ticket_id": "",
                        "titulo": "SUBIR A RUTA",
                    }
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
                            nom_chk = it_chk.get("item_name", "Producto")
                            var_chk = it_chk.get("variant_name")
                            if not var_chk or var_chk == "Default":
                                var_chk = it_chk.get("option_values") or ""
                            if isinstance(var_chk, list):
                                var_chk = " / ".join(
                                    [
                                        str(v.get("name") or v)
                                        for v in var_chk
                                        if v
                                    ]
                                )
                            v_str_chk = (
                                f" ({var_chk})"
                                if var_chk
                                and var_chk != "Default"
                                and str(var_chk).strip()
                                else ""
                            )
                            uid_chk = (
                                f"{t_id_chk}_{idx_i_chk}_{nom_chk}{v_str_chk}"
                            )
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
                            <div style="width: 58px; height: 58px; border-radius: 16px; background: #064e3b; border: none; display: flex; align-items: center; justify-content: center; margin-bottom: 12px;">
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
                        f'<div style="background: #121827; border: none; border-radius: 12px; padding: 8px 12px; margin-bottom: 10px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px;"><span style="font-size: 11px; font-weight: 900; color: #ffffff; letter-spacing: 0.5px;">ENTREGAS:</span><div style="display: flex; gap: 6px; flex-wrap: wrap;">{"".join(badges_conteo_dias)}</div></div>',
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
                                nombre = item.get("item_name", "Producto")
                                variante = item.get("variant_name")
                                if not variante or variante == "Default":
                                    variante = item.get("option_values") or ""
                                if isinstance(variante, list):
                                    variante = " / ".join(
                                        [
                                            str(v.get("name") or v)
                                            for v in variante
                                            if v
                                        ]
                                    )

                                var_str = (
                                    f" ({variante})"
                                    if variante
                                    and variante != "Default"
                                    and str(variante).strip()
                                    else ""
                                )
                                item_key_uid = (
                                    f"{ticket_id}_{idx_item}_{nombre}{var_str}"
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
                            nota_banner_html = f'<div style="margin-top: 8px; display: inline-flex; align-items: center; gap: 6px; background: #78350f; border: none; color: #fef08a; padding: 4px 11px; border-radius: 9px; font-size: 11.5px; font-weight: 900; letter-spacing: 0.4px; text-transform: uppercase;"><svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline><line x1="16" y1="13" x2="8" y2="13"></line><line x1="16" y1="17" x2="8" y2="17"></line></svg><span>{texto_nota_banner}</span></div>'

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

                        tipo_entrega_raw = estado_global[
                            "tipos_entrega_tickets"
                        ].get(ticket_id, "PEDIDO EN RUTA")
                        es_recoger_casa = tipo_entrega_raw in (
                            "ENTREGA LOCAL",
                            "PASAR A RECOGER",
                        )

                        if completado:
                            clase_hdr_proto = "ticket-proto-header-completed"
                            clase_icon_proto = "ticket-icon-box-completed"
                            bg_pill_variante = "#059669"
                            color_texto_badge = "#059669"
                        elif es_recoger_casa:
                            clase_hdr_proto = "ticket-proto-header-recoger"
                            clase_icon_proto = "ticket-icon-box-recoger"
                            bg_pill_variante = "#c2410c"
                            color_texto_badge = "#c2410c"
                        else:
                            clase_hdr_proto = "ticket-proto-header-blue"
                            clase_icon_proto = "ticket-icon-box-ruta"
                            bg_pill_variante = "#005bb5"
                            color_texto_badge = "#005bb5"

                        badge_codigo_html = (
                            f'<span style="background: {bg_pill_variante}; color: #fef08a; border: none; padding: 4px 9px; border-radius: 999px; font-size: 10.5px; font-weight: 900; font-family: JetBrains Mono, monospace;">COD: {codigo_cli_hdr}</span>'
                            if codigo_cli_hdr
                            else ""
                        )
                        badge_manual_html = (
                            f'<span style="background: {bg_pill_variante}; color: #ffffff; border: none; padding: 4px 9px; border-radius: 999px; font-size: 10.5px; font-weight: 900;">MANUAL</span>'
                            if es_ticket_manual
                            else ""
                        )
                        badge_fijado_html = (
                            '<span style="background: #fbbf24; color: #0f172a; padding: 4px 9px; border-radius: 999px; font-size: 10.5px; font-weight: 900; letter-spacing: 0.4px;">FIJADO</span>'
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
                        badge_paquetes_html = f'<span style="background: {bg_pill_variante}; color: #ffffff; border: none; padding: 4px 10px; border-radius: 999px; font-size: 10.5px; font-weight: 900; letter-spacing: 0.4px;">{texto_badge_paq}</span>'

                        if es_recoger_casa:
                            tipo_entrega = "PASAR A RECOGER"
                            icono_svg_pedido = '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"></path><polyline points="9 22 9 12 15 12 15 22"></polyline></svg>'
                            badge_modalidad_html = f'<span style="background: {bg_pill_variante}; color: #ffffff; border: none; padding: 4px 10px; border-radius: 999px; font-size: 10.5px; font-weight: 900;">PASAR A RECOGER</span>'
                        else:
                            tipo_entrega = "PEDIDO EN RUTA"
                            icono_svg_pedido = '<svg width="25" height="25" viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><rect x="1" y="3" width="15" height="13" rx="1"></rect><polygon points="16 8 20 8 23 11 23 16 16 16 16 8"></polygon><circle cx="5.5" cy="18.5" r="2.5"></circle><circle cx="18.5" cy="18.5" r="2.5"></circle></svg>'
                            badge_modalidad_html = f'<span style="background: {bg_pill_variante}; color: #ffffff; border: none; padding: 4px 10px; border-radius: 999px; font-size: 10.5px; font-weight: 900;">PEDIDO EN RUTA</span>'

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
                            nom_c = it_c.get("item_name", "Producto")
                            var_c = it_c.get("variant_name")
                            if not var_c or var_c == "Default":
                                var_c = it_c.get("option_values") or ""
                            if isinstance(var_c, list):
                                var_c = " / ".join(
                                    [
                                        str(v.get("name") or v)
                                        for v in var_c
                                        if v
                                    ]
                                )
                            v_str_c = (
                                f" ({var_c})"
                                if var_c
                                and var_c != "Default"
                                and str(var_c).strip()
                                else ""
                            )
                            if (
                                f"{ticket_id}_{idx_c}_{nom_c}{v_str_c}"
                                in estado_global["tickets_completados_items"]
                            ):
                                listos_items_ticket += 1

                        badge_progreso_html = f'<span style="background: #ffffff; color: {color_texto_badge}; padding: 4px 11px; border-radius: 999px; font-size: 11px; font-weight: 900; letter-spacing: 0.4px;">{listos_items_ticket} / {total_items_ticket} LISTOS</span>'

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
                            f'<div style="display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; flex-wrap: wrap;">'
                            f'<div style="display: flex; align-items: center; gap: 14px;">'
                            f'<div class="{clase_icon_proto}">{icono_svg_pedido}</div>'
                            f"<div>"
                            f'<div style="font-weight: 900; color: #ffffff; font-size: 20px; letter-spacing: 0.4px; line-height: 1.15; text-transform: uppercase;">{titulo_principal}</div>'
                            f'<div style="font-weight: 700; color: #f8fafc; font-size: 12px; margin-top: 4px;">{sub_detalle} · {hora_ticket}</div>'
                            f"{nota_banner_html}"
                            f"</div>"
                            f"</div>"
                            f'<div style="display: flex; align-items: center; gap: 7px; flex-wrap: wrap;">'
                            f"{badge_fijado_html}{badge_codigo_html}{badge_manual_html}{badge_paquetes_html}{badge_progreso_html}{badge_modalidad_html}"
                            f"</div>"
                            f"</div>"
                            f"</div>"
                            f"{capsula_html}"
                            f"</div>"
                        )

                        with st.container(border=False):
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
                                    f"div.element-container:has(.{pin_cls}) + div.element-container button {{ background-color: {bg_pin} !important; background: {bg_pin} !important; color: {txt_pin} !important; border: none !important; height: 40px !important; min-height: 40px !important; border-radius: 12px !important; }}"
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
                                    f"div.element-container:has(.{paq_cls}) + div.element-container button {{ background-color: {bg_paq} !important; background: {bg_paq} !important; color: {txt_paq} !important; border: none !important; height: 40px !important; min-height: 40px !important; border-radius: 12px !important; }}"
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
                                    f"div.element-container:has(.{scan_cls}) + div.element-container button {{ background-color: #0077ed !important; background: #0077ed !important; color: #ffffff !important; border: none !important; height: 40px !important; min-height: 40px !important; border-radius: 12px !important; }}"
                                    f"div.element-container:has(.{scan_cls}) + div.element-container button p {{ color: #ffffff !important; font-size: 11px !important; }}"
                                    f"</style>"
                                    f'<div class="scan-btn-anchor {scan_cls}"></div>',
                                    unsafe_allow_html=True,
                                )
                                if st.button(
                                    "ESCANEAR",
                                    key=f"btn_scan_ticket_{ticket_id}",
                                    use_container_width=True,
                                ):
                                    st.session_state.scanner_modal_config = {
                                        "mode": "CARGAR_A_RUTA",
                                        "ticket_id": ticket_id,
                                        "titulo": titulo_principal,
                                    }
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
                                '<div style="display: flex; justify-content: space-between; align-items: center; margin: 6px 2px 8px 2px;"><span style="font-size: 11px; font-weight: 900; color: #0077ed; letter-spacing: 0.6px; text-transform: uppercase;">ARTÍCULOS DEL PEDIDO</span></div>',
                                unsafe_allow_html=True,
                            )

                            items_pendientes_ticket = []
                            items_terminados_ticket = []

                            for idx_item, item in enumerate(line_items):
                                nombre = item.get("item_name", "Producto")
                                cantidad = item.get("quantity", 0)

                                variante = item.get("variant_name")
                                if not variante or variante == "Default":
                                    variante = item.get("option_values") or ""
                                if isinstance(variante, list):
                                    variante = " / ".join(
                                        [
                                            str(v.get("name") or v)
                                            for v in variante
                                            if v
                                        ]
                                    )

                                var_str = (
                                    f" ({variante})"
                                    if variante
                                    and variante != "Default"
                                    and str(variante).strip()
                                    else ""
                                )
                                nombre_completo = f"{nombre}{var_str}"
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
                                        '<div style="display: flex; align-items: center; gap: 8px; margin: 6px 0 8px 0;"><div style="flex: 1; height: 1px; background: #10b981;"></div><span style="font-size: 9.5px; font-weight: 900; color: #10b981; letter-spacing: 0.6px; text-transform: uppercase;">LISTOS EN ESTE TICKET</span><div style="flex: 1; height: 1px; background: #10b981;"></div></div>',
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
                                    ahora_epoch - tiempo_creacion < 30
                                ) and not esta_listo

                                sufijo_colab = (
                                    f" · {colab_asignado_tablero}"
                                    if colab_asignado_tablero
                                    else ""
                                )
                                btn_text = f"{cant_num}X {nombre_completo}{sufijo_colab}"

                                if esta_listo:
                                    bg_btn = "#10b981"
                                    estilo_tachado_css = "text-decoration: line-through !important; text-decoration-thickness: 2.5px !important; text-decoration-color: rgba(255, 255, 255, 0.9) !important; opacity: 0.88 !important;"
                                elif es_nuevo_azul:
                                    bg_btn = "#0077ed"
                                    estilo_tachado_css = ""
                                elif es_urgente_prod:
                                    bg_btn = "#b91c1c"
                                    estilo_tachado_css = ""
                                elif colab_asignado_tablero:
                                    bg_btn = "#ea580c"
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
                                        f'<style>div.element-container:has(.{anchor_cls}) + div.element-container button {{ background-color: {bg_btn} !important; background: {bg_btn} !important; border: none !important; color: #ffffff !important; min-height: 64px !important; height: 100% !important; padding: 13px 15px !important; }} div.element-container:has(.{anchor_cls}) + div.element-container button p {{ font-size: 16.5px !important; line-height: 1.28 !important; {estilo_tachado_css} }}</style><div class="espejo-anchor-hidden {anchor_cls}" data-kds-offline-action="toggle_ticket_item" data-kds-offline-target="{item_key_uid}"></div>',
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
                        st.markdown("---")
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
                f'<div style="display: flex; align-items: center; gap: 10px;">'
                f'<h3 style="margin: 0; font-size: 18px; font-weight: 900; color: #f8fafc; letter-spacing: 0.5px;">RUTA DE ENTREGA</h3>'
                f'<span style="background: #1e3a8a; border: none; color:#7dd3fc; font-size:10.5px; font-weight:900; padding:3px 9px; border-radius:999px;">{fecha_hoy_rep}</span>'
                f'</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

            col_sc_info, col_sc_cam = st.columns([0.60, 0.40])
            with col_sc_info:
                st.markdown(
                    "<div style='background:#121827; border:none; border-radius:10px; padding:8px 12px; font-size:12px; font-weight:800; color:#bae6fd;'>"
                    "Escanea o teclea un código para subir el pedido a #1 en naranja."
                    "</div>",
                    unsafe_allow_html=True,
                )
            with col_sc_cam:
                if st.button(
                    "ESCANEAR",
                    key="btn_abrir_camara_ruta",
                    type="primary",
                    use_container_width=True,
                ):
                    st.session_state.scanner_modal_config = {
                        "mode": "ENTREGAR",
                        "ticket_id": "",
                        "titulo": "ESCANEAR EN RUTA",
                    }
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
                escaneados_ruta_set = estado_global.get(
                    "tickets_escaneados_ruta", set()
                )

                st.markdown("<div style='height:6px;'></div>", unsafe_allow_html=True)

                for idx_vis, ped in enumerate(paradas_visibles):
                    tid_r = ped["ticket_id"]
                    es_ent = ped["entregado"]
                    es_pag = ped["pagado"]
                    es_escaneado_card = (
                        bool(tid_foco_ruta) and tid_r == tid_foco_ruta
                    ) or (tid_r in escaneados_ruta_set)

                    if (
                        es_ent
                        and not mostro_div_entregados
                        and not solo_pend_ruta
                    ):
                        mostro_div_entregados = True
                        st.markdown(
                            '<div style="display: flex; align-items: center; gap: 8px; margin: 14px 0 8px 0;"><div style="flex: 1; height: 1px; background: #10b981;"></div><span style="font-size: 10px; font-weight: 800; color: #34d399; letter-spacing: 0.6px; text-transform: uppercase;">PARADAS ENTREGADAS</span><div style="flex: 1; height: 1px; background: #10b981;"></div></div>',
                            unsafe_allow_html=True,
                        )

                    if es_ent:
                        clase_card = "pro-stop-card done"
                        clase_icon_box = "pro-truck-icon-box done"
                        clase_num = "pro-stop-num done"
                        clase_paq = "pro-pill-paq done"
                    elif es_escaneado_card:
                        clase_card = "pro-stop-card scanned"
                        clase_icon_box = "pro-truck-icon-box scanned"
                        clase_num = "pro-stop-num scanned"
                        clase_paq = "pro-pill-paq"
                    else:
                        clase_card = "pro-stop-card"
                        clase_icon_box = "pro-truck-icon-box"
                        clase_num = "pro-stop-num"
                        clase_paq = "pro-pill-paq"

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
                        '<span style="background:#c2410c; border:none; color:#ffffff; font-size:10px; font-weight:900; padding:3px 9px; border-radius:6px; letter-spacing:0.4px;">✓ ESCANEADO</span>'
                        if (es_escaneado_card and not es_ent)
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

                    color_meta_stop = (
                        "#ffffff"
                        if (es_escaneado_card and not es_ent)
                        else "#bae6fd"
                    )
                    tarjeta_stop_html = (
                        f'<div class="{clase_card}">'
                        f'<div style="display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap;">'
                        f'<div style="display:flex; align-items:center; gap:10px;">'
                        f'<div class="{clase_icon_box}">{icono_entrega_svg}</div>'
                        f'<div>'
                        f'<div style="font-size:15.5px; font-weight:900; {estilo_cli}">'
                        f'<span class="{clase_num}">#{idx_vis + 1}</span>{ped["cliente"]}'
                        f'</div>'
                        f'<div style="font-size:11px; font-weight:700; color:{color_meta_stop}; margin-top:3px;">{txt_meta}</div>'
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
                        bg_e = "#10b981" if es_ent else "#0077ed"
                        st.markdown(
                            f'<style>div.element-container:has(.{cls_ent}) + div.element-container button {{ background-color: {bg_e} !important; background: {bg_e} !important; border: none !important; height: 34px !important; min-height: 34px !important; }}</style>'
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
                        bg_p = "#059669" if es_pag else "#dc2626"
                        st.markdown(
                            f'<style>div.element-container:has(.{cls_pag}) + div.element-container button {{ background-color: {bg_p} !important; background: {bg_p} !important; border: none !important; color: #ffffff !important; height: 34px !important; min-height: 34px !important; }}</style>'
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

        # SUBPESTAÑA 1C: PAGOS PENDIENTES (BLINDADOS CONTRA BORRADO)
        elif subtab_activa == "PAGOS":
            if not st.session_state.get("pagos_admin_desbloqueado", False):
                st.markdown(
                    '<div class="admin-lock-box">'
                    '<div style="width:48px; height:48px; border-radius:14px; background:#7f1d1d; border:none; display:flex; align-items:center; justify-content:center; color:#fca5a5; margin:0 auto 12px auto;">'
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
                        '<div style="width:40px; height:40px; border-radius:12px; background:#7f1d1d; border:none; display:flex; align-items:center; justify-content:center; color:#fca5a5;">'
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

                if pedidos_para_pagos:
                    pendientes_cobro = [
                        p for p in pedidos_para_pagos if not p["pagado"]
                    ]
                    ya_cobrados = [
                        p for p in pedidos_para_pagos if p["pagado"]
                    ]

                    saldo_total_pend = sum(
                        p["saldo_restante"] for p in pendientes_cobro
                    )
                    saldo_total_cobrado = sum(
                        p["abonado"] for p in pedidos_para_pagos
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

                            if monto_tot_c > 0:
                                badge_saldo_html = f'<span class="pro-pill-debe">RESTAN ${restante_c:,.2f}</span>'
                                detalle_financiero_html = (
                                    f'<div style="display:flex; gap:10px; flex-wrap:wrap; margin-top:6px; padding-top:6px; border-top:none; font-size:11.5px; font-weight:800;">'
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
                                    f'<div style="margin-top:6px; padding-top:6px; border-top:none; font-size:11px; font-weight:800; color:#fde68a;">ABONOS: ${abonado_c:,.2f}</div>'
                                    if abonado_c > 0
                                    else ""
                                )

                            tarjeta_deuda_html = (
                                f'<div class="pro-debt-card">'
                                f'<div style="display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap;">'
                                f'<div style="font-size:15px; font-weight:900; color:#f8fafc;">{ped_c["cliente"]}</div>'
                                f'<div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">'
                                f'{badge_saldo_html}'
                                f'<span class="pro-pill-dia">{ped_c["dia"]}</span>'
                                f'</div>'
                                f'</div>'
                                f'<div style="font-size:11px; font-weight:700; color:#94a3b8; margin-top:4px;">'
                                f'TICKET #{ped_c["folio"]} · {txt_paq_c} · {estado_ent_txt}'
                                f'</div>'
                                f'{detalle_financiero_html}'
                                f'</div>'
                            )
                            st.markdown(tarjeta_deuda_html, unsafe_allow_html=True)

                            if monto_tot_c <= 0:
                                col_tot_m1, col_tot_m2 = st.columns([0.62, 0.38])
                                with col_tot_m1:
                                    nuevo_tot_m = st.number_input(
                                        f"Total pedido {tid_c}",
                                        min_value=0.0,
                                        value=0.0,
                                        step=100.0,
                                        format="%.2f",
                                        label_visibility="collapsed",
                                        key=f"inp_tot_man_{tid_c}",
                                    )
                                with col_tot_m2:
                                    if st.button(
                                        "FIJAR TOTAL",
                                        key=f"btn_fijar_tot_{tid_c}",
                                        use_container_width=True,
                                    ):
                                        if nuevo_tot_m > 0:
                                            estado_global[
                                                "montos_manuales_tickets"
                                            ][tid_c] = float(nuevo_tot_m)
                                            disparar_sync()
                                            st.toast(
                                                f"Total fijado en ${nuevo_tot_m:,.2f}"
                                            )
                                            st.rerun()

                            c_ab_inp, c_ab_btn, c_liq_btn = st.columns(
                                [0.36, 0.28, 0.36]
                            )
                            with c_ab_inp:
                                monto_abonar_val = st.number_input(
                                    f"Abono {tid_c}",
                                    min_value=0.0,
                                    value=0.0,
                                    step=100.0,
                                    format="%.2f",
                                    label_visibility="collapsed",
                                    key=f"inp_abono_{tid_c}",
                                )
                            with c_ab_btn:
                                cls_ab_b = f"btn-abono-{tid_c}"
                                st.markdown(
                                    f'<style>div.element-container:has(.{cls_ab_b}) + div.element-container button {{ background-color: #0077ed !important; background: #0077ed !important; border: none !important; color: #ffffff !important; height: 36px !important; min-height: 36px !important; }}</style>'
                                    f'<div class="ruta-btn-anchor {cls_ab_b}"></div>',
                                    unsafe_allow_html=True,
                                )
                                if st.button(
                                    "+ ABONAR",
                                    key=f"btn_reg_abono_{tid_c}",
                                    use_container_width=True,
                                ):
                                    registrar_abono_ticket(
                                        tid_c, monto_abonar_val, monto_tot_c
                                    )
                                    st.rerun()
                            with c_liq_btn:
                                cls_pag_c = f"ruta-pag-sub-{tid_c}"
                                st.markdown(
                                    f'<style>div.element-container:has(.{cls_pag_c}) + div.element-container button {{ background-color: #10b981 !important; background: #10b981 !important; border: none !important; color: #ffffff !important; height: 36px !important; min-height: 36px !important; }}</style>'
                                    f'<div class="ruta-btn-anchor {cls_pag_c}" data-kds-offline-action="toggle_pago_ruta" data-kds-offline-target="{tid_c}"></div>',
                                    unsafe_allow_html=True,
                                )
                                if st.button(
                                    "✓ LIQUIDAR",
                                    key=f"btn_cobrar_ped_{tid_c}",
                                    use_container_width=True,
                                ):
                                    if monto_tot_c > 0:
                                        estado_global["abonos_ruta_tickets"][
                                            tid_c
                                        ] = monto_tot_c
                                    alternar_pago_ruta(tid_c)
                                    st.rerun()

                            if abonado_c > 0:
                                if st.button(
                                    "REINICIAR ABONOS",
                                    key=f"btn_reset_abonos_{tid_c}",
                                    use_container_width=True,
                                ):
                                    limpiar_abonos_ticket(tid_c)
                                    st.rerun()

                            st.markdown(
                                "<div style='height:6px;'></div>",
                                unsafe_allow_html=True,
                            )
                    else:
                        st.success("Sin pagos pendientes.")

                    if ya_cobrados:
                        st.markdown("---")
                        st.markdown("#### PAGADOS")
                        for ped_p in ya_cobrados:
                            tid_p_ok = ped_p["ticket_id"]
                            monto_p_str = (
                                f"${ped_p['monto']:,.2f}"
                                if ped_p["monto"] > 0
                                else (
                                    f"${ped_p['abonado']:,.2f}"
                                    if ped_p["abonado"] > 0
                                    else ""
                                )
                            )

                            tarjeta_pagado_html = (
                                f'<div class="pro-debt-card paid">'
                                f'<div style="display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap;">'
                                f'<div style="font-size:14px; font-weight:800; color:#cbd5e1;">{ped_p["cliente"]}</div>'
                                f'<div style="display:flex; align-items:center; gap:6px;">'
                                f'<span class="pro-pill-pagado">✓ PAGADO {monto_p_str}</span>'
                                f'<span class="pro-pill-dia">{ped_p["dia"]}</span>'
                                f'</div>'
                                f'</div>'
                                f'<div style="font-size:10.5px; font-weight:700; color:#64748b; margin-top:3px;">TICKET #{ped_p["folio"]}</div>'
                                f'</div>'
                            )
                            st.markdown(
                                tarjeta_pagado_html, unsafe_allow_html=True
                            )

                            if st.button(
                                "DEVOLVER A PENDIENTE",
                                key=f"btn_desmarcar_pago_{tid_p_ok}",
                                use_container_width=True,
                            ):
                                limpiar_abonos_ticket(tid_p_ok)
                                st.rerun()
                else:
                    st.info("Sin pedidos configurados para controlar pagos.")

    # SECCIÓN 2: AJUSTES DEL SISTEMA
    elif st.session_state.vista_local == "AJUSTES":
        st.markdown("### AJUSTES")

        with st.expander("PRODUCCIÓN DE HOY", expanded=True):
            ranking_dict = estado_global.get("ranking_colaboradores", {})
            lista_colabs_base = estado_global.get("colaboradores", [])
            todos_nombres_rk = list(
                dict.fromkeys(
                    list(ranking_dict.keys()) + list(lista_colabs_base)
                )
            )
            datos_ranking = []
            for nom_rk in todos_nombres_rk:
                if nom_rk and str(nom_rk).strip():
                    pts = ranking_dict.get(nom_rk, 0)
                    pts_fmt = (
                        int(pts)
                        if isinstance(pts, float) and pts.is_integer()
                        else pts
                    )
                    datos_ranking.append((nom_rk, pts_fmt))

            datos_ranking.sort(key=lambda x: (-x[1], x[0]))
            activos_con_puntos = [x for x in datos_ranking if x[1] > 0]

            if activos_con_puntos:
                top_3 = activos_con_puntos[:3]
                cols_podio = st.columns(len(top_3))
                medallas_estilo = [
                    ("1° LUGAR", "#f59e0b", "#0f172a"),
                    ("2° LUGAR", "#94a3b8", "#0f172a"),
                    ("3° LUGAR", "#b45309", "#ffffff"),
                ]
                for idx_p, (nom_p, pts_p) in enumerate(top_3):
                    etiq_m, bg_m, txt_m = medallas_estilo[idx_p]
                    with cols_podio[idx_p]:
                        st.markdown(
                            f'<div class="ranking-card-top">'
                            f'<div class="ranking-medal-badge" style="background:{bg_m}; color:{txt_m};">{etiq_m}</div>'
                            f'<div style="font-size:15px; font-weight:900; color:#ffffff; margin-top:4px;">{nom_p}</div>'
                            f'<div style="font-family:JetBrains Mono, monospace; font-size:24px; font-weight:900; color:#38bdf8; margin-top:2px;">{pts_p}</div>'
                            f'<div style="font-size:10px; font-weight:800; color:#94a3b8;">PIEZAS</div>'
                            f'</div>',
                            unsafe_allow_html=True,
                        )

                st.markdown(
                    "<div style='font-size:11px; font-weight:900; color:#9ca3af; margin:8px 0 6px 0;'>DESGLOSE GENERAL:</div>",
                    unsafe_allow_html=True,
                )
                for pos_i, (nom_r, pts_r) in enumerate(datos_ranking, start=1):
                    color_pts = "#34d399" if pts_r > 0 else "#64748b"
                    st.markdown(
                        f'<div style="background:#121827; border-radius:10px; padding:8px 12px; margin-bottom:5px; display:flex; justify-content:space-between; align-items:center;">'
                        f'<span style="font-size:12.5px; font-weight:900; color:#f8fafc;">#{pos_i} · {nom_r}</span>'
                        f'<span style="font-family:JetBrains Mono, monospace; font-size:13px; font-weight:900; color:{color_pts};">{pts_r} pzas</span>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )
            else:
                st.info(
                    "Aún no hay piezas terminadas asignadas hoy. Cuando completes tareas asignadas aparecerán aquí."
                )

            if st.button(
                "REINICIAR PRODUCCIÓN DE HOY",
                key="btn_reset_ranking_colabs",
                use_container_width=True,
            ):
                estado_global["ranking_colaboradores"].clear()
                disparar_sync()
                st.toast("Conteo de producción reiniciado")
                st.rerun()

        with st.expander("PEDIDO MANUAL"):
            clientes_db_manual = estado_global.get("clientes_base", [])
            if clientes_db_manual:
                opciones_cli_man = ["MANUAL / NUEVO"] + [
                    f"{c['codigo']} · {c['nombre']}"
                    for c in clientes_db_manual
                ]
                st.selectbox(
                    "Cliente guardado:",
                    options=opciones_cli_man,
                    key="sel_cli_manual_form",
                    on_change=aplicar_cliente_frecuente_manual_form_callback,
                )

            with st.form("form_ticket_manual", clear_on_submit=True):
                col_tm1, col_tm2, col_tm3 = st.columns([0.28, 0.44, 0.28])
                with col_tm1:
                    codigo_manual_t = st.text_input(
                        "Código:", key="inp_cod_manual_t"
                    )
                with col_tm2:
                    cliente_manual_t = st.text_input(
                        "Cliente:", key="inp_cli_manual_t"
                    )
                with col_tm3:
                    paquetes_manual_t = st.number_input(
                        "Paquetes:",
                        min_value=1,
                        max_value=50,
                        value=1,
                        step=1,
                        key="inp_paq_manual_t",
                    )

                col_tm_d1, col_tm_d2 = st.columns(2)
                with col_tm_d1:
                    dias_activos_tm = estado_global.get(
                        "dias_entrega_activos",
                        ["MIÉRCOLES", "JUEVES", "VIERNES"],
                    )
                    dia_manual_t = st.selectbox(
                        "Día:",
                        options=["SIN ASIGNAR"] + dias_activos_tm,
                        key="sel_dia_manual_t",
                    )
                with col_tm_d2:
                    modalidad_manual_t = st.selectbox(
                        "Modalidad:",
                        options=["PEDIDO EN RUTA", "PASAR A RECOGER"],
                        key="sel_mod_manual_t",
                    )

                col_tm_m1, col_tm_m2 = st.columns([0.36, 0.64])
                with col_tm_m1:
                    monto_manual_t = st.number_input(
                        "Monto ($):",
                        min_value=0.0,
                        value=0.0,
                        step=50.0,
                        format="%.2f",
                        key="inp_monto_manual_t",
                    )
                with col_tm_m2:
                    nota_manual_t = st.text_input(
                        "Nota:", key="inp_nota_manual_t"
                    )

                productos_manual_t_txt = st.text_area(
                    "Productos (1 por línea):",
                    height=110,
                    key="txt_prods_manual_t",
                )

                btn_crear_ticket_manual = st.form_submit_button(
                    "CREAR PEDIDO", use_container_width=True
                )

                if btn_crear_ticket_manual:
                    items_parseados = parsear_lineas_productos_manuales(
                        productos_manual_t_txt
                    )
                    if not items_parseados:
                        st.error("Agrega al menos un producto.")
                    else:
                        cod_m_clean = codigo_manual_t.strip().upper()
                        nom_m_clean = cliente_manual_t.strip().upper()
                        if cod_m_clean and nom_m_clean:
                            dueno_m = buscar_cliente_en_base(
                                codigo=cod_m_clean
                            )
                            if (
                                dueno_m
                                and dueno_m["nombre"] != nom_m_clean
                            ):
                                st.error(
                                    f"El código {cod_m_clean} ya pertenece exclusivamente a {dueno_m['nombre']}."
                                )
                                st.stop()
                            guardar_cliente_en_base(
                                cod_m_clean,
                                nom_m_clean,
                                dia_habitual=(
                                    dia_manual_t
                                    if dia_manual_t != "SIN ASIGNAR"
                                    else ""
                                ),
                                modalidad_habitual=modalidad_manual_t,
                            )

                        ahora_utc_tm = datetime.now(timezone.utc)
                        nuevo_id_tm = f"manual_{int(time.time() * 1000)}"
                        consecutivo_m = (
                            len(estado_global["tickets_manuales"]) + 1
                        )
                        folio_m = f"M-{consecutivo_m:02d}"

                        nuevo_recibo_manual = {
                            "id": nuevo_id_tm,
                            "receipt_number": folio_m,
                            "created_at": ahora_utc_tm.isoformat(),
                            "receipt_date": ahora_utc_tm.isoformat(),
                            "customer_name": nom_m_clean,
                            "note": nota_manual_t.strip().upper(),
                            "total_money": float(monto_manual_t),
                            "line_items": items_parseados,
                            "es_manual": True,
                        }
                        estado_global["tickets_manuales"].append(
                            nuevo_recibo_manual
                        )
                        estado_global["paquetes_tickets"][nuevo_id_tm] = int(
                            paquetes_manual_t
                        )
                        if float(monto_manual_t) > 0:
                            estado_global["montos_manuales_tickets"][
                                nuevo_id_tm
                            ] = float(monto_manual_t)
                        if cod_m_clean:
                            estado_global["codigos_clientes_tickets"][
                                nuevo_id_tm
                            ] = cod_m_clean
                        if nom_m_clean:
                            estado_global["titulos_personalizados_tickets"][
                                nuevo_id_tm
                            ] = nom_m_clean
                        if dia_manual_t != "SIN ASIGNAR":
                            estado_global["dias_entrega_tickets"][
                                nuevo_id_tm
                            ] = dia_manual_t
                        estado_global["tipos_entrega_tickets"][
                            nuevo_id_tm
                        ] = modalidad_manual_t
                        estado_global["ultimo_ping_sonido_id"] += 1
                        estado_global["descartar_celebracion_tickets"] = False
                        disparar_sync()
                        st.toast(f"Pedido {folio_m} creado")
                        st.rerun()

            if estado_global.get("tickets_manuales"):
                st.markdown("---")
                for idx_tm, t_man in enumerate(
                    list(estado_global["tickets_manuales"])
                ):
                    tid_m = t_man.get("id")
                    fol_m = t_man.get("receipt_number", "M-00")
                    cli_m = (
                        estado_global["titulos_personalizados_tickets"].get(
                            tid_m
                        )
                        or t_man.get("customer_name")
                        or "SIN CLIENTE"
                    )
                    c_tm_info, c_tm_del = st.columns([0.72, 0.28])
                    with c_tm_info:
                        st.markdown(
                            f"<div style='background:#121827; padding:7px 10px; border-radius:8px; border:none; font-size:12px; font-weight:800; color:#e2e8f0;'>#{fol_m} · {cli_m} ({len(t_man.get('line_items', []))} items)</div>",
                            unsafe_allow_html=True,
                        )
                    with c_tm_del:
                        if st.button(
                            "ELIMINAR",
                            key=f"del_tman_{tid_m}_{idx_tm}",
                            use_container_width=True,
                        ):
                            estado_global["tickets_manuales"] = [
                                x
                                for x in estado_global["tickets_manuales"]
                                if x.get("id") != tid_m
                            ]
                            estado_global["paquetes_tickets"].pop(tid_m, None)
                            estado_global["paquetes_cargados_tickets"].pop(
                                tid_m, None
                            )
                            estado_global["paquetes_entregados_tickets"].pop(
                                tid_m, None
                            )
                            estado_global["codigos_clientes_tickets"].pop(
                                tid_m, None
                            )
                            estado_global["entregas_ruta_tickets"].discard(
                                tid_m
                            )
                            estado_global["pagos_ruta_tickets"].discard(tid_m)
                            estado_global["abonos_ruta_tickets"].pop(
                                tid_m, None
                            )
                            estado_global["montos_manuales_tickets"].pop(
                                tid_m, None
                            )
                            estado_global["tickets_fijados"].discard(tid_m)
                            disparar_sync()
                            st.toast(f"Pedido {fol_m} eliminado")
                            st.rerun()

        with st.expander("CLIENTES FRECUENTES"):
            clientes_guardados = estado_global.get("clientes_base", [])

            st.markdown(
                "<div style='font-size:11px; font-weight:900; color:#38bdf8; margin-bottom:4px;'>AGREGAR NUEVO CLIENTE:</div>",
                unsafe_allow_html=True,
            )
            with st.form("form_agregar_cliente_base", clear_on_submit=True):
                c_cb1, c_cb2 = st.columns([0.36, 0.64])
                with c_cb1:
                    cod_cb_nuevo = st.text_input("Código:")
                with c_cb2:
                    nom_cb_nuevo = st.text_input("Nombre:")
                c_cb3, c_cb4 = st.columns(2)
                with c_cb3:
                    dia_cb_nuevo = st.selectbox(
                        "Día habitual:",
                        options=["SIN DÍA FIJO"] + TODOS_LOS_DIAS_SEMANA,
                    )
                with c_cb4:
                    mod_cb_nuevo = st.selectbox(
                        "Modalidad habitual:",
                        options=["PEDIDO EN RUTA", "PASAR A RECOGER"],
                    )
                btn_guardar_cb = st.form_submit_button(
                    "GUARDAR CLIENTE", use_container_width=True
                )
                if btn_guardar_cb:
                    ok_save, msg_save = guardar_cliente_en_base(
                        cod_cb_nuevo,
                        nom_cb_nuevo,
                        dia_habitual=(
                            dia_cb_nuevo
                            if dia_cb_nuevo != "SIN DÍA FIJO"
                            else ""
                        ),
                        modalidad_habitual=mod_cb_nuevo,
                    )
                    if ok_save:
                        st.toast(msg_save)
                        st.rerun()
                    else:
                        st.error(msg_save)

            if clientes_guardados:
                st.markdown("---")
                busq_cli = st.text_input(
                    "Buscar cliente o código:",
                    key="inp_buscar_cli_base",
                ).strip().upper()
                filtrados_cb = [
                    c
                    for c in clientes_guardados
                    if not busq_cli
                    or busq_cli in c.get("codigo", "")
                    or busq_cli in c.get("nombre", "")
                ]
                for c_item in filtrados_cb:
                    cod_i = c_item["codigo"]
                    nom_i = c_item["nombre"]
                    dia_i = c_item.get("dia_habitual") or "SIN DÍA"
                    mod_i = c_item.get(
                        "modalidad_habitual", "PEDIDO EN RUTA"
                    )
                    c_i1, c_i2, c_i3 = st.columns([0.60, 0.20, 0.20])
                    with c_i1:
                        st.markdown(
                            f"<div style='background:#121827; padding:7px 10px; border-radius:8px; border:none; font-size:12px; font-weight:800; color:#f8fafc;'>"
                            f"<span style='color:#d8b4fe; font-family:JetBrains Mono, monospace;'>[{cod_i}]</span> {nom_i} · <span style='color:#7dd3fc;'>{dia_i}</span> · <span style='color:#94a3b8;'>{mod_i}</span>"
                            f"</div>",
                            unsafe_allow_html=True,
                        )
                    with c_i2:
                        if st.button(
                            "EDITAR",
                            key=f"edit_cb_{cod_i}",
                            use_container_width=True,
                        ):
                            st.session_state.cliente_editando_codigo = (
                                None
                                if st.session_state.get(
                                    "cliente_editando_codigo"
                                )
                                == cod_i
                                else cod_i
                            )
                            st.rerun()
                    with c_i3:
                        if st.button(
                            "BORRAR",
                            key=f"del_cb_{cod_i}",
                            use_container_width=True,
                        ):
                            if (
                                st.session_state.get("cliente_editando_codigo")
                                == cod_i
                            ):
                                st.session_state.cliente_editando_codigo = None
                            eliminar_cliente_de_base(cod_i)
                            st.toast(f"Cliente {nom_i} eliminado")
                            st.rerun()

                    if (
                        st.session_state.get("cliente_editando_codigo")
                        == cod_i
                    ):
                        with st.form(key=f"form_edit_cli_{cod_i}"):
                            ec1, ec2 = st.columns([0.36, 0.64])
                            with ec1:
                                cod_edit_val = st.text_input(
                                    "Código:",
                                    value=cod_i,
                                    key=f"inp_ed_cod_{cod_i}",
                                )
                            with ec2:
                                nom_edit_val = st.text_input(
                                    "Nombre:",
                                    value=nom_i,
                                    key=f"inp_ed_nom_{cod_i}",
                                )
                            ec3, ec4 = st.columns(2)
                            opciones_d_ed = [
                                "SIN DÍA FIJO"
                            ] + TODOS_LOS_DIAS_SEMANA
                            idx_d_ed = (
                                opciones_d_ed.index(dia_i)
                                if dia_i in opciones_d_ed
                                else 0
                            )
                            opciones_m_ed = [
                                "PEDIDO EN RUTA",
                                "PASAR A RECOGER",
                            ]
                            idx_m_ed = (
                                opciones_m_ed.index(mod_i)
                                if mod_i in opciones_m_ed
                                else 0
                            )
                            with ec3:
                                dia_edit_val = st.selectbox(
                                    "Día habitual:",
                                    options=opciones_d_ed,
                                    index=idx_d_ed,
                                    key=f"sel_ed_dia_{cod_i}",
                                )
                            with ec4:
                                mod_edit_val = st.selectbox(
                                    "Modalidad habitual:",
                                    options=opciones_m_ed,
                                    index=idx_m_ed,
                                    key=f"sel_ed_mod_{cod_i}",
                                )
                            forzar_reasignar = st.checkbox(
                                "Reasignar código si ya existía",
                                value=False,
                                key=f"chk_force_cod_{cod_i}",
                            )
                            if st.form_submit_button(
                                "ACTUALIZAR", use_container_width=True
                            ):
                                ok_ed, msg_ed = guardar_cliente_en_base(
                                    cod_edit_val,
                                    nom_edit_val,
                                    dia_habitual=(
                                        dia_edit_val
                                        if dia_edit_val != "SIN DÍA FIJO"
                                        else ""
                                    ),
                                    modalidad_habitual=mod_edit_val,
                                    codigo_anterior=cod_i,
                                    permitir_reasignar_codigo=forzar_reasignar,
                                )
                                if ok_ed:
                                    st.session_state.cliente_editando_codigo = (
                                        None
                                    )
                                    st.toast(msg_ed)
                                    st.rerun()
                                else:
                                    st.error(msg_ed)

        with st.expander("AGREGAR PRODUCTO"):
            with st.form("form_manual", clear_on_submit=True):
                prod_manual = st.text_input("Producto:")
                cant_manual = st.number_input(
                    "Cantidad:", min_value=1, value=1, step=1
                )

                c_chk1, c_chk2 = st.columns(2)
                with c_chk1:
                    es_urgente_manual = st.checkbox("Urgente", value=False)
                with c_chk2:
                    es_infinito_manual = st.checkbox("Infinito", value=False)

                btn_agregar = st.form_submit_button(
                    "AGREGAR", use_container_width=True
                )

                if btn_agregar and prod_manual.strip():
                    nombre_limpio = prod_manual.strip().upper()
                    previo = estado_global["productos_manuales_global"].get(
                        nombre_limpio,
                        {"cantidad": 0, "infinito": False, "urgente": False},
                    )
                    if not isinstance(previo, dict):
                        previo = {
                            "cantidad": previo,
                            "infinito": False,
                            "urgente": False,
                        }

                    nueva_cant = (
                        1
                        if es_infinito_manual
                        else (previo.get("cantidad", 0) + cant_manual)
                    )
                    nuevo_inf = (
                        previo.get("infinito", False) or es_infinito_manual
                    )
                    nuevo_urg = (
                        previo.get("urgente", False) or es_urgente_manual
                    )

                    estado_global["productos_manuales_global"][
                        nombre_limpio
                    ] = {
                        "cantidad": nueva_cant,
                        "infinito": nuevo_inf,
                        "urgente": nuevo_urg,
                    }
                    estado_global["tiempos_creacion_manual"][
                        nombre_limpio
                    ] = time.time()

                    if nuevo_urg:
                        estado_global["urgentes_activos"].add(nombre_limpio)

                    if nombre_limpio in estado_global["completados"]:
                        estado_global["completados"].remove(nombre_limpio)
                        estado_global["cantidades_al_completar"].pop(
                            nombre_limpio, None
                        )
                    estado_global["descartar_celebracion"] = False
                    disparar_sync()
                    st.toast("Agregado")
                    st.rerun()

        with st.expander("EQUIPO DE TRABAJO"):
            with st.form("form_colaboradores"):
                colabs_actuales = estado_global["colaboradores"]
                nuevos_colabs = []
                for i in range(st.session_state.num_campos_colab):
                    val_default = (
                        colabs_actuales[i] if i < len(colabs_actuales) else ""
                    )
                    nombre_c = st.text_input(
                        f"Colaborador {i + 1}:",
                        value=val_default,
                        key=f"input_colab_{i}",
                    )
                    if nombre_c.strip():
                        nuevos_colabs.append(nombre_c.strip().upper())

                c_btn1, c_btn2 = st.columns(2)
                with c_btn1:
                    btn_mas_colab = st.form_submit_button(
                        "+ CAMPO", use_container_width=True
                    )
                with c_btn2:
                    btn_guardar_colabs = st.form_submit_button(
                        "GUARDAR", use_container_width=True
                    )

                if btn_mas_colab:
                    st.session_state.num_campos_colab += 1
                    st.rerun()

                if btn_guardar_colabs:
                    estado_global["colaboradores"] = nuevos_colabs
                    config_guardada["colaboradores"] = nuevos_colabs
                    guardar_configuracion_sistema(config_guardada)
                    disparar_sync(guardar_disco=False)
                    st.toast("Guardado")
                    st.rerun()

        with st.expander("NOTAS"):
            if estado_global["notas_tablero"]:
                for idx_n, texto_n in enumerate(
                    list(estado_global["notas_tablero"])
                ):
                    c_n1, c_n2 = st.columns([0.82, 0.18])
                    with c_n1:
                        st.markdown(
                            f"<div style='background: #121827; padding: 6px 10px; border-radius: 8px; border: none; color: #f8fafc; font-size: 12px; font-weight: 800; text-transform: uppercase;'>#{idx_n + 1}: {texto_n}</div>",
                            unsafe_allow_html=True,
                        )
                    with c_n2:
                        if st.button(
                            "X",
                            key=f"del_nota_{idx_n}",
                            use_container_width=True,
                        ):
                            estado_global["notas_tablero"].pop(idx_n)
                            disparar_sync()
                            st.rerun()

            with st.form("form_notas_ajuste", clear_on_submit=True):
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

        with st.expander("DÍAS DE ENTREGA"):
            dias_activos_cfg = estado_global.get(
                "dias_entrega_activos", ["MIÉRCOLES", "JUEVES", "VIERNES"]
            )
            cols_dias_cfg = st.columns(4)
            for idx_d_cfg, d_nombre_cfg in enumerate(TODOS_LOS_DIAS_SEMANA):
                with cols_dias_cfg[idx_d_cfg % 4]:
                    st.checkbox(
                        d_nombre_cfg,
                        value=(d_nombre_cfg in dias_activos_cfg),
                        key=f"chk_dia_activo_{d_nombre_cfg}",
                        on_change=toggle_dia_activo_callback,
                        args=(d_nombre_cfg,),
                    )

        with st.expander("CORTE, ALERTAS Y PANTALLA"):
            st.checkbox(
                "Sonar alerta al recibir pedido nuevo",
                value=estado_global.get("sonido_nuevo_ticket", True),
                key="chk_sonido_nuevo_ticket",
                on_change=toggle_sonido_callback,
            )

            col_ajust1, col_ajust2 = st.columns(2)
            with col_ajust1:
                nuevo_num_cols = st.slider(
                    "Columnas en pantalla:",
                    min_value=1,
                    max_value=6,
                    value=int(estado_global["num_columnas"]),
                    key="slider_cols",
                )
                if nuevo_num_cols != estado_global["num_columnas"]:
                    estado_global["num_columnas"] = int(nuevo_num_cols)
                    config_guardada["num_columnas"] = int(nuevo_num_cols)
                    guardar_configuracion_sistema(config_guardada)
                    disparar_sync(guardar_disco=False)
                    st.rerun()

            with col_ajust2:
                hora_corte_actual_mx = estado_global[
                    "hora_corte_utc"
                ].astimezone(TZ_MEXICO)
                st.caption(
                    f"Corte vigente: **{hora_corte_actual_mx.strftime('%d/%m/%Y %I:%M:%S %p')}**"
                )
                fecha_corte_sel = st.date_input(
                    "Fecha corte:",
                    value=hora_corte_actual_mx.date(),
                    key="fecha_corte_input",
                )
                hora_corte_sel = st.time_input(
                    "Hora corte:",
                    value=hora_corte_actual_mx.time().replace(microsecond=0),
                    key="hora_corte_input",
                )

                c_btn_corte1, c_btn_corte2 = st.columns(2)
                with c_btn_corte1:
                    if st.button(
                        "APLICAR CORTE",
                        use_container_width=True,
                        key="btn_aplicar_corte_manual",
                    ):
                        dt_mx_nuevo = datetime.combine(
                            fecha_corte_sel, hora_corte_sel
                        ).replace(tzinfo=TZ_MEXICO)
                        dt_utc_nuevo = dt_mx_nuevo.astimezone(timezone.utc)
                        aplicar_corte_hermetico(
                            dt_utc_nuevo, limpiar_contenido=True
                        )
                        st.toast("Corte aplicado")
                        st.rerun()

                with c_btn_corte2:
                    if st.button(
                        "VER TODO HOY",
                        use_container_width=True,
                        key="btn_reset_corte_hoy",
                    ):
                        inicio_dia_mx = ahora_mexico.replace(
                            hour=0, minute=0, second=0, microsecond=0
                        )
                        estado_global["hora_corte_utc"] = (
                            inicio_dia_mx.astimezone(timezone.utc)
                        )
                        estado_global["candado_corte_activo"] = False
                        estado_global["ids_recibos_conocidos"] = None
                        obtener_recibos_hoy_cached.clear()
                        disparar_sync()
                        st.toast("Mostrando jornada completa")
                        st.rerun()

            st.markdown("---")
            st.markdown(
                "<div style='font-size:11px; font-weight:900; color:#38bdf8; margin-bottom:4px;'>CONTRASEÑA SECCIÓN PAGOS:</div>",
                unsafe_allow_html=True,
            )
            with st.form("form_cambiar_pin_pagos", clear_on_submit=True):
                c_pin1, c_pin2 = st.columns(2)
                with c_pin1:
                    pin_actual_inp = st.text_input(
                        "Contraseña actual:", type="password"
                    )
                with c_pin2:
                    pin_nuevo_inp = st.text_input(
                        "Nueva contraseña:", type="password"
                    )
                if st.form_submit_button(
                    "CAMBIAR CONTRASEÑA", use_container_width=True
                ):
                    pin_vig = str(
                        estado_global.get("pin_admin_pagos", "7031")
                    ).strip()
                    if str(pin_actual_inp).strip() != pin_vig:
                        st.error("La contraseña actual no coincide.")
                    elif len(str(pin_nuevo_inp).strip()) < 4:
                        st.error("Mínimo 4 dígitos o caracteres.")
                    else:
                        nuevo_p = str(pin_nuevo_inp).strip()
                        estado_global["pin_admin_pagos"] = nuevo_p
                        config_guardada["pin_admin_pagos"] = nuevo_p
                        guardar_configuracion_sistema(config_guardada)
                        st.session_state.pagos_admin_desbloqueado = False
                        disparar_sync(guardar_disco=False)
                        st.toast("Contraseña actualizada")
                        st.rerun()

        st.markdown("---")
        c_adj_bot1, c_adj_bot2 = st.columns(2)
        with c_adj_bot1:
            if st.button(
                "BORRAR TODO",
                use_container_width=True,
                key="btn_borrar_todo_ajustes_abajo",
            ):
                borrar_todo()
                st.rerun()
        with c_adj_bot2:
            if st.button(
                "RESTAURAR",
                use_container_width=True,
                key="btn_restaurar_ajustes_abajo",
            ):
                restaurar_estado()
                st.rerun()

    # SECCIÓN 3: TABLERO DE PRODUCCIÓN
    else:
        if not conteo_productos:
            st.markdown(
                """
                <div style="text-align: center; padding: 30px 10px; background: #121827; border-radius: 16px; border: none; margin-top: 8px;">
                    <h2 style="color: #ffffff; font-weight: 900; font-size: 20px; letter-spacing: 1px;">SIN PENDIENTES</h2>
                    <p style="color: #6b7280; font-size: 13px;">Esperando pedidos desde Loyverse...</p>
                </div>
            """,
                unsafe_allow_html=True,
            )
        else:
            if piezas_pendientes == 0 and not estado_global.get(
                "descartar_celebracion", False
            ):
                st.markdown(
                    """
                    <div class="full-screen-celebracion">
                        <div style="width: 60px; height: 60px; border-radius: 16px; background: #292111; border: none; display: flex; align-items: center; justify-content: center; margin-bottom: 10px;">
                            <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="#fbbf24" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                                <circle cx="12" cy="8" r="7"></circle>
                                <polyline points="8.21 13.89 7 23 12 20 17 23 15.79 13.88"></polyline>
                            </svg>
                        </div>
                        <h1 style="color: #fbbf24; font-weight: 900; font-size: 26px; letter-spacing: 1px; text-transform: uppercase; margin: 0 0 8px 0;">¡PRODUCCIÓN COMPLETADA!</h1>
                        <p style="color: #e5e7eb; font-weight: 800; font-size: 15px; line-height: 1.4; max-width: 560px; margin: 0;">
                            Excelente trabajo, equipo. Cada producto quedó listo a tiempo.<br>
                            <span style="color: #34c759; font-weight: 900;">¡Gracias por su gran esfuerzo!</span>
                        </p>
                    </div>
                """,
                    unsafe_allow_html=True,
                )

                if st.button(
                    "VOLVER",
                    use_container_width=True,
                    type="primary",
                    key="btn_cerrar_celebracion",
                ):
                    estado_global["descartar_celebracion"] = True
                    disparar_sync()
                    st.rerun()

            else:
                productos_pendientes = []
                productos_completados = []

                for prod, cant_total in conteo_productos.items():
                    if prod in infinitos_activos:
                        if prod in estado_global["completados"]:
                            productos_completados.append((prod, "∞"))
                        else:
                            productos_pendientes.append((prod, "∞"))
                    else:
                        if prod in estado_global["completados"]:
                            cant_marcada = estado_global[
                                "cantidades_al_completar"
                            ].get(prod, cant_total)
                            dif = cant_total - cant_marcada
                            if dif > 0:
                                productos_pendientes.append((prod, dif))
                            else:
                                productos_completados.append(
                                    (prod, cant_total)
                                )
                        else:
                            cant_marcada = estado_global[
                                "cantidades_al_completar"
                            ].get(prod, 0)
                            dif = cant_total - cant_marcada
                            if dif > 0:
                                productos_pendientes.append((prod, dif))

                productos_pendientes.sort(
                    key=lambda x: (
                        0 if x[0] in urgentes_activos else 1,
                        normalizar_texto_orden(x[0]),
                    )
                )
                productos_completados.sort(
                    key=lambda x: normalizar_texto_orden(x[0])
                )

                lista_ordenada = productos_pendientes + productos_completados

                num_cols_tablero = int(estado_global["num_columnas"])
                cols = st.columns(num_cols_tablero)
                opciones_colaboradores = ["NINGUNO"] + estado_global[
                    "colaboradores"
                ]

                for i, (prod, cant_mostrar) in enumerate(lista_ordenada):
                    es_comp = (
                        prod in estado_global["completados"]
                        and cant_mostrar != "∞"
                    ) or (
                        prod in infinitos_activos
                        and prod in estado_global["completados"]
                    )
                    es_urgente = prod in urgentes_activos
                    colab_asignado = estado_global[
                        "asignaciones_productos"
                    ].get(prod)

                    tiempo_creacion = estado_global[
                        "tiempos_creacion_manual"
                    ].get(prod, 0)
                    es_nuevo_azul = (
                        ahora_epoch - tiempo_creacion < 30
                    ) and not es_comp

                    if es_comp:
                        clase_estado = "card-master-completado"
                        clase_animacion = ""
                    elif es_nuevo_azul:
                        clase_estado = "card-master-nuevo-azul"
                        clase_animacion = "anim-azul-nuevo"
                    elif es_urgente:
                        clase_estado = "card-master-urgente"
                        clase_animacion = ""
                    elif colab_asignado:
                        clase_estado = "card-master-asignado"
                        clase_animacion = ""
                    else:
                        clase_estado = "card-master-pendiente"
                        clase_animacion = ""

                    colab_html = (
                        f'<div class="colab-asignado-txt">{colab_asignado}</div>'
                        if colab_asignado
                        else ""
                    )
                    urgente_badge = "🔥 " if (es_urgente and not es_comp) else ""

                    with cols[i % num_cols_tablero]:
                        st.markdown(
                            f"""
                            <div class="card-master-container {clase_estado} {clase_animacion}">
                                <div class="card-content-top">
                                    <div class="card-master-title">{urgente_badge}{prod}</div>
                                    <div class="card-master-num">{cant_mostrar}</div>
                                </div>
                                {colab_html}
                            </div>
                        """,
                            unsafe_allow_html=True,
                        )

                        col_btn1, col_btn2 = st.columns([0.52, 0.48])

                        with col_btn1:
                            if not es_comp:
                                st.markdown(
                                    '<div class="btn-tablero-pendiente-anchor"></div>',
                                    unsafe_allow_html=True,
                                )
                            btn_label = "LISTO" if es_comp else "PENDIENTE"
                            if st.button(
                                btn_label,
                                key=f"btn_{prod}_{i}",
                                use_container_width=True,
                            ):
                                alternar_estado(prod, cant_mostrar)
                                st.rerun()

                        with col_btn2:
                            index_colab = 0
                            if colab_asignado in opciones_colaboradores:
                                index_colab = opciones_colaboradores.index(
                                    colab_asignado
                                )
                            st.selectbox(
                                f"Asignar {prod}",
                                options=opciones_colaboradores,
                                index=index_colab,
                                key=f"select_asignar_{prod}",
                                label_visibility="collapsed",
                                on_change=asignar_colaborador_callback,
                                args=(prod,),
                            )

                        st.markdown(
                            "<div style='margin-bottom: 5px;'></div>",
                            unsafe_allow_html=True,
                        )

    # BARRA INFERIOR DE PIEZAS PROCESADAS
    st.markdown(
        f"""
        <div class="footer-piezas-bar">
            <span><span class="brand-tag">MOSTACHO BOTANAS</span> · PRODUCCIÓN EN VIVO</span>
            <span>PIEZAS PROCESADAS: <span class="num-tag">{piezas_completadas} / {piezas_totales}</span> ({pct_progreso}%)</span>
        </div>
    """,
        unsafe_allow_html=True,
    )


renderizar_aplicacion()
