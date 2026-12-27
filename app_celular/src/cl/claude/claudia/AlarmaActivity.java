package cl.claude.claudia;

import android.app.Activity;
import android.graphics.BitmapFactory;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.view.animation.Animation;
import android.view.animation.ScaleAnimation;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.io.InputStream;
import java.lang.ref.WeakReference;

/** Pantalla completa (también sobre la pantalla de bloqueo) con el botón grande "Ya lo encontré". */
public class AlarmaActivity extends Activity {
    private static WeakReference<AlarmaActivity> actual = new WeakReference<>(null);
    private final Handler ui = new Handler(Looper.getMainLooper());
    private TextView cuenta;

    static void cerrar() {
        new Handler(Looper.getMainLooper()).post(() -> {
            AlarmaActivity a = actual.get();
            if (a != null && !a.isFinishing()) a.finish();
        });
    }

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        if (!Alarma.activa()) { finish(); return; }
        actual = new WeakReference<>(this);
        setShowWhenLocked(true);
        setTurnScreenOn(true);
        // 21-11 (1.18): también las marcas antiguas; algunas capas de Xiaomi solo hacen caso a estas.
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON
                | WindowManager.LayoutParams.FLAG_SHOW_WHEN_LOCKED
                | WindowManager.LayoutParams.FLAG_TURN_SCREEN_ON);
        float d = getResources().getDisplayMetrics().density;

        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        l.setGravity(Gravity.CENTER);
        l.setPadding((int) (24 * d), (int) (24 * d), (int) (24 * d), (int) (24 * d));
        GradientDrawable fondo = new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM,
                new int[]{0xFF0E1A1F, 0xFF123A40, 0xFF0E1A1F});
        l.setBackground(fondo);

        TextView titulo = new TextView(this);
        titulo.setText("Here I am!");
        titulo.setTextColor(0xFF39C5BB);
        titulo.setTextSize(40);
        titulo.setTypeface(Typeface.DEFAULT_BOLD);
        titulo.setGravity(Gravity.CENTER);
        l.addView(titulo);

        ImageView claudia = new ImageView(this);
        try (InputStream in = getAssets().open("chibi/claude/escuchando.webp")) {
            claudia.setImageBitmap(BitmapFactory.decodeStream(in));
        } catch (Exception ignored) {}
        claudia.setAdjustViewBounds(true);
        LinearLayout.LayoutParams lpm = new LinearLayout.LayoutParams((int) (240 * d), (int) (240 * d));
        lpm.topMargin = (int) (12 * d);
        l.addView(claudia, lpm);
        ScaleAnimation latido = new ScaleAnimation(1f, 1.06f, 1f, 1.06f,
                Animation.RELATIVE_TO_SELF, 0.5f, Animation.RELATIVE_TO_SELF, 0.9f);
        latido.setDuration(450);
        latido.setRepeatMode(Animation.REVERSE);
        latido.setRepeatCount(Animation.INFINITE);
        claudia.startAnimation(latido);

        TextView sub = new TextView(this);
        sub.setText("Claudia is ringing your phone so you can find it.");
        sub.setTextColor(0xFFD8F3F0);
        sub.setTextSize(18);
        sub.setGravity(Gravity.CENTER);
        sub.setPadding(0, (int) (12 * d), 0, (int) (28 * d));
        l.addView(sub);

        TextView boton = new TextView(this);
        boton.setText("Found it");
        boton.setTextColor(Color.WHITE);
        boton.setTextSize(28);
        boton.setTypeface(Typeface.DEFAULT_BOLD);
        boton.setGravity(Gravity.CENTER);
        GradientDrawable fb = new GradientDrawable();
        fb.setColor(0xFFE12885);
        fb.setCornerRadius(48 * d);
        boton.setBackground(fb);
        boton.setElevation(8 * d);
        boton.setOnClickListener(v -> { Alarma.parar(this, true); finish(); });
        LinearLayout.LayoutParams lpb = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, (int) (110 * d));
        l.addView(boton, lpb);

        cuenta = new TextView(this);
        cuenta.setTextColor(0xFF8FB8B4);
        cuenta.setTextSize(15);
        cuenta.setGravity(Gravity.CENTER);
        cuenta.setPadding(0, (int) (16 * d), 0, 0);
        l.addView(cuenta);

        setContentView(l);
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LAYOUT_STABLE);
        tic();
    }

    private void tic() {
        if (isFinishing()) return;
        if (!Alarma.activa()) { finish(); return; }
        long resta = Math.max(0, (Alarma.inicio() + Alarma.duracion() - System.currentTimeMillis()) / 1000);
        cuenta.setText("Stops by itself in " + resta + " s");
        ui.postDelayed(this::tic, 500);
    }

    @Override
    public void onBackPressed() {
        Alarma.parar(this, true);
        finish();
    }

    @Override
    protected void onDestroy() {
        ui.removeCallbacksAndMessages(null);
        super.onDestroy();
    }
}
