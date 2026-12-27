"""Dieta con Claude: cálculo de calorías (03-12; plan informes\\Ideas y planes\\dieta_claude_plan_20261203.md).

Funciones PURAS (sin archivos, sin reloj, sin red): las usa dieta.py y las prueba pruebas\\prueba_dieta.py.
 - Mifflin-St Jeor: hombre 10*kg + 6,25*cm - 5*edad + 5; mujer ... - 161.
 - Gasto del día = basal x factor de actividad.
 - Meta = gasto - déficit (500 kcal por defecto), NUNCA bajo el mínimo seguro (1.500 hombre / 1.200 mujer) ni bajo
 el 90 % del basal. Si el déficit queda más chico (gasto cerca del mínimo) se dice tal cual ('minimo').
 - Bajada estimada = déficit diario x 7 / 7.700 kcal por kilo (aprox. 0,45 kg/semana con 500), tope 0,75.
Todo es APROXIMADO: no reemplaza a un nutricionista ni a un médico (dieta.py lo dice).
"""

KCAL_POR_KG = 7700.0

ACTIVIDAD = {                    # factor de actividad (gasto = basal x factor)
    'sedentario': 1.2,           # oficina, casi sin ejercicio
    'ligera': 1.375,             # camina o ejercicio 1-3 días por semana
    'moderada': 1.55,            # ejercicio 3-5 días
    'alta': 1.725,               # ejercicio fuerte 6-7 días
}
CAMPOS = ('sexo', 'edad', 'altura_cm', 'peso_kg', 'actividad', 'meta_kg')


def conf(cfg, k, d):
    try:
        v = cfg.get(k, d) if cfg is not None else d
        return d if v is None else v
    except Exception:
        return d


def falta(perfil):
    """Lista de campos que faltan o no son válidos (vacía = perfil completo)."""
    p = perfil or {}
    malos = []
    if p.get('sexo') not in ('h', 'm'):
        malos.append('sexo')
    for k, lo, hi in (('edad', 14, 100), ('altura_cm', 120, 230), ('peso_kg', 35, 300), ('meta_kg', 35, 300)):
        try:
            v = float(p.get(k))
            if not (lo <= v <= hi):
                raise ValueError
        except Exception:
            malos.append(k)
    if p.get('actividad') not in ACTIVIDAD:
        malos.append('actividad')
    return malos


def basal(sexo, edad, altura_cm, peso_kg):
    b = 10.0 * float(peso_kg) + 6.25 * float(altura_cm) - 5.0 * float(edad)
    return b + 5.0 if sexo == 'h' else b - 161.0


def gasto(perfil):
    return basal(perfil['sexo'], perfil['edad'], perfil['altura_cm'], perfil['peso_kg']) * \
        ACTIVIDAD.get(perfil.get('actividad'), 1.2)


def minimo(perfil, cfg=None):
    if perfil.get('sexo') == 'm':
        return float(conf(cfg, 'dieta_minimo_kcal_m', 1200))
    return float(conf(cfg, 'dieta_minimo_kcal_h', 1500))


def calcular(perfil, cfg=None):
    """-> dict con basal, gasto, meta (kcal/día), deficit, semana (kcal), bajada_kg_sem, semanas (estimado hasta la
 meta, o None), macros (g/día) y avisos. None si el perfil está incompleto (nunca inventa datos)."""
    if falta(perfil):
        return None
    b = basal(perfil['sexo'], perfil['edad'], perfil['altura_cm'], perfil['peso_kg'])
    g = b * ACTIVIDAD[perfil['actividad']]
    deficit = float(conf(cfg, 'dieta_deficit_kcal', 500))
    deficit = max(0.0, min(deficit, 1000.0))
    piso = max(minimo(perfil, cfg), b * 0.9)      # nunca bajo el mínimo ni muy por debajo del basal
    avisos = []
    peso, meta_kg = float(perfil['peso_kg']), float(perfil['meta_kg'])
    if meta_kg >= peso:                       # mantener (o subir): sin déficit
        deficit = 0.0
        avisos.append('mantener')
    meta = g - deficit
    if meta < piso:
        meta = piso
        avisos.append('minimo')
    deficit_real = max(0.0, g - meta)
    tope = float(conf(cfg, 'dieta_bajada_max_kg_sem', 0.75))
    bajada = min(deficit_real * 7.0 / KCAL_POR_KG, tope)
    semanas = None
    if bajada > 0.01 and peso > meta_kg:
        semanas = int(round((peso - meta_kg) / bajada + 0.4999))
    prot = round(1.6 * peso)
    grasa = round(meta * 0.28 / 9.0)
    carb = max(0, round((meta - prot * 4 - grasa * 9) / 4.0))
    return {'basal': round(b), 'gasto': round(g), 'meta': int(round(meta / 10.0) * 10), 'deficit': round(deficit_real),
            'semana': int(round(meta / 10.0) * 10) * 7, 'bajada_kg_sem': round(bajada, 2), 'semanas': semanas,
            'macros': {'proteina_g': prot, 'grasa_g': grasa, 'carbos_g': carb}, 'avisos': avisos}


def numero(n, dec=1):
    """82.4 -> "82,4"; 2000 -> "2.000" (como se dice en Chile)."""
    try:
        f = float(n)
    except Exception:
        return str(n)
    if abs(f - round(f)) < 1e-9 or dec == 0:
        return '{:,}'.format(int(round(f))).replace(',', '.')
    return ('%.*f' % (dec, f)).replace('.', ',')
