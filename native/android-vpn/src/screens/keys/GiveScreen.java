// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.keys;

import android.net.Uri;
import android.view.Gravity;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.net.InetAddress;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.ShareFiles;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.qr.QrSeries;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.search.Countries;
import org.proxyworkbench.vpn.servers.Flag;
import org.proxyworkbench.vpn.servers.Handoff;
import org.proxyworkbench.vpn.servers.LocalPage;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.PoolFile;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Problem;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;
import org.proxyworkbench.vpn.update.ApkFiles;
import org.proxyworkbench.vpn.update.Updates;

/**
 * Gives this app, and own servers if the person wants, to somebody close where GitHub does not open: a file through any app, or
 * a page in the Wi-Fi of this phone. Servers leave only sealed with a new password that is shown here.
 */
public final class GiveScreen extends Screen {
    private static final String KEYS = "workbench-keys.pwb";
    private static final int MOST = 200;       // rows, a list of a subscription can be longer
    private enum Way { FILE, CODES, PAGE }

    private final Set<String> chosen = new HashSet<>();
    private String password;
    private byte[] sealed;          // of the servers chosen at that moment
    private List<String> codes;
    private Uri file;
    private int number;
    private boolean sealing, choosing, alone;    // alone: no other phone can reach this one now
    private LocalPage server;
    private TextView served;

    /** `key` is chosen from the start, or null. */
    public GiveScreen(String key) { if (key != null) chosen.add(key); }

    @Override public String title() { return t("give_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(choosing ? t("share_what") : title(), false, true);
        if (sealing) p.busy(page, t("give_sealing"), null);
        else if (server != null) serving(p);
        else if (codes != null) codes(p);
        else if (file != null) ready(p);
        else if (choosing) choose(p);
        else if (alone) alone(p);
        else menu(p);
    }

    private void menu(Parts p) {
        p.lead(page, t("give_hint"), false);
        boolean servers = !chosen.isEmpty();
        p.row(page, "file", Parts.GREEN, t("share_file"), () -> { if (servers) seal(Way.FILE); else sendApp(); });
        p.row(page, "wifi", Parts.GREEN, t("give_page"), t("share_wifi_hint"), "", this::page);
        if (servers) p.row(page, "code", Parts.GREEN, t("give_codes"), () -> seal(Way.CODES));
        LinearLayout what = new LinearLayout(app);
        what.setGravity(Gravity.CENTER_VERTICAL);
        what.setPaddingRelative(0, p.dp(8), 0, 0);
        if (p.large()) what.setOrientation(LinearLayout.VERTICAL);
        page.addView(what, Ui.wide(0));
        TextView now = p.words(what, servers ? t("share_both", chosen.size()) : t("share_app"), 15, 400, ui.muted());
        if (!p.large()) now.setLayoutParams(Ui.share());
        Button change = p.quiet(what, t("share_change"), () -> {
            choosing = true;
            redraw();
        });
        change.setTextColor(ui.accent());
        change.setLayoutParams(new LinearLayout.LayoutParams(-2, -2));
    }

    private void sendApp() {
        app.launch(ShareFiles.share(ShareFiles.app(app, app.version()), LocalPage.APK, t("share")), -1, "error_generic");
    }

    /** The app is always handed over. Own servers are the choice. */
    private void choose(Parts p) {
        LinearLayout list = p.group(page);
        LinearLayout always = p.bare(list, null);
        p.tile(always, "phone", Parts.GREEN, p.large() ? 36 : Parts.TILE);
        p.text(always, "Workbench VPN", t("share_app_hint"));
        android.view.View mark = new android.view.View(app);
        mark.setBackground(new Parts.Mark(p));
        LinearLayout.LayoutParams mp = new LinearLayout.LayoutParams(p.dp(Parts.MARK), p.dp(Parts.MARK));
        mp.setMarginStart(p.dp(12));
        always.addView(mark, mp);
        List<OpenNodes.Node> own = KeysScreen.own(app.state());
        if (!own.isEmpty()) {
            p.section(page, t("own_yours"));
            p.note(page, t("give_keys_hint"));
            LinearLayout servers = p.group(page);
            for (OpenNodes.Node node : own.subList(0, Math.min(MOST, own.size()))) {
                LinearLayout row = p.bare(servers, null);
                String code = Flag.code(node.name);
                p.flag(row, code, p.large() ? 36 : Parts.TILE);
                p.text(row, Lang.quoted(Flag.plain(node.name)), code == null ? "" : Countries.name(code));
                p.toggle(row, chosen.contains(node.key), on -> {
                    if (on) chosen.add(node.key);
                    else chosen.remove(node.key);
                    return true;
                });
            }
        }
        p.main(page, t("done"), () -> {
            choosing = false;
            redraw();
        });
    }

    private void seal(Way way) {
        chosen.retainAll(known());
        if (chosen.isEmpty()) { // deleted meanwhile
            redraw();
            return;
        }
        String secret = Handoff.newPassword(new SecureRandom());
        String text = app.state().export(chosen);
        MainActivity owner = app;
        run(() -> {
            byte[] bytes = PoolFile.seal(text, secret.toCharArray(), new SecureRandom());
            List<String> parts = way == Way.CODES ? QrSeries.split(bytes) : null;
            Uri place = way == Way.FILE ? ShareFiles.save(owner, KEYS, bytes) : null;
            return new Object[]{bytes, parts, place};
        }, null, new Look.Answer<Object[]>() {
            @SuppressWarnings("unchecked")
            @Override public void done(Object[] result) {
                sealing = false;
                password = secret;
                sealed = (byte[]) result[0];
                codes = (List<String>) result[1];
                file = (Uri) result[2];
                number = 0;
                if (way == Way.PAGE) serve();
                else redraw();
            }
            @Override public void failed(String code) {
                sealing = false;
                redraw();
                app.say(Problem.text(code), Ui.BAD);
            }
        });
        sealing = true;
        redraw();
    }

    private Set<String> known() {
        Set<String> keys = new HashSet<>();
        for (OpenNodes.Node node : app.state().nodes) keys.add(node.key);
        return keys;
    }

    private void password(Parts p) {
        if (password == null) return;
        LinearLayout card = p.card(page);
        p.words(card, t("password"), 15, 500, ui.muted());
        TextView shown = p.words(card, "", 22, 700, ui.text());
        shown.setTypeface(android.graphics.Typeface.MONOSPACE, android.graphics.Typeface.BOLD);
        shown.setTextDirection(android.view.View.TEXT_DIRECTION_LTR);
        shown.setTextAlignment(android.view.View.TEXT_ALIGNMENT_VIEW_START);
        shown.setText(password);
        shown.setHyphenationFrequency(android.text.Layout.HYPHENATION_FREQUENCY_NONE);
        shown.setPadding(0, p.dp(8), 0, p.dp(8));
        p.note(card, t("give_password"));
    }

    private void ready(Parts p) {
        password(p);
        p.main(page, t("share_servers"), () -> app.launch(ShareFiles.share(file, LocalPage.FILE, t("share")), -1, "error_generic"));
        p.second(page, t("give_app_share"), this::sendApp);
        p.quiet(page, t("done"), this::back);
    }

    private void codes(Parts p) {
        String place = t("give_place", number + 1, codes.size());
        p.code(page, codes.get(number), place, codes.size() > 1 ? place : t("give_codes_hint"), false);
        if (codes.size() > 1) {
            p.lead(page, t("give_codes_hint"), false);
            p.main(page, t("next_code"), () -> turn(1));
        }
        password(p);
        p.quiet(page, t("done"), this::back);
    }

    private void turn(int step) {
        number = (number + step) % codes.size();
        redrawHere(); // the other phone looks at the code all the time
    }

    // ---- The page ----

    private void serve() {
        List<InetAddress> places = LocalPage.places();
        if (places.isEmpty()) {
            clear();
            alone = true;
            redraw();
            return;
        }
        alone = false;
        try {
            File apk = new ApkFiles(app).file();
            List<LocalPage.Item> items = new ArrayList<>();
            items.add(new LocalPage.Item(Updates.fileName(app.version()), LocalPage.APK, apk.length(), () -> new FileInputStream(apk)));
            byte[] keys = sealed;
            if (keys != null) items.add(new LocalPage.Item(KEYS, LocalPage.FILE, keys.length, () -> new ByteArrayInputStream(keys)));
            android.os.Handler main = new android.os.Handler(android.os.Looper.getMainLooper());
            server = new LocalPage(places.get(0), items, LocalPage.LIMIT_MS, new SecureRandom(), () -> main.post(this::served));
        } catch (Exception refused) {
            clear();
            redraw();
            app.say(t("error_generic"), Ui.BAD);
            return;
        }
        redraw();
    }

    /** Neither Wi-Fi nor a hotspot is on. The page goes on by itself when the person comes back with one of them. */
    private void alone(Parts p) {
        p.lead(page, t("give_no_network"), false);
        p.main(page, t("give_hotspot"), app::networks);
        p.quiet(page, t("help_retry"), this::page);
    }

    private void page() { if (chosen.isEmpty()) serve(); else seal(Way.PAGE); }

    @Override public void resumed() { if (alone && !LocalPage.places().isEmpty()) page(); }

    private void serving(Parts p) {
        p.code(page, server.url(), t("give_page_code"), server.url().replaceFirst("^https?://", ""), false);
        LinearLayout steps = p.group(page);
        p.step(steps, 1, t("share_step_wifi"));
        p.step(steps, 2, t("share_step_scan"));
        password(p);
        served = p.lead(page, "", false);
        served.setAccessibilityLiveRegion(android.view.View.ACCESSIBILITY_LIVE_REGION_POLITE);
        tick(server);
        p.second(page, t("give_hotspot"), app::networks);
        p.danger(page, t("give_stop"), this::back);
    }

    /** The minutes that are left. */
    private Runnable ticker;

    private void stopTicker() {
        if (ticker != null && page != null) page.removeCallbacks(ticker);
        ticker = null;
    }

    private void tick(LocalPage current) {
        stopTicker();
        if (current != server || page == null) return;
        served();
        ticker = () -> tick(current);
        page.postDelayed(ticker, 30_000);
    }

    private void served() {
        LocalPage current = server;
        if (current == null || app.top() != this) return;
        if (current.running()) {
            if (served != null) Ui.put(served, t("give_served", current.taken(), Math.max(1, (current.leftMs() + 59_999) / 60_000)));
            return;
        }
        clear();
        redraw();
        app.say(t("give_closed"), Ui.WAIT);
    }

    private void clear() {
        stopTicker();
        LocalPage last = server;
        server = null;
        if (last != null) last.close();
        password = null;
        sealed = null;
        codes = null;
        file = null;
        sealing = false;
    }

    /** Back leads to the first form of this page, and the password is gone. */
    @Override public boolean back() {
        if (choosing || alone) {
            choosing = alone = false;
            redraw();
            return true;
        }
        if (server == null && codes == null && file == null) return false;
        clear();
        redraw();
        return true;
    }

    @Override public void paused() {
        stopTicker();
        super.paused();
    }

    @Override public void closed() { clear(); }

    @Override public boolean working() { return server != null || super.working(); }

    /** The page must not go on without a person who sees it. A shared file stays for the app that was chosen. */
    @Override public void leave() {
        stopTicker();
        super.leave();
        sealing = false;
        if (server != null) clear();
    }

    @Override public void turned() { if (server != null || codes != null) redraw(); }
}
