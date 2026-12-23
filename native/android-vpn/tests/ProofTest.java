// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/** What the core is told about servers of strangers, and what it tells about them. engine/guard_test.go has the other side. */
public final class ProofTest {
    private static void expect(boolean ok) { if (!ok) throw new AssertionError(); }

    private static Map<String, Object> request(OpenNodes nodes, Set<String> bad, boolean ask, String proven, boolean plain) {
        byte[] plainRequest = nodes.request(false, Collections.emptyList());
        ByteBuffer frame = ByteBuffer.wrap(Proof.guarded(plainRequest, nodes, bad, ask, proven, 20_000, plain, "Стоп", "\"why\""));
        expect(frame.getInt() == frame.remaining());
        Map<String, Object> whole = Json.read(new String(frame.array(), 4, frame.remaining(), StandardCharsets.US_ASCII));
        expect(((List<?>) whole.get("Nodes")).size() == nodes.nodes.size() && whole.get("Everything").equals(true)); // the rest is as it was
        return whole;
    }

    private static Proof proof(String text) { return new OpenNodes.Report("{\"now\":0,\"rows\":null,\"proof\":{\"at\":0," + text + "}}").proof; }

    private static String text(byte[] frame) { return new String(frame, 4, frame.length - 4, StandardCharsets.US_ASCII); }

    private static List<Object> list(Long... values) { return Arrays.asList((Object[]) values); }

    public static void main(String[] args) throws Exception {
        OpenNodes own = OpenNodes.EMPTY.add(OpenNodes.parse("trojan://x@a.example:1#a"));
        OpenNodes both = own.add(OpenNodes.parse("trojan://x@b.example:1#b\ntrojan://x@c.example:1#c").ofStrangers());
        String c = both.nodes.get(2).key;
        // Own servers alone change nothing, and neither does a session without a server.
        byte[] before = own.request(false, Collections.emptyList());
        expect(Proof.guarded(before, own, Collections.emptySet(), true, "", 1, true, "a", "b") == before);
        OpenNodes alone = both.choose(OpenNodes.Mode.ALONE, null);
        before = alone.request(false, Collections.emptyList());
        expect(Proof.guarded(before, alone, Collections.emptySet(), false, "", 1, false, "a", "b") == before);

        Map<String, Object> sent = request(both, Collections.emptySet(), false, "", false);
        expect(sent.get("Strangers").equals(list(1L, 2L)) && sent.get("Notice").equals(Arrays.asList("Стоп", "\"why\"")));
        for (String name : new String[]{"Bad", "Proven", "Plain"}) expect(!sent.containsKey(name));
        // A server that is closed for good stays closed, also when the choice names it.
        Set<String> bad = new HashSet<>(Collections.singleton(both.nodes.get(2).place()));
        sent = request(both.choose(OpenNodes.Mode.PICKED, c), bad, false, "0:19990 2:19000 x 5:20001", true);
        expect(sent.get("Bad").equals(list(2L)) && sent.get("Pick").equals(2L) && sent.get("Plain").equals(true));
        expect(sent.get("Proven").equals(list(0L))); // the others are too old, or come from a clock that was wrong
        // The person wants to be asked first, so no server of a stranger takes the place of the own one.
        expect(request(both, Collections.emptySet(), true, "", false).get("Bad").equals(list(1L, 2L)));
        // The ban is on the server. The lists have the same one with another fingerprint, path, name or account as well.
        OpenNodes many = own.add(OpenNodes.parse("trojan://x@Bad.example.:1?fp=chrome#1\ntrojan://x@bad.example:1?fp=firefox#2\ntrojan://y@bad.example:2#3\ntrojan://x@good.example:1#4").ofStrangers());
        expect(many.nodes.size() == 5 && !many.nodes.get(1).key.equals(many.nodes.get(2).key));
        expect(request(many, Collections.singleton(many.nodes.get(1).place()), false, "", false).get("Bad").equals(list(1L, 2L, 3L)));
        expect(request(many, Collections.emptySet(), false, "", false).get("Aliases").equals(Collections.singletonList(list(1L, 2L, 3L))));
        expect(!sent.containsKey("Aliases"));
        // The own server is never closed, whatever the file says.
        expect(!request(both, Collections.singleton(both.nodes.get(0).place()), false, "", false).containsKey("Bad"));
        // A service check, lists and updates number their own shorter list. A refused carrier fails closed.
        Map<String, Object> look = new java.util.LinkedHashMap<>();
        Proof.carriers(look, both, Arrays.asList(both.nodes.get(2), both.nodes.get(0)), node -> true);
        expect(look.get("Strangers").equals(list(0L)) && ((List<?>) look.get("Nodes")).size() == 2);
        look.clear();
        Proof.carriers(look, both, Collections.singletonList(both.nodes.get(0)), node -> false);
        expect(!look.containsKey("Strangers"));
        look.clear();
        try {
            Proof.carriers(look, both, Collections.singletonList(both.nodes.get(2)), node -> false);
            throw new AssertionError();
        } catch (OpenNodes.Failure refused) { expect(look.isEmpty()); }

        // Every good certificate is remembered, and a site that has changed is not held against the next server.
        expect(proof("\"word\":\"unclear\",\"sites\":[4,0]").proven("0:19990 2:19000", 20_000).equals("0:20000 4:20000") && proof("\"word\":\"silent\"").proven("", 1).isEmpty());
        expect(proof("\"word\":\"doubt\",\"sites\":[1],\"lost\":[3]").proven("1:19999 3:19999", 20_000).equals("1:20000"));

        // Through Tor the core has one server, whatever the saved list holds, and it is a stranger's. WARP is none of a list.
        for (OpenNodes saved : new OpenNodes[]{own, both, OpenNodes.EMPTY}) {
            byte[] frame = saved.through(OpenNodes.TOR).request(false, Collections.emptyList());
            Map<String, Object> tor = Json.read(text(Proof.guarded(frame, saved.through(OpenNodes.TOR), new HashSet<>(Arrays.asList(both.nodes.get(1).place(), both.nodes.get(2).place())), false, "", 1, false, "a", "b")));
            expect(tor.get("Strangers").equals(list(0L)) && !tor.containsKey("Bad") && !tor.containsKey("Aliases") && tor.containsKey("Notice"));
            OpenNodes warp = saved.through(OpenNodes.Node.build(OpenNodesTest.warp(), "WARP"));
            byte[] same = warp.request(false, Collections.emptyList());
            expect(Proof.guarded(same, warp, Collections.emptySet(), false, "", 1, false, "a", "b") == same);
        }
        // A server that was refused carries nothing, also one of the person.
        byte[] frame = own.request(false, Collections.emptyList());
        expect(Json.read(text(Proof.guarded(frame, own, Collections.emptySet(), Collections.singleton(own.nodes.get(0).key), false, "", 1, false, "a", "b"))).get("Bad").equals(list(0L)));

        OpenNodes.Report report = new OpenNodes.Report("{\"now\":1,\"rows\":null,\"real\":9,\"proof\":{\"at\":1,\"word\":\"genuine\",\"sites\":[2],\"opened\":[0,1],\"first\":true,\"closed\":true},\"plain\":[3,1,2]}");
        expect(report.proof.at == 1 && !report.proof.over() && report.proof.sites.equals(Arrays.asList(2)) && report.proof.opened.size() == 2 && report.proof.first
            && report.proof.closed && report.stopped == 3 && report.raised == 1 && report.pages == 2);
        report = new OpenNodes.Report("{\"now\":-1,\"rows\":null,\"proof\":{\"at\":0,\"word\":\"forged\"}}");
        expect(report.proof.forged() && report.proof.over() && !report.proof.closed && report.stopped == 0 && report.pages == 0);
        expect(proof("\"word\":\"doubt\"").over() && proof("\"word\":\"mute\"").over() && !proof("\"word\":\"mute\"").forged() && !proof("\"word\":\"silent\"").over());
        expect(!proof("\"word\":\"genuine\"").genuine());
        expect(proof("\"word\":\"genuine\",\"sites\":[0,1]").genuine());
        expect(!proof("\"word\":\"silent\"").genuine());
        expect(!proof("\"word\":\"unclear\",\"sites\":[0,1]").genuine());
        expect(new OpenNodes.Report("{\"now\":-1,\"rows\":null}").proof == null);
        System.out.println("Servers of strangers OK");
    }
}
