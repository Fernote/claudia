"""dia_extra.py (29-10): engancha agendar.py (crear/borrar/mover eventos) y transmision.py (modo transmisión) a
funciones_dia.py con 3 llamadas de una línea (entender, responder, tick), para no tocar más claudia.py ni
funciones_dia.py (otros cambios se hacen ahí en paralelo).

fd = el objeto FuncionesDia (decir, log, cfg, _en_hilo, _a_distancia, j = Claudia, J = módulo claudia).
Los objetos se crean una vez y quedan guardados en fd (las pruebas pueden poner los suyos antes:
fd._agendar_obj = agendar.Agendar(fd, cliente=<de mentira>), fd._transmision_obj = transmision.ModoTransmision(...)).
"""
try:
    import agendar
except Exception:                          # no impedir que Claudia arranque
    agendar = None
try:
    import transmision
except Exception:
    transmision = None
reuniones = None


def agenda(fd):
    a = getattr(fd, '_agendar_obj', None)
    if a is None and agendar is not None:
        try:
            a = agendar.Agendar(fd)
        except Exception as e:
            fd.log('Agendar: no pude prepararlo (%s)' % e, 'a')
            a = False
        fd._agendar_obj = a
    return a or None


def modo_transmision(fd):
    m = getattr(fd, '_transmision_obj', None)
    if m is None and transmision is not None:
        try:
            en_prueba = bool(getattr(fd.J, 'EN_PRUEBA', False))
            # pruebas: nunca mover ventanas reales ni pisar el archivo de estado que lee pc.py
            det = transmision.Detector(cfg=fd.cfg, procesos_f=lambda: set(), ventanas_f=lambda: []) \
                if en_prueba else None
            m = transmision.ModoTransmision(fd, detector=det, mover=not en_prueba,
                                            ruta_estado=None if not en_prueba else _ruta_prueba(fd))
        except Exception as e:
            fd.log('Modo transmisión: no pude prepararlo (%s)' % e, 'a')
            m = False
        fd._transmision_obj = m
    return m or None


def reunion(fd):
    """30-10: reuniones.Reuniones (se crea una vez; las pruebas ponen fd._reuniones_obj con calendario de mentira)."""
    r = getattr(fd, '_reuniones_obj', None)
    if r is None and reuniones is not None:
        try:
            r = reuniones.Reuniones(fd)
        except Exception as e:
            fd.log('Reunión: no pude prepararlo (%s)' % e, 'a')
            r = False
        fd._reuniones_obj = r
    return r or None


def _ruta_prueba(fd):
    import os
    return os.path.join(getattr(fd.J, 'BASE', '.'), 'tmp', 'prueba_transmision', 'transmision_estado.json')


def entender(fd, t):
    """True si la frase era del modo transmisión, de unirse a una reunión o de agendar (y ya se atendió)."""
    m = modo_transmision(fd)
    if m is not None and m.entender(t):
        return True
    # 30-10: unirse a reuniones (antes que agendar: "abre la reunión de las 3" no es crear un evento)
    r = reunion(fd)
    if r is not None and fd.cfg('reuniones', True) and r.entender(t):
        return True                            # reuniones

    a = agenda(fd)
    if a is not None and fd.cfg('agendar', True) and a.entender(t):
        return True
    return False


def responder(fd, texto):
    """Respuesta a "¿Agendo X...?" / "¿A qué hora?" / "¿Borro X?" (pc_pendiente ('agendar', etapa, t))."""
    pend = getattr(fd.j, 'pc_pendiente', None)
    if isinstance(pend, tuple) and pend and pend[0] == 'reunion':      # 30-10: "¿Me uno a X?" / "¿A cuál?"
        r = reunion(fd)
        return bool(r is not None and r.responder(texto))   # reunion
    if not isinstance(pend, tuple) or not pend or pend[0] != 'agendar':
        return None                            # no es mío: sigue funciones_dia como siempre
    a = agenda(fd)
    return bool(a is not None and a.responder(texto))


def tick(fd, ahora=None):
    m = modo_transmision(fd)
    if m is not None:
        m.tick(ahora)


def transmitiendo(fd):
    m = getattr(fd, '_transmision_obj', None)
    return bool(m and m.activo)
