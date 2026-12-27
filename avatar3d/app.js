// Claudia 3D: dibuja el VRM, lo anima (por código o con .vrma de la carpeta "animaciones") y mueve la ventana.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { VRMLoaderPlugin, VRMUtils } from '@pixiv/three-vrm';
import { VRMAnimationLoaderPlugin, createVRMAnimationClip } from '@pixiv/three-vrm-animation';
import { BAILES, prepararBaile, cuadroBaile, duracionBaile } from './mocap.js';
import { puf } from './puf.js';

const J = window.claudia;
let erroresAnotados = 0;
window.addEventListener('error', e => { if (erroresAnotados++ < 5) J.log('error js: ' + (e.error && e.error.stack || e.message)); });
let FPS_ACTIVO = 30, FPS_REPOSO = 15; // se ajustan con config.json -> avatar_fps_activo / avatar_fps_reposo
const ESTADO_VIEJO = 10; // s: estado más viejo que esto = Claudia no está corriendo
const GRAVEDAD = 2600; // px/s² al soltarla
// Caminata lenta: la ventana avanza lo mismo que dan los pasos (sin deslizarse).
const PASO_HZ = 0.75; // ciclos de caminar por segundo (un ciclo = dos pasos)
const PASO_AMP = 0.30; // radianes que se abre cada muslo hacia adelante/atrás
const GIRO_CAMINAR = 1.0; // radianes que gira hacia donde camina (vista de 3/4)

// ------------------------------------------------------------------ escena
const lienzo = document.createElement('canvas');
document.body.appendChild(lienzo);
const render = new THREE.WebGLRenderer({ canvas: lienzo, alpha: true, antialias: true, preserveDrawingBuffer: true, powerPreference: 'low-power' });
render.setClearColor(0x000000, 0);
render.setPixelRatio(1); // resolución interna 1:1 (menos memoria de video)
render.shadowMap.enabled = false;
const escena = new THREE.Scene();
const camara = new THREE.PerspectiveCamera(20, 1, 0.1, 20);
const luz = new THREE.DirectionalLight(0xffffff, Math.PI * 0.85);
luz.position.set(0.6, 1.5, 2.0);
escena.add(luz, new THREE.AmbientLight(0xffffff, 0.6));
const giro = new THREE.Group(); // vuelta al caminar
const agarre = new THREE.Group(); // se balancea al arrastrarla (pivote en la cabeza)
const salto = new THREE.Group(); // saltitos
escena.add(giro); giro.add(agarre); agarre.add(salto);
const mirada = new THREE.Object3D();
escena.add(mirada);

let vrm = null, mezclador = null, clips = {}, accionActual = null;
let altoCabeza = 1.4, altoCadera = 0.85, pxPorMetro = 240;
let largoPierna = 0.8; // de la cadera al tobillo (m), para calcular el largo del paso
const cursor = { x: 0, y: 0, t: -99 }; // posición del mouse en la pantalla y cuándo se movió por última vez
const resortes = []; // articulaciones del pelo/falda con su gravedad original
// ancho/alto: tamaño "base" de la ventana (el de reposo). Al arrastrarla, caer o bailar, la ventana crece "margenEx"
// px por cada lado alrededor de Claudia (sin moverla en pantalla) para que nada se corte; la cámara se extiende igual.
let ancho = window.innerWidth, alto = window.innerHeight, realW = ancho, realH = alto;
let baseW = 0, baseH = 0, margenEx = 0, exPedido = 0, calmaDesde = 0;

function encuadrar() {
 realW = window.innerWidth; realH = window.innerHeight;
 margenEx = baseH ? Math.max(0, Math.round((realH - baseH) / 2)) : 0;
 ancho = realW - 2 * margenEx; alto = realH - 2 * margenEx;
 render.setSize(realW, realH, false);
 camara.aspect = ancho / alto;
 const visible = altoCabeza + 0.40; // de los pies a sobre la cabeza (espacio para manos arriba)
 pxPorMetro = alto / visible;
 const d = visible / 2 / Math.tan(THREE.MathUtils.degToRad(camara.fov / 2));
 camara.position.set(0, visible / 2 - 0.035, d);
 camara.lookAt(0, visible / 2 - 0.035, 0);
 if (margenEx > 0) camara.setViewOffset(ancho, alto, -margenEx, -margenEx, realW, realH); else camara.clearViewOffset();
 camara.updateProjectionMatrix();
 camara.updateMatrixWorld();
 agarre.position.set(0, altoCabeza, 0);
 salto.position.set(0, -altoCabeza, 0);
}
window.addEventListener('resize', encuadrar);
J.alRedimensionar(d => { if (d && d.w) { baseW = d.w; baseH = d.h; } setTimeout(() => { encuadrar(); refrescarVentana(); }, 30); });

function pixelY(yMundo) { // fila de la ventana (desde arriba) donde cae una altura del modelo
 const v = new THREE.Vector3(0, yMundo, 0).project(camara);
 return (1 - v.y) / 2 * realH - margenEx;
}

// ------------------------------------------------------------------ carga
async function cargar() {
 const cargador = new GLTFLoader();
 cargador.register(p => new VRMLoaderPlugin(p));
 cargador.register(p => new VRMAnimationLoaderPlugin(p));
 const m = await J.modelo();
 const buf = m.datos.buffer.slice(m.datos.byteOffset, m.datos.byteOffset + m.datos.byteLength);
 const gltf = await cargador.parseAsync(buf, './');
 vrm = gltf.userData.vrm;
 if (!vrm) throw new Error('el archivo no es un VRM: ' + m.nombre);
 VRMUtils.removeUnnecessaryVertices(gltf.scene);
 if (VRMUtils.combineSkeletons) VRMUtils.combineSkeletons(gltf.scene);
 VRMUtils.rotateVRM0(vrm);
 // VRM 0.x mira hacia el otro lado: sus huesos normalizados tienen los ejes X y Z al revés
 // (sin esto, con el modelo de Claudia los brazos quedaban levantados en vez de abajo).
 signoEje = vrm.meta && vrm.meta.metaVersion === '0' ? -1 : 1;
 vrm.scene.traverse(o => { o.frustumCulled = false; });
 achicarTexturas(vrm.scene, 512);
 salto.add(vrm.scene);
 if (vrm.lookAt) vrm.lookAt.target = mirada;
 vrm.scene.updateMatrixWorld(true);
 const p = new THREE.Vector3();
 const hueso = n => vrm.humanoid.getNormalizedBoneNode(n);
 if (hueso('head')) { hueso('head').getWorldPosition(p); altoCabeza = p.y; }
 if (hueso('hips')) { hueso('hips').getWorldPosition(p); altoCadera = p.y; }
 caderaBase = hueso('hips') ? hueso('hips').position.clone() : new THREE.Vector3();
 if (hueso('leftUpperLeg') && hueso('leftFoot')) {
 const a = new THREE.Vector3(), b = new THREE.Vector3();
 hueso('leftUpperLeg').getWorldPosition(a); hueso('leftFoot').getWorldPosition(b);
 largoPierna = a.distanceTo(b);
 }
 // física del pelo y la falda (spring bones): se guarda su gravedad para sumarle la inercia al moverse
 const sb = vrm.springBoneManager;
 if (sb && sb.joints) for (const j of sb.joints) {
 const s = j.settings;
 resortes.push({ s, dir: s.gravityDir.clone(), pot: s.gravityPower || 0, hueso: j.bone });
 }
 if (gltf.parser && gltf.parser.cache) gltf.parser.cache.removeAll(); // suelta lo que ya no se usa
 try { J.log('expresiones: ' + Object.keys(vrm.expressionManager.expressionMap || {}).join(',')); } catch (e) { }
 J.log('modelo cargado: ' + m.nombre + ' cabeza=' + altoCabeza.toFixed(2) + ' cadera=' + altoCadera.toFixed(2)
 + ' pierna=' + largoPierna.toFixed(2) + ' resortes=' + resortes.length + ' vrm' + (vrm.meta && vrm.meta.metaVersion));
 encuadrar();

 // animaciones .vrma opcionales: parada, caminar, sentarse, saludar, hablar
 const anims = await J.animaciones();
 mezclador = new THREE.AnimationMixer(vrm.scene);
 for (const [nombre, datos] of Object.entries(anims)) {
 try {
 const b = datos.buffer.slice(datos.byteOffset, datos.byteOffset + datos.byteLength);
 const g = await cargador.parseAsync(b, './');
 const va = g.userData.vrmAnimations && g.userData.vrmAnimations[0];
 if (va) { clips[nombre] = mezclador.clipAction(createVRMAnimationClip(va, vrm)); J.log('animación ' + nombre); }
 } catch (e) { J.log('animación ' + nombre + ' falló: ' + e); }
 }
}
let caderaBase = new THREE.Vector3();
let signoEje = 1;

// La ventana es chica: texturas de 2048 px no se notan y gastan mucha memoria. Se reducen a "max" px.
function achicarTexturas(raiz, max) {
 const hechas = new Map();
 let n = 0;
 raiz.traverse(o => {
 if (!o.material) return;
 for (const m of Array.isArray(o.material) ? o.material : [o.material]) {
 const lista = [];
 for (const k in m) { const v = m[k]; if (v && v.isTexture) lista.push(v); }
 if (m.uniforms) for (const k in m.uniforms) { const v = m.uniforms[k] && m.uniforms[k].value; if (v && v.isTexture) lista.push(v); }
 for (const tex of lista) {
 const img = tex.image;
 if (!img || !img.width || Math.max(img.width, img.height) <= max) continue;
 let nueva = hechas.get(img);
 if (!nueva) {
 const s = max / Math.max(img.width, img.height);
 nueva = document.createElement('canvas');
 nueva.width = Math.round(img.width * s); nueva.height = Math.round(img.height * s);
 nueva.getContext('2d').drawImage(img, 0, 0, nueva.width, nueva.height);
 if (img.close) img.close();
 hechas.set(img, nueva); n++;
 }
 tex.image = nueva; tex.needsUpdate = true;
 }
 }
 });
 J.log('texturas reducidas: ' + n);
}

// ------------------------------------------------------------------ ventana
let win = { x: 0, y: 0, w: ancho, h: alto, area: { x: 0, y: 0, width: 1920, height: 1040 } };
async function refrescarVentana() {
 const v = await J.ventana();
 if (v && modo !== 'agarrada') { win = v; } else if (v) { win.area = v.area; win.w = v.w; win.h = v.h; }
 return win;
}
function mover(x, y) {
 const a = win.area;
 x = Math.max(a.x - win.w * 0.3, Math.min(a.x + a.width - win.w * 0.7, x));
 win.x = x; win.y = y;
 J.mover(Math.round(x), Math.round(y));
}
const sueloY = () => win.area.y + win.area.height - pixelY(0) - 2; // pies sobre la barra de tareas
const asientoY = () => win.area.y + win.area.height - pixelY(altoCadera - 0.07); // cadera en el borde

// ------------------------------------------------------------------ estado de Claudia
let fase = 'esperando', nivel = 0, estadoT = 0, tEvento = null, primerEstado = true, nivelVisto = 0, exprDuda = 0;
let ocultarFigura = false; // 14-12 (_antes_femme_activa_20261214): Claudia sin avatar propio = VRM oculto (solo el globo)
const EMOCIONES = { feliz: 'happy', triste: 'sad', enojada: 'angry', sorpresa: 'surprised', relajada: 'relaxed' };
const VISEMAS = { a: 'aa', e: 'ee', i: 'ih', o: 'oh', u: 'ou' };
let vocalActual = '', vocalVista = 0, emocionActual = null, emocionHasta = 0, fpsJuego = 0, enEspera = false, tocadaT = 0;
const pesoVisema = { aa: 0, ee: 0, ih: 0, oh: 0, ou: 0 };
const pesoEmocion = { happy: 0, sad: 0, angry: 0, surprised: 0, relaxed: 0 };
let menuPersonaje = 'claudia', menuPersonalidad = 'normal', menuIdioma = 'es', menuSensei = false, menuPjPers = 'normal';
// 05-11 (_antes_imgs_overlord): personalidades de Claudia/Claudia que NO están en borrador (main.js manda
// "personalidadesBorrador" desde config.json "personalidades_borrador")
// 06-11 (_antes_pers_nuevas_overlord): + yandere (tierna), genki, kuudere y mayordoma
const PERS_PJ = ['tsundere', 'sensei', 'yandere', 'genki', 'kuudere', 'mayordoma'];
const PERS_PJ_MENU = [['normal', 'Normal'], ['tsundere', 'Tsundere'], ['sensei', 'Sensei'], ['yandere', 'Yandere'],
 ['genki', 'Genki'], ['kuudere', 'Kuudere'], ['mayordoma', 'Mayordoma']];
const pjPersActivas = (v, pj) => PERS_PJ.filter(p => !(v && v.personalidadesBorrador
 && Array.isArray(v.personalidadesBorrador[pj]) && v.personalidadesBorrador[pj].map(x => String(x).toLowerCase()).includes(p)));
J.alEstado(d => {
 fase = String(d.fase || 'esperando');
 provisoria = !!d.provisoria; // "escuchando" provisorio: voz que quizá no es para Claudia
 nivel = Math.max(0, Math.min(1, Number(d.nivel) || 0));
 if (fase === 'hablando' && nivel > 0.02) nivelVisto = Date.now();
 // vocal que suena (boca con a-e-i-o-u) y emoción de la frase: Claudia las manda solo si están activadas
 // en config.json ("boca_vocales", "emociones_avatar")
 fpsJuego = Number(d.fps_juego) > 0 ? Math.max(5, Math.min(30, Number(d.fps_juego))) : 0; // modo juego de Claudia
 enEspera = d.espera === true; // 29-10: Claudia en modo espera (tocarla la despierta)
 // personaje y personalidad (26-10): solo para marcar el menú (el modelo 3D se ve igual; Claudia existe solo en chibi)
 // 14-12 (_antes_femme_avatar): + Claudia (su avatar es el VIDEO de la chibi, femme_video.js; en 3D no tiene modelo).
 menuPersonaje = d.personaje === 'claudia' || d.personalidad === 'claudia' ? 'claudia'
 : ['claudia', 'claudia', 'claudia', 'claudia', 'claude', 'claudia'].includes(d.personaje) ? d.personaje : 'claudia'; // 05-11 (_antes_personajes, _antes_overlord); 25-11 + Claude; 14-12 + Claudia
 // 14-12 (_antes_femme_activa_20261214): con Claudia puesta se oculta el VRM (no tiene modelo propio; si no, se vería a
 // Claudia haciéndose pasar por ella). Basta el globo; al volver a otro personaje, la figura reaparece.
 ocultarFigura = String(d.personaje || '').trim().toLowerCase() === 'claudia';
 menuPersonalidad = String(d.personalidad || 'normal'); menuIdioma = d.idioma === 'ja' ? 'ja' : 'es';
 menuSensei = d.sensei === true; // 30-10: Claudia sensei (solo el menú)
 menuPjPers = PERS_PJ.includes(d.pj_personalidad) ? d.pj_personalidad : 'normal'; // 05-11: Claudia/Claudia
 vocalActual = typeof d.vocal === 'string' ? d.vocal : '';
 if (vocalActual) vocalVista = Date.now();
 if (d.emocion && EMOCIONES[d.emocion]) {
 emocionActual = { expr: EMOCIONES[d.emocion], n: Math.max(0, Math.min(1, Number(d.emocion_n) || 0.6)) };
 emocionHasta = Date.now() + 1800; // se mantiene mientras habla y se suelta 1,8 s después
 }
 estadoT = Number(d.t) || Date.now() / 1000;
 const te = d.t_evento;
 if (d.evento && te != null && te !== tEvento) {
 if (!primerEstado || Date.now() / 1000 - Number(te) < 5) reaccionar(String(d.evento).toLowerCase());
 tEvento = te;
 }
 primerEstado = false;
});
let forzada = null, despiertaT = 0, provisoria = false;
// "esperando" = atenta solo a su nombre (reposo normal). "escuchando" = tomando la indicación: desde que oye
// "Claudia" (evento "despierta") hasta que Claudia pasa a "pensando". El nivel en "escuchando" es el del micrófono.
function faseActual() {
 if (forzada && Date.now() / 1000 < forzada.hasta) { nivel = forzada.nivel * (0.5 + 0.5 * Math.abs(Math.sin(Date.now() / 90))); return forzada.fase; }
 if (Date.now() / 1000 - estadoT > ESTADO_VIEJO) return 'esperando';
 if (fase === 'esperando' && Date.now() - despiertaT < 1500) return 'escuchando';
 return ['escuchando', 'pensando', 'hablando', 'cantando', 'cargando'].includes(fase) ? fase : 'esperando';
}

// ------------------------------------------------------------------ comportamiento
let modo = 'cayendo'; // parada | caminando | sentada | agarrada | cayendo
// 28-10 (_antes_ventana_miku): SOLO GANCHO, el 3D no cambia. En chibi, si la dejan arriba se queda (modo 'arriba',
// ajustes.json "modo": "arriba" + "esquina": 'sup-izq' | 'sup-der' | 'sup-centro'; J.ventana() lo trae en `arriba`).
// Cuando se haga la animación de arriba/esquinas para todos los modelos, la versión 3D va aquí (y el 3D tendría que
// dejar de caer en ese caso). Hoy no se llama desde ningún lado y Claudia 3D cae al suelo como siempre.
function animacionArriba(esquina) { /* pendiente: animación arriba/esquinas en 3D */ }
let vx = 0, vy = 0, destinoX = null, direccion = 1;
let proximaIdea = performance.now() / 1000 + 20 + Math.random() * 20;
let finSentada = 0;
let gesto = null; // {nombre, t0, dur}
let sorpresa = 0;

// Cada gesto sale distinto: duración, amplitud, mano, ritmo y fase al azar
function hacerGesto(nombre, dur, lado) {
 const r = Math.random;
 gesto = { nombre, t0: performance.now() / 1000, dur: dur * (nombre === 'aterrizar' ? 1 : 0.85 + 0.35 * r()),
 amp: 0.85 + 0.3 * r(), lado: lado || (r() < 0.7 ? 1 : -1), frec: 1.7 + 0.9 * r(), fase: r() * 6.28 };
}
// Acciones cuando está tranquila; nunca la misma dos veces seguidas
const ACCIONES = [['pasear', 12], ['sentarse', 14], ['saludar', 9], ['estirarse', 9], ['mirarAlrededor', 14],
 ['manosAdelante', 10], ['inclinarCabeza', 10], ['balancearse', 8]];
function elegirAccion() {
 const lista = ACCIONES.filter(a => a[0] !== ultimaAccion);
 let r = Math.random() * lista.reduce((s, a) => s + a[1], 0);
 for (const a of lista) { r -= a[1]; if (r <= 0) return a[0]; }
 return lista[0][0];
}
const DUR_GESTO = { saludar: 2.6, estirarse: 3.6, mirarAlrededor: 4.2, manosAdelante: 5.5, inclinarCabeza: 2.8, balancearse: 4.5 };
function hacerAccion(a) {
 ultimaAccion = a;
 if (a === 'pasear') pasear();
 else if (a === 'sentarse') sentarse(40 + Math.random() * 80);
 else hacerGesto(a, DUR_GESTO[a] || 3);
}
let dudaHasta = 0; // cara de duda (no entendió o algo falló) hasta esta hora
function reaccionar(ev) {
 if (modo === 'agarrada' || modo === 'cayendo') return;
 if (ev === 'gracias') { hacerGesto('gracias', 3.0); J.log('evento gracias'); }
 else if (ev === 'despierta') { // oyó "Claudia": se da vuelta a escuchar (como al empezar a escucharla)
 // Claudia lo avisa al reconocer el nombre (aún hablando) y otra vez al terminar la frase: una sola reacción
 const repetida = Date.now() - despiertaT < 3000;
 despiertaT = Date.now(); // ya toma la indicación aunque Claudia todavía no publique "escuchando"
 if (repetida) return;
 if (modo === 'caminando') { modo = 'parada'; cambiarModo('parada'); }
 if (modo === 'bailando') terminarBaile();
 if (modo === 'sentada') levantarse();
 if (!gesto || gesto.nombre !== 'despertar') { hacerGesto('despertar', 1.5, Math.random() < 0.7 ? 1 : -1); gesto.oreja = Math.random() < 0.5; }
 } else if (ev === 'duda' || ev === 'error') { // "no te entendí", "no pude...": inclina la cabeza con cara de duda
 hacerGesto('inclinarCabeza', 2.8); dudaHasta = performance.now() / 1000 + 2.8;
 }
}
function cambiarModo(m) {
 modo = m;
 if (m === 'parada' || m === 'sentada') J.guardar({ x: Math.round(win.x), y: Math.round(win.y), modo: m });
}
function sentarse(seg) {
 if (modo === 'agarrada') return;
 cambiarModo('sentada');
 finSentada = seg ? performance.now() / 1000 + seg : 0;
 mover(win.x, asientoY());
}
function levantarse() {
 if (modo !== 'sentada') return;
 cambiarModo('parada');
 mover(win.x, sueloY());
 proximaIdea = performance.now() / 1000 + 15 + Math.random() * 25;
}
// Zona de paseo: solo se mueve "radioPaseo" px a cada lado de su centro (donde el usuario la dejó).
// "Quedarse quieta" (menú) apaga el paseo. Ambos se guardan en ajustes.json (radio_paseo, quieta, centro_x).
let centroX = null, radioPaseo = 250, quieta = false, nuevoCentro = false;
function limitesZona() {
 const a = win.area;
 if (centroX === null || centroX < a.x || centroX > a.x + a.width - win.w) centroX = win.x; // otra pantalla: centro nuevo
 return [Math.max(a.x + 10, centroX - radioPaseo), Math.min(a.x + a.width - win.w - 10, centroX + radioPaseo)];
}
function fijarCentro() { centroX = win.x; J.guardar({ centro_x: Math.round(centroX) }); }
function pasear(forzar) {
 if (modo === 'sentada') levantarse();
 if (modo !== 'parada' || (quieta && !forzar)) return;
 const [min, max] = limitesZona();
 if (max - min < 30) return;
 // paso corto (40 a 140 px); si está cerca de un borde de la zona, va hacia el otro lado
 let lado = Math.random() < 0.5 ? -1 : 1;
 if (win.x - min < 60) lado = 1; else if (max - win.x < 60) lado = -1;
 const dest = win.x + lado * (40 + Math.random() * 100);
 destinoX = Math.max(min, Math.min(max, dest));
 if (Math.abs(destinoX - win.x) < 20) return;
 direccion = destinoX > win.x ? 1 : -1;
 modo = 'caminando';
 pesoCaminar = 0; fasePaso = 0; pasoHz = PASO_HZ * (0.88 + 0.24 * Math.random()); // cada paseo con su ritmo
}

J.alOrden(d => {
 const a = d.accion;
 if (a === 'sentarse') sentarse(d.segundos);
 else if (a === 'levantarse') levantarse();
 else if (a === 'pasear') pasear();
 else if (a === 'quieta') { quieta = !(d.valor === 'no' || d.valor === false); J.guardar({ quieta }); } // 28-10: = menú "Quedarse quieta", por voz
 else if (a === 'saludar') hacerGesto('saludar', 2.6);
 else if (a === 'bailar' || a === 'coreografia') empezarBaile(d.nombre);
 else if (a === 'musica') { musicaSonando = !!d.sonando; if (musicaSonando) proximoBaileMusica = performance.now() / 1000 + 8 + Math.random() * 20; }
 else if (a === 'margen') J.log('margen mínimo (px) ' + JSON.stringify(margenes));
 else if (a === 'reubicada') { // cambió "Pantalla de Claudia": nueva pantalla y nuevo centro de paseo, y cae al suelo
 refrescarVentana().then(() => { if (modo === 'sentada' || modo === 'parada' || modo === 'caminando') { modo = 'cayendo'; vx = vy = 0; } fijarCentro(); });
 }
 // 28-10 (ventana compartida): cambió el suelo (barra de tareas oculta/visible): cae o se acomoda al nuevo borde
 else if (a === 'suelo') {
 refrescarVentana().then(() => { if (modo === 'sentada' || modo === 'parada' || modo === 'caminando') { modo = 'cayendo'; vx = vy = 0; } });
 }
 else if (a === 'gesto' && DUR_GESTO[d.nombre]) hacerGesto(d.nombre, DUR_GESTO[d.nombre], d.lado); // pruebas
 else if (a === 'gracias' || a === 'duda' || a === 'despierta') reaccionar(a);
 else if (a === 'despedir') { // Claudia se apaga: se despide con la mano antes de cerrarse
 if (modo === 'bailando') terminarBaile();
 if (modo === 'caminando') { modo = 'parada'; cambiarModo('parada'); }
 if (modo !== 'agarrada' && modo !== 'cayendo') hacerGesto('saludar', 2.0);
 }
 else if (a === 'tamano') J.tamano(String(d.valor || 'mediano'));
 else if (a === 'chibi') { if (d.valor === true || d.valor === 'si' || d.valor === 'chibi') aChibi(d.guardado !== 'si'); }
 else if (a === 'ocultar') J.ocultar();
 else if (a === 'prueba_arrastre') iniciarPruebaArrastre(Number(d.segundos) || 0);
 else if (a === 'fase') { // prueba: simula una fase de Claudia unos segundos
 forzada = { fase: String(d.fase || 'hablando'), nivel: Number(d.nivel || 0.6), hasta: Date.now() / 1000 + Number(d.segundos || 5) };
 }
});

function pensar(ahora, dt) {
 const f = faseActual();
 if (pruebaArrastre) { pasoPruebaArrastre(ahora); return; }
 if (modo === 'agarrada') return;
 if (modo === 'bailando') { if (!baile || (f !== 'esperando' && f !== 'cantando')) terminarBaile(); return; }
 // con música sonando, de vez en cuando un baile suave (no sin parar)
 if (musicaSonando && modo === 'parada' && f === 'esperando' && !gesto && ahora > proximoBaileMusica && ahora > quietoHasta) {
 proximoBaileMusica = ahora + 60 + Math.random() * 90; empezarBaile(); return;
 }
 if (modo === 'cayendo') {
 // caída en curva (parábola): gravedad hacia abajo y el impulso horizontal que se frena con el aire
 vy += GRAVEDAD * dt;
 vx *= Math.pow(0.35, dt);
 let x = win.x + vx * dt, y = win.y + vy * dt;
 const suelo = sueloY();
 if (y >= suelo) {
 // aterriza sin rebote: dobla las rodillas (más si venía rápido) y vuelve suave a estar de pie
 const fuerza = Math.max(0.5, Math.min(1, vy / 1200));
 vy = 0; vx = 0; mover(x, suelo);
 hacerGesto('aterrizar', 0.55 + 0.35 * fuerza); gesto.fuerza = fuerza;
 cambiarModo('parada'); proximaIdea = ahora + 12 + Math.random() * 20;
 if (nuevoCentro) { nuevoCentro = false; fijarCentro(); } // donde la soltaron pasa a ser su centro
 return;
 }
 mover(x, y);
 return;
 }
 if (modo === 'caminando') {
 if (f !== 'esperando') { modo = 'parada'; cambiarModo('parada'); return; }
 // avanza lo mismo que miden los pasos: 2 pasos por ciclo, cada uno de 2·pierna·sen(ángulo),
 // visto de 3/4 (sen del giro), y arranca suave (pesoCaminar va de 0 a 1)
 // arranca y frena suave: cerca del destino baja el ritmo (sin velocidad constante)
 const falta = Math.abs(destinoX - win.x);
 const meta = Math.max(0.3, Math.min(1, falta / 70));
 pesoCaminar = pesoCaminar < meta ? Math.min(meta, pesoCaminar + dt * 1.6) : suave(pesoCaminar, meta, 1 - Math.exp(-dt * 4));
 const amp = PASO_AMP * (0.6 + 0.4 * pesoCaminar);
 const paso = 2 * largoPierna * Math.sin(amp) * 0.9;
 const vel = pasoHz * 2 * paso * Math.abs(Math.sin(giroActual)) * pxPorMetro * pesoCaminar;
 let x = win.x + direccion * vel * dt;
 if ((direccion > 0 && x >= destinoX) || (direccion < 0 && x <= destinoX)) {
 x = destinoX; mover(x, sueloY()); cambiarModo('parada');
 proximaIdea = ahora + 20 + Math.random() * 40;
 return;
 }
 mover(x, sueloY());
 return;
 }
 if (modo === 'sentada') {
 if (finSentada && ahora > finSentada && f === 'esperando') { levantarse(); }
 return;
 }
 // parada: de vez en cuando pasea, se sienta o saluda (solo si Claudia está tranquilo)
 if (f === 'esperando' && !gesto && ahora > proximaIdea && ahora > quietoHasta) {
 hacerAccion(elegirAccion());
 proximaIdea = ahora + 14 + Math.random() * 30;
 } else if (f === 'esperando' && !gesto && ahora > quietoHasta && Math.random() < dt / 25) {
 quietoHasta = ahora + 3 + Math.random() * 5; // a veces se queda quieta un rato (pausa real)
 }
}

// ------------------------------------------------------------------ arrastre y clics
let agarrando = null; // {dx, dy, t, x, y, movido}
let ignorando = false;
const menu = document.getElementById('menu');

function opaco(px, py) {
 const gl = render.getContext();
 const r = render.getPixelRatio();
 const buf = new Uint8Array(4 * 9);
 const x = Math.max(0, Math.round(px * r) - 1), y = Math.max(0, Math.round((realH - py) * r) - 1);
 gl.readPixels(x, y, 3, 3, gl.RGBA, gl.UNSIGNED_BYTE, buf);
 for (let i = 3; i < buf.length; i += 4) if (buf[i] > 20) return true;
 return false;
}
function ponerIgnorar(si) { if (si !== ignorando) { ignorando = si; J.ignorar(si); } }

// 30-11 (_antes_gancho_mouse): misma decisión para el mousemove normal (atrapando) y para 'raton_sobre' (main.js
// sondea el puntero mientras la ventana deja pasar el mouse; antes llegaba por el "forward", que trababa el mouse del PC)
function revisarRaton(x, y) {
 if (agarrando || menu.style.display === 'block') { ponerIgnorar(false); return; }
 ponerIgnorar(!opaco(x, y));
}
window.addEventListener('mousemove', e => revisarRaton(e.clientX, e.clientY));
if (J.alRatonSobre) J.alRatonSobre(d => { if (!d) return; ignorando = true; revisarRaton(d.x, d.y); }); // solo llega ignorando
window.addEventListener('mouseleave', () => { if (!agarrando && menu.style.display !== 'block') ponerIgnorar(true); });
lienzo.addEventListener('pointerdown', e => {
 if (e.button !== 0) return;
 cerrarMenu();
 if (!opaco(e.clientX, e.clientY)) return;
 // 29-10: 1 toque dormida la despierta; doble toque (<= 400 ms, <= 20 px, sin arrastre) = escuchar ("_antes_doble_toque")
 const tq = lienzo._toque, ahoraT = performance.now();
 if (tq && ahoraT - tq.t <= 400 && Math.hypot(e.screenX - tq.x, e.screenY - tq.y) <= 20) { lienzo._toque = null; tocadaT = Date.now(); J.aClaudia('escuchar'); }
 else { lienzo._toque = { t: ahoraT, x: e.screenX, y: e.screenY }; if (enEspera && Date.now() - tocadaT > 2000) { tocadaT = Date.now(); J.aClaudia('despertar'); } }
 lienzo.setPointerCapture(e.pointerId);
 agarrando = { dx: e.screenX - win.x, dy: e.screenY - win.y, x0: e.screenX, y0: e.screenY, movido: false, hist: [] };
});
lienzo.addEventListener('pointermove', e => {
 if (!agarrando) return;
 if (!agarrando.movido && Math.hypot(e.screenX - agarrando.x0, e.screenY - agarrando.y0) > 5) {
 agarrando.movido = true; modo = 'agarrada'; sorpresa = 1; gesto = null;
 }
 if (agarrando.movido) {
 const x = e.screenX - agarrando.dx, y = e.screenY - agarrando.dy;
 agarrando.hist.push([performance.now() / 1000, x, y]);
 if (agarrando.hist.length > 6) agarrando.hist.shift();
 win.x = x; win.y = y;
 J.mover(Math.round(x), Math.round(y));
 }
});
function soltar() {
 if (!agarrando) return;
 const g = agarrando; agarrando = null;
 if (!g.movido) { hacerGesto('feliz', 1.6); return; }
 lienzo._toque = null; // 29-10: arrastre, no cuenta para el doble toque
 const h = g.hist;
 if (h.length >= 2) {
 const [t0, x0, y0] = h[0], [t1, x1, y1] = h[h.length - 1];
 const dt = Math.max(0.016, t1 - t0);
 vx = Math.max(-1500, Math.min(1500, (x1 - x0) / dt)); vy = Math.max(-1500, Math.min(1500, (y1 - y0) / dt));
 } else { vx = 0; vy = 0; }
 nuevoCentro = true;
 refrescarVentana().then(() => {
 // soltada justo en el borde de abajo: se sienta; si no, cae al suelo
 if (Math.abs(win.y - asientoY()) < 40 && Math.abs(vy) < 400) { vx = vy = 0; nuevoCentro = false; fijarCentro(); sentarse(60 + Math.random() * 60); }
 else modo = 'cayendo';
 });
}
lienzo.addEventListener('pointerup', soltar);
lienzo.addEventListener('lostpointercapture', soltar);

// Prueba del arrastre sin mouse (orden {"accion":"prueba_arrastre"}): la ventana se lleva en una curva
// como si la arrastraran (sube, va y vuelve, sacudón) y al final se suelta con impulso y cae.
let pruebaArrastre = null;
function iniciarPruebaArrastre(seg) {
 if (modo === 'sentada') levantarse();
 pruebaArrastre = { t0: performance.now() / 1000, x0: win.x, y0: win.y, dur: seg || 3.2, px: win.x, py: win.y, pt: performance.now() / 1000 };
 modo = 'agarrada'; sorpresa = 1; gesto = null;
 J.log('prueba de arrastre');
}
function pasoPruebaArrastre(ahora) {
 const p = pruebaArrastre, u = (ahora - p.t0) / p.dur;
 const a = win.area, alcance = Math.min(260, a.width * 0.12);
 if (u >= 1) {
 pruebaArrastre = null;
 const dt = Math.max(0.016, ahora - p.pt);
 vx = (win.x - p.px) / dt; vy = (win.y - p.py) / dt;
 modo = 'cayendo';
 return;
 }
 const sube = Math.min(1, u / 0.2); // la levantan
 const x = p.x0 + alcance * Math.sin(u * Math.PI * 2.5) * Math.min(1, u * 3); // va y vuelve, cada vez más rápido al final
 const y = p.y0 - 170 * (sube * sube * (3 - 2 * sube)) + 25 * Math.sin(u * Math.PI * 6) * u;
 p.px = win.x; p.py = win.y; p.pt = ahora;
 win.x = x; win.y = y;
 J.mover(Math.round(x), Math.round(y));
}

// ------------------------------------------------------------------ menú (negro con celeste)
const TAM_NOMBRES = { chico: 'Chica', mediano: 'Mediana', grande: 'Grande' };
function cerrarMenu() { J.menuCerrar(); }
window.addEventListener('contextmenu', async e => {
 e.preventDefault();
 if (!opaco(e.clientX, e.clientY)) return;
 const v = await refrescarVentana();
 const items = [
 // panel ordenado (26-10, "_antes_panel"): gestos y tamaño juntos en un submenú cada uno
 ['Gestos ▸', () => pintarMenu([
 ['Saludar', () => hacerGesto('saludar', 2.4)],
 ['Pasear', () => pasear(true)],
 ['Bailar', () => empezarBaile()],
 modo === 'sentada' ? ['Levantarse', () => levantarse()] : ['Sentarse', () => sentarse(0)],
 ['Quedarse quieta', () => { quieta = !quieta; J.guardar({ quieta }); }, quieta],
 '-', ['‹ Volver', () => menu.dispatchEvent(new Event('volver'))],
 ], posMenu.x, posMenu.y)],
 // modo chibi: Claudia chiquitita en imágenes 2D (gasta mucho menos); se guarda en config.json ("avatar_chibi")
 ['Tamaño ▸', () => pintarMenu([
 ['Normal (Claudia 3D)', () => { }, true],
 ['Chibi', () => aChibi(true)],
 '-',
 ...Object.keys(TAM_NOMBRES).map(k => [TAM_NOMBRES[k], () => J.tamano(k), v && v.tamano === k]),
 '-', ['‹ Volver', () => menu.dispatchEvent(new Event('volver'))],
 ], posMenu.x, posMenu.y)],
 '-',
 // Personaje (26-10): quién es (Claudia se ve solo en chibi; en 3D sigue el modelo de Claudia), aparte la personalidad
 ['Personaje ▸', () => pintarMenu([
 ['Claudia', () => J.aClaudia('personaje_claude'), menuPersonaje === 'claude' || menuPersonaje === 'claudia'],
 '-', ['‹ Volver', () => menu.dispatchEvent(new Event('volver'))],
 ], posMenu.x, posMenu.y)],
 // Idioma (27-10): en qué idioma habla el personaje puesto (en japonés el globo muestra el español)
 // 14-12 (_antes_femme_avatar): Claudia es SOLO japonés (idiomas ('ja',)): sin menú de idioma, como en el de Claudia.
 ...(menuPersonaje === 'claudia' ? [] : [['Idioma ▸', () => pintarMenu([
 ['Español', () => J.aClaudia('idioma_es'), menuIdioma !== 'ja'],
 ['Japonés (globo con traducción)', () => J.aClaudia('idioma_ja'), menuIdioma === 'ja'],
 '-', ['‹ Volver', () => menu.dispatchEvent(new Event('volver'))],
 ], posMenu.x, posMenu.y)]]),
 // 27-10 ("_antes_menu_personaje"): con Claudia no salen las personalidades de Claudia (elegir una la devolvía a Claudia)
 // 05-11 (_antes_pers_overlord): Claudia y Claudia con Normal / Tsundere / Sensei (Claudia sin menú)
 // 05-11 (_antes_imgs_overlord): sin las de config.json "personalidades_borrador" (sin ninguna, sin el submenú)
 ...(['claudia', 'claudia', 'claudia', 'claude'].includes(menuPersonaje) ? (pjPersActivas(v, menuPersonaje).length ? [['Personalidad ▸', () => pintarMenu([
 ...PERS_PJ_MENU
 .filter(([k]) => k === 'normal' || pjPersActivas(v, menuPersonaje).includes(k)).map(([k, t]) =>
 [t, () => J.aClaudia('personalidad_' + k), menuPjPers === k]),
 '-', ['‹ Volver', () => menu.dispatchEvent(new Event('volver'))],
 ], posMenu.x, posMenu.y)]] : []) : ['claudia', 'claudia'].includes(menuPersonaje) ? [] : menuPersonaje !== 'claudia' ? [['Personalidad de Claudia ▸', () => pintarMenu([
 ...[['normal', 'Normal'], ['tsundere', 'Tsundere'], ['yandere', 'Yandere'], ['brujita', 'Brujita'], ['sensei', 'Sensei'], ['kuudere', 'Kuudere'], ['genki', 'Genki'], ['mayordoma', 'Mayordoma']].map(([k, t]) =>
 [t, () => J.aClaudia('personalidad_' + k), menuPersonalidad === k]),
 '-', ['‹ Volver', () => menu.dispatchEvent(new Event('volver'))],
 ], posMenu.x, posMenu.y)]] : [['Personalidad ▸', () => pintarMenu([ // 04-11: personalidades de Claudia
 ...[['normal', 'Normal'], ['tsundere', 'Tsundere'], ['yandere', 'Yandere'], ['brujita', 'Brujita'], ['kuudere', 'Kuudere'], ['genki', 'Genki'], ['mayordoma', 'Mayordoma']].map(([k, t]) =>
 [t, () => J.aClaudia('personalidad_' + k), false]),
 '-', ['‹ Volver', () => menu.dispatchEvent(new Event('volver'))],
 ], posMenu.x, posMenu.y)], ['Modo sensei', () => J.aClaudia(menuSensei ? 'sensei_no' : 'sensei_si'), menuSensei]]), // 30-10: Claudia sensei
 // submenú: en qué pantalla vive Claudia
 ['Pantalla de Claudia ▸', () => pintarMenu([
 ['Pantalla 1', () => J.pantalla('1'), v && v.modoPantalla === '1'],
 ['Pantalla 2', () => J.pantalla('2'), v && v.modoPantalla === '2'],
 ['Ambas pantallas', () => J.pantalla('ambas'), v && v.modoPantalla === 'ambas'],
 '-', ['‹ Volver', () => menu.dispatchEvent(new Event('volver'))],
 ], posMenu.x, posMenu.y)],
 '-',
 // Claudia y Claudia son un solo programa: los ajustes de Claudia abren el mismo menú del ícono junto al reloj
 ['Escuchar ahora', () => J.aClaudia('escuchar')],
 ['Escribirle a Claudia…', () => J.escribir && J.escribir()], // 26-10: cuadro de texto (Ctrl+Alt+K)
 ['Historial de la conversación', () => J.aClaudia('historial')], // 11-11: recuadro de historial (historial.html)
 ['Calendario', () => J.aClaudia('calendario')], // 19-11: calendario del PC (calendario.html, semana.py)
 ['Ajustes de Claudia…', () => J.aClaudia('menu')],
 ['Reiniciar Claudia', () => J.aClaudia('reiniciar_avatar')],
 '-',
 ['Ocultar Claudia', () => J.ocultar()],
 ['Apagar todo (Claudia y Claudia)', () => J.aClaudia('apagar')],
 ];
 posMenu = { x: e.clientX, y: e.clientY, items };
 pintarMenu(items, e.clientX, e.clientY);
});
let posMenu = { x: 0, y: 0, items: [] };
menu.addEventListener('volver', () => pintarMenu(posMenu.items, posMenu.x, posMenu.y));
// Dibuja el menú (también los submenús, que reemplazan la lista; las opciones con ▸ o ‹ no lo cierran).
// El menú va en su propia ventana (menu.html, main.js -> abrirMenuWin): dentro de la ventana de Claudia salía cortado.
let accionesMenu = [];
function pintarMenu(items, cx, cy) {
 accionesMenu = [];
 const lista = items.map(it => it === '-' ? '-' : { t: (typeof window.t === 'function' ? window.t(it[0]) : it[0]), m: !!it[2], i: accionesMenu.push(it[1]) - 1, sigue: /[▸‹]/.test(it[0]) });
 J.menuAbrir({ items: lista, x: cx, y: cy });
}
J.alMenuElegido(i => { const f = accionesMenu[i]; if (f) f(); });
// (ya no se cierra con 'blur': al abrirse, el menú toma el foco; se cierra solo al hacer clic en otra parte)

// ------------------------------------------------------------------ animación por código
const suave = (a, b, k) => a + (b - a) * k;
const actual = {}; // hueso -> [x, y, z] suavizados
const DEDOS = [];
for (const lado of ['left', 'right']) for (const d of ['Index', 'Middle', 'Ring', 'Little']) for (const p of ['Proximal', 'Intermediate', 'Distal']) DEDOS.push(lado + d + p);
const HUESOS = ['hips', 'spine', 'chest', 'upperChest', 'neck', 'head', 'leftShoulder', 'rightShoulder', 'leftUpperArm', 'leftLowerArm',
 'leftHand', 'rightUpperArm', 'rightLowerArm', 'rightHand', 'leftUpperLeg', 'leftLowerLeg', 'leftFoot', 'rightUpperLeg',
 'rightLowerLeg', 'rightFoot', ...DEDOS];
let fasePaso = 0, pesoCaminar = 0, mezclaHabla = 0, giroActual = 0, inclinacion = 0, velInclinacion = 0, boca = 0;
let proximoParpadeo = 2, parpadeo = 0, exprFeliz = 0, exprRelax = 0, exprSorpresa = 0;
let mirarYaw = 0, mirarPitch = 0, vistazo = { yaw: 0, pitch: 0, hasta: 0 }, sonrisa = 0, proximaSonrisa = 8;
let vxVentana = 0, vyVentana = 0, axVentana = 0, ayVentana = 0, xVentanaAnt = null, yVentanaAnt = null;
let agache = 0, vida = 1, quietoHasta = 0, faseResp = 0, faseCanto = 0, pasoHz = PASO_HZ, ultimaAccion = '';
let ojoYaw = 0, ojoPitch = 0, objAnt = 0, segundoParpadeo = 0, durParpadeo = 0.14;
const tmpE = new THREE.Euler(), tmpQ = new THREE.Quaternion();
// Rapidez con que cada hueso sigue su pose: la cadera primero y las manos/cabeza al final (superposición natural)
const RAPIDEZ = { hips: 6, leftUpperLeg: 7, rightUpperLeg: 7, leftLowerLeg: 7, rightLowerLeg: 7, leftFoot: 7, rightFoot: 7,
 spine: 5, chest: 4.4, upperChest: 4, leftShoulder: 3.8, rightShoulder: 3.8, leftUpperArm: 3.5, rightUpperArm: 3.5,
 leftLowerArm: 3.0, rightLowerArm: 3.0, leftHand: 2.6, rightHand: 2.6, neck: 3.2, head: 2.8 };
const pend = { th: 0, w: 0 }; // ángulo y velocidad del péndulo al colgar
// velocidad y aceleración de la ventana en la pantalla (px/s y px/s²), filtradas para que no tiriten
function moverVentanaFisica(dt) {
 if (dt <= 0) return;
 if (xVentanaAnt === null) { xVentanaAnt = win.x; yVentanaAnt = win.y; return; }
 const k = 1 - Math.exp(-dt * 10), ka = 1 - Math.exp(-dt * 7);
 const nvx = suave(vxVentana, (win.x - xVentanaAnt) / dt, k), nvy = suave(vyVentana, (win.y - yVentanaAnt) / dt, k);
 axVentana = suave(axVentana, (nvx - vxVentana) / dt, ka); ayVentana = suave(ayVentana, (nvy - vyVentana) / dt, ka);
 vxVentana = nvx; vyVentana = nvy; xVentanaAnt = win.x; yVentanaAnt = win.y;
}
const tmpGrav = new THREE.Vector3();

// ---- ruido suave: suma de senos con frecuencias que no son múltiplos y fase al azar (nunca se repite igual)
const FASES = Array.from({ length: 64 }, () => Math.random() * 1000);
function ruido(t, i) {
 const f = FASES[i % 64];
 return Math.sin(t * 0.613 + f) * 0.5 + Math.sin(t * 1.371 + f * 1.7) * 0.3 + Math.sin(t * 2.897 + f * 2.3) * 0.2;
}
const lim01 = u => Math.max(0, Math.min(1, u));
const easeInOut = u => (u = lim01(u), u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2);
const easeOutBack = u => { u = lim01(u); const c1 = 1.2, c3 = c1 + 1; return 1 + c3 * Math.pow(u - 1, 3) + c1 * Math.pow(u - 1, 2); };
// Curva de un gesto (0 a 1): anticipación (va un poquito al revés), sube con una leve pasada,
// se mantiene, vuelve con ease-in-out y se asienta con un rebotecito chico.
function curvaGesto(u, ant = 0.1, sube = 0.3, baja = 0.75) {
 if (u <= 0 || u >= 1) return 0;
 if (u < ant) return -0.12 * Math.sin(u / ant * Math.PI);
 if (u < sube) return easeOutBack((u - ant) / (sube - ant));
 if (u < baja) return 1;
 const fin = 0.94;
 if (u < fin) return 1 - easeInOut((u - baja) / (fin - baja));
 return -0.05 * Math.sin((u - fin) / (1 - fin) * Math.PI);
}
// Valores pensados para el lado derecho; para el izquierdo se reflejan (y, z cambian de signo)
const espejo = (v, lado) => lado > 0 ? v : [v[0], -v[1], -v[2]];
const nombreLado = (n, lado) => (lado > 0 ? 'right' : 'left') + n;

// Hacia dónde mira: al mouse si se movió hace poco; si no, vistazos tranquilos (o el gesto "mirar alrededor").
function objetivoMirada(t) {
 if (modo === 'caminando') return [0, 0.05];
 const fa = faseActual();
 if (fa === 'escuchando') return [0.04 * ruido(t * 0.3, 38), 0.02]; // la están llamando: mira a la cámara
 if (modo === 'bailando') return [0.15 * ruido(t * 0.4, 39), -0.03];
 if (gesto && gesto.nombre === 'mirarAlrededor') {
 const u = (t - gesto.t0) / gesto.dur, l = gesto.lado;
 if (u < 0.38) return [-0.5 * l * gesto.amp, -0.05];
 if (u < 0.78) return [0.45 * l * gesto.amp, 0.04];
 return [0, 0];
 }
 const cx = win.x + ancho / 2, cy = win.y + pixelY(altoCabeza + 0.08);
 const dx = cursor.x - cx, dy = cursor.y - cy;
 if (t - cursor.t < 6 && Math.hypot(dx, dy) < 1800) {
 return [Math.max(-0.55, Math.min(0.55, Math.atan2(dx, 700) * 0.9)), Math.max(-0.25, Math.min(0.3, Math.atan2(dy, 700) * 0.6))];
 }
 if (t > vistazo.hasta) {
 const quieta = Math.random() < 0.5;
 vistazo = { yaw: quieta ? 0 : (Math.random() - 0.5) * 0.6, pitch: (Math.random() - 0.4) * 0.14, hasta: t + 1.8 + Math.random() * 5.5 };
 }
 return [vistazo.yaw, vistazo.pitch];
}

// Golpecitos al hablar: resortes amortiguados que se disparan con el ritmo de la voz (no un loop)
// Claudia no manda el volumen de la voz mientras habla (nivel = 0), así que el ritmo se arma solo:
// sílabas a intervalos irregulares, frases de 1,5 a 4 s y pausas entre frases. Cada frase elige otro gesto de manos.
const manos = { left: { cierre: 0.24, abre: 0, indice: null }, right: { cierre: 0.24, abre: 0, indice: null } };
const cabeceo = { x: 0, v: 0 }, manoHabla = { x: 0, v: 0, lado: 1 }, asiente = { x: 0, v: 0 };
let nivelLento = 0, ultimoGolpe = 0, silaba = 0, proximaSilaba = 0, finFrase = 0, finPausa = 0;
let gestoFrase = 'nada', gestoFraseAnt = '', proximoAsentir = 0, faseAnt = 'esperando', manoEscucha = 'juntas', nivelMicVisto = -9;
const GESTOS_FRASE = ['derecha', 'izquierda', 'ambas', 'palmas', 'nada', 'señalar'];
function resorte(r, dt, k = 110, c = 13) { r.v += (-k * r.x - c * r.v) * dt; r.x += r.v * dt; }
function golpe(fuerza) {
 cabeceo.v += 2.4 * fuerza;
 if (Math.random() < 0.55) manoHabla.v += 4 * fuerza;
}
function ritmoVoz(t, dt, f) {
 nivelLento = suave(nivelLento, nivel, 1 - Math.exp(-dt * 2.5));
 if (f === 'hablando') {
 if (nivel > 0.02) { // si algún día llega el volumen real, se usa
 if (nivel - nivelLento > 0.1 && t - ultimoGolpe > 0.22 + Math.random() * 0.25) { ultimoGolpe = t; golpe((0.5 + 0.5 * Math.random()) * Math.min(1, 0.4 + nivel)); }
 } else if (t > finFrase && t > finPausa) { // empieza una frase nueva, con otro gesto
 finFrase = t + 1.5 + Math.random() * 2.5; finPausa = finFrase + 0.35 + Math.random() * 0.7;
 const ops = GESTOS_FRASE.filter(g => g !== gestoFraseAnt);
 gestoFrase = ops[Math.floor(Math.random() * ops.length)]; gestoFraseAnt = gestoFrase;
 manoHabla.lado = gestoFrase === 'izquierda' ? -1 : 1;
 } else if (t < finFrase && t > proximaSilaba) { // sílaba
 proximaSilaba = t + 0.13 + Math.random() * 0.22;
 silaba = 0.5 + 0.5 * Math.random();
 if (Math.random() < 0.3) golpe(0.4 + 0.6 * Math.random());
 }
 } else { finFrase = 0; finPausa = 0; }
 silaba = Math.max(0, silaba - dt * 6);
 // tomando la indicación: asiente al ritmo de tu voz (nivel del micrófono); si no llega nivel, de a poco al azar
 if (f === 'escuchando') {
 if (nivel > 0.12) nivelMicVisto = t;
 if (nivel > 0.12 && nivel - nivelLento > 0.08 && t - ultimoGolpe > 0.38 + Math.random() * 0.3) {
 ultimoGolpe = t; asiente.v += 0.9 + 1.4 * Math.min(1, nivel); proximoAsentir = t + 1.5;
 } else if (t - nivelMicVisto > 1.5 && t > proximoAsentir) { proximoAsentir = t + 1.1 + Math.random() * 2.2; asiente.v += 1.0 + Math.random() * 1.0; }
 }
 const sub = Math.max(1, Math.ceil(dt / 0.01));
 for (let i = 0; i < sub; i++) { resorte(cabeceo, dt / sub); resorte(manoHabla, dt / sub, 70, 10); resorte(asiente, dt / sub, 60, 9); }
}
// Al cambiar la fase de Claudia: si empieza a escucharla (la llamaron), reacciona con un sobresalto alegre
function cambioDeFase(t, f) {
 if (f === faseAnt) return;
 if (f === 'escuchando' && (faseAnt === 'esperando' || faseAnt === 'cargando') && modo !== 'agarrada' && modo !== 'cayendo') {
 if (modo === 'caminando') { modo = 'parada'; cambiarModo('parada'); }
 // provisoria (hay voz, pero aún no se sabe si dijeron "Claudia"): atenta, sin levantarse ni sobresalto;
 // eso llega con el evento "despierta" cuando Claudia confirma el nombre
 if (!provisoria) {
 if (modo === 'sentada') levantarse();
 if (!gesto || gesto.nombre !== 'despertar') { hacerGesto('despertar', 1.5, Math.random() < 0.7 ? 1 : -1); gesto.oreja = Math.random() < 0.5; }
 }
 // mano en la oreja o manos juntas (el mentón queda para "pensando", así no se confunden)
 manoEscucha = Math.random() < 0.55 ? 'oreja' : 'juntas';
 }
 if (f === 'hablando') { finFrase = 0; finPausa = 0; }
 faseAnt = f;
}

// ------------------------------------------------------------------ baile
// 4 coreografías cortas (16 tiempos, ~8 s a 110-120 BPM). Cada vez salen distintas: tempo, amplitud,
// lado y "swing" al azar. Rebote en cada tiempo (rodillas), anticipación antes de los acentos y follow-through
// (torso, hombros, codos y muñecas llegan después de la cadera). Nunca dos veces seguidas la misma.
const COREOS = ['pop', 'lateral', 'brazosArriba', 'idol'];
let baile = null, coreoAnt = '', giroBaile = 0, guino = 0, desplazaBaile = 0, proximoBaileMusica = 0, musicaSonando = false;
// Bailes de captura de movimiento real (mocap.js): son los que se eligen al azar. Las coreografías hechas por
// código (COREOS) quedan solo si se piden por nombre.
const cacheMocap = {};
let mocapAnt = '', mocapPose = null, cargandoMocap = false;
const poseMocap = { q: {}, cad: new THREE.Vector3() };
async function empezarMocap(nombre) {
 if (cargandoMocap) return;
 const ops = Object.keys(BAILES).filter(n => n !== mocapAnt);
 const n = BAILES[nombre] ? nombre : ops[Math.floor(Math.random() * ops.length)];
 mocapAnt = n;
 try {
 cargandoMocap = true;
 if (!cacheMocap[n]) {
 const texto = await J.bvh(BAILES[n].archivo);
 if (!texto) throw new Error('no encontré ' + BAILES[n].archivo);
 cacheMocap[n] = prepararBaile(texto, vrm, Object.assign({ caderaBase }, BAILES[n]));
 }
 } catch (e) { J.log('baile mocap falló: ' + e); cargandoMocap = false; return empezarBaile(COREOS[Math.floor(Math.random() * COREOS.length)]); }
 cargandoMocap = false;
 if (modo === 'agarrada' || modo === 'cayendo') return;
 if (modo === 'sentada') levantarse();
 const m = cacheMocap[n];
 baile = { coreo: 'mocap', mocap: m, t0: performance.now() / 1000 + 0.1, total: duracionBaile(m), velocidad: 0.95 + 0.1 * Math.random() };
 gesto = null; modo = 'bailando';
 J.log('baile ' + m.nombre + ' (' + baile.total.toFixed(1) + ' s)');
}
function empezarBaile(nombre) {
 if (modo === 'agarrada' || modo === 'cayendo') return;
 if (!COREOS.includes(nombre)) return empezarMocap(nombre);
 if (modo === 'sentada') levantarse();
 const ops = COREOS.filter(c => c !== coreoAnt);
 const coreo = COREOS.includes(nombre) ? nombre : ops[Math.floor(Math.random() * ops.length)];
 coreoAnt = coreo;
 const r = Math.random;
 baile = { coreo, t0: performance.now() / 1000 + 0.35, bpm: 110 + r() * 10, tiempos: 16, amp: 0.85 + 0.3 * r(),
 lado: r() < 0.5 ? 1 : -1, swing: 0.04 * r(), semilla: Math.floor(r() * 40) };
 gesto = null; modo = 'bailando';
 J.log('baile ' + coreo + ' ' + baile.bpm.toFixed(0) + ' bpm');
}
function terminarBaile() {
 baile = null; giroBaile = 0; guino = 0; mocapPose = null;
 if (modo === 'bailando') { modo = 'parada'; cambiarModo('parada'); }
 quietoHasta = performance.now() / 1000 + 2 + Math.random() * 2;
}
// pulso de rebote: baja rápido en el tiempo y sube lento (no es un seno parejo)
const rebote = (b) => { const fr = b - Math.floor(b); return fr < 0.18 ? Math.sin(fr / 0.18 * Math.PI / 2) : Math.pow(1 - (fr - 0.18) / 0.82, 1.6); };
// vaivén de un lado a otro que llega a cada lado justo en el tiempo y se queda un poco ("ease")
const vaiven = (b, cada = 1) => { const u = b / cada, n = Math.floor(u), fr = u - n; const s = n % 2 ? 1 : -1; return s * (1 - 2 * easeInOut(lim01((fr - 0.15) / 0.7))) * -1; };

function bailar(P, t, dt) {
 const set = (n, x = 0, y = 0, z = 0) => { P[n] = [x, y, z]; };
 const suma = (n, x = 0, y = 0, z = 0) => { const p = P[n]; p[0] += x; p[1] += y; p[2] += z; };
 const brazo = (l, ua, la, ha) => {
 if (ua) set(nombreLado('UpperArm', l), ...espejo(ua, l));
 if (la) set(nombreLado('LowerArm', l), ...espejo(la, l));
 if (ha) set(nombreLado('Hand', l), ...espejo(ha, l));
 };
 if (baile.coreo === 'mocap') {
 // baile real: entra y sale mezclándose suave con la pose de reposo
 const B = baile, tt = Math.max(0, (t - B.t0) * B.velocidad);
 const w = easeInOut(lim01(tt / 0.7)) * (1 - easeInOut(lim01((tt - B.total + 0.9) / 0.9)));
 cuadroBaile(B.mocap, tt, poseMocap);
 mocapPose = { q: poseMocap.q, cad: poseMocap.cad, w };
 giroBaile = 0; guino = 0; desplazaBaile = 0; agache = 0;
 if (tt > B.total) terminarBaile();
 return;
 }
 const B = baile, A = B.amp, L = B.lado;
 let b = (t - B.t0) * B.bpm / 60;
 if (b < 0) b = 0;
 b += B.swing * Math.sin(b * Math.PI); // un poquito de swing
 const n = Math.floor(b), k = rebote(b); // k: rebote de este tiempo (0..1)
 const entra = easeInOut(lim01(b / 1.2)), sale = 1 - easeInOut(lim01((b - B.tiempos + 0.6) / 0.6));
 const w = entra * sale * A; // entra y sale suave del baile
 const ru = (f, i) => ruido(t * f, B.semilla + i);
 // base común: rodillas que rebotan, tobillos que compensan, cadera que baja (lo hace "agache")
 const rod = (0.14 + 0.3 * k) * w;
 const piernas = (lI, lD) => { // lI/lD: cuánto se levanta cada pierna (0..1)
 set('leftUpperLeg', -rod * 0.5 - 0.35 * lI * w, 0, 0); set('rightUpperLeg', -rod * 0.5 - 0.35 * lD * w, 0, 0);
 set('leftLowerLeg', rod + 0.7 * lI * w, 0, 0); set('rightLowerLeg', rod + 0.7 * lD * w, 0, 0);
 set('leftFoot', -rod * 0.5 + 0.2 * lI * w, 0, 0); set('rightFoot', -rod * 0.5 + 0.2 * lD * w, 0, 0);
 };
 piernas(0, 0);
 suma('spine', 0.04 * k * w, 0, 0); suma('chest', 0.03 * rebote(b - 0.08) * w, 0, 0); // el torso llega después
 set('neck', 0.04 * rebote(b - 0.15) * w, 0, 0); set('head', 0.06 * rebote(b - 0.2) * w, 0, 0);
 suma('leftShoulder', 0, 0, 0.05 * rebote(b - 0.1) * w); suma('rightShoulder', 0, 0, -0.05 * rebote(b - 0.1) * w);
 giroBaile = 0; guino = 0; desplazaBaile = 0; agache = 1;

 if (B.coreo === 'pop') {
 // balanceo pop con palmas: la cadera va de lado a lado cada 2 tiempos, palmas en los tiempos 2 y 4
 const v = vaiven(b, 2) * L, vT = vaiven(b - 0.15, 2) * L, vH = vaiven(b - 0.3, 2) * L;
 suma('hips', 0, 0.1 * v * w, 0.15 * v * w);
 suma('leftUpperLeg', 0, 0, -0.15 * v * w); suma('rightUpperLeg', 0, 0, -0.15 * v * w);
 suma('leftFoot', 0, 0, 0.1 * v * w); suma('rightFoot', 0, 0, 0.1 * v * w);
 suma('spine', 0, -0.05 * vT * w, -0.08 * vT * w); suma('chest', 0, -0.04 * vH * w, -0.05 * vH * w);
 set('head', 0.06 * rebote(b - 0.2) * w, 0.06 * vH * w, 0.1 * vH * w);
 // palmas: las manos se juntan adelante del pecho en el tiempo impar y se separan entre medio
 const fr = (b + 1) % 2, palma = Math.exp(-Math.pow((fr - 1) * 3.2, 2)); // pico en los tiempos 1, 3, 5...
 const ant = Math.exp(-Math.pow((fr - 0.7) * 6, 2)) * 0.25; // se abren un poco antes (anticipación)
 for (const l of [1, -1]) {
 brazo(l, [-0.35 * w, (0.3 + 0.5 * palma - ant) * w, 1.1 - 0.1 * w], [0, (0.75 + 0.45 * palma) * w + 0.3, 0], [0.2 * palma * w, 0.15, 0]);
 const m = manos[l > 0 ? 'right' : 'left']; m.cierre = 0.12; m.abre = 0.3;
 }
 } else if (B.coreo === 'lateral') {
 // paso lateral: pisa a un lado, junta el otro pie (levanta la pierna libre), brazos al revés; giro completo en 11-13
 const ciclo = Math.floor(b / 2) % 2 ? -L : L, fr2 = (b % 2) / 2;
 const libre = Math.sin(lim01((fr2 - 0.1) / 0.6) * Math.PI); // la pierna libre sube y baja
 const desplaza = (Math.floor(b / 2) % 2 ? 1 : -1) * (1 - 2 * easeInOut(lim01(fr2 / 0.5))) * L;
 if (ciclo > 0) piernas(libre, 0); else piernas(0, libre);
 suma('hips', 0, 0.06 * desplaza * w, 0.12 * desplaza * w);
 suma('leftFoot', 0, 0, 0.1 * desplaza * w); suma('rightFoot', 0, 0, 0.1 * desplaza * w);
 suma('spine', 0, -0.04 * desplaza * w, -0.08 * desplaza * w); suma('chest', 0, -0.06 * desplaza * w, -0.04 * desplaza * w);
 desplazaBaile = 0.1 * desplaza * w;
 const bz = Math.sin(b * Math.PI - 0.4) * w; // brazos con retraso
 brazo(1, [-0.2 - 0.35 * bz, 0.15, 1.0], [0, 0.9 + 0.2 * Math.max(0, bz), 0], [0, 0, 0.15 * bz]);
 brazo(-1, [-0.2 + 0.35 * bz, 0.15, 1.0], [0, 0.9 + 0.2 * Math.max(0, -bz), 0], [0, 0, -0.15 * bz]);
 if (b > 11 && b < 13.5) { // giro con brazos recogidos
 const u = easeInOut((b - 11) / 2.5);
 giroBaile = L * u * Math.PI * 2;
 for (const l of [1, -1]) brazo(l, [-0.6, 0.6, 1.0], [0, 1.8, 0], [0, 0, 0]);
 }
 } else if (B.coreo === 'brazosArriba') {
 // brazos arriba al ritmo: puños que suben alternados en cada tiempo; al final ambos arriba de lado a lado
 const v = vaiven(b, 2) * L;
 suma('hips', 0, 0.05 * v * w, 0.08 * v * w);
 suma('spine', 0, 0, -0.05 * vaiven(b - 0.15, 2) * L * w);
 for (const l of [1, -1]) {
 const mio = (n % 2 === 0) === (l === L);
 const sube = mio ? Math.sin(lim01((b - n) / 0.55) * Math.PI) : 0; // golpe arriba y baja
 const sube2 = b > 12 ? 1 : 0;
 const arriba = Math.max(sube, sube2) * w;
 brazo(l, [-0.25 - 0.1 * arriba, 0.35, 1.05 - 1.6 * arriba], [0, 0.6 + 0.3 * arriba, -0.35 * arriba], [0, 0, -0.2 * arriba]);
 suma(nombreLado('Shoulder', l), ...espejo([0, 0, -0.12 * arriba], l));
 const m = manos[l > 0 ? 'right' : 'left']; m.cierre = b > 12 ? 0.1 : 0.85; m.abre = b > 12 ? 0.8 : 0;
 }
 if (b > 12) { const s = vaiven(b, 1) * w; suma('chest', 0, 0, -0.08 * s); suma('head', 0, 0, 0.1 * s);
 suma('rightUpperArm', 0, 0, 0.15 * s); suma('leftUpperArm', 0, 0, 0.15 * s); }
 suma('head', -0.08 * Math.max(0, w) * (b > 12 ? 1 : 0.4), 0, 0); // mira un poco arriba
 } else if (B.coreo === 'idol') {
 // pasos idol: punta adelante alternada, mano "kira" junto a la cara, vuelta corta y pose final con guiño
 const fin = b > 13;
 const pie = n % 2 === 0 ? 1 : -1;
 const punta = Math.sin(lim01((b - n) / 0.7) * Math.PI) * (fin ? 0 : 1);
 if (pie > 0) { suma('leftUpperLeg', -0.25 * punta * w, 0, -0.06 * punta * w); suma('leftFoot', 0.35 * punta * w, 0, 0); }
 else { suma('rightUpperLeg', -0.25 * punta * w, 0, 0.06 * punta * w); suma('rightFoot', 0.35 * punta * w, 0, 0); }
 const v = vaiven(b, 1) * L;
 suma('hips', 0, 0.05 * v * w, 0.06 * v * w); suma('chest', 0, 0, -0.05 * vaiven(b - 0.15, 1) * L * w);
 set('head', 0.04 * rebote(b - 0.2) * w, 0.05 * v * w, 0.14 * vaiven(b - 0.3, 2) * L * w);
 // mano junto a la cara con el signo de paz (índice y medio abiertos), cambia de mano cada 4 tiempos
 const lm = Math.floor(b / 4) % 2 ? -L : L;
 if (!fin) {
 brazo(lm, [-0.5, 0.65, 0.45], [0, 1.1, -1.25], [0, -0.2, -0.3]);
 brazo(-lm, [-0.25, 0.2, 1.05], [0, 0.8, 0], [0, 0, 0.1 * v]);
 const m = manos[lm > 0 ? 'right' : 'left']; m.cierre = 0.85; m.indice = 0.02; m.medio = 0.02; m.abre = 0.7;
 }
 if (b > 9 && b < 11) giroBaile = L * Math.sin(easeInOut((b - 9) / 2) * Math.PI) * 0.9; // media vuelta y vuelve
 if (fin) {
 // pose final: una mano con el signo de paz junto a la cara, la otra en la cintura, cabeza ladeada y guiño
 const e = easeOutBack(lim01((b - 13) / 0.8)) * w;
 brazo(L, [-0.5 * e, 0.65 * e, 1.1 - 0.65 * e], [0, 1.1 * e, -1.25 * e], [0, -0.2 * e, -0.3 * e]);
 brazo(-L, [0.15 * e, -0.1 * e, 1.1 - 0.35 * e], [0, -0.35 * e, 1.5 * e], [0, 0, 0.4 * e]);
 suma('hips', 0, 0, 0.08 * L * e); suma('spine', 0, 0, -0.06 * L * e); suma('head', 0.03, 0, -0.2 * L * e);
 suma(nombreLado('UpperLeg', -L), -0.12 * e, 0, 0); suma(nombreLado('LowerLeg', -L), 0.25 * e, 0, 0);
 const m = manos[L > 0 ? 'right' : 'left']; m.cierre = 0.85; m.indice = 0.02; m.medio = 0.02; m.abre = 0.7;
 guino = e;
 }
 }
 if (b > B.tiempos) terminarBaile();
}

function pose(t, dt, f) {
 const P = {};
 const set = (n, x = 0, y = 0, z = 0) => { P[n] = [x, y, z]; };
 const suma = (n, x = 0, y = 0, z = 0) => { const p = P[n]; p[0] += x; p[1] += y; p[2] += z; };
 HUESOS.forEach(n => set(n));
 // vida: en las pausas quietas casi no se mueve (solo respira)
 const quieta = t < quietoHasta;
 vida = suave(vida, quieta ? 0.3 : 1, 1 - Math.exp(-dt * 1.2));
 // respiración con ritmo que varía un poco
 faseResp += dt * 2 * Math.PI / (3.7 + 0.7 * ruido(t * 0.15, 1));
 const resp = Math.sin(faseResp);
 // el peso pasa de una pierna a otra; cada parte del cuerpo lo sigue con retraso (cadera → torso → hombros → brazos → manos/cabeza)
 const peso = (tt) => ruido(tt * 0.42, 2) * 1.2 * vida;
 const gira = (tt) => ruido(tt * 0.33, 3) * vida;
 const p0 = peso(t), p1 = peso(t - 0.15), p2 = peso(t - 0.3), p3 = peso(t - 0.45), p4 = peso(t - 0.6);
 // cadera: se inclina hacia la pierna con peso y además gira un poco; los tobillos compensan para que los pies queden planos
 const giroCad = 0.06 * gira(t);
 set('hips', 0, giroCad, 0.045 * p0);
 set('leftUpperLeg', -0.02, -giroCad * 0.5, -0.045 * p0); set('rightUpperLeg', -0.02, -giroCad * 0.5, -0.045 * p0);
 set('leftLowerLeg', 0.04 + 0.2 * Math.max(0, p0), 0, 0); set('rightLowerLeg', 0.04 + 0.2 * Math.max(0, -p0), 0, 0);
 set('leftFoot', -0.02 - 0.1 * Math.max(0, p0), 0, 0.045 * p0); set('rightFoot', -0.02 - 0.1 * Math.max(0, -p0), 0, 0.045 * p0);
 // columna en tres partes con curvas distintas: abajo compensa la cadera, arriba sigue la respiración
 set('spine', 0.02 + 0.012 * resp, -giroCad * 0.5 - 0.015 * gira(t - 0.15), -0.03 * p1);
 set('chest', 0.016 * resp, -giroCad * 0.3 - 0.02 * gira(t - 0.3), -0.012 * p2 + 0.01 * ruido(t * 0.37, 27) * vida);
 set('upperChest', 0.014 * resp, 0.015 * ruido(t * 0.29, 28) * vida, -0.01 * p2);
 // hombros que suben y bajan cada uno por su lado (y con la respiración)
 const hI = ruido(t * 0.31, 29) * vida, hD = ruido(t * 0.31, 30) * vida;
 set('leftShoulder', 0, 0.02 * hI, 0.03 + 0.025 * resp + 0.03 * hI + 0.015 * p3);
 set('rightShoulder', 0, -0.02 * hD, -0.03 - 0.025 * resp - 0.03 * hD + 0.015 * p3);
 const bI = ruido(t * 0.5, 4) * vida, bD = ruido(t * 0.5, 5) * vida; // cada brazo con su propio vaivén
 set('leftUpperArm', 0.06 + 0.05 * bI, 0.12, -1.2 - 0.025 * resp + 0.03 * p3 - 0.03 * hI);
 set('rightUpperArm', 0.06 + 0.05 * bD, -0.12, 1.2 + 0.025 * resp + 0.03 * p3 + 0.03 * hD);
 // codos y muñecas sueltos, con su propio retraso
 set('leftLowerArm', 0, -0.36 - 0.1 * ruido(t * 0.45 - 0.5, 6) * vida, 0); set('rightLowerArm', 0, 0.36 + 0.1 * ruido(t * 0.45 - 0.5, 7) * vida, 0);
 set('leftHand', 0.05 * ruido(t * 0.4, 31) * vida, -0.1, -0.14 - 0.06 * p4); set('rightHand', 0.05 * ruido(t * 0.4, 32) * vida, 0.1, 0.14 - 0.06 * p4);
 // dedos: cuánto se cierra cada mano (0 abierta, 1 puño); los gestos lo cambian
 manos.left = { cierre: 0.24 + 0.06 * ruido(t * 0.3, 8), abre: 0, indice: null, medio: null };
 manos.right = { cierre: 0.24 + 0.06 * ruido(t * 0.3, 9), abre: 0, indice: null, medio: null };
 // cuello y cabeza por separado
 set('neck', 0.01 * ruido(t * 0.23, 33) * vida, 0, 0.02 * p3);
 set('head', -0.015 * resp, 0, 0.035 * ruido(t * 0.27, 10) * vida - 0.015 * p4);

 if (modo === 'caminando') {
 // ciclo de caminar lento: muslos alternados, rodilla doblada al llevar la pierna adelante,
 // pie que acompaña, brazos al revés que las piernas (con retraso), cadera que sube y baja
 fasePaso += dt * 2 * Math.PI * pasoHz * pesoCaminar;
 const s = Math.sin(fasePaso), c = Math.cos(fasePaso), A = PASO_AMP * (0.6 + 0.4 * pesoCaminar);
 const sa = Math.sin(fasePaso - 0.35); // brazos llegan un poco después
 const rodIzq = 0.08 + 0.75 * Math.pow(Math.max(0, c), 1.5) * pesoCaminar, rodDer = 0.08 + 0.75 * Math.pow(Math.max(0, -c), 1.5) * pesoCaminar;
 const musIzq = -A * s, musDer = A * s;
 set('leftUpperLeg', musIzq, 0, 0); set('rightUpperLeg', musDer, 0, 0);
 set('leftLowerLeg', rodIzq, 0, 0); set('rightLowerLeg', rodDer, 0, 0);
 set('leftFoot', -0.75 * (musIzq + rodIzq) + 0.05, 0, 0); set('rightFoot', -0.75 * (musDer + rodDer) + 0.05, 0, 0);
 set('hips', 0, 0.07 * s, 0.025 * c); set('spine', 0.06, -0.05 * Math.sin(fasePaso - 0.15), -0.015 * c);
 set('chest', 0.02, -0.04 * Math.sin(fasePaso - 0.25), 0);
 const amB = 0.26 * pesoCaminar * (0.85 + 0.15 * ruido(t * 0.4, 11));
 set('leftUpperArm', amB * sa + 0.05, 0.1, -1.22); set('rightUpperArm', -amB * sa + 0.05, -0.1, 1.22);
 set('leftLowerArm', 0, -0.35 - 0.15 * Math.max(0, -sa), 0); set('rightLowerArm', 0, 0.35 + 0.15 * Math.max(0, sa), 0);
 set('head', -0.03, 0.03 * Math.sin(fasePaso - 0.5), 0.02 * ruido(t * 0.3, 12));
 } else if (modo === 'sentada') {
 // pies que se balancean a destiempo y con ritmo cambiante
 const bal = ruido(t * 1.1, 13), bal2 = ruido(t * 1.1 + 0.7, 14);
 set('hips', 0, 0, 0); set('leftFoot', 0.2, 0, 0); set('rightFoot', 0.2, 0, 0);
 set('leftUpperLeg', -1.45, 0.08, 0); set('rightUpperLeg', -1.45, -0.08, 0);
 set('leftLowerLeg', 1.35 + 0.3 * bal * vida, 0, 0); set('rightLowerLeg', 1.35 + 0.3 * bal2 * vida, 0, 0);
 set('leftUpperArm', -0.35, 0, -1.3); set('rightUpperArm', -0.35, 0, 1.3);
 set('leftLowerArm', 0, -0.5, 0); set('rightLowerArm', 0, 0.5, 0);
 set('spine', 0.08 + 0.02 * resp, 0, 0.02 * ruido(t * 0.3, 15));
 } else if (modo === 'agarrada' || modo === 'cayendo') {
 // colgando: piernas y brazos sueltos que se quedan atrás del balanceo; pataleo lento e irregular
 const atras = Math.max(-0.6, Math.min(0.6, -pend.w * 0.32)), atrasB = Math.max(-0.35, Math.min(0.35, atras));
 const pat = ruido(t * 2.2, 16), pat2 = ruido(t * 2.2, 17);
 const cae = modo === 'cayendo';
 set('hips', 0, 0, 0);
 set('leftUpperLeg', -0.12 + 0.14 * pat, 0, 0.04 + atras * 0.8); set('rightUpperLeg', -0.05 + 0.14 * pat2, 0, -0.04 + atras * 0.8);
 set('leftLowerLeg', 0.35 + 0.2 * Math.max(0, -pat), 0, 0); set('rightLowerLeg', 0.25 + 0.2 * Math.max(0, -pat2), 0, 0);
 set('leftFoot', 0.25, 0, 0); set('rightFoot', 0.25, 0, 0);
 set('leftUpperArm', -0.15, 0.1, (cae ? -0.95 : -1.1) + atrasB); set('rightUpperArm', -0.15, -0.1, (cae ? 0.95 : 1.1) + atrasB);
 set('leftLowerArm', 0, -0.45, 0); set('rightLowerArm', 0, 0.45, 0);
 set('spine', -0.04, 0, atras * 0.25); set('chest', -0.03, 0, atras * 0.15);
 set('head', -0.06, 0, -atras * 0.3);
 }
 // aterrizaje: rodillas que se doblan y vuelven suave (rápido al bajar, lento al subir)
 if (gesto && gesto.nombre === 'aterrizar') {
 const u = (t - gesto.t0) / gesto.dur;
 const e = (u < 0.22 ? Math.sin(u / 0.22 * Math.PI / 2) : 0.5 + 0.5 * Math.cos((u - 0.22) / 0.78 * Math.PI)) * (gesto.fuerza || 0.6);
 set('leftUpperLeg', -0.75 * e, 0, 0); set('rightUpperLeg', -0.75 * e, 0, 0);
 set('leftLowerLeg', 1.45 * e, 0, 0); set('rightLowerLeg', 1.45 * e, 0, 0);
 set('leftFoot', -0.7 * e, 0, 0); set('rightFoot', -0.7 * e, 0, 0);
 set('spine', 0.25 * e, 0, 0); set('head', -0.15 * e, 0, 0);
 P.leftUpperArm[2] += 0.25 * e; P.rightUpperArm[2] -= 0.25 * e;
 agache = e;
 } else agache = 0;

 if (modo === 'bailando' && baile) bailar(P, t, dt);
 // fases de Claudia: escuchar, pensar, hablar y cantar (cuerpo de arriba, varias articulaciones en cadena)
 if (modo !== 'agarrada' && modo !== 'cayendo' && modo !== 'bailando') {
 const brazoA = (l, ua, la, ha) => { // brazo, antebrazo y muñeca de un lado (valores del lado derecho)
 if (ua) set(nombreLado('UpperArm', l), ...espejo(ua, l));
 if (la) set(nombreLado('LowerArm', l), ...espejo(la, l));
 if (ha) set(nombreLado('Hand', l), ...espejo(ha, l));
 };
 if (f === 'escuchando') {
 // tomando la indicación: de frente, inclinada hacia adelante, cabeza ladeada hacia ti y asintiendo
 // con tu voz (resorte "asiente", lo empuja el nivel del micrófono en ritmoVoz)
 suma('spine', 0.09, 0, 0); suma('chest', 0.05, 0, 0); suma('upperChest', 0.03, 0, 0);
 set('neck', 0.05 + asiente.x * 0.06, 0, 0.05);
 set('head', 0.05 + asiente.x * 0.16, 0, 0.13 + 0.03 * ruido(t * 0.4, 18));
 suma('leftShoulder', 0, 0, 0.03); suma('rightShoulder', 0, 0, -0.03);
 if (modo !== 'caminando') {
 if (manoEscucha === 'oreja') { // mano derecha en la oreja (la de la cabeza ladeada), la otra suelta
 brazoA(1, [-0.35, 0.3, 0.35], [0, 2.05, -0.2], [0.1, -0.35, 0.15]);
 manos.right.cierre = 0.15; manos.right.abre = 0.5;
 } else if (manoEscucha === 'juntas') { // manos juntas adelante, dedos entrelazados a medias
 brazoA(1, [-0.4, 0.55, 1.12], [0, 1.35, 0], [0, 0.25, 0.1]);
 brazoA(-1, [-0.4, 0.55, 1.12], [0, 1.35, 0], [0, 0.25, 0.1]);
 manos.left.cierre = manos.right.cierre = 0.45;
 } else { // una mano en el mentón y la otra sostiene el codo
 brazoA(1, [-0.9, 0.35, 1.0], [0, 2.05, 0], [0.1, 0, 0.35]);
 brazoA(-1, [-0.45, 0.5, 1.15], [0, 1.3, 0], [0, 0.15, 0]);
 manos.right.cierre = 0.5; manos.left.cierre = 0.4;
 }
 }
 } else if (f === 'pensando' || f === 'cargando') {
 // mira arriba a un lado, mano en la barbilla y un dedo que tamborilea
 set('head', -0.12, 0.18 * ruido(t * 0.35, 19) + 0.12, -0.15); set('neck', -0.05, 0.05, -0.05);
 suma('chest', -0.02, 0.04, 0); suma('upperChest', -0.02, 0.02, 0);
 if (modo !== 'caminando') {
 brazoA(1, [-0.9, 0.35, 1.0], [0, 2.1, 0], [0.15, 0, 0.3]);
 brazoA(-1, [-0.45, 0.5, 1.15], [0, 1.3, 0], [0, 0.1, 0]); // el otro brazo cruzado bajo el codo
 manos.right.cierre = 0.55; manos.left.cierre = 0.35;
 manos.right.indice = 0.15 + 0.35 * Math.max(0, Math.sin(t * 2 * Math.PI * (2.6 + 0.6 * ruido(t * 0.3, 34)))); // tamborileo
 }
 } else if (f === 'hablando') {
 // microgestos: cabeceos con el ritmo de las sílabas y manos que acompañan cada frase con un gesto distinto
 set('head', 0.03 * ruido(t * 0.8, 20) + cabeceo.x * 0.14, 0.08 * ruido(t * 0.5, 21), 0.06 * ruido(t * 0.6, 22));
 set('neck', cabeceo.x * 0.06, 0.03 * ruido(t * 0.4, 35), 0);
 suma('chest', 0.02 * cabeceo.x, 0, 0); suma('upperChest', 0.015 * cabeceo.x, 0.03 * ruido(t * 0.5, 36), 0);
 if (modo !== 'caminando') {
 const m = Math.max(-0.2, manoHabla.x * 0.3), enFrase = t < finFrase ? 1 : 0.3;
 const explica = (l, k) => { // antebrazo adelante, palma algo hacia arriba, dedos abiertos
 brazoA(l, [-0.2 - 0.2 * m * k, 0.25, 0.85 - 0.2 * m * k], [0, (0.4 + 0.3 * m * k) * enFrase + 0.4 * (1 - enFrase), (-0.95 - 0.35 * m * k) * enFrase], [0, 0.1, -0.3 - 0.3 * m * k]);
 suma(nombreLado('Shoulder', l), ...espejo([0, 0, -0.04 * m * k], l));
 manos[l > 0 ? 'right' : 'left'].cierre = 0.12; manos[l > 0 ? 'right' : 'left'].abre = 0.6;
 };
 if (gestoFrase === 'derecha') explica(1, 1);
 else if (gestoFrase === 'izquierda') explica(-1, 1);
 else if (gestoFrase === 'ambas' || gestoFrase === 'palmas') { explica(1, 0.8); explica(-1, 0.8); if (gestoFrase === 'palmas') { suma('rightHand', 0.3, 0, 0); suma('leftHand', 0.3, 0, 0); } }
 else if (gestoFrase === 'señalar') { // señala con el índice (los otros dedos cerrados)
 brazoA(1, [-0.5 - 0.2 * m, 0.3, 0.6], [0, 0.55 + 0.3 * m, -0.35], [0, 0, -0.1]);
 manos.right.cierre = 0.85; manos.right.indice = 0.02;
 } else { // sin gesto: brazos sueltos con un pequeño golpe de mano
 brazoA(manoHabla.lado, [-0.15 - 0.2 * m, 0, 1.15], [0, 0.5 + 0.5 * m, 0], [0, 0, 0.1 - 0.2 * m]);
 }
 }
 } else if (f === 'cantando') {
 faseCanto += dt * 2 * Math.PI * (0.85 + 0.1 * ruido(t * 0.2, 23));
 const s = Math.sin(faseCanto), s2 = Math.sin(faseCanto - 0.4), s3 = Math.sin(faseCanto - 0.8);
 set('hips', 0, 0.06 * s, 0.05 * s); set('spine', 0, 0, -0.04 * s2); set('chest', 0, 0, -0.03 * s3);
 set('neck', 0, 0, 0.04 * s3); set('head', 0.03, 0, 0.08 * Math.sin(faseCanto - 1.1));
 if (modo !== 'caminando' && modo !== 'sentada') {
 set('leftUpperLeg', 0, 0, -0.04 * s); set('rightUpperLeg', 0, 0, -0.04 * s);
 set('leftFoot', 0, 0, 0.04 * s); set('rightFoot', 0, 0, 0.04 * s);
 }
 brazoA(-1, [-0.3, 0, 0.9 + 0.15 * s2], [0, 0.8, 0], [0, 0, 0.15 * s3]);
 brazoA(1, [-0.3, 0, 0.9 - 0.15 * s2], [0, 0.8, 0], [0, 0, -0.15 * s3]);
 manos.left.abre = manos.right.abre = 0.4;
 }
 }

 // gestos: cada uno con anticipación, subida con leve pasada, mantención y asentamiento;
 // duración, amplitud, lado y ritmo cambian cada vez
 if (gesto && gesto.nombre !== 'aterrizar' && modo !== 'agarrada' && modo !== 'cayendo' && modo !== 'bailando') {
 const g = gesto, tt = t - g.t0, u = tt / g.dur, l = g.lado, A = g.amp;
 const e = curvaGesto(u), eB = curvaGesto(u - 0.04), eM = curvaGesto(u - 0.08); // brazo, antebrazo y mano con retraso
 const mezcla = (n, meta, k) => { const p = P[n]; for (let i = 0; i < 3; i++) p[i] += (meta[i] - p[i]) * k; };
 if (g.nombre === 'saludar' || g.nombre === 'gracias') {
 const ola = Math.sin(tt * 2 * Math.PI * g.frec + g.fase) * (0.3 + 0.08 * ruido(t * 2, 24)) * A;
 // codo a la altura del hombro y mano a la altura de la cara (no se sale por arriba de la ventana);
 // el antebrazo se dobla mientras sube, como al saludar de verdad
 mezcla(nombreLado('UpperArm', l), espejo([-0.3, 0.4, 0.12 + 0.12 * (1 - A)], l), Math.max(0, e));
 if (e < 0) suma(nombreLado('UpperArm', l), ...espejo([0, 0, -0.15 * e], l)); // anticipación: baja un poco
 // al subir el antebrazo se dobla antes que el brazo; al bajar se estira después (nunca queda el brazo recto hacia el lado)
 mezcla(nombreLado('LowerArm', l), espejo([0, 0.25, -1.6 + ola * lim01((u - 0.25) * 6)], l),
 Math.max(0, u < 0.5 ? curvaGesto(u + 0.05) : curvaGesto(u - 0.07)));
 mezcla(nombreLado('Hand', l), espejo([0, 0, -0.1 + ola * 0.4], l), Math.max(0, eM));
 suma('head', 0, 0.05 * l * e, 0.1 * l * e); suma('neck', 0, 0.02 * l * e, 0.04 * l * e);
 suma('chest', 0, 0.04 * l * e, -0.03 * l * e); suma('upperChest', 0, 0.02 * l * e, -0.02 * l * e);
 suma(nombreLado('Shoulder', l), ...espejo([0, 0, -0.1 * Math.max(0, e)], l)); // el hombro sube con el brazo
 const mano = manos[l > 0 ? 'right' : 'left']; // saluda con los dedos abiertos
 mano.cierre = suave(mano.cierre, 0.04, Math.max(0, eM)); mano.abre = Math.max(0, eM) * 0.9;
 } else if (g.nombre === 'despertar') {
 // la llamaron: pequeño sobresalto (hombros arriba, se echa atrás), luego se inclina hacia adelante contenta;
 // a veces lleva una mano a la oreja
 const s1 = u < 0.25 ? Math.sin(u / 0.25 * Math.PI) : 0; // sobresalto corto al principio
 const e2 = curvaGesto(lim01((u - 0.12) / 0.88), 0.05, 0.3, 0.7); // inclinación y gesto después
 suma('leftShoulder', 0, 0, 0.12 * s1); suma('rightShoulder', 0, 0, -0.12 * s1);
 suma('spine', -0.06 * s1 + 0.1 * e2, 0, 0); suma('chest', -0.04 * s1 + 0.05 * e2, 0, 0); suma('upperChest', 0.03 * e2, 0, 0);
 suma('head', -0.08 * s1 + 0.04 * e2, 0, 0.12 * l * e2); suma('neck', -0.04 * s1, 0, 0.04 * l * e2);
 suma('leftUpperArm', 0, 0, 0.12 * s1); suma('rightUpperArm', 0, 0, -0.12 * s1); // los brazos se separan un poco
 if (g.oreja) { // mano a la oreja
 mezcla(nombreLado('UpperArm', l), espejo([-0.25, 0.75, 0.25], l), Math.max(0, e2));
 mezcla(nombreLado('LowerArm', l), espejo([0, 0.7, -2.0], l), Math.max(0, curvaGesto(lim01((u - 0.08) / 0.92), 0.05, 0.3, 0.7)));
 mezcla(nombreLado('Hand', l), espejo([0, -0.3, -0.25], l), Math.max(0, e2));
 const mano = manos[l > 0 ? 'right' : 'left']; mano.cierre = 0.3; mano.abre = 0.3 * Math.max(0, e2);
 }
 } else if (g.nombre === 'estirarse') {
 // estira los brazos hacia arriba y a los lados (sin salirse de la ventana) y se arquea un poco
 // brazos en V con los codos un poco doblados hacia la cabeza (las manos quedan dentro de la ventana)
 const eA = Math.max(0, u < 0.5 ? curvaGesto(u + 0.04) : curvaGesto(u - 0.06));
 // (suben por delante del cuerpo, no por el costado: así no se salen de la ventana a medio camino)
 mezcla('rightUpperArm', [-0.2, 0.55, -0.7 * A], Math.max(0, e)); mezcla('leftUpperArm', [-0.2, -0.55, 0.7 * A], Math.max(0, eB));
 mezcla('rightLowerArm', [0, 0.15, -0.6], eA); mezcla('leftLowerArm', [0, -0.15, 0.6], eA);
 suma('spine', -0.1 * e, 0, 0); suma('chest', -0.08 * eB, 0, 0); suma('head', -0.18 * eM, 0, 0);
 suma('leftFoot', -0.15 * e, 0, 0); suma('rightFoot', -0.15 * e, 0, 0);
 } else if (g.nombre === 'manosAdelante') {
 mezcla('leftUpperArm', [-0.4, -0.55, -1.12], e); mezcla('rightUpperArm', [-0.4, 0.55, 1.12], eB);
 mezcla('leftLowerArm', [0, -1.35, 0], eB); mezcla('rightLowerArm', [0, 1.35, 0], eM);
 suma('head', 0.04 * e, 0, 0.05 * l * e);
 } else if (g.nombre === 'inclinarCabeza') {
 suma('head', 0.03 * eM, 0.05 * l * eM, 0.22 * l * A * eM); suma('neck', 0, 0, 0.08 * l * eB); suma('chest', 0, 0, -0.03 * l * e);
 } else if (g.nombre === 'balancearse') {
 const b = Math.sin(tt * 2 * Math.PI * g.frec * 0.5) * e;
 suma('hips', 0, 0, 0); suma('spine', 0.05 * b, 0, 0); suma('leftFoot', -0.12 * Math.max(0, b), 0, 0); suma('rightFoot', -0.12 * Math.max(0, b), 0, 0);
 mezcla('leftUpperArm', [0.35, 0.2, -1.25], e * 0.7); mezcla('rightUpperArm', [0.35, -0.2, 1.25], eB * 0.7);
 }
 if (g.nombre === 'estirarse') {
 manos.left.abre = manos.right.abre = 0.8 * Math.max(0, eM); manos.left.cierre = manos.right.cierre = 0.24 * (1 - Math.max(0, eM));
 }
 }

 // dedos: cada falange según cuánto se cierra la mano; el índice puede ir por su cuenta (señalar, tamborilear);
 // "abre" separa los dedos en abanico
 for (const lado of ['left', 'right']) {
 const m = manos[lado], s = lado === 'left' ? -1 : 1;
 for (const d of ['Index', 'Middle', 'Ring', 'Little']) {
 let c = d === 'Index' && m.indice != null ? m.indice : d === 'Middle' && m.medio != null ? m.medio : m.cierre + (d === 'Little' ? 0.06 : d === 'Ring' ? 0.03 : 0);
 c = Math.max(0, Math.min(1, c));
 const abanico = { Index: -0.14, Middle: -0.04, Ring: 0.05, Little: 0.14 }[d] * m.abre;
 set(lado + d + 'Proximal', 0, s * abanico, s * 1.1 * c);
 set(lado + d + 'Intermediate', 0, 0, s * 1.4 * c);
 set(lado + d + 'Distal', 0, 0, s * 1.0 * c);
 }
 }
 return P;
}


function animar(t, dt) {
 const f = faseActual();
 if (gesto && t - gesto.t0 > gesto.dur) {
 if (gesto.nombre !== 'aterrizar' && gesto.nombre !== 'feliz') quietoHasta = t + 1.5 + Math.random() * 3; // pausa quieta después
 gesto = null;
 }

 // clips .vrma, si el usuario dejó alguno
 let nombreClip = null;
 if (modo === 'caminando') nombreClip = 'caminar';
 else if (modo === 'sentada') nombreClip = clips.sentada ? 'sentada' : 'sentarse';
 else if (gesto && (gesto.nombre === 'saludar' || gesto.nombre === 'gracias')) nombreClip = 'saludar';
 else if (f === 'hablando') nombreClip = 'hablar';
 else if (modo === 'parada') nombreClip = 'parada';
 const accion = nombreClip && clips[nombreClip] ? clips[nombreClip] : null;
 if (accion !== accionActual) {
 if (accionActual) accionActual.fadeOut(0.3);
 if (accion) accion.reset().fadeIn(0.3).play();
 accionActual = accion;
 }
 if (mezclador) mezclador.update(dt);

 if (!accion) {
 cambioDeFase(t, f);
 ritmoVoz(t, dt, f);
 const P = pose(t, dt, f);
 // mirar: los ojos van primero (rápido) y la cabeza los sigue después (más lento)
 const [oy, op] = (f === 'pensando' || f === 'cargando') ? [0, 0] : objetivoMirada(t);
 if (Math.abs(oy - objAnt) > 0.25 && Math.random() < 0.6 && parpadeo <= 0) { parpadeo = durParpadeo; } // se parpadea al girar la vista
 objAnt = oy;
 const ko = 1 - Math.exp(-dt * 14), km = 1 - Math.exp(-dt * 2.4);
 ojoYaw = suave(ojoYaw, oy, ko); ojoPitch = suave(ojoPitch, op, ko);
 mirarYaw = suave(mirarYaw, oy, km); mirarPitch = suave(mirarPitch, op, km);
 P.head = [P.head[0] + mirarPitch * 0.65, P.head[1] + mirarYaw * 0.65, P.head[2]];
 P.neck = [P.neck[0] + mirarPitch * 0.35, P.neck[1] + mirarYaw * 0.35, P.neck[2]];
 if (P.upperChest) P.upperChest = [P.upperChest[0], P.upperChest[1] + mirarYaw * 0.08, P.upperChest[2]];
 // cada hueso va hacia su pose con su propia rapidez (cuaterniones con slerp: sin saltos ni giros raros)
 const aterrizando = gesto && gesto.nombre === 'aterrizar';
 const factor = aterrizando ? 3 : modo === 'bailando' ? 2.8 : modo === 'caminando' ? 2.2 : modo === 'agarrada' ? 1.6 : gesto ? 1.8 : 1;
 for (const n of HUESOS) {
 const nodo = vrm.humanoid.getNormalizedBoneNode(n);
 if (!nodo) continue;
 const k = 1 - Math.exp(-dt * (RAPIDEZ[n] || 2.4) * factor);
 const c = actual[n] || (actual[n] = [0, 0, 0]);
 for (let i = 0; i < 3; i++) c[i] = suave(c[i], P[n][i], k);
 tmpQ.setFromEuler(tmpE.set(P[n][0] * signoEje, P[n][1], P[n][2] * signoEje));
 if (mocapPose && mocapPose.q[n]) tmpQ.slerp(mocapPose.q[n], mocapPose.w); // baile real, mezclado con el reposo
 nodo.quaternion.slerp(tmpQ, mocapPose && mocapPose.q[n] ? 1 - Math.exp(-dt * 24) : k);
 }
 const cad = vrm.humanoid.getNormalizedBoneNode('hips');
 if (cad) {
 // caminando: la cadera baja al apoyar cada pie y sube al pasar la pierna (dos veces por ciclo)
 const bob = modo === 'caminando' ? (0.014 * Math.abs(Math.cos(fasePaso)) - 0.012) * pesoCaminar : 0;
 const resp = 0.002 * Math.sin(t * 2 * Math.PI / 3.8);
 const lado = modo === 'parada' ? 0.012 * ruido(t * 0.42, 2) * 1.2 * vida : 0; // peso de una pierna a otra
 // al agacharse baja la cadera lo justo para que los pies sigan en el suelo (según el ángulo real de las piernas)
 let baja = 0;
 if (agache > 0 && actual.leftUpperLeg && actual.leftLowerLeg) {
 const caida = (m, r) => largoPierna * (0.52 * (1 - Math.cos(m)) + 0.48 * (1 - Math.cos(m + r)));
 baja = Math.min(caida(actual.leftUpperLeg[0], actual.leftLowerLeg[0]), caida(actual.rightUpperLeg[0], actual.rightLowerLeg[0])); // la pierna que apoya
 }
 cad.position.set(caderaBase.x + lado * signoEje, caderaBase.y + bob + resp - baja, caderaBase.z);
 if (mocapPose) { // cadera del baile real (sube, baja y se mece), mezclada
 const w = mocapPose.w, d = mocapPose.cad;
 cad.position.set(caderaBase.x + d.x * w, caderaBase.y + (cad.position.y - caderaBase.y) * (1 - w) + d.y * w, caderaBase.z + d.z * w);
 }
 }
 }

 // giro al caminar, balanceo al arrastrar, saltitos
 giroActual = suave(giroActual, modo === 'caminando' ? direccion * GIRO_CAMINAR : 0, 1 - Math.exp(-dt * 4));
 giro.rotation.y = giroActual + giroBaile;
 // caminando, el cuerpo va un poco adelantado en la ventana para que las coletas que quedan atrás no se corten
 giro.position.x = suave(giro.position.x, modo === 'caminando' ? direccion * 0.12 : modo === 'bailando' ? desplazaBaile : 0, 1 - Math.exp(-dt * (modo === 'bailando' ? 6 : 3)));
 // péndulo: cuelga del punto de agarre (la cabeza) y se inclina según la aceleración de la ventana.
 // θ'' = -(g/L)·sen θ - (a/L)·cos θ - amortiguación·θ' (a = aceleración horizontal, en m/s²)
 moverVentanaFisica(dt);
 {
 const L = 0.75, amort = modo === 'agarrada' ? 2.2 : 4.5;
 const g = Math.max(2.5, 9.8 - ayVentana / pxPorMetro * 0.5); // si la suben de golpe, "pesa" más
 const ax = modo === 'agarrada' || modo === 'cayendo' ? axVentana / pxPorMetro * 0.5 : 0;
 const sub = Math.max(1, Math.ceil(dt / 0.01)); // pasos chicos: estable a 20 o 60 cuadros
 for (let i = 0; i < sub; i++) {
 const h = dt / sub;
 const acc = -(g / L) * Math.sin(pend.th) - (ax / L) * Math.cos(pend.th) - amort * pend.w;
 pend.w += acc * h; pend.th += pend.w * h;
 }
 // límite: al colgar, las piernas no se salen de la ventana
 if (Math.abs(pend.th) > 0.42) { pend.th = Math.sign(pend.th) * 0.42; pend.w *= -0.3; }
 }
 agarre.rotation.z = pend.th;
 let y = 0;
 if (gesto && (gesto.nombre === 'gracias' || gesto.nombre === 'feliz')) {
 const u = (t - gesto.t0);
 y = Math.max(0, Math.sin(u * 2 * Math.PI * 1.6)) * 0.05 * Math.max(0, 1 - u / gesto.dur);
 }
 salto.position.y = -altoCabeza + y;
 // pasar a chibi o volver: se encoge (o crece) girando, con rebote
 if (transicion) {
 const [s, gx] = pasoTransicion(t);
 vrm.scene.scale.setScalar(Math.max(0.001, s));
 vrm.scene.position.y = altoCadera * (1 - s) * 0.8; // se achica hacia la cintura, no hacia los pies
 giro.rotation.y += gx;
 // el pelo y la falda quedan en reposo mientras cambia de tamaño (si no, la física "explota" al crecer desde 0)
 if (vrm.springBoneManager) vrm.springBoneManager.reset();
 } else if (vrm.scene.scale.x !== 1) { vrm.scene.scale.setScalar(1); vrm.scene.position.y = 0; }

 // mirada: a la cámara; pensando mira arriba a un lado; caminando, hacia adelante
 // los ojos siguen a la cabeza (mouse o vistazo)
 const mx = f === 'pensando' || f === 'cargando' ? 0.8 : (modo === 'caminando' ? direccion * 2 : Math.tan(ojoYaw) * 3);
 const my = f === 'pensando' || f === 'cargando' ? altoCabeza + 0.6 : altoCabeza - Math.tan(ojoPitch) * 3;
 const kj = 1 - Math.exp(-dt * 12);
 mirada.position.set(suave(mirada.position.x, mx, kj), suave(mirada.position.y, my, kj), camara.position.z);

 // física del pelo y la falda: al moverse la ventana, la inercia empuja hacia atrás (como si el aire la frenara)
 // (fuerza externa = velocidad de la ventana al revés: las coletas se quedan atrás al moverla)
 if (resortes.length) {
 const lim = v => Math.max(-1.0, Math.min(1.0, v));
 const ex = lim(-vxVentana / pxPorMetro * 0.35), ey = lim(vyVentana / pxPorMetro * 0.25);
 for (const r of resortes) {
 const g = tmpGrav.copy(r.dir).multiplyScalar(r.pot); g.x += ex; g.y += ey;
 const p = g.length();
 r.s.gravityPower = p;
 if (p > 1e-4) r.s.gravityDir.copy(g.divideScalar(p));
 }
 }

 // expresiones: parpadeo, boca, alegría
 const E = vrm.expressionManager;
 if (E) {
 proximoParpadeo -= dt;
 // parpadeos de ritmo irregular (a veces dobles); se cierran rápido y se abren más lento
 if (proximoParpadeo <= 0) {
 durParpadeo = 0.11 + Math.random() * 0.07; parpadeo = durParpadeo;
 segundoParpadeo = Math.random() < 0.18 ? 0.26 + Math.random() * 0.08 : 0;
 proximoParpadeo = Math.min(9, 1.2 - Math.log(1 - Math.random()) * 2.8);
 }
 if (segundoParpadeo > 0) { segundoParpadeo -= dt; if (segundoParpadeo <= 0) parpadeo = durParpadeo; }
 let ojo = 0;
 if (parpadeo > 0) {
 parpadeo -= dt;
 const p = 1 - Math.max(0, parpadeo) / durParpadeo;
 ojo = p < 0.35 ? p / 0.35 : 1 - (p - 0.35) / 0.65;
 }
 const feliz = gesto && ['gracias', 'feliz', 'saludar'].includes(gesto.nombre) ? 1 : 0;
 // de vez en cuando, una sonrisa suave que dura unos segundos
 proximaSonrisa -= dt;
 if (proximaSonrisa <= 0) { sonrisa = sonrisa > 0 ? 0 : 0.22 + Math.random() * 0.15; proximaSonrisa = sonrisa ? 2.5 + Math.random() * 3 : 8 + Math.random() * 14; }
 const bailaFeliz = modo === 'bailando' ? 0.45 + 0.25 * ruido(t * 0.5, 37) : 0; // baila contenta (y a ratos cierra los ojos)
 exprFeliz = suave(exprFeliz, Math.max(feliz, bailaFeliz, f === 'esperando' ? sonrisa : 0), Math.min(1, dt * (feliz ? 6 : 2)));
 // tomando la indicación: ojos bien abiertos y atentos (nada de "relajada", que los entrecierra)
 exprRelax = suave(exprRelax, modo === 'sentada' && !feliz && f !== 'escuchando' ? 0.35 : 0, Math.min(1, dt * 3));
 sorpresa = Math.max(0, sorpresa - dt * 0.8);
 // al hablar, en cada golpe de voz sube un poquito la expresión de sorpresa (cejas/ojos) y vuelve
 const cejas = f === 'hablando' ? Math.max(0, Math.min(0.18, cabeceo.x * 0.6)) : 0;
 const duda = t < dudaHasta ? 1 : 0; // "no entendí" / error: cejas arriba y un poco triste
 const atenta = f === 'escuchando' ? 0.14 : 0; // cejas un poco arriba: te está prestando atención
 exprSorpresa = suave(exprSorpresa, modo === 'agarrada' ? Math.max(0.35, sorpresa) : Math.max(cejas, 0.3 * duda, atenta), Math.min(1, dt * 8));
 exprDuda = suave(exprDuda, 0.35 * duda, Math.min(1, dt * 5));
 // emoción de la frase que dice (Claudia la manda con "emociones_avatar"): sube suave y se suelta sola
 const emo = emocionActual && Date.now() < emocionHasta && f === 'hablando' ? emocionActual : null;
 for (const k in pesoEmocion) pesoEmocion[k] = suave(pesoEmocion[k], emo && emo.expr === k ? emo.n : 0, Math.min(1, dt * (emo ? 5 : 2.5)));
 E.setValue('sad', Math.max(exprDuda, pesoEmocion.sad));
 if (E.getExpression('angry')) E.setValue('angry', pesoEmocion.angry);
 let metaBoca = 0;
 if (f === 'hablando' || f === 'cantando') {
 // con el volumen real de la voz (Claudia lo manda ~18 veces por segundo) la boca sigue las sílabas,
 // incluidos los silencios; si no llega volumen, se mueve sola
 const conVolumen = Date.now() - nivelVisto < 1500;
 metaBoca = conVolumen ? Math.min(1, nivel * 1.6) : 0.35 + 0.35 * Math.sin(t * 13) * Math.sin(t * 7.1);
 }
 boca = suave(boca, Math.max(0, metaBoca), Math.min(1, dt * 18));
 const feliz2 = Math.max(exprFeliz, pesoEmocion.happy);
 E.setValue('blink', feliz2 > 0.5 ? 0 : ojo * (1 - guino));
 E.setValue('blinkLeft', guino); // guiño de la pose final del baile
 E.setValue('happy', feliz2);
 E.setValue('relaxed', Math.max(exprRelax, pesoEmocion.relaxed) * (1 - feliz2));
 E.setValue(E.getExpression('surprised') ? 'surprised' : 'Surprised', Math.max(exprSorpresa, pesoEmocion.surprised)); // este modelo la trae con mayúscula
 // boca: con vocales (Claudia manda a-e-i-o-u con "boca_vocales") forma cada vocal; si no, abre y cierra como antes
 const conVocales = f === 'hablando' && Date.now() - vocalVista < 600;
 if (conVocales) {
 const meta = VISEMAS[vocalActual] || '';
 for (const k in pesoVisema) pesoVisema[k] = suave(pesoVisema[k], k === meta ? 1 : 0, Math.min(1, dt * 22));
 // la "a" abre más que la "i" o la "u"; un poco de "aa" siempre para que no se vea rígida
 E.setValue('aa', boca * Math.min(1, pesoVisema.aa * 0.95 + 0.12));
 E.setValue('ee', boca * pesoVisema.ee * 0.85);
 E.setValue('ih', boca * pesoVisema.ih * 0.8);
 E.setValue('oh', boca * pesoVisema.oh * 0.9);
 E.setValue('ou', boca * pesoVisema.ou * 0.85);
 } else {
 for (const k in pesoVisema) pesoVisema[k] = 0;
 E.setValue('ee', 0); E.setValue('ih', 0); E.setValue('ou', 0);
 E.setValue('aa', boca * (0.75 + 0.25 * ruido(t * 4, 25)));
 E.setValue('oh', boca * 0.3 * (0.5 + 0.5 * ruido(t * 3, 26)));
 }
 }
 vrm.update(dt);
}

// Revisa 2 veces por segundo si manos, pies o pelo se salen de la ventana; anota en el registro
// el margen mínimo de cada modo/gesto (para confirmar que nada se corta).
const margenes = {};
let proximaRevision = 0, proximoInforme = 30;
const tmpV = new THREE.Vector3();
function revisarMargen(t) {
 if (!vrm || t < proximaRevision) return;
 proximaRevision = t + 0.5;
 const puntos = [];
 for (const n of ['leftHand', 'rightHand', 'leftFoot', 'rightFoot', 'head']) { const h = vrm.humanoid.getNormalizedBoneNode(n); if (h) puntos.push(h); }
 for (const r of resortes) if (r.hueso) puntos.push(r.hueso);
 let min = 1e9;
 for (const o of puntos) {
 o.getWorldPosition(tmpV); tmpV.project(camara);
 const px = (tmpV.x + 1) / 2 * realW, py = (1 - tmpV.y) / 2 * realH;
 min = Math.min(min, px, realW - px, py, realH - py);
 }
 const clave = modo + (gesto ? '/' + gesto.nombre : '');
 margenes[clave] = Math.min(margenes[clave] ?? 1e9, Math.round(min));
 if (t > proximoInforme) { proximoInforme = t + 60; J.log('margen mínimo (px) ' + JSON.stringify(margenes)); }
}

// ------------------------------------------------------------------ pasar a chibi y volver (con "¡puf!")
// Claudia 3D se encoge girando, sale el "¡puf!" y main.js cambia la ventana a chibi.html (que libera three.js y el VRM).
// Al volver de chibi (entrada=1) aparece con otro "¡puf!" y crece con rebote (0 → 1,15 → 1).
let transicion = null; // {tipo: 'salir' | 'entrar', t0, dur, guardar}
function aChibi(guardar) {
 if (transicion) return;
 if (!vrm) { J.chibi(true, guardar); return; }
 if (modo === 'bailando') terminarBaile();
 cerrarMenu();
 transicion = { tipo: 'salir', t0: performance.now() / 1000, dur: 0.6, guardar };
 J.log('a chibi');
}
function pufCentro() {
 const p = new THREE.Vector3(0, altoCadera, 0).project(camara);
 puf(document.body, realW / 2, (1 - p.y) / 2 * realH, Math.max(40, alto * 0.28));
}
function pasoTransicion(t) { // [escala, giro extra]
 const T = transicion, u = (t - T.t0) / T.dur;
 if (T.tipo === 'salir') {
 if (!T.puf && u > 0.45) { T.puf = true; pufCentro(); }
 if (u >= 1) { if (!T.fin) { T.fin = true; setTimeout(() => J.chibi(true, T.guardar), 120); } return [0, 0]; }
 const s = u < 0.25 ? 1 + 0.1 * Math.sin(u / 0.25 * Math.PI / 2) : 1.1 * (1 - easeInOut((u - 0.25) / 0.75));
 return [Math.max(0, s), easeInOut(u) * Math.PI * 2.2];
 }
 if (!T.puf) { T.puf = true; pufCentro(); }
 if (u >= 1) { transicion = null; return [1, 0]; }
 const s = u < 0.55 ? 1.15 * Math.sin(u / 0.55 * Math.PI / 2) : 1 + 0.15 * Math.cos((u - 0.55) / 0.45 * Math.PI * 1.5) * (1 - (u - 0.55) / 0.45);
 return [s, -(1 - Math.pow(1 - u, 3)) * Math.PI * 2 + Math.PI * 2];
}

// ------------------------------------------------------------------ bucle (máximo 30 cuadros por segundo)
let ultimo = performance.now() / 1000, acumulado = 0;
function bucle() {
 requestAnimationFrame(bucle);
 const ahora = performance.now() / 1000;
 const f = faseActual();
 const activo = f !== 'esperando' || modo !== 'parada' && modo !== 'sentada' || gesto;
 // arrastrando o cayendo: 60 cuadros para que el movimiento de la ventana se vea fluido
 let fps = modo === 'agarrada' || modo === 'cayendo' || modo === 'bailando' || transicion ? 60 : activo ? FPS_ACTIVO : FPS_REPOSO;
 // modo juego (Claudia manda "fps_juego" mientras hay un juego abierto): tope de cuadros, salvo si la arrastras
 if (fpsJuego && modo !== 'agarrada' && modo !== 'cayendo') fps = Math.min(fps, fpsJuego);
 const paso = 1 / fps;
 if (ahora - ultimo < paso - 0.002) return;
 const dt = Math.min(0.1, ahora - ultimo);
 ultimo = ahora;
 pensar(ahora, dt);
 animar(ahora, dt);
 revisarMargen(ahora);
 // crecer la ventana mientras la arrastran, cae o baila; volver al tamaño normal tras un momento de calma
 const movida = modo === 'agarrada' || modo === 'cayendo' || modo === 'bailando' || modo === 'caminando' || pruebaArrastre || agarrando || transicion ||
 (gesto && gesto.nombre === 'aterrizar') || Math.abs(pend.th) > 0.05;
 if (movida) calmaDesde = ahora;
 const exMeta = baseH && (movida || ahora - calmaDesde < 0.8) ? Math.round(baseH * 0.45) : 0;
 if (exMeta !== exPedido) { exPedido = exMeta; J.expandir(exMeta); }
 if (vrm) vrm.scene.visible = !ocultarFigura; // 14-12: Claudia activa = sin figura (solo el globo); al volver, visible
 render.render(escena, camara);
}

(async () => {
 try {
 { const v0 = await J.ventana(); if (v0) { baseW = v0.w; baseH = v0.h; if (v0.fps) { FPS_ACTIVO = Math.max(10, Math.min(60, v0.fps.activo)); FPS_REPOSO = Math.max(5, Math.min(60, v0.fps.reposo)); } } }
 // viene del modo chibi: un "¡puf!" mientras carga el modelo, y después aparece creciendo (ver pasoTransicion)
 const desdeChibi = new URLSearchParams(location.search).get('entrada') === '1';
 if (desdeChibi && baseH) { // la ventana crece antes (si no, la nube se corta o queda corrida)
 exPedido = Math.round(baseH * 0.45); J.expandir(exPedido);
 await new Promise(r => setTimeout(r, 90));
 puf(document.body, window.innerWidth / 2, window.innerHeight * 0.6, Math.max(40, baseH * 0.25));
 }
 await cargar();
 if (desdeChibi) { transicion = { tipo: 'entrar', t0: performance.now() / 1000 + 0.05, dur: 0.8 }; vrm.scene.scale.setScalar(0.001); }
 await refrescarVentana();
 const aj = await J.ventana();
 if (aj && aj.zona) { // zona de paseo guardada
 radioPaseo = Math.max(0, Number(aj.zona.radio) || 250); quieta = !!aj.zona.quieta;
 if (typeof aj.zona.centro === 'number') centroX = aj.zona.centro;
 }
 // arranca donde quedó: sentada en el borde o cayendo hasta el suelo
 modo = 'cayendo';
 setInterval(() => { if (modo === 'parada' || modo === 'sentada') refrescarVentana(); }, 3000);
 // posición del mouse en la pantalla (para que mire hacia él), 5 veces por segundo
 setInterval(async () => {
 try {
 const c = await J.cursor();
 if (c && (Math.abs(c.x - cursor.x) > 2 || Math.abs(c.y - cursor.y) > 2)) { cursor.x = c.x; cursor.y = c.y; cursor.t = performance.now() / 1000; }
 } catch (e) { }
 }, 200);
 bucle();
 J.log('listo ' + JSON.stringify({ w: aj.w, h: aj.h, area: aj.area, arriba: aj.arriba || null }));
 } catch (e) {
 J.log('error: ' + (e && e.stack || e));
 }
})();
