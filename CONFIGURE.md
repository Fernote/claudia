# CONFIGURE Claudia / Claudia — how to get it running

Claudia is a Windows desktop assistant that talks, listens and helps with your PC. This file explains
how to connect it with Claude Code, OpenCode, Google Calendar, and the services the code actually
uses, based on the project's real imports and files.

> Versión en español: [CONFIGURAR.md](CONFIGURAR.md).

> You need Python 3.12 and Node.js (for the on-screen character).

## 1. Requirements
- Windows 10/11, Python 3.12 (with `pip`). A virtual environment is recommended: `python -m venv venv`.
- Microphone and speakers for the voice features.

## 2. Install
Easiest: double-click **`install.bat`** (or `instalar.bat`). It creates `venv`, installs
`requirements.txt`, copies `config.ejemplo.json` to `config.json`, and runs first start
(`primer_arranque.py`).

Manual:
```
py -3.12 -m venv venv
venv\Scripts\python.exe -m pip install -r requirements.txt
copy config.ejemplo.json config.json
venv\Scripts\python.exe primer_arranque.py
```

## 3. Basic settings
`primer_arranque.py` asks for the essentials and saves them to `config.json`:
- **AI engine:** `claude` (Claude Code) or `opencode`.
- **Voice language:** `ja` (Japanese, default) or `es`.
- **On-screen text languages:** `en+es`, `es`, etc. (combined with `+`).
- **Country** (ISO code, e.g. `CL`) for weather and holidays.
- **Wake word** (default `claudia`).
- **Remote-control PIN** (optional).

You can change everything later from Claudia's menu or by editing `config.json`. The sample file
(`config.ejemplo.json`) is generic and carries no personal data.

## 4. Connect Claude Code
It uses the `claude -p` (print mode) command. It stores no key: it uses the Claude Code session you
already have signed in.
1. Install Claude Code (an Anthropic tool) and run `claude` once to sign in.
2. In `config.json`: `"motor_claude": "claude"` and pick `"modelo_claude"` (e.g. `haiku`).
3. Claudia calls `claude` from the console; you don't need to put any token in the code.

## 5. Use OpenCode if you don't have Claude
1. Install OpenCode and configure your provider/model (`opencode` guides you).
2. In `config.json`: `"motor_claude": "opencode"` and set `"opencode_modelo"`.
3. Claudia calls `opencode run` instead of `claude`. Everything else works the same.

## 6. Google Calendar (your own credentials)
The code reads and (if you allow it) creates/moves/deletes events with the official Google API.
1. Go to https://console.cloud.google.com and create a project.
2. Enable "Google Calendar API".
3. Configure the "OAuth consent screen" (external type; add yourself as a test user).
4. Create an "OAuth client ID" credential of type "Desktop app".
5. Download the client JSON and save it as `credenciales_google.json` in this folder.
6. Start Claudia and say "Claudia, conecta mi calendario", or use the Advanced menu. The browser opens
   for permission; the token is stored (encrypted with DPAPI, `secretos.py`).
Scopes: `calendar.readonly` (read) and `calendar.events` (create/move/delete), each with its own token.

## 7. Other APIs and services the code really uses
- **Discord** (`discord.py`): create a bot at https://discord.com/developers, copy its token and put it
  in Claudia's Discord settings. Enable the "intents" you use.
- **Lights / plugs (TinyTuya, `tinytuya`)**: you need `dev_id`, local `ip` and `local_key` for each
  device (the Tuya/Smart Life app provides them).
- **VOICEVOX** (Japanese voice; optional but recommended): it's the default voice when there is NO RVC
  server. Windows steps (no administrator permissions):
  1. Easiest: running **`install.bat`** asks whether you want to download and install VOICEVOX (y/n).
     If you say yes, it pulls it from the official GitHub release into
     `herramientas\voicevox\windows-cpu\run.exe`, which is where `voicevox_voz.py` looks for it.
  2. You can install it any time with:
     `venv\Scripts\python.exe herramientas\instalar_voicevox.py`
     (add `--verificar` to only check that the latest release's URL and filename really exist, without
     downloading the engine).
  3. Manual: download `voicevox_engine-windows-cpu-<version>.7z.001` from
     https://github.com/VOICEVOX/voicevox_engine/releases (or the "VOICEVOX" package from
     https://voicevox.hiroshiba.jp/), unzip it with 7-Zip and put `run.exe` in
     `herramientas\voicevox\windows-cpu\`. Claudia starts it on port 50121
     (`run.exe --host 127.0.0.1 --port 50121`).
  4. The voice Claudia uses is **`speaker` 119 = 夜語トバリ**. **Credit required when you publish
     audio: `VOICEVOX:夜語トバリ`.** Follow that character's terms of use
     (https://voicevox.hiroshiba.jp/). If VOICEVOX isn't installed, Claudia speaks with edge-tts
     `es-MX-DaliaNeural`. (If you also install the RVC server in `rvc\`, that voice is used and
     VOICEVOX becomes a fallback.)
- **faster-whisper** (speech-to-text) and **edge-tts / piper / sherpa-onnx** (text-to-speech): no account;
  they use local models downloaded the first time.
- **openwakeword** (wake word): local model, no account.
- **ytmusicapi / yt-dlp** (music) and **trafilatura** (read websites): no own account.
- **Camera** (`opencv-python`, `mediapipe`, `winrt`): uses the PC camera, no account.

## 8. Gmail, Slack and Drive
The code stores NO Gmail, Slack or Drive credentials of its own. They connect through the **Claude
connectors** (`mcp__claude_ai_*` in `conectores.py`) or the **OpenCode** ones. Claudia only uses them;
for email it opens a Gmail draft and you press Send.

## 9. Characters
To create your own characters (packs), see `CHARACTERS.md`. Claudia is the default character.

## 10. Security
- Never upload `config.json`, `credenciales_google.json` or the `token_google*.json` files anywhere.
- If you share the project, share only `config.ejemplo.json` (and none of `personajes/`, `memoria/`,
  `historial/`, `claves/`).
