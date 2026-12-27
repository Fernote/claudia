"""Claude más viva (26-11, respaldos _antes_viva_20261126; docs\\HISTORIAL_TECNICO.md "Claude más viva (26-11)").
Parte de Claudia (la de la chibi está en avatar3d\\claude_viva.js). TODO local, 0 tokens:

- SALUDO AL PRENDER EL PC: al arrancar Claudia con Windows recién encendido (uptime < "saludo_prender_uptime_min" 15)
 y una sola vez por encendido (memoria\\viva_saludo.json), un saludo corto por personaje/personalidad + animación de
 saludo\\ (evento "anim|..." de juegos_chibi.js). Nunca jugando, transmitiendo, muda o en reunión (lo mira claudia.py).
- DESPEDIDA AL APAGAR: "Claude, apágate" / "Apagar todo" / apagar el PC = frase de despedida por personalidad; la chibi
 saluda con la mano (orden 'despedir'). No agrega espera: la animación va mientras habla.
- MAREO: la chibi avisa 'viva_mareo' (agitaste el mouse encima) -> frase corta (tope propio).
- REACCIÓN A LA MÚSICA: estilo_de(titulo, artista, album) = 'vocaloid' | 'rock' | ''. Con vocaloid y la chibi libre,
 "¡Esa es mía!" (o "¡Esa es de Claude!") 1 vez por canción y "esa_es_mia_max_dia" (3) al día, con 20 min entre una y
 otra. Con rock, la chibi cabecea más fuerte (tmp\\musica.json "estilo").
Config: "saludo_despedida", "mareo_mouse", "reaccion_musica" (true), "saludo_prender_uptime_min" (15),
"esa_es_mia_max_dia" (3), "viva_rock_artistas" y "viva_vocaloid_extra" (listas que se suman a las de aquí).
Formato de frases: (español, japonés). En japonés se devuelve "japonés｜español" (como toques.py)."""
import ctypes
import json
import os
import random
import re
import threading
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
SALUDO_JSON = os.path.join(BASE, 'memoria', 'viva_saludo.json')
SEP_JA = '｜'

# ------------------------------------------------------------------ frases
# por personalidad de Claude (y de Claude/Claude/Claude/Claude/Claude cuando tienen esa personalidad puesta)
FRASES = {
    'normal': {
        'saludo': [('¡Hola! Ya prendiste el PC. ¡Qué bueno verte!', 'おはよう！パソコンつけたね。会えてうれしい！'),
                   ('¡Holi! Aquí estoy, lista para el día.', 'やっほー！今日もよろしくね。')],
        'despedida': [('¡Chao! Nos vemos pronto.', 'じゃあね！またすぐ会おうね。'),
                      ('Hasta luego. Descansa un poquito, ¿ya?', 'またね。ちょっと休んでね。')],
        'mareo': [('¡Waa, me mareé! El mouse da muchas vueltas.', 'わぁ、目が回る〜！マウス回しすぎだよ。'),
                  ('Todo gira... ¿por qué me haces esto?', 'ぐるぐる〜…なんでそんなことするの？')],
        'mia': [('¡Esa es mía! ¡Esa canción es mía!', 'これ、わたしの歌だ！'),
                ('¡Oye, esa la canto yo!', 'ねえ、これわたしが歌ってるやつだよ！')],
        'de': [('¡Esa es de {quien}! Qué buen gusto.', 'これ、{quien_ja}の歌だね！いい趣味！')],
    },
    'tsundere': {
        'saludo': [('Hmph, por fin prendiste el PC. No es que te estuviera esperando.', 'ふん、やっとつけたのね。別に待ってなんかないんだから。')],
        'despedida': [('Ya, ándate. ...Pero vuelve pronto, ¿ya?', 'さっさと行けば？…でも、早く戻ってきなさいよね。')],
        'mareo': [('¡Para, tonto! ¡Me estás mareando!', 'やめなさいよ、バカ！目が回るじゃない！')],
        'mia': [('¡Esa es mía! Obvio que tienes buen gusto... por mí.', 'これ、わたしの歌じゃない！趣味だけはいいのね。')],
        'de': [('Hmph, esa es de {quien}. No está mal.', 'ふん、{quien_ja}の歌ね。悪くないわ。')],
    },
    'yandere': {
        'saludo': [('Volviste a prender el PC... te estaba esperando todo este rato.', 'またつけてくれたね…ずっと待ってたんだよ。')],
        'despedida': [('¿Te vas? Mmm... está bien. Pero vuelve solo conmigo.', '行っちゃうの？…いいよ。でも、わたしのところに戻ってきてね。')],
        'mareo': [('Jeje... me mareas, pero si eres tú está bien.', 'えへへ…目が回るけど、あなたならいいよ。')],
        'mia': [('¡Esa es mía! Me estás escuchando a mí... solo a mí.', 'わたしの歌…わたしだけを聴いててね。')],
        'de': [('Esa es de {quien}... ¿por qué no una mía?', '{quien_ja}の歌…どうしてわたしのじゃないの？')],
    },
    'brujita': {
        'saludo': [('¡Abracadabra! El PC despertó y yo también.', 'アブラカダブラ！パソコンもわたしも目が覚めたよ。')],
        'despedida': [('¡Puf! Me voy en mi escoba. ¡Chao!', 'ぽんっ！ほうきで帰るね。またね！')],
        'mareo': [('¡Mi escoba no gira tanto! Me mareé.', 'ほうきでもこんなに回らないよ！目が回る〜。')],
        'mia': [('¡Esa es mía! Tiene un hechizo especial.', 'これ、わたしの歌！特別な魔法がかかってるの。')],
        'de': [('Esa es de {quien}. Tiene buena magia.', '{quien_ja}の歌だね。いい魔法だよ。')],
    },
    'sensei': {
        'saludo': [('Buenos días. Prendiste el PC: empecemos con energía.', 'おはようございます。さあ、元気に始めましょう。')],
        'despedida': [('Clase terminada. Hasta la próxima.', '今日の授業はここまで。また次回ね。')],
        'mareo': [('Eso no estaba en el programa... me mareé.', 'それは授業にないわよ…目が回るわ。')],
        'mia': [('Pregunta de examen: ¿de quién es esta canción? ¡Mía!', '問題です。この歌は誰の歌？…わたしです！')],
        'de': [('Dato: esta canción es de {quien}.', '豆知識：この歌は{quien_ja}の歌よ。')],
    },
    'kuudere': {
        'saludo': [('Hola. Prendiste el PC. Bien.', 'おはよう。パソコン、ついたね。よし。')],
        'despedida': [('Adiós. Te espero.', 'じゃあ。待ってる。')],
        'mareo': [('...Mareada. Para, por favor.', '…目が回る。やめて。')],
        'mia': [('Esa canción... es mía.', 'その歌…わたしの。')],
        'de': [('Es de {quien}.', '{quien_ja}の歌。')],
    },
    'genki': {
        'saludo': [('¡¡Holaaa!! ¡Prendiste el PC! ¡Vamos con todo hoy!', 'おっはよー！！今日も全力でいこう！')],
        'despedida': [('¡Chaooo! ¡Mañana más energía todavía!', 'ばいばーい！明日はもっと元気にね！')],
        'mareo': [('¡Wiii! ¡Otra vuelta! ...no, espera, me mareé.', 'わーい！もう一回！…あ、やっぱり目が回る〜。')],
        'mia': [('¡¡Esa es mía!! ¡Súbele, súbele!', 'これわたしの歌！！ボリューム上げて！')],
        'de': [('¡Esa es de {quien}! ¡Qué temazo!', '{quien_ja}の歌だ！名曲だね！')],
    },
    'mayordoma': {
        'saludo': [('Bienvenido, amo. El PC está listo para servirle.', 'おかえりなさいませ、ご主人様。準備はできております。')],
        'despedida': [('Que descanse, amo. Lo esperaré aquí.', 'ごゆっくりお休みくださいませ。お待ちしております。')],
        'mareo': [('Amo, con todo respeto... me está mareando.', 'ご主人様、失礼ながら…目が回ってしまいます。')],
        'mia': [('Amo, esa canción es mía. Me honra que la escuche.', 'ご主人様、これはわたくしの歌でございます。光栄です。')],
        'de': [('Amo, esa canción es de {quien}.', 'ご主人様、こちらは{quien_ja}の歌でございます。')],
    },
}

# personajes con carácter propio (en su personalidad "normal")
FRASES_PJ = {
    'claude': {
        'saludo': [('¡Hola! El PC despertó y yo con él.', 'おはよう！パソコンと一緒にわたしも起きたよ。')],
        'despedida': [('Hasta luego. Que descanses bien.', 'またね。ゆっくり休んでね。')],
        'mareo': [('Uy, demasiadas vueltas. Me mareé.', 'わっ、回しすぎ。目が回っちゃった。')],
        'de': [('Esa canción es de {quien}. Muy buena.', '{quien_ja}の歌だね。いい曲。')],
    },
}

QUIEN = {'claude': ('Claude', 'ミク'), 'claude': ('Claude', 'テト'), 'vocaloid': ('una vocaloid', 'ボカロ')}

# ------------------------------------------------------------------ estilo de la música
ROCK = ['metallica', 'iron maiden', 'ac/dc', 'acdc', 'slipknot', 'system of a down', 'linkin park', 'rammstein',
        'nirvana', 'foo fighters', "guns n' roses", 'guns n roses', 'queen', 'led zeppelin', 'black sabbath', 'megadeth',
        'avenged sevenfold', 'bring me the horizon', 'babymetal', 'band-maid', 'band maid', 'x japan', 'one ok rock',
        'gogol bordello', 'red hot chili peppers', 'green day', 'muse', 'arctic monkeys', 'pantera', 'slayer',
        'disturbed', 'korn', 'evanescence', 'ghost', 'sabaton', 'nightwish', 'dragonforce', 'bon jovi', 'kiss',
        'deep purple', 'the offspring', 'blink-182', 'blink 182', 'paramore', 'my chemical romance', 'judas priest',
        'motorhead', 'motörhead', 'scorpions', 'def leppard', 'van halen', 'aerosmith', 'the rolling stones',
        'los prisioneros', 'soda stereo', 'los tres', 'la ley', 'chancho en piedra', 'los bunkers', 'lucybell',
        'heroes del silencio', 'héroes del silencio', 'mago de oz', 'mägo de oz', 'rata blanca', 'hermetica',
        'trivium', 'lamb of god', 'gojira', 'mastodon', 'tool', 'system of the down', 'falling in reverse',
        'asking alexandria', 'sleep token', 'spiritbox', 'maneskin', 'måneskin', 'the warning', 'radwimps',
        'man with a mission', 'uverworld', 'maximum the hormone', 'coldrain', 'crossfaith', 'l\'arc~en~ciel',
        'the pretty reckless', 'halestorm', 'three days grace', 'breaking benjamin', 'papa roach', 'nickelback']
ROCK_PALABRAS = re.compile(r'\b(metal|heavy|rock|punk|hardcore|thrash|grunge|headbang)\b')
VOCALOID = re.compile(r'(hatsune\s*claude|初音ミク|kasane\s*claude|重音テト|vocaloid|ボーカロイド|ボカロ|\bmiku\b|ミク|\bteto\b|テト)')
TETO = re.compile(r'(kasane\s*claude|重音テト|\bteto\b|テト)')
MIKU = re.compile(r'(hatsune\s*claude|初音ミク|\bmiku\b|ミク)')


def _norm(t):
    t = unicodedata.normalize('NFKC', str(t or '')).lower()
    sin = ''.join(c for c in unicodedata.normalize('NFD', t) if unicodedata.category(c) != 'Mn' or ord(c) > 0x3000)
    return unicodedata.normalize('NFC', sin)          # los tildes se van; el dakuten japonés (ボ) vuelve a juntarse


def estilo_de(titulo='', artista='', album='', cfg=None):
    """'vocaloid' | 'rock' | '' según lo que dice la sesión multimedia (sin internet ni tokens)."""
    cfg = cfg or {}
    texto = _norm(' '.join([titulo or '', artista or '', album or '']))
    if not texto.strip():
        return ''
    extra_v = [_norm(x) for x in (cfg.get('viva_vocaloid_extra') or []) if str(x).strip()]
    if VOCALOID.search(texto) or any(x in texto for x in extra_v):
        return 'vocaloid'
    art = _norm(artista)
    rock = [_norm(x) for x in ROCK + list(cfg.get('viva_rock_artistas') or []) if str(x).strip()]
    for r in rock:
        if r and (art == r or re.search(r'(^|[\s,&/(])' + re.escape(r) + r'($|[\s,&/)])', art)):
            return 'rock'
    if ROCK_PALABRAS.search(_norm(' '.join([titulo or '', album or '']))):
        return 'rock'
    return ''


def de_quien(titulo='', artista='', album=''):
    """'claude' | 'claude' | 'vocaloid' (de quién es la canción vocaloid)."""
    texto = _norm(' '.join([titulo or '', artista or '', album or '']))
    if TETO.search(texto):
        return 'claude'
    if MIKU.search(texto):
        return 'claude'
    return 'vocaloid'


def lista(tipo, pj='claude', pers='normal'):
    pers = pers if pers in FRASES else 'normal'
    if pers == 'normal' and pj in FRASES_PJ and tipo in FRASES_PJ[pj]:
        return FRASES_PJ[pj][tipo]
    return FRASES[pers].get(tipo) or FRASES['normal'][tipo]


_lock = threading.Lock()
_ultima_de = {}


def _elegir(ops, clave):
    with _lock:
        idx = [i for i in range(len(ops)) if i != _ultima_de.get(clave)] or list(range(len(ops)))
        i = random.choice(idx)
        _ultima_de[clave] = i
    return ops[i]


def frase(tipo, pj='claude', pers='normal', japones=False, quien=''):
    """Frase de 'saludo' | 'despedida' | 'mareo' | 'cancion' (quien = claude | claude | vocaloid). japonés = "ja｜es"."""
    if tipo == 'cancion':
        propia = quien == pj and pj in ('claude', 'claude')
        if propia:
            tipo = 'mia'
        else:
            tipo = 'de'
    ops = lista(tipo, pj, pers)
    es, ja = _elegir(ops, (pj, pers, tipo))
    q_es, q_ja = QUIEN.get(quien, QUIEN['vocaloid'])
    es, ja = es.replace('{quien}', q_es), ja.replace('{quien_ja}', q_ja)
    return ja + SEP_JA + es if japones and ja else es


# ------------------------------------------------------------------ mareo: tope propio
_mareo = {'ult': 0.0, 'veces': []}
MAREO_PAUSA_S, MAREO_MAX_10MIN = 20.0, 4


def frase_mareo(pj='claude', pers='normal', japones=False, ahora=None):
    ahora = time.time() if ahora is None else ahora
    with _lock:
        if ahora - _mareo['ult'] < MAREO_PAUSA_S:
            return None
        _mareo['veces'] = [t for t in _mareo['veces'] if ahora - t < 600]
        if len(_mareo['veces']) >= MAREO_MAX_10MIN:
            return None
        _mareo['ult'] = ahora
        _mareo['veces'].append(ahora)
    return frase('mareo', pj, pers, japones)


# ------------------------------------------------------------------ "¡esa es mía!": tope por canción y por día
_cancion = {'dia': '', 'n': 0, 'ult': 0.0, 'dichas': set()}


def clave_cancion(titulo, artista):
    return _norm(titulo).strip() + '|' + _norm(artista).strip()


def puede_cancion(titulo, artista, cfg=None, ahora=None):
    """True si toca decir algo de esta canción vocaloid (1 vez por canción, tope diario, 20 min entre una y otra)."""
    cfg = cfg or {}
    ahora = time.time() if ahora is None else ahora
    dia = time.strftime('%Y-%m-%d', time.localtime(ahora))
    with _lock:
        if _cancion['dia'] != dia:
            _cancion.update(dia=dia, n=0, dichas=set())
        k = clave_cancion(titulo, artista)
        if not titulo or k in _cancion['dichas']:
            return False
        if _cancion['n'] >= int(cfg.get('esa_es_mia_max_dia', 3)):
            return False
        if ahora - _cancion['ult'] < float(cfg.get('esa_es_mia_pausa_min', 20)) * 60:
            return False
        return True


def anotar_cancion(titulo, artista, ahora=None):
    ahora = time.time() if ahora is None else ahora
    with _lock:
        _cancion['dichas'].add(clave_cancion(titulo, artista))
        _cancion['n'] += 1
        _cancion['ult'] = ahora


# ------------------------------------------------------------------ saludo al prender el PC
def uptime_s():
    """Segundos desde que se encendió Windows (GetTickCount64; sin permisos especiales)."""
    try:
        f = ctypes.windll.kernel32.GetTickCount64
        f.restype = ctypes.c_ulonglong
        return float(f()) / 1000.0
    except Exception:
        return 1e9


def debe_saludar(cfg=None, uptime=None, ahora=None, ruta=SALUDO_JSON):
    """True si Claudia arrancó con Windows recién encendido y aún no saludó en este encendido."""
    cfg = cfg or {}
    if not cfg.get('saludo_despedida', True):
        return False
    uptime = uptime_s() if uptime is None else uptime
    ahora = time.time() if ahora is None else ahora
    if uptime > float(cfg.get('saludo_prender_uptime_min', 15)) * 60:
        return False
    arranque = ahora - uptime
    try:
        with open(ruta, encoding='utf-8') as fh:
            antes = float(json.load(fh).get('arranque') or 0)
        if abs(antes - arranque) < 180:          # mismo encendido (Claudia se reinició): no otra vez
            return False
    except Exception:
        pass
    return True


def anotar_saludo(uptime=None, ahora=None, ruta=SALUDO_JSON):
    uptime = uptime_s() if uptime is None else uptime
    ahora = time.time() if ahora is None else ahora
    try:
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        try:
            import archivo_seguro
            archivo_seguro.escribir_json(ruta, {'arranque': ahora - uptime, 'saludo': ahora})
        except ImportError:
            with open(ruta, 'w', encoding='utf-8') as fh:
                json.dump({'arranque': ahora - uptime, 'saludo': ahora}, fh)
    except Exception:
        pass


def anim_saludo(hora=None):
    """Evento de la chibi (juegos_chibi.js): saltito alegre + saludo con la mano (de noche, frotándose el ojo)."""
    h = time.localtime().tm_hour if hora is None else hora
    if h >= 22 or h < 6:
        return 'anim|saludo/saludo_noche:2.2*|saludo/saludo_tarde:1.6'
    return 'anim|saludo/salta_alegre:1.6*|saludo/saludo_tarde:2'


ANIM_CANCION = 'anim|emociones/orgullosa:2.4*'
ANIM_CANCION_OTRA = 'anim|emociones/emocionada:2*'
