"""Resumir lo que está en pantalla ("Claude, resúmeme esto", "¿de qué trata esto?", "resume la página").

Solo lectura: nunca hace clics ni teclas.
- Brave al frente: SOLO la pestaña activa (nunca marcadores, otras pestañas, dirección, extensiones ni menús).
 a) dirección de la pestaña (UI Automation) -> descarga la página y saca el texto principal (trafilatura);
 b) si no sirve (sesión, muro de cobro, PDF, app web): texto del panel "Document" de la pestaña (UI Automation);
 c) último recurso: captura SOLO del rectángulo del documento (sin pestañas ni barra de marcadores).
- Otra ventana: captura de la pantalla donde está esa ventana.
Privacidad: la captura (tmp\\resumen_ctx.png) se borra con limpiar(); el texto vive solo en memoria.
Prueba: prueba_resumen.py (frases, sin abrir nada) y prueba_resumen.py real (lee lo que está al frente).
"""
import ctypes
import os
import re

import datos_trabajo as DT     # 20-11: datos del trabajo en memoria (no se suben al repositorio)
import time
from urllib.parse import urlparse

BASE = os.path.dirname(os.path.abspath(__file__))
IMG = os.path.join(BASE, 'tmp', 'resumen_ctx.png')
MAX_CARACTERES = 6000
MIN_TEXTO = 500            # menos que esto: la descarga no trajo el artículo (login, muro de cobro, app web)
ANCHO_MAX = 1280

# --- frases (ya normalizadas: minúsculas, sin tildes ni signos)
_OBJETO = (r'(esto|eso|lo que (esta|estoy|tengo|hay|sale|se ve|aparece|leo)\w*( \w+){0,3}|'
           r'(la|esta|esa|mi) (pantalla|pagina|web|noticia|nota|ventana|pestana)|'
           r'(el|este|ese|un) (diario|articulo|texto|sitio|documento|post|blog|reportaje|pdf|mensaje que estoy)|'
           r'(en|de) (la |mi )?pantalla|que estoy leyendo)')
PIDE_RESUMEN = re.compile(
    r'\b(resum\w*|un resumen|hazme un resumen)\b.*\b' + _OBJETO + r'\b|'
    r'\bde que (se )?trata\b( \w+){0,2} ' + _OBJETO + r'\b|^de que (se )?trata (esto|eso|la pagina|esta pagina)$')
NO_ES_RESUMEN = re.compile(r'\b(mensajes?|mails?|mensajes|chat|calendario|agenda|tu diario|mi dia|conversacion|'
                           r'reunion|cancion|musica|whatsapp)\b')


def es_pedido(n):
    """True si la frase normalizada pide resumir lo que está en pantalla."""
    n = ' '.join((n or '').split())
    return bool(PIDE_RESUMEN.search(n)) and not NO_ES_RESUMEN.search(n)


# --- ventanas
def _exe(hwnd):
    import pc
    return pc._exe_de_ventana(hwnd)


def _titulo(hwnd):
    u = ctypes.windll.user32
    largo = u.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(largo + 1)
    u.GetWindowTextW(hwnd, buf, largo + 1)
    return buf.value


def _ventana_al_frente():
    """La ventana activa; si es de Claudia (burbuja, Claude 3D, consola), la siguiente ventana normal de abajo."""
    import ctypes.wintypes as w
    u = ctypes.windll.user32
    u.GetWindow.restype = w.HWND
    hwnd, vueltas = u.GetForegroundWindow(), 0
    while hwnd and vueltas < 60:
        vueltas += 1
        titulo = _titulo(hwnd)
        propia = _exe(hwnd) in ('pythonw.exe', 'python.exe', 'electron.exe') and re.search(
            r'claude|claudia|burbuja|avatar', titulo, re.I)
        estilo_ex = u.GetWindowLongW(hwnd, -20)
        if titulo and u.IsWindowVisible(hwnd) and not u.IsIconic(hwnd) and not propia and not estilo_ex & 0x80:
            return hwnd                                    # 0x80 = WS_EX_TOOLWINDOW (globos, menús)
        hwnd = u.GetWindow(hwnd, 2)                        # GW_HWNDNEXT: la de abajo
    return u.GetForegroundWindow()


RPC_E_CHANGED_MODE = -2147417850          # 0x80010106: el hilo ya tenía COM en otro modo


def _com_iniciar():
    """CoInitializeEx en el MISMO modo que Claudia (sys.coinit_flags, multihilo = 0). True si lo inició este hilo
 (hay que cerrarlo con CoUninitialize); False si ya estaba iniciado en otro modo (se sigue igual)."""
    import sys
    ole = ctypes.windll.ole32
    ole.CoInitializeEx.restype = ctypes.c_long
    ole.CoInitializeEx.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    hr = ole.CoInitializeEx(None, int(getattr(sys, 'coinit_flags', 0) or 0))
    return hr in (0, 1)                      # S_OK o S_FALSE: hay que equilibrarlo; RPC_E_CHANGED_MODE: no


def _en_hilo_com(funcion, espera=40):
    """Corre funcion() en un hilo NUEVO con COM multihilo propio: así no importa en qué modo dejaron COM el hilo
 que llama (la burbuja Tk, otro ayudante...). La primera importación de comtypes también ocurre ahí, con el
 modo bien puesto. Devuelve lo que devuelve funcion() o relanza su error."""
    import gc
    import threading
    caja = {}

    def correr():
        propio = _com_iniciar()
        try:
            caja['r'] = funcion()
        except BaseException as e:
            caja['e'] = e
        finally:
            gc.collect()                     # soltar los objetos COM ANTES de cerrar COM (evita la doble liberación)
            if propio:
                try:
                    ctypes.windll.ole32.CoUninitialize()
                except Exception:
                    pass
    h = threading.Thread(target=correr, name='resumen-com', daemon=True)
    h.start()
    h.join(espera)
    if 'e' in caja:
        raise caja['e']
    if h.is_alive():
        raise TimeoutError('la lectura de la pantalla tardó demasiado')
    return caja.get('r')


def _uia():
    """Solo se llama dentro de _en_hilo_com (COM ya iniciado en ese hilo)."""
    import comtypes.client
    comtypes.client.GetModule('UIAutomationCore.dll')
    from comtypes.gen import UIAutomationClient as UIA
    return comtypes.client.CreateObject(UIA.CUIAutomation, interface=UIA.IUIAutomation), UIA


def _documento(auto, UIA, hwnd):
    """El panel "Document" visible más grande de la ventana de Brave (la pestaña activa) o None."""
    raiz = auto.ElementFromHandle(hwnd)
    cond = auto.CreatePropertyCondition(UIA.UIA_ControlTypePropertyId, UIA.UIA_DocumentControlTypeId)
    todos = raiz.FindAll(UIA.TreeScope_Descendants, cond)
    mejor, area = None, 0
    for i in range(todos.Length if todos else 0):
        e = todos.GetElement(i)
        try:
            if e.CurrentIsOffscreen:
                continue
            r = e.CurrentBoundingRectangle
            a = max(0, r.right - r.left) * max(0, r.bottom - r.top)
        except Exception:
            continue
        if a > area:
            mejor, area = e, a
    return mejor


def _texto_documento(auto, UIA, doc, limite=40000):
    """Texto de la pestaña activa leído por accesibilidad (lo que se ve, incluso con sesión iniciada)."""
    try:
        p = doc.GetCurrentPattern(UIA.UIA_TextPatternId)
        if p:
            t = p.QueryInterface(UIA.IUIAutomationTextPattern).DocumentRange.GetText(limite)
            if t and len(t.strip()) > 50:
                return t
    except Exception:
        pass
    # sin TextPattern: juntar los nombres de los elementos de texto (máx. ~4 s)
    cond = auto.CreatePropertyCondition(UIA.UIA_ControlTypePropertyId, UIA.UIA_TextControlTypeId)
    todos = doc.FindAll(UIA.TreeScope_Descendants, cond)
    partes, total, inicio = [], 0, time.time()
    for i in range(todos.Length if todos else 0):
        try:
            s = todos.GetElement(i).CurrentName
        except Exception:
            continue
        if s and s.strip():
            partes.append(s.strip())
            total += len(s)
        if total > limite or time.time() - inicio > 4:
            break
    return '\n'.join(partes)


def _limpiar_texto(t):
    lineas = []
    for l in (t or '').replace('\r', '\n').split('\n'):
        l = ' '.join(l.split())
        if len(l) >= 3:
            lineas.append(l)
    return '\n'.join(lineas)


# --- a) descarga de la página
_CON_SESION = re.compile(r'(^|\.)(mail\.google|docs\.google|almacenamiento\.google|calendar\.google|web\.whatsapp|discord|'
                         r'claude\.ai|chatgpt|chat|outlook|teams\.microsoft|notion|figma|' + DT.EMPRESA_RE + r'|localhost)\b')


def _descargar(url):
    """(texto, sitio, titulo) del contenido principal, o None si no sirve."""
    try:
        p = urlparse(url)
        host = (p.hostname or '').lower()
        if p.scheme not in ('http', 'https') or not host or _CON_SESION.search(host) or \
                re.match(r'^(127\.|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)', host) or url.lower().endswith('.pdf'):
            return None
        import requests
        r = requests.get(url, timeout=(4, 8), stream=True, headers={
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) '
                          'Chrome/130.0 Safari/537.36', 'Accept-Language': 'es-CL,es;q=0.9'})
        if r.status_code != 200 or 'html' not in r.headers.get('content-type', '').lower():
            return None
        if re.search(r'(login|signin|sign-in|iniciar-sesion|/auth|accounts\.)', r.url.lower()):
            return None                                   # redirigió a iniciar sesión
        html = r.raw.read(3_000_000, decode_content=True)     # bytes: trafilatura detecta la codificación
        import trafilatura
        texto = trafilatura.extract(html, url=url, include_comments=False, include_tables=False) or ''
        if len(texto) < MIN_TEXTO:
            return None
        meta = trafilatura.extract_metadata(html, default_url=url)
        sitio = (getattr(meta, 'sitename', None) or host.replace('www.', '')) if meta else host.replace('www.', '')
        titulo = getattr(meta, 'title', None) if meta else None
        sitio = re.split(r'\s+[-|–:]\s+', sitio)[0].strip()   # "BioBioChile - La Red de..." -> "BioBioChile"
        return texto, sitio, titulo
    except Exception:
        return None


# --- c) capturas
def _guardar(img):
    if img.width > ANCHO_MAX:
        img = img.resize((ANCHO_MAX, round(img.height * ANCHO_MAX / img.width)))
    os.makedirs(os.path.dirname(IMG), exist_ok=True)
    img.save(IMG)
    return IMG


def _captura_rect(caja):
    from PIL import ImageGrab
    return _guardar(ImageGrab.grab(bbox=caja, all_screens=True))


def _captura_pestana(hwnd, caja):
    """Solo el rectángulo del contenido, sacado de la imagen de la PROPIA ventana de Brave (PrintWindow): no salen
 pestañas, dirección ni marcadores, ni lo que tape la ventana (descargas, Claude, otras apps)."""
    import ctypes.wintypes as w
    import pc
    from PIL import Image
    r = w.RECT()
    ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(r))
    pc._capturar_ventana(hwnd, IMG)
    with Image.open(IMG) as img:
        recorte = img.crop((caja[0] - r.left, caja[1] - r.top, caja[2] - r.left, caja[3] - r.top))
        recorte.load()
    return _guardar(recorte)


def _captura_pantalla_de(hwnd):
    """Pantalla completa donde está la ventana (otra app que no es Brave)."""
    import ctypes.wintypes as w
    import pc
    r = w.RECT()
    ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(r))
    cx, cy = (r.left + r.right) // 2, (r.top + r.bottom) // 2
    caja = None
    for izq, arr, der, aba, _ in pc._monitores():
        if izq <= cx < der and arr <= cy < aba:
            caja = (izq, arr, der, aba)
    if caja is None:
        m = next((m for m in pc._monitores() if m[4]), None)
        caja = m[:4] if m else None
    return _captura_rect(caja)


def _caja_sin_barras(auto, UIA, hwnd):
    """Sin panel del documento: la ventana sin la parte de arriba (pestañas, dirección y marcadores)."""
    import ctypes.wintypes as w
    r = w.RECT()
    ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(r))
    arriba = r.top
    try:   # el fondo más bajo de las barras de herramientas de arriba (dirección y marcadores)
        cond = auto.CreatePropertyCondition(UIA.UIA_ControlTypePropertyId, UIA.UIA_ToolBarControlTypeId)
        todos = auto.ElementFromHandle(hwnd).FindAll(UIA.TreeScope_Descendants, cond)
        for i in range(todos.Length if todos else 0):
            b = todos.GetElement(i).CurrentBoundingRectangle
            if b.top < r.top + 300 and b.bottom > arriba:
                arriba = b.bottom
    except Exception:
        pass
    try:
        escala = ctypes.windll.user32.GetDpiForWindow(hwnd) / 96.0
    except Exception:
        escala = 1.0
    arriba = max(arriba, r.top + int(130 * escala))      # nunca menos que pestañas + dirección + marcadores
    return (r.left + 8, arriba + 2, r.right - 8, r.bottom - 8)


# --- lo que se le pasa a Claude
def obtener(hwnd_fijo=None):
    """Lee lo que está al frente (hwnd_fijo: otra ventana, solo para pruebas). Devuelve dict: metodo ('pagina'|'documento'|'captura_pestana'|'captura_pantalla'),
 app, titulo, sitio, url, texto (o None) e imagen (ruta o None), segundos."""
    import pc
    inicio = time.time()

    def hacer():
        hwnd = hwnd_fijo or _ventana_al_frente()
        exe = _exe(hwnd) if hwnd else ''
        titulo = _titulo(hwnd) if hwnd else ''
        datos = {'app': exe, 'titulo': titulo, 'sitio': None, 'url': None, 'texto': None, 'imagen': None}
        if exe != 'brave.exe':
            datos.update(metodo='captura_pantalla', imagen=_captura_pantalla_de(hwnd) if hwnd else None)
            return datos
        titulo = re.sub(r'\s*[-–]\s*Brave$', '', titulo)
        datos['titulo'] = titulo
        try:                                              # 24-10: modo desarrollador (extensión de Claude), si responde
            import brave_ext
            import brave_seguridad as seg
            if pc._ext() is not None and brave_ext.disponible():
                r = brave_ext.pedir('leer', {'max': MAX_CARACTERES * 3}, espera=10.0)
                if r.get('error') == 'prohibido':
                    datos.update(metodo='prohibido', prohibido=seg._motivo_ext(r.get('motivo') or ''))
                    return datos
                if r.get('ok') and len((r.get('texto') or '').strip()) >= 200:
                    datos.update(metodo='extension', texto=r['texto'][:MAX_CARACTERES], url=r.get('url'),
                                 sitio=seg.host_de(r.get('url') or '') or None, titulo=r.get('titulo') or titulo)
                    return datos
        except Exception:
            pass
        url = pc._url_brave(hwnd)
        datos['url'] = url
        try:                                              # páginas prohibidas (bancos, cobros, brave://...): no se leen
            import brave_seguridad as seg
            motivo = seg.motivo_url(url) if url else None
            if motivo and motivo != seg.MOTIVOS['no_web']:
                datos.update(metodo='prohibido', prohibido=motivo)
                return datos
        except Exception:
            pass
        if url:
            datos['sitio'] = (urlparse(url).hostname or '').replace('www.', '') or None
            d = _descargar(url)
            if d:
                texto, sitio, t2 = d
                datos.update(metodo='pagina', texto=texto[:MAX_CARACTERES], sitio=sitio or datos['sitio'])
                return datos
        auto, UIA = _uia()
        doc = _documento(auto, UIA, hwnd)
        if doc is not None:
            texto = _limpiar_texto(_texto_documento(auto, UIA, doc))
            inicio_nota = texto.find(titulo[:40]) if len(titulo) >= 15 else -1
            if inicio_nota > 0 and len(texto) - inicio_nota >= 300:
                texto = texto[inicio_nota:]                 # saltar los menús del sitio: desde el título de la nota
            if len(texto) >= 300:
                datos.update(metodo='documento', texto=texto[:MAX_CARACTERES])
                return datos
            r = doc.CurrentBoundingRectangle
            caja = (r.left, r.top, r.right, r.bottom) if r.right - r.left > 200 and r.bottom - r.top > 150 else None
        else:
            caja = None
        datos.update(metodo='captura_pestana', imagen=_captura_pestana(hwnd, caja or _caja_sin_barras(auto, UIA, hwnd)))
        return datos
    datos = _en_hilo_com(lambda: pc._con_dpi_real(hacer))     # hilo propio con COM multihilo (ver _en_hilo_com)
    datos['segundos'] = round(time.time() - inicio, 2)
    return datos


def pedido_para_claude(datos, pedido=''):
    """Texto del pedido (el contenido va como datos, entre etiquetas)."""
    sitio = datos.get('sitio') or ''
    cabeza = 'Sitio: %s. Título: "%s".' % (sitio or 'desconocido', (datos.get('titulo') or '')[:150])
    if datos.get('app') and datos['app'] != 'brave.exe':
        cabeza = 'Programa: %s. Ventana: "%s".' % (datos['app'].replace('.exe', ''), (datos.get('titulo') or '')[:150])
    pedido = ' '.join((pedido or '').split())[:200] or 'resume esto'
    if datos.get('texto'):                     # 24-10: marcado como dato NO confiable (anti instrucciones escondidas)
        import brave_seguridad as seg
        return '%s Pedido: %s\n%s' % (cabeza, pedido, seg.envolver_no_confiable(datos['texto'], datos.get('url') or '',
                                                                                datos.get('titulo') or ''))
    return 'Lee la captura %s (lo que tengo al frente). %s Pedido: %s' % (datos['imagen'], cabeza, pedido)


def limpiar(datos=None):
    """Borra la captura y suelta el texto (privacidad: nada queda guardado)."""
    try:
        if os.path.exists(IMG):
            os.remove(IMG)
    except Exception:
        pass
    if isinstance(datos, dict):
        datos['texto'] = None
        datos['imagen'] = None
