// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.session;

import android.content.Context;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.os.Process;
import android.os.UserHandle;

/** Resolve only typed packages. VPN routing applies to whole UIDs. */
public final class AndroidApps implements VpnRequest.Lookup {
    private final PackageManager manager;
    public AndroidApps(Context context) { manager = context.getPackageManager(); }

    @Override public VpnRequest.Installed find(String name) throws Exception {
        PackageInfo info = manager.getPackageInfo(name, 0);
        ApplicationInfo app = info.applicationInfo;
        if (!name.equals(info.packageName) || app == null || !name.equals(app.packageName)
                || !app.enabled || (app.flags & ApplicationInfo.FLAG_INSTALLED) == 0
                || (app.flags & ApplicationInfo.FLAG_SUSPENDED) != 0 || info.sharedUserId != null
                || app.uid == Process.myUid() || !Process.myUserHandle().equals(UserHandle.getUserHandleForUid(app.uid)))
            throw new IllegalArgumentException();
        return new VpnRequest.Installed(app.uid, info.firstInstallTime, info.lastUpdateTime);
    }
}
