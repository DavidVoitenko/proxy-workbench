// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import android.app.AlertDialog;
import android.content.Context;
import android.os.Build;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.TunnelService;

/**
 * The last crash, in a private file. The app says at its next start that it has closed, and shows the text to whoever asks.
 * Nothing sends it. Nothing here may fail in a way of its own.
 */
public final class Crash {
    private static final int MAX = 16 << 10;
    private static final long KEPT_MS = 14L * 86_400_000;
    private static boolean watched;

    private Crash() { }

    private static File file(Context context, String name) { return new File(context.getNoBackupFilesDir(), name); }

    /** From every way into the process. Android still ends the app afterwards. */
    public static synchronized void watch(Context owner) {
        if (watched) return;
        watched = true;
        Context context = owner.getApplicationContext();
        Thread.UncaughtExceptionHandler before = Thread.getDefaultUncaughtExceptionHandler();
        Thread.setDefaultUncaughtExceptionHandler((thread, error) -> {
            try { write(context, "crash", Trace.of(error, thread.getName())); }
            catch (Throwable full) { /* the first error is the one that matters */ }
            if (before != null) before.uncaughtException(thread, error);
        });
    }

    private static void write(Context context, String name, String text) throws IOException {
        String device = "Workbench VPN " + version(context) + "\nAndroid " + Build.VERSION.RELEASE + " (" + Build.VERSION.SDK_INT + "), "
            + Build.MANUFACTURER + " " + Build.MODEL + "\n";
        try (FileOutputStream out = new FileOutputStream(file(context, name))) { out.write((device + text).getBytes(StandardCharsets.UTF_8)); }
        context.getSharedPreferences("service", Context.MODE_PRIVATE).edit().putBoolean("crash_new", true).commit(); // the process ends now
    }

    private static String version(Context context) {
        try { return context.getPackageManager().getPackageInfo(context.getPackageName(), 0).versionName; }
        catch (Exception unknown) { return ""; }
    }

    // ---- The core, which is a process of its own ----

    /** Where one core may write its last words. Go writes there only when it dies. */
    public static File words(Context context) { return file(context, "core-" + java.util.UUID.randomUUID()); }

    public static void core(Context context, int code, File words) {
        try {
            String said = words.length() == 0 ? "" : Trace.core(code, read(words));
            if (!said.isEmpty()) write(context, "crash-core", said);
        } catch (IOException | RuntimeException unreadable) { /* the session tells that the core is gone */ }
        finally { words.delete(); }
    }

    /** Words of cores that Android has ended together with the app. */
    private static void sweep(Context context) {
        File[] files = context.getNoBackupFilesDir().listFiles();
        if (files != null) for (File file : files)
            if (file.getName().startsWith("core-") || file.getName().startsWith("crash") && System.currentTimeMillis() - file.lastModified() > KEPT_MS) file.delete();
    }

    // ---- What no code of the app can catch: a crash below Java, and a main thread that has stood still ----

    /** Android 11 and later remember it. */
    private static final class Ended {
        static void look(Context context) throws IOException {
            android.content.SharedPreferences memory = context.getSharedPreferences("service", Context.MODE_PRIVATE);
            long seen = memory.getLong("exit_seen", 0), latest = seen;
            android.app.ApplicationExitInfo last = null;
            for (android.app.ApplicationExitInfo exit : context.getSystemService(android.app.ActivityManager.class).getHistoricalProcessExitReasons(null, 0, 8)) {
                latest = Math.max(latest, exit.getTimestamp());
                boolean told = exit.getReason() == android.app.ApplicationExitInfo.REASON_ANR || exit.getReason() == android.app.ApplicationExitInfo.REASON_CRASH_NATIVE;
                if (told && exit.getTimestamp() > seen && System.currentTimeMillis() - exit.getTimestamp() < KEPT_MS && last == null) last = exit;
            }
            if (latest != seen) memory.edit().putLong("exit_seen", latest).apply();
            if (last == null) return;
            boolean still = last.getReason() == android.app.ApplicationExitInfo.REASON_ANR;
            byte[] trace = new byte[1 << 20];
            int size = 0;
            try (java.io.InputStream in = last.getTraceInputStream()) {
                for (int more; in != null && size < trace.length && (more = in.read(trace, size, trace.length - size)) > 0; ) size += more;
            }
            write(context, "crash", Trace.ended(still, last.getStatus(), new String(trace, 0, size, StandardCharsets.ISO_8859_1)));
        }
    }

    // ---- For the person ----

    private static String read(File file) throws IOException {
        byte[] data = new byte[(int) Math.min(file.length(), MAX)];
        try (FileInputStream in = new FileInputStream(file)) {
            int size = 0;
            for (int more; size < data.length && (more = in.read(data, size, data.length - size)) > 0; ) size += more;
            return new String(data, 0, size, StandardCharsets.UTF_8);
        }
    }

    /** What has happened, or an empty text. */
    public static String text(Context context) {
        StringBuilder all = new StringBuilder();
        for (String name : new String[]{"crash", "crash-core"}) {
            try { if (file(context, name).exists()) all.append(all.length() == 0 ? "" : "\n").append(read(file(context, name))); }
            catch (IOException gone) { /* nothing to show */ }
        }
        return all.toString();
    }

    /**
     * Once after a crash, in a window of Android over the main page: whatever has broken may be a part of every other page,
     * the one with Help as well.
     */
    public static void ask(MainActivity app) {
        boolean idle = TunnelService.active < 0 && !TunnelService.starting();
        Context context = app.getApplicationContext();
        java.lang.ref.WeakReference<MainActivity> ref = new java.lang.ref.WeakReference<>(app);
        new Thread(() -> {
            if (idle) sweep(context);
            try { if (Build.VERSION.SDK_INT >= 30) Ended.look(context); }
            catch (IOException | RuntimeException unavailable) { /* the file of the app itself is there */ }
            android.content.SharedPreferences memory = context.getSharedPreferences("service", Context.MODE_PRIVATE);
            if (!memory.getBoolean("crash_new", false) || text(context).isEmpty()) return;
            memory.edit().putBoolean("crash_new", false).apply();
            new android.os.Handler(android.os.Looper.getMainLooper()).post(() -> {
                MainActivity window = ref.get();
                if (window == null || window.isFinishing() || window.isDestroyed() || window.preview != null) return;
                window.window(new AlertDialog.Builder(window).setMessage(Lang.t("crash_title")).setNegativeButton(Lang.t("close"), null)
                    .setPositiveButton(Lang.t("crash_show"), (dialog, which) -> show(window)));
            });
        }, "crash-check").start();
    }

    public static void show(MainActivity app) {
        String text = text(app);
        app.window(new AlertDialog.Builder(app).setTitle(Lang.t("crash_title")).setMessage(Lang.t("crash_more") + "\n\n" + Lang.t("report_github") + "\n\n" + text)
            .setNegativeButton(Lang.t("close"), null).setPositiveButton(Lang.t("copy"), (window, which) -> app.copy(text))
            .setNeutralButton(Lang.t("crash_github"), (window, which) -> Invite.open(app, Project.bug(text))));
    }
}
