"""Estado de Discord ("Rich Presence"): tu perfil muestra lo que hace Claude ("Conversando con Claude", "Claude cantando").

Viene APAGADO. Para usarlo hace falta una "aplicación" de Discord creada por el usuario en
https://discord.com/developers/applications (gratis; su número "Application ID" va en config.json):
 "discord_estado": true, "discord_client_id": "123456789012345678"
Habla con el Discord abierto en el PC por su tubería local (\\\\.\\pipe\\discord-ipc-0), sin internet propio,
sin contraseñas y sin librerías extra (mismo protocolo que pypresence, MIT). Si Discord está cerrado, no hace nada.
Discord acepta ~5 cambios cada 20 s: aquí se cambia como mucho uno cada 15 s.
"""
import json
import os
import struct
import time
import uuid


class EstadoDiscord:
    def __init__(self, client_id):
        self.client_id = str(client_id).strip()
        self.tuberia = None
        self.ultimo = None
        self.t_ultimo = 0.0
        self.inicio = int(time.time())

    def _enviar(self, op, datos):
        cuerpo = json.dumps(datos).encode('utf-8')
        self.tuberia.write(struct.pack('<II', op, len(cuerpo)) + cuerpo)
        self.tuberia.flush()
        cabeza = self.tuberia.read(8)
        if len(cabeza) < 8:
            raise OSError('Discord cerró la conexión')
        _, largo = struct.unpack('<II', cabeza)
        return json.loads(self.tuberia.read(largo).decode('utf-8', 'replace') or '{}')

    def conectar(self):
        if self.tuberia is not None:
            return True
        if not self.client_id:
            return False
        for i in range(10):
            try:
                self.tuberia = open(r'\\.\pipe\discord-ipc-%d' % i, 'r+b', buffering=0)
                break
            except OSError:
                continue
        if self.tuberia is None:
            return False
        try:
            r = self._enviar(0, {'v': 1, 'client_id': self.client_id})
            if r.get('evt') != 'READY':
                raise OSError(r.get('message') or 'Discord no aceptó la aplicación')
            return True
        except Exception:
            self.cerrar()
            return False

    def poner(self, detalle, estado=''):
        """Cambia el texto del perfil (si cambió y pasaron 15 s desde el último cambio)."""
        clave = (detalle, estado)
        if clave == self.ultimo or time.time() - self.t_ultimo < 15:
            return False
        if not self.conectar():
            return False
        actividad = {'details': detalle[:128], 'timestamps': {'start': self.inicio}}
        if estado:
            actividad['state'] = estado[:128]
        try:
            self._enviar(1, {'cmd': 'SET_ACTIVITY', 'args': {'pid': os.getpid(), 'activity': actividad},
                             'nonce': uuid.uuid4().hex})
            self.ultimo, self.t_ultimo = clave, time.time()
            return True
        except Exception:
            self.cerrar()
            return False

    def cerrar(self):
        try:
            if self.tuberia is not None:
                self.tuberia.close()
        except Exception:
            pass
        self.tuberia = None
