"""Indicadores económicos de Chile (UF, UTM, UTA, dólar, euro) desde mindicador.cl: gratis, sin clave y sin Claude.
Uso en Claudia: "¿a cuánto está la UTM hoy?", "¿cuánto vale el dólar?", "¿cuánto son 3 UF?".
La UTA no viene en la API: es 12 veces la UTM (el valor oficial usa la UTM de diciembre; se avisa que es aproximado)."""
import json
import re
import time
import urllib.request

URL = 'https://mindicador.cl/api'
_CACHE = {'t': 0.0, 'datos': None}

NOMBRES = {'uf': ('uf', 'la UF'), 'utm': ('utm', 'la UTM'), 'uta': ('utm', 'la UTA'),
           'dolar': ('dolar', 'el dólar'), 'euro': ('euro', 'el euro')}
_PALABRA = r'(uf|u f|unidad de fomento|utm|u t m|uta|u t a|dolar(?:es)?|euros?)'
_PREGUNTA = re.compile(r'\b(a cuanto|cuanto|valor|precio|vale|cotiza|a como|en cuanto)\b')


def _clave(palabra):
    p = palabra.replace(' ', '')
    if p in ('uf', 'unidaddefomento'):
        return 'uf'
    if p.startswith('dolar'):
        return 'dolar'
    if p.startswith('euro'):
        return 'euro'
    return p                                    # utm | uta


def entender(n):
    """n: texto normalizado. Devuelve (clave, cantidad) o None. Ej.: 'cuanto son 3 uf' -> ('uf', 3)."""
    if not _PREGUNTA.search(n) or len(n.split()) > 14:
        return None
    if re.search(r'\b(dijiste|dijo|o una|o la)\b', n):
        return None                             # "¿dijiste UTM o UTA?": es conversación, no una consulta
    claves = [m for m in re.finditer(r'\b%s\b' % _PALABRA, n)]
    if len(claves) != 1:
        return None
    m = claves[0]
    antes = n[:m.start()].split()
    cantidad = 1.0
    if antes and re.match(r'^\d+$', antes[-1]):
        cantidad = float(antes[-1])
    return _clave(m.group(1)), cantidad


def _datos():
    if _CACHE['datos'] and time.time() - _CACHE['t'] < 3600:
        return _CACHE['datos']
    req = urllib.request.Request(URL, headers={'User-Agent': 'Claudia/1.0'})
    with urllib.request.urlopen(req, timeout=8) as r:
        d = json.loads(r.read().decode('utf-8'))
    _CACHE.update(t=time.time(), datos=d)
    return d


def _pesos(x):
    """Número hablable: 39512.3 -> '39.512 pesos'; 943.57 -> '943 pesos con 57 centavos'."""
    entero = int(x)
    texto = '{:,}'.format(entero).replace(',', '.') + ' pesos'
    centavos = int(round((x - entero) * 100))
    if x < 2000 and centavos and centavos < 100:
        texto += ' con %d centavos' % centavos
    return texto


def respuesta(clave, cantidad=1.0):
    """Frase para decir en voz alta."""
    try:
        d = _datos()
    except Exception:
        return 'No pude revisar los indicadores ahora; puede que no haya internet.'
    serie, nombre = NOMBRES.get(clave, (clave, clave))
    try:
        valor = float(d[serie]['valor'])
    except (KeyError, TypeError, ValueError):
        return 'No encontré el valor de %s.' % nombre
    if clave == 'uta':
        valor *= 12
    if cantidad and cantidad != 1:
        n = ('%g' % cantidad).replace('.', ',')
        plural = {'uf': 'UF', 'utm': 'UTM', 'uta': 'UTA', 'dolar': 'dólares', 'euro': 'euros'}[clave]
        texto = '%s %s son unos %s.' % (n, plural, _pesos(valor * cantidad))
    else:
        texto = '%s está en %s.' % (nombre[0].upper() + nombre[1:], _pesos(valor))
    if clave == 'uta':
        texto += ' Es aproximado: la UTA es 12 veces la UTM.'
    return texto
