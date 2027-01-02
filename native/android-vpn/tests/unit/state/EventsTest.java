// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import org.proxyworkbench.vpn.session.Health;

/** "What happened": a day of the VPN as the service tells it, and the list that comes out. */
public final class EventsTest {
    private static final long T = 1_800_000_000_000L;
    private static final String HOME = "network 101", STREET = "network 102", ONE = "a-key-of-one.example", TWO = "a-key-of-two.example";

    private static void expect(boolean ok, String what) { if (!ok) throw new AssertionError(what); }

    private final Events events = Events.read("", T);
    private long now = T;
    private final Events.Facts facts = new Events.Facts();

    private EventsTest() {
        facts.link = HOME;
        facts.kind = Events.Why.WIFI;
    }

    private EventsTest wait(int seconds) {
        now += seconds * 1000L;
        return this;
    }

    private void say(Health.State state, String key, String country, Boolean hidden) {
        facts.state = state;
        facts.key = key;
        facts.country = country;
        facts.seen = country != null;
        facts.hidden = hidden;
        events.step(facts, now);
    }

    private void on(String key, String country) { say(Health.State.CONNECTED, key, country, country == null ? null : true); }

    private void silent() { say(Health.State.SEARCHING, null, null, null); }

    private void none() {
        String link = facts.link;
        facts.link = null;
        say(Health.State.NO_NETWORK, null, null, null);
        facts.link = link;
    }

    private void list(String... wanted) {
        List<String> found = new ArrayList<>();
        for (Events.Event row : events.latest()) found.add(0, (row.at - T) / 1000 + " " + row.toString().split(" ", 2)[1]);
        if (!found.equals(Arrays.asList(wanted))) throw new AssertionError("Expected " + Arrays.asList(wanted) + "\nfound    " + found);
    }

    private static void day() {
        EventsTest d = new EventsTest();
        d.say(Health.State.STARTING, null, null, null);
        d.wait(2).on(ONE, null);
        d.wait(1).on(ONE, "PL");            // the country comes a moment later, and the line gets it
        d.wait(60).on(ONE, "PL");
        d.list("2 CONNECTED NONE PL");
        d.facts.cause = Events.Why.HAND;
        d.wait(10).on(TWO, "FR");
        d.facts.cause = Events.Why.SILENT;
        d.wait(10).silent();
        d.wait(3).on(TWO, "FR");            // a dip that nobody has noticed
        d.list("2 CONNECTED NONE PL", "73 CHANGED HAND FR");
        d.wait(10).silent();                // at 96 seconds
        d.wait(30).on(ONE, "PL");           // nobody has said a word in between
        d.list("2 CONNECTED NONE PL", "73 CHANGED HAND FR", "96 CLOSED NONE", "126 CHANGED SILENT PL");
        d.wait(10).none();
        d.wait(2).none();
        d.facts.link = STREET;
        d.facts.kind = Events.Why.MOBILE;
        d.wait(1).silent();
        d.wait(3).on(ONE, "PL");
        d.list("2 CONNECTED NONE PL", "73 CHANGED HAND FR", "96 CLOSED NONE", "126 CHANGED SILENT PL", "139 NETWORK MOBILE");
        d.wait(8).none();
        d.wait(60).none();                  // an underground station
        d.wait(60).on(ONE, "PL");
        expect(d.events.ended(Events.What.PAUSED, d.wait(5).now), "The end of a session");
        d.list("2 CONNECTED NONE PL", "73 CHANGED HAND FR", "96 CLOSED NONE", "126 CHANGED SILENT PL", "139 NETWORK MOBILE", "150 NO_NETWORK NONE", "270 NETWORK MOBILE", "275 PAUSED NONE");
        expect(!d.events.ended(Events.What.OFF, d.now), "Only once");
    }

    private static void addresses() {
        EventsTest d = new EventsTest();
        d.on(ONE, "PL");
        d.list("0 CONNECTED NONE PL");
        d.wait(5).say(Health.State.CONNECTED, ONE, "PL", false);    // a server at home, and the phone has come home
        d.wait(5).say(Health.State.CONNECTED, ONE, "PL", null);     // nobody can tell for a moment
        d.wait(5).say(Health.State.CONNECTED, ONE, "PL", true);
        d.facts.ordinary = true;
        d.wait(5).say(Health.State.BYPASS, null, null, null);
        d.wait(5).say(Health.State.NO_KEY, null, null, null);
        d.wait(20).say(Health.State.NO_KEY, null, null, null);
        d.wait(5).say(Health.State.BYPASS, null, null, null);
        d.list("0 CONNECTED NONE PL", "5 OPEN NONE", "15 HIDDEN NONE", "20 CHANGED SILENT", "20 OPEN NONE", "25 LOST NONE", "50 WORKS NONE");
    }

    /** The name of an own server says one country, and sites see another one. They are right, as on the main page. */
    private static void claims() {
        EventsTest d = new EventsTest();
        d.facts.state = Health.State.CONNECTED;
        d.facts.key = ONE;
        d.facts.country = "DE";
        d.events.step(d.facts, d.now);
        d.list("0 CONNECTED NONE DE");
        d.wait(2).on(ONE, "PL");
        d.list("0 CONNECTED NONE PL");
        d.wait(60).on(ONE, "FR");           // what has stood there for a minute stays as it was
        d.list("0 CONNECTED NONE PL");
        // If a claimed country drops for 15s and then reconnects with a confirmed country, the initial row is still corrected.
        EventsTest r = new EventsTest();
        r.facts.state = Health.State.CONNECTED;
        r.facts.key = ONE;
        r.facts.country = "DE";
        r.events.step(r.facts, r.now);
        r.wait(10).silent();
        r.wait(15).on(ONE, "PL");
        r.list("0 CONNECTED NONE PL", "10 CLOSED NONE", "25 WORKS NONE");
    }

    /** A loss is written after ten seconds with the time of its beginning. Another network may have come in between. */
    private static void order() {
        EventsTest d = new EventsTest();
        d.on(ONE, "PL");
        d.wait(10).silent();
        d.facts.link = STREET;
        d.facts.kind = Events.Why.MOBILE;
        d.wait(4).silent();
        d.wait(8).silent();
        d.list("0 CONNECTED NONE PL", "10 CLOSED NONE", "14 NETWORK MOBILE");
    }

    /** A television without power for its clock starts years ago. The list of the week must outlive that moment. */
    private static void clock() {
        EventsTest d = new EventsTest();
        d.on(ONE, "PL");
        String saved = d.events.save();
        long before = T - 10 * 365 * 86_400_000L;
        Events again = Events.read(saved, before);
        expect(again.save().equals(saved), "A clock that is not set takes the list away");
        Events.Facts facts = new Events.Facts();
        facts.state = Health.State.CONNECTED;
        facts.key = ONE;
        facts.country = "PL";
        facts.seen = true;
        facts.link = HOME;
        expect(!again.step(facts, before + 1000) && again.save().equals(saved), "A line with a wrong time");
        expect(!again.ended(Events.What.OFF, before + 2000) && again.save().equals(saved), "An end with a wrong time leaves no row");
        expect(again.step(facts, T + 60_000) && again.latest().size() == 2 && again.latest().get(0).what == Events.What.CONNECTED, "The connection comes with the right time");
    }

    /** What stands in the file, and what never does. */
    private static void file() throws Exception {
        EventsTest d = new EventsTest();
        d.on(ONE, "PL");
        d.facts.cause = Events.Why.ROTATE;
        d.wait(9).on(TWO, "FR");
        String saved = d.events.save();
        expect(saved.equals(T + " CONNECTED NONE PL\n" + (T + 9000) + " CHANGED ROTATE FR\n"), saved);
        for (String secret : new String[]{ONE, TWO, HOME, "example"}) expect(!saved.contains(secret), "A name in the file");
        expect(Events.read(saved, d.now).save().equals(saved), "Read again");
        expect(Events.read(saved, T + Events.KEEP_MS + 5000).latest().size() == 1, "Seven days, and the older line leaves");
        expect(Events.read(saved, T + Events.KEEP_MS + 10_000).isEmpty(), "Nothing older stays");
        expect(Events.read("x\n1 CONNECTED\n" + T + " EXPLODED NONE\n" + T + " CONNECTED NONE nowhere\n" + T + " OFF NONE", T).latest().size() == 2, "Damaged lines");
        expect(Events.read((T + 3_600_000) + " OFF NONE", T).isEmpty(), "A clock that was put back");
        d.events.clear();
        d.wait(9).on(TWO, "FR");
        expect(d.events.isEmpty() && d.events.save().isEmpty(), "After the button nothing comes back");
        Texts.use("en");
        EventsTest e = new EventsTest();
        e.on(ONE, "PL");
        expect(e.events.latest().get(0).title().equals("Connected: Poland") && e.events.latest().get(0).more().isEmpty(), "The words");
    }

    private static void most() {
        EventsTest d = new EventsTest();
        for (int i = 0; i < 700; i++) d.wait(20).on(i % 2 == 0 ? ONE : TWO, "PL");
        expect(d.events.latest().size() == Events.MOST, "The list has an end");
    }

    public static void main(String[] args) throws Exception {
        day();
        addresses();
        claims();
        order();
        clock();
        file();
        most();
        System.out.println("What happened OK");
    }
}
