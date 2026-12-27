"""Registra (o quita) el host de mensajería nativa de Claudia para Brave, SOLO para el usuario actual (HKCU).

 venv\\Scripts\\python.exe brave_claudia\\instalar_host.py registra (crea com.claudia.asistente.json y las claves)
 venv\\Scripts\\python.exe brave_claudia\\instalar_host.py --quitar lo quita del registro
 venv\\Scripts\\python.exe brave_claudia\\instalar_host.py --estado muestra cómo está

Brave (probado el 24-10-2026, versión 156) busca los hosts en la clave de Chrome
(HKCU\\Software\\Google\\Chrome\\NativeMessagingHosts); por si cambia, se registra también en la de Brave. Solo la
extensión con el ID de allowed_origins puede abrirlo (Chrome no tiene esa extensión). No toca HKLM ni los ajustes
de Brave. La extensión (esta carpeta) la carga el usuario a mano en brave://extensions (LEEME.txt, "BRAVE MODO
DESARROLLADOR"). Respaldo del registro de antes: respaldos\\registro_*_antes_brave_dev_20261024.reg
"""
import json
import os
import sys
import winreg

AQUI = os.path.dirname(os.path.abspath(__file__))
NOMBRE = 'com.claudia.asistente'
ID_EXTENSION = 'cbfdgbinejbpodbkncajenkanjjjlodo'
LLAVES = ['Software\\Google\\Chrome\\NativeMessagingHosts\\' + NOMBRE,
          'Software\\BraveSoftware\\Brave-Browser\\NativeMessagingHosts\\' + NOMBRE]
MANIFIESTO = os.path.join(AQUI, NOMBRE + '.json')


def registrar():
    datos = {'name': NOMBRE, 'description': 'Puente de Claudia/Claudia con su extension privada de Brave',
             'path': os.path.join(AQUI, 'claude_host.bat'), 'type': 'stdio',
             'allowed_origins': ['chrome-extension://%s/' % ID_EXTENSION]}
    with open(MANIFIESTO, 'w', encoding='utf-8') as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)
    for llave in LLAVES:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, llave) as k:
            winreg.SetValueEx(k, '', 0, winreg.REG_SZ, MANIFIESTO)
    return 'Registrado en HKCU (%s) -> %s' % (', '.join(LLAVES), MANIFIESTO)


def quitar():
    salida = []
    for llave in LLAVES:
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, llave)
            salida.append('quitado: ' + llave)
        except FileNotFoundError:
            salida.append('no estaba: ' + llave)
    return '; '.join(salida)


def estado():
    salida = []
    for llave in LLAVES:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, llave) as k:
                valor = winreg.QueryValueEx(k, '')[0]
            salida.append('%s -> %s (%s)' % (llave, valor, 'existe' if os.path.exists(valor) else 'NO EXISTE'))
        except FileNotFoundError:
            salida.append('%s: no registrado' % llave)
    return '\n'.join(salida)


if __name__ == '__main__':
    arg = sys.argv[1] if len(sys.argv) > 1 else ''
    print(quitar() if arg == '--quitar' else estado() if arg == '--estado' else registrar())
