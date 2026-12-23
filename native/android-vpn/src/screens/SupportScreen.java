// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.view.Gravity;
import org.proxyworkbench.vpn.screens.keys.ReceiveScreen;
import org.proxyworkbench.vpn.screens.settings.LicencesScreen;
import org.proxyworkbench.vpn.state.Crash;
import org.proxyworkbench.vpn.ui.Parts;

/** Help for the person, and the ways to help somebody else. */
final class SupportScreen extends Screen {
    @Override public String title() { return t("support_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), true, true);
        p.art(page, "gift", 104);
        android.widget.LinearLayout list = p.group(page);
        if (!Crash.text(app).isEmpty()) p.row(list, "report", Parts.RED, t("crash_title"), t("crash_show"), "", () -> Crash.show(app));
        p.row(list, "lock", Parts.AMBER, t("risk_title"), () -> app.open(new RiskScreen()));
        p.row(list, "inbox", Parts.BLUE, t("receive_title"), () -> app.open(new ReceiveScreen(null)));
        p.row(list, "phone", Parts.AZURE, t("entry_title"), () -> app.open(new EntryScreen(null)));
        p.row(list, "file", Parts.GREEN, t("licences_title"), () -> app.open(new LicencesScreen()));
        android.widget.TextView about = p.note(page, "Workbench VPN " + app.version() + "\n" + t("license"));
        about.setTextSize(14);
        about.setGravity(Gravity.CENTER);
        about.setPadding(p.dp(12), p.dp(16), p.dp(12), 0);
        p.calm();
    }
}
