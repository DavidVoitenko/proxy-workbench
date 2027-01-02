// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.servers;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.nio.channels.FileChannel;
import java.nio.channels.SeekableByteChannel;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.StandardOpenOption;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;
import java.util.zip.ZipOutputStream;
import org.proxyworkbench.vpn.search.PublicLists;
import org.proxyworkbench.vpn.update.SpareNote;

/** The file of the project and a travel kit that the computer has made, and the same ones after somebody has changed them. */
public final class KitFileTest {
    private static final Path PLACE = Paths.get("../../tests/fixtures/spare");
    private static final String LIST_KEY = "03a107bff3ce10be1d70dd18e74bc09967e4d6309ba50d5f1ddc8664125531b8",
        SPARE_KEY = "29acbae141bccaf0b22e1a94d34d0bc7361e526d0bfe12c89794bc9322966dd7",
        APK = "workbench-vpn-99.0.0-android-arm64.apk";
    private static final long MADE = 1_800_000_000L - 60;
    private static Path work;

    private static void same(Object actual, Object expected) {
        if (!String.valueOf(expected).equals(String.valueOf(actual))) throw new AssertionError("Expected " + expected + "\nReceived " + actual);
    }

    private static SeekableByteChannel open(Path file) throws Exception { return FileChannel.open(file, StandardOpenOption.READ); }

    private static Path file(byte[] raw) throws Exception {
        Path file = Files.createTempFile(work, "kit", "");
        return Files.write(file, raw);
    }

    private static void refuse(String code, byte[] raw) throws Exception {
        try (SeekableByteChannel source = open(file(raw)); KitFile kit = new KitFile(source)) {
            for (KitFile.Item item : kit.files) kit.copy(item, new ByteArrayOutputStream());
        } catch (OpenNodes.Failure refused) {
            same(refused.code, code);
            return;
        }
        throw new AssertionError("Accepted instead of " + code);
    }

    private static byte[] copy(KitFile kit, String name) throws Exception {
        for (KitFile.Item item : kit.files) if (item.name.equals(name)) {
            ByteArrayOutputStream copy = new ByteArrayOutputStream();
            kit.copy(item, copy);
            return copy.toByteArray();
        }
        throw new AssertionError("No " + name);
    }

    private static void both(KitFile kit, boolean ours, int files) throws Exception {
        same(kit.ours + " " + kit.version + " " + kit.made + " " + kit.count() + " " + kit.files.size(), ours + " 99.0.0 " + MADE + " 3 " + files);
        byte[] apk = copy(kit, APK);
        same(apk.length + " " + apk[0] + apk[1], "64 " + (int) 'P' + (int) 'K');
        // They belong to strangers, and the page says so.
        OpenNodes.Import keys = OpenNodes.parse(PublicLists.some(kit.servers)).ofStrangers();
        same(keys.nodes.size() + " " + keys.strangers.size(), "3 3");
        same(kit.fresh(MADE + 100) + " " + kit.fresh(MADE + KitFile.FRESH) + " " + kit.fresh(MADE - 1), "true false false");
        same(kit.ahead(MADE - 1) + " " + kit.ahead(MADE) + " " + kit.ahead(MADE + KitFile.FRESH), "true false false");
    }

    private static void pack() throws Exception {
        Path good = PLACE.resolve("one.pwpack");
        byte[] raw = Files.readAllBytes(good);
        try (KitFile kit = new KitFile(open(good))) { both(kit, true, 6); }
        String[] savedList = Signed.keys, savedSpare = SpareNote.keys;
        SpareNote.keys = SpareNote.KEYS;
        refuse("kit_foreign", raw);         // unconfigured placeholder spare keys
        SpareNote.keys = new String[]{"UNSET_SPARE_KEY_PRIMARY", SPARE_KEY};
        refuse("kit_foreign", raw);         // partial placeholder must also fail closed
        SpareNote.keys = new String[]{LIST_KEY};
        refuse("kit_foreign", raw);         // signed with spare key, not list key
        SpareNote.keys = savedSpare;
        Signed.keys = new String[]{SPARE_KEY};
        refuse("kit_foreign", raw);         // inner server list must use list key, not spare key
        Signed.keys = savedList;
        int line = 0;
        while (raw[line] != '\n') line++;
        for (int at : new int[]{20, line - 3, line + 1, line + 64}) {
            byte[] wrong = raw.clone();
            wrong[at] ^= 1;
            refuse("kit_foreign", wrong);
        }
        for (int at : new int[]{line + 70, line + 400, raw.length - 1}) {
            byte[] wrong = raw.clone();
            wrong[at] ^= 1;
            refuse("bundle_damaged", wrong);
        }
        for (int size : new int[]{1, 30, line, line + 30, raw.length - 1}) refuse("bundle_damaged", java.util.Arrays.copyOf(raw, size));
        refuse("bundle_damaged", java.util.Arrays.copyOf(raw, raw.length + 1));
        // Signed .pwpack with traversal installer filename or overflowing sizes must be refused with bundle_damaged.
        byte[] priv = new byte[32];
        for (int i = 0; i < 32; i++) priv[i] = (byte) (32 + i);
        byte[] pkcs8 = new byte[48];
        byte[] prefix = {0x30, 0x2e, 0x02, 0x01, 0x00, 0x30, 0x05, 0x06, 0x03, 0x2b, 0x65, 0x70, 0x04, 0x22, 0x04, 0x20};
        System.arraycopy(prefix, 0, pkcs8, 0, prefix.length);
        System.arraycopy(priv, 0, pkcs8, prefix.length, priv.length);
        java.security.PrivateKey sparePriv = java.security.KeyFactory.getInstance("Ed25519")
            .generatePrivate(new java.security.spec.PKCS8EncodedKeySpec(pkcs8));
        for (String badDoc : new String[]{
            "{\"expires\":1,\"files\":{\"../evil.apk\":{\"sha256\":\"" + "a".repeat(64) + "\",\"size\":1},\"fresh.txt\":{\"sha256\":\"" + "a".repeat(64) + "\",\"size\":1}},\"version\":\"99.0.0\"}\n",
            "{\"expires\":1,\"files\":{\"a.apk\":{\"sha256\":\"" + "a".repeat(64) + "\",\"size\":" + 9_000_000_000_000_000L + "},\"fresh.txt\":{\"sha256\":\"" + "a".repeat(64) + "\",\"size\":1}},\"version\":\"99.0.0\"}\n",
        }) {
            byte[] docBytes = badDoc.getBytes(StandardCharsets.UTF_8);
            java.security.Signature sig = java.security.Signature.getInstance("Ed25519");
            sig.initSign(sparePriv);
            sig.update("proxy-workbench/offline-pack/v1\0".getBytes(StandardCharsets.UTF_8));
            sig.update(docBytes);
            byte[] sigBytes = sig.sign();
            ByteArrayOutputStream crafted = new ByteArrayOutputStream();
            crafted.write(docBytes);
            crafted.write(sigBytes);
            crafted.write(0);
            refuse("bundle_damaged", crafted.toByteArray());
        }
    }

    /** A file that lets others in between going to a place and reading there, as a slow stick does. */
    private static SeekableByteChannel slow(SeekableByteChannel file) {
        return new SeekableByteChannel() {
            @Override public int read(java.nio.ByteBuffer target) throws java.io.IOException {
                try { Thread.sleep(1); } catch (InterruptedException ignored) { }
                return file.read(target);
            }
            @Override public int write(java.nio.ByteBuffer source) { throw new UnsupportedOperationException(); }
            @Override public long position() throws java.io.IOException { return file.position(); }
            @Override public SeekableByteChannel position(long at) throws java.io.IOException { file.position(at); return this; }
            @Override public long size() throws java.io.IOException { return file.size(); }
            @Override public SeekableByteChannel truncate(long size) { throw new UnsupportedOperationException(); }
            @Override public boolean isOpen() { return file.isOpen(); }
            @Override public void close() throws java.io.IOException { file.close(); }
        };
    }

    /** Whoever leaves the app during the check and comes back has two of them for a moment, over the same open file. */
    private static void twice(String name) throws Exception {
        try (KitFile kit = new KitFile(slow(open(PLACE.resolve(name))))) {
            List<Throwable> broken = Collections.synchronizedList(new ArrayList<>());
            List<Thread> both = new ArrayList<>();
            for (int i = 0; i < 2; i++) both.add(new Thread(() -> {
                try { for (int n = 0; n < 10; n++) for (KitFile.Item item : kit.files) kit.copy(item, new ByteArrayOutputStream()); }
                catch (Throwable wrong) { broken.add(wrong); }
            }));
            for (Thread one : both) one.start();
            for (Thread one : both) one.join();
            if (!broken.isEmpty()) throw new AssertionError(name + ": " + broken.get(0));
        }
    }

    private interface Change { byte[] of(String name, byte[] raw) throws Exception; }

    private static byte[] again(Change change, String... more) throws Exception {
        ByteArrayOutputStream result = new ByteArrayOutputStream();
        try (ZipInputStream from = new ZipInputStream(Files.newInputStream(PLACE.resolve("kit.zip"))); ZipOutputStream to = new ZipOutputStream(result)) {
            for (ZipEntry entry; (entry = from.getNextEntry()) != null; ) {
                byte[] raw = change.of(entry.getName(), from.readAllBytes());
                if (raw == null) continue;
                to.putNextEntry(new ZipEntry(entry.getName()));
                to.write(raw);
            }
            for (String name : more) {
                to.putNextEntry(new ZipEntry(name));
                to.write(1);
            }
        }
        return result.toByteArray();
    }

    private static void trip() throws Exception {
        try (KitFile kit = new KitFile(open(PLACE.resolve("kit.zip")))) { both(kit, false, 2); }
        try (KitFile kit = new KitFile(open(file(again((name, raw) -> raw))))) { both(kit, false, 2); }    // packed once more by another program
        refuse("bundle_damaged", again((name, raw) -> name.endsWith(".apk") ? new byte[64] : raw));
        refuse("bundle_damaged", again((name, raw) -> name.endsWith(".exe") ? null : raw));
        refuse("bundle_damaged", again((name, raw) -> raw, "installers/evil.apk"));
        refuse("bundle_damaged", again((name, raw) -> name.equals("TRIP-KIT.json") ? null : raw));
        // Whoever makes a kit by hand can write every checksum, but not the signature of a list.
        refuse("kit_foreign", again((name, raw) -> name.equals("servers/fresh.txt")
            ? new String(raw, StandardCharsets.UTF_8).replace("2027", "2028").getBytes(StandardCharsets.UTF_8) : raw));
        refuse("bundle_altered", again((name, raw) -> name.equals("servers/fresh.txt")
            ? new String(raw, StandardCharsets.UTF_8).replace("s1.example", "s9.example").getBytes(StandardCharsets.UTF_8) : raw));
        byte[] raw = Files.readAllBytes(PLACE.resolve("kit.zip"));
        refuse("bundle_damaged", java.util.Arrays.copyOf(raw, raw.length / 2));
    }

    private static void kinds() throws Exception {
        List<Boolean> found = new ArrayList<>();
        for (String text : new String[]{"{\"expires\":1", "PK\u0003\u0004" + "x".repeat(26) + "manifest.json", "PK\u0003\u0004" + "x".repeat(26) + "README-en.html", "vless://x", ""})
            try (SeekableByteChannel file = open(file(text.getBytes(StandardCharsets.ISO_8859_1)))) {
                found.add(KitFile.claims(file));
                same(file.position(), 0);   // the next reader begins at the beginning
            }
        same(found, "[true, false, true, false, false]");
    }

    public static void main(String[] args) throws Exception {
        work = Files.createTempDirectory("kit");
        Signed.keys = new String[]{LIST_KEY};
        SpareNote.keys = new String[]{SPARE_KEY};
        try {
            kinds();
            pack();
            trip();
            twice("one.pwpack");
            twice("kit.zip");
        } finally {
            for (File file : work.toFile().listFiles()) file.delete();
            work.toFile().delete();
        }
        System.out.println("Kits OK");
    }
}
