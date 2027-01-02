// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import java.util.ArrayDeque;
import java.util.Collections;
import java.util.EnumMap;
import java.util.Locale;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.session.Health;

/** One search and the watch over its result. All events are serialized by the phone. */
public final class AutoWay {
    /**
     * In the order of a search. A person who connects expects a server, so the way without one only follows. Tor is slow, so
     * it is the last one, and WARP does not promise to hide the address.
     */
    public enum Way { OWN, PUBLIC, WARP, WITHOUT_SERVER, RESERVE, TOR }
    public enum Mark { WAITING, TRYING, CHOSEN, FAILED, SKIPPED }

    public interface Phone {
        /** With a chosen country: a server of the person there. */
        boolean ownKeys();
        /** Some key of the person is new since the last search in which none of them worked. */
        boolean freshKeys();
        boolean strangersAllowed();
        boolean limited();
        /** The person never wants to show the address of this phone, so there is no way without a server. */
        boolean hide();
        /**
         * Only some servers are wanted: those of one country, or those with which chosen services work. No other way may take
         * their place. The reason for the case that none is found, `country_silent`, SERVICES or SITE, or null without a wish.
         */
        String wish();
        /**
         * Sites see a server now, or did until it was lost. By itself the search replaces such a way only with one that
         * hides the address as well, because hardly anybody looks at the page at that moment. The way without a server
         * is for the case that none of the others works any more.
         */
        boolean hides();
        boolean reserve();
        /** The person has accepted the terms of WARP. */
        boolean warp();
        /** The person has said yes to the Tor network, whose stations belong to strangers. */
        boolean tor();
        /** A search begins or a way has died: find out beside it whether only approved sites open here now. */
        void look();
        /** Servers were left out only because of their country, and the person can change that, see Away. */
        default boolean barred() { return false; }
        /** The way of the session that runs now, or null without one. */
        Way session();
        void use(Way way);
        void collect();
        void stop();
        /** The search is over for now, and the session of the last way goes on. */
        void rest();
        /** The connection before move() goes on. Its way, or null when there is none any more. */
        Way back();
        long now();
    }

    private enum Download { NONE, BUSY, READY, EMPTY }

    public static final String SERVICES = "services_silent", SITE = "site_silent";
    public static final String AWAY = "countries_avoided"; // nobody answers outside of the countries that the person has left out
    public static final String UNPROVEN = "unproven"; // servers have answered, and nobody could show that sites do not see the phone behind them
    private static final long LOST_MS = 15_000, AGAIN_MS = 60_000;
    /** Rests of a session that has lost its way, while every other one is closed too. The core goes on trying. */
    private static final long[] PAUSE_MS = {60_000, 180_000, 600_000, 600_000, 900_000, 1_800_000};
    private final Phone phone;
    private final EnumMap<Way, Mark> marks = new EnumMap<>(Way.class);
    private final ArrayDeque<Way> left = new ArrayDeque<>();
    private Way current, chosen, last, asked;
    private Download download = Download.NONE;
    private boolean failed, limited;
    private boolean held; // a way has worked, so a search in vain must not switch the VPN off behind the person's back
    private boolean moving;
    private boolean detour; // the present way was chosen where only approved sites open
    private boolean quiet;  // looks for a better way than a detour, which carries the traffic meanwhile
    private boolean rotating; // looks for another server beside the connection, which goes on meanwhile
    private int failures;
    private static final int HOPS = 3; // servers that stop after the first kilobytes, before one of them has to do
    private int hops;
    private boolean hopping; // another server is looked for only because this one stops after the first kilobytes
    private boolean early;  // Tor has worked here before and goes first. It gets less time, and another turn at the end
    private boolean slow;   // the line needs more time, and the present way has got it
    private long limit = 1, end, badSince = -1, again;
    private String reason = "", lostReason = "";
    private String given = ""; // why the last move has ended, while the connection before it goes on

    public AutoWay(Phone phone) { this(phone, null); }

    AutoWay(Phone phone, Way last) {
        this.phone = phone;
        this.last = last;
    }

    /** The person has asked for this way, so it goes before everything else once. */
    AutoWay first(Way way) {
        asked = way;
        return this;
    }

    public static boolean hasOwn(OpenNodes nodes) { return nodes.nodes.size() > nodes.strangers.size(); }

    /** Check-only requests ignore PICKED and spare priority, so send just the requested group. A found pair is no single server. */
    static OpenNodes candidates(OpenNodes nodes, boolean strangers) {
        return candidates(nodes, strangers, 0L);
    }

    /** Same, ordering strangers by this device's seed when `seed != 0`. Own servers keep exact order. */
    static OpenNodes candidates(OpenNodes nodes, boolean strangers, long seed) {
        OpenNodes result = nodes.only(node -> nodes.strangers.contains(node.key) == strangers && !Pairs.pair(node));
        if (result.nodes.isEmpty()) return result;
        if (strangers && seed != 0L && result.nodes.size() > 1) {
            java.util.List<OpenNodes.Node> shuffled = new java.util.ArrayList<>(result.nodes);
            shuffled.sort((a, b) -> Spread.compare(seed, a.key, b.key));
            return OpenNodes.strangers(shuffled).choose(OpenNodes.Mode.AUTO, null);
        }
        return result.choose(OpenNodes.Mode.AUTO, null);
    }

    /** Add only the candidate we will use. Keep the subscription, settings and public origin. */
    static OpenNodes pick(OpenNodes saved, OpenNodes list, int index) {
        String key = list.nodes.get(index).key;
        if (list.strangers.contains(key) && !saved.strangers.contains(key))
            saved = saved.add(OpenNodes.own(Collections.singletonList(list.nodes.get(index))).ofStrangers());
        return saved.choose(OpenNodes.Mode.PICKED, key);
    }

    public boolean running() { return current != null; }
    /** A connection that has worked is lost, and another one is being looked for. After a round in vain it is a failure. */
    public boolean recovering() { return held && (running() || chosen != null && badSince >= 0 && failures == 0); }
    public boolean failed() { return failed; }
    /** After a search in vain the traffic stays closed, and the next search waits for its time. */
    boolean resting() { return chosen != null && badSince >= 0 && failures > 0; }

    /** The network is another one now, so the next search need not wait. */
    void nudge() {
        if (!resting()) return;
        again = phone.now() + AGAIN_MS;
        begin(chosen);
    }

    public Way current() { return current; }
    Way chosen() { return chosen; }
    public Mark mark(Way way) { return marks.getOrDefault(way, Mark.WAITING); }
    public String reason() { return reason; }
    String given() { return given; }

    public void start() { start(false); }

    /** To another country while a connection works. When no server there does, that connection goes on. */
    void move() { start(true); }

    boolean moving() { return moving; }
    boolean detour() { return detour; }
    boolean quiet() { return quiet || rotating; }
    boolean peeking() { return quiet; }
    boolean rotating() { return rotating; }

    /** Quietly looks for another server beside the running connection. Keeps the current one when none works. */
    void rotate() {
        rotating = true;
        start(true);
    }

    /**
     * The limits under which the present way was chosen are over. It goes on until an own server or a fresh public one has
     * opened a page, and stays when neither does. An own server that works is the ordinary way already.
     */
    void better() {
        if (chosen == null || !detour) return;
        if (chosen == Way.OWN) detour = false;
        else {
            quiet = true;
            start(true);
        }
    }

    private void start(boolean from) {
        again = 0;
        held = false;
        failures = hops = 0;
        moving = from;
        given = "";
        detour &= from;
        begin(null);
    }

    /** The person does not want to wait for the other country. */
    boolean giveUp() {
        if (!moving) return false;
        boolean still = detour;
        moving = quiet = rotating = false;
        Way before = phone.back();
        if (before == null) return false;
        watch(before);
        detour = still;
        return true;
    }

    /** Android has ended the app during a search and started the session again. */
    void resume() {
        again = 0;
        held = true;
        failures = hops = 0;
        begin(null);
    }

    /** The same with a way that has worked. Its first messages are still to come. */
    public void watch(Way way) {
        cancelled();
        detour = roundabout(way);
        chosen = last = way;
        held = true;
        failures = hops = 0;
        again = 0;
        for (Way other : Way.values()) marks.put(other, other == way ? Mark.CHOSEN : Mark.SKIPPED);
    }

    static boolean strange(Way way) { return way == Way.PUBLIC || way == Way.RESERVE; }

    /** Good enough while nothing else opens, and a better way is looked for later. */
    private static boolean roundabout(Way way) { return way == Way.RESERVE || way == Way.TOR; }

    /** What a saved choice stands for. A server of the reserve looks like any other one of a stranger. */
    public static Way of(OpenNodes nodes) {
        if (nodes.mode == OpenNodes.Mode.ALONE) return Way.WITHOUT_SERVER;
        if (nodes.mode == OpenNodes.Mode.SERVICE) return nodes.tor() ? Way.TOR : Way.WARP;
        return nodes.mode == OpenNodes.Mode.PICKED && nodes.strangers.contains(nodes.picked) || !hasOwn(nodes) ? Way.PUBLIC : Way.OWN;
    }

    /** Milliseconds until tick() has something to do, or -1 when only a message can change anything. */
    long due() {
        if (running()) return 250;
        return chosen == null || badSince < 0 ? -1 : Math.max(0, Math.max(badSince + LOST_MS, again) - phone.now());
    }

    private void begin(Way lost) {
        current = chosen = null;
        failed = hopping = false;
        download = Download.NONE;
        badSince = -1;
        if (!quiet) phone.look();
        limited = phone.limited();
        reason = limited ? "allowed_only" : lost == null ? "" : lostReason;
        marks.clear();
        left.clear();
        if (quiet) {
            left.add(Way.OWN);
            left.add(Way.PUBLIC);
        } else if (rotating) {
            left.add(Way.OWN);
            left.add(Way.PUBLIC);
            left.add(Way.RESERVE);
        } else if (lost == null) {
            // What has worked before goes first, but not before a key that the person has just added, and the
            // reserve only where it is needed.
            boolean known = asked != null || last != null && (last == Way.OWN || !phone.ownKeys() || !phone.freshKeys())
                && (last != Way.RESERVE || limited) && (last != Way.WITHOUT_SERVER || !phone.strangersAllowed());
            Way before = asked != null ? asked : last;
            asked = null;
            if (known) left.add(before);
            for (Way way : Way.values()) if (!known || way != before) left.add(way);
        } else {
            // Another stranger's server is likely to work where the last one has. Any other way that was lost waits
            // for the next round.
            if (strange(lost)) left.add(lost);
            else marks.put(lost, Mark.FAILED);
            for (Way way : Way.values()) if (way != lost) left.add(way);
        }
        // Whatever may show the address comes after everything that hides it.
        if (phone.hides()) for (Way way : new Way[]{Way.WARP, Way.WITHOUT_SERVER}) if (left.remove(way)) left.add(way);
        if (limited && lost != Way.RESERVE) reserveFirst();
        next();
    }

    /** The server in use has shown false certificates. Nothing goes through it any more, so nobody waits for its return. */
    void betrayed() {
        if (chosen == null) return;
        again = phone.now() + AGAIN_MS;
        begin(chosen);
    }

    void cancel() {
        boolean active = running() || chosen != null;
        cancelled();
        if (active) phone.stop();
    }

    private void cancelled() {
        current = chosen = null;
        failed = held = moving = detour = quiet = rotating = false;
        download = Download.NONE;
        badSince = -1;
        marks.clear();
        left.clear();
        reason = lostReason = "";
    }

    /** Whatever else is on the list has to be reached from abroad. The person's own keys still come before it. */
    private void reserveFirst() {
        if (!left.remove(Way.RESERVE)) return;
        boolean own = left.peek() == Way.OWN;
        if (own) left.remove();
        left.addFirst(Way.RESERVE);
        if (own) left.addFirst(Way.OWN);
    }

    /** The search goes on in another network. What the one before let through says nothing about it. */
    void elsewhere() { limited = phone.limited(); }

    /** This way is not open to this person, whatever the network is like. */
    private boolean closed(Way way) {
        return way == Way.OWN && !phone.ownKeys() || way == Way.WITHOUT_SERVER && (limited || phone.hide() || phone.wish() != null || moving && phone.hides())
            || strange(way) && !phone.strangersAllowed() || way == Way.RESERVE && !phone.reserve()
            || way == Way.WARP && (!phone.warp() || limited || phone.hide() || phone.wish() != null)
            || way == Way.TOR && (!phone.tor() || phone.wish() != null);
    }

    /** The person does not want this way any more. Each of them has a consent of its own. */
    private boolean withdrawn(Way way) {
        return strange(way) && !phone.strangersAllowed() || way == Way.TOR && !phone.tor() || way == Way.WARP && !phone.warp();
    }

    /** How much of the time of the present way is over, 0..1. */
    public double share() { return running() ? Math.max(0, Math.min(1, 1 - (end - phone.now()) / (double) limit)) : 0; }

    /** How much of the search is over when `inside` of the present way is, 0..1. */
    public double behind(double inside) {
        int over = 0, ahead = 0;
        for (Mark mark : marks.values()) if (mark == Mark.FAILED) over++;
        for (Way way : left) if (!closed(way)) ahead++;
        return running() ? (over + inside) / (over + 1 + ahead) : 0;
    }

    private void next() {
        if (phone.limited()) restrict();
        while (!left.isEmpty()) {
            current = left.remove();
            if (closed(current)) {
                marks.put(current, Mark.SKIPPED);
                current = null;
                continue;
            }
            marks.put(current, Mark.TRYING);
            limit = quiet() || current == Way.WITHOUT_SERVER && phone.hides() ? 40_000 : current == Way.OWN ? 20_000 : current == Way.WITHOUT_SERVER ? 25_000
                : current == Way.WARP ? 75_000 : current == Way.TOR ? 270_000 : 40_000;
            early = current == Way.TOR && left.stream().anyMatch(way -> !closed(way));
            if (early) limit = 90_000;
            // Every server that answers has to open more than the usual sites.
            if (SERVICES.equals(phone.wish()) || SITE.equals(phone.wish())) limit = Math.max(limit, 90_000);
            // One country has few servers that live, so more of them have to be asked, and the page shows how far that is.
            if (current == Way.PUBLIC && !quiet && phone.wish() != null) limit = Math.max(limit, 100_000);
            end = phone.now() + limit;
            slow = false;
            if (current == Way.PUBLIC) {
                if (download == Download.READY) phone.use(current);
                else if (download == Download.EMPTY) fail("subscription_unreachable");
                else collect();
            } else phone.use(current);
            return;
        }
        boolean silent = reason.isEmpty() || reason.equals("no_key") || reason.equals("unclear") || reason.equals("subscription_unreachable");
        finish(limited && !reason.equals(UNPROVEN) ? "allowed_only" : (silent || reason.equals("bypass_fails") || reason.equals(AWAY)) && phone.wish() == null && phone.barred() ? AWAY : silent && phone.wish() != null ? phone.wish() : reason.isEmpty() ? "unclear" : reason);
    }

    /** The start of Tor goes on, so there is a reason to wait for it. The core itself ends one that stands still. */
    void moves() {
        if (current == Way.TOR) end = Math.max(end, phone.now() + 60_000);
    }

    /** Answers need seconds on this line, so the servers get more time. Once for every way. */
    void patient() {
        if (!running() || current == Way.WITHOUT_SERVER || current == Way.WARP || current == Way.TOR || slow) return;
        slow = true;
        limit += 35_000;
        end += 35_000;
    }

    /** The person has withdrawn the consent. */
    void refused() {
        download = Download.NONE;
        if (withdrawn(current) || withdrawn(chosen) || withdrawn(phone.session())) finish("consent_required");
    }

    private void restrict() {
        if (!limited) { // a download for an open network takes the wrong lists
            download = Download.NONE;
            reserveFirst();
        }
        limited = true;
    }

    private void collect() {
        if (download != Download.NONE) return;
        download = Download.BUSY;
        phone.collect();
    }

    void collected(int count) {
        if (!running() || download != Download.BUSY) return;
        download = count > 0 ? Download.READY : Download.EMPTY;
        if (current != Way.PUBLIC) return;
        if (!phone.strangersAllowed()) refused();
        else if (phone.now() >= end || count <= 0) fail("subscription_unreachable");
        else phone.use(current);
    }

    /** The phone can also report a failed preflight, before a tunnel has emitted any health. */
    void fail(String code) {
        if (!running()) return;
        // What the usual ways have said explains more than the last two, unless the phone itself has to be put right.
        if (current != Way.WARP && current != Way.TOR || reason.isEmpty() || code.equals("clock")) reason = code;
        marks.put(current, Mark.FAILED);
        if (early) left.addLast(current);
        early = false;
        current = null;
        next();
    }

    /** The core has refused a server because of the address. From now on no end of this search switches the VPN off. */
    void hold() { held = true; }

    private static boolean ends(String code) {
        return code.equals("consent_required") || code.equals("stopped") || code.equals("vpn_is_on");
    }

    /** `consent_required`, `stopped` and `vpn_is_on` end the session. After any other end a session that has worked before stays. */
    public void finish(String code) {
        given = code;
        if (!ends(code) && giveUp()) return;
        moving = quiet = rotating = false;
        Way session = held && !ends(code) ? phone.session() : null;
        if (session != null) {
            if (running()) marks.put(current, Mark.FAILED);
            left.clear();
            current = null;
            download = Download.NONE;
            chosen = session;
            reason = lostReason = code;
            badSince = phone.now();
            boolean gone = code.equals("no_network"); // says nothing about the servers, so the rests do not grow over it
            again = badSince + (gone ? AGAIN_MS : PAUSE_MS[Math.min(failures, PAUSE_MS.length - 1)]);
            failures = gone ? Math.max(failures, 1) : failures + 1; // never 0 here, or nobody waits for the next network
            phone.rest();
            return;
        }
        held = false;
        reason = code;
        if (running()) marks.put(current, Mark.FAILED);
        if (chosen != null) marks.put(chosen, Mark.FAILED);
        for (Way way : left) marks.put(way, Mark.SKIPPED);
        left.clear();
        current = chosen = null;
        failed = true;
        download = Download.NONE;
        phone.stop();
    }

    private static boolean matches(Way way, Health health) {
        if (way == Way.WITHOUT_SERVER) return health.state == Health.State.BYPASS;
        if (health.state != Health.State.CONNECTED || health.service != (way == Way.TOR || way == Way.WARP)) return false;
        // The second server of a pair says who sees the sites. That may be the person's own one or Cloudflare, and the pair still
        // stands among the servers of strangers because of the first one.
        if (health.pair && !health.stranger) return way == Way.OWN || strange(way);
        return health.stranger == (strange(way) || way == Way.TOR);
    }

    void health(Health health) {
        if (chosen != null) {
            // With no underlying network a different way cannot help. Let the service wait for it.
            if (health.state == Health.State.NO_NETWORK || matches(chosen, health)) {
                badSince = -1;
                lostReason = "";
                if (health.state != Health.State.NO_NETWORK) recovered();
                else again = Math.min(again, phone.now() + LOST_MS); // the next network is a new chance, so a long rest ends here
                if (health.cut && strange(chosen) && hops < HOPS && phone.strangersAllowed()) {
                    hop();
                    return;
                }
            } else {
                if (badSince < 0) {
                    badSince = phone.now();
                    phone.look();
                }
                if (!health.busy()) lostReason = health.state.name().toLowerCase(Locale.ROOT);
            }
            tick();
            return;
        }
        if (!running()) return;
        if (health.state == Health.State.NO_NETWORK) {
            finish("no_network");
            return;
        }
        if (withdrawn(current)) {
            refused();
            return;
        }
        if (current == Way.PUBLIC && download != Download.READY) return; // still hearing from the previous session
        if (phone.now() >= end) {
            tick();
            return;
        }
        if (matches(current, health)) {
            chosen = last = current;
            current = null;
            download = Download.NONE;
            marks.put(chosen, Mark.CHOSEN);
            for (Way way : left) marks.put(way, Mark.SKIPPED);
            left.clear();
            reason = "";
            held = true;
            moving = quiet = rotating = false;
            detour = limited || roundabout(chosen);
            failures = 0;
        } else if (health.state == Health.State.ALLOWED_ONLY) {
            restrict();
            fail("allowed_only");
        } else if (health.state == Health.State.CLOCK) {
            finish("clock"); // no other way does better
        } else if (health.state == Health.State.NO_KEY || health.state == Health.State.BYPASS_FAILS
                || health.state == Health.State.NO_INTERNET || health.state == Health.State.UNCLEAR) {
            fail(health.state.name().toLowerCase(Locale.ROOT));
        }
    }

    /**
     * Pages do not load through this server, though it answers: the network stops the connection after the first
     * kilobytes. Another stranger's server may do better, and this one goes on until then. No other way takes part, least
     * of all the one that shows the address. After some of them the last one stays, and the page says what is wrong.
     */
    private void hop() {
        hops++;
        begin(chosen);
        left.removeIf(other -> !strange(other));
        hopping = running();
    }

    /** The connection still works in its way while a better server is looked for, so its messages end nothing. */
    boolean hopping() { return hopping && running(); }

    /** The lost connection works again while the search has only tested others. It stays. */
    void returned() {
        Way session = recovering() && running() ? phone.session() : null;
        if (session == null) return;
        boolean still = detour;
        watch(session);
        detour = still;
    }

    /** The core has brought the way back by itself, so its mark and the count of vain searches go. */
    private void recovered() {
        failures = 0;
        again = Math.min(again, phone.now() + AGAIN_MS);
        reason = "";
        if (mark(chosen) == Mark.CHOSEN) return;
        for (Way way : Way.values()) marks.put(way, way == chosen ? Mark.CHOSEN : Mark.SKIPPED);
    }

    /** The way has died because only approved sites open since a moment ago. It will not come back by itself. */
    private boolean begun() { return !detour && phone.limited() && phone.strangersAllowed() && phone.reserve(); }

    void tick() {
        long now = phone.now();
        if (withdrawn(chosen) || withdrawn(current)) {
            refused();
        } else if (chosen != null && badSince >= 0 && now >= again && (now - badSince >= LOST_MS || begun())) {
            again = now + AGAIN_MS;
            begin(chosen);
        } else if (current == Way.WITHOUT_SERVER && phone.limited()) {
            restrict();
            fail("allowed_only");
        } else if (current == Way.PUBLIC && phone.limited() && left.contains(Way.RESERVE) && phone.reserve()) {
            restrict(); // hardly anything can be downloaded here, and an ordinary server is seldom reached
            left.addLast(Way.PUBLIC); // but when the reserve is silent too, there is time for the rest of them
            fail("allowed_only");
        } else if (running() && now >= end) {
            fail(current == Way.PUBLIC && download != Download.READY ? "subscription_unreachable" : "unclear");
        }
    }
}
