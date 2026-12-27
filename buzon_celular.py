"""Buzón de la app del celular (15-11, "_antes_buzon_20261115"; botón aparte "_antes_buzon_boton_20261115").

Para que algo FUERA de Claudia (p. ej. Claude Code en la terminal) le deje al usuario, EN LA APP DE CLAUDE, un texto con
enlaces (una lista de pendientes, unas tiendas...). Lo de adentro de Claudia ("Claude, mándamelo al celu", mandar_celu.py)
sigue yendo a la conversación; el buzón NO: tiene su propio botón "Buzón" en la app (pedido del usuario 15-11 tarde).

Cómo funciona:
- Quien quiera mandar algo deja un .json en memoria\\buzon_celular\\ (NO en tmp\\: limpieza.py borra los .json de tmp
 al arrancar). La forma fácil: herramientas\\mandar_a_la_app.py "texto" (usa `dejar()`).
 Formato: {"texto": "...", "titulo": "..." (opcional), "enlaces": [{"titulo": "...", "url": "https://..."}]
 (opcional), "creado": epoch}.
- Claudia (hilo liviano, cada ~3 s, config `buzon_celular`) lo revisa, lo GUARDA en memoria\\buzon_celular\\
 historial.json (los últimos 50, el más nuevo primero), mueve el archivo a enviados\\ y publica el evento "buzon"
 {id, titulo, n_enlaces} para que la app 1.11 marque el botón y muestre UNA notificación. La app trae la lista con
 GET /buzon (celular_servidor.py, firmado, solo lectura, 0 tokens) al abrir el botón: no importa si estaba
 desconectada. Ya no va a la conversación ni por Discord. La app vieja (1.10 o antes) ignora "buzon": queda guardado
 para cuando se actualice.

Seguridad: solo archivos .json sueltos de esa carpeta (no subcarpetas, no accesos directos, no historial.json),
máx. 20 KB, solo URL http/https (las de mandar_celu.url_ok: sin token=/key=/sig=...), el contenido es SOLO texto:
nunca se ejecuta nada. Lo que no sirve va a memoria\\buzon_celular\\rechazados\\ con el motivo en claudia.log.
"""
import json
import os
import re
import threading
import time

try:
    import mandar_celu
except Exception:                     # pragma: no cover
    mandar_celu = None

BASE = os.path.dirname(os.path.abspath(__file__))
CARPETA = os.path.join(BASE, 'memoria', 'buzon_celular')
HISTORIAL = 'historial.json'          # dentro de la carpeta del buzón (pendientes() lo salta)
HISTORIAL_MAX = 50                    # lo que guarda el historial y devuelve GET /buzon
TAMANO_MAX = 20 * 1024                # bytes por archivo
CADA_S = 3.0                          # cada cuánto mira la carpeta
ENVIADOS_MAX = 300                    # archivos que se guardan en enviados\ (los más viejos se borran)
TEXTO_MAX = 15000
TITULO_MAX = 90

_LOCK = threading.Lock()              # historial.json: lo escribe el hilo del buzón y lo lee el servidor del celular


class Rechazado(ValueError):
    pass


# ------------------------------------------------------------------ leer y revisar un archivo
def _url_ok(url):
    if mandar_celu is not None:
        return mandar_celu.url_ok(url)
    u = str(url or '')
    return u.startswith(('http://', 'https://')) and len(u) < 2000 and ' ' not in u


def _dominio(url):
    if mandar_celu is not None:
        return mandar_celu.dominio(url)
    return url


def validar(d):
    """dict del archivo -> {'texto', 'titulo', 'enlaces': [{'texto','url'}], 'creado'} o Rechazado(motivo)."""
    if not isinstance(d, dict):
        raise Rechazado('no es un objeto JSON')
    texto = d.get('texto')
    if texto is None:
        texto = ''
    if not isinstance(texto, str):
        raise Rechazado('"texto" no es texto')
    texto = texto.replace('\r', '').replace('\x00', '').strip()[:TEXTO_MAX]
    titulo = d.get('titulo')
    titulo = ' '.join(titulo.replace('\x00', '').split())[:TITULO_MAX] if isinstance(titulo, str) else ''
    enlaces, vistos, malos = [], set(), 0
    lista = d.get('enlaces') or []
    if not isinstance(lista, list):
        raise Rechazado('"enlaces" no es una lista')
    for e in lista[:50]:
        if isinstance(e, str):
            url, tit = e, ''
        elif isinstance(e, dict):
            url, tit = e.get('url'), e.get('titulo') or e.get('texto') or ''
        else:
            malos += 1
            continue
        url = str(url or '').strip()
        if not isinstance(tit, str):
            tit = ''
        if not _url_ok(url):
            malos += 1
            continue
        if url in vistos:
            continue
        vistos.add(url)
        enlaces.append({'texto': (tit.strip() or _dominio(url))[:120], 'url': url})
    if not texto and not enlaces:
        raise Rechazado('no trae texto ni enlaces válidos' + (' (%d enlace(s) no http/https)' % malos if malos else ''))
    creado = d.get('creado')
    try:
        creado = float(creado)
    except (TypeError, ValueError):
        creado = None
    cat = d.get('categoria')
    cat = ' '.join(cat.split())[:30] if isinstance(cat, str) else ''
    rem = d.get('reemplaza')
    rem = str(rem).strip()[:160] if isinstance(rem, str) else ''
    return {'texto': texto, 'titulo': titulo, 'enlaces': enlaces, 'creado': creado, 'enlaces_malos': malos,
            'categoria': cat, 'reemplaza': rem}


# 01-12 (pedido del usuario: "el buzón es muy aparatoso... ordénalos por categorías"): cada mensaje lleva una
# categoría (la que mandó quien lo dejó, o se deduce del título) y la app 1.29 los agrupa en ese orden.
CATEGORIAS = ('Resumenes', 'Semana', 'Proyectos', 'Seguridad', 'PC', 'Otros')
_CAT_RX = (('Resumenes', r'^\W*resumen|^📝'),('Semana', r'plan de la semana|semana'),
           ('Seguridad', r'vulnerab|seguridad'), ('PC', r'disco|ssd|ventilador|\bpc\b'),
           ('Proyectos', r'consultor|proyecto'))


def categoria_de(item):
    c = str((item or {}).get('categoria') or '').strip()
    if c:
        return c
    t = str((item or {}).get('titulo') or '').lower()
    for nombre, rx in _CAT_RX:
        if re.search(rx, t):
            return nombre
    return 'Otros'


def leer(ruta):
    """Lee y valida un archivo del buzón. -> contenido (validar) o Rechazado."""
    if os.path.islink(ruta) or not os.path.isfile(ruta):
        raise Rechazado('no es un archivo normal')
    tam = os.path.getsize(ruta)
    if tam > TAMANO_MAX:
        raise Rechazado('muy grande (%d bytes, máx. %d)' % (tam, TAMANO_MAX))
    with open(ruta, 'rb') as f:
        crudo = f.read(TAMANO_MAX + 1)
    if len(crudo) > TAMANO_MAX:
        raise Rechazado('muy grande')
    try:
        d = json.loads(crudo.decode('utf-8-sig'))
    except (UnicodeDecodeError, ValueError) as e:
        raise Rechazado('JSON inválido (%s)' % type(e).__name__)
    return validar(d)


def titulo_de(contenido):
    """El "titulo" que vino, o la primera línea con letras del texto (sin viñetas ni markdown), o el primer enlace."""
    t = (contenido.get('titulo') or '').strip()
    if not t:
        for linea in (contenido.get('texto') or '').split('\n'):
            limpia = re.sub(r'^[\s#>*\-•·=_]+', '', linea)
            limpia = re.sub(r'[*_`]+', '', limpia)
            limpia = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', limpia)       # [texto](url) -> texto
            limpia = re.sub(r'https?://\S+', '', limpia)
            limpia = ' '.join(limpia.split()).rstrip(':').strip()
            if re.search(r'\w', limpia):
                t = limpia
                break
    if not t and contenido.get('enlaces'):
        e = contenido['enlaces'][0]
        t = 'Enlace: ' + (e.get('texto') or _dominio(e['url']))
        if len(contenido['enlaces']) > 1:
            t = '%d enlaces: %s' % (len(contenido['enlaces']), e.get('texto') or _dominio(e['url']))
    t = t or 'Mensaje para ti'
    return t if len(t) <= TITULO_MAX else t[:TITULO_MAX - 1].rstrip() + '…'


# ------------------------------------------------------------------ historial (lo que muestra el botón Buzón)
def _ruta_historial(carpeta=None):
    return os.path.join(carpeta or CARPETA, HISTORIAL)


def entrada(id_, contenido, t):
    """Lo que se guarda (y ve la app) de un mensaje del buzón."""
    e = {'id': str(id_), 'titulo': titulo_de(contenido), 'texto': contenido['texto'],
         'enlaces': list(contenido['enlaces']), 'creado': contenido.get('creado'), 't': round(float(t), 3)}
    e['categoria'] = categoria_de(dict(e, categoria=contenido.get('categoria')))
    if contenido.get('reemplaza'):
        e['reemplaza'] = contenido['reemplaza']
    return e


def _sembrar(carpeta):
    """Primera vez (sin historial.json): arma el historial con lo que ya está en enviados\\ (p. ej. lo que se mandó
 antes del botón aparte, 15-11 tarde)."""
    env = os.path.join(carpeta, 'enviados')
    try:
        items = sorted((e.stat().st_mtime, e.name, e.path) for e in os.scandir(env)
                       if e.name.lower().endswith('.json') and e.is_file(follow_symlinks=False))
    except OSError:
        return []
    salida = []
    for mtime, nombre, ruta in items[-HISTORIAL_MAX:]:
        try:
            with open(ruta, 'rb') as f:
                crudo = f.read(TAMANO_MAX * 2)
            d = json.loads(crudo.decode('utf-8-sig'))
            c = validar(d)
            t = d.get('recibido') or d.get('t_envio') or mtime
            salida.append(entrada(nombre[:-5], c, float(t)))
        except Exception:
            continue
    salida.sort(key=lambda x: x['t'], reverse=True)
    return salida


def _leer_historial(carpeta):
    ruta = _ruta_historial(carpeta)
    if not os.path.exists(ruta):
        lista = _sembrar(carpeta)
        if lista:
            _escribir_historial(carpeta, lista)
        return lista
    try:
        with open(ruta, encoding='utf-8') as f:
            d = json.load(f)
        lista = d.get('items') if isinstance(d, dict) else d
        return [x for x in lista if isinstance(x, dict) and x.get('id')] if isinstance(lista, list) else []
    except Exception:
        return []


def _escribir_historial(carpeta, lista):
    os.makedirs(carpeta, exist_ok=True)
    ruta = _ruta_historial(carpeta)
    import archivo_seguro               # 26-11: guardado seguro (antes: .historial.json.tmp fijo)
    archivo_seguro.escribir_json(ruta, {'items': lista[:HISTORIAL_MAX]}, ensure_ascii=False, indent=1)


def leer_historial(carpeta=None):
    """Lista del historial, el más nuevo primero (máx. 50). La usa GET /buzon."""
    with _LOCK:
        return _leer_historial(carpeta or CARPETA)


def agregar_historial(carpeta, item):
    """Suma `item` arriba (con id único) y deja los últimos 50. -> item (con su id final)."""
    carpeta = carpeta or CARPETA
    with _LOCK:
        lista = _leer_historial(carpeta)
        if item.get('reemplaza'):            # 01-12: la misma resumen rehecha reemplaza a la anterior (no se acumula)
            lista = [x for x in lista if x.get('reemplaza') != item['reemplaza']]
        ids = {x.get('id') for x in lista}
        base, i = item['id'], 2
        while item['id'] in ids:
            item['id'] = '%s_%d' % (base, i)
            i += 1
        lista.insert(0, item)
        _escribir_historial(carpeta, lista)
    return item


def datos_app(carpeta=None, ahora=None):
    """Lo que devuelve GET /buzon: {'items': [...], 'total', 'hora'}."""
    items = [dict(x, categoria=categoria_de(x)) for x in leer_historial(carpeta)]
    return {'items': items, 'total': len(items), 'categorias': list(CATEGORIAS),
            'hora': time.strftime('%H:%M', time.localtime(ahora if ahora is not None else time.time()))}


# ------------------------------------------------------------------ dejar algo en el buzón (CLI y otros)
def dejar(texto, enlaces=None, carpeta=None, titulo=None, categoria=None, reemplaza=None):
    """Deja un .json en el buzón (escribe a un .tmp y lo renombra: Claudia nunca lee un archivo a medias).
 -> ruta del .json. Rechazado si no trae nada válido o queda muy grande. 01-12: `categoria` (si no, se deduce del
 título) y `reemplaza` (clave: un mensaje nuevo con la misma clave saca al anterior del historial)."""
    carpeta = carpeta or CARPETA
    d = {'texto': str(texto or ''), 'enlaces': list(enlaces or []), 'creado': round(time.time(), 3)}
    if titulo:
        d['titulo'] = str(titulo)
    if categoria:
        d['categoria'] = str(categoria)
    if reemplaza:
        d['reemplaza'] = str(reemplaza)
    validar(d)                                         # mismo control que hará Claudia
    crudo = json.dumps(d, ensure_ascii=False, indent=1).encode('utf-8')
    if len(crudo) > TAMANO_MAX:
        raise Rechazado('muy grande (%d bytes, máx. %d): acórtalo o pártelo en varios' % (len(crudo), TAMANO_MAX))
    os.makedirs(carpeta, exist_ok=True)
    nombre = time.strftime('%Y%m%d_%H%M%S') + '_%04d' % (int(time.time() * 10000) % 10000)
    tmp = os.path.join(carpeta, '.' + nombre + '.tmp')
    final = os.path.join(carpeta, nombre + '.json')
    i = 1
    while os.path.exists(final):
        final = os.path.join(carpeta, '%s_%d.json' % (nombre, i))
        i += 1
    with open(tmp, 'wb') as f:
        f.write(crudo)
    os.replace(tmp, final)
    return final


# ------------------------------------------------------------------ el buzón (lo usa Claudia)
class Buzon:
    """publicar(tipo, **datos) = celular_publicar de Claudia; conectado() = CELULAR.escuchando() (solo para el log);
 cfg() -> dict; log(msg, color)."""

    def __init__(self, publicar, conectado=None, cfg=None, log=None, carpeta=None, ahora=None):
        self.publicar = publicar
        self.conectado = conectado or (lambda: False)
        self.cfg = cfg or (lambda: {})
        self.log = log or (lambda *a, **k: None)
        self.carpeta = carpeta or CARPETA
        self.enviados = os.path.join(self.carpeta, 'enviados')
        self.rechazados = os.path.join(self.carpeta, 'rechazados')
        self.ahora = ahora or time.time
        self._hilo = None
        self._parar = threading.Event()

    def activo(self):
        try:
            return bool(self.cfg().get('buzon_celular', True))
        except Exception:
            return True

    def pendientes(self):
        """Solo los .json sueltos de la carpeta (no subcarpetas, no accesos directos, no el historial), más viejos
 primero."""
        try:
            items = list(os.scandir(self.carpeta))
        except OSError:
            return []
        salida = []
        for e in items:
            if e.name.startswith('.') or not e.name.lower().endswith('.json') or e.name.lower() == HISTORIAL:
                continue
            try:
                if e.is_symlink() or not e.is_file(follow_symlinks=False):
                    continue
                salida.append((e.stat().st_mtime, e.name, e.path))
            except OSError:
                continue
        salida.sort()
        return [(n, p, m) for m, n, p in salida]

    def _mover(self, ruta, destino, extra):
        os.makedirs(destino, exist_ok=True)
        nombre = os.path.basename(ruta)
        final = os.path.join(destino, nombre)
        i = 1
        while os.path.exists(final):
            final = os.path.join(destino, '%s_%d.json' % (nombre[:-5], i))
            i += 1
        try:
            with open(ruta, 'rb') as f:
                crudo = f.read(TAMANO_MAX + 1)
            d = json.loads(crudo.decode('utf-8-sig')) if len(crudo) <= TAMANO_MAX else None
            if isinstance(d, dict):
                d.update(extra)
                with open(final, 'w', encoding='utf-8') as f:
                    json.dump(d, f, ensure_ascii=False, indent=1)
                os.remove(ruta)
                return final
        except Exception:
            pass
        os.replace(ruta, final)                       # no se pudo leer: se mueve tal cual (sin abrirlo más)
        return final

    def _podar(self):
        try:
            lista = sorted((e.stat().st_mtime, e.path) for e in os.scandir(self.enviados)
                           if e.is_file(follow_symlinks=False))
        except OSError:
            return
        for _m, p in lista[:-ENVIADOS_MAX] if len(lista) > ENVIADOS_MAX else []:
            try:
                os.remove(p)
            except OSError:
                pass

    def revisar(self):
        """Una pasada por la carpeta. -> {'guardados': n, 'rechazados': n}."""
        r = {'guardados': 0, 'rechazados': 0}
        if not self.activo():
            return r
        lista = self.pendientes()
        if not lista:
            return r
        for nombre, ruta, _mtime in lista:
            try:
                contenido = leer(ruta)
            except Rechazado as e:
                try:
                    self._mover(ruta, self.rechazados, {'rechazado': str(e), 't_rechazo': round(self.ahora(), 3)})
                except Exception:
                    pass
                self.log('Buzón del celular: rechacé %s (%s)' % (nombre, e), 'a')
                r['rechazados'] += 1
                continue
            except Exception as e:                     # p. ej. lo están escribiendo justo ahora: otra pasada
                self.log('Buzón del celular: no pude leer %s (%s)' % (nombre, type(e).__name__), 'g')
                continue
            if contenido.get('enlaces_malos'):
                self.log('Buzón del celular: %s traía %d enlace(s) no http/https: no van' % (
                    nombre, contenido['enlaces_malos']), 'a')
            ahora = self.ahora()
            item = agregar_historial(self.carpeta, entrada(nombre[:-5], contenido, ahora))
            self._mover(ruta, self.enviados, {'recibido': round(ahora, 3), 'id': item['id'],
                                              'titulo_buzon': item['titulo']})
            # La app 1.11 marca el botón Buzón y avisa UNA vez; la vieja lo ignora (queda en el historial).
            self.publicar('buzon', id=item['id'], titulo=item['titulo'], n_enlaces=len(item['enlaces']),
                          importante=True)
            try:
                hay_app = bool(self.conectado())
            except Exception:
                hay_app = False
            self.log('Buzón del celular: guardé %s en el buzón de la app ("%s", %d letras, %d enlace(s))%s' % (
                nombre, item['titulo'], len(item['texto']), len(item['enlaces']),
                '' if hay_app else '; la app no está conectada: lo verá al abrir el botón Buzón'), 'g')
            r['guardados'] += 1
        if r['guardados']:
            self._podar()
        return r

    # --- hilo
    def _bucle(self):
        while not self._parar.wait(CADA_S):
            try:
                self.revisar()
            except Exception as e:
                self.log('Buzón del celular: error (%s)' % e, 'a')
                self._parar.wait(30)

    def iniciar(self):
        os.makedirs(self.carpeta, exist_ok=True)
        try:
            leer_historial(self.carpeta)               # la 1.ª vez arma historial.json con lo de enviados\
        except Exception as e:
            self.log('Buzón del celular: no pude armar el historial (%s)' % e, 'a')
        if self._hilo is None or not self._hilo.is_alive():
            self._hilo = threading.Thread(target=self._bucle, daemon=True, name='buzon_celular')
            self._hilo.start()
        return self

    def parar(self):
        self._parar.set()
