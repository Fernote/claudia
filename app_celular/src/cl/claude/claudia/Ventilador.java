package cl.claude.claudia;

import android.content.Context;
import android.hardware.ConsumerIrManager;
import android.os.PowerManager;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONObject;

import java.nio.charset.StandardCharsets;

/**
 * 15-11 (1.12): ventilador de torre (Airolite VT04R) por el emisor infrarrojo del celular. A diferencia de otros
 * controles con códigos fijos, aquí la app NO sabe códigos: el PC manda la señal ya armada (frecuencia + lista de
 * duraciones en µs, encendido/apagado/encendido...) porque los códigos del VT04R no están publicados y se buscan
 * probando candidatos ("Claudia, busquemos la señal del ventilador"). Lo encontrado lo guarda el PC
 * (memoria\ventilador_ir.json) y la app lo baja con GET /ventilador para los botones (así funcionan sin el PC).
 * Funciona con el celular bloqueado: lo llama el hilo de Conexion (servicio en primer plano) con un WakeLock corto.
 */
final class Ventilador {
    static final int FREC_MIN = 30000, FREC_MAX = 60000;
    static final int LARGO_MAX = 1024;
    static final long TOTAL_MAX_US = 1990000L;   // Android: un transmit no puede pasar de 2 s
    static final int VECES_MAX = 6, PAUSA_DEF_MS = 600;

    private Ventilador() {}

    /** ¿El celular tiene emisor infrarrojo? (lo usan los botones del ventilador y la página). */
    static boolean tieneEmisor(Context c) {
        try {
            ConsumerIrManager ir = (ConsumerIrManager) c.getSystemService(Context.CONSUMER_IR_SERVICE);
            return ir != null && ir.hasIrEmitter();
        } catch (Exception e) {
            return false;
        }
    }

    /** Lista de duraciones válida o null (1..200000 µs cada una, 4..1024 números, total < 2 s). */
    static int[] patron(JSONArray a) {
        if (a == null || a.length() < 4 || a.length() > LARGO_MAX) return null;
        int[] p = new int[a.length()];
        long total = 0;
        for (int i = 0; i < p.length; i++) {
            long v = a.optLong(i, -1);
            if (v < 1 || v > 200000) return null;
            p[i] = (int) v;
            total += v;
        }
        return total <= TOTAL_MAX_US ? p : null;
    }

    static boolean frecuenciaOk(int f) { return f >= FREC_MIN && f <= FREC_MAX; }

    /** Manda la señal `veces` veces (1-6) con `pausaMs` entre una y otra. "" si salió bien, o el motivo. */
    static String enviar(Context c, int frecuencia, int[] p, int veces, int pausaMs) {
        if (p == null || !frecuenciaOk(frecuencia)) return "senal";
        ConsumerIrManager ir;
        try {
            ir = (ConsumerIrManager) c.getSystemService(Context.CONSUMER_IR_SERVICE);
        } catch (Exception e) {
            ir = null;
        }
        if (ir == null || !ir.hasIrEmitter()) return "sin_emisor";
        int n = veces < 1 ? 1 : Math.min(veces, VECES_MAX);
        int pausa = pausaMs < 100 || pausaMs > 3000 ? PAUSA_DEF_MS : pausaMs;
        PowerManager.WakeLock wl = null;
        try {
            PowerManager pm = c.getSystemService(PowerManager.class);
            if (pm != null) {
                wl = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "claudia:ventilador");
                wl.acquire(15000);
            }
            for (int k = 0; k < n; k++) {
                if (k > 0) Thread.sleep(pausa);
                ir.transmit(frecuencia, p);       // UNA vez por toque (el encendido suele alternar: 2 = nada)
            }
            Log.i(Conexion.TAG, "Ventilador: señal enviada x" + n);
            return "";
        } catch (Exception e) {
            Log.w(Conexion.TAG, "Ventilador: falló (" + e + ")");
            return "error: " + e.getClass().getSimpleName();
        } finally {
            if (wl != null && wl.isHeld()) {
                try { wl.release(); } catch (Exception ignored) {}
            }
        }
    }

    /** Evento "ventilador" del PC (hilo de Conexion, también con la app cerrada): manda y avisa al PC. */
    static void desdePc(Context c, JSONObject e) {
        final Context app = c.getApplicationContext();
        final String accion = e.optString("accion", "");
        final int f = e.optInt("frecuencia", 38000);
        final int[] p = patron(e.optJSONArray("patron"));
        final int veces = e.optInt("veces", 1);
        final int pausa = e.optInt("pausa_ms", PAUSA_DEF_MS);
        final long n = e.optLong("n", 0);
        Thread h = new Thread(() -> {
            String motivo = enviar(app, f, p, veces, pausa);
            avisarPc(app, accion, n, motivo);
        }, "claudia-ventilador");
        h.setDaemon(true);
        h.start();
    }

    static void avisarPc(Context app, String accion, long n, String motivo) {
        try {
            JSONObject o = new JSONObject();
            o.put("accion", accion);
            o.put("evento", n);
            o.put("ok", motivo.isEmpty());
            o.put("motivo", motivo);
            byte[] b = o.toString().getBytes(StandardCharsets.UTF_8);
            Cliente.pedir(app, "POST", "/ventilador/resultado", b, "application/json; charset=utf-8", 15000);
        } catch (Exception ex) {
            Log.i(Conexion.TAG, "Ventilador: no pude avisar al PC (" + ex + ")");
        }
    }
}
