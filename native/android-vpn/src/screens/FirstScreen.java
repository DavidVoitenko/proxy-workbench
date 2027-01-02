// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.view.Gravity;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.ui.Face;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** A dismissal is not an answer. Only a tap saves the choice and starts a connection. */
public final class FirstScreen extends Screen {
    private final String site;  // the search is for a server that opens this one, or null

    public FirstScreen() { this(null); }

    FirstScreen(String site) { this.site = site; }

    @Override public String title() { return Face.word("way_title"); }
    @Override public void turned() { redraw(); }

    @Override public void build() {
        String permission = app.permitted() ? null : t("vpn_permission");
        TextView risk = ui.type(page,t("public_risk"),16,500);
        risk.setGravity(Gravity.START);
        risk.setTextAlignment(android.view.View.TEXT_ALIGNMENT_VIEW_START);
        risk.setLineSpacing(0,1.18f);
        risk.setPadding(0,ui.dp(4),0,ui.dp(12));
        card("people",true,permission);
        card("shield",false,permission);
        if (permission != null) ui.note(page,permission).setGravity(Gravity.CENTER); // the window of Android speaks of watching the traffic
        new Parts(this,false).quiet(page,t("risk_title"),() -> app.open(new RiskScreen()));
    }

    private void card(String icon,boolean others,String permission) {
        Button button = ui.button(page,others ? Face.word("way_fast") : t("safe_own_only"),others ? Ui.PRIMARY : Ui.SECONDARY,() -> {
            if (app.top() != this || !app.readable()) return;
            if (site == null && !app.idle() || app.starting()) { app.home(t("error_busy"),Ui.WAIT); return; } // a site is looked for beside a connection too
            boolean first = !Model.asked(app);
            app.home("",Ui.IDLE);
            if (site != null) {
                AutoRun.strangers(app,others);
                Model.seekSite(app,site);
                return;
            }
            Model.agree(app,others);
            if (!first) Model.press(app);
        });
        if (permission != null) {
            button.setTooltipText(permission);
            button.setContentDescription(Lang.join(button.getText().toString(),permission));
        }
        if (ui.large()) {
            button.setCompoundDrawablesRelative(ui.icon(icon,24,others ? ui.onAccent() : ui.emerald()),null,null,null);
            button.setCompoundDrawablePadding(ui.dp(7));
        }
        button.setLayoutParams(Ui.wide(ui.dp(12)));
    }
}
