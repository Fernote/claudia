// Avatar 3D para Claudia: ventana transparente, sin bordes, siempre encima (Electron).
// - Lee la carpeta del proyecto\tmp\estado_vivo.json ({"fase", "nivel", "t", "evento", "t_evento"}) y se lo pasa a la página.
// - Elige el modelo según la voz activa de Claudia (estado.json -> "voz") y config.json -> "avatar_modelos".
// Si el modelo de esa voz no existe, cierra la ventana 3D y abre el avatar 2D de Live2D (avatar.py), que sí es Claudia.
// Uso: node_modules\electron\dist\electron.exe la carpeta del proyecto\avatar3d (lo hace "Avatar Claudia 3D.bat")
const { app, BrowserWindow, ipcMain, screen, shell } = require('electron');
const fs = require('fs');
const path = require('path');
const { spawn, execFile } = require('child_process');
const crypto = require('crypto');
// "Escribirle a Claudia" (26-10): clave con que se firma lo escrito antes de pasárselo a Claudia. Nace con cada Claudia
// (avatar_control.py) y llega solo por esta variable; se borra enseguida para que no la hereden otros procesos.
const CLAVE_TEXTO = String(process.env.CLAUDIA_CLAVE_TEXTO || '');
delete process.env.CLAUDIA_CLAVE_TEXTO;

const CARPETA = __dirname;
const BASE = path.dirname(CARPETA);
// pruebas: AVATAR3D_PRUEBA + AVATAR3D_ESTADO=<archivo> lee un estado_vivo de mentira (no el de Claudia)
const ESTADO_VIVO = process.env.AVATAR3D_PRUEBA && process.env.AVATAR3D_ESTADO ? path.resolve(process.env.AVATAR3D_ESTADO)
 : path.join(BASE, 'tmp', 'estado_vivo.json');
const CONFIG = path.join(BASE, 'config.json');
const ESTADO_CLAUDIA = path.join(BASE, 'estado.json');
const AVATAR_2D = path.join(BASE, 'avatar.py');
const ORDEN_2D = path.join(BASE, 'avatar', 'orden.json');
const PYTHONW = path.join(BASE, 'venv', 'Scripts', 'pythonw.exe');
// AVATAR3D_PRUEBA=<carpeta>: abre una segunda Claudia solo para pruebas, con sus propios ajustes, órdenes, registro y datos
// (así no choca con la Claudia de Claudia ni le manda órdenes a Claudia; tampoco escribe config.json).
const PRUEBA = process.env.AVATAR3D_PRUEBA ? path.resolve(process.env.AVATAR3D_PRUEBA) : '';
if (PRUEBA) { try { fs.mkdirSync(PRUEBA, { recursive: true }); } catch (e) { } }
const AJUSTES = path.join(PRUEBA || CARPETA, 'ajustes.json');
const ORDEN = path.join(PRUEBA || CARPETA, 'orden.json'); // pruebas: {"accion": "sentarse" | "pasear" | "saludar" | ...}
const REGISTRO = path.join(PRUEBA || CARPETA, 'avatar3d.log');
const CHIBI_DIR = path.join(CARPETA, 'chibi'); // modo chibi: imágenes PNG (ver chibi\LEEME_IMAGENES.txt)
// 26-12: PAQUETES DE PERSONAJE (personajes\<clave>\chibi enlazado en avatar3d\chibi\<clave> por
// personajes_paquetes.py). Son carpetas de primer nivel con reposo.png que NO son de los personajes de
// siempre ni de las subcarpetas conocidas. Se avisan a la página (J.ventana "otrosPj") para que trate al
// paquete como "otro personaje": usa sus imágenes y, lo que le falte, SU reposo (nunca se mezcla con
// Claudia). Se calcula al llamar (las listas de subcarpetas ya existen en ese momento).
function otrosPersonajes() {
 const base = new Set(['claude', 'claudia', 'fondos', 'mascotas', 'instrumentos', 'normal', 'extras', 'memes']);
 try { for (const s of [...SUBCARPETAS_CHIBI, ...SUBCARPETAS_VENTANAS]) { const t = String(s).split('/')[0]; if (t) base.add(t.toLowerCase()); } } catch (err) { }
 const out = [];
 try {
  for (const d of fs.readdirSync(CHIBI_DIR, { withFileTypes: true })) {
   if (!d.isDirectory()) continue;
   const n = d.name.toLowerCase();
   if (base.has(n)) continue;
   try { if (fs.existsSync(path.join(CHIBI_DIR, d.name, 'reposo.png'))) out.push(n); } catch (err) { }
  }
 } catch (err) { }
 return out;
}
const MODELOS_POR_DEFECTO = {
 claudereal: 'avatar3d\\modelos\\claudia.vrm',
 catalina: 'avatar3d\\modelos\\claudia.vrm',
 joven: 'avatar3d\\modelos\\joven.vrm',
};

// Nada en el disco C: datos y temporales en la carpeta del proyecto
app.setPath('userData', path.join(PRUEBA || CARPETA, 'datos'));
app.setPath('temp', path.join(BASE, 'tmp'));
app.setPath('crashDumps', path.join(PRUEBA || CARPETA, 'datos', 'crash'));
app.commandLine.appendSwitch('js-flags', '--max-old-space-size=128');
app.commandLine.appendSwitch('disable-http-cache');
// menos memoria: el servicio de red dentro del proceso principal (un proceso menos) y sin caché de shaders en disco.
// (Probado: 'in-process-gpu' deja la ventana transparente sin dibujar a Claudia; no usarlo.)
app.commandLine.appendSwitch('enable-features', 'NetworkServiceInProcess,NetworkServiceInProcess2');
app.commandLine.appendSwitch('disable-gpu-shader-disk-cache');
// 26-12: las ventanas ocultas (menú, escribir) quedaban en prioridad "inactiva" y con el PC ocupado tardaban en abrir
app.commandLine.appendSwitch('disable-renderer-backgrounding');
app.commandLine.appendSwitch('renderer-process-limit', '1');
app.commandLine.appendSwitch('disable-features', 'SpareRendererForSitePerProcess,CalculateNativeWinOcclusion');

// 26-11 (_antes_memoria_electron): avatar3d.log con tope de tamaño también con Claudia encendida (limpieza.py solo lo
// rota al arrancar Claudia). Sobre LOG_MAX_BYTES (1 MB) pasa entero a avatar3d.log.1 (reemplaza al anterior).
const LOG_MAX_BYTES = 1024 * 1024;
let logTam = -1;
function log(...a) {
 try {
 const linea = new Date().toISOString() + ' ' + a.join(' ') + '\n';
 if (logTam < 0) { try { logTam = fs.statSync(REGISTRO).size; } catch (e) { logTam = 0; } }
 if (logTam > LOG_MAX_BYTES) {
 try { fs.renameSync(REGISTRO, REGISTRO + '.1'); } catch (e) { try { fs.copyFileSync(REGISTRO, REGISTRO + '.1'); fs.truncateSync(REGISTRO, 0); } catch (e2) { } }
 logTam = 0;
 }
 fs.appendFileSync(REGISTRO, linea);
 logTam += Buffer.byteLength(linea);
 } catch (e) { }
}
// 26-11 (_antes_memoria_electron): imágenes chibi por un protocolo propio chibi://img/<ruta>?m=<mtime> (ver
// 'chibiImagen' más abajo). Antes cada PNG llegaba por IPC y chibi.js lo guardaba como Blob: los Blob viven en el
// proceso PRINCIPAL de Electron (almacén de blobs de Chromium), así que la precarga (~625 MB) inflaba el principal a
// ~850 MB. Con el protocolo no queda ninguna copia: el archivo se lee del disco al mostrarse (Windows lo deja en su
// caché de disco, que se suelta sola si un juego pide RAM). Debe registrarse antes de que la app esté lista.
try {
 require('electron').protocol.registerSchemesAsPrivileged([{ scheme: 'chibi',
 privileges: { standard: true, secure: true, supportFetchAPI: true, corsEnabled: true, bypassCSP: true } }]);
} catch (e) { }
const leerJson = (ruta) => { try { return JSON.parse(fs.readFileSync(ruta, 'utf8')); } catch (e) { return null; } };

// 20-11 (_antes_cuenta_u2): enlaces laborales de Google (Meet, Calendar, Docs, Drive, Gmail) con la cuenta del trabajo
// del navegador (config.json "cuenta_google_trabajo", "2"). Misma regla que cuenta_trabajo.py; lo demás no se toca.
function cuentaTrabajo(u) {
 try {
 const c = String((leerJson(CONFIG) || {}).cuenta_google_trabajo || '').trim();
 const h = u.hostname.toLowerCase();
 const laboral = ['meet.google.com', 'calendar.google.com', 'docs.google.com', 'drive.google.com', 'mail.google.com'].includes(h)
 || (['www.google.com', 'google.com'].includes(h) && u.pathname.startsWith('/calendar'));
 if (!c || !laboral) return u;
 const n = /^\d+$/.test(c);
 const rxU = /\/u\/[^/?#]+(?=\/|$)/;
 if (n && rxU.test(u.pathname)) { u.pathname = u.pathname.replace(rxU, '/u/' + c); u.searchParams.delete('authuser'); }
 else if (n && h === 'mail.google.com' && (['', '/'].includes(u.pathname) || /^\/mail(\/|$)/.test(u.pathname))) {
 u.pathname = '/mail/u/' + c + '/' + u.pathname.replace(/^\/mail/, '').replace(/^\/+/, '');
 u.searchParams.delete('authuser');
 } else if (n && h === 'calendar.google.com' && ['', '/', '/calendar', '/calendar/'].includes(u.pathname)) {
 u.pathname = '/calendar/u/' + c + '/r'; u.searchParams.delete('authuser');
 } else u.searchParams.set('authuser', c);
 } catch (e) { }
 return u;
}

// 06-11 (_antes_vram): si arranca en modo chibi (PNG, sin WebGL), Electron va sin aceleración de la tarjeta de video
// (libera ~100-300 MB de video). El 3D (VRM) SÍ la necesita: si arranca en 3D no se toca. Interruptor en config.json
// "chibi_sin_gpu" (true; false = como antes). Si después se pasa de chibi a 3D, se cierra sola y Claudia la vuelve a
// abrir (código 75 = "ábreme de nuevo", ver avatar_control.py) para que el 3D tenga la tarjeta de video.
const SIN_GPU = (() => {
 const cfg = leerJson(CONFIG) || {};
 const chibiInicio = PRUEBA && process.env.AVATAR3D_CHIBI === '0' ? false
 : !!cfg.avatar_chibi || process.env.AVATAR3D_CHIBI === '1';
 return chibiInicio && cfg.chibi_sin_gpu !== false;
})();
if (SIN_GPU) app.disableHardwareAcceleration();

// Ancho calculado para la pose más ancha (brazo arriba al saludar, brazos al colgar, coletas al balancearse):
// unos 1,30 m de ancho por 1,78 m de alto visibles (con espacio para las manos sobre la cabeza).
const TAMANOS = { chico: [195, 265], mediano: [255, 350], grande: [350, 478] };
// modo chibi (config.json "avatar_chibi"): ventana más chica, con una imagen PNG en vez del VRM (chibi.html)
const TAMANOS_CHIBI = { chico: [150, 165], mediano: [190, 205], grande: [250, 270] };
let chibi = false;
const tamVentana = (nombre) => (chibi ? TAMANOS_CHIBI : TAMANOS)[nombre];
const paginaActual = () => (chibi ? 'chibi.html' : 'index.html');
const leerAjustes = () => leerJson(AJUSTES) || {};
function guardarAjustes(cambios) {
 const a = Object.assign(leerAjustes(), cambios);
 try { fs.writeFileSync(AJUSTES, JSON.stringify(a, null, 2)); } catch (e) { log('ajustes', e); }
}
// --- "suelo" (28-10, respaldos _antes_ventana_miku_20261028): donde se para y camina Claudia = borde de abajo de su área.
// Barra de tareas visible: arriba de la barra (workArea). Barra en "ocultar automáticamente": el borde REAL de abajo de
// la pantalla (antes se reservaban 48 px y Claudia quedaba flotando sobre una barra que no estaba).
// Electron ya da workArea = pantalla entera cuando la barra se oculta sola (medido el 28-10 en las 2 pantallas); como
// respaldo se lee cada 15 s el ajuste de Windows (StuckRects3, byte 8, bit 1 = ocultar) por si Electron quedó atrasado.
// ajustes.json "reserva_suelo" (px, 0) deja un margen abajo con la barra oculta, si algún día se quiere.
// Pruebas (AVATAR3D_PRUEBA): ajustes.json "simular_barra": "visible" (barra de 48 px) | "oculta" (pantalla entera).
let barraSeOculta = null; // null = aún no se sabe
// 03-12 (_antes_transmision_20261203): Claudia INVISIBLE en capturas y pantalla compartida (Teams, Meet, Discord, OBS,
// recortes): Claudia (transmision.py) escribe tmp\claude_invisible.json {"activo": bool, "motivo": "...", "t"}; aquí se
// aplica setContentProtection (Windows WDA_EXCLUDEFROMCAPTURE) a TODAS las ventanas de Claudia. Ella sigue visible
// en el monitor para el usuario; en lo que se comparte sale el fondo. Sin archivo = como antes (visible).
let invisibleCapturas = false;
const INVISIBLE = PRUEBA ? path.join(PRUEBA, 'claude_invisible.json') : path.join(BASE, 'tmp', 'claude_invisible.json');
function revisarBarraWindows() {
 execFile('reg.exe', ['query', 'HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\StuckRects3', '/v', 'Settings'],
 { windowsHide: true, timeout: 5000 }, (err, salida) => {
 const m = /REG_BINARY\s+([0-9A-Fa-f]{18,})/.exec(String(salida || ''));
 if (err || !m) return;
 const v = (parseInt(m[1].substr(16, 2), 16) & 1) === 1;
 if (v !== barraSeOculta) { barraSeOculta = v; log('barra de tareas:', v ? 'se oculta sola' : 'visible'); }
 });
}
function areaSuelo(d) {
 const b = d.bounds, a = Object.assign({}, d.workArea), aj = leerAjustes();
 const fondoPant = b.y + b.height;
 let fondo = a.y + a.height;
 const sim = PRUEBA ? String(aj.simular_barra || '') : '';
 if (sim === 'visible') fondo = Math.min(fondo, fondoPant - 48);
 else if (sim === 'oculta' || fondoPant - fondo <= 4 || (barraSeOculta && !sim)) fondo = fondoPant;
 // 29-11 (_antes_barra): con la barra oculta se dejan 2 px libres abajo por defecto: si la ventana de Claudia (siempre
 // encima) llegaba a la última fila de la pantalla, el mouse no destapaba la barra cuando pasaba por sus pies.
 const reserva = (aj.reserva_suelo === undefined || aj.reserva_suelo === null || aj.reserva_suelo === '') ? 2 : Number(aj.reserva_suelo);
 if (fondo === fondoPant) fondo -= Math.max(0, Math.min(200, reserva || 0));
 a.height = fondo - a.y;
 return a;
}
// disfraz de la chibi: config.json "chibi_disfraz" ("" | "bruja" | "padoru" | "navidad"). En pruebas (AVATAR3D_PRUEBA) manda su ajustes.json
// "disfraz" o la variable AVATAR3D_DISFRAZ, para no depender de la Claudia de Claudia.
function disfrazActual(cfg, aj) {
 if (PRUEBA && aj && typeof aj.disfraz === 'string') return aj.disfraz;
 if (PRUEBA && process.env.AVATAR3D_DISFRAZ !== undefined) return process.env.AVATAR3D_DISFRAZ;
 return String((cfg || {}).chibi_disfraz || '');
}
// 05-11 (_antes_disfraz_playa): disfraz de cada otro personaje, config.json "chibi_disfraz_pj" {"claudia": "playa", ...}
// (en pruebas: ajustes.json "disfraz_pj"). Aparte del de Claudia/Claudia.
// 06-11 (_antes_disfraces_nuevos): + navidad, bruja, invierno, pijama, uniforme
const DISFRACES_PJ = { claudia: ['playa', 'navidad', 'bruja', 'invierno', 'pijama', 'uniforme'],
 claudia: ['playa', 'navidad', 'bruja', 'invierno', 'pijama', 'uniforme'],
 // 25-11 noche (_antes_claude_extras): Claudia y Claude también (antes su disfraz guardado no se leía al abrir la chibi
 // y su menú caía al de Claudia); cada una con su disfraz propio (panadera / astrónoma)
 claudia: ['playa', 'navidad', 'bruja', 'padoru', 'invierno', 'pijama', 'uniforme', 'panadera'],
 claude: ['playa', 'navidad', 'bruja', 'padoru', 'invierno', 'pijama', 'uniforme', 'astronoma'] };
// disfraces de Claudia/Claudia ("chibi_disfraz"); 06-11: + playa, invierno, pijama, uniforme
const DISFRACES_MIKU = ['bruja', 'padoru', 'navidad', 'playa', 'invierno', 'pijama', 'uniforme'];
function disfrazPjActual(cfg, aj) {
 const d = (PRUEBA && aj && aj.disfraz_pj && typeof aj.disfraz_pj === 'object') ? aj.disfraz_pj : (cfg || {}).chibi_disfraz_pj;
 const res = {};
 for (const pj of Object.keys(DISFRACES_PJ)) {
 const v = String((d && typeof d === 'object' && d[pj]) || '').toLowerCase();
 res[pj] = DISFRACES_PJ[pj].includes(v) ? v : '';
 }
 return res;
}

// Voz activa -> archivo .vrm (o null si no hay modelo 3D para esa voz)
function modeloDeLaVoz() {
 const cfg = leerJson(CONFIG) || {};
 const est = leerJson(ESTADO_CLAUDIA) || {};
 const voz = String(process.env.AVATAR3D_VOZ || est.voz || cfg.voz || 'claudereal'); // AVATAR3D_VOZ: solo para pruebas
 const mapa = Object.assign({}, MODELOS_POR_DEFECTO, cfg.avatar_modelos || {});
 const rel = mapa[voz] || mapa.claudereal;
 const ruta = rel ? (path.isAbsolute(rel) ? rel : path.join(BASE, rel)) : null;
 if (ruta && fs.existsSync(ruta)) return { voz, ruta };
 // Claudia: si el usuario dejó el .vrm con otro nombre en "modelos", se acepta cualquiera que diga "claudia"
 if (rel === mapa.claudereal) {
 try {
 const f = fs.readdirSync(path.join(CARPETA, 'modelos')).find(n => /claudia/i.test(n) && n.toLowerCase().endsWith('.vrm'));
 if (f) return { voz, ruta: path.join(CARPETA, 'modelos', f) };
 } catch (e) { }
 }
 return { voz, ruta: null };
}

if (!app.requestSingleInstanceLock()) {
 app.quit();
} else {
 let ex = 0;
 let ventana = null, modeloActual, ruta2dLanzado = false, hijo2d = null;
 // 12-11 (_antes_miku_lol): partida de LoL en curso = {antes, disp, clave, t}: Claudia encima del juego (ver revisarPartidaLol)
 let partida = null;
 let ratonIgnorado = false; // 30-11 (_antes_gancho_mouse): la ventana de Claudia deja pasar el mouse (sondeo 'raton_sobre')
 const nivelEncima = () => (partida ? 'screen-saver' : 'pop-up-menu');
 // 18-11 (_antes_lol_exclusivo): LoL en pantalla completa EXCLUSIVA = Claudia y sus globos dejan de pedir "siempre
 // encima" (cada SetWindowPos TOPMOST le quitaba el primer plano al juego y Windows lo minimizaba). Se mantiene
 // hasta 15 s después de la última lectura 'exclusiva' (al minimizarse, el archivo dice 'ventana' un momento).
 let juegoExclusivo = false, exclusivoHasta = 0;
 let fondoFirma = ''; // 25-11 (_antes_fondos): lo último mandado a la chibi (orden "fondo"; ver revisarFondo)
 let vivaFirma = ''; // 26-11 (_antes_viva): lo último mandado a la chibi (orden "viva"; ver revisarViva)
 // pide (o quita, si el LoL está en exclusiva) el "siempre encima" de una ventana
 function topmost(v, nivel) {
 if (!v || v.isDestroyed()) return;
 try { if (juegoExclusivo) v.setAlwaysOnTop(false); else v.setAlwaysOnTop(true, nivel || nivelEncima()); } catch (e) { }
 }

 app.on('second-instance', () => {
 if (ventana) { ventana.showInactive(); topmost(ventana, 'pop-up-menu'); }
 else if (String((leerJson(CONFIG) || {}).avatar || '').toLowerCase() !== '3d') abrir2d();
 });
 const enviar = (canal, datos) => { if (ventana && !ventana.isDestroyed()) ventana.webContents.send(canal, datos); };
 let musicaAnt = 'false|false'; // último estado de tmp\musica.json enviado a la página (null = reenviar)
 let musicaEstiloAnt = ''; // 26-11 (_antes_viva): último "estilo" enviado (rock = headbang)

 function abrir2d() {
 // avatar.py es de una sola instancia: si ya está abierto, solo se vuelve a mostrar
 try {
 const env = Object.assign({}, process.env, { TMP: path.join(BASE, 'tmp'), TEMP: path.join(BASE, 'tmp') });
 const t0 = Date.now();
 hijo2d = spawn(PYTHONW, [AVATAR_2D], { cwd: BASE, env, detached: true, stdio: 'ignore' });
 ruta2dLanzado = true;
 hijo2d.on('exit', () => {
 // si el 2D duró abierto y el usuario lo cerró estando en modo 2D, se cierra todo
 if (Date.now() - t0 > 8000 && !ventana) { log('avatar 2D cerrado: salgo'); app.quit(); }
 });
 hijo2d.unref();
 log('abro avatar 2D');
 } catch (e) { log('no pude abrir el avatar 2D', e); }
 }
 function ocultar2d() {
 if (!ruta2dLanzado) return; // solo si lo abrí yo (si no, el archivo quedaría esperando)
 try { fs.writeFileSync(ORDEN_2D, JSON.stringify({ accion: 'ocultar' })); } catch (e) { }
 }

 // Pantalla donde vive Claudia: ajustes.json -> "pantalla": "secundaria" (por defecto) o "principal".
 // El usuario transmite su pantalla principal: Claudia no debe aparecer ahí.
 // Siempre por id de Electron (nunca por coordenadas: con escalas distintas por pantalla se mezclan físicas y lógicas).
 // "Pantalla de Claudia" (menú): ajustes.json -> "pantalla": "1" (la principal de Windows), "2" (la otra) o "ambas"
 // (puede estar en cualquiera y pasar de una a otra arrastrándola). Valores viejos: "principal" = "1", "secundaria" = "2".
 function modoPantalla() {
 const v = String(leerAjustes().pantalla || '2');
 return v === 'principal' || v === '1' ? '1' : v === 'ambas' ? 'ambas' : '2';
 }
 let firmaPantallas = '';
 function pantallaMiku() {
 if (partida) { // 12-11: en la partida de LoL, la pantalla del juego
 const dp = screen.getAllDisplays().find(d => d.id === partida.disp);
 if (dp) return dp;
 }
 const prim = screen.getPrimaryDisplay(), todas = screen.getAllDisplays();
 const quiere = modoPantalla();
 let elegida;
 if (quiere === '1') elegida = prim;
 else if (quiere === '2') elegida = todas.find(d => d.id !== prim.id) || prim;
 else { // ambas: la pantalla donde está ahora (o donde quedó guardada)
 const b = ventana && !ventana.isDestroyed() ? ventana.getBounds() : null;
 const aj = leerAjustes();
 elegida = b ? screen.getDisplayNearestPoint({ x: Math.round(b.x + b.width / 2), y: Math.round(b.y + b.height / 2) })
 : (typeof aj.x === 'number' ? screen.getDisplayNearestPoint({ x: Math.round(aj.x + 80), y: Math.round(aj.y + 120) }) : prim);
 }
 const firma = todas.map(d => d.id + '@' + d.scaleFactor).join(',') + '>' + quiere + ':' + elegida.id;
 if (firma !== firmaPantallas) { // se anota solo cuando cambia
 firmaPantallas = firma;
 log('pantallas', JSON.stringify(todas.map(d => ({ id: d.id, principal: d.id === prim.id, escala: d.scaleFactor, bounds: d.bounds }))),
 '-> modo', quiere, 'Claudia en', elegida.id, quiere === '2' && elegida.id === prim.id ? '(no hay pantalla 2 conectada: uso la 1)' : '');
 }
 return elegida;
 }
 // Lleva a Claudia a la pantalla elegida, abajo a la derecha (sobre la barra de tareas)
 function llevarAPantalla(valor) {
 const v = valor === '1' || valor === 'principal' ? '1' : valor === 'ambas' ? 'ambas' : '2';
 guardarAjustes({ pantalla: v });
 log('pantalla de Claudia ->', v);
 if (!ventana || ventana.isDestroyed() || v === 'ambas') { enviar('orden', { accion: 'reubicada' }); return; }
 const pant = pantallaMiku(), a = areaSuelo(pant), b = ventana.getBounds();
 const w = b.width - 2 * ex, h = b.height - 2 * ex;
 const nb = { x: Math.round(a.x + a.width - w - 80 - ex), y: Math.round(a.y + a.height - h - ex), width: b.width, height: b.height };
 ventana.setBounds(nb);
 if (screen.getDisplayMatching(ventana.getBounds()).id !== pant.id) ventana.setBounds(nb); // 2.ª vez: DPI distinto
 guardarAjustes({ x: nb.x + ex, y: nb.y + ex, modo: 'parada', esquina: null }); // ya no está arriba
 enviar('orden', { accion: 'reubicada' });
 }
 // 12-11 (_antes_reunion_pantalla2): al EMPEZAR una reunión (silencio_reuniones.py) Claudia manda UNA vez
 // {"accion":"pantalla2_reunion"}: si Claudia está en la pantalla principal (o tocándola) se va a su esquina de la 2.
 // NO la bloquea: si estaba en modo "1" pasa a "ambas" (la misma opción del menú "Pantalla de Claudia"), así el usuario
 // la puede arrastrar de vuelta cuando quiera; no se repite hasta la próxima reunión y al terminar no vuelve.
 // Nada con una sola pantalla ni encima de la partida de LoL.
 function moverPantalla2Reunion() {
 if (!ventana || ventana.isDestroyed()) return 'sin ventana';
 if (partida) return 'partida de LoL';
 const prim = screen.getPrimaryDisplay(), otra = screen.getAllDisplays().find(d => d.id !== prim.id);
 if (!otra) return 'una sola pantalla';
 const b = ventana.getBounds(), p = prim.bounds;
 const toca = b.x < p.x + p.width && b.x + b.width > p.x && b.y < p.y + p.height && b.y + b.height > p.y;
 if (!toca) return 'ya estaba en la pantalla 2';
 if (modoPantalla() === '1') llevarAPantalla('ambas'); // sin bloquear (en "2" no se podría arrastrar a la 1)
 const a = areaSuelo(otra), w = b.width - 2 * ex, h = b.height - 2 * ex;
 const nb = { x: Math.round(a.x + a.width - w - 80 - ex), y: Math.round(a.y + a.height - h - ex), width: b.width, height: b.height };
 ventana.setBounds(nb);
 if (screen.getDisplayMatching(ventana.getBounds()).id !== otra.id) ventana.setBounds(nb); // 2.ª vez: DPI distinto
 guardarAjustes({ x: nb.x + ex, y: nb.y + ex, modo: 'parada', esquina: null });
 enviar('orden', { accion: 'reubicada' });
 return 'movida';
 }
 // La ventana quedó en otra pantalla (Windows la reubica al crearla si las escalas difieren, o se apagó/prendió
 // una pantalla): se lleva a la esquina de la pantalla de Claudia. Devuelve true si la movió.
 function asegurarPantalla(motivo) {
 if (!ventana || ventana.isDestroyed()) return false;
 if (modoPantalla() === 'ambas') return false; // en "ambas" puede estar en cualquiera
 if (partida) return false; // 12-11: encima de la partida de LoL (vuelve sola al terminar)
 if (ventana.isMinimized()) return false; // 19-11: la minimizó Windows (pantalla apagada): revisarPantallaApagada
 const pant = pantallaMiku(), b = ventana.getBounds();
 if (screen.getDisplayMatching(b).id === pant.id) return false;
 // 19-11 (_antes_pantalla_apagada): transmitiendo, nunca a la principal (salvo que la eligió el usuario: modo "1")
 if (modoPantalla() !== '1' && pant.id === screen.getPrimaryDisplay().id && transmitiendo()) return false;
 const a = areaSuelo(pant);
 const nb = { x: Math.round(a.x + a.width - b.width - 40), y: Math.round(a.y + a.height - b.height), width: b.width, height: b.height };
 ventana.setBounds(nb);
 if (screen.getDisplayMatching(ventana.getBounds()).id !== pant.id) ventana.setBounds(nb); // 2.ª vez: DPI distinto
 if (leerAjustes().modo === 'arriba') guardarAjustes({ modo: 'parada', esquina: null }); // la bajé: ya no está arriba
 enviar('orden', { accion: 'reubicada' });
 log('ventana movida a la pantalla', pant.id, '(' + motivo + ')', JSON.stringify(ventana.getBounds()));
 return true;
 }
 // Mantiene la ventana dentro de su pantalla (puede asomar un poco por los lados y por abajo al sentarse)
 function dentroDePantalla(x, y, w, h) {
 // pantalla 1 o 2: no sale de ella (si la arrastran a la otra, se queda en el borde);
 // ambas: la pantalla más cercana al punto adonde va (así pasa de una a otra)
 const b = (modoPantalla() === 'ambas' ? screen.getDisplayNearestPoint({ x: Math.round(x + w / 2), y: Math.round(y + h / 2) }) : pantallaMiku()).bounds;
 return [Math.round(Math.max(b.x - w * 0.3, Math.min(b.x + b.width - w * 0.7, x))),
 Math.round(Math.max(b.y - h * 0.3, Math.min(b.y + b.height - h * 0.35, y)))];
 }

 function crearVentana() {
 const aj = leerAjustes();
 const tam = TAMANOS[aj.tamano] ? aj.tamano : 'mediano';
 // AVATAR3D_CHIBI: pruebas ("1" = chibi, "0" = 3D aunque config.json diga chibi; solo con AVATAR3D_PRUEBA)
 chibi = PRUEBA && process.env.AVATAR3D_CHIBI === '0' ? false
 : !!(leerJson(CONFIG) || {}).avatar_chibi || process.env.AVATAR3D_CHIBI === '1';
 const [w, h] = tamVentana(tam);
 const pant = pantallaMiku(), area = areaSuelo(pant);
 let x = aj.x, y = aj.y;
 const visible = typeof x === 'number' && [pant].some(d =>
 x + w / 2 >= d.bounds.x && x + w / 2 <= d.bounds.x + d.bounds.width &&
 y + h / 2 >= d.bounds.y && y < d.bounds.y + d.bounds.height);
 if (!visible) { x = area.x + area.width - w - 40; y = area.y + area.height - h; }
 ventana = new BrowserWindow({
 x: Math.round(x), y: Math.round(y), width: w, height: h,
 transparent: true, frame: false, resizable: false, hasShadow: false, skipTaskbar: true,
 alwaysOnTop: true, focusable: true, show: false, backgroundColor: '#00000000',
 title: 'Claudia 3D', icon: path.join(BASE, 'claudia.ico'),
 webPreferences: {
 preload: path.join(CARPETA, 'preload.js'), contextIsolation: true, nodeIntegration: false,
 spellcheck: false, backgroundThrottling: false,
 },
 });
 topmost(ventana, 'pop-up-menu');
 ratonIgnorado = false; // 30-11: ventana nueva = atrapa el mouse hasta que la página diga
 ventana.setMenu(null);
 ventana.loadFile(path.join(CARPETA, paginaActual()));
 asegurarPantalla('al crear');
 ventana.once('ready-to-show', () => { if (ventana) { asegurarPantalla('al mostrar'); ventana.showInactive(); ventana.setSkipTaskbar(true); ponerEncima(); } });
 // 13-11 (_antes_barratareas): si el explorador de Windows se reinicia (o arranca después que Claudia), la barra
 // de tareas olvida el "skipTaskbar" y Claudia aparece ahí. Se vuelve a pedir cada 20 s (barato, no la mueve).
 // 16-11 (_antes_encima): en el mismo latido se vuelve a pedir "siempre encima" para Claudia y sus globos (ponerEncima).
 { const v = ventana; const t = setInterval(() => { if (!v || v.isDestroyed()) return clearInterval(t); v.setSkipTaskbar(true); if (v === ventana) ponerEncima(); }, 20000); }
 ventana.on('closed', () => { ventana = null; });
 // 28-11 (_antes_minimizada): Claudia nunca se minimiza a propósito (para esconderse usa hide()): si Windows la
 // minimiza (sacar una pantalla, Win+M...), se des-minimiza sin robar el foco. La decisión (LoL, juego exclusivo,
 // transmisión) es la de revisarPantallaApagada; además la revisa cada 3 s.
 { const v = ventana; v.on('minimize', () => { if (v !== ventana) return; log('Windows me minimizó: reviso en un rato'); setTimeout(() => revisarPantallaApagada('minimizada'), PA.ESPERA_RESCATE_MS + 300); }); }
 ventana.webContents.on('did-finish-load', () => { musicaAnt = null; fondoFirma = ''; vivaFirma = ''; if (memeEsp || memeCorrido) soltarMeme('página recargada'); }); // 29-10: página nueva = sabe de la música (25-11: y del fondo)
 // "Escribirle a Claudia" (28-10): el cuadro sigue a Claudia mientras está abierto (camina, la arrastran, cambia de pantalla)
 for (const ev of ['move', 'resize']) ventana.on(ev, () => { if (escribirWin && !escribirWin.isDestroyed() && escribirWin.isVisible()) ubicarEscribir(); });
 ex = 0;
 log('ventana 3D', tam, x, y, chibi ? '(chibi)' : '');
 }

 // Normal <-> chibi: la página ya hizo su animación de salida ("¡puf!"); aquí se cambia el tamaño de la ventana
 // (manteniendo los pies en el mismo lugar) y se carga la otra página, que entra con su propio "¡puf!".
 // Al cargar la otra página se suelta todo lo de la anterior (three.js, el VRM y su memoria de video).
 function cambiarChibi(si, guardar) {
 if (!ventana || ventana.isDestroyed() || si === chibi) return;
 if (partida) salirPartida('cambio de modo'); // 12-11: primero vuelve de la partida de LoL
 const b = ventana.getBounds();
 const bx = b.x + ex, by = b.y + ex, bw = b.width - 2 * ex, bh = b.height - 2 * ex;
 chibi = si;
 cerrarMenuWin();
 const tam = TAMANOS[leerAjustes().tamano] ? leerAjustes().tamano : 'mediano';
 const [nw, nh] = tamVentana(tam);
 ex = 0;
 ventana.setBounds({ x: Math.round(bx + (bw - nw) / 2), y: Math.round(by + bh - nh), width: nw, height: nh });
 ventana.loadFile(path.join(CARPETA, paginaActual()), { query: { entrada: '1' } });
 if (guardar && !PRUEBA) {
 try { // config.json "avatar_chibi" (se guarda sin tocar lo demás)
 const cfg = leerJson(CONFIG);
 if (cfg) { cfg.avatar_chibi = si; fs.writeFileSync(CONFIG, JSON.stringify(cfg, null, 2)); }
 } catch (e) { log('no pude guardar avatar_chibi', e); }
 }
 log('modo', si ? 'chibi' : 'normal', guardar ? '(guardado)' : '');
 if (!si && SIN_GPU && !PRUEBA) { // 06-11: el 3D necesita la tarjeta de video: Claudia me reabre
 log('paso a 3D sin aceleración de video: me cierro para volver a abrir con la tarjeta de video');
 setTimeout(() => app.exit(75), 300);
 }
 }

 async function capturar(nombre, n, ms) {
 const dir = path.join(CARPETA, 'capturas');
 try { fs.mkdirSync(dir, { recursive: true }); } catch (e) { }
 for (let i = 0; i < n && ventana; i++) {
 try {
 const img = await ventana.webContents.capturePage();
 fs.writeFileSync(path.join(dir, nombre + (n > 1 ? '_' + String(i).padStart(2, '0') : '') + '.png'), img.toPNG());
 if (menuWin && !menuWin.isDestroyed() && menuWin.isVisible()) { // el menú (ventana propia) también
 const im = await menuWin.webContents.capturePage();
 fs.writeFileSync(path.join(dir, nombre + (n > 1 ? '_' + String(i).padStart(2, '0') : '') + '_menu.png'), im.toPNG());
 }
 if (escribirWin && !escribirWin.isDestroyed() && escribirWin.isVisible()) { // y el cuadro para escribir
 const ie = await escribirWin.webContents.capturePage();
 fs.writeFileSync(path.join(dir, nombre + (n > 1 ? '_' + String(i).padStart(2, '0') : '') + '_escribir.png'), ie.toPNG());
 }
 if (globo && !globo.isDestroyed() && globo.isVisible()) { // y el globo de texto
 const ig = await globo.webContents.capturePage();
 fs.writeFileSync(path.join(dir, nombre + (n > 1 ? '_' + String(i).padStart(2, '0') : '') + '_globo.png'), ig.toPNG());
 }
 } catch (e) { log('captura', e); }
 await new Promise(r => setTimeout(r, ms));
 }
 log('captura lista', nombre, n);
 }

 // Revisa la voz cada 2 s: cambia de modelo, o pasa al 2D si esa voz no tiene modelo 3D
 // (solo vuelve a leer config.json y estado.json si cambió su fecha: antes los leía cada 2 s)
 let firmaVoz = '', saliendo = false;
 app.on('before-quit', () => { saliendo = true; }); // al cerrarse no se vuelve a abrir la ventana
 function revisarVoz() {
 if (saliendo) return;
 let firma = '';
 try { firma = fs.statSync(CONFIG).mtimeMs + '|' + (fs.existsSync(ESTADO_CLAUDIA) ? fs.statSync(ESTADO_CLAUDIA).mtimeMs : 0) + '|' +
 (fs.existsSync(path.join(CARPETA, 'modelos')) ? fs.statSync(path.join(CARPETA, 'modelos')).mtimeMs : 0); } catch (e) { firma = ''; }
 if (firma && firma === firmaVoz && (modeloActual ? ventana : true)) return;
 firmaVoz = firma;
 const m = modeloDeLaVoz();
 // con config "avatar": "3d" nunca se abre el avatar 2D: si la voz no tiene modelo 3D, queda Claudia
 const cfgAvatar = leerJson(CONFIG) || {};
 const es3d = String(cfgAvatar.avatar || '').toLowerCase() === '3d';
 const quiereChibi = PRUEBA && process.env.AVATAR3D_CHIBI === '0' ? false
 : !!cfgAvatar.avatar_chibi || process.env.AVATAR3D_CHIBI === '1';
 if (!m.ruta && es3d) {
 const claudia = path.join(CARPETA, 'modelos', 'claudia.vrm');
 if (fs.existsSync(claudia)) m.ruta = claudia;
 }
 // 26-12: el modo chibi usa las imagenes PNG (chibi\claude) y NO necesita un modelo .vrm: si no hay
 // modelo 3D pero el avatar es "3d" y el chibi esta activado, se abre igual la ventana chibi.
 if (!m.ruta && es3d && quiereChibi) m.ruta = '__chibi__';
 if (m.ruta === modeloActual && (m.ruta ? ventana : true)) return;
 log('voz', m.voz, '-> modelo', m.ruta || '(no hay: avatar 2D)');
 const anterior = modeloActual;
 modeloActual = m.ruta;
 if (m.ruta) {
 ocultar2d();
 if (!ventana) crearVentana();
 else if (anterior !== m.ruta) ventana.webContents.reload();
 } else {
 if (ventana) { const v = ventana; ventana = null; v.destroy(); }
 abrir2d();
 }
 }

 // --- menú de Claudia (clic derecho): ventana propia, aparte de la de Claudia. Antes se dibujaba DENTRO de la ventana de
 // Claudia, que es chica (chibi chica: 150x165), y el menú salía cortado. Ahora mide lo que necesita, se abre junto al
 // clic y se acomoda dentro de la pantalla donde está Claudia (si aun así no cabe, tiene barra para bajar).
 // La página manda la lista ({t: texto, m: marcado, i: n.º, sigue: abre submenú}) y recibe el n.º elegido.
 let menuWin = null, menuListo = null;
 function crearMenuWin() {
 menuWin = new BrowserWindow({
 width: 220, height: 100, transparent: true, frame: false, resizable: false, hasShadow: false, skipTaskbar: true,
 alwaysOnTop: true, focusable: true, show: false, backgroundColor: '#00000000', title: 'Menú de Claudia',
 webPreferences: { preload: path.join(CARPETA, 'preload_menu.js'), contextIsolation: true, nodeIntegration: false, spellcheck: false },
 });
 menuWin.setAlwaysOnTop(true, 'pop-up-menu');
 menuWin.setMenu(null);
 menuListo = new Promise(r => menuWin.webContents.once('did-finish-load', r));
 menuWin.loadFile(path.join(CARPETA, 'menu.html'));
 menuWin.on('blur', () => cerrarMenuWin()); // clic en cualquier otra parte: se cierra
 menuWin.on('closed', () => { menuWin = null; });
 }
 function cerrarMenuWin() { if (menuWin && !menuWin.isDestroyed() && menuWin.isVisible()) menuWin.hide(); }
 async function abrirMenuWin(datos) {
 if (!ventana || ventana.isDestroyed() || !datos || !Array.isArray(datos.items)) return;
 if (!menuWin || menuWin.isDestroyed()) crearMenuWin();
 await menuListo;
 const b = ventana.getBounds();
 const px = Math.round(b.x + Number(datos.x || 0)), py = Math.round(b.y + Number(datos.y || 0)); // el clic, en la pantalla
 const d = screen.getDisplayNearestPoint({ x: px, y: py }), a = d.workArea;
 const tam = await menuWin.webContents.executeJavaScript('pintar(' + JSON.stringify(datos.items) + ',' + (a.height - 8) + ')').catch(e => { log('menu: no pude dibujarlo', e); return null; });
 if (!tam) return;
 const w = Math.min(tam.w, a.width), h = Math.min(tam.h, a.height);
 let x = px + 6, y = py - 12; // a la derecha del clic, como un menú normal de Windows
 if (x + w > a.x + a.width) x = px - w - 6; // no cabe a la derecha: a la izquierda
 if (menuWin.isVisible()) { const mb = menuWin.getBounds(); x = mb.x; y = mb.y; } // submenú / volver: no salta
 x = Math.max(a.x, Math.min(a.x + a.width - w, x));
 y = Math.max(a.y, Math.min(a.y + a.height - h, y)); // no cabe abajo: sube lo justo
 const nb = { x: Math.round(x), y: Math.round(y), width: Math.round(w), height: Math.round(h) };
 menuWin.setBounds(nb);
 if (screen.getDisplayMatching(menuWin.getBounds()).id !== d.id) menuWin.setBounds(nb); // 2.ª vez: DPI distinto
 if (!menuWin.isVisible()) { menuWin.show(); }
 menuWin.focus();
 if (PRUEBA) log('menu abierto', datos.items.length, 'opciones', JSON.stringify(menuWin.getBounds()));
 }
 // pruebas (solo con AVATAR3D_PRUEBA), sin mouse: {"accion":"prueba_menu","sub":"Pantalla"} manda a la página un
 // evento "contextmenu" sobre el cuerpo de Claudia y, con "sub", abre ese submenú; {"accion":"prueba_menu_cerrar"} lo cierra
 function probarMenu(d) {
 if (!ventana) return;
 const js = `(() => { const el = document.getElementById('img') || document.querySelector('canvas');
 const r = el.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height * 0.55;
 window.dispatchEvent(new MouseEvent('contextmenu', { clientX: x, clientY: y, bubbles: true, cancelable: true }));
 return [Math.round(x), Math.round(y)]; })()`;
 ventana.webContents.executeJavaScript(js).then(p => log('prueba_menu en', JSON.stringify(p))).catch(e => log('prueba_menu', e));
 if (d.sub) setTimeout(() => {
 if (menuWin && !menuWin.isDestroyed()) menuWin.webContents.executeJavaScript('elegirTexto(' + JSON.stringify(String(d.sub)) + ')').catch(() => { });
 }, 900);
 }

 // --- globo de diálogo: lo que dice Claudia ("Escuchando…", "Pensando…", la frase que suena) en una ventanita
 // transparente aparte, sobre la cabeza de Claudia (o a su lado si arriba no cabe); la sigue cuando se mueve
 let globo = null, globoTexto = '', globoOcultarEn = 0, globoDuoDx = 0; // globoDuoDx: px de Claudia (dúo)
 // 25-11 noche (_antes_lalapipi_4): meme agrandado: cuánto sobresale de la caja base {arriba, izq, der, n} (null = no
 // suena) y cuánto se corrió la ventana para que no se salga de la pantalla (se devuelve al terminar)
 let memeEsp = null, memeCorrido = null;
 // 26-11 (_antes_revision): fin del meme: suelta el espacio pedido y devuelve la ventana a su lugar. También si terminó
 // en plena partida de LoL (antes el aviso se ignoraba y quedaba corrida y con el globo alto) o si la página se recargó
 // a mitad del meme (la página nueva no sabe que había uno y nunca manda el fin).
 function soltarMeme(motivo) {
 memeEsp = null;
 if (!memeCorrido) return;
 const c = memeCorrido; memeCorrido = null;
 if (partida && partida.antes) { // en la partida: se corrige el lugar al que vuelve al terminar
 partida.antes = { ...partida.antes, x: partida.antes.x - c.x, y: partida.antes.y - c.y };
 } else if (ventana && !ventana.isDestroyed()) {
 const b = ventana.getBounds();
 ventana.setBounds({ x: b.x - c.x, y: b.y - c.y, width: b.width, height: b.height });
 }
 log('meme: ventana de vuelta a su lugar' + (motivo ? ' (' + motivo + ')' : ''));
 }
 // alto variable: globo.html mide el texto y el globo crece hasta GLOBO_MAX (antes era fijo y cortaba a 4 líneas)
 const GLOBO = { w: 300, h: 124 }, GLOBO_MIN = 60, GLOBO_MAX = 250;
 const GLOBO_MAX_JA = 360; // 29-10: japonés + traducción debajo (dos textos) cabe más alto
 const GLOBO_MAX_LECTURA = 440;
 const GLOBO_MAX_LISTA = 470; // 09-12: lista de más de 10 líneas (globo.html 'larga') // 12-11: + romaji y lectura en kana (líneas chicas)
 function crearGlobo() {
 globo = new BrowserWindow({
 width: GLOBO.w, height: GLOBO.h, transparent: true, frame: false, resizable: false, hasShadow: false,
 skipTaskbar: true, alwaysOnTop: !juegoExclusivo, focusable: false, show: false, backgroundColor: '#00000000',
 title: 'Globo Claudia', webPreferences: { preload: path.join(CARPETA, 'preload_idioma.js'), contextIsolation: true, nodeIntegration: false, spellcheck: false },
 });
 topmost(globo);
 globo.setIgnoreMouseEvents(true); // los clics pasan a lo que hay detrás
 globo.loadFile(path.join(CARPETA, 'globo.html'));
 globo.on('closed', () => { globo = null; globoTexto = ''; });
 }
 function ubicarGlobo() {
 if (!globo || globo.isDestroyed() || !ventana || ventana.isDestroyed()) return 'abajo';
 const b = ventana.getBounds();
 const bx = b.x + ex, by = b.y + ex, bw = b.width - 2 * ex; // tamaño "base" (sin el extra al bailar)
 const area = pantallaMiku().workArea;
 // letra a dúo ("♪[claudia] ..."): el globo va sobre Claudia; con las dos, entre ambas (chibi.js manda dónde está Claudia)
 const q = (/^♪\[(claudia|ambas)\]/.exec(globoTexto) || [])[1];
 const dx = q === 'claudia' ? globoDuoDx : q === 'ambas' ? globoDuoDx / 2 : 0;
 const sube = memeEsp ? memeEsp.arriba : 0; // 25-11 noche: el meme agrandado llega más arriba
 let x = Math.round(bx + bw / 2 + dx - GLOBO.w / 2), y = Math.round(by - sube - GLOBO.h + 22), lado = 'abajo';
 if (y < area.y) { // arriba no cabe: al costado, a la altura de la cabeza
 y = Math.round(by + 6); x = Math.round(bx + bw - 18); lado = 'izq';
 if (x + GLOBO.w > area.x + area.width) { x = Math.round(bx - GLOBO.w + 18); lado = 'der'; }
 y = Math.max(area.y, Math.min(area.y + area.height - GLOBO.h, y)); // un globo alto no sale por abajo
 }
 x = Math.max(area.x, Math.min(area.x + area.width - GLOBO.w, x));
 globo.setBounds({ x, y, width: GLOBO.w, height: GLOBO.h });
 ubicarGloboEstado();
 return lado;
 }
 // --- 2.º globo, chico (04-11, "globo_estado" de Claudia): preparando una canción Claudia puede hablar; el globo normal
 // muestra lo que dice (con japonés si corresponde) y este, la etapa ("Preparando canción… · bajando"). Va pegado al
 // globo normal: encima si este está sobre la cabeza (si no cabe, debajo); con el globo al costado, debajo de él.
 let globoEst = null, globoEstTexto = '';
 const GLOBO_EST = { w: 230, h: 40 };
 function posGloboEstado(g, e, area) { // pura: g = bounds del globo normal, e = {w,h}; la prueba la usa
 let x = Math.round(g.x + (g.width - e.w) / 2), y = g.y - e.h + 4;
 if (y < area.y) y = g.y + g.height - 2; // arriba no cabe: debajo del globo
 x = Math.max(area.x, Math.min(area.x + area.width - e.w, x));
 y = Math.max(area.y, Math.min(area.y + area.height - e.h, y));
 return { x, y, width: e.w, height: e.h };
 }
 function ubicarGloboEstado() {
 if (!globoEst || globoEst.isDestroyed() || !globoEstTexto || !globo || globo.isDestroyed()) return;
 globoEst.setBounds(posGloboEstado(globo.getBounds(), GLOBO_EST, pantallaMiku().workArea));
 }
 function ocultarGloboEstado() {
 globoEstTexto = '';
 if (globoEst && !globoEst.isDestroyed()) globoEst.hide();
 }
 function mostrarGloboEstado(texto) {
 texto = String(texto || '').trim();
 if (!texto || !globoTexto || !ventana || !ventana.isVisible()) { ocultarGloboEstado(); return; }
 if (texto === globoEstTexto) return;
 globoEstTexto = texto;
 if (!globoEst || globoEst.isDestroyed()) {
 globoEst = new BrowserWindow({
 width: GLOBO_EST.w, height: GLOBO_EST.h, transparent: true, frame: false, resizable: false, hasShadow: false,
 skipTaskbar: true, alwaysOnTop: !juegoExclusivo, focusable: false, show: false, backgroundColor: '#00000000',
 title: 'Globo Claudia estado', webPreferences: { contextIsolation: true, nodeIntegration: false, spellcheck: false },
 });
 topmost(globoEst);
 globoEst.setIgnoreMouseEvents(true);
 globoEst.loadFile(path.join(CARPETA, 'globo.html'));
 globoEst.on('closed', () => { globoEst = null; globoEstTexto = ''; });
 }
 const js = 'estilo(' + JSON.stringify(globoPj) + ');mostrar(' + JSON.stringify(texto) + ',"chico","")';
 const hacer = () => {
 if (!globoEst || globoEst.isDestroyed() || !globoEstTexto) return;
 globoEst.webContents.executeJavaScript(js).then(alto => {
 if (!globoEst || globoEst.isDestroyed() || !globoEstTexto) return;
 GLOBO_EST.h = Math.max(28, Math.min(80, Math.round(Number(alto) || 40)));
 ubicarGloboEstado();
 globoEst.showInactive(); reafirmarEncima(globoEst); // 16-11
 }).catch(() => { });
 };
 if (globoEst.webContents.isLoading()) globoEst.webContents.once('did-finish-load', hacer); else hacer();
 }
 // 05-11 (_antes_globos_overlord): estilo del globo según el PERSONAJE activo (estado_vivo "personaje"). Solo Claudia
 // y Claudia tienen el suyo (globo.html, estilo(pj) -> <html data-pj>); el resto queda con el de siempre. Sigue
 // los cambios en caliente: si cambia el personaje se aplica a los dos globos aunque el texto no cambie.
 let globoPj = '';
 const pjGlobo = p => { p = String(p || '').trim().toLowerCase(); return ['claudia', 'claudia', 'claudia', 'claude', 'claudia'].includes(p) ? p : ''; }; // 24-11: + Claudia; 25-11: + Claude; 11-12: + Claudia
 function estiloGlobo(pj) {
 pj = pjGlobo(pj);
 if (pj === globoPj) return;
 globoPj = pj;
 const js = 'estilo(' + JSON.stringify(pj) + ')';
 for (const g of [globo, globoEst]) {
 if (g && !g.isDestroyed() && !g.webContents.isLoading()) g.webContents.executeJavaScript(js).catch(() => { });
 }
 }
 // ja (29-10, "globo_ja" de Claudia): hablando en japonés, el japonés va arriba y el español (texto) debajo, en chico
 // piensa (11-11, "globo_piensa" de Claudia): pensamiento que NO se dice; globo.html lo pinta como nube
 // oido (11-11, "globo_oido" de Claudia, vista previa): lo que vas diciendo ('vivo', gris y cursiva) o lo que entendió
 // al terminar ('final', entre comillas «»)
 // lectura (12-11, "_antes_lectura_japones"): {romaji, kana, retraso} de Claudia ("globo_romaji", "globo_kana",
 // "globo_es_retraso"): líneas extra bajo el japonés y el español oculto N s o hasta un clic en el globo
 function lecturaGlobo(l) {
 l = l || {};
 const r = Number(l.retraso) || 0;
 return { romaji: String(l.romaji || '').trim(), kana: String(l.kana || '').trim(),
 retraso: r > 0 ? Math.min(60, r) : 0 };
 }
 // el globo deja pasar los clics, salvo mientras el español está oculto (un clic lo muestra); globo.html avisa con
 // el título "es-visto…" cuando ya se ve, y vuelve a dejar pasar los clics
 function globoClics(atrapar) {
 if (!globo || globo.isDestroyed()) return;
 try { globo.setIgnoreMouseEvents(!atrapar || !!partida); } catch (e) { } // 12-11: en la partida de LoL, nunca
 }
 function mostrarGlobo(texto, ja, piensa, oido, lectura) {
 texto = String(texto || '').trim();
 oido = (oido === 'vivo' || oido === 'final') ? oido : '';
 ja = (piensa || oido) ? '' : String(ja || '').trim();
 const lec = ja ? lecturaGlobo(lectura) : lecturaGlobo(null);
 if (!texto || !ventana || !ventana.isVisible()) {
 // 14-12 (_antes_gestor_20261214): una lista larga (8+ líneas, p. ej. los proyectos de "abre Claude Code de el trabajo") se queda 5 s más
 const listaLarga = (String(globoTexto).match(/\n/g) || []).length >= 7 && !/[\u0000-\u0005]/.test(globoTexto);
 if (globoTexto && !globoOcultarEn) globoOcultarEn = Date.now() + (listaLarga ? 6500 : 1500); // se queda un momento y se va
 return;
 }
 const clave = oido ? '\u0002' + oido + '\n' + texto : piensa ? '\u0001piensa\n' + texto
 : ja ? ja + '\n\u0003' + lec.romaji + '\n\u0004' + lec.kana + '\n\u0005' + lec.retraso + '\n\u0000' + texto : texto;
 if (clave === globoTexto) { globoOcultarEn = 0; return; }
 globoTexto = clave; globoOcultarEn = 0;
 if (!globo) crearGlobo();
 if (!globo._sigueTitulo) {
 globo._sigueTitulo = true;
 globo.on('page-title-updated', (e, t) => {
 e.preventDefault(); // la ventana sigue llamándose "Globo Claudia"
 if (/^es-visto/.test(String(t || ''))) globoClics(false);
 });
 }
 globoClics(!!(ja && lec.retraso));
 if (!ventana._sigueGlobo) { ventana._sigueGlobo = true; ventana.on('move', ubicarGlobo); }
 const lado = ubicarGlobo();
 const js = 'estilo(' + JSON.stringify(globoPj) + ');mostrar(' + JSON.stringify(texto) + ',' + JSON.stringify(lado) + ',' + JSON.stringify(ja) + ',' + (piensa ? 'true' : 'false') + ',' + JSON.stringify(oido) + ',' + JSON.stringify(lec) + ')';
 const hacer = () => {
 if (!globo || globo.isDestroyed()) return;
 globo.webContents.executeJavaScript(js).then(alto => { // mostrar() devuelve el alto que necesita el texto
 if (!globo || globo.isDestroyed()) return;
 const h = Math.max(GLOBO_MIN, Math.min(ja ? ((lec.romaji || lec.kana) ? GLOBO_MAX_LECTURA : GLOBO_MAX_JA) : ((String(texto || '').match(/\n/g) || []).length >= 10 ? GLOBO_MAX_LISTA : GLOBO_MAX), Math.round(Number(alto) || 124)));
 if (h !== GLOBO.h) {
 GLOBO.h = h;
 const l2 = ubicarGlobo();
 if (l2 !== lado) globo.webContents.executeJavaScript('document.body.className=' + JSON.stringify(l2)).catch(() => { });
 }
 globo.showInactive(); reafirmarEncima(globo); // 16-11: showInactive puede quitarle "siempre encima"
 }).catch(() => { globo.showInactive(); reafirmarEncima(globo); });
 };
 if (globo.webContents.isLoading()) globo.webContents.once('did-finish-load', hacer); else hacer();
 }
 // --- 12-11 (_antes_japones_extra): KANJI con el orden de trazos (kanji_dia.py de Claudia escribe
 // tmp\kanji_trazos.json {t, kanji: [{k, trazos, nums, es, kun, ro_kun}] (21-11: sin la lectura on), pj, titulo,
 // segundos, sin_principal}; desde el 21-11 Claudia lo escribe JUSTO cuando Claudia dice el kanji). Ventanita propia
 // (kanji.html), deja pasar los clics y se cierra sola a los "segundos". Lugar: ver lugarKanji (21-11).
 const KANJI_ARCH = path.join(BASE, 'tmp', 'kanji_trazos.json');
 const KANJI_W = 236, KANJI_H = 318;
 let kanjiWin = null, kanjiMt = 0, kanjiHasta = 0;
 try { kanjiMt = fs.statSync(KANJI_ARCH).mtimeMs; } catch (e) { } // uno viejo no se muestra al abrir Claudia
 // 21-11 (_antes_kanji): la ventanita va en la pantalla 2: la de Claudia si no es la principal; si Claudia está en la
 // principal, en la otra pantalla (arriba a la derecha); en la principal solo si no hay otra y NO se transmite.
 // Con Claudia oculta igual se muestra (Claudia ya dijo "míralos en la ventanita"). null = no hay dónde.
 function lugarKanji(sinPrincipal) {
 const prim = screen.getPrimaryDisplay();
 const visible = ventana && !ventana.isDestroyed() && ventana.isVisible();
 let pant = pantallaMiku();
 if (pant.id === prim.id) {
 const otra = screen.getAllDisplays().find(d => d.id !== prim.id);
 if (otra) pant = otra;
 else if (sinPrincipal) return null;
 }
 const a = pant.workArea;
 if (!visible || screen.getDisplayMatching(ventana.getBounds()).id !== pant.id) { // lejos de Claudia: arriba a la derecha
 return { pant, r: { x: a.x + a.width - KANJI_W - 16, y: a.y + 16, width: KANJI_W, height: KANJI_H } };
 }
 const b = ventana.getBounds();
 const bx = b.x + ex, by = b.y + ex, bw = b.width - 2 * ex;
 let x = Math.round(bx - KANJI_W + 10); // a la izquierda de Claudia; si no cabe, a la derecha
 if (x < a.x) x = Math.round(bx + bw - 10);
 x = Math.max(a.x, Math.min(a.x + a.width - KANJI_W, x));
 const y = Math.max(a.y, Math.min(a.y + a.height - KANJI_H, Math.round(by + 10)));
 return { pant, r: { x, y, width: KANJI_W, height: KANJI_H } };
 }
 function ocultarKanji() {
 kanjiHasta = 0;
 if (kanjiWin && !kanjiWin.isDestroyed()) {
 kanjiWin.webContents.executeJavaScript('ocultar()').catch(() => { });
 setTimeout(() => { if (kanjiWin && !kanjiWin.isDestroyed() && !kanjiHasta) kanjiWin.hide(); }, 250);
 }
 }
 function mostrarKanji(d) {
 const lugar = lugarKanji(!!d.sin_principal);
 if (!lugar || (d.sin_principal && lugar.pant.id === screen.getPrimaryDisplay().id)) {
 log('kanji: no lo muestro (transmitiendo y no hay otra pantalla que la principal)'); return;
 }
 const { pant, r } = lugar;
 if (!kanjiWin || kanjiWin.isDestroyed()) {
 kanjiWin = new BrowserWindow({
 x: r.x, y: r.y, width: KANJI_W, height: KANJI_H, transparent: true, frame: false, resizable: false,
 hasShadow: false, skipTaskbar: true, alwaysOnTop: !juegoExclusivo, focusable: false, show: false,
 backgroundColor: '#00000000', title: 'Kanji Claudia',
 webPreferences: { preload: path.join(CARPETA, 'preload_idioma.js'), contextIsolation: true, nodeIntegration: false, spellcheck: false },
 });
 topmost(kanjiWin);
 kanjiWin.setIgnoreMouseEvents(true);
 kanjiWin.loadFile(path.join(CARPETA, 'kanji.html'));
 kanjiWin.on('closed', () => { kanjiWin = null; });
 } else kanjiWin.setBounds(r);
 const datos = { kanji: d.kanji || [], pj: pjGlobo(d.pj), titulo: String(d.titulo || 'Orden de trazos') };
 const hacer = () => {
 if (!kanjiWin || kanjiWin.isDestroyed()) return;
 if (screen.getDisplayMatching(kanjiWin.getBounds()).id !== pant.id) kanjiWin.setBounds(r); // DPI distinto
 kanjiWin.showInactive(); reafirmarEncima(kanjiWin); // 16-11
 kanjiWin.webContents.executeJavaScript('mostrar(' + JSON.stringify(datos) + ')').catch(() => { });
 kanjiHasta = Date.now() + Math.max(8, Math.min(60, Number(d.segundos) || 20)) * 1000;
 log('kanji mostrado', (datos.kanji || []).map(k => k.k).join(''), JSON.stringify(kanjiWin.getBounds()));
 };
 if (kanjiWin.webContents.isLoading()) kanjiWin.webContents.once('did-finish-load', hacer); else hacer();
 }
 setInterval(() => {
 if (kanjiHasta && Date.now() > kanjiHasta) ocultarKanji();
 let mt = 0;
 try { mt = fs.statSync(KANJI_ARCH).mtimeMs; } catch (e) { return; }
 if (mt === kanjiMt) return;
 kanjiMt = mt;
 try {
 const d = JSON.parse(fs.readFileSync(KANJI_ARCH, 'utf8'));
 if (d && Array.isArray(d.kanji) && d.kanji.length && Date.now() / 1000 - Number(d.t || 0) < 30) mostrarKanji(d);
 } catch (e) { log('kanji: no pude leer ' + KANJI_ARCH + ' (' + e.message + ')'); }
 }, 700);

 // --- "Escribirle a Claudia" (26-10): cuadro de texto en su propia ventana, junto a Claudia y en su misma pantalla.
 // Se abre desde el menú de Claudia, desde Claudia ({"accion":"escribir"}: ícono del reloj, Ctrl+Alt+K). Lo escrito va a
 // Claudia firmado (CLAVE_TEXTO) por tmp\orden_claudia.json como {"accion":"texto"}; solo se acepta de ESTA ventana.
 const ESCRIBIR_W = 340, ESCRIBIR_MAX_H = 260, TEXTO_MAX = 2000;
 let escribirWin = null, escribirListo = null, escribirH = 150, nTexto = 0;
 function crearEscribirWin() {
 escribirWin = new BrowserWindow({
 width: ESCRIBIR_W, height: escribirH, transparent: true, frame: false, resizable: false, hasShadow: false,
 skipTaskbar: true, alwaysOnTop: true, focusable: true, show: false, backgroundColor: '#00000000',
 title: 'Escribirle a Claudia',
 webPreferences: { preload: path.join(CARPETA, 'preload_escribir.js'), contextIsolation: true, nodeIntegration: false, spellcheck: false },
 });
 escribirWin.setAlwaysOnTop(true, 'floating');
 escribirWin.setMenu(null);
 escribirListo = new Promise(r => escribirWin.webContents.once('did-finish-load', r));
 escribirWin.loadFile(path.join(CARPETA, 'escribir.html'));
 escribirWin.on('closed', () => { escribirWin = null; });
 }
 // 28-10: pegado a Claudia y en SU pantalla, sin taparla: a su lado (derecha; si no cabe, izquierda) a la altura de los
 // pies; si Claudia está arriba (el globo va a su costado) primero debajo de ella. Lo llama el 'move'/'resize' de la
 // ventana de Claudia mientras el cuadro está abierto (ver crearVentana), así la sigue al caminar, arrastrarla o cambiar
 // de pantalla. Solo se mueve si cambió la posición (sin parpadeos).
 function ubicarEscribir() {
 if (!escribirWin || escribirWin.isDestroyed()) return;
 const w = ESCRIBIR_W, h = escribirH, M = 4;
 const b = ventana && !ventana.isDestroyed() && ventana.isVisible() ? ventana.getBounds() : null;
 let x, y, area;
 if (b) {
 const bx = b.x + ex, by = b.y + ex, bw = b.width - 2 * ex, bh = b.height - 2 * ex; // sin el extra al bailar
 area = screen.getDisplayNearestPoint({ x: Math.round(bx + bw / 2), y: Math.round(by + bh / 2) }).workArea;
 const pies = by + bh - 6;
 const op = {
 der: [bx + bw + M, pies - h], izq: [bx - w - M, pies - h],
 abajo: [bx + bw / 2 - w / 2, by + bh + M], arriba: [bx + bw / 2 - w / 2, by - h - M],
 };
 // a un lado basta que quepa a lo ancho (lo alto se acomoda); arriba/abajo, que quepa a lo alto
 const cabe = k => k === 'der' || k === 'izq' ? op[k][0] >= area.x && op[k][0] + w <= area.x + area.width
 : op[k][1] >= area.y && op[k][1] + h <= area.y + area.height;
 const globoAlLado = by - GLOBO.h + 22 < area.y;
 const orden = globoAlLado ? ['abajo', 'der', 'izq', 'arriba'] : ['der', 'izq', 'arriba', 'abajo'];
 [x, y] = op[orden.find(cabe) || orden[0]];
 } else { area = pantallaMiku().workArea; x = area.x + area.width - w - 24; y = area.y + area.height - h - 24; }
 x = Math.max(area.x, Math.min(area.x + area.width - w, x));
 y = Math.max(area.y, Math.min(area.y + area.height - h, y));
 const nb = { x: Math.round(x), y: Math.round(y), width: w, height: Math.round(h) };
 const ab = escribirWin.getBounds();
 if (ab.x === nb.x && ab.y === nb.y && ab.width === nb.width && ab.height === nb.height) return;
 escribirWin.setBounds(nb);
 if (escribirWin.getBounds().width !== w) escribirWin.setBounds(nb); // 2.ª vez: DPI distinto entre pantallas
 }
 async function abrirEscribir() {
 if (!escribirWin || escribirWin.isDestroyed()) crearEscribirWin();
 await escribirListo;
 ubicarEscribir(); // siempre junto a Claudia (28-10)
 if (PRUEBA && process.env.AVATAR3D_SIN_FOCO === '1') { // pruebas: no roba el foco
 escribirWin.showInactive();
 setTimeout(() => { if (escribirWin && !escribirWin.isDestroyed()) { escribirWin.setAlwaysOnTop(false); escribirWin.setAlwaysOnTop(true, 'floating'); escribirWin.moveTop(); } }, 200); // showInactive le quita "siempre encima"
 } else { escribirWin.show(); escribirWin.focus(); }
 escribirWin.webContents.send('foco');
 log('cuadro para escribir abierto', JSON.stringify(escribirWin.getBounds()));
 }
 function cerrarEscribir() { if (escribirWin && !escribirWin.isDestroyed()) escribirWin.hide(); }

 // --- Recuadro de historial (11-11, "_antes_historial_20261111"): historial.html (+preload_historial.js) muestra
 // memoria\historial_chat.jsonl (lo escribe historial_chat.py desde Claudia). Lo abre Claudia ({"accion":"historial",
 // "sin_principal": true|false}: voz, menú del ícono, menú de Claudia) y lo cierra {"accion":"historial_cerrar"}, la × o
 // Esc. Va en la pantalla de Claudia si NO es la principal; si no, en la otra pantalla; con "sin_principal" (modo
 // transmisión) nunca en la principal (si no hay otra, no se abre). Se muestra sin quitar el foco (showInactive);
 // mientras está visible relee el archivo cada 1 s (solo si cambió) y manda los mensajes nuevos. Posición y tamaño
 // quedan en ajustes.json "historial" (si siguen en esa pantalla); "historial_fijado" = siempre encima (true).
 const HISTORIAL_ARCH = path.join(BASE, 'memoria', 'historial_chat.jsonl');
 const HIST_W = 400, HIST_MAX = 300, HIST_LEER = 384 * 1024;
 let historialWin = null, historialListo = null, histFirma = '', histUltimoN = 0, histPj = '', histGuardar = 0;
 function leerColaHistorial(ruta) {
 let fd = null;
 try {
 fd = fs.openSync(ruta, 'r');
 const tam = fs.fstatSync(fd).size, desde = Math.max(0, tam - HIST_LEER);
 const buf = Buffer.alloc(tam - desde);
 fs.readSync(fd, buf, 0, buf.length, desde);
 let lineas = buf.toString('utf8').split('\n');
 if (desde > 0) lineas = lineas.slice(1); // la primera puede venir cortada
 const salida = [];
 for (const l of lineas) {
 if (!l.trim()) continue;
 try { const d = JSON.parse(l); if (d && ['tu', 'claudia', 'aviso'].includes(d.rol)) salida.push(d); } catch (e) { }
 }
 return salida;
 } catch (e) { return []; } finally { if (fd !== null) try { fs.closeSync(fd); } catch (e) { } }
 }
 function leerHistorial() {
 let lista = leerColaHistorial(HISTORIAL_ARCH);
 if (lista.length < HIST_MAX) lista = leerColaHistorial(HISTORIAL_ARCH + '.1').concat(lista);
 return lista.slice(-HIST_MAX);
 }
 function pantallaHistorial(sinPrincipal) {
 const prim = screen.getPrimaryDisplay(), m = pantallaMiku();
 if (m.id !== prim.id) return m;
 const otra = screen.getAllDisplays().find(d => d.id !== prim.id);
 return otra || (sinPrincipal ? null : prim);
 }
 function lugarHistorial(d) {
 const a = d.workArea;
 const g = leerAjustes().historial;
 if (g && typeof g.x === 'number' && typeof g.width === 'number') { // donde lo dejó el usuario
 const r = { x: Math.round(g.x), y: Math.round(g.y), width: Math.round(g.width), height: Math.round(g.height) };
 // Con una sola pantalla, getDisplayMatching la devuelve aunque r quede fuera: además debe verse.
 const seVe = r.x + r.width - 80 > a.x && r.x + 80 < a.x + a.width && r.y >= a.y - 10 && r.y + 60 < a.y + a.height;
 if (seVe && screen.getDisplayMatching(r).id === d.id) return r;
 }
 const w = Math.min(HIST_W, a.width - 20), h = Math.min(640, a.height - 40);
 let derecha = true; // al lado contrario de Claudia, para no taparla
 const b = ventana && !ventana.isDestroyed() && ventana.isVisible() ? ventana.getBounds() : null;
 if (b) {
 const cx = b.x + b.width / 2;
 if (cx >= a.x && cx <= a.x + a.width && cx > a.x + a.width / 2) derecha = false;
 }
 return { x: Math.round(derecha ? a.x + a.width - w - 16 : a.x + 16), y: Math.round(a.y + 16), width: w, height: h };
 }
 function crearHistorialWin(r) {
 const fijado = leerAjustes().historial_fijado !== false;
 historialWin = new BrowserWindow({
 x: r.x, y: r.y, width: r.width, height: r.height, minWidth: 280, minHeight: 220,
 frame: false, resizable: true, skipTaskbar: true, alwaysOnTop: fijado, focusable: true, show: false,
 backgroundColor: '#0e1a1f', title: 'Historial con Claudia',
 webPreferences: { preload: path.join(CARPETA, 'preload_historial.js'), contextIsolation: true, nodeIntegration: false, spellcheck: false },
 });
 if (fijado) historialWin.setAlwaysOnTop(true, 'floating');
 historialWin.setMenu(null);
 historialWin.webContents.setWindowOpenHandler(() => ({ action: 'deny' })); // nada de ventanas nuevas
 historialWin.webContents.on('will-navigate', e => e.preventDefault()); // ni salir de la página
 historialListo = new Promise(res => historialWin.webContents.once('did-finish-load', res));
 historialWin.loadFile(path.join(CARPETA, 'historial.html'));
 const recordar = () => { // guarda dónde lo dejó (al moverlo o agrandarlo)
 clearTimeout(histGuardar);
 histGuardar = setTimeout(() => {
 if (historialWin && !historialWin.isDestroyed() && historialWin.isVisible()) guardarAjustes({ historial: historialWin.getBounds() });
 }, 800);
 };
 historialWin.on('moved', recordar);
 historialWin.on('resized', recordar);
 historialWin.on('closed', () => { historialWin = null; });
 }
 function enviarHistorial(todo) {
 if (!historialWin || historialWin.isDestroyed()) return;
 let lista = leerHistorial();
 if (!todo) lista = lista.filter(d => Number(d.n || 0) > histUltimoN);
 if (lista.length) histUltimoN = Math.max(histUltimoN, ...lista.map(d => Number(d.n || 0)));
 if (todo || lista.length) historialWin.webContents.send('mensajes', lista, !!todo);
 }
 function pjHistorial(pj) {
 pj = String(pj || 'claudia').trim().toLowerCase();
 if (pj === histPj) return;
 histPj = pj;
 if (historialWin && !historialWin.isDestroyed()) historialWin.webContents.send('personaje', pj);
 }
 async function abrirHistorial(sinPrincipal) {
 const d = pantallaHistorial(!!sinPrincipal);
 if (!d) { log('historial: no lo abro (transmitiendo y solo hay pantalla principal)'); return; }
 const r = lugarHistorial(d);
 if (!historialWin || historialWin.isDestroyed()) crearHistorialWin(r);
 else if (screen.getDisplayMatching(historialWin.getBounds()).id !== d.id) historialWin.setBounds(r);
 await historialListo;
 if (!historialWin || historialWin.isDestroyed()) return;
 const fijado = leerAjustes().historial_fijado !== false;
 historialWin.webContents.send('personaje', histPj || 'claudia');
 historialWin.webContents.send('fijado', fijado);
 histUltimoN = 0; histFirma = '';
 enviarHistorial(true);
 historialWin.showInactive(); // sin quitarle el foco a lo que estés usando
 if (fijado) setTimeout(() => { if (historialWin && !historialWin.isDestroyed()) { historialWin.setAlwaysOnTop(true, 'floating'); historialWin.moveTop(); } }, 200);
 else historialWin.moveTop();
 log('historial abierto', JSON.stringify(historialWin.getBounds()), 'pantalla', d.id);
 }
 function cerrarHistorial() { if (historialWin && !historialWin.isDestroyed()) { historialWin.hide(); log('historial cerrado'); } }
 function revisarHistorial() {
 if (!historialWin || historialWin.isDestroyed() || !historialWin.isVisible()) return;
 let firma = '';
 try { const s = fs.statSync(HISTORIAL_ARCH); firma = s.mtimeMs + ':' + s.size; } catch (e) { firma = 'no'; }
 if (firma === histFirma) return;
 histFirma = firma;
 enviarHistorial(false);
 }

 // --- 19-11 (idea 20, "_antes_semana_calendario_20261119"): CALENDARIO del PC, como Google Calendar (calendario.html +
 // preload_calendario.js), ventana propia como el historial. Claudia la abre ({"accion":"calendario","sin_principal"}:
 // voz "muestra mi calendario", menú de Claudia, Configuración) y la cierra ({"accion":"calendario_cerrar"}, × o Esc).
 // Datos: "venv\Scripts\python.exe semana.py calendario DESDE HASTA" = lo mismo que GET /calendario del celular (local,
 // 0 tokens; el Google Calendar solo se LEE). Marcar/mover tareas SUGERIDAS: "semana.py marcar|mover". Transmitiendo
 // nunca en la pantalla principal. Posición en ajustes.json "calendario"; "calendario_fijado" = siempre encima (true).
 const PY_VENV = path.join(BASE, 'venv', 'Scripts', 'python.exe'), SEMANA_PY = path.join(BASE, 'semana.py');
 const CAL_TAREAS = path.join(BASE, 'memoria', 'semana_tareas.json');
 let calWin = null, calListo = null, calGuardar = 0, calFirma = '';
 function semanaCli(args, tope, script) {
 return new Promise(res => {
 const env = Object.assign({}, process.env, { PYTHONIOENCODING: 'utf-8', TMP: path.join(BASE, 'tmp'), TEMP: path.join(BASE, 'tmp') });
 execFile(PY_VENV, ['-X', 'utf8', script || SEMANA_PY].concat(args), { cwd: BASE, windowsHide: true, timeout: tope || 60000, maxBuffer: 16 * 1024 * 1024, env },
 (err, salida) => {
 let d = null;
 try { d = JSON.parse(String(salida || '')); } catch (e) { d = null; }
 if (!d) log('calendario: semana.py no respondió bien', err ? String(err.message || err).slice(0, 160) : '');
 res(d || { ok: false, error: 'No pude leer el calendario en este momento.' });
 });
 });
 }
 function lugarCalendario(d) {
 const a = d.workArea, g = leerAjustes().calendario;
 if (g && typeof g.x === 'number' && typeof g.width === 'number') {
 const r = { x: Math.round(g.x), y: Math.round(g.y), width: Math.round(g.width), height: Math.round(g.height) };
 if (screen.getDisplayMatching(r).id === d.id) return r;
 }
 const w = Math.min(1180, a.width - 40), h = Math.min(780, a.height - 40);
 return { x: Math.round(a.x + (a.width - w) / 2), y: Math.round(a.y + (a.height - h) / 2), width: w, height: h };
 }
 function crearCalendarioWin(r) {
 const fijado = leerAjustes().calendario_fijado !== false;
 calWin = new BrowserWindow({
 x: r.x, y: r.y, width: r.width, height: r.height, minWidth: 520, minHeight: 360,
 frame: false, resizable: true, skipTaskbar: true, alwaysOnTop: fijado, focusable: true, show: false,
 backgroundColor: '#0e1a1f', title: 'Calendario de Claudia',
 webPreferences: { preload: path.join(CARPETA, 'preload_calendario.js'), contextIsolation: true, nodeIntegration: false, spellcheck: false },
 });
 if (fijado) calWin.setAlwaysOnTop(true, 'floating');
 calWin.setMenu(null);
 calWin.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
 calWin.webContents.on('will-navigate', e => e.preventDefault());
 calListo = new Promise(res => calWin.webContents.once('did-finish-load', res));
 calWin.loadFile(path.join(CARPETA, 'calendario.html'));
 const recordar = () => {
 clearTimeout(calGuardar);
 calGuardar = setTimeout(() => { if (calWin && !calWin.isDestroyed() && calWin.isVisible()) guardarAjustes({ calendario: calWin.getBounds() }); }, 800);
 };
 calWin.on('moved', recordar);
 calWin.on('resized', recordar);
 calWin.on('closed', () => { calWin = null; });
 }
 async function abrirCalendarioPc(sinPrincipal, fecha) {
 const d = pantallaHistorial(!!sinPrincipal); // misma regla que el historial (nunca la principal transmitiendo)
 if (!d) { log('calendario: no lo abro (transmitiendo y solo hay pantalla principal)'); return; }
 const r = lugarCalendario(d);
 if (!calWin || calWin.isDestroyed()) crearCalendarioWin(r);
 else if (screen.getDisplayMatching(calWin.getBounds()).id !== d.id) calWin.setBounds(r);
 await calListo;
 if (!calWin || calWin.isDestroyed()) return;
 const fijado = leerAjustes().calendario_fijado !== false;
 calWin.webContents.send('calFijado', fijado);
 if (calWin.isVisible()) calWin.webContents.send('calRecargar');
 if (fecha && /^\d{4}-\d{2}-\d{2}$/.test(String(fecha))) calWin.webContents.send('calIr', String(fecha));
 calWin.showInactive();
 if (fijado) setTimeout(() => { if (calWin && !calWin.isDestroyed()) { calWin.setAlwaysOnTop(true, 'floating'); calWin.moveTop(); } }, 200);
 else calWin.moveTop();
 log('calendario abierto', JSON.stringify(calWin.getBounds()), 'pantalla', d.id);
 }
 function cerrarCalendarioPc() { if (calWin && !calWin.isDestroyed()) { calWin.hide(); log('calendario cerrado'); } }
 function revisarCalendarioPc() { // tarea marcada en el celular: se repinta sola
 if (!calWin || calWin.isDestroyed() || !calWin.isVisible()) return;
 let firma = '';
 try { const s = fs.statSync(CAL_TAREAS); firma = s.mtimeMs + ':' + s.size; } catch (e) { firma = 'no'; }
 if (calFirma && firma !== calFirma) calWin.webContents.send('calRecargar');
 calFirma = firma;
 }
 const delCalendario = e => calWin && !calWin.isDestroyed() && e.sender === calWin.webContents;
 const FECHA_RX = /^\d{4}-\d{2}-\d{2}$/, TAREA_RX = /^[tp]_[0-9a-f]{10}$/;
 ipcMain.handle('calPedir', (e, desde, hasta, forzar) => {
 if (!delCalendario(e)) return { ok: false, error: 'No permitido.' };
 if (!FECHA_RX.test(String(desde)) || !FECHA_RX.test(String(hasta))) return { ok: false, error: 'Fechas no válidas.' };
 return semanaCli(['calendario', String(desde), String(hasta)].concat(forzar ? ['--forzar'] : []));
 });
 ipcMain.handle('calMarcar', (e, id, hecha, fecha) => {
 if (!delCalendario(e) || !TAREA_RX.test(String(id))) return { ok: false, error: 'Tarea no válida.' };
 calFirma = '';
 return semanaCli(['marcar', String(id), hecha ? 'true' : 'false', FECHA_RX.test(String(fecha)) ? String(fecha) : ''], 20000);
 });
 ipcMain.handle('calMover', (e, id, fecha) => {
 if (!delCalendario(e) || !/^t_[0-9a-f]{10}$/.test(String(id)) || !FECHA_RX.test(String(fecha))) return { ok: false, error: 'Solo se mueven tareas de Claudia.' };
 calFirma = '';
 return semanaCli(['mover', String(id), String(fecha)], 20000);
 });
 // 20-11 (_antes_calendario_resumen_20261120): clic en una reunión = "de qué se va a hablar" (reunion_resumen.py: local,
 // 0 tokens). "Preparar con más detalle" = preparar_reunion (1 Haiku, solo lectura, caché del día y tope diario); una
 // sola preparación a la vez. La página solo manda fecha + id de la reunión (r_ + 10 hex); nada más.
 const RESUMEN_PY = path.join(BASE, 'reunion_resumen.py'), REU_RX = /^r_[0-9a-f]{10}$/;
 let calPreparando = '';
 ipcMain.handle('calReunion', (e, fecha, id) => {
 if (!delCalendario(e) || !FECHA_RX.test(String(fecha)) || !REU_RX.test(String(id))) return { ok: false, error: 'Reunión no válida.' };
 return semanaCli(['resumen', String(fecha), String(id)], 60000, RESUMEN_PY);
 });
 ipcMain.handle('calReunionDetalle', async (e, fecha, id) => {
 if (!delCalendario(e) || !FECHA_RX.test(String(fecha)) || !REU_RX.test(String(id))) return { ok: false, error: 'Reunión no válida.' };
 if (calPreparando) return { ok: false, error: 'Ya estoy preparando otra reunión; espera un poquito.' };
 calPreparando = String(id);
 log('calendario: preparo con detalle la reunión', calPreparando);
 try { return await semanaCli(['detalle', String(fecha), String(id)], 300000, RESUMEN_PY); }
 finally { calPreparando = ''; }
 });
 // 21-11 (_antes_consola_calendario_20261121): CONSOLA del calendario ("💬 Pregúntale a Claudia"). La página manda la
 // pregunta + el rango visible + lo seleccionado (tipo/id/fecha) + las últimas 3 preguntas de esa sesión; aquí se
 // revisa todo y se pasa por stdin a calendario_consola.py (local primero, 0 tokens; si no, 1 claude -p por el mismo
 // camino de Claudia: Haiku, guardia, sin herramientas, tope diario). Una pregunta a la vez.
 const CONSOLA_PY = path.join(BASE, 'calendario_consola.py');
 let calConsolaOcupada = false;
 function consolaCli(pedido) {
 return new Promise(res => {
 const env = Object.assign({}, process.env, { PYTHONIOENCODING: 'utf-8', TMP: path.join(BASE, 'tmp'), TEMP: path.join(BASE, 'tmp') });
 let hijo = null;
 try {
 hijo = execFile(PY_VENV, ['-X', 'utf8', CONSOLA_PY, 'preguntar'], { cwd: BASE, windowsHide: true, timeout: 180000, maxBuffer: 4 * 1024 * 1024, env },
 (err, salida) => {
 let d = null;
 try { d = JSON.parse(String(salida || '')); } catch (e) { d = null; }
 if (!d) log('calendario consola: no respondió bien', err ? String(err.message || err).slice(0, 160) : '');
 res(d || { ok: false, error: 'No pude responder en este momento.' });
 });
 hijo.stdin.on('error', () => { });
 hijo.stdin.end(JSON.stringify(pedido));
 } catch (e) { log('calendario consola', e); res({ ok: false, error: 'No pude responder en este momento.' }); }
 });
 }
 ipcMain.handle('calConsola', async (e, p) => {
 if (!delCalendario(e) || !p || typeof p !== 'object') return { ok: false, error: 'No permitido.' };
 const pregunta = String(p.pregunta || '').replace(/\s+/g, ' ').trim().slice(0, 500);
 if (!pregunta) return { ok: false, error: 'Escribe una pregunta.' };
 if (!FECHA_RX.test(String(p.desde)) || !FECHA_RX.test(String(p.hasta))) return { ok: false, error: 'Fechas no válidas.' };
 const s = p.sel && typeof p.sel === 'object' ? p.sel : null;
 const sel = s && /^[a-z]_[0-9a-f]{10}$/.test(String(s.id)) ? { id: String(s.id), tipo: String(s.tipo || '').slice(0, 20),
 fecha: FECHA_RX.test(String(s.fecha)) ? String(s.fecha) : '' } : null;
 const historial = (Array.isArray(p.historial) ? p.historial : []).slice(-3)
 .map(h => ({ p: String((h && h.p) || '').slice(0, 300), r: String((h && h.r) || '').slice(0, 600) }));
 if (calConsolaOcupada) return { ok: false, error: 'Estoy respondiendo la pregunta anterior; espera un poquito.' };
 calConsolaOcupada = true;
 try {
 const r = await consolaCli({ pregunta, desde: String(p.desde), hasta: String(p.hasta), sel, historial });
 log('calendario consola:', r && r.ok ? (r.local ? 'respondí local (0 tokens)' : 'respondí con ' + r.modelo + (r.usados ? ' (' + r.usados + '/' + r.tope + ' hoy)' : '')) : 'error', r && r.tokens ? r.tokens : '');
 return r;
 } finally { calConsolaOcupada = false; }
 });
 ipcMain.on('calCerrar', (e) => { if (delCalendario(e)) cerrarCalendarioPc(); });
 ipcMain.on('calFijar', (e, si) => {
 if (!delCalendario(e)) return;
 si = !!si;
 guardarAjustes({ calendario_fijado: si });
 if (si) calWin.setAlwaysOnTop(true, 'floating'); else calWin.setAlwaysOnTop(false);
 calWin.webContents.send('calFijado', si);
 });
 ipcMain.on('calEnlace', (e, url) => {
 if (!delCalendario(e)) return;
 let u = null;
 try { u = new URL(String(url || '')); } catch (err) { }
 if (!u || !['http:', 'https:'].includes(u.protocol)) { log('calendario: enlace rechazado'); return; }
 shell.openExternal(cuentaTrabajo(u).href).catch(err => log('calendario enlace', err));
 log('calendario: abrí un enlace (' + u.hostname + ')');
 });
 setInterval(revisarCalendarioPc, 2000);

 function revisarGlobo() {
 if (globo && globoOcultarEn && Date.now() > globoOcultarEn) {
 globoOcultarEn = 0; globoTexto = '';
 if (!globo.isDestroyed()) { globo.hide(); globoClics(false); } // 12-11: vuelve a dejar pasar clics
 ocultarGloboEstado();
 }
 }

 // 12-11 (_antes_miku_lol): entrar/salir de la partida de LoL (las usa revisarPartidaLol en whenReady y cambiarChibi)
 function ponerEncima() {
 if (juegoExclusivo) return; // 18-11: LoL en exclusiva = nada de "siempre encima"
 for (const v of [ventana, globo, globoEst]) { // en este orden: el último queda arriba (globos sobre Claudia)
 if (v && !v.isDestroyed()) { try { v.setAlwaysOnTop(true, nivelEncima()); } catch (e) { } }
 }
 }
 // 16-11 (_antes_encima): Claudia y el globo quedaban DETRÁS de Brave y otras ventanas. El nivel "siempre encima" se
 // pedía una sola vez al crear las ventanas y nunca más: showInactive() (cada globo nuevo, "Mostrar a Claudia") y los
 // cambios de pantalla de Windows (pantalla que se apaga/prende, ver avatar3d.log "pantallas ...") pueden quitarlo,
 // y nada lo devolvía (solo la partida de LoL lo reafirmaba). Ahora se vuelve a pedir tras cada showInactive, tras
 // cada cambio de pantalla y cada 20 s (sin robar el foco: SetWindowPos con SWP_NOACTIVATE). El globo, después de Claudia.
 function reafirmarEncima(v) {
 if (!v || v.isDestroyed() || juegoExclusivo) return; // 18-11: LoL en exclusiva = no
 try { v.setAlwaysOnTop(true, nivelEncima()); } catch (e) { }
 }
 // 18-11 (_antes_lol_exclusivo): entra/sale del modo "LoL exclusivo" (sin "siempre encima" en ninguna ventana)
 function ponerExclusivo(si) {
 if (si === juegoExclusivo) return;
 juegoExclusivo = si;
 if (si) {
 for (const v of [ventana, globo, globoEst, kanjiWin]) { if (v && !v.isDestroyed()) { try { v.setAlwaysOnTop(false); } catch (e) { } } }
 log('LoL exclusivo: dejo de ponerme encima (para no minimizar el juego)');
 } else {
 ponerEncima();
 log('LoL exclusivo terminado: vuelvo a ponerme encima');
 }
 }
 function entrarPartida(lugar, clave, modo) {
 const nuevo = !partida;
 if (nuevo) {
 const b = ventana.getBounds();
 partida = { antes: { x: b.x + ex, y: b.y + ex, width: b.width - 2 * ex, height: b.height - 2 * ex }, disp: 0, clave: '', t: 0 };
 cerrarMenuWin();
 try { ventana.setFocusable(false); } catch (e) { }
 ventana.setIgnoreMouseEvents(true); // clics y mouse van al juego
 ratonIgnorado = true;
 log('partida de LoL: me pongo arriba a la derecha', JSON.stringify(lugar), 'modo de video:', modo,
 modo === 'exclusiva' ? '(pantalla completa EXCLUSIVA: no puedo quedar encima; usa "Sin bordes" en el LoL)' : '');
 }
 partida.disp = screen.getDisplayMatching(lugar).id;
 partida.clave = clave; partida.t = Date.now();
 ex = 0;
 ventana.setBounds(lugar);
 if (screen.getDisplayMatching(ventana.getBounds()).id !== partida.disp) ventana.setBounds(lugar); // 2.ª vez: DPI distinto
 ponerEncima();
 enviar('redimensionado', { w: lugar.width, h: lugar.height });
 if (nuevo) enviar('orden', { accion: 'partida_lol', si: true });
 if (globoTexto) ubicarGlobo();
 }
 function salirPartida(motivo) {
 if (!partida) return;
 const a = partida.antes;
 partida = null;
 if (!ventana || ventana.isDestroyed()) return;
 ex = 0;
 try { ventana.setFocusable(true); } catch (e) { }
 ventana.setIgnoreMouseEvents(true); // como siempre: la página vuelve a atrapar al pasar sobre ella
 ratonIgnorado = true; // 30-11: SIN forward (gancho global); el sondeo 'raton_sobre' avisa
 ventana.setBounds(a);
 if (screen.getDisplayMatching(ventana.getBounds()).id !== screen.getDisplayMatching(a).id) ventana.setBounds(a);
 ponerEncima(); // vuelve al nivel de siempre ('pop-up-menu')
 enviar('redimensionado', { w: a.width, h: a.height });
 enviar('orden', { accion: 'partida_lol', si: false });
 log('partida de LoL: vuelvo a mi lugar (' + motivo + ')', JSON.stringify(a));
 if (globoTexto) ubicarGlobo();
 setTimeout(() => asegurarPantalla('fin de la partida de LoL'), 500);
 }
 // 19-11 (_antes_pantalla_apagada): "apago la pantalla donde está Claudia y se queda ahí". Al apagar un monitor Windows
 // lo saca de la lista y MINIMIZA las ventanas que tenía (ajuste de Windows 11 "Minimizar ventanas al desconectar un
 // monitor"): Claudia queda invisible en -32000 hasta que se prende, y en el modo "ambas" nadie la movía. La decisión
 // está en pantalla_apagada.js (pura, con prueba); aquí se mira cada 3 s y tras cada cambio de pantalla: si quedó
 // minimizada o fuera de toda pantalla, pasa a otra encendida (transmitiendo nunca a la principal; si no hay otra, se
 // queda) con sus ventanas abiertas; cuando su pantalla vuelve (y deja de parpadear), vuelve a su lugar si sigue
 // donde la dejé. Todo en memoria; avatar3d.log "pantalla apagada: ...".
 const PA = require('./pantalla_apagada');
 const TRANSMISION = path.join(BASE, 'tmp', 'transmision_estado.json');
 let paUltima = null, paFuera = null, paEvento = 0, paTrans = { t: 0, v: false };
 function transmitiendo() { // modo transmisión de Claudia (transmision.py, vale 90 s)
 const ahora = Date.now();
 if (ahora - paTrans.t < 2000) return paTrans.v;
 const d = leerJson(TRANSMISION) || {};
 paTrans = { t: ahora, v: !!d.activo && ahora / 1000 - Number(d.t || 0) < 90 };
 return paTrans.v;
 }
 // 28-11 (_antes_minimizada): con UNA sola pantalla ("solo pantalla 1", se desconecta la otra) Claudia desaparecía:
 // Windows la MINIMIZA y, como Electron en Windows dice isVisible() = false si está minimizada, se tomaba como
 // "oculta a propósito" y nadie la traía (sin barra de tareas el usuario tampoco podía). Ahora cada ventana anota
 // si la escondió Claudia con hide() (__oculta); show()/showInactive() lo borran. Minimizada sin hide() = Windows.
 app.on('browser-window-created', (ev, w) => {
 try { if (invisibleCapturas) w.setContentProtection(true); } catch (e) { } // 03-12: ventanas nuevas también
 try {
 w.__oculta = false;
 for (const m of ['hide', 'show', 'showInactive']) {
 const orig = w[m].bind(w);
 w[m] = (...a) => { w.__oculta = m === 'hide'; return orig(...a); };
 }
 } catch (e) { log('no pude marcar la ventana (oculta/minimizada)', e && e.message); }
 });
 const puestaWin = (w) => !!w && !w.isDestroyed() && PA.puesta({ visible: w.isVisible(), minimizada: w.isMinimized(), ocultaAProposito: !!w.__oculta });
 function pantallasPA() {
 const prim = screen.getPrimaryDisplay();
 return screen.getAllDisplays().map(d => ({ id: d.id, label: d.label || '', principal: d.id === prim.id, bounds: d.bounds, real: d }));
 }
 // Las ventanas de Claudia que quedaron minimizadas o fuera de toda pantalla pasan a la pantalla d.
 function rescatarAuxiliares(d, pantallas) {
 const a = d.workArea;
 for (const [w, nombre] of [[historialWin, 'historial'], [calWin, 'calendario'], [kanjiWin, 'kanji']]) {
 if (!puestaWin(w)) continue; // 28-11: minimizada por Windows cuenta como abierta
 const min = w.isMinimized(), wb = min ? w.getNormalBounds() : w.getBounds(); // minimizada: getBounds = 160x28
 if (!min && PA.pantallaDe(wb, pantallas)) continue;
 if (min) w.showInactive();
 const ww = Math.min(wb.width, a.width - 20), hh = Math.min(wb.height, a.height - 20);
 w.setBounds({ x: Math.round(a.x + (a.width - ww) / 2), y: Math.round(a.y + (a.height - hh) / 2), width: ww, height: hh });
 log('pantalla apagada:', nombre, 'pasa a la pantalla', d.id);
 }
 if (menuWin && !menuWin.isDestroyed() && menuWin.isMinimized()) menuWin.hide();
 if (globoEst && !globoEst.isDestroyed() && globoEst.isMinimized()) ocultarGloboEstado();
 if (globo && !globo.isDestroyed() && globo.isMinimized()) {
 if (globoTexto) { globo.showInactive(); reafirmarEncima(globo); ubicarGlobo(); } else globo.hide();
 }
 if (puestaWin(escribirWin)) { // 28-11: antes se saltaba si estaba minimizada
 if (escribirWin.isMinimized()) escribirWin.showInactive();
 ubicarEscribir();
 }
 }
 function revisarPantallaApagada(motivo) {
 if (!ventana || ventana.isDestroyed() || partida || juegoExclusivo) return; // LoL: no tocar (no minimizar el juego)
 let r, pantallas, b, min;
 try {
 pantallas = pantallasPA(); min = ventana.isMinimized(); b = min ? ventana.getNormalBounds() : ventana.getBounds();
 const modo = modoPantalla();
 r = PA.decidir({ pantallas, ventana: { bounds: b, minimizada: min, visible: puestaWin(ventana) }, ultima: paUltima, // 28-11: antes isVisible() (false si minimizada)
 fuera: paFuera, transmitiendo: transmitiendo(), msDesdeEvento: Date.now() - paEvento, modo,
 preferida: modo === 'ambas' ? null : pantallaMiku().id });
 } catch (e) { log('pantalla apagada: error', e && e.message); return; }
 if (r.accion === 'nada') {
 if (!min && Date.now() - paEvento > PA.ESPERA_RECORDAR_MS) paUltima = PA.recordar(b, pantallas) || paUltima;
 // 28-11: Claudia bien pero Windows minimizó una ventana suya (escribir, historial, calendario, kanji, globo):
 // se trae junto a ella. Todas son sin barra de tareas y sin botón de minimizar: minimizada = la minimizó Windows.
 if (!min && puestaWin(ventana) && Date.now() - paEvento > PA.ESPERA_RESCATE_MS &&
 [historialWin, calWin, kanjiWin, escribirWin, globo, globoEst, menuWin].some(w => puestaWin(w) && w.isMinimized())) {
 const d = screen.getDisplayMatching(ventana.getBounds());
 if (!(transmitiendo() && d.id === screen.getPrimaryDisplay().id && modoPantalla() !== '1')) {
 rescatarAuxiliares(d, pantallas);
 log('ventanas de Claudia minimizadas por Windows: las traje a la pantalla', d.id, '(' + motivo + ')');
 }
 }
 return;
 }
 if (r.accion === 'anotar' || r.accion === 'olvidar') {
 paFuera = r.accion === 'anotar' ? r.fuera : null;
 log('pantalla apagada:', r.accion, '(' + r.motivo + ')', paFuera ? 'vuelve a ' + paFuera.clave : '');
 return;
 }
 const d = r.destino.real, a = areaSuelo(d), w = b.width, h = b.height;
 if (min) { ventana.showInactive(); reafirmarEncima(ventana); } // la des-minimiza sin robar el foco
 const nb = r.accion === 'volver'
 ? { x: Math.round(Math.max(a.x, Math.min(a.x + a.width - w, d.bounds.x + r.dx))), y: Math.round(a.y + a.height - h), width: w, height: h }
 : { x: Math.round(a.x + a.width - w - 40), y: Math.round(a.y + a.height - h), width: w, height: h };
 ventana.setBounds(nb);
 if (screen.getDisplayMatching(ventana.getBounds()).id !== d.id) ventana.setBounds(nb); // 2.ª vez: DPI distinto
 if (leerAjustes().modo === 'arriba') guardarAjustes({ modo: 'parada', esquina: null }); // la bajé: ya no está arriba
 enviar('orden', { accion: 'reubicada' });
 if (r.accion === 'volver') paFuera = null;
 else { paFuera = r.fuera || paFuera; rescatarAuxiliares(d, pantallas); }
 paUltima = PA.recordar(ventana.getBounds(), pantallas);
 ponerEncima();
 log('pantalla apagada:', r.accion === 'volver' ? 'vuelvo a la pantalla' : 'paso a la pantalla', d.id, d.label || '',
 '(' + r.motivo + ', ' + motivo + ')', JSON.stringify(ventana.getBounds()), paFuera ? 'vuelvo cuando se prenda ' + paFuera.clave : '');
 }
 // 26-11 (_antes_memoria_electron): TODAS las ventanas (chibi, 3D, globo, globo de estado, menú, kanji, escribir,
 // historial, calendario y las que vengan) anotan en avatar3d.log sus errores de JavaScript (también promesas sin
 // catch: Chromium los manda a la consola como error), si la página no carga, si falla su preload y si la página se
 // cae (render-process-gone) o se cuelga (unresponsive / responsive). Solo anota: nunca cierra ni reabre ventanas.
 // Tope: VENT_ERR_MAX líneas por ventana por hora (+ 1 aviso "más errores callados").
 const VENT_ERR_MAX = 5;
 const ventErr = new Map(); // nombre de la página -> {hora, n, callado}
 const nombrePagina = (wc) => {
 try { const u = wc.getURL(); return u ? decodeURIComponent(path.basename(new URL(u).pathname)) || u.slice(0, 60) : 'pagina'; } catch (e) { return 'pagina'; }
 };
 const logVentana = (wc, txt, siempre) => {
 const nom = nombrePagina(wc);
 const h = Math.floor(Date.now() / 3600000);
 let c = ventErr.get(nom);
 if (!c || c.hora !== h) { c = { hora: h, n: 0, graves: 0, callado: false }; ventErr.set(nom, c); }
 // caídas/cuelgues ("siempre") tienen su propio tope, más alto (20/hora), por si una página entra y sale de un cuelgue
 if (siempre ? c.graves >= 20 : c.n >= VENT_ERR_MAX) {
 if (!c.callado) { c.callado = true; log('ventana ' + nom + ': más errores esta hora (no se anotan hasta la próxima)'); }
 return;
 }
 if (siempre) c.graves++; else c.n++;
 log('ventana ' + nom + ': ' + String(txt).slice(0, 600));
 };
 app.on('web-contents-created', (ev, wc) => {
 try {
 wc.on('console-message', (e, nivel, mensaje, linea, fuente) => {
 // Electron 38: los datos vienen en el evento (e.level 'error'); antes, como argumentos (nivel 3 = error)
 const lv = e && e.level !== undefined ? e.level : nivel;
 if (!(lv === 'error' || lv === 3)) return;
 const msg = e && e.message !== undefined ? e.message : mensaje;
 const ln = e && e.lineNumber !== undefined ? e.lineNumber : linea;
 const src = e && e.sourceId !== undefined ? e.sourceId : fuente;
 logVentana(wc, 'error js: ' + msg + (src ? ' (' + path.basename(String(src)) + ':' + ln + ')' : ''));
 });
 wc.on('preload-error', (e, ruta, err) => logVentana(wc, 'error en el preload ' + path.basename(String(ruta)) + ': ' + (err && err.stack || err)));
 wc.on('did-fail-load', (e, cod, desc, url, principal) => { if (principal) logVentana(wc, 'no cargó (' + cod + ' ' + desc + ')'); });
 // caída y cuelgue: siempre se anotan (son raros e importantes)
 wc.on('render-process-gone', (e, det) => logVentana(wc, 'LA PÁGINA SE CAYÓ: ' + (det && det.reason) + ' (código ' + (det && det.exitCode) + ')', true));
 wc.on('unresponsive', () => logVentana(wc, 'la página NO RESPONDE (colgada)', true));
 wc.on('responsive', () => logVentana(wc, 'la página volvió a responder', true));
 } catch (e) { log('no pude vigilar errores de una ventana', e); }
 });
 app.on('child-process-gone', (e, det) => {
 try { log('proceso de Electron caído: ' + det.type + ' ' + det.reason + ' (código ' + det.exitCode + ')' + (det.name ? ' ' + det.name : '')); } catch (err) { }
 });

 app.whenReady().then(() => {
 if (SIN_GPU) log('modo chibi: sin aceleración de la tarjeta de video (config "chibi_sin_gpu")');
 { const v = leerAjustes().pantalla; if (v && !['1', '2', 'ambas'].includes(String(v))) { guardarAjustes({ pantalla: modoPantalla() }); log('pantalla migrada', v, '->', modoPantalla()); } }
 revisarVoz();
 setInterval(revisarVoz, 2000);
 // se prendió, apagó o cambió de escala una pantalla (p. ej. "solo la pantalla 2" y luego "extiende"):
 // Claudia vuelve a su pantalla configurada
 for (const ev of ['display-added', 'display-removed', 'display-metrics-changed']) {
 screen.on(ev, () => setTimeout(() => { asegurarPantalla(ev); revisarSuelo(ev); ponerEncima(); }, 800)); // 16-11: + vuelve a quedar encima
 }
 // 19-11 (_antes_pantalla_apagada): pantalla apagada/prendida -> revisarPantallaApagada (y además cada 3 s)
 for (const ev of ['display-added', 'display-removed']) {
 screen.on(ev, () => {
 paEvento = Date.now();
 for (const ms of [PA.ESPERA_RESCATE_MS + 300, PA.ESPERA_VOLVER_MS + 500]) setTimeout(() => revisarPantallaApagada(ev), ms);
 });
 }
 setInterval(() => revisarPantallaApagada('cada 3 s'), 3000);
 // 25-11 (_antes_fondos): FONDO DETRÁS DE LA CHIBI (config.json "chibi_fondo", false). Aquí solo se decide si se
 // puede (la imagen la elige avatar3d\fondo_chibi.js por la hora y la estación de Chile): nunca en la partida de LoL
 // (esquina), con un juego en pantalla completa exclusiva, ni transmitiendo con Claudia en la pantalla principal.
 // Orden {"accion": "fondo", "si", "motivo"} solo al cambiar (y al recargar la página). Cada 3 s, un archivo chico.
 function revisarFondo() {
 if (!ventana || ventana.isDestroyed() || !chibi || ventana.webContents.isLoading()) return;
 let motivo = '';
 try {
 if ((leerJson(CONFIG) || {}).chibi_fondo !== true) motivo = 'apagado';
 else if (partida) motivo = 'partida de LoL';
 else if (juegoExclusivo) motivo = 'juego en pantalla completa';
 else if (transmitiendo() && screen.getDisplayMatching(ventana.getBounds()).id === screen.getPrimaryDisplay().id) motivo = 'transmitiendo en la principal';
 } catch (e) { motivo = 'error'; }
 const firma = motivo || 'si';
 if (firma === fondoFirma) return;
 if (fondoFirma) log('fondo de la chibi:', motivo ? 'sin fondo (' + motivo + ')' : 'con fondo');
 fondoFirma = firma;
 enviar('orden', { accion: 'fondo', si: !motivo, motivo });
 }
 setInterval(revisarFondo, 3000);
 // 26-11 (_antes_viva): CLAUDIA MÁS VIVA (avatar3d\miku_viva.js): mira el mouse, parpadea, se asoma, se marea, se
 // despide y headbang con rock. Aquí: su config (config.json "mirada_mouse", "parpadeo", "mareo_mouse",
 // "reaccion_musica", "saludo_despedida": true; "mirada_hz" 8) y la PAUSA: partida de LoL, juego en pantalla completa
 // exclusiva o transmitiendo con Claudia en la pantalla principal. Orden {"accion": "viva", ...} solo al cambiar (y al
 // recargar la página). La posición del mouse la pide la página con J.cursor (screen.getCursorScreenPoint), sin hooks.
 function revisarViva() {
 if (!ventana || ventana.isDestroyed() || !chibi || ventana.webContents.isLoading()) return;
 let pausa = '', cfg = {};
 try {
 cfg = leerJson(CONFIG) || {};
 if (partida) pausa = 'partida de LoL';
 else if (juegoExclusivo) pausa = 'juego en pantalla completa';
 else if (transmitiendo() && screen.getDisplayMatching(ventana.getBounds()).id === screen.getPrimaryDisplay().id) pausa = 'transmitiendo en la principal';
 } catch (e) { pausa = 'error'; }
 const hz = Number(cfg.mirada_hz);
 const d = { accion: 'viva', mirada: cfg.mirada_mouse !== false, parpadeo: cfg.parpadeo !== false,
 mareo: cfg.mareo_mouse !== false, musica: cfg.reaccion_musica !== false, saludo: cfg.saludo_despedida !== false,
 hz: Number.isFinite(hz) && hz > 0 ? Math.max(2, Math.min(10, hz)) : 8, pausa };
 const firma = JSON.stringify(d);
 if (firma === vivaFirma) return;
 if (vivaFirma) log('claudia viva:', pausa ? 'en pausa (' + pausa + ')' : 'activa');
 vivaFirma = firma;
 enviar('orden', d);
 }
 setInterval(revisarViva, 3000);
 // suelo en vivo (28-10): si cambia el área de la pantalla de Claudia (barra oculta/visible, otra pantalla, resolución)
 // la página se entera ({"accion":"suelo"}) y baja o sube los pies al nuevo borde. Cada 3 s (barato: no lee nada
 // del disco salvo ajustes.json) y además con los eventos de pantalla; el ajuste de Windows, cada 15 s.
 let firmaSuelo = '';
 function revisarSuelo(motivo) {
 if (!ventana || ventana.isDestroyed()) return;
 const d = pantallaMiku(), a = areaSuelo(d);
 const firma = d.id + ':' + a.x + ',' + a.y + ',' + a.width + ',' + a.height;
 if (firma === firmaSuelo) return;
 const antes = firmaSuelo; firmaSuelo = firma;
 if (!antes) return; // la primera vez la página ya lo pidió con J.ventana()
 log('suelo cambió (' + (motivo || 'revisión') + '):', antes, '->', firma);
 enviar('orden', { accion: 'suelo' });
 }
 revisarBarraWindows();
 setInterval(revisarBarraWindows, 15000);
 setInterval(() => revisarSuelo(), 3000);

 // --- Claudia es parte de Claudia: si Claudia (CLAUDIA_PID) ya no existe, se cierra sola. (Claudia además la mete en un
 // Job de Windows que la cierra si él se cae; esto es el respaldo.) Abierta a mano (sin CLAUDIA_PID, para
 // depurar): se cierra si pasan más de 90 s sin latido de Claudia y no hay ningún claudia.py corriendo.
 const PADRE = Number(process.env.CLAUDIA_PID || 0);
 if (PADRE) {
 setInterval(() => { try { process.kill(PADRE, 0); } catch (e) { log('Claudia ya no está (pid ' + PADRE + '): me cierro'); app.quit(); } }, 5000);
 } else {
 setInterval(() => {
 let mt = 0;
 try { mt = fs.statSync(ESTADO_VIVO).mtimeMs; } catch (e) { }
 if (Date.now() - mt < 90000) return;
 execFile('powershell.exe', ['-NoProfile', '-Command', "@(Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | ? { $_.CommandLine -like '*claudia.py*' }).Count"],
 { windowsHide: true, timeout: 20000 }, (err, salida) => {
 if (!err && String(salida).trim() === '0') { log('sin latido de Claudia y sin claudia.py: me cierro'); app.quit(); }
 });
 }, 30000);
 }
 // órdenes para Claudia desde el menú de Claudia (escuchar, ajustes, reiniciar, apagar todo)
 const ORDEN_CLAUDIA = PRUEBA ? path.join(PRUEBA, 'orden_claudia.json') : path.join(BASE, 'tmp', 'orden_claudia.json');
 ipcMain.on('aClaudia', (e, accion) => {
 try {
 const tmp = ORDEN_CLAUDIA + '.tmp';
 fs.writeFileSync(tmp, JSON.stringify({ accion: String(accion), t: Date.now() / 1000 }));
 fs.renameSync(tmp, ORDEN_CLAUDIA);
 log('a Claudia', accion);
 } catch (err) { log('aClaudia', err); }
 if (accion === 'apagar' && !PADRE) setTimeout(() => app.quit(), 4000); // sin Claudia (depurando)
 });
 // "Escribirle a Claudia" (26-10): texto firmado para Claudia. Si hay otra orden sin leer, espera su turno (hasta 3 s).
 function mandarTexto(texto, intento = 0) {
 if (fs.existsSync(ORDEN_CLAUDIA) && intento < 15) { setTimeout(() => mandarTexto(texto, intento + 1), 200); return; }
 try {
 const t = (Date.now() / 1000).toFixed(3), n = (++nTexto) + '-' + process.pid; // t y n como texto: firma exacta
 const firma = CLAVE_TEXTO ? crypto.createHmac('sha256', CLAVE_TEXTO).update(t + '|' + n + '|' + texto, 'utf8').digest('hex') : '';
 const tmp = ORDEN_CLAUDIA + '.tmp';
 fs.writeFileSync(tmp, JSON.stringify({ accion: 'texto', texto, t, n, firma }));
 fs.renameSync(tmp, ORDEN_CLAUDIA);
 log('a Claudia: texto escrito (' + texto.length + ' letras' + (firma ? '' : ', SIN firma: Claudia lo ignorará') + ')');
 } catch (err) { log('texto escrito', err); }
 }
 ipcMain.on('escribirEnviar', (e, texto) => {
 if (!escribirWin || escribirWin.isDestroyed() || e.sender !== escribirWin.webContents) return; // solo del cuadro
 texto = String(texto || '').replace(/\r/g, '').trim().slice(0, TEXTO_MAX);
 if (texto) mandarTexto(texto);
 });
 ipcMain.on('escribirAbrir', (e) => { // menú de Claudia: "Escribirle a Claudia…"
 if (ventana && e.sender === ventana.webContents) abrirEscribir().catch(err => log('escribir', err));
 });
 ipcMain.on('escribirCerrar', (e) => { if (escribirWin && e.sender === escribirWin.webContents) cerrarEscribir(); });
 // recuadro de historial (11-11): solo se aceptan pedidos de ESA ventana; enlaces solo http/https
 const delHistorial = e => historialWin && !historialWin.isDestroyed() && e.sender === historialWin.webContents;
 ipcMain.on('historialCerrar', (e) => { if (delHistorial(e)) cerrarHistorial(); });
 ipcMain.on('historialFijar', (e, si) => {
 if (!delHistorial(e)) return;
 si = !!si;
 guardarAjustes({ historial_fijado: si });
 if (si) historialWin.setAlwaysOnTop(true, 'floating'); else historialWin.setAlwaysOnTop(false);
 historialWin.webContents.send('fijado', si);
 });
 ipcMain.on('historialEnlace', (e, url) => {
 if (!delHistorial(e)) return;
 let u = null;
 try { u = new URL(String(url || '')); } catch (err) { }
 if (!u || !['http:', 'https:'].includes(u.protocol)) { log('historial: enlace rechazado'); return; }
 shell.openExternal(cuentaTrabajo(u).href).catch(err => log('historial enlace', err));
 log('historial: abrí un enlace (' + u.hostname + ')');
 });
 setInterval(revisarHistorial, 1000);
 ipcMain.on('escribirAlto', (e, h) => {
 if (!escribirWin || escribirWin.isDestroyed() || e.sender !== escribirWin.webContents) return;
 h = Math.max(90, Math.min(ESCRIBIR_MAX_H, Math.round(Number(h) || 150)));
 if (h === escribirH) return;
 escribirH = h;
 ubicarEscribir(); // se vuelve a acomodar junto a Claudia con su nuevo alto
 });

 // --- estado de Claudia y órdenes de prueba (se revisan 10 veces por segundo, solo la fecha del archivo)
 let mtimeEstado = 0;
 setInterval(() => {
 revisarGlobo();
 if (ventana) {
 try {
 const mt = fs.statSync(ESTADO_VIVO).mtimeMs;
 if (mt !== mtimeEstado) {
 const d = JSON.parse(fs.readFileSync(ESTADO_VIVO, 'utf8'));
 mtimeEstado = mt;
 enviar('estado', d);
 estiloGlobo(d.personaje); // 05-11: estilo del globo (Claudia/Claudia) antes del texto
 pjHistorial(d.personaje); // 11-11: colores del recuadro de historial
 // 11-11: sin globo normal, el pensamiento ("globo_piensa": nunca se dice, ni va al cuadro de escribir)
 // 11-11 (vista previa): lo que vas diciendo / lo que entendió, en vez de "Escuchando…" o "Pensando…"
 if (d.globo_oido) mostrarGlobo(d.globo_oido, '', false, d.oido_final ? 'final' : 'vivo');
 // 12-11 (_antes_vidachibi): pausa activa, indicación del paso + conteo "5... 4... 3" (vida_chibi.py)
 else if (!d.globo && d.globo_pausa) mostrarGlobo(d.globo_pausa);
 else if (!d.globo && d.globo_piensa) mostrarGlobo(d.globo_piensa, '', true);
 // 12-11 (letra_sonando.py): letra de lo que suena ("♪[claudia] línea\nsiguiente o romaji"), sin otro globo
 else if (!d.globo && d.globo_letra) mostrarGlobo(d.globo_letra);
 else mostrarGlobo(d.globo, d.globo_ja, false, '', // 12-11: ayudas de lectura del japonés
 { romaji: d.globo_romaji, kana: d.globo_kana, retraso: d.globo_es_retraso });
 mostrarGloboEstado(d.globo ? d.globo_estado : ''); // 04-11: 2.º globo chico (etapa) mientras habla
 if (d.globo && escribirWin && !escribirWin.isDestroyed() && escribirWin.isVisible()) escribirWin.webContents.send('respuesta', String(d.globo));
 }
 } catch (e) { /* no existe o a medio escribir */ }
 }
 if (fs.existsSync(ORDEN)) {
 try {
 const d = JSON.parse(fs.readFileSync(ORDEN, 'utf8'));
 fs.unlinkSync(ORDEN);
 log('orden', JSON.stringify(d));
 if (d.accion === 'salir') { app.quit(); return; }
 if (d.accion === 'mostrar' && ventana) { ventana.showInactive(); ponerEncima(); } // 16-11: siempre (antes solo en la partida de LoL)
 // capturas SOLO de la ventana de Claudia (nunca de la pantalla): {"accion":"captura","nombre":"x","n":12,"ms":150}
 if (d.accion === 'captura' && ventana) capturar(String(d.nombre || 'captura').replace(/[^\w-]/g, ''), Math.min(40, Number(d.n) || 1), Number(d.ms) || 150);
 // {"accion":"pantalla","valor":"1"|"2"|"ambas"} (o "principal"/"secundaria"): la lleva a esa pantalla
 if (d.accion === 'pantalla') { llevarAPantalla(String(d.valor || '')); return; }
 if (d.accion === 'pantalla2_reunion') { log('reunión: pantalla 2 ->', moverPantalla2Reunion()); return; }
 if (d.accion === 'prueba_menu' && PRUEBA) { probarMenu(d); return; }
 if (d.accion === 'prueba_menu_cerrar' && PRUEBA) { cerrarMenuWin(); return; }
 if (d.accion === 'prueba_posiciones' && PRUEBA) { // 28-10: dónde quedó cada ventana (para las pruebas)
 const pd = pantallaMiku();
 log('posiciones', JSON.stringify({ claudia: ventana && ventana.getBounds(), ex, suelo: areaSuelo(pd), pantalla: pd.bounds,
 escribir: escribirWin && !escribirWin.isDestroyed() && escribirWin.isVisible() ? escribirWin.getBounds() : null, ajustes: leerAjustes() }));
 return;
 }
 // "Escribirle a Claudia": Claudia lo abre (ícono del reloj, Ctrl+Alt+K); en pruebas además se escribe sin teclado
 if (d.accion === 'escribir') { abrirEscribir().catch(err => log('escribir', err)); return; }
 if (d.accion === 'escribir_cerrar') { cerrarEscribir(); return; }
 // recuadro de historial (11-11): Claudia lo abre/cierra; sin_principal = modo transmisión
 if (d.accion === 'historial') { abrirHistorial(!!d.sin_principal).catch(err => log('historial', err)); return; }
 if (d.accion === 'historial_cerrar') { cerrarHistorial(); return; }
 // 19-11: calendario del PC (semana.py); sin_principal = modo transmisión; fecha opcional "AAAA-MM-DD"
 if (d.accion === 'calendario') { abrirCalendarioPc(!!d.sin_principal, d.fecha).catch(err => log('calendario', err)); return; }
 if (d.accion === 'calendario_cerrar') { cerrarCalendarioPc(); return; }
 if (d.accion === 'prueba_escribir' && PRUEBA) {
 abrirEscribir().then(() => escribirWin.webContents.executeJavaScript('probar(' + JSON.stringify(String(d.texto || '')) + ',' + (d.enviar ? 'true' : 'false') + ')')).catch(err => log('prueba_escribir', err));
 return;
 }
 enviar('orden', d);
 } catch (e) { }
 }
 }, 100);

 // --- ¿suena música? Claudia puede escribir tmp\musica.json {"sonando": true, "musica": true, "t": hora} (se ignora si
 // tiene más de 90 s). "sonando" = música o video (la 3D baila); "musica" (29-10) = solo MÚSICA, no video ni Claudia
 // cantando (la chibi canta con ella, "chibi_canta_musica"). Al cargar otra página (chibi <-> 3D, reinicio) se reenvía.
 const MUSICA = path.join(BASE, 'tmp', 'musica.json');
 setInterval(() => {
 const d = leerJson(MUSICA);
 const fresco = !!(d && (!d.t || Date.now() / 1000 - Number(d.t) < 90));
 const sonando = fresco && !!d.sonando, musica = fresco && !!d.musica;
 const clave = sonando + '|' + musica;
 // 26-11 (_antes_viva): + "estilo" ('rock' | 'vocaloid' | ''; claudia.py) para el headbang (aparte de la clave: el
 // ritmo de abajo mira que musicaAnt termine en '|true')
 const estilo = musica && typeof d.estilo === 'string' ? d.estilo.slice(0, 20) : '';
 if (clave !== musicaAnt || estilo !== musicaEstiloAnt) {
 if (clave !== musicaAnt) log('musica', sonando, musica);
 musicaAnt = clave; musicaEstiloAnt = estilo;
 enviar('orden', { accion: 'musica', sonando, musica, estilo });
 }
 }, 2000);

 // --- baile al ritmo (11-11, _antes_baileritmo): Claudia (ritmo.py) escribe tmp\ritmo.json cada ~1 s con el pulso de
 // la música {"bpm", "periodo", "t_golpe", "energia", "confianza", "t"}; se pasa a la página como orden "ritmo"
 // (la chibi calcula cada golpe con t_golpe + k * periodo). Solo se lee mientras suena música; viejo (> 5 s) = bpm 0.
 // --- 03-12: invisible en capturas / pantalla compartida (ver INVISIBLE arriba); se revisa cada 1 s
 let invisibleRev = 0;
 setInterval(() => {
 const d = leerJson(INVISIBLE);
 const v = !!(d && d.activo);
 invisibleRev++;
 if (v === invisibleCapturas && invisibleRev % 30) return; // cada 30 s se reafirma (ventanas recreadas)
 const cambio = v !== invisibleCapturas;
 invisibleCapturas = v;
 let n = 0;
 for (const w of BrowserWindow.getAllWindows()) {
 try { if (!w.isDestroyed()) { w.setContentProtection(v); n++; } } catch (e) { }
 }
 if (cambio) log('invisible en capturas:', v ? 'SI' : 'no', String((d && d.motivo) || '').slice(0, 80), '(' + n + ' ventanas)');
 }, 1000);

 const RITMO = path.join(BASE, 'tmp', 'ritmo.json');
 let ritmoAnt = '';
 setInterval(() => {
 const d = musicaAnt && musicaAnt.endsWith('|true') ? leerJson(RITMO) : null;
 const fresco = !!(d && Date.now() / 1000 - Number(d.t || 0) < 5 && Number(d.bpm) > 0);
 const clave = fresco ? String(d.t) : 'no';
 if (clave === ritmoAnt) return;
 ritmoAnt = clave;
 enviar('orden', fresco ? { accion: 'ritmo', bpm: Number(d.bpm), periodo: Number(d.periodo), t_golpe: Number(d.t_golpe),
 energia: Number(d.energia) || 0, confianza: Number(d.confianza) || 0, t: Number(d.t) } : { accion: 'ritmo', bpm: 0 });
 }, 500);

 // --- 12-11 (_antes_ventanas): Claudia pasea por las ventanas de la 2.ª pantalla. Claudia (ventanas_paseo.py) solo LEE
 // la posición de las ventanas y escribe tmp\ventanas_paseo.json en píxeles físicos; aquí se pasan a los de Electron
 // (screenToDipRect), se dejan solo las de la pantalla de Claudia y NUNCA si esa es la principal. Orden "ventanas" a la
 // chibi: {lista: [{id, x, y, w, h, s0, s1}], pausa, principal, completa, cada_min}. Viejo (> 6 s) = pausa.
 const VENTANAS_PASEO = path.join(BASE, 'tmp', 'ventanas_paseo.json');
 let ventanasAnt = '', ventanasT = 0;
 function ventanasParaChibi(d, pant, primaria, aDip) {
 const fresco = !!(d && Date.now() / 1000 - Number(d.t || 0) < 6);
 const res = { accion: 'ventanas', lista: [], pausa: '', principal: pant.id === primaria.id, completa: !!(d && d.completa),
 cada_min: Number(d && d.cada_min) || 15 };
 if (!fresco) { res.pausa = 'sin datos'; return res; }
 if (d.pausa) { res.pausa = String(d.pausa); return res; }
 if (res.principal) return res; // nunca en la pantalla principal
 const b = pant.bounds;
 for (const v of Array.isArray(d.ventanas) ? d.ventanas : []) {
 try {
 const r = aDip({ x: Number(v.x), y: Number(v.y), width: Number(v.w), height: Number(v.h) });
 const k = r.width / Math.max(1, Number(v.w));
 let s0 = r.x + (Number(v.s0) - Number(v.x)) * k, s1 = r.x + (Number(v.s1) - Number(v.x)) * k;
 s0 = Math.max(s0, b.x); s1 = Math.min(s1, b.x + b.width);
 if (r.y < b.y || r.y >= b.y + b.height || s1 - s0 < 40) continue; // el borde de arriba, en SU pantalla
 res.lista.push({ id: Number(v.id), x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height),
 s0: Math.round(s0), s1: Math.round(s1) });
 } catch (err) { }
 }
 return res;
 }
 setInterval(() => {
 if (!chibi || !ventana || ventana.isDestroyed()) return;
 const res = ventanasParaChibi(leerJson(VENTANAS_PASEO), pantallaMiku(), screen.getPrimaryDisplay(),
 r => (screen.screenToDipRect ? screen.screenToDipRect(null, r) : r));
 const clave = JSON.stringify(res);
 if (clave === ventanasAnt && Date.now() - ventanasT < 10000) return; // cada 10 s igual (página recargada)
 ventanasAnt = clave; ventanasT = Date.now();
 enviar('orden', res);
 }, 500);

 // --- 12-11 (_antes_miku_lol): Claudia ENCIMA de la partida de LoL, chica, pegada a la esquina de arriba a la derecha
 // del juego (bajo el marcador de asesinatos/KDA/súbditos/hora; lejos del minimapa, que está abajo a la derecha).
 // Claudia (miku_lol.py) escribe tmp\lol_esquina.json en píxeles físicos: {activo, x, y, w, h (área del juego), modo,
 // tamano, margen, t}; viejo (> 8 s) = sin partida. Solo la chibi (la 3D no). Mientras dura: sin clics (los clics
 // pasan al juego; SIN "forward" para no poner un gancho de mouse global durante la partida), no se enfoca, nivel
 // 'screen-saver' y la página queda quieta ('partida_lol'). Al terminar vuelve exactamente a donde estaba.
 // Claudia no lo pide si transmites (nada en la pantalla principal) ni con config "lol_miku_esquina" false.
 // Pura (la prueba la usa): datos del archivo -> {x, y, width, height} de la ventana en Electron, o null.
 // tamano/margen están en px "a 1080 de alto" y crecen con el alto del juego (como la HUD de LoL).
 function lugarLol(d, ahora, aDip) {
 if (!d || !d.activo || !(ahora - Number(d.t || 0) < 8)) return null;
 if (d.modo === 'exclusiva') return null; // pantalla completa exclusiva: quedaría tapada; se queda en su lugar
 const w = Number(d.w), h = Number(d.h);
 if (!(w >= 200 && h >= 150) || !isFinite(Number(d.x)) || !isFinite(Number(d.y))) return null;
 const r = aDip({ x: Number(d.x), y: Number(d.y), width: w, height: h });
 const k = r.height / 1080;
 const tam = Math.max(60, Math.min(260, Number(d.tamano) || 110));
 const m = d.margen && typeof d.margen === 'object' ? d.margen : {};
 const S = Math.max(40, Math.round(tam * k)); // alto (y ancho) del dibujo de Claudia
 const W = Math.ceil(S / 0.92), H = S + 30; // ventana justa para ese dibujo (ver encuadrar())
 const franja = Math.round(30 * k); // el marcador de arriba a la derecha (~26 px a 1080)
 const der = Math.round((Number(m.derecha) || 0) * k), arr = Math.round((Number(m.arriba) || 0) * k);
 // el dibujo ocupa S x S, centrado en el ancho y con los pies 6 px sobre el borde de abajo de la ventana: su borde
 // derecho queda pegado al del juego y su borde de arriba justo bajo el marcador
 return { x: Math.round(r.x + r.width - der - (W + S) / 2), y: Math.round(r.y + franja + arr - (H - 6 - S)), width: W, height: H };
 }
 const LOL_ESQUINA = PRUEBA ? path.join(PRUEBA, 'lol_esquina.json') : path.join(BASE, 'tmp', 'lol_esquina.json');
 let lolModoAnt = '';
 setInterval(() => { // 1 vez por segundo: un archivo chico; nada de redibujar
 if (!ventana || ventana.isDestroyed()) return;
 const d = leerJson(LOL_ESQUINA);
 // 18-11 (_antes_lol_exclusivo): partida en exclusiva (lectura fresca) = sin "siempre encima" hasta 15 s después
 const fresco = d && d.activo && Date.now() / 1000 - Number(d.t || 0) < 8;
 if (fresco && d.modo === 'exclusiva') exclusivoHasta = Date.now() + 15000;
 ponerExclusivo(Date.now() < exclusivoHasta);
 if (juegoExclusivo) { if (partida) salirPartida('pantalla completa exclusiva'); return; }
 const lugar = chibi ? lugarLol(d, Date.now() / 1000, r => (screen.screenToDipRect ? screen.screenToDipRect(null, r) : r)) : null;
 const modo = d && d.activo ? String(d.modo || '') : '';
 if (modo !== lolModoAnt) {
 lolModoAnt = modo;
 if (modo === 'exclusiva') log('partida de LoL en pantalla completa EXCLUSIVA: no me pongo encima (quedaría tapada); en el LoL: Video > Modo de ventana "Sin bordes"');
 }
 if (!lugar) { if (partida) salirPartida(!chibi ? 'modo 3D' : modo === 'exclusiva' ? 'pantalla completa exclusiva' : d && d.pausa ? String(d.pausa) : 'sin partida'); return; }
 const clave = JSON.stringify(lugar);
 if (partida && clave === partida.clave) {
 if (Date.now() - partida.t > 10000) { partida.t = Date.now(); ponerEncima(); } // por si el juego se puso encima
 return;
 }
 entrarPartida(lugar, clave, modo);
 }, 1000);

 // --- pedidos de la página
 // texto de un baile .bvh, solo desde animaciones\baile (no se puede pedir otra ruta)
 ipcMain.handle('bvh', (e, rel) => {
 const dir = path.join(CARPETA, 'animaciones', 'baile');
 const ruta = path.resolve(dir, String(rel || ''));
 if (!ruta.startsWith(dir + path.sep) || !ruta.toLowerCase().endsWith('.bvh')) return null;
 try { return fs.readFileSync(ruta, 'utf8'); } catch (err) { log('bvh', err); return null; }
 });
 ipcMain.handle('modelo', () => {
 const ruta = modeloActual || modeloDeLaVoz().ruta;
 log('modelo', ruta);
 return { nombre: path.basename(ruta), datos: fs.readFileSync(ruta) };
 });
 ipcMain.handle('animaciones', () => {
 const dir = path.join(CARPETA, 'animaciones');
 const res = {};
 try {
 for (const f of fs.readdirSync(dir)) {
 if (f.toLowerCase().endsWith('.vrma')) res[path.basename(f, path.extname(f)).toLowerCase()] = fs.readFileSync(path.join(dir, f));
 }
 } catch (e) { }
 return res;
 });
 // Crecimiento temporal: "ex" px extra por cada lado (al arrastrar, caer o bailar). Hacia la página
 // todo se habla en tamaño y posición "base" (sin el extra), así Claudia no se mueve en pantalla.
 const base = () => { const b = ventana.getBounds(); return { x: b.x + ex, y: b.y + ex, width: b.width - 2 * ex, height: b.height - 2 * ex }; };
 ipcMain.on('expandir', (e, n) => {
 if (!ventana || partida) return; // 12-11: en la partida de LoL, tamaño fijo
 const bb = base();
 ex = Math.max(0, Math.min(400, Math.round(Number(n) || 0)));
 enviar('redimensionado', { w: bb.width, h: bb.height, ex });
 ventana.setBounds({ x: bb.x - ex, y: bb.y - ex, width: bb.width + 2 * ex, height: bb.height + 2 * ex });
 if (memeEsp) memeDentro();
 });
 // 25-11 noche (_antes_lalapipi_4): el meme agrandado (1, 2 o 4 personajes) no se sale de la pantalla donde está
 // Claudia: si lo que se VE (caja base + lo que sobresale arriba/izq/der; abajo no crece) se sale del área de trabajo,
 // se corre la ventana entera (Claudia incluida) lo justo, y se devuelve al terminar. Nunca cambia de pantalla
 // (transmitiendo, la principal sigue intacta).
 function memeDentro() {
 if (!ventana || ventana.isDestroyed() || !memeEsp) return;
 // siempre contra el lugar ORIGINAL (antes del meme): si el espacio pedido cambia (p. ej. Claudia pasa al otro
 // lado en el dúo), la ventana queda corrida lo justo, no se acumula
 const c0 = memeCorrido || { x: 0, y: 0 };
 const ac = base(), bb = { x: ac.x - c0.x, y: ac.y - c0.y, width: ac.width, height: ac.height };
 const wa = screen.getDisplayMatching(bb).workArea;
 const izq = bb.x - memeEsp.izq, der = bb.x + bb.width + memeEsp.der, arr = bb.y - memeEsp.arriba;
 let dx = 0, dy = 0;
 if (der - izq <= wa.width) {
 if (izq < wa.x) dx = wa.x - izq; else if (der > wa.x + wa.width) dx = wa.x + wa.width - der;
 }
 if (arr < wa.y) dy = wa.y - arr;
 if (dx === c0.x && dy === c0.y) return;
 const b = ventana.getBounds();
 ventana.setBounds({ x: b.x + dx - c0.x, y: b.y + dy - c0.y, width: b.width, height: b.height });
 memeCorrido = dx || dy ? { x: dx, y: dy } : null;
 log('meme: ventana corrida ' + dx + ',' + dy + ' para que no se salga de la pantalla');
 }
 ipcMain.on('memeEspacio', (e, d) => {
 if (!ventana) return;
 if (d && typeof d === 'object') {
 if (partida) return; // en la partida de LoL, tamaño y lugar fijos
 const c = v => Math.max(0, Math.min(900, Math.round(Number(v) || 0)));
 memeEsp = { arriba: c(d.arriba), izq: c(d.izq), der: c(d.der), n: c(d.n) };
 memeDentro();
 } else {
 soltarMeme(''); // 26-11: también en la partida (ver soltarMeme)
 }
 if (globoTexto) ubicarGlobo();
 });
 // 19-11 (_antes_arranque_un_personaje): personaje y personalidades de la última vez, para la primera carga de imágenes
 function inicioPersonaje(aj) {
 const est = PRUEBA ? (aj && aj.inicio && typeof aj.inicio === 'object' ? aj.inicio : null) : leerJson(ESTADO_CLAUDIA);
 if (!est) return null;
 if (PRUEBA) return est; // ya viene como {pj, pers, drPers, pjPers}
 const pj = ['claudia', 'claudia', 'claudia', 'claudia', 'claudia', 'claudia', 'claude', 'claudia'].includes(est.personaje) ? est.personaje : 'claudia'; // 14-12 (_antes_femme_avatar): + Claudia (avatar de video)
 return { pj, pers: String(est.personalidad || 'normal'),
 drPers: est.draconia_sensei === true ? 'sensei' : String(est.draconia_personalidad || 'normal'),
 pjPers: String(est[pj + '_personalidad'] || 'normal') };
 }
 // 19-11: RAM libre del PC en MB (la precarga de imágenes se pausa con poca)
 ipcMain.handle('ramLibre', () => Math.round(require('os').freemem() / 1048576));
 ipcMain.handle('ventana', () => {
 if (!ventana) return null;
 const b = base();
 const d = pantallaMiku();
 // suelo (28-10): con la barra de tareas oculta, el borde real de abajo de la pantalla (ver areaSuelo)
 const area = areaSuelo(d);
 // cuadros por segundo: config.json -> "avatar_fps_reposo" (15; antes 20) y "avatar_fps_activo" (30)
 const cfg = leerJson(CONFIG) || {};
 const fps = { reposo: Number(cfg.avatar_fps_reposo) || 15, activo: Number(cfg.avatar_fps_activo) || 30 };
 // zona de paseo: ajustes.json -> "radio_paseo" (px a cada lado, 250), "quieta" (sin paseo), "centro_x"
 const aj = leerAjustes();
 const zona = { radio: aj.radio_paseo != null ? Number(aj.radio_paseo) : 250, quieta: !!aj.quieta, centro: typeof aj.centro_x === 'number' ? aj.centro_x : null };
 // modo chibi: "chibi_fps_reposo" (12) y "chibi_fps_activo" (24); "chibi_iconos": false apaga los íconos sobre la cabeza
 // "chibi_fps_sentada" (6; 0 = igual que en reposo): sentada en reposo solo respira (optimización 4, 24-10)
 const chibiFps = { reposo: Number(cfg.chibi_fps_reposo) || 12, activo: Number(cfg.chibi_fps_activo) || 24,
 sentada: cfg.chibi_fps_sentada === undefined ? 6 : Number(cfg.chibi_fps_sentada) || 0,
 espera: Number(cfg.chibi_fps_espera) || 4 }; // modo espera (25-10): durmiendo, "chibi_fps_espera" (4)
 return { x: b.x, y: b.y, w: b.width, h: b.height, area, pantalla: d.bounds, tamano: aj.tamano || 'mediano', fps, zona,
 modoPantalla: modoPantalla(), hayDos: screen.getAllDisplays().length > 1, chibi, chibiFps, chibiIconos: cfg.chibi_iconos !== false,
 chibiDisfraz: disfrazActual(cfg, aj),
 chibiDisfrazPj: disfrazPjActual(cfg, aj), // 05-11: disfraz de Claudia/Claudia (cada una el suyo)
 // 29-10: canta cuando suena música. Menú "Gestos ▸ Cantar con la música" (ajustes.json "canta_musica") manda sobre
 // config.json "chibi_canta_musica" (true)
 chibiCantaMusica: aj.canta_musica !== undefined ? !!aj.canta_musica : cfg.chibi_canta_musica !== false,
 // 11-11 (_antes_toqueszona): config.json "toques_reacciones" (true): la chibi reacciona según dónde la tocan
 toquesReacciones: cfg.toques_reacciones !== false,
 // 19-11 (_antes_arranque_un_personaje): arranca leyendo solo las imágenes del personaje, personalidad y disfraz de
 // la última vez (estado.json; en pruebas, ajustes.json "inicio") y después precarga el resto despacio (config.json
 // "precargar_resto" true, "precargar_resto_espera_s" 20, "precargar_resto_ram_min_mb" 3000). Reemplaza a
 // "chibi_solo_personaje_activo" (13-11).
 inicio: inicioPersonaje(aj),
 precarga: { si: cfg.precargar_resto !== false,
 espera_s: Number.isFinite(Number(cfg.precargar_resto_espera_s)) ? Number(cfg.precargar_resto_espera_s) : 20,
 ram_min_mb: Number.isFinite(Number(cfg.precargar_resto_ram_min_mb)) ? Number(cfg.precargar_resto_ram_min_mb) : 3000 },
 // 28-10: la dejaron arriba (ajustes.json "modo": "arriba", "esquina": sup-izq | sup-der | sup-centro): se queda ahí
 arriba: aj.modo === 'arriba' ? { esquina: String(aj.esquina || 'sup-centro') } : null,
 partidaLol: !!partida, // 12-11 (_antes_miku_lol): encima de la partida de LoL
 // 05-11 (_antes_tsumugi_borrador): config.json "personajes_borrador" (p. ej. ["claudia"]): no salen en el
 // menú "Personaje ▸" (chibi.js y app.js). Reactivar: sacarlo de la lista (Claudia se reinicia para el resto)
 personajesBorrador: Array.isArray(cfg.personajes_borrador)
 ? cfg.personajes_borrador.map(p => String(p).trim().toLowerCase()).filter(p => p && p !== 'claudia' && p !== 'claudia') : [],
 // 05-11 (_antes_imgs_overlord): config.json "personalidades_borrador" ({"claudia": ["tsundere", "sensei"], ...}):
 // esas personalidades no salen en "Personalidad ▸" ni usan sus imágenes. Activar: sacarlas de la lista
 personalidadesBorrador: cfg.personalidades_borrador && typeof cfg.personalidades_borrador === 'object'
 && !Array.isArray(cfg.personalidades_borrador) ? cfg.personalidades_borrador : {},
 otrosPj: otrosPersonajes() };
 });
 // --- modo chibi: cambio de página y las imágenes PNG de chibi\ (solo archivos .png de esa carpeta y sus subcarpetas
 // bocas\ y hablando\; se recargan solas si el usuario agrega o reemplaza alguna)
 ipcMain.on('chibi', (e, si, guardar) => {
 si = !!si;
 if (guardar && si !== chibi) { // desde el menú de Claudia: Claudia se entera (y su menú marca la opción)
 try { fs.writeFileSync(ORDEN_CLAUDIA + '.tmp', JSON.stringify({ accion: si ? 'chibi_si' : 'chibi_no', t: Date.now() / 1000 }));
 fs.renameSync(ORDEN_CLAUDIA + '.tmp', ORDEN_CLAUDIA); } catch (err) { }
 }
 cambiarChibi(si, guardar);
 });
 // disfraz de la chibi desde su menú: se guarda en config.json "chibi_disfraz" (en pruebas, en su ajustes.json)
 // y Claudia se entera (su menú marca la opción); la página ya lo aplicó
 ipcMain.on('disfraz', (e, valor, pj) => {
 // 05-11 (_antes_disfraz_playa): con pj (claudia|claudia) es el disfraz de ese personaje: "chibi_disfraz_pj"[pj]
 // y la orden a Claudia lleva "pj" (no toca el disfraz de Claudia/Claudia)
 pj = String(pj || '').toLowerCase();
 if (DISFRACES_PJ[pj]) {
 const v = DISFRACES_PJ[pj].includes(String(valor)) ? String(valor) : '';
 if (PRUEBA) { const aj = leerAjustes(); guardarAjustes({ disfraz_pj: { ...(aj.disfraz_pj || {}), [pj]: v } }); }
 else {
 try { const cfg = leerJson(CONFIG); if (cfg) { cfg.chibi_disfraz_pj = { ...(cfg.chibi_disfraz_pj || {}), [pj]: v };
 fs.writeFileSync(CONFIG, JSON.stringify(cfg, null, 2)); } }
 catch (err) { log('no pude guardar chibi_disfraz_pj', err); }
 }
 try { fs.writeFileSync(ORDEN_CLAUDIA + '.tmp', JSON.stringify({ accion: 'disfraz_' + (v || 'no'), pj, t: Date.now() / 1000 }));
 fs.renameSync(ORDEN_CLAUDIA + '.tmp', ORDEN_CLAUDIA); } catch (err) { }
 log('disfraz de', pj, v || '(ninguno)', '(guardado)');
 return;
 }
 // 05-11 (_antes_navidad): + padoru (antes el menú lo guardaba como "") y navidad
 valor = DISFRACES_MIKU.includes(String(valor)) ? String(valor) : ''; // 06-11: + playa, invierno, pijama, uniforme
 if (PRUEBA) guardarAjustes({ disfraz: valor });
 else {
 try { const cfg = leerJson(CONFIG); if (cfg) { cfg.chibi_disfraz = valor; fs.writeFileSync(CONFIG, JSON.stringify(cfg, null, 2)); } }
 catch (err) { log('no pude guardar chibi_disfraz', err); }
 }
 try { fs.writeFileSync(ORDEN_CLAUDIA + '.tmp', JSON.stringify({ accion: 'disfraz_' + (valor || 'no'), t: Date.now() / 1000 }));
 fs.renameSync(ORDEN_CLAUDIA + '.tmp', ORDEN_CLAUDIA); } catch (err) { }
 log('disfraz', valor || '(ninguno)', '(guardado)');
 });
 // yandere\ y tsundere\: caras de cada personalidad (opcionales; si falta una se usa la normal)
 // claudia\ (25-10): Claudia Malfoid es otro PERSONAJE (26-10: estado_vivo "personaje"); se ve SOLO ella (ver chibi.js)
 // cantando\ (Claudia normal), <personalidad>\cantando\ y claudia\cantando\: poses al cantar ("canta X", Claudia o dúo)
 // halloween\ (+ hablando\, cantando\): disfraz de bruja (config.json "chibi_disfraz": "bruja"), mismos nombres
 const SUBCARPETAS_CHIBI = ['', 'bocas', 'hablando', 'variantes', 'yandere', 'tsundere',
 'cantando', 'yandere/cantando', 'tsundere/cantando', 'claudia/cantando', 'esperando', 'claudia/esperando',
 'halloween', 'halloween/hablando', 'halloween/cantando', 'halloween/brujita', // brujita\: caras de la personalidad brujita (25-10)
 'durmiendo', 'tsundere/durmiendo', 'yandere/durmiendo', 'halloween/durmiendo', // modo espera (25-10): 01..10.png
 'claudia', 'claudia/durmiendo', 'claudia/cantando', // Claudia (25-10): personaje propio, reemplaza a Claudia entera
 // 04-11: disfraz Padoru de Slytherin (config.json "chibi_disfraz": "padoru"); caras\ = todas sus caras _N
 'padoru', 'padoru/hablando', 'padoru/cantando', 'padoru/durmiendo', 'padoru/caras',
 // 04-11 (_antes_hojas): Claudia y la bruja esperando su turno a dúo; variantes de la bruja
 'claudia/esperando', 'halloween/esperando', 'halloween/variantes',
 'claudia/tsundere', 'claudia/yandere', 'claudia/brujita', // 04-11: personalidades de Claudia
 'sensei', 'claudia/sensei', // 04-11 (_antes_chibi_sensei): profesoras (Claudia sensei y Claudia sensei)
 // 05-11 (_antes_chibi_personalidades): kuudere, genki y mayordoma (Claudia y Claudia); lo que falte, la normal
 'kuudere', 'genki', 'mayordoma', 'claudia/kuudere', 'claudia/genki', 'claudia/mayordoma',
 // 05-11 (_antes_navidad): disfraz de Navidad (Padoru clásico rojo) de Claudia y de Claudia
 'navidad', 'navidad/caras', 'claudia/navidad',
 'claudia', // 05-11 (_antes_personajes): personaje de VOICEVOX (chibi.js OTROS_PJ)
 'claudia', 'claudia', // 05-11 (_antes_overlord): personajes de Overlord (chibi.js OTROS_PJ)
 'claudia/durmiendo', 'claudia/durmiendo', // 05-11: su modo espera (01..10, como Claudia)
 'claudia/playa', 'claudia/playa', // 05-11 (_antes_disfraz_playa): su disfraz de playa (chibi_disfraz_pj)
 'claudia/playa/durmiendo', 'claudia/playa/durmiendo', // 05-11 (_antes_playa_dormir): dormir con el traje de playa
 // 05-11 (_antes_pers_overlord): sus personalidades (si faltan las imágenes, chibi.js usa las normales)
 'claudia/tsundere', 'claudia/sensei', 'claudia/tsundere', 'claudia/sensei',
 // 06-11 (_antes_pers_nuevas_overlord): yandere tierna, genki, kuudere y mayordoma (en borrador al crearlas)
 'claudia/yandere', 'claudia/genki', 'claudia/kuudere', 'claudia/mayordoma',
 'claudia/yandere', 'claudia/genki', 'claudia/kuudere', 'claudia/mayordoma',
 // 05-11 (_antes_imgs_overlord): cantar, esperar su turno a dúo y la Claudia coqueta (variantes de su normal)
 'claudia/cantando', 'claudia/esperando', 'claudia/cantando', 'claudia/esperando', 'claudia/coqueta',
 // 06-11 (_antes_disfraces_nuevos): disfraces nuevos (Claudia, Claudia, Claudia, Claudia), canto de playa,
 // Claudia dormida y los extras del día a día (NUNCA la subcarpeta de pelo largo de claudia/extras)
 'playa', 'invierno', 'pijama', 'uniforme',
 'claudia/playa', 'claudia/invierno', 'claudia/pijama', 'claudia/uniforme',
 'claudia/navidad', 'claudia/bruja', 'claudia/invierno', 'claudia/pijama', 'claudia/uniforme',
 'claudia/navidad', 'claudia/bruja', 'claudia/invierno', 'claudia/pijama', 'claudia/uniforme',
 // 11-11 (_antes_ropaclima): ropa de lluvia (la pone el clima; estado_vivo "ropa_clima"; nunca se guarda)
 'lluvia', 'claudia/lluvia', 'claudia/lluvia', 'claudia/lluvia',
 'claudia/playa/cantando', 'claudia/playa/esperando', 'claudia/playa/cantando', 'claudia/playa/esperando',
 'claudia/durmiendo', 'extras', 'claudia/extras',
 // 24-11 (_antes_teto_pj): Kasane Claudia PERSONAJE (chibi.js OTROS_PJ; en borrador hasta tener imágenes). Mismos
 // nombres que claudia\ (LEEME_IMAGENES "TETO"). claudia\cantando\ y claudia\esperando\ ya existían (dúo con Claudia).
 'claudia', 'claudia/durmiendo', 'claudia/extras',
 'claudia/tsundere', 'claudia/yandere', 'claudia/brujita', 'claudia/sensei', 'claudia/kuudere', 'claudia/genki', 'claudia/mayordoma',
 'claudia/playa', 'claudia/navidad', 'claudia/bruja', 'claudia/padoru', 'claudia/invierno', 'claudia/pijama', 'claudia/uniforme',
 'claudia/panadera', 'claudia/lluvia', 'claudia/playa/durmiendo', 'claudia/playa/cantando', 'claudia/playa/esperando',
 // 25-11 (_antes_claude_pj): Claude (waifu) PERSONAJE, mismos nombres que claudia\ (sin panadera). Lo que falte
 // cae a la imagen base de claude\ (chibi.js, igual que Claudia).
 'claude', 'claude/durmiendo', 'claude/extras', 'claude/cantando', 'claude/esperando',
 'claude/tsundere', 'claude/yandere', 'claude/brujita', 'claude/sensei', 'claude/kuudere', 'claude/genki',
 'claude/mayordoma', 'claude/playa', 'claude/navidad', 'claude/bruja', 'claude/padoru', 'claude/invierno',
 'claude/pijama', 'claude/uniforme', 'claude/lluvia', 'claude/playa/durmiendo', 'claude/playa/cantando',
 'claude/playa/esperando', 'claude/astronoma', // 25-11 noche: + su disfraz propio (_antes_claude_extras)
 // 21-11 (_antes_bostezo_pjs): bostezos de noche de Claudia y Claudia (<pj>\extras\bostezando*.png)
 'claudia/extras', 'claudia/extras',
 // 11-11 (_antes_cantarpers): poses de canto con la ropa de cada personalidad de Claudia
 'sensei/cantando', 'kuudere/cantando', 'genki/cantando', 'mayordoma/cantando',
 // 11-11 (_antes_mascotas): mascotas de Claudia (las lee avatar3d\mascotas.js, no la caché de chibi.js)
 'mascotas/gato', 'mascotas/puerro', 'mascotas/murcielago', 'mascotas/dragon',
 // 25-11 (_antes_fondos): mascotas simples (una pose por variante: sentado.png / sentado_2.png)
 'mascotas/gatito', 'mascotas/conejo', 'mascotas/zorro', 'mascotas/pajaro',
 'normal']; // normal\: caras por emoción de la Claudia normal (al hablar feliz, triste...)
 // esperando\ y claudia\esperando\ (24-10): a dúo, la que no canta ese tramo espera su turno (micrófono bajado)
 // 12-11 (_antes_ventanas): poses para sentarse en las ventanas (las lee avatar3d\ventanas_paseo.js):
 // chibi\[<pj>\][<ropa>|<personalidad>\]ventanas\. NO se crean carpetas vacías: solo se leen/vigilan si existen.
 const SUBCARPETAS_VENTANAS = [];
 for (const pj of ['', 'claudia/', 'claudia/', 'claudia/', 'claudia/', 'claudia/', 'claudia/', 'claude/']) { // 24-11: + Claudia; 25-11: + Claude
 for (const r of ['', 'tsundere/', 'yandere/', 'kuudere/', 'genki/', 'mayordoma/', 'sensei/', 'brujita/', 'halloween/',
 'halloween/brujita/', 'padoru/', 'navidad/', 'playa/', 'invierno/', 'pijama/', 'uniforme/', 'lluvia/', 'bruja/']) SUBCARPETAS_VENTANAS.push(pj + r + 'ventanas');
 }
 // 12-11 (_antes_juegos_volviste): juegos\, emociones\ y saludo\ de cada personaje (y personalidad, si algún día
 // trae las suyas). Las lee avatar3d\juegos_chibi.js; como las de ventanas, solo si la carpeta existe.
 for (const pj of ['', 'claudia/', 'claudia/', 'claudia/', 'claudia/', 'claudia/', 'claude/']) { // 24-11: + Claudia; 25-11: + Claude
 for (const r of ['', 'tsundere/', 'yandere/', 'kuudere/', 'genki/', 'mayordoma/', 'sensei/', 'halloween/brujita/']) {
 for (const c of ['juegos', 'emociones', 'saludo']) SUBCARPETAS_VENTANAS.push(pj + r + c);
 }
 }
 // 12-11 (_antes_vidachibi): pausa_activa\, vida_propia\ y teclado\ de cada personaje (las lee avatar3d\actividades.js;
 // solo si la carpeta existe)
 for (const pj of ['', 'claudia/', 'claudia/', 'claudia/', 'claudia/', 'claudia/', 'claude/']) { // 24-11: + Claudia; 25-11: + Claude
 for (const c of ['pausa_activa', 'vida_propia', 'teclado']) SUBCARPETAS_VENTANAS.push(pj + c);
 }
 // 24-11 (_antes_lalapipi): cuadros del meme "La La La Pi Pi Pi" (la_NN, pi_NN, extra_NN...; los lee
 // avatar3d\lalapipi_chibi.js). chibi\lalapipi\ se crea vacía para poder vigilarla: los cuadros nuevos entran solos.
 try { fs.mkdirSync(path.join(CHIBI_DIR, 'lalapipi'), { recursive: true }); } catch (err) { }
 // 25-11 (_antes_lalapipi_meme): + chibi\lalapipi_meme\ = los cuadros del video original (config `lalapipi_cuadros`
 // "meme" | "propios"; herramientas\lalapipi_cuadros.py). Solo se lista si existe (no se crea).
 SUBCARPETAS_VENTANAS.push('lalapipi', 'claudia/lalapipi', 'lalapipi_meme');
 // 25-11 tarde (_antes_lalapipi_teto): la versión de Claudia (chibi\claudia\lalapipi_meme\ del video, o claudia\lalapipi\)
 SUBCARPETAS_VENTANAS.push('claudia/lalapipi_meme', 'claudia/lalapipi');
 SUBCARPETAS_VENTANAS.push('lalapipi_4'); // 25-11 noche (_antes_lalapipi_4): las 4 del video (2x2)
 SUBCARPETAS_VENTANAS.push('maitake'); // 25-11 (_antes_maitake): hongos del meme (maitake_chibi.js)
 // 26-11 (_antes_memes): memes nuevos (meme_chibi.js): chibi\memes\<meme>\<pj>\01..10.png. Se listan TODAS las
 // carpetas que hay en chibi\memes\ AL MOMENTO de pedir la lista (un meme nuevo = carpeta nueva, sin tocar código
 // ni reabrir Claudia). No se vigilan: meme_chibi.js las lee al empezar cada meme.
 const subMemes = () => {
 const out = [];
 try {
 const raizMemes = path.join(CHIBI_DIR, 'memes');
 for (const m of fs.readdirSync(raizMemes, { withFileTypes: true })) {
 if (!m.isDirectory()) continue;
 for (const p of fs.readdirSync(path.join(raizMemes, m.name), { withFileTypes: true })) {
 if (!p.isDirectory()) continue;
 if (m.name !== 'miradas') { // (memes\miradas\<pj> va más abajo)
 out.push('memes/' + m.name + '/' + p.name);
 // 28-11 (_antes_beam_ropa): cuadros con la ropa de un disfraz/personalidad, chibi\memes\<meme>\<pj>\<ropa>\
 // (hoy solo el beam; meme_chibi.js los usa si la chibi lleva esa ropa y están completos)
 for (const r of fs.readdirSync(path.join(raizMemes, m.name, p.name), { withFileTypes: true })) {
 if (r.isDirectory()) out.push('memes/' + m.name + '/' + p.name + '/' + r.name);
 }
 continue;
 }
 // 26-11 (_antes_mareo_skins): miradas por ropa, chibi\memes\miradas\<pj>\<ropa>\01..10.png (miku_viva.js)
 for (const r of fs.readdirSync(path.join(raizMemes, m.name, p.name), { withFileTypes: true })) {
 if (r.isDirectory()) out.push('memes/miradas/' + p.name + '/' + r.name);
 }
 }
 }
 } catch (err) { }
 return out;
 };
 // 26-11 (_antes_viva): miradas y parpadeo (miku_viva.js): chibi\memes\miradas\<pj>\01..10.png (solo las que existan)
 for (const pj of ['claudia', 'claudia', 'claudia', 'claudia', 'claudia', 'claude', 'claudia']) SUBCARPETAS_VENTANAS.push('memes/miradas/' + pj);
 // 25-11 (_antes_fondos): Claudia canta y duerme con la ropa de su personalidad (claudia\<pers>\cantando\ y
 // \durmiendo\, 01..10; la que no tenga carpeta usa las normales). Van aquí (no en SUBCARPETAS_CHIBI) para no crear
 // carpetas vacías (genki y mayordoma aún no tienen): se listan siempre y se vigilan si existen. Las lee chibi.js.
 for (const p of ['tsundere', 'yandere', 'brujita', 'sensei', 'kuudere', 'genki', 'mayordoma']) {
 SUBCARPETAS_VENTANAS.push('claudia/' + p + '/cantando', 'claudia/' + p + '/durmiendo');
 }
 // 26-11 tarde (_antes_chibi_tarde): disfraces de Claudia padoru y bruja (claudia\padoru\, claudia\bruja\) y
 // cantar/dormir/esperar con la ropa del disfraz (claudia\<playa|padoru|bruja>\cantando|durmiendo|esperando\)
 SUBCARPETAS_VENTANAS.push('claudia/padoru', 'claudia/bruja');
 for (const p of ['playa', 'padoru', 'bruja']) {
 SUBCARPETAS_VENTANAS.push('claudia/' + p + '/cantando', 'claudia/' + p + '/durmiendo', 'claudia/' + p + '/esperando');
 }
 // 01-12 (_antes_chatgpt_ultimo): + espera a dúo de sus personalidades y canto/sueño/espera de navidad, pijama,
 // invierno, uniforme y lluvia (hojas ChatGPT del 01-12; chibi.js ya las lee)
 for (const p of ['tsundere', 'yandere', 'brujita', 'sensei', 'kuudere', 'genki', 'mayordoma']) SUBCARPETAS_VENTANAS.push('claudia/' + p + '/esperando');
 for (const p of ['navidad', 'pijama', 'invierno', 'uniforme', 'lluvia']) {
 SUBCARPETAS_VENTANAS.push('claudia/' + p + '/cantando', 'claudia/' + p + '/durmiendo', 'claudia/' + p + '/esperando');
 }
 // 26-11 (_antes_chatgpt): imágenes de ChatGPT del 26-11 (informes\Imagenes y avatar\pedidos_chatgpt_20261126.md).
 // Igual que arriba: se listan siempre, no se crean, se vigilan si existen (al aparecer la carpeta: reabrir Claudia).
 // - Claudia duerme con la ropa de su personalidad (sensei/kuudere/genki/mayordoma\durmiendo\) y canta/espera/duerme
 // con la de su disfraz (<disfraz>\cantando|esperando|durmiendo\; pijama de noche incluido)
 for (const p of ['sensei', 'kuudere', 'genki', 'mayordoma']) SUBCARPETAS_VENTANAS.push(p + '/durmiendo');
 for (const d of ['playa', 'invierno', 'uniforme', 'lluvia', 'navidad', 'pijama', 'padoru', 'halloween']) {
 SUBCARPETAS_VENTANAS.push(d + '/cantando', d + '/esperando', d + '/durmiendo');
 }
 // - Claudia, Claudia, Claudia y Claude: cantar, esperar y dormir con la ropa de cada disfraz y personalidad
 // (<pj>\<clave>\cantando|esperando|durmiendo\) + brujita y padoru nuevos de Claudia/Claudia + ventanas de panadera
 for (const pj of ['claudia', 'claudia', 'claudia', 'claude']) {
 for (const c of ['playa', 'navidad', 'bruja', 'invierno', 'pijama', 'uniforme', 'lluvia', 'padoru', 'panadera',
 'astronoma', 'tsundere', 'sensei', 'yandere', 'genki', 'kuudere', 'mayordoma', 'brujita']) {
 SUBCARPETAS_VENTANAS.push(pj + '/' + c + '/cantando', pj + '/' + c + '/esperando', pj + '/' + c + '/durmiendo');
 }
 }
 SUBCARPETAS_VENTANAS.push('claudia/brujita', 'claudia/padoru', 'claudia/brujita', 'claudia/padoru', 'claudia/panadera/ventanas');
 // 27-11 (_antes_instrumentos): instrumentos de las partes sin voz de las canciones (instrumentos_chibi.js):
 // chibi\instrumentos\<pj>\<instrumento>\01..NN.png. Como los memes: se listan las que haya AL PEDIR la lista (no se
 // crean ni se vigilan; la chibi relee al empezar cada canción).
 const subInstrumentos = () => {
 const out = [];
 try {
 const raiz = path.join(CHIBI_DIR, 'instrumentos');
 for (const p of fs.readdirSync(raiz, { withFileTypes: true })) {
 if (!p.isDirectory()) continue;
 for (const i of fs.readdirSync(path.join(raiz, p.name), { withFileTypes: true })) {
 if (i.isDirectory()) out.push('instrumentos/' + p.name + '/' + i.name);
 }
 }
 } catch (err) { }
 return out;
 };
 ipcMain.handle('chibiLista', () => {
 const res = {};
 for (const sub of [...SUBCARPETAS_CHIBI, ...SUBCARPETAS_VENTANAS, ...subMemes(), ...subInstrumentos()]) { // 26-11: + memes; 27-11: + instrumentos
 try {
 for (const f of fs.readdirSync(path.join(CHIBI_DIR, sub))) {
 if (f.toLowerCase().endsWith('.png')) res[(sub ? sub + '/' : '') + f] = fs.statSync(path.join(CHIBI_DIR, sub, f)).mtimeMs;
 }
 } catch (err) { }
 }
 // 26-12: paquetes de personaje (chibi\<clave>\...): se listan sus PNG (raíz y subcarpetas de un nivel)
 for (const pj of otrosPersonajes()) {
 try {
 for (const f of fs.readdirSync(path.join(CHIBI_DIR, pj), { withFileTypes: true })) {
 if (f.isFile() && f.name.toLowerCase().endsWith('.png')) res[pj + '/' + f.name] = fs.statSync(path.join(CHIBI_DIR, pj, f.name)).mtimeMs;
 else if (f.isDirectory()) {
 try {
 for (const g of fs.readdirSync(path.join(CHIBI_DIR, pj, f.name))) {
 if (g.toLowerCase().endsWith('.png')) res[pj + '/' + f.name + '/' + g] = fs.statSync(path.join(CHIBI_DIR, pj, f.name, g)).mtimeMs;
 }
 } catch (err) { }
 }
 }
 } catch (err) { }
 }
 return res;
 });
 // 06-11 (_antes_optim_carga): lectura asíncrona (chibi.js pide 8 a la vez; readFileSync las ponía en fila)
 ipcMain.handle('chibiImagen', async (e, rel) => {
 const ruta = path.resolve(CHIBI_DIR, String(rel || ''));
 // 25-11 (_antes_fondos): + .webp solo de chibi\fondos\ (fondo detrás de la chibi, avatar3d\fondo_chibi.js)
 const webp = ruta.toLowerCase().endsWith('.webp') && ruta.startsWith(path.join(CHIBI_DIR, 'fondos') + path.sep);
 if (!ruta.startsWith(CHIBI_DIR + path.sep) || !(ruta.toLowerCase().endsWith('.png') || webp)) return null;
 try { return await fs.promises.readFile(ruta); } catch (err) { return null; }
 });
 // 26-11 (_antes_memoria_electron): la misma regla de seguridad (solo .png de chibi\ y .webp de chibi\fondos\) para
 // el protocolo chibi:// y el "calentado" de la precarga. chibi.js usa J.chibiUrl (preload.js) para su caché
 // principal; los módulos chicos (mascotas, meme, juegos...) siguen con chibiImagen (sus Blob duran poco o pesan poco).
 const rutaChibi = (rel) => {
 const ruta = path.resolve(CHIBI_DIR, String(rel || ''));
 const webp = ruta.toLowerCase().endsWith('.webp') && ruta.startsWith(path.join(CHIBI_DIR, 'fondos') + path.sep);
 return ruta.startsWith(CHIBI_DIR + path.sep) && (ruta.toLowerCase().endsWith('.png') || webp) ? ruta : null;
 };
 // 14-12 (_antes_femme_avatar): avatar de VIDEO de Claudia: avatar3d\claudia\<clip>.webm + animaciones.json, por el
 // mismo protocolo (chibi://claudia/<archivo>). El <video> los lee del disco; no se copian a la memoria.
 const FEM_DIR = path.join(CARPETA, 'claudia');
 const rutaFemme = (rel) => {
 const ruta = path.resolve(FEM_DIR, String(rel || ''));
 const ext = path.extname(ruta).toLowerCase();
 return ruta.startsWith(FEM_DIR + path.sep) && (ext === '.webm' || ext === '.json') ? ruta : null;
 };
 try {
 require('electron').protocol.handle('chibi', async (req) => {
 let ruta = null, tipo = '';
 try {
 const u = new URL(req.url);
 if (u.hostname === 'img') {
 ruta = rutaChibi(decodeURIComponent(u.pathname.replace(/^\/+/, '')));
 tipo = ruta && ruta.toLowerCase().endsWith('.webp') ? 'image/webp' : 'image/png';
 } else if (u.hostname === 'claudia') { // 14-12: clips WebM y el mapa de Claudia
 ruta = rutaFemme(decodeURIComponent(u.pathname.replace(/^\/+/, '')));
 tipo = ruta && ruta.toLowerCase().endsWith('.json') ? 'application/json' : 'video/webm';
 }
 } catch (err) { }
 if (!ruta) return new Response(null, { status: 404 });
 try {
 const datos = await fs.promises.readFile(ruta);
 return new Response(datos, { headers: { 'content-type': tipo,
 'access-control-allow-origin': '*', 'cache-control': 'no-store' } });
 } catch (err) { return new Response(null, { status: 404 }); }
 });
 } catch (err) { log('chibi: no pude registrar el protocolo chibi://', err); }
 // precarga: lee el archivo una vez (queda en la caché de disco de Windows) sin guardar nada; devuelve su tamaño
 // o 0 si no existe. Un solo búfer reutilizado (lo leído no se usa, da igual que dos lecturas lo compartan).
 const bufCalentar = Buffer.allocUnsafe(1 << 20);
 ipcMain.handle('chibiCalentar', async (e, rel) => {
 const ruta = rutaChibi(rel);
 if (!ruta) return 0;
 let fh = null, tam = 0;
 try {
 fh = await fs.promises.open(ruta, 'r');
 for (;;) { const { bytesRead } = await fh.read(bufCalentar, 0, bufCalentar.length, null); if (!bytesRead) break; tam += bytesRead; }
 } catch (err) { tam = 0; } finally { if (fh) try { await fh.close(); } catch (err) { } }
 return tam;
 });
 let avisoChibi = null;
 for (const sub of SUBCARPETAS_CHIBI) {
 try {
 fs.mkdirSync(path.join(CHIBI_DIR, sub), { recursive: true });
 fs.watch(path.join(CHIBI_DIR, sub), () => {
 clearTimeout(avisoChibi);
 avisoChibi = setTimeout(() => { if (chibi) enviar('chibiCambio', {}); }, 600);
 });
 } catch (err) { log('no puedo vigilar chibi\\' + sub, err); }
 }
 for (const sub of SUBCARPETAS_VENTANAS) { // 12-11: solo las que ya existen (ventanas_paseo.js relee al salir)
 try {
 if (!fs.existsSync(path.join(CHIBI_DIR, sub))) continue;
 fs.watch(path.join(CHIBI_DIR, sub), () => {
 clearTimeout(avisoChibi);
 avisoChibi = setTimeout(() => { if (chibi) enviar('chibiCambio', {}); }, 600);
 });
 } catch (err) { }
 }
 ipcMain.on('pantalla', (e, valor) => llevarAPantalla(String(valor || ''))); // menú de Claudia: "Pantalla de Claudia"
 ipcMain.handle('cursor', () => screen.getCursorScreenPoint());
 ipcMain.on('mover', (e, x, y) => {
 if (!ventana || partida) return; // 12-11: en la partida de LoL no se mueve
 const b = base();
 const [nx, ny] = dentroDePantalla(x, y, b.width, b.height);
 ventana.setBounds({ x: nx - ex, y: ny - ex, width: b.width + 2 * ex, height: b.height + 2 * ex });
 });
 // 30-11 (_antes_gancho_mouse): MOUSE DE TODO EL PC TRABADO. Antes era setIgnoreMouseEvents(si, { forward: true }):
 // en Windows "forward" instala un gancho global de mouse (WH_MOUSE_LL) en este proceso y CADA movimiento del mouse
 // del PC esperaba al hilo principal de Electron (con prioridad baja). Ahora se ignora sin forward y, SOLO mientras
 // ignora (y sin partida de LoL, visible), un temporizador lee la posición del puntero (screen.getCursorScreenPoint,
 // sin ganchos) y, si está dentro de la ventana y se movió, la manda a la página por 'raton_sobre' (coordenadas CSS de
 // la página + de pantalla). La página decide igual que con su mousemove si vuelve a atrapar el mouse. Cuando atrapa,
 // los mousemove normales llegan solos. config.json "raton_sondeo_ms" (50; 20-200).
 ipcMain.on('ignorar', (e, si) => { if (ventana && !partida) { ventana.setIgnoreMouseEvents(!!si); ratonIgnorado = !!si; } });
 {
 let msSondeo = 50;
 try { const v = Number((leerJson(CONFIG) || {}).raton_sondeo_ms); if (Number.isFinite(v) && v > 0) msSondeo = Math.max(20, Math.min(200, v)); } catch (e) { }
 let antX = null, antY = null, antT = 0;
 setInterval(() => {
 if (!ratonIgnorado || partida || !ventana || ventana.isDestroyed()) { antX = null; return; }
 if (!ventana.isVisible() || ventana.isMinimized() || ventana.webContents.isLoading()) { antX = null; return; }
 const p = screen.getCursorScreenPoint(), b = ventana.getBounds();
 if (p.x < b.x || p.y < b.y || p.x >= b.x + b.width || p.y >= b.y + b.height) { antX = null; return; } // fuera: nada
 const ahora = Date.now();
 if (p.x === antX && p.y === antY && ahora - antT < 300) return; // quieto encima: repite cada 300 ms (Claudia camina)
 antX = p.x; antY = p.y; antT = ahora;
 let z = 1; try { z = ventana.webContents.getZoomFactor() || 1; } catch (e) { }
 // puntos de pantalla (DIP) -> coordenadas CSS de la página (clientX/clientY); sx/sy = como e.screenX/screenY
 enviar('raton_sobre', { x: (p.x - b.x) / z, y: (p.y - b.y) / z, sx: p.x, sy: p.y });
 }, msSondeo);
 }
 ipcMain.on('guardar', (e, cambios) => guardarAjustes(cambios));
 ipcMain.on('tamano', (e, nombre) => {
 if (!ventana || !TAMANOS[nombre] || partida) return;
 const b = base();
 const [nw, nh] = tamVentana(nombre);
 ex = 0;
 ventana.setBounds({ x: Math.round(b.x + (b.width - nw) / 2), y: b.y + b.height - nh, width: nw, height: nh });
 guardarAjustes({ tamano: nombre });
 enviar('redimensionado', { w: nw, h: nh });
 });
 // menú de Claudia en su propia ventana (ver abrirMenuWin)
 ipcMain.on('menuAbrir', (e, datos) => { abrirMenuWin(datos).catch(err => log('menu', err)); });
 ipcMain.on('menuCerrar', () => cerrarMenuWin());
 ipcMain.on('menuElegido', (e, i, sigue) => { if (!sigue) cerrarMenuWin(); enviar('menuElegido', Number(i)); });
 ipcMain.on('ocultar', () => { cerrarMenuWin(); if (ventana) ventana.hide(); if (globo && !globo.isDestroyed()) globo.hide(); globoTexto = ''; ocultarGloboEstado(); });
 ipcMain.on('salir', () => app.quit());
 ipcMain.on('log', (e, txt) => log('pagina', txt));
 ipcMain.on('globoDuo', (e, dx) => { // chibi a dúo: dónde está Claudia respecto de Claudia (0 = sin dúo)
 const n = Math.max(-600, Math.min(600, Math.round(Number(dx) || 0)));
 if (n !== globoDuoDx) { globoDuoDx = n; if (globoTexto) ubicarGlobo(); }
 });
 });

 app.on('window-all-closed', () => { /* sigue vivo: puede estar en modo 2D esperando un cambio de voz */ });
}

// Idioma de la interfaz para los preload (config.json "idioma_interfaz": "en" o "es")
require('electron').ipcMain.on('idioma-interfaz', e => {
  try {
    const cfg = JSON.parse(require('fs').readFileSync(require('path').join(__dirname, '..', 'config.json'), 'utf8').replace(/^\uFEFF/, ''));
    e.returnValue = String(cfg.idioma_interfaz || 'en').toLowerCase() === 'es' ? 'es' : 'en';
  } catch (x) { e.returnValue = 'en'; }
});
