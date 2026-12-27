"""Datos de tu trabajo (opcional). Vacio de fabrica: completa solo lo que quieras usar."""
EMPRESA_RE = r'(?!x)x'   # expresion que nunca coincide; pon aqui el nombre de tu empresa si quieres


def __getattr__(nombre):
    if nombre.startswith('__'):
        raise AttributeError(nombre)
    return '' if nombre.isupper() else (lambda *a, **k: None)
