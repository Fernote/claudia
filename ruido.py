"""Ruido (29-10): frases cortas sin orden clara ("gaiete", "Let enter", "Kai, Teng.", "reporte.", "Malfoyez Eterna.")
que Whisper sacó de ruido o de algo que no era para Claude. Antes iban al intérprete (Haiku) o a Claude, que gastaban
tokens y a veces preguntaban cosas raras ("¿Te pongo la canción Malfoyez Eterna?").

Regla CONSERVADORA (ante la duda, NO es ruido):
 - 1 a 3 palabras, al menos 3 letras en total, sin "?".
 - Sin pregunta ni pendiente abierta (eso lo revisa claudia.py antes de llamar).
 - NINGUNA palabra es conocida: ni palabra de enlace del español (de, la, el, en, mi, que...), ni social
 (hola, gracias, ok...), ni del mundo de Claude (música, video, pantalla, YouTube...), ni empieza como un verbo de
 orden (pon, abre, cierra, sube...), ni es un número, ni un nombre guardado (apps, sitios, playlists, canales,
 contactos, lugares de Discord). Las palabras se comparan también "como suenan" (v=b, z=s, ce=se...) y con un
 parecido >= 88 % contra el vocabulario del mundo de Claude.

Sin dependencias de claudia.py: lo usa Asistente._es_ruido y la prueba pruebas\\prueba_ruido.py.
"""
import json
import os
import re
import time
import unicodedata

try:
    from rapidfuzz import fuzz
except Exception:                     # sin rapidfuzz: solo comparación exacta / por raíz
    fuzz = None

BASE = os.path.dirname(os.path.abspath(__file__))
MEMORIA = os.path.join(BASE, 'memoria')

# palabras de enlace y de uso diario: si aparece una, la frase tiene forma de español y no se descarta
ENLACE = set('''
a al el la lo los las le les un una uno unos unas de del en con por para pa sin sobre hasta desde entre
mi mis tu tus su sus me te se nos y e o u ni que quien quienes como cuando donde cual cuales cuanto cuanta cuantos
cuantas esa ese eso esas esos esta este esto estas estos aqui aca ahi alla si no ya mas menos muy tan otra otro otras
otros todo toda todos todas nada algo alguien yo ella ellos ellas usted hay es son soy eres era fue estoy estas esta
estan tengo tienes tiene puedes puede quiero quieres quiere necesito sabes vamos voy va bien mal ahora luego despues
antes hoy manana ayer noche tarde dia rato vez veces porque pero tambien solo sola igual mismo misma
'''.split())

SOCIAL = set('''
hola holi holis buenas buenos wena hey chao chau adios gracias graciaas oka okay ok okey vale dale bueno listo perfecto
genial bacan claro perdon disculpa jaja jajaja jeje jiji sip nop nel sii yes sorry bravo excelente super
buen buena trabajo hecho mejor peor gusta gusto oye amor linda lindo bonita cuidado feliz triste cansado sueno
'''.split())

# mundo de Claude (sustantivos y nombres que solos ya pueden ser una orden o una respuesta)
DOMINIO = set('''
musica cancion canciones tema temas video videos volumen sonido audio pantalla pantallas barra tareas ventana ventanas
pestana pestanas pagina paginas navegador brave chrome youtube music spotify discord whatsapp steam kick twitch netflix
juego juegos lol league riot terminal consola cmd claude claudio cloud code claudia claude claude claude claude clima
tiempo hora horas fecha reunion reuniones calendario agenda celular celu telefono luces luz nota notas recordatorio
alarma alarmas timer temporizador pomodoro portapapeles copiado copie precio precios rutina captura foto internet wifi mute playlist playlists lista mix radio album artista siguiente
anterior pausa play stop next pause full screen completa chibi modo personalidad voz japones espanol diario memoria
automejoras tsundere yandere brujita sensei profesora mentora disfraz bruja parlantes audifonos microfono salida tailscale mensaje chat mensajes
dolar uf utm aplicacion app programa programas archivo archivos carpeta escritorio windows pc computador equipo
mensaje llamada grupo canal servidor primera primero segunda segundo tercera tercero cuarto quinto ultimo ultima
dos tres cuatro cinco seis siete ocho nueve diez cien mitad maximo minimo izquierda derecha arriba abajo
espacio libre disco discos ssd temporales temperatura grafica tarjeta gpu nvidia procesador cpu ram gigas
camara camarita verme mirarme cafe energetica monster redbull agua taza
'''.split())                                  # 02-12: cámara viva ("ya puedes verme", bebidas); 29-10: salud del PC ("espacio libre", "temporales", "la gráfica")

# raíces de verbos de orden (la palabra EMPIEZA así): "ponme", "abrela", "cierralo", "subele", "mutéate"...
RAICES = tuple('''
pon pone abr abra cierr cerr sub baj pas cant toc reproduc mut desmut silenc call par deten deteng sigu segu cambi
muev mov mostr muestr ocult escond busc lee lea mir dej recuerd avis anot apunt guard borr quit salt adelant retroced
repit repet vuelv volv minimiz maximiz agrand achic cort termin apag prend enciend encend reinici inici arranc
carg recarg descarg instal desinstal actualiz revis dim dig deci cuent cont explic habl escuch ayud hac haz hag
arregl resum traduc envi mand escrib llam acept rechaz conect desconect despiert duerm descans esper sal entr
fij divid separ junt tom sac captur grab suen sona coloc ocup abre cierra muer paus elimin
'''.split())

_FONETICA = ((r'v', 'b'), (r'z', 's'), (r'c([ei])', r's\1'), (r'qu', 'k'), (r'c', 'k'), (r'h', ''), (r'll', 'y'),
             (r'w', 'u'), (r'x', 'ks'), (r'(.)\1', r'\1'))


def normalizar(t):
    t = unicodedata.normalize('NFD', str(t).lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'[^a-z0-9ñ ]+', ' ', t).strip()


def fonetica(p):
    for a, b in _FONETICA:
        p = re.sub(a, b, p)
    return p


_DOMINIO_FON = {fonetica(p) for p in DOMINIO | SOCIAL}
_RAICES_FON = tuple(sorted({f for f in (fonetica(r) for r in RAICES) if len(f) >= 3}))   # "lee" -> "le": muy corta

# nombres guardados por el usuario (memoria\*.json): se releen si cambian (mtime)
_GUARDADOS = {'mtime': None, 'palabras': set(), 't': 0.0}
_ARCHIVOS = ('playlists_ytm.json', 'canales_aprendidos.json', 'contactos.json', 'discord_lugares.json',
             'musica_aprendida.json')


def _juntar(obj, salida, profundidad=0):
    if profundidad > 4:
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(k, str) and not k.startswith('_') and not k.startswith('@'):
                salida.add(k)
            if k in ('nombre', 'nombre_whatsapp', 'nombre_en_discord') and isinstance(v, str):
                salida.add(v)
            _juntar(v, salida, profundidad + 1)
    elif isinstance(obj, list):
        for v in obj:
            _juntar(v, salida, profundidad + 1)


def palabras_guardadas():
    """Palabras (normalizadas, >= 3 letras) de los nombres que el usuario guardó. Caché: revisa cada 60 s."""
    if time.time() - _GUARDADOS['t'] < 60 and _GUARDADOS['mtime'] is not None:
        return _GUARDADOS['palabras']
    _GUARDADOS['t'] = time.time()
    marcas = []
    for a in _ARCHIVOS:
        try:
            marcas.append(os.path.getmtime(os.path.join(MEMORIA, a)))
        except OSError:
            marcas.append(0)
    if marcas == _GUARDADOS['mtime']:
        return _GUARDADOS['palabras']
    textos = set()
    for a in _ARCHIVOS:
        try:
            with open(os.path.join(MEMORIA, a), encoding='utf-8') as f:
                _juntar(json.load(f), textos)
        except Exception:
            pass
    palabras = set()
    for t in textos:
        palabras.update(w for w in normalizar(t).split() if len(w) >= 3 and not w.isdigit())
    _GUARDADOS.update(mtime=marcas, palabras=palabras)
    return palabras


def palabra_conocida(w, extras=()):
    """True si la palabra (normalizada) es de español común, del mundo de Claude, un verbo de orden o un nombre."""
    if not w:
        return False
    if any(c.isdigit() for c in w):
        return True                                   # "pon la 2", "al 50"
    if w in ENLACE or w in SOCIAL or w in DOMINIO or w in extras:
        return True
    f = fonetica(w)
    if f in _DOMINIO_FON or w.startswith(RAICES) or f.startswith(_RAICES_FON):
        return True
    if fuzz is not None and len(w) >= 5:
        for d in DOMINIO:
            if abs(len(d) - len(w)) <= 2 and fuzz.ratio(f, fonetica(d)) >= 88:
                return True
    return False


def _guia_whisper():
    """02-12 (habla rápida): el texto guía de Whisper (VOZ_PROMPT de claudia.py, ya con la frase chilena) y la
 frase chilena sola. Sin importar claudia: se lee del módulo ya cargado (Claudia corre como __main__)."""
    import sys
    guia = ''
    for nombre in ('claudia', '__main__'):
        mod = sys.modules.get(nombre)
        if mod is not None and isinstance(getattr(mod, 'VOZ_PROMPT', None), str):
            guia = mod.VOZ_PROMPT
            break
    try:
        import chileno
        chilena = chileno.FRASE_CHILENA
    except Exception:
        chilena = ''
    return guia, chilena


def eco_guia(texto, guia=None, chilena=None):
    """02-12 (habla rápida, respaldos _antes_hablarapido_20261202): True si Whisper copió su propio texto guía en
 vez de oír algo (pasa con ruido, risas o música): "Claude Code, NTE, LoL, Claude, Claude." (30-11 y 02-12
 quedó como pedido) o "Ya , entiendes, enseguida...". Regla prudente: (a) 4+ palabras seguidas de la frase chilena (que no
 trae órdenes), o (b) 2+ oraciones seguidas del texto guía ("Oculta la barra de tareas. Agranda YouTube"), o
 (c) 04-12: 2+ oraciones y TODAS copia de una del guía, aunque sea la misma repetida (oracion_guia). Una oración
 sola del guía ("Canta Senbonzakura con Claude Claude", "Oculta la barra de tareas") NO se toca aquí: puede ser un
 pedido de verdad; claudia._copia_guia_revisar la decide con tu voz."""
    if guia is None or chilena is None:
        g2, c2 = _guia_whisper()
        guia = g2 if guia is None else guia
        chilena = c2 if chilena is None else chilena
    n = normalizar(texto or '')
    if not n:
        return False
    if chilena and len(n.split()) >= 4 and (' %s ' % n) in (' %s ' % normalizar(chilena)):
        return True
    if not guia:
        return False
    partes = [normalizar(p) for p in re.split(r'[.!?¿¡;]+', texto or '')]
    partes = [p for p in partes if p]
    if len(partes) < 2 or len(n.split()) < 3:
        return False
    oraciones = [normalizar(p) for p in re.split(r'[.!?¿¡;]+', guia)]
    g = ' | '.join(p for p in oraciones if p)
    if (' %s ' % ' | '.join(partes)) in (' %s ' % g):
        return True
    # 04-12 (_antes_eco_guia_20261204): la MISMA oración repetida ("Canta Senbonzakura con Claude Claude. Canta
    # Senbonzakura con Claude Claude.", 03-12 17:01 se aceptó y armó un pedido raro): todas las oraciones son copia
    # de una del guía (de 3+ palabras; la última puede venir cortada) = copia, aunque no vayan seguidas en el guía
    return all(oracion_guia(p, guia, cortada=(i == len(partes) - 1)) for i, p in enumerate(partes))


def oracion_guia(texto, guia=None, cortada=False):
    """04-12 (_antes_eco_guia_20261204): True si `texto` es UNA oración del texto guía de Whisper, igual o casi igual
 (rapidfuzz >= 90), o su comienzo con un nombre largo ("Canta Senbonzakura." de "Canta Senbonzakura con Claude
 Claude."). Solo oraciones del guía de 3+ palabras: "Cierra esa." (2) es una orden común y no se toca.
 cortada=True: también vale un comienzo cortado a mitad de palabra ("... Canta Senbonza", fin del audio).
 Ojo: una oración sola puede ser un pedido de verdad; quien llama decide con la voz (claudia._copia_guia_revisar)."""
    if guia is None:
        guia = _guia_whisper()[0]
    n = normalizar(texto or '')
    pal = n.split()
    if not guia or len(pal) < 2:
        return False
    for o in (normalizar(p) for p in re.split(r'[.!?¿¡;]+', guia)):
        if len(o.split()) < 3:
            continue
        if n == o:
            return True
        if o.startswith(n + ' ') and any(len(w) >= 8 for w in pal):
            return True                               # "canta senbonzakura" (nombre largo: no "abre youtube")
        if cortada and o.startswith(n) and len(n) >= 10:
            return True                               # "canta senbonza" (audio cortado, solo tras otra copia)
        if fuzz is not None and len(pal) >= 3 and fuzz.ratio(n, o) >= 90:
            return True
    return False


def es_ruido(texto, extras=(), max_palabras=3):
    """Motivo (texto corto) si la frase parece ruido; None si puede ser algo de verdad. NO revisa pendientes ni
 preguntas abiertas: eso lo hace quien llama (claudia.py). 02-12: también si es una copia del texto guía de
 Whisper (eco_guia), de cualquier largo."""
    try:
        if eco_guia(texto):
            return 'copia del texto guía de Whisper, no algo que oí'
    except Exception:
        pass
    if not texto or '?' in texto or '¿' in texto:
        return None
    n = normalizar(texto)
    palabras = n.split()
    if not palabras or len(palabras) > max_palabras:
        return None
    if len(n.replace(' ', '')) < 3:
        return None                                   # las de <= 2 letras ya las atiende _frase_social
    extras = set(extras) | palabras_guardadas()
    if any(palabra_conocida(w, extras) for w in palabras):
        return None
    return 'ninguna palabra conocida (%d palabra%s)' % (len(palabras), '' if len(palabras) == 1 else 's')
