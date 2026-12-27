"""¿Qué estuve haciendo? (11-11, idea 7 de informes\\ideas_github_asistentes_20261111.md). Todo local, 0 tokens.

Responde con lo que horas.py YA guarda en memoria\\horas\\AAAA-MM.jsonl (programa, proyecto, trabajo/personal y, desde
el 11-11, 'k' = juego/ocio y 'w' = sitio de una lista fija como YouTube): NUNCA títulos de ventanas.
 "¿cuánto jugué hoy / ayer / esta semana?" -> juego
 "¿cuánto tiempo estuve en YouTube / Brave / Discord?" -> app
 "¿qué estuve haciendo hoy?", "¿en qué trabajé ayer en la tarde?" -> que_hice
 "¿a qué hora empecé a trabajar hoy?" / "¿a qué hora terminé de trabajar ayer?" -> inicio / fin
 "resumen de mi día", "¿cómo fue mi día?" -> resumen_dia
`entender(texto)` es puro (no hace nada) -> (accion, dato) o None. `responder(reg, accion, dato, hoy, ahora)` arma la
frase con un horas.Registro. FuncionesDia._mi_dia lo atiende (antes que _horas)."""
import datetime as dt
import re

import horas as H

# ------------------------------------------------------------------ nombres
PROG_NOMBRE = {'brave': 'Brave', 'chrome': 'Chrome', 'edge': 'Edge', 'slack': 'Slack', 'teams': 'Teams',
               'terminal': 'la terminal', 'claude': 'Claude', 'explorador': 'el explorador',
               'whatsapp.root': 'WhatsApp', 'whatsapp': 'WhatsApp', 'vscode': 'VS Code', 'word': 'Word',
               'excel': 'Excel', 'powerpoint': 'PowerPoint', 'discord': 'Discord', 'spotify': 'Spotify',
               'steam': 'Steam', 'steamwebhelper': 'Steam', 'anydesk': 'AnyDesk', 'outlook': 'Outlook',
               'notepad': 'el bloc de notas', 'snippingtool': 'Recortes', 'zoom': 'Zoom', 'obs64': 'OBS',
               'leagueclientux': 'el cliente de League', 'riotclientux': 'el cliente de Riot', 'kiro': 'Kiro',
               'acrobat': 'Acrobat', 'lghub': 'G HUB', 'vlc': 'VLC'}
# lo que dice el usuario -> programas guardados ('a')
APPS = [
    (['brave', 'el navegador', 'navegador', 'internet'], {'brave'}),
    (['chrome', 'google chrome'], {'chrome'}),
    (['edge'], {'edge'}),
    (['discord', 'disc'], {'discord'}),
    (['slack'], {'slack'}),
    (['teams'], {'teams'}),
    (['word'], {'word'}),
    (['excel'], {'excel'}),
    (['powerpoint', 'power point'], {'powerpoint'}),
    (['vs code', 'visual studio code', 'visual studio', 'el code'], {'vscode'}),
    (['la terminal', 'terminal', 'la consola', 'consola'], {'terminal'}),
    (['claude code', 'claude', 'claudio'], {'claude'}),
    (['el explorador', 'explorador'], {'explorador'}),
    (['whatsapp', 'wasap', 'guasap'], {'whatsapp.root', 'whatsapp'}),
    (['spotify'], {'spotify'}),
    (['steam'], {'steam', 'steamwebhelper'}),
    (['anydesk', 'any desk'], {'anydesk'}),
    (['outlook'], {'outlook'}),
    (['zoom'], {'zoom'}),
]
# lo que dice el usuario -> juego (nombre bonito de horas.JUEGOS_EXE)
JUEGOS_DICHOS = [
    (['age of empires', 'age of empire', 'el age', 'aoe'], 'Age of Empires 2'),
    (['neverness to everness', 'neverness', 'nte'], 'Neverness to Everness'),
    (['battle realms', 'battle realm'], 'Battle Realms'),
    (['master duel', 'yugioh', 'yu gi oh', 'yugi'], 'Master Duel'),
    (['league of legends', 'league', 'el lol', 'lol', 'liga'], 'League of Legends'),
    (['tft', 'teamfight tactics'], 'TFT'),
    (['valorant'], 'VALORANT'),
    (['aion 2', 'aion2', 'aion'], 'AION2'),
    (['silksong'], 'Silksong'),
    (['hollow knight'], 'Hollow Knight'),
    (['elden ring'], 'Elden Ring'),
    (['fortnite'], 'Fortnite'),
    (['overwatch'], 'Overwatch'),
    (['minecraft'], 'Minecraft'),
]
SITIOS_DICHOS = [(['youtube', 'yutu', 'yutub', 'you tube'], 'YouTube'), (['kick'], 'Kick'), (['twitch'], 'Twitch'),
                 (['netflix'], 'Netflix'), (['instagram', 'insta'], 'Instagram'), (['tiktok', 'tik tok'], 'TikTok'),
                 (['reddit'], 'Reddit'), (['facebook'], 'Facebook'), (['prime video'], 'Prime Video'),
                 (['disney'], 'Disney+'), (['crunchyroll'], 'Crunchyroll'), (['twitter'], 'Twitter'),
                 (['animeflv', 'anime flv'], 'AnimeFLV')]
PC_DICHO = re.compile(r'^(?:el |la |al |frente al? )?(?:pc|computador|computadora|compu|notebook|ordenador)$')
NAVEGADORES = {'brave', 'chrome', 'edge', 'firefox', 'opera'}

FRANJAS = {'madrugada': (0, 6), 'manana': (6, 12), 'tarde': (12, 20), 'noche': (20, 30)}   # 30 = 6:00 del día siguiente
DIA_EMPIEZA = 5          # "¿a qué hora empecé/terminé?": el día va de las 5:00 a las 5:00 del día siguiente
FRANJA_DICHA = {'madrugada': 'en la madrugada', 'manana': 'en la mañana', 'tarde': 'en la tarde',
                'noche': 'en la noche'}


def _nombre_prog(a):
    a = str(a or '')
    if H.es_juego_exe(a):
        return H.nombre_juego(a)
    return PROG_NOMBRE.get(a, a.capitalize() if a else 'otro programa')


def _buscar(n, tabla):
    """Primer alias (palabra entera) de la tabla que aparece en n; gana el alias más largo."""
    mejor = None
    for alias, valor in tabla:
        for al in alias:
            if re.search(r'(?:^| )%s(?: |$)' % re.escape(al), n) and (mejor is None or len(al) > mejor[0]):
                mejor = (len(al), valor)
    return mejor[1] if mejor else None


def cosa_de(dicho, lista=None):
    """('sitio', 'YouTube') | ('juego', nombre) | ('app', {progs}, nombre) | ('pc',) | ('proyecto', p) | None."""
    d = re.sub(r'\b(hoy|ayer|anteayer|esta semana|la semana pasada|semana pasada|este mes|el mes|en la manana|'
               r'en la tarde|en la noche|anoche|hoy dia|po|claude|por favor|porfa|metido|metida|pegado|pegada|'
               r'viendo|usando|jugando|en total)\b', ' ', dicho or '')
    d = re.sub(r'\s+', ' ', d).strip()
    if not d:
        return None
    if PC_DICHO.match(d):
        return ('pc',)
    s = _buscar(d, SITIOS_DICHOS)
    if s:
        return ('sitio', s)
    j = _buscar(d, JUEGOS_DICHOS)
    if j:
        return ('juego', j)
    a = _buscar(d, APPS)
    if a:
        return ('app', a, _nombre_prog(sorted(a)[0]))
    if lista:
        p = H.buscar_proyecto(d, lista)
        if p:
            return ('proyecto', p)
    return None


# ------------------------------------------------------------------ entender (puro)
_JUEGO = re.compile(r'\b(?:cuanto|cuantas horas|cuanto tiempo|cuanto rato|cuantos minutos)\b.*'
                    r'\b(?:jugue|he jugado|estuve jugando|llevo jugando|pase jugando|juge|jugamos)\b|'
                    r'^(?:y )?(?:a )?que (?:juegos? )?(?:jugue|he jugado|estuve jugando)\b|'
                    r'\bcuanto (?:he )?jugado\b')
_APP = re.compile(r'\b(?:cuanto|cuantas horas|cuanto tiempo|cuanto rato|cuantos minutos)\b(?: (?:tiempo|rato))? '
                  r'(?:estuve|he estado|pase|he pasado|vi|he visto|use|he usado|ocupe|llevo|perdi|gaste)'
                  r'(?: (?:en|con|viendo|usando|metido en|metida en|pegado en|pegada en|pegado a|pegada a|frente al?))?'
                  r' (?P<cosa>.+)$')
_QUE_HICE = re.compile(r'^(?:y |oye |dime |cuentame )*(?:en )?que (?:estuve haciendo|he estado haciendo|hice|he hecho|'
                       r'anduve haciendo|estuve trabajando|trabaje|he trabajado|estuve)\b|'
                       r'\ben que (?:proyectos? )?(?:trabaje|estuve trabajando|he trabajado)\b|'
                       r'\bque (?:estuve|anduve) haciendo\b')
_INICIO = re.compile(r'\ba que hora (?:empece|comence|parti|inicie|me puse|arranque|parte|empezo|empiezo)\b')
_FIN = re.compile(r'\ba que hora (?:termine|deje|acabe|pare|sali|me desconecte|cerre)\b')
_RESUMEN_DIA = re.compile(r'\b(?:resumen|resumeme|resume|balance)\b.*\b(?:mi dia|del dia|de hoy|de ayer|mi jornada|'
                          r'la jornada|lo que hice)\b|\bcomo (?:fue|estuvo|me fue en|ha sido|va) mi dia\b|'
                          r'\bque tal (?:fue |estuvo |va )?mi dia\b')
_NO = re.compile(r'\b(temporizador|alarma|pomodoro|recuerdame|recordatorio|avisame|falta|queda|quedan|horas? extras?|'
                 r'manana a|cancion|video|reproduc\w*)\b')


def _franja(n):
    if re.search(r'\banoche\b', n):
        return 'noche'
    m = re.search(r'\b(?:en|por|de|durante) la (manana|tarde|noche|madrugada)\b|\besta (manana|tarde|noche)\b', n)
    return (m.group(1) or m.group(2)) if m else None


def _cuando(n, defecto='hoy'):
    """{'spec': fecha_spec de horas | None, 'periodo': hoy/ayer/semana/semana_pasada/mes}."""
    if re.search(r'\banoche\b', n) and not re.search(r'\bhoy\b', n):
        return {'spec': ('rel', -1), 'periodo': 'ayer'}
    spec = H._spec_fecha(n)
    if spec and spec[0] in ('dm', 'dow', 'd', 'rel') and spec != ('rel', 0):
        return {'spec': spec, 'periodo': None}
    return {'spec': None, 'periodo': H._periodo(n, defecto)}


def entender(texto, lista=None):
    n = H.normalizar(texto)
    n = re.sub(r'^(claude|oye claude|hey claude)\s+', '', n)
    n = re.sub(r'\s+claude$', '', n)
    if not n or len(n.split()) > 18 or _NO.search(n):
        return None
    # 26-11 (resumen_manana.py): "resumen del día" / "resumen de hoy" a secas = el resumen de la mañana (lo que TIENES
    # hoy, rutina.RESUMEN); "resumen de mi día" sigue aquí (lo que hiciste)
    if re.match(r'^(?:dame |hazme |quiero |dime )?(?:el |un )?resumen (?:del dia|de hoy|del dia de hoy)$', n):
        return None
    if _RESUMEN_DIA.search(n) and not re.search(r'\bhoras\b', n):
        return ('resumen_dia', _cuando(n, 'hoy'))
    if _INICIO.search(n) or _FIN.search(n):
        d = _cuando(n, 'hoy')
        d['juego'] = bool(re.search(r'\bjug', n))
        return ('inicio' if _INICIO.search(n) else 'fin', d)
    if _JUEGO.search(n):
        d = _cuando(n, 'hoy')
        d['franja'] = _franja(n)
        m = re.search(r'\b(?:jugue|jugado|jugando|juge)\b(?: (?:al|a|el|la))? (.+)$', n)
        c = cosa_de(m.group(1)) if m else None
        d['cosa'] = c[1] if c and c[0] == 'juego' else None
        return ('juego', d)
    m = _APP.search(n)
    if m:
        c = cosa_de(m.group('cosa'), lista)
        if not c:
            return None
        d = _cuando(n, 'hoy')
        d['franja'] = _franja(n)
        d['cosa'] = c
        return ('app', d)
    if _QUE_HICE.search(n):
        d = _cuando(n, 'hoy')
        d['franja'] = _franja(n)
        d['solo_trabajo'] = bool(re.search(r'\btrabaj', n))
        return ('que_hice', d)
    return None


# ------------------------------------------------------------------ cálculo
def _rango(dato, hoy):
    """(desde, hasta, cómo decirlo)."""
    if dato.get('spec'):
        f = H.fecha_de(dato['spec'], hoy)
        if f is None or f > hoy:
            return None
        if f == hoy:
            return f, f, 'hoy'
        if f == hoy - dt.timedelta(days=1):
            return f, f, 'ayer'
        return f, f, 'el ' + H.fecha_dicha(f)
    return H.rango(dato.get('periodo') or 'hoy', hoy)


def _inicio_fila(b):
    try:
        return dt.datetime.strptime(b['i'], '%Y-%m-%d %H:%M:%S')
    except Exception:
        return None


def filas(reg, desde, hasta, franja=None):
    """Filas reales (sin las de la bitácora 'v' dichas por voz) entre dos fechas, opcionalmente solo de una franja
 del día (la noche llega hasta las 6:00 del día siguiente). Cada fila trae 'ini' (datetime) y 'tipo'."""
    fin = hasta + dt.timedelta(days=1) if franja == 'noche' else hasta
    out = []
    for b in reg.filas(desde, fin):
        if b.get('v'):
            continue
        ini = _inicio_fila(b)
        if ini is None:
            continue
        if franja:
            a, z = FRANJAS[franja]
            ok = False
            for base in (ini.date(), ini.date() - dt.timedelta(days=1)):
                h = (ini - dt.datetime.combine(base, dt.time())).total_seconds() / 3600.0
                if desde <= base <= hasta and a <= h < z:
                    ok = True
            if not ok:
                continue
        elif not (desde <= ini.date() <= hasta):
            continue
        b = dict(b, ini=ini, tipo=tipo_de(b, reg))
        out.append(b)
    return out


def tipo_de(b, reg=None):
    """'trabajo' | 'juego' | 'ocio'."""
    if b.get('c') != 'p':
        return 'trabajo'
    if b.get('k') == 'j':
        return 'juego'
    if b.get('k') == 'o':
        return 'ocio'
    extra = reg.juegos_extra() if reg is not None else ()
    a = str(b.get('a') or '')
    if H.es_juego_exe(a, extra):
        return 'juego'
    return 'ocio'


def _suma(fs, clave):
    r = {}
    for b in fs:
        k = clave(b)
        if k:
            r[k] = r.get(k, 0) + int(b.get('s', 0))
    return sorted(r.items(), key=lambda x: -x[1])


def _detalle(pares, maximo=3, minimo=60):
    p = [x for x in pares if x[1] >= minimo][:maximo]
    return H._lista_es(['%s %s' % (k, H.duracion(s)) for k, s in p]) if p else ''


def _hora(t):
    return '%s %d:%02d' % ('a la' if t.hour in (1, 13) else 'a las', t.hour, t.minute)


def _ocio_nombre(b):
    if b.get('w'):
        return b['w']
    a = str(b.get('a') or '')
    if a in NAVEGADORES:
        return 'el navegador'
    return _nombre_prog(a)


def _cuando_txt(cuando, franja):
    return (cuando + (' ' + FRANJA_DICHA[franja] if franja else '')).strip()


# ------------------------------------------------------------------ frases
def frase_juego(reg, dato, hoy):
    r = _rango(dato, hoy)
    if not r:
        return 'Ese día todavía no pasa.'
    d, h, cuando = r
    franja = dato.get('franja')
    fs = [b for b in filas(reg, d, h, franja) if b['tipo'] == 'juego']
    ct = _cuando_txt(cuando, franja)
    cosa = dato.get('cosa')
    if cosa:
        s = sum(int(b['s']) for b in fs if H.nombre_juego(b.get('a')) == cosa)
        if s < 60:
            return '%s no te vi jugar %s.' % (ct.capitalize(), cosa)
        return '%s jugaste %s a %s.' % (ct.capitalize(), H.duracion(s), cosa)
    total = sum(int(b['s']) for b in fs)
    if total < 60:
        return '%s no te vi jugar.' % ct.capitalize()
    pares = _suma(fs, lambda b: H.nombre_juego(b.get('a')))
    txt = '%s jugaste %s' % (ct.capitalize(), H.duracion(total))
    if len([x for x in pares if x[1] >= 60]) > 1:
        txt += ': ' + _detalle(pares, 4)
    elif pares:
        txt += ', a %s' % pares[0][0]
    return txt + '.'


def frase_app(reg, dato, hoy):
    r = _rango(dato, hoy)
    if not r:
        return 'Ese día todavía no pasa.'
    d, h, cuando = r
    franja = dato.get('franja')
    ct = _cuando_txt(cuando, franja).capitalize()
    cosa = dato['cosa']
    fs = filas(reg, d, h, franja)
    if cosa[0] == 'proyecto':
        s = sum(int(b['s']) for b in fs if b['tipo'] == 'trabajo' and b.get('p') == cosa[1])
        if s < 60:
            return '%s no registro tiempo en %s.' % (ct, cosa[1])
        return '%s le dedicaste %s a %s.' % (ct, H.duracion(s), cosa[1])
    if cosa[0] == 'pc':
        total = sum(int(b['s']) for b in fs)
        if total < 60:
            return '%s no te vi en el PC.' % ct
        por = dict(_suma(fs, lambda b: b['tipo']))
        partes = [('%s de trabajo' % H.duracion(por['trabajo'])) if por.get('trabajo', 0) >= 60 else '',
                  ('%s jugando' % H.duracion(por['juego'])) if por.get('juego', 0) >= 60 else '',
                  ('%s de ocio' % H.duracion(por['ocio'])) if por.get('ocio', 0) >= 60 else '']
        partes = [x for x in partes if x]
        txt = '%s estuviste %s frente al PC' % (ct, H.duracion(total))
        return txt + (': ' + H._lista_es(partes) if len(partes) > 1 else '') + '.'
    if cosa[0] == 'juego':
        return frase_juego(reg, dict(dato, cosa=cosa[1]), hoy)
    if cosa[0] == 'sitio':
        s = sum(int(b['s']) for b in fs if b.get('w') == cosa[1])
        if s >= 60:
            return '%s estuviste en %s %s.' % (ct, cosa[1], H.duracion(s))
        sin = sum(int(b['s']) for b in fs if b['tipo'] == 'ocio' and not b.get('w')
                  and str(b.get('a') or '') in NAVEGADORES)
        if sin >= 60:
            return ('%s no tengo %s separado (lo anoto aparte desde el 11 de noviembre), pero en el navegador, por '
                    'ocio, estuviste %s.' % (ct, cosa[1], H.duracion(sin)))
        return '%s no te vi en %s.' % (ct, cosa[1])
    progs, nombre = cosa[1], cosa[2]
    mias = [b for b in fs if str(b.get('a') or '') in progs]
    total = sum(int(b['s']) for b in mias)
    if total < 60:
        return '%s no te vi en %s.' % (ct, nombre)
    txt = '%s estuviste en %s %s' % (ct, nombre, H.duracion(total))
    por = dict(_suma(mias, lambda b: b['tipo']))
    tr, oc = por.get('trabajo', 0), por.get('ocio', 0) + por.get('juego', 0)
    if tr >= 60 and oc >= 60:
        txt += ': %s de trabajo y %s de ocio' % (H.duracion(tr), H.duracion(oc))
        sitios = _suma([b for b in mias if b.get('w')], lambda b: b['w'])
        if sitios and sitios[0][1] >= 60:
            txt += ' (%s en %s)' % (H.duracion(sitios[0][1]), sitios[0][0])
    elif oc >= 60 and tr < 60:
        sitios = _suma([b for b in mias if b.get('w')], lambda b: b['w'])
        if sitios and sitios[0][1] >= 60 and nombre != sitios[0][0]:
            txt += ', casi todo por ocio (%s en %s)' % (H.duracion(sitios[0][1]), sitios[0][0])
    return txt + '.'


def _partes_dia(fs, solo_trabajo=False, con_programas=True):
    trabajo = [b for b in fs if b['tipo'] == 'trabajo']
    juego = [b for b in fs if b['tipo'] == 'juego']
    ocio = [b for b in fs if b['tipo'] == 'ocio']
    st = sum(int(b['s']) for b in trabajo)
    partes = []
    if st >= 60:
        proys = _suma(trabajo, lambda b: b.get('p'))
        con = [x for x in proys if x[0] != H.SIN]
        t = 'trabajaste %s' % H.duracion(st)
        if con:
            det = _detalle(con + [x for x in proys if x[0] == H.SIN and x[1] >= 60], 3)
            if det:
                t += ' (%s)' % det
        if con_programas:
            progs = [x[0] for x in _suma(trabajo, lambda b: _nombre_prog(b.get('a'))) if x[1] >= 120][:2]
            if progs:
                t += ', sobre todo en %s' % H._lista_es(progs)
        partes.append(t)
    if not solo_trabajo:
        sj = sum(int(b['s']) for b in juego)
        if sj >= 60:
            js = [x[0] for x in _suma(juego, lambda b: H.nombre_juego(b.get('a'))) if x[1] >= 60][:3]
            partes.append('jugaste %s%s' % (H.duracion(sj), (' (%s)' % H._lista_es(js)) if js else ''))
        so = sum(int(b['s']) for b in ocio)
        if so >= 60:
            os_ = [x[0] for x in _suma(ocio, _ocio_nombre) if x[1] >= 60][:3]
            partes.append('%s de ocio%s' % (H.duracion(so), (' (%s)' % H._lista_es(os_)) if os_ else ''))
    return partes, st


def frase_que_hice(reg, dato, hoy):
    r = _rango(dato, hoy)
    if not r:
        return 'Ese día todavía no pasa.'
    d, h, cuando = r
    franja = dato.get('franja')
    ct = _cuando_txt(cuando, franja).capitalize()
    fs = filas(reg, d, h, franja)
    solo = dato.get('solo_trabajo')
    partes, st = _partes_dia(fs, solo)
    if not partes:
        if solo:
            return '%s no te vi trabajando en el PC.' % ct
        return '%s no tengo nada anotado: o no estabas en el PC o el registro estaba apagado.' % ct
    txt = '%s %s' % (ct, H._lista_es(partes))
    if d == h and fs:
        usa = [b for b in fs if b['tipo'] == 'trabajo'] if solo else fs
        if usa:
            ini = min(b['ini'] for b in usa)
            fin = max(b['ini'] + dt.timedelta(seconds=int(b['s'])) for b in usa)
            if 1800 <= (fin - ini).total_seconds() <= 14 * 3600:    # un día entero no aporta ("de 0:08 a 0:08")
                txt += ', entre las %d:%02d y las %d:%02d' % (ini.hour, ini.minute, fin.hour, fin.minute)
    return txt + '.'


def _primero(fs):
    """Primera fila del día "despierto": desde las 5:00 (lo de la madrugada es la noche anterior); si no hay, la primera."""
    tarde = [b for b in fs if b['ini'].hour >= DIA_EMPIEZA]
    return min(tarde or fs, key=lambda b: b['ini'])


def frase_inicio_fin(reg, accion, dato, hoy, ahora=None):
    r = _rango(dato, hoy)
    if not r:
        return 'Ese día todavía no pasa.'
    d, h, cuando = r
    if d != h:                                       # "a qué hora empecé esta semana" = hoy
        d = h = hoy
        cuando = 'hoy'
    tipo = 'juego' if dato.get('juego') else 'trabajo'
    fs = [b for b in filas(reg, d, h + dt.timedelta(days=1)) if b['tipo'] == tipo]
    corte = dt.datetime.combine(d, dt.time(DIA_EMPIEZA))
    hoy_fs = [b for b in fs if b['ini'].date() == d]
    verbo = 'jugar' if tipo == 'juego' else 'trabajar'
    if not hoy_fs:
        return '%s no te vi %s en el PC.' % (cuando.capitalize(), 'jugando' if tipo == 'juego' else 'trabajando')
    # el fin: hasta las 5:00 del día siguiente (si trabajó hasta la 1 de la mañana, terminó "ayer" a la 1)
    fs = [b for b in fs if b['ini'].date() == d or b['ini'] < corte + dt.timedelta(days=1)]
    if accion == 'inicio':
        b = _primero(hoy_fs)
        lo = (H.nombre_juego(b.get('a')) if tipo == 'juego' else _nombre_prog(b.get('a')))
        return '%s empezaste a %s %s, con %s.' % (cuando.capitalize(), verbo, _hora(b['ini']), lo)
    b = max(fs, key=lambda b: b['ini'] + dt.timedelta(seconds=int(b['s'])))
    fin = b['ini'] + dt.timedelta(seconds=int(b['s']))
    abierto = reg.abierto
    if d == hoy and abierto and abierto.get('c') == ('t' if tipo == 'trabajo' else 'p') \
            and (ahora or 0) - abierto.get('f', 0) < 300 and tipo == 'trabajo':
        return 'Todavía no terminas: llevas %s %s hoy.' % (
            'trabajando' if tipo == 'trabajo' else 'jugando', H.duracion(sum(int(x['s']) for x in fs)))
    return '%s terminaste de %s %s%s.' % (cuando.capitalize(), verbo, _hora(fin),
                                          ' de la madrugada' if fin.date() > d else '')


def frase_resumen_dia(reg, dato, hoy):
    r = _rango(dato, hoy)
    if not r:
        return 'Ese día todavía no pasa.'
    d, h, cuando = r
    if d != h:
        return frase_que_hice(reg, dict(dato, franja=None, solo_trabajo=False), hoy)
    fs = filas(reg, d, h)
    if not fs:
        return 'Resumen de %s: no tengo nada anotado.' % cuando
    partes, st = _partes_dia(fs)
    txt = 'Resumen de %s' % cuando
    tr = [b for b in fs if b['tipo'] == 'trabajo']
    if tr:
        ini = _primero(tr)['ini']
        txt += ': empezaste a trabajar %s' % _hora(ini)
        txt += ' y ' + H._lista_es(partes) if partes else ''
    elif partes:
        txt += ': ' + H._lista_es(partes)
    extra = sum(int(b['s']) for b in reg.bloques(d, h) if b.get('c') == 't' and b.get('x'))
    txt += '.'
    if extra >= 60:
        txt += ' Del trabajo, %s fueron horas extra.' % H.duracion(extra)
    return txt


# ------------------------------------------------------------------ 04-12: "¿qué hice hoy?" con más que las horas
def dia_unico(accion, dato, hoy):
    """La fecha si la pregunta es de UN día entero ("¿qué hice hoy?", "resumen de mi día", "¿qué hice ayer?"), sin
 franja ni "solo trabajo"; si no, None (ahí solo van las horas, como antes)."""
    if accion not in ('que_hice', 'resumen_dia') or dato.get('franja') or dato.get('solo_trabajo'):
        return None
    r = _rango(dato, hoy)
    if not r or r[0] != r[1]:
        return None
    return r[0]


def _hora_corta(x):
    return 'a la una' if x.hour == 1 else 'a las %d' % x.hour


def frase_extras(reuniones=None, resumenes=None, canciones=None, partidas=None):
    """Frases cortas con lo que Claude YA guarda de ese día (0 tokens). reuniones = [(inicio, fin)] ya terminadas;
 resumenes = cuántas hizo Claude; canciones = [(titulo, artista)] que sonaron; partidas = {'v': n, 'd': n} del LoL.
 Lo que no hay no se dice."""
    out = []
    reus = sorted([r for r in reuniones or [] if r and isinstance(r[0], dt.datetime)], key=lambda r: r[0])
    if reus:
        n = len(reus)
        if n == 1:
            out.append('Tuviste una reunión, %s.' % _hora_corta(reus[0][0]))
        elif reus[0][0].hour == reus[-1][0].hour:
            out.append('Tuviste %d reuniones, %s.' % (n, _hora_corta(reus[0][0])))
        else:
            out.append('Tuviste %d reuniones, entre %s y %s.' % (n, _hora_corta(reus[0][0])[2:].strip(),
                                                                   _hora_corta(reus[-1][0])[2:].strip()))
    if resumenes:
        out.append('Te hice %s.' % ('un resumen' if resumenes == 1 else '%d resumenes' % resumenes))
    cs = [c for c in canciones or [] if c and c[0]]
    if cs:
        arts = {}
        for t, a in cs:
            for x in re.split(r'\s+(?:y|&|feat\.?|ft\.?|x)\s+|,\s*', str(a or '')):
                x = x.strip()
                if x:
                    arts[x] = arts.get(x, 0) + 1
        top = sorted(arts.items(), key=lambda x: (-x[1], x[0]))
        t = 'Sonaron %d canciones' % len(cs) if len(cs) > 1 else 'Sonó una canción'
        if top and top[0][1] >= 3 and len(cs) >= 5:
            t += ', sobre todo de %s' % top[0][0]
        out.append(t + '.')
    p = partidas or {}
    v, d = int(p.get('v') or 0), int(p.get('d') or 0)
    if v or d:
        partes = []
        if v:
            partes.append('ganaste %s' % ('una' if v == 1 else str(v)))
        if d:
            partes.append('perdiste %s' % ('una' if d == 1 else str(d)))
        out.append('En el LoL %s.' % ' y '.join(partes))
    return ' '.join(out)


def responder(reg, accion, dato, hoy, ahora=None):
    if accion == 'juego':
        return frase_juego(reg, dato, hoy)
    if accion == 'app':
        return frase_app(reg, dato, hoy)
    if accion == 'que_hice':
        return frase_que_hice(reg, dato, hoy)
    if accion in ('inicio', 'fin'):
        return frase_inicio_fin(reg, accion, dato, hoy, ahora)
    if accion == 'resumen_dia':
        return frase_resumen_dia(reg, dato, hoy)
    return ''
