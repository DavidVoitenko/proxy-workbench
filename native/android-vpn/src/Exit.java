// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

/**
 * What sites see through the present connection. Asked once for every connection, of the same service as on the
 * desktop. It lives in memory only: neither address is ever saved, logged or shared.
 */
final class Exit {
    final String country;       // two capital letters of the address that sites see, or null when nobody could tell
    final String address;       // that address
    final Boolean hidden;       // it is not the address of this phone. Null until that is known, some seconds later

    /** No proof, and no page may call the address hidden because of it: see distant() in engine/health.go. */
    final boolean apart;
    final boolean settled;      // nothing more will be known about it

    Exit(String country, String address, Boolean hidden) { this(country, address, hidden, false, hidden != null); }

    Exit(String country, String address, Boolean hidden, boolean apart, boolean settled) {
        this.country = country;
        this.address = address;
        this.hidden = hidden;
        this.apart = apart;
        this.settled = settled;
    }
}
