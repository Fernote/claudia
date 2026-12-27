"""fechas_local.py (05-11): lector LOCAL de fechas de TDR y cartas Gantt, SIN Claude (cero tokens).

Devuelve lo mismo que hoy sale de `entregas_auto.validar(json_de(respuesta_de_claude), texto)` más una bandera de
confianza para decidir si hace falta Claude:

 leer_fechas(ruta, texto=None, archivo=None) -> {
 'resultado': {relevante, proyecto, mandante, tipo, resumen, fechas_base, entregas, etapas, descartadas},
 'confianza': 'alta' | 'media' | 'baja',
 'puntaje': 0..100,
 'usar_claude': bool, # True = no confiar en lo local: mandar el archivo a Claude como antes
 'lector': 'gantt_xlsx' | 'gantt_xls' | 'gantt_texto' | 'tdr' | 'nada',
 'motivos': [str, ...],
 }

- Cartas Gantt / cronogramas (.xlsx, .xls y tablas tipo MS Project en PDF): tabla con columnas Inicio/Fin (celdas
 fecha, seriales Excel, texto "dd-mm-aaaa", "jue 30-07-26", "23 de julio de 2026"); si no hay columnas de fecha pero
 sí una fila de encabezado con fechas por columna, usa las celdas pintadas. Hojas de hitos/entregables/pagos.
- TDR (.pdf/.docx): plazos relativos ("60 días corridos", "30 días hábiles desde la firma", "1 mes desde la OC")
 por informe/producto/etapa/hito numerado, plazo total y fechas explícitas de inicio/término. Todo plazo relativo
 queda "por confirmar" (fecha vacía + dias_desde_base) igual que con Claude.
Nunca inventa fechas: el resultado pasa por entregas_auto.validar (fecha escrita en el texto o se descarta).
Solo lectura: no mueve ni escribe nada.
"""
import datetime as dt
import os
import re

import datos_trabajo as DT     # 20-11: datos del trabajo en memoria (no se suben al repositorio)
import unicodedata
import zipfile
import xml.etree.ElementTree as ET

MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre',
         'noviembre', 'diciembre']
_MES_N = {m: i + 1 for i, m in enumerate(MESES)}
_MES_N.update({m[:3]: i + 1 for i, m in enumerate(MESES)})
_MES_N.update({'setiembre': 9, 'sept': 9, 'jan': 1, 'apr': 4, 'aug': 8, 'dec': 12})
MAX_ETAPAS = 40
MAX_ENTREGAS = 40
# 21-11 (arreglo portado de la web): topes de lectura de planillas, los MISMOS para el texto (entregas_auto._texto_xlsx/
# _texto_xls) y para las celdas (hojas_xlsx/hojas_xls), porque entregas_auto.validar exige que cada fecha de las celdas
# aparezca escrita en el texto (antes: texto 400 filas/12 hojas y celdas 600 filas/todas = fechas descartadas).
MAX_FILAS_HOJA = 3000
MAX_HOJAS = 40

_S = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
_R = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
_FECHA_FMT = set(range(14, 23)) | {27, 30, 36, 45, 46, 47, 50, 57}


def norm_largo(t):
    """Como norm pero con el MISMO largo que el texto original (para cortar nombres con tildes)."""
    out = []
    for ch in str(t or ''):
        a = unicodedata.normalize('NFKD', ch).encode('ascii', 'ignore').decode()
        out.append((a[:1] or ' ').lower())
    return ''.join(out)


def norm(t):
    t = unicodedata.normalize('NFKD', str(t or '')).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'\s+', ' ', t).strip()


# ------------------------------------------------------------------ fechas
_RX_DMY = re.compile(r'(?<!\d)(\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{2})(?!\d)')
_RX_YMD = re.compile(r'(?<!\d)(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)')
_RX_TXT = re.compile(r'(?<!\d)(\d{1,2})(?:\s+de)?\s+(%s)[a-z]*\.?(?:\s+de|\s+del|,)?\s+(\d{4})(?!\d)' %
                     '|'.join(sorted(_MES_N, key=len, reverse=True)))
_RX_DMONY = re.compile(r'(?<!\d)(\d{1,2})-(%s)[a-z]*-(\d{4}|\d{2})(?!\d)' % '|'.join(
    sorted(_MES_N, key=len, reverse=True)))


def _mk(y, m, d):
    y = int(y)
    if y < 100:
        y += 2000
    try:
        f = dt.date(y, int(m), int(d))
    except ValueError:
        return None
    return f if 2015 <= f.year <= 2040 else None


def fechas_en(s):
    """Todas las fechas completas (día, mes, año) de un texto, en orden de aparición."""
    if isinstance(s, dt.date):
        return [s]
    n = norm(s)
    out = []
    for rx, orden in ((_RX_YMD, 'ymd'), (_RX_DMY, 'dmy'), (_RX_TXT, 'dty'), (_RX_DMONY, 'dty')):
        for m in rx.finditer(n):
            a, b, c = m.groups()
            if orden == 'ymd':
                f = _mk(a, b, c)
            elif orden == 'dmy':
                f = _mk(c, b, a)
            else:
                f = _mk(c, _MES_N.get(b[:3] if b[:3] in _MES_N else b, 0) or _MES_N.get(b, 0), a)
            if f:
                out.append((m.start(), f))
    out.sort(key=lambda x: x[0])
    return [f for _, f in out]


def fecha_de(s):
    """Fecha si la celda ES una fecha (o empieza con una)."""
    if isinstance(s, dt.date):
        return s
    if not isinstance(s, str) or len(s) > 120:
        return None
    fs = fechas_en(s)
    return fs[0] if fs else None


def _serial(v, sistema_1904=False):
    """Número de serie de Excel -> fecha (2000-2099). `sistema_1904` (21-11): libros con <workbookPr date1904="1"/>
 (Excel antiguo de Mac), cuyos días se cuentan desde el 01-01-1904."""
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    if sistema_1904:
        x += 1462                    # mismo día expresado en el sistema 1900
    if not 36526 <= x <= 73051:
        return None
    return (dt.datetime(1899, 12, 30) + dt.timedelta(days=x)).date()


def es_1904(libro_xml):
    """¿El libro (xl/workbook.xml ya leído) usa el sistema de fechas 1904?"""
    pr = libro_xml.find(_S + 'workbookPr')
    return pr is not None and str(pr.get('date1904', '')).lower() in ('1', 'true')


# ------------------------------------------------------------------ lectura de planillas
def _col(ref):
    n = 0
    for ch in re.match(r'[A-Z]+', ref).group(0):
        n = n * 26 + ord(ch) - 64
    return n - 1


def hojas_xlsx(ruta, max_filas=MAX_FILAS_HOJA, max_hojas=MAX_HOJAS):
    """[(nombre, filas)] con filas = [(nro_fila, {col: valor}, {col: pintada})]; valor = str o date."""
    out = []
    with zipfile.ZipFile(ruta) as z:
        nombres = set(z.namelist())
        comp = []
        if 'xl/sharedStrings.xml' in nombres:
            for si in ET.fromstring(z.read('xl/sharedStrings.xml')).findall(_S + 'si'):
                comp.append(''.join(t.text or '' for t in si.iter(_S + 't')))
        es_fecha, pinta = set(), set()
        if 'xl/styles.xml' in nombres:
            st = ET.fromstring(z.read('xl/styles.xml'))
            propios = {}
            nf = st.find(_S + 'numFmts')
            for f in (nf.findall(_S + 'numFmt') if nf is not None else []):
                cod = re.sub(r'"[^"]*"|\[[^\]]*\]', '', f.get('formatCode', '')).lower()
                propios[int(f.get('numFmtId', 0))] = bool(re.search(r'[dy]', cod))
            rellenos = []
            fl = st.find(_S + 'fills')
            for f in (fl.findall(_S + 'fill') if fl is not None else []):
                p = f.find(_S + 'patternFill')
                rellenos.append(p is not None and p.get('patternType') not in (None, 'none', 'gray125'))
            xfs = st.find(_S + 'cellXfs')
            for i, xf in enumerate(xfs.findall(_S + 'xf') if xfs is not None else []):
                n = int(xf.get('numFmtId', 0))
                if n in _FECHA_FMT or propios.get(n):
                    es_fecha.add(i)
                fid = int(xf.get('fillId', 0))
                if fid < len(rellenos) and rellenos[fid]:
                    pinta.add(i)
        libro = ET.fromstring(z.read('xl/workbook.xml'))
        d1904 = es_1904(libro)
        rels = {}
        if 'xl/_rels/workbook.xml.rels' in nombres:
            for r in ET.fromstring(z.read('xl/_rels/workbook.xml.rels')):
                rels[r.get('Id')] = r.get('Target', '')
        sh = libro.find(_S + 'sheets')
        for s in (sh.findall(_S + 'sheet') if sh is not None else [])[:max_hojas]:
            dest = rels.get(s.get(_R + 'id'), '').lstrip('/')
            dest = dest if dest.startswith('xl/') else 'xl/' + dest
            if dest not in nombres:
                continue
            filas = []
            for i, fila in enumerate(ET.fromstring(z.read(dest)).iter(_S + 'row')):
                if i >= max_filas:
                    break
                vals, pint = {}, {}
                for c in fila.findall(_S + 'c'):
                    ref = c.get('r') or ''
                    if not ref:
                        continue
                    col = _col(ref)
                    sidx = int(c.get('s') or 0)
                    if sidx in pinta:
                        pint[col] = True
                    v, t = c.find(_S + 'v'), c.get('t')
                    if t == 'inlineStr':
                        val = ''.join(x.text or '' for x in c.iter(_S + 't'))
                    elif v is None:
                        continue
                    elif t == 's':
                        try:
                            val = comp[int(v.text)]
                        except (ValueError, IndexError, TypeError):
                            val = ''
                    else:
                        val = v.text or ''
                        if t in (None, 'n') and sidx in es_fecha:
                            val = _serial(val, d1904) or val
                    if isinstance(val, str):
                        val = val.strip()
                    if val != '':
                        vals[col] = val
                if vals or pint:
                    filas.append((int(fila.get('r') or i + 1), vals, pint))
            out.append((s.get('name', ''), filas))
    return out


def hojas_xls(ruta, max_filas=MAX_FILAS_HOJA, max_hojas=MAX_HOJAS):
    import xlrd
    out = []
    try:
        libro = xlrd.open_workbook(ruta, formatting_info=True)
        con_formato = True
    except Exception:
        libro = xlrd.open_workbook(ruta)
        con_formato = False
    for h in libro.sheets()[:max_hojas]:
        filas = []
        for f in range(min(h.nrows, max_filas)):
            vals, pint = {}, {}
            for c, celda in enumerate(h.row(f)):
                if con_formato:
                    try:
                        xf = libro.xf_list[h.cell_xf_index(f, c)]
                        if xf.background.fill_pattern and xf.background.pattern_colour_index not in (64, 65):
                            pint[c] = True
                    except Exception:
                        pass
                if celda.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
                    continue
                if celda.ctype == xlrd.XL_CELL_DATE:
                    try:
                        vals[c] = dt.datetime(*xlrd.xldate_as_tuple(celda.value, libro.datemode)).date()
                    except Exception:
                        vals[c] = str(celda.value)
                else:
                    v = str(celda.value).strip()
                    if v:
                        vals[c] = v
            if vals or pint:
                filas.append((f + 1, vals, pint))
        out.append((h.name, filas))
    return out


# ------------------------------------------------------------------ Gantt: tablas
_H_INI = re.compile(r'^(?:fecha\s+(?:de\s+)?)?(?:inicio|comienzo|desde|start)\b')
_H_FIN = re.compile(r'^(?:fecha\s+(?:de\s+)?)?(?:fin|termino|término|hasta|end|finalizacion)\b')
_H_NOMBRE = [re.compile(x) for x in (r'actividad', r'tarea', r'descripcion', r'nombre', r'etapa', r'hito')]
_H_NUM = re.compile(r'^(?:n|no|nro|n°|nº|item|id|#)\.?$')
_H_TIPO = re.compile(r'^tipo$')
_H_PAGO = re.compile(r'pago|monto')
_H_HITO = re.compile(r'^(?:hito|entrega|estado de pago|productos?|entregables?)\b')
_H_FECHA = re.compile(r'\bfecha\b')
_H_PLAZO = re.compile(r'^plazo')
_ENTREGA = re.compile(r'^(?:[^\w]*\s*)?entrega\b|\bestado de pago\b|\bentrega (?:de )?(?:informe|hito|producto|etapa)\b')
_KICK = re.compile(r'kick ?-?off|acta de inicio|inicio del (?:servicio|proyecto)|emision (?:de (?:la )?)?(?:oc|orden)')
_RESUMEN = re.compile(r'^(?:hito|etapa|fase)\s*(?:n\s*)?\d+\b|^e\d+\b')
# 13-11: Gantt Excel con filas-grupo "HITO 1 — Inicio del servicio..." (sin fechas) y sus tareas debajo; columna de
# duración (0 = hito); hitos de un día con nombre de entregable ("Informe de avance 2", "Producto 3").
_H_DUR = re.compile(r'^(?:duracion|dias\b|duration|plazo \(?dias)')
_GRUPO = re.compile(r'^(?:hito|entrega|entregable|producto|informe)\s*(?:n\s*[°º.]?\s*|nro\.?\s*|no\.?\s*)?'
                    r'(\d{1,2}|i{1,3}|iv|vi{0,3}|ix|x)\b')
_MILESTONE_ENTREGA = re.compile(r'\b(?:entrega\w*|informe|productos?|entregables?|hito|envio|reporte|estado de pago|'
                                r'cierre)\b')
_HOLGURA = re.compile(r'\b(?:holgura|buffer|contingencia|colchon|reserva)\b')
_HITO_DIA = re.compile(r'^(?:[^\w]*\s*)?(?:hito\s*(?:n\s*)?\d|informe (?:n\s*)?\d|informe (?:de avance|final|inicial|'
                       r'mensual)\b|producto (?:n\s*)?\d|entregable (?:n\s*)?\d|estado de pago)')


def _dur_cero(v):
    if isinstance(v, str):
        m = re.match(r'^\s*(\d+(?:[.,]\d+)?)\s*(?:d|dias?|semanas?|sem|h|horas?)?\.?\s*$', norm(v))
        return bool(m) and float(m.group(1).replace(',', '.')) == 0
    return False


def _txt(v):
    return v if isinstance(v, str) else (v.isoformat() if isinstance(v, dt.date) else str(v))


def _es_encabezado_tabla(vals):
    ini = fin = None
    for c, v in vals.items():
        if not isinstance(v, str) or len(v) > 40:
            continue
        n = norm(v)
        if ini is None and _H_INI.search(n):
            ini = c
        elif fin is None and _H_FIN.search(n) and c != ini:
            fin = c
    return (ini, fin) if ini is not None and fin is not None else None


def _col_nombre(vals, excluir):
    for rx in _H_NOMBRE:
        for c, v in sorted(vals.items()):
            if c not in excluir and isinstance(v, str) and rx.search(norm(v)):
                return c
    return None


def _pago_de(v):
    if v in (None, ''):
        return ''
    if isinstance(v, str):
        m = re.search(r'\d+(?:[.,]\d+)?\s*%', v)
        if m:
            return m.group(0).replace(' ', '')
        try:
            x = float(v.replace(',', '.'))
        except ValueError:
            return ''
    else:
        return ''
    if 0 < x <= 1:
        return '%g%%' % round(x * 100, 2)
    if 1 < x <= 100:
        return '%g%%' % x
    return ''


def _plazo_relativo(s):
    """'Semana 2 (15 días corridos desde la Orden de Compra)' -> (15, False, 'Orden de Compra', texto)."""
    n = norm(s)
    m = re.search(r'(\d{1,4})\s*(?:\([a-z ]+\)\s*)?dias?\s*(habiles|corridos|calendario)?', n)
    if not m:
        return None
    dias = int(m.group(1))
    if not 0 < dias <= 1500:
        return None
    base = ''
    b = re.search(r'(?:desde|a contar de(?:sde)?|contad[oa]s? desde)\s+(?:la |el |los |las )?(.{3,60}?)(?:[).;,]|$)',
                  s, re.I)
    if b:
        base = b.group(1).strip()
    return dias, m.group(2) == 'habiles', base, s.strip()[:120]


class _Tabla:
    def __init__(self):
        self.filas = []      # dicts: num, nombre, ini, fin, tipo, pago, hito, hito_ok, plazo, marca


def tablas_gantt(hojas):
    """Busca en cada hoja la(s) tabla(s) con Inicio/Fin (o semanas/días pintados) y las de hitos/pagos."""
    actividades, hitos, pagos, etiquetas = [], [], {}, []
    for nombre_hoja, filas in hojas:
        # etiquetas sueltas (Kick-off | 23 de julio de 2026; Fecha máxima de término: | 2026-12-25).
        # 21-11: (etiqueta, primera fecha a su derecha, última fecha seguida): en una fila "Término | inicio | fin" el
        # término es la ÚLTIMA fecha, no la de inicio.
        for _, vals, _ in filas:
            cols = sorted(vals)
            for i, c in enumerate(cols):
                v = vals[c]
                if isinstance(v, str) and len(v) <= 60 and i + 1 < len(cols):
                    f = fecha_de(vals[cols[i + 1]])
                    if f:
                        ultima, k = f, i + 2
                        while k < len(cols) and fecha_de(vals[cols[k]]):
                            ultima = fecha_de(vals[cols[k]])
                            k += 1
                        etiquetas.append((norm(v).rstrip(':').strip(), f, ultima))
        i = 0
        while i < len(filas):
            nro, vals, _ = filas[i]
            enc = _es_encabezado_tabla(vals)
            if enc:
                ini, fin = enc
                num = next((c for c, v in vals.items() if isinstance(v, str) and _H_NUM.match(norm(v))), None)
                tipo = next((c for c, v in vals.items() if isinstance(v, str) and _H_TIPO.match(norm(v))), None)
                pago = next((c for c, v in vals.items() if isinstance(v, str) and _H_PAGO.search(norm(v))), None)
                hito_c = next((c for c, v in vals.items() if isinstance(v, str) and c > ini and
                               re.search(r'^entregable|^hito', norm(v))), None)
                nom = _col_nombre(vals, {ini, fin, num, tipo})
                dur_c = next((c for c, v in vals.items() if isinstance(v, str) and c not in (ini, fin) and
                              _H_DUR.match(norm(v))), None)
                grupo = None                  # 13-11: fila "HITO 1 — ..." sin fechas que agrupa las tareas de abajo
                j = i + 1
                while j < len(filas):
                    _, v2, p2 = filas[j]
                    if _es_encabezado_tabla(v2):
                        break
                    a, b = fecha_de(v2.get(ini)), fecha_de(v2.get(fin))
                    textos = {c: x for c, x in v2.items() if isinstance(x, str) and c < ini and
                              not fecha_de(x) and c != num}
                    n_ = v2.get(nom) if nom is not None and isinstance(v2.get(nom), str) else ''
                    if not n_ and textos:
                        n_ = max(textos.values(), key=len)
                    numero = _txt(v2.get(num)) if num is not None and v2.get(num) is not None else ''
                    if not numero and nom is not None and nom > 0 and isinstance(v2.get(0), str) and \
                            len(v2.get(0)) <= 12:
                        numero = v2.get(0)
                    marca = any(isinstance(x, str) and ('◆' in x or '♦' in x) for x in v2.values())
                    hito_m = marca or (dur_c is not None and _dur_cero(v2.get(dur_c)))   # 13-11: duración 0 = hito
                    sin_fechas = not (a or b) and not any(fecha_de(x) for x in v2.values())
                    if n_ and sin_fechas and _GRUPO.match(norm(n_)):
                        grupo = _limpio(n_)
                    if n_ and (a or b or sin_fechas):
                        actividades.append({'num': numero.strip(), 'nombre': n_.strip(), 'ini': a, 'fin': b,
                                            'grupo': grupo if (a or b) else None, 'milestone': hito_m,
                                            'tipo': norm(v2.get(tipo)) if tipo is not None else None,
                                            'pago': _pago_de(v2.get(pago)) if pago is not None else '',
                                            'hito': _txt(v2.get(hito_c)) if hito_c is not None and
                                            v2.get(hito_c) is not None else '',
                                            'marca': marca, 'hoja': nombre_hoja, 'tiene_tipo': tipo is not None,
                                            'pintadas': sorted(p2)})
                    j += 1
                i = j
                continue
            # tabla de hitos / pagos / entregables
            hc = next((c for c, v in sorted(vals.items()) if isinstance(v, str) and len(v) <= 40 and
                       _H_HITO.match(norm(v))), None)
            if hc is not None:
                fcols = [c for c, v in vals.items() if isinstance(v, str) and len(v) <= 40 and
                         _H_FECHA.search(norm(v))]
                pcol = next((c for c, v in vals.items() if isinstance(v, str) and _H_PLAZO.match(norm(v))), None)
                gcol = next((c for c, v in vals.items() if isinstance(v, str) and re.search(r'%|pago', norm(v))
                             and c != hc), None)
                dcol = next((c for c, v in sorted(vals.items()) if c > hc and isinstance(v, str) and
                             re.search(r'descripcion|entregables?|hito asociado|contenido', norm(v))), None)
                fcol = None
                if fcols:
                    fcol = sorted(fcols, key=lambda c: (
                        0 if re.search(r'ajustad|comprometid|real|actualiz|nueva', norm(vals[c])) else
                        2 if re.search(r'original|propuesta', norm(vals[c])) else 1))[0]
                if fcol is not None or pcol is not None or gcol is not None:
                    j, previo = i + 1, nro
                    while j < len(filas):
                        n2, v2, _ = filas[j]
                        if n2 - previo > 1 or _es_encabezado_tabla(v2):
                            break
                        previo = n2
                        h = v2.get(hc)
                        if not isinstance(h, str) or re.match(r'total\b', norm(h)):
                            j += 1
                            if isinstance(h, str):
                                break
                            continue
                        d = v2.get(dcol) if dcol is not None else ''
                        item = {'hito': h.strip(), 'desc': d.strip() if isinstance(d, str) else '',
                                'fecha': fecha_de(v2.get(fcol)) if fcol is not None else None,
                                'plazo': _txt(v2.get(pcol)) if pcol is not None and v2.get(pcol) is not None
                                else '', 'pago': _pago_de(v2.get(gcol)) if gcol is not None else ''}
                        if item['fecha'] or item['plazo']:
                            hitos.append(item)
                        elif item['pago']:
                            pagos[_clave(h + ' ' + item['desc'])] = item['pago']
                        j += 1
                    i = j
                    continue
            i += 1
    return actividades, hitos, pagos, etiquetas


# 21-11 (arreglo portado de la web): término de una PARTE del proyecto ("Término etapa 1", "Fecha de término fase 2",
# "Fin hito 3"): nunca es el término del servicio.
_TERMINO_PARCIAL = re.compile(r'\b(?:etapa|fase|hito|actividad|tarea|informe|producto|entregable|entrega|modulo|'
                              r'componente|subetapa|sprint|semana|mes|periodo|piloto|diagnostico)\b|\b[ef]\d+\b')
_TERMINO_RX = (r'fecha maxima de termino',
               r'fecha (?:referencial |estimada |planificada )?de termino|fecha de fin\b|^termino\b|'
               r'^fin(?: del (?:servicio|contrato|proyecto))?$',
               r'termino planificado')


def _termino_de(etiquetas):
    """Fecha de término del servicio según las etiquetas sueltas (etiqueta, primera, última); si hay varias, la MÁS
 TARDÍA."""
    for rx in _TERMINO_RX:
        fs = [ultima for et, _, ultima in etiquetas if re.search(rx, et) and not _TERMINO_PARCIAL.search(et)]
        if fs:
            return max(fs)
    return None


def _nucleo(nombre):
    """Nombre de entregable sin palabras de relleno, para saber si dos filas son la misma entrega."""
    n = re.sub(r'[^a-z0-9 ]+', ' ', norm(nombre))
    n = re.sub(r'\b(?:entrega|de|del|la|el|los|las|y|hito|n|nro|no)\b', ' ', n)
    return re.sub(r'\s+', ' ', n).strip()


_ENTREGABLE_NUM = re.compile(r'\b(?:informe|producto|entregable)\s+(?:n\s*|nro\.?\s*|de avance\s+)?'
                             r'(\d{1,2}|i{1,3}|iv|vi{0,3}|ix|x)\b')


def _misma_entrega(a, b):
    """¿Dos entregables con la MISMA fecha son la misma entrega?
 21-11 (arreglo de la web, ADAPTADO a los Gantt reales de Claude): solo son entregas DISTINTAS si los dos son
 entregables numerados (Informe/Producto/Entregable N) con números distintos ("Entrega Informe 1" y "Producto 2" el
 mismo día). Todo lo demás se une como antes: en los Gantt reales la fila "Hito 1: ..." (o "HITO 2 — 30%", el pago)
 y la fila de la actividad con su descripción son la MISMA entrega; la regla de la web ("nombre distinto = entrega
 distinta") las duplicaba (prueba_fechas_local reales: hasta 9 entregas repetidas en un cronograma)."""
    ma = _ENTREGABLE_NUM.search(re.sub(r'[°º]', ' ', norm(a)))
    mb = _ENTREGABLE_NUM.search(re.sub(r'[°º]', ' ', norm(b)))
    if ma and mb:
        na = int(ma.group(1)) if ma.group(1).isdigit() else _ROM_N.get(ma.group(1))
        nb = int(mb.group(1)) if mb.group(1).isdigit() else _ROM_N.get(mb.group(1))
        if na is not None and nb is not None and na != nb:
            return False
    return True


_ROM_N = {'i': 1, 'ii': 2, 'iii': 3, 'iv': 4, 'v': 5, 'vi': 6, 'vii': 7, 'viii': 8, 'ix': 9, 'x': 10}


def _clave(s):
    """'Informe 2', 'Hito N°2', 'Estado de Pago N°2', 'Informe de Avance II' -> ('n', 2) para unir pagos/hitos."""
    n = norm(s).replace('°', ' ').replace('º', ' ')
    m = re.search(r'\b(?:informe|hito|producto|entregable|estado de pago|etapa|cuota)\s+(?:n\s*|nro\.?\s*|'
                  r'de avance\s+)?(\d{1,2}|i{1,3}|iv|vi{0,3}|ix|x)\b', n)
    if not m:
        return None
    r = {'i': 1, 'ii': 2, 'iii': 3, 'iv': 4, 'v': 5, 'vi': 6, 'vii': 7, 'viii': 8, 'ix': 9, 'x': 10}
    g = m.group(1)
    return int(g) if g.isdigit() else r.get(g)


# --- Gantt en texto (PDF de MS Project, tablas pegadas en docx)
_DOW = r'(?:lun|mar|mie|jue|vie|sab|dom)\.?\s*'
_RX_FILA_TXT = re.compile(r'^\s*(\d{1,4})\s+(.+?)\s+(\d+(?:[.,]\d+)?)\s*(?:dias?|d|semanas?|sem)\??\s+(?:%s)?'
                          r'(\d{1,2}[-/]\d{1,2}[-/]\d{2,4})\s*(?:%s)?(\d{1,2}[-/]\d{1,2}[-/]\d{2,4})' % (_DOW, _DOW))
_RX_FILA_TXT2 = re.compile(r'^\s*(?:(\d{1,3}(?:\.\d{1,2})?)\s+)?(.{6,160}?)\s+(?:%s)?(\d{1,2}[-/]\d{1,2}[-/]\d{2,4})'
                           r'\s*(?:-|a|al|hasta)?\s*(?:%s)?(\d{1,2}[-/]\d{1,2}[-/]\d{2,4})\b' % (_DOW, _DOW))


def actividades_de_texto(texto):
    out = []
    for linea in texto.split('\n'):
        ln = norm(linea)
        m = _RX_FILA_TXT.match(ln)
        if m:
            num, _, dur, a, b = m.groups()
            nombre = linea.strip()
            # nombre original (con tildes): lo que va entre el número y la duración
            mo = re.match(r'^\s*\d+\s+(.+?)\s+\d+(?:[.,]\d+)?\s*(?:d[ií]as?|d|semanas?|sem)\??\s', linea, re.I)
            if mo:
                nombre = mo.group(1).strip()
            out.append({'num': num, 'nombre': nombre, 'ini': fecha_de(a), 'fin': fecha_de(b),
                        'dur': float(dur.replace(',', '.')), 'tipo': None, 'pago': '', 'hito': '',
                        'marca': float(dur.replace(',', '.')) == 0, 'milestone': float(dur.replace(',', '.')) == 0,
                        'tiene_tipo': False, 'pintadas': []})
            continue
        m = _RX_FILA_TXT2.match(ln)
        if m and not re.search(r'\b(?:fecha|pagina|proyecto:)\b', ln[:12]):
            num, _, a, b = m.groups()
            fa, fb = fecha_de(a), fecha_de(b)
            if fa and fb and fb >= fa:
                mo = re.match(r'^\s*(?:\d{1,3}(?:\.\d{1,2})?\s+)?(.+?)\s+(?:[a-zé]{3}\.?\s*)?\d{1,2}[-/]\d{1,2}[-/]',
                              linea, re.I)
                out.append({'num': num or '', 'nombre': (mo.group(1) if mo else linea).strip(), 'ini': fa,
                            'fin': fb, 'tipo': None, 'pago': '', 'hito': '', 'marca': fa == fb,
                            'tiene_tipo': False, 'pintadas': []})
    if _COL_PROCESO.search(norm(texto[:3000])):
        _quitar_proceso(out)
    return out


# 11-11: Gantt con una columna "Proceso"/"Fase"/"Área" ANTES de "Actividad" (Gantt de replanificación de un cliente): el texto
# del PDF pega el proceso al nombre ("Todos Informe y entrega Hito 4"). El proceso = el comienzo (1 a 4 palabras) que
# se repite en 2 o más filas, el más largo que tiene tantas filas como su 1.ª palabra ("Plan de Pago", no "Plan").
_COL_PROCESO = re.compile(r'(?:^|\n)\s*(?:proceso|procesos|fase|area|componente|linea|modulo|frente)\s+'
                          r'(?:actividad|actividades|tarea|tareas)\s+(?:inicio|comienzo)\b')


def _quitar_proceso(acts):
    palabras = [a['nombre'].split() for a in acts]
    cuenta = {}
    for p in palabras:
        for k in range(1, min(4, len(p) - 1) + 1):
            clave = tuple(norm(x) for x in p[:k])
            cuenta[clave] = cuenta.get(clave, 0) + 1
    for a, p in zip(acts, palabras):
        if len(p) < 2:
            continue
        uno = cuenta.get((norm(p[0]),), 0)
        if uno < 2:
            continue
        k = max(k for k in range(1, min(4, len(p) - 1) + 1) if cuenta.get(tuple(norm(x) for x in p[:k])) == uno)
        a['proceso'] = ' '.join(p[:k])
        a['nombre'] = ' '.join(p[k:])


# ------------------------------------------------------------------ Gantt: armar el resultado
def _es_entrega(a):
    n = norm(a['nombre'])
    if a.get('tiene_tipo'):
        return bool(a.get('tipo')) and re.match(r'entrega|hito', a['tipo'] or '') is not None
    if re.search(r'\b(?:revision|aprobacion|subsanacion|elaboracion|preparacion|redaccion)\b', n[:25]):
        return False
    if _ENTREGA.search(n):
        return True
    # 13-11: hito de un día con nombre de entregable, o hito marcado (diamante / duración 0) que no es inicio ni
    # reunión. Solo con fecha escrita en la fila (nunca se inventa).
    un_dia = bool(a.get('ini')) and a.get('ini') == a.get('fin')
    if un_dia and _HITO_DIA.search(n):
        return True
    # hito marcado: solo si su nombre suena a entregable (los hitos del mandante, "Recepción de antecedentes (cliente)",
    # "Resolución del equipo técnico", no son entregas tuyas)
    return bool(a.get('milestone') and (a.get('ini') or a.get('fin')) and not _KICK.search(n) and
                not _HOLGURA.search(n) and _MILESTONE_ENTREGA.search(n) and
                not re.search(r'^(?:inicio|comienzo|kick|firma|reunion|recepcion|resolucion|validacion|revision|'
                              r'aprobacion|respuesta|fin del proyecto)\b', n))


def _pago_en_nombre(n):
    m = re.search(r'\(?\s*(\d{1,3}(?:[.,]\d+)?)\s*%\s*\)?', n)
    return (m.group(1) + '%') if m else ''


def _limpio(n):
    n = re.sub(r'^[\s▶►•\-–—·◆♦◇]+', '', str(n)).strip()
    return re.sub(r'\s+', ' ', n)[:160]


def _hito_al_frente(nombre):
    """11-11: 'Informe y entrega Hito 4' -> 'Hito 4: informe y entrega' (Claude dice primero el hito)."""
    m = re.search(r'\b[Hh]ito\s+(\d{1,2})\b', nombre)
    if not m or m.start() == 0:
        return nombre
    resto = (nombre[:m.start()] + nombre[m.end():]).strip(' :-–,')
    resto = re.sub(r'\s+(?:del?|y)$', '', re.sub(r'\s+', ' ', resto)).strip()
    if not resto:
        return 'Hito %s' % m.group(1)
    return 'Hito %s: %s' % (m.group(1), resto[:1].lower() + resto[1:])


def _nombre_grupo(g):
    """'HITO 1 — Inicio del servicio, planificación' -> 'Hito 1: Inicio del servicio, planificación'."""
    m = re.match(r'^\s*(hito|entrega|entregable|producto|informe)\s*(?:n\s*[°º.]?\s*|nro\.?\s*)?'
                 r'(\d{1,2}|[ivx]{1,4})\b\s*[—–\-:.)]*\s*(.*)$', g, re.I)
    if not m:
        return _limpio(g)[:120]
    num = m.group(2) if m.group(2).isdigit() else m.group(2).upper()
    resto = m.group(3).strip()
    return _limpio('%s %s%s' % (m.group(1).capitalize(), num, (': ' + resto) if resto else ''))[:120]


def armar_gantt(actividades, hitos, pagos, etiquetas):
    """-> dict crudo (como la respuesta JSON de Claude) + datos para la confianza."""
    fechadas = [a for a in actividades if a['ini'] or a['fin']]
    for a in fechadas:                              # si falta una de las dos fechas, es un hito de un día
        a['ini'] = a['ini'] or a['fin']
        a['fin'] = a['fin'] or a['ini']
    total = [a for a in fechadas if re.search(r'\bplazo total\b|^total\b', norm(a['nombre']))]
    fechadas = [a for a in fechadas if a not in total]
    proyecto_fila = None
    if len(fechadas) > 3:
        lo = min(a['ini'] for a in fechadas)
        hi = max(a['fin'] for a in fechadas)
        p = fechadas[0]
        if p['ini'] == lo and p['fin'] == hi and not _RESUMEN.search(norm(p['nombre'])):
            proyecto_fila = p                       # fila 1 de MS Project: el proyecto entero
            fechadas = fechadas[1:]
    # etapas
    candidatas = [a for a in fechadas if not (not a['num'].strip(' —-') and a['ini'] == a['fin'] and
                                                 _es_entrega(a) and any(x['num'] for x in fechadas))]
    if len(candidatas) > MAX_ETAPAS:
        res = [a for a in candidatas if _RESUMEN.search(norm(a['nombre'])) and a['fin'] > a['ini']]
        if len(res) >= 2:
            candidatas = res
    etapas = []
    for a in candidatas[:MAX_ETAPAS]:
        nombre = _limpio(('%s %s' % (a['num'], a['nombre'])) if re.match(r'^\d+(?:\.\d+)+$', a['num']) else
                         a['nombre'])
        if a.get('proceso') and norm(a['proceso']) not in ('todos', 'todas', 'general', 'transversal'):
            nombre = _limpio('%s (%s)' % (nombre, a['proceso']))       # 11-11: el proceso va al final
        etapas.append({'etapa': nombre, 'inicio': a['ini'].isoformat(), 'fin': a['fin'].isoformat(), 'plazo': ''})
    sin_fecha = [a for a in actividades if not (a['ini'] or a['fin'])]
    if not fechadas:
        for a in sin_fecha[:MAX_ETAPAS]:
            if not _es_entrega(a) and not re.match(r'^(?:producto|hito)\b', norm(a['num'])):
                nombre = a['nombre'] if not a['num'] else '%s: %s' % (a['num'], a['nombre'])
                etapas.append({'etapa': _limpio(nombre), 'inicio': '', 'fin': '', 'plazo': ''})
    # entregas
    # 21-11 (arreglo portado de la web): antes se descartaba TODA entrega con una fecha ya vista (dos entregables
    # distintos el mismo día = se perdía uno) y todo plazo con los mismos días ("30 días desde la firma" del Informe 1 y
    # "30 días desde la aprobación del Informe 1" del Informe 2 = se perdía el 2). Ahora solo se une la MISMA entrega.
    entregas, dias_vistos = [], set()

    def _previa(f, nombre):
        """Entrega ya anotada el mismo día que es la MISMA entrega (mismo hito/informe o mismo nombre)."""
        return next((e for e in entregas if e['fecha'] == f.isoformat() and _misma_entrega(e['entregable'], nombre)),
                    None)

    for h in hitos:
        nombre = _limpio(h['hito'] + (': ' + h['desc'] if h['desc'] and len(h['hito']) < 25 else ''))
        pago = h['pago'] or _pago_en_nombre(nombre) or pagos.get(_clave(nombre), '')
        if h['fecha']:
            previa = _previa(h['fecha'], nombre)
            if previa is not None:
                if pago and not previa['pago']:
                    previa['pago'] = pago
                continue
            entregas.append({'entregable': nombre, 'fecha': h['fecha'].isoformat(), 'plazo': '',
                             'dias_desde_base': None, 'habiles': False, 'base': '', 'pago': pago})
        else:
            pr = _plazo_relativo(h['plazo'])
            k = _clave(nombre)
            # con n.º de hito/producto/informe la base no cuenta: "Hito 1 (15 días desde la OC)" y "Producto 1 (15 días)"
            # de otra tabla del mismo Gantt son la MISMA entrega (Gantt real de un cliente)
            clave_p = ((pr[0], k) if k is not None else (pr[0], norm(pr[2]), _nucleo(nombre))) if pr else None
            if pr and clave_p not in dias_vistos:
                dias_vistos.add(clave_p)
                entregas.append({'entregable': nombre, 'fecha': '', 'plazo': pr[3], 'dias_desde_base': pr[0],
                                 'habiles': pr[1], 'base': pr[2], 'pago': pago})
    for a in fechadas:
        if not _es_entrega(a):
            continue
        f = a['fin']
        previa = _previa(f, _limpio(a['nombre']) + (' ' + a['hito'] if a.get('hito') else ''))
        if previa is not None:
            pago = a['pago'] or _pago_en_nombre(a['nombre'])
            if pago and not previa['pago']:
                previa['pago'] = pago
            continue
        nombre = _hito_al_frente(_limpio(a['nombre']))
        pago = a['pago'] or _pago_en_nombre(nombre) or pagos.get(_clave(nombre + ' ' + a['hito']), '')
        entregas.append({'entregable': nombre, 'fecha': f.isoformat(), 'plazo': '', 'dias_desde_base': None,
                         'habiles': False, 'base': '', 'pago': pago})
    # 13-11: grupos "HITO N — ..." (fila sin fechas con sus tareas debajo, Gantt de un cliente): si el grupo no trae su propia
    # fila de entrega, la entrega del hito = el fin de su última tarea (sin holguras). Esa fecha está escrita en el Gantt.
    grupos = {}
    for a in fechadas:
        if a.get('grupo'):
            grupos.setdefault(a['grupo'], []).append(a)
    for g, tareas in grupos.items():
        if any(_es_entrega(t) for t in tareas):
            continue
        utiles = [t for t in tareas if not _HOLGURA.search(norm(t['nombre']))] or tareas
        f = max(t['fin'] for t in utiles)
        nombre = _nombre_grupo(g)
        if _previa(f, nombre) is not None:
            continue
        entregas.append({'entregable': nombre, 'fecha': f.isoformat(), 'plazo': '', 'dias_desde_base': None,
                         'habiles': False, 'base': '', 'pago': _pago_en_nombre(g) or pagos.get(_clave(g), '')})
    if not fechadas and not entregas:
        for a in sin_fecha:
            if _es_entrega(a):
                entregas.append({'entregable': _limpio(a['nombre']), 'fecha': '', 'plazo': '',
                                 'dias_desde_base': None, 'habiles': False, 'base': '', 'pago': ''})
    entregas.sort(key=lambda e: e['fecha'] or '9999')
    # término del servicio
    # 21-11: nunca de "Término etapa N" ni con la fecha de inicio de la fila; si hay varias, la más tardía
    termino = _termino_de(etiquetas)
    if not termino and total:
        termino = total[0]['fin']
    if not termino and proyecto_fila:
        termino = proyecto_fila['fin']
    todas = [a['fin'] for a in fechadas] + [h['fecha'] for h in hitos if h['fecha']]
    if not termino and todas:
        termino = max(todas)
    if termino:
        entregas.append({'entregable': 'Término del servicio', 'fecha': termino.isoformat(), 'plazo': '',
                         'dias_desde_base': None, 'habiles': False, 'base': '', 'pago': ''})
    # fecha base (inicio)
    bases = []
    for et, f, _ in etiquetas:
        if re.search(r'^kick ?-?off|^inicio\b|fecha (?:referencial )?de inicio|acta de inicio|emision', et) and \
                not re.search(r'termino|fin\b', et):
            bases.append({'hito': et[:1].upper() + et[1:60], 'fecha': f.isoformat()})
            break
    if not bases:
        a = next((a for a in fechadas if _KICK.search(norm(a['nombre']))), None)
        if a:
            bases.append({'hito': _limpio(a['nombre'])[:80], 'fecha': a['ini'].isoformat()})
        else:
            h = next((h for h in hitos if h['fecha'] and _KICK.search(norm(h['hito'] + ' ' + h['desc']))), None)
            if h:
                bases.append({'hito': _limpio(h['desc'] or h['hito'])[:80], 'fecha': h['fecha'].isoformat()})
    return {'tipo': 'gantt', 'fechas_base': bases, 'entregas': entregas[:MAX_ENTREGAS], 'etapas': etapas,
            'n_fechadas': len(fechadas), 'n_hitos': len(hitos), 'n_actividades': len(actividades)}


# ------------------------------------------------------------------ TDR
_ANCLA = re.compile(r'\b(informe|producto|entregable|hito|etapa|fase|cuota)\s*(?:n\s*[°ºo0]?\s*\.?\s*|nro\.?\s*|'
                    r'numero\s*|de avance\s+|mensual\s+(?:n\s*[°ºo0]?\s*)?)?(\d{1,2}|i{1,3}|iv|vi{0,3}|ix|x)\b(?!\s*%)'
                    r'|\b(informe final|informe de avance|informe inicial|plan de trabajo)\b')
_PLAZO = re.compile(r'(?:(?:hasta|dentro de(?: los)?|a los|plazo de(?: entrega de)?|en)\s+)?(\d{1,3})\s*'
                    r'(?:\([a-z ]+\)\s*)?(dias?|mes(?:es)?|semanas?)\s*(habiles|corridos|calendario)?')
_BASE = re.compile(r'(?:desde|a contar de(?:sde)?(?: la fecha de)?|contad[oa]s? (?:a partir )?desde|a partir de)'
                   r'\s+(?:la |el |los )?(?:fecha de(?:l| la)? )?([a-z][a-z ]{2,50}?)(?=[.,;:)(]|\s(?:y|o|por|para|'
                   r'del proveedor|sujeto)\b|$)')
_NO_PLAZO = re.compile(r'revision|observacion|multa|garantia|atraso|respuesta|correccion|descargos|reclamo|'
                       r'subsanar|vigencia de la oferta|factura|pago se|experiencia|anos|horas?\b')
_ROM = {'i': 1, 'ii': 2, 'iii': 3, 'iv': 4, 'v': 5, 'vi': 6, 'vii': 7, 'viii': 8, 'ix': 9, 'x': 10}


def _base_corta(b):
    b = re.sub(r'\s+', ' ', b or '').strip()
    b = re.sub(r'^(?:la |el )', '', b)
    if re.search(r'\boc\b|orden de compra', b):
        return ('aceptación de la orden de compra' if 'acept' in b else 'emisión de la orden de compra')
    if 'firma' in b or 'contrato' in b:
        return 'firma del contrato'
    if 'acta de inicio' in b:
        return 'acta de inicio del servicio'
    if 'inicio' in b:
        return 'inicio del servicio'
    if 'kick' in b:
        return 'reunión de KickOff'
    return b[:60]


def armar_tdr(texto):
    plano = re.sub(r'\s+', ' ', texto)
    n = norm_largo(plano)                            # mismo largo que plano: los cortes sirven para los dos
    entregas, claves, motivos = [], set(), []
    anclas = []
    for m in _ANCLA.finditer(n):          # "Informe N°1: plan de trabajo" = una sola ancla
        if m.group(3) and anclas and m.start() - anclas[-1].start() < 60:
            continue
        anclas.append(m)
    for i, m in enumerate(anclas):
        fin = anclas[i + 1].start() if i + 1 < len(anclas) else len(n)
        fin = min(fin, m.end() + 420)
        ventana = n[m.end():fin]
        # el plazo debe estar en la ventana y no ser de revisión/multas
        p = None
        for q in _PLAZO.finditer(ventana):
            antes = ventana[max(0, q.start() - 70):q.start()]
            if _NO_PLAZO.search(antes):
                continue
            p = q
            break
        if m.group(3):
            tipo, num = m.group(3), 0
        else:
            tipo, g = m.group(1), m.group(2)
            num = int(g) if g.isdigit() else _ROM.get(g, 0)
            if tipo in ('informe', 'producto', 'entregable', 'hito', 'cuota') and num > 30:
                continue
        clave = (tipo if tipo not in ('producto', 'entregable', 'cuota', 'informe') else 'informe', num)
        mensual = bool(num) and 'mensual' in m.group(0)
        if not p and not mensual:
            continue
        previa = next((e for e in entregas if e.get('_clave') == clave), None)
        if previa is not None and not (previa['dias_desde_base'] is None and p and
                                       not p.group(2).startswith('mes')):
            continue
        if not p:                       # "Informe Mensual N°3" = al término del mes 3
            dias, plazo, clase, base, fin_p = None, 'al término del mes %d' % num, None, '', 0
        else:
            cant, unidad, clase = int(p.group(1)), p.group(2), p.group(3)
            fin_p = p.end()
            paren = re.search(r'\(\s*(?:a los\s+)?(\d{1,4})\s*dias?\s*(habiles|corridos)?',
                              ventana[p.end():p.end() + 60])
            if unidad.startswith('mes') and paren:          # "1 mes desde la OC (30 días a contar de la firma)"
                cant, unidad, clase = int(paren.group(1)), 'dias', paren.group(2)
                fin_p = p.end() + paren.end()
            if unidad.startswith('mes'):
                dias = None
                plazo = '%d %s' % (cant, 'mes' if cant == 1 else 'meses')
            elif unidad.startswith('semana'):
                dias, plazo = cant * 7, '%d semanas' % cant
            else:
                dias, plazo = cant, '%d días %s' % (cant, 'hábiles' if clase == 'habiles' else (clase or 'corridos'))
            if dias is not None and not 0 < dias <= 1500:
                continue
            b = _BASE.search(ventana[fin_p:fin_p + 120])
            base = _base_corta(b.group(1)) if b else ''
            if base:
                plazo += ' desde ' + base
        if previa is not None:
            entregas.remove(previa)
        claves.add(clave)
        nombre_orig = plano[m.start():m.start() + 90]
        nombre = re.split(r'\s[-–:]\s|\.\s|\s\d{1,3}\s*%|\s(?:plazo|contenido|hasta|dentro)\b', nombre_orig,
                         flags=re.I)[0].strip()
        nombre = re.sub(r'\s+', ' ', nombre)[:80]
        pago = ''
        g = re.search(r'(\d{1,3}(?:[.,]\d+)?)\s*%', ventana[:200])
        if g and 0 < float(g.group(1).replace(',', '.')) <= 100:
            pago = g.group(1) + '%'
        entregas.append({'entregable': nombre[:1].upper() + nombre[1:], 'fecha': '', 'plazo': plazo,
                         'dias_desde_base': dias, 'habiles': clase == 'habiles', 'base': base, 'pago': pago,
                         '_clave': clave})
    # plazo total del servicio
    total = None
    for t in re.finditer(r'(?:plazo (?:total|maximo)(?: maximo| total)?(?: de ejecucion)?|plazo de ejecucion(?: total)?|'
                         r'duracion(?: total)?(?: del (?:servicio|contrato|proyecto))? de|tiempo de ejecucion|'
                         r'plazo del (?:servicio|contrato))[^.]{0,200}?(\d{1,3})\s*(?:\([a-z ]+\)\s*)?'
                         r'(dias?|mes(?:es)?)\s*(habiles|corridos)?', n):
        if not _NO_PLAZO.search(n[max(0, t.start() - 60):t.start()] + n[t.start():t.start(1)]):
            total = t
            break
    if total:
        cant, unidad, clase = int(total.group(1)), total.group(2), total.group(3)
        paren = re.match(r'\s*\(\s*(\d{1,4})\s*dias?\s*(habiles|corridos)?', n[total.end():])
        if unidad.startswith('mes') and paren:
            cant, unidad, clase = int(paren.group(1)), 'dias', paren.group(2)
        b = _BASE.search(n[total.end():total.end() + 140])
        base = _base_corta(b.group(1)) if b else ''
        dias = cant if unidad.startswith('dia') else None
        if dias:
            plazo = '%d días %s' % (cant, 'hábiles' if clase == 'habiles' else (clase or 'corridos'))
        else:
            plazo = '%d meses' % cant
        if not any(e['dias_desde_base'] == dias and dias for e in entregas):
            entregas.append({'entregable': 'Término del servicio', 'fecha': '', 'plazo': plazo + (
                ' desde ' + base if base else ''), 'dias_desde_base': dias, 'habiles': clase == 'habiles',
                'base': base, 'pago': '', '_clave': ('termino', 0)})
    # fechas explícitas: término ("hasta el día 13 de diciembre de 2026") e hitos de inicio
    bases = []
    for m in re.finditer(r'(hasta el(?: dia)?|a mas tardar el|fecha de termino[^.]{0,30}?|sostenida el|'
                         r'kick ?off[^.]{0,40}?|acta de inicio[^.]{0,40}?|firma del contrato[^.]{0,30}?|'
                         r'inicio del servicio[^.]{0,30}?)\s+(?:el\s+)?(\d{1,2} de [a-z]+ de \d{4}|'
                         r'\d{1,2}[-/]\d{1,2}[-/]\d{4})', n):
        f = fecha_de(m.group(2))
        if not f:
            continue
        ctx = m.group(1)
        if ctx.startswith(('hasta', 'a mas tardar', 'fecha de termino')):
            hito = 'Fin del plazo de ejecución del servicio'
        elif ctx.startswith('sostenida'):
            previo = n[max(0, m.start() - 160):m.start()]
            hito = 'Reunión de inducción del proyecto' if 'induccion' in previo else 'Reunión inicial'
        else:
            hito = ctx.split(' ')[0].capitalize() + ' ' + ' '.join(ctx.split(' ')[1:3])
        if not any(b['fecha'] == f.isoformat() for b in bases):
            bases.append({'hito': hito.strip(), 'fecha': f.isoformat()})
    for e in entregas:
        e.pop('_clave', None)
    if not entregas:
        motivos.append('no encontré informes ni plazos numerados')
    return {'tipo': 'tdr', 'fechas_base': bases[:10], 'entregas': entregas[:MAX_ENTREGAS], 'etapas': [],
            'motivos': motivos}


# ------------------------------------------------------------------ proyecto, mandante, resumen
_MANDANTE = re.compile(
    r'(gobierno regional de [a-z]+(?: [a-z]+)?|ministerio de(?:l| las| la| los)? [a-z]+(?: (?:y|de|las|la|los|el|del) '
    r'[a-z]+| [a-z]+){0,4}|subsecretaria de(?:l| las| la)? [a-z]+(?: (?:y|de|las|la|del) [a-z]+| [a-z]+){0,3}|'
    r'(?:ilustre )?municipalidad de [a-z]+|fundacion de [a-z]+(?: [a-z]+)?|'
    r'organismo nacional de [a-z]+(?: [a-z]+)?|servicio nacional de [a-z]+(?: [a-z]+)?|'
    r'superintendencia de [a-z]+(?: [a-z]+)?|universidad de [a-z]+(?: [a-z]+)?|corporacion [a-z]+(?: [a-z]+)?|'
    r'organismo publico [a-z]+)')
_CORTE_MAND = re.compile(r' (?:para|que|en|con|a|por|el|la|se|y la|y el|del proyecto|de chile)$')
_SIGLAS = {}


def mandante_de(texto):
    cuenta, original = {}, {}
    orig = re.sub(r'[ \t]+', ' ', texto[:30000])
    for m in _MANDANTE.finditer(norm_largo(orig)):
        k = m.group(1)
        for _ in range(3):
            k = _CORTE_MAND.sub('', k)
        cuenta[k] = cuenta.get(k, 0) + 1
        original.setdefault(k, orig[m.start(1):m.start(1) + len(k)])
    if not cuenta:
        return ''
    k = max(cuenta, key=lambda x: (cuenta[x] + (2 if x.startswith(('ministerio', 'gobierno', 'municipalidad',
                                                                    'ilustre', 'parque', 'fundacion'))
                                               else 0), len(x)))
    if k in _SIGLAS:
        return _SIGLAS[k]
    menores = {'de', 'del', 'la', 'las', 'los', 'el', 'y'}
    texto_k = original.get(k) or k
    return ' '.join(w.lower() if w.lower() in menores else w[:1].upper() + w[1:].lower()
                    for w in texto_k.split())[:120]


_GENERICAS = re.compile(r'^(?:sin clasificar|desconocido|nueva carpeta|carga|cargas|proyectos?|documentos?|varios|'
                        r'descargas|downloads|escritorio|tmp|temp|gmail|slack|drive)$')


def proyecto_de(ruta, texto, archivo=None):
    carpeta = (archivo or {}).get('proyecto') or os.path.basename(os.path.dirname(ruta))
    if carpeta and not _GENERICAS.match(norm(carpeta)):
        return carpeta[:80]
    nombre = os.path.splitext(os.path.basename(ruta))[0]
    n = re.sub(r'[_\-\[\]()]+', ' ', nombre)
    n = re.sub(r'(?i)\b(?:tdr|t\.d\.r|terminos de referencia|bases tecnicas|carta|gantt|cronograma|v\s?\d+(?:\.\d+)*|'
               r'final|publicar|version|copia|\d{6,}|\d{4} \d{2} \d{2})\b', ' ', n)
    # 16-11: "CRONOGRAMA-EMPRESA (3)" no es el proyecto "EMPRESA 3": es el nombre de la empresa (DT) y " (3)" la copia
    n = re.sub(r'(?i)\b(?:' + DT.EMPRESA_RE + r'|\d{1,2})\b', ' ', n)
    n = re.sub(r'\s+', ' ', n).strip()
    if len(n) >= 3:
        return n[:80]
    primera = next((l.strip() for l in texto.split('\n') if len(l.strip()) > 8), '')
    return primera[:80] or nombre[:80]


def resumen_de(r, texto, lector):
    out = []
    if lector.startswith('gantt'):
        fs = [e['inicio'] for e in r['etapas'] if e['inicio']] + [e['fecha'] for e in r['entregas'] if e['fecha']]
        ff = [e['fin'] for e in r['etapas'] if e['fin']] + [e['fecha'] for e in r['entregas'] if e['fecha']]
        if fs:
            out.append('Cronograma del %s al %s, con %d actividades y %d entregas' % (
                min(fs), max(ff), len(r['etapas']), len([e for e in r['entregas'] if e['entregable'] !=
                                                         'Término del servicio'])))
    for e in r['entregas'][:8]:
        t = e['entregable']
        if e['fecha']:
            t += ': ' + e['fecha']
        elif e['plazo']:
            t += ': ' + e['plazo']
        if e['pago']:
            t += ' (pago ' + e['pago'] + ')'
        out.append(t[:220])
    if not out:
        out.append('Sin plazos ni fechas reconocidos por el lector local')
    return out[:10]


# ------------------------------------------------------------------ principal
def _validar(crudo, texto):
    try:
        A = None
        return A.validar(crudo, texto)
    except Exception:
        return None


def leer_fechas(ruta, texto=None, archivo=None):
    """Lee UN archivo (TDR o Gantt) sin Claude. `texto`: el de entregas_auto.extraer_texto (si es None se extrae aquí,
 con OCR si hace falta). `archivo`: el dict de entregas_auto (nombre, ruta, proyecto...), opcional.
 Nunca lanza excepción: si algo falla devuelve confianza 'baja' y usar_claude True."""
    motivos = []
    ext = os.path.splitext(ruta)[1].lower()
    try:
        if texto is None:
            A = None
            texto, _ = A.extraer_texto(ruta, ocr=True)
    except Exception as e:
        texto = ''
        motivos.append('no pude leer el texto: %s' % str(e)[:80])
    texto = texto or ''
    crudo, lector, puntaje = None, 'nada', 0
    try:
        hojas = None
        if ext == '.xlsx':
            hojas, lector = hojas_xlsx(ruta), 'gantt_xlsx'
        elif ext == '.xls':
            hojas, lector = hojas_xls(ruta), 'gantt_xls'
        if hojas is not None:
            acts, hitos, pagos, etiq = tablas_gantt(hojas)
            crudo = armar_gantt(acts, hitos, pagos, etiq)
        else:
            acts = actividades_de_texto(texto)
            if len([a for a in acts if a['ini']]) >= 5:
                lector = 'gantt_texto'
                crudo = armar_gantt(acts, [], {}, [])
            else:
                lector = 'tdr'
                crudo = armar_tdr(texto)
    except Exception as e:
        motivos.append('falló el lector local: %s' % str(e)[:100])
        crudo = None
    if crudo is None:
        return {'resultado': None, 'confianza': 'baja', 'puntaje': 0, 'usar_claude': True, 'lector': lector,
                'motivos': motivos}
    crudo.update({'relevante': True, 'proyecto': proyecto_de(ruta, texto, archivo), 'mandante': mandante_de(texto)})
    if lector == 'tdr' and re.search(r'propuesta', norm(os.path.basename(ruta))):
        crudo['tipo'] = 'propuesta'
    crudo['resumen'] = resumen_de(crudo, texto, lector)
    r = _validar(crudo, texto)
    if r is None:
        motivos.append('entregas_auto.validar no disponible o falló')
        return {'resultado': None, 'confianza': 'baja', 'puntaje': 0, 'usar_claude': True, 'lector': lector,
                'motivos': motivos}
    # confianza
    con_fecha = [e for e in r['entregas'] if e['fecha']]
    if lector.startswith('gantt'):
        nf = crudo.get('n_fechadas', 0)
        if nf >= 3 and len(con_fecha) >= 2 and r['descartadas'] == 0:
            puntaje = 90
        elif nf >= 3 or (crudo.get('n_hitos', 0) >= 2 and r['entregas']):
            puntaje = 70
        elif r['entregas']:
            puntaje = 55
        else:
            puntaje = 15
        if not nf and crudo.get('n_actividades', 0) and not r['entregas']:
            motivos.append('Gantt sin fechas ni plazos legibles (¿celdas pintadas sin fechas?)')
        if r['descartadas']:
            motivos.append('%d fechas no aparecen escritas tal cual en el texto' % r['descartadas'])
            puntaje -= 15
    else:
        rel = [e for e in r['entregas'] if e['dias_desde_base'] or e['plazo']]
        numeradas = [e for e in rel if e['entregable'] != 'Término del servicio']
        if len(numeradas) >= 2 and all(e['base'] for e in numeradas):
            puntaje = 65
        elif len(numeradas) >= 2:
            puntaje = 55
        elif rel:
            puntaje = 40
        else:
            puntaje = 20 if r['fechas_base'] else 10
        motivos += crudo.get('motivos') or []
        motivos.append('TDR: los nombres de entregables y plazos salen por reglas (revisar)')
    puntaje = max(0, min(100, puntaje))
    confianza = 'alta' if puntaje >= 80 else ('media' if puntaje >= 50 else 'baja')
    return {'resultado': r, 'confianza': confianza, 'puntaje': puntaje, 'usar_claude': confianza == 'baja',
            'lector': lector, 'motivos': motivos}


if __name__ == '__main__':
    import json
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    for p in sys.argv[1:]:
        print(json.dumps(leer_fechas(p), ensure_ascii=False, indent=1, default=str))
