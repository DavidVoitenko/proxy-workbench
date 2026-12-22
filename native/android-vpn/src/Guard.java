// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.widget.LinearLayout;

/** The rows about servers of strangers for the page "Protection". */
final class Guard {
    private Guard() { }

    static void rows(MainActivity app, Ui ui, LinearLayout page) { SafetyScreen.rows(app, ui, page); }
}
