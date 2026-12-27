"""MODO DESARROLLADOR de Claude en Brave (24-10-2026): Claudia habla con su extensión privada (brave_claudia\\).

Camino: Claudia -> pipe con nombre de Windows (\\\\.\\pipe\\claudia_brave_<usuario>, con desafío HMAC usando la clave
brave_clave.bin; sin puertos de red) -> host de mensajería nativa (brave_claudia\\claude_host.py, lo abre Brave) ->
extensión (chrome.tabs / chrome.scripting) -> pestaña activa de Brave. Nunca teclas ni mouse.

La guardia corre AQUÍ (brave_seguridad.clasificar: normal / delicada / muy delicada / prohibida) y la extensión
vuelve a revisar lo prohibido por su cuenta. Lo que se confirma usa el mismo Confirmador del guardia (claudia.py).
Todo queda en guardia.log (herramienta "Brave"). Si la extensión no está o no responde, pc.py sigue con el control
por UI Automation de siempre y Claude lo dice una vez.
"""
import getpass
import os
import re
import threading
import time

import brave_seguridad as seg

BASE = os.path.dirname(os.path.abspath(__file__))
CLAVE = os.path.join(BASE, 'brave_clave.bin')
PIPE = os.environ.get('CLAUDIA_BRAVE_PIPE') or r'\\.\pipe\claudia_brave_' + re.sub(r'\W', '', getpass.getuser().lower())
ACTIVO = True                  # config.json "brave_extension": false lo apaga (claudia.py lo pone al arrancar)
_estado = {'pipe': None, 'ok_t': 0.0, 'falla_t': 0.0, 'avisado': False}
_lock = threading.Lock()
LECTURA = {'partes': [], 't': 0.0, 'titulo': ''}
BUSQUEDA = {'texto': '', 'indice': 0, 't': 0.0}


# ----------------------------------------------------------------- conexión con el host (pipe + HMAC)
def clave():
    # 25-11: cifrada con DPAPI (secretos.py, brave_clave.bin.dpapi); si no, el claro de antes
    import secretos
    try:
        k = secretos.leer_bytes(CLAVE)
        if k and len(k) >= 32:
            return k
    except secretos.SecretoIlegible:
        raise OSError('la clave de Brave existe pero no se pudo descifrar')   # no se pisa
    except OSError:
        pass
    k = os.urandom(32)
    secretos.escribir_bytes(CLAVE, k)
    return k


def _pipes():
    lista = [PIPE] + ['%s_%d' % (PIPE, k) for k in (2, 3, 4)]
    if _estado['pipe'] in lista:
        lista.remove(_estado['pipe'])
        lista.insert(0, _estado['pipe'])
    return lista


def _uno(nombre, accion, datos, espera):
    import json
    from multiprocessing.connection import Client
    con = Client(nombre, family='AF_PIPE', authkey=clave())
    try:
        con.send_bytes(json.dumps({'accion': accion, 'datos': datos or {}, 'espera': espera},
                                  ensure_ascii=False).encode('utf-8'))
        if not con.poll(espera + 3):
            return {'ok': False, 'error': 'sin_respuesta'}
        return json.loads(con.recv_bytes(4_000_000).decode('utf-8'))
    finally:
        con.close()


def pedir(accion, datos=None, espera=8.0):
    """dict de la extensión. {'ok': False, 'error': 'no_conectado'} si no hay host o extensión."""
    if not ACTIVO:
        return {'ok': False, 'error': 'apagado'}
    ultimo = {'ok': False, 'error': 'no_conectado'}
    with _lock:
        for nombre in _pipes():
            try:
                r = _uno(nombre, accion, datos, espera)
            except (FileNotFoundError, ConnectionError, EOFError, OSError):
                continue
            except Exception as e:                     # AuthenticationError (clave distinta) u otro
                ultimo = {'ok': False, 'error': 'no_conectado', 'detalle': type(e).__name__}
                continue
            if r.get('error') == 'sin_respuesta' and accion in ('ping', 'estado'):
                ultimo = r
                continue                               # host viejo sin extensión: probar el siguiente
            _estado['pipe'] = nombre
            if r.get('error') not in ('sin_respuesta',):
                _estado['ok_t'] = time.time()
                _estado['avisado'] = False
            return r
    _estado['falla_t'] = time.time()
    return ultimo


def disponible(cache=4.0):
    if not ACTIVO:
        return False
    if time.time() - _estado['ok_t'] < cache:
        return True
    if time.time() - _estado['falla_t'] < 2.0:
        return False
    return bool(pedir('ping', espera=2.0).get('ok'))


def aviso_una_vez():
    """La 1.ª vez que se cae al control de siempre: una frase corta (después nada, hasta que vuelva a responder)."""
    if not ACTIVO or _estado['avisado']:
        return ''
    _estado['avisado'] = True
    return 'La extensión de Claude en Brave no responde, así que uso el control de siempre. '


def _registrar(decision, nivel, resumen, motivo=''):
    try:
        import guardia
        guardia.registrar(decision, nivel, 'Brave', resumen, motivo)
    except Exception:
        pass


# ----------------------------------------------------------------- lo que usa pc.py (con caída a UI Automation)
def pagina(accion, veces=1):
    """atras | adelante | recargar | bajar | subir | inicio | final con la extensión. None = usar UI Automation."""
    if not disponible():
        return None
    if accion in ('atras', 'adelante', 'recargar'):
        r = pedir('historial', {'que': accion})
        if r.get('ok'):
            _registrar('pasa', 'normal', 'página ' + accion)
            return {'atras': 'Listo, volví a la página anterior.', 'adelante': 'Listo, avancé a la página siguiente.',
                    'recargar': 'Listo, recargué la página.'}[accion]
        if r.get('error') == 'sin_historial':
            return {'atras': 'No hay una página anterior en esta pestaña.',
                    'adelante': 'No hay una página siguiente en esta pestaña.'}.get(accion, 'Ahora no se puede.')
        return None
    if accion not in ('bajar', 'subir', 'inicio', 'final'):
        return None
    r = pedir('desplazar', {'dir': accion, 'veces': veces})
    if not r.get('ok'):
        return None                                  # página interna (brave://, PDF): que pruebe UI Automation
    _registrar('pasa', 'normal', 'página ' + accion)
    if accion == 'inicio':
        return 'Listo, al principio de la página.'
    if accion == 'final':
        return 'Listo, al final de la página.'
    if abs(float(r.get('despues') or 0) - float(r.get('antes') or 0)) < 1:
        return 'Ya estás al final de la página.' if accion == 'bajar' else 'Ya estás arriba del todo.'
    return 'Bajé en la página.' if accion == 'bajar' else 'Subí en la página.'


def pestana_activa():
    r = pedir('estado', espera=3.0)
    return r.get('pestana') if r.get('ok') else None


def yt_videos(maximo=30):
    """01-12 (solo lectura): videos que se ven en la pestaña activa de Brave si es YouTube, en el orden de la
 pantalla. {'ok': True, 'url', 'titulo', 'videos': [{id, lista, tipo, titulo, canal, canal_url}]} |
 {'ok': False, 'error': 'no_youtube' | 'accion_desconocida' (extensión sin recargar) | ...} | None (sin extensión)."""
    if not disponible():
        return None
    r = pedir('yt_videos', {'max': int(maximo)}, espera=5.0)
    if r.get('ok'):
        _registrar('pasa', 'normal', 'leer videos de YouTube', 'solo lectura')
    return r


def streaming(modo, sitio, url='', tab=None, cfg=None, ref='', tipo='', texto='', unico=False, url_actual=''):
    """02-12 (streaming.py): 'ir' (url del sitio; reusa su pestaña) | 'leer' (solo lectura de la pestaña tab) |
 'apretar' (ref de un botón leído: tipo play | temporada | perfil). Revisa la guardia ANTES (prohibido = no se
 pide nada). Devuelve el dict de la extensión ({'ok': False, 'error': 'prohibido', ...} si la guardia dice que no)."""
    destino = url if modo == 'ir' else url_actual
    if modo != 'leer':                         # leer: solo lectura (la extensión revisa que sea el sitio)
        c = seg.clasificar(seg.ACCION_STREAMING, url_actual=url_actual, destino=destino,
                           info={'tipo': 'ir' if modo == 'ir' else tipo, 'texto': texto, 'unico': unico})
        if c['nivel'] != 'normal':
            _registrar('niega', 'prohibida', 'streaming %s %s' % (modo, (destino or '')[:150]), c.get('motivo', ''))
            return {'ok': False, 'error': 'prohibido', 'motivo': c.get('motivo', '')}
    datos = {'modo': modo, 'sitio': sitio}
    if modo == 'ir':
        datos['url'] = url
    if tab is not None:
        datos['tab'] = tab
    if cfg:
        datos['cfg'] = cfg
    if modo == 'apretar':
        datos.update(ref=ref, tipo=tipo)
    r = pedir('streaming', datos, espera=8.0)
    if modo != 'leer':
        _registrar('pasa' if r.get('ok') else 'niega', 'normal', 'streaming %s %s %s' % (
            modo, tipo, (destino or '')[:150]), 'voz' if r.get('ok') else 'extensión: %s' % r.get('error', ''))
    return r


def video_control(op, requiere='sonando', segundos=None, delta=None, nivel=None, reciente=None):
    """02-12 (streaming_video.py): pausa | play | mover | ir | intro | siguiente | volumen | completa | salir_completa |
 subtitulos sobre el video de la pestaña de streaming que suena (o la que se ve, según requiere). Revisa la guardia
 ANTES (una orden fuera de la lista ni llega a la extensión). dict de la extensión: {ok, tab, sitio, sonando, ...}
 o {ok: False, error: sin_video | no_suena | ...} (entonces la frase sigue a lo de antes)."""
    c = seg.clasificar(seg.ACCION_VIDEO_STREAMING, info={'op': op})
    if c['nivel'] != 'normal':
        _registrar('niega', 'prohibida', 'video_control %s' % op, c.get('motivo', ''))
        return {'ok': False, 'error': 'prohibido', 'motivo': c.get('motivo', '')}
    datos = {'op': op, 'requiere': requiere}
    for k, v in (('segundos', segundos), ('delta', delta), ('nivel', nivel), ('reciente', reciente)):
        if v is not None:
            datos[k] = v
    r = pedir('video_control', datos, espera=5.0)
    url = ((r.get('pestana') or {}).get('url') or '') if isinstance(r, dict) else ''
    if isinstance(r, dict) and url and seg.clasificar(seg.ACCION_VIDEO_STREAMING, url_actual=url,
                                                      info={'op': op})['nivel'] != 'normal':
        _registrar('niega', 'prohibida', 'video_control %s %s' % (op, url[:150]), 'la extensión eligió otra página')
        return {'ok': False, 'error': 'prohibido', 'motivo': 'otra página'}
    if isinstance(r, dict) and (r.get('ok') or r.get('error') not in ('sin_video', 'no_suena', 'no_completa',
                                                                    'no_conectado', 'apagado')):
        _registrar('pasa' if r.get('ok') else 'niega', 'normal', 'video_control %s %s' % (op, url[:150]),
                   'voz' if r.get('ok') else 'extensión: %s' % r.get('error', ''))
    return r


def lista_pestanas():
    """[{id, ventana, url, titulo, activa}] de todas las pestañas de Brave (extensión), o None si no responde."""
    r = pedir('pestanas', espera=4.0)
    return r.get('pestanas') if r.get('ok') else None


def mover_pestana(tab=None, pantalla='otra', no_principal=False):
    """16-11: lleva la pestaña (id; None = la activa) a la pantalla 'principal' | 'secundaria' | 'otra' (chrome.tabs /
 chrome.windows, sin teclas). no_principal (transmitiendo) = nunca a la principal. Devuelve el dict de la
 extensión: {ok, modo: ya_estaba|ventana_existente|ventana_movida|ventana_nueva, pantalla, antes, pestana} o
 {ok: False, error: una_pantalla|transmision|prohibido|sin_pestana|accion_desconocida|...}."""
    datos = {'pantalla': pantalla if pantalla in ('principal', 'secundaria', 'otra') else 'otra',
             'no_principal': bool(no_principal)}
    if tab is not None:
        datos['tab'] = tab
    p = {'url': ''}
    if tab is None:
        p = pestana_activa() or p
    c = seg.clasificar('mover_pestana', url_actual=p.get('url', ''))
    if c['nivel'] == 'prohibida':
        _registrar('niega', 'prohibida', 'mover pestaña', c.get('motivo', ''))
        return {'ok': False, 'error': 'prohibido', 'motivo': c.get('motivo', '')}
    r = pedir('mover_pestana', datos, espera=8.0)
    pe = r.get('pestana') or {}
    if r.get('ok'):
        _registrar('pasa', 'normal', 'mover pestaña de %s a la pantalla %s' % (seg.host_de(pe.get('url', '')),
                                                                             r.get('pantalla')), r.get('modo', ''))
    elif r.get('error') in ('prohibido', 'transmision'):
        _registrar('niega', 'prohibida' if r.get('error') == 'prohibido' else 'normal',
                   'mover pestaña de %s' % seg.host_de(pe.get('url', '')), str(r.get('motivo') or r.get('error')))
    return r


def navegar(url, decir='', nombrado=True, pedido=''):
    """Ir a url en la MISMA pestaña. None = sin extensión (usar el camino de siempre)."""
    if not disponible():
        return None
    try:                                               # 20-11 (_antes_cuenta_u2): lo laboral de Google en la cuenta 2
        cuenta_trabajo = None
        url = cuenta_trabajo.a_cuenta(url)
    except Exception:
        pass
    p = pestana_activa() or {}
    c = seg.clasificar('ir', url_actual=p.get('url', ''), destino=url, nombrado=nombrado or seg.sitio_nombrado(url, pedido))
    if c['nivel'] == 'prohibida':
        _registrar('niega', 'prohibida', 'ir a ' + url, c['motivo'])
        return 'Eso no lo hago: está prohibido por seguridad (%s).' % c['motivo']
    if c['nivel'] != 'normal':
        return None                                   # por voz siempre lo nombró el usuario; esto no debería pasar
    r = pedir('navegar', {'url': url})
    if r.get('ok'):
        _registrar('pasa', 'normal', 'ir a ' + url, 'nombrado por el usuario')
        return 'Listo, abrí %s aquí.' % (decir or seg.host_de(url))
    if r.get('error') == 'prohibido':
        _registrar('niega', 'prohibida', 'ir a ' + url, 'extensión: ' + str(r.get('motivo')))
        return 'Eso no lo hago: está prohibido por seguridad (%s).' % seg._motivo_ext(r.get('motivo', ''))
    return None


# ----------------------------------------------------------------- frases de voz (ya normalizadas: sin tildes)
_FIN = r'(?:\s+(?:por favor|porfa|po|porfis))?$'
_PAGINA = r'(?:esta|la|esa|la siguiente|mi) (?:pagina|web|noticia|nota|articulo|pestana)'
LEER = re.compile(r'^(?:leeme|lee|leer|leemela|leela|me lees|puedes leer|podrias leer)\s+(?:lo que dice\s+)?' + _PAGINA +
                  r'(?:\s+(?:en voz alta|completa|entera|por favor))?' + _FIN)
SEGUIR = re.compile(r'^(?:sigue|continua|segui|seguir|continuar)\s+(?:leyendo|con la lectura|la lectura)' + _FIN +
                    r'|^lee mas' + _FIN + r'|^sigue leyendo la pagina$')
BUSCAR = re.compile(r'^(?:busca(?:me)?|encuentra(?:me)?|ubica(?:me)?|marca(?:me)?)\s+(?:la palabra |el texto |la frase |'
                    r'donde dice |donde sale |donde aparece )?(.+?)\s+en\s+(?:esta|la|esa)\s+(?:pagina|web|pestana)' + _FIN)
BUSCAR_OTRA = re.compile(r'^(?:el |la )?(?:siguiente|proxima|otra) (?:coincidencia|vez que sale|resultado de la pagina)$|'
                         r'^busca (?:el siguiente|la siguiente|otra vez|de nuevo)(?: en la pagina)?$')
CLIC = re.compile(r'^(?:haz|hace|has|hazle|dale|da|pega)\s+(?:un\s+)?(?:clic|click|clik|klick|clac)\s+(?:en|a|al|sobre)\s+'
                  r'(?:el boton |el enlace |el link |la opcion |el vinculo |la pestana de la pagina |el que dice |'
                  r'donde dice |lo que dice |la que dice )?(.+?)' + _FIN + r'|'
                  r'^(?:aprieta|presiona|pulsa|pincha|toca|clickea|cliquea|clica)\s+(?:el boton|el enlace|el link|'
                  r'la opcion|el vinculo|donde dice|el que dice)\s+(?:de |que dice )?(.+?)' + _FIN + r'|'
                  r'^(?:abre|entra a|entra en|sigue)\s+el\s+(?:enlace|link|vinculo)\s+(?:de |que dice |a |del )?(.+?)' + _FIN)
ENVIAR = re.compile(r'^(?:envia(?:lo)?|enviar|manda(?:lo)?|mandar)\s+(?:el|este|ese)\s+formulario(?:\s+de (?:la|esta) pagina)?' +
                    _FIN + r'|^(?:aprieta|presiona) (?:el boton )?enviar (?:en|del) formulario$')
_CAMPO = r'(campo|caja|casilla|cuadro|buscador|barra de b[uú]squeda|formulario|recuadro)'
ESCRIBIR = re.compile(r'^\W*(?:escr[ií]b(?:e|eme|ele|i)|pon(?:me|le)?|ingres[aá](?:le)?|tipe[aá]|rellen[aá] con|llen[aá] con)\s+'
                      r'["“«]?(.+?)["”»]?\s+en\s+(?:el|la|ese|esa|este|esta)\s+' + _CAMPO + r'\b(.*?)[.!¡¿?\s]*$', re.I)
BUSCAR_EN_BUSCADOR = re.compile(r'^\W*(?:busca(?:me)?)\s+["“«]?(.+?)["”»]?\s+en\s+el\s+buscador\s+(?:de|del|en)\s+'
                                r'(?:la|esta|esa)\s+(?:p[aá]gina|web)[.!¡¿?\s]*$', re.I)


def _limpia_campo(campo, resto):
    resto = re.sub(r'^\s*(?:de|del|que dice|llamad[oa]|para)?\s*', '', resto or '', flags=re.I)
    resto = re.sub(r'\s*(?:de|en) (?:la|esta|esa) (?:p[aá]gina|web)\s*$', '', resto, flags=re.I).strip(' ,.')
    c = campo.lower()
    if resto:
        return resto
    return '' if c in ('campo', 'caja', 'casilla', 'cuadro', 'recuadro', 'formulario') else c


def interpretar(n, t=''):
    """(orden, arg) o None. Órdenes: leer | seguir_leyendo | buscar | buscar_otra | clic | escribir | enviar."""
    n = re.sub(r'^(?:y |ahora |oye |ya |a ver |porfa |claude )+', '', (n or '').strip())
    if not n:
        return None
    if LEER.match(n):
        return ('leer', None)
    if SEGUIR.match(n):
        return ('seguir_leyendo', None)
    if BUSCAR_OTRA.match(n):
        return ('buscar_otra', None)
    orig = re.sub(r'^\W*(?:(?:claude|claudio|claudia)\b[\s,.!¡]*)?', '', (t or '').strip(), flags=re.I)
    m = BUSCAR_EN_BUSCADOR.match(orig)
    if m:
        return ('escribir', (m.group(1).strip(), 'buscador', True))
    m = ESCRIBIR.match(orig)
    if m and not re.search(r'\b(whatsapp|nota|notas|mensaje)\b', n):
        return ('escribir', (m.group(1).strip(), _limpia_campo(m.group(2), m.group(3)), False))
    m = BUSCAR.match(n)
    if m and not re.search(r'\b(youtube|google|internet|spotify|musica)\b', m.group(1)):
        return ('buscar', m.group(1).strip())
    m = CLIC.match(n)
    if m:
        q = next(g for g in m.groups() if g)
        q = re.sub(r'\s+(?:en|de) (?:esta|la) (?:pagina|web)$', '', q).strip()
        if q:
            return ('clic', q)
    if ENVIAR.match(n):
        return ('enviar', None)
    return None


# ----------------------------------------------------------------- preparar (clasifica) y ejecutar (tras confirmar)
SIN_EXTENSION = ('Para eso necesito la extensión de Claude en Brave, y no responde. Revisa que esté instalada y activa '
                 '(en el manual: BRAVE MODO DESARROLLADOR).')


def _prohibida(c, resumen):
    _registrar('niega', 'prohibida', resumen, c.get('motivo', ''))
    return {'texto': 'Eso no lo hago: está prohibido por seguridad (%s), aunque me lo pidas.' % c.get('motivo', '')}


def _hablable(t):
    """Texto de la página para decirlo en voz alta: sin los nombres que despiertan a Claude (que su propia voz no
 le dé órdenes) y sin direcciones largas."""
    t = re.sub(r'\b(claude|claudio|claudia)\b', '', t or '', flags=re.I)
    t = re.sub(r'https?://\S+', '', t)
    return re.sub(r'\s+', ' ', t).strip()


def _partes(texto, largo=520):
    frases = re.split(r'(?<=[.!?…])\s+|\n+', texto or '')
    partes, actual = [], ''
    for f in frases:
        f = f.strip()
        if len(f) < 2:
            continue
        if actual and len(actual) + len(f) > largo:
            partes.append(actual)
            actual = ''
        actual = (actual + ' ' + f).strip()
        while len(actual) > largo * 1.6:
            partes.append(actual[:largo])
            actual = actual[largo:]
    if actual:
        partes.append(actual)
    return partes


def _texto_pagina():
    """(datos, None) con texto/titulo/url de la pestaña activa, o (None, frase de error)."""
    if disponible():
        r = pedir('leer', {'max': 20000}, espera=10.0)
        if r.get('ok'):
            return {'texto': r.get('texto') or '', 'titulo': r.get('titulo') or '', 'url': r.get('url') or '',
                    'metodo': 'extension'}, None
        if r.get('error') == 'prohibido':
            c = seg.clasificar('leer', url_actual=(r.get('pestana') or {}).get('url', ''))
            if c['nivel'] != 'prohibida':
                c = {'motivo': seg._motivo_ext(r.get('motivo', ''))}
            return None, _prohibida(c, 'leer página')['texto']
        if r.get('error') == 'pagina_interna':
            return None, 'Esa pestaña es una página interna de Brave; esas no las leo.'
    try:                                              # sin extensión: lo de siempre (resumen.py, UI Automation)
        import resumen
        d = resumen.obtener()
        resumen.limpiar({'imagen': d.get('imagen')}) if d.get('imagen') else None
        if d.get('app') == 'brave.exe' and d.get('texto'):
            c = seg.clasificar('leer', url_actual=d.get('url') or '')
            if c['nivel'] == 'prohibida':
                return None, _prohibida(c, 'leer página')['texto']
            return {'texto': d['texto'], 'titulo': d.get('titulo') or '', 'url': d.get('url') or '',
                    'metodo': d.get('metodo')}, None
    except Exception:
        pass
    return None, 'No pude leer la página que tienes al frente.'


def preparar(orden, arg=None, pedido=''):
    """Clasifica y, si es normal, lo hace. Devuelve {'texto'} o {'pend': {...}} (hay que confirmar: claudia.py usa
 el Confirmador del guardia y después llama a ejecutar_confirmado)."""
    if orden == 'leer':
        d, error = _texto_pagina()
        if error:
            return {'texto': error}
        _registrar('pasa', 'normal', 'leer página %s' % seg.host_de(d['url']), d.get('metodo', ''))
        partes = _partes(_hablable(d['texto']))
        if not partes:
            return {'texto': 'La página no tiene texto que pueda leer.'}
        LECTURA.update(partes=partes[1:], t=time.time(), titulo=d['titulo'])
        cola = ' ¿Sigo? Di: sigue leyendo.' if len(partes) > 1 else ''
        return {'texto': partes[0] + cola}
    if orden == 'seguir_leyendo':
        if not LECTURA['partes'] or time.time() - LECTURA['t'] > 900:
            return {'texto': 'No estaba leyendo nada. Di: léeme esta página.'}
        parte = LECTURA['partes'].pop(0)
        LECTURA['t'] = time.time()
        return {'texto': parte + (' ¿Sigo?' if LECTURA['partes'] else ' Ahí termina.')}
    if not disponible():
        return {'texto': SIN_EXTENSION}
    p = pestana_activa() or {}
    url = p.get('url', '')
    if orden in ('buscar', 'buscar_otra'):
        if orden == 'buscar_otra':
            if not BUSQUEDA['texto'] or time.time() - BUSQUEDA['t'] > 600:
                return {'texto': 'No estaba buscando nada en la página.'}
            BUSQUEDA['indice'] += 1
        else:
            BUSQUEDA.update(texto=arg, indice=0)
        BUSQUEDA['t'] = time.time()
        c = seg.clasificar('buscar', url_actual=url)
        if c['nivel'] == 'prohibida':
            return _prohibida(c, 'buscar en la página')
        r = pedir('buscar', {'texto': BUSQUEDA['texto'], 'indice': BUSQUEDA['indice']})
        if r.get('error') == 'prohibido':
            return _prohibida({'motivo': seg._motivo_ext(r.get('motivo'))}, 'buscar en la página')
        if not r.get('ok'):
            return {'texto': 'No pude buscar en esta página.'}
        _registrar('pasa', 'normal', 'buscar "%s" en %s' % (BUSQUEDA['texto'][:60], seg.host_de(url)))
        total = int(r.get('total') or 0)
        if not total:
            return {'texto': 'No encontré "%s" en esta página.' % BUSQUEDA['texto']}
        k = int(r.get('indice') or 0) + 1
        if orden == 'buscar_otra':
            return {'texto': 'Esta es la %d de %d.' % (k, total)}
        return {'texto': ('Encontré "%s" %s. Te lo dejé marcado en la pantalla.%s' % (
            BUSQUEDA['texto'], 'una vez' if total == 1 else '%d veces' % total,
            ' Para la siguiente di: la siguiente coincidencia.' if total > 1 else ''))}
    if orden == 'clic':
        r = pedir('ubicar', {'tipo': 'clic', 'texto': arg})
        if r.get('error') == 'prohibido':
            return _prohibida({'motivo': seg._motivo_ext(r.get('motivo'))}, 'clic en "%s"' % arg)
        if r.get('error') == 'pagina_interna':
            return {'texto': 'Esa pestaña es una página interna de Brave; ahí no hago clics.'}
        cands = r.get('candidatos') or []
        if not cands:
            return {'texto': 'No encontré un botón o enlace que diga "%s" en esta página.' % arg}
        info = cands[0]
        c = seg.clasificar('clic', url_actual=url, info=info, texto=arg)
        if c['nivel'] == 'prohibida':
            return _prohibida(c, 'clic en "%s" (%s)' % (info.get('texto', arg)[:60], seg.host_de(url)))
        return {'pend': dict(c, accion_brave='clic', ref=info['ref'], url=url, tab=p.get('id'),
                             permitir_envio=bool(info.get('envia') or info.get('publica')),
                             resumen='clic en "%s" en %s' % (info.get('texto', arg)[:60], seg.host_de(url)))}
    if orden == 'escribir':
        texto, campo, y_enviar = arg
        r = pedir('ubicar', {'tipo': 'campo', 'texto': campo})
        if r.get('error') == 'prohibido':
            return _prohibida({'motivo': seg._motivo_ext(r.get('motivo'))}, 'escribir en %s' % seg.host_de(url))
        cands = r.get('candidatos') or []
        if not cands:
            return {'texto': 'No encontré %s en esta página.' % (('el campo "%s"' % campo) if campo and campo not in (
                'buscador',) else 'dónde escribir' if not campo else 'el buscador')}
        info = cands[0]
        c = seg.clasificar('escribir', url_actual=url, info=info, texto=texto)
        if c['nivel'] == 'prohibida':
            return _prohibida(c, 'escribir en %s de %s' % (info.get('etiqueta', '')[:40], seg.host_de(url)))
        if y_enviar:
            c = dict(c, descripcion=c['descripcion'] + ' y enviarlo',
                     pregunta=c['pregunta'].rstrip('?') + ' y lo envío?')
        return {'pend': dict(c, accion_brave='escribir', ref=info['ref'], texto=texto, enviar=y_enviar, url=url,
                             tab=p.get('id'), resumen='escribir "%s" en %s de %s%s' % (
                                 texto[:60], info.get('etiqueta', '')[:40], seg.host_de(url),
                                 ' y enviar' if y_enviar else ''))}
    if orden == 'enviar':
        r = pedir('ubicar', {'tipo': 'formulario'})
        if r.get('error') == 'prohibido':
            return _prohibida({'motivo': seg._motivo_ext(r.get('motivo'))}, 'enviar formulario')
        cands = r.get('candidatos') or []
        if not cands:
            return {'texto': ('Hay %d formularios en la página y no sé cuál. Escribe primero en uno y después me '
                              'pides enviarlo.' % r['varios']) if r.get('varios') else 'No veo un formulario en esta página.'}
        info = cands[0]
        c = seg.clasificar('enviar', url_actual=url, info=info)
        if c['nivel'] == 'prohibida':
            return _prohibida(c, 'enviar formulario de %s' % seg.host_de(url))
        return {'pend': dict(c, accion_brave='enviar', ref=info['ref'], url=url, tab=p.get('id'),
                             resumen='enviar formulario de %s' % seg.host_de(url))}
    return {'texto': 'No sé hacer eso en Brave.'}


def preguntar_datos(pend):
    """El pendiente listo para guardia.Confirmador (origen 'local', accion 'brave')."""
    d = dict(pend)
    d.update(origen='local', accion='brave', pasos=max(1, int(pend.get('pasos') or 1)))
    _registrar('pregunta', d['nivel'], d.get('resumen', d['descripcion']), d['descripcion'])
    return d


def ejecutar_confirmado(pend):
    """Después del "sí" (y "confirmo"): hace la acción. La extensión vuelve a revisar lo prohibido."""
    _registrar('permite', pend.get('nivel'), pend.get('resumen', ''), 'confirmado en voz alta (%s paso%s)' % (
        pend.get('pasos', 1), 's' if int(pend.get('pasos') or 1) > 1 else ''))
    p = pestana_activa() or {}
    if pend.get('tab') and p.get('id') != pend['tab']:
        return 'Cambiaste de pestaña, así que no lo hice. Pídemelo de nuevo.'
    accion = pend.get('accion_brave')
    datos = {'que': {'clic': 'clic', 'escribir': 'escribir', 'enviar': 'enviar'}.get(accion), 'ref': pend.get('ref'),
             'texto': pend.get('texto', ''), 'permitir_envio': bool(pend.get('permitir_envio') or accion == 'enviar')}
    r = pedir('actuar', datos)
    if r.get('error') == 'prohibido':
        _registrar('niega', 'prohibida', pend.get('resumen', ''), 'extensión: ' + str(r.get('motivo')))
        return 'No lo hice: la extensión lo frenó porque está prohibido (%s).' % seg._motivo_ext(r.get('motivo', ''))
    if r.get('error') == 'cambio':
        return 'La página cambió y ya no encuentro eso. Pídemelo de nuevo.'
    if r.get('error') == 'requiere_envio':
        return 'Eso envía algo y no estaba confirmado así. Pídemelo de nuevo.'
    if not r.get('ok'):
        return 'No pude hacerlo en Brave.'
    _registrar('ejecuta', pend.get('nivel'), pend.get('resumen', ''))
    if accion == 'clic':
        return 'Listo, hice clic.'
    if accion == 'enviar':
        return 'Listo, envié el formulario.'
    if pend.get('enviar'):
        f = pedir('ubicar', {'tipo': 'formulario'})
        cands = f.get('candidatos') or []
        if not cands:
            return 'Lo escribí, pero no veo un formulario para enviarlo.'
        if seg.motivo_elemento(cands[0]):
            return 'Lo escribí, pero no lo envío: ese formulario está prohibido (%s).' % seg.motivo_elemento(cands[0])
        r = pedir('actuar', {'que': 'enviar', 'ref': cands[0]['ref'], 'permitir_envio': True})
        if r.get('ok'):
            _registrar('ejecuta', pend.get('nivel'), 'enviar formulario tras escribir')
            return 'Listo, lo escribí y lo envié.'
        return 'Lo escribí, pero no pude enviarlo.'
    return 'Listo, lo escribí.'


# ----------------------------------------------------------------- "perdí mi celular" (28-10): hacerlo SONAR
# Acción fija de la extensión (encontrar_sonar): abre "Encontrar mi dispositivo" de Google en una pestaña de fondo,
# elige el Redmi, aprieta "Reproducir sonido" y cierra la pestaña. Solo la usa Claudia por voz local (no pc_cli ni
# Claude). Si Brave está cerrado lo abre sin ventana (--no-startup-window) y espera a la extensión.
def _abrir_brave_oculto(espera=20.0):
    try:
        import subprocess
        import pc
        if not os.path.exists(pc.BRAVE):
            return False
        subprocess.Popen([pc.BRAVE, '--no-startup-window'], close_fds=True,
                         creationflags=getattr(subprocess, 'DETACHED_PROCESS', 0))
    except Exception:
        return False
    t = time.time()
    while time.time() - t < espera:
        time.sleep(1.5)
        if disponible(cache=0):
            return True
    return False


ULTIMO_SONAR = {}              # lo último que respondió la extensión (para claudia.log)


def sonar_celular():
    """'ok' | 'sin_sesion' | 'sin_boton' | 'no_conectado' | 'vieja' (extensión sin la acción) | 'error'."""
    if not ACTIVO:
        return 'no_conectado'
    if not disponible(cache=0) and not _abrir_brave_oculto():
        return 'no_conectado'
    r = pedir('encontrar_sonar', {}, espera=30.0)
    ULTIMO_SONAR.clear()
    ULTIMO_SONAR.update({k: r.get(k) for k in ('error', 'sonando', 'dispositivo', 'texto')})
    if r.get('ok'):
        return 'ok'
    e = r.get('error')
    if e in ('sin_sesion', 'sin_boton', 'no_conectado'):
        return e
    if e == 'accion_desconocida':
        return 'vieja'
    return 'error'


FRASE_SONAR = {
    'sin_sesion': 'No pude hacerlo sonar: abre Encontrar mi dispositivo una vez y entra con tu cuenta.',
    'sin_boton': 'No pude hacerlo sonar: Google no me mostró el botón de sonido.',
    'no_conectado': 'No pude hacerlo sonar: la extensión de Brave no responde.',
    'vieja': 'No pude hacerlo sonar: recarga la extensión de Brave y pídemelo de nuevo.',
    'error': 'No pude hacerlo sonar desde Google.',
}


# ----------------------------------------------------------------- 02-12: "Agregar al carro" (compra por voz, opción B)
# La ÚNICA excepción a "carro/cobros = prohibido" (brave_seguridad.clasificar_carro). Solo la usa compra_voz.py desde
# claudia.py, tras el "sí" + "confirmo" del usuario. Antes de apretar se verifica que la pestaña es la del producto
# elegido (misma dirección), que el nombre calza, que el precio de la página es el que se dijo y la cantidad; si algo
# no calza NO se aprieta nada y la página queda abierta para el usuario. El cobro lo hace siempre él.
_PALABRAS_VACIAS = {'para', 'con', 'de', 'del', 'la', 'el', 'los', 'las', 'y', 'en', 'un', 'una', 'gb', 'tb', 'mhz',
                    'pulgadas', 'color', 'negro', 'negra', 'blanco', 'blanca', 'nuevo', 'nueva', 'pack', 'kit', 'gamer'}
CARRO_TOLERANCIA = 0.03         # el precio de la página puede diferir hasta 3 % (o $1.000) del que se dijo


def _fichas(t):
    t = seg._n(t)
    return [x for x in re.findall(r'[a-z0-9]+', t) if x not in _PALABRAS_VACIAS and (len(x) >= 3 or re.search(r'\d', x))]


def producto_calza(producto, textos):
    """True si el nombre elegido calza con el título de la página: TODAS las fichas con números (modelo, capacidad)
 y al menos el 70 % de las demás."""
    pagina = set(_fichas(' '.join(t for t in textos if t)))
    fichas = _fichas(producto)
    if not fichas or not pagina:
        return False
    con_num = [f for f in fichas if re.search(r'\d', f)]
    if any(f not in pagina for f in con_num):
        return False
    resto = [f for f in fichas if f not in con_num]
    return not resto or sum(f in pagina for f in resto) >= 0.7 * len(resto)


def verificar_carro(rev, url, producto, precio, cantidad):
    """'' si se puede apretar "Agregar al carro"; si no, el motivo (en palabras simples)."""
    if not rev or not rev.get('ok'):
        return 'no pude revisar la página'
    if not mismo_producto(rev.get('url', ''), url):
        return 'la página cambió'
    if not producto_calza(producto, [rev.get('h1', ''), rev.get('og', ''), rev.get('titulo', '')]):
        return 'el producto de la página no se ve igual al que elegimos'
    precios = [int(p) for p in rev.get('precios') or [] if isinstance(p, (int, float)) and p > 0]
    tol = max(1000, int(precio) * CARRO_TOLERANCIA)
    if not precios or not any(abs(p - int(precio)) <= tol for p in precios):
        return 'el precio de la página no es el que te dije'
    cant = rev.get('cantidad')
    if (cant or 1) != int(cantidad):
        return 'la cantidad de la página no es %d' % int(cantidad)
    if rev.get('ambiguo') or not rev.get('principal'):
        return 'no encontré un solo botón de "Agregar al carro"'
    return ''


def mismo_producto(a, b):
    from urllib.parse import urlparse
    try:
        x, y = urlparse(a or ''), urlparse(b or '')
    except ValueError:
        return False
    h = lambda u: (u.hostname or '').lower()[4:] if (u.hostname or '').lower().startswith('www.') else (u.hostname or '').lower()
    return bool(h(x)) and h(x) == h(y) and x.path.rstrip('/') == y.path.rstrip('/')


def abrir_producto(url):
    """Abre la ficha en una pestaña NUEVA de Brave (con la extensión). (id_pestaña, '') o (None, motivo)."""
    if not disponible(cache=0):
        return None, 'la extensión de Brave no responde'
    r = pedir('carro_agregar', {'modo': 'abrir', 'url': url}, espera=10.0)
    if r.get('ok') and r.get('tab') is not None:
        _registrar('pasa', 'normal', 'abrir ficha de producto ' + url[:150], 'compra por voz')
        return r['tab'], ''
    if r.get('error') == 'accion_desconocida':
        return None, 'falta recargar la extensión de Brave'
    return None, 'no pude abrir la página en Brave'


def agregar_al_carro(tab, url, producto, precio, cantidad, tienda_ok, espera_s=25.0, pedir_fn=None, dormir=None):
    """(ok, motivo). Espera que cargue, revisa (solo lectura), verifica y SOLO entonces aprieta el botón."""
    pedir_fn = pedir_fn or pedir
    dormir = dormir or time.sleep
    rev, t0 = None, time.time()
    while time.time() - t0 < espera_s:
        rev = pedir_fn('carro_agregar', {'modo': 'revisar', 'url': url, 'tab': tab}, espera=8.0)
        if rev.get('error') == 'cargando' or (rev.get('ok') and not rev.get('botones')):
            dormir(1.5)                                  # la tienda aún arma la página (botones que llegan tarde)
            continue
        break
    motivo = verificar_carro(rev, url, producto, precio, cantidad)
    if motivo:
        _registrar('niega', 'muy_delicada', 'agregar al carro ' + url[:150], motivo)
        return False, motivo
    p = rev['principal']
    c = seg.clasificar(seg.ACCION_CARRO, url_actual=rev.get('url', ''), info=dict(p, tienda_ok=bool(tienda_ok)))
    if c['nivel'] != 'muy_delicada':
        _registrar('niega', 'prohibida', 'agregar al carro ' + url[:150], c.get('motivo', ''))
        return False, 'eso está prohibido por seguridad'
    r = pedir_fn('carro_agregar', {'modo': 'apretar', 'url': url, 'tab': tab, 'ref': p['ref']}, espera=8.0)
    if r.get('ok'):
        _registrar('permite', 'muy_delicada', 'agregar al carro ' + url[:150],
                   'confirmado por voz (sí + confirmo): "%s"' % p.get('texto', ''))
        return True, ''
    _registrar('niega', 'muy_delicada', 'agregar al carro ' + url[:150], 'extensión: %s' % r.get('error', ''))
    return False, {'cambio': 'la página cambió', 'boton_raro': 'el botón cambió'}.get(r.get('error'), 'no pude apretarlo')
