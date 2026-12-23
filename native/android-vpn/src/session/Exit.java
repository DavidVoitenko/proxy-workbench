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

    public Exit(String country, String address, Boolean hidden) {
        this.country = country;
        this.address = address;
        this.hidden = hidden;
    }
}
