// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import org.proxyworkbench.vpn.servers.OpenNodes;

/** Unit checks for pure Task parsing, ordering, candidate decisions, and metered-network rules. */
public final class TaskTest {
    private static void expect(boolean ok, String message) {
        if (!ok) throw new AssertionError(message);
    }

    private static final String ID = "11111111-1111-4111-8111-111111111111";
    private static final String KEY = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA";

    private static void kindBasics() {
        expect(Task.Kind.of(null) == Task.Kind.ANY, "null defaults to ANY");
        expect(Task.Kind.of("") == Task.Kind.ANY, "empty defaults to ANY");
        expect(Task.Kind.of("unknown") == Task.Kind.ANY, "unknown defaults to ANY");
        expect(Task.Kind.of("VIDEO") == Task.Kind.VIDEO, "case-insensitive VIDEO");
        expect(Task.Kind.of(" calls ") == Task.Kind.CALLS, "trimmed CALLS");
        expect(Task.Kind.of("games") == Task.Kind.GAMES, "GAMES");
        expect(Task.Kind.of("ai") == Task.Kind.AI, "AI");
        expect(Task.Kind.CALLS.udpFirst() && Task.Kind.GAMES.udpFirst(), "calls and games prefer UDP");
        expect(!Task.Kind.VIDEO.udpFirst() && !Task.Kind.ANY.udpFirst() && !Task.Kind.AI.udpFirst(), "others do not prefer UDP");
        expect(Task.Kind.VIDEO.measured() && Task.Kind.CALLS.measured() && Task.Kind.GAMES.measured(), "measured kinds");
        expect(!Task.Kind.ANY.measured() && !Task.Kind.AI.measured(), "unmeasured kinds");
        expect("".equals(Task.Kind.ANY.wire()) && "".equals(Task.Kind.AI.wire()), "empty wire for ANY/AI");
        expect("video".equals(Task.Kind.VIDEO.wire()), "wire video");
        expect("calls".equals(Task.Kind.CALLS.wire()), "wire calls");
        expect("games".equals(Task.Kind.GAMES.wire()), "wire games");
        expect("task_for_video".equals(Task.Kind.VIDEO.connectedKey()), "connected key video");
        expect(Task.Kind.ANY.connectedKey() == null, "ANY has no connected key");
    }

    private static void parseMarks() {
        Task.Marks full = Task.Marks.parse("\uD83C\uDDE9\uD83C\uDDEA Germany 120 ms \u00B7 24 h \u00B7 15.5 Mbps");
        expect(full.delayMs == 120 && full.lifeHours == 24 && full.speedKbps == 15_500, "full marks");

        Task.Marks kbps = Task.Marks.parse("\uD83C\uDDF3\uD83C\uDDF1 NL 85 ms \u00B7 10 h \u00B7 850 kbps (2)");
        expect(kbps.delayMs == 85 && kbps.lifeHours == 10 && kbps.speedKbps == 850, "kbps marks with duplicate suffix");

        Task.Marks comma = Task.Marks.parse("FI Finland 45 ms \u00B7 12,4 h \u00B7 2,5 Mbps");
        expect(comma.delayMs == 45 && comma.lifeHours == 12 && comma.speedKbps == 2_500, "comma decimal marks");

        Task.Marks onlyDelay = Task.Marks.parse("JP Japan 210 ms");
        expect(onlyDelay.delayMs == 210 && onlyDelay.lifeHours == 0 && onlyDelay.speedKbps == 0, "optional life and speed");

        Task.Marks noLife = Task.Marks.parse("SE 60 ms \u00B7 8 Mbps");
        expect(noLife.delayMs == 60 && noLife.lifeHours == 0 && noLife.speedKbps == 8_000, "optional life only");

        Task.Marks empty = Task.Marks.parse(null);
        expect(empty.delayMs == 0 && empty.lifeHours == 0 && empty.speedKbps == 0, "null title");

        Task.Marks garbage = Task.Marks.parse("plain server \u00B7 -5 h \u00B7 0 Mbps \u00B7 99999 ms");
        expect(garbage.delayMs == 0 && garbage.lifeHours == 0 && garbage.speedKbps == 0, "invalid numbers rejected");
    }

    private static List<OpenNodes.Node> nodes(String... links) {
        return OpenNodes.parse(String.join("\n", links)).nodes;
    }

    private static void ordering() {
        List<OpenNodes.Node> videoList = nodes(
            "trojan://x@1.0.0.1:443?sni=a.example#DE 60 ms",
            "trojan://x@1.0.0.2:443?sni=a.example#NL 150 ms \u00B7 4 h \u00B7 3 Mbps",
            "trojan://x@1.0.0.3:443?sni=a.example#FI 180 ms \u00B7 24 h \u00B7 12 Mbps",
            "trojan://x@1.0.0.4:443?sni=a.example&allowInsecure=1#SE 90 ms \u00B7 48 h \u00B7 30 Mbps");
        List<OpenNodes.Node> videoOrdered = Task.order(videoList, Task.Kind.VIDEO);
        expect(videoOrdered.size() == videoList.size(), "video keeps all nodes");
        expect(videoOrdered.get(0).name.startsWith("FI "), "long-lived fast verified server first for video");
        expect(videoOrdered.get(1).name.startsWith("NL "), "marked medium server second for video");
        expect(videoOrdered.get(2).name.startsWith("DE "), "unmarked server third for video");
        expect(videoOrdered.get(3).name.startsWith("SE "), "unverified server last");

        List<OpenNodes.Node> udpList = nodes(
            "vless://" + ID + "@2.0.0.1:443?security=tls&type=ws&path=/x&sni=a.example#WS 20 ms",
            "vless://" + ID + "@2.0.0.2:443?security=reality&pbk=" + KEY + "&sni=a.example#REALITY 40 ms",
            "hysteria2://x@2.0.0.3:443?sni=a.example#HY2 90 ms \u00B7 6 h",
            "hysteria2://x@2.0.0.4:443?sni=a.example#HY2 55 ms \u00B7 2 h");
        List<OpenNodes.Node> gamesOrdered = Task.order(udpList, Task.Kind.GAMES);
        expect(gamesOrdered.get(0).name.startsWith("HY2 55"), "fastest DATAGRAMS first for games");
        expect(gamesOrdered.get(1).name.startsWith("HY2 90"), "second DATAGRAMS second for games");
        expect(gamesOrdered.get(2).name.startsWith("REALITY "), "REALITY ahead of CARRIED");
        expect(gamesOrdered.get(3).name.startsWith("WS "), "CARRIED last");

        List<OpenNodes.Node> noUdp = Task.order(udpList, Task.Kind.CALLS, new Queue.Sight(true, false));
        expect(noUdp.get(0).name.startsWith("REALITY "), "noDatagrams demotes DATAGRAMS for calls");

        List<OpenNodes.Node> anyOrdered = Task.order(udpList, Task.Kind.ANY);
        expect(anyOrdered.equals(udpList), "ANY preserves order");
        List<OpenNodes.Node> aiOrdered = Task.order(udpList, Task.Kind.AI);
        expect(aiOrdered.equals(udpList), "AI preserves order");
    }

    private static void decisions() {
        expect(Task.decide(Task.Kind.VIDEO, Collections.emptyList()).picked == -1, "empty samples");
        expect(Task.decide(Task.Kind.VIDEO, Collections.singletonList(new Task.Sample(0, 0, 5000, 0, 0, true))).picked == -1, "dead tcp");

        // Video picks fastest meeting minimum speed, applies unverified discount.
        Task.Decision vid = Task.decide(Task.Kind.VIDEO, Arrays.asList(
            new Task.Sample(0, 40, 1500, 0, 0, true),
            new Task.Sample(1, 90, 6000, 0, 0, true),
            new Task.Sample(2, 50, 6500, 0, 0, false)));
        expect(vid.matched && vid.picked == 1, "verified 6 Mbps beats unverified 6.5 Mbps");

        Task.Decision vidFallback = Task.decide(Task.Kind.VIDEO, Arrays.asList(
            new Task.Sample(0, 80, 1200, 0, 0, true),
            new Task.Sample(1, 45, 500, 0, 0, true)));
        expect(!vidFallback.matched && vidFallback.picked == 1, "video fallback picks lowest TCP delay");

        // Calls strongly penalizes spread (jitter).
        Task.Decision calls = Task.decide(Task.Kind.CALLS, Arrays.asList(
            new Task.Sample(0, 50, 0, 70, 75, true),
            new Task.Sample(1, 60, 0, 95, 10, true),
            new Task.Sample(2, 30, 0, -1, -1, true)));
        expect(calls.matched && calls.picked == 1, "steady server beats jittery server for calls");

        Task.Decision callsFallback = Task.decide(Task.Kind.CALLS, Arrays.asList(
            new Task.Sample(0, 70, 0, 300, 20, true),
            new Task.Sample(1, 40, 0, -1, -1, true)));
        expect(!callsFallback.matched && callsFallback.picked == 1, "calls fallback when none fits");

        // Games picks smallest UDP delay within spread limit.
        Task.Decision games = Task.decide(Task.Kind.GAMES, Arrays.asList(
            new Task.Sample(0, 50, 0, 95, 10, true),
            new Task.Sample(1, 55, 0, 60, 20, true),
            new Task.Sample(2, 40, 0, 30, 90, true)));
        expect(games.matched && games.picked == 1, "games picks lowest valid UDP delay and rejects high spread");

        Task.Decision gamesFallback = Task.decide(Task.Kind.GAMES, Arrays.asList(
            new Task.Sample(0, 50, 0, 220, 10, true),
            new Task.Sample(1, 35, 0, 40, 120, true)));
        expect(!gamesFallback.matched && gamesFallback.picked == 1, "games fallback when none fits");

        expect(Task.decide(Task.Kind.ANY, Arrays.asList(
            new Task.Sample(0, 120, 0, 0, 0, true),
            new Task.Sample(1, 60, 0, 0, 0, true))).picked == 1, "ANY picks fastest TCP");
    }

    private static void meteredRule() {
        expect(Task.allowVideoDownload(false, false), "unmetered auto allowed");
        expect(Task.allowVideoDownload(false, true), "unmetered pressed allowed");
        expect(!Task.allowVideoDownload(true, false), "metered auto denied");
        expect(Task.allowVideoDownload(true, true), "metered pressed allowed");
    }

    public static void main(String[] args) {
        kindBasics();
        parseMarks();
        ordering();
        decisions();
        meteredRule();
        System.out.println("Task OK");
    }
}
