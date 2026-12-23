// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import org.proxyworkbench.vpn.servers.OpenNodes;

/** Server selection, UDP delay ranges, and report parsing for Games and calls. */
public final class CallsTest {
    private static void same(Object actual, Object expected) {
        if (!String.valueOf(expected).equals(String.valueOf(actual))) {
            throw new AssertionError("Expected " + expected + "\nReceived " + actual);
        }
    }

    private static void expect(boolean ok, String message) {
        if (!ok) throw new AssertionError(message);
    }

    public static void main(String[] args) throws Exception {
        // Lowest positive UDP wins among five or more candidates.
        List<Calls.Measured> five = Arrays.asList(
            new Calls.Measured("a", 120),
            new Calls.Measured("b", 95),
            new Calls.Measured("c", 52),
            new Calls.Measured("d", 78),
            new Calls.Measured("e", 61)
        );
        same(Calls.pickBest(five, "current", 110), "c");
        same(Calls.pickBest(five, null, 0), "c");

        // No UDP (-1 or 0) never wins, even when present server also has no UDP.
        List<Calls.Measured> none = Arrays.asList(
            new Calls.Measured("a", -1),
            new Calls.Measured("b", 0),
            new Calls.Measured("c", -1)
        );
        same(Calls.pickBest(none, "current", -1), null);
        same(Calls.pickBest(none, null, 0), null);

        List<Calls.Measured> mixed = Arrays.asList(
            new Calls.Measured("bad1", -1),
            new Calls.Measured("bad2", 0),
            new Calls.Measured("good", 140)
        );
        same(Calls.pickBest(mixed, "current", -1), "good");

        // Ties keep the present server (both via presentUdpMs and when present is in candidates).
        List<Calls.Measured> tied = Arrays.asList(
            new Calls.Measured("other", 80),
            new Calls.Measured("present", 80),
            new Calls.Measured("slower", 110)
        );
        same(Calls.pickBest(tied, "present", 80), null);
        same(Calls.pickBest(tied, "present", 0), null);
        same(Calls.pickBest(Collections.singletonList(new Calls.Measured("other", 80)), "present", 80), null);

        // Present server stays when gain is below 15 ms; switches at 15 ms or more.
        List<Calls.Measured> gain14 = Arrays.asList(
            new Calls.Measured("slightly-faster", 86),
            new Calls.Measured("same", 100)
        );
        same(Calls.pickBest(gain14, "present", 100), null);
        same(Calls.pickBest(gain14, "present", 0), "slightly-faster");
        List<Calls.Measured> gain15 = Collections.singletonList(new Calls.Measured("faster", 85));
        same(Calls.pickBest(gain15, "present", 100), "faster");
        List<Calls.Measured> slower = Collections.singletonList(new Calls.Measured("slower", 130));
        same(Calls.pickBest(slower, "present", 100), null);

        // Empty or null input never switches.
        same(Calls.pickBest(null, "present", 100), null);
        same(Calls.pickBest(Collections.emptyList(), "present", 100), null);

        // Sampling stop condition: 5 good servers, no remaining candidates, or 20 s limit.
        expect(!Calls.enough(4, 10, 19_999), "Should keep sampling below 5 servers and 20 s");
        expect(Calls.enough(5, 10, 1_000), "Should stop at 5 good servers");
        expect(Calls.enough(1, 0, 1_000), "Should stop when no candidates remain");
        expect(Calls.enough(1, 10, 20_000), "Should stop at 20 s limit");

        // Range classification and words in Russian and English.
        same(Calls.level(0), null);
        same(Calls.level(-1), Calls.Level.NONE);
        same(Calls.level(1), Calls.Level.GOOD);
        same(Calls.level(80), Calls.Level.GOOD);
        same(Calls.level(81), Calls.Level.CALLS);
        same(Calls.level(150), Calls.Level.CALLS);
        same(Calls.level(151), Calls.Level.SLOW);
        same(Calls.level(320), Calls.Level.SLOW);

        Texts.use("ru");
        same(Calls.verdict(0), null);
        same(Calls.verdict(-1), "Звонки и игры здесь могут не работать");
        same(Calls.verdict(1), "Хорошо для игр · 1 мс");
        same(Calls.verdict(80), "Хорошо для игр · 80 мс");
        same(Calls.verdict(81), "Подойдёт для звонков · 81 мс");
        same(Calls.verdict(150), "Подойдёт для звонков · 150 мс");
        same(Calls.verdict(151), "Задержка заметна · 151 мс");
        same(Calls.verdict(320), "Задержка заметна · 320 мс");

        Texts.use("en");
        same(Calls.verdict(0), null);
        same(Calls.verdict(-1), "Calls and games may not work here");
        same(Calls.verdict(1), "Good for games · 1 ms");
        same(Calls.verdict(80), "Good for games · 80 ms");
        same(Calls.verdict(81), "Fine for calls · 81 ms");
        same(Calls.verdict(150), "Fine for calls · 150 ms");
        same(Calls.verdict(151), "A delay is felt · 151 ms");
        same(Calls.verdict(320), "A delay is felt · 320 ms");

        // OpenNodes.Report parses optional udp pairs cleanly.
        OpenNodes.Report withUdp = new OpenNodes.Report("{\"now\":-1,\"rows\":[[0,20],[1,35]],\"udp\":[[0,45],[1,-1]]}");
        same(withUdp.udp.get(0), 45);
        same(withUdp.udp.get(1), -1);
        OpenNodes.Report withoutUdp = new OpenNodes.Report("{\"now\":-1,\"rows\":[[0,20]]}");
        expect(withoutUdp.udp.isEmpty(), "Missing udp should produce empty map");

        System.out.println("Calls OK");
    }
}
