// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.servers;

import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.SecureRandom;
import java.util.Arrays;
import javax.crypto.Cipher;
import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.PBEKeySpec;
import javax.crypto.spec.SecretKeySpec;

/**
 * One bounded snapshot of the chosen document. Never reopen it after review.
 * Version 1 holds Trojan lines for Pool, version 2 the text of OpenNodes.
 */
public final class PoolFile {
    private static final byte[] MAGIC = "PWBPOOL".getBytes(StandardCharsets.US_ASCII);
    private static final int SALT = 16, NONCE = 12, TAG = 16;
    private static final int HEADER = MAGIC.length + 1 + SALT + NONCE;
    public static final int MAX_OPEN = 1 << 20;
    private final byte[] sealed;
    public final int version;
    public final Pool plain;
    public final String open;

    public PoolFile(InputStream input) throws IOException { this(input, false); }

    /** Any other text is left to OpenNodes only when the user is adding nodes. */
    public PoolFile(InputStream input, boolean links) throws IOException {
        byte[] file = Pool.readBytes(input, HEADER + MAX_OPEN + TAG);
        int mark = file.length > MAGIC.length && Arrays.equals(MAGIC, Arrays.copyOf(file, MAGIC.length))
            ? file[MAGIC.length] : 0;
        if (mark == 1 || mark == 2) {
            if (file.length <= HEADER + TAG || mark == 1 && file.length > HEADER + Pool.MAX_BYTES + TAG)
                throw new IllegalArgumentException();
            version = mark;
            sealed = file;
            plain = null;
            open = null;
            return;
        }
        sealed = null;
        String text = new String(file, StandardCharsets.UTF_8);
        if (links || text.trim().startsWith("{")) { // OpenNodes refuses any other JSON
            if (file.length > MAX_OPEN) throw new IllegalArgumentException();
            version = 2;
            plain = null;
            open = text;
        } else {
            // Only a valid TXT can take this path. Reject unknown versions and damaged headers.
            version = 1;
            plain = new Pool(new String(file, StandardCharsets.US_ASCII));
            open = null;
        }
    }

    public Pool unlock(char[] passphrase) throws GeneralSecurityException {
        byte[] text = decrypt(passphrase, 1);
        try { return new Pool(new String(text, StandardCharsets.US_ASCII)); }
        finally { Arrays.fill(text, (byte) 0); }
    }

    public String unlockOpen(char[] passphrase) throws GeneralSecurityException {
        byte[] text = decrypt(passphrase, 2);
        try { return new String(text, StandardCharsets.UTF_8); }
        finally { Arrays.fill(text, (byte) 0); }
    }

    /** The protected file for another phone or a computer. The passphrase is erased. */
    public static byte[] seal(String text, char[] passphrase, SecureRandom random) throws GeneralSecurityException {
        byte[] file = new byte[HEADER], plain = text.getBytes(StandardCharsets.UTF_8), key = null;
        PBEKeySpec spec = null;
        try {
            int count = Character.codePointCount(passphrase, 0, passphrase.length);
            if (count < 16 || count > 128 || plain.length == 0 || plain.length > MAX_OPEN) throw new IllegalArgumentException();
            byte[] fresh = new byte[SALT + NONCE];
            random.nextBytes(fresh);
            System.arraycopy(MAGIC, 0, file, 0, MAGIC.length);
            file[MAGIC.length] = 2;
            System.arraycopy(fresh, 0, file, MAGIC.length + 1, fresh.length);
            spec = new PBEKeySpec(passphrase, Arrays.copyOf(fresh, SALT), 600_000, 256);
            key = SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).getEncoded();
            Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
            cipher.init(Cipher.ENCRYPT_MODE, new SecretKeySpec(key, "AES"), new GCMParameterSpec(TAG * 8, file, HEADER - NONCE, NONCE));
            cipher.updateAAD(file, 0, HEADER);
            byte[] sealed = Arrays.copyOf(file, HEADER + plain.length + TAG);
            cipher.doFinal(plain, 0, plain.length, sealed, HEADER);
            return sealed;
        } finally {
            Arrays.fill(passphrase, '\0');
            Arrays.fill(plain, (byte) 0);
            if (spec != null) spec.clearPassword();
            if (key != null) Arrays.fill(key, (byte) 0);
        }
    }

    private byte[] decrypt(char[] passphrase, int expected) throws GeneralSecurityException {
        PBEKeySpec spec = null;
        byte[] key = null;
        try {
            int count = Character.codePointCount(passphrase, 0, passphrase.length);
            if (sealed == null || version != expected || count < 16 || count > 128) throw new IllegalArgumentException();
            byte[] salt = Arrays.copyOfRange(sealed, HEADER - NONCE - SALT, HEADER - NONCE);
            spec = new PBEKeySpec(passphrase, salt, 600_000, 256);
            key = SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).getEncoded();
            Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
            cipher.init(Cipher.DECRYPT_MODE, new SecretKeySpec(key, "AES"),
                new GCMParameterSpec(TAG * 8, sealed, HEADER - NONCE, NONCE));
            // The version byte belongs to the authenticated header.
            cipher.updateAAD(sealed, 0, HEADER);
            return cipher.doFinal(sealed, HEADER, sealed.length - HEADER);
        } finally {
            Arrays.fill(passphrase, '\0');
            if (spec != null) spec.clearPassword();
            if (key != null) Arrays.fill(key, (byte) 0);
        }
    }
}
