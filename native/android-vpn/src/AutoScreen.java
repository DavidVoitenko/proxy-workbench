// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

/** Only Android itself can keep a VPN on, also after a restart. This page leads to its switch in two steps. */
final class AutoScreen extends Screen {
    @Override String title() { return t("auto_title"); }

    @Override void build() {
        Parts p = new Parts(this);
        p.head(title(), true, true);
        p.emblem(page, "power", Parts.GREEN);
        p.lead(page, t("auto_lead"), true);
        android.widget.LinearLayout steps = p.group(page);
        p.step(steps, 1, t("auto_step_gear"));
        p.step(steps, 2, t("auto_step_switch"));
        p.main(page, t("auto_open"), app::vpnSettings);
        p.calm();
    }
}
