package cl.claude.claudia;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Al encender el celular o actualizar la app, vuelve a conectar a Claudia (si está activado en Ajustes). */
public class ReceptorInicio extends BroadcastReceiver {
    @Override
    public void onReceive(Context c, Intent i) {
        String a = i.getAction();
        if (Intent.ACTION_BOOT_COMPLETED.equals(a) || Intent.ACTION_MY_PACKAGE_REPLACED.equals(a)) {
            ServicioClaudia.arrancar(c);
        }
    }
}
