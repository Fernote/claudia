"""Guardián de rendimiento y aviso de temperatura (27-11, respaldos _antes_guardian_20261127). 0 tokens.

QUÉ PASABA (informes\\PC y casa\\lag_mouse_20261127.md): trabajos pesados de fondo (recorte de fondos con rembg, pruebas,
compilaciones, ayudantes) corren con prioridad normal, llenan el procesador y junto a Brave y Discord el mouse se traba.

1) GUARDIÁN: un hilo liviano (psutil, cada `guardian_cada_s` = 10 s; solo mide procesos cuando el procesador total ya está
 sobre `guardian_cpu_umbral` = 90 %) que, si el procesador pasa el umbral `guardian_cpu_segundos` (25) seguidos, mira
 qué procesos gastan más y a los "de fondo conocidos" les baja la prioridad a "por debajo de lo normal"
 (prioridad_juego.bajar_uno). NUNCA sube prioridades, NUNCA mata nada y SOLO toca lo de la lista blanca de abajo:
 python de la carpeta de proyectos (herramientas, pruebas, ayudantes), rembg, ComfyUI, ffmpeg, node/claude.exe de Claude Code, bash/git,
 compiladores. Todo lo demás queda intacto: juegos, Brave, Discord, Windows, antivirus, NVIDIA, Steam, Teams...
 y NUNCA lo que cuelga de Claudia (el propio Claudia y su lanzador, Claude 3D/electron, el servidor de voz RVC, VOICEVOX,
 el `claude -p` que responde): bajarlos haría más lenta a Claude. Avisa UNA vez ("Ojo: el procesador llegó al 97 %...
 le bajé la prioridad a X"), máximo 1 cada `guardian_aviso_min` (30) min.
2) TEMPERATURA: cada `guardian_temp_cada_s` (45 s) lee la gráfica (nvidia-smi, oculto). Sobre `guardian_gpu_max_c` (83)
 por `guardian_temp_segundos` (60) seguidos avisa (máx. 1 cada `guardian_temp_aviso_min` = 20 min) con la temperatura y
 qué programa usa más (nvidia-smi pmon; si no dice, el que más procesador gasta). La temperatura del PROCESADOR
 necesita administrador: desde el 28-11 la lee la tarea Claude_TempCPU (LibreHardwareMonitorLib + driver PawnIO,
 herramientas\\temp_cpu, solo cuando Claudia la pide) y `leer_temp_cpu` la toma de temp_cpu.json; si no hay lectura
 devuelve None y todo sigue como antes. Aviso sobre `guardian_cpu_max_c` (90).
3) PREGUNTAS (sin Claude, las engancha salud_pc.entender): "¿cómo está la temperatura?" -> responder_temperatura;
 "¿qué está trabando el PC?" -> responder_trabando.

Los avisos NO salen solos desde el hilo: quedan en `pendientes` y los dice el planificador de claudia.py
(_revisar_guardian) solo cuando Claude está libre, sin modo juego, sin "muda"/"calladita" y sin modo espera; si no
salen en 10 min se descartan (ya no sirven). Config en config.json: guardian_rendimiento, guardian_temperatura (true).
Prueba: pruebas\\prueba_guardian.py.
"""
import os
import re
import subprocess
import threading
import time

BASE = os.path.dirname(os.path.abspath(__file__))
SIN_VENTANA = 0x08000000

# nunca se tocan (se nombran solo para explicarlo; lo que no está en la lista blanca tampoco se toca)
PROTEGIDOS = re.compile(r'^(brave|discord|chrome|msedge|firefox|system|registry|svchost|csrss|dwm|explorer|winlogon|'
                        r'wininit|services|lsass|audiodg|msmpeng|nissrv|securityhealth\w*|nv\w*|steam\w*|riot\w*|vg\w*|'
                        r'electron|ms-teams|teams|whatsapp\w*|obs\w*|voicevox\w*|windowsterminal|conhost)(\.exe)?$', re.I)
# piezas de Claudia: si el python las tiene en su comando, no se toca
DE_CLAUDIA = ('claudia.py', 'servidor_claude', 'avatar3d', 'voicevox', 'celular_servidor', 'brave_claude', 'claude_host',
             'avatar_control')
# lista blanca por nombre del programa -> cómo se dice
BLANCA = {'rembg.exe': 'el recorte de fondos (rembg)', 'ffmpeg.exe': 'ffmpeg (video y audio)',
          'node.exe': 'Claude Code (node)', 'claude.exe': 'Claude Code', 'bash.exe': 'un script de bash',
          'sh.exe': 'un script de bash', 'git.exe': 'git', 'cl.exe': 'un compilador', 'link.exe': 'un compilador',
          'gcc.exe': 'un compilador', 'g++.exe': 'un compilador', 'cc1plus.exe': 'un compilador',
          'cargo.exe': 'un compilador', 'rustc.exe': 'un compilador', 'tsc.exe': 'un compilador',
          'msbuild.exe': 'un compilador', 'dotnet.exe': 'un compilador', '7z.exe': '7-Zip', 'pip.exe': 'pip',
          'comfyui.exe': 'ComfyUI'}
PYTHONES = ('python.exe', 'pythonw.exe', 'python3.exe', 'py.exe')


def _bonito(nombre):
    n = re.sub(r'\.exe$', '', str(nombre or ''), flags=re.I)
    return n[:1].upper() + n[1:] if n else 'un programa'


def clasificar(info, excluidos=()):
    """info = {'pid','name','cmd': [..], 'cwd': str}. -> texto para decirlo si se puede bajar sin riesgo; si no, None."""
    nombre = str(info.get('name') or '').lower()
    if info.get('pid') in excluidos or PROTEGIDOS.match(nombre):
        return None
    cmd = ' '.join(info.get('cmd') or []).lower().replace('/', '\\')
    if any(t in cmd for t in DE_CLAUDIA):
        return None
    if nombre in PYTHONES:
        if 'rembg' in cmd:
            return 'el recorte de fondos (rembg)'
        if 'comfyui' in cmd:
            return 'ComfyUI'
        donde = cmd + ' ' + str(info.get('cwd') or '').lower().replace('/', '\\')
        if 'la carpeta de proyectos' in donde or 'clauderapido' in donde:
            m = re.findall(r'([\w\-. ]+\.py)\b', ' '.join(info.get('cmd') or []))
            return 'una herramienta de Python (%s)' % os.path.basename(m[-1]) if m else 'un programa de Python'
        return None
    return BLANCA.get(nombre)


TEMP_CPU_JSON = r'C:\ProgramData\ClaudeTempCPU\salida\temp_cpu.json'
TEMP_CPU_TAREA = 'Claude_TempCPU'
TEMP_CPU_FRESCA_S = 60          # lectura más vieja que esto no sirve
TEMP_CPU_RELANZAR_S = 90        # no pedir la tarea más de 1 vez cada 90 s
TEMP_CPU_SIN_TAREA_S = 1800     # si la tarea no existe, no volver a intentar en 30 min
_TC = {'pedida': 0.0, 'no_hasta': 0.0}


def _temp_cpu_archivo(ruta=None, ahora=None):
    """Lee temp_cpu.json (lo escribe la tarea Claude_TempCPU). -> °C si es reciente y razonable; si no, None."""
    try:
        import json
        with open(ruta or TEMP_CPU_JSON, 'r', encoding='utf-8-sig') as f:
            d = json.load(f)
        t = float(d.get('t') or 0)
        v = d.get('temp_c')
        if v is None or abs((ahora or time.time()) - t) > TEMP_CPU_FRESCA_S:
            return None
        v = float(v)
        return v if 5 < v < 125 else None
    except Exception:
        return None


def _pedir_tarea_temp_cpu(ahora=None, correr=None):
    """Pide la tarea Claude_TempCPU (como administrador, ya aprobada al instalar; corre 15 min y se cierra). Oculto y sin
 esperar. Si la tarea no existe (no se instaló), no insiste en 30 min."""
    ahora = ahora or time.time()
    if ahora < _TC['no_hasta'] or ahora - _TC['pedida'] < TEMP_CPU_RELANZAR_S:
        return False
    _TC['pedida'] = ahora
    try:
        if correr:
            r = correr(['schtasks', '/run', '/tn', TEMP_CPU_TAREA])
        else:
            import sin_ventana
            r = subprocess.run(['schtasks', '/run', '/tn', TEMP_CPU_TAREA], capture_output=True, timeout=10,
                               **sin_ventana.kw()).returncode
        if r != 0:
            _TC['no_hasta'] = ahora + TEMP_CPU_SIN_TAREA_S
            return False
        return True
    except Exception:
        _TC['no_hasta'] = ahora + TEMP_CPU_SIN_TAREA_S
        return False


def leer_temp_cpu(esperar=0.0):
    """Temperatura del procesador en °C o None (si no hay lectura, todo sigue como antes).
 Desde el 28-11: LibreHardwareMonitorLib + driver PawnIO, por la tarea Claude_TempCPU (herramientas\\temp_cpu). Si la
 lectura está vieja, pide la tarea y, con `esperar` > 0 (preguntas de voz), espera hasta esos segundos."""
    v = _temp_cpu_archivo()
    if v is not None:
        return v
    if _pedir_tarea_temp_cpu() and esperar:
        fin = time.time() + float(esperar)
        while time.time() < fin:
            time.sleep(0.5)
            v = _temp_cpu_archivo()
            if v is not None:
                return v
    try:
        import psutil
        f = getattr(psutil, 'sensors_temperatures', None)       # en Windows no existe
        if f:
            for lista in (f() or {}).values():
                for s in lista:
                    if s.current:
                        return float(s.current)
    except Exception:
        pass
    return None


def _correr(args, timeout=8):
    r = subprocess.run(args, capture_output=True, timeout=timeout, creationflags=SIN_VENTANA)
    return r.stdout.decode('utf-8', 'replace') if r.returncode == 0 else ''


def leer_gpu():
    try:
        import salud_pc
        return salud_pc.leer_gpu()
    except Exception:
        return None


def proceso_gpu(correr=None):
    """El programa que más usa la gráfica (nvidia-smi pmon, columna sm %) o None si nadie la usa o no lo dice."""
    try:
        txt = (correr or _correr)(['nvidia-smi', 'pmon', '-c', '1', '-s', 'u'], 10)
        mejor, nombre = 0, None
        for ln in txt.splitlines():
            if ln.strip().startswith('#') or not ln.strip():
                continue
            c = ln.split()
            if len(c) >= 9 and c[3].isdigit() and int(c[3]) > mejor:
                mejor, nombre = int(c[3]), c[-1]
        return (nombre, mejor) if nombre else None
    except Exception:
        return None


class Guardian:
    """Todo inyectable para probarlo sin carga real: cpu_fn() -> %, procesos_fn() -> [{'pid','name','cpu','cmd','cwd',
 'creado'}] (cpu = % del total del PC), bajar_fn(pid, creado) -> bool, gpu_fn() -> {'temp','uso',...}."""

    def __init__(self, cfg_get, log=print, reloj=time.time, cpu_fn=None, procesos_fn=None, bajar_fn=None,
                 gpu_fn=None, proceso_gpu_fn=None, temp_cpu_fn=None, excluidos_fn=None):
        self.cfg = cfg_get
        self.log = log
        self.reloj = reloj
        self.cpu_fn = cpu_fn or self._cpu_real
        self.procesos_fn = procesos_fn or self._procesos_reales
        self.bajar_fn = bajar_fn or self._bajar_real
        self.gpu_fn = gpu_fn or leer_gpu
        self.proceso_gpu_fn = proceso_gpu_fn or proceso_gpu
        self.temp_cpu_fn = temp_cpu_fn or leer_temp_cpu
        self.excluidos_fn = excluidos_fn or self._excluidos_reales
        self.desde = 0.0                 # desde cuándo el procesador está sobre el umbral (0 = no)
        self.desde_gpu = 0.0
        self.desde_cpu_t = 0.0
        self.prox_temp = 0.0
        self.t_aviso = {'cpu': -1e9, 'gpu': -1e9, 'cputemp': -1e9}
        self.pendientes = []             # [(t, texto)]
        self.ultimo = {}                 # {'t','cpu','tops': [(nombre, %)], 'bajados': [(texto, nombre, %)]}
        self.bajados_total = 0
        self.ultima_cpu = 0.0
        self._psutil_primado = False

    # ------------------------------------------------------------ lecturas reales
    def _cpu_real(self):
        import psutil
        return psutil.cpu_percent(interval=None)

    def _procesos_reales(self):
        import psutil
        n = psutil.cpu_count() or 1
        salida = []
        for p in psutil.process_iter(['pid', 'name']):
            try:
                c = p.cpu_percent(interval=None) / n        # la 1.ª vez da 0: sirve para "cebar" la medida
                if c < 0.5:
                    continue
                d = {'pid': p.pid, 'name': p.info.get('name') or '', 'cpu': c, 'cmd': [], 'cwd': '',
                     'creado': p.create_time()}
                try:
                    d['cmd'] = p.cmdline()
                    d['cwd'] = p.cwd()
                except Exception:
                    pass
                salida.append(d)
            except Exception:
                continue
        salida.sort(key=lambda d: -d['cpu'])
        return salida

    def _excluidos_reales(self):
        """Claudia, su lanzador (padres) y todo lo que cuelga de él (Claude 3D, RVC, VOICEVOX, claude -p...)."""
        try:
            import psutil
            yo = psutil.Process(os.getpid())
            s = {yo.pid}
            s.update(p.pid for p in yo.parents())
            s.update(p.pid for p in yo.children(recursive=True))
            return s
        except Exception:
            return {os.getpid()}

    def _bajar_real(self, pid, creado=None):
        import prioridad_juego
        return prioridad_juego.bajar_uno(pid, creado)

    # ------------------------------------------------------------ lógica
    def tick(self):
        """Una vuelta (cada ~10 s). Devuelve lo que bajó en esta vuelta (lista), casi siempre []."""
        ahora = self.reloj()
        hecho = []
        try:
            hecho = self._vuelta_cpu(ahora)
        except Exception as e:
            self.log('Guardián: no pude revisar el procesador (%s)' % str(e)[:100])
        try:
            if ahora >= self.prox_temp and self.cfg('guardian_temperatura', True):
                self.prox_temp = ahora + float(self.cfg('guardian_temp_cada_s', 45) or 45)
                self._vuelta_temp(ahora)
        except Exception as e:
            self.log('Guardián: no pude revisar la temperatura (%s)' % str(e)[:100])
        return hecho

    def _vuelta_cpu(self, ahora):
        cpu = self.ultima_cpu = float(self.cpu_fn())
        umbral = float(self.cfg('guardian_cpu_umbral', 90) or 90)
        if cpu < umbral:
            self.desde = 0.0
            return []
        if not self.desde:
            self.desde = ahora
            self.procesos_fn()                  # ceba la medida de cada proceso (la 1.ª lectura siempre da 0)
            return []
        if ahora - self.desde < float(self.cfg('guardian_cpu_segundos', 25) or 25):
            return []
        self.desde = ahora                      # si sigue alto, se vuelve a mirar en otros 25 s
        procesos = self.procesos_fn()
        minimo = float(self.cfg('guardian_min_pct', 3) or 3)
        excl = self.excluidos_fn()
        tops = _agrupar(procesos)
        bajados = []
        for d in procesos:
            if d['cpu'] < minimo:
                break
            texto = clasificar(d, excl)
            if texto and self.bajar_fn(d['pid'], d.get('creado')):
                bajados.append((texto, d['name'], d['cpu'], d['pid']))
        self.ultimo = {'t': ahora, 'cpu': cpu, 'tops': tops[:4], 'bajados': bajados}
        if not bajados:
            self.log('Guardián: procesador al %d %% hace %d s; lo que más gasta (%s) no se puede bajar sin riesgo'
                     % (cpu, self.cfg('guardian_cpu_segundos', 25), ', '.join('%s %d %%' % t for t in tops[:3])))
            return []
        self.bajados_total += len(bajados)
        quien = _unir(sorted({b[0] for b in bajados}))
        self.log('Guardián: procesador al %d %%; bajé la prioridad de %d proceso(s): %s' % (
            cpu, len(bajados), ', '.join('%s (pid %d, %d %%)' % (b[1], b[3], b[2]) for b in bajados)))
        if ahora - self.t_aviso['cpu'] >= 60.0 * float(self.cfg('guardian_aviso_min', 30) or 30):
            self.t_aviso['cpu'] = ahora
            self._avisar('Ojo: el procesador llegó al %d %% y el PC se podía trabar. Lo que más trabajaba era %s; '
                         'le bajé la prioridad para que el mouse no se pegue.' % (round(cpu), quien), ahora)
        return bajados

    def _vuelta_temp(self, ahora):
        info = self.gpu_fn()
        maximo = float(self.cfg('guardian_gpu_max_c', 83) or 83)
        seg = float(self.cfg('guardian_temp_segundos', 60) or 60)
        gap = 60.0 * float(self.cfg('guardian_temp_aviso_min', 20) or 20)
        if info and info.get('temp', 0) > maximo:
            if not self.desde_gpu:
                self.desde_gpu = ahora
            elif ahora - self.desde_gpu >= seg and ahora - self.t_aviso['gpu'] >= gap:
                self.t_aviso['gpu'] = ahora
                g = self.proceso_gpu_fn()
                quien = ('lo que más usa la gráfica es %s' % _bonito(g[0])) if g else self._quien_gasta_cpu()
                self.log('Guardián: gráfica a %d °C hace %d s (%s)' % (info['temp'], ahora - self.desde_gpu, quien))
                self._avisar('Ojo: la tarjeta gráfica está a %d grados hace un rato; %s.' % (info['temp'], quien), ahora)
        else:
            self.desde_gpu = 0.0
        tc = self.temp_cpu_fn()
        maxc = float(self.cfg('guardian_cpu_max_c', 90) or 90)
        if tc is not None and tc > maxc:
            if not self.desde_cpu_t:
                self.desde_cpu_t = ahora
            elif ahora - self.desde_cpu_t >= seg and ahora - self.t_aviso['cputemp'] >= gap:
                self.t_aviso['cputemp'] = ahora
                quien = self._quien_gasta_cpu()
                self.log('Guardián: procesador a %d °C (%s)' % (tc, quien))
                self._avisar('Ojo: el procesador está a %d grados hace un rato; %s.' % (tc, quien), ahora)
        else:
            self.desde_cpu_t = 0.0

    def _quien_gasta_cpu(self):
        try:
            tops = _agrupar(self.procesos_fn())
            if tops and tops[0][1] >= 3:
                return 'lo que más procesador gasta es %s' % _bonito(tops[0][0])
        except Exception:
            pass
        return 'no veo un programa que la esté exigiendo, puede ser el calor de la pieza'

    def _avisar(self, texto, ahora):
        self.pendientes.append((ahora, texto))

    def paso(self, libre):
        """Textos para decir YA (solo si libre); los de más de 10 min se descartan."""
        ahora = self.reloj()
        self.pendientes = [(t, x) for t, x in self.pendientes if ahora - t < 600]
        if not libre or not self.pendientes:
            return []
        textos = [x for _, x in self.pendientes]
        self.pendientes = []
        return textos


def _agrupar(procesos):
    """Suma el procesador por nombre de programa (Brave tiene decenas de procesos) -> [(nombre, %)] de mayor a menor."""
    suma = {}
    for d in procesos:
        n = _bonito(d['name'])
        suma[n] = suma.get(n, 0.0) + d['cpu']
    return sorted(suma.items(), key=lambda kv: -kv[1])


def _unir(lista):
    if len(lista) <= 1:
        return ''.join(lista)
    return ', '.join(lista[:-1]) + ' y ' + lista[-1]


# ----------------------------------------------------------------- lo que usa claudia.py
GUARDIAN = None
_HILO = None


def iniciar(cfg_get, log=print):
    """Crea el guardián y su hilo (una sola vez). Se llama desde el planificador, mucho después de arrancar."""
    global GUARDIAN, _HILO
    if GUARDIAN is None:
        GUARDIAN = Guardian(cfg_get, log)
        try:
            import psutil
            psutil.cpu_percent(interval=None)       # ceba la medida del total
        except Exception:
            pass
    if _HILO is None or not _HILO.is_alive():
        def bucle():
            while True:
                try:
                    if GUARDIAN.cfg('guardian_rendimiento', True):
                        GUARDIAN.tick()
                except Exception:
                    pass
                time.sleep(max(5.0, float(GUARDIAN.cfg('guardian_cada_s', 10) or 10)))
        _HILO = threading.Thread(target=bucle, daemon=True, name='guardian_rendimiento')
        _HILO.start()
    return GUARDIAN


def paso(libre):
    return GUARDIAN.paso(libre) if GUARDIAN is not None else []


def _muestra_ahora(espera=1.5):
    """Procesos ahora mismo (mide 1,5 s): [(nombre, %)] y el % total."""
    import psutil
    g = GUARDIAN or Guardian(lambda k, d=None: d)
    g.procesos_fn()
    psutil.cpu_percent(interval=None)
    time.sleep(espera)
    total = psutil.cpu_percent(interval=None)
    return total, _agrupar(g.procesos_fn())


def responder_trabando(cfg=None):
    """"¿Qué está trabando el PC?": procesador ahora, los que más gastan y lo último que bajó el guardián."""
    cfg = cfg or {}
    try:
        total, tops = _muestra_ahora()
    except Exception:
        return 'No pude medir el procesador ahora.'
    mem = ''
    try:
        import psutil
        m = psutil.virtual_memory().percent
        mem = ' La memoria va al %d %%.' % round(m) if m >= 85 else ''
    except Exception:
        pass
    if tops and tops[0][1] >= 3:
        quien = ', '.join('%s %d %%' % (n, round(c)) for n, c in tops[:3] if c >= 3)
        texto = 'El procesador va al %d %%. Lo que más gasta: %s.' % (round(total), quien)
    else:
        texto = 'El procesador va al %d %% y ningún programa lo está exigiendo ahora.' % round(total)
    u = GUARDIAN.ultimo if GUARDIAN is not None else {}
    if u.get('bajados') and time.time() - u.get('t', 0) < 1800:
        texto += ' Hace %d minutos le bajé la prioridad a %s.' % (
            max(1, round((time.time() - u['t']) / 60)), _unir(sorted({b[0] for b in u['bajados']})))
    return texto + mem


def responder_temperatura(cfg=None):
    """"¿Cómo está la temperatura?": gráfica (la del procesador no se puede leer sin administrador)."""
    cfg = cfg or {}
    info = leer_gpu()
    tc = leer_temp_cpu(esperar=6)
    try:
        import psutil
        cpu = round(psutil.cpu_percent(interval=0.5))
    except Exception:
        cpu = None
    maximo = float(cfg.get('guardian_gpu_max_c', 83) or 83)
    partes = []
    if info:
        t = info['temp']
        est = 'fresca' if t < 70 else 'tibia, normal' if t <= maximo else 'caliente'
        partes.append('La gráfica está a %d grados: %s.' % (t, est))
    else:
        partes.append('No pude leer la temperatura de la gráfica.')
    if tc is not None:
        partes.append('El procesador está a %d grados.' % round(tc))
    elif cpu is not None:
        partes.append('La temperatura del procesador no la puedo leer sin permiso de administrador; va al %d %% de uso.'
                      % cpu)
    return ' '.join(partes)
