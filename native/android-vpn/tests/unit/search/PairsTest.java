// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.proxyworkbench.vpn.servers.Flag;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.session.Exit;
import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.session.Recovery;
import org.proxyworkbench.vpn.state.Json;
import org.proxyworkbench.vpn.state.Moment;
import org.proxyworkbench.vpn.state.Texts;
import org.proxyworkbench.vpn.state.Trouble;

/** Which server may stand where, and how a found pair becomes a saved choice. */
public final class PairsTest {
    private static final java.util.function.Function<OpenNodes.Node, Pairs.Met> NEW = node -> Pairs.Met.NEVER;

    private static void expect(boolean ok, String message) { if (!ok) throw new AssertionError(message); }

    private static OpenNodes.Node node(String json, String name) { return OpenNodes.Node.build(Json.read(json), name); }

    private static OpenNodes.Node vless(int number, String country) {
        return node("{\"type\":\"vless\",\"server\":\"9.10." + number / 250 + "." + (1 + number % 250) + "\",\"port\":443,\"uuid\":\"u" + number + "\",\"tls\":true}", country);
    }

    /** The table of TestSecondServerIsSealed in engine/double_test.go. */
    private static void sealed() {
        Object[][] rows = {{"{\"type\":\"trojan\"}", true, true}, {"{\"type\":\"anytls\"}", true, true}, {"{\"type\":\"vless\"}", false, false},
            {"{\"type\":\"vless\",\"encryption\":\"none\"}", false, false}, {"{\"type\":\"vless\",\"encryption\":\"mlkem768x25519plus.native.1rtt.x\"}", true, true},
            {"{\"type\":\"vless\",\"tls\":true}", true, true}, {"{\"type\":\"vless\",\"tls\":true,\"network\":\"kcp\"}", false, false},
            {"{\"type\":\"vless\",\"tls\":true,\"alpn\":[\"h3\",\"h2\"]}", false, false}, {"{\"type\":\"vless\",\"tls\":true,\"ech-opts\":{\"enable\":true}}", false, false},
            {"{\"type\":\"vless\",\"tls\":true,\"xhttp-opts\":{\"download-settings\":{\"server\":\"a.b\"}}}", false, false},
            {"{\"type\":\"vless\",\"tls\":true,\"reality-opts\":{\"public-key\":\"x\"}}", true, true},
            {"{\"type\":\"vless\",\"reality-opts\":{\"public-key\":\"\"}}", false, false}, {"{\"type\":\"vmess\",\"cipher\":\"none\",\"reality-opts\":{\"public-key\":\"\"}}", false, false}, {"{\"type\":\"ss\",\"cipher\":\"aes-256-gcm\"}", false, true},
            {"{\"type\":\"ss\",\"cipher\":\"none\"}", false, false}, {"{\"type\":\"vmess\",\"cipher\":\"auto\"}", false, true}, {"{\"type\":\"vmess\",\"cipher\":\"zero\"}", false, false},
            {"{\"type\":\"vmess\",\"cipher\":\"NONE\"}", false, false}, {"{\"type\":\"vmess\",\"cipher\":\"Zero\"}", false, false},
            {"{\"type\":\"ss\",\"cipher\":\"DUMMY\"}", false, false}, {"{\"type\":\"ss\",\"cipher\":\"Plain\"}", false, false}, {"{\"type\":\"ss\"}", false, false},
            {"{\"type\":\"socks5\"}", false, false}, {"{\"type\":\"http\"}", false, false}, {"{\"type\":\"http\",\"tls\":true}", true, true},
            {"{\"type\":\"hysteria2\"}", false, false}, {"{\"type\":\"wireguard\"}", false, false}};
        for (Object[] row : rows) {
            Map<String, Object> item = Json.read((String) row[0]);
            expect(Pairs.sealed(item, false) == (Boolean) row[1] && Pairs.sealed(item, true) == (Boolean) row[2], "sealed " + row[0]);
        }
    }

    private static List<String> names(Pairs.Quest quest, List<?> places) {
        List<String> names = new ArrayList<>();
        for (Object place : places) names.add(quest.list.nodes.get(((Long) place).intValue()).name.replaceAll(" \\(\\d+\\)", ""));
        return names;
    }

    private static void roles() {
        List<OpenNodes.Node> strangers = new ArrayList<>();
        for (int i = 0; i < 400; i++) strangers.add(vless(i, i % 4 == 0 ? "JP" : i % 4 == 1 ? "PL" : i % 4 == 2 ? "DE" : "x"));
        for (int i = 0; i < 20; i++) strangers.add(node("{\"type\":\"ss\",\"server\":\"10.9.0." + (1 + i) + "\",\"port\":1,\"cipher\":\"aes-256-gcm\",\"password\":\"p" + i + "\"}", "SE"));
        java.util.function.Function<OpenNodes.Node, String> place = node -> node.name.length() == 2 ? node.name : null;
        Pairs.Quest any = Pairs.quest(Collections.emptyList(), strangers, true, null, null, place, node -> false, NEW);
        Set<Object> both = new HashSet<>(any.firsts());
        both.retainAll(any.seconds());
        expect(any.possible && both.isEmpty() && any.firsts().size() > 40 && any.seconds().size() > 150, "every server has one place " + any.firsts().size() + " " + any.seconds().size());
        expect(names(any, any.firsts()).contains("SE") && !names(any, any.seconds()).contains("SE"), "whoever reads along may only be the first");
        // The same server never changes its place, or the second one would have heard from this phone in an earlier search.
        Set<String> firsts = new HashSet<>();
        for (Object at : any.firsts()) firsts.add(any.list.nodes.get(((Long) at).intValue()).key);
        List<OpenNodes.Node> other = new ArrayList<>(strangers.subList(100, 420));
        Collections.reverse(other);
        Pairs.Quest later = Pairs.quest(Collections.emptyList(), other, true, null, null, place, node -> false, NEW);
        for (Object at : later.seconds()) expect(!firsts.contains(later.list.nodes.get(((Long) at).intValue()).key), "a first server became a second one");

        Pairs.Quest japan = Pairs.quest(Collections.emptyList(), strangers, true, "PL", "JP", place, node -> false, NEW);
        List<String> seconds = names(japan, japan.seconds()), before = names(japan, japan.firsts());
        expect(seconds.get(0).equals("JP") && !seconds.contains("PL") && !seconds.contains("DE") && seconds.contains("x"), "the country of the second one " + new HashSet<>(seconds));
        expect(before.get(0).equals("PL") && !before.contains("JP") && !before.contains("DE"), "the country of the first one " + new HashSet<>(before));
        expect(japan.request.get("From").equals("PL") && japan.request.get("To").equals("JP"), "the engine has to prove both");
    }

    private static void own() {
        List<OpenNodes.Node> strangers = new ArrayList<>();
        for (int i = 0; i < 60; i++) strangers.add(vless(i, "JP"));
        OpenNodes.Node server = node("{\"type\":\"ss\",\"server\":\"192.0.2.1\",\"port\":1,\"cipher\":\"aes-256-gcm\",\"password\":\"mine\"}", "mine"),
            proxy = node("{\"type\":\"socks5\",\"server\":\"192.0.2.2\",\"port\":1,\"username\":\"a\",\"password\":\"b\"}", "bought"), second = vless(900, "mine too");
        java.util.function.Function<OpenNodes.Node, String> place = node -> null;
        Pairs.Quest quest = Pairs.quest(Collections.singletonList(server), strangers, true, null, null, place, node -> false, NEW);
        expect(names(quest, quest.seconds()).equals(Collections.singletonList("mine")) && !quest.firsts().isEmpty() && !Json.list(quest.request, "Own").isEmpty(), "the own server is the second one");
        quest = Pairs.quest(Collections.singletonList(server), strangers, false, null, null, place, node -> false, NEW);
        expect(names(quest, quest.firsts()).equals(Collections.singletonList("mine")) && quest.seconds().size() > 30, "or the first one when the person wants that");
        // Without encryption the first server would read the addresses of the sites on their way to this one.
        quest = Pairs.quest(Collections.singletonList(proxy), strangers, true, null, null, place, node -> false, NEW);
        expect(names(quest, quest.firsts()).equals(Collections.singletonList("bought")) && !names(quest, quest.seconds()).contains("bought"), "a plain proxy is only the first one");
        quest = Pairs.quest(Arrays.asList(server, second), Collections.emptyList(), true, null, null, place, node -> false, NEW);
        expect(quest.possible && quest.firsts().size() == 1 && quest.seconds().size() == 1, "two own servers need no stranger");
        expect(!Pairs.quest(Collections.singletonList(server), Collections.emptyList(), true, null, null, place, node -> false, NEW).possible, "one alone is no pair");
        quest = Pairs.quest(Collections.singletonList(server), strangers, true, null, null, place, node -> node.name.equals("mine"), NEW);
        expect(quest.possible && !names(quest, quest.seconds()).contains("mine"), "a silent own server gives way to strangers");
        // Several servers of the person and no stranger, whichever place the person has chosen for them.
        List<OpenNodes.Node> several = Arrays.asList(server, proxy, second, vless(901, "third"));
        for (boolean later : new boolean[]{true, false}) for (int count = 2; count <= several.size(); count++) {
            quest = Pairs.quest(several.subList(0, count), Collections.emptyList(), later, null, null, place, node -> false, NEW);
            expect(quest.possible && quest.firsts().size() + quest.seconds().size() == count && !names(quest, quest.seconds()).contains("bought"), "own servers alone " + later + " " + count);
        }
        quest = Pairs.quest(Arrays.asList(second, vless(901, "third")), Collections.emptyList(), false, null, "JP", node -> node.name.equals("third") ? "JP" : "PL", node -> false, NEW);
        expect(names(quest, quest.seconds()).equals(Collections.singletonList("third")), "the own server of the wanted country is the one that sites see");
    }

    /** Whoever has just had a test connection from this phone knows its address, so others come second before it. */
    private static void heard() {
        List<OpenNodes.Node> strangers = new ArrayList<>();
        for (int i = 0; i < 100; i++) strangers.add(vless(i, i < 40 ? "told" : i < 80 ? "used" : "new"));
        Pairs.Quest quest = Pairs.quest(Collections.emptyList(), strangers, true, null, null, node -> null, node -> false, node -> node.name.startsWith("told") ? Pairs.Met.TESTED : node.name.startsWith("used") ? Pairs.Met.USED : Pairs.Met.NEVER);
        List<String> seconds = names(quest, quest.seconds());
        expect(seconds.indexOf("told") > seconds.lastIndexOf("new") && seconds.contains("new") && names(quest, quest.firsts()).contains("told"), "servers of an earlier test come last " + seconds);
        expect(!seconds.contains("used") && names(quest, quest.firsts()).contains("used"), "whoever has carried the traffic of this phone became the second server " + seconds);
    }

    /** Which servers hear from this phone itself, and what stays of that after a restart. */
    private static void contacted() {
        List<OpenNodes.Node> strangers = new ArrayList<>();
        for (int i = 0; i < 60; i++) strangers.add(vless(i, "x"));
        OpenNodes.Node server = node("{\"type\":\"ss\",\"server\":\"192.0.2.1\",\"port\":1,\"cipher\":\"aes-256-gcm\",\"password\":\"mine\"}", "mine");
        OpenNodes list = OpenNodes.strangers(strangers);
        expect(Pairs.contacts(list, null).size() == 60 && Pairs.contacts(OpenNodes.of(Collections.singletonList(server)), null).isEmpty(), "a test of many, and never a server of the person");
        Pairs.Quest quest = Pairs.quest(Collections.singletonList(server), strangers, false, null, null, node -> null, node -> false, NEW);
        expect(quest.firsts().size() == 1 && Pairs.contacts(quest.list, quest).isEmpty(), "only the server of the person is asked directly");
        quest = Pairs.quest(Collections.emptyList(), strangers, true, null, null, node -> null, node -> false, NEW);
        List<String> told = Pairs.contacts(quest.list, quest);
        expect(told.size() == quest.firsts().size() && !told.contains(quest.list.nodes.get(((Long) quest.seconds().get(0)).intValue()).key), "second servers have heard nothing in a search");
        OpenNodes pair = Pairs.choice(OpenNodes.EMPTY, quest, Collections.singletonList(new Pairs.Found(0, quest.list.nodes.size() - 1, 1, "PL", "JP")), true);
        expect(Pairs.contacts(pair, null).equals(Collections.singletonList(quest.list.nodes.get(0).key)), "nor in a session");

        // The core has to know which names come from a list: they must not lead into the home of the person.
        Map<String, Object> asked = Json.read(text(Pairs.mark(quest.list.request(true, Collections.emptyList()), quest, null, true)));
        expect(Json.list(asked, "Strangers").size() == quest.list.nodes.size(), "every server of a list is a stranger's");
        Pairs.Quest half = Pairs.quest(Collections.singletonList(server), strangers, true, null, null, node -> null, node -> false, NEW);
        List<?> marked = Json.list(Json.read(text(Pairs.mark(half.list.request(true, Collections.emptyList()), half, null, true))), "Strangers");
        expect(marked.size() == half.list.nodes.size() - 1 && !marked.contains(half.seconds().get(0)), "all but the one of the person");
        OpenNodes ending = Pairs.choice(OpenNodes.EMPTY.add(OpenNodes.own(Collections.singletonList(server))), half,
            Collections.singletonList(new Pairs.Found(((Long) half.firsts().get(0)).intValue(), ((Long) half.seconds().get(0)).intValue(), 1, "PL", "JP")), true);
        Map<String, Object> session = Json.object(Json.read(text(Pairs.mark(ending.request(false, Collections.emptyList()), null, ending, true))).get("Double"));
        long at = ending.index();
        expect(Json.list(session, "Own").contains(at) && Json.list(session, "Open").contains(at), "a free first server in front of an own one");

        // The country of the second server may be chosen later, and then a first one of the last search could take that place.
        Set<String> memory = Pairs.signs(Pairs.remember(Pairs.remember("", told, 4000), Collections.singletonList(strangers.get(0).key), 4000));
        List<OpenNodes.Node> japan = new ArrayList<>();
        for (OpenNodes.Node node : strangers) japan.add(OpenNodes.Node.build(node.options, memory.contains(Pairs.sign(node.key)) ? "told" : "new"));
        quest = Pairs.quest(Collections.emptyList(), japan, true, null, "JP", node -> "JP", node -> false, node -> memory.contains(Pairs.sign(node.key)) ? Pairs.Met.TESTED : Pairs.Met.NEVER);
        List<String> seconds = names(quest, quest.seconds());
        expect(seconds.size() == 60 && seconds.contains("told") && seconds.indexOf("told") > seconds.lastIndexOf("new"), "whoever has heard from this phone comes last " + seconds);

        String saved = "";
        for (OpenNodes.Node node : strangers) saved = Pairs.remember(saved, Collections.singletonList(node.key), 50);
        expect(Pairs.signs(saved).size() == 50 && saved.startsWith(Pairs.sign(strangers.get(59).key)) && !Pairs.signs(saved).contains(Pairs.sign(strangers.get(0).key)), "the oldest ones go");
        expect(Pairs.signs("").isEmpty() && Pairs.remember(saved, Collections.emptyList(), 50).equals(saved) && saved.matches("[0-9a-f ]+"), "a part of a hash and nothing else");
    }

    private static String text(byte[] framed) {
        expect(ByteBuffer.wrap(framed).getInt() == framed.length - 4, "the length of the frame");
        return new String(framed, 4, framed.length - 4, StandardCharsets.US_ASCII);
    }

    private static void choice() throws Exception {
        List<OpenNodes.Node> strangers = Arrays.asList(vless(1, "one"), vless(2, "two"), vless(3, "three"), vless(4, "four"));
        OpenNodes.Node server = node("{\"type\":\"ss\",\"server\":\"192.0.2.1\",\"port\":1,\"cipher\":\"aes-256-gcm\",\"password\":\"mine\"}", "mine");
        OpenNodes state = OpenNodes.of(Collections.singletonList(server)).hide(true);
        Pairs.Quest quest = Pairs.quest(Collections.emptyList(), strangers, true, null, null, node -> null, node -> false, NEW);
        int last = quest.list.nodes.size() - 1;
        List<Pairs.Found> found = Pairs.found(Json.list(Json.read("{\"pairs\":[{\"first\":0,\"second\":" + last + ",\"ms\":300,\"from\":\"PL\",\"to\":\"JP\"},{\"first\":1,\"second\":2,\"ms\":400,\"from\":\"DE\",\"to\":\"SE\"},"
            + "{\"first\":1,\"second\":2,\"ms\":400,\"from\":\"??\",\"to\":\"SE\"}]}"), "pairs"));
        expect(found.size() == 2, "a pair without two countries is not shown");
        OpenNodes next = Pairs.choice(state, quest, found, true);
        expect(Pairs.chosen(next) && next.nodes.size() == 3 && next.strangers.size() == 2 && next.hide && next.everything, "two pairs beside the own server");
        OpenNodes.Node used = next.nodes.get(next.index());
        expect(Arrays.equals(Pairs.codes(used.name), new String[]{"PL", "JP"}) && Flag.code(used.name).equals("JP"), "sites see the second country: " + used.name);
        expect(Pairs.route(Pairs.codes(used.name), null) == null, "an old country is not a measurement");
        expect(Pairs.route(Pairs.codes(used.name), new Exit("PL", "192.0.2.1", true)) == null, "both servers now in one country");
        expect(Pairs.route(Pairs.codes(used.name), new Exit("JP", "192.0.2.1", false)) == null, "the phone is visible");
        expect(Arrays.equals(Pairs.route(Pairs.codes(used.name), new Exit("SE", "192.0.2.1", null)), new String[]{"PL", "SE"}), "show the current exit even without a direct comparison");
        expect(Pairs.choice(state, quest, found, true, Collections.singleton(used.key)).picked.equals(next.nodes.get(2).key), "another pair must actually differ");
        expect(Pairs.choice(state, quest, found.subList(0, 1), true, Collections.singleton(used.key)) == null,
            "offered the current pair as a replacement");
        Texts.use("ru");
        expect(Flag.plain(used.name).equals("Польша → Япония"), Flag.plain(used.name));
        Texts.use("en");
        expect(Pairs.halves(used).get(0).key.equals(quest.list.nodes.get(0).key) && Pairs.halves(used).get(1).key.equals(quest.list.nodes.get(last).key), "the halves");
        OpenNodes.Node spare = next.nodes.get(2);
        expect(Pairs.publicContact(next, spare).equals(Pairs.halves(spare).get(0).key), "the reserve has its own first server");
        expect(Pairs.publicContact(next, server) == null, "never record a personal server");
        Set<String> exits = Pairs.secondHosts(next);
        Pairs.Quest moved = Pairs.quest(Collections.emptyList(), strangers, true, "JP", null, n -> "JP", n -> false, NEW, exits);
        for (Object at : moved.firsts())
            expect(!exits.contains(moved.list.nodes.get(((Long) at).intValue()).options.get("server")), "a change of country contacted a second server directly");
        expect(!exits.isEmpty() && !moved.firsts().isEmpty(), "other servers are still available");
        expect(OpenNodes.restore(next.save()).nodes.get(next.index()).key.equals(used.key), "saved and read again");
        expect(Pairs.without(next).nodes.size() == 1 && Pairs.choice(next, quest, found.subList(1, 2), true).nodes.size() == 2, "a new search takes the place of the old one");

        expect(AutoWay.candidates(next, true).nodes.isEmpty() && AutoWay.candidates(next, false).nodes.size() == 1, "a pair takes no part in the search for one server");
        expect(Pairs.forget(next, quest.list.nodes.get(1).key).nodes.size() == 2 && Pairs.forget(next, quest.list.nodes.get(0).key).mode == OpenNodes.Mode.AUTO, "a deleted server is in no pair either");

        Map<String, Object> request = Json.read(text(Pairs.mark(next.request(false, Collections.emptyList()), null, next, false)));
        expect(request.containsKey("Double") && ((List<?>) request.get("Nodes")).size() == 3, "a session with a pair uses nothing else");
        expect(Json.object(Json.list(request, "Nodes").get(next.index())).containsKey(Pairs.BEFORE), "both halves reach the core");
        // A saved pair and its reserves must not leak into a restart after permission was withdrawn.
        for (OpenNodes saved : Arrays.asList(next, next.choose(OpenNodes.Mode.AUTO, null))) {
            OpenNodes reopened = OpenNodes.restore(saved.save());
            byte[] frame = reopened.request(false, Collections.emptyList(), null, "", false, false, false, false, Collections.emptyMap());
            List<?> entries = Json.list(Json.read(text(Pairs.mark(frame, null, reopened, true))), "Nodes");
            expect(entries.size() == 3 && !Json.object(entries.get(0)).isEmpty(), "the own server keeps its position");
            expect(Json.object(entries.get(1)).isEmpty() && Json.object(entries.get(2)).isEmpty(), "no consent for a public pair or reserve");
        }
        // The level is what counts, whatever was saved before it was chosen.
        for (OpenNodes old : new OpenNodes[]{state, OpenNodes.EMPTY, state.choose(OpenNodes.Mode.PICKED, server.key)})
            expect(Json.read(text(Pairs.mark(old.request(false, Collections.emptyList()), null, old, true))).containsKey("Double"), "one server would pass for two");
        byte[] plain = state.request(false, Collections.emptyList());
        expect(Pairs.mark(plain, null, state, false) == plain && Pairs.mark(plain, null, null, true) == plain, "an ordinary session and an ordinary check stay as they are");
        expect(Json.object(Json.read(text(Pairs.mark(quest.list.request(true, Collections.emptyList()), quest, null, true))).get("Double")).containsKey("Entries"), "a search");

        // The password of the own server is in no list, so the core may let it be the second one.
        Pairs.Quest mine = Pairs.quest(Collections.singletonList(server), strangers, true, null, null, node -> null, node -> false, NEW);
        OpenNodes with = Pairs.choice(state, mine, Collections.singletonList(new Pairs.Found(0, ((Long) mine.seconds().get(0)).intValue(), 1, "PL", "JP")), true);
        expect(Json.list(Json.object(Json.read(text(Pairs.mark(with.request(false, Collections.emptyList()), null, with, true))).get("Double")), "Own").equals(Collections.singletonList((long) with.index())), "own second");
        // A bought proxy behind TLS, with a stranger in front of it.
        OpenNodes.Node secure = node("{\"type\":\"http\",\"server\":\"192.0.2.9\",\"port\":1,\"username\":\"a\",\"password\":\"b\",\"tls\":true,\"skip-cert-verify\":true}", "bought");
        mine = Pairs.quest(Collections.singletonList(secure), strangers, true, null, null, node -> null, node -> false, NEW);
        with = Pairs.choice(OpenNodes.of(Collections.singletonList(secure)), mine, Collections.singletonList(new Pairs.Found(0, ((Long) mine.seconds().get(0)).intValue(), 1, "PL", "JP")), true);
        expect(with.nodes.size() == 2 && !with.nodes.get(with.index()).proxy() && !with.nodes.get(with.index()).unverified() && with.settled(with.picked) == with
            && OpenNodes.restore(with.save()).strangers.contains(with.picked), "a proxy as the second one");
        try {
            node("{\"type\":\"trojan\",\"server\":\"a.b\",\"port\":1,\"password\":\"x\",\"via\":{\"type\":\"trojan\",\"server\":\"a.b\",\"port\":1,\"password\":\"x\",\"via\":{\"type\":\"trojan\",\"server\":\"a.b\",\"port\":1,\"password\":\"x\"}}}", "");
            throw new AssertionError("a chain without an end");
        } catch (OpenNodes.Failure refused) { /* as it should be */ }
    }

    /** Any list can use the name of a pair, and a file can hold two servers that nobody has compared. */
    private static void pretended() throws Exception {
        String link = "vless://b831381d-6324-4d53-ad4f-8cda48b30811@198.51.100.7:443?security=tls&type=tcp#%F0%9F%87%B5%F0%9F%87%B1%20%E2%86%92%20%F0%9F%87%AF%F0%9F%87%B5";
        OpenNodes one = OpenNodes.EMPTY.add(OpenNodes.parse(link));
        OpenNodes.Report report = new OpenNodes.Report("{\"now\":0,\"real\":90,\"rows\":[[0,90]]}");
        Health health = Health.of(one, Recovery.Phase.WORKS, report, Health.OFF, 1);
        expect(Pairs.codes(health.server) != null && health.state == Health.State.CONNECTED && !health.pair, "one server with the name of a pair passes for two");
        OpenNodes.Node half = one.nodes.get(0), other = vless(7, "x");
        java.util.Map<String, Object> options = new java.util.LinkedHashMap<>(other.options);
        options.put(Pairs.BEFORE, half.options);
        OpenNodes two = OpenNodes.EMPTY.add(OpenNodes.own(Arrays.asList(OpenNodes.Node.build(options, Pairs.name("PL", "JP")), other)));
        expect(Health.of(two, Recovery.Phase.WORKS, report, Health.OFF, 1).pair && !Health.of(two, Recovery.Phase.CHECKING, report, Health.OFF, 1).pair, "two servers");
        Moment.Facts pending = new Moment.Facts();
        pending.health = Health.of(two, Recovery.Phase.WORKS, report, Health.OFF, 1);
        pending.on = pending.doubled = true;
        pending.nodes = two;
        pending.search = new AutoWay(null);
        Moment.Now now = Moment.at(pending);
        expect(now.country == null && now.server == null && !now.hidden, "saved flags cannot confirm the present route");
        OpenNodes.Import from = OpenNodes.parse(two.export());
        expect(from.nodes.size() == 1 && from.skipped == 1 && !Pairs.pair(from.nodes.get(0)), "a file has brought a pair");
        // Settings that are changed during a search must not lose the pair in use.
        OpenNodes picked = two.choose(OpenNodes.Mode.PICKED, two.nodes.get(0).key);
        OpenNodes strange = OpenNodes.EMPTY.add(OpenNodes.own(two.nodes).ofStrangers()).choose(OpenNodes.Mode.PICKED, picked.picked);
        expect(Pairs.chosen(AutoWay.pick(OpenNodes.EMPTY, strange, strange.index())), "the pair in use was lost");
    }

    /** One server never takes the place of two without the person. */
    private static void question() {
        Moment.Facts facts = new Moment.Facts();
        for (boolean hide : new boolean[]{false, true}) for (boolean others : new boolean[]{false, true}) {
            AutoWay way = new AutoWay(null);
            facts.doubled = true;
            facts.others = others;
            facts.nodes = OpenNodes.EMPTY.hide(hide);
            facts.on = true;
            facts.search = way;
            facts.health = Health.of(OpenNodes.of(Collections.singletonList(vless(1, "x"))), Recovery.Phase.FAILED, new OpenNodes.Report("{\"now\":-1,\"rows\":[],\"why\":\"keys\"}"), Health.OFF, 1);
            Moment.Now now = Moment.at(facts);
            expect(now.state == Moment.State.FAILED && now.reason == (hide ? Trouble.Reason.NO_PAIR_CLOSED : Trouble.Reason.NO_PAIR), "the reason " + now.reason);
            expect(now.help.contains(Trouble.Help.ONE_SERVER) == !hide && now.help.contains(Trouble.Help.ALLOW_OTHERS) == !others, "the question " + now.help);
            facts.wanted = "JP";
            now = Moment.at(facts);
            expect(now.help.get(0) == (others ? Trouble.Help.FASTEST : Trouble.Help.ALLOW_OTHERS) && now.help.contains(Trouble.Help.ONE_SERVER) == !hide, "two servers elsewhere before one " + now.help);
        }
    }

    public static void main(String[] args) throws Exception {
        Texts.use("en");
        sealed();
        roles();
        own();
        heard();
        contacted();
        choice();
        pretended();
        question();
        System.out.println("PairsTest ok");
    }
}
