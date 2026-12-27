package cl.claude.claudia;

import android.content.Context;
import android.media.MediaRecorder;
import android.util.Log;

import java.io.File;

/** Micrófono: OGG Opus (si el celular no puede, AAC en MP4). Máximo 30 s. */
final class Grabadora {
    private static MediaRecorder mr;
    private static File archivo;
    private static String tipo;
    private static long inicio;

    private Grabadora() {}

    static synchronized boolean grabando() { return mr != null; }
    static synchronized String tipo() { return tipo; }

    /** Empieza a grabar. alLlegarAlMaximo se llama si se cumplen los 30 s. */
    static synchronized void empezar(Context c, Runnable alLlegarAlMaximo) throws Exception {
        if (mr != null) return;
        try {
            iniciar(c, true, alLlegarAlMaximo);
        } catch (Exception e) {
            Log.w(Conexion.TAG, "Opus no se pudo, pruebo AAC: " + e);
            soltar();
            iniciar(c, false, alLlegarAlMaximo);
        }
        inicio = System.currentTimeMillis();
    }

    private static void iniciar(Context c, boolean opus, Runnable alMax) throws Exception {
        archivo = new File(c.getCacheDir(), opus ? "mic.ogg" : "mic.m4a");
        archivo.delete();
        tipo = opus ? "audio/ogg" : "audio/mp4";
        mr = new MediaRecorder(c);
        mr.setAudioSource(MediaRecorder.AudioSource.VOICE_RECOGNITION);
        if (opus) {
            mr.setOutputFormat(MediaRecorder.OutputFormat.OGG);
            mr.setAudioEncoder(MediaRecorder.AudioEncoder.OPUS);
            mr.setAudioSamplingRate(16000);
            mr.setAudioEncodingBitRate(32000);
        } else {
            mr.setOutputFormat(MediaRecorder.OutputFormat.MPEG_4);
            mr.setAudioEncoder(MediaRecorder.AudioEncoder.AAC);
            mr.setAudioSamplingRate(16000);
            mr.setAudioEncodingBitRate(48000);
        }
        mr.setAudioChannels(1);
        mr.setMaxDuration(30000);
        mr.setMaxFileSize(2_000_000);
        mr.setOutputFile(archivo.getPath());
        mr.setOnInfoListener((m, what, extra) -> {
            if (what == MediaRecorder.MEDIA_RECORDER_INFO_MAX_DURATION_REACHED
                    || what == MediaRecorder.MEDIA_RECORDER_INFO_MAX_FILESIZE_REACHED) {
                if (alMax != null) alMax.run();
            }
        });
        mr.prepare();
        mr.start();
    }

    /** Termina. Devuelve el archivo, o null si fue muy corto o falló. */
    static synchronized File terminar() {
        if (mr == null) return null;
        long dur = System.currentTimeMillis() - inicio;
        boolean ok = true;
        try { mr.stop(); } catch (RuntimeException e) { ok = false; }
        soltar();
        if (!ok || dur < 600 || archivo == null || !archivo.exists() || archivo.length() < 200) return null;
        return archivo;
    }

    static synchronized void cancelar() {
        if (mr == null) return;
        try { mr.stop(); } catch (RuntimeException ignored) {}
        soltar();
        if (archivo != null) archivo.delete();
    }

    private static void soltar() {
        if (mr != null) {
            try { mr.release(); } catch (Exception ignored) {}
        }
        mr = null;
    }
}
