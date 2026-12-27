# 26-11: parte los "Claude" reales NUEVOS (desde el 13-11, archivos _ww) en: reserva (los más recientes, nunca se
# entrenan), dev (al azar entre el resto, para elegir ajustes) y entrenamiento. Escribe datos\v5_reserva.json,
# datos\v5_dev.json y datos\v5_excluir_dev.json (reserva + dev, para los entrenamientos de prueba).
import os, json, random
AQUI = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(AQUI, 'datos')
marcas = json.load(open(os.path.join(D, 'reales.json'), encoding='utf-8'))
nuevos = [r for r in marcas if r['archivo'] >= '20261113_0250' and os.path.exists(os.path.join(D, 'voz_real', r['archivo']))]
es_miku = lambda r: any(p[0].lower().strip('¡¿,.!? ').startswith('mik') for p in r['palabras'])
import datetime as dt
hora = lambda a: dt.datetime.strptime(a[:15], '%Y%m%d_%H%M%S')
ww = [r['archivo'] for r in nuevos if '_ww' in r['archivo']]
# voz_usuario guarda a veces la MISMA frase (sin _ww, unos ms después): gemela de un _ww -> va con su _ww
gemela = {r['archivo']: w for r in nuevos if '_ww' not in r['archivo']
          for w in ww if abs((hora(r['archivo']) - hora(w)).total_seconds()) <= 3}
pos = sorted(r['archivo'] for r in nuevos if es_miku(r) and '_ww' in r['archivo'])
otros = sorted(r['archivo'] for r in nuevos if not es_miku(r) and r['archivo'] not in gemela and '_ww' not in r['archivo'])
n_res = round(len(pos) * 0.3)
reserva = pos[-n_res:]                       # los más recientes: lo más parecido a cómo se usará
resto = pos[:-n_res]
random.seed(26)
dev = sorted(random.sample(resto, round(len(resto) * 0.2)))
# frases nuevas sin "Claude" (voz_usuario): la mitad más reciente también se reserva para medir falsas
otros_res = otros[len(otros) // 2:]
gem = lambda lista: [g for g, w in gemela.items() if w in lista]
json.dump(reserva + otros_res, open(os.path.join(D, 'v5_reserva.json'), 'w'), indent=0)
json.dump(reserva + otros_res + gem(reserva), open(os.path.join(D, 'v5_excluir.json'), 'w'), indent=0)
json.dump(dev, open(os.path.join(D, 'v5_dev.json'), 'w'), indent=0)
json.dump(reserva + otros_res + dev + gem(reserva + dev), open(os.path.join(D, 'v5_excluir_dev.json'), 'w'), indent=0)
print('gemelas sin _ww apartadas con su _ww:', len(gemela))
print('nuevos marcados %d: con "Claude" %d (sin "Claude" %d)' % (len(nuevos), len(pos), len(otros)))
print('reserva %d (desde %s) + %d frases sin nombre; dev %d; entrenan %d' % (len(reserva), reserva[0][:15] if reserva else '-',
      len(otros_res), len(dev), len(resto) - len(dev)))
print('_ww sin "Claude" según Whisper small:', [a for a in otros if '_ww' in a][:30])
