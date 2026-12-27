package cl.claude.claudia;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;

/**
 * Solo para pruebas por adb (protegida con el permiso DUMP: ninguna otra app puede abrirla).
 * adb shell am start -n cl.claude.claudia/.EmparejarAdb --es direccion 127.0.0.1:5061 --es id X --es clave BASE64
 * Pasa los datos a la pantalla principal marcados como confiables (empareja sin preguntar).
 */
public class EmparejarAdb extends Activity {
    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        // Ajustes sueltos por adb (sin volver a emparejar):
        //   --es apps_sin_vpn com.miui.calculator     apps que apagan la VPN mientras están adelante
        //   --es agregar_direccion 100.x.y.z:5060      suma una dirección del PC (queda al final)
        //   --es preferir 100.x.y.z:5060               probar primero esa dirección
        //   --es casa_prueba 192.168.1.250:5060        dirección de casa de mentira para simular "fuera" ("" = quitar)
        Intent in = getIntent();
        boolean algo = false;
        String apps = in.getStringExtra("apps_sin_vpn");
        if (apps != null) {
            java.util.List<String> l = new java.util.ArrayList<>();
            for (String p : apps.split(",")) if (!p.trim().isEmpty()) l.add(p.trim());
            Vpn.ponerAppsSinVpn(this, l);
            algo = true;
        }
        String nueva = in.getStringExtra("agregar_direccion");
        if (nueva != null && Almacen.emparejado(this)) {
            java.util.List<String> d = Almacen.direcciones(this);
            String limpia = Almacen.limpiarDireccion(nueva);
            if (!d.contains(limpia)) d.add(limpia);
            int pref = Almacen.preferida(this);
            Almacen.ponerDirecciones(this, d);
            Almacen.ponerPreferida(this, pref);
            android.util.Log.i(Conexion.TAG, "adb: direcciones = " + d);
            algo = true;
        }
        String pref = in.getStringExtra("preferir");
        if (pref != null) {
            int i = Almacen.direcciones(this).indexOf(Almacen.limpiarDireccion(pref));
            if (i >= 0) Almacen.ponerPreferida(this, i);
            algo = true;
        }
        String casa = in.getStringExtra("casa_prueba");
        if (casa != null) {
            Almacen.prefs(this).edit().putString("vpn_casa_prueba", casa.trim()).apply();
            android.util.Log.i(Conexion.TAG, "adb: casa de prueba = '" + casa.trim() + "'");
            algo = true;
        }
        if (algo) {
            Vpn.iniciar(this);
            Vpn.revisar("ajuste por adb");
            Conexion.despertar();
            if (in.getStringExtra("clave") == null) { finish(); return; }
        }
        Intent i = new Intent(this, MainActivity.class);
        if (getIntent().getExtras() != null) i.putExtras(getIntent().getExtras());
        i.putExtra(MainActivity.EXTRA_CONFIABLE, MainActivity.tokenAdb());
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        startActivity(i);
        finish();
    }
}
