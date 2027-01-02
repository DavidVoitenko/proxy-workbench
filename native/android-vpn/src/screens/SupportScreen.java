// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.view.Gravity;
import org.proxyworkbench.vpn.screens.keys.FamilyScreen;
import org.proxyworkbench.vpn.screens.keys.ReceiveScreen;
import org.proxyworkbench.vpn.screens.settings.LicencesScreen;
import org.proxyworkbench.vpn.state.Crash;
import org.proxyworkbench.vpn.ui.Parts;

/** Help for the person, and the ways to help somebody else. */
final class SupportScreen extends Screen {
    @Override public String title() { return t("support_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        android.widget.LinearLayout list = p.group(page);
        HelpTreeScreen.offer(p, list);
        p.row(list, "check", Parts.GREEN, t("health_title"), t("health_support_hint"), "", () -> app.open(new HealthScreen()));
        p.row(list, "mail", Parts.AZURE, t("write_button"), () -> app.open(new WriteScreen(null, "help")));
        if (!Crash.text(app).isEmpty()) p.row(list, "report", Parts.RED, t("crash_title"), t("crash_show"), "", () -> Crash.show(app));
        p.row(list, "lock", Parts.AMBER, t("risk_title"), () -> app.open(new RiskScreen()));
        p.row(list, "people", Parts.GREEN, t("family_title"), () -> app.open(new FamilyScreen(null)));
        p.row(list, "inbox", Parts.BLUE, t("receive_title"), () -> app.open(new ReceiveScreen(null)));
        p.row(list, "swap", Parts.GREEN, t("move_title"), () -> app.open(new MoveScreen()));
        p.row(list, "phone", Parts.AZURE, t("entry_title"), () -> app.open(new EntryScreen(null)));
        p.row(list, "file", Parts.GREEN, t("licences_title"), () -> app.open(new LicencesScreen()));
        android.widget.TextView about = p.note(page, "Workbench VPN " + app.version() + "\n" + t("license"));
        about.setGravity(Gravity.START);
        about.setTextAlignment(android.view.View.TEXT_ALIGNMENT_VIEW_START);
        about.setPadding(0, p.dp(4), 0, 0);
    }
}
