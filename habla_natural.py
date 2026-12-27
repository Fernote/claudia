"""Habla natural: arregla el texto JUSTO ANTES de la voz (edge-tts, RVC/Claude real, Piper y la voz de Windows).

Las personalidades (tsundere, yandere, brujita) escriben "Mhhh", "Hmph", "Mou~", "B-baka", "Ehehe~", emojis o "<3".
La voz los deletrea ("eme hache hache...") o los lee raro ("Hola fuego" por el emoji). Aquí se cambian por algo
que la voz pronuncia bien. El texto del globo y de la burbuja NO cambia: esto solo se usa para generar el audio.

Probado con edge-tts (Dalia, Catalina, Salomé) y Whisper el 24-10-2026 (tmp\\habla_experimento.py):
 "Mhhhhh"/"Mmm"/"Mm" -> se deletreaban; "Hmm" suena como un "mmm" pensativo.
 "Hmph" se deletreaba; "Jum" suena como "hum".
 "B-baka" sonaba "be-baca"; "Ba, baka" suena a tartamudeo.
 "Tch", "Grr", "Brrr", "Zzz", "Mjm" se deletreaban. Emojis: se leían por su nombre ("fuego").
 "Ehehe~" se comía la risa ("Eh"); "Ejeje" se ríe.
Uso: import habla_natural; habla_natural.para_voz(texto)
"""
import re

_V = 'aeiouáéíóúü'
_L = r'A-Za-zÁÉÍÓÚÜÑáéíóúüñ'


def _con_mayuscula(original, nuevo):
    """Mantiene la mayúscula inicial de lo que se reemplaza ("Hmph" -> "Jum", "hmph" -> "jum")."""
    if not nuevo:
        return nuevo
    return nuevo[0].upper() + nuevo[1:] if original[:1].isupper() else nuevo[0].lower() + nuevo[1:]


# --- emojis y símbolos que la voz lee por su nombre o deletrea
_EMOJIS = re.compile('[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U00002B00-\U00002BFF\U0001F900-\U0001F9FF'
                     '←-⇿⌀-⏿■-◿♥♡❤️‍⃣]+')
_CORAZON = re.compile(r'(?<![\w<])<\s*3+(?!\d)|</3')
# acciones de rol: "*suspira*", "(se sonroja)", "*cruza los brazos*" (solo verbos de este tipo: "(en Brave)" se lee)
ACCION = (r'(?:se |te |le |lo |la |me )?(?:suspira|sonr[ií]e|r[ií]e|ri[eé]ndose|guiñ|hace (?:un )?puchero|cruza|mira|'
          r'abraza|infla|sonroja|ruboriza|aplaude|salta|baila|bosteza|tararea|canta|parpadea|asiente|niega|voltea|'
          r'se (?:aleja|acerca|esconde|pone|tapa|cruza)|aparta|susurra|grita|llora|hace|golpea|toca|pestañea|agita|'
          r'ladea|inclina|carraspea|tose|resopla|chasquea|'
          # 24-10 (efectos_voz): antes se LEÍAN "*te manda un besito*", "*piensa*", "*duerme*", "*gruñe*"...
          r'manda|piensa|pensativ|besito|beso\b|besa\b|duerme|dormid|ronca|gruñ|se estira|estira|solloz|sorbe|'
          r'canturrea|'
          # 25-10 (brujita): "(revuelve el caldero)", "*mueve la varita*", "(ronronea)" no se leen
          r'revuelv|remuev|conjur|ronrone|maull|mueve la varita|lanza (?:un )?hechizo)[a-záéíóúñ]*(?: [a-záéíóúñ]+){0,6}')
_ACCION_PAREN = re.compile(r'\(\s*' + ACCION + r'\s*\)', re.I)
ACCION_ASTERISCOS = re.compile(r'(?<!\*)\*\s*(' + ACCION + r')\s*\*(?!\*)', re.I)

# --- interjecciones (palabra completa, sin importar mayúsculas)
# cada regla: (patrón de la palabra, reemplazo). '' = se quita.
_INTERJ = [
    (r'(?:mhm+|mjm+|m-hm|mhmm+|ajam)', 'ajá'),                 # "sí" con la boca cerrada
    (r'(?:h+m+p+h*f?|h+m+f+|h+u+m+p+h+|j+m+p+h*)', 'jum'),     # hmph, hmf, humph: fastidio tsundere
    (r'h*(?:m+h+|m{2,}|h+m+)[mh]*', 'hmm'),                   # mhhhh, mmm, mm, hmmm, hmmmm: pensando
    (r'(?:t+s+k+|t+c+h+|c+h+s+t*|t+s+)', ''),                  # tch, tsk, chs, ts: chasquido (no se pronuncia)
    (r'(?:g+r{2,}|r{3,})', ''),                                # grr, grrr
    (r'b+r{2,}', 'uy'),                                        # brrr (frío)
    (r'z{3,}', ''),                                            # zzz
    (r'snif+(?:[ ,]+snif+)*', ''),                             # snif: se leía "Sniff"/"Smith" (efectos_voz lo suena)
    (r'p+f+t*|pff+', 'puf'),
    (r'u+g+h+|a+g+h+', 'uf'),
    (r'u+f{2,}', 'uf'),
    (r'(?:eh)?e+h+e+h+e*(?:he)*h?', 'ejeje'),                   # ehehe, ehehehe
    (r'e+h+e+', 'eje'),                                         # ehe
    (r'(?:he){2,}h?', 'jejeje'),                                # hehehe
    (r'(?:ha){2,}h?', 'jajaja'),
    (r'(?:hi){2,}h?|(?:ji){2,}', 'jeje'),                      # "jijiji" en Dalia sonaba "sí, sí, sí" (24-10)
    (r'a+(?:ha){2,}h?', 'ajajá'),
    (r'm+[uw]+a+(?:[hj]+a+){2,}h?', 'jejeje'),                 # mwahaha / muajaja (risa de bruja): la brujita es tierna
    (r'k+y+a+h*', 'kiaa'),
    (r'mu+a+c*k+', 'muac'),
    (r'a+h{2,}', 'ah'), (r'o+h{2,}', 'oh'), (r'e+h{2,}', 'eh'), (r'u+h+', 'eh'),
]
_INTERJ = [(re.compile(r'(?<![%s\-])%s(?![%s\-])' % (_L, p, _L), re.I), r) for p, r in _INTERJ]

# --- tartamudeo: "B-baka", "n-no", "g-go… goshujin", "b-b-baka"
_TARTAMUDEO = re.compile(r'(?<![%s])([%s])(?:-\1)*-(\1[%s]*)' % (_L, _L, _L), re.I)
_TARTA_ELIPSIS = re.compile(r'(?<![%s])([%s]{1,3})(?:…|\.{2,3})\s*(?=\1)' % (_L, _L), re.I)

# --- alargamientos: "Nooooo", "siiiii", "holaaaa" (3 o más letras iguales -> 1)
_ALARGADO = re.compile(r'([%s])\1{2,}' % _L, re.I)


def _silaba(palabra):
    """Primera sílaba simple de una palabra ("baka" -> "ba", "no" -> "no", "goshujin" -> "go")."""
    m = re.match(r'[^%s]*[%s]' % (_V, _V), palabra, re.I)
    return m.group(0) if m else palabra[:1]


def _tartamudeo(m):
    """"B-baka" -> "Babaka", "B-betsu" -> "Bebetsu" (pegado: separado, "Ba," y "Be," se leían como letras);
 palabras cortas: "N-no" -> "No, no", "M-mou" -> "Mo, mou"."""
    letra, palabra = m.group(1), m.group(2)
    sil = _silaba(palabra)
    if sil.lower() == letra.lower():          # palabra sin vocal ("h-hmph"): solo la palabra
        return palabra
    sil = _con_mayuscula(letra, sil.lower())
    if len(palabra) >= 4:
        return sil + palabra.lower()
    return sil + ', ' + palabra.lower()


def _alargado(m):
    return m.group(1)


def _sin_alargar_palabra(m):
    w = m.group(0)
    if w.isupper() and len(w) <= 5:            # siglas o números romanos ("III", "XXX"): no se tocan
        return w
    corto = _ALARGADO.sub(_alargado, w)
    if corto != w and corto.lower() == 'si':   # "siiii" -> "sí"
        corto = corto[0] + 'í'
    return corto


def para_voz(texto):
    """Texto listo para la voz: sin deletreos ni símbolos. Si queda vacío, devuelve ''."""
    if not texto:
        return ''
    t = texto
    t = _CORAZON.sub(' ', t)
    t = _EMOJIS.sub(' ', t)
    t = t.replace('♪', ' ').replace('★', ' ').replace('☆', ' ')
    t = _ACCION_PAREN.sub(' ', t)
    t = ACCION_ASTERISCOS.sub(' ', t).replace('*', '')
    # "~": quita la marca; si sigue una palabra, deja una pausa corta ("Mou~ son las 3" -> "Mou, son las 3")
    t = re.sub(r'~+(?=\s+[%s0-9¿¡])' % _L, ',', t)
    t = t.replace('~', '')
    # tartamudeos antes de los alargamientos ("N-nooo")
    t = _TARTA_ELIPSIS.sub(lambda m: m.group(1) + ', ', t)
    t = _TARTAMUDEO.sub(_tartamudeo, t)
    # interjecciones (antes de acortar letras repetidas, así "Mhhhh" sigue siendo reconocible)
    for patron, nuevo in _INTERJ:
        t = patron.sub(lambda m, n=nuevo: _con_mayuscula(m.group(0), n), t)
    # alargamientos en el resto de las palabras
    t = re.sub(r'[%s]+' % _L, _sin_alargar_palabra, t)
    # signos repetidos y restos
    t = re.sub(r'([!¡?¿])\1+', r'\1', t)
    t = re.sub(r'\s+([,.;:!?…])', r'\1', t)
    t = re.sub(r'([¡¿])\s*[,.;:]+\s*', r'\1', t)           # "¡, qué" -> "¡qué"
    t = re.sub(r'^[\s,.;:…]+', '', t)                      # coma o punto al principio (interjección quitada)
    t = re.sub(r'(?<=[.!?…])\s*[,;:]+', '', t)             # ". , hola" -> ". hola"
    t = re.sub(r',\s*,+', ',', t)
    t = re.sub(r'([¡¿])\s*([!?])', '', t)                  # "¡!" o "¿?" vacíos
    t = re.sub(r'\s{2,}', ' ', t).strip()
    # primera letra en mayúscula si se quitó lo que iba antes
    i = len(t) - len(t.lstrip('¡¿"\'«( '))
    if i < len(t) and t[i].islower() and (texto.lstrip('¡¿"\'«( ')[:1].isupper() or texto.lstrip()[:1] in '*('):
        t = t[:i] + t[i].upper() + t[i + 1:]
    # solo quedaron signos: nada que decir (27-10: kana y kanji cuentan como letras: Claude en japonés)
    if not re.search(r'[%s0-9぀-ヿ㐀-鿿ｦ-ﾟ]' % _L, t):
        return ''
    return t


if __name__ == '__main__':
    import sys
    for linea in (sys.argv[1:] or ['Mhhhhh~ déjame ver, b-baka ♡ 🔥']):
        print(linea, '->', para_voz(linea))
