"""Servidor MCP local "claude" (25-11, idea 13 de informes\\ideas_github_20261125.md): Claude Code / Claude Desktop le
PREGUNTAN a Claude datos que Claudia ya tiene calculados, SOLO LECTURA y 0 tokens.

Herramientas: proximas_entregas, entregas_proyecto, calendario_semana,
horas_trabajadas, estado_actas, estado_miku.

Reglas (no romper):
- Nada escribe, envía, abre ventanas, mueve archivos, lanza programas ni toca el gestor de tareas. Para asegurarlo, al cargar se
  activa `solo_lectura()`: dentro de este proceso cualquier escritura de archivos, borrado, renombre, creación de
  carpetas o lanzamiento de programas lanza PermissionError (los módulos de Claudia lo atrapan y siguen).
- Nunca lee llaves ni tokens (claves\\, token_google*.json, *_clave.bin, *.key...): esas lecturas también se niegan.
- No llama a Google, Slack ni a Claude: el calendario usa lo que Claudia ya dejó guardado (plan de la semana).
- Los `claude -p` de Claude NUNCA ven este servidor (mcp-vacio.json + --strict-mcp-config) y además el guardia
  prohíbe mcp__miku__* (guardia.py, clasificar_mcp).
- venv propio: mcp_claude\\venv (solo el paquete `mcp`); nada se instala en el venv de Claudia.
Prueba: pruebas\\prueba_mcp_claude.py. Manual: mcp_claude\\LEEME.txt.
"""
import builtins
import datetime as dt
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time

from mcp.server.mcpserver import MCPServer  # mcp 2.x (antes FastMCP)
from mcp.types import ToolAnnotations

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))    # la carpeta del proyecto
sys.dont_write_bytecode = True           # no dejar __pycache__ nuevos en la carpeta de Claudia
if BASE not in sys.path:
    sys.path.insert(0, BASE)

MAX_TEXTO = 160                          # largo máximo de cada texto devuelto


# ------------------------------------------------------------------ candado de solo lectura (todo el proceso)
_SECRETO = re.compile(r'(?i)(?:[\\/]claves[\\/]|token[^\\/]*\.json$|_clave\.bin$|clave[^\\/]*\.bin$|\.key$|\.pem$|'
                      r'credentials?[^\\/]*\.json$|client_secret[^\\/]*\.json$|secret[^\\/]*\.json$|\.env$|'
                      r'\.dpapi$|credenciales[^\\/]*\.json$|[\\/]mikusecretos[\\/]|[\\/]secretos\.py$)')   # 25-11 DPAPI
_ESCRITURA_OS = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC
_ACTIVO = {'si': False}


class SoloLectura(PermissionError):
    pass


def _ruta_txt(f):
    try:
        return os.fspath(f) if not isinstance(f, int) else ''
    except TypeError:
        return ''


def _revisar_ruta(f, modo='r'):
    r = _ruta_txt(f)
    if any(c in str(modo) for c in 'wax+'):
        raise SoloLectura('Servidor MCP de Claude: solo lectura (se negó escribir %s).' % (os.path.basename(r) or r))
    if r and _SECRETO.search(r.replace('/', '\\')):
        raise SoloLectura('Servidor MCP de Claude: no se leen llaves ni tokens.')


def _negar(nombre):
    def f(*a, **k):
        raise SoloLectura('Servidor MCP de Claude: solo lectura (%s bloqueado).' % nombre)
    return f


def solo_lectura():
    """Bloquea en este proceso toda escritura de archivos, borrado, renombre, carpetas nuevas y programas."""
    if _ACTIVO['si']:
        return
    _ACTIVO['si'] = True
    abrir = builtins.open

    def open_lectura(file, mode='r', *a, **k):
        if not isinstance(file, int):      # un descriptor ya abierto (stdin/stdout del propio MCP) no crea archivos
            _revisar_ruta(file, mode)
        return abrir(file, mode, *a, **k)
    builtins.open = open_lectura
    io.open = open_lectura
    os_open = os.open

    def os_open_lectura(path, flags, *a, **k):
        if flags & _ESCRITURA_OS and os.fspath(path) != os.devnull:
            raise SoloLectura('Servidor MCP de Claude: solo lectura.')
        _revisar_ruta(path)
        return os_open(path, flags, *a, **k)
    os.open = os_open_lectura
    for n in ('replace', 'rename', 'renames', 'remove', 'unlink', 'rmdir', 'removedirs', 'mkdir', 'makedirs',
              'link', 'symlink', 'truncate', 'utime', 'chmod', 'startfile', 'system', 'spawnl', 'spawnv',
              'execv', 'execl', 'kill'):
        if hasattr(os, n):
            setattr(os, n, _negar('os.' + n))
    for n in ('move', 'copy', 'copy2', 'copyfile', 'copytree', 'rmtree', 'copymode', 'copystat'):
        setattr(shutil, n, _negar('shutil.' + n))
    for n in ('Popen', 'run', 'call', 'check_call', 'check_output', 'getoutput', 'getstatusoutput'):
        setattr(subprocess, n, _negar('subprocess.' + n))
    try:
        import webbrowser
        webbrowser.open = webbrowser.open_new = webbrowser.open_new_tab = _negar('webbrowser')
    except Exception:
        pass


solo_lectura()


# ------------------------------------------------------------------ ayudas
def _hoy():
    return dt.date.today()


def _c(t, n=MAX_TEXTO):
    t = re.sub(r'\s+', ' ', str(t or '')).strip()
    return t if len(t) <= n else t[:n - 1].rstrip() + '…'


def _json(d):
    return json.dumps(d, ensure_ascii=False, separators=(',', ':'), default=str)


def _error(texto):
    return _json({'ok': False, 'error': _c(texto, 300)})


def _leer_json(ruta, defecto=None):
    try:
        with open(ruta, encoding='utf-8-sig') as f:
            return json.load(f)
    except Exception:
        return defecto


def _entregas_datos():
    import entregas as E
    return E, (E.Entregas().datos() or {})


def _item_entrega(E, e, hoy, con_proyecto=True):
    f = E._fecha(e)
    x = {'fecha': e.get('fecha'), 'dias': (f - hoy).days, 'entregable': _c(e.get('entregable'))}
    if e.get('hora'):
        x['hora'] = e['hora']
    if con_proyecto:
        x['proyecto'] = e.get('proyecto') or ''
    if e.get('estado') not in (None, '', 'pendiente'):
        x['estado'] = e['estado']
    if e.get('de_donde'):
        x['fuente'] = _c(e['de_donde'], 120)
    return x


# ------------------------------------------------------------------ herramientas (funciones normales: la prueba
# las llama directo; abajo se registran en el servidor)
def proximas_entregas(cantidad: int = 5, dias: int = 0) -> str:
    """Próximas entregas pendientes de todos los proyectos (desde hoy). cantidad: máx. a devolver (1-30).
    dias: si es > 0, solo las que vencen dentro de esos días. Incluye cuántas hay atrasadas."""
    try:
        E, d = _entregas_datos()
    except Exception as e:
        return _error('No pude leer las entregas (%s).' % e)
    hoy = _hoy()
    cantidad = max(1, min(30, int(cantidad or 5)))
    ent = [e for e in d.get('entregas') or [] if isinstance(e, dict) and 'fecha' in e]
    pend = sorted((e for e in ent if E.es_pendiente(e) and E._fecha(e) >= hoy),
                  key=lambda e: (e['fecha'], e.get('hora') or ''))
    if dias and int(dias) > 0:
        tope = hoy + dt.timedelta(days=int(dias))
        pend = [e for e in pend if E._fecha(e) <= tope]
    atr = E.atrasadas(ent, hoy)
    return _json({'ok': True, 'hoy': hoy.isoformat(), 'total_pendientes': len(pend), 'atrasadas': len(atr),
                  'actualizado': d.get('leido') or d.get('actualizado') or '',
                  'entregas': [_item_entrega(E, e, hoy) for e in pend[:cantidad]]})


def entregas_proyecto(proyecto: str, incluir_pasadas: bool = False) -> str:
    """Entregas de UN proyecto (acepta alias: "Proyecto Alfa", "Proyecto Beta", "Cliente Demo"...): pendientes por fecha,
    atrasadas, por confirmar (sin fecha clara). incluir_pasadas=true agrega las ya pasadas/entregadas (máx. 10)."""
    if not str(proyecto or '').strip():
        return _error('Falta el nombre del proyecto.')
    try:
        E, d = _entregas_datos()
    except Exception as e:
        return _error('No pude leer las entregas (%s).' % e)
    hoy = _hoy()
    ent = [e for e in d.get('entregas') or [] if isinstance(e, dict) and 'fecha' in e]
    todos = [x for x in dict.fromkeys([e.get('proyecto') for e in ent + list(d.get('por_confirmar') or [])
                                       if isinstance(e, dict)] + list(d.get('proyectos') or [])) if x]
    nombre, dudas = None, []
    nombres = E._nombres_en_entregas(nombre, todos) if nombre else []
    if not nombres:                                         # nombre tal cual de entregas.json
        n = E.normalizar(proyecto)
        nombres = [x for x in todos if E.normalizar(x) == n] or [x for x in todos if n and n in E.normalizar(x)]
    if not nombres:
        return _json({'ok': False, 'error': 'No tengo entregas de "%s".' % _c(proyecto, 60),
                      'quizas': dudas or todos[:20]})
    suyas = [e for e in ent if e.get('proyecto') in nombres]
    pend = sorted((e for e in suyas if E.es_pendiente(e) and E._fecha(e) >= hoy),
                  key=lambda e: (e['fecha'], e.get('hora') or ''))
    atr = E.atrasadas(suyas, hoy)
    pcs = [e for e in d.get('por_confirmar') or [] if isinstance(e, dict) and e.get('proyecto') in nombres]
    r = {'ok': True, 'proyecto': nombre or nombres[0], 'nombres_en_entregas': nombres, 'hoy': hoy.isoformat(),
         'pendientes': [_item_entrega(E, e, hoy, False) for e in pend[:20]],
         'atrasadas': [_item_entrega(E, e, hoy, False) for e in atr[:10]],
         'por_confirmar': [{'entregable': _c(e.get('entregable')), 'plazo': _c(e.get('plazo') or e.get('nota'), 100)}
                           for e in pcs[:10]]}
    if incluir_pasadas:
        pas = sorted((e for e in suyas if not E.es_pendiente(e) or E._fecha(e) < hoy), key=lambda e: e['fecha'])
        r['pasadas'] = [_item_entrega(E, e, hoy, False) for e in pas[-10:]]
    return _json(r)


def _plan_guardado(desde):
    import semana as S
    return _leer_json(os.path.join(S.CARPETA_PLANES, '%s.json' % desde.isoformat()), None)


def calendario_semana(semana: str = "actual") -> str:
    """Calendario de la semana (lunes a domingo) como el de Claude: por día, reuniones, entregas, tareas sugeridas y
    pendientes de información. semana: "actual" o "proxima". NO consulta Google: las reuniones salen del último plan
    de la semana que guardó Claudia (dice cuándo se guardó); las entregas y tareas están al día."""
    try:
        import semana as S
    except Exception as e:
        return _error('No pude cargar el calendario (%s).' % e)
    hoy = _hoy()
    proxima = str(semana or '').strip().lower() in ('proxima', 'próxima', 'siguiente', 'next')
    lun = S.lunes_de(hoy) + dt.timedelta(days=7 if proxima else 0)
    dom = lun + dt.timedelta(days=6)
    try:
        plan = S.recolectar(lun, dom, fuentes={'eventos': None, 'cal_ok': False, 'hechas': S.cargar_hechas()})
    except Exception as e:
        return _error('No pude armar la semana (%s).' % e)
    guardado = _plan_guardado(lun) or {}
    reu_g = {x.get('fecha'): x for x in guardado.get('dias') or [] if isinstance(x, dict)}
    dias = []
    for x in plan.get('dias') or []:
        g = reu_g.get(x.get('fecha')) or {}
        reus = x.get('reuniones') or g.get('reuniones') or []
        todo = x.get('todo_dia') or g.get('todo_dia') or []
        dia = {'fecha': x.get('fecha'), 'dia': x.get('nombre') or x.get('dia')}
        if x.get('feriado'):
            dia['feriado'] = x['feriado'] if isinstance(x['feriado'], str) else True
        if reus:
            dia['reuniones'] = [{'hora': '%s-%s' % (r.get('hora') or '', r.get('hora_fin') or ''),
                                 'titulo': _c(r.get('titulo'), 90), 'proyecto': r.get('proyecto_corto') or
                                 r.get('proyecto') or r.get('grupo') or ''} for r in reus[:12]]
        if todo:
            dia['todo_el_dia'] = [_c(t.get('titulo') if isinstance(t, dict) else t, 80) for t in todo[:6]]
        if x.get('entregas'):
            dia['entregas'] = [{'proyecto': e.get('proyecto_corto') or e.get('proyecto') or '',
                                'entregable': _c(e.get('texto') or e.get('entregable') or e.get('titulo'), 120)}
                               for e in x['entregas'][:10]]
        if x.get('tareas'):
            dia['tareas'] = [{'proyecto': t.get('proyecto_corto') or t.get('proyecto') or '',
                              'tarea': _c(t.get('texto'), 120)} for t in x['tareas'][:8]]
        if x.get('pendientes'):
            dia['pendientes'] = [_c(p.get('texto') or p.get('que') or p.get('titulo'), 110) for p in
                                 x['pendientes'][:6] if isinstance(p, dict)]
        dias.append(dia)
    return _json({'ok': True, 'desde': lun.isoformat(), 'hasta': dom.isoformat(),
                  'reuniones_de': ('plan guardado el %s' % (guardado.get('generado') or '?')) if guardado else
                  'no hay plan guardado de esa semana (sin reuniones; pídele a Claude "arma mi semana")',
                  'resumen': _c(plan.get('resumen') if isinstance(plan.get('resumen'), str) else '', 300),
                  'dias': dias})


def horas_trabajadas(periodo: str = "hoy") -> str:
    """Horas registradas por Claude (ventana activa; sin títulos). periodo: hoy | ayer | semana | semana_pasada | mes,
    o una fecha AAAA-MM-DD. Devuelve horas de trabajo por proyecto, horas extra y un resumen del día."""
    try:
        import horas as H
        import mi_dia as MD
    except Exception as e:
        return _error('No pude cargar el registro de horas (%s).' % e)
    hoy = _hoy()
    p = str(periodo or 'hoy').strip().lower().replace(' ', '_')
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}', p):
        try:
            d = h = dt.date.fromisoformat(p)
        except ValueError:
            return _error('Fecha no válida (AAAA-MM-DD).')
        cuando = p
    else:
        d, h, cuando = H.rango(p if p in ('ayer', 'semana', 'semana_pasada', 'mes') else 'hoy', hoy)
    reg = H.Registro()
    try:
        t = reg.totales(d, h)
    except Exception as e:
        return _error('No pude sumar las horas (%s).' % e)

    def hh(s):
        return round(int(s) / 3600.0, 2)
    r = {'ok': True, 'periodo': cuando, 'desde': d.isoformat(), 'hasta': h.isoformat(),
         'horas_trabajo': hh(t['trabajo']), 'horas_extra': hh(t['extra']),
         'proyectos': {k: hh(v) for k, v in sorted(t['proyectos'].items(), key=lambda kv: -kv[1]) if v >= 60},
         'extra_por_proyecto': {k: hh(v) for k, v in t['extra_proy'].items() if v >= 60},
         'nota': 'lo que está pasando ahora (bloque abierto en Claudia) puede no estar sumado todavía'}
    if d == h:
        try:
            r['resumen'] = _c(MD.frase_resumen_dia(reg, {'spec': None, 'periodo': None} if d == hoy else
                                                   {'spec': ('rel', (d - hoy).days)}, hoy), 400)
        except Exception:
            pass
    return _json(r)


def estado_actas() -> str:
    """Estado de las actas automáticas: borradores sin aprobar, actas en espera de transcripción, reuniones
    descartadas recientes, control del día y datos que faltan por preguntar al usuario (faltantes)."""
    est = _leer_json(os.path.join(BASE, 'memoria', 'actas_auto', 'estado.json'), {}) or {}
    falt = _leer_json(os.path.join(BASE, 'memoria', 'actas_auto', 'faltantes.json'), {}) or {}
    hoy = _hoy()
    borradores, aprobadas = [], 0
    for clave, x in (est.get('hechas') or {}).items():
        if not isinstance(x, dict):
            continue
        ruta = str(x.get('ruta') or '')
        es_b = bool(re.search(r'(?i)[ _]borrador(?:[ _]\d+)?\.docx$', ruta))
        if es_b and os.path.exists(ruta):
            borradores.append({'reunion': clave.split('|')[0], 'proyecto': x.get('proyecto') or '',
                               'numero': x.get('numero'), 'tipo': x.get('tipo') or '',
                               'archivo': os.path.basename(ruta)})
        elif not es_b or not os.path.exists(ruta):
            aprobadas += 1
    borradores.sort(key=lambda b: b['reunion'], reverse=True)
    cola = [{'reunion': k.split('|')[0], 'titulo': _c(v.get('titulo'), 80), 'estado': _c(v.get('estado') or
             v.get('fase') or v.get('origen') or '', 60)} for k, v in (est.get('cola') or {}).items()
            if isinstance(v, dict)]
    lim = (hoy - dt.timedelta(days=7)).isoformat()
    desc = [{'reunion': k.split('|')[0], 'titulo': _c(k.split('|', 1)[-1], 60), 'motivo': _c(v, 90)}
            for k, v in (est.get('descartadas') or {}).items() if k[:10] >= lim]
    faltan = [x for x in falt.get('items') or [] if isinstance(x, dict) and x.get('estado') == 'pendiente']
    fal = [{'acta': '%s %s' % (x.get('proyecto') or '', x.get('numero') or ''), 'campo': x.get('campo'),
            'persona': _c(x.get('persona') or ', '.join(x.get('personas') or []), 80)} for x in faltan[:10]]
    ctl = est.get('control') or {}
    return _json({'ok': True, 'borradores': borradores[:15], 'total_borradores': len(borradores),
                  'otras_hechas': aprobadas, 'en_espera': cola[:10], 'descartadas_7_dias': desc[-6:],
                  'faltantes': fal, 'total_faltantes': len(faltan),
                  'control_hoy': {'dia': ctl.get('dia'), 'fase': ctl.get('fase'), 'reuniones': len(ctl.get('claves')
                                  or []), 'sin_acta': len(ctl.get('sin') or [])} if ctl else {}})


def estado_miku() -> str:
    """Salud de Claudia/Claude en modo resumen (chequeos de doctor.py que solo leen: guardia, MCP vacío, llaves (solo
    si existen), voz RVC/VOICEVOX, discos, logs, Whisper, config, fallas 24 h, tareas automáticas) + última actividad
    en claudia.log. No corre la autoprueba del guardia ni guarda informe."""
    try:
        import doctor as D
    except Exception as e:
        return _error('No pude cargar el doctor (%s).' % e)
    res = []
    r_cfg, cfg = [], {}
    try:
        r_cfg, cfg = D.ch_config(BASE)
    except Exception as e:
        r_cfg = [D._r('config', 'config.json', 'aviso', 'No pude revisarlo (%s).' % str(e)[:80])]
    pasos = [('guardia', lambda: D.ch_guardia(BASE)), ('mcp', lambda: D.ch_mcp_trabajo(BASE)),
             ('llaves', lambda: D.ch_llaves(BASE, cfg)), ('servicios', lambda: D.ch_servicios(BASE, cfg)),
             ('discos', lambda: D.ch_discos(cfg)), ('logs', lambda: D.ch_logs(BASE)),
             ('whisper', lambda: D.ch_whisper(BASE, cfg)), ('config', lambda: r_cfg),
             ('errores', lambda: D.ch_errores(BASE)), ('latidos', lambda: D.ch_latidos(BASE, cfg))]
    for nombre, paso in pasos:
        try:
            res += paso()
        except Exception as e:
            res.append(D._r(nombre, nombre, 'aviso', 'No pude revisarlo (%s).' % str(e)[:80]))
    log = os.path.join(BASE, 'claudia.log')
    act = {}
    try:
        act['ultimo_registro_hace_min'] = round((time.time() - os.path.getmtime(log)) / 60.0, 1)
        with open(log, encoding='utf-8', errors='replace') as f:
            lineas = f.readlines()[-4000:]
        enl = [l for l in lineas if 'Claudia: En línea' in l]
        if enl:
            act['ultimo_en_linea'] = _c(enl[-1], 60)
    except Exception:
        pass
    return _json({'ok': True, 'resumen': D.resumen_hablado(res),
                  'problemas': [{'que': r['nombre'], 'detalle': _c(r['detalle'], 160)} for r in res
                                if r['nivel'] == 'problema'],
                  'avisos': [{'que': r['nombre'], 'detalle': _c(r['detalle'], 120)} for r in res
                             if r['nivel'] == 'aviso'][:12],
                  'revisados': len(res), 'actividad': act})


# ------------------------------------------------------------------ servidor MCP
INSTRUCCIONES = ('Datos de Claude (asistente del usuario), SOLO LECTURA y sin tokens: entregas de proyectos, '
                 'calendario de la semana, horas trabajadas, actas y salud de Claude. Nada de esto escribe ni envía.')
mcp = MCPServer('claude', instructions=INSTRUCCIONES)
_LECTURA = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
HERRAMIENTAS = [proximas_entregas, entregas_proyecto, calendario_semana,
                horas_trabajadas, estado_actas, estado_miku]
for _f in HERRAMIENTAS:
    mcp.tool(annotations=_LECTURA)(_f)


if __name__ == '__main__':
    mcp.run()
