// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;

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
        // Servers at a delivery network have their own turn, after the disguised ones and before the same kind elsewhere.
        for (String server : new String[]{"104.21.5.9", "172.67.1.1", "151.101.65.1", "a.trycloudflare.com", "A.Workers.dev"})
            expect(Queue.Kind.of(nodes("vless://" + ID + "@" + server + ":443?security=tls&type=ws&path=/x&sni=a.example#x").get(0)) == Queue.Kind.FRONT);
        for (String server : new String[]{"104.28.0.1", "104.15.255.255", "172.72.0.1", "trycloudflare.com.example", "3.0.0.1"})
            expect(Queue.Kind.of(nodes("vless://" + ID + "@" + server + ":443?security=tls&type=ws&path=/x&sni=a.example#x").get(0)) == Queue.Kind.CARRIED);
        List<OpenNodes.Node> more = new ArrayList<>(all);
        more.addAll(nodes("vless://" + ID + "@104.21.5.9:443?security=tls&type=ws&path=/x&sni=a.example#front"));
        expect(names(Queue.order(more, key -> false, Queue.Sight.NOTHING)).startsWith("reality front ws tls "));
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

    public static void main(String[] args) throws Exception {
        Texts.use("en");
        order();
        stock();
        seeds();
        System.out.println("Queue OK");
    }
}
