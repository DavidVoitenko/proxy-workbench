// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.net.Uri;
import android.widget.EditText;
import android.widget.LinearLayout;
import java.io.File;
import java.io.FileOutputStream;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * A .pwopen file that somebody handed over. Its sums prove nothing about the author, so an app inside is
 * offered only when Android confirms the certificate of the installed one.
 */
final class ReceiveScreen extends Screen {
    private final Handoff bundle;
    private boolean checking, opened;
    private OpenNodes.Import keys;
    private final Map<Handoff.Item, Updates.Verdict> apps = new LinkedHashMap<>();
    private File installer;
    private String installerVersion;

    ReceiveScreen(Handoff bundle) { this.bundle = bundle; }

    @Override String saved() { return bundle == null ? super.saved() : null; }

    @Override String title() { return t("receive_title"); }

    @Override void build() {
        if (bundle == null) {
            ui.label(page, t("receive_hint"), 16);
            ui.button(page, t("add_file"), Ui.PRIMARY, () -> app.pick("*/*"));
            ui.button(page, t("add_scan"), Ui.TONAL, () -> app.open(new ScanScreen(null)));
        } else if (checking) {
            ui.progress(page, t("receive_checking"), () -> {
                leave();
                redraw();
            });
        } else if (!opened) {
            locked();
        } else {
            contents();
        }
    }

    @Override void picked(Uri document) { app.openFile(document); }

    @Override void leave() {
        checking = false;
        super.leave();
    }

    @Override void closed() {
        try { if (bundle != null) bundle.close(); }
        catch (java.io.IOException ignored) { }
    }

    private void list(LinearLayout card) {
        if (bundle.hasKeys) ui.label(card, "• " + (keys == null ? t("receive_has_keys") : t("receive_keys", keys.nodes.size())), 16);
        for (Handoff.Item item : bundle.files) {
            Updates.Verdict verdict = apps.get(item);
            ui.label(card, "• " + item.name + " · " + Lang.size(item.size), 16);
            if (opened) ui.note(card, item.apk() ? verdict(verdict) : t("receive_other"));
        }
    }

    private void locked() {
        list(ui.card(page));
        EditText password = bundle.sealed ? ui.password(page, t("password")) : null;
        if (!bundle.sealed) ui.message(page, t("receive_unsealed"), Ui.WAIT);
        ui.button(page, t("receive_check"), Ui.PRIMARY, () -> {
            char[] typed = password == null ? new char[0] : PasswordScreen.take(password);
            if (password != null && typed.length == 0) Ui.missing(password);
            else check(typed);
        });
    }

    private static final class Found {
        OpenNodes.Import keys;
        final Map<Handoff.Item, Updates.Verdict> apps = new LinkedHashMap<>();
        File installer;
        String version;
    }

    private void check(char[] password) {
        MainActivity owner = app;
        long now = System.currentTimeMillis() / 1000;
        run(() -> {
            Found found = new Found();
            if (bundle.sealed) {
                String text = bundle.unlock(password, now);
                if (text != null) found.keys = OpenNodes.parse(text);
            }
            ApkFiles inspector = new ApkFiles(owner);
            Updates.Apk own = inspector.own();
            for (Handoff.Item item : bundle.files) {
                if (!item.apk()) continue;
                File copy = ShareFiles.create(owner, item.name);
                boolean kept = false;
                try {
                    try (FileOutputStream stream = new FileOutputStream(copy)) { bundle.copy(item, stream); }
                    Updates.Apk apk = inspector.inspect(copy);
                    Updates.Verdict verdict = Updates.judge(own, apk);
                    found.apps.put(item, verdict);
                    if (verdict == Updates.Verdict.NEWER && found.installer == null) {
                        found.installer = copy;
                        found.version = apk.version;
                        kept = true;
                    }
                } finally {
                    if (!kept) copy.delete();
                }
            }
            return found;
        }, null, new Look.Answer<Found>() {
            @Override public void done(Found found) {
                checking = false;
                opened = true;
                keys = found.keys;
                apps.putAll(found.apps);
                installer = found.installer;
                installerVersion = found.version;
                redraw();
            }
            @Override public void failed(String code) {
                checking = false;
                redraw();
                app.say(Problem.text(code.equals("failed") ? "invalid_file" : code), Ui.BAD);
            }
        });
        checking = true;
        redraw();
    }

    private void contents() {
        list(ui.card(page));
        if (bundle.hasKeys && keys == null) ui.message(page, t("receive_expired"), Ui.WAIT);
        if (keys != null) ui.button(page, t("receive_add"), Ui.PRIMARY, () -> app.open(new ReviewScreen(keys, null)));
        if (installer != null) ui.button(page, t("update_install", installerVersion), Ui.TONAL, () -> UpdateScreen.install(app, installer));
    }

    static String verdict(Updates.Verdict verdict) {
        if (verdict == null) return "";
        switch (verdict) {
            case NEWER: return Lang.t("apk_newer");
            case SAME: case OLDER: return Lang.t("apk_older");
            case OTHER_PUBLISHER: return Lang.t("apk_stranger");
            case OTHER_APP: return Lang.t("apk_other");
            default: return Lang.t("apk_damaged");
        }
    }
}
