// Mascotas de Claudia (11-11, respaldos _antes_mascotas_20261111; docs\HISTORIAL_TECNICO.md "Mascotas de Claudia").
// Solo chibi (el 3D no se toca). A veces (estado_vivo "mascotas".cada_min, ~45 min) aparece junto a la chibi una
// mascota chica (gatito o puerro con carita; murciélago con Claudia, dragoncito con Claudia): entra caminando
// desde el borde de la ventana, se sienta, juega, a veces se duerme o se estira, la chibi la mira o la "acaricia"
// (cara feliz + corazones) y se va. Clic sobre la mascota = reacción (pose "reaccion" + saltito, sonido corto si
// Claudia manda uno) y aClaudia('mascota_<tipo>') -> Claudia dice una frase corta sin tokens (mascotas.py).
// Nunca aparece si la chibi canta, baila, suena música, habla, piensa, duerme, la arrastran o está arriba; con
// juego o transmisión Claudia manda {"pausa": true} y sin la clave (config "mascotas" false) no sale.
// Imágenes: avatar3d\chibi\mascotas\<tipo>\caminando_1, caminando_2, sentado[_2], jugando[_2], dormido, reaccion,
// feliz, estirando (.png 512x512, la mascota abajo al centro). Sin caminando_1 + sentado, ese tipo no sale.
// La ventana crece de lado solo mientras hay mascota (ex()); los clics fuera de la mascota pasan como siempre.
// 25-11 (_antes_fondos): + gatito (atigrado / blanco con moño), conejo, zorro y pajaro (azul / pollito): SIMPLES, ver abajo.

export const TIPOS = ['gato', 'puerro', 'murcielago', 'dragon', 'gatito', 'conejo', 'zorro', 'pajaro'];
// qué mascotas acompañan a cada personaje (la primera con imágenes es la "suya"; el resto sale a veces)
export const DE_PERSONAJE = { claudia: ['gato', 'puerro'], claudia: ['dragon', 'gato'], claudia: ['murcielago', 'gato'],
 claudia: ['gato'], claudia: ['gato'], claudia: ['gato'], claude: ['gato'] };
// 25-11 (_antes_fondos): mascotas SIMPLES (ComfyUI): una sola pose por variante (sentado.png = variante 1,
// sentado_2.png = variante 2: dos animalitos distintos). Entran y se van a saltitos, juegan con brinquitos y la
// variante se elige al aparecer (no cambia a mitad de la visita). Salen de visita con cualquier personaje, como "otras".
export const SIMPLES = ['gatito', 'conejo', 'zorro', 'pajaro'];
const VUELA = { murcielago: true, pajaro: true }; // camina volando (más arriba, aleteo)
const POSES_QUIETA = ['sentado', 'jugando', 'sentado', 'estirando', 'jugando', 'feliz', 'dormido'];
const RESPALDO = { feliz: 'sentado', reaccion: 'feliz', estirando: 'sentado', dormido: 'sentado', jugando: 'sentado' };

export function crearMascotas(api) {
 const { J, log, escena } = api;
 // capa propia (detrás de la chibi: la chibi va delante si se cruzan)
 const caja = document.createElement('div');
 caja.id = 'mascota';
 Object.assign(caja.style, { position: 'absolute', display: 'none', pointerEvents: 'none', transformOrigin: '50% 100%', willChange: 'transform, opacity' });
 const sombra = document.createElement('div');
 Object.assign(sombra.style, { position: 'absolute', display: 'none', pointerEvents: 'none', borderRadius: '50%',
 background: 'radial-gradient(ellipse at center, rgba(0,0,0,.32) 0%, rgba(0,0,0,.14) 55%, rgba(0,0,0,0) 72%)' });
 const img = document.createElement('img');
 img.alt = '';
 Object.assign(img.style, { position: 'absolute', inset: '0', width: '100%', height: '100%', pointerEvents: 'none' });
 img.draggable = false;
 caja.appendChild(img);
 const corazones = document.createElement('div');
 Object.assign(corazones.style, { position: 'absolute', left: '0', top: '0', width: '100%', height: '100%', pointerEvents: 'none', overflow: 'visible' });
 caja.appendChild(corazones);
 const antes = document.getElementById('cuerpo2') || document.getElementById('cuerpo');
 escena.insertBefore(sombra, antes);
 escena.insertBefore(caja, antes);

 // ---------------------------------------------------------------- imágenes (chibi\mascotas\<tipo>\*.png)
 const imgs = {}; // imgs.gato.sentado = [url...]
 let firma = '', cargando = null;
 async function cargar() {
 if (cargando) return cargando;
 cargando = (async () => {
 let lista = {};
 try { lista = (await J.chibiLista()) || {}; } catch (e) { }
 const mias = Object.keys(lista).filter(a => a.startsWith('mascotas/')).sort();
 const f = mias.map(a => a + ':' + lista[a]).join('|');
 if (f === firma) return;
 firma = f;
 const viejas = [];
 for (const t in imgs) for (const p in imgs[t]) viejas.push(...imgs[t][p]);
 for (const t in imgs) delete imgs[t];
 for (const a of mias) {
 const m = /^mascotas\/([a-z]+)\/([a-z]+?)(?:_(\d+))?\.png$/i.exec(a);
 if (!m || !TIPOS.includes(m[1])) continue;
 try {
 const datos = await J.chibiImagen(a);
 if (!datos) continue;
 const u = URL.createObjectURL(new Blob([datos], { type: 'image/png' }));
 const t = (imgs[m[1]] = imgs[m[1]] || {});
 (t[m[2]] = t[m[2]] || []).push(u);
 } catch (e) { }
 }
 for (const u of viejas) URL.revokeObjectURL(u);
 log('mascotas: ' + (Object.keys(imgs).map(t => t + ' ' + Object.keys(imgs[t]).length + ' poses').join(', ') || 'sin imágenes (chibi\\mascotas\\)'));
 })().finally(() => { cargando = null; });
 return cargando;
 }
 const listo = t => !!(imgs[t] && imgs[t].sentado && (imgs[t].caminando || SIMPLES.includes(t)));
 const simple = t => SIMPLES.includes(t) && !(imgs[t] && imgs[t].caminando);
 function poseUrls(t, p) {
 const s = imgs[t] || {};
 for (let k = p, n = 0; k && n < 4; k = RESPALDO[k], n++) if (s[k] && s[k].length) return s[k];
 return s.sentado || [];
 }

 // ---------------------------------------------------------------- máscara (clic solo sobre lo dibujado)
 const mascaras = new Map();
 function mascara(u) {
 if (mascaras.has(u)) return mascaras.get(u);
 mascaras.set(u, null);
 const im = new Image();
 im.onload = () => {
 try {
 const c = document.createElement('canvas'); c.width = c.height = 64;
 const g = c.getContext('2d'); g.drawImage(im, 0, 0, 64, 64);
 const d = g.getImageData(0, 0, 64, 64).data, a = new Uint8Array(64 * 64);
 for (let i = 0; i < a.length; i++) a[i] = d[i * 4 + 3];
 mascaras.set(u, a);
 } catch (e) { mascaras.set(u, 'todo'); }
 };
 im.src = u;
 return null;
 }
 function encima(px, py) {
 if (!vis || vis.etapa === 'fin' || !img.src) return false;
 const r = img.getBoundingClientRect();
 if (px < r.left || px > r.right || py < r.top || py > r.bottom) return false;
 const m = mascara(img.src);
 if (!m || m === 'todo') return true;
 let u = (px - r.left) / r.width; if (vis.flip < 0) u = 1 - u;
 const i = Math.min(63, Math.floor(u * 64)), j = Math.min(63, Math.floor((py - r.top) / r.height * 64));
 for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) {
 const ii = i + a, jj = j + b;
 if (ii >= 0 && ii < 64 && jj >= 0 && jj < 64 && m[jj * 64 + ii] > 20) return true;
 }
 return false;
 }

 // ---------------------------------------------------------------- configuración (estado_vivo "mascotas")
 let cfg = null; // null = apagadas; {pausa} = juego/transmisión; {cada_min, dur_s, son}
 let llamadaVista = 0, llamada = null; // llamada = {tipo, hasta}
 let proxima = 0; // performance.now()/1000 de la próxima visita sola
 const programar = (ahora, primera) => {
 const cada = Math.max(5, Math.min(600, Number(cfg && cfg.cada_min) || 45)) * 60;
 proxima = ahora + (primera ? cada * (0.3 + Math.random() * 0.4) : cada * (0.75 + Math.random() * 0.5));
 };
 function estado(d) {
 const m = d && typeof d.mascotas === 'object' && d.mascotas ? d.mascotas : null;
 const antes = cfg;
 cfg = m;
 const ahora = performance.now() / 1000;
 if (m && !m.pausa && !m.apagadas && (!antes || antes.pausa || antes.apagadas || !proxima)) programar(ahora, !proxima);
 const t = Number(m && m.llamar) || 0;
 if (t && t !== llamadaVista) {
 llamadaVista = t;
 if (Date.now() / 1000 - t < 60) {
 llamada = { tipo: TIPOS.includes(m.tipo) ? m.tipo : '', hasta: ahora + 40 };
 log('mascotas: te la llamaron (' + (llamada.tipo || 'la suya') + ')');
 }
 }
 if (vis && vis.etapa !== 'sale' && vis.etapa !== 'fin' && (!m || m.pausa || (m.apagadas && !vis.llamada))) irse('apagadas o en pausa');
 }

 // ---------------------------------------------------------------- visita
 let vis = null; // {tipo, lado, x (px desde el centro de la chibi), etapa, ...}
 let exActual = 0;
 const P = () => Math.round(api.medidas().S * 0.42);
 const sitio = () => api.medidas().S * 0.6; // centro de la mascota sentada, desde el centro de Claudia
 const borde = () => api.medidas().S * 1.2; // de dónde entra / hacia dónde se va
 function elegirTipo(pedido) {
 const pj = api.personaje();
 const ops = [...(DE_PERSONAJE[pj] || DE_PERSONAJE.claudia), ...SIMPLES].filter(listo);
 if (pedido && listo(pedido)) return pedido;
 if (!ops.length) return TIPOS.find(listo) || '';
 // la "suya" 2 de cada 3 veces
 return ops.length > 1 && Math.random() < 0.34 ? ops[1 + Math.floor(Math.random() * (ops.length - 1))] : ops[0];
 }
 function elegirLado() {
 const M = api.medidas(), a = M.win.area, cx = M.win.x + M.baseW / 2;
 if (cx + borde() + P() > a.x + a.width) return -1;
 if (cx - borde() - P() < a.x) return 1;
 return Math.random() < 0.5 ? -1 : 1;
 }
 function aparecer(ahora, tipo, porLlamada) {
 tipo = elegirTipo(tipo);
 if (!tipo) { log('mascotas: no hay imágenes en chibi\\mascotas\\ (no sale ninguna)'); return false; }
 const lado = elegirLado();
 const dur = Math.max(30, Math.min(300, Number(cfg && cfg.dur_s) || 60 + Math.random() * 60));
 vis = { tipo, lado, x: lado * borde(), etapa: 'entra', desde: ahora, hasta: ahora + dur, pose: 'caminando', poseHasta: 0,
 frame: 0, frameT: 0, flip: 1, alfa: 0, salto: null, gesto: false, llamada: !!porLlamada, u: '',
 variante: Math.floor(Math.random() * 2), simple: simple(tipo) };
 caja.style.display = sombra.style.display = 'block';
 exActual = Math.max(0, Math.round(borde() + P() / 2 - api.medidas().baseW / 2 + 4)); // la ventana crece desde ya
 log('mascotas: aparece ' + tipo + (porLlamada ? ' (la llamaste)' : '') + ' por la ' + (lado > 0 ? 'derecha' : 'izquierda'));
 return true;
 }
 function irse(motivo) {
 if (!vis || vis.etapa === 'sale' || vis.etapa === 'fin') return;
 vis.etapa = 'sale'; vis.pose = 'caminando';
 log('mascotas: se va (' + motivo + ')');
 }
 function quitar() {
 vis = null;
 caja.style.display = sombra.style.display = 'none';
 img.removeAttribute('src');
 corazones.textContent = '';
 }
 function ponerPose(p, ahora, dur) { vis.pose = p; vis.poseHasta = ahora + dur; vis.frame = 0; vis.frameT = ahora; vis.frame0 = Math.floor(Math.random() * 10); }
 function siguientePose(ahora) {
 const libre = api.libre();
 if (api.dormida()) return ponerPose('dormido', ahora, 30);
 if (!libre) return ponerPose('sentado', ahora, 6); // ella habla o piensa: quietita, sin jugar
 let p = POSES_QUIETA[Math.floor(Math.random() * POSES_QUIETA.length)];
 if (p === vis.pose) p = 'sentado';
 ponerPose(p, ahora, p === 'jugando' ? 6 + Math.random() * 5 : p === 'dormido' ? 12 + Math.random() * 10
 : p === 'estirando' || p === 'feliz' ? 2.5 : 7 + Math.random() * 8);
 // a veces la chibi la mira o la acaricia (1 vez por visita, como mucho 2)
 if (libre && vis.gestos < 2 && Math.random() < 0.4) {
 vis.gestos++;
 if (Math.random() < 0.5) { api.mirar(vis.lado); }
 else { api.acariciar(vis.lado); ponerPose('feliz', ahora, 2.8); latir(4); }
 }
 }
 function latir(n) { // corazoncitos sobre la mascota (acariciada o al clic)
 const T = P();
 for (let i = 0; i < n; i++) {
 const s = document.createElement('span');
 s.textContent = '♥';
 Object.assign(s.style, { position: 'absolute', left: Math.round(T * (0.3 + Math.random() * 0.4)) + 'px', top: Math.round(T * 0.15) + 'px',
 font: '700 ' + Math.round(T * 0.22) + 'px "Segoe UI", sans-serif', color: ['#ff5fa2', '#39c5bb', '#ff8cc6'][i % 3], opacity: '0' });
 corazones.appendChild(s);
 const a = s.animate([{ transform: 'translate(0,0) scale(.6)', opacity: 0 }, { transform: 'translate(0,-' + Math.round(T * 0.2) + 'px) scale(1)', opacity: 1, offset: 0.3 },
 { transform: 'translate(' + Math.round((Math.random() - 0.5) * T * 0.4) + 'px,-' + Math.round(T * 0.6) + 'px) scale(.8)', opacity: 0 }],
 { duration: 1100 + i * 180, delay: i * 160, easing: 'ease-out' });
 a.onfinish = () => s.remove();
 }
 }
 let audio = null, audioRuta = '';
 function sonar(tipo) {
 const son = cfg && cfg.son && typeof cfg.son[tipo] === 'string' ? cfg.son[tipo] : '';
 if (!son) return; // sin archivo de sonido: solo la reacción
 try {
 if (!audio || audioRuta !== son) { audioRuta = son; audio = new Audio('file:///' + encodeURI(son.replace(/\\/g, '/')).replace(/#/g, '%23')); }
 audio.volume = 0.35; audio.currentTime = 0;
 const p = audio.play(); if (p && p.catch) p.catch(() => {});
 } catch (e) { }
 }
 let clicT = 0;
 function clic(px, py) {
 if (!encima(px, py)) return false;
 const ahora = performance.now() / 1000;
 if (ahora - clicT < 0.8) return true; // anti-rebote (no manda 2 frases)
 clicT = ahora;
 if (vis.etapa === 'sale') { vis.etapa = 'quieta'; vis.hasta = Math.max(vis.hasta, ahora + 20); } // la retienes
 if (vis.etapa === 'quieta') vis.hasta = Math.max(vis.hasta, ahora + 15);
 ponerPose('reaccion', ahora, 1.6);
 vis.salto = { t0: ahora, dur: 0.45 };
 latir(2);
 sonar(vis.tipo);
 J.aClaudia('mascota_' + vis.tipo); // Claudia decide si dice algo (libre, con tope)
 log('mascotas: clic en ' + vis.tipo);
 return true;
 }

 // ---------------------------------------------------------------- cada cuadro (lo llama el bucle de chibi.js)
 function tick(ahora, dt) {
 if (!vis) {
 if (!cfg || cfg.pausa) { exActual = 0; return; }
 const libre = api.libre() && api.puedeSalir();
 if (llamada && ahora > llamada.hasta) llamada = null;
 if (!libre) return;
 if (llamada) { const t = llamada.tipo; llamada = null; cargar().then(() => { if (!vis && api.libre()) aparecer(performance.now() / 1000, t, true); }); return; }
 if (!cfg.apagadas && proxima && ahora > proxima) { programar(ahora); cargar().then(() => { if (!vis && api.libre()) aparecer(performance.now() / 1000, '', false); }); }
 return;
 }
 const M = api.medidas(), T = P();
 // llamada estando ya aquí: salta contenta y se queda un rato más
 if (llamada) { llamada = null; if (vis.etapa !== 'fin') { vis.etapa = vis.etapa === 'sale' ? 'quieta' : vis.etapa; vis.hasta = Math.max(vis.hasta, ahora + 45); ponerPose('feliz', ahora, 2); vis.salto = { t0: ahora, dur: 0.45 }; latir(3); } }
 // la chibi canta, baila, suena música, la arrastran o se fue arriba: la mascota se va
 if (vis.etapa !== 'sale' && api.ahuyenta()) irse('canta, baila o la movieron');
 if (vis.etapa === 'quieta' && ahora > vis.hasta) irse('terminó la visita');
 const vel = M.S * (vis.etapa === 'sale' && api.ahuyenta() ? 1.1 : 0.55);
 if (vis.etapa === 'entra') {
 const meta = vis.lado * sitio();
 vis.x += Math.sign(meta - vis.x) * vel * dt;
 if ((vis.lado > 0 && vis.x <= meta) || (vis.lado < 0 && vis.x >= meta)) { vis.x = meta; vis.etapa = 'quieta'; vis.gestos = 0; siguientePose(ahora); }
 } else if (vis.etapa === 'sale') {
 vis.pose = 'caminando';
 vis.x += vis.lado * vel * dt;
 if (Math.abs(vis.x) >= borde()) { quitar(); exActual = 0; return; }
 } else if (vis.etapa === 'quieta') {
 if (api.caminando()) { if (vis.pose !== 'caminando') ponerPose('caminando', ahora, 1); vis.poseHasta = ahora + 0.5; } // la sigue
 else if (ahora > vis.poseHasta) siguientePose(ahora);
 else if (api.dormida() && vis.pose !== 'dormido' && vis.pose !== 'reaccion') ponerPose('dormido', ahora, 30);
 }
 // transparencia al entrar y al salir (aparece y se pierde en el borde)
 const lejos = Math.abs(vis.x) - sitio(), tramo = borde() - sitio();
 vis.alfa = vis.etapa === 'quieta' ? 1 : Math.max(0, Math.min(1, 1 - lejos / Math.max(1, tramo)));
 // cuadro: caminar alterna sus pasos; jugar alterna jugando/jugando_2; el resto, una imagen (elegida al cambiar)
 const lista = poseUrls(vis.tipo, vis.pose);
 const anda = vis.pose === 'caminando';
 const cada = anda ? 0.22 : vis.pose === 'jugando' ? 0.55 : 99;
 if (ahora - vis.frameT > cada) { vis.frame++; vis.frameT = ahora; }
 // (25-11: las simples siempre su variante: sentado.png o sentado_2.png, elegida al aparecer)
 const u = !lista.length ? '' : vis.simple ? lista[vis.variante % lista.length]
 : lista[(anda || vis.pose === 'jugando' ? vis.frame : vis.frame0 || 0) % lista.length];
 if (u && u !== vis.u) { vis.u = u; img.src = u; mascara(u); }
 // dibujo de perfil mirando a la derecha: al moverse hacia la izquierda se espeja; quieta mira hacia la chibi
 const haciaIzq = vis.etapa === 'entra' ? vis.lado > 0 : vis.etapa === 'sale' ? vis.lado < 0 : anda ? api.direccion() < 0 : vis.lado > 0;
 vis.flip = haciaIzq ? -1 : 1;
 const vuela = VUELA[vis.tipo] && (anda || vis.pose === 'reaccion');
 let y = 0;
 if (anda && vis.simple) y = -Math.abs(Math.sin(ahora * Math.PI / 0.32)) * T * (vuela ? 0.1 : 0.14) - (vuela ? T * 0.4 : 0); // 25-11: a saltitos
 else if (anda) y = -Math.abs(Math.sin(ahora * Math.PI / 0.22)) * T * (vuela ? 0.08 : 0.03) - (vuela ? T * 0.45 : 0);
 else if (vis.simple && vis.pose === 'jugando') y = -Math.max(0, Math.sin(ahora * Math.PI / 0.55)) * T * 0.08; // brinquitos
 else if (vis.simple && (vis.pose === 'feliz' || vis.pose === 'estirando') && !vis.salto && vis.saltoDe !== vis.poseHasta) {
 vis.saltoDe = vis.poseHasta; vis.salto = { t0: ahora, dur: 0.45 }; // un saltito por pose (no tiene imagen propia)
 }
 if (vis.salto) { const k = (ahora - vis.salto.t0) / vis.salto.dur; if (k >= 1) vis.salto = null; else y -= Math.sin(k * Math.PI) * T * 0.25; }
 const resp = vis.pose === 'dormido' ? 1 + 0.025 * Math.sin(ahora * 2.2) : 1 + 0.012 * Math.sin(ahora * 3.1);
 const left = Math.round(M.baseW / 2 + vis.x - T / 2), top = M.baseH - 6 - T;
 caja.style.width = caja.style.height = T + 'px';
 caja.style.left = left + 'px'; caja.style.top = top + 'px';
 caja.style.opacity = vis.alfa.toFixed(2);
 caja.style.transform = `translate(0px,${y.toFixed(1)}px) scale(${(vis.flip * (2 - resp)).toFixed(3)},${resp.toFixed(3)})`;
 img.style.transform = '';
 const ws = Math.round(T * 0.55), hs = Math.round(T * 0.1);
 Object.assign(sombra.style, { width: ws + 'px', height: hs + 'px', left: Math.round(left + (T - ws) / 2) + 'px', top: (M.baseH - 6 - hs / 2) + 'px',
 opacity: (vis.alfa * (vuela ? 0.5 : 1)).toFixed(2) });
 // espacio a los lados de la ventana mientras está: lo justo para la mascota en el borde
 exActual = Math.max(0, Math.round(borde() + T / 2 - M.baseW / 2 + 4));
 }

 cargar();
 // 26-11 (_antes_revision): sin forzar con "firma + '*'" (como lalapipi_chibi.js): Windows también avisa el último
 // ACCESO a un PNG y cada aviso releía todas las mascotas (~200 veces al día en avatar3d.log). La firma ya trae la
 // fecha de cada archivo: solo se relee si algo cambió de verdad.
 J.alChibiCambio(() => { if (!vis) cargar(); });
 // para pruebas (pruebas\mascotas\simular.mjs) y para mirar desde la consola
 return { tick, estado, clic, encima, ex: () => (vis ? exActual : 0), cargar, hay: () => !!vis, visita: () => vis,
 anda: () => !!vis && (vis.etapa !== 'quieta' || vis.pose === 'caminando' || vis.pose === 'jugando' || !!vis.salto),
 aparecer: (t) => aparecer(performance.now() / 1000, t || '', true), irse, imgs };
}
