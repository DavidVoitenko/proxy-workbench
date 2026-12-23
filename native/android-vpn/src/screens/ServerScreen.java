// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import org.proxyworkbench.vpn.search.Countries;
import org.proxyworkbench.vpn.search.Finds;
import org.proxyworkbench.vpn.search.Known;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.ui.Face;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** One server of a stranger: what this phone knows about it, and what the person wants of it. */
final class ServerScreen extends Screen {
    private final String code, key, name;
    private String shape;
    private LinearLayout body, place;
    private View speedView;
    private Parts p;

    ServerScreen(String code, String key, String name) {
        this.code = code;
        this.key = key;
        this.name = name;
    }

    @Override public String title() { return name; }
    @Override public String saved() { return null; }
    @Override public void turned() { redraw(); }

    @Override public void build() {
        p = new Parts(this);
        p.head(title(), false, true);
        place = new LinearLayout(app);
        place.setGravity(Gravity.CENTER_VERTICAL);
        p.flag(place, code, 32);
        android.widget.TextView country = p.words(place, Countries.name(code), 16, 600, ui.muted());
        LinearLayout.LayoutParams cp = Ui.share();
        cp.setMarginStart(p.dp(12));
        country.setLayoutParams(cp);
        page.addView(place, Ui.wide(p.dp(8)));
        speedView = null;
        body = p.column(page);
        shape = null;
    }

    @Override public void refresh() {
        if (body == null) return;
        Finds.Found row = Known.finds().of(key);
        if (row == null) { // silent since, or no longer wanted
            app.onBackPressed();
            return;
        }
        boolean used = key.equals(Model.place(app, code).using);
        String next = used + ":" + row.star + CountryScreen.pace(row);
        if (next.equals(shape)) return;
        shape = next;
        if (speedView != null && place != null) {
            place.removeView(speedView);
            speedView = null;
        }
        Countries.Speed speed = row.fresh(System.currentTimeMillis()) ? Countries.Speed.of(row.ms) : Countries.Speed.UNKNOWN;
        if (!p.large() && speed != Countries.Speed.UNKNOWN && place != null) {
            speedView = CountriesScreen.signalWithWord(ui, speed, false);
            LinearLayout.LayoutParams sp = new LinearLayout.LayoutParams(-2, -2);
            sp.setMarginStart(p.dp(8));
            place.addView(speedView, sp);
        }
        body.removeAllViews();
        String statusText = used ? Lang.join(t("health_connected") + ".", CountryScreen.pace(row)) : CountryScreen.pace(row);
        p.hint(body, used ? "check" : "clock", statusText, used ? Parts.GREEN : Parts.AZURE);
        if (!used) p.main(body, Face.word("use"), () -> {
            app.onBackPressed();
            Model.hunt(app, code, key, false);
        });
        else {
            p.row(body, "gauge", Parts.GREEN, t("check_title"), () -> app.open(new ConnectionScreen()));
            p.row(body, "globe", Parts.AMBER, t("opens_title"), () -> app.open(new OpensScreen()));
        }
        p.second(body, Face.word(row.star ? "unstar" : "star"), () -> {
            Known.star(app, key, !row.star);
            refresh();
        });
        p.quiet(body, Face.word("ban"), () -> app.confirm(Face.word("ban_ask"), Face.word("ban"), () -> {
            Known.ban(app, key);
            app.onBackPressed();
            if (used) Model.hunt(app, code, null, true);
        }));
    }
}
