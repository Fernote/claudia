<p align="center">
  <a href="README.md"><img height="34" alt="English" src="https://img.shields.io/badge/English-lightgrey?style=for-the-badge"></a>
  <a href="README.es.md"><img height="34" alt="Español" src="https://img.shields.io/badge/Espa%C3%B1ol-orange?style=for-the-badge"></a>
</p>

<p align="center">
  <img src="docs/portada.png" alt="Claudia — asistente de voz de escritorio" width="720">
</p>

<h1 align="center">Claudia</h1>

<p align="center"><b>Un asistente de voz para Windows, con una compañera chibi que habla, escucha y te ayuda con el PC.</b></p>

<p align="center">
  <img alt="Licencia: GPL-3.0" src="https://img.shields.io/badge/license-GPL--3.0-blue.svg">
  <img alt="Windows 11" src="https://img.shields.io/badge/platform-Windows%2011-0078D6.svg">
  <img alt="Python 3.12" src="https://img.shields.io/badge/python-3.12-3776AB.svg">
  <img alt="Versión de prueba" src="https://img.shields.io/badge/status-versi%C3%B3n%20de%20prueba-orange.svg">
</p>

> **Un proyecto personal.** Claudia nació como mi propio asistente, así que está armada con las
> tecnologías que yo ya uso: **Windows 11**, **Python**, **Electron**, **faster-whisper**, **Claude Code**
> u **OpenCode**, **VOICEVOX** y una app **Android**. No es un producto terminado: **tómalo y adáptalo** a
> lo tuyo — cambia el motor de IA, la voz o el personaje, agrega tus órdenes o quédate solo con lo que te
> sirva (GPL-3.0: si compartes tu versión, déjala abierta también).

Claudia es un asistente de escritorio para **Windows**, con menús en inglés o español, órdenes de voz en
español (puede responder en japonés) y una compañera chibi en pantalla. Habla, escucha y ayuda con el día
a día del PC: recordatorios, temporizador, agenda, modo concentración, clima y control del PC.

> Necesitas **Python 3.12** y **Node.js** (para el personaje en pantalla).

<p align="center"><a href="https://paypal.me/ProyectoClaudia"><img src="docs/img/donate_es.png" alt="Donar — PayPal" width="560"></a></p>

<p align="center">
  <a href="https://github.com/Fernote/claudia/releases/latest/download/Claudia.apk"><b>📱 App Android (APK)</b></a> ·
  <a href="https://github.com/Fernote/claudia/releases/latest/download/claudia-pack-miku.zip"><b>🩵 Miku paquete de imágenes</b></a> ·
  <a href="https://github.com/Fernote/claudia/releases/latest/download/claudia-pack-teto.zip"><b>❤️ Teto paquete de imágenes</b></a>
</p>

## Índice

- [Qué es](#qué-es)
- [Capturas](#capturas)
- [Descargas](#descargas)
- [Instalación rápida (4 pasos)](#instalación-rápida-4-pasos)
- [Requisitos y tecnologías](#requisitos-y-tecnologías)
- [Voz VOICEVOX](#voz-voicevox)
- [La app de Android](#la-app-de-android)
- [Tus propios personajes](#tus-propios-personajes)
- [Todas las funciones](#todas-las-funciones)
- [Privacidad](#privacidad)
- [Créditos y licencia](#créditos-y-licencia)
- [Aviso no oficial](#aviso-no-oficial)
- [Contribuir](#contribuir)
- [Donar](#donar)

## Qué es

Claudia es un asistente de voz que corre en segundo plano en Windows. Dices su nombre (o aprietas un
atajo), graba tu orden, la transcribe en la GPU/CPU y la resuelve con **comandos locales** (rápido, sin
tokens) o le pide a un **motor de IA** — **Claude Code** u **OpenCode** — y contesta en voz alta, frase
por frase, mientras un **personaje 3D o chibi** reacciona en una segunda pantalla.

**No es un producto genérico**: se diseñó y se usa en el equipo/PC del autor (Windows 11, con un
hardware y unos servicios concretos). Funciona mejor si tu equipo se parece a ese; con otras versiones o
programas **puede requerir cambios** en el código o en la configuración.

> **Aviso: es una versión de prueba.** Está compartida como base para aprender y adaptar; pueden faltar
> detalles o cambiar cosas, y **no todas las funciones se han probado** en todos los equipos/combinaciones.

Qué usa el código de verdad y cómo configurarlo: **[CONFIGURAR.md](CONFIGURAR.md)**.

## Capturas

### La app de Android

<p align="center"><img src="docs/img/phone.png" width="900" alt=""></p>

<p align="center"><i>Pantallas de la app sin un PC conectado.</i></p>

### Trajes

<p align="center"><img src="docs/img/outfits.png" width="900" alt=""></p>

### Estados de ánimo

<p align="center"><img src="docs/img/moods.png" width="900" alt=""></p>

## Descargas

**📱 [Descargar App Android (APK)](https://github.com/Fernote/claudia/releases/latest/download/Claudia.apk)** — La APK es una versión de prueba firmada con una clave de prueba; Android pedirá permitir la instalación fuera de la tienda.

### Paquetes de personajes gratis

Solo imágenes (fan art, no comercial, sin voz). Descomprime en `personajes\`. Las donaciones apoyan el código de Claudia, nunca estos paquetes. Las condiciones van dentro de cada uno.

**[Descargar Miku](https://github.com/Fernote/claudia/releases/latest/download/claudia-pack-miku.zip)**

<p align="center"><img src="docs/img/dlc_miku.png" width="900" alt=""></p>

**[Descargar Teto](https://github.com/Fernote/claudia/releases/latest/download/claudia-pack-teto.zip)**

<p align="center"><img src="docs/img/dlc_teto.png" width="900" alt=""></p>

## Instalación rápida (4 pasos)

1. **Instala Python 3.12** (marca **"Add Python to PATH"**).
2. **Instala Node.js (LTS)** para el personaje en pantalla.
3. **Doble clic en `install.bat`** (o `instalar.bat`). Crea el entorno virtual (`venv`), instala
   `requirements.txt`, copia `config.ejemplo.json` a `config.json` y hace el **primer arranque** (pregunta
   motor de IA, idioma de la voz, idiomas del texto en pantalla, país, palabra de activación y un PIN de
   control remoto opcional).
4. **Doble clic en `Claudia.bat`** para arrancarlo.

<details>
<summary>Instalación manual (alternativa)</summary>

```bat
py -3.12 -m venv venv
venv\Scripts\python.exe -m pip install -r requirements.txt
copy config.ejemplo.json config.json
venv\Scripts\python.exe primer_arranque.py
```
</details>

## Requisitos y tecnologías

**Obligatorio** (sin esto no arranca bien):

| Tecnología | Para qué |
|---|---|
| Windows 11 (10 también, con limitaciones) | Sistema operativo: usa APIs de Windows (pywin32, volumen, ventanas, cámara). |
| Python 3.12 | Todo el núcleo de Claudia. |
| Node.js (LTS) | El personaje en pantalla (Electron + three.js en `avatar3d/`). |
| Un motor de IA: **Claude Code** *o* **OpenCode** | El "cerebro" que responde. Se elige en el primer arranque. |
| Micrófono y parlantes | Entrada y salida de voz. |

**Opcional** (mejora funciones; si falta, se usa otra cosa o se desactiva):

| Tecnología | Para qué / alternativa si no está |
|---|---|
| GPU NVIDIA | Voces y modelos locales más rápidos. Sin GPU funciona igual, pero más lento (CPU). |
| VOICEVOX (motor) | Voz japonesa de Claudia. Sin él, Claudia usa edge-tts. |
| faster-whisper | Voz a texto local (viene en `requirements.txt`). |
| Google Calendar (API) | Agenda. Requiere credenciales propias; sin ellas, solo agenda local. |
| Slack / Gmail | Leer/borradores de Slack y correo por los conectores de Claude/OpenCode. |
| Brave / Chrome + extensión | Navegación asistida y control de streaming (`brave_claudia/`). |
| Celular Android | App de control remoto en `app_celular/`. |
| Tailscale | Acceso remoto al PC desde el celular fuera de casa. |
| Discord, luces inteligentes, cámara, música (ytmusicapi / yt-dlp), etc. | Funciones sueltas; cada una se activa en `config.json`. |

**Con otras tecnologías** (otra versión de Python, otro sistema operativo, otro motor de IA, sin GPU,
etc.) puede funcionar, pero **habrá que adaptar cosas**. No está probada en todas las combinaciones.

## Voz VOICEVOX

[VOICEVOX](https://voicevox.hiroshiba.jp/) es un motor gratuito de síntesis de voz en japonés. Es
**opcional pero recomendado**: sin él, Claudia habla japonés con edge-tts. `install.bat` puede
descargarlo (pregunta s/n); también puedes correr `venv\Scripts\python.exe herramientas\instalar_voicevox.py`.
Cada **voz (speaker)** de VOICEVOX tiene sus propios términos de uso — respeta las reglas de crédito de la
voz que uses al publicar audio, como se explica en [CREDITS.md](CREDITS.md).

## La app de Android

`app_celular/` es una **app de Android** compañera que se conecta al PC por tu red de casa o por Tailscale.
Te deja **conversar** con el asistente (con la misma voz), leer/escribir sus **consolas de IA**, usar el
celular como **touchpad**, **pasar archivos**, recibir **avisos**, mandar un **enlace** al PC y **despertar
el PC** cuando está dormido. El emparejamiento usa un **código de 6 dígitos** y los pedidos van **firmados
con HMAC**; lo muy delicado pide tu **huella**. Se compila con `compilar.bat` (la primera vez genera tu
propia clave de firma). Guía completa: [`app_celular/CONECTAR.es.md`](app_celular/CONECTAR.es.md).

## Tus propios personajes

Claudia es el personaje de serie. Puedes crear **tus propios personajes** como paquetes dentro de
`personajes/` (un `personaje.json` con nombre, palabra de activación y personalidad, más una carpeta
`chibi/` con imágenes). Claudia los carga al arrancar y se cambia por voz, por el menú o por config. En [Descargas](#descargas) están
los paquetes gratis de imágenes de Miku y Teto; las voces no se incluyen. Ver **[CHARACTERS.md](CHARACTERS.md)**.

## Todas las funciones

Todo lo que puede hacer el código de esta copia, agrupado por tema y numerado. La misma lista, con más
detalle, está en **[docs/FUNCIONES.md](docs/FUNCIONES.md)**. Marcas: **(opcional, apagada por defecto)** y
**(necesita cuenta/hardware)** significan que hay que activarla o que necesita un servicio/hardware extra.
**Es una versión de prueba: no todo está probado.**

<details>
<summary><b>1. Voz y escucha</b> (1–18)</summary>

1. **Despertar por nombre o frase**, con palabra de activación configurable (por defecto "Claudia") y un
   atajo de teclado global (**Ctrl+Alt+J**).
2. **Voz a texto con faster-whisper** (en la GPU si tienes, en la CPU si no), corriendo local en tu PC.
3. **Responde frase por frase** mientras sigue trabajando, así empieza a contestar rápido.
4. **Varias voces / motores de voz**: edge-tts, Piper (todo local), VOICEVOX (japonés) y modelos
   locales; puedes cambiar de voz por voz.
5. **Conversación natural**: muletillas variadas mientras piensa, acuses de "un segundo", y una
   respuesta corta inmediata después de acciones rápidas.
6. **Modo charla seguida**: seguir hablando sin repetir el nombre cada vez; termina tras un silencio o
   un tiempo.
7. **Vista previa de lo que oyó** en un globo **(opcional, encendida por defecto)**, que se apaga sola si
   atrasa.
8. **Cancelación de eco**, para que no se active con su propia voz (filtro Kalman + alineación).
9. **Comprobación "solo mi voz"** **(opcional, apagada por defecto)** — ignora voces de otras personas.
10. **De noche / estando muda, solo despierta con tu voz.**
11. **Detección de turno** (Smart Turn / Silero VAD / WebRTC VAD) para saber cuándo terminaste de hablar.
12. **Entiende frases naturales** con un intérprete local más la IA, con muchos atajos locales para
    errores de tipeo, jerga y frases de siempre que no gastan tokens.
13. **Router por significado** que reconoce comandos comunes por lo que quieren decir (sin tokens).
14. **Órdenes compuestas** — dos o tres órdenes en una sola frase.
15. **Respuestas de sí / no** a sus propias preguntas.
16. **Filtra el ruido** y las frases cortas poco claras, e ignora frases "que no eran para ella".
17. **Variedad al hablar**: evita repetir la misma respuesta exacta y le pasa una pista de ánimo al motor.
18. **Pulido del texto** justo antes de hablar (normalización para la voz).

</details>

<details>
<summary><b>2. Motores de IA y el "cerebro"</b> (19–30)</summary>

19. **Dos motores de IA para elegir en el primer arranque**: Claude Code u OpenCode.
20. **Motor de respaldo opcional** que toma el control si el principal falla **(opcional)**.
21. **"Charla barata" local** para conversación trivial **(opcional, apagada por defecto)**.
22. **Arranque "tibio" / rápido** para bajar la latencia de la primera palabra.
23. **Historial de chat local** de la conversación.
24. **Memoria por capas**: recordar cosas "para siempre" o "temporales", con vencimiento.
25. **Su propio diario**, escrito localmente cada noche en primera persona.
26. **Aprende de su diario** (guarda hallazgos; nunca cambia nada por su cuenta).
27. **Automejora / auto-revisión periódica** (escribe hallazgos, no te avisa sola).
28. **Doctor**: chequeo de salud de todo el montaje, solo lectura, con un informe corto.
29. **Guardia de permisos** en cada acción de la IA (lo riesgoso se niega o se pregunta).
30. **Secretos cifrados** para llaves y tokens, con DPAPI de Windows.

</details>

<details>
<summary><b>3. Control del PC</b> (31–41)</summary>

31. **Abrir juegos, programas, carpetas y YouTube** (en Brave) por voz.
32. **Minimizar ventanas** (una concreta o todas) por voz.
33. **Cerrar programas de forma amable** y una **vista de tareas** de lo que más consume.
34. **Bloquear el PC** y poner **modos de pantalla** (una / ambas / externa) por voz.
35. **Portapapeles**: leer lo que copiaste, traducirlo o resumirlo.
36. **Resumir lo que está en pantalla** **(opcional)**.
37. **"¿Qué dice esto?"** — OCR de texto japonés de un recorte de pantalla (manga, juegos, carteles).
38. **Volumen de todo el PC** por voz.
39. **Volumen por programa** ("baja Discord a 30").
40. **Abrir las consolas de IA** del PC desde el asistente.
41. **Lanzar programas de consola sin ventana visible.**

</details>

<details>
<summary><b>4. Calendario, recordatorios, tiempo y notas</b> (42–54)</summary>

42. **Calendario local** (sin cuenta).
43. **Google Calendar**: leer tu calendario y, opcionalmente, crear/mover/borrar eventos
    **(necesita cuenta**; escribir es opcional).
44. **Recordatorios** por voz.
45. **Temporizadores, alarmas y Pomodoro.**
46. **Notas**, "captura con nota" y una **nota del día**.
47. **Modo concentración** que tapa sitios que distraen por un rato
    **(necesita la extensión de Brave; opcional)**.
48. **Rutinas de la mañana y de la noche.**
49. **Rutinas de una frase** que encadenan varias acciones.
50. **Automatizaciones por voz programadas** ("cada lunes a las 9, dime …") **(opcional)**.
51. **"¿Qué estuve haciendo?"** — resumen local de tu actividad reciente.
52. **Cierre del día.**
53. **Recordatorio de almuerzo** ("¿almorzaste?").
54. **Resumen de la mañana automático.**

</details>

<details>
<summary><b>5. Información y salud del PC</b> (55–64)</summary>

55. **Pronóstico del clima** por voz.
56. **Feriados** (Chile).
57. **Indicadores económicos** (UF, UTM, UTA, dólar, euro).
58. **Salud del PC**: espacio en disco, temperatura y estado general.
59. **Guardián de rendimiento y temperatura** con avisos **(opcional)**.
60. **Detectar la tarjeta de video trabada** y recuperar la voz.
61. **Detección de juego**: baja prioridades de fondo y se comporta mientras hay un juego abierto.
62. **Respaldo automático** de un disco a otro **(opcional)**.
63. **Limpieza automática** de archivos temporales.
64. **Avisos de actualizaciones** (solo lectura; nunca instala nada).

</details>

<details>
<summary><b>6. Música y video</b> (65–74)</summary>

65. **Control de YouTube Music**: play/pausa, siguiente/anterior, volumen, "qué suena" y "pon una canción".
66. **Música según el ánimo.**
67. **El personaje baila al ritmo de la música** en pantalla.
68. **Playlists** (por ejemplo para jugar o para trabajar).
69. **Canales de YouTube por nombre** y el último video de un creador **(necesita internet)**.
70. **Poner una serie o película en sitios de streaming** (Crunchyroll, Netflix, Disney+, Paramount+, Max)
    **(necesita la extensión de Brave)**.
71. **Controlar el video de streaming por voz**: pausa, adelantar, saltar el intro, siguiente capítulo,
    pantalla completa, subtítulos, volumen **(necesita la extensión de Brave)**.
72. **Detectar capítulos nuevos** de tus series **(opcional; necesita internet)**.
73. **Guarda sus avisos mientras hay un video** (los retiene y te los dice al pausar).
74. **Canta cuando se lo pides** ("Claudia, canta …") si conectas tu propia voz: busca la canción, separa la voz,
    la canta con tu modelo de voz RVC y la mezcla **(opcional; necesita GPU NVIDIA, internet y una voz que
    tengas derecho a usar — ver [rvc/LEEME.md](rvc/LEEME.md))**.

</details>

<details>
<summary><b>7. Casa, domótica y hardware</b> (75–88)</summary>

75. **Luces RGB de la tarjeta de video** (OpenRGB) **(necesita hardware)**.
76. **Tira LED de la pieza** por un hub domótico **(necesita hardware/cuenta)**.
77. **Aire acondicionado portátil** **(necesita hardware)**.
78. **Ventilador por el infrarrojo del celular** **(necesita hardware)**.
79. **Tele por el infrarrojo del celular** **(necesita hardware)**.
80. **Gestos y postura con la cámara** **(necesita hardware)**.
81. **Cámara "viva"**: cansancio, mucho rato sentado, "volviste" y aviso de reunión **(necesita hardware)**.
82. **Ayuda con la dieta** con cálculo local de calorías e ideas de comidas **(apagada por defecto)**.
83. **Recordatorios de estiramiento / pausas obligadas.**
84. **Modo acostado: muda** de noche.
85. **Silencio automático en reuniones.**
86. **Modo transmisión / compartir pantalla** (mueve sus ventanas y protege las capturas) **(opcional)**.
87. **Control del bot de Discord y estado de presencia** **(necesita cuenta)**.
88. **Conectar / desconectar Tailscale por voz** **(necesita cuenta)**.

</details>

<details>
<summary><b>8. El personaje en pantalla</b> (89–106)</summary>

89. **Personaje 3D (VRM) o chibi (imágenes)** en una segunda pantalla que refleja lo que hace
    (escuchando, pensando, hablando, bailando).
90. **Personalidades**: normal, tsundere, yandere, brujita, sensei/mentora, kuudere, genki, mayordoma.
91. **Disfraces y tamaño** (chibi o normal).
92. **Boca y cara sincronizadas con el habla.**
93. **Fondos detrás del personaje.**
94. **Vida propia y pausas activas** cuando no estás.
95. **Camina por la segunda pantalla y se sienta en tus ventanas.**
96. **Comportamiento de noche**: bosteza, le da sueño, se pone pijama.
97. **Mascotas** que vienen de visita.
98. **Globos de pensamiento** (lo que "piensa", sin decirlo).
99. **Reacciones cuando la tocas.**
100. **Celebra tus logros.**
101. **Chistes según la personalidad.**
102. **Modo "una más y me acuesto".**
103. **"¡Volviste!"** cuando regresas.
104. **Teclado compañero** (estilo bongo-cat) **(opcional, apagado por defecto)**.
105. **Se cambia de ropa según el clima.**
106. **Tus propios personajes (paquetes)**: crear personajes con su nombre, palabra de activación,
     personalidad e imágenes (ver `CHARACTERS.md`).

</details>

<details>
<summary><b>9. Japonés e idiomas</b> (107–115)</summary>

107. **Traducir frases fijas al japonés.**
108. **Ayudas de lectura** (furigana/romaji) en el globo.
109. **Guarda kanji y enseñanzas** en el historial.
110. **Modo sensei / profesora** con lecciones y preguntas locales.
111. **Palabra japonesa del día.**
112. **Kanji del día** con orden de trazos.
113. **"¿Cómo digo esto en keigo?"**
114. **Guardar frases de un anime** **(opcional)**.
115. **Interfaz/texto multilenguaje** (inglés, español, japonés).

</details>

<details>
<summary><b>10. App del celular (Android)</b> (116–128)</summary>

116. **Conversar con el asistente desde el celular**, con la misma voz.
117. **Consolas remotas**: leer y escribir las consolas de IA del PC **(huella/PIN)**.
118. **Touchpad**: usar el celular como mouse y teclado del PC **(huella)**.
119. **Pasar archivos** entre el celular y el PC.
120. **Buzón** para mensajes y listas que te manda el asistente.
121. **Tarjetas de la app** (por ejemplo la tarjeta del aire y la de consolas).
122. **Avisos al celular.**
123. **Mandar un enlace del celular al PC.**
124. **"Mándamelo al celu".**
125. **Botón de despertar** el PC cuando está dormido.
126. **Botones de respuesta** a sus preguntas en el celular.
127. **Emparejamiento seguro** (código de 6 dígitos, pedidos firmados con HMAC), solo red de casa o Tailscale.
128. **Confirmación con huella** para lo muy delicado.

</details>

<details>
<summary><b>11. Instalación, seguridad y extras</b> (129–134)</summary>

129. **Primer arranque guiado**: elegir motor, idioma de la voz, idiomas del texto en pantalla, país,
     palabra de activación y (opcional) el PIN de control remoto.
130. **Ventana/menú de configuración** para cambiar todo después.
131. **"Muéstrame los comandos"** — chuleta de comandos de voz.
132. **Juegos simples con el asistente**: piedra-papel-tijera y adivina el número.
133. **Juegos gratis** (los gratis de la semana) y **ofertas de tu lista de deseos** **(opcional; necesita internet)**.
134. **Resumen del mes ("Wrapped")** armado con datos que el asistente ya guarda localmente.

</details>

<details>
<summary><b>12. Comunicación (correo y Slack)</b> (135–138)</summary>

135. **Resumen diario de correos importantes** — te dice solo los importantes **(necesita cuenta)**.
136. **Ordenar correos con etiquetas** **(necesita cuenta)**.
137. **Pendientes de Slack**: menciones y mensajes dirigidos a ti de las últimas ~48 h **(necesita cuenta)**.
138. **Borrador en Slack por voz** — tú aprietas Enviar **(necesita cuenta)**.

</details>

## Privacidad

Qué datos quedan en tu PC y cuáles no: **[PRIVACY.md](PRIVACY.md)**. En resumen: config, memoria, diario,
grabaciones y claves quedan local (las claves cifradas con DPAPI de Windows); **sin telemetría**; tus
pedidos de texto van solo al motor de IA que elijas.

## Créditos y licencia

El **código** es software libre bajo **GNU GPL-3.0** (ver [LICENSE](LICENSE)). Las **imágenes de Claudia** son CC BY-NC 4.0 (no comercial). Las **voces y modelos** de terceros **no se incluyen**. Detalle y
compatibilidad con GPL-3.0 en **[CREDITS.md](CREDITS.md)**.

Repositorio: **https://github.com/Fernote/claudia**

## Aviso no oficial

Este es un proyecto **no oficial** y **no tiene ninguna relación con Anthropic**. "Claude" es una marca
de Anthropic; "Claude Code" es una herramienta de Anthropic que este proyecto puede invocar si la tienes
instalada. Las demás marcas son de sus respectivos dueños.

## Contribuir

Es una base para aprender: copiá, cambiá y adaptá a tu gusto. Si encontrás un error, contalo.

## Donar

Si te sirve, puedes apoyar el proyecto. Las donaciones apoyan el código de Claudia; los paquetes de Miku y Teto son gratis.

<p align="center"><a href="https://paypal.me/ProyectoClaudia"><img src="docs/img/donate_es.png" alt="Donar — PayPal" width="560"></a></p>
