// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.proxyworkbench.vpn.check.Proof;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.session.Exit;
import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.session.Recovery;
import org.proxyworkbench.vpn.state.Json;
import org.proxyworkbench.vpn.state.Moment;
import org.proxyworkbench.vpn.state.Texts;
import org.proxyworkbench.vpn.state.Trouble;

/** Pure JVM checks for Sealed protection (server -> WARP) and server identity verification. */
public final class SealTest {
    private static void expect(boolean ok, String message) {
        if (!ok) throw new AssertionError(message);
    }

    private static OpenNodes.Node node(String json, String name) {
        return OpenNodes.Node.build(Json.read(json), name);
    }

    private static String text(byte[] framed) {
        expect(ByteBuffer.wrap(framed).getInt() == framed.length - 4, "frame length");
        return new String(framed, 4, framed.length - 4, StandardCharsets.US_ASCII);
    }

    private static void verifyChecked() {
        Object[][] rows = {
            {"{\"type\":\"vless\",\"server\":\"1.2.3.4\",\"port\":443,\"uuid\":\"u\",\"tls\":true,\"skip-cert-verify\":true,\"reality-opts\":{\"public-key\":\"k\"}}", true},
            {"{\"type\":\"trojan\",\"server\":\"1.2.3.4\",\"port\":443,\"password\":\"p\",\"tls\":true}", true},
            {"{\"type\":\"trojan\",\"server\":\"1.2.3.4\",\"port\":443,\"password\":\"p\",\"tls\":true,\"skip-cert-verify\":false}", true},
            {"{\"type\":\"trojan\",\"server\":\"1.2.3.4\",\"port\":443,\"password\":\"p\",\"tls\":true,\"skip-cert-verify\":true,\"fingerprint\":\"ab:cd\"}", true},
            {"{\"type\":\"trojan\",\"server\":\"1.2.3.4\",\"port\":443,\"password\":\"p\",\"tls\":true,\"skip-cert-verify\":true}", false},
            {"{\"type\":\"hysteria2\",\"server\":\"1.2.3.4\",\"port\":443,\"password\":\"p\",\"skip-cert-verify\":true}", false},
            {"{\"type\":\"hysteria2\",\"server\":\"1.2.3.4\",\"port\":443,\"password\":\"p\"}", true},
            {"{\"type\":\"tuic\",\"server\":\"1.2.3.4\",\"port\":443,\"token\":\"t\",\"skip-cert-verify\":true}", false},
            {"{\"type\":\"anytls\",\"server\":\"1.2.3.4\",\"port\":443,\"password\":\"p\",\"skip-cert-verify\":true}", false},
            {"{\"type\":\"wireguard\",\"server\":\"1.2.3.4\",\"port\":51820,\"private-key\":\"a\",\"public-key\":\"b\"}", true},
            {"{\"type\":\"ss\",\"server\":\"1.2.3.4\",\"port\":443,\"cipher\":\"aes-256-gcm\",\"password\":\"p\"}", true},
            {"{\"type\":\"ss\",\"server\":\"1.2.3.4\",\"port\":443,\"cipher\":\"chacha20-ietf-poly1305\",\"password\":\"p\"}", true},
            {"{\"type\":\"ss\",\"server\":\"1.2.3.4\",\"port\":443,\"cipher\":\"2022-blake3-aes-256-gcm\",\"password\":\"p\"}", true},
            {"{\"type\":\"ss\",\"server\":\"1.2.3.4\",\"port\":443,\"cipher\":\"rc4-md5\",\"password\":\"p\"}", false},
            {"{\"type\":\"vless\",\"server\":\"1.2.3.4\",\"port\":443,\"uuid\":\"u\",\"encryption\":\"none\"}", false},
            {"{\"type\":\"vless\",\"server\":\"1.2.3.4\",\"port\":443,\"uuid\":\"u\",\"encryption\":\"mlkem768x25519plus.native.1rtt.k\"}", true},
            {"{\"type\":\"vmess\",\"server\":\"1.2.3.4\",\"port\":443,\"uuid\":\"u\",\"cipher\":\"aes-128-gcm\",\"alterId\":0}", true},
            {"{\"type\":\"vmess\",\"server\":\"1.2.3.4\",\"port\":443,\"uuid\":\"u\",\"cipher\":\"aes-128-gcm\",\"alterId\":1}", false},
            {"{\"type\":\"http\",\"server\":\"1.2.3.4\",\"port\":80}", false},
            {"{\"type\":\"socks5\",\"server\":\"1.2.3.4\",\"port\":1080}", false},
        };
        for (Object[] row : rows) {
            OpenNodes.Node n = node((String) row[0], "n");
            expect(Verify.checked(n) == (Boolean) row[1], "Verify.checked " + row[0]);
        }
        // Pair checks outer hop.
        OpenNodes.Node unchecked = node("{\"type\":\"trojan\",\"server\":\"1.2.3.4\",\"port\":443,\"password\":\"p\",\"skip-cert-verify\":true}", "u");
        OpenNodes.Node checked = node("{\"type\":\"trojan\",\"server\":\"5.6.7.8\",\"port\":443,\"password\":\"p\"}", "c");
        Map<String, Object> pairOpts = new LinkedHashMap<>(checked.options);
        pairOpts.put(Pairs.BEFORE, unchecked.options);
        OpenNodes.Node pair = OpenNodes.Node.build(pairOpts, "pair");
        expect(!Verify.checked(pair), "pair inherits unchecked outer hop");
    }

    private static void verifyPreference() {
        OpenNodes.Node unchecked = node("{\"type\":\"trojan\",\"server\":\"1.2.3.4\",\"port\":443,\"password\":\"p\",\"skip-cert-verify\":true}", "u");
        OpenNodes.Node checked = node("{\"type\":\"trojan\",\"server\":\"5.6.7.8\",\"port\":443,\"password\":\"p\"}", "c");
        List<OpenNodes.Node> list = Arrays.asList(unchecked, checked);

        Map<Integer, Integer> d1 = new LinkedHashMap<>();
        d1.put(0, 100);
        d1.put(1, 399);
        expect(Verify.bestIndex(list, d1) == 1, "checked wins when 299ms slower");

        Map<Integer, Integer> d2 = new LinkedHashMap<>();
        d2.put(0, 100);
        d2.put(1, 400);
        expect(Verify.bestIndex(list, d2) == 1, "checked wins at exact 300ms margin");

        Map<Integer, Integer> d3 = new LinkedHashMap<>();
        d3.put(0, 100);
        d3.put(1, 401);
        expect(Verify.bestIndex(list, d3) == 0, "unchecked wins when > 300ms faster");

        expect(Verify.shouldUpgrade(unchecked, checked), "should upgrade unchecked -> checked");
        expect(!Verify.shouldUpgrade(checked, unchecked), "never downgrade checked -> unchecked");
        expect(!Verify.shouldUpgrade(unchecked, unchecked), "no upgrade unchecked -> unchecked");

        OpenNodes open = OpenNodes.of(list);
        expect(Verify.filterChecked(open, false).nodes.size() == 2, "filter off keeps all");
        expect(Verify.filterChecked(open, true).nodes.size() == 1 && Verify.filterChecked(open, true).nodes.get(0).key.equals(checked.key), "filter on keeps checked only");
    }

    private static void sealedPairsAndHealth() {
        OpenNodes.Node vless = node("{\"type\":\"vless\",\"server\":\"9.10.0.1\",\"port\":443,\"uuid\":\"u1\",\"tls\":true,\"udp\":true}", "DE");
        OpenNodes.Node trojan = node("{\"type\":\"trojan\",\"server\":\"9.10.0.2\",\"port\":443,\"password\":\"p\"}", "PL");
        OpenNodes.Node http = node("{\"type\":\"http\",\"server\":\"9.10.0.3\",\"port\":80}", "http");
        OpenNodes.Node socks = node("{\"type\":\"socks5\",\"server\":\"9.10.0.4\",\"port\":1080}", "socks");
        OpenNodes.Node socksUdp = node("{\"type\":\"socks5\",\"server\":\"9.10.0.5\",\"port\":1080,\"udp\":true}", "socksUdp");
        OpenNodes.Node noUdp = node("{\"type\":\"vless\",\"server\":\"9.10.0.6\",\"port\":443,\"uuid\":\"u2\",\"tls\":true,\"udp\":false}", "noUdp");

        expect(Pairs.canCarryWarp(vless), "vless carries warp");
        expect(Pairs.canCarryWarp(trojan), "trojan carries warp");
        expect(!Pairs.canCarryWarp(http), "http cannot carry warp");
        expect(!Pairs.canCarryWarp(socks), "socks5 without udp cannot carry warp");
        expect(Pairs.canCarryWarp(socksUdp), "socks5 with udp carries warp");
        expect(!Pairs.canCarryWarp(noUdp), "udp:false cannot carry warp");

        Map<String, Object> acct = Json.read("{\"device\":\"d\",\"token\":\"t\",\"private\":\"AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=\",\"peer\":\"BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB=\",\"v4\":\"10.7.0.2\",\"reserved\":[0,0,0],\"servers\":[\"162.159.192.1\"],\"ports\":[2408],\"mask\":{\"jc\":3,\"jmin\":40,\"jmax\":80,\"hello\":\"\"}}");
        Pairs.Quest q = Pairs.sealedQuest(
            Collections.singletonList(trojan),
            Arrays.asList(vless, http, socks, noUdp),
            acct,
            Collections.singletonList("162.159.192.1:2408"),
            null,
            "DE",
            n -> n.name.length() == 2 ? n.name : null,
            n -> false
        );
        expect(q.possible, "sealed quest possible");
        expect(Boolean.TRUE.equals(q.request.get("Sealed")), "Sealed flag set");
        expect(q.request.get("Warp") != null, "Warp account set");
        expect(q.firsts().size() == 2, "only udp-capable servers included: " + q.firsts().size());
        expect(q.mine(0), "own server first");
        Pairs.Quest qFrom = Pairs.sealedQuest(
            Collections.singletonList(trojan),
            Arrays.asList(vless, http, socks, noUdp),
            acct,
            Collections.singletonList("162.159.192.1:2408"),
            "PL",
            "DE",
            n -> n.name.length() == 2 ? n.name : null,
            n -> false
        );
        expect(qFrom.firsts().size() == 1, "from=PL excludes DE candidate: " + qFrom.firsts().size());

        Map<String, Object> warpNode = Json.read("{\"type\":\"wireguard\",\"server\":\"162.159.192.1\",\"port\":2408,\"udp\":true,\"ip\":\"10.7.0.2\",\"private-key\":\"AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=\",\"public-key\":\"BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB=\",\"mtu\":1280,\"remote-dns-resolve\":true,\"dns\":[\"1.1.1.1\",\"1.0.0.1\"]}");
        List<Pairs.Found> found = Pairs.found(Collections.singletonList(
            new LinkedHashMap<String, Object>() {{
                put("first", 1L);
                put("second", -1L);
                put("ms", 120L);
                put("from", "DE");
                put("to", "DE");
                put("node", warpNode);
            }}
        ));
        expect(found.size() == 1 && found.get(0).warp != null, "Found parses node");
        OpenNodes state = OpenNodes.EMPTY.add(OpenNodes.own(Collections.singletonList(trojan))).hide(true);
        OpenNodes chosen = Pairs.choice(state, q, found, true);
        expect(chosen != null && Pairs.chosenWarp(chosen), "chosenWarp true");
        expect(chosen.hide && chosen.everything, "hide and everything preserved");
        expect(OpenNodes.restore(chosen.save()).nodes.get(chosen.index()).key.equals(chosen.picked), "round-trip save/restore");
        expect(chosen.hide(true).picked.equals(chosen.picked), "hide(true) keeps sealed pair");

        // Mark adds Sealed: true.
        Map<String, Object> marked = Json.read(text(Pairs.mark(chosen.request(false, Collections.emptyList()), null, chosen, true)));
        Map<String, Object> dbl = Json.object(marked.get("Double"));
        expect(Boolean.TRUE.equals(dbl.get("Sealed")), "Double.Sealed set for sealed session");

        // Same country route allowed for Sealed only when exit.warp is true.
        String[] codes = Pairs.codes(chosen.nodes.get(chosen.index()).name);
        expect(Pairs.sealedRoute(codes, new Exit("DE", "198.51.100.1", true, true, true, true)) != null, "same country allowed with warp=on");
        expect(Pairs.sealedRoute(codes, new Exit("DE", "198.51.100.1", true, true, true, false)) == null, "warp=off rejected");
        expect(Pairs.sealedRoute(codes, new Exit("DE", "198.51.100.1", false, false, true, true)) == null, "visible phone rejected");

        // Health flags for sealed.
        OpenNodes.Report rep = new OpenNodes.Report("{\"now\":" + chosen.index() + ",\"real\":90,\"rows\":[[" + chosen.index() + ",90]],\"exit\":{\"ip\":\"198.51.100.1\",\"country\":\"DE\",\"own\":false,\"warp\":true,\"settled\":true}}");
        Health h = Health.of(chosen, Recovery.Phase.WORKS, rep, Health.OFF, 1);
        expect(h.pair && h.sealed && !h.stranger, "sealed health flags");
        expect(rep.exit != null && rep.exit.warp, "exit warp flag parsed");
        for (boolean restarted : new boolean[]{false, true}) accepted(chosen, h, restarted);

        // Moment: failure never falls back.
        for (boolean hide : new boolean[]{false, true}) {
            Moment.Facts f = new Moment.Facts();
            f.doubled = true;
            f.others = true;
            f.nodes = OpenNodes.EMPTY.hide(hide);
            f.on = true;
            f.search = new AutoWay(null);
            f.health = Health.of(chosen, Recovery.Phase.FAILED, new OpenNodes.Report("{\"now\":-1,\"rows\":[],\"why\":\"keys\"}"), Health.OFF, 1);
            Moment.Now now = Moment.at(f);
            expect(now.state == Moment.State.FAILED && now.reason == (hide ? Trouble.Reason.NO_PAIR_CLOSED : Trouble.Reason.NO_PAIR), "no fallback reason");
            expect(now.help.contains(Trouble.Help.ONE_SERVER) == !hide, "one server button only when !hide");
        }

        // Proof.guarded: sealed pair is not in Strangers (first server is still checked via Bad).
        String firstPlace = Pairs.halves(chosen.nodes.get(chosen.index())).get(0).place();
        byte[] gFrame = Proof.guarded(
            chosen.request(false, Collections.emptyList()),
            chosen,
            Collections.singleton(firstPlace),
            false,
            "",
            1,
            false,
            "t", "m"
        );
        Map<String, Object> gObj = Json.read(text(gFrame));
        expect(Json.list(gObj, "Strangers").isEmpty(), "sealed chain not marked as stranger exit");
        expect(Json.list(gObj, "Bad").contains((long) chosen.index()), "condemned first server blocks sealed chain");
    }

    /** The first server belongs to a stranger and sites see Cloudflare: the search has to end with it, and nothing may end the VPN. */
    private static void accepted(OpenNodes chosen, Health works, boolean restarted) {
        OpenNodes state = chosen.nodes.size() == 0 ? chosen : OpenNodes.restore(chosen.save());
        long[] clock = {0};
        int[] stops = {0};
        AutoWay run = new AutoWay((AutoWay.Phone) java.lang.reflect.Proxy.newProxyInstance(SealTest.class.getClassLoader(), new Class<?>[]{AutoWay.Phone.class}, (self, method, args) -> {
            if (method.getName().equals("now")) return clock[0];
            if (method.getName().equals("stop")) stops[0]++;
            if (method.getName().equals("session")) return AutoWay.of(state);
            return method.getReturnType() == boolean.class ? (Object) (method.getName().equals("strangersAllowed") || method.getName().equals("hide")) : null;
        }));
        if (restarted) run.watch(AutoWay.Way.PUBLIC);
        else {
            run.start();
            run.collected(5);
        }
        for (int i = 0; i < 200; i++) {
            clock[0] += 1000;
            run.health(works);
            run.tick();
            expect(!run.running() && run.chosen() == AutoWay.Way.PUBLIC && !run.failed() && stops[0] == 0, "a working sealed pair stays, second " + i);
        }
    }

    private static void sealTexts() throws Exception {
        Map<String, String> en = loadSeal("en");
        Map<String, String> ru = loadSeal("ru");
        expect(en.keySet().equals(ru.keySet()), "en/ru seal keys match");
        expect(en.size() >= 25, "expected seal strings");
        Pattern keyWord = Pattern.compile("(?iu)\\bkeys?\\b|(?<![а-яіїє])ключ(?!ен|а?ть|и(?:те|ть|л))");
        Pattern ph = Pattern.compile("%(.)(\\$s)?");
        for (Map.Entry<String, String> e : en.entrySet()) {
            String k = e.getKey(), ev = e.getValue(), rv = ru.get(k);
            expect(k.startsWith("seal_"), "prefix " + k);
            for (String v : new String[]{ev, rv}) {
                expect(!v.isEmpty() && v.equals(v.trim()), "trim " + k);
                expect(!v.contains("!") && !v.contains("\u2014") && !v.contains("\u2013"), "punctuation " + k);
                expect(!keyWord.matcher(v).find(), "no key word in " + k + ": " + v);
            }
            Matcher me = ph.matcher(ev), mr = ph.matcher(rv);
            StringBuilder se = new StringBuilder(), sr = new StringBuilder();
            while (me.find()) { expect(me.group(2) != null, "numbered en " + k); se.append(me.group(1)); }
            while (mr.find()) { expect(mr.group(2) != null, "numbered ru " + k); sr.append(mr.group(1)); }
            expect(se.toString().equals(sr.toString()), "placeholders match " + k);
        }
    }

    private static Map<String, String> loadSeal(String lang) throws Exception {
        String folder = lang.equals("en") ? "values" : "values-" + lang;
        java.io.File file = new java.io.File("res/" + folder + "/seal.xml");
        org.w3c.dom.NodeList rows = javax.xml.parsers.DocumentBuilderFactory.newInstance().newDocumentBuilder().parse(file).getElementsByTagName("string");
        Map<String, String> map = new LinkedHashMap<>();
        for (int i = 0; i < rows.getLength(); i++) {
            org.w3c.dom.Element el = (org.w3c.dom.Element) rows.item(i);
            map.put(el.getAttribute("name"), el.getTextContent());
        }
        return map;
    }

    public static void main(String[] args) throws Exception {
        Texts.use("en");
        verifyChecked();
        verifyPreference();
        sealedPairsAndHealth();
        sealTexts();
        System.out.println("SealTest ok");
    }
}
