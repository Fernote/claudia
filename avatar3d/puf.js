// "¡Puf!": nube de humo con destellos (solo CSS, sin three.js). Se usa al pasar de Claudia 3D a chibi y de vuelta.
// puf(padre, x, y, tam): x, y en px dentro de "padre"; tam = radio aproximado de la nube. Dura ~0,9 s y se borra sola.
const CSS = `
.puf-capa{position:absolute;left:0;top:0;width:100%;height:100%;pointer-events:none;overflow:visible;z-index:4}
.puf-nube{position:absolute;border-radius:50%;opacity:0;
 background:radial-gradient(circle at 38% 35%,#ffffff 0%,#effcff 40%,#c6f1fb 72%,rgba(198,241,251,0) 100%);
 transform:translate(-50%,-50%) scale(.2);animation:puf-nube var(--d,.8s) cubic-bezier(.2,.8,.3,1) var(--r,0s) forwards}
.puf-destello{position:absolute;width:var(--t,14px);height:var(--t,14px);transform:translate(-50%,-50%) scale(0);
 animation:puf-destello var(--d,.8s) ease-out var(--r,0s) forwards}
.puf-destello::before{content:"";position:absolute;inset:0;background:var(--c,#7fe9ff);
 clip-path:polygon(50% 0,61% 39%,100% 50%,61% 61%,50% 100%,39% 61%,0 50%,39% 39%)}
.puf-texto{position:absolute;font:900 var(--f,20px) "Segoe UI",sans-serif;color:#ff5fa2;white-space:nowrap;
 -webkit-text-stroke:1.5px #fff;paint-order:stroke;transform:translate(-50%,-50%) scale(0);
 animation:puf-texto .9s cubic-bezier(.3,1.6,.5,1) forwards}
@keyframes puf-nube{0%{transform:translate(-50%,-50%) scale(.2);opacity:.97}55%{opacity:.92}
 100%{transform:translate(calc(-50% + var(--dx)),calc(-50% + var(--dy))) scale(1.25);opacity:0}}
@keyframes puf-destello{0%{transform:translate(-50%,-50%) scale(0) rotate(0)}
 35%{transform:translate(calc(-50% + var(--dx) * .6),calc(-50% + var(--dy) * .6)) scale(1.2) rotate(45deg)}
 100%{transform:translate(calc(-50% + var(--dx)),calc(-50% + var(--dy))) scale(0) rotate(130deg)}}
@keyframes puf-texto{0%{transform:translate(-50%,-50%) scale(0)}40%{transform:translate(-50%,-85%) scale(1.15)}
 75%{transform:translate(-50%,-90%) scale(1);opacity:1}100%{transform:translate(-50%,-100%) scale(1);opacity:0}}
`;
let estilo = null;
const COLORES = ['#7fe9ff', '#ff8fc4', '#fff27a', '#ffffff', '#39c5bb'];

export function puf(padre, x, y, tam = 60, conTexto = true) {
 if (!estilo) { estilo = document.createElement('style'); estilo.textContent = CSS; document.head.appendChild(estilo); }
 const capa = document.createElement('div');
 capa.className = 'puf-capa';
 const r = Math.random;
 // nubecitas: una grande al centro y varias alrededor que se abren hacia afuera
 for (let i = 0; i < 9; i++) {
 const n = document.createElement('div');
 n.className = 'puf-nube';
 const a = i === 0 ? 0 : (i / 8) * Math.PI * 2 + r() * 0.4, d = i === 0 ? 0 : tam * (0.45 + 0.25 * r());
 const s = (i === 0 ? 1.1 : 0.55 + 0.3 * r()) * tam;
 Object.assign(n.style, { left: x + Math.cos(a) * tam * 0.25 + 'px', top: y + Math.sin(a) * tam * 0.2 + 'px', width: s + 'px', height: s + 'px' });
 n.style.setProperty('--dx', Math.cos(a) * d + 'px'); n.style.setProperty('--dy', Math.sin(a) * d * 0.8 - tam * 0.1 + 'px');
 n.style.setProperty('--d', (0.65 + 0.25 * r()).toFixed(2) + 's'); n.style.setProperty('--r', (i === 0 ? 0 : 0.04 * r()).toFixed(2) + 's');
 capa.appendChild(n);
 }
 // destellos (estrellitas de 4 puntas) que salen disparados
 for (let i = 0; i < 10; i++) {
 const e = document.createElement('div');
 e.className = 'puf-destello';
 const a = r() * Math.PI * 2, d = tam * (0.9 + 0.6 * r());
 Object.assign(e.style, { left: x + 'px', top: y + 'px' });
 e.style.setProperty('--t', Math.round(8 + 10 * r()) + 'px');
 e.style.setProperty('--c', COLORES[i % COLORES.length]);
 e.style.setProperty('--dx', Math.cos(a) * d + 'px'); e.style.setProperty('--dy', Math.sin(a) * d * 0.85 + 'px');
 e.style.setProperty('--d', (0.6 + 0.35 * r()).toFixed(2) + 's'); e.style.setProperty('--r', (0.05 + 0.1 * r()).toFixed(2) + 's');
 capa.appendChild(e);
 }
 if (conTexto) {
 const t = document.createElement('div');
 t.className = 'puf-texto'; t.textContent = '¡puf!';
 t.style.setProperty('--f', Math.round(Math.max(14, tam * 0.36)) + 'px');
 Object.assign(t.style, { left: x + 'px', top: y - tam * 0.55 + 'px' });
 capa.appendChild(t);
 }
 padre.appendChild(capa);
 setTimeout(() => capa.remove(), 1300);
}
