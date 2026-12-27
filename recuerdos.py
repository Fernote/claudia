"""Memoria propia de Claude y diario de errores (sin llamadas extra a Claude).

- memoria\\memoria.json: hechos cortos del usuario {texto, categoria, fecha, usos, capa, vence}.
 Capas (11-11): "siempre" o "temporal" (vence a los pocos días y pasa a memoria\\memoria_archivo.json).
- memoria\\habitos.json: contadores locales (música, juegos, programas, horarios). Al repetirse 3 veces
 se guarda un hecho del tipo "suele escuchar d4vd".
- memoria\\diario.jsonl: una línea por evento (fue_a_claude, no_entendio, error, correccion, casi_nombre, lento).
 Máximo ~2 MB y 30 días (lo recorta limpieza.py y también este módulo al escribir).
"""
import datetime as dt
import difflib
import json
import os
import re

import datos_trabajo as DT     # 20-11: datos del trabajo en memoria (no se suben al repositorio)
import threading
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
CARPETA = os.path.join(BASE, 'memoria')
CATEGORIAS = ('gusto', 'dato', 'habito', 'persona', 'trabajo')
MAX_HECHOS = 300
MAX_RECUERDOS_PROMPT = 8
MAX_CHARS_PROMPT = 220              # medido: ~2,1 caracteres por token -> ~100 tokens como mucho
DIARIO_MAX_BYTES = 2 * 1024 * 1024
DIARIO_DIAS = 30
UMBRAL_HABITO = 3
_lock = threading.RLock()


def rutas():
    return (os.path.join(CARPETA, 'memoria.json'), os.path.join(CARPETA, 'habitos.json'),
            os.path.join(CARPETA, 'diario.jsonl'))


def usar_carpeta(carpeta):
    """Cambia la carpeta de datos (lo usan las pruebas)."""
    global CARPETA
    CARPETA = carpeta


def normalizar(t):
    t = unicodedata.normalize('NFD', (t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'[^a-z0-9ñ ]+', ' ', t).strip()


VACIAS = set('''a al algo como con de del el ella ellos en es esa ese eso esta este esto fue ha la las le les lo los
me mi mis muy no o para pero por que se si sin su sus te tu tus un una uno unos y ya yo usuario
mas tiene tengo hay ser son era cual cuando donde quien gusta gustan encanta encantan suele llama mucho muchisimo
harto bastante tambien siempre'''.split())


def palabras(t):
    return {w for w in normalizar(t).split() if len(w) >= 3 and w not in VACIAS}


def _leer_json(ruta, defecto):
    try:
        with open(ruta, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return defecto


def _escribir_json(ruta, datos):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    import archivo_seguro               # 26-11: temporal propio por hilo + reintentos (antes: ruta.tmp + 5 intentos)
    archivo_seguro.escribir_json(ruta, datos, ensure_ascii=False, indent=1)


# ----------------------------------------------------------------- memoria
SENSIBLE = re.compile(r'\b(salud|enferm\w*|diagnost\w*|medic\w*|remedio\w*|pastilla\w*|depresi\w*|ansiedad|'
                      r'psiquiatr\w*|psicolog\w*|terapia|cancer|diabet\w*|embaraz\w*|contrasena\w*|clave\w*|password|'
                      r'pin|tarjeta\w*|cuenta (bancaria|corriente|rut)|banco\w*|sueldo|salario|deuda\w*|credito\w*|'
                      r'rut|pasaporte|direccion exacta|sexual\w*)\b')


def es_sensible(texto):
    return bool(SENSIBLE.search(normalizar(texto)))


def categoria_de(texto):
    n = normalizar(texto)
    if re.search(r'\b(gusta\w*|encanta\w*|prefiere|favorit\w*|odia|ama|disfruta|fan)\b', n):
        return 'gusto'
    if re.search(r'\b(suele|siempre|cada (dia|noche|manana)|todos los|juega|escucha)\b', n):
        return 'habito'
    if re.search(r'\b(trabaj\w*|oficina|jefe|empresa|' + DT.EMPRESA_RE + r'|reunion\w*|proyecto|cliente)\b', n):
        return 'trabajo'
    if re.search(r'\b(herman\w*|mama|papa|madre|padre|pareja|polola|pololo|novi\w*|espos\w*|amig\w*|hij\w*|'
                 r'prim\w*|ti[oa]s?|abuel\w*|perr\w*|gat\w*|mascota|se llama)\b', n):
        return 'persona'
    return 'dato'


def a_tercera_persona(t):
    """'me gusta el sushi' -> 'le gusta el sushi' (cambios simples, solo lo más común)."""
    t = t.strip().strip(' .,;:!?¡¿"\'').strip()
    t = re.sub(r'^(yo\s+)', '', t, flags=re.I)
    cambios = [(r'\bme (gusta|gustan|encanta|encantan|carga|cargan|molesta|molestan|llamo|dicen)\b', r'le \1'),
               (r'\bmis\b', 'sus'), (r'\bmi\b', 'su'), (r'\bconmigo\b', 'con él')]
    for a, b in cambios:
        t = re.sub(a, b, t, flags=re.I)
    verbos = {'soy': 'es', 'estoy': 'está', 'tengo': 'tiene', 'trabajo': 'trabaja', 'vivo': 'vive',
              'juego': 'juega', 'prefiero': 'prefiere', 'odio': 'odia', 'uso': 'usa', 'escucho': 'escucha',
              'estudio': 'estudia', 'amo': 'ama', 'suelo': 'suele', 'veo': 've', 'como': 'come', 'tomo': 'toma'}
    m = re.match(r'^(no\s+)?(\w+)\b', t, flags=re.I)
    if m and m.group(2).lower() in verbos:
        t = t[:m.start(2)] + verbos[m.group(2).lower()] + t[m.end(2):]
    return t


def a_segunda_persona(t):
    """'le gusta el sushi' -> 'te gusta el sushi' (para decirlo en voz alta)."""
    t = re.sub(r'^(al usuario|a él)\s+(le|les)\b', 'te', t, flags=re.I)
    t = re.sub(r'^el usuario\s+', '', t, flags=re.I)
    t = re.sub(r'\ble (gusta|gustan|encanta|encantan|carga|cargan|molesta|molestan|dicen)\b', r'te \1', t, flags=re.I)
    t = re.sub(r'\bsus\b', 'tus', t, flags=re.I)
    t = re.sub(r'\bsu\b', 'tu', t, flags=re.I)
    verbos = {'es': 'eres', 'está': 'estás', 'tiene': 'tienes', 'trabaja': 'trabajas', 'vive': 'vives',
              'juega': 'juegas', 'prefiere': 'prefieres', 'odia': 'odias', 'usa': 'usas', 'escucha': 'escuchas',
              'estudia': 'estudias', 'ama': 'amas', 'suele': 'sueles', 've': 'ves', 'come': 'comes', 'toma': 'tomas',
              'va': 'vas', 'anda': 'andas'}
    # 11-11: también con el cuándo adelante ("hoy está cansado" -> "hoy estás cansado")
    m = re.match(r'^((?:hoy|ahora|mañana|manana|pasado mañana|esta (?:tarde|noche|mañana|semana)|'
                 r'este fin de semana|el (?:lunes|martes|miércoles|jueves|viernes|sábado|domingo))\s+)?(no\s+)?(\w+)\b',
                 t, flags=re.I)
    if m and m.group(3).lower() in verbos:
        t = t[:m.start(3)] + verbos[m.group(3).lower()] + t[m.end(3):]
    return t


# ----------------------------------------------------------------- capas (11-11, "_antes_memoriacapas")
# Cada recuerdo tiene capa "siempre" (gustos, nombres, personas, hábitos) o "temporal" (lo de hoy o de estos días:
# "está cansado", "tiene reunión a las 4", "va a jugar más tarde"), que trae 'vence' (AAAA-MM-DD, último día en que
# vale). Se decide con reglas locales (sin tokens). Al pasar su fecha, el recuerdo deja de ir al prompt y se ARCHIVA
# en memoria\memoria_archivo.json (no se borra). Lo "olvidado" por voz y lo que dijiste "no" también va al archivo.
CAPAS = ('siempre', 'temporal')
DIAS_TEMPORAL = 3                    # plan sin fecha clara ("va a ordenar la pieza", "tiene examen"): 3 días
MAX_ARCHIVO = 2000
MAX_POR_CONFIRMAR = 5
_DIAS_SEMANA = ('lunes', 'martes', 'miercoles', 'jueves', 'viernes', 'sabado', 'domingo')
_NUM = r'(?:\d{1,2}|una|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce)'
# lo que siempre vale gana: "todos los lunes juega", "suele jugar en la noche", "nunca quiere reguetón"
_SIEMPRE = re.compile(r'\b(siempre|suele\w*|todos los|todas las|cada (dia|noche|manana|tarde|semana|mes|ano|vez)|'
                      r'nunca|jamas|los (%s)|por las (mananas|tardes|noches)|en las (mananas|tardes|noches))\b'
                      % '|'.join(_DIAS_SEMANA))
_HOY = re.compile(r'\b(hoy|ahora mismo|ahorita|en este momento|en un rato|al rato|mas tarde|luego|'
                  r'esta (tarde|noche|manana)|anoche|ayer|a las? %s\b|en %s (minutos?|horas?)|en (media|una) hora)\b'
                  % (_NUM, _NUM))
_MANANA = re.compile(r'(?<!la )(?<!las )(?<!cada )(?<!esta )(?<!pasado )\bmanana\b')
_PASADO_MANANA = re.compile(r'\bpasado manana\b')
_SEMANA = re.compile(r'\b(esta semana|este (fin de semana|finde)|el (fin de semana|finde))\b')
_PROXIMA_SEMANA = re.compile(r'\b(la (proxima|otra) semana|la semana que viene)\b')
_DIA_NOMBRADO = re.compile(r'\b(?:el|este|esta|el proximo|este proximo) (%s)\b' % '|'.join(_DIAS_SEMANA))
_EN_DIAS = re.compile(r'\ben (\d{1,2}|dos|tres|cuatro|cinco) dias\b')
_ESTADO = re.compile(r'\b(esta|estoy|anda|ando|se siente|me siento|quedo|quede)\s+(muy |super |medio |un poco |re )?'
                     r'(cansad\w*|agotad\w*|con sueno|aburrid\w*|ocupad\w*|enojad\w*|molest[oa]s?|triste|'
                     r'estresad\w*|apurad\w*|resfriad\w*|feliz|content[oa]s?|nervios[oa]s?|con hambre|con flojera|'
                     r'con frio|con calor|con pena|desvelad\w*|de mal humor|de buen humor)\b')
_PLAN = re.compile(r'\b(va|voy|vas|iba|van) a \w+(ar|er|ir)\b|\b(tiene|tengo) (una |un )?(reunion|cita|examen|'
                   r'prueba|entrevista|control|turno|partido|junta)\b')
_PALABRAS_NUM = {'dos': 2, 'tres': 3, 'cuatro': 4, 'cinco': 5}


def capa_de(texto, hoy=None):
    """Reglas locales (0 tokens): ('siempre', None) o ('temporal', 'AAAA-MM-DD' = último día en que vale).
 `hoy` = fecha desde la que se cuenta (date o 'AAAA-MM-DD'; por defecto hoy)."""
    if isinstance(hoy, str):
        try:
            hoy = dt.date.fromisoformat(hoy[:10])
        except ValueError:
            hoy = None
    hoy = hoy or dt.date.today()
    n = normalizar(texto)
    if not n or _SIEMPRE.search(n):
        return 'siempre', None
    dias = []
    if _HOY.search(n) or _ESTADO.search(n):
        dias.append(1)                   # vale hoy y mañana; pasado mañana se archiva
    if _MANANA.search(n):
        dias.append(2)
    if _PASADO_MANANA.search(n):
        dias.append(3)
    if _SEMANA.search(n):
        dias.append(7 - hoy.weekday())   # hasta el lunes que viene
    if _PROXIMA_SEMANA.search(n):
        dias.append(14 - hoy.weekday())
    for m in _DIA_NOMBRADO.finditer(n):
        d = (_DIAS_SEMANA.index(m.group(1)) - hoy.weekday()) % 7
        if d == 0 and 'proximo' in m.group(0):
            d = 7
        dias.append(d + 1)
    for m in _EN_DIAS.finditer(n):
        v = m.group(1)
        dias.append(min(30, (int(v) if v.isdigit() else _PALABRAS_NUM[v]) + 1))
    if not dias and _PLAN.search(n):
        dias.append(DIAS_TEMPORAL)
    if not dias:
        return 'siempre', None
    return 'temporal', (hoy + dt.timedelta(days=max(dias))).isoformat()


def vencido(h, hoy=None):
    hoy = hoy or dt.date.today().isoformat()
    return h.get('capa') == 'temporal' and bool(h.get('vence')) and h['vence'] < hoy


def cuando_dicho(h, hoy=None):
    """' (dicho hoy)' / ' (dicho ayer)' / ' (dicho el 09-11)': para que Claude sepa a qué 'hoy' se refiere."""
    hoy = hoy or dt.date.today()
    try:
        f = dt.date.fromisoformat(str(h.get('fecha') or '')[:10])
    except ValueError:                                  # 26-11: fecha null/número = sin "(dicho ...)"
        return ''
    if f == hoy:
        return ' (dicho hoy)'
    if f == hoy - dt.timedelta(days=1):
        return ' (dicho ayer)'
    return ' (dicho el %s)' % f.strftime('%d-%m')


def parecido(a, b):
    """0..1: qué tan parecidos son dos hechos (texto normalizado y palabras en común)."""
    na, nb = normalizar(a), normalizar(b)
    if not na or not nb:
        return 0.0
    r = difflib.SequenceMatcher(None, na, nb).ratio()
    pa, pb = palabras(a), palabras(b)
    if pa and pb:                                   # "sushi" y "sashimi" se escriben parecido pero no son lo mismo
        r = (r + len(pa & pb) / max(len(pa), len(pb))) / 2
    return r


# memoria por significado (semantica.py, ~76 MB de RAM, <1 ms por pedido). claudia.py pone USAR_SEMANTICA según
# "memoria_semantica" de config.json; si el modelo no está o falla, se usa solo la comparación por palabras.
USAR_SEMANTICA = False
SEMANTICA_UMBRAL = 0.3


def _semantica():
    if not USAR_SEMANTICA:
        return None
    try:
        import semantica
        return semantica.obtener()
    except Exception:
        return None


class Memoria:
    _vencidos_revisados = ''             # (por si una prueba la arma con __new__ sin __init__)
    por_confirmar = ()

    @property
    def ruta_archivo(self):
        return os.path.join(os.path.dirname(self.ruta), 'memoria_archivo.json')

    def __init__(self):
        self.ruta = rutas()[0]
        self.hechos = _leer_json(self.ruta, [])
        if not isinstance(self.hechos, list):
            self.hechos = []
        # 26-11 (_antes_pruebas_fuertes2): memoria.json editado a mano o dañado (un texto suelto, un recuerdo sin
        # "texto", "fecha": null) hacía fallar Memoria() entera ("No pude abrir la memoria") o cada pedido a Claude
        self.hechos = [h for h in self.hechos if isinstance(h, dict) and isinstance(h.get('texto'), str)
                       and h['texto'].strip()]
        for h in self.hechos:
            if not isinstance(h.get('fecha'), str):
                h['fecha'] = ''
            if h.get('vence') is not None and not isinstance(h.get('vence'), str):
                h.pop('vence')
            if not isinstance(h.get('usos', 0), (int, float)):
                h['usos'] = 0
        self.por_confirmar = []          # lo "para siempre" que Claude dedujo y espera tu sí/no (solo en memoria)
        self._vencidos_revisados = ''
        self.migrados = self.migrar()
        self.vencer()

    def guardar(self):
        with _lock:
            _escribir_json(self.ruta, self.hechos)

    # --- capas (11-11)
    def migrar(self):
        """Recuerdos de antes del 11-11 (sin 'capa'): se clasifican con las reglas, contando desde el día en que se
 guardaron. Antes, una copia completa en memoria\\memoria_antes_capas.json (una sola vez). No se pierde
 ninguno: los temporales ya vencidos pasan al archivo en vencer()."""
        sin_capa = [h for h in self.hechos if isinstance(h, dict) and h.get('capa') not in CAPAS]
        if not sin_capa:
            return 0
        with _lock:
            copia = os.path.join(os.path.dirname(self.ruta), 'memoria_antes_capas.json')
            if not os.path.exists(copia):
                try:
                    _escribir_json(copia, self.hechos)
                except OSError:
                    pass
            for h in sin_capa:
                capa, vence = capa_de(h.get('texto', ''), h.get('fecha'))
                if h.get('categoria') == 'habito':
                    capa, vence = 'siempre', None          # "suele abrir YouTube": hábito contado, siempre vale
                h['capa'] = capa
                if vence:
                    h['vence'] = vence
            self.guardar()
        return len(sin_capa)

    def archivo(self):
        datos = _leer_json(self.ruta_archivo, [])
        return datos if isinstance(datos, list) else []

    def archivar(self, hechos, motivo):
        """Pasa recuerdos al archivo (no se borran). motivo: vencido | olvidado | rechazado | sobra."""
        if not hechos:
            return
        with _lock:
            arch = self.archivo()
            hoy = dt.date.today().isoformat()
            for h in hechos:
                a = dict(h)
                a['archivado'] = hoy
                a['motivo'] = motivo
                arch.append(a)
            _escribir_json(self.ruta_archivo, arch[-MAX_ARCHIVO:])

    def vencer(self, hoy=None):
        """Archiva los temporales cuya fecha ya pasó. Devuelve cuántos. (Revisa una vez por día, salvo `hoy`.)"""
        dia = hoy or dt.date.today().isoformat()
        if hoy is None and self._vencidos_revisados == dia:
            return 0
        with _lock:
            viejos = [h for h in self.hechos if vencido(h, dia)]
            if viejos:
                self.archivar(viejos, 'vencido')
                self.hechos = [h for h in self.hechos if not vencido(h, dia)]
                self.guardar()
            self._vencidos_revisados = dia
        return len(viejos)

    def por_capa(self):
        """(siempre, temporales vigentes), cada lista ordenada como se dice en voz alta."""
        self.vencer()
        siempre = sorted([h for h in self.hechos if h.get('capa', 'siempre') != 'temporal'],
                         key=lambda h: -h.get('usos', 0))
        temporales = sorted([h for h in self.hechos if h.get('capa') == 'temporal'],
                            key=lambda h: h.get('fecha', ''), reverse=True)
        return siempre, temporales

    def proponer(self, texto, origen='claude'):
        """Lo que Claude dedujo ([RECORDAR: ...]). Lo temporal se guarda enseguida (vence solo); lo "para siempre"
 nuevo queda en por_confirmar hasta tu sí. Devuelve (estado, hecho_o_texto):
 'guardado' | 'ya' (ya lo sabía) | 'pendiente' | 'rechazado' (ya dijiste que no) | 'nada' (sensible/vacío)."""
        texto = re.sub(r'\s+', ' ', (texto or '')).strip(' .,;:"\'')[:140]
        if len(normalizar(texto)) < 3 or es_sensible(texto):
            return 'nada', None
        capa, _ = capa_de(texto)
        if capa == 'temporal':
            h, nuevo = self.agregar(texto, origen=origen)
            return ('guardado' if nuevo else 'ya'), h
        if any(parecido(h['texto'], texto) >= 0.8 for h in self.hechos):
            h, _ = self.agregar(texto, origen=origen)
            return 'ya', h
        if any(a.get('motivo') == 'rechazado' and parecido(a.get('texto', ''), texto) >= 0.8 for a in self.archivo()):
            return 'rechazado', None
        with _lock:
            if not any(parecido(p, texto) >= 0.8 for p in self.por_confirmar):
                self.por_confirmar = (list(self.por_confirmar) + [texto])[-MAX_POR_CONFIRMAR:]
        return 'pendiente', texto

    def siguiente_por_confirmar(self):
        with _lock:
            if not self.por_confirmar:
                return None
            primero, self.por_confirmar = self.por_confirmar[0], list(self.por_confirmar[1:])
            return primero

    def rechazar(self, texto):
        """Dijiste "no" a guardarlo: va al archivo como 'rechazado' y no se vuelve a preguntar."""
        self.archivar([{'texto': texto, 'categoria': categoria_de(texto), 'fecha': dt.date.today().isoformat(),
                        'usos': 0, 'capa': 'siempre'}], 'rechazado')

    def agregar(self, texto, categoria=None, origen='voz', capa=None):
        """Guarda un hecho. Devuelve (hecho, nuevo) o (None, False) si es sensible o vacío.
 Si ya hay uno muy parecido (difflib >= 0,8), no lo duplica: actualiza la fecha (y la capa/vencimiento).
 `capa` None = la deciden las reglas locales (capa_de); los hábitos contados son siempre."""
        texto = re.sub(r'\s+', ' ', (texto or '')).strip(' .,;:"\'')
        if len(normalizar(texto)) < 3 or es_sensible(texto):
            return None, False
        texto = texto[:140]
        if capa in CAPAS:
            vence = capa_de(texto)[1] if capa == 'temporal' else None
            if capa == 'temporal' and not vence:
                vence = (dt.date.today() + dt.timedelta(days=DIAS_TEMPORAL)).isoformat()
        elif origen == 'habito' or categoria == 'habito':
            capa, vence = 'siempre', None
        else:
            capa, vence = capa_de(texto)
        with _lock:
            for h in self.hechos:
                if parecido(h['texto'], texto) >= 0.8:
                    h['fecha'] = dt.date.today().isoformat()
                    if len(texto) > len(h['texto']) and origen != 'habito':
                        h['texto'] = texto             # la versión más completa
                    if capa == 'siempre' and h.get('capa') == 'temporal':
                        h['capa'] = 'siempre'          # lo dijiste sin fecha: pasa a "para siempre"
                        h.pop('vence', None)
                    elif capa == 'temporal' and h.get('capa') == 'temporal':
                        h['vence'] = max(h.get('vence') or '', vence)
                    self.guardar()
                    return h, False
            h = {'texto': texto, 'categoria': categoria if categoria in CATEGORIAS else categoria_de(texto),
                 'fecha': dt.date.today().isoformat(), 'usos': 0, 'capa': capa}
            if vence:
                h['vence'] = vence
            self.hechos.append(h)
            if len(self.hechos) > MAX_HECHOS:          # se van los menos usados y más antiguos (al archivo)
                self.hechos.sort(key=lambda x: (x.get('usos', 0), x.get('fecha', '')))
                self.archivar(self.hechos[:-MAX_HECHOS], 'sobra')
                self.hechos = self.hechos[-MAX_HECHOS:]
            self.guardar()
            return h, True

    def mas_parecido(self, consulta):
        """(hecho, puntaje 0..1). Cuentan las palabras con contenido ("hermana", "sushi"), no "me gusta"."""
        mejor, puntaje = None, 0.0
        nc = palabras(consulta)
        for h in self.hechos:
            if nc:
                p = len(nc & palabras(h['texto'])) / len(nc) + parecido(h['texto'], consulta) / 100
            else:
                p = difflib.SequenceMatcher(None, normalizar(h['texto']), normalizar(consulta)).ratio()
                p = p if p >= 0.75 else 0.0
            if p > puntaje:
                mejor, puntaje = h, p
        return mejor, puntaje

    def buscar(self, consulta, minimo=0.5):
        """El recuerdo vigente más parecido a "lo de la reunión" (o None)."""
        self.vencer()
        h, p = self.mas_parecido(consulta)
        return h if h is not None and p >= minimo else None

    def olvidar_hecho(self, h):
        """Saca ese recuerdo de la memoria (deja de usarse) y lo pasa al archivo como 'olvidado'."""
        with _lock:
            if h not in self.hechos:
                return None
            self.hechos.remove(h)
            self.archivar([h], 'olvidado')
            self.guardar()
            return h['texto']

    def olvidar(self, consulta):
        """Olvida el hecho más parecido (al archivo). Devuelve su texto o None si nada se parece."""
        with _lock:
            h = self.buscar(consulta)
            return self.olvidar_hecho(h) if h is not None else None

    def borrar_todo(self):
        with _lock:
            n = len(self.hechos)
            self.hechos = []
            self.guardar()
            return n

    def relevantes(self, pedido, n=MAX_RECUERDOS_PROMPT, excluir=(), solo_relevantes=False):
        """Los n hechos más útiles para este pedido: primero los que comparten palabras o significado
 (memoria semántica, si está activada), luego los más usados. solo_relevantes (20-11, conversación barata):
 sin el relleno de "los más usados" cuando nada tiene que ver con el pedido (ahorra ~50 tokens por turno)."""
        pp = palabras(pedido)
        self.vencer()                                   # lo vencido ya no va al prompt (11-11)
        hoy = dt.date.today().isoformat()
        cand = [h for h in self.hechos if h['texto'] not in excluir and not vencido(h, hoy)]
        ayer = (dt.date.today() - dt.timedelta(days=1)).isoformat()
        sem = _semantica()
        con_puntaje = []
        for i, h in enumerate(cand):
            comun = len(pp & palabras(h['texto'])) if pp else 0
            if sem is not None and pedido:
                try:
                    s = sem.similitud(pedido, h['texto'])
                    if s >= SEMANTICA_UMBRAL:
                        comun += s * 2                  # "¿qué música me gusta?" ~ "Le gusta d4vd"
                except Exception:
                    pass
            if h.get('capa') == 'temporal' and h.get('fecha', '') >= ayer:
                comun += 0.5                            # lo de hoy/ayer ("está cansado") va primero
            con_puntaje.append((comun, h.get('usos', 0), i, h))
        coinciden = sorted([c for c in con_puntaje if c[0] > 0], key=lambda c: (-c[0], -c[1], -c[2]))
        resto = sorted([c for c in con_puntaje if c[0] == 0], key=lambda c: (-c[1], -c[2]))
        elegidos = [c[3] for c in ((coinciden if solo_relevantes else coinciden + resto))[:n]]
        if coinciden:
            with _lock:
                for c in coinciden[:n]:
                    c[3]['usos'] = c[3].get('usos', 0) + 1
                self.guardar()
        return elegidos

    def linea_prompt(self, pedido, excluir=(), solo_relevantes=False):
        """'[Sabes del usuario: a; b; c]\\n' (compacta, ~100 tokens como mucho) y la lista de textos usados."""
        textos, partes = [], []
        largo = len('[Sabes del usuario: ]\n')
        for h in self.relevantes(pedido, excluir=excluir, solo_relevantes=solo_relevantes):
            # lo temporal lleva cuándo se dijo: "tiene reunión a las 4 (dicho ayer)" (11-11)
            parte = h['texto'] + (cuando_dicho(h) if h.get('capa') == 'temporal' else '')
            if largo + len(parte) + 2 > MAX_CHARS_PROMPT:
                break
            textos.append(h['texto'])
            partes.append(parte)
            largo += len(parte) + 2
        if not textos:
            return '', []
        return '[Sabes del usuario: %s]\n' % '; '.join(partes), textos


# marca que Claude agrega al final cuando el usuario revela algo útil: [RECORDAR: hecho]
MARCA = re.compile(r'\[\s*RECORDAR\s*:?\s*([^\]\[]*)\]?', re.I)


def extraer_marcas(texto):
    """Devuelve (texto sin las marcas, [hechos])."""
    hechos = [m.group(1).strip(' .') for m in MARCA.finditer(texto or '') if m.group(1).strip(' .')]
    limpio = MARCA.sub('', texto or '')
    return re.sub(r'[ \t]+\n|\s+$', lambda m: '\n' if '\n' in m.group(0) else '', limpio).rstrip(), hechos


def quitar_marcas(texto):
    return MARCA.sub('', texto or '')


# ----------------------------------------------------------------- hábitos
FRASES_HABITO = {'musica': 'suele escuchar %s', 'juego': 'juega %s', 'programa': 'suele abrir %s',
                 'horario': 'suele usar a Claude %s'}
FRANJAS = (('de madrugada', 0, 6), ('en la mañana', 6, 12), ('en la tarde', 12, 20), ('de noche', 20, 24))


def _bonito(valor):
    v = re.sub(r'\s+', ' ', valor.strip())
    return ' '.join(w if any(c.isdigit() for c in w) else w.capitalize() for w in v.split())


class Habitos:
    def __init__(self, memoria):
        self.memoria = memoria
        self.ruta = rutas()[1]
        self.datos = _leer_json(self.ruta, {})
        if not isinstance(self.datos, dict):
            self.datos = {}

    def contar(self, tipo, valor):
        """Suma 1 al contador. Si llega a 3, guarda el hábito en la memoria y lo devuelve."""
        clave = normalizar(valor)
        if not clave or len(clave) > 60:
            return None
        with _lock:
            grupo = self.datos.setdefault(tipo, {})
            grupo[clave] = grupo.get(clave, 0) + 1
            if len(grupo) > 200:                        # que no crezca sin fin
                for k in sorted(grupo, key=grupo.get)[:50]:
                    del grupo[k]
            n = grupo.get(clave, 0)
            _escribir_json(self.ruta, self.datos)
        if n == UMBRAL_HABITO:
            texto = FRASES_HABITO[tipo] % (valor if tipo == 'horario' else _bonito(valor))
            h, _ = self.memoria.agregar(texto, 'habito', origen='habito')
            return h
        return None

    def uso(self, cuando=None):
        """Marca la franja horaria de hoy (una vez por día)."""
        t = time.localtime(cuando or time.time())
        franja = next(f for f, a, b in FRANJAS if a <= t.tm_hour < b)
        hoy = time.strftime('%Y-%m-%d', t)
        with _lock:
            dias = self.datos.setdefault('dias_horario', {})
            vistos = dias.setdefault(franja, [])
            if hoy in vistos:
                return None
            vistos.append(hoy)
            dias[franja] = vistos[-40:]
        return self.contar('horario', franja)


# ----------------------------------------------------------------- diario de errores
TIPOS = ('fue_a_claude', 'no_entendio', 'error', 'correccion', 'casi_nombre', 'lento')
NOMBRES_BASE = ('claude', 'claudia')     # 04-11: sin 'claudio' (ya no es palabra para llamarla)
# palabras comunes que se parecen a los nombres pero no lo son
NO_NOMBRE = set('''claro clara claros mira miro misma mismo mismos chico chica cuidado jardin jarro jarra
miko claude nico niko claudio claudia mikku mikoo micu miqu niku biku
veis vais javier mari revisa revisar reviste avisan cuando adios audio'''.split())
# 11-11 ("_antes_despertar_claude"): veis/vais/javier/mari... son palabras comunes (videos, gente) que se parecen a
# "Claudia" y llenaban el diario como si fueran un "Claude" perdido (automejora del 07-11, falsa alarma).


def palabra_casi_nombre(texto, nombres=NOMBRES_BASE, umbral=0.6):
    """Si el comienzo de la frase se parece a Claude/Claudia (difflib >= 0,6), devuelve esa palabra."""
    ws = normalizar(texto).split()
    if ws and ws[0] in ('oye', 'hey', 'ey', 'hola', 'ya'):
        ws = ws[1:]
    if not ws:
        return None
    w = ws[0]
    if len(w) < 3 or w in NO_NOMBRE:
        return None
    if max(difflib.SequenceMatcher(None, w, n).ratio() for n in nombres) >= umbral:
        return w
    return None


class Diario:
    def __init__(self):
        self.ruta = rutas()[2]
        self.escritos = 0

    def registrar(self, tipo, **datos):
        if tipo not in TIPOS:
            return
        ev = {'t': time.strftime('%Y-%m-%d %H:%M:%S'), 'tipo': tipo}
        for k, v in datos.items():
            if isinstance(v, str):
                v = re.sub(r'\s+', ' ', v).strip()[:200]
            ev[k] = v
        try:
            with _lock:
                os.makedirs(os.path.dirname(self.ruta), exist_ok=True)
                with open(self.ruta, 'a', encoding='utf-8') as f:
                    f.write(json.dumps(ev, ensure_ascii=False) + '\n')
                self.escritos += 1
                if self.escritos % 50 == 0:
                    recortar_diario(self.ruta)
        except Exception:
            pass

    def eventos(self, dia=None):
        dia = dia or time.strftime('%Y-%m-%d')
        res = []
        try:
            with open(self.ruta, encoding='utf-8') as f:
                for linea in f:
                    try:
                        ev = json.loads(linea)
                    except ValueError:
                        continue
                    if ev.get('t', '').startswith(dia):
                        res.append(ev)
        except OSError:
            pass
        return res

    def borrar(self):
        with _lock:
            try:
                os.remove(self.ruta)
            except OSError:
                pass

    NOMBRES_TIPO = {'fue_a_claude': ('pedido que tuve que preguntarle a Claude', 'pedidos que tuve que preguntarle a Claude'),
                    'no_entendio': ('vez que no te entendí', 'veces que no te entendí'),
                    'error': ('error', 'errores'),
                    'correccion': ('corrección tuya', 'correcciones tuyas'),
                    'casi_nombre': ('vez que casi oí mi nombre', 'veces que casi oí mi nombre'),
                    'lento': ('respuesta lenta', 'respuestas lentas')}

    @staticmethod
    def _ejemplo(ev):
        if ev['tipo'] == 'casi_nombre':
            return ev.get('palabra', '')
        if ev['tipo'] == 'error':
            return ev.get('mensaje', '')
        return ev.get('frase', '')

    def resumen(self, dia=None, solo_errores=False):
        """Resumen hablado: conteos por tipo y los 3 ejemplos más repetidos."""
        evs = self.eventos(dia)
        if solo_errores:
            evs = [e for e in evs if e['tipo'] != 'fue_a_claude']
        if not evs:
            return ('Hoy no tuve errores anotados.' if solo_errores else 'Hoy no anoté nada en mi diario todavía.')
        cuenta = {}
        for e in evs:
            cuenta[e['tipo']] = cuenta.get(e['tipo'], 0) + 1
        partes = ['%d %s' % (c, self.NOMBRES_TIPO[t][0 if c == 1 else 1]) for t, c in
                  sorted(cuenta.items(), key=lambda x: -x[1])]
        ejemplos = {}
        for e in evs:
            ej = self._ejemplo(e)
            if ej:
                clave = normalizar(ej)[:60]
                if clave not in ejemplos:
                    ejemplos[clave] = [ej, 0]
                ejemplos[clave][1] += 1
        top = sorted(ejemplos.values(), key=lambda x: -x[1])[:3]
        texto = 'Hoy anoté ' + (', '.join(partes[:-1]) + ' y ' + partes[-1] if len(partes) > 1 else partes[0]) + '.'
        if top:
            texto += ' Lo más repetido: ' + '; '.join(
                '%s%s' % (ej[:70].rstrip(' .'), (' (%d veces)' % n) if n > 1 else '') for ej, n in top) + '.'
        return texto


def recortar_diario(ruta=None, max_bytes=DIARIO_MAX_BYTES, dias=DIARIO_DIAS):
    """Deja solo los últimos 30 días y como mucho ~2 MB. Devuelve bytes liberados."""
    ruta = ruta or rutas()[2]
    try:
        antes = os.path.getsize(ruta)
    except OSError:
        return 0
    limite = (dt.datetime.now() - dt.timedelta(days=dias)).strftime('%Y-%m-%d')
    with _lock:
        try:
            with open(ruta, encoding='utf-8', errors='replace') as f:
                todas = f.readlines()
        except OSError:
            return 0
        lineas = [l for l in todas if l[7:17] >= limite]          # '{"t": "AAAA-MM-DD ...'
        total, guardar = 0, []
        for l in reversed(lineas):
            total += len(l.encode('utf-8'))
            if antes > max_bytes and total > max_bytes * 0.8:   # deja margen para seguir escribiendo
                break
            guardar.append(l)
        guardar.reverse()
        if len(guardar) == len(todas):
            return 0
        tmp = ruta + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            f.writelines(guardar)
        os.replace(tmp, ruta)
    return max(0, antes - os.path.getsize(ruta))
