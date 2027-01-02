// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.keys;

import android.os.Handler;
import android.os.Looper;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.net.InetAddress;
import java.security.SecureRandom;
import java.util.List;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.screens.HomeNetwork;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.search.Known;
import org.proxyworkbench.vpn.search.Shield;
import org.proxyworkbench.vpn.servers.FamilyAddress;
import org.proxyworkbench.vpn.servers.FamilyFinds;
import org.proxyworkbench.vpn.servers.LastChange;
import org.proxyworkbench.vpn.servers.LocalPage;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.OpenStore;
import org.proxyworkbench.vpn.servers.Undo;
import org.proxyworkbench.vpn.state.Problem;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/**
 * Family: what came last and can be taken back, a link or a message of somebody close, and servers that worked today for
 * another device of the same home, once and only after a tap.
 */
public final class FamilyScreen extends Screen {
    private String code;                // of the other device, which the person has scanned or pasted, or null
    private FamilyFinds.Offer offer;
    private TextView left;
    private Runnable ticker;
    private boolean asking;

    public FamilyScreen(String code) { this.code = code; }

    @Override public String saved() { return code == null && offer == null ? super.saved() : null; }

    @Override public String title() { return t("family_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        HomeNetwork.warn(p);
        if (asking) {
            p.busy(page, t("review_checking"), () -> {
                leave();
                redraw();
            });
            return;
        }
        if (offer != null) {
            sharing(p);
            return;
        }
        if (code != null) {
            p.lead(page, t("family_local"), false);
            p.main(page, t("family_receive"), this::receive);
            return;
        }
        LastChange last = Undo.last(app);
        if (last != null) {
            p.hint(page, "check", last.address ? t("family_move_saved") : t("review_added", last.count()), Parts.GREEN);
            p.second(page, t(last.address ? "family_move_undo" : "family_undo"), () -> undo(last));
        }
        LinearLayout list = p.group(page);
        p.row(list, "scan", Parts.BLUE, t("add_scan"), () -> app.open(new ScanScreen(null)));
        p.row(list, "paste", Parts.AZURE, t("own_paste"), () -> AddScreen.paste(app));
        p.section(page, t("family_share"));
        p.note(page, t("family_how"));
        p.note(page, t("family_local"));
        p.main(page, t("family_offer"), this::offer);
    }

    private void undo(LastChange last) {
        if (!last.address && TunnelService.openSession()) {
            app.say(t("disconnect_first"), Ui.WAIT);
            return;
        }
        OpenNodes next = last.undone(app.state());
        if (next != null && !app.save(next)) return;
        Undo.forget(app);
        if (next != null && last.address) {
            try { OpenStore.secret(app, FamilyAddress.FILE, last.file); }
            catch (Exception unwritable) { /* the message can then be used again only when it is newer */ }
        }
        redraw();
        if (next == null) app.say(t("error_generic"), Ui.BAD);
        else app.say(t(last.address ? "family_move_undone" : "family_undone"), Ui.GOOD);
    }

    /** With a promise that nothing goes past the protection there is no transfer beside the VPN either. */
    private boolean barred(OpenNodes state) {
        if (Shield.unseen(app)) {
            app.say(t("family_protected"), Ui.WAIT);
            return true;
        }
        if (!AutoRun.strangers(app)) {
            app.say(t("family_need_public"), Ui.WAIT);
            return true;
        }
        return false;
    }

    private void receive() {
        if (barred(app.state())) return;
        String asked = code;
        code = null;                    // it works once
        run(() -> FamilyFinds.receive(asked), null, new Look.Answer<OpenNodes.Import>() {
            @Override public void done(OpenNodes.Import found) { app.replace(new ReviewScreen(found, null)); }
            @Override public void failed(String problem) {
                asking = false;
                redraw();
                app.say(Problem.text(problem.equals("nothing_recognized") ? "family_empty" : problem), Ui.BAD);
            }
        });
        asking = true;
        redraw();
    }

    private void offer() {
        if (barred(app.state())) return;
        List<InetAddress> places = LocalPage.places();
        if (places.isEmpty()) {
            app.say(t("family_wifi"), Ui.WAIT);
            return;
        }
        Handler main = new Handler(Looper.getMainLooper());
        boolean[] gone = {false};
        run(() -> {
            FamilyFinds.Offer opened = FamilyFinds.offer(places.get(0), Known.finds(app).today(System.currentTimeMillis(), FamilyFinds.MOST),
                new SecureRandom(), () -> main.post(this::ended));
            if (gone[0]) opened.close();
            return opened;
        }, () -> gone[0] = true, new Look.Answer<FamilyFinds.Offer>() {
                @Override public void done(FamilyFinds.Offer opened) {
                    offer = opened;
                    redraw();
                }
                @Override public void failed(String problem) { app.say(Problem.text(problem), Ui.WAIT); }
            });
    }

    private void sharing(Parts p) {
        p.code(page, offer.code, t("family_code"), t("family_code"), false);
        left = p.lead(page, "", false);
        tick();
        p.second(page, t("copy"), () -> app.copy(offer.code));
        p.quiet(page, t("share"), () -> app.shareText(offer.code));
        p.danger(page, t("give_stop"), this::stop);
    }

    private void tick() {
        still();
        FamilyFinds.Offer current = offer;
        if (current == null || page == null || left == null) return;
        Ui.put(left, t("family_left", current.count, current.leftMs() / 1000));
        ticker = this::tick;
        page.postDelayed(ticker, 1000);
    }

    private void still() {
        if (ticker != null && page != null) page.removeCallbacks(ticker);
        ticker = null;
    }

    /** The other device has the list, or the time is over. */
    private void ended() {
        FamilyFinds.Offer last = offer;
        if (last == null || last.running()) return;
        stop();
        if (app != null && app.top() == this) app.say(t(last.taken() ? "done" : "give_closed"), last.taken() ? Ui.GOOD : Ui.WAIT);
    }

    private void stop() {
        still();
        FamilyFinds.Offer last = offer;
        offer = null;
        if (last != null) last.close();
        redraw();
    }

    /** The person may leave for a chat, to send the code to the other device. The transfer ends with this page or with its time. */
    @Override public void leave() {
        still();
        asking = false;
        AddScreen.given = false; // the next text may come from another app
        super.leave();
    }

    @Override public void resumed() {
        if (offer != null) redraw();
        else HomeNetwork.resumed(this);
    }

    @Override public boolean back() {
        if (offer == null) return false;
        stop();
        return true;
    }

    @Override public void closed() {
        FamilyFinds.Offer last = offer;
        offer = null;
        if (last != null) last.close();
    }

    @Override public boolean working() { return offer != null || super.working(); }
}
