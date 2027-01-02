// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.text.Editable;
import android.view.View;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.net.InetAddress;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.List;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.ShareFiles;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.screens.keys.ScanScreen;
import org.proxyworkbench.vpn.servers.Handoff;
import org.proxyworkbench.vpn.servers.LocalPage;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.MoveStore;
import org.proxyworkbench.vpn.state.PhoneMove;
import org.proxyworkbench.vpn.state.Problem;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Remote;
import org.proxyworkbench.vpn.ui.Ui;
import org.proxyworkbench.vpn.update.ApkFiles;
import org.proxyworkbench.vpn.update.Updates;

/**
 * Moves own servers, starred and banned servers, routing rules and settings between two phones in one step.
 * Uses the existing .pwopen container (Handoff), PWQ2 QR series (QrSeries) and LocalPage.
 */
public final class MoveScreen extends Screen {
    private enum Stage {
        MENU, OLD_LOADING, OLD_CHOOSE, SEALING, OLD_CODES, OLD_FILE, OLD_PAGE, OLD_ALONE,
        NEW_CHOOSE, LOCKED, CHECKING, PREVIEW, APPLYING
    }

    private Stage stage;
    private Handoff bundle;
    private PhoneMove.Snapshot outgoing;
    private PhoneMove.Snapshot incoming;
    private boolean currentHasData;
    private String password;
    private byte[] sealed;
    private List<String> codes;
    private Uri file;
    private int number;
    private boolean ended; // the page for the other phone was closed when the person left
    private LocalPage server;
    private TextView served;
    private Runnable ticker;

    public MoveScreen() { this(Stage.MENU); }

    public MoveScreen(boolean receiveFirst) { this(receiveFirst ? Stage.NEW_CHOOSE : Stage.MENU); }

    public MoveScreen(Handoff bundle) {
        this.bundle = bundle;
        this.stage = bundle == null ? Stage.NEW_CHOOSE : Stage.LOCKED;
    }

    private MoveScreen(Stage start) { this.stage = start; }

    @Override public String title() { return t("move_title"); }

    @Override public String saved() {
        return stage == Stage.MENU || stage == Stage.OLD_CHOOSE || stage == Stage.NEW_CHOOSE ? super.saved() : null;
    }

    @Override public boolean awake() {
        return stage == Stage.OLD_CODES || server != null || working();
    }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        HomeNetwork.warn(p);
        switch (stage) {
            case MENU: menu(p); break;
            case OLD_LOADING: p.busy(page, t("move_preparing"), this::toMenu); break;
            case OLD_CHOOSE: oldChoose(p); break;
            case SEALING: p.busy(page, t("move_sealing"), () -> { clearOutgoing(); stage = Stage.OLD_CHOOSE; redraw(); }); break;
            case OLD_CODES: oldCodes(p); break;
            case OLD_FILE: oldFile(p); break;
            case OLD_PAGE: oldServing(p); break;
            case OLD_ALONE: oldAlone(p); break;
            case NEW_CHOOSE: newChoose(p); break;
            case LOCKED: locked(p); break;
            case CHECKING: p.busy(page, t("move_checking"), () -> { stage = Stage.LOCKED; redraw(); }); break;
            case PREVIEW: preview(p); break;
            case APPLYING: p.busy(page, t("move_applying"), null); break;
        }
    }

    private void menu(Parts p) {
        p.lead(page, t("move_lead"), false);
        LinearLayout list = p.group(page);
        p.row(list, "share", Parts.GREEN, t("move_old"), t("move_old_hint"), "", this::startOld);
        p.row(list, "inbox", Parts.AZURE, t("move_new"), t("move_new_hint"), "", () -> {
            stage = Stage.NEW_CHOOSE;
            redraw();
        });
    }

    // ---- Old phone ----

    private void startOld() {
        stage = Stage.OLD_LOADING;
        redraw();
        MainActivity owner = app;
        run(() -> MoveStore.capture(owner), null, new Look.Answer<PhoneMove.Snapshot>() {
            @Override public void done(PhoneMove.Snapshot snapshot) {
                outgoing = snapshot;
                stage = Stage.OLD_CHOOSE;
                redraw();
            }
            @Override public void failed(String code) {
                stage = Stage.MENU;
                redraw();
                app.say(Problem.text(code), Ui.BAD);
            }
        });
    }

    private void oldChoose(Parts p) {
        if (outgoing == null) {
            startOld();
            return;
        }
        PhoneMove.Summary summary = PhoneMove.Summary.of(outgoing, true);
        LinearLayout card = p.card(page);
        p.words(card, t("move_old_lead"), 15, 500, ui.muted());
        p.words(card, summary.line(), 18, 650, ui.text());
        for (String line : summary.details(outgoing)) p.note(card, line);
        p.note(page, t("move_stays"));
        LinearLayout ways = p.group(page);
        p.row(ways, "code", Parts.GREEN, t("move_way_qr"), t("move_way_qr_hint"), "", () -> seal(Stage.OLD_CODES));
        p.row(ways, "file", Parts.BLUE, t("move_way_file"), t("move_way_file_hint"), "", () -> seal(Stage.OLD_FILE));
        p.row(ways, "wifi", Parts.AZURE, t("move_way_wifi"), t("move_way_wifi_hint"), "", () -> seal(Stage.OLD_PAGE));
    }

    private void seal(Stage target) {
        PhoneMove.Snapshot snapshot = outgoing;
        if (snapshot == null) return;
        String secret = Handoff.newPassword(new SecureRandom());
        String version = app.version();
        long now = System.currentTimeMillis() / 1000L;
        MainActivity owner = app;
        stage = Stage.SEALING;
        redraw();
        run(() -> {
            byte[] bytes = PhoneMove.pack(snapshot, secret.toCharArray(), version, now, new SecureRandom());
            List<String> qr = target == Stage.OLD_CODES ? PhoneMove.toQr(bytes) : null;
            Uri saved = target == Stage.OLD_FILE ? ShareFiles.save(owner, PhoneMove.FILE_NAME, bytes) : null;
            return new Object[]{bytes, qr, saved};
        }, null, new Look.Answer<Object[]>() {
            @SuppressWarnings("unchecked")
            @Override public void done(Object[] result) {
                password = secret;
                sealed = (byte[]) result[0];
                codes = (List<String>) result[1];
                file = (Uri) result[2];
                number = 0;
                if (target == Stage.OLD_PAGE) serve();
                else {
                    stage = target;
                    redraw();
                }
            }
            @Override public void failed(String code) {
                clearOutgoing();
                stage = Stage.OLD_CHOOSE;
                redraw();
                app.say("too_large_for_qr".equals(code) ? t("move_qr_too_big") : Problem.text(code), Ui.BAD);
            }
        });
    }

    private void phraseCard(Parts p) {
        if (password == null) return;
        LinearLayout card = p.card(page);
        p.words(card, t("move_phrase"), 15, 500, ui.muted());
        TextView shown = p.words(card, "", 22, 700, ui.text());
        shown.setTypeface(android.graphics.Typeface.MONOSPACE, android.graphics.Typeface.BOLD);
        shown.setTextDirection(View.TEXT_DIRECTION_LTR);
        shown.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
        shown.setText(password);
        shown.setHyphenationFrequency(android.text.Layout.HYPHENATION_FREQUENCY_NONE);
        shown.setPadding(0, p.dp(8), 0, p.dp(8));
        p.note(card, t("move_phrase_once"));
    }

    private void oldCodes(Parts p) {
        String place = t("move_code_place", number + 1, codes.size());
        p.code(page, codes.get(number), place, codes.size() > 1 ? place : t("move_codes_hint"), false);
        if (codes.size() > 1) {
            p.lead(page, t("move_codes_hint"), false);
            p.main(page, t("move_next_code"), () -> turn(1));
            p.second(page, t("move_prev_code"), () -> turn(-1));
        }
        phraseCard(p);
        p.quiet(page, t("done"), this::toMenu);
    }

    private void turn(int step) {
        if (codes == null || codes.isEmpty()) return;
        number = (number + step + codes.size()) % codes.size();
        redrawHere();
    }

    private void oldFile(Parts p) {
        phraseCard(p);
        p.main(page, t("move_send_file"), () -> app.launch(ShareFiles.share(file, LocalPage.FILE, title()), -1, "error_generic"));
        p.quiet(page, t("done"), this::toMenu);
    }

    private void serve() {
        List<InetAddress> places = LocalPage.places();
        if (places.isEmpty()) {
            stopServer();
            stage = Stage.OLD_ALONE;
            redraw();
            return;
        }
        try {
            File apk = new ApkFiles(app).file();
            byte[] payload = sealed;
            List<LocalPage.Item> items = new ArrayList<>();
            items.add(new LocalPage.Item(Updates.fileName(app.version()), LocalPage.APK, apk.length(), () -> new FileInputStream(apk)));
            items.add(new LocalPage.Item(PhoneMove.FILE_NAME, LocalPage.FILE, payload.length, () -> new ByteArrayInputStream(payload)));
            Handler main = new Handler(Looper.getMainLooper());
            server = new LocalPage(places.get(0), items, LocalPage.LIMIT_MS, new SecureRandom(), () -> main.post(this::served));
            stage = Stage.OLD_PAGE;
        } catch (Exception refused) {
            clearOutgoing();
            stage = Stage.OLD_CHOOSE;
            redraw();
            app.say(t("error_generic"), Ui.BAD);
            return;
        }
        redraw();
    }

    private void oldAlone(Parts p) {
        p.lead(page, t("give_no_network"), false);
        p.main(page, t("give_hotspot"), app::networks);
        p.quiet(page, t("help_retry"), this::serve);
    }

    private void oldServing(Parts p) {
        if (server == null) return;
        p.code(page, server.url(), t("give_page_code"), server.url().replaceFirst("^https?://", ""), false);
        p.note(page, t("move_wifi_note"));
        phraseCard(p);
        served = p.lead(page, "", false);
        served.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        tick(server);
        p.second(page, t("give_hotspot"), app::networks);
        p.danger(page, t("give_stop"), this::toMenu);
    }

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
        clearOutgoing();
        stage = Stage.OLD_CHOOSE;
        redraw();
        app.say(t("give_closed"), Ui.WAIT);
    }

    // ---- New phone ----

    private void newChoose(Parts p) {
        p.lead(page, t("move_new_lead"), false);
        if (Remote.camera(app)) {
            p.main(page, t("move_scan_code"), () -> app.open(new ScanScreen(null)));
            p.second(page, t("move_open_file"), () -> app.pick("*/*"));
        } else {
            p.note(page, t("scan_no_camera"));
            p.main(page, t("move_open_file"), () -> app.pick("*/*"));
        }
    }

    private void locked(Parts p) {
        p.lead(page, t("move_locked_hint"), false);
        Parts.Field field = p.new Field(page, "lock", t("move_phrase"), t("move_phrase"), false);
        field.password();
        EditText typing = field.edit;
        p.main(page, t("password_open"), () -> {
            char[] typed = take(typing);
            if (typed.length == 0) Ui.missing(typing);
            else unlock(typed);
        });
    }

    private static char[] take(EditText field) {
        Editable text = field.getText();
        char[] chars = new char[text.length()];
        text.getChars(0, chars.length, chars, 0);
        text.clear();
        return PhoneMove.normalizeDigits(chars);
    }

    private void unlock(char[] typed) {
        Handoff current = bundle;
        if (current == null) {
            stage = Stage.NEW_CHOOSE;
            redraw();
            return;
        }
        long now = System.currentTimeMillis() / 1000L;
        MainActivity owner = app;
        stage = Stage.CHECKING;
        redraw();
        run(() -> {
            PhoneMove.Snapshot parsed = PhoneMove.unpack(current, typed, now);
            boolean hasData = MoveStore.capture(owner).hasUserData();
            return new Object[]{parsed, hasData};
        }, null, new Look.Answer<Object[]>() {
            @Override public void done(Object[] result) {
                incoming = (PhoneMove.Snapshot) result[0];
                currentHasData = Boolean.TRUE.equals(result[1]);
                stage = Stage.PREVIEW;
                redraw();
            }
            @Override public void failed(String code) {
                stage = Stage.LOCKED;
                redraw();
                app.say(Problem.text("failed".equals(code) || code.startsWith("invalid_") ? "invalid_file" : code), Ui.BAD); // it is a file here, never a link
            }
        });
    }

    private void preview(Parts p) {
        if (incoming == null) {
            stage = Stage.NEW_CHOOSE;
            redraw();
            return;
        }
        boolean warpAccepted = org.proxyworkbench.vpn.search.Warp.accepted(app);
        PhoneMove.Summary summary = PhoneMove.Summary.of(incoming, warpAccepted);
        LinearLayout card = p.card(page);
        p.words(card, t("move_preview_title"), 15, 500, ui.muted());
        p.words(card, summary.line(), 18, 650, ui.text());
        for (String line : summary.details(incoming)) p.note(card, line);
        if (summary.needsWarpConsent) p.hint(page, "guard", t("move_warp_note"), Parts.AMBER);
        if (incoming.strangers && !org.proxyworkbench.vpn.search.AutoRun.strangers(app)) p.risk(page, t("way_risk"));
        if (!app.idle()) p.hint(page, "help", t("disconnect_first"), Parts.AMBER);
        p.main(page, t("move_replace"), () -> {
            if (currentHasData) app.confirm(t("move_replace_ask"), t("move_replace"), () -> apply(PhoneMove.Mode.REPLACE));
            else apply(PhoneMove.Mode.REPLACE);
        });
        p.second(page, t("move_add"), () -> apply(PhoneMove.Mode.ADD));
        p.note(page, t("move_no_autoconnect"));
    }

    private void apply(PhoneMove.Mode mode) {
        if (!app.idle()) {
            app.say(t("disconnect_first"), Ui.WAIT);
            return;
        }
        PhoneMove.Snapshot chosen = incoming;
        if (chosen == null) return;
        MainActivity owner = app;
        stage = Stage.APPLYING;
        redraw();
        run(() -> MoveStore.apply(owner, chosen, mode), null, new Look.Answer<MoveStore.Applied>() {
            @Override public void done(MoveStore.Applied applied) {
                app.store = applied.store;
                clearAll();
                app.home(t("move_done"), Ui.GOOD);
                if (applied.lookChanged) app.recreate();
            }
            @Override public void failed(String code) {
                stage = Stage.PREVIEW;
                redraw();
                app.say(Problem.text(code), Ui.BAD);
            }
        });
    }

    // ---- Navigation and cleanup ----

    @Override public void picked(Uri document) { app.openFile(document); }

    @Override public void resumed() {
        if (ended) {
            ended = false;
            redrawHere();
        } else if (stage == Stage.OLD_ALONE && sealed != null && !LocalPage.places().isEmpty()) {
            serve();
        } else {
            HomeNetwork.resumed(this);
        }
    }

    @Override public boolean back() {
        if (stage == Stage.MENU) return false;
        if (stage == Stage.OLD_CODES || stage == Stage.OLD_FILE || stage == Stage.OLD_PAGE || stage == Stage.OLD_ALONE) {
            clearOutgoing();
            stage = Stage.OLD_CHOOSE;
            redraw();
            return true;
        }
        if (stage == Stage.OLD_CHOOSE || stage == Stage.NEW_CHOOSE) {
            toMenu();
            return true;
        }
        return false;
    }

    private void toMenu() {
        clearOutgoing();
        stage = Stage.MENU;
        redraw();
    }

    private void stopServer() {
        stopTicker();
        LocalPage last = server;
        server = null;
        if (last != null) last.close();
    }

    private void clearOutgoing() {
        stopServer();
        password = null;
        sealed = null;
        codes = null;
        file = null;
    }

    private void clearAll() {
        clearOutgoing();
        incoming = null;
        Handoff open = bundle;
        bundle = null;
        if (open != null) {
            try { open.close(); }
            catch (java.io.IOException ignored) { }
        }
    }

    @Override public void paused() {
        stopTicker();
        super.paused();
    }

    @Override public void leave() {
        stopTicker();
        super.leave();
        if (server == null) return;
        clearOutgoing();
        if (stage == Stage.OLD_PAGE) { // its code leads nowhere from now on
            stage = Stage.OLD_CHOOSE;
            ended = true;
        }
    }

    @Override public void closed() { clearAll(); }

    @Override public void turned() {
        if (stage == Stage.OLD_PAGE || stage == Stage.OLD_CODES) redraw();
    }
}
