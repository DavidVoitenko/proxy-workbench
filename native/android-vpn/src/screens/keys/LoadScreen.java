// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.keys;

import android.net.Uri;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Problem;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** Downloads the list behind a link. The core goes around a block of its address, and then tries the servers that are here. */
public final class LoadScreen extends Screen {
    private final String address;
    private final boolean given;
    private boolean start, loading;

    /** `start`: the person has asked for exactly this download, so there is nothing more to ask. */
    public LoadScreen(String address, boolean start) {
        this.address = address;
        this.start = start;
        given = AddScreen.given;
    }

    @Override public String saved() { return null; }

    @Override public String title() { return t("subscription_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), true, true);
        if (start) {
            start = false;
            load();
        }
        String host = String.valueOf(Uri.parse(address).getHost());
        if (loading) {
            p.busy(page, t("subscription_loading", host), () -> {
                leave();
                app.onBackPressed();
            });
        } else {
            p.art(page, "server", 172);
            p.lead(page, t("subscription_ask", host), true);
            p.main(page, t("subscription_load"), () -> {
                start = true;
                redraw();
            });
        }
        p.calm();
    }

    @Override public void leave() {
        loading = false;
        super.leave();
    }

    private void load() {
        OpenNodes state = app.state();
        boolean known = address.equals(state.subscription);
        Look.Download network = new Look.Download(app, state, 2 * 60_000L, null);
        run(() -> OpenNodes.fetch(address, network), network::cancel, new Look.Answer<OpenNodes.Import>() {
            @Override public void done(OpenNodes.Import list) {
                loading = false;
                if (!known) {
                    AddScreen.given = given;
                    app.replace(new ReviewScreen(list, address));
                    AddScreen.given = false;
                    return;
                }
                redraw(); // first, because save() may have something to say on this page
                if (app.save(app.state().subscribe(list, address))) app.home(t("subscription_done", list.nodes.size()), Ui.GOOD);
            }
            @Override public void failed(String code) {
                loading = false;
                redraw();
                // Whatever came from there, it was an address and not a server that the person gave us.
                app.say(Problem.name(code).equals("error_key") ? t("take_page") : code.equals("failed") || code.equals("subscription_unreachable")
                    ? unreachable(Problem.text("subscription_unreachable")) : Problem.text(code), Ui.BAD);
            }
        });
        loading = true;
    }
}
