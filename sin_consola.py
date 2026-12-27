"""Sin consola (28-10): lo que antes había que hacer escribiendo comandos, ahora por VOZ o por el MENÚ de Claudia.

 "Claude, reiníciate" / menú Avanzado "Reiniciar Claudia" -> relanzar(): un ayudante aparte espera a que Claudia
 se cierre y lo vuelve a abrir con el acceso de Inicio de Windows. NUNCA toca el computador.
 "Claude, graba mi voz" / "Grabar mi voz (30 s)…" -> claudia.py graba con SU micrófono (el de config
 "microfono") y aquí se arma la huella (voz_usuario.py). Deja "solo_mi_voz" en "anotar" (no ignora a nadie).
 "Claude, recarga la extensión de Brave" (y sola al arrancar si cambiaron sus archivos) -> recargar_extension().
 "Claude, conecta mi calendario" / "Conectar Calendario…" -> conectar_calendario(): abre Google en el navegador
 (calendario.py --autorizar, sin ventana negra). La cuenta y el "Permitir" los pone el usuario.
 Acciones de ADMINISTRADOR (ocultar/mostrar Tailscale, abrir el puerto del celular): admin() solo LANZA el script
 de la lista fija ADMIN con "Ejecutar como administrador": Windows pregunta "¿Permitir?" y decide el usuario.
 Nunca se salta esa pregunta.
 "Claude, abre el manual" -> abre LEEME.txt.

Claude (claude -p de Claudia) no puede usar nada de esto: guardia.py prohíbe nombrar sin_consola.py, los scripts de
administrador y "voz_usuario.py grabar/inscribir".
Uso interno (lo lanza Claudia, no el usuario): pythonw.exe -B sin_consola.py --relanzar <pid>
"""
import ctypes
import hashlib
import json
import os
import re

import datos_trabajo as DT     # 20-11: datos del trabajo en memoria (no se suben al repositorio)
import subprocess
import sys
import time

BASE = os.path.dirname(os.path.abspath(__file__))
PYTHONW = os.path.join(BASE, 'venv', 'Scripts', 'pythonw.exe')
REGISTRO = os.path.join(BASE, 'tmp', 'sin_consola.log')
ACCESO_INICIO = os.path.join(os.environ.get('APPDATA', ''), 'Microsoft', 'Windows', 'Start Menu', 'Programs',
                             'Startup', 'Claudia.lnk')
HUELLA_EXT = os.path.join(BASE, 'memoria', 'brave_extension_huella.json')
LEEME = os.path.join(BASE, 'LEEME.txt')

# Scripts de administrador permitidos (nombre -> (script en herramientas\, argumentos, para qué)). Solo estos.
ADMIN = {
    'ocultar_tailscale': ('ocultar_tailscale.ps1', '', 'ocultar Tailscale'),
    'mostrar_tailscale': ('ocultar_tailscale.ps1', '-Devolver', 'volver a mostrar Tailscale'),
    'firewall_celular': ('celular_firewall.ps1', '', 'abrir el puerto de la app del celular'),
}

DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200
CREATE_BREAKAWAY_FROM_JOB = 0x01000000
CREATE_NO_WINDOW = 0x08000000


def anotar(texto):
    try:
        os.makedirs(os.path.dirname(REGISTRO), exist_ok=True)
        with open(REGISTRO, 'a', encoding='utf-8') as f:
            f.write('%s %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), texto))
    except Exception:
        pass


# ----------------------------------------------------------------- qué pidió (texto ya normalizado)
# 04-11: Whisper a veces escribe "Claude," como "Amigo," (pasó con "Amigo, reiníciate" -> Claude lo cerró sin volver a abrir)
_PRE = r'^(?:(?:claude|claudio|claudia|claude|oye|por favor|amigo|amiga|miko|mico|migu|manito|mi amiga|mi amigo)\s+)*'
_FIN = r'(?:\s+(?:por favor|porfa|claude|ahora|ya))*$'
REINICIAR = re.compile(_PRE + r'(?:reiniciate|reiniciese|reinicia(?:te)? (?:a )?(?:claudia|el asistente|tu programa|'
                       r'el programa(?: de claudia)?|claudia y (?:a )?claude|todo claudia)|reinicia(?:te)? (?:completa|entera|'
                       r'del todo|toda)|vuelve a (?:arrancar|iniciar)(?:te)?|apagate y (?:vuelve a )?(?:prende|prender|enciende|encender)(?:te)?|'
                       r'reinicio de claudia)' + _FIN)
GRABAR_VOZ = re.compile(_PRE + r'(?:graba(?:me)?|grabar|aprende(?:te)?|aprender|memoriza|registra|guarda)'
                        r'(?: (?:a )?(?:reconocer|conocer))? (?:de nuevo |otra vez )?(?:mi voz|como suena mi voz)'
                        r'(?: (?:de nuevo|otra vez|para reconocerme))?' + _FIN + r'|' + _PRE +
                        r'(?:aprende|aprender) a reconocer(?:me| mi voz)' + _FIN)
RECARGAR_EXT = re.compile(r'\b(?:recarga|recargar|recargues|reinicia|actualiza|refresca)\b (?:la |tu |mi )?'
                          r'extension(?: de (?:brave|claude|claudia))?\b')
CONECTAR_CAL = re.compile(r'\b(?:conecta|conectar|reconecta|reconectar|vincula|vincular|enlaza)\b (?:de nuevo |otra vez )?'
                          r'(?:(?:mi|el|tu|con|a) )?(?:google )?(?:calendario|calendar)\b')
PARA_AGENDAR = re.compile(r'\b(?:agendar|agende|agendes|agendas|escribir|escriba|crear eventos|crear citas|anotar|'
                          r'modificar|editar|escritura|poner eventos)\b')
# 04-11 (encargos_fuentes.py): TDR desde el mensaje (Mensajes, solo lectura) y desde Chat (token de usuario de solo lectura)
CONECTAR_MENSAJE = re.compile(r'\b(?:conecta|conectar|reconecta|reconectar|vincula|vincular|enlaza|activa)\b '
                             r'(?:de nuevo |otra vez )?(?:(?:mi|el|tu|con|a) )?(?:mensaje|mensajes|mail|email|e mail|'
                             r'almacenamiento|almacenamiento)'
                             r'(?: de (?:la )?(?:pega|trabajo|' + DT.EMPRESA_RE + r'))?\b')
CONECTAR_CHAT = re.compile(r'\b(?:conecta|conectar|reconecta|reconectar|vincula|vincular|enlaza|activa|guarda|'
                            r'guardar)\b (?:de nuevo |otra vez )?(?:(?:mi|el|tu|con|a) )?(?:token (?:de )?)?'
                            r'(?:chat|slak|eslak|echat)\b')
PARA_TDR = re.compile(r'\b(?:tdr|t d r|te de erre|terminos de referencia|encargos|entregables|proyectos|bases|'
                      r'gantt|cronogramas?|adjuntos)\b')
OCULTAR_TS = re.compile(r'\b(?:oculta|ocultar|esconde|esconder|quita|saca)\b (?:el (?:icono|acceso) (?:de )?|a )?'
                        r'(?:tailscale|tail scale|teil scale|tailskel)\b')
MOSTRAR_TS = re.compile(r'\b(?:muestra|mostrar|devuelve|vuelve a mostrar|pon de nuevo|deja ver)\b (?:el (?:icono|acceso) '
                        r'(?:de )?|a )?(?:tailscale|tail scale|teil scale|tailskel)\b')
FIREWALL = re.compile(r'\b(?:abre|abrir|configura|configurar|arregla|arreglar|activa|activar|prepara)\b (?:el )?'
                      r'(?:puerto|firewall|cortafuegos)\b.{0,30}\b(?:celular|telefono|app|aplicacion)\b')
MANUAL = re.compile(_PRE + r'(?:abre|abreme|muestrame|muestra) (?:el |tu |mi )?(?:manual|leeme|lee me)'
                    r'(?: de (?:claudia|claude|usuario|instrucciones))?' + _FIN)


def entender(n):
    """('reiniciar' | 'grabar_voz' | 'recargar_extension' | 'conectar_calendario' | 'admin' | 'manual', valor) o None."""
    n = re.sub(r'\s+', ' ', (n or '').strip())
    if not n or len(n.split()) > 14:
        return None
    if re.search(r'\b(no|nunca)\b (?:\w+ ){0,2}(reinicies|grabes|recargues|conectes|ocultes|abras)\b', n):
        return None
    if REINICIAR.search(n):
        return ('reiniciar', None)
    if GRABAR_VOZ.search(n):
        return ('grabar_voz', None)
    if RECARGAR_EXT.search(n):
        return ('recargar_extension', None)
    if CONECTAR_CAL.search(n):
        # 29-10: "conecta mi calendario para agendar" = permiso aparte para crear eventos (agendar.py)
        if PARA_AGENDAR.search(n):
            return ('conectar_calendario', 'nuevo' if re.search(r'\b(?:reconecta|reconectar|de nuevo|otra vez)\b', n)
                    else 'escritura')
        return ('conectar_calendario', None)
    # 04-11: "conecta mi mensaje para los TDR" (Mensajes solo lectura) / "conecta Chat para los TDR" (token del portapapeles)
    if CONECTAR_MENSAJE.search(n) and PARA_TDR.search(n):
        return ('conectar_mensaje', 'nuevo' if re.search(r'\b(?:reconecta|reconectar|de nuevo|otra vez)\b', n) else None)
    if CONECTAR_CHAT.search(n) and (PARA_TDR.search(n) or re.search(r'\btoken\b', n)):
        return ('conectar_chat', None)
    if OCULTAR_TS.search(n):
        return ('admin', 'ocultar_tailscale')
    if MOSTRAR_TS.search(n):
        return ('admin', 'mostrar_tailscale')
    if FIREWALL.search(n):
        return ('admin', 'firewall_celular')
    if MANUAL.search(n):
        return ('manual', None)
    return None


# ----------------------------------------------------------------- reiniciar Claudia
def _popen_suelto(args, **kw):
    """Proceso independiente de Claudia (sigue vivo cuando Claudia se cierra)."""
    flags = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW
    try:
        return subprocess.Popen(args, creationflags=flags | CREATE_BREAKAWAY_FROM_JOB, close_fds=True, **kw)
    except OSError:                       # el trabajo de Windows no deja "salirse": sin ese permiso
        return subprocess.Popen(args, creationflags=flags, close_fds=True, **kw)


def relanzar(pid=None, lanzar=None):
    """Deja listo el ayudante que vuelve a abrir Claudia cuando este proceso termine. True si quedó lanzado.
 `lanzar` (pruebas): función que recibe la lista de argumentos en vez de abrir el proceso de verdad."""
    pid = int(pid or os.getpid())
    args = [PYTHONW if os.path.exists(PYTHONW) else sys.executable, '-B', os.path.abspath(__file__), '--relanzar', str(pid)]
    try:
        (lanzar or (lambda a: _popen_suelto(a, cwd=BASE)))(args)
        anotar('Reinicio pedido: espero que termine el proceso %d' % pid)
        return True
    except Exception as e:
        anotar('No pude lanzar el ayudante de reinicio: %s' % e)
        return False


def _vivo(pid):
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x00100000 | 0x1000, False, int(pid))      # SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    try:
        return k.WaitForSingleObject(h, 0) == 0x102                 # WAIT_TIMEOUT = sigue corriendo
    finally:
        k.CloseHandle(h)


def _abrir_claudia():
    if os.path.exists(ACCESO_INICIO):
        os.startfile(ACCESO_INICIO)                                 # el mismo acceso con que arranca Windows
        return 'acceso de Inicio'
    _popen_suelto([PYTHONW, os.path.join(BASE, 'claudia.py')], cwd=BASE)
    return 'pythonw claudia.py'


def _ayudante_relanzar(pid, espera_max=120.0, vigilar_s=None):
    t0 = time.time()
    while _vivo(pid):
        if time.time() - t0 > espera_max:
            anotar('Claudia (proceso %d) no se cerró en %.0f s: no lo abro de nuevo' % (pid, espera_max))
            return 1
        time.sleep(0.5)
    time.sleep(2.0)                                                 # que Windows suelte micrófono, mutex y puertos
    lanzado = time.time()
    como = _abrir_claudia()
    anotar('Claudia se cerró en %.1f s; lo abrí de nuevo (%s)' % (time.time() - t0, como))
    # 26-11 (reinicio seguro): este mismo ayudante vigila que el Claudia nuevo diga "En línea"; si no, deja aviso
    vigilar_s = VIGILAR_S if vigilar_s is None else vigilar_s
    if esperar_en_linea(LOG_CLAUDIA, lanzado, vigilar_s):
        anotar('Claudia volvió: "En línea" en claudia.log')
        return 0
    avisar_reinicio_fallido(vigilar_s)
    return 2


# ----------------------------------------------------------------- reinicio seguro (26-11)
# Antes de relanzar, revisar_antes_de_reiniciar() compila (sin escribir .pyc) TODOS los .py de la raíz en un proceso
# aparte oculto (~1-2 s) y revisa los import de arriba de claudia.py (y de los módulos propios que importa sin
# try, en cadena): que el módulo exista y que los nombres de "from X import a" existan en X. Si algo falla, Claudia
# NO se reinicia. Después de relanzar, _ayudante_relanzar espera "Claudia: En línea" en claudia.log (VIGILAR_S); si no
# llega: informes\reinicio_fallido.txt + línea en claudia-errores.log + notificación de Windows (sin ventanas).
# Detalle: docs\HISTORIAL_TECNICO.md "Reinicio seguro (26-11)". Prueba: pruebas\prueba_reinicio_seguro.py.
PYTHON = os.path.join(BASE, 'venv', 'Scripts', 'python.exe')
LOG_CLAUDIA = os.path.join(BASE, 'claudia.log')
ERRORES_CLAUDIA = os.path.join(BASE, 'claudia-errores.log')
AVISO_FALLIDO = os.path.join(BASE, 'informes', 'reinicio_fallido.txt')
VIGILAR_S = 90.0
REVISAR_TOPE_S = 60.0
_EN_LINEA = re.compile(r'^(\d\d):(\d\d):(\d\d) Claudia: En l[ií]nea')


def _ligados_arriba(arbol):
    """Nombres que un módulo define a nivel de módulo (sin mirar dentro de funciones/clases, salvo 'global')."""
    import ast
    nombres = set()

    def objetivos(t):
        if isinstance(t, ast.Name):
            nombres.add(t.id)
        elif isinstance(t, (ast.Tuple, ast.List)):
            for e in t.elts:
                objetivos(e)
        elif isinstance(t, ast.Starred):
            objetivos(t.value)

    pila = list(arbol.body)
    while pila:
        n = pila.pop()
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            nombres.add(n.name)
            continue
        if isinstance(n, ast.Assign):
            for t in n.targets:
                objetivos(t)
        elif isinstance(n, (ast.AnnAssign, ast.AugAssign, ast.For, ast.AsyncFor)):
            objetivos(n.target)
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            for a in n.names:
                nombres.add(a.asname or a.name.split('.')[0])
        elif isinstance(n, ast.withitem) and n.optional_vars is not None:
            objetivos(n.optional_vars)
        elif isinstance(n, ast.NamedExpr):
            objetivos(n.target)
        elif isinstance(n, ast.ExceptHandler) and n.name:
            nombres.add(n.name)
        pila.extend(ast.iter_child_nodes(n))
    for n in ast.walk(arbol):                       # "global X" dentro de una función también crea X en el módulo
        if isinstance(n, ast.Global):
            nombres.update(n.names)
    return nombres


def _imports_sin_try(arbol):
    """[(línea, módulo, [nombres] | None)] de los import que corren al cargar el módulo y NO están dentro de un try."""
    import ast
    salida = []

    def recorrer(cuerpo):
        for n in cuerpo:
            if isinstance(n, ast.Import):
                for a in n.names:
                    salida.append((n.lineno, a.name, None))
            elif isinstance(n, ast.ImportFrom):
                if n.level == 0 and n.module:
                    salida.append((n.lineno, n.module, [a.name for a in n.names]))
            elif isinstance(n, ast.If):
                recorrer(n.body)
                recorrer(n.orelse)
            elif isinstance(n, (ast.With, ast.For, ast.While)):
                recorrer(n.body)
            # try, funciones y clases: no (un import con try ya tiene su plan B; el resto corre más tarde)
    recorrer(arbol.body)
    return salida


def revisar_codigo(base=BASE, inicio='claudia.py'):
    """Corre DENTRO del proceso revisor. [{archivo, linea, error}] (vacía = todo bien). No escribe .pyc."""
    import ast
    import importlib.util
    import tokenize
    errores, arboles = [], {}
    for nombre in sorted(os.listdir(base)):
        if not nombre.endswith('.py'):
            continue
        ruta = os.path.join(base, nombre)
        try:
            with tokenize.open(ruta) as f:
                fuente = f.read()
            arbol = ast.parse(fuente, ruta)                       # una sola lectura: el árbol sirve para compilar
            compile(arbol, ruta, 'exec', dont_inherit=True)       # (errores que solo salen al compilar, p. ej.
            arboles[nombre[:-3]] = (arbol, 'globals()' in fuente)  # "return" fuera de una función)
        except SyntaxError as e:
            errores.append({'archivo': nombre, 'linea': e.lineno or 0, 'error': 'SyntaxError: %s' % e.msg})
        except Exception as e:
            errores.append({'archivo': nombre, 'linea': 0, 'error': '%s: %s' % (type(e).__name__, str(e)[:150])})
    # import de arriba: claudia.py y, en cadena, los módulos propios que importa sin try
    revisados, pendientes = set(), [inicio[:-3]]
    while pendientes:
        mod = pendientes.pop()
        if mod in revisados or mod not in arboles:
            continue
        revisados.add(mod)
        for linea, nombre, de in _imports_sin_try(arboles[mod][0]):
            raiz = nombre.split('.')[0]
            if raiz in arboles:                                     # módulo propio
                pendientes.append(raiz)
                if de and '.' not in nombre and '*' not in de:
                    arbol, dinamico = arboles[raiz]
                    ligados = _ligados_arriba(arbol)
                    if dinamico or '__getattr__' in ligados:
                        continue
                    for falta in [d for d in de if d not in ligados]:
                        if not os.path.isfile(os.path.join(base, raiz, falta + '.py')):
                            errores.append({'archivo': mod + '.py', 'linea': linea,
                                            'error': 'ImportError: %s no tiene "%s"' % (raiz + '.py', falta)})
            elif os.path.isdir(os.path.join(base, raiz)):            # carpeta propia (paquete o espacio de nombres)
                continue
            else:
                try:
                    hallado = importlib.util.find_spec(raiz) is not None
                except Exception:
                    hallado = True                                   # ante la duda, no frenar el reinicio
                if not hallado:
                    errores.append({'archivo': mod + '.py', 'linea': linea,
                                    'error': 'ModuleNotFoundError: no existe el módulo "%s"' % raiz})
    return errores


def revisar_antes_de_reiniciar(correr=None, tope_s=REVISAR_TOPE_S):
    """En Claudia, antes de relanzar: lanza `python.exe -B sin_consola.py --revisar` oculto y devuelve la lista de
 errores (vacía = se puede reiniciar). Si el revisor no termina a tiempo o no hay python.exe, no frena (lista
 vacía + nota en tmp\\sin_consola.log). `correr` (pruebas): recibe args y devuelve (código, salida)."""
    args = [PYTHON if os.path.exists(PYTHON) else sys.executable, '-B', os.path.abspath(__file__), '--revisar']
    t0 = time.time()
    try:
        if correr is not None:
            codigo, salida = correr(args)
        else:
            import sin_ventana
            r = subprocess.run(args, cwd=BASE, capture_output=True, timeout=tope_s, **sin_ventana.kw())
            codigo, salida = r.returncode, (r.stdout or b'').decode('utf-8', 'replace')
    except subprocess.TimeoutExpired:
        anotar('Reinicio seguro: el revisor no terminó en %.0f s; reinicio igual' % tope_s)
        return []
    except Exception as e:
        anotar('Reinicio seguro: no pude correr el revisor (%s); reinicio igual' % str(e)[:120])
        return []
    try:
        errores = json.loads(salida.strip().splitlines()[-1])
    except Exception:
        # sin respuesta legible: lo más probable es que el propio revisor (sin_consola.py o lo que importa) esté roto
        errores = [{'archivo': 'sin_consola.py', 'linea': 0,
                    'error': 'el revisor no pudo correr (código %s): %s' % (codigo, (salida or '').strip()[-200:])}]
    anotar('Reinicio seguro: revisión en %.1f s, %d error(es)' % (time.time() - t0, len(errores)))
    return errores


def anotar_errores_codigo(errores, ruta=None):
    """Deja los errores de la revisión en claudia-errores.log (o `ruta`)."""
    try:
        with open(ruta or ERRORES_CLAUDIA, 'a', encoding='utf-8') as f:
            f.write('%s Reinicio cancelado (reinicio seguro): el código tiene errores\n' % time.strftime('%Y-%m-%d %H:%M:%S'))
            for e in errores:
                f.write('    %s, línea %s: %s\n' % (e.get('archivo'), e.get('linea'), e.get('error')))
    except Exception:
        pass


def frase_error_codigo(errores):
    archivos = []
    for e in errores:
        a = (e.get('archivo') or '').replace('.py', '')
        if a and a not in archivos:
            archivos.append(a)
    que = archivos[0] if len(archivos) == 1 else (', '.join(archivos[:2]) + (' y otros' if len(archivos) > 2 else ''))
    return 'No me reinicio: hay un error en %s, revísalo con Claude Code.' % (que or 'mi código')


def esperar_en_linea(ruta_log, desde, tope_s, cada=2.0, reloj=time.time, dormir=time.sleep):
    """True si aparece "HH:MM:SS Claudia: En línea" con hora >= `desde` (epoch) dentro de `tope_s`. Lee solo el final
 de claudia.log (aguanta que rote a .1 y el cambio de día)."""
    lt = time.localtime(desde)
    s0 = lt.tm_hour * 3600 + lt.tm_min * 60 + lt.tm_sec
    fin = reloj() + tope_s
    while True:
        try:
            with open(ruta_log, 'rb') as f:
                f.seek(0, 2)
                f.seek(max(0, f.tell() - 65536))
                cola = f.read().decode('utf-8', 'replace')
            for linea in cola.splitlines():
                m = _EN_LINEA.match(linea)
                if m:
                    s = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
                    if 0 <= (s - s0) % 86400 <= tope_s + 120:
                        return True
        except OSError:
            pass
        if reloj() >= fin:
            return False
        dormir(cada)


def _notificar_windows(titulo, texto):
    """Notificación de Windows (la burbujita del rincón), con PowerShell oculto. Sin ventanas."""
    import base64
    import sin_ventana
    limpiar = lambda s: s.replace("'", "''")
    ps = ("[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]"
          " | Out-Null\n"
          "$x = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent("
          "[Windows.UI.Notifications.ToastTemplateType]::ToastText02)\n"
          "$t = $x.GetElementsByTagName('text')\n"
          "$t.Item(0).AppendChild($x.CreateTextNode('%s')) | Out-Null\n"
          "$t.Item(1).AppendChild($x.CreateTextNode('%s')) | Out-Null\n"
          "$n = [Windows.UI.Notifications.ToastNotification]::new($x)\n"
          "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("
          "'{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe').Show($n)\n"
          % (limpiar(titulo), limpiar(texto)))
    cod = base64.b64encode(ps.encode('utf-16-le')).decode('ascii')
    subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-WindowStyle', 'Hidden',
                    '-EncodedCommand', cod], capture_output=True, timeout=30, **sin_ventana.kw())


def avisar_reinicio_fallido(vigilar_s, aviso=None, errores_log=None, notificar=None):
    """Claudia no dijo "En línea": deja informes\\reinicio_fallido.txt, una línea en claudia-errores.log y una
 notificación de Windows. Los parámetros son para las pruebas."""
    hora = time.strftime('%Y-%m-%d %H:%M:%S')
    texto = ('%s  Claude no volvió después de reiniciarse.\n\n'
             'Pedí "Claude, reiníciate" y la abrí de nuevo, pero en %d segundos no apareció "Claudia: En línea" en '
             'claudia.log.\nQué hacer: abre Claude Code en la carpeta del proyecto y pídele que revise claudia-errores.log '
             '(al final) y claudia.log. Para volver a intentar: el acceso "Claudia" del escritorio.\n'
             % (hora, int(vigilar_s)))
    try:
        ruta = aviso or AVISO_FALLIDO
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        with open(ruta, 'w', encoding='utf-8') as f:
            f.write(texto)
    except Exception:
        pass
    try:
        with open(errores_log or ERRORES_CLAUDIA, 'a', encoding='utf-8') as f:
            f.write('%s Reinicio fallido (reinicio seguro): el Claudia nuevo no dijo "En línea" en %d s\n'
                    % (hora, int(vigilar_s)))
    except Exception:
        pass
    anotar('Reinicio fallido: no vi "En línea" en %d s; dejé informes\\reinicio_fallido.txt' % int(vigilar_s))
    try:
        (notificar or _notificar_windows)('Claude no volvió', 'No pudo reiniciarse. Revisa informes\\reinicio_fallido.txt '
                                          'o pídeselo a Claude Code.')
    except Exception as e:
        anotar('Reinicio fallido: no pude mostrar la notificación (%s)' % str(e)[:100])


# ----------------------------------------------------------------- grabar mi voz
def inscribir_voz(audio, guardar=True):
    """audio float32 16 kHz (lo grabado por el micrófono de Claudia) -> resumen de voz_usuario.inscribir()."""
    import voz_usuario
    return voz_usuario.verificador().inscribir([audio], guardar=guardar)


def resumen_voz(info):
    seg = info.get('segundos_voz', 0)
    p = info.get('parecido_propio_min', 0)
    calidad = 'muy clara' if p >= 0.6 else 'bien' if p >= 0.45 else 'algo dispareja (había ruido o música)'
    return 'Listo, guardé tu voz: %.0f segundos de voz, quedó %s.' % (seg, calidad)


# ----------------------------------------------------------------- extensión de Brave
ARCHIVOS_EXT = ('manifest.json', 'background.js')


def huella_extension():
    h = hashlib.sha1()
    for nombre in ARCHIVOS_EXT:
        try:
            with open(os.path.join(BASE, 'brave_claude', nombre), 'rb') as f:
                h.update(f.read())
        except OSError:
            h.update(b'-')
    return h.hexdigest()


def _huella_guardada():
    try:
        with open(HUELLA_EXT, encoding='utf-8') as f:
            return json.load(f).get('huella')
    except Exception:
        return None


def _guardar_huella(h):
    try:
        os.makedirs(os.path.dirname(HUELLA_EXT), exist_ok=True)
        with open(HUELLA_EXT, 'w', encoding='utf-8') as f:
            json.dump({'huella': h, 'fecha': time.strftime('%Y-%m-%d %H:%M')}, f)
    except Exception:
        pass


def recargar_extension(brave_ext, solo_si_cambio=False):
    """'ok' | 'sin_cambios' | 'no_conectada' | 'vieja' (la extensión/host que corre aún no sabe recargarse) | 'error'."""
    h = huella_extension()
    if solo_si_cambio and h == _huella_guardada():
        return 'sin_cambios'
    if brave_ext is None or not brave_ext.disponible(cache=0):
        return 'no_conectada'
    r = brave_ext.pedir('recargar_extension', espera=4.0)
    if r.get('ok'):
        _guardar_huella(h)
        anotar('Extensión de Brave recargada (%s)' % ('cambiaron sus archivos' if solo_si_cambio else 'pedido'))
        return 'ok'
    anotar('Recargar extensión de Brave: %s' % r.get('error'))
    return 'vieja' if r.get('error') == 'accion_desconocida' else 'error'


FRASE_EXT = {
    'ok': 'Listo, recargué la extensión de Brave.',
    'sin_cambios': 'La extensión de Brave ya está al día.',
    'no_conectada': 'La extensión de Brave no responde: revisa que Brave esté abierto.',
    'vieja': 'Esta vez hay que recargarla a mano, una sola vez: cierra Brave del todo y ábrelo de nuevo. '
             'Después ya la recargo yo.',
    'error': 'No pude recargar la extensión de Brave.',
}


def vigilar_extension(brave_ext, log=None, espera=45.0):
    """Al arrancar Claudia: si cambiaron los archivos de la extensión, la recarga sola (una vez)."""
    time.sleep(espera)
    try:
        r = recargar_extension(brave_ext, solo_si_cambio=True)
        if log and r != 'sin_cambios':
            log('Extensión de Brave al arrancar: %s' % r, 'g' if r == 'ok' else 'a')
    except Exception as e:
        if log:
            log('Extensión de Brave al arrancar: %s' % str(e)[:100], 'a')


# ----------------------------------------------------------------- calendario
TOKEN_LECTURA = os.path.join(BASE, 'token_google.json')
TOKEN_ESCRITURA = os.path.join(BASE, 'token_google_escritura.json')      # 29-10: agendar (agendar.py)


def conectar_calendario(lanzar=None, escritura=False):
    """'lanzado' | 'sin_credenciales'. Abre calendario.py --autorizar sin ventana: Google se abre en el navegador.
 escritura=True (29-10): pide el permiso para agendar (calendar.events) y lo guarda en otro token."""
    import secretos                                       # 25-11: credenciales cifradas con DPAPI (o en claro)
    if not secretos.existe(os.path.join(BASE, 'credenciales_google.json')):
        return 'sin_credenciales'
    # python.exe con consola ESCONDIDA (no pythonw: el servidor local de Google escribe en la salida estándar)
    args = [os.path.join(BASE, 'venv', 'Scripts', 'python.exe'), '-B', os.path.join(BASE, 'calendario.py'), '--autorizar']
    if escritura:
        args.append('--escritura')
    (lanzar or (lambda a: subprocess.Popen(a, cwd=BASE, creationflags=CREATE_NO_WINDOW,
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)))(args)
    anotar('Conectar calendario%s: abrí Google para autorizar' % (' para agendar' if escritura else ''))
    return 'lanzado'


def token_calendario_t(escritura=False):
    import secretos
    try:
        return secretos.mtime(TOKEN_ESCRITURA if escritura else TOKEN_LECTURA)
    except OSError:
        return 0.0


def hay_token_escritura():
    import secretos
    return secretos.existe(TOKEN_ESCRITURA)


# ----------------------------------------------------------------- mensaje para los TDR (04-11, encargos_fuentes.py)
def conectar_mensaje(lanzar=None):
    """'lanzado' | 'sin_credenciales'. Abre encargos_fuentes.py --autorizar-mensajes sin ventana (Mensajes SOLO lectura,
 token aparte token_google_mensajes.json). La cuenta y el "Permitir" los pone el usuario."""
    import secretos
    if not secretos.existe(os.path.join(BASE, 'credenciales_google.json')):
        return 'sin_credenciales'
    args = [os.path.join(BASE, 'venv', 'Scripts', 'python.exe'), '-B', os.path.join(BASE, 'encargos_fuentes.py'),
            '--autorizar-mensajes']
    (lanzar or (lambda a: subprocess.Popen(a, cwd=BASE, creationflags=CREATE_NO_WINDOW,
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)))(args)
    anotar('Conectar mensaje para los TDR: abrí Google para autorizar')
    return 'lanzado'


# ----------------------------------------------------------------- administrador (solo lanzar; Windows pregunta)
def admin(nombre, ejecutar=None):
    """'lanzado' | 'cancelado' (el usuario dijo No en Windows) | 'desconocido' | 'error'. Bloquea mientras Windows
 muestra su pregunta: llamarlo en un hilo. `ejecutar` (pruebas): recibe (programa, parámetros)."""
    if nombre not in ADMIN:
        return 'desconocido'
    script, extra, _ = ADMIN[nombre]
    ruta = os.path.join(BASE, 'herramientas', script)
    if not os.path.exists(ruta):
        return 'error'
    params = '-NoProfile -NoExit -ExecutionPolicy Bypass -File "%s"%s' % (ruta, (' ' + extra) if extra else '')
    if ejecutar is not None:
        return ejecutar('powershell.exe', params)
    r = ctypes.windll.shell32.ShellExecuteW(None, 'runas', 'powershell.exe', params, os.path.join(BASE, 'herramientas'), 1)
    anotar('Administrador: %s -> %s' % (nombre, r))
    if r > 32:
        return 'lanzado'
    return 'cancelado' if r in (5, 1223) else 'error'      # 5 = acceso denegado (dijo "No")


def abrir_manual():
    os.startfile(LEEME)


if __name__ == '__main__':
    if len(sys.argv) >= 3 and sys.argv[1] == '--relanzar':
        sys.exit(_ayudante_relanzar(int(sys.argv[2])))
    if len(sys.argv) >= 2 and sys.argv[1] == '--revisar':            # 26-11: lo lanza revisar_antes_de_reiniciar
        sys.dont_write_bytecode = True
        print(json.dumps(revisar_codigo(), ensure_ascii=True))
        sys.exit(0)
    print(__doc__)
