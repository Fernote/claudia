"""Ventana "Configuración de Claude" (06-11, "_antes_menu_simple_20261106").

El menú del ícono quedó corto (lo de todos los días); todo lo demás vive aquí, en pestañas.
La ventana NO tiene lógica propia: recibe los mismos grupos que arma claudia.ajustes_menu(j)
((título, [(valor, etiqueta)], actual, acción), None, (carpeta, [...]) y ('orden', etiqueta, función))
y llama a las MISMAS acciones que el menú. Los cambios se guardan y se aplican sin reiniciar.

Uso desde claudia.py (hilo de Tk de la burbuja):
 ventana_config.abrir(tk, padre, obtener_grupos, en_hilo, acciones, areas, log)
"""
import os

import traduccion_interfaz as T

FONDO, TEXTO, ACENTO, SUAVE, CAJA = '#0b0f14', '#e6f2f1', '#39c5bb', '#7d8b99', '#141a24'
TITULO_VENTANA = 'Configuración de Claude'
_ABIERTA = {'v': None}

# 13-11 ("_antes_menuorden_20261113"): una línea de ayuda bajo cada opción (por su título; lo que no está, sin ayuda).
# Los títulos de "Disfraz de X" y "Personalidad de X" se buscan por el comienzo.
AYUDA = {
    'Personaje': 'Quién te acompaña. Cada una tiene su voz y su forma de hablar.',
    'Personalidad de': 'Cómo te habla (tierna, tsundere, sensei...).',
    'Voz': 'Qué voz usa para hablarte.',
    'Modo': 'Conversar = solo charla · Consulta = puede mirar cosas · Control total = puede usar el PC.',
    'Muda': 'Muda: no habla en voz alta, solo escribe en el globo.',
    'Modo transmisión': 'Mientras transmites o compartes pantalla: nada en la pantalla principal.',
    'Modo sensei': 'Claude te da clases.',
    'Materia de la clase': 'De qué es la clase de la sensei.',
    'Idioma al hablar': 'En japonés el globo muestra la traducción al español.',
    'Japonés que aprendo (palabra del día)': 'Qué tipo de palabras te enseña cada día.',
    'Ayuda de lectura (japonés del globo)': 'Romaji o kana bajo el japonés del globo.',
    'Ocultar el español un rato': 'Para practicar: el español aparece después (o al hacer clic).',
    'Hora de la palabra del día (noche)': 'Desde qué hora de la noche te da la palabra y el kanji (hasta la 01:30).',
    'Palabra japonesa del día': 'Una palabra intermedia o avanzada cada noche (pedirla funciona a cualquier hora).',
    'Kanji del día (con trazos)': 'Muestra cómo se escribe un kanji, trazo por trazo.',
    'Enseñanzas de japonés en el historial': 'Kanji, palabras y frases en japonés quedan en el historial, con romaji.',
    'Tamaño de Claude': 'Modelo 3D o la Claude chibi de dibujos.',
    'Disfraz de': 'Ropa de la chibi.',
    'Ropa según el clima': 'Se pone ropa de lluvia, playa o invierno según el tiempo.',
    'Pijama de noche': 'De noche se pone pijama.',
    'Fondo detrás de la chibi': 'Una pieza de fondo detrás de ella, según la hora y la estación.',   # 25-11
    'Avatar': 'Mostrar u ocultar a Claude en la pantalla 2.',
    'Hablar por su cuenta': 'A veces dice algo sola tras un rato de silencio (no gasta tokens).',
    '"¡Claude da yo~!" de vez en cuando': 'Solo con Claude: máximo 2 veces al día.',
    'Teclea conmigo (chibi)': 'La chibi teclea cuando escribes (no guarda lo que escribes).',
    'Vida propia (chibi)': 'Cuando no le hablas: lee, dibuja, canta sin sonido o se estira.',
    'Mascotas (gatito, murcielaguito...)': 'Su mascota aparece de vez en cuando.',
    'Bostezos y siestas de noche': 'De noche bosteza y puede quedarse dormida.',
    'Bailar al ritmo de la música': 'Baila al compás de lo que suena.',
    'Pasear por las ventanas (pantalla 2)': 'Trepa y se sienta sobre las ventanas de la pantalla 2.',
    'Reaccionar cuando la toco': 'Pone caras y dice algo cuando le haces clic.',
    'Pensamientos en el globo': 'A veces muestra lo que "piensa" en una nube.',
    # 26-11 (_antes_viva): Claude más viva
    'Mirar el mouse y parpadear (chibi)': 'Quieta, mira hacia el mouse y parpadea; nunca jugando ni transmitiendo.',
    'Marearse si agito el mouse encima': 'Si mueves el mouse rápido encima de ella, se marea (con tope).',
    'Saludo al prender y despedida al apagar': 'Te saluda al prender el PC y se despide con la mano al apagarla.',
    'Reaccionar a la música (rock, "¡esa es mía!")': 'Con rock mueve más la cabeza; con una canción suya dice "¡esa es mía!".',
    'Micrófono': 'Con qué micrófono te escucha.',
    'Parlantes / audífonos': 'Por dónde sale su voz.',
    'Modo espera': 'Se duerme sola tras un rato sin uso; la despiertas diciendo "Claude".',
    'Charla seguida (sin repetir "Claude")': 'Para conversar largo sin decir "Claude" cada vez.',
    'Seguir escuchando un ratito tras charlar': 'Tras una charla te escucha unos segundos sin el nombre.',
    'Ver en el globo lo que entiende': 'Muestra en el globo lo que va entendiendo mientras hablas.',
    'Empezar antes en respuestas largas': 'Empieza a hablar con la primera parte, sin esperar todo.',
    'Chistes': 'Chistes según la personalidad, sin gastar tokens.',
    'Callarme en las reuniones': 'En Teams/Zoom/Meet con micrófono: responde solo en el globo.',
    'Pasarme a la pantalla 2 en las reuniones': 'Al empezar una reunión, Claude se va a la pantalla 2.',
    'Contar Discord como reunión': 'Si dices que sí, también se calla en llamadas de Discord.',
    'Ofrecer el cierre del día': 'Al final de la jornada te ofrece un resumen del día.',
    '"¿Almorzaste?" a mediodía': 'Te pregunta si almorzaste (días hábiles).',
    'Ordenar mis mensajes con etiquetas': 'Cada mañana pone etiquetas a los mensajes nuevos (nunca borra ni responde).',
    'Consultor de proyectos ("¿qué puedo adelantar?")': 'Responde "¿qué puedo adelantar?" y "¿qué le pido a X?" '
                                                         'con TDR, Almacenamiento y fechas (solo lee; nunca envía).',
    'Letra de lo que suena (globo)': 'Muestra la línea que va sonando de la canción.',
    'Avisar lanzamientos de mis artistas': 'Te avisa cuando tus artistas sacan algo nuevo.',
    'Comentar mis partidas de LoL': 'Frases cortas durante tus partidas (no gasta tokens).',
    'Comentarios de LoL también al celular': 'Si dices que sí, esos comentarios también llegan al celular.',
    'Claude encima de la partida de LoL': 'Una Claude chica en la esquina mientras juegas LoL.',
    'Juegos con Claude (cachipún, adivinar...)': '"Juguemos cachipún" o "a adivinar el número".',
    'Avisos de descanso (pausas y agua)': 'Te recuerda hacer pausas y tomar agua.',
    '"¡Volviste!" al regresar al PC': 'Te saluda cuando vuelves después de un rato.',
    'Celebrar mis logros (confeti)': '"Terminé el informe" = confeti y una frase.',
    'Avisar actualizaciones del PC': 'Te avisa si hay actualizaciones de Windows o NVIDIA (no instala nada).',
    'Ofrecer mi resumen del mes (día 1)': 'El día 1 te ofrece tu "Claude Wrapped" del mes.',
    'Buscar precios para comprar': '"Quiero comprar X": busca precios (1 búsqueda con Haiku).',
    'Comprar por voz ("cómprame X")': '"Cómprame X": abre la página y solo aprieta "Agregar al carro" (sí + confirmo). '
                                      'Cancelar lo haces tú.',
    'Mensajes sin decir la app ("escríbele a X")': '"Escríbele a X que...": elige WhatsApp, Discord, mensaje o Chat y '
                                                   'siempre pregunta antes. El texto no se cambia.',
    'Postura con la cámara': 'Usa la cámara solo si dices que sí; nunca guarda fotos.',
    'Gestos con la mano (cámara)': 'Usa la cámara solo si dices que sí; nunca guarda fotos.',
    'Cámara viva (cansancio, saludo, reacciones)': 'Cansancio, rato sentado, saludo al volver y reacciones; local, '
                                                   'sin guardar fotos. Tapada no gasta nada.',   # 02-12
    'Memoria': 'Lo que Claude recuerda de ti entre conversaciones.',
    'Cerebro': 'Qué modelo de Claude usa (Haiku gasta menos).',
}


def ayuda(titulo):
    """Línea de ayuda de una opción ('' si no tiene). El título y la ayuda salen en el idioma de la interfaz."""
    if not titulo:
        return ''
    clave = None
    if titulo in AYUDA:                       # título todavía en español
        clave = titulo
    else:
        for k in AYUDA:                       # título ya traducido al inglés
            if T.t(k) == titulo:
                clave = k
                break
    if clave is None:
        for c in ('Personalidad de', 'Disfraz de'):
            trad = T.t(c)
            if titulo.startswith(c) or (trad and trad != c and titulo.startswith(trad)):
                clave = c
                break
    if clave is None:
        return ''
    if T.idioma() != 'en':
        return AYUDA[clave]
    return T.AYUDA_EN.get(clave, AYUDA[clave])


def _pestanas(grupos, acciones):
    """[(título de la pestaña, [elementos])] a partir de los grupos de ajustes_menu y de las acciones sueltas.
 Lo de arriba del menú (Personaje, Personalidad, Voz, Modo, Muda) va en la primera pestaña."""
    arriba, carpetas = [], []
    for g in grupos or []:
        if g is None:
            continue
        if len(g) == 2:
            carpetas.append((g[0], [x for x in g[1] if x is not None]))
        else:
            arriba.append(g)
    out = []
    if arriba:
        out.append((T.t('Personaje y voz'), arriba))
    out.extend(carpetas)
    if acciones:
        out.append((T.t('Acciones'), list(acciones)))
    return out


def titulos(grupos, acciones):
    """Todo lo que la ventana muestra (títulos de las listas y etiquetas de las órdenes), para las pruebas."""
    out = []
    for _, cont in _pestanas(grupos, acciones):
        for x in cont:
            out.append(x[1] if x[0] == 'orden' else x[0])
    return out


def _lugar(areas, ancho, alto):
    """Centro de la segunda pantalla si hay (donde vive Claude); si no, de la principal."""
    segunda = next((a for a in areas or [] if not a[4]), None)
    zona = segunda or next((a for a in areas or [] if a[4]), None)
    if zona is None:
        return None
    l, t, r, b = zona[:4]
    return max(l, l + (r - l - ancho) // 2), max(t, t + (b - t - alto) // 2)


class Ventana:
    def __init__(self, tk, padre, obtener_grupos, en_hilo, acciones=None, areas=None, log=None,
                 abrir_config=None, mostrar=True):
        from tkinter import ttk
        self.tk, self.ttk = tk, ttk
        self.obtener_grupos = obtener_grupos
        self.en_hilo = en_hilo
        self.acciones = list(acciones or [])
        self.log = log or (lambda *a, **k: None)
        self.propia = padre is None                 # sin burbuja: la ventana es su propia raíz de Tk
        self.win = tk.Tk() if self.propia else tk.Toplevel(padre)
        w = self.win
        if not mostrar:
            w.withdraw()
        w.title(T.t(TITULO_VENTANA))
        w.configure(bg=FONDO)
        w.minsize(720, 520)
        try:
            w.iconbitmap(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'claude.ico'))
        except Exception:
            pass
        self._estilo()
        self.vars = []
        self.mostrado = []                           # títulos que quedaron en pantalla (para las pruebas)
        self.cuaderno = ttk.Notebook(w, style='Claude.TNotebook')
        self.cuaderno.pack(fill='both', expand=True, padx=10, pady=(10, 4))
        pie = tk.Frame(w, bg=FONDO)
        pie.pack(fill='x', padx=10, pady=(0, 10))
        tk.Label(pie, text=T.t('Los cambios se guardan y se aplican al tiro.'), bg=FONDO, fg=SUAVE,
                 font=('Segoe UI', 9)).pack(side='left')
        ttk.Button(pie, text=T.t('Cerrar'), style='Claude.TButton', command=self.cerrar).pack(side='right')
        if abrir_config is not None:
            ttk.Button(pie, text=T.t('Abrir config.json'), style='Claude.TButton',
                       command=abrir_config).pack(side='right', padx=6)
        self._pendiente = None
        self.rellenar()
        ancho, alto = 860, 720                      # 13-11: pestañas a la izquierda (son 11)
        pos = _lugar(areas, ancho, alto)
        w.geometry('%dx%d' % (ancho, alto) + ('+%d+%d' % pos if pos else ''))
        w.protocol('WM_DELETE_WINDOW', self.cerrar)
        w.bind('<Escape>', lambda e: self.cerrar())
        if mostrar:
            w.lift()
            w.attributes('-topmost', True)
            w.after(400, lambda: w.attributes('-topmost', False))
            w.focus_force()

    def _estilo(self):
        s = self.ttk.Style(self.win)
        try:
            s.theme_use('clam')
        except Exception:
            pass
        # 13-11 (_antes_menuorden): pestañas en columna a la izquierda ('wn'), todas visibles sin flechas
        s.configure('Claude.TNotebook', background=FONDO, borderwidth=0, tabposition='wn')
        s.configure('Claude.TNotebook.Tab', background=CAJA, foreground=SUAVE, padding=(12, 6), font=('Segoe UI', 10),
                    width=22)
        s.map('Claude.TNotebook.Tab', background=[('selected', ACENTO)], foreground=[('selected', FONDO)])
        s.configure('Claude.TFrame', background=FONDO)
        s.configure('Claude.TButton', background=CAJA, foreground=TEXTO, padding=(10, 4), font=('Segoe UI', 10))
        s.map('Claude.TButton', background=[('active', ACENTO)], foreground=[('active', FONDO)])
        s.configure('Claude.TCombobox', fieldbackground=CAJA, background=CAJA, foreground=TEXTO, arrowcolor=ACENTO)
        s.map('Claude.TCombobox', fieldbackground=[('readonly', CAJA)], foreground=[('readonly', TEXTO)])
        self.win.option_add('*TCombobox*Listbox.background', CAJA)
        self.win.option_add('*TCombobox*Listbox.foreground', TEXTO)
        self.win.option_add('*TCombobox*Listbox.selectBackground', ACENTO)
        self.win.option_add('*TCombobox*Listbox.selectForeground', FONDO)

    # --- contenido
    def rellenar(self):
        tk, ttk = self.tk, self.ttk
        actual = None
        try:
            actual = self.cuaderno.tab(self.cuaderno.select(), 'text')
        except Exception:
            pass
        for hijo in self.cuaderno.winfo_children():
            hijo.destroy()
        self.vars, self.mostrado = [], []
        try:
            grupos = self.obtener_grupos()
        except Exception as e:
            self.log('Configuración: no pude armar los ajustes (%s)' % e, 'r')
            grupos = []
        elegir = None
        for titulo, cont in _pestanas(grupos, self.acciones):
            hoja = tk.Frame(self.cuaderno, bg=FONDO)
            self.cuaderno.add(hoja, text=titulo)
            if titulo == actual:
                elegir = hoja
            fila = 0
            for x in cont:
                if x[0] == 'orden':
                    ttk.Button(hoja, text=x[1], style='Claude.TButton',
                               command=(lambda f, et: lambda: self._orden(f, et))(x[2], x[1])
                               ).grid(row=fila, column=0, columnspan=2, sticky='w', padx=12, pady=4)
                    self.mostrado.append(x[1])
                else:
                    self._grupo(hoja, fila, *x)
                    self.mostrado.append(x[0])
                    texto_ayuda = ayuda(x[0])
                    if texto_ayuda:                  # 13-11: una línea de ayuda debajo, en gris
                        fila += 1
                        tk.Label(hoja, text=texto_ayuda, bg=FONDO, fg=SUAVE, font=('Segoe UI', 8), anchor='w',
                                 justify='left', wraplength=560
                                 ).grid(row=fila, column=0, columnspan=2, sticky='w', padx=(20, 12), pady=(0, 4))
                fila += 1
            hoja.columnconfigure(1, weight=1)
        if elegir is not None:
            self.cuaderno.select(elegir)

    def _grupo(self, hoja, fila, titulo, opciones, actual, accion):
        tk, ttk = self.tk, self.ttk
        tk.Label(hoja, text=titulo, bg=FONDO, fg=ACENTO, font=('Segoe UI', 10, 'bold'), anchor='w'
                 ).grid(row=fila, column=0, sticky='nw', padx=(12, 8), pady=6)
        if len(opciones) <= 3:                       # pocas opciones: botones redondos en una fila
            var = tk.StringVar(value=actual)
            self.vars.append(var)
            caja = tk.Frame(hoja, bg=FONDO)
            caja.grid(row=fila, column=1, sticky='w', pady=4)
            # 12-11: etiquetas largas (p. ej. "Japonés que aprendo") = una debajo de otra, para que no se corten
            lado = 'top' if sum(len(e) for _, e in opciones) > 45 else 'left'
            for valor, etiqueta in opciones:
                tk.Radiobutton(caja, text=etiqueta, value=valor, variable=var, bg=FONDO, fg=TEXTO,
                               selectcolor=CAJA, activebackground=FONDO, activeforeground=ACENTO,
                               font=('Segoe UI', 10), anchor='w',
                               command=(lambda v: lambda: self._cambiar(titulo, accion, v))(valor)
                               ).pack(side=lado, padx=(0, 10), anchor='w')
            return
        etiquetas = [e for _, e in opciones]
        valores = [v for v, _ in opciones]
        var = tk.StringVar(value=etiquetas[valores.index(actual)] if actual in valores else '')
        self.vars.append(var)
        combo = ttk.Combobox(hoja, textvariable=var, values=etiquetas, state='readonly', style='Claude.TCombobox',
                             font=('Segoe UI', 10), width=40)
        combo.grid(row=fila, column=1, sticky='we', padx=(0, 12), pady=4)

        def elegido(_e=None):
            e = var.get()
            if e in etiquetas:
                self._cambiar(titulo, accion, valores[etiquetas.index(e)])
        combo.bind('<<ComboboxSelected>>', elegido)

    def _cambiar(self, titulo, accion, valor):
        self.log('Configuración: %s -> %s' % (titulo, valor), 'g')
        self.en_hilo(accion, valor)
        self._refrescar_luego()

    def _orden(self, funcion, etiqueta):
        self.log('Configuración: %s' % etiqueta, 'g')
        try:
            funcion()
        except Exception as e:
            self.log('Configuración: falló "%s" (%s)' % (etiqueta, e), 'r')
        self._refrescar_luego()

    def _refrescar_luego(self):
        """Tras un cambio, vuelve a leer los ajustes (marca lo nuevo; p. ej. otro personaje = otros disfraces)."""
        if self._pendiente is not None:
            try:
                self.win.after_cancel(self._pendiente)
            except Exception:
                pass
        self._pendiente = self.win.after(900, self._refrescar)

    def _refrescar(self):
        self._pendiente = None
        try:
            if self.win.winfo_exists():
                self.rellenar()
        except Exception:
            pass

    def cerrar(self):
        _ABIERTA['v'] = None
        try:
            if self.propia:
                self.win.quit()
            self.win.destroy()
        except Exception:
            pass


def abrir(tk, padre, obtener_grupos, en_hilo, acciones=None, areas=None, log=None, abrir_config=None):
    """Abre la ventana (o la trae al frente si ya está abierta). Llamar desde el hilo de Tk de `padre`.
 Sin `padre` (sin burbuja), crea su propia raíz de Tk y se queda en su ciclo hasta cerrarla."""
    v = _ABIERTA.get('v')
    if v is not None and v.propia:
        return v                                     # ya abierta en su propio hilo de Tk: no tocarla desde aquí
    try:
        if v is not None and v.win.winfo_exists():
            v.rellenar()
            v.win.deiconify()
            v.win.lift()
            v.win.focus_force()
            return v
    except Exception:
        pass
    v = _ABIERTA['v'] = Ventana(tk, padre, obtener_grupos, en_hilo, acciones, areas, log, abrir_config)
    if v.propia:
        v.win.mainloop()
    return v
