// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.content.Context;
import android.content.Intent;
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

    @Override String title() { return t("menu_update"); }

    @Override void build() {
        Parts p = new Parts(this);
        p.head(title(), true, true);
        if (busy != null) {
            words = p.busy(page, t(busy), () -> {
                leave();
                redraw();
            });
            p.calm();
            return;
        }
        if (file != null) {
            p.art(page, "open", 190);
            p.headline(page, t("update_ready"), 24);
            p.lead(page, t("update_install_hint"), true);
            p.main(page, t("update_install", version), () -> install(app, file));
            p.calm();
            return;
        }
        boolean newer = found != null && found.version != null;
        p.emblem(page, "update", newer ? Parts.GREEN : Parts.AMBER);
        p.headline(page, newer ? t("update_found", found.version) : t("update_now", app.version()), 24);
        p.lead(page, newer ? t("update_now", app.version()) : t("update_hint"), true);
        Parts.Field[] mirror = new Parts.Field[1];
        if (newer) p.main(page, t("update_download"), this::download);
        else p.main(page, t("update_check"), () -> check(mirror[0].text()));
        LinearLayout more = p.details(page, false);
        p.note(more, t("update_mirror"));
        mirror[0] = p.new Field(more, "link", t("update_mirror"), "https://…", false);
        mirror[0].edit.setText(saved(app));
        if (newer) p.second(more, t("update_check"), () -> check(mirror[0].text()));
        p.calm();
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
