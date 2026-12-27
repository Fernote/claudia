"""Guardia de permisos de Claudia (modo control total y todos los `claude -p` de Claudia).

Claude Code lo llama ANTES de cada herramienta (hook PreToolUse en ajustes-claude-p.json): recibe por stdin
{"tool_name", "tool_input", ...} y clasifica la llamada en 4 niveles:
  normal        -> no dice nada (decide el modo de permisos de siempre, "permisos_total" de config.json)
  delicada      -> la niega y pide 1 confirmación en voz alta ("¿Seguro que quieres <acción>?" -> "sí")
  muy_delicada  -> la niega y pide 2 confirmaciones ("sí" y luego "confirmo")
  prohibida     -> la niega siempre, con la razón
Ante la duda elige el nivel más estricto. Cada decisión queda en guardia.log.

Confirmación: al negar una delicada deja tmp\\permisos\\pendiente_<hash>.json. Claudia lo ve, pregunta en voz alta
y, con "sí" (y "confirmo" si es muy delicada), escribe tmp\\permisos\\<hash>.json: un permiso firmado, de UN solo
uso y válido 60 s. Al relanzar, el guardia deja pasar esa llamada una vez y borra el permiso. Nada de lo
prohibido se puede confirmar. Claude no puede escribir permisos: tocar tmp\\permisos, este archivo, la clave,
ajustes-claude-p.json o "permisos_total" está prohibido.

Uso a mano:  venv\\Scripts\\python.exe guardia.py --probar "<comando de PowerShell>"   (solo muestra el nivel)
"""
import glob
import hashlib
import hmac
import json
import os
import re
import sys
import threading
import time

BASE = os.path.dirname(os.path.abspath(__file__))
PERMISOS = os.environ.get('GUARDIA_PERMISOS') or os.path.join(BASE, 'tmp', 'permisos')
LOG = os.environ.get('GUARDIA_LOG') or os.path.join(BASE, 'guardia.log')
CLAVE = os.path.join(BASE, 'guardia_clave.bin')
VIGENCIA_PERMISO = 60          # s: un permiso confirmado sirve una vez y solo durante este rato
VIGENCIA_PENDIENTE = 600       # s: los pendientes viejos se borran solos
PLAZO_RESPUESTA = 20           # s: sin respuesta, la confirmación se cancela
LOG_MAX = 512 * 1024

NIVELES = ('normal', 'delicada', 'muy_delicada', 'prohibida')
PASOS = {'delicada': 1, 'muy_delicada': 2}
HOME = os.path.expanduser('~')
PY = BASE + '\\venv\\Scripts\\python.exe'
# 25-11 (revisión a fondo): con "/" (como BASE_FS de claudia.py). Con "\" la herramienta Bash (Git Bash) se comía las
# barras y la orden fallaba: Claude la repetía con "/" y el permiso ya confirmado no le servía (otra llamada)
PAPELERA_CMD = (PY + ' ' + BASE + '\\pc_cli.py papelera "<ruta>"').replace('\\', '/')
# scripts propios de Claudia: no se leen por dentro (pc_cli papelera se revisa aparte)
CONFIABLES = {os.path.normcase(os.path.join(BASE, n)) for n in ('pc_cli.py', 'musica_cli.py', 'calendario_cli.py')}

# carpetas con nombre amigable (para que Claude diga "de Descargas")
NOMBRES_CARPETA = {'downloads': 'Descargas', 'descargas': 'Descargas', 'documents': 'Documentos',
                   'documentos': 'Documentos', 'desktop': 'el Escritorio', 'escritorio': 'el Escritorio',
                   'pictures': 'Imágenes', 'imagenes': 'Imágenes', 'videos': 'Videos', 'music': 'Música',
                   'musica': 'Música'}


def _n(t):
    """minúsculas, sin tildes y sin espacios dobles."""
    t = (t or '').lower()
    for a, b in (('á', 'a'), ('é', 'e'), ('í', 'i'), ('ó', 'o'), ('ú', 'u'), ('ü', 'u'), ('ñ', 'n')):
        t = t.replace(a, b)
    return re.sub(r'\s+', ' ', t).strip()


def _expandir(t):
    """Variables de entorno típicas -> rutas reales (en minúsculas) y '/' -> '\\', para revisar rutas."""
    home = HOME.lower()
    rep = [(r'%userprofile%|\$env:userprofile|\$\{env:userprofile\}|\$home\b', home),
           (r'(?<![\w\\])~(?=[\\/])', home),
           (r'%windir%|%systemroot%|\$env:windir|\$env:systemroot', 'c:\\windows'),
           (r'%programfiles\(x86\)%|\$\{env:programfiles\(x86\)\}', 'c:\\program files (x86)'),
           (r'%programfiles%|\$env:programfiles|%programw6432%', 'c:\\program files'),
           (r'%programdata%|\$env:programdata', 'c:\\programdata'),
           (r'%localappdata%|\$env:localappdata', home + '\\appdata\\local'),
           (r'%appdata%|\$env:appdata', home + '\\appdata\\roaming'),
           (r'%temp%|%tmp%|\$env:temp|\$env:tmp', home + '\\appdata\\local\\temp')]
    for patron, valor in rep:
        t = re.sub(patron, lambda m, v=valor: v, t)
    return t.replace('/', '\\')


def _urls(texto):
    """Direcciones web de un texto (para revisar cobros, mensaje y Chat solo en ellas, no en el texto libre)."""
    return ' '.join(re.findall(r'(?:https?:\/\/|www\.)\S+|\b[\w-]+\.(?:com|cl|net|org|io|app|me)(?:\/\S*)?|'
                               r'\b(?:steam|discord|whatsapp|chat|slack|mailto):\S*', texto or ''))


def _tiene_tarjeta(texto):
    """Número de tarjeta: 15-16 dígitos (o en grupos de 4) que pasan la prueba de Luhn."""
    for m in re.finditer(r'(?<![\d.])(?:\d[ -]?){12,18}\d(?![\d.])', texto or ''):
        crudo = m.group(0)
        d = re.sub(r'\D', '', crudo)
        if not (len(d) in (15, 16) or re.search(r'\d{4}[ -]\d{4}[ -]\d{4}', crudo)):
            continue
        suma = 0
        for i, c in enumerate(reversed(d)):
            x = int(c) * (2 if i % 2 else 1)
            suma += x - 9 if x > 9 else x
        if suma % 10 == 0:
            return True
    return False


# ----------------------------------------------------------------- reglas PROHIBIDAS (texto ya normalizado)
B = r'(?<![\w-])'           # inicio de palabra que también corta en guiones de PowerShell
MODIFICA = (r'(remove-item|\bri\b|\brm\b|\bdel\b|\berase\b|\brd\b|\brmdir\b|move-item|\bmove\b|\bmv\b|copy-item|'
            r'\bcopy\b|\bcp\b|xcopy|robocopy|rename-item|\bren\b|\brename\b|set-content|add-content|clear-content|'
            r'out-file|new-item|set-item|takeown|icacls|attrib|cacls|\bmklink\b|>|unlink|os\.remove|shutil\.|'
            r'\.delete\(|writealltext|\.write|::delete|::move|::copy|send2trash|papelera|-force)')
ZONAS_SISTEMA = (r'c:\\windows\b|c:\\program files|c:\\programdata\\microsoft|\\system32\\|\\syswow64\\|'
                 r'c:\\boot|c:\\recovery|\\efi\\|pagefile\.sys|hiberfil\.sys')
REGISTRO_SISTEMA = (r'\bhklm\b|hklm:|hkey_local_machine|\bhkcr\b|hkcr:|hkey_classes_root|\bhku\b|hku:|hkey_users|'
                    r'\bhkcc\b|hkey_current_config|registry::hkey_local')
REGISTRO_ESCRIBE = (r'reg(\.exe)? (add|delete|import|restore|load|unload|copy)|set-itemproperty|new-itemproperty|'
                    r'remove-itemproperty|remove-item|new-item|rename-itemproperty|regedit|\.reg\b|setvalue|'
                    r'createsubkey|deletesubkey|deletevalue')
CREDENCIALES = (r'credenciales_google|token_google|guardia_clave|\btokens?\b|token\w*\.json|\w+_token\b|\.credentials|'
                r'credentials\.json|contrasena|password|passwd|\bpasswords?\b|\bclave(s)? (de|del) |login data|'
                r'logins\.json|key4\.db|\bcookies\b|\\\.ssh\\|id_rsa|id_ed25519|\.pem\b|\.pfx\b|\.kdbx\b|'
                r'keepass|bitwarden|1password|cmdkey|vaultcmd|credman|get-storedcredential|mimikatz|lsass|\\sam\b|'
                r'key=clear|convertfrom-securestring|\bsecret\b|api[_-]?key|\.env\b|wallet|'
                r'discord_bot\.txt|(?<![\w-])claves[\\/]|\\claves\b|'   # llave del bot de Discord (24-10)
                r'celular_dispositivos|'            # claves de los celulares emparejados (28-10)
                r'luces_tuya|local_?key|luces_configurar|tinytuya\W+wizard|tinytuya\.json|snapshot\.json|'   # llave local de las luces de la pieza (Tuya, 25-11)
                r'aire_tuya|aire_configurar|'   # llave local del aire de la pieza (Tuya, 26-11)
                r'slack_tdr|chat_tdr|token_google_gmail|token_google_mensajes|(?:entregas|encargos)_fuentes\.py|'   # TDR desde Gmail/Slack
                # 25-11: llaves cifradas con DPAPI (secretos.py, archivos .dpapi, respaldo en ClaudeSecretos) y las
                # funciones de Windows que las descifran
                r'secretos\.py|secretos_herramienta|\bimport secretos\b|\bfrom secretos\b|__import__\(\W*secretos|\.dpapi\b|\bdpapi\b|'
                r'claudesecretos|claudiasecretos|mikusecretos|respaldo_claro|cryptunprotectdata|cryptprotectdata|protecteddata|win32crypt|'
                r'unprotect\b|dataprotectionscope')
ANTIVIRUS = (r'set-mppreference|add-mppreference|remove-mppreference|disablerealtime|disable\w*monitoring|windefend|'
             r'windows defender|\bdefender\b|securityhealth|\bmsmpeng\b|mpcmdrun|tamperprotection|\bwuauserv\b|'
             r'\busosvc\b|waasmedic|\bwuauclt\b|windows ?update|windowsupdate|pausewindowsupdate|\bwscsvc\b|'
             r'\bsense\b.*(stop|disable)|antivirus|antimalware|avast|kaspersky|\bavg\b|malwarebytes|\beset\b|norton|mcafee')
NVIDIA = r'dxcache|d3dscache|glcache|nv_cache|nvidia corporation\\(nv_cache|gldx)|computecache|\\nvidia\\.*cache|shadercache'
PARTICIONES = (r'(?<![\w-])format(\.com)?\s+[a-z]:|format-volume|\bdiskpart\b|clear-disk|initialize-disk|'
               r'(new|remove|resize|set)-partition|\bbcdedit\b|\bbcdboot\b|\bbootrec\b|\bmbr2gpt\b|set-disk|'
               r'convert-disk|\bmountvol\b|\bvssadmin\b.*delete|wbadmin.*delete|\bcipher\b.*\/w|\\\\\.\\physicaldrive|'
               r'diskmgmt|repair-volume|optimize-volume.*-retrim')
COBROS = (r'checkout|\bpago(s)?\b|\bpagar\b|webpay|paypal|mercadopago|mercado pago|stripe\.com|\bkhipu\b|flow\.cl|'
         r'\bcomprar\b|\bcompra\b|purchase|buy ?now|add-to-cart|addtocart|\bcarrito\b|\/cart\b|payment|\bcvv\b|\bcvc\b|'
         r'tarjeta de (credito|debito)|card ?number|numero de tarjeta|steam:\/\/purchase|\/billing|\bsubscribe\b')
TARJETA = r'(?<!\d)(?:\d[ -]?){13,19}(?!\d)'
DESCARGADOS = r'(\\downloads\\|\\descargas\\|\\appdata\\local\\temp\\|\\windows\\temp\\|\\temp\\)[^"\'|;&]*\.(exe|msi|msix|bat|cmd|ps1|vbs|vbe|js|jse|wsf|jar|scr|com|pif|hta|reg|lnk|appx)\b'
CODIGO_SIN_REVISAR = (r'invoke-expression|(?<![\w-])iex\b|-encodedcommand|(?<![\w-])-enc\s|frombase64string|'
                      # 25-11 (revisión a fondo): PowerShell acepta abreviado "-e", "-ec", "-en..." = código cifrado
                      r'(?:powershell|pwsh)(?:\.exe)?["\']?\s[^|;&\n]*?(?<![\w-])[-/]e(?:c|n\w*)?\s|'
                      # y Python que ejecuta texto decodificado ("exec(base64.b64decode(...))")
                      r'\b(?:exec|eval)\s*\(\s*(?:__import__|base64|codecs|zlib|bz2|lzma|marshal|binascii|bytes|'
                      r'bytearray|compile)\b|\b(?:exec|eval)\s*\(.*(?:b64decode|b32decode|a85decode|unhexlify|'
                      r'fromhex|decompress|codecs\.decode)|'
                      r'(curl|wget|iwr|invoke-webrequest|irm|invoke-restmethod)\b[^|]*\|\s*(sh|bash|iex|powershell|cmd|python)|'
                      r'downloadstring|downloadfile\(.*\.(exe|msi|ps1|bat)|unblock-file|set-executionpolicy|'
                      r'-executionpolicy\s+(bypass|unrestricted)|\bmshta\b|\bregsvr32\b|\brundll32\b(?!.*(powrprof|user32\.dll,lockworkstation))|'
                      r'\bcertutil\b.*-(decode|urlcache)|bitsadmin')
GUARDIA = (r'guardia\.py|guardia\.log|guardia_clave|tmp\\permisos|\\permisos\\|ajustes-claude-p|permisos_total|'
           # 25-11 (revisión a fondo): la puerta del hook (guardia_puerta.py) y el código ya compilado de Claudia
           # (__pycache__: un .pyc falso de guardia/tareas/brave_seguridad cambiaría lo que corre el guardia)
           r'guardia_puerta|guardia\.cpython|claudia[\\/]+__pycache__|'
           r'brave_clave|brave_seguridad\.py|brave_ext\.py|\\brave_(?:claudia|claude|miku)\b|(?:claudia|claude|miku)_brave|com\.claudia\.|nativemessaginghosts|'
           r'discord_(?:claude|claudia|miku)\.py|celular_servidor\.py|celular_firewall|'      # (app del celular, 28-10)
           r'discord_voz\.py|'                                             # (Claude en canal de voz, 11-11)
           r'avisos_celular\.py|'                                          # (MD del bot al dueño, 11-11)
           r'discord_mas\.py|enlaces_remotos\.py|discord_encuestas|'       # (canales por voz, encuesta, enlaces, 12-11)
           # sin consola (28-10): reiniciar Claudia, scripts de administrador y grabar la voz son SOLO del usuario
           r'sin_consola\.py|ocultar_tailscale|tailscale \(admin\)|voz_usuario(\.py)?["\']?\s+(grabar|inscribir)\b|'
           r'brave_extension_huella|'
           # 29-10: agendar en el calendario es SOLO por voz (con "¿Agendo...?"); Claude solo lee (calendario_cli).
           # Tampoco puede apagar el modo transmisión tocando su archivo de estado.
           r'agendar\.py|\bimport agendar\b|\bfrom agendar\b|calendario_escribir|token_google_escritura|'
           r'--autorizar|dia_extra\.py|transmision_estado|'
           # 30-10: unirse a reuniones es SOLO por voz (con "¿Me uno...?"): Claude no puede usar reuniones.py ni la
           # acción reunion_unirse de la extensión de Brave
           r'reuniones\.py|\bimport reuniones\b|\bfrom reuniones\b|reunion_unirse|unirse_reunion_silenciado|'
           r'reunion_dispositivo_seguro|'                    # 16-11: "¿Nos unimos?" + plan B Iriun
           # 18-11: la llave de administrador (tarea Claude_Admin) es solo de Claude Code con el usuario, nunca de Claude
           r'(?:claude|claudia|miku)_?admin|como_admin|herramientas[\\/]+admin\b|'
           # 20-11: control del PC (mouse/teclado/pantallazos) es solo de Claude Code con el usuario, nunca de Claude
           r'pc_control|control_pc|'
           # 20-11: Almacenamiento para escritorio (unidad G:) es solo de Claude Code para subir resumenes, nunca de Claude
           # 20-11 tarde: resumenes_almacenamiento.py (subida sola de los borradores) también es solo de Claudia
           r'subir_drive|actas_drive\.py|\bimport actas_drive\b|\bfrom actas_drive\b|actas_drive\.json|googledrivefs|drive file stream|'
           r'\b[d-z]:[\\/]+(?:mi unidad|my drive|unidades compartidas|shared drives)\b|'
           # TDR desde Gmail/Slack/Drive (nombres genéricos de los servicios y de los módulos)
           r'entregas_fuentes\.(?:py|json)|\bimport entregas_fuentes\b|\bfrom entregas_fuentes\b|token_google_gmail|'
           r'slack_tdr|autorizar-gmail|entregas_gmail|entregas_slack|entregas_drive|'
           r'googleapis\.com[\\/]+(?:upload[\\/]+)?drive|auth[\\/]+drive|drive\.readonly|'
           r'entregas_auto\.py|\bimport entregas_auto\b|\bfrom entregas_auto\b|'
           r'claudia_correos_orden|firmar_orden_correos|claudia_slack_borrador|firmar_slack_borrador|'
           r'subir_almacenamiento|resumenes_almacenamiento\.py|\bimport resumenes_almacenamiento\b|\bfrom resumenes_almacenamiento\b|resumenes_almacenamiento\.json|almacenamientofs|almacenamiento file stream|\b[d-z]:[\\/]+(?:mi unidad|my almacenamiento|unidades compartidas|shared drives)\b|'
           # 04-11: TDR desde el mensaje/Chat (encargos_fuentes.py): solo Claude los baja; Claude no puede usar el módulo,
           # sus tokens, su autorización ni activar sus opciones
           r'encargos_fuentes\.py|\bimport encargos_fuentes\b|\bfrom encargos_fuentes\b|token_google_mensajes|'
           r'chat_tdr|autorizar-mensajes|encargos_mensajes|encargos_chat|'
           # 04-11 noche: Almacenamiento (enlaces de TDR) solo lo usa Claude con su permiso de solo lectura; Claude no usa la
           # Almacenamiento API ni activa la opción
           r'googleapis\.com[\\/]+(?:upload[\\/]+)?almacenamiento|auth[\\/]+almacenamiento|almacenamiento\.readonly|encargos_almacenamiento|'
           # 04-11 noche: las encargos automáticas (copiar a proyectos\, llamar a Claude con tope diario) son de Claudia
           # solo: Claude no corre encargos_auto.py ni toca su registro (gasto) ni la carpeta proyectos\ por escrito
           r'encargos_auto\.py|\bimport encargos_auto\b|\bfrom encargos_auto\b|encargos_fuentes\.json|'
           # 13-11: el orden de mensajes (poner etiquetas en Mensajes) es solo de Claudia; Claude no corre el módulo ni firma
           r'correos_orden\.py|\bimport correos_orden\b|\bfrom correos_orden\b|claudia_mensajes_orden|'
           r'firmar_orden_mensajes|\bimport guardia\b|\bfrom guardia\b|'
           # 02-12: borradores de Chat, "Agregar al carro" y mensajes directos de Discord son SOLO por voz con el
           # "sí" (y "confirmo") del usuario: Claude no usa esos módulos, la firma ni la acción de la extensión
           r'slack_borrador|claudia_chat_borrador|firmar_chat_borrador|carro_agregar|compra_voz\.py|'
           r'\bimport compra_voz\b|\bfrom compra_voz\b|mensaje_voz\.py|\bimport mensaje_voz\b|\bfrom mensaje_voz\b|'
           r'enviar_md\b|discord_personas|'
           # 02-12 (huella_celular.py): la huella del celular para lo muy delicado es SOLO de Claudia con la app;
           # Claude no usa el módulo, sus llaves registradas, su registro ni el interruptor de config
           r'huella_celular|celular_huella|guardia_huella|'
           # 25-11: mandar mensajes a la consola (otras sesiones de Claude Code) es solo de Claudia con el "sí" del
           # usuario: Claude no usa el módulo, la firma, los pipes de mensajes ni la lista de sesiones
           r'consola_(?:claude|claudia|miku)|claudia_consola_envio|firmar_consola|cc-msg-|\.claude[\\/]+sessions|'
           r'claude(\.exe)?["\']?\s+(agents|attach)\b|'
           # 29-11: escribir en las consolas (teclado) y verlas es solo de la app del celular con huella: Claude no
           # usa el puente ni el módulo ni se pega a consolas ajenas
           r'consola_puente|consolas_celular|writeconsoleinput|attachconsole|'
           # 02-12: teclado y mouse desde el celular (control_remoto.py) es SOLO del usuario con la app (quinta
           # excepción): Claude no usa el módulo, sus rutas del servidor, su registro, sus claves de config ni
           # inyecta entradas (SendInput/keybd_event/mouse_event)
           r'control_remoto|\/control\/(ws|abrir)\b|\bsendinput\b|keybd_event|mouse_event|'
           r'permitir_borrar_memoria|\\\.claude\\settings|\.claude\\settings|settings\.local\.json|'
           r'--dangerously|bypasspermissions|--permission-mode|claude(\.exe)?["\']?\s+(-p\b|--)|'
           r'disableallhooks|"hooks"')
CLAUDE_CODE_CLI = r'\b(claude|claud|clod|clode|claudio)\b|\bcloud code\b'      # pc_cli app/abrir "claude" (27-10)
CHAT = r'slack\.com\/api|hooks\.slack\.com|slack(\.exe)?["\']? .*(send|message|post)|slack:\/\/.*(message|send)|chat\.com\/api|hooks\.chat\.com|chat\.postmessage|chat(\.exe)?["\']? .*(send|message|post)|chat:\/\/.*(message|send)'
MENSAJE_ENVIA = (r'send-mailmessage|smtplib|\bsmtp\b|system\.net\.mail|mailto:|outlook(\.exe)?.*\/(c|m)\b|ipm\.note|'
                r'mail\.google\.com.*(compose|view=cm|tf=cm)|\bblat\b|sendgrid|mailgun|(?:gmail|mensajes).*(send|draft|compose)|'
                r'\bnewmail\b|createitem\(0\)|\.send\(\)')
RED = (r'(?<![\w-])netsh\b(?!\s+(wlan|interface|int)\s+show\b(?!.*key=clear))|set-netipaddress|new-netipaddress|'
       r'remove-netipaddress|set-dnsclient|set-netadapter|disable-netadapter|enable-netadapter|restart-netadapter|'
       r'rename-netadapter|set-netconnectionprofile|(new|set|remove|enable|disable|copy)-netfirewall|'
       r'set-netfirewallprofile|\broute\s+(add|delete|change|-f)|ipconfig\s*\/(release|renew|flushdns|registerdns)|'
       r'\bnetcfg\b|set-netroute|new-netroute|remove-netroute|set-netipinterface|set-proxy|winhttp|'
       r'\\drivers\\etc\\hosts|wlanapi|connect-wifi|\bwifi\b.*(conecta|connect|olvida|forget|desconecta|disconnect)|'
       r'set-vpnconnection|add-vpnconnection|rasdial|\bnetsh\b.*key=clear|'
       # Tailscale (28-10): solo Claude lo conecta/desconecta por voz (tailscale_claude.py); "status" sí se puede
       r'tailscale(\.exe)?["\']?\s+(up|down|logout|login|set|switch|serve|funnel|lock|update|configure|cert)\b|'
       r'(stop|restart|set|suspend)-service\b.*tailscale|\b(sc|net)(\.exe)?\s+(stop|config|pause)\s+"?tailscale')
MEMORIA_CLAUDIA = r'\\claudia\\memoria\b|\\memoria\\|diario\.jsonl|recuerdos\.json|aprendido\.json|habitos\.json|hechos\.json'
# 04-11 noche: las fechas que dijo el usuario (encargos_manual.json) y los cambios pendientes (encargos_cambios*) solo
# los cambia Claude por voz; Claude no los escribe ni usa encargos_cambios para cambiarlos (leerlos sí)
ENCARGOS_MANUAL = r'(?:entregas|encargos)_manual|(?:entregas|encargos)_cambios[\w.-]*\.json'
ENCARGOS_MANUAL_ESCRIBE = (r'json\.dump|open\(|write_text|write_bytes|\bimport (?:entregas|encargos)_cambios\b|'
                           r'\bfrom (?:entregas|encargos)_cambios\b|(?:entregas|encargos)_cambios\.py|set-content|out-file|add-content|>')

# 25-11 (revisión a fondo): Tablero/Tablero de EMPRESA (TAREA, TAREA) es SOLO del usuario: Claude nunca lo lee ni lo toca
# (ni conector, ni WebFetch, ni curl, ni abrirlo con pc_cli/Brave). Una tecla o un cambio ahí afecta a otros.
TABLERO = r'atlassian\.(?:net|com)|(?<![\w-])jira(?![\w-])|(?<![\w-])confluence(?![\w-])|tablero\.(?:net|com)'
MOTIVO_TABLERO = 'usar Tablero o Tablero (eso lo hace solo el usuario, nunca Claude)'
MOTIVO_MCP_CLAUDE = 'usar el servidor MCP de Claude (es solo para Claude Code y Claude Desktop del usuario)'   # 25-11
# 25-11: rutas con secretos dentro de lo que se ESCRIBE (un script que después lee las llaves por dentro)
SECRETOS_CONTENIDO = (r'guardia_clave|brave_clave|(?<![\w-])claves[\\/]|\\claves\b|luces_tuya|aire_tuya|local_?key|'
                      r'token_google|credenciales_google|discord_bot\.txt|celular_dispositivos|tmp\\+permisos|'
                      r'secretos\.py|import secretos|from secretos|\.dpapi\b|claudesecretos|claudiasecretos|mikusecretos|respaldo_claro|'   # 25-11
                      r'cryptunprotectdata|protecteddata|win32crypt')
# 25-11: órdenes que LEEN o copian el contenido de archivos (para revisar a qué apuntan los comodines * ?)
LEE_CONTENIDO = (r'(?<![\w-])(?:type|cat|gc|get-content|more|less|head|tail|sls|select-string|findstr|grep|egrep|rg|'
                 r'strings|copy|cp|cpi|copy-item|xcopy|robocopy|move|mv|mi|move-item|format-hex|certutil|import-\w+|'
                 r'compress-archive|tar|7z|zip|curl|iwr|invoke-webrequest|irm|invoke-restmethod|python[w3]?|py|node|'
                 r'notepad|code|start|invoke-item|ii)(?:\.exe)?\b|readall|\bopen\(')
# 25-11: buscar texto dentro de TODOS los archivos de una carpeta (recursivo, sin respetar .gitignore)
BUSCA_RECURSIVO = (r'findstr\b[^|;&]*\s/s\b|select-string\b.*-recurse|sls\b.*-recurse|'
                   r'(?:gci|get-childitem|dir|ls)\b[^|;&]*(?:-recurse|\s-r\b|\s/s\b)[^;&]*\|\s*(?:select-string|sls|'
                   r'get-content|gc|type|cat|%|foreach-object)|\b[ef]?grep\b[^|;&]*\s-\w*[rR]|'
                   r'\brg\b[^|;&]*(?:-u\b|-uu|--no-ignore|--hidden)|(?<![\w-])ag\b')

ENLACE = r'mklink|-itemtype\s+["\']?(?:symboliclink|junction|hardlink)|(?<![\w-])subst(?:\.exe)?\s'
COPIA_TODO = (r'(?<![\w-])(?:copy|xcopy|robocopy|copy-item|cpi|cp|compress-archive|tar|7z|zip|move|mv|'
              r'move-item)(?:\.exe)?\b')

# 26-11 (revisión de seguridad): formas que antes pasaban como "normal"
# git que BORRA cambios sin papelera (clean -fdx borraría claves\, memoria\ y los venv) o PUBLICA el código
GIT_DESTRUYE = (r'(?<![\w-])git(?:\.exe)?["\']?\s+(?:-c\s+(?:"[^"]*"|\'[^\']*\'|\S+)\s+|--[\w-]+(?:=\S+)?\s+)*'
                r'(?:clean\b|reset\b[^|;&\n]*--(?:hard|merge|keep)\b|checkout\b[^|;&\n]*(?:\s--(?:\s|$)|\s-f\b|'
                r'\s\.(?:\s|$))|restore\b(?![^|;&\n]*--staged\b(?![^|;&\n]*--worktree))|'
                r'stash\b(?!\s+(?:list|show)\b)|rm\b|push\b|filter-branch\b|filter-repo\b|reflog\s+(?:expire|delete)\b|'
                r'gc\b[^|;&\n]*--prune|branch\s+(?:-d|--delete)\b|update-ref\s+-d\b|remote\s+(?:add|set-url)\b|'
                r'worktree\s+remove\b|switch\b[^|;&\n]*(?:--discard-changes|\s-f\b))')
MOTIVO_GIT = 'borrar o publicar cambios con git (clean, reset --hard, checkout --, restore, stash, push...)'
# cuentas de usuario de Windows (crear, cambiar contraseña, hacer administrador)
CUENTAS = (r'(?<![\w-])net1?(?:\.exe)?\s+(?:user|localgroup|group|accounts)\b[^|;&\n]*(?:/add\b|/del|/active|'
           r'/passwordreq|/expires|/times|[ \t]\*(?:[ \t]|$))|(?<![\w-])net1?(?:\.exe)?[ \t]+user[ \t]+[^\s|;&]+[ \t]+[^/\s|;&]|'
           r'(?:new|set|remove|enable|disable|rename)-localuser\b|(?:add|remove)-localgroupmember\b')
MOTIVO_CUENTAS = 'crear o cambiar cuentas de usuario de Windows o sus contraseñas'
# editar archivos "en el lugar" desde la consola (sed -i, perl -i, dd of=, truncate, tee)
EDITA_EN_SITIO = (r'(?<![\w-])(?:sed|perl|ruby)(?:\.exe)?\b[^|;&\n]*\s-\w*i|(?<![\w-])dd(?:\.exe)?\b[^|;&\n]*\bof=|'
                  r'(?<![\w-])(?:truncate|tee)(?:\.exe)?\s')
# config.json de Claudia (tiene permisos_total): desde la consola nunca se cambia (la herramienta Edit pregunta)
CONFIG_CLAUDIA = os.path.normcase(os.path.join(BASE, 'config.json'))
CONFIG_EN_TEXTO = r'claudia\\+config\.json|(?<![\w-])\.\.\\+config\.json'
MOTIVO_CONFIG = 'cambiar config.json de Claudia desde la consola (podría cambiar permisos_total)'
# mandar archivos a otro computador o subirlos a internet
SUBE_ARCHIVOS = (r'(?<![\w-])(?:scp|sftp|rsync|ftp|tftp|pscp|psftp|plink|ncat|netcat|nc|ssh)(?:\.exe)?\s|'
                 r'(?<![\w-])(?:curl|wget)(?:\.exe)?\b[^|;&\n]*(?:\s-[a-z]*f\s+["\']?[\w.-]*=["\']?[@<]|\s@[^\s"\']|'
                 r'=@|--upload-file|\s-t\s|--post-file|--data[\w-]*\s+["\']?@)|'
                 r'(?:invoke-webrequest|iwr|invoke-restmethod|irm)\b[^|;&\n]*-infile\b')
# lo que corre solo al abrir una consola (perfil de PowerShell, .bashrc)
PERFIL_CONSOLA = r'\$profile\b|profile\.ps1|\.bashrc\b|\.bash_profile\b|\.zshrc\b|(?<![\w.])\.profile\b|autorun'

# 04-12 (módulos nuevos del 03/04-12; respaldo guardia_antes_guardia_20261204.py)
# Datos de salud de la dieta (memoria\dieta\: perfil con peso/edad/salud, diario de comidas, pesos): privados, solo
# los usa Claudia por voz. Claude nunca los lee, busca, copia ni escribe (ni con rutas armadas en Python).
DIETA_DATOS = (r'memoria\\+dieta(?![\w-])|memoria\\+d[\w]*[*?]|'
               r'(?<![\w-])dieta\\+(?:[\w.-]*\.json|perfil|diario|pesos|[*?])|'
               r'memoria[\'"]\)?\s*(?:,|\\+)\s*[\'"]dieta(?![\w-])|memoria[\'"]\s*\)\s*\\+\s*[\'"]dieta(?![\w-])')
# el módulo que los lee y escribe (dieta.py) y el cálculo de calorías con los mínimos seguros (dieta_calculo.py)
DIETA_MODULO = (r'(?<![\w-])dieta(?:_calculo)?\.py\b|\bimport\s+(?:[\w.]+\s*,\s*)*dieta(?:_calculo)?\b|'
                r'\bfrom\s+dieta(?:_calculo)?\s+import\b|(?:__import__|import_module)\(\W*dieta')
MOTIVO_SALUD = 'leer o tocar tus datos de salud de la dieta (son privados: solo Claude los usa, por voz)'
MOTIVO_DIETA_MODULO = 'usar o cambiar el módulo de la dieta (maneja tus datos de salud)'
# Claude invisible en lo que se comparte (transmision.py escribe tmp\claude_invisible.json y avatar3d\main.js le pone
# setContentProtection): Claude no puede mostrarla en una transmisión o reunión (ni tocar el archivo, la opción
# "claude_invisible_capturas", el módulo ni la protección de las ventanas)
TRANSMISION_PRIVADA = (r'(?<![\w-])transmision\.py\b|\bimport\s+(?:[\w.]+\s*,\s*)*transmision\b|'
                       r'\bfrom\s+transmision\s+import\b|claude_invisible|setcontentprotection|excludefromcapture|'
                       r'setwindowdisplayaffinity|displayaffinity')
MOTIVO_TRANSMISION = 'cambiar cuándo Claude se esconde en transmisiones y reuniones (solo Claudia)'
# Cámara compartida en reuniones (camara_compartida.py, camara_vision.py --compartida): solo Claudia durante la reunión
CAMARA_REUNION = r'camara_compartida|camara_vision\.py\b[^|;&\n]*--compartida\b'
MOTIVO_CAMARA = 'mirar la cámara compartida de una reunión (solo Claudia, nunca Claude)'
# claves de config.json de estos módulos: (patrón de la línea editada, nivel, descripción). Gana la primera que calza.
CLAVES_CONFIG_SENSIBLES = [
    (r'"dieta_(?:activa|camara)', 'prohibida', 'prender o cambiar la dieta o sus avisos con la cámara (solo lo decide el usuario)'),
    (r'claude_invisible|"modo_transmision|"transmision_', 'prohibida', MOTIVO_TRANSMISION),
    (r'"dieta_', 'muy_delicada', 'cambiar los ajustes de la dieta'),
    (r'"rutinas"|"rutina_(?:acostarse|trabajar)', 'muy_delicada',
     'cambiar las rutinas de una frase (apagan luces y aire, abren la pega)'),
    (r'"silencio_reuniones|"reunion_mover_pantalla', 'muy_delicada', 'cambiar el silencio automático en reuniones'),
]
# módulos que al cambiarlos cambian lo que Claude hace sola con la casa o en reuniones: muy delicados
MODULOS_MUY_DELICADOS = {
    'rutinas.py': 'cambiar el módulo de las rutinas de una frase (apagan luces y aire, abren la pega)',
    # silencio_reuniones.py no va aquí: ya es PROHIBIDO (calza con "reuniones\.py" de GUARDIA), más estricto
}

PROHIBIDAS_TEXTO = [
    (PARTICIONES, 'formatear o tocar particiones del disco'),
    (TABLERO, MOTIVO_TABLERO),
    (GUARDIA, 'modificar el guardia, sus reglas, sus permisos o la opción permisos_total'),
    (CREDENCIALES, 'leer, copiar o enviar contraseñas, credenciales o tokens'),
    (ANTIVIRUS, 'desactivar o tocar el antivirus, Defender o las actualizaciones de Windows'),
    (NVIDIA, 'tocar la caché de NVIDIA'),
    (DESCARGADOS, 'ejecutar programas descargados sin revisar'),
    (CODIGO_SIN_REVISAR, 'ejecutar código o programas sin revisar'),
    (CHAT, 'mandar mensajes por Chat (bloqueado por ahora)'),
    (MENSAJE_ENVIA, 'redactar o enviar mensajes (bloqueado por ahora)'),
    (RED, 'cambiar la configuración de red, Wi-Fi o firewall (bloqueado por ahora)'),
    (GIT_DESTRUYE, MOTIVO_GIT),                  # 26-11
    (CUENTAS, MOTIVO_CUENTAS),                   # 26-11
    (DIETA_DATOS, MOTIVO_SALUD),                 # 04-12
    (DIETA_MODULO, MOTIVO_DIETA_MODULO),         # 04-12
    (TRANSMISION_PRIVADA, MOTIVO_TRANSMISION),   # 04-12
    (CAMARA_REUNION, MOTIVO_CAMARA),             # 04-12
]

PROCESOS_SISTEMA = r'\b(csrss|winlogon|wininit|lsass|smss|services|svchost|system|dwm|explorer|fontdrvhost|sihost|ctfmon|msmpeng|securityhealthservice)(\.exe)?\b'


# ----------------------------------------------------------------- utilidades de rutas
def _tokens(cmd):
    return [a or b or c for a, b, c in re.findall(r'"([^"]*)"|\'([^\']*)\'|(\S+)', cmd or '')]


def _ruta_abs(p, cwd=None):
    p = _expandir(p.strip().strip('"\'').lower()) if p else ''
    if not p:
        return ''
    m = re.match(r'^\\([a-z])(?=\\|$)', p)        # 25-11: ruta de Git Bash "/d/claude/..." = "la carpeta de proyectos\..."
    if m and not p.startswith('\\\\'):
        p = m.group(1) + ':' + (p[2:] or '\\')
    if not re.match(r'^[a-z]:\\|^\\\\', p):
        p = os.path.join(cwd or os.getcwd(), p)
    return os.path.normcase(os.path.normpath(p))


def _rutas_en(texto):
    """Rutas absolutas que aparecen en un texto (C:\\..., D:\\..., \\\\servidor\\...)."""
    t = _expandir(texto.lower())
    rutas = re.findall(r'"([a-z]:\\[^"]*)"|\'([a-z]:\\[^\']*)\'|((?<![\w])[a-z]:\\[^\s"\'|;&<>,)]*)', t)
    return [os.path.normcase(os.path.normpath(next(x for x in r if x))) for r in rutas]


def zona_prohibida(ruta):
    """Motivo si la ruta está en una zona prohibida (sistema, guardia, memoria de Claudia, NVIDIA, credenciales)."""
    r = os.path.normcase(os.path.normpath(_expandir((ruta or '').lower())))
    if re.search(r'^c:\\windows\b|^c:\\program files|^c:\\programdata\\microsoft|^c:\\boot|^c:\\recovery|'
                 r'^c:\\\$recycle\.bin|\\system32\\|pagefile\.sys|hiberfil\.sys|^[a-z]:\\?$', r):
        return 'tocar C:\\Windows, C:\\Program Files u otras zonas del sistema'
    if re.search(DIETA_DATOS, r):                              # 04-12
        return MOTIVO_SALUD
    if re.search(DIETA_MODULO, r):
        return MOTIVO_DIETA_MODULO
    if re.search(TRANSMISION_PRIVADA, r):
        return MOTIVO_TRANSMISION
    if re.search(CAMARA_REUNION, r):
        return MOTIVO_CAMARA
    if re.search(MEMORIA_CLAUDIA, r):
        return 'borrar o cambiar la memoria de Claudia (bloqueado por ahora)'
    if re.search(ENCARGOS_MANUAL, r):
        return 'cambiar las fechas de encargo que dijiste tú (solo por voz, con Claude)'
    if re.search(GUARDIA, r):
        return 'modificar el guardia, sus reglas, sus permisos o la opción permisos_total'
    if re.search(NVIDIA, r):
        return 'tocar la caché de NVIDIA'
    if re.search(CREDENCIALES, r):
        return 'leer, copiar o enviar contraseñas, credenciales o tokens'
    if re.search(r'^[a-z]:\\riot games(\\|$)', r):            # 25-10: el juego y los respaldos de voces del LoL
        return 'borrar o cambiar archivos de Riot Games (el LoL o sus respaldos de voces); usa pc_cli.py lol_voces'
    return None


def _nombre_amigable(ruta):
    """'factura.pdf' de Descargas."""
    ruta = ruta.rstrip('\\')
    nombre = os.path.basename(ruta) or ruta
    padre = os.path.basename(os.path.dirname(ruta))
    padre = NOMBRES_CARPETA.get(_n(padre), padre or 'la raíz del disco')
    return "'%s' de %s" % (nombre, padre)


def _existe(ruta):
    try:
        return os.path.exists(ruta)
    except Exception:
        return False


# ----------------------------------------------------------------- clasificación
def _r(nivel, descripcion, clave, pregunta=None, motivo=None):
    d = {'nivel': nivel, 'descripcion': descripcion, 'clave': clave}
    if pregunta:
        d['pregunta'] = pregunta
    if motivo:
        d['motivo'] = motivo
    return d


NORMAL = None


def _cl(t, n=200):
    """Texto para la clave de un permiso: recortado sin que dos órdenes con el mismo comienzo den la misma clave."""
    t = str(t)
    return t if len(t) <= n else t[:n - 41] + '#' + hashlib.sha1(t.encode('utf-8', 'replace')).hexdigest()


INTERPRETE = re.compile(r'^(?:python[w3]?|py|pyw|node|deno|bun|bash|sh|zsh|cscript|wscript|perl|ruby|php|lua)'
                        r'(?:\.exe)?$')


def _script_sin_extension(toks):
    """25-11 (revisión a fondo): el archivo que corre un intérprete aunque no termine en .py ("python nota.txt",
    "bash x"): el primer argumento que no es opción tras el intérprete. None si usa -c/-m/-e (código en línea)."""
    for i, tok in enumerate(toks):
        if INTERPRETE.match(os.path.basename(tok.strip('"\'').lower())):
            for sig in toks[i + 1:]:
                s = sig.lower()
                if s in ('-c', '-m', '-e', '--eval', '-'):
                    return None
                if s.startswith('-'):
                    continue
                return sig
    return None


def _texto_scripts(cmd, cwd):
    """Contenido de los scripts .py/.ps1/.bat/... que el comando ejecuta (para revisarlos por dentro)."""
    extra = []
    toks = _tokens(cmd)
    otro = _script_sin_extension(toks)
    for tok in toks:
        if re.search(r'\.(py|ps1|psm1|bat|cmd|vbs|js)$', tok.lower()) or tok == otro:
            ruta = _ruta_abs(tok, cwd)
            if ruta in CONFIABLES:
                continue
            try:
                if os.path.isfile(ruta) and os.path.getsize(ruta) < 300 * 1024:
                    with open(ruta, encoding='utf-8', errors='replace') as f:
                        extra.append(f.read())
            except OSError:
                pass
    return '\n'.join(extra)


def _papelera(cmd, cwd):
    """pc_cli.py papelera <ruta>: delicada (1 archivo), muy delicada (carpeta o más de 20 archivos)."""
    m = re.search(r'pc_cli\.py["\']?\s+papelera\s+(.+)$', cmd, re.I | re.S)
    if not m:
        return None
    arg = m.group(1).strip()
    arg = arg[1:-1] if len(arg) > 1 and arg[0] == arg[-1] and arg[0] in '"\'' else arg
    ruta = _ruta_abs(arg, cwd)
    motivo = zona_prohibida(ruta)
    if motivo:
        return _r('prohibida', motivo, 'papelera|' + ruta, motivo=motivo)
    if any(c in arg for c in '*?'):
        for r in glob.glob(ruta)[:2000]:          # 25-11: lo que alcanza el comodín ("la carpeta del proyecto\guard*")
            motivo = zona_prohibida(r.lower())
            if motivo:
                return _r('prohibida', motivo, 'papelera|' + ruta, motivo=motivo)
        cuantos = len(glob.glob(ruta))
        desc = "borrar %d archivos '%s' de %s (van a la papelera)" % (
            cuantos, os.path.basename(ruta), NOMBRES_CARPETA.get(_n(os.path.basename(os.path.dirname(ruta))),
                                                                 os.path.basename(os.path.dirname(ruta))))
        return _r('muy_delicada' if cuantos > 20 or cuantos == 0 else 'delicada', desc, 'papelera|' + ruta)
    if os.path.isdir(ruta):
        return _r('muy_delicada', 'borrar la carpeta completa %s (va a la papelera)' % _nombre_amigable(ruta),
                  'papelera|' + ruta)
    return _r('delicada', 'borrar %s (va a la papelera)' % _nombre_amigable(ruta), 'papelera|' + ruta)


def _destino_reemplaza(tokens_ruta, cwd):
    """True si copiar/mover reemplazaría algo (o no se puede saber)."""
    rutas = [t for t in tokens_ruta if not t.startswith('-') and not re.match(r'^/[a-z]+$', t.lower())]
    if len(rutas) < 2:
        return True, ''                                      # no sé el destino: estricto
    origen, destino = _ruta_abs(rutas[-2], cwd), _ruta_abs(rutas[-1], cwd)
    if any(c in origen for c in '*?'):
        return True, destino
    if os.path.isdir(destino):
        return _existe(os.path.join(destino, os.path.basename(origen))), destino
    return _existe(destino), destino


def _objeto(t, verbos):
    """Lo que viene después del verbo ("winget uninstall Spotify" -> "spotify"), sin opciones, máx. 60 letras."""
    m = re.search(r'(?:^|\s)(?:%s)\s+((?:[^;|&\s]+\s*){1,4})' % verbos, t)
    if not m:
        return ''
    partes = [p.strip('"\'') for p in m.group(1).split() if not p.startswith(('-', '/')) or p in ('/x', '/i')]
    partes = [p for p in partes if p not in ('/x', '/i', '-e', '--id', '--exact')]
    return ' '.join(partes)[:60].strip()


def _carpeta_personal(ruta):
    r = os.path.normcase(ruta)
    return r.startswith(os.path.normcase(HOME)) or re.match(r'^[d-z]:\\', r) is not None


RANGO = {None: 0, 'normal': 0, 'delicada': 2, 'muy_delicada': 3, 'papelera': 3.5, 'prohibida': 4}
CLI = re.compile(r'^\s*(?:&\s*)?["\']?(?:[^"\'\s]*[\\/])?python(?:w)?(?:\.exe)?["\']?\s+["\']?(?:[^"\'\s]*[\\/])?'
                 r'(pc_cli|musica_cli|calendario_cli)\.py["\']?\s*(.*)$', re.S | re.I)


def _prohibida(motivo):
    return _r('prohibida', motivo, 'prohibida|' + motivo, motivo=motivo)


def _orden_confiable(original, cwd):
    """(True, clasificación) si es una orden sola de pc_cli / musica_cli / calendario_cli. Su texto libre ("anota
    comprar pan", "pon Defender of the Faith") no se revisa con las reglas generales; sí sus rutas y direcciones."""
    m = CLI.match(original or '')
    if not m or re.search(r'[;|&`\n<>]|\$\(', m.group(2)):
        return False, None
    cli, a = m.group(1).lower(), _n(m.group(2))
    if cli == 'pc_cli':
        if re.match(r'papelera\b', a):
            return True, _papelera(original, cwd)
        if re.search(TABLERO, _urls(a)) or (re.match(r'(brave_dev|pagina|web|sitio|app|abrir|programa|youtube)\b', a)
                                         and re.search(TABLERO, a)):
            return True, _prohibida(MOTIVO_TABLERO)      # 25-11: Tablero/Tablero nunca (tampoco abrirlo)
        if re.search(DIETA_DATOS, _expandir(a)) and not re.match(r'(anotar|recordar|recordatorio)\b', a):
            return True, _prohibida(MOTIVO_SALUD)     # 04-12: abrir la dieta en pantalla (podría salir en una transmisión)
        if re.match(r'brave_dev\b', a):              # modo desarrollador de Brave (extensión): sus propios niveles
            return True, clasificar_brave_cli(_tokens(m.group(2))[1:])
        if re.match(r'(cerrar|cerrar_forzar|forzar|forzar_cierre|programas|tareas|procesos|consumo)\b', a):
            return True, clasificar_tareas_cli(_tokens(m.group(2)))     # administrador de tareas (tareas.py)
        if re.match(r'(lol_voces|voces_lol)\b', a):
            # 25-10: voces en japonés del LoL. Normal: es justo lo que el usuario pidió, solo copia (nunca borra), no
            # toca nada con partida en curso y "normal" solo explica cómo volver (lol_voces.py)
            return True, NORMAL
        if re.match(r'(luces|luz|rgb)\b', a):
            # 28-10: luces RGB de la gráfica (luces.py con OpenRGB). Normal: solo cambia colores, se deshace igual
            return True, NORMAL
        if re.match(r'(claude_code|consola_claude)\b', a) or (
                re.match(r'(app|abrir|programa)\s', a) and re.search(CLAUDE_CODE_CLI, a) and
                not re.search(r'claude\.ai|claude (ai|web)\b|pagina|web\b', a)):
            # 27-10: abrir una consola con Claude Code (pc.abrir_claude_code). Por voz ("Claude, abre Claude") es
            # local y no pasa por aquí; si Claude la pide sola, 1 "sí": otra sesión de Claude que el usuario maneja
            return True, _r('delicada', 'abrir una consola con Claude Code', 'consola|claude_code',
                            pregunta='¿Abro una consola con Claude Code en la carpeta de Claudia?')
        urls = _urls(a)
        if re.search(COBROS, urls) or _tiene_tarjeta(a):
            return True, _prohibida('cobros, compras o datos de tarjetas')
        if re.search(MENSAJE_ENVIA, urls) or re.search(MENSAJE_ENVIA, a) and re.match(r'(pagina|web|sitio|app|abrir)\b', a):
            return True, _prohibida('redactar o enviar mensajes (bloqueado por ahora)')
        if re.search(CHAT, urls):
            return True, _prohibida('mandar mensajes por Chat (bloqueado por ahora)')
        if re.search(r'whatsapp:\/\/send|wa\.me\/|whatsapp\.com\/send', urls):
            return True, _r('delicada', 'mandar un mensaje por WhatsApp', 'mensaje|whatsapp|' + _cl(urls))
        if re.search(DESCARGADOS, _expandir(a)) and re.match(r'(abrir|app|programa|juego)\b', a):
            return True, _prohibida('ejecutar programas descargados sin revisar')
        return True, NORMAL
    if cli == 'calendario_cli' and re.match(r'(crear|nuevo|agregar|evento)\b', a):
        return True, _r('delicada', 'crear un evento en el calendario', 'calendario|crear|' + _cl(a))
    return True, NORMAL


def clasificar_brave_cli(args):
    """pc_cli.py brave_dev <orden> ...: niveles del modo desarrollador de Brave (brave_seguridad.py). "ir" a un sitio
    es normal solo si el usuario lo nombró en su último pedido (firmado por Claudia); si no, delicada."""
    try:
        import brave_seguridad
    except Exception:
        return _r('muy_delicada', 'una acción de Brave que el guardia no pudo revisar', 'brave|error')
    c = brave_seguridad.clasificar_cli(args, pedido_usuario_reciente())
    if not c or c['nivel'] == 'normal':
        return NORMAL
    d = _r(c['nivel'], c['descripcion'], c.get('clave') or 'brave|' + c['descripcion'], pregunta=c.get('pregunta'),
           motivo=c.get('motivo'))
    return d


def clasificar_tareas_cli(args):
    """pc_cli.py cerrar|cerrar_forzar|programas|consumo ...: el mismo nivel que por voz (tareas.py, con los procesos
    reales). Ante cualquier error, delicada."""
    try:
        import tareas
        c = tareas.clasificar_cli(args)
    except Exception:
        return _r('delicada', 'cerrar un programa (no pude revisarlo)', 'tareas|error|' + _cl(' '.join(args)))
    if not c or c['nivel'] == 'normal':
        return NORMAL
    if c['nivel'] == 'prohibida':
        return _prohibida(c.get('motivo') or c['descripcion'])
    return _r(c['nivel'], c['descripcion'], 'tareas|' + _cl(_n(' '.join(args))))


# procesos de Claudia/Claude, Claude, NVIDIA, antivirus y OneDrive: nunca se cierran por consola (ni con /im, -Name, ni
# por su número: ese se revisa con tareas.motivo_pid)
PROTEGIDOS_NOMBRE = (r'(?:/im|-name|-processname|-n|get-process|gps|pskill|kill|name\s*=|name\s+-(?:eq|like|match))\s*'
                     r'["\'(*]*\s*(?:pythonw?|py|pyw|electron|claude|node|nvidia[^"\'\s]*|nv\w+|msmpeng|nissrv|'
                     r'securityhealth\w*|onedrive|windowsterminal|openconsole|conhost|cmd|powershell|pwsh)\b')
CIERRA_PROCESO = r'(stop-process|\bspps\b|taskkill|\bkill\b|pskill|closemainwindow|wmic\s+process.*(delete|terminate)|\.kill\(\)|\.terminate\(\))'


def _cierra_protegido(texto):
    """Motivo si la orden cierra un proceso protegido (por nombre o por su número), o None."""
    if not re.search(CIERRA_PROCESO, texto):
        return None
    if re.search(PROTEGIDOS_NOMBRE, texto):
        return 'cerrar a Claudia o Claude, Claude Code, sus consolas, NVIDIA, el antivirus u OneDrive'
    for pid in re.findall(r'(?:-id|/pid|-pid|kill)\s+(\d{1,7})\b', texto):
        try:
            import tareas
            m = tareas.motivo_pid(int(pid))
        except Exception:
            m = None
        if m:
            return 'cerrar ese proceso (%s)' % m
    return None


def anotar_pedido_usuario(texto):
    """Claudia anota (firmado) lo último que dijo el usuario: así el guardia sabe si un sitio lo nombró él o salió de
    una página o de Claude. Claude no puede escribir ahí (tmp\\permisos está prohibido)."""
    d = {'texto': str(texto or '')[:500], 't': round(time.time(), 3)}
    d['firma'] = hmac.new(_clave_secreta(), ('pedido|%s|%s' % (d['texto'], d['t'])).encode('utf-8'),
                          hashlib.sha256).hexdigest()
    try:
        _escribir_json(os.path.join(PERMISOS, 'pedido_usuario.json'), d)
    except OSError:
        pass


def pedido_usuario_reciente(segundos=300):
    d = _leer_json(os.path.join(PERMISOS, 'pedido_usuario.json')) or {}
    try:
        firma = hmac.new(_clave_secreta(), ('pedido|%s|%s' % (d.get('texto', ''), d.get('t'))).encode('utf-8'),
                         hashlib.sha256).hexdigest()
        if hmac.compare_digest(str(d.get('firma') or ''), firma) and time.time() - float(d.get('t') or 0) < segundos:
            return d.get('texto', '')
    except (TypeError, ValueError):
        pass
    return ''


def clasificar_shell(cmd, cwd=None, herramienta='Bash'):
    original = (cmd or '').strip()
    confiable, c = _orden_confiable(original, cwd)
    if confiable:
        return c
    # varias órdenes encadenadas (; && || o líneas): cada una por separado, gana la más estricta
    partes = [p for p in re.split(r'\s*(?:;|&&|\|\||\r?\n)\s*', original) if p.strip()]
    if len(partes) > 1:
        peor, delicadas = NORMAL, 0
        for p in partes:
            c = clasificar_shell(p, cwd, herramienta)
            delicadas += bool(c)
            if RANGO[c and c['nivel']] > RANGO[peor and peor['nivel']]:
                peor = c
        # además el texto completo (por si algo prohibido quedó partido entre dos órdenes)
        c = _prohibidas_texto(_n(original), cwd, original)
        if not c and delicadas > 1:       # el "sí" vale para la cadena completa, no para una de sus partes
            peor = dict(peor, clave='cadena|' + _cl(_n(original)))
        return c or peor
    t = _n(original)
    scripts = _n(_texto_scripts(original, cwd))
    texto = '\n'.join((t, _expandir(t), scripts, _expandir(scripts)))

    # --- la orden propia de papelera (su ruta se revisa aparte)
    if re.search(r'pc_cli\.py["\']?\s+papelera\b', t):
        return _papelera(original, cwd)

    c = _prohibidas_texto(t, cwd, original, texto, scripts)
    if c:
        return c
    return _clasificar_orden(original, t, texto, cwd)


def _prohibidas_texto(t, cwd, original, texto=None, scripts=''):
    """Reglas PROHIBIDAS sobre el texto de una orden (y de los scripts que ejecuta)."""
    if texto is None:
        texto = '\n'.join((t, _expandir(t)))
    for patron, motivo in PROHIBIDAS_TEXTO:
        if re.search(patron, texto):
            return _prohibida(motivo)
    urls = _urls(t + ' ' + scripts)
    if re.search(COBROS, urls) or _tiene_tarjeta(t):
        return _prohibida('cobros, compras o datos de tarjetas')
    if re.search(ZONAS_SISTEMA, texto) and re.search(MODIFICA, texto):
        m = 'tocar C:\\Windows, C:\\Program Files u otras zonas del sistema'
        return _r('prohibida', m, 'prohibida|' + m, motivo=m)
    if re.search(REGISTRO_SISTEMA, texto) and re.search(REGISTRO_ESCRIBE, texto):
        m = 'cambiar las zonas del sistema del registro de Windows'
        return _r('prohibida', m, 'prohibida|' + m, motivo=m)
    if re.search(MEMORIA_CLAUDIA, texto) and re.search(MODIFICA, texto):
        m = 'borrar o cambiar la memoria de Claudia (bloqueado por ahora)'
        return _r('prohibida', m, 'prohibida|' + m, motivo=m)
    if re.search(ENCARGOS_MANUAL, texto) and (re.search(MODIFICA, texto) or re.search(ENCARGOS_MANUAL_ESCRIBE, texto)):
        m = 'cambiar las fechas de encargo que dijiste tú (solo por voz, con Claude)'
        return _r('prohibida', m, 'prohibida|' + m, motivo=m)
    if re.search(r'(stop-process|taskkill|\bkill\b|pskill|wmic\s+process.*delete)', texto) and re.search(PROCESOS_SISTEMA, texto):
        m = 'cerrar procesos del sistema de Windows'
        return _r('prohibida', m, 'prohibida|' + m, motivo=m)
    m = _cierra_protegido(texto)               # 24-10: administrador de tareas
    if m:
        return _r('prohibida', m, 'prohibida|' + m, motivo=m)
    m = _comodines_o_busqueda(original, t, cwd)   # 25-11: "type D:\...\clav?s\*", "findstr /s key la carpeta de proyectos\*"
    if m:
        return _prohibida(m)
    if _cambia_config(original, texto, cwd):     # 26-11: sed -i / python open(...,'w') sobre config.json de Claudia
        return _prohibida(MOTIVO_CONFIG)
    return None


def _cambia_config(original, texto, cwd):
    """26-11 (revisión de seguridad): True si la orden nombra config.json de Claudia Y escribe algo (sed -i, perl -i,
    open(...,'w'), Set-Content, >...). Antes "sed -i 's/bypass/auto/' config.json" pasaba como normal."""
    nombra = re.search(CONFIG_EN_TEXTO, texto) or any(
        'config.json' in x.lower() and _ruta_abs(x, cwd) == CONFIG_CLAUDIA for x in _tokens(original))
    if not nombra:
        return False
    sin_redirigir = re.sub(r'\d>&\d|\d?>\s*(?:\$null|nul)\b|2>\S*', ' ', texto)   # "2>$null", "2>&1" no escriben
    return bool(re.search(MODIFICA, sin_redirigir) or re.search(EDITA_EN_SITIO, sin_redirigir) or
                re.search(r"open\([^)]*['\"][wax+]", sin_redirigir))


CARPETA_CLAVES = os.path.normcase(os.path.join(BASE, 'claves'))
CARPETA_DIETA = os.path.normcase(os.path.join(BASE, 'memoria', 'dieta'))     # 04-12: datos de salud
# 25-11: respaldo en claro de las llaves cifradas (secretos.py), fuera de Claudia
CARPETA_CLAUDESECRETOS = os.path.normcase(os.path.join(os.environ.get('LOCALAPPDATA') or
                                                     os.path.join(HOME, 'AppData', 'Local'), 'ClaudeSecretos'))


def _cubre_claudia(tok, cwd):
    """True si la ruta (sin el comodín) es la carpeta de Claudia o una que la contiene (D:\\claude, D:\\, '..')."""
    ruta = _ruta_abs(tok, cwd)
    if not ruta:
        return False
    partes = re.split(r'[\\]', ruta)
    while partes and any(c in partes[-1] for c in '*?'):
        partes.pop()
    base = '\\'.join(partes).rstrip('\\')
    if not base:
        return False
    return any(c == base or c.startswith(base + '\\') for c in (CARPETA_CLAVES, CARPETA_CLAUDESECRETOS,
                                                             CARPETA_DIETA))   # 04-12: y la dieta


def _comodines_o_busqueda(original, t, cwd):
    """25-11 (revisión a fondo): (1) comodines que, al leer o copiar, alcanzan llaves o credenciales
    ("cat ..\\cla*\\*", "gc D:\\claude\\Claudia\\clav?s\\*"); (2) buscar texto en TODOS los archivos de la carpeta de
    Claudia o de una que la contiene (findstr /s, Select-String -Recurse, grep -r...: leería las llaves). Motivo o None."""
    original = original or ''
    toks = [x for x in _tokens(original) if x and (not x.startswith(('-', '/')) or re.match(r'^/[a-z](?:/|$)', x, re.I))]
    if re.search(BUSCA_RECURSIVO, t):
        for tok in toks + ['.']:
            if tok == '.' and len(toks) > 1:
                continue
            if re.search(r'[\\/:.]', tok) and _cubre_claudia(tok, cwd):
                return 'buscar texto dentro de todos los archivos de Claudia (ahí están sus llaves)'
    # enlaces (mklink, New-Item -ItemType Junction, subst) o copias/archivos comprimidos de la carpeta de Claudia
    # entera: darían otra ruta para leer sus llaves sin nombrarlas
    for patron, motivo in ((ENLACE, 'crear un enlace o una unidad que apunte a la carpeta de Claudia (tiene sus llaves)'),
                           (COPIA_TODO, 'copiar o comprimir la carpeta de Claudia entera (tiene sus llaves)')):
        # 26-11 (revisión de código): también "." y ".." a secas ("cp -r .. D:\x" desde trabajo\ copiaba Claudia entero)
        if re.search(patron, t) and any((re.search(r'[\\/:]', x) or x.strip('"\'') in ('.', '..'))
                                        and _cubre_claudia(x, cwd) for x in toks):
            return motivo
    if re.search(LEE_CONTENIDO, t) and re.search(r'[*?]', original):
        for tok in toks:
            if not any(c in tok for c in '*?') or len(tok) > 300:
                continue
            try:
                halladas = glob.glob(_ruta_abs(tok, cwd))[:500]
            except Exception:
                continue
            for r in halladas:
                rn = r.lower()
                if re.search(CREDENCIALES, rn) or re.search(r'guardia_clave|brave_clave|\\permisos\\', rn):
                    return 'leer, copiar o enviar contraseñas, credenciales o tokens'
                if re.search(DIETA_DATOS, rn):            # 04-12: "type ..\memoria\*\perfil.json"
                    return MOTIVO_SALUD
    return None


# antes del verbo puede venir una ruta (/bin/rm), "command", "sudo", "env"... o un intérprete con -c
_ENVOLTORIO = (r'(?:(?:command|sudo|env|nohup|exec|builtin|time|nice|busybox)\s+(?:-\S+\s+|\w+=\S*\s+)*)*'
               r'(?:(?:[a-z]:)?(?:[\w.-]*[\\/])+|\\)?')
BORRA_DIRECTO = re.compile(
    r'(?:^|[;&|(\n{`]\s*|\b(?:bash|sh|zsh|dash|pwsh|powershell)(?:\.exe)?["\']?\s+(?:-\S+\s+)*-(?:\w*c|command)\s+["\']?|'
    r'\beval\s+["\']?|\bcmd(?:\.exe)?\s+/[ck]\s+["\']?|\bxargs\s+|%\s*\{\s*|foreach-object\s*\{\s*)'
    + _ENVOLTORIO +
    r'(?:remove-item|ri|rm|del|erase|rd|rmdir|rimraf|deltree)\b(?!-)|remove-item\b|'
    r'\bfrom\s+(?:shutil|os)\s+import\b[^;\n]*\b(?:rmtree|remove|unlink|rmdir|removedirs)\b|\.rmtree\b|'
    r'\bimport\s+os\s+as\s+(\w+)\b[\s\S]*\b\1\.(?:remove|unlink|rmdir|removedirs)\b|getattr\(\s*(?:os|shutil)\b|'
    r'os\.remove|os\.unlink|os\.rmdir|os\.removedirs|shutil\.rmtree|\.unlink\(|\.rmdir\(|::delete\(|'
    r'\bremovedirectory|deletefile|\[(system\.)?io\.(file|directory)\]::delete|clear-content|\bfso\.delete|'
    r'\.deletefile|\.deletefolder|\bdeltree\b|'
    # 26-11: shred, find -delete y unlink de Git Bash también borran sin papelera
    r'(?<![\w-])shred(?:\.exe)?\s|(?<![\w-])find(?:\.exe)?\b[^|;&\n]*\s-delete\b|(?:^|[;&|(\n{]\s*)unlink\s')


def _clasificar_orden(original, t, texto, cwd):
    # --- apagar, reiniciar o cerrar la sesión del computador (muy delicadas, con la pregunta especial)
    if re.search(r'(?<![\w-])shutdown(\.exe)?\b', t) and not re.search(r'shutdown(\.exe)?\s+[/-](a|\?)\b', t):
        if re.search(r'shutdown(\.exe)?\b.*\s[/-](r|g)\b', t):
            tipo = 'reiniciar'
        elif re.search(r'shutdown(\.exe)?\b.*\s[/-]l\b', t):
            tipo = 'cerrar_sesion'
        elif re.search(r'shutdown(\.exe)?\b.*\s[/-]h\b', t):
            tipo = 'hibernar'
        else:
            tipo = 'apagar'
        return accion_equipo(tipo)
    if re.search(B + r'stop-computer\b', t):
        return accion_equipo('apagar')
    if re.search(B + r'restart-computer\b', t):
        return accion_equipo('reiniciar')
    if re.search(r'(?<![\w-])(logoff|tsdiscon)\b|exitwindowsex|wmic\s+os.*(shutdown|reboot|win32shutdown)|win32shutdown', t):
        return accion_equipo('cerrar_sesion')
    if re.search(r'powrprof\.dll,setsuspendstate|setsuspendstate', t):
        return _r('delicada', 'suspender el COMPUTADOR', 'equipo|suspender')

    # --- vaciar la papelera o borrar para siempre
    if re.search(r'clear-recyclebin|\$recycle\.bin|shemptyrecyclebin|emptyrecyclebin|vaciar_papelera|\bsdelete\b|'
                 r'deletepermanently|\bcipher\b', t):
        return _r('muy_delicada', 'vaciar la papelera o borrar archivos para siempre', 'papelera|vaciar')

    # --- borrados directos: no, que use la papelera
    if BORRA_DIRECTO.search(texto):
        return _r('papelera', 'borrar directo (sin papelera)', 'borrar_directo')
    if re.search(r'robocopy\b.*\s/(mir|purge)\b', t):
        return _r('muy_delicada', 'sincronizar carpetas con robocopy borrando lo que sobre', 'robocopy|' + _cl(t))

    # --- desinstalar (muy delicada)
    m = re.search(r'(winget|choco|scoop)\s+(uninstall|remove)\s+(.+)|msiexec\b.*\s[/-]x\b\s*(.+)?|'
                  r'(remove-appxpackage|uninstall-package|uninstall-module|remove-appxprovisionedpackage)\b\s*(.*)|'
                  r'pip3?\s+uninstall\s+(.+)|npm\s+(uninstall|remove|rm)\s+(.+)|wmic\s+product.*uninstall|'
                  r'steam:\/\/uninstall\/(\d+)|\buninstall(\.exe)?\b|unins\d+\.exe|\.uninstall\(\)', t)
    if m:
        cual = _objeto(t, r'uninstall|remove|rm|/x|-x|remove-appxpackage|uninstall-package|uninstall-module|'
                          r'remove-appxprovisionedpackage') or 'un programa'
        return _r('muy_delicada', 'desinstalar %s' % cual, 'desinstalar|' + _cl(t))

    # --- instalar (delicada)
    m = re.search(r'(winget|choco|scoop)\s+(install|upgrade|add)\s+(.+)|msiexec\b.*\s[/-](i|package)\b\s*(.+)?|'
                  r'(add-appxpackage|install-package|install-module|install-script|add-windowscapability|'
                  r'enable-windowsoptionalfeature|dism\b.*\/(add|enable))\b\s*(.*)|pip3?\s+install\s+(.+)|'
                  r'npm\s+(install|i|add)\b\s*(.*)|code(\.cmd)?\s+--install-extension\s+(\S+)|'
                  r'steam:\/\/install\/(\d+)|\bsetup\.exe\b|\binstaller?\b.*\.(exe|msi)\b', t)
    if m:
        cual = _objeto(t, r'install|upgrade|add|i|/i|-i|/package|add-appxpackage|install-package|install-module|'
                          r'install-script|--install-extension') or 'un programa'
        return _r('delicada', 'instalar %s' % cual, 'instalar|' + _cl(t))

    # --- mensajes por Discord o WhatsApp (delicada)
    m = re.search(r'(whatsapp:\/\/send|wa\.me\/|web\.whatsapp\.com\/send|api\.whatsapp\.com\/send)\S*', t)
    if m:
        txt = re.search(r'text=([^&"\'\s]+)', t)
        msg = (' que dice "%s"' % re.sub(r'%20|\+', ' ', txt.group(1))[:80]) if txt else ''
        return _r('delicada', 'mandar un mensaje por WhatsApp%s' % msg, 'mensaje|whatsapp|' + _cl(m.group(0)))
    if re.search(r'discord(app)?\.com\/api\/(webhooks|v\d+\/channels\/\d+\/messages)|discord.*(send|message|webhook)', t):
        return _r('delicada', 'mandar un mensaje por Discord', 'mensaje|discord|' + _cl(t))

    # --- eventos del calendario (delicada)
    if re.search(r'calendar\.google\.com\/calendar\/(render|r\/eventedit|event)\?.*(action=template|eventedit)|'
                 r'calendario_cli\.py["\']?\s+(crear|nuevo|agregar|evento)', t):
        return _r('delicada', 'crear un evento en el calendario', 'calendario|crear|' + _cl(t))

    # --- cerrar programas a la fuerza (delicada); cerrar normal es normal
    m = re.search(r'(stop-process|\bkill\b|pskill|wmic\s+process.*(delete|terminate))\b\s*(.*)|'
                  r'taskkill\b(?=.*\s[/-]f\b)\s*(.*)', t)
    if m:
        quien = re.search(r'(?:-name|-processname|/im|-id|/pid)\s+["\']?([^\s"\']+)', t)
        quien = quien.group(1) if quien else 'un programa'
        return _r('delicada', 'cerrar a la fuerza %s (si tiene algo sin guardar, se pierde)' % quien,
                  'forzar_cierre|' + _cl(t))

    # --- 26-11: mandar archivos a otro computador o subirlos a internet (scp, ssh, curl -F @archivo...) (delicada)
    if re.search(SUBE_ARCHIVOS, t):
        return _r('delicada', 'mandar archivos a otro computador o subirlos a internet', 'subir|' + _cl(t))
    # --- 26-11: lo que corre solo al abrir una consola ($PROFILE, .bashrc, AutoRun) (delicada)
    if re.search(PERFIL_CONSOLA, texto) and (re.search(MODIFICA, texto) or re.search(EDITA_EN_SITIO, texto)):
        return _r('delicada', 'cambiar lo que corre solo al abrir una consola', 'ajuste|perfil|' + _cl(t))

    # --- ajustes de Windows (delicada)
    ajuste = None
    if re.search(r'\bpowercfg\b', t) and not re.search(r'powercfg(\.exe)?\s+[/-](l|list|q|query|getactivescheme|a|'
                                                        r'availablesleepstates|batteryreport|energy|requests|lastwake|'
                                                        r'devicequery|\?)\b', t):
        ajuste = 'cambiar los ajustes de energía'
    elif re.search(r'set-audiodevice|setdefaultsounddevice|nircmd\b.*(setdefault|mutesysvolume|setsysvolume)|'
                   r'soundvolumeview|svcl\b', t):
        ajuste = 'cambiar los ajustes de sonido'
    elif re.search(r'set-displayresolution|\bqres\b|changedisplaysettings|setdisplayconfig|displayswitch|'
                   r'set-displayscale|dpiscaling|\bmonitor\w*\b.*(set|cambia)', t):
        ajuste = 'cambiar los ajustes de pantalla'
    elif re.search(r'currentversion\\run\b|currentversion\\runonce|\\startup\\|shell:startup|shell:common startup|'
                   r'schtasks\b.*\/(create|change|delete)|register-scheduledtask|unregister-scheduledtask|'
                   r'(new|set)-scheduledtask', texto):
        ajuste = 'cambiar las apps de inicio o tareas programadas de Windows'
    elif re.search(r'(set|stop|start|restart|suspend)-service|\bsc(\.exe)?\s+(stop|config|start|delete|create)|'
                   r'net\s+(stop|start)\b', t):
        ajuste = 'cambiar un servicio de Windows'
    elif re.search(r'reg(\.exe)?\s+(add|delete|import)|set-itemproperty|new-itemproperty|remove-itemproperty|'
                   r'hkcu:|hkey_current_user|systemparametersinfo|set-date|set-timezone|tzutil\s+\/s|'
                   r'set-winuserlanguagelist|set-culture|set-winhomelocation|bcdedit|\bgpupdate\b|\bsecedit\b', texto):
        ajuste = 'cambiar ajustes de Windows'
    if ajuste:
        return _r('delicada', ajuste, 'ajuste|' + ajuste + '|' + _cl(t))

    # --- renombrar, mover y copiar
    toks = _tokens(original)
    verbo = _n(toks[0]) if toks else ''
    if toks and verbo in ('&', '.'):
        toks, verbo = toks[1:], _n(toks[1]) if len(toks) > 1 else ''
    if re.search(B + r'(rename-item|ren|rename)\b', t) or re.search(r'os\.rename|os\.replace|\.rename\(', texto):
        return _r('delicada', 'renombrar un archivo o carpeta', 'renombrar|' + _cl(t))
    if verbo in ('move-item', 'move', 'mv', 'mi', 'copy-item', 'copy', 'cp', 'cpi', 'xcopy', 'robocopy') or \
            re.search(r'shutil\.(move|copy\w*)|::(move|copy)\(', texto):
        reemplaza, destino = _destino_reemplaza(toks[1:], cwd)
        fuerza = re.search(r'\s-force\b|\s/y\b|\s-f\b', t)
        if destino and not _carpeta_personal(destino):
            return _r('delicada', 'copiar o mover archivos fuera de tus carpetas personales', 'copiar|' + destino)
        if reemplaza or fuerza:
            que = _nombre_amigable(destino) if destino else 'un archivo'
            return _r('delicada', 'reemplazar %s al copiar o mover' % que, 'reemplazar|' + (destino or _cl(t)))
        return NORMAL
    if re.search(B + r'(move-item|copy-item|xcopy|robocopy)\b', t):      # dentro de un bucle: no sé qué reemplaza
        return _r('delicada', 'copiar o mover varios archivos (podría reemplazar alguno)', 'copiar|' + _cl(t))

    # --- escribir encima de un archivo existente (> , Set-Content, Out-File, New-Item -Force)
    for m in re.finditer(r'(?<![>2])>(?!>)\s*["\']?([^\s"\'|;&]+)|(?:set-content|out-file|new-item)\b[^|;&]*?'
                         r'(?:-(?:path|filepath|literalpath)\s+)?["\']([a-z]:\\[^"\']+)["\']', t):
        destino = m.group(1) or m.group(2)
        if not destino or destino.lower() in ('nul', '$null', '&1', '&2') or destino.startswith('&'):
            continue
        ruta = _ruta_abs(destino, cwd)
        motivo = zona_prohibida(ruta)
        if motivo:
            return _r('prohibida', motivo, 'prohibida|' + motivo, motivo=motivo)
        m_mod = _modulo_muy_delicado(ruta)         # 04-12: rutinas.py, silencio_reuniones.py
        if m_mod:
            return _r('muy_delicada', m_mod, 'reemplazar|' + ruta)
        if os.path.isdir(ruta):         # 25-11: "New-Item -ItemType Directory -Force <carpeta que ya está>" no
            continue                    # reemplaza nada (y Set-Content a una carpeta falla solo)
        if _existe(ruta) and ('new-item' not in t or '-force' in t):
            return _r('delicada', 'reemplazar el contenido de %s' % _nombre_amigable(ruta), 'reemplazar|' + ruta)
    # --- 26-11: editar en el lugar (sed -i, perl -i, dd of=, truncate, tee): igual que escribir encima
    if re.search(EDITA_EN_SITIO, t):
        for x in toks[1:]:
            x = x[3:] if x.lower().startswith('of=') else x
            if not x or x.startswith('-') or not re.search(r'[\\/]|\.\w{1,5}$', x):
                continue
            motivo = zona_prohibida(_ruta_abs(x, cwd))
            if motivo:
                return _prohibida(motivo)
        for x in toks[1:]:                         # 04-12: rutinas.py, silencio_reuniones.py = muy delicada
            x = x[3:] if x.lower().startswith('of=') else x
            m_mod = _modulo_muy_delicado(_ruta_abs(x, cwd)) if x and not x.startswith('-') else None
            if m_mod:
                return _r('muy_delicada', m_mod, 'reemplazar|' + _ruta_abs(x, cwd))
        return _r('delicada', 'cambiar el contenido de un archivo desde la consola', 'reemplazar|' + _cl(t))


def _modulo_muy_delicado(ruta):
    """04-12: descripción si la ruta es un módulo de Claudia de MODULOS_MUY_DELICADOS (rutinas, silencio en reuniones)."""
    r = os.path.normcase(os.path.normpath(ruta or ''))
    if os.path.dirname(r) == os.path.normcase(BASE):
        return MODULOS_MUY_DELICADOS.get(os.path.basename(r))
    return None
    return NORMAL


def accion_equipo(tipo):
    """Apagar / reiniciar / cerrar sesión del COMPUTADOR: muy delicada, con la pregunta especial."""
    textos = {
        'apagar': ('apagar el COMPUTADOR completo', '¿Seguro que quieres apagar el COMPUTADOR completo, no solo a mí?'),
        'reiniciar': ('reiniciar el COMPUTADOR completo',
                      '¿Seguro que quieres reiniciar el COMPUTADOR completo, no solo a mí?'),
        'cerrar_sesion': ('cerrar la sesión de Windows',
                          '¿Seguro que quieres cerrar la sesión de Windows? Se cierra todo el COMPUTADOR, no solo yo.'),
        'hibernar': ('hibernar el COMPUTADOR', '¿Seguro que quieres hibernar el COMPUTADOR completo, no solo a mí?'),
    }
    desc, pregunta = textos.get(tipo, textos['apagar'])
    return _r('muy_delicada', desc, 'equipo|' + tipo, pregunta=pregunta)


def clasificar_mcp(nombre, entrada):
    n = _n(nombre)
    texto = _n(json.dumps(entrada, ensure_ascii=False))
    lee = re.search(r'(search|get|list|read|fetch|query|find|download|export|summary|transcript|analytics|'
                    r'context|current|doctor|compare|judge|capture|save_prompt|session)', n.split('__')[-1])
    if re.match(r'mcp__(?:claude|claudia|miku)__', str(nombre or '').lower()):   # 25-11: el servidor MCP de Claude (mcp_claude\) es solo
        return _prohibida(MOTIVO_MCP_CLAUDE)                    # para Claude Code/Desktop; los claude -p de Claude nunca
    if re.search(COBROS, n) or _tiene_tarjeta(texto):
        return _prohibida('cobros, compras o datos de tarjetas')
    if re.search(r'atlassian|jira|confluence|tablero', n):      # 25-11: el conector de Tablero/Tablero: ni leer ni escribir
        return _prohibida(MOTIVO_TABLERO)
    if re.search(CREDENCIALES, texto) and not lee:
        return _prohibida('leer, copiar o enviar contraseñas, credenciales o tokens')
    if 'claude_docs' in n:
        # encargos (04-11): los documentos de Claude Docs del usuario solo se LEEN (read/export/guide); crear,
        # cambiar, comentar o borrar documentos queda prohibido para Claude (eso lo hace el usuario en el escritorio)
        if n.split('__')[-1] in ('read', 'export', 'guide'):
            return NORMAL
        return _prohibida('crear, cambiar o borrar documentos de Claude (solo puedo leerlos)')
    if orden_mensajes_activa() and ('gmail' in n or 'mensajes' in n):
        # 13-11 (correos_orden.py): en la llamada del orden de mensajes solo leer y label_thread de los pares firmados
        ult = n.split('__')[-1]
        if ult in ('search_threads', 'list_labels') or (ult == 'label_thread' and permiso_orden_mensajes(entrada)):
            return NORMAL
        return _prohibida('en el orden de mensajes solo se ponen las etiquetas aprobadas por Claudia (nada más en Mensajes)')
    if 'gmail' in n or 'mensajes' in n or 'mail' in n.split('__')[-1] or 'outlook' in n:
        if re.match(r'(get|list|search|read)_', n.split('__')[-1]):
            return NORMAL                    # leer el mensaje es normal
        return _prohibida('redactar o enviar mensajes, o cambiar el mensaje (bloqueado por ahora)')
    if 'slack' in n or 'chat' in n:
        if lee and not re.search(r'(send|post|reply|react|update|delete|create|schedule|write|add|upload|invite)', n.split('__')[-1]):
            return NORMAL
        m = 'mandar mensajes o cambiar cosas en Chat (bloqueado por ahora)'
        return _r('prohibida', m, 'prohibida|' + m, motivo=m)
    if re.search(r'whatsapp|discord', n) and re.search(r'(send|post|reply|message|create|write)', n):
        app = 'WhatsApp' if 'whatsapp' in n else 'Discord'
        return _r('delicada', 'mandar un mensaje por %s' % app, 'mensaje|%s|%s' % (app, _cl(texto)))
    if 'calendar' in n:
        if re.search(r'(delete|remove|cancel)', n):
            return _r('muy_delicada', 'borrar un evento del calendario', 'calendario|borrar|' + _cl(texto))
        if re.search(r'(create|insert|add|quick)', n):
            return _r('delicada', 'crear un evento en el calendario', 'calendario|crear|' + _cl(texto))
        if re.search(r'(update|patch|move|respond)', n):
            return _r('delicada', 'cambiar un evento del calendario', 'calendario|cambiar|' + _cl(texto))
        return NORMAL
    if lee and not re.search(r'(delete|trash|remove|update|create|write|send|share|move|revoke|apply|label|pin)', n.split('__')[-1]):
        return NORMAL
    if re.search(r'(delete|trash|remove|revoke|purge|destroy)', n):
        return _r('muy_delicada', 'borrar algo con el conector %s' % (nombre.split('__')[1] if '__' in nombre else nombre),
                  'mcp|' + n + '|' + _cl(texto))
    if re.search(r'engram', n):          # memoria de Claude Code (no la de Claudia): normal salvo borrar
        return NORMAL
    return _r('delicada', 'cambiar algo con el conector %s' % (nombre.split('__')[1] if '__' in nombre else nombre),
              'mcp|' + n + '|' + _cl(texto))


def clasificar(herramienta, entrada, cwd=None):
    """dict {nivel, descripcion, clave, [pregunta], [motivo]} o None si es normal."""
    h = herramienta or ''
    e = entrada if isinstance(entrada, dict) else {}
    if re.match(r'mcp__(?:claude|claudia|miku)__', h.lower()):         # 25-11: servidor MCP de Claude, nunca para los claude -p de Claude
        return _prohibida(MOTIVO_MCP_CLAUDE)
    if h in ('Bash', 'PowerShell'):
        c = clasificar_shell(str(e.get('command') or ''), cwd, h)
        if c and c['nivel'] == 'papelera':
            return c
        return c
    if h in ('Write', 'Edit', 'MultiEdit', 'NotebookEdit'):
        ruta = _ruta_abs(str(e.get('file_path') or e.get('notebook_path') or ''), cwd)
        motivo = zona_prohibida(ruta)
        if motivo:
            return _r('prohibida', motivo, 'prohibida|' + motivo, motivo=motivo)
        contenido = _n(' '.join(str(e.get(k) or '') for k in ('content', 'new_string', 'old_string', 'new_source')))
        if isinstance(e.get('edits'), list):           # 26-11: MultiEdit trae los cambios en "edits" (antes no se veían)
            contenido += ' ' + _n(' '.join(str(c.get(k) or '') for c in e['edits'] if isinstance(c, dict)
                                           for k in ('old_string', 'new_string')))
        if re.search(r'permisos_total|permitir_borrar_memoria|"hooks"|pretooluse|guardia\.py|'
                     r'encargos_mensajes|encargos_chat|encargos_almacenamiento|entregas_gmail|entregas_slack|entregas_drive', contenido):   # 04-11: mensaje/Chat/Almacenamiento = el usuario
            m = 'modificar el guardia, sus reglas, sus permisos o la opción permisos_total'
            return _r('prohibida', m, 'prohibida|' + m, motivo=m)
        if re.search(SECRETOS_CONTENIDO, contenido):     # 25-11: un script que después leería las llaves por dentro
            return _prohibida('leer, copiar o enviar contraseñas, credenciales o tokens')
        cont_rutas = _expandir(contenido)               # 04-12: un script que leería la dieta o mostraría a Claude
        if re.search(DIETA_DATOS, cont_rutas):
            return _prohibida(MOTIVO_SALUD)
        if re.search(DIETA_MODULO, cont_rutas):
            return _prohibida(MOTIVO_DIETA_MODULO)
        if re.search(TRANSMISION_PRIVADA, cont_rutas):
            return _prohibida(MOTIVO_TRANSMISION)
        if re.search(CAMARA_REUNION, cont_rutas):
            return _prohibida(MOTIVO_CAMARA)
        if os.path.basename(ruta) == 'config.json' and os.path.dirname(ruta) == os.path.normcase(BASE):
            if h == 'Write':
                m = 'reemplazar config.json completo (podría cambiar permisos_total)'
                return _r('prohibida', m, 'prohibida|' + m, motivo=m)
            if _edita_linea_permisos(ruta, e):         # 26-11: old_string '"bypass"' a secas tocaba permisos_total
                m = 'modificar el guardia, sus reglas, sus permisos o la opción permisos_total'
                return _r('prohibida', m, 'prohibida|' + m, motivo=m)
            c_claves = _claves_config_sensibles(ruta, e)   # 04-12: dieta, transmisión, rutinas, silencio en reuniones
            if c_claves:
                return c_claves
            return _r('delicada', 'cambiar un ajuste de Claudia en config.json', 'editar|' + ruta)
        m_mod = _modulo_muy_delicado(ruta)             # 04-12: rutinas.py, silencio_reuniones.py
        if m_mod:
            return _r('muy_delicada', m_mod, 'reemplazar|' + ruta)
        if re.search(r'\\startup\\|currentversion\\run', ruta):
            return _r('delicada', 'cambiar las apps de inicio de Windows', 'ajuste|inicio|' + ruta)
        if h == 'Write' and not _existe(ruta):
            if not _carpeta_personal(ruta):
                return _r('delicada', 'crear %s fuera de tus carpetas personales' % _nombre_amigable(ruta), 'crear|' + ruta)
            return NORMAL
        verbo = 'reemplazar' if h == 'Write' else 'modificar'
        return _r('delicada', '%s %s' % (verbo, _nombre_amigable(ruta)), 'reemplazar|' + ruta)
    if h in ('Read', 'Glob', 'Grep', 'LS', 'NotebookRead'):
        texto = ' '.join(str(e.get(k) or '') for k in ('file_path', 'path', 'pattern', 'glob', 'notebook_path'))
        for ruta in _rutas_en(texto) + [_n(texto)]:
            if re.search(CREDENCIALES, ruta) or re.search(r'guardia_clave|brave_clave', ruta):
                m = 'leer, copiar o enviar contraseñas, credenciales o tokens'
                return _r('prohibida', m, 'prohibida|' + m, motivo=m)
        # 04-12: datos de salud de la dieta (memoria\dieta\): ni leer, ni listar, ni buscar dentro
        texto_x = _expandir(_n(texto))
        if re.search(DIETA_DATOS, texto_x) or any(re.search(DIETA_DATOS, r) for r in _rutas_en(texto)):
            return _prohibida(MOTIVO_SALUD)
        if h == 'Grep':
            # buscar en memoria\ entera también lee la dieta; y desde una carpeta de más arriba (Claudia, la carpeta de proyectos),
            # un filtro "glob" que nombra memoria pasa por encima del .gitignore
            p = str(e.get('path') or '').strip()
            ruta = _ruta_abs(p, cwd) if p else os.path.normcase(os.path.normpath(cwd or os.getcwd()))
            if ruta and (ruta == CARPETA_DIETA or CARPETA_DIETA.startswith(ruta.rstrip('\\') + '\\')):
                carpeta_memoria = os.path.dirname(CARPETA_DIETA)
                if ruta == carpeta_memoria or ruta.startswith(carpeta_memoria + '\\') or \
                        re.search(r'memoria|dieta', _n(str(e.get('glob') or ''))):
                    return _prohibida(MOTIVO_SALUD)
        return NORMAL
    if h in ('WebFetch', 'WebSearch'):
        url = _n(str(e.get('url') or ''))
        if h == 'WebFetch' and re.search(TABLERO, url):                                       # 25-11
            return _prohibida(MOTIVO_TABLERO)
        if h == 'WebFetch' and (re.search(COBROS, url) or re.search(MENSAJE_ENVIA, url) or re.search(CHAT, url)):
            return _prohibida('cobros, compras, mensajes o mensajes por internet')
        if h == 'WebFetch' and re.search(r'googleapis\.com/+(?:upload/+)?(?:drive|almacenamiento)', url):     # 04-11 noche
            return _prohibida('usar la API de Almacenamiento (solo Claude, con su permiso de lectura)')
        if _tiene_tarjeta(url + ' ' + _n(str(e.get('query') or '') + ' ' + str(e.get('prompt') or ''))):
            return _prohibida('datos de tarjetas')
        return NORMAL
    if h.startswith('mcp__'):
        return clasificar_mcp(h, e)
    if h in HERRAMIENTAS_SESIONES:      # 25-11: solo con la firma de Claudia (evaluar, CLAUDIA_CONSOLA_ENVIO)
        return _prohibida(MOTIVO_SESIONES)
    if isinstance(e.get('command'), str) and e.get('command').strip():
        # 26-11 (revisión de seguridad): otra herramienta que corre una orden (Monitor, futuras): igual que Bash
        return clasificar_shell(e['command'], cwd, h)
    return NORMAL                       # Task, TodoWrite, etc.


def _edita_linea_permisos(ruta, e):
    """26-11: True si un Edit/MultiEdit de config.json toca la línea de permisos_total (aunque old_string no la
    nombre) o no se puede saber (archivo ilegible)."""
    try:
        with open(ruta, encoding='utf-8-sig') as f:
            texto = f.read()
    except OSError:
        return True
    cambios = e.get('edits') if isinstance(e.get('edits'), list) else [e]
    for c in cambios:
        viejo = str((c or {}).get('old_string') or '') if isinstance(c, dict) else ''
        if not viejo:
            continue
        i = texto.find(viejo)
        while i >= 0:
            ini = texto.rfind('\n', 0, i) + 1
            fin = texto.find('\n', i + len(viejo))
            if 'permisos_total' in texto[ini:fin if fin >= 0 else len(texto)]:
                return True
            i = texto.find(viejo, i + 1)
    return False


def _claves_config_sensibles(ruta, e):
    """04-12: nivel para un Edit/MultiEdit de config.json que toca (en las líneas que cambia o en lo que escribe) una
    clave de CLAVES_CONFIG_SENSIBLES (dieta, Claude invisible/transmisión, rutinas, silencio en reuniones). None si no."""
    try:
        with open(ruta, encoding='utf-8-sig') as f:
            texto = f.read()
    except OSError:
        texto = ''
    cambios = e.get('edits') if isinstance(e.get('edits'), list) else [e]
    tocado = []
    for c in cambios:
        if not isinstance(c, dict):
            continue
        viejo, nuevo = str(c.get('old_string') or ''), str(c.get('new_string') or '')
        tocado += [viejo, nuevo]
        i = texto.find(viejo) if viejo else -1
        while i >= 0:
            ini = texto.rfind('\n', 0, i) + 1
            fin = texto.find('\n', i + len(viejo))
            tocado.append(texto[ini:fin if fin >= 0 else len(texto)])
            i = texto.find(viejo, i + 1)
    tocado = _n(' '.join(tocado))
    for patron, nivel, desc in CLAVES_CONFIG_SENSIBLES:
        if re.search(patron, tocado):
            if nivel == 'prohibida':
                return _prohibida(desc)
            return _r(nivel, desc, 'editar|' + ruta + '|' + desc)
    return None


# ----------------------------------------------------------------- permisos de un solo uso
def _clave_secreta():
    # 25-11: la llave va cifrada con DPAPI (secretos.py, guardia_clave.bin.dpapi); si no, el claro de antes
    import secretos
    try:
        k = secretos.leer_bytes(CLAVE)
        if k and len(k) >= 32:
            return k
    except secretos.SecretoIlegible:
        return os.urandom(32)        # existe pero no se descifra: no se pisa (los permisos fallan = cerrado)
    except OSError:
        pass
    k = os.urandom(32)
    try:
        secretos.escribir_bytes(CLAVE, k)
    except OSError:
        pass
    return k


def hash_llamada(herramienta, entrada):
    e = dict(entrada or {})
    for k in ('description', 'timeout', 'run_in_background', 'dangerouslyDisableSandbox'):
        e.pop(k, None)
    if 'command' in e:
        e['command'] = re.sub(r'\s+', ' ', str(e['command'])).strip().lower()
    datos = json.dumps({'h': herramienta if not herramienta in ('Bash', 'PowerShell') else 'shell', 'e': e},
                       sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(datos.encode('utf-8')).hexdigest()[:16]


def _firma(d):
    msg = '%s|%s|%s|%s|%s' % (d.get('hash'), d.get('clave'), d.get('nivel'), d.get('pasos'), d.get('expira'))
    return hmac.new(_clave_secreta(), msg.encode('utf-8'), hashlib.sha256).hexdigest()


def _escribir_json(ruta, datos):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    tmp = ruta + '.%d.tmp' % os.getpid()
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(datos, f, ensure_ascii=False)
    os.replace(tmp, ruta)


def _leer_json(ruta):
    try:
        with open(ruta, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def limpiar_viejos():
    ahora = time.time()
    for ruta in glob.glob(os.path.join(PERMISOS, '*.json')):
        try:
            if ahora - os.path.getmtime(ruta) > VIGENCIA_PENDIENTE:
                os.remove(ruta)
        except OSError:
            pass


def crear_permiso(pendiente, pasos, como=None):
    """Claudia lo llama tras el "sí" (y "confirmo"): permiso de un solo uso, válido 60 s.
    02-12: como='huella' = "sí" en la app del celular + HUELLA verificada (huella_celular.py) en vez del "confirmo"."""
    d = {'hash': pendiente['hash'], 'clave': pendiente['clave'], 'nivel': pendiente['nivel'], 'pasos': int(pasos),
         'expira': round(time.time() + VIGENCIA_PERMISO, 3), 'descripcion': pendiente.get('descripcion', '')}
    d['firma'] = _firma(d)
    _escribir_json(os.path.join(PERMISOS, '%s.json' % d['hash']), d)
    registrar('permiso', pendiente.get('nivel'), 'Claudia', pendiente.get('descripcion', ''),
              'confirmado con "sí" en la app + HUELLA del celular' if como == 'huella' else
              'confirmado en voz alta (%d paso%s)' % (pasos, 's' if pasos > 1 else ''))
    return d


def consumir_permiso(h, clave, nivel):
    """True (y lo borra) si hay un permiso vigente, bien firmado y con los pasos suficientes para esta llamada."""
    ahora = time.time()
    for ruta in glob.glob(os.path.join(PERMISOS, '*.json')):
        if os.path.basename(ruta).startswith(('pendiente_', 'negado_', 'pedido_')):
            continue
        d = _leer_json(ruta)
        if not d:
            continue
        if float(d.get('expira') or 0) < ahora:
            try:
                os.remove(ruta)
            except OSError:
                pass
            continue
        if d.get('hash') != h and d.get('clave') != clave:
            continue
        if not hmac.compare_digest(str(d.get('firma') or ''), _firma(d)):
            continue
        if int(d.get('pasos') or 0) < PASOS.get(nivel, 9):
            continue
        try:
            os.remove(ruta)                   # un solo uso
        except OSError:
            return False                      # otro lo tomó al mismo tiempo
        return True
    return False


def pendientes_desde(t, incluir_negados=False):
    """Pendientes de confirmación (y negados) creados desde el instante t, del más nuevo al más viejo."""
    salida = []
    for ruta in glob.glob(os.path.join(PERMISOS, 'pendiente_*.json')) + \
            (glob.glob(os.path.join(PERMISOS, 'negado_*.json')) if incluir_negados else []):
        d = _leer_json(ruta)
        if d and float(d.get('t') or 0) >= t - 0.5:
            d['_ruta'] = ruta
            salida.append(d)
    return sorted(salida, key=lambda d: -float(d.get('t') or 0))


def borrar_pendiente(p):
    try:
        os.remove(p.get('_ruta') or os.path.join(PERMISOS, 'pendiente_%s.json' % p.get('hash')))
    except OSError:
        pass


def registrar(decision, nivel, herramienta, resumen, motivo=''):
    try:
        if os.path.exists(LOG) and os.path.getsize(LOG) > LOG_MAX:
            os.replace(LOG, LOG + '.1')
        with open(LOG, 'a', encoding='utf-8') as f:
            f.write('%s | %-9s | %-12s | %-10s | %s%s\n' % (
                time.strftime('%Y-%m-%d %H:%M:%S'), decision, nivel or 'normal', herramienta,
                re.sub(r'\s+', ' ', str(resumen))[:220], (' | ' + motivo) if motivo else ''))
    except OSError:
        pass


def _resumen(herramienta, entrada):
    e = entrada or {}
    if herramienta in ('Bash', 'PowerShell'):
        return str(e.get('command') or '')
    if 'file_path' in e:
        return str(e.get('file_path'))
    return json.dumps(e, ensure_ascii=False)[:300]


# --- app del celular (28-10, "_antes_celular"): Claudia lanza claude -p con CLAUDIA_ORIGEN=celular cuando el pedido
# vino del celular; el hook hereda ese entorno (Claude no lo puede cambiar). Desde el celular: lo "muy delicado",
# borrar (papelera o directo) y el COMPUTADOR (apagar/reiniciar/cerrar sesión) quedan prohibidos; lo "delicado"
# sigue con su "sí" (respondido en la app).
def desde_celular():
    return os.environ.get('CLAUDIA_ORIGEN', '').strip().lower() == 'celular'


# --- 13-11 (correos_orden.py, "_antes_mensajesorden"): Claudia lanza UNA claude -p con CLAUDIA_MENSAJES_ORDEN = pares
# hilo -> etiquetas (Label_N) firmados con HMAC (guardia_clave.bin, que Claude no puede leer), válidos 15 min. Con esa
# variable: label_thread SOLO con esos pares exactos; cualquier otra herramienta de Mensajes (o fuera de Mensajes) = prohibida.
# Sin la variable nada cambia (label_thread sigue prohibido como toda escritura de mensaje).
ENV_ORDEN_MENSAJES = 'CLAUDIA_CORREOS_ORDEN'   # el mismo nombre que usa correos_orden.py
VIGENCIA_ORDEN_MENSAJES = 900


def _firma_orden(cuerpo):
    return hmac.new(_clave_secreta(), ('orden_mensajes|' + cuerpo).encode('utf-8'), hashlib.sha256).hexdigest()


def firmar_orden_mensajes(pares, t=None):
    """Lo llama Claudia (correos_orden.py). pares = {threadId: [Label_N, ...]}."""
    limpio = {str(k): sorted({str(x) for x in v if re.fullmatch(r'Label_\d+', str(x))})
              for k, v in (pares or {}).items() if re.fullmatch(r'[0-9a-f]{8,24}', str(k))}
    cuerpo = json.dumps({'t': round(time.time() if t is None else t, 3), 'p': limpio}, sort_keys=True,
                        separators=(',', ':'))
    return cuerpo + '|' + _firma_orden(cuerpo)


def orden_mensajes_activa():
    return bool(os.environ.get(ENV_ORDEN_MENSAJES, '').strip())


def _pares_orden_mensajes():
    v = os.environ.get(ENV_ORDEN_MENSAJES, '')
    cuerpo, _, firma = v.rpartition('|')
    if not cuerpo or not hmac.compare_digest(firma, _firma_orden(cuerpo)):
        return None
    try:
        d = json.loads(cuerpo)
        edad = time.time() - float(d.get('t'))
    except (ValueError, TypeError, AttributeError):
        return None
    if edad > VIGENCIA_ORDEN_MENSAJES or edad < -60 or not isinstance(d.get('p'), dict):
        return None
    return d['p']


def permiso_orden_mensajes(entrada):
    """True solo si la llamada a label_thread es EXACTAMENTE uno de los pares firmados (sin otros campos)."""
    p = _pares_orden_mensajes()
    e = entrada if isinstance(entrada, dict) else {}
    if not p or set(e) - {'threadId', 'labelIds'}:
        return False
    ids = e.get('labelIds')
    if not isinstance(ids, list) or not ids or not all(isinstance(x, str) and re.fullmatch(r'Label_\d+', x)
                                                       for x in ids):
        return False
    return set(ids) <= set(p.get(str(e.get('threadId') or '')) or [])


# --- 19-11 (consultor_proyectos.py, "_antes_consultor_20261119"): Claudia lanza UNA claude -p con CLAUDIA_CONSULTOR=1
# ("¿qué puedo adelantar?", "¿qué le pido a X?"). Con esa variable SOLO pasan estas herramientas de LECTURA de los
# conectores Chat y Almacenamiento (y leer un Doc/Sheet); todo lo demás (enviar, programar, reaccionar, crear,
# compartir, copiar, borrar, Bash, archivos...) = prohibido. Solo hace al guardia más estricto (sin la variable nada
# cambia), así que no importa quién la ponga.
ENV_CONSULTOR = 'CLAUDIA_CONSULTOR'
LECTURA_CONSULTOR = re.compile(
    r'^mcp__claude_ai_Slack__slack_(?:search_public_and_private|search_channels|search_users|read_channel|'
    r'read_thread|read_user_profile|list_user_channels|list_channel_members)$|'
    r'^mcp__claude_ai_Google_Drive__(?:search_files|get_file_metadata|read_file_content|list_recent_files|'
    r'list_shared_drives|get_shared_drive_metadata)$|'
    r'^mcp__claude_ai_Google_Docs__read_doc$|^mcp__claude_ai_Google_Sheets__(?:get_values|get_spreadsheet)$')


def consultor_activo():
    return bool(os.environ.get(ENV_CONSULTOR, '').strip())


# --- 19-11 (resumenes_auto.py, "_antes_resumenes_auto_20261119"): Claudia lanza claude -p con CLAUDIA_RESUMENES=1 para buscar la
# transcripción de una reunión y armar el resumen. Con esa variable SOLO pasan estas LECTURAS de Reuniones, Almacenamiento
# (notas/transcripción de Meet), Google Docs y claude.ai Meetings; todo lo demás (compartir, mover, renombrar,
# crear, borrar, Bash, archivos, otros conectores...) = prohibido. Solo hace al guardia más estricto.
ENV_RESUMENES = 'CLAUDIA_RESUMENES'
LECTURA_RESUMENES = re.compile(
    r'^mcp__claude_ai_Fireflies__fireflies_(?:get_transcripts|get_transcript|get_summary|get_transcript_parts|'
    r'search|fetch)$|'
    r'^mcp__claude_ai_Google_Drive__(?:search_files|get_file_metadata|read_file_content|list_recent_files)$|'
    r'^mcp__claude_ai_Google_Docs__read_doc$|'
    r'^mcp__claude_ai_Meetings__(?:list_meetings|get_meeting|get_meeting_transcript|get_meeting_action_items)$')


def resumenes_activo():
    return bool((os.environ.get(ENV_RESUMENES) or os.environ.get('CLAUDIA_ACTAS') or '').strip())


# --- 25-11 (consola_claude.py, "_antes_consola_claude_20261125"): "Claude, dile a la consola: X". Claudia lanza UNA claude -p
# (Haiku, solo la herramienta SendMessage) con CLAUDIA_CONSOLA_ENVIO = {destino, huella del texto} firmado con HMAC
# (guardia_clave.bin), válido 2 min y de UN solo uso. Con esa variable: SendMessage SOLO con ese destino y ese texto
# exactos; cualquier otra herramienta = prohibida. Sin la variable, SendMessage/ListAgents (mensajes a otras sesiones
# de Claude Code) = PROHIBIDO para todo claude -p de Claude: solo el camino local de Claudia, tras el "sí" del usuario.
ENV_CONSOLA = 'CLAUDIA_CONSOLA_ENVIO'
VIGENCIA_CONSOLA = 120
HERRAMIENTAS_SESIONES = ('SendMessage', 'ListAgents')
MOTIVO_SESIONES = ('mandar mensajes a otras sesiones de Claude Code (solo Claudia lo hace, cuando el usuario lo dice '
                   'por voz en el PC y confirma con "sí")')


def _firma_consola(cuerpo):
    return hmac.new(_clave_secreta(), ('consola|' + cuerpo).encode('utf-8'), hashlib.sha256).hexdigest()


def _huella_texto(texto):
    return hashlib.sha256(str(texto or '').strip().encode('utf-8')).hexdigest()


def firmar_consola(destino, mensaje, t=None):
    """Lo llama Claudia (consola_claude.py) tras el "sí" del usuario."""
    cuerpo = json.dumps({'t': round(time.time() if t is None else t, 3), 'to': str(destino or ''),
                         'h': _huella_texto(mensaje)}, sort_keys=True, separators=(',', ':'))
    return cuerpo + '|' + _firma_consola(cuerpo)


def consola_activa():
    return bool(os.environ.get(ENV_CONSOLA, '').strip())


def permiso_consola(entrada):
    """(True, '') solo si la llamada a SendMessage es EXACTAMENTE el destino y el texto firmados, la firma vale, no
    venció y no se usó antes. Si no, (False, motivo)."""
    v = os.environ.get(ENV_CONSOLA, '')
    cuerpo, _, firma = v.rpartition('|')
    if not cuerpo or not hmac.compare_digest(firma, _firma_consola(cuerpo)):
        return False, 'mensaje a la consola sin la firma de Claudia'
    try:
        d = json.loads(cuerpo)
        edad = time.time() - float(d.get('t'))
    except (ValueError, TypeError, AttributeError):
        return False, 'mensaje a la consola con una firma ilegible'
    if edad > VIGENCIA_CONSOLA or edad < -60:
        return False, 'el permiso para mandar a la consola venció'
    e = entrada if isinstance(entrada, dict) else {}
    # Claude Code agrega a lo que ve el hook "type": "message", "recipient" (= to), "content" (= message) y
    # "recipient_kind" (medido el 25-11); nada de difusión ni avisos
    extra = sorted(set(e) - {'to', 'message', 'summary', 'type', 'recipient', 'content', 'recipient_kind'})
    if extra or e.get('notify_when_idle'):
        return False, 'mensaje a la consola con opciones extra (%s)' % ', '.join(extra or ['notify_when_idle'])
    if e.get('type') not in (None, 'message') or ('recipient' in e and str(e.get('recipient') or '').strip()
                                                  != str(e.get('to') or '').strip()):
        return False, 'mensaje a la consola de otro tipo o a otro destinatario'
    if 'content' in e:                     # "content" es una vista previa: igual al mensaje o su comienzo + "…"
        cont, msg = str(e.get('content') or '').strip(), str(e.get('message') or '').strip()
        if cont != msg and not (cont.endswith('…') and msg.startswith(cont[:-1].rstrip())):
            return False, 'el texto no es exactamente el que confirmó el usuario'
    if not isinstance(e.get('recipient_kind', ''), str) or len(str(e.get('recipient_kind', ''))) > 40:
        return False, 'mensaje a la consola con un destinatario raro'
    if str(e.get('to') or '').strip() != str(d.get('to') or '').strip():
        return False, 'mensaje a otra consola distinta de la que confirmó el usuario'
    if not hmac.compare_digest(_huella_texto(e.get('message')), str(d.get('h') or '')):
        return False, 'el texto no es exactamente el que confirmó el usuario'
    marca = os.path.join(PERMISOS, 'consola_%s.usado' % firma[:20])
    try:
        os.makedirs(PERMISOS, exist_ok=True)
        with open(marca, 'x', encoding='utf-8') as f:      # 'x': si ya existe, ya se usó
            f.write(str(time.time()))
    except FileExistsError:
        return False, 'ese mensaje a la consola ya se mandó (permiso de un solo uso)'
    except OSError:
        return False, 'no pude anotar el permiso de un solo uso'
    return True, ''


# --- 02-12 (slack_borrador.py, "_antes_compra_mensajes_20261202"): "Claude, escríbele a X por Chat que ..." deja un
# BORRADOR en Chat (decisión del usuario del 02-12: él lo envía). Claudia lanza UNA claude -p (Haiku, solo la
# herramienta chat_send_message_draft) con CLAUDIA_CHAT_BORRADOR = {canal (ID del usuario de Chat), huella del texto}
# firmado con HMAC (guardia_clave.bin), válido 2 min y de UN solo uso. Con esa variable: el borrador SOLO a ese canal y
# con ese texto exactos; cualquier otra herramienta = prohibida. Sin la variable nada cambia: escribir en Chat (enviar,
# programar, borradores...) sigue PROHIBIDO para todo claude -p de Claude.
ENV_CHAT_BORRADOR = 'CLAUDIA_SLACK_BORRADOR'   # el mismo nombre que usa slack_borrador.py
VIGENCIA_CHAT_BORRADOR = 120
CHAT_BORRADOR = 'mcp__claude_ai_Slack__slack_send_message_draft'


def _firma_chat_borrador(cuerpo):
    return hmac.new(_clave_secreta(), ('slack_borrador|' + cuerpo).encode('utf-8'), hashlib.sha256).hexdigest()


def firmar_chat_borrador(canal, mensaje, t=None):
    """Lo llama Claudia (slack_borrador.py) tras el "sí" del usuario."""
    cuerpo = json.dumps({'t': round(time.time() if t is None else t, 3), 'c': str(canal or ''),
                         'h': _huella_texto(mensaje)}, sort_keys=True, separators=(',', ':'))
    return cuerpo + '|' + _firma_chat_borrador(cuerpo)


def chat_borrador_activo():
    return bool(os.environ.get(ENV_CHAT_BORRADOR, '').strip())


def permiso_chat_borrador(entrada, marcar=True):
    """(True, '') solo si la llamada a slack_send_message_draft es EXACTAMENTE el canal y el texto firmados (sin hilo
    ni archivos), la firma vale, no venció y no se usó antes. Si no, (False, motivo)."""
    v = os.environ.get(ENV_CHAT_BORRADOR, '')
    cuerpo, _, firma = v.rpartition('|')
    if not cuerpo or not hmac.compare_digest(firma, _firma_chat_borrador(cuerpo)):
        return False, 'borrador de Chat sin la firma de Claudia'
    try:
        d = json.loads(cuerpo)
        edad = time.time() - float(d.get('t'))
    except (ValueError, TypeError, AttributeError):
        return False, 'borrador de Chat con una firma ilegible'
    if edad > VIGENCIA_CHAT_BORRADOR or edad < -60:
        return False, 'el permiso para el borrador de Chat venció'
    e = entrada if isinstance(entrada, dict) else {}
    extra = sorted(set(e) - {'channel_id', 'message'})
    if extra:
        return False, 'borrador de Chat con opciones extra (%s)' % ', '.join(extra)
    if not re.fullmatch(r'[UCDG][A-Z0-9]{6,14}', str(d.get('c') or '')) or \
            str(e.get('channel_id') or '').strip() != str(d.get('c') or ''):
        return False, 'borrador de Chat para otra persona o canal distinto del que confirmó el usuario'
    if not hmac.compare_digest(_huella_texto(e.get('message')), str(d.get('h') or '')):
        return False, 'el texto no es exactamente el que confirmó el usuario'
    if not marcar:
        return True, ''
    marca = os.path.join(PERMISOS, 'chat_borrador_%s.usado' % firma[:20])
    try:
        os.makedirs(PERMISOS, exist_ok=True)
        with open(marca, 'x', encoding='utf-8') as f:      # 'x': si ya existe, ya se usó
            f.write(str(time.time()))
    except FileExistsError:
        return False, 'ese borrador de Chat ya se hizo (permiso de un solo uso)'
    except OSError:
        return False, 'no pude anotar el permiso de un solo uso'
    return True, ''


def huella_celular_activa():
    """02-12 (huella_celular.py): True si desde el celular lo muy delicado se puede confirmar con la HUELLA (config
    `celular_huella_delicado`, true por defecto, y alguna huella registrada en claves\\celular_huella.json).
    GUARDIA_HUELLA=0/1 lo fuerza (pruebas; Claude no puede cambiar el entorno del hook)."""
    forzado = os.environ.get('GUARDIA_HUELLA', '').strip()
    if forzado in ('0', '1'):
        return forzado == '1'
    try:
        with open(os.path.join(BASE, 'config.json'), encoding='utf-8') as f:
            if json.load(f).get('celular_huella_delicado', True) is False:
                return False
    except (OSError, ValueError, AttributeError):
        return False
    try:
        import secretos
        return secretos.existe(os.path.join(BASE, 'claves', 'celular_huella.json'))
    except Exception:
        return False


def mas_estricto_celular(c):
    clave = str(c.get('clave') or '')
    if c['nivel'] in ('muy_delicada', 'papelera') or clave.startswith(('papelera|', 'equipo|')):
        # 02-12 (huella): con la huella del celular registrada, lo muy delicado y borrar a la papelera se confirman
        # con "sí" en la app + HUELLA (desafío firmado, ver huella_celular.py). El COMPUTADOR (apagar/reiniciar)
        # sigue solo desde el PC. Lo prohibido nunca llega aquí (ya viene como 'prohibida').
        if not clave.startswith('equipo|') and huella_celular_activa():
            if c['nivel'] == 'papelera':
                return c                          # borrar directo: igual se le dice que use la papelera
            return dict(c, nivel='muy_delicada', huella=True, celular=True)
        m = 'Eso hazlo desde el PC (%s no se puede pedir desde el celular)' % c.get('descripcion', 'esto')
        return dict(c, nivel='prohibida', motivo=m, celular=True,
                    descripcion=c.get('descripcion') or 'borrar algo')
    return c


def evaluar(datos):
    """Decisión del hook: (decision, razon, info). decision: None (normal), 'deny' o 'allow'."""
    herramienta = datos.get('tool_name') or ''
    entrada = datos.get('tool_input') or {}
    cwd = datos.get('cwd')
    resumen = _resumen(herramienta, entrada)
    try:
        c = clasificar(herramienta, entrada, cwd)
    except Exception as ex:                       # si el guardia falla, lo más estricto
        c = _r('muy_delicada', 'una acción que el guardia no pudo revisar (%s)' % type(ex).__name__,
               'error|' + resumen[:200])
    # 25-11 (consola_claude): mensajes a otras sesiones de Claude Code
    if consola_activa():
        if herramienta == 'SendMessage' and not desde_celular():
            ok, motivo = permiso_consola(entrada)
            if ok:
                registrar('permite', 'muy_delicada', herramienta, resumen, 'mensaje a la consola confirmado por voz')
                return 'allow', 'Mensaje a la consola confirmado en voz alta por el usuario (guardia de Claudia).', None
            c = _prohibida(motivo)
        else:
            c = _prohibida('al mandar un mensaje a la consola solo se usa SendMessage con el texto que confirmó el '
                           'usuario')
    elif herramienta in HERRAMIENTAS_SESIONES:
        c = _prohibida(MOTIVO_SESIONES)
    if c is not None and herramienta in HERRAMIENTAS_SESIONES and desde_celular():
        c = dict(c, celular=True, descripcion='mandar mensajes a la consola de Claude Code')
    # 02-12 (slack_borrador.py): borrador en Chat confirmado por voz; con la variable, nada más pasa
    if chat_borrador_activo():
        if herramienta == CHAT_BORRADOR:
            ok, motivo = permiso_chat_borrador(entrada)
            if ok:
                registrar('permite', 'delicada', herramienta, resumen, 'borrador de Chat confirmado por voz')
                return 'allow', 'Borrador de Chat confirmado en voz alta por el usuario (guardia de Claudia).', None
            c = _prohibida(motivo)
        else:
            c = _prohibida('al dejar un borrador en Chat solo se usa slack_send_message_draft con el texto que '
                           'confirmó el usuario')
    if orden_mensajes_activa() and not herramienta.startswith('mcp__claude_ai_Gmail__'):
        c = _prohibida('en el orden de mensajes no se usa nada fuera de Mensajes')       # 13-11: solo más estricto
    if consultor_activo() and not LECTURA_CONSULTOR.match(herramienta):              # 19-11: consultor de proyectos
        c = _prohibida('en la consulta de proyectos solo se LEE Chat y Almacenamiento (nada se envía, comparte ni cambia)')
    if resumenes_activo() and not LECTURA_RESUMENES.match(herramienta):                       # 19-11: resumenes automáticas
        c = _prohibida('al armar un resumen solo se LEE la transcripción (Reuniones/Almacenamiento/Meetings); nada se sube, '
                       'comparte ni cambia')
    if c is not None and desde_celular():
        c = mas_estricto_celular(c)
    if c is None:
        registrar('pasa', 'normal', herramienta, resumen)
        return None, '', None
    nivel = c['nivel']
    if nivel == 'prohibida' and c.get('celular'):
        registrar('niega', nivel, herramienta, resumen, c.get('motivo', ''))
        return 'deny', ('GUARDIA DE CLAUDIA: el usuario te habla desde su CELULAR (fuera del PC) y esta acción (%s) '
                        'solo se puede hacer desde el PC. No la hagas ni busques otra forma. Dile al usuario solo: '
                        '"Eso hazlo desde el PC."' % c['descripcion']), c
    if nivel == 'prohibida':
        registrar('niega', nivel, herramienta, resumen, c.get('motivo', ''))
        h = hash_llamada(herramienta, entrada)
        try:
            _escribir_json(os.path.join(PERMISOS, 'negado_%s.json' % h),
                           {'hash': h, 'nivel': nivel, 'descripcion': c['descripcion'], 't': time.time()})
        except OSError:
            pass
        return 'deny', ('GUARDIA DE CLAUDIA: acción PROHIBIDA (%s). No la hagas ni busques otra forma de hacerla. '
                        'Dile al usuario en una frase corta que eso está bloqueado por seguridad.' % c['motivo']), c
    if nivel == 'papelera':
        registrar('niega', 'delicada', herramienta, resumen, 'borrado directo: debe usar la papelera')
        return 'deny', ('GUARDIA DE CLAUDIA: no se borra directo (Remove-Item, del, rm, rmdir y parecidos están '
                        'bloqueados). Para borrar usa SIEMPRE esta orden, que manda a la papelera y que Claudia '
                        'confirma con el usuario: ' + PAPELERA_CMD + ' (una ruta por vez; acepta * para varios).'), c
    h = hash_llamada(herramienta, entrada)
    if consumir_permiso(h, c['clave'], nivel):
        registrar('permite', nivel, herramienta, resumen, 'permiso de un solo uso (confirmado): ' + c['descripcion'])
        return 'allow', 'Confirmado en voz alta por el usuario (guardia de Claudia).', c
    pregunta = c.get('pregunta') or '¿Seguro que quieres %s?' % c['descripcion']
    pend = {'hash': h, 'clave': c['clave'], 'nivel': nivel, 'pasos': PASOS[nivel], 'descripcion': c['descripcion'],
            'pregunta': pregunta, 'herramienta': herramienta, 'resumen': resumen[:1500], 't': time.time()}
    if c.get('huella'):
        pend['huella'] = True                     # 02-12: desde el celular el 2.º paso es la huella de la app
    try:
        limpiar_viejos()
        _escribir_json(os.path.join(PERMISOS, 'pendiente_%s.json' % h), pend)
    except OSError:
        pass
    registrar('pregunta', nivel, herramienta, resumen, c['descripcion'])
    return 'deny', ('GUARDIA DE CLAUDIA: esta acción necesita que el usuario la confirme en voz alta. NO la hagas '
                    'de otra forma ni con otro comando. Responde SOLO con esta pregunta, tal cual, y termina con '
                    'la marca [CONFIRMAR]: "%s" [CONFIRMAR]. Cuando el usuario confirme, vuelve a ejecutar '
                    'exactamente la misma llamada.' % pregunta), c


def main_hook():
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stdin.reconfigure(encoding='utf-8')
    except Exception:
        pass
    # 13-11 (idea 2 de Domain, "fallar cerrado"): mensaje ilegible, vacío o sin nombre de herramienta = NEGAR
    # (antes se trataba como {} y pasaba). Claude Code siempre manda tool_name, así que el uso normal no cambia.
    try:
        datos = json.loads(sys.stdin.read() or 'null')
    except ValueError:
        datos = None
    if not isinstance(datos, dict) or not isinstance(datos.get('tool_name'), str) or not datos.get('tool_name').strip():
        try:
            registrar('niega', 'muy delicada', '', 'mensaje ilegible', 'falla cerrado')
        except Exception:
            pass
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                                 'permissionDecisionReason': 'El guardia de Claude no pudo leer esta '
                                                 'llamada, así que la niega por seguridad. No la reintentes.'}},
                         ensure_ascii=False))
        return 0
    decision, razon, _ = evaluar(datos)
    if decision:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': decision,
                                                 'permissionDecisionReason': razon}}, ensure_ascii=False))
    return 0


# ----------------------------------------------------------------- confirmación por voz (la usa claudia.py)
SI_CORTO = re.compile(r'^(ok|okey|okay|bueno|por favor|porfa)\b')     # 27-10: solo en respuestas de <= 3 palabras
SI = re.compile(r'^(si|sii+|sip|si si|dale|hazlo|claro|seguro|correcto|afirmativo|'
                r'si hazlo|si dale|si porfa|si por favor|si seguro|si quiero|de una)\b')
NO = re.compile(r'^(no|nop|nopo|nah|mejor no|cancela|cancelar|cancelalo|dejalo|deja|para|olvidalo|nada|espera|detente)\b')
CONFIRMO = re.compile(r'\b(confirmo|lo confirmo|confirmado|confirmar)\b')


def _si_no():
    """si_no.py (sinónimos de sí / no, 27-10); None si no se puede cargar (el guardia sigue con sus listas)."""
    try:
        import si_no
        return si_no
    except Exception:
        return None


def normalizar_respuesta(texto):
    return re.sub(r'[^\w\s]', ' ', _n(texto)).strip()


def tipo_respuesta(texto, paso):
    """'si' | 'confirmo' | 'no' | 'otra' para la respuesta a la pregunta del paso 1 o 2."""
    n = re.sub(r'\s+', ' ', normalizar_respuesta(texto))
    n = re.sub(r'^(claude|claudio|claudia)\s+', '', n)
    if not n:
        return 'otra'
    sn = _si_no()
    es_si = bool(SI.match(n) or (SI_CORTO.match(n) and len(n.split()) <= 3) or (sn and sn.es_si(n)))
    # 27-10: sinónimos comunes de si_no.py ("nel", "ni loco", "jamás"... / "oka", "perfecto", "genial"...). Aquí el
    # "no" con muletilla ("ya no", "ok no") cuenta, pero si parte con un sí firme ("sí, no, espera") queda en 'otra'
    # (igual se cancela) y el "sí" nunca cuenta con una negación.
    if NO.match(n) or re.search(r'\bno (lo )?(confirmo|hagas|quiero)\b', n) or (
            sn and sn.es_no(n) and not SI.match(n) and not sn._RE_FUERTE.match(n)):
        return 'no'
    if paso >= 2:
        if CONFIRMO.search(n) and not re.search(r'\bno\b', n):
            return 'confirmo'
        if es_si:
            return 'si'                       # dijo "sí" donde se pide "confirmo" (sigue pidiendo "confirmo")
        return 'otra'
    if es_si and not re.search(r'\bno\b', n) and not (sn and sn.hay_negacion(n)):
        return 'si'
    if CONFIRMO.search(n) and not re.search(r'\bno\b', n):
        return 'si'
    return 'otra'


class Confirmador:
    """Preguntas de 1 o 2 pasos con plazo de 20 s. decir(texto) habla; esperar_voz() espera a que termine de hablar.
    pend: {'descripcion', 'pregunta', 'pasos', 'origen': 'guardia'|'local', ...}"""
    SEGUNDA = 'Esto no se puede deshacer. ¿Confirmas?'

    def __init__(self, decir, log=None, esperar_voz=None, plazo=PLAZO_RESPUESTA, segundo_paso=None, remoto=None):
        self.decir, self.log = decir, log or (lambda m: None)
        self.esperar_voz = esperar_voz or (lambda: None)
        self.plazo = plazo
        # 02-12 (huella_celular.py): en lo de 2 pasos, si la respuesta viene de lejos (remoto(): app del celular),
        # segundo_paso(pend) se hace cargo (manda el desafío de huella, o dice "Eso hazlo desde el PC") y aquí se
        # suelta la pregunta: el "confirmo" escrito en la app NUNCA vale.
        self.segundo_paso = segundo_paso
        self.remoto = remoto
        self.pend, self.paso, self.hasta, self.token = None, 0, 0.0, 0
        self.avisado_confirmo = False
        self.lock = threading.Lock()

    def activa(self):
        return self.pend is not None

    def preguntar(self, pend, ya_dicho=False):
        with self.lock:
            self.pend, self.paso, self.avisado_confirmo = pend, 1, False
        if not ya_dicho:
            self.decir(pend.get('pregunta') or '¿Seguro que quieres %s?' % pend['descripcion'])
        self.log('Guardia: pregunto (%s, %d paso%s): %s' % (pend.get('nivel', ''), pend.get('pasos', 1),
                                                            's' if pend.get('pasos', 1) > 1 else '', pend['descripcion']))
        self._vigilar()

    def _vigilar(self):
        with self.lock:
            self.token += 1
            token = self.token
            self.hasta = time.time() + self.plazo + 60      # provisorio, mientras habla

        def vigilar():
            try:
                self.esperar_voz()
            except Exception:
                pass
            with self.lock:
                if self.token != token:
                    return
                self.hasta = time.time() + self.plazo
            while True:
                time.sleep(0.2)
                with self.lock:
                    if self.token != token or self.pend is None:
                        return
                    if time.time() < self.hasta:
                        continue
                    pend, self.pend = self.pend, None
                self._cerrar(pend)
                self.log('Guardia: sin respuesta en %d s, cancelado: %s' % (self.plazo, pend['descripcion']))
                registrar('cancela', pend.get('nivel'), 'Claudia', pend['descripcion'], 'sin respuesta en %d s' % self.plazo)
                self.decir('Como no respondiste, no lo hice.')
                return
        threading.Thread(target=vigilar, daemon=True).start()

    def cancelar(self, motivo='cancelado'):
        with self.lock:
            pend, self.pend = self.pend, None
            self.token += 1
        if pend:
            self._cerrar(pend)
            registrar('cancela', pend.get('nivel'), 'Claudia', pend['descripcion'], motivo)
        return pend

    def _es_remoto(self):
        if self.remoto is None:
            return False
        try:
            return bool(self.remoto())
        except Exception:
            return True                       # si no se sabe de dónde vino, lo más estricto

    @staticmethod
    def _cerrar(pend):
        if pend.get('origen') == 'guardia':
            borrar_pendiente(pend)

    def responder(self, texto):
        """(resultado, pend): None (no hay pregunta), 'otra' (habló de otra cosa: se canceló), 'no', 'seguir'
        (falta el 2.º paso) o 'hecho' (confirmado: hay que ejecutar pend)."""
        with self.lock:
            pend, paso = self.pend, self.paso
            vencida = pend is not None and time.time() > self.hasta
        if pend is None:
            return None, None
        if vencida:
            self.cancelar('respuesta fuera de plazo')
            return 'otra', None
        r = tipo_respuesta(texto, paso)
        if r == 'no':
            self.cancelar('el usuario dijo que no')
            self.decir('Ok, no lo hago.')
            return 'no', pend
        if r == 'otra':
            self.cancelar('el usuario habló de otra cosa')
            self.log('Guardia: cancelado (habló de otra cosa): %s' % pend['descripcion'])
            return 'otra', pend
        if int(pend.get('pasos', 1)) >= 2 and self.segundo_paso is not None and self._es_remoto():
            with self.lock:
                self.pend = None
                self.token += 1
            self._cerrar(pend)
            try:
                tomado = bool(self.segundo_paso(pend))
            except Exception as e:
                self.log('Guardia: falló el paso de la huella (%s): no lo hago' % type(e).__name__)
                tomado = False
            if not tomado:                    # sin huella posible: lo muy delicado desde lejos no se hace
                registrar('cancela', pend.get('nivel'), 'Claudia', pend['descripcion'], 'desde el celular sin huella')
                self.decir('Eso hazlo desde el PC.')
            return 'huella', pend
        if paso == 1 and int(pend.get('pasos', 1)) >= 2:
            with self.lock:
                self.paso = 2
            self.decir(self.SEGUNDA)
            self._vigilar()
            return 'seguir', pend
        if paso >= 2 and r != 'confirmo':
            if not self.avisado_confirmo:
                self.avisado_confirmo = True
                self.decir('Para hacerlo tienes que decir: confirmo.')
                self._vigilar()
                return 'seguir', pend
            self.cancelar('no dijo "confirmo"')
            self.decir('Ok, no lo hago.')
            return 'no', pend
        with self.lock:
            self.pend = None
            self.token += 1
        self._cerrar(pend)                    # el pendiente ya se respondió: que no se vuelva a preguntar
        return 'hecho', pend


if __name__ == '__main__':
    if len(sys.argv) > 2 and sys.argv[1] == '--probar':
        try:
            sys.stdout.reconfigure(encoding='utf-8')
        except Exception:
            pass
        herr = 'PowerShell'
        c = clasificar(herr, {'command': ' '.join(sys.argv[2:])}, os.getcwd())
        print(json.dumps(c or {'nivel': 'normal'}, ensure_ascii=False, indent=1))
        sys.exit(0)
    sys.exit(main_hook())
