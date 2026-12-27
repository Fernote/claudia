const fs = require('fs');
const base = __dirname;
const js = fs.readFileSync(base + '\\assets\\web\\app.js', 'utf8');
const html = fs.readFileSync(base + '\\assets\\web\\index.html', 'utf8');
const puente = fs.readFileSync(base + '\\src\\cl\\claude\\claudia\\Puente.java', 'utf8');

// N.methods used
const nm = new Set();
for (const m of js.matchAll(/\bN\.([A-Za-z_]+)/g)) nm.add(m[1]);

// Puente @JavascriptInterface public methods
const pm = new Set();
const re = /@JavascriptInterface\s+[\s\S]{0,120}?public\s+[\w<>\[\]]+\s+([A-Za-z_]+)\s*\(/g;
for (const m of puente.matchAll(re)) pm.add(m[1]);

console.log('N.metodos usados:', [...nm].sort().join(', '));
console.log('---');
const faltanN = [...nm].filter(x => !pm.has(x));
console.log('N.* sin metodo en Puente:', faltanN.length ? faltanN.join(', ') : '(ninguno)');
console.log('---');

// ids in html
const ids = new Set();
for (const m of html.matchAll(/id="([^"]+)"/g)) ids.add(m[1]);
// ids referenced in js via $('#id') or $$('#id ...') or getElementById('id')
const refs = new Set();
for (const m of js.matchAll(/\$\$?\('#([A-Za-z0-9_-]+)/g)) refs.add(m[1]);
for (const m of js.matchAll(/getElementById\('([^']+)'\)/g)) refs.add(m[1]);
const faltaId = [...refs].filter(x => !ids.has(x));
console.log('ids referenciados en JS:', refs.size, '| en HTML:', ids.size);
console.log('ids en JS que NO estan en HTML:', faltaId.length ? faltaId.sort().join(', ') : '(ninguno)');
console.log('---');
console.log('Puente metodos total:', pm.size);
