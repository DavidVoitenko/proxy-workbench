// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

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

/** The encrypted file of the open mode. The private pool keeps its own file and key. */
final class OpenStore {
    private static final String ALIAS = "open-nodes-v2";
    private static final int MAX = 4 << 20;
    final OpenNodes state;
    private final byte[] revision;

    private OpenStore(OpenNodes state, byte[] revision) {
        this.state = state;
        this.revision = revision;
    }

    byte[] identity() { return revision.clone(); }

    private static AtomicFile file(Context context) {
        return new AtomicFile(new File(context.getNoBackupFilesDir(), "open-v2"));
    }

    private static KeyStore keys() throws Exception {
        KeyStore keys = KeyStore.getInstance("AndroidKeyStore");
        keys.load(null);
        return keys;
    }

    synchronized static OpenStore load(Context context) throws Exception {
        AtomicFile file = file(context);
        byte[] data;
        try {
            data = file.readFully();
        } catch (FileNotFoundException absent) {
            // Never take an unreadable list, or the backup of an interrupted write on API 29, for an empty one.
            if (file.getBaseFile().exists() || new File(file.getBaseFile() + ".bak").exists()) throw absent;
            return new OpenStore(OpenNodes.EMPTY, new byte[32]);
        }
        if (data.length < 28 || data.length > MAX) throw new IllegalStateException();
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.DECRYPT_MODE, keys().getKey(ALIAS, null), new GCMParameterSpec(128, data, 0, 12));
        String text = new String(cipher.doFinal(data, 12, data.length - 12), StandardCharsets.US_ASCII);
        return new OpenStore(OpenNodes.restore(text), MessageDigest.getInstance("SHA-256").digest(data));
    }

    /** Replace exactly the reviewed revision and read the result back. */
    synchronized static OpenStore save(Context context, OpenStore reviewed, OpenNodes state) throws Exception {
        if (!MessageDigest.isEqual(reviewed.revision, load(context).revision)) throw new IllegalStateException();
        SecretKey key = (SecretKey) keys().getKey(ALIAS, null);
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
        byte[] sealed = cipher.doFinal(state.save().getBytes(StandardCharsets.US_ASCII));
        AtomicFile file = file(context);
        FileOutputStream stream = file.startWrite();
        try {
            stream.write(cipher.getIV());
            stream.write(sealed);
            stream.getFD().sync();
            file.finishWrite(stream);
        } catch (Exception failed) {
            file.failWrite(stream);
            throw failed;
        }
        OpenStore saved = load(context);
        if (!saved.state.save().equals(state.save())) throw new IllegalStateException();
        return saved;
    }

    synchronized static void clear(Context context) throws Exception {
        keys().deleteEntry(ALIAS);
        file(context).delete();
        if (file(context).getBaseFile().exists()) throw new IllegalStateException();
    }
}
