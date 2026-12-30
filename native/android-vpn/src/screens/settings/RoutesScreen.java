// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.settings;

import android.widget.Button;
import android.widget.LinearLayout;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.state.Passing;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** All sites through the server, or only the blocked ones, and the exceptions of the person. */
public final class RoutesScreen extends Screen {
    @Override public String title() { return t("menu_sites"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        OpenNodes state = app.state();
        // Without a server no choice here hides anybody.
        if (state.mode == OpenNodes.Mode.ALONE) p.hint(page, "help", t("routes_alone"), Parts.AMBER);
        p.answer(page, "globe", "open", t("routes_all"), t("routes_all_hint"), state.everything, () -> choose(true));
        p.answer(page, "lock", "blocked", t("routes_blocked"), t("routes_blocked_hint"), !state.everything, () -> choose(false));
        LinearLayout hide = p.tall(p.bare(page, null));
        p.tile(hide, "guard", Parts.AZURE, p.large() ? 36 : Parts.TILE);
        p.text(hide, t("routes_hide"), t("routes_hide_hint"));
        p.toggle(hide, Model.alwaysHide(app), on -> {
            if (!Model.alwaysHide(app, on)) return false;
            if (app.top() == this) page.post(this::redrawHere); // it also takes all sites through the server
            return true;
        });
        PassingLine.add(this, p, page, Passing.Who.SITES);
        // The app can close the internet only while it runs itself.
        if (Model.alwaysHide(app) && !(TunnelService.tellsLockdown() && TunnelService.lockdown())) p.row(page, "power", Parts.AZURE, t("routes_lock"), t("routes_lock_hint"), "", () -> app.open(new AutoScreen()));

        LinearLayout more = p.details(page, !state.sites.isEmpty() || !state.direct.isEmpty());
        p.note(more, Lang.join(t("routes_home"), TunnelService.lockdown() ? t("routes_home_locked") : ""));
        p.section(more, t("routes_sites"));
        p.note(more, t("routes_sites_hint"));
        Parts.Field sites = p.new Field(more, "globe", t("routes_sites_list"), "example.com", true);
        sites.edit.setText(String.join("\n", OpenNodes.spoken(state.sites)));
        p.section(more, t("routes_direct"));
        p.note(more, t("routes_direct_hint"));
        Parts.Field direct = p.new Field(more, "direct", t("routes_sites_list"), "bank.example", true);
        direct.edit.setText(String.join("\n", OpenNodes.spoken(state.direct)));
        if (state.hide && !state.direct.isEmpty()) p.hint(more, "shield", t("routes_direct_waits"), Parts.AMBER);
        Button save = p.second(more, t("save"), () -> {
            if (!valid(sites) || !valid(direct)) return;
            if (!app.save(app.state().details(sites.edit.getText().toString(), direct.edit.getText().toString(), app.state().outside))) return;
            if (app.top() == this) redrawHere(); // a site of both lists is left in one of them
            app.say(t("saved"), Ui.GOOD);
        });
        save.setTextColor(ui.accent());
    }

    private boolean valid(Parts.Field field) {
        try {
            OpenNodes.typed(field.edit.getText().toString());
            return true;
        } catch (OpenNodes.Failure invalid) {
            field.edit.setError(t("error_site"));
            field.edit.requestFocus();
            return false;
        }
    }

    private void choose(boolean everything) {
        if (everything != Model.everything(app) && Model.everything(app, everything) && app.top() == this) redrawHere();
    }
}
