"""clima.py - Pronóstico del tiempo para Claudia (Open-Meteo: gratis, sin cuenta, sin tokens).

Ubicación: config.json "clima_lugar": {"nombre": "Lima", "lat": -12.05, "lon": -77.04}
(por defecto Ciudad de México; cámbialo en config.json). Caché de 15 minutos.

 entender(frase_normalizada) -> dia ('hoy'|'manana'|'pasado'|'finde'|0..6) o None si no es del clima
 resumen(dia='hoy') -> texto corto para decir en voz alta
"""
import datetime as dt
import json
import os
import re
import time
import urllib.request
from zoneinfo import ZoneInfo

CARPETA = os.path.dirname(os.path.abspath(__file__))
ZONA = ZoneInfo('America/Santiago')
_CACHE = {}
DIAS = ['lunes', 'martes', 'miercoles', 'jueves', 'viernes', 'sabado', 'domingo']
DIAS_TILDE = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo']

# códigos WMO de Open-Meteo -> descripción
CODIGOS = {0: 'despejado', 1: 'mayormente despejado', 2: 'parcialmente nublado', 3: 'nublado',
           45: 'con neblina', 48: 'con neblina', 51: 'con llovizna débil', 53: 'con llovizna', 55: 'con llovizna fuerte',
           61: 'con lluvia débil', 63: 'con lluvia', 65: 'con lluvia fuerte', 66: 'con lluvia helada', 67: 'con lluvia helada',
           71: 'con nieve débil', 73: 'con nieve', 75: 'con nieve fuerte', 77: 'con granizo fino',
           80: 'con chubascos', 81: 'con chubascos', 82: 'con chubascos fuertes',
           95: 'con tormenta', 96: 'con tormenta y granizo', 99: 'con tormenta y granizo'}

# frases que son del clima aunque sean poco claras ("¿mañana va a llover?", "¿llevo paraguas?")
_CLIMA = re.compile(
    r'\b(llov\w*|lluvi\w*|llueve|paraguas|chaqueta|parka|abrigo|clima|pronostico|temperatura|grados|'
    r'frio|calor|caluroso|helad[oa]|nubl\w*|soleado|sol|viento|neblina|nieve|tormenta|chubasco\w*|'
    r'(como|que tal) (esta|estara|va a estar|amanece|amanecera|amanecio|viene) (el |este )?(dia|tiempo|finde|fin de semana|manana|hoy)|'
    r'(que|como) tiempo (hace|hara|va a hacer)|el tiempo (de|para|hoy|manana|el))\b')
# frases con "tiempo" que NO son del clima (cuidados, duración)
_NO_CLIMA = re.compile(r'\b(cuanto tiempo|tiempo llevo|llevo (en el|conectado)|me queda tiempo|a tiempo|'
                       r'sol (de|la) (cancion|musica)|tengo tiempo|perder el tiempo)\b')


def _madrugada():
    return dt.datetime.now(ZONA).hour < 5


def _lugar():
    try:
        with open(os.path.join(CARPETA, 'config.json'), encoding='utf-8') as f:
            l = json.load(f).get('clima_lugar')
        if l and 'lat' in l and 'lon' in l:
            return l
    except Exception:
        pass
    return {'nombre': 'Ciudad de México', 'lat': 19.43, 'lon': -99.13}


def entender(n):
    """n: texto normalizado (minúsculas, sin tildes). Devuelve el día pedido o None si no es del clima."""
    if not n or _NO_CLIMA.search(n) or not _CLIMA.search(n):
        return None
    # pedidos de música, videos o juegos con palabras como "sol" o "lluvia" en el nombre no son del clima
    if (re.match(r'^(pon|ponme|reproduce|toca|canta|cantame|abre|busca|juega)\b', n)
            or re.search(r'\b(cancion|musica|tema|video|youtube|juego|pelicula|serie)\b', n)):
        return None
    if re.search(r'pasado manana', n):
        return 'pasado'
    if re.search(r'\bmanana\b', n):
        return 'manana'
    if re.search(r'fin de semana|el finde|\bfinde\b', n):
        return 'finde'
    for i, d in enumerate(DIAS):
        if re.search(r'\b(el )?%s\b' % d, n):
            return i
    return 'hoy'


def _datos():
    l = _lugar()
    clave = (round(l['lat'], 3), round(l['lon'], 3))
    if clave in _CACHE and time.time() - _CACHE[clave][0] < 900:
        return _CACHE[clave][1]
    url = ('https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&current_weather=true'
           '&daily=weathercode,temperature_2m_max,temperature_2m_min,precipitation_probability_max,precipitation_sum'
           '&timezone=auto&forecast_days=8' % (l['lat'], l['lon']))
    with urllib.request.urlopen(url, timeout=10) as r:
        d = json.loads(r.read().decode('utf-8'))
    _CACHE[clave] = (time.time(), d)
    return d


def _fecha(dia):
    hoy = dt.datetime.now(ZONA).date()
    if dia == 'manana':
        return hoy + dt.timedelta(days=0 if _madrugada() else 1)
    if dia == 'pasado':
        return hoy + dt.timedelta(days=1 if _madrugada() else 2)
    if isinstance(dia, int):
        return hoy + dt.timedelta(days=(dia - hoy.weekday()) % 7)
    return hoy


def _nombre(f, dia):
    hoy = dt.datetime.now(ZONA).date()
    nombre = DIAS_TILDE[f.weekday()]
    if f == hoy:
        return ('Mañana %s' % nombre) if _madrugada() else 'Hoy'
    if f == hoy + dt.timedelta(days=1) and not _madrugada():
        return 'Mañana %s' % nombre
    return 'El %s' % nombre


def _un_dia(d, f):
    dias = d['daily']['time']
    i = dias.index(f.isoformat()) if f.isoformat() in dias else None
    if i is None:
        return None
    return {'cod': d['daily']['weathercode'][i], 'max': d['daily']['temperature_2m_max'][i],
            'min': d['daily']['temperature_2m_min'][i], 'prob': d['daily']['precipitation_probability_max'][i] or 0,
            'mm': d['daily']['precipitation_sum'][i] or 0}


def _frase_lluvia(x):
    p = x['prob']
    if p >= 60 or x['mm'] >= 2:
        return 'va a llover (%d %% de probabilidad); lleva paraguas' % p
    if p >= 30:
        return 'podría llover un poco (%d %%); por si acaso lleva paraguas' % p
    return 'no se espera lluvia'


def resumen(dia='hoy'):
    try:
        d = _datos()
    except Exception:
        return 'No pude revisar el clima ahora; puede que no haya internet.'
    lugar = _lugar().get('nombre', 'Santiago')
    if dia == 'finde':
        hoy = dt.datetime.now(ZONA).date()
        sab = hoy + dt.timedelta(days=(5 - hoy.weekday()) % 7)
        partes = []
        for f in (sab, sab + dt.timedelta(days=1)):
            x = _un_dia(d, f)
            if x:
                partes.append('el %s %s, entre %d y %d grados, y %s' % (DIAS_TILDE[f.weekday()], CODIGOS.get(x['cod'], ''),
                                                                          round(x['min']), round(x['max']), _frase_lluvia(x)))
        return ('En %s, este fin de semana: ' % lugar + '; '.join(partes) + '.') if partes else 'No tengo el pronóstico del fin de semana.'
    f = _fecha(dia)
    x = _un_dia(d, f)
    if not x:
        return 'No tengo el pronóstico para ese día.'
    texto = '%s en %s estará %s, con mínima de %d y máxima de %d grados; %s.' % (
        _nombre(f, dia), lugar, CODIGOS.get(x['cod'], 'variable'), round(x['min']), round(x['max']), _frase_lluvia(x))
    actual = d.get('current_weather') or {}
    if f == dt.datetime.now(ZONA).date() and not _madrugada() and 'temperature' in actual:
        texto = 'Ahora hay %d grados. ' % round(actual['temperature']) + texto
    return texto


def pronostico(dia='hoy'):
    """29-10 (aviso de clima): datos de un día {'fecha', 'cod', 'max', 'min', 'prob', 'mm'} o None (sin internet o
 sin ese día). dia: 'hoy' | 'manana' (de madrugada, "mañana" es hoy, como resumen())."""
    try:
        d = _datos()
        f = _fecha(dia)
        x = _un_dia(d, f)
    except Exception:
        return None
    if x:
        x['fecha'] = f
    return x


if __name__ == '__main__':
    import sys
    print(resumen(sys.argv[1] if len(sys.argv) > 1 else 'hoy'))
