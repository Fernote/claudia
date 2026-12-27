"""Puente a la consola de UNA sesión de Claude Code (29-11, historial "Consolas en la app del celular (29-11)").

Lo lanza consolas_celular.py como proceso aparte y oculto (nunca dentro de Claudia: un proceso solo puede estar pegado a
una consola a la vez). Se "pega" (AttachConsole) a la consola del proceso claude.exe de esa sesión y:

 leer <pid> -> JSON {ok, lineas: [...], colores: [...], cursor: [x, y], ancho, alto, hwnd, ventana}
 Texto que se VE en esa consola (lo que hay en su buffer de pantalla), aunque la pestaña
 no esté al frente. Solo lectura. 30-11: `colores` = por línea, tramos [largo, fg, bg]
 (índices ANSI 0-15 de la paleta Campbell) leídos con ReadConsoleOutputW; None si no.
 teclas <pid> <archivo.json> -> JSON {ok, n}. El archivo trae {"teclas": [["texto", "hola"], ["enter"], ["esc"],
 ["1"]...], "pausa_enter_ms": 350}. Las teclas se escriben DIRECTO en el buffer de
 entrada de ESA consola (WriteConsoleInputW): no se mueve el foco, no pasa por la
 ventana que esté al frente y no puede caer en otra ventana.
 foto <pid> <archivo.png> -> JSON {ok, ancho, alto, pestanas}. Captura SOLO la ventana de esa consola
 (PrintWindow del hwnd dueño de la pseudo consola), sin pantalla completa. Si la ventana
 de Windows Terminal tiene más de una pestaña no se captura (no se sabría cuál se ve).

Sale con código 0 y un JSON de una línea en stdout; con error {ok: false, error}.
"""
import ctypes
import json
import os
import sys
import time
from ctypes import wintypes

k32 = ctypes.WinDLL('kernel32', use_last_error=True)
u32 = ctypes.WinDLL('user32', use_last_error=True)

GENERIC_READ, GENERIC_WRITE = 0x80000000, 0x40000000
FILE_SHARE_READ, FILE_SHARE_WRITE = 1, 2
OPEN_EXISTING = 3
INVALID = ctypes.c_void_p(-1).value
KEY_EVENT = 1
GW_OWNER = 4
TEXTO_MAX = 2000


class COORD(ctypes.Structure):
    _fields_ = [('X', wintypes.SHORT), ('Y', wintypes.SHORT)]


class SMALL_RECT(ctypes.Structure):
    _fields_ = [('Left', wintypes.SHORT), ('Top', wintypes.SHORT), ('Right', wintypes.SHORT),
                ('Bottom', wintypes.SHORT)]


class CSBI(ctypes.Structure):
    _fields_ = [('dwSize', COORD), ('dwCursorPosition', COORD), ('wAttributes', wintypes.WORD),
                ('srWindow', SMALL_RECT), ('dwMaximumWindowSize', COORD)]


class KEY_EVENT_RECORD(ctypes.Structure):
    _fields_ = [('bKeyDown', wintypes.BOOL), ('wRepeatCount', wintypes.WORD), ('wVirtualKeyCode', wintypes.WORD),
                ('wVirtualScanCode', wintypes.WORD), ('UnicodeChar', wintypes.WCHAR),
                ('dwControlKeyState', wintypes.DWORD)]


class _EV(ctypes.Union):
    _fields_ = [('KeyEvent', KEY_EVENT_RECORD), ('_relleno', ctypes.c_byte * 16)]


class INPUT_RECORD(ctypes.Structure):
    _fields_ = [('EventType', wintypes.WORD), ('Event', _EV)]


class CHAR_INFO(ctypes.Structure):                 # 30-11: letra + atributo (color) de una celda
    _fields_ = [('Char', wintypes.WCHAR), ('Attributes', wintypes.WORD)]


COMMON_LVB_TRAILING = 0x0200                       # celda de relleno de una letra ancha
COMMON_LVB_REVERSE = 0x4000                        # video inverso (letra y fondo cambiados)

k32.CreateFileW.restype = wintypes.HANDLE
k32.ReadConsoleOutputW.argtypes = [wintypes.HANDLE, ctypes.POINTER(CHAR_INFO), COORD, COORD,
                                   ctypes.POINTER(SMALL_RECT)]
k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                            wintypes.DWORD, wintypes.HANDLE]
k32.GetConsoleWindow.restype = wintypes.HWND
k32.ReadConsoleOutputCharacterW.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, COORD,
                                            ctypes.POINTER(wintypes.DWORD)]
k32.WriteConsoleInputW.argtypes = [wintypes.HANDLE, ctypes.POINTER(INPUT_RECORD), wintypes.DWORD,
                                   ctypes.POINTER(wintypes.DWORD)]
k32.GetConsoleScreenBufferInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(CSBI)]
u32.GetWindow.restype = wintypes.HWND
u32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]

# teclas especiales: nombre -> (código virtual, carácter)
ESPECIALES = {'enter': (0x0D, '\r'), 'esc': (0x1B, '\x1b'), 'tab': (0x09, '\t'), 'retroceso': (0x08, '\x08'),
              'arriba': (0x26, '\x00'), 'abajo': (0x28, '\x00'),
              'espacio': (0x20, ' ')}       # 02-12: marcar/desmarcar en las preguntas de varias opciones


def salir(d, codigo=0):
    sys.stdout.write(json.dumps(d, ensure_ascii=True) + '\n')     # ASCII: la consola ajena cambia la codificación
    sys.stdout.flush()
    sys.exit(codigo)


def pegar(pid):
    k32.FreeConsole()
    if not k32.AttachConsole(int(pid)):
        salir({'ok': False, 'error': 'no pude pegarme a la consola (%d)' % ctypes.get_last_error()})


def abrir(nombre):
    h = k32.CreateFileW(nombre, GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE, None,
                        OPEN_EXISTING, 0, None)
    if not h or h == INVALID:
        salir({'ok': False, 'error': 'no pude abrir %s (%d)' % (nombre, ctypes.get_last_error())})
    return h


def ventana():
    """(hwnd de la consola, hwnd de la ventana que se ve). En Windows Terminal la consola es una pseudo ventana
 oculta cuyo dueño es la ventana del terminal; en la consola clásica es la ventana misma."""
    h = k32.GetConsoleWindow()
    if not h:
        return 0, 0
    dueno = u32.GetWindow(h, GW_OWNER)
    return int(h), int(dueno or (h if u32.IsWindowVisible(h) else 0))


def ansi(attr):
    """Color de 16 de la consola de Windows (bit 1 azul, 2 verde, 4 rojo, 8 brillante) -> índice ANSI (0 negro,
 1 rojo, 2 verde, 3 amarillo, 4 azul, 5 magenta, 6 cian, 7 blanco; +8 brillante), el orden de la paleta Campbell."""
    return (1 if attr & 4 else 0) | (2 if attr & 2 else 0) | (4 if attr & 1 else 0) | (attr & 8)


def colores_de(texto, celdas):
    """30-11 (colores en Pantalla): tramos [largo, fg, bg] del texto de una línea a partir de sus celdas
 [(letra, atributo)]. ReadConsoleOutputCharacterW junta las 2 celdas de una letra ancha (CJK, emoji) en una: se
 saltan las celdas de relleno (COMMON_LVB_TRAILING_BYTE) y, si aun así no calzan, se avanza buscando la letra."""
    utiles = [c for c in celdas if not c[1] & COMMON_LVB_TRAILING]
    if len(utiles) < len(texto):
        utiles = list(celdas)
    tramos, j = [], 0
    for ch in texto:
        k = j
        while k < len(utiles) and k < j + 3 and utiles[k][0] != ch:
            k += 1
        if k < len(utiles) and utiles[k][0] == ch:
            j = k
        attr = utiles[min(j, len(utiles) - 1)][1] if utiles else 0x07
        fg, bg = ansi(attr & 0x0F), ansi((attr >> 4) & 0x0F)
        if attr & COMMON_LVB_REVERSE:
            fg, bg = bg, fg
        if tramos and tramos[-1][1] == fg and tramos[-1][2] == bg:
            tramos[-1][0] += 1
        else:
            tramos.append([1, fg, bg])
        j += 1
    return tramos


def leer():
    out = abrir('CONOUT$')
    info = CSBI()
    if not k32.GetConsoleScreenBufferInfo(out, ctypes.byref(info)):
        salir({'ok': False, 'error': 'no pude leer la consola (%d)' % ctypes.get_last_error()})
    w = info.srWindow
    ancho = w.Right - w.Left + 1
    lineas, colores = [], []
    buf = ctypes.create_unicode_buffer(ancho + 1)
    celdas = (CHAR_INFO * ancho)()
    n = wintypes.DWORD()
    for y in range(w.Top, w.Bottom + 1):
        k32.ReadConsoleOutputCharacterW(out, buf, ancho, COORD(w.Left, y), ctypes.byref(n))
        texto = buf.value[:n.value].rstrip()
        lineas.append(texto)
        # 30-11: colores de esa fila (letra + atributo de 16 colores por celda); si falla, la línea va sin color
        reg = SMALL_RECT(w.Left, y, w.Right, y)
        if k32.ReadConsoleOutputW(out, celdas, COORD(ancho, 1), COORD(0, 0), ctypes.byref(reg)):
            colores.append(colores_de(texto, [(c.Char, c.Attributes) for c in celdas[:reg.Right - reg.Left + 1]]))
        else:
            colores.append(None)
    hc, hv = ventana()
    salir({'ok': True, 'lineas': lineas, 'colores': colores, 'ancho': ancho, 'alto': len(lineas),
           'atributo_normal': info.wAttributes,
           'cursor': [info.dwCursorPosition.X - w.Left, info.dwCursorPosition.Y - w.Top], 'hwnd': hc, 'ventana': hv})


def _registro(vk, ch, abajo):
    r = INPUT_RECORD()
    r.EventType = KEY_EVENT
    e = r.Event.KeyEvent
    e.bKeyDown = bool(abajo)
    e.wRepeatCount = 1
    e.wVirtualKeyCode = vk
    e.wVirtualScanCode = u32.MapVirtualKeyW(vk, 0) if vk else 0
    e.UnicodeChar = ch
    e.dwControlKeyState = 0
    return r


def _mandar(h, regs):
    if not regs:
        return 0
    arr = (INPUT_RECORD * len(regs))(*regs)
    n = wintypes.DWORD()
    if not k32.WriteConsoleInputW(h, arr, len(regs), ctypes.byref(n)):
        salir({'ok': False, 'error': 'no pude escribir en la consola (%d)' % ctypes.get_last_error()})
    return n.value


def _regs_texto(txt, saltos=False):
    """Registros de teclado para escribir texto (cada letra baja y sube). saltos=True conserva los saltos de
 línea como \n (para pegado entre corchetes); si no, como siempre los cambia por espacio."""
    regs = []
    for ch in str(txt):
        if ch in '\r\n':
            ch = '\n' if saltos else ' '
        # ASCII con su tecla; lo demás (ñ, tildes, emojis) como VK_PACKET (carácter suelto, sin tecla)
        vk = u32.VkKeyScanW(ch) & 0xFF if ord(ch) < 0x80 else 0xE7
        vk = 0xE7 if vk == 0xFF else vk
        regs += [_registro(vk, ch, True), _registro(vk, ch, False)]
    return regs


def teclas(archivo):
    with open(archivo, encoding='utf-8') as f:
        d = json.load(f)
    lista = d.get('teclas') or []
    pausa = max(0, min(2000, int(d.get('pausa_enter_ms') or 350))) / 1000.0
    h = abrir('CONIN$')
    total = 0
    for t in lista:
        if not isinstance(t, list) or not t:
            continue
        if t[0] == 'texto':
            total += _mandar(h, _regs_texto(str(t[1] if len(t) > 1 else '')[:TEXTO_MAX]))
        elif t[0] == 'pegar':
            # 1.40: pegado entre corchetes (bracketed paste): ESC[200~ texto (con sus \n) ESC[201~.
            # Claude Code lo toma como UN pegado de varias líneas; el Enter va aparte después de la pausa.
            txt = str(t[1] if len(t) > 1 else '')[:TEXTO_MAX].replace('\r\n', '\n').replace('\r', '\n')
            regs = _regs_texto('\x1b[200~', True) + _regs_texto(txt, True) + _regs_texto('\x1b[201~', True)
            total += _mandar(h, regs)
        elif t[0] in ESPECIALES:
            vk, ch = ESPECIALES[t[0]]
            if t[0] == 'enter':
                time.sleep(pausa)          # para que Claude Code no tome el Enter como parte de un pegado
            total += _mandar(h, [_registro(vk, ch, True), _registro(vk, ch, False)])
        elif t[0] in ('1', '2', '3', '4', '5', 'y', 'n'):
            vk = u32.VkKeyScanW(t[0]) & 0xFF
            total += _mandar(h, [_registro(vk, t[0], True), _registro(vk, t[0], False)])
        time.sleep(0.05)
    salir({'ok': True, 'n': total})


def pestanas(hwnd):
    """Cuántas pestañas tiene la ventana de Windows Terminal (UI Automation); None si no se pudo saber."""
    try:
        import comtypes.client
        comtypes.client.GetModule('UIAutomationCore.dll')
        from comtypes.gen import UIAutomationClient as U
        uia = comtypes.client.CreateObject(U.CUIAutomation, interface=U.IUIAutomation)
        raiz = uia.ElementFromHandle(hwnd)
        cond = uia.CreatePropertyCondition(U.UIA_ControlTypePropertyId, U.UIA_TabItemControlTypeId)
        return int(raiz.FindAll(U.TreeScope_Descendants, cond).Length)
    except Exception:
        return None


def foto(archivo):
    _, hv = ventana()
    if not hv:
        salir({'ok': False, 'error': 'no encontré la ventana de esa consola'})
    pid = wintypes.DWORD()
    u32.GetWindowThreadProcessId(hv, ctypes.byref(pid))
    n = pestanas(hv)
    if n is not None and n > 1:
        salir({'ok': False, 'error': 'esa ventana tiene %d pestañas: no sé cuál se ve' % n, 'pestanas': n})
    if u32.IsIconic(hv):
        salir({'ok': False, 'error': 'la ventana de esa consola está minimizada', 'minimizada': True})
    import win32gui
    import win32ui
    from PIL import Image
    l, t, r, b = win32gui.GetWindowRect(hv)
    ancho, alto = r - l, b - t
    if ancho <= 0 or alto <= 0:
        salir({'ok': False, 'error': 'la ventana no tiene tamaño'})
    dc = win32gui.GetWindowDC(hv)
    mdc = win32ui.CreateDCFromHandle(dc)
    sdc = mdc.CreateCompatibleDC()
    bmp = win32ui.CreateBitmap()
    bmp.CreateCompatibleBitmap(mdc, ancho, alto)
    sdc.SelectObject(bmp)
    ok = u32.PrintWindow(hv, sdc.GetSafeHdc(), 2)          # PW_RENDERFULLCONTENT: también ventanas con DirectX
    info = bmp.GetInfo()
    img = Image.frombuffer('RGB', (info['bmWidth'], info['bmHeight']), bmp.GetBitmapBits(True), 'raw', 'BGRX', 0, 1)
    win32gui.DeleteObject(bmp.GetHandle())
    sdc.DeleteDC()
    mdc.DeleteDC()
    win32gui.ReleaseDC(hv, dc)
    if not ok:
        salir({'ok': False, 'error': 'Windows no me dejó copiar la ventana'})
    if img.width > 1100:
        img = img.resize((1100, int(img.height * 1100 / img.width)))
    img.save(archivo, 'PNG', optimize=True)
    salir({'ok': True, 'ancho': img.width, 'alto': img.height, 'pestanas': n, 'proceso_ventana': pid.value})


def main(a):
    if len(a) < 2 or not a[1].isdigit():
        salir({'ok': False, 'error': 'uso: leer|teclas|foto <pid> [archivo]'}, 1)
    accion, pid = a[0], int(a[1])
    pegar(pid)
    try:
        if accion == 'leer':
            leer()
        elif accion == 'teclas' and len(a) > 2:
            teclas(a[2])
        elif accion == 'foto' and len(a) > 2:
            foto(a[2])
        salir({'ok': False, 'error': 'acción desconocida'}, 1)
    finally:
        k32.FreeConsole()


if __name__ == '__main__':
    main(sys.argv[1:])
