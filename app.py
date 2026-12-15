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

# ==========================================
# 0. PERSISTENCIA DE CONFIGURACIÓN Y ESTADO OPERATIVO (JSON)
# ==========================================
CONFIG_FILE = "config_sistema.json"
ESTADO_OPERATIVO_FILE = "estado_operativo.json"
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
        "num_columnas": 6,
        "dias_entrega_activos": ["MIÉRCOLES", "JUEVES", "VIERNES"],
        "sonido_nuevo_ticket": True,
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
            "tickets_fijados": list(estado.get("tickets_fijados", set())),
            "paquetes_tickets": estado.get("paquetes_tickets", {}),
            "entregas_ruta_tickets": list(
                estado.get("entregas_ruta_tickets", set())
            ),
            "pagos_ruta_tickets": list(estado.get("pagos_ruta_tickets", set())),
            "abonos_ruta_tickets": estado.get("abonos_ruta_tickets", {}),
            "montos_manuales_tickets": estado.get(
                "montos_manuales_tickets", {}
            ),
            "orden_ruta_tickets": estado.get("orden_ruta_tickets", []),
            "asignaciones_productos": estado.get("asignaciones_productos", {}),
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

# ==========================================
# 1. CONFIGURACIÓN DE PÁGINA Y FAVICON
# ==========================================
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


# ==========================================
# 2. ESTADO GLOBAL COMPARTIDO Y PERSISTENTE
# ==========================================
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

    return {
        "_lock": threading.Lock(),
        "completados": set(op.get("completados", [])),
        "cantidades_al_completar": op.get("cantidades_al_completar", {}),
        "notas_tablero": op.get("notas_tablero", []),
        "productos_manuales_global": op.get("productos_manuales_global", {}),
        "tickets_manuales": op.get("tickets_manuales", []),
        "tickets_fijados": set(op.get("tickets_fijados", [])),
        "paquetes_tickets": op.get("paquetes_tickets", {}),
        "entregas_ruta_tickets": set(op.get("entregas_ruta_tickets", [])),
        "pagos_ruta_tickets": set(op.get("pagos_ruta_tickets", [])),
        "abonos_ruta_tickets": op.get("abonos_ruta_tickets", {}),
        "montos_manuales_tickets": op.get("montos_manuales_tickets", {}),
        "orden_ruta_tickets": op.get("orden_ruta_tickets", []),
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
        "num_columnas": config_guardada.get("num_columnas", 5),
        "dias_entrega_activos": config_guardada.get(
            "dias_entrega_activos", ["MIÉRCOLES", "JUEVES", "VIERNES"]
        ),
        "sonido_nuevo_ticket": config_guardada.get("sonido_nuevo_ticket", True),
        "asignaciones_productos": op.get("asignaciones_productos", {}),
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
    ("tickets_fijados", set()),
    ("paquetes_tickets", {}),
    ("entregas_ruta_tickets", set()),
    ("pagos_ruta_tickets", set()),
    ("abonos_ruta_tickets", {}),
    ("montos_manuales_tickets", {}),
    ("orden_ruta_tickets", []),
    ("tipos_entrega_tickets", {}),
    ("notas_personalizadas_tickets", {}),
    ("descartar_celebracion_tickets", False),
    ("sonido_nuevo_ticket", config_guardada.get("sonido_nuevo_ticket", True)),
    ("ids_recibos_conocidos", None),
    ("ultimo_ping_sonido_id", 0),
]:
    if k_def not in estado_global:
        estado_global[k_def] = v_def

# ==========================================
# 2A. PERMANENCIA DE PESTAÑAS Y SUBPESTAÑAS (URL QUERY PARAMS + SESSION STATE)
# ==========================================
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


def cambiar_vista_principal(nueva_vista):
    if nueva_vista in VISTAS_VALIDAS:
        st.session_state.vista_local = nueva_vista
        st.query_params["vista"] = nueva_vista
        if nueva_vista == "TICKETS":
            st.query_params["subtab"] = st.session_state.get(
                "subtab_tickets_local", "GESTION"
            )


def cambiar_subtab_tickets(nueva_subtab):
    if nueva_subtab in SUBTABS_TICKETS_VALIDAS:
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


# ==========================================
# 2B. CAPA OFFLINE-FIRST (LOCALSTORAGE + ESTADO INTEGRADO EN EL FAB)
# ==========================================
def inyectar_soporte_offline():
    offline_script = """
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
                    fabDot.style.boxShadow = '0 0 8px #fbbf24';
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
                    fabDot.style.boxShadow = '0 0 8px #22c55e';
                    fabTxt.innerText = 'ONLINE';
                    fabTxt.style.color = '#bbf7d0';
                } else {
                    fabDot.style.backgroundColor = '#ef4444';
                    fabDot.style.boxShadow = '0 0 8px #ef4444';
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
                                btn.style.setProperty('background-color', '#047857', 'important');
                                btn.style.setProperty('background', '#047857', 'important');
                                btn.style.setProperty('border', '1.5px solid #34d399', 'important');
                                btn.style.setProperty('opacity', '0.85', 'important');
                                const pTag = btn.querySelector('p');
                                if (pTag) {
                                    pTag.style.setProperty('text-decoration', 'line-through', 'important');
                                    pTag.style.setProperty('text-decoration-thickness', '2.5px', 'important');
                                }
                            } else {
                                btn.dataset.offlineToggled = '0';
                                btn.style.setProperty('background-color', '#dc2626', 'important');
                                btn.style.setProperty('background', '#dc2626', 'important');
                                btn.style.setProperty('border', '1.5px solid rgba(239, 68, 68, 0.7)', 'important');
                                btn.style.setProperty('opacity', '1', 'important');
                                const pTag = btn.querySelector('p');
                                if (pTag) {
                                    pTag.style.setProperty('text-decoration', 'none', 'important');
                                }
                            }
                        } else if (actionType === 'toggle_pin_ticket') {
                            btn.style.setProperty('border', '2px dashed #d97706', 'important');
                        } else if (actionType === 'cycle_paquetes_ticket') {
                            btn.style.setProperty('border', '2px dashed #0284c7', 'important');
                        } else if (actionType === 'toggle_entrega_ruta' || actionType === 'toggle_pago_ruta') {
                            btn.style.setProperty('border', '2px dashed #22c55e', 'important');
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
    components.html(offline_script, height=0, width=0)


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
inyectar_soporte_offline()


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
            "tickets_fijados": estado_global["tickets_fijados"].copy(),
            "paquetes_tickets": estado_global["paquetes_tickets"].copy(),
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
            "notas_tablero": estado_global["notas_tablero"].copy(),
            "colaboradores": estado_global["colaboradores"].copy(),
            "num_columnas": estado_global["num_columnas"],
            "dias_entrega_activos": estado_global[
                "dias_entrega_activos"
            ].copy(),
            "asignaciones_productos": estado_global[
                "asignaciones_productos"
            ].copy(),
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
        estado_global["completados"].clear()
        estado_global["cantidades_al_completar"].clear()
        estado_global["productos_manuales_global"].clear()
        estado_global["tickets_manuales"].clear()
        estado_global["tickets_fijados"].clear()
        estado_global["paquetes_tickets"].clear()
        estado_global["entregas_ruta_tickets"].clear()
        estado_global["pagos_ruta_tickets"].clear()
        estado_global["abonos_ruta_tickets"].clear()
        estado_global["montos_manuales_tickets"].clear()
        estado_global["orden_ruta_tickets"].clear()
        estado_global["asignaciones_productos"].clear()
        estado_global["urgentes_activos"].clear()
        estado_global["tickets_completados_items"].clear()
        estado_global["titulos_personalizados_tickets"].clear()
        estado_global["notas_personalizadas_tickets"].clear()
        estado_global["dias_entrega_tickets"].clear()
        estado_global["tipos_entrega_tickets"].clear()
        estado_global["notas_tablero"].clear()
        estado_global["tiempos_creacion_manual"].clear()
        estado_global["cantidades_previas_productos"].clear()
        estado_global["descartar_celebracion"] = False
        estado_global["descartar_celebracion_tickets"] = False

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
    st.toast(f"Candado sellado: solo pedidos posteriores a {hora_mx_str}")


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
        estado_global["tickets_fijados"] = (
            estado_global["respaldo"].get("tickets_fijados", set()).copy()
        )
        estado_global["paquetes_tickets"] = (
            estado_global["respaldo"].get("paquetes_tickets", {}).copy()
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
    if producto in estado_global["completados"]:
        estado_global["completados"].remove(producto)
        estado_global["cantidades_al_completar"].pop(producto, None)
    else:
        estado_global["completados"].add(producto)
        estado_global["cantidades_al_completar"][producto] = cantidad_actual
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
    disparar_sync()
    etiqueta_paq = "1 paquete" if siguiente == 1 else f"{siguiente} paquetes"
    st.toast(f"Pedido marcado en {etiqueta_paq}")


def alternar_entrega_ruta(ticket_id):
    if ticket_id in estado_global["entregas_ruta_tickets"]:
        estado_global["entregas_ruta_tickets"].discard(ticket_id)
        st.toast("Entrega marcada como pendiente")
    else:
        estado_global["entregas_ruta_tickets"].add(ticket_id)
        st.toast("Parada marcada como entregada")
    disparar_sync()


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
                    gain.gain.exponentialRampToValueAtTime(0.28, now + idx * 0.16 + 0.03);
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


# ==========================================
# 3. ESTILOS CSS
# ==========================================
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
        padding-top: 0.15rem !important; 
        padding-bottom: 5.5rem !important;
        padding-left: 0.4rem !important; 
        padding-right: 0.4rem !important;
        max-width: 100% !important;
    }

    div[data-testid="stHorizontalBlock"] {
        gap: 0.35rem !important;
    }
    div[data-testid="column"] div[data-testid="stHorizontalBlock"] {
        gap: 0.25rem !important;
        align-items: center !important;
    }

    div[data-testid="stSelectbox"] {
        margin: 0 !important;
        padding: 0 !important;
    }
    div[data-baseweb="select"] > div {
        background-color: #121827 !important;
        color: #ffffff !important;
        border: 1px solid rgba(255, 255, 255, 0.18) !important;
        border-radius: 8px !important;
        min-height: 36px !important;
        height: 36px !important;
        padding-left: 9px !important;
        padding-right: 5px !important;
        box-shadow: 0 2px 4px rgba(0,0,0,0.25) !important;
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
        font-size: 11.5px !important;
        font-weight: 800 !important;
        letter-spacing: 0.2px !important;
        white-space: nowrap !important;
        overflow: hidden !important;
        text-overflow: ellipsis !important;
    }
    div[data-baseweb="select"] svg {
        color: #ffffff !important;
        fill: #ffffff !important;
        width: 14px !important;
        height: 14px !important;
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

    .banner-notas-container {
        background: #121827 !important;
        border: 1px solid rgba(255, 255, 255, 0.12);
        border-radius: 12px;
        padding: 8px 12px;
        box-shadow: 0 4px 14px rgba(0, 0, 0, 0.4);
        display: flex;
        align-items: center;
        width: 100% !important;
        box-sizing: border-box;
        gap: 10px;
        min-height: 40px;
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
        border: 1px solid rgba(255, 255, 255, 0.25);
    }

    .banner-nota-texto {
        color: #ffffff;
        font-size: 15px !important;
        font-weight: 900 !important;
        line-height: 1.2;
        letter-spacing: 0.5px;
        text-transform: uppercase !important;
        flex: 1 !important;
        word-break: break-word;
    }

    .full-screen-celebracion {
        background: linear-gradient(180deg, #1e1b18 0%, #0b0f19 100%);
        border: 1px solid rgba(255, 149, 0, 0.3);
        border-radius: 16px;
        box-shadow: 0 0 25px rgba(255, 149, 0, 0.25);
        padding: 20px 14px 14px 14px;
        text-align: center;
        margin: 6px 0 10px 0;
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
    }

    .celebracion-tickets-melissa {
        background: linear-gradient(160deg, #0f2922 0%, #111827 55%, #0b0f19 100%);
        border: 1.5px solid rgba(52, 211, 153, 0.45);
        border-radius: 18px;
        box-shadow: 0 0 30px rgba(16, 185, 129, 0.22);
        padding: 26px 18px 22px 18px;
        text-align: center;
        margin: 8px 0 14px 0;
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
    }

    .header-logo-container {
        display: flex; justify-content: space-between; align-items: center;
        margin-bottom: 4px; width: 100%; padding: 0 2px; flex-wrap: nowrap; gap: 6px;
    }
    
    .header-left-group { display: flex; align-items: center; gap: 8px; flex-wrap: nowrap; }
    .header-logo-img { height: 34px !important; width: auto; object-fit: contain; filter: drop-shadow(0 2px 4px rgba(0,0,0,0.4)); display: block !important; }

    .header-title {
        color: #ffffff !important; 
        font-weight: 900 !important; 
        font-size: 17px !important;
        line-height: 1.1; 
        letter-spacing: 0.6px; 
        margin: 0; 
        padding: 0; 
        white-space: nowrap;
        text-transform: uppercase;
        text-shadow: 0 2px 8px rgba(255, 255, 255, 0.2);
    }

    .sub-brand-line { display: flex; align-items: center; gap: 6px; font-size: 8.5px; color: #9ca3af; font-weight: 700; letter-spacing: 0.6px; flex-wrap: wrap; }
    .sync-text-inline { color: #38bdf8; font-weight: 700; }
    .candado-badge-inline {
        display: inline-flex;
        align-items: center;
        gap: 3px;
        background: rgba(245, 158, 11, 0.16);
        border: 1px solid rgba(251, 191, 36, 0.45);
        color: #fbbf24;
        padding: 1px 5px;
        border-radius: 5px;
        font-size: 8px;
        font-weight: 800;
    }

    .header-clock-large {
        background: #121827; border: 1px solid rgba(255,255,255,0.08); border-radius: 10px; padding: 6px 12px;
        color: #ffffff !important; font-size: 13px !important; font-weight: 900 !important;
        letter-spacing: 0.8px; display: flex; align-items: center; gap: 6px;
        box-shadow: 0 2px 8px rgba(0,0,0,0.3); white-space: nowrap;
    }

    @keyframes pulseBlueSolid {
        0% { box-shadow: 0 0 4px rgba(0, 119, 237, 0.5); border-color: #0077ed; }
        50% { box-shadow: 0 0 16px rgba(0, 119, 237, 0.9); border-color: #60a5fa; }
        100% { box-shadow: 0 0 4px rgba(0, 119, 237, 0.5); border-color: #0077ed; }
    }

    .anim-azul-nuevo { animation: pulseBlueSolid 1.2s infinite ease-in-out !important; }

    .metrics-row {
        display: flex; justify-content: space-around; align-items: center;
        background: #121827; border-radius: 12px; padding: 6px 10px 8px 10px;
        margin-bottom: 6px; border: 1px solid rgba(255,255,255,0.06); position: relative; overflow: hidden;
        box-shadow: 0 2px 8px rgba(0,0,0,0.25);
    }

    .progress-bar-bg { position: absolute; bottom: 0; left: 0; right: 0; height: 2.5px; background: #1f2937; }
    .progress-bar-fill {
        height: 100%; background: linear-gradient(90deg, #ff9500 0%, #ffcc00 100%);
        box-shadow: 0 0 5px rgba(255, 149, 0, 0.5); transition: width 0.5s ease-in-out;
        border-radius: 0 2px 2px 0;
    }

    .metric-inline {
        display: flex; align-items: center; gap: 5px; font-size: 10px !important;
        font-weight: 700 !important; color: #9ca3af; letter-spacing: 0.3px; text-transform: uppercase;
    }

    .metric-inline .val { font-size: 13px !important; font-weight: 800 !important; color: #f87171; }
    .pct-avance { font-size: 9.5px !important; font-weight: 800 !important; color: #9ca3af !important; letter-spacing: 0.5px; text-transform: uppercase; }

    .footer-sutil {
        position: fixed; bottom: 0; left: 0; right: 0; background: #070a10; border-top: 1px solid rgba(255,255,255,0.06); padding: 2px 8px; text-align: center; font-size: 8.5px !important; font-weight: 800 !important; color: #6b7280 !important; z-index: 999;
    }

    .footer-sutil span { color: #34c759 !important; font-weight: 900 !important; }

    .card-master-container {
        border-radius: 10px;
        padding: 8px 10px;
        margin-bottom: 4px;
        box-shadow: 0 3px 12px rgba(0,0,0,0.35);
        display: flex;
        flex-direction: column;
        justify-content: space-between;
        min-height: 58px;
        backdrop-filter: blur(10px);
    }

    .card-content-top {
        display: flex;
        align-items: center;
        justify-content: space-between;
        width: 100%;
        gap: 6px;
    }

    .card-master-pendiente { background: #dc2626 !important; border: 1px solid rgba(239, 68, 68, 0.4) !important; color: #ffffff !important; }
    .card-master-asignado { background: #ea580c !important; border: 1px solid rgba(251, 146, 60, 0.8) !important; color: #ffffff !important; box-shadow: 0 0 14px rgba(234, 88, 12, 0.45) !important; }
    .card-master-urgente { background: #b91c1c !important; border: 2px solid #fbbf24 !important; color: #ffffff !important; box-shadow: 0 0 14px rgba(251, 191, 36, 0.4) !important; }
    
    .card-master-nuevo-azul { background: #0077ed !important; border: 2px solid #ffffff !important; color: #ffffff !important; box-shadow: 0 0 14px rgba(0, 119, 237, 0.7) !important; }
    
    .card-master-completado { background: #047857 !important; border: 1px solid rgba(16, 185, 129, 0.4) !important; color: #ffffff !important; opacity: 0.75; }
    .card-master-completado .card-master-title,
    .card-master-completado .card-master-num {
        text-decoration: line-through !important;
        text-decoration-thickness: 2px !important;
        text-decoration-color: rgba(255, 255, 255, 0.8) !important;
    }

    .card-master-title {
        font-size: 12px !important;
        font-weight: 800 !important;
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
        font-size: 28px !important;
        font-weight: 900 !important;
        line-height: 1 !important;
        text-align: right;
        min-width: 40px;
    }

    .colab-asignado-txt {
        font-size: 9.5px !important;
        font-weight: 900 !important;
        color: #ffffff !important;
        margin-top: 2px;
        letter-spacing: 0.5px;
        text-transform: uppercase;
        border-top: 1px solid rgba(255, 255, 255, 0.25);
        padding-top: 2px;
    }

    div.stFormSubmitButton > button {
        background-color: #0077ed !important;
        background: #0077ed !important;
        color: #ffffff !important;
        font-weight: 900 !important;
        border: 1px solid #60a5fa !important;
    }
    div.stFormSubmitButton > button p {
        color: #ffffff !important;
        font-weight: 900 !important;
    }
    div.stFormSubmitButton > button:hover {
        background-color: #1d4ed8 !important;
        background: #1d4ed8 !important;
        border-color: #93c5fd !important;
    }

    button:focus, button:active, button:focus-visible {
        outline: none !important;
        box-shadow: none !important;
    }

    div[data-testid="stButton"] {
        margin: 0 !important;
        padding: 0 !important;
    }
    div[data-testid="stButton"] button {
        background-color: #121827 !important;
        background: #121827 !important;
        color: #ffffff !important;
        border: 1px solid rgba(255, 255, 255, 0.22) !important;
        border-radius: 8px !important;
        font-weight: 900 !important;
        font-size: 12px !important;
        letter-spacing: 0.4px !important;
        text-transform: uppercase !important;
        box-shadow: 0 2px 4px rgba(0,0,0,0.25) !important;
        height: 32px !important;
        min-height: 32px !important;
        padding: 0px 6px !important;
        width: 100% !important;
        white-space: nowrap !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
    }
    div[data-testid="stButton"] button p {
        font-size: 12px !important;
        font-weight: 900 !important;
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
        border-color: #60a5fa !important;
    }

    /* Botón primario activo (navegación principal y subpestañas persistentes) */
    div[data-testid="stButton"] button[kind="primary"] {
        background: linear-gradient(135deg, #0077ed 0%, #0284c7 100%) !important;
        border: 1.5px solid #60a5fa !important;
        color: #ffffff !important;
        box-shadow: 0 3px 12px rgba(0, 119, 237, 0.42) !important;
    }

    /* ==========================================
       ESTILOS PROFESIONALES Y LLAMATIVOS PARA RUTA Y PAGOS PENDIENTES
       ========================================== */
    .pro-section-banner {
        background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 100%);
        border: 1.5px solid rgba(56, 189, 248, 0.35);
        border-radius: 16px;
        padding: 14px 16px;
        margin-bottom: 12px;
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 12px;
        flex-wrap: wrap;
        box-shadow: 0 8px 24px rgba(0, 0, 0, 0.38);
    }
    .pro-kpi-card {
        background: #111827;
        border: 1px solid rgba(148, 163, 184, 0.2);
        border-radius: 12px;
        padding: 10px 12px;
        text-align: center;
        box-shadow: 0 2px 8px rgba(0, 0, 0, 0.22);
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

    /* Tarjeta llamativa de parada en RUTA con camioncito outline */
    .pro-stop-card {
        background: linear-gradient(135deg, #0f172a 0%, #172554 100%);
        border: 1.5px solid rgba(56, 189, 248, 0.48);
        border-left: 5px solid #0ea5e9;
        border-radius: 14px;
        padding: 12px 14px;
        margin-bottom: 6px;
        box-shadow: 0 6px 18px rgba(2, 132, 199, 0.22);
        transition: all 0.2s ease;
    }
    .pro-stop-card.done {
        background: #0d1320;
        border: 1px solid rgba(16, 185, 129, 0.28);
        border-left: 5px solid #10b981;
        box-shadow: none;
        opacity: 0.6;
    }
    .pro-truck-icon-box {
        width: 38px;
        height: 38px;
        border-radius: 11px;
        background: rgba(14, 165, 233, 0.2);
        border: 1.5px solid rgba(56, 189, 248, 0.6);
        color: #38bdf8;
        display: flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
        box-shadow: 0 0 12px rgba(14, 165, 233, 0.25);
    }
    .pro-truck-icon-box.done {
        background: rgba(16, 185, 129, 0.16);
        border-color: rgba(16, 185, 129, 0.45);
        color: #34d399;
        box-shadow: none;
    }
    .pro-stop-num {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        min-width: 26px;
        height: 24px;
        padding: 0 7px;
        border-radius: 7px;
        background: #0284c7;
        border: 1px solid #7dd3fc;
        color: #ffffff;
        font-family: 'JetBrains Mono', monospace;
        font-size: 12px;
        font-weight: 900;
        margin-right: 6px;
    }
    .pro-stop-num.done {
        background: rgba(16, 185, 129, 0.2);
        border-color: rgba(16, 185, 129, 0.45);
        color: #34d399;
    }
    .pro-pill-paq {
        background: #0284c7;
        border: 1px solid #7dd3fc;
        color: #ffffff;
        font-size: 11px;
        font-weight: 900;
        padding: 3px 10px;
        border-radius: 999px;
        white-space: nowrap;
        box-shadow: 0 2px 6px rgba(2, 132, 199, 0.35);
    }
    .pro-pill-paq.done {
        background: rgba(16, 185, 129, 0.15);
        border-color: rgba(16, 185, 129, 0.35);
        color: #6ee7b7;
        box-shadow: none;
    }
    .pro-pill-dia {
        background: rgba(15, 23, 42, 0.85);
        border: 1px solid rgba(148, 163, 184, 0.35);
        color: #e2e8f0;
        font-size: 10px;
        font-weight: 800;
        padding: 3px 8px;
        border-radius: 6px;
        white-space: nowrap;
    }
    .pro-pill-debe {
        background: rgba(220, 38, 38, 0.22);
        border: 1px solid rgba(248, 113, 113, 0.55);
        color: #fecaca;
        font-size: 10.5px;
        font-weight: 900;
        padding: 3px 9px;
        border-radius: 6px;
        letter-spacing: 0.4px;
        white-space: nowrap;
    }
    .pro-pill-abono {
        background: rgba(245, 158, 11, 0.2);
        border: 1px solid rgba(251, 191, 36, 0.5);
        color: #fde68a;
        font-size: 10.5px;
        font-weight: 900;
        padding: 3px 9px;
        border-radius: 6px;
        letter-spacing: 0.4px;
        white-space: nowrap;
    }
    .pro-pill-pagado {
        background: rgba(16, 185, 129, 0.18);
        border: 1px solid rgba(52, 211, 153, 0.45);
        color: #6ee7b7;
        font-size: 10.5px;
        font-weight: 900;
        padding: 3px 9px;
        border-radius: 6px;
        letter-spacing: 0.4px;
        white-space: nowrap;
    }

    .pro-debt-card {
        background: #111827;
        border: 1px solid rgba(239, 68, 68, 0.35);
        border-left: 5px solid #dc2626;
        border-radius: 13px;
        padding: 12px 14px;
        margin-bottom: 6px;
        box-shadow: 0 4px 12px rgba(0, 0, 0, 0.25);
    }
    .pro-debt-card.paid {
        border-left-color: #10b981;
        border-color: rgba(148, 163, 184, 0.15);
        background: #0d1320;
        opacity: 0.58;
    }

    div.element-container:has(.ruta-btn-anchor) {
        display: none !important;
        height: 0 !important;
        margin: 0 !important;
    }

    /* ==========================================
       TARJETA COMPLETA UNIFICADA POR TICKET (CABECERA AZUL + CÁPSULA + CUERPO BLANCO)
       ========================================== */
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.ticket-card-full-anchor) {
        background: #ffffff !important;
        border-radius: 24px !important;
        border: 1.5px solid #e2e8f0 !important;
        box-shadow: 0 12px 30px rgba(0, 0, 0, 0.42) !important;
        padding: 0 14px 14px 14px !important;
        margin-bottom: 18px !important;
        overflow: hidden !important;
    }
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.ticket-card-pinned-anchor) {
        border: 2.5px solid #fbbf24 !important;
        box-shadow: 0 14px 34px rgba(251, 191, 36, 0.32) !important;
    }

    .ticket-proto-wrapper {
        margin: 0 -14px 8px -14px;
    }
    .ticket-proto-header-blue {
        background: linear-gradient(145deg, #0077ed 0%, #0284c7 100%);
        border-radius: 22px 22px 14px 14px;
        padding: 16px 18px 26px 18px;
        color: #ffffff;
        position: relative;
    }
    .ticket-proto-header-completed {
        background: linear-gradient(145deg, #059669 0%, #047857 100%);
        border-radius: 22px 22px 14px 14px;
        padding: 16px 18px 26px 18px;
        color: #ffffff;
        position: relative;
    }
    .ticket-capsula-dias-pill {
        background: #ffffff;
        border-radius: 16px;
        padding: 6px 10px;
        margin: -18px 14px 0 14px;
        box-shadow: 0 6px 18px rgba(15, 23, 42, 0.16);
        border: 1px solid #e2e8f0;
        position: relative;
        z-index: 10;
        display: flex;
        align-items: center;
        justify-content: space-around;
        gap: 6px;
        flex-wrap: nowrap;
    }
    .dia-chip-base {
        flex: 1;
        text-align: center;
        padding: 5px 6px;
        border-radius: 10px;
        font-size: 11px;
        font-weight: 900;
        letter-spacing: 0.4px;
        background: #f1f5f9;
        color: #64748b;
        border: 1px solid #e2e8f0;
        white-space: nowrap;
    }
    .dia-chip-activo {
        flex: 1;
        text-align: center;
        padding: 5px 6px;
        border-radius: 10px;
        font-size: 11px;
        font-weight: 900;
        letter-spacing: 0.4px;
        color: #ffffff;
        box-shadow: 0 3px 10px rgba(0, 119, 237, 0.35);
        white-space: nowrap;
    }

    div[data-testid="stVerticalBlockBorderWrapper"]:has(.ticket-card-full-anchor) div[data-testid="stPopover"] {
        margin-bottom: 6px !important;
    }
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.ticket-card-full-anchor) div[data-testid="stPopover"] > button {
        background: #f1f5f9 !important;
        color: #0f172a !important;
        border: 1.5px solid #cbd5e1 !important;
        border-radius: 12px !important;
        min-height: 38px !important;
        height: 38px !important;
        font-weight: 900 !important;
        font-size: 11px !important;
        letter-spacing: 0.4px !important;
        width: 100% !important;
        box-shadow: none !important;
    }
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.ticket-card-full-anchor) div[data-testid="stPopover"] > button:hover {
        background: #e2e8f0 !important;
        border-color: #0077ed !important;
        color: #0077ed !important;
    }

    div.element-container:has(.pin-btn-anchor),
    div.element-container:has(.paq-btn-anchor) {
        display: none !important;
        height: 0 !important;
    }
    div.element-container:has(.pin-btn-anchor) + div.element-container button,
    div.element-container:has(.paq-btn-anchor) + div.element-container button {
        border-radius: 12px !important;
        height: 38px !important;
        min-height: 38px !important;
        font-size: 11px !important;
        font-weight: 900 !important;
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
        justify-content: flex-start !important;
        text-align: left !important;
        white-space: normal !important;
        box-shadow: 0 3px 8px rgba(15, 23, 42, 0.14) !important;
        transition: all 0.25s ease !important;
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
        box-shadow: 0 3px 8px rgba(15, 23, 42, 0.14) !important;
        transition: all 0.25s ease !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.espejo-anchor-hidden) > div[data-testid="column"]:last-child button p {
        font-size: 13px !important;
        font-weight: 900 !important;
        letter-spacing: 0.4px !important;
    }

    /* Botón FAB flotante con puntito ONLINE/OFFLINE integrado */
    .fab-pendientes-floating {
        position: fixed;
        bottom: 68px;
        right: 16px;
        z-index: 1000;
        background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%);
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
        box-shadow: 0 8px 24px rgba(0, 0, 0, 0.55);
        border: 1.5px solid rgba(56, 189, 248, 0.45);
        transition: transform 0.2s ease, box-shadow 0.2s ease;
    }
    .fab-pendientes-floating:hover {
        transform: translateY(-2px);
        box-shadow: 0 12px 28px rgba(0, 119, 237, 0.45);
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
        border-left: 1px solid rgba(255, 255, 255, 0.16);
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
        box-shadow: 0 0 8px #22c55e;
        display: inline-block;
    }

    @media (max-width: 768px) {
        .ocultar-en-movil { display: none !important; }
        .block-container { padding-left: 2px !important; padding-right: 2px !important; }
        div[data-testid="column"] { width: 100% !important; flex: 1 1 100% !important; margin-bottom: 2px !important; }
        .header-logo-container { flex-direction: row !important; justify-content: space-between !important; align-items: center !important; padding: 0 2px !important; }
        .header-logo-img { height: 30px !important; display: block !important; }
        .header-title { font-size: 13px !important; }
        
        .card-master-title { font-size: 14px !important; }
        .card-master-num { font-size: 32px !important; }
        .card-master-container { min-height: 60px !important; padding: 8px 10px !important; border-radius: 10px !important; }

        div[data-testid="stVerticalBlockBorderWrapper"]:has(.ticket-card-full-anchor) {
            padding: 0 10px 12px 10px !important;
            border-radius: 20px !important;
        }
        .ticket-proto-wrapper {
            margin: 0 -10px 8px -10px;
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
            bottom: 72px;
            right: 10px;
            padding: 9px 12px;
            font-size: 11px;
        }
    }
    </style>
""",
    unsafe_allow_html=True,
)


# ==========================================
# 4. CONSULTA A LA API DE LOYVERSE
# ==========================================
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


# ==========================================
# 5. RENDERIZADO PRINCIPAL CON FRAGMENTO Y VERSION_SYNC
# ==========================================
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
        candado_html = f'<span class="candado-badge-inline" title="Candado sellado: solo recibe pedidos posteriores a esta fecha y hora"><svg width="9" height="9" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"></rect><path d="M7 11V7a5 5 0 0 1 10 0v4"></path></svg> DESDE {hora_corte_mx}</span>'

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

    # ==========================================
    # ENCABEZADO PRINCIPAL
    # ==========================================
    col_hdr_left, col_hdr_mid, col_hdr_right = st.columns([0.45, 0.20, 0.35])

    with col_hdr_left:
        st.markdown(
            f'<div class="header-logo-container"><div class="header-left-group"><img src="{LOGO_URL}" class="header-logo-img" alt="Logo Mostacho"><div><h1 class="header-title">Tablero de Producción</h1><div class="sub-brand-line"><span>MOSTACHO BOTANAS</span><span class="sync-text-inline">| SYNC: {hora_sync_loyverse}</span>{candado_html}</div></div></div></div>',
            unsafe_allow_html=True,
        )

    with col_hdr_mid:
        st.markdown(
            f'<div class="ocultar-en-movil" style="display: flex; align-items: center; justify-content: center; height: 100%;"><div class="header-clock-large" title="Hora local de México"><span>{hora_mexico_12h}</span></div></div>',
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

    # BANNER DE NOTAS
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

    # ==========================================
    # SECCIÓN 1: GESTIÓN DE TICKETS + RUTA + PAGOS PENDIENTES (CON PERMANENCIA DE PESTAÑA)
    # ==========================================
    if st.session_state.vista_local == "TICKETS":
        st.markdown('<div id="ancla-tickets-top"></div>', unsafe_allow_html=True)

        # Preparar datos unificados de pedidos configurados para RUTA y PAGOS PENDIENTES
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
            dia_efectivo = estado_global["dias_entrega_tickets"].get(tid_p, "")
            tipo_raw_p = estado_global["tipos_entrega_tickets"].get(
                tid_p, "PEDIDO EN RUTA"
            )
            modalidad_efectiva = (
                "PASAR A RECOGER"
                if tipo_raw_p in ("ENTREGA LOCAL", "PASAR A RECOGER")
                else "PEDIDO EN RUTA"
            )

            # Solo entran pedidos reales con nombre/alias Y día asignado (excluye ventas sueltas de mostrador)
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
                    "dia": dia_efectivo,
                    "modalidad": modalidad_efectiva,
                    "paquetes": paquetes_p,
                    "monto": monto_total_p,
                    "abonado": abonado_efectivo,
                    "saldo_restante": saldo_restante_p,
                    "nota": nota_p,
                    "entregado": tid_p
                    in estado_global["entregas_ruta_tickets"],
                    "pagado": pagado_flag,
                })

        total_pagos_pend_badge = sum(
            1 for p in pedidos_configurados if not p["pagado"]
        )
        subtab_activa = st.session_state.get("subtab_tickets_local", "GESTION")

        # Barra de subpestañas persistente (no se resetea al autorefrescar cada 3s)
        c_sub1, c_sub2, c_sub3 = st.columns(3)
        with c_sub1:
            if st.button(
                "GESTIÓN DE TICKETS",
                key="subtab_btn_gestion",
                use_container_width=True,
                type="primary" if subtab_activa == "GESTION" else "secondary",
            ):
                cambiar_subtab_tickets("GESTION")
                st.rerun()
        with c_sub2:
            if st.button(
                "RUTA",
                key="subtab_btn_ruta",
                use_container_width=True,
                type="primary" if subtab_activa == "RUTA" else "secondary",
            ):
                cambiar_subtab_tickets("RUTA")
                st.rerun()
        with c_sub3:
            lbl_pagos_tab = (
                f"PAGOS PENDIENTES ({total_pagos_pend_badge})"
                if total_pagos_pend_badge > 0
                else "PAGOS PENDIENTES"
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

        # ------------------------------------------
        # SUBPESTAÑA 1A: GESTIÓN DE TICKETS
        # ------------------------------------------
        if subtab_activa == "GESTION":
            st.markdown("### GESTIÓN DE TICKETS")
            st.markdown(
                "<p style='color: #9ca3af; font-size: 11px;'>Control independiente de los pedidos, cápsula de días de entrega, fijado en cabecera y control de paquetes por pedido.</p>",
                unsafe_allow_html=True,
            )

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
                            <div style="width: 58px; height: 58px; border-radius: 16px; background: rgba(52, 211, 153, 0.16); border: 2px solid #34d399; display: flex; align-items: center; justify-content: center; margin-bottom: 12px; box-shadow: 0 0 18px rgba(52, 211, 153, 0.35);">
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
                        "REVISAR TICKETS",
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
                        f'<div style="background: #121827; border: 1px solid rgba(255,255,255,0.1); border-radius: 12px; padding: 8px 12px; margin-bottom: 10px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px;"><span style="font-size: 11px; font-weight: 900; color: #ffffff; letter-spacing: 0.5px;">PROGRAMACIÓN DE ENTREGAS:</span><div style="display: flex; gap: 6px; flex-wrap: wrap;">{"".join(badges_conteo_dias)}</div></div>',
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
                                f"{len(resumen_ruta_lineas) + 1}. {dia_tag_r}{tit_r} · {pzas_r} pzas · {etiqueta_paq_r}{nota_tag_r}"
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
                    tickets_pendientes_lista.sort(
                        key=lambda pair: 0
                        if pair[1] in tickets_fijados_set
                        else 1
                    )
                    tickets_completados_lista.sort(
                        key=lambda pair: 0
                        if pair[1] in tickets_fijados_set
                        else 1
                    )

                    with st.expander(
                        f"LISTA PARA REPARTO · EN RUTA ({len(resumen_ruta_lineas)})"
                    ):
                        if resumen_ruta_lineas:
                            encabezado_ruta = f"RUTA DE ENTREGA ({filtro_dia_vista}) - {len(resumen_ruta_lineas)} PEDIDOS:\n"
                            texto_copiar_ruta = encabezado_ruta + "\n".join(
                                resumen_ruta_lineas
                            )
                            st.code(texto_copiar_ruta, language=None)
                        else:
                            st.caption(
                                "No hay pedidos marcados como PEDIDO EN RUTA para el día seleccionado."
                            )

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
                        num_paquetes = int(
                            estado_global["paquetes_tickets"].get(ticket_id, 1)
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
                            nota_banner_html = f'<div style="margin-top: 7px; display: inline-flex; align-items: center; gap: 6px; background: rgba(251, 191, 36, 0.22); border: 1px solid rgba(253, 224, 71, 0.65); color: #fef08a; padding: 3px 10px; border-radius: 8px; font-size: 11px; font-weight: 900; letter-spacing: 0.4px; text-transform: uppercase;"><svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline><line x1="16" y1="13" x2="8" y2="13"></line><line x1="16" y1="17" x2="8" y2="17"></line></svg><span>{texto_nota_banner}</span></div>'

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
                        etiqueta_origen = (
                            " · MANUAL" if es_ticket_manual else ""
                        )
                        sub_detalle = f"TICKET #{receipt_number} {f'· {customer_name.upper()}' if customer_name else '· VENTA GENERAL'}{etiqueta_origen}"

                        dia_asignado = estado_global[
                            "dias_entrega_tickets"
                        ].get(ticket_id)
                        badge_manual_html = (
                            '<span style="background: rgba(255,255,255,0.22); color: #ffffff; border: 1px solid rgba(255,255,255,0.45); padding: 3px 8px; border-radius: 999px; font-size: 10px; font-weight: 900;">MANUAL</span>'
                            if es_ticket_manual
                            else ""
                        )
                        badge_fijado_html = (
                            '<span style="background: #fbbf24; color: #0f172a; padding: 3px 8px; border-radius: 999px; font-size: 10px; font-weight: 900; letter-spacing: 0.4px;">FIJADO</span>'
                            if es_fijado
                            else ""
                        )
                        texto_badge_paq = (
                            "1 PAQUETE"
                            if num_paquetes == 1
                            else f"{num_paquetes} PAQUETES"
                        )
                        badge_paquetes_html = f'<span style="background: rgba(15, 23, 42, 0.35); color: #ffffff; border: 1px solid rgba(255,255,255,0.4); padding: 3px 9px; border-radius: 999px; font-size: 10px; font-weight: 900; letter-spacing: 0.4px;">{texto_badge_paq}</span>'

                        tipo_entrega_raw = estado_global[
                            "tipos_entrega_tickets"
                        ].get(ticket_id, "PEDIDO EN RUTA")
                        if tipo_entrega_raw in (
                            "ENTREGA LOCAL",
                            "PASAR A RECOGER",
                        ):
                            tipo_entrega = "PASAR A RECOGER"
                            icono_svg_pedido = '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"></path><polyline points="9 22 9 12 15 12 15 22"></polyline></svg>'
                            badge_modalidad_html = '<span style="background: rgba(255, 255, 255, 0.18); color: #ffffff; border: 1px solid rgba(255, 255, 255, 0.35); padding: 3px 9px; border-radius: 999px; font-size: 10px; font-weight: 900;">PASAR A RECOGER</span>'
                        else:
                            tipo_entrega = "PEDIDO EN RUTA"
                            icono_svg_pedido = '<svg width="23" height="23" viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><rect x="1" y="3" width="15" height="13" rx="1"></rect><polygon points="16 8 20 8 23 11 23 16 16 16 16 8"></polygon><circle cx="5.5" cy="18.5" r="2.5"></circle><circle cx="18.5" cy="18.5" r="2.5"></circle></svg>'
                            badge_modalidad_html = '<span style="background: rgba(255, 255, 255, 0.18); color: #ffffff; border: 1px solid rgba(255, 255, 255, 0.35); padding: 3px 9px; border-radius: 999px; font-size: 10px; font-weight: 900;">PEDIDO EN RUTA</span>'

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
                        tarjeta_cliente_html = (
                            f'<div class="ticket-card-full-anchor{clase_pinned_anchor}" style="display:none;"></div>'
                            f'<div class="ticket-proto-wrapper">'
                            f'<div class="{clase_hdr_proto}">'
                            f'<div style="display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; flex-wrap: wrap;">'
                            f'<div style="display: flex; align-items: center; gap: 12px;">'
                            f'<div style="width: 44px; height: 44px; border-radius: 14px; background: rgba(255, 255, 255, 0.18); border: 1px solid rgba(255, 255, 255, 0.35); display: flex; align-items: center; justify-content: center; flex-shrink: 0;">{icono_svg_pedido}</div>'
                            f"<div>"
                            f'<div style="font-weight: 900; color: #ffffff; font-size: 18px; letter-spacing: 0.4px; line-height: 1.15; text-transform: uppercase;">{titulo_principal}</div>'
                            f'<div style="font-weight: 700; color: rgba(255, 255, 255, 0.88); font-size: 11px; margin-top: 3px;">{sub_detalle} · {hora_ticket}</div>'
                            f"{nota_banner_html}"
                            f"</div>"
                            f"</div>"
                            f'<div style="display: flex; align-items: center; gap: 6px; flex-wrap: wrap;">'
                            f"{badge_fijado_html}{badge_manual_html}{badge_paquetes_html}{badge_progreso_html}{badge_modalidad_html}"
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

                            col_act1, col_act2, col_act3 = st.columns(
                                [0.28, 0.30, 0.42]
                            )
                            with col_act1:
                                pin_cls = f"pin-btn-{ticket_id}"
                                bg_pin = "#f59e0b" if es_fijado else "#f1f5f9"
                                txt_pin = "#ffffff" if es_fijado else "#0f172a"
                                brd_pin = "#d97706" if es_fijado else "#cbd5e1"
                                st.markdown(
                                    f"<style>"
                                    f"div.element-container:has(.{pin_cls}) + div.element-container button {{ background-color: {bg_pin} !important; background: {bg_pin} !important; color: {txt_pin} !important; border: 1.5px solid {brd_pin} !important; height: 38px !important; min-height: 38px !important; border-radius: 12px !important; }}"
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
                                brd_paq = (
                                    "#0284c7" if num_paquetes > 1 else "#7dd3fc"
                                )
                                st.markdown(
                                    f"<style>"
                                    f"div.element-container:has(.{paq_cls}) + div.element-container button {{ background-color: {bg_paq} !important; background: {bg_paq} !important; color: {txt_paq} !important; border: 1.5px solid {brd_paq} !important; height: 38px !important; min-height: 38px !important; border-radius: 12px !important; }}"
                                    f"div.element-container:has(.{paq_cls}) + div.element-container button p {{ color: {txt_paq} !important; font-size: 11px !important; }}"
                                    f"</style>"
                                    f'<div class="paq-btn-anchor {paq_cls}" data-kds-offline-action="cycle_paquetes_ticket" data-kds-offline-target="{ticket_id}"></div>',
                                    unsafe_allow_html=True,
                                )
                                lbl_paq = (
                                    "1 PAQUETE"
                                    if num_paquetes == 1
                                    else f"{num_paquetes} PAQUETES"
                                )
                                if st.button(
                                    lbl_paq,
                                    key=f"btn_paq_{ticket_id}",
                                    use_container_width=True,
                                ):
                                    ciclar_paquetes_ticket(ticket_id)
                                    st.rerun()

                            with col_act3:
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
                                        f"CONFIGURAR · #{receipt_number}",
                                        use_container_width=True,
                                    )
                                    if hasattr(st, "popover")
                                    else st.expander(
                                        f"CONFIGURAR · #{receipt_number}"
                                    )
                                )
                                with contenedor_opc:
                                    st.markdown(
                                        "<div style='font-size: 11px; font-weight: 800; color: #9ca3af; margin-bottom: 3px;'>DÍA DE ENTREGA:</div>",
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
                                        "<div style='font-size: 11px; font-weight: 800; color: #9ca3af; margin-top: 10px; margin-bottom: 3px;'>MODALIDAD DE ENTREGA:</div>",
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
                                        "<div style='font-size: 11px; font-weight: 800; color: #9ca3af; margin-top: 10px; margin-bottom: 3px;'>PAQUETES, ALIAS Y NOTA DEL CLIENTE:</div>",
                                        unsafe_allow_html=True,
                                    )
                                    with st.form(
                                        key=f"form_title_{ticket_id}"
                                    ):
                                        nuevo_num_paquetes = st.number_input(
                                            "Total de paquetes del pedido:",
                                            min_value=1,
                                            max_value=50,
                                            value=num_paquetes,
                                            step=1,
                                            key=f"input_paquetes_{ticket_id}",
                                        )
                                        nuevo_nombre_ticket = st.text_input(
                                            "Nombre o alias del cliente:",
                                            value=titulo_custom
                                            if titulo_custom
                                            else (
                                                customer_name
                                                if customer_name
                                                else ""
                                            ),
                                            placeholder="Ej. MOSTACHO",
                                            key=f"input_alias_{ticket_id}",
                                        )
                                        nueva_nota_cliente = st.text_input(
                                            "Nota especial (ej. SIN SALSA, CON SALSA):",
                                            value=nota_cliente_custom,
                                            placeholder="Ej. SIN SALSA",
                                            key=f"input_nota_cliente_{ticket_id}",
                                        )
                                        btn_guardar_datos_cliente = (
                                            st.form_submit_button(
                                                "GUARDAR DATOS",
                                                use_container_width=True,
                                            )
                                        )

                                        if btn_guardar_datos_cliente:
                                            estado_global["paquetes_tickets"][
                                                ticket_id
                                            ] = int(nuevo_num_paquetes)

                                            if nuevo_nombre_ticket.strip():
                                                estado_global[
                                                    "titulos_personalizados_tickets"
                                                ][ticket_id] = (
                                                    nuevo_nombre_ticket.strip().upper()
                                                )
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
                                '<div style="display: flex; justify-content: space-between; align-items: center; margin: 4px 2px 6px 2px;"><span style="font-size: 10.5px; font-weight: 900; color: #0077ed; letter-spacing: 0.6px; text-transform: uppercase;">ARTÍCULOS DEL PEDIDO</span><span style="font-size: 10px; font-weight: 800; color: #64748b;">TOCA PARA COMPLETAR</span></div>',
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
                                        '<div style="display: flex; align-items: center; gap: 8px; margin: 6px 0 8px 0;"><div style="flex: 1; height: 1px; background: rgba(5, 150, 105, 0.35);"></div><span style="font-size: 9.5px; font-weight: 900; color: #059669; letter-spacing: 0.6px; text-transform: uppercase;">LISTOS EN ESTE TICKET</span><div style="flex: 1; height: 1px; background: rgba(5, 150, 105, 0.35);"></div></div>',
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
                                    bg_btn = "#047857"
                                    border_btn = "1.5px solid #34d399"
                                    estilo_tachado_css = "text-decoration: line-through !important; text-decoration-thickness: 2.5px !important; text-decoration-color: rgba(255, 255, 255, 0.9) !important; opacity: 0.85 !important;"
                                elif es_nuevo_azul:
                                    bg_btn = "#0077ed"
                                    border_btn = "2px solid #60a5fa"
                                    estilo_tachado_css = ""
                                elif es_urgente_prod:
                                    bg_btn = "#b91c1c"
                                    border_btn = "2px solid #fbbf24"
                                    estilo_tachado_css = ""
                                elif colab_asignado_tablero:
                                    bg_btn = "#ea580c"
                                    border_btn = (
                                        "1.5px solid rgba(251, 146, 60, 0.9)"
                                    )
                                    estilo_tachado_css = ""
                                else:
                                    bg_btn = "#dc2626"
                                    border_btn = (
                                        "1.5px solid rgba(239, 68, 68, 0.7)"
                                    )
                                    estilo_tachado_css = ""

                                bg_urg_btn = (
                                    "#b45309" if es_urgente_prod else "#1e293b"
                                )
                                border_urg_btn = (
                                    "2px solid #fbbf24"
                                    if es_urgente_prod
                                    else "1.5px solid #334155"
                                )

                                col_t1, col_t2 = st.columns(
                                    [0.73, 0.27], vertical_alignment="center"
                                )

                                with col_t1:
                                    anchor_cls = (
                                        f"espejo-btn-{ticket_id}-{idx_item}"
                                    )
                                    st.markdown(
                                        f'<style>div.element-container:has(.{anchor_cls}) + div.element-container button {{ background-color: {bg_btn} !important; background: {bg_btn} !important; border: {border_btn} !important; color: #ffffff !important; min-height: 64px !important; height: 100% !important; padding: 13px 15px !important; }} div.element-container:has(.{anchor_cls}) + div.element-container button p {{ font-size: 16.5px !important; line-height: 1.28 !important; {estilo_tachado_css} }}</style><div class="espejo-anchor-hidden {anchor_cls}" data-kds-offline-action="toggle_ticket_item" data-kds-offline-target="{item_key_uid}"></div>',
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
                                        f'<style>div.element-container:has(.{anchor_urg_cls}) + div.element-container button {{ background-color: {bg_urg_btn} !important; background: {bg_urg_btn} !important; border: {border_urg_btn} !important; color: #ffffff !important; min-height: 64px !important; height: 100% !important; padding: 13px 8px !important; }} div.element-container:has(.{anchor_urg_cls}) + div.element-container button p {{ font-size: 13px !important; }}</style><div class="espejo-anchor-hidden {anchor_urg_cls}"></div>',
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
                        nueva_nota_txt = st.text_input("Nota para el carrusel:")
                        btn_enviar_nota_ticket = st.form_submit_button(
                            "Publicar", use_container_width=True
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
                        st.markdown("#### PEDIDOS COMPLETADOS")
                        for recibo, ticket_id in tickets_completados_lista:
                            renderizar_bloque_ticket(
                                recibo, ticket_id, completado=True
                            )

                    # FAB flotante con puntito ONLINE/OFFLINE integrado
                    st.markdown(
                        f'<a href="#ancla-tickets-top" class="fab-pendientes-floating" title="Ir arriba a los tickets pendientes">'
                        f'<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M9 5H7a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-2"></path><rect x="9" y="3" width="6" height="4" rx="1"></rect></svg>'
                        f'<span>PENDIENTES</span>'
                        f'<span class="fab-badge-count">{total_tickets_pendientes_global}</span>'
                        f'<span class="fab-net-pill"><span id="kds-fab-net-dot" class="fab-net-dot"></span><span id="kds-fab-net-txt">ONLINE</span></span>'
                        f'</a>',
                        unsafe_allow_html=True,
                    )

            else:
                st.info("Sin tickets en este periodo.")

        # ------------------------------------------
        # SUBPESTAÑA 1B: RUTA (ORDEN MANUAL + CAMIONCITO OUTLINE + ENTREGA Y COBRO ROJO SIN CONTORNO)
        # ------------------------------------------
        elif subtab_activa == "RUTA":
            fecha_hoy_rep = ahora_mexico.strftime("%d/%m/%Y")
            st.markdown(
                f"""
                <div class="pro-section-banner">
                    <div style="display: flex; align-items: center; gap: 12px;">
                        <img src="{LOGO_URL}" style="height: 42px; width: auto; object-fit: contain; filter: drop-shadow(0 2px 6px rgba(0,0,0,0.45));" alt="Logo Mostacho">
                        <div>
                            <div style="display:flex; align-items:center; gap:8px;">
                                <h3 style="margin: 0; font-size: 18px; font-weight: 900; color: #f8fafc; letter-spacing: 0.5px;">RUTA DE ENTREGA</h3>
                                <span style="background: rgba(56,189,248,0.2); border: 1px solid rgba(56,189,248,0.45); color:#7dd3fc; font-size:10px; font-weight:900; padding:2px 8px; border-radius:999px;">{fecha_hoy_rep}</span>
                            </div>
                            <p style="margin: 3px 0 0 0; font-size: 11px; font-weight: 700; color: #cbd5e1;">Pedidos con cliente y día asignado · Ordena con ▲ y ▼ y controla entregas y pagos al momento.</p>
                        </div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            dias_activos_rep = estado_global.get(
                "dias_entrega_activos", ["MIÉRCOLES", "JUEVES", "VIERNES"]
            )
            col_rf1, col_rf2, col_rf3 = st.columns([0.36, 0.36, 0.28])
            with col_rf1:
                filtro_dia_ruta = st.selectbox(
                    "Día de entrega:",
                    options=["TODOS LOS DÍAS"] + dias_activos_rep,
                    key="filtro_dia_ruta_tab",
                )
            with col_rf2:
                filtro_mod_ruta = st.selectbox(
                    "Tipo de entrega:",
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
                paquetes_por_bajar = sum(
                    p["paquetes"]
                    for p in pedidos_filtrados_ruta
                    if not p["entregado"]
                )
                pagos_pend_en_ruta = sum(
                    1 for p in pedidos_filtrados_ruta if not p["pagado"]
                )

                rk1, rk2, rk3 = st.columns(3)
                with rk1:
                    st.markdown(
                        f'<div class="pro-kpi-card"><div class="pro-kpi-value" style="color:#38bdf8;">{entregadas_paradas} / {total_paradas}</div><div class="pro-kpi-label">Entregas Listas</div></div>',
                        unsafe_allow_html=True,
                    )
                with rk2:
                    st.markdown(
                        f'<div class="pro-kpi-card"><div class="pro-kpi-value" style="color:#7dd3fc;">{paquetes_por_bajar}</div><div class="pro-kpi-label">Paquetes Restantes</div></div>',
                        unsafe_allow_html=True,
                    )
                with rk3:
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

                def clave_orden_recorrido(item):
                    grupo_ent = 1 if item["entregado"] else 0
                    pos_m = mapa_pos_manual.get(
                        item["ticket_id"], 10000 + item["idx_original"]
                    )
                    return (grupo_ent, pos_m)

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

                    if (
                        es_ent
                        and not mostro_div_entregados
                        and not solo_pend_ruta
                    ):
                        mostro_div_entregados = True
                        st.markdown(
                            '<div style="display: flex; align-items: center; gap: 8px; margin: 14px 0 8px 0;"><div style="flex: 1; height: 1px; background: rgba(16, 185, 129, 0.35);"></div><span style="font-size: 10px; font-weight: 800; color: #34d399; letter-spacing: 0.6px; text-transform: uppercase;">PARADAS ENTREGADAS</span><div style="flex: 1; height: 1px; background: rgba(16, 185, 129, 0.35);"></div></div>',
                            unsafe_allow_html=True,
                        )

                    clase_card = (
                        "pro-stop-card done" if es_ent else "pro-stop-card"
                    )
                    clase_icon_box = (
                        "pro-truck-icon-box done"
                        if es_ent
                        else "pro-truck-icon-box"
                    )
                    clase_num = (
                        "pro-stop-num done" if es_ent else "pro-stop-num"
                    )
                    clase_paq = (
                        "pro-pill-paq done" if es_ent else "pro-pill-paq"
                    )
                    txt_paq = (
                        "1 PAQUETE"
                        if ped["paquetes"] == 1
                        else f"{ped['paquetes']} PAQUETES"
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
                            '<span class="pro-pill-debe">PAGO PENDIENTE</span>'
                        )

                    meta_items = [
                        f"TICKET #{ped['folio']}",
                        ped["modalidad"],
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

                    st.markdown(
                        f"""
                        <div class="{clase_card}">
                            <div style="display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap;">
                                <div style="display:flex; align-items:center; gap:10px;">
                                    <div class="{clase_icon_box}">{icono_entrega_svg}</div>
                                    <div>
                                        <div style="font-size:15.5px; font-weight:900; {estilo_cli}">
                                            <span class="{clase_num}">#{idx_vis + 1}</span>{ped['cliente']}
                                        </div>
                                        <div style="font-size:11px; font-weight:700; color:#bae6fd; margin-top:3px;">{txt_meta}</div>
                                    </div>
                                </div>
                                <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">
                                    <span class="pro-pill-dia">{ped['dia']}</span>
                                    <span class="{clase_paq}">{txt_paq}</span>
                                    {badge_pago_ruta}
                                </div>
                            </div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

                    # Controles rápidos: ▲ Subir | ▼ Bajar | Entregado | Pago Pendiente (rojizo sin contorno)
                    c_up, c_down, c_check, c_pay = st.columns(
                        [0.13, 0.13, 0.38, 0.36]
                    )
                    with c_up:
                        if st.button(
                            "▲",
                            key=f"btn_up_ruta_{tid_r}",
                            disabled=(idx_vis == 0),
                            use_container_width=True,
                            help="Subir parada en el recorrido",
                        ):
                            mover_parada_ruta(tid_r, -1, ids_visibles_ruta)
                            st.rerun()
                    with c_down:
                        if st.button(
                            "▼",
                            key=f"btn_down_ruta_{tid_r}",
                            disabled=(idx_vis == len(paradas_visibles) - 1),
                            use_container_width=True,
                            help="Bajar parada en el recorrido",
                        ):
                            mover_parada_ruta(tid_r, 1, ids_visibles_ruta)
                            st.rerun()
                    with c_check:
                        cls_ent = f"ruta-ent-{tid_r}"
                        bg_e = "#059669" if es_ent else "#0284c7"
                        brd_e = "#34d399" if es_ent else "#38bdf8"
                        st.markdown(
                            f'<style>div.element-container:has(.{cls_ent}) + div.element-container button {{ background-color: {bg_e} !important; background: {bg_e} !important; border: 1.5px solid {brd_e} !important; height: 34px !important; min-height: 34px !important; }}</style>'
                            f'<div class="ruta-btn-anchor {cls_ent}" data-kds-offline-action="toggle_entrega_ruta" data-kds-offline-target="{tid_r}"></div>',
                            unsafe_allow_html=True,
                        )
                        lbl_ent = "✓ ENTREGADO" if es_ent else "ENTREGAR"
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
                        brd_p = (
                            "1.5px solid #34d399"
                            if es_pag
                            else "none"
                        )
                        st.markdown(
                            f'<style>div.element-container:has(.{cls_pag}) + div.element-container button {{ background-color: {bg_p} !important; background: {bg_p} !important; border: {brd_p} !important; color: #ffffff !important; height: 34px !important; min-height: 34px !important; }}</style>'
                            f'<div class="ruta-btn-anchor {cls_pag}" data-kds-offline-action="toggle_pago_ruta" data-kds-offline-target="{tid_r}"></div>',
                            unsafe_allow_html=True,
                        )
                        lbl_pag = (
                            "✓ PAGADO" if es_pag else "PAGO PENDIENTE"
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
                st.info(
                    "Aún no hay pedidos con nombre y día asignados para esta vista. Configúralos en Gestión de Tickets para que aparezcan aquí."
                )

        # ------------------------------------------
        # SUBPESTAÑA 1C: PAGOS PENDIENTES (ABONOS PARCIALES + LIQUIDACIÓN)
        # ------------------------------------------
        elif subtab_activa == "PAGOS":
            st.markdown(
                """
                <div class="pro-section-banner">
                    <div style="display: flex; align-items: center; gap: 12px;">
                        <div style="width:40px; height:40px; border-radius:12px; background:rgba(220,38,38,0.22); border:1.5px solid rgba(248,113,113,0.5); display:flex; align-items:center; justify-content:center; color:#fca5a5;">
                            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="1" x2="12" y2="23"></line><path d="M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"></path></svg>
                        </div>
                        <div>
                            <h3 style="margin: 0; font-size: 18px; font-weight: 900; color: #f8fafc; letter-spacing: 0.5px;">PAGOS PENDIENTES Y ABONOS</h3>
                            <p style="margin: 2px 0 0 0; font-size: 11px; font-weight: 700; color: #cbd5e1;">Registra abonos parciales (ej. $1,000 de $5,000) para ver el saldo exacto restante o liquida el total.</p>
                        </div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            if pedidos_configurados:
                pendientes_cobro = [
                    p for p in pedidos_configurados if not p["pagado"]
                ]
                ya_cobrados = [p for p in pedidos_configurados if p["pagado"]]

                saldo_total_pend = sum(
                    p["saldo_restante"] for p in pendientes_cobro
                )
                saldo_total_cobrado = sum(
                    p["abonado"] for p in pedidos_configurados
                )

                pk1, pk2, pk3 = st.columns(3)
                with pk1:
                    st.markdown(
                        f'<div class="pro-kpi-card"><div class="pro-kpi-value" style="color:#fca5a5;">{len(pendientes_cobro)}</div><div class="pro-kpi-label">Clientes por Cobrar</div></div>',
                        unsafe_allow_html=True,
                    )
                with pk2:
                    st.markdown(
                        f'<div class="pro-kpi-card"><div class="pro-kpi-value" style="color:#f87171;">${saldo_total_pend:,.2f}</div><div class="pro-kpi-label">Saldo Restante</div></div>',
                        unsafe_allow_html=True,
                    )
                with pk3:
                    st.markdown(
                        f'<div class="pro-kpi-card"><div class="pro-kpi-value" style="color:#34d399;">${saldo_total_cobrado:,.2f}</div><div class="pro-kpi-label">Abonado / Cobrado</div></div>',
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
                                f'<div style="margin-top:6px; padding-top:6px; border-top:1px solid rgba(255,255,255,0.08); font-size:11px; font-weight:800; color:#fde68a;">ABONOS REGISTRADOS: ${abonado_c:,.2f} (TICKET MANUAL SIN TOTAL EN LOYVERSE)</div>'
                                if abonado_c > 0
                                else ""
                            )

                        st.markdown(
                            f"""
                            <div class="pro-debt-card">
                                <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap;">
                                    <div style="font-size:15px; font-weight:900; color:#f8fafc;">
                                        {ped_c['cliente']}
                                    </div>
                                    <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">
                                        {badge_saldo_html}
                                        <span class="pro-pill-dia">{ped_c['dia']}</span>
                                    </div>
                                </div>
                                <div style="font-size:11px; font-weight:700; color:#94a3b8; margin-top:4px;">
                                    TICKET #{ped_c['folio']} · {txt_paq_c} · {estado_ent_txt}
                                </div>
                                {detalle_financiero_html}
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )

                        # Si es ticket manual sin total registrado, permitir capturar total opcional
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

                        # Fila de Abono parcial + Liquidar completo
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
                                f'<style>div.element-container:has(.{cls_ab_b}) + div.element-container button {{ background-color: #0284c7 !important; background: #0284c7 !important; border: none !important; color: #ffffff !important; height: 36px !important; min-height: 36px !important; }}</style>'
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
                                f'<style>div.element-container:has(.{cls_pag_c}) + div.element-container button {{ background-color: #059669 !important; background: #059669 !important; border: none !important; color: #ffffff !important; height: 36px !important; min-height: 36px !important; }}</style>'
                                f'<div class="ruta-btn-anchor {cls_pag_c}" data-kds-offline-action="toggle_pago_ruta" data-kds-offline-target="{tid_c}"></div>',
                                unsafe_allow_html=True,
                            )
                            if st.button(
                                "✓ LIQUIDAR TODO",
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
                                f"Reiniciar abonos de {ped_c['cliente']} ($0.00)",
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
                    st.success("No tienes pagos pendientes registrados.")

                if ya_cobrados:
                    st.markdown("<div style='height:12px;'></div>", unsafe_allow_html=True)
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

                        st.markdown(
                            f"""
                            <div class="pro-debt-card paid">
                                <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap;">
                                    <div style="font-size:14px; font-weight:800; color:#94a3b8; text-decoration:line-through;">
                                        {ped_p['cliente']}
                                    </div>
                                    <div style="display:flex; align-items:center; gap:6px;">
                                        <span class="pro-pill-pagado">✓ PAGADO {monto_p_str}</span>
                                        <span class="pro-pill-dia">{ped_p['dia']}</span>
                                    </div>
                                </div>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )

                        cls_rev_p = f"ruta-pag-rev-{tid_p_ok}"
                        st.markdown(
                            f'<style>div.element-container:has(.{cls_rev_p}) + div.element-container button {{ background-color: #111827 !important; background: #111827 !important; border: 1px solid #334155 !important; color: #94a3b8 !important; height: 30px !important; min-height: 30px !important; font-size: 11px !important; }}</style>'
                            f'<div class="ruta-btn-anchor {cls_rev_p}" data-kds-offline-action="toggle_pago_ruta" data-kds-offline-target="{tid_p_ok}"></div>',
                            unsafe_allow_html=True,
                        )
                        if st.button(
                            "REGRESAR A PAGO PENDIENTE",
                            key=f"btn_revertir_pago_{tid_p_ok}",
                            use_container_width=True,
                        ):
                            estado_global["abonos_ruta_tickets"].pop(
                                tid_p_ok, None
                            )
                            alternar_pago_ruta(tid_p_ok)
                            st.rerun()
            else:
                st.info(
                    "No hay pedidos asignados con cliente y día todavía."
                )

    # ==========================================
    # SECCIÓN 2: AJUSTES
    # ==========================================
    elif st.session_state.vista_local == "AJUSTES":
        st.markdown("### AJUSTES Y CONFIGURACIÓN")
        st.markdown("---")

        # 1. REPORTE Y RENDIMIENTO DE COLABORADORES
        st.markdown(
            """
            <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 12px;">
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#38bdf8" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="20" x2="18" y2="10"></line><line x1="12" y1="20" x2="12" y2="4"></line><line x1="6" y1="20" x2="6" y2="14"></line></svg>
                <h4 style="margin: 0; font-size: 14px; font-weight: 800; color: #ffffff;">REPORTE Y RENDIMIENTO DE COLABORADORES</h4>
            </div>
        """,
            unsafe_allow_html=True,
        )

        conteo_colab = {
            colab: 0 for colab in estado_global["colaboradores"]
        }
        desglose_productos_colab = {
            colab: [] for colab in estado_global["colaboradores"]
        }

        for prod, colab_asig in estado_global["asignaciones_productos"].items():
            if colab_asig in conteo_colab:
                cant_prod = conteo_productos.get(prod, 1)
                piezas_item = 1 if prod in infinitos_activos else cant_prod
                conteo_colab[colab_asig] += piezas_item
                desglose_productos_colab[colab_asig].append(
                    f"{piezas_item}x {prod}"
                )

        total_general_piezas = (
            sum(conteo_colab.values()) if sum(conteo_colab.values()) > 0 else 1
        )
        ranking_ordenado = sorted(
            conteo_colab.items(), key=lambda x: x[1], reverse=True
        )

        for pos, (nombre_colab, total_piezas) in enumerate(ranking_ordenado):
            if pos == 0:
                medalla = "👑 1.º LUGAR"
                estilo_tarjeta = "background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%); border: 2px solid #fbbf24; box-shadow: 0 0 15px rgba(251, 191, 36, 0.3);"
                color_texto_num = "#fbbf24"
            elif pos == 1:
                medalla = "🥈 2.º LUGAR"
                estilo_tarjeta = "background: #121827; border: 1px solid rgba(255,255,255,0.15);"
                color_texto_num = "#94a3b8"
            elif pos == 2:
                medalla = "🥉 3.º LUGAR"
                estilo_tarjeta = "background: #121827; border: 1px solid rgba(255,255,255,0.08);"
                color_texto_num = "#b45309"
            else:
                medalla = f"#{pos+1}"
                estilo_tarjeta = "background: #121827; border: 1px solid rgba(255,255,255,0.06);"
                color_texto_num = "#9ca3af"

            productos_asignados_str = (
                ", ".join(desglose_productos_colab[nombre_colab])
                if desglose_productos_colab[nombre_colab]
                else "Sin asignaciones registradas"
            )
            pct_colab = int((total_piezas / total_general_piezas) * 100)

            st.markdown(
                f"""
                <div style='{estilo_tarjeta} border-radius: 10px; padding: 10px 12px; margin-bottom: 8px;'>
                    <div style='display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px;'>
                        <span style='font-size: 12px; font-weight: 800; color: #ffffff;'>{medalla} - {nombre_colab}</span>
                        <span style='font-size: 12px; font-weight: 900; color: {color_texto_num};'>{total_piezas} pzas ({pct_colab}%)</span>
                    </div>
                    <div style='width: 100%; background: #1f2937; height: 6px; border-radius: 3px; overflow: hidden; margin-bottom: 6px;'>
                        <div style='width: {pct_colab}%; background: linear-gradient(90deg, #0077ed 0%, #38bdf8 100%); height: 100%; border-radius: 3px;'></div>
                    </div>
                    <div style='font-size: 10px; color: #9ca3af; font-weight: 700;'>Productos: {productos_asignados_str}</div>
                </div>
            """,
                unsafe_allow_html=True,
            )

        st.markdown("---")

        # 2. CREAR Y ADMINISTRAR TICKETS MANUALES
        st.markdown(
            """
            <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 6px;">
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#c084fc" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline><line x1="12" y1="18" x2="12" y2="12"></line><line x1="9" y1="15" x2="15" y2="15"></line></svg>
                <h4 style="margin: 0; font-size: 14px; font-weight: 800; color: #ffffff;">TICKETS MANUALES (FUERA DE LOYVERSE)</h4>
            </div>
            <p style="color: #9ca3af; font-size: 11px; margin-bottom: 8px;">Crea pedidos externos (WhatsApp, teléfono o directos). Se reflejan automáticamente tanto en Gestión de Tickets como en el Tablero de Producción.</p>
        """,
            unsafe_allow_html=True,
        )

        dias_activos_cfg = estado_global.get(
            "dias_entrega_activos", ["MIÉRCOLES", "JUEVES", "VIERNES"]
        )
        with st.form("form_crear_ticket_manual", clear_on_submit=True):
            col_tm1, col_tm2 = st.columns(2)
            with col_tm1:
                cliente_tm = st.text_input(
                    "Nombre o alias del cliente:",
                    placeholder="Ej. TIENDA LA ESPERANZA",
                )
            with col_tm2:
                dia_tm = st.selectbox(
                    "Día de entrega:", options=["SIN ASIGNAR"] + dias_activos_cfg
                )

            col_tm3, col_tm4, col_tm5 = st.columns([0.42, 0.38, 0.20])
            with col_tm3:
                modalidad_tm = st.selectbox(
                    "Modalidad de entrega:",
                    options=["PEDIDO EN RUTA", "PASAR A RECOGER"],
                )
            with col_tm4:
                nota_tm = st.text_input(
                    "Nota especial (opcional):",
                    placeholder="Ej. ENTREGAR ANTES DE LAS 2 PM",
                )
            with col_tm5:
                paquetes_tm = st.number_input(
                    "Paquetes:", min_value=1, max_value=50, value=1, step=1
                )

            productos_tm_txt = st.text_area(
                "Productos del pedido (uno por renglón, ej. 3x Fritura con chile):",
                placeholder="3x Fritura con chile\n2x Fritura de cuadro\n1x Cacahuate japonés",
                height=110,
            )
            btn_crear_ticket_manual = st.form_submit_button(
                "CREAR TICKET MANUAL", use_container_width=True
            )

            if btn_crear_ticket_manual:
                items_parseados = parsear_lineas_productos_manuales(
                    productos_tm_txt
                )
                if not cliente_tm.strip():
                    st.warning("Escribe el nombre o alias del cliente.")
                elif not items_parseados:
                    st.warning(
                        "Agrega al menos un producto válido (ejemplo: 2x Fritura con chile)."
                    )
                else:
                    nuevo_id_tm = f"manual_{int(time.time() * 1000)}"
                    folio_tm = (
                        f"M-{len(estado_global['tickets_manuales']) + 1:02d}"
                    )
                    ahora_utc_tm = datetime.now(timezone.utc)
                    nombre_cli_upper = cliente_tm.strip().upper()
                    nota_tm_upper = nota_tm.strip().upper()

                    nuevo_recibo_manual = {
                        "id": nuevo_id_tm,
                        "receipt_number": folio_tm,
                        "customer_name": nombre_cli_upper,
                        "created_at": ahora_utc_tm.isoformat(),
                        "receipt_date": ahora_utc_tm.isoformat(),
                        "note": nota_tm_upper,
                        "line_items": items_parseados,
                        "es_manual": True,
                    }
                    estado_global["tickets_manuales"].append(
                        nuevo_recibo_manual
                    )
                    estado_global["titulos_personalizados_tickets"][
                        nuevo_id_tm
                    ] = nombre_cli_upper
                    estado_global["paquetes_tickets"][nuevo_id_tm] = int(
                        paquetes_tm
                    )
                    if nota_tm_upper:
                        estado_global["notas_personalizadas_tickets"][
                            nuevo_id_tm
                        ] = nota_tm_upper
                    if dia_tm != "SIN ASIGNAR":
                        estado_global["dias_entrega_tickets"][
                            nuevo_id_tm
                        ] = dia_tm
                    estado_global["tipos_entrega_tickets"][
                        nuevo_id_tm
                    ] = modalidad_tm
                    estado_global["descartar_celebracion"] = False
                    estado_global["descartar_celebracion_tickets"] = False
                    disparar_sync()
                    st.toast(f"Ticket manual {folio_tm} creado")
                    st.rerun()

        if estado_global.get("tickets_manuales"):
            for idx_tm, t_man_item in enumerate(
                list(estado_global["tickets_manuales"])
            ):
                tm_id = t_man_item["id"]
                tm_folio = t_man_item.get("receipt_number", "M-00")
                tm_cli = estado_global["titulos_personalizados_tickets"].get(
                    tm_id, t_man_item.get("customer_name", "CLIENTE")
                )
                tm_items = t_man_item.get("line_items", [])
                resumen_it_tm = ", ".join(
                    [f"{it['quantity']}x {it['item_name']}" for it in tm_items]
                )

                with st.expander(f"Ticket Manual #{tm_folio} · {tm_cli}"):
                    st.caption(f"Artículos: {resumen_it_tm}")
                    if st.button(
                        "Eliminar ticket manual",
                        key=f"del_tm_{tm_id}",
                        use_container_width=True,
                    ):
                        estado_global["tickets_manuales"] = [
                            t
                            for t in estado_global["tickets_manuales"]
                            if t.get("id") != tm_id
                        ]
                        estado_global["tickets_fijados"].discard(tm_id)
                        estado_global["paquetes_tickets"].pop(tm_id, None)
                        estado_global["entregas_ruta_tickets"].discard(tm_id)
                        estado_global["pagos_ruta_tickets"].discard(tm_id)
                        estado_global["abonos_ruta_tickets"].pop(tm_id, None)
                        estado_global["montos_manuales_tickets"].pop(
                            tm_id, None
                        )
                        if tm_id in estado_global.get("orden_ruta_tickets", []):
                            estado_global["orden_ruta_tickets"].remove(tm_id)
                        estado_global["titulos_personalizados_tickets"].pop(
                            tm_id, None
                        )
                        estado_global["notas_personalizadas_tickets"].pop(
                            tm_id, None
                        )
                        estado_global["dias_entrega_tickets"].pop(tm_id, None)
                        estado_global["tipos_entrega_tickets"].pop(tm_id, None)
                        estado_global["tickets_completados_items"] = {
                            k
                            for k in estado_global["tickets_completados_items"]
                            if not k.startswith(f"{tm_id}_")
                        }
                        disparar_sync()
                        st.toast("Ticket manual eliminado")
                        st.rerun()

        st.markdown("---")

        # NOTIFICACIONES SONORAS
        st.markdown(
            """
            <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 4px;">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#38bdf8" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"></polygon><path d="M19.07 4.93a10 10 0 0 1 0 14.14"></path><path d="M15.54 8.46a5 5 0 0 1 0 7.07"></path></svg>
                <h4 style="margin: 0; font-size: 14px; font-weight: 800; color: #ffffff;">ALERTAS Y SONIDO</h4>
            </div>
        """,
            unsafe_allow_html=True,
        )

        col_snd1, col_snd2 = st.columns([0.7, 0.3])
        with col_snd1:
            st.checkbox(
                "Activar sonido al recibir un ticket nuevo de Loyverse",
                value=estado_global.get("sonido_nuevo_ticket", True),
                key="chk_sonido_nuevo_ticket",
                on_change=toggle_sonido_callback,
            )
        with col_snd2:
            if st.button("Probar sonido", use_container_width=True):
                reproducir_alerta_nuevo_pedido()

        st.markdown("---")

        # CONFIGURACIÓN DE DÍAS DE ENTREGA DESBLOQUEABLES
        st.markdown(
            """
            <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 4px;">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#38bdf8" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="18" rx="2" ry="2"></rect><line x1="16" y1="2" x2="16" y2="6"></line><line x1="8" y1="2" x2="8" y2="6"></line><line x1="3" y1="10" x2="21" y2="10"></line></svg>
                <h4 style="margin: 0; font-size: 14px; font-weight: 800; color: #ffffff;">DÍAS DE ENTREGA ACTIVOS</h4>
            </div>
            <p style="color: #9ca3af; font-size: 11px; margin-bottom: 8px;">Marca o desmarca los días que deseas habilitar en Gestión de Tickets (se guardan al instante):</p>
        """,
            unsafe_allow_html=True,
        )

        dias_actuales = estado_global.get(
            "dias_entrega_activos", ["MIÉRCOLES", "JUEVES", "VIERNES"]
        )
        cols_dias_chk = st.columns(4)
        for idx_d, dia_nombre in enumerate(TODOS_LOS_DIAS_SEMANA):
            with cols_dias_chk[idx_d % 4]:
                st.checkbox(
                    dia_nombre,
                    value=(dia_nombre in dias_actuales),
                    key=f"chk_dia_activo_{dia_nombre}",
                    on_change=toggle_dia_activo_callback,
                    args=(dia_nombre,),
                )

        st.markdown("---")

        st.markdown(
            """
            <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 8px;">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#38bdf8" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline><line x1="16" y1="13" x2="8" y2="13"></line><line x1="16" y1="17" x2="8" y2="17"></line><polyline points="10 9 9 9 8 9"></polyline></svg>
                <h4 style="margin: 0; font-size: 14px; font-weight: 800; color: #ffffff;">NOTAS DEL TABLERO</h4>
            </div>
        """,
            unsafe_allow_html=True,
        )

        with st.form("form_notas_tablero", clear_on_submit=True):
            nueva_nota_ajustes = st.text_input("Nueva nota:")
            btn_add_nota = st.form_submit_button(
                "Agregar", use_container_width=True
            )

            if btn_add_nota and nueva_nota_ajustes.strip():
                estado_global["notas_tablero"].append(
                    nueva_nota_ajustes.strip().upper()
                )
                disparar_sync()
                st.toast("Agregada")
                st.rerun()

        if estado_global["notas_tablero"]:
            for idx_n, nota_act in enumerate(estado_global["notas_tablero"]):
                with st.expander(f"Nota {idx_n + 1}: {nota_act[:30]}..."):
                    with st.form(key=f"form_edit_nota_{idx_n}"):
                        nota_editada_txt = st.text_input(
                            "Editar:", value=nota_act
                        )
                        col_ne1, col_ne2 = st.columns(2)
                        with col_ne1:
                            btn_guardar_nota = st.form_submit_button(
                                "GUARDAR", use_container_width=True
                            )
                        with col_ne2:
                            btn_borrar_nota = st.form_submit_button(
                                "BORRAR", use_container_width=True
                            )

                        if btn_guardar_nota and nota_editada_txt.strip():
                            estado_global["notas_tablero"][
                                idx_n
                            ] = nota_editada_txt.strip().upper()
                            disparar_sync()
                            st.rerun()
                        if btn_borrar_nota:
                            estado_global["notas_tablero"].pop(idx_n)
                            disparar_sync()
                            st.rerun()

        st.markdown("---")

        st.markdown(
            """
            <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 8px;">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#38bdf8" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="5" x2="12" y2="19"></line><line x1="5" y1="12" x2="19" y2="12"></line></svg>
                <h4 style="margin: 0; font-size: 14px; font-weight: 800; color: #ffffff;">PRODUCTOS MANUALES</h4>
            </div>
        """,
            unsafe_allow_html=True,
        )

        with st.form("form_agregar_manual", clear_on_submit=True):
            nombre_manual = st.text_input("Nombre")
            col_chk1, col_chk2 = st.columns(2)
            with col_chk1:
                es_infinito_nuevo = st.checkbox("Infinito")
            with col_chk2:
                es_urgente_nuevo = st.checkbox("Urgente")
            cantidad_manual = st.number_input(
                "Cantidad", min_value=1, value=1, step=1
            )
            submit_manual = st.form_submit_button("Agregar")

            if submit_manual and nombre_manual.strip():
                prod_key = nombre_manual.strip().upper()
                estado_global["productos_manuales_global"][prod_key] = {
                    "cantidad": int(cantidad_manual),
                    "infinito": es_infinito_nuevo,
                    "urgente": es_urgente_nuevo,
                }
                estado_global["tiempos_creacion_manual"][prod_key] = time.time()
                if es_urgente_nuevo:
                    estado_global["urgentes_activos"].add(prod_key)
                disparar_sync()
                st.rerun()

        if estado_global["productos_manuales_global"]:
            for p_nombre, p_datos in list(
                estado_global["productos_manuales_global"].items()
            ):
                p_cant = (
                    p_datos.get("cantidad", 1)
                    if isinstance(p_datos, dict)
                    else p_datos
                )
                p_inf = (
                    p_datos.get("infinito", False)
                    if isinstance(p_datos, dict)
                    else False
                )
                p_urg = p_nombre in estado_global["urgentes_activos"]

                with st.expander(f"Editar {p_nombre}"):
                    with st.form(key=f"form_edit_{p_nombre}"):
                        nuevo_urg_val = st.checkbox(
                            "Urgente", value=p_urg, key=f"urg_{p_nombre}"
                        )
                        nuevo_inf_val = st.checkbox(
                            "Infinito", value=p_inf, key=f"inf_{p_nombre}"
                        )
                        nueva_cant_val = st.number_input(
                            "Cantidad",
                            min_value=1,
                            value=p_cant,
                            step=1,
                            key=f"cant_{p_nombre}",
                        )

                        col_e1, col_e2 = st.columns(2)
                        with col_e1:
                            btn_aceptar_edit = st.form_submit_button("Guardar")
                        with col_e2:
                            btn_borrar_item = st.form_submit_button("Borrar")

                        if btn_aceptar_edit:
                            estado_global["productos_manuales_global"][
                                p_nombre
                            ] = {
                                "cantidad": int(nueva_cant_val),
                                "infinito": nuevo_inf_val,
                                "urgente": nuevo_urg_val,
                            }
                            if nuevo_urg_val:
                                estado_global["urgentes_activos"].add(p_nombre)
                            else:
                                estado_global["urgentes_activos"].discard(
                                    p_nombre
                                )
                            disparar_sync()
                            st.rerun()

                        if btn_borrar_item:
                            estado_global["productos_manuales_global"].pop(
                                p_nombre, None
                            )
                            estado_global["tiempos_creacion_manual"].pop(
                                p_nombre, None
                            )
                            estado_global["cantidades_previas_productos"].pop(
                                p_nombre, None
                            )
                            estado_global["completados"].discard(p_nombre)
                            estado_global["cantidades_al_completar"].pop(
                                p_nombre, None
                            )
                            estado_global["asignaciones_productos"].pop(
                                p_nombre, None
                            )
                            estado_global["urgentes_activos"].discard(p_nombre)
                            disparar_sync()
                            st.rerun()

        st.markdown("---")

        st.markdown(
            """
            <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 8px;">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#38bdf8" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"></path><circle cx="12" cy="7" r="4"></circle></svg>
                <h4 style="margin: 0; font-size: 14px; font-weight: 800; color: #ffffff;">COLABORADORES</h4>
            </div>
        """,
            unsafe_allow_html=True,
        )

        with st.form("form_colaboradores", clear_on_submit=False):
            colab_inputs = []
            for idx_c in range(st.session_state.num_campos_colab):
                nombre_actual = (
                    estado_global["colaboradores"][idx_c]
                    if idx_c < len(estado_global["colaboradores"])
                    else ""
                )
                c_in = st.text_input(
                    f"Colaborador {idx_c + 1}",
                    value=nombre_actual,
                    key=f"input_colab_{idx_c}",
                )
                colab_inputs.append(c_in)

            col_cf1, col_cf2 = st.columns(2)
            with col_cf1:
                btn_guardar_colabs = st.form_submit_button(
                    "Guardar Colaboradores", use_container_width=True
                )
            with col_cf2:
                btn_mas_colab = st.form_submit_button(
                    "Agregar más", use_container_width=True
                )

            if btn_mas_colab:
                st.session_state.num_campos_colab += 2
                st.rerun()

            if btn_guardar_colabs:
                nombres_limpios = [
                    c.strip().upper() for c in colab_inputs if c.strip()
                ]
                estado_global["colaboradores"] = nombres_limpios
                config_guardada["colaboradores"] = nombres_limpios
                guardar_configuracion_sistema(config_guardada)
                disparar_sync(guardar_disco=False)
                st.toast("Guardado")
                st.rerun()

        st.markdown("---")

        st.markdown(
            """
            <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 8px;">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#38bdf8" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="7"></rect><rect x="14" y="3" width="7" height="7"></rect><rect x="14" y="14" width="7" height="7"></rect><rect x="3" y="14" width="7" height="7"></rect></svg>
                <h4 style="margin: 0; font-size: 14px; font-weight: 800; color: #ffffff;">DISEÑO DE CUADRÍCULA</h4>
            </div>
        """,
            unsafe_allow_html=True,
        )

        with st.form("form_config_columnas"):
            nuevo_num_cols = st.selectbox(
                "Columnas de productos:",
                options=[3, 4, 5, 6],
                index=[3, 4, 5, 6].index(estado_global["num_columnas"])
                if estado_global["num_columnas"] in [3, 4, 5, 6]
                else 2,
            )
            btn_guardar_cols = st.form_submit_button(
                "Guardar Columnas", use_container_width=True
            )
            if btn_guardar_cols:
                estado_global["num_columnas"] = int(nuevo_num_cols)
                config_guardada["num_columnas"] = int(nuevo_num_cols)
                guardar_configuracion_sistema(config_guardada)
                disparar_sync(guardar_disco=False)
                st.toast("Actualizado")
                st.rerun()

        st.markdown("---")

        # CANDADO HERMÉTICO Y FILTRO MANUAL DE FECHA Y HORA
        st.markdown(
            """
            <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 6px;">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#fbbf24" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"></rect><path d="M7 11V7a5 5 0 0 1 10 0v4"></path></svg>
                <h4 style="margin: 0; font-size: 14px; font-weight: 800; color: #ffffff;">CANDADO Y FILTRO DE FECHA / HORA</h4>
            </div>
            <p style="color: #9ca3af; font-size: 11px; margin-bottom: 8px;">Bloquea herméticamente cualquier pedido anterior a la fecha y hora configuradas (Hora México).</p>
        """,
            unsafe_allow_html=True,
        )

        corte_actual_mx = estado_global["hora_corte_utc"].astimezone(TZ_MEXICO)
        estado_candado_txt = (
            "SELLADO (ESTRICTO)"
            if estado_global.get("candado_corte_activo")
            else "DESDE INICIO DEL DÍA"
        )
        st.markdown(
            f"""
            <div style="background: rgba(245, 158, 11, 0.12); border: 1px solid rgba(251, 191, 36, 0.4); border-radius: 9px; padding: 8px 12px; margin-bottom: 10px; font-size: 11.5px; font-weight: 800; color: #fcd34d;">
                ESTADO DEL CANDADO: {estado_candado_txt} · RECIBIENDO PEDIDOS POSTERIORES A: {corte_actual_mx.strftime('%d/%m/%Y %I:%M:%S %p')}
            </div>
        """,
            unsafe_allow_html=True,
        )

        with st.form("form_filtro_fecha_hora_corte"):
            col_fh1, col_fh2 = st.columns(2)
            with col_fh1:
                fecha_corte_input = st.date_input(
                    "Fecha mínima (México):", value=corte_actual_mx.date()
                )
            with col_fh2:
                hora_corte_input = st.time_input(
                    "Hora mínima (México):",
                    value=corte_actual_mx.time().replace(microsecond=0),
                )

            limpiar_al_aplicar = st.checkbox(
                "Limpiar también el tablero y los tickets actuales al sellar",
                value=False,
            )
            btn_sellar_filtro_fh = st.form_submit_button(
                "SELLAR CANDADO CON ESTA FECHA Y HORA",
                use_container_width=True,
            )

            if btn_sellar_filtro_fh:
                dt_mx_nuevo = datetime.combine(
                    fecha_corte_input, hora_corte_input
                ).replace(tzinfo=TZ_MEXICO)
                aplicar_corte_hermetico(
                    dt_mx_nuevo.astimezone(timezone.utc),
                    limpiar_contenido=limpiar_al_aplicar,
                )
                st.toast(
                    f"Candado sellado desde {dt_mx_nuevo.strftime('%d/%m/%Y %I:%M %p')}"
                )
                st.rerun()

        col_res1, col_res2 = st.columns(2)
        with col_res1:
            if st.button("Limpiar tablero (Ahora)", use_container_width=True):
                borrar_todo()
                st.rerun()
        with col_res2:
            if st.button("Restaurar Respaldo", use_container_width=True):
                restaurar_estado()
                st.rerun()

    # ==========================================
    # SECCIÓN 3: TABLERO DE PRODUCCIÓN
    # ==========================================
    else:
        if (
            conteo_productos
            and piezas_pendientes == 0
            and not estado_global["descartar_celebracion"]
        ):
            st.markdown(
                f"""
                <div class="full-screen-celebracion">
                    <img src="{LOGO_URL}" class="img-celebracion-logo" style="height: 65px; width: auto; filter: drop-shadow(0 3px 10px rgba(255, 149, 0, 0.6));" alt="Logo">
                    <h2 style="color: #ff9500; font-weight: 800; font-size: 20px; text-transform: uppercase; margin-bottom: 4px;">PRODUCCIÓN FINALIZADA</h2>
                    <p style="color: #9ca3af; font-weight: 700; font-size: 12px; margin-bottom: 10px;">Se han completado todos los pedidos pendientes.</p>
                </div>
            """,
                unsafe_allow_html=True,
            )

            if st.button(
                "REVISAR PENDIENTES",
                use_container_width=True,
                type="primary",
                key="btn_pantalla_completa_cerrar",
            ):
                estado_global["descartar_celebracion"] = True
                disparar_sync()
                st.rerun()

        else:
            if conteo_productos:
                activos = []
                completados = []

                for prod, cant_total in conteo_productos.items():
                    if prod in estado_global["completados"]:
                        completados.append((prod, cant_total))
                    else:
                        activos.append((prod, cant_total))

                def clave_ordenamiento(item):
                    producto, _ = item
                    es_urgente = producto in urgentes_activos
                    prioridad = 0 if es_urgente else 1
                    return (prioridad, normalizar_texto_orden(producto))

                activos.sort(key=clave_ordenamiento)
                completados.sort(key=lambda x: normalizar_texto_orden(x[0]))

                num_cols_grid = estado_global.get("num_columnas", 5)

                def renderizar_lista_productos(lista):
                    for i in range(0, len(lista), num_cols_grid):
                        grupo = lista[i : i + num_cols_grid]
                        cols = st.columns(num_cols_grid)

                        for idx, (producto, cant_total) in enumerate(grupo):
                            with cols[idx]:
                                es_completado = (
                                    producto in estado_global["completados"]
                                )
                                es_infinito = producto in infinitos_activos
                                es_urgente = producto in urgentes_activos
                                colab_asignado = estado_global[
                                    "asignaciones_productos"
                                ].get(producto)

                                tiempo_creacion = estado_global[
                                    "tiempos_creacion_manual"
                                ].get(producto, 0)
                                es_nuevo_azul = (
                                    ahora_epoch - tiempo_creacion < 30
                                ) and not es_completado

                                if es_infinito:
                                    valor_mostrar = "∞"
                                else:
                                    cant_base = estado_global[
                                        "cantidades_al_completar"
                                    ].get(producto, 0)
                                    cant_mostrar = (
                                        cant_total
                                        if es_completado
                                        else (cant_total - cant_base)
                                    )
                                    valor_mostrar = str(cant_mostrar)

                                if es_nuevo_azul:
                                    clase_css = (
                                        "card-master-nuevo-azul anim-azul-nuevo"
                                    )
                                    texto_estado = "NUEVO"
                                    html_flama = ""
                                elif es_urgente and not es_completado:
                                    clase_css = "card-master-urgente"
                                    texto_estado = "TERMINAR"
                                    html_flama = "🔥 "
                                elif colab_asignado and not es_completado:
                                    clase_css = "card-master-asignado"
                                    texto_estado = "TERMINAR"
                                    html_flama = ""
                                elif es_completado:
                                    clase_css = "card-master-completado"
                                    texto_estado = "REVISAR"
                                    html_flama = ""
                                else:
                                    clase_css = "card-master-pendiente"
                                    texto_estado = "PENDIENTE"
                                    html_flama = ""

                                html_badge_colab = (
                                    f'<div class="colab-asignado-txt">{colab_asignado}</div>'
                                    if colab_asignado
                                    else ""
                                )

                                st.markdown(
                                    f"""
                                    <div class="card-master-container {clase_css}">
                                        <div class="card-content-top">
                                            <div class="card-master-title" title="{producto}">{html_flama}{producto}</div>
                                            <div class="card-master-num">{valor_mostrar}</div>
                                        </div>
                                        {html_badge_colab}
                                    </div>
                                """,
                                    unsafe_allow_html=True,
                                )

                                col_f1, col_f2 = st.columns(
                                    [0.46, 0.54], gap="small"
                                )
                                with col_f1:
                                    if st.button(
                                        texto_estado,
                                        key=f"tarjeta_btn_{producto}",
                                        use_container_width=True,
                                    ):
                                        alternar_estado(producto, cant_total)
                                        st.rerun()

                                with col_f2:
                                    lista_colabs = ["NINGUNO"] + estado_global[
                                        "colaboradores"
                                    ]
                                    index_actual = 0
                                    if (
                                        colab_asignado
                                        and colab_asignado in lista_colabs
                                    ):
                                        index_actual = lista_colabs.index(
                                            colab_asignado
                                        )

                                    st.selectbox(
                                        f"Asignar {producto}",
                                        options=lista_colabs,
                                        index=index_actual,
                                        key=f"select_asignar_{producto}",
                                        label_visibility="collapsed",
                                        on_change=asignar_colaborador_callback,
                                        args=(producto,),
                                    )

                if activos:
                    renderizar_lista_productos(activos)

                if completados:
                    st.markdown(
                        """
                        <div class="divider-completados">
                            <span>PRODUCTOS TERMINADOS</span>
                        </div>
                    """,
                        unsafe_allow_html=True,
                    )
                    renderizar_lista_productos(completados)

            else:
                st.info("No hay pedidos registrados en este periodo.")

    st.markdown(
        f"""
        <div class="footer-sutil">
            PROCESADAS HOY: <span>{piezas_completadas}</span> DE <span>{piezas_totales}</span> PIEZAS
        </div>
    """,
        unsafe_allow_html=True,
    )


renderizar_aplicacion()
