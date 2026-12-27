# -*- coding: utf-8 -*-
"""Palabra japonesa del día (11-11). TODO LOCAL, 0 tokens.

Banco: palabra_dia.json (["kana", "romaji", "significado", "ejemplo ja", "ejemplo romaji", "ejemplo es"] + 7.º campo
opcional "formal" desde el 12-11: la del día alterna formal / otra; estado "dia_formal").
Estado: memoria\\palabra_dia.json {dia, clave (romaji de la palabra de hoy), dicha (ya la dijo sola hoy), usados
[romaji ya enseñados: no se repiten hasta agotar el banco], ultima (la última dicha, de hoy u "otra")}.
Lo usa funciones_dia.py (voz a cualquier hora; sola 1 vez por NOCHE desde el 19-11, ya no en el "buenos días")."""
import json
import os
import random
import re
import threading
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
BANCO = os.path.join(BASE, 'palabra_dia.json')
ARCHIVO = os.path.join(BASE, 'memoria', 'palabra_dia.json')

INTRO_DIA = 'La palabra japonesa del día es:'
INTRO_OTRA = 'Otra palabra en japonés:'
INTRO_REPETIR = 'Te la repito. La palabra del día es:'
INTRO_RUTINA = 'Y la palabra japonesa de hoy es:'
# 12-11: lenguaje formal (keigo). La del día formal cambia el comienzo; "una palabra formal" usa INTRO_FORMAL.
INTRO_FORMAL = 'Una palabra en japonés formal:'
INTRO_DIA_FORMAL = 'La palabra japonesa del día, en lenguaje formal:'
INTRO_RUTINA_FORMAL = 'Y la palabra japonesa de hoy, en lenguaje formal:'
INTRO_REPETIR_FORMAL = 'Te la repito. La palabra del día, en lenguaje formal:'
# 19-11 (_antes_palabra_noche): la del día ya no va en la mañana: va en la NOCHE (config "palabra_dia_hora" 22:00
# hasta "palabra_dia_hasta" 01:30). El "día" cambia a las CORTE_DIA_H (05:00): las 00:30 son de la noche anterior.
INTRO_NOCHE = 'La palabra japonesa de esta noche es:'
INTRO_NOCHE_FORMAL = 'La palabra japonesa de esta noche, en lenguaje formal:'
_INTRO_A_FORMAL = {INTRO_DIA: INTRO_DIA_FORMAL, INTRO_RUTINA: INTRO_RUTINA_FORMAL, INTRO_REPETIR: INTRO_REPETIR_FORMAL,
                   INTRO_NOCHE: INTRO_NOCHE_FORMAL}
CORTE_DIA_H = 5
HORA_DEFECTO = '22:00'
HASTA_DEFECTO = '01:30'
HORAS_MENU = [('21:00', 'Desde las 21:00'), ('22:00', 'Desde las 22:00'), ('23:00', 'Desde las 23:00')]

# Frase corta antes de la palabra de la noche (sin preguntar: después la da igual). Claves = iniciativa.estilo_de.
FRASES_NOCHE = {
    'normal': ['Antes de dormir, repasemos un poquito de japonés.', 'Hora de nuestro japonés de la noche.'],
    'tsundere': ['N-no es que quiera estudiar contigo, pero toca el japonés de la noche. Hmph.'],
    'yandere': ['Antes de dormir, un ratito de japonés solo para los dos, jeje.'],
    'brujita': ['Hechizo nocturno: una palabra japonesa antes de dormir. ¡Abracadabra!'],
    'sensei': ['Clase cortita de la noche. Atención, por favor.'],
    'kuudere': ['...Japonés de la noche. Escucha.'],
    'genki': ['¡Yosh! ¡Japonés antes de dormir!'],
    'mayordoma': ['Mi señor, antes de que descanse, su palabra japonesa de la noche.'],
    'claude': ['Antes de dormir, una palabra en japonés. Aprender algo cada día suma.'],
}


def frase_noche(estilo, azar=random):
    """Frase corta de inicio según personaje/personalidad (clave de iniciativa.estilo_de)."""
    lista = FRASES_NOCHE.get(str(estilo or ''), FRASES_NOCHE['normal'])
    return azar.choice(lista)


def _minutos(hhmm, defecto):
    m = re.match(r'^\s*(\d{1,2}):(\d{2})\s*$', str(hhmm or ''))
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        m = re.match(r'^(\d{1,2}):(\d{2})$', defecto)
    return int(m.group(1)) * 60 + int(m.group(2))


def hora_valida(v, defecto=HORA_DEFECTO):
    """'22:00' -> '22:00'; algo raro -> el defecto."""
    x = _minutos(v, defecto)
    return '%02d:%02d' % (x // 60, x % 60)


def en_noche(desde=HORA_DEFECTO, hasta=HASTA_DEFECTO, ahora=None):
    """19-11: ¿estamos en la ventana de la noche (22:00-01:30, cruza la medianoche)?"""
    return en_horario('%s-%s' % (hora_valida(desde, HORA_DEFECTO), hora_valida(hasta, HASTA_DEFECTO)), ahora)


FRASE_ENCENDIDA = 'Listo, te digo una palabra japonesa cada noche.'
FRASE_APAGADA = 'Listo, ya no te digo la palabra japonesa sola. Si la quieres, pídemela.'

# 12-11: estilo de las palabras (config "palabra_dia_estilo", ventana "Configuración de Claude" y voz)
ESTILO_DEFECTO = 'mezcla'
ESTILOS = ('mezcla', 'formal', 'anime')
ESTILOS_MENU = [('mezcla', 'Mezcla (un día formal, otro de anime)'), ('formal', 'Formal (keigo, trabajo)'),
                ('anime', 'De anime (coloquial)')]
_CAT_ESTILO = {'formal': 'formal', 'anime': 'otra'}
FRASE_ESTILO = {'mezcla': 'Listo, te enseño palabras mezcladas: un día formales y otro de anime.',
                'formal': 'Listo, desde ahora te enseño palabras formales, las de trabajo.',
                'anime': 'Listo, desde ahora te enseño palabras de anime, las coloquiales.'}


def estilo_valido(v):
    v = str(v or '').strip().lower()
    return v if v in ESTILOS else ESTILO_DEFECTO


_cache = {'mtime': None, 'lista': []}


def banco(ruta=None):
    """Lista de dicts {kana, romaji, es, ej_ja, ej_romaji, ej_es} (se relee si el archivo cambia)."""
    ruta = ruta or BANCO
    try:
        mt = os.path.getmtime(ruta)
    except OSError:
        return _cache['lista']
    if _cache.get('ruta') == ruta and _cache['mtime'] == mt:
        return _cache['lista']
    lista, vistos = [], set()
    try:
        with open(ruta, encoding='utf-8') as f:
            datos = json.load(f)
        for p in datos.get('palabras') or []:
            if not isinstance(p, list) or len(p) < 6:
                continue
            e = dict(zip(('kana', 'romaji', 'es', 'ej_ja', 'ej_romaji', 'ej_es'), [str(x).strip() for x in p[:6]]))
            e['cat'] = str(p[6]).strip().lower() if len(p) > 6 else ''     # 12-11: 7.º campo opcional ("formal")
            if not e['kana'] or not e['romaji'] or e['romaji'] in vistos:
                continue
            vistos.add(e['romaji'])
            lista.append(e)
    except Exception:
        return _cache['lista']
    _cache.update(ruta=ruta, mtime=mt, lista=lista)
    return lista


def es_formal(p):
    """12-11: True si la palabra es de lenguaje formal (7.º campo "formal" en palabra_dia.json)."""
    return bool(p) and p.get('cat') == 'formal'


def intro_de(p, intro):
    """12-11: con una palabra formal, el comienzo del día/rutina/repetir dice "en lenguaje formal"."""
    return _INTRO_A_FORMAL.get(intro, intro) if es_formal(p) else intro


def en_horario(horario, ahora=None):
    """"09:00-22:00" (cruza medianoche si desde > hasta). Horario raro = siempre."""
    m = re.match(r'^\s*(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})\s*$', str(horario or ''))
    if not m:
        return True
    lt = time.localtime(ahora if ahora is not None else time.time())
    x = lt.tm_hour * 60 + lt.tm_min
    a = int(m.group(1)) * 60 + int(m.group(2))
    b = int(m.group(3)) * 60 + int(m.group(4))
    return a <= x < b if a <= b else (x >= a or x < b)


def _hoy(ahora=None):
    """19-11: el "día" de la palabra cambia a las CORTE_DIA_H (05:00): las 00:30 cuentan como la noche anterior."""
    t = (ahora if ahora is not None else time.time()) - CORTE_DIA_H * 3600
    return time.strftime('%Y-%m-%d', time.localtime(t))


class PalabraDia:
    def __init__(self, archivo=None, banco_ruta=None, azar=None):
        self.archivo = archivo or ARCHIVO
        self.banco_ruta = banco_ruta or BANCO
        self.azar = azar or random.Random()
        self.lock = threading.Lock()
        self.e = self._leer()

    def _leer(self):
        try:
            with open(self.archivo, encoding='utf-8') as f:
                e = json.load(f)
            return e if isinstance(e, dict) else {}
        except Exception:
            return {}

    def _guardar(self):
        try:
            os.makedirs(os.path.dirname(self.archivo), exist_ok=True)
            tmp = self.archivo + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(self.e, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.archivo)
        except Exception:
            pass

    def _buscar(self, clave):
        for p in banco(self.banco_ruta):
            if p['romaji'] == clave:
                return p
        return None

    def _nueva(self, evitar=(), cat=None, forzar=False):
        """Una palabra aún no enseñada (al agotar el banco, empieza otra vuelta). La marca como usada.
 12-11: cat 'formal' / 'otra' = prefiere esa clase (si no quedan libres de esa clase, cualquiera libre; así
 una vuelta entera sigue sin repetir). forzar (pedido "una palabra formal") = si no quedan formales libres,
 empieza otra vuelta solo de las formales."""
        lista = banco(self.banco_ruta)
        if not lista:
            return None
        usados = set(self.e.get('usados') or [])
        libres = [p for p in lista if p['romaji'] not in usados and p['romaji'] not in evitar]
        if cat:
            de_cat = [p for p in libres if es_formal(p) == (cat == 'formal')]
            if not de_cat and forzar:
                todas = [p for p in lista if es_formal(p) == (cat == 'formal')]
                if todas:
                    quitar = {p['romaji'] for p in todas}
                    self.e['usados'] = [r for r in (self.e.get('usados') or []) if r not in quitar]
                    de_cat = [p for p in todas if p['romaji'] not in evitar] or todas
            libres = de_cat or libres
        if not libres:                                   # se acabó el banco: otra vuelta (sin repetir la de recién)
            self.e['usados'] = []
            libres = [p for p in lista if p['romaji'] not in evitar] or lista
        p = self.azar.choice(libres)
        self.e.setdefault('usados', []).append(p['romaji'])
        return p

    def de_hoy(self, ahora=None, estilo=ESTILO_DEFECTO):
        """La palabra del día (la misma todo el día; elige una nueva al cambiar el día).
 12-11: estilo (config "palabra_dia_estilo") 'mezcla' = alterna; 'formal' / 'anime' = solo esa clase."""
        with self.lock:
            hoy = _hoy(ahora)
            mismo_dia = self.e.get('dia') == hoy
            p = self._buscar(self.e.get('clave')) if mismo_dia else None
            if p is None:
                # 12-11: alterna formal / otra día por medio (dia_formal = si la del día anterior fue formal)
                quiere = _CAT_ESTILO.get(estilo_valido(estilo)) or ('otra' if self.e.get('dia_formal') else 'formal')
                p = self._nueva(evitar=(self.e.get('clave'),), cat=quiere)
                if p is None:
                    return None
                # 12-11: si el banco cambió a mitad del día (clave vieja), la nueva no se vuelve a decir sola hoy
                dicha = bool(self.e.get('dicha')) if mismo_dia else False
                self.e.update(dia=hoy, clave=p['romaji'], dicha=dicha, dia_formal=es_formal(p))
            self.e['ultima'] = p['romaji']
            self._guardar()
            return p

    def otra(self, ahora=None, formal=False, estilo=ESTILO_DEFECTO):
        """Una palabra extra (no cambia la del día; tampoco se repite después). formal=True: "una palabra formal".
 12-11: estilo 'formal' / 'anime' = prefiere esa clase (si se acaban, cualquiera sin repetir)."""
        with self.lock:
            cat = 'formal' if formal else _CAT_ESTILO.get(estilo_valido(estilo))
            p = self._nueva(evitar=(self.e.get('clave'), self.e.get('ultima')), cat=cat, forzar=formal)
            if p is not None:
                self.e['ultima'] = p['romaji']
                self._guardar()
            return p

    def ya_dicha(self, ahora=None):
        return self.e.get('dia') == _hoy(ahora) and bool(self.e.get('dicha'))

    def marcar_dicha(self, ahora=None):
        with self.lock:
            if self.e.get('dia') == _hoy(ahora):
                self.e['dicha'] = True
                self._guardar()


# ------------------------------------------------------------------ cómo se dice
def partes(p, intro=INTRO_DIA):
    """Lo que dice Claude, por trozos: [(español, japonés)]. Los trozos con japonés suenan con su voz japonesa
 (el globo muestra el japonés arriba y el español debajo); los otros, en español."""
    return [
        (intro_de(p, intro), ''),
        ('%s (%s): %s' % (p['kana'], p['romaji'], p['es']), lectura(p['kana'])),
        ('Significa %s. Por ejemplo:' % p['es'], ''),
        ('%s (%s): %s' % (p['ej_ja'], p['ej_romaji'], p['ej_es']), p['ej_ja']),
        ('O sea: %s' % _fin(p['ej_es']), ''),
    ]


_LECTURA = re.compile(r'[（(]([^（）()]+)[）)]\s*$')


def lectura(palabra):
    """'一期一会（いちごいちえ）' -> 'いちごいちえ' (lo que dice la voz japonesa: así no lee mal el kanji ni lo dice
 dos veces). Sin paréntesis -> la palabra tal cual."""
    m = _LECTURA.search(palabra or '')
    return m.group(1).strip() if m else (palabra or '')


def texto_plano(p, intro=INTRO_DIA):
    """Todo en una frase en español con el japonés dentro (respaldo: sin voz japonesa, celular, registro)."""
    return '%s «%s» (%s): %s. Por ejemplo: «%s» (%s): %s' % (
        intro_de(p, intro), p['kana'], p['romaji'], p['es'], p['ej_ja'], p['ej_romaji'], _fin(p['ej_es']))


def _fin(s):
    s = (s or '').strip()
    return s if s[-1:] in ('.', '!', '?') else s + '.'


# ------------------------------------------------------------------ voz
def normalizar(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = re.sub(r'[^a-z0-9ñ ]+', ' ', t)
    t = re.sub(r'\s+', ' ', t).strip()
    return re.sub(r'^(?:oye |hey |ey )?(?:claude|claude|claudia)\b ?', '', t).strip()


_PAL = r'(?:la )?palabra (?:japonesa |en japones |de japones )?'
_DIA = r'(?:del dia|de hoy|diaria)'
_APAGAR = re.compile(r'\b(?:desactiva|apaga|quita|saca)r? (?:la )?palabra (?:japonesa |en japones )?' + _DIA
                     + r'|\bno (?:me )?(?:digas|dig[ae]s|cuentes) (?:mas |la )?' + _PAL + _DIA
                     + r'|\bya no (?:quiero|me digas) (?:la )?palabra (?:japonesa |en japones )?' + _DIA)
_ENCENDER = re.compile(r'\b(?:activa|enciende|prende|vuelve a activar)r? (?:la )?palabra (?:japonesa |en japones )?'
                       + _DIA + r'|\b(?:vuelve a )?(?:dime|decirme) (?:una |la )?palabra (?:japonesa |en japones )?'
                       r'cada dia\b')
_REPETIR = re.compile(r'\b(?:repite(?:me)?|repites|repetir|repitas|vuelve a decir(?:me)?|dime de nuevo|dimela de nuevo|'
                      r'otra vez)\b.*\bpalabra\b.*\b(?:del dia|de hoy|japonesa|en japones)\b'
                      r'|\bpalabra\b.*\b(?:del dia|de hoy)\b.*\b(?:otra vez|de nuevo)\b')
_OTRA = re.compile(r'\b(?:otra|nueva|una|1) palabra (?:mas )?(?:en japones|japonesa|de japones)\b'
                   r'|\b(?:otra|nueva) palabra (?:mas )?del dia\b'
                   r'|\b(?:una |otra )?palabra (?:nueva|mas) (?:en japones|japonesa|de japones)\b'
                   r'|\bpalabra (?:japonesa|en japones) (?:nueva|mas)\b')
_DIA_RE = re.compile(r'\bpalabra (?:japonesa |en japones |de japones )?' + _DIA + r'\b'
                     r'|\bpalabra japonesa de la jornada\b')


# 12-11: "una palabra formal", "otra palabra formal en japonés", "enséñame algo formal", "enséñame japonés formal",
# "una palabra en keigo". "ponte algo formal" / "háblame en japonés formal" NO (sin enséñame/dime ni "palabra").
_FORMAL = re.compile(r'\b(?:palabra|frase|expresion)(?:es|s)? (?:mas )?(?:(?:en |de )?japones(?:a|as)? )?'
                     r'(?:formal(?:es)?|en keigo|de keigo|educada)\b'
                     r'|\b(?:ensename|ensenarme|dime|decirme|quiero aprender|me ensenas)\b.*'
                     r'\b(?:algo (?:mas )?formal|(?:japones|lenguaje) formal|keigo)\b')


# 12-11: cambiar el estilo por voz. Frase ENTERA (así "dime una palabra formal" sigue dando una formal):
# "palabras de anime", "solo palabras formales", "quiero palabras mezcladas", "ponme palabras japonesas de anime".
_ESTILO_RE = re.compile(r'^(?:(?:ahora|mejor|solo|puras|quiero|ponme|pon|usa|cambia a|pasa a|pasate a|ensename|'
                        r'ensenarme|desde ahora|de ahora en adelante)\s)*(?:las |unas )?palabras '
                        r'(?:japonesas |en japones |de japones |del dia )?'
                        r'(formales|en keigo|de keigo|de anime|del anime|anime|coloquiales|mezcladas|mixtas|'
                        r'de los dos tipos|formales y de anime|de anime y formales)'
                        r'(?: (?:del dia|por favor|desde ahora|de ahora en adelante|nomas|no mas))*$')


def entender_estilo(t):
    """12-11: -> 'mezcla' | 'formal' | 'anime' | None (frase de cambio de estilo)."""
    m = _ESTILO_RE.match(normalizar(t))
    if not m:
        return None
    g = m.group(1)
    if g in ('mezcladas', 'mixtas', 'de los dos tipos', 'formales y de anime', 'de anime y formales'):
        return 'mezcla'
    return 'formal' if ('formal' in g or 'keigo' in g) else 'anime'


def entender(t):
    """-> 'apagar' | 'encender' | 'repetir' | 'otra' | 'formal' | 'dia' | 'estilo:<x>' | None (solo mira)."""
    n = normalizar(t)
    est = entender_estilo(t)
    if est:
        return 'estilo:' + est
    if ('formal' in n or 'keigo' in n) and _FORMAL.search(n) and not _APAGAR.search(n):
        return 'formal'
    if 'palabra' not in n:
        return None
    if _APAGAR.search(n):
        return 'apagar'
    if _ENCENDER.search(n):
        return 'encender'
    if _REPETIR.search(n):
        return 'repetir'
    if _OTRA.search(n):
        return 'otra'
    if _DIA_RE.search(n):
        return 'dia'
    return None
