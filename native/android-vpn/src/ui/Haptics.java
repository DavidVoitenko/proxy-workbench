// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.ui;

import android.os.Build;
import android.view.HapticFeedbackConstants;
import android.view.View;

/** Consistent short haptic feedback for VPN actions. Respects the phone haptic setting. */
public final class Haptics {
    private Haptics() { }

    public static void connect(View view) {
        if (view != null) view.performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY);
    }

    public static void connected(View view) {
        if (view == null) return;
        view.performHapticFeedback(Build.VERSION.SDK_INT >= 30
            ? HapticFeedbackConstants.CONFIRM : HapticFeedbackConstants.VIRTUAL_KEY);
    }

    public static void off(View view) {
        if (view != null) view.performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK);
    }

    public static void error(View view) {
        if (view == null) return;
        view.performHapticFeedback(Build.VERSION.SDK_INT >= 30
            ? HapticFeedbackConstants.REJECT : HapticFeedbackConstants.VIRTUAL_KEY);
    }
}
