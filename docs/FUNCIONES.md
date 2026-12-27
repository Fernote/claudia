# Claudia / Claudia — Lista completa de funciones

Esta es la lista completa, punto por punto, de lo que **puede hacer el código de esta copia**. Todo lo
de aquí se comprobó contra los módulos que de verdad vienen en este repositorio. Las funciones que están
**apagadas por defecto**, o que necesitan una **cuenta o un hardware extra**, van marcadas:

- **(opcional, apagada por defecto)** — existe, pero está desactivada hasta que la enciendas en `config.json`.
- **(necesita cuenta)** — necesita tus propias credenciales o un servicio conectado.
- **(necesita hardware)** — necesita hardware concreto (cámara, una luz/aire compatible, celular con
  infrarrojo, una GPU NVIDIA, micrófono, etc.).

> **Es una versión de prueba**, compartida como base para aprender. **No todas las funciones se han
> probado en todos los equipos/combinaciones**; algunas cosas pueden necesitar cambios en el código o en
> la configuración para funcionar en tu máquina. Los módulos personales/del trabajo se quitaron de esta
> copia pública y quedan inertes.

Índice por temas:

1. [Voz y escucha](#1-voz-y-escucha)
2. [Motores de IA y el "cerebro"](#2-motores-de-ia-y-el-cerebro)
3. [Control del PC](#3-control-del-pc)
4. [Calendario, recordatorios, tiempo y notas](#4-calendario-recordatorios-tiempo-y-notas)
5. [Información y salud del PC](#5-información-y-salud-del-pc)
6. [Música y video](#6-música-y-video)
7. [Casa, domótica y hardware](#7-casa-domótica-y-hardware)
8. [El personaje en pantalla](#8-el-personaje-en-pantalla)
9. [Japonés e idiomas](#9-japonés-e-idiomas)
10. [App del celular (Android)](#10-app-del-celular-android)
11. [Instalación, seguridad y extras](#11-instalación-seguridad-y-extras)
12. [Comunicación (correo y Slack)](#12-comunicación-correo-y-slack)

---

## 1. Voz y escucha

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

## 2. Motores de IA y el "cerebro"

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

## 3. Control del PC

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

## 4. Calendario, recordatorios, tiempo y notas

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

## 5. Información y salud del PC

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

## 6. Música y video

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
    tengas derecho a usar — ver [rvc/LEEME.md](../rvc/LEEME.md))**.

## 7. Casa, domótica y hardware

*Toda esta sección es **(opcional, apagada por defecto)** y necesita el hardware/servicio que
corresponda.*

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

## 8. El personaje en pantalla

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

## 9. Japonés e idiomas

107. **Traducir frases fijas al japonés.**
108. **Ayudas de lectura** (furigana/romaji) en el globo.
109. **Guarda kanji y enseñanzas** en el historial.
110. **Modo sensei / profesora** con lecciones y preguntas locales.
111. **Palabra japonesa del día.**
112. **Kanji del día** con orden de trazos.
113. **"¿Cómo digo esto en keigo?"**
114. **Guardar frases de un anime** **(opcional)**.
115. **Interfaz/texto multilenguaje** (inglés, español, japonés).

## 10. App del celular (Android)

*La app está en `app_celular/`; se empareja con un código de 6 dígitos y solo acepta la red de la casa
o Tailscale. Ver `app_celular/CONECTAR.md`.*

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

## 11. Instalación, seguridad y extras

129. **Primer arranque guiado**: elegir motor, idioma de la voz, idiomas del texto en pantalla, país,
     palabra de activación y (opcional) el PIN de control remoto.
130. **Ventana/menú de configuración** para cambiar todo después.
131. **"Muéstrame los comandos"** — chuleta de comandos de voz.
132. **Juegos simples con el asistente**: piedra-papel-tijera y adivina el número.
133. **Juegos gratis** (los gratis de la semana) y **ofertas de tu lista de deseos** **(opcional; necesita internet)**.
134. **Resumen del mes ("Wrapped")** armado con datos que el asistente ya guarda localmente.

## 12. Comunicación (correo y Slack)

*Estas funciones leen/redactan correo y Slack **por los conectores de Claude/OpenCode**; necesitan tu
propia cuenta conectada y no guardan credenciales propias.*

135. **Resumen diario de correos importantes** — te dice solo los importantes **(necesita cuenta)**.
136. **Ordenar correos con etiquetas** **(necesita cuenta)**.
137. **Pendientes de Slack**: menciones y mensajes dirigidos a ti de las últimas ~48 h **(necesita cuenta)**.
138. **Borrador en Slack por voz** — tú aprietas Enviar **(necesita cuenta)**.
