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

# 0. PERSISTENCIA, SUPABASE Y CONFIGURACIÓN
CONFIG_FILE = "config_sistema.json"
ESTADO_OPERATIVO_FILE = "estado_operativo.json"
CLIENTES_DB_FILE = "clientes_permanentes.json"

SUPABASE_URL = st.secrets.get(
    "SUPABASE_URL", "https://paajihqqjhuiawjaciwz.supabase.co"
).rstrip("/")
SUPABASE_KEY = st.secrets.get(
    "SUPABASE_KEY", "sb_publishable_TmkCiYNAeyotsGA1flNNKA__SNtJPVX"
)
SUPABASE_TABLE = st.secrets.get("SUPABASE_TABLE", "clientes")

HEADERS_SUPABASE = {
    "apikey": SUPABASE_KEY,
    "Authorization": f"Bearer {SUPABASE_KEY}",
    "Content-Type": "application/json",
    "Prefer": "return=representation",
}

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


def cargar_clientes_supabase():
    """Lee los clientes directamente desde Supabase REST API."""
    if not SUPABASE_URL or not SUPABASE_KEY:
        return None
    try:
        url = f"{SUPABASE_URL}/rest/v1/{SUPABASE_TABLE}?select=*"
        resp = requests.get(url, headers=HEADERS_SUPABASE, timeout=5)
        if resp.status_code == 200:
            rows = resp.json()
            if isinstance(rows, list):
                lista = []
                for r in rows:
                    cod = str(
                        r.get("codigo_cliente", r.get("codigo", "")) or ""
                    ).strip().upper()
                    nom = str(
                        r.get("nombre_cliente", r.get("nombre", "")) or ""
                    ).strip().upper()
                    if not cod or not nom:
                        continue
                    dia_h = str(
                        r.get("dia_entrega", r.get("dia_habitual", "")) or ""
                    ).strip().upper()
                    mod_h = str(
                        r.get(
                            "modalidad",
                            r.get("modalidad_habitual", "PEDIDO EN RUTA"),
                        )
                        or "PEDIDO EN RUTA"
                    ).strip().upper()
                    lista.append({
                        "codigo": cod,
                        "nombre": nom,
                        "dia_habitual": (
                            dia_h if dia_h in TODOS_LOS_DIAS_SEMANA else ""
                        ),
                        "modalidad_habitual": (
                            "PASAR A RECOGER"
                            if mod_h in ("ENTREGA LOCAL", "PASAR A RECOGER")
                            else "PEDIDO EN RUTA"
                        ),
                    })
                return lista
    except Exception:
        pass
    return None


def upsert_cliente_supabase(
    codigo,
    nombre,
    dia_habitual="",
    modalidad_habitual="PEDIDO EN RUTA",
    codigo_anterior=None,
):
    """Guarda o actualiza un cliente en Supabase."""
    if not SUPABASE_URL or not SUPABASE_KEY:
        return False
    try:
        if codigo_anterior and codigo_anterior != codigo:
            eliminar_cliente_supabase(codigo_anterior)
        url = f"{SUPABASE_URL}/rest/v1/{SUPABASE_TABLE}?on_conflict=codigo_cliente"
        headers_up = dict(HEADERS_SUPABASE)
        headers_up["Prefer"] = (
            "resolution=merge-duplicates,return=representation"
        )
        payload = {
            "codigo_cliente": str(codigo).strip().upper(),
            "nombre_cliente": str(nombre).strip().upper(),
            "dia_entrega": str(dia_habitual).strip().upper(),
            "modalidad": str(modalidad_habitual).strip().upper(),
        }
        resp = requests.post(url, headers=headers_up, json=payload, timeout=5)
        return resp.status_code in (200, 201, 204)
    except Exception:
        return False


def eliminar_cliente_supabase(codigo):
    """Elimina un cliente por codigo_cliente en Supabase."""
    if not SUPABASE_URL or not SUPABASE_KEY:
        return False
    try:
        cod_u = str(codigo).strip().upper()
        url = f"{SUPABASE_URL}/rest/v1/{SUPABASE_TABLE}?codigo_cliente=eq.{requests.utils.quote(cod_u)}"
        resp = requests.delete(url, headers=HEADERS_SUPABASE, timeout=5)
        return resp.status_code in (200, 204)
    except Exception:
        return False

SUPABASE_PAGOS_TABLE = st.secrets.get("SUPABASE_PAGOS_TABLE", "adeudos_pagos")


def cargar_pagos_supabase():
    """Lee todos los adeudos y abonos desde Supabase."""
    if not SUPABASE_URL or not SUPABASE_KEY:
        return None
    try:
        url = f"{SUPABASE_URL}/rest/v1/{SUPABASE_PAGOS_TABLE}?select=*"
        resp = requests.get(url, headers=HEADERS_SUPABASE, timeout=5)
        if resp.status_code == 200:
            rows = resp.json()
            if isinstance(rows, list):
                return rows
    except Exception:
        pass
    return None


def upsert_pago_supabase(
    ticket_id,
    folio="",
    cliente="",
    codigo_cliente="",
    dia_entrega="",
    monto_total=0.0,
    abonado=0.0,
    pagado=False,
):
    """Guarda o actualiza el estado de adeudo/abono de un ticket en Supabase."""
    if not SUPABASE_URL or not SUPABASE_KEY or not ticket_id:
        return False
    try:
        url = f"{SUPABASE_URL}/rest/v1/{SUPABASE_PAGOS_TABLE}?on_conflict=ticket_id"
        headers_up = dict(HEADERS_SUPABASE)
        headers_up["Prefer"] = "resolution=merge-duplicates,return=representation"
        payload = {
            "ticket_id": str(ticket_id),
            "folio": str(folio or ""),
            "cliente": str(cliente or "").strip().upper(),
            "codigo_cliente": str(codigo_cliente or "").strip().upper(),
            "dia_entrega": str(dia_entrega or "").strip().upper(),
            "monto_total": float(monto_total or 0.0),
            "abonado": float(abonado or 0.0),
            "pagado": bool(pagado),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        resp = requests.post(url, headers=headers_up, json=payload, timeout=5)
        return resp.status_code in (200, 201, 204)
    except Exception:
        return False

def sincronizar_adeudos_desde_supabase(estado):
    """Descarga adeudos/abonos desde Supabase y reconstruye tickets faltantes."""
    rows = cargar_pagos_supabase()
    if rows is None:
        return None

    ids_archivados = {
        str(t.get("id", "")).strip()
        for t in estado.get("tickets_archivados_pagos", [])
    }
    count_sync = 0

    for rp in rows:
        tid_rp = str(rp.get("ticket_id", "")).strip()
        if not tid_rp:
            continue
        count_sync += 1

        if rp.get("pagado"):
            estado["pagos_ruta_tickets"].add(tid_rp)
        else:
            estado["pagos_ruta_tickets"].discard(tid_rp)

        ab_val = float(rp.get("abonado") or 0.0)
        if ab_val > 0:
            estado["abonos_ruta_tickets"][tid_rp] = ab_val
        else:
            estado["abonos_ruta_tickets"].pop(tid_rp, None)

        mt_val = float(rp.get("monto_total") or 0.0)
        if mt_val > 0:
            estado["montos_manuales_tickets"][tid_rp] = mt_val

        cli_rp = str(rp.get("cliente") or "").strip().upper()
        cod_rp = str(rp.get("codigo_cliente") or "").strip().upper()
        dia_rp = str(rp.get("dia_entrega") or "").strip().upper()
        folio_rp = str(rp.get("folio") or tid_rp).strip()

        if cli_rp:
            estado["titulos_personalizados_tickets"].setdefault(tid_rp, cli_rp)
        if cod_rp:
            estado["codigos_clientes_tickets"].setdefault(tid_rp, cod_rp)
        if dia_rp:
            estado["dias_entrega_tickets"].setdefault(tid_rp, dia_rp)

        # Reconstruye el ticket en archivados para que aparezca en PAGOS tras reinicios
        if tid_rp not in ids_archivados:
            estado.setdefault("tickets_archivados_pagos", []).append({
                "id": tid_rp,
                "receipt_number": folio_rp,
                "customer_name": cli_rp or f"PEDIDO #{folio_rp}",
                "total_money": mt_val,
                "line_items": [],
                "es_manual": True,
            })
            ids_archivados.add(tid_rp)

    return count_sync


def guardar_clientes_permanentes_disco(lista_clientes):
    try:
        tmp_file = f"{CLIENTES_DB_FILE}.tmp"
        with open(tmp_file, "w", encoding="utf-8") as f:
            json.dump(lista_clientes, f, ensure_ascii=False, indent=2)
        os.replace(tmp_file, CLIENTES_DB_FILE)
    except Exception:
        pass


def cargar_clientes_permanentes_disco(clientes_fallback=None):
    lista_raw = cargar_clientes_supabase()
    if lista_raw is None:
        lista_raw = []
        if os.path.exists(CLIENTES_DB_FILE):
            try:
                with open(CLIENTES_DB_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, list):
                        lista_raw = data
            except Exception:
                pass
    if (
        not lista_raw
        and isinstance(clientes_fallback, list)
        and clientes_fallback
    ):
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
    if resultado:
        guardar_clientes_permanentes_disco(resultado)
    return resultado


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
                if "pin_acceso_qr" not in data or not str(
                    data["pin_acceso_qr"]
                ).strip():
                    data["pin_acceso_qr"] = "0410"
                if "impresora_bt_nombre" not in data:
                    data["impresora_bt_nombre"] = ""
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
        "pin_acceso_qr": "0410",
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
LOGO_ETIQUETA_URL = "https://raw.githubusercontent.com/Montoya100/Pedidos-Frimex/main/logo_etiqueta.png"
LOGO_ETIQUETA_B64 = (
    obtener_base64_imagen("logo_etiqueta.png")
    if os.path.exists("logo_etiqueta.png")
    else LOGO_ETIQUETA_URL
)

def svg_icon(name, size=18, color="currentColor"):
    paths = {
        "clipboard": '<path d="M9 5H7a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-2"></path><rect x="9" y="3" width="6" height="4" rx="1"></rect>',
        "truck": '<rect x="1" y="3" width="15" height="13"></rect><polygon points="16 8 20 8 23 11 23 16 16 16 16 8"></polygon><circle cx="5.5" cy="18.5" r="2.5"></circle><circle cx="18.5" cy="18.5" r="2.5"></circle>',
        "card": '<rect x="2" y="5" width="20" height="14" rx="2"></rect><line x1="2" y1="10" x2="22" y2="10"></line>',
        "settings": '<circle cx="12" cy="12" r="3"></circle><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33h.09a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51h.09a1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82v.09a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"></path>',
        "users": '<path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"></path><circle cx="9" cy="7" r="4"></circle><path d="M23 21v-2a4 4 0 0 0-3-3.87"></path><path d="M16 3.13a4 4 0 0 1 0 7.75"></path>',
        "printer": '<polyline points="6 9 6 2 18 2 18 9"></polyline><path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"></path><rect x="6" y="14" width="12" height="8"></rect>',
        "lock": '<rect x="3" y="11" width="18" height="11" rx="2" ry="2"></rect><path d="M7 11V7a5 5 0 0 1 10 0v4"></path>',
        "note": '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline><line x1="8" y1="13" x2="16" y2="13"></line><line x1="8" y1="17" x2="13" y2="17"></line>',
        "clock": '<circle cx="12" cy="12" r="10"></circle><polyline points="12 6 12 12 16 14"></polyline>',
        "check_circle": '<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"></path><polyline points="22 4 12 14.01 9 11.01"></polyline>',
        "calendar": '<rect x="3" y="4" width="18" height="18" rx="2" ry="2"></rect><line x1="16" y1="2" x2="16" y2="6"></line><line x1="8" y1="2" x2="8" y2="6"></line><line x1="3" y1="10" x2="21" y2="10"></line>',
        "grid": '<rect x="3" y="3" width="7" height="7"></rect><rect x="14" y="3" width="7" height="7"></rect><rect x="14" y="14" width="7" height="7"></rect><rect x="3" y="14" width="7" height="7"></rect>',
        "bell": '<path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"></path><path d="M13.73 21a2 2 0 0 1-3.46 0"></path>',
        "box": '<path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"></path><polyline points="3.27 6.96 12 12.01 20.73 6.96"></polyline><line x1="12" y1="22.08" x2="12" y2="12"></line>',
        "trash": '<polyline points="3 6 5 6 21 6"></polyline><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"></path><path d="M10 11v6"></path><path d="M14 11v6"></path>',
    }
    p = paths.get(name, paths["clipboard"])
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.2" '
        f'stroke-linecap="round" stroke-linejoin="round" style="vertical-align:middle; margin-right:7px; flex-shrink:0;">{p}</svg>'
    )


def title_with_icon(texto, icon_name, size=18, color="#38bdf8", level="h3"):
    return (
        f'<{level} style="display:flex; align-items:center; gap:2px; margin:0 0 8px 0; '
        f'font-weight:900; color:#f8fafc; letter-spacing:0.4px;">'
        f'{svg_icon(icon_name, size=size, color=color)}<span>{texto}</span></{level}>'
    )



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

    pagos_ruta_init = set(op.get("pagos_ruta_tickets", []))
    abonos_ruta_init = dict(op.get("abonos_ruta_tickets", {}))
    montos_manuales_init = dict(op.get("montos_manuales_tickets", {}))
    rows_pagos_sb = cargar_pagos_supabase()
    if rows_pagos_sb:
        for rp in rows_pagos_sb:
            tid_rp = str(rp.get("ticket_id", "")).strip()
            if not tid_rp:
                continue
            if rp.get("pagado"):
                pagos_ruta_init.add(tid_rp)
            else:
                pagos_ruta_init.discard(tid_rp)
            ab_val = float(rp.get("abonado") or 0.0)
            if ab_val > 0:
                abonos_ruta_init[tid_rp] = ab_val
            mt_val = float(rp.get("monto_total") or 0.0)
            if mt_val > 0 and tid_rp not in montos_manuales_init:
                montos_manuales_init[tid_rp] = mt_val

    estado_init = {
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
        "pagos_ruta_tickets": pagos_ruta_init,
        "abonos_ruta_tickets": abonos_ruta_init,
        "montos_manuales_tickets": montos_manuales_init,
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
        "clientes_base": clientes_persistentes,
        "pin_admin_pagos": str(
            config_guardada.get("pin_admin_pagos", "7031")
        ).strip()
        or "7031",
        "pin_acceso_qr": str(
            config_guardada.get("pin_acceso_qr", "0410")
        ).strip()
        or "0410",
        "impresora_bt_nombre": str(
            config_guardada.get("impresora_bt_nombre", "")
        ).strip(),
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
    sincronizar_adeudos_desde_supabase(estado_init)
    return estado_init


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
if vista_url == "PEDIDOS":
    vista_url = "TICKETS"
if vista_url in VISTAS_VALIDAS:
    st.session_state.vista_local = vista_url
elif "vista_local" not in st.session_state:
    st.session_state.vista_local = "TABLERO"

subtab_url = str(st.query_params.get("subtab", "")).upper()
if subtab_url == "PEDIDOS":
    subtab_url = "GESTION"
if subtab_url in SUBTABS_TICKETS_VALIDAS:
    st.session_state.subtab_tickets_local = subtab_url
elif "subtab_tickets_local" not in st.session_state:
    st.session_state.subtab_tickets_local = "GESTION"

if "pagos_admin_desbloqueado" not in st.session_state:
    st.session_state.pagos_admin_desbloqueado = False

if "scanner_modal_config" not in st.session_state:
    st.session_state.scanner_modal_config = None

if "scanner_dialog_open" not in st.session_state:
    st.session_state.scanner_dialog_open = False

if "pedido_enfocado_escaner" not in st.session_state:
    st.session_state.pedido_enfocado_escaner = None

if "abrir_popup_pedido_escaner" not in st.session_state:
    st.session_state.abrir_popup_pedido_escaner = False

if "popup_pedido_escaner_data" not in st.session_state:
    st.session_state.popup_pedido_escaner_data = None

if "cliente_editando_codigo" not in st.session_state:
    st.session_state.cliente_editando_codigo = None

if "print_modal_abierto" not in st.session_state:
    st.session_state.print_modal_abierto = False

if "ultima_version_vista" not in st.session_state:
    st.session_state.ultima_version_vista = estado_global["version_sync"]


def abrir_modal_escaner(mode, ticket_id="", titulo=""):
    st.session_state.scanner_modal_config = {
        "mode": mode,
        "ticket_id": ticket_id,
        "titulo": titulo,
    }
    st.session_state.scanner_dialog_open = True


def cerrar_modal_escaner():
    st.session_state.scanner_modal_config = None
    st.session_state.scanner_dialog_open = False


def cambiar_vista_principal(nueva_vista):
    if nueva_vista in VISTAS_VALIDAS:
        cerrar_modal_escaner()
        st.session_state.print_modal_abierto = False
        st.session_state.vista_local = nueva_vista
        st.query_params["vista"] = nueva_vista
        if nueva_vista == "TICKETS":
            st.query_params["subtab"] = st.session_state.get(
                "subtab_tickets_local", "GESTION"
            )


def cambiar_subtab_tickets(nueva_subtab):
    if nueva_subtab in SUBTABS_TICKETS_VALIDAS:
        cerrar_modal_escaner()
        st.session_state.print_modal_abierto = False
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
                    fabDot.style.backgroundColor = '#15803d';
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
                                btn.style.setProperty('background-color', '#15803d', 'important');
                                btn.style.setProperty('background', '#15803d', 'important');
                                btn.style.setProperty('opacity', '0.92', 'important');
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
            document.getElementById('cam-status').style.color = '#4ade80';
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
                url.searchParams.delete('kds_scan_close');
                url.searchParams.set('kds_scan_event', payload);
                parentWin.location.replace(url.toString());
            }}, 180);
        }}

        function cerrarEscaner() {{
            detenerCamara();
            const parentWin = window.parent;
            const url = new URL(parentWin.location.href);
            url.searchParams.delete('kds_scan_event');
            url.searchParams.set('kds_scan_close', '1');
            parentWin.location.replace(url.toString());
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

        window.addEventListener('beforeunload', detenerCamara);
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
            background: #15803d !important;
            background-color: #15803d !important;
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
        for qp_k in ("kds_scan_event", "kds_scan_close"):
            if qp_k in st.query_params:
                try:
                    del st.query_params[qp_k]
                except Exception:
                    pass
        cerrar_modal_escaner()
        ficha_vinculada = (
            st.session_state.get("pedido_vinculado_ruta")
            or st.session_state.get("popup_pedido_escaner_data")
            or st.session_state.get("pedido_enfocado_escaner")
        )
        if ficha_vinculada:
            st.session_state["pedido_vinculado_ruta"] = ficha_vinculada
            st.session_state["pedido_enfocado_escaner"] = ficha_vinculada
            st.session_state["popup_pedido_escaner_data"] = ficha_vinculada
            st.session_state["abrir_detalle_tras_escaner"] = True
            st.session_state["abrir_popup_pedido_escaner"] = False
            st.session_state.vista_local = "TICKETS"
            st.session_state.subtab_tickets_local = "RUTA"
            st.query_params["vista"] = "TICKETS"
            st.query_params["subtab"] = "RUTA"
        st.rerun()



@st.dialog("ETIQUETA 40×30 MM", width="medium")
def mostrar_popup_etiqueta_bluetooth(
    ticket_id,
    cliente,
    codigo_cli,
    folio,
    dia,
    modalidad,
    num_paquetes,
    nota_cliente,
    hora_ticket,
    line_items,
):
    codigo_barras_val = str(codigo_cli or "").strip().upper()
    if not codigo_barras_val:
        cli_b_tmp = buscar_cliente_en_base(nombre=cliente)
        codigo_barras_val = str(cli_b_tmp.get("codigo", "") if cli_b_tmp else "").strip().upper()
    if not codigo_barras_val:
        codigo_barras_val = str(folio or ticket_id).strip().upper()

    cliente_upper = str(cliente or "").strip().upper()
    if not cliente_upper:
        cliente_upper = str(codigo_barras_val or "CLIENTE").strip().upper()

    lineas_cli = [ln.strip() for ln in re.split(r"[\n,]+|\s+-\s+", cliente_upper) if ln.strip()]
    if len(lineas_cli) >= 2:
        cliente_sub = lineas_cli[0]
        cliente_dest = " ".join(lineas_cli[1:])
    else:
        cliente_sub = cliente_upper
        cliente_dest = ""

    logo_src = LOGO_ETIQUETA_B64

    # URL base de la app (se puede definir en secrets como APP_BASE_URL; si no, usa la URL actual del navegador)
    app_base_url = str(st.secrets.get("APP_BASE_URL", "")).strip().rstrip("/")

    payload_js = json.dumps(
        {
            "cliente_sub": cliente_sub,
            "cliente_dest": cliente_dest,
            "cliente_full": cliente_upper,
            "codigo": codigo_barras_val,
            "logo": logo_src,
            "app_base_url": app_base_url,
        },
        ensure_ascii=False,
    )

    html_bt = f"""
    <!DOCTYPE html>
    <html>
    <head>
    <meta charset="utf-8">
    <script src="https://cdnjs.cloudflare.com/ajax/libs/qrcodejs/1.0.0/qrcode.min.js"></script>
    <style>
        * {{ box-sizing: border-box; font-family: Arial, Helvetica, sans-serif; }}
        html, body {{
            margin: 0;
            padding: 6px;
            background: #ffffff;
            color: #000000;
            text-align: center;
        }}
        .preview-box {{
            display: inline-block;
            border: 1.5px solid #000000;
            border-radius: 4px;
            background: #ffffff;
            padding: 0;
            margin-bottom: 10px;
            line-height: 0;
            overflow: hidden;
        }}
        #preview-img {{
            width: 320px;
            height: 240px;
            display: block;
            background: #ffffff;
            image-rendering: -webkit-optimize-contrast;
            image-rendering: crisp-edges;
            image-rendering: pixelated;
        }}
        .btn-sys {{
            width: 100%;
            padding: 12px;
            border-radius: 10px;
            border: none;
            background: #0077ed;
            color: #ffffff;
            font-weight: 900;
            font-size: 13px;
            cursor: pointer;
            letter-spacing: 0.4px;
            text-transform: uppercase;
        }}
        .hint {{
            margin-top: 6px;
            font-size: 11px;
            color: #475569;
            font-weight: 700;
        }}
        #qr-hidden {{
            position: fixed;
            left: -9999px;
            top: -9999px;
            width: 600px;
            height: 600px;
            visibility: hidden;
        }}
        @media print {{
            @page {{
                size: 40mm 30mm;
                margin: 0mm !important;
            }}
            html, body {{
                margin: 0 !important;
                padding: 0 !important;
                width: 40mm !important;
                height: 30mm !important;
                overflow: hidden !important;
            }}
            .preview-box {{
                border: none !important;
                margin: 0 !important;
                padding: 0 !important;
                width: 40mm !important;
                height: 30mm !important;
                display: block !important;
            }}
            #preview-img {{
                width: 40mm !important;
                height: 30mm !important;
                display: block !important;
                object-fit: contain !important;
            }}
            .btn-sys, .hint, #qr-hidden {{ display: none !important; }}
        }}
    </style>
    </head>
    <body>
        <div id="qr-hidden"></div>
        <div class="preview-box">
            <img id="preview-img" alt="Vista previa de etiqueta" />
        </div>
        <button type="button" class="btn-sys" onclick="imprimirEtiqueta()">Imprimir etiqueta QR (40×30 mm)</button>
        <div class="hint" id="estado-render">Generando etiqueta QR en alta calidad...</div>

        <script>
        const DATA = {payload_js};
        let etiquetaLista = false;
        let dataUrlFinal = "";

        function obtenerUrlQrCliente() {{
            let base = String(DATA.app_base_url || "").trim();
            if (!base) {{
                try {{
                    const parentUrl = new URL(window.parent.location.href);
                    base = parentUrl.origin + parentUrl.pathname;
                }} catch (e) {{
                    base = window.location.origin + window.location.pathname;
                }}
            }}
            const u = new URL(base);
            u.searchParams.set("ver", String(DATA.codigo || "").trim().toUpperCase());
            return u.toString();
        }}

        function fitFontSize(ctx, text, maxWidth, startSize, minSize, weight) {{
            let fs = startSize;
            while (fs > minSize) {{
                ctx.font = `${{weight}} ${{fs}}px Arial, Helvetica, sans-serif`;
                if (ctx.measureText(text).width <= maxWidth) break;
                fs -= 4;
            }}
            return fs;
        }}

        function dibujarEtiquetaCanvas(logoImg, qrSource) {{
            // 40×30 mm a ~1200 DPI (1890×1417 px)
            const W = 1890;
            const H = 1417;
            const OFFSET_X_PX = Math.round((W / 40) * 1.5);
            const canvas = document.createElement("canvas");
            canvas.width = W;
            canvas.height = H;
            const ctx = canvas.getContext("2d");
            ctx.imageSmoothingEnabled = false;

            ctx.fillStyle = "#FFFFFF";
            ctx.fillRect(0, 0, W, H);

            ctx.save();
            ctx.translate(OFFSET_X_PX, 0);

            // 1. LOGO arriba (más compacto)
            const logoMaxW = W - 120;
            const logoMaxH = 180;
            if (logoImg && logoImg.complete && logoImg.naturalWidth > 0) {{
                const ratio = Math.min(logoMaxW / logoImg.naturalWidth, logoMaxH / logoImg.naturalHeight);
                const dw = Math.round(logoImg.naturalWidth * ratio);
                const dh = Math.round(logoImg.naturalHeight * ratio);
                const dx = Math.round((W - dw) / 2);
                const dy = 8;

                const lCanvas = document.createElement("canvas");
                lCanvas.width = dw;
                lCanvas.height = dh;
                const lCtx = lCanvas.getContext("2d");
                lCtx.fillStyle = "#FFFFFF";
                lCtx.fillRect(0, 0, dw, dh);
                lCtx.drawImage(logoImg, 0, 0, dw, dh);

                try {{
                    const imgData = lCtx.getImageData(0, 0, dw, dh);
                    const d = imgData.data;
                    for (let i = 0; i < d.length; i += 4) {{
                        const lum = 0.299 * d[i] + 0.587 * d[i + 1] + 0.114 * d[i + 2];
                        const bw = lum < 190 ? 0 : 255;
                        d[i] = bw; d[i + 1] = bw; d[i + 2] = bw; d[i + 3] = 255;
                    }}
                    lCtx.putImageData(imgData, 0, 0);
                    ctx.drawImage(lCanvas, dx, dy);
                }} catch (e) {{
                    ctx.drawImage(logoImg, dx, dy, dw, dh);
                }}
            }} else {{
                ctx.fillStyle = "#000000";
                ctx.textAlign = "center";
                ctx.textBaseline = "middle";
                ctx.font = "900 100px Arial, Helvetica, sans-serif";
                ctx.fillText("FRIMEX", W / 2, 98);
            }}

            // 2. NOMBRE DEL CLIENTE (menos espacio vertical)
            ctx.fillStyle = "#000000";
            ctx.textAlign = "center";
            ctx.textBaseline = "middle";
            const maxTextW = W - 80;
            const fullText = String(DATA.cliente_full || "").trim();

            if (DATA.cliente_dest) {{
                const fsSub = fitFontSize(ctx, DATA.cliente_sub, maxTextW, 110, 58, "800");
                ctx.font = `800 ${{fsSub}}px Arial, Helvetica, sans-serif`;
                ctx.fillText(DATA.cliente_sub, W / 2, 245);

                const fsDest = fitFontSize(ctx, DATA.cliente_dest, maxTextW, 130, 64, "900");
                ctx.font = `900 ${{fsDest}}px Arial, Helvetica, sans-serif`;
                ctx.fillText(DATA.cliente_dest, W / 2, 345);
            }} else {{
                const words = fullText.split(/\s+/).filter(Boolean);
                if (fullText.length > 15) {{
                    let line1 = "";
                    let line2 = "";
                    if (words.length >= 2) {{
                        const mid = Math.ceil(words.length / 2);
                        line1 = words.slice(0, mid).join(" ");
                        line2 = words.slice(mid).join(" ");
                    }} else {{
                        const midChar = Math.ceil(fullText.length / 2);
                        line1 = fullText.slice(0, midChar);
                        line2 = fullText.slice(midChar);
                    }}
                    const fs1 = fitFontSize(ctx, line1, maxTextW, 120, 60, "900");
                    ctx.font = `900 ${{fs1}}px Arial, Helvetica, sans-serif`;
                    ctx.fillText(line1, W / 2, 245);
                    const fs2 = fitFontSize(ctx, line2, maxTextW, 120, 60, "900");
                    ctx.font = `900 ${{fs2}}px Arial, Helvetica, sans-serif`;
                    ctx.fillText(line2, W / 2, 345);
                }} else {{
                    const fsSingle = fitFontSize(ctx, fullText, maxTextW, 150, 74, "900");
                    ctx.font = `900 ${{fsSingle}}px Arial, Helvetica, sans-serif`;
                    ctx.fillText(fullText, W / 2, 295);
                }}
            }}

            // 3. CÓDIGO QR (más compacto) + CÓDIGO DEL CLIENTE CON MARGEN SEGURO
            const qrSize = 620;
            const qrX = Math.round((W - qrSize) / 2);
            const qrY = 400;

            if (qrSource) {{
                ctx.fillStyle = "#FFFFFF";
                ctx.fillRect(qrX - 14, qrY - 14, qrSize + 28, qrSize + 28);
                ctx.drawImage(qrSource, qrX, qrY, qrSize, qrSize);
            }}

            // Código del cliente debajo del QR (subido de 1310 a 1135)
            ctx.fillStyle = "#000000";
            ctx.textAlign = "center";
            ctx.textBaseline = "middle";
            ctx.font = "900 100px monospace";
            ctx.fillText(String(DATA.codigo || ""), W / 2, 1135);

            ctx.restore();

            dataUrlFinal = canvas.toDataURL("image/png");
            const preview = document.getElementById("preview-img");
            if (preview) {{
                preview.src = dataUrlFinal;
            }}
            const st = document.getElementById("estado-render");
            if (st) st.innerText = "40×30 mm · QR único del cliente listo (~1200 DPI)";
            etiquetaLista = true;
        }}

        function generarQrYRenderizar(logoImg) {{
            const qrUrl = obtenerUrlQrCliente();
            const hiddenDiv = document.getElementById("qr-hidden");
            hiddenDiv.innerHTML = "";

            if (typeof QRCode !== "undefined") {{
                try {{
                    new QRCode(hiddenDiv, {{
                        text: qrUrl,
                        width: 620,
                        height: 620,
                        colorDark: "#000000",
                        colorLight: "#FFFFFF",
                        correctLevel: QRCode.CorrectLevel.M
                    }});
                    setTimeout(() => {{
                        const qrCanvas = hiddenDiv.querySelector("canvas");
                        const qrImg = hiddenDiv.querySelector("img");
                        dibujarEtiquetaCanvas(logoImg, qrCanvas || qrImg);
                    }}, 80);
                    return;
                }} catch (e) {{}}
            }}
            dibujarEtiquetaCanvas(logoImg, null);
        }}

        function iniciarRender(reintentos) {{
            if (typeof QRCode === "undefined" && reintentos > 0) {{
                setTimeout(() => iniciarRender(reintentos - 1), 150);
                return;
            }}
            if (DATA.logo) {{
                const img = new Image();
                img.crossOrigin = "anonymous";
                img.onload = () => generarQrYRenderizar(img);
                img.onerror = () => generarQrYRenderizar(null);
                img.src = DATA.logo;
            }} else {{
                generarQrYRenderizar(null);
            }}
        }}

        function imprimirEtiqueta() {{
            if (!etiquetaLista || !dataUrlFinal) {{
                iniciarRender(1);
                setTimeout(imprimirEtiqueta, 250);
                return;
            }}
            const win = window.open("", "_blank");
            if (!win) {{
                window.print();
                return;
            }}
            win.document.write(`
                <!DOCTYPE html>
                <html>
                <head>
                    <meta charset="utf-8">
                    <style>
                        @page {{ size: 40mm 30mm; margin: 0; }}
                        html, body {{ margin: 0; padding: 0; width: 40mm; height: 30mm; overflow: hidden; }}
                        img {{ width: 40mm; height: 30mm; display: block; object-fit: contain; }}
                    </style>
                </head>
                <body>
                    <img src="${{dataUrlFinal}}" onload="setTimeout(()=>{{window.print(); window.close();}}, 150);" />
                </body>
                </html>
            `);
            win.document.close();
        }}

        iniciarRender(15);
        </script>
    </body>
    </html>
    """
    components.html(html_bt, height=340, scrolling=False)
    if st.button("CERRAR ETIQUETA", key=f"btn_close_prn_{ticket_id}", use_container_width=True):
        st.session_state.print_modal_abierto = False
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


# 2C. CLIENTES FRECUENTES (SUPABASE + RESPALDO LOCAL) Y ESCÁNER
def buscar_cliente_en_base(codigo=None, nombre=None):
    clientes = estado_global.get("clientes_base", [])
    cod_clean = str(codigo or "").strip().upper()
    nom_clean = str(nombre or "").strip().upper()
    if cod_clean:
        for c in clientes:
            if not isinstance(c, dict):
                continue
            if str(c.get("codigo", "")).strip().upper() == cod_clean:
                return c
    if nom_clean:
        for c in clientes:
            if not isinstance(c, dict):
                continue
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

    clientes = [
        dict(c)
        for c in estado_global.get("clientes_base", [])
        if isinstance(c, dict)
    ]

    for c in clientes:
        c_cod = str(c.get("codigo", "")).strip().upper()
        c_nom = str(c.get("nombre", "")).strip().upper()
        if c_cod == cod_u and c_cod != cod_prev_u and c_nom != nom_u:
            if not permitir_reasignar_codigo:
                return (
                    False,
                    f"El código {cod_u} ya es exclusivo de {c_nom}.",
                )

    clientes_filtrados = [
        c
        for c in clientes
        if not (
            (cod_prev_u and str(c.get("codigo", "")).strip().upper() == cod_prev_u)
            or str(c.get("codigo", "")).strip().upper() == cod_u
        )
    ]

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

    # Sincronizar con Supabase
    upsert_cliente_supabase(
        cod_u, nom_u, dia_ok, mod_ok, codigo_anterior=cod_prev_u or None
    )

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
    return True, f"Cliente {nom_u} ({cod_u}) guardado y sincronizado."


def eliminar_cliente_de_base(codigo):
    cod_u = str(codigo or "").strip().upper()
    eliminar_cliente_supabase(cod_u)
    clientes = [
        c
        for c in estado_global.get("clientes_base", [])
        if isinstance(c, dict)
        and str(c.get("codigo", "")).strip().upper() != cod_u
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
    sel_val = st.session_state.get("sel_cli_manual_form", "MANUAL / NUEVO")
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
                dict(t)
                for t in estado_global.get("tickets_archivados_pagos", [])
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
    st.toast(f"Tablero limpio (Pagos blindados) · Desde {hora_mx_str}")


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
        cant_prev_acum = estado_global["cantidades_al_completar"].get(producto, 0)
        estado_global["completados"].add(producto)
        estado_global["cantidades_al_completar"][producto] = cant_prev_acum + cant_sumar
    estado_global["descartar_celebracion"] = False
    disparar_sync()


def alternar_fijar_ticket(ticket_id):
    if ticket_id in estado_global["tickets_fijados"]:
        estado_global["tickets_fijados"].discard(ticket_id)
        st.toast("Pedido desfijado")
    else:
        estado_global["tickets_fijados"].add(ticket_id)
        st.toast("Pedido fijado arriba")
    disparar_sync()


def ciclar_paquetes_ticket(ticket_id):
    actual = int(estado_global["paquetes_tickets"].get(ticket_id, 1))
    siguiente = 1 if actual >= 6 else actual + 1
    estado_global["paquetes_tickets"][ticket_id] = siguiente
    if (
        int(estado_global["paquetes_cargados_tickets"].get(ticket_id, 0))
        > siguiente
    ):
        estado_global["paquetes_cargados_tickets"][ticket_id] = siguiente
    if (
        int(estado_global["paquetes_entregados_tickets"].get(ticket_id, 0))
        > siguiente
    ):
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
    nom_actual = estado_global["titulos_personalizados_tickets"].get(
        tid_target, ""
    )
    if not nom_actual:
        if cli_base and cli_base.get("nombre"):
            nom_actual = cli_base["nombre"]
        elif str(cust_api or "").strip():
            nom_actual = str(cust_api).strip().upper()
        else:
            nom_actual = f"PEDIDO #{rec_target.get('receipt_number', 'S/N')}"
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
                    estado_global["titulos_personalizados_tickets"].get(
                        tid_cur, ""
                    )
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
            estado_global["titulos_personalizados_tickets"][tid_target] = (
                cli_base["nombre"]
            )
        asegurar_ticket_en_ruta(tid_target, rec_target, cli_base=cli_base)

        nom_actual_t = estado_global["titulos_personalizados_tickets"].get(
            tid_target, ""
        )

        cliente_lbl = (
            nom_actual_t or f"PEDIDO #{rec_target.get('receipt_number', 'S/N')}"
        )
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
        st.session_state["pedido_vinculado_ruta"] = ficha_enfocada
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
                tid_target,
                f"PEDIDO #{rec_target.get('receipt_number', 'S/N')}",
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
        "cargados": int(estado_global["paquetes_cargados_tickets"].get(tid, 0)),
        "entregados": int(
            estado_global["paquetes_entregados_tickets"].get(tid, 0)
        ),
        "total_paq": total_paq,
    }
    st.session_state["pedido_vinculado_ruta"] = ficha_enfocada
    return (
        "ok",
        f"Pedido ubicado en #1: {cliente_lbl} [{cod}]",
        ficha_enfocada,
    )


def alternar_pago_ruta(ticket_id):
    if ticket_id in estado_global["pagos_ruta_tickets"]:
        estado_global["pagos_ruta_tickets"].discard(ticket_id)
        esta_pagado = False
        st.toast("Marcado como PAGO PENDIENTE")
    else:
        estado_global["pagos_ruta_tickets"].add(ticket_id)
        esta_pagado = True
        st.toast("Pedido marcado como PAGADO")
    upsert_pago_supabase(
        ticket_id=ticket_id,
        cliente=estado_global["titulos_personalizados_tickets"].get(ticket_id, ""),
        codigo_cliente=estado_global["codigos_clientes_tickets"].get(ticket_id, ""),
        dia_entrega=estado_global["dias_entrega_tickets"].get(ticket_id, ""),
        monto_total=float(estado_global["montos_manuales_tickets"].get(ticket_id, 0.0) or 0.0),
        abonado=float(estado_global["abonos_ruta_tickets"].get(ticket_id, 0.0) or 0.0),
        pagado=esta_pagado,
    )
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

    esta_pagado = False
    if monto_total_pedido > 0 and nuevo_abono_acumulado >= monto_total_pedido:
        estado_global["pagos_ruta_tickets"].add(ticket_id)
        esta_pagado = True
        st.toast("¡Liquidado! Pedido marcado como PAGADO")
    else:
        estado_global["pagos_ruta_tickets"].discard(ticket_id)
        if monto_total_pedido > 0:
            restante = max(0.0, monto_total_pedido - nuevo_abono_acumulado)
            st.toast(f"Abono registrado · Quedan ${restante:,.2f} pendientes")
        else:
            st.toast(
                f"Abono acumulado de ${nuevo_abono_acumulado:,.2f} registrado"
            )
    upsert_pago_supabase(
        ticket_id=ticket_id,
        cliente=estado_global["titulos_personalizados_tickets"].get(ticket_id, ""),
        codigo_cliente=estado_global["codigos_clientes_tickets"].get(ticket_id, ""),
        dia_entrega=estado_global["dias_entrega_tickets"].get(ticket_id, ""),
        monto_total=float(monto_total_pedido or 0.0),
        abonado=float(nuevo_abono_acumulado),
        pagado=esta_pagado,
    )
    disparar_sync()


def limpiar_abonos_ticket(ticket_id):
    estado_global["abonos_ruta_tickets"].pop(ticket_id, None)
    estado_global["pagos_ruta_tickets"].discard(ticket_id)
    upsert_pago_supabase(
        ticket_id=ticket_id,
        cliente=estado_global["titulos_personalizados_tickets"].get(ticket_id, ""),
        codigo_cliente=estado_global["codigos_clientes_tickets"].get(ticket_id, ""),
        dia_entrega=estado_global["dias_entrega_tickets"].get(ticket_id, ""),
        monto_total=float(estado_global["montos_manuales_tickets"].get(ticket_id, 0.0) or 0.0),
        abonado=0.0,
        pagado=False,
    )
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


# 3. ESTILOS CSS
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

    div[data-testid="stHorizontalBlock"] { gap: 0.35rem !important; }
    div[data-testid="column"] div[data-testid="stHorizontalBlock"] { gap: 0.25rem !important; align-items: center !important; }

    div[data-testid="stSelectbox"] { margin: 0 !important; padding: 0 !important; }
    div[data-baseweb="select"] > div {
        background-color: #121827 !important; color: #ffffff !important; border: none !important;
        border-radius: 10px !important; min-height: 38px !important; height: 38px !important;
        padding-left: 10px !important; padding-right: 6px !important; box-shadow: none !important;
        display: flex !important; align-items: center !important;
    }
    div[data-baseweb="select"] > div > div:first-child { padding: 0 !important; overflow: hidden !important; }
    div[data-baseweb="select"] span, div[data-baseweb="select"] div[value] {
        color: #ffffff !important; font-size: 12px !important; font-weight: 800 !important;
        letter-spacing: 0.2px !important; white-space: nowrap !important; overflow: hidden !important; text-overflow: ellipsis !important;
    }
    div[data-baseweb="select"] svg {
        color: #38bdf8 !important; fill: #38bdf8 !important; width: 15px !important; height: 15px !important; margin-left: 2px !important; flex-shrink: 0 !important;
    }
    div[data-baseweb="popover"], div[data-baseweb="menu"] { background-color: #121827 !important; color: #ffffff !important; }
    li[role="option"] { background-color: #121827 !important; color: #ffffff !important; font-size: 12px !important; font-weight: 700 !important; }
    li[role="option"]:hover { background-color: #1e293b !important; color: #60a5fa !important; }

    .banner-notas-container {
        background: #121827 !important; border: none !important; border-radius: 12px; padding: 8px 12px;
        box-shadow: none !important; display: flex; align-items: center; width: 100% !important;
        box-sizing: border-box; gap: 10px; min-height: 42px; margin-bottom: 6px;
    }
    .banner-notas-tag {
        background: #0077ed !important; color: #ffffff !important; font-weight: 900; font-size: 10px !important;
        letter-spacing: 1px; padding: 4px 10px; border-radius: 8px; text-transform: uppercase; white-space: nowrap; flex-shrink: 0; border: none !important;
    }
    .banner-nota-texto {
        color: #ffffff; font-size: 15.5px !important; font-weight: 900 !important; line-height: 1.2;
        letter-spacing: 0.5px; text-transform: uppercase !important; flex: 1 !important; word-break: break-word;
    }

    .full-screen-celebracion {
        background: #18181b; border: none !important; border-radius: 18px; box-shadow: none !important;
        padding: 22px 14px 16px 14px; text-align: center; margin: 6px 0 10px 0;
        display: flex; flex-direction: column; align-items: center; justify-content: center;
    }
    .celebracion-tickets-melissa {
        background: #0f2922; border: none !important; border-radius: 18px; box-shadow: none !important;
        padding: 26px 18px 22px 18px; text-align: center; margin: 8px 0 14px 0;
        display: flex; flex-direction: column; align-items: center; justify-content: center;
    }

    .header-logo-container {
        display: flex; justify-content: space-between; align-items: center;
        margin-bottom: 4px; width: 100%; padding: 0 2px; flex-wrap: nowrap; gap: 6px;
    }
    .header-left-group { display: flex; align-items: center; gap: 10px; flex-wrap: nowrap; }
    .header-logo-img { height: 38px !important; width: auto; object-fit: contain; display: block !important; }
    .header-title {
        color: #ffffff !important; font-weight: 900 !important; font-size: 18px !important; line-height: 1.1;
        letter-spacing: 0.6px; margin: 0; padding: 0; white-space: nowrap; text-transform: uppercase;
    }
    .sub-brand-line { display: flex; align-items: center; gap: 6px; font-size: 9px; color: #9ca3af; font-weight: 800; letter-spacing: 0.6px; flex-wrap: wrap; }
    .sync-text-inline { color: #38bdf8; font-weight: 800; }
    .candado-badge-inline {
        display: inline-flex; align-items: center; gap: 3px; background: #292111; border: none !important;
        color: #fbbf24; padding: 1px 5px; border-radius: 5px; font-size: 8px; font-weight: 800;
    }
    .header-clock-large {
        background: #121827; border: none !important; border-radius: 12px; padding: 6px 14px;
        color: #ffffff !important; font-family: 'JetBrains Mono', monospace !important; font-size: 13.5px !important;
        font-weight: 900 !important; letter-spacing: 0.8px; display: flex; align-items: center; gap: 6px;
        box-shadow: none !important; white-space: nowrap;
    }

    @keyframes pulseBlueSolid {
        0% { background-color: #0077ed; }
        50% { background-color: #0284c7; }
        100% { background-color: #0077ed; }
    }
    .anim-azul-nuevo { animation: pulseBlueSolid 1.2s infinite ease-in-out !important; }

    .metrics-row {
        display: flex; justify-content: space-around; align-items: center;
        background: #121827; border-radius: 12px; padding: 7px 10px 9px 10px;
        margin-bottom: 6px; border: none !important; position: relative; overflow: hidden; box-shadow: none !important;
    }
    .progress-bar-bg { position: absolute; bottom: 0; left: 0; right: 0; height: 3px; background: #1f2937; }
    .progress-bar-fill { height: 100%; background: linear-gradient(90deg, #ea580c 0%, #f97316 50%, #fb923c 100%); box-shadow: none !important; transition: width 0.5s ease-in-out; border-radius: 0 2px 2px 0; }
    .metric-inline { display: flex; align-items: center; gap: 5px; font-size: 10.5px !important; font-weight: 800 !important; color: #9ca3af; letter-spacing: 0.3px; text-transform: uppercase; }
    .metric-inline .val { font-family: 'JetBrains Mono', monospace !important; font-size: 14px !important; font-weight: 900 !important; color: #f87171; }
    .pct-avance { font-size: 10px !important; font-weight: 900 !important; color: #22c55e !important; letter-spacing: 0.5px; text-transform: uppercase; }

    .footer-piezas-bar {
        position: fixed; bottom: 0; left: 0; right: 0; background: #121827; border-top: none !important;
        padding: 8px 14px; display: flex; justify-content: center; align-items: center; text-align: center;
        font-size: 11.5px !important; font-weight: 900 !important; color: #e2e8f0 !important; letter-spacing: 0.5px; z-index: 999;
    }
    .footer-piezas-bar .num-tag { font-family: 'JetBrains Mono', monospace !important; color: #22c55e !important; font-size: 13.5px !important; margin-left: 6px; }

    .card-master-container {
        border-radius: 12px; padding: 10px 12px; margin-bottom: 4px; box-shadow: none !important;
        display: flex; flex-direction: column; justify-content: space-between; min-height: 64px; border: none !important;
    }
    .card-content-top { display: flex; align-items: center; justify-content: space-between; width: 100%; gap: 6px; }
    .card-master-pendiente { background: #dc2626 !important; border: none !important; color: #ffffff !important; }
    .card-master-asignado { background: #ea580c !important; border: none !important; color: #ffffff !important; }
    .card-master-urgente { background: #b91c1c !important; border: 3px solid #facc15 !important; color: #ffffff !important; box-sizing: border-box !important; }
    .card-master-nuevo-azul { background: #0077ed !important; border: none !important; color: #ffffff !important; }
    .card-master-completado { background: #15803d !important; border: none !important; color: #ffffff !important; opacity: 0.92; }
    .card-master-completado .card-master-title, .card-master-completado .card-master-num {
        text-decoration: line-through !important; text-decoration-thickness: 2px !important; text-decoration-color: rgba(255, 255, 255, 0.9) !important;
    }
    .card-master-title {
        font-size: 13px !important; font-weight: 900 !important; text-transform: uppercase !important; line-height: 1.15 !important;
        flex: 1; overflow: hidden; text-overflow: ellipsis; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical;
    }
    .card-master-num { font-family: 'JetBrains Mono', monospace !important; font-size: 30px !important; font-weight: 900 !important; line-height: 1 !important; text-align: right; min-width: 42px; }
    .colab-asignado-txt { font-size: 10px !important; font-weight: 900 !important; color: #ffffff !important; margin-top: 3px; letter-spacing: 0.5px; text-transform: uppercase; padding-top: 2px; }

    div.element-container:has(.tablero-estado-btn-anchor) { display: none !important; height: 0 !important; margin: 0 !important; }
    div.element-container:has(.tablero-estado-btn-anchor) + div.element-container button {
        background-color: #1e293b !important; background: #1e293b !important; color: #ffffff !important;
        border-radius: 10px !important; height: 38px !important; min-height: 38px !important;
        font-size: 11px !important; font-weight: 900 !important; letter-spacing: 0.4px !important; border: none !important; box-shadow: none !important;
    }
    div.element-container:has(.tablero-estado-btn-anchor) + div.element-container button p { color: #ffffff !important; font-size: 11px !important; font-weight: 900 !important; }

    div.stFormSubmitButton > button {
        background: #0077ed !important; background-color: #0077ed !important; color: #ffffff !important;
        font-weight: 900 !important; border: none !important; border-radius: 10px !important; box-shadow: none !important;
    }
    div.stFormSubmitButton > button p { color: #ffffff !important; font-weight: 900 !important; }
    div.stFormSubmitButton > button:hover { background: #1d4ed8 !important; }
    button:focus, button:active, button:focus-visible { outline: none !important; box-shadow: none !important; }

    div[data-testid="stButton"] { margin: 0 !important; padding: 0 !important; }
    div[data-testid="stButton"] button {
        background-color: #121827 !important; background: #121827 !important; color: #ffffff !important;
        border: none !important; border-radius: 10px !important; font-weight: 900 !important; font-size: 12px !important;
        letter-spacing: 0.4px !important; text-transform: uppercase !important; box-shadow: none !important;
        height: 36px !important; min-height: 36px !important; padding: 0px 8px !important; width: 100% !important;
        white-space: nowrap !important; display: flex !important; align-items: center !important; justify-content: center !important;
    }
    div[data-testid="stButton"] button p {
        font-size: 12px !important; font-weight: 900 !important; color: #ffffff !important; margin: 0 !important; padding: 0 !important; line-height: 1 !important; white-space: nowrap !important;
    }
    div[data-testid="stButton"] button:hover { background-color: #1e293b !important; color: #ffffff !important; }
    div[data-testid="stButton"] button[kind="primary"] { background: #0077ed !important; background-color: #0077ed !important; color: #ffffff !important; }

    div.element-container:has(.capsula-subtabs-anchor) { display: none !important; height: 0 !important; margin: 0 !important; }
    div[data-testid="stHorizontalBlock"]:has(.capsula-subtabs-anchor) {
        background: #121827 !important; border: none !important; border-radius: 16px !important; padding: 5px !important;
        margin-bottom: 10px !important; box-shadow: none !important; display: flex !important; flex-direction: row !important; flex-wrap: nowrap !important; gap: 6px !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.capsula-subtabs-anchor) > div[data-testid="column"] { width: 33.33% !important; flex: 1 1 33.33% !important; margin-bottom: 0 !important; }
    div[data-testid="stHorizontalBlock"]:has(.capsula-subtabs-anchor) button { border-radius: 12px !important; height: 40px !important; min-height: 40px !important; border: none !important; box-shadow: none !important; }
    div[data-testid="stHorizontalBlock"]:has(.capsula-subtabs-anchor) button[kind="secondary"] { background: transparent !important; color: #94a3b8 !important; }
    div[data-testid="stHorizontalBlock"]:has(.capsula-subtabs-anchor) button[kind="secondary"] p { color: #94a3b8 !important; }

    .pro-section-banner { background: #172554; border: none !important; border-radius: 16px; padding: 14px 16px; margin-bottom: 12px; display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
    .ficha-scan-activa { background: #ea580c; border: none !important; border-radius: 14px; padding: 12px 14px; margin-bottom: 10px; }
    .admin-lock-box { background: #111827; border: none !important; border-radius: 16px; padding: 24px 18px; text-align: center; max-width: 460px; margin: 16px auto; }
    .pro-kpi-card { background: #121827; border: none !important; border-radius: 12px; padding: 10px 12px; text-align: center; }
    .pro-kpi-value { font-family: 'JetBrains Mono', monospace; font-size: 20px; font-weight: 900; color: #f8fafc; line-height: 1.15; }
    .pro-kpi-label { font-size: 10px; font-weight: 800; color: #94a3b8; margin-top: 4px; text-transform: uppercase; letter-spacing: 0.5px; }

    .pro-stop-card { background: #172554 !important; border: none !important; border-radius: 14px; padding: 12px 14px; margin-bottom: 6px; }
    .pro-stop-card.focused { background: #ea580c !important; }
    .pro-stop-card.done { background: #0d1320 !important; opacity: 0.65; }
    .pro-truck-icon-box { width: 38px; height: 38px; border-radius: 11px; background: #1d4ed8; color: #93c5fd; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
    .pro-truck-icon-box.focused { background: #c2410c; color: #ffedd5; }
    .pro-truck-icon-box.done { background: #1e293b; color: #4ade80; }
    .pro-stop-num { display: inline-flex; align-items: center; justify-content: center; min-width: 26px; height: 24px; padding: 0 7px; border-radius: 7px; background: #0077ed; color: #ffffff; font-family: 'JetBrains Mono', monospace; font-size: 12px; font-weight: 900; margin-right: 6px; }
    .pro-stop-num.done { background: #15803d; color: #86efac; }
    .pro-pill-code { background: #581c87; color: #f3e8ff; font-family: 'JetBrains Mono', monospace; font-size: 10.5px; font-weight: 900; padding: 3px 8px; border-radius: 6px; white-space: nowrap; }
    .pro-pill-paq { background: #1d4ed8; color: #dbeafe; font-size: 11px; font-weight: 900; padding: 3px 10px; border-radius: 999px; white-space: nowrap; }
    .pro-pill-paq.done { background: #15803d; color: #bbf7d0; }
    .pro-pill-dia { background: #1e3a8a; color: #bfdbfe; font-size: 10px; font-weight: 800; padding: 3px 8px; border-radius: 6px; white-space: nowrap; }
    .pro-pill-debe { background: #dc2626; color: #ffffff; font-size: 10.5px; font-weight: 900; padding: 3px 9px; border-radius: 6px; letter-spacing: 0.4px; white-space: nowrap; }
    .pro-pill-abono { background: #d97706; color: #ffffff; font-size: 10.5px; font-weight: 900; padding: 3px 9px; border-radius: 6px; letter-spacing: 0.4px; white-space: nowrap; }
    .pro-pill-pagado { background: #15803d; color: #ffffff; font-size: 10.5px; font-weight: 900; padding: 3px 9px; border-radius: 6px; letter-spacing: 0.4px; white-space: nowrap; }

    .pro-debt-card { background: #121827; border: none !important; border-radius: 13px; padding: 12px 14px; margin-bottom: 6px; }
    .pro-debt-card.paid { background: #0d1320; opacity: 0.58; }
    div.element-container:has(.ruta-btn-anchor) { display: none !important; height: 0 !important; margin: 0 !important; }

    div[data-testid="stVerticalBlockBorderWrapper"]:has(.ticket-card-full-anchor) {
        background: #ffffff !important; border-radius: 26px !important; border: none !important;
        border-bottom: 4px solid #1e293b !important; box-shadow: none !important; padding: 14px 14px 16px 14px !important; margin-bottom: 24px !important; overflow: hidden !important;
    }
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.ticket-card-pinned-anchor) { border-top: 4px solid #f59e0b !important; }
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.ticket-card-focused-anchor) { border-top: 4px solid #ea580c !important; }

    .ticket-proto-wrapper { width: 92% !important; max-width: 720px !important; margin: 0 auto 10px auto !important; }
    .ticket-proto-header-blue { background: #0077ed !important; border-radius: 22px 22px 12px 12px !important; padding: 15px 16px 26px 16px; color: #ffffff; position: relative; }
    .ticket-proto-header-recoger { background: #15803d !important; border-radius: 22px 22px 12px 12px !important; padding: 15px 16px 26px 16px; color: #ffffff; position: relative; }
    .ticket-proto-header-completed { background: #15803d !important; border-radius: 22px 22px 12px 12px !important; padding: 15px 16px 26px 16px; color: #ffffff; position: relative; }
    .ticket-capsula-dias-pill {
        background: #f1f5f9; border-radius: 16px; padding: 6px 8px; margin: -18px 0 0 0; width: 100%; box-sizing: border-box;
        position: relative; z-index: 10; display: flex; align-items: center; justify-content: space-between; gap: 5px; flex-wrap: nowrap;
    }
    .dia-chip-base { flex: 1; text-align: center; padding: 5px 4px; border-radius: 10px; font-size: 11px; font-weight: 900; background: #e2e8f0; color: #475569; white-space: nowrap; }
    .dia-chip-activo { flex: 1; text-align: center; padding: 5px 4px; border-radius: 10px; font-size: 11px; font-weight: 900; color: #ffffff; white-space: nowrap; }

    div[data-testid="stVerticalBlockBorderWrapper"]:has(.ticket-card-full-anchor) div[data-testid="stPopover"] { margin-bottom: 6px !important; }
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.ticket-card-full-anchor) div[data-testid="stPopover"] > button {
        background: #f1f5f9 !important; color: #0f172a !important; border: none !important; border-radius: 12px !important;
        min-height: 38px !important; height: 38px !important; font-weight: 900 !important; font-size: 10.5px !important; width: 100% !important;
    }
    div[data-testid="stVerticalBlockBorderWrapper"]:has(.ticket-card-full-anchor) div[data-testid="stPopover"] > button p { color: #0f172a !important; }

    div.element-container:has(.pin-btn-anchor),
    div.element-container:has(.paq-btn-anchor),
    div.element-container:has(.scan-btn-anchor),
    div.element-container:has(.print-btn-anchor) { display: none !important; height: 0 !important; }

    @keyframes slideItemCarrusel { from { opacity: 0.35; transform: translateY(-6px); } to { opacity: 1; transform: translateY(0); } }
    div.element-container:has(.espejo-anchor-hidden) { display: none !important; margin: 0 !important; padding: 0 !important; height: 0 !important; }
    div[data-testid="stHorizontalBlock"]:has(.espejo-anchor-hidden) {
        display: flex !important; flex-direction: row !important; flex-wrap: nowrap !important; align-items: stretch !important;
        margin-bottom: 8px !important; gap: 0.45rem !important; animation: slideItemCarrusel 0.28s ease-out;
    }
    div[data-testid="stHorizontalBlock"]:has(.espejo-anchor-hidden) > div[data-testid="column"]:first-child { width: 73% !important; flex: 1 1 73% !important; margin-bottom: 0 !important; display: flex !important; }
    div[data-testid="stHorizontalBlock"]:has(.espejo-anchor-hidden) > div[data-testid="column"]:last-child { width: 27% !important; flex: 0 0 27% !important; margin-bottom: 0 !important; display: flex !important; }
    div[data-testid="stHorizontalBlock"]:has(.espejo-anchor-hidden) > div[data-testid="column"] > div[data-testid="stVerticalBlock"],
    div[data-testid="stHorizontalBlock"]:has(.espejo-anchor-hidden) div.element-container,
    div[data-testid="stHorizontalBlock"]:has(.espejo-anchor-hidden) div[data-testid="stButton"] { width: 100% !important; height: 100% !important; display: flex !important; }
    div[data-testid="stHorizontalBlock"]:has(.espejo-anchor-hidden) > div[data-testid="column"]:first-child button {
        height: 100% !important; min-height: 64px !important; padding: 13px 15px !important; border-radius: 14px !important; border: none !important; justify-content: flex-start !important; text-align: left !important; white-space: normal !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.espejo-anchor-hidden) > div[data-testid="column"]:first-child button p {
        font-size: 16.5px !important; font-weight: 900 !important; line-height: 1.28 !important; white-space: normal !important; justify-content: flex-start !important; text-align: left !important; width: 100% !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.espejo-anchor-hidden) > div[data-testid="column"]:last-child button {
        height: 100% !important; min-height: 64px !important; padding: 13px 8px !important; border-radius: 14px !important; border: none !important;
    }

    .fab-pendientes-floating {
        position: fixed; bottom: 52px; right: 16px; z-index: 1000; background: #0f172a; color: #ffffff !important;
        text-decoration: none !important; padding: 10px 15px; border-radius: 999px; font-weight: 900; font-size: 11.5px;
        letter-spacing: 0.5px; display: inline-flex; align-items: center; gap: 8px;
    }
    .fab-badge-count { background: #0077ed; color: #ffffff; font-family: 'JetBrains Mono', monospace; font-weight: 900; font-size: 12.5px; padding: 1px 8px; border-radius: 999px; }
    .fab-net-pill { display: inline-flex; align-items: center; gap: 5px; padding-left: 7px; border-left: 1px solid #334155; font-size: 9.5px; font-weight: 900; color: #bbf7d0; }
    .fab-net-dot { width: 8px; height: 8px; border-radius: 50%; background-color: #15803d; display: inline-block; }

    .ranking-card-top { background: #121827; border-radius: 12px; padding: 10px 12px; text-align: center; margin-bottom: 6px; }
    .ranking-medal-badge { display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: 10.5px; font-weight: 900; letter-spacing: 0.5px; margin-bottom: 4px; }

    div.element-container:has(.btn-ajustes-azul-anchor) { display: none !important; height: 0 !important; margin: 0 !important; }
    div.element-container:has(.btn-ajustes-azul-anchor) + div.element-container button {
        background-color: #0077ed !important; background: #0077ed !important; color: #ffffff !important;
        border: none !important; border-radius: 12px !important; height: 42px !important; min-height: 42px !important; font-weight: 900 !important;
    }
    div.element-container:has(.btn-ajustes-azul-anchor) + div.element-container button p { color: #ffffff !important; font-weight: 900 !important; }

    @media (max-width: 768px) {
        .ocultar-en-movil { display: none !important; }
        .block-container { padding-left: 2px !important; padding-right: 2px !important; }
        div[data-testid="column"] { width: 100% !important; flex: 1 1 100% !important; margin-bottom: 2px !important; }
        .header-logo-img { height: 32px !important; display: block !important; }
        .header-title { font-size: 13.5px !important; }
        .card-master-title { font-size: 14px !important; }
        .card-master-num { font-size: 32px !important; }
        .card-master-container { min-height: 60px !important; padding: 8px 10px !important; border-radius: 10px !important; }
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.ticket-card-full-anchor) { padding: 12px 10px 14px 10px !important; border-radius: 22px !important; }
        .ticket-proto-wrapper { width: 96% !important; margin: 0 auto 8px auto !important; }
        .fab-pendientes-floating { bottom: 58px; right: 10px; padding: 9px 12px; font-size: 11px; }
    }
    </style>
""",
    unsafe_allow_html=True,
)


# 4. API DE LOYVERSE
@st.cache_data(ttl=2, show_spinner=False)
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
                f'<span style="background:#c2410c; color:#ffffff; padding:3px 9px; border-radius:8px; font-size:11.5px; font-weight:800;">{q_num}x {nom}{v_str}</span>'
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
        f'<div style="font-size:10px; font-weight:900; color:#fed7aa; letter-spacing:0.6px; text-transform:uppercase;">EN CAMIONETA · PEDIDO #{ficha.get("folio", "S/N")}</div>'
        f'<div style="font-size:18px; font-weight:900; color:#ffffff; margin-top:2px;">{ficha.get("cliente", "")}</div>'
        f'</div>'
        f'<div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">'
        f'<span style="background:#9a3412; color:#ffedd5; font-family:JetBrains Mono, monospace; font-size:10.5px; font-weight:900; padding:3px 8px; border-radius:6px;">COD: {ficha.get("codigo", "")}</span>'
        f'<span style="background:#c2410c; color:#ffedd5; font-size:10px; font-weight:800; padding:3px 8px; border-radius:6px;">{ficha.get("dia", "")}</span>'
        f'<span style="background:#9a3412; color:#ffffff; font-size:11px; font-weight:900; padding:3px 10px; border-radius:999px;">CARGADOS {cargados_f}/{total_paq_f} · ENTREGADOS {entregados_f}/{total_paq_f}</span>'
        f'</div></div>{productos_bloque}</div>',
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
        estado_global["paquetes_tickets"].get(tid_p, ficha.get("total_paq", 1))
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
        f'<div style="margin-top:8px; background:#ffffff; color:#0f172a; padding:6px 12px; border-radius:999px; font-size:12px; font-weight:900; display:inline-block;">NOTA: {nota_cli}</div>'
        if nota_cli
        else ""
    )

    if monto_tot > 0:
        monto_html = (
            f'<span class="pro-pill-pagado">✓ PAGADO (${monto_tot:,.2f})</span>'
            if ya_pagado
            else f'<span class="pro-pill-debe">POR COBRAR: ${saldo_pend:,.2f}</span>'
        )
    else:
        monto_html = (
            '<span class="pro-pill-pagado">✓ PAGADO</span>'
            if ya_pagado
            else '<span class="pro-pill-debe">PAGO PENDIENTE</span>'
        )

    st.markdown(
        f'<div style="background:#1e3a8a; border-radius:16px; padding:16px; margin-bottom:12px;">'
        f'<div style="font-size:11px; font-weight:900; color:#7dd3fc; letter-spacing:0.6px; text-transform:uppercase;">PEDIDO · TICKET #{ficha.get("folio", "S/N")}</div>'
        f'<div style="font-size:24px; font-weight:900; color:#ffffff; margin:4px 0 8px 0; line-height:1.15;">{ficha.get("cliente", "")}</div>'
        f'<div style="display:flex; gap:6px; flex-wrap:wrap; align-items:center;">'
        f'<span class="pro-pill-code">COD: {ficha.get("codigo", "")}</span>'
        f'<span class="pro-pill-dia">{ficha.get("dia", "")}</span>'
        f'<span class="pro-pill-paq">CARGADOS {cargados_act}/{total_paq}</span>'
        f'<span class="pro-pill-paq">ENTREGADOS {entregados_act}/{total_paq}</span>'
        f'{monto_html}</div>{nota_html}</div>',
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
                f"<div style='background:#121827; border-radius:9px; padding:7px 11px; margin-bottom:5px; font-size:13px; font-weight:900; color:#f8fafc;'>"
                f"<span style='color:#38bdf8; font-family:JetBrains Mono, monospace;'>{q_num}X</span> {nom}{v_str}</div>",
                unsafe_allow_html=True,
            )

    st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)

    c_pop1, c_pop2 = st.columns(2)
    with c_pop1:
        st.markdown(
            """
            <style>
            div.element-container:has(.btn-pop-ent-verde-anchor) { display: none !important; height: 0 !important; margin: 0 !important; }
            div.element-container:has(.btn-pop-ent-verde-anchor) + div.element-container button {
                background-color: #15803d !important; background: #15803d !important; color: #ffffff !important; border: none !important;
            }
            div.element-container:has(.btn-pop-ent-verde-anchor) + div.element-container button p { color: #ffffff !important; font-weight: 900 !important; }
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
            lbl_ent_pop = "✓ ENTREGADO" if ya_entregado else "MARCAR ENTREGADO"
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
intervalo_fragmento = (
    None if st.session_state.get("scanner_modal_config") else 3
)


def renderizar_vista_publica_qr(codigo_ver, recibos):
    """Vista pública de solo lectura cuando alguien escanea el QR con la cámara normal."""
    cod_u = str(codigo_ver or "").strip().upper()
    cli_base = buscar_cliente_en_base(codigo=cod_u)
    nombre_base = cli_base.get("nombre", "").strip().upper() if cli_base else ""

    matches = []
    for idx_r, rec_r in enumerate(recibos or []):
        tid_r = obtener_clave_unica_ticket(rec_r, idx_r)
        cod_r = str(estado_global["codigos_clientes_tickets"].get(tid_r, "")).strip().upper()
        cust_api = rec_r.get("customer_name") or (
            rec_r.get("customer", {}).get("name")
            if isinstance(rec_r.get("customer"), dict)
            else ""
        )
        nom_r = (
            estado_global["titulos_personalizados_tickets"].get(tid_r, "")
            or str(cust_api or "").strip().upper()
        )
        fol_r = str(rec_r.get("receipt_number", "")).strip().upper()
        if (
            (cod_r and cod_r == cod_u)
            or (nombre_base and nom_r == nombre_base)
            or (nom_r == cod_u)
            or (fol_r and fol_r == cod_u)
        ):
            matches.append((tid_r, rec_r, nom_r, fol_r))

    st.markdown(
        """
        <style>
        .pub-qr-wrap { max-width: 520px; margin: 14px auto 0 auto; padding: 0 6px; }
        .pub-qr-card { background: #121827; border-radius: 20px; padding: 20px 18px; color: #f8fafc; margin-bottom: 12px; }
        .pub-qr-badge { display: inline-block; padding: 4px 12px; border-radius: 999px; font-size: 11px; font-weight: 900; letter-spacing: 0.5px; text-transform: uppercase; }
        .pub-qr-item { background: #0b0f19; border-radius: 10px; padding: 8px 12px; margin-bottom: 6px; font-size: 13.5px; font-weight: 800; color: #f8fafc; }
        .pub-qr-total-general {
            background: #0f2922; border: 1.5px solid #22c55e; border-radius: 16px;
            padding: 14px 16px; margin-bottom: 12px;
            display: flex; justify-content: space-between; align-items: center;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    st.markdown('<div class="pub-qr-wrap">', unsafe_allow_html=True)
    st.markdown(
        f'<div style="text-align:center; margin-bottom:14px;">'
        f'<img src="{LOGO_URL}" style="height:44px; object-fit:contain;" alt="Logo">'
        f'<div style="font-size:11px; font-weight:900; color:#94a3b8; letter-spacing:1px; margin-top:4px;">CONSULTA DE PEDIDO · {cod_u}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    if matches:
        # Priorizar pedidos pendientes de entrega
        matches.sort(key=lambda m: 1 if m[0] in estado_global["entregas_ruta_tickets"] else 0)

        key_ver_recibo = f"pub_qr_ver_recibo_{cod_u}"
        if key_ver_recibo not in st.session_state:
            st.session_state[key_ver_recibo] = False
        mostrar_recibo = bool(st.session_state[key_ver_recibo])

        # Helper para obtener total real (API o manual)
        def _total_de_pedido(tid_x, rec_x):
            m_api = float(rec_x.get("total_money", 0.0) or 0.0)
            m_man = float(estado_global["montos_manuales_tickets"].get(tid_x, 0.0) or 0.0)
            return m_api if m_api > 0 else m_man

        # Helper para armar el HTML de artículos de un pedido
        def _html_articulos(rec_x, con_precios):
            lista_html = []
            for it in rec_x.get("line_items", []):
                q = it.get("quantity", 1)
                q_num = int(q) if float(q).is_integer() else q
                nom_it = str(it.get("item_name", "Producto")).upper()
                var = it.get("variant_name")
                if not var or var == "Default":
                    var = it.get("option_values") or ""
                if isinstance(var, list):
                    var = " / ".join([str(v.get("name") or v) for v in var if v])
                v_str = f" ({var})" if var and var != "Default" and str(var).strip() else ""
                if con_precios:
                    monto_it = float(it.get("total_money", 0.0) or 0.0)
                    lista_html.append(
                        f'<div class="pub-qr-item" style="display:flex; justify-content:space-between; align-items:center; gap:8px;">'
                        f'<span><span style="color:#38bdf8; font-family:JetBrains Mono, monospace;">{q_num}X</span> {nom_it}{v_str}</span>'
                        f'<span style="color:#e2e8f0; font-family:JetBrains Mono, monospace; white-space:nowrap;">${monto_it:,.2f}</span>'
                        f'</div>'
                    )
                else:
                    lista_html.append(
                        f'<div class="pub-qr-item"><span style="color:#38bdf8; font-family:JetBrains Mono, monospace;">{q_num}X</span> {nom_it}{v_str}</div>'
                    )
            return "".join(lista_html) if lista_html else "<div class='pub-qr-item'>Sin artículos detallados.</div>"

        # 0. Si hay 2+ pedidos y activó "MOSTRAR RECIBO", mostrar el TOTAL GENERAL unificado
        if mostrar_recibo and len(matches) > 1:
            total_general = sum(_total_de_pedido(t_id, r_obj) for t_id, r_obj, _, _ in matches)
            st.markdown(
                f'<div class="pub-qr-total-general">'
                f'<div>'
                f'<div style="font-size:11px; font-weight:900; color:#86efac; letter-spacing:0.6px;">TOTAL GENERAL ({len(matches)} PEDIDOS)</div>'
                f'<div style="font-size:11px; font-weight:700; color:#bbf7d0; margin-top:2px;">Suma de todos los pedidos activos</div>'
                f'</div>'
                f'<span style="font-size:24px; font-weight:900; color:#4ade80; font-family:JetBrains Mono, monospace;">${total_general:,.2f}</span>'
                f'</div>',
                unsafe_allow_html=True,
            )

        # 1. PEDIDO PRINCIPAL (completo y abierto)
        tid_m, rec_m, nom_m, fol_m = matches[0]
        cliente_lbl = nom_m or nombre_base or f"CLIENTE {cod_u}"
        total_paq = int(estado_global["paquetes_tickets"].get(tid_m, 1))
        cargados = int(estado_global["paquetes_cargados_tickets"].get(tid_m, 0))
        ya_entregado = tid_m in estado_global["entregas_ruta_tickets"]
        dia_lbl = estado_global["dias_entrega_tickets"].get(tid_m, "")
        mod_lbl = estado_global["tipos_entrega_tickets"].get(tid_m, "PEDIDO EN RUTA")
        total_ticket = _total_de_pedido(tid_m, rec_m)

        if ya_entregado:
            status_txt, status_bg = "✓ ENTREGADO", "#15803d"
        elif cargados > 0:
            status_txt, status_bg = "EN RUTA / CAMIONETA", "#ea580c"
        else:
            status_txt, status_bg = "EN PREPARACIÓN", "#0077ed"

        total_box_html = ""
        if mostrar_recibo:
            total_box_html = (
                f'<div style="background:#0b0f19; border:1px solid #334155; border-radius:12px; padding:10px 14px; '
                f'margin:0 0 12px 0; display:flex; justify-content:space-between; align-items:center;">'
                f'<span style="font-size:12px; font-weight:800; color:#94a3b8; letter-spacing:0.5px;">TOTAL PEDIDO #{fol_m or "S/N"}</span>'
                f'<span style="font-size:20px; font-weight:900; color:#4ade80; font-family:JetBrains Mono, monospace;">${total_ticket:,.2f}</span>'
                f'</div>'
            )

        dia_chip = f'<span style="background:#1e3a8a; color:#bfdbfe; padding:3px 9px; border-radius:6px; font-size:10.5px; font-weight:800;">{dia_lbl}</span>' if dia_lbl else ""
        st.markdown(
            f'<div class="pub-qr-card">'
            f'<div style="display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap; margin-bottom:10px;">'
            f'<span class="pub-qr-badge" style="background:{status_bg}; color:#ffffff;">{status_txt}</span>'
            f'{dia_chip}'
            f'</div>'
            f'<div style="font-size:21px; font-weight:900; color:#ffffff; line-height:1.2;">{cliente_lbl}</div>'
            f'<div style="font-size:11.5px; font-weight:700; color:#94a3b8; margin:4px 0 12px 0;">PEDIDO #{fol_m or "S/N"} · {mod_lbl} · {total_paq} {"PAQUETE" if total_paq == 1 else "PAQUETES"}</div>'
            f'{total_box_html}'
            f'<div style="font-size:11px; font-weight:900; color:#38bdf8; letter-spacing:0.5px; margin-bottom:6px;">{"RECIBO / ARTÍCULOS:" if mostrar_recibo else "ARTÍCULOS:"}</div>'
            f'{_html_articulos(rec_m, mostrar_recibo)}'
            f'</div>',
            unsafe_allow_html=True,
        )

        # 2. PEDIDOS ADICIONALES (tarjetas desplegables)
        if len(matches) > 1:
            st.markdown(
                f'<div style="font-size:11px; font-weight:900; color:#a855f7; letter-spacing:0.6px; margin:12px 0 6px 4px;">'
                f'OTROS PEDIDOS ACTIVOS ({len(matches) - 1})</div>',
                unsafe_allow_html=True,
            )
            for idx_extra, (tid_e, rec_e, nom_e, fol_e) in enumerate(matches[1:], start=2):
                paq_e = int(estado_global["paquetes_tickets"].get(tid_e, 1))
                carg_e = int(estado_global["paquetes_cargados_tickets"].get(tid_e, 0))
                ent_e = tid_e in estado_global["entregas_ruta_tickets"]
                dia_e = estado_global["dias_entrega_tickets"].get(tid_e, "")
                mod_e = estado_global["tipos_entrega_tickets"].get(tid_e, "PEDIDO EN RUTA")
                tot_e = _total_de_pedido(tid_e, rec_e)

                if ent_e:
                    st_e_txt, st_e_bg = "✓ ENTREGADO", "#15803d"
                elif carg_e > 0:
                    st_e_txt, st_e_bg = "EN RUTA", "#ea580c"
                else:
                    st_e_txt, st_e_bg = "EN PREPARACIÓN", "#0077ed"

                sufijo_tot = f" · ${tot_e:,.2f}" if mostrar_recibo else ""
                lbl_card = f"PEDIDO {idx_extra} · #{fol_e or 'S/N'} · {paq_e} {'PAQ' if paq_e == 1 else 'PAQS'} · {st_e_txt}{sufijo_tot}"

                with st.expander(lbl_card, expanded=False):
                    dia_chip_e = f'<span style="background:#1e3a8a; color:#bfdbfe; padding:3px 9px; border-radius:6px; font-size:10px; font-weight:800;">{dia_e}</span>' if dia_e else ""
                    total_box_e = ""
                    if mostrar_recibo:
                        total_box_e = (
                            f'<div style="background:#0b0f19; border:1px solid #334155; border-radius:10px; padding:8px 12px; '
                            f'margin:8px 0 10px 0; display:flex; justify-content:space-between; align-items:center;">'
                            f'<span style="font-size:11px; font-weight:800; color:#94a3b8;">TOTAL PEDIDO #{fol_e or "S/N"}</span>'
                            f'<span style="font-size:17px; font-weight:900; color:#4ade80; font-family:JetBrains Mono, monospace;">${tot_e:,.2f}</span>'
                            f'</div>'
                        )
                    st.markdown(
                        f'<div style="margin-bottom:8px;">'
                        f'<div style="display:flex; justify-content:space-between; align-items:center; gap:6px; flex-wrap:wrap; margin-bottom:6px;">'
                        f'<span class="pub-qr-badge" style="background:{st_e_bg}; color:#ffffff;">{st_e_txt}</span>'
                        f'{dia_chip_e}</div>'
                        f'<div style="font-size:11px; font-weight:700; color:#94a3b8;">{mod_e} · {paq_e} {"PAQUETE" if paq_e == 1 else "PAQUETES"}</div>'
                        f'{total_box_e}'
                        f'{_html_articulos(rec_e, mostrar_recibo)}'
                        f'</div>',
                        unsafe_allow_html=True,
                    )

        # 3. BOTÓN MOSTRAR / OCULTAR RECIBO
        ico_ojo = ":material/visibility_off:" if mostrar_recibo else ":material/visibility:"
        lbl_ojo = "OCULTAR TOTALES Y RECIBOS" if (mostrar_recibo and len(matches) > 1) else (
            "OCULTAR TOTAL Y RECIBO" if mostrar_recibo else (
                f"MOSTRAR RECIBOS ({len(matches)})" if len(matches) > 1 else "MOSTRAR RECIBO"
            )
        )
        if st.button(
            f"{ico_ojo} {lbl_ojo}",
            key=f"btn_ojo_{cod_u}",
            use_container_width=True,
            help="Mostrar u ocultar los recibos y totales",
        ):
            st.session_state[key_ver_recibo] = not st.session_state[key_ver_recibo]
            st.rerun()
    else:
        titulo_no = nombre_base or f"CÓDIGO {cod_u}"
        st.markdown(
            f'<div class="pub-qr-card" style="text-align:center;">'
            f'<div style="font-size:18px; font-weight:900; color:#f8fafc; margin-bottom:6px;">{titulo_no}</div>'
            f'<div style="font-size:13px; color:#94a3b8; font-weight:700;">No hay un pedido activo en este momento para este código.</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

    # Acceso discreto para el equipo con PIN QR
    with st.expander("ACCESO EQUIPO (PIN)"):
        with st.form("form_pin_qr_publico", clear_on_submit=True):
            pin_qr_in = st.text_input("PIN de equipo:", type="password", placeholder="••••")
            if st.form_submit_button("ENTRAR AL PEDIDO", use_container_width=True):
                pin_qr_real = str(estado_global.get("pin_acceso_qr", "0410")).strip()
                if str(pin_qr_in).strip() == pin_qr_real:
                    try:
                        del st.query_params["ver"]
                    except Exception:
                        pass
                    st.query_params["vista"] = "TICKETS"
                    st.query_params["subtab"] = "RUTA"
                    st.query_params["kds_scan_event"] = json.dumps({"code": cod_u, "mode": "ENTREGAR"})
                    st.rerun()
                else:
                    st.error("PIN incorrecto.")

    st.markdown('</div>', unsafe_allow_html=True)


@st.fragment(run_every=None)
def renderizar_aplicacion():
    _ = estado_global["version_sync"]

    recibos = obtener_recibos_hoy()

    # Si el QR se abrió desde la cámara normal (?ver=CODIGO), mostrar vista pública de solo lectura
    ver_param = str(st.query_params.get("ver", "")).strip()
    if ver_param:
        renderizar_vista_publica_qr(ver_param, recibos)
        return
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
                nombre_completo = (
                    f"{nombre} ({variante})"
                    if variante and variante != "Default" and str(variante).strip()
                    else nombre
                )
                cant_num = (
                    int(cantidad) if float(cantidad).is_integer() else cantidad
                )
                conteo_productos[nombre_completo] = (
                    conteo_productos.get(nombre_completo, 0) + cant_num
                )

    ahora_epoch = time.time()
    for prod_manual, datos in estado_global["productos_manuales_global"].items():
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

    hora_sync_loyverse = (
        ultima_hora_loyverse_utc.astimezone(TZ_MEXICO).strftime("%H:%M:%S")
        if ultima_hora_loyverse_utc
        else "SIN RECIBOS"
    )

    candado_html = ""
    if estado_global.get("candado_corte_activo"):
        hora_corte_mx = (
            estado_global["hora_corte_utc"]
            .astimezone(TZ_MEXICO)
            .strftime("%d/%m %I:%M %p")
        )
        candado_html = f'<span class="candado-badge-inline">DESDE {hora_corte_mx}</span>'

    for prod, cant_total in conteo_productos.items():
        if prod in estado_global["completados"] and prod not in infinitos_activos:
            cant_marcada = estado_global["cantidades_al_completar"].get(
                prod, cant_total
            )
            if cant_total > cant_marcada:
                estado_global["completados"].remove(prod)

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
                "PEDIDOS",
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
        st.markdown(
            f'<div class="banner-notas-container"><div class="banner-notas-tag">NOTA {indice_nota_actual + 1} DE {total_notas}</div><div class="banner-nota-texto">{texto_nota_actual}</div></div>',
            unsafe_allow_html=True,
        )

    piezas_completadas = max(0, piezas_totales - piezas_pendientes)
    pct_progreso = (
        int((piezas_completadas / piezas_totales * 100))
        if piezas_totales > 0
        else 100
    )

    st.markdown(
        f'<div class="metrics-row">'
        f'<div class="metric-inline"><span>Pedidos:</span><span class="val" style="color: #38bdf8;">{len(recibos)}</span></div>'
        f'<div class="metric-inline"><span>Pendientes:</span><span class="val" style="color: {"#22c55e" if piezas_pendientes == 0 else "#f87171"};">{piezas_pendientes}</span></div>'
        f'<div class="pct-avance">{pct_progreso}% COMPLETADO</div>'
        f'<div class="progress-bar-bg"><div class="progress-bar-fill" style="width: {pct_progreso}%;"></div></div></div>',
        unsafe_allow_html=True,
    )

    # SECCIÓN 1: PEDIDOS, RUTA Y PAGOS
    if st.session_state.vista_local == "TICKETS":
        st.markdown('<div id="ancla-tickets-top"></div>', unsafe_allow_html=True)

        def extraer_pedido_configurado(rec_p, idx_p):
            tid_p = obtener_clave_unica_ticket(rec_p, idx_p)
            cust_api = rec_p.get("customer_name") or (
                rec_p.get("customer", {}).get("name")
                if isinstance(rec_p.get("customer"), dict)
                else ""
            )
            alias_custom = estado_global["titulos_personalizados_tickets"].get(
                tid_p, ""
            )
            nombre_efectivo = (
                alias_custom if alias_custom else (cust_api or "").strip().upper()
            )
            cli_base_match = buscar_cliente_en_base(
                codigo=estado_global["codigos_clientes_tickets"].get(tid_p, ""),
                nombre=nombre_efectivo,
            )
            codigo_cli_efectivo = estado_global[
                "codigos_clientes_tickets"
            ].get(tid_p, "") or (
                cli_base_match["codigo"] if cli_base_match else ""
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
            paquetes_p = int(estado_global["paquetes_tickets"].get(tid_p, 1))
            paq_cargados_p = min(
                paquetes_p,
                int(estado_global["paquetes_cargados_tickets"].get(tid_p, 0)),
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
                estado_global["montos_manuales_tickets"].get(tid_p, 0.0) or 0.0
            )
            monto_total_p = monto_api_p if monto_api_p > 0 else monto_manual_p
            abonado_p = float(
                estado_global["abonos_ruta_tickets"].get(tid_p, 0.0) or 0.0
            )
            pagado_flag = tid_p in estado_global["pagos_ruta_tickets"]
            abonado_efectivo = (
                monto_total_p
                if (pagado_flag and monto_total_p > 0 and abonado_p < monto_total_p)
                else abonado_p
            )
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
            tid_arch = obtener_clave_unica_ticket(rec_arch, 100000 + idx_arch)
            if tid_arch in ids_pedidos_activos:
                continue
            ped_arch = extraer_pedido_configurado(rec_arch, 100000 + idx_arch)
            if ped_arch:
                pedidos_para_pagos.append(ped_arch)

        if "kds_scan_close" in st.query_params:
            try:
                del st.query_params["kds_scan_close"]
            except Exception:
                st.query_params.clear()
            cerrar_modal_escaner()
            st.session_state.abrir_popup_pedido_escaner = False
            st.session_state.popup_pedido_escaner_data = None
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
                    st.session_state["pedido_vinculado_ruta"] = ficha_res
                    st.session_state.pedido_enfocado_escaner = ficha_res
                    st.session_state.popup_pedido_escaner_data = ficha_res
                    st.session_state.abrir_popup_pedido_escaner = False
                    st.session_state.vista_local = "TICKETS"
                    st.session_state.subtab_tickets_local = "RUTA"
                    st.query_params["vista"] = "TICKETS"
                    st.query_params["subtab"] = "RUTA"
                else:
                    # Fallback: si el código no coincidió exacto en pedidos_configurados, buscar en recibos por folio/cliente/código
                    cod_u = str(cod_scan or "").strip().upper()
                    for idx_fb, rec_fb in enumerate(recibos or []):
                        tid_fb = obtener_clave_unica_ticket(rec_fb, idx_fb)
                        fol_fb = str(rec_fb.get("receipt_number", "")).strip().upper()
                        cod_fb = str(estado_global["codigos_clientes_tickets"].get(tid_fb, "")).strip().upper()
                        cli_fb = str(
                            estado_global["titulos_personalizados_tickets"].get(tid_fb, "")
                            or rec_fb.get("customer_name", "")
                        ).strip().upper()
                        if cod_u and (cod_u == fol_fb or cod_u == cod_fb or cod_u in cli_fb):
                            ficha_fb = {
                                "ticket_id": tid_fb,
                                "cliente": cli_fb or f"PEDIDO #{fol_fb}",
                                "codigo": cod_fb or cod_u,
                                "folio": fol_fb or "S/N",
                                "dia": estado_global["dias_entrega_tickets"].get(tid_fb, ""),
                                "modalidad": estado_global["tipos_entrega_tickets"].get(tid_fb, "PEDIDO EN RUTA"),
                                "cargados": int(estado_global["paquetes_cargados_tickets"].get(tid_fb, 0)),
                                "entregados": int(estado_global["paquetes_entregados_tickets"].get(tid_fb, 0)),
                                "total_paq": int(estado_global["paquetes_tickets"].get(tid_fb, 1)),
                            }
                            estado_global["codigos_clientes_tickets"][tid_fb] = cod_u
                            st.session_state["pedido_vinculado_ruta"] = ficha_fb
                            st.session_state.pedido_enfocado_escaner = ficha_fb
                            st.session_state.popup_pedido_escaner_data = ficha_fb
                            st.session_state.abrir_popup_pedido_escaner = False
                            st.session_state.vista_local = "TICKETS"
                            st.session_state.subtab_tickets_local = "RUTA"
                            st.query_params["vista"] = "TICKETS"
                            st.query_params["subtab"] = "RUTA"
                            break
                if mode_scan == "CARGAR_A_RUTA":
                    st.session_state["ultimo_msg_escaner_ticket"] = (
                        tipo_res,
                        msg_res,
                    )
                else:
                    st.session_state["ultimo_msg_escaner"] = (tipo_res, msg_res)
                if tipo_res in ("ok", "warn"):
                    reproducir_alerta_nuevo_pedido()
            except Exception as e:
                st.toast(f"Error al procesar lectura: {e}")
            finally:
                try:
                    del st.query_params["kds_scan_event"]
                except Exception:
                    pass
                cerrar_modal_escaner()
                st.rerun()

        subtab_activa = st.session_state.get("subtab_tickets_local", "GESTION")

        scan_cfg_modal = st.session_state.get("scanner_modal_config")
        if scan_cfg_modal:
            if subtab_activa in ("GESTION", "RUTA") and st.session_state.get(
                "scanner_dialog_open", False
            ):
                st.session_state.scanner_dialog_open = False
                mostrar_popup_camara_escaner(
                    scan_cfg_modal.get("mode", "CARGAR_A_RUTA"),
                    ticket_id_fijo=scan_cfg_modal.get("ticket_id", ""),
                    titulo_ctx=scan_cfg_modal.get("titulo", ""),
                )
            else:
                cerrar_modal_escaner()

        total_pagos_pend_badge = sum(
            1 for p in pedidos_para_pagos if not p["pagado"]
        )

        st.markdown(
            '<div class="capsula-subtabs-anchor"></div>', unsafe_allow_html=True
        )
        c_sub1, c_sub2, c_sub3 = st.columns(3)
        with c_sub1:
            if st.button(
                "PEDIDOS",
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

        # SUBPESTAÑA 1A: GESTIÓN DE PEDIDOS
        if subtab_activa == "GESTION":
            col_gt_hdr, col_gt_scan = st.columns([0.62, 0.38])
            with col_gt_hdr:
                st.markdown(title_with_icon("PEDIDOS", "clipboard", size=20, color="#38bdf8", level="h3"), unsafe_allow_html=True)
            with col_gt_scan:
                if st.button(
                    "ESCÁNER",
                    key="btn_escaner_global_tickets",
                    type="primary",
                    use_container_width=True,
                ):
                    abrir_modal_escaner(
                        mode="CARGAR_A_RUTA",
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
                                not in estado_global["tickets_completados_items"]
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
                        '<div class="celebracion-tickets-melissa">'
                        '<h2 style="color: #22c55e; font-weight: 900; font-size: 22px; margin: 0 0 8px 0;">¡MUCHAS FELICIDADES, MELISSA!</h2>'
                        '<p style="color: #f1f5f9; font-weight: 800; font-size: 15px; margin: 0;">Los pedidos de hoy han quedado completados al 100%.</p>'
                        '</div>',
                        unsafe_allow_html=True,
                    )
                    if st.button(
                        "VER PEDIDOS",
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
                        f'<div style="background: #121827; border-radius: 12px; padding: 8px 12px; margin-bottom: 10px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px;"><span style="font-size: 11px; font-weight: 900; color: #ffffff;">ENTREGAS:</span><div style="display: flex; gap: 6px; flex-wrap: wrap;">{"".join(badges_conteo_dias)}</div></div>',
                        unsafe_allow_html=True,
                    )

                    col_filt1, col_filt2 = st.columns(2)
                    with col_filt1:
                        filtro_dia_vista = st.selectbox(
                            "Día de entrega:",
                            options=["TODOS LOS DÍAS"]
                            + dias_activos
                            + ["SIN ASIGNAR"],
                            key="filtro_vista_dias_tickets",
                        )
                    with col_filt2:
                        filtro_mod_vista = st.selectbox(
                            "Modalidad:",
                            options=[
                                "TODAS LAS MODALIDADES",
                                "PEDIDO EN RUTA",
                                "PASAR A RECOGER",
                            ],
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
                        tipo_raw = estado_global["tipos_entrega_tickets"].get(
                            ticket_id, "PEDIDO EN RUTA"
                        )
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
                                else f"PEDIDO #{rec_num_r}"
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
                            pzas_r = sum(
                                int(it.get("quantity", 0))
                                if float(it.get("quantity", 0)).is_integer()
                                else it.get("quantity", 0)
                                for it in recibo.get("line_items", [])
                            )
                            paq_r = int(
                                estado_global["paquetes_tickets"].get(
                                    ticket_id, 1
                                )
                            )
                            etiqueta_paq_r = (
                                "1 paquete" if paq_r == 1 else f"{paq_r} paquetes"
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
                                if (
                                    f"{ticket_id}_{idx_item}_{nombre}{var_str}"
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
                            tickets_pendientes_lista.append((recibo, ticket_id))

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
                            st.code(
                                f"RUTA ({filtro_dia_vista}) - {len(resumen_ruta_lineas)} PEDIDOS:\n"
                                + "\n".join(resumen_ruta_lineas),
                                language=None,
                            )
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

                        customer_name = recibo.get("customer_name") or (
                            recibo.get("customer", {}).get("name")
                            if isinstance(recibo.get("customer"), dict)
                            else None
                        )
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
                        nota_banner_html = (
                            f'<div style="margin-top: 7px; display: inline-flex; align-items: center; gap: 6px; background: #ffffff; color: #0f172a; padding: 4px 12px; border-radius: 999px; font-size: 11px; font-weight: 900; text-transform: uppercase;"><span>{texto_nota_banner}</span></div>'
                            if texto_nota_banner
                            else ""
                        )

                        titulo_custom = estado_global[
                            "titulos_personalizados_tickets"
                        ].get(ticket_id)
                        titulo_principal = titulo_custom or (
                            customer_name.upper()
                            if customer_name
                            else f"PEDIDO #{receipt_number}"
                        )
                        cli_match_hdr = buscar_cliente_en_base(
                            codigo=estado_global[
                                "codigos_clientes_tickets"
                            ].get(ticket_id, ""),
                            nombre=titulo_principal,
                        )
                        codigo_cli_hdr = estado_global[
                            "codigos_clientes_tickets"
                        ].get(ticket_id, "") or (
                            cli_match_hdr["codigo"] if cli_match_hdr else ""
                        )

                        etiqueta_origen = " · MANUAL" if es_ticket_manual else ""
                        sub_detalle = f"TICKET #{receipt_number} {f'· {customer_name.upper()}' if customer_name else '· VENTA GENERAL'}{etiqueta_origen}"
                        dia_asignado = estado_global[
                            "dias_entrega_tickets"
                        ].get(ticket_id)
                        tipo_entrega_raw = estado_global[
                            "tipos_entrega_tickets"
                        ].get(ticket_id, "PEDIDO EN RUTA")
                        tipo_entrega = (
                            "PASAR A RECOGER"
                            if tipo_entrega_raw
                            in ("ENTREGA LOCAL", "PASAR A RECOGER")
                            else "PEDIDO EN RUTA"
                        )
                        es_recoger_casa = tipo_entrega == "PASAR A RECOGER"
                        es_tarjeta_verde = completado or es_recoger_casa
                        bg_variante_tarjeta = (
                            "#14532d" if es_tarjeta_verde else "#0369a1"
                        )
                        txt_variante_tarjeta = (
                            "#dcfce7" if es_tarjeta_verde else "#e0f2fe"
                        )

                        icono_mod_svg = (
                            '<svg xmlns="http://www.w3.org/2000/svg" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" style="flex-shrink:0;"><path d="M3 10.5L12 3l9 7.5"></path><path d="M5 9.5V20a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9.5"></path><path d="M9 21v-6h6v6"></path></svg>'
                            if es_recoger_casa
                            else '<svg xmlns="http://www.w3.org/2000/svg" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" style="flex-shrink:0;"><rect x="1" y="3" width="15" height="13"></rect><polygon points="16 8 20 8 23 11 23 16 16 16 16 8"></polygon><circle cx="5.5" cy="18.5" r="2.5"></circle><circle cx="18.5" cy="18.5" r="2.5"></circle></svg>'
                        )
                        badge_modalidad_html = f'<span style="background: {bg_variante_tarjeta}; color: {txt_variante_tarjeta}; padding: 3px 9px; border-radius: 999px; font-size: 10px; font-weight: 900; display: inline-flex; align-items: center; gap: 4px;">{icono_mod_svg}<span>{tipo_entrega}</span></span>'
                        badge_codigo_html = (
                            f'<span style="background: {bg_variante_tarjeta}; color: #fef08a; padding: 3px 8px; border-radius: 999px; font-size: 10px; font-weight: 900; font-family: JetBrains Mono, monospace;">COD: {codigo_cli_hdr}</span>'
                            if codigo_cli_hdr
                            else ""
                        )
                        badge_manual_html = (
                            f'<span style="background: {bg_variante_tarjeta}; color: #ffffff; padding: 3px 8px; border-radius: 999px; font-size: 10px; font-weight: 900;">MANUAL</span>'
                            if es_ticket_manual
                            else ""
                        )
                        badge_fijado_html = (
                            '<span style="background: #fbbf24; color: #0f172a; padding: 3px 8px; border-radius: 999px; font-size: 10px; font-weight: 900;">FIJADO</span>'
                            if es_fijado
                            else ""
                        )
                        conteo_mismo_cliente = sum(
                            1
                            for _r_chk, _tid_chk in (
                                tickets_pendientes_lista + tickets_completados_lista
                            )
                            if (
                                (
                                    codigo_cli_hdr
                                    and estado_global["codigos_clientes_tickets"].get(_tid_chk, "") == codigo_cli_hdr
                                )
                                or (
                                    titulo_principal
                                    and not titulo_principal.startswith("PEDIDO #")
                                    and (
                                        estado_global["titulos_personalizados_tickets"].get(_tid_chk, "")
                                        or (_r_chk.get("customer_name") or "").strip().upper()
                                    )
                                    == titulo_principal
                                )
                            )
                        )
                        badge_multi_pedido_html = (
                            f'<span style="background: #a855f7; color: #ffffff; padding: 3px 8px; border-radius: 999px; font-size: 10px; font-weight: 900;">{conteo_mismo_cliente} PEDIDOS</span>'
                            if conteo_mismo_cliente > 1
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
                        badge_paquetes_html = f'<span style="background: {bg_variante_tarjeta}; color: {txt_variante_tarjeta}; padding: 3px 9px; border-radius: 999px; font-size: 10px; font-weight: 900;">{texto_badge_paq}</span>'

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
                        listos_items_ticket = 0
                        for idx_c, it_c in enumerate(line_items):
                            nom_c = it_c.get("item_name", "Producto")
                            var_c = it_c.get("variant_name")
                            if not var_c or var_c == "Default":
                                var_c = it_c.get("option_values") or ""
                            if isinstance(var_c, list):
                                var_c = " / ".join(
                                    [str(v.get("name") or v) for v in var_c if v]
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

                        color_texto_badge = (
                            "#15803d" if es_tarjeta_verde else "#0077ed"
                        )
                        badge_progreso_html = f'<span style="background: #ffffff; color: {color_texto_badge}; padding: 3px 10px; border-radius: 999px; font-size: 10.5px; font-weight: 900;">{listos_items_ticket} / {len(line_items)} LISTOS</span>'

                        clase_hdr_proto = (
                            "ticket-proto-header-completed"
                            if completado
                            else (
                                "ticket-proto-header-recoger"
                                if es_recoger_casa
                                else "ticket-proto-header-blue"
                            )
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
                        dias_capsula_chips.append(
                            '<span class="dia-chip-activo" style="background: #475569;">SIN DÍA</span>'
                            if not dia_asignado
                            else '<span class="dia-chip-base">SIN DÍA</span>'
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
                        icono_mod_grande_svg = (
                            '<svg xmlns="http://www.w3.org/2000/svg" width="38" height="38" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" style="flex-shrink:0;"><path d="M3 10.5L12 3l9 7.5"></path><path d="M5 9.5V20a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9.5"></path><path d="M9 21v-6h6v6"></path></svg>'
                            if es_recoger_casa
                            else '<svg xmlns="http://www.w3.org/2000/svg" width="38" height="38" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" style="flex-shrink:0;"><rect x="1" y="3" width="15" height="13"></rect><polygon points="16 8 20 8 23 11 23 16 16 16 16 8"></polygon><circle cx="5.5" cy="18.5" r="2.5"></circle><circle cx="18.5" cy="18.5" r="2.5"></circle></svg>'
                        )
                        icono_mod_box = (
                            f'<div style="width: 52px; height: 52px; border-radius: 14px; background: rgba(255,255,255,0.16); color: #ffffff; display: flex; align-items: center; justify-content: center; flex-shrink: 0;">'
                            f'{icono_mod_grande_svg}</div>'
                        )
                        tarjeta_cliente_html = (
                            f'<div class="ticket-card-full-anchor{clase_pinned_anchor}{clase_focused_anchor}" style="display:none;"></div>'
                            f'<div class="ticket-proto-wrapper">'
                            f'<div class="{clase_hdr_proto}">'
                            f'<div style="display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; flex-wrap: wrap;">'
                            f'<div style="display: flex; align-items: center; gap: 12px; flex: 1; min-width: 220px;">'
                            f'{icono_mod_box}'
                            f'<div><div style="font-weight: 900; color: #ffffff; font-size: 18px; text-transform: uppercase;">{titulo_principal}</div>'
                            f'<div style="font-weight: 700; color: #f8fafc; font-size: 11px; margin-top: 3px;">{sub_detalle} · {hora_ticket}</div>{nota_banner_html}</div>'
                            f'</div>'
                            f'<div style="display: flex; align-items: center; gap: 6px; flex-wrap: wrap;">{badge_fijado_html}{badge_multi_pedido_html}{badge_codigo_html}{badge_manual_html}{badge_paquetes_html}{badge_progreso_html}{badge_modalidad_html}</div>'
                            f'</div></div>{capsula_html}</div>'
                        )

                        with st.container(border=True):
                            st.markdown(
                                tarjeta_cliente_html, unsafe_allow_html=True
                            )

                            col_act1, col_act2, col_act3, col_act4, col_act5 = st.columns(
                                [0.18, 0.20, 0.21, 0.21, 0.20]
                            )
                            with col_act1:
                                pin_cls = f"pin-btn-{ticket_id}"
                                bg_pin = "#f59e0b" if es_fijado else "#f1f5f9"
                                txt_pin = "#ffffff" if es_fijado else "#0f172a"
                                st.markdown(
                                    f"<style>div.element-container:has(.{pin_cls}) + div.element-container button {{ background: {bg_pin} !important; color: {txt_pin} !important; border: none !important; height: 38px !important; border-radius: 12px !important; }} div.element-container:has(.{pin_cls}) + div.element-container button p {{ color: {txt_pin} !important; font-size: 10.5px !important; }}</style><div class=\"pin-btn-anchor {pin_cls}\" data-kds-offline-action=\"toggle_pin_ticket\" data-kds-offline-target=\"{ticket_id}\"></div>",
                                    unsafe_allow_html=True,
                                )
                                if st.button(
                                    "FIJADO" if es_fijado else "FIJAR",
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
                                    f"<style>div.element-container:has(.{paq_cls}) + div.element-container button {{ background: {bg_paq} !important; color: {txt_paq} !important; border: none !important; height: 38px !important; border-radius: 12px !important; }} div.element-container:has(.{paq_cls}) + div.element-container button p {{ color: {txt_paq} !important; font-size: 10.5px !important; }}</style><div class=\"paq-btn-anchor {paq_cls}\" data-kds-offline-action=\"cycle_paquetes_ticket\" data-kds-offline-target=\"{ticket_id}\"></div>",
                                    unsafe_allow_html=True,
                                )
                                if st.button(
                                    "1 PAQ."
                                    if num_paquetes == 1
                                    else f"{num_paquetes} PAQS.",
                                    key=f"btn_paq_{ticket_id}",
                                    use_container_width=True,
                                ):
                                    ciclar_paquetes_ticket(ticket_id)
                                    st.rerun()

                            with col_act3:
                                scan_cls = f"scan-btn-{ticket_id}"
                                st.markdown(
                                    f"<style>div.element-container:has(.{scan_cls}) + div.element-container button {{ background: #0077ed !important; color: #ffffff !important; border: none !important; height: 38px !important; border-radius: 12px !important; }} div.element-container:has(.{scan_cls}) + div.element-container button p {{ color: #ffffff !important; font-size: 10.5px !important; }}</style><div class=\"scan-btn-anchor {scan_cls}\"></div>",
                                    unsafe_allow_html=True,
                                )
                                if st.button(
                                    "ESCANEAR",
                                    key=f"btn_scan_ticket_{ticket_id}",
                                    use_container_width=True,
                                ):
                                    abrir_modal_escaner(
                                        mode="CARGAR_A_RUTA",
                                        ticket_id=ticket_id,
                                        titulo=titulo_principal,
                                    )
                                    st.rerun()

                            with col_act4:
                                prn_cls = f"print-btn-{ticket_id}"
                                st.markdown(
                                    f"<style>div.element-container:has(.{prn_cls}) + div.element-container button {{ background: #0f172a !important; color: #ffffff !important; border: none !important; height: 38px !important; border-radius: 12px !important; }} div.element-container:has(.{prn_cls}) + div.element-container button p {{ color: #ffffff !important; font-size: 10px !important; }}</style><div class=\"print-btn-anchor {prn_cls}\"></div>",
                                    unsafe_allow_html=True,
                                )
                                if st.button(
                                    "IMPRIMIR",
                                    key=f"btn_print_ticket_{ticket_id}",
                                    use_container_width=True,
                                ):
                                    st.session_state.print_modal_abierto = True
                                    mostrar_popup_etiqueta_bluetooth(
                                        ticket_id=ticket_id,
                                        cliente=titulo_principal,
                                        codigo_cli=codigo_cli_hdr,
                                        folio=receipt_number,
                                        dia=dia_asignado or "SIN DÍA",
                                        modalidad=tipo_entrega,
                                        num_paquetes=num_paquetes,
                                        nota_cliente=texto_nota_banner,
                                        hora_ticket=hora_ticket,
                                        line_items=line_items,
                                    )

                            with col_act5:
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
                                        "CONFIG.", use_container_width=True
                                    )
                                    if hasattr(st, "popover")
                                    else st.expander("CONFIG.")
                                )
                                with contenedor_opc:
                                    clientes_base_lista = [
                                        c
                                        for c in estado_global.get(
                                            "clientes_base", []
                                        )
                                        if isinstance(c, dict)
                                    ]
                                    if clientes_base_lista:
                                        st.markdown(
                                            "<div style='font-size: 11px; font-weight: 800; color: #38bdf8; margin-bottom: 3px;'>BUSCAR CLIENTE (AUTORELLENAR):</div>",
                                            unsafe_allow_html=True,
                                        )
                                        opciones_cli_base = [
                                            "MANUAL / SIN SELECCIONAR"
                                        ] + [
                                            f"{c.get('codigo', '')} · {c.get('nombre', '')}"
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
                                    with st.form(key=f"form_title_{ticket_id}"):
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
                                            or (customer_name or ""),
                                            key=f"input_alias_{ticket_id}",
                                        )
                                        nueva_nota_cliente = st.text_input(
                                            "Nota:",
                                            value=nota_cliente_custom,
                                            key=f"input_nota_cliente_{ticket_id}",
                                        )
                                        if st.form_submit_button(
                                            "GUARDAR", use_container_width=True
                                        ):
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
                                            st.toast("Datos guardados")
                                            st.rerun()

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
                                item_key_uid = (
                                    f"{ticket_id}_{idx_item}_{nombre_completo}"
                                )
                                esta_listo = (
                                    item_key_uid
                                    in estado_global["tickets_completados_items"]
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

                            mostro_separador_carrusel = False
                            for (
                                idx_item,
                                nombre_completo,
                                cant_num,
                                item_key_uid,
                                esta_listo,
                            ) in (
                                items_pendientes_ticket
                                + items_terminados_ticket
                            ):
                                if (
                                    esta_listo
                                    and items_pendientes_ticket
                                    and not mostro_separador_carrusel
                                ):
                                    mostro_separador_carrusel = True
                                    st.markdown(
                                        '<div style="display: flex; align-items: center; gap: 8px; margin: 6px 0 8px 0;"><div style="flex: 1; height: 1px; background: #15803d;"></div><span style="font-size: 9.5px; font-weight: 900; color: #15803d;">LISTOS EN ESTE PEDIDO</span><div style="flex: 1; height: 1px; background: #15803d;"></div></div>',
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
                                btn_text = (
                                    f"{cant_num}X {nombre_completo}{sufijo_colab}"
                                )

                                if esta_listo:
                                    bg_btn = "#15803d"
                                    estilo_tachado_css = "text-decoration: line-through !important; opacity: 0.92 !important;"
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
                                    "#dc2626" if es_urgente_prod else "#1e293b"
                                )
                                col_t1, col_t2 = st.columns(
                                    [0.73, 0.27], vertical_alignment="center"
                                )
                                with col_t1:
                                    anchor_cls = (
                                        f"espejo-btn-{ticket_id}-{idx_item}"
                                    )
                                    st.markdown(
                                        f'<style>div.element-container:has(.{anchor_cls}) + div.element-container button {{ background: {bg_btn} !important; border: none !important; color: #ffffff !important; min-height: 64px !important; }} div.element-container:has(.{anchor_cls}) + div.element-container button p {{ font-size: 16.5px !important; {estilo_tachado_css} }}</style><div class="espejo-anchor-hidden {anchor_cls}" data-kds-offline-action="toggle_ticket_item" data-kds-offline-target="{item_key_uid}"></div>',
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
                                        f'<style>div.element-container:has(.{anchor_urg_cls}) + div.element-container button {{ background: {bg_urg_btn} !important; border: none !important; color: #ffffff !important; min-height: 64px !important; }}</style><div class="espejo-anchor-hidden {anchor_urg_cls}"></div>',
                                        unsafe_allow_html=True,
                                    )
                                    if st.button(
                                        "🔥 URGENTE"
                                        if es_urgente_prod
                                        else "NORMAL",
                                        key=f"btn_urg_{item_key_uid}",
                                        use_container_width=True,
                                    ):
                                        alternar_urgente(nombre_completo)
                                        st.rerun()

                    if tickets_pendientes_lista:
                        st.markdown(title_with_icon("PENDIENTES", "clock", size=17, color="#f87171", level="h4"), unsafe_allow_html=True)
                        for recibo, ticket_id in tickets_pendientes_lista:
                            renderizar_bloque_ticket(
                                recibo, ticket_id, completado=False
                            )
                    elif (
                        filtro_dia_vista != "TODOS LOS DÍAS"
                        or filtro_mod_vista != "TODAS LAS MODALIDADES"
                    ) and not tickets_completados_lista:
                        st.info(
                            "No hay pedidos que coincidan con el filtro seleccionado."
                        )

                    st.markdown(title_with_icon("AGREGAR NOTA", "note", size=17, color="#38bdf8", level="h4"), unsafe_allow_html=True)
                    with st.form(
                        "form_nota_rapida_tickets", clear_on_submit=True
                    ):
                        nueva_nota_txt = st.text_input("Nota:")
                        if (
                            st.form_submit_button(
                                "PUBLICAR", use_container_width=True
                            )
                            and nueva_nota_txt.strip()
                        ):
                            estado_global["notas_tablero"].append(
                                nueva_nota_txt.strip().upper()
                            )
                            disparar_sync()
                            st.toast("Publicado")
                            st.rerun()

                    if tickets_completados_lista:
                        st.markdown("---")
                        st.markdown(title_with_icon("COMPLETADOS", "check_circle", size=17, color="#22c55e", level="h4"), unsafe_allow_html=True)
                        for recibo, ticket_id in tickets_completados_lista:
                            renderizar_bloque_ticket(
                                recibo, ticket_id, completado=True
                            )

                    st.markdown(
                        f'<a href="#ancla-tickets-top" class="fab-pendientes-floating">'
                        f'<span>PENDIENTES</span><span class="fab-badge-count">{total_tickets_pendientes_global}</span>'
                        f'<span class="fab-net-pill"><span id="kds-fab-net-dot" class="fab-net-dot"></span><span id="kds-fab-net-txt">ONLINE</span></span></a>',
                        unsafe_allow_html=True,
                    )
            else:
                st.info("Sin pedidos en este periodo.")

        # SUBPESTAÑA 1B: RUTA
        elif subtab_activa == "RUTA":
            fecha_hoy_rep = ahora_mexico.strftime("%d/%m/%Y")
            st.markdown(
                f'<div class="pro-section-banner"><h3 style="display:flex; align-items:center; margin: 0; font-size: 18px; font-weight: 900; color: #f8fafc;">{svg_icon("truck", size=20, color="#60a5fa")}<span>RUTA DE ENTREGA · {fecha_hoy_rep}</span></h3></div>',
                unsafe_allow_html=True,
            )

            ficha_vinculada_bar = (
                st.session_state.get("pedido_vinculado_ruta")
                or st.session_state.get("popup_pedido_escaner_data")
                or st.session_state.get("pedido_enfocado_escaner")
            )
            if ficha_vinculada_bar:
                col_sc_info, col_sc_ver, col_sc_cam = st.columns([0.42, 0.30, 0.28])
            else:
                col_sc_info, col_sc_cam = st.columns([0.65, 0.35])
            with col_sc_info:
                txt_info_sc = (
                    f"Vinculado: {ficha_vinculada_bar.get('cliente', '')} [{ficha_vinculada_bar.get('codigo', '')}]"
                    if ficha_vinculada_bar
                    else "Escanear para vincular y entregar pedido."
                )
                st.markdown(
                    f"<div style='background:#121827; border-radius:10px; padding:8px 12px; font-size:12px; font-weight:800; color:#bae6fd;'>{txt_info_sc}</div>",
                    unsafe_allow_html=True,
                )
            if ficha_vinculada_bar:
                with col_sc_ver:
                    if st.button(
                        "VER PEDIDO",
                        key="btn_ver_pedido_vinculado_ruta",
                        use_container_width=True,
                    ):
                        mostrar_popup_dueno_pedido_ruta(ficha_vinculada_bar, recibos)
            with col_sc_cam:
                if st.button(
                    "ESCANEAR",
                    key="btn_abrir_camara_ruta",
                    type="primary",
                    use_container_width=True,
                ):
                    abrir_modal_escaner(
                        mode="ENTREGAR", ticket_id="", titulo="ESCANEAR EN RUTA"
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

            ficha_activa_ruta = (
                st.session_state.get("pedido_vinculado_ruta")
                or st.session_state.get("pedido_enfocado_escaner")
            )
            if ficha_activa_ruta:
                renderizar_ficha_pedido_abierto(ficha_activa_ruta, recibos)
            if (
                not st.session_state.get("scanner_modal_config")
                and not st.session_state.get("scanner_dialog_open", False)
            ):
                if st.session_state.pop("abrir_detalle_tras_escaner", False):
                    if ficha_activa_ruta:
                        mostrar_popup_dueno_pedido_ruta(ficha_activa_ruta, recibos)
                elif st.session_state.get("abrir_popup_pedido_escaner", False):
                    ficha_pop = (
                        st.session_state.get("popup_pedido_escaner_data")
                        or ficha_activa_ruta
                    )
                    st.session_state.abrir_popup_pedido_escaner = False
                    if ficha_pop:
                        mostrar_popup_dueno_pedido_ruta(ficha_pop, recibos)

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
                    "Solo pendientes", value=False, key="chk_solo_pend_ruta"
                )

            pedidos_filtrados_ruta = [
                p
                for p in pedidos_configurados
                if (
                    filtro_dia_ruta == "TODOS LOS DÍAS"
                    or p["dia"] == filtro_dia_ruta
                )
                and (
                    filtro_mod_ruta == "AMBOS (RUTA Y LOCAL)"
                    or p["modalidad"] == filtro_mod_ruta
                )
            ]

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
                rk1.markdown(
                    f'<div class="pro-kpi-card"><div class="pro-kpi-value" style="color:#38bdf8;">{entregadas_paradas} / {total_paradas}</div><div class="pro-kpi-label">Entregas Listas</div></div>',
                    unsafe_allow_html=True,
                )
                rk2.markdown(
                    f'<div class="pro-kpi-card"><div class="pro-kpi-value" style="color:#a78bfa;">{paquetes_cargados_ruta} / {paquetes_totales_ruta}</div><div class="pro-kpi-label">En Camioneta</div></div>',
                    unsafe_allow_html=True,
                )
                rk3.markdown(
                    f'<div class="pro-kpi-card"><div class="pro-kpi-value" style="color:#7dd3fc;">{paquetes_por_bajar}</div><div class="pro-kpi-label">Por Entregar</div></div>',
                    unsafe_allow_html=True,
                )
                rk4.markdown(
                    f'<div class="pro-kpi-card"><div class="pro-kpi-value" style="color:#f87171;">{pagos_pend_en_ruta}</div><div class="pro-kpi-label">Pagos Pendientes</div></div>',
                    unsafe_allow_html=True,
                )
                st.progress(
                    entregadas_paradas / total_paradas if total_paradas > 0 else 0
                )

                mapa_pos_manual = {
                    tid: idx
                    for idx, tid in enumerate(
                        estado_global.get("orden_ruta_tickets", [])
                    )
                }
                tid_foco_ruta = (
                    ficha_activa_ruta.get("ticket_id", "")
                    if ficha_activa_ruta
                    else ""
                )
                paradas_ordenadas = sorted(
                    pedidos_filtrados_ruta,
                    key=lambda item: (
                        0 if item["ticket_id"] == tid_foco_ruta else 1,
                        1 if item["entregado"] else 0,
                        mapa_pos_manual.get(
                            item["ticket_id"], 10000 + item["idx_original"]
                        ),
                    ),
                )
                paradas_visibles = (
                    [p for p in paradas_ordenadas if not p["entregado"]]
                    if solo_pend_ruta
                    else paradas_ordenadas
                )
                ids_visibles_ruta = [p["ticket_id"] for p in paradas_visibles]

                for idx_vis, ped in enumerate(paradas_visibles):
                    tid_r = ped["ticket_id"]
                    es_ent = ped["entregado"]
                    es_pag = ped["pagado"]
                    es_foco_stop = bool(tid_foco_ruta) and tid_r == tid_foco_ruta
                    clase_card = (
                        "pro-stop-card focused"
                        if es_foco_stop
                        else ("pro-stop-card done" if es_ent else "pro-stop-card")
                    )
                    clase_num = (
                        "pro-stop-num done" if es_ent else "pro-stop-num"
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
                    badge_cod_ruta = (
                        f'<span class="pro-pill-code">COD: {ped["codigo_cliente"]}</span>'
                        if ped["codigo_cliente"]
                        else ""
                    )
                    badge_pago_ruta = (
                        '<span class="pro-pill-pagado">✓ PAGADO</span>'
                        if es_pag
                        else (
                            f'<span class="pro-pill-abono">RESTAN ${ped["saldo_restante"]:,.2f}</span>'
                            if ped["abonado"] > 0 and ped["monto"] > 0
                            else '<span class="pro-pill-debe">DEBE</span>'
                        )
                    )
                    estilo_cli = (
                        "text-decoration: line-through; color: #94a3b8;"
                        if es_ent
                        else "color: #ffffff;"
                    )
                    st.markdown(
                        f'<div class="{clase_card}">'
                        f'<div style="display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap;">'
                        f'<div><div style="font-size:15.5px; font-weight:900; {estilo_cli}"><span class="{clase_num}">#{idx_vis + 1}</span>{ped["cliente"]}</div>'
                        f'<div style="font-size:11px; font-weight:700; color:#bae6fd; margin-top:3px;">PEDIDO #{ped["folio"]} · {ped["modalidad"]} · CARGA {ped["paquetes_cargados"]}/{ped["paquetes"]} · ENT {ped["paquetes_entregados"]}/{ped["paquetes"]}</div></div>'
                        f'<div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">{badge_cod_ruta}<span class="pro-pill-dia">{ped["dia"]}</span><span class="{clase_paq}">{txt_paq}</span>{badge_pago_ruta}</div>'
                        f'</div></div>',
                        unsafe_allow_html=True,
                    )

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
                        bg_e = "#15803d" if es_ent else "#0077ed"
                        st.markdown(
                            f'<style>div.element-container:has(.{cls_ent}) + div.element-container button {{ background: {bg_e} !important; border: none !important; height: 34px !important; }}</style><div class="ruta-btn-anchor {cls_ent}" data-kds-offline-action="toggle_entrega_ruta" data-kds-offline-target="{tid_r}"></div>',
                            unsafe_allow_html=True,
                        )
                        if st.button(
                            "✓ LISTO" if es_ent else "ENTREGAR",
                            key=f"btn_ruta_ent_{tid_r}",
                            use_container_width=True,
                        ):
                            alternar_entrega_ruta(tid_r)
                            ficha_card_ruta = {
                                "ticket_id": tid_r,
                                "cliente": ped["cliente"],
                                "codigo": ped["codigo_cliente"],
                                "folio": ped["folio"],
                                "dia": ped["dia"],
                                "modalidad": ped["modalidad"],
                                "cargados": ped["paquetes_cargados"],
                                "entregados": ped["paquetes_entregados"],
                                "total_paq": ped["paquetes"],
                            }
                            st.session_state["pedido_vinculado_ruta"] = ficha_card_ruta
                            st.session_state["pedido_enfocado_escaner"] = ficha_card_ruta
                            st.session_state["popup_pedido_escaner_data"] = ficha_card_ruta
                            if es_ent:
                                st.session_state["abrir_detalle_tras_escaner"] = True
                            st.rerun()
                    with c_pay:
                        cls_pag = f"ruta-pag-{tid_r}"
                        bg_p = "#15803d" if es_pag else "#dc2626"
                        st.markdown(
                            f'<style>div.element-container:has(.{cls_pag}) + div.element-container button {{ background: {bg_p} !important; border: none !important; height: 34px !important; }}</style><div class="ruta-btn-anchor {cls_pag}" data-kds-offline-action="toggle_pago_ruta" data-kds-offline-target="{tid_r}"></div>',
                            unsafe_allow_html=True,
                        )
                        if st.button(
                            "✓ PAGADO" if es_pag else "COBRAR",
                            key=f"btn_ruta_pag_{tid_r}",
                            use_container_width=True,
                        ):
                            alternar_pago_ruta(tid_r)
                            st.rerun()
            else:
                st.info("Sin pedidos configurados para esta vista.")

        # SUBPESTAÑA 1C: PAGOS
        elif subtab_activa == "PAGOS":
            if not st.session_state.get("pagos_admin_desbloqueado", False):
                st.markdown(
                    f'<div class="admin-lock-box"><h3 style="display:flex; align-items:center; justify-content:center; margin:0; font-size:17px; font-weight:900; color:#f8fafc;">{svg_icon("lock", size=19, color="#fbbf24")}<span>ACCESO RESTRINGIDO</span></h3></div>',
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
                        if st.form_submit_button(
                            "ENTRAR", use_container_width=True
                        ):
                            if str(pin_ingresado).strip() == str(
                                estado_global.get("pin_admin_pagos", "7031")
                            ).strip():
                                st.session_state.pagos_admin_desbloqueado = True
                                st.toast("Acceso concedido")
                                st.rerun()
                            else:
                                st.error("Contraseña incorrecta.")
            else:
                col_hdr_p1, col_hdr_p2, col_hdr_p3 = st.columns([0.56, 0.22, 0.22])
                with col_hdr_p1:
                    st.markdown(
                        f'<div class="pro-section-banner" style="margin-bottom:8px;"><h3 style="display:flex; align-items:center; margin: 0; font-size: 18px; font-weight: 900; color: #f8fafc;">{svg_icon("card", size=20, color="#60a5fa")}<span>PAGOS Y ABONOS</span></h3></div>',
                        unsafe_allow_html=True,
                    )
                with col_hdr_p2:
                    if st.button(
                        "RECARGAR",
                        key="btn_recargar_pagos_sb",
                        type="primary",
                        use_container_width=True,
                    ):
                        total_sb = sincronizar_adeudos_desde_supabase(estado_global)
                        if total_sb is not None:
                            disparar_sync()
                            st.toast(f"Adeudos sincronizados ({total_sb})")
                            st.rerun()
                        else:
                            st.error("No se pudo conectar a la tabla de pagos en Supabase.")
                with col_hdr_p3:
                    if st.button(
                        "BLOQUEAR",
                        key="btn_bloquear_pagos_admin",
                        use_container_width=True,
                    ):
                        st.session_state.pagos_admin_desbloqueado = False
                        st.rerun()

                if pedidos_para_pagos:
                    pendientes_cobro = [
                        p for p in pedidos_para_pagos if not p["pagado"]
                    ]
                    ya_cobrados = [p for p in pedidos_para_pagos if p["pagado"]]
                    pk1, pk2, pk3 = st.columns(3)
                    pk1.markdown(
                        f'<div class="pro-kpi-card"><div class="pro-kpi-value" style="color:#fca5a5;">{len(pendientes_cobro)}</div><div class="pro-kpi-label">Por Cobrar</div></div>',
                        unsafe_allow_html=True,
                    )
                    pk2.markdown(
                        f'<div class="pro-kpi-card"><div class="pro-kpi-value" style="color:#f87171;">${sum(p["saldo_restante"] for p in pendientes_cobro):,.2f}</div><div class="pro-kpi-label">Saldo Restante</div></div>',
                        unsafe_allow_html=True,
                    )
                    pk3.markdown(
                        f'<div class="pro-kpi-card"><div class="pro-kpi-value" style="color:#22c55e;">${sum(p["abonado"] for p in pedidos_para_pagos):,.2f}</div><div class="pro-kpi-label">Cobrado</div></div>',
                        unsafe_allow_html=True,
                    )

                    if pendientes_cobro:
                        st.markdown(title_with_icon("POR COBRAR", "card", size=17, color="#f87171", level="h4"), unsafe_allow_html=True)
                        for ped_c in pendientes_cobro:
                            tid_c = ped_c["ticket_id"]
                            monto_tot_c = ped_c["monto"]
                            abonado_c = ped_c["abonado"]
                            restante_c = ped_c["saldo_restante"]
                            badge_saldo_html = (
                                f'<span class="pro-pill-debe">RESTAN ${restante_c:,.2f}</span>'
                                if monto_tot_c > 0
                                else '<span class="pro-pill-debe">PAGO PENDIENTE</span>'
                            )
                            st.markdown(
                                f'<div class="pro-debt-card">'
                                f'<div style="display:flex; justify-content:space-between; align-items:center;">'
                                f'<div style="font-size:15px; font-weight:900; color:#f8fafc;">{ped_c["cliente"]}</div>'
                                f'<div style="display:flex; gap:6px;">{badge_saldo_html}<span class="pro-pill-dia">{ped_c["dia"]}</span></div>'
                                f'</div>'
                                f'<div style="font-size:11px; color:#94a3b8; margin-top:4px;">PEDIDO #{ped_c["folio"]} · TOTAL ${monto_tot_c:,.2f} · ABONADO ${abonado_c:,.2f}</div>'
                                f'</div>',
                                unsafe_allow_html=True,
                            )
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
                                if st.button(
                                    "LIQUIDAR TODO",
                                    key=f"btn_cobrar_ok_{tid_c}",
                                    use_container_width=True,
                                ):
                                    if monto_tot_c > 0:
                                        estado_global["abonos_ruta_tickets"][
                                            tid_c
                                        ] = monto_tot_c
                                    alternar_pago_ruta(tid_c)
                                    st.rerun()
                    else:
                        st.success(
                            "¡Todos los pedidos configurados están pagados!"
                        )

                    if ya_cobrados:
                        st.markdown("---")
                        st.markdown(title_with_icon("PAGADOS", "check_circle", size=17, color="#22c55e", level="h4"), unsafe_allow_html=True)
                        for ped_ok in ya_cobrados:
                            tid_ok = ped_ok["ticket_id"]
                            st.markdown(
                                f'<div class="pro-debt-card paid"><div style="display:flex; justify-content:space-between;"><div style="font-size:14px; font-weight:900; color:#e2e8f0;">{ped_ok["cliente"]}</div><span class="pro-pill-pagado">✓ PAGADO</span></div></div>',
                                unsafe_allow_html=True,
                            )
                            if st.button(
                                "DEVOLVER A POR COBRAR",
                                key=f"btn_unpay_{tid_ok}",
                                use_container_width=True,
                            ):
                                alternar_pago_ruta(tid_ok)
                                st.rerun()
                else:
                    st.info("Sin pedidos configurados para control de pagos.")

    # SECCIÓN 2: AJUSTES ORDENADOS CON PESTAÑAS Y SUPABASE
    elif st.session_state.vista_local == "AJUSTES":
        st.markdown(title_with_icon("AJUSTES", "settings", size=20, color="#38bdf8", level="h3"), unsafe_allow_html=True)

        tab_aj_pedido, tab_aj_clientes, tab_aj_tablero, tab_aj_sistema = (
            st.tabs([
                "Nuevo Pedido",
                "Clientes (Supabase)",
                "Tablero y Notas",
                "Sistema y Equipo",
            ])
        )

        # TAB 1: NUEVO PEDIDO CON BUSCADOR QUE AUTORELLENA
        with tab_aj_pedido:
            clientes_base_adj = [
                c
                for c in estado_global.get("clientes_base", [])
                if isinstance(c, dict)
            ]
            col_np_busq, col_np_sync = st.columns([0.74, 0.26])
            with col_np_busq:
                if clientes_base_adj:
                    opciones_cb_manual = ["MANUAL / NUEVO"] + [
                        f"{c.get('codigo', '')} · {c.get('nombre', '')}"
                        for c in clientes_base_adj
                    ]
                    st.selectbox(
                        "Buscar cliente (escribe nombre o código para autorrellenar):",
                        options=opciones_cb_manual,
                        key="sel_cli_manual_form",
                        on_change=aplicar_cliente_frecuente_manual_form_callback,
                    )
                else:
                    st.info("Aún no hay clientes cargados desde Supabase.")
            with col_np_sync:
                st.markdown(
                    "<div style='height:28px;'></div>", unsafe_allow_html=True
                )
                if st.button(
                    "SINCRONIZAR SUPABASE",
                    key="btn_sync_sb_manual",
                    use_container_width=True,
                ):
                    estado_global["clientes_base"] = (
                        cargar_clientes_permanentes_disco(
                            estado_global.get("clientes_base", [])
                        )
                    )
                    disparar_sync(guardar_disco=False)
                    st.toast("Clientes actualizados desde Supabase")
                    st.rerun()

            with st.form("form_pedido_manual_ajustes", clear_on_submit=True):
                c_cod_m, c_nom_m = st.columns([0.32, 0.68])
                with c_cod_m:
                    cod_cli_man = st.text_input(
                        "Código:",
                        key="inp_cod_manual_t",
                        placeholder="Ej. CLI01",
                    )
                with c_nom_m:
                    cliente_man_txt = st.text_input(
                        "Cliente:",
                        key="inp_cli_manual_t",
                        placeholder="Nombre del cliente",
                    )

                dias_act_form = estado_global.get(
                    "dias_entrega_activos", ["MIÉRCOLES", "JUEVES", "VIERNES"]
                )
                c_d_man, c_m_man = st.columns(2)
                with c_d_man:
                    dia_man_sel = st.selectbox(
                        "Día de entrega:",
                        options=dias_act_form,
                        key="sel_dia_manual_t",
                    )
                with c_m_man:
                    mod_man_sel = st.selectbox(
                        "Modalidad:",
                        options=["PEDIDO EN RUTA", "PASAR A RECOGER"],
                        key="sel_mod_manual_t",
                    )

                c_paq_m, c_tot_m = st.columns(2)
                with c_paq_m:
                    paq_man_num = st.number_input(
                        "Paquetes:", min_value=1, max_value=50, value=1, step=1
                    )
                with c_tot_m:
                    monto_man_num = st.number_input(
                        "Total $ (opcional):",
                        min_value=0.0,
                        value=0.0,
                        step=50.0,
                        format="%.2f",
                    )

                nota_man_txt = st.text_input("Nota (opcional):")
                productos_man_txt = st.text_area(
                    "Artículos (1 por línea):",
                    placeholder="3 CACAHUATE ESPAÑOL\n2 PAPA SALADA\n1 GOMITA ENCHILADA",
                    height=115,
                )

                if st.form_submit_button(
                    "CREAR PEDIDO", use_container_width=True
                ):
                    items_parseados = parsear_lineas_productos_manuales(
                        productos_man_txt
                    )
                    cod_m_clean = cod_cli_man.strip().upper()
                    nom_m_clean = cliente_man_txt.strip().upper()

                    if cod_m_clean and nom_m_clean:
                        dueno_m = buscar_cliente_en_base(codigo=cod_m_clean)
                        if dueno_m and dueno_m["nombre"] != nom_m_clean:
                            st.error(
                                f"El código {cod_m_clean} ya es exclusivo de {dueno_m['nombre']}."
                            )
                            st.stop()

                    if not nom_m_clean:
                        st.error("Escribe el nombre del cliente.")
                    elif not items_parseados:
                        st.error("Agrega al menos un artículo al pedido.")
                    else:

                        ahora_utc_m = datetime.now(timezone.utc)
                        nuevo_id_m = f"MAN_{int(time.time() * 1000)}"
                        folio_m = (
                            f"M-{len(estado_global['tickets_manuales']) + 1:02d}"
                        )
                        estado_global["tickets_manuales"].append({
                            "id": nuevo_id_m,
                            "receipt_number": folio_m,
                            "created_at": ahora_utc_m.isoformat(),
                            "receipt_date": ahora_utc_m.isoformat(),
                            "customer_name": nom_m_clean,
                            "note": nota_man_txt.strip().upper(),
                            "total_money": float(monto_man_num),
                            "line_items": items_parseados,
                            "es_manual": True,
                        })
                        estado_global["titulos_personalizados_tickets"][
                            nuevo_id_m
                        ] = nom_m_clean
                        if cod_m_clean:
                            estado_global["codigos_clientes_tickets"][
                                nuevo_id_m
                            ] = cod_m_clean
                        estado_global["dias_entrega_tickets"][nuevo_id_m] = (
                            dia_man_sel
                        )
                        estado_global["tipos_entrega_tickets"][nuevo_id_m] = (
                            mod_man_sel
                        )
                        estado_global["paquetes_tickets"][nuevo_id_m] = int(
                            paq_man_num
                        )
                        if float(monto_man_num) > 0:
                            estado_global["montos_manuales_tickets"][
                                nuevo_id_m
                            ] = float(monto_man_num)
                        if nota_man_txt.strip():
                            estado_global["notas_personalizadas_tickets"][
                                nuevo_id_m
                            ] = nota_man_txt.strip().upper()
                        estado_global["descartar_celebracion"] = False
                        estado_global["descartar_celebracion_tickets"] = False
                        disparar_sync()
                        st.toast(f"Pedido {folio_m} para {nom_m_clean} creado")
                        st.rerun()

        # TAB 2: CLIENTES EN SUPABASE
        with tab_aj_clientes:
            col_sb1, col_sb2, col_sb3 = st.columns([0.50, 0.25, 0.25])
            with col_sb1:
                st.markdown(title_with_icon("CLIENTES EN SUPABASE", "users", size=17, color="#38bdf8", level="h4"), unsafe_allow_html=True)
            with col_sb2:
                if st.button("REFRESCAR", key="btn_refrescar_sb_tab", type="primary", use_container_width=True):
                    res_sb = cargar_clientes_supabase()
                    if res_sb is not None:
                        estado_global["clientes_base"] = sorted(res_sb, key=lambda x: x.get("nombre", ""))
                        guardar_clientes_permanentes_disco(estado_global["clientes_base"])
                        disparar_sync(guardar_disco=False)
                        st.toast(f"{len(res_sb)} clientes cargados")
                        st.rerun()
                    else:
                        st.error("No se pudo leer de Supabase. Usa PROBAR.")
            with col_sb3:
                if st.button("PROBAR", key="btn_probar_sb_tab", use_container_width=True):
                    url_test = f"{SUPABASE_URL}/rest/v1/{SUPABASE_TABLE}?select=*"
                    try:
                        r_test = requests.get(url_test, headers=HEADERS_SUPABASE, timeout=5)
                        st.write("HTTP:", r_test.status_code)
                        st.write("Respuesta:", r_test.text[:800])
                    except Exception as e:
                        st.error(f"Error: {e}")

            col_cb_form, col_cb_lista = st.columns([0.40, 0.60])

            with col_cb_form:
                cod_edit = st.session_state.get("cliente_editando_codigo")
                cli_edit_obj = buscar_cliente_en_base(codigo=cod_edit) if cod_edit else None
                st.markdown(f"**{'Editar Cliente (' + cod_edit + ')' if cli_edit_obj else 'Agregar Nuevo Cliente'}**")
                dias_act_cli = estado_global.get("dias_entrega_activos", ["MIÉRCOLES", "JUEVES", "VIERNES"])
                opciones_dia_cli = [""] + dias_act_cli
                dia_val_def = cli_edit_obj.get("dia_habitual", "") if cli_edit_obj else ""
                idx_dia_def = opciones_dia_cli.index(dia_val_def) if dia_val_def in opciones_dia_cli else 0
                opciones_mod_cli = ["PEDIDO EN RUTA", "PASAR A RECOGER"]
                mod_val_def = cli_edit_obj.get("modalidad_habitual", "PEDIDO EN RUTA") if cli_edit_obj else "PEDIDO EN RUTA"
                idx_mod_def = opciones_mod_cli.index(mod_val_def) if mod_val_def in opciones_mod_cli else 0

                with st.form("form_cli_supabase_tab", clear_on_submit=True):
                    f_cod = st.text_input("Código:", value=cli_edit_obj.get("codigo", "") if cli_edit_obj else "", placeholder="Ej. CLI01")
                    f_nom = st.text_input("Nombre:", value=cli_edit_obj.get("nombre", "") if cli_edit_obj else "", placeholder="Nombre del cliente")
                    f_dia = st.selectbox("Día habitual:", options=opciones_dia_cli, index=idx_dia_def)
                    f_mod = st.selectbox("Modalidad:", options=opciones_mod_cli, index=idx_mod_def)
                    if st.form_submit_button("GUARDAR EN SUPABASE", use_container_width=True):
                        ok, msg = guardar_cliente_en_base(f_cod, f_nom, dia_habitual=f_dia, modalidad_habitual=f_mod, codigo_anterior=cod_edit)
                        if ok:
                            st.session_state.cliente_editando_codigo = None
                            st.success(msg)
                            st.rerun()
                        else:
                            st.error(msg)
                if cli_edit_obj and st.button("CANCELAR EDICIÓN", key="btn_cancel_edit_cli", use_container_width=True):
                    st.session_state.cliente_editando_codigo = None
                    st.rerun()

            with col_cb_lista:
                busq_cli = st.text_input("Filtrar lista:", value="", placeholder="Buscar código o nombre...", key="inp_filtro_cli_sb").strip().upper()
                lista_clientes_sb = [c for c in estado_global.get("clientes_base", []) if isinstance(c, dict)]
                if busq_cli:
                    lista_clientes_sb = [c for c in lista_clientes_sb if busq_cli in c.get("codigo", "").upper() or busq_cli in c.get("nombre", "").upper()]
                st.caption(f"Mostrando {len(lista_clientes_sb)} clientes")
                if lista_clientes_sb:
                    for c_item in lista_clientes_sb:
                        c_cod = c_item.get("codigo", "")
                        c_nom = c_item.get("nombre", "")
                        c_dia = c_item.get("dia_habitual", "") or "SIN DÍA"
                        c_mod = c_item.get("modalidad_habitual", "PEDIDO EN RUTA")
                        st.markdown(f"<div style='background:#121827; padding:8px 12px; border-radius:10px; margin-bottom:4px;'><span style='color:#38bdf8; font-weight:900; font-family:JetBrains Mono, monospace;'>{c_cod}</span> <span style='color:#ffffff; font-weight:800;'>{c_nom}</span><div style='font-size:10.5px; color:#94a3b8; margin-top:2px;'>{c_dia} · {c_mod}</div></div>", unsafe_allow_html=True)
                        cc_e, cc_p, cc_d = st.columns(3)
                        with cc_e:
                            if st.button("EDITAR", key=f"btn_edit_cli_{c_cod}", use_container_width=True):
                                st.session_state.cliente_editando_codigo = c_cod
                                st.rerun()
                        with cc_p:
                            if st.button("ETIQUETA", key=f"btn_print_cli_{c_cod}", use_container_width=True):
                                st.session_state.print_modal_abierto = True
                                mostrar_popup_etiqueta_bluetooth(
                                    ticket_id=f"CLI_{c_cod}",
                                    cliente=c_nom,
                                    codigo_cli=c_cod,
                                    folio=c_cod,
                                    dia=c_dia,
                                    modalidad=c_mod,
                                    num_paquetes=1,
                                    nota_cliente="",
                                    hora_ticket=ahora_mexico.strftime("%I:%M %p"),
                                    line_items=[],
                                )
                        with cc_d:
                            if st.button("ELIMINAR", key=f"btn_del_cli_{c_cod}", use_container_width=True):
                                eliminar_cliente_de_base(c_cod)
                                st.toast(f"Cliente {c_cod} eliminado")
                                st.rerun()
                else:
                    st.info("Sin clientes para mostrar. Presiona REFRESCAR o PROBAR.")

        # TAB 3: TABLERO Y NOTAS
        with tab_aj_tablero:
            c_tb1, c_tb2 = st.columns([0.50, 0.50])
            with c_tb1:
                st.markdown(title_with_icon("PRODUCTO DIRECTO EN TABLERO", "box", size=17, color="#38bdf8", level="h4"), unsafe_allow_html=True)
                with st.form("form_manual", clear_on_submit=True):
                    prod_manual = st.text_input("Producto:")
                    cant_manual = st.number_input(
                        "Cantidad:", min_value=1, value=1, step=1
                    )
                    es_infinito = st.checkbox("Modo Infinito (∞)")
                    es_urgente_nuevo = st.checkbox("Marcar Urgente")
                    if (
                        st.form_submit_button(
                            "AGREGAR", use_container_width=True
                        )
                        and prod_manual.strip()
                    ):
                        nombre_clean = prod_manual.strip().upper()
                        actual_data = estado_global[
                            "productos_manuales_global"
                        ].get(nombre_clean)
                        cant_prev = (
                            actual_data.get("cantidad", 0)
                            if isinstance(actual_data, dict)
                            else (actual_data or 0)
                        )
                        inf_prev = (
                            actual_data.get("infinito", False)
                            if isinstance(actual_data, dict)
                            else False
                        )
                        urg_prev = (
                            actual_data.get("urgente", False)
                            if isinstance(actual_data, dict)
                            else False
                        )
                        nuevo_urgente = es_urgente_nuevo or urg_prev
                        estado_global["productos_manuales_global"][
                            nombre_clean
                        ] = {
                            "cantidad": 1
                            if (es_infinito or inf_prev)
                            else (cant_prev + int(cant_manual)),
                            "infinito": es_infinito or inf_prev,
                            "urgente": nuevo_urgente,
                        }
                        estado_global["tiempos_creacion_manual"][
                            nombre_clean
                        ] = time.time()
                        if nuevo_urgente:
                            estado_global["urgentes_activos"].add(nombre_clean)
                        estado_global["completados"].discard(nombre_clean)
                        estado_global["descartar_celebracion"] = False
                        disparar_sync()
                        st.toast(f"{nombre_clean} agregado")
                        st.rerun()

                st.markdown(title_with_icon("NOTAS ACTIVAS", "note", size=17, color="#38bdf8", level="h4"), unsafe_allow_html=True)
                if notas_filtradas:
                    for idx_n, texto_n in enumerate(
                        estado_global["notas_tablero"]
                    ):
                        if texto_n.strip():
                            cn1, cn2 = st.columns([0.80, 0.20])
                            with cn1:
                                st.markdown(
                                    f"<div style='background:#121827; padding:6px 10px; border-radius:8px; color:#f8fafc; font-weight:800; font-size:12px;'>{texto_n}</div>",
                                    unsafe_allow_html=True,
                                )
                            with cn2:
                                if st.button(
                                    "ELIMINAR",
                                    key=f"del_nota_{idx_n}",
                                    use_container_width=True,
                                ):
                                    estado_global["notas_tablero"].pop(idx_n)
                                    disparar_sync()
                                    st.rerun()
                else:
                    st.info("Sin notas activas.")

            with c_tb2:
                st.markdown(title_with_icon("DÍAS DE ENTREGA ACTIVOS", "calendar", size=17, color="#38bdf8", level="h4"), unsafe_allow_html=True)
                dias_act_actuales = estado_global.get(
                    "dias_entrega_activos", ["MIÉRCOLES", "JUEVES", "VIERNES"]
                )
                cols_d1 = st.columns(4)
                cols_d2 = st.columns(3)
                for idx_d, nombre_d in enumerate(TODOS_LOS_DIAS_SEMANA):
                    with (cols_d1[idx_d] if idx_d < 4 else cols_d2[idx_d - 4]):
                        st.checkbox(
                            ABREV_DIAS[nombre_d],
                            value=(nombre_d in dias_act_actuales),
                            key=f"chk_dia_activo_{nombre_d}",
                            on_change=toggle_dia_activo_callback,
                            args=(nombre_d,),
                        )

                st.markdown(title_with_icon("COLUMNAS EN TABLERO", "grid", size=17, color="#38bdf8", level="h4"), unsafe_allow_html=True)
                cols_seleccionadas = st.slider(
                    "Columnas:",
                    min_value=1,
                    max_value=6,
                    value=int(estado_global["num_columnas"]),
                )
                if cols_seleccionadas != estado_global["num_columnas"]:
                    estado_global["num_columnas"] = cols_seleccionadas
                    config_guardada["num_columnas"] = cols_seleccionadas
                    guardar_configuracion_sistema(config_guardada)
                    disparar_sync(guardar_disco=False)
                    st.rerun()

                st.markdown(title_with_icon("SONIDO NUEVO PEDIDO", "bell", size=17, color="#38bdf8", level="h4"), unsafe_allow_html=True)
                st.checkbox(
                    "Sonar alerta en nueva orden",
                    value=estado_global.get("sonido_nuevo_ticket", True),
                    key="chk_sonido_nuevo_ticket",
                    on_change=toggle_sonido_callback,
                )

        # TAB 4: SISTEMA Y EQUIPO
        with tab_aj_sistema:
            c_s1, c_s2 = st.columns([0.45, 0.55])
            with c_s1:
                st.markdown(title_with_icon("PIN PAGOS", "lock", size=17, color="#fbbf24", level="h4"), unsafe_allow_html=True)
                with st.form("form_cambiar_pin_pagos", clear_on_submit=True):
                    nuevo_pin_val = st.text_input(
                        "Nuevo PIN:", type="password", placeholder="••••"
                    )
                    if st.form_submit_button(
                        "ACTUALIZAR PIN", use_container_width=True
                    ):
                        pin_clean = str(nuevo_pin_val).strip()
                        if len(pin_clean) >= 4:
                            estado_global["pin_admin_pagos"] = pin_clean
                            config_guardada["pin_admin_pagos"] = pin_clean
                            guardar_configuracion_sistema(config_guardada)
                            st.session_state.pagos_admin_desbloqueado = False
                            st.toast("PIN actualizado")
                            st.rerun()
                        else:
                            st.error("Mínimo 4 caracteres.")

                st.markdown(title_with_icon("PIN ACCESO QR", "lock", size=17, color="#38bdf8", level="h4"), unsafe_allow_html=True)
                with st.form("form_cambiar_pin_qr", clear_on_submit=True):
                    nuevo_pin_qr = st.text_input(
                        "Nuevo PIN QR (actual: configurable):", type="password", placeholder="••••"
                    )
                    if st.form_submit_button(
                        "ACTUALIZAR PIN QR", use_container_width=True
                    ):
                        pin_qr_clean = str(nuevo_pin_qr).strip()
                        if len(pin_qr_clean) >= 4:
                            estado_global["pin_acceso_qr"] = pin_qr_clean
                            config_guardada["pin_acceso_qr"] = pin_qr_clean
                            guardar_configuracion_sistema(config_guardada)
                            st.toast("PIN de acceso QR actualizado")
                            st.rerun()
                        else:
                            st.error("Mínimo 4 caracteres.")

                st.markdown(title_with_icon("ACCIONES", "trash", size=17, color="#f87171", level="h4"), unsafe_allow_html=True)
                st.markdown(
                    '<div class="btn-ajustes-azul-anchor"></div>',
                    unsafe_allow_html=True,
                )
                if st.button("BORRAR TODO", use_container_width=True):
                    borrar_todo()
                    st.rerun()
                st.markdown(
                    "<div style='height: 6px;'></div>", unsafe_allow_html=True
                )
                st.markdown(
                    '<div class="btn-ajustes-azul-anchor"></div>',
                    unsafe_allow_html=True,
                )
                if st.button("RESTAURAR", use_container_width=True):
                    restaurar_estado()
                    st.rerun()

            with c_s2:
                st.markdown(title_with_icon("COLABORADORES", "users", size=17, color="#38bdf8", level="h4"), unsafe_allow_html=True)
                with st.form("form_colaboradores"):
                    nuevos_nombres = []
                    cols_c = st.columns(3)
                    for i in range(st.session_state.num_campos_colab):
                        valor_actual = (
                            estado_global["colaboradores"][i]
                            if i < len(estado_global["colaboradores"])
                            else ""
                        )
                        with cols_c[i % 3]:
                            nombre_input = st.text_input(
                                f"Colaborador {i + 1}",
                                value=valor_actual,
                                key=f"colab_input_{i}",
                            )
                            if nombre_input.strip():
                                nuevos_nombres.append(
                                    nombre_input.strip().upper()
                                )
                    b1, b2 = st.columns(2)
                    with b1:
                        if st.form_submit_button(
                            "GUARDAR EQUIPO", use_container_width=True
                        ):
                            estado_global["colaboradores"] = nuevos_nombres
                            config_guardada["colaboradores"] = nuevos_nombres
                            guardar_configuracion_sistema(config_guardada)
                            disparar_sync(guardar_disco=False)
                            st.toast("Guardado")
                            st.rerun()
                    with b2:
                        if st.form_submit_button(
                            "+ AGREGAR ESPACIO", use_container_width=True
                        ):
                            st.session_state.num_campos_colab += 3
                            st.rerun()

    # SECCIÓN 3: TABLERO DE PRODUCCIÓN
    else:
        if conteo_productos:
            todos_terminados = (piezas_pendientes == 0) and (
                len(conteo_productos) > 0
            )
            if todos_terminados and not estado_global.get(
                "descartar_celebracion", False
            ):
                st.markdown(
                    '<div class="full-screen-celebracion">'
                    '<h2 style="color: #facc15; font-weight: 900; font-size: 20px; margin: 0 0 6px 0;">¡PRODUCCIÓN COMPLETADA!</h2>'
                    '<p style="color: #e2e8f0; font-weight: 700; font-size: 13.5px; margin: 0;">Todo el trabajo de hoy ha sido terminado.</p>'
                    '</div>',
                    unsafe_allow_html=True,
                )
                if st.button(
                    "VER TABLERO", use_container_width=True, type="primary"
                ):
                    estado_global["descartar_celebracion"] = True
                    disparar_sync()
                    st.rerun()
            else:
                pendientes_tablero = sorted(
                    [
                        (p, c)
                        for p, c in conteo_productos.items()
                        if p not in estado_global["completados"]
                    ],
                    key=lambda item: (
                        0 if item[0] in urgentes_activos else 1,
                        normalizar_texto_orden(item[0]),
                    ),
                )
                terminados_tablero = sorted(
                    [
                        (p, c)
                        for p, c in conteo_productos.items()
                        if p in estado_global["completados"]
                    ],
                    key=lambda item: normalizar_texto_orden(item[0]),
                )

                def renderizar_grid_tablero(lista_items):
                    num_cols = int(estado_global["num_columnas"])
                    cols = st.columns(num_cols)
                    for i, (prod, cant_total) in enumerate(lista_items):
                        col_actual = cols[i % num_cols]
                        es_completado = prod in estado_global["completados"]
                        es_infinito = prod in infinitos_activos
                        es_urgente = prod in urgentes_activos
                        colab_asignado = estado_global[
                            "asignaciones_productos"
                        ].get(prod)
                        tiempo_creacion = estado_global[
                            "tiempos_creacion_manual"
                        ].get(prod, 0)
                        es_nuevo_azul = (
                            ahora_epoch - tiempo_creacion < 30
                        ) and not es_completado

                        cant_terminada_prev = (
                            estado_global["cantidades_al_completar"].get(prod, 0)
                            if (not es_completado and not es_infinito)
                            else 0
                        )
                        cant_mostrar = (
                            "∞"
                            if es_infinito
                            else (
                                cant_total
                                if es_completado
                                else max(0, cant_total - cant_terminada_prev)
                            )
                        )
                        if es_completado:
                            clase_tarjeta, texto_boton_estado = (
                                "card-master-completado",
                                "✓ LISTO",
                            )
                        elif es_nuevo_azul:
                            clase_tarjeta, texto_boton_estado = (
                                "card-master-nuevo-azul anim-azul-nuevo",
                                "TERMINAR",
                            )
                        elif es_urgente:
                            clase_tarjeta, texto_boton_estado = (
                                "card-master-urgente",
                                "TERMINAR",
                            )
                        elif colab_asignado:
                            clase_tarjeta, texto_boton_estado = (
                                "card-master-asignado",
                                "TERMINAR",
                            )
                        else:
                            clase_tarjeta, texto_boton_estado = (
                                "card-master-pendiente",
                                "TERMINAR",
                            )

                        html_colab_asignado = (
                            f'<div class="colab-asignado-txt">{colab_asignado}</div>'
                            if colab_asignado
                            else ""
                        )
                        html_badge_terminado_corner = (
                            f'<div style="font-size: 10px; font-weight: 900; color: #ffffff; background: rgba(255, 255, 255, 0.25); backdrop-filter: blur(6px); -webkit-backdrop-filter: blur(6px); border: 1px solid rgba(255, 255, 255, 0.35); padding: 1px 7px; border-radius: 6px; margin-top: 2px; text-align: right; display: inline-block;">{cant_terminada_prev} listo</div>'
                            if cant_terminada_prev > 0
                            else ""
                        )
                        with col_actual:
                            st.markdown(
                                f'<div class="card-master-container {clase_tarjeta}"><div class="card-content-top"><div class="card-master-title" title="{prod}">{prod}</div><div style="display:flex; flex-direction:column; align-items:flex-end; justify-content:center;"><div class="card-master-num">{cant_mostrar}</div>{html_badge_terminado_corner}</div></div>{html_colab_asignado}</div>',
                                unsafe_allow_html=True,
                            )
                            c_btn1, c_btn2 = st.columns([0.48, 0.52])
                            with c_btn1:
                                st.markdown(
                                    '<div class="tablero-estado-btn-anchor"></div>',
                                    unsafe_allow_html=True,
                                )
                                if st.button(
                                    texto_boton_estado,
                                    key=f"btn_prod_{prod}",
                                    use_container_width=True,
                                ):
                                    alternar_estado(prod, cant_mostrar)
                                    st.rerun()
                            with c_btn2:
                                opciones_colab = ["NINGUNO"] + estado_global[
                                    "colaboradores"
                                ]
                                if (
                                    colab_asignado
                                    and colab_asignado not in opciones_colab
                                ):
                                    opciones_colab.append(colab_asignado)
                                st.selectbox(
                                    f"Asignar {prod}",
                                    options=opciones_colab,
                                    index=opciones_colab.index(colab_asignado)
                                    if colab_asignado in opciones_colab
                                    else 0,
                                    key=f"select_asignar_{prod}",
                                    label_visibility="collapsed",
                                    on_change=asignar_colaborador_callback,
                                    args=(prod,),
                                )
                            st.markdown(
                                "<div style='margin-bottom: 6px;'></div>",
                                unsafe_allow_html=True,
                            )

                if pendientes_tablero:
                    renderizar_grid_tablero(pendientes_tablero)

                if terminados_tablero:
                    st.markdown(
                        '<div style="display: flex; align-items: center; gap: 10px; margin: 18px 0 10px 0;">'
                        '<div style="flex: 1; border-top: 2px dotted #15803d;"></div>'
                        f'<span style="font-size: 12px; font-weight: 900; color: #22c55e; letter-spacing: 0.8px;">TERMINADOS ({len(terminados_tablero)})</span>'
                        '<div style="flex: 1; border-top: 2px dotted #15803d;"></div>'
                        '</div>',
                        unsafe_allow_html=True,
                    )
                    renderizar_grid_tablero(terminados_tablero)
        else:
            st.markdown(
                '<div style="text-align: center; padding: 30px 10px; color: #6b7280;"><h4 style="font-weight: 800; font-size: 14px; letter-spacing: 1px;">SIN ÓRDENES PENDIENTES</h4></div>',
                unsafe_allow_html=True,
            )

    st.markdown(
        f'<div class="footer-piezas-bar">PIEZAS PROCESADAS HOY:<span class="num-tag">{piezas_completadas} / {piezas_totales}</span></div>',
        unsafe_allow_html=True,
    )


@st.fragment(run_every=5)
def vigilar_cambios_silencioso():
    # No interrumpir si hay un modal abierto
    if st.session_state.get("scanner_modal_config") or st.session_state.get("print_modal_abierto"):
        return

    # 1. Cambios internos (notas, manuales, completados, pagos, clientes, ajustes)
    if estado_global["version_sync"] != st.session_state.ultima_version_vista:
        st.session_state.ultima_version_vista = estado_global["version_sync"]
        st.rerun()

    # 2. Pedidos nuevos que lleguen desde Loyverse
    recibos_check = obtener_recibos_hoy()
    ids_check = {obtener_clave_unica_ticket(r, i) for i, r in enumerate(recibos_check)}
    if estado_global["ids_recibos_conocidos"] is not None and ids_check != estado_global["ids_recibos_conocidos"]:
        st.rerun()


renderizar_aplicacion()
vigilar_cambios_silencioso()