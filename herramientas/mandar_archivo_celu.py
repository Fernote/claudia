"""Manda archivos al celular del usuario por mensaje directo del bot de Discord (solo Claude Code, 21-11-2026).

Uso: venv\\Scripts\\python.exe herramientas\\mandar_archivo_celu.py "texto" archivo1 [archivo2 ...]
La llave del bot se lee con discord_claude.leer_token() y nunca se imprime. Tope de Discord: ~25 MB por archivo.
"""
import json
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    texto, archivos = argv[0], argv[1:]
    import requests
    import discord_claude
    with open(os.path.join(BASE, 'config.json'), encoding='utf-8') as f:
        dueno = str(json.load(f).get('discord_mi_id') or '').strip()
    if not dueno.isdigit():
        print('Falta discord_mi_id en config.json')
        return 1
    llave = discord_claude.leer_token()
    h = {'Authorization': 'Bot ' + llave}
    try:
        r = requests.post('https://discord.com/api/v10/users/@me/channels', headers=h,
                          json={'recipient_id': dueno}, timeout=20)
        if r.status_code not in (200, 201):
            print('No pude abrir el mensaje directo (HTTP %s)' % r.status_code)
            return 1
        canal = r.json()['id']
        for i, ruta in enumerate(archivos):
            with open(ruta, 'rb') as fa:
                payload = {'content': texto if i == 0 else '', 'allowed_mentions': {'parse': []}}
                r = requests.post('https://discord.com/api/v10/channels/%s/messages' % canal, headers=h,
                                  data={'payload_json': json.dumps(payload)},
                                  files={'files[0]': (os.path.basename(ruta), fa)}, timeout=300)
            print('%s: HTTP %s' % (os.path.basename(ruta), r.status_code))
    finally:
        del llave, h
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
