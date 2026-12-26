// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.settings;

import android.content.Context;
import android.content.Intent;
import android.content.res.Resources;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import android.widget.LinearLayout;
import org.proxyworkbench.vpn.AutoNetWatch;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.state.PowerGuide;
import org.proxyworkbench.vpn.ui.Parts;

/** Android reports its own exemption only. Vendor restrictions can still apply. */
public final class LifeScreen extends Screen {
    @Override public String title() { return t("auto_battery"); }

    static String[] items(Context context, String name) {
        Resources res = context.getResources();
        return res.getStringArray(res.getIdentifier(name, "array", context.getPackageName()));
    }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        boolean exempt = AutoNetWatch.batteryExempt(app);
        p.hint(page, exempt ? "check" : "bolt", t(exempt ? "health_msg_battery_ok" : "health_msg_battery_optimized"),
            exempt ? Parts.GREEN : Parts.AMBER);
        String[] steps = items(app, PowerGuide.steps(Build.MANUFACTURER, Build.BRAND));
        p.section(page, steps[0]);
        LinearLayout list = p.group(page);
        for (int i = 1; i < steps.length; i++) p.step(list, i, steps[i]);
        p.note(page, t("auto_battery_hint"));
        p.main(page, t("auto_open"), () -> app.launch(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
            Uri.fromParts("package", app.getPackageName(), null)), -1, "error_generic"));
        p.second(page, t("health_btn_battery"), () -> app.launch(
            new Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS), -1, "error_generic"));

        p.section(page, t("autonet_bg_section"));
        boolean notify = TunnelService.tells(app);
        p.row(p.group(page), "help", notify ? Parts.GREEN : Parts.AMBER, t("health_btn_notifications"),
            t(notify ? "health_msg_notif_ok" : "health_msg_notif_off"), "", () -> app.launch(
                new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, app.getPackageName()),
                -1, "error_generic"));
        for (String line : items(app, PowerGuide.RECOVERY)) p.note(page, line);
        p.second(page, t("autonet_always_on"), app::vpnSettings);
    }

    @Override public void resumed() { redrawHere(); }
}
