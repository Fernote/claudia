# -*- coding: utf-8 -*-
"""Chistes según la personalidad (12-11-2026, idea 93 de informes\\ideas_grandes_20261112.md; respaldos
_antes_notadia_chistes_20261112).

"Claude, cuéntame un chiste" / "dime un chiste" / "otro chiste" (y "otro" justo después de uno) -> un chiste del banco
local chistes.json según personaje y personalidad: Claude normal, tsundere, yandere, kuudere, genki, mayordoma, sensei y
brujita (también para Claude/Claude/Claude cuando tienen esa personalidad puesta) y Claude, Claude y Claude
con su personalidad normal. 0 tokens. Cada chiste trae pregunta, remate, su japonés ("japonés｜español" por línea, como
toques.py: si el personaje habla japonés dice el japonés y el globo muestra los dos) y la cara: la chibi la pone sola
porque expresion.emocion_de la saca del texto (jeje = feliz, hmph = enojada, "solo yo" = celosa...).
No repite los últimos NO_REPETIR (10) contados entre todos los bancos (memoria\\chistes.json).
"Cuéntame un chiste de gatos" (con tema) sigue a Claude como siempre. Config "chistes" (true).
Lo usa funciones_dia.py (`_chistes`). Detalle en docs\\HISTORIAL_TECNICO.md "Chistes según la personalidad".
Prueba: pruebas\\prueba_chistes.py
"""
import json
import os
import random
import re
import threading
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
BANCO = os.path.join(BASE, 'chistes.json')
ARCHIVO = os.path.join(BASE, 'memoria', 'chistes.json')
NO_REPETIR = 10
OTRO_S = 90                # "otro" solo vale hasta 90 s después de un chiste
SEP_JA = '｜'
PJ_PROPIOS = ('claude', 'claude', 'claude', 'claude', 'claude')     # 24-11: + Claude; 25-11: + Claude
FRASE_APAGADA = 'Tengo los chistes apagados. Se encienden en la configuración, en "chistes".'


def _n(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', re.sub(r'[^\w\s]', ' ', t)).strip()


_PRE = re.compile(r'^(?:(?:oye|hey|ey|hola|ya|ok|ah|jaja\w*|jeje\w*)\s+)*(?:(?:claude|claude|claudia|claude|claude|claude)\s+)?'
                  r'(?:(?:oye|ya|ok)\s+)?')
_FIN = (r'(?:\s+(?:porfa|por favor|claude|claude|claude|claude|claude|po|pues|ahora|ya|nomas|no mas|mejor|corto|cortito|'
        r'bueno|buenisimo|gracioso|chistoso|rapido|uno|para mi|para reirme))*$')
_UN = r'(?:un|algun|otro|otro mas|un buen|un nuevo|tu mejor|un chistecito|el mejor)'
_CHISTE = r'(?:chiste|chistecito|chistes)'
_PIDE = re.compile(r'^(?:(?:me |nos )?(?:cuentas|cuentame|cuentanos|cuenta|dime|dinos|contame|tirate|tira|echate|'
                   r'sueltate|suelta|hazme|quiero|quiero oir|quiero escuchar|puedes contarme|podrias contarme|me '
                   r'cuentas|me dices|sabes|te sabes|conoces|me sabes|se te ocurre)\s+)?' + _UN + r'\s+' + _CHISTE + _FIN)
_RISA = re.compile(r'^(?:hazme reir|hazme reir un poco|cuentame algo (?:gracioso|chistoso|divertido)|'
                   r'dime algo (?:gracioso|chistoso))' + _FIN)
_OTRO = re.compile(r'^(?:otro|otro mas|otra|uno mas|otro otro|cuentame otro|dime otro|otro porfa|y otro|'
                   r'jaja\w* otro|ya otro|venga otro|tira otro)' + _FIN)


def entender(texto, reciente=False):
    """'chiste' | None. Con tema ("un chiste de gatos", "sobre programadores") -> None: sigue a Claude.
 reciente=True (hubo un chiste hace < OTRO_S): "otro" / "uno más" también valen."""
    crudo = str(texto or '')
    n = _n(crudo)
    if not n or len(n.split()) > 12:
        return None
    n = _PRE.sub('', n).strip()
    if re.search(r'\b(?:de|sobre|acerca de|con)\s+(?!(?:los|las|tus|mis)\s+(?:tuyos|mejores)\b)\w+', n) \
            and not re.search(r'\b(?:para reirme|de los tuyos|de los buenos)\b', n):
        return None
    if _PIDE.match(n) or _RISA.match(n):
        return 'chiste'
    if reciente and _OTRO.match(n):
        return 'chiste'
    return None


# ---------------------------------------------------------------------------------------------- banco
_CACHE = {'banco': None}


def banco(ruta=BANCO):
    if _CACHE['banco'] is None or ruta != BANCO:
        with open(ruta, encoding='utf-8') as f:
            d = json.load(f)
        d = {k: v for k, v in d.items() if not k.startswith('_')}
        if ruta != BANCO:
            return d
        _CACHE['banco'] = d
    return _CACHE['banco']


def lista_de(pj='claude', estilo='normal', b=None):
    """(clave, lista) del banco que toca: Claude/Claude/Claude con su personalidad normal = el suyo; con otra
 personalidad (tsundere, yandere...) = la de Claude con esa personalidad; lo que no exista = Claude normal."""
    b = b or banco()
    est = 'normal' if estilo in (None, '', pj, 'normal') else str(estilo)
    if pj in PJ_PROPIOS and est == 'normal' and (b.get(pj) or {}).get('normal'):
        return '%s/normal' % pj, b[pj]['normal']
    if (b.get('claude') or {}).get(est):
        return 'claude/%s' % est, b['claude'][est]
    if pj in PJ_PROPIOS and (b.get(pj) or {}).get('normal'):
        return '%s/normal' % pj, b[pj]['normal']
    return 'claude/normal', b['claude']['normal']


class Chistes:
    def __init__(self, archivo=ARCHIVO, azar=None, ruta_banco=BANCO):
        self.archivo = archivo
        self.azar = azar or random.Random()
        self.ruta_banco = ruta_banco
        self.lock = threading.Lock()
        self.recientes = self._cargar()

    def _cargar(self):
        try:
            with open(self.archivo, encoding='utf-8') as f:
                d = json.load(f)
            r = d.get('recientes') if isinstance(d, dict) else None
            return [str(x) for x in r][-NO_REPETIR:] if isinstance(r, list) else []
        except Exception:
            return []

    def _guardar(self):
        try:
            os.makedirs(os.path.dirname(self.archivo), exist_ok=True)
            tmp = self.archivo + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump({'recientes': self.recientes[-NO_REPETIR:]}, f, ensure_ascii=False)
            os.replace(tmp, self.archivo)
        except Exception:
            pass

    def elegir(self, pj='claude', estilo='normal'):
        """-> dict(id, p, r, ja_p, ja_r, cara). No repite los últimos NO_REPETIR (si el banco es más chico, el más
 antiguo de los recientes)."""
        clave, lista = lista_de(pj, estilo, banco(self.ruta_banco))
        with self.lock:
            ids = ['%s/%d' % (clave, i) for i in range(len(lista))]
            libres = [i for i, x in enumerate(ids) if x not in self.recientes]
            if libres:
                i = self.azar.choice(libres)
            else:
                i = min(range(len(lista)), key=lambda k: self.recientes.index(ids[k]))
            cid = ids[i]
            if cid in self.recientes:
                self.recientes.remove(cid)
            self.recientes = (self.recientes + [cid])[-NO_REPETIR:]
            self._guardar()
        c = lista[i]
        return {'id': cid, 'p': c[0], 'r': c[1], 'ja_p': c[2], 'ja_r': c[3], 'cara': c[4] if len(c) > 4 else 'feliz'}


def texto(chiste, idioma='es'):
    """Lo que se le pasa a voz.decir: en español "pregunta... remate" (una frase); en japonés dos líneas
 "japonés｜español" (cada una suena aparte, el globo muestra los dos)."""
    if idioma == 'ja' and chiste.get('ja_p') and chiste.get('ja_r'):
        return '%s%s%s\n%s%s%s' % (chiste['ja_p'], SEP_JA, chiste['p'], chiste['ja_r'], SEP_JA, chiste['r'])
    return '%s ... %s' % (chiste['p'], chiste['r'])
