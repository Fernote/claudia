// Calendario del PC (calendario.html, 19-11): la página solo puede pedir los datos de un rango de fechas, marcar o mover
// una tarea SUGERIDA por Claudia, abrir un enlace http/https, cerrarse y fijarse encima. main.js revisa todo y solo acepta
// pedidos de ESTA ventana (los eventos del Google Calendar son de solo lectura: no hay forma de cambiarlos desde aquí).
// 20-11: también pedir el resumen de UNA reunión (fecha + id) y "prepararla con más detalle" (solo lectura).
const { contextBridge, ipcRenderer } = require('electron');

// Idioma de la interfaz (config.json "idioma_interfaz"; "en" por defecto): lo usa traduccion.js
// Los preload van en caja de arena (sin fs): el idioma lo entrega el proceso principal
function leerIdioma() {
  try { return require('electron').ipcRenderer.sendSync('idioma-interfaz'); }
  catch (e) { return 'en'; }
}
contextBridge.exposeInMainWorld('idiomaInterfaz', leerIdioma());

contextBridge.exposeInMainWorld('calMiku', {
 pedir: (desde, hasta, forzar) => ipcRenderer.invoke('calPedir', String(desde || ''), String(hasta || ''), !!forzar),
 marcar: (id, hecha, fecha) => ipcRenderer.invoke('calMarcar', String(id || ''), !!hecha, String(fecha || '')),
 mover: (id, fecha) => ipcRenderer.invoke('calMover', String(id || ''), String(fecha || '')),
 // 20-11: resumen de una reunión (solo lectura, 0 tokens) y "Preparar con más detalle" (1 Haiku, solo lectura)
 reunion: (fecha, id) => ipcRenderer.invoke('calReunion', String(fecha || ''), String(id || '')),
 reunionDetalle: (fecha, id) => ipcRenderer.invoke('calReunionDetalle', String(fecha || ''), String(id || '')),
 // 21-11: consola "Pregúntale a Claudia" (pregunta + rango visible + lo seleccionado + últimas 3 preguntas; solo consulta)
 consola: (p) => ipcRenderer.invoke('calConsola', {
 pregunta: String((p && p.pregunta) || ''), desde: String((p && p.desde) || ''), hasta: String((p && p.hasta) || ''),
 sel: p && p.sel ? { id: String(p.sel.id || ''), tipo: String(p.sel.tipo || ''), fecha: String(p.sel.fecha || '') } : null,
 historial: (p && Array.isArray(p.historial) ? p.historial : []).slice(-3).map(h => ({ p: String((h && h.p) || ''), r: String((h && h.r) || '') })),
 }),
 abrir: (url) => ipcRenderer.send('calEnlace', String(url || '')),
 cerrar: () => ipcRenderer.send('calCerrar'),
 fijar: (si) => ipcRenderer.send('calFijar', !!si),
 alFijado: (fn) => ipcRenderer.on('calFijado', (e, si) => fn(!!si)),
 alRecargar: (fn) => ipcRenderer.on('calRecargar', () => fn()),
 alIr: (fn) => ipcRenderer.on('calIr', (e, f) => fn(String(f || ''))),
});
