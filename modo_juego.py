"""Modo juego: ¿hay un juego abierto? (Steam, Riot, Epic/Battle.net en D:\\juegos epic, o los de "juegos_extra_exe").

 juego_abierto(extra=[]) -> 'League of Legends' (nombre del juego) o None

Revisa la lista de procesos con psutil (~50-100 ms; claudia.py lo llama cada 15 s). No mira ventanas ni pantalla.
Lo que hace Claudia en modo juego está en claudia.py (vigilar_modo_juego) y se configura en config.json:
"modo_juego", "modo_juego_sin_rvc", "modo_juego_rvc_pesados" (29-10), "modo_juego_fps", "juegos_extra_exe".
"""
import os
import re

# carpetas donde viven juegos (se compara en minúsculas, con "\")
CARPETAS = [r'\steamapps\common' + '\\', '\\juegos epic\\', '\\epic games\\', '\\riot games\\']
# ejecutables que están en esas carpetas pero NO son el juego (lanzadores, ayudantes, herramientas)
NO_JUEGO = re.compile(r'launcher|client|crash|report|helper|update|service|setup|install|redist|vc_?redist|'
                      r'webhelper|overlay|anticheat|easyanticheat|battleye|vanguard|unins|epicgames|'
                      r'battle\.net|agent|ubisoft|upc\.exe|uplay|code\.exe|vscode|wallpaper|steamworks|'
                      r'riotclient|leagueclient|cefsharp|qtwebengine|python|node\.exe|java', re.I)
# juegos conocidos por su ejecutable (nombre bonito)
CONOCIDOS = {'league of legends.exe': 'League of Legends', 'valorant-win64-shipping.exe': 'VALORANT',
             'fortniteclient-win64-shipping.exe': 'Fortnite', 'overwatch.exe': 'Overwatch',
             'cs2.exe': 'Counter-Strike 2', 'helldivers2.exe': 'Helldivers 2', 'eldenring.exe': 'Elden Ring',
             'hollow_knight.exe': 'Hollow Knight', 'reliccardinal.exe': 'Age of Empires IV',
             # 28-11: el TFT nuevo (C:\Riot Games\Teamfight Tactics) lleva "Client" en el nombre y NO_JUEGO lo
             # descartaba: jugando TFT no entraba el modo juego y Claude seguía a toda máquina (mouse trabado).
             'tftclient-win64-shipping.exe': 'Teamfight Tactics'}


def _nombre(ruta):
    base = os.path.basename(ruta)
    bonito = CONOCIDOS.get(base.lower())
    if bonito:
        return bonito
    partes = ruta.replace('/', '\\').split('\\')
    for i, p in enumerate(partes):                       # carpeta del juego: la que sigue a "common", etc.
        if p.lower() in ('common', 'juegos epic', 'epic games', 'riot games') and i + 1 < len(partes) - 1:
            return partes[i + 1]
    return os.path.splitext(base)[0]


# carpetas que están junto a los juegos pero son programas (VS Code y lanzadores viven en D:\juegos epic)
NO_CARPETA = re.compile(r'\\(microsoft vs code|battle\.net|ubisoft game launcher|riot client|_commonredist|'
                        r'wallpaper_engine|steamworks shared|epic online services|launcher|[\d.]{5,})\\')


def es_juego(ruta, extra=()):
    r = (ruta or '').lower().replace('/', '\\')
    if not r.endswith('.exe'):
        return False
    base = os.path.basename(r)
    if base in CONOCIDOS or base in {e.lower() for e in extra}:
        return True
    if NO_JUEGO.search(base) or NO_CARPETA.search(r):
        return False
    return any(c in r for c in CARPETAS)


def juegos_abiertos(extra=()):
    """29-10: todos los juegos abiertos, sin repetir: [(nombre, exe sin ".exe" en minúsculas), ...]."""
    import psutil
    vistos, lista = set(), []
    for p in psutil.process_iter(['exe', 'name']):
        try:
            ruta = p.info.get('exe') or ''
            nombre = exe = None
            if not ruta and (p.info.get('name') or '').lower() in {e.lower() for e in extra}:
                nombre = os.path.splitext(p.info['name'])[0]
                exe = nombre.lower()
            elif ruta and es_juego(ruta, extra):
                nombre = _nombre(ruta)
                exe = os.path.splitext(os.path.basename(ruta))[0].lower()
            if nombre and nombre.lower() not in vistos:
                vistos.add(nombre.lower())
                lista.append((nombre, exe))
        except Exception:
            continue
    return lista


def es_pesado(nombre, exe, pesados):
    """29-10 ("modo_juego_rvc_pesados"): ¿este juego apaga la voz de Claude real? Compara sin mayúsculas el nombre
 del juego o su ejecutable (con o sin ".exe"). "*" en la lista = todos los juegos (como antes del 29-10)."""
    lista = {str(p).strip().lower() for p in (pesados or []) if str(p).strip()}
    if '*' in lista:
        return True
    lista |= {p[:-4] for p in lista if p.endswith('.exe')}
    return (nombre or '').strip().lower() in lista or (exe or '').strip().lower() in lista


def juego_abierto(extra=()):
    """Nombre del primer juego abierto, o None."""
    import psutil
    for p in psutil.process_iter(['exe', 'name']):
        try:
            ruta = p.info.get('exe') or ''
            if not ruta and (p.info.get('name') or '').lower() in {e.lower() for e in extra}:
                return os.path.splitext(p.info['name'])[0]
            if ruta and es_juego(ruta, extra):
                return _nombre(ruta)
        except Exception:
            continue
    return None
