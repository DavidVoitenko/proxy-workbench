// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.update;

import java.io.File;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.KeyPair;
import java.security.KeyPairGenerator;
import java.security.Signature;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Base64;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.Signed;
import org.proxyworkbench.vpn.state.Json;

/** The package for a TV box or a Chromebook: only the genuine one of the same version stays on the phone. */
public final class OtherDeviceTest {
    private static final String VERSION = "4.8.0";

    private static void expect(boolean ok, String message) { if (!ok) throw new AssertionError(message); }

    /** An APK is the text "name version signer processor" here. */
    private static final class Web implements Updates.Source, Updates.Inspector {
        final Map<String, String> pages = new HashMap<>();
        final List<String> asked = new ArrayList<>();
        String reason;

        @Override public String redirect(String address) { throw new AssertionError("Nobody asks which version is the newest"); }
        @Override public void download(String address, long limit, OutputStream target) throws IOException {
            asked.add(address);
            if (reason != null) throw new OpenNodes.Failure(reason);
            if (!pages.containsKey(address)) throw new IOException();
            target.write(pages.get(address).getBytes(StandardCharsets.UTF_8));
        }
        @Override public Updates.Apk inspect(File file) {
            try {
                String[] words = new String(Files.readAllBytes(file.toPath()), StandardCharsets.UTF_8).split(" ");
                return words.length == 4 ? apk(words[0], words[1], words[2], words[3]) : null;
            } catch (IOException impossible) { throw new AssertionError(impossible); }
        }
    }

    private static Updates.Apk apk(String name, String version, String signer, String processor) {
        return new Updates.Apk(name, Updates.code(version), version, Collections.singleton(signer), false, Collections.singleton(processor));
    }

    private static String sum(String text) throws Exception {
        StringBuilder sum = new StringBuilder();
        for (byte b : java.security.MessageDigest.getInstance("SHA-256").digest(text.getBytes(StandardCharsets.UTF_8))) sum.append(String.format("%02x", b));
        return sum.toString();
    }

    private static String refused(File folder, Web web, List<Updates.Mirror> places) throws IOException {
        try { OtherDevice.take(folder, VERSION, OtherDevice.Kind.BOX, apk(Updates.PACKAGE, VERSION, "ours", "arm64-v8a"), places, web, web); }
        catch (OpenNodes.Failure failure) {
            expect(folder.list().length == 0, "Something is left of a refused file: " + Arrays.toString(folder.list()));
            return failure.code;
        }
        throw new AssertionError("Taken");
    }

    public static void main(String[] args) throws Exception {
        for (OtherDevice.Kind kind : OtherDevice.Kind.values()) {
            expect(OtherDevice.of(OtherDevice.name(VERSION, kind)) == kind, "The kind is in the name");
            Updates.installed("/data/app/x/lib/" + (kind == OtherDevice.Kind.PHONE ? "arm64" : kind == OtherDevice.Kind.BOX ? "arm" : "x86_64"));
            // One name for the updates and for this, or the phone would look for its own file on the network.
            expect(OtherDevice.here() == kind && Updates.fileName(VERSION).equals(OtherDevice.name(VERSION, kind)), "The own kind " + kind);
        }
        expect(OtherDevice.of("workbench-keys.pwb") == null && OtherDevice.of("evil-android-armv7.apk") == null
            && OtherDevice.of("workbench-vpn-4.8.0-android-mips.apk") == null
            && OtherDevice.of("workbench-vpn--android-armv7.apk") == null
            && OtherDevice.of("workbench-vpn-../evil-android-armv7.apk") == null
            && OtherDevice.of("workbench-vpn-bad-android-armv7.apk") == null
            && OtherDevice.of("workbench-vpn-0.1-android-armv7.apk") == OtherDevice.Kind.BOX
            && OtherDevice.of("workbench-vpn-4.8.0-android-armv7.apk") == OtherDevice.Kind.BOX, "Another file has no kind");
        Updates.installed("/data/app/x/lib/arm64");

        Path work = Files.createTempDirectory("other-device");
        File folder = work.resolve("others").toFile();
        Updates.Apk own = apk(Updates.PACKAGE, VERSION, "ours", "arm64-v8a");
        String name = OtherDevice.name(VERSION, OtherDevice.Kind.BOX), base = Updates.PROJECT + "/releases/download/v4.8.0/";
        List<Updates.Mirror> github = Collections.singletonList(Updates.GITHUB);
        Web web = new Web();
        expect(refused(folder, web, github).equals("mirrors_failed"), "A place that does not answer");
        String good = Updates.PACKAGE + " 4.8.0 ours armeabi-v7a";
        web.pages.put(base + name, good);
        expect(refused(folder, web, github).equals("mirrors_failed"), "A release without its list");
        web.pages.put(base + "SHA256SUMS", sum("something else") + "  " + name + "\n");
        expect(refused(folder, web, github).equals("mirrors_failed"), "A checksum of another file");
        web.reason = "no_network";
        web.asked.clear();
        expect(refused(folder, web, github).equals("no_network") && web.asked.size() == 1, "Without a network the reason stays");
        web.reason = null;

        // The list agrees with each of these, because whoever changes a file at its source can change the list as well.
        String[][] bad = {{Updates.PACKAGE + " 4.8.0 stranger armeabi-v7a", "unverified"}, {"com.example.other 4.8.0 ours armeabi-v7a", "unverified"},
            {Updates.PACKAGE + " 4.7.0 ours armeabi-v7a", "mirrors_failed"}, {Updates.PACKAGE + " 4.9.0 ours armeabi-v7a", "mirrors_failed"},
            {Updates.PACKAGE + " 4.8.0 ours x86_64", "mirrors_failed"}, {Updates.PACKAGE + " 4.8.0 ours arm64-v8a", "mirrors_failed"}, {"broken", "mirrors_failed"}};
        for (String[] row : bad) {
            web.pages.put(base + name, row[0]);
            web.pages.put(base + "SHA256SUMS", sum(row[0]) + "  " + name + "\n");
            String code = refused(folder, web, github);
            expect(code.equals(row[1]), row[0] + ": " + code);
        }

        // The first place holds a file of a stranger, and the address of the person has the right one.
        web.pages.put("https://files.example/app/" + name, good);
        File taken = OtherDevice.take(folder, VERSION, OtherDevice.Kind.BOX, own, Arrays.asList(Updates.GITHUB, Updates.own("https://files.example/app")), web, web);
        expect(taken.equals(OtherDevice.file(folder, VERSION, OtherDevice.Kind.BOX)) && new String(Files.readAllBytes(taken.toPath()), StandardCharsets.UTF_8).equals(good)
            && folder.list().length == 1, "The genuine file stays, and nothing beside it");
        expect(OtherDevice.genuine(taken, OtherDevice.Kind.BOX, own, web), "Genuine");
        OtherDevice.clean(folder, VERSION);
        expect(taken.isFile(), "The file of this version stays");
        Files.write(taken.toPath(), (Updates.PACKAGE + " 4.8.0 stranger armeabi-v7a").getBytes(StandardCharsets.UTF_8));
        expect(!OtherDevice.genuine(taken, OtherDevice.Kind.BOX, own, web) && !taken.exists(), "A file that was changed later goes");

        Files.write(new File(folder, OtherDevice.name("4.7.0", OtherDevice.Kind.BOX)).toPath(), new byte[1]);
        Files.write(new File(folder, name + ".part").toPath(), new byte[1]);
        OtherDevice.clean(folder, VERSION);
        expect(folder.list().length == 0, "Files of the version before");
        sparePlaces(folder, own, name, good);
        expect(folder.delete() && work.toFile().delete(), "The folder of the test");
        System.out.println("Packages for other devices OK");
    }

    private static String spareNote(KeyPair pair, String version, String fileName, String content, String withdrawn, String places, boolean validSig) throws Exception {
        byte[] raw = content.getBytes(StandardCharsets.UTF_8);
        String digest = sum(content);
        String files = version.isEmpty() ? "" : "\"" + fileName + "\":{\"size\":" + raw.length + ",\"sha256\":\"" + digest
            + "\",\"pieces\":[[" + raw.length + ",\"" + digest + "\"]]}";
        String body = "{\"version\":\"" + version + "\",\"made\":1,\"later\":{},\"withdrawn\":[" + withdrawn + "],\"places\":{" + places + "},\"files\":{" + files + "}}";
        Signature signer = Signature.getInstance("Ed25519");
        signer.initSign(pair.getPrivate());
        signer.update(("proxy-workbench/spare/v1\0" + body).getBytes(StandardCharsets.UTF_8));
        byte[] sig = signer.sign();
        if (!validSig) sig[0] ^= 1;
        Map<String, Object> env = new HashMap<>();
        env.put("format", "proxy-workbench/spare/v1");
        env.put("text", body);
        env.put("signature", Base64.getEncoder().encodeToString(sig));
        return Json.text(env);
    }

    /** Spare places use signed notes and commit folders instead of SHA256SUMS. */
    private static void sparePlaces(File folder, Updates.Apk own, String name, String good) throws Exception {
        String commit = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
        String place = "\"github_raw\":\"" + commit + "\"";
        String rawUrl = "https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/" + commit + "/v" + VERSION + "/" + name;
        List<Updates.Mirror> places = Arrays.asList(Updates.GITHUB, Updates.GITHUB_RAW, Updates.JSDELIVR);
        KeyPair pair = KeyPairGenerator.getInstance("Ed25519").generateKeyPair();
        byte[] encoded = pair.getPublic().getEncoded();
        byte[] pub = Arrays.copyOfRange(encoded, encoded.length - 32, encoded.length);
        StringBuilder pubHex = new StringBuilder();
        for (byte b : pub) pubHex.append(String.format("%02x", b));
        String[] savedKeys = SpareNote.keys;
        SpareNote.keys = new String[]{pubHex.toString()};
        try {
            // 1. Valid signed note on github_raw fetches from the commit folder.
            Web web = new Web();
            web.pages.put(Updates.GITHUB_RAW.catalog(), spareNote(pair, VERSION, name, good, "", place, true));
            web.pages.put(rawUrl, good);
            File taken = OtherDevice.take(folder, VERSION, OtherDevice.Kind.BOX, own, places, web, web);
            expect(new String(Files.readAllBytes(taken.toPath()), StandardCharsets.UTF_8).equals(good), "Fetched from spare place");
            expect(folder.list().length == 1, "Only the fetched APK stays");
            taken.delete();

            // 2. Invalid signature on spare note is ignored -> mirrors_failed.
            web = new Web();
            web.pages.put(Updates.GITHUB_RAW.catalog(), spareNote(pair, VERSION, name, good, "", place, false));
            web.pages.put(rawUrl, good);
            expect(refused(folder, web, places).equals("mirrors_failed"), "Invalid spare note signature");

            // 3. Withdrawn version is refused without downloading the APK.
            web = new Web();
            web.pages.put(Updates.GITHUB_RAW.catalog(), spareNote(pair, "", name, good, "\"" + VERSION + "\"", "", true));
            web.pages.put(rawUrl, good);
            expect(refused(folder, web, places).equals("mirrors_failed"), "Withdrawn version refused");
            expect(!web.asked.contains(rawUrl), "Withdrawn APK must not be downloaded");

            // 4. APK bytes mismatching the signed note checksum are refused.
            web = new Web();
            web.pages.put(Updates.GITHUB_RAW.catalog(), spareNote(pair, VERSION, name, good, "", place, true));
            web.pages.put(rawUrl, Updates.PACKAGE + " 4.8.0 ours x86_64");
            expect(refused(folder, web, places).equals("mirrors_failed"), "Mismatched spare checksum");

            // 5. APK signed by a stranger matching the signed note checksum returns unverified.
            String stranger = Updates.PACKAGE + " 4.8.0 stranger armeabi-v7a";
            web = new Web();
            web.pages.put(Updates.GITHUB_RAW.catalog(), spareNote(pair, VERSION, name, stranger, "", place, true));
            web.pages.put(rawUrl, stranger);
            expect(refused(folder, web, places).equals("unverified"), "Stranger APK on spare place");

            // 6. Anti-replay: previously observed spare_made floor blocks older notes, and saved withdrawn blocks download.
            web = new Web();
            web.pages.put(Updates.GITHUB_RAW.catalog(), spareNote(pair, VERSION, name, good, "", place, true));
            web.pages.put(rawUrl, good);
            try {
                OtherDevice.take(folder, VERSION, OtherDevice.Kind.BOX, own, places, web, web,
                    Collections.emptySet(), 10L, null);
                throw new AssertionError("Accepted replayed note below saved floor");
            } catch (OpenNodes.Failure failure) {
                expect(failure.code.equals("mirrors_failed"), "Replayed note: " + failure.code);
            }
            expect(!web.asked.contains(rawUrl), "Replayed APK must not be downloaded");
            web.asked.clear();
            try {
                OtherDevice.take(folder, VERSION, OtherDevice.Kind.BOX, own, places, web, web,
                    Collections.singleton(VERSION), 0L, null);
                throw new AssertionError("Accepted previously withdrawn version");
            } catch (OpenNodes.Failure failure) {
                expect(failure.code.equals("mirrors_failed"), "Withdrawn version: " + failure.code);
            }
            expect(web.asked.isEmpty(), "Previously withdrawn version must not touch network");

            // 7. Withdrawn version aborts immediately, notifies observer, and does not fall back to a later custom mirror.
            Updates.Mirror custom = Updates.own("https://files.example/app");
            List<Updates.Mirror> withCustom = Arrays.asList(Updates.GITHUB, Updates.GITHUB_RAW, custom);
            web = new Web();
            web.pages.put(Updates.GITHUB_RAW.catalog(), spareNote(pair, "", name, good, "\"" + VERSION + "\"", "", true));
            web.pages.put(custom.file(VERSION, "", name), good);
            List<String> seenWithdrawn = new ArrayList<>();
            long[] seenFloor = {0L};
            try {
                OtherDevice.take(folder, VERSION, OtherDevice.Kind.BOX, own, withCustom, web, web,
                    Collections.emptySet(), 0L, (w, f) -> {
                        seenWithdrawn.addAll(w);
                        seenFloor[0] = f;
                    });
                throw new AssertionError("Withdrawn version fell back to custom mirror");
            } catch (OpenNodes.Failure failure) {
                expect(failure.code.equals("mirrors_failed"), "Withdrawn version must not fall back to custom mirror");
            }
            expect(!web.asked.contains(custom.file(VERSION, "", name)), "Custom mirror must not be queried for withdrawn version");
            expect(seenWithdrawn.equals(Collections.singletonList(VERSION)) && seenFloor[0] == 1L,
                "Observer must receive withdrawn version and floor");
        } finally {
            SpareNote.keys = savedKeys;
        }
    }
}
