package cl.claude.claudia;

import android.app.Application;
import android.content.Context;

public class ClaudiaApp extends Application {
    static Context contexto;

    @Override
    public void onCreate() {
        super.onCreate();
        contexto = getApplicationContext();
        Notificaciones.crearCanales(this);
    }
}
