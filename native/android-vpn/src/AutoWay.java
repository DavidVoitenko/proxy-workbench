// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.util.ArrayDeque;
import java.util.Collections;
import java.util.EnumMap;
import java.util.Locale;

/** One search and the watch over its result. All events are serialized by the phone. */
final class AutoWay {
    enum Way { OWN, WITHOUT_SERVER, PUBLIC }
    enum Mark { WAITING, TRYING, CHOSEN, FAILED, SKIPPED }

    interface Phone {
        boolean ownKeys();
        boolean strangersAllowed();
        boolean limited();
        void use(Way way);
        void collect();
        void stop();
        long now();
    }

    private enum Download { NONE, BUSY, READY, EMPTY }

    private static final long LOST_MS = 15_000, AGAIN_MS = 60_000;
    private final Phone phone;
    private final EnumMap<Way, Mark> marks = new EnumMap<>(Way.class);
    private final ArrayDeque<Way> left = new ArrayDeque<>();
    private Way current, chosen, last;
    private Download download = Download.NONE;
    private boolean failed, limited;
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
    boolean failed() { return failed; }
    Way current() { return current; }
    Way chosen() { return chosen; }
    Mark mark(Way way) { return marks.getOrDefault(way, Mark.WAITING); }
    String reason() { return reason; }

    void start() {
        again = 0;
        begin(null);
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
            if (last != null) left.add(last);
            for (Way way : Way.values()) if (way != last) left.add(way);
        } else {
            // Start immediately after the lost way, wrapping at PUBLIC. Never retry it in this round.
            Way[] ways = Way.values();
            for (int i = 1; i < ways.length; i++) left.add(ways[(lost.ordinal() + i) % ways.length]);
            marks.put(lost, Mark.FAILED);
        }
        next();
    }

    void cancel() {
        boolean active = running() || chosen != null;
        current = chosen = null;
        failed = false;
        download = Download.NONE;
        marks.clear();
        left.clear();
        reason = "";
        if (active) phone.stop();
    }

    private void next() {
        if (phone.limited()) restrict();
        while (!left.isEmpty()) {
            current = left.remove();
            if (current == Way.OWN && !phone.ownKeys() || current == Way.WITHOUT_SERVER && limited
                    || current == Way.PUBLIC && !phone.strangersAllowed()) {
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
        if (current == Way.PUBLIC || chosen == Way.PUBLIC) finish("consent_required");
    }

    private void restrict() {
        // A speculative download on an apparently open network used the wrong catalog.
        if (!limited) download = Download.NONE;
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

    void finish(String code) {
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
        return health.state == Health.State.CONNECTED && health.stranger == (way == Way.PUBLIC);
    }

    void health(Health health) {
        if (chosen != null) {
            // With no underlying network a different way cannot help. Let the service wait for it.
            if (health.state == Health.State.NO_NETWORK || matches(chosen, health)) {
                badSince = -1;
                lostReason = "";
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
        if (current == Way.PUBLIC && !phone.strangersAllowed()) {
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
        } else if (health.state == Health.State.ALLOWED_ONLY) {
            restrict();
            fail("allowed_only");
        } else if (health.state == Health.State.NO_KEY || health.state == Health.State.BYPASS_FAILS
                || health.state == Health.State.NO_INTERNET || health.state == Health.State.UNCLEAR) {
            fail(health.state.name().toLowerCase(Locale.ROOT));
        }
    }

    void tick() {
        long now = phone.now();
        if ((chosen == Way.PUBLIC || current == Way.PUBLIC) && !phone.strangersAllowed()) {
            refused();
        } else if (chosen != null && badSince >= 0 && now - badSince >= LOST_MS && now >= again) {
            again = now + AGAIN_MS;
            begin(chosen);
        } else if (current == Way.WITHOUT_SERVER && phone.limited()) {
            restrict();
            fail("allowed_only");
        } else if (running() && now >= end) {
            fail(current == Way.PUBLIC && download != Download.READY ? "subscription_unreachable" : "unclear");
        }
    }
}
