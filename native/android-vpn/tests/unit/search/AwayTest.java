// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.proxyworkbench.vpn.servers.Flag;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.session.Recovery;
import org.proxyworkbench.vpn.state.Trouble;
import static org.proxyworkbench.vpn.search.AutoWay.Way.*;

/** Countries that the person has left out, and the way back to the server before a change by hand. */
public final class AwayTest {
    private static void expect(boolean ok, String what) { if (!ok) throw new AssertionError(what); }

    private static void same(Object actual, Object expected) { if (!expected.equals(actual)) throw new AssertionError("Expected " + expected + ", got " + actual); }

    private static Set<String> set(String... codes) { return new LinkedHashSet<>(Arrays.asList(codes)); }

    private static String place(OpenNodes.Node node) { return Flag.code(node.name); }

    /** The words of the computer, tests/unblock/service/test_unblock_avoid.py. */
    private static void rules() {
        same(Away.read("DE,PL,DE,germany,,X1,FR"), set("DE", "PL", "FR"));
        same(Away.read(""), set());
        same(Away.read(null), set());
        same(Away.save(Arrays.asList("DE", "nowhere", "PL")), "DE,PL");
        // A country cannot be chosen and left out at once, and the later word counts.
        same(Away.chosen(set("DE", "PL"), "PL"), set("DE"));
        same(Away.chosen(set("DE"), null), set("DE"));
        expect(Away.left(set("DE"), "DE") == null && Away.left(set("DE"), "PL").equals("PL") && Away.left(set("DE"), null) == null, "The chosen country");
        same(Away.ordered(set("PL", "DE"), Arrays.asList("AT", "DE", "nowhere")), Arrays.asList("PL", "DE", "AT"));
    }

    private static final OpenNodes MINE = OpenNodes.EMPTY.add(OpenNodes.parse("trojan://x@one.example:1#Germany\ntrojan://x@two.example:1#Poland\ntrojan://x@three.example:1#Quick"));

    /** Known places are left out, and one without a country may be tried. */
    private static void lists() {
        List<OpenNodes.Node> left = Away.without(MINE, set("DE"), AwayTest::place).nodes;
        same(left.size(), 2);
        expect(left.get(0).name.equals("Poland") && left.get(1).name.equals("Quick"), "The unknown one stays");
        expect(Away.without(MINE, set(), AwayTest::place) == MINE, "Without such a choice nothing is copied or read");
        same(Away.without(MINE.nodes, set("DE", "PL"), AwayTest::place).size(), 1);
        same(Away.without(MINE, set("DE", "PL"), node -> "DE").nodes.size(), 0);
        // A session that chooses among several servers gets an empty place for them, so the positions of its reports stay.
        String request = new String(MINE.choose(OpenNodes.Mode.AUTO, null).request(false, Collections.emptyList(), null, "", false, false, false, true,
            Collections.singleton(MINE.nodes.get(0).key), Collections.emptyMap()), java.nio.charset.StandardCharsets.US_ASCII);
        expect(!request.contains("one.example") && request.contains("two.example") && request.contains("\"Nodes\":[{},"), "The core does not hear of it");
    }

    /**
     * The answer of the engine to a check: three servers have opened a page, the fastest one stands in the country that is left
     * out, and nobody could tell where the third one is.
     */
    private static void fastest() {
        OpenNodes.Report report = new OpenNodes.Report("{\"now\":-1,\"rows\":[[0,20],[1,90],[2,70]],\"passed\":[0,1,2],\"places\":{\"0\":\"DE\",\"1\":\"PL\"}}");
        Set<String> away = set("DE");
        int best = -1;
        for (Map.Entry<Integer, Integer> row : report.delays.entrySet())
            if (!Away.closed(away, report.places.get(row.getKey())) && (best < 0 || row.getValue() < report.delays.get(best))) best = row.getKey();
        same(best, 2);
        expect(Away.seen(away, "DE") == Away.Seen.CLOSED && Away.seen(away, null) == Away.Seen.UNKNOWN && Away.seen(away, "PL") == Away.Seen.FINE
            && Away.seen(set(), "DE") == Away.Seen.FINE, "After the connection");
        expect(Away.seen(away, new String[]{"DE", "PL"}, "PL") == Away.Seen.CLOSED, "First hop left out");
        expect(Away.seen(away, new String[]{"FR", "PL"}, "DE") == Away.Seen.CLOSED, "Exit left out");
        expect(Away.seen(away, new String[]{"FR", "PL"}, "PL") == Away.Seen.FINE, "Both hops allowed");
        expect(Away.seen(away, null, null) == Away.Seen.UNKNOWN, "Unknown single server");
        expect(Away.seen(set(), new String[]{"DE", "PL"}, "PL") == Away.Seen.FINE, "Nothing left out for pair");
    }

    /** Of two servers in a row neither may stand there. */
    private static void pairs() {
        List<Pairs.Found> found = Arrays.asList(new Pairs.Found(0, 1, 10, "DE", "PL"), new Pairs.Found(2, 1, 20, "FR", "PL"), new Pairs.Found(2, 0, 5, "FR", "DE"));
        List<Pairs.Found> left = Away.pairs(found, set("DE"));
        expect(left.size() == 1 && left.get(0).ms == 20, "Only the pair outside of it");
        expect(Away.pairs(found, set()) == found, "Nothing left out");
    }

    // ---- The end of a search ----

    private static class Phone implements AutoWay.Phone {
        boolean barred, limited;
        String wish;
        final java.util.Queue<AutoWay.Way> uses = new java.util.ArrayDeque<>();
        long clock;
        @Override public boolean ownKeys() { return true; }
        @Override public boolean freshKeys() { return false; }
        @Override public boolean strangersAllowed() { return true; }
        @Override public boolean limited() { return limited; }
        @Override public boolean hide() { return false; }
        @Override public String wish() { return wish; }
        @Override public boolean hides() { return false; }
        @Override public boolean reserve() { return true; }
        @Override public boolean warp() { return false; }
        @Override public boolean tor() { return false; }
        @Override public void look() { }
        @Override public boolean barred() { return barred; }
        @Override public AutoWay.Way session() { return null; }
        @Override public void use(AutoWay.Way way) { uses.add(way); }
        @Override public void collect() { }
        @Override public void stop() { }
        @Override public void rest() { }
        @Override public AutoWay.Way back() { return null; }
        @Override public long now() { return clock; }
    }

    private static String end(boolean barred, String wish, boolean limited, String... codes) {
        Phone phone = new Phone();
        phone.barred = barred;
        phone.wish = wish;
        phone.limited = limited;
        AutoWay run = new AutoWay(phone);
        run.start();
        for (int i = 0; run.running(); i++) run.fail(codes[Math.min(i, codes.length - 1)]);
        return run.reason();
    }

    private static void words() {
        same(end(true, null, false, "no_key"), AutoWay.AWAY);
        same(end(true, null, false, "no_key", "subscription_unreachable", "bypass_fails"), AutoWay.AWAY);
        same(end(false, null, false, "no_key"), "no_key");             // a list that has left nothing out is not blamed
        same(end(true, null, true, "no_key"), "allowed_only");          // the network explains more
        same(end(true, AutoWay.SERVICES, false, "no_key"), AutoWay.SERVICES);
        same(end(true, null, false, "not_saved"), "not_saved");
        same(Trouble.of(AutoWay.AWAY), Trouble.Reason.AVOIDED);
        same(Trouble.bright(Trouble.Reason.AVOIDED, Trouble.help(Trouble.Reason.AVOIDED, false, true, false)), Trouble.Help.COUNTRIES);
        expect(Trouble.help(Trouble.Reason.AVOIDED, false, true, false).contains(Trouble.Help.RETRY)
            && Trouble.help(Trouble.Reason.AVOIDED, false, false, false).contains(Trouble.Help.ALLOW_OTHERS), "The buttons");
    }

    // ---- The previous server ----

    private static void previous() {
        String key = MINE.nodes.get(1).key, other = MINE.nodes.get(0).key;
        Previous last = Previous.of(MINE.choose(OpenNodes.Mode.AUTO, null), key, "PL", false, 1_000);
        expect(last != null && last.list.nodes.size() == 1 && last.node.key.equals(key) && !last.stranger() && last.country.equals("PL"), "That server alone");
        expect(last.offered(other, 1_000) && last.offered(other, 1_000 + Previous.LIMIT_MS - 1), "Two minutes");
        expect(!last.offered(other, 1_000 + Previous.LIMIT_MS) && last.left(1_000 + Previous.LIMIT_MS) == 0, "And no longer");
        expect(!last.offered(key, 1_000) && !last.offered(null, 1_000), "Not while it is in use, and not without a connection");
        same(last.from(50_000).left(50_000), Previous.LIMIT_MS);      // a search can take longer than that, so the time begins with its end
        // Where a stranger has made the server, that is remembered, because another consent belongs to it.
        OpenNodes mixed = MINE.add(OpenNodes.parse("trojan://y@far.example:1#Japan").ofStrangers());
        String far = mixed.nodes.get(3).key;
        expect(Previous.of(mixed.choose(OpenNodes.Mode.PICKED, far), far, null, false, 0).stranger(), "A server of a stranger");
        // Nothing to return to by itself.
        expect(Previous.of(MINE.choose(OpenNodes.Mode.ALONE, null), key, null, false, 0) == null && Previous.of(MINE, "gone", null, false, 0) == null
            && Previous.of(MINE, null, null, false, 0) == null && Previous.of(null, key, null, false, 0) == null
            && Previous.of(MINE.through(OpenNodes.TOR), key, null, false, 0) == null, "Without a server");
        Map<String, Object> pair = new HashMap<>(MINE.nodes.get(0).options);
        pair.put(Pairs.BEFORE, MINE.nodes.get(1).options);
        OpenNodes.Node both = OpenNodes.Node.build(pair, "x");
        OpenNodes two = MINE.add(OpenNodes.own(Collections.singletonList(both)));
        expect(Previous.of(two.choose(OpenNodes.Mode.PICKED, both.key), both.key, null, false, 0) == null, "Half of two servers is no way back");
    }

    /** The search that only asks the previous server: when it is silent, the connection of now goes on. */
    private static void silentPrevious() {
        boolean[] back = {false};
        Phone phone = new Phone() {
            @Override public AutoWay.Way back() {
                back[0] = true;
                return PUBLIC;
            }
        };
        AutoWay run = new AutoWay(phone).first(OWN);
        run.move();
        same(phone.uses.peek(), OWN);
        expect(run.giveUp() && back[0] && run.chosen() == PUBLIC && !run.running(), "The new server stays");
        same(phone.uses.size(), 1); // no other one was asked for
        run.health(Health.of(MINE, Recovery.Phase.WORKS, null, Health.OFF, 1));
        expect(!run.failed(), "And it is watched on");
    }

    public static void main(String[] args) throws Exception {
        rules();
        lists();
        fastest();
        pairs();
        words();
        previous();
        silentPrevious();
        System.out.println("Countries that are left out and the previous server OK");
    }
}
