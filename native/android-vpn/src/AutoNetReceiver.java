// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.net.ConnectivityManager;
import android.net.Network;

/** Receives PendingIntent network callbacks while the app is closed. */
public final class AutoNetReceiver extends BroadcastReceiver {
    @SuppressWarnings("deprecation")
    @Override public void onReceive(Context context, Intent intent) {
        if (intent == null || !AutoNetWatch.ACTION_NET.equals(intent.getAction())) return;
        Network network = intent.getParcelableExtra(ConnectivityManager.EXTRA_NETWORK);
        AutoNetWatch.evaluate(context, network, TunnelService.changed == null);
    }
}
