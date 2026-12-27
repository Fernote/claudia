// 25-11 (_antes_fondos): FONDO DETRÁS DE LA CHIBI (docs\HISTORIAL_TECNICO.md "Fondo detrás de la chibi").
// La ventana de Claudia es transparente; con config.json "chibi_fondo" (false por defecto; casilla en "Configuración de
// Claudia" > "Claudia y avatar" y por voz "Claudia, ponte fondo" / "quita el fondo") se dibuja detrás de ella una tarjeta suave
// (bordes redondeados, algo transparente) con una pieza estilo anime según la HORA y la ESTACIÓN de Chile:
// mañana, atardecer y noche = fondos\momento_<manana|atardecer|noche>.webp (la luz de la hora manda)
// tarde 12:00-14:59 = fondos\momento_tarde.webp
// tarde desde las 15:00 = fondos\estacion_<verano|otono|invierno|primavera>.webp (la estación como variante)
// Estación (hemisferio sur): dic-feb verano, mar-may otoño, jun-ago invierno, sep-nov primavera. Las horas del
// atardecer y la noche cambian con la estación (en verano oscurece tarde). Imágenes de 640 px en .webp (~30 KB), se
// leen recién al encenderlo (carga perezosa) y se sueltan al apagarlo.
// main.js decide si se puede (orden {"accion": "fondo", "si", "motivo"}): nunca en la esquina de la partida de LoL, con
// juego en pantalla completa exclusiva ni transmitiendo con Claudia en la pantalla principal. Aquí además: jugando (Claudia
// "jugando") o en la partida de LoL = sin fondo. La tarjeta no recibe clics (pointer-events none: los clics fuera de
// Claudia pasan como siempre) y el globo es otra ventana: no lo tapa.

// [mañana desde, atardecer desde, noche desde] (horas decimales) por estación
export const HORAS = { verano: [6.5, 19.5, 21.5], otono: [7.5, 18.25, 20], invierno: [8, 17.5, 19], primavera: [7, 19, 20.75] };

export function estacionChile(fecha) {
 const m = fecha.getMonth() + 1;
 return m === 12 || m <= 2 ? 'verano' : m <= 5 ? 'otono' : m <= 8 ? 'invierno' : 'primavera';
}
export function momentoDia(fecha) {
 const [man, ata, noc] = HORAS[estacionChile(fecha)];
 const h = fecha.getHours() + fecha.getMinutes() / 60;
 if (h >= man && h < 12) return 'manana';
 if (h >= 12 && h < ata) return 'tarde';
 if (h >= ata && h < noc) return 'atardecer';
 return 'noche';
}
// archivo (relativo a chibi\) que toca a esa hora
// (de tarde: 12:00-14:59 la pieza de día de siempre, momento_tarde; desde las 15:00 hasta el atardecer, la de la estación)
export function elegirFondo(fecha) {
 const mo = momentoDia(fecha);
 if (mo === 'tarde' && fecha.getHours() >= 15) return 'fondos/estacion_' + estacionChile(fecha) + '.webp';
 return 'fondos/momento_' + mo + '.webp';
}

export function crearFondo(api) {
 const { J, log, escena } = api;
 const caja = document.createElement('div');
 caja.id = 'fondo';
 Object.assign(caja.style, { position: 'absolute', display: 'none', pointerEvents: 'none', borderRadius: '18px',
 overflow: 'hidden', backgroundSize: 'cover', backgroundPosition: '50% 60%', opacity: '0',
 transition: 'opacity .6s ease', boxShadow: '0 2px 10px rgba(0,0,0,.25)', border: '2px solid rgba(255,255,255,.55)' });
 escena.insertBefore(caja, escena.firstChild); // lo más atrás de todo (detrás de la sombra y de la chibi)

 let permitido = false, motivoMain = 'sin orden'; // lo que dice main.js
 let archivo = '', url = '', cargando = '', visible = false, apagarT = null;
 const OPACIDAD = 0.88;

 function poner(d) { // orden de main.js
 permitido = !!(d && d.si);
 motivoMain = permitido ? '' : String((d && d.motivo) || 'apagado');
 tick();
 }
 async function cargar(a) {
 if (cargando === a) return;
 cargando = a;
 let datos = null, real = a;
 try { datos = await J.chibiImagen(a); } catch (e) { }
 if (!datos && a !== 'fondos/momento_tarde.webp') { real = 'fondos/momento_tarde.webp'; try { datos = await J.chibiImagen(real); } catch (e) { } }
 if (cargando !== a) return; // mientras leía, cambió de idea
 cargando = '';
 if (!datos) { log('fondo: no encuentro ' + a + ' (chibi\\fondos\\)'); archivo = a; return; }
 const viejo = url;
 url = URL.createObjectURL(new Blob([datos], { type: 'image/webp' }));
 archivo = a;
 caja.style.backgroundImage = 'url("' + url + '")';
 if (viejo) setTimeout(() => URL.revokeObjectURL(viejo), 1500);
 log('fondo: ' + real.replace('fondos/', ''));
 tick();
 }
 function soltar() { // apagado: se suelta la imagen (no ocupa memoria)
 if (url) { const u = url; url = ''; setTimeout(() => URL.revokeObjectURL(u), 50); }
 caja.style.backgroundImage = ''; archivo = ''; cargando = '';
 }
 function medir() {
 const { S, baseW, baseH } = api.medidas();
 const h = Math.round(S * 1.02) + 6, w = Math.min(baseW - 4, Math.round(S * 1.08));
 Object.assign(caja.style, { width: w + 'px', height: h + 'px', left: Math.round((baseW - w) / 2) + 'px', top: Math.round(baseH - 2 - h) + 'px' });
 }
 function bloqueo() {
 if (!permitido) return motivoMain;
 try { return api.bloqueo() || ''; } catch (e) { return ''; }
 }
 function tick() {
 const b = bloqueo();
 if (b) {
 if (visible) {
 visible = false; caja.style.opacity = '0';
 clearTimeout(apagarT);
 apagarT = setTimeout(() => { if (!visible) { caja.style.display = 'none'; soltar(); } }, 700);
 log('fondo: lo quito (' + b + ')');
 }
 return;
 }
 clearTimeout(apagarT);
 const a = elegirFondo(api.ahora ? api.ahora() : new Date());
 if (a !== archivo) cargar(a);
 medir();
 if (!visible && url) { // recién cuando la imagen ya está leída
 visible = true; caja.style.display = 'block';
 setTimeout(() => { if (visible) caja.style.opacity = String(OPACIDAD); }, 30);
 }
 }
 const reloj = setInterval(tick, 1000);
 return { poner, tick, visible: () => visible, archivo: () => archivo, permitido: () => permitido,
 parar: () => clearInterval(reloj), caja };
}
