"""respaldo.py (11-11-2026): respaldo automático de las cosas importantes del disco C al disco D, sin tokens.

Por qué: el SSD C: tiene sectores dañados/pendientes (cuelgue del 29-10). Si muere, lo importante ya está en D.

Qué hace:
- Copia incremental hacia D:\\Respaldo_PC\\<nombre de la carpeta>\\... (config "respaldo_destino"). NUNCA borra nada en
 D: si algo se borra en C, la copia de D se conserva.
- Si un archivo cambió, la copia anterior pasa a D:\\Respaldo_PC\\Versiones_anteriores\\<fecha>\\... y se guarda
 "respaldo_versiones_dias" (7) días.
- Salta los archivos de OneDrive que están "solo en la nube" (no los descarga), cachés, temporales, node_modules,
 venv, la caché de NVIDIA (DXCache/D3DSCache) y credenciales/tokens (.credentials.json, token*.json...).
- Corre como proceso aparte con prioridad mínima de procesador y de disco (no molesta).
- Archivos que no se pudieron LEER por error del disco (CRC, error de E/S): se anotan y Claude avisa (posible daño).
 Los que estaban en uso solo se anotan en el registro.
- Para a pedido: si aparece tmp\\respaldo_parar (Claudia lo deja al empezar un juego o una transmisión), termina el
 archivo actual y queda "pausado"; la próxima vez sigue donde iba (es incremental).

Registro: respaldo.log (rota a .1 sobre 512 KB). Estado: memoria\\respaldo_estado.json.
Uso a mano: venv\\Scripts\\python.exe respaldo.py --correr (o --medir para solo calcular tamaños)
"""
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(BASE, 'respaldo.log')
ESTADO = os.path.join(BASE, 'memoria', 'respaldo_estado.json')
PARAR = os.path.join(BASE, 'tmp', 'respaldo_parar')
CONFIG = os.path.join(BASE, 'config.json')

VERSIONES = 'Versiones_anteriores'
PARCIAL = '.respaldo_parcial'

# carpetas por defecto (config "respaldo_carpetas" las reemplaza). origen admite ~ y %VARIABLES%.
# solo_ext: solo esas extensiones; excluir: nombres o patrones (de carpeta o archivo) a saltar dentro de esa carpeta.
CARPETAS_DEF = [
    {'nombre': 'OneDrive', 'origen': '~\\OneDrive'},          # Escritorio, Documentos, Imágenes... (los locales)
    {'nombre': 'Descargas (documentos)', 'origen': '~\\Downloads',
     'solo_ext': ['.pdf', '.doc', '.docx', '.xls', '.xlsx', '.xlsm', '.ppt', '.pptx', '.csv', '.txt', '.odt', '.ods',
                  '.odp', '.mpp', '.rtf', '.md', '.drawio']},
    {'nombre': 'Videos', 'origen': '~\\Videos'},
    {'nombre': 'Claude (memorias y skills)', 'origen': '~\\.claude',
     'excluir': ['.credentials.json', 'cache', 'paste-cache', 'shell-snapshots', 'plugins', 'session-env',
                 'sessions', 'daemon*', 'telemetry', 'statsig', 'remote-settings*', 'policy-limits*',
                 'mcp-needs-auth-cache.json', 'downloads', 'chrome', 'jobs', 'state']},
    {'nombre': 'Partidas\\Steam userdata', 'origen': '%ProgramFiles(x86)%\\Steam\\userdata'},
    {'nombre': 'Partidas\\Sekiro', 'origen': '%APPDATA%\\Sekiro'},
    {'nombre': 'Partidas\\Balatro', 'origen': '%APPDATA%\\Balatro'},
    {'nombre': 'Partidas\\GSE Saves', 'origen': '%APPDATA%\\GSE Saves'},
    {'nombre': 'Partidas\\Helldivers (Arrowhead)', 'origen': '%APPDATA%\\Arrowhead'},
    {'nombre': 'Partidas\\Palworld', 'origen': '%LOCALAPPDATA%\\Pal\\Saved\\SaveGames'},
    {'nombre': 'Partidas\\Expedition 33 (Sandfall)', 'origen': '%LOCALAPPDATA%\\Sandfall\\Saved\\SaveGames'},
    {'nombre': 'Partidas\\Forager', 'origen': '%LOCALAPPDATA%\\Forager'},
    {'nombre': 'Partidas\\LocalLow', 'origen': '~\\AppData\\LocalLow',
     'excluir': ['Microsoft', 'NVIDIA', 'Temp', 'Unity', '*.log']},
    {'nombre': 'Marcadores de Brave', 'origen': '%LOCALAPPDATA%\\BraveSoftware\\Brave-Browser\\User Data\\Default',
     'solo_nombres': ['Bookmarks', 'Bookmarks.bak'], 'sin_subcarpetas': True},
]

# siempre fuera (carpetas): cachés, temporales, entornos y la caché de NVIDIA (regla del usuario: no tocarla)
EXCLUIR_CARPETAS = {'node_modules', 'venv', '.venv', '__pycache__', 'cache', 'caches', 'code cache', 'gpucache',
                    'shadercache', 'dxcache', 'd3dscache', 'nv_cache', 'temp', 'tmp', 'crashdumps', 'crashpad',
                    '.cache', '.npm', '.gradle', VERSIONES.lower()}
# siempre fuera (archivos): temporales, a medio bajar, claves y tokens
EXCLUIR_ARCHIVOS = ['~$*', '*.tmp', '*.temp', '*.crdownload', '*.part', '*.partial', '*' + PARCIAL, 'thumbs.db',
                    'desktop.ini', '.credentials.json', '*credentials*.json', 'token*.json', '*.pem', '*.ppk',
                    'id_rsa*', 'id_ed25519*', 'cookies', 'login data*', 'web data*', 'history',
                    'nul', 'con', 'aux', 'prn']   # 24-12: nombres de dispositivo de Windows (un "nul" botaba todo)

F_OFFLINE = 0x1000                 # archivo "solo en la nube" (OneDrive): no se lee para no descargarlo
F_RECALL_OPEN = 0x40000
F_RECALL_DATA = 0x400000
ERR_DANO = {23, 483, 1117, 1392, 1393}   # CRC, hardware, E/S, archivo/disco corrupto = posible daño del disco
ERR_USO = {32, 33}                       # en uso por otro programa


# ------------------------------------------------------------------ utilidades
def _log(msg):
    try:
        if os.path.exists(LOG) and os.path.getsize(LOG) > 512 * 1024:
            os.replace(LOG, LOG + '.1')
        with open(LOG, 'a', encoding='utf-8') as f:
            f.write('%s  %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), msg))
    except OSError:
        pass


def leer_config():
    try:
        with open(CONFIG, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def leer_estado():
    try:
        with open(ESTADO, encoding='utf-8') as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def guardar_estado(**cambios):
    d = leer_estado()
    d.update(cambios)
    try:
        os.makedirs(os.path.dirname(ESTADO), exist_ok=True)
        tmp = ESTADO + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, ESTADO)
    except OSError:
        pass
    return d


def tam(b):
    b = float(b or 0)
    if b >= 1024 ** 3:
        return ('%.1f GB' % (b / 1024 ** 3)).replace('.', ',')
    if b >= 1024 ** 2:
        return '%d MB' % round(b / 1024 ** 2)
    return '%d KB' % max(1, round(b / 1024))


def _lp(p):
    """Ruta larga de Windows (más de 240 letras) con el prefijo \\\\?\\."""
    if os.name == 'nt' and len(p) > 240 and not p.startswith('\\\\?\\'):
        return '\\\\?\\' + os.path.abspath(p)
    return p


def _expandir(p):
    return os.path.normpath(os.path.expandvars(os.path.expanduser(str(p or ''))))


def carpetas(cfg=None):
    cfg = cfg if cfg is not None else leer_config()
    lista = cfg.get('respaldo_carpetas')
    if not isinstance(lista, list) or not lista:
        lista = CARPETAS_DEF
    out = []
    for c in lista:
        if isinstance(c, str):
            c = {'origen': c, 'nombre': os.path.basename(_expandir(c).rstrip('\\/')) or 'carpeta'}
        if not isinstance(c, dict) or not c.get('origen'):
            continue
        c = dict(c)
        c['origen_real'] = _expandir(c['origen'])
        c['nombre'] = re.sub(r'[<>:"/|?*]', '_', str(c.get('nombre') or os.path.basename(c['origen_real'])))
        out.append(c)
    return out


def destino(cfg=None):
    cfg = cfg if cfg is not None else leer_config()
    return _expandir(cfg.get('respaldo_destino') or 'D:\\Respaldo_PC')


def _coincide(nombre, patrones):
    n = nombre.lower()
    return any(fnmatch.fnmatch(n, p.lower()) for p in patrones)


# ------------------------------------------------------------------ recorrer
def recorrer(c, dest_raiz, contar):
    """Genera (origen, destino, tamaño, mtime) de los archivos a considerar en la carpeta c. contar = dict de
 contadores ('nube', 'sin_permiso', 'danados' [lista])."""
    raiz = c['origen_real']
    if not os.path.isdir(raiz):
        return
    solo_ext = {e.lower() for e in (c.get('solo_ext') or [])}
    solo_nombres = {n.lower() for n in (c.get('solo_nombres') or [])}
    excluir = list(c.get('excluir') or [])
    dest_base = os.path.join(dest_raiz, c['nombre'])
    pila = [raiz]
    while pila:
        carpeta = pila.pop()
        try:
            entradas = list(os.scandir(_lp(carpeta)))
        except OSError as e:
            w = getattr(e, 'winerror', None)
            if w in ERR_DANO:
                contar['danados'].append(carpeta)
                _log('POSIBLE DAÑO: no pude leer la carpeta %s (%s)' % (carpeta, e))
            else:
                contar['sin_permiso'] += 1
            continue
        for en in entradas:
            nombre = en.name
            ruta = os.path.join(carpeta, nombre)
            try:
                if en.is_dir(follow_symlinks=False):
                    if c.get('sin_subcarpetas'):
                        continue
                    if en.is_symlink() or (hasattr(en, 'is_junction') and en.is_junction()):
                        continue
                    if nombre.lower() in EXCLUIR_CARPETAS or _coincide(nombre, excluir):
                        continue
                    pila.append(ruta)
                    continue
                if en.is_symlink():
                    continue
                if _coincide(nombre, EXCLUIR_ARCHIVOS) or _coincide(nombre, excluir):
                    continue
                if solo_nombres and nombre.lower() not in solo_nombres:
                    continue
                if solo_ext and os.path.splitext(nombre)[1].lower() not in solo_ext:
                    continue
                st = en.stat(follow_symlinks=False)
                attrs = getattr(st, 'st_file_attributes', 0)
                if attrs & (F_OFFLINE | F_RECALL_OPEN | F_RECALL_DATA):
                    contar['nube'] += 1
                    continue
            except OSError:
                contar['sin_permiso'] += 1
                continue
            rel = os.path.relpath(ruta, raiz)
            yield ruta, os.path.join(dest_base, rel), st.st_size, st.st_mtime


def _igual(dest, tam_, mtime):
    try:
        st = os.stat(_lp(dest))
    except OSError:
        return False
    return st.st_size == tam_ and abs(st.st_mtime - mtime) <= 2


def medir(cfg=None):
    """Solo calcula: {nombre: (archivos, bytes, bytes por copiar)} + totales. No copia nada."""
    cfg = cfg if cfg is not None else leer_config()
    dest = destino(cfg)
    contar = {'nube': 0, 'sin_permiso': 0, 'danados': []}
    out = {}
    for c in carpetas(cfg):
        n = b = pend = 0
        for src, dst, size, mt in recorrer(c, dest, contar):
            n += 1
            b += size
            if not _igual(dst, size, mt):
                pend += size
        out[c['nombre']] = (n, b, pend)
    return out, contar


# ------------------------------------------------------------------ copiar
def _bajar_prioridad():
    try:
        import psutil
        p = psutil.Process()
        p.nice(psutil.IDLE_PRIORITY_CLASS)
        p.ionice(psutil.IOPRIO_VERYLOW)
    except Exception:
        pass


def _purgar_versiones(dest, dias):
    raiz = os.path.join(dest, VERSIONES)
    if not os.path.isdir(raiz) or dias <= 0:
        return
    limite = time.strftime('%Y-%m-%d', time.localtime(time.time() - dias * 86400))
    for d in os.listdir(raiz):
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}', d) and d < limite:
            try:
                shutil.rmtree(_lp(os.path.join(raiz, d)))     # solo versiones viejas dentro del respaldo
                _log('Versiones anteriores del %s borradas (más de %d días)' % (d, dias))
            except OSError as e:
                _log('No pude borrar versiones del %s: %s' % (d, e))


def _avisar_celular(texto):
    """Falla o posible daño del disco: aviso al celular (avisos_celular.avisar, tipo 'respaldo'). Nunca rompe."""
    if not texto:
        return ''
    try:
        import avisos_celular
        r = avisos_celular.avisar('respaldo', texto.replace(' punto log', '.log'))
        _log('Aviso al celular: %s' % r)
        return r
    except Exception as e:
        _log('Aviso al celular no enviado: %s' % e)
        return ''


def _hay_que_parar():
    return os.path.exists(PARAR)


class ErrorLado(OSError):
    """Error de copia con el lado que falló: 'leer' (disco de origen) o 'escribir' (disco D)."""

    def __init__(self, lado, e):
        super().__init__(getattr(e, 'errno', None), str(e))
        self.lado, self.w, self.original = lado, getattr(e, 'winerror', None), e

    def __str__(self):
        return str(self.original)


def _copiar(src, dst):
    """Copia a mano (bloques de 1 MB) para saber si el error fue al LEER C o al ESCRIBIR D; luego fechas."""
    try:
        fi = open(_lp(src), 'rb')
    except OSError as e:
        raise ErrorLado('leer', e)
    with fi:
        try:
            fo = open(_lp(dst), 'wb')
        except OSError as e:
            raise ErrorLado('escribir', e)
        with fo:
            while True:
                try:
                    bloque = fi.read(1024 * 1024)
                except OSError as e:
                    raise ErrorLado('leer', e)
                if not bloque:
                    break
                try:
                    fo.write(bloque)
                except OSError as e:
                    raise ErrorLado('escribir', e)
    try:
        shutil.copystat(_lp(src), _lp(dst))
    except OSError:
        st = os.stat(_lp(src))
        os.utime(_lp(dst), (st.st_atime, st.st_mtime))


def correr(cfg=None, parar=None):
    """El respaldo completo. Devuelve el estado final (dict)."""
    cfg = cfg if cfg is not None else leer_config()
    parar = parar or _hay_que_parar
    dest = destino(cfg)
    hoy = time.strftime('%Y-%m-%d')
    dir_ver = os.path.join(dest, VERSIONES, hoy)
    ver_max = float(cfg.get('respaldo_version_max_mb', 1024) or 0) * 1024 * 1024
    guardar_estado(en_curso=True, pid=os.getpid(), ultimo_inicio=time.time(), progreso_archivos=0,
                   progreso_bytes=0, pedido_manual=False)
    _log('=== Respaldo: empiezo (destino %s)' % dest)
    contar = {'nube': 0, 'sin_permiso': 0, 'danados': []}
    r = {'copiados': 0, 'bytes': 0, 'iguales': 0, 'versiones': 0, 'en_uso': 0, 'no_leidos': 0, 'errores_d': 0}
    resultado = 'ok'
    mensaje = ''
    try:
        if not os.path.splitdrive(dest)[0] or not os.path.exists(os.path.splitdrive(dest)[0] + '\\'):
            raise RuntimeError('no encuentro el disco de destino (%s)' % dest)
        os.makedirs(dest, exist_ok=True)
        # 1) qué hay que copiar
        lista = []
        total_pend = 0
        for c in carpetas(cfg):
            if not os.path.isdir(c['origen_real']):
                _log('(no existe, la salto) %s' % c['origen_real'])
                continue
            for src, dst, size, mt in recorrer(c, dest, contar):
                if _igual(dst, size, mt):
                    r['iguales'] += 1
                else:
                    lista.append((src, dst, size, mt))
                    total_pend += size
        libre = shutil.disk_usage(dest).free
        total_d = shutil.disk_usage(dest).total
        min_libre = total_d * float(cfg.get('respaldo_min_libre_pct', 15) or 0) / 100.0
        tope = float(cfg.get('respaldo_max_gb', 50) or 0) * 1024 ** 3
        _log('Por copiar: %d archivos (%s); ya iguales: %d; solo en la nube (no se bajan): %d; libre en D: %s'
             % (len(lista), tam(total_pend), r['iguales'], contar['nube'], tam(libre)))
        if libre - total_pend < min_libre:
            raise RuntimeError('no cabe: quedaría menos del %s%% libre en %s' % (cfg.get('respaldo_min_libre_pct', 15),
                                                                            os.path.splitdrive(dest)[0]))
        if tope and total_pend > tope:
            raise RuntimeError('hay %s por copiar (más del tope de %s): revisa las carpetas' % (
                tam(total_pend), tam(tope)))
        # 2) copiar (los más chicos primero: lo importante suele ser liviano)
        lista.sort(key=lambda x: x[2])
        ultimo_guardado = time.time()
        for src, dst, size, mt in lista:
            if parar():
                resultado = 'pausado'
                _log('Pausado a pedido (juego o transmisión); sigo la próxima vez.')
                break
            try:
                os.makedirs(_lp(os.path.dirname(dst)), exist_ok=True)
                tmp = dst + PARCIAL
                _copiar(src, tmp)
                if os.path.exists(_lp(dst)):
                    if ver_max and size <= ver_max:     # la copia anterior pasa a "Versiones anteriores"
                        rel = os.path.relpath(dst, dest)
                        vdst = os.path.join(dir_ver, rel)
                        os.makedirs(_lp(os.path.dirname(vdst)), exist_ok=True)
                        if os.path.exists(_lp(vdst)):
                            os.remove(_lp(vdst))
                        os.replace(_lp(dst), _lp(vdst))
                        r['versiones'] += 1
                os.replace(_lp(tmp), _lp(dst))
                r['copiados'] += 1
                r['bytes'] += size
            except OSError as e:
                w = getattr(e, 'w', None) or getattr(e, 'winerror', None)
                try:
                    if os.path.exists(_lp(dst + PARCIAL)):
                        os.remove(_lp(dst + PARCIAL))
                except OSError:
                    pass
                lado = getattr(e, 'lado', '')
                if lado == 'leer' and w in (2, 3):
                    _log('(ya no existe, lo salto) %s' % src)   # se borró entre la revisión y la copia
                elif lado != 'leer' and not (lado == '' and w in ERR_USO):
                    r['errores_d'] += 1                  # el problema es al escribir en D, no al leer C
                    _log('No pude escribir en D: %s (%s)' % (dst, e))
                elif w in ERR_DANO:
                    contar['danados'].append(src)
                    _log('POSIBLE DAÑO DEL DISCO: no pude leer %s (%s)' % (src, e))
                elif w in ERR_USO:
                    r['en_uso'] += 1
                    _log('(en uso, lo salto) %s' % src)
                else:
                    r['no_leidos'] += 1
                    _log('No pude copiar %s (%s)' % (src, e))
            if time.time() - ultimo_guardado > 20:
                ultimo_guardado = time.time()
                guardar_estado(progreso_archivos=r['copiados'], progreso_bytes=r['bytes'],
                               progreso_total=len(lista), progreso_total_bytes=total_pend)
        _purgar_versiones(dest, int(cfg.get('respaldo_versiones_dias', 7) or 0))
        if resultado == 'ok' and (contar['danados'] or r['errores_d'] or r['no_leidos']):
            resultado = 'con_errores'
    except Exception as e:
        resultado = 'fallo'
        mensaje = str(e)[:200]
        _log('FALLÓ el respaldo: %s' % mensaje)
    fin = time.time()
    danados = contar['danados']
    aviso = resultado == 'fallo' or bool(danados) or r['errores_d'] > 0
    cambios = dict(en_curso=False, pid=0, ultimo_fin=fin, resultado=resultado, mensaje=mensaje,
                   copiados=r['copiados'], bytes=r['bytes'], iguales=r['iguales'], versiones=r['versiones'],
                   en_uso=r['en_uso'], no_leidos=r['no_leidos'], errores_d=r['errores_d'], nube=contar['nube'],
                   danados=danados[:50], n_danados=len(danados))
    if resultado in ('ok', 'con_errores'):
        cambios['ultimo_ok'] = fin
    if aviso:
        cambios['aviso_pendiente'] = True
    e_final = guardar_estado(**cambios)
    if aviso:                                       # 11-11: también al celular (avisos_celular.py), nunca rompe
        _avisar_celular(texto_problema(e_final))
    _log('=== Respaldo %s: %d copiados (%s), %d iguales, %d versiones guardadas, %d en uso, %d no leídos, '
         '%d posibles daños, %d solo en la nube' % (resultado, r['copiados'], tam(r['bytes']), r['iguales'],
                                                    r['versiones'], r['en_uso'], r['no_leidos'], len(danados),
                                                    contar['nube']))
    return leer_estado()


# ------------------------------------------------------------------ para Claudia
def corriendo():
    """True si hay un respaldo copiando ahora (proceso vivo)."""
    e = leer_estado()
    pid = int(e.get('pid') or 0)
    if not e.get('en_curso') or not pid:
        return False
    try:
        import psutil
        p = psutil.Process(pid)
        return any('respaldo.py' in str(a) for a in p.cmdline())
    except Exception:
        return False


def lanzar(motivo=''):
    """Lanza el respaldo en un proceso aparte, prioridad mínima, sin ventana. 'ya' si ya corría."""
    if corriendo():
        return 'ya'
    try:
        if os.path.exists(PARAR):
            os.remove(PARAR)
    except OSError:
        pass
    py = os.path.join(BASE, 'venv', 'Scripts', 'pythonw.exe')
    if not os.path.exists(py):
        py = sys.executable
    env = dict(os.environ)
    t = os.path.join(BASE, 'tmp')
    env['TMP'] = env['TEMP'] = t                   # nada de temporales en C
    flags = 0x00000040 | 0x08000000                # IDLE_PRIORITY_CLASS | CREATE_NO_WINDOW
    subprocess.Popen([py, os.path.join(BASE, 'respaldo.py'), '--correr'], cwd=BASE, env=env, creationflags=flags,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    guardar_estado(ultimo_lanzado=time.time(), motivo=motivo)
    _log('Lanzado (%s)' % (motivo or 'a mano'))
    return 'lanzado'


def pedir_pausa():
    try:
        os.makedirs(os.path.dirname(PARAR), exist_ok=True)
        with open(PARAR, 'w') as f:
            f.write(str(time.time()))
    except OSError:
        pass


def pedir_manual():
    """Pedido por voz con un juego abierto o transmitiendo: se hace apenas se pueda."""
    guardar_estado(pedido_manual=True)


def toca(cfg, ahora=None, inactivo_s=0.0):
    """¿Corresponde respaldar ahora? -> motivo o ''. (Claudia ya revisó que no hay juego ni transmisión.)
 - pedido por voz pendiente;
 - pasó la hora "respaldo_hora" (03:30) de hoy y desde entonces no se lanzó;
 - "respaldo_inactivo_min" (30) sin tocar el PC y el último respaldo bueno tiene más de 20 h.
 Nunca relanza antes de 1 h del último intento."""
    ahora = ahora or time.time()
    e = leer_estado()
    if e.get('pedido_manual'):
        return 'pedido'
    ultimo_lanz = float(e.get('ultimo_lanzado') or 0)
    if ahora - ultimo_lanz < 3600:
        return ''
    try:
        h, m = [int(x) for x in str(cfg.get('respaldo_hora', '03:30')).split(':')[:2]]
    except Exception:
        h, m = 3, 30
    lt = time.localtime(ahora)
    hora_hoy = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, h, m, 0, 0, 0, -1))
    if ahora >= hora_hoy and ultimo_lanz < hora_hoy and ahora - hora_hoy < 6 * 3600:
        return 'hora'
    ultimo_ok = float(e.get('ultimo_ok') or 0)
    inact = float(cfg.get('respaldo_inactivo_min', 30) or 0) * 60
    if inact and inactivo_s >= inact and ahora - ultimo_ok > 20 * 3600:
        return 'inactivo'
    return ''


def aviso_pendiente():
    """Texto para Claude si el último respaldo falló o hubo archivos dañados (y lo marca como dicho), o ''."""
    e = leer_estado()
    if not e.get('aviso_pendiente'):
        return ''
    guardar_estado(aviso_pendiente=False)
    return texto_problema(e)


def texto_problema(e):
    if e.get('resultado') == 'fallo':
        return 'Ojo: el respaldo de tus cosas falló: %s. Lo vuelvo a intentar más tarde.' % (
            e.get('mensaje') or 'no sé por qué')
    n = int(e.get('n_danados') or 0)
    if n:
        return ('Ojo, importante: en el respaldo hubo %d archivo%s del disco C que no se pudo%s leer por un error '
                'del disco. Puede ser el daño del disco C. Los anoté en respaldo punto log.'
                % (n, '' if n == 1 else 's', '' if n == 1 else 'ieron'))
    if int(e.get('errores_d') or 0):
        return 'Ojo: en el respaldo no pude escribir algunos archivos en el disco D. Revisa respaldo punto log.'
    return ''


def _hace(t):
    s = max(0, time.time() - t)
    if s < 90:
        return 'recién'
    if s < 3600:
        return 'hace %d minutos' % round(s / 60)
    if s < 86400:
        h = round(s / 3600)
        return 'hace %d hora%s' % (h, '' if h == 1 else 's')
    d = int(s // 86400)
    return 'ayer' if d == 1 else 'hace %d días' % d


def cuando_texto():
    e = leer_estado()
    if corriendo():
        n, b = int(e.get('progreso_archivos') or 0), e.get('progreso_bytes') or 0
        tot = int(e.get('progreso_total') or 0)
        if tot:
            return 'Estoy respaldando ahora: llevo %d de %d archivos, %s.' % (n, tot, tam(b))
        return 'Estoy respaldando ahora mismo; todavía estoy viendo qué cambió.'
    ok = float(e.get('ultimo_ok') or 0)
    if not ok:
        if e.get('resultado') == 'fallo':
            return texto_problema(e)
        return 'Todavía no he hecho ningún respaldo. Si quieres, dime: respalda mis cosas ahora.'
    hora = time.strftime('%H:%M', time.localtime(ok))
    txt = 'El último respaldo terminó %s, a las %s' % (_hace(ok), hora)
    if e.get('resultado') in ('ok', 'con_errores') and float(e.get('ultimo_fin') or 0) == ok:
        txt += ', y copié %d archivo%s nuevo%s o cambiado%s.' % (
            int(e.get('copiados') or 0), *(('', '', '') if int(e.get('copiados') or 0) == 1 else ('s', 's', 's')))
    else:
        txt += '.'
    if e.get('resultado') == 'pausado':
        txt += ' Después empecé otro y lo pausé; lo termino cuando el PC esté libre.'
    elif e.get('resultado') == 'fallo':
        txt += ' El intento siguiente falló: %s.' % (e.get('mensaje') or 'no sé por qué')
    if int(e.get('n_danados') or 0):
        txt += ' ' + texto_problema(e)
    return txt


# ------------------------------------------------------------------ entender la voz (puro, sin efectos)
def normalizar(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(ch for ch in t if unicodedata.category(ch) != 'Mn')
    t = re.sub(r'[^a-z0-9ñ ]+', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


_PREF = re.compile(r'^(?:(?:oye|hey|claude|claudia|claude|claude|claude|y|ya|ahora|porfa|por favor|puedes|podrias|'
                   r'me puedes|quiero que|necesito que)\s+)+')
_OBJ = (r'(?:mis cosas|mis archivos|mis documentos|mis datos|mi pc|el pc|mi computador|el computador|todo|'
        r'las cosas importantes|lo importante|el disco c|mis cosas importantes|mis partidas)')
_RESP = r'(?:respaldo|backup|copia de seguridad|copia de respaldo)'


def entender(n):
    """-> 'ahora' | 'cuando' | None. Conservador: solo frases claras sobre el respaldo del PC."""
    n = _PREF.sub('', normalizar(n)).strip()
    if not n or len(n.split()) > 14:
        return None
    if re.search(r'\b(?:conversacion|chat|config|codigo|claudia py|proyecto de|carpeta de|del archivo|whatsapp|'
                 r'telefono|celular)\b', n):
        return None
    # ¿cuándo fue el último respaldo? / ¿cómo va el respaldo? / ¿respaldaste mis cosas?
    if re.search(r'\b(?:cuando|a que hora|que dia)\b.*\b(?:%s|respaldaste|respaldo|respaldamos)\b' % _RESP, n) \
            or re.search(r'\b(?:como va|como vas con|como esta|como anda|se hizo|hiciste|funciono|termino|terminaste|'
                         r'esta listo|ultimo)\b.*\b%s\b' % _RESP, n) \
            or re.search(r'\b(?:respaldaste|ya respaldaste|has respaldado)\b', n):
        return 'cuando'
    # respalda mis cosas ahora / haz un respaldo / haz una copia de seguridad de mis cosas
    ahora = r'(?: (?:ahora|ya|altiro|al tiro|ahora mismo|ahora ya|por favor|porfa))*'
    if re.fullmatch(r'(?:respalda|respaldame|respaldar|respaldes|copia|copiame)(?: (?:de nuevo|otra vez))? %s%s'
                    % (_OBJ, ahora) + r'(?: (?:al|en el) disco d)?' + ahora, n) \
            or re.fullmatch(r'(?:respalda|respaldame)(?: todo)?' + ahora, n) \
            or re.fullmatch(r'(?:haz|hazme|has|hace|crea|inicia|empieza|corre|lanza|comienza)(?: (?:un|una|el|la))?'
                            r'(?: nuevo| nueva)? %s(?: (?:de|del|a) (?:%s|pc|computador|disco c))?%s'
                            r'(?: (?:al|en el) disco d)?%s' % (_RESP, _OBJ, ahora, ahora), n):
        return 'ahora'
    return None


if __name__ == '__main__':
    os.environ.setdefault('TMP', os.path.join(BASE, 'tmp'))
    if '--medir' in sys.argv:
        datos, cont = medir()
        tot = pend = 0
        for k, (n, b, p) in datos.items():
            print('%-38s %7d archivos %10s (por copiar %s)' % (k, n, tam(b), tam(p)))
            tot += b
            pend += p
        print('TOTAL %s, por copiar %s; solo en la nube (no se bajan): %d' % (tam(tot), tam(pend), cont['nube']))
    elif '--correr' in sys.argv:
        _bajar_prioridad()
        if corriendo() and int(leer_estado().get('pid') or 0) != os.getpid():
            _log('Ya había un respaldo corriendo: no lanzo otro.')
            sys.exit(0)
        correr()
