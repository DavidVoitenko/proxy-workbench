// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.os.SystemClock;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.LinearLayout;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.List;

/** Three ways for a person without a key, the safest first. */
final class NoKeyScreen extends Screen {
    private boolean agreed, searching;

    @Override String title() { return t("no_key"); }

    @Override void build() {
        if (searching) { // alone on the page: at the end of a long one nobody would see it
            ui.progress(page, t("public_searching"), () -> {
                leave();
                redraw();
            });
            return;
        }
        LinearLayout bypass = ui.card(page);
        ui.heading(bypass, t("bypass_title"), 18);
        ui.label(bypass, t("bypass_hint"), 15);
        ui.button(bypass, t("bypass_on"), Ui.PRIMARY, this::bypass);
        ui.button(bypass, t("bypass_check"), Ui.SECONDARY, () -> app.open(new TestScreen(true, false)));

        LinearLayout friend = ui.card(page);
        ui.heading(friend, t("invite_title"), 18);
        ui.label(friend, t("invite_hint"), 15);
        ui.button(friend, t("invite_paste"), Ui.TONAL, () -> {
            String text = app.clipboard();
            if (text.trim().isEmpty()) app.say(t("clipboard_empty"), Ui.WAIT);
            else app.take(text, true);
        });
        ui.button(friend, t("add_scan"), Ui.SECONDARY, () -> app.open(new ScanScreen(null)));

        LinearLayout strangers = ui.card(page);
        ui.heading(strangers, t("public_title"), 18);
        ui.message(strangers, t("public_risk"), Ui.WAIT);
        CheckBox agree = ui.check(strangers, t("public_agree"), agreed);
        Button find = ui.button(strangers, t("public_find"), this::find);
        agree.setOnCheckedChangeListener((box, value) -> {
            agreed = value;
            find.setEnabled(value);
            ui.style(find, Ui.TONAL);
        });
        find.setEnabled(agreed);
        ui.style(find, Ui.TONAL);
    }

    private void bypass() {
        if (!app.save(app.state().choose(OpenNodes.Mode.ALONE, null))) return;
        app.bare(true);
        app.home("", Ui.IDLE);
        app.connect();
    }

    @Override void leave() {
        searching = false;
        super.leave();
    }

    private static String catalog(MainActivity app) throws IOException {
        try (InputStream file = app.getAssets().open("public_sources.json")) {
            ByteArrayOutputStream text = new ByteArrayOutputStream();
            byte[] block = new byte[8192];
            for (int size; (size = file.read(block)) > 0;) text.write(block, 0, size);
            return OpenLinks.text(text.toByteArray());
        }
    }

    private void find() {
        if (!agreed || working() || !app.readable()) return;
        MainActivity owner = app;
        String region = Look.country(owner).toLowerCase(java.util.Locale.ROOT);
        boolean limited = WhyScreen.limited();
        Look.Download network = new Look.Download(owner, app.state(), 60_000, null);
        run(() -> {
            List<PublicLists.Source> lists = PublicLists.suited(PublicLists.read(catalog(owner)), region, limited);
            String code = "subscription_unreachable";
            long end = SystemClock.elapsedRealtime() + 3 * 60_000L;
            for (PublicLists.Source list : lists) {
                if (SystemClock.elapsedRealtime() > end) break;
                try { return PublicLists.fetch(list, true, network); }
                catch (OpenNodes.Failure other) { code = other.code; } // the next list may open
            }
            throw new OpenNodes.Failure(code);
        }, network::cancel, new Look.Answer<OpenNodes.Import>() {
            @Override public void done(OpenNodes.Import list) {
                searching = false;
                redraw(); // first, because save() may have something to say on this page
                if (app.save(app.state().add(list).choose(OpenNodes.Mode.AUTO, null)))
                    app.home(t(app.idle() ? "public_done" : "review_added", list.nodes.size()), Ui.GOOD);
            }
            @Override public void failed(String code) {
                searching = false;
                redraw();
                app.say(unreachable(t("public_none")), Ui.BAD);
            }
        });
        searching = true;
        redraw();
    }
}
