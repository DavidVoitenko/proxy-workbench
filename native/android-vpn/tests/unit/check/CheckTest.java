// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.check;

import org.proxyworkbench.vpn.check.AddressCheck.Clean;
import org.proxyworkbench.vpn.check.AddressCheck.Leaks;
import org.proxyworkbench.vpn.check.SpeedTest.Level;
import org.proxyworkbench.vpn.state.Json;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Texts;

/** What the page "check the connection" may say about the answers of the core, and what it must not. */
public final class CheckTest {
    private static void expect(boolean ok, String what) { if (!ok) throw new AssertionError(what); }

    private static Clean clean(String fields) { return new Clean(Json.read("{" + fields + "}")); }
    private static Leaks leaks(String fields) { return new Leaks(Json.read("{" + fields + "}")); }

    private static void speed() {
        SpeedTest step = new SpeedTest(Json.read("{\"step\":\"down\",\"now\":31400,\"delay\":52}"));
        expect(!step.done() && step.now == 31.4 && step.delay == 52 && step.level() == null, "A step is no result");
        SpeedTest none = new SpeedTest(Json.read("{\"step\":\"done\",\"bytes\":6}"));
        expect(none.done() && none.level() == null && none.down == 0 && none.up == 0, "Nobody has measured a speed");
        expect(new SpeedTest(Json.read("{}")).level() == null, "A silent core");
        expect(new SpeedTest(Json.read("{\"down\":-5,\"up\":\"fast\"}")).level() == null, "No number");
        double[] edges = {25, 24.9, 6, 5.9, 1, .9};
        Level[] levels = {Level.FAST, Level.GOOD, Level.GOOD, Level.SLOW, Level.SLOW, Level.WEAK};
        for (int i = 0; i < edges.length; i++) expect(SpeedTest.level(edges[i]) == levels[i], "Enough for what: " + edges[i]);
        float before = -1;
        for (double value : new double[]{0, .5, 1, 6, 25, 100, 5000}) {
            float part = SpeedTest.part(value);
            expect(part > before && part <= 1, "The scale grows and ends");
            before = part;
        }
        expect(SpeedTest.digits(48.2).equals("48") && SpeedTest.digits(4.25).startsWith("4"), "Digits");
    }

    private static final String GOOD = "\"country\":\"NL\",\"place\":\"home\",\"known\":\"no\",\"tor\":false,\"lists\":0,\"asked\":3";

    private static void address() {
        expect(clean(GOOD).verdict == Clean.Verdict.CLEAN, "An ordinary address");
        expect(clean(GOOD.replace("home", "center")).verdict == Clean.Verdict.SEEN, "A data centre is seen");
        expect(clean(GOOD.replace("\"no\"", "\"some\"")).verdict == Clean.Verdict.SEEN, "One service of two calls it a VPN");
        expect(clean(GOOD.replace("\"lists\":0", "\"lists\":1")).verdict == Clean.Verdict.LISTED, "On a black list");
        expect(clean(GOOD.replace("false", "true")).verdict == Clean.Verdict.LISTED, "An exit of Tor");
        expect(clean(GOOD.replace("\"home\"", "\"\"")).verdict == Clean.Verdict.QUIET, "Nobody complains, and nobody knows the place");
        expect(clean(GOOD.replace("home", "office")).verdict == Clean.Verdict.QUIET, "A hosting company is often called a company");
        // Silence is never a good word.
        expect(clean("\"code\":\"silent\"").verdict == Clean.Verdict.UNKNOWN && clean("").verdict == Clean.Verdict.UNKNOWN, "Nobody has answered");
        expect(clean(GOOD.replace("\"no\"", "\"\"")).verdict == Clean.Verdict.UNKNOWN, "One service is silent");
        expect(clean(GOOD.replace("\"asked\":3", "\"asked\":1")).verdict == Clean.Verdict.UNKNOWN, "One list says little");
        expect(clean("\"own\":true").verdict == Clean.Verdict.OWN, "Without a server");
        Clean odd = clean("\"country\":\"nowhere\",\"place\":\"castle\",\"known\":7,\"lists\":-4,\"asked\":\"3\",\"tor\":\"no\"");
        expect(odd.country == null && odd.place.isEmpty() && odd.known.isEmpty() && odd.tor == null && odd.lists == 0 && odd.verdict == Clean.Verdict.UNKNOWN, "Unknown words");
    }

    private static final String TIGHT = "\"address\":\"hidden\",\"six\":\"closed\",\"names\":\"hidden\",\"routes\":true,\"everything\":true,\"apart\":0";

    private static void past() {
        expect(leaks(TIGHT).verdict == Leaks.Verdict.NONE, "Nothing goes past");
        for (String name : new String[]{"address", "six", "names"}) {
            expect(leaks(TIGHT.replaceAll("\"" + name + "\":\"\\w+\"", "\"" + name + "\":\"visible\"")).verdict == Leaks.Verdict.OPEN, "A leak of " + name);
            expect(leaks(TIGHT.replaceAll("\"" + name + "\":\"\\w+\"", "\"" + name + "\":\"unknown\"")).verdict == Leaks.Verdict.UNKNOWN, "No answer about " + name);
        }
        expect(leaks(TIGHT.replace("\"routes\":true", "\"routes\":false")).verdict == Leaks.Verdict.OPEN, "Android lets something out");
        expect(leaks(TIGHT.replace("\"routes\":true,", "")).verdict == Leaks.Verdict.NONE, "Android does not tell");
        expect(leaks(TIGHT.replace("\"everything\":true", "\"everything\":false").replace("hidden", "visible")).verdict == Leaks.Verdict.PART, "The person wants it so");
        expect(leaks("").verdict == Leaks.Verdict.UNKNOWN && leaks("\"own\":true").verdict == Leaks.Verdict.OWN, "Silence and no server");
    }

    private static void words() throws Exception {
        for (String language : new String[]{"en", "ru"}) { // the other languages come from the translators
            Texts.use(language);
            for (Level level : Level.values()) expect(level.word().indexOf('_') < 0 && level.advice().indexOf('_') < 0, language + " " + level);
            for (String known : new String[]{"yes", "some", "no", "?"}) for (String place : new String[]{"home", "mobile", "office", "center", "?"}) {
                Clean clean = clean("\"country\":\"NL\",\"other\":\"DE\",\"provider\":\"Example\",\"place\":\"" + place + "\",\"known\":\"" + known + "\",\"lists\":1,\"asked\":3");
                expect((clean.word() + clean.advice() + clean.facts()).indexOf('_') < 0 && clean.facts().split("\n").length == 6, language + clean.facts());
            }
            for (String fields : new String[]{GOOD, GOOD.replace("home", "?"), GOOD.replace("home", "center"), GOOD.replace("false", "true"), "", "\"own\":true"})
                expect((clean(fields).word() + clean(fields).advice()).indexOf('_') < 0, language + fields);
            Leaks chosen = leaks(TIGHT.replace("\"apart\":0", "\"inside\":3"));
            expect(chosen.advice().equals(Lang.t("note_only_apps", 3)) && chosen.facts().contains(Lang.t("apps_only")), language + chosen.facts());
            for (String fields : new String[]{TIGHT, TIGHT.replace(":0", ":3"), TIGHT.replace("closed", "visible"), TIGHT.replace("\"everything\":true", "\"everything\":false"), "", "\"own\":true"}) {
                Leaks leaks = leaks(fields);
                expect((leaks.word() + leaks.advice() + leaks.facts()).indexOf('_') < 0, language + leaks.facts());
            }
        }
    }

    public static void main(String[] arguments) throws Exception {
        Texts.use("en");
        speed();
        address();
        past();
        words();
        System.out.println("CheckTest OK");
    }
}
