# -*- coding: utf-8 -*-
"""Caja blanca: control_remoto.py, clave_celular.py y celular_servidor.py (pedidos simulados, sin sockets)."""
import asyncio
import base64
import json
import os
import time
import unittest
from unittest import mock

from seguro import Seguro


class Control(Seguro):
    def setUp(self):
        super().setUp()
        import control_remoto
        self.c = control_remoto
        self.enviado, self.t = [], [1000.0]
        self.cfg = {}
        self.gc = control_remoto.Gestor(cfg=lambda: self.cfg, inyector=control_remoto.Inyector(self.enviado.extend),
                                        reloj=lambda: self.t[0], registro=None)

    def test_abrir(self):
        a = lambda casa, via: self.gc.abrir('d', 'n', 'ip', casa, via)[0]
        self.assertEqual(a(True, ''), 403)
        self.assertEqual(a(True, 'sin_clave'), 403)
        self.assertEqual(a(False, 'pin_app'), 403)
        self.assertEqual(a(False, 'huella'), 200)
        self.cfg['control_remoto_celular'] = False
        self.assertEqual(a(True, 'huella'), 403)
        self.cfg.update(control_remoto_celular=True, control_remoto_fuera_casa=False)
        self.assertEqual(a(False, 'huella'), 403)

    def test_config_que_no_es_dict(self):
        for malo in ([1], 'x', None):
            self.gc.cfg_f = lambda: malo
            self.assertFalse(self.gc.sin_clave())

    def test_mensajes(self):
        self.gc.abrir('d', 'n', 'ip', True, 'pin_app')
        self.assertTrue(self.gc.mensaje('otro', {'m': [1, 1]})[2])
        for malo in (None, [], {'m': 5}, {'m': ['a', 1]}, {'k': 'f4'}, {'x': 'alt+f4'}, {'c': 'x'},
                     {'c': 'izq', 'a': 'z'}, {'m': [float('nan'), 0]}):
            self.assertFalse(self.gc.mensaje('d', malo)[0], malo)
        self.assertEqual(self.enviado, [])
        self.gc.mensaje('d', {'m': [999999, -999999]})
        self.assertEqual(self.enviado[-1][1:3], (1500, -1500))
        self.enviado.clear()
        self.gc.mensaje('d', {'t': 'a' * 5000})
        self.assertEqual(len(self.enviado), 1000)

    def test_tope_por_segundo_e_inactividad(self):
        self.gc.abrir('d', 'n', 'ip', True, 'pin_app')
        r = [self.gc.mensaje('d', {'m': [1, 0]})[0] for _ in range(200)]
        self.assertEqual(sum(r), 150)
        self.t[0] += 301
        self.assertTrue(self.gc.mensaje('d', {'m': [1, 0]})[2])

    def test_suelta_botones_al_cerrar(self):
        self.gc.abrir('d', 'n', 'ip', True, 'pin_app')
        self.gc.mensaje('d', {'c': 'izq', 'a': 'abajo'})
        self.gc.cerrar('d')
        self.assertEqual(self.enviado[-1][3], self.c.MOUSEEVENTF_LEFTUP)

    def test_movimiento_infinito(self):
        """1e999 es JSON válido; OverflowError no se atrapa y corta la conexión."""
        self.gc.abrir('d', 'n', 'ip', True, 'pin_app')
        self.assertFalse(self.gc.mensaje('d', json.loads('{"m":[1e999,0]}'))[0])

    def test_false_como_texto(self):
        self.cfg['control_remoto_sin_clave'] = 'false'
        self.assertFalse(self.gc.sin_clave())


class Clave(Seguro):
    def setUp(self):
        super().setUp()
        import clave_celular
        self.k = clave_celular
        self.parche(clave_celular, 'RUTA', os.path.join(self.tmp, 'm', 'clave.bin'))
        self.parche(clave_celular, 'ITER', 1000)

    def test_guardar_y_verificar(self):
        self.assertFalse(self.k.verificar('loquesea123'))
        self.assertTrue(self.k.guardar('corta'))
        self.assertIsNone(self.k.guardar('clave-larga-1'))
        self.assertTrue(self.k.verificar('clave-larga-1'))
        self.assertFalse(self.k.verificar(None))
        with open(self.k.RUTA, encoding='utf-8') as f:
            self.assertNotIn('clave-larga-1', f.read())

    def test_archivo_roto(self):
        os.makedirs(os.path.dirname(self.k.RUTA))
        for texto in ('{roto', '[]', '{}', '{"sal":"%%%","hash":"x"}'):
            with open(self.k.RUTA, 'w') as f:
                f.write(texto)
            self.assertFalse(self.k.verificar('x'), texto)


class Req(dict):
    def __init__(self, path='/texto', cuerpo=b'', headers=None, largo=-1, ip='192.168.1.5', metodo='POST', query=None):
        super().__init__()
        self.path = self.raw_path = path
        self.method, self.remote, self.headers, self.query = metodo, ip, headers or {}, query or {}
        self.content_length = len(cuerpo) if largo == -1 else largo
        self.cuerpo, self.leido, self.transport, self.match_info = cuerpo, False, mock.Mock(), {}

    async def read(self):
        self.leido = True
        return self.cuerpo


class Servidor(Seguro):
    def setUp(self):
        super().setUp()
        import celular_servidor
        self.cs = celular_servidor
        self.parche(celular_servidor, 'direcciones_locales', lambda p: [])
        self.disp = celular_servidor.Dispositivos(os.path.join(self.tmp, 'disp.json'))
        self.d = self.disp.crear('Cel\x00' + 'x' * 100)
        self.s = celular_servidor.Servidor(mock.Mock(spec=[]), dispositivos=self.disp, log=lambda *a, **k: None)

    def mw(self, req, nombre='_mw_firma'):
        async def ok(r):
            return 'ok'
        return asyncio.run(getattr(self.s, nombre)(req, ok))

    def firmado(self, path='/texto', cuerpo=b'{}', t=None, n=None, **kw):
        h = self.cs.cabeceras_firmadas(self.d['id'], self.d['clave'], 'POST', path, cuerpo, t=t, n=n)
        return Req(path, cuerpo, h, **kw)

    def st(self, r):
        return r if r == 'ok' else r.status

    def test_redes(self):
        for ip in ('8.8.8.8', '', None, 'x', '2001:db8::1', '::ffff:8.8.8.8'):
            self.assertFalse(self.cs.red_permitida(ip), ip)
        for ip in ('127.0.0.1', '::1', '192.168.1.2', '10.0.0.1', '100.64.0.1', '::ffff:192.168.0.2'):
            self.assertTrue(self.cs.red_permitida(ip), ip)
        self.assertFalse(self.cs.en_casa('100.64.0.1'))
        self.assertFalse(self.cs.en_casa_o_reciente('8.8.8.8', time.time()))
        self.assertTrue(self.cs.en_casa_o_reciente('100.64.0.1', 1000, ahora=1001))
        self.assertFalse(self.cs.en_casa_o_reciente('100.64.0.1', 1000, ahora=999))
        with self.assertRaises(Exception):
            self.mw(Req(ip='8.8.8.8'), '_mw_red')

    def test_firma(self):
        self.assertEqual(self.st(self.mw(self.firmado())), 'ok')
        r = self.firmado(n='abcdef0123456789')
        self.assertEqual(self.st(self.mw(r)), 'ok')
        self.assertEqual(self.st(self.mw(self.firmado(n='abcdef0123456789'))), 401)      # repetido
        self.assertEqual(self.st(self.mw(Req())), 401)
        self.assertEqual(self.st(self.mw(self.firmado(t=int(time.time()) - 500))), 401)
        self.assertEqual(self.st(self.mw(self.firmado(t='abc'))), 401)
        self.assertEqual(self.st(self.mw(self.firmado(n='zz'))), 401)
        r = self.firmado()
        r.cuerpo = b'{"otro":1}'
        self.assertEqual(self.st(self.mw(r)), 401)
        r = self.firmado()
        r.path = r.raw_path = '/accion'
        self.assertEqual(self.st(self.mw(r)), 401)
        self.disp.borrar(self.d['id'])
        self.assertEqual(self.st(self.mw(self.firmado())), 401)

    def test_tamanos(self):
        g = self.firmado(largo=self.cs.VOZ_MAX_BYTES + 5000)
        self.assertEqual(self.st(self.mw(g)), 413)
        self.assertFalse(g.leido)
        self.assertEqual(self.st(self.mw(self.firmado('/archivos/subir', largo=None))), 411)
        self.assertEqual(self.st(self.mw(self.firmado('/archivos/subir', largo=10 ** 11))), 413)

    def test_emparejar(self):
        em = lambda c: asyncio.run(self.s.h_emparejar(Req('/emparejar', c))).status
        self.assertEqual(em(b'{roto'), 400)
        self.assertEqual(em(b'{"codigo":"000000"}'), 403)
        codigo, _ = self.s.codigo_nuevo()
        malo = json.dumps({'codigo': '%06d' % ((int(codigo) + 1) % 1000000)}).encode()
        for _ in range(self.cs.CODIGO_INTENTOS):
            self.assertEqual(em(malo), 403)
        self.assertEqual(em(json.dumps({'codigo': codigo}).encode()), 403)
        codigo, _ = self.s.codigo_nuevo()
        bueno = json.dumps({'codigo': codigo}).encode()
        self.assertEqual((em(bueno), em(bueno)), (200, 403))

    def test_json_y_rutas(self):
        for c in (b'[1]', b'x' * 70000, b'\xff', b'{'):
            with self.assertRaises((ValueError, UnicodeDecodeError)):
                asyncio.run(self.s._json(Req(cuerpo=c)))
        for r in ('../x.png', 'a/../../x.png', 'c:/x.png', 'x.txt', '..\\..\\x.png', ''):
            with self.assertRaises((ValueError, FileNotFoundError), msg=r):
                self.cs.imagen_chibi(r)
        self.assertFalse(self.s._reunion_valida('2026-01-01', '../x'))

    def test_dispositivos_rotos_y_tope(self):
        for i in range(15):
            self.disp.crear('c%d' % i)
        self.assertEqual(len(self.disp.lista()), 10)
        with open(self.disp.ruta, 'w') as f:
            f.write('{roto')
        self.assertEqual(self.disp.lista(), [])
        self.assertEqual(self.disp.clave(self.d['id']), (None, ''))

    def test_bloqueo_clave_consolas(self):
        import clave_celular
        self.parche(clave_celular, 'hay', lambda: True)
        self.parche(clave_celular, 'verificar', lambda c: False)
        def pedir():
            r = Req('/consolas/clave', b'{"clave":"x"}')
            r['disp'] = 'd'
            return asyncio.run(self.s.h_consolas_clave(r)).status
        res = [pedir() for _ in range(self.cs.CONSOLAS_INTENTOS + 1)]
        self.assertEqual(res[-1], 429)

    def test_archivos_nombres(self):
        import archivos_celular as a
        x = a.Archivos(os.path.join(self.tmp, 'in'), os.path.join(self.tmp, 'out'), max_mb=1)
        self.assertEqual(x.guardar('..', b'a')[0], 400)
        self.assertEqual(x.guardar('a', b'')[0], 400)
        self.assertEqual(x.guardar('a', b'x' * (1024 * 1024 + 1))[0], 413)
        self.assertEqual(x.guardar('../../CON.txt', b'a')[1]['nombre'], '_CON.txt')
        for n in ('../x', 'c:\\x', '', 'no.txt'):
            self.assertIsNone(x.ruta_para_bajar(n)[0], n)

    def test_emparejar_gigante_sin_firma(self):
        """/emparejar no tiene tope: cualquiera en la red puede mandar hasta 2 GB a la memoria."""
        r = Req('/emparejar', b'{}', largo=10 ** 9)
        self.assertEqual(self.st(self.mw(r)), 413)

    def test_emparejar_lista_json(self):
        self.assertEqual(asyncio.run(self.s.h_emparejar(Req('/emparejar', b'[1]'))).status, 400)

    def test_firma_con_letras_raras_da_401(self):
        r = self.firmado()
        r.headers['X-Claude-Firma'] = 'ñ' * 64
        self.assertEqual(self.st(self.mw(r)), 401)
