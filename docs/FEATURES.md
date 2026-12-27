# Claudia / Claudia — Complete feature list

This is the full, item-by-item list of what the **code in this copy** can do. Everything here was
checked against the modules that actually ship in this repository. Features that are turned **off by
default**, or that need an **extra account or hardware**, are marked:

- **(optional, off by default)** — present but disabled until you enable it in `config.json`.
- **(needs account)** — needs your own account/credentials or a connected service.
- **(needs hardware)** — needs specific hardware (camera, a supported light/ac unit, phone with IR,
  an NVIDIA GPU, a microphone, etc.).

> **This is a test version**, shared as a learning base. **Not every feature has been tested on every
> PC/combination**; some things may need changes in the code or the configuration to work on your
> machine. Personal/work-only modules were removed from this public copy and are inert.

Contents by theme:

1. [Voice and listening](#1-voice-and-listening)
2. [AI engines and the "brain"](#2-ai-engines-and-the-brain)
3. [PC control](#3-pc-control)
4. [Calendar, reminders, time and notes](#4-calendar-reminders-time-and-notes)
5. [Information and PC health](#5-information-and-pc-health)
6. [Music and video](#6-music-and-video)
7. [Home, IoT and hardware](#7-home-iot-and-hardware)
8. [The on-screen character](#8-the-on-screen-character)
9. [Japanese and languages](#9-japanese-and-languages)
10. [Phone app (Android)](#10-phone-app-android)
11. [Setup, security and extras](#11-setup-security-and-extras)
12. [Communication (email and Slack)](#12-communication-email-and-slack)

---

## 1. Voice and listening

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

## 2. AI engines and the "brain"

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

## 3. PC control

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

## 4. Calendar, reminders, time and notes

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

## 5. Information and PC health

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

## 6. Music and video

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
    internet and a voice you have the right to use — see [rvc/LEEME.md](../rvc/LEEME.md))**.

## 7. Home, IoT and hardware

*All of this section is **(optional, off by default)** and needs the matching hardware/service.*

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

## 8. The on-screen character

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

## 9. Japanese and languages

107. **Translate fixed phrases to Japanese.**
108. **Japanese reading aids** (furigana/romaji) in the bubble.
109. **Keeps kanji and teachings** in the chat history.
110. **Sensei / teacher mode** with local lessons and quizzes.
111. **Japanese word of the day.**
112. **Kanji of the day** with stroke order.
113. **"How do I say this in keigo?"**
114. **Save phrases from anime** **(optional)**.
115. **Multilingual interface/text** (English, Spanish, Japanese).

## 10. Phone app (Android)

*The phone app is in `app_celular/`; pairing uses a 6-digit code and is limited to the home network or
Tailscale. See `app_celular/CONECTAR.md`.*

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

## 11. Setup, security and extras

129. **Guided first start**: choose engine, voice language, on-screen text languages, country, wake
     word, and (optionally) the remote-control PIN.
130. **Settings window/menu** to change everything later.
131. **"Show me the commands"** cheat sheet.
132. **Simple games with the assistant**: rock-paper-scissors and guess-the-number.
133. **Free games** (weekly free games) and **wishlist offers** **(optional; needs internet)**.
134. **Monthly recap ("Wrapped")** built from data the assistant already stores locally.

## 12. Communication (email and Slack)

*These features read/draft email and Slack **through the Claude/OpenCode connectors**; they need your
own connected account and store no credentials of their own.*

135. **Daily summary of important emails** — it tells you only the important ones **(needs account)**.
136. **Sort emails with labels/tags** **(needs account)**.
137. **Slack pending**: mentions and messages addressed to you from the last ~48 h **(needs account)**.
138. **Draft a Slack message by voice** — you press Send **(needs account)**.
