"""Conversaciones más fluidas con Claude (12-11, respaldos _antes_fluidez_20261112; historial "Conversación fluida").

Lo que se vio en claudia.log (04-11 a 12-11):
 1. La charla "sin herramientas" (perfil 'charla', B5 del 04-11) va SIN conversación: cada frase de charla le
 llegaba a Claude sin nada de lo anterior ("Claude" -> "Mal, fue de... de Navidad" = "¿a qué te refieres?";
 "Claudia" -> "Te la mando" = otro saludo). Ahora el pedido lleva las últimas frases (del historial del chat,
 memoria\\historial_chat.jsonl) de los últimos minutos: ~60-150 tokens.
 2. Respuestas de charla largas y "de asistente": 3 frases con cierre "Si necesitas algo más, me llamas", "En cuanto
 esté listo, me encargo", repetir lo que dijo el usuario en tercera persona ("por lo que me cuenta, la voz le
 suena aceptable"). Ahora una regla corta de conversación en el prompt (`PROMPT`).
 3. Tras una respuesta de charla que no termina en pregunta había que volver a decir "Claude". Ahora, si el turno
 fue conversación con Claude, escucha unos segundos más sin el nombre (`ventana_auto`).
 4. En la charla seguida ("Claude, conversemos") lo que contabas sin pregunta ni orden ("hoy tuve un día pesado")
 lo botaba el filtro "no era para mí" (para_mi.tras_interprete: llegaba como 'seguimiento'). Ahora en la charla
 seguida se confía en lo oído (ya lo revisan "solo mi voz", el relleno y el ruido), y en la ventana corta
 automática pasa si el intérprete está seguro de que es conversación (`acepta_en_ventana`).
Solo lógica, sin dependencias de claudia.py (lo prueba pruebas\\prueba_fluidez.py).
"""
import re
import time
import unicodedata

# regla de conversación para el prompt de sistema (~90 tokens; va en el prompt, así se cachea)
# 26-11 (charla natural, _antes_charla_natural_20261126): misma idea, más corta y con lo visto en la semana (19 al
# 26-11): respuestas de 3-5 frases que decían 2 veces lo mismo, "Lo siento"/"Disculpe"/"Perdone" de entrada,
# ofrecimientos de asistente ("¿Quiere que...?", "si lo desea") y el apodo ("mi señor") en cada respuesta.
PROMPT = (
    'Conversación: si el usuario solo conversa o cuenta algo (no pide nada), contesta como amiga en una charla '
    'hablada: 1 frase corta (2 como máximo) que reaccione a lo que dijo; solo a veces una pregunta corta de vuelta. '
    'No digas dos veces lo mismo, no resumas lo que dijo ni hables de él en tercera persona, no pidas disculpas, no '
    'ofrezcas ayuda ("¿quieres que...?", "si necesitas algo") y no repitas muletilla ni apodo en cada respuesta. '
    '[Interpretación: ...] y [Lo último que hablaron: ...] son solo pistas: no las cites.')


def _norm(t):
    t = unicodedata.normalize('NFKD', str(t or '').lower())
    t = ''.join(c for c in t if not unicodedata.combining(c))
    return re.sub(r'\s+', ' ', re.sub(r'[^\w\s]', ' ', t)).strip()


def _corto(t, n):
    t = re.sub(r'\s+', ' ', str(t or '')).strip()
    return t if len(t) <= n else t[:n - 1].rstrip() + '…'


def contexto_reciente(mensajes, ahora=None, minutos=5.0, max_msgs=6, max_chars=160, desde_t=0.0, excluir_texto=''):
    """Línea "[Lo último que hablaron: Usuario: ... / Tú: ...]" con lo conversado en los últimos `minutos` (o '' si
 no hay nada). `mensajes` = historial_chat.leer() (más viejos primero; roles 'tu', 'claude', 'aviso').
 El pedido actual ya está en el historial como el último 'tu': se corta desde ahí (lo que viene después es de
 este mismo turno). `desde_t` > 0: solo lo posterior (con conversación abierta: lo que Claude no vio, como las
 respuestas locales). `excluir_texto` = la última respuesta de Claude: sus frases se anotan en el historial al
 SONAR (pueden quedar después de `desde_t`) y Claude ya las tiene en su conversación: no se repiten."""
    ahora = time.time() if ahora is None else float(ahora)
    lista = [m for m in (mensajes or []) if isinstance(m, dict) and m.get('rol') in ('tu', 'claude')]
    excl = _norm(excluir_texto)
    if excl:
        lista = [m for m in lista if not (m.get('rol') == 'claude' and _norm(m.get('texto')) and
                                          _norm(m.get('texto')) in excl)]
    ult_tu = max((i for i, m in enumerate(lista) if m.get('rol') == 'tu'), default=None)
    if ult_tu is None:
        return ''
    lista = lista[:ult_tu]
    limite = max(ahora - float(minutos) * 60, float(desde_t or 0))
    lista = [m for m in lista if float(m.get('t') or 0) > limite and str(m.get('texto') or '').strip()]
    # una sola línea por rol seguido (Claude dice 2-3 frases): se juntan
    juntas = []
    for m in lista:
        txt = str(m.get('texto') or '').strip()
        if juntas and juntas[-1][0] == m['rol']:
            juntas[-1][1] = juntas[-1][1] + ' ' + txt
        else:
            juntas.append([m['rol'], txt])
    juntas = juntas[-int(max_msgs):] if max_msgs else juntas
    if not juntas or all(r == 'claude' for r, _ in juntas):
        return ''               # solo avisos o frases sueltas de Claude: no es una conversación
    partes = ['%s: %s' % ('Usuario' if r == 'tu' else 'Tú', _corto(t, max_chars)) for r, t in juntas]
    return '[Lo último que hablaron (contexto, no lo repitas): %s]\n' % ' / '.join(partes)


def es_turno_charla(n, acciones=None, respuesta='', parece_orden=None):
    """¿El turno fue conversación con Claude (no una orden)? n = lo que dijo el usuario (normalizado).
 Sin acciones, con respuesta, sin [CONFIRMAR] y sin verbo de orden (parece_orden = para_mi.parece_orden)."""
    if acciones or not str(respuesta or '').strip() or '[CONFIRMAR]' in str(respuesta):
        return False
    base = str(n or '').split('\n[', 1)[0]
    if not base.strip():
        return False
    try:
        if parece_orden is not None and parece_orden(_norm(base)):
            return False
    except Exception:
        return False
    return True


def charla_viva(tiempos, cfg, ahora=None):
    """02-12 (conversación natural 2): True si en los últimos `fluidez_viva_min` (4) minutos hubo al menos
 `fluidez_viva_turnos` (2) turnos de conversación (la charla está "viva")."""
    ahora = time.time() if ahora is None else float(ahora)
    minutos = float(cfg.get('fluidez_viva_min', 4) or 0)
    n = sum(1 for t in (tiempos or ()) if ahora - float(t) <= minutos * 60)
    return minutos > 0 and n >= int(cfg.get('fluidez_viva_turnos', 2) or 2)


def ventana_auto(cfg, t_charla, ahora=None, bloqueo='', seguir=0.0, a_distancia=False, viva=False):
    """Segundos de escucha sin "Claude" tras un turno de conversación con Claude (0 = no abre nada).
 cfg: "fluidez_ventana_charla" (true), "fluidez_ventana_s" (7). Solo si el turno recién terminado fue de
 charla (`t_charla` de hace < 120 s), sin bloqueo (juego, música, video, llamada) ni desde el celular.
 02-12: con la charla viva (`charla_viva`) la ventana es `fluidez_ventana_viva_s` (12): ya van varias seguidas."""
    if not cfg.get('fluidez_ventana_charla', True) or a_distancia or bloqueo:
        return 0.0
    ahora = time.time() if ahora is None else float(ahora)
    if not t_charla or ahora - float(t_charla) > 120:
        return 0.0
    s = float(cfg.get('fluidez_ventana_s', 7) or 0)
    if viva:
        s = max(s, float(cfg.get('fluidez_ventana_viva_s', 12) or 0))
    return s if s > float(seguir or 0) else 0.0


def acepta_en_ventana(cfg, tipo, confianza, n):
    """Frase oída en la ventana corta automática (no en la charla seguida) que el filtro "no era para mí" iba a botar
 tras el intérprete: pasa si el intérprete está seguro de que es conversación ('claude' con confianza >=
 "fluidez_ventana_conf" 0,8) y trae al menos 3 palabras. Los relatos con otra persona los sigue mirando para_mi
 antes del intérprete."""
    if not cfg.get('fluidez_ventana_charla', True):
        return False
    try:
        conf = float(confianza or 0)
    except (TypeError, ValueError):
        return False
    return (tipo == 'claude' and conf >= float(cfg.get('fluidez_ventana_conf', 0.8))
            and len(str(n or '').split()) >= 3)
