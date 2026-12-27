# -*- coding: utf-8 -*-
"""Paquetes de personaje para Claudia/Claudia.

Un *paquete de personaje* es una carpeta dentro de ``personajes\\<nombre>\\`` con:

    personajes\\<nombre>\\personaje.json     (los datos del personaje)
    personajes\\<nombre>\\chibi\\...          (sus imagenes, misma estructura que
                                             avatar3d\\chibi)

``personaje.json`` tiene estas claves::

    {
      "nombre":       "Sakura",                 # como se muestra en el menu
      "despierta":    "sakura",                 # palabra con que se le llama por voz
      "personalidad": "Eres Sakura, ...",       # caracter fijo (va al prompt)
      "imagenes":     "chibi",                  # carpeta de imagenes (por defecto "chibi")
      "voz":          ""                        # clave de voz de config.json; "" = la de Claudia
    }

Reglas (las cumple ``aplicar``):

* Claudia (``avatar3d\\chibi``) es el personaje de serie: los paquetes no la pisan.
* Si falta una imagen del paquete, el avatar usa su ``reposo`` (lo hace el propio avatar).
* Si ``voz`` esta vacia, el personaje usa la voz normal de Claudia.
* Las imagenes del paquete se enlazan (junction de Windows) en ``avatar3d\\chibi\\<clave>``
  al arrancar, para que el avatar las encuentre con su motor de siempre. Si el paquete no
  tiene imagenes, no se crea nada y el avatar muestra el reposo de Claudia.

Uso desde claudia.py (una sola llamada, despues de definir PERSONAJES y NOMBRES_PERSONAJE)::

    try:
        import personajes_paquetes as _pp
        _pp.aplicar(PERSONAJES, NOMBRES_PERSONAJE, CFG, BASE)
    except Exception as _e:
        print('Paquetes de personaje: no se cargaron (%s)' % _e)

Tambien se puede probar por separado::

    python personajes_paquetes.py            # lista los paquetes encontrados
"""
import json
import os
import re
import sys

CARPETA = 'personajes'
RESERVADOS = ('claude', 'claudia')      # el personaje de serie (no se pisa)


def _slug(texto):
    """Nombre de carpeta seguro: minusculas, sin acentos ni simbolos raros."""
    t = str(texto or '').strip().lower()
    t = (t.replace('á', 'a').replace('é', 'e').replace('í', 'i')
         .replace('ó', 'o').replace('ú', 'u').replace('ü', 'u').replace('ñ', 'n'))
    t = re.sub(r'[^a-z0-9_-]+', '_', t).strip('_')
    return t


def dir_paquetes(base):
    return os.path.join(base, CARPETA)


def leer_paquetes(base):
    """Lee ``personajes\\*\\personaje.json``. Devuelve (paquetes, errores).

    Cada paquete es un dict normalizado:
      clave, nombre, despierta, personalidad, imagenes, voz, carpeta, carpeta_chibi
    ``errores`` es una lista de (nombre_carpeta, mensaje).
    """
    paquetes, errores = [], []
    raiz = dir_paquetes(base)
    if not os.path.isdir(raiz):
        return paquetes, errores
    for nombre_dir in sorted(os.listdir(raiz)):
        carpeta = os.path.join(raiz, nombre_dir)
        if not os.path.isdir(carpeta):
            continue
        if nombre_dir.startswith('.') or nombre_dir.lower() == 'ejemplo':
            continue                                  # 'ejemplo' es solo una plantilla
        cfg_path = os.path.join(carpeta, 'personaje.json')
        if not os.path.isfile(cfg_path):
            errores.append((nombre_dir, 'falta personaje.json'))
            continue
        try:
            with open(cfg_path, encoding='utf-8-sig') as f:
                d = json.load(f)
        except Exception as e:
            errores.append((nombre_dir, 'personaje.json no es JSON valido: %s' % e))
            continue
        if not isinstance(d, dict):
            errores.append((nombre_dir, 'personaje.json debe ser un objeto JSON'))
            continue
        clave = _slug(d.get('clave') or nombre_dir)
        nombre = str(d.get('nombre') or '').strip() or nombre_dir
        despierta = str(d.get('despierta') or '').strip()
        personalidad = str(d.get('personalidad') or '').strip()
        imagenes = str(d.get('imagenes') or 'chibi').strip() or 'chibi'
        voz = str(d.get('voz') or '').strip()
        # las imágenes tienen que estar DENTRO de la carpeta del paquete (ni rutas absolutas ni "..")
        try:
            raiz_paq = os.path.normcase(os.path.realpath(carpeta))
            chibi = os.path.normcase(os.path.realpath(os.path.join(carpeta, imagenes)))
            dentro = os.path.commonpath([raiz_paq, chibi]) == raiz_paq
        except (OSError, ValueError):
            dentro = False
        if not dentro:
            errores.append((nombre_dir, '"imagenes" apunta fuera de la carpeta del paquete: no se usa'))
            imagenes = 'chibi'
        if not personalidad:
            personalidad = ('Eres %s, un personaje de Claudia. Responde con tu propio caracter, '
                            'en espanol claro y en frases breves y hablables.' % nombre)
        paquetes.append({
            'clave': clave, 'nombre': nombre, 'despierta': despierta,
            'personalidad': personalidad, 'imagenes': imagenes, 'voz': voz,
            'carpeta': carpeta,
            'carpeta_chibi': os.path.join(carpeta, imagenes),
        })
    return paquetes, errores


def _regex_despierta(despierta):
    """Palabra de activacion del paquete -> expresion regular (tolera tildes y variantes)."""
    if not despierta:
        return None
    t = despierta.strip().lower()
    t = (t.replace('á', 'a').replace('é', 'e').replace('í', 'i')
         .replace('ó', 'o').replace('ú', 'u').replace('ü', 'u'))
    # variantes simples: la palabra tal cual y sin la ultima vocal (por si Whisper la corta)
    alts = {re.escape(t)}
    if len(t) > 3:
        alts.add(re.escape(t[:-1]))
    return re.compile(r'^(?:' + '|'.join(sorted(alts)) + r')$', re.I)


def entrada_personaje(paq, cfg=None):
    """Convierte un paquete en una entrada compatible con el dict PERSONAJES de claudia.py."""
    cfg = cfg or {}
    clave = paq['clave']
    idiomas = ('es', 'ja') if str(cfg.get('voz_idioma', '')).lower().startswith('ja') else ('es',)
    return {
        'nombre': paq['nombre'],
        'chibi': clave,                      # subcarpeta de avatar3d\\chibi (creada por enlace)
        'voz': (paq['voz'] or None),         # '' = voz normal de Claudia (None)
        'personalidades': False,             # caracter fijo (no las personalidades de Claude)
        'modelo': None,
        'idiomas': idiomas,
        'clave_idioma': clave + '_idioma',
        'prompt': paq['personalidad'],
        'saludos': ('Hola, soy %s. ¿En que te ayudo?' % paq['nombre'],
                    'Soy %s, aqui estoy. ¿Que hacemos?' % paq['nombre']),
        'descanso': 'Quedo en espera. Di %s si me necesitas.' % paq['nombre'],
        # solo para la documentacion/herramientas: de donde salieron las imagenes
        '_paquete': paq['carpeta'],
    }


def _tiene_imagenes(carpeta_chibi):
    if not os.path.isdir(carpeta_chibi):
        return False
    for _raiz, _dirs, archivos in os.walk(carpeta_chibi):
        if any(a.lower().endswith(('.png', '.webp')) for a in archivos):
            return True
    return False


def crear_enlace(clave, carpeta_chibi, base, logger=None):
    """Enlaza ``avatar3d\\chibi\\<clave>`` -> carpeta de imagenes del paquete (mejor esfuerzo).

    En Windows usa una junction (no necesita administrador). Si ya existe o falla, no hace nada.
    """
    destino = os.path.join(base, 'avatar3d', 'chibi', clave)
    if os.path.exists(destino):
        return False
    if not _tiene_imagenes(carpeta_chibi):
        return False
    try:
        if os.name == 'nt':
            import _winapi                    # sin cmd.exe: el nombre de la carpeta nunca se interpreta
            _winapi.CreateJunction(carpeta_chibi, destino)
        else:
            os.symlink(carpeta_chibi, destino, target_is_directory=True)
        if logger:
            logger('Paquete %s: imagenes enlazadas en avatar3d\\chibi\\%s' % (clave, clave))
        return True
    except Exception as e:
        if logger:
            logger('Paquete %s: no pude enlazar imagenes (%s)' % (clave, e))
        return False


def aplicar(PERSONAJES, NOMBRES_PERSONAJE=None, CFG=None, base=None, logger=None):
    """Carga los paquetes y los suma a PERSONAJES / NOMBRES_PERSONAJE (y enlaza sus imagenes).

    No pisa el personaje de serie (claude/claudia) ni claves ya existentes. Respeta
    ``personajes_borrador`` de config.json. Devuelve la lista de claves cargadas.
    """
    base = base or os.path.dirname(os.path.abspath(__file__))
    CFG = CFG or {}
    cargadas = []
    paquetes, errores = leer_paquetes(base)
    lista = CFG.get('personajes_borrador')
    if isinstance(lista, str):
        lista = [lista]
    elif not isinstance(lista, (list, tuple)):
        lista = []                                    # un número u otra cosa: no se rompe
    borrador = {str(x).strip().lower() for x in lista}
    for paq in paquetes:
        clave = paq['clave']
        if not clave or clave in RESERVADOS or clave in PERSONAJES:
            continue
        if clave in borrador:
            continue
        PERSONAJES[clave] = entrada_personaje(paq, CFG)
        if NOMBRES_PERSONAJE is not None:
            rx = _regex_despierta(paq['despierta'])
            if rx is not None:
                NOMBRES_PERSONAJE[clave] = rx
        crear_enlace(clave, paq['carpeta_chibi'], base, logger)
        cargadas.append(clave)
    if logger and errores:
        for nombre, msg in errores:
            logger('Paquete %s: %s' % (nombre, msg))
    return cargadas


def _main():
    base = os.path.dirname(os.path.abspath(__file__))
    paquetes, errores = leer_paquetes(base)
    if not paquetes and not errores:
        print('No hay paquetes en %s' % dir_paquetes(base))
        return 0
    for p in paquetes:
        imgs = 'con imagenes' if _tiene_imagenes(p['carpeta_chibi']) else 'sin imagenes (usara el reposo de Claudia)'
        print('- %-12s %-20s voz=%s  %s' % (p['clave'], p['nombre'], p['voz'] or '(Claudia)', imgs))
    for nombre, msg in errores:
        print('! %s: %s' % (nombre, msg))
    return 0


if __name__ == '__main__':
    sys.exit(_main())
