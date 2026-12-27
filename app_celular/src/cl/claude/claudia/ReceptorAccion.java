package cl.claude.claudia;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Botón "Ya lo encontré" de la notificación de la alarma. */
public class ReceptorAccion extends BroadcastReceiver {
    static final String ENCONTRADO = "cl.claude.claudia.ENCONTRADO";

    @Override
    public void onReceive(Context c, Intent i) {
        if (ENCONTRADO.equals(i.getAction())) Alarma.parar(c, true);
    }
}
