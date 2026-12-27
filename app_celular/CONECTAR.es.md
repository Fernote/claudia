# Cómo conectar Claudia (celular) con el PC

Claudia es la app del celular. Se conecta al asistente del PC por la red local o por
Tailscale, usando el mismo código de emparejamiento. Todo va firmado (HMAC) por la app.

Puertos que usa el PC:
- **5060** → conexión principal (charla, consolas, control remoto, archivos).
- **5061** → "despertador" (el botón **Encender a Claudia** cuando el PC está dormido).

> English version: [CONECTAR.md](CONECTAR.md).

---

## 1. Misma red (Wi-Fi de la casa)

1. El celular y el PC deben estar en la **misma red Wi-Fi**.
2. En el PC, pídele: **"Claudia, conecta mi celular"**.
3. El PC te muestra una **dirección** (por ejemplo `192.168.1.10:5060`) y un **código de 6 números**.
4. En el celular, abre la app → escribe la **dirección** y el **código** → toca **Conectar**.

> Si no aparece la dirección, revisa que el firewall del PC permita el puerto 5060 en la red local.

---

## 2. Tailscale (fuera de la casa)

Sirve para conectarte cuando NO estás en la misma red.

1. Instala **Tailscale** en el PC y en el celular, e inicia sesión con la **misma cuenta**.
2. En el PC, mira su **IP de Tailscale** (empieza con `100.`, por ejemplo `100.64.0.5:5060`).
3. En el celular: **"Claudia, conecta mi celular"** en el PC y usa esa dirección `100.x.x.x:5060`
   con el código de 6 números.
4. En **Ajustes → VPN (Tailscale)** puedes dejar que la app maneje la VPN sola:
   - En la casa la apaga (para que el banco y todo funcione normal).
   - Fuera de la casa la prende para hablar con el PC.

---

## 3. Emparejar

- El emparejamiento es el mismo en las dos redes: **dirección del PC + código de 6 números**.
- Puedes tener **varias direcciones** guardadas (Ajustes → Conexión): se prueban en orden,
  primero la de la casa y después la de Tailscale.
- Para olvidar el PC: **Ajustes → Desconectar este celular**. Tendrás que volver a emparejar con un código.

---

## 4. Consolas remotas (Claude Code en el PC)

1. En el PC, dentro de **Claude Code**, escribe **`/remote-control`** para compartir la sesión.
2. En el celular: **Más → Consolas**. Verás las consolas de Claude Code abiertas en el PC.
3. Toca una consola para **leerla y escribirle**. Para entrar puede pedirte **huella o PIN**.
4. También puedes **abrir una consola nueva** en el PC desde la misma pantalla (botón **Abrir consola**).

---

## 5. Control remoto (touchpad)

1. En el celular: **Más → Touchpad**.
2. Confirma con tu **huella** (o PIN).
3. Usa el celular como **mouse y teclado** del PC. Se cierra solo tras unos minutos sin uso.

---

## 6. Compilar e instalar

- **compilar.bat** → crea `salida\Claudia.apk`. La **primera vez** genera tu **firma propia**
  (`firma\claudia.jks` + `firma\clave.txt`) para el que compila.
- Las rutas del SDK se toman de **variables de entorno**: `JAVA_HOME`, `ANDROID_HOME` (o
  `ANDROID_SDK_ROOT`) y, si quieres fijarlas, `ANDROID_BUILD_TOOLS` y `ANDROID_PLATFORM`.
  Si no están definidas, se usan valores por defecto.
- **instalar.bat** → instala y abre la app en el celular conectado por USB.
