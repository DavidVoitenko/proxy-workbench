// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.content.Context;
import android.content.SharedPreferences;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import java.io.IOException;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.Collection;
import java.util.List;
import java.util.Map;
import java.util.function.UnaryOperator;

/**
 * Keeps the reserve of this phone fresh while downloads still work: after the consent to strangers' servers, once
 * a day on a network without a data limit, and only while the app is on the screen or its VPN runs. There is no
 * alarm and no job of its own. A failure is not an event, because the old reserve is still there.
 */
final class ReserveKeeper {
    private static final long PAUSE_MS = 60 * 60_000L, TEST_MS = 3 * 60_000L;
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    private static final Object FILE = new Object();
    // On the main thread.
    private static long next;
    private static Object turn;             // of the collection that runs
    private static Look.Download download;
    private static CoreSession test;

    private ReserveKeeper() { }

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
        }
    }

    private static void later(Runnable work) { new Thread(work, "reserve").start(); }

    static String asset(Context context, String name) throws IOException {
        try (InputStream input = context.getAssets().open(name)) {
            return OpenLinks.text(Pool.readBytes(input, OpenNodes.MAX_BYTES));
        }
    }

    private static Approved approved(Context context) throws IOException { return new Approved(asset(context, Approved.FILE)); }

    /** Servers of strangers that the person has just taken, from the codes of a computer, a .pwopen file or a list. */
    static void added(Context context, OpenNodes before, OpenNodes after) {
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

    static void worked(Context context, String key) { later(() -> change(context, old -> old.mark(key))); }

    /** "Delete all keys" leaves nothing behind. */
    static void cleared(Context context) { memory(context).edit().clear().apply(); }

    /** Called often on the main thread, for example with every message of the core. */
    static void consider(Context context) {
        long now = SystemClock.elapsedRealtime();
        if (now < next || turn != null) return;
        next = now + 60_000;
        SharedPreferences memory = memory(context);
        if (!AutoRun.strangers(context) || AutoRun.view().running() || AutoRun.limited(context)
            || !Reserve.due(memory.getInt("count", 0), memory.getLong("at", 0), System.currentTimeMillis() / 1000)) return;
        ConnectivityManager networks = context.getSystemService(ConnectivityManager.class);
        Network network = networks.getActiveNetwork();
        NetworkCapabilities caps = networks.getNetworkCapabilities(network);
        if (!CoreSession.current(networks, network, false) || !caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_METERED)) return;
        next = now + PAUSE_MS;
        collect(context.getApplicationContext(), network);
    }

    /** A search needs the network for itself, and the consent may be withdrawn. */
    static void stop() {
        turn = null;
        if (download != null) download.cancel();
        if (test != null) test.cancel();
        download = null;
        test = null;
    }

    private static void collect(Context context, Network network) {
        Object mine = turn = new Object();
        later(() -> {
            OpenNodes found = OpenNodes.EMPTY;
            try {
                Look.Download task = new Look.Download(context, OpenStore.load(context).state, 60_000, null);
                MAIN.post(() -> { if (turn == mine) download = task; else task.cancel(); });
                List<PublicLists.Source> all = PublicLists.read(asset(context, "public_sources.json"));
                for (PublicLists.Source source : Reserve.sources(all, Look.country(context).toLowerCase(java.util.Locale.ROOT))) {
                    try { found = found.add(PublicLists.fetch(source, true, task)); }
                    catch (OpenNodes.Failure unavailable) { OpenNodes.Failure.passOn(unavailable); }
                }
                java.util.Set<String> names = new java.util.LinkedHashSet<>();
                for (OpenNodes.Node node : found.nodes) if (!OpenNodes.literal((String) node.options.get("server"))) names.add((String) node.options.get("server"));
                found = Reserve.pinned(found, task.addresses(names));
            } catch (Exception unavailable) { /* what has come is enough */ }
            OpenNodes list = found;
            MAIN.post(() -> {
                if (turn != mine) return;
                download = null;
                if (list.nodes.isEmpty()) turn = null;
                else test(context, network, list, mine);
            });
        });
    }

    private static void test(Context context, Network network, OpenNodes list, Object mine) {
        OpenNodes.Report[] last = {null};
        test = new CoreSession(context, list, null, network, SystemClock.elapsedRealtime() + TEST_MS, report -> last[0] = report, null, result -> {
            if (turn != mine) return;
            stop();
            if (last[0] == null || result != Pool.Check.PASSED) return;
            List<Map.Entry<Integer, Integer>> rows = new ArrayList<>(last[0].delays.entrySet());
            rows.removeIf(row -> row.getValue() <= 0 || row.getKey() < 0 || row.getKey() >= list.nodes.size());
            rows.sort(Map.Entry.comparingByValue());
            List<OpenNodes.Node> alive = new ArrayList<>();
            for (Map.Entry<Integer, Integer> row : rows) {
                alive.add(list.nodes.get(row.getKey()));
                Known.measured(list.nodes.get(row.getKey()).key, row.getValue());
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
