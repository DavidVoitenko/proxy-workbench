// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.servers;

import android.content.Context;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.AtomicFile;

import java.io.File;
import java.io.FileNotFoundException;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.security.MessageDigest;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

public final class Vault {
    private static final String ALIAS = "owned-pool-v1";
    public final Pool pool;
    public final String dns;
    private final byte[] revision;

    private Vault(Pool pool, String dns, byte[] revision) {
        this.pool = pool;
        this.dns = Pool.address(dns);
        this.revision = revision;
    }

    public byte[] identity() {
        return revision.clone();
    }

    private static AtomicFile file(Context c) {
        return new AtomicFile(new File(c.getNoBackupFilesDir(), "pool-v1"));
    }

    /** A re-save changes the sealed bytes even if every visible label stays the same. */
    public boolean unchanged(Context c) {
        synchronized (Vault.class) {
            try {
                byte[] data = file(c).readFully();
                return MessageDigest.isEqual(revision, MessageDigest.getInstance("SHA-256").digest(data));
            } catch (Exception unreadable) {
                return false;
            }
        }
    }

    private static KeyStore store() throws Exception {
        KeyStore keys = KeyStore.getInstance("AndroidKeyStore");
        keys.load(null);
        return keys;
    }

    public synchronized static Vault load(Context c) throws Exception {
        AtomicFile f = file(c);
        byte[] data;
        try {
            // Let AtomicFile restore a backup left by an interrupted write on API 29.
            data = f.readFully();
        } catch (FileNotFoundException absent) {
            if (f.getBaseFile().exists() || new File(f.getBaseFile() + ".bak").exists()) throw absent;
            return null;
        }
        if (data.length < 28 || data.length > 4200) throw new IllegalStateException();
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.DECRYPT_MODE, store().getKey(ALIAS, null), new GCMParameterSpec(128, data, 0, 12));
        String text = new String(cipher.doFinal(data, 12, data.length - 12), StandardCharsets.US_ASCII);
        int line = text.indexOf('\n');
        // A fresh GCM IV distinguishes even two saves of the same ordered list.
        return new Vault(new Pool(text.substring(line + 1)), text.substring(0, line),
            MessageDigest.getInstance("SHA-256").digest(data));
    }

    public synchronized static void save(Context c, Vault reviewed, Pool pool, String dns) throws Exception {
        Pool.address(dns);
        Vault current = load(c);
        if (reviewed == null ? current != null :
                current == null || !MessageDigest.isEqual(reviewed.revision, current.revision))
            throw new IllegalStateException();
        SecretKey key = (SecretKey) store().getKey(ALIAS, null);
        if (key == null) {
            if (current != null) throw new IllegalStateException();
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
        byte[] sealed = cipher.doFinal((dns + "\n" + pool.text).getBytes(StandardCharsets.US_ASCII));
        AtomicFile f = file(c);
        FileOutputStream stream = f.startWrite();
        try {
            stream.write(cipher.getIV());
            stream.write(sealed);
            stream.getFD().sync();
            f.finishWrite(stream);
        } catch (Exception ex) {
            f.failWrite(stream);
            throw ex;
        }
        Vault check = load(c);
        if (check == null || !pool.text.equals(check.pool.text) || !dns.equals(check.dns)
                || current != null && MessageDigest.isEqual(current.revision, check.revision))
            throw new IllegalStateException();
    }

    public synchronized static void clear(Context c) throws Exception {
        store().deleteEntry(ALIAS);
        file(c).delete();
        if (file(c).getBaseFile().exists()) throw new IllegalStateException();
    }
}
