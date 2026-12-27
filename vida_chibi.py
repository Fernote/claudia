"""Pausa activa y vida propia de la chibi (12-11, ideas 48 y 60 de informes\\pendientes_ideas_20261112.md).

TODO LOCAL, 0 tokens, solo la chibi (el 3D no se toca). Respaldos `_antes_vidachibi_20261112`.

48 · PAUSA ACTIVA: cuando cuidados.py avisa de pausa ('pc' o 'agua') o por voz ("Claude, hagamos una pausa activa"),
 la chibi guía ~1,5 min de estiramientos con sus poses pausa_activa\\ (estira_brazos, estira_cuello,
 gira_hombros, estira_espalda, respira). Cada paso: la indicación en el globo y al final el conteo
 ("5... 4... 3... 2... 1"). Voz corta al empezar y al terminar (por personaje / personalidad).
 "ya terminé", "para", "detente" la cortan. Nunca jugando, transmitiendo ni en reunión.
 estado_vivo: "pausa_activa" {"pose", "i", "n"} (la chibi pone la pose) + "globo_pausa" (main.js -> globo).
60 · VIDA PROPIA: con el PC en uso y sin hablarle hace rato, la chibi a veces lee, dibuja (y muestra el dibujo),
 canta sola SIN sonido, se estira o mira por la ventana. La decisión de cuándo la toma la chibi
 (avatar3d\\actividades.js); aquí solo se dice si se puede: estado_vivo "vida" = {} (apagada) |
 {"pausa": true} (juego, transmisión, reunión) | {"cada_min", "ok": bool}.
"""
import random
import re
import threading
import time
import unicodedata

DEFECTOS = {
    'pausa_activa': True,                 # guiar la pausa activa (voz o aviso de cuidados)
    'pausa_activa_con_cuidados': True,    # al avisar cuidados.py de pausa ('pc' o 'agua'), la guía sola
    'pausa_activa_paso_s': 15,            # segundos por estiramiento (5 pasos ~ 75 s)
    'vida_propia': True,
    'vida_propia_cada_min': 25,           # cada cuánto (aprox.) hace algo sola
    'vida_propia_sin_charla_min': 10,     # minutos sin hablarle antes de ponerse a hacer cosas
    'vida_propia_ausente_min': 5,         # PC "en uso" = alguna tecla o mouse en los últimos N min
}


def conf(cfg, k):
    v = (cfg or {}).get(k, DEFECTOS[k])
    return DEFECTOS[k] if v is None else v


# ------------------------------------------------------------------ pasos de la pausa
PASOS = [
    ('estira_brazos', 'Brazos arriba, estira bien alto'),
    ('estira_cuello', 'Inclina la cabeza a un lado... y al otro, suave'),
    ('gira_hombros', 'Gira los hombros hacia atrás, despacito'),
    ('estira_espalda', 'Estira la espalda, entrelaza las manos'),
    ('respira', 'Respira hondo... y suelta el aire lento'),
]
CONTEO_S = 5               # los últimos 5 s de cada paso: "5... 4... 3... 2... 1"

# frases cortas (inicio, fin) por personaje / personalidad (clave = pers_activa() de Claudia)
FRASES = {
    'normal': (['¡Pausa activa! Estira conmigo, ¿ya?', '¡Hagamos estiramientos juntos! Sígueme.'],
               ['¡Listo! Bien hecho, ya puedes seguir.', '¡Terminamos! Tu espalda te lo agradece.']),
    'tsundere': (['Hmph, estírate conmigo. No es que me preocupe ni nada.', 'Ya, pausa activa. Sígueme y no reclames.'],
                 ['Listo. No estuvo tan mal... para ti.', 'Terminamos. ¡N-no me lo agradezcas!']),
    'yandere': (['Estiremos juntitos, solo tú y yo, ehehe~', 'Pausa activa conmigo... te quiero sanito.'],
                ['Listo~ ahora sigue, pero no te olvides de mí.', 'Terminamos. Así te cuido yo, ehehe~']),
    'brujita': (['¡Hechizo de estiramiento! Sígueme.', 'Pausa mágica: estira conmigo.'],
                ['¡Hechizo completado! Bien hecho.', 'Listo, ya tienes energía recargada, jeje.']),
    'sensei': (['Pausa de profe: estira conmigo, paso a paso.', 'Clase de estiramientos. Sígueme.'],
               ['Muy bien, aprobado. Sigamos.', 'Listo. El cuerpo también aprende con pausas.']),
    'kuudere': (['Pausa activa. Sígueme.', 'Estiramientos. Ahora.'],
                ['Listo. Bien.', 'Terminado.']),
    'genki': (['¡Pausa activaaa! ¡Estira conmigo con toda la energía!', '¡A estirarse! ¡Vamos, vamos!'],
              ['¡Woo! ¡Lo hiciste genial!', '¡Listo! ¡Energía al cien!']),
    'mayordoma': (['Con su permiso, le guío en una breve pausa activa.', 'Permítame acompañarle en sus estiramientos.'],
                  ['Hemos terminado. Muy bien hecho.', 'Listo. Puede continuar cuando guste.']),
    'claude': (['Estírate conmigo, plebeyo. Una Malfoy cuida su postura.', 'Pausa activa. Sígueme con elegancia.'],
                 ['Listo. Casi tan elegante como yo.', 'Terminamos. Aceptable.']),
    'claude': (['Permítame guiarle en una pausa activa.', 'Estiremos juntos, con calma.'],
               ['Listo. Su bienestar es lo más importante.', 'Hemos terminado. Muy bien.']),
    'claude': (['Pausa activa, que tu cuerpo también descanse, arinsu.', 'Estira conmigo, ¿ya? Arinsu.'],
                  ['Listo, lo hiciste muy bien, arinsu.', 'Terminamos. Bien hecho, arinsu.']),
    'claude': (['¡Pausa activa! Estira como si giraras tus taladros.', '¡A estirarse! Brazos arriba, largos como una baguette.'],
             ['¡Listo! Te ganaste un pan.', '¡Terminamos! Bien hecho.']),     # 24-11 (_antes_teto_pj)
    'claude': (['¡Pausa activa! Mover el cuerpo también ayuda a pensar.', '¡A estirarse! Brazos arriba, respira hondo.'],
               ['¡Listo! Ahora la cabeza está más despejada.', '¡Terminamos! Bien hecho.']),     # 25-11 (_antes_claude_pj)
}
CORTADA = {'normal': 'Bueno, la dejamos aquí.', 'tsundere': 'Hmph, como quieras.', 'kuudere': 'Bien.',
           'mayordoma': 'Como usted diga.', 'claude': 'Como quieras.', 'claude': 'Está bien, arinsu.',
           'claude': 'Ya, la dejamos aquí.', 'claude': 'Bueno, la dejamos aquí.'}


def frase(tipo, clave, azar=random):
    ini, fin = FRASES.get(clave) or FRASES['normal']
    return azar.choice(ini if tipo == 'inicio' else fin)


def frase_cortada(clave):
    return CORTADA.get(clave, CORTADA['normal'])


# ------------------------------------------------------------------ voz
def _norm(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9ñ ]', ' ', t)).strip()


_EMPEZAR = re.compile(
    r'^(?:(?:oye |ya |bueno |claude |hey )*)'
    r'(?:(?:hagamos|haz|hace|haga|guiame en|guiame con|dame|empecemos|empieza|comienza|vamos con|vamos a hacer|'
    r'quiero hacer|quiero|necesito|me haces|hazme|ayudame con|toca|hora de)(?: una| la| unos| un poco de| los)? )?'
    r'(?:pausa activa|pausas activas|estiramientos|elongacion(?:es)?)'
    r'(?: (?:conmigo|juntos|juntas|ahora|ya|por favor|porfa|claude|un rato|un ratito))*$')
_ESTIREMOS = re.compile(r'^(?:(?:oye |ya |bueno |claude )*)(?:estiremos|vamos a estirar(?:nos)?|estirate conmigo|'
                        r'estira conmigo|guiame para estirar(?:me)?|ayudame a estirar(?:me)?)'
                        r'(?: (?:juntos|juntas|conmigo|un rato|un ratito|ahora|ya|por favor|porfa|claude))*$')
_TERMINAR = re.compile(r'^(?:(?:oye |ya |bueno |claude )*)(?:ya termine|termine|ya esta|listo|ya|suficiente|basta|'
                       r'ya basta|para la pausa(?: activa)?|termina la pausa(?: activa)?|deja la pausa(?: activa)?|'
                       r'corta la pausa(?: activa)?|ya no quiero estirar|no quiero seguir|ya me estire|me estire)'
                       r'(?: (?:claude|gracias|por favor|porfa))*$')


def entender(texto, activa=False):
    """'empezar' | 'terminar' (solo si hay pausa en curso) | None. Frase entera (sin el nombre ya quitado)."""
    n = _norm(texto)
    if not n:
        return None
    if activa and _TERMINAR.match(n):
        return 'terminar'
    if _EMPEZAR.match(n) or _ESTIREMOS.match(n):
        return 'empezar'
    return None


# ------------------------------------------------------------------ pausa activa
class PausaActiva:
    """Una pausa a la vez. Claudia la crea con sus callbacks; la chibi solo lee estado_avatar()/globo()."""

    def __init__(self, decir, hablando, bloqueo, cfg, log=print, reloj=time.time, dormir=time.sleep, azar=None,
                 hilos=True):
        self.decir = decir              # decir(texto)
        self.hablando = hablando        # () -> True mientras Claude habla
        self.bloqueo = bloqueo          # () -> '' o motivo ('estás jugando', 'estás transmitiendo', 'estás en una reunión')
        self.cfg = cfg                  # () -> dict de config
        self.log = log
        self.reloj = reloj
        self.dormir = dormir
        self.azar = azar or random.Random()
        self.hilos = hilos
        self.lock = threading.Lock()
        self.id = 0
        self.activa = False
        self.inicio = None              # cuándo empezó el 1.er paso (None: aún dice la frase de inicio)
        self.clave = 'normal'
        self.motivo = ''
        self.al_terminar = None         # 02-12 (estiramientos.py): al_terminar(completa, motivo, fraccion_hecha)

    def _avisar_fin(self, completa, motivo, frac):
        f = self.al_terminar
        if f is None:
            return
        try:
            f(bool(completa), motivo, max(0.0, min(1.0, float(frac))))
        except Exception as e:
            self.log('Pausa activa: error al avisar el fin (%s)' % e)

    def fraccion(self, ahora=None):
        """Cuánto de la pausa se hizo (0..1; 0 si aún decía la frase de inicio)."""
        if self.inicio is None:
            return 0.0
        ahora = self.reloj() if ahora is None else ahora
        return max(0.0, min(1.0, (ahora - self.inicio) / max(1.0, self.duracion())))

    def paso_s(self):
        try:
            return max(6.0, min(60.0, float(conf(self.cfg(), 'pausa_activa_paso_s'))))
        except Exception:
            return 15.0

    def duracion(self):
        return self.paso_s() * len(PASOS)

    # --- empezar / terminar
    def empezar(self, motivo, clave='normal', intro=True):
        """(ok, texto_para_decir_si_no). motivo: 'voz' | 'cuidados'."""
        if not conf(self.cfg(), 'pausa_activa'):
            return False, 'La pausa activa está apagada.'
        b = self.bloqueo()
        if b:
            return False, 'Ahora no, %s. La pausa activa la hacemos después.' % b
        with self.lock:
            if self.activa:
                return True, ''
            self.id += 1
            self.activa, self.inicio, self.clave, self.motivo = True, None, clave, motivo
            pid = self.id
        self.log('Pausa activa: empieza (%s)' % motivo)
        if intro:
            self.decir(frase('inicio', clave, self.azar))
        if self.hilos:
            threading.Thread(target=self._correr, args=(pid,), name='pausa_activa', daemon=True).start()
        return True, ''

    def arrancar_pasos(self, pid=None):
        with self.lock:
            if self.activa and (pid is None or pid == self.id) and self.inicio is None:
                self.inicio = self.reloj()

    def terminar(self, motivo='', decir=True):
        """Corta la pausa en curso. decir: frase corta ("Bueno, la dejamos aquí.")."""
        with self.lock:
            if not self.activa:
                return False
            frac = self.fraccion()
            self.activa, self.inicio = False, None
            clave = self.clave
        self.log('Pausa activa: cortada (%s)' % (motivo or 'pedido'))
        if decir:
            self.decir(frase_cortada(clave))
        self._avisar_fin(False, motivo or 'pedido', frac)
        return True

    def _fin(self, pid):
        with self.lock:
            if not self.activa or pid != self.id:
                return
            self.activa, self.inicio = False, None
            clave = self.clave
        self.log('Pausa activa: terminada')
        self.decir(frase('fin', clave, self.azar))
        self._avisar_fin(True, 'fin', 1.0)

    def vigente(self, pid):
        return self.activa and pid == self.id

    def _correr(self, pid):
        # espera a que termine la frase de inicio (o el aviso de cuidados), como mucho 25 s
        t0 = self.reloj()
        self.dormir(0.6)
        while self.vigente(pid) and self.hablando() and self.reloj() - t0 < 25:
            self.dormir(0.2)
        if not self.vigente(pid):
            return
        self.arrancar_pasos(pid)
        while self.vigente(pid):
            b = self.bloqueo()
            if b:
                with self.lock:
                    frac = self.fraccion()
                    if pid == self.id:
                        self.activa, self.inicio = False, None
                self.log('Pausa activa: cortada (%s)' % b)
                self._avisar_fin(False, 'bloqueo', frac)
                return
            if self.reloj() - (self.inicio or self.reloj()) >= self.duracion():
                self._fin(pid)
                return
            self.dormir(0.3)

    # --- lo que ve la chibi
    def paso(self, ahora=None):
        """(i, pose, texto, resta_s) del paso de ahora, o None (sin pausa, aún en la frase de inicio o terminada)."""
        if not self.activa or self.inicio is None:
            return None
        ahora = self.reloj() if ahora is None else ahora
        ps = self.paso_s()
        dt = ahora - self.inicio
        if dt < 0 or dt >= ps * len(PASOS):
            return None
        i = int(dt // ps)
        pose, texto = PASOS[i]
        return i, pose, texto, ps - (dt - i * ps)

    def estado_avatar(self, ahora=None):
        p = self.paso(ahora)
        if p is None:
            return {'prepara': True} if self.activa else {}
        return {'pose': p[1], 'i': p[0], 'n': len(PASOS)}

    def globo(self, ahora=None):
        p = self.paso(ahora)
        if p is None:
            return ''
        i, _pose, texto, resta = p
        t = '%s (%d/%d)' % (texto, i + 1, len(PASOS))
        k = int(resta + 0.999)                          # segundos que faltan, redondeado hacia arriba
        if k <= CONTEO_S:
            t += '\n' + '... '.join(str(x) for x in range(CONTEO_S, k - 1, -1)) + ('...' if k > 1 else '')
        return t


PAUSA = None               # PausaActiva de Claudia (la crea claudia.py)


def estado_pausa(ahora=None):
    """(estado_avatar, globo) para publicar_estado_vivo; ({}, '') sin pausa."""
    p = PAUSA
    if p is None or not p.activa:
        return {}, ''
    try:
        return p.estado_avatar(ahora), p.globo(ahora)
    except Exception:
        return {}, ''


# ------------------------------------------------------------------ vida propia
def estado_vida(cfg, juego, transmision, reunion, inactivo_s, charla_t, ahora=None):
    """estado_vivo "vida" para la chibi: {} apagada; {"pausa": true} jugando/transmitiendo/en reunión; si no
 {"cada_min", "ok"}: ok = PC en uso (input hace < vida_propia_ausente_min) y sin hablarle hace
 vida_propia_sin_charla_min. La chibi decide el momento y la actividad."""
    if not conf(cfg, 'vida_propia'):
        return {}
    if juego or transmision or reunion:
        return {'pausa': True}
    ahora = time.time() if ahora is None else ahora
    try:
        cada = max(3.0, float(conf(cfg, 'vida_propia_cada_min')))
    except Exception:
        cada = 25.0
    en_uso = inactivo_s is not None and inactivo_s < float(conf(cfg, 'vida_propia_ausente_min')) * 60
    sin_charla = ahora - float(charla_t or 0) >= float(conf(cfg, 'vida_propia_sin_charla_min')) * 60
    return {'cada_min': cada, 'ok': bool(en_uso and sin_charla)}
