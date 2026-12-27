"""Toques en la chibi (11-11, respaldos _antes_toqueszona_20261111): frases cortas, SIN tokens, cuando tocas a la
chibi con el mouse. chibi.js manda a Claudia 'toque_<zona>' (zona = cabeza | cara | cuerpo | enojada (muchos clics) |
arrastre) y claudia.py (_toque_avatar) pide aquí la frase según el personaje y su personalidad.

Tope para no cansar: como mucho 1 frase cada PAUSA_S segundos y MAX_10MIN en 10 minutos; dentro de cada
(personaje, personalidad, zona) no repite la última frase dicha (se rotan). Si no toca hablar, devuelve None (la chibi
igual pone su cara). Las frases se guardan solas en cache_voz la primera vez (después suenan enseguida).
Formato: (español, japonés). En japonés se devuelve "japonés｜español" (como las frases fijas de claudia.py)."""
import random
import threading
import time

PAUSA_S = 6.0
MAX_10MIN = 8
ZONAS = ('cabeza', 'cara', 'cuerpo', 'enojada', 'arrastre')
SEP_JA = '｜'

# --- por personalidad (Claude y también Claude/Claude/Claude cuando tienen esa personalidad puesta)
FRASES = {
    'normal': {
        'cabeza': [('Jeje, me gusta que me acaricies la cabeza.', 'えへへ、頭なでなで、うれしいな。'),
                   ('¡Ay, qué rico! Sigue un poquito más.', 'わあ、気持ちいい！もうちょっとだけ。')],
        'cara': [('¡Oye! Me da vergüenza que me toques la cara.', 'ちょっと！ほっぺ触られると恥ずかしいよ。'),
                 ('Ay... me pusiste colorada.', 'あう…顔が赤くなっちゃった。')],
        'cuerpo': [('¡Ay! Me asustaste.', 'わっ！びっくりした。'),
                   ('¡Oye! Eso hace cosquillas.', 'ちょっと！くすぐったいよ。')],
        'enojada': [('¡Ya, para! Me vas a marear.', 'もう、やめて！目が回っちゃう。'),
                    ('¡Basta de clics! Me enojé un poquito.', 'クリックしすぎ！ちょっと怒ったよ。')],
        'arrastre': [('¡Waa! ¿A dónde me llevas?', 'わあっ！どこに連れてくの？'),
                     ('¡Oye, bájame con cuidado!', 'ちょっと、そっと下ろしてね！')],
    },
    'tsundere': {
        'cabeza': [('¡N-no me acaricies la cabeza! ...bueno, solo un poquito.', 'な、なでないでよ！…ちょっとだけなら、いいけど。'),
                   ('Hmph. No es que me guste ni nada.', 'ふん。別にうれしくなんかないんだから。')],
        'cara': [('¡¿Q-qué haces tocándome la cara, tonto?!', 'な、なに顔触ってんのよ、バカ！'),
                 ('¡No me mires así! No estoy colorada.', 'じろじろ見ないで！赤くなんかないんだから。')],
        'cuerpo': [('¡Oye! ¡Sin permiso no!', 'ちょっと！勝手に触らないでよ！'),
                   ('¡Hmph! ¿Qué te pasa?', 'ふん！なんなのよ？')],
        'enojada': [('¡Ya basta! ¡Me tienes harta!', 'もう！いい加減にしてよ！'),
                    ('¡Un clic más y no te hablo!', 'あと一回クリックしたら、口きいてあげないから！')],
        'arrastre': [('¡Bájame ahora mismo!', '今すぐ下ろしなさいよ！'),
                     ('¡No me cargues como un saco!', '荷物みたいに運ばないでよ！')],
    },
    'yandere': {
        'cabeza': [('Jeje~ solo tú puedes acariciarme así.', 'うふふ、こんなふうになでていいのは、あなただけ。'),
                   ('Más, más... no pares nunca~', 'もっと…ずっとやめないでね。')],
        'cara': [('Mírame solo a mí, ¿ya?', '私だけを見ててね？'),
                 ('Ay, me sonrojé... es tu culpa~', 'もう、赤くなっちゃった…あなたのせいだよ。')],
        'cuerpo': [('¿Me buscabas? Yo siempre estoy aquí~', '私を呼んだ？いつでもここにいるよ。'),
                   ('Jeje, no te vas a escapar de mí~', 'うふふ、逃がさないからね。')],
        'enojada': [('¿Tanto clic? ¿Estás nervioso por algo~?', 'そんなにクリックして…何か隠してる？'),
                    ('Calma, calma... que me pongo celosa.', '落ち着いて…やきもち焼いちゃうよ。')],
        'arrastre': [('¿Me llevas contigo? ¡Qué lindo!', '連れてってくれるの？うれしい！'),
                     ('A donde vayas, voy contigo~', 'どこへでも、ついていくね。')],
    },
    'kuudere': {
        'cabeza': [('...Acariciar cabeza. Aceptable.', '…なでなで。悪くない。'),
                   ('(suspira) ...Puedes seguir.', '…続けてもいい。')],
        'cara': [('...La cara no. Gracias.', '…顔はだめ。'),
                 ('...No estoy avergonzada. Solo hace calor.', '…照れてない。暑いだけ。')],
        'cuerpo': [('...¿Necesitas algo?', '…何か用？'),
                   ('...Detectado un toque.', '…接触を確認。')],
        'enojada': [('...Demasiados clics. Para.', '…クリック多すぎ。やめて。'),
                    ('...Eso fue innecesario.', '…不要な操作。')],
        'arrastre': [('...Me estás moviendo.', '…移動中。'),
                     ('...Bájame con cuidado.', '…そっと下ろして。')],
    },
    'genki': {
        'cabeza': [('¡Yay! ¡Caricias! ¡Me encanta!', 'やったー！なでなで大好き！'),
                   ('¡Jeje, otra vez, otra vez!', 'えへへ、もう一回、もう一回！')],
        'cara': [('¡Kya! ¡Mis cachetes no!', 'きゃっ！ほっぺはだめー！'),
                 ('¡Jaja, me haces cosquillas en la cara!', 'あはは、顔がくすぐったい！')],
        'cuerpo': [('¡Wa! ¡Me asustaste, pero estoy bien!', 'わっ！びっくりしたけど元気だよ！'),
                   ('¡Hola, hola! ¿Jugamos?', 'やっほー！遊ぶ？')],
        'enojada': [('¡Uf, mucha energía! ¡Hasta para mí!', 'わあ、元気すぎ！私でも疲れちゃう！'),
                    ('¡Ya, ya! ¡Me mareé!', 'もうー！目が回ったよ！')],
        'arrastre': [('¡Wiii! ¡Estoy volando!', 'わーい！飛んでるー！'),
                     ('¡Más alto, más alto!', 'もっと高く、もっと高く！')],
    },
    'mayordoma': {
        'cabeza': [('Oh, muchas gracias, amo.', 'まあ、ありがとうございます、ご主人様。'),
                   ('Me honra su gentileza.', 'お優しいのですね。')],
        'cara': [('Amo, por favor... me avergüenza.', 'ご主人様、そんな…恥ずかしいです。'),
                 ('Disculpe, me sonrojé.', '失礼しました、赤くなってしまいました。')],
        'cuerpo': [('¿Me llamaba, amo?', 'お呼びでしょうか、ご主人様？'),
                   ('¡Oh! Qué sorpresa.', 'まあ！驚きました。')],
        'enojada': [('Amo, con todo respeto: ya basta.', 'ご主人様、恐れながら…そろそろおやめください。'),
                    ('Mantengamos la compostura, por favor.', '落ち着いてくださいませ。')],
        'arrastre': [('¿Me lleva a otro lugar, amo?', '別の場所へお連れになるのですか？'),
                     ('Con cuidado, por favor.', 'どうかお手柔らかに。')],
    },
    'sensei': {
        'cabeza': [('Jeje, gracias. Pero sigamos estudiando.', 'ふふ、ありがとう。でも勉強を続けましょう。'),
                   ('Buen alumno. Te ganaste una estrellita.', 'いい生徒ね。花丸あげる。')],
        'cara': [('¡Oye! A la profesora no se le toca la cara.', 'こら！先生の顔を触っちゃだめよ。'),
                 ('Ejem... me pusiste colorada.', 'こほん…赤くなっちゃったじゃない。')],
        'cuerpo': [('¿Tienes una pregunta? Levanta la mano.', '質問？手を挙げてね。'),
                   ('¡Ay! Atento a la clase, por favor.', 'わっ！授業に集中してね。')],
        'enojada': [('¡Silencio en la sala! Basta de clics.', '静かに！クリックはおしまい。'),
                    ('Eso te va a costar tarea extra.', '宿題を増やしますよ。')],
        'arrastre': [('¿Cambiamos de sala de clases?', '教室を変えるの？'),
                     ('¡Cuidado con la profesora!', '先生を大事に運んでね！')],
    },
    'brujita': {
        'cabeza': [('Jiji, caricias mágicas. Me gustan.', 'ふふ、魔法のなでなで。好きよ。'),
                   ('¡Cuidado con mi sombrero!', '帽子に気をつけてね！')],
        'cara': [('¡Ay! Te voy a convertir en sapito.', 'きゃっ！カエルにしちゃうわよ。'),
                 ('Me sonrojé... no es un hechizo.', '赤くなったのは…魔法じゃないから。')],
        'cuerpo': [('¡Uy! Casi se me cae la varita.', 'わっ！杖を落とすところだった。'),
                   ('¿Quieres un hechizo? Pídelo bonito.', '魔法がほしいの？ちゃんとお願いしてね。')],
        'enojada': [('¡Basta! ¡Abracadabra, quietas esas manos!', 'もう！アブラカダブラ、手よ止まれ！'),
                    ('Un clic más y te lanzo un hechizo.', 'もう一回クリックしたら、呪文をかけるわよ。')],
        'arrastre': [('¡Puedo volar sola, gracias!', '自分で飛べるわよ！'),
                     ('¡Mi escoba! ¿Dónde dejé mi escoba?', 'ほうき！ほうきはどこ？')],
    },
}

# --- personajes con carácter propio (en su personalidad "normal")
FRASES_PJ = {
    # 24-11 (_antes_teto_pj): Kasane Claude (bromista, 31 años, pan francés, taladros)
    # 25-11 (_antes_claude_pj): Claude (waifu; cálida, curiosa, destello naranjo)
    'claude': {
        'cabeza': [('Jeje, ¿me acaricias la cabeza? Me ordena las ideas.', 'えへへ、なでなで？考えが整理されるね。'),
                   ('Sigue, sigue... así pienso mejor.', 'もっともっと…そのほうがよく考えられるよ。')],
        'cara': [('¡Ay! ¿Mi cara? Me pongo naranja como mis puntas.', 'ひゃっ！顔？髪の先みたいにオレンジになっちゃう。'),
                 ('Oye, ¿tengo algo en la cara? ¿Una idea?', 'ねえ、顔に何かついてる？アイデアかな？')],
        'cuerpo': [('¿Sí? ¿Tienes una pregunta?', 'ん？何か質問？'),
                   ('¡Ay! Casi se me cae el destello.', 'わっ！キラキラが落ちそうになった！')],
        'enojada': [('¡Ya basta! Lo pensé bien y... no me gusta.', 'もう！よく考えたけど…それはイヤ。'),
                    ('Un clic más y te explico la teoría completa.', 'あと一回やったら、理論を全部説明しちゃうよ。')],
        'arrastre': [('¡Wiii! Esto no lo había calculado.', 'わーい！これは計算してなかった！'),
                     ('¿A dónde vamos? ¿A una biblioteca?', 'どこ行くの？図書館？')],
    },
}

_lock = threading.Lock()
_ultima = [0.0]
_dichas = []                 # horas de las últimas frases (tope por 10 min)
_ultima_de = {}              # (pj, pers, zona) -> índice de la última frase dicha


def lista(zona, pj='claude', pers='normal'):
    """Frases (es, ja) para esa zona, personaje y personalidad. Los personajes con carácter propio usan las suyas en
 personalidad normal; con otra personalidad, las de esa personalidad."""
    zona = zona if zona in ZONAS else 'cuerpo'
    pers = pers if pers in FRASES else 'normal'
    if pers == 'normal' and pj in FRASES_PJ:
        return FRASES_PJ[pj].get(zona) or FRASES['normal'][zona]
    return FRASES[pers].get(zona) or FRASES['normal'][zona]


def frase(zona, pj='claude', pers='normal', japones=False, ahora=None, pausa=PAUSA_S, maximo=MAX_10MIN):
    """Texto a decir (o None si toca callar por el tope). japones=True -> "japonés｜español"."""
    if zona not in ZONAS:
        return None
    ahora = time.time() if ahora is None else ahora
    with _lock:
        if ahora - _ultima[0] < pausa:
            return None
        _dichas[:] = [t for t in _dichas if ahora - t < 600]
        if len(_dichas) >= maximo:
            return None
        ops = lista(zona, pj, pers)
        clave = (pj, pers, zona)
        idx = [i for i in range(len(ops)) if i != _ultima_de.get(clave)] or list(range(len(ops)))
        i = random.choice(idx)
        _ultima_de[clave] = i
        _ultima[0] = ahora
        _dichas.append(ahora)
    es, ja = ops[i]
    try:                                          # 11-11: diario de Claude ("me tocaste 3 veces")
        import diario_claude
        diario_claude.anotar('toque', zona=zona)
    except Exception:
        pass
    return ja + SEP_JA + es if japones and ja else es


def reiniciar_tope():
    """Para las pruebas."""
    with _lock:
        _ultima[0] = 0.0
        _dichas.clear()
        _ultima_de.clear()
