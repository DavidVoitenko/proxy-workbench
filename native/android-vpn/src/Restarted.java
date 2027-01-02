// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import org.proxyworkbench.vpn.update.ApkFiles;
import org.proxyworkbench.vpn.update.AutoUpdate;

/** The phone or this app starts anew, and a session that was on before is gone without a word. */
public final class Restarted extends BroadcastReceiver {
    @Override public void onReceive(Context context, Intent intent) {
        String action = intent.getAction();
        boolean updated = Intent.ACTION_MY_PACKAGE_REPLACED.equals(action);
        if (updated || Intent.ACTION_BOOT_COMPLETED.equals(action)) DiscreetStore.reconcile(context);
        if (updated || Intent.ACTION_BOOT_COMPLETED.equals(action)) TaskerControl.restore(context);
        if (updated) {
            AutoUpdate.clean(context);
            new ApkFiles(context).clean();
            AutoUpdate.plan(context);
        }
        if (updated || Intent.ACTION_BOOT_COMPLETED.equals(action)) TunnelService.restarted(context);
        if (updated || Intent.ACTION_BOOT_COMPLETED.equals(action)) AutoNetWatch.sync(context, true);
    }
}
