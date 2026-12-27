"""Tailscale por voz (28-10), sin Claude: "¿Tailscale está conectado?", "conecta Tailscale", "desconecta Tailscale".

Tailscale es la red privada que deja usar la app del celular de Claude fuera de la casa (celular_servidor.py). Queda
oculto (sin ícono junto al reloj; herramientas\\ocultar_tailscale.ps1) y conectado por su servicio de Windows.

- entender(n) -> 'estado' | 'conectar' | 'desconectar' | None (n = texto normalizado: minúsculas, sin tildes).
- estado() -> dict con backend (Running/Stopped/NeedsLogin...), online, ip y el celular (por nombre, "redmi").
- frase_estado(), conectar(), desconectar(), antes_de_desconectar() -> lo que Claude dice.
- responder(texto) -> 'si' | 'no' | None para "¿Desconecto Tailscale?".

Solo usa tailscale.exe status / up / down (sin ventana, con tope de tiempo). "up" nunca cambia ajustes: si Tailscale
dice que hay que nombrar los ajustes de ahora, se usa SOLO el comando que él mismo propone con esos mismos valores
(sin --reset ni claves); si no, Claude lo informa. Prueba: pruebas\\prueba_tailscale.py (con subprocess falso).
"""
import datetime
import json
import os
import re
import shutil
import subprocess

try:
    import si_no
except Exception:                                   # pragma: no cover
    si_no = None

EXE_POR_DEFECTO = r'C:\Program Files\Tailscale\tailscale.exe'
CELULAR_NOMBRE = 'redmi'                            # cómo se llama el celular en Tailscale (redmi-note-14-pro-5g)
CREATE_NO_WINDOW = 0x08000000

# las pruebas lo cambian por uno falso: EJECUTAR(args, timeout) -> (código, salida)
EJECUTAR = None

# --- cómo lo escribe Whisper: "Tailscale", "Tail scale", "Teilscale", "Tail skale", "Tel escale"...
TAILSCALE = (r'\b(?:t[ae]+[iy]?l ?e?s ?(?:c|k)a+[il]e?s?|t[ae]+[iy]?l ?e?s ?(?:k|c)e[iy]l|tailscal\w*|'
             r'tails ?cale|tail ?escal\w*|tail ?eskeil|taylor ?scale)\b')
VPN = r'\b(?:la|tu|mi|el) (?:vpn|v p n|red privada)\b'
DESCONECTAR = (r'\b(?:desconect\w*|desactiva\w*|apaga\w*|corta\w*|deten\w*|detente|pausa\w*|quita\w*|'
               r'cierra\w*|baja\w*|para)\b')
CONECTAR = (r'\b(?:conecta|conectalo|conectala|conectate|reconecta\w*|vuelve a conectar\w*|activa|activalo|'
            r'activala|enciende\w*|prende\w*|levanta\w*|sube\w*|inicia\w*)\b')
# "¿está desconectado?" / "¿sigue conectado?" = pregunta, no orden
PREGUNTA = r'\b(?:esta|estas|sigue|seguimos|funciona\w*|anda|como|estado|que tal|revisa\w*|verifica\w*|hay|tiene)\b'


def _exe():
    if os.path.isfile(EXE_POR_DEFECTO):
        return EXE_POR_DEFECTO
    return shutil.which('tailscale') or EXE_POR_DEFECTO


def _correr(args, timeout=10):
    """(código, salida+errores). Sin ventana. Código None = no se pudo correr / se pasó del tiempo."""
    if EJECUTAR is not None:
        return EJECUTAR(list(args), timeout)
    try:
        r = subprocess.run([_exe()] + list(args), capture_output=True, timeout=timeout,
                           creationflags=CREATE_NO_WINDOW)
    except FileNotFoundError:
        return None, 'no encontrado'
    except subprocess.TimeoutExpired:
        return None, 'sin respuesta'
    except Exception as e:
        return None, str(e)
    salida = (r.stdout or b'') + b'\n' + (r.stderr or b'')
    return r.returncode, salida.decode('utf-8', 'replace').strip()


# ----------------------------------------------------------------- qué pidió
def entender(n):
    """'estado' | 'conectar' | 'desconectar' | None. n ya normalizado (minúsculas, sin tildes ni signos)."""
    n = ' %s ' % re.sub(r'\s+', ' ', (n or '').lower())
    if not (re.search(TAILSCALE, n) or re.search(VPN, n)):
        return None
    # lo que va pegado al nombre ("desconecta tailscale", "tailscale, desconéctate")
    quitar = re.sub(TAILSCALE + '|' + VPN, ' ', n)
    es_pregunta = re.match(r'\s*(?:(?:claude|claudio|claudia|oye)\s+)*(?:' + PREGUNTA + r')', quitar) or \
        re.search(r'\b(?:esta|sigue|estas) (?:\w+ )?(?:des)?conectad[oa]\b', quitar) or \
        re.search(r'\b(?:des)?conectad[oa]\b', quitar)
    if es_pregunta:
        return 'estado'
    if re.search(DESCONECTAR, quitar):
        return 'desconectar'
    if re.search(CONECTAR, quitar):
        return 'conectar'
    return 'estado'


# ----------------------------------------------------------------- estado
def _hace(iso):
    """'hace 4 horas' desde una fecha ISO de Tailscale ('2026-10-28T12:01:02Z'); '' si no se entiende."""
    try:
        t = datetime.datetime.fromisoformat(iso.replace('Z', '+00:00')[:32])
        if t.year < 2000:
            return ''
        s = (datetime.datetime.now(datetime.timezone.utc) - t).total_seconds()
    except Exception:
        return ''
    if s < 120:
        return 'hace un momento'
    if s < 3600:
        return 'hace %d minutos' % (s // 60)
    if s < 2 * 3600:
        return 'hace una hora'
    if s < 48 * 3600:
        return 'hace %d horas' % (s // 3600)
    return 'hace %d días' % (s // 86400)


def estado(celular=CELULAR_NOMBRE):
    """{'ok', 'backend', 'online', 'ip', 'celular': {'nombre','online','visto'} | None, 'error'}."""
    cod, salida = _correr(['status', '--json'], timeout=8)
    if cod is None and salida == 'no encontrado':
        return {'ok': False, 'error': 'no_instalado'}
    try:
        d = json.loads(salida[salida.index('{'):salida.rindex('}') + 1])
    except Exception:
        return {'ok': False, 'error': 'sin_respuesta' if cod is None else 'raro', 'detalle': salida[:200]}
    yo = d.get('Self') or {}
    ips = yo.get('TailscaleIPs') or d.get('TailscaleIPs') or []
    cel = None
    for p in (d.get('Peer') or {}).values():
        nombre = '%s %s' % (p.get('HostName') or '', p.get('DNSName') or '')
        if celular and celular.lower() in nombre.lower():
            cel = {'nombre': p.get('HostName') or '', 'online': bool(p.get('Online')),
                   'visto': _hace(p.get('LastSeen') or '')}
            break
    return {'ok': True, 'backend': d.get('BackendState') or '', 'online': bool(yo.get('Online')),
            'ip': ips[0] if ips else '', 'celular': cel}


def frase_estado(e=None):
    e = e or estado()
    if not e.get('ok'):
        if e.get('error') == 'no_instalado':
            return 'No encuentro Tailscale en el PC.'
        return 'Tailscale no me responde. Puede que su servicio de Windows esté detenido.'
    b = e['backend']
    if b == 'Running':
        f = 'Tailscale está conectado' + ('.' if e['online'] else ', pero el PC todavía no aparece en línea.')
        cel = e.get('celular')
        if cel is None:
            f += ' No veo tu celular en la red de Tailscale.'
        elif cel['online']:
            f += ' Tu celular también está conectado.'
        else:
            f += ' Tu celular no está conectado ahora%s.' % (
                ' (lo vi por última vez %s)' % cel['visto'] if cel['visto'] else '')
        return f
    if b == 'Stopped':
        return 'Tailscale está desconectado. Si quieres, dime: conecta Tailscale.'
    if b in ('NeedsLogin', 'NeedsMachineAuth'):
        return 'Tailscale pide iniciar sesión otra vez. Eso hay que hacerlo a mano en el PC.'
    if b == 'Starting':
        return 'Tailscale se está conectando.'
    return 'Tailscale está en un estado raro: %s.' % (b or 'sin estado')


# ----------------------------------------------------------------- conectar / desconectar
_PROHIBIDO_EN_UP = r'--(?:reset|force-reauth|auth-?key|authkey|login-server|operator|qr)\b'


def _comando_sugerido(salida):
    """De "...requires mentioning all non-default flags... tailscale up --unattended" saca los flags de ahora."""
    m = re.search(r'tailscale up((?: --[a-z0-9-]+(?:=\S*)?)+)\s*$', salida.strip(), re.I | re.M)
    if not m or re.search(_PROHIBIDO_EN_UP, m.group(1), re.I):
        return None
    flags = m.group(1).split()
    if not all(re.fullmatch(r'--[a-z0-9-]+(?:=[^\s;&|<>"\']*)?', f, re.I) for f in flags):
        return None
    return flags


def conectar():
    e = estado()
    if not e.get('ok'):
        return frase_estado(e)
    if e['backend'] == 'Running':
        return 'Tailscale ya está conectado.'
    if e['backend'] in ('NeedsLogin', 'NeedsMachineAuth'):
        return frase_estado(e)
    cod, salida = _correr(['up'], timeout=25)
    if cod != 0 and re.search(r'non-default flags|mentioning all', salida or '', re.I):
        flags = _comando_sugerido(salida)
        if flags is None:
            return ('Tailscale no quiso conectarse porque pide repetir sus ajustes. Eso hay que revisarlo a mano: '
                    'abre Tailscale en el PC y aprieta Connect.')
        cod, salida = _correr(['up'] + flags, timeout=25)      # los MISMOS ajustes que ya tiene, sin cambiar nada
    if cod == 0:
        e2 = estado()
        if e2.get('ok') and e2['backend'] == 'Running':
            return 'Listo, Tailscale quedó conectado.'
        return 'Le pedí a Tailscale que se conecte. ' + frase_estado(e2)
    if cod is None:
        return 'Tailscale no respondió a tiempo. Pregúntame en un rato si quedó conectado.'
    if re.search(r'access denied|acceso denegado|not the owner|permission', salida or '', re.I):
        return 'Tailscale no me dejó conectarlo: pide permisos de administrador. Conéctalo tú desde su app.'
    return 'Tailscale no se pudo conectar. Dice: %s' % (salida or 'sin detalle').splitlines()[0][:160]


def antes_de_desconectar():
    """(frase, preguntar). Si ya está desconectado, no pregunta."""
    e = estado()
    if not e.get('ok'):
        return frase_estado(e), False
    if e['backend'] == 'Stopped':
        return 'Tailscale ya está desconectado.', False
    return '¿Desconecto Tailscale? La app del celular dejará de funcionar fuera de casa.', True


def desconectar():
    cod, salida = _correr(['down'], timeout=15)
    if cod == 0:
        return 'Listo, desconecté Tailscale. Para volver, dime: conecta Tailscale.'
    if cod is None:
        return 'Tailscale no respondió a tiempo. Pregúntame en un rato si quedó desconectado.'
    if re.search(r'access denied|acceso denegado|not the owner|permission', salida or '', re.I):
        return 'Tailscale no me dejó desconectarlo: pide permisos de administrador.'
    return 'Tailscale no se pudo desconectar. Dice: %s' % (salida or 'sin detalle').splitlines()[0][:160]


def hacer(accion):
    if accion == 'conectar':
        return conectar()
    if accion == 'desconectar':
        return desconectar()
    return frase_estado()


def responder(texto):
    """'si' | 'no' | None para "¿Desconecto Tailscale?"."""
    if si_no is None:
        return None
    if si_no.si(texto, r'si|sip|dale|hazlo|desconectalo|desconecta|apagalo|por favor|claro',
                corto=r'ya|ok|okey|bueno'):
        return 'si'
    if si_no.no(texto, r'no|nop|mejor no|cancela|dejalo|dejalo conectado|no lo desconectes'):
        return 'no'
    return None


if __name__ == '__main__':                          # pragma: no cover
    print(frase_estado())
