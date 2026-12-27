"""entregas_fuentes — modulo de trabajo retirado de la copia publica.

En el proyecto original leia datos personales/del trabajo. En esta copia
publica no hay datos: devuelve valores neutros para que el resto del
programa importe sin errores. Las funciones que dependian de este modulo
quedan inertes (no hacen nada).
"""

import re
import unicodedata


class _Neutro:
    def __call__(self, *a, **k): return _NEUTRO
    def __getattr__(self, n):
        if n.startswith("__"): raise AttributeError(n)
        return _NEUTRO
    def __getitem__(self, k): return _NEUTRO
    def __setitem__(self, k, v): return None
    def __iter__(self): return iter(())
    def __bool__(self): return False
    def __len__(self): return 0
    def __str__(self): return ""
    def __repr__(self): return "<neutro>"
    def __format__(self, spec): return format("", spec)
    def __int__(self): return 0
    def __float__(self): return 0.0
    def __add__(self, o): return ""
    # 26-12: comparaciones neutras (evita "'<' not supported between _Neutro and float").
    def __lt__(self, o): return False
    def __le__(self, o): return False
    def __gt__(self, o): return False
    def __ge__(self, o): return False
    __radd__ = __sub__ = __mul__ = __truediv__ = __mod__ = __add__
    def __enter__(self): return self
    def __exit__(self, *a): return False

_NEUTRO = _Neutro()

def __getattr__(name):
    if name.startswith("__"): raise AttributeError(name)
    return _NEUTRO


def normalizar(t):
    """Normalizacion de texto (minusculas, sin tildes, solo letras/numeros/ñ, espacios simples).
    Es una ayuda PURA (sin datos personales): la usan los reconocedores de voz de correo, Slack y
    calendario (correos_resumen, correos_orden, slack_pendientes, slack_borrador, calendario_consola,
    claudia). En la copia publica el resto del modulo entrega valores neutros, pero esta funcion debe
    funcionar de verdad para que esas frases de voz se reconozcan."""
    t = unicodedata.normalize('NFD', (t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = re.sub(r'[^a-z0-9ñ ]+', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()
