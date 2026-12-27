"""Japonés en el historial (16-11, pedido del usuario: "deja que los kanji y las enseñanzas japonesas queden en el
historial").

Arma el TEXTO QUE SE VE en el recuadro de historial (historial_chat.py) y en la app del celular para lo que Claude
enseña de japonés: kanji del día, palabra del día, frases de ejemplo, keigo, "¿qué dice esto?", frases del anime y lo
que dice en japonés. La voz no cambia: Claude sigue diciendo sus trozos (japonés con su voz japonesa + español).

Formato: varias líneas, una cosa por línea, viñeta "• " (como listas_texto.py). Ejemplo del kanji:
 Kanji del día: 参 (mairu)
 • Significado: ir, venir, visitar
 • Lectura kun: まいる (mairu) (21-11: sin la lectura on/china, pedido del usuario)
 • Trazos: 8
 • Ejemplo: 参加 (sanka)

claudia.registrar_mostrado(hablados, mostrado) une los trozos hablados con este texto: el historial y el celular
reciben UNA entrada con todo (no un trozo suelto por frase). Sin dependencias de claudia.py
(pruebas\\prueba_japones_historial.py)."""
import re

VINETA = '• '
_RE_JA = re.compile(r'[぀-ヿ㐀-鿿ｦ-ﾟ]')
_MARCAS = re.compile(r'\[\s*(?:PIENS[AO]|PENSAMIENTO|RECORDAR|ACCI[OÓ]N|CONFIRMAR)\b[^\]]*\]?', re.I)


def tiene_japones(t):
    return bool(_RE_JA.search(str(t or '')))


def romaji(ja):
    """Romaji (lectura_ja/pykakasi); '' si no hay japonés o falla."""
    if not tiene_japones(ja):
        return ''
    try:
        import lectura_ja
        return re.sub(r'\s+', ' ', lectura_ja.romaji(ja) or '').strip()
    except Exception:
        return ''


def _limpio(t):
    t = _MARCAS.sub(' ', str(t or ''))
    t = t.replace('｜', ' ').replace('\r', '')
    return re.sub(r'[ \t]+', ' ', t).strip()


def _sin_punto(t):
    return re.sub(r'[\s.;,:]+$', '', _limpio(t))


def _lineas(lineas):
    out = []
    for x in lineas:
        x = _limpio(x)
        if x and x not in out:
            out.append(x)
    return '\n'.join(out)


def de_kanji(i, palabra=('', ''), titulo='Kanji'):
    """Kanji (dict de kanji_dia.info) -> texto del historial."""
    if not i or not i.get('k'):
        return ''
    ro_cab = (i.get('ro_kun') or '').split(', ')[0]       # 21-11: nunca la lectura on (china)
    lineas = ['%s: %s%s' % (titulo, i['k'], (' (%s)' % ro_cab) if ro_cab else '')]
    sig = i.get('es') or (('(en inglés) ' + i['en']) if i.get('en') else '')
    if sig:
        lineas.append(VINETA + 'Significado: ' + sig)
    if i.get('kun'):
        lineas.append(VINETA + 'Lectura kun: %s%s' % (i['kun'], (' (%s)' % i['ro_kun']) if i.get('ro_kun') else ''))
    if i.get('trazos'):
        lineas.append(VINETA + 'Trazos: %d' % len(i['trazos']))
    if palabra and palabra[0]:
        lineas.append(VINETA + 'Ejemplo: %s%s' % (palabra[0], (' (%s)' % palabra[1]) if len(palabra) > 1 and palabra[1] else ''))
    return _lineas(lineas)


def de_palabra(p, titulo='Palabra japonesa del día'):
    """Palabra (dict de palabra_dia.banco) -> texto del historial."""
    if not p or not p.get('kana'):
        return ''
    lineas = ['%s: %s%s' % (titulo, p['kana'], (' (%s)' % p['romaji']) if p.get('romaji') else '')]
    if p.get('es'):
        lineas.append(VINETA + 'Significado: ' + _sin_punto(p['es']))
    if p.get('ej_ja'):
        lineas.append(VINETA + 'Ejemplo: %s%s' % (p['ej_ja'], (' (%s)' % p['ej_romaji']) if p.get('ej_romaji') else ''))
    if p.get('ej_es'):
        lineas.append(VINETA + 'En español: ' + _sin_punto(p['ej_es']))
    if p.get('cat') == 'formal':
        lineas.append(VINETA + 'Lenguaje formal (keigo)')
    return _lineas(lineas)


_SALTAR = re.compile(r'^(?:o sea|o sea,)\s*:', re.I)


def de_trozos(trozos, titulo=''):
    """Trozos [(español, japonés para la voz)] (keigo, ejemplos, frases del anime, kanji de una palabra...) -> texto
 del historial: el 1.er trozo sin japonés es el encabezado; cada trozo con japonés es una línea "• japonés
 (romaji): español" (si el español ya trae el japonés, va tal cual); "O sea: ..." repite la traducción y se salta."""
    lineas = [titulo] if titulo else []
    for es, ja in trozos or []:
        es, ja = _limpio(es), _limpio(ja)
        if not es and not ja:
            continue
        if ja:
            if tiene_japones(es):
                lineas.append(VINETA + es)
            else:
                ro = romaji(ja)
                sig = es.strip('«»').strip()
                if ro and sig and re.sub(r'\W', '', ro.lower()) == re.sub(r'\W', '', sig.lower()):
                    sig = ''
                lineas.append(VINETA + ja + ((' (%s)' % ro) if ro else '') + ((': ' + sig) if sig else ''))
        elif _SALTAR.match(es) and len(lineas) > 1:
            continue
        elif not lineas:
            lineas.append(es)
        else:
            lineas.append(VINETA + es if not es.startswith(VINETA) else es)
    return _lineas(lineas)


def de_ja_dicho(ja, es):
    """Una frase que Claude dijo en japonés: japonés, romaji y español, cada uno en su línea."""
    ja, es = _limpio(ja), _limpio(es)
    if not tiene_japones(ja):
        return es
    ro = romaji(ja)
    lineas = [ja]
    if ro:
        lineas.append('(%s)' % ro)
    if es and es != ja:
        lineas.append(es)
    return _lineas(lineas)


def de_que_dice(ja, trad='', titulo='¿Qué dice esto?'):
    """Lo leído de un recorte (que_dice.py) -> texto del historial."""
    ja = _limpio(ja)
    if not ja:
        return ''
    ro = romaji(ja)
    lineas = [titulo, ja]
    if ro:
        lineas.append('(%s)' % ro)
    if trad:
        lineas.append(VINETA + 'En español: ' + _sin_punto(trad))
    return _lineas(lineas)


def de_significa(pal, sig):
    """"¿qué significa X?" (que_dice.py) -> 'X (romaji)\\n• Significa: ...'."""
    pal = _limpio(pal)
    if not pal or not sig:
        return ''
    ro = romaji(pal)
    return _lineas(['%s%s' % (pal, (' (%s)' % ro) if ro else ''), VINETA + 'Significa: ' + _sin_punto(sig)])
