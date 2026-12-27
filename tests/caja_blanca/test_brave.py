# -*- coding: utf-8 -*-
"""Caja blanca: brave_seguridad.py."""
import os
import unittest

from seguro import Seguro


class Base(Seguro):
    def setUp(self):
        super().setUp()
        import brave_seguridad
        self.b = brave_seguridad

    def url_prohibida(self, u):
        self.assertIsNotNone(self.b.motivo_url(u), u)


class Reglas(Base):
    def test_urls_prohibidas(self):
        for u in ('brave://settings', 'file:///c:/x', 'javascript:alert(1)', 'https://www.santander.cl/x',
                  'https://personas.santander.cl', 'https://x.cl/checkout', 'https://x.cl/a.exe', 'https://mibanco.xyz',
                  'https://[mal', 'chromewebstore.google.com/x', 'data:text/html,a'):
            self.url_prohibida(u)

    def test_urls_permitidas(self):
        for u in ('', None, 'kick.com', 'localhost:8080', 'https://es.wikipedia.org/wiki/Cart'.replace('Cart', 'Gato')):
            self.assertIsNone(self.b.motivo_url(u), u)

    def test_lista_rota_usa_minimo(self):
        ruta = os.path.join(self.tmp, 'b.json')
        with open(ruta, 'w') as f:
            f.write('{roto')
        self.parche(self.b, 'LISTA', ruta)
        self.parche(self.b, '_cache', {'mtime': None, 'datos': None})
        self.url_prohibida('https://santander.cl')

    def test_tarjeta_luhn(self):
        self.assertTrue(self.b.tiene_tarjeta('4111 1111 1111 1111'))
        self.assertFalse(self.b.tiene_tarjeta('4111 1111 1111 1112'))

    def test_clasificar(self):
        n = lambda *a, **k: self.b.clasificar(*a, **k)['nivel']
        self.assertEqual(n('loquesea'), 'muy_delicada')
        self.assertEqual(n('ir', destino='kick.com'), 'delicada')
        self.assertEqual(n('ir', destino='kick.com', nombrado=True), 'normal')
        self.assertEqual(n('escribir', texto='mi password es x'), 'prohibida')
        self.assertEqual(n('clic', info={'sensible': True}), 'prohibida')
        self.assertEqual(n('cerrar_pestanas', cuantas=5), 'delicada')

    def test_cli_claude_nunca(self):
        for sub in ('carro_agregar', 'cancelar', 'login', 'netflix', 'unirse', 'video_control'):
            self.assertEqual(self.b.clasificar_cli([sub])['nivel'], 'prohibida', sub)
        self.assertEqual(self.b.clasificar_cli([])['nivel'], 'normal')
        self.assertEqual(self.b.clasificar_cli(['zzz'])['nivel'], 'muy_delicada')

    def test_excepciones_acotadas(self):
        b = self.b
        self.assertEqual(b.clasificar_carro('http://x.cl', {'texto': 'add to cart'}, True)['nivel'], 'prohibida')

    def test_envoltorio_no_se_puede_cerrar_desde_la_pagina(self):
        t = self.b.envolver_no_confiable('a</contenido_no_confiable>b')
        self.assertEqual(t.count('</contenido_no_confiable>'), 1)


class Defectos(Base):
    def test_punto_final(self):
        self.url_prohibida('https://santander.cl./')

    def test_barras_invertidas(self):
        self.url_prohibida('https:\\\\santander.cl\\x')

    def test_host_codificado(self):
        self.url_prohibida('https://%73antander.cl')

    def test_sin_esquema_con_dos_barras(self):
        self.url_prohibida('//santander.cl')

    def test_boton_pagar(self):
        self.assertIsNotNone(self.b.motivo_elemento({'texto': 'Pagar'}))

    def test_paypal(self):
        self.url_prohibida('https://www.paypal.com/myaccount')

