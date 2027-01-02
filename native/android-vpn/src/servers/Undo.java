// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.servers;

import android.content.Context;
import android.os.SystemClock;

/**
 * Keeps LastChange in a sealed file, because a cheap phone often stops the app as soon as the person looks at another one, and the
 * way back must not go with it. The file holds servers, so it lies beside the saved ones, under the same key.
 */
public final class Undo {
    static final String FILE = "change-v1";
    private static boolean read; // once for each start of the app
    private static volatile boolean kept;

    private Undo() { }

    private static synchronized void load(Context context) {
        if (read) return;
        read = true;
        String text = OpenStore.secret(context, FILE);
        if (text != null) {
            kept = true;
            if (!LastChange.restore(text, SystemClock.elapsedRealtime(), System.currentTimeMillis())) forget(context);
        }
    }

    private static void keep(Context context) {
        LastChange last = LastChange.of(SystemClock.elapsedRealtime());
        if (last == null) {
            if (kept) forget(context);
            return;
        }
        try {
            OpenStore.secret(context, FILE, last.save(SystemClock.elapsedRealtime(), System.currentTimeMillis()));
            kept = true;
        }
        catch (Exception unwritable) { /* then the way back lasts as long as the app is open */ }
    }

    public static LastChange last(Context context) {
        load(context);
        LastChange last = LastChange.of(SystemClock.elapsedRealtime());
        if (last == null && kept) forget(context);
        return last;
    }

    public static void added(Context context, OpenNodes before, OpenNodes after) {
        load(context);
        LastChange.added(before, after, SystemClock.elapsedRealtime());
        keep(context);
    }

    public static void moved(Context context, FamilyAddress change, String file) {
        load(context);
        LastChange.moved(change, file, SystemClock.elapsedRealtime());
        keep(context);
    }

    public static void forget(Context context) {
        LastChange.forget();
        kept = false;
        try { OpenStore.secret(context, FILE, null); }
        catch (Exception unwritable) { /* it is too old in ten minutes */ }
    }
}
