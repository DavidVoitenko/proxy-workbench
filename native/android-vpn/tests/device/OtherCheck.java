// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.second;

import android.app.Instrumentation;
import android.content.Context;
import android.content.pm.ApplicationInfo;
import android.os.Bundle;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.update.ApkFiles;
import org.proxyworkbench.vpn.update.OtherDevice;
import org.proxyworkbench.vpn.update.Updates;

/**
 * Lets the app fetch its package for a TV box from second.py instead of GitHub. The rest is the code of the app: where it looks, the
 * checksum, the signature that Android confirms, and the place where the file stays. Every bad file has to be refused and deleted.
 */
public final class OtherCheck extends Instrumentation {
    private int port;

    @Override public void onCreate(Bundle args) {
        super.onCreate(args);
        port = Integer.parseInt(args.getString("port"));
        start();
    }

    /** One folder of second.py for each kind of answer. Only the last part of an address of GitHub goes along. */
    private final class Web implements Updates.Source {
        private final String folder;

        Web(String folder) { this.folder = folder; }

        @Override public String redirect(String address) throws IOException { throw new IOException(); }

        @Override public void download(String address, long limit, OutputStream target) throws IOException {
            if (!address.startsWith(Updates.PROJECT + "/releases/download/v")) throw new IOException();
            HttpURLConnection link = (HttpURLConnection) new URL("http://127.0.0.1:" + port + "/" + folder + address.substring(address.lastIndexOf('/'))).openConnection();
            link.setConnectTimeout(10_000);
            link.setReadTimeout(30_000);
            try (InputStream input = link.getInputStream()) {
                byte[] block = new byte[64 << 10];
                for (int size; (size = input.read(block)) > 0; ) target.write(block, 0, size);
            } finally {
                link.disconnect();
            }
        }
    }

    private String refused(ApkFiles files, File folder, String kind) throws IOException {
        try { files.fetch(OtherDevice.Kind.BOX, new Web(kind)); }
        catch (OpenNodes.Failure failure) {
            String[] left = folder.list();
            return left != null && left.length > 0 ? "left a file" : failure.code;
        }
        return "taken";
    }

    @Override public void onStart() {
        Context app = getTargetContext();
        if ((app.getApplicationInfo().flags & ApplicationInfo.FLAG_TEST_ONLY) == 0) throw new AssertionError();
        Bundle result = new Bundle();
        try {
            ApkFiles files = new ApkFiles(app);
            File folder = new File(app.getNoBackupFilesDir(), "others");
            for (String kind : new String[]{"missing", "changed", "broken", "stranger", "wrong"}) result.putString(kind, refused(files, folder, kind));
            File taken = files.fetch(OtherDevice.Kind.BOX, new Web("good"));
            result.putString("good", taken.equals(files.checked(OtherDevice.Kind.BOX)) && folder.list().length == 1 ? "kept " + Updates.sha256(taken) : "lost");
            result.putString("space", String.valueOf(ApkFiles.space(taken) >> 20));
        } catch (Exception failure) {
            result.putString("good", failure.getClass().getSimpleName());
        }
        finish(0, result);
    }
}
