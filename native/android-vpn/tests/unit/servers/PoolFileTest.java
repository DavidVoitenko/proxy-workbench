// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.servers;

import java.io.BufferedReader;
import java.io.ByteArrayInputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.security.GeneralSecurityException;
import java.util.Arrays;
import java.util.stream.Collectors;
import javax.crypto.Cipher;
import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.PBEKeySpec;
import javax.crypto.spec.SecretKeySpec;

/** Python CLI interop. Only the encrypted file path is an argument. An optional third file is a version 2 pool. */
public final class PoolFileTest {
    private static Pool open(byte[] data, String password) throws Exception {
        PoolFile file = new PoolFile(new ByteArrayInputStream(data));
        if (file.plain != null) throw new AssertionError("Unexpected plaintext");
        char[] chars = password.toCharArray();
        try {
            return file.unlock(chars);
        } finally {
            if (!Arrays.equals(chars, new char[chars.length])) throw new AssertionError("Password retained");
        }
    }

    private static void reject(byte[] data, String password) throws Exception {
        try {
            open(data, password);
            throw new AssertionError("Accepted invalid transfer");
        } catch (IllegalArgumentException | GeneralSecurityException rejected) { }
    }

    private static byte[] seal(int version, byte[] text, String password) throws Exception {
        byte[] header = new byte[36];
        System.arraycopy("PWBPOOL".getBytes(StandardCharsets.US_ASCII), 0, header, 0, 7);
        header[7] = (byte) version;
        for (int i = 8; i < header.length; i++) header[i] = (byte) (i * 7);
        PBEKeySpec spec = new PBEKeySpec(password.toCharArray(), Arrays.copyOfRange(header, 8, 24), 600_000, 256);
        byte[] key = SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).getEncoded();
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, new SecretKeySpec(key, "AES"), new GCMParameterSpec(128, header, 24, 12));
        cipher.updateAAD(header);
        byte[] sealed = cipher.doFinal(text), file = Arrays.copyOf(header, header.length + sealed.length);
        System.arraycopy(sealed, 0, file, header.length, sealed.length);
        return file;
    }

    private static PoolFile file(byte[] data, boolean links) throws Exception {
        return new PoolFile(new ByteArrayInputStream(data), links);
    }

    private interface Attempt { Object run() throws Exception; }

    private static void refuse(Attempt attempt) throws Exception {
        try { attempt.run(); }
        catch (IllegalArgumentException | GeneralSecurityException rejected) { return; }
        throw new AssertionError("Accepted invalid transfer");
    }

    /** Version 2 carries the text of OpenNodes, which has its own test. */
    private static void second(String password, byte[] first) throws Exception {
        StringBuilder long2 = new StringBuilder("{\"pwbpool\":2,\"nodes\":[{\"name\":\"Дом\"");
        while (long2.length() < 3 * Pool.MAX_BYTES) long2.append(",\"x\":1");
        String text = long2.append("}]}").toString();
        byte[] plain = text.getBytes(StandardCharsets.UTF_8), sealed = seal(2, plain, password);
        PoolFile file = file(sealed, false);
        char[] chars = password.toCharArray();
        if (file.version != 2 || file.plain != null || file.open != null || !text.equals(file.unlockOpen(chars))
                || !Arrays.equals(chars, new char[chars.length])) throw new AssertionError("Wrong version 2 text");
        refuse(() -> file.unlock(password.toCharArray()));
        refuse(() -> file.unlockOpen((password + "x").toCharArray()));
        refuse(() -> file(first, false).unlockOpen(password.toCharArray()));
        // The version belongs to the authenticated header.
        byte[] changed = first.clone();
        changed[7] = 2;
        refuse(() -> file(changed, false).unlockOpen(password.toCharArray()));
        sealed[7] = 1;
        refuse(() -> file(sealed, false).unlock(password.toCharArray()));
        sealed[7] = 3;
        refuse(() -> file(sealed, false));
        if (!text.equals(file(plain, false).open)) throw new AssertionError("Open version 2 text refused");
        byte[] pretty = "{\n  \"pwbpool\": 2, \"nodes\": []}".getBytes(StandardCharsets.US_ASCII);
        if (file(pretty, false).open == null) throw new AssertionError("Formatted version 2 text refused");
        byte[] link = "vless://x".getBytes(StandardCharsets.US_ASCII);
        refuse(() -> file(link, false));
        if (!"vless://x".equals(file(link, true).open)) throw new AssertionError("Links refused");
        refuse(() -> file(new byte[PoolFile.MAX_OPEN + 1], true));
        refuse(() -> file(new byte[PoolFile.MAX_OPEN + 100], true));
    }

    public static void main(String[] args) throws Exception {
        BufferedReader input = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        String password = input.readLine();
        String expected = input.lines().collect(Collectors.joining("\n", "", "\n"));
        byte[] file = Files.readAllBytes(Paths.get(args[0]));
        if (!expected.equals(open(file, password).text)) throw new AssertionError("Wrong pool");
        PoolFile plain = new PoolFile(new ByteArrayInputStream(expected.getBytes(StandardCharsets.US_ASCII)));
        if (!expected.equals(plain.plain.text)) throw new AssertionError("TXT changed");
        reject(file, password + "x");
        for (int index : new int[]{0, 7, 8, 24, 36, file.length - 1}) {
            byte[] broken = file.clone();
            broken[index] ^= 1;
            reject(broken, password);
        }
        for (int size : new int[]{0, 8, 52, file.length - 1, file.length + 1, 4149})
            reject(Arrays.copyOf(file, size), password);
        reject(Files.readAllBytes(Paths.get(args[1])), password); // Authenticated but invalid TXT.
        second(password, file);
        if (args.length > 2) {
            PoolFile desktop = file(Files.readAllBytes(Paths.get(args[2])), false);
            System.out.println(desktop.unlockOpen(password.toCharArray()));
        }
    }
}
