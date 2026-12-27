"""Idea 81 (12-11; respaldos _antes_discordvoz2_20261112; historial "Enlace del celular al PC"): mandar un enlace
del celular al PC.
Entradas: (1) app del celular: POST /enlace {"url"} (celular_servidor.py, firmado) o escribirle "abre <url>" por /texto;
(2) mensaje directo de Discord al bot de Claude SOLO del dueño ("abre <url>" o el enlace solo; config
"discord_md_enlaces"). Reglas: solo http/https con dominio, sin usuario:clave@, máx. 2000 letras, las MISMAS
prohibiciones de brave_seguridad.motivo_url (contraseñas, bancos, cobros, extensiones, descargas, brave://); se abre
con pc._abrir_web (transmitiendo va solo a la pantalla 2). Dominio conocido = se abre enseguida; desconocido = "¿Lo
abro?". Claude dice/muestra en el globo "Me mandaste un enlace desde el celular". Nada de teclas ni mouse."""
import re
import time
from urllib.parse import urlparse

import si_no

URL_RX = re.compile(r'<?(https?://[^\s<>"\'`]+)>?', re.I)
MAX_LARGO = 2000
# dominios que se abren sin preguntar (además de los de pc.SITIOS y config "enlaces_conocidos")
CONOCIDOS = (
    'youtube.com', 'youtu.be', 'music.youtube.com', 'google.com', 'google.cl', 'wikipedia.org', 'github.com',
    'discord.com', 'discord.gg', 'twitch.tv', 'kick.com', 'reddit.com', 'x.com', 'twitter.com', 'instagram.com',
    'tiktok.com', 'spotify.com', 'steampowered.com', 'steamcommunity.com', 'epicgames.com', 'leagueoflegends.com',
    'op.gg', 'u.gg', 'mobalytics.gg', 'solotodo.cl', 'mercadolibre.cl', 'netflix.com', 'crunchyroll.com',
    'claude.ai', 'chatgpt.com', 'drive.google.com', 'docs.google.com', 'maps.google.com', 'pixiv.net',
    'nicovideo.jp', 'booth.pm', 'myanimelist.net', 'anilist.co', 'amazon.com', 'aliexpress.com',
)
# "abre <url>", "ábreme esto <url>", "mira <url>" o el enlace solo
_PEDIDO = re.compile(r'^\s*(?:(?:claude|oye)[\s,]+)?(?:(?:abre(?:me)?|abrir|abrelo|mira|ve|ve a|anda a|pon(?:me)?|'
                     r'muestrame|lleva(?:me)? a)\s+(?:esto|este|este enlace|este link|el enlace|el link|esta pagina)?'
                     r'[\s:,]*)?$', re.I)
_TILDES = str.maketrans('áéíóúÁÉÍÓÚ', 'aeiouAEIOU')


def extraer(texto):
    """La dirección si el texto es SOLO un enlace (con "abre" u otro verbo antes, opcional); si no, None."""
    t = str(texto or '').strip()
    if not t or len(t) > MAX_LARGO + 60:
        return None
    ms = list(URL_RX.finditer(t))
    if len(ms) != 1:
        return None
    m = ms[0]
    antes, despues = t[:m.start()], t[m.end():]
    if despues.strip(' .,;!?¡¿') or not _PEDIDO.match(antes.translate(_TILDES)):
        return None
    return m.group(1).rstrip('.,;:!?)]}')


def _hosts_conocidos(cfg=None):
    hs = set(CONOCIDOS)
    try:
        import pc
        for _d, u in getattr(pc, 'SITIOS', {}).values():
            h = (urlparse(u).hostname or '').lower()
            if h:
                hs.add(h[4:] if h.startswith('www.') else h)
    except Exception:
        pass
    for h in (cfg or {}).get('enlaces_conocidos') or []:
        h = str(h).strip().lower()
        if h:
            hs.add(h[4:] if h.startswith('www.') else h)
    return hs


def conocido(host, cfg=None):
    host = (host or '').lower()
    host = host[4:] if host.startswith('www.') else host
    return any(host == h or host.endswith('.' + h) for h in _hosts_conocidos(cfg))


def revisar(url, cfg=None):
    """{'ok', 'url', 'host', 'conocido', 'motivo'}. ok=False con motivo = no se abre nunca."""
    u = str(url or '').strip()
    r = {'ok': False, 'url': u, 'host': '', 'conocido': False, 'motivo': ''}
    if not u or len(u) > MAX_LARGO or re.search(r'[\x00-\x20\x7f]', u):
        r['motivo'] = 'no es un enlace válido'
        return r
    try:
        p = urlparse(u)
        host = (p.hostname or '').lower()
        p.port                                     # puerto raro = ValueError
    except ValueError:
        r['motivo'] = 'no es un enlace válido'
        return r
    if p.scheme.lower() not in ('http', 'https') or not host:
        r['motivo'] = 'solo abro páginas web que empiezan con http o https'
        return r
    if p.username or p.password or '@' in (p.netloc or ''):
        r['motivo'] = 'trae un usuario o una clave escondidos en la dirección'
        return r
    r['host'] = host[4:] if host.startswith('www.') else host
    try:
        import brave_seguridad
        m = brave_seguridad.motivo_url(u)
    except Exception:
        m = None
    if m:
        r['motivo'] = m
        return r
    if re.match(r'^(?:localhost|127\.|10\.|192\.168\.|169\.254\.|0\.)', host) or host.endswith('.local'):
        r['motivo'] = 'es una dirección de la red de la casa'
        return r
    r['ok'] = True
    r['conocido'] = conocido(host, cfg)
    return r


DE_DONDE = {'celular': 'desde el celular', 'discord': 'por Discord', 'pc': ''}


class Enlaces:
    """Recibe enlaces y los abre (o pregunta). Todo lo de afuera entra como funciones (pruebas sin abrir nada)."""

    def __init__(self, decir, abrir, log=None, cfg=None, al_pendiente=None, confirmar=None, registrar=None):
        self.decir = decir
        self.abrir = abrir                    # pc._abrir_web (en un hilo, desde claudia)
        self.log = log or (lambda *a, **k: None)
        self.cfg = cfg if cfg is not None else (lambda: {})
        self.al_pendiente = al_pendiente or (lambda etapa: None)
        self.confirmar = confirmar or (lambda: None)
        self.registrar = registrar or (lambda *a, **k: None)
        self.pendiente = None                 # (t, revision, origen)

    def recibir(self, url, origen='celular'):
        """{'ok', 'estado': abierto|pregunta|prohibido|no_valido, 'mensaje'}."""
        de = DE_DONDE.get(origen, '')
        inicio = 'Me mandaste un enlace %s' % de if de else 'Me pasaste un enlace'
        r = revisar(url, self.cfg())
        if not r['ok']:
            estado = 'no_valido' if r['motivo'] in ('no es un enlace válido',) else 'prohibido'
            self.registrar('niega', 'delicada', 'Enlace', 'abrir enlace %s (%s)' % (origen, r['host'] or '?'),
                           r['motivo'])
            self.log('Enlace (%s): NO lo abro (%s): %s' % (origen, r['motivo'], r['host'] or url[:60]), 'a')
            msg = '%s, pero no lo abro: %s.' % (inicio, r['motivo'])
            self.decir(msg)
            return {'ok': False, 'estado': estado, 'mensaje': msg}
        if r['conocido']:
            self._abrir(r, origen)
            msg = '%s. Lo abrí: %s.' % (inicio, r['host'])
            self.decir(msg)
            return {'ok': True, 'estado': 'abierto', 'mensaje': msg}
        self.pendiente = (time.time(), r, origen)
        self.al_pendiente('abrir')
        self.confirmar()
        self.registrar('pregunta', 'normal', 'Enlace', 'abrir %s (%s)' % (r['host'], origen))
        msg = '%s, de %s. No conozco esa página. ¿Lo abro?' % (inicio, r['host'])
        self.decir(msg)
        return {'ok': True, 'estado': 'pregunta', 'mensaje': msg}

    def _abrir(self, r, origen):
        self.log('Enlace (%s): abro %s' % (origen, r['host']), 'g')
        self.registrar('pasa', 'normal', 'Enlace', 'abrir %s (%s)' % (r['host'], origen))
        self.abrir(r['url'])

    def responder(self, texto):
        if not self.pendiente:
            return False
        t0, r, origen = self.pendiente
        if time.time() - t0 > 90:
            self.pendiente = None
            self.al_pendiente(None)
            return False
        n = str(texto or '').lower().translate(_TILDES)
        n = re.sub(r'[^\w\s]', ' ', n).strip()
        si = si_no.si(n, r'si|sip|dale|abrelo|abrela|hazlo|claro|de una|por favor|porfa|obvio|correcto',
                      corto=r'ya|ok|okey|bueno')
        no = si_no.no(n, r'no|nop|mejor no|cancela|dejalo|olvidalo|nada|no lo abras|no importa', max_palabras=4)
        self.pendiente = None
        self.al_pendiente(None)
        if si and len(n.split()) <= 5:
            self._abrir(r, origen)
            self.decir('Listo, lo abrí.')
            return True
        self.registrar('cancela', 'normal', 'Enlace', 'abrir %s' % r['host'], 'dijo que no' if no else 'otra cosa')
        if no:
            self.decir('Ok, no lo abro.')
            return True
        return False


# Mensaje directo de Discord al bot (discord_claude._al_mensaje lo llama SOLO si es del dueño). claudia.py pone aquí la
# función que lo atiende (config "discord_md_enlaces"); None = el bot no pide el intent de MDs y no los recibe.
HOOK_MD = {'f': None}


def hook_md():
    return HOOK_MD.get('f')
