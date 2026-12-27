// Bailes de captura de movimiento (BVH de CMU) adaptados a los huesos de Claudia (VRM).
// Lee el .bvh (texto) que entrega main.js, calcula la rotación de cada hueso en el mundo cuadro a cuadro,
// la corrige según la pose de descanso de cada esqueleto y la pasa a rotaciones locales de VRM.
// Resultado: cuadros a 30 por segundo con un cuaternión por hueso + la posición de la cadera.
import * as THREE from 'three';

// Catálogo: archivo (dentro de animaciones\baile), fragmento [desde, hasta] en segundos y nombre visible.
// Fuente y licencia de cada uno: ver LICENCIA.txt (sección 5).
export const BAILES = {
 charleston: { archivo: 'cmu_shriinivas_cmubvh/bvh/93_03.bvh', desde: 0.3, hasta: 3.6, repetir: 3, nombre: 'Charleston (CMU 93_03)' },
 charlestonFancy: { archivo: 'cmu_shriinivas_cmubvh/bvh/93_08.bvh', desde: 0.2, hasta: 4.5, repetir: 2, nombre: 'Charleston "fancy" (CMU 93_08)' },
 lindy: { archivo: 'cmu_shriinivas_cmubvh/bvh/93_06.bvh', desde: 0.2, hasta: 3.3, repetir: 3, nombre: 'Lindy hop (CMU 93_06)' },
 india: { archivo: 'cmu_shriinivas_cmubvh/bvh/94_01.bvh', desde: 4, hasta: 16, repetir: 1, nombre: 'Danza india (CMU 94_01)' },
};
// (60_01 salsa se probó y se descartó: es baile en pareja y tiene una sentadilla muy baja que se ve rara sola)

// hueso BVH (esqueleto CMU) -> hueso humanoide VRM
const MAPA = {
 Hips: 'hips', LowerBack: 'spine', Spine: 'chest', Spine1: 'upperChest', Neck1: 'neck', Head: 'head',
 LeftUpLeg: 'leftUpperLeg', LeftLeg: 'leftLowerLeg', LeftFoot: 'leftFoot', LeftToeBase: 'leftToes',
 RightUpLeg: 'rightUpperLeg', RightLeg: 'rightLowerLeg', RightFoot: 'rightFoot', RightToeBase: 'rightToes',
 LeftShoulder: 'leftShoulder', LeftArm: 'leftUpperArm', LeftForeArm: 'leftLowerArm', LeftHand: 'leftHand',
 RightShoulder: 'rightShoulder', RightArm: 'rightUpperArm', RightForeArm: 'rightLowerArm', RightHand: 'rightHand',
};
// padre de cada hueso VRM (cadena humanoide) y el hijo que marca hacia dónde apunta en descanso
const PADRE_VRM = {
 spine: 'hips', chest: 'spine', upperChest: 'chest', neck: 'upperChest', head: 'neck',
 leftShoulder: 'upperChest', leftUpperArm: 'leftShoulder', leftLowerArm: 'leftUpperArm', leftHand: 'leftLowerArm',
 rightShoulder: 'upperChest', rightUpperArm: 'rightShoulder', rightLowerArm: 'rightUpperArm', rightHand: 'rightLowerArm',
 leftUpperLeg: 'hips', leftLowerLeg: 'leftUpperLeg', leftFoot: 'leftLowerLeg', leftToes: 'leftFoot',
 rightUpperLeg: 'hips', rightLowerLeg: 'rightUpperLeg', rightFoot: 'rightLowerLeg', rightToes: 'rightFoot',
};
const HIJO_VRM = {
 spine: 'chest', chest: 'upperChest', upperChest: 'neck', neck: 'head',
 leftShoulder: 'leftUpperArm', leftUpperArm: 'leftLowerArm', leftLowerArm: 'leftHand', leftHand: 'leftMiddleProximal',
 rightShoulder: 'rightUpperArm', rightUpperArm: 'rightLowerArm', rightLowerArm: 'rightHand', rightHand: 'rightMiddleProximal',
 leftUpperLeg: 'leftLowerLeg', leftLowerLeg: 'leftFoot', leftFoot: 'leftToes',
 rightUpperLeg: 'rightLowerLeg', rightLowerLeg: 'rightFoot', rightFoot: 'rightToes',
};

// ---- lector de BVH (solo datos: jerarquía, desplazamientos, canales y cuadros)
function leerBVH(texto) {
 const tok = texto.split(/\s+/).filter(Boolean);
 let i = 0;
 const juntas = [];
 function junta(padre) {
 const nombre = tok[i++];
 const j = { nombre, padre, offset: new THREE.Vector3(), canales: [], hijos: [], fin: null };
 juntas.push(j);
 if (tok[i++] !== '{') throw new Error('BVH: falta {');
 while (i < tok.length) {
 const t = tok[i++];
 if (t === 'OFFSET') { j.offset.set(+tok[i], +tok[i + 1], +tok[i + 2]); i += 3; }
 else if (t === 'CHANNELS') { const n = +tok[i++]; for (let k = 0; k < n; k++) j.canales.push(tok[i++]); }
 else if (t === 'JOINT') j.hijos.push(junta(j));
 else if (t === 'End') { i++; i++; i++; j.fin = new THREE.Vector3(+tok[i], +tok[i + 1], +tok[i + 2]); i += 3; i++; }
 else if (t === '}') break;
 }
 return j;
 }
 while (tok[i] !== 'ROOT') i++;
 i++;
 junta(null);
 while (tok[i] !== 'Frames:') i++;
 const nCuadros = +tok[i + 1];
 i += 2;
 while (tok[i] !== 'Time:') i++;
 const dtCuadro = +tok[i + 1];
 i += 2;
 const nCanales = juntas.reduce((s, j) => s + j.canales.length, 0);
 const datos = new Float32Array(nCuadros * nCanales);
 for (let k = 0; k < datos.length && i < tok.length; k++) datos[k] = +tok[i++];
 return { juntas, nCuadros, dtCuadro, nCanales, datos };
}

const EJES = { X: new THREE.Vector3(1, 0, 0), Y: new THREE.Vector3(0, 1, 0), Z: new THREE.Vector3(0, 0, 1) };

// Cinemática directa de un cuadro: rotación y posición en el mundo de cada junta.
function poseBVH(b, f, rot, pos) {
 let c = f * b.nCanales;
 const q = new THREE.Quaternion(), qa = new THREE.Quaternion();
 for (const j of b.juntas) {
 q.identity();
 const p = j.offset.clone();
 for (const ch of j.canales) {
 const v = b.datos[c++];
 if (ch === 'Xposition') p.x = v; else if (ch === 'Yposition') p.y = v; else if (ch === 'Zposition') p.z = v;
 else { qa.setFromAxisAngle(EJES[ch[0]], THREE.MathUtils.degToRad(v)); q.multiply(qa); }
 }
 if (j.padre) {
 const rp = rot.get(j.padre.nombre), pp = pos.get(j.padre.nombre);
 rot.set(j.nombre, rp.clone().multiply(q));
 pos.set(j.nombre, p.applyQuaternion(rp).add(pp));
 } else { rot.set(j.nombre, q.clone()); pos.set(j.nombre, p); }
 }
}

// Convierte un baile a cuadros para el VRM. vrm: el modelo ya cargado (huesos normalizados en descanso).
export function prepararBaile(texto, vrm, def, fps = 30) {
 const b = leerBVH(texto);
 const H = n => vrm.humanoid.getNormalizedBoneNode(n);
 // dirección de descanso de cada hueso: VRM (en el mundo, modelo mirando a +Z) y BVH (suma de desplazamientos)
 // posición de DESCANSO de un hueso (los huesos normalizados descansan sin rotación: basta sumar posiciones locales
 // hasta la raíz del esqueleto). La cadera se toma con su posición original (la app la mueve al animar).
 const raiz = vrm.humanoid.normalizedHumanBonesRoot;
 const caderaOrig = def.caderaBase || (H('hips') ? H('hips').position : new THREE.Vector3());
 const posVRM = n => {
 let h = H(n); if (!h) return null;
 const p = new THREE.Vector3();
 while (h && h !== raiz) { p.add(h === H('hips') ? caderaOrig : h.position); h = h.parent; }
 return p;
 };
 // (VRM 0.x quedó girado 180°: se trabaja en el espacio del modelo con la convención VRM 1.0)
 const giro0 = vrm.meta && vrm.meta.metaVersion === '0';
 const aConv = v => giro0 ? new THREE.Vector3(-v.x, v.y, -v.z) : v;
 const juntaPorNombre = new Map(b.juntas.map(j => [j.nombre, j]));
 const restoBVH = new Map(); // posición de descanso de cada junta
 for (const j of b.juntas) restoBVH.set(j.nombre, j.padre ? j.offset.clone().add(restoBVH.get(j.padre.nombre)) : new THREE.Vector3());
 const correccion = {};
 for (const [nb, nv] of Object.entries(MAPA)) {
 if (!H(nv)) continue;
 const hijoV = HIJO_VRM[nv];
 let dv = null, db = null;
 if (hijoV && H(hijoV)) { const a = posVRM(nv), c = posVRM(hijoV); if (a && c) dv = aConv(c.sub(a)).normalize(); }
 const j = juntaPorNombre.get(nb);
 // en BVH, la dirección del hueso es la del desplazamiento de su primer hijo con largo (o su "End Site")
 const hijoB = j && (j.hijos.find(h => h.offset.length() > 1e-4) || (j.hijos[0] && j.hijos[0].hijos.find(h => h.offset.length() > 1e-4)));
 if (hijoB) db = restoBVH.get(hijoB.nombre).clone().sub(restoBVH.get(nb)).normalize();
 else if (j && j.fin) db = j.fin.clone().normalize();
 correccion[nv] = dv && db ? new THREE.Quaternion().setFromUnitVectors(dv, db) : new THREE.Quaternion();
 }
 // escala: largo de la pierna VRM / largo de la pierna BVH
 const largoB = juntaPorNombre.get('LeftLeg').offset.length() + juntaPorNombre.get('LeftFoot').offset.length();
 const a = posVRM('leftUpperLeg'), cpie = posVRM('leftFoot');
 const largoV = a && cpie ? a.distanceTo(cpie) : 0.8;
 const escala = largoV / largoB;
 const caderaV = posVRM('hips');
 const tobilloV = cpie ? cpie.y : 0.08;

 // cuadros del fragmento, re-muestreados a "fps"
 const ini = Math.max(0, Math.floor(def.desde / b.dtCuadro)), fin = Math.min(b.nCuadros - 1, Math.floor(def.hasta / b.dtCuadro));
 const paso = 1 / fps / b.dtCuadro;
 const rot = new Map(), pos = new Map();
 const crudos = [];
 for (let f = ini; f <= fin; f += paso) {
 poseBVH(b, Math.round(f), rot, pos);
 const w = {};
 for (const [nb, nv] of Object.entries(MAPA)) if (rot.has(nb) && H(nv)) w[nv] = rot.get(nb).clone().multiply(correccion[nv]);
 const pie = Math.min(pos.get('LeftFoot').y, pos.get('RightFoot').y);
 crudos.push({ w, cadera: pos.get('Hips').clone(), pie, rumbo: rumbo(rot.get('Hips')) });
 }
 // de frente a la cámara: se resta el rumbo promedio; y el desplazamiento por la sala se suaviza
 // (se deja solo el vaivén local, así no se sale de su lugar)
 let sx = 0, sz = 0;
 for (const c of crudos) { sx += Math.sin(c.rumbo); sz += Math.cos(c.rumbo); }
 const rumboMedio = Math.atan2(sx, sz);
 const qFrente = new THREE.Quaternion().setFromAxisAngle(EJES.Y, -rumboMedio);
 const ventana = Math.round(fps * 1.2);
 const piso = Math.min(...crudos.map(c => c.pie));
 const cuadros = crudos.map((c, k) => {
 let mx = 0, mz = 0, n = 0;
 for (let m = Math.max(0, k - ventana); m <= Math.min(crudos.length - 1, k + ventana); m++) { mx += crudos[m].cadera.x; mz += crudos[m].cadera.z; n++; }
 const local = new THREE.Vector3(c.cadera.x - mx / n, 0, c.cadera.z - mz / n).applyQuaternion(qFrente).multiplyScalar(escala);
 local.x = Math.max(-0.12, Math.min(0.12, local.x)); local.z = Math.max(-0.12, Math.min(0.12, local.z));
 // altura: la cadera sobre el pie más bajo del cuadro, más lo que mide el tobillo de Claudia (pies en el piso)
 const alto = (c.cadera.y - c.pie) * escala + tobilloV;
 const w = {};
 for (const n2 of Object.keys(c.w)) w[n2] = qFrente.clone().multiply(c.w[n2]);
 // locales: rotación del hueso respecto de su padre VRM
 const q = {};
 for (const n2 of Object.keys(w)) {
 const p = PADRE_VRM[n2];
 let qp = null;
 for (let pp = p; pp && !qp; pp = PADRE_VRM[pp]) if (w[pp]) qp = w[pp];
 const loc = qp ? qp.clone().invert().multiply(w[n2]) : w[n2].clone();
 if (giro0) { loc.x = -loc.x; loc.z = -loc.z; } // vuelta a los ejes de VRM 0.x
 q[n2] = loc;
 }
 const cad = new THREE.Vector3(giro0 ? -local.x : local.x, alto - (caderaV ? caderaV.y : 0.9), giro0 ? -local.z : local.z);
 return { q, cad };
 });
 return { fps, cuadros, dur: cuadros.length / fps, repetir: def.repetir || 1, nombre: def.nombre };
}
function rumbo(q) { const f = new THREE.Vector3(0, 0, 1).applyQuaternion(q); return Math.atan2(f.x, f.z); }

// Cuadro del clip en el tiempo s (interpolado entre cuadros)
function cuadroClip(baile, s, salida) {
 const f = Math.max(0, Math.min(baile.cuadros.length - 1.001, s * baile.fps)), i0 = Math.floor(f), i1 = i0 + 1, k = f - i0;
 const A = baile.cuadros[i0], B = baile.cuadros[i1];
 for (const n of Object.keys(A.q)) {
 const o = salida.q[n] || (salida.q[n] = new THREE.Quaternion());
 o.copy(A.q[n]).slerp(B.q[n] || A.q[n], k);
 }
 salida.cad.copy(A.cad).lerp(B.cad, k);
 return salida;
}
// Duración total con repeticiones: cada repetición empalma con la anterior mezclando X segundos (sin salto)
const EMPALME = 0.35;
export function duracionBaile(b) { return b.dur + (b.repetir - 1) * (b.dur - EMPALME); }
const otro = { q: {}, cad: new THREE.Vector3() };
export function cuadroBaile(baile, t, salida) {
 const X = EMPALME, D = baile.dur, R = baile.repetir;
 t = Math.max(0, Math.min(duracionBaile(baile) - 1e-3, t));
 let seg = 0, ini = 0, largo = D; // segmento 0: clip [0, D]; los demás: [X, D]
 while (seg < R - 1 && t >= ini + largo) { ini += largo; seg++; largo = D - X; }
 const s = (seg === 0 ? 0 : X) + (t - ini); // tiempo dentro del clip
 cuadroClip(baile, s, salida);
 if (seg < R - 1 && s > D - X) { // últimos X s: se mezcla con el comienzo de la repetición
 const a = (s - (D - X)) / X;
 cuadroClip(baile, s - (D - X), otro);
 for (const n of Object.keys(salida.q)) if (otro.q[n]) salida.q[n].slerp(otro.q[n], a);
 salida.cad.lerp(otro.cad, a);
 }
 return salida;
}
