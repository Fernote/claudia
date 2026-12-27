# How to connect Claudia (phone) to the PC

Claudia is the phone app. It connects to the PC assistant over the local network or over
Tailscale, using the same pairing code. Everything is signed (HMAC) by the app.

Ports used by the PC:
- **5060** → main connection (chat, consoles, remote control, files).
- **5061** → "wake-up" (the **Wake up Claudia** button when the PC is asleep).

> Versión en español: [CONECTAR.es.md](CONECTAR.es.md).

---

## 1. Same network (home Wi-Fi)

1. The phone and the PC must be on the **same Wi-Fi network**.
2. On the PC, say: **"Claudia, conecta mi celular"**.
3. The PC shows an **address** (for example `192.168.1.10:5060`) and a **6-digit code**.
4. On the phone, open the app → type the **address** and the **code** → tap **Connect**.

> If the address does not appear, check that the PC firewall allows port 5060 on the local network.

---

## 2. Tailscale (outside the home)

Use it to connect when you are NOT on the same network.

1. Install **Tailscale** on the PC and on the phone, and sign in with the **same account**.
2. On the PC, check its **Tailscale IP** (starts with `100.`, for example `100.64.0.5:5060`).
3. On the phone: say **"Claudia, conecta mi celular"** on the PC and use that `100.x.x.x:5060`
   address with the 6-digit code.
4. In **Settings → VPN (Tailscale)** you can let the app manage the VPN automatically:
   - At home it turns it off (so banking and everything else works normally).
   - Outside home it turns it on to talk to the PC.

---

## 3. Pairing

- Pairing is the same on both networks: **PC address + 6-digit code**.
- You can keep **several addresses** saved (Settings → Connection): they are tried in order,
  first the home one and then the Tailscale one.
- To forget the PC: **Settings → Disconnect this phone**. You will need to pair again with a code.

---

## 4. Remote consoles (Claude Code on the PC)

1. On the PC, inside **Claude Code**, type **`/remote-control`** to share the session.
2. On the phone: **More → Consoles**. You will see the Claude Code consoles open on the PC.
3. Tap a console to **read it and write to it**. To enter it may ask for your **fingerprint or PIN**.
4. You can also **open a new console** on the PC from the same screen (the **Open console** button).

---

## 5. Remote control (touchpad)

1. On the phone: **More → Touchpad**.
2. Confirm with your **fingerprint** (or PIN).
3. Use the phone as the PC's **mouse and keyboard**. It closes itself after a few minutes without use.

---

## 6. Build and install

- **compilar.bat** → creates `salida\Claudia.apk`. The **first time** it generates your **own signing
  key** (`firma\claudia.jks` + `firma\clave.txt`) for whoever builds it.
- SDK paths are taken from **environment variables**: `JAVA_HOME`, `ANDROID_HOME` (or
  `ANDROID_SDK_ROOT`) and, if you want to pin them, `ANDROID_BUILD_TOOLS` and `ANDROID_PLATFORM`.
  If they are not set, default values are used.
- **instalar.bat** → installs and opens the app on the phone connected by USB.
