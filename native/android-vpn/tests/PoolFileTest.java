// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.io.BufferedReader;
import java.io.ByteArrayInputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.security.GeneralSecurityException;
import java.util.Arrays;
import java.util.stream.Collectors;

/** Python CLI interop. Only the encrypted file path is an argument. */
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
    }
}
