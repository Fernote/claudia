# -*- coding: utf-8 -*-
"""Modo "una más y me acuesto" (11-11-2026; respaldos _antes_unamas_20261111; LEEME "MODO UNA MÁS Y ME ACUESTO").

Si es tarde (config "hora_dormir": {"semana": "00:30", "finde": "02:00"}; finde = noches de viernes y sábado), Claude
dice algo corto y amable para que te vayas a dormir, según su personaje/personalidad y en el idioma actual. 0 tokens.
 - LoL: al TERMINAR la partida (evento GameEnd que ya ve lol_comentarios, o el cierre de "League of Legends.exe").
 Nunca durante la partida.
 - Otros juegos: cada "una_mas_juego_min" (50) min de juego seguido (ventana al frente = exe de juego, con
 horas.es_juego_exe; 5 min sin jugar cortan la cuenta).
 - Nunca más de 1 aviso cada "una_mas_cada_min" (30) min. El tono sube suave en el 2.º y 3.er aviso de la noche.
 - Si dices "una más", el siguiente aviso te lo recuerda ("Dijiste una más, ¿eh?").
 - "Claude, déjame jugar tranquilo" / "no me digas que me acueste" = no avisa más esta noche.
 - "activa / desactiva el modo una más" = config "una_mas".
Solo lee la ventana al frente y la lista de procesos. Nunca toca el juego, el teclado ni el mouse.
Prueba: pruebas\\prueba_una_mas.py (horas y eventos simulados).
"""
import datetime as dt
import json
import os
import random
import re
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
ARCHIVO = os.path.join(BASE, 'memoria', 'una_mas.json')
SEP_JA = '｜'
FIN_NOCHE_H = 7                     # la "noche" tarde termina a las 7:00
ESPERA_TRAS_LOL_S = 8               # tras el GameEnd: deja que suene antes el comentario de victoria/derrota
PENDIENTE_MAX_S = 180               # si Claude sigue ocupada 3 min, el aviso se descarta
INACTIVO_MAX_S = 300                # 5 min sin tocar nada = no está jugando
CORTE_JUEGO_S = 300                 # 5 min sin juego al frente = se corta la cuenta de juego seguido
LOL_EXE = 'league of legends'

# FRASES[pj][personalidad][nivel] (nivel 1, 2, 3 = más firme; 'recuerdo' = ya había dicho "una más").
# "japonés｜español"; {yaj} = "もう1時10分", {ya} = "Ya es la 1:10", {ya_m} = "ya es la 1:10".
FRASES = {
    'claude': {    # 25-11 (_antes_claude_pj)
        'normal': {
            1: ['{yaj}だよ。あと一回で寝よっか？｜{ya}. ¿Una más y a dormir?'],
            2: ['{yaj}…よく寝ると頭がよく回るよ。｜{ya}... dormir bien hace pensar mejor, ¿sabías?'],
            3: ['{yaj}！もう寝よう、ね？｜¡{ya}! Ya, a dormir, ¿sí?'],
            'recuerdo': ['「あと一回」って言ったよね？ちゃんと覚えてるよ。｜Dijiste "una más", ¿eh? Me acuerdo bien.'],
        },
    },
}

TXT_UNA_MAS = 'Ya, una más. Después te lo recuerdo.'
TXT_SILENCIO = 'Ya, no te digo nada más por hoy. Que te diviertas.'
TXT_ACTIVAR = 'Listo, cuando sea tarde y termines de jugar te voy a avisar para dormir.'
TXT_DESACTIVAR = 'Listo, apagué el modo una más: ya no te aviso para dormir. Para volver, dime "activa el modo una más".'


# ---------------------------------------------------------------------------------------------- horas
def _hhmm(s, defecto):
    try:
        h, m = str(s).strip().split(':')[:2]
        return int(h) % 24, int(m) % 60
    except Exception:
        return defecto


def noche_de(ahora):
    """La fecha de la noche (la que empezó a las 12:00 de ese día): la 1:00 del sábado es la noche del viernes."""
    d = dt.datetime.fromtimestamp(ahora)
    return (d - dt.timedelta(hours=12)).date()


def umbral(cfg_hora, noche):
    """(h, m) desde cuándo es tarde esa noche. cfg_hora: {"semana": "00:30", "finde": "02:00"} o "HH:MM"."""
    if isinstance(cfg_hora, str):
        return _hhmm(cfg_hora, (0, 30))
    c = cfg_hora if isinstance(cfg_hora, dict) else {}
    if noche.weekday() in (4, 5):                     # noches de viernes y sábado
        return _hhmm(c.get('finde', '02:00'), (2, 0))
    return _hhmm(c.get('semana', '00:30'), (0, 30))


def es_tarde(ahora, cfg_hora):
    noche = noche_de(ahora)
    h, m = umbral(cfg_hora, noche)
    d = dt.datetime.fromtimestamp(ahora)
    desde_mediodia = (d - dt.datetime.combine(noche, dt.time(12))).total_seconds() / 60.0
    inicio = (h * 60 + m - 720) % 1440
    fin = (FIN_NOCHE_H * 60 - 720) % 1440
    return inicio <= desde_mediodia < fin


def textos_hora(ahora):
    d = dt.datetime.fromtimestamp(ahora)
    h12 = d.hour % 12 or 12
    hm = '%d:%02d' % (h12, d.minute)
    ya = ('Ya es la %s' % hm) if h12 == 1 else ('Ya son las %s' % hm)
    yaj = 'もう%d時%s' % (d.hour, ('%d分' % d.minute) if d.minute else '')
    return {'ya': ya, 'ya_m': ya[0].lower() + ya[1:], 'yaj': yaj}


def frase(nivel, pj='claude', estilo='normal', idioma='es', ahora=None, azar=None):
    """El aviso ("japonés｜español" si idioma == 'ja'; si no, solo el español)."""
    azar = azar or random
    pj = pj if pj in FRASES else 'claude'
    est = 'normal' if estilo in (None, '', pj) else estilo
    opciones = None
    for p, e in ((pj, est), (pj, 'normal'), ('claude', est if pj == 'claude' else 'normal'), ('claude', 'normal')):
        opciones = (FRASES.get(p) or {}).get(e, {}).get(nivel)
        if opciones:
            break
    if not opciones:
        return None
    t = azar.choice(opciones).format(**textos_hora(ahora or time.time()))
    return t if idioma == 'ja' else t.split(SEP_JA, 1)[-1].strip()


# ---------------------------------------------------------------------------------------------- voz
def _n(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', re.sub(r'[^\w\s]', ' ', t)).strip()


_SILENCIO = re.compile(
    r'\bdejame jugar (tranquil[oa]|en paz)\b|'
    r'\bno me (digas|pidas) (mas )?que me (acueste|duerma|vaya a (dormir|acostar))\b|'
    r'\bno me mandes (mas )?a (dormir|acostarme|acostar|la cama)\b|'
    r'\bdeja de (mandarme|decirme que me vaya) a (dormir|acostar\w*)\b|'
    r'\bdeja de decirme que me (acueste|duerma)\b')
_DESACT = re.compile(r'\b(desactiva|apaga|quita|saca)\w* (el )?modo (de )?una mas\b')
_ACT = re.compile(r'\b(activa|enciende|prende|pon)\w* (el )?modo (de )?una mas\b|'
                  r'\bvuelve a (avisarme|decirme) (para|que me) (dormir|acueste|vaya a dormir)\b')
# "una más" que se entiende siempre (lleva dormir/acostar o el juego)
_UNA_FUERTE = re.compile(
    r'^(?:(?:ya|bueno|ok|oka|si|dale) )*(?:solo |nada mas )?(?:una|1) (?:partida |ultima )?mas(?: partida)? '
    r'y (?:me acuesto|a dormir|me voy a dormir|me duermo|a la cama|a acostarme)\b|'
    r'\b(?:juego|jugare|hago|voy a jugar|me juego|me echo) (?:solo )?(?:una|1) (?:partida )?mas\b|'
    r'^(?:(?:ya|bueno|ok|si) )*(?:la|una) ultima(?: partida)? y (?:me acuesto|a dormir|me duermo)\b')
# "una más" / "la última" a secas: solo justo después de un aviso
_UNA_CORTA = re.compile(
    r'^(?:(?:ya|bueno|ok|oka|si|dale) )*(?:solo |nada mas )?(?:una|1) (?:partida )?mas(?: y ya| no mas| nomas)?$|'
    r'^(?:(?:ya|bueno|ok|si) )*(?:la|una) ultima(?: partida)?(?: y ya)?$')


def entender(texto, tras_aviso=False):
    """'una_mas' | 'silencio' | 'activar' | 'desactivar' | None. tras_aviso = Claude avisó hace poco (acepta "una más"
 a secas)."""
    n = _n(re.sub(r'^\W*(?:(?:oye|hey|ey|hola)\W+)?(?:claude|claude|claudia|claude|claude|claude)\b[\s,.!?¡¿:;-]*', '',
                  str(texto or ''), flags=re.I))
    if not n or len(n.split()) > 16:
        return None
    if _DESACT.search(n):
        return 'desactivar'
    if _ACT.search(n):
        return 'activar'
    if _SILENCIO.search(n):
        return 'silencio'
    if _UNA_FUERTE.search(n) or (tras_aviso and _UNA_CORTA.search(n)):
        return 'una_mas'
    return None


# ---------------------------------------------------------------------------------------------- vigilante
class UnaMas:
    """Todo lo de afuera se inyecta (así se prueba con horas y eventos simulados):
 cfg(clave, defecto) · decir(texto) · contexto() -> (pj, estilo, idioma) · libre() -> bool · ventana() -> (título,
 exe, ruta) · inactivo() -> s · partida_lol() -> bool · juegos_extra() -> lista · ahora() · azar."""

    def __init__(self, cfg, decir=None, contexto=None, libre=None, log=None, archivo=ARCHIVO, ventana=None,
                 inactivo=None, partida_lol=None, juegos_extra=None, ahora=None, azar=None, registrar=False):
        self.cfg = cfg
        self.decir = decir or (lambda t: None)
        self.contexto = contexto or (lambda: ('claude', 'normal', 'es'))
        self.libre = libre or (lambda: True)
        self.log = log or (lambda m, *a: None)
        self.archivo = archivo
        if ventana is None or inactivo is None:
            import horas
            ventana = ventana or horas.ventana_activa
            inactivo = inactivo or horas.segundos_inactivo
        if partida_lol is None:
            partida_lol = lambda: False
        self.ventana, self.inactivo, self.partida_lol = ventana, inactivo, partida_lol
        self.juegos_extra = juegos_extra or (lambda: list(self.cfg('juegos_extra_exe', []) or [])
                                             + list(self.cfg('horas_juegos_exe', []) or []))
        self.ahora = ahora or time.time
        self.azar = azar or random.Random()
        self.estado = self._cargar()
        self.pendiente = None            # (desde cuándo decirlo, motivo 'lol'|'juego', creado)
        self.t_juego_ini = None          # inicio del juego seguido (otros juegos)
        self.t_juego_ult = None          # última vez visto jugando
        self.lol_abierta = False
        self.lol_fin = False             # ya se vio el fin de ESTA partida (GameEnd)
        self._prox_proc = 0.0
        self._prox_vent = 0.0
        if registrar:
            try:
                lol_comentarios = None
                lista = getattr(lol_comentarios, 'AL_TERMINAR', None)
                if lista is not None:
                    lista.append(self.fin_partida_lol)
            except Exception:
                pass

    # --- estado (memoria\una_mas.json)
    def _cargar(self):
        try:
            with open(self.archivo, encoding='utf-8') as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except Exception:
            return {}

    def _guardar(self):
        try:
            os.makedirs(os.path.dirname(self.archivo), exist_ok=True)
            tmp = self.archivo + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(self.estado, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.archivo)
        except Exception as e:
            self.log('Una más: no pude guardar el estado (%s)' % e)

    def _noche(self, ahora):
        """El estado de ESTA noche (se reinicia cada noche)."""
        k = noche_de(ahora).isoformat()
        if self.estado.get('noche') != k:
            silencio = self.estado.get('silencio') == k
            self.estado = {'noche': k, 'avisos': 0, 'una_mas': False, 't_ultimo': self.estado.get('t_ultimo', 0)}
            if silencio:
                self.estado['silencio'] = k
        return self.estado

    # --- condiciones
    def activo(self):
        return bool(self.cfg('una_mas', True))

    def tarde(self, ahora):
        return es_tarde(ahora, self.cfg('hora_dormir', {'semana': '00:30', 'finde': '02:00'}))

    def callado_hoy(self, ahora):
        return self._noche(ahora).get('silencio') == noche_de(ahora).isoformat()

    def cada_s(self):
        return 60.0 * float(self.cfg('una_mas_cada_min', 30) or 30)

    def en_enfriamiento(self, ahora):
        return ahora - float(self.estado.get('t_ultimo', 0) or 0) < self.cada_s()

    def tras_aviso(self, ahora=None):
        """¿Avisó hace menos de 10 min? (entonces "una más" a secas se entiende)."""
        ahora = ahora or self.ahora()
        return ahora - float(self.estado.get('t_ultimo', 0) or 0) < 600

    def puede(self, ahora):
        return self.activo() and self.tarde(ahora) and not self.callado_hoy(ahora) and not self.en_enfriamiento(ahora)

    # --- eventos
    def _pedir(self, ahora, motivo, espera=0.0):
        if not self.puede(ahora):
            return False
        if self.pendiente is None:
            self.pendiente = (ahora + espera, motivo, ahora)
            self.log('Una más: aviso pendiente (%s)' % motivo)
        return True

    def fin_partida_lol(self, ahora=None):
        """Lo llama lol_comentarios al ver el GameEnd (victoria o derrota)."""
        ahora = ahora or self.ahora()
        if self.lol_fin:
            return
        self.lol_fin = True
        self._pedir(ahora, 'lol', ESPERA_TRAS_LOL_S)

    def _mirar_lol(self, ahora):
        if ahora < self._prox_proc:
            return
        self._prox_proc = ahora + 10.0
        abierta = bool(self.partida_lol())
        if abierta and not self.lol_abierta:
            self.lol_abierta, self.lol_fin = True, False
        elif not abierta and self.lol_abierta:
            self.lol_abierta = False
            if not self.lol_fin:                       # sin GameEnd visto (comentarios apagados): al cerrar el juego
                self._pedir(ahora, 'lol')
            self.lol_fin = False

    def _mirar_juego(self, ahora):
        if ahora < self._prox_vent:
            return
        self._prox_vent = ahora + 30.0
        _tit, exe, _ruta = self.ventana() or ('', '', '')
        prog = os.path.splitext(os.path.basename(str(exe or '')).lower())[0]
        try:
            import horas
            juego = horas.es_juego_exe(prog, self.juegos_extra())
        except Exception:
            juego = False
        juego = juego and prog != LOL_EXE and float(self.inactivo() or 0) < INACTIVO_MAX_S
        if juego:
            if self.t_juego_ini is None or (self.t_juego_ult and ahora - self.t_juego_ult > CORTE_JUEGO_S):
                self.t_juego_ini = ahora
            self.t_juego_ult = ahora
            minutos = float(self.cfg('una_mas_juego_min', 50) or 50)
            if ahora - self.t_juego_ini >= minutos * 60 and self.puede(ahora):
                if self._pedir(ahora, 'juego'):
                    self.t_juego_ini = ahora           # el siguiente, tras otro rato de juego seguido
        elif self.t_juego_ult and ahora - self.t_juego_ult > CORTE_JUEGO_S:
            self.t_juego_ini = self.t_juego_ult = None

    # --- una vuelta (cada ~1 s desde funciones_dia)
    def paso(self, ahora=None):
        """Devuelve la frase dicha o None."""
        ahora = ahora or self.ahora()
        if not self.activo():
            self.pendiente = None
            return None
        tarde = self.tarde(ahora)
        if tarde:
            self._mirar_lol(ahora)
        else:
            self.lol_abierta = self.lol_fin = False
        self._mirar_juego(ahora)
        if self.pendiente is None:
            return None
        cuando, motivo, creado = self.pendiente
        if ahora < cuando:
            return None
        if not self.puede(ahora) or ahora - creado > PENDIENTE_MAX_S + ESPERA_TRAS_LOL_S:
            self.pendiente = None
            return None
        if motivo == 'juego' and self.lol_abierta and not self.lol_fin:
            return None                                # hay una partida de LoL en curso: nunca durante la partida
        if not self.libre():
            return None
        self.pendiente = None
        return self._avisar(ahora, motivo)

    def _avisar(self, ahora, motivo):
        e = self._noche(ahora)
        if e.get('una_mas'):
            nivel = 'recuerdo'
        else:
            nivel = min(3, int(e.get('avisos', 0)) + 1)
        pj, estilo, idioma = self.contexto()
        texto = frase(nivel, pj, estilo, idioma, ahora, self.azar)
        if not texto:
            return None
        e['avisos'] = int(e.get('avisos', 0)) + 1
        e['una_mas'] = False
        e['t_ultimo'] = ahora
        self._guardar()
        self.log('Una más: aviso %d (%s, %s) -> "%s"' % (e['avisos'], motivo, nivel, texto.split(SEP_JA)[-1].strip()))
        self.decir(texto)
        return texto

    # --- lo que dice el usuario
    def dijo_una_mas(self, ahora=None):
        ahora = ahora or self.ahora()
        self._noche(ahora)['una_mas'] = True
        self._guardar()
        return TXT_UNA_MAS

    def silenciar_hoy(self, ahora=None):
        ahora = ahora or self.ahora()
        self._noche(ahora)['silencio'] = noche_de(ahora).isoformat()
        self.pendiente = None
        self._guardar()
        return TXT_SILENCIO

    def soltar_silencio(self, ahora=None):
        ahora = ahora or self.ahora()
        self._noche(ahora).pop('silencio', None)
        self._guardar()
