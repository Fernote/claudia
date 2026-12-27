"""Temporizadores, alarmas y pomodoro (29-10). Sin Claude ni intérprete (lo llama funciones_dia.py).

Frases (normalizadas, sin tildes):
 - "pon un temporizador de 10 minutos", "timer de 30 segundos", "temporizador de una hora y media para los fideos",
 "avísame en 5 minutos", "cuenta 3 minutos".
 - "¿cuánto le queda al temporizador?", "¿cuánto falta?" (solo con algo andando), "¿qué alarmas tengo?".
 - "cancela el temporizador", "quita la alarma", "cancela todas las alarmas".
 - "despiértame a las 8", "pon una alarma a las 7:30", "alarma mañana a las 6 y media", "alarma en 20 minutos".
 - "pomodoro" / "empieza un pomodoro" (25 min de trabajo y 5 de descanso, en ciclo), "pomodoro de 50 minutos",
 "¿cuánto le queda al pomodoro?", "para el pomodoro".
Todo queda en memoria\\temporizadores.json (si Claudia se reinicia, lo que estaba andando sigue; lo que venció mientras
estaba cerrado se avisa como atrasado).
Los recordatorios con texto ("recuérdame llamar a Ana a las 5") siguen en pc.py: aquí solo hay tiempo y sonido.
"""
import datetime as dt
import json
import os
import re
import threading
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
ARCHIVO = os.path.join(BASE, 'memoria', 'temporizadores.json')
SONIDOS = {'alarma': r'C:\Windows\Media\Alarm01.wav', 'temporizador': r'C:\Windows\Media\Alarm02.wav',
           'pomodoro': r'C:\Windows\Media\Windows Notify Calendar.wav'}
MAX_SEG = 24 * 3600

NUMEROS = {'un': 1, 'una': 1, 'uno': 1, 'dos': 2, 'tres': 3, 'cuatro': 4, 'cinco': 5, 'seis': 6, 'siete': 7,
           'ocho': 8, 'nueve': 9, 'diez': 10, 'once': 11, 'doce': 12, 'trece': 13, 'catorce': 14, 'quince': 15,
           'dieciseis': 16, 'diecisiete': 17, 'dieciocho': 18, 'diecinueve': 19, 'veinte': 20, 'veinticinco': 25,
           'treinta': 30, 'cuarenta': 40, 'cuarenta y cinco': 45, 'cincuenta': 50, 'sesenta': 60, 'noventa': 90}
_NUM = r'(\d+(?:[.,]\d+)?|cuarenta y cinco|' + '|'.join(sorted((k for k in NUMEROS if k != 'cuarenta y cinco'),
                                                               key=len, reverse=True)) + r')'
_DUR = re.compile(_NUM + r'\s*(horas?|hrs?|h|minutos?|mins?|m|segundos?|segs?|s)\b(\s+y\s+media)?')
_NOMBRES = re.compile(r'\b(claude|claudio|claudia|claude|claude|oye|porfa|por favor|po)\b')


def normalizar(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = re.sub(r'(\d)[:.](\d\d)\b', r'\1:\2', t)               # 7:30 / 7.30 se conservan
    t = re.sub(r'[^a-z0-9ñ: ]+', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


def _limpiar(n):
    return re.sub(r'\s+', ' ', _NOMBRES.sub(' ', normalizar(n))).strip()


def _num(x):
    x = x.replace(',', '.')
    try:
        return float(x)
    except ValueError:
        return float(NUMEROS.get(x, 0))


def duracion(n):
    """Segundos que nombra la frase ("10 minutos", "una hora y media", "media hora", "1 h 20 min") o 0."""
    n = _limpiar(n)
    total = 0.0
    if re.search(r'\bmedia hora\b', n):
        total += 1800
        n = re.sub(r'\bmedia hora\b', ' ', n)
    if re.search(r'\b(un )?cuarto de hora\b', n):
        total += 900
        n = re.sub(r'\b(un )?cuarto de hora\b', ' ', n)
    for m in _DUR.finditer(n):
        cant, unidad, media = _num(m.group(1)), m.group(2), m.group(3)
        if unidad.startswith('h'):
            total += cant * 3600 + (1800 if media else 0)
        elif unidad.startswith('m'):
            total += cant * 60 + (30 if media else 0)
        else:
            total += cant
    return int(round(total))


def duracion_hablada(seg):
    seg = int(round(seg))
    h, resto = divmod(seg, 3600)
    m, s = divmod(resto, 60)
    partes = []
    if h:
        partes.append('%d hora%s' % (h, '' if h == 1 else 's'))
    if m:
        partes.append('%d minuto%s' % (m, '' if m == 1 else 's'))
    if s and not h:
        partes.append('%d segundo%s' % (s, '' if s == 1 else 's'))
    if not partes:
        return 'unos segundos'
    return ' y '.join(partes) if len(partes) <= 2 else '%s, %s y %s' % tuple(partes)


def hora_hablada(ts, ahora=None):
    d = dt.datetime.fromtimestamp(ts)
    hoy = dt.datetime.fromtimestamp(ahora or time.time()).date()
    h = ('la una' if d.hour in (1, 13) else 'las %d' % d.hour) + (':%02d' % d.minute if d.minute else '')
    if d.date() == hoy:
        return 'a ' + h
    if d.date() == hoy + dt.timedelta(days=1):
        return 'mañana a ' + h
    return 'el %d/%d a %s' % (d.day, d.month, h)


# "a las 8", "a las 7:30", "para las 7 y media", "a las 6 de la mañana", "a las 8 am", "a las 20 horas"
_HORA = re.compile(r'\b(?:a|para|tipo|como a)\s+las?\s+(\d{1,2}|una|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|'
                   r'diez|once|doce)(?::(\d\d))?(?:\s+y\s+(media|cuarto|\d{1,2}|quince|veinte|cuarenta))?'
                   r'(?:\s+(?:horas?|hrs?|en punto))?(?:\s+(?:de|en|por)\s+la\s+(manana|tarde|noche|madrugada)|'
                   r'\s+([ap])\s?m\b)?')


def hora_de_alarma(n, ahora=None, despertar=False):
    """Timestamp de "a las 8" / "mañana a las 7:30" / "en 20 minutos" o None."""
    n = _limpiar(n)
    ahora_dt = dt.datetime.fromtimestamp(ahora or time.time())
    m_en = re.search(r'\b(?:en|dentro de)\s+(.+)$', n)
    if m_en and not _HORA.search(n):
        seg = duracion(m_en.group(1))
        if seg:
            return ahora_dt.timestamp() + seg
    m = _HORA.search(n)
    if not m:
        return None
    h = int(_num(m.group(1)))
    mi = int(m.group(2)) if m.group(2) else 0
    if m.group(3):
        mi = {'media': 30, 'cuarto': 15}.get(m.group(3)) or int(_num(m.group(3)))
    per = m.group(4) or {'a': 'manana', 'p': 'tarde'}.get(m.group(5) or '', '')
    if per in ('tarde', 'noche') and h < 12:
        h += 12
    if per in ('manana', 'madrugada') and h == 12:
        h = 0
    if h > 23 or mi > 59:
        return None
    sin_parte = re.sub(r'\b(?:de|en|por) la manana\b', ' ', n)          # "a las 7 de la mañana" no es "mañana"
    dias = 2 if re.search(r'\bpasado manana\b', sin_parte) else 1 if re.search(r'\bmanana\b', sin_parte) else 0
    base = (ahora_dt + dt.timedelta(days=dias)).replace(hour=h, minute=mi, second=0, microsecond=0)
    if dias == 0 and base <= ahora_dt:
        # "a las 9" a las 20:25: si no dijo mañana/tarde, la próxima vez que el reloj marque las 9
        if not per and h < 12 and not despertar and base + dt.timedelta(hours=12) > ahora_dt:
            base += dt.timedelta(hours=12)
        else:
            base += dt.timedelta(days=1)
    return base.timestamp()


# ------------------------------------------------------------------ entender (sin red, sin estado)
_VERBO_CANCELAR = r'(?:cancela\w*|quita\w*|borra\w*|elimina\w*|para|parale|deten\w*|apaga\w*|anula\w*|saca\w*|' \
                  r'termina\w*|stop|desactiva\w*|ya no quiero|cierra\w*|acaba\w*|finaliza\w*)'
# choques 30-10: "cierra el pomodoro" REINICIABA el pomodoro (no estaba "cierra") -> cierra/acaba/finaliza = parar
_CANCELAR = re.compile(r'\b' + _VERBO_CANCELAR + r'\b.*\b(temporizador(?:es)?|timers?|alarmas?|cronometro|'
                       r'cuenta regresiva)\b')
_POMO_PARAR = re.compile(r'\b' + _VERBO_CANCELAR + r'\b.*\bpomodoros?\b|^(?:ya )?no (?:mas )?pomodoros?$|'
                         r'\b(?:basta|se acabo|fin) (?:de|del)? ?(?:los |el )?pomodoros?\b')
_POMO_ESTADO = re.compile(r'\b(cuanto|cuanta|como va|como vamos)\b.*\bpomodoro\b')
_POMO = re.compile(r'\bpomodoros?\b')
_ESTADO = re.compile(r'\b(?:cuanto|cuanta|que tanto)\b.*\b(?:queda|falta|le queda|le falta)\b.*\b'
                     r'(temporizador|timer|alarma|cronometro|cuenta regresiva)\b|'
                     r'\b(?:cuanto|cuanta)\b.*\b(?:queda|falta)\b.*\b(?:para (?:que suene )?la alarma)\b')
_ESTADO_CORTO = re.compile(r'^(?:y )?(?:cuanto|cuanta) (?:tiempo )?(?:le |me )?(?:queda|falta)(?: todavia| aun)?$')
_LISTAR = re.compile(r'\b(?:que|cuales|cuantas|cuantos|tengo|hay)\b.*\b(alarmas|temporizadores|timers)\b'
                     r'(?: (?:tengo|hay|puestas?|puestos?|activas?|activos?|andando))?$')
_TEMPO = re.compile(r'\b(temporizador|timer|cronometro|cuenta regresiva)\b')
_AVISAME_EN = re.compile(r'^(?:avisame|me avisas|avisa|avisame cuando pasen|cuenta|contame|cuentame) '
                         r'(?:en |por |unos |dentro de )?(.+)$')
_ALARMA = re.compile(r'\b(despiertame|despertame|despiertenme|levantame|despierteme)\b|\balarmas?\b')


def _nombre_temporizador(n):
    m = re.search(r'\bpara (?:el |la |los |las |mi |mis |sacar |apagar )?([a-zñ][a-zñ ]{1,30})$', n)
    if not m:
        return ''
    x = m.group(1).strip()
    if _DUR.search(x) or re.search(r'\b(las?|minutos?|horas?|segundos?|que|cuando)\b', x):
        return ''
    return x


def entender(texto, hay_activos=False):
    """(accion, datos) o None. accion: temporizador | alarma | cancelar | estado | listar | pomodoro |
 pomodoro_parar | pomodoro_estado | falta_duracion | falta_hora."""
    n = _limpiar(texto)
    if not n or len(n.split()) > 16:
        return None
    if _POMO.search(n):
        if _POMO_PARAR.search(n):
            return ('pomodoro_parar', None)
        if _POMO_ESTADO.search(n):
            return ('pomodoro_estado', None)
        if re.search(r'\b(que es|que significa|explica)\b', n):
            return None
        seg = duracion(n)
        return ('pomodoro', {'trabajo': seg or None})
    if _CANCELAR.search(n):
        m = _CANCELAR.search(n)
        if re.search(r'\b(?:del|al|el) aire\b', n) and not m.group(1).startswith('alarma'):
            return None             # 26-11: "cancela el temporizador del aire" = el del aire (aire_pieza.py)
        tipo = 'alarma' if m.group(1).startswith('alarma') else 'temporizador'
        return ('cancelar', {'tipo': tipo, 'todas': bool(re.search(r'\b(todas?|todos)\b', n))})
    if _ESTADO.search(n):
        return ('estado', None)
    if _ESTADO_CORTO.match(n) and hay_activos:
        return ('estado', None)
    if _LISTAR.search(n) and not re.search(r'\b(pon|ponme|crea|programa)\b', n):
        return ('listar', None)
    if _ALARMA.search(n):
        if re.search(r'\b(suena|sono|sonar|apaga la alarma del|que es una)\b', n) and not re.search(
                r'\b(pon|ponme|programa|crea|activa)\b', n):
            return None
        despertar = bool(re.search(r'\b(despiertame|despertame|despiertenme|levantame|despierteme)\b', n))
        return ('alarma', {'despertar': despertar, 'frase': n})
    if _TEMPO.search(n):
        seg = duracion(n)
        if not seg:
            if re.search(r'\b(pon|ponme|crea|activa|programa|inicia|empieza)\b', n) or n in ('temporizador', 'timer'):
                return ('falta_duracion', None)
            return None
        return ('temporizador', {'seg': seg, 'nombre': _nombre_temporizador(n)})
    m = _AVISAME_EN.match(n)
    if m:
        resto = m.group(1)
        seg = duracion(resto)
        # "avísame en 10 minutos" sí; "avísame si el Ryzen baja de 170 mil" / "cuéntame un chiste" no
        if seg and re.fullmatch(r'(?:' + _DUR.pattern + r'|media hora|un cuarto de hora|y|\s)+', resto):
            return ('temporizador', {'seg': seg, 'nombre': ''})
    return None


# ------------------------------------------------------------------ estado guardado
class Temporizadores:
    def __init__(self, archivo=ARCHIVO, reloj=time.time):
        self.archivo = archivo
        self.reloj = reloj
        self.lock = threading.RLock()
        self.items = []                     # [{'id', 'tipo': temporizador|alarma, 'fin', 'dur', 'nombre', 'despertar'}]
        self.pomodoro = None                # {'fase': trabajo|descanso, 'fin', 'trabajo', 'descanso', 'ciclo'}
        self._cargar()

    def _cargar(self):
        try:
            with open(self.archivo, encoding='utf-8') as f:
                d = json.load(f)
            self.items = [x for x in d.get('items', []) if isinstance(x, dict) and x.get('fin')]
            self.pomodoro = d.get('pomodoro') if isinstance(d.get('pomodoro'), dict) else None
        except Exception:
            self.items, self.pomodoro = [], None

    def _guardar(self):
        try:
            os.makedirs(os.path.dirname(self.archivo), exist_ok=True)
            tmp = self.archivo + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump({'items': self.items, 'pomodoro': self.pomodoro}, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.archivo)
        except Exception:
            pass

    def activos(self):
        return bool(self.items or self.pomodoro)

    def _id(self):
        return '%x' % int(self.reloj() * 1000)

    # --- temporizador
    def agregar_temporizador(self, seg, nombre=''):
        if seg <= 0:
            return '¿De cuánto pongo el temporizador?'
        if seg > MAX_SEG:
            return 'Puedo poner temporizadores de hasta 24 horas. Para más, mejor una alarma.'
        with self.lock:
            self.items.append({'id': self._id(), 'tipo': 'temporizador', 'fin': self.reloj() + seg, 'dur': seg,
                               'nombre': nombre})
            self._guardar()
        return 'Listo, temporizador de %s%s.' % (duracion_hablada(seg), ' para %s' % nombre if nombre else '')

    # --- alarma
    def agregar_alarma(self, cuando, despertar=False):
        if not cuando:
            return ('¿A qué hora te despierto? Dime, por ejemplo: despiértame a las 7 y media.' if despertar else
                    '¿A qué hora pongo la alarma? Dime, por ejemplo: pon una alarma a las 7 y media.')
        with self.lock:
            for x in self.items:
                if x['tipo'] == 'alarma' and abs(x['fin'] - cuando) < 60:
                    return 'Ya tienes una alarma %s.' % hora_hablada(x['fin'], self.reloj())
            self.items.append({'id': self._id(), 'tipo': 'alarma', 'fin': cuando, 'despertar': bool(despertar)})
            self._guardar()
        falta = cuando - self.reloj()
        extra = ' (en %s)' % duracion_hablada(falta) if falta < 3 * 3600 else ''
        return ('Listo, te despierto %s%s.' if despertar else 'Listo, alarma %s%s.') % (
            hora_hablada(cuando, self.reloj()), extra)

    # --- cancelar / estado
    def cancelar(self, tipo='temporizador', todas=False):
        with self.lock:
            de_tipo = sorted((x for x in self.items if x['tipo'] == tipo), key=lambda x: x['fin'])
            if not de_tipo:
                if tipo == 'temporizador' and self.pomodoro:
                    return self.parar_pomodoro()
                return 'No tienes %s.' % ('alarmas puestas' if tipo == 'alarma' else 'temporizadores andando')
            quitar = de_tipo if todas else de_tipo[:1]
            ids = {x['id'] for x in quitar}
            self.items = [x for x in self.items if x['id'] not in ids]
            self._guardar()
        if len(quitar) > 1:
            return 'Listo, cancelé %d %s.' % (len(quitar), 'alarmas' if tipo == 'alarma' else 'temporizadores')
        x = quitar[0]
        if tipo == 'alarma':
            return 'Listo, cancelé la alarma %s.' % hora_hablada(x['fin'], self.reloj())
        quedan = len(de_tipo) - 1
        return 'Listo, cancelé el temporizador%s.%s' % (
            ' de %s' % x['nombre'] if x.get('nombre') else ' de %s' % duracion_hablada(x.get('dur') or 0),
            ' Te queda %d más.' % quedan if quedan else '')

    def estado(self):
        ahora = self.reloj()
        with self.lock:
            partes = []
            for x in sorted(self.items, key=lambda x: x['fin']):
                falta = max(0, x['fin'] - ahora)
                if x['tipo'] == 'temporizador':
                    partes.append('al temporizador%s le quedan %s' % (
                        ' de %s' % x['nombre'] if x.get('nombre') else '', duracion_hablada(falta)))
                else:
                    partes.append('la alarma suena %s' % hora_hablada(x['fin'], ahora))
            if self.pomodoro:
                p = self.pomodoro
                partes.append('al %s del pomodoro le quedan %s' % (
                    'trabajo' if p['fase'] == 'trabajo' else 'descanso', duracion_hablada(max(0, p['fin'] - ahora))))
        if not partes:
            return 'No tienes temporizadores ni alarmas andando.'
        texto = '; '.join(partes[:4])
        return texto[0].upper() + texto[1:] + '.'

    def listar(self):
        return self.estado()

    def proximas(self, desde, hasta):
        """Alarmas entre dos timestamps (para la rutina de buenas noches)."""
        with self.lock:
            return sorted((x for x in self.items if x['tipo'] == 'alarma' and desde <= x['fin'] < hasta),
                          key=lambda x: x['fin'])

    # --- pomodoro
    def iniciar_pomodoro(self, trabajo_min=25, descanso_min=5):
        trabajo_min = max(1, min(180, int(trabajo_min)))
        descanso_min = max(1, min(60, int(descanso_min)))
        with self.lock:
            otra = bool(self.pomodoro)
            self.pomodoro = {'fase': 'trabajo', 'fin': self.reloj() + trabajo_min * 60, 'trabajo': trabajo_min,
                             'descanso': descanso_min, 'ciclo': 1}
            self._guardar()
        return '%s pomodoro: %d minutos de trabajo y después %d de descanso. ¡A darle!' % (
            'Reinicié el' if otra else 'Empieza el', trabajo_min, descanso_min)

    def parar_pomodoro(self):
        with self.lock:
            if not self.pomodoro:
                return 'No hay ningún pomodoro andando.'
            ciclos = self.pomodoro.get('ciclo', 1)
            self.pomodoro = None
            self._guardar()
        return 'Listo, paré el pomodoro. Hiciste %d ciclo%s.' % (ciclos, '' if ciclos == 1 else 's')

    def estado_pomodoro(self):
        with self.lock:
            p = self.pomodoro
            if not p:
                return 'No hay ningún pomodoro andando. Para empezar uno di: pomodoro.'
            return 'Vas en el ciclo %d: al %s le quedan %s.' % (
                p.get('ciclo', 1), 'trabajo' if p['fase'] == 'trabajo' else 'descanso',
                duracion_hablada(max(0, p['fin'] - self.reloj())))

    # --- vencidos (lo llama el vigilante cada segundo)
    def vencidos(self):
        """Lista de avisos {'tipo', 'frase', 'sonido', 'despertar'} de lo que terminó; los saca o avanza el pomodoro."""
        ahora = self.reloj()
        avisos = []
        with self.lock:
            cambio = False
            quedan = []
            for x in self.items:
                if x['fin'] > ahora:
                    quedan.append(x)
                    continue
                cambio = True
                atraso = ahora - x['fin']
                if x['tipo'] == 'alarma':
                    h = time.localtime(x['fin'])
                    hora = '%d:%02d' % (h.tm_hour, h.tm_min) if h.tm_min else '%d' % h.tm_hour
                    if atraso > 600:
                        frase = 'Tenías una alarma a las %s, pero sonó mientras yo no estaba.' % hora
                    elif x.get('despertar'):
                        frase = '¡Despierta! Son las %s, tu alarma.' % hora
                    else:
                        frase = '¡Son las %s! Tu alarma.' % hora
                    avisos.append({'tipo': 'alarma', 'frase': frase, 'sonido': atraso <= 600, 'despertar': True})
                else:
                    que = ' de %s' % x['nombre'] if x.get('nombre') else ' de %s' % duracion_hablada(x.get('dur') or 0)
                    if atraso > 120:
                        frase = 'Mientras no estaba terminó tu temporizador%s.' % que
                    else:
                        frase = '¡Terminó el temporizador%s!' % que
                    avisos.append({'tipo': 'temporizador', 'frase': frase, 'sonido': atraso <= 120,
                                   'despertar': True})
            self.items = quedan
            p = self.pomodoro
            if p and p['fin'] <= ahora:
                cambio = True
                if ahora - p['fin'] > 30 * 60:
                    self.pomodoro = None
                    avisos.append({'tipo': 'pomodoro', 'frase': 'El pomodoro quedó cortado mientras no estaba.',
                                   'sonido': False, 'despertar': False})
                elif p['fase'] == 'trabajo':
                    p.update(fase='descanso', fin=ahora + p['descanso'] * 60)
                    avisos.append({'tipo': 'pomodoro', 'sonido': True, 'despertar': True,
                                   'frase': '¡Terminó el pomodoro %d! Descansa %d minutos.' % (p['ciclo'], p['descanso'])})
                else:
                    p.update(fase='trabajo', fin=ahora + p['trabajo'] * 60, ciclo=p.get('ciclo', 1) + 1)
                    avisos.append({'tipo': 'pomodoro', 'sonido': True, 'despertar': True,
                                   'frase': '¡Se acabó el descanso! Pomodoro %d: %d minutos de trabajo.' % (
                                       p['ciclo'], p['trabajo'])})
            if cambio:
                self._guardar()
        return avisos


def sonar(tipo):
    """Sonido de Windows (asíncrono, por la salida predeterminada). Nunca falla hacia afuera."""
    try:
        import winsound
        ruta = SONIDOS.get(tipo) or SONIDOS['temporizador']
        if not os.path.exists(ruta):
            ruta = SONIDOS['alarma']
        winsound.PlaySound(ruta, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        return True
    except Exception:
        return False
