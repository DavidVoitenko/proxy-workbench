// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import org.proxyworkbench.vpn.update.AutoUpdate;

/** The answer of Android to an installation that AutoUpdate has asked for. */
public final class Installed extends BroadcastReceiver {
    @Override public void onReceive(Context context, Intent intent) { AutoUpdate.answered(context, intent); }
}
