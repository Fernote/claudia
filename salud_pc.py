"""Salud del PC (29-10-2026): espacio, disco, temperatura y estado del PC por voz, SIN Claude ni consola.

 entender(n) frase -> 'espacio' | 'disco' | 'gpu' | 'estado' | 'limpiar' | 'jugar' | None
 espacio() "En el disco C te quedan 12 GB libres de 223..."
 disco() salud de los discos (Get-PhysicalDisk) + eventos disk 153/7/51 y Ntfs 55 de 7 días
 gpu() temperatura, uso y memoria de video (nvidia-smi); la del procesador necesita administrador
 estado() resumen corto: procesador, memoria, gráfica y discos
 plan_limpieza() lo que se puede borrar de temporales (sin borrar nada) -> {'bytes', 'archivos', 'carpetas'}
 limpiar(plan) borra SOLO lo del plan (y lo vuelve a revisar justo antes) -> bytes liberados
 preparar_juego() lo que más consume -> {'texto', 'pendiente': datos de tareas.py} (pregunta "¿Cierro X e Y?")
 Vigilante lo automático (planificador de claudia.py): C: con poco espacio, eventos nuevos del disco 0
 y gráfica sobre "salud_gpu_max_c" sostenido. Avisa UNA vez por día por tipo.

Limpiar temporales (siempre con "¿Libero X?" antes, en claudia.py):
 - %TEMP% del usuario (C:\\Users\\<yo>\\AppData\\Local\\Temp): archivos con más de "salud_temp_dias" (2) días.
 Nunca carpetas de NVIDIA (DXCache, D3DSCache...), ni la de Claude Code, ni lo que esté en uso (se salta).
 - tmp\\ de Claudia con la MISMA regla de limpieza.py (temporales de verdad con más de 1 hora; carpetas sin cambios en
 "limpieza_tmp_dias" días; nunca tmp\\permisos ni carpetas "prueba..."/"informe...").
 - La papelera de reciclaje NO se toca.
Lo automático es liviano: espacio cada 10 min, eventos (wevtutil, ~70 ms) cada 15 min, nvidia-smi cada 2 min; sin
COM ni PowerShell. Lo que se avisa queda en claudia.log como "Salud PC: ..." y en memoria\\salud_pc.json (fechas).
"""
import json
import os
import re
import shutil
import subprocess
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
ESTADO = os.path.join(BASE, 'memoria', 'salud_pc.json')
CRYSTAL = r'C:\Herramientas\CrystalDiskInfo\DiskInfo64.exe'
SIN_VENTANA = 0x08000000
GB = 2 ** 30
# nunca se tocan (en ninguna ruta de la limpieza): cachés de shaders de NVIDIA y de DirectX, y Claude Code
NUNCA = re.compile(r'(nvidia|dxcache|d3dscache|glcache|nv_cache|claude)', re.I)
EVENTOS = {('disk', 153): 'reintentos de lectura o escritura', ('disk', 7): 'bloques dañados',
           ('disk', 51): 'errores al escribir', ('ntfs', 55): 'errores del sistema de archivos'}


# ----------------------------------------------------------------- entender la frase
def normalizar(t):
    t = unicodedata.normalize('NFD', str(t).lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9ñ ]+', ' ', t)).strip()


_EQUIPO = r'(pc|computador|computadora|compu|equipo|maquina|ordenador|notebook)'
_GRAFICA = r'(tarjeta( grafica| de video)?|grafica|gpu|nvidia|rtx|3070|tarjeta de video)'
_NO_ES = re.compile(r'\b(luces|luz|color|colores|rgb|arcoiris|pon|ponme|reproduce|cancion|musica|album|canta|'
                    r'clima|afuera|ciudad|hace calor|hace frio|barra espaciadora|tecla)\b')


def entender(n):
    """n = la frase (normalizada o no). -> tipo o None. Conservador: ante la duda, None (sigue como antes)."""
    n = normalizar(n)
    n = re.sub(r'^(?:(?:oye|hey|claude|claudio|claudia|claude|y|ya|ahora|porfa|por favor|puedes|podrias|me puedes|'
               r'quiero que)\s+)+', '', n).strip()
    if not n or len(n.split()) > 14:
        return None
    # "dame el detalle" justo después de una respuesta de salud o consumo (30-10)
    if _PIDE_DETALLE.fullmatch(n) and detalle():
        return 'detalle'
    # prepara el PC para jugar / modo juego ya
    if (re.search(r'\b(prepara|preparame|preparar|alista|alistame|deja listo|dejame listo|optimiza|optimizame)\b', n)
            and re.search(r'\b(jugar|juego|gaming|gamer|partida)\b', n)) \
            or re.fullmatch(r'(activa |pon |ponte en |entra en |entra al )?(el )?modo (juego|gamer|gaming)'
                            r'( ya| ahora| altiro| al tiro)?', n):
        return 'jugar'
    # limpia los temporales / libera espacio
    if (re.search(r'\b(limpia|limpiame|limpiar|limpies|borra|borrame|borrar|elimina|eliminar|vacia|vaciar|saca|quita)\b', n)
            and re.search(r'\b(temporales|temporal|temp|archivos basura|basura del ' + _EQUIPO[1:-1] + r'|'
                          r'la basura del disco)\b', n)) \
            or re.search(r'\b(libera|liberame|liberar|libere|haz|hazme|hace)\b.*\bespacio\b', n):
        if re.search(r'\b(papelera|reciclaje|diario|memoria|historial|cookies|cache de nvidia)\b', n):
            return None
        return 'limpiar'
    if _NO_ES.search(n) or re.search(r'\b(actualizaciones|actualizacion|actualizad[oa]s?|al dia|updates?|driver|'
                                      r'drivers|controlador|controladores)\b', n):   # 11-11: actualizaciones.py
        return None
    # espacio libre
    if re.search(r'\b(espacio|gigas|gigabytes|gb|teras)\b', n) and re.search(
            r'\b(cuanto|cuanta|cuantos|queda|quedan|libre|libres|tengo|hay|lleno|llena|ocupado|disponible|'
            r'disco|discos|c|d)\b', n):
        return 'espacio'
    if re.search(r'\b(esta|estan) (muy )?(lleno|llenos|llena) (el|los|mi|mis) (disco|discos)\b|'
                 r'\b(disco|discos) (esta|estan) (muy )?(lleno|llenos)\b', n):
        return 'espacio'
    # temperatura / la gráfica
    if re.search(r'\b(temperatura|temperaturas|temp|grados|caliente|calentando|calienta|hirviendo|calor)\b', n) \
            and re.search(r'\b' + _GRAFICA + r'\b|\b(procesador|cpu)\b|\b' + _EQUIPO + r'\b', n):
        return 'gpu'
    if re.search(r'\b' + _GRAFICA + r'\b', n) and re.search(
            r'\b(como esta|como anda|como va|que tal|uso|usando|vram|memoria de video|estado|revisa|revisame|'
            r'esta bien|anda bien)\b', n):
        return 'gpu'
    # 27-11 (guardian_rendimiento.py): "¿cómo está la temperatura?" (sin decir de qué: el clima ya quedó fuera arriba)
    if re.fullmatch(r'(como (esta|anda|va|andan|estan) (la|las) temperaturas?( (del|de mi) ' + _EQUIPO + r')?|'
                    r'que temperaturas? (hay|tiene|tengo|tenemos)( (en|del|de mi) (el )?' + _EQUIPO + r')?|'
                    r'esta (muy )?caliente (el|mi) ' + _EQUIPO + r'|me dices la temperatura|dime la temperatura)', n):
        return 'temperatura'
    # 27-11: "¿qué está trabando el PC?" / "¿por qué está pegado el computador?" (qué programa lo exige ahora)
    if re.search(r'\b(trabando|trabado|trabada|trabo|se traba|se pega|pegando|pegado|pegada|con tirones)\b', n) and (
            re.search(r'\b' + _EQUIPO + r'\b|\b(procesador|cpu)\b', n)
            or re.fullmatch(r'(que|quien|que programa) (esta |anda )?(trabando|pegando)( ahora| ahorita)?', n)):
        return 'trabando'
    # salud del disco
    if re.search(r'\b(disco|discos|ssd|disco duro|hdd)\b', n) and not re.search(r'\b(abre|abreme|muestra|muestrame|'
                                                                                r'entra|ve a|anda a)\b', n) \
            and re.search(r'\b(como esta|como estan|como anda|como andan|como va|que tal|estado|salud|sano|sanos|'
                          r'revisa|revisame|revisar|falla|fallando|fallas|errores|error|bien|muriendo|danado)\b', n):
        return 'disco'
    # estado general (lo "lento" lo atiende tareas.py: qué consume más)
    if re.search(r'\blent[oa]s?\b|\bconsum', n):
        return None
    if re.search(r'\b(como esta|como anda|como va|que tal (esta|anda|va)?|estado (de|del)|salud (de|del)|'
                 r'revisa|revisame|chequea|chequeame)\s*(el |mi |la )?' + _EQUIPO + r'\b', n) \
            or re.search(r'\b(rendimiento|salud) (del|de mi|de la) ' + _EQUIPO + r'\b', n):
        return 'estado'
    return None


# ----------------------------------------------------------------- números hablados
def tam(b):
    """Bytes -> "1,4 GB" / "350 MB" / "1.580 GB"."""
    gb = b / GB
    if gb >= 100:
        return '{:,} GB'.format(int(round(gb))).replace(',', '.')
    if gb >= 1:
        return ('%.1f GB' % gb).replace('.', ',').replace(',0 GB', ' GB')
    return '%d MB' % max(1, round(b / 2 ** 20))


def tam_corto(b):
    """Para lo hablado corto (30-10): números redondos. "98 GB", "1,8 TB", "3,5 GB", "350 MB"."""
    gb = b / GB
    if gb >= 1000:
        return ('%.1f TB' % (gb / 1024)).replace('.', ',').replace(',0 TB', ' TB')
    if gb >= 10:
        return '%d GB' % int(round(gb))
    return tam(b)


# ----------------------------------------------------------------- "dame el detalle" (30-10)
# Las respuestas habladas son cortas; el texto completo de la última consulta queda aquí ~3 min por si el usuario
# dice "dame el detalle" / "más detalle". También lo usa tareas.consumo ("¿qué consume más?").
DETALLE_VIGENTE_S = 180
_DETALLE = {'texto': '', 't': 0.0}


def recordar_detalle(texto):
    _DETALLE['texto'] = texto or ''
    _DETALLE['t'] = time.time()


def detalle():
    """El texto completo de la última consulta de salud/consumo si es reciente (si no, '')."""
    if _DETALLE['texto'] and time.time() - _DETALLE['t'] <= DETALLE_VIGENTE_S:
        return _DETALLE['texto']
    return ''


_PIDE_DETALLE = re.compile(r'(?:(?:dame|dime|quiero|me das|me dices|cuentame|explicame)\s+)?'
                           r'(?:el |los |un |mas |con |en )?(?:mas )?(?:detalle|detalles)(?: completo| completos)?'
                           r'(?: por favor| porfa)?|detallame|detallalo|mas detallado|dimelo (?:todo|completo|entero)')


def _correr(args, timeout=10):
    r = subprocess.run(args, capture_output=True, timeout=timeout, creationflags=SIN_VENTANA)
    return r.stdout.decode('utf-8', 'replace') if r.returncode == 0 else ''


# ----------------------------------------------------------------- espacio
UNIDADES = ('C:\\', 'D:\\')


def libres(unidades=UNIDADES):
    """{'C': (libre, total), ...} de las unidades que existen."""
    res = {}
    for u in unidades:
        try:
            d = shutil.disk_usage(u)
            res[u[0].upper()] = (d.free, d.total)
        except OSError:
            pass
    return res


def espacio(cfg=None, datos=None):
    cfg = cfg or {}
    datos = libres() if datos is None else datos
    if not datos:
        return 'No pude revisar el espacio de los discos.'
    minimo = float(cfg.get('salud_c_min_gb', 15) or 15)
    partes = []
    for letra, (libre, total) in datos.items():
        p = 'En el disco %s te quedan %s libres de %s' % (letra, tam(libre), tam(total))
        if libre / GB < minimo or libre / max(total, 1) < 0.07:
            p += ': está casi lleno'
        partes.append(p)
    texto = '. '.join(partes) + '.'
    c = datos.get('C')
    if c and c[0] / GB < minimo:
        texto += ' Si quieres, dime "limpia los temporales".'
    recordar_detalle(texto)
    # corto (30-10): "Te quedan 98 GB en C y 1,8 TB en D." / "Ojo: el disco C está casi lleno, quedan 9 GB..."
    llenos = [(letra, l) for letra, (l, t) in datos.items() if l / GB < minimo or l / max(t, 1) < 0.07]
    bien = [(letra, l) for letra, (l, t) in datos.items() if (letra, l) not in llenos]
    # (cada oración es una plantilla fija con solo números y letras: así el japonés fijo la encuentra)
    if not llenos and len(bien) == 2:
        return 'Te quedan %s en %s y %s en %s.' % (tam_corto(bien[0][1]), bien[0][0], tam_corto(bien[1][1]), bien[1][0])
    if not llenos:
        return ' '.join('Te quedan %s en %s.' % (tam_corto(l), letra) for letra, l in bien)
    partes = []
    for letra, l in llenos:
        partes.append('Ojo: el disco %s está casi lleno, quedan %s.' % (letra, tam_corto(l)))
    corto = ' '.join(partes)
    for letra, l in bien:
        corto += ' En %s quedan %s.' % (letra, tam_corto(l))
    if any(letra == 'C' for letra, _ in llenos):
        corto += ' Si quieres, dime "limpia los temporales".'
    return corto


# ----------------------------------------------------------------- eventos del disco (wevtutil, sin PowerShell)
def eventos_disco(dias=7, maximo=200, correr=None):
    """Eventos de disco (153, 7, 51) y Ntfs 55 de los últimos `dias`, más nuevos primero.
 -> [{'record', 'proveedor', 'id', 'fecha', 'disco' (int o None), 'unidad' ('C:' o '')}]"""
    q = ("*[System[Provider[@Name='disk' or @Name='Ntfs' or @Name='Microsoft-Windows-Ntfs'] and "
         "(EventID=153 or EventID=7 or EventID=51 or EventID=55) and "
         "TimeCreated[timediff(@SystemTime) <= %d]]]" % int(dias * 86400 * 1000))
    try:
        xml = (correr or _correr)(['wevtutil', 'qe', 'System', '/q:' + q, '/f:xml', '/c:%d' % maximo, '/rd:true'])
    except Exception:
        return []
    lista = []
    for ev in re.findall(r'<Event .*?</Event>', xml or '', re.S):
        prov = re.search(r"<Provider Name='([^']+)'", ev)
        eid = re.search(r'<EventID[^>]*>(\d+)</EventID>', ev)
        rec = re.search(r'<EventRecordID>(\d+)</EventRecordID>', ev)
        fecha = re.search(r"SystemTime='([^']+)'", ev)
        if not (prov and eid and rec):
            continue
        proveedor = 'ntfs' if 'ntfs' in prov.group(1).lower() else 'disk'
        datos = re.findall(r'<Data[^>]*>([^<]*)</Data>', ev)
        disco = None
        m = re.search(r'Harddisk(\d+)', ' '.join(datos))
        if m:
            disco = int(m.group(1))
        unidad = next((d[:2].upper() for d in datos if re.match(r'^[A-Za-z]:', d)), '')
        lista.append({'record': int(rec.group(1)), 'proveedor': proveedor, 'id': int(eid.group(1)),
                      'fecha': fecha.group(1)[:10] if fecha else '', 'disco': disco, 'unidad': unidad})
    return lista


def del_disco0(ev):
    """¿El evento es del disco 0 (el SSD donde está Windows, C:)?"""
    return ev['disco'] == 0 or (ev['proveedor'] == 'ntfs' and ev['unidad'] in ('C:', ''))


def _resumen_eventos(evs):
    cuenta = {}
    for e in evs:
        clave = (e['proveedor'], e['id'])
        cuenta[clave] = cuenta.get(clave, 0) + 1
    uno = {('disk', 153): 'reintento de lectura o escritura', ('disk', 7): 'bloque dañado',
           ('disk', 51): 'error al escribir', ('ntfs', 55): 'error del sistema de archivos'}
    return ', '.join('%d %s' % (c, (uno if c == 1 else EVENTOS).get(k, 'avisos %s %d' % k)) for k, c in
                     sorted(cuenta.items(), key=lambda x: -x[1]))


# ----------------------------------------------------------------- salud de los discos
def discos_fisicos(correr=None):
    """Get-PhysicalDisk (+ letras por disco). -> [{'n', 'nombre', 'tipo', 'salud', 'estado', 'tam', 'letras'}]"""
    ps = ("$d = Get-PhysicalDisk | Select-Object DeviceId,FriendlyName,MediaType,HealthStatus,OperationalStatus,Size;"
          "$p = Get-Partition | Where-Object DriveLetter | Select-Object DiskNumber,DriveLetter;"
          "@{discos=@($d); particiones=@($p)} | ConvertTo-Json -Depth 4 -Compress")
    try:
        salida = (correr or _correr)(['powershell', '-NoProfile', '-NonInteractive', '-Command', ps], timeout=25)
        j = json.loads(salida or '{}')
    except Exception:
        return []
    letras = {}
    for p in j.get('particiones') or []:
        try:
            letras.setdefault(int(p.get('DiskNumber')), []).append(str(p.get('DriveLetter'))[:1])
        except Exception:
            pass
    res = []
    for d in j.get('discos') or []:
        try:
            n = int(d.get('DeviceId'))
        except Exception:
            continue
        estado = d.get('OperationalStatus')
        if isinstance(estado, list):
            estado = ', '.join(str(x) for x in estado)
        res.append({'n': n, 'nombre': str(d.get('FriendlyName') or 'disco %d' % n).strip(),
                    'tipo': str(d.get('MediaType') or ''), 'salud': str(d.get('HealthStatus') or ''),
                    'estado': str(estado or ''), 'tam': int(d.get('Size') or 0), 'letras': sorted(letras.get(n, []))})
    return sorted(res, key=lambda x: x['n'])


SALUD = {'healthy': 'sano', 'warning': 'con advertencias', 'unhealthy': 'con fallas'}


def disco(dias=7, discos=None, eventos=None, existe=os.path.exists):
    discos = discos_fisicos() if discos is None else discos
    eventos = eventos_disco(dias) if eventos is None else eventos
    partes = []
    for d in discos:
        tipo = 'SSD' if d['tipo'].upper() == 'SSD' else 'disco duro' if d['tipo'].upper() == 'HDD' else 'disco'
        donde = (' (%s)' % ' y '.join(d['letras'])) if d['letras'] else ''
        salud = SALUD.get(d['salud'].lower(), d['salud'].lower() or 'sin dato')
        partes.append('El %s de %s%s está %s según Windows' % (tipo, tam(d['tam']), donde, salud)
                      if d['salud'] else 'El disco %d%s: Windows no me dice su salud' % (d['n'], donde))
    texto = ('. '.join(partes) + '.') if partes else 'No pude leer la salud de los discos.'
    if eventos:
        por_disco = {}
        for e in eventos:
            clave = ('el disco %d' % e['disco']) if e['disco'] is not None else (
                'la unidad %s' % e['unidad'] if e['unidad'] else 'el sistema de archivos')
            por_disco.setdefault(clave, []).append(e)
        texto += ' Pero en los últimos %d días hubo avisos: %s.' % (dias, '; '.join(
            '%s, %s' % (k, _resumen_eventos(v)) for k, v in por_disco.items()))
        if any(del_disco0(e) for e in eventos):
            texto += ' El disco 0 es el de Windows: haz una copia de lo importante por si acaso.'
    else:
        texto += ' Y no hubo errores de disco en los últimos %d días.' % dias
    if existe(CRYSTAL):
        texto += ' Para ver el detalle, abre CrystalDiskInfo tú: pide permiso de administrador.'
    recordar_detalle(texto)
    # corto (30-10): "Los discos están sanos y sin errores en los últimos 7 días." o solo lo malo
    if not discos and not eventos:
        return 'No pude leer la salud de los discos.'
    # (cada oración es una plantilla fija con solo letras y números: así el japonés fijo la encuentra)
    letras = {d['n']: ' y '.join(d['letras']) for d in discos if d['letras']}

    def nombre(n):
        return letras.get(n, str(n))
    partes = []
    for d in discos:
        if d['salud'] and d['salud'].lower() != 'healthy':
            if d['salud'].lower() == 'warning':
                partes.append('Ojo: Windows dice que el disco %s tiene advertencias.' % nombre(d['n']))
            else:
                partes.append('Ojo: Windows dice que el disco %s tiene fallas.' % nombre(d['n']))
    cuenta = {}
    for e in eventos:
        clave = nombre(e['disco']) if e['disco'] is not None else (e['unidad'][:1] or '')
        cuenta[clave] = cuenta.get(clave, 0) + 1
    for k, c in cuenta.items():
        if not k:
            partes.append('Ojo: el sistema de archivos tuvo %d avisos de error en los últimos %d días.' % (c, dias))
        elif c == 1:
            partes.append('Ojo: el disco %s tuvo 1 aviso de error en los últimos %d días.' % (k, dias))
        else:
            partes.append('Ojo: el disco %s tuvo %d avisos de error en los últimos %d días.' % (k, c, dias))
    if not partes:
        return 'Los discos están sanos y sin errores en los últimos %d días.' % dias
    if any(del_disco0(e) for e in eventos) or any(d['n'] == 0 and d['salud'] and d['salud'].lower() != 'healthy'
                                                  for d in discos):
        partes.append('El disco %s es el de Windows: haz una copia de lo importante.' % nombre(0))
    return ' '.join(partes)


# ----------------------------------------------------------------- tarjeta gráfica
def leer_gpu(correr=None):
    """nvidia-smi -> {'nombre', 'temp', 'uso', 'vram', 'vram_total'} (MB) o None."""
    try:
        s = (correr or _correr)(['nvidia-smi', '--query-gpu=name,temperature.gpu,utilization.gpu,memory.used,'
                                 'memory.total', '--format=csv,noheader,nounits'], timeout=8)
        nombre, temp, uso, usada, total = [x.strip() for x in s.strip().splitlines()[0].split(',')][:5]
        return {'nombre': re.sub(r'^(nvidia )?(geforce )?', '', nombre, flags=re.I), 'temp': int(float(temp)),
                'uso': int(float(uso)), 'vram': int(float(usada)), 'vram_total': int(float(total))}
    except Exception:
        return None


def _como_temp(t, maximo):
    return 'fresca' if t < 70 else 'tibia, normal si estás jugando' if t <= maximo else 'caliente'


def gpu(cfg=None, info=None):
    cfg = cfg or {}
    info = leer_gpu() if info is None else info
    if not info:
        return 'No pude leer la tarjeta gráfica: nvidia-smi no respondió.'
    maximo = float(cfg.get('salud_gpu_max_c', 83) or 83)
    texto = ('La tarjeta gráfica%s está a %d grados, al %d %% de uso, con %s de %s de memoria de video ocupados. '
             'Está %s.' % (' (%s)' % info['nombre'] if info['nombre'] else '', info['temp'], info['uso'],
                           tam(info['vram'] * 2 ** 20), tam(info['vram_total'] * 2 ** 20),
                           _como_temp(info['temp'], maximo)))
    recordar_detalle(texto + ' La temperatura del procesador no la puedo leer sin permiso de administrador.')
    # corto (30-10): "La gráfica está a 44 grados y al 4 % de uso: fresca."
    if info['temp'] > maximo:
        return 'Ojo: la gráfica está caliente, a %d grados y al %d %% de uso.' % (info['temp'], info['uso'])
    if info['temp'] < 70:
        return 'La gráfica está a %d grados y al %d %% de uso: fresca.' % (info['temp'], info['uso'])
    return 'La gráfica está a %d grados y al %d %% de uso: tibia, normal.' % (info['temp'], info['uso'])


# ----------------------------------------------------------------- estado general
def estado(cfg=None, cpu=None, ram=None, info=None, datos=None):
    cfg = cfg or {}
    if cpu is None or ram is None:
        import psutil
        cpu = psutil.cpu_percent(interval=0.5) if cpu is None else cpu
        ram = psutil.virtual_memory() if ram is None else ram
    info = leer_gpu() if info is None else info
    datos = libres() if datos is None else datos
    partes = ['El procesador va al %d %% y la memoria al %d %% (%s de %s)' % (
        round(cpu), round(ram.percent), tam(ram.total - ram.available), tam(ram.total))]
    maximo = float(cfg.get('salud_gpu_max_c', 83) or 83)
    if info:
        partes.append('la gráfica está a %d grados y al %d %%' % (info['temp'], info['uso']))
    if datos:
        partes.append('libres: ' + ' y '.join('%s en %s' % (tam(l), letra) for letra, (l, _) in datos.items()))
    texto = '. '.join(p[0].upper() + p[1:] for p in partes) + '.'
    ojo = []
    if cpu >= 90:
        ojo.append('el procesador está muy ocupado')
    if ram.percent >= 90:
        ojo.append('la memoria está casi llena')
    if info and info['temp'] > maximo:
        ojo.append('la gráfica está caliente')
    c = datos.get('C') if datos else None
    if c and c[0] / GB < float(cfg.get('salud_c_min_gb', 15) or 15):
        ojo.append('al disco C le queda poco espacio')
    recordar_detalle(texto + (' Ojo: %s.' % ', '.join(ojo) if ojo else ' Todo tranquilo.'))
    # corto (30-10): "El PC está bien: procesador al 12 %, memoria al 58 % y la gráfica a 55 grados."
    # o lo malo primero: "Ojo: al disco C le quedan solo 9 GB. Procesador al 12 % y memoria al 58 %."
    # (cada oración es una plantilla fija con solo números: así el japonés fijo la encuentra)
    malos = []
    if cpu >= 90:
        malos.append('Ojo: el procesador está al %d %%.' % round(cpu))
    if ram.percent >= 90:
        malos.append('Ojo: la memoria está al %d %%.' % round(ram.percent))
    if info and info['temp'] > maximo:
        malos.append('Ojo: la gráfica está caliente, a %d grados.' % info['temp'])
    if c and c[0] / GB < float(cfg.get('salud_c_min_gb', 15) or 15):
        malos.append('Ojo: al disco C le quedan solo %s.' % tam_corto(c[0]))
    if malos:
        if cpu < 90 and ram.percent < 90:
            malos.append('Procesador al %d %% y memoria al %d %%.' % (round(cpu), round(ram.percent)))
        elif cpu < 90:
            malos.append('El procesador va al %d %%.' % round(cpu))
        elif ram.percent < 90:
            malos.append('La memoria va al %d %%.' % round(ram.percent))
        return ' '.join(malos)
    if info:
        return 'El PC está bien: procesador al %d %%, memoria al %d %% y la gráfica a %d grados.' % (
            round(cpu), round(ram.percent), info['temp'])
    return 'El PC está bien: procesador al %d %% y memoria al %d %%.' % (round(cpu), round(ram.percent))


# ----------------------------------------------------------------- limpiar temporales
def temp_usuario():
    """La carpeta Temp del usuario (C:\\Users\\<yo>\\AppData\\Local\\Temp), aunque TEMP apunte a otro lado."""
    la = os.environ.get('LOCALAPPDATA') or os.path.join(os.path.expanduser('~'), 'AppData', 'Local')
    return os.path.join(la, 'Temp')


def _dentro(ruta, raiz):
    try:
        return os.path.commonpath([os.path.normcase(os.path.abspath(ruta)),
                                   os.path.normcase(os.path.abspath(raiz))]) == os.path.normcase(os.path.abspath(raiz))
    except ValueError:
        return False


def plan_limpieza(cfg=None, temp=None, tmp_claudia=None, ahora=None):
    """NO borra nada. -> {'bytes', 'archivos': [(ruta, mtime, tam)], 'carpetas': [(ruta, tam)], 'raices': [...],
 'por_lugar': {'temp': bytes, 'claudia': bytes}}"""
    cfg = cfg or {}
    ahora = time.time() if ahora is None else ahora
    temp = temp_usuario() if temp is None else temp
    tmp_claudia = os.path.join(BASE, 'tmp') if tmp_claudia is None else tmp_claudia
    dias_temp = float(cfg.get('salud_temp_dias', 2) or 2)
    archivos, carpetas, por = [], [], {'temp': 0, 'claudia': 0}
    # 1) %TEMP% del usuario: todo lo que tenga más de N días (es la carpeta de temporales de Windows)
    if os.path.isdir(temp) and not _dentro(temp, tmp_claudia):
        for raiz, dirs, nombres in os.walk(temp):
            dirs[:] = [d for d in dirs if not NUNCA.search(d) and not os.path.islink(os.path.join(raiz, d))]
            if NUNCA.search(os.path.relpath(raiz, temp)):
                continue
            for a in nombres:
                ruta = os.path.join(raiz, a)
                try:
                    st = os.stat(ruta)
                except OSError:
                    continue
                if ahora - st.st_mtime > dias_temp * 86400 and not NUNCA.search(a):
                    archivos.append((ruta, st.st_mtime, st.st_size))
                    por['temp'] += st.st_size
    # 2) tmp\ de Claudia: la misma regla de limpieza.py (sin borrar: solo se mide)
    if os.path.isdir(tmp_claudia):
        import limpieza
        solo = limpieza._solo_temporales()
        dias_carp = limpieza._dias_carpetas_tmp()
        permisos = os.path.normcase(os.path.join(tmp_claudia, 'permisos'))
        enteras = set()
        if dias_carp > 0:
            limite = ahora - dias_carp * 86400
            for nombre in os.listdir(tmp_claudia):
                ruta = os.path.join(tmp_claudia, nombre)
                if nombre.lower() == 'permisos' or not os.path.isdir(ruta) or os.path.islink(ruta) \
                        or NUNCA.search(nombre):
                    continue
                try:
                    reciente, total = os.path.getmtime(ruta), 0
                    for r, _d, arch in os.walk(ruta):
                        reciente = max(reciente, os.path.getmtime(r))
                        for a in arch:
                            st = os.stat(os.path.join(r, a))
                            reciente, total = max(reciente, st.st_mtime), total + st.st_size
                except OSError:
                    continue
                if reciente < limite:
                    carpetas.append((ruta, total))
                    enteras.add(os.path.normcase(ruta))
                    por['claudia'] += total
        for raiz, dirs, nombres in os.walk(tmp_claudia):
            if os.path.normcase(raiz) == permisos or os.path.normcase(raiz).startswith(permisos + os.sep):
                dirs[:] = []
                continue
            dirs[:] = [d for d in dirs if os.path.normcase(os.path.join(raiz, d)) not in enteras
                       and not NUNCA.search(d)]
            for a in nombres:
                if solo and limpieza._protegido(tmp_claudia, raiz, a):
                    continue
                ruta = os.path.join(raiz, a)
                try:
                    st = os.stat(ruta)
                except OSError:
                    continue
                if ahora - st.st_mtime > limpieza.HORA:
                    archivos.append((ruta, st.st_mtime, st.st_size))
                    por['claudia'] += st.st_size
    return {'bytes': por['temp'] + por['claudia'], 'archivos': archivos, 'carpetas': carpetas,
            'raices': [temp, tmp_claudia], 'por_lugar': por, 't': ahora}


def _permitido(ruta, raices):
    """Solo dentro de una de las carpetas del plan (nunca la carpeta misma), sin NVIDIA/Claude en el camino y nunca
 tmp\\permisos (la 2.ª raíz es el tmp\\ de Claudia)."""
    for i, r in enumerate(raices):
        if not _dentro(ruta, r):
            continue
        rel = os.path.relpath(os.path.abspath(ruta), os.path.abspath(r))
        if rel in ('.', '') or rel.startswith('..') or NUNCA.search(rel):
            return False
        if i == len(raices) - 1 and rel.split(os.sep)[0].lower() == 'permisos':
            return False
        return True
    return False


def limpiar(plan, borrar=None, borrar_carpeta=None):
    """Borra SOLO lo del plan, revisando de nuevo cada cosa (sigue dentro de su carpeta, no cambió desde que se midió,
 no es de NVIDIA/Claude). Lo que está en uso se salta. -> (bytes liberados, cuántos no se pudieron)."""
    borrar = borrar or os.remove
    borrar_carpeta = borrar_carpeta or (lambda r: shutil.rmtree(r, ignore_errors=True))
    raices = plan.get('raices') or []
    liberado, fallas = 0, 0
    for ruta, mtime, tamano in plan.get('archivos', []):
        try:
            if not _permitido(ruta, raices) or abs(os.path.getmtime(ruta) - mtime) > 1:
                continue
            borrar(ruta)
            liberado += tamano
        except OSError:
            fallas += 1
    for ruta, tamano in plan.get('carpetas', []):
        if not _permitido(ruta, raices) or not os.path.isdir(ruta):
            continue
        borrar_carpeta(ruta)
        if not os.path.exists(ruta):
            liberado += tamano
        else:
            fallas += 1
    return liberado, fallas


def pregunta_limpieza(plan):
    """Frase para preguntar (o decir que no hay nada). -> (texto, hay_que_preguntar)."""
    if plan['bytes'] < 10 * 2 ** 20:
        return 'Los temporales están limpios: solo hay %s para borrar, no vale la pena.' % tam(plan['bytes']), False
    por = plan['por_lugar']
    detalle = []
    if por['temp']:
        detalle.append('%s en los temporales de Windows' % tam(por['temp']))
    if por['claudia']:
        detalle.append('%s en mis temporales' % tam(por['claudia']))
    return ('Puedo liberar %s: %s. La papelera y la caché de NVIDIA no las toco. ¿Libero %s?'
            % (tam(plan['bytes']), ' y '.join(detalle), tam(plan['bytes'])), True)


# ----------------------------------------------------------------- preparar el PC para jugar
def preparar_juego(minimo_mb=300, maximo=3, grupos=None):
    """Lo que más memoria usa entre los programas con ventana que se pueden cerrar (las protecciones de tareas.py:
 nada de Windows, NVIDIA, Claudia, consolas, Brave, la música ni documentos sin guardar).
 -> {'texto', 'pendiente': datos para tareas.ejecutar} o {'texto'}"""
    import tareas
    if grupos is None:
        procs = tareas._procesos(memoria=True)
        grupos = tareas.programas(procs)
    candidatos = []
    for g in grupos.values():
        if (not g['ventanas'] or g['motivo'] or g['juego'] or g['docs'] or g['tipo'] == 'brave'
                or g['clave'] in tareas.MUSICA_APPS or g['clave'] in ('youtube music', 'carpetas', 'app youtube')
                or g['clave'] in tareas.TERMINALES or g['tipo'] == 'ventanas'):
            continue
        if g['mem'] >= minimo_mb * 2 ** 20:
            candidatos.append(g)
    candidatos.sort(key=lambda g: -g['mem'])
    candidatos = candidatos[:maximo]
    if not candidatos:
        return {'texto': 'Tu PC ya está liviano: no veo programas pesados que convenga cerrar.'}
    objetivos = [tareas._objetivo({'grupo': g, 'ventanas': None}) for g in candidatos]
    nombres = tareas._lista_hablada([o['nombre'] for o in objetivos])
    detalle = tareas._lista_hablada(['%s con %s' % (g['nombre'], tam(g['mem'])) for g in candidatos])
    tareas._registrar('pregunta', 'delicada', 'preparar para jugar: cerrar %s' % nombres)
    datos = {'accion': 'cerrar', 'objetivos': objetivos, 't': time.time()}
    return {'texto': 'Lo que más consume: %s. ¿Cierro %s?' % (detalle, nombres), 'pendiente': datos}


# ----------------------------------------------------------------- lo automático
class Vigilante:
    """Lo llama el planificador de claudia.py cada ~60 s con paso(libre). Revisa (cada uno a su ritmo) el espacio de C:,
 los eventos nuevos del disco 0 y la temperatura de la gráfica; avisa UNA vez por día por tipo. Si Claude está
 ocupada o hay un juego, el aviso espera (libre=False) y sale cuando se pueda."""
    CADA = {'gpu': 120.0, 'espacio': 600.0, 'eventos': 900.0}

    def __init__(self, cfg_get, log=print, ruta=ESTADO, gpu_fn=None, libres_fn=None, eventos_fn=None,
                 reloj=time.time, hoy=None):
        self.cfg = cfg_get
        self.log = log
        self.ruta = ruta
        self.gpu_fn = gpu_fn or leer_gpu
        self.libres_fn = libres_fn or (lambda: libres(('C:\\',)))
        self.eventos_fn = eventos_fn or (lambda: eventos_disco(7))
        self.reloj = reloj
        self.hoy = hoy or (lambda: time.strftime('%Y-%m-%d', time.localtime(self.reloj())))
        self.prox = {k: self.reloj() + 30.0 for k in self.CADA}      # nada en los primeros 30 s
        self.altas = 0
        self.pendientes = {}                                          # tipo -> texto
        self.estado = self._leer()

    def _leer(self):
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

    def _avisar(self, tipo, texto, registro):
        avisado = self.estado.setdefault('avisado', {})
        if avisado.get(tipo) == self.hoy():
            return
        avisado[tipo] = self.hoy()
        self._guardar()
        self.log('Salud PC: %s' % registro)
        self.pendientes[tipo] = texto

    def revisar(self):
        ahora = self.reloj()
        if ahora >= self.prox['espacio']:
            self.prox['espacio'] = ahora + self.CADA['espacio']
            c = self.libres_fn().get('C')
            minimo = float(self.cfg('salud_c_min_gb', 15) or 15)
            if c and c[0] / GB < minimo:
                self._avisar('espacio', 'Ojo: al disco C le quedan solo %s libres. Si quieres, dime "limpia los '
                             'temporales".' % tam(c[0]), 'C: con %s libres (menos de %g GB)' % (tam(c[0]), minimo))
        if ahora >= self.prox['eventos']:
            self.prox['eventos'] = ahora + self.CADA['eventos']
            evs = [e for e in self.eventos_fn() if del_disco0(e)]
            ultimo = self.estado.get('ultimo_evento')
            maximo = max([e['record'] for e in evs] or [0])
            if ultimo is None:                               # primera vez: lo de antes no es "nuevo"
                self.estado['ultimo_evento'] = maximo
                self._guardar()
                self.log('Salud PC: empiezo a vigilar el disco 0 (%d avisos en los últimos 7 días, ya conocidos)'
                         % len(evs))
            else:
                nuevos = [e for e in evs if e['record'] > int(ultimo)]
                if nuevos:
                    self.estado['ultimo_evento'] = maximo
                    self._guardar()
                    resumen = _resumen_eventos(nuevos)
                    self.log('Salud PC: eventos nuevos del disco 0: %s' % resumen)
                    self._avisar('eventos', 'Ojo: el disco de Windows anotó avisos nuevos: %s. Puede ser el comienzo '
                                 'de una falla: haz una copia de lo importante y revísalo con CrystalDiskInfo.' % resumen,
                                 'aviso de eventos del disco 0 (%s)' % resumen)
        if ahora >= self.prox['gpu'] and self.cfg('guardian_temperatura', False) is not True:
            # 27-11: con "guardian_temperatura": true el aviso de temperatura lo da guardian_rendimiento.py
            self.prox['gpu'] = ahora + self.CADA['gpu']
            info = self.gpu_fn()
            maximo = float(self.cfg('salud_gpu_max_c', 83) or 83)
            if info and info['temp'] > maximo:
                self.altas += 1
                if self.altas >= int(self.cfg('salud_gpu_lecturas', 3) or 3):
                    self._avisar('gpu', 'Ojo: la tarjeta gráfica lleva varios minutos sobre %g grados (ahora %d). '
                                 'Revisa que sus ventiladores giren y que no tenga polvo.' % (maximo, info['temp']),
                                 'gráfica a %d °C sostenido (más de %g)' % (info['temp'], maximo))
            else:
                self.altas = 0

    def paso(self, libre):
        """Revisa lo que toque y devuelve los avisos para decir YA (solo si libre)."""
        try:
            self.revisar()
        except Exception as e:
            self.log('Salud PC: no pude revisar (%s)' % str(e)[:120])
        if not libre or not self.pendientes:
            return []
        textos = list(self.pendientes.values())
        self.pendientes.clear()
        return textos


if __name__ == '__main__':
    import sys
    que = sys.argv[1] if len(sys.argv) > 1 else 'estado'
    print({'espacio': espacio, 'disco': disco, 'gpu': gpu, 'estado': estado}.get(que, estado)())
