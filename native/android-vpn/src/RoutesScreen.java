// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.RadioGroup;

/** Which sites use the key and which apps stay outside the VPN. */
final class RoutesScreen extends Screen {
    private static final int BLOCKED = 1, ALL = 2;
    private EditText sites;

    @Override String title() { return t("routes_title"); }

    @Override void build() {
        OpenNodes state = app.state();
        // Without a server no choice here hides anybody.
        if (state.mode == OpenNodes.Mode.ALONE) ui.message(page, t("routes_alone"), Ui.WAIT);
        RadioGroup ways = ui.choices(page);
        ui.choice(ways, BLOCKED, t("routes_blocked"));
        ui.note(ways, t("routes_blocked_hint"));
        ui.choice(ways, ALL, t("routes_all"));
        ui.note(ways, t("routes_all_hint"));
        ways.check(state.everything ? ALL : BLOCKED);
        ways.setOnCheckedChangeListener((group, id) -> {
            boolean everything = id == ALL;
            if (id < 0 || everything == app.state().everything) return;
            if (app.save(app.state().rules(everything, app.state().quic))) app.say(t("saved"), Ui.GOOD);
            else group.check(app.state().everything ? ALL : BLOCKED); // never show a choice that was not saved
        });

        LinearLayout more = ui.card(page);
        ui.heading(more, t("routes_sites"), 18);
        ui.label(more, t("routes_sites_hint"), 15);
        sites = ui.field(more, t("routes_sites_list"), "example.com", 3);
        sites.setText(String.join("\n", state.sites));
        ui.button(more, t("save"), Ui.TONAL, () -> {
            OpenNodes next;
            try { next = app.state().details(sites.getText().toString(), app.state().outside); }
            catch (OpenNodes.Failure invalid) {
                sites.setError(t("error_site"));
                sites.requestFocus();
                return;
            }
            if (app.save(next)) app.say(t("saved"), Ui.GOOD);
        });

        LinearLayout apps = ui.card(page);
        ui.heading(apps, t("apps_title"), 18);
        ui.label(apps, t("apps_hint"), 15);
        if (!state.outside.isEmpty()) ui.note(apps, t("apps_count", state.outside.split(",").length));
        ui.button(apps, t("apps_choose"), Ui.TONAL, () -> app.open(new AppsScreen()));
    }
}
