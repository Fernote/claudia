# -*- coding: utf-8 -*-
"""Frases pre-grabadas con la voz real (30-10, LEEME "FRASES PRE-GRABADAS"; respaldos _antes_frases_pregrabadas_20261030).

Problema: al arrancar Claudia, al despertar del modo espera o tras soltar el RVC, el servidor de voz Claude real tarda en
estar listo y las primeras respuestas salían con la voz estilo anime (sin filtro). Arreglo en dos partes:

1. claudia.py (Voz._sintetizar): ANTES de decidir la voz de respaldo mira si la frase ya está en cache_voz con la voz
 real (misma clave exacta: voz, idioma, tono, efecto de la personalidad). Si está, suena con la voz real enseguida.
2. Este módulo: una lista editable de frases fijas (memoria\\frases_pregrabadas.json) y un generador en segundo plano
 que las graba de a una en cache_voz con la misma ruta de síntesis (edge-tts + RVC, o VOICEVOX para Claude), sin
 reproducir nada, solo cuando el RVC (o VOICEVOX) YA está encendido y Claude está libre (sin juego, sin canción, sin
 hablar, sin turno ni pregunta pendiente, sin modo espera). Máximo "pregrabar_por_minuto" (6) por minuto.
 Las frases de la lista quedan protegidas (memoria\\pregrabadas_protegidas.json): el tope de 400 frases de cache_voz
 no las cuenta ni las borra.

Formato de la lista (JSON, se puede editar a mano; se relee sola al cambiar):
 "comunes": frases de Claude (todas sus personalidades) y de Claude
 "por_personalidad": {"normal": [...], "tsundere": [...]} (solo Claude con esa personalidad)
 "claude": [...] (solo Claude)
 "personalidades": ["normal", "tsundere"] "idiomas": ["es", "ja"] "con_claude": true
Cada frase va en español; en japonés se usa su versión fija (traducciones_ja_fijas.json, "dr" para Claude; o la
de las frases fijas del personaje). También vale "japonés｜español" (p. ej. los cuidados): en japonés se graba el
japonés tal cual; en español solo si el español no lleva datos ({t}, {v}...). Frases con datos variables no sirven.

Rehacer la lista desde cero: venv\\Scripts\\python.exe pregrabar.py --armar (no toca los audios ya grabados).
"""
import collections
import json
import os
import re
import threading
import time

BASE = os.path.dirname(os.path.abspath(__file__))
LISTA = os.path.join(BASE, 'memoria', 'frases_pregrabadas.json')
PROTEGIDAS = os.path.join(BASE, 'memoria', 'pregrabadas_protegidas.json')
SEP_JA = '｜'

# frases que se dicen al arrancar, al despertar y en los primeros minutos (sin datos variables)
NUCLEO = [
    'En línea. Modo control total.',
    'En línea. Modo consulta (lee y busca, pide permiso para cambiar cosas).',
    'En línea. Modo solo conversar (no toca el PC).',
    '¿Sí?', '¡Aquí estoy!', 'Te escucho.', '¡Despierta y lista!', 'Aquí estoy.',
    'Ok.', 'Dale.', 'Ya.', 'Ya, dime.', 'Ok, dime.', 'Ya, dime qué querías.',
    'No te entendí bien, ¿me lo repites?', 'Un momento, lo reviso.', 'Un segundo...', 'Listo.',
    'Hasta luego.', 'Déjame pensarlo mejor.', 'Déjame mirar la pantalla.', 'Dame unos segundos, enciendo la voz de Claude.',
    '¡Hola! ¿Qué hacemos?', '¡Hola, hola! Aquí estoy.', '¡Buenos días! ¿En qué te ayudo?',
    '¡Buenas tardes! ¿En qué te ayudo?', '¡Buenas noches! ¿En qué te ayudo?',
    '¡Gracias! Me alegra.', '¡Jeje, gracias!', '¡Para eso estoy!',
    '¡Listo, volví a ser Claude!', '¡Claude de vuelta! ¿Qué hacemos?', 'Ya soy Claude.',
    'Listo, ahora hablo en japonés. El globo te muestra la traducción.', 'Ya hablo en japonés.',
    'Listo, lo dejo así.', 'Listo, la dejé.', 'Listo, lo dejé.', '¿Lo hago?', '¿Lo dejo así?',
    'Pausado.', 'Video en pausa.', 'Sigue el video.', 'Reanudando la música.', 'La música ya está sonando.',
    'La música ya está en pausa.', 'Abriendo YouTube.', 'Abriendo YouTube Music.', 'Abriendo Brave.',
    'Abriendo Discord.', 'No me respondiste, así que volví como estaba.', 'No estaba haciendo nada.',
]
NUCLEO_TSUNDERE = [
    '¿Ah? ¿Ahora quieres que sea así? Hmph... ya, está bien, pero no te acostumbres, baka.',
    '¡Claude de vuelta! ¿Qué hacemos? Sigo en modo tsundere.', '¡Listo, volví a ser Claude! Sigo en modo tsundere.',
    'N-no es que me preocupe, baka.',
]
NUCLEO_NORMAL = ['Listo, vuelvo a mi personalidad normal.']
NUCLEO_CLAUDE = [
    'Claude Malfoid, de Claude, por supuesto. Ya, plebeyo, dime qué necesitas.',
    'Hmph, por fin alguien con buen gusto. Te ayudaré, querido, pero que no se entere ningún Gryffindor.',
    'Una Malfoid descansa cuando quiere, plebeyo. Di Claude si me necesitas.',
    'Hmph, ya hablo en japonés, plebeyo.',
    'Muy bien, querido: desde ahora hablo en japonés. El globo te lo traduce, por supuesto.',
]
# frases del registro que NO conviene grabar (llevan nombres, canciones o datos que cambian)
_VARIABLE = re.compile(r'\d|https?:|\.com\b|\\|[:\u2014]\s*$|poniendo |voy a cantar|aqu[ií] va|busco |siguiente '
                       r'canci[oó]n|hoy tienes|pongo el mix|est[aá]s en |abriendo la carpeta|abriendo es\.|sonar por|'
                       r'te escucho por|sueno por|suena por|te refieres|¿te pongo|cerr[eé] |pas[eé] |ya la tengo|'
                       r'a d[uú]o con|la una\b', re.I)
_RARO = re.compile(r'[\u3040-\u30ff\u3400-\u9fff\U0001F300-\U0001FAFF\u2600-\u27BF$\{\}]')
MAX_FRASES = 150                # comunes (lo demás va aparte: personalidades, Claude, cuidados)
MAX_LARGO = 90                  # = tope de cache_voz (claudia.py _frase_guardada)
# 12-11 (_antes_claudedayo): Claudia lo pone en True (config "claude_da_yo") en cada vuelta del generador: entonces
# "ミクだよ〜!" (iniciativa.para_pregrabar) entra a la lista de Claude, solo en japonés
CON_CLAUDE_DA_YO = False
# 26-11 (charla natural): rellenos "Mmm...", "A ver..." (relleno_charla.py) en la lista de cada personaje; las pruebas
# que cuentan frases exactas lo ponen en False
CON_RELLENOS = True
# 02-12 (respuesta_al_tiro.py): confirmaciones cortas por personaje ("¡Listo!"), frases fijas de luces/aire/música y
# las frases de acciones aprendidas; las pruebas que cuentan frases exactas lo ponen en False
CON_AL_TIRO = True


def _leer_json(ruta, defecto=None):
    try:
        with open(ruta, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return defecto


def _escribir_json(ruta, datos):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    import archivo_seguro               # 26-11: guardado seguro
    archivo_seguro.escribir_json(ruta, datos, ensure_ascii=False, indent=1)


def frases_del_registro(rutas=None, minimo=2):
    """[(frase, veces)] de las líneas "Claudia: ..." de claudia.log(.1) que se repiten y no llevan datos variables."""
    rutas = rutas or [os.path.join(BASE, 'claudia.log'), os.path.join(BASE, 'claudia.log.1')]
    cuenta = collections.Counter()
    for ruta in rutas:
        try:
            with open(ruta, encoding='utf-8', errors='replace') as f:
                for linea in f:
                    m = re.match(r'^\d\d:\d\d:\d\d Claudia: (.*)$', linea.rstrip('\n'))
                    if m:
                        cuenta[m.group(1).split('  [ja] ')[0].strip()] += 1
        except OSError:
            continue
    salida = []
    for frase, n in cuenta.most_common():
        if n < minimo or not frase or len(frase) > MAX_LARGO or _VARIABLE.search(frase) or _RARO.search(frase):
            continue
        salida.append((frase, n))
    return salida


def frases_fijas_cortas(maximo=200):
    """Frases sin datos de traducciones_ja_fijas.json (las locales escritas de antes), las más cortas primero."""
    d = _leer_json(os.path.join(BASE, 'traducciones_ja_fijas.json'), {}) or {}
    fr = [k for k in (d.get('frases') or {}) if '{' not in k and len(k) <= 60 and not _VARIABLE.search(k)
          and not k.startswith('(')]
    fr.sort(key=len)
    return fr[:maximo]


def _cuidados(pers, valores_t=('1 hora', '1 hora y 30 minutos', '2 horas')):
    """Avisos de salud de esa personalidad sin datos (los de {t} con los tiempos más comunes) + los japoneses."""
    try:
        import cuidados
    except Exception:
        return []
    out = []
    for tipo in ('pc', 'agua', 'vista'):
        for f in (cuidados.FRASES.get(tipo, {}).get(pers) or []):
            if '{t}' in f and not re.search(r'\{(?!t\})', f):
                out.extend(f.replace('{t}', t) for t in valores_t)
            elif '{' not in f:
                out.append(f)
    ja = cuidados.FRASES_CLAUDE_JA if pers == 'claude' else cuidados.FRASES_CLAUDE_JA
    for lista in ja.values():
        out.extend(lista)                # "japonés｜español": en japonés se graba el japonés (no lleva datos)
    return out


def armar_lista(guardar=True):
    """La lista de siempre: lo de arrancar/despertar + lo más dicho en claudia.log + frases fijas cortas, hasta
 MAX_FRASES comunes; cuidados por personalidad; Claude aparte."""
    comunes, vistos = [], set()

    def sumar(lista, frase):
        k = frase.strip()
        if k and k not in vistos and len(k) <= MAX_LARGO:
            vistos.add(k)
            lista.append(k)

    for f in NUCLEO:
        sumar(comunes, f)
    for f, _n in frases_del_registro():
        if len(comunes) >= MAX_FRASES:
            break
        if f in NUCLEO_TSUNDERE or f in NUCLEO_CLAUDE or f in NUCLEO_NORMAL:
            continue
        sumar(comunes, f)
    for f in frases_fijas_cortas():
        if len(comunes) >= MAX_FRASES:
            break
        sumar(comunes, f)
    datos = {
        'version': 1,
        'nota': ('Frases pre-grabadas con la voz real (LEEME "FRASES PRE-GRABADAS"). Se puede editar: una frase por '
                 'línea, en español (o "japonés｜español"); sin datos que cambien (horas, nombres de canciones...). '
                 'Rehacer: venv\\Scripts\\python.exe pregrabar.py --armar'),
        'personalidades': ['normal', 'tsundere'],
        'idiomas': ['es', 'ja'],
        'con_claude': True,
        'comunes': comunes,
        'por_personalidad': {'normal': NUCLEO_NORMAL + _cuidados('normal'),
                             'tsundere': NUCLEO_TSUNDERE + _cuidados('tsundere')},
        'claude': NUCLEO_CLAUDE + _cuidados('claude'),
    }
    if guardar:
        _escribir_json(LISTA, datos)
    return datos


_lista_cache = {'mt': None, 'datos': None}


def cargar_lista():
    """La lista (memoria\\frases_pregrabadas.json); si no existe, se arma y se guarda."""
    try:
        mt = os.path.getmtime(LISTA)
    except OSError:
        mt = None
    if mt is None:
        datos = armar_lista(guardar=True)
        try:
            mt = os.path.getmtime(LISTA)
        except OSError:
            pass
        _lista_cache.update(mt=mt, datos=datos)
        return datos
    if _lista_cache['mt'] != mt or _lista_cache['datos'] is None:
        _lista_cache.update(mt=mt, datos=_leer_json(LISTA, {}) or {})
    return _lista_cache['datos']


def lista_cambio():
    """mtime de la lista (para saber si hay que recalcular). 02-12 (respuesta enseguida): con las frases aprendidas de
 respuesta_al_tiro.py, también su mtime (una frase nueva se pre-graba sin esperar el repaso de 30 min)."""
    try:
        mt = os.path.getmtime(LISTA)
    except OSError:
        mt = None
    if CON_AL_TIRO:
        try:
            import respuesta_al_tiro
            return (mt, respuesta_al_tiro.mtime())
        except Exception:
            pass
    return mt


_prot = {'mt': None, 'set': frozenset()}


def protegidas():
    """Nombres de archivo de cache_voz que son frases pre-grabadas (el tope de 400 no las cuenta ni las borra)."""
    try:
        mt = os.path.getmtime(PROTEGIDAS)
    except OSError:
        return frozenset()
    if _prot['mt'] != mt:
        d = _leer_json(PROTEGIDAS, {}) or {}
        _prot.update(mt=mt, set=frozenset(d.get('archivos') or []))
    return _prot['set']


def guardar_protegidas(rutas):
    _escribir_json(PROTEGIDAS, {'nota': 'frases pre-grabadas en cache_voz (pregrabar.py): no las borra el tope de 400',
                                'archivos': sorted({os.path.basename(r) for r in rutas if r})})


def entradas(lista, pj, pers):
    """Frases de la lista para ese personaje ('claude' | 'claude') y personalidad (solo Claude)."""
    lista = lista or {}
    out = list(lista.get('comunes') or [])
    if pj == 'claude':
        out += list(lista.get('claude') or [])
    else:
        out += list((lista.get('por_personalidad') or {}).get(pers) or [])
    try:                                 # 11-11 (_antes_lol): comentarios de partidas de LoL, si están encendidos
        lol_comentarios = None
        out += [x for x in lol_comentarios.para_pregrabar(pj, pers) if x not in out]
    except Exception:
        pass
    try:                                 # 27-11: comentarios de partidas de Age of Empires IV
        aoe4_comentarios = None
        out += [x for x in aoe4_comentarios.para_pregrabar(pj, pers) if x not in out]
    except Exception:
        pass
    if CON_RELLENOS:                     # 26-11 (charla natural): rellenos "Mmm...", "A ver..." mientras Claude piensa
        try:
            import relleno_charla
            out += [x for x in relleno_charla.para_pregrabar(pj, pers) if x not in out]
        except Exception:
            pass
        try:                             # 02-12 (conversa.py): sinónimos de "No te entendí...", "Listo, lo dejé."...
            import conversa
            out += [x for x in conversa.para_pregrabar(pj, pers) if x not in out]
        except Exception:
            pass
    if CON_AL_TIRO:                      # 02-12 (respuesta enseguida): "¡Listo!" del personaje + frases de acciones
        try:
            import respuesta_al_tiro
            out += [x for x in respuesta_al_tiro.para_pregrabar(pj) if x not in out]
        except Exception:
            pass
    if CON_CLAUDE_DA_YO:                   # 12-11 (_antes_claudedayo): "ミクだよ〜!" (solo japonés, solo Claude)
        try:
            import iniciativa
            out += [x for x in iniciativa.para_pregrabar(pj, pers) if x not in out]
        except Exception:
            pass
    return out


def separar(entrada):
    """'japonés｜español' -> (japonés, español); 'español' -> ('', español)."""
    if SEP_JA in entrada:
        ja, es = entrada.split(SEP_JA, 1)
        return ja.strip(), es.strip()
    return '', entrada.strip()


class Generador:
    """Graba en segundo plano las frases de la lista que falten.

 resolver(voz, entrada, idioma, pj, pers) -> dict con 'ruta' (y lo que grabar necesite) o None (no se puede).
 grabar(trabajo, seguir) -> True si quedó grabada (seguir() = False: parar ya, sin guardar nada).
 libre() -> True si Claude está libre (sin juego, canción, turno...); motor_listo(voz) -> servidor ya encendido.
 variantes() -> [(voz, pj, pers, idioma)] en orden de prioridad (lo que usa el usuario ahora, primero)."""

    def __init__(self, resolver, grabar, libre, motor_listo, variantes, log=None, por_minuto=6.0):
        self.resolver, self.grabar, self.libre = resolver, grabar, libre
        self.motor_listo, self.variantes = motor_listo, variantes
        self.log = log or (lambda m: None)
        self.por_minuto = por_minuto
        self.trabajos = []                  # [dict] sin repetir ruta
        self.firma = None
        self.t_refresco = 0.0
        self.hilo = None
        self.ultimo_inicio = 0.0
        self.fallos = 0
        self.pausa_hasta = 0.0
        self.hechas_sesion = 0
        self.avisado_completo = False
        self.ultimo_aviso = -1

    # ---- lista de trabajos
    def refrescar(self, forzar=False):
        variantes = list(self.variantes() or [])
        firma = (lista_cambio(), tuple(variantes))
        if not forzar and firma == self.firma and time.time() - self.t_refresco < 1800:
            return self.trabajos
        lista = cargar_lista()
        trabajos, rutas = [], set()
        for voz, pj, pers, idioma in variantes:
            for entrada in entradas(lista, pj, pers):
                try:
                    tr = self.resolver(voz, entrada, idioma, pj, pers)
                except Exception as e:
                    self.log('Pre-grabadas: no pude preparar "%s" (%s)' % (entrada[:40], e))
                    tr = None
                if not tr or not tr.get('ruta') or tr['ruta'] in rutas:
                    continue
                rutas.add(tr['ruta'])
                tr.setdefault('voz', voz)
                tr.setdefault('entrada', entrada)
                trabajos.append(tr)
        self.trabajos, self.firma, self.t_refresco = trabajos, firma, time.time()
        try:
            # 13-11 (_antes_pregrabar_sh): se SUMAN a las ya protegidas (al cambiar de personaje, las de Claude real o
            # Claude no quedan expuestas al tope de 400)
            guardar_protegidas(set(rutas) | set(protegidas()))
        except Exception as e:
            self.log('Pre-grabadas: no pude anotar las protegidas (%s)' % e)
        listas = self.listas()
        # 19-11 (_antes_optimizacion7): antes se anotaba en cada repaso (cada 30 min, ~500 líneas iguales en 9 días);
        # ahora si cambió la cuenta o pasó 1 día (el "latido" de doctor.py pide al menos 1 línea cada 3 días).
        if ((listas, len(trabajos)) != getattr(self, '_cuenta_anotada', None)
                or time.time() - getattr(self, '_cuenta_anotada_t', 0.0) >= 86400):
            self._cuenta_anotada, self._cuenta_anotada_t = (listas, len(trabajos)), time.time()
            self.log('Pre-grabadas: %d de %d listas' % (listas, len(trabajos)))
        self.ultimo_aviso = listas
        self.avisado_completo = listas >= len(trabajos)
        return trabajos

    def listas(self):
        return sum(1 for t in self.trabajos if os.path.exists(t['ruta']))

    def pendiente(self):
        """El primer trabajo que falta y cuyo motor ya está encendido (o None)."""
        motores = {}
        for t in self.trabajos:
            if os.path.exists(t['ruta']):
                continue
            v = t['voz']
            if v not in motores:
                motores[v] = bool(self.motor_listo(v))
            if motores[v]:
                return t
        return None

    # ---- una vuelta (planificador)
    def paso(self, ahora=None):
        """Si toca, empieza a grabar UNA frase en un hilo. Devuelve el trabajo empezado o None."""
        ahora = ahora or time.time()
        if self.hilo is not None and self.hilo.is_alive():
            return None
        if ahora < self.pausa_hasta or ahora - self.ultimo_inicio < 60.0 / max(0.1, float(self.por_minuto or 6)):
            return None
        if not self.libre():
            return None
        if ahora < getattr(self, 'nada_hasta', 0.0):
            return None
        self.refrescar()
        tr = self.pendiente()
        if tr is None:
            self.nada_hasta = ahora + 60.0       # todo listo (o motores apagados): se vuelve a mirar en 1 min
            return None
        self.ultimo_inicio = ahora
        self.hilo = threading.Thread(target=self._hacer, args=(tr,), name='pregrabar', daemon=True)
        self.hilo.start()
        return tr

    def _hacer(self, tr):
        try:
            hecho = self.grabar(tr, self.libre)
        except Exception as e:
            hecho = False
            self.fallos += 1
            if self.fallos >= 3:
                self.pausa_hasta = time.time() + 600
                self.log('Pre-grabadas: fallaron %d seguidas (%s); pauso 10 min' % (self.fallos, e))
                self.fallos = 0
            return
        if not hecho:
            return                           # se cortó (el usuario habló, empezó un juego...): se reintenta luego
        self.fallos = 0
        self.hechas_sesion += 1
        listas, total = self.listas(), len(self.trabajos)
        if listas >= total and not self.avisado_completo:
            self.avisado_completo = True
            self.log('Pre-grabadas: %d de %d listas (todas)' % (listas, total))
        elif listas - self.ultimo_aviso >= 10:
            self.ultimo_aviso = listas
            self.log('Pre-grabadas: %d de %d listas' % (listas, total))


if __name__ == '__main__':
    import sys
    if '--armar' in sys.argv:
        d = armar_lista(guardar=True)
        print('Lista armada en %s: %d comunes, %s por personalidad, %d de Claude' % (
            LISTA, len(d['comunes']), {k: len(v) for k, v in d['por_personalidad'].items()}, len(d['claude'])))
    else:
        d = cargar_lista()
        print('Lista: %s (%d comunes). Usa --armar para rehacerla.' % (LISTA, len(d.get('comunes') or [])))
