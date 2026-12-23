// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import org.proxyworkbench.vpn.search.AutoWay.Way;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.OpenNodesTest;
import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.session.Recovery;
import org.proxyworkbench.vpn.state.Moment;
import org.proxyworkbench.vpn.state.Progress;
import static org.proxyworkbench.vpn.search.AutoWay.Way.*;
import static org.proxyworkbench.vpn.search.AutoWay.Mark.*;

/** The button and the watch, with real Health reports and a clock advanced by the test. */
public final class AutoWayTest {
    private static void expect(boolean ok) { if (!ok) throw new AssertionError(); }

    private static final OpenNodes MINE = OpenNodes.EMPTY.add(OpenNodes.parse("trojan://x@one.example:1"));
    private static final OpenNodes.Import LIST = OpenNodes.parse("trojan://x@two.example:1").ofStrangers();
    private static final OpenNodes OTHERS = OpenNodes.EMPTY.add(LIST);

    private static Health report(OpenNodes nodes, String fields) {
        return Health.of(nodes, Recovery.Phase.WORKS, new OpenNodes.Report("{\"now\":0,\"rows\":[[0,8]]," + fields + "}"),
            Health.OFF, 1);
    }

    private static final Health OWN_OK = report(MINE, "\"real\":12");
    private static final Health PUBLIC_OK = report(OTHERS, "\"real\":20");
    private static final Health PUBLIC_CUT = report(OTHERS, "\"real\":20,\"cut\":true");
    private static final Health BYPASS = report(OpenNodes.EMPTY, "\"real\":15,\"sites\":[[0,15]]");
    private static final Health BLOCKED = report(OpenNodes.EMPTY, "\"why\":\"blocked\"");
    private static final Health NO_KEY = report(MINE, "\"why\":\"keys\"");
    private static final Health LIMITED = report(MINE, "\"why\":\"allowed_only\"");
    private static final Health NO_NETWORK = Health.of(MINE, Recovery.Phase.WAITING, null, OWN_OK, 2);

    private static final class Phone implements AutoWay.Phone {
        final AutoWay run;
        final List<Way> uses = new ArrayList<>();
        long clock;
        boolean own, allowed, limited, fresh, hide, hides, country, reserve, services, warp, tor;
        int stops, downloads, rests, backs, looks;
        Way before; // the connection of a move

        Phone(boolean own, boolean allowed, boolean limited, Way last) {
            this.own = own;
            this.allowed = allowed;
            this.limited = limited;
            run = new AutoWay(this, last);
            run.start();
        }

        /** With changes before the start. */
        Phone(boolean own, boolean allowed, boolean limited, Way last, java.util.function.Consumer<Phone> change) {
            this.own = own;
            this.allowed = allowed;
            this.limited = limited;
            change.accept(this);
            run = new AutoWay(this, last);
            run.start();
        }

        Phone(boolean own, boolean allowed) { this(own, allowed, false, null); }

        @Override public boolean ownKeys() { return own; }
        @Override public boolean strangersAllowed() { return allowed; }
        @Override public boolean limited() { return limited; }
        @Override public boolean freshKeys() { return fresh; }
        @Override public boolean hide() { return hide; }
        @Override public String wish() { return services ? AutoWay.SERVICES : country ? "country_silent" : null; }
        @Override public Way back() { backs++; return before; }
        @Override public void look() { looks++; }
        @Override public boolean hides() { return hides; }
        @Override public boolean reserve() { return reserve; }
        @Override public boolean warp() { return warp; }
        @Override public boolean tor() { return tor; }
        @Override public Way session() { return uses.isEmpty() ? null : uses.get(uses.size() - 1); }
        @Override public void rest() { rests++; }
        @Override public void collect() { expect(allowed); downloads++; }
        @Override public void stop() { stops++; }
        @Override public long now() { return clock; }
        @Override public void use(Way way) {
            expect(way != OWN || own);
            expect(way != WITHOUT_SERVER || !limited);
            expect(!AutoWay.strange(way) || allowed);
            expect(way != WITHOUT_SERVER || !hide && !country);
            expect(way != RESERVE || reserve);
            expect(way != WARP || warp && !hide && !country && !limited);
            expect(way != TOR || tor && !country);
            uses.add(way);
        }

        void waitMs(long ms) { clock += ms; run.tick(); }

        void trying(Way way) {
            expect(run.running() && run.current() == way && run.mark(way) == TRYING);
            expect(run.chosen() == null && !run.failed());
        }

        void chosen(Way way) {
            expect(!run.running() && run.chosen() == way && run.mark(way) == CHOSEN);
            expect(run.current() == null && !run.failed() && run.reason().isEmpty());
        }

        void failed(String reason) {
            expect(run.failed() && !run.running() && run.chosen() == null && stops == 1);
            expect(run.reason().equals(reason));
        }

        /** Nothing helps now, but the session that has worked stays: the VPN does not end behind the person's back. */
        void resting(Way way, String reason) {
            expect(!run.running() && !run.failed() && run.chosen() == way && stops == 0 && run.reason().equals(reason));
        }
    }

    private static void origins() {
        expect(!AutoWay.hasOwn(OpenNodes.EMPTY) && !AutoWay.hasOwn(OTHERS));
        OpenNodes mixed = OpenNodes.restore(MINE.add(LIST).save());
        expect(AutoWay.hasOwn(mixed));
        OpenNodes own = AutoWay.candidates(mixed, false), strangers = AutoWay.candidates(mixed, true);
        expect(own.nodes.size() == 1 && own.nodes.get(0).key.equals(MINE.nodes.get(0).key));
        expect(strangers.nodes.size() == 1 && strangers.strangers.equals(OTHERS.strangers));
        expect(!AutoWay.hasOwn(strangers) && mixed.nodes.size() == 2);
        OpenNodes state = OpenNodes.EMPTY.subscribe(OpenNodes.parse("trojan://x@one.example:1"), "https://one.example/list")
            .rules(true, false);
        OpenNodes picked = AutoWay.pick(state, strangers, 0);
        expect(picked.mode == OpenNodes.Mode.PICKED && picked.strangers.contains(picked.picked));
        expect(picked.everything && state.subscription.equals(picked.subscription) && picked.nodes.size() == 2);
        picked = AutoWay.pick(picked, own, 0);
        expect(!picked.strangers.contains(picked.picked) && picked.nodes.size() == 2);
    }

    private static void choices() {
        Phone p = new Phone(true, true);
        p.trying(OWN);
        p.run.health(Health.OFF);
        p.run.health(report(MINE, "\"real\":0")); // a probe answered, but no page came through
        p.run.health(PUBLIC_OK);
        p.run.health(BYPASS);
        p.trying(OWN);
        expect(p.downloads == 0);
        p.run.health(OWN_OK);
        p.chosen(OWN);
        expect(p.run.mark(WITHOUT_SERVER) == SKIPPED && p.run.mark(PUBLIC) == SKIPPED);

        // "Connect" means a server. The way without one is for the case that none answers.
        p = new Phone(false, true);
        expect(p.run.mark(OWN) == SKIPPED && p.downloads == 1);
        p.trying(PUBLIC);
        p.run.collected(8);
        p.run.health(NO_KEY);
        p.trying(WITHOUT_SERVER);
        p.run.health(BYPASS);
        p.chosen(WITHOUT_SERVER);
        expect(p.uses.equals(Arrays.asList(PUBLIC, WITHOUT_SERVER)) && p.stops == 0);
        p.run.cancel();
        p.run.start();
        p.trying(PUBLIC); // the fallback of the last time does not come first
        p.run.cancel();
        p.allowed = false;
        p.run.start();
        p.trying(WITHOUT_SERVER);

        p = new Phone(true, false, false, WITHOUT_SERVER);
        p.trying(WITHOUT_SERVER); // remembered, even though a key is now present
        p.run.health(BLOCKED);
        p.trying(OWN);
        p.run.health(NO_KEY);
        p.failed("no_key");
        expect(p.downloads == 0);
    }

    private static void download() {
        for (int count : new int[]{-1, 0, 3}) {
            Phone p = new Phone(true, true);
            p.run.health(NO_KEY);
            p.trying(PUBLIC);
            expect(p.run.mark(OWN) == FAILED && p.downloads == 1);
            p.run.health(BLOCKED); // still of the session before
            p.run.health(PUBLIC_OK);
            p.trying(PUBLIC);
            expect(p.uses.size() == 1);
            p.run.collected(count);
            p.run.collected(9);
            if (count <= 0) {
                p.trying(WITHOUT_SERVER);
                expect(p.run.mark(PUBLIC) == FAILED && p.uses.equals(Arrays.asList(OWN, WITHOUT_SERVER)));
                continue;
            }
            p.trying(PUBLIC);
            expect(p.uses.equals(Arrays.asList(OWN, PUBLIC)) && p.stops == 0);
            p.run.health(OWN_OK);
            p.trying(PUBLIC);
            p.run.health(PUBLIC_OK);
            p.chosen(PUBLIC);
            p.run.cancel();
            p.run.start();
            p.trying(PUBLIC);
            expect(p.downloads == 2);
            p.run.collected(0);
            p.trying(OWN);
        }
    }

    private static void limits() {
        Phone p = new Phone(true, true);
        p.waitMs(19_999);
        p.trying(OWN);
        expect(p.run.share() > .99 && p.run.share() < 1);
        p.waitMs(1);
        p.trying(PUBLIC);
        p.waitMs(39_999);
        p.run.collected(7);
        p.trying(PUBLIC);
        p.clock++;
        p.run.health(PUBLIC_OK); // late, even if the timer has not run yet
        p.trying(WITHOUT_SERVER);
        p.waitMs(24_999); // four silent forms of the first bytes need 16 seconds
        p.trying(WITHOUT_SERVER);
        p.waitMs(1);
        p.failed("unclear");
        for (Way way : Way.values()) expect(p.run.mark(way) == (way == RESERVE || way == WARP || way == TOR ? SKIPPED : FAILED));
        p.waitMs(120_000);
        p.failed("unclear");
        expect(p.run.share() == 0 && p.run.behind(.5) == 0);

        p = new Phone(false, true);
        p.waitMs(40_000); // download itself has not returned
        p.trying(WITHOUT_SERVER);
        p.run.collected(6);
        p.trying(WITHOUT_SERVER);
        expect(p.uses.size() == 1 && p.run.reason().equals("subscription_unreachable"));
    }

    private static void rules() {
        Phone p = new Phone(false, false, true, null);
        p.failed("allowed_only");
        expect(p.downloads == 0 && p.uses.isEmpty());
        for (Way way : Way.values()) expect(p.run.mark(way) == SKIPPED);
        p = new Phone(true, true, true, WITHOUT_SERVER);
        p.trying(OWN);
        p.run.health(NO_KEY);
        p.trying(PUBLIC);
        expect(p.downloads == 1);
        p.run.collected(3);
        p.run.health(PUBLIC_OK);
        p.chosen(PUBLIC);
        p.allowed = false;
        p.waitMs(1);
        p.failed("consent_required");

        p = new Phone(true, true);
        p.run.health(LIMITED);
        p.trying(PUBLIC);
        p.run.collected(0);
        p.failed("allowed_only");

        p = new Phone(false, false, false, PUBLIC);
        p.trying(WITHOUT_SERVER);
        p.run.health(BLOCKED);
        p.failed("bypass_fails");
        expect(p.downloads == 0 && p.run.mark(PUBLIC) == SKIPPED);
        p = new Phone(false, true);
        p.run.collected(3);
        p.allowed = false;
        p.run.health(PUBLIC_OK);
        p.failed("consent_required");
        expect(p.uses.size() == 1);
    }

    private static void changes() {
        Phone p = new Phone(false, true);
        p.allowed = false;
        p.run.refused();
        p.run.collected(7);
        p.failed("consent_required");
        expect(p.uses.isEmpty());

        // A download for an open network takes the wrong lists where only approved sites open.
        p = new Phone(true, true);
        p.limited = true;
        p.run.health(LIMITED);
        p.trying(PUBLIC);
        expect(p.downloads == 1 && p.uses.size() == 1 && p.run.mark(WITHOUT_SERVER) == WAITING);
        p.run.collected(2);
        p.run.health(PUBLIC_OK);
        p.chosen(PUBLIC);

        p = new Phone(false, true);
        p.run.collected(0);
        p.trying(WITHOUT_SERVER);
        p.run.health(LIMITED);
        p.failed("allowed_only");
        expect(p.downloads == 1);
    }

    private static void rememberedBypass() {
        Phone p = new Phone(true, false, false, WITHOUT_SERVER);
        p.run.health(BLOCKED);
        p.trying(OWN);
        p.allowed = true; // the person agrees while the search runs
        p.run.health(LIMITED);
        p.trying(PUBLIC);
        expect(p.downloads == 1 && p.uses.size() == 2);
        p.run.collected(1);
        p.run.health(PUBLIC_OK);
        p.chosen(PUBLIC);
    }

    private static void stop() {
        for (boolean cancel : new boolean[]{true, false}) {
            for (int step = 0; step < 4; step++) {
                Phone p = new Phone(true, true);
                if (step > 0) p.run.health(NO_KEY);
                if (step > 1) p.run.collected(6);
                if (step > 2) p.run.health(NO_KEY);
                int calls = p.uses.size();
                if (cancel) p.run.cancel();
                else p.run.health(NO_NETWORK);
                p.run.collected(10);
                p.run.health(OWN_OK);
                p.run.health(BYPASS);
                p.run.health(PUBLIC_OK);
                p.waitMs(120_000);
                expect(!p.run.running() && p.run.chosen() == null && p.uses.size() == calls && p.stops == 1);
                if (cancel) expect(!p.run.failed() && p.run.reason().isEmpty());
                else p.failed("no_network");
                p.run.cancel();
                expect(p.stops == 1);
            }
        }
    }

    private static void watch() {
        Phone p = new Phone(true, true);
        p.run.health(OWN_OK);
        p.run.health(NO_KEY);
        p.waitMs(14_999);
        p.chosen(OWN);
        p.run.health(OWN_OK);
        p.waitMs(10_000);
        p.run.health(NO_NETWORK);
        p.waitMs(70_000);
        p.chosen(OWN);
        p.run.health(NO_KEY);
        p.waitMs(14_999);
        p.chosen(OWN);
        p.waitMs(1);
        p.trying(PUBLIC);
        expect(p.run.mark(OWN) == FAILED);
        p.run.collected(0);
        p.trying(WITHOUT_SERVER);
        p.run.health(BYPASS);
        p.run.health(BLOCKED);
        p.waitMs(59_999);
        p.chosen(WITHOUT_SERVER);
        p.waitMs(1);
        p.trying(OWN); // after a loss as in a search: servers first
        p.run.health(NO_KEY);
        p.run.collected(1);
        p.run.health(PUBLIC_OK);
        p.chosen(PUBLIC);
        p.waitMs(60_000);
        p.run.health(NO_KEY);
        p.waitMs(15_000);
        p.trying(PUBLIC); // one server has died, and the list has others
        expect(p.downloads == 3);
        p.run.collected(0);
        p.trying(OWN);
        expect(p.uses.equals(Arrays.asList(OWN, WITHOUT_SERVER, OWN, PUBLIC, OWN)) && p.stops == 0);
    }

    /** A server with false certificates is closed for good, so nobody waits to see whether it comes back. */
    private static void betrayed() {
        Phone p = new Phone(false, true, false, PUBLIC);
        p.run.collected(1);
        p.run.health(PUBLIC_OK);
        p.chosen(PUBLIC);
        int before = p.downloads;
        p.waitMs(5_000);
        p.run.betrayed();
        p.trying(PUBLIC);
        expect(p.downloads == before + 1 && p.stops == 0);
        // The person's own server is silent, and they want to be asked: no other way opens by itself, not even the one without a server.
        p = new Phone(true, false, false, null, phone -> phone.hide = true);
        p.run.health(OWN_OK);
        p.run.health(NO_KEY);
        p.waitMs(15_000);
        expect(p.run.chosen() == OWN && p.rests == 1 && p.stops == 0 && p.uses.equals(Arrays.asList(OWN)) && p.run.reason().equals("no_key"));
        p.allowed = true; // the answer
        p.hide = false;
        p.waitMs(60_000);
        p.trying(PUBLIC);
    }

    private static void rests() {
        Phone p = new Phone(false, false);
        p.run.health(BYPASS);
        expect(p.run.due() == -1); // the service tells every change, so nobody looks at the clock
        p.run.health(BLOCKED);
        expect(p.run.due() == 15_000);
        p.waitMs(15_000);
        p.resting(WITHOUT_SERVER, "bypass_fails");
        expect(p.rests == 1 && p.run.due() == 60_000);
        p.run.health(BLOCKED);
        p.waitMs(59_999);
        expect(p.rests == 1);
        p.waitMs(1);
        expect(p.rests == 2 && p.run.due() == 180_000);
        p.waitMs(180_000);
        expect(p.run.due() == 600_000);
        p.waitMs(600_000);
        expect(p.rests == 4 && p.run.due() == 600_000);
        p.waitMs(600_000);
        expect(p.rests == 5 && p.run.due() == 900_000);
        p.waitMs(900_000);
        expect(p.rests == 6 && p.run.due() == 1_800_000);
        p.waitMs(1_800_000);
        expect(p.rests == 7 && p.run.due() == 1_800_000);
        p.run.health(BYPASS); // the core has found the way back by itself
        p.chosen(WITHOUT_SERVER);
        expect(p.run.due() == -1);
        p.run.health(BLOCKED);
        p.waitMs(15_000);
        expect(p.run.due() == 45_000); // not sooner than a minute after the last change, and not ten
        p.run.cancel(); // only the person ends it
        expect(p.stops == 1 && p.run.due() == -1 && !p.run.failed());

        // nudge() breaks out of rest immediately when another way is available.
        Phone p2 = new Phone(false, true);
        p2.hide = true;
        p2.run.collected(1);
        p2.run.health(PUBLIC_OK);
        p2.run.health(BLOCKED);
        p2.waitMs(15_000);
        p2.run.collected(0);
        p2.resting(PUBLIC, "subscription_unreachable");
        p2.run.nudge();
        p2.trying(PUBLIC);

        p = new Phone(true, false);
        p.run.health(OWN_OK);
        p.run.health(NO_KEY);
        p.waitMs(15_000);
        p.trying(WITHOUT_SERVER);
        expect(p.run.due() == 250);
        p.run.health(NO_NETWORK); // in a lift. The service waits for the network
        p.resting(WITHOUT_SERVER, "no_network");
        p.run.health(NO_NETWORK);
        p.waitMs(300_000);
        p.resting(WITHOUT_SERVER, "no_network");
        p.run.health(BYPASS);
        p.chosen(WITHOUT_SERVER);

        p = new Phone(false, true);
        p.run.collected(1);
        p.run.health(PUBLIC_OK);
        p.allowed = false;
        p.run.refused(); // a withdrawn consent ends a stranger's session, whatever has worked before
        p.failed("consent_required");

        // A search for an own pair may be in progress while the last public pair still carries traffic.
        p = new Phone(true, true);
        p.run.move();
        p.trying(OWN);
        p.before = PUBLIC;
        p.uses.add(PUBLIC);
        p.allowed = false;
        p.run.refused();
        p.failed("consent_required");
        expect(p.backs == 0);
    }

    /** The amber words come between a connection that worked and either another one or a failure, never before the first. */
    /** "Always hide my address", the first press: the own server was refused. However the others fail, the VPN stays and stays closed. */
    private static void refused() {
        for (String end : new String[]{"subscription_unreachable", "unclear", "no_key", AutoWay.UNPROVEN}) for (boolean others : new boolean[]{true, false}) {
            Phone phone = new Phone(true, others, false, null, p -> p.hide = true);
            phone.trying(OWN);
            phone.run.hold(); // AutoRun.refuse()
            phone.run.fail(AutoWay.UNPROVEN);
            if (others) {
                phone.trying(PUBLIC);
                if (end.equals("subscription_unreachable")) phone.run.collected(0);
                else {
                    phone.run.collected(5);
                    phone.run.fail(end);
                }
            }
            expect(!phone.run.running() && phone.stops == 0 && phone.rests == 1 && !phone.run.failed());
        }
        Phone phone = new Phone(true, false, false, null, p -> p.hide = true); // nothing was refused, so nothing has begun to hide
        phone.run.fail("no_key");
        expect(phone.stops == 1 && phone.run.failed());
    }

    private static void recovers() {
        Phone p = new Phone(true, false);
        expect(!p.run.recovering());
        p.run.health(OWN_OK);
        expect(!p.run.recovering());
        p.run.health(NO_KEY);
        expect(p.run.recovering());
        p.waitMs(15_000);
        p.trying(WITHOUT_SERVER);
        expect(p.run.recovering());
        p.run.health(BYPASS);
        p.chosen(WITHOUT_SERVER);
        expect(!p.run.recovering());
        p = new Phone(false, false);
        p.run.health(BYPASS);
        p.run.health(BLOCKED);
        expect(p.run.recovering());
        p.waitMs(15_000);
        p.resting(WITHOUT_SERVER, "bypass_fails");
        expect(!p.run.recovering()); // now it is a failure, with a button
        p.run.health(BYPASS);
        p.run.health(BLOCKED);
        expect(p.run.recovering());
    }

    private static void hidden() {
        Phone p = new Phone(true, true, false, WITHOUT_SERVER, it -> it.hide = true);
        p.trying(OWN);
        p.run.health(OWN_OK);
        p.run.health(NO_KEY);
        p.waitMs(15_000);
        p.trying(PUBLIC);
        p.run.collected(0);
        p.resting(OWN, "subscription_unreachable");
        p = new Phone(false, false, false, null, it -> it.hide = true);
        p.failed("unclear");
    }

    /** The choice of a country is no wish for another one, nor for the way without a server. */
    private static void country() {
        Phone p = new Phone(true, true, false, null, it -> it.country = it.reserve = true);
        p.run.health(NO_KEY);
        p.trying(PUBLIC);
        p.run.collected(2);
        p.run.fail("no_key");
        p.trying(RESERVE);
        p.run.fail("no_key");
        p.failed("country_silent");
        expect(p.run.mark(WITHOUT_SERVER) == SKIPPED && p.backs == 0);
        p = new Phone(false, false, false, null, it -> it.country = true);
        p.failed("country_silent");
        p = new Phone(true, false, false, null, it -> it.country = true);
        p.run.health(NO_NETWORK);
        p.failed("no_network"); // the country is not to blame
        p = new Phone(true, false, true, null, it -> it.country = true);
        p.run.health(NO_KEY);
        p.failed("allowed_only");
    }

    /** A server with which the chosen services work. It takes longer to find, and nothing else will do. */
    private static void services() {
        Phone p = new Phone(true, true, false, null, it -> it.services = it.reserve = true);
        p.clock += 89_000;
        p.run.tick();
        p.trying(OWN);
        p.clock += 1_001;
        p.run.tick();
        p.trying(PUBLIC);
        p.run.collected(2);
        p.clock += 80_000;
        p.run.tick();
        expect(p.run.running());
        p.run.fail("no_key");
        p.trying(RESERVE);
        p.run.fail("no_key");
        p.failed(AutoWay.SERVICES);
        expect(p.run.mark(WITHOUT_SERVER) == SKIPPED);
    }

    /** A search in one country asks more servers, so it gets more time. The fastest server of all does not. */
    private static void longer() {
        for (boolean country : new boolean[]{true, false}) {
            Phone p = new Phone(false, true, false, null, it -> it.country = country);
            p.trying(PUBLIC);
            p.clock += 60_000;
            p.run.tick();
            expect(p.run.running() == country || !country && p.run.current() != PUBLIC);
            if (!country) continue;
            p.run.collected(150);
            p.trying(PUBLIC);
            p.clock += 45_000;
            p.run.tick();
            p.failed("country_silent");
        }
    }

    /** To another country while a connection works. */
    private static void moves() {
        for (String end : new String[]{"silent", "cancelled", "gone", "consent", "works"}) {
            Phone p = new Phone(false, true, false, null);
            p.run.collected(3);
            p.run.health(PUBLIC_OK);
            p.before = PUBLIC;
            p.country = true;
            p.run.move();
            expect(p.run.moving() && !p.run.recovering());
            p.trying(PUBLIC);
            if (end.equals("cancelled")) expect(p.run.giveUp());
            else if (end.equals("consent")) {
                p.allowed = false;
                p.run.refused();
                p.failed("consent_required");
                expect(p.backs == 0);
                continue;
            } else {
                p.run.collected(1);
                if (end.equals("gone")) p.before = null;
                if (end.equals("works")) p.run.health(PUBLIC_OK);
                else p.run.fail("no_key");
            }
            if (end.equals("gone")) {
                p.failed("country_silent");
                continue;
            }
            p.chosen(PUBLIC); // the new one, or the old one that goes on
            expect(p.backs == (end.equals("works") ? 0 : 1) && p.stops == 0 && !p.run.moving() && !p.run.giveUp());
            p.run.health(PUBLIC_OK);
            expect(p.run.due() == -1);
        }
        // The reason stays known, or the page of the country would call it silent after a lost network.
        for (String code : new String[]{"no_network", "country_silent", ""}) {
            Phone p = new Phone(false, true, false, null);
            p.run.collected(3);
            p.run.health(PUBLIC_OK);
            p.before = PUBLIC;
            p.country = true;
            p.run.move();
            p.run.collected(1);
            if (code.isEmpty()) expect(p.run.giveUp());
            else if (code.equals("no_network")) p.run.health(NO_NETWORK);
            else p.run.fail("no_key");
            p.chosen(PUBLIC);
            expect(p.run.given().equals(code));
        }
        // Not even the first step is possible. The connection stays all the same.
        Phone p = new Phone(false, false);
        p.run.health(BYPASS);
        p.before = WITHOUT_SERVER;
        p.country = true;
        p.run.move();
        p.chosen(WITHOUT_SERVER);
        expect(p.stops == 0 && p.backs == 1);
    }

    /** A way that hides the address gives way by itself only to another one that hides it, while there is any. */
    /** With a wrong date no server passes a test, so nothing else is tried. */
    private static void clock() {
        Phone p = new Phone(true, true);
        p.run.health(report(MINE, "\"why\":\"clock\""));
        expect(p.run.failed() && p.run.reason().equals("clock") && !p.uses.contains(PUBLIC) && !p.uses.contains(WITHOUT_SERVER));
        p = new Phone(true, false);
        p.run.health(OWN_OK);
        p.hides = true;
        p.run.health(NO_KEY);
        p.run.finish("clock"); // of a look at the network
        p.resting(OWN, "clock");
        expect(p.run.resting() && p.run.due() > 1_000);
        p.run.nudge();
        expect(p.run.running() && !p.run.resting());
        p.run.nudge(); // nothing waits
        expect(p.run.running());
    }

    private static void hiding() {
        // Lost: every server has its turn before the way without one, the reserve too.
        Phone p = new Phone(true, true, false, null, it -> it.reserve = true);
        p.run.health(OWN_OK);
        p.hides = true;
        p.run.health(NO_KEY);
        p.waitMs(15_000);
        p.trying(PUBLIC);
        p.run.collected(1);
        p.run.fail("no_key");
        p.trying(RESERVE);
        p.run.fail("no_key");
        p.trying(WITHOUT_SERVER);
        p.waitMs(39_000); // the test beside the closed connection takes longer than a page
        p.trying(WITHOUT_SERVER);
        p.run.health(BYPASS);
        p.chosen(WITHOUT_SERVER);

        // The server has come back while others were tested. It stays, and nobody sees the address.
        p = new Phone(true, false);
        p.run.health(OWN_OK);
        p.hides = true;
        p.run.health(NO_KEY);
        p.waitMs(15_000);
        p.trying(WITHOUT_SERVER);
        p.uses.add(OWN); // the session is still that of the own server
        p.run.returned();
        p.chosen(OWN);
        expect(p.stops == 0);
        p.run.returned(); // nothing to return from
        p.chosen(OWN);

        // Never, when the address has to stay hidden always.
        p = new Phone(true, false);
        p.run.health(OWN_OK);
        p.hides = p.hide = true;
        p.run.health(NO_KEY);
        p.waitMs(15_000);
        p.resting(OWN, "no_key");
        expect(!p.uses.contains(WITHOUT_SERVER));

        // "The fastest" is no wish to do without a server either, while the present one works.
        p = new Phone(false, true);
        p.run.collected(1);
        p.run.health(PUBLIC_OK);
        p.hides = true;
        p.before = PUBLIC;
        p.run.move();
        p.trying(PUBLIC);
        p.run.collected(0);
        p.chosen(PUBLIC);
        expect(p.backs == 1 && !p.uses.contains(WITHOUT_SERVER));

        // Where sites see the phone anyway, the order of a search holds.
        p = new Phone(true, true, false, null, it -> it.reserve = true);
        p.run.health(OWN_OK);
        p.run.health(NO_KEY);
        p.waitMs(15_000);
        p.run.collected(0);
        p.trying(WITHOUT_SERVER);
    }

    /** The ring: every way that is over counts, and those that this person has no use for do not. */
    private static void share() {
        Phone p = new Phone(true, true, false, null, it -> it.reserve = true);
        expect(p.run.behind(0) == 0 && p.run.behind(1) == .25);
        p.run.health(NO_KEY);
        expect(p.run.behind(0) == .25);
        p.waitMs(20_000);
        expect(p.run.share() == .5 && p.run.behind(p.run.share()) == .375);
        p = new Phone(false, false);
        expect(p.run.behind(.5) == .5);
        Progress ring = new Progress();
        p = new Phone(true, true);
        ring.begin();
        expect(ring.step() == Moment.Step.NETWORK && ring.fraction() == 0);
        float last = 0;
        for (int tested = 0; tested <= 10; tested++) {
            ring.look(p.run, false, tested, 10);
            expect(ring.step() == Moment.Step.SERVERS && ring.done() == tested && ring.total() == 10 && ring.fraction() >= last);
            last = ring.fraction();
        }
        ring.look(p.run, true, 10, 10);
        expect(ring.step() == Moment.Step.SITES && ring.total() == 0 && ring.fraction() >= last);
        last = ring.fraction();
        p.run.health(NO_KEY);
        ring.look(p.run, false, 0, 0);
        expect(ring.step() == Moment.Step.SERVERS && ring.fraction() >= last);
        p.run.collected(0);
        p.waitMs(24_999);
        ring.look(p.run, false, 0, 0);
        expect(ring.step() == Moment.Step.SITES && ring.fraction() > .9 && ring.fraction() < 1);
    }

    private static void ownKeysFirst() {
        // Somebody who has just added a key wants to use it, whatever has worked before.
        Phone p = new Phone(true, false, false, WITHOUT_SERVER, it -> it.fresh = true);
        p.trying(OWN);
        p = new Phone(true, false, false, WITHOUT_SERVER);
        p.trying(WITHOUT_SERVER);
        p = new Phone(false, false, false, WITHOUT_SERVER, it -> it.fresh = true);
        p.trying(WITHOUT_SERVER);
    }

    private static void reserve() {
        // First in a network with approved sites only, after the person's own keys.
        Phone p = new Phone(true, true, true, null, it -> it.reserve = true);
        p.trying(OWN);
        p.run.health(NO_KEY);
        p.trying(RESERVE);
        expect(p.downloads == 0);
        p.run.health(OWN_OK);
        p.trying(RESERVE);
        p.run.health(PUBLIC_OK);
        p.chosen(RESERVE);
        // Another server of the reserve is the next step after a loss.
        p.waitMs(70_000);
        p.run.health(LIMITED);
        p.waitMs(15_000);
        p.trying(RESERVE);
        p.run.fail("no_key");
        p.trying(OWN);
        p.run.health(NO_KEY);
        p.trying(PUBLIC);
        p.run.collected(0);
        expect(!p.uses.contains(WITHOUT_SERVER) && p.run.mark(WITHOUT_SERVER) != FAILED);

        // Without a consent or a server in it there is no such step, and in an open network it is the last one.
        p = new Phone(false, false, true, RESERVE, it -> it.reserve = true);
        p.failed("allowed_only");
        p = new Phone(false, true, true, RESERVE);
        p.trying(PUBLIC);
        p = new Phone(false, true, false, RESERVE, it -> it.reserve = true);
        p.trying(PUBLIC);
        p.run.collected(0);
        p.trying(WITHOUT_SERVER);
        p.run.health(BLOCKED);
        p.trying(RESERVE);
        p.waitMs(40_000);
        p.failed("unclear");

        // The answer about the network comes during another step.
        p = new Phone(false, true, false, null, it -> it.reserve = true);
        p.run.collected(0);
        p.trying(WITHOUT_SERVER);
        p.limited = true;
        p.waitMs(250);
        p.trying(RESERVE);
        expect(p.run.mark(WITHOUT_SERVER) == FAILED && p.uses.equals(Arrays.asList(WITHOUT_SERVER, RESERVE)));
        p = new Phone(false, true, false, PUBLIC, it -> it.reserve = true);
        p.trying(PUBLIC);
        p.limited = true;
        p.waitMs(250);
        p.trying(RESERVE);
        p.run.fail("no_key");
        p.trying(PUBLIC); // the rest of the servers that are here
        expect(p.downloads == 2);
        p.run.collected(0);
        p.failed("allowed_only");
        p = new Phone(false, true, false, PUBLIC, it -> it.reserve = true);
        p.limited = true;
        p.waitMs(250);
        p.trying(RESERVE);
        p.allowed = false;
        p.waitMs(1);
        p.failed("consent_required");
    }

    /** A line on which every answer takes seconds, and a network that stops foreign connections after the first kilobytes. */
    private static void hardNetworks() {
        Phone p = new Phone(false, true);
        p.run.collected(9);
        p.waitMs(39_000);
        p.run.patient();
        p.run.patient(); // once
        p.waitMs(35_999);
        p.trying(PUBLIC);
        expect(p.run.share() > .9 && p.run.share() < 1);
        p.waitMs(1);
        p.trying(WITHOUT_SERVER);
        p.run.patient(); // has nothing to test
        p.waitMs(25_000);
        p.failed("unclear");

        // The server answers and no page loads through it. Another stranger's server has its turn while this one goes on.
        p = new Phone(true, true, false, null, it -> it.reserve = true);
        p.run.health(NO_KEY);
        p.run.collected(9);
        p.run.health(PUBLIC_OK);
        p.chosen(PUBLIC);
        for (int hop = 0; hop < 3; hop++) {
            int uses = p.uses.size();
            p.run.health(PUBLIC_CUT);
            p.trying(PUBLIC);
            expect(p.run.hopping() && p.run.recovering());
            p.run.collected(9);
            expect(p.uses.size() == uses + 1);
            p.run.health(PUBLIC_OK);
            p.chosen(PUBLIC);
            expect(!p.run.hopping());
        }
        p.run.health(PUBLIC_CUT); // the network does it to all of them, so the last one stays
        p.chosen(PUBLIC);
        // Nothing better: the way that shows the address and the person's own silent server take no part in it.
        p = new Phone(true, true, false, null, it -> it.reserve = true);
        p.run.health(NO_KEY);
        p.run.collected(9);
        p.run.health(PUBLIC_OK);
        p.run.health(PUBLIC_CUT);
        p.run.collected(0);
        p.trying(RESERVE);
        p.run.fail("no_key");
        p.resting(RESERVE, "no_key"); // the session of the test is always the last way
        expect(!p.uses.contains(WITHOUT_SERVER) && p.rests == 1);
        p.run.health(PUBLIC_OK);
        expect(p.run.due() == -1);
        // The consent is gone meanwhile, or it is the person's own server: that is not our business.
        p = new Phone(true, true);
        p.run.health(OWN_OK);
        p.run.health(report(MINE, "\"real\":12,\"cut\":true"));
        p.chosen(OWN);
    }

    /** Networks where only approved sites open, and where that begins and ends from one minute to the next. */
    private static void approvedOnly() {
        // Every search looks at the network, and every death of a way.
        Phone p = new Phone(false, true, false, null, it -> it.reserve = true);
        expect(p.looks == 1);
        p.run.collected(1);
        p.run.health(PUBLIC_OK);
        expect(!p.run.detour());
        p.waitMs(600_000);
        p.run.health(NO_KEY);
        p.run.health(NO_KEY);
        expect(p.looks == 2);
        // It has begun: the reserve at once, not after a quarter of a minute and a download that cannot succeed.
        p.waitMs(4_000);
        p.chosen(PUBLIC);
        p.limited = true;
        p.waitMs(250);
        p.trying(RESERVE);
        expect(p.downloads == 1);
        p.run.health(PUBLIC_OK);
        p.chosen(RESERVE);
        expect(p.run.detour());

        // The same without a reserve waits as usual.
        p = new Phone(true, true);
        p.run.health(OWN_OK);
        p.limited = true;
        p.run.health(NO_KEY);
        p.waitMs(14_000);
        p.chosen(OWN);

        // A list of this hour spares the download, not the time.
        p = new Phone(false, true, false, null, it -> it.reserve = true);
        p.run.collected(9);
        p.trying(PUBLIC);
        p.limited = true;
        p.waitMs(250);
        p.trying(RESERVE);
    }

    /**
     * The limits are over. The detour hides the address of the phone, so only a server may take its place: an own one, then a
     * fresh public one. Nobody looks at the page when that happens.
     */
    private static void better() {
        for (String end : new String[]{"own", "public", "no list", "dead list", "no own server"}) {
            Phone p = new Phone(!end.equals("no own server"), true, true, null, it -> it.reserve = true);
            if (p.own) p.run.health(NO_KEY);
            p.run.health(PUBLIC_OK);
            p.chosen(RESERVE);
            p.hides = !end.equals("dead list"); // no wish for hiding makes the way without a server better than a server that works
            p.limited = false;
            p.before = RESERVE;
            int looks = p.looks;
            p.run.better();
            expect(p.run.quiet() && p.run.moving() && !p.run.recovering() && p.looks == looks);
            if (p.own) {
                p.trying(OWN);
                if (end.equals("own")) p.run.health(OWN_OK);
                else p.run.fail("no_key");
            }
            if (!end.equals("own")) {
                p.trying(PUBLIC);
                p.run.collected(end.equals("public") || end.equals("dead list") ? 3 : 0);
                if (end.equals("public")) p.run.health(PUBLIC_OK);
                else if (end.equals("dead list")) p.run.fail("no_key");
            }
            boolean back = !end.equals("own") && !end.equals("public");
            p.chosen(end.equals("own") ? OWN : back ? RESERVE : PUBLIC);
            expect(!p.run.quiet() && p.run.detour() == back && p.backs == (back ? 1 : 0) && p.stops == 0);
            expect(!p.uses.contains(WITHOUT_SERVER));
        }
        // An own server that works under limits is the ordinary way already.
        Phone p = new Phone(true, true, true, null);
        p.run.health(OWN_OK);
        expect(p.run.detour());
        p.run.better();
        p.chosen(OWN);
        expect(!p.run.detour() && !p.run.quiet() && p.uses.size() == 1);
        p.run.better(); // nothing to improve
        p.chosen(OWN);
        // After a restart of the process the reserve is still a detour.
        p.run.watch(RESERVE);
        expect(p.run.detour());
        p.run.watch(PUBLIC);
        expect(!p.run.detour());
    }

    /** The first server is a stranger's one, and sites see the second: Cloudflare, or the server of the person. */
    private static void pairs() {
        java.util.Map<String, Object> second = new java.util.LinkedHashMap<>(MINE.nodes.get(0).options);
        second.put(Pairs.BEFORE, LIST.nodes.get(0).options);
        OpenNodes.Node pair = OpenNodes.Node.build(second, "PL DE");
        OpenNodes state = MINE.add(OpenNodes.own(java.util.Collections.singletonList(pair)).ofStrangers()).choose(OpenNodes.Mode.PICKED, pair.key);
        expect(AutoWay.of(state) == PUBLIC && Pairs.chosen(state) && Pairs.ownLater(state, state.nodes.get(state.index())));
        Health works = Health.of(state, Recovery.Phase.WORKS, new OpenNodes.Report("{\"now\":1,\"rows\":[[1,8]],\"real\":20}"), Health.OFF, 1);
        expect(works.state == Health.State.CONNECTED && works.pair && !works.stranger);
        Phone p = new Phone(false, true);
        p.run.collected(1);
        p.run.health(works);
        p.chosen(PUBLIC); // it works, so the search is over
        p.waitMs(600_000);
        p.chosen(PUBLIC);
        expect(p.stops == 0 && p.run.due() == -1);

        // The own half is silent, and the person is asked. The tunnel stays closed meanwhile, see AutoRun.session().
        p = new Phone(true, true);
        p.run.health(works);
        p.chosen(OWN);
    }

    /** The Wi-Fi that closes everything is left. The long rest between two searches in vain belonged to it. */
    private static void another() {
        Phone p = new Phone(false, true);
        p.hide = true;
        p.run.collected(1);
        p.run.health(PUBLIC_OK);
        for (int i = 0; i < 6; i++) {
            while (!p.run.running()) { p.clock += 1_000; p.run.health(BLOCKED); }
            p.run.collected(0);
        }
        expect(p.run.due() == 1_800_000);
        p.run.health(NO_NETWORK);
        p.clock += 5_000;
        p.run.health(NO_NETWORK);
        p.run.health(BLOCKED);
        expect(p.run.resting() && p.run.due() == 15_000);
        p = new Phone(false, true);
        p.hide = true;
        p.run.collected(1);
        p.run.health(PUBLIC_OK);
        for (int i = 0; i < 6; i++) { // tunnels on the way
            while (!p.run.running()) { p.clock += 1_000; p.run.health(BLOCKED); }
            p.run.health(NO_NETWORK);
            expect(p.run.resting() && p.run.due() == 60_000);
        }
        while (!p.run.running()) { p.clock += 1_000; p.run.health(BLOCKED); }
        p.run.collected(0);
        expect(p.run.due() <= 180_000);
    }

    /** From a network with approved sites only to an open one in the middle of a search: the way without a server gets its turn. */
    private static void elsewhere() {
        for (boolean moved : new boolean[]{false, true}) {
            Phone p = new Phone(false, true, true, null);
            p.trying(PUBLIC);
            p.limited = false;
            if (moved) p.run.elsewhere();
            p.run.collected(0);
            expect(p.uses.contains(WITHOUT_SERVER) == moved);
        }
    }

    /** Android has ended the app and started its session again without the window. */
    private static void afterRestart() {
        Phone p = new Phone(true, true, false, null, it -> { });
        p.run.cancel();
        p.stops = 0;
        p.run.watch(PUBLIC);
        p.chosen(PUBLIC);
        expect(p.run.due() == -1);
        p.run.health(Health.OFF);
        p.run.health(PUBLIC_OK);
        expect(p.run.due() == -1);
        p.run.health(NO_KEY);
        p.waitMs(15_000);
        p.trying(PUBLIC);

        p = new Phone(true, false);
        p.run.cancel();
        p.stops = 0;
        p.run.resume();
        p.trying(OWN);
        p.run.health(NO_KEY);
        p.trying(WITHOUT_SERVER);
        p.run.health(BLOCKED);
        p.resting(WITHOUT_SERVER, "bypass_fails"); // a search that nobody sees does not switch the VPN off
        expect(AutoWay.of(OpenNodes.EMPTY) == WITHOUT_SERVER && AutoWay.of(MINE) == OWN && AutoWay.of(OTHERS) == PUBLIC);
        OpenNodes mixed = MINE.add(LIST);
        expect(AutoWay.of(mixed) == OWN && AutoWay.of(mixed.choose(OpenNodes.Mode.PICKED, OTHERS.nodes.get(0).key)) == PUBLIC);
    }

    private static final Health WARP_OK = report(OpenNodes.EMPTY.through(OpenNodes.Node.build(OpenNodesTest.warp(), "WARP")), "\"real\":30");
    private static final Health TOR_OK = report(OpenNodes.EMPTY.through(OpenNodes.TOR), "\"real\":900");

    /** Two ways with a question of their own: WARP before the way without a server, and Tor when nothing else has helped. */
    private static void warpAndTor() {
        expect(TOR_OK.service && TOR_OK.stranger && TOR_OK.server.equals("Tor") && WARP_OK.service && !WARP_OK.stranger);
        Phone p = new Phone(true, true, false, null, phone -> phone.warp = phone.tor = phone.reserve = true);
        p.run.health(NO_KEY);
        p.run.collected(8);
        p.run.health(NO_KEY);
        p.trying(WARP);
        p.run.health(OWN_OK); // still of the session before
        p.trying(WARP);
        p.run.fail("unclear");
        p.trying(WITHOUT_SERVER);
        p.run.health(BLOCKED);
        p.trying(RESERVE);
        p.run.fail("no_key");
        p.trying(TOR);
        expect(p.uses.equals(Arrays.asList(OWN, PUBLIC, WARP, WITHOUT_SERVER, RESERVE, TOR)));
        p.waitMs(200_000);
        p.trying(TOR); // the way is slow, and its start goes on
        p.run.moves();
        p.waitMs(50_000);
        p.run.moves();
        p.waitMs(59_000);
        p.trying(TOR);
        p.run.health(PUBLIC_OK);
        p.trying(TOR);
        p.run.health(TOR_OK);
        p.chosen(TOR);
        expect(p.run.detour()); // a better way is looked for later

        // Every one of them is closed without its own consent, and an answer in the middle of a search opens it.
        p = new Phone(false, false);
        p.trying(WITHOUT_SERVER);
        p.tor = true;
        p.run.health(BLOCKED);
        p.trying(TOR); // the consent to servers of strangers is another one
        p.tor = false;
        p.run.tick();
        p.failed("consent_required");

        // The reason of the usual ways stays, except when the phone itself has to be put right.
        for (String code : new String[]{"unclear", "clock"}) {
            p = new Phone(false, false, false, null, phone -> phone.tor = true);
            p.run.health(BLOCKED);
            p.run.fail(code);
            p.failed(code.equals("clock") ? "clock" : "bypass_fails");
        }

        // WARP cannot promise to hide, so a person who wants that never gets it, and after a server that has hidden the
        // address everything that hides it goes first.
        p = new Phone(true, true, false, null, phone -> phone.warp = phone.tor = phone.hide = true);
        p.run.health(NO_KEY);
        p.run.collected(0);
        p.trying(TOR);
        p = new Phone(true, true, false, null, phone -> phone.warp = phone.tor = phone.hides = true);
        p.run.health(NO_KEY);
        p.run.collected(0);
        p.trying(TOR);
        p.run.fail("unclear");
        p.trying(WARP);
        p.run.fail("unclear");
        p.trying(WITHOUT_SERVER);

        // Neither has servers of a chosen country, and datagrams of WARP do not pass where only approved sites open.
        p = new Phone(true, true, false, null, phone -> phone.warp = phone.tor = phone.country = true);
        p.run.health(NO_KEY);
        p.run.collected(0);
        p.failed("country_silent");
        p = new Phone(true, true, true, null, phone -> phone.warp = phone.tor = true);
        p.run.health(NO_KEY);
        p.run.collected(0);
        p.trying(TOR);

        // What has worked in this network goes first the next time. Tor gets less time then, and another turn at the end.
        p = new Phone(false, true, false, WARP, phone -> phone.warp = true);
        p.trying(WARP);
        p.run.health(WARP_OK);
        p.chosen(WARP);
        expect(!p.run.detour());
        p = new Phone(false, true, false, TOR, phone -> phone.tor = true);
        p.trying(TOR);
        p.waitMs(90_000);
        p.trying(PUBLIC);
        p.run.collected(0);
        p.trying(WITHOUT_SERVER);
        p.run.health(BLOCKED);
        p.trying(TOR);
        p.waitMs(269_000);
        p.trying(TOR);
        p.waitMs(1_000);
        p.failed("bypass_fails");
        expect(p.uses.equals(Arrays.asList(TOR, WITHOUT_SERVER, TOR)));

        // The person has pressed "through Tor" on its page: before everything else, also before a new server of their own.
        p = new Phone(true, true, false, OWN, phone -> { phone.tor = phone.fresh = true; });
        p.run.cancel();
        AutoWay asked = new AutoWay(p, OWN).first(TOR);
        asked.start();
        expect(asked.current() == TOR);
        asked.cancel();
        asked.start();
        expect(asked.current() == OWN); // only once

        // A lost Tor is brought back by the core. Until then other ways have their turn, and the session stays.
        p = new Phone(true, false, false, TOR, phone -> phone.tor = true);
        p.run.health(TOR_OK);
        p.chosen(TOR);
        p.run.health(NO_KEY);
        p.waitMs(15_000);
        p.trying(OWN);
        p.run.health(NO_KEY);
        p.trying(WITHOUT_SERVER);
        p.run.health(BLOCKED);
        p.resting(p.run.chosen(), "bypass_fails");
        // From the detour back to the ordinary way.
        p = new Phone(true, true, false, TOR, phone -> phone.tor = true);
        p.run.health(TOR_OK);
        p.before = TOR;
        p.run.better();
        p.trying(OWN);
        expect(p.run.quiet());
        p.run.fail("no_key");
        p.trying(PUBLIC);
        p.run.collected(0);
        p.chosen(TOR);
        expect(p.run.detour());
    }

    private static void vpnTakenOver() {
        Phone p = new Phone(true, true);
        p.run.health(OWN_OK);
        p.run.health(NO_KEY);
        expect(p.run.recovering());
        p.run.finish("vpn_is_on");
        expect(p.run.failed() && p.run.reason().equals("vpn_is_on") && p.stops == 1 && !p.run.resting() && !p.run.running());

        p = new Phone(false, true);
        p.run.collected(1);
        p.run.health(PUBLIC_OK);
        p.before = PUBLIC;
        p.run.move();
        p.run.finish("vpn_is_on");
        expect(p.run.failed() && p.run.reason().equals("vpn_is_on") && p.backs == 0 && p.stops == 1);
    }

    public static void main(String[] args) {
        origins();
        choices();
        download();
        limits();
        rules();
        changes();
        rememberedBypass();
        stop();
        watch();
        betrayed();
        rests();
        pairs();
        another();
        elsewhere();
        refused();
        recovers();
        hidden();
        country();
        services();
        longer();
        moves();
        share();
        ownKeysFirst();
        reserve();
        hardNetworks();
        approvedOnly();
        better();
        hiding();
        clock();
        afterRestart();
        warpAndTor();
        vpnTakenOver();
        System.out.println("Automatic ways OK");
    }
}
