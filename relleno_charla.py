"""Rellenos naturales mientras Claude piensa (26-11, "charla natural"; historial "Charla natural (26-11)").

Antes, si Claude tardaba, Claude decía SIEMPRE "Un segundo..." (28 de 37 respuestas de Claude en la semana del 19 al
26-11): sonaba a máquina. Ahora elige al azar un relleno corto según el personaje ("Mmm...", "A ver...") y nunca
repite el último. Solo se usan los que YA están pre-grabados (suenan enseguida, sin internet ni tarjeta de video):
pregrabar.py los graba en segundo plano (`para_pregrabar`); mientras no estén, sigue "Un segundo...".

Solo lógica (sin claudia.py): `opciones(pj)`, `elegir(pj, esta_lista, ultimo)`, `para_pregrabar(pj, pers)`.
"""
import random

RESPALDO = 'Un segundo...'

# Frases cortas, sin datos que cambien (van a cache_voz). Japonés fijo en traducciones_ja_fijas.json.
RELLENOS = {
    'claude': ['Veamos...', 'Mmm...', 'Déjame pensar...'],
}
OTROS = ['Mmm...', 'A ver...', 'Déjame pensar...']


def opciones(pj):
    """Rellenos posibles para ese personaje (los genéricos si no tiene propios)."""
    return list(RELLENOS.get(str(pj or '').lower()) or OTROS)


def para_pregrabar(pj, pers=None):
    """Lo que pregrabar.py debe dejar grabado para este personaje (incluye el respaldo de siempre)."""
    return opciones(pj) + [RESPALDO]


def elegir(pj, esta_lista=None, ultimo=None, azar=random):
    """Un relleno pre-grabado distinto del último. esta_lista(frase) -> True si ya suena enseguida (sin función: todas
 valen). Si ninguno está listo, RESPALDO ("Un segundo...", que siempre está grabado)."""
    listos = []
    for f in opciones(pj):
        try:
            if esta_lista is None or esta_lista(f):
                listos.append(f)
        except Exception:
            pass
    if len(listos) > 1 and ultimo in listos:
        listos.remove(ultimo)
    return azar.choice(listos) if listos else RESPALDO
