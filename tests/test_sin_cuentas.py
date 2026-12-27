# -*- coding: utf-8 -*-
"""Sin cuentas conectadas: Google / Gmail / Slack deben responder con un estado CLARO y NO lanzar errores.

- calendario.estado_google() responde 'conectado' / 'sin_token' / 'sin_credenciales' sin reventar (mensaje claro).
- El programa completo (claudia.py) IMPORTA sin lanzar aunque falten modulos o cuentas (solo avisa por consola).
- Los reconocedores de correo y Slack responden True/False sin lanzar aunque no haya conector.

No se abre el navegador ni se lee ningun archivo de cuentas.

    venv\\Scripts\\python.exe -m unittest tests.test_sin_cuentas -v
"""
import os
import sys
import unittest

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE not in sys.path:
    sys.path.insert(0, BASE)


class SinCuentasTest(unittest.TestCase):

    def test_calendario_estado_claro(self):
        import calendario
        estado = calendario.estado_google()          # no debe lanzar
        self.assertIn(estado, ('conectado', 'sin_token', 'sin_credenciales'))

    def test_claudia_importa_sin_cuentas(self):
        # Importar NO arranca el programa (no llama a principal()); solo debe cargar sin excepciones.
        import claudia
        self.assertTrue(hasattr(claudia, 'CERRAR_CLAUDIA'))
        self.assertTrue(hasattr(claudia, 'NOMBRES'))

    def test_reconocedores_correo_slack_sin_lanzar(self):
        import correos_resumen
        import slack_pendientes
        self.assertIsInstance(correos_resumen.entender('¿tengo correos importantes?'), bool)
        self.assertIsInstance(slack_pendientes.entender('¿qué tengo pendiente en Slack?'), bool)


if __name__ == '__main__':
    unittest.main(verbosity=2)
