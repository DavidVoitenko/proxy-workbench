// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import org.proxyworkbench.vpn.state.Passing.Answer;
import org.proxyworkbench.vpn.state.Passing.Mode;
import org.proxyworkbench.vpn.state.Passing.Place;
import org.proxyworkbench.vpn.state.Passing.Who;

/** When Android Auto, the calls of the phone and the sites of banks go past the VPN, for every mode and every answer. */
public final class PassingTest {
    private static void expect(boolean ok, String message) { if (!ok) throw new AssertionError(message); }

    private static void places() {
        for (Who who : Who.values()) for (Answer answer : Answer.values())
            for (int bits = 0; bits < 16; bits++) {
                boolean everything = (bits & 1) != 0, hide = (bits & 2) != 0, guarded = (bits & 4) != 0, lockdown = (bits & 8) != 0;
                Mode mode = new Mode(everything, hide, guarded ? "TWO" : "ONE", lockdown);
                Place place = Passing.place(who, answer, mode);
                String row = who + " " + answer + " all sites " + everything + ", hide " + hide + ", guarded " + guarded + ", lockdown " + lockdown + ": " + place;
                // Nothing goes past silently where the person has been told that everything uses the VPN.
                if (answer == Answer.NONE && (everything || hide || guarded)) expect(place != Place.PAST, row);
                // A yes from a weaker mode does not count in a stronger one, and a no always counts.
                if (answer == Answer.YES && (hide || guarded)) expect(place == Place.WAITS, row);
                if (answer == Answer.NO) expect(place == Place.INSIDE, row);
                // Outside the VPN Android would close every app, and with "hide" the core shows no site this phone.
                if (who != Who.SITES && lockdown) expect(place != Place.PAST && place != Place.OFFERED, row);
                if (who == Who.SITES && hide) expect(place != Place.PAST && place != Place.OFFERED, row);
                // The main page asks only where a yes would help and takes nothing back that the person has chosen.
                if (place == Place.OFFERED) expect(everything && !hide && !guarded && answer == Answer.NONE, row);
            }
        Mode some = new Mode(false, false, "ONE", false), all = new Mode(true, false, "ONE", false), two = new Mode(true, false, "TWO", false),
            hidden = new Mode(true, true, "ONE", false), locked = new Mode(true, false, "ONE", true);
        for (Who who : Who.values()) {
            expect(Passing.place(who, Answer.NONE, some) == Place.PAST, "By itself with \"only blocked ones\": " + who);
            expect(Passing.place(who, Answer.NONE, all) == Place.OFFERED, "Offered with all sites: " + who);
            expect(Passing.place(who, Answer.YES, all) == Place.PAST, "After a yes: " + who);
            expect(Passing.place(who, Answer.NONE, two) == Place.KEPT && Passing.place(who, Answer.ALWAYS, two) == Place.PAST, "Double: " + who);
        }
        expect(Passing.place(Who.CAR, Answer.ALWAYS, hidden) == Place.PAST && Passing.place(Who.SITES, Answer.ALWAYS, hidden) == Place.WAITS, "Always hide");
        expect(Passing.place(Who.CAR, Answer.ALWAYS, locked) == Place.WAITS && Passing.place(Who.SITES, Answer.YES, locked) == Place.PAST, "Blocked by Android");
        expect(Passing.yes(all) == Answer.YES && Passing.yes(two) == Answer.ALWAYS && Passing.yes(hidden) == Answer.ALWAYS, "The meaning of a yes");
        expect(Answer.of(null) == Answer.NONE && Answer.of("x") == Answer.NONE && Answer.of("ALWAYS") == Answer.ALWAYS, "A saved answer");
    }

    /** Confirmed under Double, weeks later "Always hide my address" is turned on: nobody has been asked about that. */
    private static void exceptions() {
        Mode all = new Mode(true, false, "ONE", false), two = new Mode(true, false, "TWO", false), sealed = new Mode(true, false, "SEALED", false),
            hidden = new Mode(true, true, "ONE", false), both = new Mode(true, true, "TWO", false);
        expect(all.promise().isEmpty() && !all.strict() && two.strict() && hidden.strict(), "What is strong");
        for (Mode given : new Mode[]{two, sealed, hidden, both}) for (Mode now : new Mode[]{all, two, sealed, hidden, both}) {
            Answer counts = Passing.counts(Answer.ALWAYS, given.promise(), now);
            // The same choice, or one of two that were on together. Everything else is a yes that waits.
            boolean holds = given == now || given == both && (now == two || now == hidden);
            expect(counts == (holds ? Answer.ALWAYS : Answer.YES), "Given with " + given.promise() + ", now " + now.promise() + ": " + counts);
            if (now.strict() && !holds) expect(Passing.place(Who.PHONE, counts, now) == Place.WAITS, "It waits: " + now.promise());
        }
        for (Answer answer : new Answer[]{Answer.NONE, Answer.YES, Answer.NO}) expect(Passing.counts(answer, "", hidden) == answer, "Only an exception ends: " + answer);
        expect(Passing.counts(Answer.ALWAYS, "", two) == Answer.YES, "An exception from nothing");
    }

    private static final class Fake implements Passing.Phone {
        final Set<String> installed = new HashSet<>(), own = new HashSet<>(), browsers = new HashSet<>();
        String messages, calls;

        Fake(String... names) { installed.addAll(Arrays.asList(names)); }

        @Override public boolean has(String name) { return installed.contains(name); }
        @Override public boolean builtIn(String name) { return !own.contains(name); }
        @Override public boolean browser(String name) { return browsers.contains(name); }
        @Override public String messages() { return messages; }
        @Override public String calls() { return calls; }
    }

    private static void apps() {
        String car = "com.google.android.projection.gearhead", rcs = "com.google.android.apps.messaging", phone = "com.android.phone";
        Fake usual = new Fake(car, rcs, phone, "com.android.chrome", "org.maker.sms", "org.maker.dialer");
        usual.messages = rcs;
        usual.calls = "org.maker.dialer";
        expect(Passing.apps(Who.CAR, usual).equals(Collections.singleton(car)), "Android Auto");
        // The app for calls of a maker that no list knows is found by its role. The one for SMS without the role is not taken.
        expect(Passing.apps(Who.PHONE, usual).equals(new HashSet<>(Arrays.asList(phone, rcs, "org.maker.dialer"))), "By the role: " + Passing.apps(Who.PHONE, usual));
        expect(Passing.apps(Who.SITES, usual).isEmpty(), "Sites are no apps");
        expect(Passing.apps(Who.CAR, new Fake()).isEmpty() && Passing.apps(Who.PHONE, new Fake()).isEmpty(), "An empty phone");

        Fake odd = new Fake("org.thoughtcrime.securesms", "org.person.sms", "org.maker.browser", "com.whatsapp", "com.android.chrome");
        for (String role : new String[]{"org.thoughtcrime.securesms", "com.whatsapp", "org.person.sms", "org.maker.browser", "org.gone.app", null}) {
            odd.messages = odd.calls = role;
            odd.own.add("org.person.sms");         // the person has installed it
            odd.browsers.add("org.maker.browser"); // and this one came with the phone
            expect(Passing.apps(Who.PHONE, odd).isEmpty(), "Never past the VPN: " + role);
        }
    }

    private static void sites() throws Exception {
        List<String> sites = Passing.sites(new String(Files.readAllBytes(Paths.get(System.getenv("PWB_DIRECT_SITES"))), StandardCharsets.UTF_8));
        for (String host : new String[]{"paypal.com", "www.paypal.com", "wise.com", "dashboard.stripe.com", "www.ebay.com", "etsy.com",
                "sellercentral.amazon.com", "www.upwork.com", "fiverr.com"}) expect(Passing.covers(sites, host), host);
        for (String host : new String[]{"notpaypal.com", "paypal.com.example.org", "amazon.com", "www.amazon.com", "com", "google.com"})
            expect(!Passing.covers(sites, host), host);
        for (String bad : new String[]{"{\"sites\":[]}", "{\"sites\":[\"a b\"]}", "{\"sites\":[\"UPPER.example\"]}", "{}", "[]"}) {
            try { Passing.sites(bad); }
            catch (RuntimeException expected) { continue; }
            throw new AssertionError("Taken: " + bad);
        }
    }

    public static void main(String[] args) throws Exception {
        places();
        exceptions();
        apps();
        sites();
        System.out.println("What goes past the VPN by itself OK");
    }
}
