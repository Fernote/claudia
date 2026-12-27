package cl.claude.claudia;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.graphics.drawable.Icon;
import android.media.AudioAttributes;

/** Canales y avisos. */
final class Notificaciones {
    static final String CANAL_CONEXION = "conexion";
    /** 14-11 (1.7): el canal viejo "avisos" sonaba con todo; Android no deja cambiar el sonido de un canal ya creado,
     *  así que se borra y hay dos nuevos: importantes (suena) y silencio (llega igual, sin sonido ni vibración). */
    static final String CANAL_AVISOS_VIEJO = "avisos";
    static final String CANAL_IMPORTANTES = "avisos_importantes";
    static final String CANAL_SILENCIO = "avisos_silencio";
    static final String CANAL_ALARMA = "encontrar";
    static final int ID_SERVICIO = 1;
    static final int ID_ALARMA = 2;
    static final int ID_BUZON = 97;   // 15-11 tarde (1.11)
    private static int idAviso = 100;

    private Notificaciones() {}

    static void crearCanales(Context c) {
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        NotificationChannel con = new NotificationChannel(CANAL_CONEXION, "Connection to the PC", NotificationManager.IMPORTANCE_MIN);
        con.setDescription("Fixed, silent notice while Claudia is connected.");
        con.setSound(null, null);
        con.enableVibration(false);
        con.setShowBadge(false);
        nm.createNotificationChannel(con);

        try { nm.deleteNotificationChannel(CANAL_AVISOS_VIEJO); } catch (Exception ignored) {}

        NotificationChannel imp = new NotificationChannel(CANAL_IMPORTANTES, "Important Claudia notifications", NotificationManager.IMPORTANCE_DEFAULT);
        imp.setDescription("Reminders, timers, deliveries, meetings and permission questions. They ring.");
        nm.createNotificationChannel(imp);

        NotificationChannel sil = new NotificationChannel(CANAL_SILENCIO, "Claudia notifications (silent)", NotificationManager.IMPORTANCE_LOW);
        sil.setDescription("Everything else (deals, weather, care, chat...): arrives with no sound or vibration.");
        sil.setSound(null, null);
        sil.enableVibration(false);
        nm.createNotificationChannel(sil);

        NotificationChannel al = new NotificationChannel(CANAL_ALARMA, "Find my phone", NotificationManager.IMPORTANCE_HIGH);
        al.setDescription("When Claudia rings your phone so you can find it.");
        al.setSound(null, null); // el sonido lo pone la app por el canal de alarma
        al.enableVibration(false);
        al.setBypassDnd(true);
        al.setLockscreenVisibility(Notification.VISIBILITY_PUBLIC);
        nm.createNotificationChannel(al);
    }

    static PendingIntent abrirApp(Context c, String accion, int codigo) {
        Intent i = new Intent(c, MainActivity.class);
        if (accion != null) i.setAction(accion);
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        return PendingIntent.getActivity(c, codigo, i, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
    }

    static Notification servicio(Context c, boolean conectado) {
        crearCanales(c);
        String red = Almacen.tipoRed(Cliente.direccionActual);
        String lugar = Vpn.lugar();
        String texto = !conectado ? "Looking for the PC…" : "casa".equals(lugar) ? "At home (no VPN)"
                : "fuera".equals(lugar) || "tailscale".equals(red) ? "Away (Tailscale)" : "On the home network";
        Notification.Action hablar = new Notification.Action.Builder(
                Icon.createWithResource(c, R.drawable.ic_mic), "Talk to Claudia",
                abrirApp(c, MainActivity.ACCION_HABLAR, 11)).build();
        Notification.Action escribir = new Notification.Action.Builder(
                Icon.createWithResource(c, R.drawable.ic_teclado), "Write to her",
                abrirApp(c, MainActivity.ACCION_ESCRIBIR, 12)).build();
        return new Notification.Builder(c, CANAL_CONEXION)
                .setSmallIcon(R.drawable.ic_nota)
                .setContentTitle(conectado ? "Claudia connected" : "Claudia offline")
                .setContentText(texto)
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .setShowWhen(false)
                .setColor(0xFF39C5BB)
                .setContentIntent(abrirApp(c, null, 10))
                .addAction(hablar)
                .addAction(escribir)
                .setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE)
                .build();
    }

    static void aviso(Context c, String texto, boolean importante) {
        if (texto == null || texto.isEmpty()) return;
        crearCanales(c);
        Notification n = new Notification.Builder(c, importante ? CANAL_IMPORTANTES : CANAL_SILENCIO)
                .setSmallIcon(R.drawable.ic_nota)
                .setContentTitle("Claudia")
                .setContentText(texto)
                .setStyle(new Notification.BigTextStyle().bigText(texto))
                .setColor(0xFF39C5BB)
                .setAutoCancel(true)
                .setContentIntent(abrirApp(c, null, 13))
                .build();
        notificar(c, idAviso++, n);
    }

    /** 15-11 (1.10): enlace seguro (solo http/https con host, como Puente.abrirEnlace) o null. */
    static android.net.Uri uriSegura(String url) {
        if (url == null || url.length() > 2000) return null;
        try {
            android.net.Uri u = android.net.Uri.parse(url.trim());
            String esq = u.getScheme() == null ? "" : u.getScheme().toLowerCase();
            if (!("https".equals(esq) || "http".equals(esq)) || u.getHost() == null || u.getHost().isEmpty()) return null;
            return u;
        } catch (Exception e) {
            return null;
        }
    }

    private static PendingIntent abrirEnlace(Context c, android.net.Uri u, int codigo) {
        Intent i = new Intent(Intent.ACTION_VIEW, u);
        i.addCategory(Intent.CATEGORY_BROWSABLE);
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        return PendingIntent.getActivity(c, codigo, i, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
    }

    /** 15-11 (1.10): "Claudia, mándamelo al celu". Siempre suena (lo pediste tú). Con un solo enlace, tocar la
     *  notificación lo abre en el navegador; con varios, abre la app (la charla los muestra tocables) y los 3
     *  primeros salen además como botones. Sin enlaces = el texto completo. */
    static void enlaces(Context c, String texto, org.json.JSONArray lista) {
        crearCanales(c);
        java.util.List<String> titulos = new java.util.ArrayList<>();
        java.util.List<android.net.Uri> uris = new java.util.ArrayList<>();
        if (lista != null) {
            for (int i = 0; i < lista.length() && uris.size() < 10; i++) {
                org.json.JSONObject o = lista.optJSONObject(i);
                if (o == null) continue;
                android.net.Uri u = uriSegura(o.optString("url", ""));
                if (u == null) continue;
                String t = o.optString("texto", "");
                titulos.add(t.isEmpty() ? u.getHost() : t);
                uris.add(u);
            }
        }
        StringBuilder largo = new StringBuilder(texto == null ? "" : texto);
        for (String t : titulos) largo.append(largo.length() > 0 ? "\n" : "").append("• ").append(t);
        String cuerpo = largo.toString();
        if (cuerpo.isEmpty()) return;
        String corto = uris.isEmpty() ? cuerpo : (uris.size() == 1 ? titulos.get(0) : uris.size() + " links: " + String.join(", ", titulos));
        int id = idAviso++;
        PendingIntent tocar = uris.size() == 1 ? abrirEnlace(c, uris.get(0), 3000 + (id % 1000) * 4) : abrirApp(c, null, 15);
        Notification.Builder b = new Notification.Builder(c, CANAL_IMPORTANTES)
                .setSmallIcon(R.drawable.ic_nota)
                .setContentTitle(uris.isEmpty() ? "Claudia sent you this" : "Claudia sent you " + (uris.size() == 1 ? "a link" : uris.size() + " links"))
                .setContentText(corto)
                .setStyle(new Notification.BigTextStyle().bigText(cuerpo))
                .setColor(0xFF39C5BB)
                .setAutoCancel(true)
                .setContentIntent(tocar);
        if (uris.size() > 1) {
            for (int i = 0; i < Math.min(3, uris.size()); i++) {
                String t = titulos.get(i);
                if (t.length() > 22) t = t.substring(0, 21) + "…";
                b.addAction(new Notification.Action.Builder(Icon.createWithResource(c, R.drawable.ic_nota), t,
                        abrirEnlace(c, uris.get(i), 3000 + (id % 1000) * 4 + i + 1)).build());
            }
        }
        notificar(c, id, b.build());
    }

    /** 15-11 tarde (1.11): "Nuevo en el buzón: <título>". Una sola notificación (la siguiente la reemplaza); tocarla
     *  abre la app en el botón Buzón (que trae la lista del PC). Suena: es algo que te mandaron a propósito. */
    static void buzon(Context c, String titulo) {
        crearCanales(c);
        String t = titulo == null ? "" : titulo.trim();
        if (t.length() > 90) t = t.substring(0, 89) + "…";
        String texto = "New in the inbox: " + (t.isEmpty() ? "a message for you" : t);
        Notification n = new Notification.Builder(c, CANAL_IMPORTANTES)
                .setSmallIcon(R.drawable.ic_nota)
                .setContentTitle("Claudia · Inbox")
                .setContentText(texto)
                .setStyle(new Notification.BigTextStyle().bigText(texto))
                .setColor(0xFF39C5BB)
                .setAutoCancel(true)
                .setContentIntent(abrirApp(c, MainActivity.ACCION_BUZON, 16))
                .build();
        notificar(c, ID_BUZON, n);
    }

    static void pregunta(Context c, String texto, boolean importante) {
        if (texto == null || texto.isEmpty()) return;
        crearCanales(c);
        Notification n = new Notification.Builder(c, importante ? CANAL_IMPORTANTES : CANAL_SILENCIO)
                .setSmallIcon(R.drawable.ic_nota)
                .setContentTitle("Claudia asks you")
                .setContentText(texto)
                .setStyle(new Notification.BigTextStyle().bigText(texto))
                .setColor(0xFF39C5BB)
                .setAutoCancel(true)
                .setContentIntent(abrirApp(c, null, 14))
                .build();
        notificar(c, 99, n);
    }

    static Notification alarma(Context c, long evento) {
        crearCanales(c);
        Intent full = new Intent(c, AlarmaActivity.class);
        full.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_NO_USER_ACTION);
        PendingIntent pf = PendingIntent.getActivity(c, 20, full, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        Intent listo = new Intent(c, ReceptorAccion.class).setAction(ReceptorAccion.ENCONTRADO);
        PendingIntent pl = PendingIntent.getBroadcast(c, 21, listo, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        return new Notification.Builder(c, CANAL_ALARMA)
                .setSmallIcon(R.drawable.ic_nota)
                .setContentTitle("Here I am!")
                .setContentText("Claudia is ringing your phone")
                .setCategory(Notification.CATEGORY_ALARM)
                .setVisibility(Notification.VISIBILITY_PUBLIC)
                .setColor(0xFFE12885)
                .setOngoing(true)
                .setFullScreenIntent(pf, true)
                .setContentIntent(pf)
                .addAction(new Notification.Action.Builder(Icon.createWithResource(c, R.drawable.ic_nota), "Found it", pl).build())
                .build();
    }

    static void notificar(Context c, int id, Notification n) {
        try {
            c.getSystemService(NotificationManager.class).notify(id, n);
        } catch (SecurityException ignored) {}
    }

    static void quitar(Context c, int id) {
        c.getSystemService(NotificationManager.class).cancel(id);
    }

    static AudioAttributes atributosAlarma() {
        return new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ALARM)
                .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build();
    }
}
