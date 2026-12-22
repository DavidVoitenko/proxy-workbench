// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.util.Locale;

/** Why it did not work and what helps, in words that need no knowledge. */
final class Trouble {
    enum Reason {
        NO_NETWORK,         // the phone has no network
        NO_INTERNET,        // there is a network, and nothing answers in it
        ONLY_APPROVED,      // the network opens only sites from a list
        COUNTRY_SILENT,     // no server of the chosen country works now. Another country is never taken silently
        SERVERS_SILENT,     // the internet works, no server answers
        BLOCKED,            // the internet works, this network closes every way that was tried
        OTHER_VPN,          // another VPN is on
        NOT_ALLOWED,        // Android did not get the permission, or gave no window for it
        ENDED,              // Android or another VPN has ended the connection
        NO_SPACE,           // the choice could not be saved
        UNKNOWN;

        /** One sentence about what has happened. */
        String text() { return Lang.t("trouble_" + name().toLowerCase(Locale.ROOT)); }
    }

    /** A button. Model.take() does what it says. */
    enum Help {
        RETRY,              // try again
        OTHER_NETWORK,      // Wi-Fi and mobile data, in the small window of Android
        FASTEST,            // give up the chosen country and take the fastest server of any
        ASK_FRIEND,         // somebody close shares their internet: opens the page about it
        OWN_SERVER,         // opens the page "own server"
        ALLOW_OTHERS,       // asks for the consent to servers of other people
        SETTINGS;           // the VPN page of Android

        String text() { return Lang.t("help_" + name().toLowerCase(Locale.ROOT)); }
    }

    private Trouble() { }
}
