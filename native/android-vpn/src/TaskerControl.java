// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.database.Cursor;
import android.net.Uri;
import android.net.VpnService;
import android.os.Binder;
import android.os.Bundle;
import java.util.concurrent.atomic.AtomicBoolean;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.state.Phone;

/** A private provider lets Android identify the caller even on Android 10. No files or rows. */
public final class TaskerControl extends ContentProvider {
    private static final int READ = Intent.FLAG_GRANT_READ_URI_PERMISSION;
    private static final AtomicBoolean pending = new AtomicBoolean();
    private static volatile String queued;

    public static Uri address(Context context) { return Uri.parse("content://" + context.getPackageName() + ".tasker/vpn"); }

    private static SharedPreferences prefs(Context context) {
        return context.getSharedPreferences("tasker", Context.MODE_PRIVATE);
    }

    private static PackageInfo installed(Context context) {
        try {
            PackageInfo info = context.getPackageManager().getPackageInfo(Phone.TASKER, 0);
            if (info.sharedUserId == null && info.applicationInfo != null && info.applicationInfo.enabled
                    && info.firstInstallTime > 0) return info;
        } catch (Exception missing) { /* Tasker may have been removed. */ }
        return null;
    }

    public static boolean enabled(Context context) {
        try {
            String digest = prefs(context).getString("digest", null);
            return digest != null && digest.length() == 64 && prefs(context).getLong("installed", 0) > 0;
        } catch (ClassCastException damaged) { return false; }
    }

    /** Show the random value just once. Only its digest stays on this phone. */
    public static String enable(Context context) {
        PackageInfo info = installed(context);
        if (info == null) return null;
        try {
            String value = Phone.newCode();
            context.grantUriPermission(Phone.TASKER, address(context), READ);
            queued = null;
            prefs(context).edit().putLong("installed", info.firstInstallTime)
                .putString("digest", Phone.digest(value)).apply();
            return value;
        } catch (RuntimeException failed) {
            disable(context);
            return null;
        }
    }

    public static void disable(Context context) {
        queued = null;
        prefs(context).edit().clear().apply();
        try { context.revokeUriPermission(Phone.TASKER, address(context), READ); }
        catch (RuntimeException gone) { /* The missing digest already denies both commands. */ }
    }

    public static void restore(Context context) {
        if (!enabled(context)) return;
        PackageInfo info = installed(context);
        if (info == null || info.firstInstallTime != prefs(context).getLong("installed", 0)) {
            disable(context);
            return;
        }
        try { context.grantUriPermission(Phone.TASKER, address(context), READ); }
        catch (RuntimeException refused) { disable(context); }
    }

    @Override public Bundle call(String method, String arg, Bundle extras) {
        Context context = getContext();
        try {
            if (context == null || extras == null || !enabled(context) || pending.get()) return null;
            PackageInfo info = installed(context);
            if (info == null || info.applicationInfo.uid != Binder.getCallingUid()
                    || info.firstInstallTime != prefs(context).getLong("installed", 0)) return null;
            String digest = prefs(context).getString("digest", null);
            // Bundle.getString logs a warning with the value on a type mismatch.
            if (!(extras.get("key") instanceof String)) return null;
            if (!Phone.accepts(getCallingPackage(), method, digest, extras.getString("key"))) return null;
            if (!pending.compareAndSet(false, true)) return null;
            try {
                onMain(context, () -> {
                    try {
                        if (digest.equals(prefs(context).getString("digest", null))) run(context, method);
                    } catch (RuntimeException refused) { /* Android can deny a background start. */ }
                    finally { pending.set(false); }
                });
            } catch (RuntimeException rejected) {
                pending.set(false);
                return null;
            }
            return Bundle.EMPTY;
        } catch (RuntimeException malformed) { return null; }
    }

    private static void onMain(Context context, Runnable task) {
        if (android.os.Build.VERSION.SDK_INT >= 28) context.getMainExecutor().execute(task);
        else new android.os.Handler(android.os.Looper.getMainLooper()).post(task);
    }

    /** A command waiting in Android must not outlive the grant or replace a later command. */
    static boolean consume(Context context, Intent intent) {
        String ticket = queued;
        if (ticket == null || !ticket.equals(intent.getStringExtra("ticket"))) return false;
        queued = null;
        PackageInfo info = installed(context);
        return enabled(context) && info != null && info.firstInstallTime == prefs(context).getLong("installed", 0);
    }

    private static void run(Context context, String method) {
        Intent command = new Intent(context, TunnelService.class).putExtra("tasker", true);
        if ("off".equals(method)) {
            if (!TunnelService.health.good()) return;
            if (!TunnelService.protectsSession(context) && !TunnelService.health.pair) {
                command.putExtra("ticket", queued = java.util.UUID.randomUUID().toString());
                context.startService(command.setAction(TunnelService.STOP));
            }
        } else if (!TunnelService.starting() && TunnelService.active < 0 && !AutoRun.view().running()
                && AutoRun.asked(context) && TunnelService.startable(context)
                && !"vpn".equals(Look.link(context)) && VpnService.prepare(context) == null) {
            command.putExtra("ticket", queued = java.util.UUID.randomUUID().toString());
            context.startForegroundService(command.setAction(TunnelService.AGAIN));
        }
    }

    @Override public boolean onCreate() { return true; }
    @Override public String getType(Uri uri) { return null; }
    @Override public Cursor query(Uri uri, String[] cols, String where, String[] args, String order) { return null; }
    @Override public Uri insert(Uri uri, ContentValues values) { throw new UnsupportedOperationException(); }
    @Override public int update(Uri uri, ContentValues values, String where, String[] args) { throw new UnsupportedOperationException(); }
    @Override public int delete(Uri uri, String where, String[] args) { throw new UnsupportedOperationException(); }
}
