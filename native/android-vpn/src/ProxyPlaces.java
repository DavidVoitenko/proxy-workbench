// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.text.Editable;
import android.text.InputType;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/** The country of the free proxies, in the same rows as the page of all countries. */
final class ProxyPlaces extends Screen {
    private static final int AT_ONCE = 9, LATER = 8; // rows of the first frame and of the next ones
    private final ProxyFinder finder;
    private Parts p;
    private LinearLayout rows;
    private Runnable rest = () -> { };
    private String query = "";

    ProxyPlaces(ProxyFinder finder) { this.finder = finder; }

    @Override String title() { return t("proxies_country"); }
    @Override String saved() { return null; }

    @Override void build() {
        p = new Parts(this);
        p.head(title(), false, true);
        Parts.Field search = p.new Field(page, "search", Face.word("find"), Face.word("find"), false);
        search.edit.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        search.search();
        search.edit.setText(query);
        if (rows != null) rows.removeCallbacks(rest);
        rows = p.column(page);
        search.edit.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence text, int start, int count, int after) { }
            @Override public void onTextChanged(CharSequence text, int start, int before, int count) { }
            @Override public void afterTextChanged(Editable text) {
                query = text.toString();
                list();
            }
        });
        list();
    }

    /** Countries where a proxy works now stand first and with their number. For the others the search has to look. */
    private void list() {
        rows.removeCallbacks(rest);
        rows.removeAllViews();
        Map<String, Integer> here = finder.places();
        List<String> known = new ArrayList<>(), others = new ArrayList<>();
        for (String code : here.keySet()) if (Countries.matches(code, query)) known.add(code);
        for (String code : finder.others(here.keySet())) if (Countries.matches(code, query)) others.add(code);
        if (query.trim().isEmpty()) row(null, t("proxies_any"), "");
        else if (known.isEmpty() && others.isEmpty()) p.note(rows, Face.word("nothing")).setGravity(Gravity.CENTER);
        for (String code : known) row(code, Countries.name(code), t("proxies_working", here.get(code)));
        if (!known.isEmpty() && !others.isEmpty()) p.section(rows, Face.word("unchecked"));
        add(others, 0, AT_ONCE);
    }

    private void add(List<String> codes, int from, int count) {
        int end = Math.min(codes.size(), from + count);
        for (String code : codes.subList(from, end)) row(code, Countries.name(code), "");
        if (end < codes.size()) rows.postOnAnimation(rest = () -> add(codes, end, LATER));
    }

    private void row(String code, String name, String detail) {
        boolean chosen = code == null ? finder.country == null : code.equals(finder.country);
        LinearLayout row = p.bare(rows, () -> {
            finder.country = code;
            app.onBackPressed();
        });
        if (chosen) row.setBackground(new Parts.Pane(p, Parts.Pane.SELECTED, 24, null));
        p.flag(row, code, p.narrow() ? 38 : 44);
        LinearLayout words = p.text(row, name, detail);
        if (chosen) p.bright(words);
        View mark = new View(app);
        if (chosen) mark.setBackground(new Parts.Mark(p, true));
        row.addView(mark, new LinearLayout.LayoutParams(p.dp(28), p.dp(28)));
        Parts.radio(row, chosen);
    }

    @Override void leave() {
        rows.removeCallbacks(rest);
        super.leave();
    }
}
