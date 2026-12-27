package cl.claude.claudia;

import android.hardware.biometrics.BiometricManager;
import android.hardware.biometrics.BiometricPrompt;
import android.os.CancellationSignal;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyPermanentlyInvalidatedException;
import android.security.keystore.KeyProperties;
import android.security.keystore.StrongBoxUnavailableException;
import android.util.Base64;
import android.util.Log;

import org.json.JSONObject;

import java.nio.charset.StandardCharsets;
import java.security.KeyPairGenerator;
import java.security.KeyStore;
import java.security.PrivateKey;
import java.security.Signature;
import java.security.cert.Certificate;
import java.security.spec.ECGenParameterSpec;

/**
 * 1.33 (02-12): HUELLA del celular para lo muy delicado que se pide desde la app (confirmar un pago, borrar archivos,
 * mover cosas...). Una llave EC P-256 del Android Keystore que SOLO firma con la huella en cada
 * uso (setUserAuthenticationParameters(0, BIOMETRIC_STRONG) + CryptoObject): sin PIN ni patrón de respaldo. Si se
 * agrega otra huella al teléfono, la llave se invalida (hay que volver a registrarla).
 * El PC (huella_celular.py) manda un desafío de un solo uso; aquí se arma el texto con lo que se MUESTRA y se firma.
 */
final class Huella {
    static final String ALIAS = "claudia_huella_v1";
    static final String PREFIJO = "claude-huella-v1";
    static final String PREFIJO_REGISTRO = "claude-huella-registro-v1";

    interface Listo { void alTerminar(JSONObject r); }

    private Huella() {}

    /** true si el teléfono tiene huella (biometría fuerte) configurada. */
    static boolean puede(MainActivity a) {
        try {
            BiometricManager bm = a.getSystemService(BiometricManager.class);
            return bm != null && bm.canAuthenticate(BiometricManager.Authenticators.BIOMETRIC_STRONG) == BiometricManager.BIOMETRIC_SUCCESS;
        } catch (Exception e) {
            return false;
        }
    }

    static boolean hayLlave() {
        try {
            KeyStore ks = KeyStore.getInstance("AndroidKeyStore");
            ks.load(null);
            return ks.containsAlias(ALIAS);
        } catch (Exception e) {
            return false;
        }
    }

    static void borrar() {
        try {
            KeyStore ks = KeyStore.getInstance("AndroidKeyStore");
            ks.load(null);
            if (ks.containsAlias(ALIAS)) ks.deleteEntry(ALIAS);
        } catch (Exception e) {
            Log.i(Conexion.TAG, "Huella: no pude borrar la llave: " + e);
        }
    }

    /** Llave nueva (borra la anterior). Devuelve la pública en base64 (X.509 DER). */
    static String crearLlave() throws Exception {
        borrar();
        Exception ultimo = null;
        for (boolean strongBox : new boolean[] {true, false}) {
            try {
                KeyGenParameterSpec.Builder b = new KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_SIGN)
                    .setAlgorithmParameterSpec(new ECGenParameterSpec("secp256r1"))
                    .setDigests(KeyProperties.DIGEST_SHA256)
                    .setUserAuthenticationRequired(true)
                    .setUserAuthenticationParameters(0, KeyProperties.AUTH_BIOMETRIC_STRONG)   // huella en CADA uso
                    .setInvalidatedByBiometricEnrollment(true);
                if (strongBox) b.setIsStrongBoxBacked(true);
                KeyPairGenerator g = KeyPairGenerator.getInstance(KeyProperties.KEY_ALGORITHM_EC, "AndroidKeyStore");
                g.initialize(b.build());
                g.generateKeyPair();
                break;
            } catch (StrongBoxUnavailableException e) {
                ultimo = e;
            } catch (Exception e) {
                if (!strongBox) throw e;
                ultimo = e;
            }
        }
        KeyStore ks = KeyStore.getInstance("AndroidKeyStore");
        ks.load(null);
        Certificate c = ks.getCertificate(ALIAS);
        if (c == null) throw ultimo != null ? ultimo : new Exception("no se creó la llave");
        return Base64.encodeToString(c.getPublicKey().getEncoded(), Base64.NO_WRAP);
    }

    static String mensaje(String id, String clase, String accion, String monto, String vence) {
        return PREFIJO + "\n" + id + "\n" + clase + "\n" + accion + "\n" + (monto == null ? "" : monto) + "\n" + vence;
    }

    /** Pide la huella (sin PIN de respaldo) y firma `mensaje`. Responde {ok, firma | error}. */
    static void firmar(MainActivity a, String titulo, String subtitulo, String detalle, String mensaje, Listo listo) {
        a.runOnUiThread(() -> {
            if (!puede(a)) { error(listo, "This phone has no fingerprint set up. Without a fingerprint it can't be confirmed."); return; }
            Signature s;
            try {
                KeyStore ks = KeyStore.getInstance("AndroidKeyStore");
                ks.load(null);
                PrivateKey k = (PrivateKey) ks.getKey(ALIAS, null);
                if (k == null) { error(listo, "You haven't registered your fingerprint in Claudia (Settings)."); return; }
                s = Signature.getInstance("SHA256withECDSA");
                s.initSign(k);
            } catch (KeyPermanentlyInvalidatedException e) {
                borrar();
                error(listo, "The phone's fingerprints changed: register your fingerprint again in Settings.");
                return;
            } catch (Exception e) {
                error(listo, "Could not prepare the fingerprint: " + e.getMessage());
                return;
            }
            final byte[] datos = mensaje.getBytes(StandardCharsets.UTF_8);
            try {
                BiometricPrompt bp = new BiometricPrompt.Builder(a)
                    .setTitle(titulo)
                    .setSubtitle(subtitulo == null ? "" : subtitulo)
                    .setDescription(detalle == null ? "" : detalle)
                    .setAllowedAuthenticators(BiometricManager.Authenticators.BIOMETRIC_STRONG)   // sin PIN
                    .setConfirmationRequired(true)
                    .setNegativeButton("Cancel", a.getMainExecutor(), (d, w) -> error(listo, "You canceled the fingerprint: nothing was done."))
                    .build();
                bp.authenticate(new BiometricPrompt.CryptoObject(s), new CancellationSignal(), a.getMainExecutor(),
                    new BiometricPrompt.AuthenticationCallback() {
                        @Override
                        public void onAuthenticationSucceeded(BiometricPrompt.AuthenticationResult r) {
                            try {
                                Signature f = r.getCryptoObject().getSignature();
                                f.update(datos);
                                String firma = Base64.encodeToString(f.sign(), Base64.NO_WRAP);
                                JSONObject o = new JSONObject();
                                o.put("ok", true);
                                o.put("firma", firma);
                                listo.alTerminar(o);
                            } catch (Exception e) {
                                error(listo, "Could not sign with the fingerprint: " + e.getMessage());
                            }
                        }

                        @Override
                        public void onAuthenticationError(int codigo, CharSequence msg) {
                            error(listo, msg == null ? "Fingerprint canceled." : msg.toString());
                        }
                    });
            } catch (Exception e) {
                error(listo, "Could not request the fingerprint: " + e.getMessage());
            }
        });
    }

    private static void error(Listo listo, String texto) {
        try {
            JSONObject o = new JSONObject();
            o.put("ok", false);
            o.put("error", texto);
            listo.alTerminar(o);
        } catch (Exception ignored) {}
    }
}
