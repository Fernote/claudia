"""Pasar archivos entre el celular y el PC (09-12, app 1.38, servidor VERSION 25).

- Celular -> PC: lo que llega se guarda en ~\\Downloads\\Del celular\\ (nunca se pisa: "foto (2).jpg").
- PC -> celular: la app lista y baja SOLO lo que hay en ~\\Downloads\\Para el celular\\ (sin subcarpetas).

Reglas: nombres saneados (sin rutas, sin "..", sin caracteres raros ni nombres reservados de Windows), tope de tamaño
(`celular_archivos_max_mb`), nada fuera de esas 2 carpetas y NUNCA se abre ni se ejecuta lo recibido (además se marca
con la "marca de internet" de Windows, Zone.Identifier, para que Windows avise si alguien lo abre). Sin subprocess.
Las rutas HTTP, la firma y la huella fuera de casa están en celular_servidor.py (h_archivos*)."""
import os
import re
import time

CARPETA_RECIBIDOS = os.path.join(os.path.expanduser('~'), 'Downloads', 'Del celular')
CARPETA_ENVIAR = os.path.join(os.path.expanduser('~'), 'Downloads', 'Para el celular')
MAX_MB_DEFECTO = 200
NOMBRE_MAX = 150
LISTA_MAX = 300
_RESERVADOS = {'CON', 'PRN', 'AUX', 'NUL'} | {'COM%d' % i for i in range(10)} | {'LPT%d' % i for i in range(10)}
_RAROS = re.compile(r'[\x00-\x1f\x7f<>:"/\\|?*]')
FOTOS = ('.jpg', '.jpeg', '.png', '.webp', '.heic', '.heif', '.gif', '.bmp')
VIDEOS = ('.mp4', '.mov', '.mkv', '.3gp', '.webm', '.avi')


def sanear(nombre):
    """Nombre seguro de archivo, o '' si no queda nada usable. Quita carpetas (/ o \\), '..', caracteres no válidos en
 Windows, puntos/espacios de los extremos y evita CON, NUL, COM1... Recorta a NOMBRE_MAX respetando la extensión."""
    n = str(nombre or '').replace('\\', '/').split('/')[-1]
    n = _RAROS.sub('_', n).strip().strip('.').strip()
    if not n or set(n) <= {'.', '_', ' '}:
        return ''
    base, ext = os.path.splitext(n)
    if len(ext) > 16:
        base, ext = n, ''
    if base.split('.')[0].upper().strip() in _RESERVADOS:
        base = '_' + base
    if len(base) + len(ext) > NOMBRE_MAX:
        base = base[:NOMBRE_MAX - len(ext)].rstrip(' .') or 'archivo'
    return base + ext


def tipo_de(nombre):
    e = os.path.splitext(str(nombre or ''))[1].lower()
    return 'foto' if e in FOTOS else 'video' if e in VIDEOS else 'archivo'


def aviso_de(nombres):
    """Texto corto para el PC: 'Llegó una foto del celular', 'Llegaron 3 archivos del celular'..."""
    nombres = list(nombres or [])
    if not nombres:
        return ''
    if len(nombres) == 1:
        t = tipo_de(nombres[0])
        return 'Llegó %s del celular' % {'foto': 'una foto', 'video': 'un video'}.get(t, 'un archivo')
    tipos = {tipo_de(n) for n in nombres}
    cosa = 'fotos' if tipos == {'foto'} else 'videos' if tipos == {'video'} else 'archivos'
    return 'Llegaron %d %s del celular' % (len(nombres), cosa)


def _dentro(carpeta, ruta):
    try:
        c = os.path.realpath(carpeta)
        r = os.path.realpath(ruta)
        return os.path.dirname(r) == c
    except (OSError, ValueError):
        return False


def _marcar_internet(ruta):
    """Zone.Identifier (ZoneId=3): Windows avisa antes de abrir lo que vino de afuera. Si falla, no importa."""
    try:
        with open(ruta + ':Zone.Identifier', 'w', encoding='ascii') as f:
            f.write('[ZoneTransfer]\r\nZoneId=3\r\nReferrerUrl=claude-celular\r\n')
    except OSError:
        pass


class Archivos:
    def __init__(self, recibidos=None, enviar=None, max_mb=MAX_MB_DEFECTO):
        self.recibidos = recibidos or CARPETA_RECIBIDOS
        self.enviar = enviar or CARPETA_ENVIAR
        self.max_mb = max_mb

    def max_bytes(self):
        try:
            mb = float(self.max_mb() if callable(self.max_mb) else self.max_mb)
        except (TypeError, ValueError):
            mb = MAX_MB_DEFECTO
        return int(max(1.0, min(mb, 2048.0)) * 1024 * 1024)

    def crear_carpetas(self):
        for c in (self.recibidos, self.enviar):
            try:
                os.makedirs(c, exist_ok=True)
            except OSError:
                pass

    # ---------------------------------------------------------------- celular -> PC
    def guardar(self, nombre, datos):
        """Guarda los bytes en la carpeta de recibidos sin pisar nada. -> (codigo, dict)."""
        limpio = sanear(nombre)
        if not limpio:
            return 400, {'error': 'Ese nombre de archivo no sirve.'}
        if not isinstance(datos, (bytes, bytearray)) or not datos:
            return 400, {'error': 'El archivo llegó vacío.'}
        if len(datos) > self.max_bytes():
            return 413, {'error': 'El archivo pasa del tope de %d MB.' % (self.max_bytes() // (1024 * 1024))}
        os.makedirs(self.recibidos, exist_ok=True)
        base, ext = os.path.splitext(limpio)
        for i in range(1, 1000):
            final = limpio if i == 1 else '%s (%d)%s' % (base, i, ext)
            ruta = os.path.join(self.recibidos, final)
            if not _dentro(self.recibidos, ruta):
                return 400, {'error': 'Ese nombre de archivo no sirve.'}
            try:
                with open(ruta, 'xb') as f:          # 'x': nunca pisa un archivo que ya existe
                    try:
                        f.write(datos)
                    except BaseException:
                        f.close()
                        os.remove(ruta)
                        raise
            except FileExistsError:
                continue
            _marcar_internet(ruta)
            return 200, {'ok': True, 'nombre': final, 'tam': len(datos), 'tipo': tipo_de(final)}
        return 409, {'error': 'Hay demasiados archivos con ese nombre.'}

    # ---------------------------------------------------------------- PC -> celular
    def lista(self):
        """Archivos sueltos de la carpeta 'Para el celular' (sin subcarpetas, ocultos ni accesos), el más nuevo primero."""
        try:
            os.makedirs(self.enviar, exist_ok=True)
            entradas = list(os.scandir(self.enviar))
        except OSError:
            return []
        out = []
        for e in entradas:
            try:
                if e.is_symlink() or not e.is_file(follow_symlinks=False) or e.name.startswith('.') \
                        or e.name.lower() in ('desktop.ini', 'thumbs.db') or sanear(e.name) != e.name:
                    continue
                st = e.stat(follow_symlinks=False)
                out.append({'nombre': e.name, 'tam': st.st_size, 't': int(st.st_mtime), 'tipo': tipo_de(e.name)})
            except OSError:
                continue
        out.sort(key=lambda x: -x['t'])
        return out[:LISTA_MAX]

    def ruta_para_bajar(self, nombre):
        """Ruta del archivo pedido si está DENTRO de 'Para el celular'; si no, (codigo, error)."""
        n = str(nombre or '')
        if not n or sanear(n) != n:
            return None, (400, 'Ese nombre de archivo no sirve.')
        ruta = os.path.join(self.enviar, n)
        if not _dentro(self.enviar, ruta) or os.path.islink(ruta) or not os.path.isfile(ruta):
            return None, (404, 'Ese archivo ya no está en "Para el celular".')
        try:
            if os.path.getsize(ruta) > self.max_bytes():
                return None, (413, 'El archivo pasa del tope de %d MB.' % (self.max_bytes() // (1024 * 1024)))
        except OSError:
            return None, (404, 'Ese archivo ya no está en "Para el celular".')
        return ruta, None


class Aviso:
    """Junta los archivos que llegan seguidos para avisar una sola vez ('Llegaron 3 fotos del celular')."""

    def __init__(self, decir, espera_s=4.0, reloj=time.time):
        self.decir = decir
        self.espera_s = espera_s
        self.reloj = reloj
        self.nombres = []
        self.timer = None
        import threading
        self.lock = threading.Lock()
        self._threading = threading

    def llego(self, nombre):
        with self.lock:
            self.nombres.append(nombre)
            if self.timer is not None:
                self.timer.cancel()
            self.timer = self._threading.Timer(self.espera_s, self._soltar)
            self.timer.daemon = True
            self.timer.start()

    def _soltar(self):
        with self.lock:
            nombres, self.nombres, self.timer = self.nombres, [], None
        texto = aviso_de(nombres)
        if texto:
            try:
                self.decir(texto)
            except Exception:
                pass
