// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.content.Context;
import android.content.SharedPreferences;
import org.proxyworkbench.vpn.state.Rotate;

/** Local storage for the periodic address rotation interval. */
public final class RotateStore {
    private static final String FILE = "rotate";
    private static final String INTERVAL = "intervalMinutes";

    private RotateStore() { }

    private static SharedPreferences prefs(Context context) {
        return context.getSharedPreferences(FILE, Context.MODE_PRIVATE);
    }

    public static int minutes(Context context) {
        return Rotate.normalize(prefs(context).getInt(INTERVAL, Rotate.OFF));
    }

    public static void minutes(Context context, int value) {
        prefs(context).edit().putInt(INTERVAL, Rotate.normalize(value)).apply();
    }
}
