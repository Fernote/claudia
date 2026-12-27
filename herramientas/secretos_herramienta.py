"""Herramienta de las llaves cifradas de Claudia (25-11, secretos.py). SOLO para el usuario o Claude Code con él;
Claude-Claude no puede usarla (el guardia prohíbe "secretos"). Nunca muestra el contenido de una llave: solo
nombres, "ok" y largos.

Uso (desde la carpeta del proyecto):
 venv\\Scripts\\python.exe herramientas\\secretos_herramienta.py estado cuáles están cifradas / en claro
 venv\\Scripts\\python.exe herramientas\\secretos_herramienta.py revisar cada módulo lee SU llave (ok/largo)
 venv\\Scripts\\python.exe herramientas\\secretos_herramienta.py simular antes de migrar: cifra una COPIA de
 cada llave en tmp\\secretos_simulacion, cada módulo la lee desde ahí, y se borra (las reales no se tocan)
 venv\\Scripts\\python.exe herramientas\\secretos_herramienta.py deshacer [nombre ...] volver a dejarlas en claro
 venv\\Scripts\\python.exe herramientas\\secretos_herramienta.py volver [nombre ...] volver a cifrarlas
Tras deshacer o volver: reiniciar Claudia.
"""
import importlib.util
import os
import shutil
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
sys.dont_write_bytecode = True          # nada de __pycache__ (sobre todo en brave_claude\)
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass
import secretos as S  # noqa: E402

SCOPES = ['https://www.googleapis.com/auth/calendar.readonly']


def _host():
    spec = importlib.util.spec_from_file_location('claude_host_rev', os.path.join(BASE, 'brave_claude', 'claude_host.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def revisar_uno(nombre, ruta):
    """(ok, detalle) leyendo con el MISMO código que usa cada módulo. Nunca devuelve el contenido."""
    if not S.existe(ruta):
        return None, 'no existe'
    b = S.leer_bytes(ruta)
    largo = len(b)
    if nombre == 'guardia_clave.bin':
        import guardia
        viejo, guardia.CLAVE = guardia.CLAVE, ruta
        try:
            k = guardia._clave_secreta()
        finally:
            guardia.CLAVE = viejo
        return k == b and len(k) >= 32, 'guardia.py lee %d bytes' % len(k)
    if nombre == 'brave_clave.bin':
        import brave_ext
        h = _host()
        v1, brave_ext.CLAVE = brave_ext.CLAVE, ruta
        h.CLAVE = ruta
        try:
            k1, k2 = brave_ext.clave(), h.clave()
        finally:
            brave_ext.CLAVE = v1
        return k1 == k2 == b and len(k1) >= 32, 'brave_ext y el host de Brave leen la misma (%d bytes)' % len(k1)
    if nombre == 'token_google.json':
        import calendario
        c = calendario._leer_creds(ruta, calendario.SCOPES_GOOGLE)
        return bool(c.refresh_token), 'calendario.py arma la credencial (refresh_token: %s)' % (
            'sí' if c.refresh_token else 'no')
    if nombre == 'token_google_escritura.json':
        from google.oauth2.credentials import Credentials
        import agendar
        c = Credentials.from_authorized_user_info(S.leer_json(ruta), agendar.SCOPES_ESCRITURA)
        return bool(c.refresh_token), 'agendar.py arma la credencial'
    if nombre == 'token_google_mensajes.json':
        import encargos_fuentes as EF
        v, EF.TOKEN_MENSAJES = EF.TOKEN_MENSAJES, ruta
        try:
            c = EF._leer_creds_mensajes()
            n = len(EF.scopes_token())
        finally:
            EF.TOKEN_MENSAJES = v
        return bool(c.refresh_token) and n > 0, 'encargos_fuentes.py arma la credencial (%d permisos)' % n
    if nombre == 'credenciales_google.json':
        import calendario
        v, calendario.CRED_GOOGLE = calendario.CRED_GOOGLE, ruta
        try:
            f = calendario._flujo_google(SCOPES)
        finally:
            calendario.CRED_GOOGLE = v
        return bool(f.client_config.get('client_id')), 'el flujo de Google se arma (%d bytes)' % largo
    if nombre == 'discord_bot.txt':
        import discord_claude
        t = discord_claude.leer_token(ruta)
        return bool(t), 'discord_claude.py lee una llave de %d caracteres' % len(t)
    if nombre == 'celular_dispositivos.json':
        import celular_servidor
        n = len(celular_servidor.Dispositivos(ruta).lista())
        return n > 0, 'celular_servidor.py ve %d celular(es)' % n
    if nombre == 'chat_tdr.txt':
        import encargos_fuentes as EF
        v, EF.TOKEN_CHAT = EF.TOKEN_CHAT, ruta
        try:
            t = EF.leer_token_chat()
        finally:
            EF.TOKEN_CHAT = v
        return bool(t), 'encargos_fuentes.py lee un token de %d caracteres' % len(t)
    if nombre == 'luces_tuya.json':
        import luces_pieza
        d = luces_pieza.leer_claves(ruta)
        return bool(d.get('local_key')), 'luces_pieza.py lee %d campos' % len(d)
    return largo > 0, 'se lee (%d bytes)' % largo


def revisar(rutas=None):
    fallas = 0
    for r in (rutas or S.rutas_reales()):
        nombre = os.path.basename(r)
        try:
            ok, det = revisar_uno(nombre, r)
        except Exception as e:      # noqa: BLE001
            ok, det = False, 'ERROR %s' % type(e).__name__
        if ok is None:
            continue
        estado = 'cifrada' if S.cifrado(r) and not os.path.isfile(r) else ('en claro' if not S.cifrado(r) else
                                                                         'claro+cifrada')
        print('  %-5s %-28s [%s] %s' % ('OK' if ok else 'FALLA', nombre, estado, det))
        fallas += 0 if ok else 1
    return fallas


def simular():
    """Cifra una COPIA de cada llave real (solo el cifrado va al disco, en tmp\\secretos_simulacion) y comprueba que
 cada módulo la lee igual. Las reales no se tocan."""
    d = os.path.join(BASE, 'tmp', 'secretos_simulacion')
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    rutas = []
    try:
        for r in S.rutas_reales():
            if not os.path.isfile(r):
                continue
            datos = open(r, 'rb').read()
            p = os.path.join(d, os.path.basename(r))
            with open(p + S.SUFIJO, 'wb') as f:
                f.write(S.cifrar(datos, p))
            assert not os.path.isfile(p)
            assert S.leer_bytes(p) == datos, 'no descifra igual: %s' % os.path.basename(r)
            rutas.append(p)
        print('Simulación: %d llaves cifradas en una copia; cada módulo lee la suya:' % len(rutas))
        return revisar(rutas)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main(a):
    orden = a[0] if a else 'estado'
    if orden == 'estado':
        for n, e, t in S.estado():
            print('  %-30s %-14s %d bytes' % (n, e, t))
        print('  Marca de migración activa: %s' % ('sí' if S.activo() else 'no'))
        return 0
    if orden == 'revisar':
        return 1 if revisar() else 0
    if orden == 'simular':
        return 1 if simular() else 0
    if orden == 'deshacer':
        for n, e in S.deshacer(a[1:] or None):
            print('  %-30s %s' % (n, e))
        print('Listo. Reinicia Claudia. (Para volver a cifrarlas: ... secretos_herramienta.py volver)')
        return 0
    if orden == 'volver':
        for n, e, t in S.volver_a_cifrar(a[1:] or None):
            print('  %-30s %s' % (n, e))
        print('Listo. Reinicia Claudia.')
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
