"""Tono de las PREGUNTAS de Claude al mandar mensajes y comprar (02-12, decisión del usuario: con el tono de la
personalidad o del personaje actual). Solo cambia cómo pregunta Claude ("¿Lo envío?", "¿Lo compro?"); el mensaje que se
manda y los datos de la compra NUNCA cambian. Todas las preguntas siguen siendo un sí/no claro.
Lo usan mensaje_voz.py, compra_voz.py, discord_claude.py y el WhatsApp de claudia.py. Prueba: prueba_mensaje_voz.py.
"""

BASE = {'enviar': '¿Lo envío?', 'comprar': '¿Lo compro?', 'carro': '¿Lo agrego al carro?', 'dejar': '¿Lo dejo listo?'}

# clave = personaje (si no es Claude) o la personalidad de Claude
TONOS = {
    'normal': {},
    'tsundere': {'enviar': '¿Lo envío? N-no es que me importe lo que le escribas...',
                 'comprar': '¿Lo compro? N-no es que quiera ir de compras contigo...',
                 'carro': '¿Lo agrego al carro? ¡N-no lo hago por ti, ¿eh?!',
                 'dejar': '¿Lo dejo listo? Hmph, solo porque me lo pides.'},
    'yandere': {'enviar': '¿Lo envío? Espero que no sea alguien más importante que yo...',
                'comprar': '¿Lo compro? Todo lo que quieras, mientras sea yo quien te lo consiga...',
                'carro': '¿Lo agrego al carro? Yo te cuido hasta el último peso...',
                'dejar': '¿Lo dejo listo? Pero después me cuentas a quién le escribes...'},
    'mayordoma': {'enviar': '¿Desea que lo envíe?', 'comprar': '¿Desea que lo compre?',
                  'carro': '¿Desea que lo agregue al carro?', 'dejar': '¿Desea que se lo deje listo?'},
    'kuudere': {'enviar': '¿Envío?', 'comprar': '¿Compro?', 'carro': '¿Al carro?', 'dejar': '¿Lo dejo?'},
    'genki': {'enviar': '¿Lo mando? ¡Dime que sí!', 'comprar': '¿Lo compro? ¡Qué emoción!',
              'carro': '¿Lo agrego al carro? ¡Dime que sí!', 'dejar': '¿Lo dejo listo? ¡Vamos!'},
    'sensei': {'enviar': '¿Lo envío? Revisa bien la ortografía.', 'comprar': '¿Lo compro? Compara antes de decidir.',
               'carro': '¿Lo agrego al carro? Revisa bien el precio.', 'dejar': '¿Lo dejo listo? Repásalo antes.'},
    'brujita': {'enviar': '¿Lo envío con mi magia?', 'comprar': '¿Lo compro con un hechizo?',
                'carro': '¿Lo agrego al carro con mi magia?', 'dejar': '¿Lo dejo listo con un hechizo?'},
    # personajes
    'claude': {'enviar': '¿Lo envío? ¡Ya!', 'comprar': '¿Lo compro?', 'carro': '¿Lo agrego al carro?',
                'dejar': '¿Lo dejo listo?'},
}


def clave(personaje='claude', personalidad='normal'):
    pj = str(personaje or 'claude').lower()
    if pj != 'claude' and pj in TONOS:
        return pj
    p = str(personalidad or 'normal').lower()
    return p if p in TONOS else 'normal'


def pregunta(tipo, personaje='claude', personalidad='normal', con_tono=True):
    """La pregunta de `tipo` ('enviar' | 'comprar' | 'carro' | 'dejar') con el tono actual (o neutra)."""
    base = BASE.get(tipo, BASE['enviar'])
    if not con_tono:
        return base
    return TONOS.get(clave(personaje, personalidad), {}).get(tipo, base)
