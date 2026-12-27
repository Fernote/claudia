"""Intérprete de intención: entiende lo que dices en forma natural ("oye, ¿me pones algo tranquilo para trabajar?")
y lo traduce a una orden corta que Claudia ya sabe hacer ("pon música tranquila para trabajar").

Usa Haiku por `claude -p` con un prompt mínimo y SIN herramientas. Para que responda en ~1 s, siempre deja un
proceso de Claude ya encendido esperando (arrancar `claude` cuesta ~1,7 s): al usarlo, enciende el siguiente.
Devuelve {"tipo": "comando"|"preguntar"|"claude", "frase", "confianza", "pregunta"} o None si falla."""
import json
import os
import queue
import re
import subprocess
import threading
import time

try:
    import motor_ia          # 08-12: si Claude no responde, intérprete de respaldo (Groq) o nada (sigue sin intérprete)
except Exception:
    motor_ia = None

PROMPT = """Eres el intérprete de Claude, asistente de voz en un PC con Windows, en Chile. Recibes lo que dijo el usuario (reconocimiento de voz: puede traer errores) y el contexto reciente. Responde SOLO una línea JSON:
{"tipo":"comando|preguntar|claude","frase":"...","confianza":0.0,"pregunta":""}
- "comando": "frase" = una plantilla de abajo, rellenando lo que va entre <>.
- "preguntar": parece orden pero hay duda real (dos órdenes posibles o falta algo). "frase" = la más probable; "pregunta" = muy corta y natural, como amiga chilena ("¿Te pongo música tranquila?").
- "claude": conversación, opiniones, conocimiento, internet, redactar o lo que las plantillas no cubren bien (p. ej. "después de almuerzo" en el calendario). "frase" = el mismo pedido como lo diría el usuario, claro y corto (nunca "El usuario dijo..." ni instrucciones para Claude).
- Usa el contexto para "esa", "otra", "la de antes", "más fuerte", "la siguiente". Video, YouTube, en grande o pantalla completa = YouTube; canción, música, tema o playlist sin decir YouTube = música. YouTube Music NO es YouTube ni Brave.
- confianza: 0.9 si calza con una plantilla aunque venga con rodeos; 0.6 solo si hay dos órdenes posibles de verdad; menos si casi adivinas. "frase" y "pregunta": máximo 15 palabras. Nada fuera del JSON.
- El usuario es chileno y habla rápido: si una palabra no existe, adivina la plantilla por cómo SUENA ("Espiritorium" = escritorio, "Prío" = frío, "a NIT/a NEED" tras "de la pega" = EMPRESA). Chilenismos: po, cachai, altiro (= ahora), la pega (= el trabajo), weón/weá (muletilla), ni cagando (= no), me vay (= me voy).
Ejemplos: "está demasiado alto" -> baja el volumen | "vuelve a ponerla" -> reanuda la música | "la que sonaba recién" -> canción anterior | "¿qué reunión viene?" -> cuál es mi próxima reunión | "¿a qué hora parto el lunes?" -> a qué hora es mi primera reunión el lunes | "¿hará calor el sábado?" -> cómo estará el clima el sábado | "deja YouTube en la primera pantalla" -> pasa youtube a la pantalla 1 | "abre YouTube Music en la primera pantalla" -> abre youtube music en la pantalla 1 | "reproduce el YouTube" -> reanuda el video | "cambia tu modelo a 3D" -> muéstrate | "¿cuáles son mis siguientes proyectos?" -> cuáles son mis próximas encargos | "¿qué tengo que hacer para diciembre en la pega?" -> qué encargos tengo en diciembre | "¿qué me conviene ir avanzando en la pega?" -> qué puedo adelantar de trabajo | "¿qué tengo que entregar de acá al viernes?" -> qué encargos tengo hasta el viernes | "Ana me pregunta si me falta algo" -> qué le pido a Ana.
Plantillas:
música: pon <canción, artista o estilo> | <pausa|reanuda> la música | siguiente canción | canción anterior | <sube|baja> el volumen | pon el volumen al <0-100> | qué canción suena | canta <canción> (Claude sola) | que Claude cante <canción> (SOLO Claude: "que solo cante Claude", "canta X solo Claude") | canta <canción> con Claude (las dos: "con Claude", "canten"). Claude Claude ("Kazaneteto", "Caneteto", "casane") no va en el nombre de la canción
YouTube: abre youtube | pon <búsqueda> en youtube | busca <búsqueda> en youtube | abre el canal de <nombre> | pon el último video de <canal> | pon el video <número> | otro video | <pausa|reanuda> el video | <adelanta|retrocede> el video <n> segundos | pon el video en pantalla completa | sal de pantalla completa | siguiente video | video anterior | qué video es este | cierra youtube
barra de tareas de Windows: oculta la barra de tareas | deja fija la barra de tareas
calendario: qué reuniones tengo <hoy|mañana|el lunes...> | cuál es mi próxima reunión | a qué hora es mi primera reunión <hoy|mañana>
encargos de proyectos del trabajo (lo sé sin internet; proyectos, encargos, avances, TDR, plazos): cuáles son mis próximas encargos | qué encargos tengo <hoy|esta semana|este mes|en diciembre...> | qué encargos tiene <proyecto> [<plazo>] | qué encargos tengo hasta <el viernes|el 30|fin de mes...> | cuándo entrego <entregable o proyecto> | qué tengo atrasado | cómo van mis proyectos | qué puedo adelantar [de <proyecto>] | qué le pido a <persona> | qué falta para <entregable de proyecto>
clima: va a llover <hoy|mañana> | cómo estará el clima <hoy|mañana>
aire acondicionado de la pieza ("modo aire"/"cool" = frío; "automático" = que Claude lo maneje; NO tiene modo calor, nunca lo ofrezcas): prende el aire | apaga el aire | pon el aire a <16-31> | pon el aire en <frío|ventilador> | <sube|baja> la temperatura del aire | pon el aire en automático
PC: abre <programa o juego> | abre Claude Code [de la pega] [de <proyecto>] | abre la carpeta <descargas|documentos|...> | abre la página <sitio> | saca una captura de pantalla | bloquea el pc | abre brave (trae el que ya está abierto) | abre una pestaña nueva | abre una ventana nueva de brave (solo si dice "ventana nueva")
Brave (navegador; también sirve para YouTube): qué pestañas tengo | cambia a la pestaña <nombre o número> | pestaña <siguiente|anterior> | cierra esta pestaña | cierra la pestaña de <x> | abre de nuevo la pestaña que cerré | <cierra|minimiza|maximiza> brave | atrás | ve hacia adelante | <recarga|baja|sube> la página | ve al final de la página | abre <sitio> aquí (en vez de la pestaña actual) | ve a <sitio> ("llévame a la pestaña del desafío" -> cambia a la pestaña desafío; "vuelve a la página de antes" -> atrás; "me equivoqué, devuélveme esa pestaña" -> abre de nuevo la pestaña que cerré)
pantallas (1 = principal, 2 = la otra; mover una ventana NO es cambiar el modo de las pantallas): abre youtube en la pantalla <1|2|otra> | pon <búsqueda> en youtube en la pantalla <1|2|otra> | pon el video <número> en la pantalla <1|2|otra> | pasa <youtube|el video|brave|discord|esta ventana|programa> a la pantalla <1|2|otra> | pasa a Claude a la pantalla <1|2|otra> | solo muestra la pantalla <1|2> | extiende las pantallas | modo escritorio (2 pantallas y audífonos) | modo acostado (2.ª pantalla y tele)
notas: anota <texto> | lee mis notas | recuérdame <texto> <a las HH:MM | en N minutos> | qué recordatorios tengo
horas del trabajo (NO es una nota): registra <N> horas extra <hoy|ayer|el 9 de noviembre> [de <proyecto>] | cuántas horas trabajé <hoy|ayer|esta semana>
otros: qué hora es | qué día es hoy | cállate | detente (parar lo que hace ahora: "para", "cancela eso", "alto", "ya basta", "no sigas con eso"; NUNCA es apagarse) | deja de cantar | qué me escribieron en chat | revisa mi mensaje | a cuánto está <la UF|la UTM|la UTA|el dólar|el euro> | cuánto son <n> <UF|UTM|dólares> | minimiza <ventana o programa> | minimiza todo | desinstala <programa> | revisa tu diario | cuántas automejoras tienes (sus propias mejoras o ideas guardadas) | resume lo que está en pantalla
programas (administrador de tareas): cierra <programa> | cierra <programa> y <otro> | cierra el juego | cierra youtube music | cierra esa ventana | cierra <programa> a la fuerza | cierra todo lo que no uso | qué programas tengo abiertos | qué está consumiendo más | cuánta memoria usa <programa> ("Discord me tiene chato, sácalo" -> cierra discord; "mata el juego" -> cierra el juego; "el pc anda lento" -> qué está consumiendo más)
cerrar a Claude/Claudia (NUNCA el PC; "duérmete", "apaga el programa", "cierra Claudia"; "para"/"cancela" = detente): apágate
el COMPUTADOR (solo si nombra el computador, el PC o el equipo): apaga el computador | reinicia el computador | cierra la sesión de windows
personalidad de Claude ("ponte celosa", "ponte tierna y celosa" = yandere; "ponte pesada/orgullosa" = tsundere; "bruja tierna" = brujita; "profesora/mentora" = sensei; "fría y callada" = kuudere; "ponte hiperactiva/súper animada" = genki; "elegante/de sirvienta" = mayordoma): ponte yandere | ponte tsundere | ponte brujita | modo sensei | ponte kuudere | ponte genki | ponte mayordoma | personalidad normal
personaje (Claude u otro personaje: "sé Claude/Malfoid" = Claude; "Claude" sola es solo su nombre, no la cambia; "la gyaru de Saitama" = Claude; "la supervisora de Claude" = Claude; "la vampira de Claude" = Claude; "la de los taladros/la quimera del pan francés" = Claude; "la waifu Claude" = Claude, pero abrir/escribirle a Claude Code NO; "la bartender del bar" = Claude): modo claude | modo claude | modo claude | modo claude | modo claude | modo claude | modo claude | modo claude
idioma en que habla Claude o Claude (no música ni traducciones): habla en japonés | habla en español
ajustes de Claude ("modelo" = su cuerpo 3D; "cerebro" = rápido/inteligente; permisos: NUNCA se cambian, frase "cambia los permisos"): ponte la voz <de Claude|Catalina|joven> | cambia de voz | modo <conversar|consulta|control total> | habla normal | qué personalidades tienes | ponte el modelo <joven|de Claude> | vuelve a ser Claude (su modelo) | cambia de modelo | hazte chibi | vuelve a tu tamaño normal | <ponte|quítate> el disfraz de bruja (solo ropa) | cómo estás configurada | modo <rápido|inteligente|automático> | <activa|desactiva> tu memoria | usa el micrófono <nombre> | suena por <parlantes o audífonos> (solo la voz de Claude) | cambia la salida de audio a <nombre> (todo el PC) ("solo quiero charlar contigo" -> modo conversar; "que puedas hacer cosas en el pc" -> modo control total; "quiero verte como la chica joven" -> ponte el modelo joven; "háblame como siempre" -> habla normal)
Claude 3D (verla en pantalla: "abre el avatar", "muestra a Claude"): muéstrate
Claude 3D (que ella misma baile): baila [otro|charleston|charleston elegante|lindy hop|la danza india|pop|idol]"""



def _personajes_borrador():
    """05-11 ("_antes_claude_borrador"): config.json "personajes_borrador" (p. ej. ["claude"])."""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'config.json'), encoding='utf-8') as f:
            return {str(x).strip().lower() for x in (json.load(f).get('personajes_borrador') or [])}
    except Exception:
        return set()


# 05-11 ("_antes_claude_borrador"): un personaje en borrador sale del prompt (reactivar: sacarlo de la lista en
# config.json y reiniciar Claudia)
if 'claude' in _personajes_borrador():
    PROMPT = PROMPT.replace(' "la gyaru de Saitama" = Claude;', '').replace(' | modo claude', '')
if 'claude' in _personajes_borrador():         # 24-11 (_antes_claude_pj): Claude Claude en borrador
    PROMPT = PROMPT.replace('; "la de los taladros/la quimera del pan francés" = Claude', '').replace(' | modo claude', '')
if 'claude' in _personajes_borrador():       # 25-11 (_antes_claude_pj): Claude (waifu) en borrador
    PROMPT = PROMPT.replace('; "la waifu Claude" = Claude, pero abrir/escribirle a Claude Code NO', '').replace(' | modo claude', '')
if 'claude' in _personajes_borrador():        # 11-12 (_antes_claude_nombres_20261211): Claude en borrador
    PROMPT = PROMPT.replace('; "la bartender del bar" = Claude', '').replace(' | modo claude', '')

# muletillas que no cambian el pedido ("oye, ¿me puedes...?", "porfa")
_INICIO = re.compile(r'^[\s,.¡!¿]*(?:(?:oye|oiga|ey|hey|ya|eh+|em+|mm+|este|bueno|a ver|mira|sabes|porfa|por favor|'
                     r'puedes|podr[ií]as|me puedes|me podr[ií]as|me gustar[ií]a que|quiero que|necesito que)'
                     r'(?=[\s,.!¡¿?]|$)[\s,.!¡¿]*)+', re.I)
_FIN = re.compile(r'(?:[\s,]+(?:porfa|por favor|po|ya|gracias|oye))+[\s.!?]*$', re.I)


def quitar_muletillas(texto):
    """(texto sin muletillas, True si se quitó algo)."""
    t = _FIN.sub('', _INICIO.sub('', texto or '')).strip()
    if not t:
        return (texto or '').strip(), False
    if t[-1:] not in '.?!' and (texto or '').rstrip()[-1:] == '?':
        t += '?'
    return t, t.strip('¿?¡!., ') != (texto or '').strip().strip('¿?¡!., ')


def _json_de(texto):
    m = re.search(r'\{.*\}', texto or '', re.S)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
    except ValueError:
        return None
    tipo = str(d.get('tipo') or '').strip().lower()
    if tipo not in ('comando', 'preguntar', 'claude'):
        return None
    try:
        conf = float(d.get('confianza') or 0)
    except (TypeError, ValueError):
        conf = 0.0
    return {'tipo': tipo, 'frase': str(d.get('frase') or '').strip(), 'confianza': max(0.0, min(1.0, conf)),
            'pregunta': str(d.get('pregunta') or '').strip()}


class Interprete:
    def __init__(self, claude_exe, carpeta, mcp_vacio, modelo='haiku', max_edad=600, apagar_min=0, pensar=True,
                 esfuerzo=''):
        self.claude_exe, self.carpeta, self.mcp_vacio = claude_exe, carpeta, mcp_vacio
        self.modelo, self.max_edad = modelo, max_edad
        # 20-11 (_antes_interprete_20261120): Claude Code manda cada pedido con "pensamiento adaptativo": la mayor
        # parte de las ~400 palabras de salida por frase son ese pensamiento (el JSON son ~30). pensar=False
        # (config "interprete_pensar": false) lo apaga SOLO en el intérprete (MAX_THINKING_TOKENS=0). Por defecto
        # sigue como antes hasta probarlo con frases reales.
        self.pensar = bool(pensar)
        # 20-11 (_antes_conversacion_barata): medido con Claude Code 2.1.329 + Haiku 5.5, MAX_THINKING_TOKENS=0 YA NO
        # apaga el pensamiento (el pedido sigue con thinking "adaptive"); lo que sí lo baja es `--effort low` (config
        # "interprete_esfuerzo": low|medium|high; "" = como antes, effort medium).
        self.esfuerzo = str(esfuerzo or '').strip().lower()
        if self.esfuerzo not in ('low', 'medium', 'high'):
            self.esfuerzo = ''
        self._lock = threading.Lock()
        self._listo = None                     # (proceso, cola de líneas, hora) esperando una frase
        self.ultima_demora = None
        self.ultimo_uso = {}
        # apagar_min > 0: si nadie llama a Claude en ese rato, se apaga el proceso en espera (libera ~150 MB);
        # calentar() (al oír "Claude") lo vuelve a encender. 0 = siempre encendido, como antes.
        self.apagar_min = float(apagar_min or 0)
        self._ultimo_uso = time.time()
        if self.apagar_min > 0:
            threading.Thread(target=self._vigilar_reposo, daemon=True).start()

    def _vigilar_reposo(self):
        while True:
            time.sleep(60)
            if time.time() - self._ultimo_uso > self.apagar_min * 60:
                with self._lock:
                    it, self._listo = self._listo, None
                if it:
                    self._terminar(it)

    def _lanzar(self):
        args = [self.claude_exe, '-p', '--model', self.modelo, '--input-format', 'stream-json',
                '--output-format', 'stream-json', '--verbose', '--system-prompt', PROMPT, '--tools', '',
                '--strict-mcp-config', '--mcp-config', self.mcp_vacio, '--setting-sources', 'project',
                '--no-session-persistence']
        if self.esfuerzo:
            args += ['--effort', self.esfuerzo]
        # no cargar el CLAUDE.md de la carpeta de Claudia (es para programar, no para Claude: ~4.500 tokens más)
        ajustes = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ajustes-claude-p.json')
        if os.path.exists(ajustes):
            args += ['--settings', ajustes]
        entorno = None
        if not self.pensar:
            entorno = dict(os.environ, MAX_THINKING_TOKENS='0')
        p = subprocess.Popen(args, cwd=self.carpeta, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=entorno,
                             stderr=subprocess.DEVNULL, text=True, encoding='utf-8', errors='replace',
                             creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        q = queue.Queue()

        def leer():
            try:
                for linea in p.stdout:
                    q.put(linea)
            except Exception:
                pass
            q.put(None)
        threading.Thread(target=leer, daemon=True).start()
        return p, q, time.time()

    @staticmethod
    def _terminar(item):
        try:
            item[0].kill()
        except Exception:
            pass

    def calentar(self):
        """Deja un proceso encendido esperando (lo renueva si es viejo o se murió). No bloquea mucho."""
        self._ultimo_uso = time.time()
        if motor_ia is not None and motor_ia.activo():
            return                             # 08-12 noche: el intérprete va por OpenCode: sin claude -p esperando
        with self._lock:
            it = self._listo
            if it and it[0].poll() is None and time.time() - it[2] < self.max_edad:
                return
            self._listo = None
        if it:
            self._terminar(it)
        nuevo = self._lanzar()
        with self._lock:
            if self._listo is None:
                self._listo = nuevo
                return
        self._terminar(nuevo)

    def calentar_en_hilo(self):
        threading.Thread(target=self.calentar, daemon=True).start()

    def cerrar(self):
        with self._lock:
            it, self._listo = self._listo, None
        if it:
            self._terminar(it)

    def interpretar(self, frase, contexto='', espera=8.0):
        """Dict con tipo/frase/confianza/pregunta, o None si no respondió a tiempo o no se entendió."""
        if motor_ia is not None and motor_ia.activo():
            return self._respaldo(frase, contexto)      # 08-12 noche ("motor_claude": "opencode"): por OpenCode
        with self._lock:
            it, self._listo = self._listo, None
        if not it or it[0].poll() is not None:
            if it:
                self._terminar(it)
            it = self._lanzar()
        p, q, _ = it
        t0 = time.time()
        pedido = ('Contexto: %s\n' % contexto if contexto else '') + 'Usuario: ' + frase
        resultado = None
        try:
            p.stdin.write(json.dumps({'type': 'user', 'message': {'role': 'user', 'content': pedido}}) + '\n')
            p.stdin.flush()
            fin = t0 + espera
            while time.time() < fin:
                try:
                    linea = q.get(timeout=max(0.05, fin - time.time()))
                except queue.Empty:
                    break
                if linea is None:
                    break
                try:
                    ev = json.loads(linea)
                except ValueError:
                    continue
                if ev.get('type') == 'result':
                    self.ultimo_uso = ev.get('usage') or {}      # tokens de esta frase (lo miden las pruebas)
                    if ev.get('is_error') and motor_ia is not None and motor_ia.activo():
                        falla = str(ev.get('result') or 'error')     # 08-12: sin cupo, cuenta cerrada...
                        if motor_ia.reportar_falla(falla, motor_ia.es_falla(falla) or 'blanda'):
                            resultado = 'respaldo'
                        break
                    resultado = _json_de(ev.get('result') or '')
                    if resultado is not None and motor_ia is not None and motor_ia.activo():
                        motor_ia.reportar_ok()
                    break
        except Exception:
            resultado = None
        finally:
            self.ultima_demora = time.time() - t0
            self._terminar(it)                 # cada frase en un proceso nuevo: sin historial que crezca
            self.calentar_en_hilo()            # el siguiente queda listo mientras Claude responde
        if resultado == 'respaldo':
            return self._respaldo(frase, contexto, t0)
        return resultado

    def _respaldo(self, frase, contexto='', t0=None):
        """08-12 (motor_ia.py): intérprete por OpenCode (mismo PROMPT, respuesta JSON; Groq si hay llave y está en
 el orden de respaldo). Sin respuesta -> None (Claudia sigue como cuando el intérprete no responde)."""
        t0 = t0 or time.time()
        self.ultimo_uso = {}
        pedido = ('Contexto: %s\n' % contexto if contexto else '') + 'Usuario: ' + frase
        try:
            txt = motor_ia.interpretar(PROMPT, pedido)
        except Exception:
            txt = None
        self.ultima_demora = time.time() - t0
        return _json_de(txt) if txt else None
