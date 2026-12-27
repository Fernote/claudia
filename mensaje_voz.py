"""Mensajes por voz: "Claude, escríbele a X que ..." (prototipo 20-11; ENCENDIDO el 02-12 con las decisiones del usuario).

claudia.py lo engancha en `_entender_y_hacer` después de WhatsApp/Discord (config `mensaje_por_voz`). Diseño:
informes\\Ideas y planes\\diseno_compra_y_mensajes_20261120.md; decisiones del 02-12 en docs\\HISTORIAL_TECNICO.md
("Compra y mensajes por voz ENCENDIDOS"):
- Slack = BORRADOR (`mensaje_slack` "borrador": slack_borrador.py, firma del guardia; él lo envía).
- Correo = ventana Redactar de Gmail con todo escrito; él aprieta Enviar.
- Discord a personas (MD) = `mensaje_discord_md`, MUY delicada ("sí" + "confirmo"), solo personas que el bot ya
 resolvió sin duda (memoria\\discord_personas.json, se llena al confirmar un MD con "por Discord").
- WhatsApp = el flujo verificado de siempre (claudia.py: la ÚNICA tecla Enter tras el "sí"), sin ampliarlo.
- Tono: las preguntas con el tono de la personalidad/personaje (`mensaje_tono` "personalidad", tono_preguntas.py).

Qué agrega a lo que ya existe (whatsapp.py y discord_miku.py ya mandan mensajes si dices "por WhatsApp" o
"por Discord"):
- "escríbele a una persona que llego tarde" SIN decir la app: busca a la persona en una agenda única (contactos de
 WhatsApp, lugares de Discord, directorio de personas de los proyectos con su correo/Slack) y elige el canal
 (si hay más de uno pregunta "¿Por WhatsApp o por correo?").
- Desambiguación: "¿Cuál una persona: una persona o otra persona?" / "¿Es una persona?".
- Correo: SOLO borrador (la ventana de redactar de Gmail con todo escrito; el usuario aprieta Enviar).
- Slack: hoy prohibido escribir. Modo "fuera" (por defecto): ofrece copiar el texto para que lo pegue el usuario.
 Modo "borrador": deja un borrador en Slack (requiere aprobar el cambio en el guardia; ver el informe).
- Siempre "¿Lo envío?" con el texto EXACTO dictado. El contenido nunca se cambia (el tono de personalidad solo
 cambia cómo pregunta Claude, nunca el mensaje).
- Nunca: contraseñas, datos de tarjetas, mensajes desde el celular por WhatsApp (nadie mira la pantalla), abrir
 WhatsApp o el correo mientras transmites.

El envío real entra por `ejecutores` (por defecto vacío = no manda nada). claudia.py le pasaría el flujo verificado de
whatsapp.py (la excepción de UNA tecla Enter), el bot de discord_miku.py, la ventana de Gmail, etc.
Prueba: pruebas\\prueba_mensaje_voz.py (todo simulado).
"""
import json
import os
import re
import time
import urllib.parse

import si_no
import tono_preguntas
import whatsapp

try:
    import brave_seguridad as _seg
except Exception:
    _seg = None

BASE = os.path.dirname(os.path.abspath(__file__))
LUGARES_DISCORD = os.path.join(BASE, 'memoria', 'discord_lugares.json')
PERSONAS_DISCORD = os.path.join(BASE, 'memoria', 'discord_personas.json')
PERSONAS = os.path.join(BASE, 'memoria', 'personas_proyectos.json')

CLAVE_CONFIG = 'mensaje_por_voz'
POR_DEFECTO = {                           # lo seguro si falta la clave; lo encendido vive en config.json (02-12)
    'mensaje_por_voz': False,
    'mensaje_canales': ['whatsapp', 'discord', 'correo'],   # orden de preferencia; Slack y MD se suman según su modo
    'mensaje_slack': 'fuera',             # 'fuera' (copiar al portapapeles) | 'borrador' (slack_borrador.py)
    'mensaje_tono': 'neutro',             # 'neutro' | 'personalidad' (solo cómo PREGUNTA Claude; nunca el mensaje)
    'mensaje_discord_md': False,          # 02-12: mensajes directos de Discord a personas ("sí" + "confirmo")
}
CANALES = ('whatsapp', 'discord', 'discord_md', 'correo', 'slack')
NOMBRE = {'whatsapp': 'WhatsApp', 'discord': 'Discord', 'discord_md': 'mensaje directo de Discord', 'correo': 'correo',
          'slack': 'Slack'}
LARGO_MAX = {'whatsapp': 1500, 'discord': 2000, 'discord_md': 2000, 'correo': 5000, 'slack': 3000}
PLAZO_RESPUESTA_S = 60

_CANAL_RX = [
    ('whatsapp', whatsapp.APP),
    ('discord', r'dis ?cord|discor'),
    ('correo', r'correo(?: electronico)?|e ?mail|mail|gmail|mensaje de correo'),
    ('slack', r'slack|eslac|eslak'),
]
_VERBO = whatsapp.VERBO
_INICIO = re.compile(r'^[\s,.!¡]*(?:(?:oye|ya|ahora|claude|claudia|claude|hey|porfa|por favor|mira|bueno|ok|oka|y|puedes|'
                     r'podrias|me haces el favor de)[\s,.!¡]+)+')
_NO_PERSONA = re.compile(r'^(?:a |al |a la )?(?:claude|claude|claude|claude|claude|claudia|claude|claudio|chatgpt|'
                         r'gemini|google|alexa|siri|ti|mi|todos|todo el mundo|nadie)\b')
_CAMPO = re.compile(r'\ben (?:el|la|ese|esa|este|esta) (?:campo|caja|casilla|cuadro|buscador|barra|formulario|recuadro|'
                    r'documento|archivo|bloc|nota)\b')
_SECRETO = re.compile(r'\b(?:contrasena|contrasenas|password|passwd|clave (?:de|del) (?:banco|tarjeta|cuenta|correo|wifi)|'
                      r'pin de la tarjeta|cvv|cvc|codigo de seguridad|codigo de verificacion|token)\b')
_TARJETA = re.compile(r'(?<!\d)(?:\d[ -]?){13,19}(?!\d)')
_CAMBIAR = re.compile(r'\b(?:cambialo|cambiale|corrigelo|corrige|otra vez|de nuevo|mejor (?:dile|pon)|no,? (?:dile|pon))\b')
_CORREO_OK = re.compile(r'^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$')

PREGUNTA_ENVIO = dict({'neutro': tono_preguntas.BASE['enviar'], 'normal': tono_preguntas.BASE['enviar']},
                      **{k: v.get('enviar', tono_preguntas.BASE['enviar']) for k, v in tono_preguntas.TONOS.items()
                         if k != 'normal'})


def normalizar(t):
    return whatsapp.normalizar(t)


def tiene_secreto(texto):
    """Contraseñas, códigos o números de tarjeta: esos mensajes no se mandan por voz."""
    return bool(_SECRETO.search(normalizar(texto)) or _TARJETA.search(texto or '') or
                (_seg is not None and _seg.tiene_tarjeta(texto or '')))


def canal_dicho(n):
    """('correo', (inicio, fin)) del canal nombrado en el texto plano, o (None, None)."""
    for canal, rx in _CANAL_RX:
        m = re.search(r'(?:\b(?:por|en|al|del|via|a traves de|con|un|una|el|mi)\s+(?:el\s+|mi\s+|un\s+)?)?\b(?:' + rx +
                      r')\b', n)
        if m:
            return canal, m.span()
    return None, None


def _tapar(t, a, b):
    return t[:a] + ' ' * (b - a) + t[b:]


def _asunto(texto, p):
    """("... con asunto Reunión del lunes, dile que ...") -> (asunto, texto y plano con el asunto tapado)."""
    m = re.search(r'\b(?:y\s+|con\s+)?(?:el\s+)?asunto\s+(?:es\s+|dice\s+|de\s+)?', p)
    if not m:
        return '', texto, p
    resto = p[m.end():]
    f = re.search(r'\s*(?:[,;:]|\by (?:el mensaje|que|dile|el texto)\b|\bdiciendo\b|\bel mensaje\b|\bque (?:diga|dice)\b|'
                  r'\bdile que\b)', resto)
    fin = m.end() + (f.start() if f else len(resto))
    asunto = texto[m.end():fin].strip(' ,.;:')
    texto, p = _tapar(texto, m.start(), fin), _tapar(p, m.start(), fin)
    return asunto, texto, p


def entender(texto, nombres=None):
    """None | ('prohibido', {motivo}) | ('mensaje', {destinatario, mensaje, canal, asunto}).
 nombres: nombres conocidos de la agenda (para "escríbele a una persona" sin decir la app ni "mensaje")."""
    original = texto or ''
    p = whatsapp._plano(original)                      # mismo largo que el original: se corta por posición
    m0 = _INICIO.match(p)
    if m0:
        original, p = original[m0.end():], p[m0.end():]
    n = normalizar(original)
    if not n or len(n.split()) > 60:
        return None
    if not re.match(r'^(?:' + _VERBO + r'|(?:un |el )?(?:mensaje|correo|mail)\s+(?:a|al|para)\b)', n):
        return None
    if re.match(r'^escribeme\b', n) or _CAMPO.search(n):
        return None                                    # "escríbeme..." (dictado propio) / "escribe X en el campo"
    contactos = {k: '' for k in (nombres or [])}
    # OJO: whatsapp.separar borra "WhatsApp" en TODO el texto, también dentro del mensaje. Para no cambiar nunca lo
    # dictado se le pasa una copia con esas palabras tapadas por '#' y el mensaje se recorta del ORIGINAL por posición.
    prot = original
    for m in re.finditer(r'\b' + whatsapp.APP + r'\b', p):
        prot = prot[:m.start()] + '#' * (m.end() - m.start()) + prot[m.end():]

    def _separar(t):
        d, msj = whatsapp.separar(t, contactos)
        pos = t.rfind(msj) if msj else -1
        return d, msj, pos

    _d0, msj0, pos0 = _separar(prot)
    inicio_msj = pos0 if pos0 >= 0 else len(prot)
    canal, span = canal_dicho(p[:inicio_msj])          # el canal se busca solo ANTES del mensaje
    asunto = ''
    if canal == 'correo':
        asunto, prot_a, _p = _asunto(prot[:inicio_msj], p[:inicio_msj])
        prot = prot_a + prot[inicio_msj:]
    if span:
        prot = _tapar(prot, *span)
    dest, msj_p, pos = _separar(prot)
    mensaje = original[pos:pos + len(msj_p)] if pos >= 0 else msj_p
    # "...que llego tarde, por WhatsApp" al final = el canal (se ve en el "¿Lo envío?" con el texto exacto)
    mf = re.search(r'[\s,]*\b(?:por|en|al|via)\s+(?:el\s+)?(' + '|'.join(rx for _c, rx in _CANAL_RX) + r')\s*[.!]?$',
                   whatsapp._plano(mensaje))
    if canal is None and mf:
        canal = next(c for c, rx in _CANAL_RX if re.fullmatch(rx, mf.group(1)))
        mensaje = whatsapp.limpiar_mensaje(mensaje[:mf.start()])
    dest = dest.replace('#', ' ')
    dest = re.sub(r'^(?:un|una)\s+(?:correo|mail|mensaje)\s+(?:a|al|para)\s+', '', dest.strip(), flags=re.I).strip()
    dn = normalizar(dest)
    if not dn or len(dn.split()) > 4 or _NO_PERSONA.match(dn):
        return None
    if canal is None and not re.search(r'\b(?:mensaje|mensajito|correo|mail|recado)\b', n):
        if not any(whatsapp.puntaje(dest, k) >= 88 for k in (nombres or [])):
            return None                                # "dile a la tele que..." sigue su camino de siempre
    if tiene_secreto(mensaje) or tiene_secreto(asunto):
        return ('prohibido', {'motivo': 'contraseñas, códigos o datos de tarjetas'})
    return ('mensaje', {'destinatario': dest, 'mensaje': mensaje, 'canal': canal, 'asunto': asunto})


# ------------------------------------------------------------------ agenda única (solo lectura)

def _leer(ruta):
    try:
        with open(ruta, encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def de_whatsapp(ruta=None):
    out = []
    for nombre, val in whatsapp.cargar_contactos(ruta).items():
        dato = {'numero': whatsapp.numero_de(val),
                'nombre_whatsapp': val.get('nombre_whatsapp', '') if isinstance(val, dict) else ''}
        out.append({'nombre': nombre, 'alias': [], 'canales': {'whatsapp': dato}})
    return out


def de_discord(ruta=None):
    """Solo canales de texto donde está el bot (el bot NO manda mensajes directos a personas)."""
    out = []
    for nombre, v in _leer(ruta or LUGARES_DISCORD).items():
        if str(nombre).startswith('_') or not isinstance(v, dict) or v.get('tipo') in ('voz', 'md') \
                or v.get('servidor') == '@me':
            continue
        out.append({'nombre': nombre, 'alias': [v.get('nombre_en_discord', '')] if v.get('nombre_en_discord') else [],
                    'canales': {'discord': {'lugar': nombre}}, 'es_canal': True})
    return out


def de_discord_personas(ruta=None):
    """02-12: personas de Discord que el bot ya resolvió sin duda (y el usuario confirmó un MD con "confirmo").
 memoria\\discord_personas.json: {"nombre que dices": {"id": "123...", "nombre_en_discord": "...", ...}}."""
    out = []
    for nombre, v in _leer(ruta or PERSONAS_DISCORD).items():
        if str(nombre).startswith('_') or not isinstance(v, dict) or not re.fullmatch(r'\d{15,22}', str(v.get('id', ''))):
            continue
        alias = [x for x in (v.get('nombre_en_discord'), v.get('usuario')) if isinstance(x, str) and x]
        out.append({'nombre': nombre, 'alias': alias,
                    'canales': {'discord_md': {'id': str(v['id']), 'nombre': v.get('nombre_en_discord') or nombre,
                                               'usuario': v.get('usuario', '')}}})
    return out


def de_personas(ruta=None):
    """Directorio de personas de los proyectos (personas_proyectos.json): correo y usuario de Slack."""
    out = []
    for pid, P in (_leer(ruta or PERSONAS).get('personas') or {}).items():
        if not isinstance(P, dict) or P.get('yo'):
            continue
        canales = {}
        correos = [c for c in (P.get('correos') or []) if isinstance(c, str) and _CORREO_OK.match(c)]
        if correos:
            canales['correo'] = correos[0]
        if P.get('slack'):
            canales['slack'] = P['slack'] if isinstance(P['slack'], str) else json.dumps(P['slack'])
        if not canales:
            continue
        alias = [a for a in [P.get('corto', '')] + list(P.get('alias') or []) + list(P.get('variantes') or [])
                 if isinstance(a, str) and a]
        out.append({'nombre': P.get('nombre') or P.get('corto') or pid, 'alias': alias, 'canales': canales,
                    'proyectos': sorted((P.get('proyectos') or {}).keys())[:3]})
    return out


def armar_agenda(fuentes):
    """Une las listas: misma persona si el nombre (o un alias) normalizado coincide EXACTO. Nada de adivinar."""
    agenda = []
    for lista in fuentes:
        for c in lista or []:
            claves = {normalizar(x) for x in [c['nombre']] + list(c.get('alias') or []) if normalizar(x)}
            igual = None
            for a in agenda:
                if bool(a.get('es_canal')) != bool(c.get('es_canal')):
                    continue
                if claves & {normalizar(x) for x in [a['nombre']] + a['alias']}:
                    igual = a
                    break
            if igual is None:
                agenda.append({'nombre': c['nombre'], 'alias': list(c.get('alias') or []), 'canales': dict(c['canales']),
                               'es_canal': bool(c.get('es_canal')), 'proyectos': list(c.get('proyectos') or [])})
            else:
                for k, v in c['canales'].items():
                    igual['canales'].setdefault(k, v)
                igual['alias'] += [x for x in [c['nombre']] + list(c.get('alias') or []) if x not in igual['alias']]
    return agenda


def agenda_real():
    return armar_agenda([de_whatsapp(), de_discord(), de_personas(), de_discord_personas()])


def nombres_de(agenda):
    out = []
    for a in agenda:
        out += [a['nombre']] + [x for x in a['alias'] if len(normalizar(x)) >= 3]
    return out


def buscar(dicho, agenda):
    """('uno'|'confirmar'|'varios'|'ninguno', [entradas]). Mismo criterio que whatsapp.resolver."""
    puntos = []
    for a in agenda:
        p = max([whatsapp.puntaje(dicho, x) for x in [a['nombre']] + a['alias'] if x] or [0])
        if p >= 75:
            puntos.append((p, a))
    puntos.sort(key=lambda x: -x[0])
    exactos = [a for p, a in puntos if p == 100]
    if len(exactos) == 1:
        return 'uno', exactos
    if len(exactos) > 1:
        return 'varios', exactos[:3]
    if not puntos:
        return 'ninguno', []
    if len(puntos) == 1 or puntos[0][0] - puntos[1][0] >= 12:
        return ('uno' if puntos[0][0] >= 88 else 'confirmar'), [puntos[0][1]]
    return 'varios', [a for _, a in puntos[:3]]


def url_borrador_gmail(para, asunto, cuerpo):
    """Ventana de redactar de Gmail con todo escrito (NO envía: el usuario aprieta Enviar)."""
    q = urllib.parse.urlencode({'view': 'cm', 'fs': '1', 'to': para, 'su': asunto or '', 'body': cuerpo or ''},
                               quote_via=urllib.parse.quote)
    return 'https://mail.google.com/mail/?' + q


# ------------------------------------------------------------------ el asistente

class AsistenteMensaje:
    """Flujo "escríbele a X". Nada se manda sin "sí"; el texto que se manda es el dictado, tal cual.

 decir(texto) voz de Claude
 cfg dict de config (claves de POR_DEFECTO)
 agenda lista de armar_agenda (por defecto agenda_real(), solo lectura)
 ejecutores {'whatsapp': f(contacto, mensaje) -> (ok, motivo),
 'discord': f(lugar, mensaje) -> (ok, motivo),
 'correo': f(url_borrador) -> (ok, motivo),
 'discord_md': f(id_usuario, nombre, mensaje) -> (ok, motivo),
 'slack': f(contacto, mensaje) -> (ok, motivo) (borrador),
 'whatsapp_flujo': f(contacto, mensaje) -> el flujo verificado de claudia.py,
 'copiar': f(texto) -> bool}
 transmitiendo(), a_distancia() -> bool
 personalidad(), personaje() -> 'normal' | 'tsundere' ... / 'claude' | 'claude' ... (si mensaje_tono = personalidad)
 registrar(evento) -> guardia.log / claudia.log (por defecto nada)
 en_hilo(f, *args) -> claudia: el envío/borrador en un hilo (Slack tarda unos segundos)
 """

    def __init__(self, decir, cfg=None, agenda=None, ejecutores=None, transmitiendo=None, a_distancia=None,
                 personalidad=None, registrar=None, ahora=None, personaje=None, en_hilo=None):
        self.decir = decir
        self.en_hilo = en_hilo
        self.cfg = cfg if cfg is not None else {}
        self._agenda = agenda
        self._agenda_fija = agenda is not None
        self._t_agenda = 0.0
        self.ejecutores = ejecutores or {}
        self.transmitiendo = transmitiendo or (lambda: False)
        self.a_distancia = a_distancia or (lambda: False)
        self.personalidad = personalidad or (lambda: 'normal')
        self.personaje = personaje or (lambda: 'claude')
        self.registrar = registrar or (lambda ev: None)
        self.ahora = ahora or time.time
        self.pendiente = None

    def _c(self, k):
        cfg = self.cfg() if callable(self.cfg) else self.cfg
        v = cfg.get(k)
        return POR_DEFECTO[k] if v is None else v

    def activo(self):
        return bool(self._c('mensaje_por_voz'))

    def agenda(self):
        """La agenda (solo lectura). La real se vuelve a leer cada 2 min (contactos nuevos sin reiniciar)."""
        if self._agenda_fija:
            return self._agenda
        if self._agenda is None or self.ahora() - self._t_agenda > 120:
            self._agenda, self._t_agenda = agenda_real(), self.ahora()
        return self._agenda

    def nombres(self):
        return nombres_de(self.agenda())

    def _di(self, t):
        self.decir(t)
        return t

    def _pend(self, etapa, d):
        self.pendiente = {'etapa': etapa, 't': self.ahora(), 'datos': d}

    def canales_permitidos(self):
        """Canales que Claude elige sola cuando no dices la app. Slack solo si está en modo "borrador" (en modo
 "fuera" únicamente si lo nombras, y entonces ofrece copiar el texto)."""
        orden = [c for c in self._c('mensaje_canales') if c in CANALES and c not in ('slack', 'discord_md')]
        if self._c('mensaje_discord_md'):
            orden.append('discord_md')
        return orden + (['slack'] if self._c('mensaje_slack') == 'borrador' else [])

    def pregunta_envio(self, tipo='enviar'):
        """La pregunta de Claude con el tono de la personalidad/personaje (si `mensaje_tono` = personalidad)."""
        con_tono = self._c('mensaje_tono') == 'personalidad'
        try:
            pj, pers = self.personaje(), self.personalidad()
        except Exception:
            pj, pers = 'claude', 'normal'
        return tono_preguntas.pregunta(tipo, pj, pers, con_tono)

    # --- entrada
    def atender(self, accion, datos):
        if accion == 'prohibido':
            self.registrar({'evento': 'niega', 'motivo': datos.get('motivo', '')})
            return self._di('Eso no lo mando: contraseñas, códigos y datos de tarjetas no van por mensaje.')
        if not self.activo():
            return self._di('Los mensajes sin decir la app todavía están apagados. Por ahora dime "por WhatsApp" o '
                            '"por Discord".')
        if accion != 'mensaje':
            return ''
        d = dict(datos)
        tipo, cands = buscar(d['destinatario'], self.agenda())
        if tipo == 'ninguno':
            return self._di('No tengo a %s en tus contactos. Si es de WhatsApp, dime "escríbele a %s por WhatsApp" y '
                            'lo busco ahí.' % (d['destinatario'], d['destinatario']))
        if tipo == 'varios':
            self._pend('elegir', dict(d, opciones=cands))
            nombres = [c['nombre'] for c in cands]
            return self._di('¿Cuál %s: %s?' % (d['destinatario'], ' o '.join([', '.join(nombres[:-1]), nombres[-1]])
                                                if len(nombres) > 1 else nombres[0]))
        if tipo == 'confirmar':
            self._pend('es', dict(d, contacto=cands[0]))
            return self._di('¿Es %s?' % cands[0]['nombre'])
        return self._con_contacto(dict(d, contacto=cands[0]))

    def _con_contacto(self, d):
        c = d['contacto']
        if d.get('canal') == 'discord' and 'discord' not in c['canales'] and 'discord_md' in c['canales']:
            if not self._c('mensaje_discord_md'):
                return self._di('Los mensajes directos de Discord están apagados. Solo escribo en canales de tus '
                                'servidores.')
            d = dict(d, canal='discord_md')
        if d.get('canal'):
            if d['canal'] not in c['canales'] and not (d['canal'] == 'whatsapp' and not c.get('es_canal')):
                return self._di('No tengo %s de %s.' % ({'correo': 'el correo', 'slack': 'el Slack',
                                                         'discord': 'un canal de Discord',
                                                         'whatsapp': 'el WhatsApp'}[d['canal']], c['nombre']))
            return self._con_canal(d)
        posibles = [k for k in self.canales_permitidos() if k in c['canales']]
        if not posibles:
            return self._di('No sé por dónde escribirle a %s.' % c['nombre'])
        if len(posibles) == 1:
            return self._con_canal(dict(d, canal=posibles[0]))
        self._pend('canal', dict(d, posibles=posibles[:3]))
        return self._di('¿Por %s?' % ' o por '.join(NOMBRE[k] for k in posibles[:3]))

    def _con_canal(self, d):
        canal, c = d['canal'], d['contacto']
        if self.a_distancia() and canal in ('whatsapp', 'correo'):
            return self._di('Desde el celular no mando por %s: necesito que estés frente al PC. Hazlo desde el PC.'
                            % NOMBRE[canal])
        if self.transmitiendo() and canal in ('whatsapp', 'correo'):
            return self._di('Estás transmitiendo: ahora no abro %s. Pídemelo cuando termines.' % NOMBRE[canal])
        if canal == 'whatsapp' and self.ejecutores.get('whatsapp_flujo'):
            # 02-12: WhatsApp sigue por el flujo verificado de siempre (claudia.py: abre el chat, "¿Lo envío?" con el
            # texto exacto y la ÚNICA tecla Enter tras el "sí"). Aquí solo se le pasa la persona y el texto.
            self.pendiente = None
            if d.get('mensaje') and tiene_secreto(d['mensaje']):
                return self.atender('prohibido', {'motivo': 'contraseñas, códigos o datos de tarjetas'})
            self.registrar({'evento': 'a_whatsapp', 'canal': canal, 'para': c['nombre']})
            try:
                self.ejecutores['whatsapp_flujo'](c, d.get('mensaje') or '')
            except Exception as e:
                self.registrar({'evento': 'falla', 'canal': canal, 'para': c['nombre'], 'motivo': type(e).__name__})
                return self._di('No pude abrir WhatsApp.')
            return ''
        if canal == 'slack' and self._c('mensaje_slack') != 'borrador':
            if not d.get('mensaje'):
                return self._di('Por Slack todavía no escribo. Dime el mensaje con "dile que..." y te lo copio para que '
                                'lo pegues tú.')
            self._pend('copiar', d)
            return self._di('Por Slack todavía no escribo. ¿Te copio el mensaje para que lo pegues tú?')
        if not d.get('mensaje'):
            self._pend('dictado', d)
            return self._di('¿Qué le digo a %s?' % c['nombre'])
        return self._preguntar(d)

    def _preguntar(self, d):
        canal, c, msj = d['canal'], d['contacto'], d['mensaje']
        if tiene_secreto(msj):
            self.pendiente = None
            return self.atender('prohibido', {'motivo': 'contraseñas, códigos o datos de tarjetas'})
        if len(msj) > LARGO_MAX[canal]:
            self.pendiente = None
            return self._di('El mensaje es muy largo para %s.' % NOMBRE[canal])
        self._pend('enviar', d)
        self.registrar({'evento': 'pregunta', 'nivel': 'muy_delicada' if canal == 'discord_md' else 'delicada',
                        'canal': canal, 'para': c['nombre'], 'mensaje': msj[:80]})
        if canal == 'correo':
            asunto = (' con asunto «%s»' % d['asunto']) if d.get('asunto') else ''
            return self._di('Te dejo listo un correo a %s%s: «%s». Lo envías tú. %s'
                            % (c['nombre'], asunto, msj, self.pregunta_envio('dejar')))
        if canal == 'slack':
            return self._di('Te dejo un borrador en Slack para %s: «%s». Lo envías tú. %s'
                            % (c['nombre'], msj, self.pregunta_envio('dejar')))
        if canal == 'discord_md':
            md = c['canales']['discord_md']
            quien = md.get('nombre') or c['nombre']
            usuario = (' (arroba %s)' % md['usuario']) if md.get('usuario') else ''
            return self._di('Mensaje directo por Discord a %s%s: «%s». %s'
                            % (quien, usuario, msj, self.pregunta_envio()))
        return self._di('Por %s a %s: «%s». %s' % (NOMBRE[canal], c['nombre'], msj, self.pregunta_envio()))

    # --- respuestas
    def responder(self, texto):
        p = self.pendiente
        if not p:
            return False
        if self.ahora() - p['t'] > PLAZO_RESPUESTA_S:
            self.pendiente = None
            return False
        etapa, d = p['etapa'], p['datos']
        n = normalizar(texto)
        r = si_no.respuesta(texto)
        if etapa == 'dictado':
            self.pendiente = None
            msj, _fin = whatsapp.quitar_fin_dictado(texto)
            if not msj:
                self._di('No escuché el mensaje, así que no mando nada.')
                return True
            self._preguntar(dict(d, mensaje=msj))
            return True
        if etapa == 'elegir':
            elegido = whatsapp.elegir_opcion(texto, [o['nombre'] for o in d['opciones']])
            self.pendiente = None
            if not elegido:
                if r == 'no':
                    self._di('Listo, no mando nada.')
                    return True
                return False
            c = next(o for o in d['opciones'] if o['nombre'] == elegido)
            self._con_contacto(dict(d, contacto=c))
            return True
        if etapa == 'es':
            self.pendiente = None
            if r == 'si':
                self._con_contacto(d)
            elif r == 'no':
                self._di('Entonces no sé a quién. Dímelo con nombre y apellido.')
            else:
                return False
            return True
        if etapa == 'canal':
            elegido = next((k for k in d['posibles'] if re.search(r'\b(?:' + dict(_CANAL_RX)[k] + r')\b', n)), None)
            self.pendiente = None
            if not elegido:
                if r == 'no':
                    self._di('Listo, no mando nada.')
                    return True
                return False
            self._con_canal(dict(d, canal=elegido))
            return True
        if etapa == 'copiar':
            self.pendiente = None
            if r == 'si':
                f = self.ejecutores.get('copiar')
                if f and f(d['mensaje']):
                    self._di('Listo, lo copié. Pégalo tú en Slack.')
                else:
                    self._di('No pude copiarlo.')
                return True
            if r == 'no':
                self._di('Listo, no copio nada.')
                return True
            return False
        if etapa == 'enviar':
            if _CAMBIAR.search(n) and r != 'si':
                self._pend('dictado', d)
                self._di('¿Qué le digo entonces a %s?' % d['contacto']['nombre'])
                return True
            self.pendiente = None
            if r == 'no':
                self.registrar({'evento': 'no', 'canal': d['canal'], 'para': d['contacto']['nombre']})
                self._di('Listo, no lo envío.')
                return True
            if r != 'si':
                return False                     # otra frase suelta la pregunta: nada se manda
            if d['canal'] == 'discord_md':       # 02-12: MD a una persona = muy delicada ("sí" y después "confirmo")
                self._pend('confirmo', d)
                self._di('Es un mensaje directo a una persona. Para mandarlo di "confirmo".')
                return True
            self._lanzar(d)
            return True
        if etapa == 'confirmo':
            self.pendiente = None
            if re.search(r'\b(?:confirmo|lo confirmo|confirmado)\b', n) and r != 'no':
                self._lanzar(d)
            else:
                self.registrar({'evento': 'no', 'canal': d['canal'], 'para': d['contacto']['nombre'],
                                'motivo': 'sin confirmo'})
                self._di('No dijiste "confirmo", así que no lo mando.')
            return True
        return False

    def _lanzar(self, d):
        if self.en_hilo is not None:
            self.en_hilo(self._ejecutar, d)
        else:
            self._ejecutar(d)

    def _ejecutar(self, d):
        canal, c, msj = d['canal'], d['contacto'], d['mensaje']
        f = self.ejecutores.get(canal)
        if f is None:
            return self._di('En este borrador todavía no mando mensajes de verdad. Te dejé el texto en el historial.')
        try:
            if canal == 'whatsapp':
                ok, motivo = f(c, msj)
            elif canal == 'discord':
                ok, motivo = f(c['canales']['discord']['lugar'], msj)
            elif canal == 'discord_md':
                md = c['canales']['discord_md']
                ok, motivo = f(md['id'], md.get('nombre') or c['nombre'], msj)
            elif canal == 'correo':
                para = c['canales'].get('correo', '')
                if not _CORREO_OK.match(para or ''):
                    return self._di('El correo de %s no se ve bien, así que no armo el borrador.' % c['nombre'])
                ok, motivo = f(url_borrador_gmail(para, d.get('asunto', ''), msj))
            else:                                # slack: f(contacto, mensaje) -> borrador (slack_borrador.py)
                ok, motivo = f(c, msj)
        except Exception as e:
            ok, motivo = False, type(e).__name__
        self.registrar({'evento': 'enviado' if ok else 'falla', 'canal': canal, 'para': c['nombre'], 'motivo': motivo})
        if not ok:
            if canal == 'whatsapp':
                return self._di('Te dejé el mensaje escrito, apriétale enviar tú.')
            if canal == 'slack' and self.ejecutores.get('copiar') and self.ejecutores['copiar'](msj):
                return self._di('No pude dejar el borrador en Slack%s. Te copié el mensaje: pégalo tú.'
                                % ((' (%s)' % motivo) if motivo else ''))
            return self._di('No pude%s.' % ((': ' + motivo) if motivo else ''))
        if canal == 'correo':
            return self._di('Listo, te dejé el correo escrito. Revísalo y apriétale Enviar tú.')
        if canal == 'slack':
            return self._di('Listo, el borrador quedó en Slack. Envíalo tú.')
        return self._di('Enviado a %s.' % c['nombre'])
