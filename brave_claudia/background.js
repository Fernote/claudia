// Claudia (Claudia) - control de Brave. Extension PRIVADA (sin publicar) del modo desarrollador de Claudia.
//
// Solo recibe ordenes por mensajeria nativa (native messaging) desde el host local de Claudia
// (com.claudia.asistente -> brave_claudia\claude_host.bat). No escucha a paginas web ni a otras extensiones, no tiene
// scripts permanentes en las paginas y no tiene permisos de historial, cookies, contrasenas, descargas ni
// extensiones. La guardia de verdad corre en Claudia (brave_seguridad.py); esta es la SEGUNDA barrera: rechaza
// por su cuenta lo prohibido (brave://, chrome://, bancos, cobros, campos de contrasena o tarjeta, descargas),
// con la lista editable bloqueados.json. Nunca simula teclado ni mouse: navega con chrome.tabs y en la pagina
// usa el DOM (scroll, leer, element.click(), value).
'use strict';

const HOST = 'com.claudia.asistente';
const VERSION = chrome.runtime.getManifest().version;
let puerto = null;
let reintento = null;

// ------------------------------------------------------------------ conexion con el host de Claudia
function conectar() {
 if (puerto) return;
 try {
 puerto = chrome.runtime.connectNative(HOST);
 } catch (e) {
 puerto = null;
 programar();
 return;
 }
 puerto.onMessage.addListener(alRecibir);
 puerto.onDisconnect.addListener(() => {
 void chrome.runtime.lastError; // "host not found" si Claudia no lo registro: se reintenta despues
 puerto = null;
 programar();
 });
 puerto.postMessage({tipo: 'hola', version: VERSION});
}

function programar() {
 if (reintento) return;
 reintento = setTimeout(() => { reintento = null; conectar(); }, 15000);
}

chrome.runtime.onStartup.addListener(conectar);
chrome.runtime.onInstalled.addListener(conectar);
chrome.alarms.create('claude-vigilar', {periodInMinutes: 1});
chrome.alarms.onAlarm.addListener(a => { if (a.name === 'claude-vigilar') conectar(); });
conectar();

function alRecibir(msg) {
 if (!msg || msg.tipo !== 'pedido') return;
 const id = msg.id;
 hacer(String(msg.accion || ''), msg.datos || {})
 .then(r => responder(id, r))
 .catch(e => responder(id, {ok: false, error: 'fallo', detalle: String(e && e.message || e).slice(0, 200)}));
}

function responder(id, r) {
 try {
 if (puerto) puerto.postMessage(Object.assign({tipo: 'respuesta', id: id}, r));
 } catch (e) { /* el host se fue */ }
}

// ------------------------------------------------------------------ reglas (segunda barrera)
async function lista() {
 try {
 const r = await fetch(chrome.runtime.getURL('bloqueados.json'), {cache: 'no-store'});
 return await r.json();
 } catch (e) {
 return {bancos: [], palabras_banco_en_dominio: ['banco', 'bank'], cobros: [], rutas_cobro: ['checkout', 'cart', 'carrito'],
 extensiones: ['chromewebstore.google.com', 'chrome.google.com/webstore'], contrasenas: [], archivos: ['exe', 'msi', 'zip'],
 palabras_cobro: ['comprar', 'pagar', 'checkout'], palabras_descarga: ['descargar', 'download'],
 palabras_publicar: ['publicar', 'enviar', 'comentar']};
 }
}

function enLista(hostRuta, dominios) {
 for (const d of dominios || []) {
 const x = String(d).toLowerCase();
 if (x.includes('/')) {
 if (hostRuta === x || hostRuta.startsWith(x + '/') || hostRuta.startsWith(x)) return true;
 } else {
 const host = hostRuta.split('/')[0];
 if (host === x || host.endsWith('.' + x)) return true;
 }
 }
 return false;
}

// Motivo (texto) si la direccion esta prohibida, o null. Igual que brave_seguridad.motivo_url en Python.
function motivoUrl(url, B) {
 let u = String(url || '').trim();
 if (!u) return null;
 const esq = (u.match(/^([a-z][a-z0-9+.-]*):/i) || [])[1];
 const e = (esq || '').toLowerCase();
 if (['brave', 'chrome', 'about', 'edge', 'chrome-extension', 'brave-extension', 'chrome-untrusted', 'devtools', 'opera', 'vivaldi'].includes(e))
 return 'ajustes o paginas internas de Brave';
 if (e && e !== 'http' && e !== 'https') return 'archivos o direcciones que no son paginas web';
 if (!e) u = 'https://' + u;
 let p;
 try { p = new URL(u); } catch (x) { return 'una direccion que no se entiende'; }
 const host = p.hostname.toLowerCase().replace(/\.+$/, '').replace(/^www\./, '');
 const ruta = decodeURIComponent(p.pathname || '/').toLowerCase();
 const hr = host + ruta.replace(/\/+$/, '');
 if (enLista(hr, B.extensiones)) return 'instalar o quitar extensiones';
 if (enLista(hr, B.contrasenas)) return 'contrasenas guardadas';
 if (enLista(hr, B.bancos)) return 'paginas de bancos';
 if (enLista(hr, B.cobros)) return 'cobros, compras o datos de tarjetas';
 if ((B.palabras_banco_en_dominio || []).some(w => host.includes(w))) return 'paginas de bancos';
 const segs = ruta.split(/[\/?#]+/).filter(Boolean);
 if ((B.rutas_cobro || []).some(r => segs.includes(r))) return 'cobros, compras o datos de tarjetas';
 const ext = (ruta.match(/\.([a-z0-9]{1,10})$/) || [])[1];
 if (ext && (B.archivos || []).includes(ext)) return 'descargar y abrir archivos';
 return null;
}

function prohibido(motivo) {
 return {ok: false, error: 'prohibido', motivo: motivo};
}

// ------------------------------------------------------------------ pestanas
function info(t) {
 return t ? {id: t.id, ventana: t.windowId, url: t.url || t.pendingUrl || '', titulo: t.title || '', activa: !!t.active} : null;
}

async function activa() {
 let [t] = await chrome.tabs.query({active: true, lastFocusedWindow: true});
 if (!t) [t] = await chrome.tabs.query({active: true});
 if (!t) throw new Error('sin pestana activa');
 return t;
}

async function enPagina(tabId, func, args) {
 const r = await chrome.scripting.executeScript({target: {tabId: tabId}, func: func, args: args || []});
 return r && r[0] ? r[0].result : null;
}

// ------------------------------------------------------------------ funciones que corren DENTRO de la pagina
// (cada una se copia sola a la pagina: no pueden usar nada de afuera)

function pagLeer(max) {
 const cands = Array.from(document.querySelectorAll('article, main, [role=main], #content, #main'));
 const total = (document.body && document.body.innerText) || '';
 let mejor = null, largo = 0;
 for (const e of cands) {
 const t = e.innerText || '';
 if (t.length > largo) { mejor = e; largo = t.length; }
 }
 let texto = (mejor && largo > 400 && largo > total.length * 0.25) ? mejor.innerText : total;
 texto = texto.replace(/[ \t]+/g, ' ').replace(/\n\s*\n\s*\n+/g, '\n\n').trim();
 return {titulo: document.title, url: location.href, texto: texto.slice(0, max), largo: texto.length};
}

function pagDesplazar(dir, veces) {
 const se = document.scrollingElement || document.documentElement;
 let el = se;
 if (!(se.scrollHeight > se.clientHeight + 20)) {
 let area = 0;
 const todos = document.querySelectorAll('div, main, section, article, ytd-app, [role=main]');
 for (let i = 0; i < todos.length && i < 6000; i++) {
 const e = todos[i];
 if (e.scrollHeight > e.clientHeight + 20) {
 const oy = getComputedStyle(e).overflowY;
 if (oy === 'auto' || oy === 'scroll' || oy === 'overlay') {
 const r = e.getBoundingClientRect();
 const a = r.width * r.height;
 if (a > area) { area = a; el = e; }
 }
 }
 }
 }
 const alto = el === se ? window.innerHeight : el.clientHeight;
 const antes = el.scrollTop;
 if (dir === 'inicio') el.scrollTo({top: 0, behavior: 'instant'});
 else if (dir === 'final') el.scrollTo({top: el.scrollHeight, behavior: 'instant'});
 else el.scrollBy({top: (dir === 'subir' ? -1 : 1) * alto * 0.85 * Math.max(1, Math.min(10, veces || 1)), behavior: 'instant'});
 return {antes: antes, despues: el.scrollTop, maximo: el.scrollHeight - el.clientHeight};
}

function pagHistorial(que) {
 const nav = window.navigation;
 // canGoBack solo ve las paginas del mismo sitio: si dice que no, se prueba igual desde afuera
 if (nav && (que === 'atras' ? nav.canGoBack : nav.canGoForward) === true) {
 if (que === 'atras') history.back(); else history.forward();
 return {hecho: true};
 }
 return {hecho: null};
}

function pagHistorialCiego(que) {
 if (que === 'atras') history.back(); else history.forward();
 return true;
}

function pagBuscar(q, indice) {
 const norm = s => String(s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '');
 const nq = norm(q).replace(/\s+/g, ' ').trim();
 if (!nq || !document.body) return {total: 0};
 const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, {acceptNode: n => {
 const p = n.parentElement;
 if (!p || /^(SCRIPT|STYLE|NOSCRIPT|TEXTAREA|TEMPLATE)$/.test(p.tagName)) return NodeFilter.FILTER_REJECT;
 return NodeFilter.FILTER_ACCEPT;
 }});
 const hallados = [];
 while (w.nextNode() && hallados.length < 300) {
 const n = w.currentNode;
 const t = norm(n.nodeValue).replace(/\s/g, ' ');
 let i = t.indexOf(nq);
 while (i >= 0 && hallados.length < 300) {
 if (n.parentElement.getClientRects().length) hallados.push([n, i]);
 i = t.indexOf(nq, i + 1);
 }
 }
 if (!hallados.length) return {total: 0};
 const k = Math.max(0, indice || 0) % hallados.length;
 const [n, i] = hallados[k];
 try {
 const r = document.createRange();
 r.setStart(n, Math.min(i, n.nodeValue.length));
 r.setEnd(n, Math.min(i + nq.length, n.nodeValue.length));
 n.parentElement.scrollIntoView({block: 'center', behavior: 'instant'});
 const s = window.getSelection();
 s.removeAllRanges();
 s.addRange(r);
 } catch (e) { /* solo marcar */ }
 const v = n.nodeValue;
 return {total: hallados.length, indice: k, contexto: v.slice(Math.max(0, i - 60), i + nq.length + 80).replace(/\s+/g, ' ').trim()};
}

// Describe botones, enlaces y campos. B = bloqueados.json (palabras). q = texto pedido; tipo = 'clic' | 'campo'
// | 'formulario' | 'ref'. Marca los elementos con data-claude-ref para el segundo paso (clic / escribir / enviar).
function pagUbicar(tipo, q, B, ref) {
 const norm = s => String(s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/\s+/g, ' ').trim();
 const palabra = (t, lista) => (lista || []).some(p => new RegExp('(^|[^a-z0-9])' + norm(p).replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '($|[^a-z0-9])').test(t));
 const visible = e => {
 const r = e.getBoundingClientRect();
 if (r.width < 2 || r.height < 2) return false;
 const cs = getComputedStyle(e);
 return cs.visibility !== 'hidden' && cs.display !== 'none' && Number(cs.opacity) > 0.05;
 };
 const marcar = e => {
 let r = e.getAttribute('data-claude-ref');
 if (!r) { r = 'm' + Math.random().toString(36).slice(2, 10); e.setAttribute('data-claude-ref', r); }
 return r;
 };
 const SENSIBLE = /pass|contrasen|clave|\bpin\b|cvv|cvc|csc|tarjeta|card|ccnum|cc-|iban|security.?code|codigo de seguridad|otp|one-time|token/;
 const campoSensible = e => {
 const tp = (e.getAttribute('type') || '').toLowerCase();
 if (tp === 'password') return true;
 const ac = (e.getAttribute('autocomplete') || '').toLowerCase();
 if (/cc-|password|one-time-code/.test(ac)) return true;
 const et = norm([e.name, e.id, e.getAttribute('aria-label'), e.getAttribute('placeholder'), etiquetaDe(e)].join(' '));
 return SENSIBLE.test(et);
 };
 const formSensible = f => !!f && Array.from(f.querySelectorAll('input, textarea, select')).some(campoSensible);
 function etiquetaDe(e) {
 const partes = [];
 if (e.labels) for (const l of e.labels) partes.push(l.innerText || '');
 const lb = e.getAttribute('aria-labelledby');
 if (lb) for (const id of lb.split(/\s+/)) { const x = document.getElementById(id); if (x) partes.push(x.innerText || ''); }
 partes.push(e.getAttribute('aria-label') || '', e.getAttribute('placeholder') || '', e.getAttribute('title') || '');
 return partes.join(' ').replace(/\s+/g, ' ').trim();
 }
 const textoDe = e => (e.innerText || e.value || e.getAttribute('aria-label') || e.getAttribute('title') ||
 ((e.querySelector && e.querySelector('img[alt]')) || {}).alt || '').replace(/\s+/g, ' ').trim();
 const puntaje = (cand, nq) => {
 if (!nq || !cand) return 0;
 if (cand === nq) return 100;
 if (cand.startsWith(nq)) return 80;
 if (cand.includes(nq)) return 60;
 const ps = nq.split(' ').filter(x => x.length > 2);
 if (ps.length && ps.every(x => cand.includes(x))) return 40;
 return 0;
 };
 function describirClic(e) {
 const t = textoDe(e);
 const nt = norm(t + ' ' + (e.getAttribute('aria-label') || ''));
 const tag = e.tagName.toLowerCase();
 const a = e.closest('a[href]');
 const href = a ? a.href : '';
 const form = e.form || e.closest('form');
 const tp = (e.getAttribute('type') || '').toLowerCase();
 const envia = !!form && ((tag === 'button' && (tp === '' || tp === 'submit')) || (tag === 'input' && (tp === 'submit' || tp === 'image')));
 let otro = false;
 try { otro = !!href && /^https?:/.test(href) && new URL(href).hostname.replace(/^www\./, '') !== location.hostname.replace(/^www\./, ''); } catch (x) { /* */ }
 return {ref: marcar(e), texto: t.slice(0, 100), etiqueta: tag, href: href.slice(0, 500), envia: envia,
 publica: palabra(nt, B.palabras_publicar), cobro: palabra(nt, B.palabras_cobro),
 descarga: !!(a && a.hasAttribute('download')) || palabra(nt, B.palabras_descarga),
 sensible: formSensible(form), campo_sensible: (tag === 'input' || tag === 'textarea') && campoSensible(e),
 otro_sitio: otro, form_accion: form ? String(form.action || '').slice(0, 500) : '',
 form_metodo: form ? String(form.method || 'get').toLowerCase() : ''};
 }
 function describirCampo(e) {
 const form = e.form || e.closest('form');
 return {ref: marcar(e), etiqueta: etiquetaDe(e).slice(0, 100) || e.name || e.id || '', tipo: (e.getAttribute('type') || e.tagName).toLowerCase(),
 nombre: (e.name || e.id || '').slice(0, 60), sensible: campoSensible(e), form_sensible: formSensible(form),
 form_accion: form ? String(form.action || '').slice(0, 500) : '', valor_largo: String(e.value || e.innerText || '').length};
 }
 function describirForm(f) {
 const campos = Array.from(f.querySelectorAll('input, textarea, select')).filter(x => visible(x) && (x.type || '') !== 'hidden');
 const b = f.querySelector('button[type=submit], button:not([type]), input[type=submit], input[type=image]');
 const bt = b ? textoDe(b) : '';
 return {ref: marcar(f), accion: String(f.action || '').slice(0, 500), metodo: (f.method || 'get').toLowerCase(),
 campos: campos.length, sensible: formSensible(f), boton: bt.slice(0, 60),
 publica: palabra(norm(bt), B.palabras_publicar), cobro: palabra(norm(bt), B.palabras_cobro),
 con_texto: campos.filter(x => String(x.value || '').length > 0).length};
 }

 if (tipo === 'ref') { // segundo paso: volver a describir el elemento marcado
 const e = document.querySelector('[data-claude-ref="' + String(ref).replace(/[^a-z0-9]/g, '') + '"]');
 if (!e || !e.isConnected) return {ok: false, error: 'cambio'};
 if (e.tagName === 'FORM') return {ok: true, info: describirForm(e)};
 if (/^(INPUT|TEXTAREA)$/.test(e.tagName) || e.isContentEditable || /textbox|searchbox|combobox/.test(e.getAttribute('role') || ''))
 if (!/^(submit|button|image|reset)$/.test((e.getAttribute('type') || '').toLowerCase())) return {ok: true, info: describirCampo(e)};
 return {ok: true, info: describirClic(e)};
 }
 const nq = norm(q);
 if (tipo === 'clic') {
 const sel = 'a[href], button, input[type=submit], input[type=button], input[type=reset], input[type=image], ' +
 '[role=button], [role=link], [role=tab], [role=menuitem], [role=option], [role=checkbox], [role=switch], summary';
 const cands = [];
 for (const e of document.querySelectorAll(sel)) {
 if (!visible(e)) continue;
 const nt = norm(textoDe(e));
 const p = Math.max(puntaje(nt, nq), puntaje(norm(e.getAttribute('aria-label') || ''), nq), puntaje(norm(e.getAttribute('title') || ''), nq));
 if (!p) continue;
 const r = e.getBoundingClientRect();
 cands.push([p - Math.min(20, nt.length / 25) + (r.bottom > 0 && r.top < innerHeight ? 5 : 0), e]);
 }
 cands.sort((a, b) => b[0] - a[0]);
 return {ok: true, candidatos: cands.slice(0, 4).map(c => describirClic(c[1]))};
 }
 if (tipo === 'campo') {
 const TEXTO = ['', 'text', 'search', 'email', 'url', 'tel', 'number', 'password'];
 const todos = Array.from(document.querySelectorAll('input, textarea, [contenteditable=""], [contenteditable=true], [role=textbox], [role=searchbox], [role=combobox]'))
 .filter(e => visible(e) && !e.disabled && !e.readOnly && (e.tagName !== 'INPUT' || TEXTO.includes((e.getAttribute('type') || '').toLowerCase())));
 if (!todos.length) return {ok: true, candidatos: []};
 const generico = !nq || /^(el |la )?(campo|caja|casilla|cuadro|buscador|busqueda|barra de busqueda|caja de busqueda|campo de busqueda|cuadro de busqueda|barra|texto)$/.test(nq);
 let elegidos = [];
 if (generico) {
 const busca = todos.filter(e => (e.getAttribute('type') || '') === 'search' || e.getAttribute('role') === 'searchbox' ||
 /^(q|query|search|search_query|s|buscar|busqueda)$/i.test(e.name || '') || /busc|search/.test(norm(etiquetaDe(e))));
 const foco = todos.includes(document.activeElement) ? [document.activeElement] : [];
 elegidos = /busc|barra/.test(nq) ? busca.concat(foco) : foco.concat(busca);
 if (!elegidos.length && todos.length === 1) elegidos = todos;
 } else {
 const cands = [];
 for (const e of todos) {
 const p = Math.max(puntaje(norm(etiquetaDe(e)), nq), puntaje(norm(e.name || ''), nq), puntaje(norm(e.id || ''), nq));
 if (p) cands.push([p, e]);
 }
 cands.sort((a, b) => b[0] - a[0]);
 elegidos = cands.map(c => c[1]);
 }
 return {ok: true, candidatos: elegidos.slice(0, 3).map(describirCampo)};
 }
 if (tipo === 'formulario') {
 let f = null;
 const ultimo = window.__claudeCampo ? document.querySelector('[data-claude-ref="' + window.__claudeCampo + '"]') : null;
 if (ultimo) f = ultimo.form || ultimo.closest('form');
 if (!f && document.activeElement) f = document.activeElement.form || document.activeElement.closest && document.activeElement.closest('form');
 if (!f) {
 const fs = Array.from(document.forms).filter(x => Array.from(x.querySelectorAll('input, textarea')).some(y => visible(y) && y.type !== 'hidden'));
 if (fs.length === 1) f = fs[0];
 else if (fs.length > 1) return {ok: true, candidatos: [], varios: fs.length};
 }
 return {ok: true, candidatos: f ? [describirForm(f)] : []};
 }
 return {ok: false, error: 'tipo'};
}

// Segundo paso (despues de la confirmacion en Claudia). Vuelve a revisar lo prohibido antes de actuar.
function pagActuar(accion, ref, texto, permitirEnvio) {
 const e = document.querySelector('[data-claude-ref="' + String(ref).replace(/[^a-z0-9]/g, '') + '"]');
 if (!e || !e.isConnected) return {ok: false, error: 'cambio'};
 if (accion === 'clic') {
 e.scrollIntoView({block: 'center', behavior: 'instant'});
 e.click(); // clic del DOM (no mueve el mouse ni toca la ventana)
 return {ok: true};
 }
 if (accion === 'escribir') {
 e.focus({preventScroll: false});
 if (e.tagName === 'INPUT' || e.tagName === 'TEXTAREA') {
 const proto = e.tagName === 'INPUT' ? HTMLInputElement.prototype : HTMLTextAreaElement.prototype;
 const set = Object.getOwnPropertyDescriptor(proto, 'value').set;
 set.call(e, String(texto));
 e.dispatchEvent(new InputEvent('input', {bubbles: true, data: String(texto), inputType: 'insertText'}));
 e.dispatchEvent(new Event('change', {bubbles: true}));
 } else {
 const sel = window.getSelection();
 const r = document.createRange();
 r.selectNodeContents(e);
 sel.removeAllRanges();
 sel.addRange(r);
 if (!document.execCommand('insertText', false, String(texto))) e.textContent = String(texto);
 }
 window.__claudeCampo = e.getAttribute('data-claude-ref');
 return {ok: true};
 }
 if (accion === 'enviar') {
 if (e.tagName !== 'FORM') return {ok: false, error: 'tipo'};
 if (!permitirEnvio) return {ok: false, error: 'requiere_envio'};
 const b = e.querySelector('button[type=submit], button:not([type]), input[type=submit], input[type=image]');
 if (typeof e.requestSubmit === 'function') e.requestSubmit(b || undefined); else e.submit();
 return {ok: true};
 }
 return {ok: false, error: 'accion'};
}

// Pantalla completa del video (28-10). que = 'info' | 'entrar' | 'salir'. Sin teclas: como la pagina no deja
// usar requestFullscreen sin un clic del usuario, el video se estira a toda la ventana con CSS (lo demas queda
// invisible) y la ventana de Brave pasa a pantalla completa con chrome.windows (eso lo hace afuera, en hacer()).
// Si el usuario sale a mano de la pantalla completa de Brave (F11), el video vuelve solo a su lugar.
async function pagPantallaCompleta(que, previo) {
 const html = document.documentElement;
 const ID = 'claude-pc-estilo';
 const CSS = 'html.claude-pc, html.claude-pc body { background: #000 !important; overflow: hidden !important; }\n' +
 'html.claude-pc body *:not(.claude-pc-video) { visibility: hidden !important; }\n' +
 '.claude-pc-anc { transform: none !important; filter: none !important; perspective: none !important; contain: none !important;' +
 ' will-change: auto !important; opacity: 1 !important; clip-path: none !important; backdrop-filter: none !important; }\n' +
 'video.claude-pc-video { visibility: visible !important; position: fixed !important; inset: 0 !important; left: 0 !important;' +
 ' top: 0 !important; right: auto !important; bottom: auto !important; width: 100vw !important; height: 100vh !important;' +
 ' max-width: none !important; max-height: none !important; min-width: 0 !important; min-height: 0 !important; margin: 0 !important;' +
 ' padding: 0 !important; border: 0 !important; transform: none !important; object-fit: contain !important; background: #000 !important;' +
 ' z-index: 2147483647 !important; opacity: 1 !important; display: block !important; }';
 const quitar = () => {
 for (const st of window.__claudePcEstilos || []) { try { st.remove(); } catch (e) { /* */ } }
 window.__claudePcEstilos = [];
 for (const e of window.__claudePcMarcados || []) { try { e.classList.remove('claude-pc-video', 'claude-pc-anc'); } catch (x) { /* */ } }
 window.__claudePcMarcados = [];
 html.classList.remove('claude-pc');
 if (window.__claudePcVigia) { removeEventListener('resize', window.__claudePcVigia); window.__claudePcVigia = null; }
 };
 const activo = html.classList.contains('claude-pc') || !!document.fullscreenElement;
 if (que === 'salir') {
 const prev = html.getAttribute('data-claude-pc-previo') || '';
 quitar();
 html.removeAttribute('data-claude-pc-previo');
 if (document.fullscreenElement) { try { await document.exitFullscreen(); } catch (e) { /* */ } }
 return {ok: true, habia: activo, previo: prev};
 }
 const vids = Array.from(document.querySelectorAll('video')).map(v => {
 const r = v.getBoundingClientRect();
 const area = html.classList.contains('claude-pc') && v.classList.contains('claude-pc-video') ? 1e7 : r.width * r.height;
 return {v: v, area: area, sonando: !v.paused && !v.ended && v.readyState > 2};
 }).filter(x => x.area >= 160 * 90 && x.v.isConnected);
 vids.sort((a, b) => (b.sonando - a.sonando) || (b.area - a.area));
 const mejor = vids[0];
 if (que === 'info')
 return {ok: true, hay: !!mejor, sonando: !!(mejor && mejor.sonando), area: mejor ? Math.round(mejor.area) : 0, activo: activo};
 if (que !== 'entrar') return {ok: false, error: 'accion'};
 if (!mejor) return {ok: false, error: 'sin_video'};
 quitar();
 const v = mejor.v;
 if (previo) html.setAttribute('data-claude-pc-previo', previo);
 // pantalla completa "de verdad" solo si la pagina tiene un clic reciente del usuario (si no, el navegador la niega)
 if (navigator.userActivation && navigator.userActivation.isActive) {
 const yt = document.querySelector('#movie_player');
 const cont = yt && yt.contains(v) ? yt : v;
 try { await cont.requestFullscreen(); } catch (e) { /* sigue con el CSS */ }
 if (document.fullscreenElement) return {ok: true, modo: 'real'};
 }
 const estilos = [], marcados = [];
 const ponerEstilo = raiz => {
 const st = document.createElement('style');
 st.textContent = CSS;
 (raiz === document ? (document.head || html) : raiz).appendChild(st);
 estilos.push(st);
 };
 ponerEstilo(document);
 v.classList.add('claude-pc-video');
 marcados.push(v);
 let e = v;
 const raices = new Set();
 while (e) {
 const raiz = e.getRootNode();
 if (raiz !== document && raiz instanceof ShadowRoot && !raices.has(raiz)) { raices.add(raiz); ponerEstilo(raiz); }
 const padre = e.parentElement || (raiz instanceof ShadowRoot ? raiz.host : null);
 if (padre && padre !== document.body && padre !== html) { padre.classList.add('claude-pc-anc'); marcados.push(padre); }
 e = padre;
 }
 window.__claudePcEstilos = estilos;
 window.__claudePcMarcados = marcados;
 html.classList.add('claude-pc');
 let lleno = false; // vuelve a la normalidad si la ventana deja la pantalla completa
 window.__claudePcVigia = () => {
 const completa = innerHeight >= screen.height - 60 || !!document.fullscreenElement;
 if (completa) lleno = true;
 else if (lleno) { quitar(); html.removeAttribute('data-claude-pc-previo'); }
 };
 addEventListener('resize', window.__claudePcVigia);
 return {ok: true, modo: 'video'};
}

// Ir a un momento del video (30-10): respaldo de Claudia cuando la sesion multimedia de Windows no deja moverlo.
// seg = null: solo mira si hay video. Nunca teclas ni clics: solo video.currentTime.
function pagVideoIr(seg) {
 const vids = Array.from(document.querySelectorAll('video')).map(v => {
 const r = v.getBoundingClientRect();
 return {v: v, area: r.width * r.height, sonando: !v.paused && !v.ended && v.readyState > 2};
 }).filter(x => x.area >= 160 * 90 && x.v.isConnected);
 vids.sort((a, b) => (b.sonando - a.sonando) || (b.area - a.area));
 const m = vids[0];
 if (seg === null) return {ok: true, hay: !!m, sonando: !!(m && m.sonando), area: m ? Math.round(m.area) : 0};
 if (!m) return {ok: false, error: 'sin_video'};
 const dur = Number(m.v.duration);
 const s = Math.max(0, Number(seg) || 0);
 if (isFinite(dur) && dur > 1 && s >= dur) return {ok: false, error: 'pasa_el_final', duracion: dur};
 m.v.currentTime = s;
 return {ok: true, destino: m.v.currentTime, duracion: isFinite(dur) ? dur : 0};
}

// ------------------------------------------------------------------ revisiones (segunda barrera)
function motivoElemento(i, B) {
 if (!i) return null;
 if (i.sensible || i.campo_sensible) return 'contrasenas, campos de contrasena o datos de tarjeta';
 if (i.cobro) return 'cobros, compras o datos de tarjetas';
 if (i.descarga) return 'descargar y abrir archivos o instalar extensiones';
 return motivoUrl(i.href, B) || motivoUrl(i.form_accion, B) || motivoUrl(i.accion, B);
}

async function paginaPermitida(t, B) {
 const m = motivoUrl(t.url || t.pendingUrl, B);
 return m ? prohibido(m) : null;
}

// ------------------------------------------------------------------ pantalla completa del video (28-10)
// que = 'preparar' (elige la pestana con video: la del sitio nombrado, la que suena, la activa; la deja al frente)
// | 'ventana' (normal/maximized, para que Claudia la mueva de pantalla) | 'entrar' | 'salir'. Nunca teclas.
const SITIOS_VIDEO = /(^|\.)(youtube\.com|youtu\.be|kick\.com|twitch\.tv|vimeo\.com|dailymotion\.com|netflix\.com|crunchyroll\.com|primevideo\.com|disneyplus\.com|max\.com|tiktok\.com|rumble\.com|bilibili\.com|nicovideo\.jp)$/;

function hostDe(url) {
 try { return new URL(url).hostname.toLowerCase().replace(/\.+$/, '').replace(/^www\./, ''); } catch (e) { return ''; }
}

// 30-10: 'video_ir' {segundos, sitio, estricto}: la misma eleccion de pestana que 'preparar' de videoCompleta (sitio
// nombrado, la que suena, la activa), pero sin traerla al frente; pone video.currentTime y devuelve la duracion.
async function videoIr(d, B) {
 const seg = Number(d.segundos);
 if (!isFinite(seg) || seg < 0) return {ok: false, error: 'segundos'};
 const sitio = String(d.sitio || '').toLowerCase().replace(/[^a-z0-9.]/g, '');
 const estricto = !!d.estricto && !!sitio;
 let foco = null;
 try { foco = (await chrome.windows.getLastFocused()).id; } catch (e) { /* */ }
 const base = t => {
 const h = hostDe(t.url);
 let p = 0;
 const delSitio = sitio && (h.includes(sitio) || (sitio === 'youtube' && h.includes('youtu')) ||
 String(t.title || '').toLowerCase().replace(/\s+/g, '').includes(sitio));
 if (estricto && !delSitio) return 0;
 if (delSitio) p += 100;
 if (t.audible) p += (t.mutedInfo && t.mutedInfo.muted) ? 15 : 40;
 if (t.active) p += t.windowId === foco ? 30 : 15;
 if (SITIOS_VIDEO.test(h)) p += 5;
 return p;
 };
 const cands = (await chrome.tabs.query({}))
 .filter(t => /^https?:/i.test(t.url || '') && !t.discarded && !motivoUrl(t.url, B))
 .map(t => ({t: t, p: base(t)})).filter(x => x.p > 0)
 .sort((a, b) => b.p - a.p).slice(0, 8);
 let mejor = null;
 for (const c of cands) {
 let r = null;
 try { r = await enPagina(c.t.id, pagVideoIr, [null]); } catch (e) { r = null; }
 if (!r || !r.hay) continue;
 const total = c.p + (r.sonando ? 50 : 0) + Math.min(10, r.area / 50000);
 if (!mejor || total > mejor.total) mejor = {t: c.t, total: total};
 }
 if (!mejor) return {ok: false, error: 'sin_video'};
 const r = await enPagina(mejor.t.id, pagVideoIr, [seg]);
 return Object.assign({pestana: info(mejor.t)}, r || {ok: false, error: 'sin_respuesta'});
}

async function videoCompleta(d, B) {
 const que = String(d.que || '');
 if (que === 'ventana') {
 const est = String(d.estado || '');
 if (est !== 'normal' && est !== 'maximized') return {ok: false, error: 'accion'};
 await chrome.windows.update(Number(d.ventana), {state: est});
 return {ok: true};
 }
 if (que === 'preparar') {
 const sitio = String(d.sitio || '').toLowerCase().replace(/[^a-z0-9.]/g, '');
 let foco = null;
 try { foco = (await chrome.windows.getLastFocused()).id; } catch (e) { /* */ }
 // 29-10 estricto: con sitio (nombrado o recien abierto por Claudia) solo valen pestanas de ese sitio
 const estricto = !!d.estricto && !!sitio;
 const base = t => {
 const h = hostDe(t.url);
 let p = 0;
 const delSitio = sitio && (h.includes(sitio) || (sitio === 'youtube' && h.includes('youtu')) ||
 String(t.title || '').toLowerCase().replace(/\s+/g, '').includes(sitio));
 if (estricto && !delSitio) return 0;
 if (delSitio) p += 100;
 if (t.audible) p += (t.mutedInfo && t.mutedInfo.muted) ? 15 : 40;
 if (t.active) p += t.windowId === foco ? 30 : 15;
 if (SITIOS_VIDEO.test(h)) p += 5;
 return p;
 };
 const cands = (await chrome.tabs.query({}))
 .filter(t => /^https?:/i.test(t.url || '') && !t.discarded && !motivoUrl(t.url, B))
 .map(t => ({t: t, p: base(t)})).filter(x => x.p > 0)
 .sort((a, b) => b.p - a.p).slice(0, 8);
 let mejor = null;
 for (const c of cands) {
 let r = null;
 try { r = await enPagina(c.t.id, pagPantallaCompleta, ['info', '']); } catch (e) { r = null; }
 if (!r || !r.hay) continue;
 const total = c.p + (r.sonando ? 50 : 0) + Math.min(10, r.area / 50000);
 if (!mejor || total > mejor.total) mejor = {t: c.t, total: total, r: r};
 }
 if (!mejor) {
 let act = null;
 try { act = await activa(); } catch (e) { /* */ }
 return {ok: false, error: 'sin_video', pestana: info(act)};
 }
 const t = mejor.t;
 if (!t.active) await chrome.tabs.update(t.id, {active: true});
 await chrome.windows.update(t.windowId, {focused: true});
 const w = await chrome.windows.get(t.windowId);
 return {ok: true, pestana: info(Object.assign({}, t, {active: true})), ventana_estado: w.state,
 sonando: !!mejor.r.sonando, activo: !!mejor.r.activo};
 }
 if (que === 'entrar') {
 const t = await chrome.tabs.get(Number(d.tab));
 const m = motivoUrl(t.url || t.pendingUrl, B);
 if (m) return prohibido(m);
 const w = await chrome.windows.get(t.windowId);
 let prev = w.state === 'fullscreen' ? String(d.previo || 'maximized') : w.state;
 if (prev !== 'normal' && prev !== 'maximized') prev = 'maximized';
 const r = await enPagina(t.id, pagPantallaCompleta, ['entrar', prev]);
 if (!r || !r.ok) return Object.assign({pestana: info(t)}, r || {ok: false, error: 'sin_respuesta'});
 await chrome.windows.update(w.id, {focused: true});
 if (w.state !== 'fullscreen') await chrome.windows.update(w.id, {state: 'fullscreen'});
 return {ok: true, modo: r.modo, previo: prev, ventana: w.id, pestana: info(t)};
 }
 if (que === 'salir') {
 // la pestana que quedo en grande (si Claudia la sabe) o las activas de las ventanas en pantalla completa
 let tabs = [];
 if (d.tab) { try { tabs = [await chrome.tabs.get(Number(d.tab))]; } catch (e) { tabs = []; } }
 if (!tabs.length) {
 for (const w of await chrome.windows.getAll({populate: true})) {
 if (w.state === 'fullscreen') tabs = tabs.concat((w.tabs || []).filter(x => x.active));
 }
 }
 let habia = false;
 for (const t of tabs) {
 let r = null;
 if (/^https?:/i.test(t.url || '')) { try { r = await enPagina(t.id, pagPantallaCompleta, ['salir', '']); } catch (e) { r = null; } }
 let w = null;
 try { w = await chrome.windows.get(t.windowId); } catch (e) { w = null; }
 if (r && r.habia) habia = true;
 if (w && w.state === 'fullscreen') {
 let prev = String(d.previo || (r && r.previo) || 'maximized');
 if (prev !== 'normal' && prev !== 'maximized') prev = 'maximized';
 await chrome.windows.update(w.id, {state: prev});
 habia = true;
 }
 }
 return {ok: true, habia: habia};
 }
 return {ok: false, error: 'accion'};
}

// ------------------------------------------------------------------ playlists de YouTube Music (28-10, SOLO LECTURA)
// Abre music.youtube.com/library/playlists en una pestana de fondo (sin quitarle el foco a nadie), lee nombre + id
// de cada playlist del DOM y cierra esa pestana. Direccion fija: Claudia no puede pedir otra. No hace clic, no
// escribe, no crea ni borra nada, no lee cookies (la pagina usa la sesion que Brave ya tiene).
const YTM_BIBLIOTECA = 'https://music.youtube.com/library/playlists';

function pagPlaylistsYtm() {
 const vistos = {};
 const out = [];
 for (const a of document.querySelectorAll('a[href*="list="]')) {
 let id = '';
 try { id = new URL(a.href, location.href).searchParams.get('list') || ''; } catch (e) { id = ''; }
 if (!/^[A-Za-z0-9_-]{2,80}$/.test(id) || vistos[id]) continue;
 const item = a.closest('ytmusic-two-row-item-renderer, ytmusic-responsive-list-item-renderer');
 let nombre = '';
 if (item) {
 const t = item.querySelector('.title, yt-formatted-string.title');
 nombre = (t && (t.getAttribute('title') || t.innerText)) || '';
 }
 if (!nombre) nombre = a.getAttribute('title') || a.getAttribute('aria-label') || a.innerText || '';
 nombre = String(nombre).replace(/\s+/g, ' ').trim().slice(0, 150);
 if (!nombre) continue;
 let detalle = '';
 if (item) {
 const s = item.querySelector('.subtitle, .secondary-flex-columns');
 detalle = s ? String(s.innerText || '').replace(/\s+/g, ' ').trim().slice(0, 120) : '';
 }
 vistos[id] = 1;
 out.push({nombre: nombre, id: id, detalle: detalle});
 }
 const sesion = !document.querySelector('a[href*="accounts.google.com/ServiceLogin"], ytmusic-guide-signin-promo-renderer');
 return {playlists: out, sesion: sesion, alto: document.documentElement.scrollHeight};
}

function pagBajarTodo() {
 const el = document.scrollingElement || document.documentElement;
 el.scrollTop = el.scrollHeight;
 const cont = document.querySelector('#contents, ytmusic-browse-response #content-wrapper');
 if (cont && cont.scrollIntoView) { try { cont.lastElementChild && cont.lastElementChild.scrollIntoView(); } catch (e) { /* */ } }
 return el.scrollHeight;
}

async function playlistsYtm() {
 const normales = await chrome.windows.getAll({windowTypes: ['normal']});
 let t = null, ventanaNueva = null;
 if (normales.length) {
 t = await chrome.tabs.create({windowId: normales[0].id, url: YTM_BIBLIOTECA, active: false});
 } else {
 ventanaNueva = await chrome.windows.create({url: YTM_BIBLIOTECA, focused: false, state: 'minimized'});
 t = ventanaNueva.tabs[0];
 }
 try {
 for (let i = 0; i < 60; i++) { // hasta ~15 s a que cargue
 await new Promise(res => setTimeout(res, 250));
 const x = await chrome.tabs.get(t.id);
 if (x.status === 'complete' && i >= 8) break;
 }
 let r = null, antes = -1, iguales = 0;
 for (let i = 0; i < 30; i++) { // esperar la cuadricula y bajar hasta que no crezca
 try { r = await enPagina(t.id, pagPlaylistsYtm, []); } catch (e) { r = null; }
 const n = r && r.playlists ? r.playlists.length : 0;
 if (n && n === antes) { if (++iguales >= 3) break; } else iguales = 0;
 antes = n;
 try { await enPagina(t.id, pagBajarTodo, []); } catch (e) { /* */ }
 await new Promise(res => setTimeout(res, 500));
 }
 const final = await chrome.tabs.get(t.id);
 if (hostDe(final.url) !== 'music.youtube.com') return {ok: false, error: 'sin_sesion', url: hostDe(final.url)};
 return Object.assign({ok: true}, r || {playlists: []});
 } finally {
 try {
 if (ventanaNueva) await chrome.windows.remove(ventanaNueva.id);
 else await chrome.tabs.remove(t.id);
 } catch (e) { /* ya estaba cerrada */ }
 }
}

// ------------------------------------------------------------------ "perdi mi celular" (28-10): hacerlo SONAR
// Abre "Encontrar mi dispositivo" de Google en una pestana de FONDO (no activa), elige el celular (el que diga
// "Redmi"), aprieta "Reproducir sonido" con element.click() y cierra la pestana unos segundos despues. Direccion,
// dispositivo y boton FIJOS: Claudia solo puede pedir {probar: true} (mirar sin apretar nada). Si la pagina pide
// iniciar sesion o verificacion NO escribe nada: cierra y responde 'sin_sesion'. Nunca teclas ni mouse.
const ENCONTRAR_URL = 'https://www.google.com/android/find';

function pagEncontrar(modo) {
 const norm = s => String(s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/\s+/g, ' ').trim();
 const visible = e => {
 const r = e.getBoundingClientRect();
 if (r.width < 2 || r.height < 2) return false;
 const cs = getComputedStyle(e);
 return cs.visibility !== 'hidden' && cs.display !== 'none';
 };
 const textoDe = e => norm([e.getAttribute('aria-label'), e.innerText, e.getAttribute('title')].filter(Boolean).join(' '));
 const PELIGRO = /(borrar|restablec|eliminar|erase|reset|factory|bloquear|asegurar|proteger|secure|lock|cerrar sesion|sign out|salir)/;
 // el texto puede traer delante el nombre del icono ("sound_sensing reproducir sonido")
 const SONAR = /(^|[a-z_]+ )(reproducir (un )?sonido|hacer sonar|emitir (un )?sonido|play sound)$/;
 const PARAR = /(stop_circle|detener sonido|dejar de sonar|parar sonido|stop sound|stop ringing|sonando|ringing|reproduciendo sonido|playing sound)/;
 const host = location.hostname;
 const login = /accounts\.google\.com/.test(host) ||
 Array.from(document.querySelectorAll('input[type=password], input[type=email]')).some(visible);
 const clicables = Array.from(document.querySelectorAll(
 'button, [role=button], a[href], [role=option], [role=tab], [role=listitem], [role=menuitem], [role=radio], li'))
 .filter(visible);
 // el boton de verdad (button / role=button), no el li o contenedor que lo envuelve (su click no hace nada)
 const botones = clicables.filter(e => {
 const a = norm(e.getAttribute('aria-label')), i = norm(e.innerText);
 return ((a.length < 70 && SONAR.test(a)) || (i.length < 70 && SONAR.test(i))) && !PELIGRO.test(a + ' ' + i);
 });
 const esBoton = e => e.tagName === 'BUTTON' || e.getAttribute('role') === 'button';
 const boton = botones.filter(esBoton).pop() || botones.pop() || null;
 const cuerpo = norm(document.body ? document.body.innerText : '').slice(0, 20000);
 // dispositivos: elementos clicables con "redmi" (el celular del usuario). Primero el "Redmi Note 14" (el actual;
 // hay otro viejo, Redmi Note 10 Pro), si no el primero de la lista (Google pone arriba el ultimo usado).
 const redmis = clicables.filter(e => /redmi/.test(textoDe(e)) && !PELIGRO.test(textoDe(e)) && textoDe(e).length < 80)
 .sort((a, b) => (/redmi note 14/.test(textoDe(b)) ? 1 : 0) - (/redmi note 14/.test(textoDe(a)) ? 1 : 0));
 const res = {host: host, login: login, hay_boton: !!boton, deshabilitado: !!boton && (!!boton.disabled || boton.getAttribute("aria-disabled") === "true"), tag: boton ? boton.tagName.toLowerCase() : "", boton: boton ? textoDe(boton).slice(0, 60) : '',
 redmi: redmis.length ? textoDe(redmis[0]).slice(0, 80) : '', sonando: PARAR.test(cuerpo),
 titulo: document.title.slice(0, 80), texto: cuerpo.slice(0, 400)};
 if (modo === 'ver') {
 res.botones = clicables.map(textoDe).filter(t => t && t.length < 80).slice(0, 40);
 return res;
 }
 if (modo === 'elegir') {
 const e = redmis[0];
 if (!e) return Object.assign(res, {elegido: false});
 const sel = e.closest('[aria-selected="true"], [aria-current="true"], [aria-current="page"], [aria-pressed="true"]');
 if (!sel) e.click();
 return Object.assign(res, {elegido: true, ya: !!sel});
 }
 if (modo === 'sonar') {
 if (login || !boton) return Object.assign(res, {apretado: false});
 boton.click();
 return Object.assign(res, {apretado: true});
 }
 if (modo === 'dialogo') {
 // si Google pide confirmar en un cuadro ("Reproducir"), solo ese boton dentro del cuadro que habla de sonido
 for (const dlg of Array.from(document.querySelectorAll('[role=dialog], [role=alertdialog]')).filter(visible)) {
 if (!/(sonido|sound|sonar)/.test(textoDe(dlg)) || PELIGRO.test(textoDe(dlg))) continue;
 const b = Array.from(dlg.querySelectorAll('button, [role=button]')).filter(visible)
 .find(x => /(^|[a-z_]+ )(reproducir|reproducir sonido|play|play sound|sonar|hacer sonar)$/.test(textoDe(x)));
 if (b) { b.click(); return Object.assign(res, {confirmado: true}); }
 }
 return Object.assign(res, {confirmado: false});
 }
 return res;
}

async function encontrarSonar(d) {
 const probar = !!d.probar;
 const dormir = ms => new Promise(res => setTimeout(res, ms));
 const t0 = Date.now();
 const normales = await chrome.windows.getAll({windowTypes: ['normal']});
 let t = null, ventanaNueva = null;
 if (normales.length) {
 t = await chrome.tabs.create({windowId: normales[0].id, url: ENCONTRAR_URL, active: false});
 } else {
 ventanaNueva = await chrome.windows.create({url: ENCONTRAR_URL, focused: false, state: 'minimized'});
 t = ventanaNueva.tabs[0];
 }
 let cerrarEn = 500;
 const pag = async modo => { try { return await enPagina(t.id, pagEncontrar, [modo]); } catch (e) { return null; } };
 try {
 let r = null;
 while (Date.now() - t0 < 12000) { // hasta ~12 s: que cargue la lista de dispositivos
 await dormir(600);
 const x = await chrome.tabs.get(t.id);
 if (x.status !== 'complete') continue;
 r = await pag('ver');
 if (r && (r.login || r.hay_boton || r.redmi)) break;
 }
 if (!r) return {ok: false, error: 'sin_respuesta'};
 if (r.login) return {ok: false, error: 'sin_sesion', host: r.host};
 // elegir el celular (abre su ficha, donde esta "Reproducir sonido") y esperar el boton
 const el = r.redmi ? await pag('elegir') : null;
 if (el && el.elegido) {
 for (let i = 0; i < 16 && Date.now() - t0 < 24000; i++) {
 await dormir(500);
 const v = await pag('ver');
 if (v) r = v;
 if (v && (v.login || (v.hay_boton && !v.deshabilitado))) break;
 }
 }
 if (r.login) return {ok: false, error: 'sin_sesion', host: r.host};
 if (probar) return Object.assign({ok: true, probado: true, elegido: !!(el && el.elegido)}, r);
 if (!r.hay_boton) return {ok: false, error: 'sin_boton', host: r.host, titulo: r.titulo, redmi: r.redmi};
 const s = await pag('sonar');
 if (!s || !s.apretado) return {ok: false, error: 'sin_boton', host: s && s.host};
 let fin = s;
 for (let i = 0; i < 10; i++) { // ~5 s: confirmar cuadro si hay, y ver "sonando"
 await dormir(500);
 const c = await pag('dialogo');
 if (c) fin = c;
 if (c && c.login) return {ok: false, error: 'sin_sesion', host: c.host};
 if (c && c.sonando) break;
 }
 cerrarEn = 4000;
 return {ok: true, apretado: true, sonando: !!(fin && fin.sonando), dispositivo: (el && el.redmi) || '', boton: s.boton, tag: s.tag, texto: fin && fin.texto ? fin.texto : ''};
 } finally {
 setTimeout(async () => {
 try {
 if (ventanaNueva) await chrome.windows.remove(ventanaNueva.id);
 else await chrome.tabs.remove(t.id);
 } catch (e) { /* ya estaba cerrada */ }
 }, cerrarEn);
 }
}

// ------------------------------------------------------------------ modo concentracion (29-10)
// Claudia manda {activa, hasta (ms), sitios, permitidos, motivo} al entrar/salir del modo (y lo repite cada minuto).
// Mientras esta activo, la pestana ACTIVA que muestre uno de esos sitios se TAPA con concentracion.html (pagina propia
// de la extension con la cuenta regresiva); nunca se cierra nada. Al terminar, cada pestana tapada vuelve a su
// direccion. Las pestanas de fondo no se tocan hasta que se activan (la musica de fondo sigue).
// "permitidos" (music.youtube.com) nunca se tapa. El estado se guarda en chrome.storage.session (si existe) para
// sobrevivir a que Brave duerma el service worker.
let conc = null;
const PAG_CONC = chrome.runtime.getURL('concentracion.html');

async function concCargar() {
 if (conc) return conc;
 try {
 if (chrome.storage && chrome.storage.session) {
 const r = await chrome.storage.session.get('conc');
 conc = r && r.conc ? r.conc : null;
 }
 } catch (e) { /* sin storage: solo en memoria (Claudia lo repite cada minuto) */ }
 return conc;
}

async function concGuardar() {
 try {
 if (chrome.storage && chrome.storage.session) await chrome.storage.session.set({conc: conc});
 } catch (e) { /* */ }
}

function concVigente(c) {
 return !!(c && c.activa && Number(c.hasta) > Date.now());
}

function concHostRuta(url) {
 if (!/^https?:/i.test(url || '')) return null;
 let p;
 try { p = new URL(url); } catch (e) { return null; }
 const host = p.hostname.toLowerCase().replace(/^www\./, '');
 let ruta = '/';
 try { ruta = decodeURIComponent(p.pathname || '/').toLowerCase(); } catch (e) { ruta = (p.pathname || '/').toLowerCase(); }
 return host + ruta.replace(/\/+$/, '');
}

function concTapa(url, c) {
 const hr = concHostRuta(url);
 if (!hr || !c) return false;
 if (enLista(hr, c.permitidos)) return false;
 return enLista(hr, c.sitios);
}

async function concTapar(tab) {
 const c = await concCargar();
 if (!tab || !concVigente(c)) return false;
 const url = tab.pendingUrl || tab.url || '';
 if (!concTapa(url, c)) return false;
 const destino = PAG_CONC + '?u=' + encodeURIComponent(url) + '&hasta=' + Number(c.hasta);
 try {
 await chrome.tabs.update(tab.id, {url: destino});
 return true;
 } catch (e) {
 return false;
 }
}

function concDe(url) {
 // {u, hasta} de una pestana tapada, o null
 if (!String(url || '').startsWith(PAG_CONC)) return null;
 try {
 const p = new URL(url).searchParams;
 return {u: p.get('u') || '', hasta: Number(p.get('hasta')) || 0};
 } catch (e) {
 return {u: '', hasta: 0};
 }
}

async function concDestapar() {
 let n = 0;
 for (const t of await chrome.tabs.query({})) {
 const d = concDe(t.url || t.pendingUrl || '');
 if (!d || !/^https?:\/\//i.test(d.u)) continue; // solo se vuelve a paginas web
 try {
 await chrome.tabs.update(t.id, {url: d.u});
 n++;
 } catch (e) { /* la pestana se cerro */ }
 }
 return n;
}

chrome.tabs.onActivated.addListener(async (a) => {
 try { await concTapar(await chrome.tabs.get(a.tabId)); } catch (e) { /* */ }
});
chrome.tabs.onUpdated.addListener(async (id, cambio, tab) => {
 if (!cambio || !cambio.url || !tab || !tab.active) return;
 try { await concTapar(tab); } catch (e) { /* */ }
});

function concLista(x) {
 return (Array.isArray(x) ? x : []).map(s => String(s).trim().toLowerCase()).filter(Boolean).slice(0, 100);
}

async function concentracion(d) {
 const nuevo = {activa: !!d.activa, hasta: Number(d.hasta) || 0, motivo: String(d.motivo || '').slice(0, 20),
 sitios: concLista(d.sitios), permitidos: concLista(d.permitidos)};
 if (!nuevo.activa || nuevo.hasta <= Date.now()) {
 conc = {activa: false};
 await concGuardar();
 return {ok: true, activa: false, destapadas: await concDestapar()};
 }
 conc = nuevo;
 await concGuardar();
 let tapadas = 0;
 for (const t of await chrome.tabs.query({active: true})) if (await concTapar(t)) tapadas++;
 for (const t of await chrome.tabs.query({})) { // las ya tapadas: cuenta regresiva al dia
 const x = concDe(t.url || '');
 if (x && x.hasta !== nuevo.hasta && /^https?:\/\//i.test(x.u)) {
 try {
 await chrome.tabs.update(t.id, {url: PAG_CONC + '?u=' + encodeURIComponent(x.u) + '&hasta=' + nuevo.hasta});
 } catch (e) { /* */ }
 }
 }
 return {ok: true, activa: true, tapadas: tapadas};
}

// ------------------------------------------------------------------ unirse a una reunion (30-10, reuniones.py)
// "Claudia, unete a la reu": Claudia ya pregunto "¿Me uno...?" y el usuario dijo que si. Solo direcciones de reunion de
// Google Meet y Teams (fijas abajo). Abre la reunion (pestana activa, o ventana nueva en la pantalla pedida con
// chrome.system.display), APAGA microfono y camara en la pantalla previa, REVISA que quedaron apagados y recien ahi
// aprieta "Unirse ahora" / "Solicitar unirse" (element.click()). Si pide iniciar sesion o el nombre, o no halla los
// botones, NO aprieta nada y la deja abierta. Nunca cierra la pestana. Nunca teclas ni mouse.
const REUNION_URLS = {
 meet: /^https:\/\/meet\.google\.com\/(?:[a-z]{3}-[a-z]{4}-[a-z]{3}|lookup\/[a-z0-9_-]+)(?:\?[^\s<>"']*)?$/i,
 teams: /^https:\/\/(?:teams\.microsoft\.com\/(?:l\/meetup-join\/|meet\/)|teams\.live\.com\/meet\/)[^\s<>"']+$/i,
};

function reunionServicio(url) {
 for (const k of Object.keys(REUNION_URLS)) if (REUNION_URLS[k].test(String(url || ''))) return k;
 return '';
}

function pagReunion(modo, servicio, disp) {
 // 16-11: disp = nombre del dispositivo "seguro" (plan B, config reunion_dispositivo_seguro, p. ej. 'iriun'): si no se
 // pudo confirmar mic/cámara apagados, se elige ese micrófono y esa cámara (no captan nada) antes de unirse.
 const norm =s => String(s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/\s+/g, ' ').trim();
 const visible = e => {
 const r = e.getBoundingClientRect();
 if (r.width < 2 || r.height < 2) return false;
 const cs = getComputedStyle(e);
 return cs.visibility !== 'hidden' && cs.display !== 'none';
 };
 const etiq = e => norm(e.getAttribute('aria-label') || e.getAttribute('title') || e.getAttribute('data-tooltip') || '');
 const texto = e => norm(e.innerText || e.textContent || '');
 const todo = e => norm([e.getAttribute('aria-label'), e.innerText || e.textContent, e.getAttribute('title')].filter(Boolean).join(' '));
 const host = location.hostname;
 const els = Array.from(document.querySelectorAll('button, [role=button], [role=switch], [role=checkbox], [role=menuitemcheckbox], input[type=checkbox]')).filter(visible);
 const NO_ES = /(configuracion|ajustes|settings|opciones|options|dispositivo|device|efectos|effects|fondo|background|mas opciones|more options|filtro|filter|altavoz|speaker|subtitulos|captions|probar|test)/;
 const ES_MIC = /\b(microfono|microphone|mic|silenciar|mute|unmute)\b/;
 const ES_CAM = /\b(camara|camera|video)\b/;
 const UNIRSE = /^(unirse ahora|unirte ahora|join now|solicitar unirse|solicitar unirte|pedir unirse|pedir unirte|ask to join|unirse aqui tambien|unirte aqui tambien|join here too|unirse|unirte|join|unete ahora|unirte igualmente|unirse igualmente|unirte de todos modos|unirse de todos modos|join anyway)$/;
 // 16-11: selectores de dispositivo de la pantalla previa de Meet ("Micrófono: Micrófono (Realtek...)", "Cámara: Iriun Webcam")
 const SELECTOR = /^(microfono|microphone|camara|camera)\s*:\s*(.+)$/;
 const objetivo = norm(disp || '');
 const CONTINUAR = /(continuar en este (explorador|navegador)|continue on this browser|continuar en el (explorador|navegador)|continue in (this )?browser|unirse (en|desde) (la )?web( en su lugar)?|join on the web( instead)?|usar la aplicacion web( en su lugar)?|use the web app( instead)?|continuar sin (el )?(microfono|camara)|continue without (microphone|mic|camera))/;
 const PELIGRO = /(presentar|present|compartir|share|grabar|record|salir|leave|colgar|hang up|finalizar|end call|cerrar sesion|sign out|aplicacion de teams|teams app|descargar|download|permitir|allow)/;
 const estadoDe = e => {
 const dm = e.getAttribute('data-is-muted');
 if (dm === 'true') return 'off';
 if (dm === 'false') return 'on';
 const a = etiq(e) || texto(e);
 if (/^(desactivar|apagar|turn off|silenciar|mute|deshabilitar)\b/.test(a)) return 'on';
 if (/^(activar|encender|prender|turn on|unmute|reactivar|habilitar|desactivar silencio)\b/.test(a)) return 'off';
 const ch = e.getAttribute('aria-checked') || e.getAttribute('aria-pressed');
 if (ch === 'true') return 'on';
 if (ch === 'false') return 'off';
 if (e.tagName === 'INPUT' && e.type === 'checkbox') return e.checked ? 'on' : 'off';
 return '?';
 };
 const de = rx => els.filter(e => { const a = etiq(e) || texto(e); return a && a.length < 70 && rx.test(a) && !NO_ES.test(a) && !SELECTOR.test(a); });
 const selDe = tipo => els.find(e => { const m = SELECTOR.exec(etiq(e) || texto(e)); return m && (/^(microfono|microphone)$/.test(m[1]) === (tipo === 'mic')); }) || null;
 const nombreSel = e => { const m = e ? SELECTOR.exec(etiq(e) || texto(e)) : null; return m ? m[2].slice(0, 60) : ''; };
 const selMic = selDe('mic'), selCam = selDe('cam');
 const mics = de(ES_MIC).filter(e => !ES_CAM.test(etiq(e) || texto(e)));
 const cams = de(ES_CAM).filter(e => !ES_MIC.test(etiq(e) || texto(e)));
 const mic = mics.find(e => estadoDe(e) !== '?') || null;
 const cam = cams.find(e => estadoDe(e) !== '?') || null;
 const unirse = els.find(e => [texto(e), etiq(e)].some(t => t && UNIRSE.test(t)) && !e.disabled && e.getAttribute('aria-disabled') !== 'true') || null;
 const continuar = els.find(e => CONTINUAR.test(todo(e)) && !/(^| )(permitir|allow)( |$)/.test(todo(e))) || null;
 const cuerpo = norm(document.body ? document.body.innerText || document.body.textContent : '').slice(0, 20000);
 const loginHost = /(^|\.)accounts\.google\.com$|(^|\.)login\.microsoftonline\.com$|(^|\.)login\.live\.com$/.test(host);
 const entradas = Array.from(document.querySelectorAll('input')).filter(visible);
 const login = loginHost || entradas.some(i => i.type === 'password' || i.type === 'email');
 const nombre = entradas.some(i => (i.type === 'text' || !i.type) &&
 /(nombre|name)/.test(norm([i.getAttribute('aria-label'), i.getAttribute('placeholder'), i.getAttribute('data-tid')].filter(Boolean).join(' '))));
 const salir = els.some(e => /^(salir de la llamada|abandonar la llamada|leave call|colgar|hang up|salir|leave)$/.test(etiq(e) || texto(e)));
 const res = {host: host, servicio: servicio, login: login, nombre: nombre, hay_unirse: !!unirse,
 unirse: unirse ? (texto(unirse) || etiq(unirse)).slice(0, 40) : '',
 mic: mic ? estadoDe(mic) : (mics.length ? '?' : 'no_hay'), cam: cam ? estadoDe(cam) : (cams.length ? '?' : 'no_hay'),
 continuar: !!continuar, en_reunion: salir && !unirse,
 mic_disp: nombreSel(selMic), cam_disp: nombreSel(selCam),
 mic_seguro: !!(objetivo && selMic && norm(nombreSel(selMic)).includes(objetivo)),
 cam_seguro: !!(objetivo && selCam && norm(nombreSel(selCam)).includes(objetivo)),
 esperando: /(te dejara entrar|te dejen entrar|deje entrar|let you in|asking to be let in|pidiendo unirte|esperando a que (alguien|el organizador)|sala de espera|lobby)/.test(cuerpo),
 titulo: document.title.slice(0, 80)};
 if (modo === 'ver') {
 res.botones = els.map(e => (etiq(e) || texto(e)).slice(0, 50)).filter(Boolean).slice(0, 40);
 return res;
 }
 if (modo === 'continuar') {
 if (continuar && !PELIGRO.test(todo(continuar).replace(CONTINUAR, ''))) { continuar.click(); res.apretado = true; }
 return res;
 }
 if (modo === 'apagar') {
 const hechos = [];
 for (const e of [mic, cam]) if (e && estadoDe(e) === 'on') { e.click(); hechos.push(etiq(e) || texto(e)); }
 res.apagados = hechos;
 return res;
 }
 if (modo === 'elegir_mic' || modo === 'elegir_cam') {
 // 16-11 (plan B): si el menu de dispositivos ya esta abierto, elige la opcion con el nombre seguro; si no, abre el
 // selector. Solo element.click(). Nunca opciones peligrosas.
 res.elegido = false; res.abierto = false;
 if (!objetivo) return res;
 const ops = Array.from(document.querySelectorAll('[role=menuitemradio], [role=option], [role=menuitem], [role=radio]')).filter(visible);
 const op = ops.find(e => { const t = todo(e); return t.includes(objetivo) && !PELIGRO.test(t); });
 if (op) { op.click(); res.elegido = true; return res; }
 const sel = modo === 'elegir_mic' ? selMic : selCam;
 if (sel && !PELIGRO.test(todo(sel))) { sel.click(); res.abierto = true; }
 return res;
 }
 if (modo === 'unirse') {
 // ultima revision dentro de la pagina: nunca entrar con el microfono o la camara encendidos (16-11: estricto;
 // vale "apagado" confirmado o, como plan B, el dispositivo seguro elegido)
 const micOk = res.mic === 'off' || res.mic_seguro;
 const camOk = res.cam === 'off' || res.cam_seguro;
 if (!unirse || !micOk || !camOk || login || nombre) { res.apretado = false; return res; }
 unirse.click();
 res.apretado = true;
 return res;
 }
 return res;
}

async function reunionAbrir(url, pantalla, obligatoria) {
 if (pantalla === 'principal' || pantalla === 'secundaria') {
 let pantallas = null;
 try { if (chrome.system && chrome.system.display) pantallas = await chrome.system.display.getInfo(); } catch (e) { pantallas = null; }
 const p = (pantallas || []).find(x => !!x.isPrimary === (pantalla === 'principal'));
 if (p) {
 const a = p.workArea || p.bounds;
 const w = await chrome.windows.create({url: url, focused: true, left: a.left, top: a.top, width: a.width, height: a.height});
 try { await chrome.windows.update(w.id, {state: 'maximized'}); } catch (e) { /* queda del tamano de la pantalla */ }
 return {tab: w.tabs[0], pantalla: pantalla};
 }
 if (obligatoria) return {error: 'sin_pantalla'}; // transmitiendo: nunca en la principal
 }
 const normales = await chrome.windows.getAll({windowTypes: ['normal']});
 if (!normales.length) {
 const w = await chrome.windows.create({url: url, focused: true});
 return {tab: w.tabs[0]};
 }
 let ventana = normales.find(w => w.focused) || normales[0];
 try { const lf = await chrome.windows.getLastFocused({windowTypes: ['normal']}); if (lf && lf.id !== undefined) ventana = lf; } catch (e) { /* */ }
 const t = await chrome.tabs.create({windowId: ventana.id, url: url, active: true});
 try { await chrome.windows.update(ventana.id, {focused: true}); } catch (e) { /* */ }
 return {tab: t};
}

async function reunionUnirse(d) {
 const url = String(d.url || '').trim();
 const serv = reunionServicio(url);
 if (!serv) return {ok: false, error: 'url'};
 const dormir = ms => new Promise(res => setTimeout(res, ms));
 const t0 = Date.now();
 const LIMITE = Number(d.limite_ms) || 26000; // el host espera 30 s
 const PASO = Number(d.paso_ms) || 700;
 const ab = await reunionAbrir(url, String(d.pantalla || ''), !!d.obligatoria);
 if (ab.error) return {ok: false, error: ab.error};
 const tab = ab.tab;
 const base = {abierta: true, servicio: serv, pestana: info(tab)};
 // 16-11: solo_abrir = abre y vuelve enseguida; Claudia pregunta "¿Nos unimos a la reunion?" y con el "si" manda
 // 'unirse_reunion_silenciado' con el id de ESTA pestana.
 if (d.solo_abrir) return Object.assign(base, {ok: true, estado: 'abierta'});
 return await reunionPrevia(tab, serv, d, t0, base);
}

// 16-11: dominios donde vale 'unirse_reunion_silenciado' (la pestana ya puede haber cambiado de direccion: Teams
// redirige a /v2/ o /_#/pre-join...; por eso aqui se mira solo el dominio, siempre https).
const REUNION_HOSTS = ['meet.google.com', 'teams.microsoft.com', 'teams.live.com'];

function reunionHost(url) {
 try {
 const u = new URL(String(url || ''));
 if (u.protocol !== 'https:') return '';
 const h = u.hostname.toLowerCase();
 return REUNION_HOSTS.includes(h) ? h : '';
 } catch (e) { return ''; }
}

async function unirseReunionSilenciado(d) {
 // Con el "si" a "¿Nos unimos a la reunion?": en la pestana que abrio Claudia (tab_id) o, si ya no existe, la pestana
 // activa de Meet/Teams. Apaga mic y camara, VERIFICA, plan B dispositivo seguro, y recien ahi "Unirse ahora".
 let tab = null;
 const id = Number(d.tab_id);
 if (id) { try { tab = await chrome.tabs.get(id); } catch (e) { tab = null; } }
 if (tab && !reunionHost(tab.url || tab.pendingUrl)) return {ok: false, error: 'no_es_reunion', pestana: info(tab)};
 if (!tab) {
 const act = await chrome.tabs.query({active: true});
 tab = act.find(t => reunionHost(t.url || t.pendingUrl)) || null;
 }
 if (!tab) return {ok: false, error: 'sin_pestana'};
 const h = reunionHost(tab.url || tab.pendingUrl);
 const serv = h === 'meet.google.com' ? 'meet' : 'teams';
 return await reunionPrevia(tab, serv, d, Date.now(), {abierta: true, servicio: serv, pestana: info(tab)});
}

async function reunionPrevia(tab, serv, d, t0, base) {
 const dormir = ms => new Promise(res => setTimeout(res, ms));
 const LIMITE = Number(d.limite_ms) || 26000; // el host espera 30 s
 const PASO = Number(d.paso_ms) || 700;
 const disp = String(d.dispositivo_seguro || '').trim().slice(0, 40);
 const pag = async modo => { try { return await enPagina(tab.id, pagReunion, [modo, serv, disp]); } catch (e) { return null; } };
 let r = null, continuo = 0, conUnirse = 0;
 while (Date.now() - t0 < LIMITE - 10 * PASO) {
 await dormir(PASO);
 let x;
 try { x = await chrome.tabs.get(tab.id); } catch (e) { return {ok: false, error: 'cerrada'}; }
 if (x.status !== 'complete') continue;
 const v = await pag('ver');
 if (!v) continue;
 r = v;
 if (r.login || r.nombre || r.en_reunion) break;
 if (r.continuar && continuo < 3) { continuo++; await pag('continuar'); continue; }
 if (r.hay_unirse && r.mic !== '?' && r.cam !== '?') break;
 if (r.hay_unirse && ++conUnirse >= 5) break; // 16-11: no esperar todo el plazo si un estado no se lee
 }
 if (!r) return Object.assign(base, {ok: false, error: 'sin_respuesta'});
 if (r.login || r.nombre) return Object.assign(base, {ok: false, error: 'sin_sesion'});
 if (r.en_reunion) return Object.assign(base, {ok: false, error: 'ya_dentro'});
 if (!r.hay_unirse) return Object.assign(base, {ok: false, error: 'sin_boton', botones: r.botones});
 // 16-11: estricto: hace falta "apagado" CONFIRMADO en los dos (sin boton de camara ya no vale)
 const apagado = x => x.mic === 'off' && x.cam === 'off';
 for (let i = 0; i < 3 && !apagado(r); i++) {
 await pag('apagar');
 await dormir(PASO);
 r = (await pag('ver')) || r;
 }
 let planB = false;
 const seguro = x => (x.mic === 'off' || x.mic_seguro) && (x.cam === 'off' || x.cam_seguro);
 if (!apagado(r) && disp) {
 // 16-11 plan B: elegir el dispositivo seguro (Iriun) en microfono Y camara, y verificar que quedo elegido
 planB = true;
 for (const tipo of ['mic', 'cam']) {
 for (let i = 0; i < 4 && !r[tipo + '_seguro'] && Date.now() - t0 < LIMITE - 4 * PASO; i++) {
 const e = await pag('elegir_' + tipo);
 await dormir(PASO);
 r = (await pag('ver')) || r;
 if (e && !e.elegido && !e.abierto) break; // no hay selector ni opcion: no insistir
 }
 }
 if (!apagado(r)) { await pag('apagar'); await dormir(PASO); r = (await pag('ver')) || r; }
 }
 const est = {mic: r.mic, cam: r.cam, mic_disp: r.mic_disp, cam_disp: r.cam_disp, mic_seguro: r.mic_seguro,
 cam_seguro: r.cam_seguro, plan_b: planB};
 if (!seguro(r)) return Object.assign(base, est, {ok: false, error: 'no_apague', botones: r.botones});
 if (d.probar) return Object.assign(base, est, {ok: true, probado: true, unirse: r.unirse});
 const u = await pag('unirse');
 if (!u || !u.apretado) return Object.assign(base, est, {ok: false, error: u && seguro(u) ? 'sin_boton' : 'no_apague'});
 let fin = u;
 for (let i = 0; i < 10 && Date.now() - t0 < LIMITE; i++) {
 await dormir(PASO);
 const v = await pag('ver');
 if (v) fin = v;
 if (v && (v.en_reunion || v.esperando)) break;
 }
 return Object.assign(base, est, {ok: true, estado: fin.en_reunion ? 'dentro' : fin.esperando ? 'esperando' : 'apretado',
 boton: u.unirse});
}

// ------------------------------------------------------------------ subtitulo visible (12-11, frases del anime)
// SOLO LECTURA: el texto del subtitulo que se ve sobre el video (YouTube, Netflix, reproductores HTML5 y pistas
// de texto del video), la posicion del video y el titulo. No toca nada de la pagina. Corre en todos los marcos
// (algunos reproductores van en un iframe). El texto es dato no confiable: Claudia solo lo guarda y lo lee.
function pagSubtitulo() {
 const visible = e => {
 if (!e || !e.isConnected) return false;
 const r = e.getBoundingClientRect();
 const s = getComputedStyle(e);
 return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && Number(s.opacity) > 0.05;
 };
 const limpia = t => String(t || '').replace(/\s*\n\s*/g, ' ').replace(/\s+/g, ' ').trim();
 const vids = Array.from(document.querySelectorAll('video')).map(v => {
 const r = v.getBoundingClientRect();
 return {v: v, area: r.width * r.height, sonando: !v.paused && !v.ended && v.readyState > 2};
 }).filter(x => x.area >= 160 * 90 && x.v.isConnected);
 vids.sort((a, b) => (b.sonando - a.sonando) || (b.area - a.area));
 const m = vids[0];
 let sub = '', fuente = '';
 const fijos = ['.ytp-caption-segment', '.player-timedtext-text-container', '.player-timedtext',
 '[data-testid="vilos-subtitles"]', '.vjs-text-track-display', '.jw-text-track-cue', '.plyr__captions',
 '.shaka-text-container', '.atvwebplayersdk-captions-text', '.dss-subtitle-renderer-cue'];
 for (const sel of fijos) {
 const t = limpia(Array.from(document.querySelectorAll(sel)).filter(visible).map(e => e.innerText).join(' '));
 if (t) { sub = t; fuente = sel; break; }
 }
 if (!sub && m) { // pistas de texto del video (activas aunque esten ocultas)
 for (const tr of Array.from(m.v.textTracks || [])) {
 try {
 if (tr.mode === 'disabled' || !tr.activeCues) continue;
 const t = limpia(Array.from(tr.activeCues).map(c => c.text || '').join(' ').replace(/<[^>]+>/g, ''));
 if (t) { sub = t; fuente = 'textTracks'; break; }
 } catch (e) { /* */ }
 }
 }
 if (!sub && m) { // generico: algo "subtitle/caption" cerca del video
 let caja = m.v.parentElement;
 for (let i = 0; i < 5 && caja && caja.parentElement; i++) caja = caja.parentElement;
 if (caja) {
 const t = limpia(Array.from(caja.querySelectorAll('[class*="subtitle" i], [class*="caption" i], [class*="timedtext" i]'))
 .filter(e => visible(e) && !e.querySelector('button, input, a') && (e.innerText || '').length < 300)
 .map(e => e.innerText).join(' '));
 if (t) { sub = t; fuente = 'generico'; }
 }
 }
 let tituloVideo = '';
 for (const sel of ['[data-uia="video-title"]', '.ytp-title-link', 'h1.title', '.erc-current-media-info h1',
 '.current-media-parent-ref', 'h1']) {
 const e = document.querySelector(sel);
 const t = e && limpia(e.innerText);
 if (t && t.length < 200) { tituloVideo = t; break; }
 }
 return {hay: !!m, sonando: !!(m && m.sonando), area: m ? Math.round(m.area) : 0, sub: sub.slice(0, 300), fuente: fuente,
 pos: m ? Number(m.v.currentTime) || 0 : null, dur: m && isFinite(m.v.duration) ? Number(m.v.duration) : null,
 titulo: document.title, titulo_video: tituloVideo, marco_top: window === window.top};
}

// 01-12: SOLO LECTURA. Videos que se ven en la pagina de YouTube (portada, resultados, canal, barra lateral), en el
// orden de la pantalla (arriba->abajo, izquierda->derecha): titulo, canal y direccion /watch?v= o /shorts/. Sin
// duplicados, sin anuncios ni promocionados, sin lo oculto ni lo que ya quedo arriba al bajar. Nunca clics ni teclas.
function pagYtVideos(max) {
 const TARJETA = 'ytd-rich-item-renderer, ytd-video-renderer, ytd-grid-video-renderer, ytd-compact-video-renderer, ' +
 'ytd-reel-item-renderer, ytd-playlist-video-renderer, ytd-playlist-panel-video-renderer, ytd-radio-renderer, ' +
 'ytd-compact-radio-renderer, ytd-playlist-renderer, ytd-compact-playlist-renderer, ytd-movie-renderer, ' +
 'yt-lockup-view-model, ytm-shorts-lockup-view-model, ytm-shorts-lockup-view-model-v2, ytm-video-with-context-renderer, ' +
 'ytm-compact-video-renderer, ytm-rich-item-renderer, ytm-media-item';
 const ANUNCIO = 'ytd-ad-slot-renderer, ytd-in-feed-ad-layout-renderer, ytd-promoted-video-renderer, ' +
 'ytd-promoted-sparkles-web-renderer, ytd-promoted-sparkles-text-search-renderer, ytd-display-ad-renderer, ' +
 'ytd-compact-promoted-video-renderer, ytd-search-pyv-renderer, ytd-banner-promo-renderer, ytd-statement-banner-renderer, ' +
 'ytd-player-legacy-desktop-watch-ads-renderer, ytm-promoted-video-renderer, ytm-promoted-sparkles-web-renderer, ' +
 'ad-slot-renderer, [is-ad]';
 const FUERA = 'ytd-masthead, #masthead-container, tp-yt-app-drawer, ytd-mini-guide-renderer, ytd-miniplayer, ' +
 '#movie_player, ytd-player, .ytp-endscreen-content, .ytp-ce-element';
 const AVISO = /^(patrocinado|sponsored|anuncio|promocionado|publicidad|ad)$/i;
 const DURACION = /^\d{1,2}(:\d{2}){1,2}$/;
 const limpio = s => String(s || '').replace(/\s+/g, ' ').trim();
 const vh = window.innerHeight || 800, vw = window.innerWidth || 1200;
 const vistos = new Set();
 const items = [];
 for (const a of document.querySelectorAll('a[href*="/watch?v="], a[href*="/shorts/"]')) {
 let u;
 try { u = new URL(a.getAttribute('href'), location.href); } catch (e) { continue; }
 if (!/(^|\.)youtube\.com$/i.test(u.hostname)) continue;
 let id = '', lista = '', tipo = 'video';
 if (u.pathname === '/watch') {
 id = u.searchParams.get('v') || '';
 lista = u.searchParams.get('list') || '';
 } else {
 const m = u.pathname.match(/^\/shorts\/([\w-]{11})/);
 if (m) { id = m[1]; tipo = 'short'; }
 }
 if (!/^[\w-]{11}$/.test(id)) continue;
 if (!/^[\w-]{2,80}$/.test(lista)) lista = '';
 if (lista) tipo = lista.startsWith('RD') ? 'mix' : 'playlist';
 const clave = id + '|' + lista;
 if (vistos.has(clave)) continue;
 if (a.closest(FUERA) || a.closest(ANUNCIO)) continue;
 const card = a.closest(TARJETA) || a;
 const r = card.getBoundingClientRect();
 if (r.width < 20 || r.height < 20) continue; // oculto (otra pagina de YouTube guardada)
 if (card.checkVisibility && !card.checkVisibility({checkOpacity: true, checkVisibilityCSS: true})) continue;
 if ((r.top + r.bottom) / 2 <= 0) continue; // ya quedo arriba (se bajo en la pagina)
 if (r.right <= 0 || r.left >= vw) continue; // fuera de la pantalla, de lado
 let marca = false;
 for (const b of card.querySelectorAll('[class*="badge"], [class*="sponsor"], [class*="ad-badge"]')) {
 if (AVISO.test(limpio(b.textContent))) { marca = true; break; }
 }
 if (marca) continue;
 let titulo = '';
 const sel = '#video-title, #video-title-link, .yt-lockup-metadata-view-model__title, ' +
 '.yt-lockup-metadata-view-model-wiz__title, .shortsLockupViewModelHostOutsideMetadataEndpoint, ' +
 '.shortsLockupViewModelHostMetadataTitle, h3 a, h3';
 for (const e of (card === a ? [a] : card.querySelectorAll(sel))) {
 const t = limpio(e.getAttribute('title') || e.textContent);
 if (t && !DURACION.test(t)) { titulo = t; break; }
 }
 if (!titulo) {
 for (const e of card.querySelectorAll('a[href*="' + id + '"]')) {
 const t = limpio(e.getAttribute('title') || e.textContent);
 if (t.length > titulo.length && !DURACION.test(t)) titulo = t;
 }
 }
 if (!titulo) titulo = limpio(a.getAttribute('aria-label'));
 if (!titulo) continue;
 let canal = '', canalUrl = '';
 if (card !== a) {
 const c = card.querySelector('ytd-channel-name a, a[href^="/@"], a[href*="/channel/"], a[href^="/c/"], a[href^="/user/"]');
 if (c) {
 canal = limpio(c.textContent);
 try { canalUrl = new URL(c.getAttribute('href'), location.href).href; } catch (e) { canalUrl = ''; }
 } else {
 const n = card.querySelector('ytd-channel-name #text');
 if (n) canal = limpio(n.textContent);
 }
 }
 vistos.add(clave);
 items.push({id: id, lista: lista, tipo: tipo, titulo: titulo.slice(0, 200), canal: canal.slice(0, 100),
 canal_url: canalUrl.slice(0, 300), top: r.top, left: r.left, alto: r.height});
 }
 // filas: tarjetas cuya parte de arriba esta a la misma altura (tolerancia: un tercio de la tarjeta mas baja)
 items.sort((x, y) => x.top - y.top || x.left - y.left);
 const filas = [];
 for (const it of items) {
 const f = filas[filas.length - 1];
 if (f && Math.abs(it.top - f.top) <= Math.max(12, Math.min(f.alto, it.alto) / 3)) f.items.push(it);
 else filas.push({top: it.top, alto: it.alto, items: [it]});
 }
 const orden = [];
 for (const f of filas) { f.items.sort((x, y) => x.left - y.left); orden.push(...f.items); }
 const enPantalla = orden.filter(x => x.top < vh).length;
 return {titulo: document.title, url: location.href, en_pantalla: enPantalla,
 videos: orden.slice(0, max).map(x => ({id: x.id, lista: x.lista, tipo: x.tipo, titulo: x.titulo,
 canal: x.canal, canal_url: x.canal_url}))};
}

async function ytVideos(d, B) {
 const t = await activa();
 const url = t.url || t.pendingUrl || '';
 const h = hostDe(url);
 if (!/^https?:/i.test(url) || (h !== 'youtube.com' && h !== 'm.youtube.com')) return {ok: false, error: 'no_youtube', pestana: info(t)};
 const m = motivoUrl(url, B);
 if (m) return Object.assign(prohibido(m), {pestana: info(t)});
 let r = null;
 try { r = await enPagina(t.id, pagYtVideos, [Math.min(Math.max(Number(d.max) || 30, 1), 60)]); } catch (e) { r = null; }
 if (!r) return {ok: false, error: 'sin_respuesta', pestana: info(t)};
 return Object.assign({ok: true, pestana: info(t)}, r);
}

async function subtitulo(d, B) {
 let foco = null;
 try { foco = (await chrome.windows.getLastFocused()).id; } catch (e) { /* */ }
 const cands = (await chrome.tabs.query({}))
 .filter(t => /^https?:/i.test(t.url || '') && !t.discarded && !motivoUrl(t.url, B))
 .map(t => {
 let p = 0;
 if (t.audible) p += 40;
 if (t.active) p += t.windowId === foco ? 30 : 15;
 if (SITIOS_VIDEO.test(hostDe(t.url))) p += 5;
 return {t: t, p: p};
 }).filter(x => x.p > 0).sort((a, b) => b.p - a.p).slice(0, 6);
 let mejor = null;
 for (const c of cands) {
 let rs = [];
 try {
 rs = (await chrome.scripting.executeScript({target: {tabId: c.t.id, allFrames: true}, func: pagSubtitulo}))
 .map(x => x && x.result).filter(Boolean);
 } catch (e) { rs = []; }
 const top = rs.find(r => r.marco_top) || rs[0];
 const conVideo = rs.filter(r => r.hay).sort((a, b) => (b.sonando - a.sonando) || (b.area - a.area))[0];
 if (!conVideo) continue;
 const conSub = rs.find(r => r.sub) || null;
 const total = c.p + (conVideo.sonando ? 50 : 0);
 if (!mejor || total > mejor.total) {
 mejor = {total: total, t: c.t, r: {ok: true, sub: conSub ? conSub.sub : '', fuente: conSub ? conSub.fuente : '',
 pos: conVideo.pos, dur: conVideo.dur, sonando: conVideo.sonando, titulo: (top && top.titulo) || c.t.title || '',
 titulo_video: (top && top.titulo_video) || conVideo.titulo_video || ''}};
 }
 }
 if (!mejor) return {ok: false, error: 'sin_video'};
 return Object.assign({pestana: info(mejor.t)}, mejor.r);
}

// ------------------------------------------------------------------ mover una pestana a otra pantalla (16-11)
// "deja la pestana de YouTube en esta pantalla", "pasa esta pestana a la otra pantalla". Solo chrome.tabs /
// chrome.windows (nunca teclas ni mouse). d.tab = id de la pestana (o d.activa = la activa de la ventana enfocada);
// d.pantalla = 'principal' | 'secundaria' | 'otra'; d.no_principal = true (transmitiendo) -> nunca a la principal.
// Si en la pantalla destino ya hay una ventana de Brave, la pestana se va a esa (al final) y queda activa; si no, sale
// a una ventana nueva maximizada en esa pantalla (o, si era la unica pestana de su ventana, se lleva la ventana).
function centroEn(w, p) {
 const b = p.bounds;
 const cx = (w.left || 0) + (w.width || 0) / 2, cy = (w.top || 0) + (w.height || 0) / 2;
 return cx >= b.left && cx < b.left + b.width && cy >= b.top && cy < b.top + b.height;
}

function pantallaDe(w, pantallas) {
 return pantallas.find(p => centroEn(w, p)) || null;
}

async function llevarVentana(winId, a) {
 try { await chrome.windows.update(winId, {state: 'normal'}); } catch (e) { /* */ }
 await chrome.windows.update(winId, {left: a.left, top: a.top, width: a.width, height: a.height});
 try { await chrome.windows.update(winId, {state: 'maximized'}); } catch (e) { /* queda del tamano de la pantalla */ }
 try { await chrome.windows.update(winId, {focused: true}); } catch (e) { /* */ }
}

async function moverPestana(d, B) {
 let t = null;
 if (d.tab !== undefined && d.tab !== null && d.tab !== '') {
 try { t = await chrome.tabs.get(Number(d.tab)); } catch (e) { return {ok: false, error: 'sin_pestana'}; }
 } else {
 t = await activa();
 }
 const url = t.url || t.pendingUrl || '';
 const m = motivoUrl(url, B);
 if (m === 'ajustes o paginas internas de Brave' || m === 'instalar o quitar extensiones') return Object.assign(prohibido(m), {pestana: info(t)});
 let pantallas = [];
 try { if (chrome.system && chrome.system.display) pantallas = await chrome.system.display.getInfo(); } catch (e) { pantallas = []; }
 pantallas = (pantallas || []).filter(p => p && p.bounds && p.bounds.width > 0);
 if (pantallas.length < 2) return {ok: false, error: 'una_pantalla', pestana: info(t)};
 const nombre = p => (p && p.isPrimary ? 'principal' : 'secundaria');
 const origenWin = await chrome.windows.get(t.windowId, {populate: true});
 const origen = pantallaDe(origenWin, pantallas);
 const pedida = String(d.pantalla || 'otra');
 let destino = null;
 if (pedida === 'principal') destino = pantallas.find(p => p.isPrimary);
 else if (pedida === 'secundaria') destino = pantallas.find(p => !p.isPrimary);
 else destino = pantallas.find(p => p !== origen && (!origen || p.id !== origen.id)) || null;
 if (!destino) return {ok: false, error: 'sin_pantalla', pestana: info(t)};
 if (d.no_principal && destino.isPrimary) return {ok: false, error: 'transmision', pestana: info(t), pantalla: 'principal'};
 const a = destino.workArea || destino.bounds;
 const antes = origen ? nombre(origen) : null;
 // ya esta en esa pantalla: solo dejarla activa y al frente
 if (origen && origen.id === destino.id && origenWin.state !== 'minimized') {
 await chrome.tabs.update(t.id, {active: true});
 try { await chrome.windows.update(t.windowId, {focused: true}); } catch (e) { /* */ }
 return {ok: true, modo: 'ya_estaba', pantalla: nombre(destino), antes: antes, pestana: info(t)};
 }
 // otra ventana normal de Brave en la pantalla destino (la ultima usada primero)
 const normales = await chrome.windows.getAll({windowTypes: ['normal']});
 let foco = null;
 try { foco = (await chrome.windows.getLastFocused({windowTypes: ['normal']})).id; } catch (e) { /* */ }
 const alla = normales.filter(w => w.id !== t.windowId && w.state !== 'minimized' && !!w.incognito === !!t.incognito &&
 pantallaDe(w, pantallas) && pantallaDe(w, pantallas).id === destino.id);
 alla.sort((x, y) => (y.id === foco) - (x.id === foco));
 if (alla.length) {
 const w = alla[0];
 await chrome.tabs.move(t.id, {windowId: w.id, index: -1});
 await chrome.tabs.update(t.id, {active: true});
 try { await chrome.windows.update(w.id, {focused: true}); } catch (e) { /* */ }
 return {ok: true, modo: 'ventana_existente', pantalla: nombre(destino), antes: antes, pestana: info(await chrome.tabs.get(t.id))};
 }
 // era la unica pestana de su ventana: se lleva la ventana entera
 if ((origenWin.tabs || []).length <= 1) {
 await llevarVentana(origenWin.id, a);
 return {ok: true, modo: 'ventana_movida', pantalla: nombre(destino), antes: antes, pestana: info(await chrome.tabs.get(t.id))};
 }
 // ventana nueva con esa pestana, en la pantalla destino
 const w = await chrome.windows.create({tabId: t.id, focused: true, left: a.left, top: a.top, width: a.width, height: a.height});
 try { await chrome.windows.update(w.id, {state: 'maximized'}); } catch (e) { /* */ }
 return {ok: true, modo: 'ventana_nueva', pantalla: nombre(destino), antes: antes, pestana: info(await chrome.tabs.get(t.id))};
}

// ------------------------------------------------------------------ 02-12: "Agregar al carro" (compra por voz, opcion B)
// La UNICA excepcion a "cobros/compras/carro = prohibido" (decision del usuario del 02-12): solo tiendas de esta lista
// (las de comprar.TIENDAS; las de marca solo con /cl/), solo un boton con estos textos EXACTOS y solo en la pestana
// que abrio Claudia con el producto elegido (misma direccion). Nunca "Comprar", "Cancelar", "Ir al carro" ni el checkout.
// Claudia (brave_ext.agregar_al_carro) verifica antes producto, precio y cantidad, tras el "si" + "confirmo" del usuario.
const TIENDAS_CARRO = ['spdigital.cl', 'pcfactory.cl', 'winpy.cl', 'solotodo.cl', 'pc-express.cl', 'centrale.cl',
 'campcom.cl', 'infor-ingen.com', 'myshop.cl', 'zmart.cl', 'microplay.cl', 'tecnomas.cl', 'mercadolibre.cl',
 'falabella.com', 'paris.cl', 'ripley.cl', 'lider.cl', 'hites.com', 'lapolar.cl', 'abcdin.cl', 'knasta.cl',
 'sodimac.cl', 'easy.cl', 'tottus.cl', 'jumbo.cl'];
const MARCAS_CARRO = ['samsung.com', 'apple.com', 'lenovo.com', 'hp.com', 'dell.com'];

function tiendaCarro(url) {
 let p;
 try { p = new URL(String(url || '')); } catch (e) { return false; }
 if (p.protocol !== 'https:') return false;
 const h = p.hostname.toLowerCase().replace(/^www\./, '');
 if (TIENDAS_CARRO.some(d => h === d || h.endsWith('.' + d))) return true;
 if (MARCAS_CARRO.some(d => h === d || h.endsWith('.' + d))) return /^\/(cl|es-cl|es_cl|cl-es)(\/|$)/i.test(p.pathname);
 return false;
}

function mismaPagina(a, b) {
 try {
 const x = new URL(a), y = new URL(b);
 return x.hostname.replace(/^www\./, '') === y.hostname.replace(/^www\./, '') &&
 x.pathname.replace(/\/+$/, '') === y.pathname.replace(/\/+$/, '');
 } catch (e) { return false; }
}

// corre DENTRO de la pagina. modo 'revisar' (solo lee: titulo, precios, cantidad y el boton principal) | 'apretar'
function pagCarro(modo, ref) {
 const norm = s => String(s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/\s+/g, ' ').trim();
 const TEXTOS = ['agregar al carro', 'agregar al carrito', 'anadir al carro', 'anadir al carrito', 'agregar a la bolsa',
 'anadir a la bolsa', 'agregar al carro de compras', 'agregar al carrito de compras', 'add to cart',
 'agregar producto al carro', 'agregar producto al carrito'];
 const NO = /\b(comprar|compra ahora|cancelar|pagar|pago|cobro|webpay|checkout|finalizar|ir al carr|ver (el )?carr|buy now|cobro|suscrib|tarjeta|cuotas)/;
 const limpio = s => norm(s).replace(/[^a-z0-9 ]/g, ' ').replace(/\s+/g, ' ').trim();
 const esCarro = s => { const t = limpio(s); return TEXTOS.includes(t) && !NO.test(t); };
 const visible = e => {
 const r = e.getBoundingClientRect();
 if (r.width < 2 || r.height < 2) return false;
 const cs = getComputedStyle(e);
 return cs.visibility !== 'hidden' && cs.display !== 'none' && Number(cs.opacity) > 0.05;
 };
 const textoDe = e => (e.innerText || e.value || e.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim();
 const formSensible = f => !!f && !!f.querySelector('input[type=password], [autocomplete^="cc-"]');
 if (modo === 'apretar') {
 const e = document.querySelector('[data-claude-carro="' + String(ref).replace(/[^a-z0-9]/g, '') + '"]');
 if (!e || !e.isConnected) return {ok: false, error: 'cambio'};
 if (!esCarro(textoDe(e)) || e.disabled || e.getAttribute('aria-disabled') === 'true' || !visible(e) ||
 formSensible(e.form || e.closest('form'))) return {ok: false, error: 'boton_raro'};
 e.scrollIntoView({block: 'center', behavior: 'instant'});
 e.click(); // clic del DOM (no mueve el mouse ni toca la ventana)
 return {ok: true, texto: textoDe(e).slice(0, 60)};
 }
 const meta = n => { const m = document.querySelector('meta[property="' + n + '"], meta[name="' + n + '"]'); return m ? String(m.content || '') : ''; };
 const aNum = s => { const m = String(s || '').replace(/\s/g, '').match(/(\d{1,3}(?:[.,]\d{3})+|\d{4,9})/); return m ? Number(m[1].replace(/[.,]/g, '')) : 0; };
 const h1 = Array.from(document.querySelectorAll('h1')).find(visible) || null;
 const precios = [];
 for (const e of document.querySelectorAll('[itemprop=price]')) { const v = aNum(e.getAttribute('content') || e.textContent); if (v) precios.push(v); }
 for (const n of ['product:price:amount', 'og:price:amount']) { const v = aNum(meta(n)); if (v) precios.push(v); }
 for (const s of document.querySelectorAll('script[type="application/ld+json"]')) {
 const re = /"(?:price|lowPrice)"\s*:\s*"?([\d.,]+)/g;
 let m;
 const txt = String(s.textContent || '').slice(0, 200000);
 while ((m = re.exec(txt)) && precios.length < 60) { const v = aNum(String(m[1]).replace(/[.,]\d{1,2}$/, '')); if (v) precios.push(v); }
 }
 let caja = h1;
 for (let i = 0; caja && i < 5; i++) caja = caja.parentElement;
 const zona = String(((caja || document.body).innerText) || '').slice(0, 20000);
 for (const m of zona.matchAll(/\$\s?(\d{1,3}(?:\.\d{3})+|\d{4,9})/g)) { if (precios.length < 80) precios.push(aNum(m[1])); }
 let cantidad = null;
 for (const e of document.querySelectorAll('input')) {
 const et = norm([e.name, e.id, e.getAttribute('aria-label'), e.getAttribute('placeholder'), e.className].join(' '));
 if (visible(e) && (/qty|quantity|cantidad/.test(et) || (e.type === 'number' && !/precio|price/.test(et)))) {
 cantidad = Number(e.value) || null;
 break;
 }
 }
 const sel = 'button, a[href], input[type=submit], input[type=button], [role=button]';
 const cands = Array.from(document.querySelectorAll(sel)).filter(e => visible(e) && esCarro(textoDe(e)) && !e.disabled);
 const profundidad = e => { let n = 0; for (let x = e; x; x = x.parentElement) n++; return n; };
 const comun = (a, b) => { if (!a || !b) return null; const s = new Set(); for (let x = a; x; x = x.parentElement) s.add(x); for (let y = b; y; y = y.parentElement) if (s.has(y)) return y; return null; };
 let principal = null, ambiguo = false;
 if (cands.length === 1) principal = cands[0];
 else if (cands.length > 1 && h1) {
 const pr = cands.map(e => [profundidad(comun(e, h1)), e]).sort((a, b) => b[0] - a[0]);
 if (pr[0][0] > pr[1][0]) principal = pr[0][1]; else ambiguo = true;
 } else if (cands.length > 1) ambiguo = true;
 let p = null;
 if (principal) {
 let r = principal.getAttribute('data-claude-carro');
 if (!r) { r = 'c' + Math.random().toString(36).slice(2, 10); principal.setAttribute('data-claude-carro', r); }
 const a = principal.closest('a[href]');
 const f = principal.form || principal.closest('form');
 p = {ref: r, texto: textoDe(principal).slice(0, 60), href: a ? a.href.slice(0, 500) : '',
 form_accion: f ? String(f.action || '').slice(0, 500) : '', sensible: formSensible(f)};
 }
 return {ok: true, url: location.href, titulo: document.title.slice(0, 300), h1: h1 ? textoDe(h1).slice(0, 300) : '',
 og: meta('og:title').slice(0, 300), precios: precios.filter(Boolean).slice(0, 80), cantidad: cantidad,
 botones: cands.length, principal: p, ambiguo: ambiguo};
}

async function carroAgregar(d, B) {
 const url = String(d.url || '');
 if (!tiendaCarro(url) || motivoUrl(url, B)) return prohibido('cobros, compras o datos de tarjetas');
 if (d.modo === 'abrir') { // pestana NUEVA con la ficha del producto (no pisa lo que estabas viendo)
 const t = await chrome.tabs.create({url: url, active: true});
 return {ok: true, tab: t.id, pestana: info(t)};
 }
 let t;
 try { t = await chrome.tabs.get(Number(d.tab)); } catch (e) { return {ok: false, error: 'sin_pestana'}; }
 const actual = t.url || t.pendingUrl || '';
 if (!mismaPagina(actual, url) || !tiendaCarro(actual) || motivoUrl(actual, B)) return {ok: false, error: 'otra_pagina', url: actual};
 if (t.status !== 'complete') return {ok: false, error: 'cargando'};
 if (d.modo === 'revisar') return Object.assign({pestana: info(t)}, (await enPagina(t.id, pagCarro, ['revisar', ''])) || {ok: false, error: 'sin_respuesta'});
 if (d.modo === 'apretar') return Object.assign({pestana: info(t)}, (await enPagina(t.id, pagCarro, ['apretar', String(d.ref || '')])) || {ok: false, error: 'sin_respuesta'});
 return {ok: false, error: 'accion'};
}

// ------------------------------------------------------------------ 02-12: series y peliculas en sitios de streaming
// "Claudia, pon Mashle en Crunchyroll" (streaming.py). Solo estos dominios (https). Modos: 'ir' (navegar a una direccion
// del sitio, reusando su pestana si ya hay una; nunca login, cuenta, planes ni cobros), 'leer' (SOLO LECTURA: enlaces de
// series/episodios, botones de reproducir y temporadas, y si la pagina pide perfil o login) y 'apretar' (UN boton
// acotado: reproducir/continuar, una temporada o el UNICO perfil sin candado). Los selectores vienen de Claudia
// (streaming.SITIOS, faciles de ajustar sin recargar la extension); lo que se puede apretar lo deciden las reglas fijas
// de aqui. Nunca escribe nada (ni busqueda: va por direccion), nunca teclas ni mouse.
const STREAMING = {crunchyroll: ['crunchyroll.com'], netflix: ['netflix.com'], disney: ['disneyplus.com'],
 paramount: ['paramountplus.com'], max: ['max.com', 'hbomax.com']};
const RUTA_NO_STREAMING = /\/(login|signin|sign-in|signup|sign-up|registro|register|account|cuenta|billing|payment|pago|cobro|subscribe|suscrib\w*|checkout|plans?|planes|premium|change-?plan|gift|redeem|manage-?profiles?|settings|ajustes)(\/|$)/i;

function urlStreaming(url, doms) {
 let p;
 try { p = new URL(String(url || '')); } catch (e) { return null; }
 if (p.protocol !== 'https:' || p.username || p.password || (p.port && p.port !== '443')) return null;
 const h = p.hostname.toLowerCase().replace(/^www\./, '');
 if (!doms.some(d => h === d || h.endsWith('.' + d))) return null;
 return p;
}

// corre DENTRO de la pagina. modo 'leer' (solo lee) | 'apretar' (ref de un 'leer' anterior + tipo play|temporada|perfil)
function pagStreaming(modo, cfg, ref, tipo, dominios) {
 const norm = s => String(s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/\s+/g, ' ').trim();
 const limpio = s => String(s || '').replace(/\s+/g, ' ').trim();
 const PLAY = /^(continuar|seguir viendo|reanudar|comenzar a ver|comenzar|empezar a ver|empezar|reproducir|ver|ver ahora|ver (el |la )?(episodio|capitulo|temporada|pelicula|t ?\d|e ?\d|s ?\d|desde)|play|resume|continue|continue watching|start watching|watch|watch now|watch (episode|movie|season|s ?\d|e ?\d)|t ?\d+ ?e ?\d+|e ?\d+)\b/;
 const NO = /(suscrib|subscribe|premium|prueba gratis|free trial|comprar|compra|alquil|\brent\b|\bbuy\b|pagar|cancelar|\bpago|\bplan\b|planes|iniciar sesion|inicia sesion|log ?in|sign ?in|sign ?up|registr|crear cuenta|\bcuenta\b|account|tarjeta|\bcard\b|editar|\bedit\b|eliminar|borrar|delete|descargar|download|trailer|avance|compartir|share|calific|\brate\b|watchlist|my list|mi lista|favorit|ver mas|ver todo|ver detalles|mas info|more info)/;
 const NO_PERFIL = /(agregar|anadir|\badd\b|nuevo|new|administrar|manage|editar|\bedit\b|transferir|transfer)/;
 const TEMP = /^(temporada|season|t ?\d+\b|s ?\d+\b)|\b(temporada|season) ?\d+\b/;
 const visible = e => {
 const r = e.getBoundingClientRect();
 if (r.width < 2 || r.height < 2) return false;
 const cs = getComputedStyle(e);
 return cs.visibility !== 'hidden' && cs.display !== 'none';
 };
 const etiqDe = e => limpio(e.getAttribute('aria-label') || e.getAttribute('title') || '');
 const textoDe = e => limpio(e.innerText || e.textContent || '') || etiqDe(e);
 const delSitio = u => {
 try {
 const p = new URL(u, location.href);
 const h = p.hostname.toLowerCase().replace(/^www\./, '');
 return p.protocol === 'https:' && dominios.some(d => h === d || h.endsWith('.' + d)) ? p : null;
 } catch (e) { return null; }
 };
 const re = s => { try { return s ? new RegExp(s, 'i') : null; } catch (e) { return null; } };
 const todos = (css, raiz) => { try { return css ? Array.from((raiz || document).querySelectorAll(css)) : []; } catch (e) { return []; } };
 const cerca = (css, e) => { try { return css ? e.closest(css) : null; } catch (x) { return null; } };
 const marca = (e, pref) => {
 let r = e.getAttribute('data-claude-st');
 if (!r) { r = pref + Math.random().toString(36).slice(2, 10); e.setAttribute('data-claude-st', r); }
 return r;
 };
 const cuerpo = norm(document.body ? String(document.body.innerText || '').slice(0, 4000) : '');
 const gate = /(quien esta viendo|quien eres|who'?s watching|elige (un |tu )?perfil|selecciona (un |tu )?perfil|choose (a |your )?profile|select (a |your )?profile)/.test(cuerpo) ||
 /(select-?profile|profile-?select|profiles?\/select|who-?is-?watching|whoiswatching)/i.test(location.pathname);
 const perfiles = [];
 if (gate) {
 const cand = todos(cfg.perfil).filter(visible);
 for (const e of cand) {
 if (cand.some(o => o !== e && o.contains(e))) continue; // el de afuera (sin duplicados anidados)
 const nombre = textoDe(e).slice(0, 40);
 if (!nombre || NO_PERFIL.test(norm(nombre + ' ' + etiqDe(e)))) continue;
 const bloqueado = !!e.querySelector('[class*="lock" i], [data-testid*="lock" i], [aria-label*="lock" i], [aria-label*="bloque" i]') ||
 /(bloquead|locked|candado|\bpin\b)/.test(norm(etiqDe(e)));
 perfiles.push({e: e, ref: marca(e, 'p'), nombre: nombre, bloqueado: bloqueado});
 }
 }
 const login = /\/(login|signin|sign-in|signup|registro)(\/|$)/i.test(location.pathname) ||
 todos('input[type=password]').some(visible);
 if (modo === 'apretar') {
 const e = document.querySelector('[data-claude-st="' + String(ref).replace(/[^a-z0-9]/g, '') + '"]');
 if (!e || !e.isConnected) return {ok: false, error: 'cambio'};
 if (!visible(e) || e.disabled || e.getAttribute('aria-disabled') === 'true') return {ok: false, error: 'boton_raro'};
 if (login) return {ok: false, error: 'login'};
 const t = norm(textoDe(e) + ' ' + etiqDe(e));
 const a = e.closest('a[href]');
 if (a && !delSitio(a.getAttribute('href'))) return {ok: false, error: 'boton_raro'};
 const f = e.closest('form');
 if (f && f.querySelector('input[type=password], [autocomplete^="cc-"]')) return {ok: false, error: 'boton_raro'};
 if (tipo === 'perfil') {
 const p = perfiles.filter(x => !x.bloqueado);
 if (!gate || perfiles.length !== 1 || p.length !== 1 || p[0].e !== e) return {ok: false, error: 'perfil_no'};
 } else if (tipo === 'play') {
 if (NO.test(t) || !PLAY.test(norm(textoDe(e) || etiqDe(e))) || t.length > 120) return {ok: false, error: 'boton_raro'};
 } else if (tipo === 'temporada') {
 if (NO.test(t) || !TEMP.test(norm(textoDe(e) || etiqDe(e))) || t.length > 120) return {ok: false, error: 'boton_raro'};
 } else return {ok: false, error: 'accion'};
 e.scrollIntoView({block: 'center', behavior: 'instant'});
 e.click(); // clic del DOM (no mueve el mouse ni toca la ventana)
 return {ok: true, texto: textoDe(e).slice(0, 80)};
 }
 const patS = re(cfg.serie), patV = re(cfg.ver);
 const enlaces = [];
 const vistos = new Set();
 for (const a of document.querySelectorAll('a[href]')) {
 const p = delSitio(a.getAttribute('href'));
 if (!p) continue;
 const tipoE = patV && patV.test(p.pathname) ? 'ver' : patS && patS.test(p.pathname) ? 'serie' : '';
 if (!tipoE || cerca(cfg.fuera, a)) continue;
 const card = cerca(cfg.tarjeta, a) || a.parentElement || a;
 const cid = marca(card, 'k');
 const clave = tipoE + '|' + p.pathname + '|' + cid;
 if (vistos.has(clave)) continue;
 vistos.add(clave);
 let titulo = '';
 for (const x of todos(cfg.titulo, card)) {
 const t = textoDe(x);
 if (t && t.length <= 200) { titulo = t; break; }
 }
 const img = card.querySelector('img[alt]');
 const r = card.getBoundingClientRect();
 enlaces.push({tipo: tipoE, href: p.href.slice(0, 500), texto: textoDe(a).slice(0, 200), etiqueta: etiqDe(a).slice(0, 200),
 titulo: titulo.slice(0, 200), alt: img ? limpio(img.alt).slice(0, 200) : '', tarjeta: cid,
 tarjeta_texto: textoDe(card).slice(0, 300), top: Math.round(r.top + window.scrollY),
 left: Math.round(r.left), visible: visible(a) || visible(card)});
 if (enlaces.length >= 200) break;
 }
 const botones = [];
 const yaB = new Set();
 const baseB = todos('button, [role=button], [role=option], [role=menuitem], [role=menuitemradio], [role=tab], a[href]');
 // + lo del selector de temporadas que no sea un boton (sin el contenedor que ya tiene un boton adentro)
 const candB = baseB.concat(todos(cfg.temporada).filter(x => !baseB.some(b => b !== x && x.contains(b))));
 for (const e of candB) {
 if (yaB.has(e) || !visible(e)) continue;
 yaB.add(e);
 const t = textoDe(e) || etiqDe(e);
 const tn = norm(t);
 if (!t || t.length > 80 || NO.test(tn)) continue;
 let tipoB = '';
 if (TEMP.test(tn) && (cerca(cfg.temporada, e) || /^(option|menuitem|menuitemradio|tab)$/.test(e.getAttribute('role') || '') ||
 /^(temporada|season)/.test(tn))) tipoB = 'temporada';
 else if (PLAY.test(tn) || PLAY.test(norm(etiqDe(e)))) tipoB = 'play';
 if (!tipoB) continue;
 let href = '';
 const a = e.closest('a[href]');
 if (a) { const p = delSitio(a.getAttribute('href')); href = p ? p.href.slice(0, 500) : 'otro_sitio'; }
 botones.push({ref: marca(e, 'b'), tipo: tipoB, texto: t.slice(0, 80), etiqueta: etiqDe(e).slice(0, 80), href: href,
 expandido: e.getAttribute('aria-expanded') || '', seleccionado: e.getAttribute('aria-selected') || e.getAttribute('aria-checked') || ''});
 if (botones.length >= 60) break;
 }
 return {ok: true, url: location.href, titulo: document.title.slice(0, 300),
 cabeceras: todos('h1, h2, h3, h4').filter(visible).slice(0, 15).map(e => textoDe(e).slice(0, 200)),
 perfil_gate: gate, perfiles: perfiles.map(x => ({ref: x.ref, nombre: x.nombre, bloqueado: x.bloqueado})),
 login: login, enlaces: enlaces, botones: botones};
}

async function streaming(d, B) {
 const doms = STREAMING[String(d.sitio || '')];
 if (!doms) return {ok: false, error: 'sitio'};
 const esDelSitio = t => !!urlStreaming(t.url || t.pendingUrl || '', doms);
 if (d.modo === 'ir') {
 const url = String(d.url || '');
 const p = urlStreaming(url, doms);
 if (!p || RUTA_NO_STREAMING.test(p.pathname) || motivoUrl(url, B)) return prohibido('una pagina que no es para ver series');
 let t = null;
 if (d.tab) {
 try { t = await chrome.tabs.get(Number(d.tab)); } catch (e) { t = null; }
 if (t && !esDelSitio(t)) t = null;
 }
 if (!t) { // reusar la pestana del sitio que ya este abierta (sin duplicadas)
 let foco = null;
 try { foco = (await chrome.windows.getLastFocused({windowTypes: ['normal']})).id; } catch (e) { /* */ }
 const ts = (await chrome.tabs.query({})).filter(esDelSitio).sort((a, b) =>
 ((b.active && b.windowId === foco) - (a.active && a.windowId === foco)) || (b.active - a.active) ||
 ((b.lastAccessed || 0) - (a.lastAccessed || 0)));
 t = ts[0] || null;
 }
 const reusada = !!t;
 if (t) {
 await chrome.tabs.update(t.id, {url: p.href, active: true});
 try { await chrome.windows.update(t.windowId, {focused: true}); } catch (e) { /* */ }
 } else {
 let win = null;
 try { win = await chrome.windows.getLastFocused({windowTypes: ['normal']}); } catch (e) { win = null; }
 t = await chrome.tabs.create(win ? {windowId: win.id, url: p.href, active: true} : {url: p.href, active: true});
 }
 return {ok: true, tab: t.id, reusada: reusada, pestana: info(t)};
 }
 let t;
 try { t = await chrome.tabs.get(Number(d.tab)); } catch (e) { return {ok: false, error: 'sin_pestana'}; }
 const actual = t.url || t.pendingUrl || '';
 const p = urlStreaming(actual, doms);
 if (!p) return {ok: false, error: 'otro_sitio', url: actual};
 const m = motivoUrl(actual, B);
 if (m) return Object.assign(prohibido(m), {url: actual});
 if (RUTA_NO_STREAMING.test(p.pathname)) return {ok: true, url: actual, login: true, cuenta: true, enlaces: [], botones: [], perfiles: []};
 const cfg = (d.cfg && typeof d.cfg === 'object') ? d.cfg : {};
 let r = null;
 if (d.modo === 'leer') {
 try { r = await enPagina(t.id, pagStreaming, ['leer', cfg, '', '', doms]); } catch (e) { r = null; }
 return Object.assign({pestana: info(t), cargando: t.status !== 'complete'}, r || {ok: false, error: 'sin_respuesta'});
 }
 if (d.modo === 'apretar') {
 const tipo = String(d.tipo || '');
 if (!['play', 'temporada', 'perfil'].includes(tipo)) return {ok: false, error: 'accion'};
 try { r = await enPagina(t.id, pagStreaming, ['apretar', cfg, String(d.ref || ''), tipo, doms]); } catch (e) { r = null; }
 return Object.assign({pestana: info(t)}, r || {ok: false, error: 'sin_respuesta'});
 }
 return {ok: false, error: 'accion'};
}

// ------------------------------------------------------------------ 02-12: controlar el video de streaming por voz
// "Claudia, pausa / sigue / salta el opening / adelanta 30 segundos / ve al minuto 12 / siguiente capitulo / pantalla
// completa / sube el volumen del video / pon subtitulos en espanol" (streaming_video.py). SOLO pestanas https de los
// sitios de STREAMING (fuera de login/cuenta/cobros). Actua sobre el <video> (tambien dentro del reproductor en un iframe,
// como Crunchyroll): pausa, play, mover, ir, volumen; Netflix por su propio reproductor (cambiar currentTime lo rompe).
// Clics SOLO en "Saltar intro" / "Siguiente episodio" (lista blanca de textos, clic del DOM). Nunca teclas ni mouse.
// d.requiere: 'sonando' (un video de esos sitios suena) | 'foco' (o en pausa en la pestana que se ve, sin nada mas
// sonando) | 'cualquiera'. Si no calza: {ok: false, error: 'sin_video' | 'no_suena'} y Claudia sigue con lo de antes.
const VC_OPS = new Set(['pausa', 'play', 'mover', 'ir', 'intro', 'siguiente', 'volumen', 'completa', 'salir_completa', 'subtitulos']);

// corre DENTRO de cada marco de la pagina. op 'info' | 'boton' (arg 'intro' | 'siguiente') | pausa | play | mover |
// ir (arg = segundos) | volumen (arg = {delta, nivel})
function pagVideoCtl(op, arg) {
 const norm = s => String(s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[^a-z0-9 ]+/g, ' ').replace(/\s+/g, ' ').trim();
 const visible = e => {
 const r = e.getBoundingClientRect();
 if (r.width < 2 || r.height < 2) return false;
 const cs = getComputedStyle(e);
 return cs.visibility !== 'hidden' && cs.display !== 'none';
 };
 let top = true;
 try { top = window.top === window; } catch (e) { top = false; }
 if (op === 'boton') {
 const INTRO = /^(saltar|omitir|skip|pular|saltear)( la| el| the)? (intro|introduccion|opening|apertura)$/;
 const SIG = /^(siguiente episodio|siguiente capitulo|proximo episodio|proximo capitulo|episodio siguiente|capitulo siguiente|next episode|play next episode|reproducir siguiente episodio|ver siguiente episodio|reproducir el siguiente episodio)$/;
 const NO = /(suscrib|subscribe|premium|comprar|compra|pagar|cancelar|\bpago|\bplan\b|planes|log ?in|sign|iniciar sesion|cuenta|account|tarjeta|descargar|download)/;
 const pat = arg === 'intro' ? INTRO : arg === 'siguiente' ? SIG : null;
 if (!pat) return {ok: false, error: 'accion'};
 const texto = e => norm(e.innerText || e.textContent || '');
 const etiq = e => norm(e.getAttribute('aria-label') || e.getAttribute('title') || '');
 const mismo = a => {
 try { const p = new URL(a.getAttribute('href'), location.href); return p.protocol === 'https:' && p.hostname === location.hostname ? p : null; } catch (e) { return null; }
 };
 const apretar = (e, t) => {
 if (e.matches('a[href]') && !mismo(e)) return null;
 if (e.closest('form')) return null;
 if (e.disabled || e.getAttribute('aria-disabled') === 'true') return null;
 e.click(); // clic del DOM (no mueve el mouse ni toca la ventana)
 return {ok: true, texto: t.slice(0, 60), top: top};
 };
 for (const e of Array.from(document.querySelectorAll('button, [role=button], a[href]'))) {
 if (!visible(e)) continue;
 const ts = [texto(e), etiq(e)].filter(Boolean);
 if (!ts.some(t => t.length <= 60 && pat.test(t)) || ts.some(t => NO.test(t))) continue;
 const r = apretar(e, ts.find(t => pat.test(t)));
 if (r) return r;
 }
 if (arg === 'siguiente') { // Crunchyroll: titulo "Siguiente episodio" con el enlace al lado
 for (const e of Array.from(document.querySelectorAll('h2, h3, h4, h5, [class*="up-next" i], [class*="next-episode" i]'))) {
 const t = texto(e);
 if (!visible(e) || !(t.length <= 30 && /^(siguiente episodio|proximo episodio|next episode|up next|a continuacion)$/.test(t))) continue;
 let caja = e.parentElement;
 for (let k = 0; k < 3 && caja; k++, caja = caja.parentElement) {
 const a = Array.from(caja.querySelectorAll('a[href]')).find(x => visible(x) && mismo(x) && /\/(watch|video)\//.test(mismo(x).pathname) && !NO.test(texto(x) + ' ' + etiq(x)));
 if (a) { const r = apretar(a, t); if (r) return r; }
 }
 }
 }
 return {ok: false, error: 'sin_boton'};
 }
 const vids = Array.from(document.querySelectorAll('video')).map(v => {
 const r = v.getBoundingClientRect();
 return {v: v, area: r.width * r.height, sonando: !v.paused && !v.ended && v.readyState > 2};
 }).filter(x => x.area >= 160 * 90 && x.v.isConnected);
 vids.sort((a, b) => (b.sonando - a.sonando) || (b.area - a.area));
 const m = vids[0];
 if (op === 'info') {
 return {hay: !!m, sonando: !!(m && m.sonando), area: m ? Math.round(m.area) : 0, top: top, url: String(location.href).slice(0, 500),
 pos: m ? Number(m.v.currentTime) || 0 : 0, dur: m && isFinite(m.v.duration) ? Number(m.v.duration) : 0};
 }
 if (!m) return {ok: false, error: 'sin_video'};
 const v = m.v;
 const dur = isFinite(v.duration) && v.duration > 0 ? Number(v.duration) : 0;
 if (op === 'pausa') { const antes = !v.paused; v.pause(); return {ok: true, antes_sonando: antes}; }
 if (op === 'play') {
 const antes = !v.paused;
 try { const p = v.play(); if (p && p.catch) p.catch(() => {}); } catch (e) { return {ok: false, error: 'no_deja'}; }
 return {ok: true, antes_sonando: antes};
 }
 if (op === 'mover' || op === 'ir') {
 const s = Number(arg) || 0;
 const desde = Number(v.currentTime) || 0;
 let destino = op === 'mover' ? desde + s : s;
 if (op === 'ir' && dur > 1 && destino >= dur) return {ok: false, error: 'pasa_el_final', duracion: dur};
 destino = Math.max(0, dur > 1 ? Math.min(destino, dur - 1) : destino);
 v.currentTime = destino;
 return {ok: true, desde: desde, destino: destino, duracion: dur};
 }
 if (op === 'volumen') {
 const a = arg || {};
 let nv = (a.nivel !== null && a.nivel !== undefined) ? Number(a.nivel) : Number(v.volume) + (Number(a.delta) || 0);
 nv = Math.max(0, Math.min(1, isFinite(nv) ? nv : 1));
 v.volume = nv;
 if (nv > 0 && v.muted) v.muted = false;
 return {ok: true, nivel: Number(v.volume)};
 }
 return {ok: false, error: 'accion'};
}

// corre en el mundo de la PAGINA de Netflix (world MAIN): su reproductor propio (pausa, play, seek, volumen, subtitulos)
function pagNetflix(op, arg) {
 let p = null;
 try {
 const vp = window.netflix.appContext.state.playerApp.getAPI().videoPlayer;
 const ids = vp.getAllPlayerSessionIds() || [];
 const id = ids.find(x => /^watch/.test(String(x))) || ids[0];
 p = id ? vp.getVideoPlayerBySessionId(id) : null;
 } catch (e) { p = null; }
 if (!p) return {ok: false, error: 'netflix_api'};
 try {
 const dur = (Number(p.getDuration()) || 0) / 1000;
 const pos = (Number(p.getCurrentTime()) || 0) / 1000;
 if (op === 'pausa') { const antes = !p.isPaused(); p.pause(); return {ok: true, antes_sonando: antes}; }
 if (op === 'play') { const antes = !p.isPaused(); p.play(); return {ok: true, antes_sonando: antes}; }
 if (op === 'mover' || op === 'ir') {
 const s = Number(arg) || 0;
 let destino = op === 'mover' ? pos + s : s;
 if (op === 'ir' && dur > 1 && destino >= dur) return {ok: false, error: 'pasa_el_final', duracion: dur};
 destino = Math.max(0, dur > 1 ? Math.min(destino, dur - 1) : destino);
 p.seek(Math.round(destino * 1000));
 return {ok: true, desde: pos, destino: destino, duracion: dur};
 }
 if (op === 'volumen') {
 const a = arg || {};
 let nv = (a.nivel !== null && a.nivel !== undefined) ? Number(a.nivel) : Number(p.getVolume()) + (Number(a.delta) || 0);
 nv = Math.max(0, Math.min(1, isFinite(nv) ? nv : 1));
 p.setVolume(nv);
 return {ok: true, nivel: nv};
 }
 if (op === 'subtitulos') {
 const lista = (p.getTimedTextTrackList() || []).filter(t => t && !t.isNoneTrack && !t.isForcedNarrative &&
 /^es(-|$)/i.test(String(t.bcp47 || '')) && String(t.trackType || '') !== 'ASSISTIVE');
 lista.sort((a, b) => (/^es(-419)?$/i.test(String(b.bcp47)) - /^es(-419)?$/i.test(String(a.bcp47))));
 if (!lista.length) return {ok: false, error: 'sin_subtitulos'};
 p.setTimedTextTrack(lista[0]);
 return {ok: true, texto: String(lista[0].displayName || 'Español').slice(0, 40)};
 }
 } catch (e) { return {ok: false, error: 'netflix_api'}; }
 return {ok: false, error: 'accion'};
}

// pantalla completa en el marco de ARRIBA: el reproductor (el iframe del video, o el video) estirado a toda la ventana
// con los mismos nombres que pagPantallaCompleta (asi "sal de pantalla completa" de siempre tambien lo deshace). Si el
// video ya ocupa casi toda la pagina (Netflix, Disney+, Max), basta con la ventana de Brave a pantalla completa.
function pagStreamCompleta(urlMarco, previo) {
 const html = document.documentElement;
 const area = e => { const r = e.getBoundingClientRect(); return r.width * r.height; };
 let objetivo = null;
 if (urlMarco) {
 let u = null;
 try { u = new URL(urlMarco); } catch (e) { u = null; }
 const ifs = Array.from(document.querySelectorAll('iframe')).filter(f => area(f) >= 160 * 90);
 objetivo = ifs.find(f => { try { const s = new URL(f.getAttribute('src') || f.src || '', location.href); return u && s.origin === u.origin && s.pathname === u.pathname; } catch (e) { return false; } }) ||
 ifs.sort((a, b) => area(b) - area(a))[0] || null;
 } else {
 const v = Array.from(document.querySelectorAll('video')).filter(x => area(x) >= 160 * 90).sort((a, b) => area(b) - area(a))[0];
 if (!v) return {ok: false, error: 'sin_video'};
 if (area(v) >= (window.innerWidth || 1) * (window.innerHeight || 1) * 0.8) {
 html.setAttribute('data-claude-pc-previo', previo || 'maximized');
 return {ok: true, modo: 'ventana'};
 }
 objetivo = v;
 }
 if (!objetivo) return {ok: false, error: 'sin_video'};
 for (const st of window.__claudePcEstilos || []) { try { st.remove(); } catch (e) { /* */ } }
 for (const e of window.__claudePcMarcados || []) { try { e.classList.remove('claude-pc-video', 'claude-pc-anc'); } catch (x) { /* */ } }
 const st = document.createElement('style');
 st.textContent = 'html.claude-pc, html.claude-pc body { background: #000 !important; overflow: hidden !important; }\n' +
 'html.claude-pc body *:not(.claude-pc-video) { visibility: hidden !important; }\n' +
 '.claude-pc-anc { transform: none !important; filter: none !important; perspective: none !important; contain: none !important; will-change: auto !important; opacity: 1 !important; clip-path: none !important; }\n' +
 '.claude-pc-video { visibility: visible !important; position: fixed !important; inset: 0 !important; left: 0 !important; top: 0 !important;' +
 ' width: 100vw !important; height: 100vh !important; max-width: none !important; max-height: none !important; margin: 0 !important;' +
 ' padding: 0 !important; border: 0 !important; transform: none !important; z-index: 2147483647 !important; opacity: 1 !important; display: block !important; background: #000 !important; }';
 (document.head || html).appendChild(st);
 const marcados = [objetivo];
 objetivo.classList.add('claude-pc-video');
 for (let e = objetivo.parentElement; e && e !== document.body && e !== html; e = e.parentElement) { e.classList.add('claude-pc-anc'); marcados.push(e); }
 window.__claudePcEstilos = [st];
 window.__claudePcMarcados = marcados;
 html.classList.add('claude-pc');
 html.setAttribute('data-claude-pc-previo', previo || 'maximized');
 let lleno = false; // vuelve a la normalidad si la ventana deja la pantalla completa (F11)
 if (window.__claudePcVigia) removeEventListener('resize', window.__claudePcVigia);
 window.__claudePcVigia = () => {
 const completa = window.innerHeight >= screen.height - 60 || !!document.fullscreenElement;
 if (completa) { lleno = true; return; }
 if (!lleno) return;
 for (const x of window.__claudePcEstilos || []) { try { x.remove(); } catch (e) { /* */ } }
 for (const x of window.__claudePcMarcados || []) { try { x.classList.remove('claude-pc-video', 'claude-pc-anc'); } catch (e) { /* */ } }
 window.__claudePcEstilos = []; window.__claudePcMarcados = [];
 html.classList.remove('claude-pc'); html.removeAttribute('data-claude-pc-previo');
 };
 addEventListener('resize', window.__claudePcVigia);
 return {ok: true, modo: urlMarco ? 'marco' : 'video'};
}

function sitioStreamingDe(t) {
 for (const s of Object.keys(STREAMING)) {
 const p = urlStreaming(t.url || '', STREAMING[s]);
 if (p) return {sitio: s, p: p};
 }
 return null;
}

async function videoControl(d, B) {
 const op = String(d.op || '');
 if (!VC_OPS.has(op)) return {ok: false, error: 'accion'};
 const requiere = ['sonando', 'foco', 'cualquiera'].includes(d.requiere) ? d.requiere : 'sonando';
 const reciente = Number(d.reciente) || -1;
 let foco = null;
 try { foco = (await chrome.windows.getLastFocused({windowTypes: ['normal']})).id; } catch (e) { /* */ }
 const cands = [];
 let otros = 0;
 for (const t of await chrome.tabs.query({})) {
 const x = sitioStreamingDe(t);
 if (!x || t.discarded || RUTA_NO_STREAMING.test(x.p.pathname) || motivoUrl(t.url, B)) {
 if (t.audible && !(t.mutedInfo && t.mutedInfo.muted)) otros++; // otra cosa sonando (YouTube, musica...)
 continue;
 }
 cands.push({t: t, sitio: x.sitio});
 }
 if (!cands.length) return {ok: false, error: 'sin_video'};
 const pri = c => (c.t.audible ? 40 : 0) + (c.t.active && c.t.windowId === foco ? 30 : c.t.active ? 15 : 0) + (c.t.id === reciente ? 20 : 0);
 cands.sort((a, b) => (pri(b) - pri(a)) || ((b.t.lastAccessed || 0) - (a.t.lastAccessed || 0)));
 let mejor = null;
 for (const c of cands.slice(0, 6)) {
 let rs = [];
 try { rs = await chrome.scripting.executeScript({target: {tabId: c.t.id, allFrames: true}, func: pagVideoCtl, args: ['info', null]}); } catch (e) { rs = []; }
 const fr = (rs || []).filter(x => x && x.result && x.result.hay).sort((a, b) => (b.result.sonando - a.result.sonando) || (b.result.area - a.result.area))[0];
 if (!fr) continue;
 const total = pri(c) + (fr.result.sonando ? 100 : 0);
 if (!mejor || total > mejor.total) mejor = {c: c, fr: fr, total: total};
 }
 if (!mejor) return {ok: false, error: 'sin_video'};
 const t = mejor.c.t, sitio = mejor.c.sitio, sonando = !!mejor.fr.result.sonando;
 const base = {tab: t.id, sitio: sitio, sonando: sonando, otros_sonando: otros > 0, pestana: info(t)};
 const enFoco = (t.active && t.windowId === foco) || t.id === reciente;
 if (requiere === 'sonando' && !sonando) return Object.assign(base, {ok: false, error: 'no_suena'});
 if (requiere === 'foco' && !sonando && (otros > 0 || !enFoco)) return Object.assign(base, {ok: false, error: 'no_suena'});
 const marco = Number(mejor.fr.frameId) || 0;
 const enMarco = async (func, args, marcos, mundo) => {
 const o = {target: {tabId: t.id, frameIds: marcos || [marco]}, func: func, args: args};
 if (mundo) o.world = mundo;
 const r = await chrome.scripting.executeScript(o);
 return r && r[0] ? r[0].result : null;
 };
 const alVideo = async (o, a) => {
 if (sitio === 'netflix') { // su reproductor propio; si no responde, el <video> solo para lo seguro
 let r = null;
 try { r = await enMarco(pagNetflix, [o, a], [0], 'MAIN'); } catch (e) { r = null; }
 if (r && (r.ok || r.error !== 'netflix_api')) return r;
 if (o === 'mover' || o === 'ir' || o === 'subtitulos') return r || {ok: false, error: 'netflix_api'};
 }
 if (o === 'subtitulos') return {ok: false, error: 'no_soportado'};
 try { return (await enMarco(pagVideoCtl, [o, a])) || {ok: false, error: 'sin_respuesta'}; } catch (e) { return {ok: false, error: 'sin_respuesta'}; }
 };
 let r = null;
 if (op === 'volumen') r = await alVideo('volumen', {delta: Number(d.delta) || 0, nivel: (d.nivel === null || d.nivel === undefined) ? null : Number(d.nivel)});
 else if (op === 'pausa' || op === 'play' || op === 'subtitulos') r = await alVideo(op, null);
 else if (op === 'mover' || op === 'ir') r = await alVideo(op, Number(d.segundos) || 0);
 else if (op === 'intro' || op === 'siguiente') {
 for (const f of (marco ? [marco, 0] : [0])) {
 let x = null;
 try { x = await enMarco(pagVideoCtl, ['boton', op], [f]); } catch (e) { x = null; }
 if (x && x.ok) { r = Object.assign({boton: true}, x); break; }
 }
 if (!r && op === 'intro') r = Object.assign({boton: false}, await alVideo('mover', Number(d.segundos) || 85));
 if (!r) r = {ok: false, error: 'sin_boton'};
 } else if (op === 'completa') {
 if (!t.active) await chrome.tabs.update(t.id, {active: true});
 const w = await chrome.windows.get(t.windowId);
 let prev = w.state === 'fullscreen' ? 'maximized' : w.state;
 if (prev !== 'normal' && prev !== 'maximized') prev = 'maximized';
 let x = null;
 try { x = await enMarco(pagStreamCompleta, [marco ? String(mejor.fr.result.url || '') : '', prev], [0]); } catch (e) { x = null; }
 if (!x || !x.ok) r = x || {ok: false, error: 'sin_respuesta'};
 else {
 await chrome.windows.update(w.id, {focused: true});
 if (w.state !== 'fullscreen') await chrome.windows.update(w.id, {state: 'fullscreen'});
 r = {ok: true, modo: x.modo, previo: prev, ventana: w.id};
 }
 } else if (op === 'salir_completa') {
 const w = await chrome.windows.get(t.windowId);
 if (w.state !== 'fullscreen') return Object.assign(base, {ok: false, error: 'no_completa'});
 r = await videoCompleta({que: 'salir', tab: t.id}, B);
 }
 return Object.assign(base, r || {ok: false, error: 'sin_respuesta'});
}

// ------------------------------------------------------------------ acciones
const PAGINA =new Set(['leer', 'buscar', 'ubicar', 'actuar', 'desplazar']);

async function hacer(accion, d) {
 const B = await lista();
 if (accion === 'ping') return {ok: true, version: VERSION};
 // 28-10 (sin consola): Claudia la recarga cuando cambian sus archivos (antes: brave://extensions a mano)
 if (accion === 'recargar_extension') {
 setTimeout(() => chrome.runtime.reload(), 400);
 return {ok: true, version: VERSION};
 }
 if (accion === 'estado') return {ok: true, version: VERSION, pestana: info(await activa())};
 if (accion === 'pestanas') return {ok: true, pestanas: (await chrome.tabs.query({})).map(info)};
 if (accion === 'navegar') {
 const m = motivoUrl(d.url, B);
 if (m) return prohibido(m);
 let u = String(d.url || '').trim();
 if (!/^https?:\/\//i.test(u)) u = 'https://' + u;
 const t = await activa();
 await chrome.tabs.update(t.id, {url: u});
 return {ok: true, pestana: info(t)};
 }
 if (accion === 'historial') {
 const t = await activa();
 if (d.que === 'recargar') {
 await chrome.tabs.reload(t.id);
 return {ok: true};
 }
 if (d.que !== 'atras' && d.que !== 'adelante') return {ok: false, error: 'accion'};
 // en la pagina (Navigation API): saber si hay a donde ir y moverse con history.back/forward (sin teclas)
 if (/^https?:/i.test(t.url || '')) {
 try {
 const r = await enPagina(t.id, pagHistorial, [d.que]);
 if (r && r.hecho) return {ok: true};
 } catch (e) { /* pagina sin permiso: se prueba con chrome.tabs */ }
 }
 try {
 if (d.que === 'atras') await chrome.tabs.goBack(t.id);
 else await chrome.tabs.goForward(t.id);
 return {ok: true};
 } catch (e) {
 // a veces chrome.tabs.goBack falla aunque haya historial: history.back() en la pagina y ver si se movio
 if (!/^https?:/i.test(t.url || '')) return {ok: false, error: 'sin_historial', detalle: String(e && e.message || e).slice(0, 120)};
 const antes = t.url;
 try { await enPagina(t.id, pagHistorialCiego, [d.que]); } catch (x) { /* */ }
 for (let i = 0; i < 12; i++) {
 await new Promise(res => setTimeout(res, 150));
 const ahora = await chrome.tabs.get(t.id);
 if ((ahora.pendingUrl || ahora.url) !== antes || ahora.status === 'loading') return {ok: true};
 }
 return {ok: false, error: 'sin_historial', detalle: String(e && e.message || e).slice(0, 120)};
 }
 }
 if (accion === 'video_completa') return await videoCompleta(d, B);
 if (accion === 'video_ir') return await videoIr(d, B); // 30-10: solo video.currentTime (sin teclas)
 if (accion === 'ytm_playlists') return await playlistsYtm(); // solo lectura, direccion fija
 if (accion === 'encontrar_sonar') return await encontrarSonar({probar: !!d.probar}); // direccion y boton fijos
 if (accion === 'concentracion') return await concentracion(d); // 29-10: tapa (no cierra) sitios que distraen
 if (accion === 'reunion_unirse') return await reunionUnirse(d); // 30-10: solo Meet/Teams, mic y camara apagados
 if (accion === 'unirse_reunion_silenciado') return await unirseReunionSilenciado(d); // 16-11: tras "¿Nos unimos?"
 if (accion === 'subtitulo') return await subtitulo(d, B); // 12-11: solo lectura (frases del anime)
 if (accion === 'yt_videos') return await ytVideos(d, B); // 01-12: solo lectura (videos que se ven en YouTube)
 if (accion === 'mover_pestana') return await moverPestana(d, B); // 16-11: pestana a otra pantalla (chrome.windows)
 if (accion === 'carro_agregar') return await carroAgregar(d, B); // 02-12: SOLO "Agregar al carro" (compra opcion B)
 if (accion === 'streaming') return await streaming(d, B); // 02-12: series en Crunchyroll/Netflix/Disney+/Paramount+/Max
 if (accion === 'video_control') return await videoControl(d, B); // 02-12: pausa/play/saltar intro... del video de esos sitios
 if (!PAGINA.has(accion)) return {ok: false, error: 'accion_desconocida'};
 const t = await activa();
 const url = t.url || t.pendingUrl || '';
 if (!/^https?:/i.test(url)) return {ok: false, error: 'pagina_interna', motivo: motivoUrl(url, B), pestana: info(t)};
 if (accion !== 'desplazar') {
 const no = await paginaPermitida(t, B);
 if (no) return Object.assign(no, {pestana: info(t)});
 }
 if (accion === 'leer') return Object.assign({ok: true, pestana: info(t)}, await enPagina(t.id, pagLeer, [Math.min(Number(d.max) || 20000, 60000)]));
 if (accion === 'desplazar') return Object.assign({ok: true}, await enPagina(t.id, pagDesplazar, [String(d.dir || 'bajar'), Number(d.veces) || 1]));
 if (accion === 'buscar') return Object.assign({ok: true}, await enPagina(t.id, pagBuscar, [String(d.texto || ''), Number(d.indice) || 0]));
 if (accion === 'ubicar') {
 const r = await enPagina(t.id, pagUbicar, [String(d.tipo || ''), String(d.texto || ''), B, String(d.ref || '')]);
 if (r && r.candidatos) for (const c of r.candidatos) c.motivo = motivoElemento(c, B);
 if (r && r.info) r.info.motivo = motivoElemento(r.info, B);
 return Object.assign({pestana: info(t)}, r || {ok: false, error: 'sin_respuesta'});
 }
 if (accion === 'actuar') {
 // vuelve a describir el elemento y lo revisa ANTES de actuar (la pagina pudo cambiar desde la confirmacion)
 const r = await enPagina(t.id, pagUbicar, ['ref', '', B, String(d.ref || '')]);
 if (!r || !r.ok) return {ok: false, error: 'cambio'};
 const i = r.info;
 const m = motivoElemento(i, B);
 if (m) return prohibido(m);
 if (d.que === 'clic' && (i.envia || i.publica) && !d.permitir_envio) return {ok: false, error: 'requiere_envio', info: i};
 if (d.que === 'escribir' && i.sensible) return prohibido('contrasenas, campos de contrasena o datos de tarjeta');
 const res = await enPagina(t.id, pagActuar, [String(d.que), String(d.ref), String(d.texto || ''), !!d.permitir_envio]);
 return Object.assign({info: i}, res || {ok: false, error: 'sin_respuesta'});
 }
 return {ok: false, error: 'accion_desconocida'};
}
