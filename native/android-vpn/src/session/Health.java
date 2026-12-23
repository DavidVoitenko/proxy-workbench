// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.session;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import org.proxyworkbench.vpn.search.AutoWay;
import org.proxyworkbench.vpn.search.Pairs;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Lang;

/**
 * What the screen may say about an open session. A started service is never called a connection:
 * CONNECTED and BYPASS need a page that came through this session, see engine/health.go.
 */
public final class Health {
    public enum State {
        OFF,
        STARTING,       // the service is up, nothing has answered yet
        CONNECTED,      // a page came through a key
        BYPASS,         // a blocked site opened without a server
        BYPASS_FAILS,   // the bypass runs, the internet works, but no blocked site opened
        SEARCHING,      // the key that worked does not answer, another one is being chosen
        NO_NETWORK,     // the phone has no network
        NO_INTERNET,    // there is a network, but nothing answers in it
        ALLOWED_ONLY,   // the network opens only approved sites
        NO_KEY,         // the internet works, but no key answers
        CLOCK,          // the date of the phone is wrong, so no certificate counts
        UNPROVEN,       // the address always has to be hidden, and nobody can tell whether this key does it. Everything is closed
        VISIBLE,        // the same, and sites would see the phone behind it
        UNCLEAR,        // something answers, and it proves nothing
        STOPPED         // Android or a changed app ended the session
    }

    /** Ask for the state again after this time, when no network has come yet. */
    public static final long FIRST_MS = 1_500;
    /** The order of siteURLs in engine/policy.go. */
    public static final String[] SITES = {"YouTube", "Discord", "Instagram"};
    public static final Health OFF = new Health(State.OFF, null, false, false, 0, false, true, Collections.emptyList(), 0, false, 0, false, false, false);

    public final State state;
    public final String server;        // the name of the key in use, or null
    public final boolean stranger;     // that key comes from a public list: no passwords or card details through it
    public final boolean service;      // it is the Tor network or WARP, by `server`
    public final int ms;               // of the last page that came the whole way
    public final boolean cut;          // the network stops long downloads, so some sites may not open
    public final boolean ordinary;     // sites that need no key open now. False means that all traffic is closed
    final List<String> sites;   // test sites that opened without a server
    public final long since;           // SystemClock.elapsedRealtime() of the last change of state
    public final boolean worked;       // this session has opened a page, now or before
    public final int calls;            // of the server that carries everything, see Calls. 0 while nobody knows

    public final boolean pair;         // that key is two servers in a row. Its name proves nothing, because any list can use such names
    public final boolean sealed;       // server -> Cloudflare WARP -> site
    public final boolean taskMissed;   // no spare server fit the chosen task and fallback was used

    private Health(State state, String server, boolean stranger, boolean service, int ms, boolean cut, boolean ordinary, List<String> sites, long since,
                   boolean worked, int calls, boolean pair, boolean sealed, boolean taskMissed) {
        this.state = state;
        this.server = server;
        this.stranger = stranger;
        this.service = service;
        this.ms = ms;
        this.cut = cut;
        this.ordinary = ordinary;
        this.sites = sites;
        this.since = since;
        this.worked = worked;
        this.calls = calls;
        this.pair = pair;
        this.sealed = sealed;
        this.taskMissed = taskMissed;
    }

    /** Whether blocked sites are expected to open. */
    public boolean good() { return state == State.CONNECTED || state == State.BYPASS; }

    /** The app is still working on it, so the screen shows progress and not an error. */
    public boolean busy() { return state == State.STARTING || state == State.SEARCHING; }

    public static Health stopped(long now) { return new Health(State.STOPPED, null, false, false, 0, false, true, Collections.emptyList(), now, false, 0, false, false, false); }

    /** The state after an event. `report` belongs to the current attempt or is null. */
    public static Health of(OpenNodes nodes, Recovery.Phase phase, OpenNodes.Report report, Health before, long now) {
        boolean alone = nodes.mode == OpenNodes.Mode.ALONE, works = phase == Recovery.Phase.WORKS;
        State state;
        String server = null;
        boolean stranger = false, pair = false, sealed = false;
        List<String> sites = new ArrayList<>();
        // Android names the network a moment after the start, so the first words are not "no network".
        if (phase == Recovery.Phase.WAITING) state = before.state == State.OFF || before.state == State.STOPPED
            || before.state == State.STARTING && now - before.since < FIRST_MS ? State.STARTING : State.NO_NETWORK;
        else if (phase == Recovery.Phase.HELD || phase == Recovery.Phase.HALTED) state = State.STOPPED;
        else if (phase == Recovery.Phase.SETTLING || phase == Recovery.Phase.CHECKING)
            state = !alone && (before.good() || before.state == State.SEARCHING) ? State.SEARCHING : State.STARTING;
        else if (report == null) state = works ? State.STARTING : State.UNCLEAR;
        else if (!report.why.isEmpty()) state = reason(report.why);
        else if (report.proving) state = before.good() || before.state == State.SEARCHING ? State.SEARCHING : State.STARTING;
        else if (works && report.real > 0 && (alone || report.now >= 0 && report.now < nodes.used().size()))
            state = alone ? State.BYPASS : State.CONNECTED;
        else state = !works ? State.UNCLEAR
            : !alone && (before.good() || before.state == State.SEARCHING) ? State.SEARCHING : State.STARTING;
        if (state == State.CONNECTED) {
            server = nodes.used().get(report.now).name;
            OpenNodes.Node used = nodes.used().get(report.now);
            pair = Pairs.pair(used);
            sealed = pair && Pairs.warp(used);
            // Of two servers the second one sees the sites. The last station of Tor belongs to somebody whom nobody here knows.
            stranger = nodes.tor() || nodes.strangers.contains(used.key) && !sealed && !(pair && Pairs.ownLater(nodes, used));
        }
        if (state == State.BYPASS) for (Map.Entry<Integer, Integer> row : report.sites.entrySet())
            if (row.getValue() > 0 && row.getKey() < SITES.length) sites.add(SITES[row.getKey()]);
        boolean proven = state == State.CONNECTED || state == State.BYPASS;
        return new Health(state, server, stranger, nodes.service != null, proven ? report.real : 0, proven && report.cut, works && (alone || !nodes.everything),
            Collections.unmodifiableList(sites), state == before.state ? before.since : now, proven || before.worked,
            state == State.CONNECTED && nodes.everything ? report.calls : 0, pair, sealed, state == State.CONNECTED && report != null && report.taskMissed);
    }

    private static State reason(String why) {
        switch (why) {
            case "offline": return State.NO_INTERNET;
            case "allowed_only": return State.ALLOWED_ONLY;
            case "keys": return State.NO_KEY;
            case "blocked": return State.BYPASS_FAILS;
            case "clock": return State.CLOCK;
            case AutoWay.UNPROVEN: return State.UNPROVEN;
            case "visible": return State.VISIBLE;
            default: return State.UNCLEAR;
        }
    }

    /** One short line for the main screen. */
    String title() { return Lang.t("health_" + state.name().toLowerCase(java.util.Locale.ROOT)); }

    /** For the notification, where the title alone does not tell what to do. Empty where it does. */
    private String detail() {
        switch (state) {
            case CONNECTED: return Lang.join(stranger ? Lang.t("health_stranger") + "." : "", cut ? Lang.t("health_cut") : "");
            case BYPASS: return cut ? Lang.t("health_cut") : "";
            case NO_KEY: return Lang.join(Lang.t("health_no_key_more"), Lang.t(ordinary ? "health_ordinary_open" : "health_all_closed"));
            case ALLOWED_ONLY: return Lang.t("health_allowed_only_more");
            case UNPROVEN: case VISIBLE: return Lang.t("health_all_closed");
            case BYPASS_FAILS: return Lang.t("health_bypass_fails_more");
            default: return "";
        }
    }

    /** The line for the notification. */
    public String line() {
        String text = title();
        if (state == State.CONNECTED) text += " · " + Lang.quoted(server) + " · " + Lang.t("ms", ms);
        else if (state == State.BYPASS) text += " · " + String.join(", ", sites);
        String detail = detail();
        return detail.isEmpty() ? text : text + ". " + detail;
    }
}
