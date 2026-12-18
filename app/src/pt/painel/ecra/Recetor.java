package pt.painel.ecra;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Recebe os avisos do painel: am broadcast -n pt.painel.ecra/.Recetor -a pt.painel.ecra.DESLIGAR */
public class Recetor extends BroadcastReceiver {
    public static final String DESLIGAR = "pt.painel.ecra.DESLIGAR";
    public static final String LIGAR = "pt.painel.ecra.LIGAR";
    public static final String BRILHO = "pt.painel.ecra.BRILHO";

    @Override
    public void onReceive(Context ctx, Intent intent) {
        String acao = intent.getAction();
        if (DESLIGAR.equals(acao)) {
            Ecra.desligar(ctx);
        } else if (LIGAR.equals(acao)) {
            Ecra.ligar(ctx);
        } else if (BRILHO.equals(acao)) {
            int nivel = intent.getIntExtra("nivel", -2);   // 0-100, ou -1 = brilho automatico
            if (nivel >= -1) {
                Ecra.brilho(ctx, nivel);
            }
        }
    }
}
