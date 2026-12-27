// Instrumentos en las partes instrumentales de las canciones (27-11, _antes_instrumentos; docs\HISTORIAL_TECNICO.md
// "Instrumentos en las partes instrumentales (27-11)").
// Mientras Claudia (o Claudia, o las dos a dúo) canta una canción suya, Claudia publica en estado_vivo "canto_instr":
// "guitarra" | "teclado" | ... en los tramos SIN VOZ de la canción (intro, solos, puentes, final; los calcula
// canto_envolvente.tramos_instrumentales con la envolvente de la voz, que se conoce entera: entra tras 2 s sin voz y
// sale 0,3 s ANTES de que vuelva la voz). Ahí la chibi "toca" ese instrumento con los cuadros
// chibi\instrumentos\<pj>\<instrumento>\01..NN.png (pj = claudia | claudia | claudia | claudia | claudia | claude...)
// en bucle: al pulso de la música si hay ritmo (ritmo.py, 2 cuadros por golpe), si no a FPS_SIN_RITMO cuadros por
// segundo. Si falta el instrumento pedido usa otro que esa chibi tenga (primero la guitarra); si no tiene NINGUNO,
// imagen() = null y la chibi sigue EXACTAMENTE como antes (micrófono, cantando\). Los cuadros no se precargan: se
// leen al empezar cada canción (main.js lista chibi\instrumentos\<pj>\<instrumento>\ al pedir la lista).
export const RX_CUADRO = /^instrumentos\/([a-z0-9_]+)\/([a-z0-9_]+)\/(\d+)\.png$/i;
export const FPS_SIN_RITMO = 7;
export const CUADROS_POR_GOLPE = 2;
export const MIN_CUADROS = 2; // con 1 solo cuadro no "toca": no se usa

// {pj: {instrumento: [archivo relativo, ...] en orden 01..NN}} (puro)
export function indice(lista) {
 const out = {};
 const nums = {};
 for (const a of Object.keys(lista || {})) {
 const m = RX_CUADRO.exec(a);
 if (!m) continue;
 const pj = m[1].toLowerCase(), ins = m[2].toLowerCase();
 ((out[pj] ||= {})[ins] ||= []).push(a);
 nums[a] = parseInt(m[3], 10) || 0;
 }
 for (const pj in out) {
 for (const ins in out[pj]) {
 out[pj][ins].sort((x, y) => nums[x] - nums[y]);
 if (out[pj][ins].length < MIN_CUADROS) delete out[pj][ins];
 }
 if (!Object.keys(out[pj]).length) delete out[pj];
 }
 return out;
}

// instrumento que de verdad toca esa chibi (puro): el pedido; si no lo tiene, la guitarra; si no, el primero que
// tenga (orden alfabético); si no tiene ninguno, ''.
export function elegirInstrumento(idx, pj, pedido) {
 const t = (idx || {})[pj] || {};
 const p = String(pedido || '').toLowerCase();
 if (p && t[p]) return p;
 if (t.guitarra) return 'guitarra';
 const ks = Object.keys(t).sort();
 return ks.length ? ks[0] : '';
}

// número de cuadro (0..n-1) en el momento `ahoraS` (segundos del reloj de Windows) (puro).
// ritmo = {periodo, t_golpe} (pulso de ritmo.py) o null: sin ritmo, FPS_SIN_RITMO cuadros por segundo.
export function cuadroEn(n, ahoraS, ritmo) {
 if (!(n > 0)) return 0;
 let x;
 if (ritmo && Number(ritmo.periodo) > 0.2 && Number(ritmo.periodo) < 2) {
 x = (ahoraS - (Number(ritmo.t_golpe) || 0)) / Number(ritmo.periodo) * CUADROS_POR_GOLPE;
 } else {
 x = ahoraS * FPS_SIN_RITMO;
 }
 const k = Math.floor(x);
 return ((k % n) + n) % n;
}

export function crearInstrumentos({ J, log = () => { } } = {}) {
 let idx = {}, urls = {}, cargando = null, cargadoT = 0, decod = [];

 // lee la lista y prepara las URL de todos los cuadros que haya (pocos: 1-3 instrumentos x ~8 cuadros por chibi)
 async function cargar() {
 if (cargando) return cargando;
 cargando = (async () => {
 let lista = {};
 try { lista = (await J.chibiLista()) || {}; } catch (e) { log('instrumentos: no pude listar: ' + (e && e.message || e)); }
 const nuevo = indice(lista);
 const nuevasUrls = {};
 for (const pj in nuevo) {
 for (const ins in nuevo[pj]) {
 for (const a of nuevo[pj][ins]) {
 let u = urls[a] || null;
 try {
 if (!u && J.chibiUrl) u = J.chibiUrl(a, lista[a]);
 else if (!u) { const datos = await J.chibiImagen(a); if (datos) u = URL.createObjectURL(new Blob([datos], { type: 'image/png' })); }
 } catch (e) { u = null; }
 if (!u) continue;
 if (!urls[a] && typeof Image !== 'undefined') { // decodificada antes de usarla (sin parpadeo)
 const im = new Image(); im.src = u;
 try { if (im.decode) await im.decode(); } catch (e) { }
 decod.push(im);
 }
 nuevasUrls[a] = u;
 }
 }
 }
 for (const a in urls) if (!nuevasUrls[a] && urls[a].startsWith('blob:')) try { URL.revokeObjectURL(urls[a]); } catch (e) { }
 urls = nuevasUrls; idx = nuevo; cargadoT = Date.now();
 decod = decod.slice(-200);
 const res = Object.keys(idx).map(pj => pj + ': ' + Object.keys(idx[pj]).map(i => i + ' ' + idx[pj][i].length).join(', '));
 if (res.length) log('instrumentos: ' + res.join(' · '));
 })().finally(() => { cargando = null; });
 return cargando;
 }
 // al empezar a cantar: relee (cuadros nuevos entran sin reabrir Claudia); como mucho cada 20 s
 function preparar() { if (!cargando && Date.now() - cargadoT > 20000) cargar(); }
 function hay(pj) { return !!elegirInstrumento(idx, pj, ''); }
 // URL del cuadro que toca `pj` ahora con el instrumento `pedido`, o null (sin cuadros: micrófono como siempre)
 function imagen(pj, pedido, ahoraS, ritmo) {
 const ins = elegirInstrumento(idx, pj, pedido);
 if (!ins) return null;
 const cs = idx[pj][ins];
 const u = urls[cs[cuadroEn(cs.length, ahoraS, ritmo)]];
 return u || null;
 }
 return { cargar, preparar, hay, imagen, instrumento: (pj, pedido) => elegirInstrumento(idx, pj, pedido), indice: () => idx };
}
