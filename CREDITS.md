# Credits and licenses / Créditos y licencias

## Summary
- **Claudia/Claudia code:** GNU **GPL-3.0** (`LICENSE` file).
- **Claudia's character images:** **CC BY-NC 4.0** (non-commercial). They are **not** covered by GPL-3.0: they are
  separate assets included in this repository under their own license (see `IMAGE_LICENSE.md`).
- **Third-party voices and models:** each with its own license; **not included** here.
- **Third-party libraries:** mostly MIT / BSD / Apache-2.0 / LGPL, GPL-3.0 compatible.

> Versión en español más abajo: [Español](#español).

---

## English

### 1. Code
This project's code is distributed under the **GNU General Public License v3.0** (`LICENSE`). You may
use, study, modify and redistribute it under the terms of GPL-3.0 (open source, no warranty).

### 2. Character images and voices
**Claudia's images** (`avatar3d/chibi` and `app_celular/assets/chibi`) are included and shared under
**Creative Commons BY-NC 4.0** (attribution, **non-commercial**):
https://creativecommons.org/licenses/by-nc/4.0/ (see `IMAGE_LICENSE.md`).

> **Important:** GPL-3.0 applies **only to the software**. The images are *separate assets*: if you
> redistribute them, respect CC BY-NC. For a 100% GPL package, replace them with your own.

**Miku and Teto image packs** are optional downloads (not part of the source code), free and
non-commercial, under the terms inside each pack. **No voices are included.**

### 3. 3D avatar and models
- `avatar3d/LICENCIA.txt` details each VRM model. In short:
  - Sample model **VRM1_Constraint_Twist_Sample** by **pixiv Inc.** (VRM 1.0 license written inside the
    file): use as an avatar allowed, commercial use allowed, redistribution allowed.
  - Model **"Miku free VRM v1.1"** by **rurune** (Booth, pixiv account): may be modified; **not**
    redistributed, **not** used for AI/NFT; follow **piapro**'s character guidelines
    (https://piapro.jp/license/character_guideline). **Not included** in the repository.
- If there is no VRM model, the Live2D 2D avatar is used (`avatar.py`).

### 4. Voices and speech recognition
- **VOICEVOX** (Japanese speech synthesis): third-party engine with its own license; each **voice
  (speaker)** has its own terms of use. See https://voicevox.hiroshiba.jp/ and its repository.
- **faster-whisper** (speech-to-text) and the **Whisper** models: **MIT** license (OpenAI / SYSTRAN).
- **edge-tts**: Microsoft Edge voice; license per its package; use subject to Microsoft's terms.
- **openWakeWord**: **Apache-2.0**. **piper-tts** and **sherpa-onnx**: permissive licenses
  (MIT / Apache-2.0) per package.
- The RVC models/trained voices (`rvc/`) are for personal use and are **not included**.

### 5. Libraries used (main ones)
See `requirements.txt` and `avatar3d/package.json`. The most relevant:
| Component | License |
|-----------|---------|
| three.js, @pixiv/three-vrm, @pixiv/three-vrm-animation | MIT |
| Electron | MIT |
| numpy, scipy | BSD-3-Clause |
| Pillow | HPND (permissive) |
| opencv-python | Apache-2.0 |
| mediapipe | Apache-2.0 |
| pygame | LGPL-2.1 |
| pywin32, comtypes, pycaw | PSF / MIT / BSD |
| google-api-python-client, google-auth* | Apache-2.0 |
| discord.py | MIT |
| ytmusicapi, yt-dlp | MIT / Unlicense |
| trafilatura | Apache-2.0 |
| mcp | MIT |
| torch | BSD-3-Clause |

(The exact license of each package is the one shipped in its own distribution; when in doubt, check the
installed package's `LICENSE`.)

### 6. GPL-3.0 compatibility
| Dependency license | Compatible with GPL-3.0? |
|--------------------|--------------------------|
| MIT / BSD-2 / BSD-3 / ISC / Unlicense / CC0 | Yes |
| Apache-2.0 | Yes (with GPL-3.0; **not** with GPL-2.0) |
| LGPL-2.1 / LGPL-3.0 (dynamic linking) | Yes, keeping it as a separate library |
| MPL-2.0 | Yes (at file level) |
| **CC BY-NC 4.0** (character images/voices) | **No** (non-commercial restriction) → kept apart, outside GPL |
| "No-redistribution / no-AI / non-commercial" models (e.g. Miku VRM) | **No** → **not included** |

**Rule of thumb:** the **code** is GPL-3.0. Any *asset* with a non-commercial or "no-redistribution"
license stays **out** of the repository (that's why `personajes/`, the images and the voices are not
uploaded). This keeps the code package clean and GPL-3.0 compatible.

Third-party trademarks ("Claude", "VOICEVOX", "piapro", "Electron", etc.) belong to their owners.
This is an unofficial project, not affiliated with Anthropic.

---

## Español

### 1. Código
El código de este proyecto se distribuye bajo **GNU General Public License v3.0** (`LICENSE`).
Puedes usarlo, estudiarlo, modificarlo y redistribuirlo bajo los términos de la GPL-3.0 (código
abierto, sin garantías).

### 2. Imágenes y voces del personaje
Las **imágenes de Claudia** (`avatar3d/chibi` y `app_celular/assets/chibi`) vienen incluidas y se comparten
bajo **Creative Commons BY-NC 4.0** (atribución, **no comercial**):
https://creativecommons.org/licenses/by-nc/4.0/ (ver `IMAGE_LICENSE.md`).

> **Importante:** la GPL-3.0 aplica **solo al software**. Las imágenes son *assets separados*: si las
> redistribuyes, respeta la CC BY-NC. Para un paquete 100% GPL, cámbialas por las tuyas.

Los **paquetes de imágenes de Miku y Teto** son descargas opcionales (no son parte del código), gratis y
no comerciales, con las condiciones que van dentro de cada uno. **No se incluyen voces.**

### 3. Avatar 3D y modelos
- `avatar3d/LICENCIA.txt` detalla cada modelo VRM. En resumen:
  - Modelo de muestra **VRM1_Constraint_Twist_Sample** de **pixiv Inc.** (licencia VRM 1.0 escrita
    dentro del archivo): uso como avatar permitido, comercial permitido, redistribución permitida.
  - Modelo **"Miku free VRM v1.1"** de **rurune** (Booth, cuenta pixiv): se puede modificar; **no**
    redistribuir, **no** usar para IA/NFT; seguir las pautas de personaje de **piapro**
    (https://piapro.jp/license/character_guideline). **No se incluye** en el repositorio.
- Si no hay modelo VRM, se usa el avatar 2D de Live2D (`avatar.py`).

### 4. Voces y reconocimiento de voz
- **VOICEVOX** (síntesis de voz japonesa): motor de terceros con su propia licencia; cada **voz
  (speaker)** tiene sus términos de uso. Ver https://voicevox.hiroshiba.jp/ y su repositorio.
- **faster-whisper** (voz a texto) y los modelos **Whisper**: licencia **MIT** (OpenAI / SYSTRAN).
- **edge-tts**: voz de Microsoft Edge; licencia según su paquete; uso sujeto a los términos de
  Microsoft.
- **openWakeWord**: **Apache-2.0**. **piper-tts** y **sherpa-onnx**: licencias permisivas
  (MIT / Apache-2.0) según el paquete.
- Los modelos RVC/voces entrenadas (`rvc/`) son de uso personal y **no se incluyen**.

### 5. Librerías usadas (principales)
Ver `requirements.txt` y `avatar3d/package.json`. Las más relevantes: three.js / @pixiv/three-vrm
(MIT), Electron (MIT), numpy / scipy (BSD-3-Clause), Pillow (HPND), opencv-python / mediapipe /
trafilatura (Apache-2.0), pygame (LGPL-2.1), pywin32 / comtypes / pycaw (PSF / MIT / BSD),
google-api-python-client / google-auth* (Apache-2.0), discord.py (MIT), ytmusicapi / yt-dlp
(MIT / Unlicense), mcp (MIT), torch (BSD-3-Clause).

### 6. Compatibilidad con GPL-3.0
Los paquetes MIT / BSD / ISC / Unlicense / CC0 son compatibles; Apache-2.0 es compatible con GPL-3.0
(no con GPL-2.0); LGPL enlazado dinámicamente se mantiene como biblioteca separada; **CC BY-NC 4.0**
(imágenes/voces del personaje) y los modelos "no redistribuir / no IA / no comercial" **no** son
compatibles y se mantienen aparte, fuera de la GPL.

**Regla práctica:** el **código** va con GPL-3.0. Todo *asset* con licencia no comercial o "no
redistribuir" va **fuera** del repositorio (por eso `personajes/`, las imágenes y las voces no se
suben). Así el paquete de código queda limpio y compatible con GPL-3.0.

Las marcas de terceros ("Claude", "VOICEVOX", "piapro", "Electron", etc.) son de sus dueños.
Este es un proyecto no oficial, sin relación con Anthropic.
