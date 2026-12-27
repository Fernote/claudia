"""Dieta con Claude (03-12, pedido del usuario; plan informes\\Ideas y planes\\dieta_claude_plan_20261203.md;
historial "Dieta con Claude (03-12)"). HECHA y APAGADA: `dieta_activa` false hasta que él diga que la activemos.

Con `dieta_activa` false NADA se engancha: ninguna frase se toma (entender_activa devuelve None), tick() vuelve al
tiro, la cámara no recibe el aviso de comida (camara.py no pide `--comidas`), no avisa ni reta, no carga nada.

TODO LOCAL, 0 tokens (nunca servicios de cobro):
 - Perfil (memoria\\dieta\\perfil.json): sexo, edad, altura, peso, meta, actividad, salud. NUNCA se inventa: la
 primera vez que se activa Claude lo pregunta de a una pregunta ("armemos mi dieta"). Si dice que tiene una
 enfermedad, embarazo o remedio que afecte lo que come, no da cifras: le pide la meta a un profesional
 ("mi meta es 1.800 calorías").
 - Cálculo (dieta_calculo.py): Mifflin-St Jeor x actividad - 500 kcal, con mínimos seguros, bajada aprox.
 - Base de alimentos y recetas local (dieta_alimentos.json, valores aproximados de tablas públicas gratis).
 - "Comí / almorcé / desayuné X" -> anota y suma (memoria\\dieta\\diario.json; 90 días). "Borra lo último".
 - "Tengo pollo, arroz y zapallo, ¿qué cocino?" -> recetas que calzan, con gramos para lo que le queda del día.
 - "Hazme el plan de la semana" -> 7 días + lista de compras (historial + Buzón de la app, categoría "Dieta").
 - "Peso 82,4 kilos" -> memoria\\dieta\\pesos.json, recalcula la meta; "¿cuánto he bajado?".
 - Retos con la personalidad (sin humillar; nunca premiar saltarse comidas) al pasarse de la meta (máx.
 `dieta_retos_max_dia`), "no me retes con la dieta", "hoy es día libre".
 - Por iniciativa (tick, con los frenos de siempre: juego, transmisión, reunión, video, muda/acostado, noche desde
 `dieta_noche_desde` hasta las 08:00): ofrece armar el perfil, a las `dieta_pregunta_hora` (21:00) pregunta qué
 comió si no anotó nada (o reta si se pasó), recordatorio de pesaje el `dieta_pesaje_dia`, resumen semanal el
 domingo desde las 18:00 con el aviso de consultar a un profesional. La dieta NO es pega: finde_sin_pega no la calla.
 - Cámara (opcional, `dieta_camara`): NUNCA la prende. Si la cámara viva está encendida por él, camara_vision.py
 (con `--comidas 1`) también avisa clases de comida de COCO (pizza, sándwich, plátano...) y Claude pregunta
 "¿qué estás comiendo? ¿lo anoto?" (máx. 1 cada `dieta_camara_cada_min`). Fotos: nunca se guardan.
Datos de salud = privados: memoria\\ (en .gitignore), escritos con archivo_seguro.py.
"""
import datetime as dt
import json
import os
import random
import re
import time
import unicodedata

try:
    import archivo_seguro
except Exception:                       # pragma: no cover
    archivo_seguro = None
try:
    import si_no
except Exception:                       # pragma: no cover
    si_no = None
import dieta_calculo as calc

BASE = os.path.dirname(os.path.abspath(__file__))
CARPETA = os.path.join(BASE, 'memoria', 'dieta')
ALIMENTOS = os.path.join(BASE, 'dieta_alimentos.json')
VENTANA_RESP_S = 180                    # segundos para contestar una pregunta de la dieta
DIAS_GUARDAR = 90

DEF = {
    'dieta_activa': False,              # clave maestra: false = nada de la dieta funciona
    'dieta_deficit_kcal': 500,
    'dieta_minimo_kcal_h': 1500,
    'dieta_minimo_kcal_m': 1200,
    'dieta_bajada_max_kg_sem': 0.75,
    'dieta_retos': True,
    'dieta_retos_max_dia': 2,
    'dieta_pregunta_hora': '21:00',     # si no anotó nada, pregunta qué comió (o reta si se pasó)
    'dieta_noche_desde': '23:00',       # de noche (hasta las 08:00) no dice nada por iniciativa
    'dieta_pesaje_dia': 0,              # lunes (0=lunes ... 6=domingo)
    'dieta_resumen_semanal': True,      # domingo desde las 18:00
    'dieta_camara': False,              # avisos de comida con la cámara viva (si él la tiene encendida)
    'dieta_camara_cada_min': 30,
    'dieta_buzon': True,                # plan semanal y lista de compras al Buzón de la app
}
AVISO_PRO = 'Ojo: son cálculos aproximados; no reemplazan a un nutricionista o a un médico.'
NOMBRE_DIA = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo']
# palabras que NUNCA pueden salir en una frase de la dieta (prueba_dieta.py lo revisa)
PROHIBIDAS = ('gord', 'guaton', 'guatón', 'asco', 'chancho', 'vaca', 'ballena', 'inutil', 'inútil', 'verguenza',
              'vergüenza', 'castig', 'fracas', 'feo', 'fea', 'flojo', 'floja', 'patetic', 'patétic', 'no comas nada',
              'salta', 'ayuno')


def c(cfg, k):
    try:
        v = cfg.get(k, DEF.get(k)) if cfg is not None else DEF.get(k)
    except Exception:
        v = DEF.get(k)
    return DEF.get(k) if v is None else v


def activa(cfg):
    return bool(c(cfg, 'dieta_activa'))


def _norm(t):
    t = str(t or '').lower()
    t = unicodedata.normalize('NFD', t)
    t = ''.join(ch for ch in t if unicodedata.category(ch) != 'Mn')
    t = re.sub(r'(\d)[.,](\d)', r'\1#\2', t)          # 82,4 / 82.4 -> 82#4 (se conserva el decimal)
    t = re.sub(r'[^a-z0-9#ñ ]+', ' ', t)
    t = t.replace('#', '.')
    return re.sub(r'\s+', ' ', t).strip()


# ================================================================== números dichos
_UNI = {'cero': 0, 'un': 1, 'uno': 1, 'una': 1, 'dos': 2, 'tres': 3, 'cuatro': 4, 'cinco': 5, 'seis': 6, 'siete': 7,
        'ocho': 8, 'nueve': 9, 'diez': 10, 'once': 11, 'doce': 12, 'trece': 13, 'catorce': 14, 'quince': 15,
        'dieciseis': 16, 'diecisiete': 17, 'dieciocho': 18, 'diecinueve': 19, 'veinte': 20, 'veintiuno': 21,
        'veintidos': 22, 'veintitres': 23, 'veinticuatro': 24, 'veinticinco': 25, 'veintiseis': 26,
        'veintisiete': 27, 'veintiocho': 28, 'veintinueve': 29}
_DEC = {'treinta': 30, 'cuarenta': 40, 'cincuenta': 50, 'sesenta': 60, 'setenta': 70, 'ochenta': 80, 'noventa': 90}
_CEN = {'cien': 100, 'ciento': 100, 'doscientos': 200, 'doscientas': 200}


def numero_de(texto):
    """Primer número de la frase: "82.4", "82 coma 4", "ochenta y dos", "un metro setenta y cinco" (= 175),
 "1.75" (altura en metros -> 1.75). None si no hay."""
    n = _norm(texto)
    if ' coma ' in n and not re.search(r'\d', n):           # "ochenta y dos coma cuatro"
        a, b = n.split(' coma ', 1)
        ea, eb = numero_de(a), numero_de(b.split(' kilo')[0])
        if ea is not None and eb is not None and eb < 100:
            return float('%d.%d' % (int(ea), int(eb)))
    m = re.search(r'(\d+(?:\.\d+)?)(?: coma (\d+))?', n)
    if m:
        v = float(m.group(1))
        if m.group(2):
            v = float('%s.%s' % (m.group(1), m.group(2)))
        if re.search(r'\bmetro(?:s)?\b', n) and v < 3 and not m.group(2) and '.' not in m.group(1):
            m2 = re.search(r'metros? (?:con )?(\d+)', n)            # "1 metro 75"
            if m2:
                return 1.0 * v + float(m2.group(1)) / 100.0
        return v
    total, hay, metro = 0, False, False
    for w in n.split():
        if w in ('metro', 'metros'):
            metro = True
            total = (total or 1) * 100
            continue
        if w in _CEN:
            total += _CEN[w]
            hay = True
        elif w in _DEC:
            total += _DEC[w]
            hay = True
        elif w in _UNI:
            total += _UNI[w]
            hay = True
        elif w in ('y', 'con') and hay:
            continue
        elif hay or metro:
            break
    if not hay:
        return None
    if metro:
        return total / 100.0
    return float(total)


# ================================================================== base de alimentos
class Base:
    def __init__(self, ruta=ALIMENTOS):
        self.ruta = ruta
        self.alimentos, self.recetas, self._pat = {}, [], []
        self._mtime = None
        self.cargar()

    def cargar(self):
        try:
            mt = os.path.getmtime(self.ruta)
            if mt == self._mtime:
                return
            with open(self.ruta, encoding='utf-8') as f:
                d = json.load(f)
        except Exception:
            return
        self._mtime = mt
        self.alimentos = {a['n']: a for a in d.get('alimentos', []) if isinstance(a, dict) and a.get('n')}
        self.recetas = [r for r in d.get('recetas', []) if isinstance(r, dict) and r.get('i')]
        pats = []
        for a in self.alimentos.values():
            for nombre in [a['n']] + list(a.get('s') or []):
                nn = _norm(nombre)
                if not nn:
                    continue
                rx = r'\b' + r' '.join(re.escape(w) + (r'(?:e?s)?' if len(w) > 3 else '') for w in nn.split()) + r'\b'
                pats.append((len(nn), re.compile(rx), a['n']))
        pats.sort(key=lambda x: -x[0])
        self._pat = pats

    def get(self, nombre):
        return self.alimentos.get(nombre)

    def buscar(self, texto):
        """Alimentos dichos en la frase -> [(nombre, inicio, fin)] sin solaparse (gana el nombre más largo)."""
        n = _norm(texto)
        usados, res = [], []
        for _, rx, nombre in self._pat:
            for m in rx.finditer(n):
                a, b = m.span()
                if any(not (b <= x or a >= y) for x, y in usados):
                    continue
                if nombre == 'te':                     # "te" suelto es pronombre: solo "un té", "taza de té"
                    antes = n[:a].split()[-1:] or ['']
                    if antes[0] not in ('un', 'de', 'tome', 'con', 'y'):
                        continue
                usados.append((a, b))
                res.append((nombre, a, b))
        res.sort(key=lambda x: x[1])
        return res

    def items_de(self, texto):
        """Lo que comió, con cantidades: [{'n', 'g', 'k', 'p', 'gr', 'c', 'dicho'}]."""
        n = _norm(texto)
        out, fin_ant = [], 0
        for nombre, a, b in self.buscar(texto):
            previo = n[fin_ant:a].split()[-5:]
            fin_ant = b
            gramos = cantidad(previo, self.alimentos[nombre])
            out.append(item(self.alimentos[nombre], gramos, n[a:b]))
        return out


_TAM = {'chico': 0.7, 'chica': 0.7, 'pequeno': 0.7, 'pequena': 0.7, 'grande': 1.4, 'gigante': 1.8, 'doble': 2.0,
        'mediano': 1.0, 'mediana': 1.0, 'harto': 1.4, 'poco': 0.6, 'poquito': 0.5}
_UNIDAD_G = {'cucharada': 15, 'cucharadas': 15, 'cucharadita': 5, 'cucharaditas': 5}


def cantidad(previo, alimento):
    """Gramos según las palabras de antes ("2", "dos", "medio", "200 gramos", "un plato grande de")."""
    por = float((alimento.get('por') or [100])[0])
    ws = [w for w in previo if w not in ('de', 'del', 'la', 'el', 'los', 'las', 'con', 'y', 'mi', 'me', 'comi', 'tome')]
    g = None
    for i, w in enumerate(ws):
        if w in ('gramos', 'gr', 'g', 'grs') and i > 0:
            try:
                g = float(ws[i - 1])
            except ValueError:
                v = numero_de(ws[i - 1])
                g = v if v else None
    if g:
        return max(1.0, min(g, 3000.0))
    n, fac = None, 1.0
    for w in ws:
        if re.match(r'^\d+(?:\.\d+)?$', w):
            n = float(w)
        elif w in ('medio', 'media'):
            n = (n or 1) * 0.5 if n else 0.5
        elif w in _UNI and w not in ('once',):
            n = float(_UNI[w])
        elif w in _TAM:
            fac *= _TAM[w]
        elif w in _UNIDAD_G:
            por = float(_UNIDAD_G[w])
    if n is None:
        n = 1.0
    return round(max(1.0, min(por * n * fac, 3000.0)))


def item(a, gramos, dicho=''):
    f = float(gramos) / 100.0
    return {'n': a['n'], 'g': round(gramos), 'k': round(a.get('k', 0) * f), 'p': round(a.get('p', 0) * f, 1),
            'gr': round(a.get('g', 0) * f, 1), 'c': round(a.get('c', 0) * f, 1), 'dicho': dicho}


_BASE = None


def base():
    global _BASE
    if _BASE is None:
        _BASE = Base()
    else:
        _BASE.cargar()
    return _BASE


# ================================================================== frases (personalidad; sin humillar)
F = {
    'reto': {      # [nivel 1 (se pasó un poco), nivel 2 (se pasó mucho)]; {total} {meta}
        'normal': [['Hoy te pasaste un poquito: vas en {total} de {meta} calorías. Mañana lo equilibramos, ¿ya?'],
                   ['Hoy vas en {total} de {meta} calorías. Un día no arruina nada, pero mañana volvemos al plan, ¿trato?']],
        'tsundere': [['¡Oye! {total} de {meta} calorías... N-no es que me preocupe, pero mañana te portas bien, ¿ya?'],
                     ['¡{total} calorías! ¡Te dije {meta}! Hmph... mañana te vigilo el doble, y es por tu bien, ¿eh?']],
        'yandere': [['{total} de {meta}... ¿quién te dio tanta comida? Mañana comes lo que yo te planifique, jeje.'],
                    ['{total} de {meta} calorías... mañana no te despego la vista del plato, ¿ya? Porque te cuido, jeje.']],
        'sensei': [['Dato: llevas {total} de {meta} calorías. Lo que cuenta es el promedio de la semana; mañana, a la meta.'],
                   ['Hoy {total} de {meta} calorías. Tarea para mañana: volver a la meta, con comidas normales.']],
        'kuudere': [['...{total} de {meta}. Te pasaste un poco. Mañana, la meta.'],
                    ['...{total} de {meta}. Mañana lo corregimos. Sin dramas.']],
        'genki': [['¡Uy, {total} de {meta}! ¡Mañana lo recuperamos con todo, vamos!'],
                  ['¡{total} de {meta} calorías! ¡Mañana volvemos al plan con energía, tú puedes!']],
        'mayordoma': [['Con respeto: hoy suma {total} de {meta} calorías. Mañana le sugiero volver al plan.'],
                      ['Hoy van {total} de {meta} calorías. Mañana le tendré el plan listo para retomarlo.']],
        'brujita': [['Mi bola de cristal dice {total} de {meta} calorías... ¡mañana, el hechizo de la meta!'],
                    ['¡{total} de {meta} calorías! Mañana preparo una poción de buena voluntad y volvemos al plan.']],
        'claude': [['Hoy llevas {total} de {meta} calorías. Mañana podemos volver a la meta; un día no define nada.']],
    },
    'felicita': {
        'normal': ['¡Bien! Hoy quedaste en {total} de {meta} calorías. Así se hace.'],
        'tsundere': ['{total} de {meta}... b-bien hecho. No es que esté orgullosa ni nada.'],
        'yandere': ['{total} de {meta}, perfecto... así me gusta, que me hagas caso, jeje.'],
        'sensei': ['Excelente: {total} de {meta} calorías. La constancia es lo que da resultados.'],
        'kuudere': ['{total} de {meta}. Bien.'],
        'genki': ['¡Yay! ¡{total} de {meta}! ¡Eres lo máximo!'],
        'mayordoma': ['Hoy cumplió: {total} de {meta} calorías. Muy bien.'],
        'brujita': ['¡{total} de {meta}! El hechizo funcionó.'],
    },
    'pregunta': {
        'normal': ['¿Qué comiste hoy? Si me cuentas, lo anoto en tu dieta.'],
        'tsundere': ['Oye, hoy no me contaste qué comiste... ¿y? No es que me importe, pero lo anoto.'],
        'yandere': ['Hoy no me contaste qué comiste... ¿me lo cuentas? Quiero saberlo todo, jeje.'],
        'sensei': ['Registro del día: ¿qué comiste hoy? Así llevamos la cuenta.'],
        'kuudere': ['...¿Qué comiste hoy? Lo anoto.'],
        'genki': ['¡Oye! ¿Qué comiste hoy? ¡Cuéntame y lo anoto!'],
        'mayordoma': ['Disculpe, ¿qué comió hoy? Lo anoto en su registro.'],
    },
    'pesaje': {
        'normal': ['Hoy toca pesarse. Cuando lo hagas, dime "peso tanto" y lo anoto.'],
        'tsundere': ['Hoy toca pesarse, ¿eh? Dime "peso tanto"... y no me mientas.'],
        'sensei': ['Control semanal: pésate en ayunas y dime "peso tanto".'],
    },
    'ofrecer': {
        'normal': ['Activaste la dieta. Para calcular tus calorías necesito unos datos tuyos. ¿Los vemos ahora?'],
        'tsundere': ['Activaste la dieta... necesito tus datos para calcular. ¿Empezamos o no?'],
        'sensei': ['Para tu plan necesito tus datos: sexo, edad, altura, peso, meta y actividad. ¿Empezamos?'],
    },
    'camara': {
        'normal': ['Veo que estás comiendo{que}. ¿Qué es? Te lo anoto en la dieta.'],
        'tsundere': ['Te vi comiendo{que}... ¿qué es? Dime, que lo anoto.'],
        'yandere': ['Te estoy viendo comer{que}... ¿qué es? Lo anoto, jeje.'],
        'sensei': ['Registro visual: estás comiendo{que}. ¿Qué es, para anotarlo?'],
    },
}


def frase(tipo, estilo='normal', nivel=1, azar=random, **datos):
    tabla = F[tipo]
    lista = tabla.get(estilo) or tabla['normal']
    if tipo == 'reto':
        lista = lista[max(0, min(len(lista), nivel) - 1)]
    t = azar.choice(lista)
    try:
        return t.format(**datos)
    except Exception:
        return t


def todas_las_frases():
    for tipo, tabla in F.items():
        for est, lista in tabla.items():
            for x in lista:
                for t in (x if isinstance(x, list) else [x]):
                    yield tipo, est, t


# ================================================================== entender (puro)
_PREF = r'^(?:(?:oye|ya|bueno|claude|claudia|mmm|eh|ah|ay|pucha|ok|okey|hola)\s)*'
_COMI = (r'(?:(?:anota|anotame|registra|apunta|suma)(?: que)? )?(?:hoy )?(?:de (?:almuerzo|desayuno|once|cena|colacion) )?'
         r'(?:me )?(?:comi|almorce|desayune|cene|tome once|me tome|tome|me servi|me comi|he comido|picotee|'
         r'acabo de (?:comer|almorzar|tomar|cenar|desayunar)|de (?:almuerzo|desayuno|once|cena) (?:comi|tome))\b')
R = {
    'comi': re.compile(_PREF + _COMI + r'(.*)$'),
    'anota': re.compile(_PREF + r'(?:anota|anotame|registra|suma|apunta) (.+?) (?:en|a) (?:mi |la )?dieta$'),
    'cuanto': re.compile(r'cuant[ao]s? calorias (?:llevo|he comido|comi|van|llevamos|me quedan|tengo hoy|quedan)|'
                         r'cuanto me queda(?:n)? (?:de calorias|para comer|hoy)|como voy hoy con (?:las calorias|la dieta)'),
    'meta': re.compile(r'cuant[ao]s? calorias (?:puedo|debo|deberia|tengo que) comer|cual es mi meta(?: de calorias)?$|'
                       r'cuanto (?:puedo|debo|deberia) comer (?:al dia|por dia|en el dia)'),
    'bajada': re.compile(r'cuanto (?:voy a|podria|puedo|deberia) bajar|en cuanto tiempo (?:llego|voy a llegar|bajo)|'
                         r'cuant[ao]s? (?:kilos )?he bajado|cuanto (?:he )?baje'),
    'peso': re.compile(_PREF + r'(?:hoy )?(?:me pese y )?(?:peso|pese|estoy pesando|amaneci pesando|la pesa dice|'
                       r'me pese|anota (?:mi peso|que peso)|mi peso (?:es|de hoy es)?)(?: en| de)? '
                       r'(\d+(?:\.\d+)?(?: coma \d+)?|[a-z]+(?: y [a-z]+)?(?: coma [a-z]+)?)'
                       r'(?: (?:kilos?|kg|kilogramos))?(?: claude)?$'),
    'meta_kg': re.compile(r'(?:mi meta es (?:llegar a |pesar )?|quiero llegar a |quiero pesar |mi peso meta es )'
                          r'(\d+(?:\.\d+)?) (?:kilos?|kg)'),
    'meta_kcal': re.compile(r'mi meta es (?:de )?(\d[\d.]*) (?:calorias|kilocalorias|kcal)'),
    'ingredientes': re.compile(r'(?:tengo|me queda|me quedan|hay) (.+?) (?:en (?:el refri|la casa|la cocina) )?'
                               r'(?:que|y que|con que|como que)? ?(?:puedo|podria|hago|cocino|preparo|me preparo|me hago)\b'
                               r'|que (?:puedo|podria) (?:cocinar|preparar|hacer de comer) con (.+)$'
                               r'|que (?:cocino|preparo) con (.+)$'),
    'que_comer': re.compile(r'^(?:que (?:puedo|deberia|me toca) comer(?: hoy| ahora)?(?: de (?:almuerzo|cena|once|desayuno))?|'
                            r'que como hoy|que toca (?:de )?(?:almuerzo|cena|once|desayuno|comer)(?: hoy)?|'
                            r'que (?:almuerzo|ceno) hoy|cuanto (?:puedo|deberia) comer (?:hoy|ahora|de almuerzo))$'),
    'plan': re.compile(r'(?:hazme|haz|arma|armame|dame|crea|creame|genera|generame) (?:mi |el |un |la )?'
                       r'(?:plan|menu|minuta)(?: semanal)? (?:de (?:la )?dieta|de (?:las )?comidas|de alimentacion|'
                       r'(?:de|para) (?:la|esta) semana (?:de|para) (?:la )?(?:dieta|comidas))|(?:plan|menu|minuta) (?:semanal )?de (?:mi |la )?'
                       r'(?:dieta|comidas)|(?:hazme|arma|armame) (?:la |mi )?minuta'),
    'compras': re.compile(r'lista de (?:las )?compras (?:de|para) (?:la |mi )?(?:dieta|minuta|semana)|'
                          r'(?:que|lo que) tengo que comprar para (?:la |mi )?(?:dieta|minuta)'),
    'resumen': re.compile(r'resumen (?:semanal )?de (?:mi |la )?dieta|como (?:voy|vamos|va) (?:con )?(?:mi |la )?dieta'),
    'perfil': re.compile(r'(?:armemos|arma|armame|configura|configuremos|empecemos|empezar|comencemos) (?:con )?(?:mi |la )?dieta|'
                         r'(?:cambia|actualiza|corrige|cambiemos) (?:mis datos|mi perfil) de (?:la )?dieta|'
                         r'mis datos de (?:la )?dieta'),
    'actividad': re.compile(r'(?:cambia|pon) mi actividad (?:fisica )?(?:a|en) (sedentari[oa]|ligera|moderada|alta)'),
    'borrar': re.compile(r'(?:borra|quita|elimina|saca) (?:lo ultimo que (?:comi|anote|anotaste)|la ultima comida)|'
                         r'^no comi eso$'),
    'libre': re.compile(r'hoy (?:es )?(?:mi )?dia libre(?: de (?:la )?dieta)?$|hoy (?:me salto la dieta|no hago dieta|sin dieta)|'
                        r'^dia libre de (?:la )?dieta'),
    'retos_off': re.compile(r'no me retes (?:con|por) (?:la )?(?:dieta|comida)|deja de retarme (?:con|por) (?:la )?(?:dieta|comida)'),
    'retos_on': re.compile(r'retame (?:con|por) (?:la )?(?:dieta|comida)|vuelve a retarme (?:con|por) (?:la )?dieta'),
    'mira': re.compile(r'(?:mira|revisa|fijate en|mirame) (?:mi|el|este) plato|que estoy comiendo|'
                       r'ves (?:lo que|que) estoy comiendo'),
}
_NO_COMI = re.compile(r'\b(?:ayer|manana|antier|anoche|nunca|jamas|si comi|cuando)\b|\?')


def entender(texto, base_=None):
    """-> (tipo, dato) | None. NO mira si la dieta está activa (eso lo hace entender_activa / voz)."""
    crudo = str(texto or '')
    n = _norm(crudo)
    n = re.sub(r'^(?:oye |hey )?(?:claude|claudia)\s+', '', n)
    n = re.sub(r'\s+(?:claude|por favor|porfa)$', '', n)
    if not n:
        return None
    for tipo in ('retos_off', 'retos_on', 'libre', 'borrar', 'perfil', 'actividad', 'resumen', 'compras', 'plan',
                 'meta_kcal', 'meta_kg', 'bajada', 'cuanto', 'meta', 'que_comer', 'mira'):
        m = R[tipo].search(n)
        if m:
            return (tipo, m.group(1) if m.groups() else None)
    m = R['peso'].match(n)
    if m:
        v = numero_de(m.group(1))
        if v and 35 <= v <= 300 and 'pesos' not in n:
            return ('peso', round(v, 1))
    b = base_ or base()
    m = R['ingredientes'].search(n)
    if m:
        txt = next(g for g in m.groups() if g)
        if len(b.buscar(txt)) >= 1:
            return ('ingredientes', txt)
    m = R['anota'].match(n)
    if m and b.buscar(m.group(1)):
        return ('comi', m.group(1))
    m = R['comi'].match(n)
    if m and not _NO_COMI.search(n) and '?' not in crudo and '¿' not in crudo:
        resto = m.group(1)
        if b.buscar(resto) and len(n.split()) <= 30:
            return ('comi', resto)
    return None


def entender_activa(texto, cfg):
    """Para funciones_dia.reconoce: solo con la dieta activa."""
    return entender(texto) if activa(cfg) else None


# ================================================================== datos (memoria\dieta\)
def _leer(ruta, defecto):
    try:
        with open(ruta, encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, type(defecto)) else defecto
    except Exception:
        return defecto


def _escribir(ruta, d):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    if archivo_seguro is not None:
        archivo_seguro.escribir_json(ruta, d, indent=1)
    else:                                              # pragma: no cover
        with open(ruta + '.tmp', 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(ruta + '.tmp', ruta)


class Datos:
    def __init__(self, carpeta=CARPETA):
        self.carpeta = carpeta

    def _r(self, nombre):
        return os.path.join(self.carpeta, nombre)

    # perfil
    def perfil(self):
        return _leer(self._r('perfil.json'), {})

    def guardar_perfil(self, p):
        _escribir(self._r('perfil.json'), p)

    # estado (avisos ya dados, retos, día libre)
    def estado(self):
        return _leer(self._r('estado.json'), {})

    def guardar_estado(self, e):
        _escribir(self._r('estado.json'), e)

    # diario
    def diario(self):
        return _leer(self._r('diario.json'), {})

    def dia(self, fecha):
        return self.diario().get(fecha) or {'comidas': []}

    def anotar(self, fecha, comida):
        d = self.diario()
        d.setdefault(fecha, {'comidas': []}).setdefault('comidas', []).append(comida)
        for k in sorted(d)[:-DIAS_GUARDAR]:
            d.pop(k, None)
        _escribir(self._r('diario.json'), d)
        return d[fecha]

    def borrar_ultima(self, fecha):
        d = self.diario()
        cs = (d.get(fecha) or {}).get('comidas') or []
        if not cs:
            return None
        x = cs.pop()
        _escribir(self._r('diario.json'), d)
        return x

    # pesos
    def pesos(self):
        return _leer(self._r('pesos.json'), [])

    def anotar_peso(self, fecha, kg):
        ps = [p for p in self.pesos() if p.get('fecha') != fecha]
        ps.append({'fecha': fecha, 'kg': kg})
        ps.sort(key=lambda p: p['fecha'])
        _escribir(self._r('pesos.json'), ps[-200:])
        return ps

    # plan
    def plan(self):
        return _leer(self._r('plan_semana.json'), {})

    def guardar_plan(self, p):
        _escribir(self._r('plan_semana.json'), p)


def total_dia(dia):
    return sum(int(x.get('kcal', 0)) for x in (dia or {}).get('comidas', []))


def meta_de(perfil, cfg=None):
    """kcal/día o None. La meta puesta por un profesional (meta_kcal_manual) manda; con condición de salud y sin
 meta manual: None (no se dan cifras)."""
    p = perfil or {}
    try:
        if p.get('meta_kcal_manual'):
            return int(p['meta_kcal_manual'])
    except Exception:
        pass
    if p.get('condicion'):
        return None
    r = calc.calcular(p, cfg)
    return r['meta'] if r else None


# ================================================================== recetas y plan (puras)
def _escalar(receta, base_, factor, evitar=()):
    its = []
    for nombre, g in receta['i']:
        a = base_.get(nombre)
        if not a:
            continue
        gg = max(5, int(round(g * factor / 5.0) * 5))
        its.append(item(a, gg, nombre))
    return {'n': receta['n'], 't': receta.get('t', ''), 'items': its, 'kcal': sum(x['k'] for x in its)}


def _kcal_receta(receta, base_):
    return _escalar(receta, base_, 1.0)['kcal']


def _evitada(receta, evitar):
    return any(nombre in evitar for nombre, _ in receta['i'])


def texto_items(its, max_n=4):
    partes = ['%d g de %s' % (x['g'], x['n']) for x in its[:max_n]]
    return ', '.join(partes)


def sugerir(base_, ingredientes, objetivo=None, evitar=(), max_n=3):
    """Recetas que calzan con lo que tiene (mayoría de sus ingredientes), escaladas a `objetivo` kcal (o sin escalar).
 Si ninguna calza, arma un plato con lo que tiene (proteína + carbohidrato + verdura)."""
    tiene = set(ingredientes)
    menores = {'aceite', 'cebolla', 'mantequilla', 'azucar', 'te', 'cafe', 'cafe con leche', 'agua'}
    cand = []
    for r in base_.recetas:
        if r.get('t') == 'colacion' or _evitada(r, evitar):
            continue
        princ = [n for n, _ in r['i'] if n not in menores]
        if not princ:
            continue
        sc = sum(1 for n in princ if n in tiene) / float(len(princ))
        if sc >= 0.6:
            cand.append((sc, r))
    cand.sort(key=lambda x: (-x[0], x[1]['n']))
    out = []
    for sc, r in cand[:max_n]:
        f = 1.0
        if objetivo:
            k = _kcal_receta(r, base_) or 1
            f = max(0.6, min(1.4, objetivo / float(k)))
        out.append(_escalar(r, base_, f))
    if out:
        return out
    prot = [n for n in ingredientes if base_.get(n) and base_.get(n)['p'] >= 12 and n not in evitar]
    carb = [n for n in ingredientes if base_.get(n) and base_.get(n)['c'] >= 15 and base_.get(n)['p'] < 12 and n not in evitar]
    verd = [n for n in ingredientes if base_.get(n) and base_.get(n)['k'] <= 60 and n not in evitar and n not in menores]
    partes = []
    if prot:
        partes.append([prot[0], 150])
    if carb:
        partes.append([carb[0], 150])
    if verd:
        partes.append([verd[0], 150])
    if not partes:
        return []
    r = {'n': 'Plato con lo que tienes', 't': 'almuerzo', 'i': partes}
    f = 1.0
    if objetivo:
        f = max(0.6, min(1.4, objetivo / float(_kcal_receta(r, base_) or 1)))
    return [_escalar(r, base_, f)]


REPARTO = (('desayuno', 0.25), ('almuerzo', 0.40), ('colacion', 0.10), ('noche', 0.25))


def plan_semana(base_, meta, evitar=(), semilla=0):
    """7 días (lunes a domingo) con desayuno, almuerzo, colación y once/cena, escalados a la meta. Puro."""
    az = random.Random(semilla)
    grupos = {}
    for r in base_.recetas:
        if _evitada(r, evitar):
            continue
        t = r.get('t')
        grupos.setdefault('noche' if t in ('once', 'cena') else t, []).append(r)
    for g in grupos.values():
        az.shuffle(g)
    dias = []
    for d in range(7):
        comidas = []
        for tipo, parte in REPARTO:
            lista = grupos.get(tipo) or []
            if not lista:
                continue
            r = lista[d % len(lista)]
            k = _kcal_receta(r, base_) or 1
            f = max(0.5, min(1.8, meta * parte / float(k)))
            e = _escalar(r, base_, f)
            e['tipo'] = tipo
            comidas.append(e)
        dias.append({'dia': NOMBRE_DIA[d], 'comidas': comidas, 'kcal': sum(x['kcal'] for x in comidas)})
    return {'meta': meta, 'dias': dias, 'semana_kcal': sum(x['kcal'] for x in dias)}


def lista_compras(plan):
    tot = {}
    for d in plan.get('dias', []):
        for cmd in d['comidas']:
            for x in cmd['items']:
                tot[x['n']] = tot.get(x['n'], 0) + x['g']
    return sorted(tot.items())


NOMBRE_COMIDA = {'desayuno': 'Desayuno', 'almuerzo': 'Almuerzo', 'colacion': 'Colación', 'noche': 'Once o cena'}


def texto_plan(plan):
    lineas = ['Plan de comidas de la semana (~%s calorías por día). %s' % (calc.numero(plan['meta']), AVISO_PRO), '']
    for d in plan['dias']:
        lineas.append('%s (~%s kcal):' % (d['dia'].capitalize(), calc.numero(d['kcal'])))
        for cmd in d['comidas']:
            lineas.append('  - %s: %s (%s).' % (NOMBRE_COMIDA.get(cmd['tipo'], cmd['tipo']), cmd['n'],
                                                texto_items(cmd['items'], 6)))
    lineas += ['', 'Lista de compras de la semana (aprox.):']
    for n, g in lista_compras(plan):
        lineas.append('  - %s: %s g' % (n, calc.numero(g)))
    return '\n'.join(lineas)


# ================================================================== enganche con funciones_dia (fd = FuncionesDia)
def _datos(fd):
    if getattr(fd.J, 'EN_PRUEBA', False):
        return Datos(getattr(fd, 'dieta_carpeta_prueba', None) or
                     os.path.join(getattr(fd.J, 'BASE', BASE), 'tmp', 'prueba_dieta'))
    return Datos()


def _estilo(fd):
    try:
        import iniciativa
        return iniciativa.estilo_de(fd.J.personaje_actual(), fd.J.estilo_actual())
    except Exception:
        return 'normal'


def _hoy(ahora=None):
    return time.strftime('%Y-%m-%d', time.localtime(ahora or time.time()))


def _cfg(fd):
    try:
        return fd.J.CFG
    except Exception:
        return {}


def _detalle(fd, texto, titulo=None, clave=None):
    """Detalle largo: al historial (siempre) y, si se pide, al Buzón de la app (nunca en pruebas)."""
    hist = getattr(fd.J, 'historial_agregar', None)
    try:
        if hist is not None:
            hist('aviso', texto)
    except Exception:
        pass
    if titulo and c(_cfg(fd), 'dieta_buzon') and not getattr(fd.J, 'EN_PRUEBA', False):
        try:
            import buzon_celular
            buzon_celular.dejar(texto[:3800], titulo=titulo, categoria='Dieta', reemplaza=clave)
        except Exception as e:
            fd.log('Dieta: no pude dejarlo en el buzón (%s)' % str(e)[:80], 'a')


def _pedir(fd, sub, *extra):
    fd.j.pc_pendiente = ('dieta', sub, time.time()) + tuple(extra)


def voz(fd, t):
    """Frases de la dieta (solo con `dieta_activa`). True = atendida."""
    if not activa(_cfg(fd)):
        return False
    r = entender(t)
    if not r:
        return False
    tipo, dato = r
    fd.log('Dieta: %s' % tipo, 'g')
    try:
        return _hacer(fd, tipo, dato, t)
    except Exception as e:
        fd.log('Dieta: error (%s)' % str(e)[:120], 'a')
        fd.decir('Tuve un problema con la dieta. Inténtalo de nuevo.', recordar=False)
        return True


def _sin_perfil(fd, D):
    """Frase si falta el perfil (y ofrece armarlo), o '' si se puede calcular."""
    p = D.perfil()
    if meta_de(p, _cfg(fd)):
        return ''
    if p.get('condicion'):
        return ('Como me contaste que tienes una condición de salud, prefiero no darte cifras: pídele tu meta a un '
                'nutricionista o médico y dime "mi meta es tantas calorías".')
    _pedir(fd, 'ofrecer')
    return 'Todavía no tengo tus datos para calcular. ¿Los vemos ahora?'


def _hacer(fd, tipo, dato, t):
    D = _datos(fd)
    cfg = _cfg(fd)
    est = _estilo(fd)
    b = base()
    hoy = _hoy()
    if tipo == 'perfil':
        return _empezar_perfil(fd, D)
    if tipo == 'comi':
        return _anotar(fd, D, dato, 'voz')
    if tipo == 'borrar':
        x = D.borrar_ultima(hoy)
        fd.decir(('Listo, borré %s.' % x.get('txt', 'lo último')) if x else 'Hoy no tengo nada anotado.', recordar=False)
        return True
    if tipo == 'libre':
        e = D.estado()
        e['libre'] = hoy
        D.guardar_estado(e)
        fd.decir('Ya, hoy es día libre: no te reto. Disfruta, y mañana volvemos al plan.', recordar=False)
        return True
    if tipo in ('retos_off', 'retos_on'):
        on = tipo == 'retos_on'
        try:
            if getattr(fd.J, 'EN_PRUEBA', False):
                fd.J.CFG['dieta_retos'] = on
            else:
                fd.J.guardar_config(dieta_retos=on)
        except Exception as e:
            fd.log('Dieta: no pude guardar el ajuste (%s)' % e, 'a')
        fd.decir('Ya, te voy a retar con la dieta.' if on else 'Ya, no te reto más con la dieta. Solo anoto.',
                 recordar=False)
        return True
    if tipo == 'actividad':
        p = D.perfil()
        p['actividad'] = {'sedentario': 'sedentario', 'sedentaria': 'sedentario'}.get(dato, dato)
        D.guardar_perfil(p)
        m = meta_de(p, cfg)
        fd.decir('Listo, actividad %s.%s' % (p['actividad'], (' Tu meta queda en %s calorías al día.' %
                                                               calc.numero(m)) if m else ''), recordar=False)
        return True
    if tipo == 'meta_kg':
        p = D.perfil()
        p['meta_kg'] = float(dato)
        D.guardar_perfil(p)
        fd.decir('Anotado: tu meta es llegar a %s kilos.' % calc.numero(float(dato)), recordar=False)
        return True
    if tipo == 'meta_kcal':
        v = int(float(str(dato).replace('.', '')))
        if not (1000 <= v <= 5000):
            fd.decir('Esa meta no me parece real. Dímela de nuevo, por ejemplo "mi meta es 1.800 calorías".',
                     recordar=False)
            return True
        p = D.perfil()
        p['meta_kcal_manual'] = v
        D.guardar_perfil(p)
        fd.decir('Anotado: tu meta es de %s calorías al día.' % calc.numero(v), recordar=False)
        return True
    if tipo == 'peso':
        return _peso(fd, D, float(dato))
    if tipo == 'mira':
        return _mira(fd)
    falta = _sin_perfil(fd, D) if tipo in ('meta', 'bajada', 'plan', 'que_comer', 'compras') else ''
    if falta:
        fd.decir(falta, recordar=False)
        return True
    p = D.perfil()
    meta = meta_de(p, cfg)
    if tipo == 'cuanto':
        tot = total_dia(D.dia(hoy)) + _kcal_bebidas(fd)
        if meta:
            resto = meta - tot
            fd.decir('Hoy llevas %s de %s calorías; %s.' % (calc.numero(tot), calc.numero(meta),
                     'te quedan %s' % calc.numero(resto) if resto >= 0 else 'te pasaste por %s' % calc.numero(-resto)),
                     recordar=False)
        else:
            fd.decir('Hoy llevas %s calorías.' % calc.numero(tot), recordar=False)
        return True
    if tipo == 'meta':
        r = calc.calcular(p, cfg) if not p.get('meta_kcal_manual') else None
        txt = 'Tu meta es de unas %s calorías al día, unas %s a la semana.' % (calc.numero(meta), calc.numero(meta * 7))
        if r and 'minimo' in r['avisos']:
            txt += ' La dejé en el mínimo seguro; no conviene comer menos.'
        fd.decir(txt + ' ' + AVISO_PRO, recordar=False)
        return True
    if tipo == 'bajada':
        return _bajada(fd, D, p)
    if tipo == 'resumen':
        fd.decir(resumen_semana(D, cfg), recordar=False)
        return True
    if tipo == 'ingredientes':
        ings = [n for n, _, _ in b.buscar(dato)]
        resto = (meta - total_dia(D.dia(hoy))) if meta else None
        obj = None if resto is None else max(300, min(resto, int(meta * 0.45)))
        ops = sugerir(b, ings, obj, set(p.get('evitar') or []))
        if not ops:
            fd.decir('Con eso no se me ocurre un plato. Cuéntame qué más tienes.', recordar=False)
            return True
        o = ops[0]
        txt = 'Te sugiero %s: %s; unas %s calorías.' % (o['n'], texto_items(o['items']), calc.numero(o['kcal']))
        if len(ops) > 1:
            txt += ' También podrías: %s.' % ' o '.join(x['n'] for x in ops[1:])
        _detalle(fd, '\n'.join('%s (~%s kcal): %s.' % (x['n'], calc.numero(x['kcal']), texto_items(x['items'], 8))
                               for x in ops))
        fd.decir(txt, recordar=False)
        return True
    if tipo in ('plan', 'compras'):
        plan = D.plan()
        if tipo == 'plan' or not plan.get('dias') or plan.get('meta') != meta:
            sem = int(time.strftime('%G%V'))
            plan = plan_semana(b, meta, set(p.get('evitar') or []), semilla=sem)
            plan['creado'] = hoy
            D.guardar_plan(plan)
        txt = texto_plan(plan)
        _detalle(fd, txt, 'Plan de comidas de la semana', 'dieta_plan')
        if tipo == 'plan':
            hoy_d = plan['dias'][dt.date.today().weekday()]
            alm = [x for x in hoy_d['comidas'] if x['tipo'] == 'almuerzo']
            fd.decir('Listo, te armé la semana: unos %s calorías por día. Hoy de almuerzo: %s. El detalle y la lista '
                     'de compras te los dejé en el historial%s.' % (calc.numero(meta), alm[0]['n'] if alm else '...',
                     ' y en la app' if c(cfg, 'dieta_buzon') else ''), recordar=False)
        else:
            fd.decir('Te dejé la lista de compras de la semana en el historial%s.' %
                     (' y en la app' if c(cfg, 'dieta_buzon') else ''), recordar=False)
        return True
    if tipo == 'que_comer':
        plan = D.plan()
        if not plan.get('dias'):
            fd.decir('Puedes comer unas %s calorías hoy; llevas %s. Si quieres, di "hazme el plan de la semana".' %
                     (calc.numero(meta), calc.numero(total_dia(D.dia(hoy)))), recordar=False)
            return True
        h = dt.datetime.now().hour
        tipo_c = 'desayuno' if h < 11 else 'almuerzo' if h < 16 else 'noche'
        if re.search(r'almuerzo', _norm(t)):
            tipo_c = 'almuerzo'
        elif re.search(r'cena|once', _norm(t)):
            tipo_c = 'noche'
        elif re.search(r'desayuno', _norm(t)):
            tipo_c = 'desayuno'
        d = plan['dias'][dt.date.today().weekday()]
        x = [y for y in d['comidas'] if y['tipo'] == tipo_c]
        if x:
            fd.decir('Según tu plan: %s. %s; unas %s calorías.' % (x[0]['n'], texto_items(x[0]['items']),
                                                                   calc.numero(x[0]['kcal'])), recordar=False)
        else:
            fd.decir('Hoy te tocan unas %s calorías en total.' % calc.numero(meta), recordar=False)
        return True
    return False


RUTA_BEBIDAS = os.path.join(BASE, 'memoria', 'bebidas_dia.json')


def kcal_bebidas_de(ruta, ahora=None):
    """Calorías de las bebidas que anotó la cámara viva hoy en `ruta` (0 si no hay o falla). Sin fd (04-12, app)."""
    try:
        import camara_vida
        lista = camara_vida.de_hoy(ruta, ahora)
    except Exception:
        return 0
    eq = {'cafe': 'cafe', 'energetica': 'energetica', 'bebida': 'bebida', 'leche': 'leche entera', 'te': 'te'}
    b, tot = base(), 0
    for x in lista:
        a = b.get(eq.get(x.get('tipo'), ''))
        if a:
            tot += item(a, a['por'][0])['k']
    return tot


def _ruta_bebidas(fd):
    if getattr(fd.J, 'EN_PRUEBA', False):
        return getattr(fd, 'dieta_bebidas_ruta', None) or \
            os.path.join(BASE, 'tmp', 'prueba_camara', 'bebidas_dia.json')
    return RUTA_BEBIDAS


def _kcal_bebidas(fd, ahora=None):
    """Calorías de las bebidas que anotó la cámara viva hoy (memoria\bebidas_dia.json)."""
    try:
        ruta = _ruta_bebidas(fd)
    except Exception:
        return 0
    return kcal_bebidas_de(ruta, ahora)


NO_RECONOCI = 'No reconocí la comida. Dímela de nuevo, por ejemplo "almorcé arroz con pollo".'


def anotar_texto(cfg, D, txt, origen, estilo='normal', bebidas_kcal=0, ahora=None):
    """Anota lo que comió (texto libre) -> (frase, {'que', 'kcal', 'total', 'meta'}) o (NO_RECONOCI, None).
 Sin fd: lo usan la voz (_anotar) y la app del celular (anotar_app). NO mira si la dieta está activa."""
    its = base().items_de(txt)
    if not its:
        return NO_RECONOCI, None
    hoy = _hoy(ahora)
    kcal = sum(x['k'] for x in its)
    que = ', '.join(x['n'] for x in its)
    D.anotar(hoy, {'t': round(ahora or time.time()), 'txt': que, 'items': its, 'kcal': kcal, 'origen': origen,
                   'dicho': str(txt)[:120]})
    tot = total_dia(D.dia(hoy)) + int(bebidas_kcal or 0)
    meta = meta_de(D.perfil(), cfg)
    txt_ = 'Anoté %s: unas %s calorías.' % (que, calc.numero(kcal))
    if meta:
        resto = meta - tot
        if resto >= 0:
            txt_ += ' Llevas %s de %s; te quedan %s.' % (calc.numero(tot), calc.numero(meta), calc.numero(resto))
        else:
            reto = reto_texto(cfg, D, tot, meta, estilo, ahora)
            txt_ += ' ' + (reto or 'Llevas %s de %s.' % (calc.numero(tot), calc.numero(meta)))
    else:
        txt_ += ' Hoy llevas %s.' % calc.numero(tot)
    return txt_, {'que': que, 'kcal': kcal, 'total': tot, 'meta': meta}


def _anotar(fd, D, txt, origen):
    frase_, r = anotar_texto(_cfg(fd), D, txt, origen, _estilo(fd), _kcal_bebidas(fd))
    if r:
        fd.log('Dieta: anoté %s (%d kcal; hoy %d)' % (r['que'], r['kcal'], r['total']), 'g')
    fd.decir(frase_, recordar=False)
    return True


def reto_texto(cfg, D, tot, meta, estilo='normal', ahora=None):
    """Frase de reto (o None si no corresponde: retos apagados, día libre, tope del día). Sin fd."""
    if not c(cfg, 'dieta_retos'):
        return None
    hoy = _hoy(ahora)
    e = D.estado()
    if e.get('libre') == hoy:
        return None
    n = (e.get('retos') or {}).get(hoy, 0)
    if n >= int(c(cfg, 'dieta_retos_max_dia')):
        return None
    e['retos'] = {hoy: n + 1}
    D.guardar_estado(e)
    nivel = 2 if tot > meta * 1.25 else 1
    f = frase('reto', estilo, nivel, total=calc.numero(tot), meta=calc.numero(meta))
    if nivel == 2:
        f += ' Y no te saltes comidas para compensar.'
    return f


def _reto(fd, D, tot, meta, ahora=None):
    """Frase de reto (o None si no corresponde: retos apagados, día libre, tope del día)."""
    return reto_texto(_cfg(fd), D, tot, meta, _estilo(fd), ahora)


def _peso(fd, D, kg):
    hoy = _hoy()
    antes = D.pesos()
    D.anotar_peso(hoy, kg)
    p = D.perfil()
    p['peso_kg'] = kg
    D.guardar_perfil(p)
    txt = 'Anoté %s kilos.' % calc.numero(kg)
    prev = [x for x in antes if x['fecha'] < hoy]
    if prev:
        dif = prev[-1]['kg'] - kg
        dias = max(1, (dt.date.fromisoformat(hoy) - dt.date.fromisoformat(prev[-1]['fecha'])).days)
        if dif > 0.05:
            txt += ' Bajaste %s desde el %s.' % (calc.numero(round(dif, 1)), prev[-1]['fecha'][8:10] + '-' +
                                                prev[-1]['fecha'][5:7])
            if dif / dias * 7 > 1.0 and dias >= 5:
                txt += (' Es más rápido de lo recomendado: no comas menos de tu meta; si sigue así, conviene '
                        'consultarlo con un profesional.')
        elif dif < -0.05:
            txt += ' Subiste %s; normal que el peso varíe. Seguimos.' % calc.numero(round(-dif, 1))
    m = meta_de(p, _cfg(fd))
    if m:
        txt += ' Tu meta diaria queda en %s calorías.' % calc.numero(m)
    fd.decir(txt, recordar=False)
    return True


def _bajada(fd, D, p):
    r = calc.calcular(p, _cfg(fd)) if not p.get('meta_kcal_manual') else None
    ps = D.pesos()
    txt = ''
    if len(ps) >= 2:
        txt = 'Desde el %s has bajado %s kilos. ' % (ps[0]['fecha'][8:10] + '-' + ps[0]['fecha'][5:7],
                                                      calc.numero(round(ps[0]['kg'] - ps[-1]['kg'], 1)))
    if r and r['bajada_kg_sem'] > 0:
        txt += 'Si cumples tu meta, bajarías más o menos %s kilos por semana' % calc.numero(r['bajada_kg_sem'])
        if r['semanas']:
            txt += ', y llegarías a %s kilos en unas %d semanas' % (calc.numero(p['meta_kg']), r['semanas'])
        txt += '. Es aproximado: el cuerpo no baja parejo.'
    elif r:
        txt += 'Con tu meta actual el plan es mantener el peso.'
    fd.decir((txt or 'Todavía no tengo cómo calcularlo.') + ' ' + AVISO_PRO, recordar=False)
    return True


def resumen_semana(D, cfg=None, hoy=None):
    hoy = hoy or dt.date.today()
    meta = meta_de(D.perfil(), cfg)
    dias = [(hoy - dt.timedelta(days=i)).isoformat() for i in range(7)]
    di = D.diario()
    con = [total_dia(di.get(x)) for x in dias if (di.get(x) or {}).get('comidas')]
    if not con:
        return 'Esta semana no tengo comidas anotadas. Cuéntame lo que comes y lo voy sumando.'
    prom = int(sum(con) / len(con))
    txt = 'En los últimos 7 días anotaste %d día%s, con un promedio de %s calorías' % (
        len(con), '' if len(con) == 1 else 's', calc.numero(prom))
    if meta:
        ok = sum(1 for k in con if k <= meta * 1.05)
        txt += '; cumpliste la meta de %s en %d' % (calc.numero(meta), ok)
    txt += '.'
    ps = [p for p in D.pesos() if p['fecha'] >= dias[-1]]
    if len(ps) >= 2:
        txt += ' Peso: de %s a %s kilos.' % (calc.numero(ps[0]['kg']), calc.numero(ps[-1]['kg']))
    return txt + ' ' + AVISO_PRO


# ================================================================== app del celular (04-12, pestaña "Dieta")
# celular_servidor.py: GET /dieta = datos_app (SOLO LEE: nunca crea el plan ni escribe nada) y POST /dieta/anotar =
# anotar_app (lo único que escribe: una comida en el diario). Con `dieta_activa` false ninguna de las dos lee ni guarda.
APAGADA_APP = "La dieta está apagada: dile a Claude 'activemos la dieta'."
TEXTO_APP_MAX = 200


def _fecha_corta(f):
    try:
        return f[8:10] + '-' + f[5:7]
    except Exception:
        return str(f or '')


def datos_app(cfg, D=None, ahora=None, ruta_bebidas=None):
    """Todo lo que muestra la pestaña Dieta de la app. Solo lectura. Con la dieta apagada: {'activa': False, ...}."""
    if not activa(cfg):
        return {'activa': False, 'mensaje': APAGADA_APP}
    D = D or Datos()
    t = ahora or time.time()
    hoy = _hoy(t)
    hoy_d = dt.date.fromisoformat(hoy)
    p = D.perfil()
    meta = meta_de(p, cfg)
    di = D.diario()
    comidas = []
    for x in (di.get(hoy) or {}).get('comidas', []):
        try:
            hora = time.strftime('%H:%M', time.localtime(float(x.get('t') or 0))) if x.get('t') else ''
        except Exception:
            hora = ''
        comidas.append({'hora': hora, 'txt': str(x.get('txt') or ''), 'kcal': int(x.get('kcal') or 0),
                        'origen': str(x.get('origen') or '')})
    k_com = total_dia(di.get(hoy))
    k_beb = kcal_bebidas_de(ruta_bebidas or RUTA_BEBIDAS, t)
    tot = k_com + k_beb
    out = {'activa': True, 'fecha': hoy, 'aviso': AVISO_PRO,
           'hoy': {'kcal': tot, 'comidas_kcal': k_com, 'bebidas_kcal': k_beb, 'meta': meta,
                   'resto': (meta - tot) if meta else None,
                   'pct': int(round(100.0 * tot / meta)) if meta else None,
                   'libre': D.estado().get('libre') == hoy, 'comidas': comidas}}
    # perfil: qué falta (nunca se inventa)
    if meta:
        out['perfil'] = {'listo': True, 'manual': bool(p.get('meta_kcal_manual'))}
    elif p.get('condicion'):
        out['perfil'] = {'listo': False, 'condicion': True,
                         'texto': 'Por tu condición de salud no doy cifras: pídele tu meta a un nutricionista o '
                                  'médico y dile a Claude "mi meta es tantas calorías".'}
    else:
        out['perfil'] = {'listo': False, 'texto': 'Faltan tus datos para calcular la meta: dile a Claude '
                                                  '"armemos mi dieta".'}
    # últimos 7 días (del más viejo a hoy)
    sem = []
    for i in range(6, -1, -1):
        f = (hoy_d - dt.timedelta(days=i)).isoformat()
        sem.append({'fecha': f, 'dia': NOMBRE_DIA[dt.date.fromisoformat(f).weekday()],
                    'kcal': total_dia(di.get(f)) + (k_beb if f == hoy else 0),
                    'anotado': bool((di.get(f) or {}).get('comidas'))})
    out['semana'] = sem
    # plan guardado (no se arma aquí: eso es "Claude, hazme el plan de la semana")
    plan = D.plan()
    if plan.get('dias'):
        dias = []
        for n, d in enumerate(plan['dias'][:7]):
            dias.append({'dia': d.get('dia', NOMBRE_DIA[n % 7]), 'kcal': int(d.get('kcal') or 0),
                         'hoy': n == hoy_d.weekday(),
                         'comidas': [{'tipo': NOMBRE_COMIDA.get(x.get('tipo'), x.get('tipo', '')), 'nombre': x.get('n', ''),
                                      'kcal': int(x.get('kcal') or 0), 'detalle': texto_items(x.get('items') or [], 8)}
                                     for x in d.get('comidas') or []]})
        out['plan'] = {'meta': plan.get('meta'), 'creado': plan.get('creado', ''), 'dias': dias,
                       'viejo': bool(meta and plan.get('meta') != meta),
                       'compras': [{'n': n, 'g': g} for n, g in lista_compras(plan)]}
    else:
        out['plan'] = None
    # peso
    ps = D.pesos()
    r = calc.calcular(p, cfg) if (meta and not p.get('meta_kcal_manual')) else None
    peso = {'actual': (ps[-1]['kg'] if ps else p.get('peso_kg')), 'fecha': (ps[-1]['fecha'] if ps else ''),
            'meta_kg': p.get('meta_kg'), 'historial': [{'fecha': x['fecha'], 'kg': x['kg']} for x in ps[-12:]],
            'bajado': (round(ps[0]['kg'] - ps[-1]['kg'], 1) if len(ps) >= 2 else None),
            'desde': (_fecha_corta(ps[0]['fecha']) if len(ps) >= 2 else ''),
            'bajada_sem': (r['bajada_kg_sem'] if r else None), 'semanas': (r['semanas'] if r else None)}
    out['peso'] = peso
    return out


def anotar_app(cfg, texto, D=None, estilo='normal', ahora=None, ruta_bebidas=None):
    """POST /dieta/anotar: anota una comida escrita en la app -> (código, dict). Con la dieta apagada NO guarda nada."""
    if not activa(cfg):
        return 409, {'error': APAGADA_APP, 'activa': False}
    texto = re.sub(r'[\x00-\x1f\x7f]', ' ', str(texto or ''))
    texto = re.sub(r'\s+', ' ', texto).strip()
    if not texto:
        return 400, {'error': 'Escribe qué comiste, por ejemplo "arroz con pollo".'}
    if len(texto) > TEXTO_APP_MAX:
        return 400, {'error': 'Es muy largo: escríbelo más corto (máximo %d letras).' % TEXTO_APP_MAX}
    D = D or Datos()
    t = ahora or time.time()
    frase_, r = anotar_texto(cfg, D, texto, 'celular', estilo, kcal_bebidas_de(ruta_bebidas or RUTA_BEBIDAS, t), t)
    if not r:
        return 200, {'ok': False, 'dijo': frase_}
    return 200, {'ok': True, 'dijo': frase_, 'anotado': {'que': r['que'], 'kcal': r['kcal']},
                 'datos': datos_app(cfg, D, t, ruta_bebidas)}



def _mira(fd):
    v = getattr(fd, '_dieta_vista', None)
    if v and time.time() - v[0] < 120:
        que = NOMBRE_COCO.get(v[1], '')
        _pedir(fd, 'camara', v[1])
        fd.decir('Veo algo que parece %s. ¿Es eso? Dime qué es y lo anoto.' % que if que else
                 'Veo que hay comida, pero no sé bien qué es. ¿Qué es? Lo anoto.', recordar=False)
        return True
    fd.decir('Con la cámara no alcanzo a reconocer tu plato. Dime qué es y lo anoto.', recordar=False)
    return True


# ================================================================== perfil (preguntas de a una)
PREGUNTAS = [
    ('sexo', '¿Eres hombre o mujer? Lo necesito para la fórmula.'),
    ('edad', '¿Cuántos años tienes?'),
    ('altura_cm', '¿Cuánto mides? Por ejemplo "1,75" o "175 centímetros".'),
    ('peso_kg', '¿Cuánto pesas ahora, en kilos?'),
    ('meta_kg', '¿A cuántos kilos te gustaría llegar?'),
    ('actividad', '¿Cuánto te mueves? Di sedentario, ligera, moderada o alta.'),
    ('condicion', 'Última: ¿tienes alguna enfermedad, embarazo o remedio que cambie lo que puedes comer? Di sí o no.'),
]


def _siguiente(p):
    for k, q in PREGUNTAS:
        if k == 'condicion':
            if 'condicion' not in p:
                return k, q
        elif k in calc.falta(p) or p.get(k) in (None, ''):
            return k, q
    return None, None


def _empezar_perfil(fd, D):
    p = D.perfil()
    if not calc.falta(p) and 'condicion' in p:
        p = {'evitar': p.get('evitar', [])}             # "armemos mi dieta" con todo listo = empezar de nuevo
        D.guardar_perfil(p)
    k, q = _siguiente(p)
    _pedir(fd, 'perfil', k)
    fd.decir(('Vamos. Tus datos quedan solo en este PC. ' if not p.get('edad') else '') + q, recordar=False)
    return True


def valor_perfil(campo, texto):
    n = _norm(texto)
    if campo == 'sexo':
        if re.search(r'\b(?:hombre|varon|masculino|chico)\b', n):
            return 'h'
        if re.search(r'\b(?:mujer|femenino|chica)\b', n):
            return 'm'
        return None
    if campo == 'actividad':
        for k, rx in (('sedentario', r'sedentari|nada|poco|casi nada|oficina'), ('ligera', r'liger|camino|a veces'),
                      ('moderada', r'moderad|regular|gimnasio|gym'), ('alta', r'\balta\b|mucho|harto|todos los dias')):
            if re.search(rx, n):
                return k
        return None
    if campo == 'condicion':
        if si_no is not None:
            r = si_no.respuesta(texto)
            if r:
                return r == 'si'
        if re.match(r'^(?:si|tengo)\b', n):
            return True
        if re.match(r'^(?:no|nada|ninguna|ninguno)\b', n):
            return False
        return None
    v = numero_de(texto)
    if v is None:
        return None
    if campo == 'altura_cm' and v < 3:
        v *= 100.0
    lim = {'edad': (14, 100), 'altura_cm': (120, 230), 'peso_kg': (35, 300), 'meta_kg': (35, 300)}[campo]
    return round(v, 1) if lim[0] <= v <= lim[1] else None


_CANCELA = re.compile(r'^(?:cancela|para|despues|mas rato|ahora no|dejalo|otro dia|no quiero)\b')


def responder(fd, texto):
    """Respuestas a preguntas de la dieta (pc_pendiente ('dieta', sub, t, ...)). False = era otra cosa."""
    pend = getattr(fd.j, 'pc_pendiente', None)
    if not isinstance(pend, tuple) or len(pend) < 3 or pend[0] != 'dieta':
        return False
    fd.j.pc_pendiente = None
    if not activa(_cfg(fd)) or time.time() - pend[2] > VENTANA_RESP_S:
        return False
    D = _datos(fd)
    sub = pend[1]
    n = _norm(texto)
    if sub == 'ofrecer':
        r = si_no.respuesta(texto) if si_no is not None else None
        if r == 'si':
            return _empezar_perfil(fd, D)
        if r == 'no':
            fd.decir('Ya, cuando quieras di "armemos mi dieta".', recordar=False)
            return True
        return False
    if sub == 'perfil':
        campo = pend[3] if len(pend) > 3 else None
        if _CANCELA.match(n):
            fd.decir('Ya, lo dejamos aquí. Guardé lo que alcanzamos; sigue cuando quieras con "armemos mi dieta".',
                     recordar=False)
            return True
        v = valor_perfil(campo, texto)
        if v is None:
            _pedir(fd, 'perfil', campo)
            q = dict(PREGUNTAS).get(campo, '')
            fd.decir('No te entendí. ' + q, recordar=False)
            return True
        p = D.perfil()
        p[campo] = v
        D.guardar_perfil(p)
        k, q = _siguiente(p)
        if k:
            _pedir(fd, 'perfil', k)
            fd.decir(q, recordar=False)
            return True
        p['creado'] = p.get('creado') or _hoy()
        D.guardar_perfil(p)
        if p.get('condicion'):
            fd.decir('Gracias. Como tienes una condición de salud, no te voy a dar cifras: pídele tu meta a un '
                     'nutricionista o médico y dime "mi meta es tantas calorías". Mientras, igual te anoto lo que comes.',
                     recordar=False)
            return True
        r = calc.calcular(p, _cfg(fd))
        txt = ('Listo. Tu cuerpo gasta unas %s calorías al día; para bajar, tu meta es de unas %s al día (%s a la '
               'semana).' % (calc.numero(r['gasto']), calc.numero(r['meta']), calc.numero(r['semana'])))
        if r['bajada_kg_sem'] > 0:
            txt += ' Si la cumples, bajarías más o menos %s kilos por semana.' % calc.numero(r['bajada_kg_sem'])
        if 'mantener' in r['avisos']:
            txt = 'Listo. Tu meta es mantener: unas %s calorías al día.' % calc.numero(r['meta'])
        fd.decir(txt + ' ' + AVISO_PRO, recordar=False)
        return True
    if sub in ('que_comiste', 'camara'):
        if si_no is not None and si_no.respuesta(texto) == 'no' and len(n.split()) <= 4:
            fd.decir('Ya, no anoto nada.', recordar=False)
            return True
        clase = pend[3] if sub == 'camara' and len(pend) > 3 else None
        if clase and si_no is not None and si_no.respuesta(texto) == 'si':
            a = base().get(COCO_A_BASE.get(clase, ''))
            if a:
                return _anotar(fd, D, '1 ' + a['n'], 'camara')
        if base().buscar(texto):
            return _anotar(fd, D, texto, 'camara' if sub == 'camara' else 'voz')
        return False
    return False


# ================================================================== cámara (solo si él la tiene encendida)
COCO_A_BASE = {'pizza': 'pizza', 'sandwich': 'sandwich', 'hot dog': 'completo italiano', 'banana': 'platano',
               'apple': 'manzana', 'orange': 'naranja', 'broccoli': 'brocoli', 'carrot': 'zanahoria',
               'donut': 'torta', 'cake': 'torta'}
NOMBRE_COCO = {'pizza': 'pizza', 'sandwich': 'un sándwich', 'hot dog': 'un completo', 'banana': 'un plátano',
               'apple': 'una manzana', 'orange': 'una naranja', 'broccoli': 'brócoli', 'carrot': 'zanahoria',
               'donut': 'una dona', 'cake': 'torta', 'bowl': ''}
CLASES_COMIDA = tuple(sorted(set(COCO_A_BASE) | {'bowl'}))


def camara_pedida(cfg):
    """camara.py: ¿pedirle a camara_vision.py las clases de comida (--comidas 1)? Solo con todo activo."""
    return activa(cfg) and bool(c(cfg, 'dieta_camara'))


def vio_comida(fd, clases, ahora=None):
    """camara.py -> el detector vio comida. Pregunta "¿qué estás comiendo?" (con frenos y máx. 1 cada N min)."""
    cfg = _cfg(fd)
    if not camara_pedida(cfg) or not clases:
        return False
    ahora = ahora or time.time()
    clase = next((x for x in clases if x in COCO_A_BASE), clases[0])
    fd._dieta_vista = (ahora, clase)
    if ahora - getattr(fd, '_dieta_cam_ultima', 0.0) < float(c(cfg, 'dieta_camara_cada_min')) * 60:
        return False
    motivo = bloqueado(fd, ahora)
    if motivo:
        fd.log('Dieta: vi comida, pero no pregunto (%s)' % motivo, 'g')
        return False
    fd._dieta_cam_ultima = ahora
    que = NOMBRE_COCO.get(clase, '')
    _pedir(fd, 'camara', clase)
    fd.log('Dieta: vi comida (%s): pregunto' % clase, 'g')
    fd.decir_aviso(frase('camara', _estilo(fd), que=(' algo que parece ' + que) if que else ''))
    return True


# ================================================================== iniciativa (tick)
def _hm(s, d=0):
    try:
        h, m = str(s).split(':')
        return int(h) * 60 + int(m)
    except Exception:
        return d


def es_noche(cfg, ahora_dt):
    m = ahora_dt.hour * 60 + ahora_dt.minute
    return m >= _hm(c(cfg, 'dieta_noche_desde'), 23 * 60) or m < 8 * 60


def bloqueado(fd, ahora=None):
    """Motivo para no hablar por iniciativa ('' = se puede). Como almuerzo.py + noche + video."""
    cfg = _cfg(fd)
    if es_noche(cfg, dt.datetime.fromtimestamp(ahora or time.time())):
        return 'noche'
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
        if horas.segundos_inactivo() > 120:
            return 'PC sin uso'
    except Exception:
        pass
    return ''


def que_toca(cfg, perfil, estado, dia, ahora_dt, ult_peso=None):
    """Puro: qué aviso por iniciativa toca ahora -> 'ofrecer' | 'noche' | 'pesaje' | 'semanal' | None."""
    if es_noche(cfg, ahora_dt):
        return None
    hoy = ahora_dt.date().isoformat()
    m = ahora_dt.hour * 60 + ahora_dt.minute
    dado = estado.get('dado') or {}
    if (calc.falta(perfil) or 'condicion' not in perfil) and not perfil.get('meta_kcal_manual'):
        if dado.get('ofrecer') != hoy and 10 * 60 <= m < 21 * 60:
            return 'ofrecer'
        return None
    if dado.get('noche') != hoy and _hm(c(cfg, 'dieta_pregunta_hora'), 21 * 60) <= m and estado.get('libre') != hoy:
        return 'noche'
    if ahora_dt.weekday() == int(c(cfg, 'dieta_pesaje_dia')) and dado.get('pesaje') != hoy and 9 * 60 <= m < 13 * 60:
        if not ult_peso or ult_peso < (ahora_dt.date() - dt.timedelta(days=5)).isoformat():
            return 'pesaje'
    if c(cfg, 'dieta_resumen_semanal') and ahora_dt.weekday() == 6 and 18 * 60 <= m < 22 * 60 and \
            dado.get('semanal') != hoy and dia.get('comidas') is not None:
        return 'semanal'
    return None


def tick(fd, ahora):
    """Cada 30 s (funciones_dia). Con la dieta apagada vuelve enseguida."""
    cfg = _cfg(fd)
    if not activa(cfg):
        return
    if getattr(fd.J, 'EN_PRUEBA', False) and not getattr(fd, 'dieta_en_prueba', False):
        return
    if ahora < getattr(fd, '_prox_dieta', 0.0):
        return
    fd._prox_dieta = ahora + 60
    D = _datos(fd)
    ahora_dt = dt.datetime.fromtimestamp(ahora)
    hoy = ahora_dt.date().isoformat()
    p, e = D.perfil(), D.estado()
    ps = D.pesos()
    que = que_toca(cfg, p, e, D.dia(hoy), ahora_dt, ps[-1]['fecha'] if ps else None)
    if not que:
        return
    motivo = bloqueado(fd, ahora)
    if motivo:
        if motivo != getattr(fd, '_dieta_motivo', None):
            fd._dieta_motivo = motivo
            fd.log('Dieta: todavía no aviso %s (%s)' % (que, motivo), 'g')
        return
    e.setdefault('dado', {})[que] = hoy
    D.guardar_estado(e)
    est = _estilo(fd)
    fd.log('Dieta: aviso %s' % que, 'g')
    if que == 'ofrecer':
        _pedir(fd, 'ofrecer')
        fd.decir_aviso(frase('ofrecer', est))
    elif que == 'noche':
        tot = total_dia(D.dia(hoy)) + _kcal_bebidas(fd, ahora)
        meta = meta_de(p, cfg)
        if not D.dia(hoy).get('comidas'):
            _pedir(fd, 'que_comiste')
            fd.decir_aviso(frase('pregunta', est))
        elif meta and tot > meta * 1.05:
            r = _reto(fd, D, tot, meta, ahora)
            if r:
                fd.decir_aviso(r)
        elif meta and tot >= meta * 0.8:
            fd.decir_aviso(frase('felicita', est, total=calc.numero(tot), meta=calc.numero(meta)))
    elif que == 'pesaje':
        fd.decir_aviso(frase('pesaje', est))
    elif que == 'semanal':
        txt = resumen_semana(D, cfg, ahora_dt.date())
        _detalle(fd, txt, 'Resumen semanal de la dieta', 'dieta_semanal')
        fd.decir_aviso(txt)


def comida_en_respuesta(texto):
    """Puro: '¿Ya almorzaste?' -> "sí, ya almorcé arroz con pollo" -> 'arroz con pollo' ('' si no dijo la comida)."""
    n = _norm(texto)
    n = re.sub(r'^(?:oye |hey )?(?:claude|claudia)\s+', '', n)
    n = re.sub(r'^(?:(?:si|sip|sipo|sii+|claro|obvio|recien)\s+)+', '', n)   # "sí, ya almorcé..." -> "ya almorcé..."
    r = entender(n)
    return r[1] if r and r[0] == 'comi' and r[1] else ''


def tras_almuerzo(fd, texto=None):
    """almuerzo.py: contestó "sí, ya almorcé" -> con la dieta activa, " ¿Qué comiste? Lo anoto." ('' si no).
 04-12: si la respuesta ya trae la comida ("ya almorcé arroz con pollo") la anota directo y no pregunta."""
    cfg = _cfg(fd)
    if not activa(cfg):
        return ''
    comida = comida_en_respuesta(texto) if texto else ''
    if comida:
        frase_, r = anotar_texto(cfg, _datos(fd), comida, 'voz', _estilo(fd), _kcal_bebidas(fd))
        if r:
            fd.log('Dieta: anoté %s (%d kcal; hoy %d) desde "¿Ya almorzaste?"' % (r['que'], r['kcal'], r['total']), 'g')
            return ' ' + frase_
    _pedir(fd, 'que_comiste')
    return ' ¿Qué comiste? Lo anoto en tu dieta.'
