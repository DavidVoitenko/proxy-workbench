// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.ui;

import android.view.View;

/** The panes of the three main destinations. They are those of Parts, so every page has one glass, one light and one radius. */
public final class Glass {
    public static final int CARD = Parts.Pane.CARD, BUTTON = Parts.Pane.MAIN, SELECTED = Parts.Pane.SELECTED, TILE = Parts.Pane.TILE, GOLD = -1;

    private Glass() { }

    public static void apply(Ui ui, View view, int kind, float radius) {
        int[] tint = kind == GOLD ? Parts.tints(ui.dark)[Parts.AMBER] : kind == TILE ? Parts.tints(ui.dark)[Parts.GREEN] : null;
        view.setBackground(new Parts.Pane(ui, kind == GOLD ? TILE : kind, radius, tint));
        view.setElevation(0); // the pane draws its own shadow
    }
}
