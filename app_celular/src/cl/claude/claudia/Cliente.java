package cl.claude.claudia;

import android.content.Context;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.List;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

/** Pedidos HTTP al PC, firmados con HMAC-SHA256 (contrato: X-Claude-Id/T/N/Firma). */
final class Cliente {
    private static final SecureRandom AZAR = new SecureRandom();
    /** Dirección que respondió la última vez (para mostrar si es casa o Tailscale). */
    static volatile String direccionActual = "";

    private Cliente() {}

    static final class Respuesta {
        final int codigo;
        final byte[] cuerpo;
        final String tipo;
        /** Nonce (X-Claude-N) que se mandó en el pedido ("" sin firma): para revisar la "prueba" de /hola. */
        String nonce = "";
        Respuesta(int codigo, byte[] cuerpo, String tipo) { this.codigo = codigo; this.cuerpo = cuerpo; this.tipo = tipo; }
        String texto() { return new String(cuerpo, StandardCharsets.UTF_8); }
        JSONObject json() {
            try { return new JSONObject(texto()); } catch (Exception e) { return new JSONObject(); }
        }
        String error() {
            String e = json().optString("error", "");
            if (!e.isEmpty()) return e;
            if (codigo == 401) return "The PC doesn't recognize this phone. Reconnect it (Settings).";
            if (codigo == 404) return "The PC doesn't have that.";
            return "The PC responded with an error (" + codigo + ").";
        }
    }

    /** Pedido firmado. Prueba primero la dirección que funcionó la última vez y luego las demás, en orden. */
    static Respuesta pedir(Context c, String metodo, String ruta, byte[] cuerpo, String tipo, int lecturaMs) throws IOException {
        List<String> dirs = Almacen.direcciones(c);
        if (dirs.isEmpty()) throw new IOException("No saved addresses");
        int pref = Almacen.preferida(c);
        if (pref < 0 || pref >= dirs.size()) pref = 0;
        IOException ultimo = null;
        // 1.35 (02-12): en la casa (el PC contestó por el Wi-Fi) primero la dirección de la casa, aunque la última vez
        // haya respondido la de Tailscale: así el PC ve que estamos en la casa (registrar la huella, teclado y mouse).
        String casa = Vpn.casaConfirmada();
        for (String dir : ControlRemoto.orden(dirs, pref, "", casa)) {
            int i = dirs.indexOf(dir);
            try {
                Respuesta r = una(c, dir, metodo, ruta, cuerpo, tipo, lecturaMs, true);
                if (i != pref) Almacen.ponerPreferida(c, i);
                direccionActual = dir;
                return r;
            } catch (IOException e) {
                ultimo = e;
                if (dir.equals(casa)) Vpn.casaFallo(dir);
            }
        }
        throw ultimo;
    }

    /**
     * 18-12: botón "Encender a Claudia". POST /despertar firmado (misma firma HMAC de siempre) al despertador
     * (mismo host del PC, puerto 5061). Prueba las direcciones guardadas en orden.
     */
    static Respuesta despertar(Context c, int puerto) throws IOException {
        List<String> dirs = Almacen.direcciones(c);
        if (dirs.isEmpty()) throw new IOException("No saved addresses");
        IOException ultimo = null;
        for (String dir : dirs) {
            int p = dir.lastIndexOf(':');
            String host = p > 0 ? dir.substring(0, p) : dir;
            try {
                return una(c, host + ":" + puerto, "POST", "/despertar", new byte[0], null, 4000, true);
            } catch (IOException e) {
                ultimo = e;
            }
        }
        if (ultimo != null) throw ultimo;
        throw new IOException("Can't find Claudia's wake-up server");
    }

    /** /emparejar: la única ruta sin firma. */
    static Respuesta emparejar(Context c, String direccion, String codigo, String nombre) throws IOException {
        JSONObject o = new JSONObject();
        try { o.put("codigo", codigo); o.put("nombre", nombre); } catch (Exception ignored) {}
        return una(c, direccion, "POST", "/emparejar", o.toString().getBytes(StandardCharsets.UTF_8),
                "application/json; charset=utf-8", 15000, false);
    }

    /** GET firmado por una red concreta (el Wi-Fi), sin pasar por la VPN. Para saber si estamos en la casa. */
    static Respuesta porRed(Context c, android.net.Network red, String dir, String ruta, int ms) throws IOException {
        return una(c, red, dir, "GET", ruta, null, null, ms, ms, true);
    }

    private static Respuesta una(Context c, String dir, String metodo, String ruta, byte[] cuerpo, String tipo,
                                 int lecturaMs, boolean firmar) throws IOException {
        return una(c, null, dir, metodo, ruta, cuerpo, tipo, 4000, lecturaMs, firmar);
    }

    private static Respuesta una(Context c, android.net.Network red, String dir, String metodo, String ruta, byte[] cuerpo,
                                 String tipo, int conectarMs, int lecturaMs, boolean firmar) throws IOException {
        URL u = new URL("http://" + dir + ruta);
        HttpURLConnection h = (HttpURLConnection) (red == null ? u.openConnection() : red.openConnection(u));
        try {
            h.setConnectTimeout(conectarMs);
            h.setReadTimeout(lecturaMs);
            h.setRequestMethod(metodo);
            h.setUseCaches(false);
            h.setInstanceFollowRedirects(false);
            byte[] b = cuerpo == null ? new byte[0] : cuerpo;
            String n = "";
            if (firmar) {
                byte[] clave = Almacen.clave(c);
                if (clave == null) throw new IOException("No key");
                String t = String.valueOf(System.currentTimeMillis() / 1000L);
                byte[] nb = new byte[8];
                AZAR.nextBytes(nb);
                n = hex(nb);
                h.setRequestProperty("X-Claude-Id", Almacen.id(c));
                h.setRequestProperty("X-Claude-T", t);
                h.setRequestProperty("X-Claude-N", n);
                h.setRequestProperty("X-Claude-Firma", firma(clave, metodo, ruta, t, n, b));
            }
            if (!"GET".equals(metodo)) {
                h.setDoOutput(true);
                if (tipo != null) h.setRequestProperty("Content-Type", tipo);
                h.setFixedLengthStreamingMode(b.length);
                try (OutputStream os = h.getOutputStream()) { os.write(b); }
            }
            int codigo = h.getResponseCode();
            InputStream in = codigo >= 400 ? h.getErrorStream() : h.getInputStream();
            byte[] datos = in == null ? new byte[0] : leerTodo(in);
            Respuesta r = new Respuesta(codigo, datos, h.getContentType());
            r.nonce = n;
            return r;
        } finally {
            h.disconnect();
        }
    }

    // ---------- 1.38 (09-12): pasar archivos. El cuerpo va por partes (sin cargar el archivo entero en memoria). ----------

    /** Quien entrega el archivo de nuevo en cada intento (se abre una vez por dirección probada). */
    interface Fuente { InputStream abrir() throws IOException; }

    /** POST firmado con el archivo como cuerpo; `hashHex` = SHA-256 del archivo (calculado antes). */
    static Respuesta subir(Context c, String ruta, Fuente f, long tam, String hashHex) throws IOException {
        List<String> dirs = Almacen.direcciones(c);
        if (dirs.isEmpty()) throw new IOException("No saved addresses");
        int pref = Almacen.preferida(c);
        if (pref < 0 || pref >= dirs.size()) pref = 0;
        IOException ultimo = null;
        for (String dir : ControlRemoto.orden(dirs, pref, "", Vpn.casaConfirmada())) {
            HttpURLConnection h = null;
            try {
                h = (HttpURLConnection) new URL("http://" + dir + ruta).openConnection();
                h.setConnectTimeout(4000);
                h.setReadTimeout(120000);
                h.setRequestMethod("POST");
                h.setUseCaches(false);
                h.setInstanceFollowRedirects(false);
                firmarCabeceras(c, h, "POST", ruta, hashHex);
                h.setDoOutput(true);
                h.setRequestProperty("Content-Type", "application/octet-stream");
                h.setFixedLengthStreamingMode(tam);
                try (InputStream in = f.abrir(); OutputStream os = h.getOutputStream()) {
                    byte[] buf = new byte[65536];
                    long total = 0;
                    int n;
                    while ((n = in.read(buf)) > 0) { os.write(buf, 0, n); total += n; }
                    if (total != tam) throw new IOException("The file changed while it was being sent");
                }
                int codigo = h.getResponseCode();
                InputStream in = codigo >= 400 ? h.getErrorStream() : h.getInputStream();
                Respuesta r = new Respuesta(codigo, in == null ? new byte[0] : leerTodo(in), h.getContentType());
                direccionActual = dir;
                return r;
            } catch (IOException e) {
                ultimo = e;
            } finally {
                if (h != null) h.disconnect();
            }
        }
        throw ultimo;
    }

    /** GET firmado que deja la conexión abierta para leer el archivo por partes (el que llama la cierra). */
    static HttpURLConnection abrirBajada(Context c, String ruta) throws IOException {
        List<String> dirs = Almacen.direcciones(c);
        if (dirs.isEmpty()) throw new IOException("No saved addresses");
        int pref = Almacen.preferida(c);
        if (pref < 0 || pref >= dirs.size()) pref = 0;
        IOException ultimo = null;
        for (String dir : ControlRemoto.orden(dirs, pref, "", Vpn.casaConfirmada())) {
            try {
                HttpURLConnection h = (HttpURLConnection) new URL("http://" + dir + ruta).openConnection();
                h.setConnectTimeout(4000);
                h.setReadTimeout(60000);
                h.setRequestMethod("GET");
                h.setUseCaches(false);
                h.setInstanceFollowRedirects(false);
                firmarCabeceras(c, h, "GET", ruta, hex(MessageDigest.getInstance("SHA-256").digest(new byte[0])));
                h.getResponseCode();
                direccionActual = dir;
                return h;
            } catch (IOException e) {
                ultimo = e;
            } catch (Exception e) {
                ultimo = new IOException(e);
            }
        }
        throw ultimo;
    }

    private static void firmarCabeceras(Context c, HttpURLConnection h, String metodo, String ruta, String hashHex) throws IOException {
        byte[] clave = Almacen.clave(c);
        if (clave == null) throw new IOException("No key");
        String t = String.valueOf(System.currentTimeMillis() / 1000L);
        byte[] nb = new byte[8];
        AZAR.nextBytes(nb);
        String n = hex(nb);
        h.setRequestProperty("X-Claude-Id", Almacen.id(c));
        h.setRequestProperty("X-Claude-T", t);
        h.setRequestProperty("X-Claude-N", n);
        h.setRequestProperty("X-Claude-Firma", firmaHash(clave, metodo, ruta, t, n, hashHex));
    }

    static String firmaHash(byte[] clave, String metodo, String ruta, String t, String n, String hashHex) {
        try {
            String msg = metodo + "\n" + ruta + "\n" + t + "\n" + n + "\n" + hashHex;
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(clave, "HmacSHA256"));
            return hex(mac.doFinal(msg.getBytes(StandardCharsets.UTF_8)));
        } catch (Exception e) {
            throw new RuntimeException(e);
        }
    }

    static String firma(byte[] clave, String metodo, String ruta, String t, String n, byte[] cuerpo) {
        try {
            String msg = metodo + "\n" + ruta + "\n" + t + "\n" + n + "\n" + hex(MessageDigest.getInstance("SHA-256").digest(cuerpo));
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(clave, "HmacSHA256"));
            return hex(mac.doFinal(msg.getBytes(StandardCharsets.UTF_8)));
        } catch (Exception e) {
            throw new RuntimeException(e);
        }
    }

    /**
     * Respuesta de /hola del servidor nuevo (01-11): "prueba" = hex(HMAC(clave, "hola\n" N "\n" nombre_pc "\n"
     * direcciones unidas con ",")). true solo si la trae y calza (o sea, la mandó el PC que tiene nuestra clave).
     */
    static boolean pruebaHolaValida(Context c, Respuesta r) {
        try {
            if (r.codigo != 200 || r.nonce.isEmpty()) return false;
            JSONObject o = r.json();
            String p = o.optString("prueba", "");
            org.json.JSONArray a = o.optJSONArray("direcciones");
            byte[] clave = Almacen.clave(c);
            if (p.isEmpty() || a == null || clave == null) return false;
            StringBuilder dirs = new StringBuilder();
            for (int i = 0; i < a.length(); i++) {
                if (i > 0) dirs.append(',');
                dirs.append(a.getString(i));
            }
            String msg = "hola\n" + r.nonce + "\n" + o.optString("nombre_pc", "") + "\n" + dirs;
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(clave, "HmacSHA256"));
            String esperado = hex(mac.doFinal(msg.getBytes(StandardCharsets.UTF_8)));
            return MessageDigest.isEqual(esperado.getBytes(StandardCharsets.UTF_8), p.toLowerCase().getBytes(StandardCharsets.UTF_8));
        } catch (Exception e) {
            return false;
        }
    }

    /** Codifica una ruta por partes ("claude/cantando/01.png"), dejando las "/". */
    static String rutaCodificada(String nombre) {
        StringBuilder sb = new StringBuilder();
        for (String parte : nombre.split("/", -1)) {
            if (sb.length() > 0) sb.append('/');
            try { sb.append(URLEncoder.encode(parte, "UTF-8").replace("+", "%20")); } catch (Exception ignored) {}
        }
        return sb.toString();
    }

    static byte[] leerTodo(InputStream in) throws IOException {
        ByteArrayOutputStream bo = new ByteArrayOutputStream();
        byte[] buf = new byte[16384];
        int n;
        while ((n = in.read(buf)) > 0) bo.write(buf, 0, n);
        in.close();
        return bo.toByteArray();
    }

    static String hex(byte[] b) {
        StringBuilder sb = new StringBuilder(b.length * 2);
        for (byte x : b) sb.append(String.format("%02x", x & 0xff));
        return sb.toString();
    }
}
