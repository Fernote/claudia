// Claudia chibi: la misma ventana de Claudia 3D, pero con imágenes PNG (carpeta chibi\) en vez del VRM y three.js.
// Gasta mucho menos: sin WebGL, 12 cuadros por segundo en reposo y 24 al moverse (config.json: chibi_fps_reposo,
// chibi_fps_activo). Vida barata: respira, salta al hablar, sombra, paseo mínimo y un saltito en vez de bailar.
// 10 expresiones (solo de procesos y entendimiento), conectadas con lo que publica Claudia en tmp\estado_vivo.json.
import { puf } from './puf.js';
import { crearMascotas } from './mascotas.js'; // 11-11 (_antes_mascotas): gatito/puerro que la visita a veces
import { crearFondo } from './fondo_chibi.js'; // 25-11 (_antes_fondos): fondo detrás de la chibi (config "chibi_fondo")
import { crearPaseoVentanas } from './ventanas_paseo.js'; // 12-11 (_antes_ventanas): se sienta en las ventanas de la 2.ª
import { crearActividades } from './actividades.js'; // 12-11 (_antes_vidachibi): pausa activa, vida propia, teclea contigo
import { crearJuegosChibi } from './juegos_chibi.js'; // 12-11 (_antes_juegos_volviste): juegos y "¡Volviste!" (evento anim|)
import { crearInstrumentos } from './instrumentos_chibi.js'; // 27-11 (_antes_instrumentos): toca un instrumento sin voz (estado_vivo canto_instr)
import { crearClaudeViva } from './claude_viva.js'; // 26-11 (_antes_viva): mira el mouse, parpadea, mareo, despedida, headbang
// Copia publica "sin memes": lalapipi, maitake, los memes y el avatar de VIDEO se quitaron.
// Se dejan como objetos inertes para no tocar el resto del dibujo (no muestran nada).
function _inerto() {
 const f = function () { return p; };
 const p = new Proxy(f, { get(t, k) {
  if (k === 'then') return undefined;
  if (k === 'activo') return () => false;
  if (k === 'imagen') return () => null;
  if (k === 'video') return () => null;
  if (k === 'mov') return () => ({ x: 0, y: 0, rot: 0, sx: 1, sy: 1 });
  if (k === 'ex') return () => 0;
  if (k === 'flip') return () => 1;
  if (k === 'duo') return () => false;
  if (k === 'meme') return () => '';
  if (k === 'alcance') return () => null;
  return p; }, apply() { return p; } });
 return p;
}
const crearLalapipi = () => _inerto();
const crearMaitake = () => _inerto();
const crearMemes = () => _inerto();
const crearFemmeVideo = () => _inerto();

const J = window.claudia;
const log = s => J.log('chibi: ' + s);
let errores = 0;
window.addEventListener('error', e => { if (errores++ < 5) log('error js: ' + (e.error && e.error.stack || e.message)); });

let FPS_REPOSO = 12, FPS_ACTIVO = 24, ICONOS = true;
let FPS_SENTADA = 6, fpsJuego = 0; // optimización 4: "chibi_fps_sentada" (0 = como en reposo) y modo juego
let FPS_ESPERA = 4; // modo espera (25-10): "chibi_fps_espera" mientras duerme
const ESTADO_VIEJO = 10, GRAVEDAD = 2600;
// archivos de chibi\ (ver chibi\LEEME_IMAGENES.txt); si falta uno se usa 00_reposo, luego 01_escuchando, luego el marcador
const ARCHIVOS = {
 reposo: '00_reposo.png', escuchando: '01_escuchando.png', pensando: '02_pensando.png', procesando: '03_procesando.png',
 buscando: '04_buscando.png', leyendo: '05_leyendo.png', entendi: '06_entendi.png', duda: '07_duda.png',
 error: '08_error.png', confirmar: '09_confirmar.png', hablando: '10_hablando.png', boca: '10b_hablando_boca.png',
 sentada: '11_sentada.png',
};
// Además (opcionales): variantes\<expresión>_N.png (otra cara para no repetir), hablando\pose_NN.png (una pose por frase)
// y bocas\A.png ... (A, E, I, O, U, B, M, P, Cierra...: sincronizar los labios con las vocales que manda Claudia).
// Variantes que ya traen su propio ícono dibujado: sobre ellas no se pone la capa de íconos.
const VARIANTES_CON_ICONO = ['variantes/entendi_1.png', 'variantes/error_1.png',
 // 04-11 (_antes_hojas): la lupa en la mano; la bruja: bola de cristal, libro, caldero, "?" dibujados
 'variantes/buscando_2.png', 'halloween/variantes/buscando_2.png', 'halloween/variantes/leyendo_2.png',
 'halloween/variantes/error_2.png', 'halloween/variantes/duda_2.png'];
// Expresiones cuyas imágenes ya traen el ícono (no se superpone otro)
const PNG_CON_ICONO = ['confirmar', 'leyendo'];
const VOCAL_A_BOCA = { a: 'A', e: 'E', i: 'I', o: 'O', u: 'U' };
// Disfraces (25-10): config.json "chibi_disfraz": "" (sin disfraz) | "bruja" -> carpeta chibi\halloween\ con los mismos
// nombres (00_reposo..12_centrada, hablando\pose_NN, cantando\NN). Solo cambia las imágenes de Claudia: el disfraz manda
// sobre las caras de tsundere/yandere (sus efectos, como el aura yandere, siguen), Claudia queda igual. Si falta una
// imagen del disfraz se usa otra del mismo disfraz (reposo), nunca la Claudia normal (no se mezcla la ropa).
// 04-11 (_antes_padoru): "padoru" -> chibi\padoru\ (Claudia Padoru de Slytherin, sentada con su saco). Además de los
// nombres de siempre trae caras\<expresión>_N.png (TODAS van a pImgs.disfraz: emociones al hablar, variantes de cada
// acción, reposo_N, sentada_N, saludo_N, caminando_N al pasear, y pares de bocas abierta_N/media_N + cierra_N del
// mismo dibujo para mover los labios). Sus imágenes ya traen los íconos dibujados (ondas, "...", engranaje, ?, ✓).
// 05-11 (_antes_navidad): "navidad" -> chibi\navidad\ (Padoru clásico rojo de Santa; 00_reposo + caras\ como el Padoru).
// Es el único disfraz que también tiene Claudia (chibi\claudia\navidad\, como sus personalidades). DISFRAZ_ROPA_NORMAL:
// lo que el disfraz no trae (sentada, dormir, cantar, esperar a dúo) sale de la Claudia NORMAL (no del reposo del disfraz).
// 06-11 (_antes_disfraces_nuevos): + playa, invierno, pijama y uniforme. Estas 4 carpetas traen los nombres de la
// DRACONIA (reposo, centrada, escuchando, cierrahabla + abiertahabla_1/mediahabla_1, feliz_1, sentada...), no los
// 00_reposo..12_centrada de la Claudia: DISFRAZ_NOMBRES_D las traduce (ARCHIVOS_D) y todo lo demás va a pImgs.disfraz
// (emociones, reposo_2, saludo_N, bocas por grupo "habla"). Lo que no traen (dormir, cantar, esperar a dúo) = la Claudia
// normal (DISFRAZ_ROPA_NORMAL). Con Claudia: claudia\<disfraz>\ (dPers, como su Navidad).
const DISFRACES = { bruja: 'halloween', padoru: 'padoru', navidad: 'navidad',
 playa: 'playa', invierno: 'invierno', pijama: 'pijama', uniforme: 'uniforme',
 lluvia: 'lluvia' }; // 11-11 (_antes_ropaclima): lluvia = solo la pone el clima (sin menú)
const DISFRAZ_NOMBRES_D = ['playa', 'invierno', 'pijama', 'uniforme', 'lluvia'];
// clave de ARCHIVOS -> archivo con nombre de Claudia (buscando/leyendo no vienen: usan procesando)
const ARCHIVOS_D = { reposo: 'reposo.png', escuchando: 'escuchando.png', pensando: 'pensando.png', procesando: 'procesando.png',
 buscando: 'procesando.png', leyendo: 'procesando.png', entendi: 'entendi.png', duda: 'duda.png', error: 'error.png',
 confirmar: 'confirmar.png', hablando: 'hablando_1.png', sentada: 'sentada.png', centrada: 'centrada.png' };
const DISFRACES_DRACONIA = ['navidad', 'playa', 'invierno', 'pijama', 'uniforme', 'lluvia', 'bruja', 'padoru']; // los que tiene Claudia (dPers) (26-11 tarde _antes_chibi_tarde: + bruja y padoru: carpetas claudia/bruja y claudia/padoru)
const DISFRAZ_ROPA_NORMAL = ['navidad', 'playa', 'invierno', 'pijama', 'uniforme', 'lluvia'];
// 06-11 (_antes_disfraces_nuevos): EXTRAS del día a día (chibi\extras\ y chibi\claudia\extras\; nunca
// claudia\extras\pelo_largo\): de vez en cuando (EXTRAS_PROB) en vez del reposo, solo en personalidad normal y sin
// disfraz; durmiendo_manta se mezcla con las variaciones del modo espera (almohada, puerro...).
const EXTRAS_MIKU = ['comiendo_onigiri', 'tomando_te', 'jugando_videojuegos', 'leyendo_manga', 'jugando_consola', 'comiendo_helado'];
const EXTRAS_DRACONIA = ['comiendo_pastel', 'tomando_te', 'jugando_videojuegos', 'leyendo', 'jugando_consola', 'comiendo_helado'];
const EXTRAS_PROB = 0.15;
const extras = { claudia: {}, claudia: {} }; // extras.claudia.tomando_te = url
// 21-11 (_antes_bostezo_pjs): bostezos de noche de cada personaje: extras\bostezando*.png (Claudia) y
// <claudia|claudia|claudia>\extras\bostezando*.png (bostezoImgs.claudia = [urls]); se suman a su durmiendo\05
const bostezoImgs = { claudia: [], claudia: [], claudia: [], claudia: [], claudia: [], claude: [] }; // 24-11: + Claudia; 25-11: + Claude
const DISFRAZ_CON_ICONOS = ['padoru']; // no se les pone la capa de íconos encima (ya los traen)
let paresBoca = []; // disfraz con caras\: [{c: url cerrada, a: [urls abiertas]}] (por número)
// Caras de la brujita (25-10, halloween\brujita\): con la personalidad brujita se usan todas (emociones al hablar,
// hechizo = entendí, caldero = procesando, gatito = relajada, escoba = sentada, saludo = al activarse o "saluda").
// Con el disfraz solo (u otra personalidad disfrazada) solo estas emociones al hablar: la magia es de la brujita.
const EMOCIONES_DISFRAZ = ['feliz', 'sorpresa', 'triste', 'enojada', 'relajada'];
let disfraz = '', dzActiva = ''; // dzActiva: carpeta del disfraz en uso ('' = sin disfraz o sin imágenes)
// Claudia Malfoid (25-10): con la personalidad 'claudia' la chibi es OTRO personaje (chibi\claudia\<expresión>[_N].png):
// se ve SOLO ella, nunca una cara de Claudia (si falta una imagen, su reposo). Manda sobre el disfraz de bruja.
// Encuadre coherente (sin cambiar de tamaño a mitad de una conversación): bustos para todo lo que pasa conversando
// (escuchar, pensar, herramientas, hablar y sus emociones) y cuerpo entero en reposo, saludo, sentada, despertar y las
// reacciones que llegan estando en reposo (clic = entendí, duda, error, confirmar): ahí usa las _2 de cuerpo entero.
// Sin imágenes propias de: cantar (habla con sus bustos; Claudia sí aparece a dúo o sola), dormir (sentada atenuada +
// "Zz"), bocas cerradas (una pose por frase). Si algún día existen claudia\durmiendo\01..10 o claudia\cantando\NN,
// se usan solas. (29-10: ya tiene cantando\ y durmiendo\; 04-11: bocas por grupo y esperando\ a dúo.)
const DRACONIA_CUERPO = ['reposo', 'reposo_2', 'reposo_3', 'centrada', 'saludo_1', 'sentada',
 'entendi_2', 'confirmar_2', 'duda_2', 'error_2', 'sorpresa_2', 'hablando_4',
 // 04-11 (draconia_hoja3_cuerpo): de pie, chasquido, mentón, apuntando, tropezón, reverencia, sillón y pasos al pasear
 'reposo_4', 'reposo_5', 'entendi_3', 'duda_3', 'confirmar_3', 'error_3', 'saludo_2', 'sentada_2',
 'caminando_1', 'caminando_2'];
const DRACONIA_ESCALA = { reposo: 1.045, centrada: 1.045 }; // reposo trae la cabeza ~4 % más chica que reposo_2/3
// 04-11: bustos de Claudia que ya traen su ícono dibujado (engranaje, monóculo): sin la capa de íconos encima
const DRACONIA_CON_ICONO = ['procesando_2', 'buscando_2'];
// 04-11 (_antes_hojas): bocas por GRUPO (tsundere, yandere, brujita/bruja y Claudia): cierra<grupo>.png = la pose con
// la boca cerrada y abierta<grupo>_N.png / media<grupo>_N.png = el MISMO dibujo con la boca abierta / a medias. Al
// hablar, a veces una frase entera mueve los labios con un grupo. Un grupo con nombre de emoción (cierrafeliz +
// abiertafeliz_N) se usa solo al hablar con esa emoción; los demás (cierrabrazos, cierravarita...) con "hablando".
const EMOCIONES_BOCA = ['feliz', 'triste', 'enojada', 'sorpresa', 'relajada', 'celosa'];
let cacheGruposBoca = new WeakMap();
function gruposBoca(set) { // set = {clave: [url...]} -> {hablando: [{c, a}], feliz: [{c, a}], ...}
 if (!set) return {};
 let g = cacheGruposBoca.get(set);
 if (g) return g;
 g = {};
 for (const k of Object.keys(set)) {
 const m = /^cierra([a-z]+)$/.exec(k);
 if (!m) continue;
 const abiertas = [...(set['abierta' + m[1]] || []), ...(set['media' + m[1]] || [])];
 if (!set[k].length || !abiertas.length) continue;
 (g[EMOCIONES_BOCA.includes(m[1]) ? m[1] : 'hablando'] ||= []).push({ c: set[k][0], a: abiertas, nombre: m[1] });
 }
 cacheGruposBoca.set(set, g);
 return g;
}
// una frase con labios de un grupo: abre y cierra al ritmo de las vocales (o de sílabas) sin fundido
function bocaDeGrupo(par, ahora) {
 let abrir;
 if (Date.now() - vocalVista < 400) abrir = !!vocal;
 else {
 if (ahora > pBoca.hasta) { pBoca.abierta = !pBoca.abierta; pBoca.hasta = ahora + (pBoca.abierta ? 0.13 : 0.08) + Math.random() * 0.14; pBoca.u = ''; }
 abrir = pBoca.abierta;
 }
 if (!abrir) return { u: par.c, rapido: true };
 if (!pBoca.u || ahora > pBoca.cambio || !par.a.includes(pBoca.u)) { pBoca.u = elegir(par.a, pBoca.u); pBoca.cambio = ahora + 0.25 + Math.random() * 0.3; }
 return { u: pBoca.u, rapido: true };
}
// ¿esta frase va con un grupo de bocas? (se decide una vez por frase; prob = parte de las frases que lo usan)
function grupoDeFrase(set, clave, prob) {
 const ops = gruposBoca(set)[clave];
 if (pBoca.gF !== frase.hasta || pBoca.gClave !== clave) {
 pBoca.gF = frase.hasta; pBoca.gClave = clave;
 pBoca.grupo = ops && ops.length && Math.random() < prob ? elegir(ops, pBoca.grupo) : null;
 pBoca.u = '';
 }
 return pBoca.grupo && ops && ops.includes(pBoca.grupo) ? pBoca.grupo : null;
}
const dImgs = { busto: {}, cuerpo: {} }; // dImgs.busto.hablando = [url...], dImgs.cuerpo.reposo = [url...]
// 04-11 (_antes_draconia_pers): personalidades de Claudia (estado_vivo "draconia_personalidad": tsundere | yandere |
// brujita). Sus imágenes en chibi\claudia\<pers>\ con los MISMOS nombres que la Claudia normal; la que falte sale de
// la Claudia normal (por expresión: si la tsundere no trae "duda", usa la duda de siempre).
// 04-11 (_antes_chibi_sensei): 'sensei' = Claudia profesora (chibi\claudia\sensei\), con estado_vivo "sensei": true
// (Claudia sensei: Claudia deja draconia_personalidad en normal durante la clase). Mismas reglas: lo que falte, la normal.
// 05-11 (_antes_chibi_personalidades): + kuudere, genki y mayordoma (chibi\claudia\<pers>\; lo que falte, la normal)
const DRACONIA_PERS = ['tsundere', 'yandere', 'brujita', 'sensei', 'kuudere', 'genki', 'mayordoma'];
const dPers = {}; // dPers.tsundere = {busto: {...}, cuerpo: {...}}
let drPers = 'normal';
const cacheDSet = {};
// 05-11 (_antes_personajes): OTROS PERSONAJES (Claudia: VOICEVOX; Zundamon se quitó el 05-11). Imágenes en chibi\<pj>\ con los MISMOS
// nombres que la Claudia (reposo, cierrahabla + mediahabla_1/abiertahabla_1, feliz_1, triste_1, duda, sorpresa_1,
// entendi, saludo_1...). Se dibujan con el mismo camino que Claudia (imagenDraconia/dSet) pero SIN respaldo de la
// Claudia: lo que falte = su propio reposo. Dormir/cantar/esperar: no tienen poses (sentada = reposo atenuado,
// cantan con sus bustos), nunca las de Claudia ni de Claudia.
const OTROS_PJ = ['claudia', 'claudia', 'claudia', 'claudia', 'claude']; // 24-11 (_antes_teto_pj): + Kasane Claudia (en borrador sin imágenes) // 05-11 (_antes_overlord): + Claudia y Claudia // 25-11 (_antes_claude_pj): + Claude (waifu)
// personajes SIN japonés (el menú no muestra "Idioma"). 05-11 tarde (_antes_idioma_overlord): Claudia y Claudia
// ya hablan japonés, así que hoy la lista queda vacía (todos tienen "Idioma ▸")
const SOLO_ESPANOL = [];
const oImgs = {}; // oImgs.claudia = {busto: {...}, cuerpo: {...}}
for (const k of OTROS_PJ) oImgs[k] = { busto: {}, cuerpo: {} };
const esDraconiaReal = () => personaje === 'claudia'; // dormir/cantar/esperar con poses de Claudia
// 05-11 (_antes_overlord): Claudia y Claudia tienen su propio <pj>\durmiendo\01..10 (mismo orden que Claudia)
// 05-11 (_antes_playa_dormir): con disfraz (playa) usa <pj>\playa\durmiendo\ (dormirImgs['claudia|playa']); si no hay, la normal
// 25-11 (_antes_fondos): Claudia con personalidad usa claudia\<pers>\durmiendo\ y \cantando\ si existen
// (dormirImgs['claudia|tsundere'], canto['claudia|tsundere']); si no (genki, mayordoma, disfraces), las normales.
// Su durmiendo\05 de personalidad NO es bostezo (sentada medio dormida: Claudia tiene insomnio).
// 26-11 (_antes_chatgpt): Claudia/Claudia/Claudia (y Claude) con PERSONALIDAD y sin disfraz duermen, cantan y esperan
// con <pj>\<pers>\durmiendo|cantando|esperando\ si existen (dormirImgs['claudia|tsundere']...); con disfraz manda el
// disfraz (<pj>\<disfraz>\...: pijama, invierno, bruja...); lo que falte = las normales, como antes.
const clavePersPj = () => (pjPers !== 'normal' && !disfrazPj[personaje] && persPjActivas(personaje).includes(pjPers)
 ? personaje + '|' + pjPers : '');
const deRopaPj = t => (disfrazPj[personaje] && t[personaje + '|' + disfrazPj[personaje]])
 || (clavePersPj() && t[clavePersPj()]) || t[personaje];
const dDormir = () => (esDraconiaReal() ? dormirImgs['claudia|' + drPers] || dormirImgs.claudia
 : OTROS_PJ.includes(personaje) ? (deRopaPj(dormirImgs) || null) : null);
// 05-11 (_antes_imgs_overlord): cantar y esperar su turno a dúo con SUS poses (claudia\cantando\, claudia\cantando\,
// claudia\esperando\...); sin poses propias (Claudia) = null: canta con sus bustos, nunca con las de Claudia
// 06-11 (_antes_disfraces_nuevos): con el traje de playa puesto, <pj>\playa\cantando\ y \esperando\ (canto['claudia|playa'])
const cantoPj = () => (esDraconiaReal() ? canto['claudia|' + drPers] || canto.claudia : OTROS_PJ.includes(personaje)
 ? deRopaPj(canto) : null) || null; // 26-11 (_antes_chatgpt): + su personalidad (deRopaPj)
const esperaPj = () => (esDraconiaReal() ? espera['claudia|' + drPers] || espera.claudia : OTROS_PJ.includes(personaje) // 26-11 tarde: + su disfraz
 ? deRopaPj(espera) : null) || null;
const claveCantoPj = () => (OTROS_PJ.includes(personaje) && canto[personaje] ? personaje : 'claudia'); // fila de NIVEL_POSE
// 05-11 (_antes_disfraz_playa): disfraces de los otros personajes. Cada uno recuerda el suyo (config.json
// "chibi_disfraz_pj": {"claudia": "playa", ...}; aparte de "chibi_disfraz", que es el de Claudia/Claudia). Imágenes en
// chibi\<pj>\<disfraz>\ con los mismos nombres; lo que falte (durmiendo, caminando, enojada...) = las normales.
// 06-11 (_antes_disfraces_nuevos): + navidad, bruja, invierno, pijama y uniforme (mismos nombres que playa\)
const DISFRACES_PJ = { claudia: ['playa', 'navidad', 'bruja', 'invierno', 'pijama', 'uniforme', 'lluvia'], // 11-11: + lluvia (clima)
 claudia: ['playa', 'navidad', 'bruja', 'invierno', 'pijama', 'uniforme', 'lluvia'],
 // 24-11 (_antes_teto_pj): Claudia = los de Claudia + su panadera con baguette (chibi\claudia\<disfraz>\)
 claudia: ['playa', 'navidad', 'bruja', 'padoru', 'invierno', 'pijama', 'uniforme', 'panadera', 'lluvia'],
 // 25-11 (_antes_claude_pj): Claude = los de Claudia (chibi\claude\<disfraz>\; lo que falte = su imagen normal)
 claude: ['playa', 'navidad', 'bruja', 'padoru', 'invierno', 'pijama', 'uniforme', 'astronoma', 'lluvia'] }; // 25-11 noche: + astrónoma (_antes_claude_extras)
const NOMBRE_DISFRAZ = { bruja: 'Bruja', padoru: 'Padoru de Slytherin', navidad: 'Navidad', playa: 'Playa',
 invierno: 'Invierno', pijama: 'Pijama', uniforme: 'Uniforme', lluvia: 'Lluvia', panadera: 'Panadera', astronoma: 'Astrónoma' };
const disfrazPj = {}; // disfrazPj.claudia = 'playa' | ''
const cacheOSet = {}; // 'claudia|playa' -> {busto, cuerpo} mezclado
function mezclarSet(base, p) { // p (personalidad o disfraz) sobre base; bocas todas de p si trae alguna
 const esBoca = k => /^(?:cierra|abierta|media)[a-z]+$/.test(k);
 const busto = { ...base.busto };
 if (Object.keys(p.busto).some(esBoca)) for (const k of Object.keys(busto)) if (esBoca(k)) delete busto[k];
 const cuerpo = { ...base.cuerpo };
 if (Object.keys(p.cuerpo).some(esBoca)) for (const k of Object.keys(cuerpo)) if (esBoca(k)) delete cuerpo[k];
 for (const k of Object.keys(p.busto)) delete cuerpo[k];
 for (const k of Object.keys(p.cuerpo)) delete busto[k];
 return { busto: { ...busto, ...p.busto }, cuerpo: { ...cuerpo, ...p.cuerpo } };
}
// 05-11 (_antes_pers_overlord): personalidades de Claudia y Claudia (estado_vivo "pj_personalidad": tsundere |
// sensei). Imágenes en chibi\<pj>\<tsundere|sensei>\ con los mismos nombres; lo que falte = su normal. Hoy no hay
// imágenes propias: se ven las normales (otro ayudante las generará). El disfraz puesto va encima de la personalidad.
// 06-11 (_antes_pers_nuevas_overlord): + yandere (tierna), genki, kuudere y mayordoma (las dos tienen las 4)
const PERS_PJ = ['tsundere', 'sensei', 'yandere', 'genki', 'kuudere', 'mayordoma'];
// 24-11 (_antes_teto_pj): Claudia tiene además la brujita (chibi\claudia\brujita\), como Claudia
const PERS_PJ_EXTRA = { claudia: ['brujita'], claude: ['brujita'] }; // 25-11: + Claude
// 26-11 (_antes_chatgpt): personalidad brujita y disfraz padoru de Claudia y Claudia (hojas C1 de ChatGPT): entran al
// menú SOLO cuando ya existe su <pj>\<carpeta>\reposo.png (claudia.py hace lo mismo al arrancar: misma condición).
const NUEVOS_SI_HAY = [['claudia', 'pers', 'brujita'], ['claudia', 'pers', 'brujita'],
 ['claudia', 'dz', 'padoru'], ['claudia', 'dz', 'padoru']];
function agregarNuevosSiHay(lista) {
 for (const [pj, tipo, v] of NUEVOS_SI_HAY) {
 if (!lista[pj + '/' + v + '/reposo.png']) continue;
 const arr = tipo === 'dz' ? DISFRACES_PJ[pj] : (PERS_PJ_EXTRA[pj] ||= []);
 if (arr && !arr.includes(v)) arr.push(v);
 }
}
const PERS_PJ_MENU = [['normal', 'Normal'], ['tsundere', 'Tsundere'], ['sensei', 'Sensei'], ['yandere', 'Yandere'],
 ['genki', 'Genki'], ['kuudere', 'Kuudere'], ['mayordoma', 'Mayordoma']].concat([['brujita', 'Brujita']]); // 24-11: brujita solo la ve Claudia (persPjActivas)
let pjPers = 'normal';
// 05-11 (_antes_imgs_overlord): personalidades EN BORRADOR (config.json "personalidades_borrador", p. ej.
// {"claudia": ["tsundere", "sensei"]}; main.js lo manda en J.ventana() como "personalidadesBorrador"). Mientras estén ahí:
// sin menú "Personalidad ▸" (si no le queda ninguna) y sin usar chibi\<pj>\<pers>\ aunque llegue "pj_personalidad".
let persBorrador = {};
function leerPersBorrador(v) {
 const b = v && v.personalidadesBorrador && typeof v.personalidadesBorrador === 'object' ? v.personalidadesBorrador : {};
 persBorrador = {};
 for (const pj of Object.keys(b)) if (Array.isArray(b[pj])) persBorrador[pj] = b[pj].map(x => String(x).toLowerCase());
}
const persPjActivas = pj => PERS_PJ.concat(PERS_PJ_EXTRA[pj] || []).filter(p => !(persBorrador[pj] || []).includes(p));
function dSet() { // {busto, cuerpo} de la personalidad de Claudia, con las normales de respaldo
 if (OTROS_PJ.includes(personaje)) { // 05-11: otro personaje, sin respaldo de Claudia
 const o = oImgs[personaje], dz = disfrazPj[personaje];
 const pd = dz && o.disfraces && o.disfraces[dz];
 const pp = pjPers !== 'normal' && persPjActivas(personaje).includes(pjPers) && o.pers && o.pers[pjPers];
 const hayPp = !!(pp && (Object.keys(pp.busto).length || Object.keys(pp.cuerpo).length));
 const base = hayPp ? (cacheOSet[personaje + '|p:' + pjPers] ||= mezclarSet(o, pp)) : o;
 if (!pd || !(pd.cuerpo.reposo || pd.busto.reposo)) return base; // sin disfraz (o sin sus imágenes)
 const clave = personaje + '|' + dz + (hayPp ? '|p:' + pjPers : '');
 return cacheOSet[clave] ||= mezclarSet(base, pd);
 }
 const p = dPers[drPers];
 if (!p) return dImgs;
 if (!cacheDSet[drPers]) {
 // bocas (cierra<g>/abierta<g>_N/media<g>_N): todas de la personalidad si trae alguna (si no, se mezclarían
 // labios de dos dibujos distintos); si no trae, las de la Claudia normal
 const esBoca = k => /^(?:cierra|abierta|media)[a-z]+$/.test(k);
 const busto = { ...dImgs.busto };
 if (Object.keys(p.busto).some(esBoca)) for (const k of Object.keys(busto)) if (esBoca(k)) delete busto[k];
 // 04-11 (_antes_chibi_sensei): una expresión que la personalidad trae (en busto o cuerpo) no se completa con la
 // de la Claudia normal en el otro grupo (si no, en reposo la "duda" de cuerpo entero normal tapaba la propia)
 const cuerpo = { ...dImgs.cuerpo };
 for (const k of Object.keys(p.busto)) delete cuerpo[k];
 for (const k of Object.keys(p.cuerpo)) delete busto[k];
 cacheDSet[drPers] = { busto: { ...busto, ...p.busto }, cuerpo: { ...cuerpo, ...p.cuerpo } };
 }
 return cacheDSet[drPers];
}
const escalaUrl = {}; // URL -> escala (para igualar el tamaño de la cabeza)
// 26-10: Claudia es un PERSONAJE (estado_vivo "personaje": "claudia"; "personalidad": "claudia" sigue valiendo)
// 05-11: "draconiaActiva" = hay OTRO personaje con imágenes propias (Claudia o Claudia) que reemplaza a Claudia
const draconiaActiva = () => (personaje === 'claudia' && !!(dImgs.cuerpo.reposo || dImgs.busto.reposo))
 || (OTROS_PJ.includes(personaje) && !!(oImgs[personaje].cuerpo.reposo || oImgs[personaje].busto.reposo));

// ------------------------------------------------------------------ elementos y medidas
const $ = id => document.getElementById(id);
const escena = $('escena'), sombra = $('sombra'), cuerpo = $('cuerpo'), sprite = $('sprite'), img = $('img'), img2 = $('img2'), icono = $('icono'), menu = $('menu');
let baseW = 190, baseH = 210, ex = 0, S = 170;
let win = { x: 0, y: 0, w: baseW, h: baseH, area: { x: 0, y: 0, width: 1920, height: 1040 } };
function encuadrar() {
 ex = Math.max(0, Math.round((window.innerHeight - baseH) / 2));
 Object.assign(escena.style, { left: ex + 'px', top: ex + 'px', width: baseW + 'px', height: baseH + 'px' });
 S = Math.round(Math.min(baseW * 0.92, baseH - 30));
 Object.assign(cuerpo.style, { width: S + 'px', height: S + 'px', left: Math.round((baseW - S) / 2) + 'px', top: (baseH - 6 - S) + 'px' });
 const ws = Math.round(S * 0.52), hs = Math.round(S * 0.1);
 Object.assign(sombra.style, { width: ws + 'px', height: hs + 'px', left: Math.round((baseW - ws) / 2) + 'px', top: (baseH - 6 - hs / 2) + 'px' });
 const ti = Math.round(S * 0.3);
 Object.assign(icono.style, { width: ti + 'px', height: ti + 'px', left: Math.round(S * 0.7) + 'px', top: Math.round(S * 0.0) + 'px' });
}
window.addEventListener('resize', encuadrar);
J.alRedimensionar(d => { if (d && d.w) { baseW = d.w; baseH = d.h; } setTimeout(() => { encuadrar(); refrescarVentana(); }, 30); });

async function refrescarVentana() {
 const v = await J.ventana();
 if (v && modo !== 'agarrada') win = v; else if (v) { win.area = v.area; win.w = v.w; win.h = v.h; win.pantalla = v.pantalla; }
 return win;
}
function mover(x, y) {
 const a = win.area;
 x = Math.max(a.x - win.w * 0.3, Math.min(a.x + a.width - win.w * 0.7, x));
 win.x = x; win.y = y;
 J.mover(Math.round(x), Math.round(y));
}
const sueloY = () => win.area.y + win.area.height - baseH; // pies sobre la barra de tareas

// ------------------------------------------------------------------ imágenes (PNG del usuario o marcadores)
const urls = {}; // expresión -> URL que se muestra
let hayBoca = false, hayReales = false, firmaImagenes = '';
const mascaras = new Map(); // URL -> alfa 64x64 (para saber si el mouse está sobre Claudia o sobre lo transparente)
// 19-11 (_antes_arranque_un_personaje): ARRANQUE CON UN SOLO PERSONAJE. La primera carga lee solo lo del personaje,
// personalidad y disfraz puestos (los de estado.json hasta que llega el primer estado de Claudia) + la base de Claudia
// (chicas, ~40 MB) + las poses de dúo; con eso Claudia se ve. Después (config "precargar_resto", true) y pasados
// "precargar_resto_espera_s" (20) con Claudia "En línea", el resto se lee DE A UNA y despacio a la caché (jugando: 1 por
// segundo; con menos de "precargar_resto_ram_min_mb" (3000) de RAM libre se pausa). Al terminar se arman todas las
// imágenes desde la caché (sin disco): cambiar de personaje/personalidad/disfraz queda instantáneo. Reemplaza a
// "chibi_solo_personaje_activo" (13-11). Lo que aún no está en caché y se pide (cambio antes de terminar) se lee enseguida.
let PRECARGA = { si: true, espera: 20, ramMin: 3000 };
let inicioPj = null; // {pj, pers, drPers, pjPers} de estado.json (main.js), hasta el primer estado
let precargaHecha = false, precargando = false, precargaOtraVez = false, jugandoAhora = false, enLinea = false;
let claveActiva = '', fueraUltima = 0, primeraCarga = true, ultimaReprecarga = 0;
let listoMostrar = null;
const trasMostrar = new Promise(r => { listoMostrar = r; });
// los otros módulos (mascotas, ventanas, juegos, actividades) leen sus imágenes recién cuando Claudia ya se ve
// 25-11 tarde (_antes_lalapipi_fix): el Proxy va sobre un objeto VACÍO, no sobre window.claudia. window.claudia viene de
// contextBridge (propiedades de solo lectura y no configurables): un Proxy sobre él que devuelve OTRA función rompe la
// regla de los Proxy y en Electron cada J.chibiLista()/J.chibiImagen() lanzaba TypeError -> los módulos (La La La Pi Pi
// Pi, mascotas, ventanas, juegos, actividades) recibían una lista vacía. En Node (pruebas) no fallaba: allí es un objeto común.
const JD = new Proxy({}, { get(t, k) {
 if (k === 'chibiLista' || k === 'chibiImagen') return async (...a) => { await trasMostrar; return J[k](...a); };
 return J[k];
} });
const CARP_PERS_MIKU = ['tsundere', 'yandere', 'sensei', 'kuudere', 'genki', 'mayordoma'];
const CARP_PERS_PJ = ['tsundere', 'sensei', 'yandere', 'genki', 'kuudere', 'mayordoma', 'brujita']; // 24-11: + brujita (Claudia)
const CARP_DZ_PJ = ['playa', 'navidad', 'bruja', 'invierno', 'pijama', 'uniforme', 'lluvia', 'padoru', 'panadera', 'astronoma']; // 24-11: + Claudia; 25-11 noche: + astrónoma (Claude)
const CARP_PERS_DR = ['tsundere', 'yandere', 'brujita', 'sensei', 'kuudere', 'genki', 'mayordoma',
 'navidad', 'playa', 'invierno', 'pijama', 'uniforme', 'lluvia'];
const CARP_DZ_MIKU = new Set(Object.values(DISFRACES).filter(Boolean));
let pjBorrador = []; // config "personajes_borrador" (no se precargan)
const esperarMs = ms => new Promise(r => setTimeout(r, ms));
const deOtroModulo = a => a.startsWith('mascotas/') || /(^|\/)ventanas\//.test(a)
 || /(^|\/)(juegos|emociones|saludo)\//.test(a) || /(^|\/)(pausa_activa|vida_propia|teclado)\//.test(a)
 || /(^|\/)lalapipi(_meme|_4)?\//.test(a) // 25-11 (+ _4 las cuatro): los cuadros del meme los lee lalapipi_chibi.js al empezar (no se precargan)
 || a.startsWith('maitake/') // 25-11 (_antes_maitake): los hongos los lee maitake_chibi.js al empezar
 || a.startsWith('instrumentos/') // 27-11 (_antes_instrumentos): cuadros de instrumentos (instrumentos_chibi.js, al cantar)
 || a.startsWith('memes/'); // 26-11 (_antes_memes): cuadros de los memes (meme_chibi.js) y miradas (claude_viva.js): cada uno los lee al usarlos
function activoAhora() { // lo que se ve ahora (o lo de la última vez, antes del primer estado)
 if (primerEstado && inicioPj) return inicioPj;
 return { pj: personaje, pers: personalidad, drPers, pjPers };
}
function claveDeActivo(s) { // solo lo que cambia qué carpetas hacen falta
 const p = s.pj === 'claudia' ? s.pers : s.pj === 'claudia' ? s.drPers : s.pjPers;
 return s.pj + '|' + p + '|' + disfraz + '|' + (OTROS_PJ.includes(s.pj) ? disfrazPj[s.pj] || '' : '');
}
function enActivo(a, s, dz) { // ¿esta imagen es del personaje/personalidad/disfraz puestos (o de la base)?
 if (deOtroModulo(a)) return true; // los leen sus módulos (quedan en la lista como antes)
 const p = a.toLowerCase().split('/');
 if (p.length === 1) return true; // 00_reposo..12_centrada de la Claudia
 const top = p[0], seg = p[1];
 if (OTROS_PJ.includes(top)) {
 if (top === 'claudia' && p.length > 2 && (seg === 'cantando' || seg === 'esperando')) return true; // 24-11: dúo con Claudia
 if (top !== s.pj) return false;
 if (p.length === 2) return true;
 if (CARP_PERS_PJ.includes(seg)) return seg === s.pjPers;
 if (CARP_DZ_PJ.includes(seg)) return seg === (disfrazPj[top] || '');
 return true; // durmiendo, cantando, esperando, coqueta
 }
 if (top === 'claudia') {
 if (p.length > 2 && (seg === 'cantando' || seg === 'esperando')) return true; // dúos con Claudia
 if (s.pj !== 'claudia') return false;
 if (p.length > 2 && CARP_PERS_DR.includes(seg)) return seg === s.drPers || seg === disfraz || seg === dz;
 return true;
 }
 if (CARP_PERS_MIKU.includes(top)) return s.pj === 'claudia' && top === s.pers;
 if (CARP_DZ_MIKU.has(top)) return top === dz;
 return true; // base de la Claudia: bocas, hablando, variantes, normal, cantando, durmiendo, extras, claudia...
}
function enBorrador(a) { // personajes y personalidades en borrador: no se precargan (no se usan)
 const p = a.toLowerCase().split('/');
 if (p[0] === 'claudia' && (p[1] === 'cantando' || p[1] === 'esperando')) return false; // 24-11: dúo con Claudia (siempre)
 if (pjBorrador.includes(p[0])) return true;
 return OTROS_PJ.includes(p[0]) && p.length > 2 && (persBorrador[p[0]] || []).includes(p[1]);
}
function revisarActivo() { // cambió el personaje/personalidad/disfraz: si falta algo en memoria, leerlo ya
 const k = claveDeActivo(activoAhora());
 if (k === claveActiva) return;
 claveActiva = k;
 if (primeraCarga || fueraUltima > 0) cargarImagenes(); // en fila; si ya está todo, la firma no cambia
}
async function ramLibreMb() {
 try { const r = await J.ramLibre(); return Number(r) > 0 ? Number(r) : 0; } catch (e) { return 0; }
}
async function precargarResto() {
 if (!PRECARGA.si) return;
 if (precargando) { precargaOtraVez = true; return; }
 precargando = true;
 try {
 do {
 precargaOtraVez = false;
 let lista = {};
 try { lista = (await J.chibiLista()) || {}; } catch (e) { }
 const s = activoAhora();
 const prio = a => { // primero lo del personaje puesto, luego la Claudia y Claudia, Overlord y los disfraces
 const top = a.toLowerCase().split('/')[0];
 if (top === s.pj) return 0;
 if (OTROS_PJ.includes(top)) return 2;
 if (CARP_DZ_MIKU.has(top)) return 3;
 return 1;
 };
 const faltan = Object.keys(lista).filter(a => !deOtroModulo(a) && !enBorrador(a)
 && !(cacheImg.has(a) && cacheImg.get(a).mtime === lista[a])).sort((x, y) => prio(x) - prio(y));
 if (!faltan.length) { precargaHecha = true; continue; }
 const t0 = performance.now();
 let n = 0, bytes = 0, avisoRam = false;
 for (const a of faltan) {
 if (n % 40 === 0) { // semáforo de RAM: con poca RAM libre se espera (revisa cada 60 s)
 let ram = await ramLibreMb();
 while (ram && ram < PRECARGA.ramMin) {
 if (!avisoRam) { log('precarga: en pausa, poca RAM libre (' + ram + ' MB < ' + PRECARGA.ramMin + ')'); avisoRam = true; }
 await esperarMs(60000); ram = await ramLibreMb();
 }
 }
 if (cacheImg.has(a) && cacheImg.get(a).mtime === lista[a]) continue; // la leyó un cambio de personaje
 try { const b = await leerBlob(a, lista[a]); if (b) { n++; bytes += b.size || 0; } } catch (e) { }
 await esperarMs(jugandoAhora ? 1000 : 15); // de a una y despacio (jugando, una por segundo)
 }
 let total = 0; for (const c of cacheImg.values()) total += (c.blob && c.blob.size) || 0;
 log('precarga: ' + n + ' imágenes más (' + Math.round(bytes / 1048576) + ' MB) en ' + ((performance.now() - t0) / 1000).toFixed(1)
 + ' s; en memoria ' + cacheImg.size + ' imágenes, ' + Math.round(total / 1048576) + ' MB');
 precargaHecha = true;
 // todas armadas desde la caché (sin disco): cambios instantáneos. Se espera a que esté tranquila (no a mitad
 // de una frase o canción: cambiarían las listas de poses; tope 5 min)
 const tope = Date.now() + 300000;
 while (fase !== 'esperando' && Date.now() < tope) await esperarMs(1000);
 await cargarImagenes();
 } while (precargaOtraVez);
 } finally { precargando = false; }
}
async function arrancarPrecarga() {
 if (!PRECARGA.si) return;
 await esperarMs(PRECARGA.espera * 1000);
 const tope = Date.now() + 120000; // Claudia "En línea" (estado_vivo "en_linea"); sin ese dato, a los 2 min igual
 while (!enLinea && Date.now() < tope) await esperarMs(1000);
 precargarResto();
}
// 13-11 (_antes_ram): las cargas van en fila (antes un cambio de disfraz o de personaje en plena carga podía mezclar dos)
let colaImgs = Promise.resolve();
function cargarImagenes() {
 const p = colaImgs.then(() => cargarImagenesYa()).catch(e => log('carga de imágenes: ' + e));
 colaImgs = p;
 return p;
}
async function cargarImagenesYa() {
 let lista = {};
 try { lista = (await J.chibiLista()) || {}; } catch (e) { }
 agregarNuevosSiHay(lista); // 26-11 (_antes_chatgpt): brujita y padoru de Claudia/Claudia, si ya hay imágenes
 // disfraz puesto y con imágenes: su carpeta reemplaza a las de Claudia (dz + '/' + nombre normal)
 const dzPedida = DISFRACES[disfraz] || '';
 const dz = dzPedida && Object.keys(lista).some(f => f.startsWith(dzPedida + '/')) ? dzPedida : '';
 if (dzPedida && !dz) log('disfraz ' + disfraz + ': no hay imágenes en chibi\\' + dzPedida + ' (sigo sin disfraz)');
 // 06-11 (_antes_optim_carga): la caché suelta lo que ya no está o cambió (mtime de chibiLista). 19-11: se mira contra
 // la lista COMPLETA (la precarga puede estar agregando imágenes de otros personajes en paralelo)
 for (const [a, c] of cacheImg) if (lista[a] !== c.mtime) cacheImg.delete(a);
 // 19-11 (_antes_arranque_un_personaje): solo lo del personaje/personalidad/disfraz puestos + lo que ya está en memoria
 // (precargado). Con todo precargado la lista queda entera y la firma no cambia: cambiar de personaje no lee nada.
 const s = activoAhora();
 claveActiva = claveDeActivo(s);
 let fuera = 0;
 for (const a of Object.keys(lista)) {
 if (enActivo(a, s, dz) || cacheImg.has(a)) continue;
 delete lista[a];
 if (!enBorrador(a)) fuera++;
 }
 fueraUltima = fuera;
 const firma = JSON.stringify(lista) + '|' + dz;
 if (firma === firmaImagenes) return;
 firmaImagenes = firma;
 dzActiva = dz;
 // lo que falta se lee antes, de a LEER_A_LA_VEZ. Después la asignación de abajo corre igual que antes, en el mismo
 // orden, pero sacando cada imagen de la caché. (Antes se saltaban aquí las carpetas de los otros disfraces de Claudia;
 // desde el 19-11 ya no están en la lista hasta que la precarga las lee.)
 const t0 = performance.now();
 const faltan = Object.keys(lista).filter(a => !cacheImg.has(a) && !deOtroModulo(a)); // (mascotas, ventanas, juegos,
 // emociones, saludo, pausa_activa, vida_propia, teclado: las leen sus módulos, no van a esta caché)
 let sig = 0;
 await Promise.all(Array.from({ length: Math.min(LEER_A_LA_VEZ, faltan.length) }, async () => {
 while (sig < faltan.length) { const a = faltan[sig++]; try { await leerBlob(a, lista[a]); } catch (e) { } }
 }));
 const viejas = cargadas; // se sueltan al final (las que ya no se usan: cada carga crea URLs nuevas)
 cargadas = [];
 const leer = async (archivo) => {
 try {
 const blob = await leerBlob(archivo, lista[archivo]);
 if (!blob) return null;
 // 26-11: chibi:// = la misma dirección siempre (cambia con el mtime); no se suelta. Blob = URL nueva por cada uso.
 const u = blob.url || URL.createObjectURL(blob); // URL nueva por cada uso (igual que antes), el Blob sale de la caché
 if (!blob.url) cargadas.push(u);
 conIcono[u] = VARIANTES_CON_ICONO.includes(archivo);
 return u;
 } catch (e) { log('no pude leer ' + archivo + ': ' + e); return null; }
 };
 const reales = {};
 const conNombresD = DISFRAZ_NOMBRES_D.includes(dz); // 06-11: playa/invierno/pijama/uniforme (nombres de Claudia)
 for (const [clave, archivo] of Object.entries(ARCHIVOS)) {
 const ruta = conNombresD ? (ARCHIVOS_D[clave] ? dz + '/' + ARCHIVOS_D[clave] : '') : dz ? dz + '/' + archivo : archivo;
 if (ruta && lista[ruta]) reales[clave] = await leer(ruta);
 // 06-11 (_antes_disfraces_nuevos): Navidad ya tiene sentada propia (navidad\caras\sentada_1)
 else if (dz && clave === 'sentada' && lista[dz + '/caras/sentada_1.png']) reales[clave] = await leer(dz + '/caras/sentada_1.png');
 // 05-11: disfraz sin sentada propia: se sienta con la ropa normal
 else if (dz && clave === 'sentada' && DISFRAZ_ROPA_NORMAL.includes(dz) && lista[archivo]) reales[clave] = await leer(archivo);
 }
 hayReales = Object.keys(reales).some(k => k !== 'boca' && reales[k]);
 for (const clave of Object.keys(ARCHIVOS)) {
 if (clave === 'boca') { urls.boca = reales.boca || (hayReales ? '' : await marcador('hablando', true)); continue; }
 if (clave === 'sentada') { urls.sentada = reales.sentada || ''; continue; }
 urls[clave] = reales[clave] || (hayReales ? (reales.reposo || reales.escuchando) : null) || await marcador(clave);
 }
 // variantes, poses para hablar y bocas
 for (const k in variantes) delete variantes[k];
 poses = []; for (const k in bocas) delete bocas[k];
 for (const k in pImgs) delete pImgs[k];
 for (const k in canto) delete canto[k];
 for (const k in espera) delete espera[k];
 for (const k in dormirImgs) delete dormirImgs[k];
 miraCompa.clear(); gruposCache.clear();
 dImgs.busto = {}; dImgs.cuerpo = {}; for (const k in escalaUrl) delete escalaUrl[k];
 for (const k in dPers) delete dPers[k];
 for (const k in cacheDSet) delete cacheDSet[k];
 for (const k of OTROS_PJ) oImgs[k] = { busto: {}, cuerpo: {} };
 for (const k in cacheOSet) delete cacheOSet[k];
 extras.claudia = {}; extras.claudia = {};
 for (const k in bostezoImgs) bostezoImgs[k] = []; // 21-11 (_antes_bostezo_pjs)
 const paresTmp = {};
 for (const archivo of Object.keys(lista).sort()) {
 let m;
 // 21-11 (_antes_bostezo_pjs): bostezos de noche de cada personaje (extras\bostezando.png, bostezando_2.png...)
 if ((m = /^(?:(claudia|claudia|claudia|claudia|claude)\/)?extras\/(bostezando(?:_\d+)?)\.png$/i.exec(archivo))) {
 const quien = (m[1] || 'claudia').toLowerCase();
 const u = await leer(archivo);
 if (u) {
 bostezoImgs[quien].push(u); conIcono[u] = 'dormir';
 if (quien === 'claudia' && m[2].toLowerCase() === 'bostezando') extras.claudia.bostezando = u;
 }
 continue;
 }
 if (/^(claudia|claudia|claudia|claude)\/extras\//i.test(archivo)) continue; // 21-11: lo demás de su extras\ aún no se usa
 // 06-11 (_antes_disfraces_nuevos): extras del día a día (solo los de EXTRAS_MIKU / EXTRAS_DRACONIA y durmiendo_manta)
 if ((m = /^(claudia\/)?extras\/([a-z_]+)\.png$/i.exec(archivo))) {
 const quien = m[1] ? 'claudia' : 'claudia', n = m[2].toLowerCase();
 if ((quien === 'claudia' ? EXTRAS_MIKU : EXTRAS_DRACONIA).includes(n) || n === 'durmiendo_manta'
 || (quien === 'claudia' && n === 'aburrida') // 11-11 (_antes_aburrida): extras\aburrida.png
 || (quien === 'claudia' && n === 'bostezando')) { // 11-11 (_antes_bostezos): bostezos de noche
 const u = await leer(archivo);
 if (u) { extras[quien][n] = u; conIcono[u] = n === 'durmiendo_manta' || n === 'bostezando' ? 'dormir' : 'claudia'; }
 }
 continue;
 }
 // 06-11 (_antes_disfraces_nuevos): <claudia|claudia>\playa\(cantando|esperando)\NN.png -> canto['claudia|playa']
 // 26-11 (_antes_chatgpt): + todos sus disfraces y personalidades (<pj>\<clave>\cantando|esperando\ -> canto['claudia|tsundere'])
 if ((m = /^(claudia|claudia|claudia|claude)\/(playa|navidad|bruja|invierno|pijama|uniforme|lluvia|padoru|panadera|astronoma|tsundere|sensei|yandere|genki|kuudere|mayordoma|brujita)\/(cantando|esperando)\/([^/]+)\.png$/i.exec(archivo))) {
 const u = await leer(archivo);
 if (u) {
 const k = m[1].toLowerCase() + '|' + m[2].toLowerCase(), ca = m[3].toLowerCase() === 'cantando';
 ((ca ? canto : espera)[k] ||= []).push(u); conIcono[u] = 'canto';
 if (ca) cantoNum[u] = parseInt(m[4], 10) || 0;
 if (MIRA_COMPANERA.includes(m[3].toLowerCase() + '/' + m[4])) miraCompa.add(u);
 }
 continue;
 }
 // 05-11 (_antes_disfraz_playa): disfraz de otro personaje (claudia\playa\...), mismos nombres que su carpeta normal
 // (06-11 _antes_disfraces_nuevos: + navidad, bruja, invierno, pijama, uniforme)
 if ((m = /^(claudia|claudia|claudia|claude)\/(playa|navidad|bruja|invierno|pijama|uniforme|lluvia|padoru|panadera|astronoma)\/([a-z]+)(?:_(\d+))?\.png$/i.exec(archivo))) {
 const u = await leer(archivo);
 if (u) {
 const o = oImgs[m[1].toLowerCase()];
 const set = ((o.disfraces ||= {})[m[2].toLowerCase()] ||= { busto: {}, cuerpo: {} });
 const k = m[3].toLowerCase(), nombre = k + (m[4] ? '_' + m[4] : '');
 const grupo = DRACONIA_CUERPO.includes(nombre) ? set.cuerpo : set.busto;
 (grupo[k] ||= []).push(u); conIcono[u] = 'claudia';
 }
 continue;
 }
 // 05-11 (_antes_pers_overlord): personalidad de otro personaje (claudia\tsundere\, claudia\sensei\...)
 if ((m = /^(claudia|claudia|claudia|claude)\/(tsundere|sensei|yandere|genki|kuudere|mayordoma|brujita)\/([a-z]+)(?:_(\d+))?\.png$/i.exec(archivo))) {
 const u = await leer(archivo);
 if (u) {
 const o = oImgs[m[1].toLowerCase()];
 const set = ((o.pers ||= {})[m[2].toLowerCase()] ||= { busto: {}, cuerpo: {} });
 const k = m[3].toLowerCase(), nombre = k + (m[4] ? '_' + m[4] : '');
 const grupo = DRACONIA_CUERPO.includes(nombre) ? set.cuerpo : set.busto;
 (grupo[k] ||= []).push(u); conIcono[u] = 'claudia';
 }
 continue;
 }
 // 05-11 (_antes_personajes): otros personajes (claudia\), mismos nombres que la Claudia
 if ((m = /^(claudia|claudia|claudia|claudia|claude)\/([a-z]+)(?:_(\d+))?\.png$/i.exec(archivo))) {
 const u = await leer(archivo);
 if (u) {
 const set = oImgs[m[1].toLowerCase()], k = m[2].toLowerCase(), nombre = k + (m[3] ? '_' + m[3] : '');
 const grupo = DRACONIA_CUERPO.includes(nombre) ? set.cuerpo : set.busto;
 (grupo[k] ||= []).push(u); conIcono[u] = 'claudia';
 }
 continue;
 }
 // 25-11 (_antes_fondos): Claudia canta y duerme con la ropa de su personalidad: claudia\<pers>\cantando\NN.png
 // -> canto['claudia|<pers>'] y claudia\<pers>\durmiendo\NN.png -> dormirImgs['claudia|<pers>'] (cantoPj/dDormir)
 // (26-11 tarde _antes_chibi_tarde: + sus disfraces playa/padoru/bruja y esperando\ -> espera['claudia|<disfraz>'])
 // (01-12 _antes_chatgpt_ultimo: + navidad, pijama, invierno, uniforme y lluvia)
 if ((m = /^claudia\/(tsundere|yandere|brujita|sensei|kuudere|genki|mayordoma|playa|padoru|bruja|navidad|pijama|invierno|uniforme|lluvia)\/(cantando|durmiendo|esperando)\/([^/]+)\.png$/i.exec(archivo))) {
 const u = await leer(archivo);
 if (u) {
 const k = 'claudia|' + m[1].toLowerCase();
 if (m[2].toLowerCase() === 'cantando') { (canto[k] ||= []).push(u); conIcono[u] = 'canto'; cantoNum[u] = parseInt(m[3], 10) || 0; }
 else if (m[2].toLowerCase() === 'esperando') { (espera[k] ||= []).push(u); conIcono[u] = 'canto'; }
 else if (parseInt(m[3], 10)) { (dormirImgs[k] ||= {})[parseInt(m[3], 10)] = u; conIcono[u] = 'dormir'; }
 }
 continue;
 }
 // Claudia (25-10): se carga siempre (también con disfraz) para cambiar de personalidad al instante
 if ((m = /^claudia\/([a-z]+)(?:_(\d+))?\.png$/i.exec(archivo))) {
 const u = await leer(archivo);
 if (u) {
 const k = m[1].toLowerCase(), nombre = k + (m[2] ? '_' + m[2] : '');
 const grupo = DRACONIA_CUERPO.includes(nombre) ? dImgs.cuerpo : dImgs.busto;
 (grupo[k] ||= []).push(u); conIcono[u] = DRACONIA_CON_ICONO.includes(nombre) ? 'draconia_icono' : 'claudia';
 if (DRACONIA_ESCALA[nombre]) escalaUrl[u] = DRACONIA_ESCALA[nombre];
 }
 continue;
 }
 // 04-11 (_antes_draconia_pers): claudia\<tsundere|yandere|brujita>\<expresión>[_N].png (mismos nombres)
 // (05-11: también claudia\navidad\ = su disfraz de Navidad, que se usa como una "personalidad" más)
 // (06-11 _antes_disfraces_nuevos: + playa, invierno, pijama, uniforme: sus disfraces, igual que navidad)
 if ((m = /^claudia\/(tsundere|yandere|brujita|sensei|kuudere|genki|mayordoma|navidad|playa|invierno|pijama|uniforme|lluvia|bruja|padoru)\/([a-z]+)(?:_(\d+))?\.png$/i.exec(archivo))) { // 26-11 tarde: + bruja, padoru
 const u = await leer(archivo);
 if (u) {
 const p = m[1].toLowerCase(), k = m[2].toLowerCase(), nombre = k + (m[3] ? '_' + m[3] : '');
 const set = (dPers[p] ||= { busto: {}, cuerpo: {} });
 const grupo = DRACONIA_CUERPO.includes(nombre) ? set.cuerpo : set.busto;
 (grupo[k] ||= []).push(u); conIcono[u] = DRACONIA_CON_ICONO.includes(nombre) ? 'draconia_icono' : 'claudia';
 // (la profesora ya viene recortada a la escala de su reposo: sin el +4,5 % del reposo normal)
 if (DRACONIA_ESCALA[nombre] && p !== 'sensei') escalaUrl[u] = DRACONIA_ESCALA[nombre];
 }
 continue;
 }
 // 04-11: Claudia esperando su turno a dúo (micrófono bajado): claudia\esperando\NN.png
 if ((m = /^claudia\/esperando\/([^/]+)\.png$/i.exec(archivo))) {
 const u = await leer(archivo);
 if (u) { (espera.claudia ||= []).push(u); conIcono[u] = 'canto';
 if (MIRA_COMPANERA.includes('esperando/' + m[1])) miraCompa.add(u); }
 continue;
 }
 if ((m = /^claudia\/durmiendo\/(\d+)\.png$/i.exec(archivo))) {
 const u = await leer(archivo);
 if (u) { (dormirImgs.claudia ||= {})[parseInt(m[1], 10)] = u; conIcono[u] = 'dormir'; }
 continue;
 }
 // 05-11 (_antes_overlord): <claudia|claudia>\durmiendo\NN.png (dDormir las usa con ese personaje puesto)
 // (06-11 _antes_disfraces_nuevos: + claudia\durmiendo\, mismo orden)
 if ((m = /^(claudia|claudia|claudia|claudia|claude)\/durmiendo\/(\d+)\.png$/i.exec(archivo))) {
 const u = await leer(archivo);
 if (u) { (dormirImgs[m[1].toLowerCase()] ||= {})[parseInt(m[2], 10)] = u; conIcono[u] = 'dormir'; }
 continue;
 }
 // 05-11 (_antes_playa_dormir): <claudia|claudia>\playa\durmiendo\NN.png -> dormirImgs['claudia|playa'] (dDormir)
 // 26-11 (_antes_chatgpt): + todos sus disfraces (pijama, invierno, bruja...) y personalidades -> dormirImgs['claudia|tsundere']
 if ((m = /^(claudia|claudia|claudia|claude)\/(playa|navidad|bruja|invierno|pijama|uniforme|lluvia|padoru|panadera|astronoma|tsundere|sensei|yandere|genki|kuudere|mayordoma|brujita)\/durmiendo\/(\d+)\.png$/i.exec(archivo))) {
 const u = await leer(archivo);
 if (u) { (dormirImgs[m[1].toLowerCase() + '|' + m[2].toLowerCase()] ||= {})[parseInt(m[3], 10)] = u; conIcono[u] = 'dormir'; }
 continue;
 }
 // 05-11 (_antes_imgs_overlord): <claudia|claudia>\cantando\01..15 (01..10 en el orden de la Claudia, 11..15 como
 // la Claudia) y \esperando\01..05 (su turno a dúo; 05 de perfil a la derecha). canto[pj] / espera[pj]
 if ((m = /^(claudia|claudia|claude)\/(cantando|esperando)\/([^/]+)\.png$/i.exec(archivo))) { // 25-11: + Claude
 const u = await leer(archivo);
 if (u) {
 const pj = m[1].toLowerCase(), ca = m[2].toLowerCase() === 'cantando';
 ((ca ? canto : espera)[pj] ||= []).push(u); conIcono[u] = 'canto';
 if (ca) cantoNum[u] = parseInt(m[3], 10) || 0;
 if (MIRA_COMPANERA.includes(m[2].toLowerCase() + '/' + m[3])) miraCompa.add(u);
 }
 continue;
 }
 // 05-11 (_antes_imgs_overlord): claudia\coqueta\<nombre>.png -> oImgs.claudia.coqueta[nombre] (ver COQUETA)
 if ((m = /^claudia\/coqueta\/([a-z_]+)\.png$/i.exec(archivo))) {
 const u = await leer(archivo);
 if (u) { (oImgs.claudia.coqueta ||= {})[m[1].toLowerCase()] = u; conIcono[u] = 'claudia'; }
 continue;
 }
 if ((m = /^claudia\/cantando\/([^/]+)\.png$/i.exec(archivo))) {
 const u = await leer(archivo);
 if (u) { (canto.claudia ||= []).push(u); conIcono[u] = 'canto'; cantoNum[u] = parseInt(m[1], 10) || 0; }
 continue;
 }
 // modo espera (25-10): durmiendo\NN.png y <tsundere|yandere|halloween>\durmiendo\NN.png (con o sin disfraz)
 // (26-11 _antes_chatgpt: + sensei/kuudere/genki/mayordoma = personalidad de Claudia; pijama/playa/invierno/uniforme/
 // lluvia/navidad = disfraz, dormirImgs[dzActiva]; claveDormir() elige)
 if ((m = /^(?:(tsundere|yandere|halloween|padoru|sensei|kuudere|genki|mayordoma|pijama|playa|invierno|uniforme|lluvia|navidad)\/)?durmiendo\/(\d+)\.png$/i.exec(archivo))) {
 const u = await leer(archivo);
 if (u) { (dormirImgs[(m[1] || 'normal').toLowerCase()] ||= {})[parseInt(m[2], 10)] = u; conIcono[u] = 'dormir'; }
 continue;
 }
 // con disfraz: sus poses para hablar y cantar; de lo demás solo lo de Claudia (variantes, bocas, caras de
 // personalidad y poses de la Claudia normal no se usan: traen la ropa de siempre)
 // (05-11: con DISFRAZ_ROPA_NORMAL, cantando\ y esperando\ de la Claudia normal sí: siguen más abajo)
 if (dz && !(DISFRAZ_ROPA_NORMAL.includes(dz) && /^(?:cantando|esperando)\/[^/]+\.png$/i.test(archivo))) {
 // 06-11 (_antes_disfraces_nuevos): playa\, invierno\... con nombres de Claudia: TODAS a pImgs.disfraz (reposo y
 // reposo_2, feliz_N, saludo_N, sentada, cierrahabla + abiertahabla_1/mediahabla_1 = bocas del grupo "habla")
 if (conNombresD && (m = new RegExp('^' + dz + '/([a-z]+)(?:_\\d+)?\\.png$', 'i').exec(archivo))) {
 const u = await leer(archivo);
 if (u) ((pImgs.disfraz ||= {})[m[1].toLowerCase()] ||= []).push(u);
 }
 else if (archivo.startsWith(dz + '/hablando/')) { const u = await leer(archivo); if (u) poses.push(u); }
 else if ((m = new RegExp('^' + dz + '/cantando/([^/]+)\\.png$', 'i').exec(archivo))) {
 const u = await leer(archivo);
 if (u) { (canto.disfraz ||= []).push(u); conIcono[u] = 'canto'; cantoNum[u] = parseInt(m[1], 10) || 0;
 if ((MIRA_COMPANERA_DISFRAZ[dz] || []).includes('cantando/' + m[1])) miraCompa.add(u); }
 }
 // caras propias de la brujita (25-10), con el disfraz puesto: halloween\brujita\<expresión>_N.png. Las 5 emociones
 // también van a pImgs.disfraz (las usa el disfraz solo, sin la personalidad brujita)
 else if ((m = new RegExp('^' + dz + '/brujita/([a-z]+)(?:_\\d+)?\\.png$', 'i').exec(archivo))) {
 const u = await leer(archivo);
 if (u) { const k = m[1].toLowerCase(); conIcono[u] = 'personalidad';
 ((pImgs.brujita ||= {})[k] ||= []).push(u);
 // 04-11: las bocas por grupo (cierramano, abiertapecho_1...) son la misma ropa sin magia: también al disfraz
 if (EMOCIONES_DISFRAZ.includes(k) || /^(cierra|abierta|media)[a-z]/.test(k)) ((pImgs.disfraz ||= {})[k] ||= []).push(u); }
 }
 // 04-11: variantes del disfraz (halloween\variantes\<expresión>_N.png: otra cara para no repetir) y esperando su
 // turno a dúo (halloween\esperando\NN.png)
 else if ((m = new RegExp('^' + dz + '/variantes/([a-z]+)_\\d+\\.png$', 'i').exec(archivo))) {
 const u = await leer(archivo); if (u) (variantes[m[1].toLowerCase()] ||= []).push(u);
 }
 else if ((m = new RegExp('^' + dz + '/esperando/([^/]+)\\.png$', 'i').exec(archivo))) {
 const u = await leer(archivo);
 if (u) { (espera.disfraz ||= []).push(u); conIcono[u] = 'canto';
 if (MIRA_COMPANERA.includes('esperando/' + m[1])) miraCompa.add(u); }
 }
 // caras del disfraz (04-11, padoru\caras\): todas para el disfraz; abierta_N/media_N + cierra_N = par de bocas
 else if ((m = new RegExp('^' + dz + '/caras/([a-z]+)(?:_(\\d+))?\\.png$', 'i').exec(archivo))) {
 const u = await leer(archivo);
 if (u) { const k = m[1].toLowerCase(), num = parseInt(m[2] || '1', 10); conIcono[u] = 'personalidad';
 ((pImgs.disfraz ||= {})[k] ||= []).push(u);
 if (k === 'cierra' || k === 'abierta' || k === 'media') {
 const p = (paresTmp[num] ||= { c: '', a: [] });
 if (k === 'cierra') p.c = u; else p.a.push(u);
 } }
 }
 else if (/^claudia\/(cantando|esperando)\//i.test(archivo)) {
 const u = await leer(archivo);
 if (u) { const ca = /\/cantando\//i.test(archivo); ((ca ? canto : espera).claudia ||= []).push(u); conIcono[u] = 'canto';
 const num = /\/([^/]+)\.png$/i.exec(archivo)[1];
 if (ca) cantoNum[u] = parseInt(num, 10) || 0;
 if (MIRA_COMPANERA.includes((ca ? 'cantando/' : 'esperando/') + num)) miraCompa.add(u); }
 }
 continue;
 }
 // poses al cantar: cantando\NN.png (Claudia normal), <yandere|tsundere>\cantando\ y claudia\cantando\
 // (11-11 _antes_cantarpers: + <sensei|kuudere|genki|mayordoma>\cantando\; si no existe, canta con la normal)
 if ((m = /^(?:(yandere|tsundere|claudia|sensei|kuudere|genki|mayordoma)\/)?cantando\/([^/]+)\.png$/i.exec(archivo))) {
 const u = await leer(archivo);
 if (u) { (canto[(m[1] || 'normal').toLowerCase()] ||= []).push(u); conIcono[u] = 'canto'; cantoNum[u] = parseInt(m[2], 10) || 0;
 if ((!m[1] || m[1].toLowerCase() === 'claudia') && MIRA_COMPANERA.includes('cantando/' + m[2])) miraCompa.add(u); }
 }
 // esperando su turno a dúo (micrófono bajado): esperando\NN.png (Claudia) y claudia\esperando\NN.png
 else if ((m = /^(?:(claudia)\/)?esperando\/([^/]+)\.png$/i.exec(archivo))) {
 const u = await leer(archivo);
 if (u) { (espera[(m[1] || 'normal').toLowerCase()] ||= []).push(u); conIcono[u] = 'canto';
 if (MIRA_COMPANERA.includes('esperando/' + m[2])) miraCompa.add(u); }
 }
 else if ((m = /^variantes\/([a-z]+)_\d+\.png$/i.exec(archivo))) { const u = await leer(archivo); if (u) (variantes[m[1].toLowerCase()] ||= []).push(u); }
 else if (/^hablando\/.+\.png$/i.test(archivo)) { const u = await leer(archivo); if (u) poses.push(u); }
 else if ((m = /^bocas\/(\w+)\.png$/i.exec(archivo))) { const u = await leer(archivo); if (u) bocas[m[1].toLowerCase()] = u; }
 // 04-11: también normal\ = caras por emoción de la Claudia normal (feliz_N, sorpresa_N, triste_N, enojada_N, relajada_N)
 // 04-11 (_antes_chibi_sensei): sensei\ = Claudia profesora (personalidad "sensei"; lo que falte, la Claudia normal)
 // 05-11 (_antes_chibi_personalidades): + kuudere\, genki\, mayordoma\ (cuerpo entero; cierra_1 + abierta_1/media_1)
 else if ((m = /^(yandere|tsundere|normal|sensei|kuudere|genki|mayordoma)\/([a-z]+)(?:_\d+)?\.png$/i.exec(archivo))) {
 const u = await leer(archivo);
 if (u) { const p = (pImgs[m[1].toLowerCase()] ||= {}); (p[m[2].toLowerCase()] ||= []).push(u); conIcono[u] = 'personalidad'; }
 }
 }
 if (dz) {
 // sin 10_hablando del disfraz: habla con sus poses (no con la de reposo); sin poses de canto: canta con las de hablar
 if (!reales.hablando && poses.length) urls.hablando = poses[0];
 else if (reales.hablando) poses.unshift(urls.hablando);
 // (05-11: Navidad sin poses de canto canta con la Claudia normal: setCanto cae a canto.normal)
 if (!canto.disfraz && !DISFRAZ_ROPA_NORMAL.includes(dz)) canto.disfraz = poses.length ? poses.slice() : [urls.reposo];
 // 04-11: disfraces que ya traen sus íconos dibujados (padoru): sin la capa de íconos encima
 if (DISFRAZ_CON_ICONOS.includes(disfraz)) for (const u of [...Object.values(reales), ...poses]) if (u) conIcono[u] = conIcono[u] || true;
 }
 else if (urls.hablando && hayReales) poses.unshift(urls.hablando);
 paresBoca = Object.keys(paresTmp).sort((x, y) => x - y).map(n => paresTmp[n]).filter(p => p.c && p.a.length);
 cacheGruposBoca = new WeakMap(); // 04-11: grupos de bocas recalculados con las imágenes nuevas
 hayBoca = !!urls.boca || !!bocas.a;
 mascaras.clear(); capas.clear();
 // 20-11 (_antes_padoru_imagen): las URLs viejas se sueltan abajo (revokeObjectURL): nada puede quedar apuntando a
 // ellas. Antes yElegida (caras de personalidad/disfraz: el reposo del Padoru) seguía con la URL vieja si la cara no
 // cambiaba, y tras la precarga (o un cambio de PNG) Claudia quedaba sin imagen hasta cambiar de expresión.
 yClave = ''; yElegida = ''; dXClave = ''; dXElegida = ''; elegida = '';
 pBoca.u = ''; pBoca.par = null; pBoca.grupo = null; pBoca.gF = -1; pBoca.parF = -1;
 canta.u = ''; canta.set = null; mus.u = ''; mus.set = null; nocheGesto = null;
 for (const q of Object.keys(esperaSt)) { esperaSt[q].u = ''; esperaSt[q].lista = null; }
 for (const q of Object.keys(cantor)) { cantor[q].u = ''; cantor[q].set = null; }
 log((dz ? 'disfraz ' + disfraz + ' (chibi\\' + dz + ') · ' : '') + 'imágenes: ' + (hayReales ? Object.keys(reales).filter(k => reales[k]).join(',') : 'marcadores (no hay PNG en chibi\\)')
 + ' · variantes ' + Object.keys(variantes).map(k => k + ':' + variantes[k].length).join(',') + ' · poses ' + poses.length
 + ' · bocas ' + Object.keys(bocas).length
 + Object.keys(pImgs).map(p => ' · ' + p + ' ' + Object.keys(pImgs[p]).map(k => k + ':' + pImgs[p][k].length).join(',')).join('')
 + ' · cantando ' + Object.keys(canto).map(k => k + ':' + canto[k].length).join(',')
 + ' · esperando ' + Object.keys(espera).map(k => k + ':' + espera[k].length).join(',')
 + ' · durmiendo ' + Object.keys(dormirImgs).map(k => k + ':' + Object.keys(dormirImgs[k]).length).join(',')
 + ' · claudia bustos ' + Object.keys(dImgs.busto).map(k => k + ':' + dImgs.busto[k].length).join(',')
 + ' cuerpo ' + Object.keys(dImgs.cuerpo).map(k => k + ':' + dImgs.cuerpo[k].length).join(','));
 mostrada = ''; pintarExpresion(true);
 for (const u of viejas) URL.revokeObjectURL(u); // 06-11 (_antes_optim_carga): antes se soltaban al empezar
 { // 19-11 (_antes_arranque_un_personaje): cuánto se leyó para verse
 let mb = 0; for (const a of Object.keys(lista)) { const c = cacheImg.get(a); if (c && c.blob) mb += c.blob.size || 0; }
 log((primeraCarga ? 'arranque: personaje ' : 'imágenes armadas: ') + claveActiva + ' · ' + Object.keys(lista).length + ' archivos ('
 + Math.round(mb / 1048576) + ' MB) en ' + ((performance.now() - t0) / 1000).toFixed(1) + ' s · faltan en memoria ' + fuera);
 }
 primeraCarga = false;
 // 19-11: ya precargado y cambió un PNG que no es del personaje puesto (fs.watch): se vuelve a precargar (máx. 1/min)
 if (precargaHecha && fuera > 0 && !precargando && Date.now() - ultimaReprecarga > 60000) {
 ultimaReprecarga = Date.now(); precargarResto();
 }
}
let cargadas = [], poses = [];
// 06-11 (_antes_optim_carga): caché de imágenes ya leídas: archivo -> { mtime, blob }. Cambiar de disfraz o de personaje
// (o un fs.watch sin cambios reales) no vuelve a leer del disco lo que ya está en memoria.
const cacheImg = new Map(), LEER_A_LA_VEZ = 8;
// (13-11 SOLO_PJ / pjPedido: reemplazados el 19-11 por el arranque con un personaje + precarga, ver arriba)
async function leerBlob(archivo, mtime) {
 const c = cacheImg.get(archivo);
 if (c && c.mtime === mtime) return c.blob;
 // 26-11 (_antes_memoria_electron): en Electron la caché guarda solo la dirección chibi://img/... (main.js la sirve
 // del disco) y no un Blob: los Blob vivían en el proceso principal de Electron (~625 MB con la precarga). La precarga
 // igual lee cada archivo una vez (chibiCalentar) para dejarlo en la caché de disco de Windows y saber que existe.
 // Sin J.chibiUrl (las pruebas en Node) sigue el camino de antes, con Blob.
 const dir = typeof J.chibiUrl === 'function' ? J.chibiUrl(archivo, mtime) : '';
 if (typeof dir === 'string' && dir.startsWith('chibi://')) {
 const tam = Number(await J.chibiCalentar(archivo)) || 0;
 if (!tam) { cacheImg.delete(archivo); return null; }
 const ref = { url: dir, size: tam };
 cacheImg.set(archivo, { mtime, blob: ref });
 return ref;
 }
 const datos = await J.chibiImagen(archivo);
 if (!datos) { cacheImg.delete(archivo); return null; }
 const blob = new Blob([datos], { type: 'image/png' });
 cacheImg.set(archivo, { mtime, blob });
 return blob;
}
// pImgs: caras de cada personalidad, chibi\<yandere|tsundere>\<expresión>[_N].png (opcionales) -> pImgs.tsundere.duda = [url...]
const variantes = {}, bocas = {}, conIcono = {}, pImgs = {};
// canto: poses al cantar (cuerpo entero) -> canto.normal / canto.tsundere / canto.yandere / canto.claudia = [url...]
const canto = {}, cantoNum = {}; // cantoNum[url] = número del archivo (01..15) para NIVEL_POSE
// espera: a dúo, la que no canta ese tramo -> espera.normal (Claudia, también en tsundere/yandere) / espera.claudia = [url...]
const espera = {};
// modo espera (25-10): dormirImgs.normal / .tsundere / .yandere / .halloween = {1: url, ..., 10: url}
const dormirImgs = {};
// poses de lado que miran hacia la derecha de la imagen: a dúo se espejan si la compañera queda a la izquierda
const MIRA_COMPANERA = ['cantando/11', 'cantando/15', 'esperando/05'];
const MIRA_COMPANERA_DISFRAZ = { halloween: ['cantando/13'] }; // 04-11: la bruja de perfil (sus números son otros)
// 26-11 (_antes_chatgpt): canto de los disfraces de Claudia pedido a ChatGPT con el orden de Claudia/Claudia (08 de perfil
// a la derecha, 11 de lado)
for (const d of ['playa', 'invierno', 'uniforme', 'lluvia', 'navidad', 'pijama']) MIRA_COMPANERA_DISFRAZ[d] = ['cantando/08', 'cantando/11'];
const miraCompa = new Set();
function mascara(url) {
 if (mascaras.has(url)) return mascaras.get(url);
 mascaras.set(url, null);
 const im = new Image();
 im.crossOrigin = 'anonymous'; // 26-11: chibi:// es otro origen; sin esto getImageData fallaría (main.js manda ACAO *)
 im.onload = () => {
 try {
 const c = document.createElement('canvas'); c.width = c.height = 64;
 const g = c.getContext('2d'); g.drawImage(im, 0, 0, 64, 64);
 const d = g.getImageData(0, 0, 64, 64).data, a = new Uint8Array(64 * 64);
 for (let i = 0; i < a.length; i++) a[i] = d[i * 4 + 3];
 mascaras.set(url, a);
 } catch (e) { mascaras.set(url, 'todo'); }
 };
 im.src = url;
 return null;
}

// Marcadores dibujados por código (mientras el usuario no ponga sus PNG): Claudia chibi simple, una cara por expresión
const cacheMarcador = {};
function marcador(nombre, bocaAbierta = false) {
 const k = nombre + (bocaAbierta ? '+' : '');
 if (cacheMarcador[k]) return Promise.resolve(cacheMarcador[k]);
 const c = document.createElement('canvas'); c.width = c.height = 512;
 const g = c.getContext('2d');
 const elip = (x, y, rx, ry, color, rot = 0) => { g.beginPath(); g.ellipse(x, y, rx, ry, rot, 0, Math.PI * 2); g.fillStyle = color; g.fill(); };
 const linea = (pts, color, ancho = 7) => { g.beginPath(); g.moveTo(...pts[0]); for (const p of pts.slice(1)) g.lineTo(...p); g.strokeStyle = color; g.lineWidth = ancho; g.lineCap = 'round'; g.lineJoin = 'round'; g.stroke(); };
 const arco = (x, y, r, a0, a1, color, ancho = 7) => { g.beginPath(); g.arc(x, y, r, a0, a1); g.strokeStyle = color; g.lineWidth = ancho; g.lineCap = 'round'; g.stroke(); };
 const PELO = '#f0c9a0', PELO2 = '#e0954f', PIEL = '#ffe9dc', OSCURO = '#2c3138', ROJO = '#ff9a3c', OJO = '#b4632a';
 g.save();
 if (nombre === 'duda') { g.translate(256, 480); g.rotate(-0.12); g.translate(-256, -480); }
 // coletas (detrás)
 elip(112, 300, 52, 165, PELO2, 0.12); elip(400, 300, 52, 165, PELO2, -0.12);
 // piernas y botas
 g.fillStyle = PIEL; g.fillRect(212, 420, 30, 50); g.fillRect(270, 420, 30, 50);
 g.fillStyle = OSCURO; g.fillRect(206, 450, 40, 48); g.fillRect(266, 450, 40, 48);
 // falda y torso (con corbata celeste)
 g.beginPath(); g.moveTo(196, 392); g.lineTo(316, 392); g.lineTo(336, 440); g.lineTo(176, 440); g.closePath(); g.fillStyle = OSCURO; g.fill();
 g.fillStyle = '#c9ced6'; g.beginPath(); g.roundRect(200, 318, 112, 80, 16); g.fill();
 g.beginPath(); g.moveTo(244, 322); g.lineTo(268, 322); g.lineTo(262, 372); g.lineTo(256, 380); g.lineTo(250, 372); g.closePath(); g.fillStyle = PELO; g.fill();
 // brazos (cambian con la expresión)
 const brazos = { escuchando: 'oreja', pensando: 'menton', confirmar: 'juntas', leyendo: 'libro' }[nombre] || 'abajo';
 if (brazos === 'abajo') { elip(188, 360, 18, 40, PIEL, 0.3); elip(324, 360, 18, 40, PIEL, -0.3); }
 if (brazos === 'juntas' || brazos === 'libro') { elip(222, 360, 16, 34, PIEL, -0.9); elip(290, 360, 16, 34, PIEL, 0.9); }
 if (brazos === 'menton') { elip(188, 360, 18, 40, PIEL, 0.3); elip(300, 330, 17, 38, PIEL, -0.2); }
 if (brazos === 'oreja') { elip(324, 360, 18, 40, PIEL, -0.3); }
 // cabeza grande y flequillo
 elip(256, 200, 150, 138, PIEL);
 g.beginPath(); g.arc(256, 190, 156, Math.PI * 1.02, Math.PI * 1.98); g.lineTo(380, 150); g.lineTo(330, 120); g.lineTo(300, 160);
 g.lineTo(256, 112); g.lineTo(212, 160); g.lineTo(182, 120); g.lineTo(132, 150); g.closePath(); g.fillStyle = PELO; g.fill();
 g.fillStyle = ROJO; g.fillRect(96, 128, 30, 30); g.fillRect(386, 128, 30, 30); // moños
 if (brazos === 'oreja') elip(100, 212, 24, 30, PIEL); // mano en la oreja
 if (brazos === 'menton') elip(286, 318, 18, 16, PIEL); // mano en el mentón
 if (brazos === 'juntas') elip(256, 350, 26, 22, PIEL); // manitos juntas
 if (brazos === 'libro') { g.fillStyle = '#fff'; g.strokeStyle = PELO2; g.lineWidth = 5; g.beginPath(); g.roundRect(186, 340, 140, 70, 8); g.fill(); g.stroke(); linea([[256, 342], [256, 408]], PELO2, 4);
 for (const y of [360, 376, 392]) { linea([[200, y], [244, y]], '#9fb', 3); linea([[268, y], [312, y]], '#9fb', 3); } }
 // cara
 const ojos = (dx = 0, dy = 0, r = 1) => { for (const x of [200, 312]) { elip(x, 225, 24 * r, 32 * r, OJO); elip(x + dx, 222 + dy, 11 * r, 14 * r, '#3a2415'); elip(x - 7 + dx, 212 + dy, 7, 9, '#fff'); } };
 const mejillas = () => { elip(170, 262, 20, 10, 'rgba(255,120,150,.35)'); elip(342, 262, 20, 10, 'rgba(255,120,150,.35)'); };
 mejillas();
 if (nombre === 'pensando') { ojos(6, -12); linea([[236, 285], [276, 282]], '#a0525e', 6); }
 else if (nombre === 'procesando') { for (const x of [200, 312]) { g.beginPath(); for (let a = 0; a < 14; a += 0.2) g.lineTo(x + Math.cos(a) * a * 2.2, 225 + Math.sin(a) * a * 2.2); g.strokeStyle = OJO; g.lineWidth = 5; g.stroke(); } elip(256, 286, 10, 7, '#a0525e'); }
 else if (nombre === 'leyendo') { for (const x of [200, 312]) arco(x, 236, 22, 0.15 * Math.PI, 0.85 * Math.PI, OJO, 8); arco(256, 282, 14, 0.2 * Math.PI, 0.8 * Math.PI, '#a0525e', 5); }
 else if (nombre === 'entendi') { for (const x of [200, 312]) arco(x, 236, 22, 1.15 * Math.PI, 1.85 * Math.PI, OJO, 9); g.beginPath(); g.arc(256, 272, 26, 0, Math.PI); g.fillStyle = '#c8475f'; g.fill(); }
 else if (nombre === 'duda') { ojos(0, 0, 1); linea([[232, 286], [244, 280], [256, 288], [268, 280], [280, 286]], '#a0525e', 5); }
 else if (nombre === 'error') { linea([[182, 210], [214, 226], [182, 242]], OJO, 9); linea([[330, 210], [298, 226], [330, 242]], OJO, 9); arco(256, 300, 20, 1.2 * Math.PI, 1.8 * Math.PI, '#a0525e', 6);
 g.beginPath(); g.moveTo(372, 120); g.quadraticCurveTo(352, 160, 372, 168); g.quadraticCurveTo(392, 160, 372, 120); g.fillStyle = '#8fd8ff'; g.fill(); }
 else if (nombre === 'confirmar') { ojos(0, 0, 1.08); for (const x of [200, 312]) elip(x + 8, 236, 5, 5, '#fff'); elip(256, 284, 9, 8, '#c8475f'); }
 else if (nombre === 'escuchando' || nombre === 'buscando') { ojos(0, 0, nombre === 'buscando' ? 1.1 : 1); elip(256, 284, 9, 9, '#c8475f'); }
 else if (nombre === 'hablando') { ojos(); if (bocaAbierta) elip(256, 284, 20, 18, '#c8475f'); else linea([[240, 282], [272, 282]], '#a0525e', 6); }
 else { ojos(); arco(256, 268, 20, 0.2 * Math.PI, 0.8 * Math.PI, '#a0525e', 6); } // reposo
 g.restore();
 return new Promise(r => c.toBlob(b => { cacheMarcador[k] = URL.createObjectURL(b); r(cacheMarcador[k]); }, 'image/png'));
}

// Íconos de estado sobre la cabeza (capa aparte; config.json "chibi_iconos": false los apaga si los PNG ya los traen)
const ICONOS_SVG = {
 // tomando la indicación: ondas grandes + 3 puntitos abajo que se van llenando con tu voz ("anotando")
 escuchando: '<svg viewBox="0 0 40 40" style="overflow:visible"><g fill="none" stroke="#39c5bb" stroke-width="3.5" stroke-linecap="round"><path class="o1" d="M12 12a11 11 0 0 1 0 16"/><path class="o2" d="M18 7a18 18 0 0 1 0 26"/><path class="o3" d="M24 2a25 25 0 0 1 0 36"/></g><g stroke="#39c5bb" stroke-width="1.5"><circle class="a1" cx="10" cy="46" r="2.8" fill="#fff"/><circle class="a2" cx="18" cy="46" r="2.8" fill="#fff"/><circle class="a3" cx="26" cy="46" r="2.8" fill="#fff"/></g></svg>',
 // oye algo (provisorio, quizá no es para ella): solo dos ondas chicas y finas junto a la oreja
 oye: '<svg viewBox="0 0 40 40"><g fill="none" stroke="#39c5bb" stroke-width="3.5" stroke-linecap="round"><path class="o1" d="M6 15a7 7 0 0 1 0 10"/><path class="o2" d="M12 11a12 12 0 0 1 0 18"/></g></svg>',
 pensando: '<svg viewBox="0 0 40 40"><circle cx="8" cy="34" r="3" fill="#fff" stroke="#39c5bb" stroke-width="2"/><circle cx="15" cy="25" r="4.5" fill="#fff" stroke="#39c5bb" stroke-width="2"/><ellipse cx="27" cy="12" rx="12" ry="9" fill="#fff" stroke="#39c5bb" stroke-width="2.5"/><g fill="#39c5bb"><circle class="p1" cx="21" cy="12" r="2"/><circle class="p2" cx="27" cy="12" r="2"/><circle class="p3" cx="33" cy="12" r="2"/></g></svg>',
 procesando: '<svg viewBox="0 0 40 40"><g class="gira" style="transform-origin:20px 20px"><path fill="#39c5bb" stroke="#fff" stroke-width="1.5" d="M17 3h6l1 5 4 2 4-3 4 4-3 4 2 4 5 1v6l-5 1-2 4 3 4-4 4-4-3-4 2-1 5h-6l-1-5-4-2-4 3-4-4 3-4-2-4-5-1v-6l5-1 2-4-3-4 4-4 4 3 4-2z"/><circle cx="20" cy="20" r="6" fill="#fff"/></g></svg>',
 buscando: '<svg viewBox="0 0 40 40"><g class="lupa"><circle cx="16" cy="16" r="10" fill="rgba(200,245,255,.7)" stroke="#2c3138" stroke-width="4"/><path d="M24 24l11 11" stroke="#2c3138" stroke-width="6" stroke-linecap="round"/><path d="M11 12a6 6 0 0 1 6-4" stroke="#fff" stroke-width="2.5" fill="none" stroke-linecap="round"/></g></svg>',
 leyendo: '<svg viewBox="0 0 40 40"><path d="M4 9q8-4 16 1v24q-8-5-16-1z" fill="#fff" stroke="#39c5bb" stroke-width="2.5"/><path d="M36 9q-8-4-16 1v24q8-5 16-1z" fill="#fff" stroke="#39c5bb" stroke-width="2.5"/><g stroke="#9cc" stroke-width="2" stroke-linecap="round"><path d="M8 15h8M8 20h8M8 25h6M24 15h8M24 20h8M24 25h6"/></g></svg>',
 entendi: '<svg viewBox="0 0 40 40"><circle cx="20" cy="20" r="17" fill="#2ecc71" stroke="#fff" stroke-width="3"/><path d="M11 21l6 6 12-13" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/></svg>',
 duda: '<svg viewBox="0 0 40 40"><text x="20" y="34" text-anchor="middle" font-family="Segoe UI" font-weight="900" font-size="38" fill="#ff5fa2" stroke="#fff" stroke-width="2.5" paint-order="stroke">?</text></svg>',
 error: '<svg viewBox="0 0 40 40"><path class="gota" d="M8 4l10 9 3-7 6 10 7-5-4 14 6 2-14 9 2-9-8 3 1-10-8-2z" fill="#ff3b5c" stroke="#fff" stroke-width="2.5" stroke-linejoin="round"/></svg>',
 confirmar: '<div class="pregunta">¿sí o no?</div>',
 // Claudia durmiendo (no tiene imágenes de dormir): "Zz" verde Slytherin sobre su pose sentada atenuada
 zzz: '<svg viewBox="0 0 40 40"><g font-family="Segoe UI" font-weight="900" fill="#2e8b57" stroke="#fff" stroke-width="2" paint-order="stroke"><text class="z1" x="6" y="34" font-size="16">z</text><text class="z2" x="18" y="22" font-size="22">Z</text></g></svg>',
 // modo yandere, celosa: corazón morado partido
 celosa: '<svg viewBox="0 0 40 40"><path d="M20 36C8 27 3 20 3 13a8.5 8.5 0 0 1 17-3 8.5 8.5 0 0 1 17 3c0 7-5 14-17 23z" fill="#8e2bd1" stroke="#fff" stroke-width="2.5" stroke-linejoin="round"/><path d="M20 10l-4 7 5 5-5 6 4 7" fill="none" stroke="#2a0630" stroke-width="2.6" stroke-linejoin="round" stroke-linecap="round"/><ellipse cx="11" cy="13" rx="3.2" ry="2.2" fill="rgba(255,255,255,.55)"/></svg>',
};
let iconoActual = '';
function ponerIcono(nombre) {
 const n = ICONOS && ICONOS_SVG[nombre] ? nombre : '';
 if (n === iconoActual) return;
 iconoActual = n; icono.innerHTML = n ? ICONOS_SVG[n] : '';
 if (n) icono.animate([{ transform: 'scale(0)' }, { transform: 'scale(1.2)', offset: 0.6 }, { transform: 'scale(1)' }], { duration: 320, easing: 'ease-out' });
}
function animarIcono(t) { // se mueve al ritmo de los cuadros (12-24 por segundo), sin animaciones CSS eternas
 if (!iconoActual) return;
 const q = s => icono.querySelector(s);
 if (iconoActual === 'procesando') { const g = q('.gira'); if (g) g.style.transform = 'rotate(' + (t * 120 % 360) + 'deg)'; }
 else if (iconoActual === 'pensando') { for (let i = 1; i <= 3; i++) { const p = q('.p' + i); if (p) p.style.opacity = 0.3 + 0.7 * Math.max(0, Math.sin(t * 5 - i)); } }
 else if (iconoActual === 'escuchando') {
 // ondas vivas: laten con el nivel del micrófono (más fuerte hablas, más ondas se encienden y más crecen);
 // en silencio quedan latiendo suave para que se note que sigue atenta
 for (let i = 1; i <= 3; i++) {
 const p = q('.o' + i); if (!p) continue;
 const enc = Math.max(0, Math.min(1, (nivelOnda - (i - 1) * 0.22) / 0.22));
 p.style.opacity = (0.22 + 0.25 * Math.max(0, Math.sin(t * 3 - i * 0.9)) + 0.6 * enc).toFixed(2);
 }
 // "anotando": los puntitos se llenan uno a uno con la voz que va entrando y vuelven a empezar
 const llenos = Math.floor(anotado / 0.5) % 4;
 for (let i = 1; i <= 3; i++) { const c = q('.a' + i); if (c) c.setAttribute('fill', i <= llenos ? '#39c5bb' : '#fff'); }
 icono.style.transform = 'scale(' + (1 + 0.28 * nivelOnda).toFixed(3) + ')';
 return;
 }
 else if (iconoActual === 'oye') {
 // chico, más abajo (junto a la oreja) y tenue; late con el nivel
 for (let i = 1; i <= 2; i++) { const p = q('.o' + i); if (p) p.style.opacity = (0.4 + 0.6 * Math.max(0, Math.min(1, (nivelOnda - (i - 1) * 0.3) / 0.3))).toFixed(2); }
 icono.style.transform = 'translate(' + Math.round(-S * 0.02) + 'px,' + Math.round(S * 0.2) + 'px) scale(' + (0.6 + 0.15 * nivelOnda).toFixed(3) + ')';
 return;
 }
 else if (iconoActual === 'zzz') { for (let i = 1; i <= 2; i++) { const z = q('.z' + i); if (z) z.style.opacity = (0.35 + 0.65 * Math.max(0, Math.sin(t * 1.6 - i * 1.2))).toFixed(2); }
 icono.style.transform = 'translateY(' + (-2 * Math.sin(t * 1.3)).toFixed(1) + 'px)'; return; }
 else if (iconoActual === 'buscando') { const g = q('.lupa'); if (g) g.style.transform = 'translate(' + (2.5 * Math.cos(t * 3)).toFixed(1) + 'px,' + (2.5 * Math.sin(t * 3)).toFixed(1) + 'px)'; }
 else if (iconoActual === 'celosa') { icono.style.transform = 'scale(' + (1 + 0.14 * Math.abs(Math.sin(t * 4))).toFixed(3) + ') rotate(' + (6 * Math.sin(t * 9)).toFixed(1) + 'deg)'; return; }
 else if (iconoActual === 'duda') icono.style.transform = 'rotate(' + (10 * Math.sin(t * 3)).toFixed(1) + 'deg)';
 else if (iconoActual === 'error') { const g = q('.gota'); if (g) g.style.transform = 'translateY(' + (3 * ((t * 0.8) % 1)).toFixed(1) + 'px)'; }
 if (iconoActual !== 'duda') icono.style.transform = '';
}

// ------------------------------------------------------------------ estado de Claudia -> expresión
let fase = 'esperando', nivel = 0, estadoT = 0, tEvento = null, primerEstado = true, vocal = '', vocalVista = 0;
let temporal = null; // {nombre, hasta}: duda, error, entendí (unos segundos)
let herramienta = null; // {nombre, hasta}: buscando, leyendo o procesando (mientras Claude usa herramientas)
let confirmar = 0; // hasta cuándo espera tu "sí o no" (guardia de permisos, marca [CONFIRMAR])
let forzada = null, faseAnt = 'esperando', desdePensar = 0, despiertaT = 0, nivelOnda = 0, provisoria = false, anotado = 0, inclinOye = 0;
J.alEstado(d => {
 fase = String(d.fase || 'esperando');
 provisoria = !!d.provisoria;
 nivel = Math.max(0, Math.min(1, Number(d.nivel) || 0));
 vocal = typeof d.vocal === 'string' ? d.vocal : '';
 if (vocal) vocalVista = Date.now();
 // modo juego de Claudia ("modo_juego_fps"): tope de cuadros mientras juegas (optimización 4; antes solo la 3D)
 fpsJuego = Number(d.fps_juego) > 0 ? Math.max(5, Math.min(30, Number(d.fps_juego))) : 0;
 estadoT = Number(d.t) || Date.now() / 1000;
 cantan = ['claudia', 'duo'].includes(d.cantan) ? d.cantan : 'claudia'; // quién canta (solo con fase "cantando")
 // canto que reacciona: con "canto_env", "nivel" es el volumen de la voz cantada y "canta_ahora" (a dúo) quién canta
 cantoEnv = fase === 'cantando' && !!d.canto_env;
 cantaAhora = cantoEnv && ['claudia', 'claudia', 'ambas'].includes(d.canta_ahora) ? d.canta_ahora : '';
 // 27-11 (_antes_instrumentos): tramo sin voz de la canción = toca un instrumento (si hay cuadros; si no, micrófono)
 cantoInstr = cantoEnv && typeof d.canto_instr === 'string' ? d.canto_instr.toLowerCase().replace(/[^a-z0-9_]/g, '') : '';
 if (cantoEnv) instrC.preparar(); // lee chibi\instrumentos\ al empezar a cantar (no se precargan)
 ponerLineaCanto(d); // 03-12 (_antes_chibi_canto_fluido): voz/música y golpes de la canción
 // personaje (26-10): Claudia (por defecto) o Claudia; las personalidades (yandere, tsundere, brujita) son solo de Claudia
 personaje = d.personaje === 'claudia' || d.personalidad === 'claudia' ? 'claudia'
 : OTROS_PJ.includes(d.personaje) ? d.personaje : 'claudia'; // 05-11: Claudia
 // 14-12 (_antes_femme_activa_20261214): Claudia no tiene figura propia (no existe chibi\claudia). Mientras está activa se
 // oculta la figura (si no, se vería a Claudia haciéndose pasar por ella) y queda solo el globo; al volver a otro
 // personaje la figura reaparece. Se mira el personaje CRUDO de Claudia: "personaje" de arriba cae a 'claudia' con Claudia.
 document.body.classList.toggle('sin-figura', String(d.personaje || '').trim().toLowerCase() === 'claudia');
 // 14-12 (_antes_femme_avatar): y en su lugar va el avatar de VIDEO de Claudia (avatar3d\claudia\, femme_video.js):
 // elige el clip por fase (reposo, escuchando, pensando, hablando, cantando, durmiendo...) y lo encadena.
 femmeVideo.estado(d);
 // 19-11 (_antes_arranque_un_personaje): Claudia ya está "En línea" / jugando (la precarga va despacio)
 if (d.en_linea === true) enLinea = true;
 jugandoAhora = d.jugando === true || (d.jugando === undefined && fpsJuego > 0 && !d.espera);
 ponerRopaClima(String(d.ropa_clima || '')); // 11-11 (_antes_ropaclima): ropa según el clima (no se guarda)
 ponerNoche(d.noche); // 11-11 (_antes_bostezos): de noche, con sueño (noche.py)
 ponerAburrida(d.aburrida === true); // 11-11 (_antes_aburrida): horas de PC sin hablarle
 mascotas.estado(d); // 11-11 (_antes_mascotas): "mascotas" ({} apagadas, pausa, llamar)
 activ.estado(d); // 12-11 (_antes_vidachibi): "pausa_activa", "vida", "teclado"
 // 24-11: La La La Pi Pi Pi. 25-11 tarde (_antes_lalapipi_teto): "quien" = claudia | claudia | duo (lalapipi_teto.wav,
 // lalapipi_duo.wav): Claudia (sola o en el dúo) con lalaC y Claudia (sola o al lado en el dúo) con lalaT, mismo reloj
 const lpp = fase === 'cantando' && (personaje === 'claudia' || personaje === 'claudia') ? d.lalapipi : null;
 const lpq = lpp && ['claudia', 'claudia', 'duo', 'cuatro'].includes(lpp.quien) ? lpp.quien : personaje === 'claudia' ? 'claudia' : 'claudia';
 lalaC.poner(lpp && (lpq === 'claudia' || lpq === 'duo') ? lpp : null);
 lalaT.poner(lpp && (lpq === 'claudia' || lpq === 'duo') ? lpp : null);
 lalaQ.poner(lpp && lpq === 'cuatro' ? lpp : null); // 25-11 noche (_antes_lalapipi_4): las 4 del video (2x2)
 mtk.poner(fase === 'cantando' ? d.maitake : null); // 25-11 (_antes_maitake): gira y rebota con hongos (maitake_chibi.js)
 // 26-11 (_antes_memes): memes nuevos (beam, mesmerizer, puerro, pan, popipo, escenas...; meme_chibi.js)
 memesC.poner(fase === 'cantando' && (personaje === 'claudia' || personaje === 'claudia') ? d.meme : null); // 04-11: Claudia también tiene personalidades (tsundere, yandere, brujita); la yandere lleva el aura de celos
 // 04-11 (_antes_chibi_sensei): Claudia dando clase ("sensei": true) = su profesora, manda sobre su personalidad
 // 05-11 (_antes_navidad): con el disfraz de Navidad puesto y sus imágenes, Claudia de Navidad (manda sobre la personalidad)
 ponerDrPers(personaje !== 'claudia' ? 'normal' : d.sensei === true ? 'sensei'
 // (06-11 _antes_disfraces_nuevos: también playa, invierno, pijama y uniforme: claudia\<disfraz>\)
 : DISFRACES_DRACONIA.includes(disfraz) && dPers[disfraz] ? disfraz
 : DRACONIA_PERS.includes(d.draconia_personalidad) && d.draconia_personalidad !== 'sensei' ? d.draconia_personalidad : 'normal');
 // 05-11 (_antes_pers_overlord): Claudia/Claudia tsundere|sensei (lo que falte, su normal)
 // (05-11 _antes_imgs_overlord: las que están en borrador no se ponen: se ve su normal)
 ponerPjPers(OTROS_PJ.includes(personaje) && persPjActivas(personaje).includes(d.pj_personalidad) ? d.pj_personalidad : 'normal');
 ponerYandere((personaje === 'claudia' && d.personalidad === 'yandere') || (personaje === 'claudia' && drPers === 'yandere'));
 ponerPersonalidad(personaje === 'claudia' ? 'claudia' : String(d.personalidad || 'normal'));
 idiomaActual = d.idioma === 'ja' ? 'ja' : 'es'; // 26-10 Claudia, 27-10 también Claudia: para marcarlo en el menú
 senseiActivo = d.sensei === true; // 30-10: clase puesta (Claudia o Claudia sensei): solo para el menú
 ponerEspera(!!d.espera); // modo espera de Claudia (25-10): duerme / despierta
 if (yandere && d.emocion === 'celosa' && fase === 'hablando') celosaHasta = Date.now() + 2200;
 // emoción de lo que está diciendo (expresion.py): elige la cara de la personalidad al hablar (enojada, feliz...)
 if (d.emocion && fase === 'hablando') { emocion = String(d.emocion).toLowerCase(); emocionHasta = Date.now() + 2500; }
 const te = d.t_evento;
 if (d.evento && te != null && te !== tEvento) {
 if (!primerEstado || Date.now() / 1000 - Number(te) < 5) reaccionar(String(d.evento).toLowerCase());
 tEvento = te;
 }
 primerEstado = false;
 revisarActivo(); // 19-11: otro personaje/personalidad/disfraz que aún no está en memoria: se lee ya
});
function faseActual() {
 if (forzada && Date.now() / 1000 < forzada.hasta) return forzada.fase;
 if (Date.now() / 1000 - estadoT > ESTADO_VIEJO) return 'esperando';
 // "esperando" = atenta solo a su nombre (reposo). "escuchando" = tomando la indicación: desde que oye "Claudia"
 // (evento "despierta") hasta que Claudia pasa a "pensando"; ahí el nivel es el del micrófono
 if (fase === 'esperando' && Date.now() - despiertaT < 1500) return 'escuchando';
 // provisorio (hay voz, aún no se sabe si es para Claudia): sigue en reposo y solo "oye algo" (ver oyendo())
 if (fase === 'escuchando' && provisoria && Date.now() - despiertaT >= 1500) return 'esperando';
 return ['escuchando', 'pensando', 'hablando', 'cantando', 'cargando'].includes(fase) ? fase : 'esperando';
}
// "Oye algo": voz en el micrófono que quizá no es para ella. Misma pose de reposo (o sentada), con ondas chicas
// junto a la oreja que laten con el nivel y la cabeza apenas ladeada hacia el sonido. No es "te atiende".
function oyendo() {
 return !dormida && fase === 'escuchando' && provisoria && Date.now() - despiertaT >= 1500 && Date.now() / 1000 - estadoT <= ESTADO_VIEJO
 && !(forzada && Date.now() / 1000 < forzada.hasta);
}
function reaccionar(ev) {
 const ahora = performance.now() / 1000;
 if (ev === 'despierta') { // Claudia lo avisa al reconocer el nombre y otra vez al terminar la frase: un saltito
 const repetida = Date.now() - despiertaT < 3000;
 despiertaT = Date.now(); sentadaManual = false; reposoDesde = ahora;
 if (!repetida) saltar(1, 0.12);
 }
 else if (ev === 'duda') temporal = { nombre: 'duda', hasta: ahora + 2.8 };
 else if (ev === 'error') temporal = { nombre: 'error', hasta: ahora + 3.2 };
 else if (ev === 'gracias' || ev === 'entendi' || ev === 'listo') { temporal = { nombre: 'entendi', hasta: ahora + 2.2 }; saltar(1, 0.08); }
 else if (ev === 'celebrar' || ev === 'celebrar_chico') celebrarLogro(ev === 'celebrar_chico'); // 11-11 celebrar.py
 else if (ev === 'suspiro') suspiroAburrida(); // 11-11 (_antes_aburrida): suspira (se encoge un poco)
 else if (ev.startsWith('anim|')) juegosC.secuencia(ev.slice(5), ahora); // 12-11: juegos_miku.py / volviste.py
 else if (ev === 'confirmar') confirmar = ahora + 30;
 else if (ev === 'buscando' || ev === 'leyendo' || ev === 'procesando') herramienta = { nombre: ev, hasta: ahora + 30 };
}
// ------------------------------------------------------------------ celebra tus logros (11-11, celebrar.py)
// Evento "celebrar" (o "celebrar_chico": victoria en LoL) de Claudia: cara feliz saludando + saltitos + confeti en un
// lienzo propio sobre la chibi (~3,5 s; pointer-events none: no tapa clics ni toma el foco). Se borra solo al terminar.
const CONFETI_COLORES = ['#39c5bb', '#ff5fa2', '#ffd447', '#7fe0ff', '#b98cff', '#ffffff'];
let confetiActivo = null;
function celebrarLogro(chico) {
 if (dormida) return;
 const ahora = performance.now() / 1000;
 temporal = { nombre: 'entendi', hasta: ahora + (chico ? 2.2 : 3.5), saludo: true };
 saltar(chico ? 1 : 2, chico ? 0.08 : 0.12);
 try { emocion = 'feliz'; emocionHasta = Date.now() + 4000; } catch (e) { /* aún sin cargar */ }
 lanzarConfeti(chico ? 28 : 70, chico ? 2.2 : 3.5);
}
function lanzarConfeti(n, dur) {
 if (confetiActivo) { confetiActivo.remove(); confetiActivo = null; }
 const cv = document.createElement('canvas');
 const W = window.innerWidth, H = window.innerHeight, dpr = Math.min(2, window.devicePixelRatio || 1);
 cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
 cv.style.cssText = 'position:fixed;left:0;top:0;width:100%;height:100%;pointer-events:none;z-index:4';
 document.body.appendChild(cv);
 confetiActivo = cv;
 const g = cv.getContext('2d');
 g.scale(dpr, dpr);
 const ps = [];
 for (let i = 0; i < n; i++) {
 const deArriba = i % 2 === 0; // mitad cae desde arriba, mitad sale disparada desde el centro
 ps.push({
 x: deArriba ? Math.random() * W : W * (0.35 + Math.random() * 0.3),
 y: deArriba ? -10 - Math.random() * H * 0.4 : H * 0.45,
 vx: deArriba ? (Math.random() - 0.5) * 40 : (Math.random() - 0.5) * 260,
 vy: deArriba ? 40 + Math.random() * 60 : -180 - Math.random() * 160,
 r: Math.random() * Math.PI, vr: (Math.random() - 0.5) * 12, w: 3 + Math.random() * 4, h: 5 + Math.random() * 5,
 c: CONFETI_COLORES[i % CONFETI_COLORES.length], fase: Math.random() * 6,
 });
 }
 const t0 = performance.now();
 let tAnt = t0;
 function cuadro(t) {
 if (confetiActivo !== cv) return;
 const dt = Math.min(0.05, (t - tAnt) / 1000), vida = (t - t0) / 1000;
 tAnt = t;
 if (vida > dur) { cv.remove(); confetiActivo = null; return; }
 g.clearRect(0, 0, W, H);
 g.globalAlpha = vida > dur - 0.8 ? Math.max(0, (dur - vida) / 0.8) : 1; // se desvanece el último 0,8 s
 for (const p of ps) {
 p.vy += 300 * dt; p.vx *= 0.985; p.vy = Math.min(p.vy, 160);
 p.x += (p.vx + Math.sin(vida * 4 + p.fase) * 25) * dt; p.y += p.vy * dt; p.r += p.vr * dt;
 g.save(); g.translate(p.x, p.y); g.rotate(p.r); g.scale(1, Math.abs(Math.cos(vida * 6 + p.fase)) + 0.2);
 g.fillStyle = p.c; g.fillRect(-p.w / 2, -p.h / 2, p.w, p.h); g.restore();
 }
 requestAnimationFrame(cuadro);
 }
 requestAnimationFrame(cuadro);
}
function expresion(ahora) {
 const f = faseActual();
 musicaActiva = false;
 if (f !== faseAnt) { // cambios de fase
 if (f === 'pensando' || f === 'cargando') { desdePensar = ahora; confirmar = 0; }
 if (f === 'hablando' && faseAnt === 'pensando' && !herramienta && ahora - desdePensar > 1.5 && !temporal)
 temporal = { nombre: 'entendi', hasta: ahora + 0.8 }; // "¡entendí!" justo antes de responder
 if (f === 'esperando' || f === 'escuchando') herramienta = null;
 // saltito de entrada (no si es provisorio: hay voz, pero aún no se sabe si dijeron "Claudia")
 if (f === 'escuchando' && faseAnt === 'esperando' && !salto && !provisoria && Date.now() - despiertaT > 1500) saltar(1, 0.1);
 faseAnt = f;
 }
 if (forzada && forzada.expr && Date.now() / 1000 < forzada.hasta) return forzada.expr;
 const zz = estadoDormir(ahora, f); // modo espera: 'durmiendo' / 'despertando' (ver más abajo)
 if (zz) return zz;
 const nz = nocheAntes(ahora, f); // 11-11 (_antes_bostezos): siesta de noche (no es el modo espera)
 if (nz) return nz;
 if (f === 'cantando' && (lalaC.activo() || lalaT.activo() || lalaQ.activo() || memesC.activo())) { temporal = null; return 'lalapipi'; } // 26-11: + memes nuevos (mismo camino) // 24-11: La La La Pi Pi Pi (25-11: + Claudia)
 const jg = juegosC.expresion(ahora, f); // 12-11 (_antes_juegos_volviste): juego / saludo pedido por Claudia
 if (jg) return jg;
 if (f === 'cantando' && setCanto()) { temporal = null; return 'cantando'; } // poses de cantar (ver imagenCanto)
 if (temporal && ahora < temporal.hasta) return temporal.nombre;
 temporal = null;
 const pve = paseoV.expresion(ahora, f); // 12-11 (_antes_ventanas): sentada en una ventana, trepando, cayendo...
 if (pve) return pve;
 const acx = activ.expresion(ahora, f); // 12-11 (_antes_vidachibi): pausa activa / teclea contigo / vida propia
 if (acx) return acx;
 if (herramienta && ahora > herramienta.hasta) herramienta = null;
 if (f === 'hablando' || f === 'cantando') return 'hablando';
 if (f === 'escuchando') return 'escuchando';
 if (f === 'pensando' || f === 'cargando') {
 if (herramienta) return herramienta.nombre;
 return f === 'cargando' || ahora - desdePensar > 6 ? 'procesando' : 'pensando';
 }
 if (confirmar > ahora) return 'confirmar';
 const abr = poseAburrida(ahora, f); // 11-11 (_antes_aburrida): horas sin hablarle (manda sobre la música)
 if (abr) return abr;
 musicaActiva = cantaConMusica(f); // 29-10: suena música -> canta con ella (ver imagenMusica)
 if (musicaActiva) return 'musica';
 if (gestoNoche(ahora, f)) return 'noche'; // 11-11 (_antes_bostezos): bostezo / estirarse / frotarse el ojo
 // reposo largo (o "Sentarse" en el menú): se sienta en el piso (11_sentada.png)
 if (urls.sentada && (sentadaManual || ahora - reposoDesde > sentarseTras)) return 'sentada';
 return 'reposo';
}
let reposoDesde = performance.now() / 1000, sentarseTras = 120 + Math.random() * 90, sentadaManual = false;

// ------------------------------------------------------------------ modo espera (25-10): Claudia durmiendo
// Claudia publica "espera": true en estado_vivo.json tras "espera_minutos" sin uso (o "Claudia, descansa"). Imágenes de
// chibi\durmiendo\ (o <tsundere|yandere>\durmiendo\, y halloween\durmiendo\ con el disfraz de bruja; si falta una,
// la normal): al entrar 05 (bostezo, ~2 s), luego cabecea despacio 01-04 (cambio cada 1,5-2 s) y cada 2,5-5 min una
// variación por un rato (06 almohada, 07 puerro, 08 burbuja de moco). Al despertar 09 (frotándose un ojo, ~1,5 s) y
// 10 (estirándose, ~1 s); si ya está pensando, hablando o cantando, la animación se corta (nunca retrasa nada).
// Mientras duerme: sin paseos, sin "oye algo", y "chibi_fps_espera" cuadros por segundo (4).
const CICLO_DORMIR = [1, 2, 3, 2, 4, 2]; // izquierda, centro, caída, centro, derecha, centro: cabeceo suave
let dormida = false, dormir = { paso: '', hasta: 0, i: 0, proxVar: 0, varImg: 0, estiro: false };
function ponerEspera(si) {
 if (si === dormida) return;
 dormida = si;
 const ahora = performance.now() / 1000;
 if (si) {
 sentadaManual = false; salto = null; temporal = null; herramienta = null;
 if (modo === 'caminando') modo = 'parada';
 // al abrir la chibi ya en espera no bosteza: cabecea de una
 dormir = { paso: primerEstado ? 'ciclo' : 'bostezo', hasta: ahora + (primerEstado ? 1.7 : 2.2), i: 0,
 proxVar: ahora + 150 + Math.random() * 150, varImg: 0, estiro: false };
 } else {
 dormir.paso = primerEstado ? '' : 'despertar'; dormir.hasta = ahora + 2.5; dormir.estiro = false;
 }
 mostrada = '';
 log(si ? 'modo espera: a dormir' : 'modo espera: despierta');
}
function claveDormir() {
 if (draconiaActiva()) return 'claudia'; // Claudia manda sobre el disfraz
 if (dzActiva) return dzActiva; // disfraz de bruja (y la brujita, que lo usa)
 // 26-11 (_antes_chatgpt): sensei/kuudere/genki/mayordoma con su durmiendo\ propio (si no hay, la normal, como antes)
 if (personalidad !== 'normal' && dormirImgs[personalidad] && dormirImgs[personalidad][1]) return personalidad;
 return personalidad === 'tsundere' || personalidad === 'yandere' ? personalidad : 'normal';
}
// 06-11 (_antes_disfraces_nuevos): extras del día a día, solo en personalidad normal y sin disfraz (Claudia o Claudia)
function extrasDe(quien) {
 if (quien === 'claudia' ? !(personaje === 'claudia' && drPers === 'normal')
 : !(personaje === 'claudia' && personalidad === 'normal' && !dzActiva && !yandere)) return [];
 return (quien === 'claudia' ? EXTRAS_DRACONIA : EXTRAS_MIKU).map(n => extras[quien][n]).filter(Boolean);
}
function mantaDormir() { // "durmiendo con manta": una variación más del modo espera
 if (personaje === 'claudia') return drPers === 'normal' ? extras.claudia.durmiendo_manta || '' : '';
 return personaje === 'claudia' && personalidad === 'normal' && !dzActiva ? extras.claudia.durmiendo_manta || '' : '';
}
function imgDormir(n) {
 if (n === 'manta') return mantaDormir();
 const k = claveDormir();
 if (k === 'claudia') return (dDormir() && dDormir()[n]) || ''; // nunca la Claudia dormida
 return (dormirImgs[k] && dormirImgs[k][n]) || (dormirImgs.normal && dormirImgs.normal[n]) || '';
}
function estadoDormir(ahora, f) {
 if (dormida) return f === 'esperando' ? 'durmiendo' : '';
 if (dormir.paso === 'despertar') {
 if (ahora > dormir.hasta || !['esperando', 'escuchando'].includes(f)) { dormir.paso = ''; return ''; }
 return 'despertando';
 }
 return '';
}
function imagenDormida(ahora) {
 const d = dormir;
 if (d.paso === 'bostezo') {
 if (ahora < d.hasta && imgDormir(5)) return imgDormir(5);
 d.paso = 'ciclo'; d.i = 0; d.hasta = ahora + 1.5 + Math.random() * 0.5;
 }
 if (d.paso === 'variacion') {
 if (ahora < d.hasta) return imgDormir(d.varImg) || imgDormir(1);
 d.paso = 'ciclo'; d.i = 0; d.hasta = ahora + 1.5 + Math.random() * 0.5; d.proxVar = ahora + 150 + Math.random() * 150;
 }
 if (ahora > d.proxVar) { // de vez en cuando: almohada, puerro o burbuja de moco
 const ops = [6, 7, 8, 'manta'].filter(n => imgDormir(n)); // 06-11: + durmiendo con manta (extras)
 if (ops.length) { d.paso = 'variacion'; d.varImg = elegir(ops, d.varImg); d.hasta = ahora + 25 + Math.random() * 35; return imgDormir(d.varImg); }
 d.proxVar = ahora + 300;
 }
 if (d.paso !== 'ciclo') { d.paso = 'ciclo'; d.i = 0; d.hasta = ahora + 1.7; }
 if (ahora > d.hasta) { d.i = (d.i + 1) % CICLO_DORMIR.length; d.hasta = ahora + 1.5 + Math.random() * 0.5; }
 return imgDormir(CICLO_DORMIR[d.i]) || imgDormir(1) || urls.sentada || urls.reposo;
}
function imagenDespertando(ahora) {
 const queda = dormir.hasta - ahora; // 2,5 s: 09 frotándose un ojo los primeros 1,5 s, luego 10 estirándose
 if (queda <= 1.0 && !dormir.estiro) { dormir.estiro = true; saltar(1, 0.06); }
 return (queda > 1.0 ? imgDormir(9) : imgDormir(10)) || imgDormir(9) || imgDormir(10) || urls.reposo;
}

// ------------------------------------------------------------------ bostezos y siestas de noche (11-11, _antes_bostezos)
// Claudia manda estado_vivo "noche" = {dormir_s, son} entre "noche_desde" y "noche_hasta" (noche.py; nunca jugando ni
// transmitiendo; sin "noche" = de día, todo como siempre). En reposo (fase "esperando", sin música, sin cara temporal)
// cada 3-6 min un gesto de sueño: bostezo (durmiendo\05, o extras\bostezando de la Claudia normal; + sonido bajito "son"),
// estirarse (durmiendo\10) o cabecear (solo movimiento). Sin hablarle "dormir_s" s -> SIESTA: las poses del modo espera
// (o, si la ropa puesta no trae las suyas, su pose sentada) con "zZ" encima. NO es el modo espera: Claudia sigue igual
// (escucha "Claudia", sin bajar nada). Si le hablan, suena música o la tocan, despierta (09 frotándose el ojo, 10
// estirándose) y queda somnolienta NOCHE_SOMNOLIENTA s (gestos más seguidos y la cabeza algo caída).
const NOCHE_SOMNOLIENTA = 90, NOCHE_VOL = 0.25;
let nocheCfg = null, nocheActT = performance.now() / 1000, nocheSiesta = false, nocheSomnHasta = 0;
let nocheGesto = null, nocheProx = 0, nocheAudio = null, nocheAudioRuta = '';
function ponerNoche(v) {
 const n = v && typeof v === 'object' ? v : null;
 if (!!n !== !!nocheCfg) {
 const ahora = performance.now() / 1000;
 nocheActT = ahora; nocheProx = ahora + 40 + Math.random() * 60; // empieza la noche: primer gesto pronto
 nocheGesto = null;
 if (!n) { nocheSomnHasta = 0; despertarSiesta('ya es de día'); }
 log(n ? 'noche: con sueño' : 'noche: ya es de día');
 }
 nocheCfg = n;
}
function nocheDormirS() { const s = Number(nocheCfg && nocheCfg.dormir_s); return s > 0 ? s : 1200; }
// ¿las poses de dormir son de la ropa que lleva puesta? (si no, la siesta es su pose sentada y los gestos solo movimiento)
function dormirPropio() {
 if (draconiaActiva()) {
 const dd = dDormir();
 if (!(dd && dd[1])) return false;
 // (26-11 tarde _antes_chibi_tarde: con disfraz que trae su propio durmiendo\ (playa/padoru/bruja) sí son de su ropa)
 if (personaje === 'claudia') return !(disfraz && DISFRACES_DRACONIA.includes(disfraz) && dPers[disfraz] && !dormirImgs['claudia|' + disfraz]);
 return !(disfrazPj[personaje] && !dormirImgs[personaje + '|' + disfrazPj[personaje]]);
 }
 if (!imgDormir(1)) return false;
 return !disfraz || !!(dzActiva && dormirImgs[dzActiva] && dormirImgs[dzActiva][1]);
}
// 21-11 (_antes_bostezo_pjs): bostezando*.png del personaje puesto, solo con su ropa de siempre y personalidad normal
// (Claudia como el 11-11; Claudia, Claudia y Claudia con <pj>\extras\bostezando*.png si existen)
function bostezosPropios() {
 if (personaje === 'claudia') return personalidad === 'normal' && !disfraz && !yandere ? bostezoImgs.claudia : [];
 if (personaje === 'claudia') return drPers === 'normal' && !disfraz ? bostezoImgs.claudia : [];
 if (OTROS_PJ.includes(personaje)) return pjPers === 'normal' && !disfrazPj[personaje] ? (bostezoImgs[personaje] || []) : [];
 return [];
}
function imgGestoNoche(tipo) {
 if (!dormirPropio()) return '';
 if (tipo === 'bostezo') {
 const ops = [imgDormir(5)].concat(bostezosPropios()); // 21-11: + los bostezando*.png de cada personaje
 const l = ops.filter(Boolean);
 return l.length ? l[Math.floor(Math.random() * l.length)] : '';
 }
 return (tipo === 'estiro' ? imgDormir(10) : tipo === 'ojo' ? imgDormir(9) : '') || '';
}
// 21-11 (_antes_bostezo_pjs): "sones" = bostezos con la voz de Claudia/Claudia/Claudia (noche.py): uno al azar,
// sin repetir el anterior; sin "sones" = "son" (Claudia, como siempre)
let nocheSonUlt = '';
function sonarBostezo() {
 const sones = nocheCfg && Array.isArray(nocheCfg.sones) ? nocheCfg.sones.filter(x => typeof x === 'string' && x) : [];
 let son = nocheCfg && typeof nocheCfg.son === 'string' ? nocheCfg.son : '';
 if (sones.length) {
 const otros = sones.length > 1 ? sones.filter(x => x !== nocheSonUlt) : sones;
 son = otros[Math.floor(Math.random() * otros.length)];
 }
 if (!son) return;
 nocheSonUlt = son;
 try {
 if (!nocheAudio || nocheAudioRuta !== son) {
 nocheAudioRuta = son;
 nocheAudio = new Audio('file:///' + encodeURI(son.replace(/\\/g, '/')).replace(/#/g, '%23'));
 }
 nocheAudio.volume = NOCHE_VOL; nocheAudio.currentTime = 0;
 const p = nocheAudio.play(); if (p && p.catch) p.catch(() => {});
 } catch (e) { /* sin sonido: solo la cara */ }
}
function entrarSiesta(ahora) {
 nocheSiesta = true; nocheGesto = null; sentadaManual = false; salto = null;
 // 21-11 v5 (_antes_bostezos_v5): "sin_bostezo" (Claudia, insomnio) = se duerme sin el bostezo 05 ni su sonido
 const sinBost = !!(nocheCfg && nocheCfg.sin_bostezo);
 if (dormirPropio()) dormir = { paso: sinBost ? 'ciclo' : 'bostezo', hasta: ahora + (sinBost ? 1.7 : 2.2), i: 0, proxVar: ahora + 150 + Math.random() * 150, varImg: 0, estiro: false };
 if (!sinBost) sonarBostezo();
 mostrada = '';
 log('noche: se quedó dormidita (siesta)');
}
function despertarSiesta(motivo) {
 if (!nocheSiesta) return;
 nocheSiesta = false;
 const ahora = performance.now() / 1000;
 if (dormirPropio()) { dormir.paso = 'despertar'; dormir.hasta = ahora + 2.5; dormir.estiro = false; }
 else saltar(1, 0.05);
 nocheActT = ahora; nocheGesto = null;
 if (nocheCfg) { nocheSomnHasta = ahora + NOCHE_SOMNOLIENTA; nocheProx = ahora + 10 + Math.random() * 10; }
 mostrada = '';
 log('noche: despierta de la siesta (' + motivo + ')');
}
// tocarla (o arrastrarla, o el menú) cuenta como que le hablan: despierta de la siesta
document.addEventListener('pointerdown', () => { nocheActT = performance.now() / 1000; despertarSiesta('la tocaste'); }, true);
// Se llama al principio de expresion() (tras el modo espera): vigila si le hablan y devuelve la cara de la siesta.
function nocheAntes(ahora, f) {
 if (dormida) { nocheSiesta = false; nocheGesto = null; return ''; } // el modo espera real manda
 if (!nocheCfg) return '';
 const libre = f === 'esperando' && !(confirmar > ahora) && !(musicaSuena && cantaMusicaOn)
 && (modo === 'parada' || modo === 'arriba'); // "oye algo" (voz que no era para ella) no la despierta
 if (!libre) {
 if (modo !== 'caminando' && modo !== 'cayendo') nocheActT = ahora; // pasear sola no cuenta como que le hablen
 despertarSiesta(f !== 'esperando' ? 'me hablaste' : musicaSuena ? 'música' : 'ocupada');
 if (f !== 'esperando') nocheGesto = null;
 return '';
 }
 if (!nocheSiesta && !nocheGesto && !temporal && ahora - nocheActT > nocheDormirS()) entrarSiesta(ahora);
 if (!nocheSiesta) return '';
 return dormirPropio() ? 'durmiendo' : 'sentada';
}
// Se llama en expresion() justo antes de sentarse/reposo: gestos de sueño (devuelve 'noche' si el gesto trae imagen).
function gestoNoche(ahora, f) {
 if (!nocheCfg || dormida || nocheSiesta || f !== 'esperando' || !(modo === 'parada' || modo === 'arriba') || oyendo()) {
 nocheGesto = null; return '';
 }
 if (nocheGesto && ahora > nocheGesto.hasta) nocheGesto = null;
 if (!nocheGesto && ahora > nocheProx) {
 const somn = ahora < nocheSomnHasta, r = Math.random();
 nocheProx = ahora + (somn ? 15 + Math.random() * 20 : 180 + Math.random() * 180);
 let tipo = somn && r < 0.25 ? 'ojo' : r < 0.5 ? 'bostezo' : r < 0.75 ? 'cabeceo' : 'estiro';
 if (tipo === 'bostezo' && nocheCfg.sin_bostezo) tipo = r < 0.375 ? 'cabeceo' : 'estiro'; // 21-11 v5: Claudia no bosteza
 const u = tipo === 'cabeceo' ? '' : imgGestoNoche(tipo);
 nocheGesto = { tipo, u, desde: ahora, hasta: ahora + ({ bostezo: 2.4, estiro: 1.6, ojo: 1.8 }[tipo] || 3.4) };
 if (tipo === 'bostezo') sonarBostezo();
 if (tipo === 'estiro' && u) saltar(1, 0.04);
 log('noche: ' + tipo + (u ? '' : ' (solo movimiento)'));
 }
 return nocheGesto && nocheGesto.u ? 'noche' : '';
}
function imagenNoche() { return (nocheGesto && nocheGesto.u) || urls.reposo; }
// movimiento de sueño (en pintar): cabecear (cae despacio y se endereza de golpe, 2 veces), bostezo sin imagen
// (se estira un poco hacia arriba) y somnolienta tras la siesta (cabeza apenas caída)
function movNoche(ahora, e) {
 const m = { rot: 0, y: 0, sx: 1, sy: 1 };
 if (!nocheCfg || dormida || nocheSiesta) return m;
 const quieta = e === 'reposo' || e === 'sentada' || e === 'noche';
 if (nocheGesto && quieta) {
 const k = Math.max(0, Math.min(1, (ahora - nocheGesto.desde) / (nocheGesto.hasta - nocheGesto.desde)));
 if (nocheGesto.tipo === 'cabeceo') {
 const c = (k * 2) % 1, a = c < 0.8 ? Math.sin(c / 0.8 * Math.PI / 2) : 1 - (c - 0.8) / 0.2;
 m.rot += 7 * a; m.y += S * 0.02 * a;
 } else if (!nocheGesto.u) { // bostezo/estiro sin imagen propia: se estira hacia arriba
 const a = Math.sin(k * Math.PI);
 m.sy *= 1 + 0.05 * a; m.sx *= 1 - 0.03 * a;
 }
 }
 if (ahora < nocheSomnHasta && quieta) m.rot += 2 + Math.sin(ahora * 0.9);
 return m;
}

// ------------------------------------------------------------------ movimiento
let modo = 'cayendo'; // parada | caminando | agarrada | cayendo | arriba (28-10: la dejaron arriba y se queda)
// ------------------------------------------------------------------ arriba / esquinas (28-10, _antes_ventana_miku)
// Si el usuario la suelta en la parte de arriba de la pantalla (el centro de Claudia en el 35 % de arriba), se QUEDA ahí:
// no cae, no pasea, no salta. modo = 'arriba', `arriba` = { esquina } con esquina 'sup-izq' | 'sup-der' (20 % de cada
// lado; se pega justo a la esquina) o 'sup-centro'. Queda en ajustes.json ("modo": "arriba", "esquina") y vuelve así
// al reiniciar. En la página: <body class="arriba" data-esquina="sup-izq">. Al arrastrarla de nuevo hacia abajo,
// vuelve el suelo de siempre. "Pantalla de Claudia" (menú) y los cambios de pantalla también la bajan.
let arriba = null;
// GANCHO para la animación de "colgada/arriba" que se hará después para TODOS los modelos (app.js tiene el mismo).
// Se llama con la esquina ('sup-izq' | 'sup-der' | 'sup-centro') al quedar arriba (también al arrancar así) y con
// null al bajarla. Hoy no hace nada: aquí irá la animación (p. ej. una pose colgando del borde con las imágenes de
// chibi\arriba\, que aún no existen). No mover la ventana desde aquí: la posición ya la dejó colgar().
function animacionArriba(esquina) { /* pendiente: animación arriba/esquinas (se hará para todos los modelos) */ }
function zonaArriba() {
 const p = win.pantalla || win.area;
 if (!p || win.y + baseH / 2 > p.y + p.height * 0.35) return null;
 const cx = win.x + baseW / 2;
 return cx < p.x + p.width * 0.2 ? 'sup-izq' : cx > p.x + p.width * 0.8 ? 'sup-der' : 'sup-centro';
}
function colgar(esquina) {
 const a = win.area;
 let x = Math.max(a.x, Math.min(a.x + a.width - baseW, win.x)), y = Math.max(a.y, win.y);
 if (esquina === 'sup-izq') { x = a.x; y = a.y; } else if (esquina === 'sup-der') { x = a.x + a.width - baseW; y = a.y; }
 modo = 'arriba'; vx = vy = 0; salto = null; nuevoCentro = false;
 mover(x, y);
 J.guardar({ x: Math.round(win.x), y: Math.round(win.y), modo: 'arriba', esquina });
 document.body.classList.add('arriba'); document.body.dataset.esquina = esquina;
 if (!arriba || arriba.esquina !== esquina) { arriba = { esquina }; log('arriba: ' + esquina); animacionArriba(esquina); }
}
// 12-11 (_antes_miku_lol): partida de LoL (main.js orden 'partida_lol'): main.js ya puso la ventana chica arriba a la
// derecha del juego, encima y sin clics. Aquí solo se queda QUIETA ahí (como 'arriba' en 'sup-der', sin moverse, sin
// guardar nada en ajustes.json, sin paseo por ventanas ni mascotas). Al terminar, main.js la devuelve a donde estaba y
// aquí vuelve el modo de antes (arriba en su esquina o cae al suelo).
let partidaLol = false, antesPartida = null;
function ponerPartidaLol(si, esquinaAntes) {
 si = !!si;
 if (si === partidaLol) return;
 partidaLol = si;
 if (si) {
 antesPartida = { arriba: esquinaAntes || (arriba ? arriba.esquina : null) };
 if (paseoV.activo()) paseoV.caer('partida de LoL');
 agarrando = null; salto = null; vx = vy = 0; destinoX = null; nuevoCentro = false;
 modo = 'arriba'; arriba = { esquina: 'sup-der' };
 document.body.classList.add('arriba', 'partida-lol'); document.body.dataset.esquina = 'sup-der';
 ignorando = true; // main.js la dejó sin clics
 log('partida de LoL: quieta arriba a la derecha');
 } else {
 document.body.classList.remove('partida-lol', 'arriba'); delete document.body.dataset.esquina;
 arriba = null; ignorando = true; exPedido = -1;
 const esq = antesPartida && antesPartida.arriba;
 antesPartida = null;
 refrescarVentana().then(() => { if (partidaLol) return; if (esq) colgar(esq); else { modo = 'cayendo'; vx = vy = 0; } });
 log('partida de LoL: vuelvo a mi lugar');
 }
}
function descolgar() {
 if (!arriba) return;
 arriba = null;
 document.body.classList.remove('arriba'); delete document.body.dataset.esquina;
 log('arriba: ya no'); animacionArriba(null);
}
let vx = 0, vy = 0, destinoX = null, direccion = 1, quieta = false, radioPaseo = 250, centroX = null, nuevoCentro = false;
let salto = null, aplastar = 0, inclin = 0, pop = 0, proximoPaseo = performance.now() / 1000 + 40 + Math.random() * 50;
let transicion = null;
function saltar(n = 1, alto = 0.1) { if (modo === 'parada' || modo === 'caminando') salto = { t0: performance.now() / 1000, n, alto: alto * S, dur: 0.42 * n }; }
function levantarse() { sentadaManual = false; reposoDesde = performance.now() / 1000; saltar(1, 0.08); }
function fijarCentro() { centroX = win.x; J.guardar({ centro_x: Math.round(centroX) }); }
function pasear(forzar) {
 if (modo !== 'parada' || (quieta && !forzar)) return;
 const a = win.area;
 if (centroX === null || centroX < a.x || centroX > a.x + a.width - win.w) centroX = win.x;
 const min = Math.max(a.x + 10, centroX - radioPaseo), max = Math.min(a.x + a.width - win.w - 10, centroX + radioPaseo);
 if (max - min < 30) return;
 let lado = Math.random() < 0.5 ? -1 : 1;
 if (win.x - min < 50) lado = 1; else if (max - win.x < 50) lado = -1;
 destinoX = Math.max(min, Math.min(max, win.x + lado * (30 + Math.random() * 50))); // paseo mínimo: 30 a 80 px
 if (Math.abs(destinoX - win.x) < 15) return;
 direccion = destinoX > win.x ? 1 : -1; modo = 'caminando';
}
function pensar(ahora, dt, f) {
 if (modo === 'agarrada' || modo === 'arriba') return;
 if (modo === 'cayendo') {
 vy += GRAVEDAD * dt; vx *= Math.pow(0.35, dt);
 let x = win.x + vx * dt, y = win.y + vy * dt;
 if (y >= sueloY()) {
 aplastar = Math.max(0.5, Math.min(1, vy / 1200));
 vx = vy = 0; mover(x, sueloY()); modo = 'parada'; J.guardar({ x: Math.round(win.x), y: Math.round(win.y), modo: 'parada' });
 if (nuevoCentro) { nuevoCentro = false; fijarCentro(); }
 paseoV.aterrizo(ahora); // 12-11: venía cayendo de una ventana -> "aterriza"
 return;
 }
 mover(x, y); return;
 }
 if (paseoV.pensar(ahora, dt)) return; // 12-11 (_antes_ventanas): trepando, saltando o en el borde
 if (modo === 'caminando') {
 if (f !== 'esperando') { modo = 'parada'; return; }
 const vaVentana = paseoV.yendo(); // 12-11: camina hasta el pie de una ventana (algo más rápido)
 let x = win.x + direccion * (vaVentana ? 75 : 55) * dt;
 if ((direccion > 0 && x >= destinoX) || (direccion < 0 && x <= destinoX)) {
 x = destinoX;
 if (vaVentana) { mover(x, sueloY()); paseoV.llego(ahora); return; }
 modo = 'parada'; proximoPaseo = ahora + 45 + Math.random() * 65; J.guardar({ x: Math.round(x), y: Math.round(win.y), modo: 'parada' });
 }
 mover(x, sueloY()); return;
 }
 const sentada = sentadaManual || ahora - reposoDesde > sentarseTras;
 if (f === 'esperando' && !salto && !sentada && !dormida && !nocheSiesta && !oyendo() && !activ.ocupada() && ahora > proximoPaseo) { proximoPaseo = ahora + 45 + Math.random() * 65; pasear(); }
}

// ------------------------------------------------------------------ dibujo (solo transformaciones CSS)
let mostrada = '', exprAnt = '', elegida = '', bocaAbierta = false, proximaSilaba = 0, silabaBoca = 'a';
let frase = { hasta: 0, modo: 'pose', pose: '' }, poseAnt = '';
const elegir = (lista, evitar) => { const ops = lista.filter(x => x !== evitar); return (ops.length ? ops : lista)[Math.floor(Math.random() * (ops.length || lista.length))]; };
// Al hablar: cada frase (1,5 a 3,5 s) elige una pose distinta (hablando\) o sincroniza los labios (bocas\) con la
// vocal que manda Claudia ("boca_vocales"); sin vocales, la boca se mueve a ritmo de sílabas.
function imagenHablando(ahora) {
 if (ahora > frase.hasta) {
 const labios = Object.keys(bocas).length >= 2 && (!poses.length || Math.random() < 0.45);
 frase = { hasta: ahora + 1.5 + Math.random() * 2, modo: labios ? 'labios' : 'pose', pose: poses.length ? elegir(poses, poseAnt) : '' };
 if (frase.pose) poseAnt = frase.pose;
 }
 if (frase.modo === 'labios') {
 let letra;
 if (Date.now() - vocalVista < 400) letra = VOCAL_A_BOCA[vocal] ? VOCAL_A_BOCA[vocal].toLowerCase() : (nivel > 0.05 ? elegir(['m', 'b', 'p']) : 'cierra');
 else {
 if (ahora > proximaSilaba) { silabaBoca = elegir(['a', 'e', 'o', 'i', 'a', 'cierra', 'm', 'u'], silabaBoca); proximaSilaba = ahora + 0.09 + Math.random() * 0.12; }
 letra = silabaBoca;
 }
 return { u: bocas[letra] || bocas.cierra || bocas.a, rapido: true };
 }
 if (frase.pose) return { u: frase.pose, rapido: false };
 // sin poses: 10_hablando con la boca 10b alternando
 if (urls.boca) {
 if (Date.now() - vocalVista < 400) bocaAbierta = !!vocal;
 else if (ahora > proximaSilaba) { bocaAbierta = !bocaAbierta; proximaSilaba = ahora + (bocaAbierta ? 0.12 : 0.08) + Math.random() * 0.12; }
 if (bocaAbierta) return { u: urls.boca, rapido: true };
 }
 return { u: urls.hablando, rapido: true };
}
// ------------------------------------------------------------------ cantando ("canta X", con Claudia o a dúo)
// Claudia publica fase "cantando" + "cantan": claudia | claudia | duo mientras suena la canción. Poses de cuerpo entero:
// claudia -> cantando\ de la personalidad activa (tsundere\cantando\, yandere\cantando\; si falta, la normal)
// claudia -> claudia\cantando\ en vez de Claudia (mismo lugar, mismo tamaño)
// duo -> Claudia como en "claudia" y Claudia al lado (la ventana se ensancha mientras cantan, como al arrastrarla)
// Cambia de pose cada 2 tiempos (TIEMPO_CANTO s) y salta suave en cada tiempo; Claudia va a contratiempo.
// Va al ritmo de los cuadros del bucle (chibi_fps_activo), sin animaciones CSS eternas.
const TIEMPO_CANTO = 0.5;
let cantan = 'claudia', canta = { u: '', hasta: 0, set: null }, claudia = { u: '', hasta: 0 }, duoActivo = false, duoLado = 1, duoEx = 0;
function cantanActual() { return forzada && forzada.cantan && Date.now() / 1000 < forzada.hasta ? forzada.cantan : cantan; }
function setCanto() {
 if (cantanActual() === 'claudia' && canto.claudia) return canto.claudia;
 // Claudia: sus poses de canto si algún día existen; si no, null = canta con sus bustos de hablar (nunca Claudia)
 if (draconiaActiva()) return cantoPj(); // (05-11: también Claudia y Claudia con sus cantando\)
 if (dzActiva && canto.disfraz) return canto.disfraz; // disfraz: sus poses (aunque esté tsundere o yandere)
 return canto[personalidad] || canto.normal || null;
}
// Canto que reacciona a la canción (Claudia manda "canto_env": 1, "nivel" = voz cantada y, a dúo, "canta_ahora"):
// cada pose de cantando\NN.png es f (fuerte: boca muy abierta, brazo arriba = voz fuerte o nota alta), s (suave:
// canta tranquila) o c (calma: boca cerrada = silencios y partes instrumentales). Se cambia de grupo cuando cambia
// la voz (mínimo 0,3 s en cada uno), y en cada golpe de voz (sube de golpe) da un saltito. A dúo se anima la que
// canta ese tramo y la otra se calma. Sin "canto_env" (canción sin datos), cambia de pose sola como antes.
// Texto con la letra de cada archivo 01..15, por carpeta (si cambias las imágenes, cambia esta tabla).
// 11..15 (Claudia normal y Claudia, con micrófono, hoja duo_cantando): de lado s, nota larga ojos cerrados c, saltando f,
// girando f, mano al público s.
const NIVEL_POSE = { normal: 'fsffssfssc' + 'scffs', claudia: 'fssffffssc' + 'scffs', tsundere: 'fcffcsfssc', yandere: 'fsfcfcfscc',
 // disfraz de bruja (halloween\cantando\01..05): ojos cerrados s, mano arriba f, cabeza atrás f, guiño s, saltando f
 disfraz: 'sffsf'
 // 04-11 (_antes_hojas): 06..15 de bruja_hoja3_cantando: fuerte brazo arriba f, suave mano al pecho s, saltando f,
 // nota alta f, guiño señalando s / pausa balanceándose c, girando f, de perfil s, mano al público s, pausa c
 + 'fsffs' + 'cfssc',
 // disfraz Padoru (padoru\cantando\01..10, 04-11): fuerte brazo arriba f, suave ojos cerrados s, saltando f, nota alta
 // f, guiño señalando f, pausa balanceándose c, girando f, de perfil s, mano al público s, pausa con las dos manos c
 disfraz_padoru: 'fsfffcfssc',
 // Claudia (claudia\cantando\01..10, 29-10): fuerte f, suave ojos cerrados s, saltando f, nota alta f, guiño f,
 // pausa micrófono bajado c, girando f, de perfil s, mano al público s, pausa con las dos manos c
 claudia: 'fsfffcfssc',
 // 11-11 (_antes_cantarpers): <sensei|kuudere|genki|mayordoma>\cantando\01..10, mismo orden que la Claudia
 sensei: 'fsfffcfssc', kuudere: 'fsfffcfssc', genki: 'fsfffcfssc', mayordoma: 'fsfffcfssc',
 // 05-11 (_antes_imgs_overlord): Claudia y Claudia (<pj>\cantando\01..10 en el orden de la Claudia; 11..15 como
 // la Claudia: de lado s, nota larga c, saltando f, girando f, mano al público s)
 claudia: 'fsfffcfssc' + 'scffs', claudia: 'fsfffcfssc' + 'scffs' };
// A dúo con la canción (canto_env + canta_ahora): la que NO canta ese tramo espera su turno con las poses de
// esperando\ (balanceo, aplaudir, paso de baile, mano arriba, mirando a la otra), una cada 4 tiempos y con saltitos
// al pulso. Claudia usa esperando\ normal aunque esté tsundere o yandere (no hay de personalidad). En coro ("ambas")
// las dos cantan. Las poses de MIRA_COMPANERA se espejan para mirar hacia la otra.
const esperaSt = { claudia: { u: '', hasta: 0, lista: null, desde: 0, golpe: null }, claudia: { u: '', hasta: 0, lista: null, desde: 0, golpe: null } };
// 03-12 (_antes_chibi_canto_fluido; pedido: "tiene el micro cuando no está cantando"): línea de tiempo del canto
// (linea_canto.py en Claudia, calculada con la voz de CLAUDIA, la misma puerta por letra que la deja muda). Claudia manda
// "canto_fase": "voz" (canta, o toma el micrófono ~0,5 s antes de cada frase) | "musica" (intro, pausas, final: solo
// música) y los golpes de la música ("canto_periodo", "canto_golpe" = hora del último golpe, "canto_golpe_n" = su
// número) y su "canto_energia" (0..1). Con "musica" NO hay micrófono: instrumento si es una parte larga y tiene cuadros
// (instrumentoDe), si no, las poses de esperando\ (balanceo, aplaudir, paso de baile, mano arriba, de lado) que cambian
// en un golpe; sin esperando\ (p. ej. Padoru), la pose calma "c" de cantando\ (la más cercana: micrófono abajo o
// quieta). Sin línea (memes, canciones sin voz separada) todo queda como antes.
const POSE_MIN_S = 0.6; // ninguna pose de canto dura menos que esto (antes 0,3 s: cambios muy rápidos)
let cantoFase = '';
const pulsoC = { periodo: 0, t_golpe: 0, n: 0, t: 0, energia: -1 };
function ponerLineaCanto(d) {
 cantoFase = cantoEnv && (d.canto_fase === 'musica' || d.canto_fase === 'voz') ? d.canto_fase : '';
 const per = Number(d.canto_periodo), gol = Number(d.canto_golpe);
 if (cantoEnv && per > 0.25 && per < 1.6 && gol > 0) {
 pulsoC.periodo = per; pulsoC.t_golpe = gol; pulsoC.n = Math.round(Number(d.canto_golpe_n) || 0); pulsoC.t = estadoT;
 } else pulsoC.periodo = 0;
 const en = Number(d.canto_energia);
 pulsoC.energia = cantoEnv && d.canto_energia !== undefined && en >= 0 ? Math.min(1, en) : -1;
}
function sinVozCanto() { return cantoFase === 'musica' && cantoEnv && Date.now() / 1000 - estadoT <= 2; }
function pulsoCantoVivo() { return cantoEnv && pulsoC.periodo > 0 && Date.now() / 1000 - pulsoC.t < 3; }
function golpeCanto() { // x = golpes desde el último publicado; k = número absoluto del golpe (sin saltos)
 const x = (Date.now() / 1000 - pulsoC.t_golpe) / pulsoC.periodo, f = Math.floor(x);
 return { x, k: pulsoC.n + f, fr: x - f };
}
function energiaCanto() { return pulsoC.energia >= 0 ? pulsoC.energia : 0.5; }
// poses SIN micrófono para los tramos de solo música (con la ropa que tenga; si no hay, null = pose calma de canto)
function listaSinVoz(quien) {
 const l = quien === 'claudia' ? espera.claudia : draconiaActiva() ? esperaPj()
 : dzActiva ? (espera.disfraz || (DISFRAZ_ROPA_NORMAL.includes(dzActiva) ? espera.normal : null))
 : espera[personalidad] || espera.normal;
 return l && l.length ? l : null;
}
function esperaDe(quien) {
 if (sinVozCanto()) return listaSinVoz(quien); // 03-12: solo música = sin micrófono (las dos, a dúo)
 if (!cantoEnv || cantanActual() !== 'duo' || !cantaAhora || cantaAhora === 'ambas' || cantaAhora === quien) return null;
 if (Date.now() / 1000 - estadoT > 2) return null;
 // 04-11: Claudia y el disfraz con sus propias poses de espera (claudia\esperando\, halloween\esperando\); si no
 // tienen, siguen cantando con las suyas (antes Claudia sacaba las de Claudia)
 const lista = quien === 'claudia' ? espera.claudia : draconiaActiva() ? esperaPj() : dzActiva ? (espera.disfraz || (DISFRAZ_ROPA_NORMAL.includes(dzActiva) ? espera.normal : null)) : espera.normal;
 return lista && lista.length ? lista : null;
}
function poseEspera(quien, lista, ahora) {
 const st = esperaSt[quien];
 let cambia = st.lista !== lista || !st.u;
 if (!cambia && pulsoCantoVivo()) { // 03-12: con los golpes de la canción, cambia JUSTO en un golpe
 const k = golpeCanto().k + (quien === 'claudia' ? 2 : 0), en = energiaCanto();
 const cada = en >= 0.7 ? 4 : 8; // movida cada 4 golpes, tranquila cada 8
 if (k !== st.golpe && ((k % cada) + cada) % cada === 0 && ahora - st.desde >= 2 * POSE_MIN_S) cambia = true;
 st.golpe = k;
 } else if (!cambia && ahora > st.hasta) cambia = true;
 if (cambia) {
 st.lista = lista; st.u = elegir(lista, st.u); st.desde = ahora;
 st.hasta = ahora + 4 * TIEMPO_CANTO * (0.9 + Math.random() * 0.4);
 }
 cantor[quien].u = ''; cantor[quien].v = 0; cantor[quien].golpe = 0; // al volver a cantar elige pose de nuevo
 return st.u;
}
let cantoEnv = false, cantaAhora = '';
const cantor = { claudia: { u: '', hasta: 0, cat: '', desde: 0, v: 0, prev: 0, golpe: 0, t: 0, set: null },
 claudia: { u: '', hasta: 0, cat: '', desde: 0, v: 0, prev: 0, golpe: 0, t: 0, set: null } };
function cantoClave() { return cantanActual() === 'claudia' && canto.claudia ? 'claudia' : draconiaActiva() ? claveCantoPj() : dzActiva && canto.disfraz ? 'disfraz' : canto[personalidad] ? personalidad : 'normal'; }
const gruposCache = new Map();
function gruposDe(set, clave) {
 let g = gruposCache.get(set);
 if (!g) {
 g = { f: [], s: [], c: [] };
 const tabla = (clave === 'disfraz' && NIVEL_POSE['disfraz_' + disfraz]) || NIVEL_POSE[clave] || NIVEL_POSE.normal;
 for (const u of set) (g[tabla[(cantoNum[u] || 1) - 1]] || g.s).push(u);
 if (!g.s.length) g.s = g.f.length ? g.f : set;
 if (!g.f.length) g.f = g.s;
 if (!g.c.length) g.c = g.s;
 gruposCache.set(set, g);
 }
 return g;
}
// nivel de voz para cada una: a dúo, la que no canta este tramo queda en 0 (calma)
function nivelDe(quien) {
 if (!cantoEnv || Date.now() / 1000 - estadoT > 2) return null;
 if (cantanActual() === 'duo' && cantaAhora && cantaAhora !== 'ambas' && cantaAhora !== quien) return 0;
 return nivel;
}
function poseReactiva(st, set, clave, lvl, ahora) {
 const dt = Math.min(0.2, Math.max(0, ahora - (st.t || ahora))); st.t = ahora;
 st.v += (lvl - st.v) * Math.min(1, dt * (lvl > st.v ? 18 : 6)); // sube rápido, baja suave
 if (lvl - st.prev > 0.22 && lvl > 0.35) st.golpe = 1; // golpe de voz: saltito
 st.prev = lvl;
 st.golpe = Math.max(0, st.golpe - dt * 4);
 // grupo con histéresis (no parpadea en el borde)
 const sube = { c: 0.17, s: 0.75, f: 2 }, baja = { c: -1, s: 0.09, f: 0.64 };
 let cat = st.cat || 's';
 if (cat === 'c' && st.v > sube.c) cat = st.v > sube.s ? 'f' : 's';
 else if (cat === 's' && st.v > sube.s) cat = 'f';
 else if (cat === 's' && st.v < baja.s) cat = 'c';
 else if (cat === 'f' && st.v < baja.f) cat = st.v < baja.s ? 'c' : 's';
 const g = gruposDe(set, clave);
 if (set !== st.set) { st.set = set; st.u = ''; }
 // 03-12 (_antes_chibi_canto_fluido): mínimo POSE_MIN_S por pose (antes 0,3 s) y cada pose dura 1,6-2,6 s (antes
 // 1,2-2): menos saltos de una imagen a otra
 if (!st.u || (cat !== st.cat && ahora - st.desde > POSE_MIN_S)) {
 st.cat = cat; st.desde = ahora;
 st.u = elegir(g[cat], st.u); st.hasta = ahora + (cat === 'c' ? 3 : 1.6 + Math.random() * 1.0);
 } else if (ahora > st.hasta || (st.golpe > 0.95 && st.cat !== 'c' && ahora - st.desde > 2 * POSE_MIN_S)) {
 st.desde = ahora; // misma energía, otra pose del grupo
 st.u = elegir(g[st.cat], st.u); st.hasta = ahora + (st.cat === 'c' ? 3 : 1.6 + Math.random() * 1.0);
 }
 return st.u;
}
// 27-11 (_antes_instrumentos): en los tramos SIN VOZ de la canción (Claudia manda "canto_instr" con la envolvente,
// que ya trae el margen: entra tras 2 s sin voz y sale 0,3 s antes de que vuelva) la que canta toca un instrumento
// con chibi\instrumentos\<pj>\<instrumento>\01..NN.png en bucle (al pulso si hay ritmo; si no, ~7 cuadros por
// segundo). Manda sobre "esperar su turno" (en el tramo sin voz tocan las dos). Sin cuadros: null = micrófono de siempre.
// El primer cuadro entra con fundido (rapido: false) y los del bucle al instante; al volver la voz, imagenCanto
// elige pose nueva con fundido.
let cantoInstr = '';
const tocaSt = { claudia: false, claudia: false };
function pjInstrumento(quien) { return quien === 'claudia' ? 'claudia' : draconiaActiva() ? personaje : 'claudia'; }
function instrumentoDe(quien) {
 let u = null;
 if (cantoInstr && cantoEnv && Date.now() / 1000 - estadoT <= 2) {
 try { u = instrC.imagen(pjInstrumento(quien), cantoInstr, Date.now() / 1000, ritmoVivo() ? rit : null); } catch (e) { u = null; }
 }
 if (!u) { tocaSt[quien] = false; return null; }
 const entra = !tocaSt[quien];
 if (entra) {
 tocaSt[quien] = true;
 cantor[quien].u = ''; cantor[quien].golpe = 0; esperaSt[quien].u = ''; // al volver la voz elige pose de nuevo
 canta.u = ''; if (quien === 'claudia') claudia.hasta = 0;
 log('instrumentos: ' + pjInstrumento(quien) + ' toca ' + instrC.instrumento(pjInstrumento(quien), cantoInstr));
 }
 return { u, rapido: !entra };
}
function imagenCanto(ahora) {
 const set = setCanto();
 const quien = cantanActual() === 'claudia' ? 'claudia' : 'claudia';
 const ins = instrumentoDe(quien);
 if (ins) return ins;
 const esp = esperaDe(quien);
 if (esp) return { u: poseEspera(quien, esp, ahora), rapido: false };
 const lvl = nivelDe(quien);
 if (lvl !== null) return { u: poseReactiva(cantor.claudia, set, cantoClave(), lvl, ahora), rapido: false };
 cantor.claudia.v = 0.5; cantor.claudia.golpe = 0;
 if (set !== canta.set) { canta.set = set; canta.hasta = 0; }
 if (ahora > canta.hasta || !canta.u) {
 canta.u = elegir(set, canta.u);
 canta.hasta = ahora + 2 * TIEMPO_CANTO * (0.85 + Math.random() * 0.5);
 }
 return { u: canta.u, rapido: false };
}
// ------------------------------------------------------------------ canta con la música (29-10, _antes_chibi_canta_musica)
// Cuando suena MÚSICA (YouTube Music, Spotify...; no videos ni cuando Claudia canta de verdad) Claudia escribe "musica": true
// en tmp\musica.json y main.js lo manda como orden {accion: 'musica', sonando, musica}. En reposo (fase "esperando",
// despierta, sin "Sentarse" del menú, sin "oye algo", parada o paseando; quieta = canta sin pasear) la chibi "canta"
// en silencio con las poses de cantando\ que ya existen (las de su personalidad, del disfraz o de Claudia; si
// Claudia no tiene, no canta). Pose nueva cada 2-4 s (más seguido las suaves "s", a veces las fuertes "f" de
// NIVEL_POSE; las de calma "c" casi nunca), con un saltito leve al cambiar y un balanceo suave al pulso (TIEMPO_MUSICA).
// No hay nivel de la música: va por tiempo. Hablarle (escuchando/pensando/hablando), dormir o parar la música la
// devuelven a lo normal. Misma tasa de cuadros que el reposo (chibi_fps_reposo; no se sienta mientras canta).
// Opción: config.json "chibi_canta_musica" (true) o el menú "Gestos ▸ Cantar con la música" (ajustes.json "canta_musica").
const TIEMPO_MUSICA = 0.62; // ~97 pulsos por minuto
let musicaSuena = false, cantaMusicaOn = true, musicaActiva = false;
const mus = { u: '', hasta: 0, set: null, desde: -9 };
function claveMusica() { return draconiaActiva() ? claveCantoPj() : dzActiva && canto.disfraz ? 'disfraz' : canto[personalidad] ? personalidad : 'normal'; }
function setMusica() {
 if (draconiaActiva()) return cantoPj(); // nunca poses de Claudia con Claudia (05-11: ni con Claudia/Claudia)
 if (dzActiva && !DISFRAZ_ROPA_NORMAL.includes(dzActiva)) return canto.disfraz || null; // (05-11: Navidad canta con la normal)
 return canto[personalidad] || canto.normal || null;
}
// ¿canta ahora con la música? (f = fase actual; se llama con la cara de reposo ya decidida)
// 11-11: con el pulso de la música (ritmoVivo) baila aunque "Cantar con la música" esté apagado en el menú;
// "deja de bailar" (bailePausado) la deja tranquila hasta que pare la música.
function cantaConMusica(f) {
 return (cantaMusicaOn || ritmoVivo()) && musicaSuena && !bailePausado && f === 'esperando' && !dormida && !sentadaManual && !oyendo()
 && (modo === 'parada' || modo === 'caminando') && !!setMusica();
}
// ------------------------------------------------------------------ baile al ritmo (11-11, _antes_baileritmo)
// Claudia (ritmo.py: WASAPI loopback + numpy) saca el pulso de la música que suena y main.js lo manda como orden
// {accion: 'ritmo', bpm, periodo, t_golpe, energia} cada ~1 s (bpm 0 = sin pulso). Cada golpe se calcula aquí con el
// reloj de Windows: t_golpe + k * periodo. Con pulso, la expresión 'musica' baila AL COMPÁS: se mece de lado y llega
// al extremo en cada golpe; con energía baja (< 0,4) solo ese balanceo suave, media = además rebota en cada golpe,
// alta (>= 0,7) = saltitos en cada golpe con un aplastón al caer. Cambia de pose justo en un golpe: cada 8 / 4 / 2
// golpes según la energía (las fuertes "f" de NIVEL_POSE más seguido cuanto más movida). Sin pulso (o viejo > 6 s)
// sigue como antes (TIEMPO_MUSICA). Mientras baila al ritmo va a FPS_BAILE cuadros (más parejo que los 12 del reposo).
// Hablar, escuchar, pensar, cantar o dormir la sacan del baile (cantaConMusica solo vale en reposo despierta).
const FPS_BAILE = 20;
const rit = { bpm: 0, periodo: 0, t_golpe: 0, energia: 0, t: 0, golpeAnt: null };
let bailePausado = false;
function ritmoVivo() { return rit.bpm > 0 && rit.periodo > 0 && Date.now() / 1000 - rit.t < 6; }
function golpeRitmo() { // x = golpes (con decimales) desde t_golpe: k = golpe, fr = 0..1 entre golpes
 const x = (Date.now() / 1000 - rit.t_golpe) / rit.periodo, k = Math.floor(x);
 return { x, k, fr: x - k };
}
function ponerRitmo(d) {
 const bpm = Number(d && d.bpm) || 0;
 if (!(bpm > 0) || !(Number(d.periodo) > 0)) { if (rit.bpm) log('ritmo: sin pulso'); rit.bpm = 0; return; }
 const nuevo = !rit.bpm || Math.abs(bpm - rit.bpm) > 3;
 rit.bpm = bpm; rit.periodo = Number(d.periodo); rit.t_golpe = Number(d.t_golpe) || 0;
 rit.energia = Math.max(0, Math.min(1, Number(d.energia) || 0)); rit.t = Number(d.t) || Date.now() / 1000;
 if (nuevo) log('ritmo: ' + Math.round(bpm) + ' BPM, energía ' + rit.energia.toFixed(2));
}
function ponerBaileRitmo(si) {
 bailePausado = !si; mus.u = ''; mus.hasta = 0;
 log(si ? 'baile al ritmo: sí' : 'deja de bailar (hasta que pare la música)');
}
function imagenMusica(ahora) {
 const set = setMusica();
 if (set !== mus.set) { mus.set = set; mus.hasta = 0; }
 if (ritmoVivo()) { // 11-11: pose nueva justo en un golpe
 const { k } = golpeRitmo(), en = rit.energia;
 const cada = en >= 0.7 ? 2 : en >= 0.4 ? 4 : 8;
 if (k !== rit.golpeAnt) {
 const primera = rit.golpeAnt === null;
 rit.golpeAnt = k;
 if (!mus.u || primera || ((k % cada) + cada) % cada === 0) {
 const g = gruposDe(set, claveMusica()), r = Math.random();
 const pf = en >= 0.7 ? 0.6 : en >= 0.4 ? 0.35 : 0.1; // más poses fuertes cuanto más movida
 const grupo = r < pf ? g.f : r < 0.97 ? g.s : g.c;
 mus.u = elegir(grupo.length ? grupo : set, mus.u);
 mus.desde = ahora;
 }
 }
 if (mus.u) return mus.u;
 }
 rit.golpeAnt = null;
 if (ahora > mus.hasta || !mus.u) {
 const g = gruposDe(set, claveMusica()), r = Math.random();
 const grupo = r < 0.62 ? g.s : r < 0.95 ? g.f : g.c;
 mus.u = elegir(grupo.length ? grupo : set, mus.u);
 mus.hasta = ahora + 2 + Math.random() * 2;
 mus.desde = ahora; // saltito leve (ver pintar)
 }
 return mus.u;
}
function ponerMusica(d) {
 const si = !!(d && d.musica);
 if (si === musicaSuena) return;
 musicaSuena = si; mus.u = ''; mus.hasta = 0;
 if (!si) { bailePausado = false; rit.bpm = 0; } // 11-11: "deja de bailar" dura hasta que pare la música
 log(si ? 'suena música: canto con ella' + (cantaMusicaOn ? '' : ' (apagado en el menú)') : 'paró la música');
}
function ponerCantaMusica(si) {
 cantaMusicaOn = !!si; J.guardar({ canta_musica: cantaMusicaOn });
 log('cantar con la música: ' + (cantaMusicaOn ? 'sí' : 'no'));
}
// 25-11 noche (_antes_lalapipi_4): mientras suena el meme, sus cuadros se ven MÁS GRANDES según cuántas salen (1 = Claudia
// o Claudia sola, 2 = dúo, 4 = las cuatro en 2x2) y la ventana crece lo justo (el PNG entero de cada una cabe: nada se
// corta). Los cuadros son PNG cuadrados (512) con el personaje dentro: el tamaño que se ve es M = S * MEME_K[n].
// Se pide el espacio con el "extra" de siempre (J.expandir, memeEx) y main.js recibe con J.memeEspacio cuánto sobresale
// el meme de la caja base (arriba/izq/der): lo mete dentro de la pantalla (corriendo la ventana si hace falta y
// devolviéndola al terminar) y sube el globo. Al terminar (o "para"), todo vuelve al tamaño y lugar normales.
const MEME_K = { 1: 1.45, 2: 1.3, 4: 2.2 }, MEME_SEP = 0.82, MEME_MARGEN = 14;
// 03-12 (_antes_mesmerizer_lado): lado fijo de Claudia en el dúo de algunos memes (1 = derecha de la pantalla, -1 = izquierda)
const MEME_LADO_FIJO = { mesmerizer: 1 };
let memeN = 0, memeM = 0, memeEx = 0, memeEnviado = '', memeX0 = 0, memeX1 = 0; // 26-11: + borde visible (rayo)
function memeEscena(e) {
 const n = e === 'lalapipi' && modo !== 'agarrada'
 ? (memesC.activo() ? (memesC.duo() ? 2 : 1) : lalaQ.activo() ? 4 : lalaC.activo() && lalaT.activo() ? 2 : 1) : 0; // 26-11: + memes nuevos
 if (!n) {
 if (memeN) {
 memeN = 0; memeM = 0; memeEx = 0; encuadrar(); img3.dataset.t = '';
 memeEnviado = ''; if (J.memeEspacio) J.memeEspacio(null);
 log('meme: vuelve al tamaño normal');
 }
 return;
 }
 const M = Math.round(S * MEME_K[n]);
 const left = Math.round((baseW - M) / 2), top = baseH - 6 - M;
 if (n !== memeN) log('meme: ' + n + (n === 1 ? ' personaje' : ' personajes') + ', ' + M + ' px (normal ' + S + ')');
 memeN = n; memeM = M;
 if (cuerpo.style.width !== M + 'px' || cuerpo.style.left !== left + 'px') { // (un resize vuelve a encuadrar)
 Object.assign(cuerpo.style, { width: M + 'px', height: M + 'px', left: left + 'px', top: top + 'px' });
 const ws = Math.round(M * 0.45), hs = Math.round(S * 0.1);
 Object.assign(sombra.style, { width: ws + 'px', left: Math.round((baseW - ws) / 2) + 'px' });
 }
 let x0 = left, x1 = left + M;
 if (n === 2) { // Claudia al lado (actualizarDuo usa memeM y MEME_SEP)
 const tl = Math.round(baseW / 2 + M * MEME_SEP * duoLado - M / 2);
 x0 = Math.min(x0, tl); x1 = Math.max(x1, tl + M);
 }
 // 26-11 (_antes_memes): el rayo del beam / la carrera del padoru / las ondas piden espacio hacia su lado
 const al = memesC.activo() ? memesC.alcance(M, duoLado) : null;
 if (al) { x0 = Math.min(x0, left - al.izq); x1 = Math.max(x1, left + M + al.der); }
 memeX0 = x0; memeX1 = x1;
 const izq = Math.max(0, -x0), der = Math.max(0, x1 - baseW), arriba = Math.max(0, -top);
 memeEx = Math.max(izq, der, arriba) + MEME_MARGEN;
 const d = { arriba: arriba + MEME_MARGEN, izq: izq + MEME_MARGEN, der: der + MEME_MARGEN, n };
 const k = JSON.stringify(d);
 if (k !== memeEnviado) { memeEnviado = k; if (J.memeEspacio) J.memeEspacio(d); }
}
// Dúo: Claudia al lado de Claudia, hacia el lado de la pantalla que tiene espacio
function actualizarDuo(ahora, e) {
 // Claudia sin poses de canto canta con sus bustos (e = 'hablando'): Claudia igual aparece a su lado
 const cantaDraconia = e === 'hablando' && draconiaActiva() && faseActual() === 'cantando';
 // 25-11 tarde (_antes_lalapipi_teto): el dúo del La La La Pi Pi Pi = las dos con SUS cuadros (lalaC + lalaT)
 // 26-11 (_antes_memes): + el dúo de los memes nuevos (memesC: Claudia al centro, Claudia al lado con sus cuadros)
 const lalaDuo = e === 'lalapipi' && ((lalaC.activo() && lalaT.activo()) || memesC.duo()) && modo !== 'agarrada';
 const si = lalaDuo || ((e === 'cantando' || cantaDraconia) && cantanActual() === 'duo' && !!canto.claudia && modo !== 'agarrada');
 if (si !== duoActivo) {
 duoActivo = si;
 document.body.classList.toggle('duo', si);
 if (si) {
 const a = win.area, cx = win.x + baseW / 2;
 // pegada a la derecha: Claudia a la izquierda (25-11 noche: en el meme, con el tamaño agrandado)
 const lejos = lalaDuo && memeM ? memeM * (MEME_SEP + 0.5) : S * 1.25;
 duoLado = cx + lejos > a.x + a.width ? -1 : 1;
 // 03-12 (_antes_mesmerizer_lado): memes con el lado de Claudia fijo (pedido del usuario: en el Mesmerizer, Claudia a la
 // DERECHA mirando la pantalla). Si no cabe, main.js (memeDentro) corre la ventana hacia el otro lado.
 if (lalaDuo && memesC.duo() && MEME_LADO_FIJO[memesC.meme()]) duoLado = MEME_LADO_FIJO[memesC.meme()];
 claudia.hasta = 0;
 }
 log(si ? 'dúo con Claudia (lado ' + (duoLado > 0 ? 'derecho' : 'izquierdo') + ')' : 'fin del dúo');
 }
 // 25-11 noche (_antes_lalapipi_4): en el dúo del meme el espacio lo pide memeEscena (memeEx) y Claudia va del tamaño
 // de Claudia agrandada (memeM), a su lado sin taparla
 duoEx = si && !(lalaDuo && memeM) ? Math.round(S * 0.95) : 0;
 const sepK = lalaDuo && memeM ? memeM * MEME_SEP : S * 0.64;
 // globo de la letra a dúo: main.js lo pone sobre Claudia cuando canta ella (solo se manda si cambia)
 const dxGlobo = si ? Math.round(sepK * duoLado) : 0;
 if (dxGlobo !== actualizarDuo.dx) { actualizarDuo.dx = dxGlobo; if (J.globoDuo) J.globoDuo(dxGlobo); }
 if (!si) return;
 const T = lalaDuo && memeM ? memeM : Math.round(S * 0.96); // Claudia apenas más chica (queda un poco atrás)
 const sep = sepK * duoLado;
 const left = Math.round(baseW / 2 + sep - T / 2), top = baseH - 6 - T;
 if (img3.dataset.t !== T + ',' + left) {
 img3.dataset.t = T + ',' + left;
 Object.assign(cuerpo2.style, { width: T + 'px', height: T + 'px', left: left + 'px', top: top + 'px' });
 const ws = Math.round(T * 0.5), hs = Math.round(T * 0.1);
 Object.assign(sombra2.style, { width: ws + 'px', height: hs + 'px', left: Math.round(left + (T - ws) / 2) + 'px', top: (baseH - 6 - hs / 2) + 'px' });
 }
 if (lalaDuo) { // Claudia con su cuadro del video, mismo reloj que Claudia (tal cual)
 const ul = (memesC.duo() ? memesC.imagen('lado') : lalaT.imagen()) || claudia.u || elegir(canto.claudia || [], '');
 if (ul && ul !== claudia.u) { claudia.u = ul; img3.src = ul; }
 if (memesC.duo()) { // 26-11: saltito, tironeo y hacia dónde mira (escenas de perfil)
 const mv = memesC.mov('lado', S, duoLado);
 cuerpo2.style.transform = `translate(${mv.x.toFixed(1)}px,${mv.y.toFixed(1)}px) rotate(${mv.rot.toFixed(1)}deg) scale(${(memesC.flip('lado', duoLado) * (mv.sx || 1)).toFixed(3)},${(mv.sy || 1).toFixed(3)})`; // 28-11: + sx/sy (polka)
 sombra2.style.transform = 'none';
 return;
 }
 cuerpo2.style.transform = 'none';
 sombra2.style.transform = 'none';
 return;
 }
 const espT = esperaDe('claudia');
 const lvlT = espT ? null : nivelDe('claudia');
 const mtl = mtk.imagen('lado'); // 26-11 (_antes_meme_original): Claudia con su cuadro del maitake
 const insT = mtl ? null : instrumentoDe('claudia'); // 27-11 (_antes_instrumentos): tramo sin voz: Claudia toca también
 if (mtl) { if (mtl !== claudia.u) { claudia.u = mtl; img3.src = mtl; } }
 else if (insT) {
 if (insT.u !== claudia.u) { claudia.u = insT.u; fundirTeto(insT.u, insT.rapido); }
 } else if (espT || lvlT !== null) { // reacciona a la canción: canta su tramo o espera su turno
 const u = espT ? poseEspera('claudia', espT, ahora) : poseReactiva(cantor.claudia, canto.claudia, 'claudia', lvlT, ahora);
 if (u !== claudia.u) { claudia.u = u; fundirTeto(u, false); }
 } else if (ahora > claudia.hasta || !claudia.u) {
 claudia.u = elegir(canto.claudia, claudia.u);
 claudia.hasta = ahora + 2 * TIEMPO_CANTO * (0.85 + Math.random() * 0.5);
 fundirTeto(claudia.u, false);
 }
 // a contratiempo de Claudia: salta cuando ella baja (con la canción: más alto cuanto más fuerte canta)
 // esperando: saltitos al pulso (más marcados que la calma) y se mece
 const pcT = pulsoCantoVivo() ? golpeCanto() : null; // 03-12: al golpe de la canción (como Claudia)
 const tgT = pcT ? pcT.x : ahora / TIEMPO_CANTO;
 const fuerzaT = espT ? (pcT ? 0.45 + 0.7 * energiaCanto() : 0.9) : lvlT !== null ? 0.25 + 1.1 * cantor.claudia.v : 1;
 const b = Math.abs(Math.sin((tgT + 0.5) * Math.PI)) * fuerzaT;
 const y = -b * S * (espT ? 0.04 : 0.03) - (lvlT !== null ? cantor.claudia.golpe * S * 0.05 : 0);
 const rot = 2.5 * fuerzaT * Math.sin(tgT * Math.PI / 2 + 1.3);
 const flipT = miraCompa.has(claudia.u) && duoLado > 0 ? -1 : 1; // Claudia a la derecha: mira hacia Claudia (izquierda)
 const mt = mtk.mov('lado'); // 25-11 (_antes_maitake): en el dúo del maitake Claudia gira y rebota igual
 const yT = y + (mt ? mt.y * S : 0), rotT = rot + (mt ? mt.rot : 0), exT = mt ? mt.escX : 1;
 cuerpo2.style.transform = `translate(0px,${yT.toFixed(1)}px) rotate(${rotT.toFixed(1)}deg) scale(${((1 - 0.015 * b) * flipT * exT).toFixed(3)},${(1 + 0.02 * b).toFixed(3)})`;
 sombra2.style.transform = `scale(${(1 - b * 0.05).toFixed(3)})`;
}
const cuerpo2 = $('cuerpo2'), sombra2 = $('sombra2'), img3 = $('img3'), img4 = $('img4');
// 03-12 (_antes_chibi_canto_fluido): fundido CRUZADO de verdad. Antes la imagen nueva entraba de 0 a 1 mientras la
// vieja salía de 1 a 0 a la par (120 ms): a la mitad las dos iban a ~50 % y se veía el escritorio a través de la chibi
// (un parpadeo), y Claudia saltaba de 40 % a 100 %. Ahora la nueva entra rápido (ease-out) y la vieja se va lento al final
// (ease-in): el cuerpo nunca se transparenta. Cantando dura FUNDIDO_CANTO_MS; el resto FUNDIDO_MS.
const FUNDIDO_MS = 140, FUNDIDO_CANTO_MS = 220;
function fundir(nueva, vieja, uVieja, ms) {
 if (!vieja || !uVieja) return;
 vieja.src = uVieja; vieja.style.transform = nueva.style.transform;
 try { for (const el of [vieja, nueva]) for (const a of el.getAnimations()) a.cancel(); } catch (e) { /* sin WAAPI completo (pruebas) */ }
 if (typeof vieja.animate !== 'function') return;
 vieja.animate([{ opacity: 1 }, { opacity: 1, offset: 0.35 }, { opacity: 0 }], { duration: ms, easing: 'ease-in', fill: 'forwards' });
 nueva.animate([{ opacity: 0 }, { opacity: 1, offset: 0.6 }, { opacity: 1 }], { duration: ms, easing: 'ease-out' });
}
function fundirTeto(u, rapido) { // Claudia a dúo: igual que Claudia (img4 = la imagen que se va)
 const antes = img3.getAttribute('src');
 img3.src = u;
 if (!rapido && antes && antes !== u) fundir(img3, img4, antes, FUNDIDO_CANTO_MS);
}
function pintarExpresion(forzar) {
 const ahora = performance.now() / 1000;
 let e = expresion(ahora);
 // Entre pensar y hablar llega "esperando" unas décimas y se colaba el cuerpo entero: la cara se sostiene 0,8 s.
 if (e === 'reposo' && ['escuchando', 'pensando', 'procesando', 'buscando', 'leyendo', 'entendi'].includes(exprAnt)) {
  pintarExpresion.hueco = pintarExpresion.hueco || ahora + 0.8;
  if (ahora < pintarExpresion.hueco) e = exprAnt;
 } else pintarExpresion.hueco = 0;
 let u, rapido = false;
 if (e === 'cantando') {
 ({ u, rapido } = imagenCanto(ahora));
 const mtc = mtk.imagen('centro'); // 26-11 (_antes_meme_original): cuadros de la coreografía del maitake
 if (mtc) { u = mtc; rapido = true; } // 26-11 noche (_antes_suite_noche): dentro del if; suelto rompía la
 } // cadena y cantando sin maitake caía al reposo (prueba_toques_zona)
 else if (e === 'lalapipi') { u = (memesC.activo() ? memesC.imagen('centro') : lalaQ.activo() ? lalaQ.imagen() : lalaC.activo() ? lalaC.imagen() : lalaT.imagen()) || imagenCanto(ahora).u; rapido = true; } // 24-11 (25-11: Claudia sola = lalaT; 26-11: memes nuevos)
 else if (e === 'musica') u = imagenMusica(ahora); // 29-10: canta con la música (fundido suave entre poses)
 else if (e === 'hablando') ({ u, rapido } = imagenHablando(ahora));
 else if (e === 'durmiendo') u = imagenDormida(ahora); // modo espera (con fundido suave entre poses)
 else if (e === 'despertando') u = imagenDespertando(ahora);
 else if (e === 'noche') u = imagenNoche(); // 11-11 (_antes_bostezos): gesto de sueño
 else {
 if (e !== exprAnt || forzar) { // cada vez que aparece una cara, a veces sale una variante
 const ops = [urls[e] || urls.reposo, ...(variantes[e] || [])].filter(Boolean);
 elegida = ops.length > 1 && Math.random() < 0.35 ? ops[1 + Math.floor(Math.random() * (ops.length - 1))] : ops[0];
 // 04-11: "Saludar" con variantes\saludo_N.png (Claudia normal o el disfraz de bruja): saluda con la mano
 if (e === 'entendi' && temporal && temporal.saludo && variantes.saludo) elegida = elegir(variantes.saludo, '');
 // 06-11 (_antes_disfraces_nuevos): a veces (EXTRAS_PROB) en reposo un extra del día a día (té, helado...)
 const ext = e === 'reposo' ? extrasDe('claudia') : [];
 if (ext.length && Math.random() < EXTRAS_PROB) elegida = elegir(ext, '');
 }
 u = elegida;
 if ((modo === 'caminando' || paseoV.activo()) && Object.values(extras.claudia).includes(u)) u = urls.reposo; // paseando no come ni juega
 }
 if (e !== 'hablando') frase.hasta = 0;
 // caras de la personalidad (chibi\yandere\, chibi\tsundere\), si existen; si falta una se queda la normal
 // Claudia (25-10): otro personaje, reemplaza TODO (también al dormir); al cantar con poses propias o Claudia sola, imagenCanto
 const dra = draconiaActiva() && !(e === 'cantando' || e === 'musica' || e === 'noche' || e === 'lalapipi'); // 'noche': ya es de ella (imgDormir)
 const pp = dra ? imagenDraconia(e, ahora)
 : ['cantando', 'musica', 'durmiendo', 'despertando', 'noche', 'lalapipi'].includes(e) ? null : imagenPersonalidad(e, ahora); // al cantar ya eligió imagenCanto
 if (pp) ({ u, rapido } = pp);
 const pvu = paseoV.imagen(e); // 12-11 (_antes_ventanas): pose de chibi\<pj>\ventanas\ (si la hay)
 if (pvu) { u = pvu; rapido = true; }
 const jgu = juegosC.imagen(e); // 12-11 (_antes_juegos_volviste): chibi\<pj>\juegos|emociones|saludo\
 if (jgu) { u = jgu; rapido = false; }
 const acu = activ.imagen(e); // 12-11 (_antes_vidachibi): chibi\<pj>\pausa_activa|vida_propia|teclado\
 if (acu) ({ u, rapido } = acu);
 // 26-11 (_antes_viva): mira el mouse / parpadea / mareada / se despide (claude_viva.js; null = lo de siempre)
 let vvu = null;
 try { vvu = viva.imagen(e, u, ahora, vivaCtx(e)); } catch (er) { if (!pintarExpresion.errViva) { pintarExpresion.errViva = 1; log('viva: ' + er); } }
 if (vvu) ({ u, rapido } = vvu);
 // Claudia dormida sin imágenes de dormir: su pose sentada atenuada (y "Zz" encima)
 const atenuar = dra && e === 'durmiendo' && !(dDormir() && dDormir()[1]);
 if (atenuar !== pintarExpresion.atenuada) { pintarExpresion.atenuada = atenuar; sprite.style.filter = atenuar ? 'brightness(.8) saturate(.8)' : ''; }
 if (!u) return e;
 if (forzar || u !== mostrada) {
 if (e !== exprAnt) pop = 1; // al cambiar de cara, un pequeño "pop"
 // fundido de 120 ms entre caras con distinto encuadre (busto / cuerpo entero); los labios cambian al instante
 // 03-12 (_antes_chibi_canto_fluido): fundido cruzado sin transparentarse (fundir), más largo al cantar
 if (mostrada && !rapido && !forzar) {
 img2.style.opacity = '1';
 fundir(img, img2, mostrada, e === 'cantando' || e === 'musica' ? FUNDIDO_CANTO_MS : FUNDIDO_MS);
 }
 mostrada = u; img.src = u; mascara(u);
 img.style.transform = escalaUrl[u] ? 'scale(' + escalaUrl[u] + ')' : ''; // Claudia: cabeza del mismo tamaño
 img.style.transformOrigin = img2.style.transformOrigin = '50% 100%'; // crece desde los pies
 if (yandere) mascaraYandere(u);
 }
 exprAnt = e;
 const oye = oyendo() && (e === 'reposo' || e === 'sentada'); // misma pose, solo el indicador chico
 const celosaIcono = yandere && celos > 0.5 && (e === 'hablando' || e === 'reposo' || e === 'sentada');
 // las caras de personalidad traen su ícono dibujado (tsundere) o no lo necesitan: solo se dejan las ondas de
 // "escuchando" (laten con el micrófono)
 // Claudia: sus imágenes no traen íconos dibujados (salvo el libro de leyendo): se ponen los de siempre
 const sinIcono = conIcono[u] === 'draconia_icono' ? e !== 'escuchando'
 : conIcono[u] === 'claudia' ? e === 'leyendo' || !!(e === 'entendi' && temporal && temporal.saludo)
 : conIcono[u] === 'personalidad' ? e !== 'escuchando' : conIcono[u] || (hayReales && !dzActiva && PNG_CON_ICONO.includes(e)); // las del disfraz no traen íconos
 // despertando mientras ya te escucha: las ondas de "escuchando" encima (las de dormir no traen íconos)
 ponerIcono(e === 'despertando' && faseActual() === 'escuchando' ? 'escuchando'
 : atenuar || (nocheSiesta && (e === 'durmiendo' || e === 'sentada')) ? 'zzz' // 11-11: "zZ" liviano en la siesta
 : celosaIcono ? 'celosa' : oye ? 'oye' : sinIcono ? '' : e);
 return e;
}
function pintar(ahora, dt, f) {
 const e = pintarExpresion(false);
 let y = 0, sx = 1, sy = 1, rot = 0, flip = paseoV.activo() ? paseoV.flip(direccion) : modo === 'caminando' ? direccion : 1;
 const dormidaYa = e === 'durmiendo'; // dormida: respira más lento y hondo
 const resp = Math.sin(ahora * 2 * Math.PI / (dormidaYa ? 4.8 : 3.4));
 sx = 1 - (dormidaYa ? 0.014 : 0.01) * resp; sy = 1 + (dormidaYa ? 0.022 : 0.016) * resp; // respira
 if (e === 'hablando') y -= Math.abs(Math.sin(ahora * Math.PI * 2.3)) * S * 0.025; // saltitos al hablar
 const mm = mtk.mov(); // 25-11 (_antes_maitake): Maitake maitake guru guru guru
 if (e === 'cantando' && !mm) { // cantando: un saltito suave por tiempo y se mece de lado a lado
 // con la canción (canto_env): más movimiento cuanto más fuerte va la voz, casi quieta en silencios, y un
 // saltito extra en cada golpe de voz
 const quien = cantanActual() === 'claudia' ? 'claudia' : 'claudia';
 const esp = !!esperaDe(quien); // a dúo esperando su turno: saltitos al pulso
 const reac = !esp && nivelDe(quien) !== null;
 // 03-12 (_antes_chibi_canto_fluido): con los golpes de la canción rebota UNA vez por golpe (abajo en el golpe) y
 // se mece de lado cada 2; sin micrófono, más o menos según la energía de la música. Sin golpes, como antes.
 const pc = pulsoCantoVivo() ? golpeCanto() : null;
 const tg = pc ? pc.x : ahora / TIEMPO_CANTO;
 const fuerza = esp ? (pc ? 0.45 + 0.7 * energiaCanto() : 0.9) : reac ? 0.25 + 1.1 * cantor.claudia.v : 1;
 const b = Math.abs(Math.sin(tg * Math.PI)) * fuerza;
 y -= b * S * (esp ? 0.04 : 0.03) + (reac ? cantor.claudia.golpe * S * 0.05 : 0); sx *= 1 - 0.015 * b; sy *= 1 + 0.02 * b;
 rot += 2.5 * fuerza * Math.sin(tg * Math.PI / 2);
 if (duoActivo && duoLado < 0 && miraCompa.has(mostrada)) flip = -flip; // Claudia a la izquierda: mira hacia ella
 }
 // 24-11: saltito en cada sílaba ("la" se mece, "pi" rebota más). 25-11 (_antes_lalapipi_meme): con los cuadros del
 // video original no (el video ya trae su movimiento: tal cual)
 const lalaP = lalaQ.activo() ? lalaQ : lalaC.activo() ? lalaC : lalaT; // 25-11: la que va al centro (Claudia, Claudia sola o las 4)
 let dxMeme = 0;
 if (e === 'lalapipi' && memesC.activo() && modo !== 'agarrada') { // 26-11 (_antes_memes): saltito, temblor, carrera y lado
 const mv = memesC.mov('centro', S, duoLado);
 y += mv.y; rot += mv.rot; dxMeme = mv.x;
 sx *= mv.sx || 1; sy *= mv.sy || 1; // 28-11 (_antes_polka_viva): aplastón, estirón y vuelta de la polka
 flip = memesC.flip('centro', duoActivo ? duoLado : 0);
 }
 if (e === 'lalapipi' && !memesC.activo() && !(lalaP.video && lalaP.video())) {
 const pi = lalaP.grupo() === 'pi', b = lalaP.silaba() ? 1 : 0.25;
 y -= b * S * (pi ? 0.035 : 0.022); sx *= 1 - 0.012 * b; sy *= 1 + 0.018 * b;
 rot += (pi ? 1.2 : 2.4) * Math.sin(ahora * Math.PI * 1.8);
 }
 if (e === 'musica' && modo !== 'caminando' && ritmoVivo()) { // 11-11: al compás de la música (ver ponerRitmo)
 const { x, fr } = golpeRitmo(), en = rit.energia;
 rot += (en >= 0.7 ? 1.6 : en >= 0.4 ? 2.4 : 3) * Math.cos(Math.PI * x); // extremo de un lado en cada golpe
 if (en >= 0.7) { // movida: saltito en cada golpe (cae justo en el golpe)
 y -= 4 * fr * (1 - fr) * S * 0.05;
 const caer = fr < 0.14 ? 1 - fr / 0.14 : 0; // aplastón al caer
 sx *= 1 + 0.05 * caer; sy *= 1 - 0.06 * caer;
 } else if (en >= 0.4) { // media: rebota (abajo en el golpe)
 const b = Math.sin(Math.PI * fr);
 y -= b * S * 0.022; sx *= 1 - 0.008 * b; sy *= 1 + 0.012 * b;
 } else { // tranquila: apenas baja en cada golpe
 const b = Math.sin(Math.PI * fr);
 y -= b * S * 0.008;
 }
 } else if (e === 'musica' && modo !== 'caminando') { // 29-10: con la música, balanceo suave al pulso + saltito al cambiar de pose
 const b = Math.abs(Math.sin(ahora / TIEMPO_MUSICA * Math.PI)) * 0.6;
 const k = (ahora - mus.desde) / 0.36; // saltito leve (0,36 s) al tomar otra pose
 y -= b * S * 0.018 + (k >= 0 && k < 1 ? Math.sin(k * Math.PI) * S * 0.035 : 0);
 sx *= 1 - 0.01 * b; sy *= 1 + 0.014 * b;
 rot += 1.8 * Math.sin(ahora / TIEMPO_MUSICA * Math.PI / 2);
 }
 if (mm && modo !== 'agarrada') { // 25-11 (_antes_maitake): rebota en cada maitake y da 2 vueltas en el guru
 y += mm.y * S; rot += mm.rot; sx *= mm.sx * mm.escX; sy *= mm.sy;
 }
 try { mtk.hongos(ahora, S, baseW, baseH); } catch (er) { if (!pintar.errMtk) { pintar.errMtk = 1; log('maitake: ' + er); } }
 memeEscena(e); // 25-11 noche: el meme se ve más grande (1, 2 o 4) y la ventana crece
 actualizarDuo(ahora, e);
 try { // 26-11 (_antes_memes): rayo, brillos, ondas, pétalos... (por código)
 const M = memeM || S, cL = parseFloat(cuerpo.style.left) || 0, cT = parseFloat(cuerpo.style.top) || 0;
 const T = duoActivo ? parseFloat(cuerpo2.style.width) || M : 0;
 memesC.efectos(ahora, { S, M, baseW, baseH, cLeft: cL + dxMeme, cTop: cT, duoLado,
 lLeft: duoActivo ? parseFloat(cuerpo2.style.left) || 0 : null, lTop: duoActivo ? parseFloat(cuerpo2.style.top) || 0 : null, T,
 izqVisible: Math.min(0, memeX0) - 4, anchoVisible: Math.max(baseW, memeX1) + 4 });
 } catch (er) { if (!pintar.errMemes) { pintar.errMemes = 1; log('memes: ' + er); } }
 // tomando la indicación: el nivel del micrófono (suavizado) mueve las ondas y la hace asentir apenas
 const oye = oyendo();
 nivelOnda += ((f === 'escuchando' || oye ? nivel : 0) - nivelOnda) * Math.min(1, dt * (nivel > nivelOnda ? 14 : 5));
 if (e === 'escuchando') { rot += 2.5 + 3 * nivelOnda; y += S * 0.012 * nivelOnda; anotado += nivel * dt; }
 else anotado = 0;
 // oye algo: apenas se ladea hacia el sonido (suave, sin saltos)
 inclinOye += ((oye && (e === 'reposo' || e === 'sentada') ? 1.8 : 0) - inclinOye) * Math.min(1, dt * 3);
 rot += inclinOye;
 if (modo === 'caminando' || paseoV.pasos()) y -= Math.abs(Math.sin(ahora * Math.PI * 4)) * S * 0.035;
 if (salto) {
 const u = (ahora - salto.t0) / salto.dur;
 if (u >= 1) { salto = null; aplastar = Math.max(aplastar, 0.35); }
 else { const k = (u * salto.n) % 1; y -= Math.sin(k * Math.PI) * salto.alto; if (k < 0.15 || k > 0.9) { sx *= 1.06; sy *= 0.94; } }
 }
 if (aplastar > 0) { sx *= 1 + 0.12 * aplastar; sy *= 1 - 0.14 * aplastar; aplastar = Math.max(0, aplastar - dt * 4); }
 if (pop > 0) { sx *= 1 + 0.04 * pop; sy *= 1 + 0.06 * pop; pop = Math.max(0, pop - dt * 6); }
 if (e === 'duda') rot -= 6;
 if (nocheCfg) { const mn = movNoche(ahora, e); rot += mn.rot; y += mn.y; sx *= mn.sx; sy *= mn.sy; } // 11-11: cabecea de sueño
 const ma = activ.mov(ahora, e); // 12-11 (_antes_vidachibi): estira, se mece cantando, teclea
 if (ma) { rot += ma.rot; y += ma.y * S; sx *= ma.sx; sy *= ma.sy; }
 // 26-11 (_antes_viva): headbang con rock, tambaleo del mareo, se inclina hacia el mouse al asomarse
 const mv = e === 'musica' && ritmoVivo() ? viva.mov(ahora, e, golpeRitmo().fr) : viva.mov(ahora, e);
 if (mv && modo !== 'agarrada') { rot += mv.rot; y += mv.y * S; sx *= mv.sx; sy *= mv.sy; }
 // colgando: se inclina según la velocidad con que la mueves
 const metaInc = modo === 'agarrada' ? Math.max(-22, Math.min(22, -vxVent * 0.03)) : 0;
 inclin += (metaInc - inclin) * Math.min(1, dt * 8); rot += inclin;
 const dx = (yandere ? actualizarYandere(ahora, dt, e) : 0) + dxMeme; // modo yandere: aura, corazones y temblor de celos (26-11: + meme)
 cuerpo.style.transform = `translate(${dx.toFixed(1)}px,${y.toFixed(1)}px) rotate(${rot.toFixed(1)}deg) scale(${(sx * flip).toFixed(3)},${sy.toFixed(3)})`;
 const altura = Math.max(0, -y) / S;
 sombra.style.transform = `scale(${(1 - altura * 1.6).toFixed(3)})`;
 sombra.style.opacity = modo === 'arriba' || paseoV.sinSombra() ? '0' : modo === 'agarrada' || modo === 'cayendo' ? '0.25' : (1 - altura * 2).toFixed(2);
 animarIcono(ahora);
}

// ------------------------------------------------------------------ modo yandere (personalidad "yandere" de Claudia)
// Claudia manda "personalidad": "yandere" en estado_vivo.json, y "emocion": "celosa" cuando lo que dice suena a celos
// (expresion.py). Efectos: aura rosada/morada que late, tinte, corazones (algunos morados o rotos) y, celosa, sombra
// sobre los ojos + temblor + corazón partido. Solo transform/opacity por cuadro (sin animaciones CSS eternas): va al
// ritmo de chibi_fps_reposo / chibi_fps_activo. Si existen chibi\yandere\<expresión>.png se usan en vez de las normales.
const aura = $('aura'), tinte = $('tinte'), ojos = $('ojos'), corazones = $('corazones');
let yandere = false, celosaHasta = 0, celos = 0, yElegida = '', yClave = '', tamCorazon = 0;
const corazonSvg = (relleno, borde, roto) => '<svg viewBox="0 0 32 30"><path d="M16 28C6 20 2 14 2 9a7 7 0 0 1 14-2 7 7 0 0 1 14 2c0 5-4 11-14 19z" fill="'
 + relleno + '" stroke="' + borde + '" stroke-width="2" stroke-linejoin="round"/>'
 + (roto ? '<path d="M16 7l-3 6 4 4-4 5 3 6" fill="none" stroke="#2a0630" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"/>' : '')
 + '<ellipse cx="9" cy="10" rx="2.6" ry="1.8" fill="rgba(255,255,255,.6)"/></svg>';
// [relleno, borde, roto, celoso]: celoso 0 = siempre (se apaga un poco con celos), 0.5 = morado (siempre, más con celos),
// 1 = solo cuando está celosa
const TIPOS_CORAZON = [['#ff5fa2', '#fff', false, 0], ['#ff8cc6', '#fff', false, 0], ['#b04ae0', '#fff', false, 0.5],
 ['#ff5fa2', '#fff', true, 1], ['#ff7ab8', '#fff', false, 0], ['#7a1fb0', '#e6c8ff', true, 1]];
let listaCorazones = [];
function armarCorazones() {
 corazones.innerHTML = '';
 listaCorazones = TIPOS_CORAZON.map(([c, b, roto, celoso], i) => {
 const s = document.createElement('span'); s.innerHTML = corazonSvg(c, b, roto); corazones.appendChild(s);
 return { s, celoso, lado: i % 2 ? 1 : -1, periodo: 3.1 + i * 0.43, fase: i * 0.37 };
 });
 tamCorazon = 0;
}
function ponerYandere(si) {
 if (si === yandere) return;
 yandere = si;
 document.body.classList.toggle('yandere', si);
 if (si) { if (!listaCorazones.length) armarCorazones(); mascaraYandere(mostrada); saltar(2, 0.08); }
 else { celos = 0; celosaHasta = 0; yClave = ''; }
 mostrada = ''; // se vuelve a pintar (con las imágenes yandere si hay, o las normales)
 log('modo yandere ' + (si ? 'activado' : 'apagado'));
}
// El tinte y la sombra solo caen sobre Claudia: por cada imagen se dibuja UNA vez su silueta (256x256) en dos lienzos
// guardados (tinte rosado/morado y banda oscura a la altura de los ojos); al cambiar de cara solo se copian.
const capas = new Map(); // URL -> {tinte, sombra} o null mientras carga
const ctxTinte = tinte.getContext('2d'), ctxOjos = ojos.getContext('2d');
function capasDe(u) {
 if (capas.has(u)) return capas.get(u);
 capas.set(u, null);
 const im = new Image();
 im.crossOrigin = 'anonymous'; // 26-11: chibi:// (ver mascara)
 im.onload = () => {
 try {
 const N = 256;
 const silueta = pintarFn => {
 const c = document.createElement('canvas'); c.width = c.height = N;
 const g = c.getContext('2d'); g.drawImage(im, 0, 0, N, N);
 g.globalCompositeOperation = 'source-in'; pintarFn(g); return c;
 };
 // dónde empieza el pelo (columnas del centro): la sombra queda a la altura de los ojos de cada imagen
 const m = document.createElement('canvas'); m.width = m.height = 64;
 const gm = m.getContext('2d'); gm.drawImage(im, 0, 0, 64, 64);
 const a = gm.getImageData(0, 0, 64, 64).data;
 let t = 0.15;
 busca: for (let j = 0; j < 64; j++) for (let i = 20; i < 44; i++) if (a[(j * 64 + i) * 4 + 3] > 40) { t = j / 64; break busca; }
 const tin = silueta(g => { const gr = g.createLinearGradient(0, 0, 0, N); gr.addColorStop(0, 'rgb(200,140,235)'); gr.addColorStop(1, 'rgb(255,165,210)'); g.fillStyle = gr; g.fillRect(0, 0, N, N); });
 const som = silueta(g => {
 const gr = g.createLinearGradient(0, 0, 0, N), p = v => Math.max(0, Math.min(1, t + v));
 gr.addColorStop(p(0.08), 'rgba(35,0,50,0)'); gr.addColorStop(p(0.17), 'rgba(35,0,50,.6)');
 gr.addColorStop(p(0.26), 'rgba(45,0,70,.9)'); gr.addColorStop(p(0.33), 'rgba(45,0,70,.72)'); gr.addColorStop(p(0.42), 'rgba(35,0,50,0)');
 g.fillStyle = gr; g.fillRect(0, 0, N, N);
 });
 capas.set(u, { tinte: tin, sombra: som });
 if (u === mostrada) mascaraYandere(u);
 } catch (e) { log('capas yandere: ' + e); }
 };
 im.src = u;
 return null;
}
function mascaraYandere(u) {
 ctxTinte.clearRect(0, 0, 256, 256); ctxOjos.clearRect(0, 0, 256, 256);
 const c = u ? capasDe(u) : null;
 if (c) { ctxTinte.drawImage(c.tinte, 0, 0); ctxOjos.drawImage(c.sombra, 0, 0); }
}
// ------------------------------------------------------------------ caras por personalidad (chibi\yandere\, chibi\tsundere\)
// Claudia manda "personalidad" en estado_vivo.json. Cada carpeta puede traer <expresión>[_N].png con los mismos nombres
// de siempre (reposo, escuchando, pensando, procesando, buscando, leyendo, entendi, duda, error, confirmar, hablando,
// sentada) y además caras para hablar según la emoción de la frase (enojada, feliz, triste, sorpresa, relajada,
// celosa). Si falta una, se usa la normal (con los efectos yandere encima si corresponde).
// Hablando: si la carpeta trae cierra_N.png (la MISMA pose con la boca cerrada), la boca se abre y cierra al ritmo
// de las vocales que manda Claudia (o de sílabas), cambiando de boca abierta cada sílaba; si no, una pose por frase.
let senseiActivo = false; // 30-10: estado_vivo "sensei" (Claudia sensei en el menú)
let idiomaActual = 'es'; // idioma del personaje actual (estado_vivo "idioma"; Claudia 26-10, Claudia 27-10)
let personaje = 'claudia'; // 26-10: claudia | claudia (estado_vivo "personaje")
let personalidad = 'normal', emocion = '', emocionHasta = 0, pBoca = { abierta: false, u: '', hasta: 0, cambio: 0, frase: 0, explica: false, fraseL: 0, labios: false };
function ponerPersonalidad(p) {
 if (p === personalidad) return;
 const antes = personalidad;
 personalidad = p; yClave = ''; mostrada = '';
 log('personalidad ' + p + (draconiaActiva() ? ' (personaje Claudia: ' + Object.keys(dImgs.busto).length + ' bustos, ' + Object.keys(dImgs.cuerpo).length + ' de cuerpo entero)'
 : pImgs[p] ? ' (' + Object.keys(pImgs[p]).length + ' caras propias)' : ' (caras normales)'));
 dXClave = '';
 // brujita o Claudia recién puesta (no al abrir la chibi ya así): saluda, si tiene su imagen de saludo
 if ((p === 'brujita' || p === 'claudia' || p === 'sensei' || OTROS_PJ.includes(p) || (['kuudere', 'genki', 'mayordoma'].includes(p) && pImgs[p] && pImgs[p].saludo))
 && antes !== p && !primerEstado) { // (05-11: y kuudere/genki/mayordoma si traen su saludo) // (04-11: y la profesora)
 temporal = { nombre: 'entendi', hasta: performance.now() / 1000 + 2.2, saludo: true }; saltar(2, 0.08);
 }
}
// 04-11 (_antes_draconia_pers): personalidad de Claudia; al cambiarla con Claudia ya puesta, saluda (su imagen de
// saludo, de la personalidad si la trae)
function ponerDrPers(p) {
 if (p === drPers) return;
 const antes = drPers;
 drPers = p; dXClave = ''; mostrada = '';
 const s = dPers[p];
 log('claudia personalidad ' + p + (s ? ' (' + (Object.keys(s.busto).length + Object.keys(s.cuerpo).length) + ' imágenes propias)' : ' (imágenes de la Claudia normal)'));
 if (personalidad === 'claudia' && antes !== p && !primerEstado) {
 temporal = { nombre: 'entendi', hasta: performance.now() / 1000 + 2.2, saludo: true }; saltar(2, 0.08);
 }
}
// 05-11 (_antes_pers_overlord): personalidad de Claudia/Claudia; al cambiarla con ella puesta, saluda
function ponerPjPers(p) {
 if (p === pjPers) return;
 const antes = pjPers;
 pjPers = p; dXClave = ''; mostrada = '';
 const o = OTROS_PJ.includes(personaje) ? oImgs[personaje] : null, s = o && o.pers && o.pers[p];
 log(personaje + ' personalidad ' + p + (s ? ' (' + (Object.keys(s.busto).length + Object.keys(s.cuerpo).length) + ' imágenes propias)' : ' (imágenes normales)'));
 if (OTROS_PJ.includes(personalidad) && antes !== p && !primerEstado) {
 temporal = { nombre: 'entendi', hasta: performance.now() / 1000 + 2.2, saludo: true }; saltar(2, 0.08);
 }
}
function imagenPersonalidad(e, ahora) {
 const set = pImgs[personalidad] || (dzActiva ? pImgs.disfraz : null);
 if (!set) { yClave = ''; return null; }
 const delDisfraz = set === pImgs.disfraz;
 // 04-11: paseando en reposo, si el disfraz trae caminando_N (padoru arrastrando el saco), da pasos (miran a la derecha;
 // al ir a la izquierda la chibi se espeja como siempre)
 // (04-11: también la tsundere, tsundere\caminando_1/2)
 if (e === 'reposo' && (modo === 'caminando' || paseoV.pasos()) && set.caminando) {
 return { u: set.caminando[Math.floor(ahora / 0.3) % set.caminando.length], rapido: true };
 }
 let clave = e;
 if (e === 'entendi' && temporal && temporal.saludo && set.saludo) clave = 'saludo'; // brujita saludando
 else if (yandere && celos > 0.5 && set.celosa) clave = 'celosa';
 else if (e === 'hablando' && emocion && Date.now() < emocionHasta && set[emocion]) clave = emocion;
 // 04-11: bocas por grupo (cierra<grupo> + abierta<grupo>_N, ver gruposBoca): a veces una frase entera mueve los
 // labios con uno (yandere: ojos de corazón al hablar feliz; tsundere: brazos cruzados / apuntando; brujita y bruja)
 if (e === 'hablando' && clave !== 'celosa') {
 // (06-11 _antes_disfraces_nuevos: playa/invierno/pijama/uniforme: su hablando_1 es el mismo dibujo con la boca
 // cerrada, así que TODA frase "hablando" mueve los labios con cierrahabla + abiertahabla_1/mediahabla_1)
 const g = grupoDeFrase(set, clave, clave === 'hablando' ? (delDisfraz && DISFRAZ_NOMBRES_D.includes(dzActiva) ? 1 : 0.45) : 0.6);
 if (g) return bocaDeGrupo(g, ahora);
 }
 // otra pose para hablar (explicando.png): a veces una frase entera con ella, sin mover los labios
 if (e === 'hablando' && clave === 'hablando' && set.explicando) {
 if (pBoca.frase !== frase.hasta) { pBoca.frase = frase.hasta; pBoca.explica = Math.random() < 0.3; }
 if (pBoca.explica) return { u: set.explicando[0], rapido: false };
 }
 // abierta_N.png (tsundere): bocas abiertas de la pose de cierra_1; esas frases mueven los labios, las demás
 // usan una pose de hablando_N
 let labios = !!set.cierra && (clave === 'hablando' || (clave === 'celosa' && !delDisfraz));
 if (labios && clave === 'hablando' && set.abierta) {
 if (pBoca.fraseL !== frase.hasta) { pBoca.fraseL = frase.hasta; pBoca.labios = !set.hablando || Math.random() < 0.5; }
 labios = pBoca.labios;
 }
 // 04-11: disfraz con pares de bocas (padoru): un par por frase; boca abierta/media y cerrada del MISMO dibujo
 if (e === 'hablando' && labios && delDisfraz && paresBoca.length && clave === 'hablando') {
 if (pBoca.parF !== frase.hasta || !pBoca.par) { pBoca.parF = frase.hasta; pBoca.par = elegir(paresBoca, pBoca.par); pBoca.u = ''; }
 const par = pBoca.par;
 let abrir;
 if (Date.now() - vocalVista < 400) abrir = !!vocal;
 else {
 if (ahora > pBoca.hasta) { pBoca.abierta = !pBoca.abierta; pBoca.hasta = ahora + (pBoca.abierta ? 0.13 : 0.08) + Math.random() * 0.14; pBoca.u = ''; }
 abrir = pBoca.abierta;
 }
 if (!abrir) return { u: par.c, rapido: true };
 if (!pBoca.u || ahora > pBoca.cambio || !par.a.includes(pBoca.u)) { pBoca.u = elegir(par.a, pBoca.u); pBoca.cambio = ahora + 0.25 + Math.random() * 0.3; }
 return { u: pBoca.u, rapido: true };
 }
 if (e === 'hablando' && labios) {
 // labios: la misma pose con distintas bocas (sin fundido, para que no parpadee)
 // 05-11: media_N (boca a medias del mismo dibujo que cierra_1) se suma a las abiertas
 const abiertas = (clave === 'hablando' && set.abierta && [...set.abierta, ...(set.media || [])]) || set[clave] || set.hablando;
 let abrir;
 if (Date.now() - vocalVista < 400) abrir = !!vocal;
 else {
 if (ahora > pBoca.hasta) { pBoca.abierta = !pBoca.abierta; pBoca.hasta = ahora + (pBoca.abierta ? 0.13 : 0.08) + Math.random() * 0.14; pBoca.u = ''; }
 abrir = pBoca.abierta;
 }
 if (!abrir) return { u: set.cierra[clave === 'celosa' && set.cierra.length > 1 ? 1 : 0], rapido: true };
 if (!pBoca.u || ahora > pBoca.cambio) { pBoca.u = elegir(abiertas, pBoca.u); pBoca.cambio = ahora + 0.25 + Math.random() * 0.3; }
 return { u: pBoca.u, rapido: true };
 }
 // celosa sin hablar: la sonrisa cerrada "inquietante" (cierra_2) o mirando de reojo (acecho.png)
 if (clave === 'celosa' && e !== 'hablando' && !delDisfraz) {
 const quietas = [...(set.cierra && set.cierra.length > 1 ? [set.cierra[1]] : []), ...(set.acecho || [])];
 if (quietas.length) {
 if (yClave !== 'celosa_quieta') { yClave = 'celosa_quieta'; yElegida = elegir(quietas, yElegida); }
 return { u: yElegida, rapido: false };
 }
 }
 // 04-11: en reposo (fase "esperando") la versión de cuerpo entero si existe (tsundere\cuerporeposo_N,
 // cuerposaludo_N, cuerpoentendi_N), como la Claudia normal (00_reposo de cuerpo entero); conversando, los bustos
 const cuerpo = faseActual() === 'esperando' && e !== 'hablando' && set['cuerpo' + clave] ? set['cuerpo' + clave] : null;
 const lista = cuerpo || set[clave];
 if (!lista || !lista.length) { yClave = ''; return null; }
 const k = e === 'hablando' ? clave + frase.hasta : (cuerpo ? 'cuerpo|' : '') + clave; // al hablar, otra pose por frase
 // 20-11 (_antes_padoru_imagen): también si la elegida ya no está en la lista (imágenes recargadas: URL soltada)
 if (k !== yClave || !lista.includes(yElegida)) { yClave = k; yElegida = elegir(lista, yElegida); }
 return { u: yElegida, rapido: false };
}
// ------------------------------------------------------------------ Claudia Malfoid (personaje propio, chibi\claudia\)
// Siempre devuelve una imagen de Claudia (nunca null): si falta la de la expresión, su reposo. Ver DRACONIA_CUERPO.
let dXClave = '', dXElegida = '';
// 05-11 (_antes_imgs_overlord): ALBEDO COQUETA (claudia\coqueta\, tierna, nada sexual). Solo Claudia en personalidad
// normal y sin disfraz (con playa, tsundere o sensei nunca: traen otra ropa/actitud). Variantes al azar (COQUETA_PROB)
// cada vez que elige pose en reposo, saludo, feliz o relajada; y al hablar con emoción feliz/cariñosa (estado_vivo
// "emocion", de expresion.emocion_de) una frase de cada dos (COQUETA_PROB_FELIZ; "carinosa" siempre) va con una coqueta
// quieta (no tienen bocas). Si falta claudia\coqueta\, todo igual que antes.
const COQUETA = {
 reposo: ['reposo_coqueta', 'dama_fatal', 'sonando', 'alas'],
 relajada: ['reposo_coqueta', 'sonando', 'sonrojada', 'alas'],
 saludo: ['saludo_coqueta', 'guino', 'beso'],
 feliz: ['feliz_coqueta', 'corazon', 'beso', 'guino', 'sonrojada'],
};
const COQUETA_PROB = 0.3, COQUETA_PROB_FELIZ = 0.5;
const EMOCION_CARINO = ['feliz', 'carinosa', 'cariñosa'];
const coqF = { f: -1, si: false };
function coquetaDe(est) { // lista de URLs coquetas para ese estado, o null
 if (personaje !== 'claudia' || pjPers !== 'normal' || disfrazPj.claudia) return null;
 const c = oImgs.claudia.coqueta, n = COQUETA[est];
 if (!c || !n) return null;
 const l = n.map(x => c[x]).filter(Boolean);
 return l.length ? l : null;
}
function imagenDraconia(e, ahora) {
 const D = dSet(), B = D.busto, C = D.cuerpo; // 04-11: con su personalidad (si tiene imágenes)
 const reposo = (C.reposo || B.reposo)[0];
 // en reposo (fase esperando) el cuerpo entero; conversando, el busto (no cambia de tamaño entre frases)
 const enReposo = faseActual() === 'esperando';
 let clave = e, lista = null;
 if (e === 'durmiendo') {
 if (dDormir() && dDormir()[1]) return { u: imagenDormida(ahora), rapido: false };
 return { u: (C.sentada || [reposo])[0], rapido: false };
 }
 if (e === 'despertando') {
 if (dDormir() && (dDormir()[9] || dDormir()[10])) return { u: imagenDespertando(ahora), rapido: false };
 lista = C.reposo && C.reposo.length > 2 ? [C.reposo[2]] : [reposo]; // reposo_3: mano tras la cabeza, como estirándose
 }
 else if (e === 'entendi' && temporal && temporal.saludo && C.saludo) { clave = 'saludo'; lista = C.saludo; }
 else if (e === 'hablando' || e === 'cantando') {
 clave = emocion && Date.now() < emocionHasta && B[emocion] ? emocion : 'hablando';
 // 05-11 (_antes_imgs_overlord): Claudia coqueta al hablar feliz/cariñosa (una decisión por frase)
 const emo = emocion && Date.now() < emocionHasta ? emocion : '';
 const coqH = e === 'hablando' && EMOCION_CARINO.includes(emo) ? coquetaDe('feliz') : null;
 // 05-11 (_antes_playa_dormir): si trae bocas feliz-coqueta (cierrafeliz + mediafeliz_1/abiertafeliz_1, manos en la
 // mejilla), TODA frase feliz/cariñosa mueve los labios con ellas (antes la mitad quedaba quieta con una coqueta sin
 // bocas). Las coquetas quietas quedan para reposo, relajada y saludo. Sin esas bocas, como antes.
 const gFeliz = coqH && gruposBoca(B).feliz;
 if (gFeliz && gFeliz.length) { const g = grupoDeFrase(B, 'feliz', 1); if (g) return bocaDeGrupo(g, ahora); }
 if (coqH) {
 if (coqF.f !== frase.hasta) { coqF.f = frase.hasta; coqF.si = emo !== 'feliz' || Math.random() < COQUETA_PROB_FELIZ; }
 if (coqF.si) {
 const k = 'coqueta' + frase.hasta;
 if (k !== dXClave || !coqH.includes(dXElegida)) { dXClave = k; dXElegida = elegir(coqH, dXElegida); }
 return { u: dXElegida, rapido: false };
 }
 }
 // 04-11: bocas (cierracadera + abiertacadera_1/mediacadera_1, cierravarita + abiertavarita_1): la mitad de las
 // frases mueve los labios con uno de esos dibujos; las demás, una pose de hablando_N por frase
 // (06-11 _antes_disfraces_nuevos: con un disfraz puesto su hablando_1 es la boca cerrada del mismo dibujo: toda
 // frase "hablando" mueve los labios)
 const conDisfraz = OTROS_PJ.includes(personaje) ? !!disfrazPj[personaje] : DISFRACES_DRACONIA.includes(drPers);
 if (e === 'hablando') { const g = grupoDeFrase(B, clave, conDisfraz && clave === 'hablando' ? 1 : 0.5); if (g) return bocaDeGrupo(g, ahora); }
 lista = B[clave] || C[clave];
 }
 // 04-11: paseando, da pasos (caminando_1/2 miran a la derecha; a la izquierda la chibi se espeja como siempre)
 else if (e === 'reposo' && (modo === 'caminando' || paseoV.pasos()) && C.caminando && C.caminando.length) {
 return { u: C.caminando[Math.floor(ahora / 0.3) % C.caminando.length], rapido: true };
 }
 else if (e === 'reposo') lista = C.reposo || B.reposo;
 else if (e === 'sentada') lista = C.sentada;
 else lista = enReposo ? (C[e] || B[e]) : (B[e] || C[e]);
 if (!lista || !lista.length) lista = [reposo];
 const k = e === 'hablando' ? clave + frase.hasta : e + '|' + clave; // al hablar, otra pose por frase
 // 05-11 (_antes_imgs_overlord): Claudia coqueta como variante al azar (reposo, saludo, feliz, relajada)
 const coq = e === 'hablando' ? null : coquetaDe(clave === 'saludo' ? 'saludo' : e);
 const ext = e === 'reposo' ? extrasDe('claudia') : []; // 06-11 (_antes_disfraces_nuevos): extras de Claudia
 if (k !== dXClave || !(lista.includes(dXElegida) || (coq && coq.includes(dXElegida)) || ext.includes(dXElegida))) {
 dXClave = k;
 if (coq && Math.random() < COQUETA_PROB) dXElegida = elegir(coq, dXElegida);
 else if (ext.length && Math.random() < EXTRAS_PROB) dXElegida = elegir(ext, dXElegida);
 // reposo: casi siempre el de pie de siempre y a veces reposo_2/reposo_3 (como las variantes de Claudia)
 else dXElegida = e === 'reposo' && lista.length > 1 ? (Math.random() < 0.35 ? elegir(lista.slice(1), dXElegida) : lista[0]) : elegir(lista, dXElegida);
 }
 return { u: dXElegida, rapido: false };
}
function actualizarYandere(ahora, dt, e) {
 const celosaDeVerdad = Date.now() < celosaHasta;
 const meta = celosaDeVerdad ? 1 : oyendo() ? 0.6 : 0; // habla con otro: "¿con quién hablas, eh~?"
 celos += (meta - celos) * Math.min(1, dt * (meta > celos ? 5 : 1.6));
 if (celos < 0.01) celos = 0;
 const pulso = 0.5 + 0.5 * Math.sin(ahora * (2.4 + 3 * celos));
 aura.style.opacity = (0.5 + 0.3 * pulso + 0.2 * celos).toFixed(2);
 aura.style.transform = 'scale(' + (0.95 + 0.07 * pulso + 0.06 * celos).toFixed(3) + ')';
 aura.style.setProperty('--celos', celos.toFixed(2));
 ojos.style.opacity = (celos * 0.92).toFixed(2);
 ojos.style.visibility = celos > 0.01 ? 'visible' : 'hidden';
 // corazones que suben por los lados
 const cx = baseW / 2, piso = baseH - 6, tam = Math.round(S * 0.13);
 for (const c of listaCorazones) {
 if (tam !== tamCorazon) c.s.style.width = c.s.style.height = tam + 'px';
 const u = ((ahora / c.periodo) + c.fase) % 1;
 const ver = c.celoso >= 1 ? celos : c.celoso > 0 ? 0.6 + 0.4 * celos : 1 - 0.5 * celos;
 const x = cx + c.lado * S * (0.3 + 0.08 * Math.sin(u * 6.3 + c.fase * 9)) - tam / 2 + (c.celoso >= 1 ? (Math.random() - 0.5) * 2 * celos : 0);
 const y = piso - S * (0.2 + 0.72 * u) - tam / 2;
 c.s.style.opacity = (Math.sin(u * Math.PI) * ver * 0.95).toFixed(2);
 c.s.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px) scale(${(0.55 + 0.6 * Math.sin(u * Math.PI / 2)).toFixed(2)}) rotate(${(12 * Math.sin(u * 5 + c.fase * 7)).toFixed(0)}deg)`;
 }
 tamCorazon = tam;
 return celosaDeVerdad && celos > 0.5 ? (Math.random() - 0.5) * 2.4 * celos : 0; // temblor suave de celos
}

// ------------------------------------------------------------------ 11-11 (_antes_mascotas): mascotas de Claudia (mascotas.js)
// A veces (estado_vivo "mascotas") llega una mascota chica junto a la chibi y se va sola; clic en ella = reacción +
// frase de Claudia (mascotas.py). Aquí solo lo que mascotas.js necesita saber de la chibi y los dos gestos.
function gestoMascota(acaricia) { // la chibi la mira (sorpresa/feliz) o la "acaricia" (relajada/feliz)
 if (!libreMascota()) return;
 const ahora = performance.now() / 1000;
 const c = (acaricia ? ['relajada', 'feliz', 'entendi'] : ['feliz', 'sorpresa', 'entendi']).find(k => hayCara(k));
 if (c) temporal = { nombre: c, hasta: ahora + (acaricia ? 2.6 : 1.8), mascota: true };
 if (acaricia) saltar(1, 0.05); else pop = 1;
}
function libreMascota() { // nada que la ocupe: ni hablar, pensar, cantar, música ni arrastre
 return !transicion && faseActual() === 'esperando' && !musicaActiva && !musicaSuena && !agarrando
 && !(forzada && Date.now() / 1000 < forzada.hasta) && (modo === 'parada' || modo === 'caminando' || modo === 'arriba')
 && !paseoV.activo() && !partidaLol // 12-11 (_antes_ventanas): de paseo por las ventanas, sin mascota (ni en la partida de LoL)
 && !activ.ocupada() // 12-11 (_antes_vidachibi): leyendo, dibujando, tecleando, pausa activa
 && !juegosC.activo(); // 12-11 (revisión final): jugando con Claudia o "¡Volviste!": no llega la mascota
} // 12-11 (_antes_mascotas_arriba): + 'arriba' (el usuario la deja casi siempre en la esquina y así nunca salían)
const mascotas = crearMascotas({ J: JD, log, escena,
 medidas: () => ({ S, baseW, baseH, win }),
 personaje: () => personaje,
 libre: libreMascota,
 puedeSalir: () => !dormida && !nocheSiesta && confirmar <= performance.now() / 1000,
 dormida: () => dormida || nocheSiesta,
 caminando: () => modo === 'caminando',
 direccion: () => direccion,
 // se va si canta, baila, suena música, la arrastran o cae (hablar o pensar: se queda quietita; 12-11: arriba ya no la echa)
 ahuyenta: () => faseActual() === 'cantando' || musicaActiva || musicaSuena || !!(agarrando && agarrando.movido) || modo === 'agarrada'
 || modo === 'cayendo' || !!transicion || (forzada && Date.now() / 1000 < forzada.hasta) || paseoV.enAlto() || partidaLol,
 mirar: () => gestoMascota(false),
 acariciar: () => gestoMascota(true) });
window.mascotasChibi = mascotas; // pruebas (pruebas\mascotas\simular.mjs) y consola
// 25-11 (_antes_fondos): fondo detrás de la chibi (main.js manda la orden "fondo"; aquí además nada jugando ni en la
// partida de LoL)
const fondoC = crearFondo({ J: JD, log, escena, medidas: () => ({ S, baseW, baseH }),
 bloqueo: () => (partidaLol ? 'partida de LoL' : jugandoAhora ? 'jugando' : '') });
window.fondoChibi = fondoC;

// ------------------------------------------------------------------ 12-11 (_antes_ventanas): paseo por las ventanas
// (ventanas_paseo.js). Sale solo si NADA la ocupa y está parada en el suelo de la 2.ª pantalla (main.js manda la lista
// de ventanas de SU pantalla y nunca de la principal; Claudia manda "pausa" jugando, transmitiendo, concentración o espera).
function libreVentanas() {
 return !transicion && faseActual() === 'esperando' && modo === 'parada' && !quieta && !dormida && !nocheSiesta && !nocheCfg
 && !musicaActiva && !musicaSuena && !agarrando && !salto && !temporal && !sentadaManual && !oyendo() && !arriba
 && !(forzada && Date.now() / 1000 < forzada.hasta) && confirmar <= performance.now() / 1000 && !duoActivo
 && !juegosC.activo() // 12-11: jugando con Claudia o saludando (juegos_chibi.js)
 && !activ.ocupada(); // 12-11 (_antes_vidachibi): leyendo, dibujando, tecleando, pausa activa
}
function carpetasVentanas() { // dónde buscar sus poses: ropa (disfraz) > personalidad > su normal
 const base = personaje === 'claudia' ? ['', 'claudia/'] : [personaje + '/'];
 let ropa = '', pers = '';
 if (personaje === 'claudia') {
 ropa = dzActiva || '';
 if (personalidad !== 'normal' && personalidad !== 'claudia') pers = personalidad === 'brujita' ? 'halloween/brujita' : personalidad;
 } else if (personaje === 'claudia') {
 if (DISFRACES_DRACONIA.includes(drPers)) ropa = drPers; else if (drPers !== 'normal') pers = drPers;
 } else {
 ropa = disfrazPj[personaje] || '';
 if (pjPers !== 'normal') pers = pjPers;
 }
 return { ropa: ropa ? base.map(b => b + ropa + '/') : [], pers: pers ? base.map(b => b + pers + '/') : [], base };
}
const paseoV = crearPaseoVentanas({ J: JD, log,
 medidas: () => ({ S, baseW, baseH, win }),
 modo: () => modo,
 ponerModo: m => { modo = m; vx = vy = 0; salto = null; },
 mover: (x, y) => mover(x, y),
 caminarA: x => { destinoX = x; direccion = x >= win.x ? 1 : -1; modo = 'caminando'; },
 cancelarIr: () => { if (modo === 'caminando') { modo = 'parada'; J.guardar({ x: Math.round(win.x), y: Math.round(win.y), modo: 'parada' }); } },
 caer: (vx0, vy0) => { modo = 'cayendo'; vx = vx0 || 0; vy = vy0 || 0; salto = null; },
 libre: libreVentanas,
 ocupada: () => faseActual() !== 'esperando' || quieta || dormida || nocheSiesta || !!transicion || !!arriba
 || (forzada && Date.now() / 1000 < forzada.hasta) || confirmar > performance.now() / 1000,
 mascota: () => mascotas.hay(),
 carpetas: carpetasVentanas,
 haySentada: () => !!urls.sentada || personaje !== 'claudia',
 hayCara: k => hayCara(k),
 temporal: () => !!(temporal && performance.now() / 1000 < temporal.hasta),
 aplastar: v => { aplastar = Math.max(aplastar, v); },
 sentadaPiso: () => !sentadaManual && performance.now() / 1000 - reposoDesde > sentarseTras,
 levantarse: () => levantarse() });
window.paseoVentanas = paseoV; // pruebas y consola
// 12-11 (_antes_juegos_volviste): juegos con Claudia y "¡Volviste!" (juegos_chibi.js; imágenes juegos|emociones|saludo)
const juegosC = crearJuegosChibi({ J: JD, log, carpetas: carpetasVentanas, hayCara: k => hayCara(k),
 saltar: () => saltar(1, 0.1), dormida: () => dormida });
window.juegosChibi = juegosC; // pruebas y consola
// 24-11 (_antes_lalapipi): meme "La La La Pi Pi Pi" (lalapipi_chibi.js; cuadros chibi\lalapipi\ o, de reemplazo, cantando\)
const lalaC = crearLalapipi({ J: JD, log });
window.lalapipiChibi = lalaC; // pruebas y consola
const lalaT = crearLalapipi({ J: JD, log, pj: 'claudia' }); // 25-11 tarde (_antes_lalapipi_teto): la versión de Claudia
const lalaQ = crearLalapipi({ J: JD, log, pj: 'cuatro' }); // 25-11 noche (_antes_lalapipi_4): las 4 (2x2)
window.lalapipiCuatro = lalaQ;
window.lalapipiTeto = lalaT;
// 25-11 (_antes_maitake): Maitake maitake guru guru guru (maitake_chibi.js; hongos chibi\maitake\ o dibujados en SVG)
const mtk = crearMaitake({ J: JD, log, escena, antesDe: $('sombra2'), despuesDe: cuerpo });
window.maitakeChibi = mtk; // pruebas y consola
// 26-11 (_antes_memes): memes nuevos con motor común (meme_chibi.js; cuadros chibi\memes\<meme>\<pj>\, efectos por
// código). Sola, el rayo sale hacia el lado de la pantalla con más espacio.
// 28-11 (_antes_beam_ropa): el beam con la ropa que se ve (disfraz/personalidad, como las miradas: ropaMirada); solo
// para el personaje que está en pantalla (la Claudia del dúo canta con su ropa de siempre). Sin esa carpeta: la normal.
const memesC = crearMemes({ J: JD, log, escena, antesDe: $('sombra2'), despuesDe: cuerpo,
 direccion: () => (win.x + baseW / 2 > win.area.x + win.area.width / 2 ? -1 : 1),
 ropa: pj => (pj === personaje ? ropaMirada() : '') });
window.memesChibi = memesC; // pruebas y consola
// 27-11 (_antes_instrumentos): partes instrumentales de las canciones (instrumentos_chibi.js; chibi\instrumentos\<pj>\<inst>\)
const instrC = crearInstrumentos({ J: JD, log });
window.instrumentosChibi = instrC; // pruebas y consola
// 12-11 (_antes_vidachibi): pausa activa (vida_chibi.py), vida propia (lee, dibuja, canta sola...) y teclea contigo
// (teclea_contigo.py). Ver actividades.js. libre = nada la ocupa (para la vida propia); libreTeclado = un poco menos
// estricto (con música también teclea; "descansa" deja ganar a la música).
function libreActividad() {
 return !transicion && faseActual() === 'esperando' && (modo === 'parada' || modo === 'arriba') && !dormida && !nocheSiesta
 && !nocheCfg && !musicaActiva && !musicaSuena && !agarrando && !oyendo() && !aburrida && !duoActivo && !partidaLol
 && !(forzada && Date.now() / 1000 < forzada.hasta) && confirmar <= performance.now() / 1000
 && !paseoV.activo() && !mascotas.hay() && !juegosC.activo();
}
const activ = crearActividades({ J: JD, log,
 personaje: () => personaje,
 cuerpo: () => cuerpo,
 libre: libreActividad,
 libreTeclado: () => !transicion && faseActual() === 'esperando' && (modo === 'parada' || modo === 'arriba') && !dormida
 && !nocheSiesta && !agarrando && !duoActivo && !partidaLol && !paseoV.activo() && !juegosC.activo()
 && !(forzada && Date.now() / 1000 < forzada.hasta) && confirmar <= performance.now() / 1000,
 musica: () => musicaSuena && cantaMusicaOn,
 saltar: (n, alto) => saltar(n, alto),
 pop: () => { pop = 1; } });
window.actividadesChibi = activ; // pruebas y consola
// 26-11 (_antes_viva): Claudia más viva (claude_viva.js): mira el mouse y parpadea en reposo, se asoma, se marea si agitas
// el mouse encima, se despide con la mano y headbang con rock. vivaCtx = lo que el módulo necesita saber de la chibi.
const viva = crearClaudeViva({ J: JD, log, juegos: juegosC,
 saltar: (n, alto) => saltar(n, alto),
 // 26-11 (_antes_mareo_skins): devuelve si la puso (el mareo prueba "duda" y luego "error" de la ropa que se ve)
 temporal: (nombre, s) => { if (!hayCara(nombre)) return false; temporal = { nombre, hasta: performance.now() / 1000 + s }; return true; },
 // despedida con disfraz/personalidad sin su 10 (chao): su propio saludo (como al cambiar de personalidad)
 saludoRopa: s => { temporal = { nombre: 'entendi', hasta: performance.now() / 1000 + s, saludo: true }; saltar(1, 0.08); return true; } });
window.claudeViva = viva; // pruebas y consola
// 14-12 (_antes_femme_avatar): Claudia con avatar de VIDEO (femme_video.js): WebM del juego (avatar3d\claudia\,
// animaciones.json). Solo se ve con Claudia puesta; el resto de los personajes sigue con su figura PNG como siempre.
const femmeVideo = crearFemmeVideo({ J: JD, log });
window.femmeVideo = femmeVideo; // pruebas y consola
// 26-11 (_antes_mareo_skins): ropa que se ve ahora, para elegir chibi\memes\miradas\<pj>\<ropa>\ ('' = la de siempre).
// Mismo orden que imagenPersonalidad / dSet: disfraz > personalidad > su normal. Claudia: con disfraz no se cargan las
// caras de personalidad (salvo la brujita, que es halloween\brujita\); nombres = carpeta de chibi (halloween, padoru,
// playa, mayordoma...). Claudia: drPers (sus disfraces también van ahí). Claudia/Claudia/Claudia/Claude: su disfraz
// si trae reposo, si no su personalidad activa si trae imágenes.
function ropaMirada() {
 if (personaje === 'claudia') {
 const set = pImgs[personalidad] || (dzActiva ? pImgs.disfraz : null);
 if (set && set !== pImgs.disfraz && personalidad !== 'normal') return personalidad;
 return dzActiva || (personalidad !== 'normal' && pImgs[personalidad] ? personalidad : '');
 }
 if (personaje === 'claudia') return drPers === 'normal' ? '' : drPers;
 const o = oImgs[personaje];
 if (!o) return '';
 const dz = disfrazPj[personaje], pd = dz && o.disfraces && o.disfraces[dz];
 if (pd && (pd.cuerpo.reposo || pd.busto.reposo)) return dz;
 const pp = pjPers !== 'normal' && persPjActivas(personaje).includes(pjPers) && o.pers && o.pers[pjPers];
 return pp && (Object.keys(pp.busto).length || Object.keys(pp.cuerpo).length) ? pjPers : '';
}
function repososRopa() { // los reposos de la ropa que se ve (ahí también parpadea)
 if (personaje !== 'claudia') return [];
 const set = pImgs[personalidad] || (dzActiva ? pImgs.disfraz : null);
 return set ? [...(set.cuerporeposo || []), ...(set.reposo || [])] : [];
}
function ropaDeSiempre() { // personaje con su ropa y personalidad normales (las miradas son así)
 if (personaje === 'claudia') return personalidad === 'normal' && !dzActiva && !yandere;
 if (personaje === 'claudia') return drPers === 'normal';
 return pjPers === 'normal' && !disfrazPj[personaje];
}
function reposoBase() { // el reposo "de pie de siempre" (las demás poses no parpadean)
 if (!draconiaActiva()) return urls.reposo;
 const D = dSet();
 return ((D.cuerpo && D.cuerpo.reposo) || (D.busto && D.busto.reposo) || [])[0];
}
function vivaCtx(e) {
 const f = faseActual();
 // 26-11 (_antes_mareo_skins): ya no exige ropaDeSiempre(): miku_viva usa el set de ESA ropa (ropa) y, si no hay, nada
 return { pj: personaje, ropa: ropaMirada(), fase: e || f, jugando: jugandoAhora || fpsJuego > 0, dormida: dormida || nocheSiesta,
 libre: f === 'esperando' && (e === undefined || e === 'reposo') && modo === 'parada' && !transicion && !agarrando
 && !salto && !paseoV.activo() && !juegosC.activo() && !activ.anda() && !partidaLol && !duoActivo && !oyendo()
 && !(forzada && Date.now() / 1000 < forzada.hasta),
 base: reposoBase(), bases: repososRopa(),
 centro: { x: win.x + baseW / 2, y: win.y + baseH - 6 - S * 0.68 }, radio: S * 0.45 };
}
window.addEventListener('mousemove', e => { try { viva.moverMouse(e.screenX, e.screenY); } catch (er) { } });

// ------------------------------------------------------------------ bucle (12 cuadros en reposo, 24 al moverse)
let ultimo = performance.now() / 1000, calmaDesde = 0, exPedido = 0, vxVent = 0, xAnt = null;
function bucle() {
 const ahora = performance.now() / 1000, dt = Math.min(0.1, ahora - ultimo);
 ultimo = ahora;
 const f = faseActual();
 // (29-10: cantando con la música tampoco se sienta: sigue a chibi_fps_reposo, no a la de sentada)
 if (f !== 'esperando' || modo !== 'parada' || salto || temporal || agarrando || confirmar > ahora || musicaActiva) {
 if (ahora - reposoDesde > sentarseTras) sentarseTras = 120 + Math.random() * 90; // se levantó: otra espera
 reposoDesde = ahora; if (f !== 'esperando' || agarrando) sentadaManual = false;
 }
 if (!transicion) pensar(ahora, dt, f);
 if (xAnt !== null && dt > 0) vxVent += ((win.x - xAnt) / dt - vxVent) * Math.min(1, dt * 10);
 xAnt = win.x;
 pintar(ahora, dt, f);
 try { mascotas.tick(ahora, dt); } catch (e) { if (!bucle.errMascota) { bucle.errMascota = 1; log('mascotas: ' + e); } } // 11-11
 if (!partidaLol) try { paseoV.tick(ahora); } catch (e) { if (!bucle.errVentanas) { bucle.errVentanas = 1; log('ventanas: ' + e); } } // 12-11
 try { activ.tick(ahora); } catch (e) { if (!bucle.errActiv) { bucle.errActiv = 1; log('actividades: ' + e); } } // 12-11 (_antes_vidachibi)
 try { viva.tick(ahora, vivaCtx(exprAnt)); } catch (e) { if (!bucle.errViva) { bucle.errViva = 1; log('viva: ' + e); } } // 26-11 (_antes_viva)
 // (12-11: sentada quieta en el borde de una ventana cuenta como en reposo: no sube los cuadros por segundo)
 const movida = (modo !== 'parada' && modo !== 'arriba' && !(modo === 'ventana' && paseoV.quieto())) || salto || transicion || agarrando || Math.abs(inclin) > 1;
 if (movida) calmaDesde = ahora;
 // dúo: espacio para Claudia al lado (duoEx); al arrastrar o caer, el extra de siempre (11-11: + la mascota al lado)
 const exMeta = Math.max(duoEx, memeEx, mtk.ex(S), mascotas.ex(), movida || ahora - calmaDesde < 0.8 ? Math.round(baseH * 0.35) : 0);
 if (exMeta !== exPedido) { exPedido = exMeta; J.expandir(exMeta); }
 const activo = movida || f !== 'esperando' || oyendo() || aplastar > 0 || pop > 0;
 // optimización 4: sentada en reposo (solo respira) va más lento ("chibi_fps_sentada", 6); el modo juego pone tope
 let fpsAhora = activo ? FPS_ACTIVO : (FPS_SENTADA && urls.sentada && confirmar <= ahora && !temporal
 && (sentadaManual || ahora - reposoDesde > sentarseTras) ? FPS_SENTADA : FPS_REPOSO);
 if (mascotas.anda()) fpsAhora = Math.max(fpsAhora, FPS_REPOSO); // 11-11: la mascota camina o juega: sin tirones
 if (activ.anda()) fpsAhora = Math.max(fpsAhora, FPS_REPOSO); // 12-11: teclea, dibuja o se estira: sin tirones
 if (viva.anda()) fpsAhora = Math.max(fpsAhora, FPS_ACTIVO); // 26-11: parpadeo/mareo/asomarse (dura < 3 s)
 if (musicaActiva && ritmoVivo()) fpsAhora = Math.max(fpsAhora, FPS_BAILE); // 11-11: bailando al compás, más parejo
 if (lalaC.activo()) fpsAhora = Math.max(fpsAhora, lalaC.fps() + 4); // 24-11: La La La Pi Pi Pi (~20 cuadros/s)
 if (lalaT.activo()) fpsAhora = Math.max(fpsAhora, lalaT.fps() + 4); // 25-11 tarde: Claudia (sola o dúo)
 if (lalaQ.activo()) fpsAhora = Math.max(fpsAhora, lalaQ.fps() + 4); // 25-11 noche: las 4
 if (mtk.activo()) fpsAhora = Math.max(fpsAhora, 30); // 25-11 (_antes_maitake): giro parejo
 if (memesC.activo()) fpsAhora = Math.max(fpsAhora, 30); // 26-11 (_antes_memes): rayo y cuadros parejos
 if (fpsJuego && !agarrando && !transicion) fpsAhora = Math.min(fpsAhora, fpsJuego);
 // modo espera (25-10): durmiendo va a "chibi_fps_espera" (4); al arrastrarla o despertar, lo normal
 if ((dormida || nocheSiesta) && f === 'esperando' && !movida && FPS_ESPERA) fpsAhora = Math.min(fpsAhora, FPS_ESPERA);
 setTimeout(bucle, 1000 / fpsAhora);
}

// ------------------------------------------------------------------ mouse: arrastrar, menú, clics
let agarrando = null, ignorando = false;
function opaco(px, py) {
 // 14-12 (_antes_clic_femme_20261214): con Claudia el canvas PNG está oculto y su figura es el <video> de femme_video.js:
 // el clic cuenta si cae sobre el video visible (así sirve el clic derecho / agarrarla / el menú).
 if (document.body.classList.contains('claudia-video')) {
 const fv = document.querySelector('#femme_video video.vi') || document.querySelector('#femme_video');
 if (!fv) return true;
 const q = fv.getBoundingClientRect();
 return px >= q.left && px <= q.right && py >= q.top && py <= q.bottom;
 }
 const r = img.getBoundingClientRect();
 if (px < r.left || px > r.right || py < r.top || py > r.bottom) return false;
 const m = mascaras.get(img.src);
 if (m === 'todo' || !m) return true;
 let u = (px - r.left) / r.width; if (cuerpo.style.transform.includes('scale(-')) u = 1 - u;
 const i = Math.min(63, Math.floor(u * 64)), j = Math.min(63, Math.floor((py - r.top) / r.height * 64));
 for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) { const ii = i + a, jj = j + b; if (ii >= 0 && ii < 64 && jj >= 0 && jj < 64 && m[jj * 64 + ii] > 20) return true; }
 return false;
}
function ponerIgnorar(si) { if (si !== ignorando) { ignorando = si; J.ignorar(si); } }
// 29-10: clic o agarrarla mientras duerme (modo espera) = Claudia la despierta ('despertar': no se pone a escuchar).
// Anti-rebote 2 s; la animación "despertando" la pone ponerEspera(false) cuando Claudia publica "espera" en falso.
let tocadaDespiertaT = 0;
function tocarDespierta() {
 if (!dormida || Date.now() - tocadaDespiertaT < 2000) return;
 tocadaDespiertaT = Date.now();
 J.aClaudia('despertar');
}
// 29-10 ("_antes_doble_toque"): doble toque (2 clics izquierdos en <= 400 ms, a <= 20 px y sin arrastre entre medio)
// = 'escuchar' (despertar_a_mano: despierta si dormía y se pone a escuchar), dormida o despierta. El 1.er toque
// sigue despertando enseguida; el 2.º manda SOLO 'escuchar'. Se detecta con pointerdown (no dblclick: la captura del
// puntero para arrastrar lo puede tapar).
let toqueAnt = null;
function dobleToque(e) {
 const t = performance.now(), a = toqueAnt;
 if (a && t - a.t <= 400 && Math.hypot(e.screenX - a.x, e.screenY - a.y) <= 20) {
 toqueAnt = null; tocadaDespiertaT = Date.now(); // un 3.er toque empieza de cero; sin 'despertar' extra
 J.aClaudia('escuchar');
 return true;
 }
 toqueAnt = { t, x: e.screenX, y: e.screenY };
 return false;
}
// 30-11 (_antes_gancho_mouse): misma decisión para el mousemove normal (atrapando) y para 'raton_sobre' (main.js
// sondea el puntero mientras la ventana deja pasar el mouse; antes llegaba por el "forward", que trababa el mouse del PC)
function revisarRaton(x, y) {
 if (agarrando || menu.style.display === 'block') { ponerIgnorar(false); return; }
 ponerIgnorar(!opaco(x, y) && !mascotas.encima(x, y)); // 11-11: + la mascota
}
window.addEventListener('mousemove', e => revisarRaton(e.clientX, e.clientY));
if (J.alRatonSobre) J.alRatonSobre(d => {
 if (!d) return;
 ignorando = true; // main.js solo avisa mientras la ventana ignora (p. ej. tras recargar la página)
 try { viva.moverMouse(d.sx, d.sy); } catch (er) { } // el mareo también lo usaba
 revisarRaton(d.x, d.y);
});
window.addEventListener('mouseleave', () => { if (!agarrando && menu.style.display !== 'block') ponerIgnorar(true); });
document.addEventListener('pointerdown', e => {
 if (e.button !== 0) return;
 if (menu.contains(e.target)) return;
 cerrarMenu();
 // 11-11 (_antes_mascotas): clic sobre la mascota (no sobre Claudia, que va delante) = la mascota reacciona
 if (!transicion && !opaco(e.clientX, e.clientY) && mascotas.clic(e.clientX, e.clientY)) return;
 if (transicion || !opaco(e.clientX, e.clientY)) return;
 if (!dobleToque(e)) tocarDespierta(); // 29-10: 1 toque dormida la despierta; 2 toques = escuchar
 document.body.setPointerCapture(e.pointerId);
 agarrando = { dx: e.screenX - win.x, dy: e.screenY - win.y, x0: e.screenX, y0: e.screenY, movido: false, hist: [],
 zona: zonaEnPunto(e.clientX, e.clientY), libre: puedeReaccionar() }; // 11-11: dónde la tocaron (toques)
});
document.addEventListener('pointermove', e => {
 if (!agarrando) return;
 if (!agarrando.movido && Math.hypot(e.screenX - agarrando.x0, e.screenY - agarrando.y0) > 5) { agarrando.movido = true; modo = 'agarrada'; salto = null; descolgar();
 if (agarrando.libre) agarrando.queja = toqueReaccion('arrastre'); } // 11-11: la levantan: se queja
 if (agarrando.queja && temporal === agarrando.queja) agarrando.queja.hasta = Math.max(agarrando.queja.hasta, performance.now() / 1000 + 0.6);
 if (agarrando.movido) {
 const x = e.screenX - agarrando.dx, y = e.screenY - agarrando.dy;
 agarrando.hist.push([performance.now() / 1000, x, y]); if (agarrando.hist.length > 6) agarrando.hist.shift();
 win.x = x; win.y = y; J.mover(Math.round(x), Math.round(y));
 }
});
function soltar() {
 if (!agarrando) return;
 const g = agarrando; agarrando = null;
 if (g.movido) toqueAnt = null; // arrastre: no cuenta para el doble toque
 // clic: saltito feliz (11-11: con "toques_reacciones", la cara según la zona; ver toqueReaccion)
 if (!g.movido) { if (!(g.libre && toqueClic(g.zona))) { temporal = { nombre: 'entendi', hasta: performance.now() / 1000 + 1.2 }; saltar(1, 0.08); } return; }
 if (g.queja) { // 11-11: la sueltan tras quejarse: se acomoda (relajada) al caer
 const c = caraToque('acomoda');
 if (c) temporal = { nombre: c, hasta: performance.now() / 1000 + 2.2, toque: 'acomoda' };
 }
 const h = g.hist;
 if (h.length >= 2) { const [t0, x0, y0] = h[0], [t1, x1, y1] = h[h.length - 1], dt = Math.max(0.016, t1 - t0);
 vx = Math.max(-1500, Math.min(1500, (x1 - x0) / dt)); vy = Math.max(-1500, Math.min(1500, (y1 - y0) / dt)); } else vx = vy = 0;
 nuevoCentro = true;
 soltada();
}
// la soltaron: arriba se queda (28-10); si no, cae al suelo como siempre
function soltada() {
 refrescarVentana().then(() => { const esq = zonaArriba(); if (esq) colgar(esq); else modo = 'cayendo'; });
}
document.addEventListener('pointerup', soltar);
document.addEventListener('lostpointercapture', soltar);

// ------------------------------------------------------------------ 11-11 (_antes_toqueszona): reacciones según DÓNDE la tocan
// config.json "toques_reacciones" (true; false = como antes: todo clic = saltito "entendí"). Sin tokens: solo caras que
// ya existen (feliz, relajada, sorpresa, enojada, duda... de la personalidad/personaje/disfraz; si no hay, la siguiente
// de la lista y al final el "entendí" de siempre) + una frase corta que dice Claudia (aClaudia 'toque_<zona>' -> toques.py,
// con tope para no repetir). Zonas proporcionales al dibujo VISIBLE (cuadro de lo opaco en la máscara 64x64 de la
// imagen): cabeza = el 46 % de arriba; cara = dentro de la cabeza, entre el 20 y el 46 % y cerca del centro de la
// cabeza (± 14 % del alto); cuerpo = el resto. 5 clics en 4 s = enojada. Arrastrarla = se queja y al soltarla se
// acomoda (relajada). Solo despierta y en reposo (fase "esperando"): dormida la despierta como siempre; cantando, con la
// música, hablando o pensando = el saltito de siempre (no interrumpe). El doble toque (escuchar) no dice frase.
let TOQUES = true;
const ZONA_CABEZA = 0.46, ZONA_CARA_DESDE = 0.2, ZONA_CARA_ANCHO = 0.14;
const TOQUE_ENOJO_N = 5, TOQUE_ENOJO_S = 4, TOQUE_VOZ_ESPERA = 0.5;
// cara por zona y estilo (personalidad de Claudia, de Claudia o de Claudia/Claudia): la primera que exista
const CARAS_TOQUE = {
 cabeza: { normal: ['feliz', 'relajada'], kuudere: ['relajada', 'feliz'], tsundere: ['feliz', 'enojada'] },
 cara: { normal: ['avergonzada', 'sonrojada', 'relajada', 'feliz'], tsundere: ['avergonzada', 'enojada', 'sorpresa'],
 kuudere: ['avergonzada', 'sorpresa', 'relajada'], yandere: ['avergonzada', 'feliz'] },
 cuerpo: { normal: ['sorpresa', 'duda'], tsundere: ['enojada', 'sorpresa'], yandere: ['feliz', 'sorpresa'],
 kuudere: ['duda', 'sorpresa'], genki: ['sorpresa', 'feliz'] },
 enojada: { normal: ['enojada', 'error', 'duda'] },
 arrastre: { normal: ['sorpresa', 'enojada', 'duda'], tsundere: ['enojada', 'sorpresa'], yandere: ['feliz', 'sorpresa'] },
 acomoda: { normal: ['relajada', 'feliz'] },
};
let clicsToque = [], vozToque = null;
const cajasMascara = new WeakMap();
function cajaDe(m) { // lo opaco de la máscara: {x0, x1, y0, y1 (0-1), cx = centro de la cabeza}, o null
 if (!m || typeof m !== 'object') return null;
 if (cajasMascara.has(m)) return cajasMascara.get(m);
 let x0 = 64, x1 = -1, y0 = 64, y1 = -1;
 for (let j = 0; j < 64; j++) for (let i = 0; i < 64; i++) if (m[j * 64 + i] > 20) {
 if (i < x0) x0 = i; if (i > x1) x1 = i; if (j < y0) y0 = j; if (j > y1) y1 = j;
 }
 let caja = null;
 if (x1 >= 0) {
 // centro de la cabeza: promedio de las columnas opacas entre el 12 y el 42 % del alto visible (las coletas, parejas)
 let s = 0, n = 0;
 const ja = Math.floor(y0 + 0.12 * (y1 + 1 - y0)), jb = Math.min(63, Math.ceil(y0 + 0.42 * (y1 + 1 - y0)));
 for (let j = ja; j <= jb; j++) for (let i = 0; i < 64; i++) if (m[j * 64 + i] > 20) { s += i + 0.5; n++; }
 caja = { x0: x0 / 64, x1: (x1 + 1) / 64, y0: y0 / 64, y1: (y1 + 1) / 64, cx: n ? s / n / 64 : (x0 + x1 + 1) / 128 };
 }
 cajasMascara.set(m, caja);
 return caja;
}
// u, v: punto dentro del cuadro de la imagen (0-1, ya espejado); w, h: tamaño del cuadro en px. -> cabeza | cara | cuerpo
function zonaToque(m, u, v, w, h) {
 const c = cajaDe(m) || { x0: 0, x1: 1, y0: 0, y1: 1, cx: 0.5 };
 const alto = Math.max(1e-6, c.y1 - c.y0), rel = (v - c.y0) / alto;
 if (rel >= ZONA_CABEZA) return 'cuerpo';
 return rel >= ZONA_CARA_DESDE && Math.abs(u - c.cx) * w <= alto * h * ZONA_CARA_ANCHO ? 'cara' : 'cabeza';
}
function zonaEnPunto(px, py) {
 try {
 const r = img.getBoundingClientRect();
 if (!(r.width > 0 && r.height > 0)) return 'cuerpo';
 let u = (px - r.left) / r.width; if (String(cuerpo.style.transform || '').includes('scale(-')) u = 1 - u;
 return zonaToque(mascaras.get(img.src), u, (py - r.top) / r.height, r.width, r.height);
 } catch (e) { return 'cuerpo'; }
}
function estiloToque() { // personalidad que se ve: Claudia (la suya), Claudia (drPers) o Claudia/Claudia (pjPers)
 return personaje === 'claudia' ? drPers : OTROS_PJ.includes(personaje) ? pjPers : personalidad;
}
function hayCara(k) { // ¿hay imagen de esa cara para lo que se ve ahora? (mismo orden que imagenPersonalidad)
 if (draconiaActiva()) { const D = dSet(); return !!((D.busto[k] && D.busto[k].length) || (D.cuerpo[k] && D.cuerpo[k].length)); }
 const set = pImgs[personalidad] || (dzActiva ? pImgs.disfraz : null);
 if (set && set[k] && set[k].length) return true;
 return !!(ARCHIVOS[k] && urls[k]) || !!(variantes[k] && variantes[k].length);
}
function caraToque(zona) {
 const t = CARAS_TOQUE[zona] || CARAS_TOQUE.cuerpo;
 for (const k of t[estiloToque()] || t.normal) if (hayCara(k)) return k;
 return null;
}
function puedeReaccionar() {
 return TOQUES && !dormida && !transicion && faseActual() === 'esperando' && !musicaActiva
 && !(forzada && Date.now() / 1000 < forzada.hasta) && Date.now() - tocadaDespiertaT > 2500;
}
// pone la cara (si hay) y programa la frase; devuelve el "temporal" puesto o null (sin cara: queda como antes)
function toqueReaccion(zona) {
 const c = caraToque(zona);
 const ahora = performance.now() / 1000;
 temporal = c ? { nombre: c, hasta: ahora + (zona === 'enojada' ? 2.4 : 1.8), toque: zona } : temporal;
 if (zona === 'cabeza') saltar(1, 0.06);
 else if (zona === 'cuerpo') { pop = 1; saltar(1, 0.1); }
 else if (zona === 'cara') pop = 1;
 else if (zona === 'enojada') aplastar = Math.max(aplastar, 0.6);
 programarVozToque(zona);
 return c ? temporal : null;
}
function toqueClic(zona) { // clic sin arrastre: la zona, o enojada si van TOQUE_ENOJO_N clics en TOQUE_ENOJO_S s
 const t = performance.now() / 1000;
 clicsToque = clicsToque.filter(x => t - x < TOQUE_ENOJO_S); clicsToque.push(t);
 if (clicsToque.length >= TOQUE_ENOJO_N) { clicsToque = []; zona = 'enojada'; }
 if (!caraToque(zona)) { programarVozToque(zona); return false; } // sin cara propia: saltito de siempre + frase
 toqueReaccion(zona);
 return true;
}
// la frase la dice Claudia (toques.py, con su tope): se manda medio segundo después, la última zona gana (muchos clics =
// una sola frase); si en medio hubo doble toque (escuchar) o despertar, no se manda
function programarVozToque(zona) {
 if (vozToque) clearTimeout(vozToque.id);
 const t0 = Date.now();
 vozToque = { zona, id: setTimeout(() => {
 const z = vozToque && vozToque.zona; vozToque = null;
 if (z && TOQUES && !dormida && tocadaDespiertaT < t0) J.aClaudia('toque_' + z);
 }, TOQUE_VOZ_ESPERA * 1000) };
}
window.toquesChibi = { zonaToque, cajaDe, caraToque, zonaEnPunto }; // para pruebas\toques_zona\simular.mjs

const TAM_NOMBRES = { chico: 'Chica', mediano: 'Mediana', grande: 'Grande' };
let posMenu = { x: 0, y: 0, items: [] };
function cerrarMenu() { J.menuCerrar(); }
window.addEventListener('contextmenu', async e => {
 e.preventDefault();
 if (!opaco(e.clientX, e.clientY)) return;
 const v = await refrescarVentana();
 leerPersBorrador(v); // 05-11 (_antes_imgs_overlord)
 const soloMiku = personaje !== 'claudia'; // 27-10: opciones que son solo de Claudia
 const otroPj = OTROS_PJ.includes(personaje); // 05-11: Claudia: sin disfraz ni personalidades propias
 const items = [
 // panel ordenado (26-10, "_antes_panel"): gestos y tamaño juntos en un submenú cada uno
 ['Gestos ▸', () => pintarMenu([
 ['Saludar', () => { temporal = { nombre: 'entendi', hasta: performance.now() / 1000 + 1.5, saludo: true }; saltar(2, 0.08); }],
 ['Pasear', () => pasear(true)],
 ['Saltito', () => saltar(3, 0.12)],
 expresion(performance.now() / 1000) === 'sentada' ? ['Levantarse', () => levantarse()] : ['Sentarse', () => { sentadaManual = true; }],
 ['Quedarse quieta', () => { quieta = !quieta; J.guardar({ quieta }); }, quieta],
 ['Cantar con la música', () => ponerCantaMusica(!cantaMusicaOn), cantaMusicaOn], // 29-10
 '-', ['‹ Volver', () => menu.dispatchEvent(new Event('volver'))],
 ], posMenu.x, posMenu.y)],
 ['Tamaño ▸', () => pintarMenu([
 ['Normal (Claudia 3D)', () => salir(true)],
 ['Chibi', () => { }, true],
 '-',
 ...Object.keys(TAM_NOMBRES).map(k => [TAM_NOMBRES[k], () => J.tamano(k), v && v.tamano === k]),
 '-', ['‹ Volver', () => menu.dispatchEvent(new Event('volver'))],
 ], posMenu.x, posMenu.y)],
 '-',
 // 27-10 ("_antes_menu_personaje"): solo lo del personaje puesto; con Claudia no salen el disfraz ni las
 // personalidades de Claudia (elegir una la devolvía a Claudia sin querer)
 // 05-11 (_antes_disfraz_playa): Claudia y Claudia con su propio disfraz (Sin disfraz / Playa); Claudia sin menú
 // 06-11 (_antes_disfraces_nuevos): todos los disfraces de cada personaje (NOMBRE_DISFRAZ)
 ...(otroPj ? (DISFRACES_PJ[personaje] ? [['Disfraz ▸', () => pintarMenu([
 // (11-11 _antes_ropaclima: la marca va en lo ELEGIDO, no en la ropa del clima; 'lluvia' no sale)
 ['Sin disfraz', () => elegirDisfrazPj(''), !disfrazPjGuardado[personaje]],
 ...DISFRACES_PJ[personaje].filter(d => !SOLO_CLIMA.includes(d)).map(d => [NOMBRE_DISFRAZ[d] || d, () => elegirDisfrazPj(d), disfrazPjGuardado[personaje] === d]),
 '-', ['‹ Volver', () => menu.dispatchEvent(new Event('volver'))],
 ], posMenu.x, posMenu.y)]] : []) : soloMiku ? [['Disfraz ▸', () => pintarMenu([
 ['Sin disfraz', () => elegirDisfraz(''), !disfrazGuardado],
 ...Object.keys(DISFRACES).filter(d => !SOLO_CLIMA.includes(d)).map(d => [NOMBRE_DISFRAZ[d] || d, () => elegirDisfraz(d), disfrazGuardado === d]),
 '-', ['‹ Volver', () => menu.dispatchEvent(new Event('volver'))],
 ], posMenu.x, posMenu.y)]] : [['Disfraz ▸', () => pintarMenu([ // Claudia: los de DISFRACES_DRACONIA
 ['Sin disfraz', () => elegirDisfraz(''), !DISFRACES_DRACONIA.includes(disfrazGuardado)],
 ...DISFRACES_DRACONIA.filter(d => !SOLO_CLIMA.includes(d)).map(d => [NOMBRE_DISFRAZ[d] || d, () => elegirDisfraz(d), disfrazGuardado === d]),
 '-', ['‹ Volver', () => menu.dispatchEvent(new Event('volver'))],
 ], posMenu.x, posMenu.y)]]),
 // Personaje (26-10): quién es; Idioma (27-10): en qué idioma habla el personaje puesto (Claudia o Claudia; cada una
 // recuerda el suyo); aparte, la personalidad (solo de Claudia)
 ['Personaje ▸', () => pintarMenu([
 ['Claudia', () => J.aClaudia('personaje_claude'), personaje === 'claude' || personaje === 'claudia'],
 '-', ['‹ Volver', () => menu.dispatchEvent(new Event('volver'))],
 ], posMenu.x, posMenu.y)],
 ...(SOLO_ESPANOL.includes(personaje) ? [] : [['Idioma ▸', () => pintarMenu([
 ['Español', () => J.aClaudia('idioma_es'), idiomaActual !== 'ja'],
 ['Japonés (globo con traducción)', () => J.aClaudia('idioma_ja'), idiomaActual === 'ja'],
 '-', ['‹ Volver', () => menu.dispatchEvent(new Event('volver'))],
 ], posMenu.x, posMenu.y)]]),
 // 05-11 (_antes_pers_overlord): Claudia y Claudia con Normal / Tsundere / Sensei (Claudia sin menú)
 // (05-11 _antes_imgs_overlord: sin las personalidades en borrador; sin ninguna, sin el submenú)
 ...(otroPj ? (DISFRACES_PJ[personaje] && persPjActivas(personaje).length ? [['Personalidad ▸', () => pintarMenu([
 ...PERS_PJ_MENU.filter(([k]) => k === 'normal' || persPjActivas(personaje).includes(k)).map(([k, t]) =>
 [t, () => J.aClaudia('personalidad_' + k), pjPers === k]),
 '-', ['‹ Volver', () => menu.dispatchEvent(new Event('volver'))],
 ], posMenu.x, posMenu.y)]] : []) : soloMiku ? [['Personalidad de Claudia ▸', () => pintarMenu([
 ...[['normal', 'Normal'], ['tsundere', 'Tsundere'], ['yandere', 'Yandere'], ['brujita', 'Brujita'], ['sensei', 'Sensei'], ['kuudere', 'Kuudere'], ['genki', 'Genki'], ['mayordoma', 'Mayordoma']].map(([k, t]) =>
 [t, () => J.aClaudia('personalidad_' + k), personalidad === k]),
 '-', ['‹ Volver', () => menu.dispatchEvent(new Event('volver'))],
 ], posMenu.x, posMenu.y)]] : [
 // 04-11 (_antes_draconia_pers): Claudia con sus propias personalidades (mismas órdenes personalidad_<x>:
 // con Claudia puesta Claudia se las pone a ella) + su modo sensei
 ['Personalidad ▸', () => pintarMenu([
 ...[['normal', 'Normal'], ['tsundere', 'Tsundere'], ['yandere', 'Yandere'], ['brujita', 'Brujita'], ['kuudere', 'Kuudere'], ['genki', 'Genki'], ['mayordoma', 'Mayordoma']].map(([k, t]) =>
 [t, () => J.aClaudia('personalidad_' + k), !senseiActivo && drPers === k]),
 '-', ['‹ Volver', () => menu.dispatchEvent(new Event('volver'))],
 ], posMenu.x, posMenu.y)],
 ['Modo sensei', () => J.aClaudia(senseiActivo ? 'sensei_no' : 'sensei_si'), senseiActivo]]), // 30-10: Claudia sensei
 ['Pantalla de Claudia ▸', () => pintarMenu([
 ['Pantalla 1', () => J.pantalla('1'), v && v.modoPantalla === '1'],
 ['Pantalla 2', () => J.pantalla('2'), v && v.modoPantalla === '2'],
 ['Ambas pantallas', () => J.pantalla('ambas'), v && v.modoPantalla === 'ambas'],
 '-', ['‹ Volver', () => menu.dispatchEvent(new Event('volver'))],
 ], posMenu.x, posMenu.y)],
 '-',
 ['Escuchar ahora', () => J.aClaudia('escuchar')],
 ['Escribirle a Claudia…', () => J.escribir && J.escribir()], // 26-10: cuadro de texto (Ctrl+Alt+K)
 ['Historial de la conversación', () => J.aClaudia('historial')], // 11-11: recuadro de historial (historial.html)
 ['Calendario', () => J.aClaudia('calendario')], // 19-11: calendario del PC (calendario.html, semana.py)
 // 27-11 (_antes_menu_luces): luces de la pieza, las mismas acciones 'luzp_*' de la app del celular
 ['Luces ▸', () => menuLuces()],
 dormida ? ['Despertar (escuchar)', () => J.aClaudia('escuchar')] : ['Modo espera ahora', () => J.aClaudia('espera')], // 25-10
 ['Ajustes de Claudia…', () => J.aClaudia('menu')],
 ['Reiniciar Claudia', () => J.aClaudia('reiniciar_avatar')],
 '-',
 ['Ocultar Claudia', () => J.ocultar()],
 ['Apagar todo (Claudia y Claudia)', () => J.aClaudia('apagar')],
 ];
 posMenu = { x: e.clientX, y: e.clientY, items };
 pintarMenu(items, e.clientX, e.clientY);
});
// 27-11 (_antes_menu_luces): "Luces ▸" del menú de Claudia: las mismas acciones 'luzp_*' de la app del celular;
// "‹ Volver" de Colores/Escenas vuelve a Luces (no al menú principal)
function menuLuces() {
 const L = (t, a) => [t, () => J.aClaudia('luzp_' + a)];
 const volverLuces = ['‹ Volver', () => menuLuces()];
 pintarMenu([
 L('Prender', 'prender'), L('Apagar', 'apagar'), L('Más brillo', 'subir'), L('Menos brillo', 'bajar'),
 '-',
 ['Colores ▸', () => pintarMenu([
 L('Color Claudia', 'claudia'), L('Morado', 'morado'), L('Azul', 'azul'), L('Rojo', 'rojo'), L('Verde', 'verde'),
 L('Rosado', 'rosado'), L('Blanco cálido', 'calido'), '-', volverLuces,
 ], posMenu.x, posMenu.y)],
 ['Escenas ▸', () => pintarMenu([
 L('Como la pantalla', 'pantalla'), L('Película', 'pelicula'), L('Para dormir', 'dormir'),
 L('Relajadas', 'relajado'), L('Para leer', 'leer'), L('Fiesta', 'fiesta'), L('Al ritmo de la música', 'ritmo'),
 '-', volverLuces,
 ], posMenu.x, posMenu.y)],
 L('Dejarlas quietas', 'quietas'),
 '-', ['‹ Volver', () => menu.dispatchEvent(new Event('volver'))],
 ], posMenu.x, posMenu.y);
}
menu.addEventListener('volver', () => pintarMenu(posMenu.items, posMenu.x, posMenu.y));
// El menú va en su propia ventana (menu.html, main.js -> abrirMenuWin): dentro de la ventana chibi (150x165) salía cortado.
let accionesMenu = [];
function pintarMenu(items, cx, cy) {
 accionesMenu = [];
 const lista = items.map(it => it === '-' ? '-' : { t: (typeof window.t === 'function' ? window.t(it[0]) : it[0]), m: !!it[2], i: accionesMenu.push(it[1]) - 1, sigue: /[▸‹]/.test(it[0]) });
 J.menuAbrir({ items: lista, x: cx, y: cy });
}
J.alMenuElegido(i => { const f = accionesMenu[i]; if (f) f(); });
// (ya no se cierra con 'blur': al abrirse, el menú toma el foco; se cierra solo al hacer clic en otra parte)

// ------------------------------------------------------------------ entrar y salir del modo chibi (con "¡puf!")
function centroPuf() { return [ex + baseW / 2, ex + baseH - 6 - S * 0.45]; }
function entrar() {
 transicion = 'entrar';
 J.expandir(Math.round(baseH * 0.35));
 setTimeout(() => {
 encuadrar();
 const [x, y] = centroPuf(); puf(document.body, x, y, S * 0.55);
 sprite.animate([
 { transform: 'scale(0) rotate(-220deg)', opacity: 0 },
 { transform: 'scale(1.15) rotate(12deg)', opacity: 1, offset: 0.6 },
 { transform: 'scale(0.94) rotate(-4deg)', offset: 0.8 },
 { transform: 'scale(1) rotate(0deg)' },
 ], { duration: 700, easing: 'cubic-bezier(.2,.8,.3,1)', delay: 120, fill: 'backwards' }).finished.then(() => { transicion = null; });
 }, 60);
}
let saliendo = false;
function salir(guardar) {
 if (saliendo) return;
 saliendo = true; transicion = 'salir'; cerrarMenu();
 J.expandir(Math.round(baseH * 0.35));
 setTimeout(() => {
 const [x, y] = centroPuf();
 sprite.animate([
 { transform: 'scale(1) rotate(0deg)' },
 { transform: 'scale(1.12) rotate(-10deg)', offset: 0.3 },
 { transform: 'scale(0) rotate(260deg)', opacity: 0 },
 ], { duration: 480, easing: 'ease-in', fill: 'forwards' });
 setTimeout(() => puf(document.body, x, y, S * 0.55), 260);
 setTimeout(() => J.chibi(false, !!guardar), 620); // main.js cambia la ventana a Claudia 3D (que sale con otro "¡puf!")
 }, 40);
}

// ------------------------------------------------------------------ órdenes (avatar3d\orden.json y Claudia)
J.alOrden(d => {
 const a = d.accion;
 if (a === 'chibi') { const si = d.valor === true || d.valor === 'si' || d.valor === 'chibi'; if (!si) salir(d.guardado !== 'si'); }
 // 26-11 (_antes_viva): "Claudia, apágate" = se despide con la mano (claude_viva.js); apagado ("saludo_despedida") = como antes
 // 14-12 (_antes_femme_avatar): con Claudia puesta su avatar de video se despide igual (clip de saludo/despedida).
 else if (a === 'despedir' && (femmeVideo.saludo(2), viva.despedida(performance.now() / 1000))) { }
 else if (a === 'viva') viva.ponerCfg(d); // 26-11: config y pausa (main.js revisarViva)
 else if (a === 'saludar' || a === 'despedir') { femmeVideo.saludo(1.5); temporal = { nombre: 'entendi', hasta: performance.now() / 1000 + 1.5, saludo: true }; saltar(2, 0.08); }
 // en chibi no hay baile mocap: un saltito (11-11: y vuelve a bailar al ritmo si le habían dicho "deja de bailar")
 else if (a === 'bailar' || a === 'coreografia') { saltar(3, 0.12); if (bailePausado) ponerBaileRitmo(true); }
 else if (a === 'ritmo') ponerRitmo(d); // 11-11: pulso de la música (main.js)
 else if (a === 'baile_ritmo') ponerBaileRitmo(!(d.valor === 'no' || d.valor === false)); // 11-11: "deja de bailar"
 else if (a === 'pasear') pasear(true);
 // 12-11 (_antes_ventanas): ventanas de SU pantalla (main.js, desde ventanas_paseo.py); pruebas: ir ya / bajarse
 else if (a === 'ventanas') paseoV.ponerDatos(d);
 else if (a === 'ventanas_ir') paseoV.forzar();
 else if (a === 'ventanas_bajar') paseoV.caer('pedido');
 // 28-10: "quédate quieta" / "ya puedes moverte" por voz = lo mismo que "Quedarse quieta" del menú
 else if (a === 'quieta') { quieta = !(d.valor === 'no' || d.valor === false); J.guardar({ quieta }); }
 // 29-10: tmp\musica.json vía main.js ("musica": true = suena música, no video) y la opción de cantar con ella
 else if (a === 'musica') { viva.musica(d); ponerMusica(d); } // 26-11 (_antes_viva): + "estilo" (rock = headbang)
 else if (a === 'canta_musica') ponerCantaMusica(!(d.valor === 'no' || d.valor === false));
 else if (a === 'sentarse') sentadaManual = true;
 else if (a === 'levantarse') levantarse();
 else if (a === 'tamano') J.tamano(String(d.valor || 'mediano'));
 else if (a === 'ocultar') J.ocultar();
 else if (a === 'partida_lol') { ponerPartidaLol(d.si === true); fondoC.tick(); } // 12-11 (_antes_miku_lol)
 else if (a === 'fondo') fondoC.poner(d); // 25-11 (_antes_fondos): fondo detrás
 else if (partidaLol && ['reubicada', 'suelo', 'prueba_soltar', 'pasear', 'ventanas_ir', 'sentarse'].includes(a)) { } // quieta en la partida
 else if (a === 'reubicada') refrescarVentana().then(() => { if (modo !== 'agarrada') { descolgar(); modo = 'cayendo'; vx = vy = 0; } fijarCentro(); });
 // 28-10: cambió el suelo (barra de tareas oculta/visible, otra pantalla): baja cayendo o sube al nuevo borde; arriba se queda
 else if (a === 'suelo') refrescarVentana().then(() => {
 if (modo === 'parada' || modo === 'caminando') {
 if (win.y < sueloY() - 1) { modo = 'cayendo'; vx = vy = 0; }
 else if (win.y > sueloY() + 1) { mover(win.x, sueloY()); J.guardar({ x: Math.round(win.x), y: Math.round(win.y) }); }
 }
 });
 // pruebas sin mouse: {"accion":"prueba_soltar","x":..,"y":..} = como si la arrastraran ahí y la soltaran
 else if (a === 'prueba_soltar' && typeof d.x === 'number' && typeof d.y === 'number') {
 descolgar(); modo = 'agarrada'; win.x = d.x; win.y = d.y; J.mover(Math.round(d.x), Math.round(d.y)); vx = vy = 0; nuevoCentro = true;
 setTimeout(soltada, 150);
 }
 else if (a === 'disfraz' && d.pj) ponerDisfrazPj(d.pj, d.valor); // 05-11: disfraz de Claudia/Claudia ("pj")
 else if (a === 'disfraz') ponerDisfraz(d.valor); // Claudia ("ponte el disfraz de bruja", su menú) o main.js
 else if (a === 'espera') { // pruebas del modo espera (Claudia usa estado_vivo): "variacion": true = ya
 if (d.variacion) dormir.proxVar = 0; else ponerEspera(d.valor !== false && d.valor !== 'no');
 }
 else if (a === 'celosa') celosaHasta = Date.now() + 1000 * Number(d.segundos || 4); // pruebas del modo yandere
 else if (a === 'fase') forzada = { fase: String(d.fase || 'hablando'), cantan: d.cantan ? String(d.cantan) : '', hasta: Date.now() / 1000 + Number(d.segundos || 5) }; // pruebas ("cantan": claudia|claudia|duo)
 else if (a === 'expresion') forzada = { fase: d.fase || 'esperando', expr: String(d.nombre || 'reposo'), hasta: Date.now() / 1000 + Number(d.segundos || 5) }; // pruebas
 else if (['gracias', 'duda', 'error', 'despierta', 'confirmar', 'buscando', 'leyendo', 'procesando', 'entendi'].includes(a)) reaccionar(a);
});
J.alChibiCambio(() => cargarImagenes()); // el usuario agregó o cambió un PNG: se recargan solas

// ------------------------------------------------------------------ aburrida (11-11, _antes_aburrida)
// Claudia manda estado_vivo "aburrida": true tras `aburrida_horas` de PC en uso sin hablarle (iniciativa.py, solo de
// día). En reposo (despierta, fase "esperando") va cambiando cada 30-60 s entre poses que YA existen: extras\aburrida
// (Claudia normal sin disfraz), triste, relajada, enojada (tsundere) y sentada: la que haya para lo que se ve. Manda sobre
// cantar con la música. Tocarla: 8 s normal (la reacción del toque). Al pasársele (le hablaste o la tocaste) se alegra
// (saludo + saltito si está en reposo; cara feliz al hablar). Evento "suspiro": cara relajada y se encoge un poco.
const ABURRIDA_CARAS = {
 normal: ['aburrida', 'triste', 'relajada', 'sentada'], tsundere: ['enojada', 'relajada', 'sentada'],
 yandere: ['triste', 'relajada', 'sentada'], kuudere: ['relajada', 'sentada'], genki: ['triste', 'relajada', 'sentada'],
};
let aburrida = false, abPose = { k: '', hasta: 0 };
function okAburrida(k) {
 if (k === 'sentada') return !!urls.sentada;
 if (k === 'aburrida') {
 const u = personaje === 'claudia' && personalidad === 'normal' && !dzActiva && !yandere ? extras.claudia.aburrida || '' : '';
 if (u) urls.aburrida = u; // pintarExpresion la toma de urls, como las demás caras
 return !!u;
 }
 return hayCara(k);
}
function poseAburrida(ahora, f) {
 if (!aburrida || dormida || f !== 'esperando' || transicion || agarrando) return '';
 const ultClic = clicsToque.length ? clicsToque[clicsToque.length - 1] : -1e9;
 if (ahora - ultClic < 8) return '';
 if (abPose.k && ahora < abPose.hasta && okAburrida(abPose.k)) return abPose.k;
 const ops = (ABURRIDA_CARAS[estiloToque()] || ABURRIDA_CARAS.normal).filter(okAburrida);
 if (!ops.length) return '';
 let k = ops[Math.floor(Math.random() * ops.length)];
 if (ops.length > 1 && k === abPose.k) k = ops[(ops.indexOf(k) + 1) % ops.length];
 abPose = { k, hasta: ahora + 30 + Math.random() * 30 };
 return k;
}
function ponerAburrida(si) {
 if (si === aburrida) return;
 aburrida = si; abPose = { k: '', hasta: 0 };
 log('aburrida: ' + (si ? 'sí' : 'se le pasó'));
 if (si || dormida) return;
 try { emocion = 'feliz'; emocionHasta = Date.now() + 5000; } catch (e) { /* aún sin cargar */ }
 const alegrarse = () => {
 if (dormida || faseActual() !== 'esperando') return;
 temporal = { nombre: 'entendi', hasta: performance.now() / 1000 + 2.2, saludo: true }; saltar(2, 0.08);
 };
 setTimeout(alegrarse, temporal && temporal.toque ? 1900 : 0); // tras la reacción del toque, si la tocaste
}
function suspiroAburrida() {
 if (!aburrida || dormida || faseActual() !== 'esperando') return;
 if (hayCara('relajada') && !temporal) temporal = { nombre: 'relajada', hasta: performance.now() / 1000 + 2.5 };
 aplastar = Math.max(aplastar, 0.45);
}
if (typeof window !== 'undefined') window.aburridaChibi = { okAburrida, poseAburrida, ponerAburrida, ABURRIDA_CARAS };

// ------------------------------------------------------------------ disfraz (config.json "chibi_disfraz")
// 11-11 (_antes_ropaclima): ROPA SEGÚN EL CLIMA. Claudia manda en estado_vivo "ropa_clima" (lluvia | playa | invierno)
// solo si corresponde (sin disfraz elegido, personalidad normal; ver ropa_clima.py). NO se guarda: es una capa encima
// de lo elegido. disfrazGuardado / disfrazPjGuardado = lo elegido a mano (config); disfraz / disfrazPj = lo que se ve.
// 'lluvia' (SOLO_CLIMA) no sale en el menú "Disfraz ▸".
let disfrazGuardado = '', ropaClima = '';
const disfrazPjGuardado = {};
const SOLO_CLIMA = ['lluvia'];
function ponerRopaClima(valor) {
 // (11-11 _antes_bostezos: + 'pijama' de noche, config "noche_pijama"; noche.py / ropa_clima_avatar en claudia.py)
 const r = ['lluvia', 'playa', 'invierno', 'pijama'].includes(valor) ? valor : '';
 if (r !== ropaClima) { ropaClima = r; log('ropa según el clima: ' + (r || 'ninguna')); }
 aplicarDisfraz();
 for (const pj of Object.keys(DISFRACES_PJ)) aplicarDisfrazPj(pj);
}
function ponerDisfraz(valor) {
 const v = DISFRACES[String(valor || '').toLowerCase()] ? String(valor).toLowerCase() : '';
 disfrazGuardado = v;
 aplicarDisfraz();
}
function aplicarDisfraz() {
 // la ropa del clima solo se pone a Claudia/Claudia mientras son el personaje puesto (y sin disfraz elegido)
 const clima = ['claudia', 'claudia'].includes(personaje) && DISFRACES[ropaClima] ? ropaClima : '';
 const v = disfrazGuardado || clima;
 if (v === disfraz) return;
 disfraz = v;
 log('disfraz: ' + (v || 'ninguno') + (v && !disfrazGuardado ? ' (por el clima)' : ''));
 if (!nocheSiesta) { pop = 1; saltar(2, 0.08); } // un saltito al cambiarse de ropa (11-11: no si duerme la siesta)
 // 04-11: con el Padoru recién puesto saluda (caras\saludo_1), si no está ocupada
 if ((v === 'padoru' || v === 'navidad' || DISFRAZ_NOMBRES_D.includes(v)) && faseActual() === 'esperando') temporal = { nombre: 'entendi', hasta: performance.now() / 1000 + 2.2, saludo: true };
 cargarImagenes();
}
function elegirDisfraz(valor) { // menú de Claudia: se aplica ya y main.js lo guarda y avisa a Claudia
 ponerDisfraz(valor);
 if (J.disfraz) J.disfraz(valor);
}
// 05-11 (_antes_disfraz_playa): disfraz de un otro personaje (config.json "chibi_disfraz_pj"[pj]); no toca el de Claudia
function valorDisfrazPj(pj, valor) {
 const v = String(valor || '').toLowerCase();
 return (DISFRACES_PJ[pj] || []).includes(v) ? v : '';
}
function ponerDisfrazPj(pj, valor) {
 pj = String(pj || '').toLowerCase();
 if (!DISFRACES_PJ[pj]) return;
 disfrazPjGuardado[pj] = valorDisfrazPj(pj, valor);
 aplicarDisfrazPj(pj);
}
function aplicarDisfrazPj(pj) { // 11-11: lo elegido o, si no hay, la ropa del clima (si es ella)
 const clima = pj === personaje && DISFRACES_PJ[pj].includes(ropaClima) ? ropaClima : '';
 const v = disfrazPjGuardado[pj] || clima;
 if (v === (disfrazPj[pj] || '')) return;
 disfrazPj[pj] = v;
 log('disfraz de ' + pj + ': ' + (v || 'ninguno'));
 if (pj !== personaje) return; // se lo verá al volver a ese personaje
 if (!primeraCarga) revisarActivo(); // 19-11: si ese disfraz aún no está en memoria, se lee ya
 pop = 1; saltar(2, 0.08); // saltito al cambiarse de ropa y, si está libre, saluda
 if (v && faseActual() === 'esperando') temporal = { nombre: 'entendi', hasta: performance.now() / 1000 + 2.2, saludo: true };
}
function elegirDisfrazPj(valor) { // menú del clic derecho con Claudia/Claudia
 const pj = personaje;
 ponerDisfrazPj(pj, valor);
 if (J.disfraz) J.disfraz(valorDisfrazPj(pj, valor), pj);
}

(async () => {
 try {
 const v = await J.ventana();
 if (v) {
 win = v; baseW = v.w; baseH = v.h;
 if (v.chibiFps) { FPS_REPOSO = Math.max(5, Math.min(30, v.chibiFps.reposo)); FPS_ACTIVO = Math.max(10, Math.min(30, v.chibiFps.activo));
 if (v.chibiFps.sentada !== undefined) FPS_SENTADA = Number(v.chibiFps.sentada) > 0 ? Math.max(3, Math.min(30, Number(v.chibiFps.sentada))) : 0;
 if (v.chibiFps.espera !== undefined) FPS_ESPERA = Math.max(2, Math.min(30, Number(v.chibiFps.espera) || 4)); }
 ICONOS = v.chibiIconos !== false;
 cantaMusicaOn = v.chibiCantaMusica !== false; // 29-10: canta con la música
 TOQUES = v.toquesReacciones !== false; // 11-11 (_antes_toqueszona): reacciones según dónde la tocan
 // 19-11 (_antes_arranque_un_personaje): lo de la última vez (estado.json) y la precarga del resto
 if (v.inicio && typeof v.inicio === 'object' && v.inicio.pj) inicioPj = {
 pj: String(v.inicio.pj), pers: String(v.inicio.pers || 'normal'),
 drPers: String(v.inicio.drPers || 'normal'), pjPers: String(v.inicio.pjPers || 'normal') };
 if (v.precarga && typeof v.precarga === 'object') PRECARGA = {
 si: v.precarga.si !== false, espera: Math.max(0, Number(v.precarga.espera_s) >= 0 ? Number(v.precarga.espera_s) : 20),
 ramMin: Math.max(0, Number(v.precarga.ram_min_mb) >= 0 ? Number(v.precarga.ram_min_mb) : 3000) };
 pjBorrador = Array.isArray(v.personajesBorrador) ? v.personajesBorrador.map(p => String(p).toLowerCase()) : [];
 leerPersBorrador(v); // 05-11 (_antes_imgs_overlord): personalidades en borrador
 // 26-12: PAQUETES DE PERSONAJE: main.js manda 'otrosPj' (carpetas nuevas de chibi\ con reposo.png). Se
 // tratan como "otro personaje": usan sus imágenes y, lo que les falte, SU reposo (nunca se mezcla con Claudia).
 if (Array.isArray(v.otrosPj)) for (const _np of v.otrosPj) {
 const _k = String(_np || '').toLowerCase();
 if (_k && _k !== 'claudia' && _k !== 'claude' && !OTROS_PJ.includes(_k)) {
 OTROS_PJ.push(_k); oImgs[_k] = { busto: {}, cuerpo: {} }; if (!DISFRACES_PJ[_k]) DISFRACES_PJ[_k] = [];
 }
 }

 disfraz = DISFRACES[String(v.chibiDisfraz || '').toLowerCase()] ? String(v.chibiDisfraz).toLowerCase() : '';
 disfrazGuardado = disfraz; // 11-11 (_antes_ropaclima): lo elegido a mano
 const dpj = v.chibiDisfrazPj && typeof v.chibiDisfrazPj === 'object' ? v.chibiDisfrazPj : {}; // 05-11: playa
 if (Object.values(dpj).includes('padoru')) { // 26-11 (_antes_chatgpt): padoru de Claudia/Claudia guardado
 try { agregarNuevosSiHay((await J.chibiLista()) || {}); } catch (e) { }
 }
 for (const pj of Object.keys(DISFRACES_PJ)) disfrazPj[pj] = disfrazPjGuardado[pj] = valorDisfrazPj(pj, dpj[pj]);
 if (v.zona) { radioPaseo = Math.max(0, Number(v.zona.radio) || 250); quieta = !!v.zona.quieta; if (typeof v.zona.centro === 'number') centroX = v.zona.centro; }
 }
 encuadrar();
 await cargarImagenes();
 await colaImgs; // 19-11: si el primer estado trajo otro personaje que estado.json, también ese
 if (new URLSearchParams(location.search).get('entrada') === '1') entrar();
 modo = 'cayendo';
 if (v && v.partidaLol) ponerPartidaLol(true, v.arriba && v.arriba.esquina); // 12-11: se recargó en plena partida de LoL: sigue quieta arriba
 else if (v && v.arriba) { const esq = zonaArriba(); if (esq) colgar(esq); } // 28-10: la dejaron arriba: se queda
 bucle();
 log('lista ' + JSON.stringify({ w: baseW, h: baseH, fps: [FPS_REPOSO, FPS_ACTIVO], iconos: ICONOS }));
 } catch (e) { log('error: ' + (e && e.stack || e)); }
 listoMostrar(); // 19-11: ya se ve: ahora los otros módulos y, más tarde, la precarga del resto
 arrancarPrecarga().catch(e => log('precarga: ' + e));
})();
