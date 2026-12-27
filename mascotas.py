"""Mascotas de Claude (11-11, respaldos _antes_mascotas_20261111; docs\\HISTORIAL_TECNICO.md "Mascotas de Claude").

Solo la chibi (avatar3d\\mascotas.js): a veces aparece junto a ella una mascota chica (gatito o puerro con carita; con
Claude un murcielaguito, con Claude un dragoncito), entra caminando, se sienta o juega y se va. Aquí, SIN tokens:
 - estado_avatar(): lo que va en estado_vivo "mascotas" ({} = apagadas; {"pausa": true} jugando o transmitiendo).
 - pedido_voz(n): "Claude, ¿dónde está tu gatito?" (la llama), "no saques a tus mascotas" (apaga), "saca a tus
 mascotas" (enciende).
 - frase(tipo, pj, pers, ja): lo que dice el personaje cuando le haces clic a la mascota (con tope, como toques.py).
Config: "mascotas" (true), "mascotas_cada_min" (45: una visita cada ~30-60 min), "mascotas_dur_s" (90).
Sonido corto opcional: sonidos\\mascotas\\<tipo>.mp3|wav|ogg (si no hay, ninguno)."""
import os
import random
import re
import threading
import time

BASE = os.path.dirname(os.path.abspath(__file__))
TIPOS = ('gato', 'puerro', 'murcielago', 'dragon', 'gatito', 'conejo', 'zorro', 'pajaro')   # 25-11: + simples (ComfyUI)
SIMPLES = ('gatito', 'conejo', 'zorro', 'pajaro')        # una pose por variante; salen con cualquier personaje
DE_PERSONAJE = {'claude': ('gato', 'puerro'), 'claude': ('dragon', 'gato'), 'claude': ('murcielago', 'gato'),
                'claude': ('gato',)}     # 25-11: + Claude
NOMBRE = {'gato': ('gatito', '子猫ちゃん'), 'puerro': ('puerrito', 'ネギちゃん'),
          'murcielago': ('murcielaguito', 'コウモリちゃん'), 'dragon': ('dragoncito', 'ちびドラゴン'),
          'gatito': ('michi', 'にゃんこ'), 'conejo': ('conejito', 'うさぎちゃん'), 'zorro': ('zorrito', '子ぎつねちゃん'),
          'pajaro': ('pajarito', '小鳥ちゃん')}     # 25-11 (_antes_fondos)
PAUSA_S = 8.0
MAX_10MIN = 6
SEP_JA = '｜'
LLAMADA = {'t': 0.0, 'tipo': ''}         # la última vez que la llamaste por voz (la chibi la ve en estado_vivo)

# ------------------------------------------------------------------ frases al hacerle clic ({n} = nombre de la mascota)
FRASES = {
    'normal': [('¡Jeje, le gustó! Mi {n} es lo más lindo.', 'えへへ、喜んでる！うちの{nj}、かわいいでしょ。'),
               ('¡Oye, no lo asustes! Bueno... sí le gusta.', 'こら、びっくりさせないで！…でも、うれしそう。'),
               ('¡Mira cómo salta mi {n}!', '見て、{nj}がぴょんってした！')],
    'tsundere': [('¡N-no toques a mi {n} sin permiso! ...bueno, le gustó.', 'か、勝手に{nj}に触らないでよ！…喜んでるけど。'),
                 ('Hmph. Solo te deja porque yo estoy aquí.', 'ふん。私がいるから、触らせてあげてるだけなんだから。')],
    'yandere': [('Jeje~ mi {n} también te quiere. Pero yo más.', 'うふふ、{nj}もあなたが好きだって。でも私の方がもっと好き。'),
                ('Acarícialo... pero después me toca a mí~', 'なでてあげて…でも次は私の番だよ。')],
    'kuudere': [('...Le gustó. Lo noto.', '…喜んでる。わかる。'),
                ('...Mi {n} aprueba tu clic.', '…{nj}、満足してる。')],
    'genki': [('¡Yay! ¡Mi {n} quiere jugar contigo!', 'やったー！{nj}が遊びたいって！'),
              ('¡Jaja, mira cómo salta! ¡Otra vez!', 'あはは、跳ねた跳ねた！もう一回！')],
    'mayordoma': [('El {n} de la casa le saluda, amo.', 'ご主人様、{nj}がご挨拶しております。'),
                  ('Con cuidado, por favor. Es muy delicado.', 'どうか、優しくしてあげてくださいませ。')],
    'sensei': [('Muy bien. Hoy aprendimos a saludar a mi {n}.', 'よくできました。今日は{nj}へのあいさつを学びましたね。'),
               ('Atención: el {n} también es parte de la clase.', 'はい、注目。{nj}もクラスの一員ですよ。')],
    'brujita': [('¡Mi {n} mágico te saluda! Jiji.', '魔法の{nj}が、ごあいさつだよ！ふふっ。'),
                ('Cuidado, que mi {n} también sabe hechizos~', '気をつけて、{nj}も魔法が使えるんだから。')],
}
FRASES_PJ = {
    'claude': [('Mi {n} es muy curioso, igual que yo.', 'クロードの{nj}は、わたしと同じで好奇心いっぱいなの。'),     # 25-11
               ('¡Le caes bien! Lo noté al tiro.', 'あなたのこと気に入ったみたい！すぐわかったよ。')],
}
# 25-11 (_antes_fondos): frases propias de cada mascota simple (se suman a las de la personalidad)
FRASES_TIPO = {
    'gatito': [('¡Mira, el {n} quiere cariño!', '見て、{nj}がなでてほしいって！'),
               ('Prrr... está ronroneando.', 'ゴロゴロ…のどを鳴らしてる。')],
    'conejo': [('¡Mira cómo mueve las orejitas!', '見て、耳がぴょこぴょこしてる！'),
               ('El {n} vino a saludar. ¡Salta, salta!', '{nj}があいさつに来たよ。ぴょんぴょん！')],
    'zorro': [('¡El {n} mueve la colita feliz!', '{nj}がしっぽをふりふりしてる！'),
              ('Shh, el {n} es tímido... pero le caes bien.', 'しー、{nj}は恥ずかしがり屋…でもあなたが好きみたい。')],
    'pajaro': [('¡Pío pío! El {n} te canta algo.', 'ピヨピヨ！{nj}が歌ってくれてる。'),
               ('El {n} vino volando a verte.', '{nj}が飛んで会いに来たよ。')],
}
LLAMAR = {
    'es': ['¡Ven, {n}! Aquí está.', '¡{N}, ven! Aquí viene.', '¡Ahí viene mi {n}!'],
    'ja': ['{nj}、おいで！ほら、来たよ。', '{nj}ー！こっちだよ。'],
}

_lock = threading.Lock()
_ultima = [0.0]
_dichas = []
_ultima_de = {}


def tipos_de(pj):
    return DE_PERSONAJE.get(str(pj or 'claude'), DE_PERSONAJE['claude'])


def _armar(par, tipo):
    n, nj = NOMBRE.get(tipo, NOMBRE['gato'])
    es, ja = par
    return es.replace('{n}', n).replace('{N}', n.capitalize()), ja.replace('{nj}', nj)


def lista(tipo, pj='claude', pers='normal'):
    pj, pers = str(pj or 'claude'), str(pers or 'normal')
    if pers == 'normal' and pj in FRASES_PJ:
        ops = FRASES_PJ[pj]
    else:
        ops = FRASES.get(pers) or FRASES['normal']
    return [_armar(p, tipo) for p in list(ops) + FRASES_TIPO.get(tipo, [])]


def frase(tipo, pj='claude', pers='normal', japones=False, ahora=None, pausa=PAUSA_S, maximo=MAX_10MIN):
    """Texto a decir al hacerle clic a la mascota (o None si toca callar por el tope)."""
    if tipo not in TIPOS:
        return None
    ahora = time.time() if ahora is None else ahora
    with _lock:
        if ahora - _ultima[0] < pausa:
            return None
        _dichas[:] = [t for t in _dichas if ahora - t < 600]
        if len(_dichas) >= maximo:
            return None
        ops = lista(tipo, pj, pers)
        clave = (pj, pers)
        idx = [i for i in range(len(ops)) if i != _ultima_de.get(clave)] or list(range(len(ops)))
        i = random.choice(idx)
        _ultima_de[clave] = i
        _ultima[0] = ahora
        _dichas.append(ahora)
    es, ja = ops[i]
    return ja + SEP_JA + es if japones and ja else es


def reiniciar_tope():
    """Para las pruebas."""
    with _lock:
        _ultima[0] = 0.0
        _dichas.clear()
        _ultima_de.clear()


# ------------------------------------------------------------------ voz (frase ya normalizada: minúsculas, sin tildes)
_PRE = r'^(?:(?:oye|claude|claude|ya|ahora|porfa|por favor|mejor|y|a ver)\s+)*'
_SUF = r'(?:\s+(?:por favor|porfa|claude|claude|un rato|ahora|hoy|mas))*$'
_MASCOTA = (r'(?P<animal>gatit[oa]s?|gat[oa]s?|michis?|minin[oa]s?|puerrit[oa]s?|puerros?|negis?|cebollin(?:es)?|'
            r'murcielag(?:uit)?os?|dragon(?:cit)?(?:o|es|os)?|conej(?:it)?[oa]s?|zorr(?:it)?[oa]s?|'
            r'pajar(?:it)?[oa]s?|pollit[oa]s?|mascotas?)')     # 25-11: + conejito, zorrito, pajarito
RE_LLAMAR = re.compile(
    _PRE + r'(?:(?:y\s+)?donde (?:esta|estan|anda|andan|se metio|se metieron)|(?:llama|trae|saca|muestra(?:me)?|ensena(?:me)?)'
    r'(?:\s+a)?|quiero ver(?:\s+a)?|que venga|que vengan)\s+(?:tu|tus)\s+' + _MASCOTA + _SUF)
RE_APAGAR = re.compile(
    _PRE + r'(?:no (?:saques|muestres|traigas|pongas)(?:\s+mas)?|deja de (?:sacar|mostrar|traer)|guarda|esconde|quita|'
    r'apaga|desactiva|sin)(?:\s+a)?\s+(?:tus|las|tu|la)\s+' + _MASCOTA + _SUF)
RE_ENCENDER = re.compile(
    _PRE + r'(?:vuelve a (?:sacar|mostrar|traer)|saca|activa|enciende|prende|pon)(?:\s+a)?\s+(?:tus|las)\s+mascotas'
    r'(?:\s+de nuevo|\s+otra vez)?' + _SUF)


def _tipo_de(animal, pj):
    a = animal or ''
    if a.startswith(('gat', 'michi', 'minin')):
        return 'gato'
    if a.startswith(('puerr', 'negi', 'cebollin')):
        return 'puerro'
    if a.startswith('murcielag'):
        return 'murcielago'
    if a.startswith('dragon'):
        return 'dragon'
    if a.startswith('conej'):
        return 'conejo'
    if a.startswith('zorr'):
        return 'zorro'
    if a.startswith(('pajar', 'pollit')):
        return 'pajaro'
    return tipos_de(pj)[0]                        # "mascota": la suya


def pedido_voz(n, pj='claude'):
    """(que, tipo) con que = 'llamar' | 'apagar' | 'encender', o None. n = frase YA normalizada."""
    t = re.sub(r'\s+', ' ', str(n or '')).strip()
    if not t:
        return None
    m = RE_APAGAR.match(t)
    if m:
        return 'apagar', None
    if RE_ENCENDER.match(t):
        return 'encender', None
    m = RE_LLAMAR.match(t)
    if m:
        a = m.group('animal')
        if a.startswith('mascotas') and not t.startswith(('donde', 'y donde')) and re.search(r'\b(saca|trae)\b', t):
            return 'encender', None               # "saca a tus mascotas" = encender (y que salga una)
        return 'llamar', _tipo_de(a, pj)
    return None


def frase_llamar(tipo, japones=False):
    n, nj = NOMBRE.get(tipo, NOMBRE['gato'])
    if japones:
        ja = random.choice(LLAMAR['ja']).replace('{nj}', nj)
        es = random.choice(LLAMAR['es']).replace('{n}', n).replace('{N}', n.capitalize())
        return ja + SEP_JA + es
    return random.choice(LLAMAR['es']).replace('{n}', n).replace('{N}', n.capitalize())


def llamar(tipo, ahora=None):
    LLAMADA['t'] = round(time.time() if ahora is None else ahora, 3)
    LLAMADA['tipo'] = tipo if tipo in TIPOS else ''


# ------------------------------------------------------------------ estado_vivo "mascotas"
_SON = {'t': 0.0, 'v': {}}


def sonidos():
    """{tipo: ruta} de sonidos\\mascotas\\<tipo>.(mp3|wav|ogg) que existan (se mira cada 60 s)."""
    ahora = time.time()
    if ahora - _SON['t'] > 60:
        _SON['t'] = ahora
        d = {}
        for t in TIPOS:
            for ext in ('mp3', 'wav', 'ogg'):
                r = os.path.join(BASE, 'sonidos', 'mascotas', '%s.%s' % (t, ext))
                if os.path.isfile(r):
                    d[t] = r
                    break
        _SON['v'] = d
    return _SON['v']


def estado_avatar(cfg, juego=False, trans=False, voz='', ahora=None):
    """{} = sin mascotas (apagadas y sin llamada); {"pausa": true} jugando/transmitiendo; si no,
 {"cada_min", "dur_s", "son"?, "llamar"?, "tipo"?, "apagadas"? (solo sale si la llamas)}."""
    ahora = time.time() if ahora is None else ahora
    llamada = LLAMADA['t'] and ahora - LLAMADA['t'] < 60
    activas = bool(cfg.get('mascotas', True))
    if not activas and not llamada:
        return {}
    if juego or trans:
        return {'pausa': True}
    try:
        cada = max(5, min(600, int(cfg.get('mascotas_cada_min', 45) or 45)))
    except (TypeError, ValueError):
        cada = 45
    try:
        dur = max(30, min(300, int(cfg.get('mascotas_dur_s', 90) or 90)))
    except (TypeError, ValueError):
        dur = 90
    d = {'cada_min': cada, 'dur_s': dur}
    son = sonidos() if voz != 'texto' else {}
    if son:
        d['son'] = son
    if not activas:
        d['apagadas'] = True
    if llamada:
        d['llamar'] = LLAMADA['t']
        if LLAMADA['tipo']:
            d['tipo'] = LLAMADA['tipo']
    return d
