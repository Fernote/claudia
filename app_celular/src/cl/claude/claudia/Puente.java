package cl.claude.claudia;

import android.Manifest;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.PowerManager;
import android.provider.Settings;
import android.util.Base64;
import android.util.Log;
import android.webkit.JavascriptInterface;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Lo que la página (assets/web) le puede pedir al Java: window.Claudia.<método>. */
final class Puente {
    private final MainActivity a;
    private final ExecutorService hilos = Executors.newCachedThreadPool();

    Puente(MainActivity a) { this.a = a; }

    // ---------- información ----------

    @JavascriptInterface
    public String info() {
        JSONObject o = new JSONObject();
        try {
            o.put("emparejado", Almacen.emparejado(a));
            o.put("nombre_pc", Almacen.nombrePc(a));
            o.put("direcciones", new JSONArray(Almacen.direcciones(a)));
            o.put("servicio", Almacen.servicio(a));
            o.put("servicio_vivo", ServicioClaudia.vivo());
            o.put("conexion", new JSONObject(Conexion.estadoConexion()));
            o.put("version", a.getPackageManager().getPackageInfo(a.getPackageName(), 0).versionName);
            o.put("modelo", Build.MODEL);
            JSONObject p = new JSONObject();
            p.put("notificaciones", a.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED);
            p.put("microfono", a.checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED);
            p.put("bateria", a.getSystemService(PowerManager.class).isIgnoringBatteryOptimizations(a.getPackageName()));
            p.put("pantalla_completa", Alarma.puedePantallaCompleta(a));
            // 21-11 (1.18): lo demás que hace falta para que "¡Aquí estoy!" salga con el celular bloqueado
            p.put("canal_alarma", Alarma.canalAlarmaOk(a));
            if (Alarma.esXiaomi()) {
                Boolean bl = Alarma.permisoXiaomi(a, Alarma.OP_XIAOMI_BLOQUEO);
                Boolean fo = Alarma.permisoXiaomi(a, Alarma.OP_XIAOMI_FONDO);
                p.put("bloqueo", bl == null || fo == null ? JSONObject.NULL : (Object) (bl && fo));
            }
            o.put("xiaomi", Alarma.esXiaomi());
            o.put("permisos", p);
            o.put("cache_bytes", Chibi.tamanoCache(a));
            o.put("sonando", Reproductor.sonando());
            o.put("alarma", Alarma.activa());
            JSONObject v = new JSONObject();
            v.put("instalado", Vpn.tailscaleInstalado(a));
            v.put("activo", Vpn.activo(a));
            v.put("banco", Vpn.opcionBanco(a));
            v.put("permiso_uso", Vpn.permisoUso(a));
            v.put("lugar", Vpn.lugar());
            v.put("vpn", Vpn.hayVpn());
            v.put("apps", new JSONArray(Vpn.appsSinVpn(a)));
            o.put("vpn", v);
        } catch (Exception ignored) {}
        return o.toString();
    }

    /** Al abrir la página: info + historial + último estado + qué pidió el atajo/notificación. */
    @JavascriptInterface
    public String inicio() {
        JSONObject o = new JSONObject();
        try {
            o.put("info", new JSONObject(info()));
            o.put("historial", new JSONArray(Conexion.historialJson(a)));
            String e = Conexion.ultimoEstado();
            o.put("estado", e == null ? JSONObject.NULL : new JSONObject(e));
            o.put("accion", a.tomarAccionPendiente());
            String cambio = a.cambioPendiente();
            o.put("cambiar_pc", cambio == null ? JSONObject.NULL : new JSONObject(cambio));
            o.put("chibi_incluidas", new JSONArray(Chibi.indiceJson(a)));
        } catch (Exception ex) {
            Log.w(Conexion.TAG, "inicio: " + ex);
        }
        a.paginaLista();
        return o.toString();
    }

    // ---------- pedidos al PC ----------

    @JavascriptInterface
    public void pedir(String id, String metodo, String ruta, String cuerpo) {
        hilos.execute(() -> {
            int codigo;
            String texto;
            try {
                byte[] b = cuerpo == null || cuerpo.isEmpty() ? null : cuerpo.getBytes(StandardCharsets.UTF_8);
                Cliente.Respuesta r = Cliente.pedir(a, metodo, ruta, b, b == null ? null : "application/json; charset=utf-8", 25000);
                codigo = r.codigo;
                texto = r.texto();
                if (codigo >= 400 && !texto.trim().startsWith("{")) texto = "{\"error\":" + JSONObject.quote(r.error()) + "}";
            } catch (Exception e) {
                codigo = -1;
                texto = "{\"error\":\"No encuentro el PC.\"}";
            }
            a.js("respuesta(" + JSONObject.quote(id) + "," + codigo + "," + JSONObject.quote(texto) + ")");
        });
    }

    /** 18-12: botón "Encender a Claudia": POST /despertar firmado al despertador (puerto 5061). */
    @JavascriptInterface
    public void despertar(String id) {
        hilos.execute(() -> {
            int codigo;
            String texto;
            try {
                Cliente.Respuesta r = Cliente.despertar(a, 5061);
                codigo = r.codigo;
                texto = r.texto();
                if (codigo >= 400 && !texto.trim().startsWith("{")) texto = "{\"error\":" + JSONObject.quote(r.error()) + "}";
            } catch (Exception e) {
                codigo = -1;
                texto = "{\"error\":\"No encuentro el despertador de Claudia.\"}";
            }
            a.js("respuesta(" + JSONObject.quote(id) + "," + codigo + "," + JSONObject.quote(texto) + ")");
        });
    }

    @JavascriptInterface
    public void emparejar(String direccion, String codigo) {
        hilos.execute(() -> {
            JSONObject res = new JSONObject();
            try {
                String dir = Almacen.limpiarDireccion(direccion);
                Cliente.Respuesta r = Cliente.emparejar(a, dir, codigo.trim(), Build.MODEL);
                if (r.codigo != 200) {
                    res.put("ok", false);
                    res.put("error", r.codigo == 404 ? "That address isn't Claudia's. Check it." : r.error());
                } else {
                    JSONObject o = r.json();
                    String id = o.optString("id", "");
                    byte[] clave = Base64.decode(o.optString("clave", ""), Base64.DEFAULT);
                    if (id.isEmpty() || clave.length < 16) throw new Exception("respuesta incompleta");
                    List<String> dirs = new ArrayList<>();
                    JSONArray ds = o.optJSONArray("direcciones");
                    if (ds != null) for (int i = 0; i < ds.length(); i++) dirs.add(ds.optString(i));
                    List<String> limpias = new ArrayList<>();
                    for (String d : dirs) limpias.add(Almacen.limpiarDireccion(d));
                    if (!limpias.contains(dir)) dirs.add(0, dir);
                    Almacen.guardar(a, id, clave, o.optString("nombre_pc", "your PC"), dirs);
                    Cliente.direccionActual = dir;
                    int pos = Almacen.direcciones(a).indexOf(dir);
                    if (pos > 0) Almacen.ponerPreferida(a, pos);
                    a.trasEmparejar();
                    res.put("ok", true);
                    res.put("nombre_pc", Almacen.nombrePc(a));
                }
            } catch (java.io.IOException e) {
                try {
                    res.put("ok", false);
                    res.put("error", "Couldn't reach the PC at that address. Check that the phone is on the same Wi-Fi and that Claudia is running.");
                } catch (Exception ignored) {}
            } catch (Exception e) {
                try { res.put("ok", false); res.put("error", "Could not connect: " + e.getMessage()); } catch (Exception ignored) {}
            }
            a.nativo("emparejado", res.toString());
        });
    }

    @JavascriptInterface
    public void aceptarCambio(boolean si) { a.aplicarCambioPendiente(si); }

    // ---------- micrófono y voz ----------

    @JavascriptInterface
    public boolean tieneMicrofono() {
        return a.checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED;
    }

    @JavascriptInterface
    public void grabar() {
        if (!tieneMicrofono()) {
            a.runOnUiThread(() -> a.pedirPermisos(new String[]{Manifest.permission.RECORD_AUDIO}));
            a.nativo("grabando", "{\"ok\":false,\"error\":\"Necesito permiso para usar el micrófono.\"}");
            return;
        }
        Reproductor.callar();
        try {
            Grabadora.empezar(a, () -> soltar(false));
            a.nativo("grabando", "{\"ok\":true}");
        } catch (Exception e) {
            Log.w(Conexion.TAG, "grabar: " + e);
            a.nativo("grabando", "{\"ok\":false,\"error\":\"No pude usar el micrófono.\"}");
        }
    }

    @JavascriptInterface
    public void soltar(boolean cancelar) {
        if (cancelar) {
            Grabadora.cancelar();
            a.nativo("voz", "{\"ok\":false,\"cancelado\":true}");
            return;
        }
        final String tipo = Grabadora.tipo();
        final File f = Grabadora.terminar();
        if (f == null) {
            a.nativo("voz", "{\"ok\":false,\"corto\":true,\"error\":\"Muy corto: mantén apretado mientras hablas.\"}");
            return;
        }
        a.nativo("enviando_voz", "{}");
        hilos.execute(() -> {
            JSONObject res = new JSONObject();
            try {
                byte[] datos;
                try (FileInputStream in = new FileInputStream(f)) { datos = Cliente.leerTodo(in); }
                f.delete();
                Cliente.Respuesta r = Cliente.pedir(a, "POST", "/voz", datos, tipo, 45000);
                if (r.codigo == 200) {
                    JSONObject o = r.json();
                    res.put("ok", true);
                    res.put("texto", o.optString("texto", ""));
                    res.put("turno", o.optLong("turno", 0));
                    res.put("bytes", datos.length);
                } else {
                    res.put("ok", false);
                    res.put("error", r.error());
                }
            } catch (Exception e) {
                try { res.put("ok", false); res.put("error", "Could not send the audio: can't find the PC."); } catch (Exception ignored) {}
            }
            a.nativo("voz", res.toString());
        });
    }

    @JavascriptInterface
    public void callar() { Reproductor.callar(); }

    // ---------- ajustes ----------

    @JavascriptInterface
    public void ponerServicio(boolean si) {
        Almacen.ponerServicio(a, si);
        if (si) ServicioClaudia.arrancar(a); else ServicioClaudia.detener(a);
    }

    @JavascriptInterface
    public void ponerDirecciones(String json) {
        try {
            JSONArray arr = new JSONArray(json);
            List<String> l = new ArrayList<>();
            for (int i = 0; i < arr.length(); i++) l.add(arr.optString(i));
            Almacen.ponerDirecciones(a, l);
            Conexion.despertar();
        } catch (Exception ignored) {}
    }

    @JavascriptInterface
    public void reconectar() { Conexion.despertar(); }

    @JavascriptInterface
    public void pedirPermisosBasicos() {
        a.runOnUiThread(() -> a.pedirPermisos(new String[]{Manifest.permission.POST_NOTIFICATIONS, Manifest.permission.RECORD_AUDIO}));
    }

    @JavascriptInterface
    public void pedirNotificaciones() {
        a.runOnUiThread(() -> a.pedirPermisos(new String[]{Manifest.permission.POST_NOTIFICATIONS}));
    }

    @JavascriptInterface
    public void pedirBateria() {
        a.runOnUiThread(() -> {
            try {
                a.startActivity(new Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,
                        Uri.parse("package:" + a.getPackageName())));
            } catch (Exception e) {
                abrirAjustesApp();
            }
        });
    }

    @JavascriptInterface
    public void pedirPantallaCompleta() {
        a.runOnUiThread(() -> {
            try {
                a.startActivity(new Intent(Settings.ACTION_MANAGE_APP_USE_FULL_SCREEN_INTENT,
                        Uri.parse("package:" + a.getPackageName())));
            } catch (Exception e) {
                abrirAjustesApp();
            }
        });
    }

    /** 21-11 (1.18): Xiaomi/HyperOS: abre la pantalla de permisos propia de Xiaomi de esta app (ahí están
     *  "Mostrar en pantalla de bloqueo" y "Mostrar ventanas emergentes mientras se ejecuta en segundo plano").
     *  Si no existe, los ajustes normales de la app. */
    @JavascriptInterface
    public void pedirBloqueo() {
        a.runOnUiThread(() -> {
            String pkg = a.getPackageName();
            Intent[] opciones = {
                    new Intent("miui.intent.action.APP_PERM_EDITOR").setClassName("com.miui.securitycenter",
                            "com.miui.permcenter.permissions.PermissionsEditorActivity").putExtra("extra_pkgname", pkg),
                    new Intent("miui.intent.action.APP_PERM_EDITOR").setClassName("com.miui.securitycenter",
                            "com.miui.permcenter.permissions.AppPermissionsEditorActivity").putExtra("extra_pkgname", pkg),
                    new Intent("miui.intent.action.APP_PERM_EDITOR").putExtra("extra_pkgname", pkg),
            };
            for (Intent i : opciones) {
                try { a.startActivity(i); return; } catch (Exception ignored) {}
            }
            abrirAjustesApp();
        });
    }

    /** 21-11 (1.18): ajustes del canal "Encontrar mi celular" (si quedó con importancia baja o los avisos apagados). */
    @JavascriptInterface
    public void pedirCanalAlarma() {
        a.runOnUiThread(() -> {
            try {
                boolean avisos = a.getSystemService(android.app.NotificationManager.class).areNotificationsEnabled();
                Intent i = avisos
                        ? new Intent(Settings.ACTION_CHANNEL_NOTIFICATION_SETTINGS)
                            .putExtra(Settings.EXTRA_CHANNEL_ID, Notificaciones.CANAL_ALARMA)
                        : new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS);
                i.putExtra(Settings.EXTRA_APP_PACKAGE, a.getPackageName());
                a.startActivity(i);
            } catch (Exception e) {
                abrirAjustesApp();
            }
        });
    }

    /** 16-11 (1.13): botón "Abrir Claude (control de la terminal)". Abre la app oficial de Claude (com.anthropic.claude,
     *  declarada en <queries> del manifiesto) si está instalada; si no, https://claude.ai/code en el navegador.
     *  Devuelve "app", "web" o "" (no se pudo). Ahí se ve la sesión que el PC comparte con /remote-control. */
    @JavascriptInterface
    public String abrirClaude() {
        Intent app = null;
        try { app = a.getPackageManager().getLaunchIntentForPackage("com.anthropic.claude"); } catch (Exception ignored) {}
        final Intent i = app != null ? app
                : new Intent(Intent.ACTION_VIEW, Uri.parse("https://claude.ai/code")).addCategory(Intent.CATEGORY_BROWSABLE);
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        a.runOnUiThread(() -> {
            try { a.startActivity(i); } catch (Exception e) { Log.i(Conexion.TAG, "No pude abrir Claude: " + e); }
        });
        return app != null ? "app" : "web";
    }

    /** 19-11 (1.15): botón "Copiar" del mensaje completo. Solo texto (máx. 100 000 caracteres). */
    @JavascriptInterface
    public boolean copiar(String texto) {
        if (texto == null || texto.length() > 100000) return false;
        a.runOnUiThread(() -> {
            try {
                android.content.ClipboardManager cm = (android.content.ClipboardManager) a.getSystemService(android.content.Context.CLIPBOARD_SERVICE);
                if (cm != null) cm.setPrimaryClip(android.content.ClipData.newPlainText("Claudia", texto));
            } catch (Exception e) {
                Log.i(Conexion.TAG, "No pude copiar: " + e);
            }
        });
        return true;
    }

    /** 11-11 (1.6, apartado Ofertas): abre el enlace de una tienda en el navegador. Solo http/https. */
    @JavascriptInterface
    public boolean abrirEnlace(String url) {
        if (url == null || url.length() > 600) return false;
        Uri u;
        try { u = Uri.parse(url.trim()); } catch (Exception e) { return false; }
        String esq = u.getScheme() == null ? "" : u.getScheme().toLowerCase();
        if (!("https".equals(esq) || "http".equals(esq)) || u.getHost() == null || u.getHost().isEmpty()) return false;
        a.runOnUiThread(() -> {
            try {
                Intent i = new Intent(Intent.ACTION_VIEW, u);
                i.addCategory(Intent.CATEGORY_BROWSABLE);
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                a.startActivity(i);
            } catch (Exception e) {
                Log.i(Conexion.TAG, "No pude abrir el enlace: " + e);
            }
        });
        return true;
    }

    @JavascriptInterface
    public boolean tieneInfrarrojo() { return Ventilador.tieneEmisor(a); }

    /** 16-11 (1.13): pantalla siempre prendida mientras la app busca SOLA la señal del ventilador (con la pantalla
     *  apagada el WebView detiene sus temporizadores y la búsqueda se quedaría quieta). */
    @JavascriptInterface
    public void pantallaEncendida(boolean si) {
        a.runOnUiThread(() -> {
            if (si) a.getWindow().addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            else a.getWindow().clearFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        });
    }

    /** 15-11 (1.12): botón del ventilador con la señal que guardó el PC (GET /ventilador, la app la tiene en caché):
     *  {"f": 38000, "p": [duraciones]} -> se transmite UNA vez desde el celular (no necesita al PC). */
    @JavascriptInterface
    public String ventilador(String senalJson) {
        JSONObject o = new JSONObject();
        try {
            JSONObject s = new JSONObject(senalJson == null ? "{}" : senalJson);
            String motivo = Ventilador.enviar(a, s.optInt("f", 38000), Ventilador.patron(s.optJSONArray("p")), 1, 0);
            o.put("ok", motivo.isEmpty());
            if ("sin_emisor".equals(motivo)) o.put("error", "This phone has no infrared emitter.");
            else if ("senal".equals(motivo)) o.put("error", "The saved signal doesn't work: search for the signal again.");
            else if (!motivo.isEmpty()) o.put("error", "Could not send the signal to the fan.");
        } catch (Exception e) {
            try { o.put("ok", false); o.put("error", "Could not send the signal to the fan."); } catch (Exception ignored) {}
        }
        return o.toString();
    }

    @JavascriptInterface
    public void abrirAjustesApp() {
        a.runOnUiThread(() -> a.startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                Uri.parse("package:" + a.getPackageName()))));
    }

    @JavascriptInterface
    public void ponerVpnAuto(boolean si) { Vpn.ponerActivo(a, si); }

    @JavascriptInterface
    public void ponerVpnBanco(boolean si) { Vpn.ponerOpcionBanco(a, si); }

    @JavascriptInterface
    public void pedirPermisoUso() {
        a.runOnUiThread(() -> {
            try {
                a.startActivity(new Intent(Settings.ACTION_USAGE_ACCESS_SETTINGS, Uri.parse("package:" + a.getPackageName())));
            } catch (Exception e) {
                try { a.startActivity(new Intent(Settings.ACTION_USAGE_ACCESS_SETTINGS)); } catch (Exception ignored) {}
            }
        });
    }

    @JavascriptInterface
    public void probarAlarma() { Alarma.iniciar(a, 0, 6000); }

    @JavascriptInterface
    public String borrarImagenes() {
        long b = Chibi.borrarCache(a);
        return String.valueOf(b);
    }

    @JavascriptInterface
    public void borrarHistorial() { Conexion.borrarHistorial(a); }

    @JavascriptInterface
    public void desemparejar() {
        ServicioClaudia.detener(a);
        Almacen.borrar(a);
        Chibi.borrarCache(a);
        Conexion.reiniciar();
    }

    @JavascriptInterface
    public void vibrarCorto() { a.vibrarCorto(); }

    @JavascriptInterface
    public void salir() { a.runOnUiThread(() -> a.moveTaskToBack(true)); }

    // ---------- 1.24 (29-11): huella o PIN del celular para "Consolas" ----------
    // BiometricPrompt del sistema: huella (fuerte) o, si no, el PIN/patrón del teléfono. Si el celular no tiene bloqueo,
    // falla (ok=false): sin bloqueo no se entra a las consolas. Responde con alNativo("huella", {id, ok, error}).
    @JavascriptInterface
    public void huella(String id, String titulo, String detalle) {
        a.runOnUiThread(() -> {
            try {
                android.hardware.biometrics.BiometricPrompt bp = new android.hardware.biometrics.BiometricPrompt.Builder(a)
                    .setTitle(titulo == null || titulo.isEmpty() ? "Claudia" : titulo)
                    .setSubtitle(detalle == null ? "" : detalle)
                    .setAllowedAuthenticators(android.hardware.biometrics.BiometricManager.Authenticators.BIOMETRIC_STRONG
                        | android.hardware.biometrics.BiometricManager.Authenticators.DEVICE_CREDENTIAL)
                    .build();
                bp.authenticate(new android.os.CancellationSignal(), a.getMainExecutor(),
                    new android.hardware.biometrics.BiometricPrompt.AuthenticationCallback() {
                        @Override
                        public void onAuthenticationSucceeded(android.hardware.biometrics.BiometricPrompt.AuthenticationResult r) {
                            huellaResultado(id, true, "");
                        }

                        @Override
                        public void onAuthenticationError(int codigo, CharSequence msg) {
                            huellaResultado(id, false, msg == null ? "" : msg.toString());
                        }
                    });
            } catch (Exception e) {
                huellaResultado(id, false, "This phone has no fingerprint or PIN to confirm.");
            }
        });
    }

    // ---------- 1.33 (02-12): HUELLA para lo muy delicado (Huella.java + huella_celular.py del PC) ----------
    @JavascriptInterface
    public String huellaEstado() {
        JSONObject o = new JSONObject();
        try {
            o.put("puede", Huella.puede(a));
            o.put("llave", Huella.hayLlave());
        } catch (Exception ignored) {}
        return o.toString();
    }

    /** Crea la llave y la prueba (firma del texto de registro con la huella). alNativo("huella_registro", {id, ok, llave, prueba | error}). */
    @JavascriptInterface
    public void huellaRegistrar(String id) {
        a.runOnUiThread(() -> {
            if (!Huella.puede(a)) { huellaListo("huella_registro", id, null, "This phone has no fingerprint set up (Phone Settings > Security)."); return; }
            final String llave;
            try {
                llave = Huella.crearLlave();
            } catch (Exception e) {
                huellaListo("huella_registro", id, null, "Could not create the key: " + e.getMessage());
                return;
            }
            Huella.firmar(a, "Register your fingerprint in Claudia", "To confirm very sensitive things from the app", "",
                Huella.PREFIJO_REGISTRO + "\n" + llave, r -> {
                    try {
                        if (r.optBoolean("ok")) {
                            r.put("llave", llave);
                            r.put("prueba", r.optString("firma"));
                            r.remove("firma");
                        } else {
                            Huella.borrar();
                        }
                    } catch (Exception ignored) {}
                    huellaListo("huella_registro", id, r, null);
                });
        });
    }

    /** Firma un desafío del PC con la huella. alNativo("huella_firma", {id, ok, firma | error}). */
    @JavascriptInterface
    public void huellaFirmar(String id, String desafio, String clase, String accion, String monto, String vence, String detalle) {
        String msg = Huella.mensaje(desafio, clase, accion, monto, vence);
        Huella.firmar(a, "Claudia wants to do something sensitive", accion, detalle, msg, r -> huellaListo("huella_firma", id, r, null));
    }

    @JavascriptInterface
    public void huellaBorrar() { Huella.borrar(); }

    // ---------- 1.34 (02-12): "Teclado y mouse" (ControlRemoto.java + control_remoto.py del PC) ----------
    // La sesión se abre antes con POST /control/abrir (huella); aquí solo el WebSocket. alNativo("control", {...}).
    @JavascriptInterface
    public void controlConectar() { ControlRemoto.conectar(a); }

    @JavascriptInterface
    public void controlEnviar(String json) { ControlRemoto.enviar(json); }

    @JavascriptInterface
    public void controlCerrar() { ControlRemoto.cerrar(); }

    /** 1.35: "Terminar" o la sesión del PC se acabó: cierra y suelta la dirección fija de la sesión. */
    @JavascriptInterface
    public void controlTerminar() { ControlRemoto.terminar(); }

    @JavascriptInterface
    public boolean controlConectado() { return ControlRemoto.conectado(); }

    // ---------- 1.38 (09-12): pasar archivos (Archivos.java). Resultado por alNativo("archivos", {...}). ----------
    @JavascriptInterface
    public void archivosElegir(double maxMb) {
        if (maxMb > 0) Archivos.maxBytes = (long) (maxMb * 1024 * 1024);
        a.runOnUiThread(() -> Archivos.elegir(a));
    }

    @JavascriptInterface
    public void archivosBajar(String nombre, double maxMb) {
        if (maxMb > 0) Archivos.maxBytes = (long) (maxMb * 1024 * 1024);
        if (nombre != null && !nombre.isEmpty()) Archivos.bajar(a, nombre);
    }

    private void huellaListo(String tipo, String id, JSONObject r, String error) {
        try {
            if (r == null) {
                r = new JSONObject();
                r.put("ok", false);
                r.put("error", error == null ? "" : error);
            }
            r.put("id", id);
        } catch (Exception ignored) {}
        a.nativo(tipo, r.toString());
    }

    private void huellaResultado(String id, boolean ok, String error) {
        JSONObject o = new JSONObject();
        try {
            o.put("id", id);
            o.put("ok", ok);
            o.put("error", error);
        } catch (Exception e) { /* nada */ }
        a.nativo("huella", o.toString());
    }
}
