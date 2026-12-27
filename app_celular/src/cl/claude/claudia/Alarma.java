package cl.claude.claudia;

import android.app.AppOpsManager;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.content.Context;
import android.os.Build;
import android.os.Process;
import java.lang.reflect.Method;
import android.content.Intent;
import android.media.AudioManager;
import android.media.MediaPlayer;
import android.media.RingtoneManager;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.os.VibrationAttributes;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.os.VibratorManager;
import android.util.Log;

import org.json.JSONObject;

import java.nio.charset.StandardCharsets;

/**
 * "Encontrar mi celular": suena fuerte por el canal de ALARMA (suena aunque esté en silencio), con el volumen
 * de alarma al máximo (y lo devuelve después), vibra y muestra una pantalla completa. Para sola a los 60 s.
 */
final class Alarma {
    private static final Handler ui = new Handler(Looper.getMainLooper());
    private static MediaPlayer mp;
    private static Vibrator vib;
    private static PowerManager.WakeLock wl;
    private static PowerManager.WakeLock wlPantalla;   // 21-11 (1.18)
    private static int volumenAntes = -1;
    private static long evento;
    private static boolean activa;
    private static long inicio;
    private static final Runnable porTiempo = () -> parar(null, false);

    private Alarma() {}

    static synchronized boolean activa() { return activa; }
    static synchronized long inicio() { return inicio; }
    static synchronized long duracion() { return duracionMs; }
    private static long duracionMs = 60000;

    /** evento = n del evento "sonar" (0 = prueba desde Ajustes: no avisa al PC). */
    static void iniciar(Context c, long n, long ms) {
        final Context app = c.getApplicationContext();
        ui.post(() -> empezar(app, n, ms));
    }

    private static synchronized void empezar(Context app, long n, long ms) {
        if (activa) {
            if (n != 0) evento = n;
            return;
        }
        activa = true;
        evento = n;
        inicio = System.currentTimeMillis();
        duracionMs = ms;
        Log.i(Conexion.TAG, "Alarma de encontrar: empieza (evento " + n + ")");
        Reproductor.callar();

        PowerManager pm = app.getSystemService(PowerManager.class);
        wl = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "claudia:encontrar");
        wl.acquire(ms + 10000);

        AudioManager am = app.getSystemService(AudioManager.class);
        try {
            volumenAntes = am.getStreamVolume(AudioManager.STREAM_ALARM);
            am.setStreamVolume(AudioManager.STREAM_ALARM, am.getStreamMaxVolume(AudioManager.STREAM_ALARM), 0);
        } catch (Exception e) {
            volumenAntes = -1;
            Log.w(Conexion.TAG, "No pude subir el volumen de alarma: " + e);
        }

        mp = crearSonido(app);
        if (mp != null) {
            try { mp.start(); } catch (Exception e) { Log.w(Conexion.TAG, "Sonido: " + e); }
        }

        try {
            VibratorManager vm = app.getSystemService(VibratorManager.class);
            vib = vm.getDefaultVibrator();
            long[] patron = {0, 900, 400, 900, 400};
            vib.vibrate(VibrationEffect.createWaveform(patron, 0),
                    VibrationAttributes.createForUsage(VibrationAttributes.USAGE_ALARM));
        } catch (Exception e) { Log.w(Conexion.TAG, "Vibrar: " + e); }

        Notificaciones.notificar(app, Notificaciones.ID_ALARMA, Notificaciones.alarma(app, n));
        Log.i(Conexion.TAG, "Alarma: pantalla completa=" + puedePantallaCompleta(app) + " canal=" + canalAlarmaOk(app)
                + " bloqueo(xiaomi)=" + permisoXiaomi(app, OP_XIAOMI_BLOQUEO) + " fondo(xiaomi)=" + permisoXiaomi(app, OP_XIAOMI_FONDO));
        // 21-11 (1.18): se intenta abrir SIEMPRE (antes solo con la app a la vista o con permiso de pantalla completa).
        // Si Android lo bloquea no pasa nada: la notificación de pantalla completa la abre igual. En Xiaomi, con
        // "ventanas emergentes en segundo plano" permitido, esto la abre aunque falle lo otro.
        try {
            Intent i = new Intent(app, AlarmaActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            app.startActivity(i);
        } catch (Exception e) { Log.w(Conexion.TAG, "Alarma: no pude abrir la pantalla directo: " + e); }
        // Prender la pantalla un poco después (para no transformar la pantalla completa en un aviso chico): así,
        // aunque el teléfono no deje mostrar la pantalla "Aquí estoy", se ve el aviso con "Ya lo encontré".
        ui.postDelayed(() -> prenderPantalla(app, ms), 1500);
        ui.postDelayed(porTiempo, ms);
        Conexion.avisar("_alarma", "{\"activa\":true}");
    }

    static boolean puedePantallaCompleta(Context c) {
        try { return c.getSystemService(NotificationManager.class).canUseFullScreenIntent(); }
        catch (Exception e) { return false; }
    }

    // ---- 21-11 (1.18): lo que impide que "¡Aquí estoy!" salga sobre la pantalla de bloqueo ----
    /** Permisos propios de Xiaomi (MIUI/HyperOS): "Mostrar en pantalla de bloqueo" y "Mostrar ventanas emergentes
     *  mientras se ejecuta en segundo plano". Vienen APAGADOS al instalar y Android no los conoce. */
    static final int OP_XIAOMI_BLOQUEO = 10020;
    static final int OP_XIAOMI_FONDO = 10021;

    static boolean esXiaomi() {
        String m = (Build.MANUFACTURER + " " + Build.BRAND).toLowerCase(java.util.Locale.ROOT);
        return m.contains("xiaomi") || m.contains("redmi") || m.contains("poco");
    }

    /** true/false en Xiaomi; null si no es Xiaomi o no se pudo saber. */
    static Boolean permisoXiaomi(Context c, int op) {
        if (!esXiaomi()) return null;
        try {
            AppOpsManager ao = c.getSystemService(AppOpsManager.class);
            Method m = AppOpsManager.class.getMethod("checkOpNoThrow", int.class, int.class, String.class);
            int modo = (Integer) m.invoke(ao, op, Process.myUid(), c.getPackageName());
            return modo == AppOpsManager.MODE_ALLOWED;
        } catch (Throwable e) {
            return null;
        }
    }

    /** El canal "Encontrar mi celular" debe seguir con importancia alta: si el usuario (o el teléfono) lo bajó,
     *  Android ya no abre la pantalla completa. También cuenta si los avisos de la app están apagados. */
    static boolean canalAlarmaOk(Context c) {
        try {
            NotificationManager nm = c.getSystemService(NotificationManager.class);
            if (!nm.areNotificationsEnabled()) return false;
            Notificaciones.crearCanales(c);
            NotificationChannel ch = nm.getNotificationChannel(Notificaciones.CANAL_ALARMA);
            return ch != null && ch.getImportance() >= NotificationManager.IMPORTANCE_HIGH;
        } catch (Exception e) {
            return true;
        }
    }

    /** Prende la pantalla (si estaba apagada) mientras suena; se suelta al parar. */
    @SuppressWarnings("deprecation")
    private static synchronized void prenderPantalla(Context app, long ms) {
        if (!activa) return;
        try {
            PowerManager pm = app.getSystemService(PowerManager.class);
            if (pm.isInteractive()) return;
            wlPantalla = pm.newWakeLock(PowerManager.SCREEN_BRIGHT_WAKE_LOCK | PowerManager.ACQUIRE_CAUSES_WAKEUP
                    | PowerManager.ON_AFTER_RELEASE, "claudia:encontrar_pantalla");
            wlPantalla.acquire(ms + 5000);
            Log.i(Conexion.TAG, "Alarma: prendí la pantalla");
        } catch (Exception e) { Log.w(Conexion.TAG, "Alarma: no pude prender la pantalla: " + e); }
    }

    private static MediaPlayer crearSonido(Context app) {
        Uri[] opciones = {
                RingtoneManager.getActualDefaultRingtoneUri(app, RingtoneManager.TYPE_ALARM),
                RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM),
                RingtoneManager.getActualDefaultRingtoneUri(app, RingtoneManager.TYPE_RINGTONE),
                Uri.parse("android.resource://" + app.getPackageName() + "/" + R.raw.pitido),
        };
        for (Uri u : opciones) {
            if (u == null) continue;
            MediaPlayer m = new MediaPlayer();
            try {
                m.setAudioAttributes(Notificaciones.atributosAlarma());
                m.setDataSource(app, u);
                m.setLooping(true);
                m.setVolume(1f, 1f);
                m.prepare();
                return m;
            } catch (Exception e) {
                m.release();
            }
        }
        return null;
    }

    /** Apagar: encontrado = true si el usuario tocó "Ya lo encontré". */
    static void parar(Context c, boolean encontrado) {
        Context app;
        long n;
        synchronized (Alarma.class) {
            if (!activa) return;
            activa = false;
            n = evento;
            ui.removeCallbacks(porTiempo);
            if (mp != null) {
                try { mp.stop(); } catch (Exception ignored) {}
                mp.release();
                mp = null;
            }
            if (vib != null) { vib.cancel(); vib = null; }
            app = c != null ? c.getApplicationContext() : ClaudiaApp.contexto;
            if (app != null) {
                if (volumenAntes >= 0) {
                    try { app.getSystemService(AudioManager.class).setStreamVolume(AudioManager.STREAM_ALARM, volumenAntes, 0); }
                    catch (Exception ignored) {}
                }
                Notificaciones.quitar(app, Notificaciones.ID_ALARMA);
            }
            volumenAntes = -1;
            if (wl != null && wl.isHeld()) wl.release();
            wl = null;
            if (wlPantalla != null && wlPantalla.isHeld()) wlPantalla.release();
            wlPantalla = null;
        }
        Log.i(Conexion.TAG, "Alarma de encontrar: termina (" + (encontrado ? "encontrado" : "se acabó el tiempo") + ")");
        AlarmaActivity.cerrar();
        Conexion.avisar("_alarma", "{\"activa\":false,\"encontrado\":" + encontrado + "}");
        if (n != 0 && app != null) {
            final Context a = app;
            final long ev = n;
            new Thread(() -> avisarListo(a, ev, encontrado), "claudia-sonar-listo").start();
        }
    }

    private static void avisarListo(Context app, long n, boolean encontrado) {
        for (int intento = 0; intento < 3; intento++) {
            try {
                JSONObject o = new JSONObject();
                o.put("evento", n);
                o.put("encontrado", encontrado);
                Cliente.Respuesta r = Cliente.pedir(app, "POST", "/sonar/listo",
                        o.toString().getBytes(StandardCharsets.UTF_8), "application/json; charset=utf-8", 10000);
                if (r.codigo < 500) return;
            } catch (Exception e) {
                Log.w(Conexion.TAG, "/sonar/listo: " + e);
            }
            try { Thread.sleep(3000); } catch (InterruptedException ignored) { return; }
        }
    }
}
