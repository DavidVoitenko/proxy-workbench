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
import java.util.List;
import java.util.Locale;
import java.util.Map;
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

    private AutoRun() { }

    private static SharedPreferences prefs(Context context) {
        return context.getSharedPreferences("screen", Context.MODE_PRIVATE);
    }

    static boolean strangers(Context context) { return prefs(context).getBoolean("strangers", false); }

    static void strangers(Context context, boolean allowed) {
        prefs(context).edit().putBoolean("strangers", allowed).apply();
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

    private void begin(MainActivity app, boolean allowed) {
        if (context == null) {
            context = app.getApplication();
            context.registerActivityLifecycleCallbacks(this);
        }
        window = new WeakReference<>(app);
        clearWork();
        Way last = null;
        try { last = Way.valueOf(prefs(context).getString("last_way", "")); }
        catch (IllegalArgumentException unknown) { /* first search */ }
        search = new AutoWay(this, last);
        strangers(context, allowed);
        saved = app.store;
        ownsSession = TunnelService.openSession();
        stopOnGrant = false;
        paused = waited = 0;
        if (Look.link(context) == null) search.finish("no_network");
        else search.start();
        refresh();
    }

    static void cancel(MainActivity app) {
        RUN.window = new WeakReference<>(app);
        RUN.search.cancel();
        RUN.refresh();
    }

    /** Called from MainActivity.refresh(). Never switch the core inside its own status callback. */
    static void changed() {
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
    @Override public boolean limited() { return WhyScreen.limited(); }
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
            if (pending != null && pendingWay == search.current() && app != null && !app.starting()) apply(pending);
        }
        if (chosen != search.chosen() && search.chosen() != null) {
            prefs(context).edit().putString("last_way", search.chosen().name()).apply();
            cancelDownload();
            candidates = null;
            done = total = 0;
        }
        if (before != search.current() || chosen != search.chosen()) refresh();
        else schedule();
    }

    private void schedule() {
        if (!active() && !stopOnGrant) main.removeCallbacks(pulse);
        else if (!main.hasCallbacks(pulse)) main.postDelayed(pulse, search.chosen() == null ? 250 : 1000);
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
        pending = candidates = null;
        applied = null;
    }

    @Override public void stop() {
        clearWork();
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
        if (way == Way.WITHOUT_SERVER) apply(state.choose(OpenNodes.Mode.ALONE, null));
        else if (way == Way.OWN && state.strangers.isEmpty()) apply(state.choose(OpenNodes.Mode.AUTO, null));
        else if (way == Way.PUBLIC) check(candidates);
        else {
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

    private void apply(OpenNodes choice) {
        MainActivity app = activity();
        if (app == null || app.starting()) {
            pending = choice;
            pendingWay = search.current();
            return;
        }
        pending = null;
        if (app.store == null || !MessageDigest.isEqual(saved.identity(), app.store.identity())
                || ownsSession && !TunnelService.openSession() || !ownsSession && !app.idle()) {
            ownsSession = false;
            search.cancel();
            return;
        }
        if (search.current() == Way.PUBLIC && !strangersAllowed()) {
            search.finish("consent_required");
            return;
        }
        if (!app.save(choice)) {
            search.finish("not_saved");
            return;
        }
        saved = app.store;
        applied = search.current();
        ownsSession = true;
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
        Way way = search.current();
        boolean strangers = way == Way.PUBLIC;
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
                if (row.getValue() > 0 && row.getValue() < delay) {
                    best = row.getKey();
                    delay = row.getValue();
                }
            }
            if (best >= 0 && best < list.nodes.size()) {
                checking.cancel();
                checking = null;
                try { apply(AutoWay.pick(saved.state, list, best)); }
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
