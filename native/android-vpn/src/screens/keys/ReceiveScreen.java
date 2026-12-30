// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.keys;

import android.net.Uri;
import android.widget.EditText;
import android.widget.LinearLayout;
import java.io.File;
import java.io.FileOutputStream;
import java.util.LinkedHashMap;
import java.util.Map;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.ShareFiles;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.screens.settings.UpdateScreen;
import org.proxyworkbench.vpn.servers.Handoff;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Problem;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;
import org.proxyworkbench.vpn.update.ApkFiles;
import org.proxyworkbench.vpn.update.Delivery;
import org.proxyworkbench.vpn.update.Updates;

/**
 * A .pwopen file that somebody handed over. Its sums prove nothing about the author, so an app inside is
 * offered only when Android confirms the certificate of the installed one.
 */
public final class ReceiveScreen extends Screen {
    private final Handoff bundle;
    private boolean checking, opened;
    private OpenNodes.Import keys;
    private final Map<Handoff.Item, Updates.Verdict> apps = new LinkedHashMap<>();
    private File installer;
    private String installerVersion;

    public ReceiveScreen(Handoff bundle) { this.bundle = bundle; }

    @Override public String saved() { return bundle == null ? super.saved() : null; }

    @Override public String title() { return t("receive_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        if (checking) {
            p.busy(page, t("receive_checking"), () -> {
                leave();
                redraw();
            });
            return;
        }
        if (bundle == null) {
            p.lead(page, t("receive_hint"), false);
            p.pair(page, t("add_file"), () -> app.pick("*/*"), "scan", t("add_scan"), () -> app.open(new ScanScreen(null)));
        } else if (!opened) {
            locked(p);
        } else {
            contents(p);
        }
    }

    @Override public void picked(Uri document) { app.openFile(document); }

    @Override public void leave() {
        checking = false;
        super.leave();
    }

    @Override public void closed() {
        try { if (bundle != null) bundle.close(); }
        catch (java.io.IOException ignored) { }
    }

    private void list(Parts p) {
        LinearLayout card = p.group(page);
        if (bundle.hasKeys) {
            LinearLayout row = p.bare(card, null);
            p.tile(row, "server", Parts.BLUE, p.large() ? 36 : Parts.TILE);
            p.text(row, t("servers"), keys == null ? t("receive_has_keys") : t("receive_keys", keys.nodes.size()));
        }
        for (Handoff.Item item : bundle.files) {
            Updates.Verdict verdict = apps.get(item);
            boolean good = verdict == Updates.Verdict.NEWER || verdict == Updates.Verdict.SAME || verdict == Updates.Verdict.OLDER;
            // A store signs its packages with another key, so the package of the project would look like that of a stranger there.
            boolean plain = !opened || Delivery.STORE && item.apk();
            LinearLayout row = p.bare(card, null);
            p.tile(row, item.apk() ? "phone" : "file", plain || good ? Parts.GREEN : Parts.AMBER, p.large() ? 36 : Parts.TILE);
            p.text(row, item.name, plain ? Lang.size(item.size) : item.apk() ? verdict(verdict) : t("receive_other"));
        }
    }

    private void locked(Parts p) {
        list(p);
        EditText password = null;
        if (bundle.sealed) {
            Parts.Field field = p.new Field(page, "lock", t("password"), t("password"), false);
            field.password();
            password = field.edit;
        } else {
            p.hint(page, "lock", t("receive_unsealed"), Parts.AMBER);
        }
        EditText typing = password;
        p.main(page, t("receive_check"), () -> {
            char[] typed = typing == null ? new char[0] : PasswordScreen.take(typing);
            if (typing != null && typed.length == 0) Ui.missing(typing);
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

    private void contents(Parts p) {
        list(p);
        if (bundle.hasKeys && keys == null) p.hint(page, "clock", t("receive_expired"), Parts.AMBER);
        if (keys != null) p.main(page, t("receive_add"), () -> app.open(new ReviewScreen(keys, null)));
        if (installer == null || Delivery.STORE) return;
        String text = t("update_install", installerVersion);
        Runnable install = () -> UpdateScreen.install(app, installer);
        if (keys == null) p.main(page, text, install);
        else p.second(page, text, install);
    }

    static String verdict(Updates.Verdict verdict) {
        if (verdict == null) return "";
        switch (verdict) {
            case NEWER: return Lang.t("apk_newer");
            case SAME: case OLDER: return Lang.t("apk_older");
            case OTHER_DEVICE: return Lang.t("apk_device");
            case OTHER_PUBLISHER: return Lang.t("apk_stranger");
            case OTHER_APP: return Lang.t("apk_other");
            default: return Lang.t("apk_damaged");
        }
    }
}
