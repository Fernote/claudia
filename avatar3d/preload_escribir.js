// "Escribirle a Claudia" (escribir.html, 26-10): la página solo puede mandar el texto escrito, cerrarse y decir su alto.
// main.js revisa que venga de ESTA ventana, lo firma y se lo pasa a Claudia (tmp\orden_claudia.json).
const { contextBridge, ipcRenderer } = require('electron');

// Idioma de la interfaz (config.json "idioma_interfaz"; "en" por defecto): lo usa traduccion.js
// Los preload van en caja de arena (sin fs): el idioma lo entrega el proceso principal
function leerIdioma() {
  try { return require('electron').ipcRenderer.sendSync('idioma-interfaz'); }
  catch (e) { return 'en'; }
}
contextBridge.exposeInMainWorld('idiomaInterfaz', leerIdioma());

contextBridge.exposeInMainWorld('escribirMiku', {
 enviar: (texto) => ipcRenderer.send('escribirEnviar', String(texto || '')),
 cerrar: () => ipcRenderer.send('escribirCerrar'),
 alto: (h) => ipcRenderer.send('escribirAlto', Number(h) || 0),
 alResponder: (fn) => ipcRenderer.on('respuesta', (e, t) => fn(String(t || ''))),
 alFoco: (fn) => ipcRenderer.on('foco', () => fn()),
});
