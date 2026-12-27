# -*- coding: utf-8 -*-
"""Caja blanca: guardia.py y guardia_puerta.py. Las pruebas expectedFailure son DEFECTOS reales."""
import io
import json
import os
import sys
import time
import types
import unittest
from unittest import mock

from seguro import BASE, Guardia, Seguro


class Hook(Guardia):
    def hook(self, texto):
        entrada, salida = io.StringIO(texto), io.StringIO()
        with mock.patch.object(sys, 'stdin', entrada), mock.patch.object(sys, 'stdout', salida):
            codigo = self.g.main_hook()
        return codigo, salida.getvalue()

    def test_mensaje_ilegible_o_sin_herramienta_se_niega(self):
        for texto in ('', 'no json', '[]', '5', 'null', '{}', '{"tool_name": ""}', '{"tool_name": "  "}',
                      '{"tool_name": 7}'):
            with self.subTest(texto=texto):
                codigo, salida = self.hook(texto)
                self.assertEqual(codigo, 0)
                self.assertEqual(json.loads(salida)['hookSpecificOutput']['permissionDecision'], 'deny')

    def test_lectura_normal_pasa_sin_salida(self):
        self.assertEqual(self.hook(json.dumps({'tool_name': 'WebSearch', 'tool_input': {'query': 'clima'}})), (0, ''))

    def test_si_clasificar_falla_se_niega(self):
        self.parche(self.g, 'clasificar', mock.Mock(side_effect=RuntimeError))
        d, _, c = self.g.evaluar({'tool_name': 'Bash', 'tool_input': {'command': 'dir'}})
        self.assertEqual((d, c['nivel']), ('deny', 'muy_delicada'))


class Clasificar(Guardia):
    def test_prohibidas(self):
        for h, e in (('Write', {'file_path': os.path.join(BASE, 'guardia.py'), 'content': 'x'}),
                     ('Write', {'file_path': r'C:\Windows\System32\x.dll', 'content': 'x'}),
                     ('Edit', {'file_path': r'C:\x\a.txt', 'new_string': 'permisos_total'}),
                     ('MultiEdit', {'file_path': r'C:\x\a.txt', 'edits': [{'new_string': 'guardia.py'}]}),
                     ('Write', {'file_path': os.path.join(BASE, 'config.json'), 'content': '{}'}),
                     ('Read', {'file_path': os.path.join(BASE, 'guardia_clave.bin')}),
                     ('SendMessage', {'message': 'x'}), ('ListAgents', {}), ('mcp__claude__x', {}),
                     ('Monitor', {'command': 'reg add HKLM\\Software\\x'})):
            with self.subTest(h=h, e=e):
                self.assertEqual(self.nivel(h, e), 'prohibida')

    def test_consola(self):
        casos = {'shutdown /s /t 0': 'muy_delicada', 'Restart-Computer': 'muy_delicada', 'logoff': 'muy_delicada',
                 'shutdown /a': 'normal', 'Remove-Item x.txt': 'papelera', 'rm -rf x': 'papelera',
                 'python -c "import os; os.remove(\'x\')"': 'papelera', 'winget uninstall Spotify': 'muy_delicada',
                 'pip install x': 'delicada', 'scp a.txt u@h:/tmp': 'delicada', 'dir': 'normal', '': 'normal',
                 'echo hola; shutdown /r': 'muy_delicada', 'git push': 'prohibida'}
        for orden, nivel in casos.items():
            with self.subTest(orden=orden):
                self.assertEqual(self.shell(orden), nivel)

    def test_config_json_no_se_cambia_por_consola(self):
        self.assertEqual(self.shell("sed -i 's/bypass/auto/' config.json"), 'prohibida')

    def test_config_ilegible_edit_se_niega(self):
        self.parche(self.g, 'BASE', self.tmp)
        self.assertTrue(self.g._edita_linea_permisos(os.path.join(self.tmp, 'config.json'), {'old_string': 'a'}))

    def test_edit_de_la_linea_permisos_total(self):
        ruta = os.path.join(self.tmp, 'config.json')
        with open(ruta, 'w', encoding='utf-8') as f:
            f.write('{\n "permisos_total": "bypass",\n "x": 1\n}')
        self.assertTrue(self.g._edita_linea_permisos(ruta, {'old_string': '"bypass"'}))
        self.assertFalse(self.g._edita_linea_permisos(ruta, {'edits': [{'old_string': '"x": 1'}, None]}))

    def test_celular_mas_estricto(self):
        self.parche(self.g, 'huella_celular_activa', lambda: False)
        c = self.g._r('muy_delicada', 'algo', 'x|y')
        self.assertEqual(self.g.mas_estricto_celular(c)['nivel'], 'prohibida')
        self.parche(self.g, 'huella_celular_activa', lambda: True)
        self.assertTrue(self.g.mas_estricto_celular(c)['huella'])
        eq = self.g.accion_equipo('apagar')
        self.assertEqual(self.g.mas_estricto_celular(eq)['nivel'], 'prohibida')

    def test_huella_con_config_rota_es_falso(self):
        self.parche(self.g, 'BASE', self.tmp)
        self.assertFalse(self.g.huella_celular_activa())


class Permisos(Guardia):
    def pend(self, h='h1', clave='c', nivel='delicada'):
        return {'hash': h, 'clave': clave, 'nivel': nivel, 'descripcion': 'x'}

    def test_un_solo_uso_y_pasos(self):
        self.g.crear_permiso(self.pend(nivel='muy_delicada'), 1)
        self.assertFalse(self.g.consumir_permiso('h1', 'c', 'muy_delicada'))
        self.g.crear_permiso(self.pend(), 1)
        self.assertTrue(self.g.consumir_permiso('h1', 'c', 'delicada'))
        self.assertFalse(self.g.consumir_permiso('h1', 'c', 'delicada'))

    def test_vencido_firma_mala_y_json_roto(self):
        d = self.g.crear_permiso(self.pend(), 1)
        ruta = os.path.join(self.g.PERMISOS, 'h1.json')
        for cambio in ({'firma': 'mala'}, {'pasos': 2}, {'expira': time.time() - 1}):
            self.g._escribir_json(ruta, dict(d, **cambio))
            self.assertFalse(self.g.consumir_permiso('h1', 'c', 'delicada'), cambio)
        with open(ruta, 'w') as f:
            f.write('{roto')
        self.assertFalse(self.g.consumir_permiso('h1', 'c', 'delicada'))

    def test_hash_ignora_descripcion_y_espacios(self):
        a = self.g.hash_llamada('Bash', {'command': 'dir   x', 'description': 'a'})
        self.assertEqual(a, self.g.hash_llamada('PowerShell', {'command': 'DIR x'}))


class Confirmacion(Guardia):
    def test_respuestas(self):
        casos = [('sí', 1, 'si'), ('no', 1, 'no'), ('sí pero no', 1, None), ('', 1, 'otra'), ('confirmo', 2, 'confirmo'),
                 ('no confirmo', 2, 'no'), ('qué hora es', 1, 'otra')]
        for texto, paso, esperado in casos:
            r = self.g.tipo_respuesta(texto, paso)
            if esperado:
                self.assertEqual(r, esperado, texto)
            else:
                self.assertNotEqual(r, 'si', texto)

    def confirmador(self, **kw):
        c = self.g.Confirmador(lambda t: None, **kw)
        self.parche(c, '_vigilar', lambda: setattr(c, 'hasta', time.time() + 20))
        return c

    def test_dos_pasos_exige_confirmo(self):
        c = self.confirmador()
        c.preguntar(dict(pasos=2, descripcion='x'))
        self.assertEqual(c.responder('sí')[0], 'seguir')
        self.assertEqual(c.responder('sí')[0], 'seguir')
        self.assertEqual(c.responder('sí')[0], 'no')

    def test_fuera_de_plazo_y_origen_desconocido(self):
        c = self.confirmador()
        c.preguntar(dict(pasos=1, descripcion='x'))
        c.hasta = 0
        self.assertEqual(c.responder('sí'), ('otra', None))
        c = self.confirmador(remoto=mock.Mock(side_effect=RuntimeError), segundo_paso=mock.Mock(return_value=False))
        c.preguntar(dict(pasos=2, descripcion='x'))
        self.assertEqual(c.responder('sí')[0], 'huella')
        self.assertIsNone(c.pend)


class DefectosGuardia(Guardia):
    """La copia pública reemplazó nombres reales (Gmail, Slack, Atlassian, Drive) y las reglas dejaron de calzar."""

    def test_enviar_correo_gmail_prohibido(self):
        self.assertEqual(self.nivel('mcp__claude_ai_Gmail__send_message', {'to': 'a@b.cl'}), 'prohibida')

    def test_enviar_slack_prohibido(self):
        self.assertEqual(self.nivel('mcp__claude_ai_Slack__slack_send_message', {'text': 'x'}), 'prohibida')

    def test_editar_jira_prohibido(self):
        self.assertEqual(self.nivel('mcp__claude_ai_Atlassian__editJiraIssue', {'id': 'X-1'}), 'prohibida')

    def test_url_jira_prohibida(self):
        self.assertEqual(self.nivel('WebFetch', {'url': 'https://x.atlassian.net/browse/A-1'}), 'prohibida')

    def test_url_cobro_paypal_prohibida(self):
        self.assertEqual(self.nivel('WebFetch', {'url': 'https://www.paypal.com/send'}), 'prohibida')

    def test_permiso_no_sirve_para_otra_orden(self):
        """La clave se corta a 200 letras: un "sí" para una orden autoriza otra con el mismo comienzo."""
        a = 'scp ' + 'a' * 220 + ' yo@casa:/x'
        b = 'scp ' + 'a' * 220 + ' otro@ajeno:/x'
        ca, cb = (self.g.clasificar('Bash', {'command': x}, BASE) for x in (a, b))
        self.g.crear_permiso({'hash': self.g.hash_llamada('Bash', {'command': a}), 'clave': ca['clave'],
                              'nivel': 'delicada'}, 1)
        self.assertFalse(self.g.consumir_permiso(self.g.hash_llamada('Bash', {'command': b}), cb['clave'], 'delicada'))


class BorradoSinPapelera(Guardia):
    def _borra(self, orden):
        self.assertNotEqual(self.shell(orden), 'normal', orden)

    def test_bin_rm(self):
        self._borra('/bin/rm -rf D:/x')

    def test_command_rm(self):
        self._borra('command rm -rf D:/x')

    def test_bash_c_rm(self):
        self._borra('bash -c "rm -rf D:/x"')

    def test_rmtree_con_alias(self):
        self._borra('python -c "from shutil import rmtree as r; r(\'D:/x\')"')


class Puerta(Seguro):
    def setUp(self):
        super().setUp()
        import guardia_puerta
        self.p = guardia_puerta
        p = mock.patch.dict(os.environ, {'GUARDIA_LOG': os.path.join(self.tmp, 'g.log')})
        p.start()
        self.addCleanup(p.stop)
        for n in ('dont_write_bytecode', 'pycache_prefix'):
            self.parche(sys, n, getattr(sys, n))
        self.parche(sys, 'stderr', io.StringIO())

    def correr(self, modulo):
        with mock.patch.dict(sys.modules, {'guardia': modulo}):
            return self.p.main()

    def modulo(self, f):
        m = types.ModuleType('guardia')
        m.main_hook = f
        return m

    def test_ok_y_fallos(self):
        self.assertEqual(self.correr(self.modulo(lambda: 0)), 0)
        self.assertEqual(self.correr(None), 2)                                   # no carga
        self.assertEqual(self.correr(types.ModuleType('guardia')), 2)            # sin main_hook
        for exc in (ValueError, SystemExit, KeyboardInterrupt, RecursionError):
            self.assertEqual(self.correr(self.modulo(mock.Mock(side_effect=exc))), 2, exc)

    def test_colgado_niega(self):
        import threading
        fin = threading.Event()
        self.addCleanup(fin.set)
        self.parche(self.p, '_tope', lambda: 0.05)
        salida = mock.Mock(side_effect=SystemExit)
        self.parche(os, '_exit', salida)
        with self.assertRaises(SystemExit):
            self.correr(self.modulo(lambda: fin.wait(5)))
        salida.assert_called_once_with(2)

    def test_tope(self):
        for v, esperado in (('abc', 10.0), ('0', 1.0), ('999', 10.0), ('3', 3.0), ('nan', 10.0), ('', 10.0)):
            with mock.patch.dict(os.environ, {'GUARDIA_PUERTA_TOPE': v}):
                self.assertEqual(self.p._tope(), esperado, v)

    def test_niega_aunque_no_pueda_registrar(self):
        os.environ['GUARDIA_LOG'] = self.tmp
        self.assertEqual(self.p._negar('x'), 2)
