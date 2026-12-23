// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.settings;

import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.proxyworkbench.vpn.RotateStore;
import org.proxyworkbench.vpn.screens.NoKeyScreen;
import org.proxyworkbench.vpn.screens.ReportScreen;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.screens.TestScreen;
import org.proxyworkbench.vpn.screens.keys.KeysScreen;
import org.proxyworkbench.vpn.screens.keys.PoolScreen;
import org.proxyworkbench.vpn.search.Shield;
import org.proxyworkbench.vpn.search.Tor;
import org.proxyworkbench.vpn.search.Warp;
import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.state.Rotate;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.usb.UsbPanel;

/** Every function that most people never need, in groups, and each with one line about what it is good for. */
public final class ExpertScreen extends Screen {
    private UsbPanel mobile;
    private View usb;

    @Override public String title() { return t("expert_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);

        LinearLayout ways = group(p, "expert_ways");
        p.row(ways, "double", Parts.GREEN, t("guard_two_title"),
            Shield.level(app) == Shield.Level.SEALED ? t("seal_name") : state(Shield.level(app) == Shield.Level.TWO, "hint_two"),
            "", () -> app.open(new ShieldScreen()));
        p.row(ways, "swap", Parts.AZURE, t("rotate_title"), Rotate.summary(RotateStore.minutes(app)), "", () -> app.open(new RotateScreen()));
        p.row(ways, "guard", Parts.AZURE, t("help_warp"), state(Warp.accepted(app), "warp_hint"), "", () -> app.open(new WarpScreen()));
        if (Tor.here(app)) p.row(ways, "globe", Parts.PURPLE, t("help_tor"), state(Tor.on(app), "tor_hint"), "", () -> app.open(new TorScreen()));
        LinearLayout strangers = p.bare(ways, null);
        p.tile(strangers, "people", Parts.AMBER, p.large() ? 36 : Parts.TILE);
        p.text(strangers, t("menu_public"), t("menu_public_hint"));
        Parts.Toggle[] others = new Parts.Toggle[1];
        others[0] = p.toggle(strangers, Model.others(app), on -> {
            if (!on) {
                Model.agree(app, false);
                return true;
            }
            app.consent(t("public_risk"), t("allow_public"), () -> {
                Model.agree(app, true);
                others[0].set(true);
            });
            return false; // the window decides
        });
        LinearLayout quic = p.bare(ways, null);
        p.tile(quic, "bolt", Parts.GREEN, p.large() ? 36 : Parts.TILE);
        p.text(quic, "QUIC (UDP 443)", t("quic"));
        p.toggle(quic, app.state().quic, on -> app.save(app.state().rules(app.state().everything, on)));

        LinearLayout sites = group(p, "expert_sites");
        p.row(sites, "globe", Parts.AZURE, t("menu_sites"), t("hint_routes"), "", () -> app.open(new RoutesScreen()));
        int must = Model.mustOpen(app).size();
        p.row(sites, "check", Parts.GREEN, t("must_title"), t("hint_must"), must > 0 ? Lang.number(must) : "", () -> app.open(new MustScreen()));
        LinearLayout ads = p.bare(sites, null);
        p.tile(ads, "guard", Parts.GREEN, p.large() ? 36 : Parts.TILE);
        TextView words = (TextView) p.text(ads, t("ads_title"), t(Model.blockAds(app) ? "ads_on" : "ads_hint")).getChildAt(1);
        p.toggle(ads, Model.blockAds(app), on -> {
            if (!Model.blockAds(app, on)) return false;
            words.setText(t(on ? "ads_on" : "ads_hint"));
            return true;
        });

        LinearLayout servers = group(p, "servers");
        p.row(servers, "list", Parts.BLUE, t("own_all"), t("hint_servers"), Lang.number(app.state().nodes.size()), () -> app.open(new KeysScreen()));

        LinearLayout exchange = group(p, "expert_exchange");
        p.row(exchange, "share", Parts.GREEN, t("help_ask_friend"), t("hint_friend"), "", () -> app.open(new NoKeyScreen()));
        p.row(exchange, "pool", Parts.PURPLE, t("pool_title"), t("pool_hint"), "", () -> app.open(new PoolScreen()));
        mobile = new UsbPanel(app);
        usb = p.row(exchange, "usb", Parts.AZURE, t("usb_title"), t("usb_hint"), "", () -> { if (app.idle()) mobile.open(); });

        LinearLayout checks = group(p, "expert_checks");
        p.row(checks, "shield", Parts.GREEN, t("safe_now"), t("hint_safe"), "", () -> app.open(new SafetyScreen()));
        p.row(checks, "direct", Parts.GREEN, t("bypass_test"), String.join(", ", Health.SITES), "", () -> app.open(new TestScreen(true, false)));
        p.row(checks, "report", Parts.PURPLE, t("menu_report"), t("hint_report"), "", () -> app.open(new ReportScreen()));
        p.row(checks, "update", Parts.AMBER, t("menu_update"), t("hint_update"), app.version(), () -> app.open(new UpdateScreen()));
    }

    /** What it is good for, or that it is on. Both beside each other would leave the title no room. */
    private String state(boolean on, String hint) { return t(on ? "way_on" : hint); }

    private LinearLayout group(Parts p, String title) {
        p.section(page, t(title));
        return p.group(page);
    }

    @Override public void refresh() {
        if (usb == null) return;
        usb.setEnabled(app.idle());
        usb.setAlpha(app.idle() ? 1 : .5f);
        if (!app.idle()) mobile.stop();
    }

    /** The proxy must never outlive a visible screen. */
    @Override public void paused() { if (mobile != null) mobile.stop(); }

    @Override public void leave() {
        if (mobile != null) mobile.stop();
        super.leave();
    }

    @Override public void closed() {
        if (mobile != null) mobile.stop();
        super.closed();
    }
}
