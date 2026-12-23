// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

/**
 * What the main page says about calls and games. They need datagrams, which not every server carries. engine/calls.go has asked:
 * milliseconds, -1 when nothing came back, 0 while nobody knows. It proves the way and not one particular messenger, so the words stay careful.
 */
public final class Calls {
    /** From here on people talk over each other. A limit of this app and no standard. */
    public static final int LAG_MS = 250;

    private Calls() { }

    /** One line, or null: without an answer there is no guess. `vain`: a search for a better server has just ended. */
    public static String text(int calls, boolean vain) {
        if (calls == 0) return null;
        if (calls < 0) return Lang.join(Lang.t("calls_none") + (vain ? "." : ""), vain ? Lang.t("calls_vain") : "");
        return Lang.t(calls > LAG_MS ? "calls_slow" : "calls_good", calls);
    }
}
