"""Dónde ve el usuario a cada creador: YouTube o Kick (03-12-2026, mejora 9 de
informes\\Ideas y planes\\ideas_uso_real_20261203.md).

Caso real (claudia.log 03-12 02:34 y 16:59): "pon el último video de Farfadox" abría Kick (kick_videos.py lo conoce
como canal de Kick), pero él quería YouTube: tuvo que decir "en YouTube" y elegir el video a mano.
Ahora:
 - Farfadox va por defecto a YouTube (DEFECTO).
 - Si dice "en YouTube" (o, justo después de un video de Kick, "no, en YouTube"), se recuerda YouTube para ese
 creador; si dice "en Kick" pidiendo su último video, se recuerda Kick.
 - Lo recordado queda en memoria\\plataforma_creador.json (archivo_seguro), por slug de Kick / nombre normalizado.
Solo afecta "el último video de X" sin Kick nombrado: el directo y "día N" siguen siendo de Kick.
Prueba: pruebas\\prueba_plataforma_creador.py.
"""
import json
import os
import re
import threading
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
RUTA = os.path.join(BASE, 'memoria', 'plataforma_creador.json')     # las pruebas la cambian a tmp\
DEFECTO = {'farfadox': 'youtube'}
PLATAFORMAS = ('youtube', 'kick')
_LOCK = threading.Lock()


def clave(nombre):
    t = unicodedata.normalize('NFKD', str(nombre or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'[^a-z0-9]+', '', t)


def _cargar():
    try:
        with open(RUTA, encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def plataforma(nombre):
    """'youtube' | 'kick' | None (sin preferencia) para ese creador."""
    k = clave(nombre)
    if not k:
        return None
    p = (_cargar().get('creadores') or {}).get(k)
    if p in PLATAFORMAS:
        return p
    return DEFECTO.get(k)


def recordar(nombre, plat):
    """Guarda la plataforma elegida para el creador. True si cambió algo."""
    k = clave(nombre)
    if not k or plat not in PLATAFORMAS:
        return False
    with _LOCK:
        if plataforma(k) == plat:                   # ya era así (lo guardado o el de siempre): no se escribe nada
            return False
        d = _cargar()
        cre = d.setdefault('creadores', {})
        cre[k] = plat
        try:
            import archivo_seguro
            os.makedirs(os.path.dirname(RUTA), exist_ok=True)
            archivo_seguro.escribir_json(RUTA, d, indent=1)
            return True
        except Exception:
            return False
