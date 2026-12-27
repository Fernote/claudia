"""Limpieza automática de Claudia: borra lo temporal para que no se acumule espacio.

Se llama al iniciar Claudia (y se puede ejecutar sola: venv\\Scripts\\python limpieza.py).
- tmp\\ y rvc\\tmp\\: temporales (audio, capturas, .json de estado...) con más de 1 hora.
- trabajo\\: temporales con más de 1 día.
 Nunca .md, .py, .txt ni nada en carpetas "prueba..." o "informe..." ("limpieza_solo_temporales" en config.json).
 Los documentos van en informes\\ (fuera de tmp\\).
- canciones\\fuentes\\: los audios bajados de internet (ya no sirven una vez hecha la canción).
- canciones\\ (24-10-2026): las canciones de Claude/Claude y su voz separada se guardan "canciones_guardar_horas" (24)
 desde la última vez que se usaron; luego se borran. Si todo pasa de "canciones_max_gb" (2), las más viejas primero.
 Ver canciones_guardadas.py (Claudia también lo llama cada rato en el planificador).
- claudia.log y rvc\\servidor.log: si pasan de 2 MB se dejan solo las últimas líneas.
- claudia.log, claudia-errores.log y avatar3d\\avatar3d.log: si pasan de "log_max_kb" (512) quedan como .1 (rotación).
 26-11: claudia-errores.log y guardia.log rotan con rotar_al_arrancar(), que claudia.py llama antes de abrirlos.
- tmp\\ (26-10-2026): carpetas enteras sin cambios en "limpieza_tmp_dias" (7) días se borran (restos de pruebas,
 cachés de modelos bajados para un análisis...); nunca tmp\\permisos. Las pruebas que se quieran guardar van en pruebas\\.
- rvc\\hf\\xet\\logs: registros de descargas de modelos con más de 7 días. avatar\\avatar.log también rota.
- tmp\\prueba*\\ (12-11-2026): audios, imágenes, .log y .json con más de 3 días (esas carpetas se reusan a diario y
 la regla de 7 días nunca las alcanzaba). herramientas\\mangaocr\\modelo\\xet\\logs: más de 7 días.
- memoria\\diario.jsonl (diario de errores): solo los últimos 30 días y como mucho ~2 MB.
NUNCA tocar memoria\\voz_usuario_muestras\\ ni memoria\\voz_usuario.npz (29-10: tu voz para "solo mi voz";
voz_usuario.py ya deja como mucho 40 muestras).
NUNCA tocar memoria\\sensei\\ (registro de clases de Claude sensei, 30-10) ni notas\\sensei\\ (sus documentos):
aquí no se limpia ni memoria\\ ni notas\\, y así debe quedar.
NUNCA tocar proyectos\\ (04-11: los TDR y cartas Gantt que Claude junta para "encargos"; encargos_auto.py).
"""
import json
import os
import shutil
import time

BASE = os.path.dirname(os.path.abspath(__file__))
PROYECTOS = os.path.join(BASE, 'proyectos')      # 04-11: nunca se limpia (ver _borrar_viejos)
MAX_CANCIONES_MB = 300            # solo lo usa _limitar_canciones (ya no se llama; ver canciones_guardadas.py)
HORA, DIA = 3600, 86400
RESUMEN_CANCIONES = ''            # línea para claudia.log tras limpiar(): cuánto ocupan las canciones guardadas


# "limpieza_solo_temporales": true (predeterminado) -> en tmp\, rvc\tmp\ y trabajo\ solo se borran temporales de
# verdad (audio, capturas, estados .json viejos, restos de descargas); nunca documentos ni scripts (.md, .py,
# .txt...) ni nada dentro de carpetas que empiecen con "prueba" o "informe". false = todo lo viejo, como antes.
TEMPORALES = ('.wav', '.mp3', '.ogg', '.m4a', '.webm', '.opus', '.flac', '.png', '.jpg', '.jpeg', '.bmp', '.json',
              '.tmp', '.part', '.log', '.ytdl', '.mp4', '.zip')
PROTEGIDAS = ('prueba', 'informe')


def _solo_temporales():
    try:
        with open(os.path.join(BASE, 'config.json'), encoding='utf-8') as f:
            return bool(json.load(f).get('limpieza_solo_temporales', True))
    except Exception:
        return True


def _protegido(carpeta, raiz, nombre):
    """True si el archivo no es un temporal de verdad o está en una carpeta de pruebas/informes."""
    partes = os.path.relpath(raiz, carpeta).replace('\\', '/').split('/')
    if any(p.lower().startswith(PROTEGIDAS) for p in partes if p not in ('.', '')):
        return True
    return not nombre.lower().endswith(TEMPORALES)


def _borrar_viejos(carpeta, antiguedad, recursivo=True, filtrar=False):
    """Borra archivos (y carpetas vacías) con más de `antiguedad` segundos. Devuelve bytes liberados.
 filtrar=True: solo temporales de verdad (ver TEMPORALES / PROTEGIDAS)."""
    if not os.path.isdir(carpeta):
        return 0
    if os.path.normcase(os.path.abspath(carpeta)).startswith(os.path.normcase(PROYECTOS)):
        return 0            # 04-11: proyectos\ (TDR y cartas Gantt del usuario) NUNCA se limpia
    ahora, liberado = time.time(), 0
    # 26-11: os.walk sigue los junctions de Windows (followlinks no los frena): se recorre de arriba hacia abajo
    # sacando de `dirs` toda carpeta que sea enlace (symlink o junction), y luego se procesa al revés (lo más hondo
    # primero) para poder quitar las carpetas que quedan vacías. Nunca se borra nada a través de un enlace.
    recorrido = []
    for raiz, dirs, archivos in os.walk(carpeta, topdown=True):
        dirs[:] = [x for x in dirs if not _es_enlace(os.path.join(raiz, x))]
        recorrido.append((raiz, archivos))
        if not recursivo:
            break
    for raiz, archivos in reversed(recorrido):
        if os.path.normcase(raiz) == os.path.normcase(os.path.join(BASE, 'tmp', 'permisos')):
            continue        # permisos del guardia: los limpia guardia.py solo; no se tocan mientras se usan
        for a in archivos:
            ruta = os.path.join(raiz, a)
            if filtrar and _protegido(carpeta, raiz, a):
                continue
            try:
                if ahora - os.path.getmtime(ruta) > antiguedad:
                    liberado += os.path.getsize(ruta)
                    os.remove(ruta)
            except OSError:
                pass
        if raiz != carpeta and not (filtrar and _protegido(carpeta, raiz, 'x.tmp')):
            try:
                # solo carpetas vacías y viejas: una recién creada puede estar en uso por otro proceso
                if not os.listdir(raiz) and ahora - os.path.getmtime(raiz) > max(antiguedad, HORA):
                    os.rmdir(raiz)
            except OSError:
                pass
    return liberado


def _es_enlace(ruta):
    """True si la carpeta es symlink o junction (26-11: os.path.isjunction existe desde Python 3.12)."""
    try:
        return os.path.islink(ruta) or bool(getattr(os.path, 'isjunction', lambda _x: False)(ruta))
    except OSError:
        return True


def _dias_carpetas_tmp():
    """config.json -> "limpieza_tmp_dias" (7; 0 = no borrar carpetas enteras de tmp\\)."""
    try:
        with open(os.path.join(BASE, 'config.json'), encoding='utf-8') as f:
            return float(json.load(f).get('limpieza_tmp_dias', 7))
    except Exception:
        return 7


def _borrar_carpetas_viejas(carpeta, dias, respetar=('permisos',)):
    """26-10-2026: borra ENTERAS las subcarpetas de tmp\\ donde nada cambió en `dias` días (restos de pruebas y
 trabajos ya hechos: cachés de modelos, librerías instaladas para un análisis, carpetas "prueba_..."). La regla
 de cada hora las respeta para siempre, por eso crecían sin fin. Nunca tmp\\permisos. Devuelve bytes liberados."""
    if dias <= 0 or not os.path.isdir(carpeta):
        return 0
    limite, liberado = time.time() - dias * DIA, 0
    for nombre in os.listdir(carpeta):
        ruta = os.path.join(carpeta, nombre)
        if nombre.lower() in respetar or not os.path.isdir(ruta) or os.path.islink(ruta):
            continue
        try:
            reciente, tam = os.path.getmtime(ruta), 0
            for raiz, dirs, archivos in os.walk(ruta):
                reciente = max(reciente, os.path.getmtime(raiz))
                for a in archivos:
                    st = os.stat(os.path.join(raiz, a))
                    reciente, tam = max(reciente, st.st_mtime), tam + st.st_size
            if reciente < limite:
                shutil.rmtree(ruta, ignore_errors=True)
                if not os.path.exists(ruta):
                    liberado += tam
        except OSError:
            pass
    return liberado


def _borrar_restos_pruebas(carpeta, dias=3):
    """12-11-2026: dentro de las subcarpetas "prueba..." de tmp\\ borra los archivos temporales de verdad
 (TEMPORALES: audio, imágenes, .log, .json...) con más de `dias` días. Esas carpetas se vuelven a usar casi a
 diario, así que la regla de carpetas enteras (7 días sin cambios) nunca las alcanzaba y crecían con audios
 viejos (ej. tmp\\prueba_rvc_personajes, 25 MB). Nunca .py/.txt/.md. Devuelve bytes liberados."""
    if not os.path.isdir(carpeta):
        return 0
    limite, liberado = time.time() - dias * DIA, 0
    for nombre in os.listdir(carpeta):
        ruta = os.path.join(carpeta, nombre)
        if not nombre.lower().startswith('prueba') or not os.path.isdir(ruta) or os.path.islink(ruta) \
                or getattr(os.path, 'isjunction', lambda _r: False)(ruta):   # 13-11: un enlace nunca se recorre
            continue
        for raiz, dirs, archivos in os.walk(ruta):
            for a in archivos:
                if not a.lower().endswith(TEMPORALES):
                    continue
                r = os.path.join(raiz, a)
                try:
                    if os.path.getmtime(r) < limite:
                        tam = os.path.getsize(r)
                        os.remove(r)
                        liberado += tam
                except OSError:
                    pass
    return liberado


def _max_log_kb():
    """config.json -> "log_max_kb" (512 por defecto; 0 = solo el recorte antiguo a 2 MB)."""
    try:
        with open(os.path.join(BASE, 'config.json'), encoding='utf-8') as f:
            return int(json.load(f).get('log_max_kb', 512))
    except Exception:
        return 512


def _rotar_log(ruta, max_kb):
    """Si el registro pasa de max_kb, queda como <nombre>.1 (reemplaza al anterior) y se empieza uno nuevo."""
    try:
        if max_kb > 0 and os.path.getsize(ruta) > max_kb * 1024:
            os.replace(ruta, ruta + '.1')
    except OSError:
        pass


REGISTROS_AL_ARRANCAR = ('claudia-errores.log', 'guardia.log')


def rotar_al_arrancar(base=None, max_kb=None):
    """26-11 (Rotar registros): claudia.py lo llama ANTES de abrir claudia-errores.log como stderr y para faulthandler.
 limpiar() corre mucho después, con ese archivo ya abierto por Claudia, y en Windows os.replace fallaba callado:
 claudia-errores.log nunca rotaba (696 KB con errores de octubre). guardia.log también se revisa aquí (ya rota solo
 en guardia.registrar; esto es por si ningún claude -p lo usa en días). Devuelve los nombres que rotaron."""
    base = base or BASE
    if max_kb is None:
        max_kb = _max_log_kb()
    rotados = []
    for nombre in REGISTROS_AL_ARRANCAR:
        ruta = os.path.join(base, nombre)
        if os.path.exists(ruta):
            antes = os.path.getsize(ruta)
            _rotar_log(ruta, max_kb)
            if not os.path.exists(ruta) and antes:
                rotados.append(nombre)
    return rotados


def _recortar_log(ruta, max_bytes=2 * 1024 * 1024, dejar=2000):
    try:
        if os.path.getsize(ruta) > max_bytes:
            with open(ruta, encoding='utf-8', errors='replace') as f:
                lineas = f.readlines()[-dejar:]
            with open(ruta, 'w', encoding='utf-8') as f:
                f.writelines(lineas)
    except OSError:
        pass


def _limitar_canciones():
    carpeta = os.path.join(BASE, 'canciones')
    if not os.path.isdir(carpeta):
        return 0
    canciones = [os.path.join(carpeta, a) for a in os.listdir(carpeta)
                 if a.lower().endswith(('.mp3', '.wav', '.ogg', '.m4a'))]
    canciones.sort(key=os.path.getmtime, reverse=True)        # las más recientes primero
    total, liberado, borradas = 0, 0, set()
    for ruta in canciones:
        tam = os.path.getsize(ruta)
        if total + tam > MAX_CANCIONES_MB * 1024 * 1024:
            try:
                os.remove(ruta)
                liberado += tam
                borradas.add(os.path.normcase(os.path.abspath(ruta)))
            except OSError:
                pass
        else:
            total += tam
    # que la caché no apunte a canciones borradas
    cache = os.path.join(carpeta, 'cache.json')
    if borradas and os.path.exists(cache):
        try:
            with open(cache, encoding='utf-8') as f:
                datos = json.load(f)

            def vive(v):
                texto = json.dumps(v, ensure_ascii=False)
                return not any(os.path.basename(b).lower() in texto.lower() for b in borradas)
            if isinstance(datos, dict):
                datos = {k: v for k, v in datos.items() if vive(v)}
            with open(cache, 'w', encoding='utf-8') as f:
                json.dump(datos, f, ensure_ascii=False, indent=1)
        except Exception:
            pass
    return liberado


def limpiar():
    liberado = 0
    solo = _solo_temporales()
    liberado += _borrar_viejos(os.path.join(BASE, 'tmp'), HORA, filtrar=solo)
    liberado += _borrar_carpetas_viejas(os.path.join(BASE, 'tmp'), _dias_carpetas_tmp())
    liberado += _borrar_restos_pruebas(os.path.join(BASE, 'tmp'))      # 12-11: audios/registros viejos de pruebas
    liberado += _borrar_viejos(os.path.join(BASE, 'rvc', 'hf', 'xet', 'logs'), 7 * DIA)   # registros de descargas
    liberado += _borrar_viejos(os.path.join(BASE, 'herramientas', 'mangaocr', 'modelo', 'xet', 'logs'), 7 * DIA)
    liberado += _borrar_viejos(os.path.join(BASE, 'rvc', 'tmp'), HORA, filtrar=solo)
    liberado += _borrar_viejos(os.path.join(BASE, 'trabajo'), DIA, filtrar=solo)
    liberado += _borrar_viejos(os.path.join(BASE, 'canciones', 'fuentes'), HORA)
    # canciones temporales que quedaron porque Claudia se cerró o cayó a mitad de canción (todas, sin esperar)
    liberado += _borrar_viejos(os.path.join(BASE, 'canciones', 'tmp'), -60)   # -60: también las recién hechas
    liberado += _borrar_viejos(os.path.join(BASE, 'pipcache'), 0)
    global RESUMEN_CANCIONES
    # 26-12: la copia publica no trae canciones_guardadas.py: si no esta, se salta sin error (antes se llamaba a
    # None y quedaba "Canciones guardadas: 'NoneType' object has no attribute 'limpiar'" en cada limpieza).
    try:
        import canciones_guardadas
    except Exception:
        canciones_guardadas = None
    if canciones_guardadas is not None:
        try:
            r = canciones_guardadas.limpiar()
            liberado += r['liberado']
            RESUMEN_CANCIONES = canciones_guardadas.resumen_texto(r)
        except Exception as e:
            RESUMEN_CANCIONES = 'Canciones guardadas: no pude revisarlas (%s)' % e
    zip_modelo = os.path.join(BASE, 'rvc', 'modelos', 'claude', 'infamous_claude_v2.zip')
    if os.path.exists(zip_modelo) and os.path.isdir(zip_modelo[:-4]):   # ya descomprimido
        liberado += os.path.getsize(zip_modelo)
        os.remove(zip_modelo)
    for log in (os.path.join(BASE, 'claudia.log'), os.path.join(BASE, 'rvc', 'servidor.log')):
        _recortar_log(log)
    max_kb = _max_log_kb()
    for log in (os.path.join(BASE, 'claudia.log'), os.path.join(BASE, 'claudia-errores.log'),
                os.path.join(BASE, 'guardia.log'),
                os.path.join(BASE, 'avatar3d', 'avatar3d.log'), os.path.join(BASE, 'avatar', 'avatar.log')):
        _rotar_log(log, max_kb)
    try:
        import recuerdos
        liberado += recuerdos.recortar_diario()
    except Exception:
        pass
    return liberado


if __name__ == '__main__':
    print('Liberados %.1f MB' % (limpiar() / 1024 / 1024))
    print(RESUMEN_CANCIONES)
