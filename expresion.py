"""Cara y boca de Claude 3D según lo que dice (sin Claude, gratis e instantáneo).

- emocion_de(texto, tsundere, yandere): emoción de una frase por palabras clave -> ('feliz', 0.7) o (None, 0).
 En modo yandere puede salir "celosa" (solo la usa el chibi). En modo brujita, su magia ("¡abracadabra!",
 pociones, hechizos, "jeje") da cara "feliz". En modo claude (Claude Malfoid), el desdén ("plebeyo",
 "Gryffindor", "hmph") da "enojada" suave y el orgullo ("Slytherin", "querido", "por supuesto") da "relajada".
 En modo sensei (30-10) un acierto ("correcto", "eso es") da "feliz" suave y sus preguntas dan "relajada".
 Nombres: feliz, triste, enojada, sorpresa, relajada (el avatar los pasa a happy, sad, angry, Surprised, relaxed).
- vocales_de(texto, envolvente): una vocal ('a', 'e', 'i', 'o', 'u' o '') por cada paso de la envolvente de
 volumen (50 ms). El español se escribe casi como se pronuncia: se reparten las vocales del texto entre los
 tramos con voz. El avatar las pasa a las formas de boca aa, ee, ih, oh, ou.
Configuración: "emociones_avatar" y "boca_vocales" en config.json (claudia.py decide si se usan).
"""
import re
import unicodedata

# ------------------------------------------------------------------ emociones
# (emoción, intensidad, patrón sobre el texto en minúsculas y sin tildes). Gana la primera regla que calce,
# así que van de la más específica a la más general.
_REGLAS = [
    ('triste', 0.6, r'\b(lo siento|lamentablemente|lamento|que pena|que lata|que mal|perdon|perdona|disculpa|'
                    r'no pude|no logre|no alcance|que triste|me da pena|ojala te mejores)\b'),
    ('sorpresa', 0.7, r'\b(wow|guau|uau|no puede ser|en serio|increible|impresionante|vaya|anda la osa|'
                      r'quede loca|sorpresa)\b'),
    ('feliz', 0.75, r'\b(jaja\w*|jeje\w*|genial|que bueno|me alegra|excelente|perfecto|buenisimo|felicidades|'
                    r'felicitaciones|de nada|me encanta|bacan|bkn|que lindo|que rico|lo logre|lo logramos|'
                    r'buena idea|con gusto|encantada|yay|hurra|bien hecho|que entretenido)\b'),
    ('relajada', 0.5, r'\b(tranquilo|tranquila|con calma|descansa|buenas noches|relajate|sin apuro|'
                      r'que duermas bien|dulces suenos)\b'),
]
_REGLAS = [(e, n, re.compile(p)) for e, n, p in _REGLAS]
# modo tsundere: enojo de mentira (nunca en el modo normal)
_TSUNDERE = re.compile(r'\b(baka|hmph|mph|hmpf|jum|tonto|tonta|no es que me importe|no es que|ni creas|'
                       r'que molesto|que molesta|no te creas|obvio que|ugh)\b')
# modo yandere: celos de mentira -> "celosa" (el chibi le pone sombra en los ojos y corazones rotos; el 3D aún no la usa)
_YANDERE = re.compile(r'\b(celos\w*|con quien|quien (es|era) (esa|ese|el|ella)|otra asistente|otras? (apps?|asistentes?|chicas?)|'
                      r'siri|alexa|chatgpt|chat gpt|gemini|copilot|cortana|solo (a )?mi|solo me necesitas|solo yo|'
                      r'no me dejes|nadie mas|de nadie|no te (vayas|voy a soltar)|ya no te suelto|eres mio|'
                      r'mi persona favorita|me pongo celosa)\b')
# modo brujita (25-10): su magia tierna -> cara alegre ("feliz"); las frases tristes siguen siendo tristes
_BRUJITA = re.compile(r'\b(abracadabra|hechiz\w*|pocion\w*|caldero\w*|magia|magic[oa]s?|varita|conjuro|'
                      r'gatit[oa] negr[oa]|calabaz\w*|bola de cristal|escoba|brujit\w*|jeje\w*|puf)\b')
# modo claude (25-10, Claude Malfoid): desdén de mentira -> "enojada" suave; orgullo de aristócrata -> "relajada"
# (cara presumida). Las frases tristes siguen siendo tristes. La chibi usa sus caras normales.
_DRACONIA_DESDEN = re.compile(r'\b(hmph|mph|jum|plebey[oa]s?|gryffindor\w*|mi padre se enterara|que vulgar|'
                              r'muggles?|insolente|ugh|que fastidio)\b')
_DRACONIA_ORGULLO = re.compile(r'\b(slytherin|malfoid|malfoy|querid[oa]|por supuesto|naturalmente|obviamente|'
                               r'sangre pura|aristocrat\w*|elegancia|elegante|como corresponde)\b')

# modo sensei (30-10, profesora): acierto del alumno -> "feliz" suave; pregunta para que piense -> "relajada" (atenta)
_SENSEI_BIEN = re.compile(r'\b(correcto|exacto|eso es|bien razonado|lo entendiste|muy bien|vas bien|asi es)\b')
_SENSEI_PIENSA = re.compile(r'\b(que crees|piensa\w*|intentalo|pruebalo|con tus palabras|por que crees|'
                            r'que pasaria si|antes de seguir)\b')


def _plano(t):
    t = unicodedata.normalize('NFD', (t or '').lower())
    return ''.join(c for c in t if unicodedata.category(c) != 'Mn')


def emocion_de(texto, tsundere=False, yandere=False, brujita=False, draconia=False, sensei=False):
    """(emoción, intensidad 0-1) de la frase, o (None, 0.0) si es neutra."""
    p = _plano(texto)
    if not p.strip():
        return None, 0.0
    if sensei and not _REGLAS[0][2].search(p):
        if _SENSEI_BIEN.search(p):
            return 'feliz', 0.6
        if '?' in (texto or '') or _SENSEI_PIENSA.search(p):
            return 'relajada', 0.5                               # pregunta para que pienses: cara tranquila, atenta
    if tsundere and _TSUNDERE.search(p):
        return 'enojada', 0.55
    if yandere and _YANDERE.search(p):
        return 'celosa', 0.7
    if brujita and _BRUJITA.search(p) and not _REGLAS[0][2].search(p):
        return 'feliz', 0.9 if '!' in (texto or '') else 0.8
    if draconia and not _REGLAS[0][2].search(p):
        if _DRACONIA_DESDEN.search(p):
            return 'enojada', 0.45
        if _DRACONIA_ORGULLO.search(p):
            return 'relajada', 0.6
    for emocion, intensidad, patron in _REGLAS:
        if patron.search(p):
            if '!' in (texto or '') and emocion in ('feliz', 'sorpresa'):
                intensidad = min(1.0, intensidad + 0.15)        # con "¡...!" se nota más
            return emocion, intensidad
    if (texto or '').count('!') >= 2:
        return 'feliz', 0.45                                    # frase entusiasta sin palabras clave
    return None, 0.0


# ------------------------------------------------------------------ vocales (visemas)
_APERTURA = {'a': 3, 'e': 2, 'o': 2, 'i': 1, 'u': 1}           # en un diptongo suena más la vocal más abierta
_NUM = {'0': 'eo', '1': 'uo', '2': 'o', '3': 'e', '4': 'uao', '5': 'io', '6': 'ei', '7': 'iee', '8': 'oo', '9': 'uee'}


def nucleos(texto):
    """Vocales que suenan en el texto, una por sílaba ("buenas tardes" -> ['e', 'a', 'a', 'e'])."""
    p = _plano(texto)
    p = re.sub(r'[0-9]', lambda m: ' ' + _NUM[m.group(0)] + ' ', p)
    p = p.replace('ü', 'u')
    p = re.sub(r'(?<=q)u|(?<=g)u(?=[ei])', '', p)                # "que", "guerra": la u no suena
    p = re.sub(r'y(?![aeiou])', 'i', p)                          # "muy", "y": suena i
    salida = []
    for grupo in re.findall(r'[aeiou]+', p):
        if len(grupo) == 1:
            salida.append(grupo)
        elif len(grupo) == 2 and grupo in ('ui', 'iu'):
            salida.append(grupo[1])
        else:
            # "ae", "eo", "oa"... son dos sílabas; los demás (con i/u) son diptongos de una sola
            fuertes = [c for c in grupo if c in 'aeo']
            if len(fuertes) >= 2:
                salida.extend(fuertes)
            else:
                salida.append(max(grupo, key=lambda c: _APERTURA[c]))
    return salida


def vocales_de(texto, envolvente, umbral=0.12):
    """Una vocal por paso de la envolvente ('' en los silencios). Sin texto o sin voz devuelve []."""
    if not envolvente:
        return []
    vocal = nucleos(texto)
    if not vocal:
        return []
    con_voz = [v > umbral for v in envolvente]
    total = sum(con_voz)
    if not total:
        return []
    salida, visto = [], 0
    for sonando in con_voz:
        if sonando:
            salida.append(vocal[min(len(vocal) - 1, visto * len(vocal) // total)])
            visto += 1
        else:
            salida.append('')
    return salida
