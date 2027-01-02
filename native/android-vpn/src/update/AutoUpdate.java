// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.update;

import org.proxyworkbench.vpn.PhoneOptions;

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
import android.net.NetworkRequest;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.function.LongConsumer;
import org.proxyworkbench.vpn.Installed;
import org.proxyworkbench.vpn.DiscreetStore;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.ShareFiles;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.UpdateJob;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.search.Shield;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.OpenStore;
import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Locales;

/**
 * New versions that come by themselves, as far as Android allows. Once a day, and when the app opens, it asks which version is
 * the newest. On a network without a data limit it takes the file at once, on mobile data only after a tap. Updates decides
 * whether the file is genuine. Android 12 and newer let an app replace itself without a question, so that happens while nobody
 * uses the phone. Older ones always ask, and then one notice says that the new version is ready.
 */
public final class AutoUpdate {
    public static final String OPEN = "org.proxyworkbench.vpn.UPDATE";
    private static final String NOTICE_TOKEN = "notice_token";
    private static final int DAILY = 1, NIGHT = 2, NOTE = 4;
    private static final long HOUR_MS = 60 * 60_000L, DAY_MS = 24 * HOUR_MS, FIRST_MS = 5_000, AGAIN_MS = 20_000;
    private static final Object WAITS = new Object();
    private static long installed;                      // the version that runs. It cannot change while it runs
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    private static boolean working;                     // on the main thread
    private static volatile Look.Download running;
    /** Of the page, while it waits for the answer of Android: false when the installation has failed. */
    public static java.util.function.Consumer<Boolean> answer;

    private AutoUpdate() { }

    private static SharedPreferences memory(Context context) { return context.getSharedPreferences("update", Context.MODE_PRIVATE); }

    public static boolean on(Context context) { return !Delivery.STORE && memory(context).getBoolean("on", true); }

    public static void on(Context context, boolean on) {
        memory(context).edit().putBoolean("on", on).apply();
        plan(context);
        if (!on) stop();
    }

    /** The disposable test build has another name and certificate, and no release belongs to it. */
    private static boolean test(Context context) { return (context.getApplicationInfo().flags & ApplicationInfo.FLAG_TEST_ONLY) != 0; }

    // ---- When ----

    /** Android remembers the daily look, also after a restart of the phone. */
    public static void plan(Context context) {
        JobScheduler jobs = context.getSystemService(JobScheduler.class);
        if (!on(context) || test(context)) {
            jobs.cancel(DAILY);
            jobs.cancel(NIGHT);
        } else {
            boolean wifi = PhoneOptions.saving(context);
            JobInfo old = jobs.getPendingJob(DAILY);
            if (old != null) {
                if (Build.VERSION.SDK_INT >= 28) {
                    if (old.getRequiredNetwork() != null
                            && old.getRequiredNetwork().hasTransport(NetworkCapabilities.TRANSPORT_WIFI) == wifi) return;
                } else {
                    int wanted = wifi ? JobInfo.NETWORK_TYPE_UNMETERED : JobInfo.NETWORK_TYPE_ANY;
                    if (old.getNetworkType() == wanted) return;
                }
            }
            JobInfo.Builder job = new JobInfo.Builder(DAILY, new ComponentName(context, UpdateJob.class))
                .setPeriodic(DAY_MS).setPersisted(true);
            if (wifi) {
                if (Build.VERSION.SDK_INT >= 28) job.setRequiredNetwork(new NetworkRequest.Builder()
                    .addCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
                    .addTransportType(NetworkCapabilities.TRANSPORT_WIFI).build());
                else job.setRequiredNetworkType(JobInfo.NETWORK_TYPE_UNMETERED);
            }
            else job.setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY);
            jobs.schedule(job.build());
        }
    }

    private static void tonight(Context context) {
        context.getSystemService(JobScheduler.class).schedule(new JobInfo.Builder(NIGHT, new ComponentName(context, UpdateJob.class))
            .setRequiresDeviceIdle(true).setPersisted(true).build());
    }

    /** The window has opened. The first seconds belong to the person, and one look in an hour is enough. */
    public static void opened(Context window) {
        if (Delivery.STORE) return;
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
    public static void job(Context context, int id, Runnable end) {
        Locales.load(context);
        if (id == DAILY) look(context, end);
        else night(context, end);
    }

    public static void stop() {
        Look.Download task = running;
        if (task != null) task.cancel();
    }

    private static boolean connecting() { return TunnelService.starting() || AutoRun.view().running(); }

    // ---- What is known ----

    /** The place of a checked file. Android never clears this folder, and no other app can read it. */
    private static File file(Context context, String version) { return new File(new File(context.getNoBackupFilesDir(), "update"), Updates.fileName(version)); }

    private static boolean newer(Context context, String version) {
        if (installed == 0) installed = new ApkFiles(context).own().code;
        return version != null && Updates.code(version) > installed && !withdrawn(context).contains(version);
    }

    /** Versions that a signed note of the project has taken back. A place that has stayed behind must not bring them again. */
    private static Set<String> withdrawn(Context context) { return memory(context).getStringSet("withdrawn", Collections.emptySet()); }

    static Set<String> savedWithdrawn(Context context) { return new HashSet<>(withdrawn(context)); }

    static long savedSpareMade(Context context) { return memory(context).getLong("spare_made", 0L); }

    static void rememberSpare(Context context, Set<String> newlyWithdrawn, long spareMade) {
        SharedPreferences prefs = memory(context);
        Set<String> merged = new HashSet<>(withdrawn(context));
        boolean changed = merged.addAll(newlyWithdrawn);
        long savedMade = prefs.getLong("spare_made", 0L);
        if (!changed && spareMade <= savedMade) return;
        SharedPreferences.Editor edit = prefs.edit();
        if (changed) edit.putStringSet("withdrawn", merged);
        if (spareMade > savedMade) edit.putLong("spare_made", spareMade);
        edit.apply();
        String ready = prefs.getString("ready", null);
        if (ready != null && merged.contains(ready)) clean(context);
        String version = prefs.getString("version", null);
        if (version != null && merged.contains(version)) prefs.edit().remove("version").apply();
    }

    /** Whether a signed note has taken this version back. A file from a USB stick may still have it. */
    public static boolean gone(Context context, String version) { return withdrawn(context).contains(version); }

    /** A newer version that somebody has named, or null. */
    public static String known(Context context) {
        if (Delivery.STORE) return null;
        String version = memory(context).getString("version", null);
        return newer(context, version) ? version : null;
    }

    /** A newer version whose checked file is on the phone, or null. */
    public static String ready(Context context) {
        if (Delivery.STORE) return null;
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
    public static void clean(Context context) {
        synchronized (AutoUpdate.class) {
            memory(context).edit().remove("version").remove("ready").remove("ready_sha256").remove("since").remove("noted").apply();
            context.getSystemService(JobScheduler.class).cancel(NIGHT);
            context.getSystemService(NotificationManager.class).cancel(NOTE);
            File[] files = new File(context.getNoBackupFilesDir(), "update").listFiles();
            if (files != null) for (File file : files) file.delete();
        }
    }

    // ---- The network. Never on the main thread ----

    /** Opt-in fallback mirrors (GitHub raw, jsDelivr). Off by default. */
    public static boolean fallbackOn(Context context) { return memory(context).getBoolean("fallback", false); }

    public static void fallbackOn(Context context, boolean on) { memory(context).edit().putBoolean("fallback", on).apply(); }

    /** Closed source code of the latest check or downloaded update. */
    public static String lastSource(Context context) { return memory(context).getString("source", ""); }

    /** Places that the person has typed on the page come after GitHub (and built-in mirrors when enabled). */
    public static List<Updates.Mirror> mirrors(String other) {
        return mirrors(other, false);
    }

    public static List<Updates.Mirror> mirrors(String other, boolean fallback) {
        List<Updates.Mirror> places = new ArrayList<>();
        places.add(Updates.GITHUB);
        if (fallback) {
            places.add(Updates.GITHUB_RAW);
            places.add(Updates.JSDELIVR);
        }
        if (other.isEmpty()) return places;
        String host = String.valueOf(URI.create(other).getHost());
        places.add(host.startsWith("gitlab.") ? Updates.gitlab(other) : Updates.own(other));
        return places;
    }

    public static String mirror(Context context) { return context.getSharedPreferences("screen", Context.MODE_PRIVATE).getString("mirror", ""); }

    /**
     * Through the server that works now. Without a session the core looks for a way as for every other download, and GitHub sees
     * the address of the phone. Nobody has asked for the daily look, so for a person who always hides the address
     * it is null then, and later it uses that server only. On the page the person taps a button.
     */
    public static Look.Download network(Context context, long limitMs, boolean asked, LongConsumer progress) {
        OpenNodes saved = OpenNodes.EMPTY;
        try { saved = OpenStore.load(context).state; }
        catch (Exception unreadable) {
            if (!asked) return null; // the daily job cannot know whether the person insists on hiding the address
        }
        if (!asked && PhoneOptions.defer(context)) return null;
        Look.Download network = new Look.Download(context, saved, limitMs, progress);
        if (!asked) network.automatic();
        boolean only = (saved.hide || Shield.doubled(context) || saved.tor()) && !asked;
        if (TunnelService.health.state == Health.State.CONNECTED)
            for (OpenNodes.Node node : saved.used()) if (!saved.warp() && node.key.equals(TunnelService.lastKey())) return network.through(node, only);
        return only ? null : network;
    }

    public static Updates.Found check(Context context, Look.Download network) {
        long savedMade = memory(context).getLong("spare_made", 0L);
        Updates.Found found = Updates.check(new ApkFiles(context).own().code,
            mirrors(mirror(context), fallbackOn(context)), network, withdrawn(context), savedMade);
        if (found.answered > 0) {
            SharedPreferences.Editor edit = memory(context).edit().putLong("at", System.currentTimeMillis())
                .putStringSet("withdrawn", new HashSet<>(found.withdrawn));
            if (found.spareMade > savedMade) edit.putLong("spare_made", found.spareMade);
            // A spare place can be behind. Only GitHub or a signed note takes a known version away.
            if (found.version != null || found.github || known(context) == null) edit.putString("version", found.version);
            if (!found.source.isEmpty()) edit.putString("source", found.source);
            edit.apply();
            String ready = memory(context).getString("ready", null);
            if (ready != null && found.withdrawn.contains(ready)) clean(context);
        }
        return found;
    }

    /** Downloads and checks. Afterwards ready() names the version. */
    public static synchronized void take(Context context, Updates.Found found, Look.Download network) throws IOException {
        if (found.version.equals(ready(context))) return; // the page and the daily look may want the same
        File target = file(context, found.version), folder = target.getParentFile();
        File[] older = folder.listFiles();
        if (older != null) for (File file : older) file.delete();
        if (!folder.isDirectory() && !folder.mkdirs()) throw new IOException();
        ApkFiles files = new ApkFiles(context);
        Updates.Taken taken;
        try {
            taken = Updates.downloadFrom(found, files.own(), target, network, files,
                (newlyWithdrawn, floor) -> rememberSpare(context, newlyWithdrawn, floor));
        } catch (OpenNodes.Failure failure) {
            // The next day would bring the same file of a stranger, 18 MB each time.
            if (failure.code.equals("unverified")) memory(context).edit().putString("refused", found.version).apply();
            throw failure;
        }
        String sum = Updates.sha256(target);
        long savedMade = memory(context).getLong("spare_made", 0L);
        SharedPreferences.Editor edit = memory(context).edit().putString("ready", found.version).putString("ready_sha256", sum)
            .putString("source", taken.mirror.kind)
            .putStringSet("withdrawn", new HashSet<>(taken.withdrawn))
            .putLong("since", System.currentTimeMillis()).remove("refused");
        if (taken.spareMade > savedMade) edit.putLong("spare_made", taken.spareMade);
        edit.apply();
        if (taken.withdrawn.contains(found.version)) {
            clean(context);
            throw new OpenNodes.Failure("mirrors_failed");
        }
    }

    private static void look(Context window, Runnable end) {
        Context context = window.getApplicationContext();
        if (!on(context) || test(context) || working || connecting() || PhoneOptions.defer(context)) {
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
        Look.Download ask = network(context, 60_000, false, null);
        if (ask == null) return;
        running = ask;
        if (!on(context)) return;
        Updates.Found found = check(context, ask);
        boolean refused = found.version != null && found.version.equals(memory(context).getString("refused", null));
        if (!on(context) || found.version == null || refused) return;
        if (next(context, found.version) == Updates.Step.TAKE) {
            Look.Download file = network(context, 15 * 60_000L, false, null);
            if (file == null) return;
            running = file;
            if (!on(context)) return;
            take(context, found, file);
        }
        if (!on(context)) return;
        switch (next(context, found.version)) {
            case TELL: note(context, Lang.t("update_found", found.version), Lang.t("update_data"), "data " + found.version); break;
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
        if (!on(context)) return false;
        // A package replacement would end the session and lose the guests.
        if (TunnelService.sharing()) return false;
        if (connecting() || TunnelService.active >= 0 && (TunnelService.protectsSession(context) || TunnelService.health.pair))
            return false;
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

    private static String verifyReady(Context context, String version, File file) throws IOException {
        String expected = memory(context).getString("ready_sha256", null);
        String digest = Updates.sha256(file);
        if (expected == null || expected.isEmpty()
                || !MessageDigest.isEqual(expected.getBytes(StandardCharsets.UTF_8), digest.getBytes(StandardCharsets.UTF_8))) {
            clean(context);
            throw new OpenNodes.Failure("unverified");
        }
        ApkFiles files = new ApkFiles(context);
        Updates.Apk apk = files.inspect(file);
        if (Updates.judge(files.own(), apk) != Updates.Verdict.NEWER || apk.code != Updates.code(version)) {
            clean(context);
            throw new OpenNodes.Failure("unverified");
        }
        return digest;
    }

    /** Checks the file once more and gives it to Android, which compares the certificate again. Not on the main thread. */
    public static void install(Context context) throws IOException {
        synchronized (AutoUpdate.class) {
            String version = ready(context);
            if (version == null) throw new OpenNodes.Failure("update_gone");
            File file = file(context, version);
            String digest = verifyReady(context, version, file);
            give(context, file, digest, !(context instanceof MainActivity));
        }
    }

    private static void give(Context context, File file, String expectedSha256, boolean automatic) throws IOException {
        PackageInstaller installer = context.getPackageManager().getPackageInstaller();
        for (PackageInstaller.SessionInfo old : installer.getMySessions()) installer.abandonSession(old.getSessionId());
        PackageInstaller.SessionParams wish = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        wish.setAppPackageName(context.getPackageName());
        wish.setSize(file.length());
        if (Build.VERSION.SDK_INT >= 31) wish.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED);
        int id = installer.createSession(wish);
        PackageInstaller.Session opened;
        try { opened = installer.openSession(id); }
        catch (IOException | RuntimeException failed) {
            installer.abandonSession(id);
            throw failed;
        }
        try (PackageInstaller.Session session = opened) {
            try {
                try (OutputStream output = session.openWrite("app", 0, file.length())) {
                    Updates.copyVerified(file, output, expectedSha256);
                    session.fsync(output);
                }
                // Android writes its answer into this intent, so it must be able to.
                int change = Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0;
                PendingIntent result = PendingIntent.getBroadcast(context, id, new Intent(context, Installed.class).setPackage(context.getPackageName()),
                    PendingIntent.FLAG_UPDATE_CURRENT | change);
                if (automatic && !silent(context)) throw new IOException();
                session.commit(result.getIntentSender());
            } catch (IOException | RuntimeException failed) {
                session.abandon();
                if (failed instanceof OpenNodes.Failure) clean(context);
                throw failed;
            }
        }
    }

    /** What Android says about it. After a success this process is gone, and Restarted goes on. */
    public static void answered(Context context, Intent intent) {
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
    public static File copy(Context context) throws IOException {
        synchronized (AutoUpdate.class) {
            String version = ready(context);
            if (version == null) throw new OpenNodes.Failure("update_gone");
            File source = file(context, version);
            String digest = verifyReady(context, version, source);
            File copy = ShareFiles.create(context, Updates.fileName(version));
            try (OutputStream out = new FileOutputStream(copy)) {
                Updates.copyVerified(source, out, digest);
            } catch (IOException | RuntimeException failed) {
                copy.delete();
                if (failed instanceof OpenNodes.Failure) clean(context);
                throw failed;
            }
            return copy;
        }
    }

    // ---- The notice ----

    private static String freshToken() {
        byte[] bytes = new byte[16];
        new SecureRandom().nextBytes(bytes);
        StringBuilder out = new StringBuilder(32);
        for (byte b : bytes) out.append(String.format(java.util.Locale.ROOT, "%02x", b));
        return out.toString();
    }

    public static boolean fromNotice(Context context, Intent intent) {
        if (intent == null) return false;
        String expected = memory(context).getString(NOTICE_TOKEN, null);
        String got = intent.getStringExtra(NOTICE_TOKEN);
        return expected != null && !expected.isEmpty() && got != null
            && MessageDigest.isEqual(expected.getBytes(StandardCharsets.UTF_8), got.getBytes(StandardCharsets.UTF_8));
    }

    private static void ask(Context context) {
        if (!on(context)) return;
        String version = ready(context);
        if (version != null) note(context, Lang.t("update_new_ready"), Lang.t("update_note_ready", version), "ready " + version);
    }

    /** Once for every version. */
    private static void note(Context context, String title, String text, String what) {
        if (what.equals(memory(context).getString("noted", null))) return;
        boolean quiet = DiscreetStore.disguised(context);
        String token = freshToken();
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        NotificationChannel channel = new NotificationChannel("update",
            quiet ? Lang.t("discreet_channel") : Lang.t("menu_update"), NotificationManager.IMPORTANCE_DEFAULT);
        if (quiet) channel.setLockscreenVisibility(Notification.VISIBILITY_SECRET);
        manager.createNotificationChannel(channel);
        String shownTitle = quiet ? Lang.t("discreet_update_title") : title;
        String shownText = quiet ? Lang.t("discreet_update_note") : text;
        Notification.Builder notice = new Notification.Builder(context, "update")
            .setSmallIcon(TunnelService.icon(context)).setAutoCancel(true)
            .setContentTitle(shownTitle).setContentText(shownText).setStyle(new Notification.BigTextStyle().bigText(shownText))
            .setContentIntent(PendingIntent.getActivity(context, 2, new Intent(context, MainActivity.class).setAction(OPEN).putExtra(NOTICE_TOKEN, token),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT));
        if (quiet) notice.setVisibility(Notification.VISIBILITY_SECRET);
        manager.notify(NOTE, notice.build());
        memory(context).edit().putString("noted", what).putString(NOTICE_TOKEN, token).apply();
    }
}
