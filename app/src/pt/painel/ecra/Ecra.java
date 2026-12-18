package pt.painel.ecra;

import android.app.admin.DevicePolicyManager;
import android.content.ComponentName;
import android.content.ContentResolver;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.os.PowerManager;
import android.provider.Settings;
import android.widget.Toast;

/** Desligar e ligar o ecra. */
public final class Ecra {
    private Ecra() {}

    static boolean temPermissao(Context ctx) {
        DevicePolicyManager dpm = (DevicePolicyManager) ctx.getSystemService(Context.DEVICE_POLICY_SERVICE);
        return dpm != null && dpm.isAdminActive(new ComponentName(ctx, Admin.class));
    }

    /** Apaga o ecra (precisa da permissao de administrador). */
    static boolean desligar(Context ctx) {
        DevicePolicyManager dpm = (DevicePolicyManager) ctx.getSystemService(Context.DEVICE_POLICY_SERVICE);
        if (dpm != null && dpm.isAdminActive(new ComponentName(ctx, Admin.class))) {
            dpm.lockNow();
            return true;
        }
        Toast.makeText(ctx, "Painel Ecrã: falta dar a permissão de administrador (abre a app)", Toast.LENGTH_LONG).show();
        return false;
    }

    static boolean podeBrilho(Context ctx) {
        return Build.VERSION.SDK_INT < 23 || Settings.System.canWrite(ctx);
    }

    private static boolean avisouBrilho = false;

    /** Brilho do ecra: 0-100 (%), ou -1 para voltar ao brilho automatico. */
    static boolean brilho(Context ctx, int nivel) {
        if (!podeBrilho(ctx)) {
            if (!avisouBrilho) {   // avisa so uma vez, para nao encher o ecra de mensagens
                avisouBrilho = true;
                Toast.makeText(ctx, "Painel Ecrã: falta a permissão para mudar o brilho (abre a app)",
                        Toast.LENGTH_LONG).show();
            }
            return false;
        }
        ContentResolver cr = ctx.getContentResolver();
        if (nivel < 0) {
            Settings.System.putInt(cr, Settings.System.SCREEN_BRIGHTNESS_MODE,
                    Settings.System.SCREEN_BRIGHTNESS_MODE_AUTOMATIC);
            return true;
        }
        Settings.System.putInt(cr, Settings.System.SCREEN_BRIGHTNESS_MODE,
                Settings.System.SCREEN_BRIGHTNESS_MODE_MANUAL);
        int v = Math.max(1, Math.min(255, Math.round(nivel * 255f / 100f)));
        Settings.System.putInt(cr, Settings.System.SCREEN_BRIGHTNESS, v);
        return true;
    }

    /** Acende o ecra e afasta o ecra de bloqueio, para voltar a aparecer o painel. */
    @SuppressWarnings("deprecation")
    static void ligar(Context ctx) {
        PowerManager pm = (PowerManager) ctx.getSystemService(Context.POWER_SERVICE);
        if (pm != null) {
            PowerManager.WakeLock wl = pm.newWakeLock(PowerManager.FULL_WAKE_LOCK
                    | PowerManager.ACQUIRE_CAUSES_WAKEUP | PowerManager.ON_AFTER_RELEASE, "painel:ligar");
            wl.acquire(10000);
        }
        try {
            Intent i = new Intent(ctx, Acordar.class);
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_NO_ANIMATION
                    | Intent.FLAG_ACTIVITY_EXCLUDE_FROM_RECENTS);
            ctx.startActivity(i);
        } catch (RuntimeException e) {
            // o wake lock ja acendeu o ecra
        }
    }
}
