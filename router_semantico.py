"""Router semántico (25-11, idea n.º 2 de informes\\ideas_github_20261125.md, "entender sin gastar tokens").

Antes de gastar un Haiku del intérprete (interprete.py) en "entender" una frase, se compara POR SIGNIFICADO con
ejemplos de comandos locales inocuos, usando el MISMO modelo que ya usa la memoria (semantica.py, model2vec, CPU,
sin red neuronal ni tarjeta de video). Si se parece mucho a un solo comando (similitud >= umbral y con margen
contra el 2.º comando más parecido) y pasa los candados, devuelve la orden canónica ("pausa la música") que
comando_local ya sabe hacer. Si no, None: la frase sigue al intérprete como siempre.

Candados (para no equivocarse NUNCA; ante la duda, intérprete):
- Solo comandos inocuos y reversibles (música, volumen, hora, clima, reuniones/encargos de LECTURA, chistes,
 palabra del día...). Nada de borrar, cerrar, apagar, enviar, comprar, reuniones, resumenes, consola, WhatsApp,
 mensaje, Discord ni nada que pregunte "¿Lo hago?". No hay plantillas con huecos libres ("pon <canción>").
- Vocabulario: cada palabra con contenido de la frase debe estar en los ejemplos de ESE comando (o parecerse
 mucho a una, por los errores de Whisper: "musca" ~ "musica"). "cuéntame un chiste de gatos" NO pasa ("gatos").
- Negación ("no", "nunca", "ni"), números y palabras de lugar/objeto ajenas = intérprete.
- Días (hoy, mañana, el lunes...): solo en comandos que los aceptan; se copian a la orden ("{dia}").

Uso: r = Router(semantica.obtener()); r.decidir('ponle pausa a la musica') -> dict o None.
Config (claudia.py): "router_semantico" (true), "router_semantico_umbral" (0.80), "router_semantico_margen" (0.06).
Prueba: pruebas\\prueba_router_semantico.py. Detalle: docs\\HISTORIAL_TECNICO.md "Router semántico (25-11)".
"""
import difflib
import re
import threading
import unicodedata

import numpy as np

UMBRAL = 0.80
MARGEN = 0.06

# (id, orden canónica (la entiende comando_local), ejemplos). Salen de pruebas\prueba_choques.py (FRASES con su
# destino) y de las plantillas del intérprete (interprete.py PROMPT). "{dia}" = se copia el día de la frase.
INTENCIONES = [
    ('musica_pausa', 'pausa la música', [
        'pausa la música', 'para la música', 'pare la música', 'detén la música', 'apaga la música',
        'pon pausa a la música', 'pausa la canción', 'para la canción', 'detén la canción', 'pausa el tema',
        'deja de poner música', 'corta la música', 'quita la música', 'saca la música', 'pausa la musiquita',
        'ponle pausa a la música', 'pon en pausa la canción', 'detener la música', 'parar la música']),
    ('musica_reanuda', 'reanuda la música', [
        'reanuda la música', 'sigue con la música', 'vuelve a poner la música', 'continúa la música',
        'continúa la canción', 'reanuda la canción', 'quita la pausa de la música', 'dale play a la música',
        'play a la música', 'sigue la canción', 'vuelve a poner la canción', 'despausa la música',
        'reanudar la música', 'seguir con la música', 'que siga la música', 'que siga la canción']),
    ('musica_siguiente', 'siguiente canción', [
        'siguiente canción', 'pasa la canción', 'cambia la canción', 'cambiar la canción', 'salta la canción',
        'saltea la canción', 'saltar esta canción', 'saltear esta canción', 'pasa a la siguiente canción',
        'la siguiente canción', 'pon la siguiente canción', 'otra canción', 'pon otra canción', 'cambia de canción',
        'cambia el tema', 'pasa este tema', 'siguiente tema', 'salta este tema', 'próxima canción',
        'pasala', 'sáltala', 'cámbiala',
        # 26-11 (_antes_ordenes_router_20261126): frases reales de claudia.log que el intérprete daba como esta orden
        'cambia la música', 'cambio la canción']),
    ('musica_anterior', 'canción anterior', [
        'canción anterior', 'pon la canción anterior', 'vuelve a la canción anterior', 'la canción de antes',
        'pon la canción de antes', 'tema anterior', 'vuelve al tema anterior', 'devuélvete una canción',
        'regresa a la canción anterior', 'atrás una canción', 'la que sonaba antes']),
    ('volumen_sube', 'sube el volumen', [
        'sube el volumen', 'súbele el volumen', 'más volumen', 'sube la música', 'súbele a la música',
        'sube el volumen de la música', 'pon más fuerte la música', 'sube el sonido',
        'aumenta el volumen', 'subir el volumen', 'un poco más de volumen', 'súbele un poco el volumen']),
    ('volumen_baja', 'baja el volumen', [
        'baja el volumen', 'bájale el volumen', 'menos volumen', 'baja la música', 'bájale a la música',
        'baja el volumen de la música', 'la música está muy fuerte', 'la música está muy alta', 'baja el sonido',
        'disminuye el volumen', 'bajar el volumen', 'un poco menos de volumen', 'bájale un poco el volumen',
        'el volumen está muy alto', 'está muy fuerte el volumen']),
    ('musica_que_suena', 'qué canción suena', [
        'qué canción suena', 'qué canción es esta', 'cómo se llama esta canción', 'qué está sonando',
        'qué tema es este', 'cómo se llama este tema', 'quién canta esta canción', 'qué canción está sonando',
        'de quién es esta canción', 'qué música está sonando', 'cuál es esta canción', 'qué suena ahora']),
    ('musica_pon', 'pon música', [
        'pon música', 'ponme música', 'pon algo de música', 'quiero escuchar música', 'pon un poco de música',
        'colócame música', 'pone música', 'ponés música', 'reproduce música', 'pon musiquita', 'música por favor',
        'quiero música', 'ponme algo de música', 'dale con la música']),
    ('hora', 'qué hora es', [
        'qué hora es', 'qué hora tenemos', 'me dices la hora', 'dime la hora', 'qué hora es ahora',
        'sabes qué hora es', 'la hora', 'qué horas son', 'a qué hora estamos', 'hora actual']),
    ('fecha', 'qué día es hoy', [
        'qué día es hoy', 'qué fecha es hoy', 'en qué día estamos', 'a qué fecha estamos', 'qué día es',
        'dime la fecha', 'qué fecha es', 'a cuánto estamos hoy', 'la fecha de hoy']),
    ('clima', 'cómo estará el clima {dia}', [
        'cómo está el clima', 'qué clima hace hoy', 'cómo estará el clima mañana', 'qué tiempo va a hacer',
        'cómo va a estar el tiempo', 'cómo está el tiempo hoy', 'qué temperatura hace', 'hace calor hoy',
        'hará calor mañana', 'va a hacer frío', 'hará frío mañana', 'cuántos grados hace', 'el pronóstico del tiempo',
        'cómo viene el clima', 'qué tal el clima', 'pronóstico de mañana', 'cómo estará el tiempo el sábado']),
    ('lluvia', 'va a llover {dia}', [
        'va a llover', 'va a llover hoy', 'va a llover mañana', 'lloverá mañana', 'llevo paraguas',
        'necesito paraguas', 'hay lluvia hoy', 'se viene lluvia', 'llueve mañana', 'va a llover el lunes']),
    ('reunion_proxima', 'cuál es mi próxima reunión', [
        'cuál es mi próxima reunión', 'qué reunión viene', 'cuándo es mi próxima reunión', 'mi próxima reunión',
        'qué reunión tengo ahora', 'siguiente reunión', 'cuál es la siguiente reunión', 'qué reunión sigue',
        'a qué hora es la próxima reunión', 'cuándo es la siguiente reunión']),
    ('reuniones_dia', 'qué reuniones tengo {dia}', [
        'qué reuniones tengo hoy', 'qué reuniones tengo mañana', 'tengo reuniones hoy', 'tengo reuniones mañana',
        'cuántas reuniones tengo hoy', 'mis reuniones de hoy', 'reuniones de mañana', 'qué reuniones hay hoy',
        'qué reuniones tengo el lunes', 'tengo alguna reunión hoy', 'hay reuniones mañana']),
    ('reunion_primera', 'a qué hora es mi primera reunión {dia}', [
        'a qué hora es mi primera reunión', 'a qué hora es mi primera reunión mañana', 'cuándo es mi primera reunión',
        'a qué hora tengo la primera reunión', 'mañana a qué hora tengo la primera reunión',
        'qué hora es la primera reunión de mañana', 'a qué hora parto mañana', 'a qué hora empiezo mañana',
        'primera reunión de mañana', 'a qué hora es la primera reunión del lunes']),
    ('mis_me_gusta', 'pon mis me gusta', [
        'pon mis me gusta', 'ponme mis me gusta', 'quiero escuchar mis me gusta', 'pon mi lista de me gusta',
        'pon las canciones que me gustan', 'pon mis canciones favoritas', 'pon mis favoritas', 'ponen mis me gusta',
        'pone mis me gusta']),
    ('video_completa', 'pon el video en pantalla completa', [
        'pon el video en pantalla completa', 'pon youtube en pantalla completa', 'ponlo en pantalla completa',
        'el video en pantalla completa', 'pantalla completa al video', 'agranda el video',
        'pon el video de youtube en pantalla completa', 'el youtube ponlo en pantalla completa',
        'video a pantalla completa', 'maximiza el video',
        'ponlo en pantalla completa el kick', 'pon kick en pantalla completa']),   # 26-11: claudia.log
    ('video_sal_completa', 'sal de pantalla completa', [
        'sal de pantalla completa', 'quita la pantalla completa', 'saca la pantalla completa',
        'sal de la pantalla completa del video', 'achica el video', 'quita el video de pantalla completa']),
    ('encargos_proximas', 'cuáles son mis próximas encargos', [
        'cuáles son mis próximas encargos', 'qué encargos vienen', 'mis próximas encargos', 'próximas encargos',
        'qué me toca entregar', 'qué tengo que entregar', 'cuál es mi próxima encargo', 'qué entregables vienen',
        'encargos futuras', 'qué viene en mis proyectos', 'cuáles son mis siguientes proyectos',
        'cuáles son mis próximos proyectos', 'qué encargos tengo pendientes', 'mis siguientes encargos']),
    ('encargos_atrasadas', 'qué tengo atrasado', [
        'qué tengo atrasado', 'qué está atrasado', 'tengo algo atrasado', 'qué encargos están atrasadas',
        'hay encargos atrasadas', 'qué se me atrasó', 'cuáles encargos van atrasadas']),
    ('proyectos_estado', 'cómo van mis proyectos', [
        'cómo van mis proyectos', 'cómo van los proyectos', 'cómo voy con los proyectos', 'estado de mis proyectos',
        'cómo andan mis proyectos', 'cómo están mis proyectos', 'semáforo de proyectos']),
    ('chiste', 'cuéntame un chiste', [
        'cuéntame un chiste', 'dime un chiste', 'sabes algún chiste', 'hazme reír', 'otro chiste',
        'cuéntame otro chiste', 'un chiste', 'échate un chiste', 'tírate un chiste', 'cuenta un chiste',
        'cuéntame algo chistoso', 'dime algo gracioso']),
    ('palabra_dia', 'cuál es la palabra del día', [
        'cuál es la palabra del día', 'dime la palabra del día', 'palabra del día', 'dime la palabra japonesa de hoy',
        'repite la palabra del día', 'me repites la palabra japonesa', 'cuál era la palabra del día',
        'qué palabra japonesa toca hoy']),
    ('notas_leer', 'lee mis notas', [
        'lee mis notas', 'léeme mis notas', 'qué notas tengo', 'qué anoté', 'mis notas', 'qué tengo anotado',
        'dime mis notas', 'muéstrame mis notas', 'qué dicen mis notas']),
    ('recordatorios', 'qué recordatorios tengo', [
        'qué recordatorios tengo', 'tengo recordatorios', 'mis recordatorios', 'cuáles son mis recordatorios',
        'qué me tienes que recordar', 'tengo algo pendiente de recordar', 'dime mis recordatorios']),
    ('consumo', 'qué está consumiendo más', [
        'qué está consumiendo más', 'qué consume más', 'qué programa consume más', 'el pc anda lento',
        'el computador está lento', 'qué se come la memoria', 'qué usa más memoria', 'come mucha ram',
        'qué está gastando más', 'qué programa usa más ram', 'qué tiene pegado el pc', 'por qué anda lento el pc',
        # 26-11 (_antes_ordenes_router_20261126): frases reales de claudia.log que el intérprete daba como esta orden
        'consumo de recursos del pc', 'qué está consumiendo mi procesador', 'qué está consumiendo más en mi pc',
        'revisa el uso del pc', 'revisa el consumo del pc', 'qué está usando tanto procesador',
        'deja de comerte mi ram']),
    ('programas_abiertos', 'qué programas tengo abiertos', [
        'qué programas tengo abiertos', 'qué programas están abiertos', 'qué tengo abierto', 'programas abiertos',
        'qué está abierto', 'qué aplicaciones tengo abiertas']),
    ('horas_hoy', 'cuántas horas trabajé hoy', [
        'cuántas horas trabajé hoy', 'cuántas horas llevo hoy', 'cuánto he trabajado hoy', 'horas trabajadas hoy',
        'cuánto llevo trabajando hoy', 'cuánto trabajé hoy']),
    ('pestanas', 'qué pestañas tengo', [
        'qué pestañas tengo', 'qué pestañas tengo abiertas', 'cuáles pestañas tengo', 'dime mis pestañas',
        'cuántas pestañas tengo', 'qué pestañas hay abiertas']),
    ('config_ver', 'cómo estás configurada', [
        'cómo estás configurada', 'cuál es tu configuración', 'qué configuración tienes', 'cómo estás puesta',
        'dime tu configuración']),
    ('personalidades', 'qué personalidades tienes', [
        'qué personalidades tienes', 'cuáles son tus personalidades', 'qué modos de personalidad tienes',
        'qué personalidades hay', 'dime tus personalidades']),
]

# palabras que no aportan contenido (no cuentan para el candado de vocabulario)
VACIAS = set('''a al algo ahi ahora alla aqui aca asi bueno cachai como con de del dale el ella ellas en era es esa
ese eso esta este esto estoy favor fijate hey la las le les lo los me mi mis mira muy oiga oye para pe pero po poco
porfa por porfavor puedes podrias que quiero se sea solo su sus te ti tu tus un una uno unos unas wn weon y ya yo
altiro rapido rapidito ahorita gracias necesito
hola please onda tipo cierto eh em mm este ok okay vale vamos ve ver sabes'''.split())

NEGACION = re.compile(r'\b(?:no|nunca|jamas|ni|tampoco|nada)\b')
NUMERO = re.compile(r'\d|\b(?:uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|veinte|treinta|cincuenta|cien|'
                    r'mitad|maximo|minimo|porciento)\b')
DIA = re.compile(r'\b(?:pasado manana|manana|hoy|hoy dia|ayer|(?:el )?(?:lunes|martes|miercoles|jueves|viernes|'
                 r'sabado|domingo))\b')
# fechas/plazos que el comando NO sabe copiar: siempre intérprete
FECHA_RARA = re.compile(r'\b(?:semana|mes|ano|enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|'
                        r'octubre|noviembre|diciembre|invierno|verano|otono|primavera|navidad|tarde|noche|'
                        r'madrugada|pasado|despues|antes de|hasta)\b')


def normalizar(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9ñ ]+', ' ', t)).strip()


def _sin_nombres(n):
    """Quita el nombre y muletillas SOLO al principio o al final ("Claude, pausa la música, Claude"); en medio de la
 frase el nombre cuenta como palabra con contenido (y entonces la frase va al intérprete)."""
    n = re.sub(r'^(?:(?:oye|hey|ya|a ver|claude|claudia)\s+)+', '', n).strip()
    return re.sub(r'(?:\s+(?:claude|claudia|po|porfa|por favor|ya))+$', '', n).strip()


def _contenido(n):
    return [p for p in n.split() if p not in VACIAS and len(p) >= 3]


class Router:
    def __init__(self, sem, umbral=UMBRAL, margen=MARGEN, intenciones=None):
        self.sem = sem
        self.umbral, self.margen = float(umbral), float(margen)
        self.intenciones = list(intenciones or INTENCIONES)
        self._lock = threading.Lock()
        self._matriz = None
        self._dueno = []            # índice de intención por fila
        self._ejemplos = []         # ejemplo normalizado por fila
        self._vocab = {}            # id -> set de palabras de sus ejemplos
        self._dias_ok = {}          # id -> acepta {dia}

    def _armar(self):
        with self._lock:
            if self._matriz is not None:
                return
            filas, dueno, ejemplos = [], [], []
            for k, (iid, orden, ejs) in enumerate(self.intenciones):
                vocab = set()
                for e in ejs:
                    ne = normalizar(e)
                    vocab.update(ne.split())
                    filas.append(self.sem.vector(ne))
                    dueno.append(k)
                    ejemplos.append(ne)
                vocab.update(normalizar(orden.replace('{dia}', '')).split())
                # los días no son vocabulario: los ve solo DIA (un día mal escrito queda como palabra ajena)
                self._vocab[iid] = {w for w in vocab if not DIA.fullmatch(w) and w not in ('el', 'pasado')}
                self._vocab[iid].discard('hoy')
                self._dias_ok[iid] = '{dia}' in orden
            self._matriz = np.vstack(filas).astype(np.float32)
            self._dueno, self._ejemplos = np.array(dueno), ejemplos

    def puntajes(self, frase):
        """[(sim, id, orden, ejemplo)] del mejor ejemplo de cada intención, de mayor a menor (para calibrar)."""
        self._armar()
        n = _sin_nombres(normalizar(frase))
        v = self.sem.vector(n)
        sims = self._matriz @ v
        mejor = {}
        for i, s in enumerate(sims):
            k = int(self._dueno[i])
            if k not in mejor or s > mejor[k][0]:
                mejor[k] = (float(s), i)
        lista = [(s, self.intenciones[k][0], self.intenciones[k][1], self._ejemplos[i]) for k, (s, i) in mejor.items()]
        return sorted(lista, reverse=True)

    def _palabra_conocida(self, p, vocab):
        if p in vocab:
            return True
        if len(p) < 4:
            return False
        return any(len(w) >= 4 and difflib.SequenceMatcher(None, p, w).ratio() >= 0.8 for w in vocab)

    def decidir(self, frase):
        """{'id', 'orden', 'sim', 'margen', 'ejemplo'} si es clara, si no None. Nunca lanza excepción."""
        try:
            return self._decidir(frase)[0]
        except Exception:
            return None

    def explicar(self, frase):
        """(resultado o None, motivo) — el motivo sirve para el registro de calibración."""
        try:
            return self._decidir(frase)
        except Exception as e:
            return None, 'error %s' % e

    def _decidir(self, frase):
        n = _sin_nombres(normalizar(frase))
        if not n:
            return None, 'vacía'
        palabras = n.split()
        if len(palabras) > 12:
            return None, 'larga'
        if NEGACION.search(n):
            return None, 'negación'
        if NUMERO.search(n):
            return None, 'número'
        lista = self.puntajes(n)
        if not lista:
            return None, 'sin ejemplos'
        sim, iid, orden, ejemplo = lista[0]
        otro = next((x for x in lista[1:] if x[1] != iid), None)
        margen = sim - (otro[0] if otro else 0.0)
        info = {'id': iid, 'orden': orden, 'sim': round(sim, 3), 'margen': round(margen, 3), 'ejemplo': ejemplo}
        if sim < self.umbral:
            return None, 'similitud baja (%s %.2f)' % (iid, sim)
        if margen < self.margen:
            return None, 'margen chico (%s %.2f vs %s)' % (iid, margen, otro[1] if otro else '-')
        # días: solo si el comando los copia; fechas raras nunca
        sin_dia = DIA.sub(' ', n)
        if FECHA_RARA.search(sin_dia):
            return None, 'fecha que no sé copiar'
        dia = DIA.search(n)
        if dia and not self._dias_ok[iid]:
            if not (iid in ('fecha', 'horas_hoy', 'reuniones_dia') and dia.group(0) in ('hoy', 'hoy dia')):
                return None, 'día en un comando sin día'
        # candado de vocabulario: toda palabra con contenido debe estar en los ejemplos de ESE comando
        vocab = self._vocab[iid]
        contenido = _contenido(sin_dia)
        if not contenido and not dia:
            return None, 'sin palabras con contenido'
        extras = [p for p in contenido if not self._palabra_conocida(p, vocab)]
        if extras:
            return None, 'palabras ajenas a %s: %s' % (iid, ' '.join(extras[:4]))
        if '{dia}' in orden:
            d = dia.group(0) if dia else 'hoy'
            if d == 'hoy dia':
                d = 'hoy'
            d = re.sub(r'\b(manana|sabado|miercoles)\b',
                       lambda m: {'manana': 'mañana', 'sabado': 'sábado', 'miercoles': 'miércoles'}[m.group(1)], d)
            if re.match(r'^(?:lunes|martes|miércoles|jueves|viernes|sábado|domingo)$', d):
                d = 'el ' + d
            info['orden'] = re.sub(r'\s+', ' ', orden.replace('{dia}', d)).strip()
        return info, 'ok'


_INST = {'r': None, 'clave': None}
_INST_LOCK = threading.Lock()


def obtener(sem, umbral=UMBRAL, margen=MARGEN):
    """Router compartido (se arma una vez por modelo y umbrales)."""
    if sem is None:
        return None
    clave = (id(sem), float(umbral), float(margen))
    with _INST_LOCK:
        if _INST['r'] is None or _INST['clave'] != clave:
            r = Router(sem, umbral, margen)
            if _INST['r'] is not None and _INST['r'].sem is sem:
                r._matriz, r._dueno, r._ejemplos = _INST['r']._matriz, _INST['r']._dueno, _INST['r']._ejemplos
                r._vocab, r._dias_ok = _INST['r']._vocab, _INST['r']._dias_ok
            _INST.update(r=r, clave=clave)
        return _INST['r']
