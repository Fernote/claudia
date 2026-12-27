"""Pensamientos en el globo (11-11, idea 9 de informes\\ideas_github_asistentes_20261111.md).

A veces el globo de Claude (o del personaje puesto) muestra, en otro estilo (nube de pensamiento, cursiva y entre
paréntesis), lo que piensa SIN decirlo: la tsundere dice "No es que me importe" y el globo muestra "(sí me importa)".
NUNCA se pronuncia: no pasa por la voz, la traducción, el celular ni el historial; solo va a estado_vivo.json
("globo_piensa") y main.js lo pinta con globo.html (clase "piensa").

Dos fuentes, casi sin tokens:
 a) frases locales por personaje y personalidad (pensamientos.json), tras una respuesta local (sin Claude);
 b) en respuestas de Claude, la marca opcional [PIENSA: ...], que se pide en el pedido (no en el prompt de sistema:
 así la caché no se rompe) solo de vez en cuando. Claudia la quita del texto (MARCA_COMPLETA en claudia.py) antes
 de hablar, traducir o guardar.

Config: "pensamientos" (true/false), "pensamientos_prob" (0..1, 0.3), "pensamientos_min_s" (tope: 1 cada 60 s),
"pensamientos_s" (segundos en el globo, 4.5). Voz: "Claude, no muestres tus pensamientos" / "muestra tus pensamientos".
"""
import json
import os
import random
import re
import threading
import time

CARPETA = os.path.dirname(os.path.abspath(__file__))
ARCHIVO = os.path.join(CARPETA, 'pensamientos.json')

# [PIENSA: ...] (también "[PIENSO: ...]", "[pensamiento: ...]"); el contenido no puede traer corchetes
MARCA = re.compile(r'\[\s*(?:PIENS[AO]|PENSAMIENTO)\s*:?\s*([^\]\[]*)\]', re.I)
MAX_LARGO = 90
RETRASO_S = 0.9            # tras callar: un respiro antes de "pensar" (el globo de lo dicho alcanza a irse)
VENCE_S = 45.0             # un pensamiento que no alcanzó a mostrarse en este rato se descarta

# pista que va al FINAL del pedido de ese turno (≈35 tokens; solo en los turnos sorteados)
PISTA = ('\n[Opcional, solo si calza con tu personalidad: al final, en una línea aparte, agrega '
         '[PIENSA: lo que piensas y NO dices, en español, máx. 8 palabras]. No se lee en voz alta.]')


def limpiar(p):
    """Deja el pensamiento listo para el globo: sin paréntesis/comillas de los bordes, sin enlaces ni marcas, corto.
 '' si no sirve."""
    p = re.sub(r'\s+', ' ', str(p or '')).strip()
    p = p.strip(' "\'«»“”()（）').strip()
    if not p or '[' in p or ']' in p or re.search(r'https?://|www\.', p, re.I):
        return ''
    if len(p) > MAX_LARGO:
        corte = p.rfind(' ', 0, MAX_LARGO - 1)
        p = p[:corte if corte > 20 else MAX_LARGO - 1].rstrip(' ,;:') + '…'
    return p


def extraer(texto):
    """(texto sin las marcas [PIENSA: ...], primer pensamiento limpio o ''). Nunca falla."""
    texto = str(texto or '')
    hallados = [limpiar(m) for m in MARCA.findall(texto)]
    if not hallados:
        return texto, ''
    limpio = MARCA.sub('', texto)
    limpio = re.sub(r'[ \t]+\n', '\n', limpio)
    limpio = re.sub(r'\n{3,}', '\n\n', limpio).strip()
    return limpio, next((h for h in hallados if h), '')


_BANCO = {'datos': None, 'mtime': None}


def banco():
    """pensamientos.json: {personaje: {personalidad: [frases]}}; "_todas" = para cualquier personaje. Se relee si
 cambia el archivo (se puede editar sin reiniciar)."""
    try:
        mt = os.path.getmtime(ARCHIVO)
    except OSError:
        return _BANCO['datos'] or {}
    if _BANCO['datos'] is None or mt != _BANCO['mtime']:
        try:
            with open(ARCHIVO, encoding='utf-8') as f:
                d = json.load(f)
            _BANCO['datos'] = d if isinstance(d, dict) else {}
        except Exception:
            _BANCO['datos'] = _BANCO['datos'] or {}
        _BANCO['mtime'] = mt
    return _BANCO['datos']


def frases_de(pj, pers):
    """Lista de frases para el personaje y su personalidad (sin la del personaje: las de "_todas")."""
    b = banco()
    pj, pers = str(pj or 'claude').lower(), str(pers or 'normal').lower()
    lista = ((b.get(pj) or {}).get(pers)) or ((b.get('_todas') or {}).get(pers)) or []
    return [x for x in (limpiar(f) for f in lista if isinstance(f, str)) if x]


def frase_local(pj, pers, rng=random):
    lista = frases_de(pj, pers)
    return rng.choice(lista) if lista else ''


def sorteo(prob, rng=random):
    try:
        prob = float(prob)
    except (TypeError, ValueError):
        prob = 0.3
    return prob > 0 and rng.random() < min(1.0, prob)


# "Claude, no muestres tus pensamientos" / "muestra lo que piensas" / "apaga los pensamientos" (frase normalizada:
# sin tildes ni signos). Solo frases cortas que hablan de SUS pensamientos (no "¿qué piensas de X?").
PEDIDO_VOZ = re.compile(
    r'^(?:(?:oye|claude|ya|ahora|porfa|por favor|mejor)\s+)*'
    r'(?:(?P<apagar>no (?:me )?(?:muestres|ensenes|pongas|digas)|deja de (?:mostrar(?:me)?|ensenar(?:me)?|poner)|'
    r'apaga|desactiva|quita|oculta|esconde|sin)|'
    r'(?P<encender>vuelve a (?:mostrar(?:me)?|ensenar(?:me)?)|muestra(?:me)?|ensena(?:me)?|activa|enciende|prende|'
    r'pon(?:me)?|con))\s+'
    r'(?:(?:tus|los|mis|sus)\s+)?(?:pensamientos?|lo que piensas|lo que (?:estas )?pensando|tus pensamientos? en el globo)'
    r'(?:\s+(?:en el globo|por favor|porfa|claude))*$')


def pedido_voz(n):
    """'apagar' | 'encender' | None para una frase YA normalizada."""
    m = PEDIDO_VOZ.match(re.sub(r'\s+', ' ', str(n or '')).strip())
    if not m:
        return None
    return 'apagar' if m.group('apagar') else 'encender'


class Pensador:
    """Pensamiento pendiente y el que se muestra. armar() lo deja listo; globo() lo muestra cuando el personaje ya
 calló (quieta=True), un respiro después, durante `duracion` segundos. Si algo vuelve a pasar (escucha, habla,
 piensa, canta) se va. Tope: no arma otro si se mostró uno hace menos de `min_s`."""

    def __init__(self):
        self.lock = threading.Lock()
        self.pendiente = None          # (texto, origen, t_armado)
        self.mostrando = None          # (texto, hasta)
        self.quieta_desde = None
        self.ultimo = 0.0              # cuándo se mostró el último (tope)

    def puede(self, min_s, ahora=None):
        ahora = time.time() if ahora is None else ahora
        return ahora - self.ultimo >= max(0.0, float(min_s or 0))

    def armar(self, texto, origen='local', min_s=60, ahora=None):
        texto = limpiar(texto)
        ahora = time.time() if ahora is None else ahora
        if not texto or not self.puede(min_s, ahora):
            return False
        with self.lock:
            self.pendiente = (texto, origen, ahora)
            self.quieta_desde = None
        return True

    def cancelar(self):
        with self.lock:
            self.pendiente, self.mostrando, self.quieta_desde = None, None, None

    def globo(self, quieta, duracion=4.5, ahora=None):
        """Texto del pensamiento para el globo ahora, o ''."""
        ahora = time.time() if ahora is None else ahora
        with self.lock:
            if self.mostrando is not None:
                if quieta and ahora < self.mostrando[1]:
                    return self.mostrando[0]
                self.mostrando = None
                return ''
            if self.pendiente is None:
                return ''
            if ahora - self.pendiente[2] > VENCE_S:
                self.pendiente, self.quieta_desde = None, None
                return ''
            if not quieta:
                self.quieta_desde = None
                return ''
            if self.quieta_desde is None:
                self.quieta_desde = ahora
            if ahora - self.quieta_desde < RETRASO_S:
                return ''
            texto = self.pendiente[0]
            self.pendiente, self.quieta_desde = None, None
            self.mostrando = (texto, ahora + max(1.5, min(15.0, float(duracion or 4.5))))
            self.ultimo = ahora
            return texto


PENSADOR = Pensador()
