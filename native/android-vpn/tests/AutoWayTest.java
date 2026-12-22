// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import org.proxyworkbench.vpn.AutoWay.Way;
import static org.proxyworkbench.vpn.AutoWay.Way.*;
import static org.proxyworkbench.vpn.AutoWay.Mark.*;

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
    private static final Health BYPASS = report(OpenNodes.EMPTY, "\"real\":15,\"sites\":[[0,15]]");
    private static final Health BLOCKED = report(OpenNodes.EMPTY, "\"why\":\"blocked\"");
    private static final Health NO_KEY = report(MINE, "\"why\":\"keys\"");
    private static final Health LIMITED = report(MINE, "\"why\":\"allowed_only\"");
    private static final Health NO_NETWORK = Health.of(MINE, Recovery.Phase.WAITING, null, OWN_OK, 2);

    private static final class Phone implements AutoWay.Phone {
        final AutoWay run;
        final List<Way> uses = new ArrayList<>();
        long clock;
        boolean own, allowed, limited;
        int stops, downloads;

        Phone(boolean own, boolean allowed, boolean limited, Way last) {
            this.own = own;
            this.allowed = allowed;
            this.limited = limited;
            run = new AutoWay(this, last);
            run.start();
        }

        Phone(boolean own, boolean allowed) { this(own, allowed, false, null); }

        @Override public boolean ownKeys() { return own; }
        @Override public boolean strangersAllowed() { return allowed; }
        @Override public boolean limited() { return limited; }
        @Override public void collect() { expect(allowed); downloads++; }
        @Override public void stop() { stops++; }
        @Override public long now() { return clock; }
        @Override public void use(Way way) {
            expect(way != OWN || own);
            expect(way != WITHOUT_SERVER || !limited);
            expect(way != PUBLIC || allowed);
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

        p = new Phone(false, true);
        expect(p.run.mark(OWN) == SKIPPED && p.downloads == 1);
        p.run.health(OWN_OK);
        p.trying(WITHOUT_SERVER);
        p.run.health(BYPASS);
        p.run.collected(8); // too late
        p.chosen(WITHOUT_SERVER);
        expect(p.uses.equals(Arrays.asList(WITHOUT_SERVER)) && p.stops == 0);
        p.run.cancel();
        p.own = true;
        p.run.start();
        p.trying(WITHOUT_SERVER); // remembered, even though a key is now present
        p.run.health(BLOCKED);
        p.trying(OWN);
        p.run.health(NO_KEY);
        p.trying(PUBLIC);
        expect(p.downloads == 2);
    }

    private static void download() {
        for (boolean early : new boolean[]{true, false}) {
            for (int count : new int[]{-1, 0, 3}) {
                Phone p = new Phone(true, true);
                p.run.health(NO_KEY);
                p.trying(WITHOUT_SERVER);
                expect(p.run.mark(OWN) == FAILED && p.downloads == 1);
                if (early) p.run.collected(count);
                p.trying(WITHOUT_SERVER);
                p.run.health(BLOCKED);
                if (!early) {
                    p.run.health(BLOCKED);
                    p.run.health(PUBLIC_OK);
                    p.trying(PUBLIC);
                    expect(p.uses.size() == 2);
                    p.run.collected(count);
                }
                expect(p.run.mark(WITHOUT_SERVER) == FAILED && p.downloads == 1);
                p.run.collected(9);
                if (count <= 0) {
                    p.failed("subscription_unreachable");
                    expect(p.uses.size() == 2 && p.run.mark(PUBLIC) == FAILED);
                } else {
                    p.trying(PUBLIC);
                    expect(p.uses.equals(Arrays.asList(OWN, WITHOUT_SERVER, PUBLIC)) && p.stops == 0);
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
        }
    }

    private static void limits() {
        Phone p = new Phone(true, true);
        p.waitMs(19_999);
        p.trying(OWN);
        p.waitMs(1);
        p.trying(WITHOUT_SERVER);
        p.waitMs(14_999);
        p.run.collected(7);
        p.trying(WITHOUT_SERVER);
        p.waitMs(1);
        p.trying(PUBLIC);
        p.waitMs(39_999);
        p.trying(PUBLIC);
        p.clock++;
        p.run.health(PUBLIC_OK); // late, even if the timer has not run yet
        p.failed("unclear");
        for (Way way : Way.values()) expect(p.run.mark(way) == FAILED);
        p.waitMs(120_000);
        p.failed("unclear");

        p = new Phone(false, true);
        p.waitMs(15_000);
        p.waitMs(40_000); // download itself has not returned
        p.run.collected(6);
        p.failed("subscription_unreachable");
        expect(p.uses.size() == 1);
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
        expect(p.downloads == 1 && p.run.mark(WITHOUT_SERVER) == SKIPPED);
        p.run.collected(3);
        p.run.health(PUBLIC_OK);
        p.chosen(PUBLIC);
        p.allowed = false;
        p.waitMs(1);
        p.failed("consent_required");

        p = new Phone(true, true);
        p.run.health(LIMITED);
        p.trying(PUBLIC);
        expect(p.run.mark(WITHOUT_SERVER) == SKIPPED);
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
        p.run.health(BLOCKED);
        p.failed("bypass_fails");
        expect(p.uses.size() == 1);
    }

    private static void changes() {
        Phone p = new Phone(false, true);
        p.allowed = false;
        p.run.refused();
        p.run.collected(7);
        p.allowed = true;
        p.run.health(BLOCKED);
        p.trying(PUBLIC);
        expect(p.downloads == 2 && p.uses.size() == 1);
        p.allowed = false;
        p.run.collected(9);
        p.failed("consent_required");

        p = new Phone(false, true);
        p.run.collected(2);
        p.limited = true;
        p.waitMs(1);
        p.trying(PUBLIC);
        expect(p.downloads == 2 && p.uses.size() == 1);
        p.run.collected(2);
        p.run.health(PUBLIC_OK);
        p.chosen(PUBLIC);

        p = new Phone(false, true);
        p.run.health(LIMITED);
        p.trying(PUBLIC);
        expect(p.downloads == 2);
        p.run.collected(0);
        p.failed("allowed_only");
    }

    private static void rememberedBypass() {
        Phone p = new Phone(true, true, false, WITHOUT_SERVER);
        p.run.collected(3);
        p.run.health(BLOCKED);
        p.trying(OWN);
        p.run.health(LIMITED);
        p.trying(PUBLIC);
        expect(p.downloads == 2 && p.uses.size() == 2);
        p.run.collected(1);
        p.run.health(PUBLIC_OK);
        p.chosen(PUBLIC);
    }

    private static void stop() {
        for (boolean cancel : new boolean[]{true, false}) {
            for (int step = 0; step < 4; step++) {
                Phone p = new Phone(true, true);
                if (step > 0) p.run.health(NO_KEY);
                if (step > 1) p.run.health(BLOCKED);
                if (step > 2) p.run.collected(6);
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
        p.trying(WITHOUT_SERVER);
        expect(p.run.mark(OWN) == FAILED);
        p.run.health(BYPASS);
        p.run.health(BLOCKED);
        p.waitMs(59_999);
        p.chosen(WITHOUT_SERVER);
        p.waitMs(1);
        p.trying(PUBLIC);
        p.run.collected(1);
        p.run.health(PUBLIC_OK);
        p.chosen(PUBLIC);
        p.waitMs(60_000);
        p.run.health(NO_KEY);
        p.waitMs(15_000);
        p.trying(OWN);
        expect(p.uses.equals(Arrays.asList(OWN, WITHOUT_SERVER, PUBLIC, OWN)) && p.stops == 0);

        p = new Phone(false, false);
        p.run.health(BYPASS);
        p.run.health(BLOCKED);
        p.waitMs(15_000);
        p.failed("bypass_fails");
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
        System.out.println("Automatic ways OK");
    }
}
