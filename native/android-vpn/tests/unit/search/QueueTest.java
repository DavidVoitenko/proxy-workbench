// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import org.proxyworkbench.vpn.servers.Flag;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Json;
import org.proxyworkbench.vpn.state.Texts;

/** Which servers of strangers are tested first, and those that come with the app. */
public final class QueueTest {
    private static void expect(boolean ok) { if (!ok) throw new AssertionError(); }

    private static void same(Object actual, Object expected) {
        if (!String.valueOf(expected).equals(String.valueOf(actual))) throw new AssertionError("Expected " + expected + "\nReceived " + actual);
    }

    private static final String ID = "11111111-1111-4111-8111-111111111111", KEY = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA";

    private static final String[] KINDS = {
        "hysteria2://x@1.0.0.1:443?sni=a.example#udp", "hysteria2://x@1.0.0.2:443?sni=a.example#udp2", "hysteria2://x@1.0.1.1:8443?sni=a.example#udp3",
        "vless://" + ID + "@2.0.0.1:8443?security=reality&pbk=" + KEY + "&sni=a.example#reality8443", "vless://" + ID + "@2.0.1.1:443?security=reality&pbk=" + KEY + "&sni=a.example#reality",
        "vless://" + ID + "@3.0.0.1:443?security=tls&type=ws&path=/x&sni=a.example#ws", "trojan://x@4.0.0.1:443?sni=a.example#tls",
        "ss://YWVzLTI1Ni1nY206eA@5.0.0.1:443#plain"};

    private static List<OpenNodes.Node> nodes(String... links) { return OpenNodes.parse(String.join("\n", links)).nodes; }

    private static String names(List<OpenNodes.Node> nodes) {
        List<String> names = new ArrayList<>();
        for (OpenNodes.Node node : nodes) names.add(node.name);
        return String.join(" ", names);
    }

    private static void order() {
        List<OpenNodes.Node> all = nodes(KINDS);
        expect(all.size() == KINDS.length);
        // Every kind has its turn before the second server of any, whatever the list begins with.
        same(names(Queue.order(all, key -> false, Queue.Sight.NOTHING)), "reality ws tls udp plain reality8443 udp3 udp2");
        // What this network was seen to close comes last, and nothing is left out.
        same(names(Queue.order(all, key -> false, new Queue.Sight(true, false))), "reality ws tls plain reality8443 udp udp3 udp2");
        String[] first = names(Queue.order(all, key -> false, new Queue.Sight(false, true))).split(" ");
        expect(new java.util.HashSet<>(Arrays.asList(first[0], first[1])).equals(new java.util.HashSet<>(Arrays.asList("udp", "ws"))) && first.length == all.size());
        String known = all.get(1).key;
        same(names(Queue.order(all, known::equals, new Queue.Sight(true, false))).split(" ")[0], "udp2"); // it has worked here before
        expect(Queue.order(Collections.emptyList(), key -> true, Queue.Sight.NOTHING).isEmpty());
        // The kind that has passed in this network the last time goes first, and nothing is left out.
        first = names(Queue.order(all, key -> false, Queue.Sight.NOTHING, Queue.Kind.DATAGRAMS)).split(" ");
        expect(first[0].equals("udp") && first[1].equals("udp3") && first.length == all.size());
        expect(names(Queue.order(all, key -> false, new Queue.Sight(true, false), Queue.Kind.DATAGRAMS)).startsWith("reality ")); // it does not pass now
        expect(names(Queue.order(all, key -> false, Queue.Sight.NOTHING, Queue.Kind.TUNNEL)).equals(names(Queue.order(all, key -> false, Queue.Sight.NOTHING))));
        expect(Queue.Kind.of(nodes("trojan://x@a.example:443?type=grpc&serviceName=x")  .get(0)) == Queue.Kind.CARRIED);
    }

    private static void stock() {
        Queue.Stock stock = new Queue.Stock();
        StringBuilder udp = new StringBuilder(), tcp = new StringBuilder();
        for (int i = 0; i < 60; i++) {
            udp.append("hysteria2://x@u").append(i).append(".example:443#u\n");
            tcp.append("trojan://x@t").append(i).append(".example:443#t\n");
        }
        stock.add(OpenNodes.parse(udp.toString()).ofStrangers());
        expect(!stock.enough()); // a network without datagrams closes all of them
        stock.add(OpenNodes.parse(udp.toString()).ofStrangers());
        expect(!stock.enough() && stock.nodes.size() == 60);
        stock.add(OpenNodes.parse(tcp.toString()).ofStrangers());
        expect(stock.enough() && stock.nodes.size() == 120);
    }

    private static String row(OpenNodes.Node node) { return Json.text(node.outbound()); }

    private static void seeds() throws Exception {
        List<OpenNodes.Node> all = nodes(KINDS);
        StringBuilder open = new StringBuilder();
        for (OpenNodes.Node node : all) open.append(open.length() == 0 ? "" : ",").append(row(node));
        String made = row(nodes("trojan://x@9.0.0.1:443#made").get(0)), proxy = "{\"name\":\"p\",\"type\":\"socks5\",\"server\":\"1.1.1.1\",\"port\":1}";
        Seeds seeds = Seeds.read("{\"schema\":1,\"made\":\"2026-12-22\",\"open\":[" + open + "," + proxy + ",{\"name\":\"n\",\"type\":\"future\"}],\"limited\":{\"aa\":[" + made + "]}}");
        expect(seeds.open().nodes.size() == all.size() && seeds.open().strangers.size() == all.size()); // each one is a stranger's
        same(names(seeds.limited("aa")), "made reality ws tls plain");
        same(names(seeds.limited("bb")), "reality ws tls plain");
        expect(Seeds.read("{\"schema\":2,\"open\":[]}").open().nodes.isEmpty() && Seeds.NONE.limited("aa").isEmpty());
        // The file of the desktop has another shape and says the country in letters.
        seeds = Seeds.read("{\"schema\":1,\"nodes\":[{\"name\":\"JP \u00B7 1.2.3.4\",\"options\":{\"type\":\"trojan\",\"server\":\"1.2.3.4\",\"port\":443,\"password\":\"x\"}},"
            + "{\"name\":\"NL \u00B7 5.6.7.8\",\"limited\":true,\"options\":{\"type\":\"trojan\",\"server\":\"5.6.7.8\",\"port\":8443,\"password\":\"x\"}},{\"name\":\"x\",\"options\":{\"type\":\"hysteria\",\"server\":\"1.1.1.1\",\"port\":1}}]}");
        expect(seeds.open().nodes.size() == 1 && "JP".equals(Flag.code(seeds.open().nodes.get(0).name)) && seeds.limited("tr").size() == 2);
        expect("NL".equals(Flag.code(seeds.limited("").get(0).name)));
        // The file of a build, when there is one.
        String file = System.getenv("PWB_SEEDS");
        if (file == null) return;
        Path path = Paths.get(file);
        Seeds real = Seeds.read(new String(Files.readAllBytes(path), StandardCharsets.UTF_8));
        System.out.println("Seeds of this build: " + real.open().nodes.size());
        java.util.Map<String, Object> document = Json.read(new String(Files.readAllBytes(path), StandardCharsets.UTF_8));
        List<?> rows = document.containsKey("nodes") ? real.open().nodes : Json.list(document, "open");
        expect(real.open().nodes.size() * 10 >= rows.size() * 9); // a new spelling in a list must not stop a release
    }

    private static void spreading() {
        // 10,000 devices, 300 similar servers (80..120 ms) + 10 slow servers (450..900 ms).
        List<int[]> rows = new ArrayList<>();
        for (int i = 0; i < 300; i++) rows.add(new int[]{i, 80 + (i % 41)});
        for (int i = 0; i < 10; i++) rows.add(new int[]{300 + i, 450 + i * 50});
        int[] counts = new int[300];
        int slow = 0;
        java.util.Random rng = new java.util.Random(20261223L);
        int devices = 10_000;
        double fair = devices / 300.0;
        for (int d = 0; d < devices; d++) {
            long seed = rng.nextLong() & ((1L << 53) - 1);
            if (seed == 0L) seed = 1L;
            List<int[]> ordered = Spread.order(rows, r -> r[1], r -> "node-" + r[0], seed);
            int picked = ordered.get(0)[0];
            if (picked >= 300) slow++;
            else counts[picked]++;
        }
        int max = 0, min = Integer.MAX_VALUE;
        for (int c : counts) {
            if (c > max) max = c;
            if (c < min) min = c;
        }
        expect(slow == 0 && min > 0 && max <= 3.0 * fair);

        // Stratified sampling gives different slices for different device seeds.
        StringBuilder huge = new StringBuilder();
        for (int i = 0; i < 2000; i++) huge.append("trojan://x@s").append(i).append(".example:443#s").append(i).append('\n');
        String a = PublicLists.some(huge.toString(), 111L);
        String b = PublicLists.some(huge.toString(), 222L);
        expect(a.trim().split("[\r\n]+").length == PublicLists.LINES);
        expect(b.trim().split("[\r\n]+").length == PublicLists.LINES);
        expect(!a.equals(b));

        // Country source helper validates 2-letter uppercase codes and mirrors fresh.txt.
        PublicLists.Source de = PublicLists.ofCountry("DE");
        expect(de != null && de.addresses().size() >= 3 && de.addresses().get(0).endsWith("/servers/DE.txt"));
        expect(PublicLists.ofCountry("bad") == null && PublicLists.ofCountry(null) == null);
        PublicLists.Source deFallback = PublicLists.ofCountry("DE", true, "https://files.example.org/pwb");
        expect(deFallback.addresses().contains("https://proxyworkbench.com/gh/DavidVoitenko/proxy-workbench/servers/servers/DE.txt"));
        expect(deFallback.addresses().contains("https://files.example.org/pwb/DavidVoitenko/proxy-workbench/servers/servers/DE.txt"));
        expect("github".equals(PublicLists.sourceKind("https://github.com/DavidVoitenko/proxy-workbench", "")));
        expect("jsdelivr".equals(PublicLists.sourceKind("https://cdn.jsdelivr.net/gh/x/y", "")));
        expect("mirror".equals(PublicLists.sourceKind("https://evil.jsdelivr.net/gh/x/y", "")));
        expect("proxyworkbench".equals(PublicLists.sourceKind("https://proxyworkbench.com/gh/x", "")));
        expect("custom".equals(PublicLists.sourceKind("https://files.example.org/pwb/fresh.txt", "https://files.example.org/pwb")));
        expect("custom".equals(PublicLists.sourceKind("HTTPS://FILES.EXAMPLE.ORG/pwb/fresh.txt", "https://files.example.org/pwb")));
        expect(!PublicLists.ofCountry("DE", true, "https://127.0.0.1/pwb").addresses().contains("https://127.0.0.1/pwb/DavidVoitenko/proxy-workbench/servers/servers/DE.txt"));
        expect(!PublicLists.ofCountry("DE", true, "https://router.local/pwb").addresses().contains("https://router.local/pwb/DavidVoitenko/proxy-workbench/servers/servers/DE.txt"));

        // Queue.order with seed keeps worked nodes first while varying unknown ones.
        List<OpenNodes.Node> all = nodes(KINDS);
        String worked = all.get(1).key;
        expect(Queue.order(all, worked::equals, Queue.Sight.NOTHING, null, 77L).get(0).key.equals(worked));
    }

    private static OpenNodes.Node ssNode(String server, String cipher, String password, String plugin, java.util.Map<String, Object> pluginOpts, String name) {
        java.util.Map<String, Object> raw = new java.util.LinkedHashMap<>();
        raw.put("type", "ss");
        raw.put("server", server);
        raw.put("port", 443L);
        raw.put("cipher", cipher);
        raw.put("password", password);
        if (plugin != null) raw.put("plugin", plugin);
        if (pluginOpts != null) raw.put("plugin-opts", pluginOpts);
        return OpenNodes.Node.build(raw, name);
    }

    private static void kindsAndSilentWave() {
        // Disguised Shadowsocks uses TLS/CARRIED instead of PLAIN.
        java.util.Map<String, Object> tlsOpts = new java.util.LinkedHashMap<>();
        tlsOpts.put("host", "a.example");
        tlsOpts.put("password", "p");
        tlsOpts.put("version", 3L);
        java.util.Map<String, Object> wsOpts = new java.util.LinkedHashMap<>();
        wsOpts.put("mode", "websocket");
        wsOpts.put("host", "a.example");
        expect(Queue.Kind.of(ssNode("5.0.0.10", "aes-256-gcm", "x", "shadow-tls", tlsOpts, "ss-stls")) == Queue.Kind.TLS);
        expect(Queue.Kind.of(ssNode("5.0.0.11", "aes-256-gcm", "x", "restls", tlsOpts, "ss-restls")) == Queue.Kind.TLS);
        expect(Queue.Kind.of(ssNode("5.0.0.12", "aes-256-gcm", "x", "v2ray-plugin", wsOpts, "ss-ws")) == Queue.Kind.CARRIED);

        // Inside PLAIN, SS-2022 comes ahead of legacy SS on equal subnet turn.
        String ss2022 = "ss://MjAyMi1ibGFrZTMtYWVzLTEyOC1nY206QUFBQUFBQUFBQUFBQUFBQUFBQUFBQQ@5.0.1.2:443#ss2022";
        String ssLegacy = "ss://YWVzLTI1Ni1nY206eA@5.0.0.1:443#sslegacy";
        same(names(Queue.order(nodes(ssLegacy, ss2022), key -> false, Queue.Sight.NOTHING)), "ss2022 sslegacy");

        // Inside TUNNEL, AmneziaWG comes ahead of raw WireGuard.
        java.util.Map<String, Object> wgRaw = new java.util.LinkedHashMap<>();
        wgRaw.put("type", "wireguard");
        wgRaw.put("server", "6.0.0.1");
        wgRaw.put("port", 443L);
        wgRaw.put("ip", "10.0.0.2");
        wgRaw.put("private-key", "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=");
        wgRaw.put("public-key", "BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB=");
        java.util.Map<String, Object> awgRaw = new java.util.LinkedHashMap<>(wgRaw);
        awgRaw.put("server", "6.0.1.2");
        awgRaw.put("amnezia-wg-option", java.util.Collections.singletonMap("jc", 4L));
        List<OpenNodes.Node> tunnels = Arrays.asList(
            OpenNodes.Node.build(wgRaw, "raw-wg"),
            OpenNodes.Node.build(awgRaw, "awg"));
        same(names(Queue.order(tunnels, key -> false, Queue.Sight.NOTHING)), "awg raw-wg");

        // afterSilent drops stale passes and puts REALITY, DATAGRAMS, TLS, PLAIN, CARRIED in first 5 turns.
        List<OpenNodes.Node> wave = nodes(
            "vless://" + ID + "@2.0.1.1:443?security=reality&pbk=" + KEY + "&sni=a.example#reality",
            "hysteria2://x@1.0.0.1:443?sni=a.example#hy2",
            "trojan://x@4.0.0.1:443?sni=a.example#tls",
            ss2022,
            "vless://" + ID + "@3.0.0.1:443?security=tls&type=ws&path=/x&sni=a.example#ws",
            "vless://" + ID + "@3.0.1.1:443?security=tls&type=ws&path=/x&sni=a.example#ws2");
        same(names(Queue.order(wave, key -> false, new Queue.Sight(false, false, true), Queue.Kind.CARRIED)),
            "reality hy2 tls ss2022 ws ws2");
        // When datagrams are also closed, hy2 goes last.
        same(names(Queue.order(wave, key -> false, new Queue.Sight(true, false, true), Queue.Kind.CARRIED)),
            "reality tls ss2022 ws ws2 hy2");

        // Sight.observe sets noDatagrams after 4 silent UDP and >=1 answered TCP, and clears it if UDP answers.
        List<OpenNodes.Node> tested = nodes(
            "hysteria2://x@1.0.0.1:443?sni=a.example#u1",
            "hysteria2://x@1.0.0.2:443?sni=a.example#u2",
            "hysteria2://x@1.0.0.3:443?sni=a.example#u3",
            "hysteria2://x@1.0.0.4:443?sni=a.example#u4",
            "trojan://x@4.0.0.1:443?sni=a.example#t1");
        java.util.Set<String> tcpOnly = Collections.singleton(tested.get(4).key);
        Queue.Sight observed = Queue.Sight.NOTHING.observe(tested, tcpOnly, Collections.emptySet());
        expect(observed.noDatagrams && !observed.cuts);
        java.util.Set<String> withUdp = new java.util.HashSet<>(Arrays.asList(tested.get(0).key, tested.get(4).key));
        Queue.Sight cleared = observed.observe(tested, withUdp, Collections.singleton(tested.get(4).key));
        expect(!cleared.noDatagrams && cleared.cuts);

        // SiteCheck.Allowed treats both "closed" and "filtered" UDP as noDatagrams.
        java.util.Map<String, Object> base = Json.read("{\"confidence\":\"high\",\"udp\":\"filtered\"}");
        expect(new org.proxyworkbench.vpn.check.SiteCheck.Allowed(base).noDatagrams);
        expect(new org.proxyworkbench.vpn.check.SiteCheck.Allowed(Json.read("{\"confidence\":\"high\",\"udp\":\"closed\"}")).noDatagrams);
        expect(!new org.proxyworkbench.vpn.check.SiteCheck.Allowed(Json.read("{\"confidence\":\"high\",\"udp\":\"open\"}")).noDatagrams);
    }

    /**
     * What AutoRun does with the lists between the press and the first test, in the time that reading them from text takes.
     * It once took twice as long, because every list asked every server anew whether it is closed to the network on the way:
     * a second on a fast computer whose Java was as cold as that of an app just installed.
     */
    private static void press() {
        StringBuilder text = new StringBuilder();
        for (int i = 0; i < OpenNodes.MAX_NODES; i++)
            text.append(KINDS[i % KINDS.length].replaceFirst("@[0-9.]+:", "@" + (20 + i % 100) + "." + i / 200 + "." + i % 200 + ".7:")).append('\n');
        java.lang.management.ThreadMXBean clock = java.lang.management.ManagementFactory.getThreadMXBean();
        long reading = Long.MAX_VALUE, press = Long.MAX_VALUE;
        for (int round = 0; round < 5; round++) {
            long began = clock.getCurrentThreadCpuTime();
            OpenNodes saved = OpenNodes.strangers(OpenNodes.parse(text.toString()).nodes);
            long read = clock.getCurrentThreadCpuTime();
            expect(saved.nodes.size() == OpenNodes.MAX_NODES);
            OpenNodes list = saved;
            for (int step = 0; step < 3; step++) list = OpenNodes.strangers(list.nodes); // those that have worked, the last list, the package
            OpenNodes ready = AutoWay.candidates(list, true, 77L).only(node -> true).only(node -> true);
            OpenNodes ordered = OpenNodes.strangers(Queue.order(ready.nodes, key -> false, Queue.Sight.NOTHING, null, 77L));
            expect(OpenNodes.strangers(ordered.nodes.subList(0, 256)).nodes.size() == 256);
            reading = Math.min(reading, read - began);
            press = Math.min(press, clock.getCurrentThreadCpuTime() - read);
        }
        if (press > reading) throw new AssertionError("From the press to the test " + press / 1000 + " us, and reading takes " + reading / 1000);
    }

    public static void main(String[] args) throws Exception {
        Texts.use("en");
        order();
        press();
        stock();
        seeds();
        spreading();
        kindsAndSilentWave();
        System.out.println("Queue OK");
    }
}
