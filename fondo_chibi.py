"""Fondo detrás de la chibi (25-11, respaldos _antes_fondos_20261125; docs\\HISTORIAL_TECNICO.md "Fondo detrás de la chibi").

La imagen y las reglas de cuándo se ve están en avatar3d\\fondo_chibi.js (hora + estación de Chile) y avatar3d\\main.js
(revisarFondo: nunca en la partida de LoL, juego en pantalla completa ni transmitiendo en la principal). Aquí, SIN
tokens, solo se entiende la voz: "Claude, ponte fondo" / "quita el fondo" -> config.json "chibi_fondo" (false por defecto).
"""
import re

# frase YA normalizada (minúsculas, sin tildes ni signos, como claudia.normalizar)
_PRE = r'^(?:(?:oye|claude|claude|ya|ahora|porfa|por favor|mejor|y|a ver|claude|claude)\s+)*'
_SUF = r'(?:\s+(?:por favor|porfa|claude|claude|un rato|ahora|de nuevo|otra vez|detras|atras|de atras|'
_SUF += r'detras de ti|en la chibi|a la chibi))*$'
_FONDO = r'(?:un |el |tu |la |algun |algo de )?(?:fondo|fondito|paisaje|escenario|habitacion de fondo)'
# ("fondo de pantalla" NO: es el de Windows / Wallpaper Engine; "quítale el fondo" tampoco: suena a editar una imagen)
RE_PONER = re.compile(_PRE + r'(?:ponte|pon(?:le|me)?|activa|muestra(?:me)?|usa|quiero|vuelve a poner(?:te)?|'
                      r'enciende|prende)\s+' + _FONDO + _SUF)
RE_QUITAR = re.compile(_PRE + r'(?:quitate|quita|sacate|saca|apaga|desactiva|esconde|borra|no quiero|'
                       r'no (?:me )?(?:pongas|muestres))\s+' + _FONDO + _SUF
                       + r'|' + _PRE + r'sin fondo' + _SUF)


def pedido_voz(n):
    """'poner' | 'quitar' | None. n = frase ya normalizada."""
    t = re.sub(r'\s+', ' ', str(n or '')).strip()
    if not t:
        return None
    if RE_QUITAR.match(t):
        return 'quitar'
    if RE_PONER.match(t):
        return 'poner'
    return None
