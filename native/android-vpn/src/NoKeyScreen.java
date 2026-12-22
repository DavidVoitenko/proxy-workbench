// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

/** Somebody close, whose internet is open, shares it. Three steps, and the last one is here. */
final class NoKeyScreen extends Screen {
    @Override String title() { return t("help_ask_friend"); }

    @Override void build() {
        Parts p = new Parts(this);
        p.head(title(), true, true);
        p.art(page, "gift", 150);
        android.widget.LinearLayout steps = p.group(page);
        p.step(steps, 1, t("friend_step_install"));
        p.step(steps, 2, t("friend_step_share"));
        p.step(steps, 3, t("friend_step_send"));
        p.pair(page, t("invite_paste"), () -> AddScreen.paste(app), "scan", t("add_scan"), () -> app.open(new ScanScreen(null)));
        p.calm();
    }

    @Override void leave() {
        AddScreen.given = false;
        super.leave();
    }
}
