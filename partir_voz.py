"""Frase larga -> trozos para la voz (12-11, "rapidez 2", _antes_rapidez2_20261112).

Antes, una respuesta local larga ("Primera: ... Segunda: ... ¿Las aplico?") se sintetizaba ENTERA (edge-tts o
VOICEVOX + RVC) antes de sonar: con más de 100 letras eran 4-7 s de silencio (claudia.log 04-11 a 12-11: síntesis
mediana 3,9-5,2 s + RVC 1,4-2,3 s). Ahora el hilo de la voz (claudia.Voz._sintetizar) dice primero la PRIMERA oración
(corta) y prepara las siguientes mientras esa suena.

Solo lógica (sin dependencias de claudia.py). Config en claudia.py: "voz_partir_largas" (true; false = como antes),
"voz_partir_desde" (90 letras) y "voz_partir_primera_min" (20 letras). El japonés cuenta doble (una letra japonesa
dura más o menos como dos en español).
"""
import re

# español: corta tras . ! ? … seguido de espacio ("3.5" o "19:19" no se cortan). Con la voz en español también
# tras ":" y ";" (igual que las frases de Claude en _soltar_frases); al emparejar con japonés solo . ! ? … (el
# traductor no siempre deja los ":")
_ES = re.compile(r'(?<=[.!?…])\s+(?=\S)')
_ES_LARGO = re.compile(r'(?<=[.!?…:;])\s+(?=\S)')
# japonés: tras 。！？!? (con el cierre de comillas o paréntesis que venga pegado)
_JA = re.compile(r'[^。！？!?]+[。！？!?]+[」』）)\]]*|[^。！？!?]+$')


def oraciones(texto, japones=False, con_dos_puntos=True):
    """Oraciones de la frase, sin vacías."""
    if japones:
        partes = _JA.findall(texto or '')
    else:
        partes = (_ES_LARGO if con_dos_puntos else _ES).split(texto or '')
    return [p.strip() for p in partes if p and p.strip()]


def _peso(s, japones):
    return len(s) * (2 if japones else 1)


def _grupos(lista, japones, primera_min):
    """Junta oraciones en trozos: el 1.º apenas pasa de primera_min letras; cada uno de los siguientes puede ser
 hasta el doble del anterior (mínimo 60), así el que viene se prepara mientras suena el anterior."""
    grupos, actual, limite = [], [], primera_min
    for i, s in enumerate(lista):
        actual.append(i)
        largo = sum(_peso(lista[k], japones) for k in actual)
        if largo >= limite:
            grupos.append(actual)
            limite = max(60, 2 * largo)
            actual = []
    if actual:
        largo = sum(_peso(lista[k], japones) for k in actual)
        if grupos and largo < 15:
            grupos[-1] = grupos[-1] + actual       # cola muy corta ("¿Ya?"): va pegada al trozo anterior
        else:
            grupos.append(actual)
    return grupos


def piezas(es, ja='', habla_ja=False, desde=90, primera_min=20):
    """Lista de (español, japonés) para decir por partes, o None si conviene decir la frase entera (corta, una sola
 oración, o el japonés y el español no tienen las mismas oraciones). habla_ja: la voz dice el japonés (entonces
 el japonés se corta y el español del globo va con su oración); si no, se corta el español y el japonés queda ''."""
    es = (es or '').strip()
    ja = (ja or '').strip()
    hablado = ja if habla_ja else es
    if not hablado or _peso(hablado, habla_ja) < desde:
        return None
    if habla_ja:
        so = oraciones(ja, japones=True)
        eo = oraciones(es, con_dos_puntos=False)
        if len(so) < 2 or len(eo) != len(so):
            return None
    else:
        so = oraciones(es)
        eo = None
        if len(so) < 2:
            return None
    gr = _grupos(so, habla_ja, primera_min)
    if len(gr) < 2:
        return None
    if habla_ja:
        return [(' '.join(eo[k] for k in g), ''.join(so[k] for k in g)) for g in gr]
    return [(' '.join(so[k] for k in g), '') for g in gr]
