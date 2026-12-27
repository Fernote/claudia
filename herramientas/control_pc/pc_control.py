"""Control del PC para Claude Code (20-11-2026, pedido explícito del usuario).

SOLO lo usa Claude Code cuando el usuario lo pide. Claude (claude -p) NUNCA: guardia.py lo prohíbe.
Uso (con venv\\Scripts\\python.exe):
 pc_control.py captura [archivo.png] -> pantallazo de todas las pantallas (tmp\\control_pc\\ultima.png)
 pc_control.py clic X Y [der|doble] -> clic en coordenadas del pantallazo
 pc_control.py mover X Y
 pc_control.py escribir "texto" -> escribe el texto (Unicode)
 pc_control.py tecla enter|tab|esc|ctrl+l|alt+tab|...
 pc_control.py rueda N -> + arriba / - abajo
Reglas: no actúa con un juego abierto; todo queda en informes\\control_pc.log.
"""
import ctypes
import datetime as dt
import os
import sys
import time

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, BASE)
TMP = os.path.join(BASE, 'tmp', 'control_pc')
LOG = os.path.join(BASE, 'informes', 'control_pc.log')

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

user32 = ctypes.windll.user32


def log(txt):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, 'a', encoding='utf-8') as f:
        f.write('%s %s\n' % (dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S'), txt))


def juego_abierto():
    try:
        import psutil
        import horas
        for p in psutil.process_iter(['name']):
            nombre = os.path.splitext((p.info['name'] or '').lower())[0]
            if horas.es_juego_exe(nombre):
                return nombre
    except Exception:
        return None
    return None


def origen_virtual():
    return user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)   # SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN


def captura(ruta=None):
    from PIL import ImageGrab
    os.makedirs(TMP, exist_ok=True)
    ruta = ruta or os.path.join(TMP, 'ultima.png')
    img = ImageGrab.grab(all_screens=True)
    img.save(ruta)
    ox, oy = origen_virtual()
    print('%s %dx%d (origen %d,%d: las coordenadas del pantallazo se usan tal cual)' % (ruta, img.width, img.height, ox, oy))


# ---- entrada (SendInput) ----
PUL = ctypes.POINTER(ctypes.c_ulong)


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [('wVk', ctypes.c_ushort), ('wScan', ctypes.c_ushort), ('dwFlags', ctypes.c_ulong),
                ('time', ctypes.c_ulong), ('dwExtraInfo', PUL)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [('dx', ctypes.c_long), ('dy', ctypes.c_long), ('mouseData', ctypes.c_ulong),
                ('dwFlags', ctypes.c_ulong), ('time', ctypes.c_ulong), ('dwExtraInfo', PUL)]


class _U(ctypes.Union):
    _fields_ = [('ki', KEYBDINPUT), ('mi', MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [('type', ctypes.c_ulong), ('u', _U)]


def _enviar(*entradas):
    arr = (INPUT * len(entradas))(*entradas)
    user32.SendInput(len(entradas), arr, ctypes.sizeof(INPUT))


def _raton(flags, datos=0):
    i = INPUT(type=0)
    i.u.mi = MOUSEINPUT(0, 0, datos & 0xFFFFFFFF, flags, 0, None)
    return i


def _tecla(vk=0, scan=0, flags=0):
    i = INPUT(type=1)
    i.u.ki = KEYBDINPUT(vk, scan, flags, 0, None)
    return i


def mover(x, y):
    ox, oy = origen_virtual()
    user32.SetCursorPos(int(x) + ox, int(y) + oy)


def clic(x, y, modo=''):
    mover(x, y)
    time.sleep(0.08)
    if modo == 'der':
        _enviar(_raton(0x0008), _raton(0x0010))
    else:
        veces = 2 if modo == 'doble' else 1
        for _ in range(veces):
            _enviar(_raton(0x0002), _raton(0x0004))
            time.sleep(0.06)


def escribir(texto):
    for ch in texto:
        c = ord(ch)
        _enviar(_tecla(scan=c, flags=0x0004), _tecla(scan=c, flags=0x0004 | 0x0002))
        time.sleep(0.01)


VK = {'enter': 0x0D, 'tab': 0x09, 'esc': 0x1B, 'espacio': 0x20, 'borrar': 0x08, 'supr': 0x2E,
      'arriba': 0x26, 'abajo': 0x28, 'izq': 0x25, 'der': 0x27, 'inicio': 0x24, 'fin': 0x23,
      'avpag': 0x22, 'repag': 0x21, 'ctrl': 0x11, 'alt': 0x12, 'shift': 0x10, 'win': 0x5B,
      'f5': 0x74}


def tecla(combo):
    partes = combo.lower().split('+')
    codigos = []
    for p in partes:
        if p in VK:
            codigos.append(VK[p])
        elif len(p) == 1:
            codigos.append(ord(p.upper()))
        else:
            raise SystemExit('tecla desconocida: ' + p)
    _enviar(*[_tecla(vk=c) for c in codigos])
    _enviar(*[_tecla(vk=c, flags=0x0002) for c in reversed(codigos)])


def rueda(n):
    _enviar(_raton(0x0800, int(n) * 120))


def main(a):
    if not a:
        print(__doc__)
        return
    cmd = a[0]
    if cmd == 'captura':
        captura(a[1] if len(a) > 1 else None)
        return
    j = juego_abierto()
    if j:
        log('NEGADO (juego abierto: %s): %s' % (j, ' '.join(a)))
        raise SystemExit('Hay un juego abierto (%s): no muevo nada.' % j)
    # 25-11: NUNCA clics, teclas ni rueda con Tablero/Tablero al frente (una tecla en Tablero
    # puede asignar o cambiar una historia con la cuenta de otra persona: pasó el 25-11).
    _b = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(user32.GetForegroundWindow(), _b, 512)
    if any(p in _b.value.lower() for p in ('tablero', 'tablero', 'tarea', 'tarea')):
        log('NEGADO (Tablero al frente "%s"): %s' % (_b.value, ' '.join(a)))
        raise SystemExit('No toco nada: Tablero está al frente ("%s"). Tablero es solo lectura.' % _b.value)
    # 26-11 (_antes_revision): un clic sobre una ventana de Tablero que está DETRÁS también la tocaría (el clic la trae al
    # frente y pulsa): se mira además la ventana que está bajo el punto del clic
    if cmd == 'clic' and len(a) > 2:
        import ctypes.wintypes as _w
        ox, oy = origen_virtual()
        _h = user32.WindowFromPoint(_w.POINT(int(a[1]) + ox, int(a[2]) + oy))
        _h = user32.GetAncestor(_h, 2) if _h else _h          # GA_ROOT: la ventana principal (la pestaña del navegador)
        _b2 = ctypes.create_unicode_buffer(512)
        if _h:
            user32.GetWindowTextW(_h, _b2, 512)
        if any(p in _b2.value.lower() for p in ('tablero', 'tablero', 'tarea', 'tarea')):
            log('NEGADO (Tablero bajo el clic "%s"): %s' % (_b2.value, ' '.join(a)))
            raise SystemExit('No hago clic: ahí hay una ventana de Tablero ("%s"). Tablero es solo lectura.' % _b2.value)
    if cmd in ('escribir', 'tecla'):
        # 20-11: teclas solo si la ventana al frente es la esperada (variable PC_VENTANA = parte del título)
        esperado = os.environ.get('PC_VENTANA', '').lower()
        buf = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(user32.GetForegroundWindow(), buf, 512)
        titulo = buf.value
        if not esperado or esperado not in titulo.lower():
            log('NEGADO (ventana al frente "%s", esperada "%s"): %s' % (titulo, esperado, ' '.join(a)))
            raise SystemExit('No escribo: la ventana al frente es "%s". Define PC_VENTANA con parte del título esperado.' % titulo)
    log(' '.join(a))
    if cmd == 'clic':
        clic(a[1], a[2], a[3] if len(a) > 3 else '')
    elif cmd == 'mover':
        mover(a[1], a[2])
    elif cmd == 'escribir':
        escribir(a[1])
    elif cmd == 'tecla':
        tecla(a[1])
    elif cmd == 'rueda':
        rueda(a[1])
    else:
        raise SystemExit('orden desconocida: ' + cmd)
    print('ok')


if __name__ == '__main__':
    main(sys.argv[1:])
