// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.util.ArrayDeque;
import java.util.Collections;
import java.util.EnumMap;
import java.util.Locale;

/** One search and the watch over its result. All events are serialized by the phone. */
final class AutoWay {
    enum Way { OWN, WITHOUT_SERVER, PUBLIC, RESERVE }
    enum Mark { WAITING, TRYING, CHOSEN, FAILED, SKIPPED }

    interface Phone {
        boolean ownKeys();
        /** Some key of the person is new since the last search in which none of them worked. */
        boolean freshKeys();
        boolean strangersAllowed();
        boolean limited();
        /** All sites were promised to see the address of a key, so there is no way without a server. */
        boolean everything();
        boolean reserve();
        /** The way of the session that runs now, or null without one. */
        Way session();
        void use(Way way);
        void collect();
        void stop();
        /** The search is over for now, and the session of the last way goes on. */
        void rest();
        long now();
    }

    private enum Download { NONE, BUSY, READY, EMPTY }

    private static final long LOST_MS = 15_000, AGAIN_MS = 60_000;
    /** Rests of a session that has lost its way, while every other one is closed too. The core goes on trying. */
    private static final long[] PAUSE_MS = {60_000, 180_000, 600_000};
    private final Phone phone;
    private final EnumMap<Way, Mark> marks = new EnumMap<>(Way.class);
    private final ArrayDeque<Way> left = new ArrayDeque<>();
    private Way current, chosen, last;
    private Download download = Download.NONE;
    private boolean failed, limited;
    private boolean held; // a way has worked, so a search in vain must not switch the VPN off behind the person's back
    private int failures;
    private long end, badSince = -1, again;
    private String reason = "", lostReason = "";

    AutoWay(Phone phone) { this(phone, null); }

    AutoWay(Phone phone, Way last) {
        this.phone = phone;
        this.last = last;
    }

    static boolean hasOwn(OpenNodes nodes) { return nodes.nodes.size() > nodes.strangers.size(); }

    /** Check-only requests ignore PICKED and spare priority, so send just the requested group. */
    static OpenNodes candidates(OpenNodes nodes, boolean strangers) {
        OpenNodes result = nodes;
        for (OpenNodes.Node node : nodes.nodes)
            if (nodes.strangers.contains(node.key) != strangers) result = result.remove(node.key);
        return result.nodes.isEmpty() ? result : result.choose(OpenNodes.Mode.AUTO, null);
    }

    /** Add only the candidate we will use. Keep the subscription, settings and public origin. */
    static OpenNodes pick(OpenNodes saved, OpenNodes list, int index) {
        String key = list.nodes.get(index).key;
        if (list.strangers.contains(key) && !saved.strangers.contains(key))
            saved = saved.add(OpenNodes.parse(list.export(Collections.singleton(key))).ofStrangers());
        return saved.choose(OpenNodes.Mode.PICKED, key);
    }

    boolean running() { return current != null; }
    /** A connection that has worked is lost, and another one is being looked for. After a round in vain it is a failure. */
    boolean recovering() { return held && (running() || chosen != null && badSince >= 0 && failures == 0); }
    boolean failed() { return failed; }
    Way current() { return current; }
    Way chosen() { return chosen; }
    Mark mark(Way way) { return marks.getOrDefault(way, Mark.WAITING); }
    String reason() { return reason; }

    void start() {
        again = 0;
        held = false;
        failures = 0;
        begin(null);
    }

    /** Android has ended the app during a search and started the session again. */
    void resume() {
        again = 0;
        held = true;
        failures = 0;
        begin(null);
    }

    /** The same with a way that has worked. Its first messages are still to come. */
    void watch(Way way) {
        cancelled();
        chosen = last = way;
        held = true;
        failures = 0;
        again = 0;
        for (Way other : Way.values()) marks.put(other, other == way ? Mark.CHOSEN : Mark.SKIPPED);
    }

    static boolean strange(Way way) { return way == Way.PUBLIC || way == Way.RESERVE; }

    /** What a saved choice stands for. A server of the reserve looks like any other one of a stranger. */
    static Way of(OpenNodes nodes) {
        if (nodes.mode == OpenNodes.Mode.ALONE) return Way.WITHOUT_SERVER;
        return nodes.mode == OpenNodes.Mode.PICKED && nodes.strangers.contains(nodes.picked) || !hasOwn(nodes) ? Way.PUBLIC : Way.OWN;
    }

    /** Milliseconds until tick() has something to do, or -1 when only a message can change anything. */
    long due() {
        if (running()) return 250;
        return chosen == null || badSince < 0 ? -1 : Math.max(0, Math.max(badSince + LOST_MS, again) - phone.now());
    }

    private void begin(Way lost) {
        current = chosen = null;
        failed = false;
        download = Download.NONE;
        badSince = -1;
        limited = phone.limited();
        reason = limited ? "allowed_only" : lost == null ? "" : lostReason;
        marks.clear();
        left.clear();
        if (lost == null) {
            // What has worked before goes first, but not before a key that the person has just added, and the
            // reserve only where it is needed.
            boolean known = last != null && (last == Way.OWN || !phone.ownKeys() || !phone.freshKeys())
                && (last != Way.RESERVE || limited);
            if (known) left.add(last);
            for (Way way : Way.values()) if (!known || way != last) left.add(way);
        } else {
            // Another stranger's server is likely to work where the last one has. Any other way that was lost waits
            // for the next round.
            Way[] ways = Way.values();
            for (int i = strange(lost) ? 0 : 1; i < ways.length; i++) left.add(ways[(lost.ordinal() + i) % ways.length]);
            if (!strange(lost)) marks.put(lost, Mark.FAILED);
        }
        if (limited && lost != Way.RESERVE) reserveFirst();
        next();
    }

    void cancel() {
        boolean active = running() || chosen != null;
        cancelled();
        if (active) phone.stop();
    }

    private void cancelled() {
        current = chosen = null;
        failed = held = false;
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

    private void next() {
        if (phone.limited()) restrict();
        while (!left.isEmpty()) {
            current = left.remove();
            if (current == Way.OWN && !phone.ownKeys() || current == Way.WITHOUT_SERVER && (limited || phone.everything())
                    || strange(current) && !phone.strangersAllowed() || current == Way.RESERVE && !phone.reserve()) {
                marks.put(current, Mark.SKIPPED);
                current = null;
                continue;
            }
            marks.put(current, Mark.TRYING);
            end = phone.now() + (current == Way.OWN ? 20_000 : current == Way.WITHOUT_SERVER ? 15_000 : 40_000);
            if (current == Way.PUBLIC) {
                if (download == Download.READY) phone.use(current);
                else if (download == Download.EMPTY) fail("subscription_unreachable");
                else collect();
            } else {
                phone.use(current);
                if (current == Way.WITHOUT_SERVER && left.contains(Way.PUBLIC) && phone.strangersAllowed()) collect();
            }
            return;
        }
        finish(limited ? "allowed_only" : reason.isEmpty() ? "unclear" : reason);
    }

    /** Discard a speculative result as soon as the person withdraws consent. */
    void refused() {
        download = Download.NONE;
        if (strange(current) || strange(chosen)) finish("consent_required");
    }

    private void restrict() {
        // A speculative download on an apparently open network used the wrong catalog.
        if (!limited) {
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
        reason = code;
        marks.put(current, Mark.FAILED);
        current = null;
        next();
    }

    /** `consent_required` and `stopped` end the session. After any other end a session that has worked before stays. */
    void finish(String code) {
        Way session = held && !code.equals("consent_required") && !code.equals("stopped") ? phone.session() : null;
        if (session != null) {
            if (running()) marks.put(current, Mark.FAILED);
            left.clear();
            current = null;
            download = Download.NONE;
            chosen = session;
            reason = lostReason = code;
            badSince = phone.now();
            again = badSince + PAUSE_MS[Math.min(failures++, PAUSE_MS.length - 1)];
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
        return health.state == Health.State.CONNECTED && health.stranger == strange(way);
    }

    void health(Health health) {
        if (chosen != null) {
            // With no underlying network a different way cannot help. Let the service wait for it.
            if (health.state == Health.State.NO_NETWORK || matches(chosen, health)) {
                badSince = -1;
                lostReason = "";
                if (health.state != Health.State.NO_NETWORK) recovered();
            } else {
                if (badSince < 0) badSince = phone.now();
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
        if (strange(current) && !phone.strangersAllowed()) {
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
            failures = 0;
        } else if (health.state == Health.State.ALLOWED_ONLY) {
            restrict();
            fail("allowed_only");
        } else if (health.state == Health.State.NO_KEY || health.state == Health.State.BYPASS_FAILS
                || health.state == Health.State.NO_INTERNET || health.state == Health.State.UNCLEAR) {
            fail(health.state.name().toLowerCase(Locale.ROOT));
        }
    }

    /** The core has brought the way back by itself, so its mark and the count of vain searches go. */
    private void recovered() {
        failures = 0;
        again = Math.min(again, phone.now() + AGAIN_MS);
        reason = "";
        if (mark(chosen) == Mark.CHOSEN) return;
        for (Way way : Way.values()) marks.put(way, way == chosen ? Mark.CHOSEN : Mark.SKIPPED);
    }

    void tick() {
        long now = phone.now();
        if ((strange(chosen) || strange(current)) && !phone.strangersAllowed()) {
            refused();
        } else if (chosen != null && badSince >= 0 && now - badSince >= LOST_MS && now >= again) {
            again = now + AGAIN_MS;
            begin(chosen);
        } else if (current == Way.WITHOUT_SERVER && phone.limited()) {
            restrict();
            fail("allowed_only");
        } else if (current == Way.PUBLIC && download == Download.BUSY && phone.limited() && left.contains(Way.RESERVE)) {
            restrict(); // nothing can be downloaded here
            fail("allowed_only");
        } else if (running() && now >= end) {
            fail(current == Way.PUBLIC && download != Download.READY ? "subscription_unreachable" : "unclear");
        }
    }
}
