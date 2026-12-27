"""Claude tibio (25-11, idea n.º 1 de informes\\ideas_github_20261125.md).

Cada pedido de Claude abre un `claude -p` nuevo y Claude Code tarda 1-3 s solo en ARRANCAR (cargar Node, ajustes,
hook del guardia, sesión). Aquí se deja UN proceso ya arrancado esperando, con exactamente las mismas banderas que
tendría el próximo pedido pero con `--input-format stream-json` en vez del texto: no manda NADA a Claude hasta que
llega el pedido (cero tokens mientras espera). Al llegar el pedido se le escribe el mensaje, se cierra su entrada y
responde igual que un `claude -p` normal; después se cierra (un solo uso: nada de historial que crezca).

Reglas:
- La "clave" del tibio = todas las banderas (modo, modelo, herramientas, permisos, prompt con personaje y
 personalidad, sesión que retoma, ajustes con el guardia) + el origen (PC/celular) + la versión de la sesión.
 Si el pedido real no tiene la MISMA clave, el tibio se descarta y se usa el camino de siempre.
- Máximo 1 tibio; vida máxima `vida_min` (config "claude_tibio_vida_min", 10); quien lo usa decide no tenerlo
 mientras se juega.
- El guardia sigue igual: el hook PreToolUse viene de ajustes-claude-p.json (`--settings`), que va en las banderas.
"""
import json
import subprocess
import threading
import time

ENTRADA = ['--input-format', 'stream-json']


def args_tibio(args):
    """[claude, '-p', texto, resto...] -> [claude, '-p', '--input-format', 'stream-json', resto...]."""
    return list(args[:2]) + ENTRADA + list(args[3:])


def clave(args, origen='', version=None):
    """Lo que debe coincidir: todo menos el texto del pedido (args[2])."""
    return (tuple(args[:2]) + tuple(args[3:]), str(origen or ''), version)


def mensaje(texto):
    return json.dumps({'type': 'user', 'message': {'role': 'user', 'content': texto}}, ensure_ascii=False) + '\n'


def enviar(proc, texto):
    """Le pasa el pedido al proceso tibio y cierra su entrada (así termina al responder). True si se pudo."""
    try:
        if proc.poll() is not None:
            return False
        proc.stdin.write(mensaje(texto))
        proc.stdin.flush()
        proc.stdin.close()
        return True
    except Exception:
        return False


def _matar(proc):
    try:
        if proc.poll() is None:
            proc.kill()
    except Exception:
        pass
    for f in (proc.stdin, proc.stdout, proc.stderr):     # 26-11: cerrar sus tuberías (no quedan abiertas)
        try:
            if f is not None:
                f.close()
        except Exception:
            pass


class Tibio:
    def __init__(self, cwd, vida_min=10, log=None, revisar_cada=20, al_revisar=None):
        self.cwd = cwd
        self.vida = max(1.0, float(vida_min or 10)) * 60
        self.log = log or (lambda *a, **k: None)
        self.al_revisar = al_revisar          # se llama en cada vuelta del vigilante si hay un tibio vivo
        self._lock = threading.Lock()
        self._item = None                     # {'proc', 'clave', 't'}
        self.usados = 0
        self.descartados = 0
        self.ultimo_listo_s = None            # cuánto llevaba esperando el último tibio usado
        self._revisar_cada = revisar_cada
        if revisar_cada:
            threading.Thread(target=self._vigilar, daemon=True).start()

    # ---------- estado
    def vivo(self):
        with self._lock:
            it = self._item
        return bool(it and it['proc'].poll() is None and time.time() - it['t'] < self.vida)

    def clave_actual(self):
        with self._lock:
            return self._item['clave'] if self._item else None

    # ---------- preparar / tomar / descartar
    def preparar(self, args, k, env=None):
        """Deja listo un proceso con estas banderas (args = los de un pedido normal, con cualquier texto en args[2]).
 Si ya hay uno vivo con la misma clave, no hace nada. Devuelve True si lanzó uno nuevo."""
        with self._lock:
            it = self._item
            if it and it['clave'] == k and it['proc'].poll() is None and time.time() - it['t'] < self.vida:
                return False
            self._item = None
        if it:
            _matar(it['proc'])
            self.descartados += 1
            self.log('Claude tibio: descarto el anterior (%s)' % (
                'cambió modo, modelo, personaje, sesión u origen' if it['clave'] != k else 'viejo o cerrado'), 'g')
        p = subprocess.Popen(args_tibio(args), cwd=self.cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True, encoding='utf-8', errors='replace',
                             creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), env=env)
        with self._lock:
            viejo, self._item = self._item, {'proc': p, 'clave': k, 't': time.time()}
        if viejo:                               # otro hilo preparó uno a la vez: queda solo el más nuevo
            _matar(viejo['proc'])
        return True

    def tomar(self, k):
        """El proceso tibio si sirve para este pedido (misma clave, vivo y no viejo), o None. Siempre lo saca de la
 espera: un solo uso; si no sirve, se cierra."""
        with self._lock:
            it, self._item = self._item, None
        if not it:
            return None
        edad = time.time() - it['t']
        motivo = None
        if it['proc'].poll() is not None:
            motivo = 'se cerró solo'
        elif edad >= self.vida:
            motivo = 'viejo'
        elif it['clave'] != k:
            motivo = 'el pedido va con otras banderas'
        if motivo:
            _matar(it['proc'])
            self.descartados += 1
            self.log('Claude tibio: no sirve para este pedido (%s), arranco uno normal' % motivo, 'g')
            return None
        self.usados += 1
        self.ultimo_listo_s = edad
        return it['proc']

    def descartar(self, motivo='', solo=None):
        """solo = el item que se revisó: si mientras tanto otro hilo lo usó y preparó uno nuevo, el nuevo no se toca
 (26-11: el vigilante podía cerrar un tibio recién preparado)."""
        with self._lock:
            if solo is not None and self._item is not solo:
                return False
            it, self._item = self._item, None
        if it:
            _matar(it['proc'])
            self.descartados += 1
            if motivo:
                self.log('Claude tibio: cerrado (%s)' % motivo, 'g')
        return bool(it)

    def cerrar(self):
        self.descartar()

    # ---------- vigilante
    def revisar(self):
        with self._lock:
            it = self._item
        if not it:
            return
        if it['proc'].poll() is not None:
            self.descartar('se cerró solo', solo=it)
        elif time.time() - it['t'] >= self.vida:
            self.descartar('pasaron %d min sin pedidos' % round(self.vida / 60), solo=it)
        elif self.al_revisar is not None:
            try:
                self.al_revisar()
            except Exception as e:
                self.log('Claude tibio: revisión falló (%s)' % e, 'a')

    def _vigilar(self):
        while True:
            time.sleep(self._revisar_cada)
            try:
                self.revisar()
            except Exception:
                pass
