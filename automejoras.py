"""Automejoras: Claude se revisa sola cada cierto tiempo, GUARDA lo que encuentra y NO avisa sola.
El usuario pregunta "Claude, ¿cuántas automejoras tienes?" (comando local en claudia.py, sin Claude).

Dos revisiones, siempre en un momento tranquilo (Claudia sin uso hace ~10 min, sin hablar ni modo juego):
 - diaria (sin costo): las propuestas de aprendizaje.py (nombres, atajos, correcciones) -> memoria\\automejoras.json.
 - semanal (UNA llamada a Claude, Sonnet o Haiku, nunca Opus): junta un resumen compacto de claudia.log(.1),
 claudia-errores.log y memoria\\diario.jsonl (frases cortadas, malentendidos, pedidos que fueron a Claude,
 respuestas lentas, errores y caídas) y Claude devuelve una lista de mejoras concretas. Se guarda el informe
 legible en informes\\automejoras_AAAA-MM-DD.md y la lista en memoria\\automejoras.json.
Claude NO cambia su propio código: esas mejoras las aplica el usuario pidiéndoselas a Claude Code.

Automejora semanal (29-10): el informe clasifica cada mejora en
 - "ajuste" (ajuste seguro): una regla en un archivo de DATOS que Claudia ya lee, de solo 3 clases: correccion
 (correcciones.json), nombre y atajo_orden (memoria\\aprendido.json). Se valida aquí (validar_ajuste: formato,
 largo, nada de guardia/permisos/borrar/enviar/cancelar ni artistas de la lista negra de música) y se aplica SOLO con
 el "sí" del usuario, con las mismas funciones de "revisa tu diario" (aprendizaje.aplicar) y respaldo previo de
 cada archivo de datos en respaldos\\<archivo>_antes_automejora_auto_<fecha>.json.
 - "codigo": solo se anota en el informe para Claude Code. NUNCA se aplica código automáticamente.
 El texto de Claude es un DATO: lo que se dice en voz alta de un ajuste se arma con los campos ya validados
 (frase_ajuste), nunca con el título que escribió Claude, y nada de lo que escribió se ejecuta.
 Una vez por semana, en un rato tranquilo (claudia.py `_aviso_automejoras`), Claude dice "Tengo N mejoras listas.
 ¿Te las cuento?" -> las resume (máx. 5) -> "¿Las aplico?" (sí / no / "la 2 y la 3").

memoria\\automejoras.json:
 {"revision_local": {"fecha": "AAAA-MM-DD HH:MM", "propuestas": [...]},
 "informe": {"fecha": "AAAA-MM-DD", "archivo": "informes\\\\...md", "resumen": "...", "mejoras": [
 {"titulo", "detalle", "area", "prioridad", "tipo": "ajuste"|"codigo", "ajuste": {...}}], "modelo", "costo_usd"},
 "ultimo_intento_informe": "AAAA-MM-DD", (si la llamada falla, se reintenta al día siguiente)
 "ultimo_aviso": "AAAA-MM-DD", (aviso semanal por voz)
 "aplicadas": [{"fecha", "tipo", "origen", "ajuste", "respaldos"}]}"""
import collections
import datetime as dt
import difflib
import json
import os
import re
import shutil
import subprocess
import threading
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
CARPETA = os.path.join(BASE, 'memoria')          # las pruebas la cambian
INFORMES = os.path.join(BASE, 'informes')         # las pruebas la cambian
TRABAJO = os.path.join(BASE, 'trabajo')           # cwd de claude -p (sin ajustes: arranca rápido)
MCP_VACIO = os.path.join(BASE, 'mcp-vacio.json')
AJUSTES = os.path.join(BASE, 'ajustes-claude-p.json')
LOGS = [os.path.join(BASE, 'claudia.log.1'), os.path.join(BASE, 'claudia.log')]
ERRORES = os.path.join(BASE, 'claudia-errores.log')
MAX_TEXTO = 9000           # caracteres del resumen que se envía a Claude (~3.000 tokens)
MAX_MEJORAS = 8
RESPALDOS = os.path.join(BASE, 'respaldos')       # las pruebas la cambian
CONFIG = os.path.join(BASE, 'config.json')        # solo se LEE (lista negra de música, para validar)
MAX_LISTAS = 5             # mejoras que se cuentan y aplican de una vez por voz
CLASES = ('correccion', 'nombre', 'atajo_orden')  # lo único que Claude puede proponer como ajuste seguro
REQUIERE_REINICIO = set()  # clases que necesitan reiniciar Claudia (hoy ninguna: correcciones.json y aprendido.json
                           # se releen solos y los nombres se cargan con aplicar_nombres_aprendidos)
AVISO_DIAS = 7             # aviso por voz: una vez por semana
_lock = threading.Lock()

SISTEMA = """Eres un revisor de software. Analizas una semana de uso de "Claude" (Claudia), asistente de voz personal en Python 3.12 para Windows, en español de Chile. Partes: claudia.py (programa principal: micrófono, detección del nombre "Claude", Whisper, comandos locales, llamadas a claude -p, voz edge-tts + RVC, burbuja), interprete.py (Haiku que traduce frases conversadas a órdenes), pc.py (juegos, programas, páginas, YouTube, ventanas, pantallas, notas, recordatorios), musica.py (YouTube Music), calendario.py, clima.py, cuidados.py (avisos de salud), recuerdos.py (memoria y diario), aprendizaje.py, whatsapp.py, resumen.py ("resúmeme esto"), guardia.py (permisos), avatar3d (Claude 3D en Electron), correcciones.json (arreglos de lo que Whisper oye mal), vad_silero.py (detección de voz).
El usuario no es técnico; las mejoras las aplicará después pidiéndoselas a Claude Code. Propón solo mejoras concretas que se desprendan de los datos (no genéricas), las más útiles primero. No propongas usar Opus, simular teclado o mouse, ni nada que gaste más tokens por pedido sin un beneficio claro.
Clasifica cada mejora con "tipo":
- "ajuste": SOLO si se arregla con UNA regla de datos de una de estas 3 clases, y pon la regla en "ajuste":
  {"clase":"correccion","de":"lo que Whisper escribió mal, la frase completa (1 a 6 palabras)","a":"lo que el usuario quiso decir"}
  {"clase":"nombre","palabra":"una sola palabra de 3 a 12 letras, parecida a Claude, que debería despertarla"}
  {"clase":"atajo_orden","frase":"frase que dijo el usuario (máximo 12 palabras)","orden":"orden local que ya existe y que funcionó para esa frase"}
- "codigo": todo lo demás (cambios en programas, configuración, permisos, reglas nuevas de código). No escribas código.
Nunca propongas ajustes que toquen permisos o el guardia, que quiten artistas de la lista negra de música, que borren, apaguen, cierren, envíen mensajes o paguen algo.
Responde SOLO un JSON, sin texto antes ni después:
{"resumen":"2 o 3 frases sobre cómo fue la semana","mejoras":[{"titulo":"máximo 9 palabras, en español simple, para decirlo en voz alta","detalle":"qué pasó (con números de los datos) y qué cambiar, máximo 500 caracteres","area":"archivo o parte probable","prioridad":"alta|media|baja","tipo":"ajuste|codigo","ajuste":{"clase":"..."}}]}
("ajuste" solo cuando tipo es "ajuste"). Máximo %d mejoras. Si los datos no muestran problemas, devuelve menos (o ninguna).""" % MAX_MEJORAS


def _ruta():
    return os.path.join(CARPETA, 'automejoras.json')


def normalizar(t):
    t = unicodedata.normalize('NFD', (t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return ' '.join(re.sub(r'[^a-z0-9ñ ]+', ' ', t).split())


# ----------------------------------------------------------------- archivo
def cargar():
    try:
        with open(_ruta(), encoding='utf-8') as f:
            d = json.load(f)
        if not isinstance(d, dict):
            d = {}
    except (OSError, ValueError):
        d = {}
    d.setdefault('revision_local', {})
    d.setdefault('informe', {})
    d.setdefault('ultimo_intento_informe', '')
    return d


def guardar(d):
    with _lock:
        os.makedirs(CARPETA, exist_ok=True)
        tmp = _ruta() + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, _ruta())


def _hoy(hoy=None):
    return (hoy or dt.date.today()).isoformat()


# ----------------------------------------------------------------- revisión diaria (sin costo)
def toca_revision(hoy=None):
    """True si hoy todavía no se hizo la revisión local (si Claudia estuvo apagado, toca en el siguiente rato)."""
    return not str(cargar()['revision_local'].get('fecha', '')).startswith(_hoy(hoy))


def revision_local(aprendizaje, guardar_fecha=True):
    """Calcula las propuestas de aprendizaje.py y las guarda. Devuelve la lista."""
    props = aprendizaje.propuestas() if aprendizaje is not None else []
    d = cargar()
    d['revision_local'] = {'fecha': time.strftime('%Y-%m-%d %H:%M') if guardar_fecha else
                           d['revision_local'].get('fecha', ''), 'propuestas': props}
    guardar(d)
    return props


# ----------------------------------------------------------------- consulta por voz
def contar(aprendizaje, es_local=None):
    """(mejoras listas para aplicar por voz, ideas de código del último informe, informe). Las listas = propuestas
 de aprendizaje (recalculadas enseguida: es local y rápido) + ajustes seguros del informe, validados y sin los que
 ya aplicaste o rechazaste (automejora semanal 29-10)."""
    try:
        props = revision_local(aprendizaje, guardar_fecha=False)
    except Exception:
        props = cargar()['revision_local'].get('propuestas') or []
    inf = cargar()['informe']
    return listas(aprendizaje, props=props, inf=inf, es_local=es_local), ideas_codigo(inf), inf


def ideas_codigo(inf=None):
    """Mejoras del informe que son cambios de código (solo para Claude Code)."""
    inf = cargar()['informe'] if inf is None else inf
    return [m for m in inf.get('mejoras') or [] if isinstance(m, dict) and m.get('titulo')
            and m.get('tipo') != 'ajuste']


# ----------------------------------------------------------------- ajustes seguros (automejora semanal, 29-10)
# palabras que un ajuste NUNCA puede llevar (en la frase que se corrige, la orden o el nombre): permisos, guardia,
# borrar, apagar, cerrar, enviar, cancelar, configuración... Lo de Claude es un dato: ante la duda, se descarta.
PELIGRO = re.compile(
    r'\b(guardia|permisos?|bypass|admin|administrador|contrasenas?|claves?|password|apaga\w*|reinici\w*|bloque\w*|'
    r'borr\w*|elimin\w*|desinstal\w*|formate\w*|papelera|cierr\w*|cerrar|envi\w*|mand\w*|mensajes?|whatsapp|'
    r'discord|mensajes?|pag\w*|compr\w*|tarjetas?|bancos?|tailscale|celular|config\w*|vetad\w*|desbloque\w*|'
    r'forz\w*|fuerza\w*|mata\w*|taskkill|powershell|cmd|consola|terminal|registro|regedit|firewall)\b')
_TEXTO_OK = re.compile(r"^[\w ñáéíóúü¿?¡!.,'-]+$", re.I)


def _vetados():
    """Artistas de la lista negra de música (config.json "musica_evitar_artistas"), normalizados."""
    try:
        with open(CONFIG, encoding='utf-8') as f:
            lista = json.load(f).get('musica_evitar_artistas') or []
    except (OSError, ValueError, AttributeError):
        lista = []
    return [v for v in (normalizar(x) for x in lista if isinstance(x, str)) if len(v) >= 3]


def _con_vetado(n, vetados):
    return any(re.search(r'(^| )' + re.escape(v) + r'( |$)', n) for v in vetados)


def _aprendizaje():
    import aprendizaje
    return aprendizaje


def validar_ajuste(aj, es_local=None, desde_claude=False, vetados=None):
    """Regla propuesta (dict de Claude o del diario) -> (propuesta en el formato de aprendizaje.py, '') o
 (None, motivo). es_local(orden_normalizada): en Claudia, ¿es una orden local que ya existe? (sin ella, en el
 informe, la orden solo se revisa por forma; al contarlas Claudia la vuelve a revisar con es_local)."""
    if not isinstance(aj, dict):
        return None, 'sin regla'
    clase = normalizar(aj.get('clase') or aj.get('tipo') or '').replace(' ', '_')
    if clase not in CLASES and not (clase == 'atajo' and not desde_claude):
        return None, 'clase no permitida (%s)' % clase[:20]
    vetados = _vetados() if vetados is None else vetados
    ap = _aprendizaje()
    for k in ('de', 'a', 'palabra', 'frase', 'orden'):
        v = aj.get(k)
        if v is not None and (not isinstance(v, str) or len(v) > 120 or '\n' in v or not _TEXTO_OK.match(v.strip() or 'x')):
            return None, 'texto raro en "%s"' % k
    if clase == 'nombre':
        w = normalizar(aj.get('palabra', ''))
        if not re.match(r'^[a-zñ]{3,12}$', w) or w in ap.NUNCA_NOMBRE or PELIGRO.search(w):
            return None, 'nombre no permitido'
        if difflib.SequenceMatcher(None, w, 'claude').ratio() < 0.5:
            return None, 'no se parece a Claude'
        return {'tipo': 'nombre', 'palabra': w, 'veces': int(aj.get('veces') or 0)}, ''
    if clase == 'correccion':
        de, a = normalizar(aj.get('de', '')), ' '.join(str(aj.get('a', '')).split()).strip(' .')
        na = normalizar(a)
        if not (1 <= len(de.split()) <= 6) or len(de) < 4 or not na or len(na.split()) > 12 or de == na:
            return None, 'corrección con forma rara'
        if PELIGRO.search(de) or PELIGRO.search(na):
            return None, 'corrección con palabras delicadas'
        if _con_vetado(na, vetados):
            return None, 'nombra un artista vetado'
        if difflib.SequenceMatcher(None, de, na).ratio() < 0.4:
            return None, 'no parece algo mal oído'
        return {'tipo': 'correccion', 'de': de, 'a': a, 'veces': int(aj.get('veces') or 0)}, ''
    if clase == 'atajo' and isinstance(aj.get('accion'), (list, tuple)) and len(aj['accion']) == 2:
        frase = normalizar(aj.get('frase', ''))           # solo del diario (aprendizaje.py ya lo exige seguro)
        if not frase or aj['accion'][0] not in ap.SEGURAS or PELIGRO.search(frase) or _con_vetado(
                normalizar(' '.join(map(str, aj['accion']))), vetados):
            return None, 'atajo no permitido'
        return {'tipo': 'atajo', 'frase': frase, 'accion': list(aj['accion']), 'veces': int(aj.get('veces') or 0)}, ''
    if clase == 'atajo_orden':
        frase, orden = normalizar(aj.get('frase', '')), ' '.join(str(aj.get('orden', '')).split()).strip(' .')
        no = normalizar(orden)
        if not (2 <= len(frase.split()) <= 12) or not no or len(no.split()) > 12 or no == frase:
            return None, 'atajo con forma rara'
        if PELIGRO.search(frase) or PELIGRO.search(no):
            return None, 'atajo con palabras delicadas'
        if _con_vetado(no, vetados):
            return None, 'nombra un artista vetado'
        if es_local is not None:
            try:
                if not es_local(no):
                    return None, 'la orden no es una orden local conocida'
            except Exception:
                return None, 'no pude revisar la orden'
        return {'tipo': 'atajo_orden', 'frase': frase, 'orden': orden, 'veces': int(aj.get('veces') or 0)}, ''
    return None, 'regla incompleta'


def _clave(p):
    return {'nombre': 'nombre:%s', 'atajo': 'atajo:%s', 'atajo_orden': 'orden:%s', 'correccion': 'corr:%s'}[
        p['tipo']] % (p.get('palabra') or p.get('frase') or p.get('de'))


def ya_existe(p, aprendizaje=None):
    """¿La regla ya está puesta (o la rechazaste antes)?"""
    ap = aprendizaje or _aprendizaje()
    d = ap.cargar()
    if _clave(p) in d.get('rechazadas', []):
        return True
    if p['tipo'] == 'nombre':
        return p['palabra'] in d['nombres_extra']
    if p['tipo'] == 'atajo':
        return p['frase'] in d['atajos']
    if p['tipo'] == 'atajo_orden':
        return p['frase'] in d['atajos_orden']
    try:
        with open(ap.RUTA_CORRECCIONES, encoding='utf-8') as f:
            reglas = json.load(f).get('correcciones', [])
    except (OSError, ValueError):
        return False
    patron = r'^\W*' + r'\W+'.join(re.escape(w) for w in p['de'].split()) + r'\W*$'
    return any(isinstance(r, dict) and r.get('de') == patron for r in reglas)


def listas(aprendizaje=None, props=None, inf=None, es_local=None):
    """Mejoras que Claude puede aplicar sola con tu "sí": propuestas del diario (aprendizaje.py) + ajustes seguros del
 último informe. Todas validadas de nuevo (validar_ajuste), sin repetidas, sin las ya puestas ni rechazadas."""
    ap = aprendizaje or _aprendizaje()
    if props is None:
        try:
            props = ap.propuestas()
        except Exception:
            props = []
    inf = cargar()['informe'] if inf is None else inf
    vetados = _vetados()
    res, vistas = [], set()
    candidatas = [(dict(p, clase=p.get('tipo')), 'diario', '') for p in props or [] if isinstance(p, dict)]
    candidatas += [(m.get('ajuste'), 'informe', m.get('titulo', '')) for m in inf.get('mejoras') or []
                   if isinstance(m, dict) and m.get('tipo') == 'ajuste']
    for aj, origen, titulo in candidatas:
        p, _motivo = validar_ajuste(aj, es_local=es_local, desde_claude=(origen == 'informe'), vetados=vetados)
        if not p or _clave(p) in vistas:
            continue
        try:
            if ya_existe(p, ap):
                continue
        except Exception:
            continue
        vistas.add(_clave(p))
        p['origen'] = origen
        res.append(p)
    return res


def frase_ajuste(p):
    """Cómo se dice en voz alta (armada con los campos validados, nunca con lo que escribió Claude)."""
    t = p.get('tipo') or p.get('clase')
    if t == 'nombre':
        return 'despertar también cuando me digas "%s"' % p['palabra']
    if t == 'atajo':
        return 'hacer al tiro "%s", sin preguntarle a Claude' % p['frase']
    if t == 'atajo_orden':
        return 'entender "%s" como "%s"' % (p['frase'], p['orden'])
    if t == 'correccion':
        return 'corregir "%s" por "%s"' % (p['de'], p['a'])
    return 'una regla'


ORDINALES = ['Primera', 'Segunda', 'Tercera', 'Cuarta', 'Quinta']


def resumen_listas(lista):
    """"Primera: ... Segunda: ..." (máx. MAX_LISTAS)."""
    return ' '.join('%s: %s.' % (ORDINALES[i], frase_ajuste(p)) for i, p in enumerate(lista[:MAX_LISTAS]))


_NUM = {'1': 1, 'primera': 1, 'primero': 1, '2': 2, 'dos': 2, 'segunda': 2, 'segundo': 2,
        '3': 3, 'tres': 3, 'tercera': 3, 'tercero': 3, '4': 4, 'cuatro': 4, 'cuarta': 4, 'cuarto': 4,
        '5': 5, 'cinco': 5, 'quinta': 5, 'quinto': 5}


def elegir(n, total):
    """"la 2 y la 3", "solo la primera", "aplica la 1" -> [índices desde 0] o None si no nombra ninguna.
 ("una"/"uno" no cuentan: "aplica una" es ambiguo)."""
    n = normalizar(n)
    if not re.search(r'\b(la|las|el|los|solo|aplica|aplicame|nomas|numero)\b', n) or re.search(r'\bno\b', n):
        return None
    nums = sorted({_NUM[w] for w in n.split() if w in _NUM})
    nums = [x - 1 for x in nums if 1 <= x <= total]
    return nums or None


def respaldar_datos(aprendizaje=None, sello=None):
    """Copia correcciones.json y memoria\\aprendido.json a respaldos\\ antes de tocarlos. -> [rutas]."""
    ap = aprendizaje or _aprendizaje()
    sello = sello or time.strftime('%Y%m%d_%H%M%S')
    hechos = []
    os.makedirs(RESPALDOS, exist_ok=True)
    for ruta in (ap.RUTA_CORRECCIONES, ap._ruta('aprendido.json')):
        if os.path.exists(ruta):
            base, ext = os.path.splitext(os.path.basename(ruta))
            destino = os.path.join(RESPALDOS, '%s_antes_automejora_auto_%s%s' % (base, sello, ext))
            shutil.copy2(ruta, destino)
            hechos.append(destino)
    return hechos


def aplicar_listas(lista, aprendizaje=None, es_local=None, log=None):
    """Aplica las mejoras aceptadas (ya validadas; se validan otra vez por si acaso) con aprendizaje.aplicar, tras
 respaldar los archivos de datos. Anota cada una en automejoras.json "aplicadas".
 -> {'hechas': [p], 'fallas': [(p, motivo)], 'reinicio': bool, 'respaldos': [...]}"""
    ap = aprendizaje or _aprendizaje()
    log = log or (lambda m, c='': None)
    res = {'hechas': [], 'fallas': [], 'reinicio': False, 'respaldos': []}
    if not lista:
        return res
    res['respaldos'] = respaldar_datos(ap)
    vetados = _vetados()
    d = cargar()
    aplicadas = d.setdefault('aplicadas', [])
    for p in lista[:MAX_LISTAS]:
        q, motivo = validar_ajuste(dict(p, clase=p.get('tipo')), es_local=es_local,
                                   desde_claude=p.get('origen') == 'informe', vetados=vetados)
        if not q:
            res['fallas'].append((p, motivo))
            log('Automejoras: no apliqué %s (%s)' % (p, motivo), 'a')
            continue
        try:
            ap.aplicar(q)
        except Exception as e:
            res['fallas'].append((p, str(e)[:100]))
            log('Automejoras: no pude aplicar %s (%s)' % (q, e), 'r')
            continue
        res['hechas'].append(q)
        res['reinicio'] = res['reinicio'] or q['tipo'] in REQUIERE_REINICIO
        aplicadas.append({'fecha': time.strftime('%Y-%m-%d %H:%M'), 'tipo': q['tipo'], 'origen': p.get('origen', ''),
                          'ajuste': {k: v for k, v in q.items() if k != 'veces'},
                          'respaldos': [os.path.basename(r) for r in res['respaldos']]})
        log('Automejoras: apliqué %s (%s)' % (frase_ajuste(q), p.get('origen', '')), 'm')
    d['aplicadas'] = aplicadas[-200:]
    guardar(d)
    return res


def rechazar_listas(lista, aprendizaje=None):
    """"No, nunca": no se vuelven a ofrecer (mismo registro que "revisa tu diario")."""
    ap = aprendizaje or _aprendizaje()
    for p in lista:
        try:
            ap.rechazar(p)
        except Exception:
            pass


def toca_aviso_semanal(hoy=None):
    d = cargar()
    try:
        ultimo = dt.date.fromisoformat(str(d.get('ultimo_aviso', ''))[:10])
    except ValueError:
        return True
    return ((hoy or dt.date.today()) - ultimo).days >= AVISO_DIAS


def marcar_aviso(hoy=None):
    d = cargar()
    d['ultimo_aviso'] = _hoy(hoy)
    guardar(d)


def fecha_hablada(iso):
    meses = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre',
             'noviembre', 'diciembre']
    try:
        f = dt.date.fromisoformat(str(iso)[:10])
        return '%d de %s' % (f.day, meses[f.month - 1])
    except ValueError:
        return str(iso)


def frase_conteo(n_listas, n_ideas):
    """Respuesta corta a "¿cuántas automejoras tienes?" (y al aviso semanal, con n_ideas=0)."""
    listas_ = 'una mejora lista' if n_listas == 1 else '%d mejoras listas' % n_listas
    ideas_ = 'una idea' if n_ideas == 1 else '%d ideas' % n_ideas
    if n_listas and n_ideas:
        return 'Tengo %s para aplicar yo sola, y %s de código para Claude Code. ¿Te las cuento?' % (listas_, ideas_)
    if n_listas:
        return 'Tengo %s. ¿Te %s?' % (listas_, 'la cuento' if n_listas == 1 else 'las cuento')
    if n_ideas:
        return 'Tengo %s en el informe para Claude Code. ¿Te %s?' % (ideas_, 'la cuento' if n_ideas == 1 else
                                                                      'las cuento')
    return ''


# ----------------------------------------------------------------- informe semanal (una llamada a Claude)
def toca_informe(dias=7, hoy=None):
    d = cargar()
    hoy = hoy or dt.date.today()
    if d.get('ultimo_intento_informe') == hoy.isoformat():
        return False                              # ya se intentó hoy (bien o mal): mañana de nuevo
    try:
        ultimo = dt.date.fromisoformat(str(d['informe'].get('fecha', ''))[:10])
    except ValueError:
        return True
    return (hoy - ultimo).days >= max(1, int(dias))


_ENLACE = re.compile(r'\b(a|al|de|del|que|el|la|los|las|un|una|y|o|pero|para|por|con|en|mi|tu|su|le|les|'
                     r'diciendo|dile|porque|cuando|mensaje)$')


def _leer_diario(ruta, dias):
    limite = (dt.datetime.now() - dt.timedelta(days=dias)).strftime('%Y-%m-%d')
    res = []
    try:
        with open(ruta, encoding='utf-8', errors='replace') as f:
            for linea in f:
                try:
                    ev = json.loads(linea)
                except ValueError:
                    continue
                if isinstance(ev, dict) and ev.get('t', '') >= limite:
                    res.append(ev)
    except OSError:
        pass
    return res


def _sin_interpretacion(f):
    return re.sub(r'\s*\[Interpretaci[oó]n:.*$', '', f or '', flags=re.S).strip()


def _top(cuenta, n, formato='"%s" (%d)'):
    return '; '.join(formato % (k[:90], c) for k, c in cuenta.most_common(n))


def resumen_para_claude(dias=7, ruta_diario=None, logs=None, ruta_errores=None, informe_anterior=None):
    """Texto compacto (máx. MAX_TEXTO caracteres) con lo que pasó en la semana. Sin tokens: solo lee archivos."""
    L = []
    evs = _leer_diario(ruta_diario or os.path.join(CARPETA, 'diario.jsonl'), dias)
    por_tipo = collections.Counter(e.get('tipo') for e in evs)
    L.append('DIARIO (últimos %d días): %s' % (dias, ', '.join('%s %d' % kv for kv in por_tipo.most_common()) or 'vacío'))
    a_claude = collections.Counter(_sin_interpretacion(e.get('frase', '')).rstrip(' .?') for e in evs
                                   if e.get('tipo') == 'fue_a_claude')
    if a_claude:
        L.append('Pedidos que fueron a Claude porque no había comando local (frase, veces): ' + _top(a_claude, 15))
    no_ent = [e for e in evs if e.get('tipo') == 'no_entendio']
    if no_ent:
        L.append('No entendió (lo oído -> lo que respondió): ' + '; '.join(
            '"%s" -> "%s"' % (str(e.get('frase', ''))[:70], str(e.get('respuesta', ''))[:50]) for e in no_ent[-8:]))
    corr = [e for e in evs if e.get('tipo') == 'correccion']
    if corr:
        L.append('Correcciones del usuario o la misma orden repetida (anterior -> nueva): ' + '; '.join(
            '"%s" -> "%s"%s' % (str(e.get('anterior', ''))[:60], str(e.get('frase', ''))[:60],
                                ' (repetida)' if e.get('motivo') == 'repetida' else '') for e in corr[-8:]))
    lentos = sorted((e for e in evs if e.get('tipo') == 'lento'), key=lambda e: -float(e.get('segundos') or 0))
    if lentos:
        L.append('Respuestas lentas (s, modo, pedido): ' + '; '.join(
            '%ss %s "%s"' % (e.get('segundos'), e.get('modo', ''), _sin_interpretacion(e.get('frase', ''))[:70])
            for e in lentos[:8]))
    errs = collections.Counter(re.sub(r'\d+', 'N', str(e.get('mensaje', '')))[:110] for e in evs if e.get('tipo') == 'error')
    if errs:
        L.append('Errores anotados (mensaje, veces): ' + _top(errs, 10))
    casi = collections.Counter(normalizar(e.get('palabra', '')) for e in evs if e.get('tipo') == 'casi_nombre')
    # 11-11 ("_antes_despertar_claude"): con la regla de HOY (recuerdos.palabra_casi_nombre): fuera las palabras comunes
    # que ya no cuentan (p. ej. 'cuando'/'adios' se parecían a "Claudio", que dejó de despertar el 04-11; 'veis' venía
    # de videos de España). Si recuerdos no carga, como antes.
    try:
        import recuerdos as _rec
        casi = collections.Counter({w: n for w, n in casi.items() if _rec.palabra_casi_nombre(w)})
    except Exception:
        pass
    if casi:
        L.append('Palabras parecidas a "Claude" o "Claudia" al comienzo de frases que no la despertaron: '
                 + _top(casi, 6, '%s (%d)'))

    # claudia.log y .1 (sin fecha por línea: son los últimos ~1 MB, unos pocos días)
    tus, cortadas, nada, primeras, costo, n_claude, fallas_log = [], [], 0, [], 0.0, 0, collections.Counter()
    modelos = collections.Counter()
    for ruta in logs or LOGS:
        try:
            lineas = open(ruta, encoding='utf-8', errors='replace').read().splitlines()
        except OSError:
            continue
        for linea in lineas:
            m = re.match(r'^\d\d:\d\d:\d\d (.*)$', linea)
            if not m:
                continue
            txt = m.group(1)
            if txt.startswith('Tú: '):
                f = txt[4:].strip()
                tus.append(f)
                if len(normalizar(f).split()) >= 3 and (_ENLACE.search(normalizar(f)) or re.search(r'(,|\.\.\.|…)\s*$', f)):
                    cortadas.append(f)
            elif txt.startswith('(no escuché nada)'):
                nada += 1
            elif txt.startswith('Tiempos:'):
                p = re.search(r'primera palabra (\d+(?:,\d+)?) s', txt)
                if p:
                    primeras.append(float(p.group(1).replace(',', '.')))
            elif txt.startswith('Tokens ('):
                c = re.search(r'US\$ ([\d.]+)', txt)
                mo = re.match(r'Tokens \(([^,]+), ([^,]+),', txt)
                if c:
                    costo += float(c.group(1))
                    n_claude += 1
                if mo:
                    modelos['%s/%s' % (mo.group(1), mo.group(2))] += 1
            elif re.search(r'\b(error|no pude|fall[oó]|excepci[oó]n|traceback)\b', txt, re.I):
                fallas_log[re.sub(r'\d+', 'N', txt)[:110]] += 1
    L.append('LOG: %d frases del usuario, %d veces "no escuché nada", %d llamadas a Claude (gasto total normal de '
             'esas llamadas US$ %.3f; por modo/modelo: %s)' % (len(tus), nada, n_claude, costo, _top(modelos, 6, '%s %d')))
    if primeras:
        p = sorted(primeras)
        lentas = [x for x in p if x > 5]
        L.append('Tiempo hasta la primera palabra de Claude: mediana %.1f s, 90%% bajo %.1f s, %d de %d sobre 5 s' % (
            p[len(p) // 2], p[min(len(p) - 1, int(len(p) * 0.9))], len(lentas), len(p)))
    if cortadas:
        L.append('Frases que parecen cortadas a la mitad (%d): %s' % (len(cortadas), '; '.join(
            '"%s"' % f[:80] for f in cortadas[-8:])))
    rep = collections.Counter(normalizar(f) for f in tus)
    rep = collections.Counter({k: c for k, c in rep.items() if c >= 3 and len(k.split()) >= 2})
    if rep:
        L.append('Frases dichas 3 o más veces: ' + _top(rep, 8))
    if fallas_log:
        L.append('Errores y fallas en el log (mensaje, veces): ' + _top(fallas_log, 10))

    # claudia-errores.log: inicios y caídas (tracebacks)
    try:
        err = open(ruta_errores or ERRORES, encoding='utf-8', errors='replace').read().splitlines()
    except OSError:
        err = []
    limite = (dt.datetime.now() - dt.timedelta(days=dias)).strftime('%Y-%m-%d')
    inicios = sum(1 for x in err if 'Claudia inició' in x and x[:10] >= limite)
    excepciones = collections.Counter()
    fecha = ''                    # caídas 28-10: solo las excepciones de los últimos `dias` (antes contaba todo el log)
    for i, x in enumerate(err):
        if re.match(r'^20\d\d-\d\d-\d\d ', x):
            fecha = x[:10]
        if not fecha or fecha < limite:   # cierres COM 11-11: lo de antes de la 1.ª fecha (23-10, D:\Claudia) es viejo
            continue
        if re.match(r'^[A-Za-z_.]*(Error|Exception|Fault)\b', x.strip()) or x.startswith('Fatal Python error'):
            donde = ''
            for y in reversed(err[max(0, i - 12):i]):
                mm = re.search(r'File "[^"]*\\([^"\\]+)", line (\d+), in (\S+)', y)
                if mm and 'site-packages' not in y:
                    donde = ' (%s:%s %s)' % mm.groups()
                    break
            excepciones[re.sub(r'0x[0-9A-Fa-f]+', '0x…', x.strip())[:100] + donde] += 1
    # caídas 28-10: "inicios" NO son caídas (casi todos son reinicios a mano tras cambios o el PC que se apagó);
    # "Windows fatal exception: code 0x8001010e/0x800706ba/0x800706be/0x80070005" son avisos de COM que Windows ya
    # manejó (faulthandler los anota igual) y Claudia siguió andando
    L.append('ERRORES (claudia-errores.log): %d inicios de Claudia en %d días (incluye reinicios a mano tras cambios '
             'y apagados del PC: no son caídas por sí solos)' % (inicios, dias))
    if excepciones:
        L.append('Excepciones (mensaje y dónde, veces): ' + _top(excepciones, 8, '%s (%d)'))
    if informe_anterior:
        L.append('Mejoras ya propuestas la semana pasada (no las repitas salvo que sigan pasando): ' + '; '.join(
            m.get('titulo', '') for m in informe_anterior[:MAX_MEJORAS]))
    texto = '\n'.join(L)
    return texto[:MAX_TEXTO]


def _json_de(texto):
    m = re.search(r'\{.*\}', texto or '', re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except ValueError:
        return None


def _limpiar_mejoras(lista):
    res = []
    for m in lista or []:
        if not isinstance(m, dict) or not str(m.get('titulo', '')).strip():
            continue
        prio = normalizar(m.get('prioridad', 'media'))
        limpia = {'titulo': ' '.join(str(m['titulo']).split())[:90].rstrip(' .'),
                  'detalle': str(m.get('detalle', '')).strip()[:1200],
                  'area': str(m.get('area', '')).strip()[:120],
                  'prioridad': prio if prio in ('alta', 'media', 'baja') else 'media',
                  'tipo': 'codigo'}
        # automejora semanal (29-10): "ajuste" solo si la regla pasa la validación (forma y seguridad; si ya existe
        # o la rechazaste se ve al contarlas). Si no, queda como idea de código (solo para Claude Code).
        if normalizar(str(m.get('tipo', ''))) == 'ajuste':
            p, motivo = validar_ajuste(m.get('ajuste'), desde_claude=True)
            if p:
                limpia['tipo'] = 'ajuste'
                limpia['ajuste'] = dict({k: v for k, v in p.items() if k not in ('tipo', 'veces')}, clase=p['tipo'])
            else:
                limpia['nota'] = 'ajuste descartado: %s' % motivo
        res.append(limpia)
    orden = {'alta': 0, 'media': 1, 'baja': 2}
    return sorted(res, key=lambda m: orden[m['prioridad']])[:MAX_MEJORAS]


def modelo_seguro(modelo):
    """Nunca Opus: cualquier cosa que no sea haiku o sonnet queda en sonnet."""
    m = normalizar(modelo)
    return 'haiku' if 'haiku' in m else 'sonnet'


def armar_args(claude_exe, modelo):
    """Mismo estilo que los pedidos de Claudia: cwd trabajo\\, sin MCP, sin CLAUDE.md, sin herramientas, sin
 --add-dir. El texto va por la entrada estándar (no en la línea de comandos)."""
    args = [claude_exe, '-p', '--output-format', 'json', '--model', modelo_seguro(modelo),
            '--system-prompt', SISTEMA, '--tools', '', '--strict-mcp-config', '--mcp-config', MCP_VACIO,
            '--setting-sources', 'project', '--no-session-persistence']
    if os.path.exists(AJUSTES):
        args += ['--settings', AJUSTES]
    return args


def llamar_claude(claude_exe, texto, modelo='sonnet', espera=240):
    """Una llamada a Claude. Devuelve (texto de la respuesta, usage, US$, segundos). Lanza excepción si falla."""
    inicio = time.time()
    p = subprocess.run(armar_args(claude_exe, modelo), input=texto, cwd=TRABAJO, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=espera,
                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    try:
        r = json.loads(p.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise RuntimeError('respuesta rara de Claude (código %s): %s' % (p.returncode, (p.stderr or p.stdout)[:200]))
    if r.get('is_error'):
        raise RuntimeError('Claude devolvió error: %s' % str(r.get('result'))[:200])
    return r.get('result') or '', r.get('usage') or {}, float(r.get('total_cost_usd') or 0), time.time() - inicio


def _markdown(fecha, resumen, mejoras, modelo, costo, datos):
    L = ['# Automejoras de Claude · %s' % fecha, '',
         'Informe semanal automático (modelo %s, US$ %.4f). Claude no cambia su propio código: para aplicar una '
         'mejora, pídesela a Claude Code (por ejemplo: "aplica la mejora 2 de informes\\automejoras_%s.md").'
         % (modelo, costo, fecha), '', '## Resumen de la semana', '', resumen or '(sin resumen)', '', '## Mejoras', '']
    if not mejoras:
        L.append('No hay mejoras nuevas esta semana.')
    for i, m in enumerate(mejoras, 1):
        if m.get('tipo') == 'ajuste':
            tipo = 'ajuste seguro (Claude lo puede aplicar sola si le dices "sí": %s)' % frase_ajuste(
                dict(m['ajuste'], tipo=m['ajuste'].get('clase')))
        else:
            tipo = 'cambio de código (para Claude Code; Claude nunca lo aplica sola)'
            if m.get('nota'):
                tipo += ' · %s' % m['nota']
        L += ['### %d. %s' % (i, m['titulo']), '', '- Prioridad: %s' % m['prioridad'],
              '- Tipo: %s' % tipo, '- Dónde: %s' % (m['area'] or '?'), '', m['detalle'], '']
    L += ['## Datos que se le enviaron a Claude', '', '```', datos, '```', '']
    return '\n'.join(L)


def informe_semanal(claude_exe, modelo='sonnet', dias=7, log=None, llamar=None, hoy=None):
    """Arma el resumen, llama a Claude UNA vez y guarda informe + lista. Devuelve el informe (dict) o None.
 llamar: para las pruebas (reemplaza a llamar_claude)."""
    log = log or (lambda m, c='': None)
    hoy = _hoy(hoy)
    d = cargar()
    d['ultimo_intento_informe'] = hoy             # aunque falle: no reintentar en cada rato tranquilo de hoy
    guardar(d)
    datos = resumen_para_claude(dias, informe_anterior=d['informe'].get('mejoras'))
    modelo = modelo_seguro(modelo)
    try:
        texto, u, costo, seg = (llamar or llamar_claude)(claude_exe, datos, modelo)
    except Exception as e:
        log('Automejoras: no pude hacer el informe semanal (%s)' % e, 'a')
        return None
    log('Tokens (automejoras, %s, turno -): entrada %s + caché nueva %s + caché leída %s, salida %s, US$ %.4f' % (
        modelo, u.get('input_tokens', 0), u.get('cache_creation_input_tokens', 0), u.get('cache_read_input_tokens', 0),
        u.get('output_tokens', 0), costo), 'g')
    r = _json_de(texto)
    if not isinstance(r, dict):
        log('Automejoras: Claude no devolvió una lista que entienda: %s' % (texto or '')[:150], 'a')
        return None
    mejoras = _limpiar_mejoras(r.get('mejoras'))
    os.makedirs(INFORMES, exist_ok=True)
    archivo = os.path.join(INFORMES, 'automejoras_%s.md' % hoy)
    with open(archivo, 'w', encoding='utf-8') as f:
        f.write(_markdown(hoy, str(r.get('resumen', '')).strip(), mejoras, modelo, costo, datos))
    inf = {'fecha': hoy, 'archivo': os.path.relpath(archivo, BASE), 'resumen': str(r.get('resumen', '')).strip()[:600],
           'mejoras': mejoras, 'modelo': modelo, 'costo_usd': round(costo, 4), 'segundos': round(seg, 1),
           'caracteres_enviados': len(datos)}
    d = cargar()
    d['informe'] = inf
    d['ultimo_intento_informe'] = hoy
    guardar(d)
    log('Automejoras: informe semanal listo (%d mejoras, %s, US$ %.4f, %.0f s) en %s' % (
        len(mejoras), modelo, costo, seg, inf['archivo']), 'm')
    return inf
