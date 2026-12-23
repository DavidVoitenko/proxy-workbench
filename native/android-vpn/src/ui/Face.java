// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.ui;

import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.proxyworkbench.vpn.state.Lang;

/** Labels and repeated rows of the three main destinations. */
public final class Face {
    private Face() { }

    public static String word(String name, Object... args) {
        return Lang.t("face_" + name, args);
    }

    public static TextView title(Ui ui, LinearLayout parent, String title) {
        TextView label = ui.type(parent,title,ui.compact() ? 28 : 30,800);
        label.setAccessibilityHeading(true);
        label.setGravity(Gravity.CENTER);
        return label;
    }

    public static LinearLayout words(Ui ui, LinearLayout row) {
        LinearLayout panel = ui.column(row);
        LinearLayout.LayoutParams lp = Ui.share();
        lp.setMarginStart(ui.dp(12));
        panel.setLayoutParams(lp);
        return panel;
    }

    public static TextView action(Ui ui, LinearLayout row, String icon, String label, boolean gold) {
        if (!ui.large()) ui.tile(row,icon,Parts.TILE,gold);
        TextView view = ui.type(words(ui,row),label,18,600);
        ui.arrow(row);
        row.setContentDescription(label);
        row.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_YES);
        return view;
    }
}
