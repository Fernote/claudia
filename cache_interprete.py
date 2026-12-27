"""Caché del intérprete (02-12, pedido "automatiza lo que puedas para que no gaste tokens").

Cuando el intérprete (Haiku) convierte una frase en una orden local SEGURA con confianza alta y la orden funciona,
se anota "frase normalizada -> orden". Si la MISMA frase vuelve a dar la MISMA orden `min_veces` veces (2 por
defecto), desde la siguiente vez se hace enseguida, sin llamar al intérprete (0 tokens, ~1-3 s menos).
Si alguna vez la misma frase dio otra orden, se olvida (no es segura).

Nunca aprende nada delicado: cobros, compras, mensajes, mensajes, borrar, apagar, cerrar, reiniciar, permisos, modos...
Solo órdenes que empiezan con verbos inocuos (abre, pon, sube, baja, muestra, prende...).
Nunca aprende frases que dependen de lo anterior ("ábrelo", "eso", "otra vez") ni frases de 1 palabra.

Archivo: memoria\\interprete_cache.json (las pruebas usan otra ruta). Tope de frases: `tope` (300), se van las
más viejas. Config: interprete_cache (true), interprete_cache_min_veces (2), interprete_cache_tope (300).
Prueba: pruebas\\prueba_cache_interprete.py.
"""
import json
import os
import re
import threading
import time

import archivo_seguro

BASE = os.path.dirname(os.path.abspath(__file__))
RUTA = os.path.join(BASE, 'memoria', 'interprete_cache.json')
MIN_VECES = 2
TOPE = 300
CONFIANZA_MIN = 0.9
_lock = threading.Lock()

# órdenes que se pueden aprender: SOLO las que empiezan así (normalizadas, sin tildes)
_ORDEN_SEGURA = re.compile(
    r'^(?:abre|abreme|pon|ponme|reproduce|sube|baja|subele|bajale|siguiente|anterior|pausa|muestra|muestrame|'
    r'muestrate|minimiza|maximiza|prende|enciende|que hora|cual es la hora|como esta el clima|clima|que tengo|'
    r'canta|cantame|busca en youtube|pasa)\b')
# y que no contengan nada de esto en ninguna parte
_ORDEN_DELICADA = re.compile(
    r'\b(?:apag\w*|cierr\w*|cerr\w*|mata\w*|borr\w*|elimin\w*|papelera|desinstal\w*|reinici\w*|suspend\w*|'
    r'bloque\w*|pag(?:a|o|os|ar|ame|ue|uen|ues|ado|ando)|compr\w*|carro|tarjeta|envi\w*|mand\w*|escrib\w*|mensaje\w*|whatsapp|discord|mensaje\w*|'
    r'mensajes|chat|agend\w*|transfer\w*|olvid\w*|formate\w*|detente|cancel\w*|permis\w*|total|modo|clave\w*|'
    r'contrasena\w*|instal\w*|descarg\w*|tablero|tablero|cuenta\w*|admin\w*|registro|banco\w*|movistar|'
    r'firma\w*|resumen\w*|sube (?:el|la|los|las) archivo\w*|almacenamiento|seco|deshumid\w*)\b')
# frases que dependen de lo anterior o niegan: nunca se aprenden
_FRASE_CONTEXTO = re.compile(
    r'\b(?:eso|esto|esa|ese|esta|este|aqui|ahi|alla|mismo|misma|otra vez|de nuevo|tambien|antes|recien|no|nunca|'
    r'\w+(?:lo|los|selo|sela|melo|mela))\b')


def _normalizar(n):
    n = re.sub(r'[^a-z0-9ñ ]+', ' ', (n or '').lower())
    return re.sub(r'\s+', ' ', n).strip()


def clave(n):
    """Frase normalizada -> clave (sin palabras repetidas seguidas: "abre abre lol" = "abre lol")."""
    pal = _normalizar(n).split()
    out = []
    for w in pal:
        if not out or out[-1] != w:
            out.append(w)
    return ' '.join(out)


def orden_segura(orden):
    o = _normalizar(orden)
    return bool(o) and bool(_ORDEN_SEGURA.match(o)) and not _ORDEN_DELICADA.search(o)


def frase_aprendible(n):
    k = clave(n)
    pal = k.split()
    return 2 <= len(pal) <= 12 and not _FRASE_CONTEXTO.search(k) and not _ORDEN_DELICADA.search(k)


class Cache:
    def __init__(self, ruta=RUTA, min_veces=MIN_VECES, tope=TOPE):
        self.ruta = ruta
        self.min_veces = max(1, int(min_veces or MIN_VECES))
        self.tope = max(10, int(tope or TOPE))
        self._datos = None

    def _cargar(self):
        if self._datos is None:
            try:
                with open(self.ruta, encoding='utf-8') as f:
                    d = json.load(f)
            except (OSError, ValueError):
                d = {}
            d.setdefault('frases', {})
            d.setdefault('olvidadas', [])
            d.setdefault('ahorradas', 0)
            self._datos = d
        return self._datos

    def _guardar(self):
        d = self._cargar()
        frases = d['frases']
        if len(frases) > self.tope:          # se van las que se usaron hace más tiempo
            for k in sorted(frases, key=lambda k: frases[k].get('t', 0))[:len(frases) - self.tope]:
                frases.pop(k, None)
        d['olvidadas'] = d['olvidadas'][-self.tope:]
        try:
            archivo_seguro.escribir_json(self.ruta, d, indent=1)
        except Exception:
            pass

    def buscar(self, n):
        """Orden aprendida para la frase n (normalizada), o None. Solo si ya se repitió min_veces con la misma orden."""
        k = clave(n)
        if not frase_aprendible(k):
            return None
        with _lock:
            e = self._cargar()['frases'].get(k)
            if not e or int(e.get('veces', 0)) < self.min_veces or not orden_segura(e.get('orden', '')):
                return None
            return e['orden']

    def usada(self, n):
        """La orden aprendida funcionó otra vez sin intérprete: se cuenta el ahorro."""
        k = clave(n)
        with _lock:
            d = self._cargar()
            e = d['frases'].get(k)
            if e:
                e['t'] = time.time()
                e['usos'] = int(e.get('usos', 0)) + 1
            d['ahorradas'] = int(d.get('ahorradas', 0)) + 1
            self._guardar()

    def olvidar(self, n):
        k = clave(n)
        with _lock:
            d = self._cargar()
            if d['frases'].pop(k, None) is not None or k not in d['olvidadas']:
                d['olvidadas'].append(k)
            self._guardar()

    def aprender(self, n, orden, confianza=1.0):
        """El intérprete dio `orden` (que funcionó) para la frase n. Devuelve True si quedó anotada."""
        k = clave(n)
        if (float(confianza or 0) < CONFIANZA_MIN or not frase_aprendible(k) or not orden_segura(orden)
                or clave(orden) == k):
            return False
        with _lock:
            d = self._cargar()
            if k in d['olvidadas']:
                return False
            e = d['frases'].get(k)
            if e and clave(e.get('orden', '')) != clave(orden):
                d['frases'].pop(k, None)             # la misma frase dio otra orden: no es segura
                d['olvidadas'].append(k)
                self._guardar()
                return False
            if e:
                e['veces'] = int(e.get('veces', 0)) + 1
                e['t'] = time.time()
            else:
                d['frases'][k] = {'orden': str(orden)[:120], 'veces': 1, 't': time.time(), 'usos': 0}
            self._guardar()
            return True

    def resumen(self):
        d = self._cargar()
        listas = sum(1 for e in d['frases'].values() if int(e.get('veces', 0)) >= self.min_veces)
        return {'frases': len(d['frases']), 'listas': listas, 'ahorradas': int(d.get('ahorradas', 0))}
