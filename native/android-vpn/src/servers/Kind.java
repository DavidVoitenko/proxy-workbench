// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.servers;

import android.graphics.Typeface;
import android.text.SpannableStringBuilder;
import android.text.Spanned;
import android.text.style.ForegroundColorSpan;
import android.text.style.StyleSpan;
import android.view.Gravity;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.ui.Parts;

/** Whose server it is, with the same words and the same colour on every page and on the computer. */
public enum Kind {
    FREE, OWN, SEALED, TWO;

    public static Kind of(OpenNodes state, OpenNodes.Node node) { return state.strangers.contains(node.key) ? FREE : OWN; }

    public String text() { return Lang.t(this == FREE ? "kind_free" : this == OWN ? "kind_own" : this == SEALED ? "seal_kind" : "kind_two"); }

    private int tint() { return this == FREE ? Parts.AMBER : Parts.GREEN; }

    /** The sign and then the rest of a line, such as the country and the speed. */
    public CharSequence before(boolean dark, String rest) {
        SpannableStringBuilder line = new SpannableStringBuilder(text());
        line.setSpan(new ForegroundColorSpan(Parts.tints(dark)[tint()][2]), 0, line.length(), Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        line.setSpan(new StyleSpan(Typeface.BOLD), 0, line.length(), Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        return rest.isEmpty() ? line : line.append(" · ").append(rest);
    }

    /** The sign alone, below the headline of a page. */
    public void chip(Parts p, LinearLayout parent) {
        int[] colours = p.tints()[tint()];
        TextView view = p.words(parent, text(), 16, 600, colours[2]);
        view.setGravity(Gravity.CENTER);
        view.setPadding(p.dp(15), p.dp(7), p.dp(15), p.dp(7));
        view.setBackground(new Parts.Pane(p, Parts.Pane.TINTED, 18, colours));
        LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(-2, -2);
        place.gravity = Gravity.CENTER_HORIZONTAL;
        place.topMargin = p.dp(10);
        view.setLayoutParams(place);
    }
}
