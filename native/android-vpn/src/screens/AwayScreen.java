// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.os.Handler;
import android.os.Looper;
import android.text.Editable;
import android.text.TextWatcher;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.search.Away;
import org.proxyworkbench.vpn.search.AwayStore;
import org.proxyworkbench.vpn.search.Countries;
import org.proxyworkbench.vpn.servers.Flag;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.ui.Face;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Remote;
import org.proxyworkbench.vpn.ui.Ui;

/** "Do not connect through these countries". A switch counts at once, and the connection is looked at when the page is left. */
public final class AwayScreen extends Screen {
    /** Rows of the first frame and of every frame behind it, as on the page Countries. */
    private static final int AT_ONCE = 8, LATER = 6;
    private Parts p;
    private LinearLayout rows;
    private TextView now;
    private String query = "";
    private Runnable rest = () -> { };
    private String before;

    @Override public String title() { return t("daily_away_title"); }

    @Override public void build() {
        AutoRun.choosing();
        before = AwayStore.version(app);
        p = new Parts(this);
        p.head(title(), false, true);
        p.lead(page, t("daily_away_lead"), false);
        now = p.note(page, "");
        now.setAccessibilityLiveRegion(android.view.View.ACCESSIBILITY_LIVE_REGION_POLITE);
        Parts.Field search = p.new Field(page, "search", Face.word("find"), Face.word("find"), false);
        search.search();
        search.edit.setText(query);
        search.edit.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) { }
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) { }
            @Override public void afterTextChanged(Editable text) {
                query = text.toString();
                fill();
            }
        });
        rows = p.column(page);
        LinearLayout more = p.details(page, false);
        p.note(more, t("daily_away_unknown"));
        p.note(more, t("daily_away_others"));
        fill();
        say();
    }

    /** What is left out, in words, or that nothing is. */
    private void say() {
        List<String> names = new ArrayList<>();
        for (String code : AwayStore.of(app)) names.add(Countries.name(code));
        Ui.put(now, names.isEmpty() ? t("daily_away_none") : t("daily_away_now", String.join(", ", names)));
    }

    /** The chosen ones first, then those that the lists name. A search finds every country, also one without a server. */
    private void fill() {
        rows.removeCallbacks(rest);
        rows.removeAllViews();
        Set<String> away = AwayStore.of(app);
        List<String> codes = new ArrayList<>();
        if (query.trim().isEmpty()) {
            for (Countries.Country item : Model.countries(app)) codes.add(item.code);
            if (codes.isEmpty()) for (String code : Locale.getISOCountries()) codes.add(code); // no list has come yet
        } else for (String code : Locale.getISOCountries()) if (Countries.matches(code, query)) codes.add(code);
        java.text.Collator order = java.text.Collator.getInstance(Locale.forLanguageTag(Lang.t("language_code")));
        codes.sort((one, other) -> order.compare(Countries.name(one), Countries.name(other)));
        List<String> all = query.trim().isEmpty() ? Away.ordered(away, codes) : codes;
        if (all.isEmpty()) p.note(rows, Face.word("nothing"));
        add(all, 0, AT_ONCE);
    }

    private void add(List<String> codes, int from, int count) {
        int end = Math.min(codes.size(), from + count);
        for (int i = from; i < end; i++) if (Flag.country(codes.get(i))) row(codes.get(i));
        if (end < codes.size()) rows.postOnAnimation(rest = () -> add(codes, end, LATER));
    }

    private void row(String code) {
        LinearLayout row = p.bare(rows, null);
        Remote.mark(row, "away " + code);
        p.flag(row, code, p.large() ? 36 : Parts.TILE);
        p.text(row, Countries.name(code), "");
        p.toggle(row, AwayStore.closed(app, code), on -> {
            AwayStore.set(app, code, on);
            say();
            return true;
        });
    }

    @Override public void leave() {
        if (rows != null) rows.removeCallbacks(rest);
        super.leave();
        boolean told = before != null && !AwayStore.version(app).equals(before);
        before = AwayStore.version(app);
        // Not in the middle of the change to another page: a new search draws the pages again.
        new Handler(Looper.getMainLooper()).post(() -> {
            if (told) AutoRun.awayChanged(app);
            else AutoRun.chosen();
        });
    }

    @Override public void resumed() {
        AutoRun.choosing();
        before = AwayStore.version(app);
    }
}
