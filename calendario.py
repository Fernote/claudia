"""
calendario.py - Reuniones de Google Calendar para Claudia.

Fuentes (en orden de prioridad):
 1. Google Calendar API oficial (OAuth, solo lectura): credenciales_google.json
 (cliente "App de escritorio") + token_google.json (en la carpeta de Claudia), que crea
 conectar_calendario.bat (funcion autorizar()). El token se renueva solo.
 2. Web app de Apps Script (config "calendario_api").
 3. "Direccion secreta en formato iCal" (URL .ics).

Configuracion de 2 y 3 en config.json (carpeta de Claudia):
 "calendario_ics": "https://calendar.google.com/calendar/ical/.../basic.ics"
 (o una lista de URLs; tambien se acepta una ruta local a un archivo .ics)

Funciones:
 reuniones(dia='hoy', desde_ahora=False) -> lista de dict
 {inicio, fin (datetime con zona America/Santiago, o date si es todo el dia),
 hora_inicio 'HH:MM', hora_fin 'HH:MM', titulo, todo_el_dia, meet, ubicacion}
 dia: 'hoy' | 'mañana'/'manana' | 'pasado mañana' | date | datetime | 'AAAA-MM-DD' | 'DD-MM[-AAAA]'
 proxima_reunion() -> dict o None (proxima con hora, de hoy en adelante, hasta 14 dias)
 resumen_hablado(dia='hoy') -> texto corto en espanol
 proxima_hablada() -> texto corto en espanol
"""
import datetime as dt
import hashlib
import json
import os
import re
import threading
import time
from zoneinfo import ZoneInfo

import secretos                     # 25-11: tokens y credenciales de Google cifrados con DPAPI

CARPETA = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(CARPETA, "config.json")
CACHE_DIR = os.path.join(CARPETA, "tmp")
CACHE_SEG = 300  # 5 minutos
ZONA = ZoneInfo("America/Santiago")

# 28-10 ("sin consola"): se conecta por voz ("Claude, conecta mi calendario") o en el menú Avanzado
INSTRUCCIONES = ("Aún no tengo tu calendario. Dime: Claude, conecta mi calendario, y te abro Google para "
                 "darle permiso.")
INSTRUCCIONES_VENCIDO = ("Tu conexión con Google Calendar venció o se revocó. Dime: Claude, conecta mi calendario, "
                         "y lo conectamos de nuevo.")

# Google Calendar API oficial (OAuth, solo lectura)
CRED_GOOGLE = os.path.join(CARPETA, "credenciales_google.json")   # cliente OAuth "App de escritorio"
TOKEN_GOOGLE = os.path.join(CARPETA, "token_google.json")
SCOPES_GOOGLE = ["https://www.googleapis.com/auth/calendar.readonly"]
# 29-10 (agendar.py): permiso APARTE para crear/mover/borrar eventos de Claude. Otro token: la lectura no cambia.
TOKEN_ESCRITURA = os.path.join(CARPETA, "token_google_escritura.json")
SCOPES_ESCRITURA = ["https://www.googleapis.com/auth/calendar.events"]

_RE_MEET = re.compile(r"https://meet\.google\.com/[a-z0-9\-]+", re.I)
_RE_LINK = re.compile(r"https://[^\s<>\"']*(zoom\.us|teams\.microsoft\.com|teams\.live\.com)[^\s<>\"']*", re.I)
# 30-10 (reuniones.py, "únete a la reu"): TODOS los enlaces de videollamada del evento (Meet, Teams, Zoom), no solo uno
_RE_ENLACES = re.compile(r"https://(?:meet\.google\.com/[a-z0-9\-]+(?:\?[^\s<>\"']*)?|"
                         r"(?:[a-z0-9\-]+\.)*(?:zoom\.us|teams\.microsoft\.com|teams\.live\.com)/[^\s<>\"']*)", re.I)


def _todos_enlaces(*textos, primeros=()):
    """Enlaces de videollamada (sin repetir, máx. 6): primero los de la conferencia del evento, luego los del texto
 (ubicación, descripción; el HTML de la descripción trae &amp;)."""
    import html
    out = []
    lista = [u for u in primeros if u]
    for t in textos:
        lista += [m.group(0) for m in _RE_ENLACES.finditer(html.unescape(str(t or "")))]
    for u in lista:
        u = u.rstrip(".,;)]}")
        if u and u not in out:
            out.append(u)
    return out[:6]


# 20-11 (calendario del PC, "resumen de qué se va a hablar"): descripción del evento en texto plano (la de Google viene
# en HTML) y asistentes con nombre y respuesta. Solo se MUESTRAN (dato no confiable: nunca se ejecuta nada de ahí).
DESCRIPCION_MAX = 1500


def _descripcion(t):
    import html
    t = str(t or "")
    t = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>", "\n", t)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    lineas = []
    for l in t.splitlines():
        l = re.sub(r"[ \t ]+", " ", l).strip()
        if l or (lineas and lineas[-1]):
            lineas.append(l)
    return "\n".join(lineas).strip()[:DESCRIPCION_MAX]


def _asistentes_google(it):
    out = []
    for a in it.get("attendees", []) or []:
        if a.get("self") or a.get("resource"):
            continue
        out.append({"nombre": str(a.get("displayName") or "")[:80], "email": str(a.get("email") or "")[:120],
                    "respuesta": str(a.get("responseStatus") or "")[:20], "organizador": bool(a.get("organizer"))})
    return out[:30]


# ---------------------------------------------------------------- carga
def _urls():
    try:
        with open(CONFIG, encoding="utf-8") as f:
            v = json.load(f).get("calendario_ics")
    except Exception:
        return []
    if not v:
        return []
    return [v] if isinstance(v, str) else [u for u in v if u]


def _descargar(url):
    """Contenido del .ics (bytes), con cache de 5 minutos en tmp\\ de Claudia."""
    if os.path.exists(url):
        with open(url, "rb") as f:
            return f.read()
    os.makedirs(CACHE_DIR, exist_ok=True)
    ruta = os.path.join(CACHE_DIR, "cal_" + hashlib.sha1(url.encode()).hexdigest()[:12] + ".ics")
    if os.path.exists(ruta) and time.time() - os.path.getmtime(ruta) < CACHE_SEG:
        with open(ruta, "rb") as f:
            return f.read()
    import requests
    try:
        r = requests.get(url, timeout=15)
        r.raise_for_status()
        with open(ruta, "wb") as f:
            f.write(r.content)
        return r.content
    except Exception:
        if os.path.exists(ruta):  # sin internet: usar la copia vieja
            with open(ruta, "rb") as f:
                return f.read()
        raise


def _calendarios(urls=None):
    import icalendar
    cals = []
    for u in (urls or _urls()):
        try:
            cals.append(icalendar.Calendar.from_ical(_descargar(u)))
        except Exception:
            pass
    return cals


# ---------------------------------------------------------------- fechas
def _hoy():
    return dt.datetime.now(ZONA).date()


HORA_FIN_MADRUGADA = 5   # antes de esta hora, "mañana" es el día que empieza al despertar (no el siguiente)


def _madrugada():
    return dt.datetime.now(ZONA).hour < HORA_FIN_MADRUGADA


def _a_fecha(dia):
    if dia is None:
        return _hoy()
    if isinstance(dia, dt.datetime):
        return dia.astimezone(ZONA).date() if dia.tzinfo else dia.date()
    if isinstance(dia, dt.date):
        return dia
    t = str(dia).strip().lower()
    t = t.replace("ñ", "n").replace("á", "a").replace("é", "e").replace("í", "i").replace("ó", "o").replace("ú", "u")
    if t in ("", "hoy"):
        return _hoy()
    if t == "manana":
        return _hoy() + dt.timedelta(days=0 if _madrugada() else 1)
    if t in ("pasado manana", "pasadomanana"):
        return _hoy() + dt.timedelta(days=1 if _madrugada() else 2)
    if t == "ayer":
        return _hoy() - dt.timedelta(days=1)
    dias = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
    t2 = t.replace("el ", "").replace("este ", "").replace("proximo ", "")
    if t2 in dias:
        delta = (dias.index(t2) - _hoy().weekday()) % 7
        return _hoy() + dt.timedelta(days=delta)
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", t)
    if m:
        return dt.date(int(m[1]), int(m[2]), int(m[3]))
    m = re.fullmatch(r"(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?", t)
    if m:
        a = int(m[3]) if m[3] else _hoy().year
        if a < 100:
            a += 2000
        return dt.date(a, int(m[2]), int(m[1]))
    raise ValueError(f"No entiendo el día: {dia}")


def _a_local(v):
    """datetime/date del .ics -> datetime en hora de Chile (o date si es todo el dia)."""
    if isinstance(v, dt.datetime):
        if v.tzinfo is None:  # hora 'flotante': se asume hora de Chile
            return v.replace(tzinfo=ZONA)
        return v.astimezone(ZONA)
    return v


def _evento(ev):
    ini = _a_local(ev.decoded("DTSTART"))
    if ev.get("DTEND") is not None:
        fin = _a_local(ev.decoded("DTEND"))
    elif ev.get("DURATION") is not None:
        fin = ini + ev.decoded("DURATION")
    else:
        fin = ini + (dt.timedelta(days=1) if not isinstance(ini, dt.datetime) else dt.timedelta(0))
    todo = not isinstance(ini, dt.datetime)
    texto = " ".join(str(ev.get(k, "")) for k in ("LOCATION", "DESCRIPTION", "X-GOOGLE-CONFERENCE", "URL"))
    m = _RE_MEET.search(texto) or _RE_LINK.search(texto)
    return {
        "inicio": ini, "fin": fin,
        "hora_inicio": "" if todo else ini.strftime("%H:%M"),
        "hora_fin": "" if todo else fin.strftime("%H:%M"),
        "titulo": str(ev.get("SUMMARY", "") or "(sin título)").strip(),
        "todo_el_dia": todo,
        "meet": m.group(0) if m else "",
        "enlaces": _todos_enlaces(texto),
        "ubicacion": str(ev.get("LOCATION", "") or "").strip(),
        "cancelado": str(ev.get("STATUS", "")).upper() == "CANCELLED",
        "descripcion": _descripcion(ev.get("DESCRIPTION", "")),       # 20-11: resumen en el calendario del PC
    }


_API_CACHE = {}


def _api():
    """Config "calendario_api": {"url": <web app de Apps Script>, "clave": ...} (tiempo real)."""
    try:
        with open(CONFIG, encoding="utf-8") as f:
            v = json.load(f).get("calendario_api")
        return v if v and v.get("url") else None
    except Exception:
        return None


def _eventos_api(desde, hasta):
    """Reuniones desde el programa de Apps Script del usuario (siempre al día; caché de 60 s)."""
    cfg = _api()
    if not cfg:
        return []
    import urllib.parse, urllib.request
    q = urllib.parse.urlencode({"clave": cfg.get("clave", ""), "desde": desde.isoformat(), "hasta": hasta.isoformat()})
    url = cfg["url"] + ("&" if "?" in cfg["url"] else "?") + q
    ahora = dt.datetime.now().timestamp()
    if url in _API_CACHE and ahora - _API_CACHE[url][0] < 60:
        datos = _API_CACHE[url][1]
    else:
        with urllib.request.urlopen(url, timeout=15) as r:      # Apps Script redirige; urllib lo sigue
            datos = json.loads(r.read().decode("utf-8"))
        if not datos.get("ok"):
            raise RuntimeError("el calendario respondió: %s" % datos.get("error"))
        _API_CACHE[url] = (ahora, datos)
    out = []
    for e in datos.get("eventos", []):
        if str(e.get("estado", "")).upper() == "NO":            # invitaciones rechazadas
            continue
        todo = bool(e.get("todo_el_dia"))
        if todo:
            ini, fin = dt.date.fromisoformat(e["inicio"]), dt.date.fromisoformat(e["fin"])
        else:
            ini = dt.datetime.fromisoformat(e["inicio"].replace("Z", "+00:00")).astimezone(ZONA)
            fin = dt.datetime.fromisoformat(e["fin"].replace("Z", "+00:00")).astimezone(ZONA)
        texto = (e.get("ubicacion", "") or "") + " " + (e.get("descripcion", "") or "")
        m = _RE_MEET.search(texto) or _RE_LINK.search(texto)
        out.append({"inicio": ini, "fin": fin,
                    "hora_inicio": "" if todo else ini.strftime("%H:%M"),
                    "hora_fin": "" if todo else fin.strftime("%H:%M"),
                    "titulo": (e.get("titulo") or "(sin título)").strip(), "todo_el_dia": todo,
                    "meet": m.group(0) if m else "", "enlaces": _todos_enlaces(texto),
                    "ubicacion": e.get("ubicacion", ""), "cancelado": False,
                    "descripcion": _descripcion(e.get("descripcion", ""))})
    return out


# ---------------------------------------------------------------- Google Calendar API
_G_CACHE = {}
_G_LOCK = threading.Lock()
_G_SERVICIO = {}                 # servicio de Google ya armado (se reutiliza)


class GoogleVencido(Exception):
    """El token guardado ya no sirve (revocado o vencido sin poder renovarse)."""


def estado_google():
    """'conectado' (hay token), 'sin_token' (hay credenciales pero falta autorizar) o 'sin_credenciales'."""
    if secretos.existe(TOKEN_GOOGLE):
        return "conectado"
    if secretos.existe(CRED_GOOGLE):
        return "sin_token"
    return "sin_credenciales"


def _guardar_token(creds):
    secretos.escribir_texto(TOKEN_GOOGLE, creds.to_json())     # 25-11: cifrado con DPAPI tras la migración


def _leer_creds(ruta, scopes):
    """25-11: Credentials desde el token (cifrado con DPAPI o en claro), sin renovar."""
    from google.oauth2.credentials import Credentials
    info = secretos.leer_json(ruta)
    if not isinstance(info, dict):
        raise ValueError("token vacío o sin datos")
    return Credentials.from_authorized_user_info(info, scopes)


def _flujo_google(scopes):
    """25-11: el flujo OAuth con credenciales_google.json leído por secretos.py (cifrado o en claro)."""
    from google_auth_oauthlib.flow import InstalledAppFlow
    return InstalledAppFlow.from_client_config(secretos.leer_json(CRED_GOOGLE), scopes)


def _cred_google():
    """Credenciales válidas desde token_google.json (las renueva solas). None si no hay token."""
    if not secretos.existe(TOKEN_GOOGLE):
        return None
    from google.auth.transport.requests import Request
    from google.auth.exceptions import RefreshError
    try:
        creds = _leer_creds(TOKEN_GOOGLE, SCOPES_GOOGLE)
    except Exception as e:
        raise GoogleVencido("token ilegible: %s" % e)
    if creds.valid:
        return creds
    if creds.refresh_token:
        try:
            creds.refresh(Request())
        except RefreshError as e:
            raise GoogleVencido(str(e))
        _guardar_token(creds)
        return creds
    raise GoogleVencido("token sin refresh_token")


def autorizar(escritura=False):
    """Abre Google en el navegador para dar permiso y guarda el token. Por defecto solo lectura (token_google.json);
 con escritura=True (29-10, "conecta mi calendario para agendar") pide calendar.events y lo guarda APARTE en
 token_google_escritura.json (lo usa solo agendar.py)."""
    if not secretos.existe(CRED_GOOGLE):
        raise FileNotFoundError(CRED_GOOGLE)
    flow = _flujo_google(SCOPES_ESCRITURA if escritura else SCOPES_GOOGLE)
    creds = flow.run_local_server(
        port=0, open_browser=True, timeout_seconds=600,      # 28-10: no queda esperando para siempre
        authorization_prompt_message="Si el navegador no se abrió solo, copia esta dirección en él:\n{url}\n",
        success_message=("Listo: Claude ya puede agendar en tu calendario (solo lo que le pidas, y siempre pregunta "
                         "antes). Puedes cerrar esta pestaña." if escritura else
                         "Listo: Claudia ya puede leer tu calendario. Puedes cerrar esta pestaña."))
    if escritura:
        secretos.escribir_texto(TOKEN_ESCRITURA, creds.to_json())
        return creds
    _guardar_token(creds)
    _G_CACHE.clear()
    _G_SERVICIO.clear()
    return creds


def _evento_google(it, ausencias=False):
    """Evento de la API de Google -> mismo formato que _evento(). None si se omite.
 21-11: ausencias=True devuelve también las ausencias ("Dentista", fuera de la oficina) con "ausencia": True; solo
 las pide el calendario del PC/celular (semana.eventos_reales). Todo lo demás (avisos, actas, silencio...) sigue sin
 verlas."""
    if it.get("status") == "cancelled":
        return None
    # "Casa"/"Oficina" (lugar de trabajo), ausencias y bloques de concentración no son reuniones
    if it.get("eventType") in ("workingLocation", "focusTime"):
        return None
    if it.get("eventType") == "outOfOffice":
        if not ausencias:
            return None
        e = _evento_google(dict(it, eventType="default"))
        if e:
            e["ausencia"] = True
        return e
    for a in it.get("attendees", []) or []:
        if a.get("self") and a.get("responseStatus") == "declined":
            return None
    s, f = it.get("start", {}), it.get("end", {})
    todo = "date" in s and "dateTime" not in s
    if todo:
        ini = dt.date.fromisoformat(s["date"])
        fin = dt.date.fromisoformat(f.get("date", s["date"]))
    else:
        ini = dt.datetime.fromisoformat(s["dateTime"].replace("Z", "+00:00")).astimezone(ZONA)
        fin = dt.datetime.fromisoformat(f.get("dateTime", s["dateTime"]).replace("Z", "+00:00")).astimezone(ZONA)
    meet = it.get("hangoutLink") or ""
    if not meet:
        for ep in (it.get("conferenceData") or {}).get("entryPoints", []) or []:
            if ep.get("entryPointType") == "video" and ep.get("uri"):
                meet = ep["uri"]
                break
    if not meet:
        m = _RE_MEET.search((it.get("location") or "") + " " + (it.get("description") or "")) \
            or _RE_LINK.search((it.get("location") or "") + " " + (it.get("description") or ""))
        meet = m.group(0) if m else ""
    conf = [it.get("hangoutLink") or ""] + [ep.get("uri") or "" for ep in
                                            (it.get("conferenceData") or {}).get("entryPoints", []) or []
                                            if ep.get("entryPointType") == "video"]
    return {"inicio": ini, "fin": fin,
            "hora_inicio": "" if todo else ini.strftime("%H:%M"),
            "hora_fin": "" if todo else fin.strftime("%H:%M"),
            "titulo": (it.get("summary") or "(sin título)").strip(),
            "todo_el_dia": todo, "meet": meet,
            "enlaces": _todos_enlaces(it.get("location"), it.get("description"), primeros=conf),
            "ubicacion": (it.get("location") or "").strip(), "cancelado": False,
            # 05-11 (preparar_reunion.py): correos/nombres de invitados para saber de qué proyecto es
            "invitados": [str(a.get("email") or a.get("displayName") or "") for a in it.get("attendees", []) or []
                          if not a.get("self")][:30],
            # 20-11 (calendario del PC: resumen de la reunión): descripción en texto y asistentes con su respuesta
            "descripcion": _descripcion(it.get("description")), "asistentes": _asistentes_google(it),
            "organizador": str((it.get("organizer") or {}).get("displayName") or
                               (it.get("organizer") or {}).get("email") or "")[:120]
            if not (it.get("organizer") or {}).get("self") else ""}


def _eventos_google(desde, hasta, ausencias=False):
    """Eventos del calendario 'primary' (caché en memoria de 60 s). None si no está conectado.
 ausencias=True (21-11, solo el calendario del PC/celular): también las ausencias, marcadas "ausencia"."""
    g = _eventos_google_todos(desde, hasta)
    if g is None or ausencias:
        return g
    return [e for e in g if not e.get("ausencia")]


def _eventos_google_todos(desde, hasta):
    clave = (desde.isoformat(), hasta.isoformat())
    ahora = time.time()
    if clave in _G_CACHE and ahora - _G_CACHE[clave][0] < 60:
        return list(_G_CACHE[clave][1])
    with _G_LOCK:
        creds = _cred_google()
        if creds is None:
            return None
        srv = _G_SERVICIO.get("srv")
        if srv is None or ahora - _G_SERVICIO.get("t", 0) > 1800:
            # armar el servicio cuesta ~0,5 s: se reutiliza por 30 min (las credenciales se renuevan solas)
            import httplib2
            import google_auth_httplib2
            from googleapiclient.discovery import build
            http = google_auth_httplib2.AuthorizedHttp(creds, http=httplib2.Http(timeout=15))
            srv = build("calendar", "v3", http=http, cache_discovery=False)
            _G_SERVICIO.update(srv=srv, t=ahora)
        items, token = [], None
        try:
            while True:
                r = srv.events().list(calendarId="primary", singleEvents=True, orderBy="startTime",
                                      timeMin=desde.isoformat(), timeMax=hasta.isoformat(),
                                      maxResults=250, pageToken=token).execute()
                items += r.get("items", [])
                token = r.get("nextPageToken")
                if not token:
                    break
        except Exception:
            _G_SERVICIO.clear()          # la próxima vez se arma de nuevo
            raise
        out =[e for e in (_evento_google(it, ausencias=True) for it in items) if e]    # 21-11: se filtran al salir
        if len(_G_CACHE) > 50:
            _G_CACHE.clear()
        _G_CACHE[clave] = (ahora, out)
        return list(out)


def _eventos_rango(desde, hasta, urls=None, ausencias=False):
    """Eventos entre dos datetimes (con zona), expandiendo recurrencias.
 Prioridad: Google Calendar API (si está conectado); si falla o no está, Apps Script y .ics.
 ausencias=True: también las ausencias de Google ("Dentista"), con "ausencia": True (solo el calendario)."""
    def orden(e):
        i = e["inicio"]
        return (dt.datetime.combine(i, dt.time.min, ZONA) if e["todo_el_dia"] else i, not e["todo_el_dia"])

    hay_otras = bool(urls or _urls() or _api())
    if not urls:
        try:
            g = _eventos_google(desde, hasta, ausencias)
        except Exception:
            if not hay_otras:
                raise
            g = None
        if g is not None:
            g.sort(key=orden)
            return g
    out, vistos = [], set()
    for e in _eventos_api(desde, hasta):
        vistos.add((e["titulo"], str(e["inicio"])))
        out.append(e)
    import recurring_ical_events
    for cal in _calendarios(urls):
        for ev in recurring_ical_events.of(cal).between(desde, hasta):
            e = _evento(ev)
            if e["cancelado"]:
                continue
            clave = (e["titulo"], str(e["inicio"]))
            if clave in vistos:  # mismo evento en dos calendarios
                continue
            vistos.add(clave)
            out.append(e)
    out.sort(key=orden)
    return out


# ---------------------------------------------------------------- API publica
def reuniones(dia="hoy", desde_ahora=False, urls=None):
    f = _a_fecha(dia)
    desde = dt.datetime.combine(f, dt.time.min, ZONA)
    hasta = desde + dt.timedelta(days=1)
    evs = _eventos_rango(desde, hasta, urls)
    if desde_ahora:
        ahora = dt.datetime.now(ZONA)
        evs = [e for e in evs if e["todo_el_dia"] or e["fin"] > ahora]
    return evs


def proxima_reunion(urls=None, dias=14):
    """Proxima reunion con hora que aun no termina (si ya empezo, la actual)."""
    ahora = dt.datetime.now(ZONA)
    base = ahora.replace(minute=0, second=0, microsecond=0)     # rango redondeado a la hora: así la caché sirve
    for e in _eventos_rango(base - dt.timedelta(hours=12), base + dt.timedelta(days=dias, hours=1), urls):
        if not e["todo_el_dia"] and e["fin"] > ahora:
            return e
    return None


def _hora_hablada(d):
    h, m = d.hour, d.minute
    base = "a la una" if h == 1 else f"a las {h}"
    if m == 0:
        return base
    if m == 30:
        return base + " y media"
    if m == 15:
        return base + " y cuarto"
    return f"{base}:{m:02d}"


def _nombre_dia(f):
    hoy = _hoy()
    dias = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
    if f == hoy:
        # de madrugada, "hoy" se entiende como mañana: decir el día para que no haya confusión
        return ("Mañana %s" % dias[f.weekday()]) if _madrugada() else "Hoy"
    if f == hoy + dt.timedelta(days=1):
        return "Mañana %s" % dias[f.weekday()] if not _madrugada() else "El %s %d" % (dias[f.weekday()], f.day)
    meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
             "septiembre", "octubre", "noviembre", "diciembre"]
    return f"El {dias[f.weekday()]} {f.day} de {meses[f.month - 1]}"


def hay_fuente(urls=None):
    """True si hay alguna fuente de calendario configurada (token de Google, Apps Script o .ics)."""
    return bool(urls or estado_google() == "conectado" or _urls() or _api())


def resumen_hablado(dia="hoy", urls=None):
    if not hay_fuente(urls):
        return INSTRUCCIONES
    try:
        f = _a_fecha(dia)
        evs = reuniones(f, urls=urls)
    except ValueError as e:
        return str(e)
    except GoogleVencido:
        return INSTRUCCIONES_VENCIDO
    except Exception:
        return "No pude leer tu calendario ahora."
    nd = _nombre_dia(f)
    con_hora = [e for e in evs if not e["todo_el_dia"]]
    todo = [e for e in evs if e["todo_el_dia"]]
    verbo = "tienes" if nd.startswith(("Hoy", "Mañana")) else "tendrás"
    if not evs:
        return f"{nd} no tienes reuniones."
    partes = []
    if con_hora:
        n = len(con_hora)
        # 16-11 (listas_texto.py): "; " entre reuniones = en el globo/historial/celular se ven una por línea
        lista = "; ".join(f"{_hora_hablada(e['inicio'])} {e['titulo']}" for e in con_hora[:6])
        extra = f"; y {n - 6} más" if n > 6 else ""
        partes.append(f"{nd} {verbo} {'una reunión' if n == 1 else f'{n} reuniones'}: {lista}{extra}.")
    else:
        partes.append(f"{nd} no tienes reuniones con hora.")
    if todo:
        partes.append("Todo el día: " + "; ".join(e["titulo"] for e in todo) + ".")
    return " ".join(partes)


def proxima_hablada(urls=None):
    if not hay_fuente(urls):
        return INSTRUCCIONES
    try:
        e = proxima_reunion(urls)
    except GoogleVencido:
        return INSTRUCCIONES_VENCIDO
    except Exception:
        return "No pude leer tu calendario ahora."
    if not e:
        return "No tienes reuniones próximas."
    ahora = dt.datetime.now(ZONA)
    if e["inicio"] <= ahora:
        return f"Ahora mismo estás en {e['titulo']}, hasta las {e['hora_fin']}."
    falta = int((e["inicio"] - ahora).total_seconds() // 60)
    f = e["inicio"].date()
    cuando = _hora_hablada(e["inicio"])
    if f != ahora.date():
        cuando = _nombre_dia(f).lower() + " " + cuando
    texto = f"Tu próxima reunión es {e['titulo']}, {cuando}"
    if falta < 60:
        texto += f", en {falta} minutos" if falta != 1 else ", en un minuto"
    return texto + "."


if __name__ == "__main__":
    import sys
    if "--autorizar" in sys.argv:
        esc = "--escritura" in sys.argv          # 29-10: permiso para agendar (token aparte)
        try:
            autorizar(escritura=esc)
        except FileNotFoundError:
            print("No encuentro el archivo credenciales_google.json en " + CARPETA + ".")
            sys.exit(1)
        except Exception as e:
            print("No se pudo conectar el calendario:", e)
            sys.exit(1)
        if esc:
            print("Listo: Claude ya puede agendar en tu calendario.")
            sys.exit(0)
        print("Listo: calendario conectado. Prueba de lectura:")
        print("  " + resumen_hablado("hoy"))
        sys.exit(0)
    print(resumen_hablado("hoy"))
    print(resumen_hablado("mañana"))
    print(proxima_hablada())
