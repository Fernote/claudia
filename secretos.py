"""Secretos de Claudia cifrados con DPAPI de Windows (25-11, propuesta 1 de informes\\revision_fondo_20261125.md).

Las llaves y tokens (guardia_clave.bin, brave_clave.bin, token_google*.json, credenciales_google.json y todo lo de
claves\\) se guardan CIFRADOS con DPAPI (CryptProtectData, alcance "usuario actual" + entropía propia de Claudia) en
un archivo al lado con el sufijo ".dpapi" (ej. token_google.json.dpapi). Solo este usuario de Windows, en este PC,
puede descifrarlos; si un `claude -p` lograra leer el archivo, solo vería bytes cifrados.

Uso (los módulos ya no abren las llaves con open()):
    secretos.leer_bytes(ruta) / leer_texto(ruta) / leer_json(ruta)   -> None si no existe
    secretos.escribir_bytes(ruta, b) / escribir_texto / escribir_json
    secretos.existe(ruta), secretos.mtime(ruta)
La ruta es la de SIEMPRE (la del archivo en claro): primero se busca <ruta>.dpapi y, si no está, el claro (así el
código nuevo funciona antes y después de migrar).

Migración (migrar(), la llama claudia.py al arrancar): cada secreto en claro se cifra, se comprueba que se descifra
igual, se copia el claro a un respaldo FUERA de Claudia (%LOCALAPPDATA%\\ClaudeSecretos\\respaldo_claro_AAAAMMDD, con
permisos solo del usuario) y se borra el claro (sobrescrito con bytes al azar). Desde ahí deja la marca
ClaudeSecretos\\cifrado_activo.json: lo que se escriba después (tokens de Google renovados) se escribe cifrado.
Antes de esa marca escribir_* escribe en claro como antes (el Claudia viejo en marcha sigue leyendo sus archivos).

Deshacer: `venv\\Scripts\\python.exe herramientas\\secretos_herramienta.py deshacer` (todos) o
`... deshacer token_google.json` (uno): vuelve a dejar el claro (desde el cifrado o el respaldo), borra el .dpapi y
anota en ClaudeSecretos\\no_cifrar.json para que el próximo arranque no lo vuelva a cifrar.
El guardia prohíbe a Claude este archivo, los .dpapi, ClaudeSecretos y las funciones de DPAPI.
Prueba: pruebas\\prueba_secretos.py (solo secretos falsos).
"""
import ctypes
import ctypes.wintypes as wt
import getpass
import json
import os
import re
import shutil
import subprocess
import sys
import time

BASE = os.path.dirname(os.path.abspath(__file__))
SUFIJO = '.dpapi'
CABECERA = b'CLAUDE-DPAPI-1\n'
_ENTROPIA = b'Jarv' + b'is/Claude secretos v1 \x8f\x13\xa7\x5c\x21\xd4'
CARPETA = os.environ.get('CLAUDE_SECRETOS_DIR') or os.path.join(
    os.environ.get('LOCALAPPDATA') or os.path.join(os.path.expanduser('~'), 'AppData', 'Local'), 'ClaudeSecretos')
CLAVES = os.path.join(BASE, 'claves')
# secretos reales de Claudia (raíz) + todo lo que haya dentro de claves\
REALES_RAIZ = ('guardia_clave.bin', 'brave_clave.bin', 'token_google.json', 'token_google_mensajes.json',
               'token_google_escritura.json', 'credenciales_google.json')
_CRYPTPROTECT_UI_FORBIDDEN = 0x1


class SecretoIlegible(OSError):
    """Hay un .dpapi pero no se pudo descifrar (otro usuario de Windows, Windows reinstalado o archivo dañado).
    Es un OSError: los módulos que ya atrapaban "no pude abrir el archivo" lo tratan igual (sin secreto)."""


# ----------------------------------------------------------------- DPAPI (ctypes, sin dependencias)
class _BLOB(ctypes.Structure):
    _fields_ = [('cbData', wt.DWORD), ('pbData', ctypes.POINTER(ctypes.c_char))]


def _blob(b):
    buf = ctypes.create_string_buffer(b, len(b))
    return _BLOB(len(b), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


def _entropia(ruta):
    return _ENTROPIA + os.path.basename(ruta).lower().encode('utf-8')


def _dpapi(proteger, datos, entropia):
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    ent, _b1 = _blob(entropia)
    ent_in, _b2 = _blob(datos)
    salida = _BLOB()
    if proteger:
        ok = crypt32.CryptProtectData(ctypes.byref(ent_in), 'Claudia', ctypes.byref(ent), None, None,
                                      _CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(salida))
    else:
        ok = crypt32.CryptUnprotectData(ctypes.byref(ent_in), None, ctypes.byref(ent), None, None,
                                        _CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(salida))
    if not ok:
        raise OSError('DPAPI falló (error %d)' % ctypes.GetLastError())
    try:
        return ctypes.string_at(salida.pbData, salida.cbData)
    finally:
        kernel32.LocalFree(salida.pbData)


def cifrar(datos, ruta):
    """bytes en claro -> contenido del archivo .dpapi (cabecera + blob)."""
    return CABECERA + _dpapi(True, bytes(datos), _entropia(ruta))


def descifrar(contenido, ruta):
    if not contenido.startswith(CABECERA):
        raise SecretoIlegible('no es un archivo de secretos de Claudia')
    try:
        return _dpapi(False, contenido[len(CABECERA):], _entropia(ruta))
    except OSError as e:
        raise SecretoIlegible(str(e))


# ----------------------------------------------------------------- lectura / escritura
def ruta_cifrada(ruta):
    return ruta + SUFIJO


def _leer_archivo(ruta):
    with open(ruta, 'rb') as f:
        return f.read()


def existe(ruta):
    return os.path.isfile(ruta + SUFIJO) or os.path.isfile(ruta)


def cifrado(ruta):
    return os.path.isfile(ruta + SUFIJO)


def mtime(ruta):
    """Fecha de cambio del secreto (el .dpapi si existe). OSError si no hay ninguno (como os.path.getmtime)."""
    if os.path.isfile(ruta + SUFIJO):
        return os.path.getmtime(ruta + SUFIJO)
    return os.path.getmtime(ruta)


def leer_bytes(ruta):
    """Contenido en claro del secreto, o None si no existe. SecretoIlegible si hay .dpapi que no se descifra (y no
    queda un claro con el que seguir)."""
    c = ruta + SUFIJO
    if os.path.isfile(c):
        try:
            return descifrar(_leer_archivo(c), ruta)
        except (SecretoIlegible, OSError) as e:
            if os.path.isfile(ruta):
                return _leer_archivo(ruta)
            raise SecretoIlegible('%s: %s' % (os.path.basename(ruta), e))
    if os.path.isfile(ruta):
        return _leer_archivo(ruta)
    return None


def leer_texto(ruta, encoding='utf-8'):
    b = leer_bytes(ruta)
    return None if b is None else b.decode(encoding)


def leer_json(ruta, encoding='utf-8'):
    t = leer_texto(ruta, encoding)
    return None if t is None else json.loads(t)


def activo():
    """True cuando el Claudia nuevo ya migró (desde ahí todo secreto real se escribe cifrado)."""
    return os.path.isfile(os.path.join(CARPETA, 'cifrado_activo.json'))


def es_real(ruta):
    r = os.path.normcase(os.path.abspath(ruta))
    if os.path.dirname(r) == os.path.normcase(CLAVES):
        return True
    return r in {os.path.normcase(os.path.join(BASE, n)) for n in REALES_RAIZ}


def _escribir_atomico(ruta, datos):
    d = os.path.dirname(ruta)
    if d:
        os.makedirs(d, exist_ok=True)
    # 26-11: + número del hilo (dos hilos de Claudia guardando el mismo token a la vez chocaban en el mismo .tmp)
    import threading
    tmp = '%s.%d.%d.tmp' % (ruta, os.getpid(), threading.get_ident())
    with open(tmp, 'wb') as f:
        f.write(datos)
        f.flush()
        try:
            os.fsync(f.fileno())
        except OSError:
            pass
    os.replace(tmp, ruta)


def _debe_cifrar(ruta):
    if os.path.isfile(ruta + SUFIJO):
        return True
    return activo() and es_real(ruta) and os.path.basename(ruta) not in _no_cifrar()


def escribir_bytes(ruta, datos, cifrar_ya=None):
    """Guarda el secreto. Cifrado si ya estaba cifrado o si la migración está activa (y es un secreto real);
    si no, en claro como antes. Al cifrar, comprueba que se descifra igual y quita el claro (con respaldo)."""
    datos = bytes(datos)
    if cifrar_ya is False or (cifrar_ya is None and not _debe_cifrar(ruta)):
        _escribir_atomico(ruta, datos)
        return 'claro'
    c = ruta + SUFIJO
    _escribir_atomico(c, cifrar(datos, ruta))
    if descifrar(_leer_archivo(c), ruta) != datos:
        raise OSError('el secreto cifrado no se pudo comprobar: %s' % os.path.basename(ruta))
    if os.path.isfile(ruta):
        _respaldar(ruta)
        borrar_seguro(ruta)
    return 'cifrado'


def escribir_texto(ruta, texto, encoding='utf-8', cifrar_ya=None):
    return escribir_bytes(ruta, texto.encode(encoding), cifrar_ya)


def escribir_json(ruta, obj, cifrar_ya=None, **kw):
    return escribir_texto(ruta, json.dumps(obj, **kw), cifrar_ya=cifrar_ya)


def borrar_seguro(ruta):
    """Borrado simple pero no recuperable a la ligera: sobrescribe con bytes al azar y borra."""
    try:
        n = os.path.getsize(ruta)
        with open(ruta, 'r+b') as f:
            f.write(os.urandom(max(n, 1)))
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
    except OSError:
        pass
    os.remove(ruta)


# ----------------------------------------------------------------- carpeta protegida y respaldo
def _proteger_carpeta(carpeta):
    """Permisos SOLO del usuario actual (sin herencia). Sin ventana."""
    try:
        subprocess.run(['icacls', carpeta, '/inheritance:r', '/grant:r', '%s:(OI)(CI)F' % getpass.getuser()],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20,
                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        return True
    except Exception:
        return False


def _carpeta():
    nueva = not os.path.isdir(CARPETA)
    os.makedirs(CARPETA, exist_ok=True)
    if nueva or not os.path.isfile(os.path.join(CARPETA, 'LEEME.txt')):
        _proteger_carpeta(CARPETA)
        try:
            with open(os.path.join(CARPETA, 'LEEME.txt'), 'w', encoding='utf-8') as f:
                f.write(LEEME)
        except OSError:
            pass
    return CARPETA


def carpeta_respaldo():
    return os.path.join(_carpeta(), 'respaldo_claro_' + time.strftime('%Y%m%d'))


def _relativa(ruta):
    r = os.path.abspath(ruta)
    try:
        rel = os.path.relpath(r, BASE)
    except ValueError:
        rel = os.path.basename(r)
    if rel.startswith('..'):
        rel = os.path.basename(r)
    return rel


def _respaldar(ruta):
    """Copia el claro al respaldo protegido (no repite si ya está igual). Devuelve la ruta del respaldo."""
    datos = _leer_archivo(ruta)
    dest = os.path.join(carpeta_respaldo(), _relativa(ruta))
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    if os.path.isfile(dest):
        if _leer_archivo(dest) == datos:
            return dest
        base, ext = os.path.splitext(dest)
        dest = '%s_%s%s' % (base, time.strftime('%H%M%S'), ext)
    shutil.copy2(ruta, dest)
    if _leer_archivo(dest) != datos:
        raise OSError('el respaldo no quedó igual: %s' % os.path.basename(ruta))
    return dest


def _no_cifrar():
    try:
        with open(os.path.join(CARPETA, 'no_cifrar.json'), encoding='utf-8') as f:
            d = json.load(f)
        return set(d) if isinstance(d, list) else set()
    except (OSError, ValueError):
        return set()


def _guardar_no_cifrar(nombres):
    _carpeta()
    with open(os.path.join(CARPETA, 'no_cifrar.json'), 'w', encoding='utf-8') as f:
        json.dump(sorted(nombres), f)


# ----------------------------------------------------------------- migración y deshacer
def rutas_reales():
    rutas = [os.path.join(BASE, n) for n in REALES_RAIZ]
    if os.path.isdir(CLAVES):
        nombres = set()
        for n in os.listdir(CLAVES):
            if n.endswith('.tmp') or n.endswith('.nuevo'):
                continue
            nombres.add(n[:-len(SUFIJO)] if n.endswith(SUFIJO) else n)
        rutas += [os.path.join(CLAVES, n) for n in sorted(nombres)]
    return rutas


def migrar_uno(ruta):
    """Cifra un secreto que está en claro. Devuelve 'cifrado' | 'ya_cifrado' | 'no_existe' | 'omitido'."""
    if not os.path.isfile(ruta):
        return 'ya_cifrado' if os.path.isfile(ruta + SUFIJO) else 'no_existe'
    if os.path.basename(ruta) in _no_cifrar():
        return 'omitido'
    datos = _leer_archivo(ruta)
    c = ruta + SUFIJO
    if os.path.isfile(c):
        try:
            actual = descifrar(_leer_archivo(c), ruta)
        except SecretoIlegible:
            actual = None
        # quedó un claro junto al cifrado (lo escribió un proceso viejo): gana el más nuevo
        if actual == datos or (actual is not None and os.path.getmtime(c) >= os.path.getmtime(ruta)):
            _respaldar(ruta)
            borrar_seguro(ruta)
            return 'ya_cifrado'
    _escribir_atomico(c, cifrar(datos, ruta))
    if descifrar(_leer_archivo(c), ruta) != datos:
        os.remove(c)
        raise OSError('no se pudo comprobar el cifrado de %s' % os.path.basename(ruta))
    _respaldar(ruta)
    borrar_seguro(ruta)
    return 'cifrado'


def migrar(rutas=None, log=None):
    """Cifra todos los secretos reales en claro. Nunca lanza: devuelve [(nombre, estado, tamaño)]. Deja la marca
    cifrado_activo.json. Un secreto que falla queda en claro (funciona igual) y se anota 'error: ...'."""
    res = []
    try:
        _carpeta()
    except OSError as e:
        return [('(carpeta ClaudeSecretos)', 'error: %s' % e, 0)]
    for r in (rutas or rutas_reales()):
        n = _relativa(r)
        try:
            tam = os.path.getsize(r) if os.path.isfile(r) else 0
            estado = migrar_uno(r)
        except Exception as e:      # noqa: BLE001
            estado, tam = 'error: %s' % type(e).__name__, 0
        if estado != 'no_existe':
            res.append((n, estado, tam))
    try:
        with open(os.path.join(CARPETA, 'cifrado_activo.json'), 'w', encoding='utf-8') as f:
            json.dump({'desde': time.strftime('%Y-%m-%d %H:%M:%S'), 'base': BASE}, f)
    except OSError:
        pass
    if log:
        hechos = [x for x in res if x[1] == 'cifrado']
        errores = [x for x in res if x[1].startswith('error')]
        log('Secretos: %d cifrados ahora, %d ya estaban cifrados%s' % (
            len(hechos), len([x for x in res if x[1] == 'ya_cifrado']),
            (', FALLARON: %s' % ', '.join('%s (%s)' % (x[0], x[1]) for x in errores)) if errores else ''))
    return res


def deshacer(nombres=None):
    """Vuelve a dejar en claro los secretos (todos o los nombrados, ej. 'token_google.json' o 'discord_bot.txt').
    Usa el cifrado si se puede descifrar (lo más nuevo) y si no el respaldo. Anota no_cifrar.json."""
    res = []
    quiero = set(nombres or [])
    rutas = rutas_reales()
    try:                                  # + lo que solo quedó en el respaldo (se perdió el .dpapi)
        for d in os.listdir(CARPETA):
            if d.startswith('respaldo_claro_'):
                for raiz, _, archivos in os.walk(os.path.join(CARPETA, d)):
                    for a in archivos:
                        rel = os.path.relpath(os.path.join(raiz, a), os.path.join(CARPETA, d))
                        r = os.path.join(BASE, rel)
                        # (las copias "_HHMMSS" son versiones extra del mismo secreto: no son otro archivo)
                        if r not in rutas and os.path.dirname(rel) in ('', 'claves') and \
                                not re.search(r'_\d{6}$', os.path.splitext(a)[0]):
                            rutas.append(r)
    except OSError:
        pass
    for r in rutas:
        n = os.path.basename(r)
        if quiero and n not in quiero and _relativa(r) not in quiero:
            continue
        c = r + SUFIJO
        datos = None
        if os.path.isfile(c):
            try:
                datos = descifrar(_leer_archivo(c), r)
            except SecretoIlegible:
                datos = None
        if datos is None:
            datos = _desde_respaldo(r)
        if datos is None:
            if os.path.isfile(r):
                res.append((n, 'ya_en_claro'))
            continue
        _escribir_atomico(r, datos)
        if _leer_archivo(r) == datos and os.path.isfile(c):
            os.remove(c)
        res.append((n, 'en_claro'))
    nc = _no_cifrar() | ({os.path.basename(x) for x in quiero} if quiero else
                         {os.path.basename(r) for r in rutas_reales()})
    _guardar_no_cifrar(nc)
    if not quiero:
        try:
            os.remove(os.path.join(CARPETA, 'cifrado_activo.json'))
        except OSError:
            pass
    return res


def _desde_respaldo(ruta):
    rel = _relativa(ruta)
    try:
        carpetas = sorted((d for d in os.listdir(CARPETA) if d.startswith('respaldo_claro_')), reverse=True)
    except OSError:
        return None
    tallo, ext = os.path.splitext(os.path.basename(rel))
    for d in carpetas:
        sub = os.path.join(CARPETA, d, os.path.dirname(rel))
        try:
            cand = [os.path.join(sub, a) for a in os.listdir(sub)
                    if a == tallo + ext or re.fullmatch(re.escape(tallo) + r'_\d{6}' + re.escape(ext), a)]
        except OSError:
            continue
        if cand:                              # la copia más nueva de ese día
            return _leer_archivo(max(cand, key=os.path.getmtime))
    return None


def volver_a_cifrar(nombres=None):
    """Quita los nombres de no_cifrar.json (todos si no se dan) y vuelve a migrar."""
    nc = _no_cifrar()
    _guardar_no_cifrar(nc - set(nombres) if nombres else set())
    return migrar()


def estado():
    """[(nombre, 'cifrado'|'claro'|'ilegible'|'falta', tamaño_en_claro)] SIN mostrar contenido."""
    out = []
    for r in rutas_reales():
        n = _relativa(r)
        if not existe(r):
            out.append((n, 'falta', 0))
            continue
        try:
            b = leer_bytes(r)
            out.append((n, 'cifrado' if cifrado(r) and not os.path.isfile(r) else
                        ('claro+cifrado' if cifrado(r) else 'claro'), len(b or b'')))
        except SecretoIlegible:
            out.append((n, 'ilegible', 0))
    return out


LEEME = """CARPETA PROTEGIDA DE LOS SECRETOS DE CLAUDIA / CLAUDE (no la borres)

Desde el 25-11 las llaves y tokens de Claudia (D:\\claude\\Claudia) se guardan cifrados con DPAPI de Windows
(archivos que terminan en .dpapi). Solo tu usuario de Windows en este PC puede leerlos.

Aquí quedan:
- respaldo_claro_AAAAMMDD\\ : copia EN CLARO de cada llave tal como estaba antes de cifrarla. Sirve para deshacer.
  Esta carpeta tiene permisos solo de tu usuario. No la compartas ni la subas a ningún lado.
- cifrado_activo.json : marca de que Claudia ya cifra sus llaves.
- no_cifrar.json : llaves que pediste dejar en claro.

CÓMO DESHACER (volver a las llaves en claro):
  En D:\\claude\\Claudia abre una consola y escribe:
     venv\\Scripts\\python.exe herramientas\\secretos_herramienta.py deshacer
  (o solo una: ... deshacer token_google.json). Luego reinicia Claudia.
  A mano: copia el archivo de respaldo_claro_AAAAMMDD a su lugar en D:\\claude\\Claudia y borra el .dpapi del mismo
  nombre; anota su nombre en no_cifrar.json (lista JSON) para que Claudia no lo vuelva a cifrar.

OJO: si reinstalas Windows de cero o cambias de usuario, los .dpapi ya no se pueden leer: usa este respaldo
(o vuelve a conectar Google/Discord). Cambiar la placa madre o el disco NO afecta.
"""
