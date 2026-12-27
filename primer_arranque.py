# -*- coding: utf-8 -*-
"""Primer arranque de Claudia / Claudia: pregunta lo basico y deja config.json listo.

Pregunta (todo con valores por defecto, Enter para aceptar):

  1. Idioma de la interfaz -> config "idioma_interfaz" (en por defecto; es = espanol)
  2. Motor de IA           -> config "motor_claude"  (claude | opencode)
  3. Idioma de la voz      -> config "voz_idioma"    (ja por defecto)
  4. Idiomas del texto     -> config "texto_idiomas" (es+en por defecto; se combinan con +)
  5. Pais                  -> config "pais"          (CL por defecto)
  6. Palabra de activacion -> config "palabra_activacion"
  7. PIN de control remoto -> memoria/clave_celular.bin (opcional; minimo 8 caracteres)

La pregunta 1 (idioma de la interfaz) sale primero: en "en" (por defecto) las demas
preguntas se muestran en INGLES; en "es", en espanol. La VOZ y las ordenes de voz no
se traducen (siguen en espanol / japones).

Uso:
    python primer_arranque.py                # pregunta siempre (reconfigurar)
    python primer_arranque.py --si-falta     # solo si es el primer arranque
    python primer_arranque.py --mostrar      # muestra lo que quedo configurado (sin claves)

Se llama desde instalar.bat y desde Claudia.bat (--si-falta).
"""
import json
import os
import shutil
import sys
import time

import traduccion_interfaz as T

BASE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(BASE, 'config.json')
EJEMPLO = os.path.join(BASE, 'config.ejemplo.json')


def _leer(ruta):
    """El objeto JSON del archivo (acepta el BOM del Bloc de notas); None si falta, está roto o no es un objeto."""
    try:
        with open(ruta, encoding='utf-8-sig') as f:
            d = json.load(f)
    except Exception:
        return None
    return d if isinstance(d, dict) else None


def _respaldar_roto():
    """Si hay un config.json que no se puede leer, se copia antes de escribir encima."""
    if os.path.isfile(CONFIG) and _leer(CONFIG) is None:
        copia = '%s.roto_%s' % (CONFIG, time.strftime('%Y%m%d_%H%M%S'))
        shutil.copyfile(CONFIG, copia)
        print('Tu config.json no se pudo leer: dejé una copia en ' + os.path.basename(copia))


def _cargar_base():
    d = _leer(CONFIG)
    if d is not None:
        return d
    if os.path.isfile(EJEMPLO):
        try:
            with open(EJEMPLO, encoding='utf-8') as f:
                d = json.load(f)
                d.pop('primer_arranque_hecho', None)
                return d
        except Exception:
            pass
    return {}


def _guardar(cfg):
    tmp = CONFIG + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.replace(tmp, CONFIG)


def _preguntar(texto, defecto=''):
    try:
        r = input(texto).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return defecto
    return r if r else defecto


def _pin(texto):
    """Lee el PIN sin mostrarlo (si se puede)."""
    try:
        import getpass
        return getpass.getpass(texto)
    except Exception:
        return _preguntar(texto, '')


def necesita():
    """True si hay que configurar (no existe config.json o falta el primer arranque)."""
    if not os.path.isfile(CONFIG):
        return True
    return not bool((_leer(CONFIG) or {}).get('primer_arranque_hecho'))


def configurar():
    _respaldar_roto()
    cfg = _cargar_base()
    print()
    print('=' * 60)
    # 1) Idioma de la interfaz (primera pregunta; se muestra en los dos idiomas)
    print('  Language / Idioma de la interfaz')
    print('=' * 60)
    print('\n1) Language / Idioma de la interfaz:')
    print('   1) English (en)   2) Español (es)')
    op = _preguntar('   Choice / Elección [1 = en]: ', '1')
    idioma = 'es' if op.strip() == '2' else 'en'
    cfg['idioma_interfaz'] = idioma

    def p(texto):
        return T.t(texto, idioma)

    # 2) IA
    print('\n2) ' + p('Que motor de IA vas a usar?'))
    print('   1) ' + p('Claude Code (si ya lo tenes instalado y con sesion iniciada)'))
    print('   2) OpenCode')
    op = _preguntar('   ' + p('Eleccion [1]: '), '1')
    if op.strip() == '2':
        cfg['motor_claude'] = 'opencode'
        cfg['opencode_modelo'] = _preguntar('   ' + p('Modelo de OpenCode (Enter = el que tengas): '),
                                            cfg.get('opencode_modelo', ''))
    else:
        cfg['motor_claude'] = 'claude'
        cfg['modelo_claude'] = _preguntar('   ' + p('Modelo de Claude (haiku/sonnet/opus) [haiku]: '),
                                          cfg.get('modelo_claude', 'haiku') or 'haiku')

    # 3) idioma de la voz (ja por defecto)
    print('\n3) ' + p('Idioma de la VOZ:'))
    print('   1) ' + p('Japones (ja)   2) Espanol (es)'))
    v = _preguntar('   ' + p('Eleccion [1 = ja]: '), '1')
    voz_idioma = 'es' if v.strip() == '2' else 'ja'
    cfg['voz_idioma'] = voz_idioma
    cfg.setdefault('claude_idioma', voz_idioma)

    # 4) idiomas del texto (varios, con +)
    print('\n4) ' + p('Idiomas del TEXTO en pantalla (se pueden combinar con +).'))
    print('   ' + p('Ejemplos: es+en  |  es  |  es+en+ja'))
    txt = _preguntar('   ' + p('Idiomas [es+en]: '), str(cfg.get('texto_idiomas') or 'es+en'))
    partes = [x for x in str(txt).replace(',', '+').replace(' ', '+').split('+') if x]
    partes = [x for x in partes if x in ('es', 'en', 'ja')]
    cfg['texto_idiomas'] = '+'.join(partes) if partes else 'es+en'

    # 5) pais
    pais = _preguntar('\n5) ' + p('Pais para clima y feriados (codigo ISO, ej CL, AR, MX, ES) [CL]: '),
                      str(cfg.get('pais') or 'CL'))
    cfg['pais'] = (pais.strip().upper() or 'CL')[:2]

    # 6) palabra de activacion
    palabra = _preguntar('\n6) ' + p('Palabra para despertarlo por voz [claudia]: '),
                         str(cfg.get('palabra_activacion') or 'claudia'))
    cfg['palabra_activacion'] = palabra.strip().lower() or 'claudia'

    # 7) PIN de control remoto (opcional)
    print('\n7) ' + p('PIN/clave para el control remoto desde el celular (opcional).'))
    print('   ' + p('Minimo 8 caracteres. Enter = no configurar ahora (podes hacerlo luego con'))
    print('   ' + p('herramientas\\fijar_clave_celular.py).'))
    print('   ' + p('Con PIN, un celular sin huella registrada tiene que escribirlo (en Consolas) para usar mouse y teclado.'))
    pin = _pin('   ' + p('PIN (no se muestra): '))
    if pin:
        try:
            import clave_celular
            err = clave_celular.guardar(pin)
            if err:
                print('   ' + p('No se guardo: ') + err)
            else:
                print('   ' + p('PIN guardado (cifrado).'))
                cfg['control_remoto_sin_clave'] = False
        except Exception as e:
            print('   ' + p('No pude guardar el PIN (%s). Lo podes crear luego.') % e)

    cfg['primer_arranque_hecho'] = True
    _guardar(cfg)
    print('\n' + p('Listo: guarde la configuracion en config.json.'))
    print(p('Podes cambiarla cuando quieras desde el menu de Claudia o editando config.json.'))
    return 0


def mostrar():
    cfg = _cargar_base()
    idi = str(cfg.get('idioma_interfaz') or 'en')

    def p(texto):
        return T.t(texto, idi)

    print(p('Configuracion actual:'))
    print(p('  motor de IA        :'), cfg.get('motor_claude', p('(sin definir)')))
    print(p('  idioma de la voz   :'), cfg.get('voz_idioma', 'ja'))
    print(p('  idiomas del texto  :'), cfg.get('texto_idiomas', 'es+en'))
    print(p('  pais               :'), cfg.get('pais', 'CL'))
    print(p('  palabra activacion :'), cfg.get('palabra_activacion', 'claudia'))
    try:
        import clave_celular
        print(p('  PIN control remoto :'), p('configurado') if clave_celular.hay() else p('no configurado'))
    except Exception:
        print(p('  PIN control remoto :'), p('(no se pudo comprobar)'))
    print(p('  primer arranque    :'), p('hecho') if cfg.get('primer_arranque_hecho') else p('PENDIENTE'))
    return 0


def main(argv):
    if '--mostrar' in argv:
        return mostrar()
    if '--si-falta' in argv and not necesita():
        return 0
    return configurar()


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
