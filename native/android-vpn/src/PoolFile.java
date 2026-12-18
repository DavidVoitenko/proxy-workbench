// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.util.Arrays;
import javax.crypto.Cipher;
import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.PBEKeySpec;
import javax.crypto.spec.SecretKeySpec;

/** One bounded snapshot of the chosen document. Never reopen it after review. */
final class PoolFile {
    private static final byte[] MAGIC = "PWBPOOL\001".getBytes(StandardCharsets.US_ASCII);
    private static final int SALT = 16, NONCE = 12, TAG = 16;
    private static final int HEADER = MAGIC.length + SALT + NONCE;
    private final byte[] sealed;
    final Pool plain;

    PoolFile(InputStream input) throws IOException {
        byte[] file = Pool.readBytes(input, HEADER + Pool.MAX_BYTES + TAG);
        if (Arrays.equals(MAGIC, Arrays.copyOf(file, MAGIC.length))) {
            if (file.length <= HEADER + TAG) throw new IllegalArgumentException();
            sealed = file;
            plain = null;
        } else {
            // Only a valid TXT can take this path. Reject unknown versions and damaged headers.
            plain = new Pool(new String(file, StandardCharsets.US_ASCII));
            sealed = null;
        }
    }

    Pool unlock(char[] passphrase) throws GeneralSecurityException {
        PBEKeySpec spec = null;
        byte[] key = null;
        byte[] text = null;
        try {
            int count = Character.codePointCount(passphrase, 0, passphrase.length);
            if (sealed == null || count < 16 || count > 128) throw new IllegalArgumentException();
            byte[] salt = Arrays.copyOfRange(sealed, MAGIC.length, MAGIC.length + SALT);
            spec = new PBEKeySpec(passphrase, salt, 600_000, 256);
            key = SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).getEncoded();
            Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
            cipher.init(Cipher.DECRYPT_MODE, new SecretKeySpec(key, "AES"),
                new GCMParameterSpec(TAG * 8, sealed, HEADER - NONCE, NONCE));
            cipher.updateAAD(sealed, 0, HEADER);
            text = cipher.doFinal(sealed, HEADER, sealed.length - HEADER);
            return new Pool(new String(text, StandardCharsets.US_ASCII));
        } finally {
            Arrays.fill(passphrase, '\0');
            if (spec != null) spec.clearPassword();
            if (key != null) Arrays.fill(key, (byte) 0);
            if (text != null) Arrays.fill(text, (byte) 0);
        }
    }
}
