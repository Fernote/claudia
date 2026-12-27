# Privacy / Privacidad

## English

### What stays ONLY on your PC
- **Config:** `config.json` (microphone, voice, AI engine, country, etc.).
- **State:** `estado.json`, `pc_estado.json`, `pc_cache.json`.
- **Memory and personal data:** `memoria/`, `historial/`, `notas/`, `proyectos/`, `informes/`,
  `capturas/`, `canciones/`, `pruebas_diario/`, `trabajo/`.
- **Chat history and diary:** `historial_chat.jsonl` and the personal diary.
- **Audio and voices:** `cache_voz/`, `grabaciones_proyecto/`, `tmp/` (audio of each sentence).
- **Keys and credentials (encrypted):** `claves/`, `memoria/clave_celular.bin`, Google tokens
  (`token_google*.json`) and other secrets. They are encrypted with Windows **DPAPI** (`secretos.py`):
  only your Windows user can read them on that PC.
- **Backups and outputs:** `respaldos/`, `salida/`, `obra/`.

All of this is in `.gitignore`: it is **never uploaded** to any repository.

### What LEAVES your PC (only if you use it)
- **Your text requests** go to the **AI engine** you choose: **Claude Code** (Anthropic) or
  **OpenCode** (your provider). That service's policies apply there.
- **Google Calendar:** if you connect your calendar, Claudia uses the Google API with **your own**
  credentials (`credenciales_google.json`) to read/create events.
- **Weather:** a weather service is queried over the internet (per `clima.py`).
- **Discord / Slack / mail:** only if you configure those connectors; Claudia stores no keys for them.
- **Web / YouTube / music searches:** they use the internet when you ask for something that needs it.

### What it does NOT do
- **No telemetry** and no data sent to this project.
- Your keys, memory, recordings and config are **never uploaded** anywhere.
- **Speech-to-text** (faster-whisper) and **text-to-speech** (VOICEVOX / edge-tts / piper) run
  **on your PC** (VOICEVOX and Whisper are local; edge-tts uses Microsoft's service only to synthesize
  the sentence).

### Remote control from your phone
It requires the app **signature** and (unless you disable it) **fingerprint/PIN**. It's recommended to
use it only on your home network or via Tailscale. The PIN is stored **encrypted** (only its PBKDF2 hash).

### How to delete everything
With Claudia closed, you can delete `config.json`, `estado.json`, `memoria/`, `historial/`, `cache_voz/`,
`tmp/`, `respaldos/` and `salida/`. Nothing remains outside your PC.

---

## Español

### Qué queda SOLO en tu PC
- **Configuración:** `config.json` (micrófono, voz, motor de IA, país, etc.).
- **Estado:** `estado.json`, `pc_estado.json`, `pc_cache.json`.
- **Memoria y datos personales:** `memoria/`, `historial/`, `notas/`, `proyectos/`, `informes/`,
  `capturas/`, `canciones/`, `pruebas_diario/`, `trabajo/`.
- **Historial de chat y diario:** `historial_chat.jsonl` y el diario personal.
- **Audios y voces:** `cache_voz/`, `grabaciones_proyecto/`, `tmp/` (audios de cada frase).
- **Claves y credenciales (cifradas):** `claves/`, `memoria/clave_celular.bin`, tokens de Google
  (`token_google*.json`) y demás secretos. Se cifran con **DPAPI** de Windows (`secretos.py`): solo
  tu usuario de Windows puede leerlos en ese PC.
- **Respaldos y salidas:** `respaldos/`, `salida/`, `obra/`.

Todo esto está en el `.gitignore`: **no se sube** a ningún repositorio.

### Qué SALE de tu PC (solo si lo usas)
- **Tus pedidos de texto** van al **motor de IA** que elijas: **Claude Code** (Anthropic) u
  **OpenCode** (tu proveedor). Ahí se aplican las políticas de ese servicio.
- **Google Calendar:** si conectas tu calendario, Claudia usa la API de Google con **tus propias**
  credenciales (`credenciales_google.json`) para leer/crear eventos.
- **Clima:** se consulta un servicio de clima por internet (según `clima.py`).
- **Discord / Slack / correo:** solo si configurás esos conectores; Claudia no guarda sus claves.
- **Búsquedas web / YouTube / música:** usan internet cuando pedís algo que lo requiera.

### Qué NO hace
- **No hay telemetría** ni envío de datos a este proyecto.
- **No se suben** tus claves, tu memoria, tus grabaciones ni tu config a ningún lado.
- La **voz a texto** (faster-whisper) y la **voz de salida** (VOICEVOX / edge-tts / piper) corren
  **en tu PC** (VOICEVOX y Whisper son locales; edge-tts usa el servicio de Microsoft solo para
  sintetizar la frase).

### Control remoto desde el celular
Requiere la **firma** de la app y, salvo que lo desactives, **huella/PIN**. Se recomienda usarlo
solo en la red de tu casa o por Tailscale. El PIN se guarda **cifrado** (solo su hash PBKDF2).

### Cómo borrar todo
Cerrando Claudia, puedes borrar `config.json`, `estado.json`, `memoria/`, `historial/`, `cache_voz/`,
`tmp/`, `respaldos/` y `salida/`. No queda nada fuera de tu PC.
