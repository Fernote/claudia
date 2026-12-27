# -*- coding: utf-8 -*-
"""Caja blanca: personajes_paquetes.py y primer_arranque.py."""
import io
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

from seguro import Seguro


def escribir(ruta, texto, enc='utf-8'):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, 'w', encoding=enc) as f:
        f.write(texto)


class Paquetes(Seguro):
    def setUp(self):
        super().setUp()
        import personajes_paquetes
        self.p = personajes_paquetes

    def paq(self, nombre, texto):
        escribir(os.path.join(self.tmp, 'personajes', nombre, 'personaje.json'), texto)

    def test_rotos(self):
        self.assertEqual(self.p.leer_paquetes(self.tmp), ([], []))
        os.makedirs(os.path.join(self.tmp, 'personajes', 'vacio'))
        for i, t in enumerate(('{roto', '[]', '"x"', '', '[' * 100000)):
            self.paq('m%d' % i, t)
        self.paq('ejemplo', '{roto')
        paq, err = self.p.leer_paquetes(self.tmp)
        self.assertEqual((paq, len(err)), ([], 6))

    def test_reservados_borrador_y_slug(self):
        self.paq('a', json.dumps({'clave': 'Claude'}))
        self.paq('b', json.dumps({'clave': '../../Ñandú', 'despierta': 'Ñandú'}))
        self.paq('c', json.dumps({'clave': '***'}))
        self.paq('d', '{}')
        P, N = {}, {}
        r = self.p.aplicar(P, N, {'personajes_borrador': ['D']}, self.tmp)
        self.assertEqual(r, ['nandu'])
        self.assertTrue(N['nandu'].match('ñandu'))

    def enlazar(self, carpeta, imagenes):
        """Devuelve el comando mklink que se habría ejecutado (no se ejecuta)."""
        self.paq(carpeta, json.dumps({'clave': 'z', 'imagenes': imagenes}))
        llamadas = []
        self.parche(subprocess, 'run', lambda a, **k: llamadas.append(a))
        self.p.aplicar({}, None, {}, self.tmp)
        return llamadas

    def test_sin_imagenes_no_enlaza(self):
        self.assertEqual(self.enlazar('a', 'chibi'), [])

    def test_imagenes_fuera_de_su_carpeta(self):
        fuera = os.path.join(self.tmp, 'privado')
        escribir(os.path.join(fuera, 'foto.png'), 'x')
        self.assertEqual(self.enlazar('a', fuera), [])

    def test_nombre_con_ampersand_llega_a_cmd(self):
        """cmd /c interpreta & si la ruta no lleva comillas: un paquete ajeno podría ejecutar órdenes."""
        escribir(os.path.join(self.tmp, 'personajes', 'a', 'x&hostname', 'r.png'), 'x')
        for a in self.enlazar('a', 'x&hostname'):
            linea = subprocess.list2cmdline(a)
            self.assertNotIn('&', ''.join(linea.split('"')[0::2]), linea)

    def test_borrador_no_lista(self):
        self.paq('a', '{}')
        self.p.aplicar({}, None, {'personajes_borrador': 5}, self.tmp)


class Arranque(Seguro):
    def setUp(self):
        super().setUp()
        import primer_arranque
        self.a = primer_arranque
        self.cfg = os.path.join(self.tmp, 'config.json')
        self.ej = os.path.join(self.tmp, 'config.ejemplo.json')
        self.parche(primer_arranque, 'CONFIG', self.cfg)
        self.parche(primer_arranque, 'EJEMPLO', self.ej)
        self.parche(sys, 'stdout', io.StringIO())

    def correr(self, respuestas, pin=''):
        it = iter(respuestas)
        with mock.patch('builtins.input', lambda *a: next(it, '')), mock.patch.object(self.a, '_pin', lambda t: pin):
            self.a.configurar()
        with open(self.cfg, encoding='utf-8') as f:
            return json.load(f)

    def test_necesita(self):
        self.assertTrue(self.a.necesita())
        for t, r in (('{roto', True), ('[]', True), ('{}', True), ('{"primer_arranque_hecho":true}', False)):
            escribir(self.cfg, t)
            self.assertEqual(self.a.necesita(), r, t)
            if not r:
                self.assertEqual(self.a.main(['--si-falta']), 0)

    def test_defectos_y_opciones(self):
        c = self.correr([])
        self.assertEqual((c['idioma_interfaz'], c['motor_claude'], c['voz_idioma'], c['pais'], c['texto_idiomas']),
                         ('en', 'claude', 'ja', 'CL', 'es+en'))
        c = self.correr(['2', '2', 'm', '2', 'xx,yy', 'argentina', '  HOLA '])
        self.assertEqual((c['idioma_interfaz'], c['motor_claude'], c['voz_idioma'], c['pais'], c['texto_idiomas'],
                          c['palabra_activacion']), ('es', 'opencode', 'es', 'AR', 'es+en', 'hola'))

    def test_fin_de_entrada(self):
        with mock.patch('builtins.input', side_effect=EOFError):
            self.assertEqual(self.a._preguntar('?', 'd'), 'd')

    def test_pin_corto_no_cambia_nada(self):
        import clave_celular
        self.parche(clave_celular, 'RUTA', os.path.join(self.tmp, 'k.bin'))
        self.assertNotIn('control_remoto_sin_clave', self.correr([], pin='123'))
        self.assertFalse(os.path.exists(clave_celular.RUTA))

    def test_config_con_bom_no_se_pierde(self):
        """El Bloc de notas guarda con BOM: se toma por roto y se pisa con los valores de ejemplo."""
        escribir(self.cfg, '{"mi_ajuste": 1, "primer_arranque_hecho": true}', 'utf-8-sig')
        self.assertFalse(self.a.necesita())

    def test_config_roto_no_se_pisa_sin_copia(self):
        escribir(self.cfg, '{"mi_ajuste": 1,}')
        self.correr([])
        self.assertTrue([n for n in os.listdir(self.tmp) if n != 'config.json'], 'sin copia de respaldo')

    def test_config_que_es_lista(self):
        escribir(self.cfg, '[]')
        self.correr([])
