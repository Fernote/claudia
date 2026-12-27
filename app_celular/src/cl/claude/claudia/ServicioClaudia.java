package cl.claude.claudia;

import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.IBinder;
import android.util.Log;

/** Servicio en primer plano: mantiene la espera larga a /eventos con la app cerrada (para "encontrar mi celular"). */
public class ServicioClaudia extends Service {
    private static volatile boolean vivo;

    static void arrancar(Context c) {
        if (!Almacen.emparejado(c) || !Almacen.servicio(c)) return;
        try {
            c.startForegroundService(new Intent(c, ServicioClaudia.class));
        } catch (Exception e) {
            Log.w(Conexion.TAG, "No pude arrancar el servicio: " + e);
        }
    }

    static void detener(Context c) {
        c.stopService(new Intent(c, ServicioClaudia.class));
    }

    static boolean vivo() { return vivo; }

    static void actualizarNotificacion(Context c, boolean conectado) {
        if (c == null || !vivo) return;
        Notificaciones.notificar(c, Notificaciones.ID_SERVICIO, Notificaciones.servicio(c, conectado));
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        try {
            startForeground(Notificaciones.ID_SERVICIO, Notificaciones.servicio(this, Conexion.conectado()),
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE);
        } catch (Exception e) {
            Log.w(Conexion.TAG, "startForeground: " + e);
            stopSelf();
            return START_NOT_STICKY;
        }
        if (!Almacen.emparejado(this) || !Almacen.servicio(this)) {
            stopSelf();
            return START_NOT_STICKY;
        }
        vivo = true;
        Vpn.iniciar(this);
        Conexion.usar(this, "servicio", true);
        return START_STICKY;
    }

    @Override
    public void onDestroy() {
        vivo = false;
        Conexion.usar(this, "servicio", false);
        Notificaciones.quitar(this, Notificaciones.ID_SERVICIO);
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) { return null; }
}
