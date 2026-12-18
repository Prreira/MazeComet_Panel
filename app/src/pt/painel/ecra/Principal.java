package pt.painel.ecra;

import android.app.Activity;
import android.app.admin.DevicePolicyManager;
import android.content.ComponentName;
import android.content.Intent;
import android.content.ContentResolver;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.provider.Settings;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

/** Ecra da app: dar a permissao e testar. */
public class Principal extends Activity {
    private TextView estado, estadoBrilho;
    private Button permissao, permissaoBrilho;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        int p = (int) (20 * getResources().getDisplayMetrics().density);
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        l.setPadding(p, p, p, p);
        l.setBackgroundColor(Color.BLACK);

        TextView titulo = new TextView(this);
        titulo.setText("Painel Ecrã");
        titulo.setTextSize(26);
        titulo.setTextColor(Color.WHITE);
        l.addView(titulo);

        TextView info = new TextView(this);
        info.setText("Deixa o painel (Termux) desligar o ecrã à noite e voltar a ligá-lo de manhã.\n\n"
                + "A permissão de administrador só é usada para bloquear (apagar) o ecrã. "
                + "A de modificar as definições do sistema só é usada para mudar o brilho.");
        info.setTextSize(16);
        info.setTextColor(Color.rgb(190, 190, 190));
        info.setPadding(0, p / 2, 0, p);
        l.addView(info);

        estado = new TextView(this);
        estado.setTextSize(18);
        estado.setPadding(0, 0, 0, p);
        l.addView(estado);

        permissao = new Button(this);
        permissao.setText("Dar permissão de administrador");
        permissao.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                Intent i = new Intent(DevicePolicyManager.ACTION_ADD_DEVICE_ADMIN);
                i.putExtra(DevicePolicyManager.EXTRA_DEVICE_ADMIN, new ComponentName(Principal.this, Admin.class));
                i.putExtra(DevicePolicyManager.EXTRA_ADD_EXPLANATION,
                        "Só é usada para o painel poder apagar o ecrã à noite.");
                startActivity(i);
            }
        });
        l.addView(permissao);

        Button testar = new Button(this);
        testar.setText("Testar: apagar o ecrã e acender 5 s depois");
        testar.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                final android.content.Context ctx = getApplicationContext();
                if (Ecra.desligar(ctx)) {
                    new Handler().postDelayed(new Runnable() {
                        @Override
                        public void run() {
                            Ecra.ligar(ctx);
                        }
                    }, 5000);
                }
            }
        });
        l.addView(testar);

        estadoBrilho = new TextView(this);
        estadoBrilho.setTextSize(18);
        estadoBrilho.setPadding(0, p, 0, p);
        l.addView(estadoBrilho);

        permissaoBrilho = new Button(this);
        permissaoBrilho.setText("Dar permissão para mudar o brilho");
        permissaoBrilho.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                startActivity(new Intent(Settings.ACTION_MANAGE_WRITE_SETTINGS,
                        Uri.parse("package:" + getPackageName())));
            }
        });
        l.addView(permissaoBrilho);

        Button testarBrilho = new Button(this);
        testarBrilho.setText("Testar: brilho baixo durante 3 s");
        testarBrilho.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                final ContentResolver cr = getContentResolver();
                final int modo = Settings.System.getInt(cr, Settings.System.SCREEN_BRIGHTNESS_MODE, 0);
                final int valor = Settings.System.getInt(cr, Settings.System.SCREEN_BRIGHTNESS, 128);
                if (Ecra.brilho(Principal.this, 5)) {
                    new Handler().postDelayed(new Runnable() {
                        @Override
                        public void run() {     // repoe o que estava
                            Settings.System.putInt(cr, Settings.System.SCREEN_BRIGHTNESS_MODE, modo);
                            Settings.System.putInt(cr, Settings.System.SCREEN_BRIGHTNESS, valor);
                        }
                    }, 3000);
                }
            }
        });
        l.addView(testarBrilho);

        ScrollView sv = new ScrollView(this);
        sv.setBackgroundColor(Color.BLACK);
        sv.addView(l);
        setContentView(sv);
    }

    @Override
    protected void onResume() {
        super.onResume();
        boolean ok = Ecra.temPermissao(this);
        estado.setText(ok ? "✔ Permissão ativa. Podes fechar a app." : "✖ Falta dar a permissão de administrador.");
        estado.setTextColor(ok ? Color.rgb(109, 213, 140) : Color.rgb(242, 139, 130));
        permissao.setVisibility(ok ? View.GONE : View.VISIBLE);
        boolean okb = Ecra.podeBrilho(this);
        estadoBrilho.setText(okb ? "✔ Pode mudar o brilho." : "✖ Falta a permissão para mudar o brilho.");
        estadoBrilho.setTextColor(okb ? Color.rgb(109, 213, 140) : Color.rgb(242, 139, 130));
        permissaoBrilho.setVisibility(okb ? View.GONE : View.VISIBLE);
    }
}
