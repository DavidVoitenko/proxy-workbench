// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.job.JobInfo;
import android.app.job.JobScheduler;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageInstaller;
import android.net.ConnectivityManager;
import android.net.NetworkCapabilities;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.URI;
import java.util.ArrayList;
import java.util.List;
import java.util.function.LongConsumer;

/**
 * New versions that come by themselves, as far as Android allows. Once a day, and when the app opens, it asks which version is
 * the newest. On a network without a data limit it takes the file at once, on mobile data only after a tap. Updates decides
 * whether the file is genuine. Android 12 and newer let an app replace itself without a question, so that happens while nobody
 * uses the phone. Older ones always ask, and then one notice says that the new version is ready.
 */
final class AutoUpdate {
    static final String OPEN = "org.proxyworkbench.vpn.UPDATE";
    private static final int DAILY = 1, NIGHT = 2, NOTE = 4;
    private static final long HOUR_MS = 60 * 60_000L, DAY_MS = 24 * HOUR_MS, FIRST_MS = 5_000, AGAIN_MS = 20_000;
    private static final Object WAITS = new Object();
    private static long installed;                      // the version that runs. It cannot change while it runs
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    private static boolean working;                     // on the main thread
    private static volatile Look.Download running;
    /** Of the page, while it waits for the answer of Android: false when the installation has failed. */
    static java.util.function.Consumer<Boolean> answer;

    private AutoUpdate() { }

    private static SharedPreferences memory(Context context) { return context.getSharedPreferences("update", Context.MODE_PRIVATE); }

    static boolean on(Context context) { return memory(context).getBoolean("on", true); }

    static void on(Context context, boolean on) {
        memory(context).edit().putBoolean("on", on).apply();
        plan(context);
        if (!on && running != null) running.cancel();
    }

    /** The disposable test build has another name and certificate, and no release belongs to it. */
    private static boolean test(Context context) { return (context.getApplicationInfo().flags & ApplicationInfo.FLAG_TEST_ONLY) != 0; }

    // ---- When ----

    /** Android remembers the daily look, also after a restart of the phone. */
    static void plan(Context context) {
        JobScheduler jobs = context.getSystemService(JobScheduler.class);
        if (!on(context) || test(context)) {
            jobs.cancel(DAILY);
            jobs.cancel(NIGHT);
        } else if (jobs.getPendingJob(DAILY) == null) {
            jobs.schedule(new JobInfo.Builder(DAILY, new ComponentName(context, UpdateJob.class))
                .setPeriodic(DAY_MS).setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).setPersisted(true).build());
        }
    }

    private static void tonight(Context context) {
        context.getSystemService(JobScheduler.class).schedule(new JobInfo.Builder(NIGHT, new ComponentName(context, UpdateJob.class))
            .setRequiresDeviceIdle(true).setPersisted(true).build());
    }

    /** The window has opened. The first seconds belong to the person, and one look in an hour is enough. */
    static void opened(Context window) {
        Context context = window.getApplicationContext();
        plan(context);
        MAIN.removeCallbacksAndMessages(WAITS);
        if (due(context)) later(context, FIRST_MS);
    }

    private static boolean due(Context context) {
        long age = System.currentTimeMillis() - memory(context).getLong("at", 0);
        return age < 0 || age >= HOUR_MS;
    }

    /** While a connection is being made, it waits for that, and then asks through it. */
    private static void later(Context context, long ms) {
        MAIN.postAtTime(() -> {
            if (TunnelService.changed == null || !due(context)) return;
            if (connecting()) later(context, AGAIN_MS);
            else look(context, () -> { });
        }, WAITS, android.os.SystemClock.uptimeMillis() + ms);
    }

    /** From UpdateJob, on the main thread. `end` runs there in any case. */
    static void job(Context context, int id, Runnable end) {
        Locales.load(context);
        if (id == DAILY) look(context, end);
        else night(context, end);
    }

    static void stop() { if (running != null) running.cancel(); }

    private static boolean connecting() { return TunnelService.starting() || AutoRun.view().running(); }

    // ---- What is known ----

    /** The place of a checked file. Android never clears this folder, and no other app can read it. */
    private static File file(Context context, String version) { return new File(new File(context.getNoBackupFilesDir(), "update"), Updates.fileName(version)); }

    private static boolean newer(Context context, String version) {
        if (installed == 0) installed = new ApkFiles(context).own().code;
        return version != null && Updates.code(version) > installed;
    }

    /** A newer version that somebody has named, or null. */
    static String known(Context context) {
        String version = memory(context).getString("version", null);
        return newer(context, version) ? version : null;
    }

    /** A newer version whose checked file is on the phone, or null. */
    static String ready(Context context) {
        String version = memory(context).getString("ready", null);
        return newer(context, version) && file(context, version).isFile() ? version : null;
    }

    /** Wi-Fi without a data limit. */
    static boolean free(Context context) {
        ConnectivityManager networks = context.getSystemService(ConnectivityManager.class);
        NetworkCapabilities caps = networks.getNetworkCapabilities(networks.getActiveNetwork());
        return caps != null && caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_METERED) && !caps.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR);
    }

    /** After an update, or when a file is of no use. */
    static void clean(Context context) {
        memory(context).edit().remove("version").remove("ready").remove("since").remove("noted").apply();
        context.getSystemService(JobScheduler.class).cancel(NIGHT);
        context.getSystemService(NotificationManager.class).cancel(NOTE);
        File[] files = new File(context.getNoBackupFilesDir(), "update").listFiles();
        if (files != null) for (File file : files) file.delete();
    }

    // ---- The network. Never on the main thread ----

    /** Places that the person has typed on the page come after GitHub. */
    static List<Updates.Mirror> mirrors(String other) {
        List<Updates.Mirror> places = new ArrayList<>();
        places.add(Updates.GITHUB);
        if (other.isEmpty()) return places;
        String host = String.valueOf(URI.create(other).getHost());
        places.add(host.startsWith("gitlab.") ? Updates.gitlab(other) : Updates.own(other));
        return places;
    }

    static String mirror(Context context) { return context.getSharedPreferences("screen", Context.MODE_PRIVATE).getString("mirror", ""); }

<<<<<<< HEAD
    /** Through the server that works now. Without a session the core looks for a way as for every other download. */
    static Look.Download network(Context context, long limitMs, LongConsumer progress) {
=======
    /**
     * Through the server that works now. Without a session the core looks for a way as for every other download, and GitHub sees
     * the address of the phone. Nobody has asked for the daily look, so for a person who always hides the address
     * it is null then, and later it uses that server only. On the page the person taps a button.
     */
    static Look.Download network(Context context, long limitMs, boolean asked, LongConsumer progress) {
>>>>>>> design/phone
        OpenNodes saved = OpenNodes.EMPTY;
        try { saved = OpenStore.load(context).state; }
        catch (Exception unreadable) { /* the direct way needs no server */ }
        Look.Download network = new Look.Download(context, saved, limitMs, progress);
<<<<<<< HEAD
        if (TunnelService.health.state == Health.State.CONNECTED)
            for (OpenNodes.Node node : saved.nodes) if (node.key.equals(TunnelService.lastKey())) network.through(node);
        return network;
=======
        boolean only = saved.hide && !asked;
        if (TunnelService.health.state == Health.State.CONNECTED)
            for (OpenNodes.Node node : saved.nodes) if (node.key.equals(TunnelService.lastKey())) return network.through(node, only);
        return only ? null : network;
>>>>>>> design/phone
    }

    static Updates.Found check(Context context, Look.Download network) {
        Updates.Found found = Updates.check(new ApkFiles(context).own().code, mirrors(mirror(context)), network);
        if (found.answered > 0) memory(context).edit().putLong("at", System.currentTimeMillis()).putString("version", found.version).apply();
        return found;
    }

    /** Downloads and checks. Afterwards ready() names the version. */
    static synchronized void take(Context context, Updates.Found found, Look.Download network) throws IOException {
        if (found.version.equals(ready(context))) return; // the page and the daily look may want the same
        File target = file(context, found.version), folder = target.getParentFile();
        File[] older = folder.listFiles();
        if (older != null) for (File file : older) file.delete();
        if (!folder.isDirectory() && !folder.mkdirs()) throw new IOException();
        ApkFiles files = new ApkFiles(context);
        try {
            Updates.download(found, files.own(), target, network, files);
        } catch (OpenNodes.Failure failure) {
            // The next day would bring the same file of a stranger, 18 MB each time.
            if (failure.code.equals("unverified")) memory(context).edit().putString("refused", found.version).apply();
            throw failure;
        }
        memory(context).edit().putString("ready", found.version).putLong("since", System.currentTimeMillis()).remove("refused").apply();
    }

    private static void look(Context window, Runnable end) {
        Context context = window.getApplicationContext();
        if (!on(context) || test(context) || working || connecting()) {
            end.run();
            return;
        }
        working = true;
        new Thread(() -> {
            try { step(context); }
            catch (IOException | RuntimeException later) { /* the next look comes, and the page says what is wrong */ }
            running = null;
            MAIN.post(() -> {
                working = false;
                if (TunnelService.changed != null) TunnelService.changed.run();
                end.run();
            });
        }, "update").start();
    }

    private static void step(Context context) throws IOException {
<<<<<<< HEAD
        Updates.Found found = check(context, running = network(context, 60_000, null));
        boolean refused = found.version != null && found.version.equals(memory(context).getString("refused", null));
        if (found.version == null || refused) return;
        if (next(context, found.version) == Updates.Step.TAKE) take(context, found, running = network(context, 15 * 60_000L, null));
        switch (next(context, found.version)) {
            case TELL: note(context, Lang.t("update_found", found.version), Lang.t("update_note_data"), "data " + found.version); break;
=======
        Look.Download ask = network(context, 60_000, false, null);
        if (ask == null) return;
        Updates.Found found = check(context, running = ask);
        boolean refused = found.version != null && found.version.equals(memory(context).getString("refused", null));
        if (found.version == null || refused) return;
        if (next(context, found.version) == Updates.Step.TAKE) {
            Look.Download file = network(context, 15 * 60_000L, false, null);
            if (file == null) return;
            take(context, found, running = file);
        }
        switch (next(context, found.version)) {
            case TELL: note(context, Lang.t("update_found", found.version), Lang.t("update_data"), "data " + found.version); break;
>>>>>>> design/phone
            case NIGHT: tonight(context); break;
            case ASK: ask(context); break;
            default:
        }
    }

    private static Updates.Step next(Context context, String version) {
        long since = System.currentTimeMillis() - memory(context).getLong("since", 0);
        return Updates.next(true, version.equals(ready(context)), since, free(context), silent(context), connecting());
    }

    /** Android 12 is the first one that lets an app replace itself without a question. */
    private static boolean silent(Context context) {
        boolean hide = true;
        try { hide = OpenStore.load(context).state.hide; }
        catch (Exception unreadable) { /* then the person decides */ }
        return Updates.unseen(Build.VERSION.SDK_INT >= 31, TunnelService.active >= 0, TunnelService.openSession(), hide);
    }

    // ---- The installation ----

    private static void night(Context context, Runnable end) {
        if (!on(context) || ready(context) == null) {
            end.run();
            return;
        }
        // Somebody looks at the app, or a connection is being made: the next night is as good.
        if (TunnelService.changed != null || connecting()) {
            tonight(context);
            end.run();
            return;
        }
        new Thread(() -> {
            try {
                if (silent(context)) install(context);
                else ask(context);
            } catch (Exception failed) { ask(context); }
            MAIN.post(end);
        }, "update").start();
    }

    /** Checks the file once more and gives it to Android, which compares the certificate again. Not on the main thread. */
    static void install(Context context) throws IOException {
        String version = ready(context);
        if (version == null) throw new OpenNodes.Failure("update_gone");
        File file = file(context, version);
        ApkFiles files = new ApkFiles(context);
        if (Updates.judge(files.own(), files.inspect(file)) != Updates.Verdict.NEWER) {
            clean(context);
            throw new OpenNodes.Failure("unverified");
        }
<<<<<<< HEAD
=======
        give(context, file);
    }

    private static void give(Context context, File file) throws IOException {
>>>>>>> design/phone
        PackageInstaller installer = context.getPackageManager().getPackageInstaller();
        for (PackageInstaller.SessionInfo old : installer.getMySessions()) installer.abandonSession(old.getSessionId());
        PackageInstaller.SessionParams wish = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        wish.setAppPackageName(context.getPackageName());
        wish.setSize(file.length());
        if (Build.VERSION.SDK_INT >= 31) wish.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED);
        int id = installer.createSession(wish);
        try (PackageInstaller.Session session = installer.openSession(id)) {
            try (InputStream input = new FileInputStream(file); OutputStream output = session.openWrite("app", 0, file.length())) {
                byte[] block = new byte[64 << 10];
                for (int n; (n = input.read(block)) > 0; ) output.write(block, 0, n);
                session.fsync(output);
            }
            // Android writes its answer into this intent, so it must be able to.
            int change = Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0;
            session.commit(PendingIntent.getBroadcast(context, 0, new Intent(context, Installed.class).setPackage(context.getPackageName()),
                PendingIntent.FLAG_UPDATE_CURRENT | change).getIntentSender());
        }
    }

    /** What Android says about it. After a success this process is gone, and Restarted goes on. */
    static void answered(Context context, Intent intent) {
        int status = intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
        java.util.function.Consumer<Boolean> page = answer;
        if (status == PackageInstaller.STATUS_PENDING_USER_ACTION) {
            Intent question = intent.getParcelableExtra(Intent.EXTRA_INTENT);
            if (page == null || question == null) {
                Locales.load(context);
                ask(context);
                return;
            }
            try { context.startActivity(question.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)); }
            catch (RuntimeException missing) { page.accept(false); }
        } else if (page != null) {
            page.accept(status == PackageInstaller.STATUS_SUCCESS || status == PackageInstaller.STATUS_FAILURE_ABORTED);
        }
    }

    /** The file for the installer of Android, which reads it from ShareFiles. For phones that refuse the way above. */
    static File copy(Context context) throws IOException {
        String version = ready(context);
        if (version == null) throw new OpenNodes.Failure("update_gone");
        File copy = ShareFiles.create(context, Updates.fileName(version));
        java.nio.file.Files.copy(file(context, version).toPath(), copy.toPath());
        return copy;
    }

    // ---- The notice ----

    private static void ask(Context context) {
        String version = ready(context);
        if (version != null) note(context, Lang.t("update_new_ready"), Lang.t("update_note_ready", version), "ready " + version);
    }

    /** Once for every version. */
    private static void note(Context context, String title, String text, String what) {
        if (what.equals(memory(context).getString("noted", null))) return;
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        manager.createNotificationChannel(new NotificationChannel("update", Lang.t("menu_update"), NotificationManager.IMPORTANCE_DEFAULT));
        manager.notify(NOTE, new Notification.Builder(context, "update")
            .setSmallIcon(context.getResources().getIdentifier("ic_layers", "drawable", context.getPackageName())).setAutoCancel(true)
            .setContentTitle(title).setContentText(text).setStyle(new Notification.BigTextStyle().bigText(text))
            .setContentIntent(PendingIntent.getActivity(context, 2, new Intent(context, MainActivity.class).setAction(OPEN),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT)).build());
        memory(context).edit().putString("noted", what).apply();
    }
}
