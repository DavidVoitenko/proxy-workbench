// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.app.Activity;
import android.app.Application;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.ConnectivityManager;
import android.net.Network;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import java.io.IOException;
import java.io.InputStream;
import java.lang.ref.WeakReference;
import java.security.MessageDigest;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import org.proxyworkbench.vpn.AutoWay.Way;

/** The process owns the search. Only the current window can save a choice or ask for VPN permission. */
final class AutoRun implements AutoWay.Phone, Application.ActivityLifecycleCallbacks {
    private static final AutoRun RUN = new AutoRun();
    private final Handler main = new Handler(Looper.getMainLooper());
    private final Runnable pulse = this::update;
    private WeakReference<MainActivity> window = new WeakReference<>(null);
    private Application context;
    private AutoWay search = new AutoWay(this);
    private OpenStore saved;
    private Way applied, pendingWay;
    private OpenNodes pending, candidates;
    private volatile Look.Download downloading;
    private CoreSession checking;
    private int done, total;
    private boolean refreshing, ownsSession, stopOnGrant;
    private long paused, waited;
    private OpenNodes origin;       // the choice before a search that has found nothing yet
    private final Set<String> tried = new HashSet<>(); // strangers' servers of this search, so that a dead one is not taken again
    private long collected;         // when the candidates came
    // The network that has been asked whether only approved sites open in it.
    private static final long JUDGED_MS = 30 * 60_000L;
    private Look looking;
    private Network judged;
    private long judgedAt;
    private boolean closed;

    private AutoRun() { }

    private static SharedPreferences prefs(Context context) {
        return context.getSharedPreferences("screen", Context.MODE_PRIVATE);
    }

    static boolean strangers(Context context) { return prefs(context).getBoolean("strangers", false); }

    static void strangers(Context context, boolean allowed) {
        prefs(context).edit().putBoolean("strangers", allowed).apply();
        if (!allowed) ReserveKeeper.stop();
        if (!allowed && RUN.active()) {
            RUN.cancelDownload();
            RUN.candidates = null;
            RUN.search.refused();
            RUN.refresh();
        }
    }

    static AutoWay view() { return RUN.search; }
    static int done() { return RUN.done; }
    static int total() { return RUN.total; }

    static void start(MainActivity app, boolean strangers) {
        if (app.starting() || TunnelService.active >= 0 && !TunnelService.openSession() || !app.readable()) return;
        RUN.begin(app, strangers);
    }

    private void prepare(Application owner, OpenStore store) {
        if (context == null) {
            context = owner;
            context.registerActivityLifecycleCallbacks(this);
        }
        ReserveKeeper.stop();
        clearWork();
        tried.clear();
        Way last = null;
        try { last = Way.valueOf(prefs(context).getString("last_way", "")); }
        catch (IllegalArgumentException unknown) { /* first search */ }
        search = new AutoWay(this, last);
        saved = store;
        origin = null;
        ownsSession = TunnelService.openSession();
        stopOnGrant = false;
        paused = waited = 0;
    }

    private void begin(MainActivity app, boolean allowed) {
        window = new WeakReference<>(app);
        prepare(app.getApplication(), app.store);
        strangers(context, allowed);
        origin = saved.state;
        remember("search");
        if (Look.link(context) == null) search.finish("no_network");
        else search.start();
        refresh();
    }

    /**
     * Android has started the saved choice without the window: after it had ended the app, as an always-on VPN, or by the
     * button of a notice. A search or a watch of that time goes on, or nobody would look for another way later.
     */
    static void resume(Application owner, OpenStore store) {
        String mode = prefs(owner).getString("auto", null);
        if (mode == null || RUN.active()) return; // a search in this process takes the session over in update()
        RUN.prepare(owner, store);
        if (!RUN.ownsSession) return;
        if (mode.equals("search")) RUN.search.resume();
        else {
            RUN.applied = AutoWay.of(store.state);
            RUN.search.watch(RUN.applied);
        }
        RUN.refresh();
    }

    private void remember(String mode) {
        if (mode == null) prefs(context).edit().remove("auto").apply();
        else prefs(context).edit().putString("auto", mode).apply();
    }

    static void cancel(MainActivity app) {
        RUN.window = new WeakReference<>(app);
        RUN.search.cancel();
        RUN.refresh();
    }

    /** Called with every message of the service and from MainActivity.refresh(). Never switch the core inside its own status callback. */
    static void changed() {
        MainActivity app = RUN.activity();
        if (app != null && !RUN.active()) ReserveKeeper.consider(app);
        if (!RUN.refreshing && (RUN.active() || RUN.stopOnGrant)) {
            RUN.main.removeCallbacks(RUN.pulse);
            RUN.main.post(RUN.pulse);
        }
    }

    private boolean active() { return search.running() || search.chosen() != null; }

    private MainActivity activity() {
        MainActivity app = window.get();
        return app == null || app.isDestroyed() || app.isFinishing() ? null : app;
    }

    @Override public void onActivityStarted(Activity activity) {
        if (activity instanceof MainActivity) {
            window = new WeakReference<>((MainActivity) activity);
            changed();
        }
    }
    @Override public void onActivityDestroyed(Activity activity) {
        if (window.get() == activity) window.clear();
    }
    @Override public void onActivityCreated(Activity activity, Bundle state) { }
    @Override public void onActivityResumed(Activity activity) { }
    @Override public void onActivityPaused(Activity activity) { }
    @Override public void onActivityStopped(Activity activity) { }
    @Override public void onActivitySaveInstanceState(Activity activity, Bundle state) { }

    @Override public boolean ownKeys() { return AutoWay.hasOwn(saved.state); }
    @Override public boolean strangersAllowed() { return strangers(context); }
    @Override public boolean limited() { return limited(context); }
    @Override public boolean everything() { return saved.state.everything; }
    @Override public boolean reserve() { return !ReserveKeeper.empty(context); }
    @Override public boolean freshKeys() { return prefs(context).getInt("tired_keys", 0) != ownKeysHash(); }
    @Override public Way session() {
        return ownsSession && TunnelService.openSession() && saved != null ? AutoWay.of(saved.state) : null;
    }

    private int ownKeysHash() {
        Set<String> keys = new HashSet<>();
        for (OpenNodes.Node node : saved.state.nodes) if (!saved.state.strangers.contains(node.key)) keys.add(node.key);
        return keys.hashCode();
    }

    static boolean limited(Context context) {
        return WhyScreen.limited() || RUN.closed && RUN.judged != null && SystemClock.elapsedRealtime() - RUN.judgedAt < JUDGED_MS
            && RUN.judged.equals(context.getSystemService(ConnectivityManager.class).getActiveNetwork());
    }

    /**
     * Asks beside a way that may take long whether only approved sites open here. Only somebody with a reserve gains
     * anything from the answer: then it comes next, instead of downloads that cannot succeed.
     */
    private void judge() {
        Network network = context.getSystemService(ConnectivityManager.class).getActiveNetwork();
        if (looking != null || network == null || !strangersAllowed() || !reserve() || limited()
            || network.equals(judged) && SystemClock.elapsedRealtime() - judgedAt < JUDGED_MS) return;
        looking = Look.allowed(context, new Look.Answer<SiteCheck.Allowed>() {
            @Override public void done(SiteCheck.Allowed result) {
                looking = null;
                judged = network;
                judgedAt = SystemClock.elapsedRealtime();
                closed = Boolean.TRUE.equals(result.active);
                changed();
            }
            @Override public void failed(String code) { looking = null; }
        });
    }
    @Override public long now() { return (paused == 0 ? SystemClock.elapsedRealtime() : paused) - waited; }

    // An Android permission window can outlast the entire search. It is not a network test.
    private boolean asking(MainActivity app) {
        return app != null && app.starting() && !TunnelService.starting();
    }

    private void update() {
        MainActivity app = activity();
        if (asking(app)) {
            if (paused == 0) paused = SystemClock.elapsedRealtime();
            schedule();
            return;
        }
        if (paused != 0) {
            waited += SystemClock.elapsedRealtime() - paused;
            paused = 0;
        }
        if (stopOnGrant) {
            stopOnGrant = false;
            disconnect();
            return;
        }
        if (!active()) return;
        // Android may start the always-on VPN while the search has no session yet. It is the same choice, so both go on together.
        if (search.running() && TunnelService.openSession()) ownsSession = true;
        Way before = search.current(), chosen = search.chosen();
        if (app != null && (app.store == null || !MessageDigest.isEqual(saved.identity(), app.store.identity()))) {
            // A manual change owns the session now.
            ownsSession = false;
            search.cancel();
        } else if (ownsSession && !TunnelService.openSession()) {
            ownsSession = false;
            if (TunnelService.health.state == Health.State.STOPPED || app != null && !app.failure.isEmpty())
                search.finish("stopped");
            else search.cancel(); // Disconnect from the notification must not start another VPN.
        } else {
            if (TunnelService.active >= 0 && (applied != null || TunnelService.health.state == Health.State.NO_NETWORK))
                search.health(TunnelService.health);
            else if (search.running() && TunnelService.active < 0 && Look.link(context) == null)
                search.finish("no_network");
            search.tick();
            if (pending != null && pendingWay == search.current()) apply(pending);
        }
        if (chosen != search.chosen() && search.chosen() != null) {
            if (AutoWay.strange(search.chosen()) && saved != null && saved.state.picked != null) ReserveKeeper.worked(context, saved.state.picked);
            SharedPreferences.Editor edit = prefs(context).edit().putString("last_way", search.chosen().name()).putString("auto", "watch");
            if (search.mark(Way.OWN) == AutoWay.Mark.FAILED) edit.putInt("tired_keys", ownKeysHash());
            edit.apply();
            origin = null;
            cancelDownload(); // the candidates stay for the day when this server stops
            done = total = 0;
        }
        if (before != search.current() || chosen != search.chosen()) refresh();
        else schedule();
    }

    /** A way that works needs no clock: the service tells every change of its state. */
    private void schedule() {
        long due = stopOnGrant ? 250 : search.due();
        main.removeCallbacks(pulse);
        if (due >= 0) main.postDelayed(pulse, due);
    }

    private void refresh() {
        schedule();
        refreshing = true;
        try { if (TunnelService.changed != null) TunnelService.changed.run(); }
        finally { refreshing = false; }
    }

    private void cancelDownload() {
        if (downloading != null) downloading.cancel();
        downloading = null;
    }

    private void cancelCheck() {
        if (checking != null) checking.cancel();
        checking = null;
        done = total = 0;
    }

    private void clearWork() {
        cancelDownload();
        cancelCheck();
        if (looking != null) looking.cancel();
        looking = null;
        pending = candidates = null;
        applied = null;
    }

    @Override public void rest() {
        cancelDownload();
        cancelCheck();
        pending = null;
        applied = search.chosen();
    }

    /** Whatever starts later by itself, such as an always-on VPN, must not use the last attempt of a search in vain. */
    private void restore() {
        if (origin == null || saved == null || saved.state.mode == origin.mode && Objects.equals(saved.state.picked, origin.picked)) return;
        MainActivity app = activity();
        try {
            OpenStore back = OpenStore.save(context, saved, saved.state.choose(origin.mode, origin.picked));
            if (app != null && app.store != null) app.store = back;
        } catch (Exception changed) { /* the person has made another choice */ }
    }

    @Override public void stop() {
        clearWork();
        restore();
        origin = null;
        remember(null);
        stopOnGrant = ownsSession && asking(activity());
        if (ownsSession && !stopOnGrant) disconnect();
        ownsSession = false;
        saved = null;
    }

    private void disconnect() {
        if (!TunnelService.openSession()) return;
        MainActivity app = activity();
        if (app != null) app.disconnect();
        else context.startService(new Intent(context, TunnelService.class).setAction(TunnelService.STOP));
    }

    @Override public void use(Way way) {
        cancelCheck();
        pending = null;
        applied = null;
        OpenNodes state = saved.state;
        if (way == Way.WITHOUT_SERVER) {
            judge();
            apply(state.choose(OpenNodes.Mode.ALONE, null));
        } else if (way == Way.OWN && state.mode == OpenNodes.Mode.PICKED && !state.strangers.contains(state.picked)
            && !brief(state.picked).equals(prefs(context).getString("auto_pick", null))) apply(state); // "use only this key"
        else if (way == Way.OWN && state.strangers.isEmpty()) apply(state.choose(OpenNodes.Mode.AUTO, null));
        else if (way == Way.PUBLIC) check(untried(candidates));
        else if (way == Way.RESERVE) {
            AutoWay run = search;
            new Thread(() -> {
                OpenNodes reserve = ReserveKeeper.load(context).list;
                main.post(() -> { if (run == search && run.current() == Way.RESERVE) check(untried(reserve)); });
            }, "reserve").start();
        } else {
            // AUTO would let the core try strangers too. Find a live personal key and pin just that one.
            AutoWay run = search;
            new Thread(() -> {
                OpenNodes own = AutoWay.candidates(state, false);
                main.post(() -> {
                    if (run == search && run.current() == Way.OWN) check(own);
                });
            }, "own-keys").start();
        }
    }

    private OpenNodes untried(OpenNodes list) {
        OpenNodes rest = list;
        for (String key : tried) rest = rest.remove(key);
        if (!rest.nodes.isEmpty() || list.nodes.isEmpty()) return rest;
        tried.clear(); // all of them had their turn, so the first one gets another
        return list;
    }

    /** Tells a key that a search has pinned from the one that the person wants alone. Not the key itself. */
    private static String brief(String key) { return key.substring(0, 16); }

    /** The found server in place of the previous one that a search had added, or the list would grow with every loss. */
    private OpenNodes pinned(OpenNodes list, int index) {
        String key = list.nodes.get(index).key, before = prefs(context).getString("auto_pick", null);
        OpenNodes state = saved.state;
        for (OpenNodes.Node node : saved.state.nodes)
            if (saved.state.strangers.contains(node.key) && !node.key.equals(key) && brief(node.key).equals(before)) state = state.remove(node.key);
        if (list.strangers.contains(key)) tried.add(key);
        prefs(context).edit().putString("auto_pick", brief(key)).apply();
        return AutoWay.pick(state, list, index);
    }

    private boolean save(OpenNodes choice) {
        try { saved = OpenStore.save(context, saved, choice); }
        catch (Exception failed) { return false; }
        TunnelService.update(saved.state);
        return true;
    }

    /** A running session takes the choice over also without the window. Only the first start needs it, for the permission. */
    private void apply(OpenNodes choice) {
        MainActivity app = activity();
        if (app == null ? !TunnelService.openSession() : app.starting()) {
            pending = choice;
            pendingWay = search.current();
            return;
        }
        pending = null;
        if (app != null && (app.store == null || !MessageDigest.isEqual(saved.identity(), app.store.identity()))
                || ownsSession && !TunnelService.openSession() || !ownsSession && app != null && !app.idle()) {
            ownsSession = false;
            search.cancel();
            return;
        }
        if (AutoWay.strange(search.current()) && !strangersAllowed()) {
            search.finish("consent_required");
            return;
        }
        if (app == null ? !save(choice) : !app.save(choice)) {
            search.finish("not_saved");
            return;
        }
        if (app != null) saved = app.store;
        if (ownsSession && !TunnelService.openSession()) { // update() has ended it rather than go on without a key
            ownsSession = false;
            search.finish("stopped");
            return;
        }
        applied = search.current();
        ownsSession = true;
        if (app == null) return;
        if (app.idle()) app.connect(); // save() already handed a running session the new choice
        if (asking(app)) paused = SystemClock.elapsedRealtime();
        else if (app.idle()) search.finish("stopped");
    }

    @Override public void collect() {
        cancelDownload();
        if (search.current() == Way.PUBLIC) {
            cancelCheck();
            pending = null;
            applied = null;
        }
        judge();
        if (candidates != null && SystemClock.elapsedRealtime() - collected < 60 * 60_000L && !tried.containsAll(candidates.strangers)) {
            AutoWay run = search; // the rest of the last list, without another download
            main.post(() -> {
                if (run != search || candidates == null) return;
                run.collected(candidates.nodes.size());
                refresh();
            });
            return;
        }
        candidates = null;
        OpenNodes state = saved.state;
        boolean restricted = limited();
        Look.Download task = downloading = new Look.Download(context, state, 8_000, null);
        new Thread(() -> {
            OpenNodes list = state;
            try {
                String region = Look.country(context).toLowerCase(Locale.ROOT);
                List<PublicLists.Source> sources;
                try (InputStream input = context.getAssets().open("public_sources.json")) {
                    String catalog = OpenLinks.text(Pool.readBytes(input, OpenNodes.MAX_BYTES));
                    sources = PublicLists.suited(PublicLists.read(catalog), region, restricted);
                }
                long until = SystemClock.elapsedRealtime() + 18_000;
                for (PublicLists.Source source : sources) {
                    if (downloading != task || SystemClock.elapsedRealtime() >= until || !strangersAllowed()) break;
                    try {
                        list = state.add(PublicLists.fetch(source, true, task));
                        if (list.strangers.size() > state.strangers.size()) break;
                    } catch (OpenNodes.Failure unavailable) { /* try another list */ }
                }
            } catch (IOException | RuntimeException unavailable) { /* saved public nodes may still work */ }
            if (downloading != task) return;
            OpenNodes found = AutoWay.candidates(list, true);
            main.post(() -> {
                if (downloading != task || !strangersAllowed()) return;
                downloading = null;
                candidates = found;
                collected = SystemClock.elapsedRealtime();
                search.collected(found.nodes.size());
                refresh();
            });
        }, "public-lists").start();
    }

    /** A probe only identifies a candidate. The session still has to open a page through it. */
    private void check(OpenNodes list) {
        ConnectivityManager networks = context.getSystemService(ConnectivityManager.class);
        Network network = networks.getActiveNetwork();
        if (!CoreSession.current(networks, network, false)) {
            search.finish("vpn".equals(Look.link(context)) ? "vpn_is_on" : "no_network");
            refresh();
            return;
        }
        if (list.nodes.isEmpty()) {
            search.fail("no_key");
            return;
        }
        Way way = search.current();
        boolean strangers = AutoWay.strange(way);
        if (strangers) total = list.nodes.size();
        checking = new CoreSession(context, list, null, network, SystemClock.elapsedRealtime() + 40_000, report -> {
            search.tick();
            if (search.current() != way) {
                refresh();
                return;
            }
            if (strangers) done = report.delays.size();
            int best = -1, delay = Integer.MAX_VALUE;
            for (Map.Entry<Integer, Integer> row : report.delays.entrySet()) {
                // The order of the reserve says more than a delay: approved addresses are its first ones.
                int rank = way == Way.RESERVE ? row.getKey() : row.getValue();
                if (row.getValue() > 0 && rank < delay) {
                    best = row.getKey();
                    delay = rank;
                }
            }
            if (best >= 0 && best < list.nodes.size()) {
                checking.cancel();
                checking = null;
                try { apply(pinned(list, best)); }
                catch (OpenNodes.Failure invalid) { search.fail(invalid.code); }
            }
            refresh();
        }, null, result -> {
            checking = null;
            search.fail("no_key");
            refresh();
        });
        new Thread(checking, "test-keys").start();
    }
}
