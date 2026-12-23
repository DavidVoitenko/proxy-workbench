// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import android.content.Context;
import android.content.SharedPreferences;

/** Persists the person's chosen task in the existing screen preferences. */
public final class TaskStore {
    private static final String KEY = "task";

    private TaskStore() { }

    private static SharedPreferences prefs(Context context) {
        return context.getSharedPreferences("screen", Context.MODE_PRIVATE);
    }

    public static Task.Kind get(Context context) {
        return Task.Kind.of(prefs(context).getString(KEY, Task.Kind.ANY.id));
    }

    public static void set(Context context, Task.Kind kind) {
        prefs(context).edit().putString(KEY, (kind == null ? Task.Kind.ANY : kind).id).apply();
    }
}
