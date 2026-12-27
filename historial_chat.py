"""Historial de la conversación con Claude (11-11, "_antes_historial_20261111").

Un solo registro para el recuadro de historial del PC (avatar3d\\historial.html) y para quien lo quiera leer:
memoria\\historial_chat.jsonl, una línea JSON por mensaje:
 {"n": 1731300000123, "t": 1731300000.12, "rol": "tu" | "claude" | "aviso", "texto": "...",
 "origen": "pc" | "celular" (solo "tu"), "enlaces": [{"texto": "...", "url": "https://..."}] (opcional)}

- `agregar(rol, texto, enlaces=None, origen=None)` es lo único que hay que llamar (claudia.py: lo que dices en
 atender, cada frase de Claude en celular_dice, los avisos en celular_aviso; ofertas y otros avisos pueden llamarla
 directo con sus enlaces). Nunca lanza errores.
- Rota sola: sobre MAX_BYTES el archivo pasa a historial_chat.jsonl.1 (se pisa la copia anterior).
- No guarda claves ni tokens: `limpiar` tapa lo que parece una clave (xoxb-, sk-, Bearer, cadenas largas de
 letras y números, códigos de emparejar) y quita las marcas internas ([CONFIRMAR], [ACCION ...]).
- Las frases de Claude que repiten un aviso recién guardado (cuidados, recordatorios: se dicen Y se avisan) no se
 guardan dos veces.
"""
import json
import os
import re
import threading
import time

BASE = os.path.dirname(os.path.abspath(__file__))
ARCHIVO = os.path.join(BASE, 'memoria', 'historial_chat.jsonl')
MAX_BYTES = 512 * 1024
TEXTO_MAX = 4000
ENLACES_MAX = 10
ROLES = ('tu', 'claude', 'aviso')

_lock = threading.Lock()
_ultimo_n = [0]
_avisos_recientes = []        # [(t, texto normalizado)] de los últimos 2 min (para no repetir lo que Claude dice)

_SECRETOS = [
    (re.compile(r'\b(xox[abposr]-[A-Za-z0-9-]{8,})'), '••••'),                       # Chat
    (re.compile(r'\b(sk-[A-Za-z0-9_-]{12,})'), '••••'),                               # claves tipo API
    (re.compile(r'\b(gh[pousr]_[A-Za-z0-9]{16,})'), '••••'),                         # GitHub
    (re.compile(r'(?i)\b(bearer|token|clave|contraseña|password|secret)(\s*[:=]\s*|\s+(?:es\s+)?)'
                r'((?=[^\s,;]*[\d_@#$%!*])[^\s,;]{6,})'),
     lambda m: m.group(1) + m.group(2) + '••••'),
    (re.compile(r'(?i)(c[oó]digo[^0-9\n]{0,25})(\d[\d\s-]{4,9}\d)'), lambda m: m.group(1) + '••••••'),
    # cadena larga que mezcla letras y números (claves, tokens, firmas); deja pasar las URL (se revisan aparte)
    (re.compile(r'(?<![/\w.=?&%-])(?=[A-Za-z0-9_\-]*\d)(?=[A-Za-z0-9_\-]*[A-Za-z])[A-Za-z0-9_\-]{32,}(?![\w/])'),
     '••••'),
]
_MARCAS = re.compile(r'\[(CONFIRMAR|ACCION[^\]]*|PERMISO[^\]]*)\]', re.I)


def _norm(t):
    t = re.sub(r'[^\wáéíóúñü ]+', ' ', str(t or '').lower())
    return re.sub(r'\s+', ' ', t).strip()


def limpiar(texto):
    """Texto apto para guardar: sin marcas internas ni cosas que parezcan claves."""
    t = _MARCAS.sub('', str(texto or '')).replace('\r', '')
    for patron, cambio in _SECRETOS:
        t = patron.sub(cambio, t)
    t = re.sub(r'[ \t]+', ' ', t)
    t = re.sub(r'\n{3,}', '\n\n', t).strip()
    return t[:TEXTO_MAX]


def _enlaces(enlaces):
    """Lista de {"texto", "url"} solo con http/https (acepta str sueltos, tuplas o dicts)."""
    salida = []
    for e in list(enlaces or [])[:ENLACES_MAX]:
        if isinstance(e, dict):
            url, txt = e.get('url'), e.get('texto') or e.get('titulo')
        elif isinstance(e, (tuple, list)) and len(e) >= 2:
            txt, url = e[0], e[1]
        else:
            url, txt = e, None
        url = str(url or '').strip()
        if not re.match(r'^https?://[^\s<>"]+$', url, re.I) or len(url) > 2000:
            continue
        if re.search(r'(?i)[?&](token|key|clave|password|access_token|sig|signature)=', url):
            continue                       # no guardar enlaces que llevan una clave dentro
        salida.append({'texto': limpiar(txt or url)[:200], 'url': url})
    return salida


def _rotar():
    try:
        if os.path.getsize(ARCHIVO) > MAX_BYTES:
            os.replace(ARCHIVO, ARCHIVO + '.1')
    except OSError:
        pass


def agregar(rol, texto, enlaces=None, origen=None, t=None, pj=None):
    """Guarda un mensaje. rol: 'tu' (lo que dijo/escribió el usuario), 'claude' (lo que respondió), 'aviso' (ofertas,
 recordatorios, cuidados...; puede traer enlaces). pj = personaje que habló ('claude', 'claude'...; solo 'claude').
 Devuelve el registro guardado o None. Nunca lanza errores."""
    try:
        rol = str(rol or '').strip().lower()
        rol = {'usuario': 'tu', 'yo': 'tu', 'claudia': 'claude', 'dice': 'claude'}.get(rol, rol)
        if rol not in ROLES:
            return None
        limpio = limpiar(texto)
        ligas = _enlaces(enlaces)
        if not limpio and not ligas:
            return None
        ahora = time.time() if t is None else float(t)
        with _lock:
            nt = _norm(limpio)
            _avisos_recientes[:] = [a for a in _avisos_recientes if ahora - a[0] < 120]
            if rol == 'aviso' and nt:
                _avisos_recientes.append((ahora, nt))
            elif rol == 'claude' and nt and any(nt in a[1] for a in _avisos_recientes):
                return None                # ya quedó como aviso (cuidados y recordatorios se dicen y se avisan)
            n = max(int(ahora * 1000), _ultimo_n[0] + 1)
            _ultimo_n[0] = n
            reg = {'n': n, 't': round(ahora, 2), 'rol': rol, 'texto': limpio}
            if rol == 'tu' and origen:
                reg['origen'] = 'celular' if origen == 'celular' else 'pc'
            if rol == 'claude' and pj and re.match(r'^[a-z]{2,20}$', str(pj)):
                reg['pj'] = str(pj)
            if ligas:
                reg['enlaces'] = ligas
            os.makedirs(os.path.dirname(ARCHIVO), exist_ok=True)
            _rotar()
            with open(ARCHIVO, 'a', encoding='utf-8') as f:
                f.write(json.dumps(reg, ensure_ascii=False) + '\n')
            return reg
    except Exception:
        return None


def _leer_archivo(ruta):
    salida = []
    try:
        with open(ruta, 'r', encoding='utf-8', errors='replace') as f:
            for linea in f:
                linea = linea.strip()
                if not linea:
                    continue
                try:
                    d = json.loads(linea)
                except ValueError:
                    continue               # línea a medio escribir o rota
                if isinstance(d, dict) and d.get('rol') in ROLES:
                    salida.append(d)
    except OSError:
        pass
    return salida


def leer(cuantos=300, desde_n=0):
    """Los últimos `cuantos` mensajes (más viejos primero), opcionalmente solo los con n > desde_n. Incluye la copia
 rotada si hace falta para completar."""
    with _lock:
        actual = _leer_archivo(ARCHIVO)
        if len(actual) < cuantos:
            actual = _leer_archivo(ARCHIVO + '.1') + actual
    if desde_n:
        actual = [d for d in actual if int(d.get('n') or 0) > desde_n]
    return actual[-cuantos:] if cuantos else actual
