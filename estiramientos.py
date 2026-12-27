"""Estiramientos obligados (02-12, pedido del usuario: "que me obligue a hacer los ejercicios de estiramiento, a veces
me los skipeo"; respaldos `_antes_estiramientos_20261202`; historial "Estiramientos obligados (02-12)").

TODO LOCAL, 0 tokens. Se engancha a lo que ya existía:
 - cuidados.py avisa la pausa ('pc' o 'agua') -> se abre un TURNO de estiramientos (y la chibi guía la pausa activa
 de vida_chibi.py, como antes).
 - Si dice "después", "ahora no", "sáltalo" o la ignora, Claude vuelve a insistir a los `estiramientos_insistir_min`
 (5, luego 10, 10...) minutos, hasta `estiramientos_max_insistencias` (3) veces, cada vez más firme y con la
 personalidad activa (tsundere reta, yandere celosa...). Al final la cuenta como SALTADA.
 - "Ya los hice" / "ya terminé" solo cuenta si es creíble:
 * Con la cámara viva (camara.py, fotos de vida) se mira el tronco de arriba con MediaPipe Pose: brazos arriba,
 manos en la nuca, codos sobre los hombros, una mano bien alta, inclinarse a un lado, girar el torso o el
 cuello, o pararse. SENTADO VALE (corrección del usuario: "los puedo hacer sentado"). Si la cámara lo vio todo
 el rato sin moverse: "No te vi estirarte, no me engañes" y sigue insistiendo.
 * Sin cámara (apagada, tapada o sin fotos): confía, pero pregunta "¿Seguro? ¿Brazos, cuello y espalda?".
 - No insiste (espera): juego, transmisión, reunión, video o pantalla completa, Claude dormida o muda, hablando por
 el celular o lejos del PC. El fin de semana no abre turnos salvo `estiramientos_finde`.
 - "Hoy no puedo, me duele la espalda" = libre por hoy (se guarda: sobrevive a un reinicio).
 - Contador del día y de la semana (memoria\\estiramientos.json): "¿cuántos estiramientos llevo?" y el cierre del día.
Todo lo que mide (reloj, cámara, bloqueos) se inyecta: las pruebas no dependen del reloj real ni de la cámara.
"""
import os
import random
import re
import threading
import time
import unicodedata
from collections import deque

try:
    import archivo_seguro
except Exception:                       # pragma: no cover
    archivo_seguro = None
try:
    import si_no
except Exception:                       # pragma: no cover
    si_no = None

BASE = os.path.dirname(os.path.abspath(__file__))
RUTA = os.path.join(BASE, 'memoria', 'estiramientos.json')

DEFECTOS = {
    'estiramientos_obligar': True,          # insistir hasta que los haga (si no, solo el aviso de cuidados)
    'estiramientos_insistir_min': [5, 10],  # minutos hasta cada insistencia (el último se repite)
    'estiramientos_max_insistencias': 3,    # después de esto la cuenta como saltada
    'estiramientos_finde': False,           # sábado y domingo también (si no, ese día no insiste)
    'estiramientos_camara': True,           # mirar con la cámara viva si de verdad estiró
    'estiramientos_respuesta_s': 180,       # cuánto espera la respuesta a "¿después?" / "¿seguro?"
    'estiramientos_umbral_mov': 3.0,        # puntos de movimiento para darlo por hecho (ver Movimiento)
    'estiramientos_cierre_dia': True,       # contarlo en el cierre del día
    'estiramientos_dias_guardar': 60,
}


def conf(cfg, k):
    v = (cfg or {}).get(k, DEFECTOS[k])
    return DEFECTOS[k] if v is None else v


def _norm(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9ñ ]', ' ', t)).strip()


# ================================================================== frases
# Por tipo y personalidad (clave = pers_activa() de Claudia). 'insistir' tiene 3 niveles (cada vez más firme).
F = {
    'propuesta': {
        'normal': ['Y esta vez no te los saltes: brazos arriba, cuello y espalda. Dime "listo" cuando termines.',
                   'Hora de estirar, ¿ya? Brazos, cuello y espalda. Avísame con un "listo".'],
        'tsundere': ['Y no te hagas el loco con los estiramientos, baka. Brazos arriba. Dime "listo" cuando termines.'],
        'yandere': ['Ahora estira para mí, ¿ya? Brazos, cuello y espalda... te estoy mirando, ehehe~'],
        'sensei': ['Ahora los estiramientos: brazos, cuello y espalda. Me avisas con un "listo".'],
        'kuudere': ['Estiramientos. Brazos, cuello, espalda. Dime "listo".'],
        'genki': ['¡Y ahora a estirar! ¡Brazos arriba, cuello y espalda! ¡Dime "listo"!'],
        'mayordoma': ['Le ruego que haga sus estiramientos: brazos, cuello y espalda. Avíseme al terminar.'],
        'claude': ['Ahora a estirar brazos, cuello y espalda, arinsu. Dime "listo".'],
    },
    'insistir': {
        'normal': [
            ['Oye, todavía no estiras. Brazos arriba, un minutito, ¿ya?',
             'Te recuerdo los estiramientos: un minuto y quedas como nuevo.'],
            ['Ya van dos veces que te lo digo: los estiramientos no se saltan. ¡Vamos, ahora!',
             'No me hagas insistir más: brazos, cuello y espalda. Ahora.'],
            ['Última vez que te lo pido por las buenas: párate o estira ahí mismo, un minuto. Tu espalda me lo va a agradecer.',
             'Tercera vez. No te voy a dejar en paz hasta que estires. ¡Ahora sí!'],
        ],
        'tsundere': [
            ['Oye, ¿y los estiramientos? N-no es que me importe, pero hazlos, baka.'],
            ['¡Mou~! Ya van dos veces. ¿Te crees de piedra? ¡Estira ahora, baka!'],
            ['¡Urusai, no quiero excusas! ¡Brazos arriba YA! Después no te quejes de la espalda, baka.'],
        ],
        'yandere': [
            ['¿Y mis estiramientos? Los haces por mí, ¿cierto? Ehehe~'],
            ['Me estás ignorando... no me gusta que me ignores. Estira ahora, conmigo.'],
            ['Tercera vez... Si no estiras, me voy a poner muy, muy celosa de ese computador. Hazlo ahora, por mí~'],
        ],
        'brujita': [
            ['Mi bola de cristal dice que no has estirado. ¡Hechizo de estiramiento, ya!'],
            ['Dos veces, eh. Si no estiras te convierto en sapito... ¡un sapito con buena espalda!'],
            ['Último hechizo: brazos arriba ahora mismo o el caldero se enoja, jeje.'],
        ],
        'sensei': [
            ['Recordatorio de profe: los estiramientos siguen pendientes. Un minuto basta.'],
            ['Segunda vez. Sentado ocho horas, la espalda lo cobra: estira ahora, por favor.'],
            ['Tercera vez. Esto no es opcional: brazos, cuello y espalda, ahora. Te espero.'],
        ],
        'kuudere': [['Estiramientos. Pendientes.'], ['Segunda vez. Hazlos.'], ['Tercera. Ahora.']],
        'genki': [
            ['¡Ey, ey! ¡Faltan los estiramientos! ¡Vamos, vamos!'],
            ['¡Segunda vez! ¡Arriba esos brazos, que se te duerme el cuerpo!'],
            ['¡Tercera vez! ¡No me rindo! ¡A estirar con toda la energía!'],
        ],
        'mayordoma': [
            ['Disculpe, aún tiene pendientes sus estiramientos.'],
            ['Con todo respeto, insisto: sus estiramientos, por favor.'],
            ['Debo ser firme esta vez: le ruego que estire ahora mismo.'],
        ],
        'claude': [
            ['Te recuerdo los estiramientos: un minuto de pausa ayuda a pensar mejor.'],
            ['Segunda vez: sigues sin estirar. Te propongo hacerlo ahora.'],
            ['Tercera vez. Lo digo en serio: un minuto de estiramiento, ahora.'],
        ],
    },
    'posponer': {
        'normal': ['Ya, en {m} minutos te lo vuelvo a pedir. No creas que se me olvida.',
                   'Bueno, {m} minutos. Pero vuelvo, eh.'],
        'tsundere': ['Hmph, {m} minutos. Ni uno más, baka.', 'Ya, ya, {m} minutos. No es que me importe... pero vuelvo.'],
        'yandere': ['Está bien... {m} minutos. Pero yo no me olvido de nada, ehehe~'],
        'sensei': ['De acuerdo, {m} minutos. Después no hay más excusas.'],
        'kuudere': ['{m} minutos.'],
        'genki': ['¡Okey! ¡En {m} minutos vuelvo con todo!'],
        'mayordoma': ['Como diga. Se lo recordaré en {m} minutos.'],
        'claude': ['Ya, {m} minutos, arinsu.'],
    },
    'no_te_vi': {
        'normal': ['Mmm... no te vi estirarte. No me engañes, ¿ya? Un minutito y listo.',
                   'Te estaba mirando y no te vi moverte. Hazlos de verdad, aunque sea sentado.'],
        'tsundere': ['¡No te vi estirarte, mentiroso! ¿Crees que no me fijo? Hazlos de verdad, baka.'],
        'yandere': ['Te estaba mirando todo el rato... y no te moviste. No me mientas a mí, ¿ya? Ehehe~'],
        'sensei': ['No te vi moverte. Sentado también vale, pero hay que hacerlos de verdad.'],
        'kuudere': ['No te vi moverte. Otra vez.'],
        'genki': ['¡Eh! ¡No te vi moverte! ¡Así no vale!'],
        'mayordoma': ['Disculpe, pero no le vi estirarse. Le ruego que los haga.'],
        'claude': ['No te vi moverte, arinsu. Nada de trampas.'],
    },
    'hecho_visto': {
        'normal': ['¡Eso! Te vi estirarte. Anotado.', '¡Bien! Te vi moverte, cuenta como hecho.'],
        'tsundere': ['Hmph, sí te vi estirarte. Bien... n-no es que me alegre.'],
        'yandere': ['Te vi estirarte, ehehe~ así me gusta.'],
        'sensei': ['Muy bien, te vi estirar. Aprobado.'],
        'kuudere': ['Te vi. Bien.'],
        'genki': ['¡Te vi! ¡Genial!'],
        'mayordoma': ['Le vi estirarse. Muy bien hecho.'],
        'claude': ['¡Te vi estirarte, arinsu!'],
    },
    'hecho': {
        'normal': ['¡Bien hecho! Anotado.', '¡Listo! Anotado.'],
        'tsundere': ['Hmph, anotado. No estuvo tan mal.'],
        'yandere': ['Anotado~ así te cuido yo.'],
        'kuudere': ['Anotado.'],
        'genki': ['¡Anotado! ¡Bien!'],
        'claude': ['Anotado, arinsu.'],
    },
    'confirmar': {
        'normal': ['¿Seguro? ¿Estiraste brazos, cuello y espalda?', '¿Seguro que los hiciste? Dime que sí.'],
        'tsundere': ['¿Seguro, seguro? Mírame a los ojos... ¿los hiciste?'],
        'yandere': ['¿De verdad? No me mentirías a mí, ¿cierto?'],
        'kuudere': ['¿Seguro?'],
        'claude': ['¿Seguro, arinsu?'],
    },
    'saltada': {
        'normal': ['Bueno, esta te la anoto como saltada. En la próxima no te salvas.'],
        'tsundere': ['Hmph. Saltada. Y la anoto, que lo sepas, baka.'],
        'yandere': ['Te la anoto como saltada... y no me olvido, ehehe~'],
        'sensei': ['La anoto como saltada. En la próxima, sin excusas.'],
        'kuudere': ['Saltada. Anotado.'],
        'claude': ['Saltada, arinsu. La anoto.'],
    },
    'excusa': {
        'normal': ['Ya, hoy no te insisto más. Cuídate {p}, ¿ya?', 'Entendido, hoy te dejo tranquilo. Cuídate {p}.'],
        'tsundere': ['Hmph... ya, hoy te salvas. Cuídate {p}, baka. N-no es que me preocupe.'],
        'yandere': ['Ay no... hoy descansa. Cuídate {p}, que eres mío.'],
        'sensei': ['De acuerdo, hoy descansa. Si {p} sigue molestando, mejor consulta.'],
        'kuudere': ['Entendido. Hoy no.'],
        'mayordoma': ['Por supuesto. Hoy no insistiré. Cuídese {p}.'],
        'claude': ['Ya, hoy no, arinsu. Cuídate {p}.'],
    },
}
NIVELES = 3


def frase(tipo, clave='normal', azar=random, nivel=1, **datos):
    tabla = F[tipo]
    lista = tabla.get(clave) or tabla['normal']
    if tipo == 'insistir':
        lista = lista[max(0, min(len(lista), nivel) - 1)]
    t = azar.choice(lista)
    try:
        return t.format(**datos)
    except Exception:
        return t


# ================================================================== voz
_PREF = r'^(?:(?:oye|ya|bueno|claude|mmm|eh|ah|ay|pucha|uf|no se|si|ya po|ok|okey)\s)*'
_EST = r'(?:(?:los |las |mis |la |el )?(?:estiramientos?|elongaciones?|ejercicios?(?: de estiramiento)?|pausa(?: activa)?))'
POSPONER = re.compile(_PREF + r'(?:despues|ahora no|ahorita no|todavia no|aun no|mas rato|mas tarde|al rato|luego|'
                      r'en (?:un )?(?:rato|ratito|momento|rato mas)|saltalo|saltatelo|saltala|saltalos|saltemoslo|'
                      r'(?:me los |me la )?salto|salta(?:te|r)? ' + _EST + r'|no quiero(?: estirar(?:me)?| hacerlos'
                      r'| hacer ' + _EST + r')?|no tengo ganas|paso|dejalo|dejalo para despues|espera|esperate|'
                      r'dame (?:un|unos) (?:rato|ratito|minuto|minutos|segundo)|estoy (?:ocupado|trabajando|en algo)|'
                      r'ahora no puedo|no puedo ahora|despues lo hago|lo hago despues|los hago despues)\b')
POSPONER_EXPLICITO = re.compile(_PREF + r'(?:(?:despues|mas rato|luego|mas tarde) (?:hago|te hago) ' + _EST + r'|'
                                r'salta(?:te|r)? ' + _EST + r'|no quiero (?:hacer )?' + _EST + r'|'
                                r'ahora no (?:puedo )?(?:estirar(?:me)?|hacer ' + _EST + r'))\b')
HECHO = re.compile(_PREF + r'(?:ya )?(?:los hice|las hice|lo hice|la hice|listo|ya esta|hecho|termine|ya termine|'
                   r'ya cumpli|cumpli|ya me estire|me estire|ya estire|estire|ya los hice|ya hice ' + _EST + r'|'
                   r'hice ' + _EST + r')(?: (?:claude|ya|todo|todos|recien|gracias|po|oye|los estiramientos|'
                   r'la pausa|y)){0,3}$')
HECHO_EXPLICITO = re.compile(_PREF + r'(?:ya )?(?:hice ' + _EST + r'|me estire|estire|termine ' + _EST + r'|'
                             r'(?:ya )?(?:hice|termine) (?:la |mi )?pausa activa)(?: (?:claude|ya|recien|todo))*$')
EXCUSA = re.compile(r'\b(?:me duele|me duelen|tengo dolor|dolor de|estoy lesionad[oa]|tengo una lesion|me lesione|'
                    r'me torci|tengo (?:un )?esguince|estoy enferm[oa]|me siento mal|hoy no puedo|hoy no (?:voy a )?'
                    r'(?:estirar|hacer(?:los)?|hacer ' + _EST + r'))\b')
EXCUSA_EXPLICITA = re.compile(_PREF + r'(?:hoy no (?:puedo |voy a )?(?:estirar(?:me)?|hacer(?: los)? ' + _EST + r')|'
                              r'hoy sin ' + _EST + r'|hoy no me hagas (?:estirar|hacer ' + _EST + r')|'
                              r'hoy dejame sin ' + _EST + r')\b')
PARTE = re.compile(r'\bme duelen? (?:el |la |los |las |mi |mis |un |una )?([a-zñ]+(?: [a-zñ]+)?)')
CONSULTA = re.compile(r'(?:cuant[oa]s (?:estiramientos|elongaciones|pausas activas|pausas de estiramiento|'
                      r'ejercicios de estiramiento|veces (?:me he |he )?estirado) (?:llevo|he hecho|hice|hecho|'
                      r'me (?:he )?saltado|me salte|van|llevamos|tengo|hoy|esta semana)|'
                      r'como voy con (?:los |mis )?estiramientos|cuant[oa]s (?:estiramientos|pausas) me (?:he )?saltado|'
                      r'cuant[oa]s (?:estiramientos|pausas activas) (?:me )?(?:quedan|faltan))')
OBLIGAR_ON = re.compile(_PREF + r'(?:obligame a (?:hacer )?(?:' + _EST + r'|estirar(?:me)?)|'
                        r'no me dejes saltar(?:me)? ' + _EST + r'|insiste con ' + _EST + r'|'
                        r'vuelve a obligarme a estirar(?:me)?)\b')
OBLIGAR_OFF = re.compile(_PREF + r'(?:no me obligues a (?:hacer )?(?:' + _EST + r'|estirar(?:me)?)|'
                         r'deja de obligarme a (?:hacer )?(?:' + _EST + r'|estirar(?:me)?)|'
                         r'no insistas con ' + _EST + r')\b')
FINDE_ON = re.compile(r'(?:fin(?:es)? de semana|el finde|los findes|sabados?|domingos?) (?:tambien )?'
                      r'(?:obligame|insiste|hazme hacer|quiero hacer) (?:a )?(?:hacer )?(?:' + _EST + r'|estirar(?:me)?)|'
                      r'(?:obligame|insiste) (?:a (?:hacer )?)?(?:' + _EST + r'|estirar(?:me)?) (?:tambien )?(?:los |el )?'
                      r'(?:fin(?:es)? de semana|finde|findes)')
FINDE_OFF = re.compile(r'(?:los |el )?(?:fin(?:es)? de semana|finde|findes) no (?:me obligues|insistas)|'
                       r'no me obligues a (?:hacer )?(?:' + _EST + r'|estirar(?:me)?) (?:los |el )?(?:fin(?:es)? de semana|finde|findes)')


def entender(texto, pregunta=None, turno=False):
    """Qué dijo el usuario sobre los estiramientos.
 pregunta: None | 'propuesta' | 'confirmar' (Claude acaba de pedírselos / preguntó "¿seguro?").
 turno: hay un turno abierto (le toca estirar).
 -> 'consulta' | 'obligar_on' | 'obligar_off' | 'finde_on' | 'finde_off' | 'excusa' | 'hecho' | 'posponer' |
 'si' | 'no' | None."""
    n = _norm(texto)
    if not n:
        return None
    if CONSULTA.search(n):
        return 'consulta'
    if FINDE_OFF.search(n):
        return 'finde_off'
    if FINDE_ON.search(n):
        return 'finde_on'
    if OBLIGAR_OFF.match(n):
        return 'obligar_off'
    if OBLIGAR_ON.match(n):
        return 'obligar_on'
    if EXCUSA_EXPLICITA.match(n):
        return 'excusa'
    if pregunta == 'confirmar':
        if EXCUSA.search(n):
            return 'excusa'
        if si_no is not None:
            if si_no.si(n, r'si|sip|claro|obvio|de verdad|en serio|los hice|si los hice|lo juro|te lo juro|seguro',
                        corto=r'ya|ok|okey|bueno|eso'):
                return 'si'
            if si_no.no(n, r'no|nop|mentira|la verdad no|no los hice|todavia no|aun no'):
                return 'no'
        elif re.match(r'^(?:si|sip|claro|obvio|seguro|de verdad)\b', n):
            return 'si'
        elif re.match(r'^(?:no|nop|mentira|la verdad no)\b', n):
            return 'no'
        if POSPONER.match(n) and len(n.split()) <= 8:
            return 'posponer'
        return None
    if HECHO_EXPLICITO.match(n):
        return 'hecho'
    if turno and POSPONER_EXPLICITO.match(n):
        return 'posponer'
    if pregunta == 'propuesta':
        if EXCUSA.search(n):
            return 'excusa'
        if len(n.split()) <= 8 and HECHO.match(n) and not re.search(r'\b(?:no|todavia|aun)\b', n):
            return 'hecho'
        if len(n.split()) <= 8 and POSPONER.match(n):
            return 'posponer'
    return None


def parte_del_cuerpo(texto):
    m = PARTE.search(_norm(texto))
    if not m:
        return 'tu cuerpo'
    p = m.group(1).split()[0]
    art = {'espalda': 'esa espalda', 'cuello': 'ese cuello', 'cabeza': 'esa cabeza', 'brazo': 'ese brazo',
           'hombro': 'ese hombro', 'hombros': 'esos hombros', 'mano': 'esa mano', 'muneca': 'esa muñeca',
           'rodilla': 'esa rodilla', 'pierna': 'esa pierna', 'piernas': 'esas piernas', 'guata': 'esa guata',
           'estomago': 'ese estómago', 'pie': 'ese pie', 'brazos': 'esos brazos', 'codo': 'ese codo'}
    return art.get(p, 'tu cuerpo')


# ================================================================== cámara: ¿se movió?
def _mediana(xs):
    xs = sorted(xs)
    if not xs:
        return None
    k = len(xs) // 2
    return xs[k] if len(xs) % 2 else (xs[k - 1] + xs[k]) / 2.0


class Movimiento:
    """Mira las fotos de vida de camara.py (cara cada ~2,5 s, cuerpo cada 5 s o 2,5 s con la orden "estirar") y suma
 PUNTOS de estiramiento desde `reiniciar(t)`. Vale sentado: cada foto del cuerpo suma (como mucho 2,5):
 brazos arriba 2 · manos en la nuca 2 · codo sobre el hombro 1,5 · una mano bien alta 1 ·
 inclinarse a un lado (hombros > 12° más inclinados que tu postura normal) 1 · girar el torso (hombros 25 % más
 angostos que lo normal) 1 · cuello (nariz corrida > 0,35 hombros de lo normal) 0,5.
 Pararse / salir de la foto >= 30 s con la cámara mandando fotos = 3 (también vale).
 Lo "normal" = mediana de tus fotos tranquilas (todas las fotos sin señal fuerte, hasta 150)."""

    def __init__(self, umbral=3.0):
        self.umbral = umbral
        self.base = deque(maxlen=150)
        self.reiniciar(0.0)

    def reiniciar(self, t):
        self.desde = t
        self.fotos = 0
        self.con_persona = 0
        self.cuerpos = 0
        self.puntos = 0.0
        self.senales = {}
        self.primera = None
        self.ultima_foto = None
        self.ultima_persona = None
        self.parado = False

    def _foto(self, t, persona):
        if t < self.desde:
            return
        self.fotos += 1
        if self.primera is None:
            self.primera = t
        self.ultima_foto = t
        if persona:
            self.con_persona += 1
            self.ultima_persona = t
        else:
            ref = self.ultima_persona if self.ultima_persona is not None else self.primera
            if not self.parado and ref is not None and t - ref >= 30:
                self.parado = True
                self._sumar('parado', 3.0)

    def _sumar(self, k, p):
        self.puntos += p
        self.senales[k] = self.senales.get(k, 0) + 1

    def evento(self, d, t):
        tipo = (d or {}).get('tipo')
        if tipo == 'cara':
            self._foto(t, bool(d.get('ok')))
        elif tipo == 'cuerpo':
            self.cuerpo(d, t)

    def senales_de(self, d):
        """[(señal, puntos)] de una foto del cuerpo comparada con lo normal."""
        out = []
        g = lambda k, x=None: d.get(k, x)
        if g('brazos_arriba'):
            out.append(('brazos', 2.0))
        if g('manos_nuca'):
            out.append(('nuca', 2.0))
        if (g('codo_alto') or -1) > 0.1 and not g('brazos_arriba'):
            out.append(('codos', 1.5))
        if (g('mano_alta') or -1) > 0.35 and not g('brazos_arriba'):
            out.append(('brazo', 1.0))
        if len(self.base) >= 6:
            b_inc = _mediana([x[0] for x in self.base if x[0] is not None])
            b_nx = _mediana([x[1] for x in self.base if x[1] is not None])
            b_an = _mediana([x[2] for x in self.base if x[2] is not None])
            if g('inclina') is not None and b_inc is not None and abs(g('inclina') - b_inc) > 12:
                out.append(('lado', 1.0))
            if g('ancho') is not None and b_an and g('ancho') < 0.75 * b_an:
                out.append(('giro', 1.0))
            if g('nariz_x') is not None and b_nx is not None and abs(g('nariz_x') - b_nx) > 0.35:
                out.append(('cuello', 0.5))
        return out

    def cuerpo(self, d, t):
        ok = bool(d and d.get('ok'))
        s = self.senales_de(d) if ok else []
        if ok and not s:
            self.base.append((d.get('inclina'), d.get('nariz_x'), d.get('ancho')))
        if t < self.desde:
            return
        self._foto(t, ok)
        if ok:
            self.cuerpos += 1
            suma = 0.0
            for k, p in s:
                self.senales[k] = self.senales.get(k, 0) + 1
                suma += p
            self.puntos += min(2.5, suma)

    def estado(self, t):
        """'movido' (puntos >= umbral) | 'quieto' (te vio >= 30 s sin ninguna señal) | 'sin_camara' (no llegan fotos)
 | 'dudoso' (algo se movió pero poco, o te vio muy poco)."""
        if self.puntos >= self.umbral:
            return 'movido'
        if self.fotos < 4 or self.ultima_foto is None or t - self.ultima_foto > 30:
            return 'sin_camara'
        if self.puntos < 1.0 and self.con_persona >= 8 and self.ultima_foto - (self.primera or t) >= 30:
            return 'quieto'
        return 'dudoso'

    def resumen(self):
        return 'puntos %.1f, fotos %d (con persona %d, cuerpo %d), señales %s' % (
            self.puntos, self.fotos, self.con_persona, self.cuerpos,
            ', '.join('%s x%d' % kv for kv in sorted(self.senales.items())) or 'ninguna')


# ================================================================== registro del día / semana
class Registro:
    """memoria\\estiramientos.json: {"dias": {"2026-12-02": {"hechas", "saltadas", "excusas", "no_te_vi"}},
 "libre": "2026-12-02" (hoy no insiste)}. El día empieza a las 5:00 (como cuidados.py)."""

    def __init__(self, ruta=RUTA, reloj=time.time, log=print, dias_guardar=60):
        self.ruta, self.reloj, self.log, self.dias_guardar = ruta, reloj, log, dias_guardar
        self.lock = threading.Lock()
        self.d = self._cargar()

    def _cargar(self):
        try:
            import json
            with open(self.ruta, encoding='utf-8') as f:
                d = json.load(f)
            if isinstance(d, dict) and isinstance(d.get('dias'), dict):
                return d
        except Exception:
            pass
        return {'dias': {}, 'libre': ''}

    def _guardar(self):
        try:
            os.makedirs(os.path.dirname(self.ruta), exist_ok=True)
            dias = sorted(self.d['dias'])
            for k in dias[:-self.dias_guardar]:
                self.d['dias'].pop(k, None)
            if archivo_seguro is not None:
                archivo_seguro.escribir_json(self.ruta, self.d, indent=1)
            else:                                   # pragma: no cover
                import json
                with open(self.ruta, 'w', encoding='utf-8') as f:
                    json.dump(self.d, f, ensure_ascii=False, indent=1)
        except Exception as e:
            self.log('Estiramientos: no pude guardar el registro (%s)' % e)

    def hoy(self, t=None):
        t = self.reloj() if t is None else t
        return time.strftime('%Y-%m-%d', time.localtime(t - 5 * 3600))

    def sumar(self, k, t=None):
        if k == 'hechas':
            self.ultimo_hecho = self.reloj() if t is None else t
        with self.lock:
            dia = self.d['dias'].setdefault(self.hoy(t), {})
            dia[k] = int(dia.get(k, 0)) + 1
            self._guardar()

    def dia(self, fecha):
        return dict(self.d['dias'].get(fecha) or {})

    def libre_hoy(self, t=None):
        return self.d.get('libre') == self.hoy(t)

    def poner_libre(self, t=None):
        with self.lock:
            self.d['libre'] = self.hoy(t)
            self.d['dias'].setdefault(self.hoy(t), {})
            self._guardar()

    def semana(self, t=None):
        """Totales desde el lunes de esta semana (incluido hoy)."""
        t = self.reloj() if t is None else t
        lt = time.localtime(t - 5 * 3600)
        tot = {}
        for i in range(lt.tm_wday + 1):
            f = time.strftime('%Y-%m-%d', time.localtime(t - 5 * 3600 - i * 86400))
            for k, v in (self.d['dias'].get(f) or {}).items():
                tot[k] = tot.get(k, 0) + int(v or 0)
        return tot


def _n(x, uno, varios):
    return '%d %s' % (x, uno if x == 1 else varios)


# ================================================================== el que insiste
class Estiramientos:
    """Un turno a la vez. Claudia lo crea con sus callbacks:
 decir(texto) · cfg() -> dict · clave() -> personalidad ('normal', 'tsundere'...) · bloqueo() -> '' o motivo ·
 guiar() -> True si la chibi empezó a guiar la pausa activa · terminar_guia() corta la guía sin hablar ·
 preguntar(tipo) deja la pregunta pendiente (pc_pendiente ('estiramientos', tipo, t)) · soltar_pregunta() ·
 camara_rapida() (orden "estirar" a la cámara) · finde(t) -> True si es sábado/domingo."""

    def __init__(self, decir, cfg=dict, clave=lambda: 'normal', bloqueo=lambda: '', guiar=lambda: False,
                 terminar_guia=lambda: None, preguntar=lambda tipo: True, soltar_pregunta=lambda: None,
                 camara_rapida=lambda: False, finde=None, log=print, reloj=time.time, azar=None, ruta=RUTA,
                 registro=None):
        self.decir_cb = decir
        self.cfg = cfg
        self.clave = clave
        self.bloqueo = bloqueo
        self.guiar = guiar
        self.terminar_guia = terminar_guia
        self.preguntar_cb = preguntar
        self.soltar_cb = soltar_pregunta
        self.camara_rapida = camara_rapida
        self.finde = finde or (lambda t: time.localtime(t).tm_wday >= 5)
        self.log = log
        self.reloj = reloj
        self.azar = azar or random.Random()
        self.reg = registro or Registro(ruta, reloj, log, int(conf(cfg(), 'estiramientos_dias_guardar')))
        self.mov = Movimiento(float(conf(cfg(), 'estiramientos_umbral_mov')))
        self.lock = threading.RLock()
        self.turno = None
        self.pregunta = None                # (tipo, t)
        self.bloqueo_log = ''
        self.hilo = None
        self.parar = False

    # --- ayudas
    def c(self, k):
        return conf(self.cfg(), k)

    def decir(self, texto):
        if texto:
            self.decir_cb(texto)

    def f(self, tipo, nivel=1, **datos):
        return frase(tipo, self.clave() or 'normal', self.azar, nivel, **datos)

    def intervalo_min(self, i):
        lista = self.c('estiramientos_insistir_min')
        if not isinstance(lista, (list, tuple)):
            lista = [lista]
        try:
            lista = [max(1.0, float(x)) for x in lista] or [5.0]
        except Exception:
            lista = [5.0, 10.0]
        return lista[max(0, min(i, len(lista) - 1))]

    def con_camara(self):
        return bool(self.c('estiramientos_camara'))

    def abierto(self):
        return self.turno is not None

    # --- preguntas pendientes
    def _preguntar(self, tipo, t):
        try:
            ok = self.preguntar_cb(tipo)
        except Exception:
            ok = False
        self.pregunta = (tipo, t) if ok is not False else None

    def _soltar(self):
        if self.pregunta is not None:
            self.pregunta = None
            try:
                self.soltar_cb()
            except Exception:
                pass

    # --- turno
    def _abrir(self, motivo, t):
        self.turno = {'t0': t, 'insist': 0, 'prox': t + self.intervalo_min(0) * 60, 'guiando': False,
                      'motivo': motivo}
        self.mov.umbral = float(self.c('estiramientos_umbral_mov'))
        self.mov.reiniciar(t)
        try:
            self.camara_rapida()
        except Exception:
            pass
        self.log('Estiramientos: turno abierto (%s)' % motivo)

    def _cerrar(self, como, t):
        tu, self.turno = self.turno, None
        self._soltar()
        if tu is not None and tu.get('guiando'):
            tu['guiando'] = False
        if como in ('hechas', 'saltadas', 'excusas'):
            self.reg.sumar(como, t)
        self.log('Estiramientos: turno cerrado (%s; %s)' % (como, self.mov.resumen()))

    def puede_abrir(self, t):
        """'' o por qué no se abre un turno (apagado, finde, libre hoy)."""
        if not self.c('estiramientos_obligar'):
            return 'apagado'
        if self.finde(t) and not self.c('estiramientos_finde'):
            return 'fin de semana'
        if self.reg.libre_hoy(t):
            return 'libre por hoy'
        if t - float(getattr(self.reg, 'ultimo_hecho', -1e18)) < 20 * 60:
            return 'estiró hace menos de 20 min'
        return ''

    def aviso_cuidados(self, tipo, guiada=False, ahora=None):
        """cuidados.py avisó la pausa ('pc' o 'agua'). guiada = la chibi ya empezó la pausa activa."""
        t = self.reloj() if ahora is None else ahora
        if tipo not in ('pc', 'agua'):
            return False
        with self.lock:
            if self.turno is not None:
                return False
            m = self.puede_abrir(t)
            if m:
                self.log('Estiramientos: no abro turno (%s)' % m)
                return False
            self._abrir('cuidados ' + tipo, t)
            self.turno['guiando'] = bool(guiada)
            if not guiada:
                self.decir(self.f('propuesta'))
            self._preguntar('propuesta', t)
            return True

    # --- lo que dice el usuario
    def responder(self, texto, ahora=None):
        """Respuesta con una pregunta pendiente (pc_pendiente 'estiramientos'). True si era para mí."""
        t = self.reloj() if ahora is None else ahora
        with self.lock:
            if self.pregunta is None:
                return False
            tipo, pt = self.pregunta
            if t - pt > float(self.c('estiramientos_respuesta_s')):
                self._soltar()
                return False
            que = entender(texto, tipo, self.turno is not None)
            if que is None or que in ('obligar_on', 'obligar_off', 'finde_on', 'finde_off', 'consulta'):
                self._soltar()                       # otra cosa: sigue su camino (el turno sigue abierto)
                return False
            return self._hacer(que, texto, t)

    def voz(self, texto, ahora=None, guia_activa=False):
        """Frases sueltas (sin pregunta pendiente): cuenta, obligar sí/no, finde, "hoy no puedo", "ya los hice"
 (con la palabra estiramientos), "salta los estiramientos". True si era para mí.
 guia_activa: la chibi está guiando: "ya me estiré" lo maneja la pausa activa (avisa el fin con al_terminar)."""
        t = self.reloj() if ahora is None else ahora
        with self.lock:
            que = entender(texto, None, self.turno is not None)
            if que is None or (guia_activa and que == 'hecho'):
                return False
            return self._hacer(que, texto, t)

    def _hacer(self, que, texto, t):
        self._soltar()
        if que == 'consulta':
            self.decir(self.resumen(t))
            return True
        if que in ('obligar_on', 'obligar_off', 'finde_on', 'finde_off'):
            return self._ajuste(que)
        if que == 'excusa':
            self.reg.poner_libre(t)
            if self.turno is not None:
                if self.turno.get('guiando'):
                    self._terminar_guia()
                self._cerrar('excusas', t)
            else:
                self.reg.sumar('excusas', t)
            self.decir(self.f('excusa', p=parte_del_cuerpo(texto)))
            return True
        if self.turno is None:
            if que == 'hecho':                       # sin turno: lo anoto igual (estiró por su cuenta)
                self.reg.sumar('hechas', t)
                self.decir(self.f('hecho'))
                return True
            return False
        if que == 'posponer':
            return self._posponer(t)
        if que == 'hecho':
            if self.turno.get('guiando'):
                self._terminar_guia()
            return self._evaluar('voz', t)
        if que == 'si':
            self._cerrar('hechas', t)
            self.decir(self.f('hecho'))
            return True
        if que == 'no':
            return self._posponer(t, hablar=True)
        return False

    def _ajuste(self, que):
        """Se guarda en memoria (cfg()); Claudia guarda config.json con guardar_cfg si lo tiene."""
        c = self.cfg()
        clave, valor, txt = {
            'obligar_on': ('estiramientos_obligar', True, 'Listo, no te voy a dejar saltarte los estiramientos.'),
            'obligar_off': ('estiramientos_obligar', False, 'Ya, dejo de insistir con los estiramientos. Solo te '
                            'aviso la pausa, como antes.'),
            'finde_on': ('estiramientos_finde', True, 'Listo, el fin de semana también te hago estirar.'),
            'finde_off': ('estiramientos_finde', False, 'Ya, el fin de semana no te insisto con los estiramientos.'),
        }[que]
        try:
            c[clave] = valor
            g = getattr(self, 'guardar_cfg', None)
            if g is not None:
                g(clave, valor)
        except Exception as e:
            self.log('Estiramientos: no pude guardar %s (%s)' % (clave, e))
        if que == 'obligar_off' and self.turno is not None:
            self._cerrar('apagado', self.reloj())
        self.decir(txt)
        return True

    def _terminar_guia(self):
        if self.turno is not None:
            self.turno['guiando'] = False
        try:
            self.terminar_guia()
        except Exception:
            pass

    def _posponer(self, t, hablar=True):
        tu = self.turno
        if tu.get('guiando'):
            self._terminar_guia()
        m = self.intervalo_min(tu['insist'])
        tu['prox'] = t + m * 60
        self.log('Estiramientos: pospuesto %g min (insistencia %d)' % (m, tu['insist']))
        if hablar:
            self.decir(self.f('posponer', m=int(round(m))))
        return True

    def _evaluar(self, fuente, t):
        """¿Le creo? fuente: 'voz' ("ya los hice"), 'guia' (terminó la pausa activa guiada)."""
        tu = self.turno
        est = self.mov.estado(t) if self.con_camara() else 'sin_camara'
        self.log('Estiramientos: %s -> cámara "%s" (%s)' % (fuente, est, self.mov.resumen()))
        if est == 'movido':
            self._cerrar('hechas', t)
            self.decir(self.f('hecho_visto'))
            return True
        if est == 'quieto':
            self.reg.sumar('no_te_vi', t)
            self.decir(self.f('no_te_vi'))
            tu['prox'] = min(tu['prox'], t + self.intervalo_min(tu['insist']) * 60)
            if tu['prox'] < t + 60:
                tu['prox'] = t + 60
            self._preguntar('propuesta', t)
            return True
        # sin cámara o dudoso: confía, pero pregunta
        self.decir(self.f('confirmar'))
        self._preguntar('confirmar', t)
        return True

    # --- pausa activa de la chibi
    def pausa_terminada(self, completa, motivo, frac=0.0, ahora=None):
        """vida_chibi.PausaActiva.al_terminar. completa = llegó al final; motivo 'voz' ("ya terminé"), 'detente',
 'bloqueo', 'estiramientos' (la corté yo)..."""
        t = self.reloj() if ahora is None else ahora
        with self.lock:
            if motivo == 'estiramientos':
                return
            tu = self.turno
            if tu is None:
                if completa:                         # pausa activa por voz, sin turno: cuenta igual
                    self.reg.sumar('hechas', t)
                return
            tu['guiando'] = False
            if completa or (motivo == 'voz' and frac >= 0.6):
                self._evaluar('guia', t)
            elif motivo == 'voz':
                self._evaluar('voz', t)
            elif motivo == 'bloqueo':
                tu['prox'] = max(tu['prox'], t + 60)
            else:                                    # "para" / "detente": lo tomo como "después" (sin hablar)
                self._posponer(t, hablar=False)

    def guia_empezada(self):
        """La chibi empezó a guiar por su cuenta (p. ej. "hagamos una pausa activa" con turno abierto)."""
        with self.lock:
            if self.turno is not None:
                self.turno['guiando'] = True

    # --- cámara
    def observar(self, d, ahora=None):
        t = self.reloj() if ahora is None else ahora
        try:
            self.mov.evento(d, t)
        except Exception:
            pass

    # --- cada ~10 s
    def tick(self, ahora=None):
        t = self.reloj() if ahora is None else ahora
        with self.lock:
            tu = self.turno
            if tu is None:
                return None
            if self.reg.hoy(t) != self.reg.hoy(tu['t0']):        # cambió el día: se olvida
                self._cerrar('nuevo dia', t)
                return None
            if self.pregunta is not None and t - self.pregunta[1] > float(self.c('estiramientos_respuesta_s')):
                self._soltar()                       # no contestó: cuenta como ignorada (se insiste a su hora)
            if tu.get('guiando'):
                return None
            # la cámara lo vio estirarse por su cuenta
            if self.con_camara() and self.mov.estado(t) == 'movido':
                self._cerrar('hechas', t)
                if not self.bloqueo():
                    self.decir(self.f('hecho_visto'))
                return 'hecho'
            if t < tu['prox']:
                return None
            b = ''
            try:
                b = self.bloqueo() or ''
            except Exception:
                b = ''
            if b:
                if b != self.bloqueo_log:
                    self.bloqueo_log = b
                    self.log('Estiramientos: espero para insistir (%s)' % b)
                tu['prox'] = t + 60
                return None
            self.bloqueo_log = ''
            if tu['insist'] >= int(self.c('estiramientos_max_insistencias')):
                self._cerrar('saltadas', t)
                self.decir(self.f('saltada'))
                return 'saltada'
            tu['insist'] += 1
            nivel = min(NIVELES, tu['insist'])
            self.decir(self.f('insistir', nivel))
            try:
                self.camara_rapida()
            except Exception:
                pass
            try:
                tu['guiando'] = bool(self.guiar())
            except Exception:
                tu['guiando'] = False
            tu['prox'] = t + self.intervalo_min(tu['insist']) * 60
            self._preguntar('propuesta', t)
            self.log('Estiramientos: insistencia %d (guía: %s)' % (tu['insist'], 'sí' if tu['guiando'] else 'no'))
            return 'insistir'

    # --- resumen
    def resumen(self, t=None):
        t = self.reloj() if t is None else t
        hoy = self.reg.dia(self.reg.hoy(t))
        sem = self.reg.semana(t)
        h, s = int(hoy.get('hechas', 0)), int(hoy.get('saltadas', 0))
        hs, ss = int(sem.get('hechas', 0)), int(sem.get('saltadas', 0))
        if not h and not s:
            txt = 'Hoy todavía no llevas estiramientos.'
        else:
            txt = 'Hoy llevas %s y te saltaste %s.' % (_n(h, 'estiramiento hecho', 'estiramientos hechos'),
                                                       _n(s, 'pausa', 'pausas'))
        txt += ' Esta semana: %s y %s.' % (_n(hs, 'hecho', 'hechos'), _n(ss, 'saltada', 'saltadas'))
        if self.reg.libre_hoy(t):
            txt += ' Hoy te dejé libre.'
        elif self.turno is not None:
            txt += ' Y ahora mismo tienes uno pendiente, ¿eh?'
        clave = self.clave() or 'normal'
        if clave == 'tsundere' and s > h:
            txt += ' Hmph, más saltadas que hechas... baka.'
        elif clave == 'yandere' and s:
            txt += ' Y yo llevo la cuenta de cada una, ehehe~'
        return txt

    def texto_cierre(self, t=None):
        """Una frase para el cierre del día ('' si no hubo nada hoy o está apagado)."""
        if not self.c('estiramientos_cierre_dia'):
            return ''
        t = self.reloj() if t is None else t
        hoy = self.reg.dia(self.reg.hoy(t))
        h, s = int(hoy.get('hechas', 0)), int(hoy.get('saltadas', 0))
        if not h and not s:
            return ''
        if not s:
            return 'Estiramientos: hiciste %s y no te saltaste ninguno. ¡Bien!' % _n(h, 'pausa', 'pausas')
        return 'Estiramientos: hiciste %s y te saltaste %s.' % (_n(h, 'pausa', 'pausas'), _n(s, 'pausa', 'pausas'))

    # --- hilo
    def iniciar(self, cada_s=10):
        if self.hilo is not None:
            return
        self.hilo = threading.Thread(target=self._bucle, args=(cada_s,), name='estiramientos', daemon=True)
        self.hilo.start()

    def _bucle(self, cada_s):
        while not self.parar:
            try:
                self.tick()
            except Exception as e:
                self.log('Estiramientos: error (%s)' % e)
            fin = time.time() + cada_s
            while not self.parar and time.time() < fin:
                time.sleep(1)


EST = None                 # Estiramientos de Claudia (lo crea claudia.py)
