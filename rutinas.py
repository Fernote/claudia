"""Rutinas de una frase (04-12, idea 10 de informes\\Ideas y planes\\ideas_uso_real_20261203.md). Sin tokens.

Junta en UNA frase lo que el usuario hacía en 4-5 órdenes seguidas (claudia.log 02/03-12):
 - "me voy a acostar" / "me voy a dormir" / "me voy a la cama" (rutina 'acostarse'):
 luz de la pieza apagada + aire apagado en 10 min (SOLO si está prendido) + modo acostado + barra oculta.
 - "a trabajar" / "a el trabajo" / "empecemos a trabajar" (rutina 'trabajar'):
 modo escritorio + luces prendidas + Claude Code del proyecto de el trabajo (config "rutina_trabajar_proyecto",
 por defecto "Proyecto Alfa"). En fin de semana o feriado (finde_sin_pega) primero hace lo demás y PREGUNTA
 "¿seguro que abro el Claude de ...?" antes de abrir lo de pega.
NO son "duérmete"/"apágate" (cierran Claudia: CERRAR_CLAUDIA) ni "modo acostado"/"buenas noches" (siguen igual).

Este módulo solo entiende la frase, decide los pasos y arma UNA respuesta corta con lo hecho; cada paso lo hace
claudia.py con las funciones que ya existían (luces_pieza, aire_pieza, modo_lugar, barra, pc.abrir_claude_code). Si un
paso falla, los otros siguen y la respuesta lo dice.

Config (todas opcionales; se pueden poner en config.json):
 "rutinas": true (false = las frases vuelven a lo de antes)
 "rutina_acostarse": ["luces", "aire", "acostado", "barra"]
 "rutina_acostarse_aire_min": 10
 "rutina_trabajar": ["escritorio", "luces", "claude"]
 "rutina_trabajar_proyecto": "Proyecto Alfa"
Pruebas: pruebas\\prueba_rutinas.py.
"""
import datetime as dt
import re
import unicodedata

PASOS_DEF = {
    'acostarse': ['luces', 'aire', 'acostado', 'barra'],
    'trabajar': ['escritorio', 'luces', 'claude'],
}
PASOS_VALIDOS = {
    'acostarse': ('luces', 'aire', 'acostado', 'barra'),
    'trabajar': ('escritorio', 'luces', 'claude'),
}
PROYECTO_DEF = 'Proyecto Alfa'
AIRE_MIN_DEF = 10


def normalizar(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9ñ ]+', ' ', t)).strip()


_INI = r'^(?:(?:oye|hey|hola|claude|claudia|claude|claude|claude|claude|ya|bueno|ok|okey|listo|y|bien|weno|ahora|' \
       r'pucha|chao|chau|amor|linda)\s+)*'
_FIN = r'(?:\s+(?:claude|claudia|claude|claude|claude|claude|po|porfa|por favor|ya|ahora|altiro|al tiro|amor|' \
       r'linda|chao|chau|nomas|hasta manana))*$'
# "me voy a acostar/dormir" (también "a acostarme", "a la cama", "a mimir", "ya me fui a acostar"). "Hora de
# acostarse", "estoy acostado" y "modo acostado" siguen siendo solo el modo acostado (pc.interpretar_modo_lugar).
ACOSTARSE = re.compile(_INI + r'(?:ya\s+)?(?:me\s+)?(?:voy|vo|fui|vamos)\s+a\s+(?:acostar(?:me|nos)?|a\s?costar(?:me)?|'
                       r'dormir(?:me|nos)?|la\s+cama|mimir|acostar\s+a\s+dormir)' + _FIN)
# "a trabajar" / "a el trabajo" / "empecemos a trabajar" ("voy a trabajar" y "modo trabajo" siguen en modo_jugar.py:
# abren las apps del trabajo)
TRABAJAR = re.compile(_INI + r'(?:(?:ya\s+)?(?:vamos|empecemos|comencemos|empezemos|partamos|arranquemos|vamo)\s+)?'
                      r'(?:a\s+trabajar|a\s+la\s+pega|con\s+la\s+pega|la\s+pega|a\s+la\s+chamba)' + _FIN)


def entender(texto):
    """'acostarse' | 'trabajar' | None. Solo frases cortas y completas ("no me voy a dormir todavía" = None)."""
    n = normalizar(texto)
    if not n or len(n.split()) > 9:
        return None
    if ACOSTARSE.match(n):
        return 'acostarse'
    if TRABAJAR.match(n):
        # "el trabajo" sola no: tiene que venir con "a"/"con" o un verbo ("vamos con el trabajo")
        if re.search(r'(?:^|\s)la\s+pega', n) and not re.search(r'\b(?:a|con)\s+la\s+pega\b', n):
            return None
        return 'trabajar'
    return None


def pasos(cfg, cual):
    """Lista de pasos de la rutina según config (solo los conocidos; la config mala = la de siempre)."""
    lista = (cfg or {}).get('rutina_' + cual)
    if not isinstance(lista, (list, tuple)):
        return list(PASOS_DEF[cual])
    return [p for p in lista if p in PASOS_VALIDOS[cual]]


def aire_minutos(cfg):
    try:
        m = int((cfg or {}).get('rutina_acostarse_aire_min', AIRE_MIN_DEF))
        return m if 1 <= m <= 240 else AIRE_MIN_DEF
    except (TypeError, ValueError):
        return AIRE_MIN_DEF


def proyecto(cfg):
    return str((cfg or {}).get('rutina_trabajar_proyecto') or PROYECTO_DEF).strip() or PROYECTO_DEF


def dia_libre(cfg, hoy=None, modo_voz=None):
    """True = sábado, domingo o feriado y el finde sin pega está activo (y no dijo "este finde avísame de el trabajo").
 modo_voz: lo de finde_sin_pega.modo_voz(hoy) ('avisar' | 'callar' | None)."""
    cfg = cfg or {}
    if not cfg.get('finde_sin_pega', True):
        return False
    hoy = hoy or dt.date.today()
    if modo_voz == 'avisar':
        return False
    if hoy.weekday() >= 5:
        return True
    try:
        import feriados_cl
        return bool(feriados_cl.es_feriado(hoy, cfg.get('feriados_extra') or ()))
    except Exception:
        return False


# ------------------------------------------------------------------ respuesta
# estado de cada paso: 'ok' (hecho) | 'nada' (no aplica: no conectado, aire apagado...) | 'fallo' | 'nota' (texto
# propio, ej. "estás transmitiendo") | 'pregunta' (queda una pregunta al final)
OK = {
    ('acostarse', 'luces'): 'apagué la luz',
    ('acostarse', 'aire'): 'el aire se apaga en {min} minutos',
    ('acostarse', 'acostado'): 'modo acostado',
    ('acostarse', 'barra'): 'barra oculta',
    ('trabajar', 'escritorio'): 'modo escritorio',
    ('trabajar', 'luces'): 'prendí las luces',
    ('trabajar', 'claude'): 'abrí Claude en {proyecto}',
}
FALLO = {
    ('acostarse', 'luces'): 'apagar la luz',
    ('acostarse', 'aire'): 'programar el aire',
    ('acostarse', 'acostado'): 'poner el modo acostado',
    ('acostarse', 'barra'): 'ocultar la barra',
    ('trabajar', 'escritorio'): 'poner el modo escritorio',
    ('trabajar', 'luces'): 'prender las luces',
    ('trabajar', 'claude'): 'abrir Claude en {proyecto}',
}
CIERRE = {'acostarse': 'Que descanses.', 'trabajar': '¡A darle!'}


def pregunta_finde(nombre_proyecto):
    return 'Es fin de semana: ¿seguro que abro el Claude de %s?' % nombre_proyecto


def _lista(partes, y='y'):
    partes = [p for p in partes if p]
    if len(partes) <= 1:
        return ''.join(partes)
    return ', '.join(partes[:-1]) + ' %s ' % y + partes[-1]


def correr(cual, lista_pasos, acciones, log=None):
    """Hace cada paso con acciones[paso]() -> (estado, texto o None). Un paso que se cae = 'fallo' y se sigue con
 los otros. Devuelve [(paso, estado, texto)]."""
    res = []
    for p in lista_pasos:
        f = acciones.get(p)
        if f is None:
            continue
        try:
            r = f()
            estado, texto = (r if isinstance(r, tuple) else (r, None))
        except Exception as e:
            if log:
                log('Rutina %s: el paso %s falló (%s)' % (cual, p, str(e)[:120]))
            estado, texto = 'fallo', None
        if log:
            log('Rutina %s: %s -> %s%s' % (cual, p, estado, (' (%s)' % texto[:80]) if texto else ''))
        res.append((p, estado, texto))
    return res


def armar(cual, resultados, datos=None, extra=''):
    """UNA respuesta corta: "Listo: apagué la luz, el aire se apaga en 10 minutos, modo acostado y barra oculta."
 + "No pude ..." + extra (ej. la muda del acostado) + cierre o la pregunta del finde."""
    datos = dict(datos or {})
    hechos, fallos, notas, pregunta = [], [], [], ''
    for paso, estado, texto in resultados:
        if estado == 'ok':
            hechos.append(texto or OK.get((cual, paso), paso).format(**datos))
        elif estado == 'fallo':
            fallos.append(texto or FALLO.get((cual, paso), paso).format(**datos))
        elif estado == 'nota' and texto:
            notas.append(texto)
        elif estado == 'pregunta' and texto:
            pregunta = texto
    frases = []
    if hechos:
        frases.append('Listo: %s.' % _lista(hechos))
    if fallos:
        frases.append('No pude %s.' % _lista(fallos, 'ni'))
    frases += notas
    if extra:
        frases.append(extra.strip())
    if pregunta:
        frases.append(pregunta)
    elif not fallos:
        frases.append(CIERRE[cual])
    if not hechos and not fallos and not notas and not pregunta:
        frases.insert(0, 'Listo.')
    t = ' '.join(f for f in frases if f)
    return t[:1].upper() + t[1:]
