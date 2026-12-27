const { contextBridge, ipcRenderer } = require('electron');

// Idioma de la interfaz (config.json "idioma_interfaz"; "en" por defecto): lo usa traduccion.js
// Los preload van en caja de arena (sin fs): el idioma lo entrega el proceso principal
function leerIdioma() {
  try { return require('electron').ipcRenderer.sendSync('idioma-interfaz'); }
  catch (e) { return 'en'; }
}
contextBridge.exposeInMainWorld('idiomaInterfaz', leerIdioma());

contextBridge.exposeInMainWorld('claudia', {
 modelo: () => ipcRenderer.invoke('modelo'),
 animaciones: () => ipcRenderer.invoke('animaciones'),
 bvh: (archivo) => ipcRenderer.invoke('bvh', archivo), // baile de captura de movimiento (texto .bvh)
 ventana: () => ipcRenderer.invoke('ventana'),
 cursor: () => ipcRenderer.invoke('cursor'),
 mover: (x, y) => ipcRenderer.send('mover', x, y),
 ignorar: (si) => ipcRenderer.send('ignorar', si),
 // 30-11 (_antes_gancho_mouse): mientras la ventana deja pasar el mouse, main.js sondea el puntero y avisa aquí
 // {x, y (CSS de la página), sx, sy (pantalla)} cuando está encima (reemplaza al "forward", que ponía un gancho global)
 alRatonSobre: (fn) => ipcRenderer.on('raton_sobre', (e, d) => fn(d)),
 guardar: (cambios) => ipcRenderer.send('guardar', cambios),
 tamano: (nombre) => ipcRenderer.send('tamano', nombre),
 pantalla: (valor) => ipcRenderer.send('pantalla', String(valor)), // "1", "2" o "ambas"
 expandir: (px) => ipcRenderer.send('expandir', px), // crecer la ventana px por lado (arrastre, caída, baile)
 ocultar: () => ipcRenderer.send('ocultar'),
 salir: () => ipcRenderer.send('salir'),
 aClaudia: (accion) => ipcRenderer.send('aClaudia', String(accion)), // orden para Claudia (tmp\orden_claudia.json)
 escribir: () => ipcRenderer.send('escribirAbrir'), // "Escribirle a Claudia…": abre el cuadro de texto (26-10)
 log: (txt) => ipcRenderer.send('log', String(txt)),
 globoDuo: (dx) => ipcRenderer.send('globoDuo', Number(dx) || 0),
 // 25-11 noche (_antes_lalapipi_4): cuánto sobresale el meme agrandado de la caja base {arriba, izq, der, n} o null
 memeEspacio: (d) => ipcRenderer.send('memeEspacio', d && typeof d === 'object'
 ? { arriba: Number(d.arriba) || 0, izq: Number(d.izq) || 0, der: Number(d.der) || 0, n: Number(d.n) || 0 } : null), // dúo: el globo de la letra va sobre Claudia
 // menú del clic derecho: se dibuja en su propia ventana (menu.html) para que nunca quede cortado
 menuAbrir: (datos) => ipcRenderer.send('menuAbrir', datos),
 menuCerrar: () => ipcRenderer.send('menuCerrar'),
 alMenuElegido: (fn) => ipcRenderer.on('menuElegido', (e, i) => fn(i)),
 // modo chibi: cambiar de Claudia 3D a chibi y de vuelta (guardar = queda en config.json), y sus imágenes PNG
 chibi: (si, guardar) => ipcRenderer.send('chibi', !!si, !!guardar),
 chibiLista: () => ipcRenderer.invoke('chibiLista'),
 chibiImagen: (archivo) => ipcRenderer.invoke('chibiImagen', String(archivo)),
 // 26-11 (_antes_memoria_electron): dirección chibi:// de una imagen (sin copiarla a la memoria; main.js protocol.handle)
 // y "calentado" de la precarga (lee el archivo para la caché de disco de Windows; devuelve su tamaño, 0 = no está)
 chibiUrl: (archivo, mtime) => 'chibi://img/' + String(archivo).split('/').map(encodeURIComponent).join('/')
 + '?m=' + encodeURIComponent(String(mtime || 0)),
 chibiCalentar: (archivo) => ipcRenderer.invoke('chibiCalentar', String(archivo)),
 ramLibre: () => ipcRenderer.invoke('ramLibre'), // 19-11: MB libres del PC (precarga de imágenes)
 alChibiCambio: (fn) => ipcRenderer.on('chibiCambio', () => fn()),
 // disfraz de la chibi desde su menú ("" | "bruja"): main.js lo guarda en config.json "chibi_disfraz" y avisa a Claudia
 // 05-11 (_antes_disfraz_playa): pj = claudia|claudia -> su propio disfraz ("chibi_disfraz_pj")
 disfraz: (valor, pj) => ipcRenderer.send('disfraz', String(valor || ''), String(pj || '')),
 alEstado: (fn) => ipcRenderer.on('estado', (e, d) => fn(d)),
 alOrden: (fn) => ipcRenderer.on('orden', (e, d) => fn(d)),
 alRedimensionar: (fn) => ipcRenderer.on('redimensionado', (e, d) => fn(d)),
});
