// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** The phone or this app starts anew, and a session that was on before is gone without a word. */
public final class Restarted extends BroadcastReceiver {
    @Override public void onReceive(Context context, Intent intent) {
        String action = intent.getAction();
        if (Intent.ACTION_BOOT_COMPLETED.equals(action) || Intent.ACTION_MY_PACKAGE_REPLACED.equals(action)) TunnelService.restarted(context);
    }
}
