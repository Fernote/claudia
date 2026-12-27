package cl.claude.claudia;

import android.content.Context;
import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;

import org.json.JSONArray;

import java.security.KeyStore;
import java.util.ArrayList;
import java.util.List;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/** Datos guardados: id del celular, clave (cifrada con Android Keystore), direcciones del PC y ajustes. */
final class Almacen {
    private static final String ALIAS = "claudia_clave_pc";
    private static byte[] claveCache;

    private Almacen() {}

    static SharedPreferences prefs(Context c) {
        return c.getApplicationContext().getSharedPreferences("claudia", Context.MODE_PRIVATE);
    }

    static boolean emparejado(Context c) {
        SharedPreferences p = prefs(c);
        return p.contains("id") && p.contains("clave") && !direcciones(c).isEmpty();
    }

    static String id(Context c) { return prefs(c).getString("id", ""); }
    static String nombrePc(Context c) { return prefs(c).getString("nombre_pc", "your PC"); }
    static boolean servicio(Context c) { return prefs(c).getBoolean("servicio", true); }
    static void ponerServicio(Context c, boolean si) { prefs(c).edit().putBoolean("servicio", si).apply(); }
    static int preferida(Context c) { return prefs(c).getInt("preferida", 0); }
    static void ponerPreferida(Context c, int i) { prefs(c).edit().putInt("preferida", i).apply(); }

    static List<String> direcciones(Context c) {
        List<String> r = new ArrayList<>();
        try {
            JSONArray a = new JSONArray(prefs(c).getString("direcciones", "[]"));
            for (int i = 0; i < a.length(); i++) {
                String d = limpiarDireccion(a.optString(i));
                if (!d.isEmpty() && !r.contains(d)) r.add(d);
            }
        } catch (Exception ignored) {}
        return r;
    }

    static void ponerDirecciones(Context c, List<String> dirs) {
        JSONArray a = new JSONArray();
        List<String> vistas = new ArrayList<>();
        for (String d : dirs) {
            d = limpiarDireccion(d);
            if (!d.isEmpty() && !vistas.contains(d)) { vistas.add(d); a.put(d); }
        }
        prefs(c).edit().putString("direcciones", a.toString()).putInt("preferida", 0).apply();
    }

    /**
     * 01-11: el PC dijo (en /hola, con "prueba" válida) sus direcciones actuales. Reemplaza las de la casa por las
     * nuevas (el router le cambia la IP por DHCP), y las de Tailscale si mandó alguna; deja las demás (pruebas,
     * nombres .ts.net). Solo acepta redes privadas o Tailscale. Mantiene la preferida si sigue estando.
     * Devuelve true si cambió algo.
     */
    static synchronized boolean actualizarDesdePc(Context c, List<String> delPc) {
        List<String> casa = new ArrayList<>(), ts = new ArrayList<>();
        for (String d : delPc) {
            d = limpiarDireccion(d);
            String t = d.isEmpty() ? "" : tipoRed(d);
            if ("casa".equals(t) && !casa.contains(d) && casa.size() < 4) casa.add(d);
            else if ("tailscale".equals(t) && !ts.contains(d) && ts.size() < 4) ts.add(d);
        }
        if (casa.isEmpty() && ts.isEmpty()) return false;
        List<String> antes = direcciones(c);
        List<String> nuevas = new ArrayList<>();
        if (casa.isEmpty()) { for (String d : antes) if ("casa".equals(tipoRed(d))) nuevas.add(d); }
        else nuevas.addAll(casa);
        if (ts.isEmpty()) { for (String d : antes) if ("tailscale".equals(tipoRed(d)) && !nuevas.contains(d)) nuevas.add(d); }
        else for (String d : ts) if (!nuevas.contains(d)) nuevas.add(d);
        for (String d : antes) {
            String t = tipoRed(d);
            if (!"casa".equals(t) && !"tailscale".equals(t) && !nuevas.contains(d)) nuevas.add(d);
        }
        if (nuevas.equals(antes)) return false;
        int p = preferida(c);
        String pref = p >= 0 && p < antes.size() ? antes.get(p) : "";
        ponerDirecciones(c, nuevas);
        int i = nuevas.indexOf(pref);
        ponerPreferida(c, Math.max(i, 0));
        return true;
    }

    /** "http://192.168.1.10:5060/" -> "192.168.1.10:5060"; sin puerto se agrega :5060. */
    static String limpiarDireccion(String d) {
        if (d == null) return "";
        d = d.trim();
        int i = d.indexOf("://");
        if (i >= 0) d = d.substring(i + 3);
        while (d.endsWith("/")) d = d.substring(0, d.length() - 1);
        int barra = d.indexOf('/');
        if (barra >= 0) d = d.substring(0, barra);
        d = d.replace(" ", "");
        if (d.isEmpty()) return "";
        boolean conPuerto = d.startsWith("[") ? d.contains("]:") : d.indexOf(':') > 0 && d.indexOf(':') == d.lastIndexOf(':');
        if (!conPuerto) d = d + ":5060";
        return d;
    }

    /** La red de una dirección, para mostrarla: casa, Tailscale u otra. */
    static String tipoRed(String d) {
        String h = d;
        int p = h.lastIndexOf(':');
        if (p > 0) h = h.substring(0, p);
        if (h.endsWith(".ts.net")) return "tailscale";
        String[] s = h.split("\\.");
        try {
            if (s.length == 4) {
                int a = Integer.parseInt(s[0]), b = Integer.parseInt(s[1]);
                if (a == 100 && b >= 64 && b <= 127) return "tailscale";
                if (a == 192 && b == 168 || a == 10 || a == 172 && b >= 16 && b <= 31) return "casa";
                if (a == 127) return "prueba";
            }
        } catch (NumberFormatException ignored) {}
        return "otra";
    }

    static synchronized byte[] clave(Context c) {
        if (claveCache != null) return claveCache;
        String s = prefs(c).getString("clave", null);
        if (s == null) return null;
        try {
            byte[] todo = Base64.decode(s, Base64.NO_WRAP);
            Cipher ci = Cipher.getInstance("AES/GCM/NoPadding");
            ci.init(Cipher.DECRYPT_MODE, llave(), new GCMParameterSpec(128, todo, 0, 12));
            claveCache = ci.doFinal(todo, 12, todo.length - 12);
            return claveCache;
        } catch (Exception e) {
            return null;
        }
    }

    static synchronized void guardar(Context c, String id, byte[] clave, String nombrePc, List<String> dirs) throws Exception {
        Cipher ci = Cipher.getInstance("AES/GCM/NoPadding");
        ci.init(Cipher.ENCRYPT_MODE, llave());
        byte[] iv = ci.getIV();
        byte[] ct = ci.doFinal(clave);
        byte[] todo = new byte[iv.length + ct.length];
        System.arraycopy(iv, 0, todo, 0, iv.length);
        System.arraycopy(ct, 0, todo, iv.length, ct.length);
        prefs(c).edit()
                .putString("id", id)
                .putString("clave", Base64.encodeToString(todo, Base64.NO_WRAP))
                .putString("nombre_pc", nombrePc == null || nombrePc.isEmpty() ? "your PC" : nombrePc)
                .apply();
        ponerDirecciones(c, dirs);
        claveCache = clave.clone();
    }

    static synchronized void borrar(Context c) {
        boolean serv = servicio(c);
        prefs(c).edit().clear().putBoolean("servicio", serv).apply();
        claveCache = null;
        try {
            KeyStore ks = KeyStore.getInstance("AndroidKeyStore");
            ks.load(null);
            ks.deleteEntry(ALIAS);
        } catch (Exception ignored) {}
    }

    private static SecretKey llave() throws Exception {
        KeyStore ks = KeyStore.getInstance("AndroidKeyStore");
        ks.load(null);
        if (ks.containsAlias(ALIAS)) {
            return ((KeyStore.SecretKeyEntry) ks.getEntry(ALIAS, null)).getSecretKey();
        }
        KeyGenerator kg = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
        kg.init(new KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .build());
        return kg.generateKey();
    }
}
