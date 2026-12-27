"""¿Almorzaste? (12-11, idea 53; TODO LOCAL: 0 tokens).

A la hora `almuerzo_hora` ("14:30"), en días hábiles (`horas_laboral`, sin feriados), con el PC en uso (tocado en los
últimos 2 min), sin juego, transmisión, reunión (calendario o micrófono en uso), modo concentración ni modo espera,
Claude pregunta UNA vez al día, con cariño y según el personaje / personalidad: "¿Ya almorzaste?".
 - "sí" -> "¡Bien!" (con su tono);
 - "no" / "todavía no" / "después" -> "Te lo recuerdo en 20 minutos" y, a los 20 min, UN recordatorio (máx. 1).
Si Claude está ocupada a las 14:30, lo intenta hasta 90 min después; si no se pudo, ese día no pregunta.
Voz: "no me preguntes si almorcé" (apaga) / "pregúntame si almorcé" (enciende).
Config "almuerzo_aviso" (true), "almuerzo_hora" ("14:30"), "almuerzo_recordar_min" (20).
Engancha con funciones_dia.py (_almuerzo, responder con pc_pendiente 'almuerzo', tick).
Detalle: docs\\HISTORIAL_TECNICO.md "¿Almorzaste? (12-11)".
"""
import datetime as dt
import json
import os
import random
import re
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
ARCHIVO = os.path.join(BASE, 'memoria', 'almuerzo.json')
VENTANA_MIN = 90                    # minutos tras la hora en que todavía puede preguntar
VENTANA_RESP_S = 120
INACTIVO_MAX_S = 120

# "japonés｜español" (Claudia dice el japonés si el personaje habla japonés). Claves = iniciativa.estilo_de
PREGUNTA = {
    'normal': ['ちゃんと食べないとだめだよ。お昼、もう食べた？｜No te quedes sin comer, ¿eh? ¿Ya almorzaste?',
               'もうお昼の時間だよ。ちゃんと食べた？｜Ya es hora de almuerzo. ¿Comiste algo?'],
    'tsundere': ['べ、別に心配してるわけじゃないけど…お昼、食べたの？｜N-no es que me preocupe, pero... ¿almorzaste o no?'],
    'yandere': ['ずっと一緒にいたいから…ちゃんと食べた？｜Quiero tenerte conmigo mucho tiempo... ¿ya almorzaste?'],
    'brujita': ['お腹の音が聞こえる気がする…お昼は食べた？｜Mi bola de cristal dice que tienes hambre... ¿ya almorzaste?'],
    'sensei': ['先生からの質問です：お昼ごはんは食べましたか？｜Pregunta de tu sensei: el cerebro necesita energía, ¿ya almorzaste?'],
    'kuudere': ['…お昼。食べた？｜...Almuerzo. ¿Comiste?'],
    'genki': ['お昼の時間だよ！エネルギー補給した？｜¡Hora de almuerzo! ¿Ya recargaste energía comiendo algo?'],
    'mayordoma': ['ご主人様、昼食はお済みでしょうか？｜Mi señor, ¿ya tomó su almuerzo?'],
    'claude': ['考えるにはエネルギーが必要だよ。ねえ、お昼ごはん食べた？｜Para pensar bien hace falta energía. Oye, ¿ya almorzaste?'],   # 25-11
}
SI = {
    'normal': ['よかった！｜¡Bien! Me alegra.', 'えらい！｜¡Muy bien!'],
    'tsundere': ['ふん、当然でしょ。｜Hmph, era lo mínimo. ...Bien.'],
    'yandere': ['えへへ、よかった。｜Jeje, qué bueno. Así me gusta.'],
    'brujita': ['よかった！魔法の力が満タンだね。｜¡Bien! Energía mágica recargada.'],
    'sensei': ['よくできました。｜Muy bien, buen alumno.'],
    'kuudere': ['…ん。よし。｜...Hm. Bien.'],
    'genki': ['やったー！えらいえらい！｜¡Yay! ¡Bien hecho!'],
    'mayordoma': ['安心いたしました、ご主人様。｜Me alegra saberlo, mi señor.'],
    'claude': ['えらい！これで午後もしっかり考えられるね。｜¡Bien! Así la tarde rinde más.'],
}
NO = {
    'normal': ['だめだよ、ちゃんと食べてね。20分後にまた言うね。｜Tienes que comer algo, ¿ya? Te lo recuerdo en 20 minutos.'],
    'tsundere': ['はあ？ちゃんと食べなさいよ！20分後にまた言うからね。｜¿Qué? ¡Anda a comer! Te lo vuelvo a decir en 20 minutos, baka.'],
    'yandere': ['だめ…ちゃんと食べて。20分後に確認するね。｜No... tienes que comer. En 20 minutos te vuelvo a preguntar.'],
    'brujita': ['魔法使いもご飯は大事！20分後にまた言うね。｜¡Hasta las brujas comen! Te lo recuerdo en 20 minutos.'],
    'sensei': ['休憩も大事ですよ。20分後にまた声をかけます。｜Comer también es parte del trabajo. Te recuerdo en 20 minutos.'],
    'kuudere': ['…食べて。20分後、また言う。｜...Come algo. En 20 minutos te lo repito.'],
    'genki': ['えー！ちゃんと食べよう！20分後にまた言うね！｜¡Eh! ¡Hay que comer! Te aviso de nuevo en 20 minutos.'],
    'mayordoma': ['かしこまりました。20分後にお知らせいたします。｜Entendido, mi señor. Se lo recordaré en 20 minutos.'],
    'claude': ['だめだよ、ちゃんと食べて。20分後にまた言うね。｜Eso no, come algo, por favor. Te lo recuerdo en 20 minutos.'],
}
RECORDAR = {
    'normal': ['20分たったよ。何か食べてきてね。｜Ya pasaron 20 minutos: anda a comer algo, por favor.'],
    'tsundere': ['ほら、20分たったわよ。早く食べてきなさい。｜Ya pasaron 20 minutos. Anda a comer, no me hagas repetirlo.'],
    'yandere': ['20分たったよ。食べてきて…待ってるから。｜Ya pasaron 20 minutos. Anda a comer... aquí te espero.'],
    'brujita': ['20分たったよ！ご飯の魔法の時間！｜¡Pasaron 20 minutos! Hora del hechizo del almuerzo.'],
    'sensei': ['20分たちました。お昼休憩にしましょう。｜Pasaron 20 minutos. Toca recreo para almorzar.'],
    'kuudere': ['…20分。ご飯。｜...20 minutos. Comida.'],
    'genki': ['20分たったよ！ご飯ご飯！｜¡Pasaron 20 minutos! ¡A comer, a comer!'],
    'mayordoma': ['ご主人様、20分が経ちました。お食事をどうぞ。｜Mi señor, pasaron 20 minutos. Su almuerzo lo espera.'],
    'claude': ['20分たったよ！ごはんの時間！｜¡Pasaron 20 minutos! Hora de comer.'],
}
TXT_APAGAR = 'Ok, ya no te pregunto si almorzaste.'
TXT_ENCENDER = 'Listo, a la hora de almuerzo te pregunto si ya comiste.'


def frase(tabla, estilo, azar=random):
    return azar.choice(tabla.get(estilo) or tabla['normal'])


def _norm(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = re.sub(r'[^a-z0-9 ]+', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


# ------------------------------------------------------------------ voz (encender / apagar)
_APAGAR = re.compile(r'^(?:no me (?:preguntes|recuerdes|digas) (?:mas )?(?:si (?:ya )?almorce|(?:lo )?del almuerzo|que almuerce)|'
                     r'(?:apaga|desactiva|quita) (?:el )?(?:aviso|recordatorio) (?:del|de) almuerzo)$')
_ENCENDER = re.compile(r'^(?:preguntame si (?:ya )?almorce|recuerdame (?:almorzar|que almuerce)(?: todos los dias)?|'
                       r'(?:activa|enciende|prende) (?:el )?(?:aviso|recordatorio) (?:del|de) almuerzo)$')


def entender(t):
    """'apagar' | 'encender' | None."""
    n = _norm(t)
    n = re.sub(r'^(?:oye |hey )?(?:claude|claudia)\s+', '', n)
    n = re.sub(r'\s+(?:claude|por favor|porfa)$', '', n)
    if _APAGAR.match(n):
        return 'apagar'
    if _ENCENDER.match(n):
        return 'encender'
    return None


# ------------------------------------------------------------------ respuesta
_SI = re.compile(r'^(?:si|sip|sii+|ya|claro|obvio|si ya|ya almorce|si almorce|ya comi|si comi|almorce|comi|'
                 r'si ya comi|si ya almorce|recien|recien comi|recien almorce|si gracias|ya po|de una|sipo)\b')
_NO = re.compile(r'^(?:no|nop|todavia no|aun no|no todavia|todavia|aun|ahora voy|ya voy|voy a ir|despues|luego|'
                 r'mas rato|en un rato|no he comido|no he almorzado|no alcance|nada|no tengo hambre)\b')


def respuesta(texto):
    """'si' | 'no' | None."""
    n = _norm(texto)
    n = re.sub(r'^(?:claude|claudia)\s+', '', n)
    if not n or len(n.split()) > 10:
        return None
    if _NO.match(n):
        return 'no'
    if _SI.match(n):
        return 'si'
    return None


# ------------------------------------------------------------------ cuándo
def _hm(s, d=870):
    try:
        h, m = str(s).split(':')
        return int(h) * 60 + int(m)
    except Exception:
        return d


def toca(ahora, est, hora='14:30', laboral=None, feriados=()):
    """True si toca preguntar: día hábil, entre la hora y VENTANA_MIN después, una vez al día."""
    hoy = ahora.date()
    try:
        import cierre_dia
        if not cierre_dia.es_laboral(hoy, laboral, feriados):
            return False
    except Exception:
        if hoy.weekday() >= 5:
            return False
    if (est or {}).get('dia') == hoy.isoformat():
        return False
    m = ahora.hour * 60 + ahora.minute
    h = _hm(hora)
    return h <= m < h + VENTANA_MIN


def cargar(ruta=None):
    try:
        with open(ruta or ARCHIVO, encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def guardar(d, ruta=None):
    ruta = ruta or ARCHIVO
    try:
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        tmp = ruta + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, ruta)
    except Exception:
        pass


# ================================================================== enganche con funciones_dia (fd = FuncionesDia)
def _ruta(fd):
    if getattr(fd.J, 'EN_PRUEBA', False):
        return os.path.join(getattr(fd.J, 'BASE', BASE), 'tmp', 'prueba_almuerzo', 'almuerzo.json')
    return ARCHIVO


def _estilo(fd):
    try:
        import iniciativa
        return iniciativa.estilo_de(fd.J.personaje_actual(), fd.J.estilo_actual())
    except Exception:
        return 'normal'


def voz(fd, t):
    que = entender(t)
    if not que:
        return False
    on = que == 'encender'
    fd.log('Almuerzo: %s (voz)' % ('encendido' if on else 'apagado'), 'g')
    try:
        if getattr(fd.J, 'EN_PRUEBA', False):
            fd.J.CFG['almuerzo_aviso'] = on
        else:
            fd.J.guardar_config(almuerzo_aviso=on)
    except Exception as e:
        fd.log('Almuerzo: no pude guardar el ajuste (%s)' % e, 'a')
    if not on:
        fd._almuerzo_recordar = None
    fd.decir(TXT_ENCENDER if on else TXT_APAGAR, recordar=False)
    return True


def responder(fd, texto):
    """Respuesta a "¿Ya almorzaste?" (pc_pendiente ('almuerzo', 'pregunta', t))."""
    pend = getattr(fd.j, 'pc_pendiente', None)
    if not isinstance(pend, tuple) or len(pend) < 3 or pend[0] != 'almuerzo':
        return False
    fd.j.pc_pendiente = None
    if time.time() - pend[2] > VENTANA_RESP_S:
        return False
    r = respuesta(texto)
    if r is None:
        return False                                 # era otra cosa: sigue su camino
    est = _estilo(fd)
    if r == 'si':
        fd.log('Almuerzo: ya almorzó', 'g')
        extra = ''
        try:                                         # 03-12: con la dieta ACTIVA, "¿Qué comiste? Lo anoto" (dieta.py)
            import dieta
            extra = dieta.tras_almuerzo(fd, texto)   # 04-12: si ya dijo qué comió, lo anota sin preguntar
        except Exception:
            extra = ''
        fd.decir(frase(SI, est) + extra, recordar=False)
        return True
    minutos = float(fd.cfg('almuerzo_recordar_min', 20) or 20)
    fd._almuerzo_recordar = time.time() + minutos * 60
    fd.log('Almuerzo: todavía no; recordatorio en %.0f min' % minutos, 'g')
    txt = frase(NO, est)
    if minutos != 20:
        txt = txt.replace('20分', '%d分' % minutos).replace('20 minutos', '%d minutos' % minutos)
    fd.decir(txt, recordar=False)
    return True


def _bloqueado(fd):
    """Motivo para no preguntar ahora ('' = se puede)."""
    try:
        if fd._en_juego():
            return 'juego'
        if fd._transmitiendo():
            return 'transmisión'
        if fd._durmiendo():
            return 'espera'
        if fd.concentrado():
            return 'concentración'
        if fd._a_distancia():
            return 'celular'
    except Exception:
        return 'error'
    try:
        import silencio_reuniones
        if silencio_reuniones.activo():
            return 'reunión'
    except Exception:
        pass
    try:
        if fd.j._en_reunion():
            return 'reunión'
    except Exception:
        pass
    try:
        if fd.J.estado.get('muda'):
            return 'muda'
    except Exception:
        pass
    if not fd._libre():
        return 'ocupada'
    if getattr(fd.j, 'pc_pendiente', None) is not None:
        return 'pregunta pendiente'
    try:
        import horas
        if horas.segundos_inactivo() > INACTIVO_MAX_S:
            return 'PC sin uso'
    except Exception:
        pass
    return ''


def tick(fd, ahora):
    """Cada 30 s: pregunta a la hora del almuerzo y da el recordatorio de 20 min (máx. 1)."""
    if not fd.cfg('almuerzo_aviso', True):
        return
    if getattr(fd.J, 'EN_PRUEBA', False) and not getattr(fd, 'almuerzo_en_prueba', False):
        return
    rec = getattr(fd, '_almuerzo_recordar', None)
    if rec and ahora >= rec:
        if not _bloqueado(fd):
            fd._almuerzo_recordar = None
            fd.log('Almuerzo: recordatorio', 'g')
            fd.decir(frase(RECORDAR, _estilo(fd)), recordar=False)
        elif ahora - rec > 3600:
            fd._almuerzo_recordar = None              # una hora ocupada: se olvida
        return
    if ahora < getattr(fd, '_prox_almuerzo', 0.0):
        return
    fd._prox_almuerzo = ahora + 30
    ahora_dt = dt.datetime.fromtimestamp(ahora)
    ruta = _ruta(fd)
    est = cargar(ruta)
    feriados = list(fd.cfg('feriados_extra', []) or []) + list(fd.cfg('horas_feriados', []) or [])
    if not toca(ahora_dt, est, fd.cfg('almuerzo_hora', '14:30'), fd.cfg('horas_laboral', None), feriados):
        return
    motivo = _bloqueado(fd)
    if motivo:
        if motivo != getattr(fd, '_almuerzo_motivo', None):
            fd._almuerzo_motivo = motivo
            fd.log('Almuerzo: todavía no pregunto (%s)' % motivo, 'g')
        return
    est['dia'] = ahora_dt.date().isoformat()
    guardar(est, ruta)
    fd.log('Almuerzo: pregunto', 'g')
    fd.j.pc_pendiente = ('almuerzo', 'pregunta', time.time())
    fd.decir(frase(PREGUNTA, _estilo(fd)), recordar=False)
