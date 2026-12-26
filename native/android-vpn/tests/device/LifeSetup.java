// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.life;

import android.app.Instrumentation;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.os.Bundle;
import android.os.SystemClock;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.OpenStore;

/** Make one explicit open-mode choice through the app. No instrumentation during recovery. */
public final class LifeSetup extends Instrumentation {
    @Override public void onCreate(Bundle args) {
        super.onCreate(args);
        start();
    }

    @Override public void onStart() {
        Context app = getTargetContext();
        if (!"org.proxyworkbench.vpn.test".equals(app.getPackageName())
                || (app.getApplicationInfo().flags & ApplicationInfo.FLAG_TEST_ONLY) == 0) throw new AssertionError();
        Bundle result = new Bundle();
        try {
            OpenStore.save(app, OpenStore.load(app), OpenNodes.EMPTY);
            MainActivity activity = (MainActivity) startActivitySync(new Intent(app, MainActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            runOnMainSync(activity::connect);
            long end = SystemClock.elapsedRealtime() + 30000;
            while (SystemClock.elapsedRealtime() < end) {
                if (TunnelService.health.good()) {
                    runOnMainSync(activity::disconnect);
                    result.putString("setup", "ready");
                    break;
                }
                SystemClock.sleep(200);
            }
        } catch (Exception failure) {
            result.putString("setup", failure.getClass().getSimpleName());
        }
        finish(0, result);
    }
}
