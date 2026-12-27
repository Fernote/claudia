"""Confirmar con la HUELLA del celular lo muy delicado pedido desde la app (02-12, decisión explícita del usuario).

Antes, desde el celular lo muy delicado respondía siempre "Eso hazlo desde el PC". Ahora, si el usuario registró la
huella de su celular (y `celular_huella_delicado` sigue en true), se hace así:

 1. Algo pedido desde la app cae en "muy delicado" (guardia, modo desarrollador de Brave) o en "Agregar al carro".
 Claude pregunta como siempre y el usuario responde "sí" en la app.
 2. En vez de pedir "confirmo", Claudia manda a la app un DESAFÍO de un solo uso (evento "huella_desafio"): id al
 azar (128 bits), tipo, la acción en texto claro, el monto si es plata y la hora en que vence (VIGENCIA_S).
 3. La app muestra "Claude quiere: <acción>" y, si el usuario acepta, firma el desafío con una llave EC P-256 del
 Android Keystore que exige la huella EN CADA USO (BiometricPrompt BIOMETRIC_STRONG + CryptoObject, sin PIN de
 respaldo; si el celular no tiene huella, no se puede). POST /huella/responder.
 4. Aquí se revisa: que el desafío exista y no se haya usado (un solo uso), que no esté vencido, que la acción y el
 monto que la app dice haber mostrado sean los mismos, y la firma con la llave pública registrada de ESE celular.
 Recién entonces se llama a al_aprobar (que crea el permiso de un uso del guardia y ejecuta).

Registro de la llave pública: una sola vez por celular, desde la red de la CASA (no Tailscale) con la app ya
emparejada (firma HMAC de siempre), con prueba de que tiene la llave (firma del texto de registro), y CONFIRMADO EN EL
PC (Claudia pregunta en voz alta y el "sí" tiene que venir del PC, no de la app). Queda en claves\\celular_huella.json
(cifrado con DPAPI por secretos.py; el guardia prohíbe a Claude tocarlo).

Lo PROHIBIDO sigue prohibido (contraseñas, tarjetas, Tablero, permisos_total, cuentas de Windows...): eso ni siquiera
llega aquí. Apagar/reiniciar el PC desde el celular tampoco (sigue "Eso hazlo desde el PC").
Registro de cada uso: informes\\huella_celular.log (no tmp\\) y guardia.log.
Detalle: docs\\HISTORIAL_TECNICO.md "Huella del celular para lo muy delicado (02-12, app 1.33)".
Prueba: pruebas\\prueba_huella_celular.py.
"""
import base64
import os
import re
import secrets
import threading
import time

BASE = os.path.dirname(os.path.abspath(__file__))
LLAVES = os.path.join(BASE, 'claves', 'celular_huella.json')
REGISTRO = os.path.join(BASE, 'informes', 'huella_celular.log')
REGISTRO_MAX = 512 * 1024
PREFIJO = 'claude-huella-v1'
PREFIJO_REGISTRO = 'claude-huella-registro-v1'
VIGENCIA_S = 90               # el desafío vale 90 s (entre 60 y 120 pedidos)
REGISTRO_VIGENCIA_S = 180     # la llave que llegó espera 3 min el "sí" en el PC
MAX_PENDIENTES = 5
MAX_USADOS = 500
ACCION_MAX = 300
TIPOS = ('guardia', 'brave', 'cobro', 'carro', 'control',   # 02-12: + control (teclado y mouse, control_remoto.py)
         'archivos')                                       # 09-12: pasar archivos fuera de casa (archivos_celular.py)

GESTOR = None                 # Gestor de Claudia mientras corre (lo pone claudia._iniciar_celular)


def _nada(*a, **k):
    pass


def activo_global():
    """El gestor de Claudia si está activo (config + alguna huella registrada); None si no."""
    g = GESTOR
    try:
        return g if g is not None and g.activo() else None
    except Exception:
        return None


def limpiar_accion(t):
    t = re.sub(r'[\x00-\x1f\x7f]', ' ', str(t or ''))
    return re.sub(r'\s+', ' ', t).strip()[:ACCION_MAX]


def texto_monto(monto):
    if monto is None or monto == '':
        return ''
    return str(int(monto))


def mensaje(id_, tipo, accion, monto, vence):
    """Lo que firma la app (UTF-8). La app lo arma con los mismos datos que MUESTRA; aquí se arma con los guardados:
 si alguien cambia la acción o el monto en el camino, la firma no calza."""
    return '\n'.join([PREFIJO, str(id_), str(tipo), limpiar_accion(accion), texto_monto(monto),
                      str(int(vence))]).encode('utf-8')


def mensaje_registro(llave_b64):
    return (PREFIJO_REGISTRO + '\n' + str(llave_b64).strip()).encode('utf-8')


# ------------------------------------------------------------------ criptografía (cryptography, ya en el venv)
def cargar_llave(llave_b64):
    """Llave pública EC P-256 (X.509 SubjectPublicKeyInfo DER en base64, lo que da Android getEncoded()). None si no."""
    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        der = base64.b64decode(str(llave_b64 or '').strip(), validate=True)
        if not 60 <= len(der) <= 200:
            return None
        pub = serialization.load_der_public_key(der)
        if not isinstance(pub, ec.EllipticCurvePublicKey) or pub.curve.name != 'secp256r1':
            return None
        return pub
    except Exception:
        return None


def verificar(llave_b64, msg, firma_b64):
    """True si firma_b64 (ECDSA DER, SHA256withECDSA de Android) es la firma de msg con esa llave."""
    pub = cargar_llave(llave_b64)
    if pub is None:
        return False
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import ec
        firma = base64.b64decode(str(firma_b64 or '').strip(), validate=True)
        if not 8 <= len(firma) <= 80:
            return False
        try:
            pub.verify(firma, msg, ec.ECDSA(hashes.SHA256()))
            return True
        except InvalidSignature:
            return False
    except Exception:
        return False


def huella_llave(llave_b64):
    """Resumen corto de la llave (para el registro; nunca la llave entera)."""
    import hashlib
    return hashlib.sha256(str(llave_b64 or '').encode('ascii', 'ignore')).hexdigest()[:12]


# ------------------------------------------------------------------ llaves registradas (claves\, cifradas)
class Llaves:
    """claves\\celular_huella.json: [{"disp", "nombre", "llave" (base64 DER), "fecha"}] (con secretos.py)."""

    def __init__(self, ruta=LLAVES, cifrar=True):
        self.ruta = ruta
        self.cifrar = cifrar
        self.lock = threading.Lock()

    def _leer(self):
        try:
            if self.cifrar:
                import secretos
                d = secretos.leer_json(self.ruta)
            else:
                import json
                with open(self.ruta, encoding='utf-8') as f:
                    d = json.load(f)
        except (OSError, ValueError):
            return []
        except Exception:
            return []
        return [x for x in d if isinstance(x, dict) and x.get('disp') and x.get('llave')] if isinstance(d, list) else []

    def _escribir(self, lista):
        if self.cifrar:
            import secretos
            secretos.escribir_json(self.ruta, lista, ensure_ascii=False, indent=1)
        else:
            import archivo_seguro
            os.makedirs(os.path.dirname(self.ruta), exist_ok=True)
            archivo_seguro.escribir_json(self.ruta, lista, ensure_ascii=False, indent=1)

    def hay(self):
        with self.lock:
            return bool(self._leer())

    def de(self, disp):
        with self.lock:
            for x in self._leer():
                if x['disp'] == disp:
                    return x
        return None

    def guardar(self, disp, nombre, llave_b64):
        d = {'disp': str(disp), 'nombre': str(nombre or 'Celular')[:40], 'llave': str(llave_b64).strip(),
             'fecha': time.strftime('%Y-%m-%d %H:%M')}
        with self.lock:
            lista = [x for x in self._leer() if x['disp'] != d['disp']]
            lista.append(d)
            self._escribir(lista[-5:])
        return d

    def borrar(self, disp=None):
        with self.lock:
            lista = self._leer()
            queda = [x for x in lista if disp is not None and x['disp'] != disp]
            if len(queda) != len(lista):
                self._escribir(queda)
            return len(lista) - len(queda)


# ------------------------------------------------------------------ gestor
class Gestor:
    """Desafíos de huella de un solo uso.

 publicar(tipo, **datos) evento a la app (celular_servidor.publicar)
 cfg() dict de config (mira `celular_huella_delicado`, true por defecto)
 log(texto, color) claudia.log
 guardia_registrar(decision, nivel, herramienta, resumen, motivo) guardia.log
 al_pedir_registro(nombre) Claudia pregunta en el PC si registra la llave que llegó
 en_hilo(f, *args) cómo correr al_aprobar/al_rechazar (por defecto un hilo; las pruebas: directo)
 reloj() hora (las pruebas la mueven)
 """

    def __init__(self, publicar=None, cfg=None, log=None, llaves=None, registro=REGISTRO, guardia_registrar=None,
                 al_pedir_registro=None, en_hilo=None, reloj=None, temporizador=True):
        self.publicar = publicar or _nada
        self.cfg = cfg or (lambda: {})
        self.log = log or _nada
        self.llaves = llaves or Llaves()
        self.registro = registro
        self.guardia_registrar = guardia_registrar or _nada
        self.al_pedir_registro = al_pedir_registro or _nada
        self.en_hilo = en_hilo or (lambda f, *a: threading.Thread(target=f, args=a, daemon=True,
                                                                   name='huella').start())
        self.reloj = reloj or time.time
        self.temporizador = temporizador
        self.lock = threading.Lock()
        self.pendientes = {}          # id -> desafío (con al_aprobar / al_rechazar)
        self.usados = {}              # id -> hora (para avisar "repetido")
        self.por_registrar = None     # {'disp', 'nombre', 'llave', 't', 'ip'}

    # --- config
    def _cfg(self):
        c = self.cfg() if callable(self.cfg) else self.cfg
        return c if isinstance(c, dict) else {}

    def encendido(self):
        return self._cfg().get('celular_huella_delicado', True) is not False

    def activo(self):
        """True si se puede pedir la huella: config encendida y al menos un celular con la huella registrada."""
        return self.encendido() and self.llaves.hay()

    # --- registro (informes\huella_celular.log + guardia.log)
    def anotar(self, que, tipo='', accion='', monto=None, motivo='', disp=''):
        linea = '%s | %-10s | %-7s | %s%s%s%s' % (
            time.strftime('%Y-%m-%d %H:%M:%S'), que, tipo or '-', limpiar_accion(accion)[:160],
            (' | $%s' % texto_monto(monto)) if monto not in (None, '') else '',
            (' | celular %s' % disp) if disp else '', (' | ' + motivo) if motivo else '')
        try:
            if self.registro:
                d = os.path.dirname(self.registro)
                if d:
                    os.makedirs(d, exist_ok=True)
                if os.path.exists(self.registro) and os.path.getsize(self.registro) > REGISTRO_MAX:
                    os.replace(self.registro, self.registro + '.1')
                with open(self.registro, 'a', encoding='utf-8') as f:
                    f.write(linea + '\n')
        except OSError:
            pass
        decision = {'pide': 'pregunta', 'aprobado': 'permite'}.get(que, 'niega' if que in (
            'firma_mala', 'repetido', 'vencido', 'cambiado', 'desconocido', 'otro_celu', 'sin_llave') else que)
        try:
            self.guardia_registrar(decision, 'muy_delicada', 'Huella', '%s: %s' % (tipo or que, accion)[:200],
                                   'huella del celular: %s%s' % (que, (' (%s)' % motivo) if motivo else ''))
        except Exception:
            pass
        self.log('Huella del celular: %s %s%s' % (que, limpiar_accion(accion)[:100], (' (%s)' % motivo) if motivo
                                                   else ''), 'g' if que in ('pide', 'aprobado', 'registrada') else 'a')

    # --- desafíos
    def _limpiar(self, ahora):
        vencidos = [d for d in self.pendientes.values() if ahora > d['vence']]
        for d in vencidos:
            self.pendientes.pop(d['id'], None)
            self.usados[d['id']] = ahora
        if len(self.usados) > MAX_USADOS:
            for k in sorted(self.usados, key=self.usados.get)[:len(self.usados) - MAX_USADOS]:
                del self.usados[k]
        return vencidos

    def revisar_vencidos(self):
        """Los desafíos vencidos sin respuesta: al_rechazar('vencido'). Lo llama el temporizador (o las pruebas)."""
        with self.lock:
            vencidos = self._limpiar(self.reloj())
        for d in vencidos:
            self.anotar('vencido', d['tipo'], d['accion'], d.get('monto'), 'sin respuesta a tiempo')
            self._rechazar(d, 'vencido')

    def pedir(self, tipo, accion, monto=None, al_aprobar=None, al_rechazar=None, datos=None):
        """Manda un desafío a la app. Devuelve el desafío (sin las funciones) o None si la huella no está activa."""
        if tipo not in TIPOS or not self.activo():
            return None
        accion = limpiar_accion(accion)
        if not accion:
            return None
        if monto is not None:
            monto = int(monto)
        ahora = self.reloj()
        d = {'id': secrets.token_hex(16), 'tipo': tipo, 'accion': accion, 'monto': monto,
             'creado': ahora, 'vence': int(ahora + VIGENCIA_S), 'datos': datos or {},
             'al_aprobar': al_aprobar or _nada, 'al_rechazar': al_rechazar or _nada}
        viejos = []
        with self.lock:
            viejos += self._limpiar(ahora)
            while len(self.pendientes) >= MAX_PENDIENTES:
                k = min(self.pendientes, key=lambda x: self.pendientes[x]['creado'])
                viejos.append(self.pendientes.pop(k))
                self.usados[k] = ahora
            self.pendientes[d['id']] = d
        for v in viejos:
            self._rechazar(v, 'vencido')
        publico = self.publico(d)
        self.publicar('huella_desafio', **publico)
        self.anotar('pide', tipo, accion, monto)
        if self.temporizador:
            t = threading.Timer(VIGENCIA_S + 2, self.revisar_vencidos)
            t.daemon = True
            t.start()
        return publico

    @staticmethod
    def publico(d):
        # 'clase' (no 'tipo': el evento ya usa "tipo" = huella_desafio)
        return {'id': d['id'], 'clase': d['tipo'], 'accion': d['accion'], 'monto': d.get('monto'),
                'vence': d['vence'], 'vigencia': VIGENCIA_S}

    def pendientes_app(self):
        """Los desafíos vivos (GET /huella/pendiente: la app los muestra si se perdió el evento)."""
        with self.lock:
            ahora = self.reloj()
            return [self.publico(d) for d in sorted(self.pendientes.values(), key=lambda x: x['creado'])
                    if ahora <= d['vence']]

    def cancelar_todos(self, motivo='cancelado'):
        with self.lock:
            lista = list(self.pendientes.values())
            for d in lista:
                self.usados[d['id']] = self.reloj()
            self.pendientes.clear()
        for d in lista:
            self.anotar('cancelado', d['tipo'], d['accion'], d.get('monto'), motivo)
            self._rechazar(d, motivo)

    def _rechazar(self, d, motivo):
        try:
            self.en_hilo(d['al_rechazar'], motivo)
        except Exception:
            pass

    def responder(self, disp, datos):
        """POST /huella/responder {id, ok, firma, accion, monto}. (código, dict). Un solo intento por desafío."""
        datos = datos if isinstance(datos, dict) else {}
        id_ = str(datos.get('id') or '')
        if not re.fullmatch(r'[0-9a-f]{32}', id_):
            return 400, {'error': 'Desafío no válido.'}
        ahora = self.reloj()
        with self.lock:
            d = self.pendientes.pop(id_, None)
            repetido = d is None and id_ in self.usados
            self.usados[id_] = ahora
        if d is None:
            self.anotar('repetido' if repetido else 'desconocido', '', id_[:8], motivo='desafío ya usado o inexistente',
                        disp=disp)
            return 409, {'error': 'Ese pedido ya se usó o no existe. Pídeselo de nuevo a Claude.'}
        if not datos.get('ok'):
            self.anotar('rechazado', d['tipo'], d['accion'], d.get('monto'), str(datos.get('motivo') or
                                                                                 'el usuario dijo que no')[:80], disp)
            self._rechazar(d, 'no')
            return 200, {'ok': True, 'hecho': False}
        if ahora > d['vence']:
            self.anotar('vencido', d['tipo'], d['accion'], d.get('monto'), 'llegó tarde', disp)
            self._rechazar(d, 'vencido')
            return 410, {'error': 'Se acabó el tiempo para confirmar. Pídeselo de nuevo a Claude.'}
        if limpiar_accion(datos.get('accion')) != d['accion'] or texto_monto(datos.get('monto')) != texto_monto(
                d.get('monto')):
            self.anotar('cambiado', d['tipo'], d['accion'], d.get('monto'), 'la acción o el monto no calzan', disp)
            self._rechazar(d, 'cambiado')
            return 409, {'error': 'Lo que confirmaste no calza con lo que pidió Claude. No hice nada.'}
        reg = self.llaves.de(disp)
        if reg is None:
            self.anotar('sin_llave', d['tipo'], d['accion'], d.get('monto'), 'este celular no tiene huella registrada',
                        disp)
            self._rechazar(d, 'sin_llave')
            return 403, {'error': 'Este celular no tiene la huella registrada en el PC.'}
        if not verificar(reg['llave'], mensaje(d['id'], d['tipo'], d['accion'], d.get('monto'), d['vence']),
                         datos.get('firma')):
            self.anotar('firma_mala', d['tipo'], d['accion'], d.get('monto'), 'la firma no calza', disp)
            self._rechazar(d, 'firma')
            return 403, {'error': 'La firma de la huella no calza. No hice nada.'}
        if not self.encendido():
            self.anotar('apagado', d['tipo'], d['accion'], d.get('monto'), 'celular_huella_delicado false', disp)
            self._rechazar(d, 'apagado')
            return 403, {'error': 'La confirmación con huella está apagada en el PC.'}
        self.anotar('aprobado', d['tipo'], d['accion'], d.get('monto'), 'firma, desafío, plazo y acción OK', disp)
        publico = dict(self.publico(d), datos=d.get('datos') or {}, disp=disp)
        try:
            self.en_hilo(d['al_aprobar'], publico)
        except Exception:
            pass
        return 200, {'ok': True, 'hecho': True}

    # --- registro de la llave (una vez, desde la casa, confirmado en el PC)
    def estado(self, disp):
        reg = self.llaves.de(disp) if disp else None
        return {'encendido': self.encendido(), 'registrada': reg is not None,
                'fecha': (reg or {}).get('fecha', ''), 'por_confirmar': bool(
                    self.por_registrar and self.por_registrar.get('disp') == disp and
                    self.reloj() - self.por_registrar['t'] < REGISTRO_VIGENCIA_S),
                'pendientes': len(self.pendientes_app()), 'vigencia': VIGENCIA_S}

    def pedir_registro(self, disp, nombre, llave_b64, prueba_b64, en_casa):
        """POST /huella/registrar. La llave queda esperando el "sí" en el PC (confirmar_registro)."""
        if not en_casa:
            self.anotar('no_casa', '', 'registrar huella', motivo='solo desde el Wi-Fi de la casa', disp=disp)
            return 403, {'error': 'La huella se registra solo desde el Wi-Fi de la casa.'}
        if not self.encendido():
            return 403, {'error': 'La confirmación con huella está apagada en el PC (celular_huella_delicado).'}
        llave_b64 = str(llave_b64 or '').strip()
        if cargar_llave(llave_b64) is None:
            return 400, {'error': 'La llave de la huella no es válida.'}
        if not verificar(llave_b64, mensaje_registro(llave_b64), prueba_b64):
            self.anotar('firma_mala', '', 'registrar huella', motivo='la prueba de la llave no calza', disp=disp)
            return 403, {'error': 'La prueba de la huella no calza.'}
        with self.lock:
            self.por_registrar = {'disp': disp, 'nombre': str(nombre or 'Celular')[:40], 'llave': llave_b64,
                                  't': self.reloj()}
        self.anotar('por_registrar', '', 'registrar huella de %s (llave %s)' % (nombre, huella_llave(llave_b64)),
                    motivo='espera el "sí" en el PC', disp=disp)
        try:
            self.al_pedir_registro(str(nombre or 'Celular')[:40])
        except Exception:
            pass
        return 202, {'ok': True, 'estado': 'confirma_en_pc',
                     'texto': 'Ahora responde "sí" a Claude en el PC (hablándole o en la burbuja), no desde la app.'}

    def confirmar_registro(self):
        """Tras el "sí" dicho EN EL PC. True si guardó la llave."""
        with self.lock:
            p, self.por_registrar = self.por_registrar, None
        if not p or self.reloj() - p['t'] > REGISTRO_VIGENCIA_S:
            self.anotar('vencido', '', 'registrar huella', motivo='pasaron más de 3 min')
            return False
        self.llaves.guardar(p['disp'], p['nombre'], p['llave'])
        self.anotar('registrada', '', 'huella de %s (llave %s)' % (p['nombre'], huella_llave(p['llave'])),
                    motivo='confirmado en el PC', disp=p['disp'])
        self.publicar('huella_registrada', disp=p['disp'])
        return True

    def descartar_registro(self, motivo='no confirmado'):
        with self.lock:
            p, self.por_registrar = self.por_registrar, None
        if p:
            self.anotar('descartada', '', 'registrar huella de %s' % p['nombre'], motivo=motivo, disp=p['disp'])
        return bool(p)

    def borrar(self, disp):
        """POST /huella/borrar: quitar capacidad no necesita confirmación."""
        n = self.llaves.borrar(disp)
        self.anotar('borrada', '', 'huella del celular', motivo='pedido desde la app', disp=disp)
        return 200, {'ok': True, 'borradas': n}
