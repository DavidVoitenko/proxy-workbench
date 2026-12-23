// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.session;

import org.proxyworkbench.vpn.search.Must;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Calls;
import org.proxyworkbench.vpn.state.Texts;
import org.proxyworkbench.vpn.state.TileTest;

/** The screen never claims more than the core has seen. */
public final class HealthTest {
    private static void expect(boolean ok) { if (!ok) throw new AssertionError(); }

    private static void same(Object actual, Object expected) {
        if (!String.valueOf(expected).equals(String.valueOf(actual))) throw new AssertionError("Expected " + expected + "\nReceived " + actual);
    }

    private static final OpenNodes AUTO = OpenNodes.EMPTY.add(OpenNodes.parse("trojan://x@a.example:1#Home\ntrojan://x@b.example:1#Office"));
    private static Health now = Health.OFF;
    private static long clock;

    private static Health.State step(OpenNodes nodes, Recovery.Phase phase, String report) throws Exception {
        now = Health.of(nodes, phase, report == null ? null : new OpenNodes.Report(report), now, ++clock);
        // Whatever happened, there are words for it in every language, and no raw code in them.
        for (String language : Texts.LANGUAGES) {
            Texts.use(language);
            String text = now.title() + now.line();
            if (now.title().isEmpty() || text.matches("(?s).*\\bnull\\b.*") || text.contains("_") || text.contains("%")) throw new AssertionError(language + ": " + text);
        }
        Texts.use("ru");
        return now.state;
    }

    /** Sites that have to open. The page names only what the server in use has shown. */
    private static void sites() throws Exception {
        java.util.List<String> sites = java.util.Arrays.asList("one.example", "two.example"), none = java.util.Collections.emptyList();
        java.util.Map<String, String> codes = new java.util.HashMap<>();
        Texts.use("ru");
        expect(Must.text(none, codes) == null && Must.text(sites, codes) == null && !Must.closed(sites, codes)); // nobody has asked
        codes.put("one.example", "");
        codes.put("chatgpt", "site_country");
        same(Must.text(sites, codes), "Проверено, открывается: \u2068one.example\u2069");
        codes.put("two.example", "");
        same(Must.text(sites, codes), "Проверено, открывается: \u2068one.example\u2069, \u2068two.example\u2069");
        expect(Must.text(none, codes) == null && !Must.closed(sites, codes));
        codes.put("two.example", "site_refused");
        same(Must.text(sites, codes), "Сейчас не открывается: \u2068two.example\u2069");
        expect(Must.closed(sites, codes) && !Must.closed(sites.subList(0, 1), codes));
        // A name in another script is written as the person has typed it.
        java.util.List<String> typed = OpenNodes.typed("https://bücher.example/a\nпример.example");
        same(OpenNodes.spoken(typed), "[bücher.example, пример.example]");
        same(OpenNodes.typed(String.join("\n", OpenNodes.spoken(typed))), typed);
        same(Must.none(typed.subList(1, 2)), "Не нашли сервер, который открывает \u2068пример.example\u2069");
        same(Must.none(sites.subList(0, 1)), "Не нашли сервер, который открывает \u2068one.example\u2069");
    }

    /** Calls and games need datagrams. Without an answer the page says nothing. */
    private static void calls(Recovery.Phase works) throws Exception {
        String report = "{\"now\":0,\"rows\":[[0,40]],\"real\":44%s}";
        for (String[] row : new String[][]{{"", "0"}, {",\"calls\":84", "84"}, {",\"calls\":-1", "-1"}}) {
            OpenNodes.Report found = new OpenNodes.Report(String.format(report, row[0]));
            same(Health.of(AUTO, works, found, Health.OFF, 1).calls, row[1]);
            same(Health.of(AUTO.rules(false, false), works, found, Health.OFF, 1).calls, "0"); // a call may go past the server there
            same(Health.of(AUTO, Recovery.Phase.CHECKING, found, Health.OFF, 1).calls, "0");
        }
        for (String language : Texts.LANGUAGES) {
            Texts.use(language);
            java.util.Set<String> texts = new java.util.HashSet<>();
            for (int calls : new int[]{1, Calls.LAG_MS, Calls.LAG_MS + 1, 4000, -1}) texts.add(Calls.text(calls, false));
            texts.add(Calls.text(-1, true));
            expect(texts.size() == 6 && Calls.text(0, false) == null && Calls.text(0, true) == null);
            for (String text : texts) expect(!text.contains("_") && !text.contains("%"));
        }
        Texts.use("ru");
        same(Calls.text(84, false), "Для звонков и игр подходит · отклик 84 мс");
        same(Calls.text(310, false), "Звонки возможны, но с задержкой · 310 мс");
        same(Calls.text(-1, false), "Звонки и игры здесь могут не работать");
        same(Calls.text(-1, true), "Звонки и игры здесь могут не работать. Среди проверенных серверов подходящего нет.");
    }

    public static void main(String[] args) throws Exception {
        Recovery.Phase works = Recovery.Phase.WORKS, checking = Recovery.Phase.CHECKING;
        // The first moment has no network yet. If none comes, the screen says so.
        clock = 1000;
        same(step(AUTO, Recovery.Phase.WAITING, null), "STARTING");
        clock += Health.FIRST_MS;
        same(step(AUTO, Recovery.Phase.WAITING, null), "NO_NETWORK");
        // A started service, an open TUN and a node that answered a test are not a connection.
        same(step(AUTO, checking, null), "STARTING");
        same(step(AUTO, checking, "{\"now\":0,\"rows\":[[0,90],[1,120]]}"), "STARTING");
        same(step(AUTO, works, "{\"now\":0,\"rows\":[[0,90]]}"), "STARTING");
        expect(!now.good() && !now.line().contains("Подключено"));
        same(step(AUTO, works, "{\"now\":9,\"rows\":null,\"real\":80}"), "STARTING"); // no such key
        same(step(AUTO, works, "{\"now\":1,\"rows\":[[0,0],[1,120]],\"real\":150}"), "CONNECTED");
        expect(now.good() && now.server.equals("Office") && now.ms == 150 && !now.cut && !now.stranger);
        same(now.line(), "Подключено · \u2068Office\u2069 · 150 мс");
        long since = now.since;
        step(AUTO, works, "{\"now\":1,\"rows\":[[1,120]],\"real\":170}");
        expect(now.since == since && now.ms == 170);
        // The network lets connections begin and stops them. The screen must not promise sites.
        step(AUTO, works, "{\"now\":1,\"rows\":[[1,120]],\"real\":170,\"cut\":true}");
        expect(now.cut && now.line().contains("обрывает"));

        // The key stopped answering. Before another one is found nothing is connected.
        same(step(AUTO, works, "{\"now\":-1,\"rows\":[[1,120]]}"), "SEARCHING");
        same(step(AUTO, works, "{\"now\":0,\"rows\":[[0,70],[1,0]],\"real\":95}"), "CONNECTED");
        same(now.server, "Home");

        // Another network. The key is looked for again, and all traffic waits.
        same(step(AUTO, Recovery.Phase.WAITING, null), "NO_NETWORK");
        expect(!now.ordinary && now.server == null && now.ms == 0);
        step(AUTO, works, "{\"now\":1,\"rows\":[[1,120]],\"real\":170}");
        same(step(AUTO, Recovery.Phase.SETTLING, null), "SEARCHING");
        same(step(AUTO, checking, null), "SEARCHING");
        expect(now.busy() && !now.ordinary);

        // What has worked once may be called weak. What never has is still being looked for.
        expect(now.worked && !Health.OFF.worked && !Health.stopped(1).worked);
        expect(!Health.of(AUTO, checking, null, Health.OFF, 1).worked && !Health.of(AUTO, works, new OpenNodes.Report("{\"now\":0,\"rows\":[[0,90]]}"), Health.OFF, 1).worked);

        // The four reasons are different advice for the person.
        String[][] reasons = {{"keys", "NO_KEY"}, {"offline", "NO_INTERNET"}, {"allowed_only", "ALLOWED_ONLY"}, {"unclear", "UNCLEAR"}, {"later", "UNCLEAR"}};
        for (String[] row : reasons) {
            same(step(AUTO.rules(false, false), works, "{\"now\":-1,\"rows\":[[0,0]],\"why\":\"" + row[0] + "\"}"), row[1]);
            expect(!now.good() && now.ordinary); // sites without a block stay open in this mode
            same(step(AUTO.rules(true, false), Recovery.Phase.FAILED, "{\"now\":-1,\"rows\":[[0,0]],\"why\":\"" + row[0] + "\"}"), row[1]);
            expect(!now.good() && !now.ordinary);
        }
        same(step(AUTO, Recovery.Phase.FAILED, null), "UNCLEAR"); // the core ended without a word
        expect(!now.ordinary);
        // An old report with an answer does not outlive its attempt.
        same(step(AUTO, Recovery.Phase.FAILED, "{\"now\":1,\"rows\":[[1,9]],\"real\":50}"), "UNCLEAR");
        for (Recovery.Phase phase : new Recovery.Phase[]{Recovery.Phase.HELD, Recovery.Phase.HALTED}) same(step(AUTO, phase, null), "STOPPED");

        // Without a server only an opened site counts.
        same(step(OpenNodes.EMPTY, works, null), "STARTING");
        expect(now.ordinary);
        same(step(OpenNodes.EMPTY, works, "{\"now\":-1,\"rows\":null}"), "STARTING");
        same(step(OpenNodes.EMPTY, works, "{\"now\":-1,\"rows\":null,\"real\":210,\"sites\":[[0,210],[1,0],[2,-2]]}"), "BYPASS");
        same(now.sites, "[YouTube]");
        same(now.line(), "Включено, без сервера · YouTube");
        same(step(OpenNodes.EMPTY, works, "{\"now\":-1,\"rows\":null,\"sites\":[[0,0],[1,0],[2,0]],\"why\":\"blocked\"}"), "BYPASS_FAILS");
        expect(now.line().contains("Нужен сервер"));
        same(step(OpenNodes.EMPTY, checking, null), "STARTING"); // there is no key to look for

        OpenNodes strange = OpenNodes.EMPTY.add(OpenNodes.parse("trojan://x@c.example:1#Free").ofStrangers());
        step(strange, works, "{\"now\":0,\"rows\":[[0,40]],\"real\":44}");
        expect(now.stranger && now.line().contains("незнакомца") && now.line().contains("пароли"));
        // A network that cuts downloads is one more reason for words, not a replacement of the warning.
        step(strange, works, "{\"now\":0,\"rows\":[[0,40]],\"real\":44,\"cut\":true}");
        expect(now.line().contains("незнакомца") && now.line().contains("обрывает"));
        same(Health.stopped(5).state, "STOPPED");
        expect(Health.OFF.ordinary && Health.OFF.title().equals("Не подключено"));
        for (Health.State state : Health.State.values()) if (state != Health.State.OFF && state != Health.State.STOPPED) expect(state.name().length() > 0);
        calls(works);
        sites();
        System.out.println("Connection states OK");
        TileTest.main(args);
    }
}
