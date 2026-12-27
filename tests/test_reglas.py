# -*- coding: utf-8 -*-
"""Pruebas basicas de la copia publica: archivos/documentacion que deben existir
y reglas del .gitignore. No necesita dependencias pesadas."""
import os
import re
import unittest

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class DocumentacionTest(unittest.TestCase):
    def test_archivos_principales(self):
        for nombre in ('README.md', 'README.es.md', 'CONFIGURE.md', 'CONFIGURAR.md',
                       'CREDITS.md', 'PRIVACY.md', 'CHARACTERS.md', 'IMAGE_LICENSE.md',
                       '.gitignore', 'requirements.txt', 'config.ejemplo.json'):
            self.assertTrue(os.path.isfile(os.path.join(BASE, nombre)), 'falta ' + nombre)

    def test_donar_en_readme(self):
        with open(os.path.join(BASE, 'README.md'), encoding='utf-8') as f:
            self.assertIn('https://paypal.me/ProyectoClaudia', f.read())

    def test_creditos_menciona_gpl(self):
        with open(os.path.join(BASE, 'CREDITS.md'), encoding='utf-8') as f:
            t = f.read()
        self.assertIn('GPL-3.0', t)

    def test_personajes_tiene_leeme_y_md(self):
        self.assertTrue(os.path.isfile(os.path.join(BASE, 'personajes', 'LEEME.txt')))
        self.assertTrue(os.path.isfile(os.path.join(BASE, 'CHARACTERS.md')))


class GitignoreTest(unittest.TestCase):
    def _reglas(self):
        with open(os.path.join(BASE, '.gitignore'), encoding='utf-8') as f:
            return [l.strip() for l in f if l.strip() and not l.strip().startswith('#')]

    def test_ignora_lo_personal(self):
        reglas = set(self._reglas())
        for esperado in ('config.json', 'estado.json', 'claves/', 'salida/', 'obra/',
                         'respaldos/', 'pruebas/', '.deepseek_respuestas/', 'personajes/*'):
            self.assertIn(esperado, reglas, 'no ignora ' + esperado)

    def test_deja_pasar_leeme_de_personajes(self):
        self.assertIn('!personajes/LEEME.txt', self._reglas())


if __name__ == '__main__':
    unittest.main(verbosity=2)
