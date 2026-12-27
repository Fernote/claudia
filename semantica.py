"""Memoria por significado: compara frases por lo que quieren decir, no solo por palabras iguales
("¿qué música me gusta?" encuentra "Le gusta d4vd").

Modelo: modelos\\potion_multilingual\\ (minishlab/potion-multilingual-128M, model2vec, licencia MIT): una tabla de
vectores por pedazo de palabra (500.353 x 256). No usa red neuronal ni tarjeta de video: el vector de una frase es
el promedio de los vectores de sus pedazos. La tabla (512 MB en disco) se abre "mapeada": a la memoria solo suben
las filas que se usan. El tokenizador original (tokenizer.json, 500.353 pedazos de ~100 idiomas) ocupa ~510 MB
de RAM con la librería tokenizers; por eso se usa uno propio y liviano: solo los pedazos en letras latinas
(vocab_latino.json, ~224.000, se arma una vez con preparar()) y el mismo método Unigram (Viterbi con los
puntajes del modelo). Pesa ~40 MB de RAM. Sin la librería model2vec: basta numpy.

 s = Semantica(); s.similitud('que musica me gusta', 'Le gusta d4vd') -> 0..1
Configuración: "memoria_semantica" en config.json (lo usa recuerdos.py).
"""
import json
import os
import re
import struct
import threading
import unicodedata

import numpy as np

BASE = os.path.dirname(os.path.abspath(__file__))
CARPETA = os.path.join(BASE, 'modelos', 'potion_multilingual')


VOCAB = 'vocab_latino.json'
LATINO = re.compile(r"^[▁a-zA-Z0-9áéíóúñüÁÉÍÓÚÑÜàèìòùâêîôûäëïöçÀÈÌÒÙÇ'\-]+$")
SEPARAR = re.compile(r"[^\w'\-]+|_")                  # el original separa la puntuación y los espacios


def preparar(carpeta=CARPETA):
    """Arma vocab_latino.json ({pedazo: [fila, puntaje]}) desde tokenizer.json. Se corre una sola vez."""
    with open(os.path.join(carpeta, 'tokenizer.json'), encoding='utf-8') as f:
        modelo = json.load(f)['model']
    if modelo.get('type') != 'Unigram':
        raise ValueError('se esperaba un tokenizador Unigram')
    vocab = {p: [i, round(s, 4)] for i, (p, s) in enumerate(modelo['vocab']) if LATINO.match(p)}
    with open(os.path.join(carpeta, VOCAB), 'w', encoding='utf-8') as f:
        json.dump(vocab, f, ensure_ascii=False, separators=(',', ':'))
    return len(vocab)


class Semantica:
    def __init__(self, carpeta=CARPETA):
        ruta_vocab = os.path.join(carpeta, VOCAB)
        if not os.path.exists(ruta_vocab):
            preparar(carpeta)
        with open(ruta_vocab, encoding='utf-8') as f:
            self.vocab = {p: (v[0], v[1]) for p, v in json.load(f).items()}
        self.largo_max = max(len(p) for p in self.vocab)
        ruta = os.path.join(carpeta, 'model.safetensors')
        with open(ruta, 'rb') as f:
            largo = struct.unpack('<Q', f.read(8))[0]
            cabeza = json.loads(f.read(largo))
        info = cabeza['embeddings']
        if info['dtype'] != 'F32':
            raise ValueError('formato de vectores no esperado: %s' % info['dtype'])
        inicio = 8 + largo + info['data_offsets'][0]
        self.tabla = np.memmap(ruta, dtype=np.float32, mode='r', offset=inicio, shape=tuple(info['shape']))
        self.cache = {}
        self.lock = threading.Lock()

    def _palabra(self, palabra):
        """Filas de los pedazos de "▁palabra" (Viterbi Unigram: la división con mejor puntaje total)."""
        s = '▁' + palabra
        n = len(s)
        mejor = [0.0] + [-1e18] * n
        desde = [None] * (n + 1)
        for i in range(1, n + 1):
            for j in range(max(0, i - self.largo_max), i):
                if mejor[j] <= -1e18:
                    continue
                pedazo = self.vocab.get(s[j:i])
                if pedazo is not None:
                    p = mejor[j] + pedazo[1]
                    if p > mejor[i]:
                        mejor[i], desde[i] = p, (j, pedazo[0])
            if desde[i] is None and mejor[i - 1] > -1e18:   # letra desconocida: se salta (como [UNK])
                mejor[i], desde[i] = mejor[i - 1] - 20.0, (i - 1, None)
        filas, i = [], n
        while i > 0 and desde[i] is not None:
            j, fila = desde[i]
            if fila is not None:
                filas.append(fila)
            i = j
        return filas[::-1]

    def ids(self, texto):
        filas = []
        for palabra in SEPARAR.split(unicodedata.normalize('NFKC', texto or '')):
            if palabra:
                filas.extend(self._palabra(palabra))
        return filas

    def vector(self, texto):
        texto = (texto or '').strip()
        with self.lock:
            v = self.cache.get(texto)
            if v is not None:
                return v
            ids = [i for i in self.ids(texto) if 0 <= i < self.tabla.shape[0]]
            if not ids:
                v = np.zeros(self.tabla.shape[1], dtype=np.float32)
            else:
                v = np.asarray(self.tabla[sorted(set(ids))], dtype=np.float32)
                # promedio con repeticiones (igual que model2vec): cada pedazo cuenta las veces que aparece
                pesos = np.array([ids.count(i) for i in sorted(set(ids))], dtype=np.float32)
                v = (v * pesos[:, None]).sum(axis=0) / pesos.sum()
                n = float(np.linalg.norm(v))
                v = v / n if n > 0 else v
            if len(self.cache) > 2000:
                self.cache.clear()
            self.cache[texto] = v
            return v

    def similitud(self, a, b):
        """Coseno entre las dos frases (0 a 1; ~0,5 o más ya es "habla de lo mismo")."""
        return max(0.0, float(np.dot(self.vector(a), self.vector(b))))


_INSTANCIA = {'s': None, 'error': None}
_CARGA = threading.Lock()


def obtener():
    """La instancia compartida (se carga la primera vez, ~1 s), o None si no se pudo."""
    if _INSTANCIA['s'] is None and _INSTANCIA['error'] is None:
        with _CARGA:
            if _INSTANCIA['s'] is None and _INSTANCIA['error'] is None:
                try:
                    _INSTANCIA['s'] = Semantica()
                except Exception as e:
                    _INSTANCIA['error'] = e
    return _INSTANCIA['s']
