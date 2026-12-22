// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.content.Intent;
import android.net.Uri;
import android.provider.Settings;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.CheckBox;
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

/**
 * Gives this app and chosen keys to a phone nearby: through any app, as codes on the screen, or from a
 * page in the hotspot of this phone. Keys leave only sealed with a new password that is shown here.
 */
final class GiveScreen extends Screen {
    private static final int PORTION = 40;
    private static final String KEYS = "workbench-keys.pwb";
    private enum Way { FILE, CODES, PAGE }

    private final Set<String> chosen = new HashSet<>();
    private String password;
    private byte[] sealed;          // of the keys chosen at that moment
    private List<String> codes;
    private Uri file;
    private int number;
    private boolean sealing;
    private LocalPage server;
    private TextView served;

    /** `key` is chosen from the start, or null. */
    GiveScreen(String key) { if (key != null) chosen.add(key); }

    @Override String title() { return t("give_title"); }

    @Override void build() {
        if (sealing) ui.progress(page, t("give_sealing"), null);
        else if (server != null) serving();
        else if (codes != null) codes();
        else if (file != null) ready();
        else menu();
    }

    private void menu() {
        LinearLayout program = ui.card(page);
        ui.heading(program, t("give_app"), 18);
        ui.label(program, t("give_app_hint"), 15);
        ui.button(program, t("give_app_share"), Ui.PRIMARY, () -> app.launch(
            ShareFiles.share(ShareFiles.app(app, app.version()), LocalPage.APK, t("share")), -1, "error_generic"));

        LinearLayout keys = ui.card(page);
        ui.heading(keys, t("give_keys"), 18);
        OpenNodes state = app.state();
        if (state.nodes.isEmpty()) {
            ui.label(keys, t("keys_empty"), 15);
        } else {
            ui.note(keys, t("give_keys_hint"));
            LinearLayout list = ui.column(keys);
            int[] shown = {0};
            Button more = ui.button(keys, t("keys_show_more"), () -> { });
            ui.style(more, Ui.SECONDARY);
            Runnable next = () -> {
                int end = Math.min(state.nodes.size(), shown[0] + PORTION);
                for (; shown[0] < end; shown[0]++) {
                    OpenNodes.Node node = state.nodes.get(shown[0]);
                    CheckBox box = ui.check(list, Lang.quoted(node.name), chosen.contains(node.key));
                    box.setOnCheckedChangeListener((view, on) -> { if (on) chosen.add(node.key); else chosen.remove(node.key); });
                }
                if (end == state.nodes.size()) more.setVisibility(View.GONE);
            };
            more.setOnClickListener(v -> next.run());
            next.run();
            ui.button(keys, t("give_file"), Ui.TONAL, () -> seal(Way.FILE));
            ui.button(keys, t("give_codes"), Ui.TONAL, () -> seal(Way.CODES));
        }

        LinearLayout nearby = ui.card(page);
        ui.heading(nearby, t("give_page"), 18);
        ui.label(nearby, t("give_page_hint"), 15);
        ui.button(nearby, t("give_page_open"), Ui.TONAL, () -> { if (chosen.isEmpty()) serve(); else seal(Way.PAGE); });
        ui.button(nearby, t("give_hotspot"), Ui.SECONDARY, () -> app.launch(new Intent(Settings.ACTION_WIRELESS_SETTINGS), -1, "error_generic"));
    }

    private void seal(Way way) {
        chosen.retainAll(known());
        if (chosen.isEmpty()) {
            app.say(t("give_choose"), Ui.WAIT);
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

    private void password() {
        if (password == null) return;
        LinearLayout card = ui.card(page);
        ui.label(card, t("password"), 15);
        TextView shown = ui.code(card, password, 20);
        shown.setGravity(Gravity.CENTER);
        ui.message(card, t("give_password"), Ui.WAIT);
    }

    private void ready() {
        password();
        ui.button(page, t("give_file_share"), Ui.PRIMARY,
            () -> app.launch(ShareFiles.share(file, LocalPage.FILE, t("share")), -1, "error_generic"));
        ui.button(page, t("done"), Ui.SECONDARY, this::back);
    }

    private void codes() {
        password();
        String place = t("give_place", number + 1, codes.size());
        ui.label(page, t("give_codes_hint"), 15);
        TextView position = ui.message(page, place, Ui.IDLE);
        position.setGravity(Gravity.CENTER);
        ui.qr(page, codes.get(number), place);
        if (codes.size() > 1) {
            ui.button(page, t("next_code"), Ui.PRIMARY, () -> turn(1));
            ui.button(page, t("previous"), Ui.SECONDARY, () -> turn(codes.size() - 1));
        }
        ui.button(page, t("done"), Ui.SECONDARY, this::back);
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
            redraw();
            app.say(t("give_no_network"), Ui.WAIT);
            return;
        }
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

    private void serving() {
        ui.label(page, t("give_page_steps"), 16);
        ui.qr(page, server.url(), t("give_page_code"));
        TextView address = ui.code(page, server.url(), 16);
        address.setGravity(Gravity.CENTER);
        password();
        served = ui.message(page, "", Ui.IDLE);
        tick(server);
        ui.button(page, t("give_stop"), Ui.DANGER_OUTLINED, this::back);
    }

    /** The minutes that are left. */
    private void tick(LocalPage current) {
        if (current != server) return;
        served();
        page.postDelayed(() -> tick(current), 30_000);
    }

    private void served() {
        LocalPage current = server;
        if (current == null || app.top() != this) return;
        if (current.running()) {
            if (served != null) ui.tell(served, t("give_served", current.taken(), Math.max(1, (current.leftMs() + 59_999) / 60_000)), Ui.IDLE);
            return;
        }
        clear();
        redraw();
        app.say(t("give_closed"), Ui.WAIT);
    }

    private void clear() {
        LocalPage last = server;
        server = null;
        if (last != null) last.close();
        password = null;
        sealed = null;
        codes = null;
        file = null;
        sealing = false;
    }

    /** Back leads to the choice of keys first, and the password is gone. */
    @Override boolean back() {
        if (server == null && codes == null && file == null) return false;
        clear();
        redraw();
        return true;
    }

    @Override void closed() { clear(); }

    @Override boolean working() { return server != null || super.working(); }

    /** The page must not go on without a person who sees it. A shared file stays for the app that was chosen. */
    @Override void leave() {
        super.leave();
        sealing = false;
        if (server != null) clear();
    }

    @Override void turned() { if (server != null || codes != null) redraw(); }
}
