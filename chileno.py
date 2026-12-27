"""Habla chilena (20-11-2026, informes\\habla_chilena_20261120.md).

El usuario es chileno y habla rápido. Este módulo hace dos cosas, sin tokens y sin GPU:

1. `normalizar(texto)`: deja lo que Whisper escribió en un castellano "neutro" ANTES de entender la orden
 (claudia.corregir_frase lo llama antes de correcciones.json). Solo cambios seguros:
 - muletillas al comienzo o al final: "", "pos", "entiendes", "porfa", "enseguida" ("ya , pon música enseguida"
 -> "pon música"); "sipo"/"nopo"/"yapo" -> "sí"/"no"/"ya";
 - "enseguida"/"enseguida" en medio de la frase = "ahora"; "hoy día" = "hoy";
 - contracciones: "pa' la" -> "para la", "toy" -> "estoy", "tamos" -> "estamos", "ta bien" -> "está bien";
 - voseo chileno y como lo escribe Whisper: "querís/queréis" -> "quieres", "tenís/tenéis" -> "tienes",
 "podís/podéis" -> "puedes", "sabís" -> "sabes", "estái" -> "estás"; imperativos "poneme" -> "ponme",
 "ponele" -> "ponle", "decime" -> "dime", "mostrame" -> "muéstrame", "abrime" -> "ábreme", "contame" -> "cuéntame";
 - s aspirada: "ehte/ehta/ehto" -> "este/esta/esto", "vamo" -> "vamos", "entonce" -> "entonces".
 Si la frase trae "tonto", "weá", "güey"... NO se toca nada: esas palabras le sirven a para_mi.py para saber que
 hablas con otra persona ("que se escucha como oveja, , tonto").

2. `prompt_voz(base, carpeta)`: el texto guía de Whisper (VOZ_PROMPT) + una frase con palabras chilenas y nombres
 que se dicen seguido (Claude Code, NTE, LoL, Claude...) + los proyectos vigentes de
 memoria\\proyectos_alias.json (así los nombres de la empresa no quedan escritos en el código).

Config: "habla_chilena" (true) y "whisper_prompt_chileno" (true). Prueba: pruebas\\prueba_chileno.py.
"""
import json
import os
import re

# palabras que delatan charla con otra persona: con ellas no se cambia nada (para_mi.py decide)
_CHARLA = re.compile(r'\b(?:we[oó]n\w*|hue[oó]n\w*|we[aá]s?|güey|guey|wey|hueva\w*)\b', re.I)

_P = r'(?:po|poh|pos)'                                   # "" (Whisper a veces: "poh", "pos")
_MULETILLA = (r'(?:' + _P + r'|cach[aá][ií]|cach[aá]y|porfa|porfis|plis|al\s+tiro|altiro|al\s+toque|altoque)')

# comienzo: "ya , ...", "oye , ...", "porfa, ...", "entiendes, ..."
_INICIO = re.compile(r'^(\W*)(?:(?:ya|oye|ay)\s*,?\s+' + _P + r'|yapo|' + _MULETILLA + r')\b\s*[,.]?\s*(?=\w)', re.I)
# final: "..., ", "... .", "..., ¿entiendes?", "... enseguida", "... porfa"
_FINAL = re.compile(r'(?:\s*,)?\s+' + _MULETILLA + r'(?=[\s.,;:!?¿¡]*$)', re.I)
# "" suelto en medio, entre comas o tras sí/no/ya: "ya, , pon..." / "no " / "sí "
_PO_MEDIO = re.compile(r'(?:,\s*' + _P + r'\s*(?=,))|(?<=\b(?:s[ií]|no|ya))\s*,?\s+' + _P + r'\b', re.I)

# palabra por palabra: (patrón, reemplazo). Siempre con \b para no tocar otras palabras.
_PALABRAS = [
    (r'\bs[ií]p[oó]\b', 'sí'), (r'\bnop[oó]\b', 'no'), (r'\byap[oó]\b', 'ya'),
    (r'\bhoy\s+d[ií]a\b', 'hoy'),
    (r'\bpa\'?\s+(?=(?:que|qu[eé]|la|las|el|los|lo|mi|mis|tu|ti|m[ií]|ac[aá]|all[aá]|arriba|abajo|atr[aá]s|'
     r'ma[nñ]ana|hoy|despu[eé]s|ver|eso|esto|esa|ese|una?|jugar|trabajar|dormir)\b)', 'para '),
    (r'\bpa\'(?=\s)', 'para'),
    (r'\btoy\b', 'estoy'), (r'\btamos\b', 'estamos'),
    (r'\bta\s+(?=(?:bien|bueno|buena|listo|lista|malo|mala|raro|rara|fome)\b)', 'está '),
    (r'\bqu(?:er[ií]s|er[eé]is)\b', 'quieres'), (r'\bten[ií]s\b|\bten[eé]is\b', 'tienes'),
    (r'\bpod[ií]s\b|\bpod[eé]is\b', 'puedes'), (r'\bsab[ií]s\b|\bsab[eé]is\b', 'sabes'),
    (r'\best[aá][ií]s?\b|\bestay\b', 'estás'), (r'\bhac[ií]s\b|\bhac[eé]is\b', 'haces'),
    (r'\bpod[ií]\b(?=\s+(?:poner|abrir|cerrar|subir|bajar|decir|buscar|hacer|mostrar|cambiar|parar)\w*)', 'puedes'),
    (r'\bponeme\b', 'ponme'), (r'\bponele\b', 'ponle'), (r'\bponela\b', 'ponla'), (r'\bponelo\b', 'ponlo'),
    (r'\bdecime\b', 'dime'), (r'\bdecile\b', 'dile'), (r'\bmostrame\b', 'muéstrame'), (r'\bmostrale\b', 'muéstrale'),
    (r'\babrime\b', 'ábreme'), (r'\bcerrame\b', 'ciérrame'), (r'\bcontame\b', 'cuéntame'),
    (r'\beh(te|ta|to|tos|tas)\b', r'es\1'), (r'\behtá\b', 'está'),
    (r'\bvamo\b(?!s)', 'vamos'), (r'\bentonce\b(?!s)', 'entonces'), (r'\bnomah\b', 'nomás'),
    # "pon enseguida la música" = "pon la música" (tras el verbo del comienzo sobra); en otra parte = "ahora"
    (r'^(\W*[a-záéíóúñ]+)\s+(?:al\s+tiro|altiro|al\s+toque|altoque)\b\s*,?', r'\1 '),
    (r'\b(?:al\s+tiro|altiro|al\s+toque|altoque)\b', 'ahora'),
]
_PALABRAS = [(re.compile(p, re.I), a) for p, a in _PALABRAS]


def _con_mayuscula(original, nuevo):
    """Si la frase empezaba con mayúscula, la nueva también."""
    o = original.lstrip(' ¿¡"\'')
    n = nuevo.lstrip(' ¿¡"\'')
    if o[:1].isupper() and n[:1].islower():
        i = len(nuevo) - len(n)
        return nuevo[:i] + n[:1].upper() + n[1:]
    return nuevo


def normalizar(texto):
    """Frase chilena -> frase "neutra" para entender la orden. Devuelve el mismo texto si no hay nada que cambiar,
 si trae "tonto"/"weá" (charla con otra persona) o si quedaría vacía."""
    if not texto or not isinstance(texto, str):
        return texto
    if _CHARLA.search(texto):
        return texto
    t = str(texto)
    for _ in range(2):                                   # "ya , porfa, pon..." (dos muletillas seguidas)
        t = _INICIO.sub(r'\1', t)
    for _ in range(2):                                   # "... enseguida " / "..., , entiendes?"
        t = _FINAL.sub('', t)
    t = _PO_MEDIO.sub('', t)
    for patron, a in _PALABRAS:
        t = patron.sub(a, t)
    t = re.sub(r'\s+([,.;:!?])', r'\1', t)
    t = re.sub(r',\s*([.!?])', r'\1', t)
    t = re.sub(r'\s{2,}', ' ', t).strip()
    if not re.search(r'\w', t):                          # era solo "" / "entiendes": se deja como estaba
        return texto
    return _con_mayuscula(texto, t) if t != texto else texto


# ------------------------------------------------------------------ texto guía de Whisper
# palabras chilenas y nombres que el usuario dice seguido y Whisper escribía mal ("Cloud Code", "Petente",
# "Chaltier", "desmoteate", "Kazaneteto"): con verlos escritos en la guía, Whisper los escribe bien
# Medición 20-11 (35 audios reales, CPU): con ruido o sin voz Whisper "inventa" frases copiadas de la guía; con
# órdenes ("Abre ... el NTE") y la lista de proyectos salía "el NTE, el NTE..." o "Proyecto Alfa, Proyecto Beta...".
# Por eso aquí van solo palabras sueltas (sin verbos de orden) y los proyectos quedan APAGADOS por defecto.
FRASE_CHILENA = 'Ya po, cachai, altiro, la pega. Claude Code, NTE, LoL, Claude, Claude.'


def _proyectos(carpeta, maximo=6):
    """Nombres cortos de los proyectos vigentes (memoria\\proyectos_alias.json), para la guía de Whisper."""
    try:
        with open(os.path.join(carpeta, 'memoria', 'proyectos_alias.json'), encoding='utf-8') as f:
            datos = json.load(f)
    except Exception:
        return []
    salida = []
    for p in datos.get('proyectos', []) if isinstance(datos, dict) else []:
        if not isinstance(p, dict) or not p.get('vigente', True) or p.get('antiguo'):
            continue
        nombre = str(p.get('nombre') or '').strip()
        if nombre and len(nombre) <= 16 and nombre not in salida:
            salida.append(nombre)
        if len(salida) >= maximo:
            break
    return salida


def prompt_voz(base, carpeta=None, proyectos=False):
    """VOZ_PROMPT + la frase chilena (+ los proyectos vigentes solo con proyectos=True: config
 "whisper_prompt_proyectos", apagado). Whisper usa como máximo 223 fichas de guía: queda en ~150."""
    texto = (base or '').rstrip()
    texto = (texto + ' ' + FRASE_CHILENA).strip()
    if proyectos and carpeta:
        nombres = _proyectos(carpeta)
        if nombres:
            texto += ' Proyectos: ' + ', '.join(nombres) + '.'
    return texto
