# -*- coding: utf-8 -*-
"""Pruebas basicas de los paquetes de personaje (personajes_paquetes.py).

Se corren con:
    python -m unittest discover -s tests -v
o
    python -m pytest tests -q
"""
import json
import os
import shutil
import tempfile
import unittest

import personajes_paquetes as pp


def _pack(base, carpeta, datos, con_reposo=True):
    d = os.path.join(base, 'personajes', carpeta)
    os.makedirs(os.path.join(d, 'chibi'), exist_ok=True)
    if con_reposo:
        with open(os.path.join(d, 'chibi', 'reposo.png'), 'wb') as f:
            f.write(b'\x89PNG\r\n\x1a\n')
    with open(os.path.join(d, 'personaje.json'), 'w', encoding='utf-8') as f:
        json.dump(datos, f, ensure_ascii=False)
    return d


class PaquetesTest(unittest.TestCase):
    def setUp(self):
        self.base = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.base, ignore_errors=True)

    def test_sin_carpeta_no_falla(self):
        paquetes, errores = pp.leer_paquetes(self.base)
        self.assertEqual(paquetes, [])
        self.assertEqual(errores, [])

    def test_lee_un_paquete(self):
        _pack(self.base, 'sakura', {'nombre': 'Sakura', 'despierta': 'sakura',
                                    'personalidad': 'alegre', 'imagenes': 'chibi', 'voz': ''})
        paquetes, errores = pp.leer_paquetes(self.base)
        self.assertEqual(errores, [])
        self.assertEqual(len(paquetes), 1)
        p = paquetes[0]
        self.assertEqual(p['clave'], 'sakura')
        self.assertEqual(p['nombre'], 'Sakura')
        self.assertTrue(os.path.isfile(os.path.join(p['carpeta_chibi'], 'reposo.png')))

    def test_json_invalido_se_reporta(self):
        d = os.path.join(self.base, 'personajes', 'roto')
        os.makedirs(d)
        with open(os.path.join(d, 'personaje.json'), 'w', encoding='utf-8') as f:
            f.write('{ esto no es json }')
        paquetes, errores = pp.leer_paquetes(self.base)
        self.assertEqual(paquetes, [])
        self.assertEqual(len(errores), 1)

    def test_voz_vacia_usa_la_de_claudia(self):
        _pack(self.base, 'sakura', {'nombre': 'Sakura', 'despierta': 'sakura',
                                    'personalidad': 'alegre', 'voz': ''})
        P = {}
        pp.aplicar(P, {}, {'voz_idioma': 'ja'}, self.base)
        self.assertIn('sakura', P)
        self.assertIsNone(P['sakura']['voz'])          # None = voz normal de Claudia
        self.assertFalse(P['sakura']['personalidades'])  # caracter fijo

    def test_no_pisa_el_personaje_de_serie(self):
        _pack(self.base, 'claude', {'nombre': 'Intruso', 'despierta': 'x', 'personalidad': 'y'})
        P = {'claude': {'nombre': 'Claudia'}}
        pp.aplicar(P, {}, {}, self.base)
        self.assertEqual(P['claude']['nombre'], 'Claudia')

    def test_respeta_borrador(self):
        _pack(self.base, 'sakura', {'nombre': 'Sakura', 'despierta': 'sakura', 'personalidad': 'a'})
        P = {}
        pp.aplicar(P, {}, {'personajes_borrador': ['sakura']}, self.base)
        self.assertNotIn('sakura', P)

    def test_despierta_por_nombre(self):
        _pack(self.base, 'sakura', {'nombre': 'Sakura', 'despierta': 'sakura', 'personalidad': 'a'})
        P, N = {}, {}
        pp.aplicar(P, N, {}, self.base)
        self.assertIn('sakura', N)
        self.assertTrue(N['sakura'].match('Sakura'))
        self.assertTrue(N['sakura'].match('sakura'))

    def test_ejemplo_no_es_personaje(self):
        # la carpeta 'ejemplo' del repo es plantilla y no debe cargarse como personaje
        _pack(self.base, 'ejemplo', {'nombre': 'Ejemplo', 'despierta': 'e', 'personalidad': 'a'})
        paquetes, _ = pp.leer_paquetes(self.base)
        self.assertEqual(paquetes, [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
