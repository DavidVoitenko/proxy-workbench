// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.settings;

import android.content.Intent;
import android.net.Uri;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Licences;
import org.proxyworkbench.vpn.state.Television;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** Under which conditions the app may be passed on, where its source is, and whose work is inside. */
public final class LicencesScreen extends Screen {
    private static final String CODE = "https://github.com/DavidVoitenko/proxy-workbench";
    private final Licences.Part part;
    private boolean ours;           // the text of our own licence
    private Licences all;

    public LicencesScreen() { this(null, null); }

    private LicencesScreen(Licences all, Licences.Part part) {
        this.all = all;
        this.part = part;
    }

    @Override public String title() { return ours ? "GPL-3.0" : part == null ? t("licences_title") : part.name; }

    @Override public String saved() { return part == null && !ours ? "LicencesScreen" : null; }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        try {
            if (all == null) all = new Licences(asset(Licences.FILE));
            if (ours) text(p, asset("LICENSE"));
            else if (part == null) list(p);
            else one(p);
        } catch (java.io.IOException unreadable) { p.note(page, t("error_generic")); }
    }

    /** The files of the build are larger than a list of servers may be. */
    private String asset(String name) throws java.io.IOException {
        try (java.io.InputStream input = app.getAssets().open(name)) {
            java.io.ByteArrayOutputStream whole = new java.io.ByteArrayOutputStream();
            byte[] piece = new byte[1 << 14];
            for (int read; (read = input.read(piece)) > 0; ) whole.write(piece, 0, read);
            return new String(whole.toByteArray(), java.nio.charset.StandardCharsets.UTF_8);
        }
    }

    private void list(Parts p) {
        p.lead(page, t("licences_own"), false);
        LinearLayout own = p.group(page);
        p.row(own, "code", Parts.BLUE, t("licences_source"), "", "", () -> visit(CODE + "/tree/v" + app.version() + "/native/android-vpn"));
        p.row(own, "file", Parts.GREEN, t("licences_text"), "", "", () -> {
            LicencesScreen next = new LicencesScreen(all, null);
            next.ours = true;
            app.open(next);
        });
        p.section(page, t("licences_parts", Lang.number(all.parts.size())));
        p.note(page, t("licences_core"));
        LinearLayout box = p.group(page);
        for (Licences.Part one : all.parts) {
            LinearLayout row = p.bare(box, () -> app.open(new LicencesScreen(all, one)));
            LinearLayout text = new LinearLayout(app);
            text.setOrientation(LinearLayout.VERTICAL);
            LinearLayout.LayoutParams place = Ui.share();
            row.addView(text, place);
            TextView name = p.words(text, one.name.replaceFirst("^github\\.com/", ""), 16, 600, ui.text());
            name.setTextDirection(View.TEXT_DIRECTION_LTR);
            TextView more = p.words(text, one.version.equals("-") ? one.licence : one.licence + " · " + one.version, 14, 400, ui.muted());
            more.setTextDirection(View.TEXT_DIRECTION_LTR);
            more.setPadding(0, p.dp(3), 0, 0);
            p.arrow(row);
        }
    }

    private void one(Parts p) {
        p.note(page, part.version.equals("-") ? part.licence : part.licence + " · " + part.version);
        if (part.source.startsWith("https://")) p.row(page, "code", Parts.BLUE, t("licences_source"), () -> visit(part.source));
        for (String text : all.texts(part)) text(p, text);
    }

    private void text(Parts p, String text) {
        // One long text would hold the page up while it is measured, so each paragraph is a line of the page.
        for (String paragraph : text.split("\n\\s*\n")) {
            TextView view = p.note(page, Licences.flow(paragraph));
            view.setTextSize(Television.letters(13, ui.tv));
            view.setTextDirection(View.TEXT_DIRECTION_LTR);
            if (!ui.tv) view.setTextIsSelectable(true); // the arrows would move a cursor through every line
        }
    }

    private void visit(String address) { app.launch(new Intent(Intent.ACTION_VIEW, Uri.parse(address)), -1, "error_generic"); }
}
