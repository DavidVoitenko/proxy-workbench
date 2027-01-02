// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import org.proxyworkbench.vpn.PhoneOptions;

import android.content.Context;
import android.content.SharedPreferences;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;
import java.io.IOException;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.Collection;
import java.util.List;
import java.util.Map;
import java.util.function.UnaryOperator;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.servers.OpenLinks;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.OpenStore;
import org.proxyworkbench.vpn.servers.Pool;
import org.proxyworkbench.vpn.session.CoreSession;
import org.proxyworkbench.vpn.update.AutoUpdate;

/**
 * Keeps the reserve of this phone fresh while downloads still work: after the consent to strangers' servers, once
 * a day on a network without a data limit, and only while the app is on the screen or its VPN runs. Somebody who has
 * only mobile data gets a small one every third day. There is no alarm and no job of its own. A failure is not an
 * event, because the old reserve is still there. Servers that have answered in a search join it in every country.
 */
public final class ReserveKeeper {
    private static final long PAUSE_MS = 60 * 60_000L, TEST_MS = 3 * 60_000L;
    private static final int SMALL = 60; // servers to test on mobile data, less than a megabyte
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    private static final Object FILE = new Object();
    /** Snapshot of the reserve file and any running collection. */
    public static final class Status {
        public final int count;
        public final long at;
        public final boolean running;
        public final boolean testing;
        public final int done;
        public final int total;

        Status(int count, long at, boolean running, boolean testing, int done, int total) {
            this.count = count;
            this.at = at;
            this.running = running;
            this.testing = testing;
            this.done = done;
            this.total = total;
        }
    }

    public static volatile Runnable changed;
    // On the main thread.
    private static long next;
    private static Object turn;             // of the collection that runs
    private static Look.Download download;
    private static CoreSession test;
    private static boolean testing, manual;
    private static int done, total;
    private static String outcome;

    private ReserveKeeper() { }

    private static void notifyChanged() {
        Runnable listener = changed;
        if (listener == null) return;
        if (Looper.myLooper() == Looper.getMainLooper()) listener.run();
        else MAIN.post(ReserveKeeper::notifyChanged);
    }

    /** Public bridge to AutoRun.limited() for screens that show the network state. */
    public static boolean limited(Context context) { return AutoRun.limited(context); }

    /** Reads only the cached count and date plus live progress state on the main thread. */
    public static Status status(Context context) {
        SharedPreferences prefs = memory(context);
        return new Status(prefs.getInt("count", 0), prefs.getLong("at", 0), turn != null, testing, done, total);
    }

    /** Returns and clears the last outcome of a manual prepare() run, if any. */
    public static String takeOutcome() {
        String value = outcome;
        outcome = null;
        return value;
    }

    public static void cancel() { stop(); }

    /**
     * Starts a manual collection using the same flow as consider(). Returns null if started
     * (or already running), or a string/Problem code explaining why it could not start.
     */
    public static String prepare(Context context) {
        if (turn != null) {
            manual = true;
            notifyChanged();
            return null;
        }
        if (Shield.doubled(context) && !Shield.sealed(context)) return "closed_two_servers";
        if (AutoRun.view().running()) return "error_busy";
        if (!AutoRun.strangers(context)) return "error_generic";
        String link = Look.link(context);
        if (link == null) return "no_network";
        if ("vpn".equals(link)) return "vpn_is_on";
        ConnectivityManager networks = context.getSystemService(ConnectivityManager.class);
        Network network = networks.getActiveNetwork();
        NetworkCapabilities caps = network == null ? null : networks.getNetworkCapabilities(network);
        if (!CoreSession.eligible(caps, false)) return "no_network";
        boolean small = !caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_METERED);
        outcome = null;
        manual = true;
        collect(context.getApplicationContext(), network, small, true);
        return null;
    }

    // The file is sealed and slow to open, so the main thread only reads its size and date.
    private static SharedPreferences memory(Context context) { return context.getSharedPreferences("reserve", Context.MODE_PRIVATE); }

    static boolean empty(Context context) { return memory(context).getInt("count", 0) == 0; }

    /** On another thread. */
    static Reserve load(Context context) { synchronized (FILE) { return OpenStore.reserve(context); } }

    private static void change(Context context, UnaryOperator<Reserve> step) {
        synchronized (FILE) {
            Reserve before = OpenStore.reserve(context), after = step.apply(before);
            if (after == before) return;
            try { OpenStore.save(context, after); }
            catch (Exception full) { return; }
            memory(context).edit().putInt("count", after.list.nodes.size()).putLong("at", after.at).apply();
            MAIN.post(ReserveKeeper::notifyChanged);
        }
    }

    private static void later(Runnable work) { new Thread(work, "reserve").start(); }

    public static String asset(Context context, String name) throws IOException {
        try (InputStream input = context.getAssets().open(name)) {
            return OpenLinks.text(Pool.readBytes(input, OpenNodes.MAX_BYTES));
        }
    }

    private static Approved approved(Context context) throws IOException { return new Approved(asset(context, Approved.FILE)); }

    /** Servers of strangers that the person has just taken, from the codes of a computer, a .pwopen file or a list. */
    public static void added(Context context, OpenNodes before, OpenNodes after) {
        List<OpenNodes.Node> fresh = new ArrayList<>();
        for (OpenNodes.Node node : after.nodes)
            if (after.strangers.contains(node.key) && !before.strangers.contains(node.key)) fresh.add(node);
        if (fresh.isEmpty()) return;
        Context app = context.getApplicationContext();
        later(() -> merge(app, fresh));
    }

    static void merge(Context context, Collection<OpenNodes.Node> nodes) {
        try {
            Approved open = approved(context);
            change(context, old -> old.merge(nodes, open::covers, System.currentTimeMillis() / 1000));
        } catch (IOException | RuntimeException broken) { /* the reserve is only a help */ }
    }

    public static void worked(Context context, String key) { later(() -> change(context, old -> old.mark(key))); }

    /** These have answered just now. */
    static void alive(Context context, Collection<OpenNodes.Node> nodes) {
        if (nodes.isEmpty()) return;
        Context app = context.getApplicationContext();
        later(() -> {
            try {
                Approved open = approved(app);
                change(app, old -> old.alive(nodes, open::covers, System.currentTimeMillis() / 1000));
            } catch (IOException | RuntimeException broken) { /* the reserve is only a help */ }
        });
    }

    /** The servers that came with the app, while there is nothing better. Not on the main thread. */
    static void sow(Context context) {
        if (empty(context)) merge(context, Known.seeds(context).limited(Look.region(context)));
    }

    @SuppressWarnings("deprecation")
    static boolean roaming(Context context) {
        ConnectivityManager networks = context.getSystemService(ConnectivityManager.class);
        if (networks == null) return false;
        if (android.os.Build.VERSION.SDK_INT >= 28) {
            NetworkCapabilities caps = networks.getNetworkCapabilities(networks.getActiveNetwork());
            return caps != null && !caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_ROAMING);
        }
        android.net.NetworkInfo info = networks.getActiveNetworkInfo();
        return info != null && info.isRoaming();
    }

    public static boolean metered(Context context) {
        ConnectivityManager networks = context.getSystemService(ConnectivityManager.class);
        NetworkCapabilities caps = networks.getNetworkCapabilities(networks.getActiveNetwork());
        return caps != null && !caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_METERED);
    }

    /** "Delete all keys" leaves nothing behind. */
    public static void cleared(Context context) { memory(context).edit().clear().apply(); }

    /** Called often on the main thread, for example with every message of the core. */
    public static void consider(Context context) {
        long now = SystemClock.elapsedRealtime();
        if (now < next || turn != null || Shield.doubled(context) && !Shield.sealed(context)) return; // the test would tell second servers who is here
        PowerManager power = context.getSystemService(PowerManager.class);
        if (power != null && !power.isInteractive() || PhoneOptions.defer(context)) return;
        next = now + 60_000;
        SharedPreferences memory = memory(context);
        long jitter = Spread.jitter(Known.seed(context), "reserve", Spread.JITTER_S);
        if (!AutoRun.strangers(context) || AutoRun.view().running() || AutoRun.limited(context)
            || !Reserve.due(memory.getInt("count", 0), memory.getLong("collected", 0), System.currentTimeMillis() / 1000, jitter)) return;
        ConnectivityManager networks = context.getSystemService(ConnectivityManager.class);
        Network network = networks.getActiveNetwork();
        NetworkCapabilities caps = network == null ? null : networks.getNetworkCapabilities(network);
        if (!CoreSession.eligible(caps, false)) return;
        // Networks with approved sites are found most on mobile data, so a phone that has nothing else needs a reserve too.
        boolean small = !caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_METERED);
        long age = System.currentTimeMillis() / 1000 - memory.getLong("collected", 0);
        if (small && (roaming(context) || age >= 0 && age < 3 * Reserve.DAY + jitter)) return;
        next = now + (small ? 6 : 1) * PAUSE_MS;
        collect(context.getApplicationContext(), network, small, false);
    }

    /** A search needs the network for itself, and the consent may be withdrawn. */
    static void stop() {
        boolean had = turn != null || download != null || test != null || testing || done != 0 || total != 0;
        turn = null;
        testing = false;
        done = 0;
        total = 0;
        manual = false;
        if (download != null) download.cancel();
        if (test != null) test.cancel();
        download = null;
        test = null;
        if (had) notifyChanged();
    }

    private static void collect(Context context, Network network, boolean small, boolean allowGeneral) {
        Object mine = turn = new Object();
        testing = false;
        done = 0;
        total = 0;
        notifyChanged();
        later(() -> {
            OpenNodes found = OpenNodes.EMPTY;
            try {
                Look.Download task = new Look.Download(context, OpenStore.load(context).state, 60_000, null);
                if (!allowGeneral) task.automatic();
                MAIN.post(() -> { if (turn == mine) download = task; else task.cancel(); });
                List<PublicLists.Source> all = PublicLists.all(asset(context, "public_sources.json"),
                    AutoUpdate.fallbackOn(context), AutoUpdate.mirror(context));
                String country = Look.country(context).toLowerCase(java.util.Locale.ROOT);
                List<PublicLists.Source> lists = allowGeneral
                    ? Reserve.prepareSources(all, country, small)
                    : Reserve.sources(all, country);
                if (!allowGeneral && small) lists.removeIf(source -> !source.purpose.equals("whitelist"));
                boolean generalFallback = allowGeneral && Reserve.sources(all, country).isEmpty();
                int cap = small ? SMALL : generalFallback ? Reserve.TESTS : Integer.MAX_VALUE;
                java.util.Set<String> done = new java.util.HashSet<>();
                List<OpenNodes.Node> nodes = new ArrayList<>();
                // A look at the lists ends soon after the first one, so what is missing has another turn.
                long seed = Known.seed(context);
                for (int before = -1; before < done.size() && done.size() < 64 && nodes.size() < cap && !lists.isEmpty(); ) {
                    before = done.size();
                    PublicLists.load(lists, true, task, seed, (source, list) -> {
                        done.add(source.id);
                        nodes.addAll(list.nodes);
                        return done.size() < 64 && nodes.size() < cap;
                    });
                    lists.removeIf(source -> done.contains(source.id));
                }
                found = OpenNodes.strangers(nodes.size() > cap ? nodes.subList(0, cap) : nodes);
                java.util.Set<String> names = new java.util.LinkedHashSet<>();
                for (OpenNodes.Node node : found.nodes) if (!OpenNodes.literal((String) node.options.get("server"))) names.add((String) node.options.get("server"));
                found = Reserve.pinned(found, task.addresses(names));
            } catch (Exception unavailable) { /* what has come is enough */ }
            // Probing the collected servers would contact them outside the active tunnel.
            OpenNodes list = !allowGeneral && Look.Download.avoidDirect(context) ? OpenNodes.EMPTY : AwayStore.left(context, found);
            MAIN.post(() -> {
                if (turn != mine) return;
                download = null;
                if (list.nodes.isEmpty()) {
                    boolean wasManual = manual;
                    stop();
                    if (wasManual) {
                        outcome = "closed_prepare_empty";
                        notifyChanged();
                    }
                } else test(context, network, list, mine);
            });
        });
    }

    private static void test(Context context, Network network, OpenNodes list, Object mine) {
        OpenNodes.Report[] last = {null};
        testing = true;
        done = 0;
        total = list.nodes.size();
        notifyChanged();
        test = new CoreSession(context, list, null, network, SystemClock.elapsedRealtime() + TEST_MS, report -> {
            last[0] = report;
            if (turn == mine && report != null && report.delays.size() != done) {
                done = report.delays.size();
                notifyChanged();
            }
        }, null, result -> {
            if (turn != mine) return;
            boolean wasManual = manual;
            stop();
            if (last[0] == null) {
                if (wasManual) {
                    outcome = "closed_prepare_none";
                    notifyChanged();
                }
                return;
            }
            // Also when all of them are silent: another test within the day would only cost data and battery.
            memory(context).edit().putLong("collected", System.currentTimeMillis() / 1000).apply();
            if (result != Pool.Check.PASSED) {
                if (wasManual) {
                    outcome = "closed_prepare_none";
                    notifyChanged();
                }
                return;
            }
            List<Map.Entry<Integer, Integer>> rows = new ArrayList<>(last[0].delays.entrySet());
            rows.removeIf(row -> row.getValue() <= 0 || row.getKey() < 0 || row.getKey() >= list.nodes.size());
            rows.sort(Map.Entry.comparingByValue());
            List<OpenNodes.Node> alive = new ArrayList<>();
            for (Map.Entry<Integer, Integer> row : rows) {
                alive.add(list.nodes.get(row.getKey()));
                Known.measured(list.nodes.get(row.getKey()).key, row.getValue());
            }
            if (alive.isEmpty() && wasManual) {
                outcome = "closed_prepare_none";
                notifyChanged();
            }
            later(() -> {
                try {
                    Approved open = approved(context);
                    change(context, old -> old.fill(alive, open::covers, System.currentTimeMillis() / 1000));
                } catch (IOException | RuntimeException broken) { /* the old one stays */ }
            });
        });
        later(test);
    }
}
