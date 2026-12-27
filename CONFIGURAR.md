# CONFIGURAR Claudia / Claudia — cómo dejarlo andando

Claudia es un asistente de escritorio para Windows que habla, escucha y ayuda con el PC. Este archivo
explica cómo conectarlo con Claude Code, OpenCode, Google Calendar y los servicios que el código usa
de verdad. Basado en los imports y archivos reales del proyecto.

> English version: [CONFIGURE.md](CONFIGURE.md).

> Necesitas Python 3.12 y Node.js (para el personaje en pantalla).

## 1. Requisitos
- Windows 10 u 11, Python 3.12 (con `pip`). Se recomienda un entorno virtual: `python -m venv venv`.
- Micrófono y parlantes para la parte de voz.

## 2. Instalar
Lo más fácil: doble clic en **`install.bat`** (o `instalar.bat`). Crea el `venv`, instala
`requirements.txt`, copia `config.ejemplo.json` a `config.json` y corre el **primer arranque**
(`primer_arranque.py`).

Manual:
```
py -3.12 -m venv venv
venv\Scripts\python.exe -m pip install -r requirements.txt
copy config.ejemplo.json config.json
venv\Scripts\python.exe primer_arranque.py
```

## 3. Configuración básica
`primer_arranque.py` te pregunta lo esencial y lo guarda en `config.json`:
- **Motor de IA:** `claude` (Claude Code) u `opencode`.
- **Idioma de la voz:** `ja` (japonés, por defecto) o `es`.
- **Idiomas del texto** en pantalla: `en+es`, `es`, etc. (se combinan con `+`).
- **País** (código ISO, ej. `CL`) para clima y feriados.
- **Palabra de activación** (por defecto `claudia`).
- **PIN de control remoto** (opcional).

Puedes cambiar todo después desde el menú de Claudia o editando `config.json`. El archivo de ejemplo
(`config.ejemplo.json`) es genérico y no trae datos personales.

## 4. Conectar Claude Code
Se usa la orden `claude -p` (modo "print"). No guarda ninguna clave: usa la sesión de Claude Code que
ya tengas iniciada.
1. Instalá Claude Code (herramienta de Anthropic) y ejecutá `claude` una vez para iniciar sesión.
2. En `config.json`: `"motor_claude": "claude"` y elegí `"modelo_claude"` (ej. `haiku`).
3. Claudia llamará a `claude` desde la consola; no necesitás poner ningún token en el código.

## 5. Usar OpenCode si no tienes Claude
1. Instalá OpenCode y configurá tu proveedor/modelo (`opencode` te guía).
2. En `config.json`: `"motor_claude": "opencode"` y el modelo en `"opencode_modelo"`.
3. Claudia llamará a `opencode run` en vez de `claude`. Todo lo demás funciona igual.

## 6. Google Calendar (credenciales propias)
El código lee y (si lo permitís) crea/mueve/borra eventos con la API oficial de Google.
1. Entrá a https://console.cloud.google.com y creá un proyecto.
2. Habilitá "Google Calendar API".
3. Configurá la "pantalla de consentimiento OAuth" (tipo externo; agregarte como usuario de prueba).
4. Creá una credencial "ID de cliente OAuth" de tipo "Aplicación de escritorio".
5. Descargá el JSON del cliente y guardalo como `credenciales_google.json` en esta carpeta.
6. Arranca Claudia y di "Claudia, conecta mi calendario", o usa el menú Avanzado. Se abre el
   navegador para dar permiso; el token queda guardado (cifrado con DPAPI, `secretos.py`).
Permisos: `calendar.readonly` (leer) y `calendar.events` (crear/mover/borrar), cada uno con su token.

## 7. Otras APIs y servicios que el código usa de verdad
- **Discord** (`discord.py`): creá un bot en https://discord.com/developers, copiá su token y ponelo
  en la configuración de Discord de Claudia. Activá los "intents" que uses.
- **Luces / enchufes (TinyTuya, `tinytuya`)**: necesitás `dev_id`, `ip` local y `local_key` de cada
  dispositivo (los da la app Tuya/Smart Life).
- **VOICEVOX** (voz japonesa; opcional pero recomendado): es la voz por defecto cuando NO hay servidor RVC.
  Pasos en Windows (sin permisos de administrador):
  1. Lo más fácil: al ejecutar **`install.bat`** (o `instalar.bat`) te pregunta si quieres descargar e
     instalar VOICEVOX (s/n). Si dices sí, lo baja de la release oficial de GitHub y lo deja en
     `herramientas\voicevox\windows-cpu\run.exe`, que es donde `voicevox_voz.py` lo busca.
  2. Puedes instalarlo cuando quieras con:
     `venv\Scripts\python.exe herramientas\instalar_voicevox.py`
     (añade `--verificar` para solo comprobar que la URL y el nombre del archivo de la última
     release existen de verdad, sin descargar el motor).
  3. Manual: descarga `voicevox_engine-windows-cpu-<version>.7z.001` desde
     https://github.com/VOICEVOX/voicevox_engine/releases (o el paquete "VOICEVOX" de
     https://voicevox.hiroshiba.jp/), descomprímelo con 7-Zip y deja `run.exe` en
     `herramientas\voicevox\windows-cpu\`. Claudia lo arranca solo en el puerto 50121
     (`run.exe --host 127.0.0.1 --port 50121`).
  4. La voz que usa Claudia es el **`speaker` 119 = 夜語トバリ**. **Crédito obligatorio al
     publicar audio: `VOICEVOX:夜語トバリ`.** Respeta los términos de uso de ese personaje
     (https://voicevox.hiroshiba.jp/). Si VOICEVOX no está instalado, Claudia habla con
     edge-tts `es-MX-DaliaNeural`. (Si además instalas el servidor RVC en `rvc\`, se usa esa voz
     y VOICEVOX queda como respaldo.)
- **faster-whisper** (voz a texto) y **edge-tts / piper / sherpa-onnx** (texto a voz): sin cuenta;
  usan modelos locales que se descargan la primera vez.
- **openwakeword** (palabra clave): modelo local, sin cuenta.
- **ytmusicapi / yt-dlp** (música) y **trafilatura** (leer webs): sin cuenta propia.
- **Cámara** (`opencv-python`, `mediapipe`, `winrt`): usa la cámara del PC, sin cuenta.

## 8. Gmail, Slack y Drive
El código NO guarda credenciales propias de Gmail, Slack ni Drive. Se conectan por los **conectores
de Claude** (`mcp__claude_ai_*` en `conectores.py`) o los de **OpenCode**. Claudia solo los usa; para
el correo abre un borrador de Gmail y vos apretás Enviar.

## 9. Personajes
Para crear tus propios personajes (paquetes) mira `CHARACTERS.md`. Claudia es el personaje de serie.

## 10. Seguridad
- No subas a ningún lado `config.json`, `credenciales_google.json` ni los `token_google*.json`.
- Si compartís el proyecto, compartí solo `config.ejemplo.json` (y nada de `personajes/`, `memoria/`,
  `historial/`, `claves/`).
