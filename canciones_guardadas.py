"""Canciones de Miku y Teto guardadas por un tiempo (24-10-2026, pedido del usuario: "que se guarden al menos 1 día").

Uso personal: nada de esto se comparte. Lo usan:
- rvc\\cantar.py (servidor de voz): guarda la canción hecha (canciones\\*.mp3 + cache.json) y la voz y la música
  ya separadas (canciones\\separadas\\<video>\\), para que pedirla otra vez -con la misma voz o con otra- sea al tiro.
- claudia.py: busca en cache.json antes de encender el servidor de voz (si ya está hecha, suena al tiro) y limpia
  al arrancar (vía limpieza.py) y cada rato en el planificador.

Opciones en config.json:
- "canciones_guardar_horas": 24  -> lo que lleva más de esas horas sin usarse se borra (pedirla otra vez la
  renueva). 0 = como antes: temporales, se borran apenas terminan de sonar.
- "canciones_max_gb": 2          -> si todo pasa de eso, se borran primero las más viejas aunque no tengan 24 h.

Solo se borra dentro de canciones\\ (los .mp3/.wav sueltos y las carpetas de canciones\\separadas\\), con el mismo
borrado que usaba cantar.py (os.remove / shutil.rmtree; temporales del propio programa, sin papelera).
Sin dependencias pesadas: lo importan los dos venv.
"""
import json
import os
import re
import shutil
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
CANCIONES = os.path.join(BASE, 'canciones')
SEPARADAS = os.path.join(CANCIONES, 'separadas')
CACHE = os.path.join(CANCIONES, 'cache.json')
INDICE = os.path.join(SEPARADAS, 'indice.json')        # pedido ("clave" sin voces) -> video de YouTube
AUDIO = ('.mp3', '.wav', '.ogg', '.m4a', '.flac')
MIN_EDAD_S = 15 * 60          # lo hecho o usado hace menos de 15 min nunca se borra (puede estar sonando)


def opciones():
    """(horas, max_gb) desde config.json. horas <= 0 = canciones temporales (como antes del 24-10)."""
    try:
        with open(os.path.join(BASE, 'config.json'), encoding='utf-8') as f:
            c = json.load(f)
    except Exception:
        c = {}
    try:
        horas = float(c.get('canciones_guardar_horas', 24))
    except (TypeError, ValueError):
        horas = 24.0
    if c.get('guardar_canciones') is True and horas <= 0:      # opción antigua: guardar sin plazo
        horas = 24.0 * 365
    try:
        max_gb = float(c.get('canciones_max_gb', 2))
    except (TypeError, ValueError):
        max_gb = 2.0
    return horas, max_gb


def guardar():
    return opciones()[0] > 0


SUFIJO_KIM = '-kim'           # va al final de la versión de las canciones hechas con el separador Kim (04-11-2026)
SUFIJO_GRITOS = '-gritos'     # "altura estable en coros" (04-11-2026): va antes de -kim en la versión


def gritos():
    """"canto_gritos" de config.json (04-11-2026): "auto" (por defecto: altura estable en coros) o "no" (como antes)."""
    try:
        with open(os.path.join(BASE, 'config.json'), encoding='utf-8') as f:
            v = json.load(f).get('canto_gritos', 'auto')
    except Exception:
        v = 'auto'
    return str(v).strip().lower() not in ('no', 'false', '0', 'off')


SUFIJO_LIMPIA = '-limpia'     # "altura limpia" (02-12-2026, opcional): va antes de -presente y -kim en la versión


SUFIJO_SIN_ECO = '-sineco'     # 03-12: "canto_voz_sin_eco" (opción C del usuario), antes de -presente y -kim
SUFIJO_HUECOS = '-huecos'      # 03-12: "canto_rellenar_huecos"


def _config_bool(clave):
    try:
        with open(os.path.join(BASE, 'config.json'), encoding='utf-8') as f:
            return bool(json.load(f).get(clave, False))
    except Exception:
        return False


def voz_sin_eco():
    return _config_bool('canto_voz_sin_eco')


def rellenar_huecos():
    return _config_bool('canto_rellenar_huecos')


def altura_limpia():
    """"canto_altura_limpia" de config.json (02-12-2026, false por defecto): menos gallitos al cantar."""
    try:
        with open(os.path.join(BASE, 'config.json'), encoding='utf-8') as f:
            return bool(json.load(f).get('canto_altura_limpia', False))
    except Exception:
        return False


def separador():
    """"canto_separador" de config.json (04-11-2026): "kim" (por defecto: Mel-Band RoFormer de Kim, más limpio) o
    "demucs" (htdemucs, como antes)."""
    try:
        with open(os.path.join(BASE, 'config.json'), encoding='utf-8') as f:
            v = json.load(f).get('canto_separador', 'kim')
    except Exception:
        v = 'kim'
    return 'demucs' if str(v).strip().lower() == 'demucs' else 'kim'


def clave_base(consulta):
    t = unicodedata.normalize('NFKD', (consulta or '').lower()).encode('ascii', 'ignore').decode()
    return ' '.join(re.findall(r'[a-z0-9]+', t))


def clave(consulta, voces, version, modo_tono):
    """Igual que siempre en cantar.py: miku / teto / duo (y Miku en octavas o libre) son canciones distintas."""
    k = clave_base(consulta)
    if version and version != 'v1':
        k = version + ' ' + k
    if voces in ('teto', 'duo'):
        k = voces + ' ' + k
    elif modo_tono != 'libre':
        k = 'octavas ' + k
    return k


def leer_json(ruta):
    try:
        with open(ruta, encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def guardar_json(ruta, datos):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    _archivo_seguro().escribir_json(ruta, datos, ensure_ascii=False, indent=1)   # 26-11: guardado seguro


def _archivo_seguro():
    """archivo_seguro.py de la carpeta de Claudia. rvc\\cantar.py carga este módulo por su ruta, sin la carpeta de
    Claudia en sys.path: en ese caso se carga también por su ruta."""
    try:
        import archivo_seguro
        return archivo_seguro
    except ImportError:
        import importlib.util
        import sys
        mod = sys.modules.get('archivo_seguro')
        if mod is not None:
            return mod
        ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'archivo_seguro.py')
        spec = importlib.util.spec_from_file_location('archivo_seguro', ruta)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        sys.modules['archivo_seguro'] = mod
        return mod


def renovar(ruta):
    """La canción se volvió a usar: cuenta de nuevo el plazo (fecha de modificación = ahora)."""
    try:
        if os.path.isdir(ruta):
            for a in os.listdir(ruta):
                os.utime(os.path.join(ruta, a))
        os.utime(ruta)
    except OSError:
        pass


def _dentro(ruta, carpeta=None):
    r = os.path.normcase(os.path.realpath(ruta))
    c = os.path.normcase(os.path.realpath(carpeta or CANCIONES))
    return r.startswith(c + os.sep)


def _info_separadas(vid):
    return os.path.join(SEPARADAS, re.sub(r'[^A-Za-z0-9_-]', '_', str(vid or '')), 'info.json')


def instrumental(vid):
    """True si la voz separada de ese video quedó casi vacía (tema instrumental: no hay nada que cantar).
    La mide cantar.py (25-10-2026) y la anota en separadas\\<video>\\info.json -> "voz": {...}."""
    if not vid:
        return False
    try:
        return bool((leer_json(_info_separadas(vid)).get('voz') or {}).get('instrumental'))
    except Exception:
        return False


def anotar_voz(vid, medida):
    """Guarda la medición de la voz (cantar.py) en separadas\\<video>\\info.json, si existe."""
    ruta = _info_separadas(vid)
    if os.path.isfile(ruta):
        info = leer_json(ruta)
        if isinstance(info, dict):
            info['voz'] = medida
            guardar_json(ruta, info)


def buscar_guardada(consulta, voces='miku', modo_tono='octavas', version=None):
    """Canción ya hecha y vigente para este pedido y estas voces -> datos de cache.json (con 'archivo'), o None.
    version None = la del efecto con que se hizo la canción más nueva (Claudia no conoce la de cantar.py)."""
    horas, _ = opciones()
    if horas <= 0:
        return None
    cache = leer_json(CACHE)
    if version is None:
        vivas = [v for v in cache.values() if isinstance(v, dict) and v.get('version')]
        # con el separador Kim (04-11) solo cuentan las hechas con Kim: las de htdemucs se rehacen
        kim = separador() == 'kim'
        vivas = [v for v in vivas if str(v.get('version')).endswith(SUFIJO_KIM) == kim]
        # con la altura estable (04-11) solo las hechas con ella (las de antes se rehacen; la voz separada se reutiliza)
        gr = gritos()
        vivas = [v for v in vivas if (SUFIJO_GRITOS in str(v.get('version'))) == gr]
        # 02-12: con "canto_altura_limpia" (opcional) solo las hechas con ella, y sin ella solo las de antes
        li = altura_limpia()
        vivas = [v for v in vivas if (SUFIJO_LIMPIA in str(v.get('version'))) == li]
        # 03-12 noche (opción C del usuario): "canto_voz_sin_eco" / "canto_rellenar_huecos" igual: solo las hechas así
        for _suf, _on in ((SUFIJO_SIN_ECO, voz_sin_eco()), (SUFIJO_HUECOS, rellenar_huecos())):
            vivas = [v for v in vivas if (_suf in str(v.get('version'))) == _on]
        if not vivas:
            return None
        version = max(vivas, key=lambda v: v.get('creada', 0)).get('version')
    v = cache.get(clave(consulta, voces, version, modo_tono))
    if not isinstance(v, dict) or not v.get('archivo') or not os.path.isfile(v['archivo']):
        return None
    if v.get('version', 'v1') != version or v.get('voces', 'miku') != voces:
        return None
    if v.get('instrumental') or instrumental(v.get('id')):
        return None                                              # instrumental: el servidor avisa y ofrece otra
    if time.time() - os.path.getmtime(v['archivo']) > horas * 3600:
        return None                                              # vencida: se rehace (y la limpieza la borra)
    renovar(v['archivo'])
    return dict(v)


def _tam(ruta):
    if os.path.isfile(ruta):
        return os.path.getsize(ruta)
    total = 0
    for raiz, _, archivos in os.walk(ruta):
        for a in archivos:
            try:
                total += os.path.getsize(os.path.join(raiz, a))
            except OSError:
                pass
    return total


def _edad_ref(ruta):
    """Última vez que se hizo o usó: la fecha más nueva del archivo o de lo que hay en la carpeta."""
    try:
        t = os.path.getmtime(ruta)
        if os.path.isdir(ruta):
            for a in os.listdir(ruta):
                t = max(t, os.path.getmtime(os.path.join(ruta, a)))
        return t
    except OSError:
        return time.time()


def _es_enlace(ruta):
    return os.path.islink(ruta) or (hasattr(os.path, 'isjunction') and os.path.isjunction(ruta))


def elementos():
    """Lo que la limpieza puede borrar: [(ruta, bytes, fecha)] de canciones\\*.mp3... y canciones\\separadas\\*\\."""
    lista = []
    for carpeta, son_dirs in ((CANCIONES, False), (SEPARADAS, True)):
        try:
            nombres = os.listdir(carpeta)
        except OSError:
            continue
        for a in nombres:
            ruta = os.path.join(carpeta, a)
            if _es_enlace(ruta) or not _dentro(ruta):
                continue
            if son_dirs and os.path.isdir(ruta):
                lista.append((ruta, _tam(ruta), _edad_ref(ruta)))
            elif not son_dirs and os.path.isfile(ruta) and a.lower().endswith(AUDIO):
                lista.append((ruta, _tam(ruta), _edad_ref(ruta)))
    return lista


def _borrar(ruta):
    """Mismo borrado que cantar.py (sin papelera). False si no se pudo (p. ej. está sonando)."""
    if _es_enlace(ruta) or not _dentro(ruta):
        return False
    try:
        if os.path.isdir(ruta):
            shutil.rmtree(ruta)
        else:
            os.remove(ruta)
        return True
    except OSError:
        return not os.path.exists(ruta)


def _podar_indices():
    """Que cache.json e indice.json no apunten a cosas borradas."""
    cache = leer_json(CACHE)
    vivas = {k: v for k, v in cache.items() if isinstance(v, dict) and v.get('archivo') and os.path.isfile(v['archivo'])}
    if len(vivas) != len(cache):
        guardar_json(CACHE, vivas)
    if os.path.exists(INDICE):
        ind = leer_json(INDICE)
        vivos = {k: v for k, v in ind.items()
                 if isinstance(v, dict) and os.path.isdir(os.path.join(SEPARADAS, str(v.get('id', ''))))}
        if len(vivos) != len(ind):
            guardar_json(INDICE, vivos)


def limpiar(horas=None, max_gb=None, ahora=None):
    """Borra lo que lleva más de `horas` sin usarse y, si todo pasa de `max_gb`, lo más viejo primero (nunca lo de
    los últimos 15 min). Devuelve un resumen: borradas, liberado (bytes), quedan, ocupado (bytes), horas, max_gb."""
    h, g = opciones()
    horas = h if horas is None else horas
    max_gb = g if max_gb is None else max_gb
    ahora = time.time() if ahora is None else ahora
    items = sorted(elementos(), key=lambda x: x[2])               # los más viejos primero
    borradas, liberado, quedan = [], 0, []
    plazo = max(horas, 0) * 3600
    for ruta, tam, t in items:
        edad = ahora - t
        if horas > 0 and edad > plazo and edad > MIN_EDAD_S and _borrar(ruta):
            borradas.append(os.path.basename(ruta))
            liberado += tam
        else:
            quedan.append((ruta, tam, t))
    limite = max_gb * 1024 ** 3 if max_gb and max_gb > 0 else 0
    ocupado = sum(x[1] for x in quedan)
    if limite and ocupado > limite:
        for ruta, tam, t in list(quedan):                          # los más viejos primero
            if ocupado <= limite:
                break
            if ahora - t > MIN_EDAD_S and _borrar(ruta):
                borradas.append(os.path.basename(ruta))
                liberado += tam
                ocupado -= tam
                quedan.remove((ruta, tam, t))
    if borradas:
        try:
            _podar_indices()
        except Exception:
            pass
    return dict(borradas=borradas, liberado=liberado, quedan=len(quedan), ocupado=ocupado,
                total_carpeta=_tam(CANCIONES) if os.path.isdir(CANCIONES) else 0, horas=horas, max_gb=max_gb)


def resumen_texto(r):
    """Línea para claudia.log."""
    texto = 'Canciones guardadas: %d cosas, %.1f MB en total (canciones\\ ocupa %.1f MB; límite %.1f GB, %g h)' % (
        r['quedan'], r['ocupado'] / 1024 ** 2, r['total_carpeta'] / 1024 ** 2, r['max_gb'], r['horas'])
    if r['borradas']:
        texto += '; borré %d (%.1f MB): %s' % (len(r['borradas']), r['liberado'] / 1024 ** 2,
                                              ', '.join(r['borradas'][:5]) + (' ...' if len(r['borradas']) > 5 else ''))
    return texto


if __name__ == '__main__':
    print(resumen_texto(limpiar()))
