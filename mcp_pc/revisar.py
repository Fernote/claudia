"""Ayudante del servidor MCP "claude_pc" (29-11, borrador): le pregunta al guardia de Claudia por UNA llamada.

Lo corre mcp_pc\\nucleo.py con el Python de Claudia (venv\\): venv\\Scripts\\python.exe -B mcp_pc\\revisar.py
stdin: {"tool_name": "...", "tool_input": {...}, "cwd": "..."} (lo mismo que recibe el hook PreToolUse)
stdout: una línea JSON {"decision": null|"allow"|"deny", "razon", "nivel", "descripcion", "pregunta", "motivo"}

Usa guardia.evaluar() tal cual (no copia reglas): mismo guardia.log, mismos pendientes y permisos firmados de un uso en
tmp\\permisos. Solo cambia la columna "herramienta" del registro a "mcp:<herramienta>" para saber que vino por aquí.
Como guardia_puerta.py: no usa código ya compilado (__pycache__) y, si algo falla, responde "deny".
"""
import json
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _salir(d):
    try:
        sys.stdout.reconfigure(encoding='utf-8')      # nucleo.py lo lee como UTF-8 (si no, Windows usa cp1252)
    except Exception:
        pass
    sys.stdout.write(json.dumps(d, ensure_ascii=False) + '\n')
    sys.stdout.flush()


def main():
    sys.dont_write_bytecode = True
    sys.pycache_prefix = os.path.join(BASE, 'tmp', 'permisos', 'sin_pyc_puerta')
    if BASE not in sys.path:
        sys.path.insert(0, BASE)
    try:
        sys.stdin.reconfigure(encoding='utf-8')
        datos = json.loads(sys.stdin.read() or 'null')
        if not isinstance(datos, dict) or not str(datos.get('tool_name') or '').strip():
            raise ValueError('llamada ilegible')
    except Exception as ex:          # noqa: BLE001
        _salir({'decision': 'deny', 'nivel': 'prohibida', 'motivo': 'llamada ilegible (%s)' % type(ex).__name__,
                'razon': 'El guardia de Claude no pudo leer esta llamada, así que la niega por seguridad.'})
        return 0
    try:
        import guardia
        original = guardia.registrar

        def registrar(decision, nivel, herramienta, resumen, motivo=''):
            return original(decision, nivel, 'mcp:' + str(herramienta or ''), resumen, motivo)

        guardia.registrar = registrar
        decision, razon, c = guardia.evaluar(datos)
    except BaseException as ex:      # noqa: B902
        _salir({'decision': 'deny', 'nivel': 'prohibida', 'motivo': 'guardia.py falló: %s' % type(ex).__name__,
                'razon': 'GUARDIA DE CLAUDIA: el guardia no pudo revisar esta llamada (%s), así que la niega por '
                         'seguridad. Dile al usuario que el guardia tiene un problema.' % type(ex).__name__})
        return 0
    c = c or {}
    _salir({'decision': decision, 'razon': razon, 'nivel': c.get('nivel') or ('normal' if not decision else None),
            'descripcion': c.get('descripcion'), 'pregunta': c.get('pregunta'), 'motivo': c.get('motivo')})
    return 0


if __name__ == '__main__':
    sys.exit(main())
