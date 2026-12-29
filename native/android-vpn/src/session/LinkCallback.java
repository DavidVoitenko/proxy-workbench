// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.session;

import android.net.ConnectivityManager;
import android.net.LinkProperties;
import android.net.Network;
import android.os.Build;
import org.proxyworkbench.vpn.state.OldAndroid;

/**
 * Whoever waits for onBlockedStatusChanged() before a start extends this one. Android 10 tells it as the last of the four first
 * words about a network. Android 8 and 9 have only the three before it, and such a wait would never end. There the addresses
 * of the network stand in. A network that is closed for this app is not lost out of sight: getActiveNetwork() then gives none.
 */
public abstract class LinkCallback extends ConnectivityManager.NetworkCallback {
    /** Declared here, because the class of Android 8 and 9 does not have it. */
    @Override public void onBlockedStatusChanged(Network network, boolean blocked) { }

    @Override public void onLinkPropertiesChanged(Network network, LinkProperties links) {
        if (!OldAndroid.tells(Build.VERSION.SDK_INT)) onBlockedStatusChanged(network, false);
    }
}
