// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.app.Activity;
import android.app.KeyguardManager;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ShortcutInfo;
import android.content.pm.ShortcutManager;
import android.graphics.drawable.Icon;
import android.os.Bundle;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Locales;

/** A launcher shortcut has no live state. It only starts, never toggles. */
public final class QuickConnect extends Activity {
    public static boolean offer(Context context) {
        try {
            ShortcutManager manager = context.getSystemService(ShortcutManager.class);
            if (manager == null || !manager.isRequestPinShortcutSupported()) return false;
            // Launchers cache labels and icons across a change of disguise.
            int icon = context.getResources().getIdentifier("ic_power", "drawable", context.getPackageName());
            ShortcutInfo button = new ShortcutInfo.Builder(context, "start")
                .setShortLabel(Lang.t("discreet_act_start"))
                .setIcon(Icon.createWithResource(context, icon))
                .setIntent(new Intent(context, QuickConnect.class).setAction(Intent.ACTION_MAIN))
                .build();
            return manager.requestPinShortcut(button, null);
        } catch (RuntimeException unavailable) {
            return false;
        }
    }

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        try {
            Intent intent = getIntent();
            if (state != null || intent == null || !Intent.ACTION_MAIN.equals(intent.getAction())
                    || (intent.getFlags() & Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY) != 0) return;
            Locales.load(this);
            KeyguardManager keys = getSystemService(KeyguardManager.class);
            if (keys == null || keys.isKeyguardLocked() || DiscreetStore.lockEnabled(this)) {
                startActivity(new Intent(this, MainActivity.class));
            } else {
                Widget.connectOnly(this);
            }
        } finally {
            finish();
        }
    }
}
