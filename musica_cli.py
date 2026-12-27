"""Control de YouTube Music desde la línea de comandos (lo usa Claude en modo control total).

Uso: la carpeta del proyecto\\venv\\Scripts\\python.exe la carpeta del proyecto\\musica_cli.py <orden> [texto]
 poner <canción o artista> busca y la pone en la app de YouTube Music (ya sonando)
 poner mi playlist <nombre> pone una playlist del usuario ("poner mis me gusta" = sus me gusta)
 playlists nombres de las playlists del usuario (solo lectura)
 play | pausa | alternar reproducir / pausar / alternar
 siguiente | anterior cambiar de canción
 que_suena título y artista de lo que suena
 volumen <0-100> | subir | bajar
Imprime una frase corta en español con el resultado.
"""
import sys

import musica


def main(args):
    if not args:
        return __doc__
    orden, resto = args[0].lower(), ' '.join(args[1:]).strip()
    if orden in ('poner', 'pon', 'reproduce', 'buscar'):
        return musica.poner(resto, confirmar=False)    # otro proceso: no puede esperar el "sí"
    if orden in ('playlists', 'mis_playlists'):
        return musica.mis_playlists_orden({'tipo': 'listar'})
    if orden in ('play', 'reanudar', 'reproducir'):
        return musica.reanudar()
    if orden in ('pausa', 'pausar'):
        return musica.pausar()
    if orden in ('alternar', 'toggle'):
        return musica.pausar_reanudar()
    if orden == 'siguiente':
        return musica.siguiente()
    if orden == 'anterior':
        return musica.anterior()
    if orden in ('que_suena', 'suena'):
        return musica.que_suena()
    if orden == 'volumen' and resto.isdigit():
        return musica.poner_volumen(int(resto))
    if orden == 'subir':
        return musica.subir_volumen()
    if orden == 'bajar':
        return musica.bajar_volumen()
    return 'Orden desconocida: %s\n%s' % (orden, __doc__)


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    print(main(sys.argv[1:]))
