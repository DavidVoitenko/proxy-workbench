// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.keys;

import android.os.Handler;
import android.os.Looper;
import android.widget.LinearLayout;
import java.io.IOException;
import java.net.InetAddress;
import java.security.SecureRandom;
import java.util.List;
import org.proxyworkbench.vpn.screens.HomeNetwork;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.servers.LocalPage;
import org.proxyworkbench.vpn.ui.Parts;

/**
 * For a television: its code opens a page of this app on a phone, and whatever somebody pastes there comes here. It is read as if
 * it had been typed on this device, so the next page shows what it is and asks before anything is saved. The page works only while
 * this one is open, and a quarter of an hour at most.
 */
public final class TypeScreen extends Screen {
    private final Handler main = new Handler(Looper.getMainLooper());
    private LocalPage server;
    private boolean alone, ended;   // no network for a phone, or the time is over

    @Override public String title() { return t("tv_phone"); }

    /** A new address each time, so Android need not bring the old one back. */
    @Override public String saved() { return null; }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        HomeNetwork.warn(p);
        if (server == null && !ended) serve();
        if (server != null) {
            p.code(page, server.url(), title(), server.url().replaceFirst("^http://", ""), false);
            LinearLayout steps = p.group(page);
            p.step(steps, 1, t("tv_phone_wifi"));
            p.step(steps, 2, t("share_step_scan"));
            p.step(steps, 3, t("tv_phone_paste"));
            p.hint(page, "lock", t("tv_phone_safe"), Parts.AMBER);
            return;
        }
        p.lead(page, t(alone ? "give_no_network" : "give_closed"), false);
        if (alone) p.main(page, t("give_hotspot"), app::networks);
        Runnable again = () -> {
            ended = false;
            redraw();
        };
        if (alone) p.quiet(page, t("help_retry"), again);
        else p.main(page, t("help_retry"), again);
    }

    private void serve() {
        List<InetAddress> places = LocalPage.places();
        alone = places.isEmpty();
        if (alone) return;
        LocalPage[] mine = new LocalPage[1];
        try {
            mine[0] = server = new LocalPage(places.get(0), text -> main.post(() -> taken(mine[0], text)), LocalPage.LIMIT_MS, new SecureRandom(),
                () -> main.post(() -> closed(mine[0])));
        } catch (IOException | RuntimeException refused) { ended = true; }
    }

    private void taken(LocalPage from, String text) {
        if (from != server || app.top() != this) return;
        AddScreen.given = true; // by the person in front of this television, who has opened the page for it
        app.take(text, true);
    }

    private void closed(LocalPage one) {
        if (one != server) return;
        server = null;
        ended = true;
        redraw();
    }

    @Override public void resumed() {
        if (alone && !LocalPage.places().isEmpty()) redraw();
        else HomeNetwork.resumed(this);
    }

    @Override public boolean working() { return server != null || super.working(); }

    @Override public void leave() {
        super.leave();
        AddScreen.given = false;
        LocalPage last = server;
        server = null;
        ended = false;
        if (last != null) last.close();
    }
}
