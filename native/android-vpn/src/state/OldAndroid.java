// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

/** What Android 8 and 9 (API 26 to 28) do not tell an app, and what stands in for it. The callers ask for the version. */
public final class OldAndroid {
    /** Android 10. Only from here on a running VPN hears whether "Block connections without VPN" is on. */
    public static final int TELLS = 29;
    /** The rows in which Android 7 to 9 keep these switches. They were made for the settings of Android and not for apps. */
    public static final String VPN_ROW = "always_on_vpn_app", BLOCK_ROW = "always_on_vpn_lockdown";

    private OldAndroid() { }

    /** Whether this version tells the app at all. Without that nothing may be promised on the screen. */
    public static boolean tells(int sdk) { return sdk >= TELLS; }

    /** The first of the two switches, as the rows say it: Android starts the VPN of this app by itself. */
    public static boolean always(String app, String own) { return own != null && own.equals(app); }

    /**
     * Both switches. It decides only what the app does, such as keeping printers inside the tunnel, because Android would close
     * them outside of it. A row that is missing or belongs to another app counts as off.
     */
    public static boolean blocks(String app, String block, String own) { return always(app, own) && "1".equals(block); }
}
