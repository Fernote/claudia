// 19-11 (_antes_pantalla_apagada): Claudia se quedaba en la pantalla que el usuario apagaba.
// Lo que pasa de verdad (avatar3d.log, "pantallas ..." y "suelo cambió (display-removed)"): al apagar el monitor
// grande (DisplayPort) Windows lo SACA de la lista y, con su ajuste "Minimizar ventanas al desconectar un monitor"
// (encendido de fábrica, HKCU\Control Panel\Desktop MonitorRemovalRecalcBehavior=0), MINIMIZA las ventanas que
// estaban ahí: Claudia queda en -32000,-32000 (invisible) hasta que el monitor vuelve. Además, en el modo "ambas"
// asegurarPantalla no hacía nada. Al prenderlo, Windows lo saca y lo vuelve a poner 1-2 s después (parpadeo).
// Este archivo solo DECIDE (funciones puras, sin Electron): main.js mira cada 3 s y tras cada cambio de pantalla,
// y hace lo que diga decidir(). La prueba: pruebas\prueba_pantalla_apagada.py (datos falsos de monitores).
'use strict';

const ESPERA_RESCATE_MS = 1500; // tras un cambio de pantalla, esperar a que Windows termine (puede volver en 1-2 s)
const ESPERA_VOLVER_MS = 6000; // la pantalla volvió: esperar que deje de parpadear antes de devolverla
const ESPERA_RECORDAR_MS = 5000; // no anotar "dónde está" justo después de un cambio (Windows la pudo mover)

// Los id de Electron cambian cada vez que el monitor se reconecta (visto en el registro): se reconoce por su
// nombre (label) + tamaño.
function clave(d) {
 return String(d.label || '') + '|' + d.bounds.width + 'x' + d.bounds.height;
}

function area(a, b) {
 const w = Math.min(a.x + a.width, b.x + b.width) - Math.max(a.x, b.x);
 const h = Math.min(a.y + a.height, b.y + b.height) - Math.max(a.y, b.y);
 return w > 0 && h > 0 ? w * h : 0;
}

// Pantalla donde está la ventana (la que más la toca), o null si no toca ninguna.
function pantallaDe(b, pantallas) {
 let mejor = null, max = 0;
 for (const d of pantallas) {
 const s = area(b, d.bounds);
 if (s > max) { max = s; mejor = d; }
 }
 return mejor;
}

// Dónde está Claudia ahora (para devolverla después): {clave, dx, dy, principal} o null.
function recordar(b, pantallas) {
 const d = pantallaDe(b, pantallas);
 if (!d) return null;
 return { clave: clave(d), dx: b.x - d.bounds.x, dy: b.y - d.bounds.y, principal: !!d.principal };
}

// Pantalla adonde llevarla: la preferida (modos "1"/"2"), si no la de antes (si sigue ahí), si no una que no sea la
// principal, y la principal solo si no está transmitiendo. null = no hay ninguna permitida (se queda).
function elegirDestino(e) {
 const permitida = (d) => !(e.transmitiendo && d.principal);
 if (e.modo !== 'ambas' && e.preferida != null) {
 const d = e.pantallas.find(p => p.id === e.preferida);
 if (d && permitida(d)) return d;
 }
 if (e.ultima) {
 const d = e.pantallas.find(p => clave(p) === e.ultima.clave);
 if (d && permitida(d)) return d;
 }
 const lista = e.pantallas.filter(permitida).sort((a, b) => (a.principal ? 1 : 0) - (b.principal ? 1 : 0));
 return lista[0] || null;
}

// 28-11 (_antes_minimizada): ¿la ventana está "puesta" para el usuario? OJO: en Windows, Electron dice
// isVisible() = false cuando la ventana está MINIMIZADA (mira WS_VISIBLE y además !IsMinimized). Por eso, desde el
// 19-11, la Claudia que Windows minimizaba al sacar una pantalla se tomaba como "la ocultó el usuario" y nunca se
// rescataba (avatar3d.log nunca dijo "Windows la minimizó"). Oculta de verdad = la escondió Claudia/el usuario con
// hide() (main.js la marca: ocultaAPropósito). Minimizada sin hide() = la minimizó Windows -> sigue "puesta".
function puesta(v) {
 if (!v || v.ocultaAProposito) return false;
 return !!(v.visible || v.minimizada);
}

// e = {pantallas: [{id, label, principal, bounds}], ventana: {bounds, minimizada, visible},
// ultima: recordar() de antes del cambio, fuera: {clave, dx, dy, destinoId} si se movió por una pantalla apagada,
// transmitiendo, msDesdeEvento (desde el último cambio de pantalla), modo: '1'|'2'|'ambas', preferida: id}
// -> {accion: 'nada'|'rescatar'|'anotar'|'volver'|'olvidar', destino?, fuera?, motivo}
function decidir(e) {
 const v = e.ventana;
 if (!v || v.visible === false) return { accion: 'nada', motivo: 'oculta' }; // la ocultó el usuario
 const actual = v.minimizada ? null : pantallaDe(v.bounds, e.pantallas);
 const desde = typeof e.msDesdeEvento === 'number' ? e.msDesdeEvento : Infinity;

 // 1) Perdida: Windows la minimizó al sacar su pantalla, o quedó fuera de toda pantalla
 // (o, transmitiendo, Windows la tiró a la principal justo tras el cambio).
 const tiradaPrincipal = !!(e.transmitiendo && actual && actual.principal && e.ultima && !e.ultima.principal &&
 desde < 20000);
 if (v.minimizada || !actual || tiradaPrincipal) {
 if (desde < ESPERA_RESCATE_MS) return { accion: 'nada', motivo: 'esperando a Windows' };
 const destino = elegirDestino(e);
 if (!destino) return { accion: 'nada', motivo: 'no hay otra pantalla encendida permitida' };
 if (tiradaPrincipal && destino.principal) return { accion: 'nada', motivo: 'solo queda la principal (transmitiendo)' };
 const perdida = e.ultima && !e.pantallas.some(p => clave(p) === e.ultima.clave);
 return {
 accion: 'rescatar', destino,
 motivo: v.minimizada ? 'Windows la minimizó' : !actual ? 'fuera de toda pantalla' : 'transmitiendo: no en la principal',
 fuera: perdida ? { clave: e.ultima.clave, dx: e.ultima.dx, dy: e.ultima.dy, destinoId: destino.id } : null,
 };
 }

 // 1b) Windows ya la pasó solo a otra pantalla (sin minimizarla): anotar adónde volver.
 if (!e.fuera && e.ultima && !e.pantallas.some(p => clave(p) === e.ultima.clave)) {
 return { accion: 'anotar', motivo: 'su pantalla se apagó y Windows la pasó a otra',
 fuera: { clave: e.ultima.clave, dx: e.ultima.dx, dy: e.ultima.dy, destinoId: actual.id } };
 }

 // 2) Se movió por una pantalla apagada: devolverla cuando vuelva (y deje de parpadear).
 if (e.fuera) {
 const orig = e.pantallas.find(p => clave(p) === e.fuera.clave);
 if (!orig) return { accion: 'nada', motivo: 'su pantalla sigue apagada' };
 if (actual.id === orig.id) return { accion: 'olvidar', motivo: 'ya está en su pantalla' };
 if (desde < ESPERA_VOLVER_MS) return { accion: 'nada', motivo: 'su pantalla volvió: espero que se estabilice' };
 if (e.transmitiendo && orig.principal) return { accion: 'nada', motivo: 'transmitiendo: no vuelve a la principal' };
 if (e.modo !== 'ambas') return { accion: 'olvidar', motivo: 'modo fijo: la devuelve asegurarPantalla' };
 if (actual.id !== e.fuera.destinoId) return { accion: 'olvidar', motivo: 'la cambiaste de pantalla tú' };
 return { accion: 'volver', destino: orig, dx: e.fuera.dx, dy: e.fuera.dy, motivo: 'su pantalla se prendió' };
 }
 return { accion: 'nada', motivo: 'bien' };
}

module.exports = { clave, pantallaDe, recordar, elegirDestino, decidir, puesta, ESPERA_RESCATE_MS, ESPERA_VOLVER_MS, ESPERA_RECORDAR_MS };
