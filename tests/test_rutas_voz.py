# -*- coding: utf-8 -*-
"""Rutas de voz: frases tipicas de Claudia -> modulo/destino que las reconoce.

Solo llama a los reconocedores PUROS de cada modulo ("entender" / "interpretar"), que SOLO miran:
no abren ventanas, no tocan el microfono, el audio ni la red, no envian nada. El detector de la
palabra "claudia" y el "apagate" se prueban con las regex de claudia.py (solo se importa; NO se arranca).

Se corre desde la carpeta del proyecto:
    venv\\Scripts\\python.exe -m unittest tests.test_rutas_voz -v
o
    venv\\Scripts\\python.exe tests\\test_rutas_voz.py
"""
import datetime as dt
import os
import sys
import unittest

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE not in sys.path:
    sys.path.insert(0, BASE)

import correos_resumen
import correos_orden
import slack_pendientes
import semana
import agendar
import tareas
import temporizador
import musica
import pc
import ajustes_voz
import acostado_muda
import personajes_paquetes as pp


class RutasVozTest(unittest.TestCase):
    """Cada destino: una frase tipica que DEBE reconocerla y (cuando aplica) una que NO."""

    def test_correo(self):
        self.assertTrue(correos_resumen.entender('¿tengo correos importantes?'))
        self.assertTrue(correos_orden.entender('ordena mis correos'))

    def test_slack(self):
        self.assertTrue(slack_pendientes.entender('¿qué tengo pendiente en Slack?'))
        self.assertFalse(slack_pendientes.entender('¿qué hora es?'))

    def test_calendario(self):
        self.assertEqual(semana.entender_calendario_pc('abre el calendario'), 'abrir')
        self.assertEqual(semana.entender_calendario_pc('cierra el calendario'), 'cerrar')
        self.assertIsNone(semana.entender_calendario_pc('¿qué tengo en el calendario?'))

    def test_agendar(self):
        r = agendar.entender('agéndame una reunión mañana a las 10')
        self.assertIsNotNone(r)
        self.assertEqual(r[0], 'crear')
        self.assertEqual(r[1]['fecha'].hora, (10, 0))

    def test_tareas(self):
        acc = tareas.entender('cierra Discord')
        self.assertEqual(acc[0], 'cerrar')
        self.assertEqual(tareas.entender('¿qué programas tengo abiertos?'), ('listar', None))

    def test_temporizador(self):
        acc = temporizador.entender('pon un temporizador de 5 minutos')
        self.assertEqual(acc[0], 'temporizador')
        self.assertEqual(acc[1]['seg'], 300)
        self.assertEqual(temporizador.entender('avísame en 10 minutos')[1]['seg'], 600)

    def test_musica(self):
        self.assertEqual(musica.pedido_animo('pon algo más tranquilo'), 'tranquila')
        self.assertEqual(musica.pedido_animo('pon algo movido'), 'animada')
        g = musica.pedido_genero('pon música de cumbia')
        self.assertEqual(g['nombre'], 'cumbia')

    def test_control_pc(self):
        self.assertEqual(pc.interpretar('saca una captura'), ('captura', None))
        self.assertEqual(pc.interpretar('bloquea el pc'), ('bloquear', None))
        self.assertEqual(pc.interpretar('usa las dos pantallas'), ('pantallas', 'extender'))
        self.assertEqual(pc.interpretar('abre YouTube'), ('abrir', 'youtube'))

    def test_personalidades(self):
        self.assertEqual(ajustes_voz.entender('ponte tsundere'), ('personalidad', 'tsundere'))
        self.assertEqual(ajustes_voz.entender('modo sensei'), ('personalidad', 'sensei'))
        self.assertEqual(ajustes_voz.entender('vuelve a la normalidad'), ('normal', None))
        self.assertIsNone(ajustes_voz.entender('abre youtube'))

    def test_muda(self):
        cfg = {'acostado_muda_desde': '01:00', 'acostado_muda_hasta': '09:00'}
        p = acostado_muda.plan(cfg, dt.datetime(2026, 12, 26, 2, 0))
        self.assertEqual(p[0], 'ya')                     # dentro del rato: muda al tiro
        estado = {}
        acostado_muda.poner(estado, cfg, dt.datetime(2026, 12, 26, 2, 0))
        self.assertTrue(estado.get('muda'))
        p2 = acostado_muda.plan(cfg, dt.datetime(2026, 12, 26, 23, 30))
        self.assertEqual(p2[0], 'luego')                 # fuera del rato: queda programada

    def test_personajes_paquete(self):
        rx = pp._regex_despierta('miku')
        self.assertIsNotNone(rx)
        self.assertTrue(rx.match('miku'))
        self.assertFalse(rx.match('hoy hace calor'))

    def test_apagate(self):
        import claudia
        import entregas_fuentes as EF
        for f in ('apágate', 'apagate', 'duérmete', 'cierra claudia', 'anda a dormir'):
            self.assertTrue(claudia.CERRAR_CLAUDIA.search(EF.normalizar(f)), f)
        self.assertFalse(claudia.CERRAR_CLAUDIA.search(EF.normalizar('cierra el navegador')))


if __name__ == '__main__':
    unittest.main(verbosity=2)
