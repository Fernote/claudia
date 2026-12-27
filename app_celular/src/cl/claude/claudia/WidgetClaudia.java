package cl.claude.claudia;

import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.widget.RemoteViews;

/** Widget del escritorio: Claudia + botón "Hablar" (abre la app grabando). */
public class WidgetClaudia extends AppWidgetProvider {
    @Override
    public void onUpdate(Context c, AppWidgetManager m, int[] ids) {
        for (int id : ids) m.updateAppWidget(id, vista(c));
    }

    static RemoteViews vista(Context c) {
        RemoteViews v = new RemoteViews(c.getPackageName(), R.layout.widget);
        v.setOnClickPendingIntent(R.id.w_claudia, Notificaciones.abrirApp(c, null, 30));
        v.setOnClickPendingIntent(R.id.w_hablar, Notificaciones.abrirApp(c, MainActivity.ACCION_HABLAR, 31));
        v.setTextViewText(R.id.w_hablar, Conexion.conectado() ? "Talk" : "Talk (offline)");
        return v;
    }

    static void actualizar(Context c) {
        if (c == null) return;
        try {
            AppWidgetManager m = AppWidgetManager.getInstance(c);
            int[] ids = m.getAppWidgetIds(new ComponentName(c, WidgetClaudia.class));
            if (ids.length > 0) m.updateAppWidget(ids, vista(c));
        } catch (Exception ignored) {}
    }
}
