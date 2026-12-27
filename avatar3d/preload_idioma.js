// Idioma de la interfaz para ventanas que no necesitan nada mas (globo.html, kanji.html).
// config.json "idioma_interfaz" ("en" por defecto | "es"); lo lee avatar3d\traduccion.js.
const { contextBridge } = require('electron');

// Los preload van en caja de arena (sin fs): el idioma lo entrega el proceso principal
function leerIdioma() {
  try { return require('electron').ipcRenderer.sendSync('idioma-interfaz'); }
  catch (e) { return 'en'; }
}
contextBridge.exposeInMainWorld('idiomaInterfaz', leerIdioma());
