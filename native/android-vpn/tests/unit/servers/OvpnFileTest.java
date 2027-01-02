// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.servers;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import org.proxyworkbench.vpn.search.Verify;
import org.proxyworkbench.vpn.state.Json;
import org.proxyworkbench.vpn.state.Problem;

/** OpenVPN files and links of TrustTunnel: the phone answers like the desktop, whose answers stand in tests/desktop/ovpn.json. */
public final class OvpnFileTest {
    private static void expect(boolean ok, Object about) { if (!ok) throw new AssertionError(about); }

    private static void same(Object actual, Object expected, Object about) {
        if (!String.valueOf(expected).equals(String.valueOf(actual))) throw new AssertionError(about + "\nExpected " + expected + "\nReceived " + actual);
    }

    private static List<OpenNodes.Node> read(String text, Map<String, Object> row) {
        if (text.startsWith("tt://")) return OpenNodes.parse(text).nodes;
        Object found = OvpnFile.take(text);
        boolean asks = Boolean.TRUE.equals(row.get("login"));
        expect(found instanceof OvpnFile == (asks || Boolean.TRUE.equals(row.get("inside"))), "a page of its own only where the person is asked");
        if (!asks) same(OpenNodes.parse(text).nodes.size(), ((List<?>) row.get("nodes")).size(), "pasted");
        if (found instanceof OpenNodes.Import) return ((OpenNodes.Import) found).nodes;
        OvpnFile file = (OvpnFile) found;
        same(file.login, asks, "login");
        if (asks) for (String[] no : new String[][]{{"", "x"}, {" ", "x"}, {"a", ""}}) {
            try { file.nodes(no[0], no[1]); }
            catch (OpenNodes.Failure missing) { same(missing.code, "ovpn_login", "missing"); continue; }
            throw new AssertionError("accepted without an answer");
        }
        return file.nodes(" some one ", "pass: \"word\"");
    }

    public static void main(String[] args) throws Exception {
        List<?> rows = (List<?>) Json.read("{\"rows\":" + new String(Files.readAllBytes(Paths.get("tests/desktop/ovpn.json")), StandardCharsets.UTF_8) + "}").get("rows");
        int good = 0, number = 0;
        for (Object item : rows) {
            Map<String, Object> row = Json.object(item);
            String text = (String) row.get("text"), about = "row " + number++ + ": " + text.substring(Math.max(0, text.length() - 60));
            List<OpenNodes.Node> nodes;
            try { nodes = read(text, row); }
            catch (OpenNodes.Failure refused) {
                if (text.startsWith("tt://")) expect(row.containsKey("code"), about);   // a list tells only that nothing was recognised
                else same(refused.code, row.get("code"), about);
                expect(!text.contains(refused.code) && !Problem.name(refused.code).equals("error_generic"), refused.code);
                continue;
            }
            expect(!row.containsKey("code"), "accepted " + about);
            good++;
            List<?> wanted = (List<?>) row.get("nodes");
            same(nodes.size(), wanted.size(), about);
            for (int i = 0; i < nodes.size(); i++) {
                OpenNodes.Node node = nodes.get(i);
                Map<String, Object> theirs = new HashMap<>(Json.object(wanted.get(i))), ours = new HashMap<>(node.outbound());
                Object key = ours.remove("key"), other = theirs.remove("key");
                expect(key == null == (other == null), about);
                if (key != null) expect(((String) key).startsWith("-----BEGIN "), key);
                if (i > 0 && text.startsWith("tt://")) ours.remove("name");             // copies get a number
                if (i > 0 && text.startsWith("tt://")) theirs.remove("name");
                StringBuilder left = new StringBuilder(), right = new StringBuilder();
                Json.write(left, ours, true, false);
                Json.write(right, theirs, true, false);
                same(left, right, about);
                OpenNodes.Node again = OpenNodes.Node.build(node.outbound(), node.name);
                same(again.key, node.key, "saved and read again");
                if (node.kind().equals("openvpn")) {
                    same(node.unverified(), row.get("public"), about);
                    same(Verify.checked(node), !node.unverified(), about);
                    expect(node.detail().startsWith("OpenVPN · ") && !node.detail().contains("BEGIN"), node.detail());
                }
            }
        }
        expect(good > 20 && rows.size() - good > 20, good + " of " + rows.size());
        expect(OvpnFile.take("vless://a@b.example:1") == null && OvpnFile.take("[Interface]\nPrivateKey = a\n[Peer]\nEndpoint = remote 1\n") == null
            && OvpnFile.take("{\"remote\": 1}") == null, "another text");
        same(Incoming.of((String) Json.object(rows.get(0)).get("text")), Incoming.KEYS, "a whole file");
        String link = null;
        for (Object item : rows) if (((String) Json.object(item).get("text")).startsWith("tt://") && !Json.object(item).containsKey("code")) link = (String) Json.object(item).get("text");
        same(Incoming.inside("Look: " + link + " please"), link, "inside a message");
        System.out.println("OpenVPN files: " + good + " read, " + (rows.size() - good) + " refused");
    }
}
