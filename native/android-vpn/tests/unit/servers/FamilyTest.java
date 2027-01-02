// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.servers;

import java.io.IOException;
import java.net.InetAddress;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import org.proxyworkbench.vpn.state.Json;

/** The message about a new address, the way back, and one transfer of finds between two devices. No network but the loopback. */
public final class FamilyTest {
    private static void expect(boolean ok, String message) { if (!ok) throw new AssertionError(message); }

    private interface Action { void run() throws Exception; }

    private static void refuse(String code, Action action) throws Exception {
        try { action.run(); }
        catch (OpenNodes.Failure failure) {
            expect(failure.code.equals(code), "expected " + code + ", got " + failure.code);
            return;
        }
        throw new AssertionError("accepted, expected " + code);
    }

    private static List<OpenNodes.Node> nodes(Map<String, Object> example, String name) {
        List<OpenNodes.Node> result = new ArrayList<>();
        for (Object row : Json.list(Json.object(example.get("nodes")), name)) result.add(OpenNodes.Node.build(Json.object(row), "Home " + result.size()));
        return result;
    }

    private static OpenNodes.Node trojan(String host) {
        Map<String, Object> raw = new LinkedHashMap<>();
        raw.put("type", "trojan");
        raw.put("server", host);
        raw.put("port", 443L);
        raw.put("password", "secret");
        raw.put("sni", host);
        return OpenNodes.Node.build(raw, host);
    }

    private static void address() throws Exception {
        Map<String, Object> example = Json.read(new String(Files.readAllBytes(Paths.get("tests/desktop/family.json")), StandardCharsets.UTF_8));
        String message = Json.string(example, "message");
        List<OpenNodes.Node> mine = nodes(example, "a"), gone = nodes(example, "gone");
        OpenNodes.Node other = trojan("other.example.org");
        List<OpenNodes.Node> all = Arrays.asList(other, mine.get(0), mine.get(1));
        expect(Incoming.of("Hello! " + message + " Bye.") == Incoming.ADDRESS, "a message in a chat");
        FamilyAddress change = FamilyAddress.read("Hello! " + message + " Bye.", all);
        expect(change.place.equals("next.example.org:8443") && change.at == Json.number(example, "at"), "place and time");
        expect(change.moved.size() == 2 && !change.moved.containsKey(other.key), "only the servers of this owner");
        expect(Long.valueOf(8443).equals(change.moved.get(mine.get(0).key).options.get("port"))
            && Long.valueOf(8444).equals(change.moved.get(mine.get(1).key).options.get("port")), "both ports");

        refuse("family_foreign", () -> FamilyAddress.read(message, gone)); // the owner has removed this account
        refuse("family_foreign", () -> FamilyAddress.read(message, Collections.singletonList(other)));
        for (int at : new int[]{40, message.length() / 2, message.length() - 20}) {
            char wrong = message.charAt(at) == 'A' ? 'B' : 'A';
            refuse("family_foreign", () -> FamilyAddress.read(message.substring(0, at) + wrong + message.substring(at + 1), all));
        }

        String file = change.remember("0123456789abcdef 5\n");
        change.check(file);
        change.check(null);
        expect(file.contains("0123456789abcdef 5\n") && file.startsWith(change.issuer + " " + change.at + "\n"), "one line for a server");
        refuse("family_old", () -> change.check(change.issuer + " " + (change.at + 1) + "\n"));

        OpenNodes state = OpenNodes.of(all).choose(OpenNodes.Mode.PICKED, mine.get(0).key), next = state.moved(change.moved);
        expect(next.nodes.size() == 3 && next.nodes.get(0).key.equals(other.key), "the order stays");
        expect(next.mode == OpenNodes.Mode.PICKED && next.nodes.get(next.index()).options.get("server").equals("next.example.org"), "the choice goes along");
        expect(FamilyAddress.read(message, next.nodes).moved.isEmpty(), "nothing to change twice");
        LastChange.moved(change, null, 1000);
        LastChange last = LastChange.of(2000);
        OpenNodes back = last == null ? null : last.undone(next);
        expect(back != null && last.address && back.export().equals(state.export()) && back.picked.equals(state.picked), "the way back");
        expect(LastChange.of(1000 + LastChange.LIMIT_MS) == null && LastChange.of(999) == null, "ten minutes");
        kept(last, next, state);

        // Two saved copies of the same server at different old addresses must not collapse into one target key.
        Map<String, Object> copyOptions = new LinkedHashMap<>(mine.get(0).options);
        copyOptions.put("server", "older.example.org");
        OpenNodes.Node copy = OpenNodes.Node.build(copyOptions, "Old copy");
        FamilyAddress dup = FamilyAddress.read(message, Arrays.asList(mine.get(0), copy));
        expect(dup.moved.size() == 1 && dup.back.size() == 1, "one target per new key");
        OpenNodes dupBefore = OpenNodes.of(Arrays.asList(mine.get(0), copy));
        OpenNodes dupAfter = dupBefore.moved(dup.moved);
        expect(dupAfter.nodes.size() == 2, "neither copy lost");
        expect(dupAfter.moved(dup.back).export().equals(dupBefore.export()), "both restored");
    }

    /** Android stops the app, and the way back is still there when it opens again. */
    private static void kept(LastChange last, OpenNodes next, OpenNodes state) {
        String text = last.save(2000, 500_000);     // one second after the change, at the time of day 500 s
        expect(text.chars().allMatch(sign -> sign < 128), "a sealed file holds ASCII");
        long minute = 60_000;
        long[][] late = {{1000 + LastChange.LIMIT_MS, 499_000 + LastChange.LIMIT_MS}, {900, 500_000}, {5000, 499_000 + 60 * minute}, {5000, 100}};
        for (long[] row : late) { // ten minutes are over, the phone has started anew, and it did so days ago or with a wrong date
            LastChange.forget();
            expect(!LastChange.restore(text, row[0], row[1]) && LastChange.of(row[0]) == null, "Too late: " + row[0] + " " + row[1]);
        }
        expect(!LastChange.restore("{}", 2000, 500_000) && !LastChange.restore("broken", 2000, 500_000), "a damaged file");
        expect(!LastChange.restore("{\"address\":false,\"added\":[],\"back\":{},\"since\":1000,\"wall\":499000}", 2000, 500_000)
            && !LastChange.restore("{\"address\":true,\"added\":[],\"back\":{},\"since\":1000,\"wall\":499000}", 2000, 500_000)
            && !LastChange.restore("{\"address\":false,\"added\":[\"k\"],\"back\":{},\"since\":-1,\"wall\":499000}", 2000, 500_000), "an empty or negative-since change");
        // If latest is expired in memory, restore must load the fresh saved record instead of returning true with null of(now).
        LastChange.forget();
        String fresh = last.save(20_000, 500_000);
        LastChange.added(OpenNodes.EMPTY, OpenNodes.of(Collections.singletonList(trojan("expired.example.org"))), 0);
        expect(LastChange.of(1000 + LastChange.LIMIT_MS) == null, "old in-memory change expired");
        expect(LastChange.restore(fresh, 20_000, 500_000) && LastChange.of(20_000) != null, "fresh restore replaces expired latest");
        LastChange.forget();
        expect(LastChange.restore(text, 1000 + 9 * minute, 499_000 + 9 * minute), "after nine minutes");
        LastChange again = LastChange.of(1000 + 9 * minute);
        OpenNodes back = again == null ? null : again.undone(next);
        expect(back != null && again.address == last.address && again.count() == last.count() && back.export().equals(state.export()), "the same way back");
        expect(LastChange.of(1000 + LastChange.LIMIT_MS) == null, "still ten minutes from the change");
    }

    private static void added() {
        OpenNodes before = OpenNodes.of(Collections.singletonList(trojan("old.example.org")));
        OpenNodes after = before.add(OpenNodes.parse("trojan://secret@one.example.org:443?sni=one.example.org\ntrojan://secret@old.example.org:443?sni=old.example.org"));
        LastChange.added(before, after, 10);
        LastChange last = LastChange.of(11);
        expect(last != null && !last.address && last.count() == after.nodes.size() - before.nodes.size(), "only the new ones");
        OpenNodes later = after.add(OpenNodes.parse("trojan://secret@later.example.org:443?sni=later.example.org"));
        OpenNodes back = last.undone(later);
        expect(back.nodes.stream().noneMatch(node -> node.options.get("server").equals("one.example.org"))
            && back.nodes.stream().anyMatch(node -> node.options.get("server").equals("later.example.org"))
            && back.nodes.stream().anyMatch(node -> node.options.get("server").equals("old.example.org")), "what came later stays");
        expect(last.undone(back) == null, "nothing is left to take back");
        // Undoing an added server must also drop pairs containing that server.
        OpenNodes.Node addedNode = after.nodes.stream().filter(n -> n.options.get("server").equals("one.example.org")).findFirst().get();
        OpenNodes.Node exitNode = trojan("later.example.org");
        Map<String, Object> pairOptions = new LinkedHashMap<>(exitNode.options);
        pairOptions.put(org.proxyworkbench.vpn.search.Pairs.BEFORE, addedNode.options);
        OpenNodes.Node pairNode = OpenNodes.Node.build(pairOptions, "Pair");
        OpenNodes withPair = later.add(OpenNodes.own(Collections.singletonList(pairNode)));
        OpenNodes undonePair = last.undone(withPair);
        expect(undonePair != null && undonePair.nodes.stream().noneMatch(org.proxyworkbench.vpn.search.Pairs::pair), "pair holding added server removed");
        String text = last.save(12, 900);
        LastChange.forget();
        expect(LastChange.restore(text, 13, 901) && LastChange.of(13).undone(later).export().equals(back.export()), "after the app was closed");
        LastChange.forget();
        expect(LastChange.of(12) == null, "forgotten");
    }

    private static void finds() throws Exception {
        InetAddress loop = InetAddress.getByName("127.0.0.1");
        List<OpenNodes.Node> nodes = Arrays.asList(trojan("one.example.org"), trojan("two.example.org"));
        CountDownLatch closed = new CountDownLatch(1);
        FamilyFinds.Offer offer = FamilyFinds.offer(loop, nodes, new SecureRandom(), closed::countDown);
        expect(FamilyFinds.recognized(offer.code) && offer.code.startsWith("PW2-") && offer.code.length() == 50, "the code of a phone");
        expect(Incoming.of(offer.code) == Incoming.FINDS && Incoming.inside("Here: " + offer.code + ".").equals(offer.code), "the code in a chat");
        OpenNodes.Import found = FamilyFinds.fetch(offer.code, loop);
        expect(found.nodes.size() == 2 && found.nodes.get(0).key.equals(nodes.get(0).key), "the same servers");
        expect(found.strangers.size() == 2, "they stay servers of strangers");
        expect(closed.await(5, TimeUnit.SECONDS) && offer.taken() && !offer.running(), "one time only");
        try {
            FamilyFinds.fetch(offer.code, loop);
            throw new AssertionError("a second transfer");
        } catch (IOException | OpenNodes.Failure expected) { /* nobody listens */ }

        try (FamilyFinds.Offer second = FamilyFinds.offer(loop, nodes, new SecureRandom(), () -> { })) {
            char last = second.code.charAt(second.code.length() - 3); // inside the key
            String wrong = second.code.substring(0, second.code.length() - 3) + (last == 'A' ? 'B' : 'A') + second.code.substring(second.code.length() - 2);
            try {
                FamilyFinds.fetch(wrong, loop);
                throw new AssertionError("opened with another key");
            } catch (java.security.GeneralSecurityException expected) { /* sealed */ }
        }
        refuse("family_empty", () -> FamilyFinds.offer(loop, Collections.emptyList(), new SecureRandom(), () -> { }));
        refuse("family_code", () -> FamilyFinds.receive(offer.code)); // this computer itself is no other device
        refuse("family_code", () -> FamilyFinds.receive("PW1-" + String.join("", Collections.nCopies(66, "A"))));
        refuse("family_code", () -> FamilyFinds.receive("nothing"));
    }

    public static void main(String[] args) throws Exception {
        address();
        added();
        finds();
        System.out.println("Family checks OK");
    }
}
