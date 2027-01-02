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
        edgeCases((String) Json.object(rows.get(0)).get("text"));
        System.out.println("OpenVPN files: " + good + " read, " + (rows.size() - good) + " refused");
    }

    private static byte[] ttField(int tag, byte[] value) {
        int len = value.length;
        byte[] head = len < 64 ? new byte[]{(byte) tag, (byte) len}
            : new byte[]{(byte) tag, (byte) (len >> 8 | 0x40), (byte) len};
        byte[] out = new byte[head.length + len];
        System.arraycopy(head, 0, out, 0, head.length);
        System.arraycopy(value, 0, out, head.length, len);
        return out;
    }

    private static String ttLink(byte[]... fields) {
        int total = 0;
        for (byte[] f : fields) total += f.length;
        byte[] all = new byte[total];
        int at = 0;
        for (byte[] f : fields) { System.arraycopy(f, 0, all, at, f.length); at += f.length; }
        return "tt://?" + java.util.Base64.getUrlEncoder().withoutPadding().encodeToString(all);
    }

    private static void mustRefuse(Runnable action, String expectedCode, String about) {
        try {
            action.run();
        } catch (OpenNodes.Failure refused) {
            if (expectedCode != null) same(refused.code, expectedCode, about);
            return;
        }
        throw new AssertionError("expected refusal: " + about);
    }

    private static void edgeCases(String sample) {
        // # UNENCRYPTED comment in <key> must not be treated as encrypted.
        String commentedKey = sample.replace("<key>\n", "<key>\n# UNENCRYPTED key\n");
        same(OvpnFile.read(commentedKey).nodes("", "").size(), 1, "unencrypted comment in key");
        // Global port 1195 + <connection> rport 443 must pick 443.
        String rportOverride = sample.replace("remote vpn.example.com 1194", "port 1195\n<connection>\nremote r.example\nrport 443\n</connection>");
        same(OvpnFile.read(rportOverride).nodes("", "").get(0).options.get("port"), 443L, "connection rport overrides global port");
        // <connection> with mode server or bare port must be refused.
        mustRefuse(() -> OvpnFile.read(sample + "\n<connection>\nremote b.example 443\nmode server\n</connection>\n"),
            "ovpn_setting", "mode server inside connection");
        mustRefuse(() -> OvpnFile.read(sample + "\n<connection>\nremote b.example 443\nport\n</connection>\n"),
            "ovpn_setting", "bare port inside connection");
        // data-ciphers-fallback none must be refused.
        mustRefuse(() -> OvpnFile.read(sample.replace("cipher AES-256-GCM", "data-ciphers-fallback none")),
            "ovpn_setting", "unsupported fallback cipher");
        // TrustTunnel edge cases.
        byte[] host = ttField(1, "vpn.example.com".getBytes(StandardCharsets.UTF_8));
        byte[] addr = ttField(2, "192.0.2.4:443".getBytes(StandardCharsets.UTF_8));
        byte[] user = ttField(5, "u".getBytes(StandardCharsets.UTF_8));
        byte[] pass = ttField(6, "p".getBytes(StandardCharsets.UTF_8));
        mustRefuse(() -> TrustLink.read(ttLink(host, addr, user, pass, ttField(0, new byte[]{(byte) 0x80}))),
            "unsupported_version", "tt version 128");
        byte[] indef = new byte[130];
        indef[0] = 0x30;
        indef[1] = (byte) 0x80;
        mustRefuse(() -> TrustLink.read(ttLink(host, addr, user, pass, ttField(8, indef))),
            null, "tt indefinite-length DER");
        mustRefuse(() -> TrustLink.read(ttLink(host, addr, user, pass, ttField(9, new byte[0]))),
            "unsupported_type", "tt empty protocol");
        mustRefuse(() -> TrustLink.read(ttLink(host, addr, user, pass, ttField(16, new byte[]{1, 2}))),
            null, "tt 2-byte hello");
        // 64 duplicate addresses followed by a distinct 2nd address must include both.
        byte[][] many = new byte[4 + 64][];
        many[0] = host; many[1] = user; many[2] = pass;
        for (int i = 0; i < 64; i++) many[3 + i] = addr;
        many[67] = ttField(2, "192.0.2.5:443".getBytes(StandardCharsets.UTF_8));
        same(TrustLink.read(ttLink(many)).size(), 2, "tt dedupes before 64 cap");
    }
}
