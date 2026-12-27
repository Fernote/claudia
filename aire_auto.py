"""Modo automático del aire de la pieza (26-11, _antes_aire_auto_20261126). 0 tokens. APAGADO por config.

Necesita el aire conectado (aire_pieza.py, config "aire_pieza" true) y "aire_auto" true (lo pone la frase
"Claude, pon el aire en automático"; "quita el automático del aire" lo saca). Reglas (todas en config):
 - Prende en FRÍO a "aire_auto_temp" (24) si la pieza pasa de "aire_auto_prender_sobre" (27) grados, el usuario
 está en el PC (teclado/mouse o le habló a Claude hace menos de "aire_auto_presente_min" = 10 min) y la hora está
 entre "aire_auto_desde" y "aire_auto_hasta" ("10:00" a "01:00"; de madrugada no, salvo el modo dormir).
 Temperatura: la que mide el propio aire (DP "temp_actual") si la manda; si no, la de afuera (clima.py, Open-Meteo).
 - Apaga si no hay nadie hace "aire_auto_ausente_min" (30) min; si lo prendió el automático, también al salir del
 horario o (solo con la temperatura de afuera) cuando afuera baja a umbral - "aire_auto_histeresis" (3).
 - Nunca prende ni apaga más de una vez cada "aire_auto_entre_cambios_min" (10) min.
 - Respeta lo que hace el usuario: si lo tocó (por voz, con el control o la app Smart Life), el automático no
 pelea por "aire_auto_manual_horas" (2) horas.
Modo dormir ("pon el aire en modo dormir [por 6 horas]"): frío a la temperatura actual (o "aire_auto_temp"), sube
"aire_dormir_sube_grados" (1) cada "aire_dormir_sube_cada_min" (60) hasta "aire_dormir_tope" (27) y lo apaga a las
"aire_dormir_horas" (6). No mira horario ni teclado (estás durmiendo). Un cambio a mano lo termina.
Modo NOCHE (28-11 noche, _antes_aire_noche_20261128; config "aire_noche" true por defecto, lo pidió el usuario:
"da lo mismo si es ventilador o aire, pon lo que sea más silencioso, contrólalo tú"): entre "aire_noche_desde" (23:00)
y "aire_noche_hasta" (09:00), SIN mirar teclado ni presencia (está durmiendo) y siempre con velocidad baja:
 - apagado y la pieza pasa de "aire_noche_prender_sobre" (26) -> frío a "aire_noche_temp" (25) + velocidad baja;
 - en frío y la pieza baja a "aire_noche_ventilador_bajo" (24) -> ventilador + velocidad baja (sin compresor: lo más
 silencioso que sigue moviendo aire; no lo apaga para que la pieza no vuelva a calentarse de golpe);
 - en ventilador y la pieza pasa de 26 otra vez -> frío 25 baja; en frío/ventilador con velocidad alta -> baja;
 en frío más helado que 25 -> 25 (menos compresor). Nunca lo apaga; otros modos (seco, auto) no se tocan.
 - 1 cambio cada "aire_noche_entre_cambios_min" (30) como mucho (cada orden puede pitar); si el aparato ya está como
 corresponde no manda nada; si lo cambian a mano no pelea por "aire_noche_manual_horas" (2).
 - Sin voz ni avisos: solo claudia.log "Aire noche: ...". Dentro del horario de noche manda la noche (no el automático
 de día ni su apagado por ausencia); el modo dormir, si está puesto, manda sobre los dos.
SIN DESHUMIDIFICAR (28-11, _antes_aire_sin_dyr_20261128; config "aire_sin_seco" true por defecto, lo pidió el
usuario: "no quiero que junte agua NUNCA"): a TODA hora, aunque el automático y la noche estén apagados, cada vuelta
lee el aire (solo leer) y si está prendido en 'Dyr' (seco) manda UNA orden: modo frío, sin tocar temperatura ni
velocidad. Si el aparato no obedece, reintenta como mucho 1 vez cada "aire_sin_seco_reintento_min" (10). No cuenta
como cambio a mano (no congela la noche ni el automático). Registro "Aire sin seco: ..." en claudia.log; de día
(fuera de 23-09) Claude dice "Le saqué el modo deshumidificar al aire." como mucho 1 vez cada "aire_sin_seco_aviso_min"
(60). Por voz o la app, aire_pieza.Aire.hacer niega el modo seco (FRASE_SIN_SECO).
RÁFAGAS (09-12, _antes_aire_rafagas_20261209; config "aire_rafagas", false por defecto): con el aire APAGADO y la pieza
sobre "aire_rafagas_sobre" (= aire_auto_prender_sobre), usuario presente y dentro de aire_auto_desde/hasta -> el mismo
"enfría rápido" (15 min y se apaga solo) + aviso corto por voz; de noche (aire_noche_desde/hasta, sin presencia) ráfaga
suave (frío aire_noche_temp, velocidad baja, sleep) por "aire_rafagas_noche_min" (30), sin voz. Repite cada
"aire_rafagas_cada_min" (60) desde que se prendió. No corre si aire_auto está activo; de noche manda aire_noche si está.
Estado propio: memoria\\aire_auto.json (manual_hasta, ultimo_cambio, dormir, noche_puesto, sin_seco_espera_hasta...).
Prueba: pruebas\\prueba_aire_auto.py (aparato y reloj falsos).
"""
import datetime as dt
import json
import os
import threading
import time

BASE = os.path.dirname(os.path.abspath(__file__))
ESTADO_PATH = os.path.join(BASE, 'memoria', 'aire_auto.json')

DEFECTOS = {
    'aire_auto': False, 'aire_auto_temp': 24, 'aire_auto_prender_sobre': 27, 'aire_auto_histeresis': 3,
    'aire_auto_desde': '10:00', 'aire_auto_hasta': '01:00', 'aire_auto_presente_min': 10,
    'aire_auto_ausente_min': 30, 'aire_auto_entre_cambios_min': 10, 'aire_auto_manual_horas': 2,
    'aire_auto_cada_s': 60, 'aire_dormir_horas': 6, 'aire_dormir_sube_cada_min': 60, 'aire_dormir_sube_grados': 1,
    'aire_dormir_tope': 27,
    # 28-11 noche: modo noche (ver arriba)
    'aire_noche': True, 'aire_noche_desde': '23:00', 'aire_noche_hasta': '09:00', 'aire_noche_prender_sobre': 26,
    'aire_noche_temp': 25, 'aire_noche_ventilador_bajo': 24, 'aire_noche_entre_cambios_min': 30,
    'aire_noche_manual_horas': 2,
    # 28-11 (_antes_aire_sin_dyr_20261128): guardián anti-deshumidificar (ver _sacar_seco)
    'aire_sin_seco': True, 'aire_sin_seco_reintento_min': 10, 'aire_sin_seco_aviso_min': 60,
    # 09-12 (_antes_aire_rafagas_20261209): ráfagas (ver _rafagas). aire_rafagas_sobre None = aire_auto_prender_sobre
    'aire_rafagas': False, 'aire_rafagas_sobre': None, 'aire_rafagas_cada_min': 60, 'aire_rafagas_noche_min': 30,
}
ACCIONES = ('auto_on', 'auto_off', 'dormir', 'dormir_off', 'noche_on', 'noche_off', 'rafagas_on', 'rafagas_off')


def _hhmm(txt, defecto):
    try:
        h, m = str(txt).strip().split(':')
        return int(h) * 60 + int(m)
    except Exception:
        return defecto


def en_horario(minuto_del_dia, desde, hasta):
    """True si el minuto (0-1439) está entre desde y hasta (también cruzando la medianoche)."""
    if desde == hasta:
        return True
    if desde < hasta:
        return desde <= minuto_del_dia < hasta
    return minuto_del_dia >= desde or minuto_del_dia < hasta


class AireAuto:
    """cfg() -> config; aire = aire_pieza.Aire; inactivo() -> segundos sin usar el PC; temp_exterior() -> °C o None;
 guardar_cfg(**claves) guarda en config.json (en pruebas, un dict)."""

    def __init__(self, cfg, aire, log=None, reloj=time.time, inactivo=None, temp_exterior=None, guardar_cfg=None,
                 estado_path=ESTADO_PATH, decir=None):
        self.cfg = cfg
        self.decir = decir                    # 28-11: decir(texto) -> Claude habla (solo el aviso anti-seco de día)
        self.aire = aire
        self.log = log or (lambda *a: None)
        self.reloj = reloj
        self.inactivo = inactivo or (lambda: 0.0)
        self.temp_exterior = temp_exterior or (lambda: None)
        self.guardar_cfg = guardar_cfg
        self.estado_path = estado_path
        self.estado = self._leer()
        self._fallo_avisado = False
        self._parar = threading.Event()
        aire.auto = self                      # el aire avisa los cambios a mano y suma el resumen al "¿cómo está?"

    # ------------------------------------------------- estado y config
    def c(self, k):
        v = self.cfg().get(k)
        return DEFECTOS.get(k) if v is None else v

    def _num(self, k):
        try:
            return float(self.c(k))
        except (TypeError, ValueError):
            return float(DEFECTOS[k])

    def _leer(self):
        try:
            with open(self.estado_path, encoding='utf-8') as f:
                d = json.load(f)
            if isinstance(d, dict):
                return d
        except Exception:
            pass
        return {'manual_hasta': 0, 'ultimo_cambio': 0, 'esperado': None, 'por_auto': False, 'dormir': None}

    def _guardar(self):
        try:
            os.makedirs(os.path.dirname(self.estado_path), exist_ok=True)
            try:
                import archivo_seguro
                archivo_seguro.escribir_json(self.estado_path, self.estado, indent=1)
            except ImportError:
                with open(self.estado_path, 'w', encoding='utf-8') as f:
                    json.dump(self.estado, f, ensure_ascii=False, indent=1)
        except Exception:
            pass

    def _poner_cfg(self, **kw):
        if self.guardar_cfg:
            try:
                self.guardar_cfg(**kw)
                return
            except Exception as e:
                self.log('Aire automático: no pude guardar el config (%s)' % str(e)[:60])
        self.cfg().update(kw)

    def activo(self):
        return bool(self.cfg().get('aire_auto'))

    def noche_activo(self):
        return bool(self.c('aire_noche'))           # sin la clave en config = activo (DEFECTOS)

    def sin_seco_activo(self):
        return bool(self.c('aire_sin_seco'))        # 28-11: sin la clave en config = activo (DEFECTOS)

    def rafagas_activo(self):
        """09-12: ráfagas prendidas y el automático de día apagado (si el automático está activo, manda él)."""
        return bool(self.c('aire_rafagas')) and not self.activo()

    def _rafagas_sobre(self):
        v = self.c('aire_rafagas_sobre')
        try:
            return float(v)
        except (TypeError, ValueError):
            return self._num('aire_auto_prender_sobre')

    def en_noche(self, ahora):
        h = dt.datetime.fromtimestamp(ahora)
        return en_horario(h.hour * 60 + h.minute, _hhmm(self.c('aire_noche_desde'), 23 * 60),
                          _hhmm(self.c('aire_noche_hasta'), 9 * 60))

    def _manual_horas(self):
        hs = [self._num('aire_auto_manual_horas')] if (self.activo() or self.rafagas_activo()) else []
        if self.noche_activo():
            hs.append(self._num('aire_noche_manual_horas'))
        return max(hs) if hs else 0

    # ------------------------------------------------- órdenes de voz
    def orden(self, o):
        acc = (o or {}).get('accion')
        ahora = self.reloj()
        if acc == 'rafagas_on':                       # 09-12: "activa el aire en ráfagas"
            self._poner_cfg(aire_rafagas=True)
            self.estado['manual_hasta'] = 0
            self.estado['rafaga_ultima'] = 0
            self._guardar()
            self.log('Aire ráfagas: activado')
            extra = ' Ojo: como el automático está puesto, manda él.' if self.activo() else ''
            return ('Listo, aire en ráfagas: si la pieza pasa de %d grados y estás, enfrío rápido %d minutos y lo '
                    'apago; si sigue el calor, repito en una hora. De noche lo hago suave y sin hablar.%s'
                    % (self._rafagas_sobre(), int(self.cfg().get('aire_rapido_min') or 15), extra))
        if acc == 'rafagas_off':
            estaba = bool(self.c('aire_rafagas'))
            self._poner_cfg(aire_rafagas=False)
            self._guardar()
            self.log('Aire ráfagas: desactivado')
            return 'Listo, quité las ráfagas del aire.' if estaba else 'El aire no estaba en ráfagas.'
        if acc == 'auto_on':
            self._poner_cfg(aire_auto=True)
            self.estado['manual_hasta'] = 0           # lo pidió él: el automático parte enseguida
            self._guardar()
            self.log('Aire automático: activado')
            return ('Listo, el aire queda en automático: lo prendo en frío a %d si la pieza pasa de %d grados y '
                    'estás en el PC, y lo apago si no hay nadie hace %d minutos.'
                    % (self._num('aire_auto_temp'), self._num('aire_auto_prender_sobre'),
                       self._num('aire_auto_ausente_min')))
        if acc == 'auto_off':
            estaba = self.activo()
            self._poner_cfg(aire_auto=False)
            self.estado['por_auto'] = False
            self._guardar()
            self.log('Aire automático: desactivado')
            return 'Listo, saqué el aire del automático.' if estaba else 'El aire no estaba en automático.'
        if acc == 'dormir':
            horas = float(o.get('horas') or self._num('aire_dormir_horas'))
            horas = max(0.5, min(12.0, horas))
            base = self.aire.estado.get('temp') if self.aire.estado.get('prendido') else None
            base = int(base if base is not None else self._num('aire_auto_temp'))
            tope = int(self._num('aire_dormir_tope'))
            base = min(base, tope)
            try:
                with self.aire.lock:
                    self.aire._hacer({'accion': 'ajustar', 'modo': 'frio', 'temp': base}, 'ajustar')
            except Exception as e:
                self.log('Aire automático: modo dormir no pudo prender (%s)' % str(e)[:80])
                self.aire._olvidar_aparato()
                return 'Uy, no pude hablar con el aire para el modo dormir. ¿Está enchufado y con wifi?'
            finally:
                self.aire._guardar_estado()
            self.estado['dormir'] = {'inicio': ahora, 'base': base, 'horas': horas, 'enviada': base}
            self.estado['esperado'] = True
            self.estado['ultimo_cambio'] = ahora
            self.estado['manual_hasta'] = 0
            self._guardar()
            self.log('Aire automático: modo dormir %s h desde %d grados' % (horas, base))
            return ('Modo dormir: aire en frío a %d grados, le subo %d grado cada hora y lo apago en %s.'
                    % (base, int(self._num('aire_dormir_sube_grados')), _horas(horas)))
        if acc == 'noche_on':
            self._poner_cfg(aire_noche=True)
            self.estado['manual_hasta'] = 0
            self._guardar()
            self.log('Aire noche: activado')
            return ('Listo: de %s a %s manejo yo el aire, sin hablar. Si la pieza pasa de %d grados lo prendo en frío '
                    'a %d con velocidad baja, y cuando baja a %d lo dejo en ventilador bajo, que es lo más silencioso.'
                    % (_decir_hora(self.c('aire_noche_desde')), _decir_hora(self.c('aire_noche_hasta')),
                       self._num('aire_noche_prender_sobre'), self._num('aire_noche_temp'),
                       self._num('aire_noche_ventilador_bajo')))
        if acc == 'noche_off':
            estaba = self.noche_activo()
            self._poner_cfg(aire_noche=False)
            self.estado['noche_puesto'] = None
            self._guardar()
            self.log('Aire noche: desactivado')
            return ('Listo, de noche ya no toco el aire; queda como está.' if estaba
                    else 'El aire automático de noche ya estaba apagado.')
        if acc == 'dormir_off':
            if not self.estado.get('dormir'):
                return 'El aire no estaba en modo dormir.'
            self.estado['dormir'] = None
            self._guardar()
            self.log('Aire automático: modo dormir quitado')
            return 'Listo, quité el modo dormir; el aire queda como está.'
        return ''

    def al_manual(self, acc):
        """El usuario mandó algo al aire por voz (prender, apagar, ajustar, temporizador). Devuelve un agregado
 para la frase de Claude ('' casi siempre)."""
        if acc in ('estado', 'conectar', 'falta', None) or acc in ACCIONES:
            return ''
        ahora = self.reloj()
        extra = ''
        if self.estado.get('dormir'):
            self.estado['dormir'] = None
            extra = ' Quité el modo dormir.'
            self.log('Aire automático: modo dormir terminado por un cambio a mano')
        if acc in ('prender', 'apagar', 'ajustar', 'rapido'):
            self.estado['esperado'] = acc != 'apagar'
            self.estado['ultimo_cambio'] = ahora
        self.estado['por_auto'] = False
        self.estado['noche_puesto'] = None
        if self.activo() or self.noche_activo() or self.rafagas_activo():
            hasta = ahora + self._manual_horas() * 3600
            if acc == 'rapido':       # 29-11 "enfría rápido": la pausa cubre al menos hasta su apagado (+1 min)
                try:
                    hasta = max(hasta, float(self.aire.estado.get('apagar_a') or 0) + 60)
                except Exception:
                    pass
            self.estado['manual_hasta'] = hasta
            self.log('Aire automático: cambio a mano (%s); no lo toco por %g h' % (acc, (hasta - ahora) / 3600.0))
        self._guardar()
        return extra

    def al_apagar_timer(self):
        """29-11: el temporizador de Claude (o el fin del "enfría rápido") apagó el aire: es lo esperado, no un cambio
 con el control (si no, revisar() lo tomaba como "tocado" y sumaba otra pausa de 2 h)."""
        self.estado['esperado'] = False
        self.estado['ultimo_cambio'] = self.reloj()
        self.estado['noche_puesto'] = None
        self._guardar()

    # ------------------------------------------------- resumen para "¿cómo está el aire?"
    def resumen(self):
        ahora = self.reloj()
        d = self.estado.get('dormir')
        if d:
            falta = int((d['inicio'] + d['horas'] * 3600 - ahora) // 60)
            return 'Está en modo dormir; se apaga en %s' % _plazo(max(1, falta))
        if self.noche_activo() and self.en_noche(ahora):
            txt = 'De noche lo manejo yo (frío suave si la pieza pasa de %d)' % self._num('aire_noche_prender_sobre')
            mh = float(self.estado.get('manual_hasta') or 0)
            if mh > ahora:
                txt += ', pero como lo tocaste no me meto por %s' % _plazo(max(1, int((mh - ahora) // 60)))
            return txt
        if self.rafagas_activo():                     # 09-12
            txt = 'Está en ráfagas (si la pieza pasa de %d, enfrío rápido y lo apago)' % self._rafagas_sobre()
            mh = float(self.estado.get('manual_hasta') or 0)
            if mh > ahora:
                txt += ', pero como lo tocaste no me meto por %s' % _plazo(max(1, int((mh - ahora) // 60)))
            return txt
        if not self.activo():
            return ''
        txt = 'Está en automático (frío a %d si la pieza pasa de %d)' % (self._num('aire_auto_temp'),
                                                                         self._num('aire_auto_prender_sobre'))
        mh = float(self.estado.get('manual_hasta') or 0)
        if mh > ahora:
            txt += ', pero como lo tocaste no me meto por %s' % _plazo(max(1, int((mh - ahora) // 60)))
        return txt

    # ------------------------------------------------- la revisión (cada minuto)
    def _cambiar(self, prender, motivo, ahora):
        orden = {'accion': 'ajustar', 'modo': 'frio', 'temp': int(self._num('aire_auto_temp'))} if prender \
            else {'accion': 'apagar'}
        try:
            with self.aire.lock:
                self.aire._hacer(orden, orden['accion'])
        except Exception as e:
            self.log('Aire automático: no pude %s el aire (%s)' % ('prender' if prender else 'apagar', str(e)[:80]))
            self.aire._olvidar_aparato()
            return None
        finally:
            self.aire._guardar_estado()
        self.estado['esperado'] = prender
        self.estado['ultimo_cambio'] = ahora
        self.estado['por_auto'] = prender
        self._guardar()
        txt = ('prendí el aire en frío a %d (%s)' % (orden['temp'], motivo)) if prender else \
            ('apagué el aire (%s)' % motivo)
        self.log('Aire automático: ' + txt)
        return txt

    def _dormir(self, r, ahora):
        d = self.estado['dormir']
        if ahora >= d['inicio'] + d['horas'] * 3600:
            self.estado['dormir'] = None
            if r.get('prendido') is False:
                self._guardar()
                return 'modo dormir terminado (ya estaba apagado)'
            res = self._cambiar(False, 'fin del modo dormir', ahora)
            self.estado['dormir'] = None
            self._guardar()
            return res
        if r.get('prendido') is False:
            return None
        pasos = int((ahora - d['inicio']) // (self._num('aire_dormir_sube_cada_min') * 60))
        meta = min(int(self._num('aire_dormir_tope')), int(d['base'] + pasos * self._num('aire_dormir_sube_grados')))
        if meta != d.get('enviada'):
            try:
                with self.aire.lock:
                    self.aire._hacer({'accion': 'ajustar', 'temp': meta}, 'ajustar')
            except Exception as e:
                self.log('Aire automático: modo dormir no pudo subir la temperatura (%s)' % str(e)[:80])
                self.aire._olvidar_aparato()
                return None
            finally:
                self.aire._guardar_estado()
            d['enviada'] = meta
            d['enviada_t'] = ahora
            self._guardar()
            self.log('Aire automático: modo dormir, aire a %d' % meta)
            return 'modo dormir: aire a %d' % meta
        return None

    def revisar(self):
        """Una pasada. Devuelve lo que hizo (texto) o None."""
        c = self.cfg()
        ahora = self.reloj()
        noche = self.noche_activo() and self.en_noche(ahora)
        otros = self.activo() or bool(self.estado.get('dormir')) or noche or self.rafagas_activo()
        sin_seco = self.sin_seco_activo()
        if not c.get('aire_pieza') or (not otros and not sin_seco):
            return None
        if self.aire.listo():
            return None
        try:
            with self.aire.lock:
                r = self.aire.leer()
            self._fallo_avisado = False
        except Exception as e:
            if not self._fallo_avisado:
                self.log('Aire automático: no pude leer el aire (%s)' % str(e)[:80])
                self._fallo_avisado = True
            self.aire._olvidar_aparato()
            return None
        prendido = r.get('prendido')
        # 28-11: guardián anti-deshumidificar ANTES de ver si lo tocaron a mano (sacar el 'Dyr' no congela nada)
        if sin_seco and prendido and r.get('modo') == 'seco':
            return self._sacar_seco(ahora)
        if not otros:
            return None
        # ¿lo tocó con el control o la app? (lo que dice el aparato no es lo que dejamos hace más de 90 s)
        esp = self.estado.get('esperado')
        tocado = prendido is not None and esp is not None and prendido != esp and \
            ahora - float(self.estado.get('ultimo_cambio') or 0) > 90
        d = self.estado.get('dormir')
        if d and prendido and r.get('temp') is not None and d.get('enviada') is not None and \
                r['temp'] != d['enviada'] and ahora - float(d.get('enviada_t') or d['inicio']) > 90:
            tocado = True
        npu = self.estado.get('noche_puesto')         # 28-11 noche: modo o velocidad cambiados con el control/app
        if npu and prendido and ahora - float(self.estado.get('ultimo_cambio') or 0) > 90 and \
                any(r.get(k) is not None and r.get(k) != npu.get(k) for k in ('modo', 'velocidad')):
            tocado = True
        if prendido is not None:
            self.estado['esperado'] = prendido
        if tocado:
            self.estado['por_auto'] = False
            self.estado['noche_puesto'] = None
            # 23-12: anotar QUÉ cambió (prender/apagar, modo, temperatura) para saber quién lo tocó
            try:
                self.log('Aire: cambio externo detectado -> ahora %s (esperaba %s), modo %s, temp %s, velocidad %s'
                         % ('PRENDIDO' if prendido else 'APAGADO', 'prendido' if esp else 'apagado',
                            r.get('modo'), r.get('temp'), r.get('velocidad')))
            except Exception:
                pass
            if d:
                self.estado['dormir'] = None
                d = None
                self.log('Aire automático: lo cambiaron con el control o la app; quité el modo dormir')
            if self.activo() or self.noche_activo() or self.rafagas_activo():
                self.estado['manual_hasta'] = ahora + self._manual_horas() * 3600
                self.log('Aire %s: lo cambiaron con el control o la app; no lo toco por %g h'
                         % ('noche' if noche else ('automático' if self.activo() else 'ráfagas'),
                            self._manual_horas()))
            self._guardar()
            return None
        if d:
            return self._dormir(r, ahora)
        if noche:
            return self._noche(r, ahora)
        if self.rafagas_activo():                     # 09-12: solo si el automático de día está apagado
            return self._rafagas(r, ahora)
        if not self.activo() or ahora < float(self.estado.get('manual_hasta') or 0) or prendido is None:
            self._guardar()
            return None
        temp, fuente = r.get('temp_actual'), 'pieza'
        if temp is None:
            try:
                temp, fuente = self.temp_exterior(), 'afuera'
            except Exception:
                temp = None
        quieto = float(self.inactivo() or 0)
        presente = quieto < self._num('aire_auto_presente_min') * 60
        ausente = quieto >= self._num('aire_auto_ausente_min') * 60
        hora = dt.datetime.fromtimestamp(ahora)
        dentro = en_horario(hora.hour * 60 + hora.minute, _hhmm(self.c('aire_auto_desde'), 600),
                            _hhmm(self.c('aire_auto_hasta'), 60))
        puede = ahora - float(self.estado.get('ultimo_cambio') or 0) >= self._num('aire_auto_entre_cambios_min') * 60
        umbral = self._num('aire_auto_prender_sobre')
        if prendido:
            if not puede:
                return None
            if ausente:
                return self._cambiar(False, 'no hay nadie hace %d min' % self._num('aire_auto_ausente_min'), ahora)
            if self.estado.get('por_auto') and not dentro:
                return self._cambiar(False, 'fuera del horario', ahora)
            if self.estado.get('por_auto') and fuente == 'afuera' and temp is not None and \
                    temp <= umbral - self._num('aire_auto_histeresis'):
                return self._cambiar(False, 'afuera ya bajó a %d' % round(temp), ahora)
            return None
        if presente and dentro and temp is not None and temp > umbral and puede:
            return self._cambiar(True, '%s hay %d grados' % ('en la pieza' if fuente == 'pieza' else 'afuera',
                                                             round(temp)), ahora)
        return None

    # ------------------------------------------------- ráfagas (09-12)
    def _rafagas(self, r, ahora):
        """09-12 (_antes_aire_rafagas_20261209): con el aire APAGADO y calor, una ráfaga y se apaga sola.
 De día (horario aire_auto_desde/hasta, usuario presente, pieza > aire_rafagas_sobre): el mismo "enfría rápido"
 (frío al mínimo + velocidad alta por aire_rapido_min). De noche (aire_noche_desde/hasta, sin mirar presencia,
 pieza > aire_noche_prender_sobre): suave, frío a aire_noche_temp + velocidad baja + sleep por
 aire_rafagas_noche_min. Entre ráfagas, aire_rafagas_cada_min desde que se prendió. Nunca con el aire prendido
 (si lo prendió él, no se toca), nunca seco, y si lo tocaron a mano no pelea (manual_hasta)."""
        prendido = r.get('prendido')
        if prendido is not False or ahora < float(self.estado.get('manual_hasta') or 0):
            self._guardar()
            return None
        if ahora < float(self.estado.get('rafaga_ultima') or 0) + self._num('aire_rafagas_cada_min') * 60:
            return None
        if ahora - float(self.estado.get('ultimo_cambio') or 0) < self._num('aire_auto_entre_cambios_min') * 60:
            return None
        de_noche = self.en_noche(ahora)
        if de_noche:
            sobre = self._num('aire_noche_prender_sobre')
        else:
            hora = dt.datetime.fromtimestamp(ahora)
            if not en_horario(hora.hour * 60 + hora.minute, _hhmm(self.c('aire_auto_desde'), 600),
                              _hhmm(self.c('aire_auto_hasta'), 60)):
                return None
            if float(self.inactivo() or 0) >= self._num('aire_auto_presente_min') * 60:
                return None
            sobre = self._rafagas_sobre()
        temp, fuente = r.get('temp_actual'), 'en la pieza'
        if temp is None:
            try:
                temp, fuente = self.temp_exterior(), 'afuera'
            except Exception:
                temp = None
        if temp is None or temp <= sobre:
            return None
        try:
            with self.aire.lock:
                if de_noche:
                    mins = max(1, min(180, int(self._num('aire_rafagas_noche_min'))))
                    self.aire._hacer({'accion': 'ajustar', 'modo': 'frio', 'temp': int(self._num('aire_noche_temp')),
                                      'velocidad': 'baja', 'sleep': True, 'apagar_en': mins}, 'ajustar')
                    self.aire.estado['rapido'] = True      # otra orden del usuario quita este apagado (como el rápido)
                    txt = 'ráfaga de noche: frío a %d, velocidad baja y sleep por %d min (%s hay %d grados)' % (
                        int(self._num('aire_noche_temp')), mins, fuente, round(temp))
                else:
                    self.aire._hacer({'accion': 'rapido'}, 'rapido')
                    mins = int(self.cfg().get('aire_rapido_min') or 15)
                    txt = 'ráfaga: enfrío rápido %d min (%s hay %d grados)' % (mins, fuente, round(temp))
        except Exception as e:
            self.estado['rafaga_ultima'] = ahora       # no reintentar cada minuto (pitaría)
            self._guardar()
            self.log('Aire ráfagas: no pude prender el aire (%s)' % str(e)[:80])
            self.aire._olvidar_aparato()
            return None
        finally:
            self.aire._guardar_estado()
        self.estado['rafaga_ultima'] = ahora
        self.estado['esperado'] = True
        self.estado['ultimo_cambio'] = ahora
        self.estado['por_auto'] = False
        self.estado['noche_puesto'] = None
        self._guardar()
        self.log('Aire ráfagas: ' + txt)
        if not de_noche and self.decir is not None:
            try:
                self.decir('Hace calor en la pieza: enfrío rápido %d minutos.' % mins)
            except Exception:
                pass
        return txt

    # ------------------------------------------------- sin deshumidificar (28-11)
    def _sacar_seco(self, ahora):
        """El aire está prendido en 'Dyr': lo pasa a frío (misma temperatura y velocidad). 1 orden; si no obedece,
 espera "aire_sin_seco_reintento_min" antes de volver a mandar."""
        if ahora < float(self.estado.get('sin_seco_espera_hasta') or 0):
            return None
        self.estado['sin_seco_espera_hasta'] = ahora + self._num('aire_sin_seco_reintento_min') * 60
        no_cambio = getattr(__import__('aire_pieza'), 'NoCambio', ())
        try:
            with self.aire.lock:
                self.aire._hacer({'accion': 'ajustar', 'modo': 'frio'}, 'ajustar')
        except no_cambio as e:
            self._guardar()
            self.log('Aire sin seco: mandé frío pero el aire sigue en deshumidificar (%s); reintento en %d min'
                     % (str(e)[:100], self._num('aire_sin_seco_reintento_min')))
            return None
        except Exception as e:
            self._guardar()
            self.log('Aire sin seco: no pude sacarle el deshumidificar (%s); reintento en %d min'
                     % (str(e)[:80], self._num('aire_sin_seco_reintento_min')))
            self.aire._olvidar_aparato()
            return None
        finally:
            self.aire._guardar_estado()
        self.estado['noche_puesto'] = None          # no confundir el frío con un cambio a mano de la noche
        txt = 'estaba en deshumidificar; lo pasé a frío (misma temperatura y velocidad)'
        self.log('Aire sin seco: ' + txt)
        if self.decir is not None and not self.en_noche(ahora) and \
                ahora - float(self.estado.get('sin_seco_aviso') or 0) >= self._num('aire_sin_seco_aviso_min') * 60:
            self.estado['sin_seco_aviso'] = ahora
            try:
                self.decir('Le saqué el modo deshumidificar al aire.')
            except Exception:
                pass
        self._guardar()
        return txt

    # ------------------------------------------------- modo noche (28-11 noche)
    def _noche(self, r, ahora):
        """Una pasada de noche: decide lo más silencioso y manda a lo más 1 orden. Nunca apaga ni habla."""
        prendido = r.get('prendido')
        if ahora < float(self.estado.get('manual_hasta') or 0) or prendido is None:
            self._guardar()
            return None
        temp, fuente = r.get('temp_actual'), 'en la pieza'
        if temp is None:
            try:
                temp, fuente = self.temp_exterior(), 'afuera'
            except Exception:
                temp = None
        if temp is None:
            self._guardar()
            return None
        sobre = self._num('aire_noche_prender_sobre')
        meta = int(self._num('aire_noche_temp'))
        bajo = self._num('aire_noche_ventilador_bajo')
        modo, vel, obj = r.get('modo'), r.get('velocidad'), r.get('temp')
        quiero, motivo = None, ''
        if not prendido:
            if temp > sobre:
                quiero, motivo = 'frio', '%s hay %d grados' % (fuente, round(temp))
        elif modo == 'frio':
            if temp <= bajo:
                quiero, motivo = 'ventilador', '%s ya bajó a %d' % (fuente, round(temp))
            elif vel != 'baja' or (obj is not None and obj < meta):
                quiero, motivo = 'frio', 'más silencioso (estaba %s%s)' % (
                    'a %s grados' % obj if obj is not None else 'en frío', ', velocidad %s' % vel if vel else '')
        elif modo == 'ventilador':
            if temp > sobre:
                quiero, motivo = 'frio', '%s hay %d grados' % (fuente, round(temp))
            elif vel != 'baja':
                quiero, motivo = 'ventilador', 'más silencioso (estaba en velocidad %s)' % vel
        if not quiero:
            self._guardar()
            return None
        if ahora - float(self.estado.get('ultimo_cambio') or 0) < self._num('aire_noche_entre_cambios_min') * 60 \
                or ahora < float(self.estado.get('noche_espera_hasta') or 0):
            return None                               # pocos cambios: cada orden puede pitar
        orden = {'accion': 'ajustar', 'modo': quiero, 'velocidad': 'baja'}
        if quiero == 'frio':
            orden['temp'] = meta
        no_cambio = getattr(__import__('aire_pieza'), 'NoCambio', ())
        try:
            with self.aire.lock:
                self.aire._hacer(orden, 'ajustar')
        except no_cambio as e:
            self.estado['ultimo_cambio'] = ahora      # no reintentar cada minuto (pitaría toda la noche)
            self.estado['noche_espera_hasta'] = ahora + 3 * 3600     # ni cada 30 min: 3 h sin insistir
            self.estado['noche_puesto'] = None
            self._guardar()
            self.log('Aire noche: mandé %s pero el aire no cambió (%s)' % (quiero, str(e)[:100]))
            return None
        except Exception as e:
            self.log('Aire noche: no pude cambiar el aire (%s)' % str(e)[:80])
            self.aire._olvidar_aparato()
            return None
        finally:
            self.aire._guardar_estado()
        self.estado['esperado'] = True
        self.estado['ultimo_cambio'] = ahora
        self.estado['por_auto'] = False
        self.estado['noche_puesto'] = {'modo': quiero, 'velocidad': 'baja'}
        self._guardar()
        txt = ('frío a %d, velocidad baja' % meta if quiero == 'frio' else 'ventilador, velocidad baja') + \
            ' (%s)' % motivo
        self.log('Aire noche: ' + txt)
        return txt

    # ------------------------------------------------- hilo
    def correr(self):
        while not self._parar.is_set():
            try:
                self.revisar()
            except Exception as e:
                self.log('Aire automático: falló la revisión (%s)' % str(e)[:100])
            self._parar.wait(max(15.0, self._num('aire_auto_cada_s')))

    def parar(self):
        self._parar.set()


def _plazo(mins):
    mins = int(mins)
    if mins >= 60:
        h, m = divmod(mins, 60)
        base = 'una hora' if h == 1 else '%d horas' % h
        return base + (' y %d minutos' % m if m else '')
    return '%d minutos' % mins


def _decir_hora(txt):
    m = _hhmm(txt, None)
    if m is None:
        return str(txt)
    h, mi = divmod(m, 60)
    return '%d' % h if not mi else '%d y %d' % (h, mi)


def _horas(h):
    if h == int(h):
        return 'una hora' if h == 1 else '%d horas' % h
    return _plazo(int(h * 60))


_ACTUAL = None


def obtener(cfg, aire, **kw):
    global _ACTUAL
    if _ACTUAL is None:
        _ACTUAL = AireAuto(cfg, aire, **kw)
    return _ACTUAL
