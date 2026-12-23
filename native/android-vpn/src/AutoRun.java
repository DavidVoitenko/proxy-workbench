// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.app.Activity;
import android.app.Application;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;
import java.lang.ref.WeakReference;
import java.security.MessageDigest;
import java.util.HashSet;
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
    private boolean hungry;         // every server that is here has been tested, and the search waits for the lists on their way
    private boolean furthest;       // no list is left that could bring others
    private Queue.Sight sight = Queue.Sight.NOTHING; // what this network was seen to close
    private CoreSession checking;
    private int done, total;
    private boolean refreshing, ownsSession, stopOnGrant;
    private long paused, waited;
    private OpenNodes origin;       // the choice before a search that has found nothing yet
    private final Set<String> tried = new HashSet<>(); // strangers' servers of this search, so that a dead one is not taken again
    private final Set<String> worn = new HashSet<>(); // halves of pairs that the person did not want to keep
    private final Set<String> silent = new HashSet<>(); // and those that have not answered in a test of this round
    private String previous, previousPick, missed; // the country and the pin before a move, and the country of a move in vain
    private boolean wished, kept;   // the person has asked for this search, and it has left the pair of servers as it was
    private final Progress progress = new Progress();
    private static final long EXIT_MS = 6_000, PROOF_MS = 8_000; // so long a chosen country and a hidden address wait for the proof
    private boolean hid;            // sites see a server, or did until it was lost
    private String hider;           // key of the server that was proven to hide the address
    private boolean denied;         // the server in use now works and leads elsewhere, or shows the address
    private final Set<String> bare = new HashSet<>(); // servers of this search through which sites see the phone itself
    // The network that has been asked whether only approved sites open in it.
    private static final long JUDGED_MS = 30 * 60_000L, FRESH_MS = 60_000; // for ReserveKeeper, and for a search
    private static final long CUT_MS = 10_000; // for a server with whole connections, when only others have answered
    private static final int WAVE = 256; // servers of one test. More would only wait in it
    // While a detour around such limits carries the traffic: looks whether they have ended, the second one that has to
    // agree, the pause after a return in vain, and how long the screen may be off before nobody looks any more.
    private static final long PEEK_MS = 120_000, TWICE_MS = 15_000, NO_RETURN_MS = 900_000, ASLEEP_MS = 600_000;
    private final Runnable peek = this::peek;
    private long awake;             // when the screen was last seen on
    private boolean agreed;         // the last look has said that the limits are over
    private Way originWay;          // the way of `origin`
    private Health present;         // of the connection that goes on while a better way is tried, for the pages
    private Exit presentExit;
    private Look looking;
    private Network judged;
    private Network signIn;         // whose own page the person has been told about. The next press searches in it anyway
    private ConnectivityManager.NetworkCallback watcher; // after a search in vain
    private boolean visible, chance; // a page of the app is open, and the network has changed since the failure
    private long judgedAt;
    private boolean closed;

    private AutoRun() { }

    private static SharedPreferences prefs(Context context) {
        return context.getSharedPreferences("screen", Context.MODE_PRIVATE);
    }

    static boolean asked(Context context) { return prefs(context).contains("strangers"); }

    static boolean strangers(Context context) { return prefs(context).getBoolean("strangers", false); }

    static void strangers(Context context, boolean allowed) {
        prefs(context).edit().putBoolean("strangers", allowed).apply();
        if (!allowed) {
            ReserveKeeper.stop();
            Known.stop();
        }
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
    static Progress progress() { return RUN.progress; }

    /** The detour that still carries the traffic, or null. Trying a better way is not the business of the person. */
    static Health present() { return RUN.search.quiet() ? RUN.present : null; }
    static Exit presentExit() { return RUN.presentExit == TunnelService.exit ? RUN.presentExit : null; }

    // ---- The country ----

    /** Two letters, or null for the fastest server of all. */
    static String country(Context context) { return prefs(context).getString("country", null); }

    /** A country that was chosen in vain while the connection before goes on. The choice is the previous one again. */
    static String missed() { return RUN.missed; }

    /** Another pair of servers was looked for in vain, and the one before goes on. */
    static boolean kept() { return RUN.kept; }

    /** Remembered. What runs moves there at once, otherwise the next search uses it. */
    static void choose(MainActivity app, String code) {
        if (RUN.active()) RUN.adopt(app);
        if (RUN.search.moving()) RUN.back(); // the last country had no time to answer
        String before = country(app);
        SharedPreferences.Editor edit = prefs(app).edit().putString("country", code);
        // "Only this server" was said before, and the country is said now.
        OpenNodes state = app.state();
        if (state.mode == OpenNodes.Mode.PICKED && !state.strangers.contains(state.picked)) edit.putString("auto_pick", brief(state.picked));
        edit.apply();
        RUN.missed = null;
        if (RUN.search.running() || TunnelService.openSession()) RUN.begin(app, strangers(app), before);
        else RUN.refresh();
    }

    /** The person wants just one own server, which says more than a country. choose() ends that. */
    static boolean pinnedByHand(Context context, OpenNodes state) {
        return state.mode == OpenNodes.Mode.PICKED && !state.strangers.contains(state.picked)
            && !brief(state.picked).equals(prefs(context).getString("auto_pick", null));
    }

    static String wanted(Context context, OpenNodes state) { return pinnedByHand(context, state) ? null : country(context); }

    /** The servers of the chosen country, or all of them without a choice. */
    private OpenNodes there(OpenNodes list) {
        String wanted = Shield.doubled(context) ? null : wanted(context, saved.state); // a pair has a first server elsewhere
        return wanted == null && bare.isEmpty() ? list
            : list.only(node -> !bare.contains(node.key) && (wanted == null || wanted.equals(Known.place(context, node))));
    }

    /** Two other servers in the place of the pair in use, which goes on until they have opened a page. */
    static void otherPair(MainActivity app) {
        for (OpenNodes.Node node : app.state().nodes) if (Pairs.pair(node) && node.key.equals(TunnelService.lastKey())) {
            RUN.worn.add(node.key); // even two personal servers are not a replacement for themselves
            for (OpenNodes.Node half : Pairs.halves(node)) if (app.state().strangers.contains(half.key) || app.state().nodes.stream().noneMatch(own -> own.key.equals(half.key))) RUN.worn.add(half.key);
        }
        start(app, strangers(app));
    }

    static void start(MainActivity app, boolean strangers) {
        RUN.begin(app, strangers, country(app));
    }

    private void prepare(Application owner, OpenStore store) {
        if (context == null) {
            context = owner;
            context.registerActivityLifecycleCallbacks(this);
        }
        ReserveKeeper.stop();
        Known.stop();
        clearWork();
        tried.clear();
        silent.clear();
        bare.clear();
        denied = false;
        hider = null;
        Way last = null;
        try { last = Way.valueOf(prefs(context).getString("last_way", "")); }
        catch (IllegalArgumentException unknown) { /* first search */ }
        search = new AutoWay(this, last);
        saved = store;
        origin = null;
        missed = null;
        wished = kept = false;
        hungry = furthest = false;
        sight = Queue.Sight.NOTHING;
        unwatch();
        progress.begin();
        ownsSession = TunnelService.openSession();
        stopOnGrant = false;
        paused = waited = 0;
    }

    private void begin(MainActivity app, boolean allowed, String before) {
        if (app.starting() || TunnelService.active >= 0 && !TunnelService.openSession() || !app.readable()) return;
        window = new WeakReference<>(app);
        visible = true; // somebody has pressed a button of it
        Network here = app.getSystemService(ConnectivityManager.class).getActiveNetwork();
        Way now = search.chosen();
        boolean unwatched = !active();
        prepare(app.getApplication(), app.store);
        originWay = now;
        wished = true;
        // Android or a page has started this session, and it may be lost already. Its traffic is closed then, and stays so.
        if (ownsSession && unwatched) hid = saved.state.mode != OpenNodes.Mode.ALONE && saved.state.everything;
        strangers(context, allowed);
        origin = saved.state;
        previous = before;
        previousPick = prefs(context).getString("auto_pick", null);
        boolean good = ownsSession && TunnelService.health.good();
        if (good) hides(TunnelService.health);
        hid &= ownsSession; // without a session nothing was hidden, and the person looks at the page now
        shown(false);
        remember(good ? "watch" : "search"); // after a restart in between the connection that works goes on
        if (good) search.move();
        else if (ownsSession && (origin.hide || hid)) search.resume(); // another try in vain must not open the traffic
        else if (Look.link(context) == null) search.finish("no_network");
        else if (Look.portal(context) && !here.equals(signIn)) {
            signIn = here;
            search.finish("sign_in");
        } else search.start();
        refresh();
    }

    /**
     * Android has started the saved choice without the window: after it had ended the app, as an always-on VPN, or by the
     * button of a notice. A search or a watch of that time goes on, or nobody would look for another way later.
     */
    static void resume(Application owner, OpenStore store) {
        String mode = prefs(owner).getString("auto", null);
        if (RUN.active()) return; // a search in this process takes the session over in update()
        OpenNodes state = store.state;
        // The phone has gone on without a server by itself, and nobody has pressed anything since. The notification of that
        // moment is gone with the restart.
        if (state.mode == OpenNodes.Mode.ALONE && prefs(owner).getBoolean("shown", false)) TunnelService.visible(owner);
        String wanted = wanted(owner, state);
        boolean elsewhere = wanted != null && (state.index() < 0 || !wanted.equals(Known.place(owner, state.nodes.get(state.index()))))
            || Shield.doubled(owner) && !Pairs.chosen(state);
        boolean refused = !strangers(owner) && AutoWay.strange(AutoWay.of(state));
        if (mode == null && !elsewhere && !refused) return;
        RUN.prepare(owner, store);
        if (!RUN.ownsSession) return;
        RUN.hid = !"search".equals(mode) && state.mode != OpenNodes.Mode.ALONE && state.everything;
        if (refused || Shield.doubled(owner) && !Pairs.chosen(state)) {
            RUN.search.resume(); // never restore a forbidden choice after an unsuccessful search
        } else if (elsewhere) { // the choice came after the last connection
            RUN.origin = state;
            RUN.originWay = null;
            RUN.previous = null;
            RUN.previousPick = prefs(owner).getString("auto_pick", null);
            RUN.search.move();
        } else if (mode.equals("search")) RUN.search.resume();
        else {
            Way last = AutoWay.of(state);
            boolean reserve = last == Way.PUBLIC && "RESERVE".equals(prefs(owner).getString("last_way", null));
            RUN.applied = reserve ? Way.RESERVE : last;
            RUN.search.watch(RUN.applied);
            RUN.watchLimits(PEEK_MS);
        }
        RUN.refresh();
    }

    private void remember(String mode) {
        if (mode == null) prefs(context).edit().remove("auto").apply();
        else prefs(context).edit().putString("auto", mode).apply();
    }

    static void cancel(MainActivity app) {
        RUN.window = new WeakReference<>(app);
        if (RUN.active()) RUN.adopt(app);
        if (!RUN.search.giveUp()) RUN.search.cancel();
        RUN.missed = null;
        RUN.kept = false;
        RUN.refresh();
    }

    /** From the window, which may show a session that no search has started. */
    static void changed(MainActivity app) {
        RUN.window = new WeakReference<>(app);
        RUN.follow(app);
        changed();
    }

    /** "Check and connect", the button of a notice and an always-on VPN start a server directly. Once it works, it is watched like any other. */
    private void follow(MainActivity app) {
        if (active() || refreshing || stopOnGrant || app.store == null || app.starting() || app.state().mode == OpenNodes.Mode.ALONE
            || !TunnelService.openSession() || TunnelService.health.state != Health.State.CONNECTED) return;
        prepare(app.getApplication(), app.store);
        hid = false;
        hides(TunnelService.health);
        search.watch(AutoWay.of(saved.state));
        applied = search.chosen();
        remember("watch");
        watchLimits(PEEK_MS);
    }

    /** Called with every message of the service. Never switch the core inside its own status callback. */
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
            visible = true;
            changed();
            if (chance) main.post(this::again);
        }
    }
    @Override public void onActivityDestroyed(Activity activity) {
        if (window.get() == activity) window.clear();
    }
    @Override public void onActivityCreated(Activity activity, Bundle state) { }
    @Override public void onActivityResumed(Activity activity) { }
    @Override public void onActivityPaused(Activity activity) { }
    @Override public void onActivityStopped(Activity activity) { if (window.get() == activity) visible = false; }
    @Override public void onActivitySaveInstanceState(Activity activity, Bundle state) { }

    @Override public boolean ownKeys() {
        // Two servers in a row: one of the person and one of a stranger are looked for among the public ones.
        if (Shield.doubled(context)) return own().size() > 1;
        String wanted = wanted(context, saved.state);
        for (OpenNodes.Node node : saved.state.nodes)
            if (!saved.state.strangers.contains(node.key) && !bare.contains(node.key) && (wanted == null || wanted.equals(Known.place(context, node)))) return true;
        return false;
    }
    @Override public boolean country() { return wanted(context, saved.state) != null; }
    @Override public boolean strangersAllowed() { return strangers(context); }
    @Override public boolean limited() { return limited(context); }
    /** Without a server sites see this phone, and whoever wants two of them has agreed to one at most. Where nobody would learn that such a way has begun, it stays closed as well. */
    @Override public boolean hide() { return saved.state.hide || Shield.level(context) == Shield.Level.TWO || hid && TunnelService.changed == null && !TunnelService.tells(context); }
    @Override public boolean hides() { return hid; }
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

    @Override public void look() {
        silent.clear(); // a new round
        if (SystemClock.elapsedRealtime() - judgedAt >= FRESH_MS) closed = false; // the limits come and go within minutes
        judge();
    }

    /**
     * Asks beside a way that may take long whether only approved sites open here. Then the reserve comes next, instead of
     * downloads that cannot succeed, and without one the person hears the reason after some seconds.
     */
    private void judge() {
        Network network = context.getSystemService(ConnectivityManager.class).getActiveNetwork();
        if (looking != null || network == null || limited()
            || network.equals(judged) && SystemClock.elapsedRealtime() - judgedAt < FRESH_MS) return;
        ask(network, active -> changed());
    }

    private void ask(Network network, java.util.function.Consumer<Boolean> then) {
        looking = Look.allowed(context, new Look.Answer<SiteCheck.Allowed>() {
            @Override public void done(SiteCheck.Allowed result) {
                sight = new Queue.Sight(result.noDatagrams, sight.cuts);
                seen(network, result.active, then);
            }
            @Override public void failed(String code) { seen(null, null, then); }
        });
    }

    /** `active`: only approved sites open. Null when nobody can tell. */
    private void seen(Network network, Boolean active, java.util.function.Consumer<Boolean> then) {
        looking = null;
        if (network != null) {
            judged = network;
            judgedAt = SystemClock.elapsedRealtime();
            closed = Boolean.TRUE.equals(active);
        }
        then.accept(active);
    }

    // ---- The way back when the limits end ----

    private void watchLimits(long delay) {
        main.removeCallbacks(peek);
        agreed &= delay == TWICE_MS;
        if (search.detour() && !search.running()) main.postDelayed(peek, delay);
    }

    /** Only while a detour works. Its end is another matter: then the search looks at the network itself. */
    private void peek() {
        if (!search.detour() || search.running()) return;
        long now = SystemClock.elapsedRealtime();
        if (awake == 0 || context.getSystemService(PowerManager.class).isInteractive()) awake = now;
        Network network = context.getSystemService(ConnectivityManager.class).getActiveNetwork();
        if (looking != null || network == null || now - awake > ASLEEP_MS || !TunnelService.health.good()) watchLimits(PEEK_MS);
        else ask(network, this::peeked);
    }

    private void peeked(Boolean active) {
        if (!search.detour() || search.running()) return;
        boolean open = Boolean.FALSE.equals(active);
        if (!open || !agreed) {
            agreed = open;
            watchLimits(open ? TWICE_MS : PEEK_MS);
            return;
        }
        origin = saved.state;
        originWay = search.chosen();
        previous = country(context);
        previousPick = prefs(context).getString("auto_pick", null);
        wished = kept = false; // nobody waits for this one
        present = TunnelService.health;
        presentExit = TunnelService.exit;
        tried.clear();
        silent.clear();
        search.better();
        if (!search.running()) {
            origin = null;
            watchLimits(NO_RETURN_MS);
        }
        refresh();
    }

    /** Nothing of the better way may cost the present one. */
    private boolean returned() {
        Health health = TunnelService.health;
        boolean lost = applied == null ? !health.good() : !health.good() && !health.busy() && health.state != Health.State.OFF || search.share() >= 1;
        return lost && search.giveUp();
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
        adopt(app);
        // Android may start the always-on VPN while the search has no session yet. It is the same choice, so both go on together.
        if (search.running() && TunnelService.openSession()) ownsSession = true;
        Way before = search.current(), chosen = search.chosen();
        boolean quiet = search.quiet();
        if (app != null && (app.store == null || !MessageDigest.isEqual(saved.identity(), app.store.identity()))) {
            // A manual change owns the session now.
            ownsSession = false;
            search.cancel();
        } else if (ownsSession && !TunnelService.openSession()) {
            ownsSession = false;
            if (TunnelService.health.state == Health.State.STOPPED || app != null && !app.failure.isEmpty())
                search.finish("stopped");
            else search.cancel(); // Disconnect from the notification must not start another VPN.
        } else if (!quiet || !returned()) {
            if (applied == null && !denied && !quiet && !search.hopping() && search.recovering() && TunnelService.health.state == Health.State.CONNECTED) {
                cancelDownload();
                cancelCheck();
                search.returned();
                applied = search.chosen();
            } else if (TunnelService.active >= 0 && (applied != null || TunnelService.health.state == Health.State.NO_NETWORK)) {
                if (there(TunnelService.health)) search.health(TunnelService.health);
            }
            else if (search.running() && TunnelService.active < 0 && Look.link(context) == null)
                search.finish("no_network");
            search.tick();
            if (pending != null && pendingWay == search.current()) apply(pending);
        }
        if (chosen != search.chosen() && search.chosen() != null) {
            worn.clear();
            if (search.chosen() == Way.OWN && saved != null) settle(app);
            SharedPreferences.Editor edit = prefs(context).edit().putString("last_way", search.chosen().name()).putString("auto", "watch");
            if (search.mark(Way.OWN) == AutoWay.Mark.FAILED) edit.putInt("tired_keys", ownKeysHash());
            edit.apply();
            origin = null;
            cancelDownload(); // the candidates stay for the day when this server stops
            done = total = 0;
            watchLimits(quiet ? NO_RETURN_MS : PEEK_MS);
        }
        if (search.chosen() != null && TunnelService.health.good()) hides(TunnelService.health);
        if (search.running()) {
            OpenNodes state = saved.state;
            boolean many = applied == Way.OWN && state.mode == OpenNodes.Mode.AUTO; // the core itself looks for the best one
            progress.look(search, applied != null && !many, many ? TunnelService.tested() : done, many ? state.nodes.size() : total);
        }
        if (search.running() && !quiet || before != search.current() || chosen != search.chosen()) refresh(); // the ring moves
        else schedule();
    }

    /**
     * Whether a new connection leads to the chosen country. Its name can say so while sites see another one. Then the
     * next server gets its turn, and this one has shown where it is.
     */
    private boolean there(Health health) {
        String wanted = saved == null ? null : wanted(context, saved.state);
        if (wanted == null && !hid || !search.running() || health.state != Health.State.CONNECTED) return true;
        Exit exit = TunnelService.exit;
        long passed = SystemClock.elapsedRealtime() - health.since;
        if (wanted != null) {
            if (exit == null) return passed >= EXIT_MS && hidden(null, passed);
            if (exit.country != null && !exit.country.equals(wanted)) {
                denied = true;
                use(search.current());
                return false;
            }
        }
        return hidden(exit, passed);
    }

    /** A server in the place of one that hid the address has to hide it too. One at home does not while the phone is there. */
    private boolean hidden(Exit exit, long passed) {
        if (!hid || exit != null && Boolean.TRUE.equals(exit.hidden)) return true;
        boolean visible = exit != null && Boolean.FALSE.equals(exit.hidden);
        if (!visible && passed < PROOF_MS) return false;
        if (!visible && !search.quiet()) return true; // nobody can tell, and nothing else works
        if (saved.state.picked != null) bare.add(saved.state.picked);
        else for (OpenNodes.Node node : saved.state.nodes) if (node.name.equals(TunnelService.health.server)) bare.add(node.key);
        denied = true;
        if (!search.quiet() || !search.giveUp()) use(search.current());
        return false;
    }

    /** The proxy that works has shown its kind. The session keeps its list, so nothing starts again. */
    private void settle(MainActivity app) {
        String key = TunnelService.lastKey();
        OpenNodes less = key == null ? saved.state : saved.state.settled(key);
        if (less == saved.state) return;
        try {
            saved = OpenStore.save(context, saved, less);
            if (app != null) app.store = saved;
        } catch (Exception later) { /* both readings stay, and the core tests them again */ }
    }

    /** What sites see through the connection that works now. Only blocked sites on a server hide nothing. */
    private void hides(Health health) {
        Exit exit = TunnelService.exit;
        boolean now = health.state == Health.State.CONNECTED && saved.state.everything && (exit == null || !Boolean.FALSE.equals(exit.hidden));
        if (now && !hid) {
            shown(false);
            TunnelService.hidden(context);
        }
        // Among several own servers the core moves by itself. The same server has only come home together with the phone.
        String key = TunnelService.lastKey();
        if (hid && !now && saved.state.everything && health.state == Health.State.CONNECTED && hider != null && !hider.equals(key)) TunnelService.home(context);
        if (now && exit != null && Boolean.TRUE.equals(exit.hidden)) hider = key;
        hid = now;
    }

    /** A way that works needs no clock: the service tells every change of its state. */
    private void schedule() {
        if (search.failed()) awaitNetwork();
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

    // ---- After a search in vain ----

    private static final Set<String> NETWORK = new HashSet<>(java.util.Arrays.asList("no_network", "no_internet", "allowed_only", "no_key",
        "subscription_unreachable", "bypass_fails", "unclear", "country_silent", "sign_in", "no_pair"));

    /** Another network, or the end of a sign-in, is a new chance that needs no press. Only for a page that is open. */
    private void awaitNetwork() {
        if (watcher != null || context == null || !NETWORK.contains(search.reason())) return;
        ConnectivityManager networks = context.getSystemService(ConnectivityManager.class);
        Network before = networks.getActiveNetwork();
        boolean portal = Look.portal(context);
        ConnectivityManager.NetworkCallback mine = new ConnectivityManager.NetworkCallback() {
            @Override public void onCapabilitiesChanged(Network network, NetworkCapabilities caps) {
                boolean open = caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED) && !caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_CAPTIVE_PORTAL);
                if (caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN) || network.equals(before) && !(portal && open)) return;
                main.post(() -> {
                    if (watcher != this) return;
                    chance = true;
                    again();
                });
            }
        };
        try { networks.registerDefaultNetworkCallback(mine); }
        catch (RuntimeException full) { return; }
        watcher = mine;
    }

    private void unwatch() {
        chance = false;
        if (watcher == null) return;
        try { context.getSystemService(ConnectivityManager.class).unregisterNetworkCallback(watcher); }
        catch (IllegalArgumentException gone) { /* already over */ }
        watcher = null;
    }

    private void again() {
        MainActivity app = activity();
        if (!chance || !visible || app == null || !search.failed() || !app.idle() || app.starting()) return;
        unwatch();
        begin(app, strangers(app), country(app));
    }

    private void cancelDownload() {
        if (downloading != null) downloading.cancel();
        downloading = null;
        hungry = false;
    }

    private void cancelCheck() {
        if (checking != null) checking.cancel();
        checking = null;
        main.removeCallbacks(settleFor);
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
            OpenStore back = OpenStore.save(context, saved, origin); // a pin of the search has taken the place of the last one
            if (app != null && app.store != null) app.store = back;
            prefs(context).edit().putString("auto_pick", previousPick).apply();
        } catch (Exception changed) { /* the person has made another choice */ }
    }

    @Override public Way back() {
        MainActivity app = activity();
        if (!ownsSession || !TunnelService.openSession() || origin == null || asking(app)
            || origin.hide && origin.mode == OpenNodes.Mode.ALONE) return null;
        cancelDownload();
        cancelCheck();
        worn.clear();
        pending = null;
        denied = false;
        String wish = country(context);
        if (!saved.state.save().equals(origin.save())) {
            if (app == null ? !save(origin) : !app.save(origin)) return null;
            if (app != null) saved = app.store;
        }
        prefs(context).edit().putString("country", previous).putString("auto_pick", previousPick).apply();
        missed = Objects.equals(wish, previous) ? null : wish;
        kept = wished && Shield.doubled(context) && Pairs.chosen(saved.state);
        applied = originWay == null ? AutoWay.of(origin) : originWay;
        origin = null;
        remember("watch");
        return applied;
    }

    @Override public void stop() {
        clearWork();
        worn.clear();
        Shield.again(); // even a failed attempt must not lend its consent to an automatic retry
        restore();
        origin = null;
        hid = false;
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
        if (way == Way.WITHOUT_SERVER && hid) trial(state.choose(OpenNodes.Mode.ALONE, null));
        else if (way == Way.WITHOUT_SERVER) {
            judge();
            apply(state.choose(OpenNodes.Mode.ALONE, null));
        } else if (way == Way.OWN && !Shield.doubled(context) && pinnedByHand(context, state) && !bare.contains(state.picked)) apply(state);
        else if (way == Way.OWN && !Shield.doubled(context) && state.strangers.isEmpty() && bare.isEmpty() && country(context) == null && !search.quiet()) apply(Pairs.without(state).choose(OpenNodes.Mode.AUTO, null));
        else if (way == Way.PUBLIC) check(untried(there(candidates)), true);
        else if (way == Way.RESERVE) {
            AutoWay run = search;
            new Thread(() -> {
                OpenNodes reserve = ReserveKeeper.load(context).list;
                main.post(() -> { if (run == search && run.current() == Way.RESERVE) check(untried(there(reserve)), false); });
            }, "reserve").start();
        } else {
            // AUTO would let the core try strangers too. Find a live personal key and pin just that one.
            AutoWay run = search;
            new Thread(() -> {
                OpenNodes own = AutoWay.candidates(state, false);
                main.post(() -> {
                    if (run == search && run.current() == Way.OWN) check(there(own), false);
                });
            }, "own-keys").start();
        }
    }

    private OpenNodes untried(OpenNodes list) {
        OpenNodes answered = list.only(node -> !silent.contains(node.key)), rest = answered.only(node -> !tried.contains(node.key));
        if (!rest.nodes.isEmpty() || answered.nodes.isEmpty()) return rest;
        tried.clear(); // all of them had their turn, so the first one gets another
        return answered;
    }

    private boolean waits(OpenNodes.Node node) { return !tried.contains(node.key) && !silent.contains(node.key); }

    /** Tells a key that a search has pinned from the one that the person wants alone. Not the key itself. */
    private static String brief(String key) { return key.substring(0, 16); }

    /** The found server in place of the previous one that a search had added, or the list would grow with every loss. */
    private OpenNodes pinned(OpenNodes list, int index) {
        String key = list.nodes.get(index).key, before = prefs(context).getString("auto_pick", null);
        OpenNodes state = Pairs.without(saved.state);
        for (OpenNodes.Node node : state.nodes)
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

    /**
     * The person has changed something on a page, and the session has taken it over. That ends neither the search nor the
     * watch, or a server that is lost later would not be replaced. Only another server, or none, is a choice of its own,
     * and from now on it is the one to watch.
     */
    private void adopt(MainActivity app) { adopted(app); }

    /** The same, and whether it was another choice. */
    private boolean adopted(MainActivity app) {
        if (app == null || app.store == null || MessageDigest.isEqual(saved.identity(), app.store.identity())) return false;
        OpenNodes next = app.store.state;
        boolean same = next.mode == saved.state.mode && Objects.equals(next.picked, saved.state.picked);
        if (!same && !TunnelService.openSession()) return false; // update() ends the search
        saved = app.store;
        if (same) {
            // Whatever a search in vain puts back must not take the new settings away.
            try {
                if (origin != null) origin = origin.mode == OpenNodes.Mode.PICKED ? AutoWay.pick(next, origin, origin.index()) : next.choose(origin.mode, null);
            } catch (OpenNodes.Failure gone) { origin = next; }
            return false;
        }
        clearWork();
        origin = null;
        shown(false);
        TunnelService.hidden(context);
        hid = next.mode != OpenNodes.Mode.ALONE && next.everything;
        ownsSession = true;
        search.watch(AutoWay.of(next));
        applied = search.chosen();
        remember("watch");
        watchLimits(PEEK_MS);
        // One server alone, where two are wanted: the core has refused it already, so a pair is looked for at once.
        if (Shield.doubled(context) && !Pairs.chosen(next)) {
            applied = null;
            search.resume();
        }
        return true;
    }

    /** Remembers that sites see the phone after a change that nobody has asked for, also for the next start of the phone. */
    private void shown(boolean silently) { prefs(context).edit().putBoolean("shown", silently).apply(); }

    /** A running session takes the choice over also without the window. Only the first start needs it, for the permission. */
    private void apply(OpenNodes choice) {
        MainActivity app = activity();
        if (adopted(app) || !search.running()) return; // the person has chosen meanwhile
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
        denied = false;
        if (hid && choice.mode == OpenNodes.Mode.ALONE) {
            hid = false;
            shown(true);
            TunnelService.visible(context);
        }
        if (app == null) return;
        if (app.idle()) app.connect(); // save() already handed a running session the new choice
        if (asking(app)) paused = SystemClock.elapsedRealtime();
        else if (app.idle()) search.finish("stopped");
    }

    /**
     * What is here is tested at once, while fresh lists are on their way: the last list, the servers that came with the app
     * and those of an earlier search. The person waits for a download only when all of them are silent.
     */
    @Override public void collect() {
        cancelDownload();
        if (search.current() == Way.PUBLIC) {
            cancelCheck();
            pending = null;
            applied = null;
        }
        judge();
        candidates = null;
        furthest = false;
        Known.stop(); // its download asks for the same lists
        OpenNodes state = saved.state;
        AutoWay run = search;
        Look.Download task = downloading = new Look.Download(context, state, 30_000, null);
        new Thread(() -> {
            ReserveKeeper.sow(context);
            OpenNodes old = Known.merge(Known.all(context), AutoWay.candidates(state, true));
            main.post(() -> {
                if (downloading != task || run != search) return;
                boolean some = there(old).nodes.stream().anyMatch(this::waits);
                // A detour gives way to a fresh server only. An old list says that nothing can be downloaded yet.
                if (some && (!run.quiet() || Known.fresh(context, 60 * 60_000L))) {
                    downloading = null;
                    found(old);
                    if (!Known.fresh(context, 60 * 60_000L) && search == run && search.current() == Way.PUBLIC) download(false);
                } else download(true);
            });
        }, "public-lists").start();
    }

    /** Lists that have not been read in this hour. `first`: nothing is here, so the search has not begun to test yet. */
    private void download(boolean first) {
        OpenNodes state = saved.state;
        boolean restricted = limited();
        AutoWay run = search;
        // Under limits a list seldom arrives, and the person waits for the reason.
        Look.Download task = downloading = new Look.Download(context, state, restricted ? 12_000 : 25_000, null);
        new Thread(() -> {
            boolean more = Known.more(context, restricted);
            OpenNodes fresh = Known.renew(context, restricted, task, () -> downloading == task && strangers(context));
            OpenNodes all = Known.merge(Known.all(context), AutoWay.candidates(state, true));
            main.post(() -> {
                if (downloading != task || run != search || !strangersAllowed()) return;
                furthest = !more || fresh.nodes.isEmpty(); // a host that has just failed is not asked again in this search
                boolean wait = hungry;
                hungry = false;
                if (first) {
                    found(run.quiet() && !Known.fresh(context, 60 * 60_000L) ? OpenNodes.EMPTY : all);
                    return;
                }
                downloading = null;
                candidates = all;
                if (search.current() != Way.PUBLIC || applied != null || pending != null) return;
                OpenNodes better = there(fresh).only(this::waits);
                if (!better.nodes.isEmpty()) { // more of them live than of the old ones that are being tested
                    if (search.share() > .4) search.patient();
                    cancelCheck();
                    check(better, true);
                } else if (wait) further();
            });
        }, "public-lists").start();
    }

    /** Every server of the last test is silent. Others that are here come next, then other lists, then another way. */
    private void further() {
        OpenNodes rest = there(candidates).only(this::waits);
        if (!rest.nodes.isEmpty()) check(rest, true);
        else if (downloading != null) hungry = true;
        else if (furthest) search.fail("no_key");
        else {
            furthest = true; // unless the lists say otherwise
            download(false);
            hungry = true;
        }
        refresh();
    }

    private void found(OpenNodes list) {
        downloading = null;
        candidates = list;
        search.collected(there(list).nodes.size());
        refresh();
    }

    /** Whether a blocked site opens without a server at all. Until then the traffic stays closed rather than show the address. */
    private void trial(OpenNodes choice) {
        AutoWay run = search;
        checking = new CoreSession(context, choice, null, context.getSystemService(ConnectivityManager.class).getActiveNetwork(),
            SystemClock.elapsedRealtime() + 35_000, report -> { }, null, result -> {
                checking = null;
                if (run != search || run.current() != Way.WITHOUT_SERVER) return;
                if (result != Pool.Check.PASSED || hide()) run.fail("bypass_fails"); // the person may have left the page meanwhile
                else if (denied || TunnelService.health.state != Health.State.CONNECTED) apply(choice); // else a server has come back
                changed();
            });
        new Thread(checking, "test-bypass").start();
    }

    private Runnable settleFor = () -> { };

    /** A probe only identifies a candidate. The session still has to open a page through it. `more`: others may follow. */
    private void check(OpenNodes all, boolean more) {
        ConnectivityManager networks = context.getSystemService(ConnectivityManager.class);
        Network network = networks.getActiveNetwork();
        if (!CoreSession.current(networks, network, false)) {
            search.finish("vpn".equals(Look.link(context)) ? "vpn_is_on" : "no_network");
            refresh();
            return;
        }
        if (all.nodes.isEmpty()) {
            search.fail("no_key");
            return;
        }
        Way way = search.current();
        AutoWay run = search;
        if (Shield.doubled(context)) {
            pairs(all, way, network, more);
            return;
        }
        if (way != Way.PUBLIC) {
            check(all, way, network, more);
            return;
        }
        // What the network was seen to close since the last test decides the order.
        Queue.Sight now = sight;
        new Thread(() -> {
            OpenNodes some = Known.ordered(context, all, now);
            OpenNodes wave = some.nodes.size() <= WAVE ? some : OpenNodes.strangers(some.nodes.subList(0, WAVE));
            main.post(() -> { if (run == search && run.current() == way && checking == null) check(wave, way, network, more); });
        }, "test-keys").start();
    }

    private java.util.List<OpenNodes.Node> own() {
        java.util.List<OpenNodes.Node> own = new java.util.ArrayList<>();
        for (OpenNodes.Node node : saved.state.nodes)
            if (!saved.state.strangers.contains(node.key) && !Pairs.pair(node) && !bare.contains(node.key)) own.add(node);
        return own;
    }

    /** Looks for two servers in a row among these and those that are known besides. Only first ones are contacted directly. */
    private void pairs(OpenNodes some, Way way, Network network, boolean more) {
        AutoWay run = search;
        run.patient(); // every page has twice the way
        java.util.List<OpenNodes.Node> own = own();
        String wanted = wanted(context, saved.state), first = Shield.first(context);
        boolean strange = AutoWay.strange(way), later = Shield.ownLater(context);
        OpenNodes state = saved.state;
        Set<String> skip = new HashSet<>(silent);
        skip.addAll(worn);
        Queue.Sight now = sight;
        Set<String> mine = new HashSet<>();
        for (OpenNodes.Node node : own) mine.add(node.key);
        new Thread(() -> {
            // Behind the reserve of a closed network any server may stand, because only the first one has to be reached here.
            OpenNodes others = !strange ? OpenNodes.EMPTY : way == Way.RESERVE ? Known.merge(some, Known.all(context)) : Known.ordered(context, Known.merge(some, Known.all(context)), now);
            java.util.List<OpenNodes.Node> strangers = new java.util.ArrayList<>(others.nodes);
            strangers.removeIf(node -> mine.contains(node.key));
            Pairs.Quest quest = Pairs.quest(own, strangers, later, first, wanted, node -> Known.place(context, node),
                node -> skip.contains(node.key), Known.met(context, state), Pairs.secondHosts(state));
            main.post(() -> { if (run == search && run.current() == way && checking == null) seek(quest, way, network, more); });
        }, "pairs").start();
    }

    private void seek(Pairs.Quest quest, Way way, Network network, boolean more) {
        if (!quest.possible) {
            search.fail("no_pair");
            refresh();
            return;
        }
        total = quest.list.nodes.size();
        java.util.List<Pairs.Found> found = new java.util.ArrayList<>();
        Map<Integer, Integer> answers = new java.util.HashMap<>();
        CoreSession[] mine = {null};
        CoreSession run = mine[0] = checking = new CoreSession(context, quest.list, null, network, SystemClock.elapsedRealtime() + 80_000, report -> {
            search.tick();
            if (search.current() == way && checking == mine[0]) {
                done = report.delays.size();
                answers.putAll(report.delays);
                found.clear();
                found.addAll(report.couples);
            }
            refresh();
        }, null, result -> {
            if (checking != mine[0]) return;
            checking = null;
            if (search.current() != way) return;
            ConnectivityManager networks = context.getSystemService(ConnectivityManager.class);
            if (!CoreSession.current(networks, network, false)) {
                Network next = networks.getActiveNetwork();
                if (CoreSession.current(networks, next, false)) seek(quest, way, next, more);
                else search.finish("no_network");
            } else if (result == Pool.Check.PASSED && !found.isEmpty()) {
                try {
                    OpenNodes choice = Pairs.choice(saved.state, quest, found, AutoWay.strange(way), worn);
                    if (choice == null) search.fail("no_pair");
                    else {
                        prefs(context).edit().putString("auto_pick", brief(choice.picked)).apply();
                        apply(choice);
                    }
                } catch (OpenNodes.Failure invalid) { search.fail(invalid.code); }
            } else {
                // In another network the same servers may answer. A server of the person stays until it was silent itself.
                if (AutoWay.strange(way) && network.equals(context.getSystemService(ConnectivityManager.class).getActiveNetwork()))
                    for (int i = 0; i < quest.list.nodes.size(); i++)
                        if (!quest.mine(i) || answers.getOrDefault(i, 1) <= 0) silent.add(quest.list.nodes.get(i).key);
                if (more && way == Way.PUBLIC && search.current() == way) further();
                else search.fail("no_pair");
            }
            refresh();
        }).pairs(quest);
        new Thread(run, "test-pairs").start();
    }

    private void check(OpenNodes list, Way way, Network network, boolean more) {
        boolean strange = AutoWay.strange(way);
        total = list.nodes.size();
        int[] cut = {-1}; // the best server through which no page loads
        Set<OpenNodes.Node> alive = new java.util.LinkedHashSet<>(); // those through which one may
        CoreSession[] mine = {null};
        CoreSession run = mine[0] = checking = new CoreSession(context, list, null, network, SystemClock.elapsedRealtime() + 80_000, report -> {
            if (report.slow) search.patient();
            search.tick();
            if (search.current() != way || checking != mine[0]) {
                refresh();
                return;
            }
            done = report.delays.size();
            int best = -1, delay = Integer.MAX_VALUE, spare = -1, second = Integer.MAX_VALUE;
            for (Map.Entry<Integer, Integer> row : report.delays.entrySet()) {
                if (row.getKey() >= list.nodes.size()) continue;
                Known.measured(list.nodes.get(row.getKey()).key, row.getValue());
                if (strange && row.getValue() <= 0) silent.add(list.nodes.get(row.getKey()).key);
                if (row.getValue() <= 0) continue;
                // The order of the reserve says more than a delay: approved addresses are its first ones.
                int rank = way == Way.RESERVE ? row.getKey() : row.getValue();
                if (strange && report.cuts.contains(row.getKey())) {
                    if (rank < second) {
                        spare = row.getKey();
                        second = rank;
                    }
                } else {
                    alive.add(list.nodes.get(row.getKey()));
                    if (rank < delay) {
                        best = row.getKey();
                        delay = rank;
                    }
                }
            }
            if (best < 0 && spare >= 0) {
                // It has to do only when no better one answers soon.
                if (cut[0] < 0) main.postDelayed(settleFor = () -> { if (checking == mine[0] && search.current() == way) take(list, cut[0]); }, CUT_MS);
                cut[0] = spare;
                sight = new Queue.Sight(sight.noDatagrams, true);
            }
            if (best >= 0) {
                if (strange) ReserveKeeper.alive(context, alive);
                take(list, best);
            }
            refresh();
        }, null, result -> {
            if (checking != mine[0]) return;
            checking = null;
            if (cut[0] >= 0 && search.current() == way) take(list, cut[0]);
            else if (more && way == Way.PUBLIC && search.current() == way) further();
            else search.fail("no_key");
            refresh();
        });
        if (strange) run.whole();
        new Thread(run, "test-keys").start();
    }

    private void take(OpenNodes list, int index) {
        main.removeCallbacks(settleFor);
        if (checking != null) checking.cancel();
        checking = null;
        try { apply(pinned(list, index)); }
        catch (OpenNodes.Failure invalid) { search.fail(invalid.code); }
    }
}
