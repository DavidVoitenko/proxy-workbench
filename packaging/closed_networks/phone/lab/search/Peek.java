// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

/** What only the neighbours of the search may read. */
public final class Peek {
    private Peek() { }

    /** The way that carries the traffic now, or null. */
    public static AutoWay.Way chosen() { return AutoRun.view().chosen(); }
}
