// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.settings;

import android.content.Intent;
import android.net.Uri;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.search.AutoWay;
import org.proxyworkbench.vpn.search.Warp;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** The terms of WARP are accepted here and nowhere else, by the person, after a look at them if they want it. */
public final class WarpScreen extends Screen {
    @Override public String title() { return "WARP"; }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), true, true);
        p.emblem(page, "guard", Parts.AZURE);
        p.lead(page, t("warp_ask"), true);
        p.risk(page, t("warp_address"));
        if (!Warp.accepted(app)) {
            p.second(page, t("warp_terms"), () -> app.launch(new Intent(Intent.ACTION_VIEW, Uri.parse(Warp.TERMS)), -1, "error_generic"));
            p.main(page, t("warp_yes"), () -> {
                Warp.accept(app);
                Model.first(app, AutoWay.Way.WARP);
            });
            if (Warp.left(app)) p.danger(page, t("warp_delete"), this::giveBack);
        } else {
            p.hint(page, "check", t("warp_on"), Parts.GREEN);
            p.main(page, t("warp_now"), () -> Model.first(app, AutoWay.Way.WARP));
            p.danger(page, t("warp_off"), this::giveBack);
        }
        p.note(p.details(page, false), t("warp_ask_more"));
        p.calm();
    }

    private void giveBack() {
        OpenNodes state = app.state();
        Look.Download network = new Look.Download(app, state, 60_000, null);
        Warp.refuse(app);
        AutoRun.withdrawn(app); // nothing goes on through it, whatever the service answers
        run(() -> {
            Warp.forget(app, state, network);
            return true;
        }, network::cancel, new Look.Answer<Boolean>() {
            @Override public void done(Boolean gone) {
                redraw();
                app.say(t("warp_gone"), Ui.GOOD);
            }
            @Override public void failed(String code) {
                String link = Look.link(app);
                app.say(link == null || link.equals("vpn") ? unreachable("") : t("warp_kept"), Ui.BAD);
            }
        });
    }
}
