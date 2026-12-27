// Animaciones cortas de la chibi pedidas por Claudia (12-11, respaldos _antes_juegos_volviste_20261112;
// docs\HISTORIAL_TECNICO.md "Juegos con Claudia" y "¡Volviste!"). Solo chibi.
// Claudia manda en estado_vivo el evento "anim|<carpeta>/<nombre>:<segundos>[*]|..." ('*' = saltito al empezar ese
// paso; "anim|fin" corta lo que esté sonando). Lo usan juegos_miku.py (piedra, papel o tijera / adivina el número:
// juegos\preparando, juegos\piedra..., emociones\alegria_1...) y volviste.py (saludo\volviste_1, te_extrane...).
// Imágenes: chibi\[<pj>\][<personalidad>\](juegos|emociones|saludo)\<nombre>.png (Claudia normal = chibi\juegos\ ...).
// Orden: personalidad > personaje normal. Con un disfraz puesto se usan las del personaje NORMAL (no hay de disfraz;
// es solo el rato de la animación). Si al personaje le falta la imagen (Claudia, o una que no vino), se pone una cara
// que ya tiene (RESPALDO: 'entendi', 'duda', 'error', 'pensando', 'confirmar').
// Se ve sobre todo lo demás (hablando, escuchando, pensando) salvo dormida o cantando.

export const CARPETAS = ['juegos', 'emociones', 'saludo'];
export const RESPALDO = {
 'juegos/preparando': 'pensando', 'juegos/pensando_numero': 'pensando',
 'juegos/piedra': 'confirmar', 'juegos/papel': 'confirmar', 'juegos/tijera': 'confirmar',
 'juegos/gana': 'entendi', 'juegos/pierde': 'error', 'juegos/empate': 'duda',
 'juegos/adivina_bien': 'entendi', 'juegos/adivina_mal': 'duda',
 'emociones/alegria_1': 'entendi', 'emociones/alegria_2': 'entendi', 'emociones/emocionada': 'entendi',
 'emociones/orgullosa': 'entendi', 'emociones/tristeza_1': 'error', 'emociones/tristeza_2': 'error',
 'emociones/enojo': 'error', 'emociones/sorpresa': 'duda', 'emociones/verguenza': 'duda',
 'emociones/aburrida_juego': 'reposo',
};
const TOPE_PASO = 90; // ningún paso dura más que esto (s)

// "anim|juegos/piedra:1.8|juegos/gana:2.2*" -> [{n, s, salto}] ([] si es "fin" o no se entiende)
export function leerSecuencia(spec) {
 const out = [];
 for (const t of String(spec || '').split('|')) {
 const m = /^((?:juegos|emociones|saludo)\/[a-z0-9_]+):(\d+(?:\.\d+)?)(\*)?$/i.exec(t.trim());
 if (m) out.push({ n: m[1].toLowerCase(), s: Math.min(TOPE_PASO, Math.max(0.3, Number(m[2]))), salto: !!m[3] });
 }
 return out;
}

export function crearJuegosChibi(api) {
 const { J, log } = api;
 const imgs = {}; // imgs['claudia/']['juegos/piedra'] = url
 let firma = '', cargando = null;
 async function cargar() {
 if (cargando) return cargando;
 cargando = (async () => {
 let lista = {};
 try { lista = (await J.chibiLista()) || {}; } catch (e) { }
 const rx = /^(.*?)((?:juegos|emociones|saludo)\/[a-z0-9_]+)\.png$/i;
 const mias = Object.keys(lista).filter(a => rx.test(a)).sort();
 const f = mias.map(a => a + ':' + lista[a]).join('|');
 if (f === firma) return;
 firma = f;
 const viejas = [];
 for (const p in imgs) { for (const k in imgs[p]) viejas.push(imgs[p][k]); delete imgs[p]; }
 for (const a of mias) {
 const m = rx.exec(a);
 try {
 const datos = await J.chibiImagen(a);
 if (!datos) continue;
 const u = URL.createObjectURL(new Blob([datos], { type: 'image/png' }));
 (imgs[m[1]] = imgs[m[1]] || {})[m[2].toLowerCase()] = u;
 } catch (e) { }
 }
 for (const u of viejas) { try { URL.revokeObjectURL(u); } catch (e) { } }
 log('juegos/saludos: ' + (Object.keys(imgs).map(p => (p || 'claudia/') + ' ' + Object.keys(imgs[p]).length).join(', ')
 || 'sin imágenes (usa sus caras de siempre)'));
 })().finally(() => { cargando = null; });
 return cargando;
 }
 // personalidad > su normal (api.carpetas() = {ropa, pers, base}: la ropa no se usa, ver arriba)
 function urlDe(nombre) {
 const c = api.carpetas();
 for (const p of [...(c.pers || []), ...(c.base || [])]) if (imgs[p] && imgs[p][nombre]) return imgs[p][nombre];
 return null;
 }

 let pasos = [], i = 0, hasta = 0;
 function secuencia(spec, ahora) {
 pasos = leerSecuencia(spec);
 i = 0;
 if (!pasos.length) { hasta = 0; return false; }
 empezarPaso(ahora);
 return true;
 }
 function empezarPaso(ahora) {
 hasta = ahora + pasos[i].s;
 if (pasos[i].salto && api.saltar) try { api.saltar(); } catch (e) { }
 }
 let ultE = '', ultU = null;
 // expresión para chibi.js (null = la de siempre)
 function expresion(ahora, f) {
 ultE = ''; ultU = null;
 if (!pasos.length) return null;
 while (ahora >= hasta) {
 i++;
 if (i >= pasos.length) { pasos = []; return null; }
 empezarPaso(ahora);
 }
 if (f === 'cantando' || (api.dormida && api.dormida())) return null;
 const n = pasos[i].n;
 const u = urlDe(n);
 if (u) { ultU = u; ultE = 'juego'; return 'juego'; }
 const k = RESPALDO[n] || 'entendi';
 ultE = api.hayCara && !api.hayCara(k) ? 'entendi' : k;
 return ultE;
 }
 const imagen = e => (ultU && e === ultE ? ultU : null);

 cargar();
 // 26-11 (_antes_revision): sin forzar (ver mascotas.js): solo relee si la lista o la fecha de un PNG cambió
 if (J.alChibiCambio) J.alChibiCambio(() => { cargar(); });
 return {
 secuencia, expresion, imagen, cargar, urlDe, imgs,
 activo: () => pasos.length > 0,
 paso: () => (pasos.length ? pasos[i].n : ''),
 fin: () => { pasos = []; },
 };
}
