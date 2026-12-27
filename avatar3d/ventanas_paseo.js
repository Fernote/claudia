// Claudia pasea por las ventanas de la 2.ª pantalla (12-11, respaldos _antes_ventanas_20261112; docs\HISTORIAL_TECNICO.md
// "Claudia pasea por las ventanas"; idea 13 de informes\ideas_github_asistentes_20261112.md, estilo Shimeji). Solo chibi.
// De vez en cuando (config "ventanas_paseo_cada_min", 15) la chibi camina por el suelo hasta una ventana abierta EN SU
// pantalla (nunca la principal), trepa por el costado (o salta, si no hay imágenes de trepar), se sienta en el borde de
// arriba, saluda, se asoma, se cuelga o camina un poco por el borde, y al rato se baja de un salto. Si la ventana se
// mueve, se cierra, se minimiza o la tapan, se cae (cayendo -> aterriza) y vuelve al suelo. Las ventanas solo se LEEN
// (Claudia: ventanas_paseo.py -> tmp\ventanas_paseo.json -> main.js -> orden "ventanas"); nunca se mueven ni se tocan.
// Nunca sale con juego, transmisión, concentración, modo espera (Claudia manda "pausa"), ni si habla, piensa, canta,
// escucha, duerme, está quieta ("quédate quieta"), arriba, sentada a pedido, con música, mascota o de noche.
// Imágenes (opcionales): chibi\[<pj>\][<ropa>|<personalidad>\]ventanas\ sentada_borde_1/2, colgando_1/2, trepando_1/2,
// cayendo, aterriza, asomada, saluda_borde (.png 512x512 como las demás). Sin ellas: sentada de siempre en el borde,
// salto en vez de trepar, sin colgarse/asomarse/saludar. Con un disfraz sin imágenes propias NO usa las de la ropa
// normal (no se mezcla la ropa): usa su sentada.

export const POSES = ['sentada_borde', 'colgando', 'trepando', 'cayendo', 'aterriza', 'asomada', 'saluda_borde'];
// dónde toca el borde cada pose (fracción de la figura, de arriba a abajo): sentada en el borde con las piernas
// colgando = a la altura de la cola; colgando = las manos arriba; asomada = el pecho/brazos sobre el borde
// (medido en las imágenes del 12-11: el borde dibujado queda a ~73 % en sentada/saluda, en los antebrazos en asomada)
const CONTACTO = { sentada_borde: 0.72, saluda_borde: 0.73, asomada: 0.85, colgando: 0.03 };
const TREPA_X = 0.43, TREPA_MANOS = 0.06; // trepando_N: la pared (costado de la ventana) a 0,93 del ancho; manos arriba
const VEL_IR = 75, VEL_BORDE = 40; // px/s caminando al ir y por el borde
export const ESTADOS = ['ir', 'trepa', 'sube', 'salto', 'borde', 'cae', 'aterriza'];

export function crearPaseoVentanas(api) {
 const { J, log } = api;
 // ---------------------------------------------------------------- imágenes
 const imgs = {}; // imgs['claudia/playa/'].sentada_borde = [url...]
 const cajas = new Map(); // url -> {y0, y1} (lo opaco, 0-1)
 let firma = '', cargando = null;
 function caja(u) {
 if (cajas.has(u)) return cajas.get(u);
 cajas.set(u, null);
 if (typeof Image === 'undefined' || typeof document === 'undefined' || !document.createElement) return null;
 try {
 const im = new Image();
 im.onload = () => {
 try {
 const c = document.createElement('canvas'); c.width = c.height = 64;
 const g = c.getContext('2d'); g.drawImage(im, 0, 0, 64, 64);
 const d = g.getImageData(0, 0, 64, 64).data;
 let y0 = 64, y1 = -1;
 for (let j = 0; j < 64; j++) for (let i = 0; i < 64; i++) if (d[(j * 64 + i) * 4 + 3] > 30) { if (j < y0) y0 = j; y1 = j; }
 cajas.set(u, y1 >= y0 ? { y0: y0 / 64, y1: (y1 + 1) / 64 } : null);
 } catch (e) { }
 };
 im.src = u;
 } catch (e) { }
 return null;
 }
 async function cargar() {
 if (cargando) return cargando;
 cargando = (async () => {
 let lista = {};
 try { lista = (await J.chibiLista()) || {}; } catch (e) { }
 const mias = Object.keys(lista).filter(a => /(^|\/)ventanas\/[^/]+\.png$/i.test(a)).sort();
 const f = mias.map(a => a + ':' + lista[a]).join('|');
 if (f === firma) return;
 firma = f;
 const viejas = [];
 for (const p in imgs) { for (const k in imgs[p]) viejas.push(...imgs[p][k]); delete imgs[p]; }
 for (const a of mias) {
 const m = /^(.*?)ventanas\/([a-z_]+?)(?:_(\d+))?\.png$/i.exec(a);
 if (!m || !POSES.includes(m[2].toLowerCase())) continue;
 try {
 const datos = await J.chibiImagen(a);
 if (!datos) continue;
 const u = URL.createObjectURL(new Blob([datos], { type: 'image/png' }));
 const g = (imgs[m[1]] = imgs[m[1]] || {});
 (g[m[2].toLowerCase()] = g[m[2].toLowerCase()] || []).push(u);
 caja(u);
 } catch (e) { }
 }
 for (const u of viejas) { try { URL.revokeObjectURL(u); } catch (e) { } cajas.delete(u); }
 log('ventanas: ' + (Object.keys(imgs).map(p => (p || 'claudia/') + ' ' + Object.keys(imgs[p]).length + ' poses').join(', ')
 || 'sin imágenes propias (chibi\\<pj>\\ventanas\\): usa su sentada y salta'));
 })().finally(() => { cargando = null; });
 return cargando;
 }
 // poses del personaje/ropa de ahora: api.carpetas() = {ropa: [prefijos], pers: [prefijos], base: [prefijos]}
 function urlsDe(pose) {
 const c = api.carpetas();
 const orden = c.ropa && c.ropa.length ? c.ropa : [...(c.pers || []), ...(c.base || [])];
 for (const p of orden) if (imgs[p] && imgs[p][pose] && imgs[p][pose].length) return imgs[p][pose];
 return null;
 }

 // ---------------------------------------------------------------- datos de main.js (orden "ventanas")
 let datos = { lista: [], pausa: 'sin datos', principal: true, completa: false, cada_min: 15 }, datosT = 0;
 let proxima = null; // segundos (performance) de la próxima salida
 function programar(ahora, primera) {
 const cada = Math.max(2, Number(datos.cada_min) || 15) * 60;
 proxima = ahora + cada * (primera ? 0.3 + Math.random() * 0.4 : 0.75 + Math.random() * 0.5);
 }
 function ponerDatos(d) {
 datos = { lista: Array.isArray(d.lista) ? d.lista : [], pausa: String(d.pausa || ''), principal: !!d.principal,
 completa: !!d.completa, cada_min: Number(d.cada_min) || 15 };
 datosT = performance.now() / 1000;
 }
 const datosOk = ahora => !datos.pausa && !datos.principal && !datos.completa && ahora - datosT < 25;

 // ---------------------------------------------------------------- estado de la salida
 let st = null; // {paso, v (ventana), lado, cx, desde, hasta, pose, poseHasta, frame, dir, metaX, salto...}
 let motivoFin = '';
 const M = () => api.medidas();
 const cxDe = () => { const m = M(); return m.win.x + m.baseW / 2; };
 const caja0 = u => (u && cajas.get(u)) || { y0: 0.04, y1: 0.98 };
 // win.y para que el punto "c" (fracción de la figura) de la imagen u quede justo en el borde E
 function yPara(E, pose, u) {
 const m = M();
 if (!pose || CONTACTO[pose] === undefined) return E - m.baseH; // de pie (o su sentada de siempre)
 const b = caja0(u), c = b.y0 + CONTACTO[pose] * (b.y1 - b.y0);
 return E - (m.baseH - 6 - m.S) - c * m.S;
 }
 function valida(v, m) { // ¿sirve para sentarse? (alto suficiente y lugar arriba)
 const a = m.win.area, piso = a.y + a.height;
 return v && v.s1 - v.s0 >= m.S * 0.6 + 20 && v.y - m.baseH >= a.y + 2 && v.y <= piso - m.baseH * 0.6
 && v.s0 >= a.x - 2 && v.s1 <= a.x + a.width + 2;
 }
 function elegirVentana() {
 const m = M(), cx = cxDe(), a = m.win.area;
 const ops = datos.lista.filter(v => valida(v, m));
 if (!ops.length) return null;
 const v = ops[Math.floor(Math.random() * ops.length)];
 const trepa = urlsDe('trepando');
 // costado real de la ventana (no tapado), con lugar para trepar sin salirse de la pantalla
 const lados = [];
 if (trepa && v.s0 <= v.x + 4 && v.s0 - m.S * (TREPA_X + 0.5) >= a.x) lados.push(-1);
 if (trepa && v.s1 >= v.x + v.w - 4 && v.s1 + m.S * (TREPA_X + 0.5) <= a.x + a.width) lados.push(1);
 let lado = 0;
 if (lados.length) lado = lados.length === 1 ? lados[0] : (Math.abs(cx - v.s0) < Math.abs(cx - v.s1) ? -1 : 1);
 const dentro = x => Math.max(v.s0 + m.S * 0.3, Math.min(v.s1 - m.S * 0.3, x));
 const metaCx = lado < 0 ? v.s0 - m.S * TREPA_X : lado > 0 ? v.s1 + m.S * TREPA_X : dentro(cx);
 return { v, lado, metaCx, sentarCx: lado < 0 ? dentro(v.s0 + m.S * 0.35) : lado > 0 ? dentro(v.s1 - m.S * 0.35) : metaCx };
 }
 function salir(ahora, forzar) {
 const o = elegirVentana();
 if (!o) { if (!forzar) proxima = ahora + 60; log('ventanas: no hay una ventana buena para sentarme en esta pantalla'); return false; }
 if (api.sentadaPiso && api.sentadaPiso()) api.levantarse();
 const m = M();
 st = { paso: 'ir', v: o.v, lado: o.lado, metaCx: o.metaCx, sentarCx: o.sentarCx, desde: ahora, pose: '', frame: 0, frameT: ahora };
 api.caminarA(o.metaCx - m.baseW / 2);
 log('ventanas: voy a la ventana ' + o.v.id + (o.lado ? ' (trepo por la ' + (o.lado < 0 ? 'izquierda' : 'derecha') + ')' : ' (salto)'));
 return true;
 }
 function terminar(ahora, motivo) {
 if (st && motivo) log('ventanas: ' + motivo);
 st = null; programar(ahora, false);
 }
 function caer(ahora, motivo, suave) {
 if (!st) return;
 const m = M();
 log('ventanas: ' + (suave ? 'me bajo' : 'me caigo') + ' (' + motivo + ')');
 st = { paso: 'cae', desde: ahora, pose: 'cayendo', frame: 0, frameT: ahora, suave };
 const dir = cxDe() < m.win.area.x + m.win.area.width / 2 ? 1 : -1;
 api.caer(suave ? dir * 90 : 0, suave ? -380 : 0);
 }
 // la ventana objetivo en los datos de ahora (false si se cerró, minimizó, movió, cambió de tamaño o la taparon)
 function sigue(paso) {
 if (!st || !st.v) return false;
 const v = datos.lista.find(x => x.id === st.v.id);
 if (!v || Math.abs(v.y - st.v.y) > 4 || Math.abs(v.x - st.v.x) > 4 || Math.abs(v.w - st.v.w) > 4) return false;
 st.v.s0 = v.s0; st.v.s1 = v.s1;
 if (paso === 'ir') return true;
 if (paso === 'trepa' || paso === 'sube') return st.lado < 0 ? v.s0 <= v.x + 4 : v.s1 >= v.x + v.w - 4;
 const m = M(), cx = cxDe();
 return cx >= v.s0 - m.S * 0.1 && cx <= v.s1 + m.S * 0.1;
 }
 function ponerPose(ahora, pose, dur) { st.pose = pose; st.poseHasta = ahora + dur; st.frame = 0; st.frameT = ahora; }
 function siguientePose(ahora) {
 const m = M(), r = Math.random(), v = st.v;
 const espacio = v.s1 - v.s0 - m.S * 0.6;
 if (r < 0.18 && urlsDe('colgando')) return ponerPose(ahora, 'colgando', 5 + Math.random() * 4);
 if (r < 0.3 && urlsDe('asomada')) return ponerPose(ahora, 'asomada', 3 + Math.random() * 2);
 if (r < 0.55 && espacio > m.S * 0.8) { // camina un poco por el borde
 const cx = cxDe(), min = v.s0 + m.S * 0.3, max = v.s1 - m.S * 0.3;
 let meta = cx + (Math.random() < 0.5 ? -1 : 1) * (m.S * 0.5 + Math.random() * m.S);
 meta = Math.max(min, Math.min(max, meta));
 if (Math.abs(meta - cx) > 20) { ponerPose(ahora, 'camina', 30); st.metaX = meta; st.dir = meta > cx ? 1 : -1; return; }
 }
 if (r > 0.9 && urlsDe('saluda_borde')) return ponerPose(ahora, 'saluda_borde', 2.5);
 ponerPose(ahora, 'sentada_borde', 7 + Math.random() * 8);
 }

 // ---------------------------------------------------------------- cada cuadro
 // vigila y decide (lo llama el bucle de chibi.js después de pensar)
 function tick(ahora) {
 if (proxima === null) programar(ahora, true);
 const modo = api.modo();
 if (!st) {
 if (ahora >= proxima && datosOk(ahora) && api.libre() && !api.mascota()) {
 cargar().then(() => { if (!st && api.libre() && !api.mascota() && datosOk(performance.now() / 1000)) salir(performance.now() / 1000); });
 programar(ahora, false);
 }
 return;
 }
 if (modo === 'agarrada') return terminar(ahora, 'me agarraron');
 if (st.paso === 'ir') {
 if (modo !== 'caminando') return terminar(ahora, 'dejo el paseo (ocupada)');
 if (!datosOk(ahora) || !sigue('ir')) { st = null; programar(ahora, false); api.cancelarIr(); log('ventanas: la ventana ya no está: no voy'); }
 return;
 }
 if (st.paso === 'cae') {
 if (modo === 'parada') aterrizo(ahora); else if (modo !== 'cayendo') terminar(ahora, '');
 return;
 }
 if (st.paso === 'aterriza') { if (ahora > st.hasta || modo !== 'parada') terminar(ahora, ''); return; }
 // arriba de una ventana (trepando, subiendo, saltando o en el borde)
 if (modo === 'cayendo') { st = { paso: 'cae', desde: ahora, pose: 'cayendo', frame: 0, frameT: ahora }; return; }
 if (api.ocupada()) return caer(ahora, 'me necesitan', true);
 if (!datosOk(ahora)) return caer(ahora, datos.principal ? 'pantalla principal' : datos.pausa || 'pantalla completa', true);
 if (!sigue(st.paso)) return caer(ahora, 'la ventana se movió, se cerró o la taparon', false);
 }
 // movimiento (lo llama pensar() de chibi.js con modo 'trepando' | 'saltando' | 'ventana'); true = lo manejé
 function pensar(ahora, dt) {
 const modo = api.modo();
 if (!['trepando', 'saltando', 'ventana'].includes(modo)) return false;
 if (!st) { api.caer(0, 0); return true; } // (no debería pasar) sin salida en curso: al suelo
 const m = M(), E = st.v.y;
 if (st.paso === 'trepa') {
 const u = (urlsDe('trepando') || [])[0], b = caja0(u);
 const meta = E - (m.baseH - 6 - m.S) - (b.y0 + TREPA_MANOS * (b.y1 - b.y0)) * m.S; // las manos llegan al borde
 let y = m.win.y - m.S * 0.65 * dt;
 if (y <= meta) { y = meta; st.paso = 'sube'; st.desde = ahora; st.y0 = y; st.x0 = m.win.x; }
 api.mover(st.metaCx - m.baseW / 2, y);
 return true;
 }
 if (st.paso === 'sube') { // del costado al borde (0,45 s)
 const k = Math.min(1, (ahora - st.desde) / 0.45);
 const sent = urlsDe('sentada_borde');
 const yF = yPara(E, sent ? 'sentada_borde' : '', sent && sent[0]);
 const xF = st.sentarCx - m.baseW / 2;
 api.mover(st.x0 + (xF - st.x0) * k, st.y0 + (yF - st.y0) * k - Math.sin(k * Math.PI) * m.S * 0.12);
 if (k >= 1) llegar(ahora);
 return true;
 }
 if (st.paso === 'salto') { // sin imágenes de trepar: un salto alto hasta el borde (0,8 s)
 const k = Math.min(1, (ahora - st.desde) / 0.8);
 const sent = urlsDe('sentada_borde');
 const yF = yPara(E, sent ? 'sentada_borde' : '', sent && sent[0]);
 api.mover(st.x0, st.y0 + (yF - st.y0) * k - 4 * k * (1 - k) * m.S * 0.35);
 if (k >= 1) { api.aplastar(0.6); llegar(ahora); }
 return true;
 }
 if (st.paso === 'borde') {
 if (ahora > st.hasta && st.pose !== 'camina') { caer(ahora, 'ya me paseé', true); return true; }
 if (st.pose === 'camina') {
 let x = cxDe() + st.dir * VEL_BORDE * dt;
 if ((st.dir > 0 && x >= st.metaX) || (st.dir < 0 && x <= st.metaX)) { x = st.metaX; ponerPose(ahora, 'sentada_borde', 6 + Math.random() * 8); }
 api.mover(x - m.baseW / 2, E - m.baseH);
 return true;
 }
 if (ahora > st.poseHasta) siguientePose(ahora);
 const pose = poseConImagen();
 const u = pose ? (urlsDe(pose) || [])[0] : null;
 api.mover(m.win.x, api.temporal() ? E - m.baseH : yPara(E, pose, u));
 return true;
 }
 return false;
 }
 function llegar(ahora) {
 st.paso = 'borde'; st.hasta = ahora + 40 + Math.random() * 60; api.ponerModo('ventana');
 if (urlsDe('saluda_borde') && Math.random() < 0.5) ponerPose(ahora, 'saluda_borde', 2.5);
 else ponerPose(ahora, 'sentada_borde', 6 + Math.random() * 8);
 log('ventanas: sentada en la ventana ' + st.v.id);
 }
 function poseConImagen() { // la pose de ahora si tiene imagen (si no, '' = su sentada de siempre)
 if (!st || st.paso !== 'borde') return '';
 return urlsDe(st.pose) ? st.pose : '';
 }
 // llegó caminando al pie de la ventana (chibi.js, al terminar el tramo 'caminando')
 function llego(ahora) {
 if (!st || st.paso !== 'ir') return false;
 const m = M();
 st.x0 = m.win.x; st.y0 = m.win.y; st.desde = ahora;
 if (st.lado) { st.paso = 'trepa'; api.ponerModo('trepando'); }
 else { st.paso = 'salto'; api.ponerModo('saltando'); }
 return true;
 }
 // tocó el suelo cayendo (chibi.js)
 function aterrizo(ahora) {
 if (!st || st.paso !== 'cae') return;
 st = { paso: 'aterriza', desde: ahora, hasta: ahora + (urlsDe('aterriza') ? 0.9 : 0.4), pose: 'aterriza', frame: 0, frameT: ahora };
 }

 // ---------------------------------------------------------------- lo que se ve
 let ultE = '', ultU = null;
 // expresión para chibi.js (null = la de siempre). Solo en "esperando": si le hablan manda lo de siempre.
 function expresion(ahora, f) {
 ultE = ''; ultU = null;
 if (!st || f !== 'esperando' || st.paso === 'ir') return null;
 let pose = st.pose;
 if (st.paso === 'trepa' || st.paso === 'sube') pose = 'trepando';
 else if (st.paso === 'salto') pose = '';
 else if (st.paso === 'borde') pose = st.pose === 'camina' ? 'camina' : poseConImagen() || 'sentada_borde';
 if (pose === 'camina') { ultE = 'reposo'; return 'reposo'; } // chibi.js pone sus pasos (pasos())
 const lista = pose ? urlsDe(pose) : null;
 if (lista) {
 const cada = pose === 'trepando' ? 0.32 : pose === 'colgando' ? 0.7 : pose === 'sentada_borde' ? 99 : 0.5;
 if (ahora - st.frameT > cada) { st.frame++; st.frameT = ahora; }
 ultU = lista[(pose === 'sentada_borde' ? (st.frame0 = st.frame0 ?? Math.floor(Math.random() * 2)) : st.frame) % lista.length];
 ultE = 'reposo';
 return 'reposo';
 }
 // sin imagen propia: respaldos
 if (st.paso === 'borde') { ultE = api.haySentada() ? 'sentada' : 'reposo'; return ultE; }
 if (pose === 'cayendo') { ultE = api.hayCara('sorpresa') ? 'sorpresa' : 'reposo'; return ultE; }
 return null;
 }
 const imagen = e => (ultU && e === ultE ? ultU : null);

 cargar();
 // 26-11 (_antes_revision): sin forzar (ver mascotas.js): solo relee si la lista o la fecha de un PNG cambió
 if (J.alChibiCambio) J.alChibiCambio(() => { if (!st) cargar(); });
 return {
 tick, pensar, llego, aterrizo, expresion, imagen, cargar, ponerDatos, imgs, urlsDe,
 activo: () => !!st,
 yendo: () => !!st && st.paso === 'ir',
 enAlto: () => !!st && ['trepa', 'sube', 'salto', 'borde'].includes(st.paso),
 paso: () => (st ? st.paso : ''),
 pose: () => (st ? st.pose : ''),
 pasos: () => !!st && st.paso === 'borde' && st.pose === 'camina',
 quieto: () => !!st && st.paso === 'borde' && st.pose !== 'camina' && st.pose !== 'colgando',
 sinSombra: () => !!st && ['trepa', 'sube', 'salto', 'borde', 'cae'].includes(st.paso),
 flip: dir => (!st ? 1 : st.paso === 'ir' ? dir : st.paso === 'trepa' || st.paso === 'sube' ? (st.lado < 0 ? 1 : -1)
 : st.pose === 'camina' ? st.dir : 1),
 forzar: () => { proxima = 0; }, // pruebas / consola: sale en el próximo cuadro libre
 caer: (motivo) => caer(performance.now() / 1000, motivo || 'pedido', true),
 datos: () => datos,
 proxima: () => proxima,
 };
}
