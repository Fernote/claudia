"""Inventario de las frases LOCALES que Claude puede decir, para tenerlas escritas en japonés (29-10, "Japonés fijo").

Lee el código con ast (NO ejecuta Claudia) y junta las frases en español que pueden llegar a voz.decir: textos fijos,
y textos con datos (f-strings, "%s", .format, sumas "a" + x) convertidos en PLANTILLAS con {0}, {1}... donde va el dato
(una canción, un número, un nombre). Lo que ya está en traducciones_ja_fijas.json no se repite.

Uso (desde la carpeta del proyecto):
 venv\\Scripts\\python.exe herramientas\\generar_frases_ja.py
 -> cuántas frases hay, cuántas ya tienen japonés, y las que FALTAN en tmp\\frases_ja\\faltan.json
 (formato {"frase en español": ""} listo para rellenar con el japonés)
 venv\\Scripts\\python.exe herramientas\\generar_frases_ja.py --agregar tmp\\frases_ja\\faltan.json
 -> suma al archivo traducciones_ja_fijas.json las que traigan japonés (las vacías se ignoran; "-" = no se
 dice en voz, queda en "ignorar"). Para el tono de Claude, valor {"ja": "...", "dr": "..."} en vez de
 solo el texto; "nombre": true = los {n} son canciones, videos o programas (se dicen tal cual, sin
 probar el traductor aunque parezcan español: "Poniendo {0}.").
 ... --todas -> escribe tmp\\frases_ja\\inventario.json (todas, con archivo:línea)
 ... --modulos claudia.py pc.py -> solo esos archivos

Reglas del japonés (para quien agregue frases): tono cercano de Claude (～よ, ～ね, ～ちゃう), sin romaji; los
{0}, {1}... se dejan tal cual (Claudia pone ahí el dato, en el idioma en que venga); "confirmo" se escribe
「コンフィルモ」 y "sí"/"no" que el usuario debe decir 「シ」/「ノ」 (el usuario responde en español).
"""
import ast
import json
import os
import re
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUTA_FIJAS = os.path.join(BASE, 'traducciones_ja_fijas.json')
SALIDA = os.path.join(BASE, 'tmp', 'frases_ja')

# módulos que devuelven o dicen frases de Claude (los demás: pruebas, avatar 2D, ayudantes de línea de comandos...)
NO_MODULOS = {'avatar.py', 'pc_cli.py', 'musica_cli.py', 'calendario_cli.py', 'oido_canto.py', 'vad_silero.py',
              'turno.py', 'voz_local.py', 'semantica.py', 'whisper_juego.py', 'canto_envolvente.py', 'guia_letra.py',
              'letras.py', 'eco.py', 'ruido.py', 'limpieza.py', 'canciones_guardadas.py', 'avatar_control.py',
              'traducir_ja.py', 'efectos_voz.py', 'habla_natural.py', 'voicevox_voz.py', 'interprete.py',
              'brave_seguridad.py', 'prioridad_juego.py', 'discord_estado.py', 'expresion.py', 'voz_usuario.py'}

# llamadas cuyos textos NO se dicen (registro, expresiones regulares, archivos, comparaciones de texto...)
NO_LLAMADAS = {'log', '_log', 'print', 'registrar', 'diario', 'anotar', 'escribir_log', 'compile', 'search', 'match',
               'fullmatch', 'findall', 'finditer', 'sub', 'subn', 'split', 'open', 'startswith', 'endswith', 'replace',
               'get', 'setdefault', 'pop', 'Popen', 'run', 'check_output', 'call', 'join', 'exists', 'isfile',
               'isdir', 'makedirs', 'getenv', 'environ', 'add_argument', 'encode', 'decode', 'strftime', 'strptime',
               'write', 'debug', 'info', 'warning', 'error', 'exception', 'critical', 'Thread', 'FindWindowW',
               'ShellExecuteW', 'MessageBoxW', 'count', 'index', 'find', 'rfind', 'strip', 'rstrip', 'lstrip',
               'update', 'post', 'request', 'urlopen', 'execute', 'loads', 'dumps', 'getattr', 'hasattr', 'setattr',
               'isinstance', 'Exception', 'ValueError', 'RuntimeError', 'TypeError', 'KeyError', 'escape',
               'normalizar', 'quitar_tildes', 'set', 'frozenset', 'translate', 'maketrans', 'guardia_log',
               'log_guardia', 'registro', 'avisar_log', 'append_log', 'jlog', 'traza', 'medir'}
NO_ASIGNAR = re.compile(r'(^_?(RE|PATRON|PROMPT|NO_ES|CLAVE|RUTA|URL|USER_AGENT|PATRONES)\b|_RE$|^_?[A-Z_]*PROMPT|'
                        r'^_?[A-Z_]*(PATRON|REGEX|RE)_?$|^__doc__$)')

SPANISH = set('de la el que no en y lo te tu un una es ya se me mi por para con los las al del está esta hay listo '
              'sí si pude puedo voy quieres tienes ahora aquí ahí eso esto le les su sus yo tú muy más pero como '
              'cuando dónde donde qué cuál cómo nada todo bien mal favor perdón uy oye hola gracias vale ok tengo '
              'estoy era fue hice abrí cerré pongo pon puse dime dile ese esa otra otro'.split())


def _plantilla_partes(partes):
    """Lista de (texto fijo | None = dato) -> plantilla "texto {0} texto" (None si no queda texto fijo)."""
    out, n = [], 0
    for p in partes:
        if p is None:
            if out and out[-1].endswith('}') and re.search(r'\{\d+\}$', out[-1]):
                continue                          # dos datos seguidos = uno
            out.append('{%d}' % n)
            n += 1
        else:
            out.append(p.replace('{', '').replace('}', ''))
    t = ''.join(out)
    return t if re.sub(r'\{\d+\}', '', t).strip() else None


_PCT = re.compile(r'%(?:\([^)]*\))?[-+ #0]*\d*(?:\.\d+)?[sdifr]|%%')
_FMT = re.compile(r'\{[^{}]*\}')


def _partes_pct(s):
    out, i = [], 0
    for m in _PCT.finditer(s):
        out.append(s[i:m.start()])
        out.append('%' if m.group(0) == '%%' else None)
        i = m.end()
    out.append(s[i:])
    return out


def _partes_fmt(s):
    out, i = [], 0
    for m in _FMT.finditer(s.replace('{{', '\0').replace('}}', '\1')):
        out.append(s[i:m.start()])
        out.append(None)
        i = m.end()
    out.append(s[i:])
    return out


def es_texto(nodo):
    return ((isinstance(nodo, ast.Constant) and isinstance(nodo.value, str)) or isinstance(nodo, ast.JoinedStr)
            or (isinstance(nodo, ast.BinOp) and isinstance(nodo.op, ast.Mod) and isinstance(nodo.left, ast.Constant)
                and isinstance(nodo.left.value, str))
            or (isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Attribute) and nodo.func.attr == 'format'
                and isinstance(nodo.func.value, ast.Constant) and isinstance(nodo.func.value.value, str))
            or (isinstance(nodo, ast.BinOp) and isinstance(nodo.op, ast.Add)
                and (es_texto(nodo.left) or es_texto(nodo.right))))


def partes_de(nodo):
    """Partes (texto | None) de una expresión de texto."""
    if isinstance(nodo, ast.Constant) and isinstance(nodo.value, str):
        s = nodo.value                            # texto que se rellena después ("... %s" % x / .format(x))
        if _PCT.search(s.replace('%%', '')):
            return _partes_pct(s)
        if re.search(r'\{[A-Za-z_0-9]*\}', s):
            return _partes_fmt(s)
        return [s]
    if isinstance(nodo, ast.JoinedStr):
        out = []
        for v in nodo.values:
            if isinstance(v, ast.Constant):
                out.append(str(v.value))
            else:
                out.append(None)
        return out
    if isinstance(nodo, ast.BinOp) and isinstance(nodo.op, ast.Mod):
        return _partes_pct(nodo.left.value)
    if isinstance(nodo, ast.Call):
        return _partes_fmt(nodo.func.value.value)
    if isinstance(nodo, ast.BinOp) and isinstance(nodo.op, ast.Add):
        izq = partes_de(nodo.left) if es_texto(nodo.left) else [None]
        der = partes_de(nodo.right) if es_texto(nodo.right) else [None]
        return izq + der
    return [None]


def parece_frase(t):
    t = (t or '').strip()
    fijo = re.sub(r'\{\d+\}', ' ', t).strip()
    if not (2 <= len(t) <= 400) or len(re.findall(r'[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]', fijo)) < 4:
        return False
    if re.search(r'[぀-ヿ㐀-鿿]', t):
        return False                              # ya trae su japonés ("japonés｜español")
    if re.search(r'\\|://|\(\?|\[\^|\.py\b|\.json\b|\.exe\b|\.lnk\b|[_=<>|`@#]|^[-/.]|\$', t):
        return False
    if t.isupper() or re.fullmatch(r'[\w.\-]+', fijo):
        if not re.fullmatch(r'[¡¿]?[A-ZÁÉÍÓÚÑ][a-záéíóúñü]+[.!?…]+', t):
            return False                          # una sola palabra: solo si es "Listo." "¡Hecho!"
    if not re.match(r'[¡¿A-ZÁÉÍÓÚÑ0-9{(«"“]', t) and not re.search(r'[.!?…]$', t):
        return False                              # trozo en minúscula sin punto final: palabra clave, no frase
    palabras = set(re.findall(r'[a-záéíóúüñ]+', fijo.lower()))
    if not (palabras & SPANISH or re.search(r'[¿¡áéíóúñ]', fijo)
            or (re.match(r'[¡¿A-ZÁÉÍÓÚÑ{]', t) and re.search(r'[.!?…]$', t))):
        return False
    return True


class Visitante(ast.NodeVisitor):
    def __init__(self, archivo):
        self.archivo = archivo
        self.frases = {}                          # plantilla -> ["archivo:línea", ...]

    def anotar(self, nodo):
        t = _plantilla_partes(partes_de(nodo))
        if t is None:
            return
        t = re.sub(r'\s+', ' ', t).strip()
        if parece_frase(t):
            self.frases.setdefault(t, []).append('%s:%d' % (self.archivo, nodo.lineno))

    def generic_visit(self, nodo):
        if es_texto(nodo) and not isinstance(nodo, ast.Constant):
            self.anotar(nodo)
            for hijo in ast.walk(nodo):            # datos dentro de f-strings: pueden traer otras frases
                if isinstance(hijo, ast.FormattedValue):
                    self.visit(hijo.value)
                elif isinstance(hijo, ast.BinOp) and isinstance(hijo.op, ast.Mod) and hijo is not nodo:
                    pass
            if isinstance(nodo, ast.BinOp) and isinstance(nodo.op, ast.Mod):
                self.visit(nodo.right)
            if isinstance(nodo, ast.Call):
                for a in nodo.args:
                    self.visit(a)
            return
        if isinstance(nodo, ast.Constant) and isinstance(nodo.value, str):
            self.anotar(nodo)
            return
        super().generic_visit(nodo)

    def _sin_docstring(self, nodo):
        cuerpo = list(nodo.body)
        if cuerpo and isinstance(cuerpo[0], ast.Expr) and isinstance(cuerpo[0].value, ast.Constant):
            cuerpo = cuerpo[1:]
        for d in getattr(nodo, 'decorator_list', []):
            self.visit(d)
        args = getattr(nodo, 'args', None)
        if isinstance(args, ast.arguments):       # def apagar(self, frase='Hasta luego.')
            for d in list(args.defaults) + [x for x in args.kw_defaults if x is not None]:
                self.visit(d)
        for s in cuerpo:
            self.visit(s)

    visit_Module = visit_FunctionDef = visit_AsyncFunctionDef = visit_ClassDef = _sin_docstring

    def visit_Expr(self, nodo):
        if isinstance(nodo.value, ast.Constant):
            return                                # textos sueltos (comentarios largos)
        self.visit(nodo.value)

    def visit_Call(self, nodo):
        f = nodo.func
        nombre = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else '')
        if nombre in NO_LLAMADAS:
            if isinstance(f, ast.Attribute):
                self.visit(f.value)               # {'duo': '¡Va! Busco %s...'}.get(x): el diccionario sí
            return
        if nombre == 'format' and es_texto(nodo):
            return self.generic_visit(nodo)
        self.visit(f)
        for a in nodo.args:
            self.visit(a)
        for k in nodo.keywords:
            self.visit(k.value)

    def visit_Compare(self, nodo):
        return                                    # x == 'texto' / x in ('a', 'b'): palabras para comparar

    def visit_Subscript(self, nodo):
        self.visit(nodo.value)                    # d['clave']: la clave no se dice

    def visit_Dict(self, nodo):
        for v in nodo.values:                     # las claves no se dicen (los valores sí)
            if v is not None:
                self.visit(v)

    def visit_Assign(self, nodo):
        for t in nodo.targets:
            if isinstance(t, ast.Name) and NO_ASIGNAR.search(t.id):
                return
        self.visit(nodo.value)

    def visit_Raise(self, nodo):
        return

    def visit_Assert(self, nodo):
        return

    def visit_keyword(self, nodo):
        if nodo.arg in ('flags', 'encoding', 'name', 'prefix', 'suffix', 'dir', 'cwd', 'mode', 'tipo'):
            return
        self.visit(nodo.value)


MODULOS_EXTRA = ['rvc/cantar.py']                 # sus errores ("Esa es instrumental...") los dice Claudia


def modulos(lista=None):
    if lista:
        return lista
    return sorted(f for f in os.listdir(BASE) if f.endswith('.py') and f not in NO_MODULOS) + MODULOS_EXTRA


def inventario(lista=None):
    todas = {}
    for m in modulos(lista):
        ruta = os.path.join(BASE, m)
        try:
            with open(ruta, encoding='utf-8') as f:
                arbol = ast.parse(f.read(), filename=m)
        except Exception as e:
            print('No pude leer %s: %s' % (m, e))
            continue
        v = Visitante(m)
        v.visit(arbol)
        for t, donde in v.frases.items():
            todas.setdefault(t, []).extend(donde)
    return todas


def cargar_fijas():
    try:
        with open(RUTA_FIJAS, encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def guardar_fijas(d):
    d.setdefault('frases', {})
    d['frases'] = dict(sorted(d['frases'].items(), key=lambda kv: kv[0].lower()))
    tmp = RUTA_FIJAS + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, RUTA_FIJAS)


def _marcas(t):
    return sorted(re.findall(r'\{\d+\}', t))


def agregar(ruta):
    with open(ruta, encoding='utf-8') as f:
        nuevas = json.load(f)
    if nuevas and all(re.fullmatch(r'\d+', k) for k in nuevas):
        # lote por número de línea de tmp\frases_ja\lista.json (la lista congelada con --todas)
        with open(os.path.join(SALIDA, 'lista.json'), encoding='utf-8') as f:
            lista = json.load(f)
        nuevas = {lista[int(k)]: v for k, v in nuevas.items()}
    d = cargar_fijas()
    d.setdefault('version', 1)
    frases = d.setdefault('frases', {})
    ok, malas = 0, []
    ignorar = set(d.get('ignorar') or [])
    for es, v in nuevas.items():
        if v == '-':                              # "-" = no se dice en voz (texto para el registro o la app)
            ignorar.add(es.strip())
            continue
        if isinstance(v, str):
            v = {'ja': v}
        if not isinstance(v, dict) or not str(v.get('ja') or '').strip():
            continue
        nombre = bool(v.get('nombre') or (frases.get(es.strip()) or {}).get('nombre'))
        v = {k: str(x).strip() for k, x in v.items() if k in ('ja', 'dr') and str(x or '').strip()}
        if nombre:
            v['nombre'] = True                    # se conserva al corregir el japonés de una frase
        # el japonés no puede inventar ni repetir un {n}; sí puede omitir uno (p. ej. la "s"/"n" del plural)
        if any(len(_marcas(x)) != len(set(_marcas(x))) or not set(_marcas(x)) <= set(_marcas(es))
               for k, x in v.items() if k != 'nombre'):
            malas.append(es)
            continue
        frases[es.strip()] = v
        ok += 1
    d['ignorar'] = sorted(ignorar - set(frases))
    guardar_fijas(d)
    print('Agregadas %d frases (total %d).' % (ok, len(frases)))
    for es in malas:
        print('  NO agregada (marcas {n} distintas): %s' % es)


def main():
    args = sys.argv[1:]
    if '--agregar' in args:
        return agregar(args[args.index('--agregar') + 1])
    lista = None
    if '--modulos' in args:
        lista = [a for a in args[args.index('--modulos') + 1:] if not a.startswith('--')]
    inv = inventario(lista)
    fijas = cargar_fijas()
    frases = fijas.get('frases', {})
    ignorar = set(fijas.get('ignorar') or [])
    faltan = {t: '' for t in inv if t not in frases and t not in ignorar}
    os.makedirs(SALIDA, exist_ok=True)
    if '--todas' in args:
        with open(os.path.join(SALIDA, 'inventario.json'), 'w', encoding='utf-8') as f:
            json.dump(inv, f, ensure_ascii=False, indent=1)
    with open(os.path.join(SALIDA, 'faltan.json'), 'w', encoding='utf-8') as f:
        json.dump(faltan, f, ensure_ascii=False, indent=1)
    por_mod = {}
    for t in faltan:
        m = inv[t][0].split(':')[0]
        por_mod[m] = por_mod.get(m, 0) + 1
    print('Frases encontradas: %d · con japonés (o "-" = no se dicen): %d · faltan: %d · en el archivo: %d'
          % (len(inv), len(inv) - len(faltan), len(faltan), len(frases)))
    for m, n in sorted(por_mod.items(), key=lambda x: -x[1]):
        print('  %-24s %d' % (m, n))
    print('Lista de las que faltan: %s' % os.path.join(SALIDA, 'faltan.json'))


if __name__ == '__main__':
    main()
