"""Ahorro de RAM del servidor de voz (optimización 4, 24-10-2026).

infer_rvc_python guarda dos copias del índice de la voz: el índice faiss (IndexIVFFlat, ya trae todos los vectores)
y "big_npy" (la misma tabla otra vez como arreglo de numpy: ~350 MB para la voz base y ~90 MB para una segunda voz). Solo se usa así:
    npy = np.sum(big_npy[ix] * peso, axis=1)        (ix = los 8 vecinos de cada cuadro, sacados de index.search)
Aquí se cambia big_npy por un objeto que pide esos vectores al mismo índice (reconstruct_batch). Los valores son
exactamente los mismos (el índice "Flat" guarda los vectores sin comprimir), así que la voz no cambia ni un bit.
config.json de Claudia "rvc_indice_liviano": false lo apaga (vuelve a la copia completa).
"""
import numpy as np


class VectoresDelIndice:
    """Hace de big_npy: big_npy[ix] -> arreglo (forma de ix + (d,)) con los vectores pedidos, sacados del índice."""

    def __init__(self, indice):
        import faiss
        faiss.extract_index_ivf(indice).make_direct_map()     # id -> vector (ocupa ~1 MB)
        self.indice = indice
        self.n = int(indice.ntotal)
        self.d = int(indice.d)
        self.shape = (self.n, self.d)
        self.dtype = np.dtype('float32')

    def __len__(self):
        return self.n

    def __getitem__(self, ix):
        ix = np.asarray(ix)
        if ix.dtype.kind not in 'iu':
            raise TypeError('solo índices enteros')
        claves = np.where(ix < 0, ix + self.n, ix).astype('int64').ravel()   # -1 = el último, como en numpy
        if claves.size and (claves.min() < 0 or claves.max() >= self.n):
            raise IndexError('índice fuera de rango')
        if not claves.size:
            return np.zeros(ix.shape + (self.d,), np.float32)
        return self.indice.reconstruct_batch(claves).reshape(ix.shape + (self.d,))


def aligerar(convertidor, log=print):
    """Cambia el big_npy del modelo ya cargado de este convertidor (BaseLoader) por VectoresDelIndice.
    Devuelve los MB liberados (0 si no había nada que aligerar)."""
    try:
        mv = getattr(convertidor, 'model_vc', None) or {}
        indice, grande = mv.get('index'), mv.get('big_npy')
        if indice is None or not isinstance(grande, np.ndarray):
            return 0
        liviano = VectoresDelIndice(indice)
        prueba = np.array([[0, liviano.n - 1, liviano.n // 2, -1]])
        if not np.array_equal(liviano[prueba], grande[prueba]):     # por si acaso: si no calza, no se cambia nada
            log('Índice liviano: los vectores no calzan; dejo la copia completa')
            return 0
        mb = grande.nbytes / 2 ** 20
        mv['big_npy'] = liviano
        del grande
        import gc
        gc.collect()
        return round(mb)
    except Exception as e:
        log('Índice liviano: no se pudo (%s); dejo la copia completa' % e)
        return 0
