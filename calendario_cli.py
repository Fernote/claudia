"""Consulta del calendario de Google (del trabajo) desde la línea de comandos (lo usa Claude).

Uso: la carpeta del proyecto\\venv\\Scripts\\python.exe la carpeta del proyecto\\calendario_cli.py [dia]
 dia: hoy | mañana | pasado mañana | lunes..domingo | AAAA-MM-DD | DD-MM (por defecto: hoy)
 proxima la próxima reunión
 detalle [dia] lista con hora de inicio y fin, y enlace de Meet si hay
Imprime una respuesta corta en español (de madrugada, "mañana" es el día que empieza al despertar).
"""
import sys

import calendario


def main(args):
    if args and args[0].lower() in ('proxima', 'próxima', 'siguiente'):
        return calendario.proxima_hablada()
    if args and args[0].lower() == 'detalle':
        dia = ' '.join(args[1:]) or 'hoy'
        evs = calendario.reuniones(dia)
        if not evs:
            return calendario.resumen_hablado(dia)
        filas = []
        for e in evs:
            hora = 'todo el día' if e['todo_el_dia'] else '%s a %s' % (e['hora_inicio'], e['hora_fin'])
            filas.append('- %s: %s%s' % (hora, e['titulo'], ('  ' + e['meet']) if e.get('meet') else ''))
        return '\n'.join(filas)
    return calendario.resumen_hablado(' '.join(args) or 'hoy')


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    print(main(sys.argv[1:]))
