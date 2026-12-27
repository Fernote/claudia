# -*- coding: utf-8 -*-
"""Respuesta enseguida (02-12, historial "Respuesta enseguida tras una acción rápida (02-12)").

Problema (medido en claudia.log del 02-12): tras "prende la luz" / "prende el aire" la acción ya estaba hecha pero la voz
tardaba 1,0-1,7 s más en sintetizar la frase ("Luces prendidas." / "Aire prendido." con VOICEVOX o edge-tts + RVC)
porque esa frase NO estaba guardada en cache_voz (no estaba en la lista de pre-grabadas y su japonés fijo cambió hoy).
Una frase guardada suena en 0,0 s.

Arreglo:
1. Tras una acción rápida que salió bien (luces, aire, música, volumen), si su frase ya está guardada se dice tal cual
 (nada cambia: sin duplicar). Si NO está guardada pero la confirmación corta del personaje/personalidad ("¡Listo!",
 "Listo, baka.", "Hecho, plebeyo."...) sí lo está, esa suena enseguida; después, solo si aporta algo, la frase larga.
 Una frase corta que solo repite el "listo" ("Luces prendidas.") no se dice dos veces: se anota para pre-grabarla
 y la próxima vez suena ella misma enseguida.
2. Si la acción falló o la frase es una pregunta o un aviso ("Uy, no pude...", "Las luces ya están apagadas", "¿...?"),
 nunca se dice "listo": va la frase tal cual.
3. Las confirmaciones, las frases fijas de luces/aire/música y las aprendidas entran a la lista de pre-grabadas
 (pregrabar.entradas): el generador de siempre las graba de a una, solo con Claude libre y el motor de voz ya
 encendido (nunca enciende la GPU por su cuenta).

Config "respuesta_al_tiro" (true). Prueba: pruebas\\prueba_respuesta_al_tiro.py.
"""
import os
import re
import threading
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
APRENDIDAS = os.path.join(BASE, 'memoria', 'frases_al_tiro.json')
MAX_APRENDIDAS = 60
SEP_JA = '｜'
MARCA_CONF = '<confirmacion>'

# confirmación corta por personalidad: (español, japonés)
POR_PERSONALIDAD = {
    'normal': ('¡Listo!', 'できたよ！'),
    'tsundere': ('Listo, baka.', 'できたわよ、バカ。'),
    'yandere': ('Listo, todo para ti.', 'あなたのために、できたよ。'),
    'brujita': ('¡Listo, como por magia!', '魔法でできたよ！'),
    'sensei': ('Listo, anotado.', 'はい、できました。'),
    'kuudere': ('Listo.', '…できた。'),
    'genki': ('¡Listo, listo!', 'できたよー！'),
    'mayordoma': ('Hecho, mi señor.', 'かしこまりました。'),
}
# personajes con su forma propia de hablar (Claude siempre; Claude/Claude con su personalidad normal)
POR_PERSONAJE = {
    'claude': ('¡Hecho, de arinsu!', 'できたでありんす！'),
}

# frases de éxito de las acciones rápidas (texto normalizado: minúsculas, sin tildes ni ¡¿)
_EXITO = re.compile(
    r'^(listo\b|hecho\b|luces\b|aire (prendido|apagado|en\b|a\b|al\b)|pausado\b|reanudando la musica|'
    r'subi el volumen|baje el volumen|volumen al\b|musica en pausa|pause la musica|poniendo\b|video en pausa|'
    r'sigue el video|enfriando a full|apago el aire en\b|te despierto con luz|'
    r'reanudando\b|saltando\b|adelante\b|retrocedi\b|lo deje en\b|lo deje al principio|siguiente capitulo\b|'
    r'pantalla completa\b|sali de pantalla completa|volumen del video\b|subtitulos en espanol\b)')   # 02-12: streaming_video
_FALLA = re.compile(r'\b(no pude|no logre|no encontre|no encuentro|no cambio|fallo|falla|error|aun no|todavia|'
                    r'no tenia|no tengo|no estoy segura|no se\b|no puedo)\b')
_LISTO_INICIO = re.compile(r'^\s*[¡]?\s*(listo|hecho)\s*[,.!:]*\s*', re.I)
CORTA_MAX = 40

# frases fijas de las acciones rápidas que conviene tener pre-grabadas (además de las de traducciones_ja_fijas.json
# que empiezan con "Luces " o "Aire ")
FRASES_MUSICA = ['Pausado.', 'Reanudando la música.', 'Subí el volumen.', 'Bajé el volumen.', 'Música en pausa.',
                 'Pausé la música.', 'Video en pausa.', 'Sigue el video.',
                 # 02-12: video de streaming (streaming_video.py)
                 'Reanudando.', 'Saltando el opening.', 'Saltando la intro.', 'Siguiente capítulo.', 'Pantalla completa.',
                 'Salí de pantalla completa.', 'Subtítulos en español.']

_lock = threading.Lock()


def normalizar(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', t.replace('¡', ' ').replace('¿', ' ')).strip()


def confirmacion(pj='claude', pers='normal'):
    """(español, japonés) de la confirmación corta de ese personaje y personalidad."""
    pers = pers or 'normal'
    if pj == 'claude' or (pj in POR_PERSONAJE and pers == 'normal'):
        return POR_PERSONAJE[pj]
    return POR_PERSONALIDAD.get(pers) or POR_PERSONALIDAD['normal']


def entrada(pj='claude', pers='normal'):
    """'japonés｜español' (lo que entiende Voz.decir y la lista de pre-grabadas)."""
    es, ja = confirmacion(pj, pers)
    return '%s%s%s' % (ja, SEP_JA, es)


def todas_confirmaciones(pj='claude'):
    """Todas las confirmaciones posibles de ese personaje (una por personalidad, sin repetir)."""
    if pj == 'claude':
        return [entrada('claude')]
    out = []
    for p in POR_PERSONALIDAD:
        e = entrada(pj, p)
        if e not in out:
            out.append(e)
    return out


def es_exito(frase):
    """True si la frase dice que la acción salió bien (nunca con fallas, preguntas ni avisos)."""
    n = normalizar(frase)
    if not n or '?' in n or '？' in n:
        return False
    return bool(_EXITO.match(n)) and not _FALLA.search(n)


def quitar_listo(frase):
    """'Listo, quité el temporizador.' -> 'Quité el temporizador.'; 'Listo.' -> ''; sin "Listo" -> la misma."""
    m = _LISTO_INICIO.match(frase or '')
    if not m:
        return (frase or '').strip()
    resto = (frase or '')[m.end():].strip()
    return resto[:1].upper() + resto[1:] if resto else ''


def es_corta(frase):
    """Frase corta de una sola oración que no dice más que "listo" ("Luces prendidas.", "Aire en frío.")."""
    f = (frase or '').strip()
    if not f or len(f) > CORTA_MAX or normalizar(f).startswith('poniendo'):
        return False
    return not re.search(r'[.!?;:]\s+\S', f)       # una sola oración


def plan(frase, frase_lista, conf_lista):
    """Qué decir tras una acción rápida.
 frase_lista: la frase de la acción ya suena enseguida (guardada en cache_voz).
 conf_lista: la confirmación corta del personaje ya suena enseguida.
 Devuelve {'decir': [...], 'aprender': bool, 'motivo': str}; MARCA_CONF en 'decir' = la confirmación."""
    frase = (frase or '').strip()
    if not frase:
        return {'decir': [], 'aprender': False, 'motivo': 'sin frase'}
    if not es_exito(frase):
        return {'decir': [frase], 'aprender': False, 'motivo': 'no es un éxito (falla, pregunta o aviso)'}
    aprender = len(frase) <= 90 and not normalizar(frase).startswith('poniendo')
    if frase_lista:
        return {'decir': [frase], 'aprender': aprender, 'motivo': 'la frase ya estaba guardada'}
    if not conf_lista:
        return {'decir': [frase], 'aprender': aprender, 'motivo': 'la confirmación aún no está guardada'}
    resto = quitar_listo(frase)
    if not resto:
        return {'decir': [MARCA_CONF], 'aprender': False, 'motivo': 'la frase era solo "listo"'}
    if es_corta(frase) and resto == frase:       # "Luces prendidas." (no "Listo, quité el temporizador.")
        return {'decir': [MARCA_CONF], 'aprender': aprender, 'motivo': 'corta: solo la confirmación'}
    return {'decir': [MARCA_CONF, resto], 'aprender': aprender, 'motivo': 'confirmación y después la frase'}


# ---------------------------------------------------------------- frases aprendidas (para pre-grabar)
def _leer(ruta=None):
    import json
    try:
        with open(ruta or APRENDIDAS, encoding='utf-8') as f:
            d = json.load(f)
        return [x for x in (d.get('frases') or []) if isinstance(x, str)]
    except Exception:
        return []


def aprendidas(ruta=None):
    return _leer(ruta)


def aprender(frase, ruta=None):
    """Anota una frase de acción que no estaba guardada (la última al final; máx. MAX_APRENDIDAS). True si cambió."""
    frase = (frase or '').strip()
    if not frase or len(frase) > 90:
        return False
    ruta = ruta or APRENDIDAS
    with _lock:
        lista = _leer(ruta)
        if frase in lista:
            return False
        lista = (lista + [frase])[-MAX_APRENDIDAS:]
        try:
            import archivo_seguro
            os.makedirs(os.path.dirname(ruta), exist_ok=True)
            archivo_seguro.escribir_json(ruta, {
                'nota': 'Frases de acciones rápidas que no estaban guardadas en cache_voz (respuesta_al_tiro.py): '
                        'se pre-graban solas cuando Claude está libre.',
                'actualizado': time.strftime('%Y-%m-%d %H:%M'), 'frases': lista}, ensure_ascii=False, indent=1)
        except Exception:
            return False
    return True


def mtime(ruta=None):
    try:
        return os.path.getmtime(ruta or APRENDIDAS)
    except OSError:
        return None


def frases_accion():
    """Frases fijas cortas de luces y aire (traducciones_ja_fijas.json) + las de música."""
    import json
    out = []
    try:
        with open(os.path.join(BASE, 'traducciones_ja_fijas.json'), encoding='utf-8') as f:
            fr = json.load(f).get('frases') or {}
        out = [k for k in fr if re.match(r'(Luces|Aire) ', k) and '{' not in k and len(k) <= CORTA_MAX]
    except Exception:
        pass
    return out + [x for x in FRASES_MUSICA if x not in out]


def para_pregrabar(pj='claude', ruta=None):
    """Para pregrabar.entradas: confirmaciones del personaje + frases de acciones + las aprendidas."""
    out = []
    for x in todas_confirmaciones(pj) + frases_accion() + aprendidas(ruta):
        if x not in out:
            out.append(x)
    return out
