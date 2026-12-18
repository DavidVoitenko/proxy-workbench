// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.content.Context;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.AtomicFile;

import java.io.File;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

final class Vault {
    private static final String ALIAS = "owned-pool-v1";
    final Pool pool;
    final String dns;

    Vault(Pool pool, String dns) {
        this.pool = pool;
        this.dns = Pool.address(dns);
    }

    byte[] identity() {
        try {
            return java.security.MessageDigest.getInstance("SHA-256").digest(
                (dns + "\n" + pool.text).getBytes(StandardCharsets.US_ASCII));
        } catch (java.security.NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }

    private static AtomicFile file(Context c) {
        return new AtomicFile(new File(c.getNoBackupFilesDir(), "pool-v1"));
    }

    private static KeyStore store() throws Exception {
        KeyStore keys = KeyStore.getInstance("AndroidKeyStore");
        keys.load(null);
        return keys;
    }

    synchronized static Vault load(Context c) throws Exception {
        AtomicFile f = file(c);
        if (!f.getBaseFile().exists()) return null;
        byte[] data = f.readFully();
        if (data.length < 28 || data.length > 4200) throw new IllegalStateException();
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.DECRYPT_MODE, store().getKey(ALIAS, null), new GCMParameterSpec(128, data, 0, 12));
        String text = new String(cipher.doFinal(data, 12, data.length - 12), StandardCharsets.US_ASCII);
        int line = text.indexOf('\n');
        return new Vault(new Pool(text.substring(line + 1)), text.substring(0, line));
    }

    synchronized static void save(Context c, Vault value) throws Exception {
        SecretKey key = (SecretKey) store().getKey(ALIAS, null);
        if (key == null) {
            KeyGenerator generator = KeyGenerator.getInstance("AES", "AndroidKeyStore");
            generator.init(new KeyGenParameterSpec.Builder(ALIAS,
                    KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256).build());
            key = generator.generateKey();
        }
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, key);
        byte[] sealed = cipher.doFinal((value.dns + "\n" + value.pool.text).getBytes(StandardCharsets.US_ASCII));
        AtomicFile f = file(c);
        FileOutputStream stream = f.startWrite();
        try {
            stream.write(cipher.getIV());
            stream.write(sealed);
            f.finishWrite(stream);
        } catch (Exception ex) {
            f.failWrite(stream);
            throw ex;
        }
        Vault check = load(c);
        if (check == null || !value.pool.text.equals(check.pool.text) || !value.dns.equals(check.dns))
            throw new IllegalStateException();
    }

    synchronized static void clear(Context c) throws Exception {
        store().deleteEntry(ALIAS);
        file(c).delete();
        if (file(c).getBaseFile().exists()) throw new IllegalStateException();
    }
}
