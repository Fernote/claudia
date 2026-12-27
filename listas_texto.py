"""Listas en el texto mostrado (16-11, pedido del usuario: "las encargos o reuniones me las dé en listado, como lo
hace el Shift+Enter, no como una línea de información continua").

La VOZ no cambia: Claude sigue diciendo la frase de corrido. Solo el TEXTO que se ve (globo de Claude, recuadro de
historial, app del celular) sale con un elemento por línea y viñeta "• ".

Dos formas de marcar una lista:
 1. Convención de siempre de los módulos del día (encargos, dia_a_dia, mensajes, Chat, ofertas, temporizadores,
 calendario, semáforo...): los elementos van separados por "; " ("Tienes 3 encargos: A el lunes; B el martes;
 C el jueves."). para_mostrar() lo convierte en encabezado + una línea por elemento. La voz queda idéntica.
 2. Texto con saltos de línea y viñetas ("Tus encargos:\\n- A\\n- B"), p. ej. de Claude o de un módulo nuevo:
 para_voz() lo une en frases para la voz (sin "•" ni "-") y para_mostrar() deja una línea por elemento.

Sin dependencias de claudia.py (se prueba solo: pruebas\\prueba_listas_texto.py)."""
import re

VINETA = '• '
# viñeta al inicio de una línea: "- ", "* ", "• ", "· ", "1. ", "2) "
_RX_VINETA = re.compile(r'^\s*(?:[-*•·]|\d{1,2}[.)])\s+(?=\S)')
# fin de oración: . ! ? … seguido de espacio y algo que empieza oración (mayúscula, número, ¿, ¡, comillas)
_RX_ORACION = re.compile(r'(?<=[.!?…])\s+(?=[¿¡"«(]?[A-ZÁÉÍÓÚÑÜ0-9])')
_RX_PUNTOYCOMA = re.compile(r';\s+')
_MAX_ENCABEZADO = 90           # un "encabezado" más largo que esto no es encabezado (es una oración normal)


def _oraciones(linea):
    return [o for o in _RX_ORACION.split(linea.strip()) if o.strip()]


def _sin_punto(t):
    return re.sub(r'[\s.;,]+$', '', t.strip())


def _clave_valor(p):
    """'Proyecto Alfa en rojo: encargo mañana' -> True (el elemento trae su propio 'algo: detalle')."""
    i = p.find(': ')
    return 0 < i <= 60


def _lista_oracion(o):
    """(encabezado, [elementos]) si la oración es una lista con "; ", o None. Pide 2+ elementos con encabezado
 ("...: a; b") o 3+ sin encabezado (para no partir una oración normal con un punto y coma)."""
    partes = [p.strip() for p in _RX_PUNTOYCOMA.split(o) if p.strip()]
    if len(partes) < 2:
        return None
    resto = partes[1:]
    # si los demás elementos también traen "algo: detalle" (semáforo: "X en rojo: ...; Y en amarillo: ..."), el ":"
    # del primero es parte de su elemento, no un encabezado
    propios = sum(1 for p in resto if _clave_valor(p))
    cab = ''
    primero = partes[0]
    i = primero.find(': ')
    doble = i > 0 and primero.find(': ', i + 2) > 0        # "Tienes 2 encargos: Proyecto Alfa: informe; ..."
    if i > 0 and i < _MAX_ENCABEZADO and (doble or not (propios * 2 >= len(resto) and _clave_valor(primero))):
        cab, primero = primero[:i + 1].strip(), primero[i + 2:].strip()
    elif primero.endswith(':'):
        cab, primero = primero, ''
    if not cab and len(partes) < 3 and not all(_clave_valor(p) for p in partes):
        return None            # 2 trozos sin encabezado ni "X: detalle" en cada uno = oración normal con ";"
    elementos = [_sin_punto(x) for x in [primero] + resto if _sin_punto(x)]
    if len(elementos) < 2:
        return None
    return cab, elementos


def _mostrar_linea(linea):
    """Una línea (sin saltos) -> líneas para mostrar."""
    linea = linea.strip()
    if not linea:
        return []
    m = _RX_VINETA.match(linea)
    if m:
        return [VINETA + linea[m.end():].strip()]
    salida, parrafo = [], []
    for o in _oraciones(linea):
        lst = _lista_oracion(o)
        if lst is None:
            parrafo.append(o.strip())
            continue
        if parrafo:
            salida.append(' '.join(parrafo))
            parrafo = []
        cab, elementos = lst
        if cab:
            salida.append(cab)
        salida.extend(VINETA + e for e in elementos)
    if parrafo:
        salida.append(' '.join(parrafo))
    return salida


def para_mostrar(texto):
    """Texto para el globo / historial / celular: listas con un elemento por línea y viñeta "• ". Si no hay lista,
 devuelve el texto igual (sin espacios de más)."""
    t = str(texto or '').replace('\r', '')
    if not t.strip():
        return ''
    lineas = []
    for x in t.split('\n'):
        lineas.extend(_mostrar_linea(x))
    return '\n'.join(lineas)


def es_lista(texto):
    """True si para_mostrar() la mostraría en varias líneas o con viñeta."""
    m = para_mostrar(texto)
    return '\n' in m or m.startswith(VINETA)


def para_voz(texto):
    """Texto para la voz: sin viñetas ni saltos de línea. Una lista con saltos se une en oraciones ("Tus encargos:
 A el lunes. B el martes."). Texto de una sola línea sin viñeta: tal cual (la voz no cambia)."""
    t = str(texto or '').replace('\r', '')
    if '\n' not in t and not _RX_VINETA.match(t):
        return t
    frases = []
    for x in t.split('\n'):
        x = x.strip()
        if not x:
            continue
        m = _RX_VINETA.match(x)
        if m:
            x = x[m.end():].strip()
        frases.append(x)
    if len(frases) == 1:
        return frases[0]
    salida = []
    for x in frases:
        if not re.search(r'[.!?…:;,。！？]$', x):
            x += '.'
        salida.append(x)
    return ' '.join(salida)
