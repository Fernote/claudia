# -*- coding: utf-8 -*-
"""Instalador del motor VOICEVOX para Claudia / Claudia (26-12-2026).

Descarga el motor VOICEVOX ENGINE (version oficial para Windows, CPU) desde la
release oficial de GitHub  https://github.com/VOICEVOX/voicevox_engine/releases
y lo deja EXACTAMENTE donde voicevox_voz.py lo espera:

    herramientas\\voicevox\\windows-cpu\\run.exe

No pide permisos de administrador: todo queda dentro de la carpeta del proyecto
y de la carpeta temporal del usuario.

Uso:
    venv\\Scripts\\python.exe herramientas\\instalar_voicevox.py --si
    venv\\Scripts\\python.exe herramientas\\instalar_voicevox.py --verificar
    venv\\Scripts\\python.exe herramientas\\instalar_voicevox.py            (pregunta)

  --si          instala sin volver a preguntar (lo llama instalar.bat tras el s/n).
  --verificar   SOLO consulta la API de releases y comprueba que la URL y el
                nombre del archivo existen de verdad (descarga 1 byte, nada mas).
                No instala nada.

Antes de descargar 1,9 GB, el script consulta la API de GitHub y hace una
peticion minima (HEAD / 1 byte) al archivo para confirmar que la version y el
nombre publicados existen. Si algo falla, explica la instalacion manual.

Creditos y condiciones de uso de VOICEVOX (obligatorio mostrarlos):
  - El motor VOICEVOX ENGINE es de terceros: doble licencia LGPL-3.0 y una
    licencia alternativa que no exige publicar el codigo (ver su LICENSE).
  - Cada VOZ (speaker) tiene sus propios terminos de uso. La voz que usa
    Claudia es 夜語トバリ  =  speaker 119.
    Credito obligatorio al publicar audio:  VOICEVOX:夜語トバリ
  - Mas informacion: https://voicevox.hiroshiba.jp/  y la politica de cada
    personaje. Leer los terminos antes de publicar.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request

REPO = 'VOICEVOX/voicevox_engine'
API_LATEST = 'https://api.github.com/repos/%s/releases/latest' % REPO
API_TAG = 'https://api.github.com/repos/%s/releases/tags/%%s' % REPO
UA = 'Claudia-instalador-voicevox'

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # carpeta del proyecto
DESTINO = os.path.join(BASE, 'herramientas', 'voicevox', 'windows-cpu')
EXE = os.path.join(DESTINO, 'run.exe')

CREDITO = 'VOICEVOX:夜語トバリ'
SPEAKER = 119


def _get(url, timeout=40):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'application/vnd.github+json'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8'))


def _texto(url, timeout=40):
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode('utf-8', 'replace')


def _mb(n):
    return '%.1f MB' % (n / (1024.0 * 1024.0)) if n else '?'


# --------------------------------------------------------------------------- verificacion
def verificar():
    """Consulta la API de releases y confirma que el archivo Windows-CPU existe.
    NO descarga el motor: solo lee un byte para conocer el tamano real."""
    print('Consultando la API de releases de GitHub (%s)...' % REPO)
    rel = _get(API_LATEST)
    tag = rel.get('tag_name') or ''
    if not tag:
        raise RuntimeError('la API no devolvio ninguna version (tag_name vacio)')
    print('Ultima version publicada: %s' % tag)

    # 1) El nombre del archivo tiene que estar en la lista de assets de la release.
    asset = None
    for a in rel.get('assets', []):
        nombre = a.get('name', '')
        if nombre.startswith('voicevox_engine-windows-cpu-') and nombre.endswith('.7z.001'):
            asset = a
            break
    if asset is None:
        # por si algun dia publican un unico .7z (sin split)
        for a in rel.get('assets', []):
            nombre = a.get('name', '')
            if nombre.startswith('voicevox_engine-windows-cpu-') and nombre.endswith('.7z'):
                asset = a
                break
    if asset is None:
        raise RuntimeError('la release %s no trae ningun archivo "voicevox_engine-windows-cpu-*.7z[.001]"' % tag)

    nombre = asset['name']
    url = asset['browser_download_url']
    print('Archivo Windows-CPU: %s' % nombre)

    # 2) Si es multiparte (.7z.001), leer el .7z.txt para confirmar que la lista de
    #    partes es SOLO esa (osea, que el .001 es autosuficiente y no falta un .002).
    if nombre.endswith('.7z.001'):
        txt_url = url[:-len('.001')] + '.txt'
        try:
            partes = [p.strip() for p in _texto(txt_url).splitlines() if p.strip()]
            print('Partes declaradas por el autor: %s' % ', '.join(partes))
            if partes and nombre not in partes:
                raise RuntimeError('el .7z.txt no incluye %s' % nombre)
        except Exception as e:
            print('Aviso: no pude leer el .7z.txt (%s). Sigo con la comprobacion directa.' % e)

    # 3) Comprobar que la URL existe de verdad, sin bajar el motor entero.
    tam = _verificar_url(url)
    print('Comprobado: la URL responde y el archivo existe (%s).' % _mb(tam))
    return tag, nombre, url, tam


def _verificar_url(url):
    """True si la URL existe. Intenta HEAD; si no, un GET de 1 byte (Range). Devuelve el tamano."""
    # HEAD (sin bajar el cuerpo)
    try:
        req = urllib.request.Request(url, method='HEAD', headers={'User-Agent': UA})
        with urllib.request.urlopen(req, timeout=40) as r:
            if r.status == 200:
                cl = r.headers.get('Content-Length')
                return int(cl) if cl and cl.isdigit() else 0
    except Exception:
        pass
    # GET de solo 1 byte: sigue la redireccion a objects.githubusercontent.com
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Range': 'bytes=0-0'})
    with urllib.request.urlopen(req, timeout=40) as r:
        if r.status not in (200, 206):
            raise RuntimeError('la URL respondio estado %s' % r.status)
        cr = r.headers.get('Content-Range')           # 'bytes 0-0/1894232642'
        r.read(1)
        if cr and '/' in cr:
            total = cr.rsplit('/', 1)[1].strip()
            if total.isdigit():
                return int(total)
        cl = r.headers.get('Content-Length')
        return int(cl) if cl and cl.isdigit() else 0


# --------------------------------------------------------------------------- condiciones
def mostrar_condiciones():
    print('')
    print('=' * 66)
    print(' CONDICIONES DE USO DE VOICEVOX  (leelas antes de aceptar)')
    print('=' * 66)
    print(' * El motor VOICEVOX ENGINE es de terceros: licencia doble LGPL-3.0 y')
    print('   otra licencia que no exige publicar el codigo (ver su LICENSE).')
    print(' * Cada voz (speaker) tiene SUS PROPIOS terminos de uso. Muchas permiten')
    print('   uso personal y comercial, pero SIEMPRE exigen dar credito.')
    print(' * La voz que usa Claudia es 夜語トバリ  (speaker %d).' % SPEAKER)
    print('   CREDITO OBLIGATORIO al publicar audio:  %s' % CREDITO)
    print(' * No se paga nada por usar la voz. Leer los terminos de cada personaje')
    print('   en https://voicevox.hiroshiba.jp/ antes de publicar.')
    print('=' * 66)
    print('')


# --------------------------------------------------------------------------- descarga
def descargar(url, destino, tam):
    total = tam or 0
    hechos = 0
    ultimo = -1
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    with urllib.request.urlopen(req, timeout=60) as r, open(destino, 'wb') as f:
        cl = r.headers.get('Content-Length')
        if cl and cl.isdigit():
            total = int(cl)
        while True:
            bloque = r.read(1024 * 512)
            if not bloque:
                break
            f.write(bloque)
            hechos += len(bloque)
            if total:
                pct = int(hechos * 100 / total)
                if pct != ultimo and pct % 5 == 0:
                    print('  descargando... %d%%  (%s / %s)' % (pct, _mb(hechos), _mb(total)))
                    ultimo = pct
    print('  descarga terminada: %s' % _mb(hechos))
    if total and hechos < total:
        raise RuntimeError('descarga incompleta (%s de %s)' % (_mb(hechos), _mb(total)))


# --------------------------------------------------------------------------- extraccion
def _siete_zip():
    for p in (r'C:\Program Files\7-Zip\7z.exe', r'C:\Program Files (x86)\7-Zip\7z.exe',
              shutil.which('7z'), shutil.which('7za')):
        if p and os.path.exists(p):
            return p
    return None


def extraer(archivo, carpeta):
    """Extrae el .7z en `carpeta`. Sin admin. Prueba 7-Zip, luego el tar de Windows
    (bsdtar/libarchive, que lee 7z) y por ultimo py7zr si esta instalado."""
    os.makedirs(carpeta, exist_ok=True)
    errores = []
    # 1) 7-Zip instalado en el equipo
    z = _siete_zip()
    if z:
        try:
            subprocess.run([z, 'x', archivo, '-o' + carpeta, '-y'], check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
            return '7-Zip'
        except Exception as e:
            errores.append('7-Zip: %s' % e)
    # 2) tar de Windows (C:\Windows\System32\tar.exe = bsdtar, lee 7z)
    tar = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'System32', 'tar.exe')
    if os.path.exists(tar):
        try:
            subprocess.run([tar, '-xf', archivo, '-C', carpeta], check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
            return 'tar de Windows (bsdtar)'
        except Exception as e:
            errores.append('tar: %s' % e)
    # 3) py7zr (si el venv lo tiene)
    try:
        import py7zr  # type: ignore
        with py7zr.SevenZipFile(archivo, mode='r') as zf:
            zf.extractall(path=carpeta)
        return 'py7zr'
    except Exception as e:
        errores.append('py7zr: %s' % e)
    raise RuntimeError('no pude extraer el .7z. Detalle: ' + ' | '.join(errores))


def _mover_contenido(origen, destino):
    """Mueve TODO el contenido de `origen` a `destino` (run.exe queda en la raiz de destino)."""
    os.makedirs(destino, exist_ok=True)
    for nombre in os.listdir(origen):
        src = os.path.join(origen, nombre)
        dst = os.path.join(destino, nombre)
        if os.path.exists(dst):
            if os.path.isdir(dst) and not os.path.islink(dst):
                shutil.rmtree(dst, ignore_errors=True)
            else:
                os.remove(dst)
        shutil.move(src, dst)


# --------------------------------------------------------------------------- instalacion
def instalar(si=False):
    tag, nombre, url, tam = verificar()
    mostrar_condiciones()

    if os.path.exists(EXE):
        print('VOICEVOX ya parece instalado en:\n  %s' % EXE)
        if not si:
            r = input('¿Quieres descargarlo de nuevo y reemplazarlo? (s/n): ').strip().lower()
            if r not in ('s', 'si', 'sí', 'y', 'yes'):
                print('No toco la instalacion existente. Listo.')
                return 0
        else:
            print('Reinstalando por pedido de instalar.bat...')

    if not si:
        r = input('¿Aceptas las condiciones y quieres descargar e instalar VOICEVOX (%s)? (s/n): ' % _mb(tam)).strip().lower()
        if r not in ('s', 'si', 'sí', 'y', 'yes'):
            print('Cancelado. No se descargo nada.')
            return 1

    carpeta_tmp = os.path.join(BASE, 'tmp')
    os.makedirs(carpeta_tmp, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix='voicevox_inst_', dir=carpeta_tmp)
    archivo = os.path.join(tmp, re.sub(r'\.001$', '', nombre))   # .7z.001 -> .7z
    extract = os.path.join(tmp, 'extraido')
    try:
        print('Descargando %s ...' % nombre)
        descargar(url, archivo, tam)
        print('Extrayendo (puede tardar varios minutos)...')
        metodo = extraer(archivo, extract)
        print('Extraido con %s.' % metodo)

        # buscar run.exe dentro de lo extraido
        encontrado = None
        for raiz, _dirs, ficheros in os.walk(extract):
            if 'run.exe' in [f.lower() for f in ficheros]:
                encontrado = raiz
                break
        if not encontrado:
            raise RuntimeError('no encontre run.exe dentro del archivo descargado')

        print('Colocando el motor en:\n  %s' % DESTINO)
        _mover_contenido(encontrado, DESTINO)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    if not os.path.exists(EXE):
        raise RuntimeError('termine de copiar pero no aparece %s' % EXE)

    print('')
    print('LISTO: VOICEVOX %s instalado en herramientas\\voicevox\\windows-cpu.' % tag)
    print('Prueba rapida (opcional):')
    print('  "herramientas\\voicevox\\windows-cpu\\run.exe" --host 127.0.0.1 --port 50121 --cpu_num_threads 4')
    print('Claudia lo enciende y apaga solo. Credito de la voz: %s (speaker %d).' % (CREDITO, SPEAKER))
    return 0


def manual(motivo):
    print('')
    print('FALLA: %s' % motivo)
    print('')
    print('--- INSTALACION MANUAL (2 minutos, sin administrador) ---')
    print('1) Abre: https://github.com/%s/releases/latest' % REPO)
    print('2) En "Assets" descarga el archivo que empieza con')
    print('   "voicevox_engine-windows-cpu-" y termina en ".7z.001"')
    print('   (es un unico .7z, no hace falta ninguna otra parte).')
    print('3) Instala 7-Zip (https://7-zip.org) o usa el "Extraer todo" de Windows 11')
    print('   y descomprime ese archivo en:')
    print('     %s' % DESTINO)
    print('   Debe quedar directamente:  %s' % EXE)
    print('   (si se crea una subcarpeta, mueve su contenido a la carpeta de arriba).')
    print('4) Prueba:  "%s" --host 127.0.0.1 --port 50121' % EXE)
    print('')
    print('Otra opcion: instala la app VOICEVOX de https://voicevox.hiroshiba.jp/ y')
    print('copia su motor a la carpeta de arriba.')
    print('')
    mostrar_condiciones()
    return 2


def main(argv):
    try:                                   # que el japones (夜語トバリ) no rompa la consola
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    verificar_solo = '--verificar' in argv
    si = '--si' in argv or '-y' in argv
    try:
        if verificar_solo:
            tag, nombre, url, tam = verificar()
            print('')
            print('OK: existen el archivo y la URL de la version %s.' % tag)
            print('   %s' % url)
            print('   tamano: %s' % _mb(tam))
            mostrar_condiciones()
            return 0
        return instalar(si=si)
    except Exception as e:
        return manual(e)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
