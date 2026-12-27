/* ============================================================================
   i18n.js  —  English by default, Spanish optional (Claudia phone app).
   The web UI (index.html / app.js) is written in Spanish. This file translates
   the visible text to English at runtime. If the user picks Spanish in
   Settings, nothing is translated and the original Spanish is shown.
   The language choice is stored in localStorage ("idioma_ui"); default: "en".
   Voice commands stay in Spanish on purpose ("la voz sigue igual").
   ============================================================================ */
(function () {
  'use strict';

  // --- Spanish -> English dictionary (visible UI text) --------------------
  var DICT = {
    "(nunca se pisa nada).": "(nothing is ever overwritten).",
    "+ 15 min": "+ 15 min",
    ", toca el botón, pon tu huella y después responde": ", tap the button, place your fingerprint and then answer",
    ". Se baja a la carpeta Descargas del teléfono.": ". It downloads to the phone's Downloads folder.",
    ". Suena fuerte aunque esté en silencio y se apaga sola al minuto.": ". It plays loudly even on silent and stops by itself after a minute.",
    "/remote-control": "/remote-control",
    "1 dedo: mover · deslizar arriba/abajo: rueda · toque: clic · 2 dedos: clic derecho y rueda · doble toque y mantener: arrastrar": "1 finger: move · swipe up/down: scroll · tap: click · 2 fingers: right click and scroll · double-tap and hold: drag",
    "1 h": "1 h",
    "2 h": "2 h",
    "2 s": "2 s",
    "3 s": "3 s",
    "30 min": "30 min",
    "4 h": "4 h",
    "5 s": "5 s",
    ": Claudia te muestra qué quiere hacer y tú lo apruebas. Lo prohibido sigue prohibido (contraseñas, datos de tarjeta, otras acciones delicadas…).": ": Claudia shows you what it wants to do and you approve it. Forbidden things stay forbidden (passwords, card data, other sensitive actions…).",
    "A+": "A+",
    "Abrir Claude (control de la terminal)": "Open Claude (terminal control)",
    "Abrir los ajustes de la app": "Open the app settings",
    "Abrir una consola nueva en el PC": "Open a new console on the PC",
    "Acceso al uso": "Usage access",
    "Achicarla sola al leer": "Shrink automatically while reading",
    "Activa “Mostrar en pantalla de bloqueo” y “Ventanas emergentes en segundo plano”.": "Enable \"Show on lock screen\" and \"Background pop-ups\".",
    "Activar": "Activate",
    "Actualizar": "Refresh",
    "Actualizar todo": "Refresh all",
    "Agregar": "Add",
    "Aire": "Air",
    "Aire de la habitación": "Room air",
    "Ajustes": "Settings",
    "Al salir del banco la vuelve a prender.": "When you leave the bank it turns it back on.",
    "Alarma en pantalla completa": "Full-screen alarm",
    "Alt+Tab": "Alt+Tab",
    "Anotar": "Log",
    "Anotar comida": "Log a meal",
    "Apagar con temporizador": "Turn off with a timer",
    "Apagar la VPN mientras uso la app del banco (fuera de la casa)": "Turn off the VPN while I use the bank app (outside home)",
    "Aquí aparecerá lo que hablen. Mantén apretado el micrófono para hablarle o escríbele abajo.": "What you talk about will appear here. Hold the microphone to talk to her or type below.",
    "Archivos": "Files",
    "Automática": "Automatic",
    "Automático": "Automatic",
    "Aviso “Encontrar mi celular”": "\"Find my phone\" notification",
    "Avisos": "Notifications",
    "A−": "A−",
    "Basta con el nombre. Claudia arma sola qué resultados sirven (para no mezclar accesorios ni otros modelos) y lo revisa cada 2 días.": "Just the name is enough. Claudia works out which results are relevant (so accessories or other models aren't mixed in) and checks it every 2 days.",
    "Batería sin restricciones": "Unrestricted battery",
    "Borrar imágenes guardadas": "Clear saved images",
    "Borrar la conversación": "Clear the conversation",
    "Botones": "Buttons",
    "Botones rápidos": "Quick buttons",
    "Buscando la señal…": "Searching for the signal…",
    "Buscando…": "Searching…",
    "Buzón": "Inbox",
    "Calendario": "Calendar",
    "Calorías, comidas, plan y peso": "Calories, meals, plan and weight",
    "Cambia de personaje, de personalidad o de ropa. El disfraz es del personaje que esté puesto.": "Change character, personality or outfit. The costume belongs to whichever character is active.",
    "Cancelar": "Cancel",
    "Cargando…": "Loading…",
    "Categoría": "Category",
    "Chica": "Small",
    "Claude Code del PC": "Claude Code on the PC",
    "Claude Code desde el celular": "Claude Code from the phone",
    "Claudia": "Claudia",
    "Claudia en la pantalla": "Claudia on screen",
    "Claudia te mostrará una": "Claudia will show you an",
    "Clic der.": "Right click",
    "Clic izq.": "Left click",
    "Con tu huella registrada, lo muy delicado que pidas desde la app (confirmar un pago, mover archivos…) se confirma con tu": "With your fingerprint registered, the very sensitive things you ask for from the app (confirming a payment, moving files…) are confirmed with your",
    "Con un juego abierto, la clave del celular levanta por 10 minutos los límites de las consolas (escribir, teclas y abrir).": "With a game open, the phone key lifts the console limits for 10 minutes (typing, keys and opening).",
    "Con un mensaje largo o al subir en la conversación queda como cabecita en la esquina. Tócala para agrandarla.": "With a long message or when you scroll up the conversation it becomes a little head in the corner. Tap it to enlarge.",
    "Conectando…": "Connecting…",
    "Conectar": "Connect",
    "Conexión": "Connection",
    "Conexión, permisos y tamaño": "Connection, permissions and size",
    "Consolas": "Consoles",
    "Copiar": "Copy",
    "Cosas del PC con un toque. Claudia te responde abajo.": "PC things with one tap. Claudia answers below.",
    "Ctrl+A": "Ctrl+A",
    "Ctrl+C": "Ctrl+C",
    "Ctrl+V": "Ctrl+V",
    "Ctrl+X": "Ctrl+X",
    "Ctrl+Z": "Ctrl+Z",
    "Código": "Code",
    "Cómo está tu PC ahora. Se lee sin gastar nada y se actualiza cada 5 segundos mientras miras.": "How your PC is right now. It reads without spending anything and refreshes every 5 seconds while you watch.",
    "De 23 a 9 Claudia lo maneja sola y en silencio: frío suave si hace calor, ventilador bajo si refresca. Nunca lo apaga.": "From 11 pm to 9 am Claudia runs it alone and silently: gentle cold if it's hot, low fan if it's cool. It never turns it off.",
    "De día": "Daytime",
    "De noche": "At night",
    "Debe estar permitido y como urgente, si no la alarma no sale en grande.": "It must be allowed and set as urgent, otherwise the alarm doesn't show full-screen.",
    "Desbloquear con huella o PIN": "Unlock with fingerprint or PIN",
    "Descargas\\Del celular": "Downloads\\From phone",
    "Descargas\\Para el celular": "Downloads\\For phone",
    "Desconectar": "Disconnect",
    "Desconectar este celular": "Disconnect this phone",
    "Desde el PC di:": "From the PC say:",
    "Dieta": "Diet",
    "Dieta apagada": "Diet off",
    "Direcciones del PC (se prueban en orden: primero la de la casa, después Tailscale).": "PC addresses (tried in order: first the home one, then Tailscale).",
    "Dirección del PC": "PC address",
    "Discos": "Disks",
    "Día": "Day",
    "El aire de la habitación. Claudia no habla con estos botones: la respuesta sale aquí.": "The room air. Claudia doesn't speak with these buttons: the answer shows here.",
    "El anterior": "The previous one",
    "El celular y el PC deben estar en el mismo Wi-Fi (o los dos con Tailscale).": "The phone and the PC must be on the same Wi-Fi (or both on Tailscale).",
    "Elige uno o varios archivos. Llegan al PC a": "Choose one or more files. They arrive on the PC at",
    "En Xiaomi también conviene activar": "On Xiaomi you should also enable",
    "En el PC dile a Claudia:": "On the PC tell Claudia:",
    "En el PC escribe": "On the PC type",
    "En la casa Claudia apaga la VPN (así funcionan el banco y todo lo demás). Fuera de la casa la prende para poder hablar con el PC.": "At home Claudia turns off the VPN (so banking and everything else works). Outside home it turns it on so it can talk to the PC.",
    "Encender a Claudia": "Wake up Claudia",
    "Encontrar mi celular": "Find my phone",
    "Enter": "Enter",
    "Entregas": "Deliveries",
    "Entregas, horas y Slack. Se lee del PC sin gastar nada.": "Deliveries, hours and Slack. Reads from the PC without spending anything.",
    "Esc": "Esc",
    "Escritorio": "Desktop",
    "Escríbelos aquí abajo y toca": "Type them here below and tap",
    "Espacio": "Space",
    "Esperando de otros": "Waiting on others",
    "Estado": "Status",
    "Estos botones se los dicen a Claudia (la respuesta sale en la pestaña Claudia). Los marcados con ✦ usan a Claude.": "These buttons tell them to Claudia (the answer shows in the Claudia tab). The ones marked with ✦ use Claude.",
    "Foto solo de la ventana de esta consola.": "Photo of this console's window only.",
    "Fotos, descargas y documentos entre el celular y el PC. En la casa funciona directo; fuera de casa te pide la huella.": "Photos, downloads and documents between the phone and the PC. At home it works directly; outside home it asks for your fingerprint.",
    "Girar": "Rotate",
    "Grande": "Large",
    "Guardado en el celular": "Saved on the phone",
    "Hogar": "Home",
    "Horas": "Hours",
    "Hoy": "Today",
    "Imágenes bajadas del PC": "Images downloaded from the PC",
    "Inicio automático": "Autostart",
    "Claudia": "Claudia",
    "Juegos": "Games",
    "La dieta está apagada: dile a Claudia 'activemos la dieta'": "The diet is off: tell Claudia 'activemos la dieta'",
    "Las búsquedas con Claude (Haiku) son máximo una cada 10 minutos.": "Searches with Claude (Haiku) are at most one every 10 minutes.",
    "Las consolas de Claude Code abiertas en el PC. Toca una para verla y escribirle.": "The Claude Code consoles open on the PC. Tap one to view it and write to it.",
    "Las luces de la habitación. Claudia lo hace igual que si se lo dijeras.": "The room lights. Claudia does it just as if you told her.",
    "Listas y enlaces que te mandan desde el PC. Toca un enlace para abrirlo en el navegador.": "Lists and links sent to you from the PC. Tap a link to open it in the browser.",
    "Lo prende en frío si hace calor y estás en el PC, y lo apaga si no hay nadie.": "Turns it on in cold mode if it's hot and you're at the PC, and off if nobody's there.",
    "Lo que Claudia vigila": "What Claudia watches",
    "Lo que Claudia vigila. Agrega un producto con su nombre y Claudia lo busca sola en tiendas de Chile. Toca un precio para abrir la tienda.": "What Claudia watches. Add a product by name and Claudia finds it on Chilean stores by itself. Tap a price to open the store.",
    "Lo que pongas en el PC en": "What you put on the PC in",
    "Luces": "Lights",
    "Manejar la VPN automáticamente": "Manage the VPN automatically",
    "Mantener conectada en segundo plano": "Stay connected in the background",
    "Mantén apretado para hablar": "Hold to talk",
    "Mensaje de Claudia": "Message from Claudia",
    "Mes": "Month",
    "Micrófono": "Microphone",
    "Mis productos": "My products",
    "Modo": "Mode",
    "Mostrar en pantalla de bloqueo (Xiaomi)": "Show on lock screen (Xiaomi)",
    "Más": "More",
    "Más suave": "Softer",
    "Música": "Music",
    "Música, volumen, YouTube, PC": "Music, volume, YouTube, PC",
    "Necesario para encontrar el celular aunque la app esté cerrada.": "Needed to find the phone even when the app is closed.",
    "No": "No",
    "Nombre del producto": "Product name",
    "Normal": "Normal",
    "Ofertas": "Deals",
    "Olvida este PC. Para volver a usar a Claudia tendrás que conectarlo de nuevo con un código.": "Forget this PC. To use Claudia again you'll have to connect it again with a code.",
    "Otro": "Other",
    "PC": "PC",
    "Para anotar tu peso dile a Claudia:": "To log your weight tell Claudia:",
    "Para hablarle a Claudia.": "To talk to Claudia.",
    "Para la alarma de “encontrar” y los recordatorios.": "For the \"find\" alarm and reminders.",
    "Para que el botón “Ya lo encontré” salga aunque el celular esté bloqueado.": "So the \"Found it\" button shows even if the phone is locked.",
    "Para que el teléfono no “duerma” a Claudia y te pueda encontrar.": "So the phone doesn't \"sleep\" Claudia and can find her.",
    "Para registrarla: con el celular en el": "To register it: with the phone on the",
    "Para saber cuándo abres la app del banco. Solo mira qué app está abierta.": "To know when you open the bank app. It only looks at which app is open.",
    "Parar": "Stop",
    "Pasar fotos y archivos celular ↔ PC": "Send photos and files phone ↔ PC",
    "Pausa entre señales:": "Pause between signals:",
    "Pedirle a Claudia": "Ask Claudia",
    "Pendientes de Slack": "Slack pending",
    "Permisos": "Permissions",
    "Permitir": "Allow",
    "Personaje": "Character",
    "Personaje, personalidad y disfraz": "Character, personality and outfit",
    "Peso": "Weight",
    "Plan de la semana": "Weekly plan",
    "Precio máximo (opcional: te aviso si baja de esto)": "Max price (optional: I'll warn you if it drops below this)",
    "Pregunta con opciones: ↑ ↓ para moverte y Enter para elegir. En las de varias: Espacio marca, luego ↓ hasta “Submit” y Enter. Tab cambia de pregunta; Esc cancela. Mira el cuadro en 🖥️ Pantalla para ver dónde estás.": "Question with options: ↑ ↓ to move and Enter to choose. For multi-select: Space marks, then ↓ to \"Submit\" and Enter. Tab changes question; Esc cancels. Look at the box in 🖥️ Screen to see where you are.",
    "Prender, colores y escenas": "On, colors and scenes",
    "Prender/apagar": "On/off",
    "Primero hay que encontrar la señal (una sola vez): toca “Buscar la señal” (funciona aunque el PC esté apagado) o dile a Claudia “busquemos la señal del ventilador”.": "First you have to find the signal (once): tap \"Find the signal\" (works even if the PC is off) or tell Claudia \"busquemos la señal del ventilador\".",
    "Probar el sonido (6 segundos, fuerte)": "Test the sound (6 seconds, loud)",
    "Quitar la huella": "Remove the fingerprint",
    "Refrescar sola cada 2 segundos": "Refresh automatically every 2 seconds",
    "Registrar mi huella": "Register my fingerprint",
    "Repetir": "Repeat",
    "Revisar": "Check",
    "Revisiones por fuente (aires, componentes, Steam)": "Checks by source (AC units, components, Steam)",
    "Se cierra solo tras 5 minutos sin usarlo. Con un juego abierto no funciona (el antitrampas lo detecta).": "It closes itself after 5 minutes without use. It doesn't work with a game open (the anti-cheat detects it).",
    "Seguir buscando": "Keep searching",
    "Segundo plano": "Background",
    "Semana": "Week",
    "Semáforo de proyectos": "Project status lights",
    "Sensibilidad": "Sensitivity",
    "Sin temporizador.": "No timer.",
    "Sleep: el modo sleep del aire (solo en frío). Enfriar rápido: frío al mínimo y velocidad alta, y lo apaga solo al rato (15 min).": "Sleep: the air's sleep mode (cold only). Quick cool: coldest and high speed, and it turns off by itself after a while (15 min).",
    "Solo APAGA el aire: nunca lo prende ni lo enfría. Lo lleva el PC, así que sigue aunque cierres la app o se reinicie Claudia, y se quita solo si apagas el aire antes. Ojo: si apagas el PC antes de la hora, el aire NO se apaga solo. Para eso usa el temporizador del control remoto o una programación en Smart Life.": "It only TURNS OFF the air: it never turns it on or cools it. The PC runs it, so it keeps going even if you close the app or Claudia restarts, and it goes away only if you turn the air off first. Note: if you turn off the PC before the time, the air does NOT turn off by itself. For that, use the remote's timer or a schedule in Smart Life.",
    "Solo cabecita": "Head only",
    "Supr": "Del",
    "Sí": "Yes",
    "Tab": "Tab",
    "Tamaño de Claudia arriba de la conversación. Más chica = más espacio para leer.": "Size of Claudia above the conversation. Smaller = more room to read.",
    "Teclado y mouse": "Keyboard and mouse",
    "Teclado y mouse del PC": "PC keyboard and mouse",
    "Temperatura": "Temperature",
    "Temporizador": "Timer",
    "Terminar": "End",
    "Todo lo demás de Claudia. Toca una tarjeta.": "Everything else about Claudia. Tap a card.",
    "Touchpad": "Touchpad",
    "Trabajo": "Work",
    "Tu semana de trabajo": "Your work week",
    "Tus calorías de hoy, lo que comiste, el plan de la semana y tu peso. Se lee del PC sin gastar nada.": "Your calories today, what you ate, the weekly plan and your weight. Reads from the PC without spending anything.",
    "Usa el celular como touchpad y teclado del PC. Tú mueves y escribes; Claudia solo lo transmite.": "Use the phone as the PC's touchpad and keyboard. You move and type; Claudia just relays it.",
    "Uso": "Usage",
    "Uso, discos y música": "Usage, disks and music",
    "VPN (Tailscale)": "VPN (Tailscale)",
    "Velocidad": "Speed",
    "Ventilador (infrarrojo del celular)": "Fan (phone infrared)",
    "Volumen —": "Volume —",
    "Wi-Fi de la casa": "Home Wi-Fi",
    "a Claudia": "to Claudia",
    "código de 6 números": "6-digit code",
    "dirección": "address",
    "en Claude Code y aquí verás la sesión (en la app de Claude o en claude.ai/code).": "in Claude Code and you'll see the session here (in the Claude app or at claude.ai/code).",
    "en Claude Code y aquí verás la sesión.": "in Claude Code and you'll see the session here.",
    "en el PC": "on the PC",
    "en la habitación": "in the room",
    "huella": "fingerprint",
    "pedida": "requested",
    "y un": "and a",
    "¡Hola! Conectemos con tu PC": "Hi! Let's connect to your PC",
    "¡Se movió!": "It moved!",
    "Últimos 7 días": "Last 7 days",
    "‹ Consolas": "‹ Consoles",
    "‹ Más": "‹ More",
    "− 15 min": "− 15 min",
    "⊞ Win": "⊞ Win",
    "⌫ Borrar": "⌫ Delete",
    "⏎ Enter": "⏎ Enter",
    "⏳ Esperando tu respuesta": "⏳ Waiting for your answer",
    "⏻ Prender": "⏻ Turn on",
    "⚡ Enfriar rápido": "⚡ Quick cool",
    "✖ Quitar el temporizador": "✖ Remove the timer",
    "✨ Sugerencias de Claudia": "✨ Claudia's suggestions",
    "❄️ Frío": "❄️ Cold",
    "➕ Abrir consola": "➕ Open console",
    "＋ Agregar": "＋ Add",
    "🌀 Ventilador": "🌀 Fan",
    "🎨 Proyectos": "🎨 Projects",
    "🐢 Baja": "🐢 Low",
    "💨 Alta": "💨 High",
    "💬 Charla": "💬 Chat",
    "📋 Estado": "📋 Status",
    "📤 Mandar al PC": "📤 Send to PC",
    "📥 Del PC": "📥 From PC",
    "📷 Foto": "📷 Photo",
    "📷 Ver pantalla": "📷 View screen",
    "🔎 Buscar la señal del ventilador": "🔎 Find the fan's signal",
    "🔑 Pase libre": "🔑 Free pass",
    "🔒 Bloquear": "🔒 Lock",
    "🔒 Conectar con tu huella": "🔒 Connect with your fingerprint",
    "🔒 Huella para lo delicado": "🔒 Fingerprint for sensitive actions",
    "🔒 Para ver las consolas confirma que eres tú.": "🔒 To see the consoles confirm it's you.",
    "🖥️ Pantalla": "🖥️ Screen",
    "🖥️ Ver": "🖥️ View",
    "😴 Sleep": "😴 Sleep",

    // --- dynamic strings produced by app.js (common messages) ---
    "No encuentro el PC. ¿Está encendido y con Claudia abierto?": "Can't find the PC. Is it on and is Claudia running?",
    "El PC no reconoce este celular. Vuelve a conectarlo en Ajustes.": "The PC doesn't recognize this phone. Reconnect it in Settings.",
    "Escribe la dirección que muestra el PC.": "Type the address shown on the PC.",
    "El código tiene 6 números.": "The code has 6 digits.",
    // --- settings language card note ---
    "Elige el idioma de la interfaz (por defecto, inglés). La voz no cambia.": "Choose the interface language (English by default). The voice doesn't change.",
    "Idioma / Language": "Idioma / Language"
  };

  // --- attribute texts (placeholder / aria-label / title / alt) -----------
  var ATTR = {
    "Actualizar": "Refresh",
    "Agregar dirección (ej. 100.64.0.5:5060)": "Add address (e.g. 100.64.0.5:5060)",
    "Anterior": "Previous",
    "Bajar un grado": "Lower one degree",
    "Bajar volumen": "Lower volume",
    "Callar a Claudia": "Silence Claudia",
    "Cambiar cómo se envía": "Change how it's sent",
    "Canción anterior": "Previous song",
    "Cerrar": "Close",
    "Clave de pase libre": "Free pass key",
    "Clic del medio": "Middle click",
    "Cortar las líneas largas de la pantalla": "Wrap long screen lines",
    "Ej.: arroz con pollo y una ensalada": "E.g.: rice with chicken and a salad",
    "Ej: 150000": "E.g.: 150000",
    "Ej: ventilador de torre Airolite": "E.g.: Airolite tower fan",
    "Enviar": "Send",
    "Escribe a la consola…": "Write to the console…",
    "Escribe aquí y toca ➤": "Type here and tap ➤",
    "Escribir en el PC": "Type on the PC",
    "Escríbele a Claudia…": "Write to Claudia…",
    "Letra más chica": "Smaller text",
    "Letra más grande": "Bigger text",
    "Mantén apretado para hablar": "Hold to talk",
    "Mensaje completo": "Full message",
    "Pantalla de la consola": "Console screen",
    "Pausar o seguir": "Pause or resume",
    "Siguiente": "Next",
    "Siguiente canción": "Next song",
    "Silenciar": "Mute",
    "Subir un grado": "Raise one degree",
    "Subir volumen": "Raise volume",
    "Touchpad": "Touchpad",
    "Volver a Más": "Back to More",
    "Volver a la lista": "Back to the list"
  };

  // --- engine -------------------------------------------------------------
  var KEY = 'idioma_ui';

  function canon(s) {
    return String(s)
      .replace(/[\u201c\u201d]/g, '"')
      .replace(/[\u2018\u2019]/g, "'")
      .replace(/[\u2013\u2014]/g, '-')
      .replace(/\s+/g, ' ')
      .trim();
  }

  // canonical lookup tables (robust to curly quotes / dash styles)
  var LUT = {}, ALUT = {};
  (function () { for (var k in DICT) { if (DICT.hasOwnProperty(k)) LUT[canon(k)] = DICT[k]; } })();
  (function () { for (var k in ATTR) { if (ATTR.hasOwnProperty(k)) ALUT[canon(k)] = ATTR[k]; } })();

  function getLang() {
    try { return localStorage.getItem(KEY) === 'es' ? 'es' : 'en'; } catch (e) { return 'en'; }
  }
  function setLang(l) {
    try { localStorage.setItem(KEY, l === 'es' ? 'es' : 'en'); } catch (e) { /* no storage */ }
    location.reload();
  }

  var lang = getLang();
  try { document.documentElement.lang = lang; } catch (e) { /* ignore */ }

  function trNode(n) {
    var v = n.nodeValue;
    if (!v) return;
    var m = v.match(/^(\s*)([\s\S]*?)(\s*)$/);
    if (!m) return;
    var core = m[2];
    if (!/\S/.test(core)) return;
    var c = canon(core);
    if (LUT.hasOwnProperty(c)) {
      var en = LUT[c];
      if (en !== core) { try { n.nodeValue = m[1] + en + m[3]; } catch (e) { /* ignore */ } }
    }
  }

  function trAttrs(el) {
    if (!el || !el.getAttribute) return;
    for (var i = 0; i < ATTR_NAMES.length; i++) {
      var a = ATTR_NAMES[i], val = el.getAttribute(a);
      if (!val) continue;
      var c = canon(val);
      if (ALUT.hasOwnProperty(c)) el.setAttribute(a, ALUT[c]);
    }
  }
  var ATTR_NAMES = ['placeholder', 'aria-label', 'title', 'alt'];

  function walk(root) {
    if (!root) return;
    var t = root.nodeType;
    if (t === 3) { trNode(root); return; }
    if (t === 1) {
      var tg = root.tagName;
      if (tg === 'SCRIPT' || tg === 'STYLE') return;
      trAttrs(root);
    } else if (t !== 9 && t !== 11) {
      return;
    }
    var kids = root.childNodes;
    if (!kids) return;
    for (var i = 0; i < kids.length; i++) walk(kids[i]);
  }

  function wireSelector() {
    var box = document.getElementById('a-idioma');
    if (!box) return;
    var btns = box.querySelectorAll('button[data-idioma]');
    for (var i = 0; i < btns.length; i++) {
      (function (b) {
        var v = b.getAttribute('data-idioma');
        b.classList.toggle('activo', v === lang);
        b.onclick = function () { if (b.getAttribute('data-idioma') !== lang) setLang(b.getAttribute('data-idioma')); };
      })(btns[i]);
    }
  }

  function startObserver() {
    if (lang === 'es') return;
    if (typeof MutationObserver === 'undefined' || !document.body) return;
    var obs = new MutationObserver(function (muts) {
      for (var i = 0; i < muts.length; i++) {
        var mu = muts[i];
        if (mu.type === 'characterData') { trNode(mu.target); }
        else if (mu.type === 'attributes') { trAttrs(mu.target); }
        else if (mu.type === 'childList') {
          for (var j = 0; j < mu.addedNodes.length; j++) {
            var nd = mu.addedNodes[j];
            if (nd.nodeType === 1 || nd.nodeType === 3) walk(nd);
          }
        }
      }
    });
    obs.observe(document.body, {
      childList: true, characterData: true, subtree: true,
      attributes: true, attributeFilter: ATTR_NAMES
    });
  }

  // 27-12: la primera vez que se abre la app se pregunta el idioma (se puede cambiar después en Ajustes)
  function askLanguage() {
    try { if (localStorage.getItem(KEY)) return; } catch (e) { return; }
    var box = document.createElement('div');
    box.id = 'elegir-idioma';
    box.setAttribute('role', 'dialog');
    box.style.cssText = 'position:fixed;inset:0;z-index:9999;display:flex;flex-direction:column;align-items:center;' +
      'justify-content:center;gap:14px;padding:28px;background:#0f1a1e;color:#fff;text-align:center';
    var h = document.createElement('h2');
    h.textContent = 'Choose your language · Elige tu idioma';
    box.appendChild(h);
    [['en', 'English'], ['es', 'Español']].forEach(function (op) {
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'btn ancho';
      b.setAttribute('data-elegir', op[0]);
      b.textContent = op[1];
      b.style.cssText = 'max-width:320px;width:100%;padding:16px;font-size:18px';
      b.onclick = function () { setLang(op[0]); };
      box.appendChild(b);
    });
    document.body.appendChild(box);
  }

  function boot() {
    if (lang !== 'es') walk(document.body);
    wireSelector();
    startObserver();
    askLanguage();
  }

  window.I18N = {
    get lang() { return lang; },
    setLang: setLang,
    t: function (s) { var c = canon(s); return LUT.hasOwnProperty(c) ? LUT[c] : s; }
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
