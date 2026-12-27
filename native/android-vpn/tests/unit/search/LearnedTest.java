// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import org.proxyworkbench.vpn.search.AutoWay.Way;
import org.proxyworkbench.vpn.servers.OpenNodes;

/** What passed in each network: only the order of the next search, and never where the phone was. */
public final class LearnedTest {
    private static void expect(boolean ok) { if (!ok) throw new AssertionError(); }

    private static final long NOW = 1_800_000_000_000L, DAY = 86_400_000L;

    public static void main(String[] args) {
        OpenNodes.Node server = OpenNodes.parse("hysteria2://x@192.0.2.1:443?sni=a.example").nodes.get(0);
        Learned all = Learned.read("");
        expect(all.of("home", NOW).way == null && all.of("home", NOW).form == 0 && all.of(null, NOW) == Learned.Memory.NONE);
        all.put("home", all.of("home", NOW).with(Way.PUBLIC, server, NOW)).put("train", all.of("train", NOW).with(Way.TOR, null, NOW));
        all.put("home", all.of("home", NOW).with(2, NOW));
        Learned again = Learned.read(all.save());
        expect(again.of("home", NOW).way == Way.PUBLIC && again.of("home", NOW).kind == Queue.Kind.DATAGRAMS && again.of("home", NOW).form == 2);
        expect(again.of("train", NOW).way == Way.TOR && again.of("train", NOW).kind == null && again.of("other", NOW).way == null);
        // An own server or the way without one says nothing about the servers of strangers, so their kind stays.
        expect(again.of("home", NOW).with(Way.OWN, server, NOW).kind == Queue.Kind.DATAGRAMS);
        // Nothing of the server or its address is written.
        expect(!all.save().contains("192.0.2.1") && !all.save().contains("example"));
        // Old knowledge is none, and a clock that was wrong does not keep it for ever.
        expect(again.of("home", NOW + 31 * DAY).way == null && again.of("home", NOW - 2 * DAY).way == null && again.of("home", NOW + 29 * DAY).way == Way.PUBLIC);
        // A few networks are kept, the last ones.
        for (int i = 0; i < 40; i++) again.put("n" + i, again.of("n" + i, NOW).with(Way.OWN, null, NOW));
        expect(again.size() == 24 && again.of("n39", NOW).way == Way.OWN && again.of("home", NOW).way == null);
        // A file of another version is no reason for a failure.
        Learned odd = Learned.read("a SUBMARINE - 0 5\nb OWN - x 5\nc\n\nd WARP - 0 " + NOW + "\n");
        expect(odd.size() == 1 && odd.of("d", NOW).way == Way.WARP);
        expect(all.put(null, Learned.Memory.NONE).size() == 2);
        OpenNodes.Node second = OpenNodes.parse("trojan://x@second.example:443").nodes.get(0);
        Learned choices = Learned.read("home PUBLIC DATAGRAMS 2 " + NOW + "\n");
        expect(choices.of("home", NOW).preferred(NOW) == null);
        choices.put("home", choices.of("home", NOW).carried(server.key, NOW));
        choices.put("cell", Learned.Memory.NONE.carried(second.key, NOW));
        String saved = choices.save();
        expect(!saved.contains("example") && !saved.contains("192.0.2"));
        choices = Learned.read(saved);
        expect(choices.of("home", NOW).preferred(NOW).equals(server.key));
        expect(choices.of("cell", NOW).preferred(NOW).equals(second.key));
        expect(choices.of("cell", NOW).preferred(NOW - 1) == null);
        // Other successful probes do not extend the lifetime of a server.
        choices.put("home", choices.of("home", NOW).with(Way.OWN, null, NOW + DAY));
        expect(choices.of("home", NOW + 30 * DAY).preferred(NOW + 30 * DAY) == null);
        Learned expired = Learned.read(choices.save());
        expect(expired.prune(NOW + 30 * DAY));
        expect(!expired.save().contains(server.key) && !expired.save().contains(second.key));
        expect(expired.size() == 1 && expired.of("home", NOW + 30 * DAY).way == Way.OWN);
        expect(!expired.prune(NOW + 30 * DAY));
        OpenNodes list = OpenNodes.of(java.util.Arrays.asList(second, server));
        OpenNodes reordered = list.first(choices.of("home", NOW + DAY).preferred(NOW + DAY));
        expect(reordered.nodes.get(0).key.equals(server.key) && list.nodes.get(0).key.equals(second.key));
        expect(list.first("missing") == list && list.first(null) == list);
        choices.forgetServers();
        expect(!choices.save().contains(server.key) && !choices.save().contains(second.key));
        expect(choices.of("home", NOW + DAY).form == 2 && choices.of("home", NOW + DAY).way == Way.OWN);
        expect(!choices.save().contains("cell ")); // This network had only a server.
        // A new server must not refresh an unrelated 4.4 search result or change it on disable.
        String legacy = "home PUBLIC DATAGRAMS 2 " + NOW + "\n";
        Learned old = Learned.read(legacy);
        old.put("home", old.of("home", NOW).carried(server.key, NOW + 29 * DAY));
        Learned reset = Learned.read(old.save());
        reset.forgetServers();
        expect(reset.save().equals(legacy));
        expect(old.prune(NOW + 30 * DAY));
        Learned.Memory current = old.of("home", NOW + 30 * DAY);
        expect(current.way == null && current.kind == null && current.form == 0);
        expect(server.key.equals(current.preferred(NOW + 30 * DAY)));
        old.forgetServers();
        expect(old.size() == 0);
        expect(Learned.read("x PUBLIC - 0 1 link 1\n").size() == 0);
        expect(Learned.read(saved + new String(new char[8193])).size() == 0);
        for (int i = 0; i < 30; i++) choices.put("id" + i, Learned.Memory.NONE.carried(server.key, NOW));
        expect(Learned.read(choices.save()).size() == 24 && choices.of("cell", NOW).preferred(NOW) == null);
        System.out.println("Memory of networks OK");
    }
}
