// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.app.Activity;
import android.app.KeyguardManager;
import android.content.Context;
import android.content.Intent;
import android.hardware.biometrics.BiometricManager;
import android.hardware.biometrics.BiometricPrompt;
import android.os.Build;
import android.os.CancellationSignal;
import android.os.SystemClock;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.function.Consumer;
import org.proxyworkbench.vpn.state.Discreet;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Remote;
import org.proxyworkbench.vpn.ui.Ui;

/** Platform-only app lock using BiometricPrompt (API 29+) with KeyguardManager fallback and an opaque cover view. */
public final class AppLock {
    private static final int REQ_LOCK = 9001;
    private static final int REQ_VERIFY = 9002;
    private static boolean unlocked;
    private static long backgroundedAt = -1L;

    private View cover;
    private Intent deferredIntent;
    private Consumer<Boolean> pendingCallback;
    private CancellationSignal signal;
    private boolean prompting;
    private boolean awaitingResult;
    private boolean dismissed;

    public static boolean isUnlocked() {
        return unlocked;
    }

    public static void markUnlocked() {
        unlocked = true;
        backgroundedAt = -1L;
    }

    public static void reset() {
        unlocked = false;
        backgroundedAt = -1L;
    }

    public static boolean isDeviceSecure(Context context) {
        KeyguardManager km = context.getSystemService(KeyguardManager.class);
        return km != null && km.isDeviceSecure();
    }

    private static boolean api29BiometricReady(Context context) {
        if (Build.VERSION.SDK_INT < 29) return false;
        BiometricManager bm = context.getSystemService(BiometricManager.class);
        return bm != null && bm.canAuthenticate() == BiometricManager.BIOMETRIC_SUCCESS;
    }

    public boolean locked() {
        return cover != null;
    }

    public void prepareOnCreate(MainActivity app, ViewGroup root, Ui ui) {
        if (!DiscreetStore.lockEnabled(app)) return;
        if (!isDeviceSecure(app)) return;
        if (Discreet.shouldLock(true, true, unlocked, backgroundedAt, SystemClock.elapsedRealtime(), DiscreetStore.lockDelay(app))) {
            showCover(app, root, ui);
        }
    }

    public void onStart(MainActivity app, ViewGroup root, Ui ui, Runnable afterUnlock) {
        if (awaitingResult) return;
        if (!DiscreetStore.lockEnabled(app)) {
            markUnlocked();
            hideCover(root, afterUnlock);
            return;
        }
        if (!isDeviceSecure(app)) {
            markUnlocked();
            hideCover(root, afterUnlock);
            return;
        }
        boolean lockNow = Discreet.shouldLock(true, true, unlocked, backgroundedAt,
            SystemClock.elapsedRealtime(), DiscreetStore.lockDelay(app));
        if (lockNow) {
            unlocked = false;
            showCover(app, root, ui);
            if (!prompting && !dismissed) {
                promptUnlock(app, root, ui, afterUnlock);
            }
        } else {
            dismissed = false;
            hideCover(root, afterUnlock);
        }
    }

    public void onStop() {
        if (unlocked) backgroundedAt = SystemClock.elapsedRealtime(); // also while Android asks for the PIN: the person may leave from there
        if (awaitingResult) return;
        if (signal != null) {
            signal.cancel();
            signal = null;
        }
        prompting = false;
        dismissed = false;
    }

    public void deferIfLocked(Intent intent) {
        if (intent != null && intent.getAction() != null) {
            deferredIntent = intent;
        }
    }

    public Intent takeDeferred() {
        Intent taken = deferredIntent;
        deferredIntent = null;
        return taken;
    }

    public void verify(MainActivity app, String title, String subtitle, Consumer<Boolean> callback) {
        authenticate(app, title, subtitle, false, callback);
    }

    private void promptUnlock(MainActivity app, ViewGroup root, Ui ui, Runnable afterUnlock) {
        if (prompting || app.isFinishing() || app.isDestroyed()) return;
        dismissed = false;
        prompting = true;
        authenticate(app, DiscreetStore.appLabel(app), Lang.t("discreet_locked_hint"), true, ok -> {
            prompting = false;
            if (app.isFinishing() || app.isDestroyed()) return;
            if (ok) {
                dismissed = false;
                markUnlocked();
                hideCover(root, afterUnlock);
            } else {
                dismissed = true;
            }
        });
    }

    @SuppressWarnings("deprecation")
    private void authenticate(MainActivity app, String title, String subtitle, boolean isUnlock, Consumer<Boolean> callback) {
        Discreet.AuthMethod method = Discreet.chooseAuth(Build.VERSION.SDK_INT, isDeviceSecure(app), api29BiometricReady(app));
        if (method == Discreet.AuthMethod.NONE) {
            callback.accept(true);
            return;
        }
        if (method == Discreet.AuthMethod.KEYGUARD) {
            launchKeyguard(app, title, subtitle, isUnlock, callback);
            return;
        }
        try {
            BiometricPrompt.Builder builder = new BiometricPrompt.Builder(app)
                .setTitle(title)
                .setSubtitle(subtitle);
            if (method == Discreet.AuthMethod.BIOMETRIC_API30 && Build.VERSION.SDK_INT >= 30) {
                builder.setAllowedAuthenticators(
                    BiometricManager.Authenticators.BIOMETRIC_WEAK | BiometricManager.Authenticators.DEVICE_CREDENTIAL);
            } else {
                builder.setDeviceCredentialAllowed(true);
            }
            BiometricPrompt prompt = builder.build();
            if (signal != null) signal.cancel();
            CancellationSignal current = new CancellationSignal();
            signal = current;
            prompt.authenticate(current, app.getMainExecutor(), new BiometricPrompt.AuthenticationCallback() {
                @Override public void onAuthenticationSucceeded(BiometricPrompt.AuthenticationResult result) {
                    if (signal == current) signal = null;
                    callback.accept(true);
                }

                @Override public void onAuthenticationError(int errorCode, CharSequence errString) {
                    if (signal == current) signal = null;
                    if (errorCode == BiometricPrompt.BIOMETRIC_ERROR_NO_BIOMETRICS
                            || errorCode == BiometricPrompt.BIOMETRIC_ERROR_HW_NOT_PRESENT
                            || errorCode == BiometricPrompt.BIOMETRIC_ERROR_HW_UNAVAILABLE) {
                        launchKeyguard(app, title, subtitle, isUnlock, callback);
                    } else {
                        callback.accept(false);
                    }
                }
            });
        } catch (RuntimeException unavailable) {
            launchKeyguard(app, title, subtitle, isUnlock, callback);
        }
    }

    @SuppressWarnings("deprecation")
    private void launchKeyguard(MainActivity app, String title, String subtitle, boolean isUnlock, Consumer<Boolean> callback) {
        KeyguardManager km = app.getSystemService(KeyguardManager.class);
        if (km == null) {
            callback.accept(false);
            return;
        }
        Intent intent = km.createConfirmDeviceCredentialIntent(title, subtitle);
        if (intent == null) {
            callback.accept(false);
            return;
        }
        pendingCallback = callback;
        awaitingResult = true;
        try {
            app.startActivityForResult(intent, isUnlock ? REQ_LOCK : REQ_VERIFY);
        } catch (RuntimeException refused) {
            awaitingResult = false;
            pendingCallback = null;
            callback.accept(false);
        }
    }

    public boolean onActivityResult(MainActivity app, ViewGroup root, Ui ui, int request, int result) {
        if (request != REQ_LOCK && request != REQ_VERIFY) return false;
        awaitingResult = false;
        Consumer<Boolean> cb = pendingCallback;
        pendingCallback = null;
        boolean known = result == Activity.RESULT_OK;
        if (known) markUnlocked();
        if (cb != null) cb.accept(known);
        // Nobody has proved anything, and the start of the window did not look because it waited for this answer.
        if (!known && request == REQ_VERIFY && DiscreetStore.lockEnabled(app) && Discreet.shouldLock(true, isDeviceSecure(app), unlocked,
                backgroundedAt, SystemClock.elapsedRealtime(), DiscreetStore.lockDelay(app))) {
            unlocked = false;
            showCover(app, root, ui);
        }
        return true;
    }

    private void showCover(MainActivity app, ViewGroup root, Ui ui) {
        app.closeWindows();
        if (cover != null) {
            cover.bringToFront();
            return;
        }
        // Not inside the root: every page that is drawn anew empties it, and the cover would go with the old page.
        ViewGroup above = root.getParent() instanceof ViewGroup ? (ViewGroup) root.getParent() : root;
        root.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
        root.setDescendantFocusability(ViewGroup.FOCUS_BLOCK_DESCENDANTS);
        FrameLayout frame = new FrameLayout(app);
        frame.setBackgroundColor(ui.dark ? 0xFF080C12 : 0xFFF4F7F8);
        frame.setClickable(true);
        frame.setFocusable(true);
        if (Build.VERSION.SDK_INT >= 28) frame.setAccessibilityPaneTitle(Lang.t("discreet_locked_title"));

        LinearLayout col = new LinearLayout(app);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setGravity(Gravity.CENTER_HORIZONTAL);
        col.setPadding(ui.dp(32), ui.dp(32), ui.dp(32), ui.dp(32));

        ImageView icon = new ImageView(app);
        int iconId = app.getResources().getIdentifier("line_lock", "drawable", app.getPackageName());
        if (iconId != 0) {
            icon.setImageResource(iconId);
            icon.setColorFilter(ui.text());
        }
        icon.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        LinearLayout.LayoutParams ip = new LinearLayout.LayoutParams(ui.dp(56), ui.dp(56));
        ip.bottomMargin = ui.dp(20);
        col.addView(icon, ip);

        TextView heading = ui.heading(col, Lang.t("discreet_locked_title"), 26);
        heading.setGravity(Gravity.CENTER);
        Ui.heading(heading);

        TextView hint = ui.type(col, Lang.t("discreet_locked_hint"), 16, 400);
        hint.setTextColor(ui.muted());
        hint.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams hp = Ui.wide(ui.dp(10));
        hp.bottomMargin = ui.dp(24);
        hint.setLayoutParams(hp);

        Button button = new Button(app);
        button.setText(Lang.t("discreet_unlock"));
        button.setAllCaps(false);
        button.setTextSize(17);
        button.setTextColor(ui.onAccent());
        button.setMinimumHeight(ui.dp(52));
        button.setPadding(ui.dp(28), ui.dp(12), ui.dp(28), ui.dp(12));
        button.setMinWidth(ui.dp(48));
        button.setMinimumWidth(ui.dp(48));
        button.setBackground(ui.box(ui.emerald(), ui.emerald(), Ui.RADIUS_BUTTON));
        button.setFocusedByDefault(true);
        button.setOnClickListener(v -> promptUnlock(app, root, ui, app::afterUnlock));
        LinearLayout.LayoutParams bp = new LinearLayout.LayoutParams(-2, -2);
        col.addView(button, bp);

        FrameLayout.LayoutParams cp = new FrameLayout.LayoutParams(-1, -2, Gravity.CENTER);
        frame.addView(col, cp);
        above.addView(frame, new FrameLayout.LayoutParams(-1, -1));
        cover = frame;
        Remote.light(ui, frame);
        button.requestFocus();
    }

    private void hideCover(ViewGroup root, Runnable afterUnlock) {
        if (cover == null) return;
        if (cover.getParent() instanceof ViewGroup) ((ViewGroup) cover.getParent()).removeView(cover);
        cover = null;
        root.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_AUTO);
        root.setDescendantFocusability(ViewGroup.FOCUS_BEFORE_DESCENDANTS);
        if (afterUnlock != null) afterUnlock.run();
    }
}
