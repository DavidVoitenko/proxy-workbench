// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.text.Editable;
import android.text.InputType;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.function.Consumer;
import org.proxyworkbench.vpn.search.Countries;
import org.proxyworkbench.vpn.ui.Face;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** One country for the free proxies or for the first of two servers, in the same rows as the page of all countries. */
public final class PlacesScreen extends Screen {
    private static final int AT_ONCE = 9, LATER = 8; // rows of the first frame and of the next ones
    private final String title, any, chosen;
    private final Map<String, String> first;
    private final List<String> others;
    private final Consumer<String> then;
    private Parts p;
    private LinearLayout rows;
    private Runnable next = () -> { };
    private final Runnable filterTick = this::list;
    private String query = "";

    /** `first` are the countries that somebody knows something about, with these words, and `others` the rest. A null country is `any`. */
    public PlacesScreen(String title, String any, Map<String, String> first, List<String> others, String chosen, Consumer<String> then) {
        this.title = title;
        this.any = any;
        this.first = first;
        this.others = others;
        this.chosen = chosen;
        this.then = then;
    }

    @Override public String title() { return title; }
    @Override public String saved() { return null; }

    @Override public void build() {
        p = new Parts(this);
        p.head(title(), false, true);
        Parts.Field search = p.new Field(page, "search", Face.word("find"), Face.word("find"), false);
        search.edit.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        search.search();
        search.edit.setText(query);
        if (rows != null) {
            rows.removeCallbacks(next);
            rows.removeCallbacks(filterTick);
        }
        rows = p.column(page);
        search.edit.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence text, int start, int count, int after) { }
            @Override public void onTextChanged(CharSequence text, int start, int before, int count) { }
            @Override public void afterTextChanged(Editable text) {
                query = text.toString();
                if (rows != null) {
                    rows.removeCallbacks(filterTick);
                    rows.postDelayed(filterTick, 120);
                }
            }
        });
        list();
    }

    private void list() {
        rows.removeCallbacks(next);
        rows.removeCallbacks(filterTick);
        rows.removeAllViews();
        List<String> known = new ArrayList<>(), rest = new ArrayList<>();
        for (String code : first.keySet()) if (Countries.matches(code, query)) known.add(code);
        for (String code : others) if (Countries.matches(code, query)) rest.add(code);
        if (query.trim().isEmpty()) row(null, any, "");
        else if (known.isEmpty() && rest.isEmpty()) p.note(rows, Face.word("nothing")).setGravity(Gravity.CENTER);
        for (String code : known) row(code, Countries.name(code), first.get(code));
        if (!known.isEmpty() && !rest.isEmpty()) p.section(rows, Face.word("unchecked"));
        add(rest, 0, AT_ONCE);
    }

    private void add(List<String> codes, int from, int count) {
        int end = Math.min(codes.size(), from + count);
        for (String code : codes.subList(from, end)) row(code, Countries.name(code), "");
        if (end < codes.size()) rows.postOnAnimation(next = () -> add(codes, end, LATER));
    }

    private void row(String code, String name, String detail) {
        boolean on = code == null ? chosen == null : code.equals(chosen);
        LinearLayout row = p.bare(rows, () -> {
            then.accept(code);
            app.onBackPressed();
        });
        if (on) row.setBackground(new Parts.Pane(p, Parts.Pane.SELECTED, Ui.RADIUS_CARD, null));
        p.flag(row, code, p.large() ? 36 : Parts.TILE);
        LinearLayout words = p.text(row, name, detail);
        if (on) p.bright(words);
        View mark = new View(app);
        if (on) mark.setBackground(new Parts.Mark(p, true));
        LinearLayout.LayoutParams mp = new LinearLayout.LayoutParams(p.dp(Parts.MARK), p.dp(Parts.MARK));
        mp.setMarginStart(p.dp(12));
        row.addView(mark, mp);
        Parts.radio(row, on);
    }

    @Override public void paused() {
        if (rows != null) {
            rows.removeCallbacks(next);
            rows.removeCallbacks(filterTick);
        }
        next = () -> { };
        super.paused();
    }

    @Override public void leave() {
        if (rows != null) {
            rows.removeCallbacks(next);
            rows.removeCallbacks(filterTick);
        }
        next = () -> { };
        super.leave();
    }
}
