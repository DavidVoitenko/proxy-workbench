// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.update;

import java.io.File;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.security.KeyPair;
import java.security.KeyPairGenerator;
import java.security.MessageDigest;
import java.security.Signature;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Base64;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.Signed;
import org.proxyworkbench.vpn.state.Json;

/** The signed note of the spare places on the phone. GitHub is silent here, and the places tell the truth, lie or are behind. */
public final class SpareNoteTest {
    private static final String COMMIT = "c".repeat(40), PURPOSE = "proxy-workbench/spare/v1\0", APP = Updates.PACKAGE;
    private static KeyPair pair;

    private static void expect(boolean ok, String what) { if (!ok) throw new AssertionError(what); }

    private static void same(Object actual, Object expected) {
        if (!String.valueOf(expected).equals(String.valueOf(actual))) throw new AssertionError("Expected " + expected + "\nReceived " + actual);
    }

    private interface Attempt { void run() throws Exception; }

    private static void refuse(String code, Attempt attempt) throws Exception {
        try { attempt.run(); }
        catch (OpenNodes.Failure refused) {
            same(refused.code, code);
            return;
        }
        throw new AssertionError("Accepted instead of " + code);
    }

    private static byte[] utf8(String text) { return text.getBytes(StandardCharsets.UTF_8); }

    private static String hex(byte[] bytes) {
        StringBuilder text = new StringBuilder();
        for (byte b : bytes) text.append(String.format("%02x", b));
        return text.toString();
    }

    private static String sha(String text) throws Exception { return hex(MessageDigest.getInstance("SHA-256").digest(utf8(text))); }

    private static byte[] sign(KeyPair key, byte[] message) throws Exception {
        Signature signer = Signature.getInstance("Ed25519");
        signer.initSign(key.getPrivate());
        signer.update(message);
        return signer.sign();
    }

    private static byte[] raw(KeyPair key) {
        byte[] encoded = key.getPublic().getEncoded();
        return Arrays.copyOfRange(encoded, encoded.length - 32, encoded.length);
    }

    private static String envelope(String text, byte[] signature) {
        Map<String, Object> document = new HashMap<>();
        document.put("format", "proxy-workbench/spare/v1");
        document.put("text", text);
        document.put("signature", Base64.getEncoder().encodeToString(signature));
        return Json.text(document);
    }

    private static String text(String version, String file, String withdrawn, String places) throws Exception {
        return text(version, 1L, file, withdrawn, places);
    }

    private static String text(String version, long made, String file, String withdrawn, String places) throws Exception {
        String files = version.isEmpty() ? "" : "\"" + Updates.fileName(version) + "\":{\"size\":" + utf8(file).length + ",\"sha256\":\"" + sha(file)
            + "\",\"pieces\":[[" + utf8(file).length + ",\"" + sha(file) + "\"]]}";
        return "{\"version\":\"" + version + "\",\"made\":" + made + ",\"later\":{},\"withdrawn\":[" + withdrawn + "],\"places\":{" + places + "},\"files\":{" + files + "}}";
    }

    private static String note(String version, String file, String withdrawn, String places) throws Exception {
        return note(version, 1L, file, withdrawn, places);
    }

    private static String note(String version, long made, String file, String withdrawn, String places) throws Exception {
        String text = text(version, made, file, withdrawn, places);
        return envelope(text, sign(pair, utf8(PURPOSE + text)));
    }

    private static final class Web implements Updates.Source, Updates.Inspector {
        final Map<String, String> pages = new HashMap<>();
        final List<String> asked = new ArrayList<>();

        private String page(String address) throws IOException {
            asked.add(address);
            if (!pages.containsKey(address)) throw new IOException();
            return pages.get(address);
        }
        @Override public String redirect(String address) throws IOException { return page(address); }
        @Override public void download(String address, long limit, OutputStream target) throws IOException {
            byte[] bytes = utf8(page(address));
            if (bytes.length > limit) throw new OpenNodes.Failure("too_large");
            target.write(bytes);
        }
        @Override public Updates.Apk inspect(File file) {
            try {
                String[] words = new String(Files.readAllBytes(file.toPath()), StandardCharsets.UTF_8).split(" ");
                return words.length == 3 ? apk(words[1], words[2]) : null;
            } catch (IOException impossible) { throw new AssertionError(impossible); }
        }
    }

    private static Updates.Apk apk(String version, String signer) {
        return new Updates.Apk(APP, Updates.code(version), version, Collections.singleton(signer), false);
    }

    private static void signature() throws Exception {
        // RFC 8032, 7.1, the third test.
        byte[] key = bytes("fc51cd8e6218a1a38da47ed00230f0580816ed13ba3303ac5deb911548908025"), message = bytes("af82"),
            good = bytes("6291d657deec24024827e69c3abe01a30ce548a284743a445e3680d7db5ac3ac18ff9b538d16f290ae67f760984dc6594a7c15e9716ed28dc027beceea1ec40a");
        String[] before = Signed.keys;
        Signed.keys = new String[]{hex(key)};
        expect(Signed.ours(new byte[0], message, good), "RFC 8032");
        // The same signature with the order of the group added is not the same text.
        java.math.BigInteger order = java.math.BigInteger.TWO.pow(252).add(new java.math.BigInteger("27742317777372353535851937790883648493"));
        byte[] second = good.clone();
        java.math.BigInteger s = order;
        for (int i = 0; i < 32; i++) s = s.add(java.math.BigInteger.valueOf(good[32 + i] & 0xff).shiftLeft(8 * i));
        for (int i = 0; i < 32; i++) second[32 + i] = s.shiftRight(8 * i).byteValue();
        expect(!Signed.ours(new byte[0], message, second), "A second form of one signature");
        expect(!Signed.ours(new byte[0], message, new byte[64]) && !Signed.ours(new byte[0], message, new byte[63]) && !Signed.ours(new byte[0], message, new byte[0]), "Nothing");
        java.util.Random random = new java.util.Random(48);
        for (int round = 0; round < 40; round++) {
            KeyPair made = KeyPairGenerator.getInstance("Ed25519").generateKeyPair();
            byte[] text = new byte[random.nextInt(300)];
            random.nextBytes(text);
            byte[] signed = sign(made, text), wrong = signed.clone(), key2 = raw(made);
            Signed.keys = new String[]{hex(raw(pair)), hex(key2)};
            expect(Signed.ours(new byte[0], text, signed), "Android and Java must agree");
            wrong[random.nextInt(64)] ^= 1 << random.nextInt(8);
            expect(!Signed.ours(new byte[0], text, wrong) && !Signed.ours(new byte[]{1}, text, signed), "One other bit");
        }
        Signed.keys = before;
    }

    private static byte[] bytes(String hex) {
        byte[] result = new byte[hex.length() / 2];
        for (int i = 0; i < result.length; i++) result[i] = (byte) Integer.parseInt(hex.substring(2 * i, 2 * i + 2), 16);
        return result;
    }

    /** The first line of a list that the project has published, with its real signature, and the real keys. */
    private static void listIsNoProgram() throws Exception {
        String line = new String(Files.readAllBytes(Paths.get("../../tests/fixtures/spare/signed-list-head.txt")), StandardCharsets.UTF_8).trim();
        int cut = line.lastIndexOf(' ');
        String message = line.substring(0, cut);
        byte[] signature = Base64.getDecoder().decode(line.substring(cut + 1));
        expect(Signed.ours(new byte[0], utf8(message), signature), "The keys of this app are those that sign the lists");
        refuse("unverified", () -> SpareNote.read(utf8(envelope(message, signature))));
        String go = new String(Files.readAllBytes(Paths.get("engine/signed.go")), StandardCharsets.UTF_8),
            python = new String(Files.readAllBytes(Paths.get("../../proxy_workbench/unblock/nodes/signed_list.py")), StandardCharsets.UTF_8),
            sparePy = new String(Files.readAllBytes(Paths.get("../../proxy_workbench/delivery/spare_note.py")), StandardCharsets.UTF_8);
        for (String key : Signed.keys) expect(go.contains(key) && python.contains(key), "One pair of server-list keys everywhere");
        for (String key : SpareNote.KEYS) expect(sparePy.contains(key), "Spare update keys match Python and Java");
    }

    /** LIST_SIGNING_KEY never passes for a spare note, and SPARE_SIGNING_KEY never passes for a server list. */
    private static void separateKeys() throws Exception {
        KeyPair listPair = KeyPairGenerator.getInstance("Ed25519").generateKeyPair();
        KeyPair sparePair = KeyPairGenerator.getInstance("Ed25519").generateKeyPair();
        String[] savedList = Signed.keys, savedSpare = SpareNote.keys;
        Signed.keys = new String[]{hex(raw(listPair))};
        SpareNote.keys = new String[]{hex(raw(sparePair))};
        try {
            String body = text("3.4.0", 10L, "x", "", "\"github_raw\":\"" + COMMIT + "\"");
            // Spare note signed with list key is refused.
            refuse("unverified", () -> SpareNote.read(utf8(envelope(body, sign(listPair, utf8(PURPOSE + body))))));
            // Spare note signed with spare key is accepted.
            same(SpareNote.read(utf8(envelope(body, sign(sparePair, utf8(PURPOSE + body))))).version, "3.4.0");
            // Server list signed with spare key is refused.
            byte[] listMsg = utf8("# signed 1 fresh.txt 2026-12-24T03:00:00Z 50 " + "0".repeat(32));
            expect(!Signed.ours(new byte[0], listMsg, sign(sparePair, listMsg)), "Spare key must not sign server lists");
            expect(Signed.ours(new byte[0], listMsg, sign(listPair, listMsg)), "List key signs server lists");
            // Placeholders cleanly report unconfigured and reject every note.
            SpareNote.keys = new String[]{"UNSET_SPARE_KEY_PRIMARY", "UNSET_SPARE_KEY_BACKUP"};
            expect(!SpareNote.configured(), "Placeholders are not configured");
            refuse("unverified", () -> SpareNote.read(utf8(envelope(body, sign(sparePair, utf8(PURPOSE + body))))));
            // Partial placeholder must also fail closed even when the second slot holds a real hex key.
            SpareNote.keys = new String[]{"UNSET_SPARE_KEY_PRIMARY", hex(raw(sparePair))};
            expect(!SpareNote.configured(), "Partial placeholder is not configured");
            refuse("unverified", () -> SpareNote.read(utf8(envelope(body, sign(sparePair, utf8(PURPOSE + body))))));
            // Oversized raw note is rejected before parsing JSON.
            refuse("invalid_json", () -> SpareNote.read(new byte[SpareNote.MAX_NOTE + 1]));
        } finally {
            Signed.keys = savedList;
            SpareNote.keys = savedSpare;
        }
    }

    private static void notes() throws Exception {
        String raw = "\"github_raw\":\"" + COMMIT + "\"", good = note("3.4.0", "x", "\"3.3.9\"", raw);
        SpareNote note = SpareNote.read(utf8(good));
        same(note.version + note.withdrawn + note.places + note.file().sha256, "3.4.0[3.3.9]{github_raw=" + COMMIT + "}" + sha("x"));
        refuse("unverified", () -> SpareNote.read(utf8(good.replace("3.4.0", "3.9.0"))));
        String text = text("3.4.0", "x", "", raw);
        refuse("unverified", () -> SpareNote.read(utf8(envelope(text, sign(KeyPairGenerator.getInstance("Ed25519").generateKeyPair(), utf8(PURPOSE + text))))));
        refuse("unverified", () -> SpareNote.read(utf8(envelope(text, sign(pair, utf8(text))))));
        refuse("unverified", () -> SpareNote.read(utf8(envelope(text, sign(pair, utf8("proxy-workbench/offline-pack/v1\0" + text))))));
        for (String bad : new String[]{"{}", "{\"version\":\"3.4.0\"}", good.replace("spare/v1", "spare/v2")}) refuse("invalid_json", () -> SpareNote.read(utf8(bad)));
        for (String[] bad : new String[][]{{"3.4", "", raw}, {"3.4.0", "\"3.4.0\"", raw}, {"3.4.0", "", "\"github_raw\":\"main\""}, {"3.4.0", "7", raw}})
            refuse("invalid_json", () -> SpareNote.read(utf8(note(bad[0], "x", bad[1], bad[2]))));
        // Path traversal filename, zero made, oversized file, and empty pieces are refused.
        refuse("invalid_json", () -> SpareNote.read(utf8(note("3.4.0", 0L, "x", "", raw))));
        String traversal = "{\"version\":\"3.4.0\",\"made\":1,\"withdrawn\":[],\"places\":{},\"files\":{\"../3.4.0.apk\":{\"size\":1,\"sha256\":\"" + sha("x") + "\",\"pieces\":[[1,\"" + sha("x") + "\"]]}}}";
        refuse("invalid_json", () -> SpareNote.read(utf8(envelope(traversal, sign(pair, utf8(PURPOSE + traversal))))));
        String huge = "{\"version\":\"3.4.0\",\"made\":1,\"withdrawn\":[],\"places\":{},\"files\":{\"" + Updates.fileName("3.4.0") + "\":{\"size\":" + ((512L << 20) + 1) + ",\"sha256\":\"" + sha("x") + "\",\"pieces\":[[" + ((512L << 20) + 1) + ",\"" + sha("x") + "\"]]}}}";
        refuse("invalid_json", () -> SpareNote.read(utf8(envelope(huge, sign(pair, utf8(PURPOSE + huge))))));
        String badPieces = "{\"version\":\"3.4.0\",\"made\":1,\"withdrawn\":[],\"places\":{},\"files\":{\"" + Updates.fileName("3.4.0") + "\":{\"size\":1,\"sha256\":\"" + sha("x") + "\",\"pieces\":[]}}}";
        refuse("invalid_json", () -> SpareNote.read(utf8(envelope(badPieces, sign(pair, utf8(PURPOSE + badPieces))))));
        same(SpareNote.read(utf8(note("", "", "\"3.4.0\"", ""))).file(), null);
    }

    private static void places() throws Exception {
        String raw = "\"github_raw\":\"" + COMMIT + "\"", ours = APP + " 3.4.0 ours";
        Updates.Apk installed = apk("3.3.3", "ours");
        List<Updates.Mirror> all = Arrays.asList(Updates.GITHUB, Updates.GITHUB_RAW, Updates.JSDELIVR);
        String file = "https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/" + COMMIT + "/v3.4.0/" + Updates.fileName("3.4.0");
        File target = Files.createTempDirectory("spare").resolve("new.apk").toFile();

        // jsDelivr alone answers. It tells about the version and gives no file, the first place has it.
        Web web = new Web();
        web.pages.put(Updates.JSDELIVR.catalog(), note("3.4.0", ours, "", raw));
        web.pages.put(file, ours);
        Updates.Found found = Updates.check(installed.code, all, web);
        same(found.version + " " + found.source + " " + found.answered + " " + found.github, "3.4.0 jsdelivr 1 false");
        web.asked.clear();
        Updates.Taken taken = Updates.downloadFrom(found, installed, target, web, web);
        same(taken.apk.version + " " + taken.mirror.kind + " " + web.asked, "3.4.0 github_raw [" + file + "]");
        expect(target.delete(), "The file is there");

        // The wrong bytes, a longer file and a package of a stranger with the right name.
        for (String wrong : new String[]{APP + " 3.4.0 ourz", ours + " more", "<html>"}) {
            web.pages.put(file, wrong);
            refuse("mirrors_failed", () -> Updates.downloadFrom(found, installed, target, web, web));
            expect(!target.exists(), wrong);
        }
        String theirs = APP + " 3.4.0 them";
        web.pages.put(Updates.JSDELIVR.catalog(), note("3.4.0", theirs, "", raw));
        web.pages.put(file, theirs);
        refuse("unverified", () -> Updates.downloadFrom(Updates.check(installed.code, all, web), installed, target, web, web));

        // Words without a signature of the project count for nothing at these places.
        for (String wrong : new String[]{"{\"version\":\"3.9.0\"}", note("3.4.0", ours, "", raw).replace("3.4.0", "3.9.0"), "<html>"}) {
            web.pages.put(Updates.JSDELIVR.catalog(), wrong);
            same(Updates.check(installed.code, all, web).answered, 0);
        }

        // A place that is behind does not hide the newest version, and an older one is never offered.
        web.pages.put(Updates.GITHUB_RAW.catalog(), note("3.3.2", 1L, ours, "", raw));
        same(Updates.check(installed.code, all, web).version, null);
        web.pages.put(Updates.JSDELIVR.catalog(), note("3.4.0", 2L, ours, "", raw));
        same(Updates.check(installed.code, all, web).version, "3.4.0");

        // Replay of an older signed note (made=10) is ignored when a newer note (made=20) or saved floor exists.
        web.pages.put(Updates.GITHUB_RAW.catalog(), note("3.4.0", 10L, ours, "", raw));
        web.pages.put(Updates.JSDELIVR.catalog(), note("", 20L, "", "", ""));
        Updates.Found replayed = Updates.check(installed.code, all, web);
        same(replayed.version + " " + replayed.spareMade, "null 20");
        web.pages.remove(Updates.JSDELIVR.catalog());
        same(Updates.check(installed.code, all, web, Collections.emptySet(), 20L).version, null);

        // Taken back: one place knows it, the other one still offers it. Later both are behind again.
        web.pages.put(Updates.GITHUB_RAW.catalog(), note("", 21L, "", "\"3.4.0\"", ""));
        web.pages.put(Updates.JSDELIVR.catalog(), note("3.4.0", 20L, ours, "", raw));
        Updates.Found gone = Updates.check(installed.code, all, web);
        same(gone.version + " " + gone.withdrawn, "null [3.4.0]");
        web.pages.put(Updates.GITHUB_RAW.catalog(), note("3.4.0", 20L, ours, "", raw));
        same(Updates.check(installed.code, all, web, gone.withdrawn).version, null);

        // While GitHub answers, nobody else sees this phone. A file that GitHub does not give then comes from the spare place.
        web.pages.put(Updates.GITHUB.latest, Updates.PROJECT + "/releases/tag/v3.4.0");
        web.pages.put(file, ours);
        web.asked.clear();
        Updates.Found answered = Updates.check(installed.code, all, web);
        same(web.asked + " " + answered.version + " " + answered.source + " " + answered.github, "[" + Updates.GITHUB.latest + "] 3.4.0 github true");
        same(Updates.downloadFrom(answered, installed, target, web, web).mirror.kind, "github_raw");
        expect(target.delete(), "The file is there");
        web.pages.put(Updates.GITHUB_RAW.catalog(), note("", "", "\"3.4.0\"", ""));
        refuse("mirrors_failed", () -> Updates.downloadFrom(answered, installed, target, web, web));
        expect(!target.exists(), "Taken back in the meantime");
        // downloadFrom must report newly discovered withdrawal and spareMade floor even when it throws.
        web.pages.put(Updates.GITHUB_RAW.catalog(), note("", 50L, "", "\"3.4.0\"", ""));
        List<String> seenWithdrawn = new ArrayList<>();
        long[] seenMade = {0L};
        refuse("mirrors_failed", () -> Updates.downloadFrom(answered, installed, target, web, web, (w, m) -> {
            seenWithdrawn.addAll(w);
            seenMade[0] = m;
        }));
        same(seenWithdrawn + " " + seenMade[0], "[3.4.0] 50");
        // Even if an earlier mirror served a stranger APK, a withdrawal notice stops the download as mirrors_failed without querying later mirrors.
        web.pages.put(Updates.GITHUB.file("3.4.0"), theirs);
        web.pages.put(Updates.GITHUB.sums("3.4.0"), sha(theirs) + "  " + Updates.fileName("3.4.0") + "\n");
        web.pages.put(Updates.JSDELIVR.catalog(), note("", "", "\"3.4.0\"", ""));
        web.asked.clear();
        refuse("mirrors_failed", () -> Updates.downloadFrom(answered, installed, target, web, web));
        expect(!web.asked.contains(Updates.JSDELIVR.catalog()), "Must stop after withdrawal instead of querying later mirrors");
        web.pages.remove(Updates.GITHUB.file("3.4.0"));
        web.pages.remove(Updates.GITHUB.sums("3.4.0"));
        web.pages.remove(Updates.JSDELIVR.catalog());
        web.pages.put(Updates.GITHUB.latest, Updates.PROJECT + "/releases/tag/v3.0.0");
        web.asked.clear();
        Updates.Found newest = Updates.check(installed.code, all, web);
        same(web.asked.size() + " " + newest.version + " " + newest.mirrors.size() + " " + newest.answered, "1 null 0 1");

        // The own place of a person may have a plain catalogue as before. If it claims to have a signed one, that must be right.
        Updates.Mirror own = Updates.own("https://files.example/pwb");
        Web plain = new Web();
        plain.pages.put(own.catalog(), "{\"version\":\"3.4.0\"}");
        same(Updates.check(installed.code, Arrays.asList(Updates.GITHUB, own), plain).version, "3.4.0");
        plain.pages.put(own.catalog(), note("3.4.0", ours, "", raw));
        plain.pages.put(own.file("3.4.0"), ours);
        Updates.Found mine = Updates.check(installed.code, Arrays.asList(Updates.GITHUB, own), plain);
        same(Updates.downloadFrom(mine, installed, target, plain, plain).mirror.kind, "custom");
        plain.pages.put(own.catalog(), note("3.4.0", ours, "", raw).replace("3.4.0", "3.5.0"));
        same(Updates.check(installed.code, Arrays.asList(Updates.GITHUB, own), plain).answered, 0);
    }

    public static void main(String[] args) throws Exception {
        pair = KeyPairGenerator.getInstance("Ed25519").generateKeyPair();
        signature();
        listIsNoProgram();
        separateKeys();
        String[] savedSpare = SpareNote.keys;
        SpareNote.keys = new String[]{hex(raw(pair))};
        try {
            notes();
            places();
        } finally {
            SpareNote.keys = savedSpare;
        }
        System.out.println("Spare places OK");
    }
}
