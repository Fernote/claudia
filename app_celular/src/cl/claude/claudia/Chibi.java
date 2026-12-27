package cl.claude.claudia;

import android.content.Context;
import android.util.Log;

import org.json.JSONArray;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Set;

/**
 * Imágenes de Claudia chibi. Primero las que vienen dentro de la app (assets/chibi, WebP); si falta alguna,
 * la pide al PC (/chibi/img) y la guarda en una caché propia de máx. 20 MB (borra lo más viejo).
 */
final class Chibi {
    private static final long MAX_CACHE = 20L * 1024 * 1024;
    private static Set<String> incluidas;

    private Chibi() {}

    static final class Imagen {
        final byte[] datos;
        final String tipo;
        Imagen(byte[] d, String t) { datos = d; tipo = t; }
    }

    private static synchronized Set<String> incluidas(Context c) {
        if (incluidas != null) return incluidas;
        incluidas = new HashSet<>();
        try (InputStream in = c.getAssets().open("chibi/indice.json")) {
            JSONArray a = new JSONArray(new String(Cliente.leerTodo(in), StandardCharsets.UTF_8));
            for (int i = 0; i < a.length(); i++) incluidas.add(sinExtension(a.getString(i)).toLowerCase());
        } catch (Exception e) {
            Log.w(Conexion.TAG, "Sin índice de imágenes: " + e);
        }
        return incluidas;
    }

    static String indiceJson(Context c) {
        try (InputStream in = c.getAssets().open("chibi/indice.json")) {
            return new String(Cliente.leerTodo(in), StandardCharsets.UTF_8);
        } catch (Exception e) { return "[]"; }
    }

    private static String sinExtension(String n) {
        String b = n.replace('\\', '/');
        while (b.startsWith("/")) b = b.substring(1);
        int p = b.lastIndexOf('.');
        int s = b.lastIndexOf('/');
        return p > s ? b.substring(0, p) : b;
    }

    static Imagen obtener(Context c, String nombre, int w) {
        if (nombre == null || nombre.contains("..")) return null;
        String base = sinExtension(nombre);
        if (incluidas(c).contains(base.toLowerCase())) {
            try (InputStream in = c.getAssets().open("chibi/" + base + ".webp")) {
                return new Imagen(Cliente.leerTodo(in), "image/webp");
            } catch (Exception ignored) {
                // nombre con otras mayúsculas: se pide al PC
            }
        }
        File dir = new File(c.getFilesDir(), "chibi");
        dir.mkdirs();
        File f = new File(dir, hash(nombre + "|" + w));
        if (f.exists()) {
            f.setLastModified(System.currentTimeMillis());
            try (FileInputStream in = new FileInputStream(f)) {
                byte[] d = Cliente.leerTodo(in);
                return new Imagen(d, tipoDe(d));
            } catch (Exception ignored) {}
        }
        if (!Almacen.emparejado(c)) return null;
        try {
            Cliente.Respuesta r = Cliente.pedir(c, "GET", "/chibi/img/" + Cliente.rutaCodificada(nombre) + "?w=" + w,
                    null, null, 15000);
            if (r.codigo != 200 || r.cuerpo.length == 0) return null;
            File tmp = new File(dir, f.getName() + ".tmp");
            try (FileOutputStream out = new FileOutputStream(tmp)) { out.write(r.cuerpo); }
            tmp.renameTo(f);
            recortar(dir);
            return new Imagen(r.cuerpo, tipoDe(r.cuerpo));
        } catch (Exception e) {
            return null;
        }
    }

    private static String tipoDe(byte[] d) {
        if (d.length > 12 && d[0] == 'R' && d[1] == 'I' && d[8] == 'W' && d[9] == 'E') return "image/webp";
        if (d.length > 3 && d[0] == (byte) 0xFF && d[1] == (byte) 0xD8) return "image/jpeg";
        return "image/png";
    }

    private static synchronized void recortar(File dir) {
        File[] fs = dir.listFiles();
        if (fs == null) return;
        long total = 0;
        for (File f : fs) total += f.length();
        if (total <= MAX_CACHE) return;
        Arrays.sort(fs, (a, b) -> Long.compare(a.lastModified(), b.lastModified()));
        for (File f : fs) {
            if (total <= MAX_CACHE * 8 / 10) break;
            total -= f.length();
            f.delete();
        }
    }

    static long tamanoCache(Context c) {
        File[] fs = new File(c.getFilesDir(), "chibi").listFiles();
        long t = 0;
        if (fs != null) for (File f : fs) t += f.length();
        return t;
    }

    static long borrarCache(Context c) {
        long t = 0;
        File[] fs = new File(c.getFilesDir(), "chibi").listFiles();
        if (fs != null) for (File f : fs) { t += f.length(); f.delete(); }
        return t;
    }

    private static String hash(String s) {
        try {
            return Cliente.hex(MessageDigest.getInstance("SHA-256").digest(s.getBytes(StandardCharsets.UTF_8))).substring(0, 32);
        } catch (Exception e) { return Integer.toHexString(s.hashCode()); }
    }
}
