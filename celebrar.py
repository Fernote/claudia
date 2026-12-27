# -*- coding: utf-8 -*-
"""Celebra tus logros (11-11-2026, respaldos _antes_celebrar_20261111; LEEME "CLAUDE CELEBRA TUS LOGROS").

Cuando el usuario termina algo, Claude lo felicita: confeti en la ventana de la chibi (avatar3d\\chibi.js, ~3,5 s,
sin robar foco ni bloquear clics), cara feliz con saltitos y una frase corta según personaje/personalidad. 0 tokens.

Disparadores:
 - Voz: "terminé el informe", "entregué la propuesta", "listo el entregable de X", "el informe está listo",
 "lo logré", "Claude, celebra" (funciones_dia._celebrar). Si nombra una encargo conocida (encargos_cambios.resolver
 == 'ok'), pregunta "¿La marco como entregada?" (sí/no). "Ya entregué el avance 1 de X" lo sigue atendiendo
 encargos_cambios (marca directo, como siempre) y además celebra.
 - Victoria en LoL (lol_comentarios.AL_GANAR): confeti chico, sin frase extra (el comentario de LoL ya felicita).
Tope: confeti 1 cada TOPE_S (120 s). Config "celebrar" (true/false).
Prueba: pruebas\\prueba_celebrar.py
"""
import random
import re
import time
import unicodedata

SEP_JA = '｜'
TOPE_S = 120.0
_ULTIMO = {'t': -1e9}

# Cada frase: "japonés｜español". Faltantes: la personalidad normal del personaje y, si no, Claude normal.
FRASES = {
    'claude': {    # 25-11 (_antes_claude_pj)
        'normal': ['やったね！よく考えて、よく頑張ったね！｜¡Lo lograste! Bien pensado y bien hecho.',
                   'すごい！キラキラのお祝いだよ！｜¡Genial! Celebración con destello incluido.'],
    },
}


def frase(pj='claude', estilo='normal', idioma='es', azar=None):
    """La felicitación ("japonés｜español" si idioma == 'ja'; si no, solo el español)."""
    azar = azar or random
    pj = pj if pj in FRASES else 'claude'
    est = 'normal' if estilo in (None, '', pj) else estilo
    opciones = None
    for p, e in ((pj, est), (pj, 'normal'), ('claude', est if pj == 'claude' else 'normal'), ('claude', 'normal')):
        opciones = (FRASES.get(p) or {}).get(e)
        if opciones:
            break
    elegida = azar.choice(opciones)
    return elegida if idioma == 'ja' else elegida.split(SEP_JA, 1)[-1].strip()


# ---------------------------------------------------------------------------------------------- entender
def _n(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', re.sub(r'[^\w\s]', ' ', t)).strip()


_PRE = re.compile(r'^(?:(?:oye|hey|ey|hola|mira)\s+)?(?:(?:claude|claude|claudia|claude|claude|claude)\s+)?(?:oye\s+)?')
# cosas de trabajo/estudio (sin esto "terminé el juego" o "mandé el mensaje" no son logros)
_TRABAJO = (r'informe|informes|entregable|entregables|encargo|encargos|avance|avances|tdr|propuesta|presentacion|tarea|'
            r'tareas|trabajo|proyecto|documento|reporte|registro|avance|minuta|resumen|cotizacion|licitacion|tesis|'
            r'prueba|examen|certificado|producto|estudio|diseno|codigo|programa|ppt|excel')
_TRABAJO_RX = re.compile(r'\b(?:' + _TRABAJO + r')\b')
_NO_ES = re.compile(r'\b(?:whatsapp|discord|mensaje|mensaje|mail|juego|partida|video|serie|pelicula|cancion|'
                    r'temporizador|alarma|recordatorio|agenda\w*|calendario|cuando|manana|pasado manana)\b')
_ART = r'(?:el|la|los|las|mi|mis|un|una|ese|esa|este|esta|todo el|toda la|todos los|todas las)'
_TERMINE = re.compile(r'^(?:ya\s+|por fin\s+|al fin\s+|recien\s+)?(?:termine|terminamos|acabe|acabamos|complete|'
                      r'completamos|finalice|finalizamos|entregue|entregamos|envie|enviamos|mande|mandamos|subi|'
                      r'subimos|aprobe|aprobamos|pase)\s+(?:de\s+hacer\s+)?(?P<x>' + _ART + r'\s+.+)$')
_LISTO = re.compile(r'^(?:ya\s+)?(?:listo|lista|listos|listas|terminado|terminada)\s+(?P<x>' + _ART + r'\s+.+)$')
_ESTA_LISTO = re.compile(r'^(?:ya\s+)?(?P<x>' + _ART + r'\s+.+?)\s+(?:ya\s+)?(?:esta|estan|quedo|quedaron)\s+'
                         r'(?:ya\s+)?(?:listo|lista|listos|listas|terminad[oa]s?|entregad[oa]s?)(?:\s+ya)?$')
_LOGRE = re.compile(r'^(?:ya\s+|por fin\s+|al fin\s+|si\s+)?(?:lo logre|lo logramos|lo consegui|lo conseguimos|'
                    r'lo termine|lo terminamos|lo hice|lo hicimos|termine todo|terminamos todo|termine el trabajo|'
                    r'termine mi trabajo|termine la pega|lo entregue|lo entregamos)(?:\s+(?:claude|por fin|al fin|'
                    r'ya|hoy|po))*$')
_CELEBRA = re.compile(r'^(?:(?:vamos a|vamos|quiero|hay que|podemos)\s+)?(?:celebra|celebrame|celebremos|celebrar|'
                      r'tira confeti|lanza confeti|tirame confeti|confeti|hagamos una fiesta|haz una fiesta)'
                      r'(?:\s+(?:conmigo|esto|eso|un poco|por favor|porfa|claude|po|ahora|que (?:termine|lo logre)'
                      r'(?:\s+\w+){0,4}))*$')


def entender(texto):
    """('celebra', None) | ('logro', consulta) | None.
 "Claude, celebra" -> ('celebra', None); "terminé el informe de Proyecto Beta" -> ('logro', 'el informe de proyecto beta');
 "lo logré" -> ('logro', ''). Preguntas, negaciones y cosas que no son trabajo -> None."""
    crudo = str(texto or '')
    if '?' in crudo or '¿' in crudo:
        return None
    n = _PRE.sub('', _n(crudo)).strip()
    n = re.sub(r'\s+(?:claude|po|por fin|al fin)$', '', n).strip()
    if not n or len(n.split()) > 14:
        return None
    if _CELEBRA.match(n):
        return ('celebra', None)
    if _LOGRE.match(n):
        return ('logro', '')
    for rx in (_TERMINE, _LISTO, _ESTA_LISTO):
        m = rx.match(n)
        if m:
            x = m.group('x').strip()
            if _TRABAJO_RX.search(x) and not _NO_ES.search(n):
                return ('logro', x)
    return None


# ---------------------------------------------------------------------------------------------- confeti
def disparar(evento_vivo, tamano='grande', cfg_get=None, ahora=None, log=None):
    """Publica el evento del confeti para la chibi ('celebrar' o 'celebrar_chico' en estado_vivo.json).
 Respeta "celebrar" (config) y el tope de 1 cada TOPE_S. True si lo tiró."""
    ahora = time.time() if ahora is None else ahora
    if cfg_get is not None and not cfg_get('celebrar', True):
        return False
    if ahora - _ULTIMO['t'] < TOPE_S:
        if log:
            log('Celebrar: confeti omitido (tope de %d s)' % TOPE_S)
        return False
    _ULTIMO['t'] = ahora
    evento_vivo.update(evento='celebrar_chico' if tamano == 'chico' else 'celebrar', t_evento=ahora)
    try:                                          # 11-11: diario de Claude ("¡hasta tiramos confeti!")
        import diario_claude
        diario_claude.anotar('celebracion', tam=tamano)
    except Exception:
        pass
    if log:
        log('Celebrar: confeti %s' % tamano)
    return True


def reiniciar_tope():
    _ULTIMO['t'] = -1e9
