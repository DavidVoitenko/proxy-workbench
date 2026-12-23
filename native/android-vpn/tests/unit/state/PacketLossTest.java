// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.Arrays;
import org.proxyworkbench.vpn.search.Task;
import org.proxyworkbench.vpn.servers.OpenNodes;

/** Unit checks for UDP packet loss borders, EN/RU words, JSON parsing, and loss-aware server ranking. */
public final class PacketLossTest {
    private static void same(Object actual, Object expected) {
        if (!String.valueOf(expected).equals(String.valueOf(actual))) {
            throw new AssertionError("Expected " + expected + "\nReceived " + actual);
        }
    }

    private static void expect(boolean ok, String message) {
        if (!ok) throw new AssertionError(message);
    }

    public static void main(String[] args) throws Exception {
        // Level borders: 0-1% good, 2-5% fair, >5% poor, <0 unknown.
        same(PacketLoss.level(-1), null);
        same(PacketLoss.level(0), PacketLoss.Level.GOOD);
        same(PacketLoss.level(1), PacketLoss.Level.GOOD);
        same(PacketLoss.level(2), PacketLoss.Level.FAIR);
        same(PacketLoss.level(5), PacketLoss.Level.FAIR);
        same(PacketLoss.level(6), PacketLoss.Level.POOR);
        same(PacketLoss.level(33), PacketLoss.Level.POOR);
        same(PacketLoss.level(100), PacketLoss.Level.POOR);

        Texts.use("en");
        same(PacketLoss.word(-1), null);
        same(PacketLoss.word(0), "good");
        same(PacketLoss.word(1), "good");
        same(PacketLoss.word(2), "fair");
        same(PacketLoss.word(5), "fair");
        same(PacketLoss.word(6), "poor");
        same(PacketLoss.line(-1), null);
        same(PacketLoss.line(0), "Lost packets: 0% \u00B7 good");
        same(PacketLoss.line(5), "Lost packets: 5% \u00B7 fair");
        same(PacketLoss.line(30), "Lost packets: 30% \u00B7 poor");
        same(Lang.t("loss_measuring"), "Checking lost packets\u2026");

        Texts.use("ru");
        same(PacketLoss.word(0), "\u0445\u043E\u0440\u043E\u0448\u043E");
        same(PacketLoss.word(1), "\u0445\u043E\u0440\u043E\u0448\u043E");
        same(PacketLoss.word(2), "\u0442\u0435\u0440\u043F\u0438\u043C\u043E");
        same(PacketLoss.word(5), "\u0442\u0435\u0440\u043F\u0438\u043C\u043E");
        same(PacketLoss.word(6), "\u043F\u043B\u043E\u0445\u043E");
        same(PacketLoss.line(0), "\u041F\u043E\u0442\u0435\u0440\u0438 \u043F\u0430\u043A\u0435\u0442\u043E\u0432: 0% \u00B7 \u0445\u043E\u0440\u043E\u0448\u043E");
        same(PacketLoss.line(5), "\u041F\u043E\u0442\u0435\u0440\u0438 \u043F\u0430\u043A\u0435\u0442\u043E\u0432: 5% \u00B7 \u0442\u0435\u0440\u043F\u0438\u043C\u043E");
        same(PacketLoss.line(30), "\u041F\u043E\u0442\u0435\u0440\u0438 \u043F\u0430\u043A\u0435\u0442\u043E\u0432: 30% \u00B7 \u043F\u043B\u043E\u0445\u043E");
        same(Lang.t("loss_measuring"), "\u041F\u0440\u043E\u0432\u0435\u0440\u044F\u0435\u043C \u043F\u043E\u0442\u0435\u0440\u0438 \u043F\u0430\u043A\u0435\u0442\u043E\u0432\u2026");

        // No forbidden punctuation or words in loss strings.
        for (String lang : new String[]{"en", "ru"}) {
            for (String key : new String[]{"loss_good", "loss_fair", "loss_poor", "loss_line", "loss_measuring"}) {
                String val = Texts.load(lang).get(key);
                expect(val != null && !val.isEmpty(), "Missing " + lang + " " + key);
                expect(!val.contains("!") && !val.contains("\u2014"), "Forbidden punctuation in " + lang + " " + key);
            }
        }

        // Parse examination JSON.
        PacketLoss.Result parsed = PacketLoss.Result.parse("{\"id\":10001,\"kind\":\"loss\",\"delay\":42,\"spread\":11,\"loss\":30,\"sent\":20,\"got\":14}");
        expect(parsed != null && parsed.delayMs == 42 && parsed.spreadMs == 11 && parsed.lossPct == 30 && parsed.sent == 20 && parsed.got == 14, "JSON parse");
        same(PacketLoss.Result.parse("not-json"), null);

        // Remember / known cache.
        PacketLoss.remember("srv-a", 12);
        same(PacketLoss.known("srv-a"), 12);
        same(PacketLoss.known("srv-b"), -1);

        // OpenNodes.Report parses optional loss pairs.
        OpenNodes.Report withLoss = new OpenNodes.Report("{\"now\":-1,\"rows\":[[0,20],[1,35]],\"udp\":[[0,45],[1,55]],\"loss\":[[0,0],[1,33]]}");
        same(withLoss.loss.get(0), 0);
        same(withLoss.loss.get(1), 33);
        OpenNodes.Report withoutLoss = new OpenNodes.Report("{\"now\":-1,\"rows\":[[0,20]]}");
        expect(withoutLoss.loss.isEmpty(), "Missing loss should produce empty map");

        // Calls.pickBest prefers lossless server over slightly faster lossy server.
        same(Calls.pickBest(Arrays.asList(
            new Calls.Measured("fast-lossy", 40, 15),
            new Calls.Measured("steady-clean", 60, 0)
        ), "current", 80, 0), "steady-clean");

        // Switches away from lossy current server even if its raw delay is slightly lower.
        same(Calls.pickBest(Arrays.asList(
            new Calls.Measured("present", 50, 10),
            new Calls.Measured("clean", 65, 0)
        ), "present", 50, 10), "clean");

        // Equal delay breaks tie toward fewer lost packets.
        same(Calls.pickBest(Arrays.asList(
            new Calls.Measured("present", 60, 2),
            new Calls.Measured("clean", 60, 0)
        ), "present", 60, 2), "clean");

        // Task.decide rejects >5% loss and prefers 0% over 5% when answers are alike.
        for (Task.Kind kind : new Task.Kind[]{Task.Kind.CALLS, Task.Kind.GAMES}) {
            Task.Decision rejected = Task.decide(kind, Arrays.asList(
                new Task.Sample(0, 30, 0, 40, 5, 10, true),
                new Task.Sample(1, 50, 0, 70, 10, 0, true)
            ));
            expect(rejected.matched && rejected.picked == 1, kind + " should reject >5% loss");

            Task.Decision alike = Task.decide(kind, Arrays.asList(
                new Task.Sample(0, 40, 0, 55, 10, 5, true),
                new Task.Sample(1, 45, 0, 65, 10, 0, true)
            ));
            expect(alike.matched && alike.picked == 1, kind + " should prefer 0% over 5% loss");

            Task.Decision fallback = Task.decide(kind, Arrays.asList(
                new Task.Sample(0, 80, 0, 40, 5, 25, true),
                new Task.Sample(1, 45, 0, 50, 5, 20, true)
            ));
            expect(!fallback.matched && fallback.picked == 1, kind + " fallback when all lose >5%");
        }

        System.out.println("PacketLoss OK");
    }
}
