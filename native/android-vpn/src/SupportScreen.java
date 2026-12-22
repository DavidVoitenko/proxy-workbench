// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.view.Gravity;

/** Help for the person, and the ways to help somebody else. */
final class SupportScreen extends Screen {
    @Override String title() { return t("support_title"); }

    @Override void build() {
        Parts p = new Parts(this);
        p.head(title(), true, true);
        p.art(page, "gift", 150);
        p.row(page, "globe", Parts.AMBER, t("site_title"), () -> app.open(new WhyScreen()));
        p.row(page, "people", Parts.GREEN, t("help_ask_friend"), () -> app.open(new NoKeyScreen()));
        p.row(page, "inbox", Parts.BLUE, t("receive_title"), () -> app.open(new ReceiveScreen(null)));
        p.row(page, "phone", Parts.AZURE, t("entry_title"), () -> app.open(new EntryScreen(null)));
        p.row(page, "report", Parts.PURPLE, t("menu_report"), () -> app.open(new ReportScreen()));
        android.widget.TextView about = p.note(page, "Workbench VPN " + app.version() + "\n" + t("license"));
        about.setTextSize(15);
        about.setGravity(Gravity.CENTER);
        about.setPadding(p.dp(12), p.dp(20), p.dp(12), 0);
        p.calm();
    }
}
