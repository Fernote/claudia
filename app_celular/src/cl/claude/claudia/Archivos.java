package cl.claude.claudia;

import android.content.ClipData;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Intent;
import android.database.Cursor;
import android.net.Uri;
import android.os.Environment;
import android.provider.MediaStore;
import android.provider.OpenableColumns;

import org.json.JSONObject;

import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URLEncoder;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * 1.38 (09-12): pasar archivos entre el celular y el PC, SIN permisos de almacenamiento.
 * - Mandar al PC: selector de Android (ACTION_OPEN_DOCUMENT, varios a la vez); cada archivo se lee por partes y se sube
 *   firmado a POST /archivos/subir?nombre=... El PC lo guarda en Descargas\Del celular.
 * - Bajar del PC: GET /archivos/bajar?nombre=... a la carpeta Descargas del teléfono con MediaStore (la app solo crea
 *   sus propios archivos; no lee los demás). La página recibe el avance por window.alNativo("archivos", {...}).
 */
final class Archivos {
    static final int PEDIDO_ELEGIR = 41;
    private static final ExecutorService HILO = Executors.newSingleThreadExecutor();   // de a uno, en orden
    static volatile long maxBytes = 200L * 1024 * 1024;

    private Archivos() {}

    static void elegir(MainActivity a) {
        Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        i.addCategory(Intent.CATEGORY_OPENABLE);
        i.setType("*/*");
        i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
        try {
            a.startActivityForResult(i, PEDIDO_ELEGIR);
        } catch (Exception e) {
            avisar(a, "error", "", 0, 0, "Could not open the file picker.");
        }
    }

    /** Resultado del selector (MainActivity.onActivityResult). */
    static void elegidos(MainActivity a, Intent datos) {
        List<Uri> uris = new ArrayList<>();
        if (datos != null) {
            ClipData clip = datos.getClipData();
            if (clip != null) for (int k = 0; k < clip.getItemCount(); k++) uris.add(clip.getItemAt(k).getUri());
            else if (datos.getData() != null) uris.add(datos.getData());
        }
        if (uris.isEmpty()) { avisar(a, "nada", "", 0, 0, ""); return; }
        HILO.execute(() -> {
            int ok = 0;
            for (int k = 0; k < uris.size(); k++) if (subirUno(a, uris.get(k), k + 1, uris.size())) ok++;
            avisar(a, "fin", "", ok, uris.size(), "");
        });
    }

    private static boolean subirUno(MainActivity a, Uri uri, int i, int n) {
        ContentResolver cr = a.getContentResolver();
        String nombre = "archivo";
        long tam = -1;
        try (Cursor c = cr.query(uri, new String[]{OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE}, null, null, null)) {
            if (c != null && c.moveToFirst()) {
                if (!c.isNull(0)) nombre = c.getString(0);
                if (!c.isNull(1)) tam = c.getLong(1);
            }
        } catch (Exception ignored) {}
        avisar(a, "subiendo", nombre, i, n, "");
        try {
            // SHA-256 y largo leyendo una vez (sin cargar todo en memoria); después se sube leyendo otra vez
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            long total = 0;
            try (InputStream in = cr.openInputStream(uri)) {
                if (in == null) throw new Exception("sin datos");
                byte[] buf = new byte[65536];
                int k;
                while ((k = in.read(buf)) > 0) {
                    md.update(buf, 0, k);
                    total += k;
                    if (total > maxBytes) break;
                }
            }
            if (total > maxBytes || tam > maxBytes) {
                avisar(a, "error", nombre, i, n, "Exceeds the limit of " + (maxBytes / (1024 * 1024)) + " MB.");
                return false;
            }
            if (total == 0) { avisar(a, "error", nombre, i, n, "The file is empty."); return false; }
            String ruta = "/archivos/subir?nombre=" + URLEncoder.encode(nombre, "UTF-8").replace("+", "%20");
            Cliente.Respuesta r = Cliente.subir(a, ruta, () -> cr.openInputStream(uri), total, Cliente.hex(md.digest()));
            if (r.codigo != 200) { avisar(a, "error", nombre, i, n, r.error()); return false; }
            avisar(a, "subido", r.json().optString("nombre", nombre), i, n, "");
            return true;
        } catch (Exception e) {
            avisar(a, "error", nombre, i, n, "Can't find the PC or the connection dropped.");
            return false;
        }
    }

    /** Baja un archivo de "Para el celular" a Descargas del teléfono. */
    static void bajar(MainActivity a, String nombre) {
        HILO.execute(() -> {
            avisar(a, "bajando", nombre, 1, 1, "");
            HttpURLConnection h = null;
            Uri destino = null;
            ContentResolver cr = a.getContentResolver();
            try {
                String ruta = "/archivos/bajar?nombre=" + URLEncoder.encode(nombre, "UTF-8").replace("+", "%20");
                h = Cliente.abrirBajada(a, ruta);
                int codigo = h.getResponseCode();
                if (codigo != 200) {
                    InputStream er = h.getErrorStream();
                    Cliente.Respuesta r = new Cliente.Respuesta(codigo, er == null ? new byte[0] : Cliente.leerTodo(er), "");
                    avisar(a, "error_bajar", nombre, 1, 1, r.error());
                    return;
                }
                long largo = h.getContentLengthLong();
                if (largo > maxBytes) { avisar(a, "error_bajar", nombre, 1, 1, "Exceeds the limit of " + (maxBytes / (1024 * 1024)) + " MB."); return; }
                ContentValues v = new ContentValues();
                v.put(MediaStore.MediaColumns.DISPLAY_NAME, nombre);
                v.put(MediaStore.MediaColumns.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS);
                v.put(MediaStore.MediaColumns.IS_PENDING, 1);
                destino = cr.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, v);
                if (destino == null) throw new Exception("sin destino");
                long total = 0;
                try (InputStream in = h.getInputStream(); OutputStream os = cr.openOutputStream(destino)) {
                    if (os == null) throw new Exception("sin salida");
                    byte[] buf = new byte[65536];
                    int k;
                    while ((k = in.read(buf)) > 0) {
                        total += k;
                        if (total > maxBytes) throw new Exception("muy grande");
                        os.write(buf, 0, k);
                    }
                }
                if (largo >= 0 && total != largo) throw new Exception("incompleto");
                ContentValues fin = new ContentValues();
                fin.put(MediaStore.MediaColumns.IS_PENDING, 0);
                cr.update(destino, fin, null, null);
                avisar(a, "bajado", nombre, 1, 1, "");
            } catch (Exception e) {
                if (destino != null) try { cr.delete(destino, null, null); } catch (Exception ignored) {}
                avisar(a, "error_bajar", nombre, 1, 1, "Could not download (the connection dropped or the PC isn't responding).");
            } finally {
                if (h != null) h.disconnect();
            }
        });
    }

    private static void avisar(MainActivity a, String fase, String nombre, int i, int n, String error) {
        JSONObject o = new JSONObject();
        try {
            o.put("fase", fase);
            o.put("nombre", nombre);
            o.put("i", i);
            o.put("n", n);
            o.put("error", error);
        } catch (Exception ignored) {}
        a.nativo("archivos", o.toString());
    }
}
