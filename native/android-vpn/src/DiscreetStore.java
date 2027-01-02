// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.app.NotificationManager;
import android.app.job.JobScheduler;
import android.content.ComponentName;
import android.content.Context;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.drawable.Drawable;
import android.os.Process;
import java.io.File;
import java.util.EnumMap;
import java.util.List;
import java.util.Map;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.servers.OpenStore;
import org.proxyworkbench.vpn.servers.Vault;
import org.proxyworkbench.vpn.state.Discreet;
import org.proxyworkbench.vpn.state.EventsStore;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.update.AutoUpdate;

/** Persistence, alias switching, crash recovery, neutral icon rendering, and full erase for the discreet page. */
public final class DiscreetStore {
    private static final String FILE = "discreet";
    private static final String APPEARANCE = "appearance";
    private static final String LOCK = "lock";
    private static final String DELAY = "delay";
    private static final String[] KNOWN_PREFS = {
        "discreet", "screen", "service", "quick", "rotate", "check", "safety",
        "servers", "lists_http", "met", "reserve", "guard", "ways", "networks",
        "project", "traffic", "update", "passing", "phone", "tasker", "events"
    };

    private DiscreetStore() { }

    private static SharedPreferences prefs(Context context) {
        return context.getSharedPreferences(FILE, Context.MODE_PRIVATE);
    }

    public static Discreet.Appearance appearance(Context context) {
        return Discreet.Appearance.fromId(prefs(context).getString(APPEARANCE, null));
    }

    public static boolean disguised(Context context) {
        return appearance(context).disguised();
    }

    public static String appLabel(Context context) {
        return Lang.t(appearance(context).labelKey);
    }

    public static boolean lockEnabled(Context context) {
        return prefs(context).getBoolean(LOCK, false);
    }

    public static Discreet.LockDelay lockDelay(Context context) {
        return Discreet.LockDelay.fromId(prefs(context).getString(DELAY, null));
    }

    public static void setLock(Context context, boolean on) {
        prefs(context).edit().putBoolean(LOCK, on).commit();
    }

    public static void setLockDelay(Context context, Discreet.LockDelay delay) {
        Discreet.LockDelay safe = delay == null ? Discreet.LockDelay.IMMEDIATE : delay;
        prefs(context).edit().putString(DELAY, safe.id).commit();
    }

    public static String summary(Context context) {
        return Discreet.moreSummary(appearance(context), lockEnabled(context));
    }

    private static ComponentName component(Context context, Discreet.Appearance appearance) {
        String basePackage = MainActivity.class.getPackage().getName();
        return new ComponentName(context.getPackageName(), appearance.componentClass(basePackage));
    }

    private static int pmState(Discreet.ComponentState state) {
        switch (state) {
            case ENABLED: return PackageManager.COMPONENT_ENABLED_STATE_ENABLED;
            case DISABLED: return PackageManager.COMPONENT_ENABLED_STATE_DISABLED;
            default: return PackageManager.COMPONENT_ENABLED_STATE_DEFAULT;
        }
    }

    private static Discreet.ComponentState fromPmState(int state) {
        if (state == PackageManager.COMPONENT_ENABLED_STATE_ENABLED) return Discreet.ComponentState.ENABLED;
        if (state == PackageManager.COMPONENT_ENABLED_STATE_DISABLED) return Discreet.ComponentState.DISABLED;
        return Discreet.ComponentState.DEFAULT;
    }

    public static boolean setAppearance(Context context, Discreet.Appearance next) {
        Discreet.Appearance target = next == null ? Discreet.Appearance.DEFAULT : next;
        Discreet.Appearance previous = appearance(context);
        prefs(context).edit().putString(APPEARANCE, target.id).commit();
        PackageManager pm = context.getPackageManager();
        try {
            for (Discreet.AliasOp op : Discreet.switchPlan(target)) {
                pm.setComponentEnabledSetting(component(context, op.appearance), pmState(op.state), PackageManager.DONT_KILL_APP);
            }
        } catch (RuntimeException failed) {
            prefs(context).edit().putString(APPEARANCE, previous.id).commit();
            try { reconcile(context); } catch (RuntimeException ignored) { }
            return false;
        }
        if (target.disguised()) EventsStore.forget(context);
        TunnelService.refreshDiscreet(context);
        QuickTile.changed();
        Widget.changed(context);
        return true;
    }

    /** The list of recent apps shows this name and sign. A window opened by a notice or a tile would have the real ones there. */
    @SuppressWarnings("deprecation")
    public static void nameTask(android.app.Activity window) {
        int icon = window.getResources().getIdentifier(appearance(window).iconName(), "mipmap", window.getPackageName());
        if (android.os.Build.VERSION.SDK_INT >= 28) {
            window.setTaskDescription(new android.app.ActivityManager.TaskDescription(appLabel(window), icon, 0xFF080C12));
        } else {
            window.setTaskDescription(new android.app.ActivityManager.TaskDescription(appLabel(window), (Bitmap) null, 0xFF080C12));
        }
    }

    public static void reconcile(Context context) {
        PackageManager pm = context.getPackageManager();
        Map<Discreet.Appearance, Discreet.ComponentState> current = new EnumMap<>(Discreet.Appearance.class);
        for (Discreet.Appearance item : Discreet.Appearance.values()) {
            try {
                current.put(item, fromPmState(pm.getComponentEnabledSetting(component(context, item))));
            } catch (RuntimeException unavailable) {
                current.put(item, Discreet.ComponentState.DEFAULT);
            }
        }
        List<Discreet.AliasOp> ops = Discreet.reconcilePlan(appearance(context), current);
        for (Discreet.AliasOp op : ops) {
            try {
                pm.setComponentEnabledSetting(component(context, op.appearance), pmState(op.state), PackageManager.DONT_KILL_APP);
            } catch (RuntimeException ignored) { }
        }
    }

    /** Renders a neutral circular glyph for the home screen widget when disguised. */
    public static Bitmap widgetIcon(Context context, boolean dark) {
        int size = 96;
        Bitmap out = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888);
        Canvas c = new Canvas(out);
        Paint pen = new Paint(Paint.ANTI_ALIAS_FLAG);
        pen.setStyle(Paint.Style.FILL);
        pen.setColor(dark ? 0xFF233238 : 0xFFE6ECEF);
        c.drawCircle(size / 2f, size / 2f, size / 2f - 2f, pen);
        String name = appearance(context).monoDrawable();
        int id = context.getResources().getIdentifier(name, "drawable", context.getPackageName());
        if (id == 0) id = context.getResources().getIdentifier("ic_discreet", "drawable", context.getPackageName());
        if (id == 0) return out;
        Drawable d = context.getDrawable(id);
        if (d == null) return out;
        d = d.mutate();
        d.setTint(dark ? 0xFFD0DBDA : 0xFF334155);
        int inset = appearance(context).disguised() ? size / 8 : size / 4;
        d.setBounds(inset, inset, size - inset, size - inset);
        d.draw(c);
        return out;
    }

    /** Deletes all saved servers, settings, lists, and reports, restores default launcher alias, and closes the app. */
    public static void eraseAll(MainActivity app) {
        AutoRun.halt();
        TunnelService.eraseStop(app);
        AutoUpdate.stop();
        try { AutoUpdate.clean(app); } catch (RuntimeException ignored) { }
        try {
            JobScheduler jobs = app.getSystemService(JobScheduler.class);
            if (jobs != null) jobs.cancelAll();
        } catch (RuntimeException ignored) { }
        try {
            NotificationManager notices = app.getSystemService(NotificationManager.class);
            if (notices != null) notices.cancelAll();
        } catch (RuntimeException ignored) { }
        PackageManager pm = app.getPackageManager();
        for (Discreet.AliasOp op : Discreet.resetPlan()) {
            try {
                pm.setComponentEnabledSetting(component(app, op.appearance), pmState(op.state), PackageManager.DONT_KILL_APP);
            } catch (RuntimeException ignored) { }
        }
        try { OpenStore.clear(app); } catch (Exception ignored) { }
        try { Vault.clear(app); } catch (Exception ignored) { }
        clearAllPreferences(app);
        clearChildren(app.getNoBackupFilesDir());
        clearChildren(app.getFilesDir());
        clearChildren(app.getCacheDir());
        clearChildren(app.getCodeCacheDir());
        // And whatever else Android has put there, like the pages of a hotel network that the person signed in to.
        File[] rest = app.getDataDir().listFiles();
        if (rest != null) for (File folder : rest) if (!folder.getName().equals("lib")) deleteTree(folder);
        AppLock.reset();
        QuickTile.changed();
        Widget.changed(app);
        app.finishAndRemoveTask();
        Process.killProcess(Process.myPid());
    }

    private static void clearAllPreferences(Context context) {
        File dir = new File(context.getDataDir(), "shared_prefs");
        File[] files = dir.listFiles();
        if (files != null) {
            for (File file : files) {
                String name = file.getName();
                if (name.endsWith(".xml")) {
                    String pref = name.substring(0, name.length() - 4);
                    try { context.getSharedPreferences(pref, Context.MODE_PRIVATE).edit().clear().commit(); }
                    catch (RuntimeException ignored) { }
                    try { context.deleteSharedPreferences(pref); }
                    catch (RuntimeException ignored) { }
                }
                file.delete();
            }
        }
        for (String pref : KNOWN_PREFS) {
            try { context.getSharedPreferences(pref, Context.MODE_PRIVATE).edit().clear().commit(); }
            catch (RuntimeException ignored) { }
            try { context.deleteSharedPreferences(pref); }
            catch (RuntimeException ignored) { }
        }
    }

    private static void clearChildren(File folder) {
        if (folder == null || !folder.exists()) return;
        File[] items = folder.listFiles();
        if (items == null) return;
        for (File item : items) deleteTree(item);
    }

    private static void deleteTree(File target) {
        if (target.isDirectory()) {
            File[] items = target.listFiles();
            if (items != null) {
                for (File child : items) deleteTree(child);
            }
        }
        target.delete();
    }
}
