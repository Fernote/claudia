# -*- coding: utf-8 -*-
""""Dilo de otra forma" (12-11-2026, idea 56 de informes\\ideas_grandes_20261112.md; respaldos
_antes_notadia_chistes_20261112).

"Dilo de otra forma" / "explícamelo más simple" / "más corto" rehace la ÚLTIMA respuesta de Claude con UN pedido aparte
a Haiku (perfil 'charla': sin herramientas ni conversación; solo va la respuesta anterior + la instrucción, nunca todo
el contexto). Si lo último que dijo Claude fue una respuesta local (sin Claude), no gasta tokens: "más corto" deja la
primera oración y lo demás responde que es lo único que sabe decir de eso (y lo repite).
Config "dilo_otra_forma" (true). Lo usa funciones_dia.py (`_otra_forma`); claudia.py guarda `Claude.ultima_resp` y
`Asistente.ultima_local_t`. Detalle en docs\\HISTORIAL_TECNICO.md "Dilo de otra forma". Prueba: pruebas\\prueba_otra_forma.py
"""
import re
import unicodedata

MAX_CHARS = 1500            # la respuesta anterior que se manda (tope de tokens)
VIGENCIA_S = 30 * 60        # una respuesta de Claude de hace más de 30 min ya no se rehace

INSTRUCCION = {
    'otra': 'dilo de otra forma, con otras palabras y el mismo sentido, igual de largo o más corto',
    'simple': 'explícalo más simple, para alguien que no es técnico, con palabras fáciles y un ejemplo cotidiano '
              'si ayuda; corto',
    'corto': 'dilo mucho más corto: una o dos frases',
}
FRASE_NADA = 'Todavía no te he dicho nada que pueda decir de otra forma.'
FRASE_UNICA = 'Eso es lo único que sé decir de eso. Te lo repito: %s'
FRASE_APAGADA = 'Tengo apagado lo de decirlo de otra forma. Se enciende en la configuración, en "dilo_otra_forma".'


def _n(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', re.sub(r'[^\w\s]', ' ', t)).strip()


_PRE = re.compile(r'^(?:(?:oye|hey|ey|ya|ok|ah|no|no entendi|no te entendi|no te cache|no cache|perdon)\s+)*'
                  r'(?:(?:claude|claude|claudia|claude|claude)\s+)?(?:(?:puedes|podrias|me puedes|me podrias)\s+)?')
_FIN = r'(?:\s+(?:porfa|por favor|claude|po|pues|entonces|mejor|nomas|no mas|un poco|eso|ya))*$'
_DE_OTRA = r'(?:de otra (?:forma|manera)|con otras palabras|distinto|diferente|de otro modo)'
_VERBOS = (r'(?:dilo|dimelo|decirlo|decirmelo|explicalo|explicamelo|explicarlo|explicarmelo|explica|explicame|'
           r'repitelo|repetirlo|cuentamelo|cuentalo|contarmelo|ponlo|plantealo|reformulalo|reformula|'
           r'responde|respondeme|contesta|contestame|repite|resume|resumelo|resumemelo|resumirlo)')
_RX = [
    ('simple', re.compile(r'^(?:' + _VERBOS + r'\s+)?(?:(?:lo|eso)\s+)?(?:mas simple|mas facil|mas sencillo|en simple|'
                          r'en palabras simples|en palabras faciles|mas facilito|como si tuviera (?:5|cinco) anos|'
                          r'para dummies|en cristiano|mas clarito|mas claro)' + _FIN)),
    ('corto', re.compile(r'^(?:' + _VERBOS + r'\s+)?(?:(?:lo|eso)\s+)?(?:mas corto|mas cortito|mas breve|en corto|'
                         r'en una frase|en pocas palabras|mas resumido|resumido)' + _FIN)),
    ('otra', re.compile(r'^(?:' + _VERBOS + r'\s+)?' + _DE_OTRA + _FIN)),
    ('otra', re.compile(r'^(?:no (?:te )?entendi|no te cache|no cache)\s+(?:' + _VERBOS + r'\s+)' + _DE_OTRA + _FIN)),
]


def entender(texto):
    """'otra' | 'simple' | 'corto' | None. Solo frases cortas (con otra cosa encima -> None: sigue a lo de siempre)."""
    n = _n(texto)
    if not n or len(n.split()) > 10:
        return None
    for crudo in (n, _PRE.sub('', n).strip()):
        for tipo, rx in _RX:
            if crudo and rx.match(crudo):
                return tipo
    return None


def pedido(respuesta, tipo):
    """El pedido aparte para Haiku: la respuesta anterior + la instrucción (nada más)."""
    r = re.sub(r'\s+', ' ', str(respuesta or '')).strip()
    if len(r) > MAX_CHARS:
        r = r[:MAX_CHARS].rsplit(' ', 1)[0] + '...'
    return ('Reescribe esta respuesta que me diste: %s. Contesta solo con la nueva versión, sin comentarios, sin '
            'marcas ni acciones.\nRespuesta anterior: «%s»' % (INSTRUCCION.get(tipo, INSTRUCCION['otra']), r))


def local(ultima_frase, tipo):
    """Respuesta sin tokens cuando lo último fue local: "más corto" = la primera oración (si hay más de una);
 lo demás = "es lo único que sé decir de eso" + la frase."""
    f = re.sub(r'\s+', ' ', str(ultima_frase or '').split('｜')[-1]).strip()
    if not f:
        return FRASE_NADA
    if tipo == 'corto':
        partes = [p for p in re.split(r'(?<=[.!?])\s+', f) if p.strip()]
        if len(partes) > 1:
            return partes[0]
    return FRASE_UNICA % f
