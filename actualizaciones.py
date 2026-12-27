"""Aviso de actualizaciones pendientes (11-11-2026). SOLO LEE: nunca instala, descarga ni cambia configuración.

 revisar(cfg, seguir) -> dict con lo que encontró (cada parte por separado; si una falla, queda en silencio):
 windows COM Microsoft.Update.Session -> Search("IsInstalled=0 and IsHidden=0") en PowerShell (solo buscar)
 + Microsoft.Update.SystemInfo.RebootRequired y llaves de registro de "reinicio pendiente"
 nvidia versión instalada (nvidia-smi) vs última Game Ready para la RTX 3070 (API pública de NVIDIA)
 programas `winget upgrade` (solo listar) si "actualizaciones_winget" (true)
 respuesta(res) lo que Claude dice si le preguntas ("¿hay actualizaciones?", "¿está al día mi PC?")
 Avisador el aviso automático: 1 vez al día como máximo y nunca lo mismo antes de 7 días
 entender(t) frase -> 'revisar' | 'instalar' | 'apagar' | 'encender' | None

Todo corre en procesos con prioridad BAJA (IDLE) y sin ventana, con tiempo límite. Temporales en tmp\\ de Claudia.
"""
import datetime as dt
import json
import os
import re
import shutil
import ssl
import subprocess
import time
import unicodedata
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
ESTADO = os.path.join(BASE, 'memoria', 'actualizaciones.json')
SIN_VENTANA = 0x08000000
PRIORIDAD_BAJA = 0x00000040                # IDLE_PRIORITY_CLASS
DIA_S = 86400

FRASE_ENCENDIDA = 'Listo, te aviso cuando haya actualizaciones importantes. Una vez, sin insistir.'
FRASE_APAGADA = 'Listo, ya no te aviso de las actualizaciones. Si quieres saber, pregúntame si hay actualizaciones.'
FRASE_INSTALAR = ('Eso no lo hago yo: no instalo nada por mi cuenta. Si quieres, te digo qué hay pendiente, '
                  'y lo instalas tú desde Windows Update o la app de NVIDIA.')

# Script de PowerShell: SOLO busca (Search). No descarga ni instala nada.
_PS_WINDOWS = r"""
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$ErrorActionPreference = 'Stop'
$s = New-Object -ComObject Microsoft.Update.Session
$s.ClientApplicationID = 'Claude Claudia (solo lectura)'
$r = $s.CreateUpdateSearcher().Search('IsInstalled=0 and IsHidden=0')
$l = @()
foreach ($u in $r.Updates) {
  $l += [pscustomobject]@{ t = [string]$u.Title; s = [string]$u.MsrcSeverity;
    c = @($u.Categories | ForEach-Object { [string]$_.Name }); kb = @($u.KBArticleIDs | ForEach-Object { [string]$_ }) }
}
$rb = $false
try { $rb = [bool](New-Object -ComObject Microsoft.Update.SystemInfo).RebootRequired } catch { }
[pscustomobject]@{ ok = $true; u = $l; reinicio = $rb } | ConvertTo-Json -Depth 4 -Compress
"""

_CAT_IMPORTANTE = re.compile(r'security updates|critical updates|actualizaciones de seguridad|actualizaciones cr[ií]ticas',
                             re.I)
_CAT_IGNORAR = re.compile(r'definition updates|actualizaciones de definiciones', re.I)   # Defender: se instalan solas
_TIT_IGNORAR = re.compile(r'eliminaci[oó]n de software malintencionado|malicious software removal|'
                          r'inteligencia de seguridad|security intelligence', re.I)
_TIT_IMPORTANTE = re.compile(r'actualizaci[oó]n de seguridad|security update|actualizaci[oó]n acumulativa|'
                             r'cumulative update', re.I)
_TIT_SEGURIDAD = re.compile(r'seguridad|security', re.I)


def _cfg(cfg, k, d):
    try:
        v = cfg.get(k, d) if cfg else d
        return d if v is None else v
    except Exception:
        return d


def _env():
    env = dict(os.environ)
    tmp = os.path.join(BASE, 'tmp')
    try:
        os.makedirs(tmp, exist_ok=True)
        env['TMP'] = env['TEMP'] = tmp     # nada de temporales en C:
    except Exception:
        pass
    return env


def _correr(args, timeout):
    """Corre un programa con prioridad baja y sin ventana. -> (código, bytes de salida) o lanza error/TimeoutExpired."""
    r = subprocess.run(args, capture_output=True, timeout=timeout, creationflags=SIN_VENTANA | PRIORIDAD_BAJA,
                       env=_env(), cwd=os.path.join(BASE, 'tmp') if os.path.isdir(os.path.join(BASE, 'tmp')) else BASE)
    return r.returncode, r.stdout or b''


def _texto(b):
    for cod in ('utf-8', 'cp1252', 'cp850'):
        try:
            return b.decode(cod)
        except Exception:
            continue
    return b.decode('utf-8', 'replace')


# ----------------------------------------------------------------- Windows Update
def clasificar(lista, reinicio=False):
    """lista = [{'t': título, 's': severidad, 'c': [categorías], 'kb': [...]}] -> resumen."""
    importantes, opcionales, drivers = [], [], 0
    for u in lista or []:
        t = str(u.get('t') or '').strip()
        cats = ' | '.join(str(c) for c in (u.get('c') or []))
        sev = str(u.get('s') or '')
        if not t or _CAT_IGNORAR.search(cats) or _TIT_IGNORAR.search(t):
            continue
        kb = [str(k) for k in (u.get('kb') or []) if str(k).strip()]
        item = {'titulo': t, 'kb': kb[0] if kb else '', 'seguridad': bool(
            re.search(r'security', cats, re.I) or _TIT_SEGURIDAD.search(t) or sev in ('Critical', 'Important'))}
        if _CAT_IMPORTANTE.search(cats) or sev in ('Critical', 'Important') or _TIT_IMPORTANTE.search(t):
            importantes.append(item)
        else:
            if re.search(r'\bdrivers?\b|controlador', cats, re.I):
                drivers += 1
            opcionales.append(item)
    return {'ok': True, 'importantes': importantes, 'opcionales': len(opcionales), 'drivers': drivers,
            'reinicio': bool(reinicio)}


def _reinicio_registro():
    """Llaves de registro que Windows deja cuando espera un reinicio (solo lectura)."""
    try:
        import winreg
    except Exception:
        return False
    for ruta in (r'SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired',
                 r'SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending'):
        try:
            winreg.CloseKey(winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, ruta))
            return True
        except Exception:
            continue
    return False


def revisar_windows(timeout=300):
    """Consulta de solo lectura. -> dict de clasificar() o {'ok': False, 'error': ...}."""
    ps = shutil.which('powershell') or r'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe'
    try:
        cod, out = _correr([ps, '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', _PS_WINDOWS],
                           timeout)
        txt = _texto(out).strip()
        i = txt.find('{')
        datos = json.loads(txt[i:]) if i >= 0 else None
        if not datos or not datos.get('ok'):
            return {'ok': False, 'error': 'sin respuesta (código %s)' % cod}
        lista = datos.get('u') or []
        if isinstance(lista, dict):
            lista = [lista]
        return clasificar(lista, bool(datos.get('reinicio')) or _reinicio_registro())
    except subprocess.TimeoutExpired:
        return {'ok': False, 'error': 'tardó demasiado', 'reinicio': _reinicio_registro()}
    except Exception as e:
        return {'ok': False, 'error': str(e)[:120], 'reinicio': _reinicio_registro()}


# ----------------------------------------------------------------- NVIDIA
def version_tupla(v):
    try:
        return tuple(int(x) for x in re.findall(r'\d+', str(v)))
    except Exception:
        return ()


def nvidia_instalada(timeout=20):
    smi = shutil.which('nvidia-smi') or r'C:\Windows\System32\nvidia-smi.exe'
    try:
        cod, out = _correr([smi, '--query-gpu=driver_version,name', '--format=csv,noheader'], timeout)
        linea = _texto(out).strip().splitlines()[0]
        ver, nombre = [x.strip() for x in linea.split(',', 1)]
        return (ver, nombre) if version_tupla(ver) else (None, None)
    except Exception:
        return None, None


def nvidia_ultima(cfg=None, timeout=15):
    """Última Game Ready WHQL publicada para la tarjeta (API pública de NVIDIA; solo lee). -> (versión, fecha) o (None, None)."""
    psid = int(_cfg(cfg, 'actualizaciones_nvidia_psid', 120))      # GeForce RTX 30 Series
    pfid = int(_cfg(cfg, 'actualizaciones_nvidia_pfid', 933))      # RTX 3070
    osid = int(_cfg(cfg, 'actualizaciones_nvidia_osid', 135))      # Windows 11 64 bits
    url = ('https://gfwsl.geforce.com/services_toolkit/services/com/nvidia/services/AjaxDriverService.php?'
           'func=DriverManualLookup&psid=%d&pfid=%d&osID=%d&languageCode=1033&isWHQL=1&dch=1&upCRD=0&sort1=0'
           '&numberOfResults=1' % (psid, pfid, osid))
    try:
        try:
            import certifi
            ctx = ssl.create_default_context(cafile=certifi.where())
        except Exception:
            ctx = ssl.create_default_context()
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
            datos = json.loads(r.read(200000).decode('utf-8', 'replace'))
        info = (datos.get('IDS') or [{}])[0].get('downloadInfo') or {}
        ver = str(info.get('Version') or '').strip()
        if not version_tupla(ver):
            return None, None
        return ver, str(info.get('ReleaseDateTime') or '').strip()
    except Exception:
        return None, None


def revisar_nvidia(cfg=None):
    inst, nombre = nvidia_instalada()
    if not inst:
        return {'ok': False}
    ult, fecha = nvidia_ultima(cfg)
    nueva = bool(ult and version_tupla(ult) > version_tupla(inst))
    return {'ok': True, 'instalada': inst, 'tarjeta': nombre or '', 'ultima': ult, 'fecha': fecha or '',
            'nueva': nueva, 'consultada': bool(ult)}


# ----------------------------------------------------------------- winget (solo listar)
def leer_winget(txt):
    """Tabla de `winget upgrade` -> [{'nombre', 'id', 'version', 'nueva'}]. Acepta encabezados en inglés o español."""
    lineas = [l.split('\r')[-1].rstrip() for l in str(txt).splitlines()]
    res = []
    for i, l in enumerate(lineas[:-1]):
        if re.search(r'\bId\b', l) and re.fullmatch(r'-{20,}', lineas[i + 1].strip() or 'x'):
            cols = [m.start() for m in re.finditer(r'\S+', l)]
            if len(cols) < 4:
                return []
            for fila in lineas[i + 2:]:
                if not fila.strip() or len(fila) < cols[3]:
                    break
                partes = [fila[cols[k]:cols[k + 1] if k + 1 < len(cols) else None].strip() for k in range(len(cols))]
                if not partes[1] or not partes[3]:
                    continue
                res.append({'nombre': partes[0], 'id': partes[1], 'version': partes[2], 'nueva': partes[3]})
            break
    return res


def revisar_programas(timeout=120):
    wg = shutil.which('winget')
    if not wg:
        return {'ok': False, 'error': 'sin winget'}
    try:
        cod, out = _correr([wg, 'upgrade', '--accept-source-agreements', '--disable-interactivity'], timeout)
        return {'ok': True, 'lista': leer_winget(_texto(out))}
    except subprocess.TimeoutExpired:
        return {'ok': False, 'error': 'tardó demasiado'}
    except Exception as e:
        return {'ok': False, 'error': str(e)[:120]}


# ----------------------------------------------------------------- revisión completa
def revisar(cfg=None, seguir=None, partes=None):
    """Revisa todo (cada parte por separado). `seguir()` False = se detiene entre partes (p. ej. empezó un juego).
 `partes` (pruebas) = {'windows': f, 'nvidia': f, 'programas': f} para no tocar el PC."""
    partes = partes or {}
    seguir = seguir or (lambda: True)
    res = {'t': time.time(), 'completa': False}
    pasos = [('windows', partes.get('windows') or (lambda: revisar_windows(int(_cfg(cfg, 'actualizaciones_timeout_s', 300))))),
             ('nvidia', partes.get('nvidia') or (lambda: revisar_nvidia(cfg)))]
    if _cfg(cfg, 'actualizaciones_winget', True):
        pasos.append(('programas', partes.get('programas') or revisar_programas))
    for nombre, f in pasos:
        if not seguir():
            return res
        try:
            res[nombre] = f()
        except Exception as e:
            res[nombre] = {'ok': False, 'error': str(e)[:120]}
    res['completa'] = True
    return res


# ----------------------------------------------------------------- frases
def _plural(n, uno, varios):
    return '%d %s' % (n, uno if n == 1 else varios)


def _lista_y(xs):
    xs = [x for x in xs if x]
    return xs[0] if len(xs) == 1 else ', '.join(xs[:-1]) + ' y ' + xs[-1] if xs else ''


def _nombre_prog(p):
    n = re.sub(r'\s*\(.*?\)|\s+[\d.]+(\s|$).*', '', str(p.get('nombre') or p.get('id') or '')).strip()
    return n or str(p.get('id') or '')


def frase_windows(w, solo_importante=False):
    if not w or not w.get('ok'):
        return ''
    imp = w.get('importantes') or []
    trozos = []
    if imp:
        seg = sum(1 for u in imp if u.get('seguridad'))
        t = 'Windows tiene %s pendiente%s' % (_plural(len(imp), 'actualización importante', 'actualizaciones importantes'),
                                             '' if len(imp) == 1 else 's')
        if seg:
            t += ' (%s)' % ('de seguridad' if seg == len(imp) == 1 else
                            'todas de seguridad' if seg == len(imp) else _plural(seg, 'de seguridad', 'de seguridad'))
        trozos.append(t + '.')
    if not solo_importante and w.get('opcionales'):
        n, d = w['opcionales'], w.get('drivers', 0)
        trozos.append('Hay %s opcional%s%s, no urgente%s.' % (
            'otra' if n == 1 else 'otras %d' % n, '' if n == 1 else 'es',
            (' (%s de drivers)' % (d if d < n else 'todas')) if d else '', '' if n == 1 else 's'))
    return ' '.join(trozos)


def frase_reinicio(res):
    w = res.get('windows') or {}
    return 'Windows está esperando un reinicio para terminar de instalar.' if w.get('reinicio') else ''


def frase_nvidia(nv, limpia=True, al_dia=True):
    if not nv or not nv.get('ok'):
        return ''
    if nv.get('nueva'):
        t = 'Salió el driver %s de NVIDIA para tu tarjeta; tienes el %s.' % (nv['ultima'], nv['instalada'])
        if limpia:
            t += ' Si lo instalas, elige instalación limpia, por el cuelgue del 29 de octubre.'
        return t
    if not al_dia:
        return ''
    if nv.get('consultada'):
        return 'El driver de NVIDIA está al día (%s).' % nv['instalada']
    return 'Tienes el driver %s de NVIDIA; no pude ver si hay uno más nuevo.' % nv['instalada']


def frase_programas(pr, maximo=3):
    if not pr or not pr.get('ok') or not pr.get('lista'):
        return ''
    lista = pr['lista']
    nombres = []
    for p in lista:
        n = _nombre_prog(p)
        if n and n not in nombres and not re.search(r'redistributable|runtime|launcher|app installer', n, re.I):
            nombres.append(n)
    ej = _lista_y(nombres[:maximo])
    return '%s con versión nueva%s.' % (
        'Hay 1 programa' if len(lista) == 1 else 'Hay %d programas' % len(lista), (', por ejemplo ' + ej) if ej else '')


def respuesta(res, cfg=None):
    """Lo que dice por voz al preguntarle (todo lo que sabe, corto)."""
    if not res:
        return 'No pude revisar las actualizaciones ahora.'
    w, nv, pr = res.get('windows') or {}, res.get('nvidia') or {}, res.get('programas') or {}
    limpia = bool(_cfg(cfg, 'actualizaciones_nvidia_limpia', True))
    trozos = []
    if w.get('ok') and not w.get('importantes'):
        trozos.append('Windows está al día en lo importante.' + (
            ' ' + frase_windows(dict(w, importantes=[])) if w.get('opcionales') else ''))
    elif w.get('ok'):
        trozos.append(frase_windows(w))
    else:
        trozos.append('No pude revisar Windows Update ahora.')
    trozos += [frase_reinicio(res), frase_nvidia(nv, limpia), frase_programas(pr)]
    t = ' '.join(x for x in trozos if x)
    hay = (w.get('importantes') or w.get('reinicio') or nv.get('nueva'))
    return t + (' No instalé nada.' if hay else '')


def huellas(res, cfg=None):
    """Lo avisable del resultado -> {huella: tipo}. Opcionales de Windows nunca se avisan solas."""
    h = {}
    w, nv, pr = res.get('windows') or {}, res.get('nvidia') or {}, res.get('programas') or {}
    for u in (w.get('importantes') or []) if w.get('ok') else []:
        h['win:' + (u.get('kb') or u.get('titulo', ''))[:80]] = 'windows'
    if w.get('reinicio'):
        h['reinicio'] = 'reinicio'
    if nv.get('ok') and nv.get('nueva'):
        h['nvidia:' + str(nv.get('ultima'))] = 'nvidia'
    if _cfg(cfg, 'actualizaciones_programas_aviso', False) and pr.get('ok'):
        for p in pr.get('lista') or []:
            h['prog:%s:%s' % (p.get('id'), p.get('nueva'))] = 'programas'
    return h


# ----------------------------------------------------------------- aviso automático
class Avisador:
    """Estado en memoria\\actualizaciones.json: ultima (t de la última revisión completa), resultado, aviso_dia
 (fecha 'AAAA-MM-DD' del último aviso), avisados {huella: t}."""

    def __init__(self, archivo=ESTADO, cfg=None):
        self.archivo = archivo
        self.cfg = cfg or {}
        self.estado = self._leer()

    def _leer(self):
        try:
            with open(self.archivo, encoding='utf-8') as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except Exception:
            return {}

    def guardar(self):
        try:
            os.makedirs(os.path.dirname(self.archivo), exist_ok=True)
            tmp = self.archivo + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(self.estado, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.archivo)
        except Exception:
            pass

    def resultado(self):
        return self.estado.get('resultado')

    def edad_s(self, ahora=None):
        return (ahora or time.time()) - float(self.estado.get('ultima') or 0)

    def toca(self, ahora=None):
        """¿Toca la revisión del día? (1 vez cada `actualizaciones_cada_h` horas, 20 por defecto)."""
        cada = float(_cfg(self.cfg, 'actualizaciones_cada_h', 20)) * 3600
        ult_int = float(self.estado.get('ultimo_intento') or 0)
        ahora = ahora or time.time()
        return self.edad_s(ahora) >= cada and ahora - ult_int >= 3 * 3600   # si falló, reintenta en 3 h

    def anotar_intento(self, ahora=None):
        self.estado['ultimo_intento'] = ahora or time.time()
        self.guardar()

    def guardar_resultado(self, res, ahora=None):
        if res and res.get('completa'):
            self.estado['ultima'] = ahora or res.get('t') or time.time()
            self.estado['resultado'] = res
            self.guardar()

    def aviso(self, res, ahora=None):
        """-> (texto, [huellas]) del aviso automático, o (None, []) si no hay nada nuevo / ya avisó hoy."""
        ahora = ahora or time.time()
        hoy = dt.date.fromtimestamp(ahora).isoformat()
        if not res or self.estado.get('aviso_dia') == hoy:
            return None, []
        dias = float(_cfg(self.cfg, 'actualizaciones_repetir_dias', 7))
        avisados = self.estado.get('avisados') or {}
        nuevas = {h: tipo for h, tipo in huellas(res, self.cfg).items()
                  if ahora - float(avisados.get(h, 0)) >= dias * DIA_S}
        if not nuevas:
            return None, []
        tipos = set(nuevas.values())
        w, nv = res.get('windows') or {}, res.get('nvidia') or {}
        trozos = []
        if 'windows' in tipos:
            trozos.append(frase_windows(w, solo_importante=True))
        if 'reinicio' in tipos:
            trozos.append(frase_reinicio(res))
        if 'nvidia' in tipos:
            trozos.append(frase_nvidia(nv, bool(_cfg(self.cfg, 'actualizaciones_nvidia_limpia', True))))
        if 'programas' in tipos:
            trozos.append(frase_programas(res.get('programas')))
        texto = ' '.join(t for t in trozos if t)
        if not texto:
            return None, []
        return 'Te aviso una vez. ' + texto + ' No instalé nada; cuando quieras, lo haces tú.', \
            list(nuevas)

    def marcar(self, hs, ahora=None):
        ahora = ahora or time.time()
        av = {h: t for h, t in (self.estado.get('avisados') or {}).items() if ahora - float(t) < 60 * DIA_S}
        for h in hs:
            av[h] = ahora
        self.estado['avisados'] = av
        self.estado['aviso_dia'] = dt.date.fromtimestamp(ahora).isoformat()
        self.guardar()


# ----------------------------------------------------------------- entender la frase
def normalizar(t):
    t = unicodedata.normalize('NFD', str(t).lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9ñ ]+', ' ', t)).strip()


_ACT = r'(actualizaciones|actualizacion|updates?)'
_EQ = r'(pc|computador|computadora|compu|equipo|maquina|windows|sistema|notebook)'
_DRV = r'(driver|drivers|controlador|controladores)'
_NO_ES = re.compile(r'\b(ofertas?|precios?|playlists?|lista de reproduccion|pagina|pestana|extension|celular|celu|'
                    r'telefono|encargos?|diario|horas|lol|league|steam|epic|juegos?|noticias|calendario|clima|mensajes?|'
                    r'chat|discord|whatsapp|youtube|videos?|musica|cancion|canciones|aires?|tdr|gantt|proyectos?|'
                    r'app del|la app|tu app|recordatorios?|minecraft|valorant|aion)\b')


def entender(t):
    n = normalizar(t)
    n = re.sub(r'^(?:(?:oye|hey|claude|claudia|claude|claude|claude|y|ya|ahora|porfa|por favor|puedes|podrias|'
               r'me puedes|me podrias)\s+)+', '', n).strip()
    if not n or len(n.split()) > 16 or _NO_ES.search(n):
        return None
    menciona = re.search(r'\b' + _ACT + r'\b', n) or re.search(r'\b' + _DRV + r'\b', n)
    al_dia = re.search(r'\b(al dia|actualizad[oa]s?|desactualizad[oa]s?)\b', n) and re.search(
        r'\b' + _EQ + r'\b|\b' + _DRV + r'\b|\b(nvidia|grafica|tarjeta)\b', n)
    if not menciona and not al_dia:
        if re.fullmatch(r'(actualiza|actualizame|instala|instalame) (el |los |mi |mis |la )?(windows|driver de nvidia|'
                        r'drivers de nvidia|driver de la (grafica|tarjeta)|nvidia)( ahora| ya| por favor)?', n):
            return 'instalar'
        return None
    # encender / apagar el aviso
    if re.search(r'\b(no me avises|deja de avisarme|ya no me avises|no quiero que me avises|desactiva|apaga|quita)\b', n) \
            and re.search(r'\b' + _ACT + r'\b', n):
        return 'apagar'
    if re.search(r'\b(activa|enciende|vuelve a avisarme|prende)\b', n) and re.search(r'\baviso\b|\bavisos\b', n) \
            and re.search(r'\b' + _ACT + r'\b', n):
        return 'encender'
    # instalar = no lo hace (solo explica)
    if re.search(r'\b(instala|instalame|instalar|instales|descarga|descargame|aplica|actualiza|actualizame|actualizar|'
                 r'actualices)\b', n) and (re.search(r'\b' + _ACT + r'\b', n) or re.search(
                     r'\b(windows|' + _DRV[1:-1] + r'|nvidia)\b', n)) \
            and not re.search(r'\b(hay|tengo|quedan|falta|faltan|pendientes?|algo que|si hay|que)\b', n):
        return 'instalar'
    if menciona and re.search(r'\b(hay|tengo|quedan|queda|falta|faltan|pendientes?|revisa|revisame|busca|buscame|'
                              r'chequea|salio|salieron|nuevas?|nuevos?|que|cuales|cual|algo|si hay|alguna|algun|'
                              r'al dia|ultimo|ultima|version)\b', n):
        if re.search(r'\b' + _DRV + r'\b', n) and not re.search(r'\b(nvidia|grafica|tarjeta|video|' + _EQ[1:-1] + r')\b|'
                                                                 r'\b' + _ACT + r'\b', n):
            return None                                  # "driver" a secas (¿de qué?): mejor no
        return 'revisar'
    if al_dia and re.search(r'\b(esta|estan|tengo|tienes|todo|sigue|siguen|es|son|anda)\b', n):
        return 'revisar'
    return None
