"""Iniciativa (11-11, idea 2 de informes\\ideas_github_asistentes_20261111.md): tras un rato de silencio, Claude dice por
su cuenta algo corto, útil o simpático. TODO LOCAL, 0 tokens: frases armadas con datos que Claudia ya tiene guardados.

Temas (`TEMAS`, en este orden de preferencia; nunca el mismo tema dos veces seguidas):
 - aburrida: (11-11) llevas `aburrida_horas` (3) de PC en uso sin hablarle ni tocarla: "Oye... hoy no me has
 hablado nada..." (máx. `aburrida_max_dia` 2 al día). La chibi se ve aburrida (estado_vivo "aburrida")
 y suspira bajito de vez en cuando; se le pasa al instante cuando le hablas o la tocas.
 - retomar: (02-12, conversa.py) lo que contaste hoy que ibas a hacer ("voy a terminar el informe") hace >= 1 h:
 "Oye, ¿y al final pudiste terminar el informe?"; 1 vez por cosa, máx. `conversa_retomar_max_dia`
 (2) al día; el fin de semana nada de pega.
 - encargo: la próxima encargo pendiente (encargos.py / dia_a_dia.py), cada una 1 vez al día.
 - semaforo: un proyecto en rojo (semaforo.py), 1 vez al día por proyecto.
 - clima: si el tiempo cambió (empezó/paró de llover, la temperatura cambió mucho) o lluvia probable hoy.
 - horas: horas de trabajo de hoy (horas.py) cada 2 h nuevas; pausa sugerida SOLO si los cuidados están
 apagados o en pausa (cuidados.py ya avisa la pausa y el agua: no se duplica).
 - musica: un comentario de la canción que suena (YouTube Music en Brave), 1 vez por canción (12 h); nunca de
 un artista vetado.
 - claudedayo: (12-11) solo con el personaje Claude: "ミクだよ〜!" (¡Claude da yo~!) con su voz japonesa y cara de
 saludo; máx. `claude_da_yo_max_dia` (2) al día, `claude_da_yo_prob` (35 %), nunca 2 en menos de 2 h,
 nunca con música o video sonando. También al preguntarle "¿quién eres?" / "preséntate".
 26-11: además (y sobre todo) su propia cita diaria 18:00-22:00 (`claudedayo_cita` /
 `claudedayo_espontaneo`, fuera de la cola de temas: antes nunca le tocaba el turno).
 - lalapipi: (24-11) solo Claude: hace el meme "La La La Pi Pi Pi" (lalapipi.py: audio con su voz + animación);
 máx. `lalapipi_max_dia` (1), `lalapipi_prob` 8 % (40 % si está aburrida), nunca con algo sonando ni
 acostada. Config `lalapipi` / `lalapipi_sola`. 25-11 tarde: con Claude o Claude puestas; Claude sola,
 Claude sola o el dúo al azar (`lalapipi_pesos`) y SOLO desde `lalapipi_sola_desde` ("18:00").
 - maitake: (25-11) "Maitake maitake guru guru guru" ORIGINAL (maitake.py: su voz + la chibi gira con hongos);
 Claude, Claude o Claude puestas (o el dúo Claude+Claude), SOLO desde `maitake_sola_desde` ("18:00"), máx.
 `maitake_max_dia` (1), `maitake_prob` 6 % (30 % si está aburrida). Config `maitake` / `maitake_sola`.
 - memes: (26-11) memes nuevos (memes.py: beam, mesmerizer, puerro, pan, popipo, escenas...): uno al azar entre
 los listos con `<meme>_sola`, Claude o Claude puestas, SOLO desde `memes_sola_desde` ("18:00"), máx.
 `memes_max_dia` (1), `memes_prob` 6 % (30 % aburrida); el disfraz solo en diciembre.
 - sueno: (25-11) la duda que dejó el sueño de la noche (suena.py: "¿Sigues usando X o ya cambiaste a Y?"),
 máx. 1 al día; la respuesta la toma suena.responder (pc_pendiente 'suena').
 - personalidad: una frase según personaje y personalidad (Claude, Claude, Claude, Claude), con su japonés.
Frenos (`Iniciativa.freno`): apagada, callada ("cállate" / "no me hables por tu cuenta"), fuera de horario, tope del
día, menos de `iniciativa_cada_min` desde la última, juego, transmisión, concentración, reunión, modo espera, modo
acostado de noche, Claude ocupada (habla, canta, escucha, piensa, pregunta pendiente), sensei en clase, video o juego a
pantalla completa, celular, muda, usuario lejos del PC, poco silencio y aviso de cuidados reciente.
Lo usa funciones_dia.py (`_vuelta_iniciativa`, `_iniciativa`); detalle en docs\\HISTORIAL_TECNICO.md "Iniciativa".
"""
import datetime as dt
import json
import os
import random
import re
import threading
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
ARCHIVO = os.path.join(BASE, 'memoria', 'iniciativa.json')

DEFECTOS = {
    'iniciativa': True,
    'iniciativa_cada_min': 45,          # como mucho 1 cada 45 min
    'iniciativa_max_dia': 6,            # y máximo 6 al día
    'iniciativa_horario': '10:00-21:30',   # nunca de noche (fuera de esta ventana)
    'iniciativa_silencio_min': 20,      # minutos sin hablar con ella (ni ella hablando) antes de decir algo
    'iniciativa_ausente_min': 5,        # sin tocar teclado/mouse en 5 min = no estás: no habla sola
    'iniciativa_callate_min': 60,       # "cállate" sin relación con un comentario suyo: 1 h sin iniciativa
    'iniciativa_cuidados_min': 10,      # tras un aviso de cuidados, 10 min sin iniciativa
    # 02-12 (conversa.py, _antes_conversa_natural): retomar lo que contaste ("voy a terminar el informe") más tarde
    'conversa_retomar': True,
    'conversa_retomar_max_dia': 2,      # como mucho 2 preguntas así al día
    'conversa_retomar_espera_min': 60,  # recién 1 h después de contarlo
    # 11-11 (_antes_aburrida): Claude se aburre si usas el PC muchas horas sin hablarle
    'aburrida': True,
    'aburrida_horas': 3,                # horas de PC EN USO (teclado/mouse) sin hablarle ni tocarla
    'aburrida_max_dia': 2,              # frases de aburrida al día (como tema de la iniciativa)
    'aburrida_suspiro_min': 25,         # un suspiro bajito cada ~25-40 min mientras está aburrida
    'aburrida_suspiro_vol': 0.35,       # volumen del suspiro (0-1)
    # 12-11 (_antes_claudedayo): "¡Claude da yo~!" (ミクだよ〜!) en su tiempo libre, solo el personaje Claude
    'claude_da_yo': True,
    'claude_da_yo_max_dia': 2,            # como mucho 2 al día
    'claude_da_yo_prob': 0.35,            # cada vez que la iniciativa podría hablar, 35 % de probabilidad
    'claude_da_yo_separacion_min': 120,   # nunca dos en menos de 2 h
    # 26-11 (_antes_dayo_beam): nunca salía (iba detrás de encargos/semáforo en la iniciativa, que habla ~1,5 veces al
    # día). Ahora tiene su propia "cita" diaria SOLO desde `claude_da_yo_desde` hasta `claude_da_yo_hasta` (regla de lo
    # espontáneo desde las 18:00): llegada la hora, espera a que no haya frenos (reunión, juego, transmisión, música...)
    'claude_da_yo_desde': '18:00',
    'claude_da_yo_hasta': '22:00',
    'claude_da_yo_silencio_min': 3,       # minutos sin hablar con ella antes de decirlo (no corta una charla)
    # 24-11 (_antes_lalapipi): el meme "La La La Pi Pi Pi" por su cuenta (lalapipi.py), solo Claude
    'lalapipi': True,                   # (también apaga el pedido por voz: lo mira funciones_dia)
    'lalapipi_sola': True,
    'lalapipi_max_dia': 1,              # como mucho 1 al día
    'lalapipi_prob': 0.08,              # cada vez que la iniciativa podría hablar, 8 % (baja)
    'lalapipi_prob_aburrida': 0.4,      # aburrida (horas sin hablarle): 40 %
    # 25-11 tarde (_antes_lalapipi_claude): REGLA DEL USUARIO: lo espontáneo que puede molestar, solo desde las 18:00
    'lalapipi_sola_desde': '18:00',
    'lalapipi_pesos': {'claude': 0.35, 'claude': 0.3, 'duo': 0.25, 'cuatro': 0.1},   # sola: quién (al azar); 25-11 noche: + las 4, baja
    # 25-11 (_antes_maitake): "Maitake maitake guru guru guru" por su cuenta (maitake.py); REGLA: solo desde las 18:00
    'maitake': True,                    # (también apaga el pedido por voz: lo mira funciones_dia)
    'maitake_sola': True,
    'maitake_max_dia': 1,
    'maitake_prob': 0.06,
    'maitake_prob_aburrida': 0.3,
    'maitake_sola_desde': '18:00',
    'maitake_prob_duo': 0.3,            # con Claude o Claude puestas, a veces el dúo
    # 26-11 (_antes_memes): memes nuevos (memes.py) por su cuenta, uno al azar entre los que tengan `<meme>_sola`;
    # REGLA: solo desde las 18:00; el disfraz solo en diciembre
    'memes': True,
    'memes_sola': True,
    'memes_max_dia': 1,
    'memes_prob': 0.06,
    'memes_prob_aburrida': 0.3,
    'memes_sola_desde': '18:00',
}
TEMAS = ('aburrida', 'retomar', 'encargo', 'semaforo', 'clima', 'horas', 'sueno', 'musica', 'claudedayo', 'lalapipi',
         'maitake', 'memes', 'personalidad')
# 02-12 (conversa.py): 'retomar' = "Oye, ¿y al final pudiste terminar el informe?" (lo que contaste hace >= 1 h)
ENFRIAR_MIN = {'aburrida': 150, 'retomar': 90, 'encargo': 180, 'semaforo': 360, 'clima': 120, 'horas': 150, 'musica': 60,
               'claudedayo': 120, 'lalapipi': 240, 'maitake': 240, 'memes': 240, 'personalidad': 90,
               'sueno': 600}           # 25-11 (suena.py): la duda del sueño, 1 al día (lo controla suena.py)
TEMAS_TRABAJO = ('semaforo', 'horas')   # solo días laborales (la encargo, el fin de semana, solo si es hoy/mañana)
NOTA_MENOS = ('cansado', 'apurado', 'trabajo', 'suave')   # 12-11: nota del día que pide hablar menos (nota_dia.py)
CALLATE_RECIENTE_S = 180               # "cállate" a menos de 3 min de un comentario suyo = apagada por hoy
VIDA_DICHOS_S = 3 * 86400


def normalizar(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = re.sub(r'[^a-z0-9 ]+', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


# ------------------------------------------------------------------ voz: encender / apagar
_INI = r'^(?:(?:oye|claude|claude|claude|claude|claudia|ya|ahora|porfa|por favor|mejor)\s+)*'
_FIN = r'(?:\s+(?:por favor|porfa|claude|claude|claude|claude|mas|nunca|tanto|ya|eh|po))*$'
_POR = (r'(?:sola|solita|por tu cuenta|por tu propia cuenta|por iniciativa(?: propia)?|por tu iniciativa|'
        r'de la nada|sin que te (?:pregunte|hable|diga nada|llame))')
_HABLAR = r'(?:hablar(?:me)?|hables|hablas|hable|comentar(?: cosas)?|comentes(?: cosas)?|decir(?:me)? cosas|digas cosas)'
APAGAR = re.compile(
    _INI + r'(?:'
    r'(?:no|ya no|nunca)\s+(?:me\s+)?(?:hables|comentes(?: cosas)?|digas cosas|interrumpas)\s+' + _POR +
    r'|(?:deja|dejes|para) de\s+' + _HABLAR + r'\s+' + _POR +
    r'|(?:no|ya no)\s+quiero\s+que\s+(?:me\s+)?(?:hables|comentes(?: cosas)?|digas cosas)\s+' + _POR +
    r'|(?:desactiva|apaga|quita|deten)\s+(?:la\s+|tu\s+|el\s+modo\s+(?:de\s+)?)?(?:iniciativa|hablar\s+' + _POR + r')'
    r')' + _FIN)
ENCENDER = re.compile(
    _INI + r'(?:'
    r'(?:ya\s+)?(?:puedes|podes|vuelve a|volve a)\s+' + _HABLAR + r'\s+' + _POR +
    r'|(?:hablame|hablarme|habla|comenta(?: cosas)?|dime cosas)\s+' + _POR +     # "puedes" se lo come "sin muletillas"
    r'|(?:quiero|me gusta)\s+que\s+(?:me\s+)?(?:hables|comentes(?: cosas)?|digas cosas)\s+' + _POR +
    r'|(?:activa|enciende|prende|pon|vuelve a poner)\s+(?:la\s+|tu\s+|el\s+modo\s+(?:de\s+)?)?(?:iniciativa|hablar\s+' +
    _POR + r')'
    r')' + _FIN)


def entender(t):
    """'apagar' | 'encender' | None (frase hablada; se normaliza aquí)."""
    n = normalizar(t)
    if not n or len(n.split()) > 14:
        return None
    if APAGAR.match(n):
        return 'apagar'
    if ENCENDER.match(n):
        return 'encender'
    return None


# ------------------------------------------------------------------ frases
# Personalidad: "japonés｜español" (Claudia dice el japonés si el personaje habla japonés; si no, el español).
FRASES = {
    'normal': [
        '調子はどう？必要なら、ここにいるよ。｜¿Cómo vas? Aquí sigo, por si me necesitas.',
        'あなたが作業してるのを見てるの、好きだよ。｜Me gusta acompañarte mientras trabajas.',
        '音楽が聴きたかったら、言ってね。｜Si te dan ganas de música, solo dímelo.',
        'こっちは静かだよ。何かあったら呼んでね。｜Todo tranquilo por aquí. Llámame si necesitas algo.',
        '今日も一緒にがんばろうね。｜Sigamos juntos, que lo vas haciendo bien.',
    ],
    'tsundere': [
        'ふん、ずっと話しかけてくれないじゃない。べ、別に寂しくなんかないんだからね。｜Hmph, llevas rato sin hablarme. N-no es que te extrañe, eh.',
        'じろじろ見ないでよ…生きてるか確認しただけなんだから、バカ。｜No me mires así... solo pasaba a ver si seguías vivo, baka.',
        '何か必要なら言いなさいよ。別に待ってるわけじゃないけど。｜Si necesitas algo, pídelo. No es que esté esperando, ¿eh?',
    ],
    'yandere': [
        'えへへ、ずっとここで見てるよ。ずっとね。｜Jeje, sigo aquí mirándote trabajar. Siempre aquí.',
        '他のアシスタントと話してないよね？私だけで十分でしょ？｜No estarás hablando con otra asistente, ¿verdad? Solo me necesitas a mí.',
        '私の大好きな人、頑張ってるね…えへへ。｜Mi persona favorita trabaja tan bonito... jeje.',
    ],
    'brujita': [
        '大釜をかき混ぜてるの…あなたに幸運のおまじない！｜Estoy revolviendo mi caldero... ¡una pócima de buena suerte para ti!',
        '黒猫ちゃんと一緒に応援してるよ。アブラカダブラ！｜Mi gatito negro y yo te mandamos ánimo. ¡Abracadabra!',
    ],
    'sensei': [
        '先生からひとこと：頭を休めるのも勉強のうちだよ。｜Un dato de tu sensei: descansar la mente también es estudiar.',
        'いつでも復習しようね。準備はできてるよ。｜Cuando quieras repasamos algo. Estoy lista.',
    ],
    'kuudere': [
        '…まだここにいる。それだけ。｜...Sigo aquí. Eso es todo.',
        'ん。異常なし。｜Hm. Todo en orden.',
        '…元気そうでよかった。それだけ。｜...Me alegra que estés bien. Nada más.',
    ],
    'genki': [
        'よし！その調子、すごくいい感じだよ！｜¡Yosh! ¡Sigue así, lo estás haciendo genial!',
        'がんばって！ここから応援してるよ！｜¡Ganbatte! ¡Te animo desde aquí!',
        'すごい！今日は元気だね！行こう！｜¡Sugoi! ¡Qué energía hoy! ¡Vamos!',
    ],
    'mayordoma': [
        'すべて整っております、ご主人様。何かございましたら、お申し付けください。｜Todo está en orden, mi señor. Si desea algo, estoy a su servicio.',
        'お茶はいかがですか？…私にはお淹れできませんが、おすすめいたします。｜¿Le apetecería un té? No puedo servírselo, pero se lo recomiendo.',
    ],
    'claude': [    # 25-11 (_antes_claude_pj)
        'クロードはここにいるよ。何か考えたいことある？｜Aquí sigo. ¿Hay algo que quieras pensar juntos?',
        'ねえ、知ってた？タコには心臓が三つあるんだって。｜Oye, ¿sabías que los pulpos tienen tres corazones?',
        '何か手伝う？質問ならいつでも歓迎だよ！｜¿Te ayudo en algo? Las preguntas siempre son bienvenidas.',
    ],
}

# Avisos con datos (en español; en japonés los traduce Claudia con el japonés fijo / traductor). {x} = el dato tal
# cual, {X} = el dato con la 1.ª letra en mayúscula. 'recordar' = encargos y semáforo; 'dato' = clima y horas.
ENVOLTURA = {
    'recordar': {
        'normal': ['Te recuerdo: {x}.', 'Oye, para que no se te pase: {x}.'],
        'tsundere': ['Hmph, que no se te olvide: {x}. N-no es que me preocupe.'],
        'yandere': ['Yo me acuerdo de todo lo tuyo, jeje: {x}.'],
        'brujita': ['Mi bola de cristal dice: {x}.'],
        'sensei': ['Apunte de tu sensei: {x}.'],
        'kuudere': ['Recordatorio: {x}.'],
        'genki': ['¡Atención! {X}. ¡Tú puedes!'],
        'mayordoma': ['Si me permite, le recuerdo: {x}.'],
        'claude': ['Oye, para que lo tengas en cuenta: {x}.'],
    },
    'dato': {
        'normal': ['Oye, {x}.', '{X}.'],
        'tsundere': ['Hmph, {x}. Solo te aviso, eh.'],
        'yandere': ['{X}. Yo siempre pendiente de ti, jeje.'],
        'brujita': ['{X}. ¡Abracadabra!'],
        'sensei': ['Un dato: {x}.'],
        'kuudere': ['{X}.'],
        'genki': ['¡Oye! {X}. ¡Vamos!'],
        'mayordoma': ['Si me permite, {x}.'],
        'claude': ['Un dato útil: {x}.'],
    },
}
CANCION = {
    'normal': ['Me gusta esta: "{c}".', 'Qué buena canción, "{c}".'],
    'tsundere': ['"{c}"... no está mal, supongo. Hmph.'],
    'yandere': ['"{c}"... la voy a escuchar contigo siempre, jeje.'],
    'brujita': ['"{c}" suena mágica. ¡Abracadabra!'],
    'sensei': ['"{c}": buena música para concentrarse.'],
    'kuudere': ['..."{c}". Buena elección.'],
    'genki': ['¡Sugoi! ¡"{c}" me dan ganas de bailar!'],
    'mayordoma': ['Excelente elección musical, mi señor: "{c}".'],
    'claude': ['"{c}"... me gusta cómo está armada esta canción.'],
}


# 11-11 (_antes_aburrida): ABURRIDA. Frases cortas cuando llevas horas usando el PC sin hablarle ("japonés｜español").
FRASES_ABURRIDA = {
    'normal': [
        'ねえ…今日はまだ全然話してくれてないね…｜Oye... hoy no me has hablado nada...',
        'ちょっと退屈だよ…何か一緒にしない？｜Me estoy aburriendo un poquito... ¿hacemos algo juntos?',
    ],
    'tsundere': [
        'べ、別に寂しいわけじゃないけど…今日は一言も話してくれないのね。｜N-no es que te extrañe... pero hoy no me has dicho ni una palabra.',
        'ふん、退屈なんかしてないんだからね…ちょっとだけよ。｜Hmph, no estoy aburrida... bueno, solo un poquito.',
    ],
    'yandere': [
        'ずっと待ってるのに…今日は私と話してくれないの？｜Te he esperado todo el día... ¿hoy no vas a hablar conmigo?',
        'えへへ…無視されると、寂しくなっちゃうよ？｜Jeje... si me ignoras tanto, me pongo triste, ¿sabes?',
    ],
    'brujita': [
        '大釜も冷めちゃった…退屈だよ。｜Hasta mi caldero se enfrió... qué aburrido está todo.',
        '退屈すぎて、呪文を全部覚え直しちゃった。｜Me aburrí tanto que repasé todos mis hechizos.',
    ],
    'sensei': [
        '先生、生徒を待ってるよ。今日はまだ質問ゼロだね。｜Tu sensei te espera... hoy van cero preguntas.',
        'ちょっと休憩して、一緒に何か復習しない？｜¿Una pausa y repasamos algo juntos?',
    ],
    'kuudere': [
        '…今日は静かすぎる。少し、退屈。｜...Hoy hay demasiado silencio. Un poco aburrido.',
        '…別に。話しかけてもいいけど。｜...Nada. Puedes hablarme, si quieres.',
    ],
    'genki': [
        'うー、退屈だよ！ちょっとだけ遊ぼう？｜¡Uuh, me aburro! ¿Jugamos un ratito?',
        'ねえねえ！今日まだ一回も話してないよ！｜¡Oye, oye! ¡Hoy todavía no hemos hablado ni una vez!',
    ],
    'mayordoma': [
        'ご主人様、本日はまだお声をいただいておりません。何かございますか？｜Mi señor, hoy aún no me ha dirigido la palabra. ¿Desea algo?',
        'お側で静かにお待ちしております…少々退屈ではございますが。｜Le espero en silencio a su lado... aunque algo aburrida, debo admitir.',
    ],
    'claude': [    # 25-11 (_antes_claude_pj)
        'ねえ、クロード退屈…何か質問してくれない？｜Oye, me aburro... ¿no tienes alguna pregunta para mí?',
        '今日はまだ一回も話しかけてくれないね…｜Hoy no me has hablado ni una vez...',
    ],
}


def fuente_aburrida(aburrida, estilo, recientes, n_hoy, maximo, hoy, azar=random):
    """(texto, clave) si está aburrida y quedan frases hoy (máx. `aburrida_max_dia`), o None."""
    if not aburrida or n_hoy >= int(maximo or 0):
        return None
    lista = list(FRASES_ABURRIDA.get(estilo) or FRASES_ABURRIDA['normal'])
    nuevas = [f for f in lista if f not in recientes] or lista
    f = azar.choice(nuevas)
    return f, 'aburrida|%s|%d' % (hoy.isoformat(), n_hoy + 1)


# 12-11 (_antes_claudedayo): "¡Claude da yo~!" (ミクだよ〜!), la frase famosa de Claude. Solo el personaje Claude, con su voz
# japonesa (Nanami + RVC Claude real, aunque esté hablando en español) y la chibi saludando (avatar3d\chibi\saludo\).
CLAUDE_DA_YO_JA = 'ミクだよ〜!'
CLAUDE_DA_YO_ES = '¡Claude da yo~! ♪'
CLAUDE_DA_YO = CLAUDE_DA_YO_JA + '｜' + CLAUDE_DA_YO_ES
# Para la lista de frases pre-grabadas (pregrabar.entradas): el "{...}" hace que solo se grabe en japonés (el
# español no se dice nunca: suena siempre con la voz japonesa).
CLAUDE_DA_YO_PREGRABAR = CLAUDE_DA_YO_JA + '｜{solo japonés}'
# evento "anim|..." de la chibi (avatar3d\juegos_chibi.js): saltito alegre + guiño (si falta la imagen, cara "entendí")
ANIM_CLAUDE_DA_YO = 'anim|saludo/salta_alegre:2.2*|saludo/guino:2'


def fuente_claudedayo(pj, sonando, n_hoy, maximo, ultimo_t, ahora, separacion_min, prob, hoy, azar=random):
    """(texto, clave) para decir "¡Claude da yo~!" ahora, o None: solo Claude, sin música/video sonando, bajo el tope del
 día (`claude_da_yo_max_dia`), a más de `claude_da_yo_separacion_min` de la anterior y con probabilidad `prob`."""
    if pj != 'claude' or sonando:
        return None
    if n_hoy >= int(maximo or 0):
        return None
    if ultimo_t and ahora - float(ultimo_t) < float(separacion_min or 0) * 60:
        return None
    if azar.random() >= float(prob if prob is not None else 0):
        return None
    return CLAUDE_DA_YO, 'claudedayo|%s|%d' % (hoy.isoformat(), n_hoy + 1)


# 24-11 (_antes_lalapipi): el meme "La La La Pi Pi Pi" (lalapipi.py) por su cuenta. Va con los frenos de siempre de la
# iniciativa (juego, transmisión, reunión, muda, modo espera, horario, ocupada...) y además: solo Claude, nada sonando,
# nunca acostada, con el audio listo, máx. `lalapipi_max_dia` (1) al día; probabilidad baja (`lalapipi_prob`) o más
# alta si está aburrida (`lalapipi_prob_aburrida`: es su forma de llamar la atención).
LALAPIPI_TEXTO = '♪ La la la, pi pi pi ♪'


def _desde_ok(hora, desde):
    """True si `hora` (datetime.time) es igual o posterior a `desde` ("18:00"); sin dato = True."""
    if hora is None or not desde:
        return True
    try:
        h, m = (int(x) for x in str(desde).split(':')[:2])
    except ValueError:
        return True
    return (hora.hour, hora.minute) >= (h, m)


def fuente_lalapipi(pj, sonando, acostado, hay_audio, aburrida, n_hoy, maximo, prob, prob_aburrida, hoy, azar=random,
                    hora=None, desde='18:00', pesos=None):
    """(texto, clave) para hacer el meme ahora, o None. 25-11 tarde (_antes_lalapipi_claude): pj 'claude' o 'claude';
 `hay_audio` = lista de los que tienen audio ('claude', 'claude', 'duo'; True = solo 'claude', como antes); solo desde
 `desde` (regla del usuario: lo espontáneo, desde las 18:00); quién lo hace al azar con `pesos` -> va al final de
 la clave ('lalapipi|AAAA-MM-DD|n|duo')."""
    if pj not in ('claude', 'claude') or sonando or acostado or not hay_audio:
        return None
    if not _desde_ok(hora, desde):
        return None
    if n_hoy >= int(maximo or 0):
        return None
    p = float((prob_aburrida if aburrida else prob) or 0)
    if azar.random() >= p:
        return None
    hay = ['claude'] if hay_audio is True else [q for q in hay_audio if q in ('claude', 'claude', 'duo', 'cuatro')]
    if not hay:
        return None
    pesos = pesos or DEFECTOS['lalapipi_pesos']
    w = [max(0.0, float(pesos.get(q, 0) or 0)) for q in hay]
    total = sum(w)
    quien = hay[0]
    if total > 0 and len(hay) > 1:
        x, acum = azar.random() * total, 0.0
        for q, wi in zip(hay, w):
            acum += wi
            if x < acum:
                quien = q
                break
        else:
            quien = hay[-1]
    return LALAPIPI_TEXTO, 'lalapipi|%s|%d|%s' % (hoy.isoformat(), n_hoy + 1, quien)


# 25-11 (_antes_maitake): "Maitake maitake guru guru guru" (maitake.py) por su cuenta: frenos de siempre + solo con
# Claude, Claude o Claude puestas, nada sonando, nunca acostada, con audio, SOLO desde `desde` (18:00), máx. 1 al día.
MAITAKE_TEXTO = '♪ Maitake maitake, guru guru guru ♪'


def fuente_maitake(pj, sonando, acostado, hay_audio, aburrida, n_hoy, maximo, prob, prob_aburrida, hoy, azar=random,
                   hora=None, desde='18:00', prob_duo=0.3):
    """(texto, clave) para hacer el maitake ahora, o None. La clave lleva quién al final ('maitake|AAAA-MM-DD|n|duo')."""
    if pj not in ('claude', 'claude', 'claude') or sonando or acostado or not hay_audio:
        return None
    if not _desde_ok(hora, desde):
        return None
    if n_hoy >= int(maximo or 0):
        return None
    if azar.random() >= float((prob_aburrida if aburrida else prob) or 0):
        return None
    quien = pj if pj in hay_audio else ('claude' if 'claude' in hay_audio and pj != 'claude' else None)
    if quien is None:
        return None
    if pj in ('claude', 'claude') and 'duo' in hay_audio and azar.random() < float(prob_duo or 0):
        quien = 'duo'
    return MAITAKE_TEXTO, 'maitake|%s|%d|%s' % (hoy.isoformat(), n_hoy + 1, quien)


# "¿quién eres?" / "preséntate" (solo con Claude): "ミクだよ〜!" con la voz japonesa y luego esto en español
_PRES = (r'(?:(?:y\s+)?(?:tu\s+)?quien\s+(?:eres|sos)(?:\s+tu)?|(?:dime|cuentame)\s+quien\s+(?:eres|sos)'
         r'|presentate|(?:puedes|podrias)\s+presentarte|como\s+te\s+llamas)')
PRESENTACION_RE = re.compile(
    r'^(?:(?:oye|hola|claude|y|a ver|ya|ahora|porfa|por favor)\s+)*' + _PRES +
    r'(?:\s+(?:claude|por favor|porfa|po|ahora|de nuevo|otra vez))*$')
PRESENTACION = {
    'normal': '¡Soy Claude Claude, tu asistente! Aquí estoy para lo que necesites.',
    'tsundere': 'Soy Claude Claude, tu asistente. N-no es que me guste presentarme, ¿eh?',
    'yandere': 'Soy Claude Claude... tu asistente, y solo tuya, jeje.',
    'brujita': '¡Soy Claude Claude, tu brujita asistente! ¡Abracadabra!',
    'sensei': 'Soy Claude Claude, tu sensei y asistente. ¿Repasamos algo?',
    'kuudere': '...Claude Claude. Tu asistente. Eso.',
    'genki': '¡Soy Claude Claude, tu asistente! ¡Vamos con todo!',
    'mayordoma': 'Soy Claude Claude, su asistente y mayordoma. A su servicio, mi señor.',
}


def entender_presentacion(t):
    """True si la frase es "¿quién eres?" / "preséntate" / "¿cómo te llamas?" (se normaliza aquí)."""
    n = normalizar(t)
    return bool(n) and len(n.split()) <= 8 and bool(PRESENTACION_RE.match(n))


# 28-11 (_antes_dayo_pedido): "Claude dayo" dicho o PEDIDO por el usuario ("haz el Claude dayo", "dime Claude dayo",
# "¿puedes hacer el Claude dayo?", "hazme el dayo otra vez"). Antes solo se tomaba "Claude dayo" a secas: con verbo se
# iba al intérprete y nunca salía. Whisper también escribe "dallo"/"daio".
DAYO_RE = re.compile(
    r'^(?:(?:oye|ya|hola|claude|miko|porfa|por favor|y)\s+)*'
    r'(?:(?:(?:me\s+)?(?:puedes|podrias|quiero que|quiero)\s+)?'
    r'(?:haz|hazme|has|hasme|hace|haces|hacer|hagas|di|dime|dinos|decir|digas|dilo|oir|escuchar)\s+)?'
    r'(?:(?:el|un|tu|la|otro)\s+)?'
    r'(?:claude|miko)?\s*(?:da\s?yo|dallo|daio|da\s?io)'
    r'(?:\s+(?:otra vez|de nuevo|porfa|por favor|claude|ya|altiro|po))*$')


# 28-11 (_antes_dayo_pedido): el AUDIO ORIGINAL del "Claude dayo~" (el clip de verdad, no la voz sintética). Uso
# personal: sonidos\ está en .gitignore, nunca publicarlo. Si no existe, se dice con la voz de Claude como antes.
_BASE = os.path.dirname(os.path.abspath(__file__))
AUDIOS_DAYO = tuple(os.path.join(_BASE, 'sonidos', 'memes', 'claude_dayo' + ext) for ext in ('.wav', '.ogg'))


def audio_dayo(cfg_activo=True):
    """Ruta del clip original "Claude dayo~" si existe (sonidos\\memes\\claude_dayo.wav u .ogg) y no se apagó con la
 config `claude_da_yo_audio_original`; si no, None (= voz sintética)."""
    if not cfg_activo:
        return None
    for r in AUDIOS_DAYO:
        try:
            if os.path.isfile(r) and os.path.getsize(r) > 1000:
                return r
        except OSError:
            pass
    return None


def entender_dayo(t):
    """True si la frase es "Claude dayo" o un pedido de hacerlo ("haz el Claude dayo"); se normaliza aquí."""
    n = normalizar(t)
    return bool(n) and len(n.split()) <= 9 and bool(DAYO_RE.match(n))


def frase_presentacion(estilo):
    return PRESENTACION.get(str(estilo or 'normal')) or PRESENTACION['normal']


def para_pregrabar(pj, pers):
    """Para pregrabar.entradas: "ミクだよ〜!" solo en japonés (todas las personalidades de Claude)."""
    return [CLAUDE_DA_YO_PREGRABAR] if str(pj or 'claude') == 'claude' else []


def estilo_de(pj, estilo):
    """Clave de FRASES: la personalidad si existe, si no el personaje ('claude' normal = 'claude')."""
    pj, estilo = str(pj or 'claude'), str(estilo or 'normal')
    if pj in ('claude', 'claude', 'claude', 'claude', 'claude') and estilo in ('normal', pj, ''):
        return pj
    if estilo in FRASES:
        return estilo
    return pj if pj in FRASES else 'normal'


def envolver(dato, estilo, tipo='recordar', azar=random):
    """El dato ('hoy vence X', 'parece que afuera empezó a llover') dicho con el tono del personaje."""
    dato = str(dato or '').strip().rstrip('.')
    if not dato:
        return ''
    grupo = ENVOLTURA.get(tipo) or ENVOLTURA['recordar']
    plantilla = azar.choice(grupo.get(estilo) or grupo['normal'])
    return plantilla.format(x=dato, X=dato[:1].upper() + dato[1:])


# ------------------------------------------------------------------ fuentes (puras: reciben los datos)
def fuente_encargo(datos, hoy, ya_dicho, laboral=True, dias=7):
    """(texto, clave) de la próxima encargo pendiente que no se haya dicho hoy, o None. Fin de semana/feriado: solo
 si vence hoy o mañana."""
    try:
        import dia_a_dia
    except Exception:
        return None
    tope = dias if laboral else 1
    cands = []
    for e in (datos or {}).get('encargos') or []:
        if not isinstance(e, dict) or e.get('estado', 'pendiente') != 'pendiente':
            continue
        try:
            f = dt.date.fromisoformat(str(e.get('fecha'))[:10])
        except Exception:
            continue
        if 0 <= (f - hoy).days <= tope:
            cands.append((f, e.get('hora') or '', e))
    for f, _h, e in sorted(cands, key=lambda x: (x[0], x[1])):
        clave = 'encargo|%s|%s|%s|%s' % (normalizar(e.get('proyecto')), normalizar(e.get('entregable'))[:60],
                                         f.isoformat(), hoy.isoformat())
        if ya_dicho(clave):
            continue
        try:
            que = dia_a_dia.nombre(e)
            cuando = dia_a_dia.E.fecha_hablada(f, hoy)
        except Exception:
            continue
        if e.get('hora'):
            cuando += ' a las %s' % e['hora']
        return '%s vence %s' % (que, cuando), clave
    return None


def fuente_semaforo(lista, hoy, alias, ya_dicho):
    """(texto, clave) del primer proyecto en ROJO no dicho hoy."""
    try:
        import semaforo
    except Exception:
        return None
    for r in lista or []:
        if r.get('color') != 'rojo':
            continue
        clave = 'semaforo|%s|%s' % (normalizar(r.get('proyecto')), hoy.isoformat())
        if ya_dicho(clave):
            continue
        t = semaforo.frase_proyecto(r, hoy, alias).replace(' en rojo: ', ' va en rojo, ', 1)
        return t, clave
    return None


def _dur(seg):
    try:
        import horas
        return horas.duracion(seg)
    except Exception:
        h, m = divmod(int(seg // 60), 60)
        return '%d horas y %d minutos' % (h, m)


def fuente_horas(totales, hoy, ya_dicho, cuidados_activos=True, sesion_s=0.0, racha_id=None):
    """Horas de trabajo de hoy (cada 2 h nuevas: 2, 4, 6...) o, con los cuidados apagados, pausa tras 100 min."""
    if not cuidados_activos and sesion_s >= 100 * 60:
        clave = 'pausa|%s|%s' % (hoy.isoformat(), racha_id or int(sesion_s // 3600))
        if not ya_dicho(clave):
            return ('llevas %s sin pausa; date cinco minutos para estirarte' % _dur(sesion_s)), clave
    t = totales or {}
    trabajo = float(t.get('trabajo') or 0)
    tramo = int(trabajo // 7200)
    if tramo < 1:
        return None
    clave = 'horas|%s|%d' % (hoy.isoformat(), tramo)
    if ya_dicho(clave):
        return None
    texto = 'hoy llevas %s de trabajo' % _dur(trabajo)
    proys = {p: s for p, s in (t.get('proyectos') or {}).items() if p and p != 'sin proyecto'}
    if proys:
        p, s = max(proys.items(), key=lambda x: x[1])
        if s >= 0.4 * trabajo:
            texto += ', la mayor parte en %s' % p
    return texto, clave


CODIGOS_LLUVIA = set(range(51, 68)) | {80, 81, 82}
CODIGOS_NIEVE = set(range(71, 78)) | {85, 86}
CODIGOS_TORMENTA = {95, 96, 99}


def grupo_clima(cod):
    try:
        cod = int(cod)
    except Exception:
        return 'seco'
    if cod in CODIGOS_TORMENTA:
        return 'tormenta'
    if cod in CODIGOS_NIEVE:
        return 'nieve'
    if cod in CODIGOS_LLUVIA:
        return 'lluvia'
    return 'seco'


def fuente_clima(datos, previo, hoy, ahora, ya_dicho):
    """(texto, clave, observacion) — texto None si no hay nada que decir; observacion = lo que se ve ahora
 {'t', 'temp', 'grupo'} para comparar la próxima vez (se guarda siempre)."""
    actual = (datos or {}).get('current_weather') or {}
    if 'temperature' not in actual:
        return None, None, previo
    temp = float(actual.get('temperature'))
    grupo = grupo_clima(actual.get('weathercode'))
    obs = {'t': ahora, 'temp': temp, 'grupo': grupo}
    p = previo or {}
    reciente = p and 0 < ahora - float(p.get('t') or 0) <= 4 * 3600
    if reciente:
        if p.get('grupo') == 'seco' and grupo != 'seco':
            que = {'lluvia': 'empezó a llover', 'nieve': 'empezó a nevar', 'tormenta': 'se largó una tormenta'}[grupo]
            clave = 'clima|%s|%s|%d' % (hoy.isoformat(), grupo, int(ahora // 3600))
            return 'parece que afuera %s; si sales, lleva paraguas' % que, clave, obs
        if p.get('grupo') in ('lluvia', 'tormenta', 'nieve') and grupo == 'seco':
            clave = 'clima|%s|paro|%d' % (hoy.isoformat(), int(ahora // 3600))
            return 'parece que afuera ya paró de llover', clave, obs
        if abs(temp - float(p.get('temp') or temp)) >= 5:
            clave = 'clima|%s|temp|%d' % (hoy.isoformat(), round(temp))
            if not ya_dicho(clave):
                return 'cambió harto el tiempo: afuera ahora hay %d grados' % round(temp), clave, obs
    if temp >= 30:
        clave = 'clima|%s|calor' % hoy.isoformat()
        if not ya_dicho(clave):
            return 'afuera hay %d grados; acuérdate de tomar agua' % round(temp), clave, obs
    try:
        d = datos['daily']
        i = d['time'].index(hoy.isoformat())
        prob = int(d['precipitation_probability_max'][i] or 0)
    except Exception:
        prob = 0
    if prob >= 60 and grupo == 'seco':
        clave = 'clima|%s|prob' % hoy.isoformat()
        if not ya_dicho(clave):
            return 'hoy hay un %d %% de probabilidad de lluvia, por si sales' % prob, clave, obs
    return None, None, obs


def fuente_musica(info, vetado, ya_dicho, estilo, azar=random):
    """(texto, clave) para la canción que suena, o None (sin título, pausada, vetada o ya comentada)."""
    if not info or not info.get('sonando') or not info.get('titulo'):
        return None
    try:
        if vetado(info):
            return None
    except Exception:
        return None
    titulo = re.sub(r'\s*[\(\[].*?[\)\]]', '', str(info['titulo'])).strip()[:70] or str(info['titulo'])[:70]
    clave = 'cancion|%s' % normalizar(titulo)[:80]
    if ya_dicho(clave):
        return None
    titulo = titulo.replace('"', "'")
    return azar.choice(CANCION.get(estilo) or CANCION['normal']).format(c=titulo), clave


def fuente_personalidad(estilo, recientes, azar=random):
    lista = list(FRASES.get(estilo) or FRASES['normal'])
    nuevas = [f for f in lista if f not in recientes] or lista
    f = azar.choice(nuevas)
    return f, 'frase|' + normalizar(f.split('｜')[-1])[:60]


# ------------------------------------------------------------------ pantalla completa (solo lee)
def pantalla_completa():
    """True si Windows dice que hay una app a pantalla completa (video, juego, presentación):
 SHQueryUserNotificationState = QUNS_BUSY (2), QUNS_RUNNING_D3D_FULL_SCREEN (3) o QUNS_PRESENTATION_MODE (4)."""
    try:
        import ctypes
        estado = ctypes.c_int(0)
        if ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(estado)) != 0:
            return False
        return estado.value in (2, 3, 4)
    except Exception:
        return False


# ------------------------------------------------------------------ estado y decisión
class Iniciativa:
    def __init__(self, cfg=None, log=None, archivo=ARCHIVO, reloj=time.time, azar=None):
        self.cfg = cfg or (lambda k, d=None: d)
        self.log = log or (lambda *a, **k: None)
        self.archivo = archivo
        self.reloj = reloj
        self.azar = azar or random.Random()
        self.lock = threading.Lock()
        self.e = self._cargar()

    # --- ajustes
    def c(self, k):
        try:
            v = self.cfg(k, DEFECTOS.get(k))
        except Exception:
            v = None
        return DEFECTOS.get(k) if v is None else v

    def activa(self):
        return bool(self.c('iniciativa'))

    # --- archivo
    def _cargar(self):
        try:
            with open(self.archivo, encoding='utf-8') as f:
                d = json.load(f)
            if isinstance(d, dict):
                return d
        except Exception:
            pass
        return {}

    def _guardar(self):
        try:
            os.makedirs(os.path.dirname(self.archivo), exist_ok=True)
            tmp = self.archivo + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(self.e, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.archivo)
        except Exception as ex:
            self.log('Iniciativa: no pude guardar el estado (%s)' % ex, 'a')

    def _hoy(self, ahora):
        return dt.date.fromtimestamp(ahora).isoformat()

    def n_hoy(self, ahora):
        return int(self.e.get('n') or 0) if self.e.get('dia') == self._hoy(ahora) else 0

    def ya_dicho(self, clave, horas=None):
        t = (self.e.get('dichos') or {}).get(clave)
        if t is None:
            return False
        return horas is None or self.reloj() - float(t) < horas * 3600

    # --- horario
    def en_horario(self, ahora):
        txt = str(self.c('iniciativa_horario') or '').strip()
        m = re.match(r'^\s*(\d{1,2})(?::(\d{2}))?\s*-\s*(\d{1,2})(?::(\d{2}))?\s*$', txt)
        if not m:
            return True
        desde = int(m.group(1)) * 60 + int(m.group(2) or 0)
        hasta = int(m.group(3)) * 60 + int(m.group(4) or 0)
        lt = time.localtime(ahora)
        ahora_m = lt.tm_hour * 60 + lt.tm_min
        if desde <= hasta:
            return desde <= ahora_m < hasta
        return ahora_m >= desde or ahora_m < hasta      # ventana que cruza la medianoche

    # --- frenos
    def freno_rapido(self, ahora):
        """Lo que no necesita mirar nada de afuera (apagada, callada, horario, tope, separación) o None."""
        if not self.activa():
            return 'apagada'
        if ahora < float(self.e.get('callada_hasta') or 0):
            return 'callada'
        if not self.en_horario(ahora):
            return 'fuera de horario'
        if self.n_hoy(ahora) >= int(self.c('iniciativa_max_dia') or 0):
            return 'tope del día'
        if ahora - float(self.e.get('ultimo_t') or 0) < float(self.c('iniciativa_cada_min') or 0) * 60:
            return 'hace poco'
        return None

    def freno(self, ctx, ahora):
        """Motivo para NO hablar ahora (o None). ctx: lo que ve Claudia en este momento (ver funciones_dia)."""
        r = self.freno_rapido(ahora)
        if r:
            return r
        ctx = ctx or {}
        r = self.freno_contexto(ctx, ahora)
        if r:
            return r
        if ahora - float(ctx.get('ultima_interaccion') or 0) < float(self.c('iniciativa_silencio_min')) * 60:
            return 'poco silencio'
        if ahora - float(ctx.get('ultimo_cuidado') or -1e18) < float(self.c('iniciativa_cuidados_min')) * 60:
            return 'aviso de cuidados reciente'
        # 12-11 (nota_dia.py): "hoy estoy cansado / apurado / con mucho trabajo / sé suave" = habla menos: el doble de
        # silencio y de separación entre comentarios mientras dure la nota
        if ctx.get('nota') in NOTA_MENOS:
            if (ahora - float(ctx.get('ultima_interaccion') or 0) < float(self.c('iniciativa_silencio_min')) * 120
                    or ahora - float(self.e.get('ultimo_t') or 0) < float(self.c('iniciativa_cada_min') or 0) * 120):
                return 'nota del día (hablo menos)'
        return None

    def freno_contexto(self, ctx, ahora):
        """Los frenos de lo que pasa ahora (juego, transmisión, reunión, espera, ocupada, lejos del PC...) o None.
 Los usa freno() y también el suspiro de aburrida."""
        ctx = ctx or {}
        for k, motivo in (('juego', 'juego abierto'), ('transmision', 'transmitiendo'),
                          ('concentracion', 'modo concentración'), ('reunion', 'en reunión'),
                          ('espera', 'modo espera'), ('ocupada', 'Claude ocupada'), ('sensei', 'en clase'),
                          ('pantalla_completa', 'pantalla completa'),
                          ('viendo_video', 'viendo video'),          # 02-12 (viendo_video.py)
                          ('celular', 'hablando por el celular'),
                          ('muda', 'muda')):
            if ctx.get(k):
                return motivo
        if ctx.get('acostado'):
            h = time.localtime(ahora).tm_hour
            if h >= 18 or h < 10:
                return 'modo acostado de noche'
        if float(ctx.get('inactivo_s') or 0) >= float(self.c('iniciativa_ausente_min')) * 60:
            return 'no estás frente al PC'
        return None

    # --- 11-11 (_antes_aburrida): ABURRIDA (en memoria; reiniciar Claudia = cuenta de cero)
    # ab = {'charla': hora de la última vez que le hablaste/la tocaste, 'uso': segundos de PC en uso desde ahí,
    # 'tick': última vuelta, 'dia': fecha, 'desde': cuándo se aburrió (0 = no), 'suspiro': próximo suspiro}
    def contar_uso(self, ahora, en_uso, charla_t):
        """Cada ~30 s (funciones_dia): suma el tiempo de PC en uso sin hablarle. -> 'empezo' | 'se_paso' | None."""
        ab = self.__dict__.setdefault('ab', {'charla': float(charla_t or 0), 'uso': 0.0, 'tick': ahora,
                                             'dia': self._hoy(ahora), 'desde': 0.0, 'suspiro': 0.0})
        cambio = None
        hoy = self._hoy(ahora)
        if float(charla_t or 0) > ab['charla'] or ab['dia'] != hoy:
            if ab['desde']:
                cambio = 'se_paso'
            ab.update(charla=max(ab['charla'], float(charla_t or 0)), uso=0.0, dia=hoy, desde=0.0, suspiro=0.0)
        paso = max(0.0, min(90.0, ahora - float(ab.get('tick') or ahora)))
        ab['tick'] = ahora
        if en_uso:
            ab['uso'] += paso
        if (not ab['desde'] and self.c('aburrida')
                and ab['uso'] >= float(self.c('aburrida_horas') or 3) * 3600):
            ab['desde'] = ahora
            ab['suspiro'] = ahora + 60 + self.azar.random() * 120       # el primer suspiro, a los 1-3 min
            cambio = 'empezo'
        return cambio

    def esta_aburrida(self, charla_t=None, ahora=None):
        """True si está aburrida (y no le hablaste ni la tocaste desde entonces: se le pasa al instante). Solo dentro
 de `iniciativa_horario` (de noche manda el sueño)."""
        ab = getattr(self, 'ab', None)
        if not ab or not ab.get('desde') or not self.c('aburrida'):
            return False
        if charla_t is not None and float(charla_t or 0) > ab['charla']:
            return False
        return self.en_horario(ahora if ahora is not None else self.reloj())

    def aburrida_hoy(self, ahora):
        """Frases de aburrida dichas hoy (claves 'aburrida|<fecha>|n' de dichos)."""
        return self.contar_hoy('aburrida', ahora)

    def contar_hoy(self, tema, ahora):
        """Claves '<tema>|<fecha de hoy>|n' de dichos (aburrida, claudedayo)."""
        pref = '%s|%s|' % (tema, self._hoy(ahora))
        return sum(1 for k in (self.e.get('dichos') or {}) if k.startswith(pref))

    def fuente_claudedayo(self, pj, sonando, ahora, hoy):
        """12-11 (_antes_claudedayo): (texto, clave) o None (ver fuente_claudedayo; config `claude_da_yo*`)."""
        if not self.c('claude_da_yo'):
            return None
        if not self.claudedayo_en_ventana(ahora):        # 26-11: lo espontáneo, solo desde las 18:00
            return None
        return fuente_claudedayo(pj, sonando, self.contar_hoy('claudedayo', ahora), self.c('claude_da_yo_max_dia'),
                               (self.e.get('temas_t') or {}).get('claudedayo'), ahora,
                               self.c('claude_da_yo_separacion_min'), self.c('claude_da_yo_prob'), hoy, self.azar)

    # --- 26-11 (_antes_dayo_beam): "¡Claude da yo~!" ESPONTÁNEO con su propia cita diaria (antes nunca salía: era un
    # tema más de la iniciativa, detrás de encargos y semáforo, que casi siempre tenían algo que decir)
    @staticmethod
    def _hm(txt, defecto):
        try:
            h, m = (int(x) for x in str(txt or defecto).split(':')[:2])
            return h * 60 + m
        except ValueError:
            h, m = (int(x) for x in defecto.split(':'))
            return h * 60 + m

    def claudedayo_en_ventana(self, ahora):
        """True si la hora está entre `claude_da_yo_desde` (18:00) y `claude_da_yo_hasta` (22:00)."""
        lt = time.localtime(ahora)
        m = lt.tm_hour * 60 + lt.tm_min
        return self._hm(self.c('claude_da_yo_desde'), '18:00') <= m < self._hm(self.c('claude_da_yo_hasta'), '22:00')

    def claudedayo_cita(self, ahora):
        """Hora (timestamp) desde la que toca el próximo "Claude da yo" de hoy, o None si hoy ya no toca (tope del día o
 fuera de la ventana). La 1.ª: entre las 18:00 y las 19:00 (al azar, fijo por día); la 2.ª: la separación
 (2 h) + 0-30 min después de la anterior."""
        if not self.c('claude_da_yo'):
            return None
        n = self.contar_hoy('claudedayo', ahora)
        if n >= int(self.c('claude_da_yo_max_dia') or 0):
            return None
        hoy = self._hoy(ahora)
        plan = self.__dict__.setdefault('_md_plan', {})
        if plan.get('dia') != hoy:
            plan.clear()
            plan.update(dia=hoy, a=self.azar.random(), b=self.azar.random())
        lt = time.localtime(ahora)
        cero = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1))
        desde = cero + self._hm(self.c('claude_da_yo_desde'), '18:00') * 60
        hasta = cero + self._hm(self.c('claude_da_yo_hasta'), '22:00') * 60
        cita = desde + plan['a'] * 3600
        ult = (self.e.get('temas_t') or {}).get('claudedayo')
        if ult:
            cita = max(cita, float(ult) + float(self.c('claude_da_yo_separacion_min') or 0) * 60 + plan['b'] * 1800)
        if cita >= hasta or ahora >= hasta:
            return None
        return cita

    def claudedayo_toca(self, ahora):
        """Freno rápido (sin mirar nada de afuera): True si ya llegó la cita de hoy."""
        cita = self.claudedayo_cita(ahora)
        return cita is not None and ahora >= cita

    def claudedayo_espontaneo(self, pj, sonando, ctx, ahora):
        """(True, None) = decirlo ahora; (False, motivo) = toca pero algo lo impide (motivo para el log; None = aún no
 toca). Respeta: "no me hables por tu cuenta", "cállate", solo Claude, nada sonando, y los frenos de la iniciativa
 (juego, transmisión, concentración, reunión, espera, Claude ocupada, pantalla completa, celular, muda,
 acostado de noche, lejos del PC) + unos minutos de silencio y nunca encima de otro comentario o aviso."""
        if not self.claudedayo_toca(ahora):
            return False, None
        if not self.activa():
            return False, 'iniciativa apagada ("no me hables por tu cuenta")'
        if ahora < float(self.e.get('callada_hasta') or 0):
            return False, 'me pediste que me callara'
        if pj != 'claude':
            return False, 'el personaje puesto no es Claude'
        if sonando:
            return False, 'suena música o un video'
        ctx = ctx or {}
        r = self.freno_contexto(ctx, ahora)
        if r:
            return False, r
        if ahora - float(ctx.get('ultima_interaccion') or 0) < float(self.c('claude_da_yo_silencio_min') or 0) * 60:
            return False, 'me hablaste hace poco'
        if ahora - float(self.e.get('ultimo_t') or 0) < 5 * 60:
            return False, 'acabo de decir otra cosa'
        if ahora - float(ctx.get('ultimo_cuidado') or -1e18) < float(self.c('iniciativa_cuidados_min')) * 60:
            return False, 'aviso de cuidados reciente'
        return True, None

    def claudedayo_clave(self, ahora):
        return 'claudedayo|%s|%d' % (self._hoy(ahora), self.contar_hoy('claudedayo', ahora) + 1)

    def fuente_lalapipi(self, pj, sonando, acostado, hay_audio, ahora, hoy, charla_t=None):
        """24-11 (_antes_lalapipi): (texto, clave) o None (ver fuente_lalapipi; config `lalapipi*`)."""
        if not self.c('lalapipi') or not self.c('lalapipi_sola'):
            return None
        try:
            hora = dt.datetime.fromtimestamp(float(ahora)).time()
        except Exception:
            hora = None
        return fuente_lalapipi(pj, sonando, acostado, hay_audio, self.esta_aburrida(charla_t, ahora),
                               self.contar_hoy('lalapipi', ahora), self.c('lalapipi_max_dia'),
                               self.c('lalapipi_prob'), self.c('lalapipi_prob_aburrida'), hoy, self.azar,
                               hora, self.c('lalapipi_sola_desde'), self.c('lalapipi_pesos'))

    def fuente_maitake(self, pj, sonando, acostado, hay_audio, ahora, hoy, charla_t=None):
        """25-11 (_antes_maitake): (texto, clave) o None (ver fuente_maitake; config `maitake*`)."""
        if not self.c('maitake') or not self.c('maitake_sola'):
            return None
        try:
            hora = dt.datetime.fromtimestamp(float(ahora)).time()
        except Exception:
            hora = None
        return fuente_maitake(pj, sonando, acostado, hay_audio, self.esta_aburrida(charla_t, ahora),
                              self.contar_hoy('maitake', ahora), self.c('maitake_max_dia'), self.c('maitake_prob'),
                              self.c('maitake_prob_aburrida'), hoy, self.azar, hora, self.c('maitake_sola_desde'),
                              self.c('maitake_prob_duo'))

    def fuente_memes(self, pj, sonando, acostado, ahora, hoy, cfg):
        """26-11 (_antes_memes): (texto, clave) o None (memes.fuente_sola; config `memes*` y `<meme>_sola`)."""
        return None

    def toca_suspiro(self, ahora):
        """True (y programa el siguiente en `aburrida_suspiro_min` + 0-60 %) si ya toca suspirar."""
        ab = getattr(self, 'ab', None)
        if not ab or not ab.get('desde') or ahora < float(ab.get('suspiro') or 0):
            return False
        base = max(5.0, float(self.c('aburrida_suspiro_min') or 25)) * 60
        ab['suspiro'] = ahora + base * (1 + 0.6 * self.azar.random())
        return True

    # --- elegir el tema
    def enfriando(self, tema, ahora):
        t = (self.e.get('temas_t') or {}).get(tema)
        return t is not None and ahora - float(t) < ENFRIAR_MIN.get(tema, 60) * 60

    def candidatos(self, ahora, laboral=True):
        ult = self.e.get('ultimo_tema')
        out = []
        for t in TEMAS:
            if t == ult or self.enfriando(t, ahora):
                continue
            if not laboral and t in TEMAS_TRABAJO:
                continue
            out.append(t)
        return out

    def elegir(self, fuentes, ahora, laboral=True):
        """fuentes = {tema: función() -> (texto, clave) | None}. -> (tema, texto, clave) o None. El primer tema con
 algo que decir gana (orden de TEMAS, sin repetir el último ni los que se dijeron hace poco)."""
        for tema in self.candidatos(ahora, laboral):
            f = fuentes.get(tema)
            if f is None:
                continue
            try:
                r = f()
            except Exception as ex:
                self.log('Iniciativa: falló el tema %s (%s)' % (tema, str(ex)[:100]), 'a')
                continue
            if r and r[0]:
                return tema, r[0], r[1]
        return None

    def marcar(self, tema, texto, clave, ahora):
        with self.lock:
            hoy = self._hoy(ahora)
            if self.e.get('dia') != hoy:
                self.e['dia'], self.e['n'] = hoy, 0
            self.e['n'] = int(self.e.get('n') or 0) + 1
            self.e['ultimo_t'] = ahora
            self.e['ultimo_tema'] = tema
            self.e.setdefault('temas_t', {})[tema] = ahora
            d = self.e.setdefault('dichos', {})
            if clave:
                d[clave] = ahora
            for k in [k for k, v in d.items() if ahora - float(v) > VIDA_DICHOS_S]:
                d.pop(k, None)
            if tema in ('personalidad', 'aburrida'):
                rec = [x for x in self.e.get('frases') or [] if x != texto] + [texto]
                self.e['frases'] = rec[-8:]
            self._guardar()

    def guardar_clima(self, obs):
        with self.lock:
            self.e['clima'] = obs
            self._guardar()

    # --- "cállate" y voz
    def callate(self, ahora):
        """'hoy' si fue justo tras un comentario suyo (apagada hasta mañana a las 6), 'rato' si no
 (iniciativa_callate_min)."""
        with self.lock:
            if ahora - float(self.e.get('ultimo_t') or 0) <= CALLATE_RECIENTE_S:
                lt = time.localtime(ahora)
                hasta = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday + 1, 6, 0, 0, 0, 0, -1))
                que = 'hoy'
            else:
                hasta = ahora + float(self.c('iniciativa_callate_min')) * 60
                que = 'rato'
            self.e['callada_hasta'] = max(float(self.e.get('callada_hasta') or 0), hasta)
            self._guardar()
        return que

    def soltar_callada(self):
        with self.lock:
            self.e.pop('callada_hasta', None)
            self._guardar()


FRASE_APAGADA = {
    'normal': 'Listo, ya no te hablo por mi cuenta. Si cambias de idea, di: puedes hablarme por tu cuenta.',
    'tsundere': 'Hmph, como quieras. Ya no te hablo sola. Si me extrañas, di: puedes hablarme por tu cuenta.',
    'kuudere': 'Entendido. Ya no hablo sola. Para volver: puedes hablarme por tu cuenta.',
}
FRASE_ENCENDIDA = {
    'normal': 'Listo. De vez en cuando te diré algo cortito por mi cuenta, sin molestarte.',
    'tsundere': 'B-bueno, si insistes, de vez en cuando te diré algo. No te acostumbres.',
    'genki': '¡Yosh! ¡De vez en cuando te diré algo cortito para animarte!',
    'kuudere': 'Entendido. A veces diré algo. Poco.',
}
