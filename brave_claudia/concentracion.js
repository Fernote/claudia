// Pagina del modo concentracion (29-10): cuenta regresiva y, al terminar, vuelve sola a la pagina que tapo
// (solo direcciones http/https). La extension (background.js) tambien la destapa cuando Claudia apaga el modo.
'use strict';
(function () {
 const p = new URLSearchParams(location.search);
 const u = p.get('u') || '';
 const hasta = Number(p.get('hasta')) || 0;
 const web = /^https?:\/\//i.test(u);
 let host = '';
 try { host = web ? new URL(u).hostname.replace(/^www\./, '') : ''; } catch (e) { host = ''; }
 document.getElementById('sitio').textContent = host || '—';
 const cuenta = document.getElementById('cuenta');

 function dos(n) { return (n < 10 ? '0' : '') + n; }

 function tic() {
 const falta = Math.max(0, Math.round((hasta - Date.now()) / 1000));
 const h = Math.floor(falta / 3600);
 const m = Math.floor((falta % 3600) / 60);
 const s = falta % 60;
 cuenta.textContent = (h ? h + ':' + dos(m) : m) + ':' + dos(s);
 document.title = 'Concentración · ' + (h ? h + ' h ' : '') + m + ' min';
 if (falta <= 0) {
 clearInterval(reloj);
 document.getElementById('vuelve').textContent = 'Terminó. Volviendo…';
 if (web) setTimeout(() => location.replace(u), 5000); // por si Claudia no alcanzo a avisar
 }
 }
 const reloj = setInterval(tic, 1000);
 tic();
})();
