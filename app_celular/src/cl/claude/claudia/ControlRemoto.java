package cl.claude.claudia;

import android.util.Base64;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.net.SocketTimeoutException;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * 1.34 (02-12): "Teclado y mouse" = el celular como touchpad y teclado del PC (control_remoto.py en el PC).
 * WebSocket mínimo (RFC 6455, sin librerías) a GET /control/ws, con el saludo firmado como cualquier pedido
 * (X-Claude-Id/T/N/Firma). Por el socket van mensajes JSON cortos (mover, clic, rueda, texto, teclas); la página los
 * agrupa (~60 por segundo como mucho). Es el usuario quien mueve y escribe: el PC solo los aplica.
 * Lo que pasa se avisa a la página con alNativo("control", {evento: abierto|mensaje|cerrado|error, ...}).
 *
 * 1.35 (02-12 noche): ARREGLO del bucle "Conectando…/Conectar con huella". La 1.34 tenía mal escrito el GUID del
 * WebSocket (…C5AB0DC11B87 en vez de …C5AB0DC85B11, RFC 6455 §1.3): el PC aceptaba el saludo, pero la app calculaba
 * otro Sec-WebSocket-Accept, lo rechazaba ("La respuesta no vino del PC.") y la página volvía a conectar enseguida:
 * 164 conexiones en 20 s y 0 movimientos (informes\control_remoto.log). Además: la dirección queda FIJA mientras
 * dura la sesión (la que funcionó; en la casa primero la del Wi-Fi), 40 s sin nada del PC (que manda ping cada
 * 15 s) = conexión muerta, y los movimientos que se juntan en la cola salen en UN solo mensaje.
 */
final class ControlRemoto {
    private static final SecureRandom AZAR = new SecureRandom();
    /** RFC 6455 §1.3 (el de la 1.34 estaba mal escrito y rompía todo). */
    static final String GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11";
    /** Espera de lectura: tras 20 s sin nada se manda un ping; tras 40 s sin nada = conexión muerta (el PC 23 manda
     *  ping cada 15 s y contesta los nuestros). */
    static final int LECTURA_MS = 20_000;
    private static final int MOVER_MAX = 1500;                 // igual que control_remoto.MOVER_MAX del PC
    private static final Pattern MOV = Pattern.compile("^\\{\"m\":\\[(-?\\d{1,6}),(-?\\d{1,6})\\]\\}$");
    private static final ExecutorService escritor = Executors.newSingleThreadExecutor();
    private static final ExecutorService conector = Executors.newCachedThreadPool();   // cada conexión lee en su hilo
    private static volatile Socket sock;
    private static volatile OutputStream salida;
    private static volatile int generacion = 0;
    /** Dirección fija de la sesión (la que funcionó): las reconexiones van primero ahí. "" = ninguna todavía. */
    private static volatile String dirSesion = "";
    private static final Object movLock = new Object();
    private static int movX, movY, movTurno;
    private static boolean movProgramado;

    private ControlRemoto() {}

    static boolean conectado() { return sock != null && salida != null; }

    static String direccion() { return dirSesion; }

    /**
     * Orden en que se prueban las direcciones: 1) la fija de la sesión, 2) la de la casa que contestó por el Wi-Fi
     * (Vpn), 3) la preferida, 4) las demás en su orden. Sin repetir. (También lo usa Cliente.pedir, sin la fija.)
     */
    static List<String> orden(List<String> dirs, int pref, String fija, String casa) {
        List<String> r = new ArrayList<>();
        if (fija != null && !fija.isEmpty() && dirs.contains(fija)) r.add(fija);
        if (casa != null && !casa.isEmpty() && dirs.contains(casa) && !r.contains(casa)) r.add(casa);
        if (pref >= 0 && pref < dirs.size() && !r.contains(dirs.get(pref))) r.add(dirs.get(pref));
        for (String d : dirs) if (!r.contains(d)) r.add(d);
        return r;
    }

    /** Conecta (cierra antes la conexión anterior). Prueba la dirección fija de la sesión y luego las demás. */
    static void conectar(MainActivity a) {
        cerrar();
        final int gen = ++generacion;
        conector.execute(() -> {
            List<String> dirs = Almacen.direcciones(a);
            if (dirs.isEmpty()) { avisar(a, gen, "error", "No PC addresses saved.", -1, ""); return; }
            String casa = Vpn.casaConfirmada();
            for (String dir : orden(dirs, Almacen.preferida(a), dirSesion, casa)) {
                if (gen != generacion) return;
                try {
                    abrir(a, dir, gen);
                    return;
                } catch (Rechazo r) {
                    avisar(a, gen, "error", r.getMessage(), r.codigo, dir);   // el PC respondió: no tiene caso probar otra
                    return;
                } catch (Exception e) {
                    if (dir.equals(casa)) Vpn.casaFallo(dir);
                    if (dir.equals(dirSesion)) dirSesion = "";               // esa ya no sirve (salió de la casa, etc.)
                }
            }
            avisar(a, gen, "error", "Can't find the PC.", -1, "");
        });
    }

    private static final class Rechazo extends IOException {
        final int codigo;
        Rechazo(String m, int codigo) { super(m); this.codigo = codigo; }
    }

    /** Sec-WebSocket-Accept que debe mandar el servidor para esta llave (RFC 6455). */
    static String aceptacion(String llave) throws Exception {
        return Base64.encodeToString(MessageDigest.getInstance("SHA-1")
            .digest((llave + GUID).getBytes(StandardCharsets.US_ASCII)), Base64.NO_WRAP);
    }

    private static void abrir(MainActivity a, String dir, int gen) throws IOException {
        int dos = dir.lastIndexOf(':');
        String host = dos > 0 ? dir.substring(0, dos) : dir;
        int puerto = dos > 0 ? Integer.parseInt(dir.substring(dos + 1)) : 5060;
        Socket s = new Socket();
        s.setTcpNoDelay(true);
        s.setKeepAlive(true);
        s.connect(new InetSocketAddress(host, puerto), 3500);
        s.setSoTimeout(8000);
        try {
            byte[] clave = Almacen.clave(a);
            if (clave == null) throw new Rechazo("This phone isn't connected to the PC.", 401);
            byte[] kb = new byte[16];
            AZAR.nextBytes(kb);
            String llave = Base64.encodeToString(kb, Base64.NO_WRAP);
            String t = String.valueOf(System.currentTimeMillis() / 1000L);
            byte[] nb = new byte[8];
            AZAR.nextBytes(nb);
            String n = Cliente.hex(nb);
            String ruta = "/control/ws";
            String pedido = "GET " + ruta + " HTTP/1.1\r\n"
                + "Host: " + dir + "\r\n"
                + "Upgrade: websocket\r\n"
                + "Connection: Upgrade\r\n"
                + "Sec-WebSocket-Key: " + llave + "\r\n"
                + "Sec-WebSocket-Version: 13\r\n"
                + "X-Claude-Id: " + Almacen.id(a) + "\r\n"
                + "X-Claude-T: " + t + "\r\n"
                + "X-Claude-N: " + n + "\r\n"
                + "X-Claude-Firma: " + Cliente.firma(clave, "GET", ruta, t, n, new byte[0]) + "\r\n\r\n";
            OutputStream os = s.getOutputStream();
            os.write(pedido.getBytes(StandardCharsets.UTF_8));
            os.flush();
            InputStream in = s.getInputStream();
            String cab = leerCabecera(in);
            String[] lineas = cab.split("\r\n");
            int codigo = 0;
            try { codigo = Integer.parseInt(lineas[0].split(" ")[1]); } catch (Exception ignored) {}
            if (codigo != 101) {
                String error = "The PC rejected the connection (" + codigo + ").";
                try {
                    s.setSoTimeout(1500);
                    byte[] buf = new byte[4096];
                    int leido = in.read(buf);
                    if (leido > 0) {
                        String e = new JSONObject(new String(buf, 0, leido, StandardCharsets.UTF_8)).optString("error", "");
                        if (!e.isEmpty()) error = e;
                    }
                } catch (Exception ignored) {}
                if (codigo == 401 && error.startsWith("The PC rejected")) error = "The PC doesn't recognize this phone.";
                throw new Rechazo(error, codigo);
            }
            String esperado = aceptacion(llave);
            boolean aceptado = false;
            for (String l : lineas) {
                int p = l.indexOf(':');
                if (p > 0 && l.substring(0, p).trim().equalsIgnoreCase("Sec-WebSocket-Accept")
                    && l.substring(p + 1).trim().equals(esperado)) aceptado = true;
            }
            if (!aceptado) throw new Rechazo("The reply didn't come from the PC.", 0);
            s.setSoTimeout(LECTURA_MS);
            if (gen != generacion) { s.close(); return; }
            synchronized (movLock) { movX = 0; movY = 0; movTurno++; movProgramado = false; }
            sock = s;
            salida = os;
            dirSesion = dir;
            Cliente.direccionActual = dir;
            avisar(a, gen, "abierto", "", 101, dir);
            leer(a, s, in, gen);
        } catch (Rechazo r) {
            try { s.close(); } catch (Exception ignored) {}
            throw r;
        } catch (Exception e) {
            try { s.close(); } catch (Exception ignored) {}
            if (e instanceof IOException) throw (IOException) e;
            throw new IOException(e);
        }
    }

    private static String leerCabecera(InputStream in) throws IOException {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        int ult = 0;
        while (b.size() < 8192) {
            int c = in.read();
            if (c < 0) throw new IOException("cerrado");
            b.write(c);
            ult = (ult << 8) | c;
            if (ult == 0x0D0A0D0A) break;
        }
        return new String(b.toByteArray(), StandardCharsets.UTF_8);
    }

    /** Lee lo que manda el PC hasta que se cierra (en el hilo del conector). */
    private static void leer(MainActivity a, Socket s, InputStream in, int gen) {
        String motivo = "";
        try {
            int sinNada = 0;
            while (true) {
                int b0;
                try {
                    b0 = in.read();
                } catch (SocketTimeoutException e) {
                    // 20 s sin nada: se le manda un ping al PC (aiohttp contesta pong solo, también el servidor viejo);
                    // si pasan otros 20 s sin nada, la conexión está muerta.
                    if (++sinNada >= 2) throw e;
                    final byte[] vacio = new byte[0];
                    escritor.execute(() -> marco(0x9, vacio));
                    continue;
                }
                sinNada = 0;
                int b1 = b0 < 0 ? -1 : in.read();
                if (b0 < 0 || b1 < 0) break;
                int op = b0 & 0x0F;
                long largo = b1 & 0x7F;
                if (largo == 126) largo = ((long) leer1(in) << 8) | leer1(in);
                else if (largo == 127) { largo = 0; for (int i = 0; i < 8; i++) largo = (largo << 8) | leer1(in); }
                byte[] mascara = null;
                if ((b1 & 0x80) != 0) { mascara = new byte[4]; for (int i = 0; i < 4; i++) mascara[i] = (byte) leer1(in); }
                if (largo > 65536) break;
                byte[] datos = new byte[(int) largo];
                int pos = 0;
                while (pos < datos.length) {
                    int r = in.read(datos, pos, datos.length - pos);
                    if (r < 0) throw new IOException("cerrado");
                    pos += r;
                }
                if (mascara != null) for (int i = 0; i < datos.length; i++) datos[i] ^= mascara[i % 4];
                if (op == 1) {
                    JSONObject o = new JSONObject();
                    o.put("evento", "mensaje");
                    o.put("datos", new String(datos, StandardCharsets.UTF_8));
                    if (gen == generacion) a.nativo("control", o.toString());
                } else if (op == 8) {
                    break;
                } else if (op == 9) {
                    final byte[] p = datos;
                    escritor.execute(() -> marco(0xA, p));
                }
            }
        } catch (SocketTimeoutException e) {
            motivo = "Nothing is arriving from the PC (the network dropped).";
        } catch (Exception e) {
            motivo = "The connection dropped.";
        }
        try { s.close(); } catch (Exception ignored) {}
        if (sock == s) { sock = null; salida = null; }
        avisar(a, gen, "cerrado", motivo, 0, "");
    }

    private static int leer1(InputStream in) throws IOException {
        int c = in.read();
        if (c < 0) throw new IOException("cerrado");
        return c;
    }

    /**
     * Manda un mensaje de texto (JSON) por el socket, en orden y sin trabar la página. Los movimientos solos
     * ({"m":[dx,dy]}) se SUMAN mientras esperan en la cola y salen en un solo mensaje (si la red se pone lenta no se
     * acumula una fila de movimientos viejos); cualquier otro mensaje saca antes lo juntado, para no cambiar el orden.
     */
    static void enviar(String texto) {
        if (texto == null || salida == null) return;
        Matcher mm = MOV.matcher(texto);
        if (mm.matches()) {
            final int turno;
            synchronized (movLock) {
                movX += Integer.parseInt(mm.group(1));
                movY += Integer.parseInt(mm.group(2));
                if (movProgramado) return;
                movProgramado = true;
                turno = movTurno;
            }
            escritor.execute(() -> soltarMovimiento(turno));
            return;
        }
        final byte[] b = texto.getBytes(StandardCharsets.UTF_8);
        if (b.length > 8000) return;
        synchronized (movLock) {
            final byte[] mov = tomarMovimiento();
            movTurno++;                     // la tarea de movimiento que ya estaba en la cola (antes de este mensaje)
            movProgramado = false;          // ya no saca nada: lo que se mueva después sale DESPUÉS de este mensaje
            if (mov != null) escritor.execute(() -> marco(0x1, mov));
            escritor.execute(() -> marco(0x1, b));
        }
    }

    /** Lo juntado como un mensaje (con movLock tomado), o null si no hay nada. */
    private static byte[] tomarMovimiento() {
        if (movX == 0 && movY == 0) return null;
        int x = Math.max(-MOVER_MAX, Math.min(MOVER_MAX, movX));
        int y = Math.max(-MOVER_MAX, Math.min(MOVER_MAX, movY));
        movX = 0;
        movY = 0;
        return ("{\"m\":[" + x + "," + y + "]}").getBytes(StandardCharsets.UTF_8);
    }

    private static void soltarMovimiento(int turno) {
        byte[] b;
        synchronized (movLock) {
            if (turno != movTurno) return;  // otro mensaje ya sacó lo juntado (y el orden manda)
            movProgramado = false;
            b = tomarMovimiento();
        }
        if (b != null) marco(0x1, b);
    }

    private static void marco(int op, byte[] datos) {
        OutputStream os = salida;
        if (os == null) return;
        try {
            ByteArrayOutputStream f = new ByteArrayOutputStream(datos.length + 14);
            f.write(0x80 | op);
            if (datos.length < 126) f.write(0x80 | datos.length);
            else { f.write(0x80 | 126); f.write((datos.length >> 8) & 0xFF); f.write(datos.length & 0xFF); }
            byte[] m = new byte[4];
            AZAR.nextBytes(m);
            f.write(m);
            for (int i = 0; i < datos.length; i++) f.write(datos[i] ^ m[i % 4]);
            os.write(f.toByteArray());
            os.flush();
        } catch (Exception e) {
            Socket s = sock;
            sock = null;
            salida = null;
            try { if (s != null) s.close(); } catch (Exception ignored) {}   // el hilo lector avisa "cerrado"
        }
    }

    /** Cierra la conexión (la sesión del PC sigue hasta "Terminar" o 5 min sin uso; la dirección queda fija). */
    static void cerrar() {
        generacion++;
        final Socket s = sock;
        final OutputStream os = salida;
        sock = null;
        salida = null;
        synchronized (movLock) { movX = 0; movY = 0; movTurno++; movProgramado = false; }
        if (s == null) return;
        escritor.execute(() -> {
            try {
                if (os != null) {
                    byte[] m = new byte[4];
                    AZAR.nextBytes(m);
                    os.write(new byte[]{(byte) 0x88, (byte) 0x80, m[0], m[1], m[2], m[3]});
                    os.flush();
                }
            } catch (Exception ignored) {}
            try { s.close(); } catch (Exception ignored) {}
        });
    }

    /** "Terminar" (o la sesión del PC se acabó): cierra y suelta la dirección fija. */
    static void terminar() {
        dirSesion = "";
        cerrar();
    }

    private static void avisar(MainActivity a, int gen, String evento, String error, int codigo, String dir) {
        if (gen != generacion && !"cerrado".equals(evento)) return;
        try {
            JSONObject o = new JSONObject();
            o.put("evento", evento);
            o.put("error", error == null ? "" : error);
            o.put("codigo", codigo);
            o.put("actual", gen == generacion);
            if (dir != null && !dir.isEmpty()) {
                o.put("dir", dir);
                o.put("red", Almacen.tipoRed(dir));
            }
            a.nativo("control", o.toString());
        } catch (Exception ignored) {}
    }
}
