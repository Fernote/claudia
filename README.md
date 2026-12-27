<p align="center">
  <a href="README.md"><img height="34" alt="English" src="https://img.shields.io/badge/English-orange?style=for-the-badge"></a>
  <a href="README.es.md"><img height="34" alt="Español" src="https://img.shields.io/badge/Espa%C3%B1ol-lightgrey?style=for-the-badge"></a>
</p>

<p align="center">
  <img src="docs/portada.png" alt="Claudia — desktop voice assistant" width="720">
</p>

<h1 align="center">Claudia</h1>

<p align="center"><b>A Windows desktop voice assistant with a chibi companion that talks, listens and helps with your PC.</b></p>

<p align="center">
  <img alt="License: GPL-3.0" src="https://img.shields.io/badge/license-GPL--3.0-blue.svg">
  <img alt="Windows 11" src="https://img.shields.io/badge/platform-Windows%2011-0078D6.svg">
  <img alt="Python 3.12" src="https://img.shields.io/badge/python-3.12-3776AB.svg">
  <img alt="Test version" src="https://img.shields.io/badge/status-test%20version-orange.svg">
</p>

> **A personal project.** Claudia started as my own assistant, so it is built around the tools I already
> use: **Windows 11**, **Python**, **Electron**, **faster-whisper**, **Claude Code** or **OpenCode**,
> **VOICEVOX** and an **Android** app. It is not a finished product: **take it and adapt it** to your own
> setup — swap the AI engine, the voice or the character, add your own commands, or keep only the parts
> you like (GPL-3.0: if you share your version, keep it open too).

Claudia is a desktop assistant for **Windows**, with menus in English or Spanish, voice commands in
Spanish (it can reply in Japanese) and a chibi companion on screen. It talks, listens and helps with
everyday PC tasks: reminders, timer, calendar, focus mode, weather and PC control.

> You need **Python 3.12** and **Node.js** (for the on-screen character).

<p align="center"><a href="https://paypal.me/ProyectoClaudia"><img src="docs/img/donate_en.png" alt="Donate — PayPal" width="560"></a></p>

<p align="center">
  <a href="https://github.com/Fernote/claudia/releases/latest/download/Claudia.apk"><b>📱 Android app (APK)</b></a> ·
  <a href="https://github.com/Fernote/claudia/releases/latest/download/claudia-pack-miku.zip"><b>🩵 Miku image pack</b></a> ·
  <a href="https://github.com/Fernote/claudia/releases/latest/download/claudia-pack-teto.zip"><b>❤️ Teto image pack</b></a>
</p>

## Contents

- [What is it](#what-is-it)
- [Screenshots](#screenshots)
- [Downloads](#downloads)
- [Quick install (4 steps)](#quick-install-4-steps)
- [Requirements and technologies](#requirements-and-technologies)
- [VOICEVOX voice](#voicevox-voice)
- [The Android app](#the-android-app)
- [Your own characters](#your-own-characters)
- [All features](#all-features)
- [Privacy](#privacy)
- [Credits and license](#credits-and-license)
- [Unofficial notice](#unofficial-notice)
- [Contributing](#contributing)
- [Donate](#donate)

## What is it

Claudia is a voice assistant that runs in the background on Windows. You say its name (or press a
shortcut), it records your order, transcribes it on the GPU/CPU, and either handles it with **local
commands** (fast, no tokens) or asks an **AI engine** — **Claude Code** or **OpenCode** — and answers
out loud, sentence by sentence, while a little **3D or chibi character** reacts on a second screen.

It is **not a generic product**: it was built for and is used on the author's own setup (Windows 11,
with specific hardware and services). It works best if your machine looks like that; on other versions
or programs it **may need changes** in the code or the configuration.

> **Notice: this is a test version.** It's shared as a base to learn from and adapt; details may be
> missing or change, and **not every feature has been tested** on every PC/combination.

What the code really uses and how to configure it: **[CONFIGURE.md](CONFIGURE.md)**.

## Screenshots

### The Android app

<p align="center"><img src="docs/img/phone.png" width="900" alt=""></p>

<p align="center"><i>Phone app screens without a PC connected.</i></p>

### Outfits

<p align="center"><img src="docs/img/outfits.png" width="900" alt=""></p>

### Moods

<p align="center"><img src="docs/img/moods.png" width="900" alt=""></p>

## Downloads

**📱 [Download Android app (APK)](https://github.com/Fernote/claudia/releases/latest/download/Claudia.apk)** — The APK is a test build signed with a test key; Android will ask you to allow installing from outside the store.

### Free character packs

Images only (fan art, non-commercial, no voice). Unzip into `personajes\`. Donations support the Claudia code, never these packs. Terms inside each pack.

**[Download Miku](https://github.com/Fernote/claudia/releases/latest/download/claudia-pack-miku.zip)**

<p align="center"><img src="docs/img/dlc_miku.png" width="900" alt=""></p>

**[Download Teto](https://github.com/Fernote/claudia/releases/latest/download/claudia-pack-teto.zip)**

<p align="center"><img src="docs/img/dlc_teto.png" width="900" alt=""></p>

## Quick install (4 steps)

1. **Install Python 3.12** (tick **"Add Python to PATH"**).
2. **Install Node.js (LTS)** for the on-screen character.
3. **Double-click `install.bat`** (or `instalar.bat`). It creates the virtual environment (`venv`),
   installs `requirements.txt`, copies `config.ejemplo.json` to `config.json`, and runs the **first
   start** (asks for engine, voice language, on-screen text languages, country, wake word and an
   optional remote-control PIN).
4. **Double-click `Claudia.bat`** to launch it.

<details>
<summary>Manual install (alternative)</summary>

```bat
py -3.12 -m venv venv
venv\Scripts\python.exe -m pip install -r requirements.txt
copy config.ejemplo.json config.json
venv\Scripts\python.exe primer_arranque.py
```
</details>

## Requirements and technologies

**Required** (it won't run well without these):

| Technology | What for |
|---|---|
| Windows 11 (10 also works, with limitations) | OS: it uses Windows APIs (pywin32, volume, windows, camera). |
| Python 3.12 | The whole Claudia core. |
| Node.js (LTS) | The on-screen character (Electron + three.js in `avatar3d/`). |
| An AI engine: **Claude Code** *or* **OpenCode** | The "brain" that answers. Chosen at first start. |
| A microphone and speakers | Voice input and output. |

**Optional** (improves features; if missing, a fallback is used or the feature is off):

| Technology | What for / fallback if missing |
|---|---|
| NVIDIA GPU | Local voices and models run faster. Without a GPU it still works, just slower (CPU). |
| VOICEVOX (engine) | Japanese voice for Claudia. Without it, Claudia uses edge-tts. |
| faster-whisper | Local speech-to-text (listed in `requirements.txt`). |
| Google Calendar (API) | Calendar. Needs your own credentials; without them, local calendar only. |
| Slack / Gmail | Read/draft Slack and e-mail through the Claude/OpenCode connectors. |
| Brave / Chrome + extension | Assisted browsing and streaming control (`brave_claudia/`). |
| Android phone | Remote-control app in `app_celular/`. |
| Tailscale | Remote access to the PC from the phone outside your home. |
| Discord, smart lights, camera, music (ytmusicapi / yt-dlp), etc. | Individual features; each is turned on in `config.json`. |

**With other technologies** (another Python version, another OS, another AI engine, no GPU, etc.) it may
work, but **you'll need to adapt things**. It isn't tested on every combination.

## VOICEVOX voice

[VOICEVOX](https://voicevox.hiroshiba.jp/) is a free Japanese speech-synthesis engine. It is **optional
but recommended**: without it, Claudia speaks Japanese through edge-tts. `install.bat` can download it
for you (it asks y/n); you can also run `venv\Scripts\python.exe herramientas\instalar_voicevox.py`.
Every VOICEVOX **speaker** has its own terms of use — follow the credit rules of the voice you use when
you publish audio, as described in [CREDITS.md](CREDITS.md).

## The Android app

`app_celular/` is a companion **Android app** that connects to the PC over your home network or
Tailscale. It lets you **chat** with the assistant (with the same voice), read/write its **AI consoles**,
use the phone as a **touchpad**, **move files**, receive **notifications**, send a **link** to the PC and
**wake the PC** when it is asleep. Pairing uses a **6-digit code** and requests are **HMAC-signed**; very
sensitive actions ask for your **fingerprint**. Build with `compilar.bat` (generates your own signing key
the first time). Full guide: [`app_celular/CONECTAR.md`](app_celular/CONECTAR.md).

## Your own characters

Claudia is the default character. You can create **your own characters** as packs inside `personajes/`
(a `personaje.json` with name, wake word and personality, plus a `chibi/` folder with images). Claudia
loads them at startup and you switch by voice, from the menu or via config. Free Miku and Teto image packs are in
[Downloads](#downloads); voices are not bundled. See **[CHARACTERS.md](CHARACTERS.md)**.

## All features

Everything the code in this copy can do, grouped by theme and numbered. See **[docs/FEATURES.md](docs/FEATURES.md)**
for the same list with more detail. Markers: **(optional, off by default)** and **(needs account/hardware)**
mean the feature must be enabled or needs an extra service/hardware. **This is a test version: not
everything is tested.**

<details>
<summary><b>1. Voice and listening</b> (1–18)</summary>

1. **Wake by name or phrase**, with a configurable wake word (default "Claudia") and a global
   keyboard shortcut (**Ctrl+Alt+J**).
2. **Speech-to-text with faster-whisper** (on the GPU if you have one, on the CPU otherwise), running
   locally on your PC.
3. **Speaks its answer sentence by sentence** while it keeps working, so it starts replying fast.
4. **Choice of voices / text-to-speech engines**: edge-tts, Piper (fully local), VOICEVOX (Japanese)
   and local models; you can switch voice by voice command.
5. **Natural conversation**: varied spoken fillers while it thinks, "one moment" acknowledgements, and
   an immediate short reply after quick actions.
6. **Follow-up (conversation) mode**: keep talking without repeating the wake word each turn; it ends
   after silence or a timeout.
7. **Live preview of what it heard** in a bubble **(optional, on by default)**, which disables itself if
   it lags.
8. **Echo cancellation**, so it doesn't trigger on its own voice (Kalman filter + alignment).
9. **"Only my voice" speaker check** **(optional, off by default)** — ignores other people's voices.
10. **At night / while muted, only your voice wakes it.**
11. **Turn detection** (Smart Turn / Silero VAD / WebRTC VAD) to know when you have finished talking.
12. **Understands natural phrasing** through a local interpreter plus the AI, with many built-in local
    shortcuts for typos, slang and usual phrasings that cost no tokens.
13. **Meaning-based router** that recognizes common commands by what they mean (no tokens).
14. **Compound orders** — two or three orders in a single phrase.
15. **Yes/No answers** to its own questions.
16. **Filters noise** and short unclear phrases, and ignores phrases "not meant for it".
17. **Speech variety**: avoids repeating the exact same reply, and passes a mood hint to the engine.
18. **Text polishing** just before it speaks (TTS normalization).

</details>

<details>
<summary><b>2. AI engines and the "brain"</b> (19–30)</summary>

19. **Two AI engines to choose from at first start**: Claude Code or OpenCode.
20. **Optional backup engine** that takes over if the primary fails **(optional)**.
21. **Local "cheap chat"** for trivial small talk **(optional, off by default)**.
22. **Warm/quick-start path** to cut first-word latency.
23. **Local chat history** of the conversation.
24. **Layered memory**: remember things "forever" or "temporarily", with expiry.
25. **Its own diary**, written locally each night in first person.
26. **Learns from its diary** (saves findings; never changes anything on its own).
27. **Periodic self-review / self-improvement** (writes findings, doesn't notify you by itself).
28. **Doctor**: a read-only self health-check of the whole setup, with a short report.
29. **Permission guard** on every AI action (risky actions are denied or ask first).
30. **Encrypted secrets** for keys and tokens, using Windows DPAPI.

</details>

<details>
<summary><b>3. PC control</b> (31–41)</summary>

31. **Open games, programs, folders and YouTube** (in Brave) by voice.
32. **Minimize windows** (one specific window or all of them) by voice.
33. **Close programs gently** and a **task view** of what uses the most resources.
34. **Lock the PC** and set **screen modes** (one screen / both / external) by voice.
35. **Clipboard tools**: read what you copied, translate it, or summarize it.
36. **Summarize what is on the screen** **(optional)**.
37. **"What does this say?"** — OCR of Japanese text from a screen crop (manga, games, signs).
38. **Volume of the whole PC** by voice.
39. **Per-application volume** ("lower Discord to 30").
40. **Open the AI consoles** on the PC from the assistant.
41. **Launch console programs without a visible window.**

</details>

<details>
<summary><b>4. Calendar, reminders, time and notes</b> (42–54)</summary>

42. **Local calendar** (no account needed).
43. **Google Calendar**: read your calendar, and optionally create/move/delete events
    **(needs account**; writing is optional).
44. **Reminders** by voice.
45. **Timers, alarms and Pomodoro.**
46. **Notes**, "capture with a note", and a **note of the day**.
47. **Focus / concentration mode** that blocks distracting websites for a while
    **(needs the Brave extension; optional)**.
48. **Morning and night routines.**
49. **One-sentence routines** that chain several actions.
50. **Scheduled voice automations** ("every Monday at 9, tell me …") **(optional)**.
51. **"What was I doing?"** — a local recap of your recent activity.
52. **End-of-day close** routine.
53. **Lunch reminder** ("did you have lunch?").
54. **Automatic morning summary.**

</details>

<details>
<summary><b>5. Information and PC health</b> (55–64)</summary>

55. **Weather forecast** by voice.
56. **Holidays** (Chile).
57. **Economic indicators** (UF, UTM, UTA, dollar, euro).
58. **PC health**: disk space, temperature and general status.
59. **Performance and temperature guardian** with alerts **(optional)**.
60. **Detect a hung graphics card** and recover the voice.
61. **Gaming detection**: lowers background priority and behaves while a game is open.
62. **Automatic backup** from one disk to another **(optional)**.
63. **Automatic cleanup** of temporary files.
64. **Update notices** (read-only; it never installs anything).

</details>

<details>
<summary><b>6. Music and video</b> (65–74)</summary>

65. **YouTube Music control**: play/pause, next/previous, volume, "what's playing", and "put on a song".
66. **Music by mood.**
67. **The character dances to the music's pulse** on screen.
68. **Playlists** (e.g. for a game or work session).
69. **YouTube channels by name** and a creator's latest video **(needs internet)**.
70. **Put a series or movie on streaming sites** (Crunchyroll, Netflix, Disney+, Paramount+, Max)
    **(needs the Brave extension)**.
71. **Control the streaming video by voice**: pause, seek, skip intro, next episode, fullscreen,
    subtitles, volume **(needs the Brave extension)**.
72. **Detect new episodes** of your series **(optional; needs internet)**.
73. **Guard its notices while a video plays** (holds them and tells you when you pause).
74. **Sings on request** ("Claudia, canta …") once you connect your own voice: it finds the song, separates
    the vocals, sings it with your RVC voice model and mixes it back **(optional; needs an NVIDIA GPU,
    internet and a voice you have the right to use — see [rvc/LEEME.md](rvc/LEEME.md))**.

</details>

<details>
<summary><b>7. Home, IoT and hardware</b> (75–88)</summary>

75. **Graphics-card RGB lighting** (OpenRGB) **(needs hardware)**.
76. **Room LED strip** via a smart-home hub **(needs hardware/account)**.
77. **Portable air conditioner** control **(needs hardware)**.
78. **Fan via your phone's infrared** **(needs hardware)**.
79. **TV via your phone's infrared** **(needs hardware)**.
80. **Camera gestures and posture** **(needs hardware)**.
81. **"Alive" camera**: tiredness, sitting too long, "welcome back", and meeting reminders
    **(needs hardware)**.
82. **Diet helper** with local calorie math and meal ideas **(off by default)**.
83. **Stretch / forced-break reminders.**
84. **Bed-time mute mode.**
85. **Automatic silence during meetings.**
86. **Screen-sharing / streaming mode** (moves its windows away and protects captures) **(optional)**.
87. **Discord bot control and presence status** **(needs account)**.
88. **Connect/disconnect Tailscale by voice** **(needs account)**.

</details>

<details>
<summary><b>8. The on-screen character</b> (89–106)</summary>

89. **3D (VRM) or chibi (images) character** on a second screen that reflects what it is doing
    (listening, thinking, talking, dancing).
90. **Personality modes**: normal, tsundere, yandere, witch, sensei/mentor, kuudere, genki, maid.
91. **Outfits / disguises and size** (chibi or normal).
92. **Mouth and face synced to speech.**
93. **Backgrounds behind the character.**
94. **Idle life and active pauses** when you are away.
95. **Walks around the second screen and sits on your windows.**
96. **Night behaviour**: yawns, gets sleepy, puts on pajamas.
97. **Little pets** that come to visit.
98. **Thought bubbles** ("what it is thinking", not spoken).
99. **Reactions when you poke it.**
100. **Celebrates your achievements.**
101. **Jokes by personality.**
102. **"One more and I go to sleep" mode.**
103. **"Welcome back"** when you return.
104. **Typing companion** (bongo-cat style) **(optional, off by default)**.
105. **Changes outfit with the weather.**
106. **Your own characters (packs)**: create characters with their own name, wake word, personality
     and images (see `CHARACTERS.md`).

</details>

<details>
<summary><b>9. Japanese and languages</b> (107–115)</summary>

107. **Translate fixed phrases to Japanese.**
108. **Japanese reading aids** (furigana/romaji) in the bubble.
109. **Keeps kanji and teachings** in the chat history.
110. **Sensei / teacher mode** with local lessons and quizzes.
111. **Japanese word of the day.**
112. **Kanji of the day** with stroke order.
113. **"How do I say this in keigo?"**
114. **Save phrases from anime** **(optional)**.
115. **Multilingual interface/text** (English, Spanish, Japanese).

</details>

<details>
<summary><b>10. Phone app (Android)</b> (116–128)</summary>

116. **Chat with the assistant from the phone**, with the same voice.
117. **Remote consoles**: read and write the AI consoles running on the PC **(fingerprint/PIN)**.
118. **Touchpad**: use the phone as the PC's mouse and keyboard **(fingerprint)**.
119. **Move files** between the phone and the PC.
120. **Inbox** for messages and lists the assistant sends you.
121. **App cards** (for example the air-conditioner card and the consoles card).
122. **Notifications to the phone.**
123. **Send a link from the phone to the PC.**
124. **"Send it to my phone."**
125. **Wake-up button** to start the PC when it is asleep.
126. **Answer buttons** for its questions on the phone.
127. **Secure pairing** (6-digit code, HMAC-signed requests), home network or Tailscale only.
128. **Fingerprint confirmation** for very sensitive actions.

</details>

<details>
<summary><b>11. Setup, security and extras</b> (129–134)</summary>

129. **Guided first start**: choose engine, voice language, on-screen text languages, country, wake
     word, and (optionally) the remote-control PIN.
130. **Settings window/menu** to change everything later.
131. **"Show me the commands"** cheat sheet.
132. **Simple games with the assistant**: rock-paper-scissors and guess-the-number.
133. **Free games** (weekly free games) and **wishlist offers** **(optional; needs internet)**.
134. **Monthly recap ("Wrapped")** built from data the assistant already stores locally.

</details>

<details>
<summary><b>12. Communication (email and Slack)</b> (135–138)</summary>

135. **Daily summary of important emails** — it tells you only the important ones **(needs account)**.
136. **Sort emails with labels/tags** **(needs account)**.
137. **Slack pending**: mentions and messages addressed to you from the last ~48 h **(needs account)**.
138. **Draft a Slack message by voice** — you press Send **(needs account)**.

</details>

## Privacy

What stays on your PC and what doesn't: **[PRIVACY.md](PRIVACY.md)**. In short: config, memory, diary,
recordings and keys stay local (keys are encrypted with Windows DPAPI); **no telemetry**; text requests
go only to the AI engine you choose.

## Credits and license

The **code** is free software under **GNU GPL-3.0** (see [LICENSE](LICENSE)). **Claudia's images** are CC BY-NC 4.0 (non-commercial). Third-party **voices and models** are **not included**. Details and
GPL-3.0 compatibility in **[CREDITS.md](CREDITS.md)**.

Repository: **https://github.com/Fernote/claudia**

## Unofficial notice

This is an **unofficial** project and has **no relationship with Anthropic**. "Claude" is a trademark
of Anthropic; "Claude Code" is an Anthropic tool that this project can invoke if you have it installed.
Other trademarks belong to their respective owners.

## Contributing

It's a learning base: copy, change and adapt it to your taste. If you find a bug, report it.

## Donate

If it's useful to you, you can support the project. Donations support Claudia's code; the Miku and Teto packs are free.

<p align="center"><a href="https://paypal.me/ProyectoClaudia"><img src="docs/img/donate_en.png" alt="Donate — PayPal" width="560"></a></p>
