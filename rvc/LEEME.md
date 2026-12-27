# RVC voice server for Claudia / Servidor de voz RVC para Claudia

> This folder is optional. Without it, Claudia works the same and simply uses her fallback voice.
> Esta carpeta es opcional. Sin ella, Claudia funciona igual y usa su voz de respaldo.

---

## English

### What this is
A small local server that turns Claudia's spoken and sung voice into **your own RVC voice model**.
It listens only on `127.0.0.1:5055`. The app (`claudia.py`) starts it on demand and only if a model exists.

### Connect your own voice (one model)
1. **You need a model you are allowed to use.** Use only a voice (`.pth`) that you created, that you
   have permission to use, or whose license permits it. Do **not** use the voice of a real person
   without their consent. You are responsible for the voice you load.
2. Install the environment (once): right-click `rvc\instalar.ps1` → *Run with PowerShell*, or:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\rvc\instalar.ps1
   ```
   This creates `rvc\venv` and installs everything the `.py` files need (torch, infer-rvc-python,
   yt-dlp, demucs, imageio-ffmpeg, etc.) and downloads the public HuBERT model.
3. Put your model here:
   ```
   rvc\modelos\claudia.pth          <- required
   rvc\modelos\claudia.index        <- optional (improves similarity; same base name)
   ```
   That is all: the app looks for exactly `claudia.pth` (plus an optional `claudia.index`).
4. Start Claudia normally. The first time it will load the model (10-60 s). To speak/sing it will
   appear as **"Claudia real"**. If there is no `claudia.pth`, nothing breaks: the fallback voice is used.
5. Voice pitch: by default the model is used at its natural pitch (`RVC_TONO=0`). If your voice sounds
   too low/high, set the environment variable `RVC_TONO` to a number of semitones (e.g. `6`) before
   launching the app, or add `"rvc_tono": <n>` in `config.json`.

### Songs / Canciones
- When you ask "Claudia, sing X", the server searches the song on YouTube / YouTube Music and
  **downloads the audio** only to convert and play it. That download is for **personal use** and you
  are responsible for respecting copyright and the terms of the source site. Songs are kept only
  temporarily / locally (see `canciones\`), never redistributed.
- A second voice (duets) is only possible if you add another model; it is not included.

### Safety / Licence
- Only load `.pth`/`.index` files that you trust (they are read by the RVC library).
- This folder is part of Claudia, distributed under **GPL-3.0** (see the project `LICENSE`).
- No model, voice, song or audio is shipped with this folder. You add your own.

---

## Español

### Qué es
Un servidor local chico que convierte la voz hablada y cantada de Claudia al **modelo RVC que tú
pongas**. Escucha solo en `127.0.0.1:5055`. La app (`claudia.py`) lo arranca cuando hace falta y solo
si hay un modelo.

### Conectar tu propia voz (un modelo)
1. **Necesitas un modelo que tengas derecho a usar.** Usa solo una voz (`.pth`) que hayas creado tú,
   que tengas permiso de usar, o cuya licencia lo permita. **No** uses la voz de una persona real sin
   su consentimiento. Tú eres responsable de la voz que cargas.
2. Instala el entorno (una vez): clic derecho en `rvc\instalar.ps1` → *Ejecutar con PowerShell*, o:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\rvc\instalar.ps1
   ```
   Crea `rvc\venv` e instala todo lo que importan los `.py` (torch, infer-rvc-python, yt-dlp, demucs,
   imageio-ffmpeg, etc.) y baja el modelo público HuBERT.
3. Pon tu modelo acá:
   ```
   rvc\modelos\claudia.pth          <- obligatorio
   rvc\modelos\claudia.index        <- opcional (mejora el parecido; mismo nombre base)
   ```
   Eso es todo: la app busca exactamente `claudia.pth` (y un `claudia.index` opcional).
4. Arranca Claudia normal. La primera vez carga el modelo (10-60 s). Para hablar/cantar aparecerá como
   **"Claudia real"**. Si no hay `claudia.pth`, nada se rompe: se usa la voz de respaldo.
5. Tono de la voz: por defecto el modelo se usa en su tono natural (`RVC_TONO=0`). Si tu voz suena muy
   grave/aguda, define la variable de entorno `RVC_TONO` con un número de semitonos (ej. `6`) antes de
   abrir la app, o agrega `"rvc_tono": <n>` en `config.json`.

### Canciones
- Cuando pides "Claudia, canta X", el servidor busca la canción en YouTube / YouTube Music y **baja el
  audio** solo para convertirla y reproducirla. Esa descarga es para **uso personal** y tú eres
  responsable de respetar el copyright y los términos del sitio de origen. Las canciones se guardan
  solo de forma temporal / local (ver `canciones\`), nunca se redistribuyen.
- Una segunda voz (dúos) solo es posible si agregas otro modelo; no viene incluida.

### Seguridad / Licencia
- Carga solo archivos `.pth`/`.index` en los que confíes (los lee la librería RVC).
- Esta carpeta es parte de Claudia, distribuida bajo **GPL-3.0** (ver `LICENSE` del proyecto).
- En esta carpeta no viene ningún modelo, voz, canción ni audio. Los pones tú.
