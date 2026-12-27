package cl.claude.claudia;

import android.content.Context;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayDeque;
import java.util.concurrent.CopyOnWriteArrayList;

/**
 * Espera larga a /eventos (una sola conexión para toda la app). La usan la pantalla (mientras se ve) y el
 * servicio en segundo plano. Reconecta con espera creciente 2 s -> 60 s. Guarda el historial de la charla.
 */
final class Conexion {
    static final String TAG = "ClaudiaCelular";
    private static final int MAX_HISTORIAL = 300;

    interface Oyente { void alEvento(String tipo, String json); }

    private static Context app;
    private static Thread hilo;
    private static volatile boolean pantalla, servicio;
    private static volatile boolean conectado;
    private static volatile boolean llaveMala;
    private static long desde = 0;
    private static String ultimoEstado = null;
    private static final ArrayDeque<String> historial = new ArrayDeque<>();
    private static boolean historialCargado;
    static final CopyOnWriteArrayList<Oyente> oyentes = new CopyOnWriteArrayList<>();

    private Conexion() {}

    static synchronized void usar(Context c, String quien, boolean si) {
        app = c.getApplicationContext();
        if ("pantalla".equals(quien)) pantalla = si; else servicio = si;
        if (pantalla || servicio) arrancar(); else parar();
    }

    static boolean pantallaVisible() { return pantalla; }
    static boolean conectado() { return conectado; }

    /** Reintentar ya (por ejemplo al volver a la app). */
    static synchronized void despertar() {
        if (hilo != null) hilo.interrupt();
    }

    /** Al desemparejar o emparejar de nuevo: empezar de cero. */
    static synchronized void reiniciar() {
        desde = 0;
        llaveMala = false;
        ultimoEstado = null;
        Thread h = hilo;
        hilo = null;
        if (h != null) h.interrupt();
        if (pantalla || servicio) arrancar();
    }

    private static synchronized void arrancar() {
        if (hilo != null && hilo.isAlive()) return;
        hilo = new Thread(Conexion::bucle, "claudia-eventos");
        hilo.setDaemon(true);
        hilo.start();
    }

    private static synchronized void parar() {
        Thread h = hilo;
        hilo = null;
        if (h != null) h.interrupt();
        ponerConectado(false);
    }

    private static void bucle() {
        Thread yo = Thread.currentThread();
        long espera = 2000;
        while (yo == hilo) {
            if (!Almacen.emparejado(app)) {
                ponerConectado(false);
                dormir(3000);
                continue;
            }
            try {
                Cliente.Respuesta r = Cliente.pedir(app, "GET", "/eventos?desde=" + desde, null, null, 40000);
                if (yo != hilo) break;
                if (r.codigo == 401) {
                    llaveMala = true;
                    ponerConectado(false);
                    avisar("_conexion", estadoConexion());
                    dormir(60000);
                    continue;
                }
                if (r.codigo != 200) throw new Exception("HTTP " + r.codigo);
                llaveMala = false;
                JSONObject o = new JSONObject(r.texto());
                long ultimo = o.optLong("ultimo", desde);
                JSONArray ev = o.optJSONArray("eventos");
                ponerConectado(true);
                espera = 2000;
                long anterior = desde;
                if (ev != null) {
                    for (int i = 0; i < ev.length(); i++) {
                        JSONObject e = ev.optJSONObject(i);
                        if (e != null) procesar(e, anterior == 0);
                    }
                }
                desde = ultimo; // si el PC se reinició, "ultimo" puede ser menor: se sigue desde ahí
            } catch (Exception ex) {
                if (yo != hilo) break;
                Log.i(TAG, "Sin conexión: " + ex);
                Vpn.alFallarConexion();
                ponerConectado(false);
                dormir(espera);
                espera = Math.min(espera * 2, 60000);
            }
        }
    }

    private static void dormir(long ms) {
        try { Thread.sleep(ms); } catch (InterruptedException ignored) {}
    }

    private static void procesar(JSONObject e, boolean primero) {
        String tipo = e.optString("tipo", "");
        long ahora = System.currentTimeMillis() / 1000L;
        long t = e.optLong("t", ahora);
        switch (tipo) {
            case "tu":
            case "dice":
                guardarHistorial(e);
                if ("dice".equals(tipo)) {
                    String audio = e.isNull("audio") ? "" : e.optString("audio", "");
                    if (!audio.isEmpty() && !primero && ahora - t < 600) Reproductor.encolar(app, audio);
                }
                break;
            case "estado":
                synchronized (Conexion.class) { ultimoEstado = e.toString(); }
                break;
            case "sonar":
                if (Math.abs(ahora - t) < 120) Alarma.iniciar(app, e.optLong("n", 0), 60000);
                break;
            case "ventilador": {
                // 15-11 (1.12): el PC manda la señal ya armada (frecuencia + duraciones). También con la app cerrada y
                // el celular bloqueado (hilo del servicio). Las de la búsqueda solo si son muy recientes (si se cortó
                // la conexión y llegan varias juntas, no se disparan todas de golpe).
                String acc = e.optString("accion", "");
                long max = "buscar".equals(acc) || "probar".equals(acc) ? 15 : 60;
                if (!primero && Math.abs(ahora - t) < max && e.has("patron")) Ventilador.desdePc(app, e);
                break;
            }
            case "enlaces":
                // 15-11 (1.10): "Claudia, mándamelo al celu": enlaces tocables (o el texto) de la última respuesta. Queda en
                // la charla (historial) y, con la app cerrada, como notificación que abre el enlace al tocarla.
                guardarHistorial(e);
                if (!pantalla && !primero && Math.abs(ahora - t) < 600) Notificaciones.enlaces(app, e.optString("texto", ""), e.optJSONArray("enlaces"));
                break;
            case "buzon":
                // 15-11 tarde (1.11): llegó algo al buzón del PC (lo deja Claude Code). NO va a la charla: lo guarda
                // el PC y el botón Buzón lo trae con GET /buzon. Con la app cerrada, UNA notificación que abre el Buzón.
                if (!pantalla && !primero && Math.abs(ahora - t) < 600) Notificaciones.buzon(app, e.optString("titulo", ""));
                break;
            case "aviso":
                // 15-11 (1.10): el PC manda además un "aviso" en texto para las apps viejas; esta ya lo mostró como "enlaces"
                if (e.optBoolean("compat_enlaces", false)) break;
                if (!pantalla && !primero) Notificaciones.aviso(app, e.optString("texto", ""), e.optBoolean("importante", false));
                break;
            case "pregunta":
                if (!pantalla && !primero && ahora - t < 120) Notificaciones.pregunta(app, e.optString("texto", ""), e.optBoolean("importante", false));
                break;
            case "huella_desafio":
                // 1.33 (02-12): el PC pide la huella para algo muy delicado. Con la app cerrada: aviso importante que
                // la abre (la app trae el desafío con GET /huella/pendiente y muestra "Claudia quiere: ...").
                if (!pantalla && !primero && ahora - t < 120) Notificaciones.pregunta(app, "🔒 Confirm with your fingerprint: " + e.optString("accion", ""), true);
                break;
            default:
                break;
        }
        avisar("evento", e.toString());
    }

    static void avisar(String tipo, String json) {
        for (Oyente o : oyentes) {
            try { o.alEvento(tipo, json); } catch (Exception ignored) {}
        }
    }

    private static void ponerConectado(boolean si) {
        if (si == conectado) return;
        conectado = si;
        avisar("_conexion", estadoConexion());
        ServicioClaudia.actualizarNotificacion(app, si);
        WidgetClaudia.actualizar(app);
    }

    static String estadoConexion() {
        JSONObject o = new JSONObject();
        try {
            o.put("conectado", conectado);
            o.put("llave_mala", llaveMala);
            String d = Cliente.direccionActual;
            o.put("direccion", d);
            o.put("red", d.isEmpty() ? "" : Almacen.tipoRed(d));
            o.put("lugar", Vpn.lugar());
            o.put("vpn", Vpn.hayVpn());
            o.put("banco", Vpn.bancoAdelante());
        } catch (Exception ignored) {}
        return o.toString();
    }

    static synchronized String ultimoEstado() { return ultimoEstado; }

    // ---------- historial guardado en el celular ----------

    private static File archivoHistorial() { return new File(app.getFilesDir(), "historial.json"); }

    private static synchronized void cargarHistorial() {
        if (historialCargado || app == null) return;
        historialCargado = true;
        File f = archivoHistorial();
        if (!f.exists()) return;
        try (FileInputStream in = new FileInputStream(f)) {
            JSONArray a = new JSONArray(new String(Cliente.leerTodo(in), StandardCharsets.UTF_8));
            for (int i = 0; i < a.length(); i++) historial.add(a.getJSONObject(i).toString());
        } catch (Exception ignored) {}
        quitarPruebasViejas();
    }

    /**
     * Una sola vez (versión 1.1): saca del historial lo que dejó el servidor falso de las pruebas del 28-10
     * (todo lo anterior a las 15:00 de ese día, cuando todavía no estaba el Claudia de verdad, y lo que lo nombra).
     */
    private static void quitarPruebasViejas() {
        if (Almacen.prefs(app).getBoolean("historial_sin_pruebas", false)) return;
        final long hasta = 1793210400L; // 28-10-2026 15:00 (hora de Chile)
        java.util.Iterator<String> it = historial.iterator();
        int quitados = 0;
        while (it.hasNext()) {
            try {
                JSONObject m = new JSONObject(it.next());
                String t = m.optString("texto", "");
                if (m.optLong("t", 0) < hasta || t.contains("PC de prueba") || t.contains("(audio de prueba")
                        || t.equals("hola desde el PC")) {
                    it.remove();
                    quitados++;
                }
            } catch (Exception e) { it.remove(); quitados++; }
        }
        if (quitados > 0) escribirHistorial();
        Log.i(TAG, "Historial: quité " + quitados + " mensajes de las pruebas");
        Almacen.prefs(app).edit().putBoolean("historial_sin_pruebas", true).apply();
    }

    private static synchronized void guardarHistorial(JSONObject e) {
        cargarHistorial();
        JSONObject m = new JSONObject();
        try {
            m.put("tipo", e.optString("tipo"));
            m.put("texto", e.optString("texto"));
            m.put("t", e.optLong("t", System.currentTimeMillis() / 1000L));
            if (e.has("origen")) m.put("origen", e.optString("origen"));
            if (e.optJSONArray("enlaces") != null) m.put("enlaces", e.optJSONArray("enlaces"));   // 15-11 (1.10)
            m.put("n", e.optLong("n", 0));
        } catch (Exception ignored) {}
        String s = m.toString();
        for (String h : historial) {
            if (h.equals(s)) return; // ya estaba (el PC lo mandó otra vez)
        }
        historial.add(s);
        while (historial.size() > MAX_HISTORIAL) historial.removeFirst();
        escribirHistorial();
    }

    private static void escribirHistorial() {
        JSONArray a = new JSONArray();
        for (String h : historial) {
            try { a.put(new JSONObject(h)); } catch (Exception ignored) {}
        }
        File f = archivoHistorial();
        File tmp = new File(f.getPath() + ".tmp");
        try (FileOutputStream out = new FileOutputStream(tmp)) {
            out.write(a.toString().getBytes(StandardCharsets.UTF_8));
        } catch (Exception ignored) { return; }
        tmp.renameTo(f);
    }

    static synchronized String historialJson(Context c) {
        if (app == null) app = c.getApplicationContext();
        cargarHistorial();
        JSONArray a = new JSONArray();
        for (String h : historial) {
            try { a.put(new JSONObject(h)); } catch (Exception ignored) {}
        }
        return a.toString();
    }

    static synchronized void borrarHistorial(Context c) {
        if (app == null) app = c.getApplicationContext();
        historial.clear();
        historialCargado = true;
        archivoHistorial().delete();
    }
}
