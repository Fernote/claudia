// Recuadro de historial (historial.html, 11-11): la página solo puede recibir mensajes, cerrarse, fijarse encima y
// pedir que se abra un enlace (main.js acepta solo http/https y solo de ESTA ventana).
const { contextBridge, ipcRenderer } = require('electron');

// Idioma de la interfaz (config.json "idioma_interfaz"; "en" por defecto): lo usa traduccion.js
// Los preload van en caja de arena (sin fs): el idioma lo entrega el proceso principal
function leerIdioma() {
  try { return require('electron').ipcRenderer.sendSync('idioma-interfaz'); }
  catch (e) { return 'en'; }
}
contextBridge.exposeInMainWorld('idiomaInterfaz', leerIdioma());

contextBridge.exposeInMainWorld('historialMiku', {
 cerrar: () => ipcRenderer.send('historialCerrar'),
 fijar: (si) => ipcRenderer.send('historialFijar', !!si),
 abrir: (url) => ipcRenderer.send('historialEnlace', String(url || '')),
 alMensajes: (fn) => ipcRenderer.on('mensajes', (e, lista, todo) => fn(lista || [], !!todo)),
 alPersonaje: (fn) => ipcRenderer.on('personaje', (e, pj) => fn(String(pj || ''))),
 alFijado: (fn) => ipcRenderer.on('fijado', (e, si) => fn(!!si)),
});
