// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.function.Consumer;
import org.proxyworkbench.vpn.search.AutoWay.Way;
import org.proxyworkbench.vpn.state.Moment.Facts;
import org.proxyworkbench.vpn.state.Moment.Now;
import org.proxyworkbench.vpn.state.Moment.State;
import org.proxyworkbench.vpn.state.Trouble.Help;
import org.proxyworkbench.vpn.state.Trouble.Reason;
import org.proxyworkbench.vpn.search.AutoWay;
import org.proxyworkbench.vpn.search.Countries;
import org.proxyworkbench.vpn.servers.Flag;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.OpenNodesTest;
import org.proxyworkbench.vpn.session.Exit;
import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.session.Rate;
import org.proxyworkbench.vpn.session.Recovery;

/** What the pages of the phone say: the main page, the countries, the reason of a failure and the two graphs. */
public final class MomentTest {
    private static void expect(boolean ok, String what) { if (!ok) throw new AssertionError(what); }

    private static String flag(String code) { return Flag.draw(code); }

    private static final OpenNodes MINE = OpenNodes.EMPTY.add(OpenNodes.parse("trojan://x@one.example:1#" + "DE-1 Home"));
    private static final OpenNodes OTHERS = OpenNodes.EMPTY.add(OpenNodes.parse("trojan://x@two.example:1#NL-2").ofStrangers());

    /** A phone whose search does what the test says. */
    private static final class Phone implements AutoWay.Phone {
        boolean own, others, country;
        Way session;
        long clock;
        @Override public boolean ownKeys() { return own; }
        @Override public boolean freshKeys() { return false; }
        @Override public boolean strangersAllowed() { return others; }
        @Override public boolean limited() { return false; }
        @Override public boolean hide() { return false; }
        @Override public String wish() { return country ? "country_silent" : null; }
        @Override public boolean reserve() { return false; }
        @Override public boolean warp() { return false; }
        @Override public boolean tor() { return false; }
        @Override public void look() { }
        @Override public boolean hides() { return false; }
        @Override public Way session() { return session; }
        @Override public Way back() { return session; }
        @Override public void use(Way way) { }
        @Override public void collect() { }
        @Override public void stop() { }
        @Override public void rest() { }
        @Override public long now() { return clock; }
    }

    private static Health health(OpenNodes nodes, Recovery.Phase phase, String fields, Health before) {
        return Health.of(nodes, phase, fields == null ? null : new OpenNodes.Report("{\"now\":0,\"rows\":[]," + fields + "}"), before, 100);
    }

    private static Health works(OpenNodes nodes, String fields) { return health(nodes, Recovery.Phase.WORKS, fields, Health.OFF); }

    private static Now now(Consumer<Facts> change) {
        Facts facts = new Facts();
        facts.search = new AutoWay(new Phone());
        change.accept(facts);
        Now now = Moment.at(facts);
        expect((now.state == State.FAILED) == (now.reason != null) || now.state == State.CONNECTED, "Only a failure has a reason");
        expect((now.reason == null) == now.help.isEmpty() && now.help.size() <= 4, "One to four buttons");
        expect((now.step != null) == (now.state == State.SEARCHING || now.state == State.WEAK), "Only a search has steps");
        return now;
    }

    private static void states() {
        expect(now(f -> { }).state == State.OFF, "At rest");
        expect(now(f -> f.starting = true).state == State.SEARCHING, "The window of Android is a part of the search");
        Health own = works(MINE, "\"real\":120"), stranger = works(OTHERS, "\"real\":900,\"cut\":true"), bare = works(OpenNodes.EMPTY, "\"real\":15,\"sites\":[[0,15]]");
        Now now = now(f -> { f.on = true; f.health = own; f.nodes = MINE; });
        expect(now.state == State.CONNECTED && now.server.equals("DE-1 Home") && now.country.equals("DE") && now.ms == 120 && now.since == 100, "An own server");
        expect(!now.hidden && !now.serverless && !now.others && !now.cut, "Nobody has looked at the address yet");
        now = now(f -> { f.on = true; f.health = own; f.nodes = MINE; f.exit = new Exit("US", "192.0.2.1", true); });
        expect(now.hidden && now.country.equals("US") && now.exit.address.equals("192.0.2.1"), "What sites see says more than the name");
        expect(!now(f -> { f.on = true; f.health = own; f.nodes = MINE; f.exit = new Exit("US", "192.0.2.1", null); }).hidden, "Nobody has compared the addresses yet");
        expect(!now(f -> { f.on = true; f.health = own; f.nodes = MINE; f.exit = new Exit("DE", "192.0.2.1", false); }).hidden, "A server at home");
        expect(!now(f -> { f.on = true; f.health = own; f.nodes = MINE.rules(false, false); f.exit = new Exit("US", "192.0.2.1", true); }).hidden, "Only blocked sites see the server");
        now = now(f -> { f.on = true; f.health = stranger; f.nodes = OTHERS; });
        expect(now.others && now.cut && now.server == null && now.country == null, "A stranger's server has no name here, and its title proves no country");
        now = now(f -> { f.on = true; f.health = bare; f.exit = new Exit("NL", "192.0.2.1", true); });
        expect(now.state == State.CONNECTED && now.serverless && !now.hidden && now.country == null && now.server == null, "Without a server nothing is hidden");
        now = now(f -> { f.on = true; f.health = own; f.nodes = MINE; f.unmet = Reason.SERVICES_SILENT; });
        expect(now.state == State.CONNECTED && now.reason == Reason.SERVICES_SILENT && now.help.equals(Arrays.asList(Help.ANY_SERVER, Help.RETRY)), "No server for the services, and the connection goes on");
        now = now(f -> { f.on = true; f.health = own; f.nodes = MINE; f.unmet = Reason.SITE_SILENT; });
        expect(now.reason == Reason.SITE_SILENT && now.help.equals(Arrays.asList(Help.OWN_SERVER, Help.RETRY)), "No server for the site");
        now = now(f -> { f.on = true; f.health = own; f.nodes = MINE; f.missed = "NL"; f.wanted = null; });
        expect(now.state == State.CONNECTED && now.reason == Reason.COUNTRY_SILENT && now.help.equals(Arrays.asList(Help.FASTEST, Help.RETRY)), "The move was in vain, and the page says so");

        now = now(f -> { f.on = true; f.health = own; f.nodes = MINE; f.doubled = f.kept = true; });
        expect(now.state == State.CONNECTED && now.reason == Reason.PAIR_KEPT && now.help.equals(Collections.singletonList(Help.RETRY)), "No other pair was found, and the page says so");
        expect(now(f -> { f.on = true; f.health = own; f.nodes = MINE; f.kept = true; f.missed = "NL"; }).reason == Reason.COUNTRY_SILENT, "The country says more");

        // A connection that has worked is weak, and one that has not is a search.
        Health lost = health(MINE, Recovery.Phase.CHECKING, null, own), begun = health(MINE, Recovery.Phase.CHECKING, null, Health.OFF);
        expect(now(f -> { f.on = true; f.health = lost; }).state == State.WEAK, "Lost");
        expect(now(f -> { f.on = true; f.health = begun; }).state == State.SEARCHING, "Begun");
        Health away = health(MINE, Recovery.Phase.WAITING, null, own);
        expect(now(f -> { f.on = true; f.health = away; f.changing = true; }).state == State.WEAK, "From Wi-Fi to mobile data");
        now = now(f -> { f.on = true; f.health = away; });
        expect(now.state == State.FAILED && now.reason == Reason.NO_NETWORK && now.help.get(0) == Help.OTHER_NETWORK, "No network");

        expect(now(f -> { f.on = true; f.pool = Recovery.Phase.WORKS; f.health = Health.OFF; }).state == State.CONNECTED, "The private pool");
        expect(now(f -> { f.on = true; f.pool = Recovery.Phase.CHECKING; }).state == State.SEARCHING, "The private pool begins");
        expect(now(f -> { f.on = true; f.pool = Recovery.Phase.HELD; }).state == State.FAILED, "The private pool ends");
        expect(now(f -> f.readable = false).help.equals(Collections.singletonList(Help.RESET)), "Damaged");
        now = now(f -> f.refused = true);
        expect(now.reason == Reason.NOT_ALLOWED && now.help.get(0) == Help.RETRY, "No permission");
        expect(now(f -> { f.refused = f.locked = true; }).help.get(0) == Help.SETTINGS, "No permission again");
        expect(now(f -> f.ended = true).reason == Reason.ENDED, "Android has ended it");
        AutoWay vain = new AutoWay(new Phone());
        vain.start();
        if (vain.running()) vain.finish("no_key");
        expect(now(f -> { f.ended = true; f.search = vain; }).reason == Trouble.of(vain.reason()), "A search after that end has a reason of its own");
        // "Always hide my address": the core has closed itself. The first line is about this server, whatever a search says.
        for (String why : new String[]{"unproven", "visible"}) {
            Health shut = Health.of(MINE.hide(true), Recovery.Phase.FAILED, new OpenNodes.Report("{\"now\":-1,\"rows\":null,\"why\":\"" + why + "\"}"), Health.OFF, 1);
            expect(!shut.good() && !shut.ordinary, "Nothing is open " + why);
            now = now(f -> { f.on = true; f.health = shut; f.nodes = MINE.hide(true); });
            expect(now.state == State.FAILED && now.reason == (why.equals("visible") ? Reason.VISIBLE : Reason.UNPROVEN) && !now.help.contains(Help.TRUST) && !now.hidden, why);
            now = now(f -> { f.on = f.mine = true; f.health = shut; f.nodes = MINE.hide(true); });
            expect(now.reason == (why.equals("visible") ? Reason.VISIBLE : Reason.UNPROVEN_OWN), "Only what nobody knows is a question");
        }
        Health waits = Health.of(MINE.hide(true), Recovery.Phase.WORKS, new OpenNodes.Report("{\"now\":0,\"rows\":null,\"real\":30,\"proving\":true}"), Health.OFF, 1);
        expect(waits.busy() && !waits.good(), "Not connected before the comparison");
        now = now(f -> { f.on = f.proving = true; f.health = waits; f.nodes = MINE.hide(true); });
        expect(now.state == State.SEARCHING && now.proving, "The page says what it waits for");

        AutoWay pairs = new AutoWay(new Phone());
        pairs.start();
        pairs.finish("no_pair");
        now = now(f -> { f.nodes = MINE; f.doubled = f.others = true; f.search = pairs; });
        expect(now.reason == Reason.NO_PAIR && now.help.contains(Help.ONE_SERVER), "Two servers were not found, and the person decides about one");
        now = now(f -> { f.nodes = MINE; f.doubled = f.asks = f.others = true; f.search = pairs; });
        expect(now.reason == Reason.OWN_SILENT && !now.help.contains(Help.ONE_SERVER), "The own half is silent: one question, and it is about a stranger's server");
    }

    /** A person with a server is asked before one of a stranger is taken, so the page neither blames the others nor hides the question. */
    private static void asks() {
        AutoWay vain = new AutoWay(new Phone());
        vain.start();
        if (vain.running()) vain.finish("no_key");
        for (Consumer<Facts> silent : Arrays.<Consumer<Facts>>asList(f -> f.search = vain, f -> { f.on = true; f.health = works(MINE, "\"why\":\"keys\""); },
                f -> { f.on = true; f.health = works(MINE, "\"why\":\"unclear\""); f.wanted = "DE"; })) {
            Now now = now(f -> { f.nodes = MINE; f.asks = true; silent.accept(f); });
            expect(now.state == State.FAILED && now.reason == Reason.OWN_SILENT && now.help.equals(Arrays.asList(Help.ALLOW_OTHERS, Help.RETRY, Help.OWN_SERVER)), "Only the own server was tried");
            expect(now(f -> { f.nodes = MINE; f.others = true; silent.accept(f); }).reason != Reason.OWN_SILENT, "All of them were tried");
        }
        Health own = works(MINE, "\"real\":120");
        Now now = now(f -> { f.on = f.asks = true; f.unmet = Reason.SERVICES_SILENT; f.health = own; f.nodes = MINE; });
        expect(now.reason == Reason.SERVICES_SILENT && now.help.equals(Arrays.asList(Help.ALLOW_OTHERS, Help.ANY_SERVER, Help.RETRY)), "Another person's server may serve them");
        now = now(f -> { f.on = f.asks = true; f.health = own; f.nodes = MINE; f.missed = "NL"; });
        expect(now.reason == Reason.COUNTRY_SILENT && now.help.equals(Arrays.asList(Help.ALLOW_OTHERS, Help.FASTEST, Help.RETRY)), "Or be in that country");
        Health offline = works(MINE, "\"why\":\"offline\"");
        now = now(f -> { f.on = f.asks = true; f.health = offline; f.nodes = MINE; });
        expect(now.reason == Reason.NO_INTERNET && !now.help.contains(Help.ALLOW_OTHERS), "Nobody's server helps without the internet");
        expect(now(f -> f.asks = f.refused = true).help.equals(Arrays.asList(Help.RETRY, Help.SETTINGS)), "Nor without the permission");
    }

    private static void searches() {
        Phone phone = new Phone();
        phone.others = phone.own = true;
        AutoWay run = new AutoWay(phone);
        run.start();
        Progress ring = new Progress();
        ring.look(run, false, 12, 80);
        Now now = now(f -> { f.search = run; f.progress = ring; f.nodes = MINE; });
        expect(now.state == State.SEARCHING && now.step == Moment.Step.SERVERS && now.done == 12 && now.total == 80 && now.fraction > 0, "12 of 80");
        // The session of another country still works while the search looks for a new one.
        Health works = works(MINE, "\"real\":120");
        expect(now(f -> { f.search = run; f.on = true; f.health = works; f.nodes = MINE; }).state == State.SEARCHING, "On the way to another country");
        // A better way than a detour is tried without a word: the page shows the connection that goes on.
        Now calm = now(f -> { f.search = run; f.on = f.quiet = true; f.health = works; f.nodes = MINE; });
        expect(calm.state == State.CONNECTED && calm.country.equals("DE") && calm.reason == null, "The detour goes on");
        run.finish("no_key");
        now = now(f -> { f.search = run; f.others = true; f.nodes = MINE; });
        expect(now.state == State.FAILED && now.reason == Reason.SERVERS_SILENT && now.help.equals(Arrays.asList(Help.RETRY, Help.OTHER_NETWORK, Help.OWN_SERVER)), "Silent");
        expect(now(f -> { f.search = run; f.ended = true; f.nodes = MINE; }).reason == Reason.SERVERS_SILENT, "An older session that Android has ended is no reason any more");

        // The country says more than the last server that was asked.
        phone.session = Way.PUBLIC;
        run.watch(Way.PUBLIC);
        phone.country = true;
        run.finish("country_silent");
        Health silent = works(OTHERS, "\"why\":\"keys\"");
        now = now(f -> { f.search = run; f.on = true; f.health = silent; f.nodes = OTHERS; f.wanted = "NL"; f.others = true; });
        expect(now.state == State.FAILED && now.reason == Reason.COUNTRY_SILENT && now.help.equals(Arrays.asList(Help.FASTEST, Help.RETRY, Help.OWN_SERVER)), "The country is silent");
        expect(now.on && !now(f -> f.refused = true).on, "The big button switches off what is still on");

        // So do the countries that the person has left out, while the lost connection keeps everything closed. But not without the internet.
        phone.country = false;
        run.watch(Way.PUBLIC);
        run.finish(AutoWay.AWAY);
        Health offline = works(OTHERS, "\"why\":\"offline\"");
        now = now(f -> { f.search = run; f.on = true; f.health = silent; f.nodes = OTHERS; f.others = true; });
        expect(now.state == State.FAILED && now.reason == Reason.AVOIDED && now.help.get(0) == Help.COUNTRIES, "Nobody is left outside of these countries");
        expect(now(f -> { f.search = run; f.on = true; f.health = offline; f.nodes = OTHERS; f.others = true; }).reason == Reason.NO_INTERNET, "The network comes first");
    }

    /** The page of a cafe comes before every server, also when Android finds it later than the search. */
    private static void portals() {
        Health works = works(MINE, "\"real\":30"), dead = works(MINE, "\"why\":\"keys\""), begun = health(MINE, Recovery.Phase.CHECKING, null, Health.OFF);
        for (Health bad : Arrays.asList(dead, begun, health(MINE, Recovery.Phase.CHECKING, null, works))) {
            Now now = now(f -> { f.on = true; f.portal = true; f.nodes = MINE; f.health = bad; });
            expect(now.state == State.FAILED && now.reason == Reason.SIGN_IN && now.help.get(0) == Help.SIGN_IN, "Sign-in with the VPN on: " + bad.state);
        }
        expect(now(f -> { f.on = true; f.portal = true; f.nodes = MINE; f.health = works; }).state == State.CONNECTED, "A connection that works needs none");
        expect(now(f -> f.portal = true).state == State.OFF, "And without a press nothing is wrong");
        for (String code : new String[]{"no_key", "unclear", "no_internet", "allowed_only", "bypass_fails", "subscription_unreachable", "country_silent"})
            expect(Trouble.portal(code), code);
        for (String code : new String[]{"no_network", "vpn_is_on", "refused", "stopped", "not_saved", "unreadable"}) expect(!Trouble.portal(code), code);
        for (Reason reason : Reason.values()) for (int bits = 0; bits < 8; bits++) {
            List<Help> help = Trouble.help(reason, (bits & 1) > 0, (bits & 2) > 0, (bits & 4) > 0);
            Help bright = Trouble.bright(reason, help);
            expect(bright == Help.RETRY || help.contains(bright), "The big button is one of its helps: " + reason);
            for (Help answer : Trouble.answers(reason, help)) expect(answer != bright && help.contains(answer), "Answers of " + reason);
            expect(bright == Help.RETRY || !help.contains(Help.RETRY) || Trouble.answers(reason, help).contains(Help.RETRY), "Trying again stays in sight: " + reason);
        }
        // Trying again changes nothing here: this one thing puts it right.
        expect(Trouble.bright(Reason.DAMAGED, Trouble.help(Reason.DAMAGED, false, true, false)) == Help.RESET, "What cannot be read goes");
        expect(Trouble.bright(Reason.OTHER_VPN, Trouble.help(Reason.OTHER_VPN, false, true, false)) == Help.SETTINGS, "Another VPN");
        expect(Trouble.bright(Reason.NO_NETWORK, Trouble.help(Reason.NO_NETWORK, false, true, false)) == Help.OTHER_NETWORK, "No network");
        expect(Trouble.bright(Reason.NOT_ALLOWED, Trouble.help(Reason.NOT_ALLOWED, false, true, true)) == Help.SETTINGS, "Android gave no window");
        expect(Trouble.bright(Reason.NOT_ALLOWED, Trouble.help(Reason.NOT_ALLOWED, false, true, false)) == Help.RETRY, "The first no");
        // The sentence asks, so the answers stand in sight, and nothing weaker is the big button.
        expect(Trouble.answers(Reason.UNPROVEN_OWN, Trouble.help(Reason.UNPROVEN_OWN, false, true, false)).equals(Arrays.asList(Help.TRUST, Help.WAIT)), "Yes or no");
        expect(Trouble.answers(Reason.NO_PAIR, Trouble.help(Reason.NO_PAIR, false, true, false)).contains(Help.ONE_SERVER)
            && Trouble.bright(Reason.NO_PAIR, Trouble.help(Reason.NO_PAIR, false, true, false)) == Help.RETRY, "One server is never the big button");
        expect(Trouble.of("consent_required") == Reason.CONSENT && Trouble.help(Reason.CONSENT, false, false, false).get(0) == Help.ALLOW_OTHERS, "A missing yes is no connection that ended");
        List<Help> only = Trouble.help(Reason.ONLY_APPROVED, false, true, false);
        expect(!only.contains(Help.RETRY) && Trouble.bright(Reason.ONLY_APPROVED, only) == only.get(0), "Only approved never shows Retry");
    }

    private static void troubles() {
        for (String network : new String[]{"no_network", "network_changed", "no_internet", "sign_in", "clock"}) expect(!Trouble.servers(network), network);
        expect(Trouble.help(Reason.CLOCK, true, false, false).equals(Arrays.asList(Help.DATE, Help.RETRY)), "A wrong date");
        for (String server : new String[]{"no_key", "unclear", "allowed_only", "country_silent", "blocked"}) expect(Trouble.servers(server), server);
        for (String code : new String[]{"no_network", "network_changed", "no_internet", "allowed_only", "country_silent", AutoWay.SERVICES, AutoWay.SITE, "no_key", "subscription_unreachable",
                "bypass_fails", "vpn_is_on", "refused", "stopped", "consent_required", "not_saved", "unreadable", "no_pair", "unproven", "visible", AutoWay.AWAY})
            expect(Trouble.of(code) != Reason.UNKNOWN, "No reason for " + code);
        for (Health.State state : new Health.State[]{Health.State.NO_NETWORK, Health.State.NO_INTERNET, Health.State.ALLOWED_ONLY, Health.State.NO_KEY, Health.State.BYPASS_FAILS})
            expect(Trouble.of(state.name().toLowerCase(java.util.Locale.ROOT)) != Reason.UNKNOWN, "No reason for " + state);
        for (Reason reason : Reason.values()) for (int bits = 0; bits < 8; bits++) {
            boolean country = (bits & 1) > 0, others = (bits & 2) > 0;
            List<Help> help = Trouble.help(reason, country, others, (bits & 4) > 0);
            expect(!help.isEmpty() && help.size() <= 3 && new java.util.HashSet<>(help).size() == help.size(), "Buttons of " + reason);
            boolean server = Arrays.asList(Reason.ONLY_APPROVED, Reason.COUNTRY_SILENT, Reason.SERVICES_SILENT, Reason.SITE_SILENT, Reason.AVOIDED, Reason.SERVERS_SILENT, Reason.OWN_SILENT, Reason.BLOCKED, Reason.UNKNOWN).contains(reason);
            expect(server == (help.get(help.size() - 1) == Help.OWN_SERVER) && server == help.contains(Help.OWN_SERVER), "Where a server can help, one's own is the last way: " + reason);
            expect(!others || !help.contains(Help.ALLOW_OTHERS), "The consent is there already");
            expect(country || reason == Reason.COUNTRY_SILENT || !help.contains(Help.FASTEST), "No country to give up");
        }
        expect(Trouble.help(Reason.UNKNOWN, false, false, false).equals(Arrays.asList(Help.ALLOW_OTHERS, Help.RETRY, Help.OWN_SERVER)), "Nothing to connect with");
    }

    private static void countries() throws Exception {
        for (String language : new String[]{"en", "ru"}) {
            java.util.Map<String, String> texts = Texts.load(language);
            Lang.use(texts::get);
            List<Countries.Server> servers = new ArrayList<>();
            for (Object[] row : new Object[][]{{"NL", false, 250}, {"NL", false, 0}, {"NL", false, 120}, {"DE", false, 900}, {"FI", false, 0}, {"AT", false, 0},
                    {null, false, 50}, {null, true, 0}, {"US", true, 0}, {"DE", false, 1000}})
                servers.add(new Countries.Server((String) row[0], (Boolean) row[1], (Integer) row[2]));
            List<Countries.Country> list = Countries.list(servers, "DE");
            StringBuilder order = new StringBuilder();
            for (Countries.Country row : list) order.append(row.code).append(row.servers).append(row.chosen ? "!" : "").append(' ');
            // Own, fast, slow, and the unknown ones by their name in this language.
            expect(order.toString().equals("US1 NL3 DE2! AT1 FI1 "), language + " " + order);
            expect(list.get(1).ms == 120 && list.get(1).speed() == Countries.Speed.FAST && list.get(1).flag.equals(flag("NL")), "The best of them");
            expect(list.get(0).own && !list.get(1).own && list.get(0).speed().word().isEmpty() && !list.get(2).speed().word().isEmpty(), "Words");
            expect(list.get(1).name().equals(language.equals("en") ? "Netherlands" : "Нидерланды"), list.get(1).name());
            expect(Countries.elsewhere(servers) == 2 && Countries.list(Collections.emptyList(), null).isEmpty(), "Elsewhere");
        }
        expect("NL".equals(Flag.code(flag("NL") + " x")) && "DE".equals(Flag.code("Frankfurt 2")) && Flag.code("Home") == null, "Codes");
        expect("DE".equals(Flag.code(flag("EU") + " DE-1")) && Flag.code(flag("EU")) == null && flag("EU").equals(Flag.of(flag("EU"))), "The European Union is no country");
    }

    private static void rates() {
        Lang.use(name -> name.equals("language_code") ? "ru" : name.equals("rate_mbit") ? "%1$s Мбит/с" : null);
        Rate rate = new Rate();
        expect(!rate.known() && rate.peak() == 1 && rate.down().length == Rate.SIZE, "Before the first sample");
        rate.sample(5_000_000, 1_000_000, 1_000);
        expect(rate.known() && rate.peak() == 1, "The first one is only a beginning");
        rate.sample(7_400_000, 1_050_000, 2_000);
        expect(rate.down()[Rate.SIZE - 1] == 2_400_000 && rate.up()[Rate.SIZE - 1] == 50_000 && rate.peak() == 2_400_000, "A second");
        // 2 400 000 bytes in a second are 19.2 megabits, and 50 000 are 0.4.
        expect(rate.downText().equals("19\u00A0Мбит/с") && rate.upText().equals("0,4\u00A0Мбит/с"), rate.downText() + rate.upText());
        for (long[] row : new long[][]{{125_000, 10}, {1_250_000, 100}, {12_500_000, 1000}}) {
            Rate other = new Rate();
            other.sample(0, 0, 1_000);
            other.sample(row[0], 0, 2_000);
            String words = other.downText();
            expect(words.equals(row[1] < 100 ? "1,0\u00A0Мбит/с" : row[1] / 10 + "\u00A0Мбит/с") && other.upText().equals("0\u00A0Мбит/с"), words);
        }
        rate.sample(7_400_000, 1_050_000, 4_000);
        expect(rate.down()[Rate.SIZE - 1] == 0 && rate.down()[Rate.SIZE - 2] == 2_400_000, "Newest last");
        rate.sample(100, 100, 5_000);
        expect(rate.peak() == 2_400_000 && rate.known(), "The counter has begun again");
        for (int i = 1; i <= Rate.SIZE; i++) rate.sample(100, 100, 5_000 + i * 1_000);
        expect(rate.peak() == 1, "Only the last ones");
        rate.sample(-1, -1, 90_000);
        expect(!rate.known(), "A phone without counters");
    }

    /** A hotel asks for a sign-in on its own page. The search follows by itself, so the page offers that first. */
    private static void signIn() {
        expect(Trouble.of("sign_in") == Trouble.Reason.SIGN_IN, "sign-in");
        expect(Trouble.kept(Trouble.Reason.PREVIOUS_SILENT).isEmpty() && Trouble.kept(Trouble.Reason.AVOIDED).get(0) == Trouble.Help.COUNTRIES, "while another connection goes on");
        expect(Trouble.help(Trouble.Reason.SIGN_IN, true, false, false).get(0) == Trouble.Help.SIGN_IN && Trouble.help(Trouble.Reason.SIGN_IN, false, true, true).contains(Trouble.Help.RETRY), "help for a sign-in");
    }

    /** WARP and Tor are offered where the usual ways have failed, each with a question of its own. */
    private static void moreWays() {
        AutoWay failed = new AutoWay(new Phone());
        failed.start();
        failed.finish("no_key");
        Now now = now(f -> { f.search = failed; f.others = true; f.tor = f.warp = true; });
        expect(now.help.equals(Arrays.asList(Help.RETRY, Help.TOR, Help.WARP, Help.OTHER_NETWORK)), "Both ways " + now.help);
        expect(now(f -> { f.search = failed; f.others = true; f.tor = true; }).help.equals(Arrays.asList(Help.RETRY, Help.TOR, Help.OTHER_NETWORK, Help.OWN_SERVER)), "Only Tor");
        expect(now(f -> { f.search = failed; f.tor = true; }).help.subList(0, 3).equals(Arrays.asList(Help.ALLOW_OTHERS, Help.RETRY, Help.TOR)), "The other question first");
        expect(!now(f -> { f.search = failed; f.others = true; f.tor = f.warp = true; f.wanted = "DE"; }).help.contains(Help.TOR), "Neither has a country");
        expect(!now(f -> { f.search = failed; f.others = true; f.warp = true; f.nodes = MINE.hide(true); }).help.contains(Help.WARP), "WARP does not promise to hide");
        for (Reason reason : Reason.values()) {
            List<Help> help = Trouble.offered(Trouble.help(reason, false, true, false), reason, true, true);
            boolean network = reason == Reason.SERVERS_SILENT || reason == Reason.BLOCKED || reason == Reason.UNKNOWN || reason == Reason.ONLY_APPROVED;
            expect(help.contains(Help.TOR) == network && help.size() <= 4, "Tor helps against a filter only: " + reason);
        }
        expect(Trouble.of(Trouble.code("clock")) == Reason.CLOCK && Trouble.code("offline").equals("no_internet") && Trouble.code("tor_stuck").equals("unclear")
            && Trouble.code("allowed_only").equals("allowed_only"), "Words of the core");
        // What carries the traffic now is said by name.
        OpenNodes tor = OpenNodes.EMPTY.through(OpenNodes.TOR), warp = OpenNodes.EMPTY.through(OpenNodes.Node.build(OpenNodesTest.warp(), "WARP"));
        Health through = works(tor, "\"real\":900");
        now = now(f -> { f.on = true; f.nodes = tor; f.health = through; f.exit = new Exit(null, "192.0.2.1", true); });
        expect(now.service == Way.TOR && now.others && now.hidden && now.server == null && now.country == null, "Tor");
        Health other = works(warp, "\"real\":90");
        now = now(f -> { f.on = true; f.nodes = warp; f.health = other; });
        expect(now.service == Way.WARP && !now.others && !now.hidden && now.server.equals("WARP"), "WARP");
        expect(now(f -> { f.on = true; f.nodes = MINE; f.health = works(MINE, "\"real\":120"); }).service == null, "A server is no such way");
    }

    public static void main(String[] args) throws Exception {
        moreWays();
        signIn();
        states();
        asks();
        searches();
        troubles();
        portals();
        countries();
        rates();
        System.out.println("The model of the pages OK");
    }
}
