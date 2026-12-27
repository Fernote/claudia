package cl.claude.claudia;

import android.content.Context;
import android.media.AudioAttributes;
import android.media.AudioFocusRequest;
import android.media.AudioManager;
import android.media.MediaPlayer;
import android.util.Log;

import java.io.File;
import java.io.FileOutputStream;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;

/** Cola de las frases de Claudia (eventos "dice" con audio): baja cada una y la reproduce en orden. */
final class Reproductor {
    private static final LinkedBlockingQueue<String> cola = new LinkedBlockingQueue<>();
    private static Thread hilo;
    private static volatile int generacion;
    private static volatile MediaPlayer actual;
    private static volatile boolean sonando;
    private static int contador;

    private Reproductor() {}

    static boolean sonando() { return sonando; }

    static synchronized void encolar(Context c, String id) {
        final Context app = c.getApplicationContext();
        cola.add(id);
        if (hilo == null || !hilo.isAlive()) {
            hilo = new Thread(() -> bucle(app), "claudia-voz");
            hilo.setDaemon(true);
            hilo.start();
        }
    }

    /** Calla a Claudia en el celular (al apretar el micrófono o "Callar"). */
    static void callar() {
        generacion++;
        cola.clear();
        MediaPlayer mp = actual;
        if (mp != null) {
            try { mp.stop(); } catch (Exception ignored) {}
        }
    }

    private static void bucle(Context app) {
        AudioManager am = (AudioManager) app.getSystemService(Context.AUDIO_SERVICE);
        AudioAttributes attrs = new AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_ASSISTANT)
                .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build();
        AudioFocusRequest foco = new AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK)
                .setAudioAttributes(attrs).build();
        while (true) {
            String id;
            try {
                id = cola.poll(20, TimeUnit.SECONDS);
            } catch (InterruptedException e) { return; }
            if (id == null) {
                synchronized (Reproductor.class) {
                    if (cola.isEmpty()) { hilo = null; return; }
                }
                continue;
            }
            int g = generacion;
            File f = null;
            try {
                Cliente.Respuesta r = Cliente.pedir(app, "GET", "/audio/" + Cliente.rutaCodificada(id), null, null, 20000);
                if (r.codigo != 200 || r.cuerpo.length == 0 || g != generacion) continue;
                String ext = r.tipo != null && r.tipo.contains("mpeg") ? ".mp3" : r.tipo != null && r.tipo.contains("wav") ? ".wav" : ".ogg";
                f = new File(app.getCacheDir(), "voz_" + (contador++ % 4) + ext);
                try (FileOutputStream out = new FileOutputStream(f)) { out.write(r.cuerpo); }
                if (!sonando) am.requestAudioFocus(foco);
                ponerSonando(true);
                tocar(f, attrs, g);
            } catch (Exception e) {
                Log.w(Conexion.TAG, "No pude reproducir " + id + ": " + e);
            } finally {
                if (f != null) f.delete();
                if (cola.isEmpty() && sonando) {
                    ponerSonando(false);
                    am.abandonAudioFocusRequest(foco);
                }
            }
        }
    }

    private static void tocar(File f, AudioAttributes attrs, int g) throws Exception {
        MediaPlayer mp = new MediaPlayer();
        actual = mp;
        CountDownLatch fin = new CountDownLatch(1);
        try {
            mp.setAudioAttributes(attrs);
            mp.setDataSource(f.getPath());
            mp.setOnCompletionListener(m -> fin.countDown());
            mp.setOnErrorListener((m, a, b) -> { fin.countDown(); return true; });
            mp.prepare();
            if (g != generacion) return;
            mp.start();
            int dur = Math.max(mp.getDuration(), 1000);
            long limite = System.currentTimeMillis() + dur + 4000;
            while (fin.getCount() > 0 && System.currentTimeMillis() < limite) {
                if (g != generacion) break;
                fin.await(150, TimeUnit.MILLISECONDS);
            }
        } finally {
            actual = null;
            try { mp.release(); } catch (Exception ignored) {}
        }
    }

    private static void ponerSonando(boolean si) {
        sonando = si;
        Conexion.avisar("_audio", "{\"sonando\":" + si + "}");
    }
}
