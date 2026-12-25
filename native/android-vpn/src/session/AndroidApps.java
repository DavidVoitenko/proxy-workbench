// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.session;

import android.content.Context;
import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Process;
import android.os.UserHandle;
import android.provider.Telephony;
import android.telecom.TelecomManager;
import java.util.Collections;
import java.util.Set;
import org.proxyworkbench.vpn.state.Passing;

/** Resolve only typed packages. VPN routing applies to whole UIDs. */
public final class AndroidApps implements VpnRequest.Lookup, Passing.Phone {
    private static final int USER = 100_000; // numbers of apps repeat for every person of the phone
    private final Context context;
    private final PackageManager manager;

    public AndroidApps(Context context) {
        this.context = context;
        manager = context.getPackageManager();
    }

    @Override public VpnRequest.Installed find(String name) throws Exception { return find(name, false); }

    /** `telephony`: also a part of the telephony of Android, whose parts share one number. No other shared number may leave the VPN. */
    private VpnRequest.Installed find(String name, boolean telephony) throws Exception {
        PackageInfo info = manager.getPackageInfo(name, 0);
        ApplicationInfo app = info.applicationInfo;
        if (!name.equals(info.packageName) || app == null || !name.equals(app.packageName)
                || !app.enabled || (app.flags & ApplicationInfo.FLAG_INSTALLED) == 0
                || (app.flags & ApplicationInfo.FLAG_SUSPENDED) != 0
                || info.sharedUserId != null && !(telephony && app.uid % USER == Process.PHONE_UID)
                || app.uid == Process.myUid() || !Process.myUserHandle().equals(UserHandle.getUserHandleForUid(app.uid)))
            throw new IllegalArgumentException();
        return new VpnRequest.Installed(app.uid, info.firstInstallTime, info.lastUpdateTime);
    }

    // ---- For Passing ----

    /** The packages of this phone behind one line of Passing. A tablet or a television without a SIM card has no calls to keep. */
    public Set<String> of(Passing.Who who) {
        if (who == Passing.Who.PHONE && !manager.hasSystemFeature(PackageManager.FEATURE_TELEPHONY)) return Collections.emptySet();
        return Passing.apps(who, this);
    }

    @Override public boolean has(String name) {
        try { return find(name, true) != null; }
        catch (Exception missing) { return false; }
    }

    @Override public boolean builtIn(String name) {
        try { return (manager.getApplicationInfo(name, 0).flags & ApplicationInfo.FLAG_SYSTEM) != 0; }
        catch (PackageManager.NameNotFoundException missing) { return false; }
    }

    @Override public boolean browser(String name) {
        Intent page = new Intent(Intent.ACTION_VIEW, Uri.parse("https://example.org/")).addCategory(Intent.CATEGORY_BROWSABLE).setPackage(name);
        return !manager.queryIntentActivities(page, 0).isEmpty();
    }

    @Override public String messages() {
        try { return Telephony.Sms.getDefaultSmsPackage(context); }
        catch (RuntimeException unavailable) { return null; }
    }

    @Override public String calls() {
        TelecomManager telecom = context.getSystemService(TelecomManager.class);
        try { return telecom == null ? null : telecom.getDefaultDialerPackage(); }
        catch (RuntimeException unavailable) { return null; }
    }
}
