"""Tarjeta "Aire" de la app del celular (app 1.23, 28-11; historial "App 1.23: tarjeta Aire (28-11)").

Lo usa celular_servidor.py (GET /aire y POST /aire/orden) a través de claudia.py. NO habla con tinytuya: todo pasa
por aire_pieza.Aire (leer / hacer), así el automático de noche se entera de los cambios a mano (al_manual) igual que
con la voz. Claude NO habla por estos botones (de noche el usuario puede estar durmiendo): la frase vuelve a la app.

Para no molestar al aire (cada orden puede pitar):
- GET lee el aparato a lo más cada LEER_CADA_S (aunque haya dos celulares mirando); leer no cambia nada.
- Una orden que no cambiaría nada (prender lo prendido, "Frío" estando en frío, la misma temperatura...) NO se manda.
- Con el aire apagado no se cambian modo, velocidad ni temperatura (eso lo prendería): primero "Prender".
- En ventilador no se manda temperatura (el aparato la ignora).
- Interruptores del automático de noche/día y el temporizador no mandan nada al aparato.
"""
import math
import threading
import time

LEER_CADA_S = 15            # GET /aire: lectura del aparato guardada 15 s
FRESCO_S = 30               # antes de una orden: lo leído vale si tiene menos de 30 s (si no, se relee)
ORDENES = ('prender', 'apagar', 'temp', 'modo', 'velocidad', 'apagar_en', 'quitar_timer', 'noche', 'auto',
           'rapido',                 # 29-11: botón "Enfriar rápido" (= "Claude, enfría rápido")
           'sleep', 'sleep_off')     # 04-12 (app 1.37): botón "Sleep" (el sleep del aparato, DP 15; aire_pieza._sleep)
MODOS_APP = ('frio', 'ventilador')          # deshumidificar NO (al usuario no le gusta: junta agua)
VELS_APP = ('baja', 'alta')
TIMER_MIN, TIMER_MAX = 10, 480
NOMBRE_MODO = {'frio': 'frío', 'ventilador': 'ventilador', 'seco': 'deshumidificar', 'auto': 'auto'}   # 01-12: sin calor


class AireCelular:
    """aire = aire_pieza.Aire; obtener_auto() -> aire_auto.AireAuto o None (al crearse se engancha en aire.auto)."""

    def __init__(self, aire, obtener_auto=None, reloj=time.time, log=None):
        self.aire = aire
        self.obtener_auto = obtener_auto or (lambda: None)
        self.reloj = reloj
        self.log = log or (lambda *a: None)
        self.lock = threading.Lock()
        self.leido = None                 # último {prendido, temp, temp_actual, modo, velocidad} leído
        self.t_leido = 0.0
        self.error = ''

    # ------------------------------------------------- automático
    def _auto(self):
        if getattr(self.aire, 'auto', None) is None:
            try:
                self.obtener_auto()
            except Exception as e:
                self.log('Celular: aire automático no disponible (%s)' % str(e)[:80])
        return getattr(self.aire, 'auto', None)

    # ------------------------------------------------- leer (con caché)
    def _leer(self, max_edad):
        """Lee el aparato si lo guardado tiene más de max_edad s. Devuelve (dict, leído_ok)."""
        ahora = self.reloj()
        with self.lock:
            if self.leido is not None and ahora - self.t_leido < max_edad:
                return dict(self.leido), not self.error
            try:
                with self.aire.lock:
                    r = self.aire.leer()
                self.leido, self.t_leido, self.error = dict(r), ahora, ''
                return dict(r), True
            except Exception as e:
                self.error = 'No pude hablar con el aire. ¿Está enchufado y con wifi?'
                self.t_leido = ahora           # no reintentar en cada pedido: espera LEER_CADA_S igual
                try:
                    self.aire._olvidar_aparato()
                except Exception:
                    pass
                self.log('Celular: no pude leer el aire (%s)' % (type(e).__name__ + ': ' + str(e)[:80]))
                base = dict(self.leido or {})
                for k in ('prendido', 'temp', 'modo', 'velocidad', 'sleep'):
                    if self.aire.estado.get(k) is not None:
                        base[k] = self.aire.estado.get(k)
                self.leido = base
                return dict(base), False

    # ------------------------------------------------- GET /aire
    def estado(self):
        au = self._auto()
        d = {'ok': True, 'conectado': False, 'mensaje': '', 'modos': list(MODOS_APP), 'velocidades': list(VELS_APP)}
        d.update(self._auto_datos(au))
        no = self.aire.listo()
        if no:
            d['mensaje'] = no
            return d
        r, ok = self._leer(LEER_CADA_S)
        return self._armar(d, r, ok)

    def _auto_datos(self, au):
        if au is None:
            return {'noche': None, 'auto': None, 'dormir': False, 'resumen': ''}
        ahora = self.reloj()
        try:
            resumen = au.resumen() or ''
        except Exception:
            resumen = ''
        mh = float(au.estado.get('manual_hasta') or 0)
        return {'noche': bool(au.noche_activo()), 'auto': bool(au.activo()), 'dormir': bool(au.estado.get('dormir')),
                'en_noche': bool(au.en_noche(ahora)), 'noche_desde': str(au.c('aire_noche_desde') or '23:00'),
                'noche_hasta': str(au.c('aire_noche_hasta') or '09:00'),
                'manual_min': int((mh - ahora) // 60) if mh > ahora else 0, 'resumen': resumen}

    def _al_apagar(self):
        try:
            import aire_pieza
            return aire_pieza.modo_al_apagar(self.aire.cfg())
        except Exception:
            return 'avisar'

    def _armar(self, d, r, ok):
        lo, hi = self.aire.rango()
        a = float(self.aire.estado.get('apagar_a') or 0)
        falta = int(math.ceil((a - self.reloj()) / 60.0)) if a > self.reloj() else 0
        d.update({'conectado': True, 'leido': bool(ok), 'error': '' if ok else (self.error or ''),
                  'prendido': r.get('prendido'), 'modo': r.get('modo'), 'temp': r.get('temp'),
                  'temp_actual': r.get('temp_actual'), 'velocidad': r.get('velocidad'),
                  'sleep': r.get('sleep'),          # 04-12 (app 1.37): None = no se sabe (aire sin DP 15)
                  'apagar_en_min': falta, 'rango': [lo, hi],
                  # 02-12 (app 1.31): hora exacta del apagado (epoch y HH:MM del PC) y topes del temporizador
                  'apagar_a': a if falta else 0,
                  'apagar_hora': time.strftime('%H:%M', time.localtime(a)) if falta else '',
                  'timer_min': TIMER_MIN, 'timer_max': TIMER_MAX,
                  # 02-12 tarde (app 1.32, _antes_timer_aparato_20261202): qué hace el PC con un temporizador
                  # pendiente si lo apagan (el aire no tiene temporizador propio por wifi)
                  'timer_al_apagar': self._al_apagar(),
                  'hace_s': int(max(0, self.reloj() - self.t_leido)) if self.t_leido else None,
                  'hora': time.strftime('%H:%M', time.localtime(self.reloj()))})
        return d

    # ------------------------------------------------- POST /aire/orden
    def orden(self, orden, valor=None):
        """-> (código HTTP, dict). dict = {ok, enviado (se mandó algo al aparato), dijo, estado}."""
        orden = str(orden or '')
        if orden not in ORDENES:
            return 400, {'error': 'Orden desconocida.'}
        if orden in ('noche', 'auto'):
            return self._interruptor(orden, valor)
        no = self.aire.listo()
        if no:
            return 409, {'error': no}
        r, _ok = self._leer(FRESCO_S)
        prendido = r.get('prendido')
        o = None
        nada = ''
        if orden == 'prender':
            o, nada = {'accion': 'prender'}, ('El aire ya está prendido.' if prendido is True else '')
        elif orden == 'apagar':
            o, nada = {'accion': 'apagar'}, ('El aire ya está apagado.' if prendido is False else '')
        elif orden == 'temp':
            try:
                t = int(valor)
            except (TypeError, ValueError):
                return 400, {'error': 'Temperatura no válida.'}
            lo, hi = self.aire.rango()
            if not lo <= t <= hi:
                return 400, {'error': 'La temperatura va entre %d y %d.' % (lo, hi)}
            if prendido is False:
                nada = 'El aire está apagado: préndelo primero.'
            elif r.get('modo') == 'ventilador':
                nada = 'En ventilador no se usa la temperatura: pásalo a Frío primero.'
            elif r.get('temp') == t:
                nada = 'El aire ya está a %d grados.' % t
            o = {'accion': 'ajustar', 'temp': t}
        elif orden == 'modo':
            if valor not in MODOS_APP:
                return 400, {'error': 'Ese modo no está en la app.'}
            if prendido is False:
                nada = 'El aire está apagado: préndelo primero.'
            elif r.get('modo') == valor:
                nada = 'El aire ya está en %s.' % NOMBRE_MODO[valor]
            o = {'accion': 'ajustar', 'modo': valor}
        elif orden == 'velocidad':
            if valor not in VELS_APP:
                return 400, {'error': 'Esa velocidad no está en la app.'}
            if prendido is False:
                nada = 'El aire está apagado: préndelo primero.'
            elif r.get('velocidad') == valor:
                nada = 'El aire ya está en velocidad %s.' % valor
            o = {'accion': 'ajustar', 'velocidad': valor}
        elif orden == 'apagar_en':
            try:
                m = int(valor)
            except (TypeError, ValueError):
                return 400, {'error': 'Minutos no válidos.'}
            if not TIMER_MIN <= m <= TIMER_MAX:
                return 400, {'error': 'El temporizador va entre %d minutos y %d horas.' % (TIMER_MIN, TIMER_MAX // 60)}
            if prendido is False:
                nada = 'El aire ya está apagado.'
            o = {'accion': 'temporizador', 'minutos': m}
        elif orden == 'quitar_timer':
            o = {'accion': 'temporizador', 'minutos': 0}
        elif orden in ('sleep', 'sleep_off'):   # 04-12 (app 1.37): el sleep del aparato; nunca lo prende
            poner = orden == 'sleep'
            if prendido is False:
                nada = 'El aire está apagado: préndelo primero.' if poner else 'El aire está apagado, así que no tiene sleep.'
            elif r.get('sleep') is poner:
                nada = 'El aire ya estaba en modo sleep.' if poner else 'El aire no tenía el sleep puesto.'
            elif poner and r.get('modo') in ('ventilador', 'seco'):
                nada = 'En %s el aire no usa el modo sleep: solo funciona en frío. Pásalo a Frío primero.' %                     NOMBRE_MODO.get(r.get('modo'), r.get('modo'))
            o = {'accion': orden}
        elif orden == 'rapido':             # 29-11: prende aunque esté apagado (frío al mínimo, alta, sin sleep)
            o = {'accion': 'rapido'}
            if valor is not None:
                try:
                    m = int(valor)
                except (TypeError, ValueError):
                    return 400, {'error': 'Minutos no válidos.'}
                if not 1 <= m <= 180:
                    return 400, {'error': 'El enfriado rápido va entre 1 y 180 minutos.'}
                o['minutos'] = m
        if nada:
            self.log('Celular: aire %s %s -> no mando nada (%s)' % (orden, '' if valor is None else valor, nada))
            return 200, {'ok': True, 'enviado': False, 'dijo': nada, 'estado': self._estado_sin_leer()}
        self._auto()                        # que el automático se entere del cambio a mano (no pelea por 2 h)
        self.aire._nada = False
        frase = self.aire.hacer(o)
        enviado = orden not in ('apagar_en', 'quitar_timer') and not getattr(self.aire, '_nada', False)
        if orden in ('sleep', 'sleep_off'):
            if getattr(self.aire, 'pregunta', None) == 'sleep_frio':   # la app no puede contestar "¿Lo paso a frío?"
                self.aire.pregunta = None
                frase = frase.replace(' ¿Lo paso a frío?', ' Pásalo a Frío primero.')
        self.log('Celular: aire %s %s -> %s' % (orden, '' if valor is None else valor, frase[:120]))
        with self.lock:
            if frase.startswith('Uy, no pude'):
                self.t_leido = 0.0          # se perdió la conexión: el próximo GET relee
            else:
                base = dict(self.leido or {})
                for k in ('prendido', 'temp', 'modo', 'velocidad', 'sleep'):
                    if self.aire.estado.get(k) is not None:
                        base[k] = self.aire.estado.get(k)
                self.leido = base
                self.t_leido = self.reloj()
                self.error = ''
        return 200, {'ok': True, 'enviado': enviado, 'dijo': frase, 'estado': self._estado_sin_leer()}

    def _interruptor(self, orden, valor):
        au = self._auto()
        if au is None:
            return 409, {'error': 'El automático del aire se activa cuando reinicies Claudia.'}
        si = valor is True or str(valor).lower() in ('1', 'true', 'si', 'sí', 'on')
        actual = au.noche_activo() if orden == 'noche' else au.activo()
        nombre = 'automático de noche' if orden == 'noche' else 'automático de día'
        if bool(actual) == si:
            dijo = 'El %s ya estaba %s.' % (nombre, 'activado' if si else 'apagado')
        else:
            acc = (orden + '_on') if si else (orden + '_off')
            dijo = au.orden({'accion': acc}) or ''
            self.log('Celular: aire %s %s' % (nombre, 'activado' if si else 'apagado'))
        return 200, {'ok': True, 'enviado': False, 'dijo': dijo, 'estado': self._estado_sin_leer()}

    def _estado_sin_leer(self):
        """El estado para la app tras una orden, sin volver a leer el aparato."""
        d = {'ok': True, 'conectado': False, 'mensaje': '', 'modos': list(MODOS_APP), 'velocidades': list(VELS_APP)}
        d.update(self._auto_datos(getattr(self.aire, 'auto', None)))
        no = self.aire.listo()
        if no:
            d['mensaje'] = no
            return d
        with self.lock:
            r = dict(self.leido or {})
            ok = not self.error
        for k in ('prendido', 'temp', 'modo', 'velocidad', 'sleep'):
            if r.get(k) is None and self.aire.estado.get(k) is not None:
                r[k] = self.aire.estado.get(k)
        return self._armar(d, r, ok)


_ACTUAL = None


def obtener(aire, obtener_auto=None, log=None):
    global _ACTUAL
    if _ACTUAL is None or _ACTUAL.aire is not aire:
        _ACTUAL = AireCelular(aire, obtener_auto=obtener_auto, log=log)
    return _ACTUAL
