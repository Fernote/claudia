"""Controles del PC desde la línea de comandos (los usa Claude en modo control total).

Uso: la carpeta del proyecto\\venv\\Scripts\\python.exe la carpeta del proyecto\\pc_cli.py <orden> [texto]
 juegos lista los juegos instalados (Steam, Riot, Epic, accesos directos)
 juego <nombre> abre un juego (nombre aproximado: "lol", "helldivers", "fortnite")
 app <nombre> abre un programa o sitio (bloc de notas, calculadora, Discord, Steam, Brave,
 configuración, explorador, YouTube, Mensajes...)
 abrir <nombre> lo que mejor calce: carpeta, programa o juego
 brave [pestana|ventana] sin nada: trae al frente la ventana de Brave que ya está abierta (no abre otra;
 "app brave" hace lo mismo). pestana: pestaña nueva en esa ventana. ventana:
 ventana nueva (solo si el usuario la pide). Nunca lances brave.exe directo
 carpeta <nombre o ruta> descargas, documentos, escritorio, imagenes, videos, videos nvidia, capturas,
 notas, disco d, o una ruta como D:\\juegos epic
 youtube <búsqueda> abre el primer video en Brave
 youtube_titulo <búsqueda> solo dice el título del primer video (no abre nada)
 buscar_youtube <búsqueda> abre la página de resultados de YouTube
 canal <nombre> [--videos|--ultimo] [--si] abre el CANAL de YouTube (nombre difuso: "celendus" = CanalDeEjemplo);
 --videos su pestaña Videos, --ultimo su video más nuevo; si duda pregunta "¿Abro
 el canal X?": repite con --si solo si el usuario dijo que sí (queda aprendido)
 pestanas lista las pestañas abiertas de Brave
 pestana cerrar <título> [todas] [--si] cierra la pestaña que calce (sin teclas: UI Automation); si calzan
 varias pide "todas"; más de 1 piden --si. Nunca toca YouTube Music, Mensajes,
 Calendar, Chat ni la empresa salvo que se nombren
 pestana ir <título|n.º|ultima|siguiente|anterior> [--si] cambia a esa pestaña (parecido difuso; si duda,
 pregunta "¿La de X?": repite con --si solo si el usuario dijo que sí)
 pestana reabrir vuelve a abrir la última pestaña cerrada (menú Historial de Brave)
 navegador <orden> Brave sin teclas: atras | adelante | recargar | bajar [n] | subir [n] | inicio |
 final | minimizar | maximizar | restaurar | cerrar [todas] [--si] (siempre pregunta
 antes; --si solo tras el "sí" del usuario) | aqui <sitio> (abre el sitio en vez de la
 pestaña actual) | ir <sitio> (va a su pestaña si ya está abierta; si no, la abre)
 video <orden> el video de YouTube abierto en Brave: pausa | play | adelantar <s> |
 retroceder <s> | reiniciar | siguiente | anterior | que_video |
 pantalla_completa [principal|secundaria] | salir_pantalla_completa (sin teclas)
 | recargar | bajar [veces] | subir [veces] (en Brave por UI Automation, sin
 teclas; solo la app de YouTube al frente usa F5 / Av Pág / Re Pág)
 YouTube se abre como pestaña de Brave ("youtube_en": "navegador", por defecto)
 pagina <sitio o dirección> abre una página web en Brave ("kick", "sii", "kick.com/xqc", "canal de xqc en kick";
 si no la conoce, busca el sitio oficial)
 anotar <texto> agrega una nota (la carpeta del proyecto\\notas\\notas.md, con fecha y hora)
 notas [n] lee las últimas n notas (5 por defecto)
 borrar_nota borra la última nota (queda copia en notas\\borradas.md)
 recordar <frase> p. ej. "llamar a Ana a las 17:30" o "sacar la ropa en 20 minutos";
 Claudia lo dice en voz alta a esa hora
 recordatorios lista los recordatorios pendientes
 captura captura de pantalla en la carpeta del proyecto\\capturas
 bloquear bloquea el PC (solo si el usuario lo pidió explícitamente)
 pantallas <modo> solo_principal | solo_secundaria | duplicar | extender. Queda "a prueba":
 si en 30 s no se corre "pantallas confirmar", vuelve solo al modo anterior.
 pantallas estado|confirmar|volver
 modo_lugar escritorio|acostado escritorio = 2 pantallas extendidas + sonido de Windows por los audífonos;
 acostado = solo la 2.ª pantalla + sonido por la tele (la voz de Claude no cambia)
 ventana <qué> <1|2|otra> mueve una ventana a la pantalla 1 (principal), 2 o la otra (sin teclas, respeta
 maximizada): qué = youtube | video | brave | discord | activa | <programa>
 barra ocultar|mostrar|estado la barra de tareas de Windows se oculta sola / queda siempre visible / cómo está
 papelera <ruta> manda un archivo o carpeta a la PAPELERA (se puede recuperar); acepta * para varios.
 El guardia (guardia.py) pide antes la confirmación del usuario en voz alta.
 brave_dev <orden> MODO DESARROLLADOR de Brave (extensión privada de Claude; pestaña activa, sin teclas):
 estado | leer (texto de la página, marcado como DATO no confiable) | buscar <texto> |
 bajar|subir|inicio|final|atras|adelante|recargar | ir <sitio o dirección> (en la misma
 pestaña) | clic <texto del botón o enlace> | clic_enviar <texto> (botones que envían o
 publican) | escribir "<campo>" "<texto>" | enviar (el formulario) | mover_pestana
 <pestaña o activa> <aqui|1|2|otra|claude> (lleva la pestaña a esa pantalla; aqui = la
 del mouse; transmitiendo nunca a la 1). El guardia pide las
 confirmaciones (clic: 1; escribir, enviar, clic_enviar: 2) y prohíbe bancos, cobros,
 contraseñas, brave://, extensiones, descargas e historial.
 programas los programas abiertos (nombres amigables) y los que están junto al reloj
 consumo [programa] lo que más memoria y procesador usa, o cuánto usa ese programa
 cerrar <programa[, otro]> cierra como con la X (WM_CLOSE, sin teclas) y revisa; "el juego" = el juego abierto;
 "youtube music" = solo esa app. El guardia pregunta antes si puede tener cosas sin
 guardar o son varios, y prohíbe Windows, antivirus, NVIDIA, Claudia/Claude, Claude Code y
 sus consolas, OneDrive y procesos de otros usuarios
 cerrar_forzar <programa> termina el programa y sus hijos (solo si cerrar no pudo; el guardia pregunta siempre)
 lol_voces japones|normal|estado voces en japonés del LoL con textos en español (copia del respaldo japonés con
 el LoL abierto, sin partida; si está cerrado lo abre y espera). normal = explica
 cómo volver (cerrar y abrir el LoL: Riot lo repara). Nunca borra nada
 luces <color(es)|efecto|estado> luces RGB de la tarjeta gráfica (OpenRGB): turquesa, celeste, azul, rojo, rosado,
 morado, verde, amarillo, naranjo, blanco ("turquesa y celeste" = 2 colores) | arcoiris |
 respirando [color] | parpadeo [color] | ola | apagar | prender | modos. Los ventiladores
 del gabinete NO se pueden (van a la fuente, con control remoto)
Imprime una frase corta en español con el resultado.
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pc  # noqa: E402

PLAZO_CLI = 30
_ORDENES_NAVEGADOR = ('atras', 'adelante', 'recargar', 'inicio', 'final', 'bajar', 'subir', 'minimizar', 'maximizar',
                      'restaurar', 'cerrar', 'aqui', 'ir')


def main(args):
    if not args:
        return __doc__
    orden, resto = args[0].lower().lstrip('-'), ' '.join(args[1:]).strip()
    no_encontre = 'No encontré "%s" entre tus juegos, programas ni carpetas.' % resto
    if orden == 'juegos':
        return pc.ejecutar('juegos')
    if orden in ('luces', 'luz', 'rgb'):            # 28-10: luces de la gráfica (luces.py, OpenRGB)
        import luces
        return luces.cli(resto)
    if orden in ('brave_dev', 'brave_ext'):
        return brave_dev(args[1:])
    if orden in ('barra', 'barra_tareas'):
        import barra
        return barra.ejecutar(resto if resto in ('ocultar', 'mostrar', 'alternar') else 'estado')
    if orden in ('juego', 'jugar'):
        return pc.abrir_juego(resto) or 'No encontré un juego parecido a "%s".' % resto
    if orden in ('app', 'programa'):
        return pc.abrir_app(resto) or 'No encontré el programa "%s".' % resto
    if orden == 'abrir':
        return pc.abrir(resto) or no_encontre
    if orden in ('brave', 'navegador') and (pc.normalizar(resto).split() or [''])[0] not in _ORDENES_NAVEGADOR:
        r = pc.normalizar(resto)
        return pc.ejecutar('brave', 'pestana' if r.startswith(('pestana', 'tab')) else 'ventana'
                           if r.startswith('ventana') else 'frente')
    if orden == 'carpeta':
        return pc.abrir_carpeta(resto) or 'No encontré la carpeta "%s".' % resto
    if orden == 'youtube':
        return pc.youtube(resto)
    if orden == 'youtube_titulo':
        return pc.youtube(resto, abrir_video=False)
    if orden in ('pagina', 'web', 'sitio'):
        return pc.abrir_pagina(resto)
    if orden in ('pestanas', 'pestañas'):
        return pc.listar_pestanas()
    if orden in ('pestana', 'pestaña'):
        # pestana listar | pestana cerrar <título> [todas] [--si] (--si: confirma cerrar más de 3)
        partes = resto.split(None, 1)
        if not partes or partes[0] == 'listar':
            return pc.listar_pestanas()
        q = partes[1] if len(partes) > 1 else ''
        if partes[0] in ('ir', 'cambiar', 've'):            # 24-10: ir a una pestaña (nombre, número, siguiente)
            si = '--si' in q
            q = q.replace('--si', '').strip()
            nq = pc.normalizar(q)
            arg = int(nq) if nq.isdigit() else -1 if nq in ('ultima', 'la ultima') else \
                nq if nq in ('siguiente', 'anterior') else q
            d = pc.control_brave('ir', arg)
            pend = d.get('pendiente')
            if si and pend and pend[0] == 'ir':
                return pc.ir_a_pestana(pend[1][0])
            return d['texto'] + (' (repite con --si para ir a esa)' if pend and pend[0] == 'ir' else '')
        if partes[0] in ('siguiente', 'anterior'):
            return pc.control_brave('ir', partes[0])['texto']
        if partes[0] in ('reabrir', 'recuperar'):
            return pc.reabrir_pestana()
        todas = ' todas' in ' ' + q
        si = '--si' in q
        q = q.replace('--si', '').replace('todas', '').strip()
        d = pc.pedir_cerrar_pestana(q, todas)
        if si and d.get('confirmar'):
            return pc._texto_cerradas(d['confirmar'], pc.cerrar_pestanas(d['confirmar']))
        return d['texto']
    if orden in ('navegador', 'brave', 'brave_control'):
        # 24-10: navegador atras|adelante|recargar|bajar [n]|subir [n]|inicio|final|minimizar|maximizar|restaurar|
        # cerrar [todas] [--si]|aqui <sitio>|ir <sitio> (UI Automation y WM_CLOSE: sin teclas ni clics)
        partes = resto.split(None, 1)
        if not partes:
            return 'Dime qué hacer: atras, adelante, recargar, bajar, subir, minimizar, maximizar, cerrar, aqui <sitio>.'
        o, arg = pc.normalizar(partes[0]), (partes[1] if len(partes) > 1 else '').strip()
        if o in ('atras', 'adelante', 'recargar', 'inicio', 'final'):
            return pc.pagina(o)
        if o in ('bajar', 'subir'):
            return pc.pagina(o, int(arg) if arg.isdigit() else 1)
        if o in ('minimizar', 'maximizar', 'restaurar'):
            return pc.ventana_brave(o)
        if o == 'cerrar':
            d = pc.pedir_cerrar_brave(todas='todas' in arg)
            if '--si' in arg and d.get('pendiente'):
                return pc.cerrar_ventanas_brave(d['pendiente'][1])
            return d['texto'] + (' (el usuario debe decir que sí; luego repite con --si)' if d.get('pendiente') else '')
        if o == 'aqui':
            return pc.abrir_aqui(arg)
        if o == 'ir':
            return pc.ve_a_sitio(arg)['texto']
        return 'No conozco la orden "%s" del navegador.' % o
    if orden == 'video':
        return pc.ejecutar_video(resto or 'play')
    if orden in ('buscar_youtube', 'youtube_buscar'):
        return pc.youtube_buscar(resto)
    if orden in ('canal', 'canal_youtube'):          # 26-10: canales de YouTube por nombre (canales_yt.py)
        import canales_yt
        palabras = resto.split()
        pestana = 'ultimo' if '--ultimo' in palabras else 'videos' if '--videos' in palabras else ''
        nombre = ' '.join(p for p in palabras if not p.startswith('--'))
        tipo, canal, _ = canales_yt.resolver(nombre)
        if tipo == 'nada':
            return 'No encontré un canal de YouTube que se llame %s.' % nombre
        if tipo == 'preguntar' and '--si' not in palabras:
            return '¿Abro el canal %s (%s)? (el usuario debe decir que sí; luego repite con --si)' % (
                canal.get('nombre'), canal.get('handle') or canal.get('url'))
        if tipo == 'preguntar':
            canales_yt.aprender(nombre, canal)
        return canales_yt.abrir_canal(canal, pestana)
    if orden == 'anotar':
        return pc.anotar(resto)
    if orden in ('notas', 'leer_notas'):
        return pc.leer_notas(int(resto) if resto.isdigit() else 5)
    if orden in ('borrar_nota', 'borrar_ultima_nota'):
        return pc.borrar_ultima_nota()
    if orden in ('recordar', 'recordatorio'):
        return pc.recordar(resto)
    if orden == 'recordatorios':
        return pc.listar_recordatorios()
    if orden == 'captura':
        return pc.captura()
    if orden == 'bloquear':
        return pc.bloquear_pc()
    if orden == 'pantallas':
        if resto in ('', 'estado'):
            return 'Modo actual: %s (%d pantallas activas).' % (pc.modo_pantallas(), pc.cantidad_pantallas())
        if resto == 'confirmar':
            return pc.confirmar_pantallas()
        if resto in ('volver', 'revertir'):
            return pc.volver_pantallas()
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'config.json'), encoding='utf-8') as f:
                confirmar = bool(json.load(f).get('pantallas_confirmar', False))
        except Exception:
            confirmar = False
        if not confirmar:       # 29-10: sin "¿Lo dejo así?" (pedido del usuario); volver: "pantallas volver"
            return pc.pantallas(resto)[1]
        cambio, texto = pc.pantallas(resto, segundos_revertir=PLAZO_CLI)
        if cambio:      # vigilante aparte: vuelve solo si nadie confirma
            pyw = os.path.join(os.path.dirname(sys.executable), 'pythonw.exe')
            subprocess.Popen([pyw if os.path.exists(pyw) else sys.executable, os.path.abspath(__file__),
                              '_vigilar_pantallas'], creationflags=0x08000000 | 0x00000008, close_fds=True)
            texto += (' Pregúntale al usuario "¿Lo dejo así?"; si dice que sí, ejecuta "pantallas confirmar" '
                      '(si no, en %d segundos vuelve sola al modo anterior).' % PLAZO_CLI)
        return texto
    if orden in ('ventana', 'mover_ventana'):
        partes = resto.rsplit(None, 1)
        if len(partes) < 2:
            return 'Uso: ventana <qué> <1|2|otra>'
        destino = {'1': 'principal', 'principal': 'principal', '2': 'secundaria', 'secundaria': 'secundaria'}.get(
            partes[1].lower(), 'otra')
        return pc.mover_ventana(partes[0], destino)
    if orden == 'modo_lugar':          # 11-11: "modo escritorio" / "modo acostado"
        resto = resto.lower()
        if resto not in pc.MODOS_LUGAR:
            return 'Uso: modo_lugar escritorio|acostado'
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'config.json'), encoding='utf-8') as f:
                cfg = json.load(f)
        except Exception:
            cfg = {}
        return pc.modo_lugar(resto, cfg.get('salidas_apodos') or {}, cfg.get('modo_%s_salida' % resto) or None)[2]
    if orden == '_vigilar_pantallas':
        return 'revertido' if pc.vigilar_pantallas() else 'confirmado'
    if orden in ('papelera', 'reciclar'):
        return a_la_papelera(resto)
    if orden in ('programas', 'tareas', 'procesos', 'consumo', 'cerrar', 'cerrar_forzar', 'forzar', 'forzar_cierre'):
        return administrador_tareas(orden, resto)
    if orden in ('lol_voces', 'voces_lol'):
        return 'Las voces del LoL no están disponibles en esta versión.'
    return 'Orden desconocida: %s\n%s' % (orden, __doc__)


def administrador_tareas(orden, resto):
    """24-10: programas / consumo [x] / cerrar <x[, y]> / cerrar_forzar <x> (tareas.py). El guardia ya clasificó la
 orden (lo delicado llega aquí solo después del "sí" del usuario); aquí se vuelve a revisar lo prohibido con los
 procesos reales."""
    import re
    import tareas
    if orden in ('programas', 'tareas', 'procesos'):
        return tareas.listar()
    if orden == 'consumo':
        return tareas.consumo_de(resto) if resto else tareas.consumo()
    resto = resto.replace('--si', '').strip()
    forzar = orden != 'cerrar'
    partes = [p for p in re.split(r'\s*,\s*|\s+y\s+', resto) if p.strip()]
    if not partes:
        return 'Dime qué programa cerrar: cerrar <programa>.'
    if len(partes) == 1 and re.match(r'^(todo|todo lo que no uso)$', pc.normalizar(partes[0])):
        d = tareas.preguntar_todo()
        datos = d.get('pendiente')
        return tareas.ejecutar(dict(datos, confirmado=True))['texto'] if datos else d['texto']
    d = tareas.pedir_cerrar(partes, forzar, registrar=False)     # el guardia ya anotó y preguntó lo que tocaba
    if d.get('delegar') == 'brave':
        return 'Para Brave usa: navegador cerrar (pregunta antes).'
    if d.get('delegar') == 'youtube':
        return pc.cerrar_app_youtube()
    if d.get('nada'):
        return 'No encontré "%s" abierto.' % resto
    datos = d.get('hacer') or d.get('pendiente')
    if not datos:
        return d.get('texto') or 'No hice nada.'
    r = tareas.ejecutar(dict(datos, confirmado=bool(d.get('pendiente'))))
    texto = r['texto']
    if r.get('pendiente'):
        nombres = ', '.join(o['nombre'] for o in r['pendiente']['objetivos'])
        texto = re.sub(r'\s*¿[^?]*\?[^.]*\.?\s*$', '', texto) + \
            (' Si el usuario quiere forzarlo, usa: cerrar_forzar %s (el guardia le pregunta).' % nombres)
    return texto


def brave_dev(args):
    """Modo desarrollador de Brave para Claude (control total). El guardia ya clasificó la orden (hook PreToolUse:
 lo delicado llega aquí solo después de la confirmación en voz alta); aquí se vuelve a revisar lo prohibido con la
 página real, y la extensión lo revisa una tercera vez."""
    import re
    import brave_ext
    import brave_seguridad as seg
    sub = pc.normalizar(args[0]) if args else 'estado'
    resto = ' '.join(args[1:]).strip()
    sin_ext = ('La extensión de Claude en Brave no responde (no está instalada o Brave está cerrado). Para lo básico usa '
               '"navegador <orden>"; leer, clic, escribir y enviar necesitan la extensión.')
    if sub in ('mover_pestana', 'mover pestana', 'mover'):           # 16-11: brave_dev mover_pestana <pestaña|activa> <destino>
        partes = [pc.normalizar(a) for a in args[1:]]
        destinos = {'aqui': 'aqui', 'aca': 'aqui', 'esta': 'aqui', '1': 'principal', 'principal': 'principal',
                    '2': 'secundaria', 'secundaria': 'secundaria', 'otra': 'otra', 'claude': 'claude'}
        destino = destinos.get(partes[-1]) if partes else None
        if not destino:
            return 'Uso: brave_dev mover_pestana <pestaña o "activa"> <aqui|1|2|otra|claude>'
        consulta = ' '.join(partes[:-1]).strip()
        if consulta in ('', 'activa', 'esta', 'actual'):
            consulta = ''
        elif consulta in ('todas', 'todo', 'brave'):
            consulta = '*todas*'
        d = pc.mover_pestana(consulta, destino)
        if d.get('pendiente'):
            return d['texto'] + ' (Pregúntale al usuario cuál y repite la orden con un nombre más exacto.)'
        return d['texto']
    if sub in ('bajar', 'subir', 'inicio', 'final', 'atras', 'adelante', 'recargar'):
        r = brave_ext.pagina(sub, int(resto) if resto.isdigit() else 1)
        return r if r is not None else pc.pagina(sub, int(resto) if resto.isdigit() else 1)
    if not brave_ext.disponible():
        if sub == 'ir':
            return pc.abrir_aqui(resto)
        return sin_ext
    if sub == 'estado':
        p = brave_ext.pestana_activa() or {}
        return 'La extensión de Claude responde. Pestaña activa: "%s" (%s).' % ((p.get('titulo') or '')[:80],
                                                                           seg.host_de(p.get('url') or ''))
    if sub in ('leer', 'resumir'):
        d, error = brave_ext._texto_pagina()
        if error:
            return error
        return seg.envolver_no_confiable(d['texto'][:8000], d.get('url'), d.get('titulo'))
    if sub == 'buscar':
        return brave_ext.preparar('buscar', resto)['texto']
    if sub == 'ir':
        if re.match(r'^https?://', resto, re.I):
            decir, url = seg.host_de(resto), resto
        else:
            decir, url = pc.sitio(resto)
        if not url:
            return 'No encontré la página de %s.' % resto
        m = seg.motivo_url(url)
        if m:
            brave_ext._registrar('niega', 'prohibida', 'ir a ' + url, m)
            return 'No lo hice: está prohibido por seguridad (%s). Díselo al usuario en una frase.' % m
        return brave_ext.navegar(url, decir, nombrado=True) or pc.abrir_aqui(resto)
    if sub in ('clic', 'click', 'clic_enviar', 'click_enviar'):
        d = brave_ext.preparar('clic', resto)
    elif sub == 'escribir':
        campo = args[1] if len(args) > 1 else ''
        texto = ' '.join(args[2:]).strip() if len(args) > 2 else ''
        if not texto:
            return 'Uso: brave_dev escribir "<campo>" "<texto>"'
        d = brave_ext.preparar('escribir', (texto, campo, False))
    elif sub == 'enviar':
        d = brave_ext.preparar('enviar')
    else:
        return 'No conozco la orden "%s" de brave_dev.' % sub
    if 'pend' not in d:
        return d.get('texto') or 'No pude hacerlo.'
    pend = d['pend']
    if sub in ('clic', 'click') and pend['nivel'] == 'muy_delicada':
        return ('Ese botón envía o publica algo: no lo apreté. Si el usuario lo pidió, usa "brave_dev clic_enviar %s" '
                '(pide 2 confirmaciones).' % resto)
    return brave_ext.ejecutar_confirmado(dict(pend, origen_cli=True))


def a_la_papelera(ruta):
    """Manda a la papelera de Windows (SHFileOperationW con FOF_ALLOWUNDO: se puede recuperar). Nunca borra
 para siempre: si el disco no tiene papelera, Windows avisa antes (FOF_WANTNUKEWARNING)."""
    import ctypes
    import glob
    from ctypes import wintypes
    ruta = os.path.expandvars(os.path.expanduser(ruta.strip().strip('"\'')))
    if not ruta:
        return 'Falta la ruta de lo que hay que mandar a la papelera.'
    ruta = os.path.abspath(ruta)
    try:
        import guardia
        motivo = guardia.zona_prohibida(ruta)
    except Exception:
        motivo = 'no pude revisar la ruta con el guardia'
    if motivo:
        return 'No lo hice: está prohibido %s.' % motivo
    rutas = sorted(glob.glob(ruta)) if any(c in ruta for c in '*?') else ([ruta] if os.path.exists(ruta) else [])
    if not rutas:
        return 'No encontré "%s".' % ruta

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [('hwnd', wintypes.HWND), ('wFunc', wintypes.UINT), ('pFrom', wintypes.LPCWSTR),
                    ('pTo', wintypes.LPCWSTR), ('fFlags', ctypes.c_ushort), ('fAnyOperationsAborted', wintypes.BOOL),
                    ('hNameMappings', ctypes.c_void_p), ('lpszProgressTitle', wintypes.LPCWSTR)]
    FO_DELETE, FOF_SILENT, FOF_NOCONFIRMATION, FOF_ALLOWUNDO, FOF_NOERRORUI, FOF_WANTNUKEWARNING = \
        3, 0x4, 0x10, 0x40, 0x400, 0x4000
    op = SHFILEOPSTRUCTW(None, FO_DELETE, '\0'.join(rutas) + '\0\0', None,
                         FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI | FOF_WANTNUKEWARNING,
                         False, None, None)
    r = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if r != 0 or op.fAnyOperationsAborted:
        return 'No pude mandarlo a la papelera (código %s).' % r
    quedan = [p for p in rutas if os.path.exists(p)]
    if quedan:
        return 'Mandé %d a la papelera, pero %d no se pudieron.' % (len(rutas) - len(quedan), len(quedan))
    if len(rutas) == 1:
        return 'Listo, mandé "%s" a la papelera (se puede recuperar).' % os.path.basename(rutas[0])
    return 'Listo, mandé %d archivos a la papelera (se pueden recuperar).' % len(rutas)


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    print(main(sys.argv[1:]), flush=True)
    hilo = getattr(pc, '_FRENTE', {}).get('hilo')       # 24-10: que alcance a traer la ventana antes de salir
    if hilo is not None:
        hilo.join(8)
