"""Traduce al japonés las frases fijas en español que dice Claude cuando habla en japonés (27-10).

Las respuestas de Claude ya vienen "japonés｜español"; las de los comandos locales (pc.py, Brave, música, tareas...)
son frases fijas en español. Este módulo las traduce con el servicio gratuito de Google Translate (sin cuenta) y
guarda cada traducción en memoria\\traducciones_ja.json para no volver a pedirla.

 traducir(texto) -> japonés, o '' si falló (entonces se dice el español, como antes)

- Tope de espera: TIMEOUT (2,5 s). Tras FALLOS_PAUSA (3) fallos seguidos no lo intenta durante PAUSA_S (5 min).
- Caché con tope MAX_ENTRADAS (2000; se van las más antiguas), escritura segura (lock + archivo temporal en tmp\\).
- Servicios de respaldo (27-10, respaldos\\traducir_ja_antes_respaldo_traduccion_20261027.py): Google "gtx" empezó a
 dar HTTP 429 ("Sorry...", límite de pedidos). _pedir prueba en orden SERVICIOS = gtx -> clients5 (Google,
 client=dict-chrome-ex) -> MyMemory (cuota diaria gratis), todo dentro del MISMO TIMEOUT, escalonado: si uno falla
 se pasa al siguiente enseguida, y si no contestó en ESCALON_S (0,8 s) se lanza también el siguiente; gana la primera
 respuesta con japonés (conexión reutilizada por servicio: la 2.ª frase no repite el saludo HTTPS). Un servicio que falla (429, cuota, error de red) queda en enfriamiento
 (ENFRIAR_429_S 10 min / ENFRIAR_ERROR_S 2 min) y se salta sin gastar tiempo. La pausa global de 5 min solo corre
 cuando fallan todos. ultimo_servicio dice cuál tradujo (para claudia.log).
- Confirmaciones en japonés (27-10 tarde, respaldos\\traducir_ja_antes_confirmar_ja_20261027.py): las preguntas de
 sí/no y las del guardia ahora también se traducen. FIJAS = japonés escrito a mano para las frases fijas del guardia
 y las preguntas cortas más comunes (sin internet). La palabra "confirmo" (la que el usuario debe decir, en
 español) nunca se traduce: queda como 「コンフィルモ」 (así suena en español) y, si el traductor la perdió, se agrega
 "スペイン語で「コンフィルモ」って言ってね". Los nombres propios (entre comillas o con mayúscula a mitad de frase:
 canciones, canales, contactos) se mandan como [1], [2]... y se reponen tal cual; si el traductor rompe una marca, se
 traduce la frase sin marcas. Las preguntas (con "?") tienen más tiempo: TIMEOUT_PREGUNTA (5 s). ultimo_error
 dice por qué falló (para claudia.log).
- Japonés fijo (29-10, respaldos\\traducir_ja_antes_ja_fijas_20261029.py): las frases locales de Claude están escritas
 UNA vez en japonés en traducciones_ja_fijas.json (las genera/lista herramientas\\generar_frases_ja.py). traducir()
 las busca ANTES de cualquier servicio: 1) frase exacta, 2) plantilla ("Te pongo en YouTube: {0}." -> se rellena
 con lo capturado: canciones y nombres tal cual, días/meses/horas/duraciones pasados a japonés con VALORES_JA, y un
 dato que es otra frase fija se traduce también), 3) frase de varias oraciones con TODAS sus oraciones fijas.
 ultimo_origen = 'fijo' y ultimo_tipo = 'exacta' | 'plantilla' | 'oraciones'. Si un dato es una frase en español
 sin traducción fija ("la calculadora"), primero se prueba el traductor (frase entera) y, si falla, se usa la
 plantilla con ese dato en español. Sin coincidencia: caché y traductores en vivo, como antes. Claude: la
 versión "dr" de la frase si existe (si no, la de Claude).
- Resúmenes largos en japonés casual (02-12, respaldos `_antes_ja_largos_20261202`; historial "Resúmenes largos en
 japonés casual (02-12)"):
 1) Datos con tipo en las plantillas: "{1:reuniones}", "{0:encargos}", "{1:mensajes}", "{0:dur}", "{0:n}",
 "{0:hora}", "{0:horas_proyecto}" (TIPOS): cada lista se parte en sus piezas y cada pieza se arma en japonés
 (horas en japonés, títulos y proyectos tal cual entre 「」). Si una pieza no calza, la plantilla no sirve.
 2) Versión por personaje en el archivo: "dr" Claude, "al" Claude, "sh" Claude, "te" Claude (si no, la de Claude).
 3) Frases de varias oraciones con ALGUNA fija: cada oración por separado (fija, o el traductor solo para las que
 faltan, a la vez), en vez de mandar todo el texto al traductor. También cuando un nombre al final se traga la
 oración siguiente.
 4) Lo que llega del traductor (y de la caché) pasa por estilo(): です/ます -> casual de Claude y Claude, ですわ de
 Claude, でありんす de Claude; Claude queda con keigo (es su forma de hablar). ESTILO_LOCAL = False lo apaga.
 5) Mensajes: lo que te piden ("te pide Revisar el informe") va solo eso al traductor; quién y el asunto, tal cual.
"""
import json
import os
import queue
import re
import tempfile
import threading
import time

try:
    import motor_ia                        # 11-12: primero OpenCode (mismo modelo de la charla); internet queda de respaldo
except Exception:
    motor_ia = None

BASE = os.path.dirname(os.path.abspath(__file__))
RUTA = os.path.join(BASE, 'memoria', 'traducciones_ja.json')
TMP = os.path.join(BASE, 'tmp')
URL = 'https://translate.googleapis.com/translate_a/single'
URL_CLIENTS5 = 'https://clients5.google.com/translate_a/t'            # 27-10: respaldo 1
URL_MYMEMORY = 'https://api.mymemory.translated.net/get'              # 27-10: respaldo 2 (cuota diaria gratis)
TIMEOUT = 2.5                 # tope TOTAL por frase (todos los servicios juntos)
ENFRIAR_429_S = 600           # 27-10: servicio con 429 / cuota acabada: no se le pide nada en 10 min
ENFRIAR_ERROR_S = 120         # 27-10: otro error (red, 5xx, respuesta rara): 2 min
MIN_INTENTO_S = 0.15          # con menos tiempo que esto ya no vale la pena probar otro servicio
ESCALON_S = 0.5               # 27-10: si el servicio no contestó en 0,8 s se lanza también el siguiente
MYMEMORY_MAX_BYTES = 500      # MyMemory no acepta textos más largos
MAX_ENTRADAS = 2000
FALLOS_PAUSA = 3
PAUSA_S = 300
MAX_LARGO = 1000              # frases más largas no se traducen (no son respuestas cortas)
TIMEOUT_LARGA_MAX = 6.0       # 11-11: tope para frases largas (+1 s cada 50 letras sobre 2,5 s)
TIMEOUT_PREGUNTA = 5.0        # 27-10 tarde: preguntas (confirmaciones): más tiempo, importa que se entiendan

# 27-10 tarde: "confirmo" se dice siempre en español (si_no.py / guardia.tipo_respuesta lo entienden así)
CONFIRMO_JA = '「コンフィルモ」'
AVISO_CONFIRMO_JA = 'スペイン語で「コンフィルモ」って言ってね。'
_CONFIRMO = re.compile(r'\bconfirmo\b', re.I)
# frases fijas (guardia.Confirmador y preguntas cortas comunes): japonés a mano, sin internet
FIJAS = {
    'Esto no se puede deshacer. ¿Confirmas?': 'これは取り消せないよ。本当にやるなら、' + AVISO_CONFIRMO_JA,
    'Para hacerlo tienes que decir: confirmo.': 'やるなら、' + AVISO_CONFIRMO_JA,
    'Ok, no lo hago.': 'わかった、やめておくね。',
    'Como no respondiste, no lo hice.': '返事がなかったから、やめておいたよ。',
    '¿Lo envío?': '送っていい？',
    '¿Lo cierro?': '閉じていい？',
    '¿Lo cierro del todo?': '完全に閉じていい？',
    '¿Lo fuerzo?': '強制的に閉じていい？',
    '¿Lo dejo así?': 'このままにしておく？',
    '¿A cuál voy?': 'どれに行く？',
    '¿Sí?': 'うん？',
}

# --- Japonés fijo (29-10) ---
RUTA_FIJAS = os.path.join(BASE, 'traducciones_ja_fijas.json')
REVISAR_FIJAS_S = 5.0         # cada cuánto se mira si el archivo cambió (se recarga solo, sin reiniciar)
_DIAS_JA = {'lunes': '月曜日', 'martes': '火曜日', 'miércoles': '水曜日', 'miercoles': '水曜日', 'jueves': '木曜日',
            'viernes': '金曜日', 'sábado': '土曜日', 'sabado': '土曜日', 'domingo': '日曜日'}
_MESES_JA = {m: '%d月' % (i + 1) for i, m in enumerate(
    ('enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre',
     'noviembre', 'diciembre'))}
# datos sueltos que se pasan a japonés al rellenar una plantilla (en minúscula, sin el punto final)
VALORES_JA = dict(_DIAS_JA, **_MESES_JA, **{
    'hoy': '今日', 'mañana': '明日', 'ayer': '昨日', 'pasado mañana': '明後日', 'cuando despiertes': '起きたら',
    'esta noche': '今夜', 'esta tarde': '今日の午後', 'esta mañana': '今朝',
    'la pantalla 1': '画面1', 'la pantalla 2': '画面2', 'la pantalla principal': 'メイン画面',
    'la segunda pantalla': '二つ目の画面', 'la otra pantalla': 'もうひとつの画面',
    'normal': '普通', 'tsundere': 'ツンデレ', 'yandere': 'ヤンデレ', 'brujita': '魔女っ子', 'sensei': '先生',
    'conversar': '会話', 'consulta': '相談', 'control total': 'フルコントロール',
    'activada': 'オン', 'desactivada': 'オフ', 'encendida': 'オン', 'apagada': 'オフ',
    'bien': '順調', 'lento': '遅め', 'muy lento': 'とても遅め', 'rápido': '速め',
    # pc.MODOS_PANTALLA
    'solo la pantalla principal': 'メイン画面だけ', 'las pantallas duplicadas': '画面を複製',
    'las dos pantallas extendidas': '二つの画面を拡張', 'solo la segunda pantalla': '二つ目の画面だけ',
    'en la segunda pantalla': '二つ目の画面で', 'en la pantalla principal': 'メイン画面で', 'principal': 'メイン',
    'el video': '動画', 'la canción': '歌', 'la música': '音楽',
    # materias de sensei (30-10 tarde, sensei.NOMBRE_MATERIA)
    'inglés': '英語', 'japonés': '日本語', 'python': 'Python', 'informática': 'コンピューター',
    'otros temas': 'いろんなテーマ',
    # 02-12 (_antes_trad_20261202): personalidades que faltaban ("Sigo en modo mayordoma") y modos/plazos del aire
    # ("Aire en frío a 22 grados", "Listo, apago el aire en media hora")
    'mayordoma': 'メイド', 'kuudere': 'クーデレ', 'genki': '元気',
    'frío': '冷房', 'frio': '冷房', 'calor': '暖房', 'ventilador': '送風', 'automático': '自動',
    'deshumidificar': '除湿', 'media hora': '30分', 'una hora': '1時間', 'una hora y media': '1時間半',
    # 02-12 (_antes_ja_largos): cielo del clima (clima.CODIGOS) y "cuándo" de las horas trabajadas (horas.rango)
    'despejado': '晴れ', 'mayormente despejado': 'ほぼ晴れ', 'parcialmente nublado': '晴れ時々曇り', 'nublado': '曇り',
    'con neblina': '霧', 'con llovizna débil': '弱い霧雨', 'con llovizna': '霧雨', 'con llovizna fuerte': '強い霧雨',
    'con lluvia débil': '小雨', 'con lluvia': '雨', 'con lluvia fuerte': '大雨', 'con lluvia helada': '冷たい雨',
    'con nieve débil': '小雪', 'con nieve': '雪', 'con nieve fuerte': '大雪', 'con granizo fino': 'あられ',
    'con chubascos': 'にわか雨', 'con chubascos fuertes': '強いにわか雨', 'con tormenta': '雷雨',
    'con tormenta y granizo': 'ひょうまじりの雷雨', 'variable': '変わりやすい天気',
    'esta semana': '今週', 'la semana pasada': '先週', 'este mes': '今月', 'el mes pasado': '先月',
    'para hoy': '今日', 'para mañana': '明日', 'para pasado mañana': '明後日', 'la próxima semana': '来週',
    'pendientes': 'これから',                                          # encargos.NOMBRE_RANGO
    'según reuniones': 'Reunionesによると', 'según chat': 'Chatによると', 'según el resumen de almacenamiento': 'Almacenamientoの議事録によると',
    'según el resumen': '議事録によると',                                 # preparar_reunion (reunión anterior)
})
# datos con forma fija ("el video de Kick" -> "Kickの動画")
VALORES_RE = ((re.compile(r'el video de (.+)', re.I), r'\1の動画'),
              (re.compile(r'en la pantalla (\d)', re.I), r'画面\1で'))
_UNIDADES = ((r'(\d+)\s*horas?', r'\1時間'), (r'(\d+)\s*minutos?', r'\1分'), (r'(\d+)\s*segundos?', r'\1秒'),
             (r'(\d+)\s*d[ií]as?', r'\1日'), (r'(\d+(?:[.,]\d+)?)\s*(?:%|por ciento)', r'\1パーセント'),
             (r'(\d+(?:[.,]\d+)?)\s*(GB|MB|KB)\b', r'\1\2'), (r'(\d+)\s*grados?', r'\1度'))
_STOP = set('de la el los las y en con del un una que por para al se lo le su sus mi tu no es está muy más'.split())
MAX_ESPANOL_FIJO = 0.5        # plantilla con un dato en español: se usa (si el traductor falla) solo si ese dato es
                              # a lo más la mitad de las letras de la frase
_fijas = None                 # (exactas {texto: entrada}, plantillas [(regex, entrada)], mtime)
_fijas_revisado = 0.0
ultimo_tipo = ''              # 'exacta' | 'plantilla' | 'oraciones' (cuando ultimo_origen == 'fijo')

_lock = threading.Lock()
_cache = None                 # dict español -> japonés (orden = uso; las primeras son las más antiguas)
_fallos = 0
_pausa_hasta = 0.0
ultimo_origen = ''            # 'cache' | 'red' | 'pausa' | 'error' (para el registro y las pruebas)
ultimo_servicio = ''          # 27-10: 'gtx' | 'clients5' | 'mymemory' (quién tradujo la última vez por internet)
_enfriar_hasta = {}           # 27-10: servicio -> hora hasta la que se salta
ultimo_error = ''             # 27-10 tarde: por qué falló la última traducción (para claudia.log)


def _tiene_japones(t):
    return any('぀' <= c <= 'ヿ' or '㐀' <= c <= '鿿' or 'ｦ' <= c <= 'ﾟ' for c in t or '')


def _cargar():
    global _cache
    if _cache is None:
        try:
            with open(RUTA, encoding='utf-8') as f:
                d = json.load(f)
            _cache = {str(k): str(v) for k, v in d.items() if k and v} if isinstance(d, dict) else {}
        except Exception:
            _cache = {}
    return _cache


def _guardar():
    """Escribe la caché completa (llamar con _lock tomado)."""
    try:
        os.makedirs(os.path.dirname(RUTA), exist_ok=True)
        os.makedirs(TMP, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix='traducciones_ja_', suffix='.json', dir=TMP)
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                json.dump(_cache, f, ensure_ascii=False, indent=0)
            os.replace(tmp, RUTA)
        except Exception:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
    except Exception:
        pass                  # sin caché en disco igual sirve (queda en memoria)


class Limite(Exception):
    """27-10: el servicio dijo "demasiados pedidos" (HTTP 429) o se acabó su cuota: enfriamiento largo."""


_sesiones = {}                # 27-10: una conexión por servicio (pueden correr a la vez en hilos distintos)


def _get(url, params, timeout):
    s = _sesiones.get(url)
    if s is None:
        import requests
        s = _sesiones[url] = requests.Session()
    r = s.get(url, params=params, timeout=timeout, headers={'User-Agent': 'Mozilla/5.0'})
    if r.status_code == 429:
        raise Limite('HTTP 429')
    r.raise_for_status()
    return r.json()


def _pedir_gtx(texto, timeout):
    """Google Translate client=gtx (el de siempre)."""
    datos = _get(URL, {'client': 'gtx', 'sl': 'es', 'tl': 'ja', 'dt': 't', 'q': texto}, timeout)
    return ''.join(seg[0] for seg in (datos[0] or []) if seg and seg[0]).strip()


def _pedir_clients5(texto, timeout):
    """27-10: Google client=dict-chrome-ex. Responde una lista JSON: ["japonés"] (o [["japonés", "es"]] con sl=auto)."""
    datos = _get(URL_CLIENTS5, {'client': 'dict-chrome-ex', 'sl': 'es', 'tl': 'ja', 'q': texto}, timeout)
    partes = []
    for p in datos if isinstance(datos, list) else []:
        if isinstance(p, list):
            p = p[0] if p else ''
        if isinstance(p, str):
            partes.append(p)
    return ''.join(partes).strip()


def _pedir_mymemory(texto, timeout):
    """27-10: MyMemory (cuota diaria gratis). Los errores pueden venir con HTTP 200: se revisan quotaFinished,
 responseStatus y los avisos en mayúsculas ("MYMEMORY WARNING: ...")."""
    if len(texto.encode('utf-8')) > MYMEMORY_MAX_BYTES:
        return ''                                     # muy larga para MyMemory: no es falla del servicio
    datos = _get(URL_MYMEMORY, {'q': texto, 'langpair': 'es|ja'}, timeout)
    if not isinstance(datos, dict):
        raise ValueError('MyMemory: respuesta rara')
    estado = str(datos.get('responseStatus', 200))
    ja = str((datos.get('responseData') or {}).get('translatedText') or '').strip()
    if datos.get('quotaFinished') or estado in ('429', '403') or 'MYMEMORY WARNING' in ja.upper():
        raise Limite('MyMemory: cuota acabada (%s)' % estado)
    if estado != '200':
        raise ValueError('MyMemory: estado %s' % estado)
    return ja


# 27-10: orden de prueba. Para cambiar el orden o sumar otro servicio basta tocar esta lista.
SERVICIOS = [('gtx', _pedir_gtx), ('clients5', _pedir_clients5), ('mymemory', _pedir_mymemory)]


def _es_espera(e):
    """Se acabó el tiempo (no es culpa del servicio: clients5 y MyMemory tardan 0,5-2 s): no se enfría."""
    return isinstance(e, TimeoutError) or 'Timeout' in type(e).__name__


def _pedir(texto, timeout):
    """Español -> japonés con SERVICIOS en orden, todo dentro de un solo tope "timeout" (27-10). Escalonado: se
 pregunta al primero; si falla se pasa al siguiente enseguida, y si no contestó en ESCALON_S se lanza TAMBIÉN el
 siguiente (sin cortar el anterior). Gana la primera respuesta con japonés. Medido el 27-10: clients5 tarda
 0,8-2,1 s y MyMemory 0,5-1,8 s, así que repartir 2,5 s en turnos fijos no alcanzaba. Devuelve el japonés (y deja
 en ultimo_servicio quién tradujo) o lanza una excepción si fallaron todos o se acabó el tiempo."""
    global ultimo_servicio
    fin = time.time() + timeout
    activos = [(n, f) for n, f in SERVICIOS if _enfriar_hasta.get(n, 0) <= time.time()]
    if not activos:
        raise RuntimeError('todos los servicios de traducción están en enfriamiento')
    try:
        import requests       # noqa: F401 (se importa aquí, no dentro del tiempo del primer hilo)
    except Exception:
        pass
    resultados = queue.Queue()

    def trabajar(nombre, funcion):
        try:
            ja = funcion(texto, max(0.05, fin - time.time()))
        except Limite as e:
            _enfriar_hasta[nombre] = time.time() + ENFRIAR_429_S
            resultados.put((nombre, '', e))
            return
        except Exception as e:
            if not _es_espera(e):
                _enfriar_hasta[nombre] = time.time() + ENFRIAR_ERROR_S
            resultados.put((nombre, '', e))
            return
        if _tiene_japones(ja):
            resultados.put((nombre, ja, None))
        else:                                         # rara pero sin enfriar: sigue el próximo
            resultados.put((nombre, '', ValueError('%s: la respuesta no trae japonés' % nombre)))

    i, pendientes, proximo, error = 0, 0, 0.0, None
    while True:
        ahora = time.time()
        if ahora >= fin:
            break
        puede = i < len(activos) and fin - ahora >= MIN_INTENTO_S
        if puede and (pendientes == 0 or ahora >= proximo):
            threading.Thread(target=trabajar, args=activos[i], daemon=True,
                             name='traducir_%s' % activos[i][0]).start()
            i, pendientes, proximo = i + 1, pendientes + 1, ahora + ESCALON_S
            continue
        if pendientes == 0:
            break
        espera = (min(fin, proximo) if puede else fin) - ahora
        try:
            nombre, ja, e = resultados.get(timeout=max(0.001, espera))
        except queue.Empty:
            continue
        pendientes -= 1
        if ja:
            _enfriar_hasta.pop(nombre, None)
            ultimo_servicio = nombre
            return ja
        error = e
    raise error if error is not None and pendientes == 0 else TimeoutError('traducción: se acabó el tiempo')


# --- nombres propios y "confirmo" protegidos (27-10 tarde) ---
_COMILLAS = re.compile(r'"([^"\n]{1,80})"|“([^”\n]{1,80})”|«([^»\n]{1,80})»|\'([^\'\n]{2,80})\'')
_PALABRA = r"\(?[A-ZÁÉÍÓÚÑÜ0-9][\w'’&$+\-]*(?:[.!][\w'’&$+\-]+)*\)?"
_SECUENCIA = re.compile(r"(?<![\w\[])" + _PALABRA + r"(?:[ \t]+" + _PALABRA + r")*")
_INICIO_ORACION = re.compile(r'(^|[.!?¡¿:…\n]\s*|[¿¡]\s*)$')
_MARCA = re.compile(r'\[\s*(\d{1,2})\s*\]')
SI_JA, NO_JA = '「シ」', '「ノ」'
_DI_SI = re.compile(r'\b((?:di|dime|dices|decir|responde|resp[oó]ndeme|contesta|cont[eé]stame)\s+)s(?:í|i(?=\s+o\s+no\b))\b'
                    r'(\s+o\s+)?(?(2)no\b)', re.I)


# 03-12 (_antes_japones_resumenes): palabras que el traductor web pasa mal porque traduce por el inglés: "resumen" (de una
# reunión) = "minutes" -> 「分」 (minutos) o 「時間」 ("Hoy realicé 4 resumenes" salió 「今日は 4 分を作成し」). Van con su
# japonés fijo como marca protegida (igual que los nombres); con número delante, con contador: 「4件の議事録」.
_NUM_PALABRA = {'un': 1, 'una': 1, 'dos': 2, 'tres': 3, 'cuatro': 4, 'cinco': 5, 'seis': 6, 'siete': 7, 'ocho': 8,
                'nueve': 9, 'diez': 10}
_GLOSARIO = (
    (re.compile(r'(?<![\w\[])(?:(\d+|un|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez)\s+)?'
                r'(?:resumenes?|minutas?)\b', re.I), '議事録', '件の'),
)


def _glosario_ja(m, ja, contador):
    n = m.group(1)
    if not n:
        return ja
    n = n.lower()
    return '%s%s%s' % (n if n.isdigit() else _NUM_PALABRA[n], contador, ja)


def con_glosario(texto):
    """El texto con las palabras del glosario ya en japonés, en línea (para el 2.º intento sin marcas)."""
    for rx, ja, contador in _GLOSARIO:
        texto = rx.sub(lambda m: _glosario_ja(m, ja, contador), texto)
    return texto


def glosario_ok(texto, ja):
    """False si el español trae una palabra del glosario y el japonés no trae su traducción (p. ej. una traducción
 vieja de la caché con 「分」 por "resumenes"): esa no se usa."""
    return all(not rx.search(texto or '') or j in (ja or '') for rx, j, _c in _GLOSARIO)


def proteger(texto):
    """(texto con [1], [2]... en vez de los nombres propios y "confirmo", {n: lo que va de vuelta}). Nombre propio =
 lo que va entre comillas, o palabras seguidas con mayúscula (o letras+números) que no empiezan la oración y
 tienen al menos una mayúscula ("Dale Zelda Dale (Full Song)", "Ganon Rosario", "Expedition 33")."""
    mapa = {}

    def marca(valor):
        n = len(mapa) + 1
        mapa[n] = valor
        return '[%d]' % n

    t = _CONFIRMO.sub(lambda m: marca(CONFIRMO_JA), texto)
    # "di sí" / "responde sí o no": el "sí" (y el "no") que el usuario dice, en español (si no, sale 「はい」)
    t = _DI_SI.sub(lambda m: m.group(1) + marca(SI_JA) + (m.group(2) + marca(NO_JA) if m.group(2) else ''), t)

    def comillas(m):
        nombre = next(g for g in m.groups() if g is not None).strip()
        return marca(nombre) if nombre else m.group(0)
    t = _COMILLAS.sub(comillas, t)
    for rx, ja, contador in _GLOSARIO:               # 03-12: "4 resumenes" -> [n] = 「4件の議事録」 (no 「4分」)
        t = rx.sub(lambda m, ja=ja, c=contador: marca(_glosario_ja(m, ja, c)), t)

    def secuencia(m):
        s = m.group(0)
        palabras = s.split()
        if _INICIO_ORACION.search(t[:m.start()]):
            palabras = palabras[1:]                  # la 1.ª palabra de la oración va con mayúscula igual
            if not palabras:
                return s
            prefijo = s[:len(s) - len(' '.join(palabras))]
        else:
            prefijo = ''
        nombre = ' '.join(palabras)
        if not re.search(r'[A-ZÁÉÍÓÚÑÜ]', nombre) or len(mapa) >= 6:
            return s
        return prefijo + marca(nombre)
    t = _SECUENCIA.sub(secuencia, t)
    return t, mapa


def reponer(ja, mapa):
    """Pone de vuelta los nombres en la traducción; None si el traductor perdió, repitió o inventó una marca."""
    vistas = [int(x) for x in _MARCA.findall(ja)]
    if sorted(vistas) != sorted(mapa):
        return None
    out = _MARCA.sub(lambda m: mapa[int(m.group(1))], ja)
    for fija in (CONFIRMO_JA, SI_JA, NO_JA):          # sin comillas dobles si el traductor ya puso 「」
        out = re.sub(r'「*\s*' + re.escape(fija) + r'\s*」*', fija, out)
    return out


def asegurar_confirmo(texto, ja):
    """Si el español pide decir "confirmo" y el japonés no lo trae, se agrega el aviso fijo."""
    if ja and _CONFIRMO.search(texto or '') and 'コンフィルモ' not in ja:
        ja = ja.rstrip() + ('' if ja.rstrip().endswith(('。', '？', '！', '?', '!')) else '。') + AVISO_CONFIRMO_JA
    return ja


def _pedir_protegido(clave, timeout):
    """_pedir con los nombres y "confirmo" protegidos; si el traductor rompe las marcas, la frase sin marcas."""
    fin = time.time() + timeout
    t, mapa = proteger(clave)
    if mapa:
        ja = reponer(_pedir(t, timeout), mapa)
        if ja:
            return ja
        if fin - time.time() < MIN_INTENTO_S:
            raise TimeoutError('traducción: el traductor rompió las marcas y no quedó tiempo')
        # 03-12: sin marcas, pero con el glosario ya en japonés ("resumenes" -> 議事録, no 分)
        return asegurar_confirmo(clave, _pedir(con_glosario(clave), fin - time.time()))
    return _pedir(clave, timeout)


# --- Japonés fijo (29-10) ---
def _norm(t):
    """Para comparar: espacios simples, sin espacios ni puntos finales sueltos ("Listo." = "Listo")."""
    t = re.sub(r'\s+', ' ', str(t or '')).strip()
    return re.sub(r'(?<!\.)\.$', '', t).strip()


def _cargar_fijas():
    """(exactas, plantillas). Se recarga sola si traducciones_ja_fijas.json cambió (mirado cada REVISAR_FIJAS_S)."""
    global _fijas, _fijas_revisado
    ahora = time.time()
    if _fijas is not None and ahora - _fijas_revisado < REVISAR_FIJAS_S:
        return _fijas[0], _fijas[1]
    _fijas_revisado = ahora
    try:
        mt = os.path.getmtime(RUTA_FIJAS)
    except OSError:
        mt = None
    if _fijas is not None and _fijas[2] == mt:
        return _fijas[0], _fijas[1]
    exactas, plantillas = {}, []
    try:
        with open(RUTA_FIJAS, encoding='utf-8') as f:
            frases = (json.load(f) or {}).get('frases') or {}
    except Exception:
        frases = {}
    for es, v in frases.items():
        if isinstance(v, str):
            v = {'ja': v}
        if isinstance(v, dict) and v.get('ja_dato') and not v.get('ja'):
            # 02-12: plantilla de un dato (va dentro de otra frase): su japonés va en "ja_dato" para que un Claudia
            # con el código anterior (que no conoce "despues") la ignore en vez de usarla para la frase entera
            v = dict(v, ja=v['ja_dato'], despues=True)
        if not isinstance(v, dict) or not v.get('ja'):
            continue
        clave = _norm(es)
        if not _DATO.search(clave):
            exactas[clave] = v
            continue
        tipos = {m.group(1): m.group(2) for m in _DATO.finditer(clave) if m.group(2)}
        if any(t not in TIPOS for t in tipos.values()):
            continue                                  # 02-12: tipo desconocido (archivo más nuevo que el código)
        if tipos:
            v = dict(v, _tipos=tipos)
        fijo = _DATO.sub('', clave)
        if len(re.findall(r'[A-Za-zÁÉÍÓÚÜÑáéíóúüñ¿?¡!]', fijo)) < 6 and not tipos:
            continue                                  # casi sin texto fijo: calzaría con cualquier cosa
            # (02-12: con un dato con tipo sí: el tipo revisa el dato, ej. "{0}: {1:encargos}.")
        # un dato al final, tras el punto ("... pantalla {0}.{1}": {1} = aviso extra que a veces no viene)
        cola = re.search(r'([.!?]?)\{(\d+)\}$', clave)
        cuerpo = (clave[:cola.start()] if cola and cola.start() > 0 and (cola.group(1) or clave[cola.start() - 1] != '}')
                  else clave)
        partes, vistos = [], set()
        for trozo in re.split(r'(\{\d+(?::\w+)?\})', cuerpo):
            m = re.fullmatch(r'\{(\d+)(?::(\w+))?\}', trozo)
            if m and m.group(1) not in vistos and partes and partes[-1].startswith('(?P<g') and not m.group(2):
                # dos datos pegados ("Te pongo {0}{1}.": canción + ", de artista"): todo va en el primero
                vistos.add(m.group(1))
                partes.append('(?P<g%s>)' % m.group(1))
            elif m and m.group(1) not in vistos:
                vistos.add(m.group(1))
                partes.append('(?P<g%s>%s)' % (m.group(1), TIPOS[m.group(2)][0] if m.group(2) else '.+?'))
            elif m:
                partes.append('(?P=g%s)' % m.group(1))
            else:
                partes.append(re.escape(trozo))
        if cuerpo != clave and cola.group(2) not in vistos:
            vistos.add(cola.group(2))
            if cola.group(1) in ('?', '!'):          # "¿Cierro {0}?{1}": el "?" queda aunque no venga {1}
                partes.append(r'%s(?:\s*(?P<g%s>.+?))?' % (re.escape(cola.group(1)), cola.group(2)))
            else:                                     # el "." final lo quita _norm si no viene nada después
                partes.append(r'(?:%s\s*(?P<g%s>.+?))?' % (re.escape(cola.group(1)), cola.group(2)))
        elif cuerpo != clave:
            partes.append(re.escape(clave[cola.start():]))
        try:
            plantillas.append((re.compile(''.join(partes), re.S), v, len(fijo)))
        except re.error:
            continue
    # la más larga (más específica) primero. 02-12: "despues": true = plantilla de un dato que va DENTRO de otra
    # ("{0} vence hoy" dentro de "Te recuerdo: {0}."): solo se usa para rellenar un dato (nunca la frase entera, si no
    # su {0} se comería el envoltorio o varias oraciones) y se prueba al final
    # 02-12 (_antes_ja_largos): las de datos con tipo van antes (revisan su dato; si no calza se sigue con las demás)
    plantillas.sort(key=lambda x: (bool(x[1].get('despues')), not x[1].get('_tipos'), -x[2]))
    _fijas = (exactas, [(rx, v) for rx, v, _ in plantillas], mt)
    return exactas, _fijas[1]


CLAVE_PJ = {'claude': 'dr', 'claude': 'al', 'claude': 'sh', 'claude': 'te'}    # 02-12: versión por personaje


def _elegir(entrada, personaje):
    k = CLAVE_PJ.get(str(personaje or '').lower())
    if k and entrada.get(k):
        return entrada[k]
    return entrada['ja']


def _es_prosa(v):
    """True si el dato es una frase en español (no un nombre): "la calculadora", " en esta ventana"."""
    v = v.strip(' ,;:')
    palabras = re.findall(r'[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+', v)
    if not palabras or re.search(r'\w\.\w', v):
        return False                                  # sin letras, o un dominio ("es.pornhub.com")
    if re.match(r'[a-záéíóúñü]', v):
        return True
    if len(palabras) < 3:
        return False
    stop = [p for p in palabras if p.lower() in _STOP]
    # una oración ("Puede tener cosas sin guardar.", "Son las 3 de la tarde"); un título lleva pocas de estas
    return bool(stop) and (bool(re.search(r'[.!?]$', v)) or len(stop) >= 2)


_HORA = re.compile(r'(?:(son|es)\s+)?(?:a\s+)?(?:la una|las (\d{1,2}))(?::(\d{2}))?(?:\s+y\s+(cuarto|media|\d{1,2}))?'
                   r'(?:\s+(de la madrugada|de la mañana|de la tarde|de la noche|del mediodía))?', re.I)
_PARTE_DIA = {'de la madrugada': '夜中の', 'de la mañana': '午前', 'de la tarde': '午後', 'de la noche': '夜の',
              'del mediodía': '昼の'}


def _hora_ja(v):
    """"Son las 3 y media de la tarde" -> "今は午後3時半だよ。"; "las 7 y media" -> "7時半"; '' si no es una hora."""
    m = _HORA.fullmatch(v.strip().rstrip('.').strip())
    if not m:
        return ''
    verbo, h, mm, extra, parte = m.groups()
    h = int(h) if h else 1
    minutos = int(mm) if mm else (15 if extra == 'cuarto' else 30 if extra == 'media' else
                                  int(extra) if extra and extra.isdigit() else 0)
    if h > 24 or minutos > 59:
        return ''
    hora = '%s%d時%s' % (_PARTE_DIA.get((parte or '').lower(), ''), h,
                        '半' if minutos == 30 else '%d分' % minutos if minutos else '')
    return '今は%sだよ。' % hora if verbo else hora


_FECHA = re.compile(r'(?:(hoy|mañana|pasado mañana)\s*)?(?:(?:el\s+)?(lunes|martes|miércoles|miercoles|jueves|viernes|'
                    r'sábado|sabado|domingo)(?:\s+(\d{1,2})(?:\s+de\s+([a-z]+))?)?)?', re.I)


def _fecha_ja(v):
    """Calendario: "mañana viernes a las 15:30, en 20 minutos" -> "明日の金曜日15時30分（あと20分）";
 "El lunes 26 de octubre" -> "10月26日（月曜日）". '' si no es eso."""
    v = v.strip().rstrip('.').strip()
    resto = ''
    m = re.search(r',\s*en\s+(\d+|un)\s+minutos?$', v, re.I)
    if m:
        resto = '（あと%s分）' % ('1' if m.group(1).lower() == 'un' else m.group(1))
        v = v[:m.start()].strip()
    f = _FECHA.match(v)
    cuando, dia, num, mes = f.groups() if f else (None, None, None, None)
    if mes and mes.lower() not in _MESES_JA:
        return ''
    resto_hora = v[f.end():].strip() if f else v
    hora = _hora_ja(resto_hora) if resto_hora else ''
    if resto_hora and not hora:
        return ''
    if not (cuando or dia or hora):
        return ''
    fecha = VALORES_JA.get((cuando or '').lower(), '')
    if dia:
        d = _DIAS_JA[dia.lower()]
        if num:
            d = ('%s%s日（%s）' % (_MESES_JA[mes.lower()] if mes else '', num, d))
        fecha += ('の' if fecha else '') + d
    return fecha + hora + resto


# --- 02-12 (_antes_ja_largos): datos con tipo en las plantillas ("{2:reuniones}") ---
# Cada tipo: (regex del dato, función(valor, personaje, prof) -> (japonés, letras que quedan en español) o None si el
# dato no tiene esa forma: entonces la plantilla no calza y se prueba la siguiente).
_DATO = re.compile(r'\{(\d+)(?::(\w+))?\}')
TIPO_TRAGA = 'plantilla (un nombre se traga la oración siguiente)'
_tl = threading.local()       # .pend: trozos en español para el traductor (mensajes), mientras traducir() los junta
_HORA_TXT = r'(?:a la una|a las \d{1,2})(?::\d{2})?(?: y (?:media|cuarto))?'
_DUR_TXT = r'(?:\d+ horas?(?: y \d+ minutos?)?|\d+ minutos?|menos de un minuto)'
_FECHA_TXT = (r'(?:hoy|mañana|pasado mañana|ayer|(?:el )?(?:lunes|martes|miércoles|miercoles|jueves|viernes|sábado|'
              r'sabado|domingo) \d{1,2}(?: de [a-záéíóú]+)?(?: de \d{4})?)')
_MAS = re.compile(r'(?:y )?(\d+) más(?: después)?', re.I)


def _web_trozo(es):
    """Marca ⟦n⟧ para un trozo en español que va al traductor aparte (traducir() lo junta), o None si nadie junta
 (fija(), ja_local: entonces queda en español y cuenta como prosa)."""
    pend = getattr(_tl, 'pend', None)
    if pend is None:
        return None
    pend.append(es)
    return '⟦%d⟧' % (len(pend) - 1)


def _mas_ja(x):
    m = _MAS.fullmatch(x.strip().rstrip('.'))
    return ('ほか%s件' % m.group(1)) if m else ''


def _t_n(v, pj, prof):
    return v.strip(), 0


def _t_hora(v, pj, prof):
    h = _hora_ja(v)
    return (h, 0) if h else None


def _dur_ja(v):
    v = v.strip()
    if v == 'menos de un minuto':
        return '1分未満'
    m = re.fullmatch(r'(?:(\d+) horas?)?(?: y )?(?:(\d+) minutos?)?', v)
    if not m or not (m.group(1) or m.group(2)):
        return ''
    return ('%s時間' % m.group(1) if m.group(1) else '') + ('%s分' % m.group(2) if m.group(2) else '')


def _t_dur(v, pj, prof):
    d = _dur_ja(v)
    return (d, 0) if d else None


def _t_reuniones(v, pj, prof):
    """"a las 8 y media Revisión OG; a las 10 Daily; y 2 más" -> "8時半に「Revisión OG」、10時に「Daily」、ほか2件".
 Acepta "; ", ", " o " y " entre reuniones (calendario.resumen_hablado, rutina, versiones antiguas)."""
    trozos = re.split(r'(?:[;,]\s+(?:y\s+)?|\s+y\s+)(?=a la una\b|a las \d)|[;,]\s+(?=y \d+ más)', v.strip())
    out = []
    for x in trozos:
        x = x.strip()
        mas = _mas_ja(x)
        if mas:
            out.append(mas)
            continue
        m = re.fullmatch(r'(' + _HORA_TXT + r')\s+(.+)', x)
        h = _hora_ja(m.group(1)) if m else ''
        if not h:
            return None
        out.append('%sに「%s」' % (h, m.group(2).strip()))
    return '、'.join(out), 0


def _fecha_item_ja(f):
    f = f.strip()
    anio = re.search(r' de (\d{4})$', f)
    if anio:
        f = f[:anio.start()]
    ja = VALORES_JA.get(f.lower()) or _fecha_ja(f)
    return (('%s年' % anio.group(1) if anio else '') + ja) if ja else ''


_ITEM_ENCARGO = re.compile(r'(?P<nom>.+), (?P<f>' + _FECHA_TXT + r')(?: a las (?P<h>\d{1,2}(?::\d{2})?))?'
                           r'(?:, faltan (?P<d>\d+) días)?')
_ITEM_ESCALON = re.compile(r'(?P<nom>.+) \((?P<f>' + _FECHA_TXT + r')\), en (?P<d>\d+) días?')


def _t_encargos(v, pj, prof):
    """Lista de encargos (dia_a_dia.lista, encargos.lista_hablada, "Ojo, se acercan"): "Avance 1 de Proyecto Alfa, hoy;
 Informe 2 de Proyecto Beta (martes 1), en 3 días; y 2 más" -> "「Avance 1 de Proyecto Alfa」（今日）、「Informe 2 de Proyecto Beta」（1日（火曜日）、
 あと3日）、ほか2件". El nombre de la encargo y del proyecto va tal cual (nunca al traductor)."""
    out = []
    for x in re.split(r';\s+', v.strip()):
        x = x.strip()
        mas = _mas_ja(x)
        if mas:
            out.append(mas)
            continue
        m = _ITEM_ESCALON.fullmatch(x) or _ITEM_ENCARGO.fullmatch(x)
        f = _fecha_item_ja(m.group('f')) if m else ''
        if not f:
            return None
        h = m.groupdict().get('h')
        if h:
            f += _hora_ja('a las ' + h) or h
        d = m.group('d')
        out.append('「%s」（%s%s）' % (m.group('nom').strip(), f, ('、あと%s日' % d) if d else ''))
    return '、'.join(out), 0


_ITEM_MENSAJE = re.compile(r'(?P<quien>.+?), sobre (?P<tema>.+?)(?:, te pide (?P<pide>.+?))?'
                          r'(?:, (?P<f>(?:para|antes|hasta|el |la |hoy|ma[nñ]ana).*))?')


def _t_mensajes(v, pj, prof):
    """correos_resumen.frase: "una persona, sobre Plan X, te pide Revisar el plan; Ana, sobre Y" ->
 "una personaから「Plan X」：⟦0⟧。Anaから「Y」". Quién y el asunto quedan tal cual; lo que te piden va SOLO al traductor
 (⟦n⟧, ver _web_trozo); sin traductor queda en español (y cuenta como prosa)."""
    out, letras = [], 0
    for x in re.split(r';\s+', v.strip()):
        m = _ITEM_MENSAJE.fullmatch(x.strip())
        if not m:
            return None
        t = '%sから「%s」' % (m.group('quien').strip(), m.group('tema').strip())
        pide = ', '.join(p for p in (m.group('pide'), m.group('f')) if p)
        if pide:
            marca = _web_trozo(pide)
            if marca is None:
                letras += _letras(pide)
                marca = pide
            t += '：' + marca
        out.append(t)
    return '。'.join(out), letras


def _t_horas_proyecto(v, pj, prof):
    """horas.frase_semana: "sin proyecto 27 horas y 11 minutos, EMPRESA 3 horas y 4 minutos y Proyecto Alfa 56 minutos" ->
 "プロジェクトなしが27時間11分、EMPRESAが3時間4分、Proyecto Alfaが56分"."""
    rx = re.compile(r'\s*(?:,\s*|y\s+)?(?P<p>.+?)\s+(?P<d>' + _DUR_TXT + r')(?=\s*(?:,|$|y\s+\D))')
    out, i, v = [], 0, v.strip()
    while i < len(v):
        m = rx.match(v, i)
        if not m or m.end() == i:
            return None
        p = m.group('p').strip()
        out.append('%sが%s' % ('プロジェクトなし' if p.lower() == 'sin proyecto' else p, _dur_ja(m.group('d'))))
        i = m.end()
    return ('、'.join(out), 0) if out else None


def _t_fecha(v, pj, prof):
    f = _fecha_item_ja(v)
    return (f, 0) if f else None


_NO_PROYECTO = set('tienes tienen tengo para la el los las es son hay un una reunión reuniones encargo encargos próxima '
                   'ojo recuerda hoy mañana resumen'.split())


def _t_proyecto(v, pj, prof):
    """Nombre de un proyecto ("Proyecto Alfa", "Sistema de permisos Alfa"): corto, con mayúscula y sin palabras de frase."""
    v = v.strip()
    w = v.split()
    if not v or len(w) > 5 or not re.match(r'[A-ZÁÉÍÓÚÑ0-9]', v) or any(x.lower() in _NO_PROYECTO for x in w):
        return None
    return v, 0


def _t_web(v, pj, prof):
    """Texto libre (lo que quedó en una reunión): va solo ese trozo al traductor (⟦n⟧); sin traductor, en español."""
    v = v.strip()
    if not v:
        return None
    marca = _web_trozo(v)
    return (marca, 0) if marca else (v, _letras(v))


TIPOS = {
    'n': (r'\d+', _t_n),
    'hora': (_HORA_TXT, _t_hora),
    'fecha': (_FECHA_TXT, _t_fecha),
    'proyecto': (r'[^:;.]{1,60}', _t_proyecto),
    'web': (r'.+', _t_web),
    'dur': (_DUR_TXT, _t_dur),
    'reuniones': (r'.+', _t_reuniones),
    'encargos': (r'.+', _t_encargos),
    'mensajes': (r'.+', _t_mensajes),
    'horas_proyecto': (r'.+', _t_horas_proyecto),
}


def _valor_ja(v, personaje, prof, nombre=False):
    """(dato en japonés, ¿quedó en español?). nombre=True (plantilla de canciones, videos...): tal cual, salvo horas y
 fechas con números ("Poniendo Domingo." no pasa a 日曜日; "Tu próxima reunión es X, a las 15" sí)."""
    crudo = v
    v = v.strip()
    if not v:
        return crudo, False
    if nombre:
        if prof < 2 and len(v.split()) >= 3:          # "¿Cierro {0}?{1}": {1} = otra frase fija ("Puede tener...")
            ja, _tipo, prosa = _buscar_fija(v, personaje, prof + 1)
            if ja and not prosa:
                return ja, False
        return ((_hora_ja(v) or _fecha_ja(v) or crudo) if re.search(r'\d', v) else crudo), False
    base = v.rstrip('.').strip().lower()
    if base in VALORES_JA:
        return VALORES_JA[base], False
    hora = _hora_ja(v) or _fecha_ja(v)
    if hora:
        return hora, False
    for rx, rep in VALORES_RE:
        m = rx.fullmatch(v.rstrip('.').strip())
        if m:
            return m.expand(rep), False
    conv = v
    for patron, rep in _UNIDADES:
        conv = re.sub(patron, rep, conv, flags=re.I)
    if conv != v:
        conv = re.sub(r'(?<=[時間分秒日])\s*(?:y|,)\s*(?=\d)', '', conv)    # "2時間 y 10分" -> "2時間10分"
        if not re.search(r'[A-Za-záéíóúñ]{2,}', re.sub(r'GB|MB|KB', '', conv)):
            return conv, False
    if prof < 2 and len(v) > 3:
        ja, _tipo, prosa = _buscar_fija(v, personaje, prof + 1)
        if ja and not prosa:
            return ja, False
    return crudo, _es_prosa(v)


def _buscar_fija(texto, personaje=None, prof=0):
    """(japonés, tipo, prosa): la frase escrita en traducciones_ja_fijas.json (o FIJAS), o ('', '', 0).
 prosa > 0: calzó una plantilla pero algún dato quedó en español (fracción de las letras de la frase que
 quedarían en español; conviene probar antes el traductor)."""
    t = _norm(texto)
    if not t:
        return '', '', False
    exactas, plantillas = _cargar_fijas()
    k_pj = CLAVE_PJ.get(str(personaje or '').lower())
    if k_pj and t in exactas and exactas[t].get(k_pj):
        return exactas[t][k_pj], 'exacta', False      # Claude (y 02-12 los demás): su versión manda sobre FIJAS
    for k in (texto.strip(), t):
        if k in FIJAS:
            return FIJAS[k], 'exacta', False
    if t in exactas:
        return _elegir(exactas[t], personaje), 'exacta', False
    for rx, entrada in plantillas:
        if prof == 0 and entrada.get('despues'):
            continue                                  # 02-12: plantilla de un dato: solo dentro de otra (ver arriba)
        m = rx.fullmatch(t)
        if not m:
            continue
        ja, letras_es = _elegir(entrada, personaje), 0
        trago = False
        if prof == 0 and entrada.get('nombre') and any(
                re.search(r'[.!?…]\s+[¡¿A-ZÁÉÍÓÚÑ]', x or '') for x in m.groupdict().values()):
            # 02-12: un dato "nombre" se tragó la oración siguiente ("...en Paris. ¡Precio ideal!"): si separadas
            # por oraciones quedan todas en japonés, mandan ellas ("Mr. Brightside" no: "Mr." no es frase fija)
            o = _por_oraciones(t, personaje)
            if o[0] and not o[2]:
                return o
            trago = True               # 02-12 (_antes_ja_largos): traducir() prueba oración por oración (TIPO_TRAGA)
        valores, tipos, calza = {}, entrada.get('_tipos') or {}, True
        for nombre, valor in m.groupdict().items():
            if nombre[1:] in tipos:    # 02-12: dato con tipo (lista de reuniones, encargos, mensajes, duraciones...)
                r = TIPOS[tipos[nombre[1:]]][1](valor or '', personaje, prof)
                if r is None:
                    calza = False
                    break
                valores[nombre[1:]], le = r
                letras_es += le
                continue
            valores[nombre[1:]], p = _valor_ja(valor or '', personaje, prof, bool(entrada.get('nombre')))
            # "nombre": true = los datos son canciones, videos, programas... (se dicen tal cual, sin traductor)
            if p and not entrada.get('nombre'):
                letras_es += _letras(valor)
        if not calza:
            continue                   # el dato no tiene la forma de su tipo: esta plantilla no es
        ja = re.sub(r'\{(\d+)\}', lambda x: valores.get(x.group(1), ''), ja)
        # prosa = cuánto de la frase quedaría en español (0 = nada; 0,6 = 60 % de sus letras)
        prosa = (letras_es / max(1, _letras(t))) if letras_es else 0
        if trago and not prosa:
            return ja, TIPO_TRAGA, 0
        if prosa and prof == 0:
            # (30-10) una plantilla con {n} al final puede tragarse las oraciones siguientes ("Ojo: la memoria
            # está al {0} %." + "Ojo: al disco C..."): si separadas por oraciones quedan mejor, mandan ellas
            o = _por_oraciones(t, personaje)
            if o[0] and o[2] < prosa:
                return o
        return ja, 'plantilla', prosa
    if prof == 0:
        return _por_oraciones(t, personaje)
    return '', '', 0


def _por_oraciones(t, personaje):
    """Varias oraciones, todas fijas -> (japonés, 'oraciones', prosa) o ('', '', 0)."""
    oraciones = [x for x in re.split(r'(?<=[.!?…])\s+', t) if x.strip()]
    if len(oraciones) <= 1:
        return '', '', 0
    partes, letras_es = [], 0.0
    for o in oraciones:
        ja, _tipo, p = _buscar_fija(o, personaje, 1)
        if not ja:
            return '', '', 0
        partes.append(ja)
        letras_es += p * _letras(o)
    return ''.join(partes), 'oraciones', (letras_es / max(1, _letras(t))) if letras_es else 0


def _letras(t):
    return len(re.findall(r'[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]', t or ''))


# --- 02-12 (_antes_ja_largos): estilo de cada personaje para lo que viene del traductor web (o de su caché) ---
ESTILO_LOCAL = True           # False = el japonés del traductor queda como viene (con です/ます)
_KANJI = r'一-鿿々'
_FIN = r'(?=[。！？!?」』）)\n]|$)'              # fin de oración
_SIGUE = r'(?=[。！？!?」』）)\n、，]|$|よ|ね|か|けど|から|ので|し[、，])'
# ます-forma -> diccionario/pasado/negativo/volitivo (verbos godan por su última kana)
_U = dict(zip('きぎしちにびみりい', 'くぐすつぬぶむるう'))
_A = dict(zip('きぎしちにびみりい', 'かがさたなばまらわ'))
_O = dict(zip('きぎしちにびみりい', 'こごそとのぼもろお'))
_TA = {'き': 'いた', 'ぎ': 'いだ', 'し': 'した', 'ち': 'った', 'に': 'んだ', 'び': 'んだ', 'み': 'んだ', 'り': 'った',
       'い': 'った'}
_FILA_E = set('えけげせぜてでねへべぺめれじ')            # ichidan (食べ, 見せ, 感じ...)
_ICHI_PREV = {'き': '起生飽尽', 'ぎ': '過', 'ち': '落満', 'び': '浴伸延', 'み': '試', 'り': '借足下懲'}
_SU_PREV_KANA = set('ごことらやかばわろまさたな')          # 過ごし, 起こし, 落とし, 減らし, 冷やし, 動かし...
_SU_KANJI_SURU = set('愛察要関対課属接反略')              # 一字の漢字 + する


def _clase(w):
    """Clase del verbo cuya forma ます termina en w (hasta 4 letras antes de ます): ('ichi'|'godan'|'suru'|'kuru'|
 'iku'|'aru', raíz sin la última kana) o None si no se sabe (entonces no se toca)."""
    if not w:
        return None
    last, prev = w[-1], (w[-2] if len(w) > 1 else '')
    prev2 = w[-3] if len(w) > 2 else ''
    es_kanji = lambda c: bool(c) and bool(re.match('[%s]' % _KANJI, c))
    if w.endswith('でき'):
        return 'ichi', w
    if w.endswith('あり'):
        return 'aru', w[:-2]
    if last == '来':
        return 'kuru', w[:-1]
    if last == 'き' and prev in ('て', 'で'):
        return 'kuru', w[:-1]                         # してきます -> してくる
    if last == 'き' and prev == '行':
        return 'iku', w[:-2]
    if es_kanji(last):
        return 'ichi', w                              # 見ます, 出ます, 寝ます
    if last in _FILA_E:
        return 'ichi', w
    if last == 'し':
        if prev == 'ー' or not prev:
            return 'suru', w[:-1]
        if es_kanji(prev) and not es_kanji(prev2) and prev not in _SU_KANJI_SURU:
            return 'godan', w                         # 話し, 出し, 示し
        if prev in _SU_PREV_KANA and (es_kanji(prev2) or prev2 in _SU_PREV_KANA or prev2 in 'らやかばっ'):
            return 'godan', w                         # 過ごし, 落とし, 減らし, 冷やし
        return 'suru', w[:-1]                         # 確認し, チェックし, そうし
    if last == 'い':
        if not prev or prev in 'てでにがはもとをへ、':
            return 'ichi', w                          # います, にいます
        return 'godan', w                             # 会い, 使い, 思い, もらい
    if last == 'み' and prev in ('て', 'で'):
        return 'ichi', w                              # 開いてみます -> 開いてみる (みる)
    if last in _U:
        if prev in _ICHI_PREV.get(last, ''):
            return 'ichi', w
        return 'godan', w
    return None


def _conjugar(w, forma):
    c = _clase(w)
    if c is None:
        return None
    clase, raiz = c
    if clase == 'aru':
        return raiz + {'dic': 'ある', 'pas': 'あった', 'neg': 'ない', 'negp': 'なかった', 'vol': 'あろう'}[forma]
    if clase == 'ichi':
        return raiz + {'dic': 'る', 'pas': 'た', 'neg': 'ない', 'negp': 'なかった', 'vol': 'よう'}[forma]
    if clase == 'suru':
        return raiz + {'dic': 'する', 'pas': 'した', 'neg': 'しない', 'negp': 'しなかった', 'vol': 'しよう'}[forma]
    if clase == 'kuru':
        k = '来' if raiz.endswith('来') or w.endswith('来') else ''
        base = raiz if k else raiz
        if k:
            return base + {'dic': '来る', 'pas': '来た', 'neg': '来ない', 'negp': '来なかった', 'vol': '来よう'}[forma]
        return base + {'dic': 'くる', 'pas': 'きた', 'neg': 'こない', 'negp': 'こなかった', 'vol': 'こよう'}[forma]
    if clase == 'iku':
        return raiz + {'dic': '行く', 'pas': '行った', 'neg': '行かない', 'negp': '行かなかった', 'vol': '行こう'}[forma]
    r, k = w[:-1], w[-1]
    return r + {'dic': _U[k], 'pas': _TA[k], 'neg': _A[k] + 'ない', 'negp': _A[k] + 'なかった',
                'vol': _O[k] + 'う'}[forma]


_FORMAS_MASU = (('ませんでした', 'negp'), ('ません', 'neg'), ('ましょう', 'vol'), ('ました', 'pas'), ('ます', 'dic'))
_RX_MASU = re.compile(r'([぀-ゟ%sァ-ヿー]{1,4})(ませんでした|ません|ましょう|ました|ます)(?:(が(?=[、，])|か[、，]|か(?=[？?]))|%s)'
                      % (_KANJI, _SIGUE))
_CASUAL_FIJO = (
    (r'ありがとうございま(?:す|した)', 'ありがとう'), (r'おはようございます', 'おはよう'),
    (r'すみません[、，]?', 'ごめんね、'), (r'([てで])いただけますか(?=[？?])', r'\1もらえる'),
    (r'でしたか(?=[？?])', 'だった'), (r'でしたか[、，]', 'だった？'), (r'ですか[、，]', '？'),
    (r'おめでとうございます', 'おめでとう'), (r'でございます', 'です'), (r'ございません', 'ありません'),
    (r'ございます', 'あります'), (r'お願い(?:いた)?します', 'お願いね'), (r'(?:いた|致)しま(す|した|せん)', r'しま\1'),
    (r'お待ちください', '待っててね'), (r'ご覧ください', '見てね'), (r'ご([%s]{2,})ください' % _KANJI, r'\1してね'),
    (r'([てで])ください' + _SIGUE, r'\1ね'), (r'([てで])いただけますか', r'\1もらえる？'),
    (r'([てで])(?:い|お)ま(す|した|せん|せんでした)' + _SIGUE, lambda m: m.group(1) + {
        'す': 'る', 'した': 'た', 'せん': 'ない', 'せんでした': 'なかった'}[m.group(2)]),     # しています -> してる
    (r'では(?:ありません|ないです)でした', 'じゃなかった'), (r'では(?:ありません|ないです)', 'じゃない'),
    (r'じゃありません(でした)?', lambda m: 'じゃなかった' if m.group(1) else 'じゃない'),
    (r'でしょうか', 'かな'), (r'でしょう' + _FIN, 'だろうね'),
)


def _casual_trozo(t):
    for rx, rep in _CASUAL_FIJO:
        t = re.sub(rx, rep, t)

    def masu(m):
        w, suf, ga = m.group(1), m.group(2), m.group(3)
        if w.endswith('ま'):                           # ますます
            return m.group(0)
        nuevo = _conjugar(w, dict(_FORMAS_MASU)[suf])
        if nuevo is None:
            return m.group(0)
        resto = m.string[m.end():m.end() + 1]
        if ga == 'が':
            return nuevo + 'けど'                       # "ありますが、" -> "あるけど、"
        if ga and ga[0] == 'か':
            # "ありますか？" -> "ある？"; "検索しますか、それとも" -> "検索する？それとも"; "開きましょうか？" -> "開こうか？"
            return nuevo + ('か' if suf == 'ましょう' else '') + ('？' if len(ga) > 1 else '')
        if suf != 'ましょう' and (not resto or resto in '。\n！!'):
            return nuevo + 'よ'                         # "見つからなかったよ。"
        return nuevo
    t = _RX_MASU.sub(masu, t)
    # です / でした
    t = re.sub(r'ですので', 'だから', t)
    t = re.sub(r'ですか(?=[？?])', '', t)
    t = re.sub(r'ですか' + _FIN, '？', t)
    t = re.sub(r'でした' + _SIGUE, 'だった', t)

    def desu(m):
        antes, ga = m.group(1), m.group(2)
        despues = m.string[m.end():m.end() + 1]
        fin = 'けど' if ga else ('よ' if (not despues or despues in '。\n！!') else 'ね' if despues in '、，' else '')
        if antes in ('い', 'た'):
            return antes + fin                          # 高いです -> 高いよ / ないです -> ないよ
        return antes + 'だ' + fin                       # 32度です -> 32度だよ / なんです -> なんだよ
    return re.sub(r'(.)です(が(?=[、，]))?' + _SIGUE, desu, t)


def _claude_trozo(t):
    t = re.sub(r'(です|ます|ました|でした|ません)' + _FIN, r'\1わ', t)
    return re.sub(r'ください' + _FIN, 'くださいな', t)


def _claude_trozo(t):
    t = re.sub(r'ありません' + _FIN, 'ありんせん', t)
    t = re.sub(r'あります' + _FIN, 'ありんす', t)
    t = re.sub(r'でした' + _FIN, 'でありんした', t)
    return re.sub(r'です' + _FIN, 'でありんす', t)


def estilo(ja, personaje=None):
    """El japonés del traductor web con la forma de hablar del personaje (sin tocar lo que va entre 「」):
 Claude, Claude y los demás casual (です/ます -> だよ/る/た...), Claude ですわ, Claude でありんす, Claude tal cual
 (keigo). Solo cambia finales que reconoce; lo que no conoce lo deja como estaba."""
    if not ESTILO_LOCAL or not ja:
        return ja
    pj = str(personaje or 'claude').lower()
    if pj == 'claude':
        return ja
    fn = {'claude': _claude_trozo, 'claude': _claude_trozo}.get(pj, _casual_trozo)
    try:
        partes = re.split(r'(「[^」]*」)', ja)
        return ''.join(p if p.startswith('「') else fn(p) for p in partes)
    except Exception:
        return ja                                      # nunca dejar muda a Claude por el estilo


def fija(texto, personaje=None):
    """El japonés escrito para esta frase local ('' si no hay o si quedaría con un dato en español)."""
    ja, _tipo, prosa = _buscar_fija(texto, personaje)
    return '' if prosa else ja


def en_cache(texto, personaje=None):
    """El japonés guardado para "texto", o '' (no llama a internet). 02-12: con el estilo del personaje (igual que lo
 que devuelve traducir())."""
    clave = (texto or '').strip()
    with _lock:
        ja = _cargar().get(clave, '')
    if ja and not glosario_ok(clave, ja):
        ja = ''                                       # 03-12: traducción vieja con 「分」 por "resumenes"
    return estilo(ja, personaje) if ja else ''


def traducir(texto, timeout=None, personaje=None):
    """Español -> japonés. '' si no se pudo (sin red, en pausa, respuesta rara; motivo en ultimo_error).
 Sin timeout: TIMEOUT_PREGUNTA si es pregunta (lleva "?"), si no TIMEOUT. 29-10: primero el japonés fijo
 (traducciones_ja_fijas.json; personaje='claude' usa su versión si la hay)."""
    global _fallos, _pausa_hasta, ultimo_origen, ultimo_error, ultimo_tipo
    clave = (texto or '').strip()
    ultimo_error = ''
    ultimo_tipo = ''
    if not clave or len(clave) > MAX_LARGO:
        ultimo_origen = 'error'
        ultimo_error = 'frase vacía o muy larga'
        return ''
    if clave in FIJAS and personaje not in CLAVE_PJ:  # 27-10 tarde: frases fijas (guardia...), sin internet
        ultimo_origen = 'fija'                         # (Claude y otros: _buscar_fija da su versión, o FIJAS)
        return FIJAS[clave]
    if timeout is None:
        timeout = _tope(clave)
    fin = time.time() + timeout
    try:
        fijo, tipo, prosa, pend = _fija_juntando(clave, personaje)
    except Exception as e:             # un archivo roto no debe dejar muda a Claude: sigue como antes
        fijo, tipo, prosa, pend = '', '', False, []
        ultimo_error = 'japonés fijo: %s' % e
    if fijo and not prosa and tipo != TIPO_TRAGA:
        if not _marcas(fijo):          # 29-10: escrito de antes, sin internet
            ultimo_origen, ultimo_tipo = 'fijo', tipo
            return asegurar_confirmo(clave, fijo)
        # 02-12: plantilla con trozos para el traductor (mensajes: lo que te piden)
        r = _traducir_varios([pend[i] for i in _marcas(fijo)], personaje, fin)
        if all(r.values()):
            ultimo_origen, ultimo_tipo = 'red', tipo + ' (con trozos traducidos)'
            return asegurar_confirmo(clave, _llenar(fijo, pend, r))
    # 02-12 (_antes_ja_largos): varias oraciones y alguna fija (o un nombre que se tragó la oración siguiente): cada
    # oración por su lado; solo las que faltan van al traductor (a la vez). Así los resúmenes largos salen en casual
    # y con los nombres, fechas y horas bien, en vez de mandar todo el texto al traductor web (keigo, nombres rotos).
    oraciones = _oraciones(clave)
    if len(oraciones) >= 2:
        ja = _por_partes(oraciones, personaje, fin)
        if ja:
            return asegurar_confirmo(clave, ja)
    if fijo and not prosa and tipo == TIPO_TRAGA:
        ultimo_origen, ultimo_tipo = 'fijo', tipo
        return asegurar_confirmo(clave, fijo)
    if fijo and _marcas(fijo):
        fijo = _llenar(fijo, pend, {})                 # el traductor falló: lo que te piden queda en español
    queda = fin - time.time()
    ja = estilo(_traducir_vivo(clave, timeout if queda > timeout - 0.05 else max(MIN_INTENTO_S, queda)), personaje)
    if not ja and fijo and prosa <= MAX_ESPANOL_FIJO:
        # la plantilla con un dato corto en español es mejor que todo en español (si el dato es casi toda la
        # frase, mejor la frase entera en español, como antes)
        ultimo_origen, ultimo_tipo = 'fijo', tipo + ' (con un dato en español)'
        return asegurar_confirmo(clave, fijo)
    return ja


def _tope(clave):
    # 11-11: frases largas necesitan más tiempo (7 timeouts del 07-11 eran frases de 60-250 letras con 2,5 s)
    return max(TIMEOUT_PREGUNTA if ('?' in clave or '？' in clave) else TIMEOUT,
               min(TIMEOUT_LARGA_MAX, TIMEOUT + len(clave) / 50.0))


def _fija_juntando(texto, personaje):
    """02-12: _buscar_fija juntando en una lista los trozos que van al traductor aparte (⟦n⟧, ver _web_trozo)."""
    _tl.pend = []
    try:
        ja, tipo, prosa = _buscar_fija(texto, personaje)
        return ja, tipo, prosa, list(_tl.pend)
    finally:
        _tl.pend = None


def _marcas(ja):
    return [int(x) for x in re.findall(r'⟦(\d+)⟧', ja or '')]


def _llenar(ja, pend, traducidos):
    """Pone en ja cada ⟦n⟧: su traducción (sin el 。 final) o, si no hay, el español."""
    def una(m):
        es = pend[int(m.group(1))]
        t = (traducidos.get(es) or '').strip()
        return t.rstrip('。.') if t else es
    return re.sub(r'⟦(\d+)⟧', una, ja)


# oración = termina en . ! ? (no "..." ni "N.º") y la siguiente empieza con mayúscula, ¿, ¡, comillas o número
_ORACION = re.compile(r'(?<=[^.][.!?])\s+(?=[¡¿"«“A-ZÁÉÍÓÚÑ0-9])|(?<=[!?])\s+(?=[¡¿"«“A-ZÁÉÍÓÚÑ0-9])')


def _oraciones(t):
    return [x.strip() for x in _ORACION.split(t or '') if x.strip()]


MAX_A_LA_VEZ = 4              # 02-12: trozos que se piden al traductor al mismo tiempo


def _traducir_varios(textos, personaje, fin):
    """{español: japonés con estilo ('' si falló)} pidiendo hasta MAX_A_LA_VEZ a la vez (caché primero), todo dentro
 de la hora "fin"."""
    textos = list(dict.fromkeys(t for t in textos if t))
    res = {t: '' for t in textos}
    if not textos:
        return res
    sem = threading.Semaphore(MAX_A_LA_VEZ)

    def uno(t):
        with sem:
            queda = fin - time.time()
            if queda >= MIN_INTENTO_S or en_cache(t):
                try:
                    res[t] = estilo(_traducir_vivo(t, max(MIN_INTENTO_S, queda), con_opencode=False), personaje)
                except Exception:
                    res[t] = ''
    hilos = [threading.Thread(target=uno, args=(t,), daemon=True, name='traducir_trozo') for t in textos]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(max(0.0, fin - time.time()) + 0.05)
    return dict(res)


def _por_partes(oraciones, personaje, fin):
    """Japonés de varias oraciones: las fijas tal cual, las demás (o sus trozos) por el traductor a la vez; '' si no
 hay ninguna fija (entonces conviene traducir el texto entero, con su contexto) o si alguna no se pudo."""
    global ultimo_origen, ultimo_tipo
    partes, pedir, n_fijas = [], [], 0
    for o in oraciones:
        try:
            ja, tipo, prosa, pend = _fija_juntando(o, personaje)
        except Exception:
            ja, tipo, prosa, pend = '', '', 0, []
        if ja and not prosa:
            n_fijas += 1
            marcas = _marcas(ja)
            partes.append(('fijo', ja, pend))
            pedir.extend(pend[i] for i in marcas)
        else:
            partes.append(('red', o, ja if (ja and prosa <= MAX_ESPANOL_FIJO) else ''))
            pedir.append(o)
    if not n_fijas:
        return ''
    r = _traducir_varios(pedir, personaje, fin) if pedir else {}
    out = []
    for clase, a, b in partes:
        if clase == 'fijo':
            ja = _llenar(a, b, r) if _marcas(a) else a
        else:
            ja = r.get(a) or (_llenar(b, [], {}) if b and not _marcas(b) else '')
            if not ja:
                return ''
        ja = ja.strip()
        if ja and ja[-1] not in '。！？!?…」）).':
            ja += '。'
        out.append(ja)
    ultimo_origen = 'red' if pedir else 'fijo'
    ultimo_tipo = 'oraciones (%d fijas, %d al traductor)' % (n_fijas, len(pedir))
    return ''.join(out)


SISTEMA_OPENCODE = (
    'Traduces al japonés natural (hablado, casual de chica joven) una frase que dice la asistente de voz Claude. '
    'Devuelve SOLO la traducción en japonés, sin comillas, sin romaji y sin explicar. Conserva las marcas [1], [2], '
    'tal cual (son nombres propios) y no traduzcas la palabra "confirmo" (va como 「コンフィルモ」 si aparece). '
    '"resumen" = 議事録.')


OPENCODE_RESERVA_S = 1.0      # 11-12 (_antes_arreglo_trad_opencode): lo que se guarda para internet si OpenCode falla
OPENCODE_MIN_S = 3.0          # motor_ia.texto_simple nunca espera menos de 3 s: con menos tiempo, OpenCode se salta


def _por_opencode(clave, timeout=None):
    """11-12: el japonés por OpenCode (mismo modelo de la charla). '' si falló o no cabe: sigue internet de siempre.
 Solo si cabe: su plazo = lo que queda menos OPENCODE_RESERVA_S, y nunca menos de OPENCODE_MIN_S (si no, se salta).
 Recibe el texto con proteger() (nombres, "sí/no", "confirmo", glosario) y se reponen las marcas como en internet."""
    if motor_ia is None:
        return ''
    limite = float(timeout or TIMEOUT) - OPENCODE_RESERVA_S
    if limite < OPENCODE_MIN_S:
        return ''
    try:
        if not bool(motor_ia.clave('traducir_por_opencode', True)):
            return ''
    except Exception:
        pass
    try:
        t, mapa = proteger(clave)
        r = (motor_ia.texto_simple(SISTEMA_OPENCODE, t, limite_s=limite,
                                   agente='textos_traducir') or '').strip().strip('「」').strip()
    except Exception:
        return ''
    if r and mapa:
        r = reponer(r, mapa) or ''     # perdió, repitió o inventó una marca: mejor internet
    if not r or not _tiene_japones(r):
        return ''
    return asegurar_confirmo(clave, r)


def _traducir_vivo(clave, timeout=None, con_opencode=True):
    """La caché y los traductores por internet (lo de antes del 29-10). con_opencode=False: trozos de frases por
 partes (no se abre un opencode por trozo)."""
    global _fallos, _pausa_hasta, ultimo_origen, ultimo_error
    with _lock:
        c = _cargar()
        if clave in c and not glosario_ok(clave, c[clave]):
            c.pop(clave)               # 03-12: guardada antes del glosario (p. ej. 「4 分」 por "4 resumenes"): se rehace
        if clave in c:
            ja = c.pop(clave)
            c[clave] = ja              # recién usada: al final (la última en borrarse)
            ultimo_origen = 'cache'
            return asegurar_confirmo(clave, ja)
        if time.time() < _pausa_hasta:
            ultimo_origen = 'pausa'
            ultimo_error = 'traductores en pausa %d s más (fallaron %d veces seguidas)' % (
                _pausa_hasta - time.time(), FALLOS_PAUSA)
            return ''
    if timeout is None:
        timeout = _tope(clave)
    inicio = time.time()
    ja = _por_opencode(clave, timeout) if con_opencode else ''   # 11-12: primero el modelo de la charla (gratis)
    gastado = time.time() - inicio
    if not ja and gastado > 0.05:      # OpenCode gastó tiempo: internet usa lo que queda (si se saltó, su plazo entero)
        timeout = max(MIN_INTENTO_S, timeout - gastado)
    if ja:
        with _lock:
            c = _cargar()
            c[clave] = ja
            while len(c) > MAX_ENTRADAS:
                c.pop(next(iter(c)))
            _guardar()
        ultimo_origen = 'opencode'
        return ja
    try:
        ja = _pedir_protegido(clave, timeout)
        if not _tiene_japones(ja):
            raise ValueError('la respuesta no trae japonés')
        ja = asegurar_confirmo(clave, ja)
    except Exception as e:
        with _lock:
            _fallos += 1
            if _fallos >= FALLOS_PAUSA:
                _pausa_hasta = time.time() + PAUSA_S
                _fallos = 0
        ultimo_origen = 'error'
        enf = enfriados()
        ultimo_error = ('%s: %s' % (type(e).__name__, e))[:160] + (
            '; en enfriamiento: %s' % ', '.join('%s %d s' % x for x in enf.items()) if enf else '')
        return ''
    with _lock:
        _fallos = 0
        c = _cargar()
        c[clave] = ja
        while len(c) > MAX_ENTRADAS:
            c.pop(next(iter(c)))
        _guardar()
    ultimo_origen = 'red'
    return ja


def en_pausa():
    return time.time() < _pausa_hasta


def enfriados():
    """27-10: {servicio: segundos que le quedan de enfriamiento} (para el registro y las pruebas)."""
    ahora = time.time()
    return {n: round(h - ahora) for n, h in _enfriar_hasta.items() if h > ahora}
