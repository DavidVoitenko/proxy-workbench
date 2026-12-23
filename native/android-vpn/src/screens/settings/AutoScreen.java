// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.settings;

import android.content.Intent;
import android.os.PowerManager;
import android.provider.Settings;
import android.widget.LinearLayout;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.ui.Parts;

/** Only Android itself can keep a VPN on at every moment. This page leads to its switches and names what stands in the way. */
public final class AutoScreen extends Screen {
    @Override public String title() { return t("auto_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), true, true);
        p.emblem(page, "power", Parts.GREEN);
        p.lead(page, t("auto_lead"), true);
        // Only a running session knows the switches, so without one nothing is claimed.
        boolean always = TunnelService.alwaysOn(), locked = TunnelService.lockdown();
        if (always) p.hint(page, "check", t(locked ? "auto_is_locked" : "auto_is_on"), Parts.GREEN);
        LinearLayout steps = p.group(page);
        p.step(steps, 1, t("auto_step_gear"));
        p.step(steps, 2, t("auto_step_switch"));
        p.step(steps, 3, t("auto_step_block"));
        p.main(page, t("auto_open"), app::vpnSettings);
        p.note(page, t("auto_block_hint"));

        boolean quiet = !TunnelService.tells(app), saved = !app.getSystemService(PowerManager.class).isIgnoringBatteryOptimizations(app.getPackageName());
        if (quiet || saved) {
            LinearLayout list = p.group(page);
            if (quiet) p.row(list, "help", Parts.AMBER, t("auto_silent"), t("auto_silent_hint"), "", () -> app.launch(
                new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, app.getPackageName()), -1, "error_generic"));
            if (saved) p.row(list, "bolt", Parts.AZURE, t("auto_battery"), t("auto_battery_hint"), "", () -> app.launch(
                new Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS), -1, "error_generic"));
        }
        p.calm();
    }

    /** Back from the settings of Android. */
    @Override public void resumed() { redrawHere(); }
}
