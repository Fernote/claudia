package cl.claude.claudia;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.os.VibratorManager;
import android.util.Base64;
import android.util.Log;
import android.webkit.ConsoleMessage;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.InputStream;
import java.security.SecureRandom;
import java.util.Collections;
import java.util.HashMap;
import java.util.Map;

/** Pantalla principal: una WebView con la interfaz propia (assets/web), servida en https://claudia.app/ sin internet. */
public class MainActivity extends Activity {
    static final String ACCION_HABLAR = "cl.claude.claudia.HABLAR";
    static final String ACCION_ESCRIBIR = "cl.claude.claudia.ESCRIBIR";
    static final String ACCION_BOTONES = "cl.claude.claudia.BOTONES";
    static final String ACCION_BUZON = "cl.claude.claudia.BUZON";   // 15-11 tarde (1.11): notificación del buzón
    static final String EXTRA_CONFIABLE = "confiable_adb";
    private static final String HOST = "claudia.app";
    private static String token;

    private final Handler ui = new Handler(Looper.getMainLooper());
    private WebView web;
    private boolean lista;
    private String accionPendiente;
    private String cambioPendiente;
    private final Conexion.Oyente oyente = (tipo, json) -> nativo(tipo, json);

    static synchronized String tokenAdb() {
        if (token == null) {
            byte[] b = new byte[16];
            new SecureRandom().nextBytes(b);
            token = Cliente.hex(b);
        }
        return token;
    }

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().setStatusBarColor(0xFF0E1A1F);
        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor("#0E1A1F"));
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setMediaPlaybackRequiresUserGesture(true);
        s.setSupportZoom(false);
        s.setCacheMode(WebSettings.LOAD_NO_CACHE);
        web.setOverScrollMode(WebView.OVER_SCROLL_NEVER);
        web.setLongClickable(false);
        web.setOnLongClickListener(v -> true);
        web.setHapticFeedbackEnabled(false);
        web.addJavascriptInterface(new Puente(this), "Claudia");
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onConsoleMessage(ConsoleMessage m) {
                Log.i(Conexion.TAG, "web: " + m.message() + " (" + m.lineNumber() + ")");
                return true;
            }
        });
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                return !HOST.equals(r.getUrl().getHost()); // nunca abre páginas de afuera
            }

            @Override
            public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
                return servir(r.getUrl());
            }
        });
        setContentView(web);
        Conexion.oyentes.add(oyente);
        leerIntent(getIntent());
        web.loadUrl("https://" + HOST + "/index.html");
        ServicioClaudia.arrancar(this);
    }

    private WebResourceResponse servir(Uri u) {
        if (!HOST.equals(u.getHost())) return vacia(403);
        String p = u.getPath();
        if (p == null || p.equals("/")) p = "/index.html";
        if (p.startsWith("/chibi/")) {
            int w = 360;
            try { w = Math.max(64, Math.min(512, Integer.parseInt(u.getQueryParameter("w")))); } catch (Exception ignored) {}
            Chibi.Imagen im = Chibi.obtener(this, p.substring(7), w);
            if (im == null) return vacia(404);
            WebResourceResponse r = new WebResourceResponse(im.tipo, null, new ByteArrayInputStream(im.datos));
            Map<String, String> h = new HashMap<>();
            h.put("Cache-Control", "max-age=86400");
            r.setResponseHeaders(h);
            return r;
        }
        if (p.contains("..")) return vacia(403);
        try {
            InputStream in = getAssets().open("web" + p);
            return new WebResourceResponse(mime(p), "utf-8", in);
        } catch (Exception e) {
            return vacia(404);
        }
    }

    private static WebResourceResponse vacia(int codigo) {
        return new WebResourceResponse("text/plain", "utf-8", codigo, codigo == 404 ? "No existe" : "No permitido",
                Collections.emptyMap(), new ByteArrayInputStream(new byte[0]));
    }

    private static String mime(String p) {
        if (p.endsWith(".html")) return "text/html";
        if (p.endsWith(".css")) return "text/css";
        if (p.endsWith(".js")) return "application/javascript";
        if (p.endsWith(".svg")) return "image/svg+xml";
        if (p.endsWith(".webp")) return "image/webp";
        if (p.endsWith(".png")) return "image/png";
        if (p.endsWith(".json")) return "application/json";
        return "application/octet-stream";
    }

    // ---------- intents: atajos, notificación, emparejar por adb ----------

    @Override
    protected void onActivityResult(int pedido, int resultado, Intent datos) {   // 1.38: selector de archivos
        super.onActivityResult(pedido, resultado, datos);
        if (pedido == Archivos.PEDIDO_ELEGIR) {
            if (resultado == RESULT_OK) Archivos.elegidos(this, datos);
            else nativo("archivos", "{\"fase\":\"nada\"}");
        }
    }

    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        setIntent(i);
        leerIntent(i);
        if (lista) {
            String acc = tomarAccionPendiente();
            if (!acc.isEmpty()) nativo("accion", "{\"accion\":" + JSONObject.quote(acc) + "}");
            if (cambioPendiente != null) nativo("cambiar_pc", cambioPendiente);
        }
    }

    private void leerIntent(Intent i) {
        if (i == null) return;
        String act = i.getAction();
        if (ACCION_HABLAR.equals(act)) accionPendiente = "hablar";
        else if (ACCION_ESCRIBIR.equals(act)) accionPendiente = "escribir";
        else if (ACCION_BOTONES.equals(act)) accionPendiente = "botones";
        else if (ACCION_BUZON.equals(act)) accionPendiente = "buzon";
        String dir = i.getStringExtra("direccion");
        String id = i.getStringExtra("id");
        String clave = i.getStringExtra("clave");
        if (dir != null && id != null && clave != null) {
            boolean confiable = tokenAdb().equals(i.getStringExtra(EXTRA_CONFIABLE));
            JSONObject o = new JSONObject();
            try {
                o.put("direccion", dir);
                o.put("id", id);
                o.put("clave", clave);
                o.put("nombre_pc", i.getStringExtra("nombre_pc") == null ? "your PC" : i.getStringExtra("nombre_pc"));
            } catch (Exception ignored) {}
            // Sin emparejar o desde adb (EmparejarAdb): directo. Si ya estaba emparejado, la página pregunta.
            if (confiable || !Almacen.emparejado(this)) aplicarCambio(o.toString());
            else cambioPendiente = o.toString();
            i.removeExtra("clave");
        }
    }

    String tomarAccionPendiente() {
        String a = accionPendiente == null ? "" : accionPendiente;
        accionPendiente = null;
        return a;
    }

    String cambioPendiente() { return cambioPendiente; }

    void aplicarCambioPendiente(boolean si) {
        String c = cambioPendiente;
        cambioPendiente = null;
        if (si && c != null) {
            aplicarCambio(c);
            nativo("emparejado", "{\"ok\":true,\"nombre_pc\":" + JSONObject.quote(Almacen.nombrePc(this)) + "}");
        }
    }

    private void aplicarCambio(String json) {
        try {
            JSONObject o = new JSONObject(json);
            byte[] clave = Base64.decode(o.getString("clave"), Base64.DEFAULT);
            Almacen.guardar(this, o.getString("id"), clave, o.optString("nombre_pc", "your PC"),
                    Collections.singletonList(o.getString("direccion")));
            Log.i(Conexion.TAG, "Emparejado por adb con " + o.getString("direccion"));
            trasEmparejar();
        } catch (Exception e) {
            Log.w(Conexion.TAG, "No pude emparejar con los datos de adb: " + e);
        }
    }

    void trasEmparejar() {
        Conexion.reiniciar();
        ui.post(() -> ServicioClaudia.arrancar(this));
    }

    // ---------- comunicación con la página ----------

    void paginaLista() { lista = true; }

    void js(String codigo) {
        ui.post(() -> { if (web != null) web.evaluateJavascript(codigo, null); });
    }

    void nativo(String tipo, String json) {
        js("window.alNativo&&window.alNativo(" + JSONObject.quote(tipo) + "," + JSONObject.quote(json) + ")");
    }

    void pedirPermisos(String[] p) {
        requestPermissions(p, 7);
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] p, int[] r) {
        super.onRequestPermissionsResult(code, p, r);
        nativo("permisos", "{}");
    }

    void vibrarCorto() {
        try {
            Vibrator v = getSystemService(VibratorManager.class).getDefaultVibrator();
            v.vibrate(VibrationEffect.createPredefined(VibrationEffect.EFFECT_CLICK));
        } catch (Exception ignored) {}
    }

    @Override
    protected void onResume() {
        super.onResume();
        Conexion.usar(this, "pantalla", true);
        Conexion.despertar();
        Vpn.iniciar(this);
        if (lista) nativo("volvi", "{}");
    }

    @Override
    protected void onPause() {
        if (Grabadora.grabando()) {
            Grabadora.cancelar();
            nativo("voz", "{\"ok\":false,\"cancelado\":true}");
        }
        Conexion.usar(this, "pantalla", false);
        if (lista) nativo("me_fui", "{}");   // 16-11 (1.13): la pestaña PC deja de preguntar cada 5 s
        super.onPause();
    }

    @Override
    public void onBackPressed() {
        if (web == null || !lista) { super.onBackPressed(); return; }
        web.evaluateJavascript("window.atras?window.atras():false", v -> {
            if (!"true".equals(v)) moveTaskToBack(true);
        });
    }

    @Override
    protected void onDestroy() {
        Conexion.oyentes.remove(oyente);
        if (web != null) { web.destroy(); web = null; }
        super.onDestroy();
    }
}
