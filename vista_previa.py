"""Vista previa de lo que dices (11-11, idea 10 de informes\\ideas_github_asistentes_20261111.md; la idea viene de
RealtimeSTT (Apache-2.0): solo la idea, sin código copiado).

Mientras le hablas a Claude (ya despierta), el globo muestra en vivo, en gris y cursiva, lo que Whisper va entendiendo;
al terminar la frase se reemplaza por el texto final. Así ves enseguida si te entendió mal.

Liviano: cada ~0,8 s, en un hilo aparte, se transcribe el audio acumulado con el MISMO Whisper ya cargado (beam 1, sin
VAD, sin reintentos). Nunca debe atrasar la transcripción final:
 - solo arranca una pasada si sigues hablando (silencio corto) y si la anterior ya terminó;
 - no arranca si, por lo que tardan las pasadas, no alcanzaría a terminar antes de que la frase se dé por terminada;
 - si las pasadas tardan de más o la transcripción final tuvo que esperar a una, se apaga sola (queda en claudia.log
 "Vista previa: me apago sola ..."); desde el 03-12 vuelve sola a los `vista_previa_volver_min` (30) minutos.
Este módulo no sabe nada de Claudia: claudia.py le pasa con qué transcribir, cómo limpiar el texto y si se permite.
"""

import threading
import time

import numpy as np

RATE = 16000


class VistaPrevia:
    def __init__(self, log=None):
        self.log = log or (lambda *a, **k: None)
        self.lock = threading.Lock()
        self.gen = 0                 # frase actual (empezar/borrar/final la cambian: una pasada vieja no pisa nada)
        self.abierta = False         # hay una frase en curso con vista previa
        self.texto = ''              # lo último entendido de la frase en curso (vista previa)
        self.t_texto = 0.0           # cuándo cambió (si queda colgado, el globo lo suelta solo)
        self.t_cerrada = 0.0         # cuándo terminó la frase (el texto sigue hasta que llega el final)
        self.cortado = False         # la frase es más larga que vista_previa_max_audio_s: se mira solo el final
        self.final = ''              # texto final (ya entendido entero)
        self.final_hasta = 0.0
        self.ocupada = False         # hay una pasada corriendo
        self.t_ult = 0.0             # cuándo empezó la última pasada (o la frase)
        self.dur_media = None        # cuánto tardan las pasadas (promedio móvil)
        self.lentas = 0              # pasadas lentas seguidas
        self.choques = 0             # veces que la transcripción final tuvo que esperar a una pasada (de más)
        self.t_choque = 0.0
        self._apagada = ''           # motivo si se apagó sola (ver la propiedad `apagada`)
        self._t_apagada = 0.0
        self.volver_s = 1800.0       # 03-12: config "vista_previa_volver_min" (30); 0 = hasta reiniciar, como antes
        self.stats = {'pasadas': 0, 'seg': 0.0, 'max': 0.0, 'choques': 0, 'espera_final': 0.0, 'frases': 0}

    # 03-12 (_antes_errores): antes se apagaba hasta reiniciar Claudia, y los "choques" se sumaban todo el día (el 03-12
    # 21:12 se apagó por 3 esperas cortas repartidas en horas). Ahora vuelve sola a los `vista_previa_volver_min`
    # minutos, con los contadores en cero (las pasadas lentas venían de ratos con la tarjeta ocupada: juegos).
    @property
    def apagada(self):
        if self._apagada and self.volver_s > 0 and time.time() - self._t_apagada >= self.volver_s:
            motivo, self._apagada = self._apagada, ''          # sin el candado: se lee también con él tomado
            self.lentas = self.choques = 0
            self.dur_media = None
            self.t_choque = 0.0
            self.log('Vista previa: vuelvo a encenderme (pasaron %.0f min desde que me apagué: %s)'
                     % (self.volver_s / 60.0, motivo), 'g')
        return self._apagada

    @apagada.setter
    def apagada(self, motivo):
        self._apagada = motivo or ''
        self._t_apagada = time.time() if motivo else 0.0

    def _leer_volver(self, cfg):
        try:
            self.volver_s = max(0.0, float(cfg.get('vista_previa_volver_min', 30))) * 60.0
        except (TypeError, ValueError, AttributeError):
            self.volver_s = 1800.0

    # ------------------------------------------------------------------ frase
    def empezar(self, texto=''):
        """Frase nueva con vista previa (texto = lo que ya se sabe, p. ej. lo que oyó la 1.ª mirada del nombre)."""
        with self.lock:
            self.gen += 1
            self.abierta, self.cortado = True, False
            self.texto, self.t_texto = (texto or ''), time.time()
            self.final, self.final_hasta = '', 0.0
            self.t_ult = time.time()
            self.stats['frases'] += 1
            return self.gen

    def cerrar(self):
        """La frase terminó: no más pasadas; lo último entendido sigue en el globo hasta que llegue el final."""
        with self.lock:
            if self.abierta:
                self.abierta, self.t_cerrada = False, time.time()

    def borrar(self):
        """La frase no era para Claude (no traía el nombre, "no era para mí", no era tu voz, no se entendió nada):
 se borra del globo y una pasada en curso ya no escribe nada."""
        with self.lock:
            self.gen += 1
            self.abierta = False
            self.texto = self.final = ''
            self.final_hasta = 0.0

    def poner_final(self, texto, segundos=2.5):
        """El texto final reemplaza la vista previa por `segundos` (o hasta que Claude hable)."""
        texto = str(texto or '').strip()
        with self.lock:
            self.gen += 1
            self.abierta = False
            self.texto = ''
            self.final = texto
            self.final_hasta = time.time() + max(0.0, float(segundos)) if texto else 0.0

    def globo(self, espera_final_s=4.0, colgado_s=10.0):
        """(texto, es_final) para el globo, o ('', False)."""
        ahora = time.time()
        with self.lock:
            if self.final and ahora < self.final_hasta:
                return self.final, True
            if self.texto and ahora - self.t_texto < colgado_s and (
                    self.abierta or ahora - self.t_cerrada < espera_final_s):
                return self.texto, False
        return '', False

    # ------------------------------------------------------------------ pasadas
    def tal_vez(self, bloques, silencio, largo, transcribir, limpiar, cfg, limite_s=0.7, permitido=None):
        """Llamar tras CADA bloque del micrófono (hilo del micrófono): casi siempre sale enseguida sin hacer nada.
 bloques: función -> lista de bloques int16 hasta ahora (solo se llama si toca una pasada).
 silencio: segundos de silencio al final de lo dicho; largo: segundos de la frase.
 limite_s: con cuánto silencio la frase se da por terminada (y empieza la transcripción final).
 permitido: función -> '' si se puede usar la tarjeta ahora (si no, el motivo). True si lanzó una pasada."""
        if not self.abierta or self.ocupada or self.apagada:
            return False
        ahora = time.time()
        if ahora - self.t_ult < float(cfg.get('vista_previa_cada_s', 0.8)):
            return False
        if largo < float(cfg.get('vista_previa_min_s', 0.6)):
            return False
        # solo mientras sigues hablando: una pasada que empieza con poco silencio termina antes de que la frase se dé
        # por terminada (así la transcripción final nunca hace fila detrás de ella)
        sil_max = float(cfg.get('vista_previa_silencio_max_s', 0.25))
        if silencio > sil_max:
            return False
        if self.dur_media is not None and silencio + self.dur_media > max(0.0, limite_s - 0.15):
            return False
        if permitido is not None:
            try:
                if permitido():
                    return False
            except Exception:
                return False
        try:
            lista = list(bloques())
        except Exception:
            return False
        if not lista:
            return False
        # frase larga (dictado): solo los últimos `vista_previa_max_audio_s` (Whisper cuesta casi lo mismo, el texto
        # queda acotado); el globo muestra "…" adelante
        max_n = int(float(cfg.get('vista_previa_max_audio_s', 12)) * RATE)
        cortado = False
        total = sum(len(b) for b in lista)
        while total > max_n and len(lista) > 1:
            total -= len(lista[0])
            lista.pop(0)
            cortado = True
        with self.lock:
            if not self.abierta or self.ocupada:
                return False
            self.ocupada, self.t_ult = True, ahora
            gen = self.gen
        threading.Thread(target=self._pasada, args=(gen, lista, cortado, transcribir, limpiar, cfg),
                         daemon=True, name='vista_previa').start()
        return True

    def _pasada(self, gen, lista, cortado, transcribir, limpiar, cfg):
        t0 = time.time()
        texto = ''
        try:
            audio = np.concatenate(lista).astype(np.float32) / 32768.0
            texto = limpiar(transcribir(audio)) or ''
        except Exception as e:
            self.log('Vista previa: %s' % str(e)[:120], 'a')
        fin = time.time()
        d = fin - t0
        aviso = ''
        with self.lock:
            self.ocupada = False
            s = self.stats
            s['pasadas'] += 1
            s['seg'] += d
            s['max'] = max(s['max'], d)
            self.dur_media = d if self.dur_media is None else 0.7 * self.dur_media + 0.3 * d
            if self.t_choque:                       # la transcripción final esperó a esta pasada
                espera = fin - self.t_choque
                self.t_choque = 0.0
                s['espera_final'] += espera
                if espera > float(cfg.get('vista_previa_espera_max_s', 0.1)):
                    self.choques += 1
                    if self.choques >= int(cfg.get('vista_previa_choques_max', 3)):
                        aviso = 'la frase final esperó %.2f s a una pasada (%d veces)' % (espera, self.choques)
            if d > float(cfg.get('vista_previa_lenta_s', 0.5)):
                self.lentas += 1
                if self.lentas >= int(cfg.get('vista_previa_lentas_max', 3)) and not aviso:
                    aviso = '%d pasadas lentas seguidas (la última %.2f s)' % (self.lentas, d)
            else:
                self.lentas = 0
            if aviso and not self.apagada:
                self.apagada = aviso
            if gen == self.gen and self.abierta and texto:
                self.texto = ('…' + texto.lstrip('.… ')) if cortado else texto
                self.t_texto = time.time()
        if aviso:
            self._leer_volver(cfg)
            cuando = ('por %.0f min' % (self.volver_s / 60.0)) if self.volver_s > 0 else 'hasta reiniciar Claudia'
            self.log('Vista previa: me apago sola %s (%s)' % (cuando, aviso), 'a')

    def antes_de_final(self):
        """La transcripción final (o la revisión de fin de frase) va a empezar: si hay una pasada corriendo, se anota
 para medir cuánto la hizo esperar (si pasa seguido, la vista previa se apaga sola)."""
        if self.ocupada:
            with self.lock:
                if self.ocupada and not self.t_choque:
                    self.t_choque = time.time()
                    self.stats['choques'] += 1

    def resumen(self):
        s = dict(self.stats)
        s['media'] = (s['seg'] / s['pasadas']) if s['pasadas'] else 0.0
        return s
