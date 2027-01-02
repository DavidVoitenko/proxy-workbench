// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.life;

import android.app.Instrumentation;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ApplicationInfo;
import android.content.pm.ShortcutInfo;
import android.content.pm.ShortcutManager;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.View;
import android.view.ViewGroup;
import android.widget.TextView;
import java.util.concurrent.FutureTask;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.PauseAlarm;
import org.proxyworkbench.vpn.QuickStore;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.screens.settings.LifeScreen;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.OpenStore;
import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.PauseTimer;
import org.proxyworkbench.vpn.state.PowerGuide;
import org.proxyworkbench.vpn.ui.Ui;

/** Make one explicit open-mode choice through the app. No instrumentation during recovery. */
public final class LifeSetup extends Instrumentation {
    private boolean tv; // the start screen of a television takes no shortcut

    private static boolean tap(View view, String title) {
        if (view instanceof TextView && title.contentEquals(((TextView) view).getText())) {
            while (!view.isClickable() && view.getParent() instanceof View) view = (View) view.getParent();
            return view.performClick();
        }
        if (view instanceof ViewGroup) {
            ViewGroup group = (ViewGroup) view;
            for (int i = 0; i < group.getChildCount(); i++)
                if (tap(group.getChildAt(i), title)) return true;
        }
        return false;
    }

    @Override public void onCreate(Bundle args) {
        super.onCreate(args);
        tv = args != null && "yes".equals(args.getString("tv"));
        start();
    }

    /** A due alarm can be the first callback in a new process. */
    private static String checkAutoOff(Context app) {
        SharedPreferences memory = app.getSharedPreferences("service", Context.MODE_PRIVATE);
        memory.edit().putBoolean("on", true).apply();
        QuickStore.timer(app, PauseTimer.of(PauseTimer.Kind.AUTO_OFF, System.currentTimeMillis() - 1));
        PauseAlarm alarm = new PauseAlarm();
        alarm.onReceive(app, new Intent(PauseAlarm.RESUME));
        if (!memory.getBoolean("on", false)) return "stale resume discarded the session";
        alarm.onReceive(app, new Intent(PauseAlarm.AUTO_OFF));
        if (memory.getBoolean("on", true) || QuickStore.timer(app).kind != PauseTimer.Kind.NONE)
            return "expired auto-off left a session to restart";
        return null;
    }

    private String pin(MainActivity activity) throws Exception {
        ShortcutManager manager = activity.getSystemService(ShortcutManager.class);
        if (!manager.isRequestPinShortcutSupported()) return "unsupported launcher";
        FutureTask<Boolean> request = new FutureTask<>(() -> {
            activity.tab(2);
            int id = activity.getResources().getIdentifier(PowerGuide.SHORTCUT, "array", activity.getPackageName());
            return tap(activity.top().page, Ui.tidy(Lang.t("auto_title")))
                && tap(activity.top().page, Ui.tidy(activity.getResources().getStringArray(id)[0]));
        });
        runOnMainSync(request);
        if (!request.get()) return "missing pin button";
        if (!LifeProbe.launcherClick(getUiAutomation(), "Add automatically", "Add to Home screen", "Add"))
            return "no launcher confirmation in " + LifeProbe.words(getUiAutomation().getRootInActiveWindow());
        long end = SystemClock.elapsedRealtime() + 5000;
        while (SystemClock.elapsedRealtime() < end) {
            for (ShortcutInfo item : manager.getPinnedShortcuts()) {
                if ("start".equals(item.getId()) && item.isEnabled() && item.isPinned())
                    return TunnelService.health == Health.OFF ? "ready" : "pinning started VPN";
            }
            SystemClock.sleep(100);
        }
        return "shortcut not pinned";
    }

    @Override public void onStart() {
        Context app = getTargetContext();
        if (!"org.proxyworkbench.vpn.test".equals(app.getPackageName())
                || (app.getApplicationInfo().flags & ApplicationInfo.FLAG_TEST_ONLY) == 0) throw new AssertionError();
        Bundle result = new Bundle();
        try {
            FutureTask<String> timer = new FutureTask<>(() -> checkAutoOff(app));
            runOnMainSync(timer);
            String failure = timer.get();
            if (failure != null) {
                result.putString("setup", failure);
                finish(0, result);
                return;
            }
            OpenStore.save(app, OpenStore.load(app), OpenNodes.EMPTY);
            MainActivity activity = (MainActivity) startActivitySync(new Intent(app, MainActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            FutureTask<String> navigate = new FutureTask<>(() -> {
                activity.tab(2);
                if (!tap(activity.top().page, Ui.tidy(Lang.t("auto_title")))) return "missing automatic settings";
                if (!tap(activity.top().page, Ui.tidy(Lang.t("auto_battery")))) return "missing battery row";
                if (!(activity.top() instanceof LifeScreen) || !activity.idle()) return "unexpected power guide state";
                activity.home("", Ui.IDLE);
                AutoRun.strangers(activity, false);
                activity.connect();
                return "waiting for initial connection";
            });
            runOnMainSync(navigate);
            result.putString("setup", navigate.get());
            long end = SystemClock.elapsedRealtime() + 30000;
            while ("waiting for initial connection".equals(result.getString("setup")) && SystemClock.elapsedRealtime() < end) {
                if (TunnelService.health.good()) {
                    runOnMainSync(activity::disconnect);
                    result.putString("setup", "waiting for disconnect");
                    while (SystemClock.elapsedRealtime() < end && TunnelService.health != Health.OFF)
                        SystemClock.sleep(100);
                    if (TunnelService.health == Health.OFF) result.putString("setup", tv ? "ready" : pin(activity));
                    break;
                }
                SystemClock.sleep(200);
            }
        } catch (Exception failure) {
            result.putString("setup", failure.getClass().getSimpleName());
        }
        finish(0, result);
    }
}
