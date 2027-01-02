// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.settings;

import android.content.Context;
import android.content.Intent;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.io.File;
import java.io.IOException;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.ShareFiles;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.screens.Pages;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.search.Pairs;
import org.proxyworkbench.vpn.search.Shield;
import org.proxyworkbench.vpn.servers.LocalPage;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Links;
import org.proxyworkbench.vpn.state.Problem;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;
import org.proxyworkbench.vpn.update.AutoUpdate;
import org.proxyworkbench.vpn.update.SpareNote;
import org.proxyworkbench.vpn.update.Updates;

/** AutoUpdate does all of this by itself. The page shows what it knows and does the same at once. */
public final class UpdateScreen extends Screen {
    private String busy;            // the name of the text about the present work
    private TextView words;
    private String shown;           // the state of AutoUpdate that this page has drawn, or null while it works
    private boolean atOnce;         // the notice has asked already
    private final java.util.function.Consumer<Boolean> onAnswer = good -> {
        busy = null;
        if (app == null || app.top() != this) return;
        redraw();
        if (!good) other();
    };

    public UpdateScreen() { this(false); }
    public UpdateScreen(boolean atOnce) { this.atOnce = atOnce; }

    @Override public String title() { return t("menu_update"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        shown = null;
        if (busy != null) {
            words = p.busy(page, t(busy), busy.equals("update_installing") ? null : () -> {
                leave();
                redraw();
            });
            return;
        }
        String ready = AutoUpdate.ready(app), known = AutoUpdate.known(app);
        shown = ready + " " + known;
        Parts.Field[] mirror = new Parts.Field[1];
        if (ready != null) {
            p.headline(page, t("update_new_ready"), 22);
            if (TunnelService.active >= 0 && TunnelService.openSession()) p.lead(page, t("update_install_hint"), false);
            p.main(page, t("update_install", ready), this::install);
        } else {
            p.headline(page, known != null ? t("update_found", known) : t("update_now", app.version()), 22);
            p.lead(page, !AutoUpdate.on(app) ? t("update_hint_off") : known != null ? t("update_data") : t("update_hint"), false);
            if (known != null) p.main(page, t("update_download"), () -> { if (remember(mirror[0].text())) agreed(this::download); });
            else p.main(page, t("update_check"), () -> { if (remember(mirror[0].text())) agreed(this::check); });
        }
        // News of the version stand in the channel, not in the app.
        if (ready != null || known != null) Pages.row(p, app, p.group(page), Links.CHANNEL_ROW, Parts.AZURE);
        LinearLayout row = p.tall(p.bare(page, null));
        p.tile(row, "swap", Parts.GREEN, p.large() ? 36 : Parts.TILE);
        p.text(row, t("update_auto"), t("update_auto_hint"));
        p.toggle(row, AutoUpdate.on(app), on -> {
            AutoUpdate.on(app, on);
            page.post(this::redrawHere);
            return true;
        });
        LinearLayout more = p.details(page, false);
        LinearLayout fbRow = p.tall(p.bare(more, null));
        p.tile(fbRow, "globe", Parts.AZURE, p.large() ? 36 : Parts.TILE);
        p.text(fbRow, t("update_fallback"), SpareNote.configured() ? t("update_fallback_hint")
            : Lang.join(t("update_fallback_github_only"), t("update_fallback_hint")));
        p.toggle(fbRow, AutoUpdate.fallbackOn(app), on -> {
            if (mirror[0] != null && !remember(mirror[0].text())) return false;
            AutoUpdate.fallbackOn(app, on);
            return true;
        });
        p.note(more, t("update_mirror"));
        mirror[0] = p.new Field(more, "link", t("update_mirror"), "https://…", false);
        mirror[0].edit.setText(AutoUpdate.mirror(app));
        p.second(more, t("save"), () -> {
            if (remember(mirror[0].text())) app.say(t("saved"), Ui.GOOD);
        });
        if (known != null) p.second(more, t("update_check"), () -> { if (remember(mirror[0].text())) agreed(this::check); });
        // Android 11 and older always show a question of their own, so the tap on the notice leads straight to it.
        if (atOnce && ready != null && android.os.Build.VERSION.SDK_INT < 31) page.post(this::install);
        atOnce = false;
    }

    /** AutoUpdate has finished something while the page was open. */
    @Override public void refresh() {
        if (busy == null && shown != null && !shown.equals(AutoUpdate.ready(app) + " " + AutoUpdate.known(app))) page.post(this::redrawHere);
    }

    /** leave() has ended the work, and Android does not always answer when its window is just closed. */
    @Override public void resumed() { if (busy == null && shown == null) redraw(); }

    @Override public void paused() {
        if (AutoUpdate.answer == onAnswer) AutoUpdate.answer = null;
        super.paused();
    }

    @Override public void leave() {
        busy = null;
        if (AutoUpdate.answer == onAnswer) AutoUpdate.answer = null;
        super.leave();
    }

    @Override public void closed() {
        if (AutoUpdate.answer == onAnswer) AutoUpdate.answer = null;
        super.closed();
    }

    private boolean remember(String other) {
        try { AutoUpdate.mirrors(other); }
        catch (IllegalArgumentException wrong) {
            app.say(t("update_bad_mirror"), Ui.BAD);
            return false;
        }
        app.getSharedPreferences("screen", Context.MODE_PRIVATE).edit().putString("mirror", other).apply();
        return true;
    }

    /** Without a connection the other side sees this phone. Who never wants that is asked first, as before the other checks. */
    private void agreed(Runnable look) { agreed(app, look); }

    public static void agreed(MainActivity app, Runnable look) {
        if (Shield.unseen(app) && !TunnelService.openSession()) app.confirm(Lang.t("shows_address"), Lang.t("check"), look);
        else if ((app.store == null || app.state().tor() || Pairs.chosen(app.state())) && !TunnelService.openSession())
            app.confirm(Lang.t("shows_address"), Lang.t("check"), look);
        else look.run();
    }

    private void check() {
        MainActivity owner = app;
        Look.Download network = AutoUpdate.network(owner, 60_000, true, null);
        run(() -> AutoUpdate.check(owner, network), network::cancel, new Look.Answer<Updates.Found>() {
            @Override public void done(Updates.Found result) {
                busy = null;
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
        Look.Download network = AutoUpdate.network(owner, 15 * 60_000L, true,
            bytes -> { if (words != null && busy != null) Ui.put(words, t("update_loading", Lang.size(bytes))); });
        run(() -> {
            Updates.Found found = AutoUpdate.check(owner, network); // the newest one, which may be newer than the page
            if (found.version == null) throw new OpenNodes.Failure("mirrors_failed");
            AutoUpdate.take(owner, found, network);
            return found.version;
        }, network::cancel, new Look.Answer<String>() {
            @Override public void done(String version) {
                busy = null;
                redraw();
            }
            @Override public void failed(String code) { broken(code); }
        });
        busy = "update_loading_start";
        redraw();
    }

    private void install() {
        if (app == null || app.top() != this || busy != null) return;
        if (app.starting() || AutoRun.view().running()) { // it would end the app in the middle of it
            app.say(t("error_busy"), Ui.WAIT);
            return;
        }
        if (TunnelService.active >= 0 && !TunnelService.openSession()) { // the private pool would not come back by itself
            app.say(t("disconnect_first"), Ui.WAIT);
            return;
        }
        MainActivity owner = app;
        run(() -> {
            AutoUpdate.install(owner);
            return true;
        }, null, new Look.Answer<Boolean>() {
            @Override public void done(Boolean given) { /* answer() comes, or this process ends */ }
            @Override public void failed(String code) {
                if (code.equals("failed")) other();
                else broken(code);
            }
        });
        AutoUpdate.answer = onAnswer;
        busy = "update_installing";
        redraw();
    }

    /** Some phones refuse an app that installs. Then the installer of Android opens the file, and it says what is wrong. */
    private void other() {
        MainActivity owner = app;
        run(() -> {
            try { return AutoUpdate.copy(owner); }
            catch (IOException full) { throw new OpenNodes.Failure("not_saved"); }
        }, null, new Look.Answer<File>() {
            @Override public void done(File file) {
                busy = null;
                redraw();
                install(app, file);
            }
            @Override public void failed(String code) { broken(code); }
        });
    }

    /** Hands a checked file to the installer of Android, which asks the person and checks the signature again. */
    public static void install(MainActivity app, File file) {
        if (!file.isFile()) {
            app.say(Lang.t("update_gone"), Ui.WAIT);
            return;
        }
        app.launch(new Intent(Intent.ACTION_VIEW).setDataAndType(ShareFiles.uri(app, file), LocalPage.APK)
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION), -1, "update_no_installer");
    }
}
