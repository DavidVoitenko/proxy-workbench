// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.settings;

import android.content.Intent;
import android.provider.Settings;
import android.widget.LinearLayout;
import org.proxyworkbench.vpn.AutoNetStore;
import org.proxyworkbench.vpn.QuickConnect;
import org.proxyworkbench.vpn.QuickTile;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.Widget;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.state.AutoNet;
import org.proxyworkbench.vpn.state.PowerGuide;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/**
 * Only Android itself can keep a VPN on at every moment. This page leads to its switches and names what stands in the way.
 * Below them stands the button for the quick settings of the phone.
 */
public final class AutoScreen extends Screen {
    private boolean byHand; // Android has not added the button, so the steps for the finger are shown

    @Override public String title() { return t("auto_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        p.lead(page, t("auto_lead"), false);
        // Only a running session knows the switches, so without one nothing is claimed.
        boolean always = TunnelService.alwaysOn(), locked = TunnelService.lockdown();
        if (!TunnelService.tellsLockdown()) p.hint(page, "help", t("old_block"), Parts.AMBER); // Android 8 and 9 tell neither
        else if (always) p.hint(page, "check", t(locked ? "auto_is_locked" : "auto_is_on"), Parts.GREEN);
        LinearLayout steps = p.group(page);
        p.step(steps, 1, t("auto_step_gear"));
        p.step(steps, 2, t("auto_step_switch"));
        p.step(steps, 3, t("auto_step_block"));
        p.main(page, t("auto_open"), app::vpnSettings);
        p.note(page, t("auto_block_hint"));

        AutoNet.Config net = AutoNetStore.load(app);
        p.row(p.group(page), "wifi", net.enabled() ? Parts.GREEN : Parts.AZURE,
            t("autonet_title"), t("autonet_row_hint"), AutoNet.summary(net),
            () -> app.open(new AutoNetScreen()));

        LinearLayout list = p.group(page);
        if (!TunnelService.tells(app)) p.row(list, "help", Parts.AMBER, t("auto_silent"), t("auto_silent_hint"), "", () -> app.launch(
            new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, app.getPackageName()), -1, "error_generic"));
        p.row(list, "bolt", Parts.AZURE, t("auto_battery"), t("health_btn_battery"), "", () -> app.open(new LifeScreen()));
        if (byHand) {
            p.section(page, t("tile_add"));
            LinearLayout hand = p.group(page);
            p.step(hand, 1, t("tile_step_open"));
            p.step(hand, 2, t("tile_step_drag"));
        } else {
            p.second(page, t("tile_add"), this::add);
            p.note(page, t("tile_hint"));
        }
        widgetRow(p);
    }

    private void widgetRow(Parts p) {
        LinearLayout group = p.group(page);
        p.deed(group, "power", Parts.GREEN, t("quick_widget_pin"), this::pinWidget);
        String[] shortcut = LifeScreen.items(app, PowerGuide.SHORTCUT);
        p.row(group, "bolt", Parts.AZURE, shortcut[0], shortcut[1], "", () -> {
            if (!QuickConnect.offer(app)) app.say(shortcut[2], Ui.WAIT);
        });
    }

    private void pinWidget() {
        if (!Widget.offer(app)) app.say(t("quick_widget_manual"), Ui.WAIT);
    }

    /** Back from the settings of Android. */
    @Override public void resumed() { redrawHere(); }

    private void add() {
        boolean asked = QuickTile.offer(app, added -> {
            if (app.isDestroyed() || app.top() != this) return;
            if (added) app.say(t("tile_added"), Ui.GOOD);
            else hand(); // refused, or Android no longer asks
        });
        if (!asked) hand();
    }

    /** Every phone lets the person do it, also one that has removed the button by itself. */
    private void hand() {
        if (byHand) return;
        byHand = true;
        redrawHere();
    }
}
