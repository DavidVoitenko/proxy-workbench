// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.net.Uri;

/** Downloads a subscription. The core goes around a block of its address, and then tries the keys that are here. */
final class LoadScreen extends Screen {
    private final String address;
    private boolean start, loading;

    /** `start`: the person has asked for exactly this download, so there is nothing more to ask. */
    LoadScreen(String address, boolean start) {
        this.address = address;
        this.start = start;
    }

    @Override String saved() { return null; }

    @Override String title() { return t("subscription_title"); }

    @Override void build() {
        if (start) {
            start = false;
            load();
        }
        String host = String.valueOf(Uri.parse(address).getHost());
        if (loading) {
            ui.progress(page, t("subscription_loading", host), () -> {
                leave();
                app.onBackPressed();
            });
        } else {
            ui.label(page, t("subscription_ask", host), 16);
            ui.button(page, t("subscription_load"), Ui.PRIMARY, () -> {
                start = true;
                redraw();
            });
        }
    }

    @Override void leave() {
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
                    app.replace(new ReviewScreen(list, address));
                    return;
                }
                redraw(); // first, because save() may have something to say on this page
                if (app.save(app.state().subscribe(list, address))) app.home(t("subscription_done", list.nodes.size()), Ui.GOOD);
            }
            @Override public void failed(String code) {
                loading = false;
                redraw();
                // Whatever came from there, it was an address and not a key that the person gave us.
                app.say(Problem.name(code).equals("error_key") ? t("take_page") : code.equals("failed") || code.equals("subscription_unreachable")
                    ? unreachable(Problem.text("subscription_unreachable")) : Problem.text(code), Ui.BAD);
            }
        });
        loading = true;
    }
}
