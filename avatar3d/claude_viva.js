// Claudia más viva (26-11, respaldos _antes_viva_20261126; docs\HISTORIAL_TECNICO.md "Claudia más viva (26-11)"). Solo chibi.
// Ideas 3, 10, 11 y 12 de informes\Ideas y planes\ideas_memes_interaccion_20261126.md:
// - MIRADA AL MOUSE: en reposo (de pie, quieta, sin hablar) la chibi mira hacia donde está el cursor con
// chibi\memes\miradas\<pj>\01..10.png (hoy Claudia, Claudia, Claudia y Claudia). La posición del mouse la da main.js
// (screen.getCursorScreenPoint, J.cursor) y se pide como mucho "mirada_hz" (8) veces por segundo, SOLO en reposo:
// sin hooks de teclado ni de mouse. Si el mouse no se mueve en MIRADA_SIGUE s vuelve a su reposo de siempre.
// - PARPADEO: cada 3-6 s al azar (07 medio cerrados -> 06 cerrados -> 07, ~0,2 s). Solo si el personaje tiene 06
// (otros personajes: basta con dejar memes\miradas\<pj>\06.png para que parpadee; sin esa imagen, nada).
// - SE ASOMA: si el mouse pasa cerca de su cabeza se inclina hacia él y, si tiene 08, lo mira sonriendo (tope).
// - MAREO: si agitas el mouse rápido ENCIMA de su ventana (>= VUELTAS_MAREO cambios de dirección en 1 s; solo los
// "mousemove" que Windows ya le manda a su ventana) pone cara de mareo (09, o "duda"), se tambalea y le pide a
// Claudia una frase corta ('viva_mareo', claude_viva.py, 0 tokens). Tope: 1 cada MAREO_PAUSA_S y MAREO_MAX en 10 min.
// - DESPEDIDA: "Claudia, apágate" (orden 'despedir') = 10 (saludando con la mano) + saltito; sin 10, saludo\saludo_tarde.
// El saludo al prender lo manda Claudia como evento "anim|saludo/..." (juegos_chibi.js).
// - MÚSICA: con tmp\musica.json "estilo": "rock" (claudia.py) el baile mueve la cabeza más fuerte (headbang).
// 26-11 (_antes_mareo_skins): SEGÚN LA ROPA. Con disfraz o personalidad con ropa propia usa SOLO
// chibi\memes\miradas\<pj>\<ropa>\01..10.png (ropa = la carpeta que chibi.js manda en ctx.ropa: playa, halloween,
// padoru, mayordoma, tsundere, brujita...; '' = ropa de siempre = memes\miradas\<pj>\). Si esa ropa no tiene la
// imagen, NUNCA la de la ropa de siempre: sin miradas ni parpadeo; mareo = su "duda" (o "error") + tambaleo;
// despedida = su saludo (api.saludoRopa).
// Config (main.js la lee de config.json y manda la orden "viva" al cambiar): mirada_mouse, parpadeo, mareo_mouse,
// reaccion_musica, saludo_despedida (todas true) y mirada_hz (8, de 2 a 10). main.js agrega "pausa" = partida de LoL,
// juego en pantalla completa exclusiva o transmitiendo con Claudia en la pantalla principal: entonces nada de esto. Jugando
// (estado_vivo "jugando") o dormida, tampoco (lo dice chibi.js en ctx).

export const MIRADA_ARCH = { der: '01', izq: '02', arriba: '03', abajo_der: '04', abajo_izq: '05',
 cerrados: '06', medio: '07', sonrisa: '08', mareada: '09', chao: '10' };
// Ojo: en las hojas de ChatGPT "izquierda" fue la izquierda DE ELLA: 01 mira hacia la derecha de la pantalla y 02
// hacia la izquierda (revisado imagen por imagen el 26-11); 04 abajo hacia la derecha, 05 abajo hacia la izquierda.
const ARCH_A_CLAVE = Object.fromEntries(Object.entries(MIRADA_ARCH).map(([k, v]) => [v, k]));
export const MIRADA_SIGUE = 7; // s sin mover el mouse: vuelve a su reposo de siempre
export const VUELTAS_MAREO = 5, MAREO_PAUSA_S = 25, MAREO_MAX = 4, MAREO_DUR = 2.6;
export const ASOMA_PAUSA_S = 30, ASOMA_DUR = 2.2;
const SIN_EVENTO = ['durmiendo', 'despertando', 'cantando', 'lalapipi', 'noche'];

// Dirección de la mirada según dónde está el mouse respecto de su cabeza (px de pantalla; y crece hacia abajo).
// '' = muy cerca del centro (la de siempre).
export function direccionMirada(dx, dy, zonaMuerta = 40) {
 if (Math.abs(dx) < zonaMuerta && Math.abs(dy) < zonaMuerta) return '';
 if (dy < 0 && -dy > Math.abs(dx) * 0.8) return 'arriba';
 if (dy > 0 && dy > Math.abs(dx) * 0.5) return dx >= 0 ? 'abajo_der' : 'abajo_izq';
 return dx >= 0 ? 'der' : 'izq';
}

// Cambios de sentido del mouse en la última `ventana` s (el eje que más tenga), contando solo tramos de >= minPaso px.
// muestras = [{t, x, y}] en orden.
export function contarVueltas(muestras, ahora, ventana = 1.0, minPaso = 14) {
 const m = muestras.filter(p => ahora - p.t <= ventana);
 let mejor = 0;
 for (const eje of ['x', 'y']) {
 let dir = 0, tramo = 0, v = 0, ant = null;
 for (const p of m) {
 if (ant === null) { ant = p[eje]; continue; }
 const d = p[eje] - ant; ant = p[eje];
 if (!d) continue;
 const s = Math.sign(d);
 if (!dir || s === dir) { dir = s; tramo += Math.abs(d); continue; }
 if (tramo >= minPaso) v++;
 dir = s; tramo = Math.abs(d);
 }
 mejor = Math.max(mejor, v);
 }
 return mejor;
}

// 26-11 (_antes_mareo_skins): clave del set de miradas = personaje + ropa que se ve ('claudia', 'claudia/playa',
// 'claudia/tsundere'...). ctx.ropa la calcula chibi.js (ropaMirada: disfraz > personalidad > la de siempre).
export function claveRopa(ctx) {
 const p = String((ctx && ctx.pj) || 'claudia').toLowerCase();
 const r = String((ctx && ctx.ropa) || '').toLowerCase().replace(/[^a-z0-9_]/g, '');
 return r ? p + '/' + r : p;
}

// Cuadro del parpadeo a los `t` s de empezar: 'medio' | 'cerrados' | '' (terminó)
export function cuadroParpadeo(t) {
 return t < 0 ? '' : t < 0.06 ? 'medio' : t < 0.15 ? 'cerrados' : t < 0.22 ? 'medio' : '';
}

export function crearClaudeViva(api) {
 const { J, log } = api;
 const cfg = { mirada: true, parpadeo: true, mareo: true, musica: true, saludo: true, hz: 8 };
 let pausa = 'inicio'; // hasta la primera orden "viva" de main.js
 const imgs = {}; // imgs.claudia = {der: url, ..., chao: url}
 const tibias = new Map(); // url -> Image (decodificada: el cambio de cara no parpadea)
 let firma = '', cargando = null;

 async function cargar() {
 if (cargando) return cargando;
 cargando = (async () => {
 let lista = {};
 try { lista = (await J.chibiLista()) || {}; } catch (e) { }
 // memes/miradas/<pj>/NN.png (ropa de siempre) o memes/miradas/<pj>/<ropa>/NN.png -> imgs['<pj>'] / imgs['<pj>/<ropa>']
 const rx = /^memes\/miradas\/([a-z0-9_]+(?:\/[a-z0-9_]+)?)\/(\d\d)\.png$/i;
 const mias = Object.keys(lista).filter(a => rx.test(a)).sort();
 const f = mias.map(a => a + ':' + lista[a]).join('|');
 if (f === firma) return;
 firma = f;
 for (const k of Object.keys(imgs)) delete imgs[k];
 tibias.clear();
 for (const a of mias) {
 const m = rx.exec(a), clave = ARCH_A_CLAVE[m[2]];
 if (!clave) continue;
 const u = J.chibiUrl ? J.chibiUrl(a, lista[a]) : null;
 if (u) (imgs[m[1].toLowerCase()] = imgs[m[1].toLowerCase()] || {})[clave] = u;
 }
 log('viva: miradas de ' + (Object.keys(imgs).map(p => p + ' ' + Object.keys(imgs[p]).length).join(', ') || 'nadie'));
 })().catch(e => log('viva: no pude leer las miradas (' + e + ')')).finally(() => { cargando = null; });
 return cargando;
 }
 function setDe(pj) {
 const s = imgs[pj];
 if (s && !s._tibio) { // la primera vez que se usa ese personaje: deja sus imágenes decodificadas
 s._tibio = true;
 for (const [k, u] of Object.entries(s)) {
 if (k.startsWith('_') || tibias.has(u)) continue;
 try { const im = new Image(); im.src = u; if (im.decode) im.decode().catch(() => { }); tibias.set(u, im); } catch (e) { }
 }
 }
 return s || null;
 }

 // --- estado
 let pj = 'claudia', ctxUlt = { libre: false }; // pj = 'claudia' o 'claudia/playa' (personaje + ropa que se ve)
 let dir = '', ultMov = -1e9, ultPos = null, enVuelo = false, ultPoll = 0, cerca = false;
 let parp = null, proxParp = performance.now() / 1000 + 3 + Math.random() * 3;
 let ev = null; // {k: 'mareada'|'sonrisa'|'chao', hasta}
 let mareoHasta = 0, mareoUlt = -1e9, mareos = [];
 let asoma = { hasta: 0, lado: 1, ult: -1e9 };
 let rock = false, estilo = '';
 const muestras = [];

 const activa = () => !pausa && !(ctxUlt.jugando || ctxUlt.dormida);

 function ponerCfg(d) {
 if (!d || typeof d !== 'object') return;
 for (const k of ['mirada', 'parpadeo', 'mareo', 'musica', 'saludo']) if (k in d) cfg[k] = d[k] !== false;
 if (Number(d.hz) > 0) cfg.hz = Math.max(2, Math.min(10, Number(d.hz)));
 const p = String(d.pausa || '');
 if (p !== pausa) log('viva: ' + (p ? 'en pausa (' + p + ')' : 'activa') + ' ' + JSON.stringify(cfg));
 pausa = p;
 rock = estilo === 'rock' && cfg.musica;
 if (pausa) { dir = ''; ev = null; }
 }
 function musica(d) {
 const e = d && d.musica && typeof d.estilo === 'string' ? d.estilo : '';
 if (e !== estilo) { estilo = e; if (e) log('viva: suena ' + e); }
 rock = estilo === 'rock' && cfg.musica;
 }

 // --- cada vuelta del bucle de chibi.js. ctx = {pj, libre, centro: {x, y}, radio, jugando, dormida, fase}
 function tick(ahora, ctx) {
 ctxUlt = ctx || { libre: false };
 pj = claveRopa(ctxUlt);
 if (!activa()) { dir = ''; parp = null; return; }
 if (cfg.parpadeo && ctxUlt.libre && ahora >= proxParp) { parp = { t0: ahora }; proxParp = ahora + 3 + Math.random() * 3; }
 if (parp && !cuadroParpadeo(ahora - parp.t0)) parp = null;
 if (!ctxUlt.libre || !(cfg.mirada || cfg.mareo)) { if (!ctxUlt.libre) cerca = false; return; }
 if (enVuelo || ahora - ultPoll < 1 / cfg.hz || !J.cursor) return;
 ultPoll = ahora; enVuelo = true;
 Promise.resolve(J.cursor()).then(p => {
 enVuelo = false;
 if (!p || typeof p.x !== 'number') return;
 const t = performance.now() / 1000;
 if (!ultPos || Math.hypot(p.x - ultPos.x, p.y - ultPos.y) > 3) ultMov = t;
 ultPos = { x: p.x, y: p.y };
 const c = ctxUlt.centro;
 if (!c) return;
 const dx = p.x - c.x, dy = p.y - c.y, r = Math.max(40, Number(ctxUlt.radio) || 90);
 dir = cfg.mirada ? direccionMirada(dx, dy, r * 0.35) : '';
 // se asoma: el mouse ENTRA cerca de su cabeza (no si ya estaba), con tope
 const ahoraCerca = Math.hypot(dx, dy) < r * 1.6;
 if (ahoraCerca && !cerca && cfg.mirada && t - asoma.ult > ASOMA_PAUSA_S && t - ultMov < 1) {
 asoma = { hasta: t + ASOMA_DUR, lado: dx >= 0 ? 1 : -1, ult: t };
 const s = setDe(pj);
 if (s && s.sonrisa) ev = { k: 'sonrisa', hasta: t + ASOMA_DUR, c: pj };
 }
 cerca = ahoraCerca;
 }, () => { enVuelo = false; });
 }
 const miradaActiva = ahora => cfg.mirada && !!dir && ahora - ultMov < MIRADA_SIGUE;

 // --- imagen que manda (o null = la de siempre). u = la que iba a mostrar chibi.js; ctx.base = su reposo base
 function imagen(e, u, ahora, ctx) {
 if (pausa) return null;
 if (ctx) pj = claveRopa(ctx); // la ropa de AHORA (si cambió a mitad del mareo, su set o nada)
 const s = setDe(pj);
 if (ev && ahora >= ev.hasta) ev = null;
 if (ev && ev.c === pj && s && s[ev.k] && !SIN_EVENTO.includes(e) && (ev.k !== 'sonrisa' || (ctx && ctx.libre))) return { u: s[ev.k], rapido: false };
 if (!activa() || !ctx || !ctx.libre || !s) return null;
 const mira = miradaActiva(ahora) && s[dir];
 const enReposo = u === ctx.base || (Array.isArray(ctx.bases) && ctx.bases.includes(u));
 if (parp && s.cerrados && (mira || enReposo)) {
 const c = cuadroParpadeo(ahora - parp.t0);
 if (c) return { u: c === 'medio' && s.medio ? s.medio : s.cerrados, rapido: true };
 }
 if (mira) return { u: s[dir], rapido: false };
 return null;
 }

 // --- movimiento extra (rot en grados, y en unidades de S, sx/sy multiplican). fr = 0..1 entre golpes de la música
 function mov(ahora, e, fr) {
 let rot = 0, y = 0, sx = 1, sy = 1, hay = false;
 if (rock && e === 'musica') { // headbang: cabeceo fuerte hacia abajo en cada golpe
 const k = typeof fr === 'number' ? fr : (ahora / 0.45) % 1;
 const b = Math.pow(Math.sin(Math.PI * k), 2);
 y += 0.03 * b; sy *= 1 - 0.05 * b; sx *= 1 + 0.025 * b; rot += 3.5 * Math.sin(Math.PI * 2 * k); hay = true;
 }
 if (ahora < mareoHasta) { // se tambalea, cada vez menos
 const env = (mareoHasta - ahora) / MAREO_DUR;
 rot += 8 * env * Math.sin(ahora * 9); sx *= 1 + 0.02 * env * Math.sin(ahora * 13); hay = true;
 }
 if (ahora < asoma.hasta && !pausa) { // se inclina hacia el mouse (sube y baja suave)
 const t = 1 - (asoma.hasta - ahora) / ASOMA_DUR;
 rot += 5 * asoma.lado * Math.sin(Math.PI * Math.min(1, t)); hay = true;
 }
 return hay ? { rot, y, sx, sy } : null;
 }

 // --- mareo: los mousemove que Windows ya manda a su ventana (sin hooks globales)
 function moverMouse(x, y) {
 if (!cfg.mareo || !activa()) return;
 const t = performance.now() / 1000;
 muestras.push({ t, x, y });
 while (muestras.length && t - muestras[0].t > 1.2) muestras.shift();
 if (muestras.length > 120) muestras.splice(0, muestras.length - 120);
 if (contarVueltas(muestras, t) >= VUELTAS_MAREO) marear(t);
 }
 function marear(t) {
 if (SIN_EVENTO.includes(ctxUlt.fase) || t - mareoUlt < MAREO_PAUSA_S) return false;
 mareos = mareos.filter(x => t - x < 600);
 if (mareos.length >= MAREO_MAX) return false;
 mareoUlt = t; mareos.push(t); muestras.length = 0;
 mareoHasta = t + MAREO_DUR;
 const s = setDe(pj);
 // su cara de mareo (09) de ESTA ropa; si esta ropa no la tiene: su "duda" o su "error" (nunca la de otra ropa)
 let cara = 'mareada';
 if (s && s.mareada) ev = { k: 'mareada', hasta: t + MAREO_DUR, c: pj };
 else if (api.temporal) cara = api.temporal('duda', MAREO_DUR) !== false ? 'duda'
 : api.temporal('error', MAREO_DUR) !== false ? 'error' : 'solo tambaleo';
 log('viva: ¡mareada! (agitaste el mouse encima; ' + pj + ': ' + cara + ')');
 try { J.aClaudia('viva_mareo'); } catch (e) { }
 return true;
 }

 // --- despedida ("Claudia, apágate"): true si la hizo (si no, chibi.js hace lo de siempre)
 function despedida(ahora) {
 if (!cfg.saludo || pausa) return false;
 const s = setDe(pj);
 if (s && s.chao) { ev = { k: 'chao', hasta: ahora + 2.4, c: pj }; if (api.saltar) api.saltar(1, 0.08); return true; }
 if (pj.includes('/') && api.saludoRopa && api.saludoRopa(2.4)) return true; // con otra ropa: su saludo
 if (api.juegos) { api.juegos.secuencia('saludo/saludo_tarde:2.4*', ahora); return true; }
 return false;
 }

 cargar();
 if (J.alChibiCambio) J.alChibiCambio(() => { cargar(); });
 return {
 cargar, tick, imagen, mov, ponerCfg, musica, moverMouse, marear, despedida, imgs, cfg,
 anda: () => !!parp || performance.now() / 1000 < Math.max(mareoHasta, asoma.hasta),
 pausa: () => pausa, rock: () => rock, direccion: () => dir,
 };
}
