// Menú de Claudia (menu.html): solo puede avisar qué opción se eligió (main.js se la pasa a la página de Claudia)
const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('menuMiku', {
 elegir: (i, sigue) => ipcRenderer.send('menuElegido', Number(i), !!sigue),
 cerrar: () => ipcRenderer.send('menuCerrar'),
});
