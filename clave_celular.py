"""Clave del celular para levantar por 10 min los límites de las consolas (14-12).

La clave NUNCA se guarda ni se muestra: se guarda solo su hash PBKDF2-SHA256 con una sal aleatoria (>= 200000
iteraciones) en memoria\\clave_celular.bin, cifrado con secretos.py (DPAPI). La usan:
 - herramientas\\fijar_clave_celular.py -> guardar() con getpass (la crea el usuario en el PC).
 - celular_servidor.py (POST /consolas/clave) -> verificar() con hmac.compare_digest.
El pase resultante (600 s) solo lo lleva celular_servidor; aquí no se guarda nada más.

Formato del archivo (JSON): {"algo": "pbkdf2_sha256", "iter": N, "sal": <b64>, "hash": <b64>}.
"""
import base64
import hashlib
import hmac
import os

BASE = os.path.dirname(os.path.abspath(__file__))
RUTA = os.path.join(BASE, 'memoria', 'clave_celular.bin')

ALGO = 'pbkdf2_sha256'
ITER = 260000           # >= 200000 (requisito)
MIN = 8                 # mínimo de caracteres
PROHIBIDA = '1234'      # clave rechazada a propósito (demasiado simple)


def _secretos():
    import secretos
    return secretos


def _leer():
    """El dict guardado {algo, iter, sal, hash} o None si no hay / está roto."""
    try:
        if not _secretos().existe(RUTA):
            return None
        obj = _secretos().leer_json(RUTA)
    except Exception:
        return None
    if not isinstance(obj, dict) or not obj.get('sal') or not obj.get('hash'):
        return None
    return obj


def hay():
    """True si ya hay una clave configurada."""
    return _leer() is not None


def guardar(clave):
    """Valida y guarda el hash. Devuelve None si quedó guardada, o el motivo del rechazo (str)."""
    clave = str(clave or '')
    if len(clave) < MIN:
        return 'La clave debe tener al menos %d caracteres.' % MIN
    if clave == PROHIBIDA:
        return 'Esa clave está prohibida, elige otra.'
    sal = os.urandom(16)
    derivado = hashlib.pbkdf2_hmac('sha256', clave.encode('utf-8'), sal, ITER)
    obj = {'algo': ALGO, 'iter': ITER,
           'sal': base64.b64encode(sal).decode('ascii'),
           'hash': base64.b64encode(derivado).decode('ascii')}
    os.makedirs(os.path.dirname(RUTA), exist_ok=True)
    _secretos().escribir_json(RUTA, obj)
    return None


def verificar(clave):
    """True si `clave` coincide con el hash guardado (comparación en tiempo constante)."""
    obj = _leer()
    if obj is None:
        return False
    try:
        sal = base64.b64decode(obj['sal'])
        esperado = base64.b64decode(obj['hash'])
        it = int(obj.get('iter') or ITER)
    except Exception:
        return False
    derivado = hashlib.pbkdf2_hmac('sha256', str(clave or '').encode('utf-8'), sal, it)
    return hmac.compare_digest(derivado, esperado)
