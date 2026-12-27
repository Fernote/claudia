"""Red local para "promesas sin marca" (26-11).

A veces Claude (Haiku) responde "te pongo música" / "le subo el volumen" pero NO escribe la marca
[ACCION: tipo | arg], y entonces no pasa nada. Este módulo SOLO LEE la respuesta (y el pedido) y dice qué hacer:

 detectar(respuesta, pedido) -> None o dict:
 {'que': 'hacer', 'tipo': t, 'arg': a} acción inocua y clara: Claudia la hace por su camino local
 (música, pausa, siguiente, volumen, clima, calendario)
 {'que': 'preguntar', 'tipo': t, 'arg': a, abrir / juego / página / video / anotar / recordar:
 'pregunta': '...'} Claudia pregunta "¿Lo hago?" y lo hace solo con tu "sí"
 {'que': 'honesta', 'frase': '...'} algo delicado (cerrar, borrar, mandar, apagar...): NUNCA se
 hace; solo se corrige con una frase honesta

Nunca ejecuta nada (eso lo hace claudia.py). Sin dependencias: se prueba solo con pruebas\\prueba_promesas.py.
"""
import re
import unicodedata


def _norm(t):
    t = unicodedata.normalize('NFKD', (t or '').lower())
    t = ''.join(c for c in t if not unicodedata.combining(c))
    return re.sub(r'[ \t]+', ' ', t).strip()


# frases que NO son promesa: ofrecer, preguntar, condicionar o negar
_NO_PROMESA = re.compile(
    r'\b(si quieres|si gustas|si te tinca|si prefieres|quieres que|te parece|puedo|podria|podemos|prefieres|'
    r'cuando quieras|cuando me digas|no puedo|no te puedo|no alcanzo|no tengo como|no tengo acceso|no se|'
    r'me dices|dime (si|que|cual)|avisame|deberia|deberias|podrias|puedes|tu (pon|sube|abre)|'
    r'no (te )?(pongo|subo|bajo|abro|anoto|cierro))\b')

# lo delicado: nunca se hace por esta red (solo frase honesta)
_DELICADO = re.compile(
    r'\b(?:te |le |lo |la |los |las )?(cierro|cerrare|apago|apagare|reinicio|borro|borrare|elimino|eliminare|'
    r'mando|mandare|envio|enviare|publico|bloqueo|compro|cobro|desinstalo|formateo|respondo el mensaje|'
    r'le escribo|le respondo)\b(?!\s+(?:un |una )?(?:beso|besito|abrazo|abrazote|saludo|saludito|animo|fuerza|'
    r'buena onda|vibras|energia|carino|la musica|la cancion|el tema|el video|lo que suena))')

_DIA = re.compile(r'\b(pasado manana|manana|hoy|lunes|martes|miercoles|jueves|viernes|sabado|domingo|'
                  r'fin de semana|finde)\b')

# objetos de "pongo X" que no son música
_PONGO_NO_MUSICA = re.compile(r'^(?:el |la |un |una )?(?:volumen|video|videito|pausa|play|alarma|recordatorio|'
                              r'temporizador|nota|pantalla|atencion|ojo|cuidado|al tanto|al dia|a pensar|'
                              r'feliz|contenta|contento|triste|nerviosa|nervioso|roja|rojo|seria|serio|a trabajar|'
                              r'las pilas|manos|de acuerdo|en (?:modo|orden|contexto)|a tu lado|aqui)\b')

_PONGO = re.compile(r'\b(?:te |le )?(?:pongo|pondre|coloco|reproduzco|dejo sonando|voy a poner(?:te)?|'
                    r'te voy a poner|pongamos)\s+(.+)')
_SIGUIENTE = re.compile(r'\b(?:paso|salto|pasamos|saltamos|adelanto)\s+(?:a\s+)?(?:la\s+)?(?:siguiente|otra cancion|'
                        r'otro tema|otra|esta cancion|esta|la cancion|el tema)\b|'
                        r'\b(?:cambio|cambiamos)\s+(?:de cancion|la cancion|esta cancion|a otra cancion|a la siguiente)\b|'
                        r'\bsiguiente cancion\b')
_ANTERIOR = re.compile(r'\b(?:vuelvo|regreso|volvemos)\s+a\s+la\s+(?:cancion\s+)?anterior\b|'
                       r'\bpongo la (?:cancion )?anterior\b')
_PAUSA = re.compile(r'\b(?:pauso|pausare|le pongo pausa|le doy pausa|pongo en pausa)\b|'
                    r'\b(?:detengo|paro|apago)\s+(?:la musica|la cancion|el tema|lo que suena|el video)\b')
_PLAY = re.compile(r'\b(?:reanudo|le doy play|le pongo play|sigo con la musica|vuelvo a poner la musica)\b')
_SUBO = re.compile(r'\b(?:le |te )?(subo|aumento|subire)\b')
_BAJO = re.compile(r'\b(?:le |te )?(bajo|disminuyo|bajare)\b')
_VOL_OBJ = re.compile(r'\b(volumen|sonido|un poco|un poquito|mas fuerte|harto|caleta|altiro|a ver si|'
                      r'el audio|la musica)\b')
_REVISO = r'(?:reviso|revisare|reviso|veo|vere|miro|mirare|chequeo|consulto|reviso|busco|averiguo)'
_REVISAR = re.compile(r'\b(?:(?:voy a|dejame|deja|deja me|dejeme|ahora|ya|te)\s+)?' r'(?:revisar|ver|mirar|chequear|'
                      r'consultar|averiguar)\b|\b' + _REVISO + r'\b')
_CLIMA = re.compile(r'\b(clima|pronostico|tiempo que (?:hace|va a hacer)|lluvia|llover|temperatura)\b')
_CALENDARIO = re.compile(r'\b(calendario|agenda|reuniones|reunion)\b')
_ABRO = re.compile(r'\b(?:te |le )?(?:abro|abrire|voy a abrir(?:te)?|te voy a abrir|abriendo|lanzo)'
                   r'\s+(.+)')
_VIDEO = re.compile(r'\b(?:te )?(?:pongo|busco|buscare|voy a buscar(?:te)?|te voy a buscar)\s+(?:un |unos |el )?'
                    r'(?:video|videos|videito)s?\s+(?:de\s+)?(.+)')
_ANOTO = re.compile(r'\b(?:lo |te lo )?(?:anoto|apunto|anotare|apuntare|lo anote|anotado|apuntado|lo dejo anotado)'
                    r'\b[:,]?\s*(?:que\s+)?(.*)')
_RECUERDO = re.compile(r'\b(?:te lo recuerdo|te recuerdo|te recordare|te aviso|te avisare|te pongo un recordatorio|'
                       r'recordatorio (?:listo|puesto|pedido|anotado))\b')


# 01-12: "puse/prendí/apagué/cambié el aire", "lo dejo en frío" (el aire de la pieza) sin haberlo hecho
_AIRE = re.compile(r'\b(aire|acondicionado|climatizador)\b')
_AIRE_NO = re.compile(r'\b(aire libre|al aire|tomar aire|en el aire|aire fresco|corriente de aire|los aires)\b')
_AIRE_HICE = re.compile(r'\b(puse|prendi|encendi|apague|cambie|deje|ajuste|subi|baje|active|configure|'
                        r'lo pongo|te lo pongo|te pongo|le pongo|lo prendo|te lo prendo|lo apago|te lo dejo|'
                        r'lo cambio|te lo cambio)\b')
FRASE_AIRE = ('Ojo: en realidad no le cambié nada al aire. Pídemelo directo, por ejemplo: Claude, pon el aire en '
              'frío.')


def _frases(texto):
    return [f.strip() for f in re.split(r'(?<=[.!?¡¿\n])\s+|\n', texto or '') if f.strip()]


def _objeto(resto):
    """'algo tranquilo para bajar el ritmo. dime...' -> 'algo tranquilo'."""
    resto = re.split(r'[.,;:!?(]|\s(?:para|pa|a ver|asi|mientras|que te|y te|y asi|y ya|si|porque|como)\s', resto)[0]
    resto = re.sub(r'^(?:un poco de|un poquito de|algo de|unos?|unas?)\s+', '', resto.strip())
    return resto.strip(' "\'')


def _dia(*textos):
    for t in textos:
        m = _DIA.search(_norm(t))
        if m:
            d = m.group(1)
            return 'sabado' if d in ('fin de semana', 'finde') else d
    return 'hoy'


def _es_promesa(frase):
    return not frase.rstrip().endswith('?') and not _NO_PROMESA.search(frase)


def _original(texto, q):
    """Devuelve el pedazo de `texto` (con tildes y mayúsculas) que normalizado es `q`; si no está, q tal cual."""
    chars, idx = [], []
    for i, c in enumerate(texto or ''):
        for x in unicodedata.normalize('NFKD', c.lower()):
            if not unicodedata.combining(x):
                chars.append(x)
                idx.append(i)
    k = ''.join(chars).find(q or '\0')
    if k < 0:
        return q
    return texto[idx[k]: idx[k + len(q) - 1] + 1]


def detectar(respuesta, pedido=''):
    """Qué hacer con una respuesta de Claude SIN marca [ACCION] que promete algo (ver arriba). None = nada.
 El argumento sale con sus tildes y mayúsculas ("abro el LoL" -> "LoL", "comprar pan para mamá")."""
    r = _detectar(respuesta, pedido)
    if r and r.get('arg'):
        bonito = _original(respuesta, r['arg'])
        if bonito == r['arg']:
            bonito = _original(pedido, r['arg'])
        if r.get('pregunta'):
            r['pregunta'] = r['pregunta'].replace(r['arg'], bonito)
        r['arg'] = bonito
    return r


def _detectar(respuesta, pedido=''):
    if not respuesta or '[CONFIRMAR]' in respuesta or '[ACCION' in respuesta.upper():
        return None
    ped = _norm(pedido)
    for crudo in _frases(respuesta)[:4]:
        f = _norm(crudo)
        # "no tengo acceso al clima / a tu calendario": sí lo tiene (Claudia lo lee); es solo lectura, se hace
        if re.search(r'\bno (?:tengo|tenemos) (?:acceso|esos datos|esa info|como (?:ver|revisar))|'
                     r'\bno (?:puedo|alcanzo a) (?:ver|revisar|consultar|mirar)\b', f):
            if _CLIMA.search(f):
                return {'que': 'hacer', 'tipo': 'clima', 'arg': _dia(crudo, pedido)}
            if _CALENDARIO.search(f):
                return {'que': 'hacer', 'tipo': 'calendario', 'arg': _dia(crudo, pedido)}
        if not _es_promesa(f):
            continue
        # 01-12 (_antes_aire_modos_20261201): Claude sin herramientas dijo "Listo, puse el aire en modo frío" SIN
        # hacerlo. El aire solo lo maneja Claudia por su camino local: nunca se hace desde aquí, solo se corrige.
        if _AIRE.search(f) and not _AIRE_NO.search(f) and _AIRE_HICE.search(f):
            return {'que': 'honesta', 'frase': FRASE_AIRE}
        m = _DELICADO.search(f)
        if m:
            return {'que': 'honesta', 'frase': 'Ojo: eso no lo alcancé a hacer, y eso no lo hago sin una orden '
                                               'clara. Pídemelo directo si lo quieres.'}
        if _SIGUIENTE.search(f):
            return {'que': 'hacer', 'tipo': 'siguiente', 'arg': ''}
        if _ANTERIOR.search(f):
            return {'que': 'hacer', 'tipo': 'anterior', 'arg': ''}
        if _PLAY.search(f):
            return {'que': 'hacer', 'tipo': 'play', 'arg': ''}
        if _PAUSA.search(f):
            return {'que': 'hacer', 'tipo': 'pausa', 'arg': ''}
        mv = _VIDEO.search(f)
        if mv and _objeto(mv.group(1)):
            q = _objeto(mv.group(1))
            return {'que': 'preguntar', 'tipo': 'youtube', 'arg': q,
                    'pregunta': 'Uy, no alcancé a ponerlo. ¿Te busco el video de %s?' % q}
        if (_SUBO.search(f) or _BAJO.search(f)) and (_VOL_OBJ.search(f) or re.search(
                r'\b(volumen|subele|sube|subir|subelo|bajale|baja|bajar|bajalo|fuerte|despacio|no se escucha|'
                r'no se oye)\b', ped)):
            if not re.search(r'\b(subo|bajo|subire|bajare|aumento|disminuyo)\s+(?:el |la |los |las |tu |un poco )?'
                             r'(?:archivo|foto|documento|nota|carpeta|pestana|pagina|precio|brillo|animo|moral|'
                             r'autoestima|energia|nivel|ritmo|cambio)\b', f):
                return {'que': 'hacer', 'tipo': 'volumen', 'arg': 'bajar' if _BAJO.search(f) and not _SUBO.search(f)
                        else 'subir'}
        mp = _PONGO.search(f)
        if mp:
            obj = _objeto(mp.group(1))
            musical = re.search(r'\b(pon|ponme|ponle|pone|coloca|reproduce|musica|cancion|canciones|tema|temas|'
                                r'escuchar|playlist|lista|relaj|tranquil|lofi|chill|aburr)', ped + ' ' + obj)
            if obj and musical and not _PONGO_NO_MUSICA.match(obj):
                if re.match(r'^(?:algo|musica|una cancion|canciones|temas|otra cosa)$', obj):
                    obj = _objeto(re.sub(r'^.*?\b(?:pon|ponme|ponle|coloca|reproduce)\s+', '', ped)) or 'musica'
                return {'que': 'hacer', 'tipo': 'musica', 'arg': obj}
        if _REVISAR.search(f) and _CLIMA.search(f):
            return {'que': 'hacer', 'tipo': 'clima', 'arg': _dia(crudo, pedido)}
        if _REVISAR.search(f) and _CALENDARIO.search(f):
            return {'que': 'hacer', 'tipo': 'calendario', 'arg': _dia(crudo, pedido)}
        ma = _ABRO.search(f)
        if ma and _objeto(ma.group(1)):
            q = _objeto(ma.group(1))
            sin_art = re.sub(r'^(?:el|la|los|las|tu|mi)\s+', '', q)
            return {'que': 'preguntar', 'tipo': 'abrir', 'arg': sin_art,
                    'pregunta': 'Uy, no alcancé a abrirlo. ¿Abro %s?' % q}
        if _RECUERDO.search(f):
            q = re.sub(r'^.*?\b(?:acuerdame|recuerdame|avisame|recordarme|acordarme)\s+(?:de\s+|que\s+)?', '', ped)
            if q and q != ped or re.search(r'\b(en|a las|manana|hoy)\b', ped):
                return {'que': 'preguntar', 'tipo': 'recordar', 'arg': q,
                        'pregunta': 'Uy, no alcancé a dejar el recordatorio. ¿Te lo pongo: %s?' % q}
            return {'que': 'honesta', 'frase': 'Uy, el recordatorio no quedó puesto. Pídemelo de nuevo con la hora.'}
        mn = _ANOTO.search(f)
        if mn:
            q = _objeto(mn.group(1)) if mn.group(1) else ''
            if not q:
                q = re.sub(r'^.*?\b(?:anota|anotar|apunta|apuntar|anotame)\s+(?:que\s+)?', '', ped)
                q = '' if q == ped else q
            if q:
                return {'que': 'preguntar', 'tipo': 'anotar', 'arg': q,
                        'pregunta': 'Uy, no alcancé a anotarlo. ¿Lo anoto: %s?' % q}
            return {'que': 'honesta', 'frase': 'Uy, eso no quedó anotado. Dímelo de nuevo y lo anoto.'}
    return None
