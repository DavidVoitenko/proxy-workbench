// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.session;

/**
 * What sites see through the present connection. Asked once for every connection, of the same service as on the
 * desktop. It lives in memory only: neither address is ever saved, logged or shared.
 */
public final class Exit {
    public final String country;       // two capital letters of the address that sites see, or null when nobody could tell
    public final String address;       // that address
    public final Boolean hidden;       // it is not the address of this phone. Null until that is known, some seconds later

    /** No proof, and no page may call the address hidden because of it: see distant() in engine/health.go. */
    public final boolean apart;
    public final boolean settled;      // nothing more will be known about it
    public final boolean warp;         // trace reported warp=on or warp=plus

    public Exit(String country, String address, Boolean hidden) { this(country, address, hidden, false, hidden != null, false); }

    public Exit(String country, String address, Boolean hidden, boolean apart, boolean settled) {
        this(country, address, hidden, apart, settled, false);
    }

    public Exit(String country, String address, Boolean hidden, boolean apart, boolean settled, boolean warp) {
        this.country = country;
        this.address = address;
        this.hidden = hidden;
        this.apart = apart;
        this.settled = settled;
        this.warp = warp;
    }
}
