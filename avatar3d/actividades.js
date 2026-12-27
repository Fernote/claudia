// Actividades de la chibi (12-11, respaldos _antes_vidachibi_20261112; docs\HISTORIAL_TECNICO.md "Pausa activa",
// "Vida propia" y "Teclea contigo"). Solo chibi (el 3D no se toca). 0 tokens. Ideas 48, 60 y 67.
// · PAUSA ACTIVA (estado_vivo "pausa_activa" {pose, i, n} | {prepara}): Claudia (vida_chibi.py) lleva el tiempo y el
// globo con el conteo; aquí solo la pose de pausa_activa\ y un movimiento suave por pose. Manda sobre todo lo demás
// (menos hablar/escuchar/pensar/cantar y dormir).
// · VIDA PROPIA (estado_vivo "vida" {cada_min, ok} | {pausa} | sin clave = apagada): cada cada_min (x0,75-1,25; la
// 1.ª x0,3-0,7), si ok (PC en uso y sin hablarle hace rato) y la chibi está libre, hace UNA actividad: leer,
// dibujar (y al final muestra el dibujo: muestra_dibujo o sus variantes _2.._5), cantar sola SIN sonido (a veces
// tararea), estirarse o mirar por la ventana (la ventanita la pone el código si la imagen no la trae). Hablarle,
// tocarla, música, arrastrarla o la pausa de Claudia la cortan.
// · TECLEA CONTIGO (estado_vivo "teclado": teclea | rapido | raton | descansa; solo con la opción encendida):
// tras su tecladito (teclado\), teclea_1/teclea_2 al ritmo, teclea_rapido, raton, descansa_teclado.
// Imágenes: chibi\[<pj>\]pausa_activa\, vida_propia\, teclado\ (Claudia normal = sin prefijo). Con otra personalidad o
// disfraz usa las de la ropa normal de su personaje (no hay otras). Claudia: sin imágenes = no hace nada.

export const POSES_PAUSA = ['estira_brazos', 'estira_cuello', 'gira_hombros', 'estira_espalda', 'respira'];
export const ACTIVIDADES = ['leer', 'dibujar', 'cantar', 'estirarse', 'ventana'];
const PESOS = { leer: 3, dibujar: 3, cantar: 2, estirarse: 1, ventana: 2 };
const NECESITA = { leer: ['leyendo'], dibujar: ['dibujando', 'muestra_dibujo'], cantar: ['canta_sola'],
 estirarse: ['estirandose'], ventana: ['mira_ventana'] };
const CARPETAS = ['pausa_activa', 'vida_propia', 'teclado'];
const TRAE_VENTANA = { claudia: true }; // su mira_ventana ya trae la ventanita gótica dibujada
// 25-11 noche (_antes_claude_extras): + claudia y claude (antes sus pausa_activa/vida_propia/teclado no se usaban; lo
// que no tenga un personaje (Claudia aún sin vida_propia\) devuelve null y esa actividad no se elige)
const PREFIJO = { claudia: '', claudia: 'claudia/', claudia: 'claudia/', claudia: 'claudia/', claudia: 'claudia/',
 claudia: 'claudia/', claude: 'claude/' };

export function crearActividades(api) {
 const { J, log } = api;
 const ahoraS = () => performance.now() / 1000;
 const azar = api.azar || Math.random;
 // ---------------------------------------------------------------- imágenes
 const imgs = {}; // imgs['claudia/'].leyendo = [url...] (ordenadas por número)
 let firma = '', cargando = null;
 async function cargar() {
 if (cargando) return cargando;
 cargando = (async () => {
 let lista = {};
 try { lista = (await J.chibiLista()) || {}; } catch (e) { }
 const re = /^((?:[a-z]+\/)?)(pausa_activa|vida_propia|teclado)\/([a-z_]+?)(?:_(\d+))?\.png$/i;
 const mias = Object.keys(lista).filter(a => re.test(a)).sort();
 const f = mias.map(a => a + ':' + lista[a]).join('|');
 if (f === firma) return;
 firma = f;
 const viejas = [];
 for (const p in imgs) { for (const k in imgs[p]) viejas.push(...imgs[p][k].map(x => x.u)); delete imgs[p]; }
 for (const a of mias) {
 const m = re.exec(a);
 try {
 const datos = await J.chibiImagen(a);
 if (!datos) continue;
 const u = URL.createObjectURL(new Blob([datos], { type: 'image/png' }));
 const g = (imgs[m[1].toLowerCase()] = imgs[m[1].toLowerCase()] || {});
 const k = m[3].toLowerCase();
 (g[k] = g[k] || []).push({ u, n: Number(m[4] || 0) });
 } catch (e) { }
 }
 for (const p in imgs) for (const k in imgs[p]) imgs[p][k].sort((a, b) => a.n - b.n);
 for (const u of viejas) { try { URL.revokeObjectURL(u); } catch (e) { } }
 log('actividades: ' + (Object.keys(imgs).map(p => (p || 'claudia/') + ' ' + Object.keys(imgs[p]).length + ' poses').join(', ')
 || 'sin imágenes (chibi\\<pj>\\pausa_activa, vida_propia, teclado)'));
 })().finally(() => { cargando = null; });
 return cargando;
 }
 function de(pose) { // [url...] de la pose para el personaje de ahora (o null)
 const p = PREFIJO[api.personaje()];
 if (p === undefined) return null;
 const g = imgs[p] && imgs[p][pose];
 return g && g.length ? g.map(x => x.u) : null;
 }

 // ---------------------------------------------------------------- ventanita (mira_ventana)
 let ventanita = null;
 function ponerVentanita(si) {
 if (!si) { if (ventanita) ventanita.style.display = 'none'; return; }
 if (typeof document === 'undefined' || !api.cuerpo) return;
 if (!ventanita) {
 try {
 ventanita = document.createElement('div');
 ventanita.id = 'ventanita';
 Object.assign(ventanita.style, { position: 'absolute', left: '19%', top: '9%', width: '62%', height: '46%',
 pointerEvents: 'none', borderRadius: '6px', boxSizing: 'border-box', border: '5px solid #f4ecdf',
 boxShadow: '0 0 0 2px #8a6b4a, inset 0 0 0 2px #8a6b4a' });
 const cruz = document.createElement('div');
 Object.assign(cruz.style, { position: 'absolute', inset: '0', pointerEvents: 'none',
 background: 'linear-gradient(#f4ecdf,#f4ecdf) center/4px 100% no-repeat, linear-gradient(#f4ecdf,#f4ecdf) center/100% 4px no-repeat' });
 ventanita.appendChild(cruz);
 const c = api.cuerpo();
 if (c && c.insertBefore) c.insertBefore(ventanita, c.firstChild);
 } catch (e) { ventanita = null; return; }
 }
 const h = new Date().getHours(), noche = h >= 20 || h < 7;
 ventanita.style.background = noche
 ? 'radial-gradient(circle at 75% 28%, #fff7c2 0 7%, transparent 8%), linear-gradient(#0d1b3d, #2a3f6e)'
 : 'radial-gradient(ellipse at 30% 35%, #ffffff 0 9%, transparent 10%), radial-gradient(ellipse at 40% 33%, #ffffff 0 8%, transparent 9%), linear-gradient(#7cc6f2, #cdeefe)';
 ventanita.style.display = 'block';
 }

 // ---------------------------------------------------------------- estado que manda Claudia
 let pausa = null; // {pose, i, n} | {prepara: true} | null
 let vidaCfg = null; // {cada_min, ok} | {pausa: true} | null (apagada)
 let teclado = '';
 let proxima = null; // segundos (performance) de la próxima actividad
 let act = null; // actividad en curso: {tipo, t0, hasta, cuadro, cuadroT, fin?: {u, hasta}}
 let tec = { k: '', i: 0, t: 0 };
 function programar(ahora, primera) {
 const cada = Math.max(3, Number(vidaCfg && vidaCfg.cada_min) || 25) * 60;
 proxima = ahora + cada * (primera ? 0.3 + azar() * 0.4 : 0.75 + azar() * 0.5);
 }
 function estado(d) {
 const p = d && d.pausa_activa;
 pausa = p && (p.pose || p.prepara) ? p : null;
 const v = d && d.vida && typeof d.vida === 'object' && (d.vida.pausa || d.vida.cada_min) ? d.vida : null;
 if (!v && vidaCfg) { proxima = null; parar('apagada'); }
 if (v && v.pausa) parar('pausa de Claudia');
 const nuevaCada = v && !v.pausa && (!vidaCfg || vidaCfg.cada_min !== v.cada_min);
 vidaCfg = v;
 if (nuevaCada) programar(ahoraS(), proxima === null);
 teclado = ['teclea', 'rapido', 'raton', 'descansa'].includes(d && d.teclado) ? d.teclado : '';
 if (teclado && teclado !== 'descansa') parar('teclea contigo');
 }

 // ---------------------------------------------------------------- vida propia
 function posibles() {
 return ACTIVIDADES.filter(t => NECESITA[t].every(p => de(p)));
 }
 function empezar(ahora, tipo) {
 const ops = posibles();
 if (!ops.length) return false;
 if (!tipo || !ops.includes(tipo)) {
 let tot = 0; for (const t of ops) tot += PESOS[t];
 let r = azar() * tot; tipo = ops[ops.length - 1];
 for (const t of ops) { r -= PESOS[t]; if (r < 0) { tipo = t; break; } }
 }
 const dur = { leer: 45 + azar() * 45, dibujar: 25 + azar() * 20, cantar: 20 + azar() * 15, estirarse: 4.5,
 ventana: 25 + azar() * 20 }[tipo];
 act = { tipo, t0: ahora, hasta: ahora + dur, cuadro: 0, cuadroT: ahora, fin: null, tararea: 0 };
 if (tipo === 'ventana' && !TRAE_VENTANA[api.personaje()]) ponerVentanita(true);
 if (tipo === 'estirarse' && api.saltar) api.saltar(1, 0.05);
 log('vida propia: ' + tipo + ' (' + Math.round(dur) + ' s)');
 return true;
 }
 function parar(motivo) {
 if (!act) return;
 log('vida propia: deja de ' + act.tipo + ' (' + motivo + ')');
 act = null; ponerVentanita(false);
 }
 function tickVida(ahora) {
 if (!vidaCfg || vidaCfg.pausa) return;
 if (act) {
 if (!api.libre()) { parar('ocupada'); return; }
 if (act.tipo === 'dibujar' && !act.fin && ahora >= act.hasta) { // terminó de dibujar: lo muestra
 const ops = de('muestra_dibujo');
 act.fin = { u: ops[Math.floor(azar() * ops.length)], hasta: ahora + 6 };
 if (api.saltar) api.saltar(2, 0.08);
 if (api.pop) api.pop();
 return;
 }
 if ((act.fin && ahora >= act.fin.hasta) || (!act.fin && ahora >= act.hasta)) {
 const t = act.tipo; act = null; ponerVentanita(false);
 log('vida propia: terminó de ' + t);
 programar(ahora, false);
 }
 return;
 }
 if (proxima === null) programar(ahora, true);
 if (ahora < proxima) return;
 if (!vidaCfg.ok || !api.libre() || pausa || (teclado && teclado !== 'descansa')) { proxima = ahora + 60; return; }
 cargar().then(() => { if (!act && api.libre() && !pausa) { if (!empezar(ahoraS())) programar(ahoraS(), false); } });
 proxima = ahora + 120; // mientras carga, no reintenta (empezar/terminar vuelve a programar)
 }
 function imagenVida(ahora) {
 const a = act;
 if (a.fin) return { u: a.fin.u, rapido: false };
 const alterna = (pose, cada) => {
 const l = de(pose) || [];
 if (ahora - a.cuadroT >= cada) { a.cuadro++; a.cuadroT = ahora; }
 return l.length ? l[a.cuadro % l.length] : null;
 };
 if (a.tipo === 'leer') return { u: alterna('leyendo', 5 + (a.cuadro % 3) * 1.5), rapido: false };
 if (a.tipo === 'dibujar') return { u: alterna('dibujando', 0.55 + (a.cuadro % 2) * 0.25), rapido: true };
 if (a.tipo === 'cantar') {
 const tar = de('tararea');
 if (tar && ahora > a.tararea + 9 && azar() < 0.01) a.tararea = ahora; // de vez en cuando tararea 3 s
 if (tar && ahora - a.tararea < 3) return { u: tar[0], rapido: false };
 return { u: alterna('canta_sola', 1.2), rapido: false };
 }
 if (a.tipo === 'estirarse') return { u: (de('estirandose') || [])[0], rapido: false };
 if (a.tipo === 'ventana') return { u: (de('mira_ventana') || [])[0], rapido: false };
 return null;
 }

 // ---------------------------------------------------------------- teclea contigo
 function imagenTeclado(ahora) {
 if (teclado === 'raton') return de('raton') ? { u: de('raton')[0], rapido: true } : null;
 if (teclado === 'descansa') return de('descansa_teclado') ? { u: de('descansa_teclado')[0], rapido: false } : null;
 const t1 = de('teclea');
 if (!t1) return null;
 const rapida = teclado === 'rapido' && de('teclea_rapido');
 const cada = rapida ? 0.09 : 0.16;
 if (ahora - tec.t >= cada) { tec.i++; tec.t = ahora; }
 if (rapida) return { u: tec.i % 2 ? rapida[0] : t1[t1.length - 1], rapido: true };
 return { u: t1[tec.i % t1.length], rapido: true };
 }

 // ---------------------------------------------------------------- lo que pide chibi.js
 let vista = null; // {u, rapido} de este cuadro
 let tipoVista = ''; // 'pausa' | 'teclado' | 'vida'
 function expresion(ahora, f) {
 vista = null; tipoVista = '';
 if (f !== 'esperando') { if (act) parar('le hablaron'); return ''; }
 if (pausa && pausa.pose) {
 const l = de(pausa.pose);
 if (l) { vista = { u: l[0], rapido: false }; tipoVista = 'pausa'; return 'actividad'; }
 }
 if (pausa) return ''; // diciendo la frase de inicio: lo de siempre
 if (teclado && api.libreTeclado()) {
 if (teclado !== 'descansa' || !api.musica()) {
 const v = imagenTeclado(ahora);
 if (v && v.u) { vista = v; tipoVista = 'teclado'; return 'actividad'; }
 }
 }
 if (act && api.libre()) {
 const v = imagenVida(ahora);
 if (v && v.u) { vista = v; tipoVista = 'vida'; return 'actividad'; }
 }
 return '';
 }
 function imagen(e) { return e === 'actividad' && vista ? vista : null; }
 // movimiento suave encima del de siempre (rot en grados, y en fracción de S)
 function mov(ahora, e) {
 if (e !== 'actividad' || !vista) return null;
 const r = { rot: 0, y: 0, sx: 1, sy: 1 };
 if (tipoVista === 'pausa') {
 const p = pausa.pose, s = Math.sin(ahora * Math.PI * 2 / 4);
 if (p === 'estira_brazos') { r.sy = 1 + 0.025 * (0.5 + 0.5 * s); r.y = -0.01 * (0.5 + 0.5 * s); }
 else if (p === 'estira_cuello') r.rot = 4 * Math.sin(ahora * Math.PI * 2 / 6);
 else if (p === 'gira_hombros') { r.y = 0.008 * Math.sin(ahora * Math.PI * 2 / 2); r.rot = 1.2 * Math.cos(ahora * Math.PI * 2 / 2); }
 else if (p === 'estira_espalda') { r.sx = 1 + 0.015 * s; r.sy = 1 - 0.012 * s; }
 else if (p === 'respira') { const b = Math.sin(ahora * Math.PI * 2 / 5); r.sx = 1 + 0.02 * b; r.sy = 1 + 0.025 * b; }
 } else if (tipoVista === 'vida' && act) {
 if (act.tipo === 'cantar') r.rot = 3 * Math.sin(ahora * Math.PI * 2 / 2.4);
 else if (act.tipo === 'estirarse') r.sy = 1 + 0.03 * Math.sin(Math.min(1, (ahora - act.t0) / 4.5) * Math.PI);
 else if (act.tipo === 'ventana') r.rot = 1.2 * Math.sin(ahora * Math.PI * 2 / 7);
 } else if (tipoVista === 'teclado' && (teclado === 'teclea' || teclado === 'rapido')) {
 r.y = -0.006 * (tec.i % 2);
 }
 return r;
 }
 function tocada() { if (act) parar('la tocaste'); }
 if (typeof document !== 'undefined' && document.addEventListener) document.addEventListener('pointerdown', tocada, true);

 cargar();
 // 26-11 (_antes_revision): sin forzar (ver mascotas.js): solo relee si la lista o la fecha de un PNG cambió
 if (J.alChibiCambio) J.alChibiCambio(() => { cargar(); });
 return {
 estado, expresion, imagen, mov, tocada, cargar,
 tick: tickVida,
 ocupada: () => !!act || !!(pausa && pausa.pose) || tipoVista === 'teclado', // mascotas, paseos y ventanas esperan
 anda: () => tipoVista === 'teclado' || tipoVista === 'pausa' || (!!act && act.tipo === 'dibujar'), // fps
 actividad: () => (act ? act.tipo : ''),
 empezar: tipo => cargar().then(() => empezar(ahoraS(), tipo)), // consola / pruebas
 parar, posibles, de, _estado: () => ({ pausa, vidaCfg, teclado, proxima, act, tipoVista }),
 adelantar: () => { proxima = ahoraS() - 1; }, // pruebas: que toque ya
 };
}
