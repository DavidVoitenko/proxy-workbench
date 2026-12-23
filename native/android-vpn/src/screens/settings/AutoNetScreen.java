// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.settings;

import android.content.Intent;
import android.provider.Settings;
import android.widget.LinearLayout;
import java.util.TimeZone;
import org.proxyworkbench.vpn.AutoNetStore;
import org.proxyworkbench.vpn.AutoNetWatch;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.state.AutoNet;
import org.proxyworkbench.vpn.ui.Parts;

/** Configure automatic VPN activation on unfamiliar Wi-Fi and mobile networks, plus trusted home prints. */
public final class AutoNetScreen extends Screen {
    private String shownKey = "";

    @Override public String title() { return t("autonet_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        p.lead(page, t("autonet_lead"), false);

        AutoNet.Config config = AutoNetStore.load(app);
        AutoNetWatch.Snapshot snap = AutoNetWatch.inspect(app, null);
        boolean isHome = snap.kind == AutoNet.NetKind.WIFI && AutoNet.isHome(config.homes, snap.netId);
        boolean alwaysOn = TunnelService.alwaysOn();
        boolean batteryOk = AutoNetWatch.batteryExempt(app);
        boolean notifyOk = AutoNetWatch.canNotify(app);
        shownKey = keyOf(config, snap, alwaysOn, batteryOk, notifyOk);

        if (alwaysOn) p.hint(page, "check", t("autonet_always_on_active"), Parts.GREEN);

        LinearLayout toggles = p.group(page);
        LinearLayout wifiRow = p.bare(toggles, null);
        p.tile(wifiRow, "wifi", config.wifiStrange ? Parts.GREEN : Parts.AZURE, p.large() ? 36 : Parts.TILE);
        p.text(wifiRow, t("autonet_title"), t("autonet_wifi_hint"));
        p.toggle(wifiRow, config.wifiStrange, this::toggleWifi);

        LinearLayout mobileRow = p.bare(toggles, null);
        p.tile(mobileRow, "phone", config.mobile ? Parts.GREEN : Parts.AZURE, p.large() ? 36 : Parts.TILE);
        p.text(mobileRow, t("autonet_mobile"), t("autonet_mobile_hint"));
        p.toggle(mobileRow, config.mobile, this::toggleMobile);

        p.section(page, t("autonet_now_section"));
        LinearLayout nowCard = p.card(page);
        String nowIcon = snap.kind == AutoNet.NetKind.MOBILE ? "phone"
            : snap.kind == AutoNet.NetKind.FOREIGN_VPN ? "shield"
            : snap.kind == AutoNet.NetKind.WIFI ? "wifi" : "help";
        int nowTint = isHome ? Parts.GREEN
            : (snap.kind == AutoNet.NetKind.WIFI ? Parts.AMBER : Parts.AZURE);
        p.hint(nowCard, nowIcon, AutoNet.currentLabel(snap.kind, isHome, snap.portal), nowTint);
        if (AutoNet.canMarkHome(snap.kind, snap.netId, snap.portal, config.homes)) {
            p.main(nowCard, t("autonet_mark_home"), () -> markHome(snap.netId));
        } else if (AutoNet.canForgetCurrent(snap.kind, snap.netId, config.homes)) {
            p.second(nowCard, t("autonet_forget_this"), () -> forgetHome(snap.netId));
        }
        p.note(page, t("autonet_router_note"));

        p.section(page, t("autonet_home_section"));
        LinearLayout homeGroup = p.group(page);
        p.choice(homeGroup, t("autonet_home_nothing"), config.homeAction == AutoNet.HomeAction.NOTHING,
            () -> setHomeAction(AutoNet.HomeAction.NOTHING));
        p.choice(homeGroup, t("autonet_home_turn_off"), config.homeAction == AutoNet.HomeAction.TURN_OFF_AUTO,
            () -> setHomeAction(AutoNet.HomeAction.TURN_OFF_AUTO));
        p.note(page, t("autonet_home_note"));

        p.section(page, t("autonet_homes_section"));
        if (config.homes.isEmpty()) {
            p.note(page, t("autonet_homes_empty"));
        } else {
            LinearLayout list = p.group(page);
            TimeZone zone = TimeZone.getDefault();
            for (int i = 0; i < config.homes.size(); i++) {
                AutoNet.Home entry = config.homes.get(i);
                boolean current = snap.kind == AutoNet.NetKind.WIFI && entry.id.equals(snap.netId);
                String name = AutoNet.homeRowTitle(i + 1);
                String hint = AutoNet.homeRowHint(entry.addedMs, current, zone);
                LinearLayout row = p.bare(list, null);
                p.tile(row, "wifi", current ? Parts.GREEN : Parts.AZURE, p.large() ? 36 : Parts.TILE);
                p.text(row, name, hint);
                p.iconButton(row, "trash", t("autonet_forget_item", name), () -> forgetHome(entry.id));
            }
        }

        p.section(page, t("autonet_bg_section"));
        if (!batteryOk || !notifyOk || !alwaysOn) {
            LinearLayout bg = p.group(page);
            if (!batteryOk) {
                p.row(bg, "bolt", Parts.AZURE, t("autonet_battery"), t("autonet_battery_hint"), "", () -> app.launch(
                    new Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS), -1, "error_generic"));
            }
            if (!notifyOk) {
                p.row(bg, "help", Parts.AMBER, t("autonet_silent"), t("autonet_silent_hint"), "", () -> app.launch(
                    new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, app.getPackageName()), -1, "error_generic"));
            }
            if (!alwaysOn) {
                p.row(bg, "shield", Parts.GREEN, t("autonet_always_on"), t("autonet_always_on_hint"), "", app::vpnSettings);
            }
        }
        p.note(page, t("autonet_bg_note"));
    }

    private boolean toggleWifi(boolean on) {
        AutoNetStore.setWifiStrange(app, on);
        AutoNetWatch.sync(app, true);
        if (on) AutoNetWatch.evaluate(app, null, false);
        shownKey = statusKey();
        redrawHere();
        return true;
    }

    private boolean toggleMobile(boolean on) {
        AutoNetStore.setMobile(app, on);
        AutoNetWatch.sync(app, true);
        if (on) AutoNetWatch.evaluate(app, null, false);
        shownKey = statusKey();
        redrawHere();
        return true;
    }

    private void setHomeAction(AutoNet.HomeAction action) {
        AutoNetStore.setHomeAction(app, action);
        AutoNetWatch.evaluate(app, null, false);
        redrawHere();
    }

    private void markHome(String netId) {
        AutoNetStore.addHome(app, netId, System.currentTimeMillis());
        AutoNetWatch.evaluate(app, null, false);
        redrawHere();
    }

    private void forgetHome(String netId) {
        AutoNetStore.forgetHome(app, netId);
        AutoNetWatch.evaluate(app, null, false);
        redrawHere();
    }

    private String statusKey() {
        return keyOf(AutoNetStore.load(app), AutoNetWatch.inspect(app, null),
            TunnelService.alwaysOn(), AutoNetWatch.batteryExempt(app), AutoNetWatch.canNotify(app));
    }

    private static String keyOf(AutoNet.Config config, AutoNetWatch.Snapshot snap,
                                boolean alwaysOn, boolean batteryOk, boolean notifyOk) {
        return config.wifiStrange + ":" + config.mobile + ":" + config.homeAction + ":" + config.homes.size()
            + ":" + AutoNet.formatHomes(config.homes)
            + ":" + snap.kind + ":" + snap.netId + ":" + snap.portal
            + ":" + alwaysOn + ":" + batteryOk + ":" + notifyOk;
    }

    @Override public void resumed() {
        redrawHere();
    }

    @Override public void refresh() {
        if (!shownKey.isEmpty() && app.top() == this) {
            page.post(() -> {
                if (app.top() == this && !shownKey.equals(statusKey())) redrawHere();
            });
        }
    }
}
