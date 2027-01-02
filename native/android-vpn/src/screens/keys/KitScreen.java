// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.keys;

import android.text.format.DateUtils;
import android.widget.LinearLayout;
import java.io.File;
import java.io.FileOutputStream;
import java.util.LinkedHashSet;
import java.util.Set;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.ShareFiles;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.screens.settings.UpdateScreen;
import org.proxyworkbench.vpn.search.PublicLists;
import org.proxyworkbench.vpn.servers.KitFile;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Problem;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;
import org.proxyworkbench.vpn.update.ApkFiles;
import org.proxyworkbench.vpn.update.AutoUpdate;
import org.proxyworkbench.vpn.update.Delivery;
import org.proxyworkbench.vpn.update.Updates;

/**
 * A file of the project from a USB stick, or the travel kit of a computer: is it real, how old is it, and what in it is for
 * this phone. The lists were proved when the file was opened. An app is offered only when Android finds our certificate.
 */
public final class KitScreen extends Screen {
    private final KitFile kit;
    private boolean checking, opened, gone;
    private OpenNodes.Import keys;
    private Updates.Verdict verdict;
    private File installer;

    public KitScreen(KitFile kit) { this.kit = kit; }

    @Override public String saved() { return null; }

    @Override public String title() { return t("receive_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        if (!opened) {
            p.busy(page, t("receive_checking"), () -> app.onBackPressed());
            if (!checking) check();
            return;
        }
        long now = System.currentTimeMillis() / 1000;
        boolean fresh = kit.fresh(now);
        p.headline(page, t(kit.ours ? "kit_genuine" : "kit_whole"), 22);
        LinearLayout card = p.group(page), row = p.bare(card, null);
        p.tile(row, "server", fresh ? Parts.GREEN : Parts.AMBER, p.large() ? 36 : Parts.TILE);
        p.text(row, t("servers"), t("kit_servers", kit.count(), DateUtils.formatDateTime(app, kit.made * 1000,
            DateUtils.FORMAT_SHOW_DATE | DateUtils.FORMAT_SHOW_TIME | DateUtils.FORMAT_NO_YEAR | DateUtils.FORMAT_ABBREV_MONTH)));
        boolean newer = verdict == Updates.Verdict.NEWER && !gone;
        if (verdict != null && !Delivery.STORE) {
            row = p.bare(card, null);
            p.tile(row, "phone", newer || verdict == Updates.Verdict.SAME ? Parts.GREEN : Parts.AMBER, p.large() ? 36 : Parts.TILE);
            p.text(row, "Android · " + kit.version, gone ? t("kit_withdrawn") : ReceiveScreen.verdict(verdict));
        }
        String others = others();
        if (!others.isEmpty()) {
            row = p.bare(card, null);
            p.tile(row, "file", Parts.BLUE, p.large() ? 36 : Parts.TILE);
            p.text(row, others, t("kit_computers"));
        }
        if (!fresh) p.hint(page, "clock", t(kit.ahead(now) ? "kit_clock" : "kit_servers_old"), Parts.AMBER);
        boolean install = newer && installer != null && !Delivery.STORE;
        if (install) p.main(page, t("update_install", kit.version), () -> UpdateScreen.install(app, installer));
        if (!fresh || keys == null) return;
        Runnable add = () -> app.open(new ReviewScreen(keys, null));
        if (install) p.second(page, t("receive_add"), add);
        else p.main(page, t("receive_add"), add);
    }

    /** The systems of the other installers, by the names that people know. */
    private String others() {
        Set<String> names = new LinkedHashSet<>();
        for (KitFile.Item item : kit.files) {
            if (item.name.contains("-windows-")) names.add("Windows");
            if (item.name.contains("-macos-")) names.add("Mac");
            if (item.name.contains("-linux-")) names.add("Linux");
        }
        return String.join(", ", names);
    }

    private static final class Found {
        OpenNodes.Import keys;
        Updates.Verdict verdict;
        File installer;
        boolean gone;
    }

    private void check() {
        MainActivity owner = app;
        run(() -> {
            Found found = new Found();
            try { found.keys = OpenNodes.parse(PublicLists.some(kit.servers)).ofStrangers(); }
            catch (OpenNodes.Failure nothing) { /* the app inside is still of use */ }
            found.gone = AutoUpdate.gone(owner, kit.version);
            KitFile.Item mine = null;
            for (KitFile.Item item : kit.files) if (item.apk() && (mine == null || item.name.equals(Updates.fileName(kit.version)))) mine = item;
            if (mine == null) return found;
            File copy = ShareFiles.create(owner, mine.name);
            boolean kept = false;
            try {
                try (FileOutputStream stream = new FileOutputStream(copy)) { kit.copy(mine, stream); }
                ApkFiles inspector = new ApkFiles(owner);
                found.verdict = Updates.judge(inspector.own(), inspector.inspect(copy));
                kept = found.verdict == Updates.Verdict.NEWER && !found.gone;
                if (kept) found.installer = copy;
            } finally {
                if (!kept) copy.delete();
            }
            return found;
        }, null, new Look.Answer<Found>() {
            @Override public void done(Found found) {
                checking = false;
                opened = true;
                keys = found.keys;
                verdict = found.verdict;
                installer = found.installer;
                gone = found.gone;
                redraw();
            }
            @Override public void failed(String code) {
                checking = false;
                app.onBackPressed();
                app.say(Problem.text(code.equals("failed") ? "invalid_file" : code), Ui.BAD);
            }
        });
        checking = true;
    }

    /** leave() has ended the check, so it begins once more. */
    @Override public void resumed() { if (!opened && !checking) redraw(); }

    @Override public void leave() {
        checking = false;
        super.leave();
    }

    @Override public void closed() {
        try { kit.close(); }
        catch (java.io.IOException ignored) { }
    }
}
