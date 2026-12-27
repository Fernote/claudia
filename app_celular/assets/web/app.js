'use strict';
/* Interfaz de Claudia en el celular. Lo nativo (firma, micrófono, audio, alarma, servicio) está en Java: window.Claudia. */
const N = window.Claudia;
const $ = s => document.querySelector(s);
const $$ = s => Array.from(document.querySelectorAll(s));

let info = {};
let estado = {};
let conexion = { conectado: false };
let incluidas = new Set();
let pantallaActual = '';
let sonandoCel = false;

// ---------------------------------------------------------------- pedidos al PC (firmados en Java)
const pendientes = {};
let secuencia = 0;
function pedir(metodo, ruta, cuerpo) {
  return new Promise(res => {
    const id = 'p' + (++secuencia);
    pendientes[id] = res;
    N.pedir(id, metodo, ruta, cuerpo ? JSON.stringify(cuerpo) : '');
  });
}
window.respuesta = (id, codigo, texto) => {
  const f = pendientes[id];
  delete pendientes[id];
  let datos = null;
  try { datos = JSON.parse(texto); } catch (e) { /* no era JSON */ }
  if (f) f({ codigo, datos, ok: codigo >= 200 && codigo < 300 });
};
function errorDe(r) {
  if (r.codigo === -1) return 'No encuentro el PC. ¿Está encendido y con Claudia abierto?';
  if (r.codigo === 401) return 'El PC no reconoce este celular. Vuelve a conectarlo en Ajustes.';
  return (r.datos && r.datos.error) || 'Algo salió mal (' + r.codigo + ').';
}

// ---------------------------------------------------------------- avisos y diálogos
let toastT = 0;
function toast(t, ms) {
  const el = $('#toast');
  el.textContent = t;
  el.classList.add('ver');
  clearTimeout(toastT);
  toastT = setTimeout(() => el.classList.remove('ver'), ms || 2600);
}
function dialogo(titulo, texto, botones) {
  return new Promise(res => {
    $('#m-titulo').textContent = titulo;
    $('#m-texto').textContent = texto;
    const cont = $('#m-botones');
    cont.innerHTML = '';
    botones.forEach(b => {
      const el = document.createElement('button');
      el.className = 'btn ' + (b.clase || '');
      el.textContent = b.texto;
      el.onclick = () => { $('#modal').classList.add('oculto'); res(b.valor); };
      cont.appendChild(el);
    });
    $('#modal').classList.remove('oculto');
  });
}

// ---------------------------------------------------------------- pantallas
// 1.22 (26-11): la barra de abajo tiene 5 (Claudia, Calendario, Trabajo, Buzón, Más); lo demás vive en la pantalla "Más"
// (tarjetas de 2 columnas) y vuelve a "Más" con el botón "‹ Más" o con Atrás. La última pestaña se recuerda
// (localStorage "ultima_pantalla") y la app abre ahí.
const EN_BARRA = ['claudia', 'calendario', 'trabajo', 'buzon', 'mas'];
const EN_MAS = ['botones', 'personaje', 'luces', 'aire', 'vent', 'pc', 'ofertas', 'consolas', 'control', 'archivos', 'dieta', 'ajustes'];   // 1.23: + aire; 1.24: + consolas; 1.34: + control (teclado y mouse); 1.36: + dieta; 26-12: - tele
const PANTALLA_GUARDADA = 'ultima_pantalla';
function pantallaInicial() {
  let p = 'claudia';
  try { p = localStorage.getItem(PANTALLA_GUARDADA) || 'claudia'; } catch (e) { /* sin almacenamiento */ }
  return EN_BARRA.includes(p) || EN_MAS.includes(p) ? p : 'claudia';
}
function mostrar(p) {
  if (p !== 'emparejar' && !EN_BARRA.includes(p) && !EN_MAS.includes(p)) p = 'claudia';
  const antes = pantallaActual;
  pantallaActual = p;
  $$('.pantalla').forEach(s => s.classList.toggle('activa', s.id === 'p-' + p));
  $('#menu').classList.toggle('oculto', p === 'emparejar');
  $$('#menu button').forEach(b => b.classList.toggle('activo', b.dataset.p === p || (b.dataset.p === 'mas' && EN_MAS.includes(p))));
  if (p !== 'emparejar') { try { localStorage.setItem(PANTALLA_GUARDADA, p); } catch (e) { /* sin almacenamiento */ } }
  if ((p === 'mas' || EN_MAS.includes(p)) && p !== antes) { const s = $('#p-' + p); if (s) s.scrollTop = 0; }
  if (['botones', 'personaje', 'luces'].includes(p)) cargarBotones();   // 1.22: cada grupo en su pantalla
  if (p === 'vent') cargarVentilador();    // 1.12: ventilador por infrarrojo (1.22: en su propia pantalla)
  if (p === 'ajustes') pintarAjustes();
  if (p === 'trabajo') cargarTrabajo();
  if (p === 'ofertas') cargarOfertas();
  if (p === 'buzon') abrirBuzon();         // 1.11 (15-11 tarde)
  else pintarMarcaBuzon();
  if (p === 'pc') abrirPc(); else pararPc();   // 1.13 (16-11): se refresca cada 5 s solo a la vista
  if (p === 'aire') abrirAire(); else pararAire();   // 1.23 (28-11): cada 20 s solo a la vista (solo lee)
  if (p === 'control') abrirControl(); else if (antes === 'control') pararControl();   // 1.34 (02-12): teclado y mouse
  if (p === 'consolas') abrirConsolas(); else if (antes === 'consolas') pararConsolas(true);   // 1.24: al salir vuelve a la lista (1.25: huella solo si consolas_huella_entrar)
  if (p === 'calendario') abrirCalendario();   // 1.14 (19-11)
  if (p === 'dieta' && p !== antes) abrirDieta();   // 1.36 (04-12): dieta (lee al abrir; sin refresco periódico)
  if (p === 'archivos' && p !== antes) cargarArchivos();   // 1.38 (09-12): pasar archivos
  if (p === 'claudia') setTimeout(bajarCharla, 50);
}
$$('#menu button').forEach(b => b.onclick = () => { N.vibrarCorto(); mostrar(b.dataset.p); });
$$('[data-ir]').forEach(b => b.onclick = () => { N.vibrarCorto(); mostrar(b.dataset.ir); });   // 1.22: tarjetas de "Más" y "‹ Más"
window.atras = () => {
  if (!$('#modal').classList.contains('oculto')) { $('#modal').classList.add('oculto'); return true; }
  if (!$('#lector').classList.contains('oculto')) { cerrarLector(); return true; }          // 1.15
  if (!$('#c-detalle').classList.contains('oculto')) { cerrarDetalleCal(); return true; }   // 1.14
  if (pantallaActual === 'consolas' && csActual) { cerrarConsola(); return true; }   // 1.24: de una consola a la lista
  if (EN_MAS.includes(pantallaActual)) { mostrar('mas'); return true; }          // 1.22: de una tarjeta vuelve a "Más"
  if (EN_BARRA.includes(pantallaActual) && pantallaActual !== 'claudia') { mostrar('claudia'); return true; }
  return false;
};

// ---------------------------------------------------------------- emparejar
$('#e-btn').onclick = () => {
  const dir = $('#e-dir').value.trim();
  const cod = $('#e-cod').value.replace(/\D/g, '');
  const msg = $('#e-msg');
  if (!dir) { msg.className = 'msg error'; msg.textContent = 'Escribe la dirección que muestra el PC.'; return; }
  if (cod.length !== 6) { msg.className = 'msg error'; msg.textContent = 'El código tiene 6 números.'; return; }
  msg.className = 'msg'; msg.textContent = 'Conectando…';
  $('#e-btn').disabled = true;
  N.emparejar(dir, cod);
};
$('#e-cod').addEventListener('keydown', e => { if (e.key === 'Enter') $('#e-btn').click(); });
$('#e-cod').addEventListener('focus', e => setTimeout(() => e.target.select(), 0));
$('#e-dir').addEventListener('keydown', e => { if (e.key === 'Enter') $('#e-cod').focus(); });

async function trasEmparejar(d) {
  $('#e-btn').disabled = false;
  if (!d.ok) {
    $('#e-msg').className = 'msg error';
    $('#e-msg').textContent = d.error || 'No se pudo conectar.';
    $('#e-msg').scrollIntoView({ block: 'center', behavior: 'smooth' });
    return;
  }
  $('#e-msg').className = 'msg ok';
  $('#e-msg').textContent = '¡Listo! Conectada a ' + (d.nombre_pc || 'tu PC') + '.';
  $('#e-cod').value = '';
  info = JSON.parse(N.info());
  mostrar('claudia');
  sistema('Conectada a ' + (d.nombre_pc || 'tu PC') + ' ♪');
  actualizarChibi();
  await pedirPermisosIniciales();
}

async function pedirPermisosIniciales() {
  const p = info.permisos || {};
  if (!p.notificaciones || !p.microfono) {
    await dialogo('Dos permisos', 'Para hablarle a Claudia necesito el micrófono, y para avisarte (y encontrar tu celular) necesito mostrar avisos.', [{ texto: 'Entendido', valor: 1, clase: 'principal' }]);
    N.pedirPermisosBasicos();
    return; // sigue en el evento "permisos"
  }
  pedirPermisosExtra();
}
let extrasPreguntados = false;
async function pedirPermisosExtra() {
  if (extrasPreguntados) return;
  extrasPreguntados = true;
  info = JSON.parse(N.info());
  const p = info.permisos || {};
  if (!p.bateria) {
    const r = await dialogo('Que Claudia no se duerma',
      'Para que Claudia pueda hacer sonar tu celular aunque no lo estés usando, el teléfono no debe apagarla para ahorrar batería. Gasta muy poco.',
      [{ texto: 'Ahora no', valor: 0 }, { texto: 'Permitir', valor: 1, clase: 'principal' }]);
    if (r) N.pedirBateria();
  }
  if (!p.pantalla_completa) {
    guardarAjuste(AQUI_CLAVE + 'pantalla_completa', '1');   // 1.18: revisarAquiEstoy no lo vuelve a preguntar
    const r = await dialogo('Alarma en pantalla completa',
      'Así, cuando busques tu celular, aparece un botón grande “Ya lo encontré” aunque esté bloqueado.',
      [{ texto: 'Ahora no', valor: 0 }, { texto: 'Permitir', valor: 1, clase: 'principal' }]);
    if (r) N.pedirPantallaCompleta();
  }
}

// 1.18 (21-11): "¡Aquí estoy!" (encontrar mi celular) sobre la pantalla de bloqueo. Hacen falta 3 cosas; si falta
// alguna, la app la pide UNA vez (al abrirla o al volver de los ajustes, de a una) y en Ajustes queda su fila.
const AQUI_CLAVE = 'aqui_estoy_pedido_';
const AQUI_PASOS = [
  { k: 'canal_alarma', titulo: 'Aviso de “Encontrar mi celular”',
    texto: 'El aviso “Encontrar mi celular” está apagado o bajo. En la pantalla que se abre, deja los avisos de Claudia permitidos y ese aviso en “Urgente” (o con ventana emergente y en la pantalla de bloqueo).',
    fn: () => N.pedirCanalAlarma() },
  { k: 'pantalla_completa', titulo: 'Alarma en pantalla completa',
    texto: 'Para que “¡Aquí estoy!” salga encima de la pantalla de bloqueo cuando buscas el celular. En la pantalla que se abre, activa “Permitir notificaciones de pantalla completa” para Claudia.',
    fn: () => N.pedirPantallaCompleta() },
  { k: 'bloqueo', titulo: 'Mostrar en la pantalla de bloqueo',
    texto: 'Tu Xiaomi tiene dos permisos propios que vienen apagados. En la pantalla que se abre, activa “Mostrar en pantalla de bloqueo” y “Mostrar ventanas emergentes mientras se ejecuta en segundo plano” (si pregunta, elige “Permitir siempre”).',
    fn: () => N.pedirBloqueo() },
];
function faltaAquiEstoy(i) {
  const p = (i && i.permisos) || {};
  return AQUI_PASOS.filter(x => (x.k in p) && p[x.k] !== true);
}
let aquiPreguntando = false;
async function revisarAquiEstoy() {
  if (aquiPreguntando || !info || !info.emparejado || typeof N.pedirBloqueo !== 'function') return false;
  const modal = $('#modal');
  if (modal && !modal.classList.contains('oculto')) return false;   // ya hay otra pregunta en pantalla
  const x = faltaAquiEstoy(info).find(y => leerAjuste(AQUI_CLAVE + y.k, '') !== '1');
  if (!x) return false;
  aquiPreguntando = true;
  guardarAjuste(AQUI_CLAVE + x.k, '1');
  try {
    const r = await dialogo(x.titulo, x.texto, [{ texto: 'Ahora no', valor: 0 }, { texto: 'Ir al permiso', valor: 1, clase: 'principal' }]);
    if (r) x.fn();
  } finally { aquiPreguntando = false; }
  return true;
}

// ---------------------------------------------------------------- conversación
const locales = []; // lo que mandé desde aquí, para no repetirlo cuando el PC lo devuelve como evento "tu"
const normal = t => (t || '').toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
let ultimoDia = '';
function hora(t) {
  const d = t ? new Date(t * 1000) : new Date();
  return d.toLocaleTimeString('es-CL', { hour: '2-digit', minute: '2-digit' });
}
function separadorDia(t) {
  const d = t ? new Date(t * 1000) : new Date();
  const clave = d.toDateString();
  if (clave === ultimoDia) return;
  ultimoDia = clave;
  const hoy = new Date().toDateString();
  const ayer = new Date(Date.now() - 864e5).toDateString();
  const el = document.createElement('div');
  el.className = 'dia';
  el.textContent = clave === hoy ? 'Hoy' : clave === ayer ? 'Ayer' : d.toLocaleDateString('es-CL', { weekday: 'long', day: 'numeric', month: 'long' });
  $('#charla').insertBefore(el, $('#escribe'));
}
function burbuja(quien, texto, t, extra) {
  $('#vacio').classList.add('oculto');
  separadorDia(t);
  const el = document.createElement('div');
  el.className = 'm ' + quien + (extra ? ' ' + extra : '');
  const span = document.createElement('span');
  span.className = 'tx';
  if (quien === 'sistema') span.textContent = texto;
  else pintarTexto(span, texto);            // 1.15: saltos de línea, viñetas y enlaces tocables
  el.appendChild(span);
  if (quien !== 'sistema' && esMuyLargo(texto)) {
    const v = document.createElement('button');
    v.type = 'button';
    v.className = 'ver-completo';
    v.textContent = '⤢ Ver completo';
    v.onclick = e => { e.stopPropagation(); abrirLector(texto, t, quien); };
    el.appendChild(v);
  }
  const h = document.createElement('span');
  h.className = 'hora';
  h.textContent = (extra === 'pc' ? 'en el PC · ' : '') + hora(t);
  el.appendChild(h);
  $('#charla').insertBefore(el, $('#escribe'));
  const todos = $$('#charla .m');
  if (todos.length > 300) todos[0].remove();
  if (quien === 'claudia' && !cargandoHistorial && esLargo(texto)) leerDesde(el);   // 1.15: Claudia chica + leer desde arriba
  else bajarCharla();
  return el;
}
function sistema(texto) { return burbuja('sistema', texto); }
// 1.15 (19-11): tras un mensaje largo la charla queda en su comienzo (no al final) unos segundos, aunque llegue
// otra cosa (pregunta, enlaces); si el usuario mueve la charla, manda él.
let leyendo = null, leyendoAt = 0;
function bajarCharla() {
  const c = $('#charla');
  if (leyendo && leyendo.isConnected && Date.now() - leyendoAt < 4000) {
    const y = Math.max(0, c.scrollTop + leyendo.getBoundingClientRect().top - c.getBoundingClientRect().top - 8);
    if (Math.abs(y - c.scrollTop) > 2) c.scrollTo({ top: y, behavior: 'instant' });   // salto directo al comienzo
    return;
  }
  leyendo = null;
  c.scrollTop = c.scrollHeight;
}
function leerDesde(el) {
  autoMini();
  leyendo = el; leyendoAt = Date.now();
  // después de achicar a Claudia la charla cambia de alto: se ubica de nuevo cuando ya se acomodó
  bajarCharla();
  setTimeout(bajarCharla, 80);
  setTimeout(bajarCharla, 350);
}

// ---------------------------------------------------------------- 1.15 (19-11): texto de los mensajes
// Siempre COMPLETO (sin cortes): cada línea en su renglón, "- x" / "• x" / "1. x" con viñeta, enlaces tocables
// (http/https sueltos o [texto](url)) que abren el navegador del celular.
const RE_VINETA = /^\s*(?:([-•*·▪●–])|(\d{1,2}[.)]))\s+(.*)$/;
const RE_ENLACE = /\[([^\]\n]{1,200})\]\((https?:\/\/[^\s)]+)\)|(https?:\/\/[^\s<>"']+)/gi;
function conEnlaces(padre, t) {
  let i = 0, m;
  RE_ENLACE.lastIndex = 0;
  while ((m = RE_ENLACE.exec(t))) {
    if (m.index > i) padre.appendChild(document.createTextNode(t.slice(i, m.index)));
    let u = m[2] || m[3], txt = m[1] || '', resto = '';
    if (!m[2]) { const q = /[.,;:!?)\]]+$/.exec(u); if (q) { resto = q[0]; u = u.slice(0, -resto.length); } }
    if (enlaceOk(u)) {
      const a = document.createElement('a');
      a.className = 'enlace';
      a.href = u;
      a.textContent = txt || u;
      a.onclick = e => { e.preventDefault(); e.stopPropagation(); abrirOferta(u); };
      padre.appendChild(a);
    } else padre.appendChild(document.createTextNode(m[2] ? m[0] : u));
    if (resto) padre.appendChild(document.createTextNode(resto));
    i = m.index + m[0].length;
  }
  if (i < t.length) padre.appendChild(document.createTextNode(t.slice(i)));
}
function pintarTexto(cont, texto) {
  cont.textContent = '';
  String(texto == null ? '' : texto).split('\n').forEach(linea => {
    const v = RE_VINETA.exec(linea);
    const d = document.createElement('span');
    if (v) {
      d.className = 'vi' + (v[2] ? ' num' : '');
      const b = document.createElement('b');
      b.textContent = v[2] || '•';
      d.appendChild(b);
      conEnlaces(d, v[3]);
    } else {
      d.className = 'ln' + (linea.trim() ? '' : ' vacia');
      conEnlaces(d, linea);
    }
    cont.appendChild(d);
  });
}
const LARGO_CHARS = 280, LARGO_LINEAS = 6, MUY_LARGO_CHARS = 600, MUY_LARGO_LINEAS = 12;
function lineasDe(t) { return String(t || '').split('\n').length; }
function esLargo(t) { t = String(t || ''); return t.length > LARGO_CHARS || lineasDe(t) > LARGO_LINEAS; }
function esMuyLargo(t) { t = String(t || ''); return t.length > MUY_LARGO_CHARS || lineasDe(t) > MUY_LARGO_LINEAS; }

// "Ver completo": el mensaje a pantalla completa, letra grande, seleccionable, con botón Copiar
let lectorTexto = '';
function abrirLector(texto, t, quien) {
  lectorTexto = String(texto || '');
  $('#l-titulo').firstChild.textContent = quien === 'tu' ? 'Lo que dijiste' : 'Mensaje de Claudia';
  $('#l-hora').textContent = hora(t);
  pintarTexto($('#l-texto'), lectorTexto);
  $('#l-texto').scrollTop = 0;
  $('#lector').classList.remove('oculto');
}
function cerrarLector() { $('#lector').classList.add('oculto'); }
function copiarTexto(t) {
  let ok = false;
  try { if (typeof N.copiar === 'function') ok = !!N.copiar(t); } catch (e) { ok = false; }
  if (ok) { toast('Copiado'); return; }
  try {
    navigator.clipboard.writeText(t).then(() => toast('Copiado'), () => toast('No pude copiar: mantén apretado el texto para seleccionarlo.', 3500));
  } catch (e) { toast('No pude copiar: mantén apretado el texto para seleccionarlo.', 3500); }
}
$('#l-cerrar').onclick = cerrarLector;
$('#l-copiar').onclick = () => { N.vibrarCorto(); copiarTexto(lectorTexto); };

// ---------------------------------------------------------------- 1.15 (19-11): tamaño de Claudia
// Ajustes > "Claudia en la pantalla": grande (como antes, 34 % del alto) / normal (24 %) / chica (15 %) / solo cabecita.
// Con "Achicarla sola al leer" (por defecto sí) queda como cabecita en la esquina al llegar un mensaje largo o al
// mover la charla con el dedo; tocarla la agranda. Se guarda en localStorage.
const TAM_KEY = 'claudia_tamano', AUTO_KEY = 'claudia_auto_mini', TAMANOS = ['grande', 'normal', 'chica', 'cabecita'];
let cargandoHistorial = false;
function leerAjuste(k, def) { try { const v = localStorage.getItem(k); return v === null ? def : v; } catch (e) { return def; } }
function guardarAjuste(k, v) { try { localStorage.setItem(k, String(v)); } catch (e) { /* sin almacenamiento */ } }
function tamanoClaudia() { const t = leerAjuste(TAM_KEY, 'normal'); return TAMANOS.includes(t) ? t : 'normal'; }
function autoMiniOn() { return leerAjuste(AUTO_KEY, '1') !== '0'; }
function esMini() { return document.body.classList.contains('claudia-mini'); }
function ponerMini(si) {
  document.body.classList.toggle('claudia-mini', !!si);
  if (!si) pintarGlobo();
}
function autoMini() { if (autoMiniOn() && !esMini()) ponerMini(true); }
function ponerTamano(t, guardar) {
  if (!TAMANOS.includes(t)) t = 'normal';
  document.body.dataset.claudia = t;
  if (guardar) guardarAjuste(TAM_KEY, t);
  ponerMini(t === 'cabecita');
  $$('#a-tamano button').forEach(b => b.classList.toggle('activo', b.dataset.tam === t));
}
$('#escena').addEventListener('click', () => {
  if (!esMini()) return;
  N.vibrarCorto();
  ponerMini(false);
  leyendo = null;
});
$$('#a-tamano button').forEach(b => b.onclick = () => { N.vibrarCorto(); ponerTamano(b.dataset.tam, true); toast('Claudia: ' + b.textContent.toLowerCase()); });
$('#a-automini').onchange = e => guardarAjuste(AUTO_KEY, e.target.checked ? '1' : '0');
(function moverCharla() {           // el usuario mueve la charla con el dedo (no los scroll automáticos)
  const c = $('#charla');
  let dedo = 0, y0 = 0;
  const marca = () => { dedo = Date.now(); };
  c.addEventListener('touchstart', e => { marca(); y0 = c.scrollTop; }, { passive: true });
  c.addEventListener('touchmove', marca, { passive: true });
  c.addEventListener('wheel', () => { marca(); y0 = c.scrollTop; }, { passive: true });
  c.addEventListener('scroll', () => {
    if (Date.now() - dedo > 1200) return;
    leyendo = null;
    if (Math.abs(c.scrollTop - y0) > 40) autoMini();
  }, { passive: true });
})();

// indicador "Claudia está pensando…" en la charla
const escribe = document.createElement('div');
escribe.id = 'escribe';
escribe.className = 'm claudia escribiendo oculto';
escribe.innerHTML = '<i></i><i></i><i></i>';
$('#charla').appendChild(escribe);
function pensandoEnCharla(si) {
  escribe.classList.toggle('oculto', !si);
  if (si) bajarCharla();
}

function pintarHistorial(lista) {
  cargandoHistorial = true;               // 1.15: al abrir la app no se achica Claudia por mensajes viejos
  try { pintarHistorialLista(lista); } finally { cargandoHistorial = false; }
}
function pintarHistorialLista(lista) {
  lista.forEach(m => {
    if (m.tipo === 'tu') burbuja('tu', m.texto, m.t, m.origen === 'pc' ? 'pc' : '');
    else if (m.tipo === 'dice') burbuja('claudia', m.texto, m.t);
    else if (m.tipo === 'enlaces') burbujaEnlaces(m.texto, m.enlaces, m.t);
  });
}

// 15-11 (1.10): "Claudia, mándamelo al celular": burbuja con los enlaces tocables (abren el navegador del celular)
function burbujaEnlaces(texto, enlaces, t) {
  const lista = Array.isArray(enlaces) ? enlaces.filter(x => x && enlaceOk(x.url)) : [];
  const el = burbuja('claudia', (lista.length ? '🔗 ' : '📩 ') + (texto || (lista.length ? 'Enlaces' : '')), t, 'enl');
  if (lista.length) {
    const caja = nuevo('div', 'lnks');
    lista.slice(0, 10).forEach(x => {
      const b = nuevo('button', 'lnk');
      b.type = 'button';
      b.appendChild(nuevo('span', 'lt', x.texto || x.url));
      b.appendChild(nuevo('span', 'lu', x.url.replace(/^https?:\/\/(www\.)?/i, '').slice(0, 60) + '  ↗'));
      b.onclick = () => abrirOferta(x.url);
      caja.appendChild(b);
    });
    el.insertBefore(caja, el.querySelector('.hora'));
  }
  bajarCharla();
  return el;
}

async function enviarTexto(texto) {
  texto = (texto || '').trim();
  if (!texto) return;
  locales.push({ t: normal(texto), at: Date.now() });
  const el = burbuja('tu', texto, 0, 'pendiente');
  pensandoEnCharla(true);
  const r = await pedir('POST', '/texto', { texto });
  if (r.ok) {
    el.classList.remove('pendiente');
  } else {
    el.classList.remove('pendiente');
    el.classList.add('fallo');
    el.querySelector('.hora').textContent = 'No llegó · toca para reintentar';
    el.onclick = () => { el.remove(); enviarTexto(texto); };
    pensandoEnCharla(false);
    toast(errorDe(r));
  }
}
// Enviar: el botón y la tecla "enviar" del teclado (formulario: funciona aunque el teclado no mande "Enter")
$('#entrada').addEventListener('submit', e => {
  e.preventDefault();
  const t = $('#txt').value;
  $('#txt').value = '';
  enviarTexto(t);
});
$('#enviar').addEventListener('pointerdown', e => e.preventDefault()); // que tocar enviar no cierre el teclado

// Teclado abierto: se esconde la barra de abajo y Claudia se achica (la pantalla se encoge con adjustResize)
let altoSinTeclado = window.innerHeight;
let tecladoVisto = false;
function escribiendo() { const a = document.activeElement; return !!a && a.tagName === 'INPUT'; }
function revisarTeclado(porTamano) {
  const h = window.innerHeight;
  if (h > altoSinTeclado) altoSinTeclado = h;
  const chico = h < altoSinTeclado * 0.85;
  if (chico) tecladoVisto = true;
  // se cerró el teclado (tecla atrás) con el cuadro aún activo: soltarlo para que vuelva la barra
  if (porTamano && !chico && tecladoVisto && escribiendo()) { tecladoVisto = false; document.activeElement.blur(); }
  const abierto = chico || escribiendo();
  document.body.classList.toggle('teclado', abierto);
  if (abierto && pantallaActual === 'claudia') setTimeout(bajarCharla, 60);
}
window.addEventListener('resize', () => revisarTeclado(true));
document.addEventListener('focusin', () => revisarTeclado(false));
document.addEventListener('focusout', () => setTimeout(() => revisarTeclado(false), 100));

// botones de respuesta (30-10): evento "pregunta" con "opciones" = esos botones; sin la clave (PC viejo) = Sí / No;
// lista vacía = pregunta abierta, sin botones (micrófono o teclado). Cada botón manda su texto tal cual.
let preguntaT = 0;
function pintarOpciones(ops) {
  const caja = $('#sino');
  caja.textContent = '';
  ops.forEach(t => {
    const b = document.createElement('button');
    const esSi = /^s[ií]$/i.test(t), esNo = /^no$/i.test(t);
    b.className = 'btn ' + (esSi ? 'si' : esNo ? 'no' : 'op');
    b.textContent = t;
    b.onclick = () => { N.vibrarCorto(); mostrarSiNo(false); enviarTexto(esSi ? 'sí' : esNo ? 'no' : t); };
    caja.appendChild(b);
  });
  caja.classList.toggle('varias', ops.length > 2 || ops.some(t => t.length > 14));
}
function mostrarSiNo(si, opciones) {
  clearTimeout(preguntaT);
  if (si) {
    const ops = Array.isArray(opciones) ? opciones.filter(t => typeof t === 'string' && t.trim()).slice(0, 4)
                                        : ['Sí', 'No'];
    if (!ops.length) { $('#sino').classList.add('oculto'); return; }
    pintarOpciones(ops);
  }
  $('#sino').classList.toggle('oculto', !si);
  if (si) { preguntaT = setTimeout(() => mostrarSiNo(false), 90000); bajarCharla(); }
}

// ---------------------------------------------------------------- micrófono
const mic = $('#mic');
const micZona = $('#mic-zona');
const micAyuda = $('#mic-ayuda');
let grabando = false, modoToque = false, inicioGrab = 0, yInicio = 0, cancelando = false, relojT = 0;
let placeholderVoz = null;

function ayudaMic(t) { micAyuda.textContent = t; }
function reloj() {
  const s = Math.floor((Date.now() - inicioGrab) / 1000);
  ayudaMic(cancelando ? 'Suelta para cancelar' : (modoToque ? 'Te escucho… toca para enviar' : 'Te escucho… suelta para enviar') + '  0:' + String(s).padStart(2, '0'));
}
function empezarGrabar(toque) {
  if (grabando) return;
  modoToque = !!toque;
  grabando = true;
  cancelando = false;
  inicioGrab = Date.now();
  mic.classList.add('grabando');
  micZona.classList.add('grabando');
  N.vibrarCorto();
  N.grabar();
  reloj();
  relojT = setInterval(reloj, 250);
}
function terminarGrabar(cancelar) {
  if (!grabando) return;
  grabando = false;
  clearInterval(relojT);
  mic.classList.remove('grabando', 'cancelar');
  micZona.classList.remove('grabando');
  if (!cancelar && Date.now() - inicioGrab < 600) {
    N.soltar(true);
    ayudaMic('Mantén apretado mientras hablas');
    return;
  }
  N.soltar(!!cancelar);
  ayudaMic(cancelar ? 'Cancelado' : 'Enviando…');
}
mic.addEventListener('pointerdown', e => {
  e.preventDefault();
  if (modoToque && grabando) { terminarGrabar(false); return; }
  yInicio = e.clientY;
  try { mic.setPointerCapture(e.pointerId); } catch (x) { /* nada */ }
  empezarGrabar(false);
});
mic.addEventListener('pointermove', e => {
  if (!grabando || modoToque) return;
  const lejos = yInicio - e.clientY > 90;
  if (lejos !== cancelando) { cancelando = lejos; mic.classList.toggle('cancelar', lejos); reloj(); }
});
mic.addEventListener('pointerup', () => { if (grabando && !modoToque) terminarGrabar(cancelando); });
mic.addEventListener('pointercancel', () => { if (grabando && !modoToque) terminarGrabar(true); });
mic.addEventListener('contextmenu', e => e.preventDefault());
$('#callar').onclick = () => { N.callar(); N.vibrarCorto(); };

// ---------------------------------------------------------------- estado de Claudia (fase, globo, conexión)
const FASES = {
  escuchando: 'Escuchando', pensando: 'Pensando', procesando: 'Pensando', buscando: 'Buscando',
  leyendo: 'Leyendo', hablando: 'Hablando', cantando: 'Cantando', preparando: 'Preparando',
};
function pintarFase() {
  const chip = $('#chip-fase');
  let fase = estado.fase || '';
  if (sonandoCel) fase = 'hablando';
  let clase = '', texto = '';
  if (estado.espera && !sonandoCel) { clase = 'espera'; texto = 'Descansando'; }
  else if (FASES[fase]) {
    texto = FASES[fase];
    clase = fase === 'cantando' ? 'cantando' : fase === 'hablando' ? 'hablando' : fase === 'escuchando' ? 'escuchando' : 'pensando';
  }
  if (!texto || !conexion.conectado) { chip.classList.add('oculto'); }
  else {
    chip.className = 'fase ' + clase;
    chip.querySelector('.fase-ico').innerHTML = clase === 'espera' ? '💤' : clase === 'escuchando' ? '<i></i>' : '<i></i><i></i><i></i>';
    $('#fase-txt').textContent = texto + (clase === 'pensando' || clase === 'escuchando' ? '…' : '');
  }
  $('#escena').className = clase === 'hablando' || clase === 'cantando' ? 'hablando' : clase === 'espera' ? 'espera' : '';
  pensandoEnCharla(conexion.conectado && ['pensando', 'procesando', 'buscando', 'leyendo'].includes(fase));
}
function pintarGlobo() {
  const g = $('#globo');
  document.body.dataset.pj = estado.personaje || 'claude';     // 1.19 (25-11): colores del personaje (Claude = rojo; 1.20: Claude = negro/crema/naranjo)
  let t = (estado.globo || '').trim();
  const canto = t.startsWith('♪');
  if (canto) t = t.replace(/^♪\s*\[[^\]]*\]\s*/, '♪ ');
  if (!t || !conexion.conectado) { g.classList.add('oculto'); return; }
  $('#globo-txt').textContent = t;
  g.classList.toggle('canto', canto);
  g.classList.remove('oculto');
  // 1.15 (19-11): el globo no corta ni hace scroll: si pasa de 3 líneas se esconde y el texto va a la charla
  if (globoLargo(g, t)) {
    g.classList.add('oculto');
    if (!canto) globoACharla(t);
  }
}
function globoLargo(g, t) {
  if (t.length > 160 || lineasDe(t) > 3) return true;
  const alto = g.offsetHeight;
  if (!alto) return t.length > 110;          // escondido (Claudia cabecita / otra pestaña): por largo
  const lh = parseFloat(getComputedStyle($('#globo-txt')).lineHeight) || 22;
  return $('#globo-txt').scrollHeight > lh * 3.4;
}
// el texto largo del globo normalmente también llega como "dice" a la charla; si en 2,5 s no está, se agrega
// (marcado "del-globo") y el "dice" que llegue después lo reemplaza sin repetirlo
let globoCharlaT = 0, ultimoGloboLargo = '';
function enCharlaYa(t) {
  const n = normal(t);
  return $$('#charla .m.claudia').slice(-4).some(e => { const x = normal(e.querySelector('.tx') ? e.querySelector('.tx').textContent : ''); return x && (x.includes(n) || n.includes(x) && x.length > 40); });
}
function globoACharla(t) {
  if (t === ultimoGloboLargo) return;      // el mismo globo repetido en cada evento "estado": una sola vez
  ultimoGloboLargo = t;
  if (pantallaActual === 'claudia') autoMini();
  clearTimeout(globoCharlaT);
  globoCharlaT = setTimeout(() => { if (!enCharlaYa(t)) { pensandoEnCharla(false); burbuja('claudia', t, 0, 'del-globo'); } }, 2500);
}
function quitarDelGlobo(texto) {
  const n = normal(texto);
  $$('#charla .m.del-globo').forEach(e => { const x = normal(e.querySelector('.tx').textContent); if (x && n.includes(x)) e.remove(); });
}
function pintarConexion() {
  const chip = $('#chip-red');
  const c = conexion;
  let clase = 'sin', texto = 'Sin conexión';
  if (c.llave_mala) texto = 'Vuelve a conectar';
  else if (c.conectado) {
    clase = c.red || 'casa';
    texto = { casa: 'En casa', tailscale: 'Tailscale', prueba: 'Conexión de prueba', otra: 'Conectada' }[clase] || 'Conectada';
    if (c.lugar === 'casa') { clase = 'casa'; texto = 'En casa (sin VPN)'; }
    else if (c.lugar === 'fuera') { clase = 'tailscale'; texto = c.banco ? 'Fuera (VPN en pausa: banco)' : 'Fuera (Tailscale)'; }
  } else if (!info.emparejado) texto = 'Sin conectar';
  chip.className = 'chip ' + clase;
  $('#chip-txt').textContent = texto;
  if (conexion.conectado && despertarEstado === 'abriendo') { clearTimeout(despertarT); despertarEstado = ''; despertarMsg = ''; }
  pintarDespertar();
  pintarFase();
  pintarGlobo();
}

// ---------------------------------------------------------------- 18-12: botón "Encender a Claudia" (despertador aparte, puerto 5061)
// Cuando no hay conexión con Claudia (5060), firma en Java (Cliente.despertar: misma firma HMAC que los demás
// pedidos) y manda POST /despertar al despertador; luego reintenta conectar cada 5 s hasta 3 minutos.
let despertarEstado = '';        // '' | 'abriendo' | 'error'
let despertarMsg = '';
let despertarT = 0, despertarFin = 0;
function pintarDespertar() {
  const caja = $('#despertar-caja');
  if (!caja) return;
  const mostrar = !!info.emparejado && !conexion.conectado && !conexion.llave_mala;
  caja.classList.toggle('oculto', !mostrar);
  const btn = $('#btn-despertar');
  const txt = $('#despertar-msg');
  if (despertarEstado === 'abriendo') {
    btn.disabled = true;
    btn.textContent = 'Abriendo a Claudia…';
    txt.className = 'despertar-msg';
    txt.textContent = despertarMsg || 'Esperando a que encienda…';
  } else {
    btn.disabled = false;
    btn.textContent = 'Encender a Claudia';
    txt.className = 'despertar-msg' + (despertarEstado === 'error' ? ' error' : '');
    txt.textContent = despertarMsg;
  }
}
function pedirDespertarNativo() {
  return new Promise(res => {
    const id = 'd' + (++secuencia);
    pendientes[id] = res;
    if (N.despertar) { try { N.despertar(id); return; } catch (e) { /* cae abajo */ } }
    delete pendientes[id];
    res({ codigo: -1, datos: null, ok: false });
  });
}
async function encenderClaudia() {
  if (despertarEstado === 'abriendo') return;
  despertarEstado = 'abriendo'; despertarMsg = '';
  pintarDespertar();
  let r;
  try { r = await pedirDespertarNativo(); } catch (e) { r = { codigo: -1, datos: null, ok: false }; }
  const d = (r && r.datos) || {};
  if (r.codigo === -1) {
    despertarEstado = 'error';
    despertarMsg = 'No encuentro el despertador de Claudia. ¿Está abierto en el PC?';
    pintarDespertar();
    return;
  }
  if (r.codigo === 401) {
    despertarEstado = 'error';
    despertarMsg = 'El PC no reconoce este celular. Vuelve a conectarlo en Ajustes.';
    pintarDespertar();
    return;
  }
  if (!(r.ok && (d.abriendo || d.ya_encendida)) && r.codigo !== 429) {
    despertarEstado = 'error';
    despertarMsg = d.error || ('No pude encender a Claudia (' + r.codigo + ').');
    pintarDespertar();
    return;
  }
  if (r.codigo === 429) { try { N.reconectar(); } catch (e) { /* nada */ } }
  despertarFin = Date.now() + 180000;      // 3 minutos
  despertarSeguir();
}
function despertarSeguir() {
  if (conexion.conectado) { despertarEstado = ''; despertarMsg = ''; clearTimeout(despertarT); pintarDespertar(); return; }
  if (despertarEstado !== 'abriendo') return;
  if (Date.now() >= despertarFin) {
    despertarEstado = 'error';
    despertarMsg = 'No pude encender a Claudia en 3 minutos. Revisa que el PC esté encendido.';
    clearTimeout(despertarT);
    pintarDespertar();
    return;
  }
  pintarDespertar();
  if (N.reconectar) { try { N.reconectar(); } catch (e) { /* nada */ } }
  clearTimeout(despertarT);
  despertarT = setTimeout(despertarSeguir, 5000);
}
if ($('#btn-despertar')) $('#btn-despertar').onclick = () => { try { N.vibrarCorto(); } catch (e) { /* nada */ } encenderClaudia(); };

// ---------------------------------------------------------------- chibi
const chibi = $('#chibi');
let cuadros = [], cuadroI = 0, animT = 0, claveChibi = '', chibiT = 0, desdePc = null;
const url = n => 'https://claudia.app/chibi/' + n.split('/').map(encodeURIComponent).join('/') + '?w=360';
const tiene = n => incluidas.has(n.toLowerCase());
function enCarpeta(carpeta, clave) {
  // nombres de esa carpeta (sin subcarpetas) cuyo nombre base es "<NN_>clave<_N>"
  const re = new RegExp('^' + (carpeta ? carpeta.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '/' : '') + '(?:\\d+[a-z]?_)?' + clave + '(?:_\\d+)?\\.png$', 'i');
  return Array.from(incluidas).filter(n => re.test(n)).sort();
}
function enSub(carpeta) {
  const re = new RegExp('^' + carpeta + '/[^/]+\\.png$', 'i');
  return Array.from(incluidas).filter(n => re.test(n)).sort();
}
const CLAVE_FASE = { escuchando: 'escuchando', pensando: 'pensando', procesando: 'procesando', buscando: 'buscando', leyendo: 'leyendo', hablando: 'hablando', entendi: 'entendi', duda: 'duda', error: 'error', confirmar: 'confirmar' };
function cuadrosLocales() {
  // Único personaje: Claude (carpeta claude/ dentro de la APK)
  const pj = estado.personaje === 'claude' && enCarpeta('claude', 'reposo').length ? 'claude' : '';
  const pers = !pj && ['tsundere', 'yandere', 'sensei', 'kuudere', 'genki', 'mayordoma'].includes(estado.personalidad) && enCarpeta(estado.personalidad, 'reposo').length ? estado.personalidad : '';
  const base = pj || pers || 'claude';
  let fase = sonandoCel ? 'hablando' : (estado.fase || 'reposo');
  if (estado.espera && !sonandoCel) {
    const d = enSub((base ? base + '/' : '') + 'durmiendo');
    return { cuadros: d.length ? d : enSub('durmiendo'), fps: 1 };
  }
  if (fase === 'cantando') {
    // 01-11: Claude canta con las suyas (claude/cantando, como chibi.js); si no hay, las de Claudia
    let c = enSub((base ? base + '/' : '') + 'cantando');
    if (!c.length && base) c = enSub('cantando');
    if (c.length) return { cuadros: c, fps: 2 };
  }
  const clave = CLAVE_FASE[fase] || 'reposo';
  let lista = base ? enCarpeta(base, clave) : [];
  if (!lista.length) lista = enCarpeta('', clave);
  if (fase === 'hablando') {
    const cerrada = (base ? enCarpeta(base, 'reposo') : []).concat(enCarpeta('', 'reposo')).slice(0, 1);
    if (lista.length && cerrada.length) lista = [lista[0], cerrada[0]];
    return { cuadros: lista, fps: 4 };
  }
  if (!lista.length) lista = enCarpeta(base, 'reposo').concat(enCarpeta('', 'reposo')).slice(0, 1);
  return { cuadros: lista, fps: 1 };
}
// 1.19 (25-11): segunda chibi al lado (dúo, si el PC lo pide)
const chibi2 = $('#chibi2');
let cuadros2 = [];
function ponerChibi(d) {
  const lista = (d.cuadros || []).filter(Boolean);
  if (!lista.length) return;
  const duo = Array.isArray(d.cuadros_duo) ? d.cuadros_duo.filter(Boolean) : [];
  const clave = JSON.stringify([lista, duo, d.fps, d.espejo, d.una_vez]);
  if (clave === claveChibi) return;
  claveChibi = clave;
  cuadros = lista.map(url);
  cuadros2 = duo.map(url);
  // precarga sin repetir (el baile trae ~200 cuadros con repetidos; los pide al PC, nunca vienen en la APK)
  Array.from(new Set(cuadros.concat(cuadros2))).forEach(u => { const i = new Image(); i.src = u; });
  chibi.classList.toggle('espejo', !!d.espejo);
  chibi.classList.add('cambio');
  setTimeout(() => chibi.classList.remove('cambio'), 140);
  clearInterval(animT);
  cuadroI = 0;
  chibi.src = cuadros[0];
  if (chibi2) {
    chibi2.hidden = !cuadros2.length;
    document.body.classList.toggle('chibi-duo', !!cuadros2.length);
    if (cuadros2.length) chibi2.src = cuadros2[0];
  }
  if (cuadros.length > 1) {
    const fps = Math.max(0.3, Math.min(24, Number(d.fps) || 6));
    animT = setInterval(() => {
      if (d.una_vez && cuadroI >= cuadros.length - 1) { clearInterval(animT); return; }   // el baile no se repite
      cuadroI = (cuadroI + 1) % cuadros.length;
      chibi.src = cuadros[cuadroI];
      if (cuadros2.length && chibi2) chibi2.src = cuadros2[cuadroI % cuadros2.length];
    }, 1000 / fps);
  }
}
let recantoN = 0, recantoT = 0;
async function actualizarChibi() {
  if (sonandoCel && !conexion.conectado) { ponerChibi(cuadrosLocales()); return; }
  if (conexion.conectado) {
    const r = await pedir('GET', '/chibi/estado');
    if (r.ok && r.datos && Array.isArray(r.datos.cuadros) && r.datos.cuadros.length) {
      desdePc = r.datos;
      // 1.26 (30-11): el audio de un baile pedido desde aquí suena en el celular: mientras suena, la chibi baila el
      // baile del PC (antes, con el celular sonando, siempre ponía la boca de hablar)
      if (!sonandoCel || r.datos.baile) ponerChibi(r.datos); else ponerChibi(cuadrosLocales());
      // 1.19: al empezar a cantar el PC puede no saber aún si es el baile: vuelve a preguntar hasta 3 veces (cada 1,5 s)
      clearTimeout(recantoT);
      if (r.datos.expresion === 'cantando' && !r.datos.baile && recantoN < 3) { recantoN++; recantoT = setTimeout(actualizarChibi, 1500); }
      else if (r.datos.expresion !== 'cantando') recantoN = 0;
      return;
    }
  }
  ponerChibi(cuadrosLocales());
}
function chibiPronto() { clearTimeout(chibiT); chibiT = setTimeout(actualizarChibi, 250); }

// ---------------------------------------------------------------- botones rápidos
const ICONOS = {
  musica_pausa: '⏯️', musica_siguiente: '⏭️', musica_anterior: '⏮️', que_suena: '🎵',
  volumen_subir: '🔊', volumen_bajar: '🔉', silenciar: '🔇', youtube_pausa: '⏯️', youtube_abrir: '📺',
  claudia_callate: '🤫', claudia_espera: '😴', claudia_despierta: '☀️', bloquear_pc: '🔒',
};
const NOMBRES_GRUPO = { musica: 'Música', volumen: 'Volumen del PC', youtube: 'YouTube', claudia: 'Claudia', pc: 'PC' };
// 1.22 (26-11): los grupos de GET /acciones se reparten en 4 pantallas de "Más" (el resto queda en Botones)
const PANTALLA_DE_GRUPO = {
  Personaje: 'personaje', Personalidad: 'personaje', Disfraz: 'personaje',
  Luces: 'luces', 'Colores de las luces': 'luces', 'Escenas de las luces': 'luces', 'Luces de la gráfica': 'luces',
};
const CONT_DE_PANTALLA = { botones: '#grupos', personaje: '#grupos-personaje', luces: '#grupos-luces' };
const VACIO_DE_PANTALLA = {
  botones: 'No hay botones.', personaje: 'No hay botones de personaje.',
  luces: 'Las luces aparecen cuando Claudia se reinicie con su versión nueva.',
};
function pantallaDeGrupo(g) { return PANTALLA_DE_GRUPO[g] || 'botones'; }
let botonesCargados = false;
async function cargarBotones() {
  const conts = {};
  Object.keys(CONT_DE_PANTALLA).forEach(k => { conts[k] = $(CONT_DE_PANTALLA[k]); });
  if (botonesCargados) return;
  Object.values(conts).forEach(c => { if (c && !c.children.length) c.innerHTML = '<p class="nota centro">Cargando…</p>'; });
  const r = await pedir('GET', '/acciones');
  const lista = r.ok ? (Array.isArray(r.datos) ? r.datos : (r.datos && r.datos.acciones) || []) : null;
  if (!lista) {
    const txt = r.codigo === -1 ? 'Conéctate al PC para ver los botones.' : errorDe(r);
    Object.values(conts).forEach(c => { if (c) { c.innerHTML = ''; const p = document.createElement('p'); p.className = 'nota centro'; p.textContent = txt; c.appendChild(p); } });
    return;
  }
  botonesCargados = true;
  Object.values(conts).forEach(c => { if (c) c.innerHTML = ''; });
  const grupos = {};
  lista.forEach(a => { (grupos[a.grupo || 'otros'] ||= []).push(a); });
  Object.keys(CONT_DE_PANTALLA).forEach(k => {
    if (conts[k] && !Object.keys(grupos).some(g => pantallaDeGrupo(g) === k)) {
      const p = document.createElement('p'); p.className = 'nota centro'; p.textContent = VACIO_DE_PANTALLA[k]; conts[k].appendChild(p);
    }
  });
  Object.keys(grupos).forEach(g => {
    const cont = conts[pantallaDeGrupo(g)] || conts.botones;
    if (!cont) return;
    const sec = document.createElement('div');
    sec.className = 'grupo';
    const h = document.createElement('h2');
    h.textContent = NOMBRES_GRUPO[g] || g.charAt(0).toUpperCase() + g.slice(1);
    sec.appendChild(h);
    const rej = document.createElement('div');
    rej.className = 'rejilla';
    grupos[g].forEach(a => {
      const b = document.createElement('button');
      b.className = 'accion';
      b.dataset.accion = String(a.accion || '');   // 1.21: app.css esconde el disfraz propio de otro personaje (astrónoma = Claude)
      const ico = a.icono && /[^\x00-\x7f]/.test(a.icono) && a.icono.length <= 4 ? a.icono : (ICONOS[a.accion] || '✨');
      b.innerHTML = '<span class="ico"></span><span class="nom"></span>';
      b.querySelector('.ico').textContent = ico;
      b.querySelector('.nom').textContent = a.titulo || a.accion;
      b.onclick = () => accion(a, b);
      rej.appendChild(b);
    });
    sec.appendChild(rej);
    cont.appendChild(sec);
  });
}
async function accion(a, b) {
  N.vibrarCorto();
  b.classList.add('ocupado');
  const r = await pedir('POST', '/accion', a.valor !== undefined ? { accion: a.accion, valor: a.valor } : { accion: a.accion });
  b.classList.remove('ocupado');
  if (r.ok) toast((r.datos && r.datos.dijo) || 'Listo');
  else toast(errorDe(r));
}

// ---------------------------------------------------------------- ventilador por infrarrojo (1.12, 15-11)
// La señal del ventilador (Airolite VT04R) se busca UNA vez con el PC (sus códigos no están publicados): el PC manda
// cada candidato como evento "ventilador" (Java lo transmite, también bloqueado) y aquí se ve "Probando 7 de 84" con
// "¡Se movió!". Lo encontrado lo baja GET /ventilador y queda en caché: los botones lo mandan sin el PC (Puente.ventilador).
// 1.13 (16-11): la búsqueda también corre ENTERA en la app (vl*, más abajo) con los candidatos incluidos en la APK
// (assets\web\ir\ventilador_candidatos.json, los mismos del PC): sirve con el PC apagado o lejos. Lo encontrado se
// guarda aquí (vent_cache con pc_pendiente) y se manda al PC con POST /ventilador/guardar apenas haya conexión.
const VENT_CACHE = 'vent_cache';
const VENT_TXT = { power: 'Botón de encendido enviado', velocidad: 'Velocidad', giro: 'Giro', temporizador: 'Temporizador',
  modo: 'Modo', velocidad_baja: 'Más suave' };
let ventDatos = null, ventBusqueda = { activa: false, etapa: '' }, ventT = 0;
let vl = null, ventCands = null;     // 1.13: búsqueda en el celular (null = no hay) y candidatos de la APK
function ventLeer() { try { return JSON.parse(localStorage.getItem(VENT_CACHE) || 'null'); } catch (e) { return null; } }
function ventGuardar(d) { try { localStorage.setItem(VENT_CACHE, JSON.stringify(d)); } catch (e) { /* sin espacio */ } }
function ventSenalOk(s) {
  return !!(s && typeof s === 'object' && Number.isFinite(s.f) && s.f >= 30000 && s.f <= 60000 && Array.isArray(s.p) &&
    s.p.length >= 4 && s.p.length <= 1024 && s.p.every(x => Number.isFinite(x) && x >= 1 && x <= 200000));
}
function ventSenal(b) {
  const bs = (ventDatos && ventDatos.botones) || {};
  if (b === 'power') return [bs.power, bs.encender].find(ventSenalOk) || null;   // el mismo botón prende y apaga
  return ventSenalOk(bs[b]) ? bs[b] : null;
}
function pintarVentilador() {
  const hay = !!(ventDatos && ventDatos.encontrado);
  $$('[data-vent]').forEach(b => b.classList.toggle('apagado', !ventSenal(b.dataset.vent)));
  $('#vent-buscar').textContent = hay ? '🔎 Buscar la señal de nuevo' : '🔎 Buscar la señal del ventilador';
  $('#vent-nota').textContent = hay
    ? 'Apunta el celular al ventilador. Los botones grises no se encontraron en su control.'
    : 'Primero hay que encontrar la señal (una sola vez): toca “Buscar la señal” (funciona aunque el PC esté apagado) o dile a Claudia “busquemos la señal del ventilador”.';
  pintarBusquedaVent();
}
function pintarBusquedaVent() {
  const v = ventBusqueda || {};
  const caja = $('#vent-busca');
  const ver = !!v.activa || v.etapa === 'pausa';
  caja.classList.toggle('oculto', !ver);
  if (!ver) return;
  const total = v.total || 0, i = v.i || 0;
  const tit = { buscando: 'Buscando la señal…', confirmar: 'Confirmando la señal ' + (v.probando || i),
    prendido: '¡La encontré!', boton: 'Probando el botón: ' + (v.boton || ''), pausa: 'Búsqueda en pausa' }[v.etapa] || 'Ventilador';
  $('#vb-tit').textContent = tit;
  $('#vb-barra').style.width = (total ? Math.min(100, Math.round(100 * i / total)) : 0) + '%';
  $('#vb-txt').textContent = v.pregunta || v.texto || (total ? 'Probando ' + i + ' de ' + total : '');
  $('#vb-txt').classList.toggle('pregunta', !!v.pregunta);
  // 1.13: quién busca (la app sola o Claudia desde el PC) y la pausa entre señales (solo en la búsqueda de la app)
  const quien = $('#vb-quien');
  if (quien) quien.textContent = v.local ? '📱 Buscando desde el celular (sin el PC)' + (v.origen ? ' · ' + v.origen : '')
    : '💻 Claudia la busca desde el PC';
  const paso = $('#vb-paso');
  if (paso) paso.classList.toggle('oculto', !(v.local && ['buscando', 'pausa'].includes(v.etapa)));
  $$('[data-vpaso]').forEach(b => b.classList.toggle('activo', Number(b.dataset.vpaso) === ventPasoMs()));
  const et = v.etapa;
  $('#vb-movio').classList.toggle('oculto', et !== 'buscando');
  $('#vb-si').classList.toggle('oculto', !['confirmar', 'prendido', 'boton'].includes(et));
  $('#vb-no').classList.toggle('oculto', !['confirmar', 'prendido', 'boton'].includes(et));
  $('#vb-ant').classList.toggle('oculto', !['buscando', 'confirmar'].includes(et));
  $('#vb-rep').classList.toggle('oculto', !['confirmar', 'boton'].includes(et));
  $('#vb-seguir').classList.toggle('oculto', et !== 'pausa');
  $('#vb-parar').classList.remove('oculto');                       // 1.13: en pausa = "Cerrar" (antes no se podía)
  $('#vb-parar').textContent = et === 'pausa' ? 'Cerrar' : 'Parar';
}
async function cargarVentilador(forzar) {
  if (!ventDatos) ventDatos = ventLeer();
  pintarVentilador();
  if (!forzar && Date.now() - ventT < 10000) return true;
  // 1.13: lo encontrado en el celular manda hasta que el PC lo tenga (si no, el GET lo borraría de la caché)
  if (ventDatos && ventDatos.pc_pendiente && !(await ventSubirPc())) return false;
  const r = await pedir('GET', '/ventilador');
  if (!r.ok || !r.datos || typeof r.datos !== 'object') return false;   // sin conexión: queda lo de la caché
  if (ventDatos && ventDatos.pc_pendiente) return false;                // se encontró otra mientras tanto
  ventT = Date.now();
  ventDatos = { encontrado: !!r.datos.encontrado, botones: r.datos.botones || {}, fecha: r.datos.fecha || '',
    origen: r.datos.origen || '', control: r.datos.control || '' };
  ventGuardar(ventDatos);
  if (r.datos.busqueda && !vl) ventBusqueda = r.datos.busqueda;         // 1.13: no pisar la búsqueda del celular
  pintarVentilador();
  return true;
}
function ventBoton(b) {
  const acc = b.dataset.vent;
  if (!VENT_TXT[acc]) return;
  if (typeof N.ventilador !== 'function') { toast('Esta versión de la app no tiene el ventilador.'); return; }
  const s = ventSenal(acc);
  if (!s) {
    toast(ventDatos && ventDatos.encontrado ? 'Ese botón no se encontró en el control del ventilador.'
      : 'Primero busca la señal del ventilador (botón de abajo).', 2600);
    return;
  }
  N.vibrarCorto();
  b.classList.add('ocupado');
  let r = {};
  try { r = JSON.parse(N.ventilador(JSON.stringify(s))); } catch (e) { r = { ok: false }; }
  b.classList.remove('ocupado');
  toast(r.ok ? VENT_TXT[acc] : (r.error || 'No pude mandar la señal.'), 1400);
}
async function ventOrden(orden) {
  N.vibrarCorto();
  const r = await pedir('POST', '/ventilador/orden', { orden });
  if (r.ok && r.datos) {
    if (r.datos.busqueda) { ventBusqueda = r.datos.busqueda; pintarBusquedaVent(); }
    if (r.datos.ok === false && r.datos.texto) toast(r.datos.texto, 2600);
  } else if (r.codigo === 404) toast('El PC tiene una versión antigua de Claudia: reinícialo.');
  else toast(errorDe(r));
}

// ---- 1.13 (16-11): la búsqueda ENTERA en el celular (sin el PC). Copia el Buscador de ventilador_ir.py: buscando
// (una señal cada 2/3/5 s) -> "¡Se movió!" = confirmar [elegido, -1, +1, -2] -> "sí" = ¿quedó prendido? -> probar los
// otros botones del control (hasta 5 señales cada uno) -> guardar. Temporizadores con vlGen (cancela lo viejo).
const VENT_PASO = 'vent_paso', VL_PASOS = [2000, 3000, 5000], VL_RETRASO_MS = 600, VL_MAX_VAR = 5;
const VL_ORDEN = ['velocidad', 'giro', 'temporizador', 'modo', 'velocidad_baja'];
const VL_NOMBRE = { power: 'encendido', encender: 'encender', apagar: 'apagar', velocidad: 'velocidad',
  velocidad_baja: 'bajar velocidad', giro: 'giro', temporizador: 'temporizador', modo: 'modo' };
const VL_AVISO = { velocidad: 'Mando el botón de velocidad: mira el ventilador.',
  giro: 'Mando el botón de giro: mira si empieza o deja de girar.',
  temporizador: 'Mando el botón del temporizador: mira su lucecita.', modo: 'Mando el botón de modo: mira si cambia.',
  velocidad_baja: 'Mando el botón de bajar la velocidad: mira el ventilador.' };
const VL_PREGUNTA = { velocidad: '¿Cambió la velocidad?', giro: '¿Empezó o dejó de girar?',
  temporizador: '¿Cambió el temporizador o hizo bip?', modo: '¿Cambió el modo?', velocidad_baja: '¿Bajó la velocidad?' };
let vlGen = 0, vlT = 0, vlPantalla = false;
const vlReloj = { ahora: () => Date.now(), luego: (fn, ms) => setTimeout(fn, ms), cancelar: t => clearTimeout(t) };
function ventPasoMs() {
  let v = 0;
  try { v = parseInt(localStorage.getItem(VENT_PASO), 10); } catch (e) { /* sin almacenamiento */ }
  return VL_PASOS.includes(v) ? v : 3000;
}
function vlClave(c) {
  const b = (c && c.botones) || {};
  return ['power', 'encender', 'velocidad'].find(k => Array.isArray(b[k]) && b[k].length && ventSenalOk(b[k][0])) || null;
}
function vlSenalBusqueda(c) { const k = vlClave(c); return k ? c.botones[k][0] : null; }
async function ventCargarCands() {
  if (ventCands && ventCands.length) return ventCands;
  try {
    const r = await fetch('ir/ventilador_candidatos.json');
    const d = await r.json();
    ventCands = ((d && d.controles) || []).filter(c => c && typeof c === 'object' && vlClave(c));
  } catch (e) { ventCands = []; }
  return ventCands;
}
function vlMandar(s) {
  if (typeof N.ventilador !== 'function') return { ok: false, error: 'Esta versión de la app no tiene el ventilador.' };
  if (!ventSenalOk(s)) return { ok: false, error: 'Esa señal no sirve.' };
  try { return JSON.parse(N.ventilador(JSON.stringify(s))) || { ok: false }; } catch (e) { return { ok: false }; }
}
function vlProgramar(fn, ms) {
  vlReloj.cancelar(vlT);
  const g = vlGen;
  vlT = vlReloj.luego(() => { if (g === vlGen && vl) fn(); }, ms);
}
function vlActiva() { return !!vl && ['buscando', 'confirmar', 'prendido', 'boton'].includes(vl.etapa); }
function vlPintar(texto, pregunta) {
  if (!vl) return;
  const c = vl.etapa === 'confirmar' ? vl.lista[vl.conf] : vl.control;
  ventBusqueda = { activa: vlActiva(), etapa: vl.etapa, i: vl.i + 1, total: vl.lista.length, texto: texto || '',
    pregunta: pregunta || '', local: true, origen: c && c.origen ? c.origen.replace(/^Flipper-IRDB /, '') : '',
    probando: vl.conf === null ? undefined : vl.conf + 1, boton: vl.boton ? VL_NOMBRE[vl.boton] : '' };
  pintarBusquedaVent();
  const prender = vlActiva();                 // pantalla prendida mientras busca (si se apaga, la búsqueda se para)
  if (prender !== vlPantalla && typeof N.pantallaEncendida === 'function') { try { N.pantallaEncendida(prender); } catch (e) { /* */ } }
  vlPantalla = prender;
}
function vlTextoBusqueda() {
  const total = vl.lista.length, n = Math.max(1, vl.i + 1);
  const min = Math.max(1, Math.round((total - n) * ventPasoMs() / 60000));
  return 'Señal ' + n + ' de ' + total + ' · faltan unos ' + min + ' min';
}
async function vlEmpezar(desde) {
  const cs = await ventCargarCands();
  if (!cs.length) { toast('No encontré la lista de señales dentro de la app.', 3000); return false; }
  if (typeof N.ventilador !== 'function') { toast('Esta versión de la app no tiene el ventilador.'); return false; }
  if (typeof N.tieneInfrarrojo === 'function' && !N.tieneInfrarrojo()) { toast('Este celular no tiene emisor infrarrojo.', 3000); return false; }
  if (!(desde >= 0 && desde < cs.length)) desde = 0;      // ya se probaron todas: de nuevo desde la primera
  vlGen++;
  vl = { etapa: 'buscando', lista: cs, i: desde - 1, enviados: [], conf: null, probar: [], tope: -1, control: null,
    botonesOk: {}, pendientes: [], boton: null, variante: 0 };
  vlPintar('Empiezo en un momento: apunta el celular al ventilador.');
  vlProgramar(vlTick, 1500);
  return true;
}
function vlTick() {
  if (!vl || vl.etapa !== 'buscando') return;
  vl.i++;
  if (vl.i >= vl.lista.length) {
    vl.i = vl.lista.length - 1;
    vl.etapa = 'pausa';
    vlPintar('Probé las ' + vl.lista.length + ' señales y el ventilador no reaccionó. Acércate a 1 o 2 metros y toca “Seguir buscando” para empezar de nuevo.');
    N.vibrarCorto();
    return;
  }
  const r = vlMandar(vlSenalBusqueda(vl.lista[vl.i]));
  if (!r.ok) {
    vl.i--;
    vl.etapa = 'pausa';
    vlPintar(r.error || 'No pude mandar la señal. Toca “Seguir buscando” para intentarlo de nuevo.');
    return;
  }
  vl.enviados.push({ t: vlReloj.ahora(), i: vl.i });
  vl.enviados = vl.enviados.slice(-12);
  vlPintar(vlTextoBusqueda());
  vlProgramar(vlTick, ventPasoMs());
}
function vlElegir() {
  // la que movió al ventilador: la última enviada al menos 0,6 s antes del toque (lo que demora uno en reaccionar)
  const t = vlReloj.ahora() - VL_RETRASO_MS;
  const previos = vl.enviados.filter(e => e.t <= t);
  if (previos.length) return previos[previos.length - 1].i;
  return vl.enviados.length ? vl.enviados[0].i : Math.max(0, vl.i);
}
function vlResponder(que) {
  if (!vl) return false;
  const et = vl.etapa;
  if (que === 'parar') { vlParar(); return true; }
  if (et === 'buscando') {
    if (!['si', 'anterior', 'repite'].includes(que)) return false;
    let c = vlElegir();
    if (que === 'anterior') c = Math.max(0, c - 1);
    vlAConfirmar(c);
    return true;
  }
  if (et === 'pausa') {
    if (que !== 'sigue') return false;
    vlEmpezar(vl.i + 1);
    return true;
  }
  if (et === 'confirmar') {
    if (que === 'si') { vlEncontrado(); return true; }
    if (que === 'repite') { vlProbarUno(vl.conf, false); return true; }
    if (que === 'anterior' || que === 'siguiente') {
      const c = vl.conf + (que === 'anterior' ? -1 : 1);
      if (c >= 0 && c < vl.lista.length) { vl.conf = c; vlProbarUno(c, true); } else toast('No hay otra señal para ese lado.');
      return true;
    }
    if (que === 'no' || que === 'sigue') { vlSiguienteAConfirmar(); return true; }
    return false;
  }
  if (et === 'prendido') {
    if (que === 'si' || que === 'sigue') { vlProbarBotones(); return true; }
    if (que === 'no') { vlPrenderYSeguir(); return true; }
    return false;
  }
  if (et === 'boton') {
    if (que === 'si') { vlBotonOk(); return true; }
    if (que === 'no' || que === 'sigue') { vlBotonNo(); return true; }
    if (que === 'repite') { vlMandarBoton('Va de nuevo…'); return true; }
  }
  return false;
}
function vlAConfirmar(c) {
  vl.etapa = 'confirmar';
  const vistos = [];
  [c, c - 1, c + 1, c - 2].forEach(k => { if (k >= 0 && k < vl.lista.length && !vistos.includes(k)) vistos.push(k); });
  vl.tope = Math.max(c, ...vistos);     // al seguir buscando, desde la que sigue a lo ya confirmado
  vl.conf = vistos.length ? vistos.shift() : c;
  vl.probar = vistos;
  vlProbarUno(vl.conf, true);
}
function vlProbarUno(c, avisar) {
  vlGen++;
  vlPintar(avisar ? 'Mando otra vez la señal ' + (c + 1) + ': mira el ventilador.' : 'Va de nuevo…');
  vlProgramar(() => {
    const r = vlMandar(vlSenalBusqueda(vl.lista[c]));
    if (!r.ok) { vlPintar(r.error || 'No pude mandar la señal.'); return; }
    vlProgramar(() => vlPintar('Señal ' + (c + 1) + ' de ' + vl.lista.length, '¿Hizo algo el ventilador?'), 1200);
  }, 900);
}
function vlSiguienteAConfirmar() {
  if (vl.probar.length) { vl.conf = vl.probar.shift(); vlProbarUno(vl.conf, true); return; }
  const hasta = Math.max(vl.i, vl.conf || 0, vl.tope);
  vlGen++;
  vl.etapa = 'buscando';
  vl.i = hasta;
  vl.conf = null;
  vl.enviados = [];
  vlPintar('Ok, sigo buscando desde la señal ' + Math.min(vl.lista.length, hasta + 2) + '.');
  vlProgramar(vlTick, 2500);
}
function vlEncontrado() {
  const c = vl.lista[vl.conf], b = c.botones || {};
  const clave = vlClave(c);
  vl.control = c;
  vl.botonesOk = { [clave]: vlSenalBusqueda(c) };
  if (Array.isArray(b.apagar) && ventSenalOk(b.apagar[0])) vl.botonesOk.apagar = b.apagar[0];
  vl.pendientes = VL_ORDEN.filter(k => Array.isArray(b[k]) && !(k in vl.botonesOk))
    .map(k => [k, b[k].filter(ventSenalOk).slice(0, VL_MAX_VAR)]).filter(x => x[1].length);
  vlGuardar(true);
  N.vibrarCorto();
  if (!vl.pendientes.length) { vlTerminar(); return; }
  vlGen++;
  vl.etapa = 'prendido';
  vlPintar('¡Encontré la señal! Ahora pruebo los otros botones de ese control.', '¿El ventilador quedó prendido?');
}
function vlPrenderYSeguir() {
  vlGen++;
  vlPintar('Lo prendo…');
  const clave = 'power' in vl.botonesOk ? 'power' : Object.keys(vl.botonesOk)[0];
  vlProgramar(() => { vlMandar(vl.botonesOk[clave]); vlProgramar(vlProbarBotones, 2000); }, 600);
}
function vlProbarBotones() {
  vlGen++;
  if (!vl.pendientes.length) { vlTerminar(); return; }
  vl.boton = vl.pendientes[0][0];
  vl.variante = 0;
  vl.etapa = 'boton';
  vlMandarBoton(VL_AVISO[vl.boton] || 'Ahora otro botón.');
}
function vlMandarBoton(aviso) {
  vlGen++;
  const [boton, lista] = vl.pendientes[0];
  vlPintar(aviso);
  vlProgramar(() => {
    const r = vlMandar(lista[Math.min(vl.variante, lista.length - 1)]);
    if (!r.ok) { vlPintar(r.error || 'No pude mandar la señal.'); return; }
    vlProgramar(() => vlPintar('Botón ' + VL_NOMBRE[boton] + (lista.length > 1 ? ' (señal ' + (vl.variante + 1) + ' de ' + lista.length + ')' : ''),
      VL_PREGUNTA[boton] || '¿Funcionó?'), 1200);
  }, 900);
}
function vlBotonOk() {
  const [boton, lista] = vl.pendientes.shift();
  vl.botonesOk[boton] = lista[Math.min(vl.variante, lista.length - 1)];
  vlGuardar(false);
  vlProbarBotones();
}
function vlBotonNo() {
  const lista = vl.pendientes[0][1];
  vl.variante++;
  if (vl.variante < lista.length) { vlMandarBoton('Pruebo otra señal para ese botón: mira el ventilador.'); return; }
  vl.pendientes.shift();                 // sin más señales: ese botón queda sin usar
  vlProbarBotones();
}
function vlParar() {
  if (!vl) return;
  if (['prendido', 'boton'].includes(vl.etapa)) { vlTerminar(); return; }
  vlGen++;
  vlReloj.cancelar(vlT);
  if (vl.etapa === 'pausa') { vl = null; ventBusqueda = { activa: false, etapa: '' }; vlPantallaOff(); pintarBusquedaVent(); return; }
  vl.etapa = 'pausa';
  vl.conf = null;
  vlPintar('Paré en la señal ' + (vl.i + 1) + ' de ' + vl.lista.length + '. Toca “Seguir buscando” para seguir donde quedé.');
}
function vlCancelar() {
  if (!vl) return;
  vlGen++;
  vlReloj.cancelar(vlT);
  vl = null;
  vlPantallaOff();
}
function vlPantallaOff() {
  if (vlPantalla && typeof N.pantallaEncendida === 'function') { try { N.pantallaEncendida(false); } catch (e) { /* */ } }
  vlPantalla = false;
}
function vlFecha() {
  const d = new Date(), p = n => String(n).padStart(2, '0');
  return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate()) + ' ' + p(d.getHours()) + ':' + p(d.getMinutes());
}
function vlGuardar(subir) {
  const c = vl.control || {};
  ventDatos = { encontrado: true, botones: Object.assign({}, vl.botonesOk), fecha: vlFecha(), control: c.id || '',
    origen: c.origen || '', sin_confirmar: VL_ORDEN.filter(k => (c.botones || {})[k] && !(k in vl.botonesOk)),
    local: true, pc_pendiente: true };
  ventGuardar(ventDatos);
  if (subir) ventSubirPc();
}
function vlTerminar() {
  vlGen++;
  vlReloj.cancelar(vlT);
  vlGuardar(true);
  const hay = VL_ORDEN.filter(k => k in vl.botonesOk).map(k => VL_NOMBRE[k]);
  vl = null;
  ventBusqueda = { activa: false, etapa: '' };
  vlPantallaOff();
  pintarVentilador();
  toast('Listo, guardé el control del ventilador (encendido' + (hay.length ? ', ' + hay.join(', ') : '') + '). Ya puedes usar los botones.', 4500);
}
async function ventSubirPc() {
  // 1.13: deja lo encontrado en el celular también en el PC (memoria\ventilador_ir.json); si no hay conexión, queda
  // pc_pendiente y se reintenta al abrir Botones (cargarVentilador)
  const d = ventDatos;
  if (!d || !d.pc_pendiente) return true;
  const r = await pedir('POST', '/ventilador/guardar', { control: d.control, origen: d.origen, fecha: d.fecha,
    botones: d.botones, sin_confirmar: d.sin_confirmar || [] });
  if (!(r.ok && r.datos && r.datos.ok)) return false;
  if (ventDatos && JSON.stringify(ventDatos.botones) === JSON.stringify(d.botones)) {
    ventDatos.pc_pendiente = false;
    ventGuardar(ventDatos);
  }
  return true;
}
function ventOrdenBoton(orden) {
  if (vl) { N.vibrarCorto(); vlResponder({ se_movio: 'si', seguir: 'sigue' }[orden] || orden); return; }
  if (orden === 'parar' && ventBusqueda && ventBusqueda.etapa === 'pausa') {   // "Cerrar" la búsqueda en pausa del PC
    ventBusqueda = { activa: false, etapa: '' };
    pintarBusquedaVent();
    return;
  }
  ventOrden(orden);
}
function ventCambiarPaso(ms) {
  if (!VL_PASOS.includes(ms)) return;
  try { localStorage.setItem(VENT_PASO, String(ms)); } catch (e) { /* sin almacenamiento */ }
  N.vibrarCorto();
  if (vl && vl.etapa === 'buscando') {
    const ult = vl.enviados[vl.enviados.length - 1];          // la próxima señal ya con la pausa nueva
    if (ult) vlProgramar(vlTick, Math.max(0, ms - (vlReloj.ahora() - ult.t)));
    vlPintar(vlTextoBusqueda());
  } else pintarBusquedaVent();
}
async function ventBuscar() {
  const cs = await ventCargarCands();
  const n = cs.length, seg = ventPasoMs() / 1000, min = Math.max(1, Math.round(n * seg / 60));
  const quePc = ventBusqueda && ventBusqueda.activa && !ventBusqueda.local;
  const op = await dialogo('Buscar la señal del ventilador',
    'Deja el ventilador enchufado y apagado, y párate cerca apuntándolo con el celular. La app va a probar ' + n +
    ' señales, una cada ' + seg + ' segundos (unos ' + min + ' minutos), aunque el PC esté apagado. Cuando el ventilador ' +
    'se prenda o haga bip, toca “¡Se movió!”. No cierres la app mientras busca.',
    [{ texto: 'Cancelar', valor: '' }, { texto: 'Con Claudia en el PC', valor: 'pc' }, { texto: 'Empezar', valor: 'local', clase: 'principal' }]);
  if (op === 'pc') { vlCancelar(); ventOrden('buscar'); return; }
  if (op !== 'local') return;
  if (quePc) pedir('POST', '/ventilador/orden', { orden: 'parar' });   // que no busquen los dos a la vez
  vlEmpezar(0);
}
$$('[data-vent]').forEach(b => { b.onclick = () => ventBoton(b); });
$$('[data-vorden]').forEach(b => { b.onclick = () => ventOrdenBoton(b.dataset.vorden); });
$$('[data-vpaso]').forEach(b => { b.onclick = () => ventCambiarPaso(Number(b.dataset.vpaso)); });
$('#vent-buscar').onclick = () => ventBuscar();
function ventEvento(e) {
  if (vl && e.busqueda && typeof e.busqueda === 'object') {
    // 1.13: si Claudia empieza a buscar desde el PC (por voz), la del celular se para; lo demás del PC no la pisa
    if (!e.busqueda.activa) return;
    vlCancelar();
    toast('Claudia empezó a buscar desde el PC: paré la búsqueda del celular.', 3500);
  }
  if (e.busqueda && typeof e.busqueda === 'object') {
    if (e.busqueda.etapa === 'buscando' && (e.busqueda.i || 0) <= 1 && pantallaActual !== 'vent')
      toast('🌀 Claudia está buscando la señal del ventilador: míralo en Más › Ventilador', 4000);
    ventBusqueda = e.busqueda; pintarBusquedaVent();
  }
  if (e.tipo === 'ventilador_estado' && e.busqueda && !e.busqueda.activa) cargarVentilador(true);
  if (e.tipo === 'ventilador_estado' && e.busqueda && e.busqueda.etapa === 'prendido') cargarVentilador(true);
}

// ---------------------------------------------------------------- trabajo (1.4, 05-11)
// GET /trabajo: entregas, horas y Slack leídos en el PC SIN gastar tokens. Los botones de "Pedirle a Claudia" mandan la
// frase como si la escribieras (los ✦ usan a Claude con Haiku; lo muy delicado igual lo frena el guardia del PC).
const FRASES_TRABAJO = [
  { ico: '📅', titulo: '¿Qué vence esta semana?', frase: '¿qué vence esta semana?' },
  { ico: '⏱️', titulo: 'Horas de hoy', frase: '¿cuántas horas llevo hoy?' },
  { ico: '🌙', titulo: 'Horas extra', frase: '¿cuántas horas extra llevo?' },
  { ico: '📊', titulo: 'Exportar horas (queda en el PC)', frase: 'exporta mis horas de la semana' },
  { ico: '💬', titulo: 'Revisar Slack ahora ✦', frase: '¿qué tengo pendiente en Slack?' },
  { ico: '🤝', titulo: 'Preparar la próxima reunión ✦', frase: 'prepárame la próxima reunión' },
];
let trabajoDatos = null, horasVer = 'hoy', trabajoT = 0;
function nuevo(tag, cls, txt) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (txt !== undefined) e.textContent = txt;
  return e;
}
function duracion(s) {
  s = Math.round((s || 0) / 60);
  const h = Math.floor(s / 60), m = s % 60;
  return h ? h + ' h' + (m ? ' ' + m + ' min' : '') : m + ' min';
}
function pintarFrasesTrabajo() {
  const cont = $('#t-frases');
  if (cont.children.length) return;
  FRASES_TRABAJO.forEach(f => {
    const b = nuevo('button', 'accion');
    b.appendChild(nuevo('span', 'ico', f.ico));
    b.appendChild(nuevo('span', 'nom', f.titulo));
    b.onclick = () => { N.vibrarCorto(); mostrar('claudia'); enviarTexto(f.frase); };
    cont.appendChild(b);
  });
}
function itemEntrega(e) {
  const d = nuevo('div', 'ent');
  const cab = nuevo('div', 'cab');
  cab.appendChild(nuevo('span', '', e.proyecto || 'Sin proyecto'));
  cab.appendChild(nuevo('b', e.cuando === 'hoy' ? 'hoy' : '', (e.cuando || e.fecha) + (e.hora ? ' ' + e.hora : '')));
  d.appendChild(cab);
  d.appendChild(nuevo('div', 'que', e.entregable || ''));
  if (e.faltan && e.faltan.length) d.appendChild(nuevo('div', 'falta', 'Falta subir a Drive: ' + e.faltan.join(', ')));
  if (e.de_donde) {
    d.appendChild(nuevo('div', 'origen', 'De dónde sale: ' + e.de_donde + '.'));
    d.onclick = () => d.classList.toggle('abierta');
  }
  return d;
}
function pintarEntregas(en) {
  const c = $('#t-entregas');
  c.innerHTML = '';
  if (!en) { c.appendChild(nuevo('p', 'nota', 'Todavía no hay entregas guardadas en el PC.')); return; }
  const bloque = (titulo, lista, vacio) => {
    c.appendChild(nuevo('div', 'subt', titulo));
    if (!lista || !lista.length) { if (vacio) c.appendChild(nuevo('p', 'nota', vacio)); return; }
    lista.forEach(e => c.appendChild(itemEntrega(e)));
  };
  bloque('Hoy', en.hoy, 'Nada vence hoy.');
  bloque('Resto de esta semana', en.semana, 'Nada más esta semana.');
  bloque('Próximas', en.proximas, 'No hay más entregas anotadas.');
  const extra = [];
  if (en.atrasadas) extra.push(en.atrasadas + ' atrasada' + (en.atrasadas === 1 ? '' : 's'));
  if (en.por_confirmar) extra.push(en.por_confirmar + ' por confirmar');
  c.appendChild(nuevo('p', 'nota', (extra.length ? extra.join(' · ') + '. ' : '') + 'Toca una entrega para ver de dónde sale.'));
}
function pintarHoras(h) {
  const c = $('#t-horas');
  c.innerHTML = '';
  if (!h) { c.appendChild(nuevo('p', 'nota', 'El registro de horas no está disponible.')); return; }
  const tabs = nuevo('div', 'tabs-h');
  [['hoy', 'Hoy'], ['semana', 'Esta semana']].forEach(([k, t]) => {
    const b = nuevo('button', k === horasVer ? 'activo' : '', t);
    b.onclick = () => { horasVer = k; pintarHoras(h); };
    tabs.appendChild(b);
  });
  c.appendChild(tabs);
  const r = h[horasVer];
  if (!r) { c.appendChild(nuevo('p', 'nota', 'Sin datos.')); return; }
  const tot = nuevo('div', 'horas-tot');
  [[r.trabajo, 'Trabajo'], [r.extra, 'Extra'], [r.personal, 'Personal']].forEach(([s, t]) => {
    const d = nuevo('div');
    d.appendChild(nuevo('b', '', duracion(s)));
    d.appendChild(nuevo('span', '', t));
    tot.appendChild(d);
  });
  c.appendChild(tot);
  const max = Math.max(1, ...r.proyectos.map(p => p.segundos));
  r.proyectos.forEach(p => {
    const fila = nuevo('div');
    const t = nuevo('div', 'barra-p');
    t.appendChild(nuevo('span', '', p.proyecto));
    t.appendChild(nuevo('b', '', duracion(p.segundos) + (p.extra ? ' (' + duracion(p.extra) + ' extra)' : '')));
    fila.appendChild(t);
    const i = nuevo('i');
    i.style.width = Math.max(4, Math.round(100 * p.segundos / max)) + '%';
    fila.appendChild(i);
    c.appendChild(fila);
  });
  if (!r.proyectos.length) c.appendChild(nuevo('p', 'nota', 'Todavía no hay horas de trabajo anotadas.'));
}
function pintarSlack(s) {
  const c = $('#t-slack');
  c.innerHTML = '';
  if (!s || !s.revisado) {
    c.appendChild(nuevo('p', 'nota', 'Claudia todavía no ha revisado Slack. Toca “Revisar Slack ahora ✦” abajo.'));
    return;
  }
  if (!s.items.length) c.appendChild(nuevo('p', 'nota', 'Nada pendiente para ti en Slack. 🎉'));
  s.items.forEach(p => {
    const d = nuevo('div', 'slk', p.pide);
    d.appendChild(nuevo('small', '', p.autor + (p.canal ? ' en #' + p.canal : ' por mensaje directo') + (p.cuando ? ' · ' + p.cuando : '')));
    c.appendChild(d);
  });
  if (s.total > s.items.length) c.appendChild(nuevo('p', 'nota', 'Y ' + (s.total - s.items.length) + ' más.'));
  if (s.hace_min !== null && s.hace_min !== undefined)
    c.appendChild(nuevo('p', 'nota', 'Revisado hace ' + (s.hace_min < 60 ? s.hace_min + ' min' : Math.round(s.hace_min / 60) + ' h') + '.'));
}
// 06-11: semáforo de proyectos (campo `semaforo` de GET /trabajo, semaforo.py del PC). Si no viene, la tarjeta se esconde.
const SEM_ORDEN = { rojo: 0, amarillo: 1, verde: 2 };
function semRango(p) { return SEM_ORDEN[p && p.color] !== undefined ? SEM_ORDEN[p.color] : 2; }
function horasSemTxt(h) {
  h = Number(h) || 0;
  if (h <= 0) return '0 h en 7 días';
  if (h < 1) return Math.round(h * 60) + ' min en 7 días';
  return (Math.round(h * 10) / 10).toString().replace('.', ',') + ' h en 7 días';
}
function textoSemCorto(p) {
  // El PC manda "Proyecto en rojo: motivo"; el nombre y el color ya se ven, así que se deja solo el motivo.
  const t = String(p.texto || '');
  const i = t.indexOf(': ');
  return i > 0 && /\ben (rojo|amarillo|verde)$/.test(t.slice(0, i)) ? t.slice(i + 2) : t;
}
function itemSemaforo(p) {
  const d = nuevo('div', 'sem');
  d.appendChild(nuevo('span', 'punto ' + ['rojo', 'amarillo', 'verde'][semRango(p)]));
  const cu = nuevo('div', 'cuerpo');
  const cab = nuevo('div', 'cab');
  cab.appendChild(nuevo('span', '', p.proyecto || p.proyecto_largo || 'Sin nombre'));
  cab.appendChild(nuevo('b', '', horasSemTxt(p.horas_semana)));
  cu.appendChild(cab);
  const txt = textoSemCorto(p);
  if (txt) cu.appendChild(nuevo('div', 'txt', txt));
  d.appendChild(cu);
  return d;
}
function pintarSemaforo(s) {
  const tarjeta = $('#t-semaforo-tarjeta'), c = $('#t-semaforo');
  if (!tarjeta || !c) return;
  c.innerHTML = '';
  const lista = (s && Array.isArray(s.proyectos)) ? s.proyectos.filter(p => p && typeof p === 'object') : null;
  if (!lista) { tarjeta.classList.add('oculto'); return; }
  tarjeta.classList.remove('oculto');
  if (!lista.length) { c.appendChild(nuevo('p', 'nota', 'No hay proyectos con entregas anotadas.')); return; }
  const orden = lista.map((p, i) => [p, i]).sort((a, b) => (semRango(a[0]) - semRango(b[0])) || (a[1] - b[1])).map(x => x[0]);
  orden.filter(p => semRango(p) < 2).forEach(p => c.appendChild(itemSemaforo(p)));
  const verdes = orden.filter(p => semRango(p) === 2);
  if (verdes.length) {
    const b = nuevo('button', 'sem-verdes', '🟢 ' + verdes.length + ' en verde ▾');
    const cont = nuevo('div', 'sem-lista-verdes');
    verdes.forEach(p => cont.appendChild(itemSemaforo(p)));
    b.onclick = () => {
      const ab = cont.classList.toggle('abierta');
      b.textContent = '🟢 ' + verdes.length + ' en verde ' + (ab ? '▴' : '▾');
    };
    c.appendChild(b);
    c.appendChild(cont);
  }
}
async function cargarTrabajo(forzar) {
  pintarFrasesTrabajo();
  if (!forzar && trabajoDatos && Date.now() - trabajoT < 30000) return;
  const r = await pedir('GET', '/trabajo');
  if (!r.ok || !r.datos) {
    const msg = r.codigo === 404 ? 'El PC tiene una versión antigua de Claudia: reinícialo para ver esto.'
      : r.codigo === -1 ? 'Conéctate al PC para ver tu trabajo.' : errorDe(r);
    ['#t-entregas', '#t-horas', '#t-slack'].forEach(s => { $(s).innerHTML = ''; $(s).appendChild(nuevo('p', 'nota', msg)); });
    return;
  }
  trabajoDatos = r.datos;
  trabajoT = Date.now();
  try { pintarSemaforo(r.datos.semaforo); } catch (e) { const t = $('#t-semaforo-tarjeta'); if (t) t.classList.add('oculto'); }
  pintarEntregas(r.datos.entregas);
  pintarHoras(r.datos.horas);
  pintarSlack(r.datos.slack);
  try { pintarEsperas(r.datos.pendientes_info); } catch (e) { $('#t-esperas-tarjeta').classList.add('oculto'); }   // 1.14
  $('#t-hora').textContent = 'Actualizado a las ' + (r.datos.hora || '');
}
$('#t-recargar').onclick = () => { N.vibrarCorto(); cargarTrabajo(true); };
// 1.14 (19-11): "Esperando de otros" (GET /trabajo -> pendientes_info: {items: [{que, de, proyecto, para, necesito,
// cuando, estado, vencido}], total, vencidos, por_pedir}) agrupado por persona, y "Resúmenes sin subir al Drive"
// (resumenes_sin_subir: [{resumen, archivo, proyecto}]). Sin el campo (Claudia viejo) la tarjeta no se ve.
function urgenciaEspera(x) {
  if (x.vencido) return 'vencida';
  const f = calDe(x.necesito), d = Math.round((f - calHoy()) / 864e5);
  return isNaN(d) || !x.necesito ? '' : d <= 1 ? 'alta' : d <= 6 ? 'media' : '';
}
function pintarEsperas(p) {
  const t = $('#t-esperas-tarjeta'), c = $('#t-esperas');
  const items = p && Array.isArray(p.items) ? p.items.filter(x => x && x.que) : null;
  if (!items) { t.classList.add('oculto'); return; }
  t.classList.remove('oculto');
  c.innerHTML = '';
  if (!items.length) { c.appendChild(nuevo('p', 'nota', 'No esperas nada de nadie. 🎉')); return; }
  const grupos = {};
  items.forEach(x => { const k = x.de || 'Sin persona'; (grupos[k] = grupos[k] || []).push(x); });
  Object.keys(grupos).forEach(k => {
    c.appendChild(nuevo('div', 'subt', k + ' (' + grupos[k].length + ')'));
    grupos[k].forEach(x => {
      const u = urgenciaEspera(x);
      const d = nuevo('div', 'esp' + (u ? ' u-' + u : ''));
      const cab = nuevo('div', 'cab');
      cab.appendChild(nuevo('span', '', x.proyecto || ''));
      cab.appendChild(nuevo('b', u === 'vencida' || u === 'alta' ? 'hoy' : '', x.vencido ? 'Vencido' : (x.cuando || x.necesito || '')));
      d.appendChild(cab);
      d.appendChild(nuevo('div', 'que', x.que));
      const est = x.estado === 'por pedir' ? 'Todavía no se lo pides' : x.estado === 'pedido' ? 'Ya se lo pediste' : (x.estado || '');
      d.appendChild(nuevo('div', 'origen', [est, x.para ? 'Para: ' + x.para : ''].filter(Boolean).join(' · ')));
      c.appendChild(d);
    });
  });
  const extra = [];
  if (p.por_pedir) extra.push(p.por_pedir + ' por pedir');
  if (p.vencidos) extra.push(p.vencidos + ' vencido' + (p.vencidos === 1 ? '' : 's'));
  if (p.total > items.length) extra.push('y ' + (p.total - items.length) + ' más en el PC');
  if (extra.length) c.appendChild(nuevo('p', 'nota', extra.join(' · ') + '.'));
}

// ---------------------------------------------------------------- ofertas (1.6, 11-11)
// GET /ofertas: aires, componentes y Steam guardados en el PC (0 tokens). POST /ofertas/actualizar manda a Claudia a
// revisar de nuevo (los aires usan Haiku: el PC deja máximo una vez cada 10 min). Mientras revisa, la página
// pregunta cada 5 s y se refresca sola al terminar (también con el evento "ofertas").
let ofertasDatos = null, ofertasT = 0, ofertasPoll = 0;
const NOMBRE_CAT = { aires: 'aires', pc: 'componentes', steam: 'Steam' };
function enlaceOk(u) { return typeof u === 'string' && /^https?:\/\/[^\s"'<>\\]+$/i.test(u); }
function abrirOferta(u) {
  if (!enlaceOk(u)) { toast('Ese artículo no tiene un enlace válido.'); return; }
  N.vibrarCorto();
  if (!N.abrirEnlace || !N.abrirEnlace(u)) toast('No pude abrir el enlace.');
}
function itemOferta(x) {
  const d = nuevo('div', 'oft' + (x.oferta ? ' si' : '') + (enlaceOk(x.url) ? ' toca' : ''));
  const f = nuevo('div', 'fila');
  const nom = nuevo('div', 'nom');
  if (x.oferta) nom.appendChild(nuevo('span', 'chip-of', 'OFERTA'));
  nom.appendChild(document.createTextNode(x.nombre || 'Sin nombre'));
  f.appendChild(nom);
  f.appendChild(nuevo('div', 'pre' + (x.precio ? '' : ' sin'), x.precio_txt || 'sin precio'));
  d.appendChild(f);
  const partes = [];
  if (x.tienda) partes.push(x.tienda);
  if (x.normal_txt) partes.push('normal ' + x.normal_txt);
  if (x.objetivo_txt) partes.push(x.objetivo_txt);
  if (x.detalle) partes.push(x.detalle);
  if (x.actualizado) partes.push('visto ' + x.actualizado);
  const det = nuevo('div', 'det', partes.join(' · '));
  if (enlaceOk(x.url)) det.appendChild(nuevo('span', 'ir', '  · abrir ↗'));
  d.appendChild(det);
  if (enlaceOk(x.url)) d.onclick = () => abrirOferta(x.url);
  return d;
}
function pintarOfertas(r) {
  const c = $('#o-cats');
  c.innerHTML = '';
  const corriendo = new Set(r.actualizando_cats || []);
  (r.categorias || []).forEach(cat => {
    const t = nuevo('div', 'tarjeta');
    const cab = nuevo('div', 'o-cab');
    cab.appendChild(nuevo('h2', '', cat.titulo + (cat.n_ofertas ? ' · ' + cat.n_ofertas + ' en oferta' : '')));
    if (cat.estado !== 'apagado') {
      const b = nuevo('button', '', corriendo.has(cat.id) ? 'Actualizando…' : 'Actualizar');
      b.disabled = !!r.actualizando;
      b.onclick = () => actualizarOfertas(cat.id);
      cab.appendChild(b);
    }
    t.appendChild(cab);
    t.appendChild(nuevo('div', 'o-cuando', corriendo.has(cat.id) ? 'Revisando ahora…'
      : cat.actualizado ? 'Última actualización: ' + cat.actualizado : 'Sin actualizar todavía'));
    if (cat.nota) t.appendChild(nuevo('div', 'o-aviso' + (cat.estado === 'error' ? ' error' : ''), cat.nota));
    (cat.items || []).forEach(x => t.appendChild(itemOferta(x)));
    if (!(cat.items || []).length && !cat.nota) t.appendChild(nuevo('p', 'nota', 'Nada que mostrar.'));
    c.appendChild(t);
  });
  const est = $('#o-estado');
  est.className = 'o-estado' + (r.actualizando ? '' : ' oculto');
  est.textContent = r.actualizando ? '⏳ Actualizando ' + Array.from(corriendo).map(k => NOMBRE_CAT[k] || k).join(', ')
    + '… (los aires pueden tardar 1 o 2 minutos)' : '';
  $('#o-actualizar').disabled = !!r.actualizando;
  $('#o-actualizar').textContent = r.actualizando ? 'Actualizando…' : 'Actualizar todo';
  $('#o-hora').textContent = 'Datos del PC a las ' + (r.generado || '').slice(-5);
  if (typeof pintarProductos === 'function') pintarProductos(r);   // 1.13: Mis productos
}
async function cargarOfertas(forzar) {
  if (!forzar && ofertasDatos && Date.now() - ofertasT < 30000) { pintarOfertas(ofertasDatos); return; }
  const r = await pedir('GET', '/ofertas');
  if (!r.ok || !r.datos) {
    const msg = r.codigo === 404 ? 'El PC tiene una versión antigua de Claudia: reinícialo para ver esto.'
      : r.codigo === -1 ? 'Conéctate al PC para ver las ofertas.' : errorDe(r);
    $('#o-cats').innerHTML = '';
    $('#o-cats').appendChild(nuevo('p', 'nota', msg));
    return;
  }
  const antes = ofertasDatos && ofertasDatos.actualizando;
  ofertasDatos = r.datos;
  ofertasT = Date.now();
  if (pantallaActual === 'ofertas') pintarOfertas(r.datos);
  clearTimeout(ofertasPoll);
  if (r.datos.actualizando) ofertasPoll = setTimeout(() => cargarOfertas(true), 5000);
  else if (antes) {
    const res = (r.datos.ultima_actualizacion || {}).resultado || {};
    const malas = Object.keys(res).filter(k => res[k] !== 'ok');
    toast(malas.length ? 'Listo, pero no pude revisar: ' + malas.map(k => NOMBRE_CAT[k] || k).join(', ') : 'Ofertas actualizadas');
  }
}
async function actualizarOfertas(cat) {
  N.vibrarCorto();
  const r = await pedir('POST', '/ofertas/actualizar', { categoria: cat || 'todo' });
  if (r.ok) {
    const om = (r.datos && r.datos.omitidas) || {};
    const ks = Object.keys(om);
    toast(ks.length ? 'Actualizando. ' + ks.map(k => (NOMBRE_CAT[k] || k) + ': ' + om[k]).join(' ') : 'Actualizando…', 4000);
  } else if (r.codigo === 404) toast('El PC tiene una versión antigua de Claudia: reinícialo.');
  else toast(errorDe(r), 4500);
  if (ofertasDatos) ofertasDatos.actualizando = ofertasDatos.actualizando || r.ok;
  cargarOfertas(true);
}
$('#o-actualizar').onclick = () => actualizarOfertas('todo');

// ---------------------------------------------------------------- mis productos (1.13, 16-11)
// GET /ofertas trae "productos" (lista unificada: tuyos + aires + componentes + Steam). POST /ofertas/productos
// {accion: agregar|modificar|eliminar|buscar, id, nombre, precio_max, categoria, pausado}. El PC valida todo, busca
// solo cada producto nuevo o renombrado (Haiku, máx. 1 cada 10 min) y avisa con el evento "ofertas".
let prodEditando = null, prodPoll = 0, prodGuardando = false;
const prodAbiertos = new Set();
function prodNombreOk(t) {
  t = String(t || '').replace(/\s+/g, ' ').trim();
  if (t.length < 2) return 'Escribe el nombre del producto.';
  if (t.length > 80) return 'El nombre es muy largo (máximo 80 letras).';
  if (!/^[\p{L}\p{N} .,\-+/()'&#:"°]+$/u.test(t)) return 'Usa solo letras, números y . , - + / ( ) en el nombre.';
  return '';
}
function prodPrecio(t) {
  t = String(t || '').trim();
  if (!t) return { ok: true, v: null };
  if (!/^\$?\s*[\d.\s]{1,14}$/.test(t)) return { ok: false };
  const v = parseInt(t.replace(/[^\d]/g, ''), 10);
  return (v >= 1000 && v <= 30000000) ? { ok: true, v } : { ok: false };
}
function filaResultado(o) {
  const x = { nombre: o.producto, tienda: o.tienda, precio: o.precio, precio_txt: o.precio_txt, normal_txt: o.normal_txt,
    objetivo_txt: o.kit || '', oferta: o.oferta, detalle: o.nota, url: o.url, actualizado: '' };
  return itemOferta(x);
}
function tarjetaProducto(p, info) {
  const t = nuevo('div', 'tarjeta pr' + (p.oferta ? ' si' : '') + (p.pausado ? ' pausa' : ''));
  const cab = nuevo('div', 'pr-cab');
  const nom = nuevo('div', 'pr-nom');
  if (p.oferta) nom.appendChild(nuevo('span', 'pr-chip', 'OFERTA'));
  if (p.pausado) nom.appendChild(nuevo('span', 'pr-chip gris', 'PAUSADO'));
  nom.appendChild(document.createTextNode(p.nombre || 'Sin nombre'));
  cab.appendChild(nom);
  const m = p.mejor;
  cab.appendChild(nuevo('div', 'pr-pre' + (m && m.precio ? '' : ' sin'), m && m.precio ? m.precio_txt : 'sin precio'));
  t.appendChild(cab);
  const l1 = [];
  if (m && m.tienda) l1.push('mejor en ' + m.tienda);
  if (p.precio_max_txt) l1.push(p.precio_max_txt);
  l1.push(p.origen_txt || '');
  t.appendChild(nuevo('div', 'pr-lin', l1.filter(Boolean).join(' · ')));
  if (p.tendencia_txt) t.appendChild(nuevo('div', 'pr-lin ' + (p.tendencia || ''), p.tendencia_txt));
  t.appendChild(nuevo('div', 'pr-lin' + (p.estado === 'error' ? ' err' : ''), p.estado_txt || ''));
  const abierto = prodAbiertos.has(p.id);
  if (abierto) {
    const det = nuevo('div', 'pr-det');
    const res = Array.isArray(p.resultados) ? p.resultados : [];
    res.forEach(o => det.appendChild(filaResultado(o)));
    if (!res.length) det.appendChild(nuevo('p', 'nota', 'Sin precios guardados todavía.'));
    if (p.descartados) det.appendChild(nuevo('div', 'pr-lin', p.descartados + ' resultado(s) descartados por no ser este producto o por precio raro.'));
    const bots = nuevo('div', 'pr-bots');
    const bB = nuevo('button', '', p.estado === 'buscando' ? 'Buscando…' : 'Buscar ahora');
    bB.disabled = p.pausado || p.estado === 'buscando' || !!(info && info.buscando);
    bB.onclick = ev => { ev.stopPropagation(); buscarProducto(p); };
    const bE = nuevo('button', '', 'Editar');
    bE.onclick = ev => { ev.stopPropagation(); abrirFormProducto(p); };
    const bP = nuevo('button', '', p.pausado ? 'Reanudar' : 'Pausar');
    bP.onclick = ev => { ev.stopPropagation(); cambiarProducto({ accion: 'modificar', id: p.id, pausado: !p.pausado }, p.pausado ? 'Reanudado' : 'Pausado'); };
    const bX = nuevo('button', 'rojo', 'Eliminar');
    bX.onclick = ev => { ev.stopPropagation(); eliminarProducto(p); };
    [bB, bE, bP, bX].forEach(b => bots.appendChild(b));
    det.appendChild(bots);
    t.appendChild(det);
  }
  cab.onclick = () => { if (prodAbiertos.has(p.id)) prodAbiertos.delete(p.id); else prodAbiertos.add(p.id); pintarProductos(ofertasDatos || {}); };
  return t;
}
function pintarProductos(r) {
  const c = $('#o-prods');
  if (!c) return;
  c.innerHTML = '';
  const info = r && r.productos;
  if (!info || info.apagado) {
    $('#o-mis-info').textContent = info && info.apagado ? 'Mis productos está apagado en la configuración de Claudia.'
      : 'Reinicia Claudia en el PC para poder agregar tus productos.';
    $('#o-agregar-abrir').disabled = true;
    return;
  }
  $('#o-agregar-abrir').disabled = false;
  const lista = Array.isArray(info.productos) ? info.productos : [];
  $('#o-mis-titulo').textContent = 'Mis productos' + (info.n_ofertas ? ' · ' + info.n_ofertas + ' en oferta' : '');
  $('#o-mis-info').textContent = (info.n_propios || 0) + ' de ' + (info.max || 40) + ' productos. Toca uno para ver sus precios, buscarlo, editarlo o eliminarlo.'
    + (info.buscando ? ' ⏳ Buscando uno ahora…' : '');
  const cats = Array.isArray(info.categorias) && info.categorias.length ? info.categorias : ['Hogar', 'PC', 'Juegos', 'Otro'];
  cats.concat(['?']).forEach(cat => {
    const del = lista.filter(p => cat === '?' ? !cats.includes(p.categoria) : p.categoria === cat);
    if (!del.length) return;
    c.appendChild(nuevo('div', 'o-grupo', cat === '?' ? 'Otros' : cat));
    del.forEach(p => c.appendChild(tarjetaProducto(p, info)));
  });
  if (!lista.length) c.appendChild(nuevo('p', 'nota', 'No tienes productos todavía. Toca "＋ Agregar".'));
  clearTimeout(prodPoll);
  if (info.buscando && pantallaActual === 'ofertas') prodPoll = setTimeout(() => cargarOfertas(true), 5000);
}
function abrirFormProducto(p) {
  prodEditando = p || null;
  $('#o-form').classList.remove('oculto');
  $('#o-f-nombre').value = p ? (p.nombre || '') : '';
  $('#o-f-precio').value = p && p.precio_max ? String(p.precio_max) : '';
  $('#o-f-cat').value = p ? (p.categoria || '') : '';
  $('#o-f-guardar').textContent = p ? 'Guardar cambios' : 'Agregar';
  $('#o-f-nota').textContent = p ? (p.origen === 'steam' ? 'Juego de tu lista de deseos: el nombre y el precio máximo solo cambian lo que ves y cuándo te aviso.'
    : 'Si cambias el nombre, Claudia lo vuelve a buscar sola. Cambiar el precio máximo no gasta nada.')
    : 'Basta con el nombre. Claudia arma sola qué resultados sirven (para no mezclar accesorios ni otros modelos) y lo revisa cada 2 días.';
  try { $('#o-f-nombre').focus(); } catch (e) { /* sin foco */ }
}
function cerrarFormProducto() { prodEditando = null; $('#o-form').classList.add('oculto'); }
async function guardarProducto() {
  if (prodGuardando) return;
  const nombre = String($('#o-f-nombre').value || '').replace(/\s+/g, ' ').trim();
  const err = prodNombreOk(nombre);
  if (err) { toast(err, 3500); return; }
  const pr = prodPrecio($('#o-f-precio').value);
  if (!pr.ok) { toast('El precio máximo debe ser un número entre 1.000 y 30.000.000 (o vacío).', 4000); return; }
  const cuerpo = prodEditando ? { accion: 'modificar', id: prodEditando.id } : { accion: 'agregar' };
  if (!prodEditando || nombre !== prodEditando.nombre) cuerpo.nombre = nombre;
  if (!prodEditando || pr.v !== (prodEditando.precio_max || null)) cuerpo.precio_max = pr.v;
  const cat = $('#o-f-cat').value;
  if (cat && (!prodEditando || cat !== prodEditando.categoria)) cuerpo.categoria = cat;
  if (prodEditando && Object.keys(cuerpo).length <= 2) { cerrarFormProducto(); return; }
  prodGuardando = true;
  const ok = await cambiarProducto(cuerpo, prodEditando ? 'Cambios guardados' : 'Agregado');
  prodGuardando = false;
  if (ok) cerrarFormProducto();
}
async function cambiarProducto(cuerpo, listo) {
  N.vibrarCorto();
  const r = await pedir('POST', '/ofertas/productos', cuerpo);
  if (!r.ok) {
    toast(r.codigo === 404 ? 'El PC tiene una versión antigua de Claudia: reinícialo.' : errorDe(r), 4500);
    return false;
  }
  const d = r.datos || {};
  let msg = listo || 'Listo';
  if (d.restaurado) msg = 'Volvió a tu lista, con su historial';
  else if (d.buscando) msg += '. Buscándolo ahora…';
  else if (d.busca_en_s) msg += '. Lo busco en ' + Math.max(1, Math.ceil(d.busca_en_s / 60)) + ' min';
  toast(msg, 3500);
  cargarOfertas(true);
  return true;
}
async function eliminarProducto(p) {
  const steam = p.origen === 'steam';
  const v = await dialogo('Eliminar', steam ? '¿Ocultar "' + p.nombre + '"? Sigue en tu lista de deseos de Steam, pero Claudia no lo mostrará ni avisará.'
    : '¿Quitar "' + p.nombre + '" de tus ofertas? Si lo vuelves a agregar con el mismo nombre, vuelve con su historial.',
  [{ texto: 'Cancelar', valor: 0 }, { texto: steam ? 'Ocultar' : 'Eliminar', valor: 1, clase: 'rojo' }]);
  if (!v) return;
  prodAbiertos.delete(p.id);
  cambiarProducto({ accion: 'eliminar', id: p.id }, steam ? 'Ocultado' : 'Eliminado');
}
async function buscarProducto(p) {
  N.vibrarCorto();
  const r = await pedir('POST', '/ofertas/productos', { accion: 'buscar', id: p.id });
  if (r.ok) toast(p.origen === 'propio' ? 'Buscando ' + p.nombre + '… (1 o 2 minutos)' : 'Actualizando…', 3500);
  else if (r.codigo === 429 && r.datos && r.datos.espera_s) toast('Puedo buscar de nuevo en ' + Math.max(1, Math.ceil(r.datos.espera_s / 60)) + ' min (máximo una búsqueda cada 10 min).', 4500);
  else toast(r.codigo === 404 ? 'El PC tiene una versión antigua de Claudia: reinícialo.' : errorDe(r), 4500);
  cargarOfertas(true);
}
$('#o-agregar-abrir').onclick = () => { if ($('#o-form').classList.contains('oculto') || prodEditando) abrirFormProducto(null); else cerrarFormProducto(); };
$('#o-f-cancelar').onclick = cerrarFormProducto;
$('#o-f-guardar').onclick = guardarProducto;

// ---------------------------------------------------------------- buzón (1.11, 15-11 tarde)
// GET /buzon: lo que Claude Code (u otro programa del PC) dejó en el buzón (memoria\buzon_celular\historial.json del
// PC: los últimos 50, el más nuevo primero, sin gastar tokens). NO va a la charla. El evento "buzon" {id, titulo}
// solo avisa que llegó algo (marca en el botón). "Visto" y "borrado" se guardan SOLO en este celular (localStorage):
// borrar aquí no toca el PC. La última lista bajada queda guardada para verla sin conexión.
let buzonDatos = null, buzonT = 0, buzonNuevosAlAbrir = new Set();
const buzonEventos = new Set();      // ids avisados por evento que todavía no vienen en la lista bajada
const BZ_VISTOS = 'buzon_vistos', BZ_BORRADOS = 'buzon_borrados', BZ_CACHE = 'buzon_cache';
// 1.13 (16-11): casillas. Las líneas que empiezan con número ("1. ", "2) ") o con "- " se marcan al ir cumpliendo.
// Lo marcado se guarda SOLO en este celular (localStorage "buzon_hechos" = {id: [n.º de línea, ...]}).
const BZ_HECHOS = 'buzon_hechos';
const BZ_CASILLA = /^\s*(?:\d{1,3}[.)]|-)\s+\S/;
function bzLeer(k, def) {
  try { const v = JSON.parse(localStorage.getItem(k) || 'null'); return v === null ? def : v; } catch (e) { return def; }
}
function bzGuardar(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* sin almacenamiento: no pasa nada */ } }
function bzLista(k) { const v = bzLeer(k, []); return new Set(Array.isArray(v) ? v.filter(x => typeof x === 'string') : []); }
function bzGuardarLista(k, s) { bzGuardar(k, Array.from(s).slice(-300)); }
function bzItems(d) {
  const lista = d && Array.isArray(d.items) ? d.items : [];
  return lista.filter(x => x && typeof x === 'object' && typeof x.id === 'string' && x.id);
}
function bzSinVer() {
  const vistos = bzLista(BZ_VISTOS), borrados = bzLista(BZ_BORRADOS);
  const ids = new Set(bzItems(buzonDatos).map(x => x.id));
  buzonEventos.forEach(i => ids.add(i));
  return Array.from(ids).filter(i => !vistos.has(i) && !borrados.has(i)).length;
}
function pintarMarcaBuzon() {
  const m = $('#marca-buzon');
  if (!m) return;
  const n = pantallaActual === 'buzon' ? 0 : bzSinVer();
  m.textContent = n > 9 ? '9+' : String(n);
  m.classList.toggle('oculto', !n);
}
function fechaBuzon(t) {
  if (!t) return '';
  const d = new Date(t * 1000);
  const k = d.toDateString(), hoy = new Date().toDateString(), ayer = new Date(Date.now() - 864e5).toDateString();
  const h = d.toLocaleTimeString('es-CL', { hour: '2-digit', minute: '2-digit' });
  return (k === hoy ? 'Hoy' : k === ayer ? 'Ayer' : d.toLocaleDateString('es-CL', { weekday: 'short', day: 'numeric', month: 'short' })) + ', ' + h;
}
function bzHechos() { const v = bzLeer(BZ_HECHOS, {}); return v && typeof v === 'object' && !Array.isArray(v) ? v : {}; }
function bzHechosDe(id) {
  const l = bzHechos()[id];
  return new Set(Array.isArray(l) ? l.filter(n => Number.isInteger(n) && n >= 0) : []);
}
function bzGuardarHechos(id, hechos) {
  const todo = bzHechos();
  if (hechos.size) { delete todo[id]; todo[id] = Array.from(hechos).sort((a, b) => a - b); } else delete todo[id];
  const ids = Object.keys(todo);
  if (ids.length > 200) ids.slice(0, ids.length - 200).forEach(k => delete todo[k]);   // los más viejos primero
  bzGuardar(BZ_HECHOS, todo);
}
function bzConCasillas(x, texto) {
  // -> [elementos] (progreso + líneas) o null si el texto no trae líneas de pasos
  const lineas = texto.split('\n');
  const pasos = lineas.map((l, i) => BZ_CASILLA.test(l) ? i : -1).filter(i => i >= 0);
  if (!pasos.length) return null;
  const esPaso = new Set(pasos);
  const prog = nuevo('div', 'bz-prog');
  const ptxt = nuevo('span', 'bz-prog-txt');
  const pbar = nuevo('div', 'pc-barra');
  const pi = nuevo('i');
  pbar.appendChild(pi);
  const desm = nuevo('button', 'bz-desmarcar', 'Desmarcar todo');
  desm.type = 'button';
  prog.appendChild(ptxt);
  prog.appendChild(desm);
  prog.appendChild(pbar);
  const cont = nuevo('div', 'bz-texto bz-lista');
  const cajas = [];
  const contar = () => {
    const h = bzHechosDe(x.id);
    const n = pasos.filter(i => h.has(i)).length;
    ptxt.textContent = n + ' de ' + pasos.length + ' hecho' + (pasos.length === 1 ? '' : 's') + (n === pasos.length ? ' ✓' : '');
    pi.style.width = Math.round(100 * n / pasos.length) + '%';
    desm.disabled = !n;
    prog.classList.toggle('listo', n === pasos.length);
  };
  const hechos = bzHechosDe(x.id);
  lineas.forEach((l, i) => {
    if (!esPaso.has(i)) { cont.appendChild(nuevo('div', 'bz-linea', l || ' ')); return; }
    const lab = nuevo('label', 'bz-cas' + (hechos.has(i) ? ' hecho' : ''));
    const cb = document.createElement('input');
    cb.type = 'checkbox';
    cb.checked = hechos.has(i);
    cb.onchange = () => {
      const h = bzHechosDe(x.id);
      if (cb.checked) h.add(i); else h.delete(i);
      bzGuardarHechos(x.id, h);
      lab.classList.toggle('hecho', cb.checked);
      N.vibrarCorto();
      contar();
    };
    cajas.push([cb, lab]);
    lab.appendChild(cb);
    lab.appendChild(nuevo('span', '', l.trim().replace(/^-\s+/, '')));
    cont.appendChild(lab);
  });
  desm.onclick = async () => {
    const r = await dialogo('¿Desmarcar todo?', 'Se quitan las marcas de “' + String(x.titulo || 'este mensaje') + '” (solo en este celular).',
      [{ texto: 'Cancelar', valor: 0 }, { texto: 'Desmarcar', valor: 1, clase: 'principal' }]);
    if (!r) return;
    bzGuardarHechos(x.id, new Set());
    cajas.forEach(([cb, lab]) => { cb.checked = false; lab.classList.remove('hecho'); });
    contar();
    toast('Listo, todo desmarcado');
  };
  contar();
  return [prog, cont];
}
function itemBuzon(x) {
  const t = nuevo('div', 'tarjeta bz' + (buzonNuevosAlAbrir.has(x.id) ? ' nuevo' : ''));
  const cab = nuevo('div', 'bz-cab');
  const h = nuevo('h2');
  if (buzonNuevosAlAbrir.has(x.id)) h.appendChild(nuevo('span', 'bz-chip', 'NUEVO'));
  h.appendChild(document.createTextNode(String(x.titulo || 'Mensaje')));
  cab.appendChild(h);
  const borrar = nuevo('button', 'bz-borrar', 'Borrar');
  borrar.type = 'button';
  borrar.onclick = () => borrarBuzon(x);
  cab.appendChild(borrar);
  t.appendChild(cab);
  t.appendChild(nuevo('div', 'bz-fecha', fechaBuzon(Number(x.t) || 0)));
  if (/^Plan de la semana/.test(String(x.titulo || ''))) {         // 1.14: el plan también está en Calendario
    const ir = nuevo('button', 'btn principal ancho bz-cal', '📅 Ver en el Calendario');
    ir.type = 'button';
    ir.onclick = () => {
      N.vibrarCorto();
      const m = String(x.titulo).match(/(\d{1,2})-(\d{1,2})/), hoy = calHoy();
      calRef = null;
      if (m) {
        let f = new Date(hoy.getFullYear(), Number(m[2]) - 1, Number(m[1]));
        if (f - hoy > 180 * 864e5) f = new Date(hoy.getFullYear() - 1, f.getMonth(), f.getDate());
        if (hoy - f > 180 * 864e5) f = new Date(hoy.getFullYear() + 1, f.getMonth(), f.getDate());
        calRef = f;
      }
      calVista = 'semana';
      mostrar('calendario');
    };
    t.appendChild(ir);
  }
  const texto = String(x.texto || '');
  const lista = texto ? bzConCasillas(x, texto) : null;     // 1.13: pasos con casillas (no se recortan)
  if (lista) lista.forEach(e => t.appendChild(e));
  else if (texto) {
    const tx = nuevo('div', 'bz-texto', texto);
    t.appendChild(tx);
    if (texto.length > 3000 || texto.split("\n").length > 45) {
      tx.classList.add('corto');
      const ver = nuevo('button', 'bz-ver', 'Ver todo ▾');
      ver.type = 'button';
      ver.onclick = () => { const c = tx.classList.toggle('corto'); ver.textContent = c ? 'Ver todo ▾' : 'Ver menos ▴'; };
      t.appendChild(ver);
    }
  }
  const enl = Array.isArray(x.enlaces) ? x.enlaces.filter(e => e && enlaceOk(e.url)) : [];
  if (enl.length) {
    const caja = nuevo('div', 'lnks');
    enl.slice(0, 50).forEach(e => {
      const b = nuevo('button', 'lnk');
      b.type = 'button';
      b.appendChild(nuevo('span', 'lt', String(e.texto || e.url)));
      b.appendChild(nuevo('span', 'lu', e.url.replace(/^https?:\/\/(www\.)?/i, '').slice(0, 60) + '  ↗'));
      b.onclick = () => abrirOferta(e.url);
      caja.appendChild(b);
    });
    t.appendChild(caja);
  }
  return t;
}
function pintarBuzon(aviso) {
  const c = $('#b-lista');
  c.innerHTML = '';
  if (aviso) c.appendChild(nuevo('p', 'bz-aviso', aviso));
  const borrados = bzLista(BZ_BORRADOS);
  const items = bzItems(buzonDatos).filter(x => !borrados.has(x.id));
  if (!items.length) {
    c.appendChild(nuevo('p', 'nota', buzonDatos ? 'Tu buzón está vacío. Aquí llegan las listas y enlaces que te mandan desde el PC.'
      : 'Todavía no he podido traer tu buzón del PC.'));
    return;
  }
  // 1.29 (01-12): agrupado por categoría (la manda el PC; "Otros" si no trae). Cada grupo se abre/cierra con un
  // toque y se recuerda en este celular; un grupo con algo NUEVO se abre solo.
  const orden = (buzonDatos && Array.isArray(buzonDatos.categorias) ? buzonDatos.categorias : []).map(String);
  const grupos = new Map();
  items.forEach(x => {
    const k = String(x.categoria || 'Otros');
    if (!grupos.has(k)) grupos.set(k, []);
    grupos.get(k).push(x);
  });
  const claves = Array.from(grupos.keys()).sort((a, b) => {
    const ia = orden.indexOf(a), ib = orden.indexOf(b);
    return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib) || a.localeCompare(b);
  });
  const abiertas = bzLeer(BZ_ABIERTAS, {});
  claves.forEach(k => {
    const lista = grupos.get(k);
    const nuevos = lista.filter(x => buzonNuevosAlAbrir.has(x.id)).length;
    const g = nuevo('div', 'bz-grupo');
    const cab = nuevo('button', 'bz-gcab');
    cab.type = 'button';
    cab.appendChild(nuevo('span', 'bz-gnom', (BZ_ICONOS[k] || '📁') + ' ' + k));
    cab.appendChild(nuevo('span', 'bz-gnum', String(lista.length) + (nuevos ? ' · ' + nuevos + ' nuevo' + (nuevos === 1 ? '' : 's') : '')));
    const flecha = nuevo('span', 'bz-gfl', '▸');
    cab.appendChild(flecha);
    const cuerpo = nuevo('div', 'bz-gcuerpo');
    lista.forEach(x => cuerpo.appendChild(itemBuzon(x)));
    const abrir = si => { g.classList.toggle('abierto', si); flecha.textContent = si ? '▾' : '▸'; };
    abrir(nuevos > 0 || abiertas[k] === true);
    cab.onclick = () => {
      N.vibrarCorto();
      const si = !g.classList.contains('abierto');
      abrir(si);
      const a = bzLeer(BZ_ABIERTAS, {});
      a[k] = si;
      bzGuardar(BZ_ABIERTAS, a);
    };
    g.appendChild(cab);
    g.appendChild(cuerpo);
    c.appendChild(g);
  });
}
const BZ_ABIERTAS = 'buzon_grupos_abiertos';
const BZ_ICONOS = { Resúmenes: '📝', Semana: '📅', Proyectos: '📂', Seguridad: '🛡️', PC: '🖥️', Otros: '📁' };
function marcarBuzonVisto() {
  const vistos = bzLista(BZ_VISTOS);
  bzItems(buzonDatos).forEach(x => vistos.add(x.id));
  buzonEventos.forEach(i => vistos.add(i));
  buzonEventos.clear();
  bzGuardarLista(BZ_VISTOS, vistos);
  pintarMarcaBuzon();
}
async function borrarBuzon(x) {
  const r = await dialogo('¿Borrar del buzón?', '“' + String(x.titulo || 'Mensaje') + '” se borra solo en este celular. En el PC queda guardado.',
    [{ texto: 'Cancelar', valor: 0 }, { texto: 'Borrar', valor: 1, clase: 'rojo' }]);
  if (!r) return;
  const b = bzLista(BZ_BORRADOS);
  b.add(x.id);
  bzGuardarLista(BZ_BORRADOS, b);
  pintarBuzon();
  toast('Borrado del buzón');
}
async function cargarBuzon(forzar) {
  const visible = pantallaActual === 'buzon';
  if (!buzonDatos) buzonDatos = bzLeer(BZ_CACHE, null);
  if (visible && !forzar && buzonDatos && Date.now() - buzonT < 15000) { pintarBuzon(); return true; }
  const r = await pedir('GET', '/buzon');
  if (!r.ok || !r.datos || !Array.isArray(r.datos.items)) {
    if (pantallaActual === 'buzon') {
      const msg = r.codigo === 404 ? 'El PC tiene una versión antigua de Claudia: reinícialo para ver el buzón.'
        : r.codigo === -1 ? 'Sin conexión con el PC.' : errorDe(r);
      pintarBuzon(buzonDatos ? msg + ' Te muestro lo último que bajé.' : msg);
    }
    pintarMarcaBuzon();
    return false;
  }
  buzonDatos = { items: bzItems(r.datos), hora: r.datos.hora || '' };
  buzonT = Date.now();
  bzGuardar(BZ_CACHE, buzonDatos);
  if (pantallaActual === 'buzon') {
    pintarBuzon();
    $('#b-hora').textContent = 'Actualizado a las ' + (buzonDatos.hora || hora());
    marcarBuzonVisto();
  } else pintarMarcaBuzon();
  return true;
}
function abrirBuzon() {
  // lo "sin ver" al entrar se marca NUEVO en la lista (y la marca del botón se apaga)
  if (!buzonDatos) buzonDatos = bzLeer(BZ_CACHE, null);
  const vistos = bzLista(BZ_VISTOS);
  buzonNuevosAlAbrir = new Set(bzItems(buzonDatos).map(x => x.id).concat(Array.from(buzonEventos)).filter(i => !vistos.has(i)));
  if (buzonDatos) pintarBuzon();
  marcarBuzonVisto();
  cargarBuzon(true).then(ok => {
    if (!ok) return;
    // lo que llegó recién con la descarga (y no estaba visto antes de entrar) también sale NUEVO
    bzItems(buzonDatos).forEach(x => { if (!vistos.has(x.id)) buzonNuevosAlAbrir.add(x.id); });
    if (pantallaActual === 'buzon') pintarBuzon();
  });
}
$('#b-recargar').onclick = () => { N.vibrarCorto(); cargarBuzon(true); };

// ---------------------------------------------------------------- consolas de Claude Code (1.24, 29-11)
// Pantalla "Consolas" (en Más): lista de las consolas de Claude Code abiertas en el PC (GET /consolas cada 5 s a la
// vista) -> tocar una = su charla limpia (GET /consolas/ver cada 2 s, solo lo nuevo con "desde"), su pantalla en texto
// (GET /consolas/pantalla) o una foto solo de su ventana (GET /consolas/foto) y una caja para escribirle
// (POST /consolas/escribir: ⌨️ teclado = escribe en esa consola + Enter; 📨 mensaje = mensaje entre sesiones).
// Si la consola espera una respuesta (pregunta de permiso), aviso "⏳ Esperando tu respuesta" con 1/2/3/Esc/Enter
// (POST /consolas/tecla). Huella o PIN del celular para cada envío o tecla (Puente.huella).
// 1.25 (30-11): pestaña "📋 Estado" (GET /consolas/estado cada 2,5 s a la vista): trabajando o esperándote, pregunta
// pendiente, lo que hace ahora, sus ayudantes, la lista de avance, el modelo y el uso del plan.
const CS_LISTA_MS = 5000, CS_VER_MS = 2000, CS_PANTALLA_MS = 2000, CS_FOTO_MS = 2500, CS_ESTADO_MS = 2500;
let csDesbloqueado = false, csLista = [], csListaT = 0, csInfo = {}, csEstT = 0;
// 1.25 (30-11, pedido del usuario): para ENTRAR ya no se pide huella, salvo que el PC lo pida (consolas_huella_entrar,
// llega como huella_entrar en GET /consolas). Para escribir o mandar teclas se sigue pidiendo siempre.
let csHuellaEntrar = false;
try { csHuellaEntrar = localStorage.getItem('cs_huella_entrar') === '1'; } catch (e) { /* sin almacenamiento */ }
function csLibre() { return !csHuellaEntrar || csDesbloqueado; }
let csActual = null, csUltimo = '', csVerT = 0, csPestana = 'charla', csPantT = 0, csFotoT = 0, csPidiendo = false;
let csPregunta = false, csModo = 'teclado', csEnviando = false;
let csPreguntaAsk = false;                      // 1.30: la pregunta abierta es una AskUserQuestion
const csHuellas = {};
let csHuellaSeq = 0;
function pedirHuella(titulo, detalle) {
  return new Promise(res => {
    if (!N.huella) { res({ ok: false, error: 'Actualiza la app para usar la huella.' }); return; }
    const id = 'h' + (++csHuellaSeq);
    csHuellas[id] = res;
    N.huella(id, titulo, detalle || '');
  });
}
function huellaPendiente() { return Object.keys(csHuellas).length > 0; }
function huellaLista(d) {
  const f = csHuellas[d.id];
  delete csHuellas[d.id];
  if (f) f(d);
  // el diálogo de huella/PIN pausa la app: al volver se retoma lo que se estaba mirando
  setTimeout(() => {
    if (pantallaActual !== 'consolas' || !csLibre() || document.hidden || huellaPendiente()) return;
    if (csActual) csSeguirViendo(); else cargarConsolas();
  }, 400);
}
function csVisible() { return pantallaActual === 'consolas' && !document.hidden; }
function csLetra(delta) {
  let n = 13.5;
  try { n = parseFloat(localStorage.getItem('cs_letra')) || 13.5; } catch (e) { /* sin almacenamiento */ }
  if (delta) n = Math.max(10, Math.min(22, n + delta));
  try { localStorage.setItem('cs_letra', String(n)); } catch (e) { /* sin almacenamiento */ }
  $('#p-consolas').style.setProperty('--cs-letra', n + 'px');
}
function csHace(seg) {
  const s = Math.max(0, Math.round(Date.now() / 1000 - (Number(seg) || 0)));
  if (s < 60) return 'recién';
  if (s < 3600) return 'hace ' + Math.round(s / 60) + ' min';
  if (s < 86400) return 'hace ' + Math.round(s / 3600) + ' h';
  return 'hace ' + Math.round(s / 86400) + ' días';
}
function csEstadoTxt(e) { return e === 'busy' ? 'trabajando' : e === 'idle' ? 'esperándote' : (e || ''); }
function csAviso(t) { const a = $('#cs-aviso'); a.textContent = t || ''; a.classList.toggle('oculto', !t); }

// ---- 1.39 (15-12): "🔑 Pase libre": la clave del celular levanta por 10 minutos los límites de las consolas
// (escribir, teclas y abrir) cuando hay un juego abierto; la transmisión NUNCA se levanta. La clave no se guarda en
// ninguna parte: ni localStorage, ni avisos, ni notificaciones, ni Intent; se borra del campo al enviarla y solo viaja
// UNA vez al PC por POST /consolas/clave (firmado en Java con HMAC, igual que /consolas/abrir). El servidor contesta
// {ok, vence} y GET /consolas/clave dice {pase_activo, vence, bloqueado, bloqueado_hasta, hay_clave} (5 malas = 15
// min de bloqueo). La app consulta el pase al abrir la pantalla y después de cada acción.
let csPase = { activo: false, vence: 0, bloqueado: false, bloqueadoHasta: 0, hayClave: true };
let csPaseTick = 0, csPasePidiendo = false;
function csPaseActivo() { return csPase.activo && csPase.vence * 1000 > Date.now(); }
function csPaseFaltaMin() { return Math.max(1, Math.ceil((csPase.bloqueadoHasta - Date.now() / 1000) / 60)); }
function csPaseMMSS(seg) {
  const s = Math.max(0, Math.round(seg));
  return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0');
}
function csEsJuego(t) { return /juego/i.test(String(t || '')); }
function csPaseAviso(t) {
  const a = $('#cs-pase-aviso');
  a.textContent = t || '';
  a.classList.toggle('oculto', !t);
}
function pararPaseCs() { clearTimeout(csPaseTick); csPaseTick = 0; }
// pinta el estado y la cuenta atrás con `vence` del PC; al vencer vuelve el aviso del juego
function pintarPaseCs(alVencio) {
  clearTimeout(csPaseTick);
  csPaseTick = 0;
  const el = $('#cs-pase-estado');
  const falta = csPase.vence - Date.now() / 1000;
  if (csPase.activo && falta > 0) {
    el.textContent = '🔑 Pase libre activo, vence en ' + csPaseMMSS(falta) + '.';
    el.classList.add('puesto');
    csPaseTick = setTimeout(() => {
      if (csPaseActivo()) pintarPaseCs();
      else { csPase.activo = false; pintarPaseCs(true); }
    }, 1000);
    return;
  }
  if (csPase.activo) { csPase.activo = false; alVencio = true; }
  el.classList.remove('puesto');
  if (csPase.bloqueado && csPaseFaltaMin() > 0) {
    el.textContent = '🔒 Clave bloqueada: espera ' + csPaseFaltaMin() + ' min (5 claves malas seguidas).';
    return;
  }
  csPase.bloqueado = false;
  el.textContent = csPase.hayClave ? '' : 'El PC no tiene una clave de pase libre configurada.';
  if (alVencio && csVisible() && !csActual) { cargarConsolas(); if (csAbrirVisible) cargarAbrirCs(); }
}
function aplicarPaseCs(d) {
  if (!d) return;
  csPase = { activo: d.pase_activo === true, vence: Number(d.vence) || 0, bloqueado: d.bloqueado === true,
    bloqueadoHasta: Number(d.bloqueado_hasta) || 0, hayClave: d.hay_clave !== false };
  pintarPaseCs();
}
async function cargarPaseCs() {
  const r = await pedir('GET', '/consolas/clave');
  if (r.ok && r.datos) { aplicarPaseCs(r.datos); return; }
  if (r.codigo === 404) csPaseAviso('Reinicia Claudia para usar el pase libre (tu PC todavía no lo tiene).');
  else if (r.codigo === 409) { csPase.hayClave = false; csPaseAviso((r.datos && r.datos.error) || 'El PC no tiene una clave de pase libre configurada.'); pintarPaseCs(); }
  else csPaseAviso(r.codigo === -1 ? 'Conéctate al PC para usar el pase libre.' : errorDe(r));
}
async function pedirPaseCs() {
  if (csPasePidiendo) return;
  const campo = $('#cs-pase-clave');
  const clave = campo.value;
  campo.value = '';                                  // se borra del campo al enviarla: no queda en ninguna parte
  if (!clave) { csPaseAviso('Escribe la clave de pase libre.'); return; }
  csPasePidiendo = true;
  try {
    const h = await pedirHuella('Pase libre', 'Confirma que eres tú para levantar 10 min los límites de las consolas');
    if (!h.ok) { csPaseAviso(h.error ? 'No se activó: ' + h.error : 'No se activó el pase libre.'); return; }
    const r = await pedir('POST', '/consolas/clave', { clave });
    if (r.ok && r.datos && r.datos.ok) {
      csPase = { activo: true, vence: Number(r.datos.vence) || 0, bloqueado: false, bloqueadoHasta: 0, hayClave: true };
      csPaseAviso('');
      pintarPaseCs();
      toast('🔑 Pase libre activo.', 3000);
      if (csVisible()) { cargarConsolas(); if (csAbrirVisible) cargarAbrirCs(); }
      return;
    }
    // 404 = Claudia viejo; 409 = sin clave en el PC; 403/429 = clave mala o bloqueo (el texto lo manda el PC)
    if (r.codigo === 404) csPaseAviso('Reinicia Claudia para usar el pase libre (tu PC todavía no lo tiene).');
    else if (r.codigo === 409) { csPase.hayClave = false; csPaseAviso((r.datos && r.datos.error) || 'El PC no tiene una clave de pase libre configurada.'); }
    else csPaseAviso(errorDe(r));
    if (r.codigo === 403 || r.codigo === 429) cargarPaseCs();     // el PC dice si ya está bloqueado y cuánto falta
  } finally {
    csPasePidiendo = false;
  }
}

async function abrirConsolas() {
  csLetra(0);
  csAjustar(false);
  if (huellaPendiente()) return;          // ya hay una huella pedida: al terminar sigue sola
  if (!csActual) { $('#cs-lista-v').classList.remove('oculto'); $('#cs-ver-v').classList.add('oculto'); $('#p-consolas').classList.remove('viendo'); }
  if (!csLibre()) {
    $('#cs-lista').innerHTML = '';
    $('#cs-bloqueo').classList.remove('oculto');
    $('#cs-abrir-btn').classList.add('oculto');            // 1.27: bloqueada = tampoco se abren consolas
    cerrarAbrirCs();
    await desbloquearConsolas();
    return;
  }
  $('#cs-bloqueo').classList.add('oculto');
  $('#cs-abrir-btn').classList.remove('oculto');
  if (csActual) { csSeguirViendo(); return; }
  cargarPaseCs();
  cargarConsolas();
}
async function desbloquearConsolas() {
  const r = await pedirHuella('Consolas del PC', 'Confirma que eres tú para ver las consolas');
  if (pantallaActual !== 'consolas') return;
  if (!r.ok) { csAviso(r.error ? 'No se desbloqueó: ' + r.error : 'No se desbloqueó.'); return; }
  csDesbloqueado = true;
  csAviso('');
  $('#cs-bloqueo').classList.add('oculto');
  $('#cs-abrir-btn').classList.remove('oculto');
  cargarConsolas();
}
function pararConsolas(bloquear) {
  clearTimeout(csListaT); clearTimeout(csVerT); clearTimeout(csPantT); clearTimeout(csFotoT); clearTimeout(csEstT);
  csListaT = csVerT = csPantT = csFotoT = csEstT = 0;
  pararPaseCs();                        // 1.39: la cuenta atrás del pase libre se retoma al volver (GET /consolas/clave)
  if (bloquear) {                       // al salir de la pantalla (o al fondo con huella al entrar): vuelve a la lista
    csDesbloqueado = false;
    csActual = null;
    $('#cs-ver-v').classList.add('oculto');
    $('#cs-lista-v').classList.remove('oculto');
    $('#p-consolas').classList.remove('viendo');
    $('#cs-charla').innerHTML = '';
    $('#cs-pantalla').textContent = '';
    $('#cs-foto').classList.add('oculto');
    $('#cs-foto-auto').checked = false;
    cerrarAbrirCs();
  }
}
async function cargarConsolas() {
  clearTimeout(csListaT);
  if (!csVisible() || !csLibre() || csActual) return;
  const r = await pedir('GET', '/consolas');
  if (pantallaActual !== 'consolas' || csActual) return;
  if (r.ok && r.datos && Array.isArray(r.datos.consolas)) {
    csHuellaEntrar = r.datos.huella_entrar === true;     // 1.25: el PC decide si se pide huella para entrar
    try { localStorage.setItem('cs_huella_entrar', csHuellaEntrar ? '1' : '0'); } catch (e) { /* sin almacenamiento */ }
    if (!csLibre()) { abrirConsolas(); return; }
    csInfo = r.datos;
    csLista = r.datos.consolas;
    pintarListaConsolas();
    const motivo = r.datos.teclado ? '' : (r.datos.teclado_motivo || '');
    csAviso(csPaseActivo() && csEsJuego(motivo) ? '' : motivo);   // 1.39: con pase activo no se avisa del juego
  } else csAviso(r.codigo === 404 ? 'Reinicia Claudia para ver las consolas aquí.' : r.codigo === -1 ? 'Conéctate al PC para ver las consolas.' : errorDe(r));
  if (csVisible()) csListaT = setTimeout(cargarConsolas, CS_LISTA_MS);
}
function pintarListaConsolas() {
  const cont = $('#cs-lista');
  cont.innerHTML = '';
  csLista.forEach(c => {
    const b = document.createElement('button');
    b.className = 'cs-item';
    const p = document.createElement('span');
    p.className = 'cs-punto ' + (c.estado || '');
    const tx = document.createElement('span');
    const t = document.createElement('b');
    t.textContent = c.proyecto || c.nombre || 'Consola';
    const s = document.createElement('small');
    s.textContent = (c.nombre ? c.nombre + ' · ' : '') + csEstadoTxt(c.estado) + ' · ' + csHace(c.actualizado);
    tx.append(t, s);
    b.append(p, tx);
    b.onclick = () => { N.vibrarCorto(); abrirConsola(c); };
    cont.appendChild(b);
  });
  $('#cs-nota').textContent = csLista.length ? 'Actualizado a las ' + (csInfo.hora || '') + '.' : 'No hay consolas de Claude Code abiertas en el PC.';
}
// ---- 1.27 (30-11): "➕ Abrir consola": la misma lista de "abre Claude Code del trabajo" + Claudia (Claudia)
// (GET /consolas/proyectos); tocar uno + "¿Abrir Claude Code en X?" = POST /consolas/abrir {proyecto} (solo el nombre de
// la lista; el PC lo abre igual que por voz). Sin huella: abrir no escribe nada en ninguna consola.
let csAbrirVisible = false, csAbriendo = false, csAbrirDatos = null;
function cerrarAbrirCs() {
  csAbrirVisible = false;
  $('#cs-abrir').classList.add('oculto');
  $('#cs-abrir-btn').textContent = '➕ Abrir consola';
}
async function mostrarAbrirCs() {
  if (csAbrirVisible) { cerrarAbrirCs(); return; }
  csAbrirVisible = true;
  $('#cs-abrir').classList.remove('oculto');
  $('#cs-abrir-btn').textContent = '✖ Cerrar la lista de proyectos';
  $('#cs-abrir-lista').innerHTML = '';
  $('#cs-abrir-nota').textContent = 'Cargando…';
  await cargarAbrirCs();
}
async function cargarAbrirCs() {
  const r = await pedir('GET', '/consolas/proyectos');
  if (!csAbrirVisible) return;
  if (r.ok && r.datos && Array.isArray(r.datos.proyectos)) { csAbrirDatos = r.datos; pintarAbrirCs(); return; }
  // 404 sin texto = el PC tiene un Claudia sin esta ruta (servidor antes de la VERSION 16)
  $('#cs-abrir-nota').textContent = r.codigo === 404 && !(r.datos && r.datos.error) ? 'Reinicia Claudia para abrir consolas desde aquí.'
    : r.codigo === -1 ? 'Conéctate al PC para abrir consolas.' : errorDe(r);
}
function csAbrirBloqueado(d) {
  // 1.39: con el pase libre activo la app NO bloquea por su cuenta el aviso del juego; el PC decide igual
  return d.abrir === false && !(csPaseActivo() && csEsJuego(d.motivo));
}
function pintarAbrirCs() {
  const d = csAbrirDatos || { proyectos: [] };
  const cont = $('#cs-abrir-lista');
  cont.innerHTML = '';
  const bloqueada = csAbrirBloqueado(d);
  $('#cs-abrir-nota').textContent = bloqueada ? (d.motivo || 'Ahora no se pueden abrir consolas.') : 'Toca uno y se abre una consola de Claude Code nueva en el PC.';
  d.proyectos.forEach(p => {
    const b = document.createElement('button');
    b.className = 'cs-item' + (bloqueada ? ' apagado' : '');
    const tx = document.createElement('span');
    const t = document.createElement('b');
    t.textContent = (p.clave === 'Claudia' ? '💙 ' : '📁 ') + (p.nombre || p.clave);
    const s = document.createElement('small');
    s.textContent = p.clave === 'Claudia' ? 'La consola de Claudia' : 'Proyecto del trabajo';
    tx.append(t, s);
    b.append(tx);
    b.onclick = () => { N.vibrarCorto(); abrirProyectoCs(p); };
    cont.appendChild(b);
  });
}
async function abrirProyectoCs(p) {
  if (csAbriendo) return;
  const d = csAbrirDatos || {};
  if (csAbrirBloqueado(d)) { toast(d.motivo || 'Ahora no se pueden abrir consolas.', 4500); return; }
  const nombre = p.nombre || p.clave;
  const si = await dialogo('¿Abrir Claude Code en ' + nombre + '?', 'Se abre una consola nueva en el PC, igual que cuando se lo pides a Claudia.',
    [{ texto: 'No', valor: false }, { texto: 'Sí, abrir', valor: true, clase: 'principal' }]);
  if (!si) return;
  csAbriendo = true;
  let r;
  try { r = await pedir('POST', '/consolas/abrir', { proyecto: p.clave }); } finally { csAbriendo = false; }
  if (r.ok) {
    toast((r.datos && r.datos.dijo) || 'Abriendo…', 3500);
    cerrarAbrirCs();
    cargarPaseCs();       // 1.39: el pase pudo gastarse o vencer: se vuelve a preguntar al PC
    // la consola nueva sale en la lista cuando Claude Code crea su sesión (unos segundos)
    [2500, 6000, 12000].forEach(ms => setTimeout(() => { if (pantallaActual === 'consolas' && !csActual) cargarConsolas(); }, ms));
  } else toast(r.codigo === 404 && !(r.datos && r.datos.error) ? 'Reinicia Claudia para abrir consolas desde aquí.' : errorDe(r), 4500);
}

function abrirConsola(c) {
  clearTimeout(csListaT);
  csActual = c;
  csUltimo = '';
  csPregunta = false;
  csPreguntaAsk = false;
  csModo = csInfo.teclado === false && csInfo.mensaje ? 'mensaje' : 'teclado';
  pintarModo();
  $('#cs-titulo').textContent = c.proyecto || c.nombre || 'Consola';
  $('#cs-estado').textContent = (c.nombre ? c.nombre + ' · ' : '') + csEstadoTxt(c.estado);
  $('#cs-charla').innerHTML = '';
  $('#cs-pantalla').textContent = 'Cargando…';
  $('#cs-espera').classList.add('oculto');
  $('#cs-lista-v').classList.add('oculto');
  $('#cs-ver-v').classList.remove('oculto');
  $('#p-consolas').classList.add('viendo');
  csCambiarPestana('charla');
  csSeguirViendo();
}
function cerrarConsola() {
  clearTimeout(csVerT); clearTimeout(csPantT); clearTimeout(csFotoT); clearTimeout(csEstT);
  csActual = null;
  $('#cs-foto-auto').checked = false;
  $('#cs-ver-v').classList.add('oculto');
  $('#cs-lista-v').classList.remove('oculto');
  $('#p-consolas').classList.remove('viendo');
  cargarConsolas();
}
function csSeguirViendo() {
  cargarCharla();
  if (csPestana === 'pantalla') cargarPantallaCs();
  if (csPestana === 'foto' && $('#cs-foto-auto').checked) cargarFotoCs();
  if (csPestana === 'estado') cargarEstadoCs();
}
function csCambiarPestana(p) {
  csPestana = p;
  $$('[data-cs-p]').forEach(b => b.classList.toggle('activo', b.dataset.csP === p));
  $('#cs-charla').classList.toggle('oculto', p !== 'charla');
  $('#cs-pantalla').classList.toggle('oculto', p !== 'pantalla');
  $('#cs-foto-v').classList.toggle('oculto', p !== 'foto');
  $('#cs-estado-v').classList.toggle('oculto', p !== 'estado');
  clearTimeout(csPantT); clearTimeout(csFotoT); clearTimeout(csEstT);
  if (p === 'pantalla') cargarPantallaCs();
  if (p === 'estado') cargarEstadoCs();
  if (p === 'charla') setTimeout(() => { const c = $('#cs-charla'); c.scrollTop = c.scrollHeight; }, 30);
  if (p === 'foto' && $('#cs-foto-auto').checked) cargarFotoCs();
}
function csAbajo(el) { return el.scrollHeight - el.scrollTop - el.clientHeight < 60; }
// 1.28 (30-11): la charla con el estilo de Claude Code en la terminal: "❯" + fondo gris para lo tuyo, "●" para Claude
// (markdown simple: títulos y **negrita** en negrita, `código` y bloques ``` en color), "● Herramienta" verde si
// salió bien / rojo si falló / gris si sigue corriendo y debajo "⎿ detalle" atenuado. Todo con textContent.
function csSpan(clase, texto) {
  const s = document.createElement('span');
  if (clase) s.className = clase;
  s.textContent = String(texto);
  return s;
}
function csEnLinea(padre, txt) {
  // 1.40: **negrita**, __negrita__ y `código` dentro de una línea; todo queda como texto (nunca HTML)
  const re = /(`[^`\n]+`|\*\*[^*\n]+\*\*|__[^_\n]+__)/g;
  let pos = 0, m;
  while ((m = re.exec(txt))) {
    if (m.index > pos) padre.appendChild(csSpan('', txt.slice(pos, m.index)));
    const t = m[0];
    if (t.charAt(0) === '`') padre.appendChild(csSpan('md-cod', t.slice(1, -1)));
    else padre.appendChild(csSpan('md-neg', t.slice(2, -2)));
    pos = m.index + t.length;
  }
  if (pos < txt.length) padre.appendChild(csSpan('', txt.slice(pos)));
}
function csTablaSep(l) {
  const s = String(l || '').trim();
  if (!s || s.indexOf('-') < 0 || s.indexOf('|') < 0) return false;
  const partes = s.replace(/^\|/, '').replace(/\|$/, '').split('|');
  return partes.length > 0 && partes.every(p => /^:?-{2,}:?$/.test(p.trim()));
}
function csTablaCeldas(l) {
  let s = String(l || '').trim();
  if (s.charAt(0) === '|') s = s.slice(1);
  if (s.length && s.charAt(s.length - 1) === '|') s = s.slice(0, -1);
  return s.split('|').map(x => x.trim());
}
function csMarkdown(padre, texto) {
  // 1.40: markdown de verdad para los mensajes de Claude Code: títulos, listas, negrita, `código`, bloques ```,
  // tablas con deslizamiento horizontal, líneas separadoras, citas y saltos; todo con textContent (el HTML se ve tal cual).
  const lineas = String(texto || '').replace(/\r\n?/g, '\n').split('\n');
  let i = 0;
  while (i < lineas.length) {
    const l = lineas[i];
    const fin = i < lineas.length - 1 ? '\n' : '';
    if (/^\s*```/.test(l)) {
      const cod = [];
      i++;
      while (i < lineas.length && !/^\s*```/.test(lineas[i])) { cod.push(lineas[i]); i++; }
      if (i < lineas.length) i++;
      padre.appendChild(csSpan('md-bloque', cod.join('\n') + (i < lineas.length ? '\n' : '')));
      continue;
    }
    if (l.indexOf('|') >= 0 && i + 1 < lineas.length && csTablaSep(lineas[i + 1])) {
      const filas = csTablaCeldas(l);
      i += 2;
      let tbody = null;
      const caja = document.createElement('div');
      caja.className = 'md-tabla-caja';
      const tabla = document.createElement('table');
      tabla.className = 'md-tabla';
      const thead = document.createElement('thead');
      const trh = document.createElement('tr');
      filas.forEach(txt => {
        const th = document.createElement('th');
        csEnLinea(th, txt);
        trh.appendChild(th);
      });
      thead.appendChild(trh);
      tabla.appendChild(thead);
      while (i < lineas.length && lineas[i].indexOf('|') >= 0 && !csTablaSep(lineas[i])) {
        if (!tbody) { tbody = document.createElement('tbody'); tabla.appendChild(tbody); }
        const tr = document.createElement('tr');
        csTablaCeldas(lineas[i]).forEach(txt => {
          const td = document.createElement('td');
          csEnLinea(td, txt);
          tr.appendChild(td);
        });
        tbody.appendChild(tr);
        i++;
      }
      caja.appendChild(tabla);
      padre.appendChild(caja);
      if (i < lineas.length) padre.appendChild(csSpan('', '\n'));
      continue;
    }
    let m = l.match(/^\s{0,3}#{1,6}\s+(.*)$/);
    if (m) {
      padre.appendChild(csSpan('md-titulo', m[1].replace(/\*\*/g, '').replace(/`/g, '') + fin));
      i++; continue;
    }
    m = l.match(/^(\s*)[-*+]\s+(.*)$/);
    if (m) {
      padre.appendChild(csSpan('md-punto', m[1] + '• '));
      csEnLinea(padre, m[2] + fin);
      i++; continue;
    }
    m = l.match(/^(\s*)(\d+)[.)]\s+(.*)$/);
    if (m) {
      padre.appendChild(csSpan('md-punto', m[1] + m[2] + '. '));
      csEnLinea(padre, m[3] + fin);
      i++; continue;
    }
    if (/^\s*(-{3,}|\*{3,}|_{3,})\s*$/.test(l)) {
      padre.appendChild(csSpan('md-tabla', '────────' + fin));
      i++; continue;
    }
    m = l.match(/^\s{0,3}>\s?(.*)$/);
    if (m) {
      padre.appendChild(csSpan('md-cita', '│ '));
      csEnLinea(padre, m[1] + fin);
      i++; continue;
    }
    csEnLinea(padre, l + fin);
    i++;
  }
}
function csEstadoHerr(d, estado) {
  ['ok', 'error', 'pend'].forEach(c => d.classList.remove(c));
  d.classList.add(estado === 'ok' ? 'ok' : estado === 'error' ? 'error' : 'pend');
}
// 1.30 (02-12): pregunta con opciones de Claude (AskUserQuestion): encabezado, pregunta, "elige varias", opciones
// numeradas con su descripción y la fila "Otra respuesta" que Claude Code agrega sola. 1.40 (25-12): se muestran
// TODAS las preguntas y opciones (en una caja con desplazamiento) y se puede marcar localmente cuáles elegir; para
// contestar de verdad se usan las teclas del aviso "⏳ Esperando tu respuesta" (mismo canal de siempre, con huella).
const csPregSel = {};
function csPregClave(u, qi, oi) { return String(u || '') + '|' + qi + '|' + oi; }
function csPregFirma(preguntas) {
  try { return JSON.stringify(preguntas || []); } catch (e) { return String((preguntas && preguntas.length) || 0); }
}
function csPreguntaEl(d, preguntas) {
  const u = String(d.dataset.u || '');
  d._pregFirma = csPregFirma(preguntas);
  d.appendChild(csSpan('cs-bola', '● '));
  d.appendChild(csSpan('cs-herr', preguntas.length > 1 ? 'Claude te pregunta (' + preguntas.length + ' preguntas)' : 'Claude te pregunta'));
  const caja = document.createElement('div');
  caja.className = 'cs-preg-caja';
  preguntas.forEach((q, k) => {
    const b = document.createElement('div');
    b.className = 'cs-preg';
    if (k) b.appendChild(csSpan('', '\n'));
    b.appendChild(csSpan('', '\n'));
    if (q.encabezado) b.appendChild(csSpan('cs-preg-cab', String(q.encabezado)));
    b.appendChild(csSpan('cs-preg-txt', String(q.pregunta || '')));
    if (q.multi) b.appendChild(csSpan('cs-preg-multi', '  (puedes elegir varias)'));
    const ops = Array.isArray(q.opciones) ? q.opciones : [];
    const els = [];
    const pintarSel = () => els.forEach((el, oi) => el.classList.toggle('marcada', !!csPregSel[csPregClave(u, k, oi)]));
    ops.forEach((o, i) => {
      const f = document.createElement('span');
      f.className = 'cs-preg-op';
      f.appendChild(csSpan('cs-preg-num', (i + 1) + '. '));
      f.appendChild(csSpan('cs-preg-label', String((o && o.label) || '')));
      if (o && o.desc) f.appendChild(csSpan('cs-preg-desc', String(o.desc)));
      f.onclick = () => {
        const cl = csPregClave(u, k, i);
        if (q.multi) {
          if (csPregSel[cl]) delete csPregSel[cl]; else csPregSel[cl] = true;
        } else {
          ops.forEach((_, j) => { delete csPregSel[csPregClave(u, k, j)]; });
          csPregSel[cl] = true;
        }
        pintarSel();
        if (N && N.vibrarCorto) N.vibrarCorto();
      };
      els.push(f);
      b.appendChild(f);
    });
    pintarSel();
    const otra = document.createElement('span');
    otra.className = 'cs-preg-op';
    otra.appendChild(csSpan('cs-preg-num', (ops.length + 1) + '. '));
    otra.appendChild(csSpan('cs-preg-otra', 'Otra respuesta (escribirla)'));
    b.appendChild(otra);
    caja.appendChild(b);
  });
  d.appendChild(caja);
  const btn = document.createElement('button');
  btn.className = 'cs-preg-btn';
  btn.textContent = '🖥️ Contestar (ver el cuadro)';
  btn.onclick = () => { N.vibrarCorto(); csCambiarPestana('pantalla'); };
  d.appendChild(btn);
}
function csEsLargo(texto) {
  const t = String(texto || '');
  return t.length > 8000 || (t.match(/\n/g) || []).length > 120;
}
function csPlegarSiLargo(d, cuerpo, texto) {
  if (!csEsLargo(texto)) return;
  cuerpo.classList.add('cs-colapsado');
  const b = document.createElement('button');
  b.type = 'button';
  b.className = 'cs-vermas';
  b.textContent = 'Ver más';
  b.onclick = () => {
    const col = cuerpo.classList.toggle('cs-colapsado');
    b.textContent = col ? 'Ver más' : 'Ver menos';
    if (N && N.vibrarCorto) N.vibrarCorto();
  };
  d.appendChild(b);
}
function csItemEl(it) {
  const d = document.createElement('div');
  const tipo = ['usuario', 'claude', 'herramienta', 'aviso', 'mensaje', 'pregunta', 'respuesta'].includes(it.tipo) ? it.tipo : 'aviso';
  d.className = 'cs-it ' + tipo;
  d.dataset.u = String(it.u || '');
  d.dataset.tipo = tipo;
  const texto = String(it.texto || '');
  if (tipo === 'pregunta' && Array.isArray(it.preguntas) && it.preguntas.length) {
    csPreguntaEl(d, it.preguntas);
    csEstadoHerr(d, it.estado);
  } else if (tipo === 'respuesta') {
    d.textContent = '  ⎿  ' + texto;
    if (/^✖/.test(texto)) d.classList.add('cancelada');
  } else if (tipo === 'claude') {
    d.appendChild(csSpan('cs-bola', '● '));
    const cuerpo = document.createElement('span');
    cuerpo.className = 'cs-md';
    csMarkdown(cuerpo, texto);
    d.appendChild(cuerpo);
    csPlegarSiLargo(d, cuerpo, texto);
  } else if (tipo === 'herramienta' && it.nombre) {
    const nombre = String(it.nombre);
    let det = texto.replace(/^🔧\s*/, '');
    if (det.startsWith(nombre)) det = det.slice(nombre.length).replace(/^:\s*/, '');
    d.appendChild(csSpan('cs-bola', '● '));
    d.appendChild(csSpan('cs-herr', nombre));
    const clave = nombre.toLowerCase().replace(/[^a-z0-9]/g, '').slice(0, 24);   // 1.31: h-bash = comando en ámbar
    if (clave) d.classList.add('h-' + clave);
    if (det.trim()) { d.appendChild(csSpan('cs-sub', '\n  ⎿  ')); d.appendChild(csSpan('cs-det', det)); }
    csEstadoHerr(d, it.estado);
  } else if (csEsLargo(texto)) {
    const cuerpo = document.createElement('span');
    cuerpo.className = 'cs-md';
    cuerpo.textContent = texto;
    d.appendChild(cuerpo);
    csPlegarSiLargo(d, cuerpo, texto);
  } else d.textContent = texto;
  return d;
}
function csRehacerPregunta(d, it) {
  d.textContent = '';
  d.className = 'cs-it pregunta';
  d.dataset.tipo = 'pregunta';
  csPreguntaEl(d, it.preguntas);
  csEstadoHerr(d, it.estado);
}
function csAplicarEstados(estados) {
  // las herramientas que ya estaban en pantalla toman su color cuando llega el resultado
  if (!estados || typeof estados !== 'object') return;
  Array.from($('#cs-charla').children).forEach(d => {
    const e = d.dataset ? estados[d.dataset.u] : null;
    if (e && d.classList.contains('pend')) csEstadoHerr(d, e);
  });
}
function pintarItemsCs(items, completo) {
  // 1.40: se conservan los nodos que ya estaban (por data-u) para que la encuesta/pregunta no parpadee ni se pierda
  // lo marcado, lo abierto con "Ver más" ni el desplazamiento; solo se quitan los que ya no están, se agregan los
  // nuevos y se rehace una pregunta únicamente si sus datos cambiaron. Todo con las funciones básicas del DOM.
  const cont = $('#cs-charla');
  const lista = Array.isArray(items) ? items : [];
  const bajar = cont.children.length === 0 || csAbajo(cont);
  const existentes = {};
  Array.from(cont.children).forEach(n => {
    const u = n.dataset && n.dataset.u ? String(n.dataset.u) : '';
    if (u && !existentes[u]) existentes[u] = n;
  });
  if (completo) {
    const deseados = {};
    lista.forEach(it => { const u = String((it && it.u) || ''); if (u) deseados[u] = true; });
    Array.from(cont.children).forEach(n => {
      const u = n.dataset && n.dataset.u ? String(n.dataset.u) : '';
      if (!u || !deseados[u]) cont.removeChild(n);
    });
  }
  const vistos = {};
  lista.forEach(it => {
    if (!it) return;
    const u = String(it.u || '');
    if (u) {
      if (vistos[u]) return;
      vistos[u] = true;
      const ex = existentes[u];
      if (ex) {
        const tipo = ['usuario', 'claude', 'herramienta', 'aviso', 'mensaje', 'pregunta', 'respuesta'].includes(it.tipo) ? it.tipo : 'aviso';
        if (ex.dataset.tipo !== tipo) {
          cont.removeChild(ex);
          delete existentes[u];
          cont.appendChild(csItemEl(it));
        } else if (tipo === 'pregunta' && Array.isArray(it.preguntas) && it.preguntas.length &&
                   ex._pregFirma !== csPregFirma(it.preguntas)) {
          csRehacerPregunta(ex, it);
        }
        return;
      }
    }
    cont.appendChild(csItemEl(it));
  });
  while (cont.children.length > 400) cont.removeChild(cont.firstChild);
  if (bajar) cont.scrollTop = cont.scrollHeight;
}
async function cargarCharla() {
  clearTimeout(csVerT);
  if (!csVisible() || !csActual || csPidiendo) return;
  const c = csActual;
  csPidiendo = true;
  let r;
  try { r = await pedir('GET', '/consolas/ver?id=' + encodeURIComponent(c.id) + (csUltimo ? '&desde=' + encodeURIComponent(csUltimo) : '')); }
  finally { csPidiendo = false; }
  if (csActual !== c) return;
  if (r.ok && r.datos && Array.isArray(r.datos.items)) {
    if (r.datos.items.length || r.datos.completo) pintarItemsCs(r.datos.items, !!r.datos.completo);
    csAplicarEstados(r.datos.estados);                                       // 1.28: ● verde/rojo al terminar
    if (r.datos.ultimo) csUltimo = r.datos.ultimo;
    if (r.datos.consola) $('#cs-estado').textContent = (r.datos.consola.nombre ? r.datos.consola.nombre + ' · ' : '') + csEstadoTxt(r.datos.consola.estado);
    // una herramienta sin respuesta hace más de 3 s puede ser una pregunta de permiso: se mira la pantalla
    // 1.30 (02-12): pregunta con opciones (AskUserQuestion) esperando: aviso con teclas SIN saltar a Pantalla (la
    // pregunta completa ya está en la charla). Con un PC viejo no viene pregunta_abierta y queda lo de antes.
    if (r.datos.pregunta_abierta) ponerPreguntaCs(true, true);
    else if (csPreguntaAsk && r.datos.pregunta_abierta === '') ponerPreguntaCs(false, false);
    else if (r.datos.pendiente_s != null && r.datos.pendiente_s > 3 && csPestana !== 'pantalla') revisarPreguntaCs();
    else if (r.datos.pendiente_s == null && csPregunta) ponerPreguntaCs(false);
  } else if (r.codigo === 404) {
    csAvisoVer('Esa consola ya no está abierta.');
  } else if (r.codigo !== -1) csAvisoVer(errorDe(r));
  if (csVisible() && csActual === c) csVerT = setTimeout(cargarCharla, CS_VER_MS);
}
function csAvisoVer(t) { $('#cs-estado').textContent = t; }
function ponerPreguntaCs(si, ask) {
  // 1.30: ask = true si es una pregunta con opciones de Claude (la sabe la charla); mientras siga abierta, lo que
  // diga la pantalla no la apaga (solo la charla, con ask = false)
  if (ask !== undefined) csPreguntaAsk = !!ask && !!si;
  else if (!si && csPreguntaAsk) return;
  const antes = csPregunta;
  csPregunta = !!si;
  $('#cs-espera').classList.toggle('oculto', !csPregunta || csModo !== 'teclado' || csInfo.teclado === false);
  $('#cs-espera-ayuda').classList.toggle('oculto', !csPreguntaAsk);
  if (csPregunta && !antes) {
    N.vibrarCorto();
    if (!csPreguntaAsk && csPestana !== 'pantalla') csCambiarPestana('pantalla');   // pantallazo automático (permisos)
  }
}
async function revisarPreguntaCs() {
  if (!csActual) return;
  const r = await pedir('GET', '/consolas/pantalla?id=' + encodeURIComponent(csActual.id));
  if (r.ok && r.datos) ponerPreguntaCs(r.datos.pregunta === true);
}
// 1.28 (30-11): la pantalla con los colores de la consola. El PC (VERSION 17) manda `tramos` = por línea
// [[texto, fg, bg], ...] con índices 0-15 (orden ANSI); se pintan con la paleta Campbell de Windows Terminal (clases
// cs-f0..cs-f15 / cs-b1..cs-b15 en app.css). Con un PC viejo (sin tramos) queda el texto plano de antes.
function pintarPantallaCs(pre, d) {
  const lineas = d.lineas || [];
  const tramos = Array.isArray(d.tramos) && d.tramos.length === lineas.length ? d.tramos : null;
  if (!tramos) { pre.textContent = lineas.join('\n'); return; }
  pre.textContent = '';
  tramos.forEach((lin, i) => {
    const fin = i < tramos.length - 1 ? '\n' : '';
    if (!Array.isArray(lin) || !lin.length) { if (fin) pre.appendChild(csSpan('', fin)); return; }
    lin.forEach((t, k) => {
      const fg = Math.max(0, Math.min(15, Number(t[1]) || 0)), bg = Math.max(0, Math.min(15, Number(t[2]) || 0));
      pre.appendChild(csSpan('cs-f' + fg + (bg ? ' cs-b' + bg : ''), String(t[0] || '') + (k === lin.length - 1 ? fin : '')));
    });
  });
}
function csAjustar(cambiar) {
  // 1.28: "↩" = cortar las líneas largas al ancho del celular (sin tener que deslizar de lado)
  let si = false;
  try { si = localStorage.getItem('cs_ajustar') === '1'; } catch (e) { /* sin almacenamiento */ }
  if (cambiar) { si = !si; try { localStorage.setItem('cs_ajustar', si ? '1' : '0'); } catch (e) { /* sin almacenamiento */ } }
  $('#cs-pantalla').classList.toggle('ajustar', si);
  $('#cs-ajustar').classList.toggle('activo', si);
}
async function cargarPantallaCs() {
  clearTimeout(csPantT);
  if (!csVisible() || !csActual || csPestana !== 'pantalla') return;
  const c = csActual;
  const r = await pedir('GET', '/consolas/pantalla?id=' + encodeURIComponent(c.id));
  if (csActual !== c || csPestana !== 'pantalla') return;
  const pre = $('#cs-pantalla');
  if (r.ok && r.datos && Array.isArray(r.datos.lineas)) {
    // repintar volvia el desplazamiento al principio: solo si cambio, y se conserva donde estaba
    const firma = JSON.stringify([r.datos.lineas, r.datos.tramos]);
    if (pre.csFirma !== firma || !pre.firstChild) {
      const abajo = csAbajo(pre), arriba = pre.scrollTop, lado = pre.scrollLeft;
      pintarPantallaCs(pre, r.datos);
      pre.csFirma = firma;
      pre.scrollTop = abajo ? pre.scrollHeight : arriba;
      pre.scrollLeft = lado;
    }
    ponerPreguntaCs(r.datos.pregunta === true);
  } else pre.textContent = r.codigo === 404 ? 'Esa consola ya no está abierta (o falta reiniciar Claudia).' : errorDe(r);
  if (csVisible() && csActual === c && csPestana === 'pantalla') csPantT = setTimeout(cargarPantallaCs, CS_PANTALLA_MS);
}
async function cargarFotoCs() {
  clearTimeout(csFotoT);
  if (!csVisible() || !csActual || csPestana !== 'foto') return;
  const c = csActual;
  $('#cs-foto-nota').textContent = 'Sacando la foto…';
  const r = await pedir('GET', '/consolas/foto?id=' + encodeURIComponent(c.id));
  if (csActual !== c || csPestana !== 'foto') return;
  if (r.ok && r.datos && r.datos.png) {
    const img = $('#cs-foto');
    img.src = 'data:image/png;base64,' + r.datos.png;
    img.classList.remove('oculto');
    $('#cs-foto-nota').textContent = 'Foto de las ' + (r.datos.hora || '') + ' (solo la ventana de esta consola).';
  } else $('#cs-foto-nota').textContent = errorDe(r);
  if ($('#cs-foto-auto').checked && csVisible() && csActual === c && csPestana === 'foto') csFotoT = setTimeout(cargarFotoCs, CS_FOTO_MS);
}
// ---- 1.25 (30-11): pestaña "📋 Estado" (solo lectura; todo con textContent)
function csEl(tag, clase, texto) {
  const e = document.createElement(tag);
  if (clase) e.className = clase;
  if (texto != null) e.textContent = String(texto);
  return e;
}
function csSeg(s) {
  if (s == null) return '';
  s = Math.max(0, Math.round(Number(s) || 0));
  if (s < 60) return 'hace ' + s + ' s';
  if (s < 3600) return 'hace ' + Math.round(s / 60) + ' min';
  return 'hace ' + Math.round(s / 3600) + ' h';
}
function csBarra(pct, clase) {
  const b = csEl('div', 'cs-barra' + (clase ? ' ' + clase : ''));
  const r = csEl('i');
  r.style.width = Math.max(0, Math.min(100, Number(pct) || 0)) + '%';
  b.appendChild(r);
  return b;
}
function csBloque(titulo) {
  const b = csEl('div', 'cs-bloque');
  b.appendChild(csEl('h3', '', titulo));
  return b;
}
const CS_ICONO_ETAPA = { lista: '✅', en_curso: '⏳', pendiente: '⬜' };
const CS_ICONO_AYUDANTE = { trabajando: '⏳', listo: '✅', fallo: '❌', detenido: '⏹️' };
function pintarEstadoCs(d) {
  const cont = $('#cs-estado-v');
  cont.innerHTML = '';
  const c = d.consola || {};
  // sesión
  const s = csBloque('🖥️ Sesión');
  s.appendChild(csEl('b', 'cs-est-proy', c.proyecto || c.nombre || 'Consola'));
  if (c.nombre) s.appendChild(csEl('div', 'cs-est-linea', 'Nombre: ' + c.nombre));
  if (c.carpeta) s.appendChild(csEl('div', 'cs-est-linea cs-est-carpeta', c.carpeta));
  const ocup = c.estado === 'busy';
  s.appendChild(csEl('div', 'cs-est-pill ' + (ocup ? 'busy' : 'idle'), ocup ? '🟠 Trabajando' : c.estado === 'idle' ? '🟢 Esperándote' : (c.estado || '—')));
  s.appendChild(csEl('div', 'cs-est-linea suave', 'Actualizado ' + csHace(d.charla_actualizada || c.actualizado) + (d.modelo ? ' · modelo ' + d.modelo : '')));
  cont.appendChild(s);
  // pregunta pendiente
  if (d.pregunta) {
    const p = csEl('div', 'cs-est-pregunta');
    p.appendChild(csEl('div', '', '⏳ Te está haciendo una pregunta (permiso). Contéstala en Pantalla.'));
    const b = csEl('button', 'btn ancho', '🖥️ Ver la pregunta');
    b.onclick = () => { N.vibrarCorto(); csCambiarPestana('pantalla'); };
    p.appendChild(b);
    cont.appendChild(p);
  }
  // ahora
  const a = csBloque('⚙️ Ahora');
  const curso = Array.isArray(d.en_curso) ? d.en_curso : [];
  if (curso.length) curso.forEach(x => a.appendChild(csEl('div', 'cs-est-item', x.texto + (x.hace_s != null ? ' · ' + csSeg(x.hace_s) : ''))));
  else a.appendChild(csEl('div', 'cs-est-linea suave', ocup ? 'Pensando…' : 'Nada en curso.'));
  cont.appendChild(a);
  // ayudantes
  const ay = csBloque('🤝 Ayudantes');
  const lista = Array.isArray(d.ayudantes) ? d.ayudantes : [];
  if (d.lanzados) {
    ay.appendChild(csEl('div', 'cs-est-linea', d.lanzados + ' lanzados · ' + (d.terminados || 0) + ' terminados · ' + (d.trabajando || 0) + ' trabajando'));
    lista.slice().reverse().forEach(x => ay.appendChild(csEl('div', 'cs-est-item ' + (x.estado || ''),
      (CS_ICONO_AYUDANTE[x.estado] || '•') + ' ' + (x.tipo === 'comando' ? '⚙️ ' : '') + x.texto + (x.hace_s != null ? ' · ' + csSeg(x.hace_s) : ''))));
  } else ay.appendChild(csEl('div', 'cs-est-linea suave', 'No ha lanzado ayudantes.'));
  cont.appendChild(ay);
  // lista de avance
  const av = csBloque('📋 Lista de avance');
  if (d.avance && Array.isArray(d.avance.tareas)) {
    const fila = csEl('div', 'cs-est-pct');
    fila.appendChild(csBarra(d.avance.avance));
    fila.appendChild(csEl('b', '', (d.avance.avance || 0) + ' %'));
    av.appendChild(fila);
    d.avance.tareas.forEach(t => {
      const tb = csEl('div', 'cs-est-tarea');
      tb.appendChild(csEl('b', '', t.proyecto || 'Tarea'));
      if (t.fase) tb.appendChild(csEl('div', 'cs-est-linea suave', t.fase));
      (t.etapas || []).forEach(e => tb.appendChild(csEl('div', 'cs-est-etapa ' + (e.estado || ''), (CS_ICONO_ETAPA[e.estado] || '⬜') + ' ' + e.titulo)));
      av.appendChild(tb);
    });
    if (d.avance.actualizado) av.appendChild(csEl('div', 'cs-est-linea suave', 'Lista actualizada ' + csHace(d.avance.actualizado)));
  } else av.appendChild(csEl('div', 'cs-est-linea suave', 'Esta consola no tiene lista de avance.'));
  cont.appendChild(av);
  // uso del plan
  if (d.plan) {
    const pl = csBloque('📊 Uso del plan de Claude');
    [['cinco_horas', '5 horas'], ['siete_dias', '7 días']].forEach(([k, n]) => {
      const v = d.plan[k] || {};
      if (v.pct == null) return;
      const fila = csEl('div', 'cs-est-pct');
      fila.appendChild(csEl('span', 'cs-est-nombre', n));
      fila.appendChild(csBarra(v.pct, v.pct >= 70 ? 'alto' : ''));
      fila.appendChild(csEl('b', '', Math.round(v.pct) + ' %'));
      pl.appendChild(fila);
    });
    if (d.plan.guardado) pl.appendChild(csEl('div', 'cs-est-linea suave', 'Dato ' + csHace(d.plan.guardado)));
    cont.appendChild(pl);
  }
  cont.appendChild(csEl('p', 'nota', 'Actualizado a las ' + (d.hora || '') + '.'));
}
async function cargarEstadoCs() {
  clearTimeout(csEstT);
  if (!csVisible() || !csActual || csPestana !== 'estado') return;
  const c = csActual;
  const r = await pedir('GET', '/consolas/estado?id=' + encodeURIComponent(c.id));
  if (csActual !== c || csPestana !== 'estado') return;
  if (r.ok && r.datos) {
    try { pintarEstadoCs(r.datos); } catch (e) { console.log('pintarEstadoCs: ' + e); }
  } else {
    const cont = $('#cs-estado-v');
    cont.innerHTML = '';
    // 404 sin texto = el PC tiene un Claudia sin esta ruta (servidor antes de la VERSION 15)
    cont.appendChild(csEl('p', 'nota', r.codigo === 404 && !(r.datos && r.datos.error) ? 'Reinicia Claudia para ver el estado.' : errorDe(r)));
  }
  if (csVisible() && csActual === c && csPestana === 'estado') csEstT = setTimeout(cargarEstadoCs, CS_ESTADO_MS);
}
function pintarModo() {
  $('#cs-modo').textContent = csModo === 'teclado' ? '⌨️' : '📨';
  $('#cs-txt').placeholder = csModo === 'teclado' ? 'Escribe en la consola (como en el teclado)…' : 'Mensaje para la consola…';
  $('#cs-espera').classList.toggle('oculto', !csPregunta || csModo !== 'teclado' || csInfo.teclado === false);
}
async function enviarCs() {
  const t = $('#cs-txt').value.trim();
  if (!t || !csActual || csEnviando) return;
  const c = csActual;
  const nombre = c.proyecto || c.nombre || 'la consola';
  const como = csModo === 'teclado' ? 'Se escribe en la consola y se aprieta Enter.' : 'Le llega como mensaje de otra sesión.';
  const si = await dialogo('¿Enviar a ' + nombre + '?', '«' + t + '»\n\n' + como,
    [{ texto: 'No', valor: false }, { texto: 'Sí, enviar', valor: true, clase: 'principal' }]);
  if (!si || csActual !== c) return;
  const h = await pedirHuella('Enviar a ' + nombre, 'Confirma que eres tú');
  if (!h.ok) { toast(h.error ? 'No se envió: ' + h.error : 'No se envió.'); return; }
  csEnviando = true;
  $('#cs-enviar').disabled = true;
  let r;
  try { r = await pedir('POST', '/consolas/escribir', { id: c.id, texto: t, modo: csModo }); }
  finally { csEnviando = false; $('#cs-enviar').disabled = false; }
  if (r.ok) {
    $('#cs-txt').value = '';
    $('#cs-txt').style.height = '';
    toast((r.datos && r.datos.dijo) || 'Enviado.');
    cargarPaseCs();       // 1.39: tras cada acción se mira si el pase libre sigue activo
    const d = document.createElement('div');
    d.className = 'cs-it mio';
    d.textContent = (csModo === 'teclado' ? '⌨️ ' : '📨 ') + t;
    $('#cs-charla').appendChild(d);
    $('#cs-charla').scrollTop = $('#cs-charla').scrollHeight;
  } else toast(errorDe(r), 4500);
}
async function teclaCs(tecla) {
  if (!csActual || csEnviando) return;
  const c = csActual;
  const NOMBRE_TECLA = { esc: 'Esc', enter: 'Enter', arriba: '↑', abajo: '↓', tab: 'Tab', espacio: 'Espacio' };   // 1.30
  const h = await pedirHuella('Tecla ' + (NOMBRE_TECLA[tecla] || tecla), 'Para ' + (c.proyecto || c.nombre || 'la consola'));
  if (!h.ok) { toast(h.error ? 'No se envió: ' + h.error : 'No se envió.'); return; }
  csEnviando = true;
  let r;
  try { r = await pedir('POST', '/consolas/tecla', { id: c.id, tecla }); } finally { csEnviando = false; }
  toast(r.ok ? ((r.datos && r.datos.dijo) || 'Listo.') : errorDe(r), r.ok ? 1500 : 4500);
  if (r.ok) { cargarPaseCs(); setTimeout(() => { if (csPestana === 'pantalla') cargarPantallaCs(); else revisarPreguntaCs(); }, 700); }
}
$('#cs-desbloquear').onclick = () => { N.vibrarCorto(); desbloquearConsolas(); };
$('#cs-abrir-btn').onclick = () => { N.vibrarCorto(); mostrarAbrirCs(); };   // 1.27
$('#cs-pase-btn').onclick = () => { N.vibrarCorto(); pedirPaseCs(); };      // 1.39: 🔑 Pase libre
$('#cs-pase-clave').addEventListener('keydown', e => { if (e.key === 'Enter') pedirPaseCs(); });
$('#cs-atras').onclick = () => { N.vibrarCorto(); cerrarConsola(); };
$('#cs-letra-menos').onclick = () => csLetra(-1);
$('#cs-letra-mas').onclick = () => csLetra(1);
$('#cs-ajustar').onclick = () => { N.vibrarCorto(); csAjustar(true); };   // 1.28
$$('[data-cs-p]').forEach(b => b.onclick = () => { N.vibrarCorto(); csCambiarPestana(b.dataset.csP); });
$$('[data-cs-tecla]').forEach(b => b.onclick = () => { N.vibrarCorto(); teclaCs(b.dataset.csTecla); });
$('#cs-ver-cuadro').onclick = () => { N.vibrarCorto(); csCambiarPestana('pantalla'); };   // 1.30
$('#cs-foto-btn').onclick = () => { N.vibrarCorto(); cargarFotoCs(); };
$('#cs-foto-auto').onchange = () => { if ($('#cs-foto-auto').checked) cargarFotoCs(); else clearTimeout(csFotoT); };
$('#cs-enviar').onclick = () => { N.vibrarCorto(); enviarCs(); };
$('#cs-modo').onclick = () => {
  if (csModo === 'teclado' && !csInfo.mensaje) { toast('Solo está el teclado.'); return; }
  if (csModo === 'mensaje' && csInfo.teclado === false) { toast(csInfo.teclado_motivo || 'El teclado no se puede usar ahora.'); return; }
  csModo = csModo === 'teclado' ? 'mensaje' : 'teclado';
  pintarModo();
  toast(csModo === 'teclado' ? '⌨️ Teclado: se escribe en la consola y Enter.' : '📨 Mensaje: le llega como mensaje de otra sesión.');
};
$('#cs-txt').addEventListener('input', e => { const t = e.target; t.style.height = ''; t.style.height = Math.min(120, t.scrollHeight) + 'px'; });
document.addEventListener('visibilitychange', () => { if (document.hidden) pararConsolas(false); });   // al volver: manejar.volvi

// ---------------------------------------------------------------- aire de la habitación (1.23, 28-11)
// GET /aire (el PC lee el aparato a lo más cada 15 s) cada 20 s SOLO con la pantalla a la vista y la app adelante, y
// POST /aire/orden {orden, valor}. Claudia no habla con estos botones: la respuesta sale en #aire-dijo. Para no mandarle
// órdenes de más al aire (pita con cada una y de noche él duerme): los toques de − / + se juntan (UNA temperatura
// 1,2 s después del último toque), el modo/velocidad que ya está puesto no se manda, con el aire apagado no se tocan
// modo, velocidad ni temperatura (lo prenderían), en ventilador no hay temperatura y nunca van dos órdenes a la vez.
// El PC (aire_celular.py) además no manda nada que no cambiaría el aparato.
const AIRE_CADA_MS = 20000, AIRE_JUNTAR_MS = 1200;
let aireT = 0, aireDatos = null, airePidiendo = false, aireOcupado = false, aireTempPend = null, aireTempT = 0;
const AIRE_MODO = { frio: 'Frío', ventilador: 'Ventilador', seco: 'Deshumidificar', calor: 'Calor', auto: 'Auto' };
const AIRE_VEL = { baja: 'baja', media: 'media', alta: 'alta', auto: 'automática' };
function aireVisible() { return pantallaActual === 'aire' && !document.hidden; }
function abrirAire() { clearTimeout(aireT); cargarAire(); }
function pararAire() { clearTimeout(aireT); aireT = 0; clearTimeout(aireRelojT); aireRelojT = 0; }
// 1.31 (02-12): temporizador con minutos a elegir (30 min / 1 h / 2 h / 4 h, ± 15 min juntados como la temperatura,
// quitar) y "Se apaga a las HH:MM (quedan X)" que avanza solo cada 15 s mientras se mira. Lo lleva el PC (nunca manda
// nada al aparato al programarse; solo APAGA). aireFin = hora del apagado (ms) según GET /aire (apagar_a del PC o, con
// un PC sin la 1.31, apagar_en_min).
const AIRE_RELOJ_MS = 15000, AIRE_TIMER_PASO = 15;
let aireFin = 0, aireFinDe = null, aireRelojT = 0, aireTimerPend = null, aireTimerT = 0;
function aireTopes(d) {
  const lo = Number(d && d.timer_min) || 10, hi = Number(d && d.timer_max) || 480;
  return [lo, Math.max(lo, hi)];
}
function aireCalcFin(d) {
  const m = Number(d && d.apagar_en_min) || 0;
  if (m <= 0) return 0;
  const porMin = Date.now() + m * 60000, a = Number(d.apagar_a) * 1000;
  return a > 0 && Math.abs(a - porMin) < 180000 ? a : porMin;     // relojes muy distintos: manda lo que falta
}
// 1.32 (02-12 tarde): el aire NO tiene temporizador propio por wifi; con el PC apagado no se cumple. El PC (VERSION 20)
// manda `timer_al_apagar` (config aire_timer_al_apagar): "apagar" = al apagar el PC lo apaga antes; si no, avisa.
function aireNotaPcApagado(d) {
  const modo = d && d.timer_al_apagar;
  if (modo === 'apagar') return 'Ojo: si apagas el PC antes de la hora, Claudia apaga el aire enseguida (el aire no tiene temporizador propio por wifi).';
  return 'Ojo: si apagas el PC antes de la hora, el aire NO se apaga solo. Para eso usa el temporizador del control remoto o una programación en Smart Life.';
}
function aireQuedan() { return aireFin ? Math.max(0, Math.ceil((aireFin - Date.now()) / 60000)) : 0; }
function aireHora(ms) { const t = new Date(ms); return t.getHours() + ':' + String(t.getMinutes()).padStart(2, '0'); }
function pintarAireTimer() {
  const d = aireDatos || {};
  const on = !!d.conectado && d.prendido === true;
  const quedan = aireQuedan(), hay = quedan > 0;
  const [lo, hi] = aireTopes(d);
  const tx = $('#aire-timer-txt');
  if (aireTimerPend != null) {
    tx.innerHTML = 'Se apagará a las ' + aireHora(Date.now() + aireTimerPend * 60000) +
      '<small>en ' + aireMin(aireTimerPend) + ' · mandando…</small>';
  } else if (hay) {
    tx.innerHTML = '⏲️ Se apaga a las ' + aireHora(aireFin) + '<small>quedan ' + aireMin(quedan) + '</small>';
  } else {
    tx.textContent = 'Sin temporizador.';
  }
  tx.classList.toggle('puesto', hay || aireTimerPend != null);
  const base = aireTimerPend != null ? aireTimerPend : quedan;
  $$('[data-aire-timer]').forEach(b => { b.disabled = aireOcupado || !on; });
  $('#aire-timer-menos').disabled = aireOcupado || !on || !(hay || aireTimerPend != null) || base <= lo;
  $('#aire-timer-mas').disabled = aireOcupado || !on || !(hay || aireTimerPend != null) || base >= hi;
  const q = $('#aire-timer-quitar');
  q.disabled = aireOcupado || !d.conectado || !hay;
  q.classList.toggle('oculto', !hay);
  $('#aire-timer-nota').textContent = d.conectado && !on && !hay
    ? 'Prende el aire para usar el temporizador: solo sirve para apagarlo (nunca lo prende ni lo enfría).'
    : 'Solo APAGA el aire: nunca lo prende ni lo enfría. Lo lleva el PC, así que sigue aunque cierres la app o se reinicie Claudia, y se quita solo si apagas el aire antes. ' + aireNotaPcApagado(d);
  clearTimeout(aireRelojT); aireRelojT = 0;
  if (hay && aireVisible()) aireRelojT = setTimeout(pintarAireTimer, AIRE_RELOJ_MS);
}
function aireTimerCambiar(delta) {
  const d = aireDatos;
  if (!d || !d.conectado || d.prendido !== true || aireOcupado) return;
  const quedan = aireQuedan();
  if (aireTimerPend == null && quedan <= 0) return;           // ± solo cambian uno puesto
  const [lo, hi] = aireTopes(d);
  const base = aireTimerPend != null ? aireTimerPend : quedan;
  const nuevo = Math.max(lo, Math.min(hi, base + delta));
  if (nuevo === base) return;
  aireTimerPend = nuevo;
  pintarAireTimer();
  clearTimeout(aireTimerT);
  aireTimerT = setTimeout(aireMandarTimer, AIRE_JUNTAR_MS);
}
async function aireMandarTimer() {
  const m = aireTimerPend;
  if (m == null) return;
  if (aireOcupado) { aireTimerT = setTimeout(aireMandarTimer, 400); return; }
  if (Math.abs(m - aireQuedan()) < 1) {                       // subió y bajó: quedó igual
    aireTimerPend = null;
    pintarAireTimer();
    $('#aire-dijo').textContent = 'Quedó igual: no mandé nada.';
    return;
  }
  await aireOrden('apagar_en', m);
  aireTimerPend = null;
  if (aireDatos) pintarAire(aireDatos);
}
async function aireTimerElegir(m) {
  const d = aireDatos;
  if (!d || !d.conectado || d.prendido !== true || aireOcupado) return;
  clearTimeout(aireTimerT); aireTimerPend = null;
  return aireOrden('apagar_en', Number(m));
}
document.addEventListener('visibilitychange', () => { if (aireVisible()) abrirAire(); else pararAire(); });
function aireRango(d) { return d && Array.isArray(d.rango) && d.rango.length === 2 ? d.rango : [16, 32]; }
function aireMin(m) {
  m = Math.max(1, Math.round(Number(m) || 0));
  if (m < 60) return m + ' min';
  return Math.floor(m / 60) + ' h' + (m % 60 ? ' ' + (m % 60) + ' min' : '');
}
function aireTxtEstado(d) {
  if (!d.conectado) return d.mensaje || 'El aire no está conectado.';
  if (d.prendido === false) return 'Apagado';
  if (d.prendido !== true) return 'No sé cómo está';
  return 'Prendido' + (d.modo ? ' · ' + (AIRE_MODO[d.modo] || d.modo) : '') +
    (d.velocidad ? ' · velocidad ' + (AIRE_VEL[d.velocidad] || d.velocidad) : '');
}
function pintarAire(d) {
  aireDatos = d;
  const aviso = !d.conectado ? (d.mensaje || 'El aire no está conectado.')
    : (d.leido === false && d.error ? d.error + ' Te muestro lo último que supe.' : '');
  const av = $('#aire-aviso');
  av.textContent = aviso;
  av.classList.toggle('oculto', !aviso);
  const on = !!d.conectado && d.prendido === true;
  $('#aire-tarjeta').classList.toggle('prendido', on);
  $('#aire-objetivo').textContent = d.conectado && d.temp != null && d.modo !== 'ventilador' ? d.temp + '°' : '—';
  $('#aire-pieza').textContent = d.temp_actual != null ? d.temp_actual + '°' : '—';
  $('#aire-txt').textContent = aireTxtEstado(d);
  const pw = $('#aire-power');
  pw.textContent = on ? '⏻ Apagar' : '⏻ Prender';
  pw.className = 'btn grande ancho ' + (on ? 'rojo' : 'principal');
  pw.disabled = !d.conectado || aireOcupado || d.prendido == null && !d.leido;
  // temperatura (con los toques pendientes de mandar a la vista)
  const [lo, hi] = aireRango(d);
  const usaTemp = on && d.modo !== 'ventilador';
  const tv = aireTempPend != null ? aireTempPend : d.temp;
  $('#aire-temp-val').textContent = usaTemp && tv != null ? tv + '°' : '—';
  $('#aire-menos').disabled = !usaTemp || aireOcupado || (tv != null && tv <= lo);
  $('#aire-mas').disabled = !usaTemp || aireOcupado || (tv != null && tv >= hi);
  $('#aire-temp-nota').textContent = !d.conectado ? '' : !on ? 'Prende el aire para cambiar la temperatura.'
    : d.modo === 'ventilador' ? 'En ventilador no se usa la temperatura.'
      : 'Entre ' + lo + ' y ' + hi + ' grados. Si tocas varias veces, se manda una sola orden.';
  // modo y velocidad: el puesto queda marcado
  $$('[data-aire-modo]').forEach(b => { b.classList.toggle('activo', on && d.modo === b.dataset.aireModo); b.disabled = !on || aireOcupado; });
  $$('[data-aire-vel]').forEach(b => { b.classList.toggle('activo', on && d.velocidad === b.dataset.aireVel); b.disabled = !on || aireOcupado; });
  // 1.37 (04-12): Sleep (marcado si el aire lo tiene puesto) y Enfriar rápido (también con el aire apagado: lo prende)
  const sl = $('#aire-sleep');
  sl.classList.toggle('activo', on && d.sleep === true);
  sl.textContent = on && d.sleep === true ? '😴 Sleep puesto' : '😴 Sleep';
  sl.disabled = !on || aireOcupado;
  $('#aire-rapido').disabled = !d.conectado || aireOcupado;
  // temporizador (1.31: minutos a elegir + cuenta regresiva; la hora se recalcula solo con datos nuevos del PC)
  if (aireFinDe !== d) { aireFinDe = d; aireFin = aireCalcFin(d); }
  pintarAireTimer();
  // automáticos (null = Claudia sin el automático)
  const n = $('#aire-noche'), dia = $('#aire-dia');
  n.checked = d.noche === true;
  dia.checked = d.auto === true;
  $('#aire-noche-l').classList.toggle('apagada', d.noche == null || aireOcupado);
  $('#aire-dia-l').classList.toggle('apagada', d.auto == null || aireOcupado);
  if (d.noche_desde && d.noche_hasta)
    $('#aire-noche-sub').textContent = 'De ' + d.noche_desde + ' a ' + d.noche_hasta + ' Claudia lo maneja sola y en silencio: frío suave si hace calor, ventilador bajo si refresca. Nunca lo apaga.';
  $('#aire-resumen').textContent = (d.resumen ? d.resumen + '.' : '') +
    (d.dormir ? ' (Modo dormir puesto por voz.)' : '');
  $('#aire-hora').textContent = d.hora ? 'Datos del aire a las ' + d.hora + '.' : '';
}
function pintarAireError(r) {
  const msg = r.codigo === 404 ? 'Reinicia Claudia para ver el aire aquí.'
    : r.codigo === -1 ? 'Conéctate al PC para ver el aire.' : errorDe(r);
  if (!aireDatos) { pintarAire({ conectado: false, mensaje: msg }); aireDatos = null; return; }
  const a = $('#aire-aviso');
  a.textContent = msg + ' Te muestro lo último que supe.';
  a.classList.remove('oculto');
}
async function cargarAire() {
  clearTimeout(aireT);
  if (!aireVisible() || airePidiendo) return;
  if (aireOcupado || aireTempPend != null || aireTimerPend != null) { aireT = setTimeout(cargarAire, AIRE_CADA_MS); return; }   // no pisar lo que tocó
  airePidiendo = true;
  let r;
  try { r = await pedir('GET', '/aire'); } finally { airePidiendo = false; }
  if (pantallaActual !== 'aire') return;
  if (aireOcupado || aireTempPend != null || aireTimerPend != null) { /* tocó algo mientras leía: lo de la orden manda */ }
  else if (r.ok && r.datos && typeof r.datos === 'object' && !Array.isArray(r.datos)) {
    try { pintarAire(r.datos); } catch (e) { console.log('pintarAire: ' + e); }
  } else pintarAireError(r);
  clearTimeout(aireT);
  if (aireVisible()) aireT = setTimeout(cargarAire, AIRE_CADA_MS);
}
async function aireOrden(orden, valor) {
  if (aireOcupado) return null;
  aireOcupado = true;
  if (aireDatos) pintarAire(aireDatos);           // bloquea los botones mientras va la orden
  $('#aire-dijo').textContent = 'Enviando…';
  let r;
  try { r = await pedir('POST', '/aire/orden', valor === undefined ? { orden } : { orden, valor }); } finally { aireOcupado = false; }
  if (r.ok && r.datos && typeof r.datos === 'object') {
    $('#aire-dijo').textContent = r.datos.dijo || 'Listo.';
    if (r.datos.estado && typeof r.datos.estado === 'object') pintarAire(r.datos.estado);
    else if (aireDatos) pintarAire(aireDatos);
  } else {
    $('#aire-dijo').textContent = r.codigo === 404 ? 'Reinicia Claudia para usar el aire desde aquí.' : errorDe(r);
    if (aireDatos) pintarAire(aireDatos);
  }
  clearTimeout(aireT);
  if (aireVisible()) aireT = setTimeout(cargarAire, AIRE_CADA_MS);
  return r;
}
function aireTemp(delta) {
  const d = aireDatos;
  if (!d || !d.conectado || d.prendido !== true || d.modo === 'ventilador' || aireOcupado) return;
  const [lo, hi] = aireRango(d);
  const base = aireTempPend != null ? aireTempPend : (d.temp != null ? d.temp : 24);
  aireTempPend = Math.max(lo, Math.min(hi, base + delta));
  pintarAire(d);
  clearTimeout(aireTempT);
  aireTempT = setTimeout(aireMandarTemp, AIRE_JUNTAR_MS);
}
async function aireMandarTemp() {
  const t = aireTempPend;
  if (t == null) return;
  if (aireOcupado) { aireTempT = setTimeout(aireMandarTemp, 400); return; }
  if (aireDatos && aireDatos.temp === t) {          // subió y bajó: quedó igual, no se manda nada
    aireTempPend = null;
    pintarAire(aireDatos);
    $('#aire-dijo').textContent = 'Quedó igual: no mandé nada.';
    return;
  }
  await aireOrden('temp', t);
  aireTempPend = null;
  if (aireDatos) pintarAire(aireDatos);
}
async function aireBoton(tipo, valor) {
  const d = aireDatos;
  if (!d || !d.conectado || aireOcupado) return;
  if (tipo === 'power') return aireOrden(d.prendido === true ? 'apagar' : 'prender');
  if (tipo === 'modo' || tipo === 'velocidad') {
    if (d.prendido !== true) return;
    if ((tipo === 'modo' ? d.modo : d.velocidad) === valor) {           // ya está así: no se manda
      $('#aire-dijo').textContent = 'Ya está en ' + (tipo === 'modo' ? AIRE_MODO[valor] : 'velocidad ' + valor) + '.';
      return;
    }
    return aireOrden(tipo, valor);
  }
  if (tipo === 'sleep') {                           // 1.37: alterna poner/quitar el sleep del aparato
    if (d.prendido !== true) { $('#aire-dijo').textContent = 'El aire está apagado: préndelo primero.'; return; }
    if (d.sleep !== true && (d.modo === 'ventilador' || d.modo === 'seco')) {      // el aire no lo usa: no se manda
      $('#aire-dijo').textContent = 'En ' + (d.modo === 'seco' ? 'deshumidificar' : 'ventilador') +
        ' el aire no usa el modo sleep: solo funciona en frío. Pásalo a Frío primero.';
      return;
    }
    return aireOrden(d.sleep === true ? 'sleep_off' : 'sleep');
  }
  if (tipo === 'rapido') return aireOrden('rapido');   // 1.37: = "Claudia, enfría rápido" (el PC decide los minutos)
  if (tipo === 'timer') return Number(d.apagar_en_min) > 0 ? aireOrden('quitar_timer') : aireOrden('apagar_en', 60);
  if (tipo === 'quitar_timer') {                     // 1.31
    clearTimeout(aireTimerT); aireTimerPend = null;
    if (aireQuedan() <= 0) return;
    return aireOrden('quitar_timer');
  }
}
async function aireInterruptor(cual, el) {
  const v = !!el.checked;
  const r = await aireOrden(cual, v);
  if (!r || !r.ok) el.checked = !v;               // no se pudo: vuelve como estaba
}
// aire: botones (1.23)
$('#aire-power').onclick = () => { N.vibrarCorto(); aireBoton('power'); };
$('#aire-menos').onclick = () => { N.vibrarCorto(); aireTemp(-1); };
$('#aire-mas').onclick = () => { N.vibrarCorto(); aireTemp(1); };
$$('[data-aire-timer]').forEach(b => b.onclick = () => { N.vibrarCorto(); aireTimerElegir(b.dataset.aireTimer); });   // 1.31
$('#aire-timer-menos').onclick = () => { N.vibrarCorto(); aireTimerCambiar(-AIRE_TIMER_PASO); };
$('#aire-timer-mas').onclick = () => { N.vibrarCorto(); aireTimerCambiar(AIRE_TIMER_PASO); };
$('#aire-timer-quitar').onclick = () => { N.vibrarCorto(); aireBoton('quitar_timer'); };
$('#aire-sleep').onclick = () => { N.vibrarCorto(); aireBoton('sleep'); };       // 1.37
$('#aire-rapido').onclick = () => { N.vibrarCorto(); aireBoton('rapido'); };     // 1.37
$$('[data-aire-modo]').forEach(b => b.onclick = () => { N.vibrarCorto(); aireBoton('modo', b.dataset.aireModo); });
$$('[data-aire-vel]').forEach(b => b.onclick = () => { N.vibrarCorto(); aireBoton('velocidad', b.dataset.aireVel); });
$('#aire-noche').onchange = () => aireInterruptor('noche', $('#aire-noche'));
$('#aire-dia').onchange = () => aireInterruptor('auto', $('#aire-dia'));

// ---------------------------------------------------------------- PC (1.13, 16-11)
// GET /pc (firmado, SOLO LECTURA, 0 tokens; resumen_pc de celular_servidor.py): uso, discos y salud del SSD C:, qué
// suena, volumen y estado de Claudia. Pregunta cada 5 s SOLO con la pestaña a la vista (se corta al cambiar de pestaña,
// al pasar la app a segundo plano con "me_fui" o si la página queda oculta). Los botones de música y volumen usan las
// acciones que ya existían (POST /accion: musica_*, volumen_*, silenciar): Claudia responde como con los Botones.
const PC_CADA_MS = 5000;
let pcT = 0, pcDatos = null, pcPidiendo = false;
const NOMBRE_PJ = { claude: 'Claude' };   // 1.20: + Claude
const NOMBRE_VOZ = { claudiareal: 'Claudia real', catalina: 'Catalina', joven: 'Joven', texto: 'Sin voz' };
const NOMBRE_MODO = { conversar: 'Solo conversar', consulta: 'Consulta', total: 'Control total' };
const FASE_PC = { escuchando: 'Escuchándote', hablando: 'Hablando', cantando: 'Cantando', pensando: 'Pensando',
  procesando: 'Pensando', buscando: 'Buscando', leyendo: 'Leyendo', preparando: 'Preparando',
  esperando: 'Atenta (esperando que digas “Claudia”)' };
const ICO_PLAY = 'M8 5v14l11-7z', ICO_PAUSA = 'M6 5h4v14H6zm8 0h4v14h-4z';
function pcVisible() { return pantallaActual === 'pc' && !document.hidden; }
function abrirPc() { clearTimeout(pcT); cargarPc(); }
function pararPc() { clearTimeout(pcT); pcT = 0; }
document.addEventListener('visibilitychange', () => { if (pcVisible()) abrirPc(); else pararPc(); });
function gbTxt(b) {
  b = Number(b) || 0;
  const tb = b / 1099511627776;
  return (tb >= 1 ? tb.toFixed(1) + ' TB' : Math.round(b / 1073741824) + ' GB').replace('.', ',');
}
function haceTxt(s) {
  s = Math.max(0, Math.round(Number(s) || 0));
  if (s < 3600) return Math.max(1, Math.round(s / 60)) + ' min';
  const h = Math.floor(s / 3600), d = Math.floor(h / 24);
  if (d >= 1) return d + (d === 1 ? ' día' : ' días') + (h % 24 ? ' y ' + (h % 24) + ' h' : '');
  return h + ' h' + (Math.round((s % 3600) / 60) ? ' ' + Math.round((s % 3600) / 60) + ' min' : '');
}
function medidor(nombre, valor, pct, sub, malo) {
  const d = nuevo('div', 'pc-med' + (malo ? ' malo' : ''));
  d.appendChild(nuevo('b', '', valor));
  d.appendChild(nuevo('span', '', nombre));
  const barra = nuevo('div', 'pc-barra');
  const i = nuevo('i');
  i.style.width = Math.max(0, Math.min(100, Number(pct) || 0)) + '%';
  barra.appendChild(i);
  d.appendChild(barra);
  if (sub) d.appendChild(nuevo('small', '', sub));
  return d;
}
function filaPc(c, nombre, valor, clase) {
  const f = nuevo('div', 'fila' + (clase ? ' ' + clase : ''));
  f.appendChild(nuevo('span', '', nombre));
  f.appendChild(nuevo('b', '', valor));
  c.appendChild(f);
}
function pintarPc(d) {
  $('#pc-aviso').classList.add('oculto');
  // uso
  const u = $('#pc-uso');
  u.innerHTML = '';
  const cpu = d.cpu || {}, ram = d.ram, gpu = d.gpu;
  const tCpu = Number.isFinite(cpu.temp) ? cpu.temp + ' °C' : '';
  u.appendChild(medidor('Procesador', cpu.pct === null || cpu.pct === undefined ? '—' : cpu.pct + ' %', cpu.pct,
    tCpu || 'temp. no disponible', cpu.pct >= 90 || cpu.temp >= 90));
  if (ram) u.appendChild(medidor('Memoria RAM', ram.pct + ' %', ram.pct, gbTxt(ram.usada) + ' de ' + gbTxt(ram.total), ram.pct >= 90));
  if (gpu) u.appendChild(medidor('Gráfica' + (gpu.nombre ? ' ' + gpu.nombre : ''), gpu.uso + ' %', gpu.uso,
    gpu.temp + ' °C · ' + gbTxt(gpu.vram * 1048576) + ' de ' + gbTxt(gpu.vram_total * 1048576), gpu.temp > 83));
  else u.appendChild(medidor('Gráfica', '—', 0, 'no pude leerla', false));
  $('#pc-encendido').textContent = (d.encendido_s ? 'Encendido hace ' + haceTxt(d.encendido_s) + '. ' : '') +
    (tCpu ? '' : 'La temperatura del procesador Windows no la entrega sin permiso de administrador.');
  // discos
  const dc = $('#pc-discos');
  dc.innerHTML = '';
  const espacio = Array.isArray(d.espacio) ? d.espacio.filter(x => x && typeof x === 'object' && x.letra) : [];
  espacio.forEach(x => {
    const fila = nuevo('div', 'pc-disco' + (x.poco ? ' malo' : ''));
    const t = nuevo('div', 'barra-p');
    t.appendChild(nuevo('span', '', 'Disco ' + x.letra + ':'));
    t.appendChild(nuevo('b', '', gbTxt(x.libre) + ' libres de ' + gbTxt(x.total) + (x.poco ? ' · casi lleno' : '')));
    fila.appendChild(t);
    const i = nuevo('i');
    i.style.width = Math.max(2, Math.round(100 * (1 - x.libre / Math.max(1, x.total)))) + '%';
    fila.appendChild(i);
    dc.appendChild(fila);
  });
  if (!espacio.length) dc.appendChild(nuevo('p', 'nota', 'No pude leer el espacio de los discos.'));
  const avisos = Array.isArray(d.ssd_avisos) ? d.ssd_avisos.filter(x => typeof x === 'string' && x) : [];
  const caja = $('#pc-ssd-aviso');
  caja.textContent = avisos.length ? '⚠️ ' + avisos.join(' ') + (d.ssd_cambio ? ' Se cambia el ' + d.ssd_cambio.split('-').reverse().slice(0, 2).join('-') + '.' : '') : '';
  caja.classList.toggle('oculto', !avisos.length);
  const sc = $('#pc-ssd');
  sc.innerHTML = '';
  if (d.ssd) {
    filaPc(sc, 'Salud del SSD C:' + (d.ssd.nombre ? ' (' + d.ssd.nombre + ')' : ''),
      'Windows dice: ' + (d.ssd.salud_txt || 'sin dato'), d.ssd.salud && d.ssd.salud.toLowerCase() !== 'healthy' ? 'malo' : '');
    filaPc(sc, 'Errores del SSD C: (7 días)', String(d.ssd.eventos_7d || 0), d.ssd.eventos_7d ? 'malo' : '');
  } else sc.appendChild(nuevo('p', 'nota', 'Revisando la salud del disco…'));
  const rsp = d.respaldo;
  if (rsp) filaPc(sc, 'Respaldo del PC (C: → D:)', rsp.en_curso ? 'respaldando ahora…'
    : rsp.ultimo_ok ? fechaBuzon(rsp.ultimo_ok) + (rsp.resultado && rsp.resultado !== 'ok' ? ' (' + rsp.resultado + ')' : '') : 'todavía no hay', rsp.n_danados ? 'malo' : '');
  if (d.ssd_cambio && !avisos.length) sc.appendChild(nuevo('p', 'nota', 'El SSD C: se cambia el ' + d.ssd_cambio.split('-').reverse().slice(0, 2).join('-') + '.'));
  // música y volumen
  const m = d.musica, mc = $('#pc-musica');
  mc.innerHTML = '';
  if (m && m.titulo) {
    mc.appendChild(nuevo('div', 'pc-tit', m.titulo));
    mc.appendChild(nuevo('div', 'pc-art', [m.artista, m.app].filter(Boolean).join(' · ')));
    mc.appendChild(nuevo('div', 'pc-est' + (m.sonando ? ' si' : ''), m.sonando ? '♪ Sonando' : 'En pausa'));
  } else mc.appendChild(nuevo('p', 'nota', 'No suena nada en el PC.'));
  $('#pc-play-ico').setAttribute('d', m && m.sonando ? ICO_PAUSA : ICO_PLAY);
  const v = d.volumen;
  $('#pc-vol-barra').style.width = (v && !v.mudo ? Math.max(0, Math.min(100, v.nivel)) : 0) + '%';
  $('#pc-vol-txt').textContent = !v ? 'Volumen —' : v.mudo ? 'Silenciado' : 'Volumen ' + v.nivel + ' %';
  // Claudia
  const j = d.claudia || {}, jc = $('#pc-claudia');
  jc.innerHTML = '';
  const pj = j.personaje || 'claude';
  filaPc(jc, 'Personaje', NOMBRE_PJ[pj] || pj.charAt(0).toUpperCase() + pj.slice(1));
  if (j.personalidad) filaPc(jc, 'Personalidad', j.personalidad.charAt(0).toUpperCase() + j.personalidad.slice(1));
  if (j.voz) filaPc(jc, 'Voz', NOMBRE_VOZ[j.voz] || j.voz);
  if (j.modo) filaPc(jc, 'Modo', NOMBRE_MODO[j.modo] || j.modo);
  filaPc(jc, 'Ahora', j.espera ? 'Descansando' : FASE_PC[j.fase] || (j.fase ? j.fase : 'Atenta'));
  const ev = d.evidencia;
  filaPc(jc, 'Evidencia del cambio de SSD', ev ? fechaBuzon(ev.t) + (ev.completa ? '' : ' (incompleta)') : 'sin evidencia todavía',
    ev && ev.completa ? '' : 'malo');
  $('#pc-hora').textContent = 'Datos del PC a las ' + (d.hora || hora());
}
function pintarPcError(r) {
  const msg = r.codigo === 404 ? 'Reinicia Claudia para ver esto.'
    : r.codigo === -1 ? 'Conéctate al PC para ver esto.' : errorDe(r);
  const a = $('#pc-aviso');
  a.textContent = msg + (pcDatos ? ' Te muestro lo último que leí.' : '');
  a.classList.remove('oculto');
  if (!pcDatos) ['#pc-uso', '#pc-discos', '#pc-musica', '#pc-claudia'].forEach(s => { $(s).innerHTML = ''; $(s).appendChild(nuevo('p', 'nota', msg)); });
}
async function cargarPc() {
  clearTimeout(pcT);
  if (!pcVisible() || pcPidiendo) return;
  pcPidiendo = true;
  let r;
  try { r = await pedir('GET', '/pc'); } finally { pcPidiendo = false; }
  if (pantallaActual !== 'pc') return;
  if (r.ok && r.datos && typeof r.datos === 'object' && !Array.isArray(r.datos)) {
    pcDatos = r.datos;
    try { pintarPc(r.datos); } catch (e) { console.log('pintarPc: ' + e); }
  } else pintarPcError(r);
  clearTimeout(pcT);
  if (pcVisible()) pcT = setTimeout(cargarPc, PC_CADA_MS);
}
async function pcAccion(nombre, b) {
  await accion({ accion: nombre }, b);
  setTimeout(() => { if (pcVisible()) abrirPc(); }, 900);
}
$('#pc-ant').onclick = e => pcAccion('musica_anterior', e.currentTarget);
$('#pc-sig').onclick = e => pcAccion('musica_siguiente', e.currentTarget);
$('#pc-play').onclick = e => pcAccion(pcDatos && pcDatos.musica && pcDatos.musica.sonando ? 'musica_pausa' : 'musica_seguir', e.currentTarget);
$('#pc-vol-menos').onclick = e => pcAccion('volumen_bajar', e.currentTarget);
$('#pc-vol-mas').onclick = e => pcAccion('volumen_subir', e.currentTarget);
$('#pc-mudo').onclick = e => pcAccion('silenciar', e.currentTarget);

// 1.13: "Abrir Claude (control de la terminal)": la app oficial de Claude (Puente.abrirClaude) o claude.ai/code.
// En el PC, /remote-control en Claude Code comparte la sesión de la terminal y se sigue desde ahí.
function abrirClaude() {
  N.vibrarCorto();
  let r = '';
  if (typeof N.abrirClaude === 'function') { try { r = String(N.abrirClaude() || ''); } catch (e) { r = ''; } }
  else r = N.abrirEnlace && N.abrirEnlace('https://claude.ai/code') ? 'web' : '';
  toast(r === 'app' ? 'Abriendo la app de Claude…' : r === 'web' ? 'No encontré la app de Claude: abro claude.ai/code en el navegador.'
    : 'No pude abrir Claude.', 3200);
}
$$('[data-abrir-claude]').forEach(b => { b.onclick = abrirClaude; });

// ---------------------------------------------------------------- ajustes
function pintarAjustes() {
  info = JSON.parse(N.info());
  $('#a-pc').textContent = info.nombre_pc || '—';
  const c = info.conexion || {};
  $('#a-estado').textContent = c.conectado ? ({ casa: 'Conectada (casa)', tailscale: 'Conectada (Tailscale)', prueba: 'Conectada (prueba)' }[c.red] || 'Conectada') + (c.direccion ? ' · ' + c.direccion : '') : 'Sin conexión';
  const ul = $('#a-dirs');
  ul.innerHTML = '';
  (info.direcciones || []).forEach((d, i, arr) => {
    const li = document.createElement('li');
    li.innerHTML = '<span class="d"></span><span class="r"></span><button class="sube" aria-label="Subir">↑</button><button class="quita" aria-label="Quitar">✕</button>';
    li.querySelector('.d').textContent = d;
    li.querySelector('.r').textContent = tipoRed(d);
    li.querySelector('.sube').onclick = () => { if (i > 0) { const n = arr.slice(); n.splice(i - 1, 0, n.splice(i, 1)[0]); guardarDirs(n); } };
    li.querySelector('.quita').onclick = async () => {
      if (arr.length === 1) { toast('Debe quedar al menos una dirección.'); return; }
      const n = arr.slice(); n.splice(i, 1); guardarDirs(n);
    };
    if (i === 0) li.querySelector('.sube').style.visibility = 'hidden';
    ul.appendChild(li);
  });
  $('#a-servicio').checked = !!info.servicio;
  const v = info.vpn || {};
  $('#t-vpn').classList.toggle('oculto', !v.instalado);
  $('#a-vpn').checked = !!v.activo;
  $('#a-banco').checked = !!v.banco;
  $('#fila-banco').classList.toggle('apagada', !v.activo);
  $('#pm-uso').classList.toggle('listo', !!v.permiso_uso);
  $('#pm-uso').classList.toggle('oculto', !v.banco || !v.activo);
  $('#a-vpn-estado').textContent = !v.activo ? 'La app no toca la VPN.' : v.lugar === 'casa' ? 'Ahora: en casa, VPN apagada.' : v.lugar === 'fuera' ? 'Ahora: fuera de casa, ' + (v.vpn ? 'VPN prendida.' : 'VPN apagada.') : 'Revisando dónde estás…';
  const p = info.permisos || {};
  Object.keys(p).forEach(k => { const el = $('#pm-' + k); if (el) el.classList.toggle('listo', p[k] === true); });
  $('#pm-bloqueo').classList.toggle('oculto', !info.xiaomi);   // 1.18: solo Xiaomi/Redmi/POCO
  $('#a-cache').textContent = tamano(info.cache_bytes || 0);
  $$('#a-tamano button').forEach(b => b.classList.toggle('activo', b.dataset.tam === tamanoClaudia()));   // 1.15
  $('#a-automini').checked = autoMiniOn();
  $('#a-version').textContent = 'Claudia para celular · versión ' + (info.version || '1') + ' · ' + (info.modelo || '');
  pintarHuella();                       // 1.33: huella para lo delicado
}
function tamano(b) { return b < 1048576 ? Math.round(b / 1024) + ' KB' : (b / 1048576).toFixed(1) + ' MB'; }
function tipoRed(d) {
  const h = d.replace(/:\d+$/, '');
  if (/\.ts\.net$/.test(h)) return 'Tailscale';
  const m = h.split('.').map(Number);
  if (m.length === 4) {
    if (m[0] === 100 && m[1] >= 64 && m[1] <= 127) return 'Tailscale';
    if (m[0] === 192 && m[1] === 168 || m[0] === 10 || m[0] === 172 && m[1] >= 16 && m[1] <= 31) return 'Casa';
    if (m[0] === 127) return 'Prueba';
  }
  return 'Otra';
}
function guardarDirs(n) { N.ponerDirecciones(JSON.stringify(n)); pintarAjustes(); }
$('#a-agregar').onclick = () => {
  const v = $('#a-nueva').value.trim();
  if (!v) return;
  const d = v.replace(/^\w+:\/\//, '').replace(/\/.*$/, '');
  const conPuerto = /:\d+$/.test(d) ? d : d + ':5060';
  guardarDirs((info.direcciones || []).concat([conPuerto]));
  $('#a-nueva').value = '';
  toast('Dirección agregada');
};
$('#a-servicio').onchange = e => {
  N.ponerServicio(e.target.checked);
  toast(e.target.checked ? 'Claudia seguirá conectada en segundo plano' : 'Ojo: con esto apagado no podrás encontrar el celular con la app cerrada', 3500);
};
$('#a-vpn').onchange = e => { N.ponerVpnAuto(e.target.checked); setTimeout(pintarAjustes, 300); };
$('#a-banco').onchange = async e => {
  N.ponerVpnBanco(e.target.checked);
  if (e.target.checked && !(info.vpn || {}).permiso_uso) {
    const r = await dialogo('Permiso “Acceso al uso”', 'Para saber cuándo abres la app del banco, Claudia necesita ver qué app tienes abierta. Solo mira eso, no lee nada de tus apps. En la pantalla que se abre, busca “Claudia” y actívalo.', [{ texto: 'Ahora no', valor: 0 }, { texto: 'Ir al permiso', valor: 1, clase: 'principal' }]);
    if (r) N.pedirPermisoUso();
  }
  setTimeout(pintarAjustes, 300);
};
$('#pm-uso button').onclick = () => N.pedirPermisoUso();
$('#pm-notificaciones button').onclick = () => N.pedirNotificaciones();
$('#pm-microfono button').onclick = () => N.pedirPermisosBasicos();
$('#pm-bateria button').onclick = () => N.pedirBateria();
$('#pm-pantalla_completa button').onclick = () => N.pedirPantallaCompleta();
$('#pm-canal_alarma button').onclick = () => N.pedirCanalAlarma();   // 1.18
$('#pm-bloqueo button').onclick = () => N.pedirBloqueo();            // 1.18
$('#a-app').onclick = () => N.abrirAjustesApp();
$('#a-probar').onclick = async () => {
  const r = await dialogo('Probar el sonido', 'Va a sonar fuerte 6 segundos, aunque el celular esté en silencio.', [{ texto: 'Cancelar', valor: 0 }, { texto: 'Probar', valor: 1, clase: 'principal' }]);
  if (r) N.probarAlarma();
};
$('#a-borrar-img').onclick = () => { const b = Number(N.borrarImagenes()); toast('Listo: se liberaron ' + tamano(b)); pintarAjustes(); };
$('#a-borrar-hist').onclick = async () => {
  const r = await dialogo('Borrar la conversación', 'Se borra solo en este celular. Claudia no olvida nada en el PC.', [{ texto: 'Cancelar', valor: 0 }, { texto: 'Borrar', valor: 1, clase: 'rojo' }]);
  if (!r) return;
  N.borrarHistorial();
  $$('#charla .m:not(#escribe), #charla .dia').forEach(e => e.remove());
  ultimoDia = '';
  $('#vacio').classList.remove('oculto');
  toast('Conversación borrada');
};
$('#a-desemparejar').onclick = async () => {
  const r = await dialogo('¿Desconectar este celular?', 'Claudia ya no podrá hablarte aquí ni encontrar el celular hasta que lo conectes otra vez con un código.', [{ texto: 'Cancelar', valor: 0 }, { texto: 'Desconectar', valor: 1, clase: 'rojo' }]);
  if (!r) return;
  N.desemparejar();
  info = JSON.parse(N.info());
  conexion = { conectado: false };
  pintarConexion();
  mostrar('emparejar');
};

// ---------------------------------------------------------------- dieta (1.36, 04-12)
// GET /dieta (dieta.py del PC; SOLO LEE) al abrir la pantalla, al volver a la app y con "Actualizar". POST /dieta/anotar
// {texto} es lo único que escribe (una comida en el diario del PC). Con `dieta_activa` false el PC responde
// {activa: false, mensaje} (y 409 al anotar, sin guardar nada): la pantalla solo muestra ese mensaje.
const DT_APAGADA = "La dieta está apagada: dile a Claudia 'activemos la dieta'";
const DT_MAX = 200;
let dtDatos = null, dtPidiendo = false, dtAnotando = false;
function dtNum(n) {
  if (n == null || isNaN(Number(n))) return '—';
  return String(Math.round(Number(n))).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
}
function dtKg(n) { return n == null || isNaN(Number(n)) ? '—' : String(Math.round(Number(n) * 10) / 10).replace('.', ','); }
function dtFecha(f) { f = String(f || ''); return f.length >= 10 ? f.slice(8, 10) + '-' + f.slice(5, 7) : f; }
function dtHoraAhora() { const t = new Date(); return t.getHours() + ':' + String(t.getMinutes()).padStart(2, '0'); }
function abrirDieta() { cargarDieta(); }
async function cargarDieta() {
  if (dtPidiendo) return;
  dtPidiendo = true;
  let r;
  try { r = await pedir('GET', '/dieta'); } finally { dtPidiendo = false; }
  if (r.ok && r.datos && typeof r.datos === 'object' && !Array.isArray(r.datos)) {
    try { pintarDieta(r.datos); } catch (e) { console.log('pintarDieta: ' + e); }
  } else pintarDietaError(r);
}
function pintarDietaError(r) {
  const msg = r.codigo === 404 ? 'Reinicia Claudia para ver la dieta aquí.'
    : r.codigo === -1 ? 'Conéctate al PC para ver la dieta.' : errorDe(r);
  const a = $('#dt-aviso');
  a.textContent = dtDatos ? msg + ' Te muestro lo último que supe.' : msg;
  a.classList.remove('oculto');
  if (!dtDatos) { $('#dt-contenido').classList.add('oculto'); $('#dt-apagada').classList.add('oculto'); }
}
function dtFila(izq, der) {
  const f = nuevo('div', 'fila');
  f.appendChild(nuevo('span', '', izq));
  f.appendChild(nuevo('b', '', der));
  return f;
}
function pintarDieta(d) {
  dtDatos = d;
  $('#dt-aviso').classList.add('oculto');
  const apagada = d.activa === false;   // 26-12: la dieta viene ENCENDIDA por defecto; solo se apaga si el PC dice activa:false
  $('#dt-apagada').classList.toggle('oculto', !apagada);
  $('#dt-contenido').classList.toggle('oculto', apagada);
  $('#dt-hora').textContent = 'Leído a las ' + dtHoraAhora();
  if (apagada) { $('#dt-apagada-txt').textContent = String(d.mensaje || DT_APAGADA); return; }
  const h = d.hoy || {};
  const meta = Number(h.meta) > 0 ? Number(h.meta) : 0, kcal = Number(h.kcal) || 0;
  // hoy
  $('#dt-kcal').textContent = dtNum(kcal) + ' kcal';
  $('#dt-meta').textContent = meta ? 'de ' + dtNum(meta) + ' kcal' : 'sin meta todavía';
  const barra = $('#dt-barra');
  barra.style.width = (meta ? Math.max(0, Math.min(100, Math.round(100 * kcal / meta))) : 0) + '%';
  barra.className = meta && kcal > meta ? 'pasado' : '';
  let resto = '';
  if (meta) resto = kcal <= meta ? 'Te quedan ' + dtNum(meta - kcal) + ' kcal.' : 'Te pasaste por ' + dtNum(kcal - meta) + ' kcal.';
  if (Number(h.bebidas_kcal) > 0) resto += ' (Incluye ' + dtNum(h.bebidas_kcal) + ' kcal de bebidas que vio la cámara.)';
  if (h.libre) resto += ' Hoy es día libre.';
  $('#dt-resto').textContent = resto.trim();
  const pf = d.perfil || {};
  $('#dt-perfil').textContent = pf.listo ? '' : String(pf.texto || '');
  $('#dt-perfil').classList.toggle('oculto', !!pf.listo || !pf.texto);
  // comidas de hoy
  const cs = $('#dt-comidas');
  cs.innerHTML = '';
  const comidas = Array.isArray(h.comidas) ? h.comidas : [];
  if (!comidas.length) cs.appendChild(nuevo('p', 'nota', 'Hoy no hay nada anotado.'));
  else {
    cs.appendChild(nuevo('div', 'subt', 'Anotado hoy'));
    comidas.forEach(x => cs.appendChild(dtFila((x.hora ? x.hora + ' · ' : '') + String(x.txt || ''), dtNum(x.kcal) + ' kcal')));
  }
  // últimos 7 días
  const sm = $('#dt-semana');
  sm.innerHTML = '';
  const dias = Array.isArray(d.semana) ? d.semana : [];
  const tope = Math.max(meta, ...dias.map(x => Number(x.kcal) || 0), 1);
  dias.forEach(x => {
    const f = nuevo('div', 'dt-dia' + (x.fecha === d.fecha ? ' hoy' : ''));
    f.appendChild(nuevo('span', 'dt-dnom', String(x.dia || '').slice(0, 3)));
    const b = nuevo('div', 'dt-dbarra');
    const i = nuevo('i', meta && Number(x.kcal) > meta * 1.05 ? 'pasado' : '');
    i.style.width = Math.round(100 * (Number(x.kcal) || 0) / tope) + '%';
    b.appendChild(i);
    f.appendChild(b);
    f.appendChild(nuevo('b', '', x.anotado ? dtNum(x.kcal) : '—'));
    sm.appendChild(f);
  });
  // plan guardado (aquí no se arma: eso se le pide a Claudia)
  const pl = $('#dt-plan');
  pl.innerHTML = '';
  const plan = d.plan;
  if (!plan || !Array.isArray(plan.dias) || !plan.dias.length) {
    pl.appendChild(nuevo('p', 'nota', 'Todavía no hay plan. Dile a Claudia: “hazme el plan de comidas de la semana”.'));
  } else {
    pl.appendChild(nuevo('p', 'nota', '~' + dtNum(plan.meta) + ' kcal por día' + (plan.creado ? ' · armado el ' + dtFecha(plan.creado) : '') + '.'));
    if (plan.viejo) pl.appendChild(nuevo('p', 'dt-viejo', 'Tu meta cambió: pídele a Claudia un plan nuevo (“hazme el plan de comidas de la semana”).'));
    plan.dias.forEach(x => {
      const det = nuevo('details', 'dt-pdia' + (x.hoy ? ' hoy' : ''));
      if (x.hoy) det.open = true;
      det.appendChild(nuevo('summary', '', String(x.dia || '').replace(/^./, c => c.toUpperCase()) + (x.hoy ? ' (hoy)' : '') + ' · ~' + dtNum(x.kcal) + ' kcal'));
      (Array.isArray(x.comidas) ? x.comidas : []).forEach(cm => {
        const c = nuevo('div', 'dt-pcomida');
        c.appendChild(nuevo('b', '', String(cm.tipo || '') + ': ' + String(cm.nombre || '') + ' (~' + dtNum(cm.kcal) + ' kcal)'));
        if (cm.detalle) c.appendChild(nuevo('small', '', String(cm.detalle)));
        det.appendChild(c);
      });
      pl.appendChild(det);
    });
    const compras = Array.isArray(plan.compras) ? plan.compras : [];
    if (compras.length) {
      const det = nuevo('details', 'dt-pdia');
      det.appendChild(nuevo('summary', '', '🛒 Lista de compras de la semana'));
      compras.forEach(x => det.appendChild(dtFila(String(x.n || ''), dtNum(x.g) + ' g')));
      pl.appendChild(det);
    }
  }
  // peso
  const pz = $('#dt-peso');
  pz.innerHTML = '';
  const p = d.peso || {};
  if (p.actual == null) pz.appendChild(nuevo('p', 'nota', 'Todavía no tengo tu peso.'));
  else {
    pz.appendChild(dtFila('Ahora', dtKg(p.actual) + ' kg' + (p.fecha ? ' (' + dtFecha(p.fecha) + ')' : '')));
    if (p.meta_kg != null) pz.appendChild(dtFila('Meta', dtKg(p.meta_kg) + ' kg'));
    if (p.bajado != null) pz.appendChild(dtFila((Number(p.bajado) >= 0 ? 'Bajado' : 'Subido') + ' desde el ' + (p.desde || 'inicio'), dtKg(Math.abs(Number(p.bajado))) + ' kg'));
    if (Number(p.bajada_sem) > 0) pz.appendChild(dtFila('Si cumples la meta', '~' + String(Math.round(Number(p.bajada_sem) * 100) / 100).replace('.', ',') + ' kg por semana'));
    if (p.semanas) pz.appendChild(dtFila('Llegarías en', 'unas ' + p.semanas + ' semanas'));
    const hist = Array.isArray(p.historial) ? p.historial.slice(-6).reverse() : [];
    if (hist.length > 1) {
      pz.appendChild(nuevo('div', 'subt', 'Últimos pesajes'));
      hist.forEach(x => pz.appendChild(dtFila(dtFecha(x.fecha), dtKg(x.kg) + ' kg')));
    }
  }
  $('#dt-aviso-pro').textContent = String(d.aviso || '');
}
async function anotarDieta() {
  if (dtAnotando) return null;
  const inp = $('#dt-texto');
  const t = String(inp.value || '').replace(/\s+/g, ' ').trim();
  if (!t) { $('#dt-dijo').textContent = 'Escribe qué comiste, por ejemplo “arroz con pollo”.'; return null; }
  if (t.length > DT_MAX) { $('#dt-dijo').textContent = 'Es muy largo: escríbelo más corto (máximo ' + DT_MAX + ' letras).'; return null; }
  dtAnotando = true;
  $('#dt-anotar').disabled = true;
  $('#dt-dijo').textContent = 'Anotando…';
  let r;
  try { r = await pedir('POST', '/dieta/anotar', { texto: t }); } finally { dtAnotando = false; $('#dt-anotar').disabled = false; }
  if (r.ok && r.datos && typeof r.datos === 'object') {
    $('#dt-dijo').textContent = String(r.datos.dijo || 'Listo.');
    if (r.datos.ok) { inp.value = ''; N.vibrarCorto(); }
    if (r.datos.datos && typeof r.datos.datos === 'object') pintarDieta(r.datos.datos);
  } else if (r.codigo === 409) {
    $('#dt-dijo').textContent = '';
    pintarDieta({ activa: false, mensaje: (r.datos && r.datos.error) || DT_APAGADA });
  } else $('#dt-dijo').textContent = r.codigo === 404 ? 'Reinicia Claudia para anotar desde aquí.' : errorDe(r);
  return r;
}
// dieta: botones (1.36)
$('#dt-anotar').onclick = () => { N.vibrarCorto(); anotarDieta(); };
$('#dt-texto').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); anotarDieta(); } });
$('#dt-recargar').onclick = () => { N.vibrarCorto(); cargarDieta(); };

// ---------------------------------------------------------------- archivos (1.38, 09-12)
// GET /archivos = lista de Descargas\Para el celular del PC + si hace falta huella (fuera de casa). "Mandar al PC" abre
// el selector de Android (Puente.archivosElegir) y Java sube cada archivo firmado (POST /archivos/subir); "Bajar" =
// Puente.archivosBajar (GET /archivos/bajar -> Descargas del teléfono). Fuera de casa: POST /archivos/permiso devuelve
// un desafío de huella (el mismo de desafioHuella) que vale 10 min. El avance llega por alNativo('archivos').
let arDatos = null, arPidiendo = false, arOcupado = false;
function arTam(b) {
  b = Number(b) || 0;
  if (b < 1024 * 1024) return Math.max(1, Math.round(b / 1024)) + ' KB';
  return (Math.round(b / 1024 / 1024 * 10) / 10).toString().replace('.', ',') + ' MB';
}
function arAviso(t) { const a = $('#ar-aviso'); a.textContent = t || ''; a.classList.toggle('oculto', !t); }
async function cargarArchivos() {
  if (arPidiendo) return;
  arPidiendo = true;
  let r;
  try { r = await pedir('GET', '/archivos'); } finally { arPidiendo = false; }
  if (!r.ok) {
    arAviso(r.codigo === 404 ? 'Reinicia Claudia para pasar archivos.' : r.codigo === -1 ? 'Conéctate al PC para pasar archivos.' : errorDe(r));
    return;
  }
  arDatos = r.datos || {};
  arAviso(arDatos.activo ? '' : 'Pasar archivos está apagado en el PC.');
  pintarArchivos();
}
function pintarArchivos() {
  const caja = $('#ar-lista');
  caja.textContent = '';
  const lista = (arDatos && arDatos.lista) || [];
  if (!lista.length) {
    const p = document.createElement('p');
    p.className = 'nota';
    p.textContent = 'No hay nada en "Para el celular". Deja ahí en el PC lo que quieras pasar.';
    caja.appendChild(p);
    return;
  }
  lista.forEach(f => {
    const fila = document.createElement('div');
    fila.className = 'agregar';
    const t = document.createElement('span');
    t.style.flex = '1';
    t.style.overflowWrap = 'anywhere';
    t.textContent = (f.tipo === 'foto' ? '🖼️ ' : f.tipo === 'video' ? '🎬 ' : '📄 ') + f.nombre + ' · ' + arTam(f.tam);
    const b = document.createElement('button');
    b.className = 'btn';
    b.textContent = '📥 Bajar';
    b.onclick = () => { N.vibrarCorto(); bajarArchivo(f.nombre); };
    fila.appendChild(t);
    fila.appendChild(b);
    caja.appendChild(fila);
  });
}
async function permisoArchivos() {           // true si se puede mandar/bajar ahora (fuera de casa: huella)
  const r = await pedir('POST', '/archivos/permiso', {});
  if (!r.ok) { arAviso(r.codigo === 404 ? 'Reinicia Claudia para pasar archivos.' : errorDe(r)); return false; }
  if (r.datos.estado !== 'huella' || !r.datos.desafio) return true;
  await desafioHuella(r.datos.desafio);
  for (let i = 0; i < 12; i++) {
    const e = await pedir('GET', '/archivos');
    if (e.ok && e.datos.permiso) { arDatos = e.datos; return true; }
    await new Promise(res => setTimeout(res, 500));
  }
  toast('No se confirmó la huella: no se pasó nada.', 4000);
  return false;
}
async function mandarArchivos() {
  if (arOcupado) return;
  if (!N.archivosElegir) { toast('Actualiza la app para pasar archivos.', 4000); return; }
  arOcupado = true;
  $('#ar-mandar').disabled = true;
  if (!(await permisoArchivos())) { arOcupado = false; $('#ar-mandar').disabled = false; return; }
  N.archivosElegir(Number((arDatos && arDatos.max_mb) || 200));
}
async function bajarArchivo(nombre) {
  if (!N.archivosBajar) { toast('Actualiza la app para pasar archivos.', 4000); return; }
  if (!(await permisoArchivos())) return;
  N.archivosBajar(nombre, Number((arDatos && arDatos.max_mb) || 200));
}
const manejarArchivos = d => {
  const est = $('#ar-estado');
  const cuenta = d.n > 1 ? ' (' + d.i + ' de ' + d.n + ')' : '';
  if (d.fase === 'subiendo') est.textContent = '⏳ Mandando ' + d.nombre + cuenta + '…';
  else if (d.fase === 'subido') est.textContent = '✔ Llegó al PC: ' + d.nombre + cuenta;
  else if (d.fase === 'error') { est.textContent = '✖ ' + (d.nombre ? d.nombre + ': ' : '') + d.error; toast(d.error, 4500); }
  else if (d.fase === 'fin' || d.fase === 'nada') {
    arOcupado = false;
    $('#ar-mandar').disabled = false;
    if (d.fase === 'fin') { est.textContent = '✔ Listo: ' + d.i + ' de ' + d.n + ' llegaron al PC (Descargas\\Del celular).'; toast('Listo: ' + d.i + ' de ' + d.n + ' enviados', 3000); }
    else est.textContent = '';
  }
  else if (d.fase === 'bajando') toast('⏳ Bajando ' + d.nombre + '…', 2500);
  else if (d.fase === 'bajado') { toast('✔ ' + d.nombre + ' quedó en Descargas del teléfono', 4000); sistema('📥 ' + d.nombre + ' quedó en Descargas del teléfono.'); }
  else if (d.fase === 'error_bajar') toast('✖ ' + d.nombre + ': ' + d.error, 5000);
};
$('#ar-mandar').onclick = () => { N.vibrarCorto(); mandarArchivos(); };
$('#ar-recargar').onclick = () => { N.vibrarCorto(); cargarArchivos(); };

// ---------------------------------------------------------------- calendario (1.14, 19-11)
// GET /calendario?desde=&hasta= (plan de la semana armado en el PC, 0 tokens): reuniones del Google Calendar (solo
// lectura), entregas con días que faltan, tareas sugeridas por día y bloque, pendientes de información. Vista semana
// (por defecto) y mes; deslizar = semana/mes anterior o siguiente; tocar = detalle; casilla = POST /semana/tarea.
const CAL_COLORES = ['#e8618c', '#39c5bb', '#f2b84b', '#7aa2f7', '#b48ead', '#8fc97a', '#f28b54', '#5fb3d9'];
const CAL_MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'];
const CAL_DIAS = ['Domingo', 'Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado'];
const CAL_CACHE = 'cal_cache', CAL_FRESCO_MS = 60000;
const URG_TXT = { vencida: 'Vencida', alta: 'Urgente', media: 'Esta semana', baja: 'Con tiempo' };
let calVista = 'semana', calRef = null, calDatos = null, calClave = '', calPidiendo = 0, calDiaSel = '', calDetalle = null, calSaltar = '';
const calMem = {};
// 1.17 (21-11, "queda muy básica en relación a la de PC"): vista Día con horas, filtros por tipo y por proyecto
// (localStorage cal_tipos / cal_proy_off, como el PC), "Proyectos" con todos los de su Slack, su color, próxima entrega
// y equipo 👥 (a quién pedirle qué), reuniones con su proyecto y "De qué se va a hablar" (GET /calendario/reunion,
// 0 tokens) + "Preparar con más detalle" (POST /calendario/reunion/detalle: 1 Haiku con el tope del PC), entregas
// agrupadas y "Mover a otro día" para las sugerencias de Claudia. Todo con textContent (lo del Calendar es dato no confiable).
const CAL_HORA_PX = 54, CAL_TIPOS = [['reunion', 'Reuniones (Google Calendar)', '#7aa2f7'], ['entrega', 'Entregas', '#e8618c'],
  ['pendiente', 'Pedir / esperar de otros', '#f0b429']];
const calResumenes = {};
let calDiaVisto = '';
function calLeerLs(k, d) { try { const v = JSON.parse(localStorage.getItem(k)); return v === null || v === undefined ? d : v; } catch (e) { return d; } }
function calPonerLs(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { } }
function calTipos() { const t = calLeerLs('cal_tipos', {}); return t && typeof t === 'object' ? t : {}; }
function calProyOff() { const v = calLeerLs('cal_proy_off', []); return new Set(Array.isArray(v) ? v.map(String) : []); }
function calVisible(x) {
  if (!x) return false;
  if (x.tipo === 'tarea') return calSugOn() && !(x.proyecto && calProyOff().has(String(x.proyecto)));
  const t = calTipos()[x.tipo === 'todo_dia' || !x.tipo ? 'reunion' : x.tipo];
  if (t === false) return false;
  if (x.proyecto && x.tipo !== 'reunion' && calProyOff().has(String(x.proyecto))) return false;
  return true;
}
function calFiltrosActivos() {
  const t = calTipos();
  return CAL_TIPOS.filter(([k]) => t[k] === false).length + calProyOff().size + (calSugOn() ? 0 : 1);
}
function calMinDe(h) { const m = /^(\d{1,2}):(\d{2})/.exec(h || ''); return m ? Number(m[1]) * 60 + Number(m[2]) : null; }
function calIso(d) { return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); }
function calDe(s) { const p = String(s || '').split('-').map(Number); return new Date(p[0], (p[1] || 1) - 1, p[2] || 1); }
function calMas(d, n) { const x = new Date(d.getFullYear(), d.getMonth(), d.getDate()); x.setDate(x.getDate() + n); return x; }
function calLunes(d) { return calMas(d, -((d.getDay() + 6) % 7)); }
function calHoy() { const d = new Date(); return new Date(d.getFullYear(), d.getMonth(), d.getDate()); }
function calColor(i) { return CAL_COLORES[(Number(i) >= 0 ? Number(i) : 1) % CAL_COLORES.length]; }
function calEtiquetaPend(x) { return (x.por_pedir ? 'Pedir a ' : 'Esperas de ') + (x.persona || 'alguien'); }
// 1.16 (19-11): "Mostrar sugerencias de Claudia" (encendido por defecto; se recuerda en el celular)
function calSugOn() { try { return localStorage.getItem('cal_sugerencias') !== '0'; } catch (e) { return true; } }
function calPaso(s, fecha, texto) {
  const l = nuevo('label', 'cal-paso' + (s.hecha ? ' hecha' : ''));
  const i = document.createElement('input');
  i.type = 'checkbox';
  i.checked = !!s.hecha;
  i.onchange = async () => {
    const r = await pedir('POST', '/semana/tarea', { id: s.id, hecha: i.checked, fecha: fecha || '' });
    if (!r.ok) { i.checked = !i.checked; toast(r.codigo === -1 ? 'Sin conexión: no pude guardarlo en el PC.' : errorDe(r)); return; }
    s.hecha = i.checked;
    l.classList.toggle('hecha', i.checked);
    toast(i.checked ? '✓ Listo' : 'Quedó pendiente otra vez');
    Object.keys(calMem).forEach(k => { calMem[k].t = 0; });
    cargarCalendario(true);
  };
  l.appendChild(i);
  l.appendChild(nuevo('span', '', texto));
  return l;
}
function calRango() {
  if (!calRef) calRef = calHoy();
  if (calVista === 'mes') {
    const ini = calLunes(new Date(calRef.getFullYear(), calRef.getMonth(), 1));
    return [calIso(ini), calIso(calMas(ini, 41))];
  }
  const l = calLunes(calRef);              // semana y día (1.17): se pide la semana entera (pasar de día no vuelve a pedir)
  return [calIso(l), calIso(calMas(l, 6))];
}
function calLeerCache(clave) {
  try { const v = JSON.parse(localStorage.getItem(CAL_CACHE) || '{}'); return v && v[clave] ? v[clave] : null; } catch (e) { return null; }
}
function calGuardarCache(clave, datos) {
  try {
    let v = JSON.parse(localStorage.getItem(CAL_CACHE) || '{}');
    if (!v || typeof v !== 'object' || Array.isArray(v)) v = {};
    v[clave] = datos;
    const k = Object.keys(v);
    k.slice(0, Math.max(0, k.length - 6)).forEach(x => delete v[x]);   // las 6 últimas vistas
    localStorage.setItem(CAL_CACHE, JSON.stringify(v));
  } catch (e) { /* sin espacio: no pasa nada */ }
}
function abrirCalendario() { if (!calRef) calRef = calHoy(); calSaltar = calRango()[0]; calDiaVisto = ''; cargarCalendario(false); }
async function cargarCalendario(forzar) {
  const [d, h] = calRango();
  const clave = d + '_' + h;
  if (clave !== calClave) calSaltar = d;      // semana nueva: se baja hasta hoy (si está) o arriba
  const m = calMem[clave];
  if (!forzar && m && Date.now() - m.t < CAL_FRESCO_MS) { calDatos = m.datos; calClave = clave; pintarCalendario(); return true; }
  const yo = ++calPidiendo;
  if (m || calLeerCache(clave)) { calDatos = (m && m.datos) || calLeerCache(clave); calClave = clave; pintarCalendario(); }
  else if (calClave !== clave) { const c = $('#c-cuerpo'); c.innerHTML = ''; c.appendChild(nuevo('p', 'nota', 'Cargando…')); pintarCabCal(d, h, null); }
  $('#c-recargar').classList.add('ocupado');
  const r = await pedir('GET', '/calendario?desde=' + d + '&hasta=' + h + (forzar ? '&forzar=1' : ''));
  if (yo !== calPidiendo) return false;                     // ya se movió a otra semana
  $('#c-recargar').classList.remove('ocupado');
  if (!r.ok || !r.datos || !Array.isArray(r.datos.dias)) {
    const msg = r.codigo === 404 ? 'El PC tiene una versión antigua de Claudia: reinícialo para ver el calendario.'
      : r.codigo === -1 ? 'Sin conexión con el PC.' : errorDe(r);
    const g = (m && m.datos) || calLeerCache(clave);
    if (g) { calDatos = g; calClave = clave; pintarCalendario(msg + ' Te muestro lo último guardado.'); }
    else { calDatos = null; calClave = clave; const c = $('#c-cuerpo'); c.innerHTML = ''; c.appendChild(nuevo('p', 'nota', msg)); }
    return false;
  }
  calMem[clave] = { datos: r.datos, t: Date.now() };
  calGuardarCache(clave, r.datos);
  calDatos = r.datos; calClave = clave;
  pintarCalendario();
  return true;
}
function pintarCabCal(d, h, datos) {
  const a = calDe(d), b = calDe(h);
  if (calVista === 'mes') {
    const t = calRef || a;
    $('#c-titulo').textContent = CAL_MESES[t.getMonth()].replace(/^./, c => c.toUpperCase()) + ' ' + t.getFullYear();
  } else if (calVista === 'dia') {                          // 1.17
    const t = calRef || a;
    $('#c-titulo').textContent = CAL_DIAS[t.getDay()].slice(0, 3) + ' ' + t.getDate() + ' ' + CAL_MESES[t.getMonth()].slice(0, 3);
  } else {
    $('#c-titulo').textContent = a.getMonth() === b.getMonth()
      ? a.getDate() + ' – ' + b.getDate() + ' ' + CAL_MESES[b.getMonth()].slice(0, 3)
      : a.getDate() + ' ' + CAL_MESES[a.getMonth()].slice(0, 3) + ' – ' + b.getDate() + ' ' + CAL_MESES[b.getMonth()].slice(0, 3);
  }
  const r = datos && datos.resumen;
  $('#c-sub').textContent = r ? [r.reuniones + ' reuniones', r.entregas + ' entregas',
    r.tareas + ' tareas' + (r.hechas ? ' (' + r.hechas + ' hechas)' : ''), r.pendientes ? r.pendientes + ' de otros' : ''].filter(Boolean).join(' · ')
    : 'Tu semana de trabajo';
}
function pintarCalendario(aviso) {
  const d = calDatos;
  if (!d) return;
  pintarCabCal(d.desde, d.hasta, d);
  $$('[data-cvista]').forEach(b => b.classList.toggle('activo', b.dataset.cvista === calVista));
  const av = [aviso].concat(Array.isArray(d.avisos) ? d.avisos : []).filter(Boolean).join(' ');
  $('#c-aviso').textContent = av;
  $('#c-aviso').classList.toggle('oculto', !av);
  const c = $('#c-cuerpo');
  c.innerHTML = '';
  if (calVista === 'mes') pintarMesCal(c, d); else if (calVista === 'dia') pintarDiaCal(c, d); else pintarSemanaCal(c, d);
  const pb = $('#c-proyectos');                               // 1.17: cuántos filtros hay puestos
  if (pb) { const n = calFiltrosActivos(); pb.textContent = '🎨 Proyectos' + (n ? ' · ' + n + ' oculto' + (n === 1 ? '' : 's') : ''); pb.classList.toggle('activo', !!n); }
  if (calDetalle && calDetalle.tipo === '_proyectos') abrirProyectosCal();
  $('#c-hora').textContent = d.generado ? 'Armado en el PC a las ' + String(d.generado).slice(11, 16) + (d.fuente_tareas ? ' · tareas del informe ' + d.fuente_tareas : '') : '';
}
function calItem(cls, color, onTap) {
  const e = nuevo('div', 'cal-it ' + cls);
  if (color) e.style.setProperty('--c', color);
  if (onTap) e.onclick = ev => { if (ev.target && ev.target.tagName === 'INPUT') return; onTap(); };
  return e;
}
function calCasilla(it, titulo) {
  const l = nuevo('label', 'cal-cas');
  const i = document.createElement('input');
  i.type = 'checkbox';
  i.checked = !!it.hecha;
  i.setAttribute('aria-label', titulo);
  i.onchange = () => marcarCal(it, i.checked);
  l.appendChild(i);
  l.onclick = ev => ev.stopPropagation();
  return l;
}
// 1.17: reunión con el color y el nombre de su proyecto (como el borde de color del PC)
function itemReunionCal(x) {
  const e = calItem('reu' + (x.proyecto ? ' cp' : ''), x.proyecto ? calColor(x.color) : '', () => detalleCal(x));
  e.appendChild(nuevo('b', 'cal-h', x.hora || '—'));
  const cu = nuevo('div', 'cal-cu');
  cu.appendChild(nuevo('div', 'cal-tx', x.titulo));
  const pr = x.proyecto ? '● ' + (x.proyecto_corto || x.proyecto) : (x.proyecto_dudas || []).length ? '¿' + x.proyecto_dudas.join(' o ') + '?'
    : x.grupo ? '○ ' + x.grupo : '';   // 21-11: reuniones sin proyecto con su grupo
  if (pr || x.hora_fin) cu.appendChild(nuevo('div', 'cal-pr', [x.hora_fin ? 'hasta ' + x.hora_fin : '', pr].filter(Boolean).join(' · ')));
  e.appendChild(cu);
  if (x.importante) e.appendChild(nuevo('span', 'cal-chip imp', '★'));
  return e;
}
function diaCal(dd) {
  const f = calDe(dd.fecha);
  const card = nuevo('div', 'cal-dia' + (dd.hoy ? ' hoy' : '') + (dd.feriado ? ' feriado' : '') + (dd.pasado ? ' pasado' : ''));
  card.dataset.fecha = dd.fecha;
  const cab = nuevo('div', 'cal-dia-cab');
  cab.appendChild(nuevo('b', '', CAL_DIAS[f.getDay()] + ' ' + f.getDate()));
  if (dd.hoy) cab.appendChild(nuevo('span', 'cal-chip hoy', 'Hoy'));
  if (dd.feriado) cab.appendChild(nuevo('span', 'cal-chip fer', 'Feriado'));
  card.appendChild(cab);
  (dd.todo_dia || []).filter(calVisible).forEach(x => { const e = calItem('td', '', null); e.textContent = '☀ ' + x.titulo; card.appendChild(e); });
  (dd.entregas || []).filter(calVisible).forEach(x => {
    const e = calItem('ent u-' + x.urgencia, calColor(x.color), () => detalleCal(x));
    const t = nuevo('div', 'cal-l1');
    t.appendChild(nuevo('span', 'cal-pr', 'ENTREGA · ' + (x.proyecto_corto || x.proyecto)));
    t.appendChild(nuevo('span', 'cal-urg u-' + x.urgencia, x.cuando || URG_TXT[x.urgencia] || ''));
    e.appendChild(t);
    e.appendChild(nuevo('div', 'cal-tx', x.entregable));
    card.appendChild(e);
  });
  ['manana', 'tarde'].forEach(b => {
    const rs = (dd.reuniones || []).filter(x => x.bloque === b && calVisible(x)), ts = (dd.tareas || []).filter(x => x.bloque === b && calVisible(x));
    if (!rs.length && !ts.length) return;
    const blo = (dd.bloques || {})[b] || {};
    const libre = Number(blo.libre_min) || 0;
    card.appendChild(nuevo('div', 'cal-blo', (b === 'manana' ? 'Mañana' : 'Tarde') + (blo.desde ? ' ' + blo.desde + '–' + blo.hasta : '')
      + (blo.lleno ? ' · muy lleno' : libre >= 60 ? ' · libre ' + duracion(libre * 60) : '')));
    rs.forEach(x => card.appendChild(itemReunionCal(x)));
    ts.forEach(x => {
      const e = calItem('tar chica' + (x.hecha ? ' hecha' : ''), calColor(x.color), () => detalleCal(x));
      e.appendChild(calCasilla(x, 'Marcar tarea como hecha'));
      const cuerpo = nuevo('div', 'cal-cu');
      const tx = nuevo('div', 'cal-tx', x.texto);
      if (Number(x.pasos) > 1) tx.appendChild(nuevo('span', 'cal-np', (x.pasos_hechos ? x.pasos_hechos + '/' : '') + x.pasos + ' pasos'));   // 1.16
      cuerpo.appendChild(tx);
      cuerpo.appendChild(nuevo('div', 'cal-pr', (x.proyecto_corto || x.proyecto) + (x.para && x.para !== 'solo tú' ? ' · ' + x.para : '')));
      e.appendChild(cuerpo);
      card.appendChild(e);
    });
  });
  (dd.pendientes || []).filter(calVisible).forEach(x => {
    const e = calItem('pen' + (x.hecha ? ' hecha' : '') + (x.atrasado ? ' atr' : ''), '', () => detalleCal(x));
    e.appendChild(calCasilla(x, x.por_pedir ? 'Marcar como pedido' : 'Marcar como recibido'));
    const cuerpo = nuevo('div', 'cal-cu');
    cuerpo.appendChild(nuevo('div', 'cal-tx', x.grupo && x.titulo ? x.titulo : calEtiquetaPend(x) + ': ' + x.texto));   // 1.16: "Pedir a X (2 proyectos, 3 cosas)"
    const lo = x.esperado ? (x.grupo ? 'lo primero para el ' : 'lo necesitas el ') + calDe(x.esperado).getDate() + '/' + (calDe(x.esperado).getMonth() + 1) : '';
    if (x.proyecto || lo) cuerpo.appendChild(nuevo('div', 'cal-pr', [x.proyecto, lo, x.atrasado ? 'atrasado' : ''].filter(Boolean).join(' · ')));
    e.appendChild(cuerpo);
    card.appendChild(e);
  });
  if (dd.vacio) card.appendChild(nuevo('div', 'cal-libre', dd.habil ? 'Libre: sin reuniones ni tareas.' : 'Libre'));
  return card;
}
function pintarSemanaCal(c, d) {
  const dias = (d.dias || []).filter(x => x.mostrar !== false);
  if (!dias.length) c.appendChild(nuevo('p', 'nota', 'No hay días para mostrar.'));
  dias.forEach(dd => c.appendChild(diaCal(dd)));
  const prox = (Array.isArray(d.proximas) ? d.proximas : []).filter(x => calVisible(Object.assign({ tipo: 'entrega' }, x)));
  if (prox.length) {
    const t = nuevo('div', 'tarjeta');
    t.appendChild(nuevo('h2', '', 'Después'));
    prox.forEach(x => {
      const e = calItem('ent u-' + x.urgencia, calColor(x.color), () => detalleCal(x));
      const f = calDe(x.fecha);
      const l = nuevo('div', 'cal-l1');
      l.appendChild(nuevo('span', 'cal-pr', CAL_DIAS[f.getDay()].slice(0, 3) + ' ' + f.getDate() + '/' + (f.getMonth() + 1) + ' · ' + (x.proyecto_corto || x.proyecto)));
      e.appendChild(l);
      e.appendChild(nuevo('div', 'cal-tx', x.entregable));
      t.appendChild(e);
    });
    c.appendChild(t);
  }
  const hs = d.horas_semana_pasada;
  if (hs && hs.trabajo_h) {
    const t = nuevo('div', 'tarjeta');
    t.appendChild(nuevo('h2', '', 'Semana pasada'));
    t.appendChild(nuevo('p', 'nota', String(hs.trabajo_h).replace('.', ',') + ' h de trabajo · ' + String(hs.extra_h).replace('.', ',') + ' h extra'));
    (hs.proyectos || []).slice(0, 8).forEach(p => {
      const f = nuevo('div', 'fila cal-hp');
      const n = nuevo('span', '', p.proyecto);
      n.style.setProperty('--c', calColor(p.color));
      f.appendChild(n);
      f.appendChild(nuevo('b', '', String(p.horas).replace('.', ',') + ' h'));
      t.appendChild(f);
    });
    c.appendChild(t);
  }
  const hoy = c.querySelector('.cal-dia.hoy');
  if (calSaltar === d.desde) {                // recién abierta esta semana: hasta hoy (bajo la cabecera fija)
    calSaltar = '';
    const pan = $('#p-calendario');
    if (hoy) setTimeout(() => { pan.scrollTop = Math.max(0, hoy.offsetTop - $('#c-fijo').offsetHeight - 6); }, 30);
    else pan.scrollTop = 0;
  }
}
function pintarMesCal(c, d) {
  const ref = calRef || calHoy();
  const g = nuevo('div', 'cal-mes');
  ['L', 'M', 'M', 'J', 'V', 'S', 'D'].forEach(x => g.appendChild(nuevo('div', 'cal-mes-dia', x)));
  const dias = d.dias || [];
  if (!calDiaSel || !dias.some(x => x.fecha === calDiaSel)) {
    const h = dias.find(x => x.hoy && calDe(x.fecha).getMonth() === ref.getMonth());
    calDiaSel = h ? h.fecha : (dias.find(x => calDe(x.fecha).getMonth() === ref.getMonth()) || dias[0] || {}).fecha || '';
  }
  dias.forEach(dd => {
    const f = calDe(dd.fecha);
    const cel = nuevo('button', 'cal-cel' + (f.getMonth() !== ref.getMonth() ? ' fuera' : '') + (dd.hoy ? ' hoy' : '')
      + (dd.feriado ? ' feriado' : '') + (dd.fecha === calDiaSel ? ' sel' : ''));
    cel.type = 'button';
    cel.appendChild(nuevo('span', 'cal-num', String(f.getDate())));
    const marcas = nuevo('div', 'cal-marcas');
    (dd.entregas || []).filter(calVisible).slice(0, 2).forEach(x => { const m = nuevo('i', 'cal-m ent', (x.proyecto_corto || '').slice(0, 10)); m.style.setProperty('--c', calColor(x.color)); marcas.appendChild(m); });
    const nr = (dd.reuniones || []).filter(calVisible).length;
    if (nr) marcas.appendChild(nuevo('i', 'cal-m reu', nr + ' reu'));
    const tp = (dd.tareas || []).filter(x => !x.hecha && calVisible(x)).length;
    if (tp) marcas.appendChild(nuevo('i', 'cal-m tar', tp + ' tar'));
    if ((dd.pendientes || []).some(x => !x.hecha && calVisible(x))) marcas.appendChild(nuevo('i', 'cal-m pen', 'espera'));
    cel.appendChild(marcas);
    cel.onclick = () => { N.vibrarCorto(); calDiaSel = dd.fecha; pintarCalendario(); };
    g.appendChild(cel);
  });
  c.appendChild(g);
  const sel = dias.find(x => x.fecha === calDiaSel);
  if (sel) {
    c.appendChild(diaCal(sel));
    const vd = nuevo('button', 'btn cal-verdia', '🕘 Ver este día con sus horas');   // 1.17
    vd.onclick = () => { N.vibrarCorto(); calRef = calDe(sel.fecha); calVista = 'dia'; cargarCalendario(false); };
    c.appendChild(vd);
  }
}
// ---------------------------------------------------------------- 1.17 (21-11): vista Día con horas (como el PC)
// Tira de 7 días para saltar, "Todo el día" (entregas, eventos de día completo, pedir/esperar), rejilla de horas 7-21 (o
// más si hay reuniones fuera) con la jornada sombreada, reuniones en su hora real (carriles si se topan, borde del color
// del proyecto), sugerencias de Claudia como bloque chico de 30 min en el primer hueco libre de su bloque y la línea roja
// de la hora actual. Tocar = detalle. Deslizar = día anterior/siguiente.
function pintarDiaCal(c, d) {
  const dias = d.dias || [];
  if (!calRef) calRef = calHoy();
  const f0 = calIso(calRef);
  const tira = nuevo('div', 'cal-tira');
  dias.forEach(x => {
    const f = calDe(x.fecha);
    const b = nuevo('button', 'cal-td' + (x.fecha === f0 ? ' sel' : '') + (x.hoy ? ' hoy' : '') + (x.feriado ? ' fer' : ''));
    b.type = 'button';
    b.appendChild(nuevo('span', 'n', CAL_DIAS[f.getDay()].slice(0, 2)));
    b.appendChild(nuevo('b', '', String(f.getDate())));
    const hay = (x.entregas || []).filter(calVisible).length + (x.reuniones || []).filter(calVisible).length;
    if (hay) b.appendChild(nuevo('i', '', ''));
    b.onclick = () => { N.vibrarCorto(); calRef = f; pintarCalendario(); };
    tira.appendChild(b);
  });
  c.appendChild(tira);
  const dd = dias.find(x => x.fecha === f0);
  if (!dd) { c.appendChild(nuevo('p', 'nota', 'No tengo ese día cargado.')); return; }
  const card = nuevo('div', 'cal-dia cal-diav' + (dd.hoy ? ' hoy' : '') + (dd.feriado ? ' feriado' : ''));
  card.dataset.fecha = dd.fecha;
  const cab = nuevo('div', 'cal-dia-cab');
  cab.appendChild(nuevo('b', '', fechaLarga(dd.fecha)));
  if (dd.hoy) cab.appendChild(nuevo('span', 'cal-chip hoy', 'Hoy'));
  if (dd.feriado) cab.appendChild(nuevo('span', 'cal-chip fer', 'Feriado'));
  card.appendChild(cab);
  // todo el día
  const arriba = [];
  (dd.todo_dia || []).filter(calVisible).forEach(x => { const e = calItem('td', '', () => detalleCal(Object.assign({ tipo: 'todo_dia' }, x))); e.textContent = '☀ ' + x.titulo; arriba.push(e); });
  (dd.entregas || []).filter(calVisible).forEach(x => {
    const e = calItem('ent u-' + x.urgencia, calColor(x.color), () => detalleCal(x));
    const t = nuevo('div', 'cal-l1');
    t.appendChild(nuevo('span', 'cal-pr', 'ENTREGA · ' + (x.proyecto_corto || x.proyecto)));
    t.appendChild(nuevo('span', 'cal-urg u-' + x.urgencia, x.cuando || URG_TXT[x.urgencia] || ''));
    e.appendChild(t);
    e.appendChild(nuevo('div', 'cal-tx', x.entregable));
    arriba.push(e);
  });
  (dd.pendientes || []).filter(calVisible).forEach(x => {
    const e = calItem('pen' + (x.hecha ? ' hecha' : '') + (x.atrasado ? ' atr' : ''), '', () => detalleCal(x));
    e.appendChild(calCasilla(x, x.por_pedir ? 'Marcar como pedido' : 'Marcar como recibido'));
    e.appendChild(nuevo('div', 'cal-tx', (x.por_pedir ? '📨 ' : '⏳ ') + (x.grupo && x.titulo ? x.titulo : calEtiquetaPend(x) + ': ' + x.texto)));
    arriba.push(e);
  });
  // rejilla de horas
  const lab = d.laboral || { manana: ['09:00', '13:00'], tarde: ['14:00', '18:00'] };
  const reus = (dd.reuniones || []).filter(calVisible).map(r => {
    const a = calMinDe(r.hora), b = calMinDe(r.hora_fin);
    return { r, a, b: a === null ? null : Math.max(a + 15, b !== null && b > a ? b : a + (Number(r.min) || 60)) };
  }).filter(o => o.a !== null).sort((p, q) => p.a - q.a || q.b - p.b);
  let h0 = 7, h1 = 21;
  reus.forEach(o => { h0 = Math.min(h0, Math.floor(o.a / 60)); h1 = Math.max(h1, Math.ceil(o.b / 60)); });
  h1 = Math.min(24, h1);
  const px = m => (m - h0 * 60) * CAL_HORA_PX / 60;
  const rej = nuevo('div', 'cal-rej');
  rej.style.height = ((h1 - h0) * CAL_HORA_PX) + 'px';
  for (let h = h0; h < h1; h++) {
    const l = nuevo('div', 'cal-hl', h === h0 ? '' : String(h).padStart(2, '0') + ':00');
    l.style.top = px(h * 60) + 'px';
    rej.appendChild(l);
  }
  if (dd.habil) [lab.manana, lab.tarde].forEach(bl => {
    const a = calMinDe((bl || [])[0]), b = calMinDe((bl || [])[1]);
    if (a === null || b === null) return;
    const z = nuevo('div', 'cal-lab'); z.style.top = px(a) + 'px'; z.style.height = (px(b) - px(a)) + 'px'; rej.appendChild(z);
  });
  const carriles = [];
  reus.forEach(o => { let k = carriles.findIndex(fin => fin <= o.a); if (k < 0) { k = carriles.length; carriles.push(0); } carriles[k] = o.b; o.k = k; });
  reus.forEach(o => { o.n = Math.max(1, ...reus.filter(p => p.a < o.b && p.b > o.a).map(p => p.k + 1)); });
  reus.forEach(o => {
    const e = nuevo('div', 'cal-ev reu' + (o.r.importante ? ' imp' : '') + (o.r.proyecto ? ' cp' : ''));
    e.style.top = px(o.a) + 'px';
    e.style.height = Math.max(22, px(o.b) - px(o.a) - 2) + 'px';
    e.style.left = 'calc(46px + ' + ((o.k / o.n) * 100) + '% - ' + (46 * o.k / o.n) + 'px)';
    e.style.width = 'calc(' + (100 / o.n) + '% - ' + (46 / o.n + 4) + 'px)';
    if (o.r.proyecto) e.style.setProperty('--c', calColor(o.r.color));
    e.appendChild(nuevo('span', 't', (o.r.importante ? '★ ' : '') + o.r.titulo));
    e.appendChild(nuevo('span', 'h', o.r.hora + (o.r.hora_fin ? ' – ' + o.r.hora_fin : '')
      + (o.r.proyecto && o.b - o.a >= 45 ? ' · ' + (o.r.proyecto_corto || o.r.proyecto)
        : (!o.r.proyecto && o.r.grupo && o.b - o.a >= 45 ? ' · ' + o.r.grupo : ''))));   // 21-11: Interna / Sin proyecto
    e.onclick = () => detalleCal(o.r);
    rej.appendChild(e);
  });
  const ocupado = reus.map(o => [o.a, o.b]), TAR = 30;
  (dd.tareas || []).filter(calVisible).forEach(t => {
    const bl = t.bloque === 'tarde' ? lab.tarde : lab.manana, otro = t.bloque === 'tarde' ? lab.manana : lab.tarde;
    let pos = null;
    for (const r of [bl, otro]) {
      const a = calMinDe((r || [])[0]), b = calMinDe((r || [])[1]);
      for (let s = a; s !== null && b !== null && s + TAR <= b; s += 15) {
        if (!ocupado.some(([p, q]) => s < q && s + TAR > p)) { pos = s; break; }
      }
      if (pos !== null) break;
    }
    if (pos === null) {                       // sin hueco: arriba, como el PC
      const e = calItem('tar chica' + (t.hecha ? ' hecha' : ''), calColor(t.color), () => detalleCal(t));
      e.appendChild(calCasilla(t, 'Marcar tarea como hecha'));
      e.appendChild(nuevo('div', 'cal-tx', (t.proyecto_corto ? t.proyecto_corto + ' · ' : '') + String(t.texto || '').replace(/^Avanzar: /, '')));
      arriba.push(e);
      return;
    }
    ocupado.push([pos, pos + TAR]);
    const e = nuevo('div', 'cal-ev tar' + (t.hecha ? ' hecha' : ''));
    e.style.setProperty('--c', calColor(t.color));
    e.style.top = px(pos) + 'px';
    e.style.height = (px(pos + TAR) - px(pos) - 2) + 'px';
    const tt = nuevo('span', 't', (t.hecha ? '✓ ' : '○ ') + (t.proyecto_corto ? t.proyecto_corto + ' · ' : '') + String(t.texto || '').replace(/^Avanzar: /, ''));
    if (Number(t.pasos) > 1) tt.appendChild(nuevo('span', 'cal-np', (t.pasos_hechos ? t.pasos_hechos + '/' : '') + t.pasos + ' pasos'));
    e.appendChild(tt);
    e.onclick = () => detalleCal(t);
    rej.appendChild(e);
  });
  let linea = null;
  if (dd.hoy) {
    const ah = new Date(), m = ah.getHours() * 60 + ah.getMinutes();
    if (m >= h0 * 60 && m <= h1 * 60) { linea = nuevo('div', 'cal-ahora'); linea.style.top = px(m) + 'px'; rej.appendChild(linea); }
  }
  if (arriba.length) {
    card.appendChild(nuevo('div', 'cal-blo', 'Todo el día'));
    arriba.forEach(e => card.appendChild(e));
  }
  if (!reus.length && !(dd.tareas || []).filter(calVisible).length && !arriba.length)
    card.appendChild(nuevo('div', 'cal-libre', dd.habil ? 'Libre: sin reuniones ni tareas.' : 'Libre'));
  card.appendChild(rej);
  c.appendChild(card);
  // a la hora actual (hoy) o al empezar la jornada
  // (solo al llegar a otro día: marcar una casilla no mueve la pantalla)
  if (calDiaVisto === f0) return;
  calDiaVisto = f0;
  const ini = dd.hoy ? Math.max(h0 * 60, new Date().getHours() * 60 - 60) : (calMinDe(lab.manana && lab.manana[0]) || 540) - 30;
  setTimeout(() => {
    const pan = $('#p-calendario'), fijo = $('#c-fijo');
    if (!pan || !rej.getBoundingClientRect || !pan.getBoundingClientRect) return;
    const arribaRej = rej.getBoundingClientRect().top - pan.getBoundingClientRect().top + pan.scrollTop;
    pan.scrollTop = Math.max(0, arribaRej + px(ini) - ((fijo && fijo.offsetHeight) || 0) - 8);
  }, 30);
}
function calTodos() {
  const out = [];
  (calDatos && calDatos.dias || []).forEach(dd => ['entregas', 'reuniones', 'tareas', 'pendientes'].forEach(k => (dd[k] || []).forEach(x => out.push(x))));
  return out;
}
function filaDet(caja, nombre, valor) {
  if (!valor) return;
  const f = nuevo('div', 'fila cal-fila');
  f.appendChild(nuevo('span', '', nombre));
  f.appendChild(nuevo('b', '', valor));
  caja.appendChild(f);
}
function fechaLarga(s) { const f = calDe(s); return CAL_DIAS[f.getDay()] + ' ' + f.getDate() + ' de ' + CAL_MESES[f.getMonth()]; }
function enlacesCal(caja, x) {
  const enl = (Array.isArray(x.enlaces) ? x.enlaces : []).filter(e => e && enlaceOk(e.url));
  if (!enl.length) return;
  const l = nuevo('div', 'lnks');
  enl.slice(0, 8).forEach(e => {
    const b = nuevo('button', 'lnk');
    b.type = 'button';
    b.appendChild(nuevo('span', 'lt', String(e.titulo || e.url)));
    b.appendChild(nuevo('span', 'lu', e.url.replace(/^https?:\/\/(www\.)?/i, '').slice(0, 50) + '  ↗'));
    b.onclick = () => abrirOferta(e.url);
    l.appendChild(b);
  });
  caja.appendChild(l);
}
function detalleCal(x, mantener) {
  if (!x) return;
  const caja = $('#c-det-caja');
  // 1.17: al repintar el mismo detalle (llegó el resumen, se marcó algo) se conserva el scroll y lo desplegado
  const mismo = mantener && calDetalle && calDetalle.id === x.id && !$('#c-detalle').classList.contains('oculto');
  const scr = mismo ? caja.scrollTop : 0;
  const despl = mismo && caja.querySelectorAll ? Array.from(caja.querySelectorAll('details[open] > summary')).map(s => s.textContent) : [];
  calDetalle = x;
  if (!mismo) N.vibrarCorto();
  caja.innerHTML = '';
  if (x.tipo === 'proyecto') { pintarProyectoCal(caja, x); $('#c-detalle').classList.remove('oculto'); return; }
  const tipo = { entrega: 'Entrega', reunion: 'Reunión · Google Calendar', tarea: 'Tarea sugerida por Claudia',
    pendiente: x.por_pedir ? 'Información por pedir' : 'Esperas información', todo_dia: 'Evento de todo el día' }[x.tipo] || '';
  caja.appendChild(nuevo('div', 'cal-det-tipo', tipo));
  caja.appendChild(nuevo('h3', '', x.entregable || x.titulo || x.texto || ''));
  if (x.proyecto) {
    const p = nuevo('div', 'cal-det-pr', x.tipo === 'reunion' ? (x.proyecto_corto || x.proyecto) : x.proyecto);
    p.style.setProperty('--c', calColor(x.color));
    caja.appendChild(p);
  }
  if (x.tipo === 'entrega') {
    filaDet(caja, 'Fecha', fechaLarga(x.fecha) + (x.hora ? ', ' + x.hora : ''));
    filaDet(caja, 'Cuándo', x.cuando);
    filaDet(caja, 'Qué pide', (x.pide || []).join(', '));
    filaDet(caja, 'De dónde sale', x.de_donde);
    if (Array.isArray(x.agrupadas) && x.agrupadas.length > 1) {            // 1.17: varias entregas el mismo día
      caja.appendChild(nuevo('div', 'cal-blo', 'Entregas de este día (' + x.agrupadas.length + ')'));
      x.agrupadas.forEach(a => caja.appendChild(nuevo('div', 'cal-li', '• ' + (a.entregable || '') + (a.hora ? ' (' + a.hora + ')' : ''))));
    }
    filaDet(caja, 'Nota', x.nota);
    const ts = calTodos().filter(t => t.tipo === 'tarea' && t.entrega_id === x.id);
    if (ts.length) {
      caja.appendChild(nuevo('div', 'cal-blo', 'Para adelantarla'));
      ts.forEach(t => {
        const e = calItem('tar' + (t.hecha ? ' hecha' : ''), calColor(t.color), null);
        e.appendChild(calCasilla(t, 'Marcar tarea como hecha'));
        const cu = nuevo('div', 'cal-cu');
        cu.appendChild(nuevo('div', 'cal-tx', t.texto));
        cu.appendChild(nuevo('div', 'cal-pr', fechaLarga(t.fecha) + (t.para !== 'solo tú' ? ' · ' + t.para : '')));
        e.appendChild(cu);
        caja.appendChild(e);
      });
    }
  } else if (x.tipo === 'reunion') {
    filaDet(caja, 'Cuándo', fechaLarga(x.fecha) + (x.hora ? ', ' + x.hora + (x.hora_fin ? '–' + x.hora_fin : '') : ''));
    filaDet(caja, 'Dónde', x.ubicacion);
    if (x.proyecto && x.en_slack === false) filaDet(caja, 'Slack', 'Este proyecto no está en tus canales de Slack');
    if (!x.proyecto && (x.proyecto_dudas || []).length) filaDet(caja, 'Proyecto', '¿' + x.proyecto_dudas.join(' o ') + '?');
    if (x.importante) filaDet(caja, 'Importante', 'Sí (cliente, comité o proyecto con entrega)');
    enlacesCal(caja, x);                                  // "Unirse" arriba: es lo que más se usa en el celular
    caja.appendChild(cajaResumenCal(x));                  // 1.17: de qué se va a hablar (como el PC)
  } else if (x.tipo === 'tarea') {
    filaDet(caja, 'Día sugerido', fechaLarga(x.fecha) + (x.bloque ? (x.bloque === 'manana' ? ', en la mañana' : ', en la tarde') : '') + (x.movida ? ' (la moviste tú)' : ''));
    filaDet(caja, 'Quién', x.para === 'solo tú' ? 'Solo tú' : x.para.replace(/^pedir a/, 'Pedírselo a'));
    filaDet(caja, 'Para la entrega', x.entregable + ' (' + fechaLarga(x.entrega_fecha) + ')');
    filaDet(caja, 'Cuándo vence', x.faltan < 0 ? 'Ya venció' : x.faltan === 0 ? 'Hoy' : x.faltan === 1 ? 'Mañana' : 'En ' + x.faltan + ' días');
    if (Array.isArray(x.subtareas) && x.subtareas.length > 1) {           // 1.16: pasos como lista para marcar
      caja.appendChild(nuevo('div', 'cal-blo', 'Pasos (' + (x.pasos_hechos || 0) + ' de ' + x.subtareas.length + ' hechos)'));
      x.subtareas.forEach(s => caja.appendChild(calPaso(s, x.fecha, s.texto + (s.para && s.para !== 'solo tú' ? ' (' + s.para + ')' : ''))));
    }
  } else if (x.tipo === 'pendiente' && x.grupo) {                       // 1.16: persona -> proyecto -> cosas
    filaDet(caja, x.por_pedir ? 'Pedírselo a' : 'De', (x.persona || '') + (x.rol ? ' (' + x.rol + ')' : ''));
    filaDet(caja, 'Lo primero, para el', x.esperado ? fechaLarga(x.esperado) + (x.atrasado ? ' (atrasado)' : '') : '');
    (x.por_proyecto || []).forEach(b => {
      const g = nuevo('div', 'cal-grp', b.nombre || 'Sin proyecto');
      if (b.rol && !x.rol) g.appendChild(nuevo('small', '', b.rol));
      caja.appendChild(g);
      (b.cosas || []).forEach(s => caja.appendChild(calPaso(s, x.fecha, s.texto + (s.esperado ? ' (para el ' + calDe(s.esperado).getDate() + '/' + (calDe(s.esperado).getMonth() + 1) + ')' : ''))));
    });
  } else if (x.tipo === 'pendiente') {
    filaDet(caja, x.por_pedir ? 'Pedírselo a' : 'De', x.persona);
    filaDet(caja, 'Para qué', x.para_que);
    filaDet(caja, 'Nota', x.nota);
    filaDet(caja, 'Esperado para', x.esperado ? fechaLarga(x.esperado) + (x.atrasado ? ' (atrasado)' : '') : '');
    filaDet(caja, 'Pedido el', x.desde ? fechaLarga(x.desde) : '');
  } else if (x.fecha) filaDet(caja, 'Fecha', fechaLarga(x.fecha));
  if (x.tipo !== 'reunion') enlacesCal(caja, x);
  if (x.tipo === 'tarea' && /^t_[0-9a-f]{10}$/.test(String(x.id || ''))) {     // 1.17: "Mover a otro día" (como el PC)
    const mv = nuevo('label', 'cal-mover');
    mv.appendChild(nuevo('span', '', 'Mover a otro día:'));
    const d = document.createElement('input');
    d.type = 'date';
    d.value = x.fecha || '';
    d.onchange = () => { if (/^\d{4}-\d{2}-\d{2}$/.test(d.value) && d.value !== x.fecha) moverTareaCal(x, d.value); };
    mv.appendChild(d);
    caja.appendChild(mv);
  }
  const bot = nuevo('div', 'cal-det-bot');
  if (x.tipo === 'tarea' || x.tipo === 'pendiente') {
    const b = nuevo('button', 'btn principal', x.hecha ? (x.tipo === 'tarea' ? 'Marcar como pendiente' : 'Desmarcar')
      : (x.tipo === 'tarea' ? '✓ Marcar como hecha' : x.por_pedir ? '✓ Ya lo pedí' : '✓ Ya llegó'));
    b.onclick = async () => { await marcarCal(x, !x.hecha); detalleCal(x, true); };
    bot.appendChild(b);
  }
  const cerrar = nuevo('button', 'btn', 'Cerrar');
  cerrar.onclick = cerrarDetalleCal;
  bot.appendChild(cerrar);
  caja.appendChild(bot);
  if (x.tipo === 'tarea') caja.appendChild(nuevo('p', 'nota', 'Sugerida por Claudia (no está en tu Google Calendar).'));
  $('#c-detalle').classList.remove('oculto');
  if (despl.length && caja.querySelectorAll) caja.querySelectorAll('details > summary').forEach(s => { if (despl.includes(s.textContent)) s.parentNode.open = true; });
  caja.scrollTop = scr;
}
function cerrarDetalleCal() { $('#c-detalle').classList.add('oculto'); calDetalle = null; }
async function moverTareaCal(x, fecha) {
  const r = await pedir('POST', '/semana/tarea', { id: x.id, fecha: fecha, mover: true });
  if (!r.ok) { toast(r.codigo === -1 ? 'Sin conexión: no pude moverla.' : errorDe(r)); return false; }
  toast('Tarea movida al ' + fechaLarga(fecha));
  cerrarDetalleCal();
  Object.keys(calMem).forEach(k => { calMem[k].t = 0; });
  cargarCalendario(true);
  return true;
}

// ---------------------------------------------------------------- 1.17: de qué se va a hablar (como el PC)
// GET /calendario/reunion?fecha=&id= (reunion_resumen.py en el PC, 0 tokens): proyecto, organiza, invitación, temas
// acordados, compromisos del resumen anterior, entregas cercanas, pedir/esperar, asistentes con su rol. Guardado 5 min.
// "Preparar con más detalle" = POST /calendario/reunion/detalle (1 Haiku en el PC, con su tope diario); el PC responde
// "preparando" enseguida y avisa con el evento "calendario_reunion" (y la app pregunta cada 5 s, máx. 6 min).
function cajaResumenCal(x) {
  const caja = nuevo('div', 'cal-rz');
  const k = x.id, r = calResumenes[k];
  if (r && r.d && Date.now() - r.t < 300000) { pintarResumenCal(caja, x, r); return caja; }
  const pasada = reunionPasadaCal(x);                   // 1.21: reunión que ya terminó = se busca su resumen
  caja.appendChild(nuevo('div', 'cal-blo', pasada ? 'Resumen de la reunión' : 'De qué se va a hablar'));
  caja.appendChild(nuevo('p', 'nota', pasada ? 'Buscando el resumen de esta reunión…' : 'Buscando de qué se va a hablar…'));
  if (!r || !r.pidiendo) {
    calResumenes[k] = Object.assign({}, r || {}, { pidiendo: true, t: Date.now() });
    pedir('GET', '/calendario/reunion?fecha=' + encodeURIComponent(x.fecha || '') + '&id=' + encodeURIComponent(k || '')).then(res => {
      const d = res.ok && res.datos && typeof res.datos === 'object' ? res.datos
        : { ok: false, error: res.codigo === 404 ? 'Reinicia Claudia en el PC para ver de qué se va a hablar.'
          : res.codigo === -1 ? 'Sin conexión con el PC.' : errorDe(res) };
      const v = calResumenes[k] || {};
      calResumenes[k] = Object.assign(v, { d, t: Date.now(), pidiendo: false });
      if (d.detalle_estado === 'preparando' && !v.preparando) { v.preparando = true; seguirDetalleCal(x, 0); }
      if (calDetalle && calDetalle.id === k) detalleCal(calDetalle, true);
    });
  }
  return caja;
}
function lineaCal(caja, texto, extra) {
  const d = nuevo('div', 'cal-li', texto);
  if (extra) d.appendChild(nuevo('small', '', extra));
  caja.appendChild(d);
}
// 1.21 (26-11): ¿ya terminó? (día pasado, u hoy con hora de término ya pasada; todo el día = no termina hoy)
function reunionPasadaCal(x, ahora) {
  const n = ahora || new Date();
  const p2 = v => String(v).padStart(2, '0');
  const hoy = n.getFullYear() + '-' + p2(n.getMonth() + 1) + '-' + p2(n.getDate());
  const f = String(x.fecha || '');
  if (!/^\d{4}-\d{2}-\d{2}$/.test(f)) return false;
  if (f < hoy) return true;
  return f === hoy && !!x.hora_fin && String(x.hora_fin) <= p2(n.getHours()) + ':' + p2(n.getMinutes());
}
// 1.21 (26-11, como el PC y el calendario web): reunión que ya terminó = "¿Qué pasó en esta reunión?" desde
// SU resumen (la del proyecto con la misma fecha, en Escritorio\Resúmenes por proyecto del PC; 0 tokens). Lo manda
// GET /calendario/reunion: termino, que_paso {compromisos, temas, numero, fecha, borrador, archivo} o sin_resumen.
function pintarQuePasoCal(caja, d) {
  if (!d.termino || !d.proyecto) return;
  const q = d.que_paso && typeof d.que_paso === 'object' ? d.que_paso : null;
  caja.appendChild(nuevo('div', 'cal-sub', '¿Qué pasó en esta reunión?'));
  if (!q) { caja.appendChild(nuevo('p', 'nota', d.sin_resumen || 'No encontré el resumen de esta reunión.')); return; }
  const cps = Array.isArray(q.compromisos) ? q.compromisos : [], tms = Array.isArray(q.temas) ? q.temas : [];
  if (cps.length) {
    caja.appendChild(nuevo('div', 'cal-sub2', 'Compromisos (quién hace qué)'));
    cps.forEach(cp => lineaCal(caja, (cp && cp.texto) || '', [cp && cp.responsable, cp && cp.fecha].filter(Boolean).join(' · ')));
  }
  if (tms.length) {
    caja.appendChild(nuevo('div', 'cal-sub2', 'Temas tratados'));
    tms.forEach(t => lineaCal(caja, String(t)));
  }
  if (!cps.length && !tms.length) caja.appendChild(nuevo('p', 'nota', 'El resumen no trae compromisos ni temas todavía.'));
  caja.appendChild(nuevo('p', 'nota', 'Del resumen ' + (q.numero ? 'n° ' + q.numero + ' ' : '') + (q.fecha ? 'del ' + fechaLarga(q.fecha) : '')
    + (q.borrador ? ' (borrador)' : '') + (q.archivo ? ': ' + q.archivo : '') + '.'));
}
function pintarResumenCal(caja, x, r) {
  const d = r.d || {};
  caja.appendChild(nuevo('div', 'cal-blo', d.ok && d.termino ? 'Resumen de la reunión' : 'De qué se va a hablar'));
  if (!d.ok) { caja.appendChild(nuevo('p', 'nota', d.error || 'No pude armar el resumen.')); return; }
  if (d.proyecto) filaDet(caja, 'Proyecto', d.proyecto);
  else if (d.nota) caja.appendChild(nuevo('p', 'nota', d.nota));
  pintarQuePasoCal(caja, d);                            // 1.21
  filaDet(caja, 'Organiza', d.organizador);
  if (d.descripcion) { caja.appendChild(nuevo('div', 'cal-sub', 'En la invitación')); caja.appendChild(nuevo('div', 'cal-desc', d.descripcion)); }
  const a = d.anterior;
  if (a && a.proxima) { caja.appendChild(nuevo('div', 'cal-sub', 'Temas acordados para esta reunión')); lineaCal(caja, a.proxima); }
  if (a && (a.compromisos || []).length) {
    caja.appendChild(nuevo('div', 'cal-sub', 'Quedó pendiente de la reunión anterior'));
    a.compromisos.forEach(cp => lineaCal(caja, cp.texto, [cp.responsable, cp.fecha].filter(Boolean).join(' · ')));
  }
  const pr = (r.det && r.det.preparado) || d.preparado;
  const hayPr = pr && ((pr.resumen || []).length || (pr.acuerdos || []).length);
  if (hayPr) {
    caja.appendChild(nuevo('div', 'cal-sub', 'Reunión anterior según ' + (pr.fuente || 'Claudia') + (pr.fecha ? ' (' + pr.fecha + ')' : '')));
    (pr.resumen || []).forEach(t => lineaCal(caja, t));
    (pr.acuerdos || []).forEach(t => lineaCal(caja, t, 'acuerdo'));
  }
  if ((d.entregas || []).length) {
    caja.appendChild(nuevo('div', 'cal-sub', 'Entregas cercanas del proyecto'));
    d.entregas.forEach(e => lineaCal(caja, e.entregable, e.cuando));
  }
  if ((d.pendientes || []).length) {
    caja.appendChild(nuevo('div', 'cal-sub', 'Pedir o esperar de otros'));
    d.pendientes.forEach(p => lineaCal(caja, (p.por_pedir ? 'Pedir a ' : 'Esperas de ') + (p.persona || 'alguien') + (p.rol ? ' (' + p.rol + ')' : '') + ': ' + p.texto,
      p.fecha ? 'para el ' + calDe(p.fecha).getDate() + '/' + (calDe(p.fecha).getMonth() + 1) : ''));
  }
  if (a && (a.temas || []).length) {
    const det = nuevo('details', 'cal-det');
    det.appendChild(nuevo('summary', '', 'Lo que se habló la vez anterior'));
    a.temas.forEach(t => lineaCal(det, t));
    caja.appendChild(det);
  }
  if (a && a.archivo) caja.appendChild(nuevo('p', 'nota', 'Del resumen ' + (a.numero ? 'n° ' + a.numero + ' ' : '') + (a.fecha ? 'del ' + fechaLarga(a.fecha) : '')
    + (a.borrador ? ' (borrador)' : '') + '.'));
  if (d.vacio && !hayPr) caja.appendChild(nuevo('p', 'nota', d.mensaje || 'No encontré temas anteriores para esta reunión.'));
  if ((d.asistentes || []).length) {
    const det = nuevo('details', 'cal-det');
    det.appendChild(nuevo('summary', '', 'Asistentes (' + d.asistentes.length + ')'));
    if (d.asistentes.length <= 10 && !r.asisVistos) { det.open = true; r.asisVistos = true; }
    d.asistentes.forEach(p => {
      const ex = [p.organizador ? 'organiza' : '', p.rol, p.cargo_empresa && (!p.rol || p.rol === 'rol por confirmar') ? 'en la empresa: ' + p.cargo_empresa : '', p.respuesta].filter(Boolean).join(' · ');
      lineaCal(det, p.nombre || p.email || '', ex);
    });
    caja.appendChild(det);
  }
  if (r.det && r.det.mensaje) caja.appendChild(nuevo('p', 'nota', r.det.mensaje));
  if (r.det && r.det.error) caja.appendChild(nuevo('p', 'nota', r.det.error));
  if ((d.puede_detalle || r.preparando) && !hayPr && !(r.det && r.det.ok)) {
    const b = nuevo('button', 'btn principal cal-prep', r.preparando ? 'Preparando… (puede tardar 1 o 2 minutos)' : '🔎 Preparar con más detalle');
    b.disabled = !!r.preparando;
    b.onclick = () => prepararDetalleCal(x);
    caja.appendChild(b);
    caja.appendChild(nuevo('p', 'nota', 'Busca la reunión anterior (solo lectura) con una consulta corta a Haiku en el PC.'));
  }
}
async function prepararDetalleCal(x) {
  const r = calResumenes[x.id];
  if (!r || r.preparando) return;
  N.vibrarCorto();
  r.preparando = true; r.det = null;
  if (calDetalle && calDetalle.id === x.id) detalleCal(calDetalle, true);
  const res = await pedir('POST', '/calendario/reunion/detalle', { fecha: x.fecha, id: x.id });
  if (!res.ok || !res.datos) {
    r.preparando = false;
    r.det = { ok: false, error: res.codigo === 404 ? 'Reinicia Claudia en el PC para poder prepararla desde aquí.'
      : res.codigo === -1 ? 'Sin conexión con el PC.' : errorDe(res) };
    toast('No pude prepararla');
    if (calDetalle && calDetalle.id === x.id) detalleCal(calDetalle, true);
    return;
  }
  if (res.datos.estado === 'listo' && res.datos.resultado) { terminarDetalleCal(x.id, res.datos.resultado); return; }
  seguirDetalleCal(x, 0);
}
function seguirDetalleCal(x, n) {                       // pregunta cada 5 s (máx. 6 min) cómo va
  const r = calResumenes[x.id];
  if (!r || !r.preparando) return;
  clearTimeout(r.reloj);
  r.reloj = setTimeout(async () => {
    const res = await pedir('GET', '/calendario/reunion/detalle?id=' + encodeURIComponent(x.id));
    const v = calResumenes[x.id];
    if (!v || !v.preparando) return;
    if (res.ok && res.datos && res.datos.estado === 'listo') { terminarDetalleCal(x.id, res.datos.resultado || { ok: false }); return; }
    if ((res.ok && res.datos && res.datos.estado === 'nada') || n >= 72) {
      v.preparando = false; v.det = { ok: false, error: 'No supe cómo terminó; prueba otra vez.' };
      if (calDetalle && calDetalle.id === x.id) detalleCal(calDetalle, true);
      return;
    }
    seguirDetalleCal(x, n + 1);
  }, n === 0 ? 3000 : 5000);
}
function terminarDetalleCal(id, res) {
  const r = calResumenes[id];
  if (!r) return;
  clearTimeout(r.reloj);
  r.preparando = false;
  r.det = res && typeof res === 'object' ? res : { ok: false, error: 'No pude prepararla.' };
  r.t = Date.now();
  toast(r.det.ok ? (r.det.preparado ? '✓ Reunión preparada' : 'Listo: no encontré nada nuevo') : 'No pude prepararla');
  if (calDetalle && calDetalle.id === id) detalleCal(calDetalle, true);
}
function eventoReunionCal(e) {                          // evento "calendario_reunion" {id, estado: 'listo'}
  const r = e && calResumenes[e.id];
  if (!r || !r.preparando) return;
  pedir('GET', '/calendario/reunion/detalle?id=' + encodeURIComponent(e.id)).then(res => {
    if (res.ok && res.datos && res.datos.estado === 'listo') terminarDetalleCal(e.id, res.datos.resultado || { ok: false });
  });
}

// ---------------------------------------------------------------- 1.17: proyectos y filtros (como la barra del PC)
// datos.proyectos (semana.py): TODOS los de su Slack con próxima entrega o "sin fechas conocidas", los que no están en
// su Slack atenuados, y su equipo (personas_proyectos: rol en ESE proyecto o "rol por confirmar", qué pedirle).
function abrirProyectosCal() {
  const caja = $('#c-det-caja');
  const mismo = calDetalle && calDetalle.tipo === '_proyectos' && !$('#c-detalle').classList.contains('oculto');
  const scr = mismo ? caja.scrollTop : 0;
  calDetalle = { tipo: '_proyectos', id: '_proyectos' };
  caja.innerHTML = '';
  caja.appendChild(nuevo('div', 'cal-det-tipo', 'Calendario'));
  caja.appendChild(nuevo('h3', '', 'Proyectos y filtros'));
  caja.appendChild(nuevo('div', 'cal-blo', 'Mostrar'));
  const tipos = calTipos();
  const fila = (nombre, color, si, cambio, nota, extra) => {
    const l = nuevo('label', 'cal-fil');
    l.style.setProperty('--c', color);
    const i = document.createElement('input');
    i.type = 'checkbox'; i.checked = !!si;
    i.onchange = () => { N.vibrarCorto(); cambio(i.checked); };
    l.appendChild(i);
    const tx = nuevo('span', 'cal-fil-tx');
    tx.appendChild(nuevo('span', 'n', nombre));
    if (nota) tx.appendChild(nuevo('small', '', nota));
    l.appendChild(tx);
    if (extra) l.appendChild(extra);
    caja.appendChild(l);
    return l;
  };
  CAL_TIPOS.forEach(([k, nom, c]) => fila(nom, c, tipos[k] !== false, si => { const t = calTipos(); t[k] = si; calPonerLs('cal_tipos', t); pintarCalendario(); }));
  fila('Sugerencias de Claudia', '#39c5bb', calSugOn(), si => {
    try { localStorage.setItem('cal_sugerencias', si ? '1' : '0'); } catch (e) { }
    if ($('#c-sug')) $('#c-sug').checked = si;
    pintarCalendario();
  });
  const d = calDatos || {};
  const lista = (Array.isArray(d.proyectos) ? d.proyectos : []).filter(p => p && p.proyecto);
  const off = calProyOff();
  const enLista = new Set(lista.map(p => p.proyecto));
  const sueltos = {};
  calTodos().forEach(x => { if (x.proyecto && x.tipo !== 'reunion' && !enLista.has(x.proyecto)) sueltos[x.proyecto] = x.color; });
  const sl = d.slack || {};
  const suyos = lista.filter(p => p.en_slack !== false), fuera = lista.filter(p => p.en_slack === false);
  const otros = Object.keys(sueltos).sort((a, b) => a.localeCompare(b, 'es')).map(p => ({ proyecto: p, nombre: p, color: sueltos[p], suelto: true }));
  const cambiar = p => si => { const o = calProyOff(); if (si) o.delete(p); else o.add(p); calPonerLs('cal_proy_off', Array.from(o)); pintarCalendario(); };
  const filaProy = (p, atenuado) => {
    let extra = null;
    if ((p.equipo || []).length) {
      extra = nuevo('button', 'cal-eq', '👥 ' + p.equipo.length);
      extra.type = 'button';
      extra.onclick = ev => { ev.preventDefault(); ev.stopPropagation(); detalleCal(Object.assign({}, p, { tipo: 'proyecto', id: 'proy:' + p.proyecto })); };
    } else if (!p.suelto) {
      extra = nuevo('button', 'cal-eq', 'ⓘ');
      extra.type = 'button';
      extra.onclick = ev => { ev.preventDefault(); ev.stopPropagation(); detalleCal(Object.assign({}, p, { tipo: 'proyecto', id: 'proy:' + p.proyecto })); };
    }
    const l = fila(p.nombre || p.proyecto, calColor(p.color), !off.has(String(p.proyecto)), cambiar(String(p.proyecto)), p.nota || '', extra);
    if (atenuado) l.classList.add('otro');
    if (p.estado === 'sin_fechas') l.classList.add('sinf');
  };
  caja.appendChild(nuevo('div', 'cal-blo', sl.hay ? 'Tus proyectos en Slack (' + suyos.filter(p => p.en_slack).length + ')' : 'Proyectos'));
  if (!suyos.length && !fuera.length && !otros.length) caja.appendChild(nuevo('p', 'nota', 'Sin proyectos en estas fechas.'));
  suyos.forEach(p => filaProy(p, false));
  if (fuera.length) { caja.appendChild(nuevo('div', 'cal-blo', 'No están en tu Slack')); fuera.forEach(p => filaProy(p, true)); }
  if (otros.length) { caja.appendChild(nuevo('div', 'cal-blo', 'Otros en estas fechas')); otros.forEach(p => filaProy(p, true)); }
  if ((d.otras_reuniones || []).length) caja.appendChild(nuevo('p', 'nota', 'Otras reuniones (sin proyecto): '
    + d.otras_reuniones.map(g => g.grupo + ' ' + g.n).join(' · ')));   // 21-11
  if ((sl.canales_sin_proyecto || []).length) caja.appendChild(nuevo('p', 'nota', 'Canales de Slack sin proyecto conocido: #' + sl.canales_sin_proyecto.join(', #')));
  caja.appendChild(nuevo('p', 'nota', 'Ocultar un proyecto quita sus entregas, sugerencias y pendientes (las reuniones siempre se ven). 👥 = equipo y a quién pedirle qué.'));
  const bot = nuevo('div', 'cal-det-bot');
  if (calFiltrosActivos()) {
    const t = nuevo('button', 'btn', 'Mostrar todo');
    t.onclick = () => { calPonerLs('cal_tipos', {}); calPonerLs('cal_proy_off', []); try { localStorage.setItem('cal_sugerencias', '1'); } catch (e) { } if ($('#c-sug')) $('#c-sug').checked = true; pintarCalendario(); };
    bot.appendChild(t);
  }
  const c = nuevo('button', 'btn principal', 'Listo');
  c.onclick = cerrarDetalleCal;
  bot.appendChild(c);
  caja.appendChild(bot);
  $('#c-detalle').classList.remove('oculto');
  caja.scrollTop = scr;
}
function personaCal(caja, m) {
  const d = nuevo('div', 'cal-pers');
  d.appendChild(nuevo('b', '', m.nombre || ''));
  d.appendChild(nuevo('span', 'rl' + (m.rol ? '' : ' pc'), m.rol || 'rol por confirmar'));
  if (!m.rol && m.cargo_empresa) d.appendChild(nuevo('small', '', 'Cargo en la empresa: ' + m.cargo_empresa));
  if (m.pedir) d.appendChild(nuevo('small', '', 'Pídele: ' + m.pedir));
  (m.por_pedir || []).forEach(t => d.appendChild(nuevo('small', 'pp', '• Por pedirle: ' + t)));
  (m.pedir_ahora || []).forEach(t => d.appendChild(nuevo('small', '', '• Ahora: ' + t)));   // 21-11: Gantt, último resumen, consultor
  (m.esperas || []).forEach(t => d.appendChild(nuevo('small', 'pp', '• Esperas: ' + t)));
  (m.tareas || []).forEach(t => d.appendChild(nuevo('small', '', '· ' + t)));
  if (m.de_donde) d.appendChild(nuevo('small', '', 'Fuente: ' + m.de_donde));
  caja.appendChild(d);
}
function pintarProyectoCal(caja, x) {
  caja.appendChild(nuevo('div', 'cal-det-tipo', 'Proyecto · equipo'));
  caja.appendChild(nuevo('h3', '', x.nombre || x.proyecto || ''));
  const p = nuevo('div', 'cal-det-pr', x.nota || x.proyecto || '');
  p.style.setProperty('--c', calColor(x.color));
  caja.appendChild(p);
  if (x.nombre && x.proyecto && x.nombre !== x.proyecto) filaDet(caja, 'Nombre completo', x.proyecto);
  if ((x.canales || []).length) filaDet(caja, 'Slack', '#' + x.canales.join(', #'));
  if (x.proxima) {
    filaDet(caja, 'Próxima entrega', (x.proxima.entregable || '') + ' · ' + fechaLarga(x.proxima.fecha));
    const ir = nuevo('button', 'btn cal-ir', '📅 Ir a esa fecha');
    ir.onclick = () => { N.vibrarCorto(); cerrarDetalleCal(); calRef = calDe(x.proxima.fecha); calDiaSel = x.proxima.fecha; cargarCalendario(false); };
    caja.appendChild(ir);
  }
  const eq = x.equipo || [];
  caja.appendChild(nuevo('div', 'cal-blo', 'Equipo de la empresa (' + eq.length + ')'));
  if (!eq.length) caja.appendChild(nuevo('p', 'nota', 'Aún no sé quiénes trabajan en este proyecto.'));
  eq.forEach(m => personaCal(caja, m));
  if ((x.cliente || []).length) { caja.appendChild(nuevo('div', 'cal-blo', 'Del cliente')); x.cliente.forEach(m => personaCal(caja, m)); }
  const pc = x.roles_por_confirmar || [];
  if (pc.length) caja.appendChild(nuevo('p', 'nota', 'Rol por confirmar: ' + pc.join(', ') + '. Puedes decirle a Claudia, por ejemplo, "'
    + String(pc[0]).split(' ')[0] + ' es el desarrollador de ' + (x.nombre || x.proyecto) + '".'));
  const bot = nuevo('div', 'cal-det-bot');
  const v = nuevo('button', 'btn', '‹ Proyectos');
  v.onclick = () => { N.vibrarCorto(); abrirProyectosCal(); };
  bot.appendChild(v);
  const c = nuevo('button', 'btn principal', 'Cerrar');
  c.onclick = cerrarDetalleCal;
  bot.appendChild(c);
  caja.appendChild(bot);
}
$('#c-detalle').onclick = e => { if (e.target && e.target.id === 'c-detalle') cerrarDetalleCal(); };
async function marcarCal(it, hecha) {
  if (!it || !it.id) return false;
  const antes = !!it.hecha;
  const iguales = calTodos().filter(x => x.id === it.id);
  const poner = v => { it.hecha = v; iguales.forEach(x => { x.hecha = v; }); };
  poner(!!hecha);
  if (calDatos && calDatos.resumen && it.tipo === 'tarea') calDatos.resumen.hechas = Math.max(0, (calDatos.resumen.hechas || 0) + (hecha ? 1 : -1) * (hecha !== antes ? 1 : 0));
  pintarCalendario();
  const r = await pedir('POST', '/semana/tarea', { id: it.id, hecha: !!hecha, fecha: it.fecha || '' });
  if (!r.ok) {
    poner(antes);
    if (calDatos && calDatos.resumen && it.tipo === 'tarea' && hecha !== antes) calDatos.resumen.hechas = Math.max(0, (calDatos.resumen.hechas || 0) + (antes ? 1 : -1));
    pintarCalendario();
    toast(r.codigo === 404 ? 'Reinicia Claudia para poder marcar tareas.' : r.codigo === -1 ? 'Sin conexión: no pude guardarlo en el PC.' : errorDe(r));
    return false;
  }
  Object.keys(calMem).forEach(k => { if (k !== calClave) calMem[k].t = 0; });   // las otras vistas se releen
  if (calMem[calClave]) calMem[calClave].datos = calDatos;
  calGuardarCache(calClave, calDatos);
  toast(hecha ? (it.tipo === 'tarea' ? '✓ Tarea hecha (Claudia ya lo sabe)' : '✓ Marcado como recibido') : 'Quedó pendiente otra vez');
  return true;
}
function moverCal(paso) {
  if (!calRef) calRef = calHoy();
  calRef = calVista === 'mes' ? new Date(calRef.getFullYear(), calRef.getMonth() + paso, 1) : calMas(calRef, (calVista === 'dia' ? 1 : 7) * paso);
  calDiaSel = '';
  cargarCalendario(false);
}
$('#c-ant').onclick = () => { N.vibrarCorto(); moverCal(-1); };
$('#c-sig').onclick = () => { N.vibrarCorto(); moverCal(1); };
$('#c-hoy').onclick = () => { N.vibrarCorto(); calRef = calHoy(); calDiaSel = ''; cargarCalendario(false); };
$('#c-recargar').onclick = () => { N.vibrarCorto(); cargarCalendario(true); };
if ($('#c-sug')) {                                   // 1.16: mostrar/ocultar sugerencias de Claudia
  $('#c-sug').checked = calSugOn();
  $('#c-sug').onchange = () => {
    try { localStorage.setItem('cal_sugerencias', $('#c-sug').checked ? '1' : '0'); } catch (e) { }
    pintarCalendario();
  };
}
if ($('#c-proyectos')) $('#c-proyectos').onclick = () => { N.vibrarCorto(); abrirProyectosCal(); };   // 1.17
$$('[data-cvista]').forEach(b => b.onclick = () => {
  N.vibrarCorto();
  if (calVista === b.dataset.cvista) return;
  if (b.dataset.cvista !== 'mes' && calVista === 'mes' && calDiaSel) calRef = calDe(calDiaSel);
  if (b.dataset.cvista === 'mes' && calRef) calDiaSel = calIso(calRef);   // 1.17: el mes abre en el día que mirabas
  if (b.dataset.cvista === 'dia') calDiaVisto = '';
  calVista = b.dataset.cvista;
  cargarCalendario(false);
});
(function deslizarCal() {                     // deslizar a los lados = semana/mes anterior o siguiente
  const el = $('#c-cuerpo');
  let x0 = 0, y0 = 0, t0 = 0;
  el.addEventListener('touchstart', e => { const t = e.touches[0]; x0 = t.clientX; y0 = t.clientY; t0 = Date.now(); }, { passive: true });
  el.addEventListener('touchend', e => {
    const t = e.changedTouches[0];
    const dx = t.clientX - x0, dy = t.clientY - y0;
    if (Math.abs(dx) > 70 && Math.abs(dy) < 50 && Date.now() - t0 < 700) moverCal(dx < 0 ? 1 : -1);
  }, { passive: true });
})();

// ---------------------------------------------------------------- teclado y mouse (1.34, 02-12)
// Pantalla "Teclado y mouse" (en Más): el celular como touchpad y teclado del PC (control_remoto.py). Es el usuario
// quien mueve y escribe; el PC solo lo aplica. 1) GET /control (¿se puede?, ¿sesión abierta?, ¿huella registrada?).
// 2) "Conectar": con huella registrada = POST /control/abrir devuelve un desafío y se firma con la huella (el mismo
// flujo de desafioHuella); sin huella registrada = huella/PIN del celular (pedirHuella) y solo desde la casa. 3) Con la
// sesión abierta, Java (ControlRemoto.java) abre el WebSocket /control/ws y aquí se mandan mensajes JSON cortos,
// agrupados por cuadro (~60 por segundo como mucho): {m:[dx,dy]}, {r:n}, {c,a}, {t}, {k}, {x}, {p:1} cada 20 s, {fin:1}.
// Al salir de la pantalla o mandar la app al fondo se corta el socket (la sesión del PC sigue 5 min sin uso).
// 1.35 (02-12 noche): si el socket se cae o no conecta, se REINTENTA con espera creciente (0,7-1,5-3-6-10-15 s) sin
// volver a la pantalla de "Conectar" ni pedir la huella mientras la sesión del PC siga viva; solo si el PC dice que la
// sesión se acabó (o niega con 4xx) vuelve a "Conectar". "Conectar" con la sesión viva no pide huella otra vez. (La
// 1.34 entraba en un bucle de ~8 conexiones por segundo: error -> pantalla Conectar -> conectar enseguida -> error.)
let ctConectado = false, ctAbriendo = false, ctSalida = false, ctReintentos = 0, ctReintentoT = 0, ctAbiertoT = 0;
let ctDx = 0, ctDy = 0, ctRueda = 0, ctCuadro = 0, ctLatidoT = 0;
const CT_ESPERAS = [700, 1500, 3000, 6000, 10000, 15000];
const ctToque = { n: 0, t0: 0, movido: 0, max: 0, arrastre: false, posibleArrastre: false, clicT: 0, ultX: 0, ultY: 0, ultT: 0, finT: 0,
  modo: '', totalX: 0, totalY: 0 };   // 1.40: modo = '' (por decidir), 'mover' o 'rueda' (deslizar vertical con 1 dedo)
function ctSens() {
  let s = 1.6;
  try { s = parseFloat(localStorage.getItem('ct_sens')) || 1.6; } catch (e) { /* sin almacenamiento */ }
  return Math.max(0.5, Math.min(4, s));
}
function ctAviso(t) { const el = $('#ct-aviso'); el.textContent = t || ''; el.classList.toggle('oculto', !t); }
function ctVista(panel) {
  $('#ct-inicio').classList.toggle('oculto', panel);
  $('#ct-panel').classList.toggle('oculto', !panel);
}
function ctEstado(t, mal) { const el = $('#ct-estado'); el.textContent = t; el.classList.toggle('mal', !!mal); }
function ctMandar(o) {
  if (!ctConectado || !N.controlEnviar) return false;
  N.controlEnviar(JSON.stringify(o));
  return true;
}
// sinAuto = no conectar el socket solo aunque la sesión siga viva (tras un "no" del PC: el usuario toca "Conectar")
async function abrirControl(sinAuto) {
  ctSalida = false;
  $('#ct-sens').value = String(ctSens());
  $('#ct-sens-v').textContent = ctSens().toFixed(1);
  if (!N.controlConectar) { ctAviso('Actualiza la app para usar el teclado y mouse.'); return; }
  if (ctConectado || ctReintentoT) { ctVista(true); return; }   // conectado o con un reintento ya programado
  ctVista(false);
  $('#ct-nota').textContent = 'Cargando…';
  const r = await pedir('GET', '/control');
  if (pantallaActual !== 'control') return;
  if (!r.ok) {
    $('#ct-nota').textContent = r.codigo === 404 && !(r.datos && r.datos.error) ? 'Reinicia Claudia para usar esto.' : errorDe(r);
    $('#ct-conectar').disabled = true;
    return;
  }
  const d = r.datos || {};
  ctAviso(d.permitido ? '' : d.motivo);
  $('#ct-conectar').disabled = !d.permitido;
  $('#ct-conectar').textContent = d.abierta && d.permitido ? '🔌 Volver a conectar (sin huella)'
    : d.sin_clave ? '🔌 Conectar' : d.huella ? '🔒 Conectar con tu huella' : '🔒 Conectar con huella o PIN';
  $('#ct-nota').textContent = (d.en_casa ? 'Estás en la casa' : 'Estás fuera de la casa (Tailscale)') + '. ' +
    (d.sin_clave ? 'Entra directo, sin clave.' : d.huella ? 'Se confirma con la huella registrada en el PC.' : 'Se confirma con la huella o el PIN de este celular.');
  if (d.abierta && d.permitido && !sinAuto) ctSocket();   // la sesión sigue viva (menos de 5 min sin uso): sin huella otra vez
  else if (d.sin_clave && d.permitido && !sinAuto) ctConectar();   // 09-12 "todo libre": conecta solo al entrar
}
function ctSocket(reintento) {
  ctSalida = false;
  ctVista(true);
  if (!reintento) ctEstado('Conectando…');
  N.controlConectar();
}
function ctPararReintento() { clearTimeout(ctReintentoT); ctReintentoT = 0; }
// El socket se cayó o no conectó: reintentar con espera creciente, en la misma pantalla y sin pedir la huella.
function ctReconectar(motivo) {
  if (ctSalida || pantallaActual !== 'control' || ctReintentoT) return;
  if (ctAbiertoT && Date.now() - ctAbiertoT > 10000) ctReintentos = 0;   // estuvo bien un rato: parte de nuevo
  ctAbiertoT = 0;
  const ms = CT_ESPERAS[Math.min(ctReintentos, CT_ESPERAS.length - 1)];
  ctReintentos++;
  ctVista(true);
  ctEstado('🟡 Reconectando…' + (ctReintentos > 3 && motivo ? ' (' + motivo + ')' : ''), true);
  ctReintentoT = setTimeout(async () => {
    ctReintentoT = 0;
    if (ctSalida || pantallaActual !== 'control' || ctConectado) return;
    const r = await pedir('GET', '/control');
    if (ctSalida || pantallaActual !== 'control' || ctConectado) return;
    if (!r.ok) {
      if (r.codigo === 401 || r.codigo === 404) { ctReintentos = 0; ctVista(false); abrirControl(true); return; }
      ctReconectar(errorDe(r));                                    // sin red / PC sin responder: sigue probando
      return;
    }
    const d = r.datos || {};
    if (d.abierta && d.permitido) { ctSocket(true); return; }
    ctReintentos = 0;                                              // la sesión del PC se acabó: a "Conectar"
    if (N.controlTerminar) N.controlTerminar();
    ctVista(false);
    abrirControl(true).then(() => ctAviso(d.motivo || 'La sesión se cerró. Vuelve a conectar.'));
  }, ms);
}
async function ctConectar() {
  if (ctAbriendo) return;
  ctAbriendo = true;
  $('#ct-conectar').disabled = true;
  try {
    let r = await pedir('GET', '/control');
    if (!r.ok || !r.datos.permitido) { ctAviso(r.ok ? r.datos.motivo : errorDe(r)); return; }
    if (r.datos.abierta) { ctReintentos = 0; if (pantallaActual === 'control') ctSocket(); return; }   // 1.35: sesión viva = sin huella otra vez
    if (!r.datos.huella && !r.datos.sin_clave) {                   // sin huella registrada: huella/PIN de la app (09-12: nada si el PC dice sin_clave)
      const h = await pedirHuella('Teclado y mouse', 'Confirma que eres tú para usar el celular como teclado y mouse del PC');
      if (!h.ok) { toast(h.error || 'No se confirmó: no se conectó.', 4000); return; }
    }
    r = await pedir('POST', '/control/abrir', {});
    if (!r.ok) { ctAviso(errorDe(r)); return; }
    if (r.datos.estado === 'huella' && r.datos.desafio) {
      await desafioHuella(r.datos.desafio);                       // "Claudia quiere: Usar el celular como teclado..." + huella
      for (let i = 0; i < 12; i++) {                               // el PC abre la sesión al verificar la firma
        const e = await pedir('GET', '/control');
        if (e.ok && e.datos.abierta) { ctReintentos = 0; if (pantallaActual === 'control') ctSocket(); return; }
        await new Promise(res => setTimeout(res, 500));
      }
      toast('No se abrió: la huella no se confirmó.', 4000);
      return;
    }
    ctReintentos = 0;
    if (pantallaActual === 'control') ctSocket();
  } finally {
    ctAbriendo = false;
    $('#ct-conectar').disabled = false;
  }
}
function pararControl() {
  ctSalida = true;
  ctPararReintento();
  ctSoltarArrastre();
  clearInterval(ctLatidoT);
  if (N.controlCerrar) N.controlCerrar();
  ctConectado = false;
}
async function ctTerminar() {
  ctMandar({ fin: 1 });
  pararControl();
  if (N.controlTerminar) N.controlTerminar();
  ctReintentos = 0;
  await pedir('POST', '/control/cerrar', {});
  toast('Teclado y mouse desconectado', 2500);
  if (pantallaActual === 'control') abrirControl(true);
}
function ctNativo(d) {
  if (d.actual === false && d.evento !== 'mensaje') return;
  if (d.evento === 'abierto') {
    ctPararReintento();
    ctConectado = true;
    ctAbiertoT = Date.now();
    ctAviso('');
    ctVista(true);
    ctEstado('🟢 Conectado al PC' + (d.red === 'casa' ? ' (Wi-Fi de la casa)' : d.red === 'tailscale' ? ' (Tailscale)' : ''));
    clearInterval(ctLatidoT);
    ctLatidoT = setInterval(() => ctMandar({ p: 1 }), 20000);
  } else if (d.evento === 'mensaje') {
    let m = {};
    try { m = JSON.parse(d.datos); } catch (e) { /* nada */ }
    if (m.error && m.fin) {                                        // el PC cortó (juego abierto, 5 min sin uso, apagado)
      ctConectado = false;
      ctPararReintento();
      ctReintentos = 0;
      clearInterval(ctLatidoT);
      if (N.controlTerminar) N.controlTerminar(); else if (N.controlCerrar) N.controlCerrar();
      if (pantallaActual === 'control') { ctVista(false); abrirControl(true).then(() => ctAviso(m.error)); }
      else toast(m.error, 4500);
    } else if (m.error) toast(m.error, 3500);
  } else if (d.evento === 'cerrado' || d.evento === 'error') {
    ctConectado = false;
    clearInterval(ctLatidoT);
    if (ctSalida || pantallaActual !== 'control') return;
    if (d.evento === 'error' && d.codigo >= 400) {                 // el PC respondió que NO (sin sesión, juego, apagado)
      ctPararReintento();
      ctReintentos = 0;
      ctVista(false);
      abrirControl(true).then(() => ctAviso(d.error || 'No pude conectar.'));
      return;
    }
    ctReconectar(d.error);                                         // se cortó / no encuentro el PC: reintento con espera
  }
}
// --- el touchpad
function ctFlush() {
  ctCuadro = 0;
  const o = {};
  const mx = Math.trunc(ctDx), my = Math.trunc(ctDy);
  if (mx || my) { o.m = [mx, my]; ctDx -= mx; ctDy -= my; }
  if (Math.abs(ctRueda) >= 0.05) { o.r = Math.round(ctRueda * 100) / 100; ctRueda = 0; }
  if (o.m || o.r !== undefined) ctMandar(o);
}
function ctPedirCuadro() { if (!ctCuadro) ctCuadro = requestAnimationFrame(ctFlush); }
function ctMoverPuntero(dx, dy, dt) {
  const vel = Math.sqrt(dx * dx + dy * dy) / dt;                  // px/ms: más rápido = llega más lejos
  const f = ctSens() * (1 + Math.min(1.5, vel * 0.6)) * (window.devicePixelRatio > 2 ? 1.2 : 1);
  ctDx += dx * f; ctDy += dy * f;
}
function ctClic(cual, accion) { if (ctMandar({ c: cual, a: accion || 'clic' })) N.vibrarCorto(); }
function ctSoltarArrastre() {
  if (ctToque.arrastre) { ctMandar({ c: 'izq', a: 'arriba' }); ctToque.arrastre = false; $('#ct-pad').classList.remove('arrastrando'); }
}
function ctCentro(ts) {
  let x = 0, y = 0;
  for (let i = 0; i < ts.length; i++) { x += ts[i].clientX; y += ts[i].clientY; }
  return { x: x / ts.length, y: y / ts.length };
}
(function () {
  const pad = $('#ct-pad');
  if (!pad) return;
  pad.addEventListener('touchstart', e => {
    e.preventDefault();
    const c = ctCentro(e.touches);
    const T = ctToque;
    if (T.n === 0) {                                               // primer dedo de un gesto nuevo
      T.t0 = Date.now(); T.movido = 0; T.max = 0;
      T.modo = ''; T.totalX = 0; T.totalY = 0;
      T.posibleArrastre = !!T.clicT && T.t0 - T.finT < 260;        // doble toque: ¿arrastrar o doble clic?
      if (T.clicT) { clearTimeout(T.clicT); T.clicT = 0; }
    }
    T.n = e.touches.length;
    T.max = Math.max(T.max, T.n);
    T.ultX = c.x; T.ultY = c.y; T.ultT = Date.now();
    pad.classList.add('tocando');
  }, { passive: false });
  pad.addEventListener('touchmove', e => {
    e.preventDefault();
    const T = ctToque;
    const c = ctCentro(e.touches);
    const dx = c.x - T.ultX, dy = c.y - T.ultY;
    const ahora = Date.now(), dt = Math.max(1, ahora - T.ultT);
    T.ultX = c.x; T.ultY = c.y; T.ultT = ahora;
    if (e.touches.length !== T.n) { T.n = e.touches.length; T.max = Math.max(T.max, T.n); return; }   // cambió el número de dedos
    T.movido += Math.abs(dx) + Math.abs(dy);
    if (T.n >= 2) {
      ctRueda += dy / 40;                                          // 2 dedos: desplazar (como en el celular)
    } else {
      if (T.posibleArrastre && !T.arrastre && T.movido > 6) {      // doble toque y mantener + mover = arrastrar
        T.arrastre = true; T.posibleArrastre = false;
        ctMandar({ c: 'izq', a: 'abajo' });
        pad.classList.add('arrastrando');
        N.vibrarCorto();
      }
      if (T.arrastre || T.posibleArrastre) {
        ctMoverPuntero(dx, dy, dt);
      } else if (!T.modo) {
        // 1.40: con 1 dedo, si el gesto es claramente vertical (arriba/abajo) es rueda del mouse; si no, mueve el puntero
        T.totalX += dx; T.totalY += dy;
        if (T.movido >= 8) {
          const ax = Math.abs(T.totalX), ay = Math.abs(T.totalY);
          if (ay >= 10 && ay > ax * 1.5) {
            T.modo = 'rueda';
            ctRueda += T.totalY / 40;
          } else if (ax >= 8) {
            T.modo = 'mover';
            ctMoverPuntero(T.totalX, T.totalY, dt);
          }
        }
      } else if (T.modo === 'rueda') {
        ctRueda += dy / 40;
      } else {
        ctMoverPuntero(dx, dy, dt);
      }
    }
    ctPedirCuadro();
  }, { passive: false });
  const fin = e => {
    e.preventDefault();
    const T = ctToque;
    T.n = e.touches.length;
    if (T.n > 0) return;
    pad.classList.remove('tocando');
    const corto = Date.now() - T.t0 < 260 && T.movido < 12;
    if (T.arrastre) { ctFlush(); ctSoltarArrastre(); T.finT = 0; return; }
    if (corto && T.max >= 2) { ctClic('der'); T.finT = 0; return; }        // toque con 2 dedos = clic derecho
    if (corto && T.posibleArrastre) { ctClic('izq', 'doble'); T.posibleArrastre = false; T.finT = 0; return; }
    T.posibleArrastre = false;
    if (corto) {                                                   // toque: clic (espera un poco por si es doble toque)
      T.finT = Date.now();
      T.clicT = setTimeout(() => { T.clicT = 0; ctClic('izq'); }, 230);
    }
  };
  pad.addEventListener('touchend', fin, { passive: false });
  pad.addEventListener('touchcancel', fin, { passive: false });
  $('#ct-conectar').onclick = () => { N.vibrarCorto(); ctConectar(); };
  $('#ct-terminar').onclick = () => { N.vibrarCorto(); ctTerminar(); };
  $('#ct-izq').onclick = () => ctClic('izq');
  $('#ct-der').onclick = () => ctClic('der');
  $('#ct-medio').onclick = () => ctClic('medio');
  const enviarTxt = () => {
    const t = $('#ct-txt').value;
    if (!t) return;
    if (ctMandar({ t: t.slice(0, 500) })) { $('#ct-txt').value = ''; N.vibrarCorto(); } else toast('No estás conectado al PC.', 2500);
  };
  $('#ct-enviar').onclick = enviarTxt;
  $('#ct-txt').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); enviarTxt(); } });
  $$('#ct-teclas button').forEach(b => b.onclick = () => {
    const o = b.dataset.ctK ? { k: b.dataset.ctK } : { x: b.dataset.ctX };
    if (ctMandar(o)) N.vibrarCorto(); else toast('No estás conectado al PC.', 2500);
  });
  $('#ct-sens').oninput = () => {
    const v = parseFloat($('#ct-sens').value) || 1.6;
    $('#ct-sens-v').textContent = v.toFixed(1);
    try { localStorage.setItem('ct_sens', String(v)); } catch (e) { /* sin almacenamiento */ }
  };
})();

// ---------------------------------------------------------------- huella para lo muy delicado (1.33, 02-12)
// El PC (huella_celular.py) manda el evento "huella_desafio" {id, clase, accion, monto, vence}. Aquí se MUESTRA la
// acción ("Claudia quiere: ...") y, si el usuario dice que sí, Java (Huella.java) pide la HUELLA (sin PIN) y firma con la
// llave del Keystore el texto armado con lo mismo que se mostró. El PC revisa firma, un solo uso, plazo y acción.
// Nada de esto se hace solo: sin tocar "Sí, con mi huella" + la huella, el PC no hace nada.
const hzVistos = new Set();
const hzCola = [];
const hzNativos = {};
let hzSeq = 0, hzMostrando = false, hzRegistrando = false, hzRevisadoT = 0;
function hzNativo(metodo, args) {
  return new Promise(res => {
    if (!N[metodo]) { res({ ok: false, error: 'Actualiza la app para usar la huella.' }); return; }
    const id = 'hz' + (++hzSeq);
    hzNativos[id] = res;
    const a = args || [];
    if (metodo === 'huellaFirmar') N.huellaFirmar(id, a[0], a[1], a[2], a[3], a[4], a[5]);
    else N.huellaRegistrar(id);
  });
}
function hzListo(d) {
  const f = hzNativos[d.id];
  delete hzNativos[d.id];
  if (f) f(d);
}
function hzPesos(m) { return '$' + Number(m).toLocaleString('es-CL'); }
async function desafioHuella(d) {
  if (!d || !d.id || hzVistos.has(d.id)) return;
  if (d.vence && Date.now() / 1000 > Number(d.vence) + 120) return;     // muy viejo (el PC igual lo rechazaría)
  if (hzMostrando) { hzCola.push(d); return; }
  hzVistos.add(d.id);
  hzMostrando = true;
  try {
    const monto = d.monto !== null && d.monto !== undefined && d.monto !== '' ? ' (' + hzPesos(d.monto) + ')' : '';
    const si = await dialogo('🔒 Claudia quiere hacer algo delicado', 'Claudia quiere: ' + d.accion + monto +
      '. Si fuiste tú quien lo pidió, confírmalo con tu huella. Si no, toca "No".',
      [{ texto: 'No', valor: false }, { texto: 'Sí, con mi huella', valor: true, clase: 'principal' }]);
    if (!si) {
      await pedir('POST', '/huella/responder', { id: d.id, ok: false, motivo: 'tocó No' });
      sistema('🔒 No lo confirmaste: Claudia no lo hace.');
      return;
    }
    const r = await hzNativo('huellaFirmar', [d.id, String(d.clase || ''), String(d.accion || ''),
      monto ? String(Math.round(Number(d.monto))) : '', String(d.vence), 'Claudia quiere: ' + d.accion + monto]);
    if (!r.ok) {
      await pedir('POST', '/huella/responder', { id: d.id, ok: false, motivo: String(r.error || 'huella cancelada').slice(0, 80) });
      toast(r.error || 'Huella cancelada: no se hizo nada.', 4500);
      return;
    }
    const res = await pedir('POST', '/huella/responder', { id: d.id, ok: true, firma: r.firma, accion: d.accion,
      monto: monto ? Math.round(Number(d.monto)) : null });
    if (res.ok) toast('✔ Confirmado con tu huella', 3000);
    else { toast(errorDe(res), 5000); sistema('🔒 ' + errorDe(res)); }
  } finally {
    hzMostrando = false;
    const sig = hzCola.shift();
    if (sig) setTimeout(() => desafioHuella(sig), 300);
  }
}
async function revisarHuella() {                 // por si el evento llegó con la app cerrada (aviso -> abrir la app)
  if (!info.emparejado || Date.now() - hzRevisadoT < 3000) return;
  hzRevisadoT = Date.now();
  const r = await pedir('GET', '/huella/pendiente');
  if (r.ok && r.datos && Array.isArray(r.datos.desafios)) r.datos.desafios.forEach(desafioHuella);
}
async function pintarHuella() {
  const est = $('#a-huella-estado');
  if (!est) return;
  let local = {};
  try { local = JSON.parse(N.huellaEstado ? N.huellaEstado() : '{}'); } catch (e) { /* nada */ }
  if (!local.puede) { est.textContent = 'Este celular no tiene huella configurada'; }
  const r = await pedir('GET', '/huella');
  const pc = r.ok ? r.datos || {} : null;
  let texto;
  if (!pc) texto = r.codigo === 404 ? 'El PC necesita reiniciar Claudia' : 'Sin conexión con el PC';
  else if (pc.encendido === false) texto = 'Apagada en el PC';
  else if (pc.registrada && local.llave) texto = '✔ Registrada (' + (pc.fecha || '') + ')';
  else if (pc.por_confirmar) texto = 'Falta tu "sí" en el PC';
  else if (pc.registrada && !local.llave) texto = 'La llave se borró: vuelve a registrarla';
  else texto = local.puede ? 'No registrada' : 'Este celular no tiene huella configurada';
  est.textContent = texto;
  $('#a-huella-quitar').classList.toggle('oculto', !(pc && pc.registrada) && !local.llave);
  $('#a-huella-reg').textContent = pc && pc.registrada ? 'Volver a registrar mi huella' : 'Registrar mi huella';
}
if ($('#a-huella-reg')) $('#a-huella-reg').onclick = async () => {
  let local = {};
  try { local = JSON.parse(N.huellaEstado ? N.huellaEstado() : '{}'); } catch (e) { /* nada */ }
  if (!local.puede) { toast('Este celular no tiene huella configurada (Ajustes del teléfono > Seguridad).', 5000); return; }
  const si = await dialogo('Registrar tu huella', 'Se crea una llave en este celular que solo funciona con tu huella. Hazlo con el celular en el Wi-Fi de la casa. Después Claudia te pregunta en el PC y tienes que responderle "sí" allá (no aquí).',
    [{ texto: 'Cancelar', valor: false }, { texto: 'Registrar', valor: true, clase: 'principal' }]);
  if (!si) return;
  const r = await hzNativo('huellaRegistrar', []);
  if (!r.ok) { toast(r.error || 'No se registró.', 5000); return; }
  hzRegistrando = true;
  const res = await pedir('POST', '/huella/registrar', { llave: r.llave, prueba: r.prueba });
  if (!res.ok) { hzRegistrando = false; toast(errorDe(res), 6000); pintarHuella(); return; }
  await dialogo('Ahora en el PC', (res.datos && res.datos.texto) || 'Ahora responde "sí" a Claudia en el PC.', [{ texto: 'Entendido', valor: true, clase: 'principal' }]);
  pintarHuella();
};
if ($('#a-huella-quitar')) $('#a-huella-quitar').onclick = async () => {
  const si = await dialogo('Quitar la huella', 'Desde la app ya no se podrá confirmar lo muy delicado (Claudia dirá "Eso hazlo desde el PC").',
    [{ texto: 'Cancelar', valor: false }, { texto: 'Quitar', valor: true, clase: 'rojo' }]);
  if (!si) return;
  const r = await pedir('POST', '/huella/borrar', {});
  if (N.huellaBorrar) N.huellaBorrar();
  toast(r.ok ? 'Huella quitada.' : errorDe(r), 4000);
  pintarHuella();
};

// ---------------------------------------------------------------- mensajes desde Java
const manejar = {
  archivos(d) { manejarArchivos(d); },   // 1.38 (09-12): avance de mandar/bajar archivos (Archivos.java)
  evento(e) {
    switch (e.tipo) {
      case 'tu': {
        mostrarSiNo(false);
        if (e.origen !== 'pc') {
          const i = locales.findIndex(x => x.t === normal(e.texto) && Date.now() - x.at < 120000);
          if (i >= 0) { locales.splice(i, 1); break; }
        }
        burbuja('tu', e.texto, e.t, e.origen === 'pc' ? 'pc' : '');
        break;
      }
      case 'dice':
        pensandoEnCharla(false);
        quitarDelGlobo(e.texto);       // 1.15: si ya se había puesto desde el globo largo, no se repite
        burbuja('claudia', e.texto, e.t);
        break;
      case 'estado':
        estado = e;
        pintarFase();
        pintarGlobo();
        chibiPronto();
        break;
      case 'pregunta':
        mostrarSiNo(true, e.opciones);
        break;
      case 'huella_desafio':          // 1.33 (02-12): Claudia pide la huella para algo muy delicado
        desafioHuella(e);
        break;
      case 'huella_registrada':       // 1.33: el usuario dijo "sí" en el PC
        if (hzRegistrando) { hzRegistrando = false; toast('✔ Huella registrada en el PC', 4000); }
        if (pantallaActual === 'ajustes') pintarHuella();
        break;
      case 'enlaces':                 // 15-11 (1.10): "mándamelo al celular"
        pensandoEnCharla(false);
        burbujaEnlaces(e.texto, e.enlaces, e.t);
        break;
      case 'aviso':
        if (e.compat_enlaces) break;  // 15-11: copia en texto para la app vieja (esta ya lo mostró como "enlaces")
        burbuja('claudia', '🔔 ' + e.texto, e.t);
        break;
      case 'sonar':
        sistema('Claudia está haciendo sonar el celular');
        break;
      case 'buzon':                   // 15-11 tarde (1.11): llegó algo al buzón del PC (NO va a la charla)
        if (e.id) buzonEventos.add(String(e.id));
        if (pantallaActual === 'buzon') cargarBuzon(true).then(ok => { if (ok && e.id) { buzonNuevosAlAbrir.add(String(e.id)); pintarBuzon(); } });
        else { toast('📬 Nuevo en el buzón: ' + (e.titulo || 'un mensaje'), 4000); pintarMarcaBuzon(); buzonT = 0; }
        break;
      case 'ventilador':              // 15-11 (1.12): señal del ventilador (la transmite Java) / estado de la búsqueda
      case 'ventilador_estado':
        ventEvento(e);
        break;
      case 'calendario':              // 19-11 (1.14): plan de la semana nuevo o tarea marcada en otro lado
        Object.keys(calMem).forEach(k => { calMem[k].t = 0; });
        if (pantallaActual === 'calendario') cargarCalendario(false);
        break;
      case 'calendario_reunion':      // 21-11 (1.17): terminó "Preparar con más detalle" en el PC
        eventoReunionCal(e);
        break;
      case 'ofertas':                 // 11-11 (1.6): terminó una actualización de ofertas
        if (pantallaActual === 'ofertas') cargarOfertas(true);
        else ofertasT = 0;
        break;
    }
  },
  _conexion(c) {
    const antes = conexion.conectado;
    conexion = c;
    pintarConexion();
    if (c.conectado && !antes) { chibiPronto(); botonesCargados = false; if (CONT_DE_PANTALLA[pantallaActual]) cargarBotones(); cargarBuzon(true); setTimeout(revisarHuella, 600); }   // 1.33: huella pendiente
    if (!c.conectado && antes) chibiPronto();
  },
  _audio(d) {
    sonandoCel = !!d.sonando;
    $('#callar').classList.toggle('oculto', !sonandoCel);
    pintarFase();
    if (sonandoCel) { if (!(desdePc && desdePc.baile && conexion.conectado)) ponerChibi(cuadrosLocales()); if (conexion.conectado) chibiPronto(); }   // 1.26: un baile sigue bailando
    else { claveChibi = ''; if (desdePc && conexion.conectado) chibiPronto(); else ponerChibi(cuadrosLocales()); }
  },
  _alarma(d) { if (!d.activa && d.encontrado) sistema('¡Lo encontraste! ♪'); },
  emparejado: trasEmparejar,
  grabando(d) {
    if (!d.ok) {
      grabando = false;
      clearInterval(relojT);
      mic.classList.remove('grabando');
      micZona.classList.remove('grabando');
      ayudaMic(d.error || 'No pude usar el micrófono');
    }
  },
  enviando_voz() {
    mic.classList.add('enviando');
    placeholderVoz = burbuja('tu', '🎤 …', 0, 'pendiente');
  },
  voz(d) {
    mic.classList.remove('enviando');
    if (d.cancelado) { ayudaMic('Mantén apretado para hablar'); return; }
    if (!d.ok) {
      ayudaMic(d.corto ? d.error : 'Mantén apretado para hablar');
      if (placeholderVoz) { placeholderVoz.classList.remove('pendiente'); placeholderVoz.classList.add('fallo'); placeholderVoz.querySelector('.tx').textContent = '🎤 No llegó'; placeholderVoz.querySelector('.hora').textContent = d.error || ''; placeholderVoz = null; }
      else if (d.error && !d.corto) toast(d.error);
      return;
    }
    ayudaMic('Mantén apretado para hablar');
    const texto = (d.texto || '').trim();
    if (placeholderVoz) {
      placeholderVoz.classList.remove('pendiente');
      placeholderVoz.querySelector('.tx').textContent = texto ? '🎤 ' + texto : '🎤 (no se entendió)';
      placeholderVoz = null;
    }
    if (texto) { locales.push({ t: normal(texto), at: Date.now() }); pensandoEnCharla(true); }
  },
  permisos() {
    info = JSON.parse(N.info());
    if (pantallaActual === 'ajustes') pintarAjustes();
    if (info.emparejado) pedirPermisosExtra();
  },
  volvi() {
    info = JSON.parse(N.info());
    if (pantallaActual === 'ajustes') pintarAjustes();
    if (info.emparejado && Date.now() - buzonT > 15000) cargarBuzon(true);   // 1.11: marca del Buzón al volver
    if (pantallaActual === 'pc') abrirPc();                                  // 1.13: vuelve a refrescar
    if (pantallaActual === 'aire') abrirAire();                              // 1.23: el aire también
    if (pantallaActual === 'consolas') abrirConsolas();                      // 1.24: consolas (1.25: huella solo si el PC la pide)
    setTimeout(revisarAquiEstoy, 1200);                                      // 1.18: lo que falta para "¡Aquí estoy!"
    if (pantallaActual === 'dieta') abrirDieta();                            // 1.36: la dieta también
    if (pantallaActual === 'control' && !ctAbriendo) abrirControl();         // 1.34: teclado y mouse (reconecta si la sesión sigue)
    if (!hzMostrando && !Object.keys(hzNativos).length) setTimeout(revisarHuella, 500);   // 1.33: huella pedida con la app cerrada
  },
  me_fui() { pararPc(); pararAire(); pararControl(); pararConsolas(csHuellaEntrar && !huellaPendiente()); },   // 1.25: sin huella al entrar, al volver sigue en la misma consola; 1.13: la app pasó a segundo plano (MainActivity.onPause); 1.23: + aire; 1.24: consolas se bloquean (salvo durante la huella)
  huella(d) { huellaLista(d); },           // 1.24: resultado de la huella/PIN (Puente.huella)
  huella_firma(d) { hzListo(d); },         // 1.33: firma del desafío con la huella (Puente.huellaFirmar)
  huella_registro(d) { hzListo(d); },
  control(d) { ctNativo(d); },             // 1.34: WebSocket del teclado y mouse (ControlRemoto.java)      // 1.33: llave nueva + prueba (Puente.huellaRegistrar)
  accion(d) { hacerAccion(d.accion); },
  async cambiar_pc(d) {
    const r = await dialogo('¿Cambiar de PC?', 'Te pidieron conectar este celular a ' + (d.nombre_pc || 'otro PC') + ' (' + d.direccion + '). ¿Lo cambio?', [{ texto: 'No', valor: false }, { texto: 'Sí, cambiar', valor: true, clase: 'principal' }]);
    N.aceptarCambio(!!r);
  },
};
window.alNativo = (tipo, s) => {
  let d = {};
  try { d = JSON.parse(s); } catch (e) { /* nada */ }
  const f = manejar[tipo];
  if (f) { try { f(d); } catch (e) { console.log('alNativo ' + tipo + ': ' + e); } }
};

function hacerAccion(a) {
  if (!a || !info.emparejado) return;
  if (a === 'hablar') { mostrar('claudia'); setTimeout(() => empezarGrabar(true), 300); }
  else if (a === 'escribir') { mostrar('claudia'); setTimeout(() => $('#txt').focus(), 300); }
  else if (a === 'botones') mostrar('botones');
  else if (a === 'buzon') mostrar('buzon');      // 1.11: notificación "Nuevo en el buzón"
  else if (a === 'calendario') mostrar('calendario');   // 1.14
  else if (EN_BARRA.includes(a) || EN_MAS.includes(a)) mostrar(a);   // 1.22: cualquier pantalla (p. ej. "luces", "vent")
}

// ---------------------------------------------------------------- arranque
(function inicio() {
  const d = JSON.parse(N.inicio());
  info = d.info || {};
  conexion = info.conexion || { conectado: false };
  incluidas = new Set((d.chibi_incluidas || []).map(n => n.toLowerCase()));
  if (d.estado) estado = d.estado;
  ponerTamano(tamanoClaudia(), false);        // 1.15: tamaño de Claudia guardado (antes del historial y el globo)
  pintarHistorial(d.historial || []);
  pintarConexion();
  ponerChibi(cuadrosLocales());
  if (!info.emparejado) mostrar('emparejar');
  else { mostrar(pantallaInicial()); chibiPronto(); }   // 1.22: abre en la última pestaña
  buzonDatos = bzLeer(BZ_CACHE, null);   // 1.11: marca del botón Buzón con lo último bajado (se refresca al conectar)
  pintarMarcaBuzon();
  if (info.emparejado) setTimeout(() => cargarBuzon(true), 800);
  if (info.emparejado) setTimeout(revisarAquiEstoy, 2500);   // 1.18: "¡Aquí estoy!" sobre la pantalla de bloqueo
  if (info.emparejado) setTimeout(revisarHuella, 1800);      // 1.33: abierta desde el aviso "Confirma con tu huella"
  if (d.cambiar_pc) manejar.cambiar_pc(d.cambiar_pc);
  if (d.accion) hacerAccion(d.accion);
})();
