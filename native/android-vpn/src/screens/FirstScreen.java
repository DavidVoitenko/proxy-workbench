// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.view.Gravity;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.ui.Face;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** A dismissal is not an answer. Only a tap saves the choice and starts a connection. */
public final class FirstScreen extends Screen {
    @Override public String title() { return Face.word("way_title"); }
    @Override public void turned() { redraw(); }

    @Override public void build() {
        String permission = app.permitted() ? null : t("vpn_permission");
        android.widget.ImageView picture = Parts.picture(ui,"gift");
        page.addView(picture,new LinearLayout.LayoutParams(-1,ui.dp(ui.compact() || ui.low() ? 112 : 140)));
        Parts.fit(page,picture,ui.dp(72));
        TextView risk = ui.type(page,t("public_risk"),ui.compact() || ui.low() ? 16 : 17,500);
        risk.setGravity(Gravity.CENTER);
        risk.setLineSpacing(0,1.15f);
        risk.setPadding(0,ui.dp(4),0,ui.dp(10));
        card("people",true,permission);
        card("shield",false,permission);
        new Parts(this,false).quiet(page,t("risk_title"),() -> app.open(new RiskScreen()));
    }

    private void card(String icon,boolean others,String permission) {
        Button button = ui.button(page,others ? Face.word("way_fast") : t("safe_own_only"),others ? Ui.PRIMARY : Ui.SECONDARY,() -> {
            if (app.top() != this || !app.readable()) return;
            if (!app.idle()) { app.home(t("error_busy"),Ui.WAIT); return; }
            boolean first = !Model.asked(app);
            app.home("",Ui.IDLE);
            Model.agree(app,others);
            if (!first) Model.press(app);
        });
        if (permission != null) {
            button.setTooltipText(permission);
            button.setContentDescription(Lang.join(button.getText().toString(),permission));
        }
        if (ui.large()) {
            button.setCompoundDrawablesRelative(ui.icon(icon,24,others ? 0xFF041B15 : ui.emerald()),null,null,null);
            button.setCompoundDrawablePadding(ui.dp(7));
        }
        button.setLayoutParams(Ui.wide(ui.dp(12)));
    }
}
