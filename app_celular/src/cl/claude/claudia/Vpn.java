package cl.claude.claudia;

import android.app.AppOpsManager;
import android.app.usage.UsageEvents;
import android.app.usage.UsageStatsManager;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.ConnectivityManager;
import android.net.LinkAddress;
import android.net.LinkProperties;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.NetworkRequest;
import android.net.RouteInfo;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.PowerManager;
import android.os.Process;
import android.util.Log;

import org.json.JSONArray;

import java.util.ArrayList;
import java.util.List;
import java.util.TreeSet;

/**
 * VPN automática (Tailscale en modo "solo apps incluidas" = solo esta app):
 * - En la casa (el PC responde por el Wi-Fi, sin pasar por la VPN) -> apaga Tailscale.
 * - Fuera (no responde por el Wi-Fi o no hay Wi-Fi) -> prende Tailscale.
 * - Opcional: fuera de la casa, mientras el banco está en primer plano, apaga Tailscale (el banco no funciona
 *   con ninguna VPN prendida) y al salir del banco la vuelve a prender.
 * Usa los intents de automatización de Tailscale (com.tailscale.ipn/.IPNReceiver: CONNECT_VPN / DISCONNECT_VPN).
 */
final class Vpn {
    static final String TAILSCALE = "com.tailscale.ipn";
    static final String RECEPTOR = "com.tailscale.ipn.IPNReceiver";
    static final String BANCO = "net.veritran.becl.prod";
    private static final long CADA_MS = 5 * 60_000L;        // revisión periódica de casa/fuera
    private static final long BANCO_PANTALLA_MS = 1_500L;    // revisar el banco con la pantalla prendida y fuera de casa
    private static final long BANCO_REPOSO_MS = 15_000L;     // si no hace falta revisarlo

    private static Context app;
    private static HandlerThread hilo;
    private static Handler h;
    private static volatile String lugar = "";   // "casa" | "fuera" | "" (no se sabe / apagado)
    private static volatile boolean vpnArriba;
    private static volatile boolean bancoAdelante;
    private static volatile String ultimoMotivo = "";
    private static String pedidoUltimo = "";
    private static long pedidoCuando;
    private static long bancoDesde;
    private static String primerPlano = "";
    private static long ultimoFallo;
    private static boolean iniciado;

    private Vpn() {}

    // ---------------------------------------------------------------- ajustes

    static boolean activo(Context c) { return Almacen.prefs(c).getBoolean("vpn_auto", true); }
    static void ponerActivo(Context c, boolean si) { Almacen.prefs(c).edit().putBoolean("vpn_auto", si).apply(); revisar("ajuste"); }
    static boolean opcionBanco(Context c) { return Almacen.prefs(c).getBoolean("vpn_banco", true); }
    static void ponerOpcionBanco(Context c, boolean si) { Almacen.prefs(c).edit().putBoolean("vpn_banco", si).apply(); revisar("ajuste"); }

    /** Apps que apagan la VPN mientras están adelante (por defecto solo el banco). */
    static List<String> appsSinVpn(Context c) {
        List<String> r = new ArrayList<>();
        try {
            JSONArray a = new JSONArray(Almacen.prefs(c).getString("vpn_apps", "[\"" + BANCO + "\"]"));
            for (int i = 0; i < a.length(); i++) r.add(a.getString(i));
        } catch (Exception e) { r.add(BANCO); }
        return r;
    }

    static void ponerAppsSinVpn(Context c, List<String> apps) {
        Almacen.prefs(c).edit().putString("vpn_apps", new JSONArray(apps).toString()).apply();
        Log.i(Conexion.TAG, "VPN: apps sin VPN = " + apps);
    }

    static boolean tailscaleInstalado(Context c) {
        try { c.getPackageManager().getPackageInfo(TAILSCALE, 0); return true; }
        catch (PackageManager.NameNotFoundException e) { return false; }
    }

    static boolean permisoUso(Context c) {
        AppOpsManager ao = c.getSystemService(AppOpsManager.class);
        return ao.unsafeCheckOpNoThrow(AppOpsManager.OPSTR_GET_USAGE_STATS, Process.myUid(), c.getPackageName())
                == AppOpsManager.MODE_ALLOWED;
    }

    static String lugar() { return lugar; }
    /**
     * 1.35 (02-12): dirección de la CASA que contestó (nuestro PC) por el Wi-Fi en la última revisión ("" si no).
     * Con Tailscale como "VPN siempre activa" la app a veces salía por Tailscale estando en la casa y el PC la trataba
     * como "fuera" (registrar la huella = 403). Cliente.pedir y ControlRemoto prueban esta primero.
     */
    private static volatile String casaOk = "";
    static String casaConfirmada() { return casaOk; }
    /** Un pedido a esa dirección falló: se deja de preferir hasta la próxima revisión. */
    static void casaFallo(String dir) {
        if (dir != null && dir.equals(casaOk)) { casaOk = ""; alFallarConexion(); }
    }
    static boolean vpnArriba() { return vpnArriba; }
    static boolean bancoAdelante() { return bancoAdelante; }

    // ---------------------------------------------------------------- arranque

    static synchronized void iniciar(Context c) {
        if (iniciado) { revisar("volvi"); return; }
        iniciado = true;
        app = c.getApplicationContext();
        hilo = new HandlerThread("claudia-vpn");
        hilo.start();
        h = new Handler(hilo.getLooper());
        ConnectivityManager cm = app.getSystemService(ConnectivityManager.class);
        // Cambios del Wi-Fi (llegar a la casa / salir) y de la VPN (para saber si quedó prendida)
        NetworkRequest wifi = new NetworkRequest.Builder().addTransportType(NetworkCapabilities.TRANSPORT_WIFI)
                .removeCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN).build();
        cm.registerNetworkCallback(wifi, new ConnectivityManager.NetworkCallback() {
            @Override public void onAvailable(Network n) { revisarEn("llegó Wi-Fi", 2500); }
            @Override public void onLost(Network n) { revisarEn("se fue el Wi-Fi", 1500); }
        }, h);
        NetworkRequest vpn = new NetworkRequest.Builder().addTransportType(NetworkCapabilities.TRANSPORT_VPN)
                .removeCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN).build();
        cm.registerNetworkCallback(vpn, new ConnectivityManager.NetworkCallback() {
            @Override public void onAvailable(Network n) { vpnCambio(); }
            @Override public void onLost(Network n) { vpnCambio(); }
        }, h);
        h.post(Vpn::periodico);
        h.post(Vpn::vigilarBanco);
    }

    private static void vpnCambio() {
        boolean antes = vpnArriba;
        vpnArriba = hayVpn();
        if (antes != vpnArriba) {
            Log.i(Conexion.TAG, "VPN: Tailscale " + (vpnArriba ? "prendida" : "apagada"));
            avisarPantalla();
            Conexion.despertar();
        }
    }

    private static void periodico() {
        revisarAhora("cada 5 min");
        h.postDelayed(Vpn::periodico, CADA_MS);
    }

    static void revisar(String motivo) { revisarEn(motivo, 0); }

    static void revisarEn(String motivo, long ms) {
        Handler hh = h;
        if (hh == null) return;
        hh.removeCallbacks(revisarPendiente);
        ultimoMotivo = motivo;
        hh.postDelayed(revisarPendiente, ms);
    }

    private static final Runnable revisarPendiente = () -> revisarAhora(ultimoMotivo);

    /** La conexión al PC falló: puede que hayamos salido de la casa (máx. 1 vez por minuto). */
    static void alFallarConexion() {
        long ahora = System.currentTimeMillis();
        if (ahora - ultimoFallo < 60_000) return;
        ultimoFallo = ahora;
        revisar("falló la conexión");
    }

    // ---------------------------------------------------------------- casa o fuera

    private static void revisarAhora(String motivo) {
        if (app == null) return;
        vpnArriba = hayVpn();
        if (!activo(app) || !tailscaleInstalado(app) || !Almacen.emparejado(app)) {
            ponerLugar("");
            return;
        }
        boolean modoPrueba = !Almacen.prefs(app).getString("vpn_casa_prueba", "").isEmpty();
        Network wifi = redWifi();
        // 01-11: con la VPN prendida se le pregunta al PC (por Tailscale) su dirección de la casa ACTUAL: el router
        // se la cambia por DHCP (28-10 era .83, 31-10 .90) y con la vieja guardada la app nunca lo encontraba.
        if (vpnArriba && !modoPrueba) aprenderPorTailscale(wifi != null ? 2 * 60_000L : 15 * 60_000L);
        List<String> casas = direccionesCasa(wifi);
        if (casas.isEmpty()) { ponerLugar(""); return; }
        boolean enCasa = false;
        String como = "sin Wi-Fi";
        String casaQueContesto = "";
        if (wifi != null) {
            como = "";
            for (String casa : casas) {
                String r = probarCasa(wifi, casa);
                como = r;
                if (r.startsWith("OK")) { enCasa = true; casaQueContesto = casa; break; }
            }
            // No contestó en la dirección guardada: buscarlo por su nombre en el Wi-Fi (DNS del router / .local).
            if (!enCasa && !modoPrueba) {
                String d = buscarPorNombre(wifi);
                if (d != null) { enCasa = true; como = "OK: lo encontré por su nombre en " + d; }
            }
            // El PC no contestó (apagado, Claudia cerrado o cambió de dirección) pero es el Wi-Fi de la casa (misma
            // puerta de enlace, incluida su dirección IPv6, que sale del aparato del router): igual es casa, VPN
            // apagada para el banco. Antes de rendirse, se presta la VPN un ratito para preguntarle al PC su
            // dirección nueva (máx. 1 vez cada 30 min, nunca con el banco adelante).
            if (!enCasa && !modoPrueba && huellaCalza(wifi)) {
                if (!vpnArriba && vpnPrestada(motivo)) {
                    for (String casa : direccionesCasa(wifi)) {
                        String r = probarCasa(wifi, casa);
                        if (r.startsWith("OK")) { enCasa = true; casaQueContesto = casa; como = r + " (dirección nueva preguntada por Tailscale)"; break; }
                    }
                }
                if (!enCasa) { enCasa = true; como += "; pero es el Wi-Fi de la casa"; }
            }
        }
        casaOk = casaQueContesto;                    // 1.35: la que contestó por el Wi-Fi ("" si ninguna)
        String antes = lugar;
        ponerLugar(enCasa ? "casa" : "fuera");
        if (!lugar.equals(antes)) Log.i(Conexion.TAG, "VPN: " + (enCasa ? "en casa" : "fuera de casa") + " (" + como + "; " + motivo + ")");
        aplicar();
    }

    /**
     * Prueba si el PC contesta en "casa" por el Wi-Fi. Devuelve "OK: ..." si es nuestro PC (y guarda la huella del
     * Wi-Fi y las direcciones que el PC diga), o el motivo si no.
     */
    private static String probarCasa(Network wifi, String casa) {
        try {
            Cliente.Respuesta r = Cliente.porRed(app, wifi, casa, "/hola", 2500);
            boolean ok = r.codigo == 200 || r.codigo == 401; // respondió el PC (401 = es Claudia, pero la clave cambió)
            if (ok) { guardarHuella(wifi); aprender(r, casa); }
            return (ok ? "OK: " : "") + "el PC respondió " + r.codigo + " por el Wi-Fi en " + casa;
        } catch (Exception e) {
            if (esEperm(e)) {
                // Tailscale prendida no deja usar el Wi-Fi "a mano". Pero la red local no pasa por la VPN
                // (Tailscale solo lleva 100.x): se prueba por el camino normal y se exige que conteste NUESTRO PC.
                boolean ok = respondeNuestroPc(casa);
                if (ok) guardarHuella(wifi);
                return (ok ? "OK: " : "") + "la VPN no deja salir por el Wi-Fi; por el camino normal el PC en " + casa
                        + (ok ? " sí" : " no") + " respondió";
            }
            return "el PC no responde por el Wi-Fi en " + casa + " (" + e.getClass().getSimpleName() + ")";
        }
    }

    private static boolean esEperm(Exception e) {
        String m = String.valueOf(e.getMessage());
        return m.contains("EPERM") || m.contains("not permitted") || e instanceof SecurityException;
    }

    // ---------------------------------------------------------------- la dirección del PC cambió (01-11)

    private static long ultimoAprender, ultimoNombre, ultimaPrestada;

    /**
     * Si la respuesta de /hola trae "direcciones" con una "prueba" válida (servidor nuevo, firmada con nuestra
     * clave), actualiza las direcciones guardadas. El servidor viejo no las manda: no pasa nada.
     */
    private static boolean aprender(Cliente.Respuesta r, String via) {
        if (!Cliente.pruebaHolaValida(app, r)) return false;
        JSONArray a = r.json().optJSONArray("direcciones");
        List<String> l = new ArrayList<>();
        for (int i = 0; a != null && i < a.length(); i++) l.add(a.optString(i));
        List<String> antes = Almacen.direcciones(app);
        if (Almacen.actualizarDesdePc(app, l)) {
            Log.i(Conexion.TAG, "VPN: el PC tiene direcciones nuevas " + Almacen.direcciones(app) + " (antes " + antes
                    + "; me lo dijo por " + via + ")");
            Conexion.despertar();
            return true;
        }
        return false;
    }

    /** /hola por la dirección de Tailscale (con la VPN prendida) para saber la dirección actual de la casa. */
    private static boolean aprenderPorTailscale(long cadaMs) {
        long ahora = System.currentTimeMillis();
        if (ahora - ultimoAprender < cadaMs) return false;
        ultimoAprender = ahora;
        for (String d : Almacen.direcciones(app)) {
            if (!"tailscale".equals(Almacen.tipoRed(d))) continue;
            try {
                Cliente.Respuesta r = Cliente.porRed(app, null, d, "/hola", 5000);
                if (r.codigo == 200) {
                    aprender(r, d);
                    return true; // respondió (aunque sea el servidor viejo, que no manda direcciones)
                }
            } catch (Exception ignored) {}
        }
        return false;
    }

    /**
     * Busca el PC por su nombre en el DNS del Wi-Fi (muchos routers anotan el nombre de cada equipo) o como
     * "nombre.local". Solo direcciones privadas; nada de recorrer la red. Máx. 1 vez cada 10 min.
     * Acepta si el PC responde 200 a /hola firmado y: trae "prueba" válida, o (servidor viejo, sin "prueba") el
     * mismo nombre de PC.
     */
    private static String buscarPorNombre(Network wifi) {
        long ahora = System.currentTimeMillis();
        if (ahora - ultimoNombre < 10 * 60_000L) return null;
        ultimoNombre = ahora;
        String nombre = Almacen.nombrePc(app);
        if (!nombre.matches("[A-Za-z0-9][A-Za-z0-9-]{0,62}")) return null;
        int puerto = 5060;
        for (String d : Almacen.direcciones(app)) {
            int p = d.lastIndexOf(':');
            if (p > 0) { try { puerto = Integer.parseInt(d.substring(p + 1)); break; } catch (NumberFormatException ignored) {} }
        }
        List<String> vistas = new ArrayList<>();
        for (String host : new String[] { nombre, nombre + ".local" }) {
            java.net.InetAddress[] ips;
            try { ips = wifi.getAllByName(host); } catch (Exception e) { continue; }
            for (java.net.InetAddress ip : ips) {
                if (!(ip instanceof java.net.Inet4Address)) continue;
                String dir = ip.getHostAddress() + ":" + puerto;
                if (vistas.contains(dir) || !"casa".equals(Almacen.tipoRed(dir))) continue;
                vistas.add(dir);
                Cliente.Respuesta r;
                try {
                    r = Cliente.porRed(app, wifi, dir, "/hola", 2500);
                } catch (Exception e) {
                    if (!esEperm(e)) continue;
                    try { r = Cliente.porRed(app, null, dir, "/hola", 2500); } catch (Exception e2) { continue; }
                }
                if (r.codigo != 200) continue;
                org.json.JSONObject o = r.json();
                boolean ok = o.has("prueba") ? Cliente.pruebaHolaValida(app, r) : nombre.equals(o.optString("nombre_pc"));
                if (!ok) continue;
                if (!aprender(r, dir)) {
                    List<String> antes = Almacen.direcciones(app);
                    List<String> l = new ArrayList<>();
                    l.add(dir);
                    if (Almacen.actualizarDesdePc(app, l)) {
                        Log.i(Conexion.TAG, "VPN: encontré el PC por su nombre en " + dir + " (antes " + antes + ")");
                        Conexion.despertar();
                    }
                }
                guardarHuella(wifi);
                return dir;
            }
        }
        return null;
    }

    /**
     * En el Wi-Fi de la casa pero el PC no está donde lo teníamos: prende Tailscale un momento (máx. 20 s), le
     * pregunta su dirección nueva y la deja para que aplicar() la vuelva a apagar. Máx. 1 vez cada 30 min y nunca
     * con el banco (u otra app sin VPN) adelante. true si aprendió una dirección nueva.
     */
    private static boolean vpnPrestada(String motivo) {
        long ahora = System.currentTimeMillis();
        if (ahora - ultimaPrestada < 30 * 60_000L) return false;
        if (appSinVpnAdelante()) return false;
        ultimaPrestada = ahora;
        Log.i(Conexion.TAG, "VPN: el PC no está en su dirección de la casa; prendo Tailscale un momento para preguntarle la nueva (" + motivo + ")");
        pedidoUltimo = "com.tailscale.ipn.CONNECT_VPN";
        pedidoCuando = ahora;
        app.sendBroadcast(new Intent("com.tailscale.ipn.CONNECT_VPN").setComponent(new ComponentName(TAILSCALE, RECEPTOR)));
        boolean cambio = false;
        try {
            for (int i = 0; i < 40 && !hayVpn(); i++) Thread.sleep(500);
            if (hayVpn()) {
                Thread.sleep(1500); // que Tailscale alcance a conectar con el PC
                for (int i = 0; i < 3 && !cambio; i++) {
                    List<String> antes = Almacen.direcciones(app);
                    ultimoAprender = 0;
                    boolean respondio = aprenderPorTailscale(0);
                    cambio = !antes.equals(Almacen.direcciones(app));
                    if (respondio) break;
                    Thread.sleep(2000);
                }
            }
        } catch (InterruptedException ignored) {}
        Log.i(Conexion.TAG, "VPN: pregunta por Tailscale " + (cambio ? "lista (dirección nueva)" : "sin dirección nueva (PC apagado o Claudia sin reiniciar)"));
        // aplicar() la apaga si seguimos en la casa; y si Tailscale prende tarde, se revisa de nuevo
        h.postDelayed(() -> { vpnCambio(); aplicar(); }, 8000);
        return cambio;
    }

    /** ¿Hay ahora mismo (pantalla prendida) una app de la lista "sin VPN" adelante? Sin permiso = no se sabe = no. */
    private static boolean appSinVpnAdelante() {
        try {
            PowerManager pm = app.getSystemService(PowerManager.class);
            if (pm == null || !pm.isInteractive() || !permisoUso(app)) return false;
            UsageStatsManager us = app.getSystemService(UsageStatsManager.class);
            long ahora = System.currentTimeMillis();
            UsageEvents ev = us.queryEvents(ahora - 10 * 60_000L, ahora);
            UsageEvents.Event e = new UsageEvents.Event();
            String ultimo = "";
            while (ev.hasNextEvent()) {
                ev.getNextEvent(e);
                if (e.getEventType() == UsageEvents.Event.ACTIVITY_RESUMED) ultimo = e.getPackageName();
            }
            return appsSinVpn(app).contains(ultimo);
        } catch (Exception e) {
            return true; // ante la duda, no tocar la VPN
        }
    }

    /** Decide y pide a Tailscale prender o apagar. */
    private static void aplicar() {
        if (app == null || lugar.isEmpty()) return;
        boolean bancoApaga = bancoAdelante && opcionBanco(app) && "fuera".equals(lugar);
        boolean quiero = "fuera".equals(lugar) && !bancoApaga;
        vpnArriba = hayVpn();
        if (quiero == vpnArriba) return;
        String accion = quiero ? "com.tailscale.ipn.CONNECT_VPN" : "com.tailscale.ipn.DISCONNECT_VPN";
        long ahora = System.currentTimeMillis();
        if (accion.equals(pedidoUltimo) && ahora - pedidoCuando < 20_000) return; // ya se pidió hace poco
        pedidoUltimo = accion;
        pedidoCuando = ahora;
        Intent i = new Intent(accion).setComponent(new ComponentName(TAILSCALE, RECEPTOR));
        app.sendBroadcast(i);
        Log.i(Conexion.TAG, "VPN: pido a Tailscale " + (quiero ? "PRENDER" : "APAGAR")
                + (bancoApaga ? " (el banco adelante)" : " (" + lugar + ")"));
        h.postDelayed(() -> { vpnCambio(); aplicar(); }, 8000); // confirmar
    }

    private static void ponerLugar(String l) {
        if (l.equals(lugar)) return;
        lugar = l;
        avisarPantalla();
        if (!l.isEmpty()) Conexion.despertar();
    }

    private static void avisarPantalla() {
        Conexion.avisar("_conexion", Conexion.estadoConexion());
        ServicioClaudia.actualizarNotificacion(app, Conexion.conectado());
    }

    /** /hola firmado por el camino normal: tiene que responder 200 (aceptó la firma) con el nombre del PC. */
    private static boolean respondeNuestroPc(String dir) {
        try {
            Cliente.Respuesta r = Cliente.porRed(app, null, dir, "/hola", 2500);
            boolean ok = r.codigo == 200 && r.json().has("nombre_pc"); // 200 = el PC aceptó nuestra firma
            if (ok) aprender(r, dir);
            return ok;
        } catch (Exception e) {
            return false;
        }
    }

    /**
     * Direcciones de la casa guardadas (máx. 3), primero las de la misma red que el Wi-Fi actual (por si el PC
     * tiene otras tarjetas de red privadas, como VirtualBox).
     */
    private static List<String> direccionesCasa(Network wifi) {
        List<String> r = new ArrayList<>();
        String prueba = Almacen.prefs(app).getString("vpn_casa_prueba", "");
        if (!prueba.isEmpty()) { r.add(prueba); return r; }
        String red = wifi == null ? "" : prefijoRed(wifi);
        List<String> otras = new ArrayList<>();
        for (String d : Almacen.direcciones(app)) {
            if (!"casa".equals(Almacen.tipoRed(d))) continue;
            if (!red.isEmpty() && d.startsWith(red)) r.add(d); else otras.add(d);
        }
        r.addAll(otras);
        while (r.size() > 3) r.remove(r.size() - 1);
        return r;
    }

    /** "192.168.1." del Wi-Fi actual (los 3 primeros números de la dirección del celular), o "". */
    private static String prefijoRed(Network n) {
        LinkProperties lp = app.getSystemService(ConnectivityManager.class).getLinkProperties(n);
        if (lp == null) return "";
        for (LinkAddress a : lp.getLinkAddresses()) {
            if (a.getAddress() instanceof java.net.Inet4Address) {
                byte[] b = a.getAddress().getAddress();
                return (b[0] & 255) + "." + (b[1] & 255) + "." + (b[2] & 255) + ".";
            }
        }
        return "";
    }

    private static Network redWifi() {
        ConnectivityManager cm = app.getSystemService(ConnectivityManager.class);
        for (Network n : cm.getAllNetworks()) {
            NetworkCapabilities nc = cm.getNetworkCapabilities(n);
            if (nc != null && nc.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) && !nc.hasTransport(NetworkCapabilities.TRANSPORT_VPN)) return n;
        }
        return null;
    }

    static boolean hayVpn() {
        if (app == null) return false;
        ConnectivityManager cm = app.getSystemService(ConnectivityManager.class);
        for (Network n : cm.getAllNetworks()) {
            NetworkCapabilities nc = cm.getNetworkCapabilities(n);
            if (nc != null && nc.hasTransport(NetworkCapabilities.TRANSPORT_VPN)) return true;
        }
        return false;
    }

    /** "Huella" del Wi-Fi de la casa: puerta de enlace + red (para cuando no se puede probar directo). */
    private static String huella(Network n) {
        LinkProperties lp = app.getSystemService(ConnectivityManager.class).getLinkProperties(n);
        if (lp == null) return "";
        TreeSet<String> partes = new TreeSet<>();
        for (RouteInfo r : lp.getRoutes()) if (r.hasGateway() && r.getGateway() != null) partes.add("gw " + r.getGateway().getHostAddress());
        for (LinkAddress a : lp.getLinkAddresses()) {
            if (a.getAddress() instanceof java.net.Inet4Address) {
                byte[] b = a.getAddress().getAddress();
                partes.add("red " + (b[0] & 255) + "." + (b[1] & 255) + "." + (b[2] & 255) + "/" + a.getPrefixLength());
            }
        }
        return partes.toString();
    }

    private static void guardarHuella(Network n) {
        String hu = huella(n);
        if (!hu.equals(Almacen.prefs(app).getString("vpn_huella_casa", ""))) {
            Almacen.prefs(app).edit().putString("vpn_huella_casa", hu).apply();
            Log.i(Conexion.TAG, "VPN: huella del Wi-Fi de la casa = " + hu);
        }
    }

    private static boolean huellaCalza(Network n) {
        String g = Almacen.prefs(app).getString("vpn_huella_casa", "");
        return !g.isEmpty() && g.equals(huella(n));
    }

    // ---------------------------------------------------------------- el banco adelante

    private static void vigilarBanco() {
        long espera = BANCO_REPOSO_MS;
        try {
            boolean hace = app != null && activo(app) && opcionBanco(app) && "fuera".equals(lugar) && permisoUso(app);
            PowerManager pm = app == null ? null : app.getSystemService(PowerManager.class);
            boolean pantalla = pm != null && pm.isInteractive();
            if (hace && pantalla) {
                espera = BANCO_PANTALLA_MS;
                revisarPrimerPlano();
            } else if (bancoAdelante && (!hace || !pantalla)) {
                // se apagó la pantalla o volvimos a la casa: el banco ya no cuenta
                bancoAdelante = false;
                primerPlano = "";
                if (!pantalla) Log.i(Conexion.TAG, "VPN: pantalla apagada, el banco ya no está adelante");
                aplicar();
            }
        } catch (Exception e) {
            Log.w(Conexion.TAG, "VPN banco: " + e);
        }
        h.postDelayed(Vpn::vigilarBanco, espera);
    }

    private static void revisarPrimerPlano() {
        UsageStatsManager us = app.getSystemService(UsageStatsManager.class);
        long ahora = System.currentTimeMillis();
        long desde = bancoDesde == 0 ? ahora - 60_000 : bancoDesde;
        UsageEvents ev = us.queryEvents(desde, ahora);
        UsageEvents.Event e = new UsageEvents.Event();
        String ultimo = primerPlano;
        while (ev.hasNextEvent()) {
            ev.getNextEvent(e);
            if (e.getEventType() == UsageEvents.Event.ACTIVITY_RESUMED) ultimo = e.getPackageName();
        }
        bancoDesde = ahora - 200;
        if (ultimo.equals(primerPlano)) return;
        primerPlano = ultimo;
        boolean es = appsSinVpn(app).contains(ultimo);
        if (es != bancoAdelante) {
            bancoAdelante = es;
            Log.i(Conexion.TAG, "VPN: " + ultimo + (es ? " está adelante" : " adelante (el banco ya no)"));
            avisarPantalla();
            aplicar();
        }
    }
}
