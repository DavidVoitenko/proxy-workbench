// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.content.Context;
import android.content.Intent;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.io.File;
import java.net.URI;
import java.util.ArrayList;
import java.util.List;

/** A new version, only when the person asks. The certificate of the file decides, not the place it came from. */
final class UpdateScreen extends Screen {
    private Updates.Found found;
    private File file;
    private String version;
    private String busy;            // the name of the text about the present work
    private TextView words;

    @Override String title() { return t("update_title"); }

    @Override void build() {
        ui.label(page, t("update_now", app.version()), 16);
        if (busy != null) {
            LinearLayout box = ui.progress(page, t(busy), () -> {
                leave();
                redraw();
            });
            words = (TextView) box.getTag();
            return;
        }
        if (file != null) {
            ui.message(page, t("update_ready"), Ui.GOOD);
            ui.button(page, t("update_install", version), Ui.PRIMARY, () -> install(app, file));
            ui.note(page, t("update_install_hint"));
            return;
        }
        if (found != null && found.version != null) {
            ui.message(page, t("update_found", found.version), Ui.GOOD);
            ui.button(page, t("update_download"), Ui.PRIMARY, this::download);
        }
        EditText[] mirror = new EditText[1];
        ui.button(page, t("update_check"), found != null && found.version != null ? Ui.SECONDARY : Ui.PRIMARY,
            () -> check(mirror[0].getText().toString().trim()));
        ui.note(page, t("update_hint"));
        ui.divider(page);
        mirror[0] = ui.field(page, t("update_mirror"), "https://…", 1);
        mirror[0].setText(saved(app));
    }

    private static String saved(MainActivity app) { return app.getSharedPreferences("screen", Context.MODE_PRIVATE).getString("mirror", ""); }

    @Override void leave() {
        busy = null;
        super.leave();
    }

    private static List<Updates.Mirror> mirrors(String other) {
        List<Updates.Mirror> places = new ArrayList<>();
        places.add(Updates.GITHUB);
        if (other.isEmpty()) return places;
        String host = String.valueOf(URI.create(other).getHost());
        places.add(host.startsWith("gitlab.") ? Updates.gitlab(other) : Updates.own(other));
        return places;
    }

    private void check(String other) {
        List<Updates.Mirror> places;
        try { places = mirrors(other); }
        catch (IllegalArgumentException wrong) {
            app.say(t("update_bad_mirror"), Ui.BAD);
            return;
        }
        app.getSharedPreferences("screen", Context.MODE_PRIVATE).edit().putString("mirror", other).apply();
        found = null;
        long installed = new ApkFiles(app).own().code;
        Look.Download network = new Look.Download(app, app.state(), 60_000, null);
        run(() -> Updates.check(installed, places, network), network::cancel, new Look.Answer<Updates.Found>() {
            @Override public void done(Updates.Found result) {
                busy = null;
                found = result;
                redraw();
                if (result.version == null) app.say(result.answered == 0 ? unreachable(t("error_mirrors")) : t("update_none"), result.answered == 0 ? Ui.BAD : Ui.GOOD);
            }
            @Override public void failed(String code) { broken(code); }
        });
        busy = "update_checking";
        redraw();
    }

    private void broken(String code) {
        busy = null;
        redraw();
        app.say(code.equals("failed") || code.equals("mirrors_failed") ? unreachable(t("error_mirrors")) : Problem.text(code), Ui.BAD);
    }

    private void download() {
        MainActivity owner = app;
        Updates.Found offer = found;
        Look.Download network = new Look.Download(owner, app.state(), 15 * 60_000L,
            bytes -> { if (words != null && busy != null) Ui.put(words, t("update_loading", Lang.size(bytes))); });
        run(() -> {
            ApkFiles inspector = new ApkFiles(owner);
            File target = ShareFiles.create(owner, Updates.fileName(offer.version));
            Updates.download(offer, inspector.own(), target, network, inspector);
            return target;
        }, network::cancel, new Look.Answer<File>() {
            @Override public void done(File result) {
                busy = null;
                file = result;
                version = offer.version;
                redraw();
            }
            @Override public void failed(String code) { broken(code); }
        });
        busy = "update_loading_start";
        redraw();
    }

    /** Hands a checked file to the installer of Android, which asks the person and checks the signature again. */
    static void install(MainActivity app, File file) {
        if (!file.isFile()) {
            app.say(Lang.t("update_gone"), Ui.WAIT);
            return;
        }
        app.launch(new Intent(Intent.ACTION_VIEW).setDataAndType(ShareFiles.uri(app, file), LocalPage.APK)
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION), -1, "update_no_installer");
    }
}
