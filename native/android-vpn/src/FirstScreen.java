// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.view.Gravity;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

/** A dismissal is not an answer. Only a tap saves the choice and starts a connection. */
final class FirstScreen extends Screen {
    @Override String title() { return Face.word("way_title"); }
    @Override void turned() { redraw(); }

    @Override void build() {
        String permission = app.permitted() ? null : t("vpn_permission");
        page.addView(Parts.picture(ui,"gift"),new LinearLayout.LayoutParams(-1,ui.dp(ui.compact() ? 156 : 196)));
        TextView risk = ui.type(page,Face.word("risk"),ui.compact() ? 18 : 20,500);
        risk.setGravity(Gravity.CENTER);
        risk.setLineSpacing(0,1.13f);
        risk.setPadding(0,ui.dp(6),0,ui.dp(14));
        Screen about = MoreScreen.page("RiskScreen");
        card("people",true,permission);
        card("shield",false,permission);
        if (about != null) new Parts(this,false).quiet(page,about.title(),() -> app.open(about));
    }

    private void card(String icon,boolean others,String permission) {
        Button button = ui.button(page,Face.word(others ? "way_fast" : "way_own"),others ? Ui.PRIMARY : Ui.SECONDARY,() -> {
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
