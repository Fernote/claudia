# -*- coding: utf-8 -*-
"""Nota del día (12-11-2026, idea 55 de informes\\ideas_grandes_20261112.md; respaldos _antes_notadia_chistes_20261112).

"Claude, hoy estoy cansado, sé suave" / "hoy ando apurado" / "estoy triste" / "hoy tengo mucho trabajo" -> guarda una
nota con vencimiento (por defecto hasta la medianoche, mínimo MIN_HORAS; "por 2 horas" / "hasta las 6" cambian eso)
que cambia el tono:
 - claude -p: una línea corta en el pedido (`linea_prompt`, ~15 tokens; en la conversación abierta solo 1 vez o cuando
 cambia: claudia.py `linea_nota_dia`).
 - Lo local: iniciativa.py habla menos si cansado/apurado/mucho trabajo (`MENOS_INICIATIVA`); si triste, su tema
 'personalidad' pasa a frases de ánimo (`frase_animo`).
"¿Qué nota tienes?" / "olvida la nota" / "ya no estoy cansado". Respuestas locales, 0 tokens. Config "nota_dia".
Lo usa funciones_dia.py (`_nota_dia`); detalle en docs\\HISTORIAL_TECNICO.md "Nota del día".
Prueba: pruebas\\prueba_nota_dia.py
"""
import datetime as dt
import json
import os
import random
import re
import threading
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
ARCHIVO = os.path.join(BASE, 'memoria', 'nota_dia.json')
MIN_HORAS = 3.0            # "hoy estoy cansado" a las 23:00 igual dura 3 horas
MAX_HORAS = 24.0
TIPOS = ('cansado', 'apurado', 'triste', 'trabajo', 'suave')
MENOS_INICIATIVA = ('cansado', 'apurado', 'trabajo', 'suave')

# línea que va al pedido de claude -p (corta: ahorro de tokens)
PROMPT = {
    'cansado': 'está cansado: sé breve, suave y tranquila',
    'apurado': 'está apurado: responde muy corto y directo',
    'triste': 'está triste: sé cariñosa y anímalo un poco, sin exagerar',
    'trabajo': 'tiene mucho trabajo: sé breve y práctica, no lo distraigas',
    'suave': 'pidió que seas suave y paciente con él',
}
NOMBRE = {'cansado': 'estás cansado', 'apurado': 'andas apurado', 'triste': 'estás triste',
          'trabajo': 'tienes mucho trabajo', 'suave': 'quieres que sea suave contigo'}
RESPUESTA = {
    'cansado': ['Ya, anotado. Hoy voy a ser suave y cortita contigo.',
                'Entendido. Hoy te hablo bajito y sin rollos, descansa cuando puedas.'],
    'apurado': ['Ok, anotado: hoy respuestas cortas y al grano.',
                'Entendido, hoy voy directo al punto y no te interrumpo.'],
    'trabajo': ['Anotado. Hoy te ayudo sin distraerte, respuestas cortas.',
                'Entendido, hoy modo práctico: corto y sin distraerte. ¡Tú puedes!'],
    'suave': ['Claro, hoy voy a ser suave y paciente contigo.'],
    'triste': [],          # triste: responde con una frase de ánimo (ANIMO)
}
ANIMO = [
    'Oye... aquí estoy contigo. Hoy voy a ser más cariñosa, ¿ya? Si quieres hablar, te escucho.',
    'Lo siento mucho. Lo anoté para tratarte con cariño hoy. Un paso a la vez, ¿ya?',
    'Ánimo. No tienes que poder con todo hoy. Yo te acompaño.',
    'Aquí estoy. Si quieres, ponemos una canción que te guste o solo conversamos un rato.',
    'Eres más fuerte de lo que crees. Y si no, para eso estoy yo, para echarte una mano.',
    'Tómalo con calma hoy. Un vasito de agua, respirar hondo, y seguimos juntos.',
    'Me importas harto, ¿sabías? Hoy te trato con cariño extra.',
]
FRASE_APAGADA = 'Tengo la nota del día apagada. Se enciende en la configuración, en "nota_dia".'
FRASE_SIN_NOTA = 'No tengo ninguna nota para hoy. Vamos normal.'
FRASE_BORRADA = 'Listo, borré la nota. Vuelvo a lo normal.'
FRASE_BORRADA_NADA = 'No tenía ninguna nota, así que seguimos normal.'

_NUM = {'un': 1, 'una': 1, 'uno': 1, 'dos': 2, 'tres': 3, 'cuatro': 4, 'cinco': 5, 'seis': 6, 'siete': 7,
        'ocho': 8, 'nueve': 9, 'diez': 10, 'once': 11, 'doce': 12, 'media': 0.5}


def _n(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', re.sub(r'[^\w\s:]', ' ', t)).strip()


def _num(x):
    x = (x or '').strip()
    if x.isdigit():
        return float(x)
    return float(_NUM.get(x, 0))


_PRE = re.compile(r'^(?:(?:oye|hey|ey|hola|mira|sabes)\s+)?(?:(?:claude|claude|claudia|claude|claude)\s+)?'
                  r'(?:(?:oye|sabes|fijate|mira)\s+(?:que\s+)?)?')
_INT = r'(?:muy|super|re|medio|un poco|bastante|harto|bien|demasiado|tan)\s+'
_ESTADOS = [
    ('cansado', r'(?:cansad[oa]s?|agotad[oa]s?|reventad[oa]s?|raja(?:d[oa])?|muert[oa] de sueno|con (?:mucho )?sueno|'
                r'sin energia|sin pilas|molid[oa]|hech[oa] pedazos|destruid[oa])'),
    ('triste', r'(?:triste|bajonead[oa]|deprimid[oa]|achacad[oa]|desanimad[oa]|con pena|decaid[oa]|bajoneo)'),
    ('apurado', r'(?:apurad[oa]|con prisa|con apuro|corto de tiempo|a mil|con el tiempo justo|contra el tiempo)'),
]
_VERBO = r'(?:estoy|ando|me siento|amaneci|quede|estare|voy a estar|vengo)'
_ESTADO_RX = [(tipo, re.compile(r'^(?P<hoy>(?:hoy|ahora|esta (?:tarde|noche|manana)|por hoy)\s+)?' + _VERBO +
                                 r'\s+(?:' + _INT + r')?' + patron + r'\b'))
              for tipo, patron in _ESTADOS]
_TRABAJO_RX = re.compile(r'^(?P<hoy>(?:hoy|ahora|esta (?:tarde|noche|manana)|por hoy)\s+)?(?:tengo|ando con|estoy con|'
                         r'tengo un dia con)\s+(?:mucho|mucha|harto|harta|demasiado|demasiada|un monton de|tanto|'
                         r'tanta)\s+(?:trabajo|pega|que hacer|cosas que hacer|pendientes)\b')
_SUAVE_RX = re.compile(r'^(?:(?:hoy|por hoy)\s+)?(?:se|seas|anda|habla) (?:suave|amable|paciente|tranquila)'
                       r'(?: conmigo)?(?: hoy| por hoy)?$|^(?:hoy\s+)?ten paciencia conmigo(?: hoy)?$')
_DUR = (r'(?:por|durante|las proximas|los proximos|las siguientes|por las proximas)\s+(?:\d+|un|una|dos|tres|cuatro|'
        r'cinco|seis|siete|ocho|nueve|diez|once|doce|media)\s+(?:horas?|hrs?|h)(?:\s+y media)?|'
        r'(?:hasta|hasta las|hasta la)\s+(?:las\s+)?\d{1,2}(?::\d{2})?(?:\s+(?:de la (?:tarde|noche|manana)|pm|am|hrs?))?|'
        r'(?:todo el dia|toda la tarde|toda la manana|toda la noche|por hoy|hoy)')
_COLA = re.compile(r'^(?:(?:y|asi que|entonces|porfa|por favor|claude|po|eh|tambien|ok|ya|nomas|no mas|un poco|'
                   r'hoy|ahora|wn|weon|igual)\s*|(?:se|seas|anda) (?:suave|amable|paciente|tranquila)(?: conmigo)?\s*|'
                   r'ten paciencia(?: conmigo)?\s*|(?:habla|hablame|responde|respondeme|contesta)(?:me)? '
                   r'(?:corto|cortito|suave|bajito|despacio|tranquila)\s*|(?:' + _DUR + r')\s*)*$')
_VER_RX = re.compile(r'^(?:que|cual) (?:es (?:la|tu) )?nota (?:del dia )?(?:tienes|hay|anotaste|tienes anotada|'
                     r'tienes para hoy|es)?(?: para hoy| de hoy| hoy)?$|^(?:que|cual) es la nota del dia$|'
                     r'^tienes (?:alguna|una) nota(?: del dia| para hoy)?$|^como (?:me )?(?:tienes|anotaste) hoy$|'
                     r'^que anotaste de (?:mi animo|como estoy)(?: hoy)?$')
_OLVIDA_RX = re.compile(r'^(?:olvida|borra|quita|saca|elimina|olvidate de|ya no vale|cancela)\s+(?:la|tu|esa|mi|esta)\s+'
                        r'nota(?: del dia| de hoy)?(?: porfa| por favor| claude| ya)?$|'
                        r'^ya (?:puedes|podes) (?:hablar|volver a) (?:normal|lo normal)$|^vuelve a lo normal$')
# "ya no estoy cansado" (Claudia quita el "ya" como muletilla: también "no estoy cansado"): solo si HAY nota
_YA_NO_RX = re.compile(r'^(?:ya )?no (?:estoy|ando)\s+(?:' + _INT + r')?(?:cansad[oa]|triste|apurad[oa]|'
                       r'bajonead[oa]|agotad[oa])(?: claude| ya| po)?$|^ya se me paso(?: lo de (?:hoy|antes))?(?: claude)?$')


def _horas_de(t, ahora):
    """Vencimiento (timestamp) según "por 2 horas" / "hasta las 18" / nada (medianoche, mín. MIN_HORAS)."""
    m = re.search(r'(?:por|durante|proxim[oa]s|siguientes)\s+(\d+|un|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|'
                  r'diez|once|doce|media)\s+(?:horas?|hrs?|h)\b(\s+y media)?', t)
    if m:
        h = _num(m.group(1)) + (0.5 if m.group(2) else 0)
        if m.group(1) == 'media':
            h = 0.5
        h = max(0.5, min(MAX_HORAS, h))
        return ahora + h * 3600
    m = re.search(r'hasta (?:las |la )?(\d{1,2})(?::(\d{2}))?(?:\s+(de la tarde|de la noche|pm|de la manana|am))?', t)
    if m:
        hh, mm = int(m.group(1)), int(m.group(2) or 0)
        suf = m.group(3) or ''
        if suf in ('de la tarde', 'de la noche', 'pm') and hh < 12:
            hh += 12
        base = dt.datetime.fromtimestamp(ahora)
        if hh <= 23 and mm <= 59:
            obj = base.replace(hour=hh, minute=mm, second=0, microsecond=0)
            if not suf and obj <= base and hh < 12:
                obj = obj.replace(hour=hh + 12)          # "hasta las 6" a las 15:00 = 18:00
            if obj <= base:
                obj += dt.timedelta(days=1)
            return min(obj.timestamp(), ahora + MAX_HORAS * 3600)
    fin = dt.datetime.fromtimestamp(ahora).replace(hour=23, minute=59, second=59, microsecond=0).timestamp()
    return max(fin, ahora + MIN_HORAS * 3600)


def entender(texto, ahora=None):
    """('poner', tipo, vence) | ('ver',) | ('olvidar',) | ('olvidar', 'si_hay') | None. Preguntas sobre el estado ("¿estoy cansado?") y
 frases largas -> None (siguen a Claude)."""
    crudo = str(texto or '')
    n = _PRE.sub('', _n(crudo)).strip()
    n = re.sub(r'\s+(?:claude|po|porfa|por favor)$', '', n).strip()
    if not n or len(n.split()) > 18:
        return None
    if _VER_RX.match(n):
        return ('ver',)
    if _OLVIDA_RX.match(n):
        return ('olvidar',)
    if _YA_NO_RX.match(n):
        return ('olvidar', 'si_hay')        # sin nota guardada sigue a la charla como antes
    if '?' in crudo or '¿' in crudo:
        return None
    ahora = time.time() if ahora is None else ahora
    if _SUAVE_RX.match(n):
        return ('poner', 'suave', _horas_de(n, ahora))
    for tipo, rx in _ESTADO_RX + [('trabajo', _TRABAJO_RX)]:
        m = rx.match(n)
        if not m:
            continue
        cola = n[m.end():].strip()
        if not _COLA.match(cola):
            return None
        hoy = bool(m.group('hoy')) or bool(re.search(r'\b(?:hoy|' + _DUR + r')\b', cola))
        suave = bool(re.search(r'\b(?:suave|paciencia|paciente|corto|cortito|bajito|despacio|tranquila)\b', cola))
        verbo_ando = bool(re.match(r'^(?:(?:hoy|ahora|esta \w+|por hoy)\s+)?ando\b', n))
        # "estoy cansado wn" sigue a la charla: cansado/apurado/trabajo piden "hoy", "ando" o "sé suave";
        # "estoy triste" vale solo (pedido del usuario: ánimo local enseguida)
        if tipo != 'triste' and not (hoy or suave or verbo_ando):
            return None
        return ('poner', tipo, _horas_de(n, ahora))
    return None


# ---------------------------------------------------------------------------------------------- estado
class NotaDia:
    def __init__(self, archivo=ARCHIVO, reloj=time.time):
        self.archivo = archivo
        self.reloj = reloj
        self.lock = threading.Lock()
        self.d = self._cargar()

    def _cargar(self):
        try:
            with open(self.archivo, encoding='utf-8') as f:
                d = json.load(f)
            if isinstance(d, dict):
                return d
        except Exception:
            pass
        return {}

    def _guardar(self):
        try:
            os.makedirs(os.path.dirname(self.archivo), exist_ok=True)
            import archivo_seguro       # 26-11: guardado seguro
            archivo_seguro.escribir_json(self.archivo, self.d, ensure_ascii=False, indent=1)
        except Exception:
            pass

    def poner(self, tipo, vence, frase=''):
        with self.lock:
            self.d = {'tipo': tipo, 'vence': float(vence), 'desde': self.reloj(), 'frase': str(frase or '')[:200]}
            self._guardar()
        return self.d

    def actual(self, ahora=None):
        """La nota vigente ({'tipo', 'vence', 'desde', 'frase'}) o None (si venció, la borra)."""
        ahora = self.reloj() if ahora is None else ahora
        with self.lock:
            d = self.d
            if not d or d.get('tipo') not in TIPOS:
                return None
            if float(d.get('vence') or 0) <= ahora:
                self.d = {}
                self._guardar()
                return None
            return dict(d)

    def tipo(self, ahora=None):
        d = self.actual(ahora)
        return d['tipo'] if d else None

    def borrar(self):
        with self.lock:
            habia = bool(self.d and self.d.get('tipo') in TIPOS and float(self.d.get('vence') or 0) > self.reloj())
            self.d = {}
            self._guardar()
        return habia


_OBJ = {'o': None}


def obj():
    """La nota compartida (claudia.py y funciones_dia.py usan la misma)."""
    if _OBJ['o'] is None:
        _OBJ['o'] = NotaDia()
    return _OBJ['o']


def usar_archivo(archivo):
    """Pruebas: la nota va a otro archivo (tmp\\...), nunca a memoria\\."""
    _OBJ['o'] = NotaDia(archivo)
    return _OBJ['o']


# ---------------------------------------------------------------------------------------------- textos
def linea_prompt(ahora=None, nota=None):
    """'[Nota del día: el usuario está cansado: sé breve, suave y tranquila.]\\n' o ''."""
    d = nota if nota is not None else obj().actual(ahora)
    if not d or d.get('tipo') not in PROMPT:
        return ''
    return '[Nota del día: el usuario %s.]\n' % PROMPT[d['tipo']]


def hora_txt(ts):
    t = dt.datetime.fromtimestamp(ts)
    hoy = dt.date.today()
    if t.date() == hoy and t.hour == 23 and t.minute == 59:
        return 'hasta la medianoche'
    hhmm = '%d:%02d' % (t.hour, t.minute)
    return ('hasta las %s' % hhmm) if t.date() == hoy else ('hasta mañana a las %s' % hhmm)


def frase_poner(tipo, vence, azar=None):
    azar = azar or random
    if tipo == 'triste':
        return frase_animo(azar)
    base = azar.choice(RESPUESTA.get(tipo) or RESPUESTA['suave'])
    t = dt.datetime.fromtimestamp(vence)
    if not (t.hour == 23 and t.minute == 59):
        base += ' Lo dejo %s.' % hora_txt(vence)
    return base


def frase_ver(d):
    if not d:
        return FRASE_SIN_NOTA
    return 'Tengo anotado que hoy %s, %s. Si ya se te pasó, dime "olvida la nota".' % (
        NOMBRE.get(d['tipo'], 'necesitas que sea suave'), hora_txt(float(d['vence'])))


def frase_animo(azar=None, recientes=()):
    """Una frase de ánimo (sin repetir las recientes si se puede)."""
    nuevas = [f for f in ANIMO if f not in (recientes or ())] or ANIMO
    return (azar or random).choice(nuevas)
