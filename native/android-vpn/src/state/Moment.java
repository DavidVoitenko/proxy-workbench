// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.Collections;
import java.util.List;
import java.util.Locale;
import org.proxyworkbench.vpn.check.Services;
import org.proxyworkbench.vpn.search.AutoWay;
import org.proxyworkbench.vpn.servers.Flag;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.session.Exit;
import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.session.Recovery;

/** What the main page says at one moment. Model collects the facts, and the tests go through every case without Android. */
public class Moment {
    public enum State {
        OFF,            // nothing runs
        SEARCHING,      // after the press, until sites open
        CONNECTED,      // sites open
        WEAK,           // a connection that worked is being brought back
        FAILED          // it did not work: `reason` and `help`
    }

    /** Of a search. The text of a step: Lang.t("step_network"), "step_servers", "step_sites". */
    public enum Step {
        NETWORK, SERVERS, SITES;

        public String text() { return Lang.t("step_" + name().toLowerCase(Locale.ROOT)); }
    }

    /** The main page at one moment. Fields that do not belong to `state` are null, zero or empty. */
    public static final class Now {
        public final State state;
        public final boolean on;               // the VPN is on, also after a failure: the big button switches it off

        // SEARCHING and WEAK
        public final Step step;                // can go back from SITES to SERVERS when a server opens no page
        public final int done, total;          // servers tested so far, "12 of 80". Without a total only the step is known
        public final float fraction;           // 0..1 for the ring. Never goes back in one search

        // CONNECTED
        public final long since;               // SystemClock.elapsedRealtime() of the connection, for a timer. 0 when unknown
        public final String country;           // two letters of the country that sites see, or null
        public final String server;            // the name of the person's own server, or null for all others
        public final int ms;                   // of a page, for Countries.Speed.of(ms)
        public final Exit exit;                // null until it is known, a second or two after CONNECTED
        public final boolean hidden;           // sites see the server and not this phone. Only then say "not you"
        public final boolean serverless;       // sites open without a server and see this phone
        public final boolean others;           // the server belongs to a stranger: no passwords, no bank
        public final boolean cut;              // the network cuts long downloads
        public final int calls;                // whether calls get through the server, for Calls.text(). 0 while nobody knows
        public final AutoWay.Way service;      // TOR or WARP carries the traffic, or null

        public final List<Services.Row> services; // the ticked AI services with their answers, only in CONNECTED

        // FAILED. Also in CONNECTED after the choice of a country that does not answer: the previous connection goes on.
        public final boolean proving;          // SEARCHING, WEAK: a server answers, and everything waits until its address is compared
        public final Trouble.Reason reason;
        public final List<Trouble.Help> help;  // up to four buttons, the most useful first

        private Now(State state, Facts facts, Health health, Trouble.Reason reason) {
            boolean seeking = state == State.SEARCHING || state == State.WEAK, on = state == State.CONNECTED && health != null;
            boolean server = on && health.state == Health.State.CONNECTED;
            this.state = state;
            this.on = facts.on;
            step = seeking ? facts.progress.step() : null;
            done = seeking ? facts.progress.done() : 0;
            total = seeking ? facts.progress.total() : 0;
            fraction = seeking ? facts.progress.fraction() : 0;
            proving = seeking && facts.proving;
            since = on ? health.since : 0;
            exit = on ? facts.exit : null;
            country = !server ? null : exit != null && exit.country != null ? exit.country
                : health.stranger || health.pair ? null : Flag.code(health.server); // the title of a stranger's server is only a claim
            this.server = server && !health.stranger && !health.pair ? Flag.plain(health.server) : null;
            service = server && health.service ? health.stranger ? AutoWay.Way.TOR : AutoWay.Way.WARP : null;
            ms = on ? health.ms : 0;
            hidden = server && facts.nodes.everything && exit != null && Boolean.TRUE.equals(exit.hidden);
            serverless = on && !server;
            others = server && health.stranger;
            cut = on && health.cut;
            calls = server ? health.calls : 0;
            services = on ? facts.services : Collections.emptyList();
            this.reason = reason;
            List<Trouble.Help> help = reason == null ? Collections.emptyList() : state == State.CONNECTED ? Trouble.kept(reason)
                : Trouble.offered(Trouble.help(reason, facts.wanted != null, facts.others, facts.locked), reason,
                    facts.tor && facts.wanted == null, facts.warp && facts.wanted == null && !facts.nodes.hide);
            this.help = facts.asks ? Trouble.asking(reason, help) : help;
        }
    }

    /** Everything that the page depends on. The defaults are a phone at rest. */
    public static final class Facts {
        public OpenNodes nodes = OpenNodes.EMPTY; // the saved choice
        public AutoWay search;
        public Health health = Health.OFF;
        public Exit exit;
        Progress progress = new Progress();
        public String wanted;          // the chosen country, or null
        Trouble.Reason unmet;   // no server serves the ticked services or the wanted site, and another connection goes on
        List<Services.Row> services = Collections.emptyList(); // the ticked ones with their last answers
        public boolean doubled;        // two servers in a row are wanted, and one never takes their place
        String missed;          // a country that was chosen in vain while another connection goes on, or null
        boolean kept;           // another pair of servers was looked for in vain, and the one before goes on
        public boolean others;         // servers of other people are allowed
        boolean proving;        // see Now.proving
        boolean mine;           // a server of the person is in doubt, and the person has not been asked about it here
        boolean asks;           // but only after a question, because the person has a server, and so none of them was tried
        boolean readable = true; // the saved servers
        boolean starting;       // Android asks for its permission or starts the service
        public boolean on;             // the VPN of this app runs
        Recovery.Phase pool;    // it is the private pool, which has a page of its own
        boolean quiet;          // a better way is being tried while `health` is that of the connection which goes on
        boolean changing;       // between Wi-Fi and mobile data, which is no failure yet
        boolean refused;        // the last start got no permission
        boolean locked;         // and asking again may only fail again
        boolean portal;         // the network wants a sign-in on its own page first, and nothing opens before it
        boolean ended;          // the last session has ended by itself
        boolean tor, warp;      // these ways are possible here, and the person has not been asked or has said no
    }

    Moment() { }

    private static Now failed(Facts facts, String code) {
        Trouble.Reason reason = Trouble.of(code);
        if (reason == Trouble.Reason.UNPROVEN && facts.mine) return new Now(State.FAILED, facts, null, Trouble.Reason.UNPROVEN_OWN);
        if (!facts.asks && facts.doubled && facts.pool == null && (reason == Trouble.Reason.SERVERS_SILENT || reason == Trouble.Reason.COUNTRY_SILENT || reason == Trouble.Reason.BLOCKED
            || reason == Trouble.Reason.UNKNOWN || reason == Trouble.Reason.NO_PAIR)) reason = facts.nodes.hide ? Trouble.Reason.NO_PAIR_CLOSED : Trouble.Reason.NO_PAIR;
        return new Now(State.FAILED, facts, null, facts.asks ? reason.own() : reason);
    }

    public static Now at(Facts facts) {
        AutoWay search = facts.search;
        Health health = facts.health;
        if (facts.pool != null) switch (facts.pool) {
            case WORKS: return new Now(State.CONNECTED, facts, null, null);
            case FAILED: case HELD: case HALTED: return failed(facts, "unclear");
            default: return new Now(State.SEARCHING, facts, null, null);
        }
        if (search.running() && !search.recovering() && !facts.quiet) return new Now(State.SEARCHING, facts, null, null);
        if (facts.on && health.good())
            return new Now(State.CONNECTED, facts, health, facts.unmet != null ? facts.unmet : facts.missed != null ? Trouble.Reason.COUNTRY_SILENT : facts.kept ? Trouble.Reason.PAIR_KEPT : null);
        // In front of such a page every server looks dead. Android can notice it later than the search.
        if (facts.portal && (facts.on || search.failed() && Trouble.portal(search.reason()))) return failed(facts, "sign_in");
        if (facts.changing || search.recovering() || facts.on && health.worked && health.busy()) return new Now(State.WEAK, facts, null, null);
        if (facts.starting || facts.on && (health.busy() || health.state == Health.State.OFF)) return new Now(State.SEARCHING, facts, null, null);
        // The country explains more than the last server of it that was tried.
        boolean wish = search.reason().equals("country_silent") || search.reason().equals(AutoWay.SERVICES) || search.reason().equals(AutoWay.SITE)
            || search.reason().equals(AutoWay.AWAY) && Trouble.servers(health.state.name().toLowerCase(Locale.ROOT)); // and without the internet no country is at fault
        boolean doubt = health.state == Health.State.UNPROVEN || health.state == Health.State.VISIBLE;
        if (facts.on) return failed(facts, !doubt && (wish || search.reason().equals(AutoWay.UNPROVEN)) ? search.reason() : health.state.name().toLowerCase(Locale.ROOT));
        if (!facts.readable) return failed(facts, "unreadable");
        if (facts.refused) return failed(facts, "refused");
        // A search that has ended since then knows better why there is no connection now.
        if (facts.ended && !search.failed()) return failed(facts, "stopped");
        return search.failed() ? failed(facts, search.reason()) : new Now(State.OFF, facts, null, null);
    }
}
