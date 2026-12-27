"""¿Cómo digo esto en keigo? (12-11, idea 14). Local y 0 tokens; solo si no lo encuentra, 1 Haiku con un pedido corto.

"Claude, ¿cómo digo 'voy mañana' en keigo?" -> 明日（みょうにち）参ります (humilde: eres tú el que va) + la forma
 respetuosa si va otro (いらっしゃいます) + 1 frase de explicación.
"pásalo a formal: wakatta" / "¿cómo se dice wakatta en keigo?" -> かしこまりました / 承知しました.

Tabla local: VERBOS (casual -> sonkeigo / kenjougo / teineigo, con sus formas en español para saber quién hace la
acción), PALABRAS (tiempo y cortesía: mañana -> 明日 myōnichi, hoy -> 本日...) y EXPRESIONES (frases de trabajo:
wakatta -> kashikomarimashita...). Base extra: las palabras formales de palabra_dia.json (columna "formal" y el
"casual: ..." de su significado).

Lo usa funciones_dia.py (_keigo). Config "keigo" (true) y "keigo_haiku" (true: 1 Haiku si la tabla no alcanza).
"""
import json
import os
import re
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))

EXPLICA = {
    'son': 'Sonkeigo es la forma respetuosa: sube al otro, se usa cuando la acción la hace él.',
    'ken': 'Kenjougo es la forma humilde: te bajas tú, se usa cuando la acción la haces tú o tu empresa.',
    'tei': 'Teineigo es lo educado de siempre, con desu y masu.',
}
FRASE_NO_SE = 'No tengo esa en mi tabla de keigo.'
FRASE_APAGADA = 'La ayuda de keigo está apagada en la configuración.'

# casual (kanji, kana, romaji), español (yo / otro / sin persona), sonkeigo, kenjougo, teineigo (formas -masu)
# son/ken = (japonés para el globo, japonés para la voz, romaji)
VERBOS = [
    {'c': ('行く', 'いく', 'iku'), 'formas_ja': ['行きます', '行った', '行って', 'いきます', 'いった', 'いって'],
     'ro': ['iku', 'ikimasu', 'itta', 'itte'],
     'yo': ['voy', 'iba', 'fui', 'ire', 'vamos', 'iremos', 'fuimos'], 'otro': ['va', 'vas', 'van', 'ira', 'fue', 'iran'],
     'inf': ['ir'], 'es': 'ir',
     'son': ('いらっしゃいます', 'いらっしゃいます', 'irasshaimasu'), 'ken': ('参ります', 'まいります', 'mairimasu'),
     'ken2': ('伺います', 'うかがいます', 'ukagaimasu', 'si vas a la casa u oficina de alguien'),
     'tei': ('行きます', 'いきます', 'ikimasu')},
    {'c': ('来る', 'くる', 'kuru'), 'formas_ja': ['来ます', '来た', '来て', 'きます', 'きた', 'きて'],
     'ro': ['kuru', 'kimasu', 'kita', 'kite'],
     'yo': ['vengo', 'vine', 'vendre', 'venimos', 'vinimos'], 'otro': ['viene', 'vienes', 'vienen', 'vino', 'vendra'],
     'inf': ['venir'], 'es': 'venir',
     'son': ('いらっしゃいます', 'いらっしゃいます', 'irasshaimasu'), 'ken': ('参ります', 'まいります', 'mairimasu'),
     'son2': ('お越しになります', 'おこしになります', 'okoshi ni narimasu', 'más respetuoso todavía'),
     'tei': ('来ます', 'きます', 'kimasu')},
    {'c': ('いる', 'いる', 'iru'), 'formas_ja': ['います', 'いた', 'いて'], 'ro': ['iru', 'imasu', 'ita'],
     'yo': ['estoy', 'estaba', 'estare', 'estamos'], 'otro': ['esta', 'estas', 'estan', 'estara'],
     'inf': ['estar'], 'es': 'estar',
     'son': ('いらっしゃいます', 'いらっしゃいます', 'irasshaimasu'), 'ken': ('おります', 'おります', 'orimasu'),
     'tei': ('います', 'います', 'imasu')},
    {'c': ('言う', 'いう', 'iu'), 'formas_ja': ['言います', '言った', '言って', 'いいます', 'いった'],
     'ro': ['iu', 'iimasu', 'itta'],
     'yo': ['digo', 'dije', 'dire', 'decimos', 'me llamo'], 'otro': ['dice', 'dices', 'dicen', 'dijo', 'se llama'],
     'inf': ['decir', 'llamarse'], 'es': 'decir',
     'son': ('おっしゃいます', 'おっしゃいます', 'osshaimasu'), 'ken': ('申します', 'もうします', 'moushimasu'),
     'ken2': ('申し上げます', 'もうしあげます', 'moushiagemasu', 'más humilde, para algo importante'),
     'tei': ('言います', 'いいます', 'iimasu')},
    {'c': ('見る', 'みる', 'miru'), 'formas_ja': ['見ます', '見た', '見て', 'みます', 'みた', 'みて'],
     'ro': ['miru', 'mimasu', 'mita', 'mite'],
     'yo': ['veo', 'vi', 'vere', 'miro', 'mire', 'reviso', 'revise', 'vemos'],
     'otro': ['ve', 'ves', 'ven', 'vio', 'mira', 'revisa', 'vera'],
     'inf': ['ver', 'mirar', 'revisar'], 'es': 'ver',
     'son': ('ご覧になります', 'ごらんになります', 'goran ni narimasu'), 'ken': ('拝見します', 'はいけんします', 'haiken shimasu'),
     'tei': ('見ます', 'みます', 'mimasu')},
    {'c': ('する', 'する', 'suru'), 'formas_ja': ['します', 'した', 'して'], 'ro': ['suru', 'shimasu', 'shita', 'shite'],
     'yo': ['hago', 'hice', 'hare', 'hacemos'], 'otro': ['hace', 'haces', 'hacen', 'hizo', 'hara'],
     'inf': ['hacer'], 'es': 'hacer',
     'son': ('なさいます', 'なさいます', 'nasaimasu'), 'ken': ('いたします', 'いたします', 'itashimasu'),
     'tei': ('します', 'します', 'shimasu')},
    {'c': ('食べる', 'たべる', 'taberu'), 'formas_ja': ['食べます', '食べた', '食べて', '飲む', '飲みます', '飲んだ'],
     'ro': ['taberu', 'tabemasu', 'tabeta', 'nomu', 'nomimasu', 'nonda'],
     'yo': ['como', 'comi', 'comere', 'bebo', 'tomo', 'comemos'],
     'otro': ['come', 'comes', 'comen', 'comio', 'bebe', 'toma'],
     'inf': ['comer', 'beber', 'tomar'], 'es': 'comer o beber',
     'son': ('召し上がります', 'めしあがります', 'meshiagarimasu'), 'ken': ('いただきます', 'いただきます', 'itadakimasu'),
     'tei': ('食べます', 'たべます', 'tabemasu')},
    {'c': ('知っている', 'しっている', 'shitte iru'), 'formas_ja': ['知ってる', '知ってます', '知っています', '知る', 'しってる'],
     'ro': ['shitteiru', 'shitteru', 'shiru', 'shitteimasu'],
     'yo': ['se', 'conozco', 'sabia'], 'otro': ['sabe', 'sabes', 'conoce', 'conoces', 'saben'],
     'inf': ['saber', 'conocer'], 'es': 'saber',
     'son': ('ご存じです', 'ごぞんじです', 'gozonji desu'), 'ken': ('存じております', 'ぞんじております', 'zonjite orimasu'),
     'tei': ('知っています', 'しっています', 'shitte imasu')},
    {'c': ('会う', 'あう', 'au'), 'formas_ja': ['会います', '会った', '会って', 'あいます'], 'ro': ['au', 'aimasu', 'atta', 'atte'],
     'yo': ['veo a', 'me junto', 'me reuno', 'conoci', 'nos vemos'], 'otro': ['se junta', 'se reune'],
     'inf': ['juntarse', 'reunirse', 'ver a alguien', 'conocer a'], 'es': 'ver a alguien',
     'son': ('お会いになります', 'おあいになります', 'oai ni narimasu'), 'ken': ('お目にかかります', 'おめにかかります', 'ome ni kakarimasu'),
     'tei': ('会います', 'あいます', 'aimasu')},
    {'c': ('聞く', 'きく', 'kiku'), 'formas_ja': ['聞きます', '聞いた', '聞いて', 'ききます'], 'ro': ['kiku', 'kikimasu', 'kiita', 'kiite'],
     'yo': ['pregunto', 'pregunte', 'escucho', 'oigo', 'preguntare'], 'otro': ['pregunta', 'preguntas', 'escucha', 'escuchas'],
     'inf': ['preguntar', 'escuchar', 'oir'], 'es': 'preguntar o escuchar',
     'son': ('お聞きになります', 'おききになります', 'okiki ni narimasu'), 'ken': ('伺います', 'うかがいます', 'ukagaimasu'),
     'ken2': ('承ります', 'うけたまわります', 'uketamawarimasu', 'al recibir un encargo'),
     'tei': ('聞きます', 'ききます', 'kikimasu')},
    {'c': ('あげる', 'あげる', 'ageru'), 'formas_ja': ['あげます', 'あげた', 'あげて'], 'ro': ['ageru', 'agemasu', 'ageta'],
     'yo': ['doy', 'di', 'dare', 'regalo', 'le doy', 'le di', 'te doy'], 'otro': [],
     'inf': ['dar', 'regalar'], 'es': 'dar',
     'son': ('お与えになります', 'おあたえになります', 'oatae ni narimasu'), 'ken': ('差し上げます', 'さしあげます', 'sashiagemasu'),
     'tei': ('あげます', 'あげます', 'agemasu')},
    {'c': ('もらう', 'もらう', 'morau'), 'formas_ja': ['もらいます', 'もらった', 'もらって'], 'ro': ['morau', 'moraimasu', 'moratta'],
     'yo': ['recibo', 'recibi', 'recibire', 'me dan', 'me dieron'], 'otro': [],
     'inf': ['recibir'], 'es': 'recibir',
     'son': ('お受け取りになります', 'おうけとりになります', 'ouketori ni narimasu'), 'ken': ('いただきます', 'いただきます', 'itadakimasu'),
     'ken2': ('頂戴します', 'ちょうだいします', 'choudai shimasu', 'más formal todavía'),
     'tei': ('もらいます', 'もらいます', 'moraimasu')},
    {'c': ('くれる', 'くれる', 'kureru'), 'formas_ja': ['くれます', 'くれた', 'くれて'], 'ro': ['kureru', 'kuremasu', 'kureta'],
     'yo': [], 'otro': ['me da', 'me dio', 'me das', 'me diste', 'me regala', 'me regalo'],
     'inf': ['darme'], 'es': 'darme',
     'son': ('くださいます', 'くださいます', 'kudasaimasu'), 'ken': None,
     'tei': ('くれます', 'くれます', 'kuremasu')},
    {'c': ('寝る', 'ねる', 'neru'), 'formas_ja': ['寝ます', '寝た', '寝て', 'ねます'], 'ro': ['neru', 'nemasu', 'neta'],
     'yo': ['duermo', 'dormi', 'me acuesto'], 'otro': ['duerme', 'duermes', 'se acuesta', 'descansa'],
     'inf': ['dormir', 'descansar', 'acostarse'], 'es': 'dormir',
     'son': ('お休みになります', 'おやすみになります', 'oyasumi ni narimasu'), 'ken': None,
     'tei': ('寝ます', 'ねます', 'nemasu')},
    {'c': ('帰る', 'かえる', 'kaeru'), 'formas_ja': ['帰ります', '帰った', '帰って', 'かえります'], 'ro': ['kaeru', 'kaerimasu', 'kaetta'],
     'yo': ['me voy', 'vuelvo', 'regreso', 'me retiro'], 'otro': ['se va', 'vuelve', 'regresa', 'se retira'],
     'inf': ['volver', 'regresar', 'irse', 'retirarse'], 'es': 'volver o irse',
     'son': ('お帰りになります', 'おかえりになります', 'okaeri ni narimasu'), 'ken': ('失礼いたします', 'しつれいいたします', 'shitsurei itashimasu'),
     'tei': ('帰ります', 'かえります', 'kaerimasu')},
    {'c': ('読む', 'よむ', 'yomu'), 'formas_ja': ['読みます', '読んだ', '読んで'], 'ro': ['yomu', 'yomimasu', 'yonda'],
     'yo': ['leo', 'lei', 'leere'], 'otro': ['lee', 'lees', 'leen', 'leyo'], 'inf': ['leer'], 'es': 'leer',
     'son': ('お読みになります', 'およみになります', 'oyomi ni narimasu'), 'ken': ('拝読します', 'はいどくします', 'haidoku shimasu'),
     'tei': ('読みます', 'よみます', 'yomimasu')},
    {'c': ('思う', 'おもう', 'omou'), 'formas_ja': ['思います', '思った', '思って'], 'ro': ['omou', 'omoimasu', 'omotta'],
     'yo': ['pienso', 'creo', 'pense', 'crei'], 'otro': ['piensa', 'piensas', 'cree', 'crees'],
     'inf': ['pensar', 'creer'], 'es': 'pensar',
     'son': ('お思いになります', 'おおもいになります', 'oomoi ni narimasu'), 'ken': ('存じます', 'ぞんじます', 'zonjimasu'),
     'tei': ('思います', 'おもいます', 'omoimasu')},
    {'c': ('借りる', 'かりる', 'kariru'), 'formas_ja': ['借ります', '借りた', '借りて'], 'ro': ['kariru', 'karimasu', 'karita'],
     'yo': ['pido prestado', 'tomo prestado', 'me prestas', 'me presta'], 'otro': [],
     'inf': ['pedir prestado', 'tomar prestado'], 'es': 'pedir prestado',
     'son': ('お借りになります', 'おかりになります', 'okari ni narimasu'), 'ken': ('拝借します', 'はいしゃくします', 'haishaku shimasu'),
     'tei': ('借ります', 'かります', 'karimasu')},
    {'c': ('待つ', 'まつ', 'matsu'), 'formas_ja': ['待ちます', '待った', '待って'], 'ro': ['matsu', 'machimasu', 'matta', 'matte'],
     'yo': ['espero', 'esperare', 'te espero', 'lo espero', 'la espero', 'esperamos'],
     'otro': ['espera', 'esperas', 'esperan'], 'inf': ['esperar'], 'es': 'esperar',
     'son': ('お待ちになります', 'おまちになります', 'omachi ni narimasu'), 'ken': ('お待ちしております', 'おまちしております', 'omachi shite orimasu'),
     'tei': ('待ちます', 'まちます', 'machimasu')},
    {'c': ('ある', 'ある', 'aru'), 'formas_ja': ['あります', 'あった'], 'ro': ['aru', 'arimasu'],
     'yo': ['tengo', 'tenemos'], 'otro': ['hay'], 'inf': ['haber', 'tener'], 'es': 'haber o tener',
     'son': None, 'ken': None, 'tei': ('あります', 'あります', 'arimasu'),
     'cort': ('ございます', 'ございます', 'gozaimasu')},
]

# palabras que cambian en lenguaje formal (español -> (japonés del globo, voz, romaji))
PALABRAS = [
    (('manana',), ('明日（みょうにち）', 'みょうにち', 'myōnichi')),
    (('hoy',), ('本日', 'ほんじつ', 'honjitsu')),
    (('ayer',), ('昨日（さくじつ）', 'さくじつ', 'sakujitsu')),
    (('ahora', 'ahorita', 'en este momento'), ('ただいま', 'ただいま', 'tadaima')),
    (('despues', 'mas tarde', 'luego'), ('後ほど', 'のちほど', 'nochihodo')),
    (('hace un rato', 'recien'), ('先ほど', 'さきほど', 'sakihodo')),
    (('un poco', 'un momento', 'un ratito'), ('少々', 'しょうしょう', 'shōshō')),
    (('a su oficina', 'a su empresa', 'a su casa'), ('そちらに', 'そちらに', 'sochira ni')),
    (('aqui', 'aca'), ('こちらに', 'こちらに', 'kochira ni')),
]

# expresiones enteras: claves (japonés casual, romaji, español) -> [(japonés, voz, romaji, nota)]
EXPRESIONES = [
    (['分かった', 'わかった', 'わかりました', '了解', 'りょうかい'], ['wakatta', 'wakarimashita', 'ryokai', 'ryoukai'],
     ['entendido', 'entendi', 'ya entendi', 'de acuerdo', 'ok', 'vale', 'listo'],
     [('かしこまりました', 'かしこまりました', 'kashikomarimashita', 'a un cliente o a tu jefe'),
      ('承知しました', 'しょうちしました', 'shōchi shimashita', 'en el trabajo, entre colegas o con el jefe')]),
    (['ごめん', 'ごめんなさい', 'すみません', 'すまん'], ['gomen', 'gomennasai', 'sumimasen', 'suman'],
     ['perdon', 'lo siento', 'disculpa', 'disculpe', 'perdoname'],
     [('申し訳ございません', 'もうしわけございません', 'mōshiwake gozaimasen', 'para pedir disculpas en serio'),
      ('失礼しました', 'しつれいしました', 'shitsurei shimashita', 'por un error chico')]),
    (['ありがとう', 'どうも'], ['arigatou', 'arigato', 'domo', 'doumo'], ['gracias', 'muchas gracias'],
     [('誠にありがとうございます', 'まことにありがとうございます', 'makoto ni arigatō gozaimasu', 'muy formal'),
      ('ありがとうございます', 'ありがとうございます', 'arigatō gozaimasu', 'lo educado de siempre')]),
    (['ちょっと待って', '待って', 'ちょっとまって'], ['chottomatte', 'matte'], ['espera', 'espera un momento',
                                                                          'espera un poco', 'un momento'],
     [('少々お待ちください', 'しょうしょうおまちください', 'shōshō omachi kudasai', 'pedirle a alguien que espere')]),
    (['いい', 'いい？', 'いいですか'], ['ii', 'iidesuka'], ['esta bien', 'se puede', 'puedo'],
     [('よろしいでしょうか', 'よろしいでしょうか', 'yoroshii deshō ka', 'para pedir permiso')]),
    (['どう', 'どう？', 'どうですか'], ['dou', 'doudesuka'], ['que tal', 'como esta'],
     [('いかがでしょうか', 'いかがでしょうか', 'ikaga deshō ka', 'para preguntar qué le parece')]),
    (['誰', 'だれ', '誰ですか'], ['dare', 'daredesuka'], ['quien', 'quien es'],
     [('どちら様でしょうか', 'どちらさまでしょうか', 'dochira-sama deshō ka', 'al teléfono o en la puerta'),
      ('どなた', 'どなた', 'donata', 'quién, formal')]),
    (['どこ', 'どこですか'], ['doko', 'dokodesuka'], ['donde', 'donde esta'],
     [('どちらでしょうか', 'どちらでしょうか', 'dochira deshō ka', 'dónde, formal')]),
    (['知らない', 'しらない', '知りません'], ['shiranai', 'shirimasen'], ['no se', 'no lo se', 'no lo conozco'],
     [('存じません', 'ぞんじません', 'zonjimasen', 'humilde'),
      ('分かりかねます', 'わかりかねます', 'wakarikanemasu', 'no sabría decirle')]),
    (['できない', '無理', 'むり', 'できません'], ['dekinai', 'muri', 'dekimasen'], ['no puedo', 'no se puede', 'imposible'],
     [('いたしかねます', 'いたしかねます', 'itashikanemasu', 'no nos es posible, muy cortés')]),
    (['分からない', 'わからない', '分かりません'], ['wakaranai', 'wakannai', 'wakarimasen'], ['no entiendo', 'no se bien'],
     [('分かりかねます', 'わかりかねます', 'wakarikanemasu', 'no sabría decirle')]),
    (['お疲れ', 'おつかれ'], ['otsukare'], ['buen trabajo', 'que descanses'],
     [('お疲れ様です', 'おつかれさまです', 'otsukaresama desu', 'saludo entre compañeros de trabajo')]),
    (['じゃあね', 'じゃね', 'またね', 'バイバイ'], ['jaane', 'jane', 'matane', 'baibai'], ['chao', 'adios', 'nos vemos'],
     [('失礼いたします', 'しつれいいたします', 'shitsurei itashimasu', 'al irte o colgar'),
      ('お先に失礼します', 'おさきにしつれいします', 'osaki ni shitsurei shimasu', 'si te vas antes del trabajo')]),
    (['ある', 'あります'], ['aru', 'arimasu'], ['hay'], [('ございます', 'ございます', 'gozaimasu', 'hay, está')]),
    (['だ', 'です', 'そうだ', 'そうです'], ['da', 'desu', 'souda', 'soudesu'], ['es', 'asi es'],
     [('でございます', 'でございます', 'de gozaimasu', 'es, muy formal'),
      ('さようでございます', 'さようでございます', 'sayō de gozaimasu', 'así es, muy formal')]),
    (['会社', 'うちの会社'], ['kaisha', 'uchinokaisha'], ['empresa', 'mi empresa', 'nuestra empresa', 'su empresa'],
     [('弊社', 'へいしゃ', 'heisha', 'nuestra empresa, humilde'),
      ('御社', 'おんしゃ', 'onsha', 'su empresa, hablando (por escrito: 貴社 kisha)')]),
    (['俺', '僕', 'あたし', 'わたし'], ['ore', 'boku', 'atashi', 'watashi'], ['yo'],
     [('私（わたくし）', 'わたくし', 'watakushi', 'yo, muy formal')]),
    (['見て', '見てください'], ['mite'], ['mira', 'mire', 'revisa', 'revise'],
     [('ご覧ください', 'ごらんください', 'goran kudasai', 'pedirle que mire'),
      ('ご確認ください', 'ごかくにんください', 'gokakunin kudasai', 'pedirle que revise')]),
    (['座って', '座ってください'], ['suwatte'], ['sientate', 'sientese', 'toma asiento'],
     [('お掛けください', 'おかけください', 'okake kudasai', 'tome asiento')]),
    (['来て', '来てください'], ['kite'], ['ven', 'venga'],
     [('お越しください', 'おこしください', 'okoshi kudasai', 'venga, por favor')]),
    (['言って', '言ってください'], ['itte'], ['dime', 'digame'],
     [('おっしゃってください', 'おっしゃってください', 'osshatte kudasai', 'dígame, por favor')]),
    (['よろしく'], ['yoroshiku'], ['cuento contigo', 'mucho gusto'],
     [('よろしくお願いいたします', 'よろしくおねがいいたします', 'yoroshiku onegai itashimasu', 'cuento con usted')]),
    (['お願い', 'おねがい', '頼む', 'たのむ'], ['onegai', 'tanomu'], ['por favor', 'te lo pido'],
     [('何卒よろしくお願い申し上げます', 'なにとぞよろしくおねがいもうしあげます', 'nanitozo yoroshiku onegai mōshiagemasu',
       'se lo ruego, muy formal (cartas y mensajes)')]),
]

_SUFIJOS_ES = ('por favor', 'porfa', 'po', 'pues', 'ya')


def sin_tildes(t):
    t = unicodedata.normalize('NFD', str(t or ''))
    return ''.join(c for c in t if unicodedata.category(c) != 'Mn')


def normalizar(t):
    t = sin_tildes(str(t or '').lower())
    t = re.sub(r'[^a-z0-9ñ぀-ヿ㐀-鿿々ｦ-ﾟ ]+', ' ', t)
    t = re.sub(r'\s+', ' ', t).strip()
    return re.sub(r'^(?:oye |hey |ey )?(?:claude|claude|claudia|claude|claude)\b ?', '', t).strip()


def _nr(r):
    try:
        import ejemplos_ja
        return ejemplos_ja.norm_romaji(r)
    except Exception:
        return re.sub(r'[^a-z]', '', sin_tildes(r).lower())


def _ja_norm(t):
    return re.sub(r'[\s。、！？!?…ー〜～]+$', '', re.sub(r'\s+', '', str(t or ''))).rstrip('よねな')


# ------------------------------------------------------------------ voz
_DESTINO = (r'(?:keigo|sonkeigo|kenjou?go|lenguaje formal|japones formal|japones educado|forma formal|forma educada|'
            r'forma respetuosa|forma humilde|formal|educado|educada|respetuosa|humilde|teineigo)')
_COMO = re.compile(r'^(?:y )?(?:como|cual es la forma de) (?:digo|se dice|diria|se diria|deberia decir|le digo|se puede decir|'
                   r'puedo decir|decir|se diria de forma educada) (?P<w>.+?) (?:en|de forma|de manera|con) ' + _DESTINO
                   + r'(?: por favor)?$')
_PASA = re.compile(r'^(?:(?:me )?(?:puedes |podrias )?)?(?:pasa(?:lo|la|me)?|pon(?:lo|la|me)?|dilo|dila|di|convierte(?:lo|la)?|'
                   r'traduce(?:lo|la|me)?|cambia(?:lo|la)?) (?:esto )?(?:a|en) ' + _DESTINO + r'(?: (?:esto|lo siguiente))?'
                   r'(?: (?P<w>.+?))?$')
_PASA2 = re.compile(r'^(?:pasa|pon|di|convierte|traduce|cambia) (?P<w>.+?) (?:a|en) ' + _DESTINO + r'$')
_FORMA = re.compile(r'^(?:cual es |dime |dame )?(?:la )?(?:forma|version|manera) (?:formal|en keigo|respetuosa|humilde|educada|'
                    r'de keigo) de (?:decir )?(?P<w>.+?)$')
_SOLO = re.compile(r'^(?P<w>.+?) en keigo$')


def entender(t):
    """-> lo que hay que pasar a keigo (str) o None (solo mira). "dime una palabra en keigo" NO (palabra del día)."""
    n = normalizar(t)
    if not n or not re.search(r'keigo|formal|educad|respetuos|humilde|kenjo|teineigo', n):
        return None
    for rx in (_COMO, _PASA, _PASA2, _FORMA):
        m = rx.match(n)
        if m:
            w = (m.group('w') or '').strip()
            if rx is _PASA and not w:
                return None                               # "pásalo a keigo" sin nada: no hay qué pasar
            if re.search(r'\b(?:palabra|palabras|frase del dia|algo)\b', w):
                return None
            return w or None
    m = _SOLO.match(n)
    if m:
        w = m.group('w').strip()
        try:
            import ejemplos_ja
            ok = bool(re.search(r'[぀-ヿ㐀-鿿]', w)) or (ejemplos_ja.es_romaji(w) and len(w.split()) <= 3
                                                           and not any(p in ejemplos_ja._ES for p in w.split()))
        except Exception:
            ok = False
        return w if ok else None
    return None


# ------------------------------------------------------------------ buscar
def _de_palabra_dia(ruta=None):
    """Extra desde palabra_dia.json: romaji casual (de "casual: wakatta" en el significado) -> la palabra formal."""
    out = {}
    try:
        import palabra_dia
        for p in palabra_dia.banco(ruta):
            if not palabra_dia.es_formal(p):
                continue
            out.setdefault('=' + _nr(p.get('romaji', '')), p)      # la palabra formal misma ("itadaku")
            m = re.search(r'casual: ([^;()]+)', p.get('es', ''))
            if not m:
                continue
            for c in re.split(r',| o ', m.group(1)):
                c = c.strip().rstrip('.?')
                if c and len(c) <= 25:
                    out.setdefault(_nr(c), p)
    except Exception:
        pass
    return out


def buscar(texto):
    """-> dict con la respuesta local o None:
 {'tipo': 'verbo', 'v': VERBO, 'persona': 'yo'|'otro'|None, 'antes': [(ja, voz, ro)], 'es_frase': texto}
 {'tipo': 'expr', 'formas': [(ja, voz, ro, nota)]}
 {'tipo': 'palabra_dia', 'p': entrada de palabra_dia}"""
    w = str(texto or '').strip()
    if not w:
        return None
    try:
        import ejemplos_ja
    except Exception:
        ejemplos_ja = None
    tiene_ja = bool(re.search(r'[぀-ヿ㐀-鿿]', w))
    n = normalizar(w)
    for s in _SUFIJOS_ES:
        n = re.sub(r'\s' + s + r'$', '', n)
    jn = _ja_norm(w) if tiene_ja else ''
    rn = _nr(n) if (not tiene_ja and ejemplos_ja and ejemplos_ja.es_romaji(n)) else ''
    hira = ejemplos_ja.romaji_a_hira(n.replace(' ', '')) if rn else ''
    # 1) expresión entera
    for ja_c, ro_c, es_c, formas in EXPRESIONES:
        if (jn and (jn in ja_c or jn in [_ja_norm(x) for x in ja_c])) or (rn and rn in [_nr(x) for x in ro_c]) \
                or (hira and hira in ja_c) or (not tiene_ja and n in es_c):
            return {'tipo': 'expr', 'formas': formas}
    # 2) un verbo (japonés, romaji o en español con persona)
    for v in VERBOS:
        if (jn and (jn == v['c'][0] or jn == v['c'][1] or jn in v['formas_ja'])) or \
                (rn and rn in [_nr(x) for x in v['ro']]) or (hira and (hira == v['c'][1] or hira in v['formas_ja'])):
            return {'tipo': 'verbo', 'v': v, 'persona': None, 'antes': [], 'es_frase': ''}
    if not tiene_ja and not rn:
        palabras = ' %s ' % n
        for v in VERBOS:
            persona = None
            for clave in ('yo', 'otro', 'inf'):
                for f in sorted(v[clave], key=len, reverse=True):
                    if ' %s ' % f in palabras:
                        persona = clave
                        break
                if persona:
                    break
            if not persona:
                continue
            antes = []
            for claves, forma in PALABRAS:
                if any(' %s ' % c in palabras for c in claves):
                    antes.append(forma)
            return {'tipo': 'verbo', 'v': v, 'persona': None if persona == 'inf' else persona, 'antes': antes,
                    'es_frase': n}
    # 3) palabras formales de palabra_dia.json
    if rn:
        tabla = _de_palabra_dia()
        p = tabla.get(rn)
        if p:
            return {'tipo': 'palabra_dia', 'p': p}
        p = tabla.get('=' + rn)
        if p:
            return {'tipo': 'ya_formal', 'p': p}
    return None


def _une(antes, forma):
    """(japonés del globo, voz, romaji) de 'palabras de tiempo + verbo'."""
    return (''.join(a[0] for a in antes) + forma[0], ''.join(a[1] for a in antes) + forma[1],
            ' '.join([a[2] for a in antes] + [forma[2]]))


def partes(r, pedido=''):
    """[(español, japonés para la voz)]: lo que dice Claude (el globo pone japonés + romaji según la ayuda de lectura)."""
    out = []
    if r['tipo'] == 'expr':
        f = r['formas']
        out.append(('En keigo se dice:', ''))
        out.append(('%s (%s): %s' % (f[0][0], f[0][2], f[0][3]), f[0][1]))
        if len(f) > 1:
            out.append(('También:', ''))
            out.append(('%s (%s): %s' % (f[1][0], f[1][2], f[1][3]), f[1][1]))
        return out
    if r['tipo'] == 'palabra_dia':
        p = r['p']
        try:
            import palabra_dia
            voz = palabra_dia.lectura(p['kana'])
        except Exception:
            voz = p['kana']
        out.append(('En formal se dice:', ''))
        out.append(('%s (%s): %s' % (p['kana'], p['romaji'], p['es']), voz))
        return out
    if r['tipo'] == 'ya_formal':
        p = r['p']
        try:
            import palabra_dia
            voz = palabra_dia.lectura(p['kana'])
        except Exception:
            voz = p['kana']
        out.append(('Esa ya es lenguaje formal:', ''))
        out.append(('%s (%s): %s' % (p['kana'], p['romaji'], p['es']), voz))
        return out
    v, per, antes = r['v'], r['persona'], r['antes']
    son, ken, tei = v.get('son'), v.get('ken'), v.get('tei')
    if not son and not ken and v.get('cort'):
        out.append(('%s en lenguaje formal es:' % v['es'].capitalize(), ''))
        out.append(('%s (%s)' % (_une(antes, v['cort'])[0], _une(antes, v['cort'])[2]), _une(antes, v['cort'])[1]))
        return out
    if per == 'yo' and ken:
        ja, vz, ro = _une(antes, ken)
        out.append(('Como lo haces tú, va en forma humilde, kenjougo:', ''))
        out.append(('%s (%s)' % (ja, ro), vz))
        if v.get('ken2'):
            out.append(('O %s (%s), %s.' % (v['ken2'][0], v['ken2'][2], v['ken2'][3]), ''))
        if son:
            out.append(('Si lo hace la otra persona, va en forma respetuosa: %s (%s).' % (son[0], son[2]), ''))
        return out
    if per == 'otro' and son:
        ja, vz, ro = _une(antes, son)
        out.append(('Como lo hace la otra persona, va en forma respetuosa, sonkeigo:', ''))
        out.append(('%s (%s)' % (ja, ro), vz))
        if ken:
            out.append(('Si lo haces tú, va en forma humilde: %s (%s).' % (ken[0], ken[2]), ''))
        return out
    nombre = '%s (%s, %s)' % (v['c'][0], v['c'][2], v['es'])
    out.append(('%s en keigo:' % nombre, ''))
    if son:
        ja, vz, ro = _une(antes, son)
        out.append(('Respetuoso, cuando lo hace el otro: %s (%s)' % (ja, ro), vz))
    if ken:
        ja, vz, ro = _une(antes, ken)
        out.append(('Humilde, cuando lo haces tú: %s (%s)' % (ja, ro), vz))
    if not son or not ken:
        out.append(('Esa no tiene forma %s; usa lo educado: %s (%s).'
                    % ('humilde' if not ken else 'respetuosa', tei[0], tei[2]), ''))
    return out


def texto_plano(r):
    """Todo en una frase (modo texto/celular): los trozos unidos."""
    return ' '.join(es for es, _ in partes(r))


def pedido_haiku(texto):
    """1 Haiku (perfil 'portapapeles': lo del usuario va como dato) cuando la tabla no alcanza."""
    import portapapeles
    return ('Pedido: di cómo se dice esto en japonés formal (keigo), en 1 o 2 frases habladas y en español simple: '
            'la frase en japonés con su romaji entre paréntesis, y si es sonkeigo (respetuoso, lo hace el otro) o '
            'kenjougo (humilde, lo haces tú). Nivel intermedio, sin listas.\n' + portapapeles.envolver(str(texto)[:300]))
