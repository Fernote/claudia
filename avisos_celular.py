"""Avisos importantes de Claude al celular (11-11), por MENSAJE DIRECTO del bot de Discord que ya existe al dueño.

Por qué Discord: la app de Discord del celular ya notifica en cualquier parte (sin Tailscale, sin PC encendido del
otro lado, sin cuentas nuevas ni servicios cobros). La app propia de Claude (ClaudiaCelular) también muestra los avisos
(evento "aviso" por /eventos), pero solo mientras su servicio y Tailscale estén conectados al PC.

Qué se manda (config "avisos_celular_tipos"):
 encargos avisos 7/3/1 días y el aviso diario de la mañana
 alarmas alarma / temporizador / recordatorio que suena y nadie toca el PC (o el PC ya estaba sin uso)
 ofertas oferta real de aires y bajadas de precio de las piezas del PC
 errores error grave / caída de Claudia
 respaldo falla del respaldo del disco
Nada de spam: solo si el PC está sin uso (sin teclado ni mouse hace "avisos_celular_inactivo_min"), salvo alarmas y
errores; se agrupan ("avisos_celular_agrupar_s") y hay tope por hora ("avisos_celular_tope_hora"); el mismo texto
no se repite en 12 h.

Envío: API REST de Discord (urllib + certifi) con la llave del bot que lee discord_claude.leer_token(). La llave NUNCA
se imprime, registra ni guarda en otro lado. No toca la conexión del bot (discord_claude) ni lo modifica.
Pruebas: Avisador(enviar=funcion_falsa, inactivo=..., ahora=...) o iniciar(J) con J.EN_PRUEBA (envío simulado)."""
import hashlib
import json
import os
import re
import threading
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
ESTADO = os.path.join(BASE, 'memoria', 'avisos_celular.json')
API = 'https://discord.com/api/v10'
TIPOS = ('encargos', 'alarmas', 'ofertas', 'errores', 'respaldo')
NOMBRES = {'encargos': 'encargos', 'alarmas': 'alarmas y recordatorios', 'ofertas': 'ofertas',
           'errores': 'errores graves', 'respaldo': 'respaldo del disco'}
DEFECTO = {'avisos_celular': True, 'avisos_celular_tipos': list(TIPOS), 'avisos_celular_inactivo_min': 5,
           'avisos_celular_alarma_espera_s': 120, 'avisos_celular_tope_hora': 4, 'avisos_celular_agrupar_s': 90}
REPETIDO_S = 12 * 3600
LARGO_MAX = 1900


# ------------------------------------------------------------------ inactividad del PC
def segundos_inactivo():
    """Segundos desde la última tecla o movimiento del mouse (GetLastInputInfo). 0 si no se puede medir."""
    try:
        import ctypes

        class LASTINPUTINFO(ctypes.Structure):
            _fields_ = [('cbSize', ctypes.c_uint), ('dwTime', ctypes.c_uint)]
        li = LASTINPUTINFO()
        li.cbSize = ctypes.sizeof(LASTINPUTINFO)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(li)):
            return 0.0
        ahora = ctypes.windll.kernel32.GetTickCount() & 0xFFFFFFFF
        return ((ahora - li.dwTime) & 0xFFFFFFFF) / 1000.0
    except Exception:
        return 0.0


# ------------------------------------------------------------------ envío por Discord (REST)
def _contexto_ssl():
    import ssl
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def _pedir(metodo, ruta, datos, llave, timeout):
    import urllib.request
    import urllib.error
    req = urllib.request.Request(API + ruta, data=json.dumps(datos).encode('utf-8'), method=metodo, headers={
        'Authorization': 'Bot ' + llave, 'Content-Type': 'application/json',
        'User-Agent': 'DiscordBot (https://localhost, 1.0) ClaudeAvisos'})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_contexto_ssl()) as r:
            return r.status, json.loads(r.read().decode('utf-8') or '{}')
    except urllib.error.HTTPError as e:
        try:
            cuerpo = json.loads(e.read().decode('utf-8') or '{}')
        except Exception:
            cuerpo = {}
        return e.code, cuerpo


def _motivo_http(codigo, cuerpo):
    cod = (cuerpo or {}).get('code') if isinstance(cuerpo, dict) else None
    if codigo == 401:
        return 'Discord rechazó la llave del bot'
    if cod == 50007 or codigo == 403:
        return ('Discord no deja que el bot te escriba por mensaje directo (en Discord: Privacidad del servidor > '
                'activa "Mensajes directos")')
    if codigo == 429:
        return 'Discord pidió esperar (demasiados mensajes)'
    return 'Discord respondió %s' % codigo


def enviar_md_dueno(texto, dueno_id, estado=None, timeout=10):
    """Manda `texto` por mensaje directo del bot al dueño. -> (ok, motivo). `estado` (dict) guarda el id del canal
 directo en "canal_md" para no pedirlo cada vez. La llave se lee aquí y no sale de esta función."""
    dueno_id = str(dueno_id or '').strip()
    if not dueno_id.isdigit():
        return False, 'no sé cuál es tu cuenta de Discord (falta discord_mi_id)'
    try:
        import discord_claude
        llave = discord_claude.leer_token()
    except Exception:
        llave = ''
    if not llave:
        return False, 'no está la llave del bot de Discord'
    estado = estado if estado is not None else {}
    texto = str(texto or '')[:LARGO_MAX]
    try:
        for intento in range(2):
            canal = estado.get('canal_md') if estado.get('canal_md_de') == dueno_id else None
            if not canal:
                cod, r = _pedir('POST', '/users/@me/channels', {'recipient_id': dueno_id}, llave, timeout)
                if cod not in (200, 201) or not r.get('id'):
                    return False, _motivo_http(cod, r)
                canal = str(r['id'])
                estado.update(canal_md=canal, canal_md_de=dueno_id)
            cod, r = _pedir('POST', '/channels/%s/messages' % canal,
                            {'content': texto, 'allowed_mentions': {'parse': []}}, llave, timeout)
            if cod in (200, 201):
                return True, ''
            if cod == 404 and intento == 0:              # el canal guardado ya no sirve: se pide otro
                estado.pop('canal_md', None)
                continue
            return False, _motivo_http(cod, r)
        return False, 'Discord no encontró el canal directo'
    except Exception as e:
        return False, 'no pude conectarme a Discord (%s)' % type(e).__name__
    finally:
        del llave


# ------------------------------------------------------------------ voz
def _plano(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', re.sub(r'[^\w ]', ' ', t)).strip()


_CEL = r'(?:al|el|en el|a mi|en mi|mi|por|por el) (?:celular|celu|cel|telefono|movil|fono|discord)'
_AVISOS = r'(?:los |tus |unos |las )?(?:avisos?|alertas?|notificaciones?)'


def entender(t):
    """'encender' | 'apagar' | 'prueba' | 'estado' | None. Solo frases con avisos/alertas/notificaciones Y celular
 (o Discord): "mándame los avisos al celular", "no me mandes avisos al celular", "mándame un aviso de prueba al
 celular", "¿me estás mandando avisos al celular?"."""
    n = _plano(t)
    n = re.sub(r'^(?:oye |ya |ey )?(?:claude|claudia|claude)\b ?', '', n)
    if not re.search(r'\b(?:avisos?|alertas?|notificaciones?)\b', n) or not re.search(_CEL, n):
        return None
    if re.search(r'\bprueba\b|\bprobar\b|\bpruebame\b', n):
        if re.search(r'\b(?:no|nunca)\b', n):
            return None
        return 'prueba'
    if re.search(r'\b(?:me estas|estas) (?:mandando|enviando)\b|\b(?:estan|siguen) (?:activos|prendidos|encendidos)\b'
                 r'|\bcomo (?:estan|van)\b', n):
        return 'estado'
    if re.search(r'\b(?:no|ya no|nunca) (?:me )?(?:mandes|envies|mandas|envias|mande|envie)\b|\bdeja de (?:mandar|enviar)'
                 r'|\b(?:desactiva|apaga|quita|para|deten|corta|silencia)\w* ' + _AVISOS, n):
        return 'apagar'
    if re.search(r'\b(?:mandame|enviame|manda|envia|mandar|enviar|mandarme|enviarme|pasame|quiero|activa|prende|'
                 r'enciende|pon|vuelve a mandar\w*|vuelve a enviar\w*)\b', n):
        return 'encender'
    return None


FRASE_ENCENDIDA = ('Listo: cuando estés lejos del PC te mando los avisos importantes al celular, por mensaje '
                   'directo de Discord.')
FRASE_APAGADA = 'Ya, no te mando más avisos al celular.'
TEXTO_PRUEBA = 'Aviso de prueba de Claude: si te llegó esto, los avisos al celular funcionan.'


# ------------------------------------------------------------------ el avisador
class Avisador:
    """Cola + reglas (inactividad, agrupar, tope por hora, sin repetir) + un hilo que envía."""

    def __init__(self, cfg=None, log=None, enviar=None, inactivo=None, ahora=None, ruta=None, hilo=True):
        self._cfg = cfg or (lambda: {})
        self.log = log or (lambda *a, **k: None)
        self._enviar = enviar                      # None = Discord de verdad (enviar_md_dueno)
        self.inactivo = inactivo or segundos_inactivo
        self.ahora = ahora or time.time
        self.ruta = ruta or ESTADO
        self.cola = []                             # [{tipo, texto, t}]
        self.alarmas = []                          # [{texto, t0, revisar}]
        self._lock = threading.RLock()
        self._hilo = None
        self._usar_hilo = hilo
        self.estado = self._cargar()

    # --- ajustes
    def cfg(self, k):
        c = self._cfg() or {}
        return c.get(k, DEFECTO.get(k))

    def activo(self):
        return bool(self.cfg('avisos_celular'))

    def tipo_activo(self, tipo):
        tipos = self.cfg('avisos_celular_tipos')
        if not isinstance(tipos, (list, tuple)):
            tipos = TIPOS
        return tipo in tipos

    def pc_sin_uso(self):
        return self.inactivo() >= 60 * float(self.cfg('avisos_celular_inactivo_min') or 5)

    # --- estado en disco (sin la llave: solo el id del canal directo, horas de envío y huellas de textos)
    def _cargar(self):
        try:
            with open(self.ruta, encoding='utf-8') as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except Exception:
            return {}

    def _guardar(self):
        try:
            os.makedirs(os.path.dirname(self.ruta), exist_ok=True)
            tmp = self.ruta + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(self.estado, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.ruta)
        except Exception:
            pass

    @staticmethod
    def _huella(texto):
        return hashlib.sha1(_plano(texto).encode('utf-8')).hexdigest()[:16]

    def _ya_mandado(self, texto):
        t = self.estado.get('textos', {}).get(self._huella(texto))
        return bool(t) and self.ahora() - float(t) < REPETIDO_S

    def _enviados_hora(self):
        ahora = self.ahora()
        return [t for t in self.estado.get('enviados', []) if ahora - float(t) < 3600]

    # --- entrada
    def avisar(self, tipo, texto, ahora=False):
        """Pone un aviso en la cola. -> 'apagado' | 'tipo_apagado' | 'vacio' | 'repetido' | 'en_pc' | 'encolado' |
 'enviado' (ahora=True: errores, se manda en este mismo hilo, sin esperar)."""
        texto = str(texto or '').strip()
        if not texto:
            return 'vacio'
        if not self.activo():
            return 'apagado'
        if not self.tipo_activo(tipo):
            return 'tipo_apagado'
        with self._lock:
            if self._ya_mandado(texto) or any(c['texto'] == texto for c in self.cola):
                return 'repetido'
            if tipo not in ('errores', 'alarmas') and not self.pc_sin_uso():
                self.log('Avisos al celular: no mando "%s" (estás usando el PC)' % texto[:80], 'g')
                return 'en_pc'
            self.cola.append({'tipo': tipo, 'texto': texto, 't': self.ahora()})
        if ahora or tipo == 'errores':
            return 'enviado' if self.vaciar(forzar=True) else 'encolado'
        self._arrancar()
        return 'encolado'

    def alarma(self, texto, t0=None):
        """Alarma / temporizador / recordatorio que acaba de sonar: si el PC ya estaba sin uso se manda enseguida; si
 no, se revisa en "avisos_celular_alarma_espera_s" y se manda solo si nadie tocó el PC desde que sonó."""
        texto = str(texto or '').strip()
        if not texto or not self.activo() or not self.tipo_activo('alarmas'):
            return 'apagado' if not self.activo() else ('vacio' if not texto else 'tipo_apagado')
        t0 = t0 or self.ahora()
        if self.pc_sin_uso():
            return self.avisar('alarmas', texto)
        with self._lock:
            self.alarmas.append({'texto': texto, 't0': t0,
                                 'revisar': t0 + float(self.cfg('avisos_celular_alarma_espera_s') or 120)})
        self._arrancar()
        return 'esperando'

    # --- el hilo
    def _arrancar(self):
        if not self._usar_hilo:
            return
        with self._lock:
            if self._hilo is not None and self._hilo.is_alive():
                return
            self._hilo = threading.Thread(target=self._bucle, daemon=True, name='avisos_celular')
            self._hilo.start()

    def _bucle(self):
        while True:
            time.sleep(5)
            try:
                self.vuelta()
            except Exception as e:
                self.log('Avisos al celular: %s' % str(e)[:120], 'a')
            with self._lock:
                if not self.cola and not self.alarmas:
                    self._hilo = None
                    return

    def vuelta(self):
        """Revisa las alarmas que esperan y manda lo que ya juntó (una pasada; el hilo la llama cada 5 s)."""
        ahora = self.ahora()
        with self._lock:
            listas = [a for a in self.alarmas if ahora >= a['revisar']]
            self.alarmas = [a for a in self.alarmas if ahora < a['revisar']]
        for a in listas:
            # sin teclado ni mouse desde que sonó (con 3 s de margen) = no la oyó
            if self.inactivo() + 3 >= ahora - a['t0']:
                self.avisar('alarmas', a['texto'])
            else:
                self.log('Avisos al celular: la alarma la viste en el PC, no la mando', 'g')
        return self.vaciar()

    def vaciar(self, forzar=False):
        """Manda la cola agrupada en UN mensaje. Espera "avisos_celular_agrupar_s" desde el primer aviso (salvo
 alarmas/errores/forzar). Tope por hora para lo que no es alarma ni error. -> True si mandó algo."""
        with self._lock:
            if not self.cola:
                return False
            ahora = self.ahora()
            urgente = forzar or any(c['tipo'] in ('alarmas', 'errores') for c in self.cola)
            if not urgente and ahora - self.cola[0]['t'] < float(self.cfg('avisos_celular_agrupar_s') or 0):
                return False
            if not urgente and len(self._enviados_hora()) >= int(self.cfg('avisos_celular_tope_hora') or 4):
                return False                                    # queda en la cola hasta que se libere la hora
            if not urgente and not self.pc_sin_uso():          # volvió al PC mientras juntaba
                self.log('Avisos al celular: volviste al PC, no mando %d aviso(s)' % len(self.cola), 'g')
                self.cola = []
                return False
            lote, self.cola = self.cola, []
        texto = armar_mensaje([c['texto'] for c in lote])
        ok, motivo = self._mandar(texto)
        with self._lock:
            if ok:
                ahora = self.ahora()
                self.estado['enviados'] = self._enviados_hora() + [ahora]
                textos = {k: v for k, v in self.estado.get('textos', {}).items() if ahora - float(v) < REPETIDO_S}
                for c in lote:
                    textos[self._huella(c['texto'])] = ahora
                self.estado['textos'] = textos
                self.estado.pop('ultimo_error', None)
            else:
                self.estado['ultimo_error'] = motivo
            self._guardar()
        self.log('Avisos al celular: %s %d aviso(s)%s' % ('mandé' if ok else 'NO pude mandar', len(lote),
                                                          '' if ok else ' (%s)' % motivo), 'g' if ok else 'a')
        return ok

    def _mandar(self, texto):
        if self._enviar is not None:
            r = self._enviar(texto)
            return r if isinstance(r, tuple) else (bool(r), '')
        return enviar_md_dueno(texto, self.cfg('discord_mi_id'), self.estado)

    def prueba(self):
        """Lo pidió el usuario ("mándame un aviso de prueba al celular"): se manda enseguida. -> (ok, motivo)."""
        ok, motivo = self._mandar(TEXTO_PRUEBA)
        if not ok:
            self.estado['ultimo_error'] = motivo
            self._guardar()
        self.log('Avisos al celular: aviso de prueba %s' % ('mandado' if ok else 'falló (%s)' % motivo),
                 'g' if ok else 'a')
        return ok, motivo

    def frase_estado(self):
        if not self.activo():
            return 'No, los avisos al celular están apagados. Si los quieres, dime: mándame los avisos al celular.'
        tipos = [NOMBRES[t] for t in TIPOS if self.tipo_activo(t)]
        f = 'Sí: cuando no estás usando el PC te mando por Discord los avisos de %s.' % _lista(tipos)
        if self.estado.get('ultimo_error'):
            f += ' Ojo: la última vez no pude mandarlo porque %s.' % self.estado['ultimo_error']
        return f


def _lista(xs):
    xs = list(xs) or ['nada']
    return xs[0] if len(xs) == 1 else ', '.join(xs[:-1]) + ' y ' + xs[-1]


def armar_mensaje(textos):
    textos = [str(t).strip() for t in textos if str(t).strip()]
    if len(textos) == 1:
        m = 'Claude: ' + textos[0]
    else:
        m = 'Claude (%d avisos):\n' % len(textos) + '\n'.join('- ' + t for t in textos)
    return m[:LARGO_MAX]


# ------------------------------------------------------------------ uso desde Claudia y otros módulos
AV = None


def iniciar(J):
    """claudia.py / funciones_dia: un solo Avisador. Envío real SOLO si J es Claudia abierto como programa
 (__main__ y sin EN_PRUEBA); en pruebas (claudia importado o un J falso) el envío es SIMULADO (solo lo anota)."""
    global AV
    if AV is None:
        log = getattr(J, 'log', None) or (lambda *a, **k: None)
        simulado = None
        if getattr(J, '__name__', '') != '__main__' or getattr(J, 'EN_PRUEBA', True):
            simulado = lambda t: (log('Avisos al celular (simulado): %s' % t[:120], 'g'), (True, ''))[1]
        AV = Avisador(cfg=lambda: getattr(J, 'CFG', {}) or {}, log=log, enviar=simulado,
                      ruta=None if simulado is None else os.path.join(BASE, 'tmp', 'avisos_celular_prueba.json'))
    return AV


def _cfg_disco():
    try:
        with open(os.path.join(BASE, 'config.json'), encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def avisar(tipo, texto, ahora=False):
    """Para cualquier módulo (p. ej. el respaldo del disco: avisar('respaldo', 'Falló el respaldo de ...')).
 Dentro de Claudia usa la cola común; desde un programa aparte (sin Claudia) lee config.json y manda enseguida
 (con las mismas reglas: activo, tipo, PC sin uso, sin repetir)."""
    if AV is not None:
        return AV.avisar(tipo, texto, ahora=ahora)
    av = Avisador(cfg=_cfg_disco, hilo=False)
    r = av.avisar(tipo, texto)
    if r == 'encolado':
        r = 'enviado' if av.vaciar(forzar=True) else 'fallo'
    return r
