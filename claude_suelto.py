"""04-12 (mejora 4 de informes\\Ideas y planes\\ideas_uso_real_20261203.md; historial "Claude suelto con video:
respuesta muda"; respaldos _antes_claude_suelto_20261204).

Antes: un "Claude" suelto (sin orden; claudia.log "Tú: Claudia.") se contestaba en voz alta con "¿Sí? Dime." En 2 días
hubo 18, casi todos con un video, anime o canción sonando (la mayoría "Oí "Claude" al final de otra voz"), y ese "¿Sí?"
en voz alta lo obligaba a escribir "cállate" (el 02-12 18:10 eso canceló Senbonzakura mientras se preparaba).

Ahora, si suena algo de fondo, la respuesta es MUDA: el globo dice "¿Sí?", la chibi pone cara de escuchar y Claude
sigue escuchando la orden unos segundos (`claude_suelto_escucha_s`) sin decir nada. Si después dices la orden, todo
igual que antes. Sin nada sonando, o escrito, o con el atajo de teclado: igual que antes ("¿Sí? Dime.").

Claves (valor por defecto en el código; no hace falta tocar config.json):
- `claude_suelto_mudo` (true): false = como antes (siempre en voz alta).
- `claude_suelto_mudo_otra_voz` (true): un "Claude" oído al final o a mitad de otra voz (2.ª revisión) cuenta como
 "algo sonando" aunque no se detecte el video (09:55, 11:11, 18:01 del 02-12: anime/tele que no se detectó).
- `claude_suelto_escucha_s` (8): segundos que sigue escuchando la orden sin que repitas "Claude".
Sin dependencias de Claudia: se prueba solo (pruebas\\prueba_claude_suelto.py)."""

# vías por voz (VIA_TURNO de claudia.py); 'escrito' y 'mano' (atajo, clic) nunca son mudas
VIAS_VOZ = ('nombre', 'segunda', 'solo_nombre', 'seguimiento', 'pregunta')
GLOBO = '¿Sí?'


def decidir(cfg, via, video='', musica='', cancion=False, cancion_pausada=False):
    """(mudo, motivo). `video` = lo que da _video_sonando ('video', 'pantalla completa', 'modo anime' o ''),
 `musica` = 'música' | 'video' | '' (tmp\\musica.json), `cancion` = Claude prepara una canción, `cancion_pausada` =
 su canción quedó en pausa por el despertar (ahí se deja como antes: dice "¿Sí?" y la canción sigue)."""
    cfg = cfg or {}
    if not cfg.get('claude_suelto_mudo', True):
        return False, ''
    if via not in VIAS_VOZ or cancion_pausada:
        return False, ''
    if video:
        return True, 'video sonando (%s)' % video
    if cancion:
        return True, 'preparo una canción'
    if musica:
        return True, '%s sonando' % musica
    if via == 'segunda' and cfg.get('claude_suelto_mudo_otra_voz', True):
        return True, '"Claude" oída al final de otra voz'
    return False, ''


def segundos(cfg):
    """Segundos de escucha tras el "¿Sí?" mudo (entre 3 y 30; 8 por defecto)."""
    try:
        s = float((cfg or {}).get('claude_suelto_escucha_s', 8))
    except (TypeError, ValueError):
        s = 8.0
    return max(3.0, min(30.0, s))
