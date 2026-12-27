# -*- coding: utf-8 -*-
"""Ropa según el clima (11-11): la chibi se cambia sola de ropa con el clima real de Santiago (clima._datos, open-meteo).

 lluvia / llovizna / tormenta -> disfraz 'lluvia' (impermeable y paraguas: chibi\\lluvia\\, <pj>\\lluvia\\)
 calor (>= ropa_clima_calor, 28 °C) -> 'playa' (ropa fresca: el traje de playa que ya existe)
 frío (<= ropa_clima_frio, 9 °C) o nieve -> 'invierno' (abrigo, bufanda)

Reglas (las decide Claudia; la chibi solo muestra lo que llega en estado_vivo "ropa_clima", sin guardarlo):
 - config "ropa_clima" (true/false). Por voz: "Claude, vístete según el clima" / "no te cambies con el clima".
 - Manda lo elegido a mano: con un disfraz guardado (chibi_disfraz o chibi_disfraz_pj: bruja, Disfraz, Navidad,
 pijama...) no se toca nada.
 - Solo con la personalidad normal (tsundere, sensei, mayordoma... traen su ropa: no se cambian).
 - Cambio suave: la categoría no cambia más de 1 vez cada `ropa_clima_cada_min` (60) y tiene histéresis de 2 °C.
 - "Quítate el disfraz" (o "Sin disfraz" en su menú) con la ropa del clima puesta = hoy no se cambia más.
 - Si un personaje no tiene esa ropa (o faltan sus imágenes), sigue con la normal.
Estado en memoria\\ropa_clima.json (categoría, cuándo cambió, día de pausa). Todo local, 0 tokens."""
import datetime as dt
import json
import os
import re
import threading
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
ARCHIVO = os.path.join(BASE, 'memoria', 'ropa_clima.json')
CHIBI = os.path.join(BASE, 'avatar3d', 'chibi')

CODIGOS_LLUVIA = set(range(51, 68)) | {80, 81, 82, 95, 96, 99}     # llovizna, lluvia, chubascos, tormenta
CODIGOS_NIEVE = set(range(71, 78)) | {85, 86}

ROPA = {'lluvia': 'lluvia', 'calor': 'playa', 'frio': 'invierno'}
# ropa del clima que tiene cada personaje (Claude ninguna). Carpeta de imágenes: Claude chibi\<d>\, el resto chibi\<pj>\<d>\
TIENE = {'claude': ('lluvia', 'playa', 'invierno'), 'claude': ('lluvia', 'playa', 'invierno'),
         'claude': ('lluvia', 'playa', 'invierno')}     # 25-11 (_antes_claude_pj)
NOMBRE = {'lluvia': 'ropa de lluvia', 'playa': 'ropa fresca', 'invierno': 'ropa de invierno'}

DEF = {'ropa_clima': True, 'ropa_clima_calor': 28, 'ropa_clima_frio': 9, 'ropa_clima_cada_min': 60}

FRASE_ENCENDIDA = 'Listo, me voy a vestir según el clima.'
FRASE_APAGADA = 'Listo, ya no me cambio de ropa con el clima.'


def normalizar(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9ñ ]', ' ', t)).strip()


# ------------------------------------------------------------------ voz
_ROPA_V = (r'(?:te cambies|te vistas|te cambias|te vistes|cambiarte|vestirte|cambies de ropa|cambiarte de ropa|'
           r'te cambies de ropa|ropa)')
_CON_CLIMA = r'(?:segun|con|de acuerdo (?:al|con el)|para|por|del|al)(?: el)? clima'
_APAGAR = re.compile(r'\b(?:no|ya no|deja de|dejes de|desactiva|apaga|quita|sin)\b.*\b' + _ROPA_V + r'\b.*\b' + _CON_CLIMA + r'\b')
_ENCENDER = re.compile(r'\b(?:vistete|vestite|cambiate(?: de ropa)?|vuelve a (?:vestirte|cambiarte)|'
                       r'puedes (?:vestirte|cambiarte)|quiero que te vistas|ponte (?:la )?ropa)\b.*\b' + _CON_CLIMA + r'\b'
                       r'|\b(?:activa|enciende|pon)\b.*\bropa (?:segun|del|por|con)(?: el)? clima\b'
                       # "puedes vestirte según el clima" llega sin "puedes" (Claudia quita las muletillas)
                       r'|^(?:claude )?(?:vestirte|cambiarte(?: de ropa)?)\b.*\b' + _CON_CLIMA + r'\b')


def entender(t):
    """'encender' | 'apagar' | None. "¿qué ropa me pongo según el clima?" NO (eso es una pregunta para Claude)."""
    n = normalizar(t)
    if 'clima' not in n:
        return None
    if re.search(r'\b(me pongo|me visto|ponerme|vestirme yo|deberia|que ropa|me recomiendas|llevo)\b', n):
        return None
    if _APAGAR.search(n):
        return 'apagar'
    if _ENCENDER.search(n):
        return 'encender'
    return None


# ------------------------------------------------------------------ categoría
def categoria(temp, codigo, previa='', calor=28, frio=9):
    """'lluvia' | 'calor' | 'frio' | '' para la temperatura y el weathercode actuales. Histéresis de 2 °C: con
 'calor' puesto sigue mientras haga >= calor-2; con 'frio', mientras haga <= frio+2."""
    try:
        cod = int(codigo)
    except Exception:
        cod = -1
    if cod in CODIGOS_LLUVIA:
        return 'lluvia'
    if cod in CODIGOS_NIEVE:
        return 'frio'
    try:
        temp = float(temp)
    except Exception:
        return ''
    if temp >= calor or (previa == 'calor' and temp >= calor - 2):
        return 'calor'
    if temp <= frio or (previa == 'frio' and temp <= frio + 2):
        return 'frio'
    return ''


def hay_imagenes(pj, ropa, chibi=None):
    """¿Están las imágenes de esa ropa para ese personaje? (basta su reposo)."""
    chibi = chibi or CHIBI
    carpeta = os.path.join(chibi, ropa) if pj == 'claude' else os.path.join(chibi, pj, ropa)
    return os.path.isfile(os.path.join(carpeta, 'reposo.png'))


class RopaClima:
    def __init__(self, cfg=None, archivo=None, log=None, chibi=None):
        self._cfg = cfg if callable(cfg) else (lambda k, d=None, c=(cfg or {}): c.get(k, d))
        self.archivo = archivo or ARCHIVO
        self.log = log or (lambda *a, **k: None)
        self.chibi = chibi or CHIBI
        self._lock = threading.Lock()
        self._imgs = {}
        self.e = self._cargar()

    def c(self, k):
        v = self._cfg(k, DEF.get(k))
        return DEF.get(k) if v is None else v

    # -------------------------------------------------- estado
    def _cargar(self):
        try:
            with open(self.archivo, encoding='utf-8') as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except Exception:
            return {}

    def _guardar(self):
        try:
            os.makedirs(os.path.dirname(self.archivo), exist_ok=True)
            tmp = self.archivo + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(self.e, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.archivo)
        except Exception:
            pass

    def encendida(self):
        return bool(self.c('ropa_clima'))

    def pausada(self, ahora=None):
        return self.e.get('pausa_dia') == dt.date.fromtimestamp(ahora or time.time()).isoformat()

    def pausar_hoy(self, ahora=None):
        with self._lock:
            self.e['pausa_dia'] = dt.date.fromtimestamp(ahora or time.time()).isoformat()
            self._guardar()
        self.log('Ropa clima: hoy no me cambio más (me quitaron la ropa)', 'g')

    def soltar_pausa(self):
        with self._lock:
            if self.e.pop('pausa_dia', None) is not None:
                self._guardar()

    # -------------------------------------------------- clima
    def actualizar(self, datos, ahora=None):
        """datos = respuesta de open-meteo (clima._datos). Aplica el cambio suave: la categoría solo cambia si pasó
 `ropa_clima_cada_min` desde el último cambio (la primera vez, enseguida). -> categoría vigente."""
        ahora = ahora or time.time()
        actual = (datos or {}).get('current_weather') or {}
        if 'temperature' not in actual:
            return self.e.get('cat', '')
        with self._lock:
            previa = self.e.get('cat', '')
            nueva = categoria(actual.get('temperature'), actual.get('weathercode'), previa,
                              float(self.c('ropa_clima_calor')), float(self.c('ropa_clima_frio')))
            self.e['obs'] = {'t': ahora, 'temp': actual.get('temperature'), 'cod': actual.get('weathercode')}
            if nueva != previa:
                desde = float(self.e.get('t_cambio') or 0)
                if 'cat' not in self.e or ahora - desde >= 60 * float(self.c('ropa_clima_cada_min')):
                    self.e['cat'], self.e['t_cambio'] = nueva, ahora
                    self.log('Ropa clima: %s (%s °C, código %s)' % (nueva or 'normal', actual.get('temperature'),
                                                                   actual.get('weathercode')), 'g')
                else:
                    self.e['espera'] = nueva            # se aplica en la próxima mirada que toque
            else:
                self.e.pop('espera', None)
            self._guardar()
            return self.e.get('cat', '')

    def _imagenes(self, pj, ropa):
        k = (pj, ropa)
        t = time.time()
        if k not in self._imgs or t - self._imgs[k][0] > 600:
            self._imgs[k] = (t, hay_imagenes(pj, ropa, self.chibi))
        return self._imgs[k][1]

    def ropa_para(self, pj, pers_normal=True, disfraz_guardado='', ahora=None):
        """Carpeta de ropa que debe mostrar la chibi ahora ('lluvia' | 'playa' | 'invierno' | '')."""
        if not self.encendida() or disfraz_guardado or not pers_normal or self.pausada(ahora):
            return ''
        ropa = ROPA.get(self.e.get('cat') or '', '')
        if not ropa or ropa not in TIENE.get(pj, ()) or not self._imagenes(pj, ropa):
            return ''
        return ropa


_OBJ = {}


def obj(cfg=None, log=None, archivo=None):
    """Instancia compartida (Claudia y funciones_dia usan la misma)."""
    o = _OBJ.get('o')
    if o is None:
        o = _OBJ['o'] = RopaClima(cfg=cfg, log=log, archivo=archivo)
    return o
